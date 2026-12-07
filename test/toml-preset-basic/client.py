#!/usr/bin/env python
"""A session through a TOML preset: both servers answer."""

from test2 import LspTestEndpoint, at, log, run_client


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    name = init['result']['serverInfo']['name']
    assert name == 's1+s2', name
    await client.did_open('file:///tmp/a.py', 'x = 1\n')
    reply = await client.ask('textDocument/hover', at('file:///tmp/a.py'))
    text = str(reply['result'])
    assert 'from s1' in text and 'from s2' in text, reply
    log('client', f'hover merged: {text}')
    await client.byebye()


run_client(main)
