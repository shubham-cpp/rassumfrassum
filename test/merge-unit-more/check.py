"""Pure asserts over merges and rows added after merge-unit."""

from rassumfrassum import test2  # noqa: F401 (the scenarios' harness)
from rassumfrassum.merge import MERGES, MergeCtx
from rassumfrassum.routing import parse_routes, validate_routes
from rassumfrassum.strategy import Strategy, method_spec


class It:
    def __init__(self, payload):
        self.payload = payload
        self.server = None


# LSP requests without a written row: derived from the metaModel
WR = 'workspace/willRenameFiles'
for m in ('textDocument/moniker', 'textDocument/inlineValue'):
    spec = method_spec(m)
    assert spec.strategy is Strategy.MERGE and spec.merge == 'concat', m
    assert spec.empty == [], m
assert method_spec('textDocument/moniker').cap == 'monikerProvider'
spec = method_spec(WR)
assert spec.cap == 'workspace.fileOperations.willRename', spec
assert spec.merge == 'workspace_edit' and spec.empty is None, spec
spec = method_spec('workspace/textDocumentContent')
assert spec.strategy is Strategy.ONE, spec
assert spec.cap == 'workspace.textDocumentContent', spec

# workspace_edit: changes per URI, documentChanges once any has them
we = MERGES['workspace_edit']
ctx = MergeCtx(WR, method_spec(WR))
E1, E2 = {'newText': '1'}, {'newText': '2'}
got = we([It({'changes': {'a': [E1]}}), It({'changes': {'a': [E2]}})], ctx)
assert got == {'changes': {'a': [E1, E2]}}, got
DOC = {'textDocument': {'uri': 'b', 'version': 3}, 'edits': [E2]}
got = we(
    [
        It({'changes': {'a': [E1]}, 'changeAnnotations': {'x': 1}}),
        It({'documentChanges': [DOC], 'changeAnnotations': {'x': 2}}),
        It(None),
    ],
    ctx,
)
assert got == {
    'documentChanges': [
        {'textDocument': {'uri': 'a', 'version': None}, 'edits': [E1]},
        DOC,
    ],
    'changeAnnotations': {'x': 1},
}, got
assert we([It(None), It('junk'), It({})], ctx) is None


# A route on an LSP method without a row is not a typo: no warning
for m in ('textDocument/moniker', 'workspace/willRenameFiles'):
    parsed = parse_routes({m: 's1'}, source='t')
    w = validate_routes(parsed, ['s1'], frozenset(), cls_name='L', source='t')
    assert w == [], (m, w)

print('merge-unit-more: ok')
