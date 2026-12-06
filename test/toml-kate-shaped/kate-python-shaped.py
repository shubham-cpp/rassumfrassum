"""A Kate-style user preset after migration steps 0-3 (SPEC-toml-presets §7)."""

import os

REC = os.environ['RASS_KATE_SHAPED_REC']
path_prepend = ['~/mason/bin']


def servers():
    return [
        {
            'name': 'pyrefly',
            'cmd': ['pyrefly', 'lsp', '--report-env', 'PATH', '--record', REC],
            'diagnostics': {'ignore': [{'code': 'unused-import'}]},
        },
        {
            'name': 'ruff',
            'cmd': ['ruff', 'server'],
            'exclude': [{'pattern': '**/.venv/**'}],
        },
    ]


routes = {'hover': 'primary', 'signature-help': 'all'}
