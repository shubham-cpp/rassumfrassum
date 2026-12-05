"""Logic for progress-token-namespacing: the client request
'$/test/progressTokens' is answered with {label: progress_tokens_of}."""

from rassumfrassum.frassum import DirectResponse, LspLogic, Server
from rassumfrassum.json import JSON


class TokensLogic(LspLogic):
    async def on_client_request(
        self, method: str, params: JSON, servers: list[Server]
    ) -> list[Server] | DirectResponse:
        if method == '$/test/progressTokens':
            return DirectResponse(
                {
                    s.label: self.progress_tokens_of(s)
                    for s in self.servers.values()
                }
            )
        return await super().on_client_request(method, params, servers)
