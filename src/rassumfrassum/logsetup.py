"""Log-file sink (SPEC-logging §3) and stdout protection (§6).

The sink is append-only and created 0o600.  warn+ records are flushed
before the write returns, so they survive a SIGKILL; lower levels are
buffered.  No fsync, no rotation, no truncation.

This module does not import util: util fans out to it, and reports the
errors it returns.
"""

import atexit
import errno
import os
import sys
from datetime import datetime
from typing import BinaryIO, TextIO

_sink: TextIO | None = None
_atexit_registered = False


def open_log_file(path: str) -> OSError | None:
    """Open PATH as the sink.  Return the error instead of raising."""
    global _sink, _atexit_registered
    try:
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    except OSError as e:
        return e
    _sink = open(fd, 'a', encoding='utf-8', errors='replace')  # noqa: SIM115 (lives for the session)
    if not _atexit_registered:
        atexit.register(flush_logs)
        _atexit_registered = True
    return None


def sink_open() -> bool:
    return _sink is not None


def write_line(prefix: str, msg: str, *, flush: bool) -> OSError | None:
    """Append one dated line.  On error, disable the sink and return it."""
    if _sink is None:
        return None
    stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
    try:
        _sink.write(f'{prefix}[{stamp}] {msg}\n')
        if flush:
            _sink.flush()
    except (OSError, ValueError) as e:
        _close_quietly()
        return e if isinstance(e, OSError) else OSError(str(e))
    return None


def flush_logs() -> None:
    """Flush buffered records.  Safe from a signal callback and atexit."""
    if _sink is None:
        return
    try:
        _sink.flush()
    except (OSError, ValueError):
        _close_quietly()


def close_log_file() -> None:
    """Flush and close the sink (tests)."""
    flush_logs()
    _close_quietly()


def _close_quietly() -> None:
    global _sink
    sink, _sink = _sink, None
    if sink is None:
        return
    try:
        sink.close()
    except (OSError, ValueError):
        pass


_proto: BinaryIO | None = None


def protect_stdout() -> BinaryIO:
    """Keep fd 1 for the protocol, out of everyone else's reach
    (SPEC-logging §6, CONVENTIONS Stdout rule).

    The protocol fd is dup'ed (non-inheritable, so children never get
    it); fd 1 becomes rass's stderr (or devnull if fd 2 is bad), and
    sys.stdout is sys.stderr.  So a preset's print() and its
    subprocesses' stdout land on stderr.  Raise OSError if fd 1 was
    closed at startup (Python then sets sys.__stdout__ to None, and fd 1
    may already be some other file)."""
    global _proto
    if sys.__stdout__ is None:
        raise OSError(errno.EBADF, 'stdout is closed')
    try:
        sys.__stdout__.flush()
    except (OSError, ValueError):
        pass
    proto_fd = os.dup(1)
    try:
        os.fstat(2)
        os.dup2(2, 1)
    except OSError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, 1)
        os.close(devnull)
    sys.stdout = sys.stderr
    if sys.platform == 'win32':
        import msvcrt  # Windows only

        msvcrt.setmode(proto_fd, os.O_BINARY)
    _proto = open(proto_fd, 'wb', buffering=0)  # noqa: SIM115 (session-long)
    return _proto


def protocol_out() -> BinaryIO | None:
    """The protected protocol stdout, once protect_stdout() has run."""
    return _proto


# Messages a server sends for a human to read (SPEC-logging §7)
ATTRIBUTED_METHODS = frozenset(
    {
        'window/logMessage',
        '$/logTrace',
        'window/showMessage',
        'window/showMessageRequest',
    }
)


def attribute_message(method: str, params: object, label: str) -> None:
    """Prefix PARAMS['message'] with '[LABEL] ' in place, for the
    methods in ATTRIBUTED_METHODS.  Idempotent; everything else in
    PARAMS ($/logTrace 'verbose', 'type', 'actions') is untouched."""
    if method not in ATTRIBUTED_METHODS or not isinstance(params, dict):
        return
    msg = params.get('message')
    prefix = f'[{label}] '
    if isinstance(msg, str) and not msg.startswith(prefix):
        params['message'] = prefix + msg
