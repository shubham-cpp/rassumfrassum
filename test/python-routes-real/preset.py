"""The kate-python acceptance example (SPEC-preset-routing), bundled
style: pyrefly and ruff from PATH."""


def servers():
    return [
        {'name': 'pyrefly', 'cmd': ['pyrefly', 'lsp']},
        {'name': 'ruff', 'cmd': ['ruff', 'server']},
    ]


routes = {
    'format': 'ruff',
    'rename': 'pyrefly',
    'code-action': {
        'kinds': {'source.organizeImports': 'ruff', 'source.fixAll': 'ruff'}
    },
}
