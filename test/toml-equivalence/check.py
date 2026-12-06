"""Each x.toml / x.py pair loads to equal Presets (TP-6, SC 3/4)."""

import json
import os
import subprocess
import sys
from pathlib import Path

from rassumfrassum.preset import load_preset, server_origins
from rassumfrassum.routing import parse_routes
from rassumfrassum.serverspec import normalize_servers

pairs = Path(sys.argv[1])
names = sorted({p.stem for p in pairs.glob('*.toml')})
assert names, pairs
for name in names:
    t = load_preset(str(pairs / f'{name}.toml'))
    p = load_preset(str(pairs / f'{name}.py'))
    assert t.path != p.path
    assert t == p, f'{name}:\n  toml {t!r}\n  py   {p!r}'
    assert t.logic_class is p.logic_class, name
    # What main builds from them is equal too (origins differ).
    ts = normalize_servers(t.servers, origins=server_origins(t))
    ps = normalize_servers(p.servers, origins=server_origins(p))
    assert [s.origin for s in ts] != [s.origin for s in ps], name
    assert ts == ps, f'{name}:\n  toml {ts!r}\n  py   {ps!r}'
    if t.routes is not None:
        rt = parse_routes(t.routes, source=t.routes_source)
        rp = parse_routes(p.routes, source=p.routes_source)
        assert rt == rp, name
    print(f'ok {name}')

full = load_preset(str(pairs / 'full.toml'))
assert full.routes and full.language_aliases, full
assert sum(s.get('optional', False) for s in full.servers) == 1, full
assert any('diagnostics' in s for s in full.servers), full


# --logic-class overrides a TOML logic_class (U12), as for a .py preset.
def check_json(*args: str) -> dict:
    out = subprocess.run(
        [sys.executable, '-m', 'rassumfrassum', 'check', '--json', *args],
        capture_output=True,
        check=False,
        text=True,
        env=os.environ,
    )
    return json.loads(out.stdout)


for suffix in ('toml', 'py'):
    f = str(pairs / f'full.{suffix}')
    assert check_json(f)['preset']['logic_class'] == 'TypeScriptLogic'
    got = check_json('--logic-class', 'LspLogic', f)['preset']['logic_class']
    assert got == 'LspLogic', (suffix, got)
print('ok --logic-class overrides')
print('all ok')
