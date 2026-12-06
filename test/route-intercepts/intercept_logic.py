"""A logic class that intercepts hover: every capable server answers
(as Vue3Logic does)."""

from rassumfrassum.frassum import LspLogic


class InterceptLogic(LspLogic):
    intercepts = frozenset({'hover'})

    async def on_client_request(self, method, params, servers):
        if method == 'textDocument/hover':
            return [s for s in servers if s.supports('hoverProvider')]
        return await super().on_client_request(method, params, servers)
