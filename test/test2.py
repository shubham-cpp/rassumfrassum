"""
Async test helpers for LSP testing.
"""

import argparse
import asyncio
import inspect
import itertools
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


def notify_sync(method: str, params: JSON) -> None:
    """Write the notification METHOD with PARAMS to stdout (a toy server's
    way to publish outside a handler)."""
    write_message_sync({'jsonrpc': '2.0', 'method': method, 'params': params})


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


def at(uri: str, line: int = 0, character: int = 0) -> JSON:
    """TextDocumentPositionParams for URI at LINE:CHARACTER."""
    return {
        'textDocument': {'uri': uri},
        'position': {'line': line, 'character': character},
    }


def run_client(main: Callable[[], Any]) -> None:
    """A client script's entry point: run the coroutine function MAIN."""
    asyncio.run(main())


def _describe(msg: JSON) -> str:
    """MSG, briefly, for a log line."""
    if 'method' not in msg:
        return f"response: id={msg.get('id')}"
    if 'id' in msg:
        return f"request: {msg['method']} id={msg['id']}"
    return f"notification: {msg['method']}"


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

    def _assert_inbox_empty(self, expected: str) -> None:
        if self._inbox:
            raise AssertionError(
                f"Expected {expected}, but inbox has: {self._inbox[0]}"
            )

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
        TimeoutError on timeout.
        """
        self._assert_inbox_empty("EOF")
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

    @staticmethod
    async def start(
        capabilities: JSON | None = None, **init_kw: Any
    ) -> 'LspTestEndpoint':
        """create() and initialize(CAPABILITIES, **INIT_KW)."""
        client = await LspTestEndpoint.create()
        await client.initialize(capabilities, **init_kw)
        return client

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

    async def ask(
        self,
        method: str,
        params: JSON | None = None,
        timeout: float | None = None,
    ) -> JSON:
        """Send a request and return its response (the whole message),
        waiting at most TIMEOUT seconds for it when TIMEOUT is given."""
        reply = self.read_response(await self.request(method, params))
        if timeout is None:
            return await reply
        return await asyncio.wait_for(reply, timeout)

    async def did_open(
        self,
        uri: str,
        text: str = '',
        lang: str = 'python',
        version: int = 1,
    ) -> None:
        """Send textDocument/didOpen for URI."""
        doc = {'uri': uri, 'languageId': lang, 'version': version, 'text': text}
        await self.notify('textDocument/didOpen', {'textDocument': doc})

    async def did_change(
        self, uri: str, version: int, *changes: str | JSON
    ) -> None:
        """Send textDocument/didChange for URI at VERSION.  Each of CHANGES
        is a contentChanges entry; a str is a full-text change."""
        content = [{'text': c} if isinstance(c, str) else c for c in changes]
        await self.notify(
            'textDocument/didChange',
            {
                'textDocument': {'uri': uri, 'version': version},
                'contentChanges': content,
            },
        )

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

        Raises TimeoutError if no message arrives within timeout.
        """
        if self._inbox:
            return self._inbox.pop(0)
        msg = await asyncio.wait_for(
            read_message(self.reader), timeout=timeout_sec
        )
        if not msg:
            raise EOFError("EOF while waiting for message")
        return msg

    async def _read_until(
        self, pred: Callable[[JSON], bool], what: str
    ) -> JSON:
        """
        The first inbox message matching PRED, else the first one read
        that does.  Messages read that don't match go to the inbox.
        """
        kept = self._take_from_inbox(pred)
        if kept is not None:
            return kept
        while True:
            msg = await read_message(self.reader)
            if not msg:
                raise EOFError(f"EOF while waiting for {what}")
            if pred(msg):
                return msg
            log(self.name, f"Skipping {_describe(msg)}")
            self._inbox.append(msg)

    async def read_notification(self, method: str) -> JSON:
        """Read messages until we get a notification with the given method."""
        msg = await self._read_until(
            lambda m: 'id' not in m and m.get('method') == method,
            f"notification {method}",
        )
        return msg['params']

    async def read_request(self, method) -> tuple[int, JSON]:
        """Read messages until we get a request for the given method"""
        msg = await self._read_until(
            lambda m: 'id' in m and m.get('method') == method,
            f"request {method}",
        )
        return (msg["id"], cast(JSON, msg.get('params')))

    async def read_response(self, req_id: int) -> JSON:
        """Read messages until we get a response with the given id."""
        return await self._read_until(
            lambda m: 'method' not in m and m.get('id') == req_id,
            f"response to id={req_id}",
        )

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
        self._assert_inbox_empty("no message")
        try:
            msg = await asyncio.wait_for(
                read_message(self.reader), timeout=timeout_sec
            )
            raise AssertionError(f"Expected no message, but got: {msg}")
        except TimeoutError:
            # This is what we expect - no message arrived
            pass


class PipeWriter:
    """A StreamWriter look-alike that feeds a StreamReader."""

    def __init__(self, sink: asyncio.StreamReader):
        self.sink = sink
        self.closed = False

    def write(self, data: bytes) -> None:
        if not self.closed:
            self.sink.feed_data(data)

    async def drain(self) -> None:
        await asyncio.sleep(0)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.sink.feed_eof()

    def is_closing(self) -> bool:
        return self.closed

    async def wait_closed(self) -> None:
        return None


def in_process_client(
    name: str = 'client',
) -> tuple[LspTestEndpoint, asyncio.StreamReader, Any]:
    """
    An LspTestEndpoint wired to in-memory streams, for run_multiplexer
    in this process: returns (client, client_reader, client_writer),
    the last two for run_multiplexer's keywords of those names.
    """
    to_rass = asyncio.StreamReader()  # rass's client_reader
    from_rass = asyncio.StreamReader()  # what rass writes to its client
    client = LspTestEndpoint(
        reader=from_rass,
        writer=cast(asyncio.StreamWriter, PipeWriter(to_rass)),
        name=name,
    )
    return client, to_rass, PipeWriter(from_rass)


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

    async def send(method: str, params: JSON, msg_id: int | None = None):
        """Send a notification, or with MSG_ID a request."""
        msg: JSON = {'jsonrpc': '2.0', 'method': method, 'params': params}
        if msg_id is not None:
            msg['id'] = msg_id
        opts.record_msg('out', msg)
        await write_message(writer, msg)

    outbound: dict[int, str] = {}  # id -> method, of our requests
    next_id = itertools.count(1)

    async def request_after_init() -> None:
        for method, params in opts.request_after_init:
            msg_id = next(next_id)
            outbound[msg_id] = method
            log(name, f"Sending request to client: {method}")
            await send(method, json.loads(params), msg_id)

    langs: dict[str, str] = {}  # uri -> languageId, for --publish-did

    async def publish_diags(params: JSON) -> None:
        doc = params.get('textDocument') or {}
        targets = [(doc.get('uri', ''), doc.get('version'))]
        targets += [(u, None) for u in opts.publish_diags_also]
        for uri, ver in targets:
            await send(
                'textDocument/publishDiagnostics',
                {
                    'uri': uri,
                    **({} if ver is None else {'version': ver}),
                    'diagnostics': _toy_diags(name, opts.publish_diags),
                },
            )

    async def publish_did(method: str, params: JSON) -> None:
        doc = params.get('textDocument') or {}
        uri = doc.get('uri', '')
        if method == 'textDocument/didOpen':
            langs[uri] = doc.get('languageId', '')
        text = (
            f"{name} saw {uri} lang={langs.get(uri, '')} v={doc.get('version')}"
        )
        await send(
            'textDocument/publishDiagnostics',
            {
                'uri': uri,
                'version': doc.get('version'),
                'diagnostics': [make_diagnostic(0, 0, 1, 3, text, name)],
            },
        )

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
                            opts.record_env()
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
                    opts.publish_diags is not None
                    and not opts.pull_diags
                    and method
                    in (
                        'textDocument/didOpen',
                        'textDocument/didChange',
                    )
                ):
                    await publish_diags(params or {})
                if method == 'initialized':
                    await request_after_init()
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

            # Replies to our --request-after-init requests
            elif method is None and (sent := outbound.pop(msg_id, None)):
                result = message.get('result')
                log(name, f"Got response to {sent} request: {message}")
                if opts.expect_response is None:
                    pass
                elif result == opts.expect_response:
                    await send('custom/requestResponseOk', {'server': name})
                    log(name, "Response as expected, sent requestResponseOk")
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


# The shared toy-server flags: (flag, add_argument keywords).  _ToyOpts
# gets one attribute per flag, named by its dest, with these defaults.
_TOY_FLAGS: list[tuple[str, dict[str, Any]]] = [
    (
        '--record',
        {
            'metavar': 'FILE',
            'help': 'append one JSON line per message in or out, '
            'and {"exit": rc} last',
        },
    ),
    (
        '--pid-file',
        {'metavar': 'FILE', 'help': "write this process's pid at start"},
    ),
    (
        '--crash-on',
        {'metavar': 'METHOD', 'help': 'exit 3 at once when METHOD arrives'},
    ),
    (
        '--exit-after',
        {'metavar': 'METHOD', 'help': 'exit 0 right after replying to METHOD'},
    ),
    (
        '--close-stdin-on',
        {
            'metavar': 'METHOD',
            'help': 'when METHOD arrives, close stdin and wait forever',
        },
    ),
    (
        '--publish-diags',
        {
            'metavar': 'JSON',
            'type': json.loads,
            'help': 'a JSON list of partial diagnostics (range, severity 2 and '
            'message default): published for the document on didOpen and '
            'didChange',
        },
    ),
    (
        '--publish-diags-also',
        {
            'metavar': 'URI',
            'action': 'append',
            'default': [],
            'help': 'with --publish-diags, also publish them for URI (repeatable)',
        },
    ),
    (
        '--pull-diags',
        {
            'action': 'store_true',
            'help': 'with --publish-diags: advertise diagnosticProvider and '
            'answer textDocument/diagnostic with them, instead of publishing',
        },
    ),
    (
        '--bad-frame-on',
        {
            'metavar': 'METHOD',
            'help': "answer METHOD with a frame whose Content-Length is 'nope', "
            'then keep running',
        },
    ),
    (
        '--stall-stdin',
        {
            'action': 'store_true',
            'help': 'after answering initialize, stop reading stdin',
        },
    ),
    (
        '--initialize-delay',
        {
            'metavar': 'MS',
            'type': int,
            'default': 0,
            'help': 'delay the initialize reply by MS milliseconds',
        },
    ),
    (
        '--report-env',
        {
            'metavar': 'VAR',
            'action': 'append',
            'default': [],
            'help': 'at initialize, record {"env": {VAR: value-or-null}} '
            '(repeatable; needs --record)',
        },
    ),
    (
        '--lsp-exit',
        {
            'action': 'store_true',
            'help': 'keep reading after shutdown; on exit, exit 0 if '
            'shutdown came first, else 1',
        },
    ),
    (
        '--ignore-exit',
        {
            'action': 'store_true',
            'help': 'ignore exit, EOF on stdin and SIGTERM',
        },
    ),
    (
        '--silent',
        {
            'action': 'store_true',
            'help': 'after initialize, answer no request but shutdown '
            '(implies --lsp-exit)',
        },
    ),
    (
        '--publish-did',
        {
            'action': 'store_true',
            'help': 'on didOpen/didChange, publish one diagnostic '
            '"<name> saw <uri> lang=<id> v=<version>" (DF-3a)',
        },
    ),
    (
        '--spawn-grandchild',
        {
            'action': 'store_true',
            'help': 'at start, spawn a 600 s sleeper and append its pid to '
            '--pid-file',
        },
    ),
    (
        '--request-after-init',
        {
            'nargs': 2,
            'metavar': ('METHOD', 'PARAMS'),
            'action': 'append',
            'default': [],
            'help': 'on initialized, send the client a METHOD request with the '
            'JSON PARAMS (repeatable)',
        },
    ),
    (
        '--expect-response',
        {
            'metavar': 'JSON',
            'type': json.loads,
            'help': 'when a --request-after-init reply has this result, notify '
            'custom/requestResponseOk {"server": <name>}',
        },
    ),
]


def toy_options(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """
    Add the shared toy-server flags to PARSER.  Pass the parsed
    namespace to run_toy_server(..., opts=args).
    """
    g = parser.add_argument_group('toy server options (test2.toy_options)')
    for flag, kwargs in _TOY_FLAGS:
        g.add_argument(flag, **kwargs)
    return parser


def toy_args(name: str | None = None, **flags: Any) -> argparse.Namespace:
    """
    Parse a toy server's command line: --name (required, unless NAME
    is its default), the toy_options() flags, and FLAGS.  Each FLAGS
    keyword foo_bar is a --foo-bar option: None makes it a plain one,
    True a switch, a list a repeatable one (that list its default), any
    other non-dict value its default and type; a dict is add_argument's
    keywords.
    """
    parser = toy_options(argparse.ArgumentParser())
    parser.add_argument('--name', required=name is None, default=name)
    for key, spec in flags.items():
        if spec is None:
            spec = {}
        elif spec is True:
            spec = {'action': 'store_true'}
        elif isinstance(spec, list):
            spec = {'action': 'append', 'default': spec}
        elif not isinstance(spec, dict):
            spec = {'type': type(spec), 'default': spec}
        parser.add_argument('--' + key.replace('_', '-'), **spec)
    return parser.parse_args()


class _ToyOpts:
    """
    What run_toy_server needs from a toy_options() namespace: one
    attribute per _TOY_FLAGS dest, its default when NS lacks it.
    """

    record: str | None
    pid_file: str | None
    crash_on: str | None
    exit_after: str | None
    close_stdin_on: str | None
    publish_diags: list | None
    publish_diags_also: list[str]
    pull_diags: bool
    bad_frame_on: str | None
    stall_stdin: bool
    initialize_delay: int
    report_env: list[str]
    lsp_exit: bool
    ignore_exit: bool
    silent: bool
    publish_did: bool
    spawn_grandchild: bool
    request_after_init: list[list[str]]
    expect_response: Any

    def __init__(self, ns: Any = None):
        defaults = toy_options(argparse.ArgumentParser()).parse_args([])
        for dest, default in vars(defaults).items():
            setattr(self, dest, getattr(ns, dest, default))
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

    def record_env(self) -> None:
        if self.report_env:
            self._append(
                {'env': {v: os.environ.get(v) for v in self.report_env}}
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
    if toy_opts.pull_diags:
        capabilities['diagnosticProvider'] = {
            'interFileDependencies': False,
            'workspaceDiagnostics': False,
        }
        request_handlers['textDocument/diagnostic'] = lambda i, p: {
            'kind': 'full',
            'items': _toy_diags(name, toy_opts.publish_diags),
        }

    if notification_handlers is None:
        notification_handlers = {}

    if raw_request_handlers is None:
        raw_request_handlers = {}

    # Run the async implementation
    rc = asyncio.run(
        _run_toy_server_async(
            name,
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
