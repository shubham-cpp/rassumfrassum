"""launch_servers in a live loop: a spawn failure ends the servers
already started before LaunchFailed propagates.

(The CLI cannot show this: asyncio.run's teardown kills leftover
children anyway.)  Usage: check.py BAD_INTERP, an executable file whose
interpreter is missing."""

import asyncio
import sys

from rassumfrassum.rassum import InferiorProcess, launch_servers
from rassumfrassum.serverspec import LaunchFailed, ServerSpec


async def main(bad: str) -> None:
    started: list[InferiorProcess] = []
    specs = [
        ServerSpec(label='s1', cmd=('sleep', '600')),
        ServerSpec(label='bad-interp', cmd=(bad,)),
    ]
    try:
        await launch_servers(specs, started.append)
    except LaunchFailed as e:
        assert [err.reason for err in e.errors] == ['os-error'], e
    else:
        raise AssertionError('no LaunchFailed')
    assert [p.server.label for p in started] == ['s1'], started
    rc = started[0].process.returncode
    assert rc is not None, 's1 still running after LaunchFailed'
    print(f'check: s1 ended (rc={rc}) before LaunchFailed')


asyncio.run(main(sys.argv[1]))
