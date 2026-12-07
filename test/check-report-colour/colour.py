"""human_report(colour=True): the SERVERS status word's paint."""

import argparse

from rassumfrassum.check import Report, _new_record, human_report
from rassumfrassum.serverspec import ServerSpec

GREEN, RED, RESET = '\x1b[32m', '\x1b[31m', '\x1b[0m'

opts = argparse.Namespace(client='generic', root='/r', settings_from=None)
report = Report(opts)
cases = [  # status, server_info, init_ms -> the expected SERVERS line
    ('ok', None, 12, f'  a: {GREEN}ok{RESET}, initialize 12 ms'),
    ('ok', {'name': 'x'}, 12, f'  b: {GREEN}ok{RESET} (x), initialize 12 ms'),
    ('crashed', None, 3, f'  c: {RED}crashed{RESET}, initialize 3 ms'),
    ('timeout', None, None, f'  d: {RED}timeout{RESET}'),
]
for i, (status, info, init_ms, _) in enumerate(cases):
    label = 'abcd'[i]
    rec = _new_record(i, ServerSpec(label=label, cmd=(label,)))
    rec.update(status=status, server_info=info, init_ms=init_ms)
    report.servers.append(rec)

lines = human_report(report, colour=True).splitlines()
for status, _, _, want in cases:
    assert want in lines, (want, [x for x in lines if x.startswith('  ')])
print(f'check-report-colour: {len(cases)} cases ok')
