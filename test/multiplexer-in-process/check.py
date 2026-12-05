"""run_multiplexer as a library: in-memory client streams, a toy server.

Nothing may touch the process's real stdin or stdout; run.sh checks
stdout stays empty while stdin is an open pipe that never delivers."""

import asyncio
import os
import sys

from rassumfrassum.frassum import LspLogic
from rassumfrassum.main import build_parser
from rassumfrassum.rassum import death_of, run_multiplexer
from rassumfrassum.serverspec import ServerCrashed, ServerSpec
from rassumfrassum.test2 import LspTestEndpoint

here = os.path.dirname(os.path.abspath(__file__))


class PipeWriter:
    """A StreamWriter look-alike that feeds a StreamReader."""

    def __init__(self, sink: asyncio.StreamReader):
        self.sink = sink
        self.closed = False

    def write(self, data: bytes) -> None:
        if not self.closed:
            self.sink.feed_data(data)

    async def drain(self) -> None:
        await asyncio.sleep(0)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.sink.feed_eof()

    def is_closing(self) -> bool:
        return self.closed

    async def wait_closed(self) -> None:
        return None


async def session(server_args: list[str]) -> tuple[int, dict, list]:
    to_rass = asyncio.StreamReader()  # rass's client_reader
    from_rass = asyncio.StreamReader()  # what rass writes to its client
    client = LspTestEndpoint(
        reader=from_rass,
        writer=PipeWriter(to_rass),  # pyright: ignore[reportArgumentType]
        name='client',
    )
    opts = build_parser().parse_args([])
    launched = []
    spec = ServerSpec(
        label='toy',
        cmd=(sys.executable, os.path.join(here, 'server.py'), *server_args),
    )
    rass = asyncio.create_task(
        run_multiplexer(
            [spec],
            LspLogic,
            opts=opts,
            client_reader=to_rass,
            client_writer=PipeWriter(from_rass),
            on_launch=launched.append,
        )
    )
    init = await client.initialize()
    if server_args:
        # The server crashes on 'initialized': rass must raise, not exit
        return await asyncio.wait_for(rass, 20), init, launched
    req_id = await client.request('shutdown')
    await client.read_response(req_id)
    await client.notify('exit', {})
    rc = await asyncio.wait_for(rass, 20)
    return rc, init, launched


failures = []
try:
    rc, init, launched = asyncio.run(asyncio.wait_for(session([]), 30))
    if rc != 0:
        failures.append(f'clean session: rc={rc}, want 0')
    if 'capabilities' not in init.get('result', {}):
        failures.append(f'initialize result: {init!r}')
    if [p.name for p in launched] != ['toy']:
        failures.append(f'on_launch got {launched!r}, want the toy process')
    elif launched[0].process.returncode is None:
        failures.append('the toy server is still running after exit')
except Exception as e:  # noqa: BLE001 (report any failure)
    failures.append(f'clean session raised {type(e).__name__}: {e}')

# Crash part: the only (primary) server dies on 'initialized'
try:
    rc, _, launched = asyncio.run(
        asyncio.wait_for(session(['--crash-on', 'initialized']), 30)
    )
    failures.append(f'crash: run_multiplexer returned {rc}, want ServerCrashed')
except ServerCrashed as e:
    if (e.label, e.returncode) != ('toy', 3):
        failures.append(
            f'crash: got {(e.label, e.returncode)!r}, want (toy, 3)'
        )
except SystemExit as e:
    failures.append(f'crash: SystemExit({e.code}) instead of ServerCrashed')
except Exception as e:  # noqa: BLE001 (report any failure)
    failures.append(f'crash raised {type(e).__name__}: {e}')


# Unit: EOF on stdout while the process keeps running gives returncode None
async def eof_but_alive():
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        '-c',
        'import os, time; os.close(1); time.sleep(10)',
        stdout=asyncio.subprocess.PIPE,
    )
    try:
        assert proc.stdout is not None
        await proc.stdout.read()  # EOF
        return await death_of('alive', proc)
    finally:
        proc.kill()
        await proc.wait()


try:
    err = asyncio.run(eof_but_alive())
    if (err.label, err.returncode) != ('alive', None):
        failures.append(f'eof-but-alive: {(err.label, err.returncode)!r}')
    if str(err) != "server 'alive' exited":
        failures.append(f'eof-but-alive text: {str(err)!r}')
except Exception as e:  # noqa: BLE001 (report any failure)
    failures.append(f'eof-but-alive raised {type(e).__name__}: {e}')

for f in failures:
    print(f'FAIL: {f}', file=sys.stderr)
if failures:
    sys.exit(1)
print('multiplexer-in-process: ok', file=sys.stderr)
