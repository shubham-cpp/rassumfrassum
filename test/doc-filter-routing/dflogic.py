"""A logic class for the doc-filter scenarios: 'rass/stats' answers
LspLogic.stats()."""

import os

from rassumfrassum.frassum import DirectResponse, LspLogic


class StatsLogic(LspLogic):
    async def on_client_request(self, method, params, servers):
        if method == 'rass/stats':
            return DirectResponse(payload=self.stats())
        return await super().on_client_request(method, params, servers)


class LongAggLogic(LspLogic):
    """Push aggregation waits DF_AGG_MS, so an early publish is not
    the timer's."""

    def get_aggregation_timeout_ms(self, method):
        if method == 'textDocument/publishDiagnostics':
            return int(os.environ['DF_AGG_MS'])
        return super().get_aggregation_timeout_ms(method)
