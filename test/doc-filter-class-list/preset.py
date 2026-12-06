"""s1 python, s2 typescript; the logic class sends hover to all."""

import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "doc-filter-routing"
    ),
)
from dfkit import toy


def servers():
    return [
        toy('s1', {'languages': ['python']}),
        toy('s2', {'languages': ['typescript']}),
    ]


def logic_class():
    from rassumfrassum.frassum import LspLogic

    class AllHover(LspLogic):
        """The Vue3Logic shape: hover to every server."""

        async def on_client_request(self, method, params, servers):
            if method == 'textDocument/hover':
                return list(self.ordered)
            return await super().on_client_request(method, params, servers)

    return AllHover
