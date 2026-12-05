#!/usr/bin/env python
"""Drive rass as a child process, so the caller knows its pid.

Usage: driver.py [FLAGS] -- RASS_ARGS...

Spawns "$PYTHON -m rassumfrassum RASS_ARGS" (sys.executable) with pipes,
sends 'initialize' and waits for the reply, runs --run, then does the
--after-init action.  Prints 'rass-pid N' at spawn and 'rass-rc N' (the
raw returncode: negative for a signal) at the end.  Exits 0 unless the
driver itself failed (no initialize reply, --run failed, timeout).

Flags:
  --after-init exit|term|kill|hold
        exit: shutdown, then exit (default).  term/kill: send SIGTERM or
        SIGKILL to rass.  hold: wait for rass to exit by itself.
  --stderr FILE   rass's stderr goes to FILE (default: inherited)
  --run CMD       shell command run after initialize, with RASS_PID set;
                  a non-zero exit fails the driver (rass is killed)
  --timeout S     overall bound in seconds (default 30 * TIMEOUT_SCALE)
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import threading


def write_msg(stdin, msg) -> None:
    body = json.dumps(msg).encode()
    stdin.write(b'Content-Length: %d\r\n\r\n' % len(body) + body)
    stdin.flush()


def read_msg(stdout):
    """The next message from STDOUT, or None at EOF."""
    length = None
    while True:
        line = stdout.readline()
        if not line:
            return None
        line = line.strip()
        if not line:
            break
        name, _, value = line.decode('ascii').partition(':')
        if name.lower() == 'content-length':
            length = int(value)
    if length is None:
        raise ValueError('message without Content-Length')
    return json.loads(stdout.read(length))


def read_response(proc, req_id):
    """Read until the response to REQ_ID; answer rass's requests with null."""
    while True:
        msg = read_msg(proc.stdout)
        if msg is None:
            return None
        if 'method' in msg:
            if 'id' in msg:
                write_msg(
                    proc.stdin,
                    {'jsonrpc': '2.0', 'id': msg['id'], 'result': None},
                )
            continue
        if msg.get('id') == req_id:
            return msg


def main() -> int:
    parser = argparse.ArgumentParser(usage=__doc__)
    parser.add_argument(
        '--after-init', choices=('exit', 'term', 'kill', 'hold'), default='exit'
    )
    parser.add_argument('--stderr', metavar='FILE')
    parser.add_argument('--run', metavar='CMD')
    scale = float(os.environ.get('TIMEOUT_SCALE', '1') or 1)
    parser.add_argument('--timeout', type=float, default=30 * scale)
    parser.add_argument('rass_args', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    rass_args = args.rass_args
    if rass_args[:1] == ['--']:
        rass_args = rass_args[1:]

    err = open(args.stderr, 'wb') if args.stderr else None  # noqa: SIM115
    proc = subprocess.Popen(
        [sys.executable, '-m', 'rassumfrassum', *rass_args],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=err,
    )
    print(f'rass-pid {proc.pid}', flush=True)
    assert proc.stdin is not None and proc.stdout is not None

    failed: list[str] = []

    def on_timeout() -> None:
        failed.append(f'timeout after {args.timeout}s')
        proc.kill()

    timer = threading.Timer(args.timeout, on_timeout)
    timer.daemon = True
    timer.start()
    try:
        write_msg(
            proc.stdin,
            {
                'jsonrpc': '2.0',
                'id': 1,
                'method': 'initialize',
                'params': {
                    'processId': None,
                    'rootUri': None,
                    'capabilities': {},
                },
            },
        )
        if read_response(proc, 1) is None:
            failed.append('no initialize reply')
        else:
            write_msg(
                proc.stdin,
                {'jsonrpc': '2.0', 'method': 'initialized', 'params': {}},
            )
            if args.run is not None:
                env = dict(os.environ, RASS_PID=str(proc.pid))
                rc = subprocess.call(args.run, shell=True, env=env)
                if rc != 0:
                    failed.append(f'--run exited {rc}')
                    proc.kill()
        if not failed:
            if args.after_init == 'exit':
                write_msg(
                    proc.stdin,
                    {'jsonrpc': '2.0', 'id': 2, 'method': 'shutdown'},
                )
                read_response(proc, 2)
                write_msg(proc.stdin, {'jsonrpc': '2.0', 'method': 'exit'})
                proc.stdin.close()
            elif args.after_init == 'term':
                proc.send_signal(signal.SIGTERM)
            elif args.after_init == 'kill':
                proc.kill()
        # Keep reading so rass never blocks on a full stdout pipe
        while read_msg(proc.stdout) is not None:
            pass
        rc = proc.wait()
    except (BrokenPipeError, ValueError) as e:
        failed.append(f'{type(e).__name__}: {e}')
        proc.kill()
        rc = proc.wait()
    finally:
        timer.cancel()
        if err is not None:
            err.close()
    print(f'rass-rc {rc}', flush=True)
    for f in failed:
        print(f'driver: {f}', file=sys.stderr)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
