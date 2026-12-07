"""In-process: ${env:D} with D='~/lit' puts '~/lit' on PATH verbatim."""

import os
import sys
from pathlib import Path

from rassumfrassum import globalconfig as gc
from rassumfrassum.preset import load_preset

tmp = Path(sys.argv[1])
os.environ['D'] = '~/lit'
os.environ['PATH'] = os.pathsep.join(['/usr/bin', '/bin'])


def path_head() -> str:
    return os.environ['PATH'].split(os.pathsep)[0]


(tmp / 'p.toml').write_text(
    'version = 1\n[env]\nPATH.prepend = ["${env:D}"]\n'
    '[[servers]]\ncmd = ["x"]\n'
)
preset = load_preset(str(tmp / 'p.toml'))
assert preset.path_prepend == ['~/lit'], preset.path_prepend
assert path_head() == '~/lit', os.environ['PATH']
print('ok preset PATH.prepend expanded once')

os.environ['PATH'] = os.pathsep.join(['/usr/bin', '/bin'])
(tmp / 'rass.toml').write_text(
    'version = 1\n[env]\nPATH.prepend = ["${env:D}"]\n'
    'PATH.append = ["${env:D}/a"]\n'
)
os.environ['RASS_CONFIG'] = str(tmp / 'rass.toml')
added = gc.apply_global_config(gc.load_global_config())
assert added == {'prepend': ['~/lit'], 'append': ['~/lit/a']}, added
assert path_head() == '~/lit', os.environ['PATH']
print('ok rass.toml PATH expanded once')

# A .py preset's path_prepend is kept raw and expanded when applied
os.environ['PATH'] = os.pathsep.join(['/usr/bin', '/bin'])
(tmp / 'q.py').write_text(
    'path_prepend = ["~/bin"]\ndef servers():\n    return [["x"]]\n'
)
home = os.path.expanduser('~')
assert load_preset(str(tmp / 'q.py')).path_prepend == ['~/bin']
assert path_head() == f'{home}/bin', os.environ['PATH']
print('ok .py path_prepend expanded')
