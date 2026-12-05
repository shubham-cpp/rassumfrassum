#!/usr/bin/env python
"""Harness self-test: messages skipped by read_* are kept, not dropped."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

HOVER = {
    'textDocument': {'uri': 'file:///tmp/inbox.py'},
    'position': {'line': 0, 'character': 0},
}


class MemWriter:
    """Stands in for an asyncio.StreamWriter."""

    def __init__(self):
        self.data = b''

    def write(self, b):
        self.data += b

    async def drain(self):
        pass


async def hover(client: LspTestEndpoint) -> None:
    req_id = await client.request('textDocument/hover', HOVER)
    await client.read_response(req_id)


async def expect_assertion(coro) -> None:
    try:
        await coro
    except AssertionError:
        return
    raise AssertionError('expected an AssertionError')


async def unit_checks() -> None:
    # send_raw writes exactly the object, framed
    mem = MemWriter()
    ep = LspTestEndpoint(reader=asyncio.StreamReader(), writer=mem, name='mem')  # type: ignore[arg-type]
    await ep.send_raw({'jsonrpc': '2.0', 'method': 'shutdown'})
    body = b'{"jsonrpc": "2.0", "method": "shutdown"}'
    assert mem.data == b'Content-Length: %d\r\n\r\n' % len(body) + body, (
        mem.data
    )

    # wait_eof: returns on EOF, raises on a message or a timeout
    r = asyncio.StreamReader()
    r.feed_eof()
    await LspTestEndpoint(reader=r, writer=mem, name='eof').wait_eof(1)  # type: ignore[arg-type]
    r = asyncio.StreamReader()
    r.feed_data(b'Content-Length: %d\r\n\r\n' % len(body) + body)
    await expect_assertion(
        LspTestEndpoint(reader=r, writer=mem, name='msg').wait_eof(1)
    )  # type: ignore[arg-type]
    try:
        await LspTestEndpoint(
            reader=asyncio.StreamReader(), writer=mem, name='t'
        ).wait_eof(0.1)  # type: ignore[arg-type]
    except asyncio.TimeoutError:  # noqa: UP041 (distinct from TimeoutError on 3.10)
        pass
    else:
        raise AssertionError('wait_eof should time out')


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()

    # 1. A notification skipped by read_response is still readable
    await hover(client)
    params = await client.read_notification('custom/early')
    assert params == {'n': 1}, params

    # 2. A non-empty inbox counts as a pending message; read_message pops it
    await hover(client)
    await expect_assertion(client.assert_no_message_pending(0.1))
    msg = await client.read_message()
    assert msg.get('method') == 'custom/early' and msg['params'] == {'n': 2}, (
        msg
    )

    # 3. drain_inbox empties the inbox
    await hover(client)
    drained = client.drain_inbox()
    assert [m.get('method') for m in drained] == ['custom/early'], drained
    await client.assert_no_message_pending(0.1)

    await unit_checks()
    log('client', 'inbox checks passed')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
