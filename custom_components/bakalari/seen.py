"""Remember which messages were already reported, also across restarts."""

from __future__ import annotations

from collections.abc import Iterable

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

STORAGE_VERSION = 1


class SeenMessages:
    """IDs of reported messages per child, kept in Home Assistant's storage."""

    def __init__(self, hass: HomeAssistant, entry_id: str, name: str) -> None:
        """Prepare the storage for one list of messages."""
        self._store: Store[dict[str, list[str]]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.{name}"
        )
        self._ids: dict[str, set[str]] | None = None

    async def async_load(self) -> None:
        """Read the storage, once."""
        if self._ids is None:
            stored = await self._store.async_load() or {}
            # Another check may have loaded it in the meantime.
            if self._ids is None:
                self._ids = {child: set(ids) for child, ids in stored.items()}

    def get(self, child_key: str) -> set[str] | None:
        """Return the child's reported IDs, None before the first successful check."""
        return (self._ids or {}).get(child_key)

    async def async_add(self, child_key: str, ids: Iterable[str]) -> None:
        """Remember these messages. Takes effect before the first await."""
        assert self._ids is not None, "load first"
        self._ids.setdefault(child_key, set()).update(ids)
        await self._store.async_save(
            {child: sorted(known) for child, known in self._ids.items()}
        )

    async def async_remove(self) -> None:
        """Delete the storage."""
        await self._store.async_remove()
