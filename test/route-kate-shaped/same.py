"""same.py REPORT.json REPORT.txt: the --json routes are exactly the
text ROUTES rows, and the report is valid with exit 0."""

import json
import sys

from rassumfrassum.checkschema import validate_report

with open(sys.argv[1], encoding='utf-8') as f:
    report = json.load(f)
assert not validate_report(report), validate_report(report)
assert report['exit_code'] == 0, report
with open(sys.argv[2], encoding='utf-8') as f:
    text = f.read().split('\nROUTES\n', 1)[1].split('\nFINDINGS\n', 1)[0]
rows = [
    f'  {r["family"]}: {r["route"]} -> {", ".join(r["targets"]) or "(none)"}'
    for r in report['routes']
]
assert rows == text.splitlines(), (rows, text)
