import functools
import re
import sys
from datetime import datetime

from . import logsetup

# Type aliases for presets
ServerCommand = list[str]
ServerCommands = list[ServerCommand]

# Log levels (lower number = higher priority)
LOG_SILENT = 0
LOG_WARN = 1
LOG_INFO = 2
LOG_EVENT = 3
LOG_DEBUG = 4
LOG_TRACE = 5

# Global settings
_current_log_level = LOG_EVENT
_max_log_length = 4000


def set_log_level(level: int) -> None:
    """Set the global log level."""
    global _current_log_level
    _current_log_level = level


def get_log_level() -> int:
    """Get the current log level."""
    return _current_log_level


def set_max_log_length(max_len: int) -> None:
    """Set the maximum log message length (0 = unlimited)."""
    global _max_log_length
    _max_log_length = max_len


def _truncate(s: str) -> str:
    """Internal: truncate string if needed."""
    if _max_log_length <= 0 or len(s) <= _max_log_length:
        return s
    return f"{s[:_max_log_length]}... (truncated, {len(s)} characters total)"


def _log(prefix: str, s: str, min_level: int) -> None:
    """Internal: common logging implementation.

    Fans out to stderr (at the stderr level) and to the log-file sink
    (at event, or the stderr level if more verbose).  warn+ records are
    flushed to the file before returning."""
    to_stderr = _current_log_level >= min_level
    to_file = (
        logsetup.sink_open() and max(_current_log_level, LOG_EVENT) >= min_level
    )
    if not (to_stderr or to_file):
        return
    text = _truncate(s)
    if to_stderr:
        now = datetime.now()
        timestamp = now.strftime("%H:%M:%S.%f")[:-3]
        print(f"{prefix}[{timestamp}] {text}", file=sys.stderr)
    if to_file:
        _to_sink(prefix, text, flush=min_level <= LOG_WARN)


def _to_sink(prefix: str, text: str, *, flush: bool) -> None:
    err = logsetup.write_line(prefix, text, flush=flush)
    if err is not None:  # the sink is now closed, so this cannot recurse
        error(f"log file disabled: {err}")


def open_log_file(path: str) -> bool:
    """Open the log-file sink; on failure, one error() line, no raise."""
    err = logsetup.open_log_file(path)
    if err is not None:
        error(f"cannot open log file {path!r}: {err.strerror or err}")
        return False
    return True


def flush_logs() -> None:
    """Flush the log-file sink (signal callbacks, atexit)."""
    logsetup.flush_logs()


def info(s: str):
    """Log info-level message (high-level events, lifecycle)."""
    _log("i", s, LOG_INFO)


def debug(s: str):
    """Log debug-level message (method names, routing decisions)."""
    _log("d", s, LOG_DEBUG)


def trace(s: str):
    """Log trace-level message (full protocol details)."""
    _log("t", s, LOG_TRACE)


def warn(s: str):
    """Log warning message."""
    _log("W", "WARN: " + s, LOG_WARN)


def error(s: str):
    """Log error message."""
    _log("E", "ERROR: " + s, LOG_WARN)


def event(s: str):
    """Log JSONRPC protocol event."""
    _log("e", s, LOG_EVENT)


def fatal(msg: str) -> None:
    """One line to stderr at any level, incl. silent (CONVENTIONS fatal).

    Not a level: it bypasses the level check and has no timestamp, so
    the line can be matched exactly."""
    line = f"rass: fatal: {msg}"
    print(line, file=sys.stderr, flush=True)
    _to_sink("F", line, flush=True)


# Alias for backward compatibility
log = info


def is_scalar(v):
    return not isinstance(v, (dict, list, set, tuple))


def dmerge(d1: dict, d2: dict):
    """Merge d2 into d1 destructively.
    Non-scalars win over scalars; d1 wins on scalar conflicts."""

    result = d1.copy()
    for key, value in d2.items():
        if key in result:
            v1, v2 = result[key], value
            # Both dicts: recursive merge
            if isinstance(v1, dict) and isinstance(v2, dict):
                result[key] = dmerge(v1, v2)
            # Both lists: concatenate
            elif isinstance(v1, list) and isinstance(v2, list):
                result[key] = v1 + v2
            # One scalar, one non-scalar: non-scalar wins
            elif is_scalar(v1) and not is_scalar(v2):
                result[key] = v2  # d2's non-scalar wins
            elif not is_scalar(v1) and is_scalar(v2):
                result[key] = v1  # d1's non-scalar wins
            # Both scalars: d1 wins (keep result[key])
        else:
            result[key] = value
    return result


def expand_braces(pattern: str) -> list[str]:
    """Expand {a,b,c} brace groups in glob pattern.

    Examples:
        "**/*.{ts,js}" -> ["**/*.ts", "**/*.js"]
        "*.{a,b}.{x,y}" -> ["*.a.x", "*.a.y", "*.b.x", "*.b.y"]
        "no-braces" -> ["no-braces"]
    """
    import re

    # Find first brace group
    match = re.search(r'\{([^}]+)\}', pattern)
    if not match:
        return [pattern]

    # Split alternatives by comma
    alternatives = match.group(1).split(',')
    prefix = pattern[: match.start()]
    suffix = pattern[match.end() :]

    # Recursively expand remaining braces
    results = []
    for alt in alternatives:
        results.extend(expand_braces(prefix + alt + suffix))
    return results


def _glob_regex(pat: str, i: int, in_brace: bool) -> tuple[str, int]:
    """Translate PAT from I up to the end, or in a brace group up to
    its ',' or '}'.  Return the regex and the index reached."""
    out: list[str] = []
    n = len(pat)
    while i < n:
        c = pat[i]
        if in_brace and c in ',}':
            break
        if c == '*' and pat.startswith('**', i):
            whole = (i == 0 or pat[i - 1] == '/') and (
                i + 2 == n or pat[i + 2] == '/'
            )
            if whole and i + 2 < n:  # '**/': zero or more segments
                out.append('(?:[^/]*/)*')
                i += 3
                continue
            if whole:  # trailing '**': anything below
                out.append('.*')
                i += 2
                continue
            out.append('[^/]*')
            i += 2
        elif c == '*':
            out.append('[^/]*')
            i += 1
        elif c == '?':
            out.append('[^/]')
            i += 1
        elif c == '{':
            alts: list[str] = []
            j = i + 1
            while True:
                alt, j = _glob_regex(pat, j, True)
                alts.append(alt)
                if j >= n:  # unclosed: '{' is literal
                    alts = []
                    break
                j += 1
                if pat[j - 1] == '}':
                    break
            if alts:
                out.append('(?:' + '|'.join(alts) + ')')
                i = j
            else:
                out.append(re.escape(c))
                i += 1
        elif c == '[' and (end := pat.find(']', i + 2)) != -1:
            body = pat[i + 1 : end]
            neg = body[:1] in ('!', '^')
            if neg:
                body = body[1:]
            body = body.replace('\\', '\\\\').replace('[', '\\[')
            out.append(f'[^/{body}]' if neg else f'[{body}]')
            i = end + 1
        else:
            out.append(re.escape(c))
            i += 1
    return ''.join(out), i


@functools.lru_cache(maxsize=512)
def lsp_glob(pattern: str) -> re.Pattern[str]:
    """Compile an LSP glob Pattern to a regex over '/'-separated paths,
    for fullmatch: '*', '?', '**' as a whole segment, nested '{a,b}',
    '[...]' and '[!...]'.  Adds no prefix (see glob_matches)."""
    return re.compile(_glob_regex(pattern, 0, False)[0], re.DOTALL)


def glob_matches(pattern: str, path: str, base: str | None = None) -> bool:
    """Whether the absolute '/'-separated PATH matches PATTERN.

    With BASE (a RelativePattern's base path), PATTERN is matched
    against PATH relative to BASE; a path outside BASE never matches.
    Otherwise a PATTERN starting with '/' or '**' is matched against the
    whole PATH, and any other gets an implicit '**/' prefix."""
    if base is not None:
        base = base.rstrip('/')
        if not path.startswith(base + '/'):
            return False
        return lsp_glob(pattern).fullmatch(path[len(base) + 1 :]) is not None
    if not pattern.startswith(('/', '**')):
        pattern = '**/' + pattern
    return lsp_glob(pattern).fullmatch(path) is not None
