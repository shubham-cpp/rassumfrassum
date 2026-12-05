"""aggregation-hygiene: hover fans out with a short timeout; ready()
dispatches early on 'early', shortens the wait on 'grace' and
may not lengthen it on 'long'; completion waits 1 s too;
'rass/stats' answers stats()."""

import dataclasses

from rassumfrassum.frassum import DirectResponse, LspLogic
from rassumfrassum.strategy import MethodSpec, Strategy

HOVER = MethodSpec(Strategy.MERGE, 'hover', merge='first', timeout_ms=1000)


def _text(item):
    p = item.payload
    return p.get('contents', {}).get('value') if isinstance(p, dict) else None


class HygieneLogic(LspLogic):
    def method_spec(self, method):
        if method == 'textDocument/hover':
            return HOVER
        spec = super().method_spec(method)
        if method == 'textDocument/completion':
            return dataclasses.replace(spec, timeout_ms=1000)
        return spec

    def ready(self, method, items, outstanding):
        texts = {_text(it) for it in items}
        if 'early' in texts:
            return True
        if 'grace' in texts:
            return 0.05
        if 'long' in texts:
            return 5.0  # never lengthens the wait
        return False

    async def on_client_request(self, method, params, servers):
        if method == 'rass/stats':
            return DirectResponse(payload=self.stats())
        return await super().on_client_request(method, params, servers)
