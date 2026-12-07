"""
rassumfrassum - A simple LSP multiplexer that forwards JSONRPC messages.
"""

import argparse
import asyncio
import json
import os
import secrets
import shlex
import signal
import sys
import time
import traceback
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, cast

from .frassum import DirectResponse, LspLogic, PayloadItem, Server
from .json import (
    JSON,
    FramingError,
    ParseError,
    encode_message,
)
from .json import (
    read_message as read_lsp_message,
)
from .json import (
    write_message as write_lsp_message,
)
from .logsetup import flush_logs
from .protocol import (
    INTERNAL_ERROR,
    INVALID_REQUEST,
    PARSE_ERROR,
    REQUEST_CANCELLED,
    REQUEST_FAILED,
    cancel_stragglers,
    client_message_kind,
)
from .serverspec import (
    LaunchFailed,
    ServerCrashed,
    ServerLaunchError,
    ServerSpec,
    check_launchable,
    launch,
)
from .srvstderr import (
    StderrMode,
    StderrRing,
    death_cause,
    drain_stderr,
    exit_report,
)
from .strategy import NO_ROUTES, empty_for
from .util import debug, error, event, fatal, log, warn

# JSONRPC request IDs can be strings or integers
ReqId = str | int

# How long the client's 'shutdown' waits for the servers' replies
SHUTDOWN_REPLY_TIMEOUT_S = 2.0

# Every forwarded request, and every rass-originated request_server,
# ends this long after dispatch (option --request-timeout-ms)
REQUEST_TIMEOUT_S = 30.0

# What a cancelled request gets.  Late server replies are dropped.
REQUEST_CANCELLED_ERROR = {
    "code": REQUEST_CANCELLED,
    "message": "[rass] request cancelled",
}

# On cancel, these get the server's own reply, not -32800 (D6): the
# server may have applied an edit or run a command anyway
_NON_IDEMPOTENT = frozenset(
    {
        "workspace/executeCommand",
        "textDocument/rename",
        "workspace/willRenameFiles",
        "workspace/willCreateFiles",
        "workspace/willDeleteFiles",
        "textDocument/willSaveWaitUntil",
        "codeAction/resolve",
    }
)

# From the reap clock's start (the last 'exit' enqueued, client EOF),
# how long servers get to exit on their own (SPEC-core-protocol §2.4)
EXIT_GRACE_S = 1.0

# Then each server's process group gets SIGTERM, and this long before
# SIGKILL
TERM_GRACE_S = 0.5

# On SIGTERM/SIGINT both graces collapse to this (§2.5)
SIGNAL_GRACE_S = 0.05


# A server whose input queue grows past this has stopped reading
# (SPEC-core-protocol §1.4)
HUNG_QUEUE_BYTES = 16 * 1024 * 1024


# After a server's stdout hits EOF, how long to wait for its exit status
DEATH_GRACE_S = 0.2

# After a server's process exits, how long its reader may run to EOF
# before the exit is its death (SPEC-crash-isolation §1, C-9)
EOF_GRACE_S = 0.5


# The 'shutdown' reply of a server whose stdout closed first
_SERVER_EXITED: dict = {"message": "the server exited"}


async def death_of(
    label: str,
    process: asyncio.subprocess.Process,
    grace: float = DEATH_GRACE_S,
) -> ServerCrashed:
    """The ServerCrashed for LABEL, whose stdout just hit EOF.

    Wait up to GRACE seconds for PROCESS to exit; returncode is None if
    it is still running then."""
    try:
        await asyncio.wait_for(process.wait(), grace)
    except asyncio.TimeoutError:
        pass
    return ServerCrashed(label, process.returncode)


class InferiorProcess:
    """A server subprocess and its associated logical server info."""

    def __init__(self, process, server):
        self.process = process
        self.server = server
        self.ring = StderrRing()
        self.stderr_mode: StderrMode = 'log'
        self.started_at = time.monotonic()
        self.stderr_task: asyncio.Task | None = None
        # Outbound messages, written by writer_task (SPEC-core-protocol
        # §1.1): None asks the writer to close stdin after the rest
        self.outq: asyncio.Queue[bytes | None] = asyncio.Queue()
        self.queued_bytes = 0
        self.writer_task: asyncio.Task | None = None
        self.writer_done = False
        # Set past HUNG_QUEUE_BYTES; nothing more is queued then
        self.hung = False
        self.on_hung: Callable[[InferiorProcess], None] | None = None
        # Called when writing to the server's stdin fails
        self.on_write_error: (
            Callable[[InferiorProcess, OSError], None] | None
        ) = None
        # The server's own process group (see _own_group), or None
        self.pgid: int | None = None

    def __repr__(self):
        return f"InferiorProcess({self.name})"

    process: asyncio.subprocess.Process
    server: Server

    @property
    def stdin(self) -> asyncio.StreamWriter:
        # Never None: launch_server() opens stdin and stdout as pipes
        return cast(asyncio.StreamWriter, self.process.stdin)

    @property
    def stdout(self) -> asyncio.StreamReader:
        return cast(asyncio.StreamReader, self.process.stdout)

    @property
    def stderr(self) -> asyncio.StreamReader:
        return cast(asyncio.StreamReader, self.process.stderr)

    @property
    def name(self) -> str:
        """The server's label: stable from launch to exit."""
        return self.server.label


# rass's own request ids are "rass-NONCE-N", so a client's ids can't
# match them by accident (SPEC-core-protocol §4.4)
RASS_ID_NONCE = secrets.token_hex(4)


def enqueue(proc: InferiorProcess, message: JSON) -> bool:
    """Queue MESSAGE for PROC's writer, serialized now.  Never blocks:
    a server that stopped reading only grows its own queue.  False if
    the writer has stopped (PROC's stdin is closed or broken)."""
    if proc.writer_done or proc.hung or proc.server.dead:
        return False
    data = encode_message(message)
    proc.queued_bytes += len(data)
    proc.outq.put_nowait(data)
    if proc.queued_bytes > HUNG_QUEUE_BYTES:
        proc.hung = True
        if proc.on_hung:
            proc.on_hung(proc)
    return True


def close_stdin(proc: InferiorProcess) -> None:
    """Close PROC's stdin once everything queued before is written."""
    if not proc.writer_done:
        proc.outq.put_nowait(None)


async def server_writer(proc: InferiorProcess) -> None:
    """Write PROC's queue to its stdin, one message at a time.  Ends at
    the close marker or at the first closed-pipe error."""
    stdin = proc.stdin
    # Python < 3.12 logs "Future exception was never retrieved" when a
    # broken stdin's close waiter is never awaited; retrieve it here.
    waiter = getattr(getattr(stdin, '_protocol', None), '_stdin_closed', None)
    if isinstance(waiter, asyncio.Future):
        waiter.add_done_callback(lambda f: f.cancelled() or f.exception())
    try:
        while (data := await proc.outq.get()) is not None:
            try:
                stdin.write(data)
                await stdin.drain()
            finally:
                proc.queued_bytes -= len(data)
    except OSError as e:
        # BrokenPipeError, ConnectionResetError, WinError 232, ...
        debug(f"[{proc.name}] stdin closed: {e!r}")
        if proc.on_write_error:
            proc.on_write_error(proc, e)
    except RuntimeError as e:
        debug(f"[{proc.name}] stdin closed: {e!r}")
    finally:
        proc.writer_done = True
        # Never wait on the pipe: drop unwritten bytes rather than
        # block on a server that stopped reading
        try:
            transport = stdin.transport
            if transport.get_write_buffer_size() > 0:
                transport.abort()
            else:
                stdin.close()
        except Exception:  # noqa: BLE001, S110 (already closed)
            pass


@dataclass
class AggregationState:
    """Per-request state of a forwarded client request, created at
    dispatch (SPEC-core-protocol §1.1, §3.2).  OUTSTANDING holds the
    targets that have not answered yet."""

    outstanding: set[InferiorProcess]
    id: ReqId
    method: str
    aggregate: dict[int, PayloadItem]
    dispatched: bool | str = False
    timer: asyncio.TimerHandle | None = None  # the aggregation timer
    deadline: asyncio.TimerHandle | None = None  # §1.7
    fallback: asyncio.TimerHandle | None = None  # cancelled, D6
    params: Any = None  # the client's params, for process_responses
    # True while the request is still being written to its targets:
    # replies are recorded, completion waits (SPEC-core-protocol §1.1)
    dispatching: bool = False

    def stop_timers(self) -> None:
        for t in (self.timer, self.deadline, self.fallback):
            if t is not None:
                t.cancel()


def open_request(
    req_id: ReqId, method: str, targets: Iterable[Any]
) -> AggregationState:
    """The state of REQ_ID, just forwarded to TARGETS."""
    return AggregationState(
        outstanding=set(targets), id=req_id, method=method, aggregate={}
    )


def record_reply(ag: AggregationState, proc: Any, item: PayloadItem) -> None:
    """PROC answered AG's request with ITEM."""
    ag.aggregate[id(proc)] = item
    ag.outstanding.discard(proc)


def outstanding_text(ag: AggregationState) -> str:
    labels = sorted(getattr(p, 'name', str(p)) for p in ag.outstanding)
    return f"inflight id={ag.id} outstanding=[{', '.join(labels)}]"


def log_message(direction: str, message: JSON, method: str) -> None:
    """
    Log a JSONRPC message to stderr with extra indications
    """
    id = message.get("id")
    prefix = method
    if id is not None:
        prefix += f"[{id}]"

    # Format: [timestamp] --> method_name {...json...}
    event(f"{direction} {prefix} {json.dumps(message, ensure_ascii=False)}")


async def launch_server(
    spec: ServerSpec, stderr_mode: StderrMode = 'log'
) -> InferiorProcess:
    """Launch a single LSP server subprocess.  In 'inherit' mode its
    stderr is rass's own, not a pipe."""
    log(f"Launching {spec.label}: {shlex.join(spec.cmd)}")
    if spec.cwd is not None:
        debug(f"[{spec.label}] cwd: {spec.cwd}")
    if spec.env:
        # Keys only: values may be secrets
        debug(f"[{spec.label}] env keys: {', '.join(sorted(spec.env))}")
    process = await launch(spec, capture_stderr=stderr_mode != 'inherit')
    server = Server(spec=spec)
    proc = InferiorProcess(process=process, server=server)
    proc.stderr_mode = stderr_mode
    proc.pgid = _own_group(process.pid)
    server.cookie = proc
    return proc


def _own_group(pid: int) -> int | None:
    """PID's process group, which launch() made its own; None if not
    POSIX or if it is rass's group, which is never signalled."""
    if os.name != 'posix':
        return None
    try:
        pgid = os.getpgid(pid)
    except (ProcessLookupError, PermissionError):
        return None
    return pgid if pgid != os.getpgrp() else None


def _drop_optional(
    e: ServerLaunchError, skipped: list[ServerLaunchError] | None
) -> None:
    warn(f"optional server '{e.label}' not started: {e.reason_text}")
    if skipped is not None:
        skipped.append(e)


def _group_alive(p: InferiorProcess) -> bool:
    """Whether P's process group still has members (its leader may be
    gone), or, without a group, whether P itself still runs."""
    if p.pgid is None:
        return p.process.returncode is None
    try:
        os.killpg(p.pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # a member we may not signal; still there
    return True


def _signal(p: InferiorProcess, sig: int) -> None:
    """Send SIG to P's process group, or (no group, Windows) to P."""
    try:
        if p.pgid is not None:
            os.killpg(p.pgid, sig)
        elif sig == signal.SIGTERM:
            p.process.terminate()
        else:
            p.process.kill()
    except (ProcessLookupError, PermissionError):
        pass


async def _wait_exits(procs: list[InferiorProcess], timeout: float) -> None:
    """Wait up to TIMEOUT for PROCS' leaders to exit and their groups
    to empty."""
    end = time.monotonic() + timeout
    waits = [
        asyncio.ensure_future(p.process.wait())
        for p in procs
        if p.process.returncode is None
    ]
    if waits:
        _, pending = await asyncio.wait(waits, timeout=timeout)
        for w in pending:
            w.cancel()
    # Grandchildren outlive their leader by a moment after a group signal
    while any(_group_alive(p) for p in procs) and time.monotonic() < end:
        await asyncio.sleep(0.02)


async def kill_groups(procs: list[InferiorProcess]) -> None:
    """SIGTERM every group of PROCS that still has members, wait
    TERM_GRACE_S, then SIGKILL what is left (SPEC-core-protocol §2.4)."""
    for sig in (signal.SIGTERM, getattr(signal, 'SIGKILL', signal.SIGTERM)):
        live = [p for p in procs if _group_alive(p)]
        if not live:
            return
        for p in live:
            name = getattr(signal.Signals(sig), 'name', str(sig))
            warn(f"Server {p.name} did not exit; sending {name}")
            _signal(p, sig)
        await _wait_exits(live, TERM_GRACE_S)


async def abort_started(procs: list[InferiorProcess]) -> None:
    """Kill PROCS' groups after a failed launch."""
    await kill_groups(procs)


async def launch_servers(
    specs: list[ServerSpec],
    on_launch: 'Callable[[InferiorProcess], None] | None' = None,
    stderr_mode: StderrMode = 'log',
    skipped: list[ServerLaunchError] | None = None,
) -> list[InferiorProcess]:
    """Launch SPECS in order (the launch-failure policy, D7).

    Every cwd and executable is checked before anything is spawned.
    Optional servers that cannot start are dropped with a warning, and
    their errors appended to SKIPPED.
    Raise LaunchFailed with every non-optional error; if a spawn fails,
    the servers already started are terminated first."""
    errors: list[ServerLaunchError] = []
    launchable: list[ServerSpec] = []
    for spec in specs:
        try:
            check_launchable(spec)
        except ServerLaunchError as e:
            if spec.optional:
                _drop_optional(e, skipped)
            else:
                errors.append(e)
            continue
        launchable.append(spec)
    if errors:
        raise LaunchFailed(errors)

    procs: list[InferiorProcess] = []
    for spec in launchable:
        try:
            p = await launch_server(spec, stderr_mode)
        except ServerLaunchError as e:
            if spec.optional:
                _drop_optional(e, skipped)
                continue
            await abort_started(procs)
            raise LaunchFailed([e]) from e
        procs.append(p)
        if on_launch is not None:
            on_launch(p)
    return procs


def stderr_mode_of(opts: argparse.Namespace) -> StderrMode:
    """--server-stderr, or 'discard' for --quiet-server (an alias)."""
    if getattr(opts, 'quiet_server', False):
        return 'discard'
    return getattr(opts, 'server_stderr', None) or 'log'


async def run_multiplexer(
    specs: list[ServerSpec],
    logic_class: type[LspLogic],
    *,
    opts: argparse.Namespace,
    client_reader: asyncio.StreamReader,
    client_writer: asyncio.StreamWriter,
    on_launch: 'Callable[[InferiorProcess], None] | None' = None,
    stop: asyncio.Event | None = None,
) -> int:
    """
    Main multiplexer: serve the client on CLIENT_READER/CLIENT_WRITER.

    Return the exit code.  ON_LAUNCH, if given, is called with each
    InferiorProcess right after it launches.  When STOP (set by main's
    signal handlers) is set, run the collapsed signal schedule (§2.5)
    and return; the caller picks the exit code then.
    """
    stderr_mode = stderr_mode_of(opts)
    skipped: list[ServerLaunchError] = []
    procs = await launch_servers(specs, on_launch, stderr_mode, skipped)

    log(f"Logic class: {logic_class}")

    # Track ongoing aggregations: key -> AggregationState
    response_aggregations: dict[ReqId, AggregationState] = {}

    # Track which request IDs need aggregation: id -> (method, params, responders)
    inflight_requests: dict[ReqId, tuple[str, JSON, set[InferiorProcess]]] = {}

    # Track server requests to remap IDs
    # remapped_id -> (original_server_id, server, method, params)
    server_request_mapping: dict[
        ReqId, tuple[ReqId, InferiorProcess, str, JSON]
    ] = {}
    # (server, original_server_id) -> remapped_id, for a server's
    # $/cancelRequest (SPEC-core-protocol §4.3)
    server_request_remapped: dict[tuple[Server, ReqId], ReqId] = {}
    next_remapped_id = 0

    # Track rass-originated requests to servers
    # rass_request_id -> (server, method, params, future)
    rass_request_mapping: dict[
        ReqId, tuple[InferiorProcess, str, JSON, asyncio.Future]
    ] = {}
    next_rass_request_id = 0

    # Track rass-originated requests to client
    # rass_request_id -> (method, params, future)
    rass_client_request_mapping: dict[
        ReqId, tuple[str, JSON, asyncio.Future]
    ] = {}

    # Track shutdown state
    shutting_down = False
    # Each server's 'shutdown' reply future and when it was enqueued;
    # its 'exit' is held until then (§2.3)
    shutdown_sent: dict[InferiorProcess, tuple[asyncio.Future, float]] = {}
    # Servers whose stdout hit EOF: no reply will ever come from them
    stdout_closed: set[InferiorProcess] = set()
    # Set when a server's reader reaches EOF (SPEC-crash-isolation §1)
    eof_seen: dict[InferiorProcess, asyncio.Event] = {
        p: asyncio.Event() for p in procs
    }
    # Set when rass ends the session itself (a hung server): the client
    # reader is cancelled and leaves through its normal cleanup
    quitting = False
    # Set by reap_servers before it cancels the leftover readers
    reaped = False
    # Servers whose 'exit' is enqueued
    exit_enqueued: set[InferiorProcess] = set()
    client_task: asyncio.Future | None = None
    # Exit status: 1 if the client sends 'exit' without 'shutdown'
    exit_rc = 0

    log(f"Primary server: {procs[0].name}")
    if len(procs) > 1:
        secondaries = [i.name for i in procs[1:]]
        log(f"Secondary servers: {', '.join(secondaries)}")
    if opts.delay_ms > 0:
        log(f"Delaying server responses by {opts.delay_ms}ms")

    def _write_to_client(message: JSON, method: str, direction="<--") -> bool:
        """Write MESSAGE to the client now, or after --delay-ms in a
        task.  True if the caller should drain."""
        if opts.delay_ms > 0:

            async def delayed_send():
                await asyncio.sleep(opts.delay_ms / 1000.0)
                log_message(direction, message, method)
                await write_lsp_message(client_writer, message)

            asyncio.create_task(delayed_send())
            return False
        log_message(direction, message, method)
        client_writer.write(encode_message(message))
        return True

    async def _send_to_client(message: JSON, method: str, direction="<--"):
        """Send a message to the client, with optional delay."""
        if _write_to_client(message, method, direction):
            await client_writer.drain()

    request_timeout_s = (
        getattr(opts, "request_timeout_ms", None) or REQUEST_TIMEOUT_S * 1000
    ) / 1000.0

    def _answer(
        id: ReqId, response: JSON, method: str, *, forwarded: bool = True
    ) -> bool:
        """The only writer of responses to the client.  A FORWARDED
        reply whose id is no longer inflight is dropped, so each
        request is answered once; rass-originated replies bypass the
        check (SPEC-core-protocol §3.4).  Synchronous, so a timer
        callback can answer; True if the caller should drain."""
        if forwarded and id not in inflight_requests:
            debug(f"Not answering {method} {id} again")
            return False
        inflight_requests.pop(id, None)
        # The request is complete: drop its state and stop its timers
        if ag := response_aggregations.pop(id, None):
            ag.dispatched = ag.dispatched or True
            ag.stop_timers()
        response["id"] = id
        response["jsonrpc"] = "2.0"
        return _write_to_client(response, method)

    async def _respond_to_client(
        id: ReqId, response: JSON, method: str, *, forwarded: bool = True
    ):
        if _answer(id, response, method, forwarded=forwarded):
            await client_writer.drain()

    # Messages produced before the client's 'initialize' is read wait
    # here; flushed right after reading it (SPEC-crash-isolation §5)
    pre_initialize: list[tuple[str, JSON]] | None = [
        (
            "window/showMessage",
            {
                "type": 2,
                "message": f"[rass] {e.label} (optional) was not started: {e.brief}",
            },
        )
        for e in skipped
    ]

    async def notify_client(method: str, payload: JSON):
        """Send a notification to the client (for use by logic layer)."""
        if shutting_down:
            debug(f"Skipping notification to client (shutting down): {method}")
            return
        if pre_initialize is not None:
            debug(f"Holding {method} until the client's initialize")
            pre_initialize.append((method, payload))
            return
        message = {
            "jsonrpc": "2.0",
            "method": method,
            "params": payload,
        }
        await _send_to_client(message, method)

    async def request_client(method: str, payload: JSON) -> tuple[bool, JSON]:
        """
        Send a request to the client and wait for response (for use by logic layer).

        Returns:
            tuple of (is_error, response_payload)
        """
        nonlocal next_rass_request_id

        if shutting_down:
            debug(f"Skipping request to client (shutting down): {method}")
            return (True, {"message": "Shutting down"})

        # Allocate a unique string request ID
        rass_req_id = f"rass-{RASS_ID_NONCE}-{next_rass_request_id}"
        next_rass_request_id += 1

        # Create a future to wait for the response
        future: asyncio.Future[tuple[bool, JSON]] = asyncio.Future()

        # Track this request
        rass_client_request_mapping[rass_req_id] = (method, payload, future)

        # Send the request to the client
        message = {
            "jsonrpc": "2.0",
            "id": rass_req_id,
            "method": method,
            "params": payload,
        }
        await _send_to_client(message, method)
        log_message("<-r", message, method)

        # Wait for the response, up to the request deadline
        try:
            is_error, response_payload = await asyncio.wait_for(
                future, request_timeout_s
            )
        except asyncio.TimeoutError:
            rass_client_request_mapping.pop(rass_req_id, None)
            warn(f"No reply from the client to {method} {rass_req_id}")
            await notify_client("$/cancelRequest", {"id": rass_req_id})
            raise
        return (is_error, response_payload)

    async def request_server(
        server: Server, method: str, payload: JSON
    ) -> tuple[bool, JSON]:
        """
        Send a request to a server and wait for response (for use by logic layer).

        Returns:
            tuple of (is_error, response_payload)
        """
        nonlocal next_rass_request_id

        if shutting_down:
            debug(f"Skipping request to server (shutting down): {method}")
            return (True, {"message": "Shutting down"})

        # Get the proc for this server
        proc = cast(InferiorProcess, server.cookie)
        if server.dead:
            # No reply would come (SPEC-crash-isolation §2 #4)
            return (True, exited_error(proc))

        # Allocate a unique string request ID
        rass_req_id = f"rass-{RASS_ID_NONCE}-{next_rass_request_id}"
        next_rass_request_id += 1

        # Create a future to wait for the response
        future: asyncio.Future[tuple[bool, JSON]] = asyncio.Future()

        # Track this request
        rass_request_mapping[rass_req_id] = (proc, method, payload, future)

        # Send the request to the server
        message = {
            "jsonrpc": "2.0",
            "id": rass_req_id,
            "method": method,
            "params": payload,
        }
        if enqueue(proc, message):
            log_message(f"[{proc.name}] r->", message, method)

        # Wait for the response, up to the request deadline
        try:
            is_error, response_payload = await asyncio.wait_for(
                future, request_timeout_s
            )
        except asyncio.TimeoutError:
            rass_request_mapping.pop(rass_req_id, None)
            warn(f"No reply from {proc.name} to {method} {rass_req_id}")
            enqueue(
                proc,
                {
                    "jsonrpc": "2.0",
                    "method": "$/cancelRequest",
                    "params": {"id": rass_req_id},
                },
            )
            raise
        return (is_error, response_payload)

    async def notify_server(server: Server, method: str, payload: JSON) -> None:
        """
        Send a notification to a server (for use by logic layer).
        """
        if shutting_down:
            debug(f"Skipping notification to server (shutting down): {method}")
            return

        # Get the proc for this server
        proc = cast(InferiorProcess, server.cookie)

        # Send the notification to the server
        message = {
            "jsonrpc": "2.0",
            "method": method,
            "params": payload,
        }
        if enqueue(proc, message):
            log_message(f"[{proc.name}] -->", message, method)

    # Instantiate logic with callbacks
    logic = logic_class(
        [p.server for p in procs],
        notify_client,
        request_client,
        request_server,
        notify_server,
        opts,
    )
    logic.aggregation_count = lambda: len(response_aggregations)
    # The validated route table (SPEC-preset-routing; main builds it)
    logic.routes = getattr(opts, 'routes', NO_ROUTES)

    def _reconstruct(ag: AggregationState) -> JSON:
        """Reconstruct payload part of response from aggregation state."""

        payload, is_error = logic.process_responses(
            ag.method, list(ag.aggregate.values()), ag.params
        )

        return {
            "error" if is_error else "result": payload,
        }

    def _forget_aggregation(ag: AggregationState) -> None:
        """Drop AG once it is answered, so a client reusing its id
        starts afresh.  Later replies to it are dropped as unknown."""
        if response_aggregations.get(ag.id) is ag:
            del response_aggregations[ag.id]
        ag.stop_timers()

    def send_cancels(ag: AggregationState) -> None:
        """Cancel AG's request on the targets that have not answered."""
        for p in cancel_stragglers(ag, enqueue):
            log_message(
                f"[{p.name}] -->",
                {"method": "$/cancelRequest", "params": {"id": ag.id}},
                "$/cancelRequest",
            )

    def request_deadline(ag: AggregationState) -> None:
        """Answer AG's request if nothing has by the deadline (§1.7):
        what has arrived, or null; -32803 for non-idempotent methods
        and initialize.  Then cancel the targets that never answered.
        No server is declared dead."""
        if response_aggregations.get(ag.id) is not ag or ag.dispatched:
            return
        ag.dispatched = "deadline"
        silent = [p.name for p in procs if p in ag.outstanding]
        warn(
            f"No reply to {ag.method} {ag.id} after {request_timeout_s:g}s "
            f"from {', '.join(silent)}"
        )
        if ag.method in _NON_IDEMPOTENT or ag.method == "initialize":
            label = silent[0] if silent else "?"
            response: JSON = {
                "error": {
                    "code": REQUEST_FAILED,
                    "message": f"[rass] no reply from {label}",
                }
            }
        elif ag.aggregate:
            response = _reconstruct(ag)
        else:
            response = {"result": empty_for(ag.method)}
        _answer(ag.id, response, ag.method)
        send_cancels(ag)

    def late_initialize(ag: AggregationState) -> bool:
        """The initialize timer of AG expired (SPEC-CI §1, R12): every
        outstanding secondary is dead.  A late primary is waited for,
        under the request deadline; return True while it is."""
        # Their cleanup drops them from AG (row 3)
        for p in [p for p in procs[1:] if p in ag.outstanding]:
            on_server_death(p, "initialize timed out")
        if procs[0] not in ag.outstanding:
            return False
        warn(
            f"{procs[0].server.label} (primary) has not answered initialize "
            f"in {logic.get_aggregation_timeout_ms('initialize')} ms; "
            "waiting for it"
        )
        return True

    def _start_aggregation(ag: AggregationState, wait_s: float) -> None:
        """(Re)arm AG's aggregation timer to fire in WAIT_S, unless it
        already fires sooner (or has fired)."""
        loop = asyncio.get_running_loop()
        if ag.timer is not None:
            if loop.time() + wait_s >= ag.timer.when():
                return
            ag.timer.cancel()
        debug(f"Aggregation for {ag.method} ({id(ag)}) ends in {wait_s:g}s")
        ag.timer = loop.call_later(wait_s, send_whatever_is_there, ag)

    def send_whatever_is_there(ag: AggregationState) -> None:
        log(f"Timeout for aggregation for {ag.method} ({id(ag)})!")
        if ag.method == "initialize" and late_initialize(ag):
            return
        ag.dispatched = "timed-out"
        send_cancels(ag)
        _forget_aggregation(ag)
        _answer(ag.id, _reconstruct(ag), ag.method)

    async def _continue_aggregation(item, ag):
        """Add a reply to AG; answer once every target has."""
        proc = cast(InferiorProcess, item.server.cookie)
        method = ag.method

        if ag.dispatched:
            debug(
                f"Tardy response from {item.server.name} for {method} ({id(ag)})"
            )
            return

        record_reply(ag, proc, item)
        debug(outstanding_text(ag))
        if not ag.dispatching:
            await _settle(ag)

    async def _settle(ag: AggregationState) -> None:
        """AG got a reply: answer it, or (re)arm its timer."""
        method = ag.method
        if ag.outstanding:
            # The first reply starts the aggregation timer (§10)
            if ag.timer is None:
                _start_aggregation(
                    ag, logic.get_aggregation_timeout_ms(method) / 1000.0
                )
            verdict = logic.ready(
                method,
                list(ag.aggregate.values()),
                [p.server for p in ag.outstanding],
            )
            if verdict is True:
                debug(f"Early dispatch for {method} ({id(ag)})")
                ag.dispatched = "early"
                send_cancels(ag)
            elif verdict is not False and isinstance(verdict, (int, float)):
                _start_aggregation(ag, max(0.0, float(verdict)))
                return
            else:
                return
        else:
            debug(f"Completing aggregation for {method} ({id(ag)})!")
            ag.dispatched = True
        _forget_aggregation(ag)
        await _respond_to_client(ag.id, _reconstruct(ag), method)

    async def handle_client_request(
        req_id: ReqId, method: str, params: JSON | None
    ):
        """Handle a single client request, inline in the dispatcher: it
        only enqueues, so it never waits on a server."""
        # The logic sees {} for absent params; {} is forwarded as no params
        params = params if params is not None else {}
        # Determine which servers to route to or get direct response
        result = await logic.on_client_request(
            method, params, [proc.server for proc in procs]
        )

        # Respond at once without forwarding?  A cancel for REQ_ID is
        # dispatched after this, so it cannot have been cancelled yet.
        if isinstance(result, DirectResponse):
            await _respond_to_client(
                req_id,
                {"error" if result.is_error else "result": result.payload},
                method,
            )
            return

        # Otherwise, forward to selected servers.  A logic class's own
        # list passes admits() too (SPEC-RA §1, F-14)
        target_servers = [t for t in result if logic.admits(t, method, params)]
        if target_servers:
            # Record who must answer before the first write: a target
            # may reply while process_request awaits for the next one
            target_procs = {
                cast(InferiorProcess, s.cookie) for s in target_servers
            }
            inflight_requests[req_id] = (method, params, target_procs)
            ag = open_request(req_id, method, target_procs)
            ag.params = params
            ag.dispatching = True
            response_aggregations[req_id] = ag
            # Send to selected servers; process_request may return
            # per-server params
            logic.targets = target_servers
            for t in target_servers:
                server_params = await logic.process_request(method, params, t)
                msg = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "method": method,
                }
                if server_params:
                    msg['params'] = server_params
                if enqueue(cast(InferiorProcess, t.cookie), msg):
                    log_message(f"[{t.name}] -->", msg, method)
            ag.dispatching = False
            ag.deadline = asyncio.get_running_loop().call_later(
                request_timeout_s, request_deadline, ag
            )
            debug(outstanding_text(ag))
            # A target that died meanwhile (refused, or dead before it
            # answered) is handled as a death now (SPEC-CI §2 #3)
            for p in [p for p in procs if p in ag.outstanding]:
                if p.server.dead:
                    await drop_dead_target(ag, p)
            # Replies that came in meanwhile are settled now
            if ag.aggregate and not ag.dispatched:
                await _settle(ag)
        else:
            # Nobody to ask: the method's EMPTY reply (SPEC-RA §4)
            await _respond_to_client(
                req_id, {"result": empty_for(method)}, method
            )

    def send_shutdown(proc: InferiorProcess) -> asyncio.Future:
        """Write a rass-originated 'shutdown' request to PROC without
        awaiting drain().  Returns the future of its reply."""
        nonlocal next_rass_request_id
        rass_req_id = f"rass-{RASS_ID_NONCE}-{next_rass_request_id}"
        next_rass_request_id += 1
        future: asyncio.Future[tuple[bool, JSON]] = asyncio.Future()
        message = {"jsonrpc": "2.0", "id": rass_req_id, "method": "shutdown"}
        if proc in stdout_closed:
            future.set_result((True, _SERVER_EXITED))
            return future
        if not enqueue(proc, message):
            future.set_result((True, {"message": "stdin is closed"}))
            return future
        rass_request_mapping[rass_req_id] = (proc, "shutdown", {}, future)
        log_message(f"[{proc.name}] r->", message, "shutdown")
        t0 = time.monotonic()
        shutdown_sent[proc] = (future, t0)

        def note_reply(f: asyncio.Future) -> None:
            if not f.cancelled() and f.result()[1] is not _SERVER_EXITED:
                proc.server.shutdown_ms = (time.monotonic() - t0) * 1000

        future.add_done_callback(note_reply)
        return future

    async def send_exit(proc: InferiorProcess) -> None:
        """Enqueue 'exit' to PROC once it has answered its 'shutdown',
        or SHUTDOWN_REPLY_TIMEOUT_S after that was enqueued.  Without
        a 'shutdown', at once."""
        if entry := shutdown_sent.get(proc):
            future, t0 = entry
            left = SHUTDOWN_REPLY_TIMEOUT_S - (time.monotonic() - t0)
            if left > 0 and not future.done():
                await asyncio.wait([future], timeout=left)
        enqueue_exit(proc)

    def enqueue_exit(proc: InferiorProcess) -> None:
        if proc in exit_enqueued:
            return
        exit_enqueued.add(proc)
        msg = {"jsonrpc": "2.0", "method": "exit"}
        if enqueue(proc, msg):
            log_message(f"[{proc.name}] -->", msg, "exit")

    async def signal_schedule() -> None:
        """The collapsed schedule (§2.5): 'exit' to every server (held
        ones included), then SIGTERM and SIGKILL to the groups, each
        after SIGNAL_GRACE_S."""
        nonlocal shutting_down
        shutting_down = True
        for p in procs:
            enqueue_exit(p)
            close_stdin(p)
        for sig in (signal.SIGTERM, getattr(signal, 'SIGKILL', None)):
            await asyncio.sleep(SIGNAL_GRACE_S)
            for p in procs:
                if sig is not None and _group_alive(p):
                    _signal(p, sig)

    async def finish_shutdown(req_id: ReqId | None, futures: list) -> None:
        """Wait for the servers' 'shutdown' replies, then answer the
        client's 'shutdown' if it had an id.  Server errors and
        timeouts are only logged."""
        # asyncio.wait, not wait_for: the futures must survive the
        # timeout, for send_exit and for a late reply
        _, pending = await asyncio.wait(
            futures, timeout=SHUTDOWN_REPLY_TIMEOUT_S
        )
        for proc, future in zip(procs, futures):
            if proc.server.dead:
                continue  # no 'shutdown' for the dead (SPEC-CI §3)
            if future in pending:
                warn(f"Server {proc.name} did not answer 'shutdown' in time")
                continue
            is_error, payload = future.result()
            if is_error:
                warn(f"Server {proc.name} failed 'shutdown': {payload}")
        if req_id is not None:
            await _respond_to_client(
                req_id, {"result": None}, "shutdown", forwarded=False
            )

    async def reap_servers() -> None:
        """The reap clock (SPEC-core-protocol §2.4): wait EXIT_GRACE_S
        for every server to exit, then kill the groups still populated.
        Then end the leftover readers, so the session's gather returns
        even if a pipe is held open by a process outside the group."""
        nonlocal reaped
        if stop is not None and stop.is_set():
            return  # the signal schedule reaps
        await _wait_exits(procs, EXIT_GRACE_S)
        await kill_groups(procs)
        reaped = True
        me = asyncio.current_task()
        others = [t for t in running if t is not me and not t.done()]
        if others:
            # Normally EOF has arrived; let them log the last lines
            _, pending = await asyncio.wait(others, timeout=TERM_GRACE_S)
            for t in pending:
                t.cancel()

    def reply_cancelled(req_id: ReqId, method: str) -> bool:
        """Reply -32800 to REQ_ID, instead of its aggregation timer."""
        if ag := response_aggregations.get(req_id):
            ag.dispatched = "cancelled"
            _forget_aggregation(ag)
        return _answer(req_id, {"error": REQUEST_CANCELLED_ERROR}, method)

    def cancel_fallback(req_id: ReqId, method: str) -> None:
        """Reply -32800 to the cancelled REQ_ID if no server has
        answered it in time."""
        if req_id in inflight_requests:
            warn(f"No reply to cancelled {method} {req_id}; replying -32800")
            reply_cancelled(req_id, method)

    def _on_hung(proc: InferiorProcess) -> None:
        """PROC stopped reading its input.  A secondary's death
        (SPEC-crash-isolation §1, hung row); a hung primary ends the
        session, rc 1."""
        nonlocal shutting_down, exit_rc, quitting
        if proc is not procs[0]:
            on_server_death(proc, "hung: not reading its input")
            return
        fatal(
            f"server {proc.name} stopped reading its input "
            f"({proc.queued_bytes} bytes queued)"
        )
        exit_rc = 1
        shutting_down = True
        if not quitting and client_task is not None:
            quitting = True
            client_task.cancel()

    def _on_write_error(proc: InferiorProcess, e: OSError) -> None:
        """Writing to PROC failed: a secondary's death (SPEC-CI §1).  A
        primary's death is still seen by its reader or exit watcher."""
        if proc is not procs[0]:
            on_server_death(proc, f"write failed: {e.strerror or e}")

    for p in procs:
        p.on_hung = _on_hung
        p.on_write_error = _on_write_error

    # Cleanup tasks of dead secondaries (SPEC-crash-isolation §2)
    cleanups: set[asyncio.Task] = set()

    def exited_error(proc: InferiorProcess) -> JSON:
        return {
            "code": -32803,
            "message": f"[rass] {proc.server.label} exited",
        }

    def on_server_death(proc: InferiorProcess, cause: str) -> None:
        """PROC, a secondary, died of CAUSE: mark it dead before any
        await, then clean up in a tracked task (SPEC-CI Code Style)."""
        server = proc.server
        if server.dead or shutting_down:
            return
        server.dead, server.death = True, cause
        # Row 1: nothing more is queued; what is queued is dropped
        while not proc.outq.empty():
            if (data := proc.outq.get_nowait()) is not None:
                proc.queued_bytes -= len(data)
        proc.outq.put_nowait(None)
        # Row 6: its resolve tokens become misses (SPEC-RA §7)
        logic.resolve_stash.drop_server(server)
        # Row 7: its commands fail, reaching nobody
        logic.bury_commands(server)
        # Row 4: rass's own requests to it fail now, not at the timeout
        for rid, info in list(rass_request_mapping.items()):
            if info[0] is proc:
                del rass_request_mapping[rid]
                if not info[3].done():
                    info[3].set_result((True, exited_error(proc)))
        task = asyncio.ensure_future(cleanup_dead_server(proc))
        cleanups.add(task)
        task.add_done_callback(cleanups.discard)

    async def drop_dead_target(ag: AggregationState, proc: InferiorProcess):
        """PROC died before answering AG (SPEC-crash-isolation §2 #3):
        wait for the others; else answer with what arrived; else
        -32803."""
        if proc not in ag.outstanding or ag.dispatched or ag.dispatching:
            return  # while dispatching: handled once every target is written
        ag.outstanding.discard(proc)
        if (info := inflight_requests.get(ag.id)) is not None:
            info[2].discard(proc)
        debug(outstanding_text(ag))
        if ag.outstanding:
            return
        _forget_aggregation(ag)
        if ag.aggregate:
            ag.dispatched = True
            await _respond_to_client(ag.id, _reconstruct(ag), ag.method)
            return
        ag.dispatched = "dead"
        label = proc.server.label
        what = f"[rass] {label} exited before answering '{ag.method}'"
        await _respond_to_client(
            ag.id,
            {"error": {"code": REQUEST_FAILED, "message": what}},
            ag.method,
        )

    async def cleanup_dead_server(proc: InferiorProcess) -> None:
        """The cleanup checklist of SPEC-crash-isolation §2."""
        uptime = time.monotonic() - proc.started_at
        # Row 3: in-flight requests complete without it
        for ag in list(response_aggregations.values()):
            await drop_dead_target(ag, proc)
        # Row 2: the reaper; its stderr drain ends at EOF
        await _wait_exits([proc], EXIT_GRACE_S)
        await kill_groups([proc])
        report = await exit_report(proc)
        # Row 13: signal (§5), after the drain so the tail is complete
        await signal_death(proc, uptime)
        warn(report)
        # Row 9: no progress spins forever
        for token in logic.end_progress(proc.server):
            await notify_client(
                "$/progress",
                {
                    "token": token,
                    "value": {
                        "kind": "end",
                        "message": f"[rass] {proc.server.label} exited",
                    },
                },
            )
        # Row 10: its diagnostics leave the aggregated documents
        await logic.drop_server_diagnostics(proc.server)
        # Row 8: only where the client registers dynamically
        if unregs := logic.drop_registrations(proc.server):
            try:
                await request_client(
                    "client/unregisterCapability", {"unregisterations": unregs}
                )
            except asyncio.TimeoutError:
                pass  # request_client warned

    async def signal_death(proc: InferiorProcess, uptime: float) -> None:
        """Tell the user PROC, a secondary, died (SPEC-CI §5)."""
        what = f"[rass] {proc.server.label} stopped ({proc.server.death})"
        shown = (
            f"{what}; other servers are unaffected. "
            "Restart the language server to bring it back."
        )
        logged = (
            f"{what} after {uptime:.1f} s and stays stopped for this session."
        )
        lines = [ln for ln in proc.ring.tail() if ln.strip()]
        if lines and proc.stderr_mode != "inherit":
            logged += f" Last stderr: {lines[-1][:200]}"
        for method, text in (
            ("window/showMessage", shown),
            ("window/logMessage", logged),
        ):
            warn(text)
            await notify_client(method, {"type": 2, "message": text})

    async def fatal_death(proc: InferiorProcess, cause: str) -> None:
        """PROC, the primary, died of CAUSE: tell the user, then the
        session ends: the caller raises ServerCrashed, which stops the
        client reader (SPEC-crash-isolation §4, §5)."""
        text = (
            f"[rass] {proc.server.label} (primary) stopped ({cause}); "
            "rass is exiting so the editor can restart it."
        )
        try:
            await notify_client(
                "window/showMessage", {"type": 1, "message": text}
            )
        except OSError as e:  # the client is gone too
            debug(f"Can't show the primary's death: {e}")
        error(await exit_report(proc))

    async def handle_client_response(msg: JSON) -> None:
        """Route a client response to whoever asked: rass or a server."""
        id = cast(ReqId, msg.get("id"))
        if info := rass_client_request_mapping.get(id):
            # This is a response to a rass-originated request to client
            req_method, req_params, future = info
            del rass_client_request_mapping[id]

            # Extract the response
            is_error = "error" in msg
            response_payload = (
                msg.get("error") if is_error else msg.get("result")
            )
            log_message("r->", msg, req_method)

            # Resolve the future (unless its waiter gave up)
            if not future.done():
                future.set_result((is_error, cast(JSON, response_payload)))

        elif info := server_request_mapping.get(id):
            # This is a response to a server request - remap ID and route to correct server
            original_id, target_proc, req_method, req_params = info
            del server_request_mapping[id]
            server_request_remapped.pop((target_proc.server, original_id), None)
            if target_proc.server.dead:
                # Its asker is gone (SPEC-crash-isolation §2 #5)
                debug(
                    f"reply to {req_method} for dead "
                    f"{target_proc.server.label} dropped"
                )
                return

            # Inform LspLogic
            is_error = "error" in msg
            response_payload = (
                msg.get("error") if is_error else msg.get("result")
            )
            await logic.on_client_response(
                req_method,
                req_params,
                cast(JSON, response_payload),
                is_error,
                target_proc.server,
            )

            # Remap ID back to original
            msg["id"] = original_id
            if enqueue(target_proc, msg):
                log_message(f"[{target_proc.name}] s->", msg, req_method)
        else:
            # Unknown response, log error
            warn(f"Unknown request for response with id={id}!")

    async def handle_client_cancel(msg: JSON) -> None:
        """'$/cancelRequest' from the client; the logic never sees it."""
        method = "$/cancelRequest"
        cancelled_id = msg.get("params", {}).get("id")
        probe = inflight_requests.get(cancelled_id)
        if not probe:
            debug(f"{method} for {cancelled_id}, not inflight: ignored")
            return
        # Forward the cancel to the targets that have not answered
        if ag := response_aggregations.get(cancelled_id):
            send_cancels(ag)
        if probe[0] in _NON_IDEMPOTENT:
            # The server may have done the work anyway:
            # relay its reply, whatever it is (D6)
            fallback = asyncio.get_running_loop().call_later(
                logic.get_aggregation_timeout_ms(probe[0]) / 1000.0,
                cancel_fallback,
                cancelled_id,
                probe[0],
            )
            if ag is not None:
                ag.fallback = fallback
        else:
            # Late replies to it are dropped
            if reply_cancelled(cancelled_id, probe[0]):
                await client_writer.drain()

    async def read_client_messages(
        dispatch_q: 'asyncio.Queue[JSON | None]',
    ) -> None:
        """Read client frames.  Responses are routed here; everything
        else goes to the dispatcher, in order.  None marks the end."""
        try:
            while True:
                try:
                    msg = await read_lsp_message(client_reader)
                except ParseError as e:
                    await answer_error(PARSE_ERROR, str(e))
                    continue
                if msg is None:
                    break
                kind = client_message_kind(msg)
                if kind == "invalid":
                    await answer_invalid(msg)
                    continue
                if kind == "null-response":
                    warn(f"Dropping a client response with id null: {msg}")
                    continue
                if kind == "response":
                    await handle_client_response(msg)
                    continue
                if pre_initialize is not None and msg["method"] == "initialize":
                    await flush_pre_initialize()
                dispatch_q.put_nowait(msg)
        except FramingError as e:
            # Can't resynchronize: end as on EOF (§8.3)
            error(f"Client framing error, ending the session: {e}")
        except Exception as e:  # noqa: BLE001 (log it, then clean up)
            error(f"Error reading client messages: {e}")
        finally:
            dispatch_q.put_nowait(None)

    async def flush_pre_initialize() -> None:
        """The client's 'initialize' was just read: send what waited."""
        nonlocal pre_initialize
        held, pre_initialize = pre_initialize or [], None
        for method, payload in held:
            await notify_client(method, payload)

    async def answer_invalid(msg: object) -> None:
        """Answer an invalid client message -32600 (§8.2)."""
        await answer_error(
            INVALID_REQUEST, f"invalid message: {str(msg)[:200]}"
        )

    async def answer_error(code: int, what: str) -> None:
        """Answer a client message that has no usable id (§8.1, §8.2)."""
        warn(f"Client sent a bad message: {what}")
        await _send_to_client(
            {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": code, "message": f"[rass] {what}"},
            },
            "invalid",
        )

    async def until_eof(q: asyncio.Queue[JSON | None]) -> None:
        """Drop client messages (after 'exit') until EOF."""
        while (await q.get()) is not None:
            pass

    async def dispatch_client_message(
        msg: JSON, method: str, id: object
    ) -> None:
        """Hand a client notification or request to the logic."""
        if id is None:
            # Notification.  A cancel follows its request here.
            log_message("-->", msg, method)
            if method == "$/cancelRequest":
                await handle_client_cancel(msg)
            else:
                await logic.on_client_notification(
                    method, msg.get("params", {})
                )
            return
        # Client request
        id = cast(ReqId, id)
        log_message("-->", msg, method)
        params = msg.get("params")

        # Track ALL requests immediately (even DirectResponse ones)
        # This allows $/cancelRequest to work uniformly
        inflight_requests[id] = (
            method,
            cast(JSON, params),
            set(),  # Will be updated by handler if forwarded to servers
        )

        # Inline, so later messages reach every server after it
        await handle_client_request(id, method, params)

    async def handle_client_messages():
        """Dispatch client messages in order, then close and reap."""
        nonlocal shutting_down, exit_rc
        dispatch_q: asyncio.Queue[JSON | None] = asyncio.Queue()
        reader = asyncio.ensure_future(read_client_messages(dispatch_q))
        try:
            while (msg := await dispatch_q.get()) is not None:
                # The reader queues only valid requests and notifications
                method: str = msg["method"]
                id = msg.get("id")

                # 'shutdown' (with an id or, as Kate sends it, without)
                # and 'exit' are handled here, not by the logic.  Both
                # write inline, so every server gets 'exit' after
                # 'shutdown'.
                if method == "shutdown":
                    log_message("-->", msg, method)
                    shutting_down = True
                    futures = [send_shutdown(p) for p in procs]
                    asyncio.create_task(finish_shutdown(id, futures))
                    continue
                if method == "exit":
                    log_message("-->", msg, method)
                    exit_rc = 0 if shutdown_sent else 1
                    shutting_down = True
                    # Each server's 'exit' waits for its own 'shutdown'
                    # reply; then stop reading the client.  Client EOF
                    # meanwhile ends the hold: every 'exit' goes now,
                    # and the reap clock starts (§2.3)
                    held = asyncio.gather(*(send_exit(p) for p in procs))
                    eof = asyncio.ensure_future(until_eof(dispatch_q))
                    await asyncio.wait(
                        [held, eof], return_when=asyncio.FIRST_COMPLETED
                    )
                    eof.cancel()
                    if not held.done():
                        log("Client EOF while 'exit' is held")
                        held.cancel()
                    await asyncio.gather(held, eof, return_exceptions=True)
                    for p in procs:
                        enqueue_exit(p)
                    break

                if shutting_down:
                    # After 'shutdown' (§2.2): requests are refused;
                    # notifications are dropped, except a cancel for a
                    # request still inflight
                    log_message("-->", msg, method)
                    if id is not None:
                        await _respond_to_client(
                            cast(ReqId, id),
                            {
                                "error": {
                                    "code": INVALID_REQUEST,
                                    "message": "[rass] request after shutdown",
                                }
                            },
                            method,
                            forwarded=False,
                        )
                    elif method == "$/cancelRequest":
                        await handle_client_cancel(msg)
                    else:
                        debug(f"Dropping {method}: after shutdown")
                    continue

                try:
                    await dispatch_client_message(msg, method, id)
                except Exception as e:  # noqa: BLE001 (a hook bug, §8.4)
                    error(
                        f"Error handling client {method}: {e}\n"
                        + traceback.format_exc().rstrip()
                    )
                    if id is not None:
                        # Unless something already answered it
                        await _respond_to_client(
                            cast(ReqId, id),
                            {
                                "error": {
                                    "code": INTERNAL_ERROR,
                                    "message": f"[rass] {e}",
                                }
                            },
                            method,
                        )

        except asyncio.CancelledError:
            if not quitting:
                raise
        except Exception as e:  # noqa: BLE001 (log it, then clean up)
            error(f"Error handling client messages: {e}")
        finally:
            # The client is gone (exit, EOF or error): the servers'
            # exits from here on are expected, not crashes
            shutting_down = True
            # No more client messages after 'exit'
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
            # Close every server's stdin after what is queued for it
            # ('exit' last).  Never wait for that: a server that
            # stopped reading would block us forever.
            for p in procs:
                close_stdin(p)
            await reap_servers()

    async def handle_server_message(proc: InferiorProcess, msg: JSON):
        """Route one message from PROC to the client or the logic."""
        nonlocal next_remapped_id
        # Distinguish message types.  Notifications won't have
        # id's, responses won't have method, requests will have both.
        req_id = msg.get("id")
        method = msg.get("method")

        # Server request: has both method and id
        if method and req_id is not None:
            log_message(f"[{proc.name}] <-s", msg, method)
            # Handle server request
            params = msg.get("params", {})
            direct_response = await logic.on_server_request(
                method, cast(JSON, params), proc.server
            )

            # Check if we should respond immediately without forwarding
            if direct_response:
                response_msg = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error"
                    if direct_response.is_error
                    else "result": direct_response.payload,
                }
                if enqueue(proc, response_msg):
                    log_message(f"[{proc.name}] s->", response_msg, method)
                return

            # This is a request from server to client - remap ID
            remapped_id = next_remapped_id
            next_remapped_id += 1
            server_request_mapping[remapped_id] = (
                req_id,
                proc,
                method,
                cast(JSON, params),
            )
            server_request_remapped[(proc.server, req_id)] = remapped_id

            # Forward to client with remapped ID
            remapped_msg = msg.copy()
            remapped_msg["id"] = remapped_id
            await _send_to_client(remapped_msg, method, "<-s")
            return

        if method == "$/cancelRequest" and req_id is None:
            # The server cancels its own request: use the client's id
            params = msg.get("params")
            params = params if isinstance(params, dict) else {}
            orig = params.get("id")
            key = (proc.server, cast(ReqId, orig))
            if (
                isinstance(orig, (int, str))
                and (remapped := server_request_remapped.get(key)) is not None
            ):
                log_message(f"[{proc.name}] <--", msg, method)
                await _send_to_client(
                    {
                        "jsonrpc": "2.0",
                        "method": method,
                        "params": {**params, "id": remapped},
                    },
                    method,
                )
            else:
                debug(f"[{proc.name}] dropping $/cancelRequest for {orig!r}")
            return

        if method is None:
            req_id = cast(ReqId, req_id)
            # Check if this is a response to a rass-originated request
            if rass_info := rass_request_mapping.get(req_id):
                _, rass_method, _, future = rass_info
                del rass_request_mapping[req_id]

                is_error = "error" in msg
                payload = (
                    msg.get("error", {}) if is_error else msg.get("result", {})
                )
                log_message(f"[{proc.name}] <-r", msg, rass_method)

                # Resolve the future (unless its waiter gave up)
                if not future.done():
                    future.set_result((is_error, cast(JSON, payload)))
                return

            # Client-originated-request, do forwarding/aggregation
            request_info = inflight_requests.get(req_id)
            if not request_info:
                log(f"Dropping response to unknown/cancelled {req_id}")
                return
            method, req_params, responders = request_info
            is_error = "error" in msg
            payload = (
                msg.get("error", {}) if is_error else msg.get("result", {})
            )
            log_message(f"[{proc.name}] <--", msg, method)
            await logic.on_server_response(
                method,
                req_params,
                cast(JSON, payload),
                is_error,
                proc.server,
            )
            item = PayloadItem(payload, proc.server, is_error)

            ag = response_aggregations.get(req_id)
            if ag is None:
                # No state (not expected): relay it as is
                await _respond_to_client(req_id, msg, method)
                return
            # A single target's reply goes through process_responses
            # too (SPEC-RA §6); an error stays byte-identical
            if len(responders) == 1:
                record_reply(ag, proc, item)
                debug(outstanding_text(ag))
                await _respond_to_client(req_id, _reconstruct(ag), method)
                return
            await _continue_aggregation(item, ag)
        else:
            # Server notification - let logic layer handle it
            log_message(f"[{proc.name}] <--", msg, method)
            payload = msg.get("params", {})
            await logic.on_server_notification(
                method, cast(JSON, payload), proc.server
            )

    async def handler_failed(proc: InferiorProcess, msg: JSON, e: Exception):
        """A hook raised while handling MSG from PROC: log it, drop MSG,
        and answer the client request MSG replies to (SPEC-core-protocol
        §1.6).  Never a server death."""
        method = msg.get("method")
        req_id = msg.get("id")
        what = method if method else f"response {req_id}"
        error(f"[{proc.name}] error handling {what}: {e}")
        debug(traceback.format_exc())
        if method is not None or req_id is None:
            return
        if (info := inflight_requests.get(cast(ReqId, req_id))) is None:
            return
        await _respond_to_client(
            cast(ReqId, req_id),
            {
                "error": {
                    "code": -32603,
                    "message": f"rass: error handling {proc.name}'s reply: {e}",
                }
            },
            info[0],
        )

    async def handle_server_messages(proc: InferiorProcess):
        """Read from a server and route back to client."""
        framing: str | None = None
        try:
            while True:
                try:
                    msg = await read_lsp_message(proc.stdout)
                except FramingError as e:
                    # Can't resynchronize: handle it as the server's death
                    error(f"[{proc.name}] framing error: {e}")
                    framing = f"framing error: {e}"
                    msg = None
                except ParseError as e:
                    # The frame was whole: drop it and read on
                    warn(f"[{proc.name}] dropping a message: {e}")
                    continue
                if msg is None:
                    eof_seen[proc].set()
                    # No reply will come: don't wait out the timeout
                    stdout_closed.add(proc)
                    for rid, info in list(rass_request_mapping.items()):
                        if info[0] is proc and info[1] == "shutdown":
                            del rass_request_mapping[rid]
                            if not info[3].done():
                                info[3].set_result((True, _SERVER_EXITED))
                    # Server died - check if this was expected
                    if not shutting_down:
                        crashed = await death_of(proc.name, proc.process)
                        if proc is procs[0]:
                            await fatal_death(
                                proc, framing or death_cause(crashed.returncode)
                            )
                            raise crashed
                        # A secondary: the session goes on (SPEC-CI §1)
                        on_server_death(
                            proc, framing or death_cause(crashed.returncode)
                        )
                    break
                if not isinstance(msg, dict):
                    warn(
                        f"[{proc.name}] dropping a non-object message: {msg!r:.200}"
                    )
                    continue

                try:
                    await handle_server_message(proc, msg)
                except Exception as e:  # noqa: BLE001 (a hook bug)
                    await handler_failed(proc, msg, e)

        except ServerCrashed:
            # Propagate to run_multiplexer's caller
            raise
        except Exception as e:  # noqa: BLE001 (log it with a traceback)
            error(f"Error handling messages from {proc.name}: {e}")
            print(traceback.format_exc(), file=sys.stderr)

    async def watch_exit(proc: InferiorProcess) -> None:
        """The process-exit watcher (SPEC-crash-isolation §1, C-9).  The
        reader gets EOF_GRACE_S to reach EOF, so replies written before
        the exit are delivered; then the exit is the death."""
        rc = await proc.process.wait()
        try:
            await asyncio.wait_for(eof_seen[proc].wait(), EOF_GRACE_S)
            return  # the reader saw EOF and handles it
        except asyncio.TimeoutError:
            pass
        if shutting_down or proc.server.dead:
            return
        debug(f"[{proc.name}] exited, but its stdout is still open")
        if proc is procs[0]:
            await fatal_death(proc, death_cause(rc))
            raise ServerCrashed(proc.name, rc)
        on_server_death(proc, death_cause(rc))

    # Create all tasks
    tasks = [handle_client_messages()]

    async def until_reaped(coro) -> None:
        """Run CORO; a cancel from reap_servers ends it quietly."""
        try:
            await coro
        except asyncio.CancelledError:
            if not reaped:
                raise

    for p in procs:
        tasks.append(until_reaped(handle_server_messages(p)))
        tasks.append(until_reaped(watch_exit(p)))

    running = [asyncio.ensure_future(t) for t in tasks]
    client_task = running[0]
    writers = []
    for p in procs:
        p.writer_task = asyncio.ensure_future(server_writer(p))
        writers.append(p.writer_task)
    for p in procs:
        if p.stderr_mode == 'inherit':
            continue  # the editor drains it
        # Forward stderr, or just drain it; the ring is kept either way
        p.stderr_task = asyncio.ensure_future(
            until_reaped(drain_stderr(p.stderr, p.name, p.stderr_mode, p.ring))
        )
        running.append(p.stderr_task)
    session = asyncio.gather(*running)
    stopped = asyncio.ensure_future(stop.wait()) if stop else None
    try:
        if stopped is not None:
            await asyncio.wait(
                [session, stopped], return_when=asyncio.FIRST_COMPLETED
            )
        if stopped is not None and stopped.done() and not session.done():
            # A signal, even mid-reap: the collapsed schedule wins
            log("Signal received, stopping the servers")
            await signal_schedule()
            reaped = True
            for t in running:
                t.cancel()
            await asyncio.gather(session, return_exceptions=True)
        else:
            await session
    except ServerCrashed:
        # Stop the rest; the client handler's cleanup closes every
        # server's stdin and reaps them.
        for t in running:
            t.cancel()
        await asyncio.gather(*running, return_exceptions=True)
        raise
    finally:
        if stopped is not None:
            stopped.cancel()
        # Dead servers' cleanups end with the session
        await asyncio.gather(*cleanups, return_exceptions=True)
        # A writer stuck on a server that never read is done with too
        for t in writers:
            t.cancel()
        await asyncio.gather(*writers, return_exceptions=True)

    # Servers are reaped by now; collect their statuses.  Bounded:
    # wait() also waits for the pipes, which a process that left the
    # group may hold
    await _wait_exits(procs, TERM_GRACE_S)
    flush_logs()

    return exit_rc
