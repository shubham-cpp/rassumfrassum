"""In-process: with tomllib unavailable, the exact §6 message."""

import os
import platform
import sys
from pathlib import Path

sys.modules['tomllib'] = None  # type: ignore[assignment]  # import fails

from rassumfrassum.preset import load_preset
from rassumfrassum.serverspec import SpecError

tmp = Path(sys.argv[1])
os.chdir(tmp)
(tmp / 'p.toml').write_text('version = 1\n[[servers]]\ncmd = ["x"]\n')
(tmp / 'p.py').write_text('def servers():\n    return [["x"]]\n')
want = (
    f'{tmp / "p.toml"}: TOML presets need Python >= 3.11 '
    f'(running {platform.python_version()}); use a .py preset'
)
try:
    load_preset('./p.toml')
except SpecError as e:
    assert str(e) == want, f'{e}\n!= {want}'
else:
    raise AssertionError('no error')
print('ok .toml refused')
assert load_preset('./p.py').servers == [['x']]
print('ok .py loads')
