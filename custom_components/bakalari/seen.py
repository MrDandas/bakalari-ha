"""Remember which messages were already reported, also across restarts."""

from __future__ import annotations

from collections.abc import Collection, Iterable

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

    async def async_load(self, children: Collection[str]) -> None:
        """Read the storage, once, and forget children that were removed."""
        if self._ids is not None:
            return
        stored = await self._store.async_load() or {}
        # Another check may have loaded it in the meantime.
        if self._ids is None:
            self._ids = {c: set(ids) for c, ids in stored.items() if c in children}
            if len(self._ids) < len(stored):
                await self._async_save()

    def get(self, child_key: str) -> set[str] | None:
        """Return the child's reported IDs, None before the first successful check."""
        return (self._ids or {}).get(child_key)

    async def async_add(self, child_key: str, ids: Iterable[str]) -> None:
        """Remember these messages. Takes effect before the first await."""
        assert self._ids is not None, "load first"
        self._ids.setdefault(child_key, set()).update(ids)
        await self._async_save()

    async def _async_save(self) -> None:
        await self._store.async_save(
            {child: sorted(known) for child, known in (self._ids or {}).items()}
        )

    async def async_remove(self) -> None:
        """Delete the storage."""
        await self._store.async_remove()
