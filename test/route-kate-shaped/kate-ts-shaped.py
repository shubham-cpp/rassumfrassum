"""kate-ts's acceptance routes over toy servers labelled vtsls and
vscode-eslint-language-server, with their capabilities, under
TypeScriptLogic.  The spec example's `eslint` is this preset's label
for vscode-eslint-language-server (a list entry's label is its
basename)."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import toy

from rassumfrassum.presets import tslint

ESLINT = 'vscode-eslint-language-server'
VTSLS = {
    'hoverProvider': True,
    'definitionProvider': True,
    'renameProvider': True,
    'documentFormattingProvider': True,
    'codeActionProvider': {
        'codeActionKinds': [
            'quickfix',
            'refactor',
            'source.organizeImports',
            'source.fixAll.ts',
        ]
    },
}
ESLINT_CAPS = {
    'codeActionProvider': {
        'codeActionKinds': ['quickfix', 'source.fixAll.eslint']
    },
}


def servers():
    return [toy('vtsls', VTSLS), toy(ESLINT, ESLINT_CAPS)]


routes = {
    'format': 'vtsls',
    'code-action': {
        'kinds': {'source.fixAll': ESLINT, 'source.organizeImports': 'vtsls'}
    },
}


def logic_class():
    return tslint.TypeScriptLogic
