"""rass with stdin and stdout that are not pipes.

(a) stdin is /dev/null: rass sees EOF at once and exits; it used to hang.
(b) stdin and stdout are regular files: a scripted session (initialize,
    shutdown, exit) runs to rc 0; it used to die with 'Pipe transport is
    for pipes/sockets only'."""

import json
import os
import subprocess
import sys
import tempfile

TIMEOUT = 15 * float(os.environ.get('TIMEOUT_SCALE', '1') or 1)
RASS = [sys.executable, '-m', 'rassumfrassum', '--log-level', 'warn', '--']
SERVER = [
    sys.executable,
    os.path.join(os.path.dirname(__file__), '..', 'toy.py'),
]


def frame(msg) -> bytes:
    body = json.dumps(msg).encode()
    return b'Content-Length: %d\r\n\r\n' % len(body) + body


def run(stdin, stdout) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            RASS + SERVER,
            stdin=stdin,
            stdout=stdout,
            stderr=subprocess.PIPE,
            timeout=TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        sys.exit(f'FAIL: rass did not exit within {TIMEOUT}s')


def no_traceback(name: str, p) -> None:
    err = p.stderr.decode(errors='replace')
    assert 'Traceback' not in err, f'{name}: {err}'


# (a) Only "exits, quietly": the rc of a session ended by client EOF is
# core-protocol's (EOF gives rc 0 there; today the servers' exit reads as
# a crash)
with open(os.devnull, 'rb') as devnull:
    p = run(devnull, subprocess.DEVNULL)
no_traceback('(a)', p)
print(f'(a) /dev/null stdin: rass exited rc={p.returncode}')

# (b)
with tempfile.TemporaryDirectory() as tmp:
    script = os.path.join(tmp, 'in')
    out = os.path.join(tmp, 'out')
    with open(script, 'wb') as f:
        f.write(
            frame(
                {
                    'jsonrpc': '2.0',
                    'id': 1,
                    'method': 'initialize',
                    'params': {
                        'processId': None,
                        'rootUri': None,
                        'capabilities': {},
                    },
                }
            )
            + frame({'jsonrpc': '2.0', 'method': 'initialized', 'params': {}})
            + frame({'jsonrpc': '2.0', 'id': 2, 'method': 'shutdown'})
            + frame({'jsonrpc': '2.0', 'method': 'exit'})
        )
    with open(script, 'rb') as fin, open(out, 'wb') as fout:
        p = run(fin, fout)
    no_traceback('(b)', p)
    assert p.returncode == 0, f'(b) rc={p.returncode}: {p.stderr!r}'
    with open(out, 'rb') as f:
        data = f.read()
    # The script cannot wait for initialize's reply, so 'exit' may come
    # first; the shutdown reply shows the file stdout path works
    assert data.startswith(b'Content-Length: '), f'(b) stdout: {data!r}'
    assert b'"id": 2' in data, f'(b) no shutdown reply: {data!r}'
print('(b) file stdin/stdout: scripted session rc=0')
