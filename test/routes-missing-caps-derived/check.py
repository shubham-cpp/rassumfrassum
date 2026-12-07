"""missing_caps reads a raw-method route's capability the way routing
does: from the method's row, written or derived from the metaModel
(SPEC-preset-routing §7)."""

from rassumfrassum.frassum import Server
from rassumfrassum.routing import RouteTable, parse_routes
from rassumfrassum.serverspec import ServerSpec

SRC = 'test'


def srv(label, caps):
    s = Server(spec=ServerSpec(label=label, cmd=(label,), name=label))
    s.caps = caps
    return s


s1 = srv('s1', {'monikerProvider': True})
s2 = srv('s2', {'hoverProvider': True})
s3 = srv(
    's3',
    {'workspace': {'fileOperations': {'willRename': {'filters': []}}}},
)
srvs = [s1, s2, s3]

rt = RouteTable(
    parse_routes(
        {
            'textDocument/moniker': ['s1', 's2'],  # derived: s2 lacks it
            'workspace/willRenameFiles': ['s2', 's3'],  # nested cap
            'workspace/willCreateFiles': 's3',  # s3 lacks willCreate
            'tsserver/request': 's2',  # extension: no capability
        },
        source=SRC,
    ),
    ['s1', 's2', 's3'],
)
got = rt.missing_caps(srvs)
want = [
    ('textDocument/moniker', 's2', 'monikerProvider'),
    ('workspace/willRenameFiles', 's2', 'workspace.fileOperations.willRename'),
    ('workspace/willCreateFiles', 's3', 'workspace.fileOperations.willCreate'),
]
assert got == [
    f"route '{k}' -> '{lb}': {lb} does not advertise {c}" for k, lb, c in want
], got
print('routes-missing-caps-derived: ok')
