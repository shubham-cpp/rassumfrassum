#!/usr/bin/env python
"""
Harness self-test: drive test2's toy server directly (no rass) and
check what each toy_options flag does.
"""

import os
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from test2 import pid_alive, read_record, scaled_timeout

from rassumfrassum.json import JSON, read_message_sync, write_message_sync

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

    def close_stdin(self) -> None:
        assert self.proc.stdin
        try:
            self.proc.stdin.close()
        except BrokenPipeError:
            pass

    def close(self) -> int:
        self.close_stdin()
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


def check_publish_did_and_record() -> None:
    """DF-3a: --publish-did text, and --record logs textDocument/* notes."""
    rec = TMP / 'did.jsonl'
    toy = Toy('--name', 'sX', '--record', str(rec), '--publish-did')
    toy.initialize()
    uri = 'file:///tmp/a.py'
    toy.notify(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': uri,
                'languageId': 'python',
                'version': 1,
                'text': '',
            }
        },
    )
    pub = toy.read(scaled_timeout(5)) or {}
    assert pub.get('method') == 'textDocument/publishDiagnostics', pub
    msgs = [d['message'] for d in pub['params']['diagnostics']]
    assert msgs == [f'sX saw {uri} lang=python v=1'], msgs
    toy.notify(
        'textDocument/didChange',
        {
            'textDocument': {'uri': uri, 'version': 2},
            'contentChanges': [{'text': 'x'}],
        },
    )
    pub = toy.read(scaled_timeout(5)) or {}
    msgs = [d['message'] for d in pub['params']['diagnostics']]
    assert msgs == [f'sX saw {uri} lang=python v=2'], msgs
    td = {'textDocument': {'uri': uri}}
    toy.notify('textDocument/willSave', {**td, 'reason': 1})
    toy.notify('textDocument/didSave', td)
    toy.notify('textDocument/didClose', td)
    sid = toy.request('shutdown')
    assert (toy.read(scaled_timeout(5)) or {}).get('id') == sid
    assert toy.close() == 0
    seen = [
        r['method']
        for r in read_record(str(rec))
        if r.get('dir') == 'in'
        and r.get('method', '').startswith('textDocument/')
    ]
    assert seen == [
        'textDocument/didOpen',
        'textDocument/didChange',
        'textDocument/willSave',
        'textDocument/didSave',
        'textDocument/didClose',
    ], seen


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


def check_lsp_exit() -> None:
    toy = Toy('--lsp-exit')
    toy.initialize()
    sid = toy.request('shutdown')
    assert (toy.read(scaled_timeout(5)) or {}).get('id') == sid
    assert toy.read(QUIET) is None and toy.proc.poll() is None, (
        'stopped at shutdown'
    )
    toy.notify('exit')
    assert toy.proc.wait(timeout=scaled_timeout(5)) == 0

    toy = Toy('--lsp-exit')
    toy.initialize()
    toy.notify('exit')
    assert toy.proc.wait(timeout=scaled_timeout(5)) == 1


def check_ignore_exit() -> None:
    toy = Toy('--ignore-exit')
    toy.initialize()
    sid = toy.request('shutdown')
    assert (toy.read(scaled_timeout(5)) or {}).get('id') == sid
    toy.notify('exit')
    toy.close_stdin()
    time.sleep(QUIET)
    assert toy.proc.poll() is None, 'exited on exit or EOF'
    if sys.platform != 'win32':
        toy.proc.send_signal(signal.SIGTERM)
        time.sleep(QUIET)
        assert toy.proc.poll() is None, 'exited on SIGTERM'
    toy.proc.kill()
    toy.proc.wait()


def check_silent() -> None:
    toy = Toy('--silent')
    toy.initialize()
    toy.request('textDocument/hover', HOVER)
    assert toy.read(QUIET) is None, 'silent server answered hover'
    sid = toy.request('shutdown')
    assert (toy.read(scaled_timeout(5)) or {}).get('id') == sid
    toy.notify('exit')
    assert toy.proc.wait(timeout=scaled_timeout(5)) == 0


def check_spawn_grandchild() -> None:
    pidf = TMP / 'gc.pid'
    toy = Toy('--pid-file', str(pidf), '--spawn-grandchild')
    toy.initialize()
    pids = [int(p) for p in pidf.read_text().split()]
    assert len(pids) == 2 and pids[0] == toy.proc.pid, pids
    assert pid_alive(pids[1]), 'grandchild not running'
    toy.close()
    kill(pids[1])


def check_request_after_init() -> None:
    want = [{'k': 1}]
    toy = Toy(
        '--request-after-init',
        'workspace/configuration',
        '{"items": [{"section": "a"}]}',
        '--request-after-init',
        'workspace/configuration',
        '{"items": [{"section": "b"}]}',
        '--expect-response',
        '[{"k": 1}]',
    )
    toy.initialize()
    reqs = [toy.read(scaled_timeout(5)) or {} for _ in range(2)]
    assert [r.get('method') for r in reqs] == ['workspace/configuration'] * 2
    assert [r['params']['items'][0]['section'] for r in reqs] == ['a', 'b']
    assert reqs[0]['id'] != reqs[1]['id'], reqs
    toy.send({'jsonrpc': '2.0', 'id': reqs[0]['id'], 'result': [{'k': 2}]})
    toy.send({'jsonrpc': '2.0', 'id': reqs[1]['id'], 'result': want})
    ok = toy.read(scaled_timeout(5)) or {}
    assert ok.get('method') == 'custom/requestResponseOk', ok
    assert ok['params'] == {'server': 's1'}, ok
    assert toy.read(QUIET) is None, 'a second requestResponseOk'
    toy.close()


def kill(pid: int) -> None:
    if sys.platform == 'win32':
        subprocess.run(['taskkill', '/F', '/PID', str(pid)], check=False)
    else:
        os.kill(pid, signal.SIGKILL)


def main() -> None:
    checks = [
        check_record_and_pid,
        check_publish_did_and_record,
        check_no_hover_override,
        check_crash_on,
        check_stall_stdin,
        check_initialize_delay,
        check_report_env,
        check_lsp_exit,
        check_ignore_exit,
        check_silent,
        check_spawn_grandchild,
        check_request_after_init,
    ]
    for check in checks:
        check()
        print(f'[check] ok: {check.__name__}', file=sys.stderr)
    print(f'[check] records kept in {TMP}', file=sys.stderr)


if __name__ == '__main__':
    main()
