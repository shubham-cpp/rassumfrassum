"""run_multiplexer in process; after it returns, check each Server's
shutdown_ms.  s1 answers 'shutdown'; s2 never does."""

import asyncio
import os
import sys

from rassumfrassum.frassum import LspLogic
from rassumfrassum.main import build_parser
from rassumfrassum.rassum import run_multiplexer
from rassumfrassum.serverspec import ServerSpec
from rassumfrassum.test2 import LspTestEndpoint

here = os.path.dirname(os.path.abspath(__file__))
logic_seen: LspLogic | None = None


class RecordingLogic(LspLogic):
    def __init__(self, *args, **kwargs):
        global logic_seen
        super().__init__(*args, **kwargs)
        logic_seen = self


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


def spec(label: str, *extra: str) -> ServerSpec:
    server = os.path.join(here, 'server.py')
    return ServerSpec(
        label=label, cmd=(sys.executable, server, '--name', label, *extra)
    )


async def session() -> tuple[int, dict]:
    to_rass = asyncio.StreamReader()
    from_rass = asyncio.StreamReader()
    client = LspTestEndpoint(
        reader=from_rass,
        writer=PipeWriter(to_rass),  # pyright: ignore[reportArgumentType]
        name='client',
    )
    rass = asyncio.create_task(
        run_multiplexer(
            [spec('s1'), spec('s2', '--never-answer-shutdown')],
            RecordingLogic,
            opts=build_parser().parse_args([]),
            client_reader=to_rass,
            client_writer=PipeWriter(from_rass),
        )
    )
    await client.initialize()
    req_id = await client.request('shutdown')
    reply = await client.read_response(req_id)
    await client.notify('exit', {})
    return await asyncio.wait_for(rass, 20), reply


failures = []
try:
    rc, reply = asyncio.run(asyncio.wait_for(session(), 30))
    if rc != 0:
        failures.append(f'rc={rc}, want 0')
    if reply.get('result', 'missing') is not None:
        failures.append(f'shutdown reply: {reply!r}, want result null')
except Exception as e:  # noqa: BLE001 (report any failure)
    failures.append(f'session raised {type(e).__name__}: {e}')

if logic_seen is None:
    failures.append('the logic class was never constructed')
else:
    got = {s.spec.label: s.shutdown_ms for s in logic_seen.servers.values()}
    s1, s2 = got.get('s1', 'missing'), got.get('s2', 'missing')
    if not (isinstance(s1, float) and s1 >= 0):
        failures.append(f's1 shutdown_ms={s1!r}, want a float >= 0')
    if s2 is not None:
        failures.append(f's2 shutdown_ms={s2!r}, want None')

for f in failures:
    print(f'FAIL: {f}', file=sys.stderr)
if failures:
    sys.exit(1)
print('shutdown-ms-reported: ok', file=sys.stderr)
