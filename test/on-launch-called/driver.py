"""on_launch gets each launched server once, in launch order, and each
is running while the session is (SPEC-check-command Assumption 4)."""

import asyncio
import os
import sys

from test2 import in_process_client, pid_alive

from rassumfrassum.frassum import LspLogic
from rassumfrassum.main import build_parser
from rassumfrassum.rassum import run_multiplexer
from rassumfrassum.serverspec import ServerSpec

here = os.path.dirname(os.path.abspath(__file__))
server = os.path.join(here, '..', 'multiplexer-in-process', 'server.py')


async def session() -> list[str]:
    client, client_reader, client_writer = in_process_client()
    rec = []
    specs = [
        ServerSpec(label=label, cmd=(sys.executable, server))
        for label in ('s1', 's2')
    ]
    rass = asyncio.create_task(
        run_multiplexer(
            specs,
            LspLogic,
            opts=build_parser().parse_args([]),
            client_reader=client_reader,
            client_writer=client_writer,
            on_launch=rec.append,
        )
    )
    await client.initialize()
    failures = []
    names = [p.name for p in rec]
    if names != ['s1', 's2']:
        failures.append(f'on_launch got {names}, want [s1, s2]')
    for p in rec:
        if not pid_alive(p.process.pid):
            failures.append(f'{p.name} (pid {p.process.pid}) not running')
    req_id = await client.request('shutdown')
    await client.read_response(req_id)
    await client.notify('exit', {})
    rc = await asyncio.wait_for(rass, 20)
    if rc != 0:
        failures.append(f'rc={rc}, want 0')
    return failures


failures = asyncio.run(asyncio.wait_for(session(), 30))
for f in failures:
    print(f'FAIL: {f}', file=sys.stderr)
sys.exit(1 if failures else 0)
