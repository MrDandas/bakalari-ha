"""Coordinator for noticeboard posts."""

from __future__ import annotations

from typing import Any

from .api import BakalariClient
from .coordinator_komens import KomensCoordinator


class BakalariNoticeboardCoordinator(KomensCoordinator):
    """Fetch noticeboard posts."""

    kind = "noticeboard"
    event_type = "bakalari_new_noticeboard_message"

    async def _async_fetch(self, client: BakalariClient) -> list[dict[str, Any]] | None:
        return await client.async_fetch_noticeboard()
