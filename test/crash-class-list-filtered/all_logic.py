"""A logic class that sends hover to every server it is given,
dead ones included: rass must filter them through admits()."""

from rassumfrassum.frassum import LspLogic


class AllLogic(LspLogic):
    async def on_client_request(self, method, params, servers):
        if method == 'textDocument/hover':
            return list(self.ordered)
        return await super().on_client_request(method, params, servers)
