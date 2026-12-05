"""Pure checks of LspLogic routing and merging, without processes."""

import asyncio
import sys
from types import SimpleNamespace

from rassumfrassum.frassum import DirectResponse, LspLogic, PayloadItem, Server
from rassumfrassum.serverspec import ServerSpec

failures: list[str] = []


def check(cond: bool, what: str) -> None:
    if not cond:
        failures.append(what)
        print(f'FAIL: {what}', file=sys.stderr)


async def _noop(*_args):
    return None


def srv(label: str, **kw) -> Server:
    return Server(spec=ServerSpec(label=label, cmd=(label,)), **kw)


def make_logic(servers: list[Server]) -> LspLogic:
    opts = SimpleNamespace(stream_diagnostics=False, drop_tardy=True)
    return LspLogic(servers, _noop, _noop, _noop, _noop, opts)  # type: ignore[arg-type]


def route(
    logic: LspLogic, method: str, params: dict
) -> list[Server] | DirectResponse:
    return asyncio.run(
        logic.on_client_request(method, params, list(logic.servers.values()))
    )


# 1. When every server answers with an error, the merge is the first
#    error, unchanged, for every method kind.
a, b = srv('a'), srv('b')
logic = make_logic([a, b])
err_a = {'code': -32603, 'message': 'a failed'}
err_b = {'code': -32601, 'message': 'b failed'}
for method in (
    'textDocument/definition',
    'textDocument/references',
    'textDocument/codeAction',
    'textDocument/completion',
    'textDocument/diagnostic',
    'textDocument/hover',
    'workspace/symbol',
    'shutdown',
):
    res, is_error = logic.process_responses(
        method, [PayloadItem(err_a, a, True), PayloadItem(err_b, b, True)]
    )
    # Neither is ContentModified/ServerCancelled: the first in launch
    # order, labelled (SPEC-core-protocol §3.5)
    want = {**err_a, 'message': f'[{a.label}] {err_a["message"]}'}
    check(
        is_error and res == want,
        f'{method}: all errors -> first error, labelled, got {res!r}',
    )
# a mix still merges the successes
res, is_error = logic.process_responses(
    'textDocument/references',
    [
        PayloadItem(err_a, a, True),
        PayloadItem([{'uri': 'file:///x', 'range': {}}], b, False),
    ],
)
check(
    not is_error and isinstance(res, list) and len(res) == 1, f'mixed: {res!r}'
)

# 3. completionProvider: true (out of spec, but seen) has no trigger
#    characters; routing must not crash on it.
t = srv('t', caps={'completionProvider': True})
o = srv('o', caps={'completionProvider': {'triggerCharacters': ['.']}})
logic = make_logic([t, o])
params = {'context': {'triggerKind': 2, 'triggerCharacter': '.'}}
try:
    got = route(logic, 'textDocument/completion', params)
    check(got == [o], f'trigger "." goes to o only, got {got!r}')
except Exception as e:  # noqa: BLE001 (report any crash as a failure)
    check(False, f'completion routing crashed: {e!r}')
got = route(logic, 'textDocument/completion', {'context': {'triggerKind': 1}})
check(got == [t, o], f'invoked completion goes to both, got {got!r}')

# 4. A bool 'data' is not a stash id (bool is an int subclass): it
#    follows the miss rule, so the only resolver gets it.
s = srv('s', caps={'completionProvider': {'resolveProvider': True}})
logic = make_logic([s])
logic.stash[1] = ({'label': 'x'}, 'orig', s)
logic.stash[0] = ({'label': 'y'}, 'orig', s)
for data in (True, False):
    p = {'label': 'z', 'data': data}
    got = route(logic, 'completionItem/resolve', p)
    check(p['data'] is data, f'data {data!r} left alone, got {p["data"]!r}')
    check(got == [s], f'data {data!r} routed normally, got {got!r}')
# an int id still restores
p = {'label': 'z', 'data': 1}
got = route(logic, 'completionItem/resolve', p)
check(p['data'] == 'orig' and got == [s], f'int id restores: {p!r} {got!r}')

# registrations_of: each server's live, namespaced registration ids
a, b = srv('a'), srv('b')
logic = make_logic([a, b])


def server_req(method: str, params: dict, source: Server):
    return asyncio.run(logic.on_server_request(method, params, source))


for source in (a, b):
    server_req(
        'client/registerCapability',
        {
            'registrations': [
                {'id': 'w', 'method': 'x'},
                {'id': 2, 'method': 'y'},
            ]
        },
        source,
    )
check(
    logic.registrations_of(a) == ['0:w', '0:2'],
    f'a: {logic.registrations_of(a)}',
)
check(
    logic.registrations_of(b) == ['1:w', '1:2'],
    f'b: {logic.registrations_of(b)}',
)
server_req(
    'client/unregisterCapability', {'unregisterations': [{'id': 'w'}]}, a
)
check(
    logic.registrations_of(a) == ['0:2'],
    f'a after: {logic.registrations_of(a)}',
)
check(len(logic.registrations_of(b)) == 2, 'b keeps its "w"')

if failures:
    print(f'{len(failures)} failure(s)', file=sys.stderr)
    sys.exit(1)
print('logic-unit: ok')
