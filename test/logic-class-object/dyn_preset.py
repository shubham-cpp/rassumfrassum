"""Preset for logic-class-object test.

Its logic class is made inside logic_class() and never stored in the
module's globals, so it has no importable dotted name.
"""

import os
import sys

from rassumfrassum.frassum import DirectResponse, LspLogic


def servers():
    here = os.path.dirname(os.path.abspath(__file__))
    return [[sys.executable, os.path.join(here, 'server.py')]]


def logic_class():
    async def on_client_request(self, method, params, servers):
        if method == 'textDocument/hover':
            # The module this class was made in: the preset's own module
            mod = type(self).__module__
            return DirectResponse(payload={'contents': 'dyn', 'module': mod})
        return await LspLogic.on_client_request(self, method, params, servers)

    return type('Dyn', (LspLogic,), {'on_client_request': on_client_request})
