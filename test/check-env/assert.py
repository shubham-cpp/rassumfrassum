"""Check check-env's reports: assert.py DIR"""

import json
import os
import sys

from rassumfrassum.checkschema import validate_report

DIR = sys.argv[1]


def load(name):
    with open(os.path.join(DIR, f'{name}.out'), encoding='utf-8') as f:
        doc = json.load(f)
        assert not validate_report(doc), validate_report(doc)
        return doc


r = load('systemd')
env = r['env']
assert env['source'] == 'systemd', env
assert env['path_override'] is False, env
assert env['path_before_preset'] == ['/rass-check-marker'], env
assert [s['status'] for s in r['servers']] == ['ok', 'ok'], r['servers']

r = load('override')
env = r['env']
assert env['source'] == 'systemd', env
assert env['path_override'] is True, env
assert env['path_before_preset'] == ['/usr/bin', '/bin'], env
assert [s['status'] for s in r['servers']] == ['ok', 'ok'], r['servers']

with open(os.path.join(DIR, 'fail.err'), encoding='utf-8') as f:
    err = f.read()
assert 'systemctl' in err and 'No medium found' in err, err
print('ok')
