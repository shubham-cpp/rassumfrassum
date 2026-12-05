"""Logic for server-handler-exception: it raises while handling s1's
'boom' notification, and s1's reply to 'textDocument/definition'."""

from rassumfrassum.frassum import LspLogic, Server
from rassumfrassum.json import JSON


class BoomLogic(LspLogic):
    async def on_server_notification(
        self, method: str, params: JSON, source: Server
    ) -> None:
        if method == 'boom':
            raise RuntimeError('boom in on_server_notification')
        await super().on_server_notification(method, params, source)

    async def on_server_response(
        self,
        method: str | None,
        request_params: JSON,
        payload: JSON,
        is_error: bool,
        server: Server,
    ) -> None:
        if method == 'textDocument/definition':
            raise RuntimeError('boom in on_server_response')
        await super().on_server_response(
            method, request_params, payload, is_error, server
        )
