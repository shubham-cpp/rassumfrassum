#!/usr/bin/env python3
"""Drive rass with the printy.py preset and parse its stdout strictly:
every byte must be LSP framing (no stray preset output)."""

import json
import os
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
TIMEOUT = 30 * float(os.environ.get('TIMEOUT_SCALE', '1') or 1)


def frame(msg) -> bytes:
    body = json.dumps(msg).encode()
    return b'Content-Length: %d\r\n\r\n' % len(body) + body


def read_strict(out):
    """The next message, or None at EOF.  Fail on anything not framing."""
    length = None
    first = True
    while True:
        line = out.readline()
        if not line:
            assert first, 'EOF inside a header'
            return None
        first = False
        if line == b'\r\n':
            break
        name, sep, value = line.partition(b': ')
        assert sep and line.endswith(b'\r\n'), f'not a header line: {line!r}'
        if name.lower() == b'content-length':
            length = int(value)
    assert length is not None, 'no Content-Length'
    return json.loads(out.read(length))


def main() -> None:
    p = subprocess.Popen(
        [
            sys.executable,
            '-m',
            'rassumfrassum',
            os.path.join(HERE, 'printy.py'),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    assert p.stdin and p.stdout
    # A hang (say, the protocol went to stderr) is a failure, not a stall
    watchdog = threading.Timer(TIMEOUT, p.kill)
    watchdog.daemon = True
    watchdog.start()

    def send(msg) -> None:
        p.stdin.write(frame(msg))
        p.stdin.flush()

    def reply(req_id: int):
        while True:
            msg = read_strict(p.stdout)
            assert msg is not None, f'EOF before reply {req_id}'
            if msg.get('id') == req_id and 'method' not in msg:
                return msg

    init = {'processId': None, 'rootUri': None, 'capabilities': {}}
    send({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': init})
    assert 'result' in reply(1)
    send({'jsonrpc': '2.0', 'method': 'initialized', 'params': {}})
    pos = {
        'textDocument': {'uri': 'file:///tmp/p.py'},
        'position': {'line': 0, 'character': 0},
    }
    send(
        {
            'jsonrpc': '2.0',
            'id': 2,
            'method': 'textDocument/hover',
            'params': pos,
        }
    )
    assert 'result' in reply(2)
    send({'jsonrpc': '2.0', 'id': 3, 'method': 'shutdown'})
    reply(3)
    send({'jsonrpc': '2.0', 'method': 'exit'})
    while read_strict(p.stdout) is not None:
        pass
    rc = p.wait(timeout=TIMEOUT)
    watchdog.cancel()
    assert rc == 0, f'rass rc={rc}'
    print('check: every stdout byte was framing')


if __name__ == '__main__':
    main()
