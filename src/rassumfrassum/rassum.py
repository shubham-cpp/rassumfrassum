"""
rassumfrassum - A simple LSP multiplexer that forwards JSONRPC messages.
"""

import argparse
import asyncio
import itertools
import json
import os
import secrets
import shlex
import signal
import sys
import time
import traceback
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any, Literal, cast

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
from .logsetup import flush_logs
from .protocol import (
    INTERNAL_ERROR,
    INVALID_REQUEST,
    PARSE_ERROR,
    REQUEST_CANCELLED,
    REQUEST_FAILED,
    cancel_stragglers,
    client_message_kind,
    notification,
    outcome,
    request,
)
from .protocol import error as error_reply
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
from .util import LOG_EVENT, debug, enabled, error, event, fatal, log, warn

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
    except TimeoutError:
        pass
    return ServerCrashed(label, process.returncode)


@dataclass(eq=False, repr=False)
class InferiorProcess:
    """A server subprocess, its logical server, and what the session
    keeps per server."""

    process: asyncio.subprocess.Process
    server: Server
    stderr_mode: StderrMode = 'log'
    ring: StderrRing = field(default_factory=StderrRing)
    started_at: float = field(default_factory=time.monotonic)
    # The server's own process group (see _own_group), or None
    pgid: int | None = None
    stderr_task: asyncio.Task | None = None
    # Outbound messages, written by writer_task (SPEC-core-protocol
    # §1.1): None asks the writer to close stdin after the rest
    outq: 'asyncio.Queue[bytes | None]' = field(default_factory=asyncio.Queue)
    queued_bytes: int = 0
    writer_task: asyncio.Task | None = None
    writer_done: bool = False
    # Set past HUNG_QUEUE_BYTES; nothing more is queued then
    hung: bool = False
    # Told when the server stops reading or its stdin breaks
    session: 'Session | None' = None
    # Its 'shutdown' reply future and when that was enqueued; its
    # 'exit' is held until then (§2.3)
    shutdown: 'tuple[asyncio.Future, float] | None' = None
    exit_enqueued: bool = False
    # Its stdout hit EOF: no reply will ever come from it
    stdout_closed: bool = False
    # Set when its reader reaches EOF (SPEC-crash-isolation §1)
    eof_seen: asyncio.Event = field(default_factory=asyncio.Event)

    def __repr__(self):
        return f"InferiorProcess({self.name})"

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


def enqueue(
    proc: InferiorProcess, message: JSON, data: bytes | None = None
) -> 'bytes | Literal[False]':
    """Queue MESSAGE for PROC's writer, serialized now (or as DATA, its
    encoding already), and return the bytes (for log_message).  Never
    blocks: a server that stopped reading only grows its own queue.
    False if the writer has stopped (PROC's stdin is closed or broken)."""
    if proc.writer_done or proc.hung or proc.server.dead:
        return False
    if data is None:
        data = encode_message(message)
    proc.queued_bytes += len(data)
    proc.outq.put_nowait(data)
    if proc.queued_bytes > HUNG_QUEUE_BYTES:
        proc.hung = True
        if proc.session:
            proc.session.on_hung(proc)
    return data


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
        if proc.session:
            proc.session.on_write_error(proc, e)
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


@dataclass(eq=False)
class Req:
    """A request awaiting its reply.  Three kinds, one table each, keyed
    by id namespace (Session): the client's, rass's own (FUTURE is set;
    PROC is the server asked, None for the client), and a server's to
    the client (PROC asked it as ORIG_ID)."""

    id: ReqId
    method: str
    params: Any = None
    # A forwarded client request (SPEC-core-protocol §1.1, §3.2): the
    # TARGETS still able to answer, the OUTSTANDING ones that have not,
    # and the replies so far by id(proc)
    targets: set = field(default_factory=set)
    outstanding: set = field(default_factory=set)
    aggregate: dict[int, PayloadItem] = field(default_factory=dict)
    # From dispatch until it is answered (or about to be)
    aggregating: bool = False
    # True while the request is still being written to its targets:
    # replies are recorded, completion waits (SPEC-core-protocol §1.1)
    dispatching: bool = False
    dispatched: bool | str = False
    timer: asyncio.TimerHandle | None = None  # the aggregation timer
    deadline: asyncio.TimerHandle | None = None  # §1.7
    fallback: asyncio.TimerHandle | None = None  # cancelled, D6
    future: asyncio.Future | None = None
    proc: 'InferiorProcess | None' = None
    orig_id: ReqId | None = None

    def stop_timers(self) -> None:
        for t in (self.timer, self.deadline, self.fallback):
            if t is not None:
                t.cancel()


def open_request(req_id: ReqId, method: str, targets: Iterable[Any]) -> Req:
    """The state of REQ_ID, just forwarded to TARGETS."""
    targets = set(targets)
    return Req(req_id, method, targets=targets, outstanding=set(targets))


def record_reply(ag: Req, proc: Any, item: PayloadItem) -> None:
    """PROC answered AG's request with ITEM."""
    ag.aggregate[id(proc)] = item
    ag.outstanding.discard(proc)


def outstanding_text(ag: Req) -> str:
    labels = sorted(getattr(p, 'name', str(p)) for p in ag.outstanding)
    return f"inflight id={ag.id} outstanding=[{', '.join(labels)}]"


def exited_error(proc: InferiorProcess) -> JSON:
    return {
        "code": REQUEST_FAILED,
        "message": f"[rass] {proc.server.label} exited",
    }


def log_message(
    direction: str, message: JSON, method: str, data: bytes | None = None
) -> None:
    """Log MESSAGE at event level: 'DIRECTION METHOD[ID] JSON'.  DATA,
    MESSAGE as encode_message framed it, spares encoding it again."""
    if not enabled(LOG_EVENT):
        return
    id = message.get("id")
    prefix = method if id is None else f"{method}[{id}]"
    if data:
        body = data[data.index(b"\r\n\r\n") + 4 :].decode()
    else:
        body = json.dumps(message, ensure_ascii=False)
    event(f"{direction} {prefix} {body}")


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
    server.cookie = proc = InferiorProcess(
        process, server, stderr_mode, pgid=_own_group(process.pid)
    )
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
            await kill_groups(procs)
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
    skipped: list[ServerLaunchError] = []
    procs = await launch_servers(
        specs, on_launch, stderr_mode_of(opts), skipped
    )
    log(f"Logic class: {logic_class}")
    log(f"Primary server: {procs[0].name}")
    if len(procs) > 1:
        log(f"Secondary servers: {', '.join(p.name for p in procs[1:])}")
    if opts.delay_ms > 0:
        log(f"Delaying server responses by {opts.delay_ms}ms")
    session = Session(
        procs, logic_class, opts, client_reader, client_writer, skipped
    )
    return await session.run(stop)


class Session:
    """One client session over PROCS: the client dispatcher, a reader
    per server, and every request awaiting a reply."""

    def __init__(
        self,
        procs: list[InferiorProcess],
        logic_class: type[LspLogic],
        opts: argparse.Namespace,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        skipped: list[ServerLaunchError],
    ):
        self.procs = procs
        self.opts = opts
        self.reader = reader
        self.writer = writer
        self.request_timeout_s = (
            getattr(opts, "request_timeout_ms", None)
            or REQUEST_TIMEOUT_S * 1000
        ) / 1000.0
        # Requests awaiting a reply, one table per id namespace: the
        # client's (by its ids), rass's own ("rass-NONCE-N", to a
        # server or to the client) and the servers' to the client (by
        # the int id the client sees)
        self.inflight: dict[ReqId, Req] = {}
        self.rass_reqs: dict[ReqId, Req] = {}
        self.server_reqs: dict[ReqId, Req] = {}
        self.rass_ids = itertools.count()
        self.remapped_ids = itertools.count()
        # After the client's 'shutdown' or 'exit', or once it is gone
        self.shutting_down = False
        # Set when rass ends the session itself (a hung server): the
        # client reader is cancelled and leaves through its normal cleanup
        self.quitting = False
        # Set by reap_servers before it cancels the leftover readers
        self.reaped = False
        # Exit status: 1 if the client sends 'exit' without 'shutdown'
        self.exit_rc = 0
        self.client_task: asyncio.Future | None = None
        self.running: list[asyncio.Future] = []
        # Cleanup tasks of dead secondaries (SPEC-crash-isolation §2)
        self.cleanups: set[asyncio.Task] = set()
        # Messages produced before the client's 'initialize' is read
        # wait here; flushed right after reading it (SPEC-CI §5)
        self.pre_initialize: list[tuple[str, JSON]] | None = [
            (
                "window/showMessage",
                {
                    "type": 2,
                    "message": f"[rass] {e.label} (optional) was not started: {e.brief}",
                },
            )
            for e in skipped
        ]
        for p in procs:
            p.session = self
        self.logic = logic_class(
            [p.server for p in procs],
            self.notify_client,
            self.request_client,
            self.request_server,
            self.notify_server,
            opts,
        )
        self.logic.notify_servers = self.notify_servers
        self.logic.aggregation_count = lambda: sum(
            r.aggregating for r in self.inflight.values()
        )
        # The validated route table (SPEC-preset-routing; main builds it)
        self.logic.routes = getattr(opts, 'routes', NO_ROUTES)

    def rass_id(self) -> str:
        return f"rass-{RASS_ID_NONCE}-{next(self.rass_ids)}"

    # --- Writing to the client -------------------------------------

    def write_client(self, message: JSON, method: str, direction="<--") -> bool:
        """Write MESSAGE to the client now, or after --delay-ms in a
        task.  True if the caller should drain."""
        if self.opts.delay_ms > 0:
            asyncio.create_task(self._delayed_send(message, method, direction))
            return False
        data = encode_message(message)
        log_message(direction, message, method, data)
        self.writer.write(data)
        return True

    async def _delayed_send(self, message: JSON, method: str, direction: str):
        await asyncio.sleep(self.opts.delay_ms / 1000.0)
        data = encode_message(message)
        log_message(direction, message, method, data)
        self.writer.write(data)
        await self.writer.drain()

    async def send_client(self, message: JSON, method: str, direction="<--"):
        if self.write_client(message, method, direction):
            await self.writer.drain()

    def answer(
        self, id: ReqId, response: JSON, method: str, *, forwarded: bool = True
    ) -> bool:
        """The only writer of responses to the client.  A FORWARDED
        reply whose id is no longer inflight is dropped, so each
        request is answered once; rass-originated replies bypass the
        check (SPEC-core-protocol §3.4).  Synchronous, so a timer
        callback can answer; True if the caller should drain."""
        if forwarded and id not in self.inflight:
            debug(f"Not answering {method} {id} again")
            return False
        # The request is complete: drop its state and stop its timers
        if (req := self.inflight.pop(id, None)) and req.aggregating:
            req.dispatched = req.dispatched or True
            self.forget(req)
        response["id"] = id
        response["jsonrpc"] = "2.0"
        return self.write_client(response, method)

    async def respond(
        self, id: ReqId, response: JSON, method: str, *, forwarded: bool = True
    ):
        if self.answer(id, response, method, forwarded=forwarded):
            await self.writer.drain()

    # --- The logic's callbacks -------------------------------------

    async def notify_client(self, method: str, payload: JSON):
        """Send a notification to the client (for use by logic layer)."""
        if self.shutting_down:
            debug(f"Skipping notification to client (shutting down): {method}")
            return
        if self.pre_initialize is not None:
            debug(f"Holding {method} until the client's initialize")
            self.pre_initialize.append((method, payload))
            return
        await self.send_client(notification(method, payload), method)

    async def request_client(
        self, method: str, payload: JSON
    ) -> tuple[bool, JSON]:
        """Send a request to the client and wait for its reply, up to
        the request deadline: (is_error, payload)."""
        if self.shutting_down:
            debug(f"Skipping request to client (shutting down): {method}")
            return (True, {"message": "Shutting down"})
        rid = self.rass_id()
        future: asyncio.Future[tuple[bool, JSON]] = asyncio.Future()
        self.rass_reqs[rid] = Req(rid, method, payload, future=future)
        message = request(rid, method, payload)
        await self.send_client(message, method)
        log_message("<-r", message, method)
        try:
            return await asyncio.wait_for(future, self.request_timeout_s)
        except TimeoutError:
            self.rass_reqs.pop(rid, None)
            warn(f"No reply from the client to {method} {rid}")
            await self.notify_client("$/cancelRequest", {"id": rid})
            raise

    async def request_server(
        self, server: Server, method: str, payload: JSON
    ) -> tuple[bool, JSON]:
        """Send a request to SERVER and wait for its reply, up to the
        request deadline: (is_error, payload)."""
        if self.shutting_down:
            debug(f"Skipping request to server (shutting down): {method}")
            return (True, {"message": "Shutting down"})
        proc = cast(InferiorProcess, server.cookie)
        if server.dead:
            # No reply would come (SPEC-crash-isolation §2 #4)
            return (True, exited_error(proc))
        rid = self.rass_id()
        future: asyncio.Future[tuple[bool, JSON]] = asyncio.Future()
        self.rass_reqs[rid] = Req(
            rid, method, payload, future=future, proc=proc
        )
        message = request(rid, method, payload)
        if data := enqueue(proc, message):
            log_message(f"[{proc.name}] r->", message, method, data)
        try:
            return await asyncio.wait_for(future, self.request_timeout_s)
        except TimeoutError:
            self.rass_reqs.pop(rid, None)
            warn(f"No reply from {proc.name} to {method} {rid}")
            enqueue(proc, notification("$/cancelRequest", {"id": rid}))
            raise

    async def notify_server(self, server: Server, method: str, payload: JSON):
        """Send a notification to SERVER (for use by logic layer)."""
        await self.notify_servers([server], method, payload)

    async def notify_servers(
        self, servers: list[Server], method: str, payload: JSON
    ):
        """Send one notification to each of SERVERS, encoded once: a
        didOpen of a large document is serialized once, not per server."""
        message = notification(method, payload)
        data: bytes | None = None
        for server in servers:
            if self.shutting_down:
                debug(
                    f"Skipping notification to server (shutting down): {method}"
                )
                continue
            proc = cast(InferiorProcess, server.cookie)
            if sent := enqueue(proc, message, data):
                data = sent
                log_message(f"[{proc.name}] -->", message, method, data)

    # --- Forwarded client requests ---------------------------------

    def reconstruct(self, ag: Req) -> JSON:
        """The reply to AG from what has arrived."""
        payload, is_error = self.logic.process_responses(
            ag.method, list(ag.aggregate.values()), ag.params
        )
        return outcome(payload, is_error)

    def forget(self, ag: Req) -> None:
        """AG is answered: stop its timers.  Later replies to it are
        dropped as unknown once its id leaves the inflight table."""
        ag.aggregating = False
        ag.stop_timers()

    def send_cancels(self, ag: Req) -> None:
        """Cancel AG's request on the targets that have not answered."""
        for p in cancel_stragglers(ag, enqueue):
            log_message(
                f"[{p.name}] -->",
                {"method": "$/cancelRequest", "params": {"id": ag.id}},
                "$/cancelRequest",
            )

    def request_deadline(self, ag: Req) -> None:
        """Answer AG's request if nothing has by the deadline (§1.7):
        what has arrived, or null; -32803 for non-idempotent methods
        and initialize.  Then cancel the targets that never answered.
        No server is declared dead."""
        if self.inflight.get(ag.id) is not ag or not ag.aggregating:
            return
        if ag.dispatched:
            return
        ag.dispatched = "deadline"
        silent = [p.name for p in self.procs if p in ag.outstanding]
        warn(
            f"No reply to {ag.method} {ag.id} after {self.request_timeout_s:g}s "
            f"from {', '.join(silent)}"
        )
        if ag.method in _NON_IDEMPOTENT or ag.method == "initialize":
            label = silent[0] if silent else "?"
            response = error_reply(
                REQUEST_FAILED, f"[rass] no reply from {label}"
            )
        elif ag.aggregate:
            response = self.reconstruct(ag)
        else:
            response = outcome(empty_for(ag.method, ag.params))
        self.answer(ag.id, response, ag.method)
        self.send_cancels(ag)

    def late_initialize(self, ag: Req) -> bool:
        """The initialize timer of AG expired (SPEC-CI §1, R12): every
        outstanding secondary is dead.  A late primary is waited for,
        under the request deadline; return True while it is."""
        # Their cleanup drops them from AG (row 3)
        for p in [p for p in self.procs[1:] if p in ag.outstanding]:
            self.on_server_death(p, "initialize timed out")
        primary = self.procs[0]
        if primary not in ag.outstanding:
            return False
        warn(
            f"{primary.server.label} (primary) has not answered initialize "
            f"in {self.logic.get_aggregation_timeout_ms('initialize')} ms; "
            "waiting for it"
        )
        return True

    def start_aggregation(self, ag: Req, wait_s: float) -> None:
        """(Re)arm AG's aggregation timer to fire in WAIT_S, unless it
        already fires sooner (or has fired)."""
        loop = asyncio.get_running_loop()
        if ag.timer is not None:
            if loop.time() + wait_s >= ag.timer.when():
                return
            ag.timer.cancel()
        debug(f"Aggregation for {ag.method} ({id(ag)}) ends in {wait_s:g}s")
        ag.timer = loop.call_later(wait_s, self.send_whatever_is_there, ag)

    def send_whatever_is_there(self, ag: Req) -> None:
        log(f"Timeout for aggregation for {ag.method} ({id(ag)})!")
        if ag.method == "initialize" and self.late_initialize(ag):
            return
        ag.dispatched = "timed-out"
        self.send_cancels(ag)
        self.forget(ag)
        self.answer(ag.id, self.reconstruct(ag), ag.method)

    async def continue_aggregation(self, item: PayloadItem, ag: Req):
        """Add a reply to AG; answer once every target has."""
        proc = cast(InferiorProcess, item.server.cookie)
        if ag.dispatched:
            debug(
                f"Tardy response from {item.server.name} for {ag.method} ({id(ag)})"
            )
            return
        record_reply(ag, proc, item)
        debug(outstanding_text(ag))
        if not ag.dispatching:
            await self.settle(ag)

    async def settle(self, ag: Req) -> None:
        """AG got a reply: answer it, or (re)arm its timer."""
        method = ag.method
        if ag.outstanding:
            # The first reply starts the aggregation timer (§10)
            if ag.timer is None:
                self.start_aggregation(
                    ag, self.logic.get_aggregation_timeout_ms(method) / 1000.0
                )
            verdict = self.logic.ready(
                method,
                list(ag.aggregate.values()),
                [p.server for p in ag.outstanding],
            )
            if verdict is True:
                debug(f"Early dispatch for {method} ({id(ag)})")
                ag.dispatched = "early"
                self.send_cancels(ag)
            elif verdict is not False and isinstance(verdict, (int, float)):
                self.start_aggregation(ag, max(0.0, float(verdict)))
                return
            else:
                return
        else:
            debug(f"Completing aggregation for {method} ({id(ag)})!")
            ag.dispatched = True
        self.forget(ag)
        await self.respond(ag.id, self.reconstruct(ag), method)

    async def handle_client_request(self, req: Req):
        """Handle a single client request, inline in the dispatcher: it
        only enqueues, so it never waits on a server."""
        req_id, method, logic = req.id, req.method, self.logic
        # The logic sees {} for absent params; {} is forwarded as no params
        params = req.params if req.params is not None else {}
        # Determine which servers to route to or get direct response
        result = await logic.on_client_request(
            method, params, [proc.server for proc in self.procs]
        )

        # Respond at once without forwarding?  A cancel for REQ_ID is
        # dispatched after this, so it cannot have been cancelled yet.
        if isinstance(result, DirectResponse):
            await self.respond(
                req_id, outcome(result.payload, result.is_error), method
            )
            return

        # Otherwise, forward to selected servers.  A logic class's own
        # list passes admits() too (SPEC-RA §1, F-14)
        target_servers = [t for t in result if logic.admits(t, method, params)]
        if not target_servers:
            # Nobody to ask: the method's EMPTY reply (SPEC-RA §4)
            response = outcome(empty_for(method, params))
            await self.respond(req_id, response, method)
            return
        # Record who must answer before the first write: a target may
        # reply while process_request awaits for the next one
        req.params = params
        req.targets = {cast(InferiorProcess, s.cookie) for s in target_servers}
        req.outstanding = set(req.targets)
        req.dispatching = req.aggregating = True
        self.inflight[req_id] = req
        # Send to selected servers; process_request may return
        # per-server params
        logic.targets = target_servers
        for t in target_servers:
            server_params = await logic.process_request(method, params, t)
            if server_params:
                msg = request(req_id, method, server_params)
            else:
                msg = request(req_id, method)
            if data := enqueue(cast(InferiorProcess, t.cookie), msg):
                log_message(f"[{t.name}] -->", msg, method, data)
        req.dispatching = False
        req.deadline = asyncio.get_running_loop().call_later(
            self.request_timeout_s, self.request_deadline, req
        )
        debug(outstanding_text(req))
        # A target that died meanwhile (refused, or dead before it
        # answered) is handled as a death now (SPEC-CI §2 #3)
        for p in [p for p in self.procs if p in req.outstanding]:
            if p.server.dead:
                await self.drop_dead_target(req, p)
        # Replies that came in meanwhile are settled now
        if req.aggregate and not req.dispatched:
            await self.settle(req)

    def reply_cancelled(self, req_id: ReqId, method: str) -> bool:
        """Reply -32800 to REQ_ID, instead of its aggregation timer."""
        if (ag := self.inflight.get(req_id)) and ag.aggregating:
            ag.dispatched = "cancelled"
            self.forget(ag)
        return self.answer(
            req_id, outcome(REQUEST_CANCELLED_ERROR, True), method
        )

    def cancel_fallback(self, req_id: ReqId, method: str) -> None:
        """Reply -32800 to the cancelled REQ_ID if no server has
        answered it in time."""
        if req_id in self.inflight:
            warn(f"No reply to cancelled {method} {req_id}; replying -32800")
            self.reply_cancelled(req_id, method)

    # --- Shutdown and exit -----------------------------------------

    def send_shutdown(self, proc: InferiorProcess) -> asyncio.Future:
        """Write a rass-originated 'shutdown' request to PROC without
        awaiting drain().  Returns the future of its reply."""
        rid = self.rass_id()
        future: asyncio.Future[tuple[bool, JSON]] = asyncio.Future()
        message = request(rid, "shutdown")
        if proc.stdout_closed:
            future.set_result((True, _SERVER_EXITED))
            return future
        if not (data := enqueue(proc, message)):
            future.set_result((True, {"message": "stdin is closed"}))
            return future
        self.rass_reqs[rid] = Req(rid, "shutdown", {}, future=future, proc=proc)
        log_message(f"[{proc.name}] r->", message, "shutdown", data)
        t0 = time.monotonic()
        proc.shutdown = (future, t0)

        def note_reply(f: asyncio.Future) -> None:
            if not f.cancelled() and f.result()[1] is not _SERVER_EXITED:
                proc.server.shutdown_ms = (time.monotonic() - t0) * 1000

        future.add_done_callback(note_reply)
        return future

    async def send_exit(self, proc: InferiorProcess) -> None:
        """Enqueue 'exit' to PROC once it has answered its 'shutdown',
        or SHUTDOWN_REPLY_TIMEOUT_S after that was enqueued.  Without
        a 'shutdown', at once."""
        if proc.shutdown is not None:
            future, t0 = proc.shutdown
            left = SHUTDOWN_REPLY_TIMEOUT_S - (time.monotonic() - t0)
            if left > 0 and not future.done():
                await asyncio.wait([future], timeout=left)
        self.enqueue_exit(proc)

    def enqueue_exit(self, proc: InferiorProcess) -> None:
        if proc.exit_enqueued:
            return
        proc.exit_enqueued = True
        msg = notification("exit")
        if data := enqueue(proc, msg):
            log_message(f"[{proc.name}] -->", msg, "exit", data)

    async def signal_schedule(self) -> None:
        """The collapsed schedule (§2.5): 'exit' to every server (held
        ones included), then SIGTERM and SIGKILL to the groups, each
        after SIGNAL_GRACE_S."""
        self.shutting_down = True
        for p in self.procs:
            self.enqueue_exit(p)
            close_stdin(p)
        for sig in (signal.SIGTERM, getattr(signal, 'SIGKILL', None)):
            await asyncio.sleep(SIGNAL_GRACE_S)
            for p in self.procs:
                if sig is not None and _group_alive(p):
                    _signal(p, sig)

    async def finish_shutdown(
        self, req_id: ReqId | None, futures: list
    ) -> None:
        """Wait for the servers' 'shutdown' replies, then answer the
        client's 'shutdown' if it had an id.  Server errors and
        timeouts are only logged."""
        # asyncio.wait, not wait_for: the futures must survive the
        # timeout, for send_exit and for a late reply
        _, pending = await asyncio.wait(
            futures, timeout=SHUTDOWN_REPLY_TIMEOUT_S
        )
        for proc, future in zip(self.procs, futures):
            if proc.server.dead:
                continue  # no 'shutdown' for the dead (SPEC-CI §3)
            if future in pending:
                warn(f"Server {proc.name} did not answer 'shutdown' in time")
                continue
            is_error, payload = future.result()
            if is_error:
                warn(f"Server {proc.name} failed 'shutdown': {payload}")
        if req_id is not None:
            await self.respond(
                req_id, outcome(None), "shutdown", forwarded=False
            )

    async def reap_servers(self, stop: asyncio.Event | None) -> None:
        """The reap clock (SPEC-core-protocol §2.4): wait EXIT_GRACE_S
        for every server to exit, then kill the groups still populated.
        Then end the leftover readers, so the session's gather returns
        even if a pipe is held open by a process outside the group."""
        if stop is not None and stop.is_set():
            return  # the signal schedule reaps
        await _wait_exits(self.procs, EXIT_GRACE_S)
        await kill_groups(self.procs)
        self.reaped = True
        me = asyncio.current_task()
        others = [t for t in self.running if t is not me and not t.done()]
        if others:
            # Normally EOF has arrived; let them log the last lines
            _, pending = await asyncio.wait(others, timeout=TERM_GRACE_S)
            for t in pending:
                t.cancel()

    # --- Server death (SPEC-crash-isolation) -----------------------

    def on_hung(self, proc: InferiorProcess) -> None:
        """PROC stopped reading its input.  A secondary's death
        (SPEC-crash-isolation §1, hung row); a hung primary ends the
        session, rc 1."""
        if proc is not self.procs[0]:
            self.on_server_death(proc, "hung: not reading its input")
            return
        fatal(
            f"server {proc.name} stopped reading its input "
            f"({proc.queued_bytes} bytes queued)"
        )
        self.exit_rc = 1
        self.shutting_down = True
        if not self.quitting and self.client_task is not None:
            self.quitting = True
            self.client_task.cancel()

    def on_write_error(self, proc: InferiorProcess, e: OSError) -> None:
        """Writing to PROC failed: a secondary's death (SPEC-CI §1).  A
        primary's death is still seen by its reader or exit watcher."""
        if proc is not self.procs[0]:
            self.on_server_death(proc, f"write failed: {e.strerror or e}")

    def on_server_death(self, proc: InferiorProcess, cause: str) -> None:
        """PROC, a secondary, died of CAUSE: mark it dead before any
        await, then clean up in a tracked task (SPEC-CI Code Style)."""
        server = proc.server
        if server.dead or self.shutting_down:
            return
        server.dead, server.death = True, cause
        # Row 1: nothing more is queued; what is queued is dropped
        while not proc.outq.empty():
            if (data := proc.outq.get_nowait()) is not None:
                proc.queued_bytes -= len(data)
        proc.outq.put_nowait(None)
        # Row 6: its resolve tokens become misses (SPEC-RA §7)
        self.logic.resolve_stash.drop_server(server)
        # Row 7: its commands fail, reaching nobody
        self.logic.bury_commands(server)
        # Row 4: rass's own requests to it fail now, not at the timeout
        for rid, req in list(self.rass_reqs.items()):
            if req.proc is proc:
                del self.rass_reqs[rid]
                if req.future is not None and not req.future.done():
                    req.future.set_result((True, exited_error(proc)))
        task = asyncio.ensure_future(self.cleanup_dead_server(proc))
        self.cleanups.add(task)
        task.add_done_callback(self.cleanups.discard)

    async def drop_dead_target(self, ag: Req, proc: InferiorProcess):
        """PROC died before answering AG (SPEC-crash-isolation §2 #3):
        wait for the others; else answer with what arrived; else
        -32803."""
        if proc not in ag.outstanding or ag.dispatched or ag.dispatching:
            return  # while dispatching: handled once every target is written
        ag.outstanding.discard(proc)
        ag.targets.discard(proc)
        debug(outstanding_text(ag))
        if ag.outstanding:
            return
        self.forget(ag)
        if ag.aggregate:
            ag.dispatched = True
            await self.respond(ag.id, self.reconstruct(ag), ag.method)
            return
        ag.dispatched = "dead"
        label = proc.server.label
        what = f"[rass] {label} exited before answering '{ag.method}'"
        await self.respond(ag.id, error_reply(REQUEST_FAILED, what), ag.method)

    async def cleanup_dead_server(self, proc: InferiorProcess) -> None:
        """The cleanup checklist of SPEC-crash-isolation §2."""
        uptime = time.monotonic() - proc.started_at
        logic, server = self.logic, proc.server
        # Row 3: in-flight requests complete without it
        for ag in [r for r in self.inflight.values() if r.aggregating]:
            await self.drop_dead_target(ag, proc)
        # Row 2: the reaper; its stderr drain ends at EOF
        await _wait_exits([proc], EXIT_GRACE_S)
        await kill_groups([proc])
        report = await exit_report(proc)
        # Row 13: signal (§5), after the drain so the tail is complete
        await self.signal_death(proc, uptime)
        warn(report)
        # Row 9: no progress spins forever
        for token in logic.end_progress(server):
            await self.notify_client(
                "$/progress",
                {
                    "token": token,
                    "value": {
                        "kind": "end",
                        "message": f"[rass] {server.label} exited",
                    },
                },
            )
        # Row 10: its diagnostics leave the aggregated documents
        await logic.drop_server_diagnostics(server)
        # Row 8: only where the client registers dynamically
        if unregs := logic.drop_registrations(server):
            try:
                await self.request_client(
                    "client/unregisterCapability", {"unregisterations": unregs}
                )
            except TimeoutError:
                pass  # request_client warned

    async def signal_death(self, proc: InferiorProcess, uptime: float) -> None:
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
            await self.notify_client(method, {"type": 2, "message": text})

    async def fatal_death(self, proc: InferiorProcess, cause: str) -> None:
        """PROC, the primary, died of CAUSE: tell the user, then the
        session ends: the caller raises ServerCrashed, which stops the
        client reader (SPEC-crash-isolation §4, §5)."""
        text = (
            f"[rass] {proc.server.label} (primary) stopped ({cause}); "
            "rass is exiting so the editor can restart it."
        )
        try:
            await self.notify_client(
                "window/showMessage", {"type": 1, "message": text}
            )
        except OSError as e:  # the client is gone too
            debug(f"Can't show the primary's death: {e}")
        error(await exit_report(proc))

    # --- The client side -------------------------------------------

    async def handle_client_response(self, msg: JSON) -> None:
        """Route a client response to whoever asked: rass or a server."""
        id = cast(ReqId, msg.get("id"))
        is_error = "error" in msg
        payload = cast(
            JSON, msg.get("error") if is_error else msg.get("result")
        )
        if (req := self.rass_reqs.get(id)) is not None and req.proc is None:
            # A reply to rass's own request to the client
            del self.rass_reqs[id]
            log_message("r->", msg, req.method)
            # Resolve the future (unless its waiter gave up)
            if req.future is not None and not req.future.done():
                req.future.set_result((is_error, payload))
            return
        if (req := self.server_reqs.pop(id, None)) is None:
            warn(f"Unknown request for response with id={id}!")
            return
        # A reply to a server's request: back to it, under its own id
        proc = cast(InferiorProcess, req.proc)
        if proc.server.dead:
            # Its asker is gone (SPEC-crash-isolation §2 #5)
            debug(f"reply to {req.method} for dead {proc.server.label} dropped")
            return
        await self.logic.on_client_response(
            req.method, req.params, payload, is_error, proc.server
        )
        msg["id"] = req.orig_id
        if data := enqueue(proc, msg):
            log_message(f"[{proc.name}] s->", msg, req.method, data)

    async def handle_client_cancel(self, msg: JSON) -> None:
        """'$/cancelRequest' from the client; the logic never sees it."""
        cancelled_id = msg.get("params", {}).get("id")
        req = self.inflight.get(cancelled_id)
        if not req:
            debug(f"$/cancelRequest for {cancelled_id}, not inflight: ignored")
            return
        # Forward the cancel to the targets that have not answered
        if req.aggregating:
            self.send_cancels(req)
        if req.method in _NON_IDEMPOTENT:
            # The server may have done the work anyway:
            # relay its reply, whatever it is (D6)
            fallback = asyncio.get_running_loop().call_later(
                self.logic.get_aggregation_timeout_ms(req.method) / 1000.0,
                self.cancel_fallback,
                cancelled_id,
                req.method,
            )
            if req.aggregating:
                req.fallback = fallback
        # Late replies to it are dropped
        elif self.reply_cancelled(cancelled_id, req.method):
            await self.writer.drain()

    async def read_client_messages(
        self, dispatch_q: 'asyncio.Queue[JSON | None]'
    ):
        """Read client frames.  Responses are routed here; everything
        else goes to the dispatcher, in order.  None marks the end."""
        try:
            while True:
                try:
                    msg = await read_lsp_message(self.reader)
                except ParseError as e:
                    await self.answer_error(PARSE_ERROR, str(e))
                    continue
                if msg is None:
                    break
                kind = client_message_kind(msg)
                if kind == "invalid":
                    # §8.2
                    what = f"invalid message: {str(msg)[:200]}"
                    await self.answer_error(INVALID_REQUEST, what)
                    continue
                if kind == "null-response":
                    warn(f"Dropping a client response with id null: {msg}")
                    continue
                if kind == "response":
                    await self.handle_client_response(msg)
                    continue
                if (
                    self.pre_initialize is not None
                    and msg["method"] == "initialize"
                ):
                    # Send what waited for the client's 'initialize'
                    held, self.pre_initialize = self.pre_initialize, None
                    for method, payload in held:
                        await self.notify_client(method, payload)
                dispatch_q.put_nowait(msg)
        except FramingError as e:
            # Can't resynchronize: end as on EOF (§8.3)
            error(f"Client framing error, ending the session: {e}")
        except Exception as e:  # noqa: BLE001 (log it, then clean up)
            error(f"Error reading client messages: {e}")
        finally:
            dispatch_q.put_nowait(None)

    async def answer_error(self, code: int, what: str) -> None:
        """Answer a client message that has no usable id (§8.1, §8.2)."""
        warn(f"Client sent a bad message: {what}")
        await self.send_client(
            {
                "jsonrpc": "2.0",
                "id": None,
                **error_reply(code, f"[rass] {what}"),
            },
            "invalid",
        )

    async def dispatch_client_message(
        self, msg: JSON, method: str, id: object
    ) -> None:
        """Hand a client notification or request to the logic."""
        log_message("-->", msg, method)
        if id is None:
            # Notification.  A cancel follows its request here.
            if method == "$/cancelRequest":
                await self.handle_client_cancel(msg)
            else:
                await self.logic.on_client_notification(
                    method, msg.get("params", {})
                )
            return
        # Track every request at once, so $/cancelRequest and the
        # exactly-once check work for DirectResponse ones too
        id = cast(ReqId, id)
        req = self.inflight[id] = Req(id, method, msg.get("params"))
        # Inline, so later messages reach every server after it
        await self.handle_client_request(req)

    async def handle_client_messages(self, stop: asyncio.Event | None):
        """Dispatch client messages in order, then close and reap."""
        procs = self.procs
        dispatch_q: asyncio.Queue[JSON | None] = asyncio.Queue()
        reader = asyncio.ensure_future(self.read_client_messages(dispatch_q))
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
                    self.shutting_down = True
                    futures = [self.send_shutdown(p) for p in procs]
                    asyncio.create_task(self.finish_shutdown(id, futures))
                    continue
                if method == "exit":
                    log_message("-->", msg, method)
                    sent = any(p.shutdown is not None for p in procs)
                    self.exit_rc = 0 if sent else 1
                    self.shutting_down = True
                    # Each server's 'exit' waits for its own 'shutdown'
                    # reply; then stop reading the client.  Client EOF
                    # meanwhile ends the hold: every 'exit' goes now,
                    # and the reap clock starts (§2.3)
                    held = asyncio.gather(*(self.send_exit(p) for p in procs))
                    eof = asyncio.ensure_future(_until_eof(dispatch_q))
                    await asyncio.wait(
                        [held, eof], return_when=asyncio.FIRST_COMPLETED
                    )
                    eof.cancel()
                    if not held.done():
                        log("Client EOF while 'exit' is held")
                        held.cancel()
                    await asyncio.gather(held, eof, return_exceptions=True)
                    for p in procs:
                        self.enqueue_exit(p)
                    break

                if self.shutting_down:
                    # After 'shutdown' (§2.2): requests are refused;
                    # notifications are dropped, except a cancel for a
                    # request still inflight
                    log_message("-->", msg, method)
                    if id is not None:
                        await self.respond(
                            cast(ReqId, id),
                            error_reply(
                                INVALID_REQUEST, "[rass] request after shutdown"
                            ),
                            method,
                            forwarded=False,
                        )
                    elif method == "$/cancelRequest":
                        await self.handle_client_cancel(msg)
                    else:
                        debug(f"Dropping {method}: after shutdown")
                    continue

                try:
                    await self.dispatch_client_message(msg, method, id)
                except Exception as e:  # noqa: BLE001 (a hook bug, §8.4)
                    error(
                        f"Error handling client {method}: {e}\n"
                        + traceback.format_exc().rstrip()
                    )
                    if id is not None:
                        # Unless something already answered it
                        await self.respond(
                            cast(ReqId, id),
                            error_reply(INTERNAL_ERROR, f"[rass] {e}"),
                            method,
                        )

        except asyncio.CancelledError:
            if not self.quitting:
                raise
        except Exception as e:  # noqa: BLE001 (log it, then clean up)
            error(f"Error handling client messages: {e}")
        finally:
            # The client is gone (exit, EOF or error): the servers'
            # exits from here on are expected, not crashes
            self.shutting_down = True
            # No more client messages after 'exit'
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
            # Close every server's stdin after what is queued for it
            # ('exit' last).  Never wait for that: a server that
            # stopped reading would block us forever.
            for p in procs:
                close_stdin(p)
            await self.reap_servers(stop)

    # --- The server side -------------------------------------------

    async def handle_server_message(self, proc: InferiorProcess, msg: JSON):
        """Route one message from PROC to the client or the logic."""
        logic = self.logic
        # Notifications have no id, responses no method, requests both
        req_id = msg.get("id")
        method = msg.get("method")

        if method and req_id is not None:
            # A server request
            log_message(f"[{proc.name}] <-s", msg, method)
            params = msg.get("params", {})
            direct = await logic.on_server_request(
                method, cast(JSON, params), proc.server
            )
            if direct:
                # Answered without the client
                response = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    **outcome(direct.payload, direct.is_error),
                }
                if data := enqueue(proc, response):
                    log_message(f"[{proc.name}] s->", response, method, data)
                return
            # To the client, under an id of rass's
            remapped_id = next(self.remapped_ids)
            self.server_reqs[remapped_id] = Req(
                remapped_id, method, params, proc=proc, orig_id=req_id
            )
            remapped_msg = msg.copy()
            remapped_msg["id"] = remapped_id
            await self.send_client(remapped_msg, method, "<-s")
            return

        if method == "$/cancelRequest" and req_id is None:
            # The server cancels its own request: use the client's id
            # (SPEC-core-protocol §4.3)
            params = msg.get("params")
            params = params if isinstance(params, dict) else {}
            orig = params.get("id")
            remapped = None
            if isinstance(orig, (int, str)):
                remapped = next(
                    (
                        rid
                        for rid, r in reversed(self.server_reqs.items())
                        if r.proc is proc and r.orig_id == orig
                    ),
                    None,
                )
            if remapped is not None:
                log_message(f"[{proc.name}] <--", msg, method)
                await self.send_client(
                    notification(method, {**params, "id": remapped}), method
                )
            else:
                debug(f"[{proc.name}] dropping $/cancelRequest for {orig!r}")
            return

        if method is not None:
            # A server notification: the logic handles it
            log_message(f"[{proc.name}] <--", msg, method)
            payload = msg.get("params", {})
            await logic.on_server_notification(
                method, cast(JSON, payload), proc.server
            )
            return

        req_id = cast(ReqId, req_id)
        is_error = "error" in msg
        payload = cast(
            JSON, msg.get("error", {}) if is_error else msg.get("result", {})
        )
        if (
            req := self.rass_reqs.get(req_id)
        ) is not None and req.proc is not None:
            # A reply to rass's own request
            del self.rass_reqs[req_id]
            log_message(f"[{proc.name}] <-r", msg, req.method)
            # Resolve the future (unless its waiter gave up)
            if req.future is not None and not req.future.done():
                req.future.set_result((is_error, payload))
            return

        # A reply to a forwarded client request
        if (req := self.inflight.get(req_id)) is None:
            log(f"Dropping response to unknown/cancelled {req_id}")
            return
        method = req.method
        log_message(f"[{proc.name}] <--", msg, method)
        await logic.on_server_response(
            method, req.params, payload, is_error, proc.server
        )
        item = PayloadItem(payload, proc.server, is_error)
        if not req.aggregating:
            # No state (not expected): relay it as is
            await self.respond(req_id, msg, method)
            return
        # A single target's reply goes through process_responses
        # too (SPEC-RA §6); an error stays byte-identical
        if len(req.targets) == 1:
            record_reply(req, proc, item)
            debug(outstanding_text(req))
            await self.respond(req_id, self.reconstruct(req), method)
            return
        await self.continue_aggregation(item, req)

    async def handler_failed(
        self, proc: InferiorProcess, msg: JSON, e: Exception
    ):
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
        if (req := self.inflight.get(cast(ReqId, req_id))) is None:
            return
        await self.respond(
            cast(ReqId, req_id),
            error_reply(
                INTERNAL_ERROR, f"rass: error handling {proc.name}'s reply: {e}"
            ),
            req.method,
        )

    def stdout_eof(self, proc: InferiorProcess) -> None:
        """PROC's stdout hit EOF: no reply will come, so its 'shutdown'
        is answered now rather than at the timeout."""
        proc.eof_seen.set()
        proc.stdout_closed = True
        for rid, req in list(self.rass_reqs.items()):
            if req.proc is proc and req.method == "shutdown":
                del self.rass_reqs[rid]
                if req.future is not None and not req.future.done():
                    req.future.set_result((True, _SERVER_EXITED))

    async def handle_server_messages(self, proc: InferiorProcess):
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
                    self.stdout_eof(proc)
                    # Server died - check if this was expected
                    if not self.shutting_down:
                        crashed = await death_of(proc.name, proc.process)
                        cause = framing or death_cause(crashed.returncode)
                        if proc is self.procs[0]:
                            await self.fatal_death(proc, cause)
                            raise crashed
                        # A secondary: the session goes on (SPEC-CI §1)
                        self.on_server_death(proc, cause)
                    break
                if not isinstance(msg, dict):
                    warn(
                        f"[{proc.name}] dropping a non-object message: {msg!r:.200}"
                    )
                    continue

                try:
                    await self.handle_server_message(proc, msg)
                except Exception as e:  # noqa: BLE001 (a hook bug)
                    await self.handler_failed(proc, msg, e)

        except ServerCrashed:
            # Propagate to run_multiplexer's caller
            raise
        except Exception as e:  # noqa: BLE001 (log it with a traceback)
            error(f"Error handling messages from {proc.name}: {e}")
            print(traceback.format_exc(), file=sys.stderr)

    async def watch_exit(self, proc: InferiorProcess) -> None:
        """The process-exit watcher (SPEC-crash-isolation §1, C-9).  The
        reader gets EOF_GRACE_S to reach EOF, so replies written before
        the exit are delivered; then the exit is the death."""
        rc = await proc.process.wait()
        try:
            await asyncio.wait_for(proc.eof_seen.wait(), EOF_GRACE_S)
            return  # the reader saw EOF and handles it
        except TimeoutError:
            pass
        if self.shutting_down or proc.server.dead:
            return
        debug(f"[{proc.name}] exited, but its stdout is still open")
        if proc is self.procs[0]:
            await self.fatal_death(proc, death_cause(rc))
            raise ServerCrashed(proc.name, rc)
        self.on_server_death(proc, death_cause(rc))

    async def until_reaped(self, coro) -> None:
        """Run CORO; a cancel from reap_servers ends it quietly."""
        try:
            await coro
        except asyncio.CancelledError:
            if not self.reaped:
                raise

    # --- The session -----------------------------------------------

    async def run(self, stop: asyncio.Event | None) -> int:
        """Serve the client until it leaves, or STOP is set; return the
        exit code.  ServerCrashed from a dead primary propagates."""
        procs = self.procs
        tasks = [self.handle_client_messages(stop)]
        for p in procs:
            tasks.append(self.until_reaped(self.handle_server_messages(p)))
            tasks.append(self.until_reaped(self.watch_exit(p)))
        running = self.running = [asyncio.ensure_future(t) for t in tasks]
        self.client_task = running[0]
        writers = []
        for p in procs:
            p.writer_task = asyncio.ensure_future(server_writer(p))
            writers.append(p.writer_task)
        for p in procs:
            if p.stderr_mode == 'inherit':
                continue  # the editor drains it
            # Forward stderr, or just drain it; the ring is kept either way
            p.stderr_task = asyncio.ensure_future(
                self.until_reaped(
                    drain_stderr(p.stderr, p.name, p.stderr_mode, p.ring)
                )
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
                await self.signal_schedule()
                self.reaped = True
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
            await asyncio.gather(*self.cleanups, return_exceptions=True)
            # A writer stuck on a server that never read is done with too
            for t in writers:
                t.cancel()
            await asyncio.gather(*writers, return_exceptions=True)

        # Servers are reaped by now; collect their statuses.  Bounded:
        # wait() also waits for the pipes, which a process that left the
        # group may hold
        await _wait_exits(procs, TERM_GRACE_S)
        flush_logs()

        return self.exit_rc


async def _until_eof(q: 'asyncio.Queue[JSON | None]') -> None:
    """Drop client messages (after 'exit') until EOF."""
    while (await q.get()) is not None:
        pass
