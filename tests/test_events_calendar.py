"""School events in HA: two calendars per child and the class-change event."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

from homeassistant.core import CoreState, HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_get_translations
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
)

from custom_components.bakalari.const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)
from tests.fakes import PAYLOAD, FakeLib
from tests.test_events import _ev

SERVER: dict[str, Any] = {}


async def _answer(self, endpoint: Any, extend: str | None = None, **_: Any) -> Any:
    url = getattr(endpoint, "endpoint", "")
    if url == "/api/3/user":
        return {"Class": {"Id": "3K", "Abbrev": SERVER["class"]}}
    if url == "/api/3/events/my":
        return {"Events": SERVER["my"]}
    if url == "/api/3/events/public":
        return {"Events": SERVER["public"]}
    return {"Messages": []}


@pytest.fixture
async def entry(hass: HomeAssistant, enable_custom_integrations: None, fake_api: None):
    """Anna in 2.C with a class event, a club event and a school-wide one."""
    await hass.config.async_set_time_zone("Europe/Prague")
    PAYLOAD.clear()
    PAYLOAD.update(
        {"PercentageThreshold": 0.18, "Absences": [], "AbsencesPerSubject": []}
    )
    SERVER.update(
        {
            "class": "2.C",
            "my": [],
            "public": [
                _ev("A", title="Beseda v knihovně", classes=["2.C (celá)"]),
                _ev("B", title="Čokoládová bojovka", kind="AŠD"),
                _ev("C", title="Schůzka rodičů 1. ročník", kind="SpSR"),
                _ev("D", title="Jen 4.E", classes=["4.E (celá)"]),
            ],
        }
    )
    child = {
        "user_id": "c1",
        "username": "u",
        "server": "https://example.com",
        "name": "Anna",
        "surname": "S",
        "school": "S",
    }
    e = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={
            CONF_CREDENTIALS: {"c1": {CONF_ACCESS_TOKEN: "a", CONF_REFRESH_TOKEN: "r"}}
        },
        options={CONF_CHILDREN: {"c1": child}},
    )
    e.add_to_hass(hass)
    with (
        patch.object(FakeLib, "send_auth_request", _answer),
        # Checks are skipped after 20:00; don't let the wall clock decide the tests
        patch(
            "custom_components.bakalari.coordinator_events.in_active_hours",
            return_value=True,
        ),
    ):
        assert await hass.config_entries.async_setup(e.entry_id)
        await hass.async_block_till_done()
        yield e


def _entity(hass: HomeAssistant, entry: MockConfigEntry, which: str) -> str:
    reg = er.async_get(hass)
    eid = reg.async_get_entity_id(
        "calendar", DOMAIN, f"{entry.entry_id}:https://example.com|c1:events_{which}"
    )
    assert eid
    return eid


async def _titles(hass: HomeAssistant, entity_id: str) -> list[str]:
    r = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": entity_id,
            "start_date_time": "2026-10-01 00:00:00",
            "end_date_time": "2026-10-31 00:00:00",
        },
        blocking=True,
        return_response=True,
    )
    return [e["summary"] for e in r[entity_id]["events"]]  # type: ignore[index]


async def test_two_calendars(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """His class + club in one, school-wide in the other, other classes nowhere."""
    mine, school = _entity(hass, entry, "mine"), _entity(hass, entry, "school")
    assert sorted(await _titles(hass, mine)) == [
        "Beseda v knihovně",
        "Čokoládová bojovka",
    ]
    assert await _titles(hass, school) == ["Schůzka rodičů 1. ročník"]
    assert (
        hass.states.get(mine)
        .attributes["friendly_name"]
        .endswith("School events - Anna")
    )


async def test_class_change_reported_once(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """2.C -> 3.C fires one event; the calendar follows the new class."""
    events = async_capture_events(hass, "bakalari_class_changed")
    coord = hass.data[DOMAIN][entry.entry_id]["events"]
    SERVER["class"] = "3.C"
    SERVER["public"].append(_ev("E", title="Pro 3.C", classes=["3.C (celá)"]))
    await coord.async_refresh()
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert [e.data for e in events] == [
        {
            "child_key": "https://example.com|c1",
            "child_name": "Anna",
            "old": "2.C",
            "new": "3.C",
        }
    ]
    assert sorted(await _titles(hass, _entity(hass, entry, "mine"))) == [
        "Pro 3.C",
        "Čokoládová bojovka",
    ]


async def test_class_change_waits_for_started(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """While HA is starting nobody would hear it, so it's reported on the next check."""
    events = async_capture_events(hass, "bakalari_class_changed")
    coord = hass.data[DOMAIN][entry.entry_id]["events"]
    SERVER["class"] = "3.C"
    hass.set_state(CoreState.starting)
    await coord.async_refresh()
    assert events == []
    hass.set_state(CoreState.running)
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert len(events) == 1


async def test_failed_fetch_keeps_last_events(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """A failed check keeps showing the last good events."""
    coord = hass.data[DOMAIN][entry.entry_id]["events"]

    async def down(self, endpoint: Any, extend: str | None = None, **_: Any) -> Any:
        raise TimeoutError

    with patch.object(FakeLib, "send_auth_request", down):
        await coord.async_refresh()
    assert not coord.last_update_success
    assert coord.events("https://example.com|c1", "mine")
    # Still available, so the 18:00 reminder gets the events
    mine = _entity(hass, entry, "mine")
    assert hass.states.get(mine).state != "unavailable"
    assert sorted(await _titles(hass, mine)) == [
        "Beseda v knihovně",
        "Čokoládová bojovka",
    ]


async def test_english_names_keep_old_entity_ids(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """New installs get English ids; ids made when the names were Czech stay."""
    reg = er.async_get(hass)
    uid = f"{entry.entry_id}:https://example.com|c1:messages"
    eid = reg.async_get_entity_id("sensor", DOMAIN, uid)
    assert eid
    assert eid.endswith("_messages_anna")

    old = "sensor.bakalari_anna_zpravy_anna"
    reg.async_update_entity(eid, new_entity_id=old)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert reg.async_get_entity_id("sensor", DOMAIN, uid) == old
    state = hass.states.get(old)
    assert state
    assert state.attributes["friendly_name"].endswith("Messages - Anna")


async def test_settings_have_english_labels(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """HA finds our texts, also for users with another language."""
    for language in ("en", "cs"):
        texts = await async_get_translations(hass, language, "options", {DOMAIN})
        key = f"component.{DOMAIN}.options.step.add_child.title"
        assert texts[key] == "Add a child"
