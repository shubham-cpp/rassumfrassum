#!/usr/bin/env python3
"""Pure checks of the logging helpers: fatal() at silent."""

import contextlib
import io

from rassumfrassum import util


def check_fatal_at_silent() -> None:
    util.set_log_level(util.LOG_SILENT)
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        util.fatal('boom')
        util.error('hidden')
    assert buf.getvalue() == 'rass: fatal: boom\n', repr(buf.getvalue())


def main() -> None:
    check_fatal_at_silent()
    print('PASS')


if __name__ == '__main__':
    main()
