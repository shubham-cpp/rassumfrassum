"""
LSP-specific message routing and merging logic.
"""

import asyncio
import os
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import reduce
from typing import Any, TypeGuard, cast
from urllib.parse import unquote, urlparse

from .json import JSON
from .logsetup import attribute_message
from .protocol import SERVER_CANCELLED, ns, pick_error, watch_mask
from .serverspec import ServerSpec, default_label, supported
from .util import (
    debug,
    dmerge,
    glob_matches,
    info,
    is_scalar,
    warn,
)

# Delays before re-pulling diagnostics a server cancelled (§7.2)
RETRIGGER_DELAYS_S = (0.1, 0.2, 0.4)


def _retrigger(error: object) -> bool:
    """Whether a pull ERROR asks to be retried: ServerCancelled, with
    data missing, null, or not {retriggerRequest: false}."""
    if not isinstance(error, dict) or error.get('code') != SERVER_CANCELLED:
        return False
    data = error.get('data')
    return not (
        isinstance(data, dict) and data.get('retriggerRequest') is False
    )


def _stream_token(server: 'Server') -> str:
    """SERVER's $/streamDiagnostics token: from the label, which never
    changes (SPEC-core-protocol §4.6)."""
    return f'{server.label}-{id(server)}'


# A file watcher: (glob pattern, base path or None, WatchKind mask)
Watch = tuple[str, str | None, int]


@dataclass(eq=False)
class Server:
    """Information about a logical LSP server.

    `label` (from the spec) never changes.  `name` is read-only: the
    label until the server answers `initialize`, then `display_name`."""

    spec: ServerSpec
    caps: JSON = field(default_factory=dict)
    cookie: object = None
    # textDocumentSync kind (0/1/2), or None if unknown
    sync_kind: int | None = None
    # Raw 'serverInfo' of the server's initialize result
    server_info: JSON | None = None
    # How long the server took to answer rass's 'shutdown', in ms;
    # None if it never did
    shutdown_ms: float | None = None

    @property
    def label(self) -> str:
        return self.spec.label

    @property
    def display_name(self) -> str:
        """serverInfo.name if the server sent one, else the label."""
        info = self.server_info
        name = info.get('name') if isinstance(info, dict) else None
        return name if isinstance(name, str) and name else self.label

    @property
    def name(self) -> str:
        return self.display_name

    def aliases(self) -> list[str]:
        """Names PATTERNs in `matches` are searched in."""
        out = [self.label, default_label(self.spec.cmd[0])]
        if self.display_name != self.label:
            out.append(self.display_name)
        return out

    def matches(self, pattern: str) -> bool:
        """Whether regexp PATTERN is found in any of `aliases()`."""
        return any(re.search(pattern, a) for a in self.aliases())

    def supports(self, cap: str) -> bool:
        """Whether dotted capability path CAP means support.

        A missing or non-object intermediate gives False."""
        value: Any = self.caps
        for part in cap.split('.'):
            if not isinstance(value, dict):
                return False
            value = value.get(part)
        return supported(value)


@dataclass
class LspDocument:
    """Represents an LSP document."""

    uri: str
    docver: int
    text: str = ""
    language_id: str = ""
    stashed_items: set[int] = field(
        default_factory=set
    )  # lean_ids of stashed completion/codeAction items
    inflight_pushes: dict[int, list] = field(
        default_factory=dict
    )  # server_id -> diagnostics
    push_diags_timer: asyncio.Task | None = None
    push_dispatched: bool = False
    inflight_pulls: dict[int, str | int] = field(
        default_factory=dict
    )  # server_id -> previousResultId


@dataclass
class PayloadItem:
    """A payload item for aggregation."""

    payload: JSON | list
    server: Server
    is_error: bool


@dataclass
class DirectResponse:
    """A direct response payload to send immediately without forwarding."""

    payload: Any  # a result may be null
    is_error: bool = False


# Incremental servers that reject range-less didChange contentChanges
# (matched by serverInfo.name).  Resync them by reopening (#55).
_RANGED_ONLY_SERVERS = frozenset({'Ruby LSP'})


def _rass_overlay(obj: Any, server: Server) -> Any:
    """Strip the 'rass' key from OBJ and merge in SERVER's overlay.

    The 'rass' value maps regexps to overlays; the first regexp matching
    one of the server's names (Server.matches) selects the overlay,
    which wins over OBJ's own settings.  OBJ is returned as is if it
    has no 'rass' key."""
    if not isinstance(obj, dict) or 'rass' not in obj:
        return obj
    rass = obj['rass']
    generic = {k: v for k, v in obj.items() if k != 'rass'}
    if isinstance(rass, dict):
        for pattern, overlay in rass.items():
            if server.matches(pattern) and isinstance(overlay, dict):
                return dmerge(overlay, generic)
    return generic


def _is_stash_id(value: object) -> TypeGuard[int]:
    """Whether VALUE can be a lean id from LspLogic._stash_data.

    A bool is an int subclass, but never a lean id."""
    return isinstance(value, int) and not isinstance(value, bool)


class LspLogic:
    """Decide on message routing and response aggregation.

    Hook rule (SPEC-core-protocol §1.5).  Client hooks run in client
    order, in the dispatcher: anything they await delays every later
    client message, 'shutdown' and '$/cancelRequest' included.  A hook
    may await notify_client, notify_server or another cheap write.  It
    must not await request_server or request_client: a hook that needs
    a reply spawns a task for it (as Vue3Logic does with _broker).
    The dispatcher cannot deadlock only under this rule."""

    def __init__(
        self,
        servers: list[Server],
        notify_client: Callable[[str, JSON], Awaitable[None]],
        request_client: Callable[[str, JSON], Awaitable[tuple[bool, JSON]]],
        request_server: Callable[
            [Server, str, JSON], Awaitable[tuple[bool, JSON]]
        ],
        notify_server: Callable[[Server, str, JSON], Awaitable[None]],
        opts,
    ):
        """Initialize with all servers, notification and request senders, and options."""
        self.primary = servers[0]
        self.notify_client = notify_client
        self.request_client = request_client
        self.request_server = request_server
        self.notify_server = notify_server
        self.opts = opts
        # Track document state: URI -> LspDocument
        self.documents: dict[str, LspDocument] = {}
        # Map server ID to server object for data recovery
        self.servers: dict[int, Server] = {id(s): s for s in servers}
        self.by_label: dict[str, Server] = {s.label: s for s in servers}
        # Launch index, for namespacing (SPEC-core-protocol §4)
        self.index: dict[int, int] = {id(s): i for i, s in enumerate(servers)}
        # Server progress tokens: ns token -> (server, original token)
        self.progress: dict[str, tuple[Server, int | str]] = {}
        # Stash for lean identifiers: lean_id -> (payload, original_data, server)
        self.stash: dict[int, tuple[JSON, JSON | None, Server]] = {}
        self.commands_map: dict[str, Server] = {}
        # Track file watchers: registration_id -> (server, list of expanded glob patterns)
        # (server, registration id) -> its watchers
        # ns registration id -> (server, original id, method, options)
        self.registrations: dict[str, tuple[Server, object, str, object]] = {}
        # ns registration id -> its watchers
        self.file_watchers: dict[str, list[Watch]] = {}

    def registrations_of(self, server: Server) -> list[str]:
        """SERVER's live registration ids, namespaced (CONVENTIONS)."""
        return [r for r, (s, *_) in self.registrations.items() if s is server]

    def _register(self, params: JSON, source: Server) -> None:
        """Namespace the ids of SOURCE's registrations in PARAMS, in
        place, and record them; track watchers (§4.1, §5)."""
        regs = params.get("registrations")
        for reg in regs if isinstance(regs, list) else []:
            if not isinstance(reg, dict) or not isinstance(
                orig := reg.get("id"), (int, str)
            ):
                continue
            reg_id = ns(self.index[id(source)], orig)
            reg["id"] = reg_id
            method = reg.get("method")
            opts = reg.get("registerOptions")
            self.registrations[reg_id] = (source, orig, str(method), opts)
            if (
                method == "workspace/didChangeWatchedFiles"
                and isinstance(opts, dict)
                and isinstance(watchers := opts.get("watchers"), list)
                and (ws := [w for x in watchers if (w := _process_watcher(x))])
            ):
                self.file_watchers[reg_id] = ws

    def _unregister(self, params: JSON, source: Server) -> bool:
        """Map SOURCE's unregistrations in PARAMS to namespaced ids, in
        place, forgetting them; drop unknown ones.  Return whether any
        remain."""
        # The LSP spells it 'unregisterations'
        key = (
            "unregisterations"
            if "unregisterations" in params
            else "unregistrations"
        )
        unregs = params.get(key)
        kept = []
        for unreg in unregs if isinstance(unregs, list) else []:
            if not isinstance(unreg, dict) or not isinstance(
                orig := unreg.get("id"), (int, str)
            ):
                continue
            reg_id = ns(self.index[id(source)], orig)
            if self.registrations.get(reg_id, (None,))[0] is not source:
                debug(f"[{source.label}] unregistering unknown id {orig!r}")
                continue
            del self.registrations[reg_id]
            self.file_watchers.pop(reg_id, None)
            kept.append({**unreg, "id": reg_id})
        params[key] = kept
        return bool(kept)

    def _forget_registrations(self, params: JSON, server: Server) -> None:
        """The client refused a registerCapability: drop its ids."""
        regs = params.get("registrations")
        for reg in regs if isinstance(regs, list) else []:
            if (
                isinstance(reg, dict)
                and isinstance(reg_id := reg.get("id"), str)
                and self.registrations.get(reg_id, (None,))[0] is server
            ):
                del self.registrations[reg_id]
                self.file_watchers.pop(reg_id, None)

    def progress_tokens_of(self, server: Server) -> list[str]:
        """SERVER's live progress tokens, namespaced (CONVENTIONS)."""
        return [t for t, (s, _) in self.progress.items() if s is server]

    def server(self, label: str) -> Server | None:
        """The server labelled LABEL, if any."""
        return self.by_label.get(label)

    async def on_client_request(
        self, method: str, params: JSON, servers: list[Server]
    ) -> list[Server] | DirectResponse:
        """
        Handle client requests and determine who receives it

        Args:
            method: LSP method name
            params: Request parameters
            servers: List of available servers (primary first)

        Returns:
            List of servers that should receive the request, or
            DirectResponse to send immediately without forwarding
        """
        # Check for data recovery from stash
        if (
            method.endswith("resolve")
            and _is_stash_id(data := params.get('data'))
            and (stashed := self.stash.get(data))
        ):
            payload, original_data, server = stashed
            if original_data is not None:
                # Happy case: restore original data and route to original server
                params['data'] = original_data
                return [server]
            elif payload:
                # Happier case: respond immediately with stashed payload
                return DirectResponse(payload=payload)
            else:
                # Oops!  This will be an error to the client
                return []

        # initialize goes to all servers
        elif method == 'initialize':
            # The servers' parent is rass: a server that watches
            # processId must watch us, not the editor (§2.7)
            params['processId'] = os.getpid()
            caps = params.setdefault('capabilities', {})
            doc_caps = caps.setdefault('textDocument', {})
            # Check for client $streamingDiagnostics capability
            if doc_caps.pop('$streamingDiagnostics', None):
                self.opts.stream_diagnostics = True

                info("Client requested streaming diagnostics mode")

            # Servers advertise statically what rass routes (§6)
            _strip_dynamic_registration(caps)

            # Force UTF-16 encoding to avoid position mismatches (#8)
            if g := caps.get('general'):
                g['positionEncodings'] = ['utf-16']

            # In streaming mode, add diagnostic capability to client
            if self.opts.stream_diagnostics:
                # TODO: also force versionSupport in the
                # publishDiagnostics cap.
                doc_caps['diagnostic'] = {'dynamicRegistration': False}
            return servers

        # shutdown goes to all servers
        elif method == 'shutdown':
            return servers

        # Route codeAction to all supporting servers
        elif method == 'textDocument/codeAction':
            return [s for s in servers if s.supports('codeActionProvider')]

        # Route location-based requests to all supporting servers
        elif cap := {
            'textDocument/definition': 'definitionProvider',
            'textDocument/typeDefinition': 'typeDefinitionProvider',
            'textDocument/implementation': 'implementationProvider',
            'textDocument/declaration': 'declarationProvider',
            'textDocument/references': 'referencesProvider',
        }.get(method):
            return [s for s in servers if s.supports(cap)]

        elif method == 'workspace/executeCommand':
            probe = self.commands_map.get(cast(str, params.get('command')))
            return [probe] if probe else []

        # Completions is special
        elif method == 'textDocument/completion':
            cands = [s for s in servers if s.supports('completionProvider')]
            if len(cands) <= 1:
                return cands
            if k := params.get("context", {}).get("triggerCharacter"):
                return [
                    s
                    for s in cands
                    if isinstance(cp := s.caps.get("completionProvider"), dict)
                    and k in (cp.get("triggerCharacters") or [])
                ]
            else:
                return cands

        # Route these to at most one server supporting this capability
        elif cap := {
            'textDocument/rename': 'renameProvider',
            'textDocument/formatting': 'documentFormattingProvider',
            'textDocument/rangeFormatting': 'documentRangeFormattingProvider',
            'textDocument/documentSymbol': 'documentSymbolProvider',
        }.get(method):
            for s in servers:
                if s.supports(cap):
                    return [s]
            return []

        # Handle pull diagnostics requests
        elif method == 'textDocument/diagnostic':
            # fmt: off
            if (
                (text_doc := params.get('textDocument'))
                and (uri := text_doc.get('uri'))
                and (state := self.documents.get(uri))
                and (targets := [s for s in servers if s.supports('diagnosticProvider')])
            ):
                # Register inflight pulls for all target servers
                for target in targets:
                    state.inflight_pulls[id(target)] = -1

                # Check if this helps completes an ongoing push
                # aggregation JT@2026-01-08: hmmm, this should work,
                # but could also do it in on_server_response...
                if self._pushdiags_complete(state):
                    await self._publish_pushdiags(uri, state)

                return targets
            return []

        # Default: route to primary server
        return [servers[0]] if servers else []

    async def on_client_notification(self, method: str, params: JSON) -> None:
        """
        Handle client notifications to track document state and forward to servers.
        """

        async def forward_all():
            for server in self.servers.values():
                await self.notify_server(server, method, params)

        def close_state(uri: str) -> None:
            """Close document tracking for uri, if tracked."""
            if state := self.documents.get(uri):
                if state.push_diags_timer:
                    state.push_diags_timer.cancel()
                # Clean up stashed items for this document
                for lean_id in state.stashed_items:
                    self.stash.pop(lean_id, None)
                self.documents.pop(uri, None)

        def reset_state(uri: str, version: int | None) -> LspDocument:
            """Reset document state for a new version.

            Always returns a LspDocument: if version isn't an
            integer, warn and keep the document as-is.
            """
            if state := self.documents.get(uri):
                if state.push_diags_timer:
                    state.push_diags_timer.cancel()
                # Clean up stashed items for this document
                for lean_id in state.stashed_items:
                    self.stash.pop(lean_id, None)
                if isinstance(version, int):
                    # Preserve inflight_pulls in streaming mode
                    old_pulls = (
                        state.inflight_pulls
                        if self.opts.stream_diagnostics
                        else {}
                    )
                    # Replace with fresh state, keeping the text mirror
                    state = LspDocument(
                        uri, version, state.text, state.language_id
                    )
                    state.inflight_pulls.update(old_pulls)
                    self.documents[uri] = state
                return state
            state = LspDocument(uri, version if isinstance(version, int) else 0)
            self.documents[uri] = state
            return state

        if method == 'textDocument/didClose':
            uri = params["textDocument"]["uri"]
            close_state(uri)
            await forward_all()
        elif method == 'textDocument/didOpen':
            uri = params["textDocument"]["uri"]
            state = reset_state(uri, params["textDocument"].get("version"))
            state.text = params["textDocument"].get("text", "")
            state.language_id = params["textDocument"].get("languageId", "")
            await forward_all()
            # In streaming mode, pull diagnostics from pull-capable servers
            if self.opts.stream_diagnostics:
                await self._pull_and_stream_diags(uri, state, False)
        elif method == 'textDocument/didChange':
            uri = params["textDocument"]["uri"]
            state = reset_state(uri, params["textDocument"].get("version"))
            await self._forward_did_change(
                state, params.get("contentChanges", [])
            )
            # In streaming mode, pull diagnostics from pull-capable servers
            if self.opts.stream_diagnostics:
                await self._pull_and_stream_diags(uri, state, True)
        elif method == 'textDocument/didSave':
            uri = params["textDocument"]["uri"]
            if (state := self.documents.get(uri)) and (
                (text := params.get('text')) is not None
            ):
                state.text = text

            await forward_all()
        elif method == 'workspace/didChangeConfiguration' and isinstance(
            params, dict
        ):
            for server in self.servers.values():
                await self.notify_server(
                    server,
                    method,
                    {
                        **params,
                        'settings': _rass_overlay(
                            params.get('settings'), server
                        ),
                    },
                )
        elif method == 'workspace/didChangeWatchedFiles' and (
            changes := params.get("changes")
        ):
            # One notification per server, with only its changes (§5.3)
            watches: dict[Server, list[Watch]] = {}
            for reg, ws in self.file_watchers.items():
                server = self.registrations[reg][0]
                watches.setdefault(server, []).extend(ws)
            for server, ws in watches.items():
                mine = [c for c in changes if _change_matches(c, ws)]
                if mine:
                    await self.notify_server(
                        server, method, {**params, 'changes': mine}
                    )
        elif (
            method == 'window/workDoneProgress/cancel'
            and isinstance(tok := params.get('token'), str)
            and (owned := self.progress.get(tok))
        ):
            # A server's token goes back to that server, as it was
            server, orig = owned
            await self.notify_server(server, method, {**params, 'token': orig})
        else:
            await forward_all()

    async def _forward_did_change(
        self, state: LspDocument, content_changes: JSON
    ) -> None:
        """Forward client didChange, translating sync kind per server.

        Full-sync servers get the whole text computed from our mirror;
        incremental servers get the client's changes verbatim, except
        that _RANGED_ONLY_SERVERS get a range-less change as a didClose
        followed by a didOpen of the new text.
        """
        old_text = state.text
        try:
            new_text = _apply_content_changes(old_text, content_changes)
        except (KeyError, IndexError, TypeError):
            warn(
                f"Malformed content changes for {state.uri}; dropping didChange"
            )
            return
        state.text = new_text

        # state.docver was bumped to this change's version by reset_state
        text_doc = {'uri': state.uri, 'version': state.docver}
        full_params = {
            'textDocument': text_doc,
            'contentChanges': [{'text': new_text}],
        }
        verbatim_params = {
            'textDocument': text_doc,
            'contentChanges': content_changes,
        }
        rangeless = any('range' not in c for c in content_changes)

        for server in self.servers.values():
            if server.sync_kind == 1:
                params = full_params
            elif rangeless and any(
                server.matches(f'^{re.escape(n)}$')
                for n in _RANGED_ONLY_SERVERS
            ):
                await self.notify_server(
                    server,
                    'textDocument/didClose',
                    {'textDocument': {'uri': state.uri}},
                )
                await self.notify_server(
                    server,
                    'textDocument/didOpen',
                    {
                        'textDocument': {
                            **text_doc,
                            'languageId': state.language_id,
                            'text': new_text,
                        }
                    },
                )
                continue
            else:
                params = verbatim_params
            await self.notify_server(server, 'textDocument/didChange', params)

    async def on_client_response(
        self,
        method: str,
        request_params: JSON,
        response_payload: JSON,
        is_error: bool,
        server: Server,
    ) -> None:
        """
        Handle client responses to server requests.
        """
        if (
            method == 'window/workDoneProgress/create'
            and is_error
            and isinstance(tok := request_params.get('token'), str)
            and self.progress.get(tok, (None,))[0] is server
        ):
            # The client refused the token: the server's later
            # $/progress for it goes verbatim (SPEC-core-protocol §4.2)
            del self.progress[tok]
        if method == 'client/registerCapability' and is_error:
            self._forget_registrations(request_params, server)
        if method == 'workspace/configuration' and not is_error:
            items = cast(list, response_payload)
            for i, item in enumerate(items):
                items[i] = _rass_overlay(item, server)

    async def on_server_request(
        self, method: str, params: JSON, source: Server
    ) -> DirectResponse | None:
        """
        Handle server requests to the client.

        Returns:
            DirectResponse to send immediately without forwarding, or
            None to forward the request normally
        """
        self._attribute(method, params, source)
        if (
            method == 'window/workDoneProgress/create'
            and isinstance(params, dict)
            and isinstance(tok := params.get('token'), (int, str))
        ):
            token = ns(self.index[id(source)], tok)
            self.progress[token] = (source, tok)
            params['token'] = token
        if method == "client/registerCapability" and isinstance(params, dict):
            self._register(params, source)
        elif (
            method == "client/unregisterCapability"
            and isinstance(params, dict)
            and not self._unregister(params, source)
        ):
            # Nothing of SOURCE's left to unregister (§4.1)
            return DirectResponse(payload=None)
        return None

    async def on_server_notification(
        self, method: str, params: JSON, source: Server
    ) -> None:
        """
        Handle server notifications and forward to client.
        """
        # Special handling for diagnostics
        if (
            method == 'textDocument/publishDiagnostics'
            and (uri := params.get('uri'))
            and (state := self.documents.get(uri))
        ):
            diagnostics = params.get('diagnostics', [])
            self._stash_diagnostics_data(diagnostics, source, state)
            _add_source_attribution(diagnostics, source)

            # Check version - drop stale diagnostics
            if (version := params.get('version')) and version != state.docver:
                return

            # In streaming mode, send diagnostics immediately without aggregation
            if self.opts.stream_diagnostics:
                # Add version if not present
                params['token'] = _stream_token(source)
                if 'version' not in params:
                    params['version'] = state.docver
                await self.notify_client('$/streamDiagnostics', params)
                return

            # Non-streaming mode: aggregation logic
            # Update aggregate with this server's diagnostics
            state.inflight_pushes[id(source)] = diagnostics

            # If already dispatched, decide whether to re-send or drop
            if state.push_dispatched:
                if self.opts.drop_tardy:
                    debug("Dropping tardy diagnostics")
                    return
                else:
                    debug(
                        "Re-sending enhanced aggregation for tardy diagnostics"
                    )
                    await self._publish_pushdiags(uri, state)
            elif self._pushdiags_complete(state):
                # All servers (push + pull) have responded, send immediately
                await self._publish_pushdiags(uri, state)
            # Check if this is the first diagnostic for this document
            elif len(state.inflight_pushes) == 1:
                # Start timeout task
                async def send_on_timeout():
                    await asyncio.sleep(
                        self.get_aggregation_timeout_ms(method) / 1000.0
                    )
                    # Else _publish_pushdiags cancels this very task,
                    # interrupting the write to the client
                    state.push_diags_timer = None
                    await self._publish_pushdiags(uri, state)

                state.push_diags_timer = asyncio.create_task(send_on_timeout())

            return
        elif (
            method == 'textDocument/publishDiagnostics'
            and self.opts.stream_diagnostics
        ):
            # no 'state' but still want to convert
            params['token'] = _stream_token(source)
            method = '$/streamDiagnostics'

        if (
            method == '$/progress'
            and isinstance(params, dict)
            and isinstance(tok := params.get('token'), (int, str))
            and (token := ns(self.index[id(source)], tok)) in self.progress
        ):
            params['token'] = token
            value = params.get('value')
            if isinstance(value, dict) and value.get('kind') == 'end':
                del self.progress[token]

        # Forward other notifications immediately
        self._attribute(method, params, source)
        await self.notify_client(method, params)

    def _attribute(self, method: str, params: JSON, source: Server) -> None:
        """Name the server in human-facing messages, when there is more
        than one to tell apart (SPEC-logging §7)."""
        if len(self.servers) >= 2:
            attribute_message(method, params, source.label)

    async def on_server_response(
        self,
        method: str | None,
        request_params: JSON,
        payload: JSON,
        is_error: bool,
        server: Server,
    ) -> None:
        """
        Handle server responses.
        """
        if not payload or is_error:
            return

        # Stash data fields in codeAction responses
        if (
            method == 'textDocument/codeAction'
            and (uri := request_params['textDocument']['uri'])
            and (doc_state := self.documents.get(uri))
        ):
            for action in cast(list, payload):
                self._stash_data(action, server, doc_state)
                if (command := action.get("command")) and (
                    command_name := command.get("command")
                    if isinstance(command, dict)
                    else command
                ):
                    self.commands_map[command_name] = server
        elif (
            method == 'textDocument/codeAction'
            and (uri := request_params['textDocument']['uri'])
            and (doc_state := self.documents.get(uri))
        ):
            for action in cast(list, payload):
                self._stash_data(action, server, doc_state)
        elif (
            method == 'textDocument/diagnostic'
            and (uri := request_params['textDocument']['uri'])
            and (doc_state := self.documents.get(uri))
        ):
            self._stash_diagnostics_data(
                payload.get('items', []), server, doc_state
            )
            doc_state.inflight_pulls[id(server)] = cast(
                str | int, payload.get("resultId")
            )
        elif (
            method == 'textDocument/completion'
            and (uri := request_params.get('textDocument', {}).get('uri'))
            and (doc_state := self.documents.get(uri))
        ):
            items = (
                payload
                if isinstance(payload, list)
                else payload.get('items', [])
            )
            for item in cast(list, items):
                self._stash_data(item, server, doc_state)

        # Extract server name and capabilities from initialize response
        if method == 'initialize':
            if isinstance(info := payload.get('serverInfo'), dict):
                server.server_info = info
            caps = payload.get('capabilities', {})
            server.caps = caps.copy() if caps else {}

            # Parse text sync kind for per-server didChange translation
            if sync := caps.get('textDocumentSync'):
                server.sync_kind = (
                    sync.get('change') if isinstance(sync, dict) else sync
                )

            # index the commands of "executeCommandProvider"
            if (p := caps.get("executeCommandProvider")) and (
                cmds := p.get("commands")
            ):
                for c in cmds:
                    self.commands_map[c] = server

            # In streaming mode, remove diagnosticProvider from the merged caps
            # (but keep it in server.caps for our internal use)
            if self.opts.stream_diagnostics and caps:
                caps.pop('diagnosticProvider', None)

    def get_aggregation_timeout_ms(self, method: str | None) -> int:
        """
        Get timeout in milliseconds for this aggregation.
        """
        if method == 'textDocument/publishDiagnostics':
            return 1000
        # Servers can take long to start, and one that misses initialize
        # is ignored for the whole session
        if method == 'initialize':
            return self.opts.initialize_timeout_ms
        return 3000

    def process_responses(
        self,
        method: str,
        items: list[PayloadItem],
    ) -> tuple[JSON | list, bool]:
        """
        Aggregate payloads (which may be only one!)
        Returns tuple of (aggregate payload, is_error).
        """

        def reduce_maybe(items, fn, initial):
            """Reduce items, or return single payload directly if only one."""
            if len(items) == 1:
                return items[0].payload
            return reduce(fn, items, initial)

        # Error precedence (SPEC-core-protocol §3.5)
        error, dropped = pick_error(
            items, [s.label for s in self.servers.values()]
        )
        for d in dropped:
            debug(f'[{d.server.label}] dropped error for {method}: {d.payload}')
        if error is not None:
            return (error, True)

        # Otherwise, skip errors and aggregate successful responses
        items = [item for item in items if (not item.is_error) and item.payload]

        if method in (
            'textDocument/definition',
            'textDocument/typeDefinition',
            'textDocument/implementation',
            'textDocument/declaration',
            'textDocument/references',
        ):
            res = reduce_maybe(
                items,
                lambda acc, item: self._merge_locations(
                    acc, cast(JSON, item.payload), item.server
                ),
                [],
            )

        elif method == 'textDocument/diagnostic':
            all_items = []
            for item in items:
                p = cast(JSON, item.payload)
                diagnostics = p.get('items', [])
                _add_source_attribution(diagnostics, item.server)
                all_items.extend(diagnostics)
            # FIXME: JT@2026-01-05: we elide any 'resultId', which
            # means we're missing out on that optimization.  Not too
            # serious if we can convince the client to support
            # streaming, which should support 'resultId'.
            res = {'items': all_items, 'kind': "full"}

        elif method == 'textDocument/codeAction':
            res = reduce_maybe(
                items,
                lambda acc, item: acc + (cast(list, item.payload) or []),
                [],
            )

        elif method == 'textDocument/completion':

            def normalize(x):
                return x if isinstance(x, dict) else {'items': x}

            # FIXME: Deep merging CompletionList properties is wrong
            # for many fields (e.g., isIncomplete should probably be OR'd)
            res = reduce_maybe(
                items,
                lambda acc, item: dmerge(acc, normalize(item.payload)),
                {},
            )

        elif method == 'initialize':
            res = reduce_maybe(
                items,
                lambda acc, item: self._merge_initialize_payloads(
                    acc, cast(JSON, item.payload), item.server
                ),
                {},
            )
            res = cast(JSON, res)

            # In streaming mode, advertise our custom streaming capability
            if self.opts.stream_diagnostics:
                res['capabilities']['$streamingDiagnosticsProvider'] = True

            # Decide the text sync kind advertised to the client (#55).
            # Prefer incremental when any server needs it; didChange is
            # translated per server in _forward_did_change.
            kinds = {s.sync_kind for s in self.servers.values()} - {None, 0}
            if (
                kinds
                and (caps := cast(JSON, res.get('capabilities')))
                and (sync := caps.get('textDocumentSync'))
            ):
                chosen = 2 if 2 in kinds else 1
                caps['textDocumentSync'] = (
                    {**sync, 'change': chosen}
                    if isinstance(sync, dict)
                    else {'change': chosen, 'openClose': True}
                )

        elif method == 'shutdown':
            res = {}

        else:
            payloads = [item.payload for item in items]
            if len(payloads) == 1:
                res = payloads[0]
            elif payloads and all(isinstance(p, list) for p in payloads):
                res = [x for p in payloads for x in cast(list, p)]
            else:
                res = reduce(
                    dmerge, [p for p in payloads if isinstance(p, dict)], {}
                )

        return (res, False)

    def process_request(
        self, method: str, params: JSON, server: Server
    ) -> JSON | None:
        """Called just before request is forwarded to a specific server.

        Return the params to send to this server, or None for no params."""
        if (
            method == 'textDocument/codeAction'
            and (context := params.get('context'))
            and (diags := context.get('diagnostics'))
        ):
            # TODO: as a further optimization we could use the stashed
            # data prevent that context diagnostics from other sources
            # don't travel as context.
            for d in diags:
                if _is_stash_id(lean_id := d.get('data')) and (
                    stashed := self.stash.get(lean_id)
                ):
                    _, orig_data, _ = stashed
                    d['data'] = orig_data

        if method == 'initialize' and (
            init_opts := params.get('initializationOptions')
        ):
            params = {
                **params,
                'initializationOptions': _rass_overlay(init_opts, server),
            }

        return params

    def _merge_initialize_payloads(
        self, aggregate: JSON, payload: JSON, source: Server
    ) -> JSON:
        """Merge initialize response payloads (result objects)."""

        # Determine if this response is from primary
        primary_payload = source == self.primary

        # Merge capabilities by iterating through all keys
        res = aggregate.get('capabilities', {})
        new = payload.get('capabilities', {})

        for cap, newval in new.items():
            if res.get(cap) is None or (
                is_scalar(res.get(cap)) and not is_scalar(newval)
            ):
                res[cap] = newval
            elif (
                isinstance(res.get(cap), dict)
                and isinstance(newval, dict)
                and cap not in ["semanticTokensProvider"]
            ):
                # FIXME: This generic merging needs work. For example,
                # if one server has hoverProvider: true and another
                # has hoverProvider: {"workDoneProgress": true}, the
                # result should be {"workDoneProgress": false} to
                # retain the truish value while not announcing a
                # capability that one server doesn't support. However,
                # the correct merging strategy likely varies per
                # capability.
                res[cap] = dmerge(res.get(cap), newval)

        aggregate['capabilities'] = res

        # Merge serverInfo
        s_info = payload.get('serverInfo', {})
        if s_info:

            def merge_field(field: str, s: str) -> str:
                merged_info = aggregate.get('serverInfo', {})
                cur = merged_info.get(field, '')
                new = s_info.get(field, '')

                if not (cur and new):
                    return new or cur

                return f"{new}{s}{cur}" if primary_payload else f"{cur}{s}{new}"

            aggregate['serverInfo'] = {
                'name': merge_field('name', '+'),
                'version': merge_field('version', ','),
            }
        # Return the mutated aggregate
        return aggregate

    def _merge_locations(
        self, aggregate: list[JSON], payload: JSON | list[JSON], source: Server
    ) -> list[JSON]:
        if isinstance(payload, dict):
            payload = [payload]

        def to_location_link(value: JSON) -> JSON | None:
            if "targetUri" in value:
                return value
            # Location -> LocationLink
            elif (uri := value.get('uri')) and (range := value.get('range')):
                return {
                    "targetUri": uri,
                    "targetSelectionRange": range,
                    "targetRange": range,
                }
            else:
                return None

        def location_link_equal(l1: JSON, l2: JSON) -> bool:
            return l1["targetSelectionRange"] == l2["targetSelectionRange"]

        result = []
        for v in payload:
            v = to_location_link(v)
            if v and not any(
                location_link_equal(v, other) for other in aggregate
            ):
                result.append(v)

        return aggregate + result

    def _stash_data(
        self, payload: JSON, server: Server, doc_state: LspDocument
    ):
        """Stash data field with lean identifier.  Mutate payload."""
        # Stash original data (or None) and server, replace with lean id
        original_data = payload.get('data')
        lean_id = id(payload)
        self.stash[lean_id] = (payload, original_data, server)
        payload['data'] = lean_id

        # Track lean_id in document state for cleanup
        doc_state.stashed_items.add(lean_id)

    def _pushdiags_complete(self, state: LspDocument) -> bool:
        """Check if diagnostic aggregation is complete for a document."""
        # Don't send empty aggregations - need at least one push diagnostic
        if not state.inflight_pushes:
            return False
        # Aggregation is complete when union of push diagnostics and inflight pulls covers all servers
        return (
            state.inflight_pushes.keys() | state.inflight_pulls.keys()
        ) == self.servers.keys()

    async def _publish_pushdiags(self, uri: str, state: LspDocument) -> None:
        """Send aggregated diagnostics to the client."""
        state.push_dispatched = True
        if state.push_diags_timer:
            state.push_diags_timer.cancel()

        await self.notify_client(
            'textDocument/publishDiagnostics',
            {
                'uri': uri,
                'version': state.docver,
                'diagnostics': reduce(
                    lambda acc, diags: acc + (cast(list, diags) or []),
                    state.inflight_pushes.values(),
                    [],
                ),
            },
        )

    async def _pull_and_stream_diags(self, orig_uri, state, include_neighbours):
        """Pull from diagnosticProvider servers and push to client.
        uri is the URI that motivated this.
        """

        async def doit(server: Server, uri: str, state: LspDocument):
            docver = state.docver
            # The first pull, then a bounded retrigger (§7.2)
            for delay in (None, *RETRIGGER_DELAYS_S):
                if delay is not None:
                    await asyncio.sleep(delay)
                    if self.documents.get(uri) is not state or (
                        state.docver != docver
                    ):
                        debug(f'[{server.label}] not re-pulling {uri}: changed')
                        return
                req: dict[str, Any] = {'textDocument': {'uri': uri}}
                # Only a server's resultId; never the int sentinel
                prev_id = state.inflight_pulls.get(id(server))
                if isinstance(prev_id, str):
                    req['previousResultId'] = prev_id
                try:
                    is_error, pull_response = await self.request_server(
                        server, 'textDocument/diagnostic', req
                    )
                except asyncio.TimeoutError:
                    debug(f'[{server.label}] pull of {uri} timed out')
                    return
                if not is_error:
                    break
                if not _retrigger(pull_response):
                    return
            else:
                debug(
                    f'[{server.label}] giving up pulling {uri} after '
                    f'{len(RETRIGGER_DELAYS_S)} retries'
                )
                return

            if pull_response:
                resultId = pull_response.get("resultId")
                state.inflight_pulls[id(server)] = cast(str | int, resultId)
                kind = pull_response.get('kind')
                diagnostics = pull_response.get('items', [])
                # The client keeps a neighbour's diagnostics while its
                # version doesn't change, so an unchanged report would
                # only make it re-report the same diagnostics.
                if kind == 'unchanged' and uri != orig_uri:
                    return
                self._stash_diagnostics_data(diagnostics, server, state)
                _add_source_attribution(diagnostics, server)
                # Send as streamDiagnostics notification
                params = {
                    'uri': uri,
                    'version': state.docver,
                    'token': _stream_token(server),
                    'kind': kind,
                }
                if diagnostics:
                    params['diagnostics'] = diagnostics
                await self.notify_client('$/streamDiagnostics', params)

        for server in self.servers.values():
            if not server.supports('diagnosticProvider'):
                continue
            # Use as background task to avoid blocking other
            # servers.
            asyncio.create_task(doit(server, orig_uri, state))
            # Neighbours can only change if the server's diagnostics
            # depend on other files.
            provider = server.caps.get('diagnosticProvider')
            inter_file = (
                provider.get('interFileDependencies', True)
                if isinstance(provider, dict)
                else True
            )
            if include_neighbours and inter_file:
                for uri, other in self.documents.items():
                    if uri != orig_uri:
                        asyncio.create_task(doit(server, uri, other))

    def _stash_diagnostics_data(self, diags, source, state):
        for diag in diags:
            self._stash_data(diag, source, state)


def _utf16_offset(s: str, u16_index: int) -> int:
    """Convert a UTF-16 code unit offset to a Python string index.

    LSP positions are UTF-16 code unit offsets (rass forces
    positionEncodings to utf-16); Python indexes by code point."""
    if u16_index <= 0:
        return 0
    if s[:u16_index].isascii():
        # ASCII fast path: offsets coincide
        return min(u16_index, len(s))
    units = 0
    for i, c in enumerate(s):
        if units >= u16_index:
            return i
        units += 2 if ord(c) > 0xFFFF else 1
    return len(s)


def _lsp_position(text: str, pos: JSON) -> int:
    """Python index for an LSP position (UTF-16 line/character).

    Positions beyond the document are clamped to the document end
    (same as VSCode's TextDocument.offsetAt)."""
    line_start = 0
    for _ in range(cast(int, pos['line'])):
        nl = text.find('\n', line_start)
        if nl < 0:
            return len(text)
        line_start = nl + 1
    nl = text.find('\n', line_start)
    line_text = text[line_start:] if nl < 0 else text[line_start:nl]
    return line_start + _utf16_offset(line_text, cast(int, pos['character']))


def _apply_content_changes(text: str, changes: JSON) -> str:
    """Apply LSP didChange contentChanges to text, returning new text.

    Changes are sequential state changes: c1 is computed on the
    original state, c2 on the state after c1, and so on.  A change
    without a 'range' replaces the whole document."""
    for change in cast(list, changes):
        new = change.get('text', '')
        if (r := change.get('range')) is None:
            text = new
            continue
        start = _lsp_position(text, r['start'])
        end = _lsp_position(text, r['end'])
        text = text[:start] + new + text[end:]
    return text


def _add_source_attribution(diags, server):
    for d in diags:
        if 'source' not in d:
            d['source'] = server.name


# Notification features rass forwards or filters itself, so servers
# may register them dynamically (SPEC-core-protocol §6)
_KEEP_DYNAMIC = frozenset(
    {
        ('workspace', 'didChangeWatchedFiles'),
        ('workspace', 'didChangeConfiguration'),
    }
)


def _strip_dynamic_registration(node: object, path: tuple = ()) -> None:
    """Set every dynamicRegistration: true under NODE to false, in
    place, except under _KEEP_DYNAMIC."""
    if isinstance(node, list):
        for item in node:
            _strip_dynamic_registration(item, path)
    if not isinstance(node, dict) or path in _KEEP_DYNAMIC:
        return
    if node.get('dynamicRegistration') is True:
        node['dynamicRegistration'] = False
    for key, value in node.items():
        _strip_dynamic_registration(value, (*path, key))


def _process_watcher(watcher: JSON) -> Watch | None:
    """An LSP FileSystemWatcher as (pattern, base path or None, kind
    mask), or None if malformed."""
    glob_pattern = watcher.get("globPattern")
    kind = watcher.get("kind", 7)
    if not isinstance(kind, int) or isinstance(kind, bool):
        kind = 7
    if isinstance(glob_pattern, str) and glob_pattern:
        return (glob_pattern, None, kind)
    if not isinstance(glob_pattern, dict):
        return None
    # A RelativePattern; baseUri is a URI or a WorkspaceFolder
    base_uri = glob_pattern.get("baseUri")
    pattern = glob_pattern.get("pattern")
    if isinstance(base_uri, dict):
        base_uri = base_uri.get("uri")
    if not isinstance(base_uri, str) or not isinstance(pattern, str):
        return None
    base_parsed = urlparse(base_uri)
    if base_parsed.scheme != "file" or not pattern:
        return None  # Only file:// URIs
    return (pattern, unquote(base_parsed.path), kind)


def _change_matches(change: object, watches: list[Watch]) -> bool:
    """Whether a FileEvent matches one of WATCHES, by path and kind."""
    if not isinstance(change, dict) or not isinstance(
        uri := change.get("uri"), str
    ):
        return False
    bit = watch_mask(change.get("type"))
    return any(
        bit & mask and _uri_matches_pattern(uri, pattern, base)
        for pattern, base, mask in watches
    )


def _uri_matches_pattern(
    uri: str, pattern: str, base: str | None = None
) -> bool:
    """Check if a file URI matches a glob pattern (see glob_matches)."""
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        return False

    try:
        return glob_matches(pattern, unquote(parsed.path), base)
    except Exception:  # noqa: BLE001 (any bad pattern: forward)
        # Pattern matching error - be conservative and forward
        return True
