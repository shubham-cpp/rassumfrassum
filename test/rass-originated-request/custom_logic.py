"""Custom LSP logic for testing rass-originated requests."""

import asyncio
from typing import ClassVar

from rassumfrassum.frassum import LspLogic
from rassumfrassum.json import JSON


class CustomLogic(LspLogic):
    """Custom logic that makes requests to servers independently.

    A hook must not await request_server inline: that would stall the
    dispatcher.  It spawns a task instead (SPEC-core-protocol §1.5)."""

    # Strong references, so the tasks are not collected mid-flight
    _tasks: ClassVar[set[asyncio.Task]] = set()

    async def on_client_notification(self, method: str, params: JSON) -> None:
        """Intercept dummy_client_notif and make a request to the server."""
        await super().on_client_notification(method, params)

        if method == 'dummy_client_notif':
            task = asyncio.create_task(self._ask_primary())
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def _ask_primary(self) -> None:
        # Make a request to the primary server
        is_error, response = await self.request_server(
            self.primary, 'dummy_method', {}
        )

        # Verify the response
        if not is_error and response == 42:
            # Send notification back to client
            await self.notify_client('dummy_server_notif', {'value': response})
        else:
            # Send error notification
            await self.notify_client(
                'dummy_server_notif',
                {
                    'error': 'Unexpected response',
                    'is_error': is_error,
                    'response': response,
                },
            )
