"""Unit tests for rass check's pure helpers."""

import argparse
import asyncio
import json
import os
import tempfile

from rassumfrassum.check import (
    FILE_MAX_BYTES,
    KATE_SHUTDOWN,
    Recorder,
    Report,
    Session,
    UsageError,
    _new_record,
    answer_kind,
    config_section,
    file_skip_reason,
    hover_position,
    human_report,
    language_id,
    load_settings,
    parse_args,
    parse_shebang,
    parse_show_environment,
    routes_section_wanted,
    same_install,
)
from rassumfrassum.checkschema import validate_report
from rassumfrassum.frassum import LspLogic
from rassumfrassum.serverspec import ServerSpec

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

LANG_CASES = [
    ('a.py', 'python'),
    ('a.pyi', 'python'),
    ('src/A.TS', 'typescript'),
    ('a.tsx', 'typescriptreact'),
    ('a.js', 'javascript'),
    ('a.jsx', 'javascriptreact'),
    ('a.vue', 'vue'),
    ('a.css', 'css'),
    ('a.scss', 'scss'),
    ('a.less', 'less'),
    ('a.html', 'html'),
    ('a.json', 'json'),
    ('a.md', 'markdown'),
    ('a.rs', 'rust'),
    ('a.go', 'go'),
    ('a.lua', 'lua'),
    ('a.sh', 'shellscript'),
    ('a.toml', 'toml'),
    ('a.yaml', 'yaml'),
    ('a.yml', 'yaml'),
    ('a.c', 'c'),
    ('a.cpp', 'cpp'),
    ('a.nix', 'nix'),
    ('Makefile', 'plaintext'),
    ('a.unknown', 'plaintext'),
]
for path, want in LANG_CASES:
    assert language_id(path) == want, (path, language_id(path), want)
print(f'language_id: {len(LANG_CASES)} cases ok')

POS_CASES = [
    ('x = 1\n', (1, 1)),
    ('\n\n  foo()\n', (3, 3)),
    ('# c\n// c\n-- c\n; c\nbar\n', (5, 1)),
    ('/* a\n * b\n */\nbaz\n', (4, 1)),
    ('/* one line */\nqux\n', (2, 1)),
    (
        '#!/usr/bin/env python\n"""Doc."""\nimport os\nfrom a import b\n\nVALUE = 1\n',
        (6, 1),
    ),
    ('"""Doc\n\nmore words\n"""\nimport os\nclass Foo:\n', (6, 7)),
    ("'''one'''\nx\n", (2, 1)),
    ('import os\nfrom x import y\n\ndef main():\n    pass\n', (4, 5)),
    ('use std::io;\npub fn run() {}\n', (2, 8)),
    (
        "const x = require('x');\nimport y from 'y';\nexport const z = 1;\n",
        (3, 14),
    ),
    ('@import "a.css";\n.box { color: red; }\n', (2, 2)),
    ('#include <stdio.h>\nint main() {}\n', (2, 1)),
    ('def\n', None),
    ('  \u00e9t\u00e9 = 1\n', (1, 3)),
    ('1 + 2\n', None),
    ('', None),
    ('# only\n# comments\n', None),
]
for text, want in POS_CASES:
    got = hover_position(text)
    assert got == want, (text, got, want)
print(f'hover_position: {len(POS_CASES)} cases ok')

SKIP_CASES = [
    (b'x = 1\n', None),
    (b'', None),
    ('caf\u00e9\n'.encode(), None),
    (b'caf\xe9\n', 'not UTF-8'),
    (b'x' * FILE_MAX_BYTES, None),
    (b'x' * (FILE_MAX_BYTES + 1), 'over 1 MiB'),
]
assert FILE_MAX_BYTES == 1 << 20
for data, want in SKIP_CASES:
    got = file_skip_reason(data)
    assert got == want, (data[:20], got, want)
print(f'file_skip_reason: {len(SKIP_CASES)} cases ok')

SETTINGS = {'a': {'b': 7, 'c': None}, 'd': [1, 2], 'e': 'x'}
CONFIG_CASES = [
    (SETTINGS, '', SETTINGS),
    (SETTINGS, None, SETTINGS),
    (SETTINGS, 'a', {'b': 7, 'c': None}),
    (SETTINGS, 'a.b', 7),
    (SETTINGS, 'a.c', None),
    (SETTINGS, 'a.zz', None),
    (SETTINGS, 'a.b.c', None),
    (SETTINGS, 'zz', None),
    (SETTINGS, 'd', [1, 2]),
    (SETTINGS, 'd.0', None),
    (None, '', None),
    (None, 'a.b', None),
]
for settings, section, want in CONFIG_CASES:
    got = config_section(settings, section)
    assert got == want, (section, got, want)
KIND_CASES = [
    (None, ('null', 0)),
    ({'a': 1, 'b': 2}, ('object', 2)),
    ([1], ('array', 1)),
    ('s', ('scalar', 0)),
    (0, ('scalar', 0)),
    (False, ('scalar', 0)),
]
for value, want in KIND_CASES:
    assert answer_kind(value) == want, (value, want)
print(f'config_section: {len(CONFIG_CASES) + len(KIND_CASES)} cases ok')

with tempfile.TemporaryDirectory() as tmp:

    def put(name, text):
        path = os.path.join(tmp, name)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
        return path

    kate = put(
        'kate.json',
        json.dumps(
            {
                'servers': {
                    'python': {'settings': {'p': 1}},
                    'bash': {'settings': {'b': 1}},
                    'css': {'command': ['x']},
                }
            }
        ),
    )
    plain = put('plain.json', json.dumps({'p': 2}))
    LOAD_CASES = [
        ((kate, 'python', []), ({'p': 1}, 'servers.python')),
        ((kate, None, ['x.py']), ({'p': 1}, 'servers.python')),
        ((kate, None, ['x.sh', 'y.py']), ({'b': 1}, 'servers.bash')),
        ((kate, 'css', []), (None, 'servers.css')),
        ((plain, None, ['x.py']), ({'p': 2}, plain)),
    ]
    for args, (want, where) in LOAD_CASES:
        got, src = load_settings(*args)
        assert got == want and where in src, (args, got, src)
    for args in (
        (kate, None, []),  # key not inferable
        (kate, 'rust', []),  # no such block
        (kate, None, ['x.rs']),
        (plain, 'python', []),  # --settings-key, not Kate format
        (put('bad.json', '{'), None, []),
        (put('list.json', '[1]'), None, []),
        (put('empty.json', ''), None, []),
        (os.path.join(tmp, 'missing.json'), None, []),
    ):
        try:
            load_settings(*args)
        except UsageError:
            pass
        else:
            raise AssertionError(args)
print(f'load_settings: {len(LOAD_CASES) + 8} cases ok')

# APPLY_EDIT_REFUSED counts the files of either WorkspaceEdit form
_report = Report(argparse.Namespace())
_rec = Recorder(_report)
_rec.apply_edit('s1', {'edit': {'changes': {'file:///a': [], 'file:///b': []}}})
_rec.apply_edit('s1', {'label': 'Fix', 'edit': {}})
_msgs = [f.message for f in _report.findings]
assert _msgs[0].startswith('workspace/applyEdit for 2 files'), _msgs
assert _msgs[1].startswith('workspace/applyEdit "Fix" for 0 files'), _msgs
print('apply_edit: 2 cases ok')

# The kate profile's shutdown is exactly Kate's (C-11)
assert [json.dumps(m, separators=(',', ':')) for m in KATE_SHUTDOWN] == [
    '{"jsonrpc":"2.0","method":"shutdown"}',
    '{"jsonrpc":"2.0","method":"exit"}',
], KATE_SHUTDOWN
print('kate shutdown: ok')

# same_install: the #! interpreter, or the script, in the python's dir
with tempfile.TemporaryDirectory() as _d:
    _venv = os.path.join(_d, 'venv', 'bin')
    _other = os.path.join(_d, 'other', 'bin')
    os.makedirs(_venv)
    os.makedirs(_other)
    _py = os.path.join(_venv, 'python')
    open(_py, 'w').close()

    def _script(where: str, body: str) -> str:
        path = os.path.join(where, 'rass')
        with open(path, 'w') as f:
            f.write(body)
        return path

    assert same_install(_script(_other, f'#!{_py}\n'), _py)
    assert not same_install(_script(_other, '#!/usr/bin/python3\n'), _py)
    assert not same_install(_script(_other, 'no shebang\n'), _py)
    assert same_install(_script(_venv, 'no shebang\n'), _py)
    _link = os.path.join(_d, 'link')
    os.symlink(_other, _link)
    # Dirs compare resolved, on both sides
    assert same_install(
        _script(_venv, f'#!{_link}/python\n'), os.path.join(_other, 'python')
    )
    assert same_install(
        _script(_other, 'no shebang\n'), os.path.join(_link, 'python')
    )
print('same_install: 6 cases ok')

# validate_report: the rass-check/1 contract (CK-17, CK-18)
_opts = argparse.Namespace(client='generic', root='/r', json=True)
_good = Report(_opts).to_json()
_good['rass']['which_rass'] = None
assert validate_report(_good) == [], validate_report(_good)


def _bad(mutate) -> list[str]:
    doc = json.loads(json.dumps(_good))
    mutate(doc)
    return validate_report(doc)


def _finding(code: str, level: str = 'warn') -> dict:
    return {
        'level': level,
        'code': code,
        'server': 's1',
        'message': 'm',
        'hint': None,
    }


_route = {'family': 'hover', 'route': 's1', 'targets': ['s1']}
_default = {'family': 'hover', 'default': True, 'targets': 'code'}
VALIDATE_CASES = [
    (lambda d: d['findings'].append(_finding('SERVER_LOG_WARN')), None),
    (
        lambda d: d['findings'].append(_finding('NO_SUCH_CODE')),
        '$.findings[0].code',
    ),
    (
        lambda d: d['findings'].append(_finding('SERVER_CRASHED', 'fatal')),
        '$.findings[0].level',
    ),
    (
        lambda d: d['findings'].append(_finding('SERVER_CRASHED', 'error')),
        '$.exit_code: 0 with',
    ),
    (lambda d: d.update(exit_code=True), '$.exit_code'),
    (lambda d: d.update(exit_code=77), '$.exit_code'),
    (lambda d: d.update(exit_code=3), '$.internal_error'),
    (lambda d: d.update(exit_code=3, internal_error='E: x'), None),
    (lambda d: d.update(schema='rass-check/2'), '$.schema'),
    (lambda d: d.pop('servers'), '$.servers: missing'),
    (lambda d: d['rass'].update(which_rass=1), '$.rass.which_rass'),
    (lambda d: d.update(routes=[_route, _default]), None),
    (lambda d: d.update(routes=[]), None),
    (
        lambda d: d.update(routes=[{'family': 'hover', 'targets': ['s1']}]),
        '$.routes[0]: want one',
    ),
    (
        lambda d: d.update(routes=[{**_route, 'default': True}]),
        '$.routes[0]: want one',
    ),
    (
        lambda d: d.update(routes=[{**_route, 'targets': 's1'}]),
        '$.routes[0].targets',
    ),
    (lambda d: d.update(routes={}), '$.routes'),
    (lambda d: d.update(routes=[{**_route, 'route': 1}]), '$.routes[0].route'),
    (
        lambda d: d['files'].append(
            {
                'path': 'a',
                'language_id': 'x',
                'position': None,
                'hover': [
                    {'server': 's1', 'ms': None, 'kind': 'none', 'chars': None}
                ],
            }
        ),
        None,
    ),
    (
        lambda d: d['files'].append(
            {
                'path': 'a',
                'language_id': 'x',
                'position': [1, True],
                'hover': [],
            }
        ),
        '$.files[0].position',
    ),
]
for mutate, want in VALIDATE_CASES:
    got = _bad(mutate)
    if want is None:
        assert got == [], got
    else:
        assert any(e.startswith(want) for e in got), (want, got)
assert validate_report([]) == ['$: want an object, got list']
print(f'validate_report: {len(VALIDATE_CASES) + 2} cases ok')

# The ROUTES gate: the preset's routes or --route, nothing else (CK-18)
assert not routes_section_wanted(None, None)
assert not routes_section_wanted(None, [])
assert routes_section_wanted({}, None)  # declared, even if empty
assert routes_section_wanted(None, ['hover=s2'])
print('routes gate: 4 cases ok')

# CONFIGURATION: a section asked again (per folder/file) is one line
_opts, _ = parse_args(['--', 'x'])
_rep = Report(_opts)
_rec = _new_record(0, ServerSpec(cmd=['x'], label='s1'))
_rec['config_sections'] = [
    {'section': 'editor', 'answer_kind': 'null', 'answer_keys': 0},
    {'section': None, 'answer_kind': 'object', 'answer_keys': 2},
    {'section': 'editor', 'answer_kind': 'null', 'answer_keys': 0},
]
_rep.servers = [_rec]
_text = human_report(_rep)
assert '    editor: null (x2)\n' in _text, _text
assert '    (whole): object (2 keys)\n' in _text, _text
assert _text.count('editor: null') == 1, _text
print('config asks: ok')


# A preset's language_aliases reach the multiplexer, as with plain rass.
# Session makes StreamReaders, so build it inside a running loop (3.14+)
async def _aliases() -> None:
    opts, _ = parse_args(['--', 'x'])
    sess = Session(
        Report(opts),
        [ServerSpec(cmd=['x'], label='s1')],
        LspLogic,
        language_aliases={'jsx': 'javascriptreact'},
    )
    assert sess.rass_opts().language_aliases == {'jsx': 'javascriptreact'}
    bare = Session(Report(opts), [], LspLogic).rass_opts()
    assert bare.language_aliases == {}


asyncio.run(_aliases())
print('language_aliases: ok')
