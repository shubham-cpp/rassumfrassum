"""kate-python's acceptance routes over toy servers labelled pyrefly
and ruff, with the capabilities those servers advertise."""

from routekit import toy

PYREFLY = {
    'hoverProvider': True,
    'definitionProvider': True,
    'renameProvider': True,
    'codeActionProvider': {'codeActionKinds': ['quickfix']},
}
RUFF = {
    'documentFormattingProvider': True,
    'documentRangeFormattingProvider': True,
    'codeActionProvider': {
        'codeActionKinds': [
            'quickfix',
            'source.fixAll.ruff',
            'source.organizeImports.ruff',
        ]
    },
}


def servers():
    return [toy('pyrefly', PYREFLY), toy('ruff', RUFF)]


routes = {
    'format': 'ruff',
    'rename': 'pyrefly',
    'code-action': {
        'kinds': {'source.organizeImports': 'ruff', 'source.fixAll': 'ruff'}
    },
}
