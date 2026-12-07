"""Logic for resolve-echo-on-empty: a resolve whose data says
'nobody' is routed to no server by the logic's own override."""

from rassumfrassum.frassum import DirectResponse, LspLogic, Server
from rassumfrassum.json import JSON


class NobodyLogic(LspLogic):
    async def on_client_request(
        self, method: str, params: JSON, servers: list[Server]
    ) -> list[Server] | DirectResponse:
        if (params.get('data') or {}).get('nobody'):
            return []
        return await super().on_client_request(method, params, servers)
