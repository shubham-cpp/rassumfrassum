"""logic-state-hygiene: 'rass/stats' answers stats()."""

from rassumfrassum.frassum import DirectResponse, LspLogic


class StatsLogic(LspLogic):
    async def on_client_request(self, method, params, servers):
        if method == 'rass/stats':
            return DirectResponse(payload=self.stats())
        return await super().on_client_request(method, params, servers)
