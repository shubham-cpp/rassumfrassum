"""Check check-hover-sample's reports: assert.py DIR HERE"""

import json
import os
import sys

from rassumfrassum.checkschema import validate_report

DIR, HERE = sys.argv[1], sys.argv[2]
SAMPLE = os.path.join(HERE, 'sample.py')
FORBIDDEN = {
    'textDocument/didChange',
    'textDocument/didSave',
    'textDocument/codeAction',
    'workspace/executeCommand',
    'textDocument/formatting',
}


def load(name):
    with open(os.path.join(DIR, f'{name}.out'), encoding='utf-8') as f:
        doc = json.load(f)
        assert not validate_report(doc), validate_report(doc)
        return doc


def record(name, label):
    path = os.path.join(DIR, name, f'{label}.jsonl')
    with open(path, encoding='utf-8') as f:
        msgs = [json.loads(line) for line in f]
    return [m.get('msg', m) for m in msgs if m.get('dir', 'in') == 'in']


def methods(name, label):
    return [m.get('method') for m in record(name, label)]


def hovers(r):
    (f,) = r['files']
    return f, {h['server']: h for h in f['hover']}


def codes(r):
    return [(f['code'], f['server'], f['level']) for f in r['findings']]


# 1. s1 answers hover with an error; s2 has no hoverProvider
r = load('error')
f, h = hovers(r)
assert os.path.realpath(f['path']) == os.path.realpath(SAMPLE), f
assert f['language_id'] == 'python', f
assert f['position'] == [5, 1], f  # VALUE, past the docstring and import
assert h['s1']['kind'] == 'error', h
assert isinstance(h['s1']['ms'], int), h
assert h['s2'] == {'server': 's2', 'ms': None, 'kind': 'not-routed',
                   'chars': None}, h  # fmt: skip
assert ('REQUEST_ERROR', 's1', 'error') in codes(r), codes(r)
assert not [c for c in codes(r) if c[0] == 'REQUEST_TIMEOUT'], codes(r)
(rerr,) = [x for x in r['findings'] if x['code'] == 'REQUEST_ERROR']
assert rerr['message'] == 'hover in sample.py: CHECK-HS-HOVER-BOOM', rerr
for label in ('s1', 's2'):
    seen = methods('error', label)
    assert seen.count('textDocument/didOpen') == 1, seen
    assert seen.count('textDocument/didClose') == 1, seen
    assert not FORBIDDEN & set(seen), seen
    assert not [m for m in seen if m and m.endswith('resolve')], seen
assert methods('error', 's1').count('textDocument/hover') == 1
assert 'textDocument/hover' not in methods('error', 's2')
(hover,) = [m for m in record('error', 's1')
            if m.get('method') == 'textDocument/hover']  # fmt: skip
assert hover['params']['position'] == {'line': 4, 'character': 0}, hover
order = methods('error', 's1')
assert order.index('textDocument/didOpen') < order.index('textDocument/hover')
assert order.index('textDocument/hover') < order.index('textDocument/didClose')
assert order.index('textDocument/didClose') < order.index('shutdown')

# The human report prints the position
with open(os.path.join(DIR, 'human.out'), encoding='utf-8') as fh:
    human = fh.read()
assert 'FILES' in human and 'hover at 5:1' in human, human

# 2. --position
r = load('position')
f, h = hovers(r)
assert f['position'] == [3, 5], f
(hover,) = [m for m in record('position', 's1')
            if m.get('method') == 'textDocument/hover']  # fmt: skip
assert hover['params']['position'] == {'line': 2, 'character': 4}, hover

# 3. s1 never answers hover
r = load('silent')
f, h = hovers(r)
assert h['s1']['kind'] == 'timeout' and h['s1']['ms'] is None, h
assert ('REQUEST_TIMEOUT', 's1', 'warn') in codes(r), codes(r)
assert h['s2']['kind'] == 'not-routed', h

# 3b. s1 answers null; s2 never started, so it has no hover entry
r = load('null')
f, h = hovers(r)
assert f['hover'] == [{'server': 's1', 'ms': h['s1']['ms'], 'kind': 'null',
                       'chars': None}], f  # fmt: skip
assert isinstance(h['s1']['ms'], int), h

# 3c. Two hover-capable servers (CK-20): s1 answers, s2 errors
r = load('pair')
f, h = hovers(r)
assert h['s1']['kind'] == 'result' and h['s1']['chars'] > 0, h
assert h['s2']['kind'] == 'error', h
assert ('REQUEST_ERROR', 's2', 'error') in codes(r), codes(r)
assert methods('pair', 's2').count('textDocument/hover') == 1

# 4. A non-UTF-8 FILE
r = load('latin1')
(f,) = r['files']
assert f['hover'] == [] and f['position'] is None, f
assert f['language_id'] == 'python', f
(skip,) = [x for x in r['findings'] if x['code'] == 'FILE_SKIPPED']
assert skip['level'] == 'warn' and 'not UTF-8' in skip['message'], skip
assert 'textDocument/didOpen' not in methods('latin1', 's1')

# 5. The --files form
r = load('adhoc')
f, h = hovers(r)
assert os.path.realpath(f['path']) == os.path.realpath(SAMPLE), f
(label,) = h
assert h[label]['kind'] == 'result' and h[label]['chars'] == 8, h
assert 'textDocument/hover' in methods('adhoc', 's1')
print('ok')
