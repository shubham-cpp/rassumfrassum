"""Unit tests for rass check's pure helpers."""

from rassumfrassum.check import parse_shebang

ELF = b'\x7fELF\x02\x01\x01\x00' + bytes(64)
MACHO = b'\xcf\xfa\xed\xfe' + bytes(64)

CASES = [
    (b'#!/usr/bin/env node\nconsole.log(1)\n', ('node', True)),
    (b'#!/usr/bin/env -S node --x\n', ('node', True)),
    (b'#!/usr/bin/env A=1 node\n', ('node', True)),
    (b'#!/usr/bin/env -u HOME A=1 -S node\n', ('node', True)),
    (b'#!/usr/bin/python3 -u\n', ('/usr/bin/python3', False)),
    (b'#! /bin/sh\n', ('/bin/sh', False)),
    (b'#!/usr/bin/env node\r\nx\r\n', ('node', True)),
    (b'#!/bin/sh\r\n', ('/bin/sh', False)),
    (b'#!/usr/bin/env\n', None),
    (b'#!\n', None),
    (ELF, None),
    (MACHO, None),
    (b'console.log(1)\n', None),
    (b'', None),
    # Only the first 256 bytes count: a longer line is cut there
    (b'#!/usr/bin/env ' + b'x' * 300 + b'\n', ('x' * 241, True)),
]

for head, want in CASES:
    got = parse_shebang(head)
    assert got == want, (head[:40], got, want)
print(f'parse_shebang: {len(CASES)} cases ok')
