#!/usr/bin/env python
"""The publish for a.py holds s1's diagnostic only and comes well
before the aggregation timer: s2 was never given a.py (SPEC-doc-filters
§5, SC 4)."""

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
    p, took = await next_publish(client, A)
    assert sources(p) == ['s1'], p
    assert took < bound_s(), (took, bound_s())
    await change(client, 'a.py', 2)
    p, took = await next_publish(client, A)
    assert sources(p) == ['s1'] and 'v=2' in p['diagnostics'][0]['message'], p
    assert took < bound_s(), (took, bound_s())
    await shutdown(client)
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
