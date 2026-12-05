#!/usr/bin/env python3
"""
Test client for $/cancelRequest handling.
Verifies that a cancelled request gets exactly one reply, -32800
from rass, that the servers' late responses don't reach the client,
and that the cancel notification is properly forwarded to servers.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    """Test that $/cancelRequest properly cancels requests."""

    client = await LspTestEndpoint.create()

    # Initialize
    response = await client.initialize()
    log(
        "client",
        f"Got initialize response: {response.get('result', {}).get('serverInfo', {})}",
    )

    # Send a completion request that will be delayed by the servers
    log("client", "Sending slow completion request...")
    req_id = await client.request(
        'textDocument/completion',
        {
            'textDocument': {'uri': 'file:///tmp/test.py'},
            'position': {'line': 0, 'character': 0},
        },
    )

    # Give rass time to forward the request to servers before cancelling
    await asyncio.sleep(0.1)

    # Now cancel it
    log("client", f"Sending $/cancelRequest for request {req_id}")
    await client.notify('$/cancelRequest', {'id': req_id})

    # Read the next three messages, in any order: one -32800 reply
    # to the cancelled request (rass answers it, see U2) and a
    # $/yeahGotIt from each server.  read_message() catches any
    # other message that might slip through from rass.
    servers = set()
    replies = []
    for _ in range(3):
        msg = await client.read_message(timeout_sec=1.0)
        if msg.get('method') == '$/yeahGotIt':
            server = msg['params'].get('server')
            log("client", f"Got $/yeahGotIt from {server}")
            servers.add(server)
        else:
            assert msg.get('id') == req_id, f"Unexpected message: {msg}"
            log("client", f"Got reply to cancelled request: {msg}")
            replies.append(msg)

    # Verify we got one from each server
    assert servers == {'s1', 's2'}, (
        f"Expected notifications from s1 and s2, got {servers}"
    )
    assert len(replies) == 1, f"Expected one reply, got {replies}"
    assert replies[0].get('error', {}).get('code') == -32800, replies[0]

    # Now try to read another message - should timeout
    # The servers will actually respond to the completion (they're allowed to even
    # after receiving $/cancelRequest), but rass should block those responses
    log("client", "Waiting to ensure cancelled response doesn't arrive...")
    try:
        msg = await client.read_message(timeout_sec=2.5)
        # If we get here, we got a message when we shouldn't have
        raise AssertionError(
            f"Expected no response to cancelled request, but got: {msg}"
        )
    except asyncio.TimeoutError:
        # This is what we expect - no message arrived
        log("client", "Cancelled request response was correctly blocked!")

    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
