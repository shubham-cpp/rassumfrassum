#!/usr/bin/env python3
"""Pure checks of the logging helpers: fatal() at silent, the file sink,
StderrRing."""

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


def check_ring() -> None:
    from rassumfrassum.srvstderr import StderrRing

    r = StderrRing(max_lines=3, max_bytes=1000, max_line=10)
    for i in range(5):
        r.append(f'line{i}')
    assert r.tail() == ['line2', 'line3', 'line4'], r.tail()
    assert r.tail(2) == ['line3', 'line4'], r.tail(2)
    assert r.total_lines == 5
    r.append('x' * 50)  # cut to max_line
    assert r.tail(1) == ['x' * 10], r.tail(1)
    # bytes: 4 lines of 8 bytes (UTF-8) in a 20-byte ring keep two
    r = StderrRing(max_lines=100, max_bytes=20, max_line=100)
    for i in range(4):
        r.append(f'aaaaaaa{i}')
    assert r.tail() == ['aaaaaaa2', 'aaaaaaa3'], r.tail()
    assert r.total_lines == 4
    # one line over max_bytes is kept alone (cut to max_line first)
    r = StderrRing(max_lines=100, max_bytes=4, max_line=100)
    r.append('é' * 3)
    assert r.tail() == ['é' * 3], r.tail()
    r.append('ab')
    assert r.tail() == ['ab'], r.tail()
    assert StderrRing().tail(0) == []


def check_drain() -> None:
    """An over-long line is one ring entry, cut to max_line; discard
    mode logs nothing; a last line without a newline is kept."""
    import asyncio

    from rassumfrassum.srvstderr import StderrRing, drain_stderr

    async def run(mode, data: bytes) -> tuple[StderrRing, str]:
        reader = asyncio.StreamReader()
        reader.feed_data(data)
        reader.feed_eof()
        ring = StderrRing(max_line=100)
        util.set_log_level(util.LOG_INFO)
        out = io.StringIO()
        with contextlib.redirect_stderr(out):
            await drain_stderr(reader, 's1', mode, ring)
        return ring, out.getvalue()

    data = b'LONG' + b'x' * 200_000 + b'\nafter\r\nlast'
    ring, out = asyncio.run(run('discard', data))
    assert ring.tail() == ['LONG' + 'x' * 96, 'after', 'last'], ring.tail()
    assert ring.total_lines == 3
    assert out == '', out[:200]
    ring, out = asyncio.run(run('log', data))
    assert ring.tail() == ['LONG' + 'x' * 96, 'after', 'last'], ring.tail()
    assert '] [s1] after\n' in out and '] [s1] last\n' in out, out[-200:]


def check_exit_report() -> None:
    import asyncio
    from types import SimpleNamespace

    from rassumfrassum.srvstderr import StderrRing, exit_report

    def proc(rc, mode='log', lines=()):
        ring = StderrRing()
        for line in lines:
            ring.append(line)
        return SimpleNamespace(
            name='ty',
            process=SimpleNamespace(returncode=rc),
            server=SimpleNamespace(spec=SimpleNamespace(cmd=['ty', 'server'])),
            ring=ring,
            stderr_task=None,
            stderr_mode=mode,
            started_at=None,
        )

    r = asyncio.run(
        exit_report(proc(101, lines=['a', 'b' * 500, 'panic']), n=2)
    )
    assert r.startswith(
        "server 'ty' (ty server) exited with code 101; last 2 of 3"
    ), r
    assert r.endswith('\n  | ' + 'b' * 159 + '…\n  | panic'), r
    r = asyncio.run(exit_report(proc(-9)))
    assert (
        r == "server 'ty' (ty server) was killed by SIGKILL; no stderr output"
    ), r
    r = asyncio.run(exit_report(proc(1, mode='inherit')))
    assert r.endswith('(stderr inherited, not captured)'), r

    # The drain's last line arrives after the death: the report waits
    # for it (at most eof_timeout_s)
    async def late() -> str:
        p = proc(101)

        async def drain() -> None:
            await asyncio.sleep(0.3)
            p.ring.append('LATE-LINE')

        p.stderr_task = asyncio.ensure_future(drain())
        return await exit_report(p, eof_timeout_s=5)

    r = asyncio.run(late())
    assert r.endswith('  | LATE-LINE'), r


def check_attribution() -> None:
    from rassumfrassum.logsetup import attribute_message

    p = {'type': 5, 'message': 'hello', 'verbose': 'v'}
    attribute_message('$/logTrace', p, 's1')
    attribute_message('$/logTrace', p, 's1')
    assert p == {'type': 5, 'message': '[s1] hello', 'verbose': 'v'}, p
    q = {'message': 'hi', 'actions': [{'title': 'ok'}]}
    attribute_message('window/showMessageRequest', q, 's2')
    assert q == {'message': '[s2] hi', 'actions': [{'title': 'ok'}]}, q
    r = {'message': 'x'}
    attribute_message('textDocument/publishDiagnostics', r, 's1')
    assert r == {'message': 'x'}, r
    for odd in (None, [], {'message': 3}, {}):
        attribute_message('window/logMessage', odd, 's1')  # no raise


def main() -> None:
    check_fatal_at_silent()
    check_ring()
    check_drain()
    check_exit_report()
    check_sink_levels()
    check_sink_open_error()
    check_sink_write_error()
    check_attribution()
    print('PASS')


if __name__ == '__main__':
    main()
