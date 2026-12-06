"""One routes value per SPEC-preset-routing §9 row: CASES are errors
(exit 2, no server launched), WARNINGS start the session."""

CASES = {
    # bad.py turns this one into `def routes(): return [...]`
    'fn-list': (['format', 's1'], 'routes must be a dict'),
    'unknown-family': ({'formating': 's1'}, "unknown route key 'formating'"),
    'raw-known': (
        {'textDocument/prepareRename': 's1'},
        "route the 'rename' family instead of textDocument/prepareRename",
    ),
    'raw-unroutable': (
        {'workspace/executeCommand': 's1'},
        "'workspace/executeCommand' cannot be routed",
    ),
    'intercepted': ({'hover': 's1'}, "'hover' is handled by HoverLogic"),
    'all-single': ({'format': 'all'}, "'format' cannot fan out"),
    'unknown-label': ({'format': 'rufff'}, "'rufff': no such server"),
    'all-unknown': ({'hover': ['a', 'b']}, 'no known server in [a, b]'),
    'empty-list': ({'hover': []}, 'no known server in []'),
    'kinds-family': (
        {'format': {'kinds': {'source': 's1'}}},
        "'kinds' is only valid for code-action",
    ),
    'kinds-empty-key': (
        {'code-action': {'kinds': {'': 's1'}}},
        'empty kind key',
    ),
    'kinds-long-key': (
        {'code-action': {'kinds': {}, 'merge': 's1'}},
        "unknown key 'merge'",
    ),
    'value-type': ({'format': 3}, "route 'format'"),
    'kinds-word': (
        {'code-action': {'kinds': {'source': 'primary'}}},
        "kinds 'source' -> 'primary': only labels",
    ),
    'not-dict': (['format'], 'routes must be a dict'),
}

WARNINGS = {
    'list-unknown': ({'hover': ['vue', 's1']}, "no server 'vue'; skipped"),
    'lsp-unknown': (
        {'textDocument/fooBar': 's1'},
        "route key 'textDocument/fooBar' is not a known method",
    ),
}
