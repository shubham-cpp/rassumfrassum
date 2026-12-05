#!/usr/bin/env python3
"""Pure checks of the logging helpers: fatal() at silent, the file sink."""

import contextlib
import io
import os
import tempfile

from rassumfrassum import logsetup, util


def check_fatal_at_silent() -> None:
    util.set_log_level(util.LOG_SILENT)
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        util.fatal('boom')
        util.error('hidden')
    assert buf.getvalue() == 'rass: fatal: boom\n', repr(buf.getvalue())


def captured(fn) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        fn()
    return buf.getvalue()


def check_sink_levels() -> None:
    """At silent, the file still gets event lines, dated; fatal too."""
    util.set_log_level(util.LOG_SILENT)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'x.log')
        assert util.open_log_file(path)
        out = captured(
            lambda: (util.event('EV'), util.debug('DBG'), util.fatal('F1'))
        )
        assert out == 'rass: fatal: F1\n', repr(out)
        logsetup.close_log_file()
        with open(path) as f:
            lines = f.read().splitlines()
        assert len(lines) == 2, lines
        assert lines[0].startswith('e[') and lines[0].endswith('] EV'), lines
        assert lines[1].endswith('] rass: fatal: F1'), lines


def check_sink_open_error() -> None:
    util.set_log_level(util.LOG_WARN)
    out = captured(lambda: util.open_log_file('/nonexistent-dir/rass/x.log'))
    assert out.count('ERROR: cannot open log file') == 1, repr(out)
    assert not logsetup.sink_open()


def check_sink_write_error() -> None:
    """A write error disables the sink, never raises, one error() line."""
    if not os.path.exists('/dev/full'):
        return
    util.set_log_level(util.LOG_WARN)
    assert util.open_log_file('/dev/full')
    out = captured(lambda: (util.warn('w1'), util.warn('w2'), util.event('e1')))
    assert not logsetup.sink_open()
    assert out.count('ERROR: log file disabled') == 1, repr(out)
    assert 'WARN: w1' in out and 'WARN: w2' in out, repr(out)


def main() -> None:
    check_fatal_at_silent()
    check_sink_levels()
    check_sink_open_error()
    check_sink_write_error()
    print('PASS')


if __name__ == '__main__':
    main()
