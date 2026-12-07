"""Cross-platform asyncio-compatible stdin/stdout.

On Windows, this is unfortunately more complicated
"""

import asyncio
import io
import os
import platform
import stat
import sys
from typing import BinaryIO, cast


def _is_pollable(stream) -> bool:
    """True if STREAM can go to the event loop's selector: a pipe, a
    socket or a terminal.  Regular files and /dev/null cannot (epoll
    refuses them), so those are read and written on a thread."""
    try:
        fd = stream.fileno()
        mode = os.fstat(fd).st_mode
    except (OSError, ValueError, AttributeError):
        return False
    return stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode) or os.isatty(fd)


async def create_stdin_reader() -> asyncio.StreamReader:
    """Create an asyncio StreamReader for stdin.

    On Windows, or when stdin is not a pipe, socket or terminal (a file,
    /dev/null): blocking reads in run_in_executor.  Otherwise a direct
    connection to sys.stdin.
    """
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader()

    if platform.system() == 'Windows' or not _is_pollable(sys.stdin):
        # Windows has no pipe support in the selector loop
        async def read_stdin_loop():
            def blocking_read1():
                """Blocking read1 from stdin buffer - reads available data."""
                try:
                    # read1() reads whatever is available, doesn't block for full buffer
                    stdin = cast(io.BufferedReader, sys.stdin.buffer)
                    return stdin.read1(4096)
                except Exception:  # noqa: BLE001 (treat any error as EOF)
                    return b''

            try:
                while True:
                    chunk = await loop.run_in_executor(None, blocking_read1)
                    if not chunk:
                        break
                    reader.feed_data(chunk)
                reader.feed_eof()
            except Exception:  # noqa: BLE001 (treat any error as EOF)
                reader.feed_eof()

        # Start the reading task in the background
        asyncio.create_task(read_stdin_loop())
        return reader
    else:
        # Unix: Direct connection works fine
        protocol = asyncio.StreamReaderProtocol(reader)
        await loop.connect_read_pipe(lambda: protocol, sys.stdin)
        return reader


class _ThreadedStdoutWriter:
    """A StreamWriter-like wrapper for stdout using run_in_executor.

    For Windows, and for a stdout that is not a pipe, socket or
    terminal."""

    def __init__(self, loop, out: BinaryIO):
        self._loop = loop
        self._out = out
        self._buffer = bytearray()

    def write(self, data):
        """Add data to the buffer."""
        self._buffer.extend(data)

    async def drain(self):
        """Flush the buffer to stdout using run_in_executor."""
        if not self._buffer:
            return

        data = bytes(self._buffer)
        self._buffer.clear()

        def blocking_write(data):
            """Blocking write to stdout buffer - runs in thread pool."""
            try:
                self._out.write(data)
                self._out.flush()
            except Exception:  # noqa: BLE001, S110 (client is gone)
                pass

        await self._loop.run_in_executor(None, blocking_write, data)

    def close(self):
        """Close the writer."""

    async def wait_closed(self):
        """Wait for close to complete."""


async def create_stdout_writer(
    proto: BinaryIO | None = None,
) -> asyncio.StreamWriter:
    """Create an asyncio StreamWriter for PROTO, the protocol stdout
    (logsetup.protect_stdout()); None means sys.stdout.

    On Windows, or when it is not a pipe, socket or terminal: blocking
    writes in run_in_executor.  Otherwise a direct pipe connection.
    """
    loop = asyncio.get_running_loop()
    out = proto if proto is not None else sys.stdout.buffer

    if platform.system() == 'Windows' or not _is_pollable(out):
        # Duck-typed: it has the StreamWriter methods rass uses
        return cast(asyncio.StreamWriter, _ThreadedStdoutWriter(loop, out))
    else:
        # Unix: Direct connection works fine
        transport, protocol = await loop.connect_write_pipe(
            asyncio.streams.FlowControlMixin,
            proto if proto is not None else sys.stdout,
        )
        writer = asyncio.StreamWriter(transport, protocol, None, loop)
        return writer


class PipeWriter:
    """The StreamWriter methods rass uses (write, drain), feeding a
    StreamReader: an in-process client for run_multiplexer."""

    def __init__(self, sink: asyncio.StreamReader) -> None:
        self.sink = sink

    def write(self, data: bytes) -> None:
        self.sink.feed_data(data)

    async def drain(self) -> None:
        await asyncio.sleep(0)
