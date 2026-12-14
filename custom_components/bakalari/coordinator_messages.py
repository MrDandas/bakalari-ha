"""Coordinator for received Komens messages."""

from __future__ import annotations

from typing import Any

from .api import BakalariClient
from .coordinator_komens import KomensCoordinator


class BakalariMessagesCoordinator(KomensCoordinator):
    """Fetch received messages."""

    kind = "messages"
    event_type = "bakalari_new_message"

    async def _async_fetch(self, client: BakalariClient) -> list[dict[str, Any]] | None:
        return await client.async_get_messages()

    async def async_mark_message_seen(self, message_id: str, child_key: str) -> None:
        """Mark a message as read on the server and never report it as new."""
        await self._seen.async_load(self._clients)
        # Before the first successful check there is nothing to add to.
        if self._seen.get(child_key) is not None:
            await self._seen.async_add(child_key, [message_id])
        await self._clients[child_key].message_mark_as_read(message_id)
