"""Logic class for generic-list-merge test: fan workspace/symbol out."""

from rassumfrassum.frassum import LspLogic


class ListLogic(LspLogic):
    async def on_client_request(self, method, params, servers):
        if method == 'workspace/symbol':
            return servers
        return await super().on_client_request(method, params, servers)
