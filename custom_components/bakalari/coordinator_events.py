"""School events coordinator: his events, school-wide events, his class."""

from __future__ import annotations

from datetime import timedelta
import logging
from random import random
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import BakalariClient
from .children import ChildrenIndex
from .const import CONF_CHILDREN, DOMAIN
from .coordinator_komens import in_active_hours
from .events import EventFilter, SchoolEvent, parse_events

_LOGGER = logging.getLogger(__name__)

DEFAULT_INTERVAL = 3 * 3600  # events change a few times a month
EVENT_CLASS_CHANGED = "bakalari_class_changed"


def class_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, str]]:
    """Where the last known class per child is kept."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.class")


class BakalariEventsCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch school events per child and split them into his and school-wide.

    ``data`` = ``{"by_child": {child_key: {"class": str | None,
    "mine": [SchoolEvent], "school": [SchoolEvent]}}}``.
    """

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
        self._store = class_store(hass, entry.entry_id)
        self._classes: dict[str, str] | None = None
        base = int(
            entry.options.get("scan_interval_events", DEFAULT_INTERVAL)
            or DEFAULT_INTERVAL
        )
        super().__init__(
            hass=hass,
            logger=_LOGGER,
            name=f"{DOMAIN} events coordinator ({entry.entry_id})",
            update_interval=timedelta(seconds=int(base * (0.9 + 0.2 * random()))),
        )

    def events(self, child_key: str, which: str) -> list[SchoolEvent]:
        """Return `mine` or `school` events of a child."""
        return list(
            ((self.data or {}).get("by_child", {}).get(child_key) or {}).get(which, [])
        )

    async def _async_update_data(self) -> dict[str, Any]:
        if self.data is not None and not in_active_hours(dt_util.now()):
            if not self.last_update_success:
                raise UpdateFailed("The last check failed, next one in the morning")
            return self.data
        if self._classes is None:
            self._classes = dict(await self._store.async_load() or {})

        previous = (self.data or {}).get("by_child", {})
        by_child: dict[str, dict[str, Any]] = {}
        failed = 0
        for child in self.children_index.children:
            raw = await self._clients[child.key].async_get_events()
            if raw is None:
                failed += 1
                if child.key in previous:
                    by_child[child.key] = previous[child.key]
                continue
            school_class = raw["class"]
            mine, school = parse_events(
                raw["my"], raw["public"], school_class, self._filter(child.key)
            )
            by_child[child.key] = {
                "class": school_class,
                "mine": mine,
                "school": school,
            }
            await self._check_class(child.key, child.short_name, school_class)
        if failed:
            raise UpdateFailed(f"Fetching events failed for {failed} child(ren)")
        return {"by_child": by_child}

    def _filter(self, child_key: str) -> EventFilter:
        """Return the child's event filter from the integration settings."""
        option_key = self.children_index.option_key_for_child(child_key) or ""
        child = (self.entry.options.get(CONF_CHILDREN) or {}).get(option_key) or {}
        return EventFilter.from_options(child)

    async def _check_class(
        self, child_key: str, name: str, school_class: str | None
    ) -> None:
        """Tell automations once when the class changes (2.C -> 3.C)."""
        assert self._classes is not None
        old = self._classes.get(child_key)
        if not school_class or school_class == old:
            return
        if old:
            if self.hass.state is not CoreState.running:
                return  # automations can't hear it yet; the next check reports it
            self.hass.bus.async_fire(
                EVENT_CLASS_CHANGED,
                {
                    "child_key": child_key,
                    "child_name": name,
                    "old": old,
                    "new": school_class,
                },
            )
        self._classes[child_key] = school_class
        await self._store.async_save(self._classes)
