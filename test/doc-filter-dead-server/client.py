#!/usr/bin/env python
"""After s2 dies, a didChange on a.py publishes s1's diagnostic only,
before the timer: dead servers and s3 (typescript) are not awaited
(SPEC-doc-filters §5, SC 4).  c.rb, handled by no server, never gets an
empty publish."""

import asyncio
import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "doc-filter-routing"
    ),
)
from dfkit import (
    bound_s,
    change,
    finish,
    next_publish,
    notify_doc,
    open_doc,
    shutdown,
    uri,
)

from rassumfrassum.test2 import LspTestEndpoint

A = uri("a.py")


def sources(p):
    return sorted(d["source"] for d in p["diagnostics"])


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client, 'a.py', 'python')
    await open_doc(client, 'c.rb', 'ruby')  # no server: nothing to publish
    p, took = await next_publish(client, A)
    assert sources(p) == ['s1', 's2'], p
    assert took < bound_s(), (took, bound_s())
    await notify_doc(client, 'textDocument/didSave', 'a.py')
    # s2's death republishes a.py without it
    p, _ = await next_publish(client, A, lambda p: sources(p) == ['s1'])
    await change(client, 'a.py', 2)
    p, took = await next_publish(
        client, A, lambda p: 'v=2' in str(p['diagnostics'])
    )
    assert sources(p) == ['s1'], p
    assert took < bound_s(), (took, bound_s())
    assert uri('c.rb') not in client.published, client.published
    await shutdown(client)
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
