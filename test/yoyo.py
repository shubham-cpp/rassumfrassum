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


async def run_relay(client_args, rass_args, env, expect_rass_rc=None):
    """Run the relay with proper cleanup."""
    # Start client
    client = await asyncio.create_subprocess_exec(
        sys.executable,
        str(script),
        *client_args,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=None,  # Let client stderr pass through
        env=env,
    )

    # Start rassumfrassum with provided arguments
    rass = await asyncio.create_subprocess_exec(
        os.environ.get("PYTHON", sys.executable),
        "-m",
        "rassumfrassum",
        *rass_args,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=None,  # Let rassumfrassum stderr pass through
        env=env,
    )

    # Create relay tasks for bidirectional communication
    await asyncio.gather(
        relay_stream(client.stdout, rass.stdin, "client→rass"),
        relay_stream(rass.stdout, client.stdin, "rass→client"),
    )
    await client.wait()
    await rass.wait()

    crc = client.returncode
    rrc = rass.returncode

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


if __name__ == "__main__":
    expect_rass_rc = None
    if len(sys.argv) > 2 and sys.argv[1] == '--expect-rass-rc':
        expect_rass_rc = int(sys.argv[2])
        del sys.argv[1:3]

    if len(sys.argv) < 4:
        print(
            "Usage: yoyo.py [--expect-rass-rc N] <client_script> [client_args...]"
            " --rass-- [rass_args...]",
            file=sys.stderr,
        )
        sys.exit(1)

    script = Path(sys.argv[1]).resolve()

    # Find --rass-- separator
    try:
        rass_idx = sys.argv.index('--rass--')
    except ValueError:
        print("Error: Missing --rass-- separator", file=sys.stderr)
        sys.exit(1)

    client_args = sys.argv[
        2:rass_idx
    ]  # Args between client_script and --rass--
    rass_args = sys.argv[rass_idx + 1 :]  # Args after --rass--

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

    exit_code = asyncio.run(
        run_relay(client_args, rass_args, env, expect_rass_rc)
    )
    sys.exit(exit_code)
