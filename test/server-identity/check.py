"""Pure checks of Server identity: label, name, display_name, matches,
supports, and LspLogic.by_label / server()."""

import asyncio
import sys
from types import SimpleNamespace

from rassumfrassum.frassum import LspLogic, Server
from rassumfrassum.presets.tslint import TypeScriptLogic
from rassumfrassum.presets.vue import Vue3Logic
from rassumfrassum.rassum import InferiorProcess
from rassumfrassum.serverspec import normalize_servers

failures: list[str] = []


def check(cond: bool, what: str) -> None:
    if not cond:
        failures.append(what)
        print(f'FAIL: {what}', file=sys.stderr)


async def _noop(*_args):
    return None


specs = normalize_servers(
    [
        ['/usr/bin/python', '-m', 'a'],
        ['/usr/bin/python', '-m', 'b'],
        {'cmd': ['ruff', 'server'], 'name': 'lint'},
    ]
)
py0, py1, lint = (Server(spec=s) for s in specs)

# label and name before initialize (G4: python / python#1)
check(
    py0.label == 'python' and py1.label == 'python#1',
    f'labels: {py0.label}, {py1.label}',
)
check(lint.label == 'lint', f'explicit label: {lint.label}')
check(
    py1.name == 'python#1' and py1.display_name == 'python#1',
    'name == label before initialize',
)

# name is read-only
try:
    py1.name = 'x'  # type: ignore[misc]
    check(False, 'assigning name must raise AttributeError')
except AttributeError:
    pass

# after initialize: name == serverInfo.name, label unchanged
py1.server_info = {'name': 'Pyright', 'version': '1'}
check(
    py1.name == 'Pyright' and py1.display_name == 'Pyright',
    f'name after: {py1.name}',
)
check(py1.label == 'python#1', 'label immutable')
py0.server_info = {'version': '1'}  # no name: falls back to the label
check(py0.name == 'python', f'no serverInfo.name: {py0.name}')

# matches: label, executable basename, serverInfo.name
check(py1.matches('^python#1$'), 'matches label')
check(py1.matches('^python$'), 'matches basename')
check(py1.matches('Pyright'), 'matches serverInfo.name')
check(py1.matches('(?i)pyright'), 'matches with inline flags')
check(not py1.matches('ruff'), 'no false match')
check(
    lint.matches('^ruff$') and lint.matches('^lint$'),
    'explicit name and basename',
)

# supports: dotted path, supported() on the leaf, missing intermediate False
s = Server(
    spec=specs[0],
    caps={
        'workspace': {'workspaceFolders': {'supported': True}, 'x': False},
        'hoverProvider': {},
        'renameProvider': False,
        'completionProvider': True,
    },
)
check(s.supports('workspace.workspaceFolders.supported'), 'nested path')
check(
    not s.supports('workspace.fileOperations.didCreate'), 'missing intermediate'
)
check(not s.supports('workspace.x'), 'false leaf')
check(not s.supports('workspace.x.y'), 'path through a non-dict')
check(s.supports('hoverProvider'), '{} is support')
check(not s.supports('renameProvider'), 'false is no support')
check(not s.supports('definitionProvider'), 'absent is no support')

# InferiorProcess.name is the label, before and after initialize
ip = InferiorProcess(process=None, server=py1)
check(
    ip.name == 'python#1', f'InferiorProcess.name after initialize: {ip.name}'
)
ip0 = InferiorProcess(process=None, server=lint)
check(ip0.name == 'lint', f'InferiorProcess.name: {ip0.name}')

# LspLogic.by_label / server()
opts = SimpleNamespace(stream_diagnostics=False, drop_tardy=True)
logic = LspLogic([py0, py1, lint], _noop, _noop, _noop, _noop, opts)  # type: ignore[arg-type]
check(
    logic.by_label == {'python': py0, 'python#1': py1, 'lint': lint}, 'by_label'
)
check(
    logic.server('lint') is lint and logic.server('nope') is None,
    'server(label)',
)
check(logic.primary is py0, 'positional primary kept')

# identity, not equality: two servers with equal fields are distinct keys
a, b = Server(spec=specs[0]), Server(spec=specs[0])
check(a != b and len({a, b}) == 2, 'eq=False: identity semantics')

# TypeScriptLogic's ESLint enrichment of workspace/configuration is
# decided by identity: label/basename or serverInfo.name, not the
# current display name alone.


def enriched(server: Server) -> bool:
    tlogic = TypeScriptLogic([server], _noop, _noop, _noop, _noop, opts)  # type: ignore[arg-type]
    res: list = [None]
    asyncio.run(
        tlogic.on_client_response(
            'workspace/configuration',
            {'items': [{'section': ''}]},
            res,
            False,
            server,
        )  # type: ignore[arg-type]
    )
    return isinstance(res[0], dict) and res[0].get('validate') == 'probe'


ts_specs = normalize_servers(
    [
        ['/opt/bin/vscode-eslint-language-server', '--stdio'],
        ['/usr/bin/node', 'eslint.js'],
        ['vtsls', '--stdio'],
    ]
)
by_label = Server(spec=ts_specs[0])
by_label.server_info = {
    'name': 'vscode-langservers-extracted'
}  # no 'eslint' in it
by_info = Server(spec=ts_specs[1])
by_info.server_info = {'name': 'eslint'}
vtsls = Server(spec=ts_specs[2])
vtsls.server_info = {'name': 'vtsls'}
check(
    enriched(by_label),
    'eslint enrichment for the vscode-eslint-language-server label',
)
check(enriched(by_info), 'eslint enrichment for serverInfo.name eslint')
check(not enriched(vtsls), 'no eslint enrichment for vtsls')

# Vue3Logic routes hover/signatureHelp to every server that supports
# them: 'false' is no support (E-7).  Built with plain construction.
vue_specs = normalize_servers(
    [['vue-language-server', '--stdio'], ['vtsls', '--stdio']]
)
vue = Server(
    spec=vue_specs[0],
    caps={'hoverProvider': False, 'signatureHelpProvider': {}},
)
ts = Server(
    spec=vue_specs[1],
    caps={'hoverProvider': True, 'signatureHelpProvider': False},
)
vlogic = Vue3Logic([vue, ts], _noop, _noop, _noop, _noop, opts)
pos = {
    'textDocument': {'uri': 'file:///a.vue'},
    'position': {'line': 0, 'character': 0},
}
got = asyncio.run(
    vlogic.on_client_request('textDocument/hover', dict(pos), [vue, ts])
)
check(got == [ts], f'vue hover: only the true server, got {got!r}')
got = asyncio.run(
    vlogic.on_client_request('textDocument/signatureHelp', dict(pos), [vue, ts])
)
check(got == [vue], f'vue signatureHelp: only the {{}} server, got {got!r}')

# Rule-6 side effect (behaviour change 11): a non-primary server without
# serverInfo attributes diagnostics by its label, now 'ruff' not 'ruff#1'.
from rassumfrassum.frassum import _add_source_attribution

ty_spec, ruff_spec = normalize_servers([['ty', 'server'], ['ruff', 'server']])
ruff = Server(spec=ruff_spec)
diags = [{'message': 'm'}, {'message': 'n', 'source': 'kept'}]
_add_source_attribution(diags, ruff)
check(
    [d['source'] for d in diags] == ['ruff', 'kept'],
    f'source fallback is the bare label, got {diags!r}',
)

if failures:
    print(f'{len(failures)} failure(s)', file=sys.stderr)
    sys.exit(1)
print('server-identity: ok')
