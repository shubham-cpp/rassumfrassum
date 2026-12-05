"""
Generic JSONRPC message reading/writing using LSP framing.
LSP uses HTTP-style headers: Content-Length: N\r\n\r\n{json}
"""

import asyncio
import json
import sys
from typing import Any, BinaryIO, cast

JSON = dict[str, Any]


class FramingError(ValueError):
    """The stream can't be resynchronized: a frame without a valid
    Content-Length, or undecodable headers (SPEC-core-protocol §8.3)."""


class ParseError(ValueError):
    """A whole frame was read, but its body is not UTF-8 JSON."""


async def read_message(reader: asyncio.StreamReader) -> JSON | None:
    """
    Read a single JSONRPC message from an async stream.
    Returns None on EOF; raises FramingError on a bad frame, and
    ParseError on a body that isn't JSON.
    """
    headers: dict[str, str] = {}

    while True:
        line = await reader.readline()
        if not line:
            return None

        try:
            line = line.decode('utf-8').strip()
        except UnicodeDecodeError as e:
            raise FramingError(f'undecodable header: {e}') from None
        if not line:
            # Empty line signals end of headers
            break

        if ':' in line:
            key, value = line.split(':', 1)
            headers[key.strip()] = value.strip()

    content_length = headers.get('Content-Length')
    if not content_length:
        raise FramingError(f'no Content-Length in headers {headers!r}')
    try:
        length = int(content_length)
    except ValueError:
        raise FramingError(f'bad Content-Length {content_length!r}') from None
    if length < 0:
        raise FramingError(f'bad Content-Length {content_length!r}')

    try:
        content = await reader.readexactly(length)
    except asyncio.IncompleteReadError:
        return None  # EOF mid-body: the writer died
    # The body is any JSON value; the caller checks its shape.  The
    # frame was consumed whole, so the stream stays in sync.
    try:
        return cast(JSON, json.loads(content.decode('utf-8')))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ParseError(f'parse error: {e}') from None


def encode_message(message: JSON) -> bytes:
    """MESSAGE framed for the wire: header and UTF-8 body."""
    body = json.dumps(message, ensure_ascii=False).encode('utf-8')
    return f"Content-Length: {len(body)}\r\n\r\n".encode() + body


async def write_message(writer: asyncio.StreamWriter, message: JSON) -> None:
    """
    Write a single JSONRPC message to an async stream.
    """
    writer.write(encode_message(message))
    await writer.drain()


def read_message_sync(stream: BinaryIO | None = None) -> JSON | None:
    """
    Read a single JSONRPC message from stdin (or provided stream) synchronously.
    Returns None on EOF.
    """
    if stream is None:
        stream = cast(BinaryIO, sys.stdin.buffer)
    headers: dict[str, str] = {}
    while True:
        line = stream.readline()
        if not line:
            return None
        line_str = line.decode('utf-8').strip()
        if not line_str:
            break
        if ':' in line_str:
            key, value = line_str.split(':', 1)
            headers[key.strip()] = value.strip()
    content_length = int(headers.get('Content-Length', '0'))
    if content_length == 0:
        return None
    content = stream.read(content_length)
    return cast(JSON, json.loads(content.decode('utf-8')))


def write_message_sync(message: JSON, stream: BinaryIO | None = None) -> None:
    """
    Write a single JSONRPC message to stdout (or provided stream) synchronously.
    """
    if stream is None:
        stream = cast(BinaryIO, sys.stdout.buffer)
    content = json.dumps(message, ensure_ascii=False)
    content_bytes = content.encode('utf-8')
    header = f"Content-Length: {len(content_bytes)}\r\n\r\n"
    _ = stream.write(header.encode('utf-8'))
    _ = stream.write(content_bytes)
    _ = stream.flush()
