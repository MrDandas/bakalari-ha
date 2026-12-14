"""Shared part of the messages and noticeboard coordinators."""

from __future__ import annotations

from datetime import datetime, time, timedelta
import logging
from random import random
from typing import Any, ClassVar

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import BakalariClient
from .children import Child, ChildrenIndex
from .const import DOMAIN
from .seen import SeenMessages

_LOGGER = logging.getLogger(__name__)

DEFAULT_INTERVAL = 1800
# Nothing is fetched outside these hours (Home Assistant's time zone).
ACTIVE_FROM = time(6, 0)
ACTIVE_TO = time(20, 0)


def in_active_hours(now: datetime) -> bool:
    """Return whether the server should be asked at this time."""
    return ACTIVE_FROM <= now.time() < ACTIVE_TO


class KomensCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch one list of messages per child and report each new message once."""

    kind: ClassVar[str]
    event_type: ClassVar[str]

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        children: ChildrenIndex,
        clients: dict[str, BakalariClient],
    ) -> None:
        """Initialize the coordinator."""
        self.entry = entry
        self.children_index = children
        self._clients = clients
        self._seen = SeenMessages(hass, entry.entry_id, self.kind)

        # Interval with jitter so we don't stampede servers
        base = int(
            entry.options.get(f"scan_interval_{self.kind}", DEFAULT_INTERVAL)
            or DEFAULT_INTERVAL
        )
        super().__init__(
            hass=hass,
            logger=_LOGGER,
            name=f"{DOMAIN} {self.kind} coordinator ({entry.entry_id})",
            update_interval=timedelta(seconds=int(base * (0.9 + 0.2 * random()))),
        )

    async def _async_fetch(self, client: BakalariClient) -> list[dict[str, Any]] | None:
        """Fetch the list. None when it fails."""
        raise NotImplementedError

    def select_messages(
        self, child_key: str, limit: int | None = None
    ) -> list[dict[str, Any]]:
        """Return the messages of a child."""
        items: list[dict[str, Any]] = (self.data or {}).get(
            "messages_by_child", {}
        ).get(child_key, []) or []
        if limit is not None and limit >= 0:
            return items[:limit]
        return items

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch messages for each configured child."""
        if self.data is not None and not in_active_hours(dt_util.now()):
            if not self.last_update_success:
                raise UpdateFailed("The last check failed, next one in the morning")
            return self.data

        await self._seen.async_load(self._clients)
        messages_by_child: dict[str, list[dict[str, Any]]] = {}
        failed = 0
        for child in self.children_index.children:
            messages = await self._async_fetch(self._clients[child.key])
            if self._shutdown_requested:
                # Reloaded meanwhile, the new coordinator reports the messages.
                raise UpdateFailed("Integration was reloaded")
            if messages is None:
                failed += 1
                continue
            messages_by_child[child.key] = await self._async_report(child, messages)
        if failed:
            raise UpdateFailed(f"Fetching {self.kind} failed for {failed} child(ren)")
        return {"messages_by_child": messages_by_child, "last_sync_ok": True}

    async def _async_report(
        self, child: Child, messages: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Fire an event for each new message and return all with `is_new`."""
        known = self._seen.get(child.key)
        new: set[str] = set()
        if known is None:
            # First successful check: the existing mailbox is not news.
            await self._seen.async_add(child.key, (m["mid"] for m in messages))
        else:
            new = {m["mid"] for m in messages} - known
        # During startup automations are not listening yet. Leave the messages
        # unseen, async_setup_entry checks again once Home Assistant is running.
        if new and self.hass.state is CoreState.running:
            for message in sorted(messages, key=lambda m: m["sent_at"]):
                if message["mid"] in new:
                    self.hass.bus.async_fire(
                        self.event_type,
                        {
                            "child_key": child.key,
                            "child_name": child.short_name,
                            "message": message,
                        },
                    )
            await self._seen.async_add(child.key, new)
        return [{**m, "is_new": m["mid"] in new} for m in messages]
