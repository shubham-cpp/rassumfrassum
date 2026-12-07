"""
Async test helpers for LSP testing.
"""

import argparse
import asyncio
import inspect
import json
import os
import signal
import subprocess
import sys
from collections.abc import Callable
from typing import Any, cast

from rassumfrassum.json import (
    JSON,
    read_message,
    write_message,
    write_message_sync,
)
from rassumfrassum.stdio import create_stdin_reader, create_stdout_writer


def log(who: str, msg: str) -> None:
    """Log to stderr."""
    print(f"[{who}] {msg}", file=sys.stderr, flush=True)


def make_diagnostic(
    line: int,
    char_start: int,
    char_end: int,
    severity: int,
    message: str,
    source: str | None = None,
) -> JSON:
    """Create a diagnostic object."""
    diag: JSON = {
        'range': {
            'start': {'line': line, 'character': char_start},
            'end': {'line': line, 'character': char_end},
        },
        'severity': severity,
        'message': message,
    }
    if source:
        diag['source'] = source
    return diag


class LspTestEndpoint:
    """Async LSP test helper."""

    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        name: str,
    ):
        self.reader = reader
        self.writer = writer
        self.name = name
        self._next_id = 1
        # Messages skipped by read_response/read_notification/read_request,
        # kept in arrival order for later reads instead of being dropped.
        self._inbox: list[JSON] = []

    def _take_from_inbox(self, pred: Callable[[JSON], bool]) -> JSON | None:
        """Remove and return the first inbox message matching PRED."""
        for i, msg in enumerate(self._inbox):
            if pred(msg):
                return self._inbox.pop(i)
        return None

    def drain_inbox(self) -> list[JSON]:
        """Return the skipped messages kept so far, and empty the inbox."""
        msgs, self._inbox = self._inbox, []
        return msgs

    async def send_raw(self, obj: JSON) -> None:
        """Send OBJ framed but otherwise verbatim (no 'jsonrpc' or 'id' added)."""
        await write_message(self.writer, obj)

    async def send_frame(self, body: bytes) -> None:
        """Send BODY, framed with its Content-Length but otherwise
        verbatim: it need not be JSON (parse errors)."""
        self.writer.write(
            f'Content-Length: {len(body)}\r\n\r\n'.encode() + body
        )
        await self.writer.drain()

    async def wait_eof(self, timeout_sec: float) -> None:
        """
        Wait for rass to close our stdin.  Raises AssertionError if a
        message arrives (or is in the inbox) first, and
        asyncio.TimeoutError on timeout.
        """
        if self._inbox:
            raise AssertionError(
                f"Expected EOF, but inbox has: {self._inbox[0]}"
            )
        msg = await asyncio.wait_for(
            read_message(self.reader), timeout=timeout_sec
        )
        if msg is not None:
            raise AssertionError(f"Expected EOF, but got: {msg}")

    @staticmethod
    async def create(name: str = "client") -> 'LspTestEndpoint':
        """Create an LSP test endpoint connected to stdin/stdout."""
        reader = await create_stdin_reader()
        writer = await create_stdout_writer()
        return LspTestEndpoint(reader=reader, writer=writer, name=name)

    async def notify(self, method: str, params: JSON) -> None:
        """Send a notification (no response expected)."""
        await write_message(
            self.writer,
            {'jsonrpc': '2.0', 'method': method, 'params': params},
        )

    async def request(self, method: str, params: JSON | None = None) -> int:
        """Send a request and return the request id."""
        req_id = self._next_id
        self._next_id += 1
        msg = {'jsonrpc': '2.0', 'id': req_id, 'method': method}
        if params is not None:
            msg['params'] = params
        await write_message(self.writer, msg)
        return req_id

    async def respond(self, req_id: int, result: JSON | None) -> None:
        """Send a response to a server request."""
        msg = {'jsonrpc': '2.0', 'id': req_id, 'result': result}
        await write_message(self.writer, msg)

    async def read_message(self, timeout_sec: float = 5.0) -> JSON:
        """
        Read a single JSONRPC message with timeout.

        Use sparingly - prefer the specific read_notification(), read_response(),
        or read_request() methods when you know what you're expecting.
        This is useful when you need to verify what message arrives (or doesn't)
        without filtering.

        Messages kept in the inbox come first, in arrival order.

        Raises asyncio.TimeoutError if no message arrives within timeout.
        """
        if self._inbox:
            return self._inbox.pop(0)
        msg = await asyncio.wait_for(
            read_message(self.reader), timeout=timeout_sec
        )
        if not msg:
            raise EOFError("EOF while waiting for message")
        return msg

    async def read_notification(self, method: str) -> JSON:
        """Read messages until we get a notification with the given method."""
        kept = self._take_from_inbox(
            lambda m: 'id' not in m and m.get('method') == method
        )
        if kept is not None:
            return kept['params']
        while True:
            msg = await read_message(self.reader)
            if not msg:
                raise EOFError(f"EOF while waiting for notification {method}")

            # Skip responses (have 'id' field)
            if 'id' in msg:
                log(self.name, f"Skipping non-notification: {msg}")
                self._inbox.append(msg)
                continue

            # Check if it's the notification we want
            if msg.get('method') == method:
                return msg['params']

            log(self.name, f"Skipping uninteresting notification: {msg}")
            self._inbox.append(msg)

    async def read_request(self, method) -> tuple[int, JSON]:
        """Read messages until we get a request for the given method"""
        kept = self._take_from_inbox(
            lambda m: 'id' in m and m.get('method') == method
        )
        if kept is not None:
            return (kept["id"], cast(JSON, kept.get('params')))
        while True:
            msg = await read_message(self.reader)
            if not msg:
                raise EOFError(f"EOF while waiting for request {method}")

            if 'id' not in msg:
                log(self.name, f"Skipping notification: {msg}")
                self._inbox.append(msg)
                continue

            if 'method' not in msg:
                log(self.name, f"Skipping server response: {msg}")
                self._inbox.append(msg)
                continue

            if msg["method"] == method:
                return (msg["id"], cast(JSON, msg.get('params')))
            log(self.name, f"Skipping uninteresting request: {msg}")
            self._inbox.append(msg)

    async def read_response(self, req_id: int) -> JSON:
        """Read messages until we get a response with the given id."""
        kept = self._take_from_inbox(
            lambda m: 'method' not in m and m.get('id') == req_id
        )
        if kept is not None:
            return kept
        while True:
            msg = await read_message(self.reader)
            if not msg:
                raise EOFError(f"EOF while waiting for response to id={req_id}")

            # Skip notifications (no 'id' field)
            if 'id' not in msg:
                log(self.name, f"Skipping notification: {msg.get('method')}")
                self._inbox.append(msg)
                continue

            # Skip server requests (have both 'id' and 'method')
            if 'method' in msg:
                log(
                    self.name,
                    f"Skipping server request: {msg.get('method')} id={msg['id']}",
                )
                self._inbox.append(msg)
                continue

            # Check if it's the response we want
            if msg['id'] == req_id:
                return msg

            log(self.name, f"Skipping response: id={msg['id']}")
            self._inbox.append(msg)

    async def initialize(
        self,
        capabilities: JSON | None = None,
        rootUri: str | None = None,
        initializationOptions: JSON | None = None,
    ) -> JSON:
        """
        Send initialize request and initialized notification.
        Returns the initialize response.
        """
        import os

        # Default capabilities that most servers expect
        default_caps = {
            'textDocument': {
                'synchronization': {
                    'dynamicRegistration': False,
                    'willSave': True,
                    'willSaveWaitUntil': True,
                    'didSave': True,
                }
            },
            'general': {'positionEncodings': ['utf-16']},
        }

        # Merge with provided capabilities
        if capabilities:
            from rassumfrassum.util import dmerge

            merged_caps = dmerge(default_caps.copy(), capabilities)
        else:
            merged_caps = default_caps

        # Default rootUri to current directory
        if rootUri is None:
            rootUri = f"file://{os.getcwd()}"

        # Send initialize request
        log(self.name, "Sending initialize")
        params: JSON = {'rootUri': rootUri, 'capabilities': merged_caps}
        if initializationOptions is not None:
            params['initializationOptions'] = initializationOptions
        req_id = await self.request('initialize', params)

        # Read initialize response
        msg = await self.read_response(req_id)
        log(self.name, "Got initialize response")
        server_info = msg.get('result', {}).get('serverInfo', {})
        if server_info:
            log(
                self.name,
                f"Server: {server_info.get('name')} v{server_info.get('version')}",
            )

        # Send initialized notification
        log(self.name, "Sending initialized")
        await self.notify('initialized', {})

        return msg

    async def byebye(self) -> None:
        """Send shutdown request and exit notification, then exit the program."""
        log(self.name, "Sending shutdown")
        req_id = await self.request('shutdown')
        await self.read_response(req_id)
        log(self.name, "Got shutdown response")

        await self.notify('exit', {})
        log(self.name, "done!")

        # FIXME: The Windows-specific stdio machinery in stdio.py is
        # fragile and deadlocks during normal asyncio cleanup. Don't
        # have time to debug it.  Force exit on Windows, clean exit
        # elsewhere.
        if sys.platform == 'win32':
            os._exit(0)
        else:
            sys.exit(0)

    async def assert_no_message_pending(self, timeout_sec: float) -> None:
        """
        Assert that no message arrives within the given timeout, and that
        no skipped message is waiting in the inbox.
        """
        if self._inbox:
            raise AssertionError(
                f"Expected no message, but inbox has: {self._inbox[0]}"
            )
        try:
            msg = await asyncio.wait_for(
                read_message(self.reader), timeout=timeout_sec
            )
            raise AssertionError(f"Expected no message, but got: {msg}")
        except asyncio.TimeoutError:
            # This is what we expect - no message arrived
            pass


def _toy_diags(name: str, diags: list | None) -> list[JSON]:
    """--publish-diags' partial DIAGS, completed."""
    r0 = {
        'start': {'line': 0, 'character': 0},
        'end': {'line': 0, 'character': 1},
    }
    return [
        {
            'range': r0,
            'severity': 2,
            'message': f"{name} {d.get('code', '')}",
            **d,
        }
        for d in diags or []
    ]


async def _run_toy_server_async(
    name: str,
    version: str,
    capabilities: JSON,
    request_handlers: 'dict[str, Callable[[int, JSON | None], JSON | None]]',
    notification_handlers: 'dict[str, Callable[[JSON | None], None]]',
    raw_request_handlers: 'dict[str, Callable[[int, JSON | None, Callable[[JSON], None]], None]]',
    opts: '_ToyOpts',
) -> int:
    """Internal async implementation of toy LSP server.  Returns the exit status."""

    # Setup async stdin/stdout using cross-platform functions
    reader = await create_stdin_reader()
    writer = await create_stdout_writer()

    log(name, "Started!")

    tasks = []
    should_stop = False
    rc = 0
    shutdown_seen = False
    initialized = False  # True once the initialize reply is out

    async def reply(method: str, response: JSON) -> None:
        opts.record_msg('out', response, method)
        await write_message(writer, response)
        if method == opts.exit_after:
            log(name, f"exiting after replying to {method}")
            opts.crash(0)

    langs: dict[str, str] = {}  # uri -> languageId, for --publish-did

    async def publish_diags(params: JSON) -> None:
        doc = params.get('textDocument') or {}
        targets = [(doc.get('uri', ''), doc.get('version'))]
        targets += [(u, None) for u in opts.diags_also]
        for uri, ver in targets:
            note = {
                'jsonrpc': '2.0',
                'method': 'textDocument/publishDiagnostics',
                'params': {
                    'uri': uri,
                    **({} if ver is None else {'version': ver}),
                    'diagnostics': _toy_diags(name, opts.diags),
                },
            }
            opts.record_msg('out', note)
            await write_message(writer, note)

    async def publish_did(method: str, params: JSON) -> None:
        doc = params.get('textDocument') or {}
        uri = doc.get('uri', '')
        if method == 'textDocument/didOpen':
            langs[uri] = doc.get('languageId', '')
        text = (
            f"{name} saw {uri} lang={langs.get(uri, '')} v={doc.get('version')}"
        )
        note = {
            'jsonrpc': '2.0',
            'method': 'textDocument/publishDiagnostics',
            'params': {
                'uri': uri,
                'version': doc.get('version'),
                'diagnostics': [
                    {
                        'range': {
                            'start': {'line': 0, 'character': 0},
                            'end': {'line': 0, 'character': 1},
                        },
                        'severity': 3,
                        'message': text,
                        'source': name,
                    }
                ],
            },
        }
        opts.record_msg('out', note)
        await write_message(writer, note)

    async def handle_async_request(
        msg_id: int, method: str, params: JSON | None, handler
    ):
        """Handle a single async request."""
        try:
            result = await handler(msg_id, params)
            response = {'jsonrpc': '2.0', 'id': msg_id, 'result': result}
            await reply(method, response)
        except Exception as e:  # noqa: BLE001 (a toy: log and go on)
            log(name, f"Error in async handler for {method}: {e}")

    while not should_stop:
        try:
            message = await read_message(reader)
            if message is None:
                if opts.ignore_exit:
                    log(name, "EOF on stdin, but staying alive (--ignore-exit)")
                    await asyncio.Event().wait()
                break

            method = message.get('method')
            msg_id = message.get('id')
            params = message.get('params')

            opts.record_msg('in', message)
            if method is not None and method == opts.crash_on:
                opts.crash(3)
            if method is not None and method == opts.bad_frame_on:
                log(name, f"answering {method} with a bad frame")
                writer.write(b'Content-Length: nope\r\n\r\n{}')
                await writer.drain()
                continue
            if method is not None and method == opts.close_stdin_on:
                # Our end of the pipe goes: the writer gets EPIPE
                log(name, f"closing stdin on {method}")
                null = os.open(os.devnull, os.O_RDONLY)
                os.dup2(null, 0)
                os.close(null)
                await asyncio.Event().wait()

            # Handle requests (messages with id)
            if msg_id is not None and method:
                if method == 'shutdown':
                    shutdown_seen = True
                if opts.silent and initialized and method != 'shutdown':
                    log(name, f"Not answering {method} (id={msg_id}): --silent")
                elif method in raw_request_handlers:
                    # Raw handler - it will send messages itself
                    handler = raw_request_handlers[method]

                    def send_msg(msg: JSON, method=method, msg_id=msg_id):
                        opts.record_msg(
                            'out',
                            msg,
                            method if msg.get('id') == msg_id else None,
                        )
                        write_message_sync(msg)

                    handler(msg_id, params, send_msg)
                elif method in request_handlers:
                    handler = request_handlers[method]

                    # Check if handler is async
                    if inspect.iscoroutinefunction(handler):
                        # Spawn async handler as a task
                        task = asyncio.create_task(
                            handle_async_request(
                                msg_id, method, params, handler
                            )
                        )
                        tasks.append(task)
                    else:
                        # Call sync handler directly
                        result = handler(msg_id, params)
                        response = {
                            'jsonrpc': '2.0',
                            'id': msg_id,
                            'result': result,
                        }
                        if method == 'initialize':
                            opts.report_env()
                            if opts.initialize_delay:
                                await asyncio.sleep(
                                    opts.initialize_delay / 1000
                                )
                        await reply(method, response)
                        if method == 'initialize':
                            initialized = True
                        if method == 'initialize' and opts.stall_stdin:
                            log(name, "stalling: no more reading from stdin")
                            await asyncio.Event().wait()

                    # Special handling for shutdown.  By default the
                    # server stops reading here; --lsp-exit (and the
                    # flags that imply it) waits for 'exit' instead.
                    if method == 'shutdown':
                        log(name, "shutting down")
                        should_stop = not opts.waits_for_exit
                else:
                    log(name, f"Unhandled request {method} (id={msg_id})")

            # Handle notifications (messages without id)
            elif method and msg_id is None:
                if opts.publish_did and method in (
                    'textDocument/didOpen',
                    'textDocument/didChange',
                ):
                    await publish_did(method, params or {})
                if (
                    opts.diags is not None
                    and not opts.pull
                    and method
                    in (
                        'textDocument/didOpen',
                        'textDocument/didChange',
                    )
                ):
                    await publish_diags(params or {})
                if method == 'exit' and opts.ignore_exit:
                    log(name, "Ignoring exit (--ignore-exit)")
                elif method == 'exit' and opts.waits_for_exit:
                    rc = 0 if shutdown_seen else 1
                    log(
                        name,
                        f"exit after {'' if shutdown_seen else 'no '}shutdown: rc={rc}",
                    )
                    should_stop = True
                elif method in notification_handlers:
                    notification_handlers[method](params)
                else:
                    log(name, f"got notification {method}")

            # Handle responses from client (e.g., workspace/configuration response)
            elif msg_id == 999 and method is None:
                log(
                    name,
                    f"Got response to workspace/configuration request: {message}",
                )
                # Validate response and send notification if correct
                result = message.get('result')
                if (
                    isinstance(result, list)
                    and len(result) == 1
                    and isinstance(result[0], dict)
                    and result[0].get('pythonPath') == '/usr/bin/python3'
                ):
                    # Response is correct, send success notification
                    await write_message(
                        writer,
                        {
                            'jsonrpc': '2.0',
                            'method': 'custom/requestResponseOk',
                            'params': {'server': name},
                        },
                    )
                    log(
                        name,
                        "Response validation passed, sent success notification",
                    )
                else:
                    log(name, f"Response validation FAILED: {result}")

        except Exception as e:  # noqa: BLE001 (a toy: log and stop)
            log(name, f"Error: {e}")
            break

    # Wait for all pending async tasks
    if tasks:
        log(name, f"Waiting for {len(tasks)} pending tasks")
        await asyncio.gather(*tasks)

    log(name, "stopped")
    return rc


def toy_options(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """
    Add the shared toy-server flags to PARSER.  Pass the parsed
    namespace to run_toy_server(..., opts=args).
    """
    g = parser.add_argument_group('toy server options (test2.toy_options)')
    g.add_argument(
        '--record',
        metavar='FILE',
        help='append one JSON line per message in or out, '
        'and {"exit": rc} last',
    )
    g.add_argument(
        '--pid-file', metavar='FILE', help="write this process's pid at start"
    )
    g.add_argument(
        '--crash-on',
        metavar='METHOD',
        help='exit 3 at once when METHOD arrives',
    )
    g.add_argument(
        '--exit-after',
        metavar='METHOD',
        help='exit 0 right after replying to METHOD',
    )
    g.add_argument(
        '--close-stdin-on',
        metavar='METHOD',
        help='when METHOD arrives, close stdin and wait forever',
    )
    g.add_argument(
        '--publish-diags',
        metavar='JSON',
        help='a JSON list of partial diagnostics (range, severity 2 and '
        'message default): published for the document on didOpen and '
        'didChange',
    )
    g.add_argument(
        '--publish-diags-also',
        metavar='URI',
        action='append',
        default=[],
        help='with --publish-diags, also publish them for URI (repeatable)',
    )
    g.add_argument(
        '--pull-diags',
        action='store_true',
        help='with --publish-diags: advertise diagnosticProvider and answer '
        'textDocument/diagnostic with them, instead of publishing',
    )
    g.add_argument(
        '--bad-frame-on',
        metavar='METHOD',
        help="answer METHOD with a frame whose Content-Length is 'nope', "
        'then keep running',
    )
    g.add_argument(
        '--stall-stdin',
        action='store_true',
        help='after answering initialize, stop reading stdin',
    )
    g.add_argument(
        '--initialize-delay',
        metavar='MS',
        type=int,
        default=0,
        help='delay the initialize reply by MS milliseconds',
    )
    g.add_argument(
        '--report-env',
        metavar='VAR',
        action='append',
        default=[],
        help='at initialize, record {"env": {VAR: value-or-null}} '
        '(repeatable; needs --record)',
    )
    g.add_argument(
        '--lsp-exit',
        action='store_true',
        help='keep reading after shutdown; on exit, exit 0 if '
        'shutdown came first, else 1',
    )
    g.add_argument(
        '--ignore-exit',
        action='store_true',
        help='ignore exit, EOF on stdin and SIGTERM',
    )
    g.add_argument(
        '--silent',
        action='store_true',
        help='after initialize, answer no request but shutdown '
        '(implies --lsp-exit)',
    )
    g.add_argument(
        '--publish-did',
        action='store_true',
        help='on didOpen/didChange, publish one diagnostic '
        '"<name> saw <uri> lang=<id> v=<version>" (DF-3a)',
    )
    g.add_argument(
        '--spawn-grandchild',
        action='store_true',
        help='at start, spawn a 600 s sleeper and append its pid to --pid-file',
    )
    return parser


class _ToyOpts:
    """What run_toy_server needs from a toy_options() namespace."""

    def __init__(self, ns: Any = None):
        def get(attr: str, default: Any = None) -> Any:
            return getattr(ns, attr, default) if ns is not None else default

        self.record: str | None = get('record')
        self.pid_file: str | None = get('pid_file')
        self.crash_on: str | None = get('crash_on')
        self.exit_after: str | None = get('exit_after')
        self.close_stdin_on: str | None = get('close_stdin_on')
        self.bad_frame_on: str | None = get('bad_frame_on')
        self.stall_stdin: bool = bool(get('stall_stdin', False))
        self.initialize_delay: int = get('initialize_delay', 0) or 0
        self.report_env_vars: list[str] = list(get('report_env', []) or [])
        self.lsp_exit: bool = bool(get('lsp_exit', False))
        self.ignore_exit: bool = bool(get('ignore_exit', False))
        self.silent: bool = bool(get('silent', False))
        self.spawn_grandchild: bool = bool(get('spawn_grandchild', False))
        self.publish_did: bool = bool(get('publish_did', False))
        diags = get('publish_diags')
        self.diags: list | None = json.loads(diags) if diags else None
        self.diags_also: list[str] = list(get('publish_diags_also', []) or [])
        self.pull: bool = bool(get('pull_diags', False))
        self.waits_for_exit = self.lsp_exit or self.silent or self.ignore_exit

    def _append(self, obj: JSON) -> None:
        if self.record:
            with open(self.record, 'a', encoding='utf-8') as f:
                f.write(json.dumps(obj) + '\n')

    def record_msg(
        self, direction: str, msg: JSON, method: str | None = None
    ) -> None:
        """Record MSG.  METHOD names the request a response answers."""
        if not self.record:
            return
        line: JSON = {'dir': direction}
        if 'method' in msg or method is not None:
            line['method'] = msg.get('method', method)
        if 'id' in msg:
            line['id'] = msg['id']
        for key in ('params', 'result', 'error'):
            if key in msg:
                line[key] = msg[key]
        self._append(line)

    def record_exit(self, rc: int) -> None:
        self._append({'exit': rc})

    def report_env(self) -> None:
        if self.report_env_vars:
            self._append(
                {'env': {v: os.environ.get(v) for v in self.report_env_vars}}
            )

    def crash(self, rc: int) -> None:
        log('toy', f"crashing with exit status {rc}")
        self.record_exit(rc)
        sys.stderr.flush()
        os._exit(rc)

    def start(self) -> None:
        pids = [os.getpid()]
        if self.spawn_grandchild:
            # Holds none of our stdio, so it never keeps a pipe open
            child = subprocess.Popen(
                [sys.executable, '-c', 'import time; time.sleep(600)'],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            pids.append(child.pid)
        if self.pid_file:
            with open(self.pid_file, 'w', encoding='utf-8') as f:
                f.writelines(f"{pid}\n" for pid in pids)
        if self.ignore_exit and sys.platform != 'win32':
            signal.signal(signal.SIGTERM, signal.SIG_IGN)


def read_record(path: str) -> list[JSON]:
    """The JSON lines a toy server wrote with --record."""
    with open(path, encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def pid_alive(pid: int) -> bool:
    """True if process PID exists and is not a zombie."""
    if sys.platform == 'win32':
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(
            0x1000, False, pid
        )  # QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        with open(f'/proc/{pid}/stat', encoding='ascii') as f:
            # Field 3, after the parenthesised command name, is the state
            return f.read().rsplit(')', 1)[1].split()[0] != 'Z'
    except OSError:
        return True


def run_toy_server(
    name: str,
    version: str = '1.0.0',
    capabilities: JSON | None = None,
    request_handlers: 'dict[str, Callable[[int, JSON | None], JSON | None]] | None' = None,
    notification_handlers: 'dict[str, Callable[[JSON | None], None]] | None' = None,
    raw_request_handlers: 'dict[str, Callable[[int, JSON | None, Callable[[JSON], None]], None]] | None' = None,
    opts: Any = None,
) -> None:
    """
    Run a toy LSP server for testing.

    Args:
        name: Server name for serverInfo
        version: Server version
        capabilities: Server capabilities, merged over the default
                      {'hoverProvider': True}
        request_handlers: Dict mapping method names to (msg_id, params) -> result handlers.
                         Handlers can be sync or async functions. Async handlers are spawned as tasks.
        notification_handlers: Dict mapping method names to (params) -> None handlers
        raw_request_handlers: Dict mapping method names to (msg_id, params, send_message) handlers.
                              Use sparingly. These handlers get a send_message(msg: JSON) callback
                              for sending arbitrary JSONRPC messages (e.g., duplicate responses).
                              The handler must send the response(s) manually.
        opts: Namespace from a parser given to toy_options().  Without it,
              or with its flags unset, nothing changes.
    """
    toy_opts = _ToyOpts(opts)
    toy_opts.start()

    # Default minimal capabilities; the default hover handler answers
    capabilities = {'hoverProvider': True, **(capabilities or {})}

    # Default handlers
    default_request_handlers: dict[
        str, Callable[[int, JSON | None], JSON | None]
    ] = {
        'initialize': lambda msg_id, params: {
            'capabilities': capabilities,
            'serverInfo': {'name': name, 'version': version},
        },
        'shutdown': lambda msg_id, params: None,
        'textDocument/hover': lambda msg_id, params: {
            "contents": {"kind": "markdown", "value": "oh yeah "},
            "range": {
                "start": {"line": 0, "character": 5},
                "end": {"line": 0, "character": 10},
            },
        },
    }

    # Merge user handlers (user handlers override defaults)
    if request_handlers:
        default_request_handlers.update(request_handlers)
    request_handlers = default_request_handlers
    if toy_opts.pull:
        capabilities['diagnosticProvider'] = {
            'interFileDependencies': False,
            'workspaceDiagnostics': False,
        }
        request_handlers['textDocument/diagnostic'] = lambda i, p: {
            'kind': 'full',
            'items': _toy_diags(name, toy_opts.diags),
        }

    if notification_handlers is None:
        notification_handlers = {}

    if raw_request_handlers is None:
        raw_request_handlers = {}

    # Run the async implementation
    rc = asyncio.run(
        _run_toy_server_async(
            name,
            version,
            capabilities,
            request_handlers,
            notification_handlers,
            raw_request_handlers,
            toy_opts,
        )
    )
    toy_opts.record_exit(rc)
    sys.exit(rc)


def scaled_timeout(timeout: float) -> int | float:
    """Scale timeout by TIMEOUT_SCALE environment variable (default 1.0)."""
    scale = float(os.environ.get('TIMEOUT_SCALE', '1.0'))
    return timeout * scale
