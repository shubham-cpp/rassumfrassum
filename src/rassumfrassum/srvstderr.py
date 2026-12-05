"""Child stderr: the drain, and a ring of recent lines (SPEC-logging §4, §5).

Every PIPE'd child stderr is drained until EOF, so a server never blocks
on a full pipe.  The ring keeps the last lines for crash reports.
"""

import asyncio
import codecs
from collections import deque
from typing import Literal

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
