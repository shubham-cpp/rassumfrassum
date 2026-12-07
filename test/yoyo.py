#!/usr/bin/env python
"""
Cross-platform relay for rassumfrassum tests.
Connects a client script to rassumfrassum, relaying stdio between them.
(A mkfifo shell pipeline is simpler, but macOS's kqueue mishandles
FIFOs, breaking asyncio's pipe transports.)

Usage: yoyo.py [--expect-rass-rc N] <client_script> [client_args...] --rass-- [rass_args...]

Exit status: rass's, else the client's (like a pipeline with pipefail).
With --expect-rass-rc N: 0 if the client exited 0 and rass exited N,
else 1.

Example:
  yoyo.py ./client.py --rass-- -- python ./server.py --name s1 -- python ./server.py --name s2
  yoyo.py ./client.py --rass-- python
"""

import asyncio
import os
import sys
from pathlib import Path


async def relay_stream(reader, writer, name):
    """Relay data from reader to writer.

    After a write error, keep reading (and discarding) until EOF, so the
    writing side never blocks on a full pipe.
    """
    broken = False
    try:
        while True:
            data = await reader.read(4096)
            if not data:
                break
            if broken:
                continue
            try:
                writer.write(data)
                await writer.drain()
            except OSError as e:  # e.g. ConnectionResetError, BrokenPipeError
                broken = True
                print(
                    f"[yoyo.py][{name}] Relay error: {e}; discarding the rest",
                    file=sys.stderr,
                    flush=True,
                )
    except Exception as e:  # noqa: BLE001 (report any relay failure)
        print(
            f"[yoyo.py][{name}] Relay error: {e}", file=sys.stderr, flush=True
        )
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:  # noqa: BLE001, S110 (peer already gone)
            pass


async def run_relay(script, client_args, rass_args, env, expect_rass_rc=None):
    """Run SCRIPT as the client, wired to rass; return the exit status."""
    pipes = {
        'stdin': asyncio.subprocess.PIPE,
        'stdout': asyncio.subprocess.PIPE,
        'stderr': None,  # passes through
        'env': env,
    }
    client = await asyncio.create_subprocess_exec(
        sys.executable, str(script), *client_args, **pipes
    )
    rass = await asyncio.create_subprocess_exec(
        os.environ.get("PYTHON", sys.executable),
        "-m",
        "rassumfrassum",
        *rass_args,
        **pipes,
    )

    await asyncio.gather(
        relay_stream(client.stdout, rass.stdin, "client→rass"),
        relay_stream(rass.stdout, client.stdin, "rass→client"),
    )
    crc = await client.wait()
    rrc = await rass.wait()

    print(f"[yoyo.py] client rc={crc} rass rc={rrc}", file=sys.stderr)
    if expect_rass_rc is not None:
        if crc == 0 and rrc == expect_rass_rc:
            return 0
        print(
            f"[yoyo.py] FAIL: wanted client rc=0 rass rc={expect_rass_rc}",
            file=sys.stderr,
        )
        return 1
    # Like a shell pipeline with pipefail: rass's status, else client's
    return rrc or crc


def main(argv):
    expect_rass_rc = None
    if len(argv) > 1 and argv[0] == '--expect-rass-rc':
        expect_rass_rc = int(argv[1])
        argv = argv[2:]

    if len(argv) < 2 or '--rass--' not in argv:
        print(
            "Usage: yoyo.py [--expect-rass-rc N] <client_script> [client_args...]"
            " --rass-- [rass_args...]",
            file=sys.stderr,
        )
        return 1
    rass_idx = argv.index('--rass--')
    script = Path(argv[0]).resolve()

    # As test/env.sh: PYTHONPATH has src (this tree's rassumfrassum) and
    # test (the test2 harness module)
    test_dir = Path(__file__).resolve().parent
    src_dir = test_dir.parent / "src"

    env = os.environ.copy()
    # As test/env.sh: no developer's global rass.toml (SPEC-global-config §1)
    env['RASS_CONFIG'] = ''
    env['PYTHONPATH'] = os.pathsep.join(
        [str(src_dir), str(test_dir)]
        + ([env['PYTHONPATH']] if env.get('PYTHONPATH') else [])
    )

    return asyncio.run(
        run_relay(
            script, argv[1:rass_idx], argv[rass_idx + 1 :], env, expect_rass_rc
        )
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
