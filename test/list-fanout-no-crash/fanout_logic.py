"""Logic for list-fanout-no-crash: fan some methods out to every server."""

from rassumfrassum.frassum import LspLogic

FANNED = ('textDocument/foldingRange', 'x/list', 'x/allerr')


class FanoutLogic(LspLogic):
    async def on_client_request(self, method, params, servers):
        if method in FANNED:
            return servers
        return await super().on_client_request(method, params, servers)
