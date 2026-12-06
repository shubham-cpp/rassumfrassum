"""Preset for check-hover-sample.  CHECK_HS_MODE: error (s1 answers
hover with an error), silent (s1 never answers hover), null (s1
answers null and s2's binary is missing) or pair (s1 answers hover,
s2 has hoverProvider and answers it with an error).  Otherwise s2 has
no hoverProvider.  Each server records to
CHECK_HS_RECORD_DIR/LABEL.jsonl."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'server.py')
MODE = os.environ.get('CHECK_HS_MODE', 'error')
REC = os.environ['CHECK_HS_RECORD_DIR']


def _cmd(label, *extra):
    record = os.path.join(REC, f'{label}.jsonl')
    return [sys.executable, SERVER, '--lsp-exit', '--record', record, *extra]


def servers():
    s1 = _cmd('s1', '--name', 'alpha')
    if MODE == 'pair':
        return [
            {'name': 's1', 'cmd': s1},
            {
                'name': 's2',
                'cmd': _cmd('s2', '--name', 'beta', '--hover-error'),
            },
        ]
    s1.append(
        {'error': '--hover-error', 'silent': '--silent'}.get(
            MODE, '--hover-null'
        )
    )
    s2 = _cmd('s2', '--name', 'beta', '--caps', '{}')
    if MODE == 'null':
        s2[0] = 'rass-check-hs-no-such-server'
    return [{'name': 's1', 'cmd': s1}, {'name': 's2', 'cmd': s2}]
