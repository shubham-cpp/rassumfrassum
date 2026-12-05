#!/usr/bin/env python
"""
Harness self-test: drive test2's toy server directly (no rass) and
check what each toy_options flag does.
"""

import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from rassumfrassum.json import JSON, read_message_sync, write_message_sync
from rassumfrassum.test2 import pid_alive, read_record, scaled_timeout

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix='harness-toy-options.'))
QUIET = scaled_timeout(0.5)  # how long "no reply" is waited for
HOVER = {
    'textDocument': {'uri': 'file:///tmp/x.py'},
    'position': {'line': 0, 'character': 0},
}


class Toy:
    """A toy server on pipes, with a reader thread."""

    def __init__(self, *args: str, env: dict[str, str] | None = None):
        self.proc = subprocess.Popen(
            [sys.executable, str(HERE / 'server.py'), *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            env=env,
        )
        self.q: queue.Queue[JSON | None] = queue.Queue()
        self.next_id = 1
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self) -> None:
        assert self.proc.stdout
        while True:
            msg = read_message_sync(self.proc.stdout)
            self.q.put(msg)
            if msg is None:
                return

    def send(self, msg: JSON) -> None:
        assert self.proc.stdin
        try:
            write_message_sync(msg, self.proc.stdin)
        except BrokenPipeError:
            pass

    def request(self, method: str, params: JSON | None = None) -> int:
        req_id = self.next_id
        self.next_id += 1
        self.send(
            {'jsonrpc': '2.0', 'id': req_id, 'method': method, 'params': params}
        )
        return req_id

    def notify(self, method: str, params: JSON | None = None) -> None:
        self.send({'jsonrpc': '2.0', 'method': method, 'params': params})

    def read(self, timeout: float) -> JSON | None:
        """Next message, or None on EOF or timeout."""
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def initialize(self) -> JSON:
        req_id = self.request('initialize', {'capabilities': {}})
        reply = self.read(scaled_timeout(5))
        assert reply and reply.get('id') == req_id, reply
        self.notify('initialized', {})
        return reply

    def close(self) -> int:
        assert self.proc.stdin
        try:
            self.proc.stdin.close()
        except BrokenPipeError:
            pass
        return self.proc.wait(timeout=scaled_timeout(10))


def check_record_and_pid() -> None:
    rec, pidf = TMP / 'rec.jsonl', TMP / 'pid'
    toy = Toy('--record', str(rec), '--pid-file', str(pidf))
    reply = toy.initialize()
    assert reply['result']['capabilities'].get('hoverProvider') is True, reply
    assert pidf.read_text().split() == [str(toy.proc.pid)], pidf.read_text()
    assert pid_alive(toy.proc.pid)
    hid = toy.request('textDocument/hover', HOVER)
    assert (toy.read(scaled_timeout(5)) or {}).get('id') == hid
    sid = toy.request('shutdown')
    assert (toy.read(scaled_timeout(5)) or {}).get('id') == sid
    assert toy.close() == 0
    assert not pid_alive(toy.proc.pid)
    lines = read_record(str(rec))
    seen = [(r.get('dir'), r.get('method')) for r in lines[:-1]]
    assert seen == [
        ('in', 'initialize'),
        ('out', 'initialize'),
        ('in', 'initialized'),
        ('in', 'textDocument/hover'),
        ('out', 'textDocument/hover'),
        ('in', 'shutdown'),
        ('out', 'shutdown'),
    ], seen
    assert lines[3]['id'] == hid and lines[3]['params'] == HOVER, lines[3]
    assert 'result' in lines[4] and lines[4]['id'] == hid, lines[4]
    assert lines[-1] == {'exit': 0}, lines[-1]


def check_no_hover_override() -> None:
    toy = Toy('--no-hover')
    reply = toy.initialize()
    assert reply['result']['capabilities'] == {'hoverProvider': False}, reply
    toy.close()


def check_crash_on() -> None:
    rec = TMP / 'crash.jsonl'
    toy = Toy('--record', str(rec), '--crash-on', 'textDocument/hover')
    toy.initialize()
    toy.request('textDocument/hover', HOVER)
    assert toy.read(scaled_timeout(5)) is None, 'expected EOF, no hover reply'
    assert toy.close() == 3
    lines = read_record(str(rec))
    assert lines[-2].get('method') == 'textDocument/hover', lines
    assert lines[-1] == {'exit': 3}, lines


def check_stall_stdin() -> None:
    toy = Toy('--stall-stdin')
    toy.initialize()
    toy.request('textDocument/hover', HOVER)
    assert toy.read(QUIET) is None, 'stalled server answered'
    assert toy.proc.poll() is None and pid_alive(toy.proc.pid)
    toy.proc.kill()
    toy.proc.wait()


def check_initialize_delay() -> None:
    toy = Toy('--initialize-delay', '300')
    start = time.monotonic()
    toy.initialize()
    took = time.monotonic() - start
    assert (
        0.3 <= took < 3 * 0.3 * float(os.environ.get('TIMEOUT_SCALE', '1'))
    ), took
    toy.close()


def check_report_env() -> None:
    rec = TMP / 'env.jsonl'
    env = {k: v for k, v in os.environ.items() if k != 'RASS_UNSET'}
    env['RASS_T'] = 'x'
    toy = Toy(
        '--record',
        str(rec),
        '--report-env',
        'RASS_T',
        '--report-env',
        'RASS_UNSET',
        env=env,
    )
    toy.initialize()
    toy.close()
    envs = [r['env'] for r in read_record(str(rec)) if 'env' in r]
    assert envs == [{'RASS_T': 'x', 'RASS_UNSET': None}], envs


def main() -> None:
    checks = [
        check_record_and_pid,
        check_no_hover_override,
        check_crash_on,
        check_stall_stdin,
        check_initialize_delay,
        check_report_env,
    ]
    for check in checks:
        check()
        print(f'[check] ok: {check.__name__}', file=sys.stderr)
    print(f'[check] records kept in {TMP}', file=sys.stderr)


if __name__ == '__main__':
    main()
