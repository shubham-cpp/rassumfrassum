"""One server per selector shape; ts is primary (SPEC-doc-filters §7)."""

import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
    ),
)
from dfkit import toy

language_aliases = {'kate-py': 'python'}


def servers():
    return [
        toy(
            'ts',
            {
                'languages': ['typescript'],
                'exclude': [{'pattern': '**/node_modules/**'}],
            },
        ),
        toy('toml', {'documents': [{'pattern': '**/{pyproject,ruff}.toml'}]}),
        toy('untitled', {'documents': [{'scheme': 'untitled'}]}),
        toy('files', {'documents': [{'scheme': 'file'}]}),
        toy('star', {'languages': ['*']}),
        toy('py', {'languages': ['python']}),
    ]
