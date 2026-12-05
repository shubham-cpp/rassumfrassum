"""Preset for logic-class-equals-flag: its class answers hover itself."""

import os
import sys

from rassumfrassum.frassum import DirectResponse, LspLogic


class FromPreset(LspLogic):
    async def on_client_request(self, method, params, servers):
        if method == 'textDocument/hover':
            return DirectResponse(payload={'contents': 'from-preset'})
        return await super().on_client_request(method, params, servers)


def servers():
    here = os.path.dirname(os.path.abspath(__file__))
    return [[sys.executable, os.path.join(here, 'server.py')]]


def logic_class():
    return FromPreset
