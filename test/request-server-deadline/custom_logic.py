"""Logic for request-server-deadline.  It breaks the hook rule on
purpose: it awaits request_server and request_client inline."""

import asyncio

from rassumfrassum.frassum import LspLogic
from rassumfrassum.json import JSON


class DeadlineLogic(LspLogic):
    async def on_client_notification(self, method: str, params: JSON) -> None:
        await super().on_client_notification(method, params)
        if method == 'test/askServer':
            ask = self.request_server(self.primary, 'custom/never', {})
        elif method == 'test/askClient':
            ask = self.request_client('custom/ask', {})
        else:
            return
        try:
            await ask
            outcome = 'answered'
        except asyncio.TimeoutError:
            outcome = 'timeout'
        await self.notify_client(
            'test/result', {'which': method, 'outcome': outcome}
        )
