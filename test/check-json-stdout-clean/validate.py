"""validate.py REPORT [EXIT]: REPORT is exactly one valid rass-check/1
document (with exit_code EXIT, if given)."""

import json
import sys

from rassumfrassum.checkschema import validate_report

with open(sys.argv[1], encoding='utf-8') as f:
    text = f.read()
report, end = json.JSONDecoder().raw_decode(text)
assert text[end:].strip() == '', f'trailing output: {text[end:]!r}'
errors = validate_report(report)
assert not errors, errors
if len(sys.argv) > 2:
    assert report['exit_code'] == int(sys.argv[2]), report['exit_code']
print('ok')
