"""Unit tests for rass check's pure helpers."""

from rassumfrassum.check import parse_shebang, parse_show_environment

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

ENV_CASES = [
    ('A=1\nB=two words\n', {'A': '1', 'B': 'two words'}),
    ('PATH=/a:/b\n', {'PATH': '/a:/b'}),
    ('EMPTY=\n', {'EMPTY': ''}),
    ('EQ=a=b\n', {'EQ': 'a=b'}),
    ("NL=$'line1\\nline2'\n", {'NL': 'line1\nline2'}),
    ("Q=$'it\\'s \\\\ \\t'\n", {'Q': "it's \\ \t"}),
    ("HEX=$'\\x41\\033'\n", {'HEX': 'A\x1b'}),
    ("U=$'caf\\303\\251'\n", {'U': 'caf\u00e9'}),
    ('U8=caf\u00e9\n', {'U8': 'caf\u00e9'}),
    ('\nnot a line\n=orphan\nX=1\r\n', {'X': '1'}),
]

for text, want in ENV_CASES:
    got = parse_show_environment(text)
    assert got == want, (text, got, want)
print(f'parse_show_environment: {len(ENV_CASES)} cases ok')
