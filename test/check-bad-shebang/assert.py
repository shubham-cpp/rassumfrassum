"""Check check-bad-shebang's --json report: assert.py INTERP REPORT"""

import json
import sys

from rassumfrassum.checkschema import validate_report

interp = sys.argv[1]
with open(sys.argv[2], encoding='utf-8') as f:
    report = json.load(f)
    assert not validate_report(report), validate_report(report)
assert report['exit_code'] == 1, report['exit_code']
s1, s2 = report['servers']
assert s1['status'] == 'ok', s1
assert s2['status'] == 'interp-missing', s2
assert s2['interpreter'] == {'name': interp, 'resolved': None}, s2
errors = [f for f in report['findings'] if f['level'] == 'error']
assert [(f['code'], f['server']) for f in errors] == [
    ('INTERPRETER_MISSING', 's2')
], errors
assert f"'{interp}'" in errors[0]['message'], errors[0]
print(f'{interp}: ok')
