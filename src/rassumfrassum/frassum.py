"""
LSP-specific message routing and merging logic.
"""

import asyncio
import copy
import os
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, ClassVar, cast
from urllib.parse import quote, unquote, urlparse

from .docfilter import (
    LANGUAGE_ALIASES,
    DocKey,
    Selector,
    excluded_untracked,
    handles,
    match_diag,
)
from .json import JSON
from .logsetup import attribute_message
from .merge import (
    CAP_MERGES,
    MERGES,
    NORMALISERS,
    MergeCtx,
    add_source_attribution,
    dig,
    is_empty,
    merge_first,
    merge_generic,
)
from .protocol import (
    REQUEST_FAILED,
    SERVER_CANCELLED,
    ns,
    pick_error,
    watch_mask,
)
from .serverspec import ServerSpec, default_label, supported
from .stash import (
    MISSING,
    TOKEN_KEY,
    DiagIndex,
    ResolveStash,
    fingerprint,
    token_of,
)
from .strategy import (
    CAP_METHODS,
    GRACE_FAMILIES,
    HOVER_GRACE_MS,
    METHODS,
    NO_ROUTES,
    MethodSpec,
    Routes,
    Strategy,
    Word,
    empty_reply,
    known,
)
from .strategy import method_spec as _method_spec
from .util import (
    debug,
    dmerge,
    glob_matches,
    info,
    is_scalar,
    warn,
)

# The pre-merge.py name, which test/server-identity imports
_add_source_attribution = add_source_attribution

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
    # Set once the server has died, and its cause (SPEC-CI §1)
    dead: bool = False
    death: str | None = None

    @property
    def label(self) -> str:
        return self.spec.label

    @property
    def display_name(self) -> str:
        """serverInfo.name if the server sent one, else the label."""
        name = dig(self.server_info, 'name')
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
    """A document the client opened (or rass first saw), as tracked."""

    uri: str
    docver: int
    text: str = ""
    language_id: str = ""
    inflight_pushes: dict[int, list] = field(
        default_factory=dict
    )  # server_id -> diagnostics
    push_diags_timer: asyncio.Task | None = None
    push_dispatched: bool = False
    inflight_pulls: dict[int, str | int] = field(
        default_factory=dict
    )  # server_id -> previousResultId
    # server_id -> its last full pull report's items
    pulled: dict[int, list] = field(default_factory=dict)
    # id(Server)s given the document, fixed at first sight (doc-filters)
    servers: set[int] = field(default_factory=set)


@dataclass
class PayloadItem:
    """One server's reply to an aggregated request."""

    payload: JSON | list
    server: Server
    is_error: bool


@dataclass
class DirectResponse:
    """A hook's answer to a message, sent instead of forwarding it."""

    payload: Any  # a result may be null
    is_error: bool = False


# Incremental servers that reject range-less didChange contentChanges
# (matched by serverInfo.name).  Resync them by reopening (#55).
_RANGED_ONLY_SERVERS = frozenset({'Ruby LSP'})


def _ranged_only(server: Server) -> bool:
    """Whether one of SERVER's names is in _RANGED_ONLY_SERVERS."""
    return not _RANGED_ONLY_SERVERS.isdisjoint(server.aliases())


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


# The resolves routed by token: their parents' rows set `wrap`
_TOKEN_RESOLVES = frozenset(
    m for m, spec in METHODS.items() if spec.strategy is Strategy.ORIGIN
)


def _doc_uri(params: JSON | None) -> str | None:
    """The document PARAMS is about: textDocument.uri, else item.uri
    (callHierarchy/*, typeHierarchy/* follow-ups and their pair
    lookups).  None for advertisement and workspace/* params."""
    if not isinstance(params, dict):
        return None
    for key in ('textDocument', 'item'):
        d = params.get(key)
        if isinstance(d, dict) and isinstance(u := d.get('uri'), str):
            return u
    return None


def _token_routed(method: str, params: JSON | None) -> bool:
    """Whether METHOD with PARAMS is a resolve routed by token."""
    return method in _TOKEN_RESOLVES or (
        method.endswith('resolve')
        and isinstance(params, dict)
        and token_of(params.get('data')) is not None
    )


class RouteTargetDead(Exception):
    """A LABEL route names a server that has died (SPEC-RA §1)."""

    def __init__(self, label: str):
        super().__init__(label)
        self.label = label


def _completion_trigger(targets: list[Server], params: JSON) -> list[Server]:
    """Fan-out completion: the servers whose triggerCharacters hold
    the request's triggerCharacter, if it has one."""
    k = dig(params, 'context', 'triggerCharacter')
    if not k:
        return targets
    return [
        s
        for s in targets
        if k in (dig(s.caps, 'completionProvider', 'triggerCharacters') or [])
    ]


def _chars(opts: Any, key: str) -> list:
    v = dig(opts, key)
    return v if isinstance(v, list) else []


def _signature_trigger(targets: list[Server], params: JSON) -> list[Server]:
    """Fan-out signatureHelp: the servers whose trigger or retrigger
    characters hold the request's triggerCharacter; all of them if
    none does (SPEC-RA §3)."""
    k = dig(params, 'context', 'triggerCharacter')
    if not k:
        return targets
    picked = [
        s
        for s in targets
        if k
        in _chars(
            sp := s.caps.get('signatureHelpProvider'), 'triggerCharacters'
        )
        or k in _chars(sp, 'retriggerCharacters')
    ]
    return picked or targets


# MethodSpec.prefilter -> filter over fan-out targets (SPEC-RA §1 step 2)
PREFILTERS: dict[str, Callable[[list[Server], JSON], list[Server]]] = {
    'completion-trigger': _completion_trigger,
    'signature-trigger': _signature_trigger,
}


def _merge_by_rank(vals: list[Any]) -> Any:
    """A capability without a rule: the highest-ranked value, objects
    deep-merged under it, an object preferred over a scalar."""
    res: Any = None
    for v in vals:
        if not supported(v):
            continue
        if res is None or (is_scalar(res) and not is_scalar(v)):
            res = v
        elif isinstance(res, dict) and isinstance(v, dict):
            res = dmerge(res, v)
    return res


class LspLogic:
    """Decide on message routing and response aggregation.

    Hook rule (SPEC-core-protocol §1.5).  Client hooks run in client
    order, in the dispatcher: anything they await delays every later
    client message, 'shutdown' and '$/cancelRequest' included.  A hook
    may await notify_client, notify_server or another cheap write.  It
    must not await request_server or request_client: a hook that needs
    a reply spawns a task for it (as Vue3Logic does with _broker).
    The dispatcher cannot deadlock only under this rule."""

    # Route words (preset-routing fills it; SPEC-RA §2)
    routes: Routes = NO_ROUTES
    # False: hover and signatureHelp go to the primary only (R9)
    merge_hover: bool = True
    # Families a subclass handles in on_client_request itself (R10)
    intercepts: frozenset[str] = frozenset()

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
        self.primary = servers[0]
        # Launch order, primary first: rank for routing and merges
        self.ordered: list[Server] = list(servers)
        self._rank: dict[int, int] = {id(s): i for i, s in enumerate(servers)}
        # Sticky owners fixed at initialize: owner_key -> server
        self.owners: dict[str, Server] = {}
        # The client's initialize capabilities, as it sent them
        self.client_caps: JSON = {}
        self._init_munged = False
        # The request being dispatched goes to these, by rank: rassum
        # sets it before calling process_request for each
        self.targets: list[Server] = []
        # rassum's count of live aggregations, for stats()
        self.aggregation_count: Callable[[], int] = lambda: 0
        self.notify_client = notify_client
        self.request_client = request_client
        self.request_server = request_server
        self.notify_server = notify_server
        # The same notification to several servers; rassum installs
        # one that encodes it once
        self.notify_servers: Callable[
            [list[Server], str, JSON], Awaitable[None]
        ] = self._notify_each
        self.opts = opts
        # URI -> LspDocument
        self.documents: dict[str, LspDocument] = {}
        # id(Server) -> Server
        self.servers: dict[int, Server] = {id(s): s for s in servers}
        self.by_label: dict[str, Server] = {s.label: s for s in servers}
        # (route key, label) pairs already logged as absent
        self._absent: set[tuple[str, str]] = set()
        # Launch index, for namespacing (SPEC-core-protocol §4)
        self.index: dict[int, int] = {id(s): i for i, s in enumerate(servers)}
        # Server progress tokens: ns token -> (server, original token)
        self.progress: dict[str, tuple[Server, int | str]] = {}
        # ...of which a begin reached the client
        self.progress_begun: set[str] = set()
        # server id -> URIs without document state whose last raw
        # publish from it was non-empty (SPEC-crash-isolation §2 #11)
        self.raw_diag_uris: dict[int, set[str]] = {}
        # Per server: URI -> version of its last $/streamDiagnostics
        self.streamed: dict[int, dict[str, Any]] = {}
        # Diagnostics' original data, by fingerprint (SPEC-RA §8)
        self.diag_index = DiagIndex()
        # Resolve tokens (SPEC-RA §7)
        self.resolve_stash = ResolveStash()
        self.commands_map: dict[str, Server] = {}
        # doc-filters: matching-only aliases; languageIds warned about
        self.aliases: dict[str, str] = LANGUAGE_ALIASES | (
            getattr(opts, 'language_aliases', None) or {}
        )
        self._unknown_langs: set[str] = set()
        # Server diagnostics dropped by doc-filters' rules and hook
        self.ignored_diagnostics = 0
        self._hook_warned: set[int] = set()  # diagnostic_filter raised
        # command -> label of its dead owner (SPEC-RA §9, D-23);
        # crash-isolation fills it
        self.command_tombstones: dict[str, str] = {}
        # ns registration id -> (server, original id, method, options)
        self.registrations: dict[str, tuple[Server, object, str, object]] = {}
        # ns registration id -> its watchers
        self.file_watchers: dict[str, list[Watch]] = {}

    def bury_commands(self, server: Server) -> None:
        """SERVER died: its commands become tombstones (SPEC-RA §9)."""
        for cmd, owner in list(self.commands_map.items()):
            if owner is server:
                del self.commands_map[cmd]
                self.command_tombstones[cmd] = server.label

    def drop_registrations(self, server: Server) -> list[JSON]:
        """SERVER died: forget its registrations and watchers.  The
        unregisterations to send: those whose method the client
        registers dynamically (never Kate's)."""
        unregs: list[JSON] = []
        for reg_id in self.registrations_of(server):
            _, _, method, _ = self.registrations.pop(reg_id)
            self.file_watchers.pop(reg_id, None)
            if self._client_registers(method):
                unregs.append({'id': reg_id, 'method': method})
        return unregs

    def _client_registers(self, method: str) -> bool:
        """Whether the client advertised dynamicRegistration for
        METHOD, in the capabilities it sent."""
        area, _, name = method.partition('/')
        if area == 'textDocument' and name in _SYNC_METHODS:
            name = 'synchronization'
        return dig(self.client_caps, area, name, 'dynamicRegistration') is True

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

    def end_progress(self, server: Server) -> list[str]:
        """SERVER died: forget its tokens.  Those to end at the
        client: the begun ones; the others were never shown."""
        ended = []
        for token in self.progress_tokens_of(server):
            del self.progress[token]
            if token in self.progress_begun:
                self.progress_begun.discard(token)
                ended.append(token)
        return ended

    async def drop_server_diagnostics(self, server: Server) -> None:
        """SERVER died: take it out of every document's aggregation;
        republish where it had something, or where it alone was
        awaited (SPEC-crash-isolation §2 #10)."""
        self.diag_index.drop_server(server)
        for uri, state in list(self.documents.items()):
            pushed = state.inflight_pushes.pop(id(server), None)
            state.inflight_pulls.pop(id(server), None)
            state.pulled.pop(id(server), None)
            if pushed or (
                not state.push_dispatched and self._pushdiags_complete(state)
            ):
                await self._publish_pushdiags(uri, state)
        # Streamed: empty each URI under its token (§2 #12)
        for uri, ver in sorted(self.streamed.pop(id(server), {}).items()):
            if state := self.documents.get(uri):
                ver = state.docver
            await self.notify_client(
                '$/streamDiagnostics',
                {
                    'uri': uri,
                    **({} if ver is None else {'version': ver}),
                    'token': _stream_token(server),
                    'diagnostics': [],
                },
            )
        # Raw-forwarded: clear what only it had flagged (§2 #11)
        mine = self.raw_diag_uris.pop(id(server), set())
        for uri in sorted(mine - set(self.documents)):
            if not any(uri in u for u in self.raw_diag_uris.values()):
                await self.notify_client(
                    'textDocument/publishDiagnostics',
                    {'uri': uri, 'diagnostics': []},
                )

    def server(self, label: str) -> Server | None:
        """The server labelled LABEL, if any."""
        return self.by_label.get(label)

    async def on_client_request(
        self, method: str, params: JSON, servers: list[Server]
    ) -> list[Server] | DirectResponse:
        """The SERVERS (primary first) METHOD goes to, or a
        DirectResponse answering it here."""
        spec = self.method_spec(method)
        if spec.strategy is Strategy.ORIGIN and _token_routed(method, params):
            return self._route_resolve(method, spec, params)

        # A dead owner's command fails, reaching nobody (SPEC-RA §9)
        if spec.strategy is Strategy.CMD and isinstance(params, dict):
            cmd = params.get('command')
            dead = (
                self.command_tombstones.get(cmd)
                if isinstance(cmd, str)
                else None
            )
            if dead is not None:
                return DirectResponse(
                    payload={
                        'code': REQUEST_FAILED,
                        'message': f"[rass] command '{cmd}' belonged to "
                        f'{dead}, which exited',
                    },
                    is_error=True,
                )

        # The pipeline (SPEC-RA §1)
        cands = self.candidates(method, spec, params)
        try:
            targets = self.select_targets(method, spec, cands, params)
        except RouteTargetDead as e:
            return DirectResponse(
                payload={
                    'code': REQUEST_FAILED,
                    'message': f'[rass] {e.label} exited',
                },
                is_error=True,
            )

        if not targets:
            # Nobody to ask: the method's EMPTY reply (SPEC-RA §4)
            return DirectResponse(payload=empty_reply(spec, params))
        return targets

    def _route_resolve(
        self, method: str, spec: MethodSpec, params: JSON
    ) -> list[Server] | DirectResponse:
        """Where a resolve goes (SPEC-RA §7): the item's origin if it
        can resolve; on a miss the only server that can; else an echo.
        process_request shapes the params."""
        parent = self.method_spec(spec.pair or '')
        cap = f'{parent.cap}.resolveProvider'
        resolvers = [
            s for s in self.candidates(method, spec, params) if s.supports(cap)
        ]
        entry = self.resolve_stash.lookup(params.get('data'))
        if entry is not None:
            if entry.server in resolvers:
                return [entry.server]
        elif len(resolvers) == 1:
            return resolvers
        return DirectResponse(payload=params)

    def _munge_initialize(self, params: JSON) -> None:
        """Rewrite the client's initialize params for the servers."""
        # The servers' parent is rass: a server that watches
        # processId must watch us, not the editor (§2.7)
        params['processId'] = os.getpid()
        # Kate resolves symlinks in the root but not in document URIs
        # (§2.8)
        if getattr(self.opts, 'home_spelled_root', False):
            _home_spelled_roots(params)
        caps = params.setdefault('capabilities', {})
        doc_caps = caps.setdefault('textDocument', {})
        if doc_caps.pop('$streamingDiagnostics', None):
            self.opts.stream_diagnostics = True

            info("Client requested streaming diagnostics mode")

        # Servers advertise statically what rass routes (§6)
        _strip_dynamic_registration(caps)

        # Force UTF-16 encoding to avoid position mismatches (#8)
        if g := caps.get('general'):
            g['positionEncodings'] = ['utf-16']

        if self.opts.stream_diagnostics:
            # TODO: also force versionSupport in the
            # publishDiagnostics cap.
            doc_caps['diagnostic'] = {'dynamicRegistration': False}

    # The pipeline hooks (CONVENTIONS §Interfaces)

    def method_spec(self, method: str) -> MethodSpec:
        """METHOD's row of the METHODS table."""
        return _method_spec(method)

    def admits(self, server: Server, method: str, params: JSON | None) -> bool:
        """Whether SERVER may receive METHOD with PARAMS at all.
        PARAMS None means advertisement.  Subclasses chain to it."""
        # SPEC-crash-isolation §3: liveness first (doc-filters adds
        # its document clause after it)
        if server.dead:
            return False
        # A pull for a document the client has not opened (SPEC-RA §3)
        if (
            method == 'textDocument/diagnostic'
            and params is not None
            and self._pull_state(params) is None
        ):
            return False
        # SPEC-doc-filters §4: the document clause
        uri = _doc_uri(params)
        if uri is None:
            return True
        if (state := self.documents.get(uri)) is not None:
            return id(server) in state.servers
        # Never opened (peek, definition preview): fail open, unless
        # a pattern/scheme exclude matches
        return not excluded_untracked(self._selector(server), uri)

    @staticmethod
    def _selector(server: Server) -> Selector | None:
        doc = server.spec.doc
        return doc.selector if doc is not None else None

    def _open_set(self, uri: str, language_id: str) -> set[int]:
        """The servers given URI opened as LANGUAGE_ID (§3); warn
        once per languageId when there are none."""
        key = DocKey(uri, language_id)
        out = {
            id(s)
            for s in self.ordered
            if handles(self._selector(s), key, self.aliases)
        }
        if not out and language_id not in self._unknown_langs:
            self._unknown_langs.add(language_id)
            warn(f"no server handles languageId '{language_id}' (uri {uri})")
        return out

    def _untracked_set(self, uri: str) -> set[int]:
        """First sight of URI without a didOpen: every server whose
        pattern/scheme excludes do not match it (§3, §4)."""
        return {
            id(s)
            for s in self.ordered
            if not excluded_untracked(self._selector(s), uri)
        }

    def doc_servers(self, state: LspDocument) -> list[Server]:
        """STATE's servers, in server order (never set order)."""
        return [s for s in self.ordered if id(s) in state.servers]

    def _pull_state(self, params: JSON) -> LspDocument | None:
        """The open document a pull-diagnostics PARAMS is about."""
        uri = dig(params, 'textDocument', 'uri')
        return self.documents.get(uri) if isinstance(uri, str) else None

    def candidates(
        self, method: str, spec: MethodSpec, params: JSON | None
    ) -> list[Server]:
        """Servers in launch order that admit METHOD and support its
        capability."""
        return [
            s
            for s in self.ordered
            if self.admits(s, method, params)
            and (spec.cap is None or s.supports(spec.cap))
            and (params is None or _file_ops_match(s, spec.cap, params))
        ]

    def select_targets(
        self,
        method: str,
        spec: MethodSpec,
        cands: list[Server],
        params: JSON | None,
    ) -> list[Server]:
        """The servers METHOD goes to, out of CANDS: the route word
        if one applies, else SPEC's strategy.  Raise RouteTargetDead
        for a LABEL route to a dead server."""
        # Raw method keys too: family-less methods (§1, §2 step 1)
        word = self.routes.word(method, params)
        if (
            word is None
            and not self.merge_hover
            and spec.family in ('hover', 'signature-help')
        ):
            word = 'primary'
        if word is not None:
            targets = self._apply_word(word, spec, cands)
            if isinstance(word, tuple):
                self._note_absent(spec.family or method, word)
        else:
            targets = self._default_targets(method, spec, cands, params)
        if (narrow := getattr(self.routes, 'narrow', None)) is not None:
            # codeActionKinds overlap, while a kinds route is active
            targets = narrow(method, params, targets)
        if spec.prefilter and len(targets) > 1 and params is not None:
            targets = PREFILTERS[spec.prefilter](targets, params)
        return targets

    def _apply_word(
        self, word: Word, spec: MethodSpec, cands: list[Server]
    ) -> list[Server]:
        """The single definition of each route word (SPEC-RA §2)."""
        if word == 'none':
            return []
        if word == 'primary':
            return cands[:1]
        if word in ('first', 'all'):
            return cands[:1] if spec.single else list(cands)
        labels = set(word)
        picked = [s for s in cands if s.label in labels]
        if not picked:
            for label in word:
                if (s := self.by_label.get(label)) is not None and s.dead:
                    raise RouteTargetDead(label)
        return picked[:1] if spec.single else picked

    def _note_absent(self, key: str, labels: tuple[str, ...]) -> None:
        """One debug line per (route KEY, label) whose server is not
        in the server list (an optional one that did not launch); the
        request gets EMPTY (SPEC-preset-routing §5)."""
        for label in labels:
            if label not in self.by_label and (key, label) not in self._absent:
                self._absent.add((key, label))
                debug(
                    f'route {key!r} -> {label!r}: {label} is not running '
                    '(not launched); replying EMPTY'
                )

    def _default_targets(
        self,
        method: str,
        spec: MethodSpec,
        cands: list[Server],
        params: JSON | None,
    ) -> list[Server]:
        """SPEC's default strategy over CANDS (SPEC-RA §3)."""
        st = spec.strategy
        if st is Strategy.ONE:
            if spec.owner_key is not None:
                # Sticky: never fall through to another server
                owner = self.owners.get(spec.owner_key)
                return [owner] if owner in cands else []
            return cands[:1]
        if st is Strategy.PAIR and spec.pair is not None:
            pair_spec = self.method_spec(spec.pair)
            got = self.select_targets(
                spec.pair,
                pair_spec,
                self.candidates(spec.pair, pair_spec, params),
                params,
            )[:1]
            base = pair_spec.cap or ''
            return [
                s
                for s in got
                if all(s.supports(f'{base}.{sub}') for sub in spec.sub)
            ]
        if st is Strategy.CMD:
            cmd = params.get('command') if params else None
            owner = self.commands_map.get(cmd) if isinstance(cmd, str) else None
            return [owner] if owner in cands else []
        if st is Strategy.ORIGIN:
            # Transitional: a stash miss goes to the primary
            return cands[:1]
        if spec.single:
            return cands[:1]
        # MERGE, FIRST, PER_POS, ALL
        return list(cands)

    def choose_server(
        self, method: str, params: JSON | None = None
    ) -> list[Server]:
        """The first target of METHOD for PARAMS (None: advertisement)."""
        spec = self.method_spec(method)
        cands = self.candidates(method, spec, params)
        return self.select_targets(method, spec, cands, params)[:1]

    # Client notifications that need more than a copy to every server
    # (on_client_notification); a handler returning False falls back
    # to that copy
    _CLIENT_NOTIFICATIONS: ClassVar[dict[str, str]] = {
        'textDocument/didOpen': '_did_open',
        'textDocument/didChange': '_did_change',
        'textDocument/didSave': '_did_save',
        'textDocument/willSave': '_did_save',
        'textDocument/didClose': '_did_close',
        'workspace/didChangeConfiguration': '_did_change_configuration',
        'workspace/didChangeWatchedFiles': '_did_change_watched_files',
        'window/workDoneProgress/cancel': '_progress_cancel',
    }

    async def on_client_notification(self, method: str, params: JSON) -> None:
        """Track document state from a client notification and forward
        it to the servers."""
        handler = self._CLIENT_NOTIFICATIONS.get(method)
        if handler is None or not await getattr(self, handler)(method, params):
            await self._forward_all(method, params)

    async def _notify_each(
        self, servers: list[Server], method: str, params: JSON
    ) -> None:
        for server in servers:
            await self.notify_server(server, method, params)

    async def _forward_all(self, method: str, params: JSON) -> None:
        await self.notify_servers(self.ordered, method, params)

    async def _forward_doc(
        self, state: LspDocument | None, method: str, params: JSON
    ) -> None:
        """To STATE's servers; untracked URIs fail open."""
        servers = self.ordered if state is None else self.doc_servers(state)
        await self.notify_servers(servers, method, params)

    def _reset_state(
        self, uri: str, version: int | None, first: Callable[[], set[int]]
    ) -> LspDocument:
        """URI's state for a new VERSION.  A VERSION that isn't an
        integer keeps a tracked document as it is.  A new document's
        server set is FIRST()'s; a tracked one keeps its set."""
        if state := self.documents.get(uri):
            if state.push_diags_timer:
                state.push_diags_timer.cancel()
            if isinstance(version, int):
                # Streaming mode keeps inflight_pulls
                old_pulls = (
                    state.inflight_pulls if self.opts.stream_diagnostics else {}
                )
                # A fresh state that keeps the text mirror
                state = LspDocument(
                    uri,
                    version,
                    state.text,
                    state.language_id,
                    servers=state.servers,
                )
                state.inflight_pulls.update(old_pulls)
                self.documents[uri] = state
            return state
        state = LspDocument(
            uri,
            version if isinstance(version, int) else 0,
            servers=first(),
        )
        self.documents[uri] = state
        return state

    async def _did_open(self, method: str, params: JSON) -> bool:
        doc = params["textDocument"]
        uri = doc["uri"]
        lang = doc.get("languageId", "")
        if not isinstance(lang, str):
            lang = ""
        state = self._reset_state(
            uri, doc.get("version"), lambda: self._open_set(uri, lang)
        )
        # A tracked URI keeps its first set: no synthetic didClose
        # (Eglot mode change; Kate sends didClose first)
        state.text = doc.get("text", "")
        state.language_id = lang
        await self._forward_doc(state, method, params)
        if self.opts.stream_diagnostics:
            await self._pull_and_stream_diags(uri, state, False)
        return True

    async def _did_change(self, method: str, params: JSON) -> bool:
        uri = params["textDocument"]["uri"]
        state = self._reset_state(
            uri,
            params["textDocument"].get("version"),
            lambda: self._untracked_set(uri),
        )
        await self._forward_did_change(state, params.get("contentChanges", []))
        if self.opts.stream_diagnostics:
            await self._pull_and_stream_diags(uri, state, True)
        return True

    async def _did_save(self, method: str, params: JSON) -> bool:
        """didSave, and willSave (which has no text)."""
        state = self.documents.get(params["textDocument"]["uri"])
        if state and (text := params.get('text')) is not None:
            state.text = text
        await self._forward_doc(state, method, params)
        return True

    async def _did_close(self, method: str, params: JSON) -> bool:
        uri = params["textDocument"]["uri"]
        # Popped here, its server set read below
        closing = self.documents.pop(uri, None)
        if closing and closing.push_diags_timer:
            closing.push_diags_timer.cancel()
        self.resolve_stash.drop_uri(uri)
        self.diag_index.drop_uri(uri)
        await self._forward_doc(closing, method, params)
        return True

    async def _did_change_configuration(
        self, method: str, params: JSON
    ) -> bool:
        if not isinstance(params, dict):
            return False
        for server in self.servers.values():
            settings = _rass_overlay(params.get('settings'), server)
            await self.notify_server(
                server, method, {**params, 'settings': settings}
            )
        return True

    async def _did_change_watched_files(
        self, method: str, params: JSON
    ) -> bool:
        if not (changes := params.get("changes")):
            return False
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
        return True

    async def _progress_cancel(self, method: str, params: JSON) -> bool:
        if not (
            isinstance(tok := params.get('token'), str)
            and (owned := self.progress.get(tok))
        ):
            return False
        # A server's token goes back to that server, as it was
        server, orig = owned
        await self.notify_server(server, method, {**params, 'token': orig})
        return True

    async def _forward_did_change(
        self, state: LspDocument, content_changes: JSON
    ) -> None:
        """Forward client didChange, translating sync kind per server.

        Full-sync servers get the whole text computed from our mirror;
        incremental servers get the client's changes verbatim, except
        that _RANGED_ONLY_SERVERS get a range-less change as a didClose
        followed by a didOpen of the new text.  When none of the
        document's servers needs the mirror, it is left stale: its
        server set only ever shrinks.
        """
        # The document's servers only, in server order (doc-filters §3)
        servers = self.doc_servers(state)
        # state.docver was bumped to this change's version by _reset_state
        text_doc = {'uri': state.uri, 'version': state.docver}
        verbatim_params = {
            'textDocument': text_doc,
            'contentChanges': content_changes,
        }
        if not any(s.sync_kind == 1 or _ranged_only(s) for s in servers):
            await self.notify_servers(
                servers, 'textDocument/didChange', verbatim_params
            )
            return
        try:
            new_text = _apply_content_changes(state.text, content_changes)
        except (KeyError, IndexError, TypeError):
            warn(
                f"Malformed content changes for {state.uri}; dropping didChange"
            )
            return
        state.text = new_text
        full_params = {
            'textDocument': text_doc,
            'contentChanges': [{'text': new_text}],
        }
        rangeless = any('range' not in c for c in content_changes)
        full = [s for s in servers if s.sync_kind == 1]
        reopen = [
            s
            for s in servers
            if s not in full and rangeless and _ranged_only(s)
        ]
        rest = [s for s in servers if s not in full and s not in reopen]
        await self.notify_servers(full, 'textDocument/didChange', full_params)
        await self.notify_servers(
            reopen,
            'textDocument/didClose',
            {'textDocument': {'uri': state.uri}},
        )
        await self.notify_servers(
            reopen,
            'textDocument/didOpen',
            {
                'textDocument': {
                    **text_doc,
                    'languageId': state.language_id,
                    'text': new_text,
                }
            },
        )
        await self.notify_servers(
            rest, 'textDocument/didChange', verbatim_params
        )

    # Per-method handling in the server and client hooks below, by
    # handler name (so a subclass may override one)
    _CLIENT_RESPONSES: ClassVar[dict[str, str]] = {
        'window/workDoneProgress/create': '_progress_create_answered',
        'client/registerCapability': '_register_answered',
        'workspace/configuration': '_configuration_answered',
    }
    _SERVER_REQUESTS: ClassVar[dict[str, str]] = {
        'window/workDoneProgress/create': '_progress_create',
        'client/registerCapability': '_register',
        'client/unregisterCapability': '_unregister_request',
    }
    _SERVER_NOTIFICATIONS: ClassVar[dict[str, str]] = {
        'textDocument/publishDiagnostics': '_on_publish_diagnostics',
        '$/progress': '_on_progress',
    }
    _SERVER_RESPONSES: ClassVar[dict[str, str]] = {
        'textDocument/diagnostic': '_on_pull_report',
        'initialize': '_on_initialize_result',
    }
    _PREPARE: ClassVar[dict[str, str]] = {
        'textDocument/diagnostic': '_prepare_pull',
        'textDocument/codeAction': '_prepare_code_action',
        'initialize': '_prepare_initialize',
    }

    async def on_client_response(
        self,
        method: str,
        request_params: JSON,
        response_payload: JSON,
        is_error: bool,
        server: Server,
    ) -> None:
        """Handle the client's response to SERVER's request."""
        if handler := self._CLIENT_RESPONSES.get(method):
            getattr(self, handler)(
                request_params, response_payload, is_error, server
            )

    def _progress_create_answered(
        self, params: JSON, payload: JSON, is_error: bool, server: Server
    ) -> None:
        if (
            is_error
            and isinstance(tok := params.get('token'), str)
            and self.progress.get(tok, (None,))[0] is server
        ):
            # The client refused the token: the server's later
            # $/progress for it goes verbatim (SPEC-core-protocol §4.2)
            del self.progress[tok]

    def _register_answered(
        self, params: JSON, payload: JSON, is_error: bool, server: Server
    ) -> None:
        if is_error:
            self._forget_registrations(params, server)

    def _configuration_answered(
        self, params: JSON, payload: JSON, is_error: bool, server: Server
    ) -> None:
        if not is_error:
            items = cast(list, payload)
            for i, item in enumerate(items):
                items[i] = _rass_overlay(item, server)

    async def on_server_request(
        self, method: str, params: JSON, source: Server
    ) -> DirectResponse | None:
        """Handle SOURCE's request to the client: a DirectResponse
        answers it here, None forwards it."""
        self._attribute(method, params, source)
        if (handler := self._SERVER_REQUESTS.get(method)) and isinstance(
            params, dict
        ):
            return getattr(self, handler)(params, source)
        return None

    def _progress_create(self, params: JSON, source: Server) -> None:
        if isinstance(tok := params.get('token'), (int, str)):
            token = ns(self.index[id(source)], tok)
            self.progress[token] = (source, tok)
            params['token'] = token

    def _unregister_request(
        self, params: JSON, source: Server
    ) -> DirectResponse | None:
        if self._unregister(params, source):
            return None
        # Nothing of SOURCE's left to unregister (§4.1)
        return DirectResponse(payload=None)

    async def on_server_notification(
        self, method: str, params: JSON, source: Server
    ) -> None:
        """Forward SOURCE's notification to the client, after its
        method's handler: one may rename it or consume it."""
        if handler := self._SERVER_NOTIFICATIONS.get(method):
            renamed = await getattr(self, handler)(params, source)
            if renamed is None:
                return
            method = renamed
        self._attribute(method, params, source)
        await self.notify_client(method, params)

    async def _on_publish_diagnostics(
        self, params: JSON, source: Server
    ) -> str | None:
        uri = params.get('uri')
        # Filters first: a dropped diagnostic is never stashed (§6)
        if isinstance(uri, str) and isinstance(params.get('diagnostics'), list):
            params['diagnostics'] = self._admit_diagnostics(
                source, uri, params['diagnostics']
            )
        if uri and (state := self.documents.get(uri)):
            await self._tracked_diagnostics(params, source, uri, state)
            return None
        if self.opts.stream_diagnostics:
            # Untracked, but still streamed
            params['token'] = _stream_token(source)
            if isinstance(uri, str):
                self._note_streamed(
                    source,
                    uri,
                    params.get('version'),
                    not params.get('diagnostics'),
                )
            return '$/streamDiagnostics'
        if isinstance(uri, str):
            uris = self.raw_diag_uris.setdefault(id(source), set())
            if params.get('diagnostics'):
                uris.add(uri)
            else:
                uris.discard(uri)
        return 'textDocument/publishDiagnostics'

    async def _tracked_diagnostics(
        self, params: JSON, source: Server, uri: str, state: LspDocument
    ) -> None:
        """SOURCE's push for open document STATE: streamed, or folded
        into its aggregation."""
        diagnostics = params.get('diagnostics', [])
        # Stale diagnostics are dropped
        version = params.get('version')
        if version is not None and version != state.docver:
            return
        self._wrap_diagnostics(diagnostics, source, uri)
        add_source_attribution(diagnostics, source)

        if self.opts.stream_diagnostics:
            params['token'] = _stream_token(source)
            if 'version' not in params:
                params['version'] = state.docver
            self._note_streamed(source, uri, params['version'], not diagnostics)
            await self.notify_client('$/streamDiagnostics', params)
            return

        state.inflight_pushes[id(source)] = diagnostics
        if state.push_dispatched:
            # Already dispatched: re-send or drop
            if self.opts.drop_tardy:
                debug("Dropping tardy diagnostics")
                return
            debug("Re-sending enhanced aggregation for tardy diagnostics")
            await self._publish_pushdiags(uri, state)
        elif self._pushdiags_complete(state):
            # All servers (push + pull) have answered
            await self._publish_pushdiags(uri, state)
        elif len(state.inflight_pushes) == 1:
            # The first push for this document starts the timer
            async def send_on_timeout():
                await asyncio.sleep(
                    self.get_aggregation_timeout_ms(
                        'textDocument/publishDiagnostics'
                    )
                    / 1000.0
                )
                # Else _publish_pushdiags cancels this very task,
                # interrupting the write to the client
                state.push_diags_timer = None
                await self._publish_pushdiags(uri, state)

            state.push_diags_timer = asyncio.create_task(send_on_timeout())

    async def _on_progress(self, params: JSON, source: Server) -> str:
        if (
            isinstance(params, dict)
            and isinstance(tok := params.get('token'), (int, str))
            and (token := ns(self.index[id(source)], tok)) in self.progress
        ):
            params['token'] = token
            kind = dig(params, 'value', 'kind')
            if kind == 'begin':
                self.progress_begun.add(token)
            elif kind == 'end':
                del self.progress[token]
                self.progress_begun.discard(token)
        return '$/progress'

    def diagnostic_filter(self, server: Server, uri: str, diags: list) -> list:
        """The diagnostics of DIAGS, SERVER's for URI after its
        `diagnostics.ignore`, to keep.  Presets override this via
        `logic_class`; the default keeps them all (SPEC-doc-filters §6)."""
        return diags

    def _admit_diagnostics(self, server: Server, uri: str, diags: list) -> list:
        """DIAGS, SERVER's for URI, less those its `diagnostics.ignore`
        and `diagnostic_filter` drop: the one entry for server
        diagnostics on every path (SPEC-doc-filters §6).  Kept
        diagnostics are not rewritten."""
        if not diags or getattr(self.opts, 'no_diagnostic_filters', False):
            return diags
        doc = server.spec.doc
        rules = doc.ignore if doc is not None else ()
        kept = diags
        if rules:
            state = self.documents.get(uri)
            lang = state.language_id if state is not None else ''
            kept = [
                d
                for d in diags
                if not isinstance(d, dict)
                or not any(
                    match_diag(
                        r,
                        d,
                        d.get('source') or server.label,
                        uri,
                        lang,
                        self.aliases,
                    )
                    for r in rules
                )
            ]
        try:
            out = self.diagnostic_filter(server, uri, kept)
            if not isinstance(out, list):
                raise TypeError(f'returned {type(out).__name__}, not a list')
            kept = out
        except Exception as e:  # noqa: BLE001 (preset code: fail open)
            if id(server) not in self._hook_warned:
                self._hook_warned.add(id(server))
                warn(
                    f'[{server.label}] diagnostic_filter failed, '
                    f'keeping its diagnostics: {e!r}'
                )
        if n := len(diags) - len(kept):
            self.ignored_diagnostics += n
            debug(f'[{server.label}] ignored {n} diagnostics for {uri}')
        return kept

    def _admit_report(self, server: Server, params: JSON, report: JSON) -> None:
        """Filter SERVER's pull REPORT, answering PARAMS, in place: its
        items and its relatedDocuments' (P4, P5; SPEC-doc-filters §6)."""
        if not isinstance(report, dict):
            return
        uri = dig(params, 'textDocument', 'uri')
        if isinstance(uri, str) and isinstance(report.get('items'), list):
            report['items'] = self._admit_diagnostics(
                server, uri, report['items']
            )
        related = report.get('relatedDocuments')
        if isinstance(related, dict):
            for ruri, sub in related.items():
                if isinstance(sub, dict) and isinstance(sub.get('items'), list):
                    sub['items'] = self._admit_diagnostics(
                        server, ruri, sub['items']
                    )

    def _note_streamed(
        self, server: Server, uri: str, version: Any, cleared: bool
    ) -> None:
        """SERVER streamed diagnostics for URI at VERSION: to clear
        them if it dies (SPEC-crash-isolation §2 #12).  CLEARED: it
        streamed none, so there is nothing left to clear (as §2 #11)."""
        mine = self.streamed.setdefault(id(server), {})
        if cleared:
            mine.pop(uri, None)
        else:
            mine[uri] = version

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
        """Note what SERVER's successful response to METHOD tells."""
        if not payload or is_error:
            return
        if handler := self._SERVER_RESPONSES.get(method or ''):
            getattr(self, handler)(request_params, payload, server)

    def _on_pull_report(
        self, params: JSON, payload: JSON, server: Server
    ) -> None:
        self._admit_report(server, params, payload)
        if (uri := params['textDocument']['uri']) and (
            doc_state := self.documents.get(uri)
        ):
            if payload.get('kind') != 'unchanged':
                self._wrap_diagnostics(payload.get('items'), server, uri)
                if isinstance(items := payload.get('items'), list):
                    doc_state.pulled[id(server)] = items
            doc_state.inflight_pulls[id(server)] = cast(
                str | int, payload.get("resultId")
            )

    def _on_initialize_result(
        self, params: JSON, payload: JSON, server: Server
    ) -> None:
        if isinstance(info := payload.get('serverInfo'), dict):
            server.server_info = info
        caps = payload.get('capabilities', {})
        server.caps = caps.copy() if caps else {}
        # Its sync kind, for per-server didChange translation
        if sync := caps.get('textDocumentSync'):
            server.sync_kind = (
                sync.get('change') if isinstance(sync, dict) else sync
            )
        # Streaming mode drops diagnosticProvider from the merged caps
        # (server.caps keeps it)
        if self.opts.stream_diagnostics and caps:
            caps.pop('diagnosticProvider', None)

    def get_aggregation_timeout_ms(self, method: str | None) -> int:
        """How long an aggregation of METHOD waits, in ms."""
        if method == 'textDocument/publishDiagnostics':
            return 1000
        # Servers can take long to start; a secondary that misses
        # initialize is dead, a late primary is waited for (SPEC-CI §1)
        if method == 'initialize':
            return self.opts.initialize_timeout_ms
        return self.method_spec(method or '').timeout_ms

    def ready(
        self, method: str, items: list[PayloadItem], outstanding: list[Server]
    ) -> bool | float:
        """Called after each reply to an aggregated METHOD: True
        answers with ITEMS now, a number shortens the wait for
        OUTSTANDING to that many seconds, False keeps waiting."""
        spec = self.method_spec(method)
        last = len(self._rank)

        def rank(s: Server) -> int:
            return self._rank.get(id(s), last)

        hits = [
            rank(i.server)
            for i in items
            if not i.is_error and not is_empty(i.payload)
        ]
        if spec.strategy is Strategy.FIRST:
            # A non-empty answer that no outstanding server outranks
            return bool(hits) and all(rank(s) > min(hits) for s in outstanding)
        if spec.family in GRACE_FAMILIES and hits:
            # HOVER_POLICY: grace once the top-ranked target answered
            # non-empty; until then the method's timeout stands
            top = min(
                [rank(i.server) for i in items] + [rank(s) for s in outstanding]
            )
            if min(hits) == top:
                return HOVER_GRACE_MS / 1000
        return False

    def stats(self) -> dict[str, int]:
        """Live aggregations and resolve tokens, for scenario logic."""
        return {
            'aggregations': self.aggregation_count(),
            'stash': self.resolve_stash.size(),
            'unknown_language_warnings': len(self._unknown_langs),
            'ignored_diagnostics': self.ignored_diagnostics,
            'streamed': sum(map(len, self.streamed.values())),
            'diag_index': self.diag_index.size(),
        }

    def process_responses(
        self,
        method: str,
        items: list[PayloadItem],
        params: JSON | None = None,
    ) -> tuple[JSON | list, bool]:
        """Shape the reply to METHOD (sent with PARAMS) from ITEMS, one
        per server that answered (SPEC-RA §6).  Returns (payload,
        is_error)."""
        spec = self.method_spec(method)
        last = len(self._rank)
        items = sorted(items, key=lambda i: self._rank.get(id(i.server), last))

        # Error precedence (SPEC-core-protocol §3.5)
        error, dropped = pick_error(items, [s.label for s in self.ordered])
        for d in dropped:
            debug(f'[{d.server.label}] dropped error for {method}: {d.payload}')
        if error is not None:
            return (error, True)
        ok = [i for i in items if not i.is_error]

        # Route filter on list results (§6 step 2)
        if self.routes is not NO_ROUTES:
            for i in ok:
                if isinstance(i.payload, list):
                    i.payload = [
                        x
                        for x in i.payload
                        if self.routes.keeps(method, i.server, x)
                    ]

        # Normalise per method (§6 step 3), single responder included
        ctx = MergeCtx(
            method,
            spec,
            self.client_caps,
            params,
            responders=sum(not is_empty(i.payload) for i in ok),
            servers=self.ordered,
        )
        if norm := NORMALISERS.get(spec.merge or ''):
            for i in ok:
                i.payload = norm(i.payload, ctx)

        # Wrap and record (§6 step 5); merges keep the wrapped items
        self._wrap(method, ok, params or {})

        if method == 'initialize':
            return (self._initialize_result(ok), False)
        # All empty: EMPTY[method] (§6 step 6).  Extension methods
        # (no row) keep what their server said.
        if known(method) and all(is_empty(i.payload) for i in ok):
            return (empty_reply(spec, params), False)
        if method == 'textDocument/diagnostic' and (
            len(self.candidates(method, spec, params)) > 1
        ):
            # A fan-out, even if one answered: no resultId for the
            # client, and 'unchanged' means the last items
            self._expand_unchanged(ok, params or {})
        elif len(ok) == 1:
            # A single answer passes through (§6 step 4)
            return (ok[0].payload, False)

        name = spec.merge or 'generic'
        fn = MERGES.get(name) or merge_generic
        try:
            res = fn(ok, ctx)
        except Exception as e:  # noqa: BLE001 (a merge must never stop a reader)
            warn(f'merge {name} failed for {method}: {e!r}')
            res = merge_first(ok, ctx)
        return (res, False)

    def _expand_unchanged(self, ok: list[PayloadItem], params: JSON) -> None:
        """Each 'unchanged' pull report in OK as a full one with its
        server's last items for the document in PARAMS."""
        state = self._pull_state(params)
        for i in ok:
            p = i.payload
            if isinstance(p, dict) and p.get('kind') == 'unchanged':
                items = state.pulled.get(id(i.server), []) if state else []
                i.payload = {'kind': 'full', 'items': items}

    def _wrap(self, method: str, ok: list[PayloadItem], params: JSON) -> None:
        """Replace the data of OK's items with resolve tokens; a
        resolved item keeps its token (SPEC-RA §7)."""
        stash = self.resolve_stash
        if wrap := self.method_spec(method).wrap:
            uri = dig(params, 'textDocument', 'uri')
            scope = (
                ('doc', str(uri), method)
                if wrap == 'doc'
                else ('global', method)
            )
            stash.new_generation(scope)
            for i in ok:
                p = i.payload
                elems = p.get('items') if isinstance(p, dict) else p
                # [emacs] A passed-through itemDefaults.data is one
                # token; items without data inherit it (SPEC-RA §6.1)
                dflt = dig(p, 'itemDefaults')
                inherit = isinstance(dflt, dict) and 'data' in dflt
                if inherit and isinstance(dflt, dict):
                    dflt['data'] = stash.wrap(
                        {'data': dflt['data']}, i.server, scope, shared=True
                    )
                for x in elems if isinstance(elems, list) else []:
                    if not isinstance(x, dict):
                        continue
                    self._record_command(x, i.server)
                    # A bare Command has no data to resolve
                    if not isinstance(x.get('command'), str) and (
                        'data' in x or not inherit
                    ):
                        x['data'] = stash.wrap(x, i.server, scope)
        elif _token_routed(method, params):
            token = params.get('data')
            entry = stash.lookup(token)
            for i in ok:
                if (
                    entry is not None
                    and i.server is entry.server
                    and isinstance(i.payload, dict)
                ):
                    stash.update(token, i.payload)
                    i.payload['data'] = token
                    self._record_command(i.payload, i.server)

    def _record_command(self, item: JSON, server: Server) -> None:
        """Map the command ITEM carries to SERVER, its emitter: the
        last emitter wins (SPEC-RA §9)."""
        cmd = item.get('command')
        name = cmd.get('command') if isinstance(cmd, dict) else cmd
        if isinstance(name, str):
            self.commands_map[name] = server
            self.command_tombstones.pop(name, None)

    def _initialize_result(self, items: list[PayloadItem]) -> JSON:
        """The merged initialize result: serverInfo, and the
        capabilities rass routes (SPEC-RA §5).  ITEMS are by rank."""
        res: JSON = {}
        for item in items:
            if isinstance(item.payload, dict):
                self._merge_server_info(res, item.payload, item.server)
        # executeCommand goes to the highest-ranked owner, whatever
        # order the replies came in
        self.commands_map = {}
        for s in self.ordered:
            cmds = dig(s.caps, 'executeCommandProvider', 'commands')
            for c in cmds if isinstance(cmds, list) else []:
                if not isinstance(c, str):
                    continue
                first = self.commands_map.setdefault(c, s)
                if first is not s:
                    warn(f'command {c}: {first.name} wins over {s.name}')
        self._fix_owners()
        res['capabilities'] = self.merge_capabilities(items)
        # Once, at advertisement: label routes the server cannot serve
        # (SPEC-preset-routing §7)
        if missing := getattr(self.routes, 'missing_caps', None):
            for w in missing(self.ordered):
                warn(w)
        return res

    def _fix_owners(self) -> None:
        """Each sticky family's owner: the first server by rank its
        capability-checked row would reach (SPEC-RA §3)."""
        self.owners = {}
        for method in METHODS:
            spec = self.method_spec(method)
            key = spec.owner_key
            if key is None or key in self.owners:
                continue
            if cands := self.candidates(method, spec, None):
                self.owners[key] = cands[0]

    def merge_capabilities(self, items: list[PayloadItem]) -> JSON:
        """Advertise exactly what is routed (SPEC-RA §5): each key's
        rule over the servers its method would go to."""
        by_server: list[tuple[Server, JSON]] = []
        for item in items:
            c = dig(item.payload, 'capabilities')
            by_server.append((item.server, c if isinstance(c, dict) else {}))
        servers = [s for s, _ in by_server]
        keys = list(dict.fromkeys(k for _, c in by_server for k in c))
        out: JSON = {}
        for key in keys:
            vals = [(s, c[key]) for s, c in by_server if key in c]
            if key == 'textDocumentSync':
                v = self._merge_sync([v for _, v in vals])
            elif rule := CAP_MERGES.get(key):
                if method := CAP_METHODS.get(key):
                    targets = self._cap_targets(method, key, servers)
                    caps = {id(s): c for s, c in by_server}
                    vals = [(s, caps[id(s)].get(key)) for s in targets]
                v = rule(vals, self.routes)
            else:
                v = _merge_by_rank([v for _, v in vals])
            if v is not None:
                out[key] = v
        out['positionEncoding'] = 'utf-16'
        # In streaming mode, advertise our custom streaming capability
        if self.opts.stream_diagnostics:
            out['$streamingDiagnosticsProvider'] = True
        return out

    def _cap_targets(
        self, method: str, key: str, servers: list[Server]
    ) -> list[Server]:
        """The servers METHOD is routed to when nothing is known of
        the request; every server with KEY if a subclass intercepts
        the family ("code wins", D8)."""
        spec = self.method_spec(method)
        if spec.family is not None and spec.family in self.intercepts:
            return [s for s in servers if s.supports(key)]
        cands = [s for s in self.candidates(method, spec, None) if s in servers]
        return self.select_targets(method, spec, cands, None)

    def _merge_sync(self, vals: list[Any]) -> Any:
        """textDocumentSync: openClose, willSave, willSaveWaitUntil any;
        save any, includeText any; change by #55."""
        opts = [
            v if isinstance(v, dict) else {'openClose': True, 'change': v}
            for v in vals
            if isinstance(v, (dict, int)) and not isinstance(v, bool)
        ]
        if not opts:
            return None
        out: JSON = {}
        for k in ('openClose', 'willSave', 'willSaveWaitUntil'):
            if any(o.get(k) for o in opts):
                out[k] = True
        saves = [o['save'] for o in opts if supported(o.get('save'))]
        if saves:
            inc = any(
                isinstance(v, dict) and v.get('includeText') for v in saves
            )
            out['save'] = {'includeText': True} if inc else True
        # Prefer incremental when any server needs it; didChange is
        # translated per server in _forward_did_change (#55)
        kinds = {s.sync_kind for s in self.ordered} - {None, 0}
        out['change'] = (2 if 2 in kinds else 1) if kinds else 0
        return out

    def _merge_server_info(
        self, aggregate: JSON, payload: JSON, source: Server
    ) -> None:
        """Merge PAYLOAD's serverInfo into AGGREGATE's, the primary's
        name first."""
        s_info = payload.get('serverInfo', {})
        if not s_info:
            return
        primary_payload = source == self.primary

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

    async def process_request(
        self, method: str, params: JSON, server: Server
    ) -> JSON | None:
        """Called just before request is forwarded to a specific server.

        Return the params to send to this server, or None for no params."""
        if handler := self._PREPARE.get(method):
            params = await getattr(self, handler)(params, server)
        if _token_routed(method, params):
            data = params.get('data')
            entry = self.resolve_stash.lookup(data)
            if entry is not None and entry.server is server:
                # Kate sends a few fields back: the rest from the stash
                params = {**copy.deepcopy(entry.item), **params}
                if entry.data is MISSING:
                    del params['data']
                else:
                    params['data'] = copy.deepcopy(entry.data)
            elif isinstance(data, dict) and TOKEN_KEY in data:
                # A token never reaches a server
                params = {k: v for k, v in params.items() if k != 'data'}
            return params

        if (
            len(self.targets) > 1
            and isinstance(params, dict)
            and params.keys() & {'partialResultToken', 'workDoneToken'}
        ):
            # [emacs] Fan-out param hygiene (SPEC-RA §1): no partial
            # results; progress from the highest-ranked target only
            top = server is self.targets[0]
            params = {
                k: v
                for k, v in params.items()
                if k != 'partialResultToken' and (k != 'workDoneToken' or top)
            }

        return params

    async def _prepare_pull(self, params: JSON, server: Server) -> JSON:
        if not (state := self._pull_state(params)):
            return params
        # SERVER's pull is in flight; it may complete a push
        # aggregation waiting on it (SPEC-RA §3)
        state.inflight_pulls[id(server)] = -1
        if self._pushdiags_complete(state):
            await self._publish_pushdiags(params['textDocument']['uri'], state)
        if len(self.targets) > 1 and 'previousResultId' in params:
            # The client's resultId is at most one server's
            params = {
                k: v for k, v in params.items() if k != 'previousResultId'
            }
        return params

    async def _prepare_code_action(self, params: JSON, server: Server) -> JSON:
        if not (
            (context := params.get('context'))
            and (diags := context.get('diagnostics'))
        ):
            return params
        # Each target gets its own diagnostics' data back, on its own
        # copy (SPEC-RA §8)
        uri = dig(params, 'textDocument', 'uri')
        restored = [self._restore_diagnostic(d, server, uri) for d in diags]
        return {**params, 'context': {**context, 'diagnostics': restored}}

    async def _prepare_initialize(self, params: JSON, server: Server) -> JSON:
        if not self._init_munged:
            # Once, on the shared params, before the first write
            self._init_munged = True
            caps = params.get('capabilities')
            self.client_caps = (
                copy.deepcopy(caps) if isinstance(caps, dict) else {}
            )
            self._munge_initialize(params)
        if init_opts := params.get('initializationOptions'):
            params = {
                **params,
                'initializationOptions': _rass_overlay(init_opts, server),
            }
        return params

    def _pushdiags_complete(self, state: LspDocument) -> bool:
        """Whether STATE's push aggregation is ready: some server
        pushed, and pushes and in-flight pulls cover its live servers
        (SPEC-doc-filters §5)."""
        if not state.inflight_pushes:
            return False
        live = {
            k
            for k in state.servers
            if (s := self.servers.get(k)) and not s.dead
        }
        return (
            state.inflight_pushes.keys() | state.inflight_pulls.keys()
        ) >= live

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
                'diagnostics': [
                    d for ds in state.inflight_pushes.values() for d in ds or []
                ],
            },
        )

    async def _pull_and_stream_diags(self, orig_uri, state, include_neighbours):
        """Pull from diagnosticProvider servers and stream the reports
        to the client, for ORIG_URI's change (and its neighbours',
        INCLUDE_NEIGHBOURS)."""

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
                except TimeoutError:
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
                if kind != 'unchanged':
                    self._admit_report(
                        server, {'textDocument': {'uri': uri}}, pull_response
                    )
                    diagnostics = pull_response.get('items', [])
                    self._wrap_diagnostics(diagnostics, server, uri)
                add_source_attribution(diagnostics, server)
                params = {
                    'uri': uri,
                    'version': state.docver,
                    'token': _stream_token(server),
                    'kind': kind,
                }
                if diagnostics:
                    params['diagnostics'] = diagnostics
                self._note_streamed(
                    server,
                    uri,
                    state.docver,
                    kind != 'unchanged' and not diagnostics,
                )
                await self.notify_client('$/streamDiagnostics', params)

        for server in self.servers.values():
            if not server.supports('diagnosticProvider'):
                continue
            # A task each, so no server waits on another.  Only for
            # URIs in the server's set (§5).
            if id(server) in state.servers:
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
                    if uri != orig_uri and id(server) in other.servers:
                        asyncio.create_task(doit(server, uri, other))

    def _wrap_diagnostics(
        self, diags: object, server: Server, uri: str
    ) -> None:
        """Index DIAGS, SERVER's whole list for URI, and wrap their
        data in tokens, in place (SPEC-RA §8)."""
        if not isinstance(diags, list):
            return
        self.diag_index.replace(server, uri, diags, server.name)
        scope = ('diag', uri, server.label)
        self.resolve_stash.new_generation(scope)
        for d in diags:
            if isinstance(d, dict):
                d['data'] = self.resolve_stash.wrap(d, server, scope)

    def _restore_diagnostic(
        self, diag: object, server: Server, uri: object
    ) -> object:
        """DIAG, a codeAction context diagnostic, as SERVER should see
        it: a token becomes SERVER's original data or goes; a data-less
        one gets the data of SERVER's diagnostic it fingerprints to."""
        if not isinstance(diag, dict):
            return diag
        data = diag.get('data', MISSING)
        if token_of(data) is not None:
            entry = self.resolve_stash.lookup(data)
            diag = {k: v for k, v in diag.items() if k != 'data'}
            if (
                entry is not None
                and entry.server is server
                and entry.scope[0] == 'diag'
                and entry.data is not MISSING
            ):
                diag['data'] = copy.deepcopy(entry.data)
        elif data is MISSING and isinstance(uri, str):
            orig = self.diag_index.find(
                server, uri, fingerprint(diag, server.name)
            )
            if orig is not MISSING:
                diag = {**diag, 'data': copy.deepcopy(orig)}
        return diag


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


# Notification features rass forwards or filters itself, so servers
# may register them dynamically (SPEC-core-protocol §6)
# Registered under textDocument.synchronization
_SYNC_METHODS = frozenset(
    {
        'didOpen',
        'didChange',
        'didClose',
        'didSave',
        'willSave',
        'willSaveWaitUntil',
    }
)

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


def _file_ops_match(server: Server, cap: str | None, params: JSON) -> bool:
    """For a `workspace.fileOperations.*` CAP: whether one of SERVER's
    filters matches a file of PARAMS (a rename's oldUri, as VS Code
    does).  True for any other CAP, and when either side is not a
    list."""
    if not (cap or '').startswith('workspace.fileOperations.'):
        return True
    filters = dig(server.caps, *cast(str, cap).split('.'), 'filters')
    files = params.get('files')
    if not isinstance(filters, list) or not isinstance(files, list):
        return True
    uris = [
        u
        for f in files
        if isinstance(f, dict)
        and isinstance(u := f.get('oldUri', f.get('uri')), str)
    ]
    return any(_file_filter_matches(f, u) for f in filters for u in uris)


def _file_filter_matches(flt: object, uri: str) -> bool:
    """Whether FileOperationFilter FLT matches URI: its scheme, its
    glob (ignoreCase), and `matches` file/folder where the file
    exists.  A malformed filter or glob matches."""
    pattern = flt.get('pattern') if isinstance(flt, dict) else None
    glob = pattern.get('glob') if isinstance(pattern, dict) else None
    if not isinstance(glob, str):
        return True
    flt, pattern = cast(JSON, flt), cast(JSON, pattern)
    parts = urlparse(uri)
    if flt.get('scheme') not in (None, parts.scheme):
        return False
    path = unquote(parts.path)
    subject = path
    if dig(pattern, 'options', 'ignoreCase') is True:
        glob, subject = glob.casefold(), path.casefold()
    try:
        if not glob_matches(glob, subject):
            return False
    except Exception:  # noqa: BLE001 (any bad pattern: forward)
        return True
    kind = pattern.get('matches')
    if kind not in ('file', 'folder') or parts.scheme != 'file':
        return True
    if not os.path.exists(path):  # willCreate: not there yet
        return True
    return os.path.isdir(path) == (kind == 'folder')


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


def home_spelling(path: str, home: str | None = None) -> str:
    """PATH with a leading realpath($HOME) spelled as $HOME, when
    $HOME is reached through a symlink (/home -> /var/home); else
    PATH unchanged (SPEC-core-protocol §2.8)."""
    home = os.environ.get('HOME') if home is None else home
    if not home or not os.path.isabs(home):
        return path
    home = os.path.normpath(home)
    real = os.path.realpath(home)
    if real == home:
        return path
    if path == real or path.startswith(real.rstrip('/') + '/'):
        return home + path[len(real) :]
    return path


def _home_spelled_uri(uri: str) -> str:
    if not uri.startswith('file://'):
        return uri
    u = urlparse(uri)
    path = unquote(u.path)
    fixed = home_spelling(path)
    if fixed == path:
        return uri
    return u._replace(path=quote(fixed)).geturl()


def _home_spelled_roots(params: JSON) -> None:
    """Respell rootUri, rootPath and workspaceFolders in PARAMS
    (initialize) under $HOME's spelling (§2.8)."""
    changed = []

    def respell(holder: dict, key: str, fix: Callable[[str], str]) -> None:
        old = holder.get(key)
        if isinstance(old, str) and (new := fix(old)) != old:
            holder[key] = new
            changed.append(new)

    respell(params, 'rootUri', _home_spelled_uri)
    respell(params, 'rootPath', home_spelling)
    for f in params.get('workspaceFolders') or ():
        if isinstance(f, dict):
            respell(f, 'uri', _home_spelled_uri)
    if changed:
        info(f"initialize: root respelled under $HOME: {', '.join(changed)}")
