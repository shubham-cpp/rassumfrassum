"""Child stderr: the drain, and a ring of recent lines (SPEC-logging §4, §5).

Every PIPE'd child stderr is drained until EOF, so a server never blocks
on a full pipe.  The ring keeps the last lines for crash reports.
"""

import asyncio
import codecs
import shlex
import signal
import time
from collections import deque
from typing import Any, Literal

from .util import debug, log

StderrMode = Literal['log', 'discard', 'inherit']

# Read size.  StreamReader.readline gives up on a line longer than its
# 64 KiB limit after the bytes are gone, so lines are split here; a
# longer line is logged in pieces of this size.
STDERR_PIECE_BYTES = 65536


class StderrRing:
    """The last lines of a child's stderr, bounded in lines and bytes.

    Each line is cut to MAX_LINE characters.  The oldest lines are
    evicted first; the newest line is always kept."""

    def __init__(
        self, max_lines: int = 200, max_bytes: int = 65536, max_line: int = 4096
    ) -> None:
        self.max_lines = max_lines
        self.max_bytes = max_bytes
        self.max_line = max_line
        self.total_lines = 0
        self._lines: deque[tuple[str, int]] = deque()
        self._bytes = 0

    def append(self, line: str) -> None:
        line = line[: self.max_line]
        size = len(line.encode('utf-8', errors='replace'))
        self._lines.append((line, size))
        self._bytes += size
        self.total_lines += 1
        while len(self._lines) > 1 and (
            len(self._lines) > self.max_lines or self._bytes > self.max_bytes
        ):
            _, old = self._lines.popleft()
            self._bytes -= old

    def tail(self, n: int | None = None) -> list[str]:
        lines = [line for line, _ in self._lines]
        if n is None:
            return lines
        return lines[-n:] if n > 0 else []


async def drain_stderr(
    stream: asyncio.StreamReader, label: str, mode: StderrMode, ring: StderrRing
) -> None:
    """Read STREAM to EOF.  In 'log' mode forward each line as INFO
    '[label] line'; in every mode record lines in RING.  Never raises
    (except cancellation): a read error is logged at debug and ends the
    drain."""
    forward = mode == 'log'
    decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
    pending = b''
    head = ''  # the start of an over-long line, for the ring

    def emit(text: str, *, end: bool) -> None:
        nonlocal head
        if forward:
            log(f'[{label}] {text}')
        if end:
            ring.append(head + text if head else text)
            head = ''
        elif len(head) < ring.max_line:
            head += text[: ring.max_line - len(head)]

    try:
        while chunk := await stream.read(STDERR_PIECE_BYTES):
            *lines, pending = (pending + chunk).split(b'\n')
            for line in lines:
                # Strip only the line ending (preserve other whitespace)
                emit(decoder.decode(line, final=True).rstrip('\r'), end=True)
            if len(pending) >= STDERR_PIECE_BYTES:
                emit(decoder.decode(pending), end=False)
                pending = b''
        if tail := decoder.decode(pending, final=True).rstrip('\r'):
            emit(tail, end=True)
        elif head:
            ring.append(head)
    except Exception as e:  # noqa: BLE001 (stderr is only logged)
        debug(f'[{label}] error reading stderr: {e}')


# A report line is cut to this many characters, so the whole report
# fits the default --max-log-length
REPORT_LINE_CHARS = 160


def _exit_text(returncode: int | None) -> str:
    if returncode is None:
        return 'closed its stdout (still running)'
    if returncode < 0:
        try:
            name = signal.Signals(-returncode).name
        except ValueError:
            name = f'signal {-returncode}'
        return f'was killed by {name}'
    return f'exited with code {returncode}'


def death_cause(returncode: int | None) -> str:
    """The cause text of a server death from its RETURNCODE
    (SPEC-crash-isolation §1); None: it is still running."""
    if returncode is None:
        return 'stdout closed'
    if returncode == 0:
        return 'exited (rc 0)'
    if returncode < 0:
        try:
            return f'signal {signal.Signals(-returncode).name}'
        except ValueError:
            return f'signal {-returncode}'
    return f'exit code {returncode}'


async def exit_report(
    proc: Any, *, n: int = 20, eof_timeout_s: float = 1.0
) -> str:
    """Describe PROC's death: exit code or signal, uptime, stderr tail.

    PROC is an InferiorProcess (duck-typed: name, process, server.spec,
    ring, stderr_task, stderr_mode, started_at).  Waits at most
    EOF_TIMEOUT_S for the stderr drain to reach EOF, so the last lines
    a server wrote before dying are in the tail."""
    task = getattr(proc, 'stderr_task', None)
    if task is not None and not task.done():
        await asyncio.wait([task], timeout=eof_timeout_s)
    cmd = shlex.join(proc.server.spec.cmd)
    what = f"server '{proc.name}' ({cmd}) {_exit_text(proc.process.returncode)}"
    started = getattr(proc, 'started_at', None)
    if started is not None:
        what += f' after {time.monotonic() - started:.1f}s'
    if getattr(proc, 'stderr_mode', 'log') == 'inherit':
        return f'{what}; (stderr inherited, not captured)'
    ring: StderrRing = proc.ring
    lines = ring.tail(n)
    if not lines:
        return f'{what}; no stderr output'

    def cut(line: str) -> str:
        if len(line) <= REPORT_LINE_CHARS:
            return line
        return line[: REPORT_LINE_CHARS - 1] + '…'

    body = '\n'.join(f'  | {cut(line)}' for line in lines)
    return (
        f'{what}; last {len(lines)} of {ring.total_lines} stderr lines:\n{body}'
    )
