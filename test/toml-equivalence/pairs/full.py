"""Same content as full.toml, in the Python dict form."""

from rassumfrassum.presets.tslint import TypeScriptLogic

path_prepend = ['/opt/rass-equivalence/bin']


def servers():
    return [
        {
            'name': 'vtsls',
            'cmd': ['vtsls', '--stdio'],
            'env': {'NODE_OPTIONS': '--max-old-space-size=4096'},
            'cwd': '/tmp',
        },
        {
            'cmd': ['vscode-eslint-language-server', '--stdio'],
            'languages': ['typescript', 'javascript'],
            'diagnostics': {
                'ignore': [
                    {'code': 'no-unused-vars', 'severity': 'warning'},
                    {
                        'source': 'eslint',
                        'message': '^Parsing',
                        'severity': ['hint'],
                    },
                ]
            },
        },
        {
            'name': 'tailwind',
            'cmd': ['tailwindcss-language-server', '--stdio'],
            'optional': True,
            'documents': [{'language': 'html'}, {'pattern': '**/*.css'}],
            'exclude': [{'pattern': '**/node_modules/**'}],
        },
    ]


def logic_class():
    return TypeScriptLogic


routes = {
    'signature-help': 'all',
    'hover': 'primary',
    'definition': ['vtsls', 'vscode-eslint-language-server'],
    'code-action': {
        'to': 'all',
        'kinds': {
            'source.fixAll': 'vscode-eslint-language-server',
            '*': 'vtsls',
        },
    },
}

language_aliases = {
    'typescriptreact': 'typescript',
    'javascriptreact': 'javascript',
}
