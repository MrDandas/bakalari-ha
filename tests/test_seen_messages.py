"""New messages are reported once: not twice, not never, also across restarts."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import CoreState, Event, HomeAssistant, callback
from homeassistant.helpers.update_coordinator import UpdateFailed
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
)

from custom_components.bakalari.children import ChildrenIndex
from custom_components.bakalari.const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)
from custom_components.bakalari.coordinator_messages import BakalariMessagesCoordinator
from custom_components.bakalari.coordinator_noticeboard import (
    BakalariNoticeboardCoordinator,
)
from custom_components.bakalari.messages import parse_message
from tests.fakes import PAYLOAD, raw_message

KINDS = {
    "messages": (
        BakalariMessagesCoordinator,
        "async_get_messages",
        "bakalari_new_message",
    ),
    "noticeboard": (
        BakalariNoticeboardCoordinator,
        "async_fetch_noticeboard",
        "bakalari_new_noticeboard_message",
    ),
}


def _child(user_id: str, name: str) -> dict[str, str]:
    return {
        "user_id": user_id,
        "username": "user",
        "server": "https://example.com",
        "name": name,
        "surname": "Svoboda",
        "school": "School",
    }


def _entry(hass: HomeAssistant, *names: str) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        entry_id="entry1",
        data={
            CONF_CREDENTIALS: {
                n: {CONF_ACCESS_TOKEN: "a", CONF_REFRESH_TOKEN: "r"} for n in names
            }
        },
        options={CONF_CHILDREN: {n: _child(n, n) for n in names}},
    )
    entry.add_to_hass(hass)
    return entry


class Box:
    """One kind of coordinator with a mailbox the test fills."""

    def __init__(self, hass: HomeAssistant, kind: str) -> None:
        """Create the entry and the first coordinator."""
        self.hass = hass
        self.cls, self.method, event = KINDS[kind]
        self.entry = _entry(hass, "Anna")
        self.fetch = AsyncMock()
        self.events: list[Event] = async_capture_events(hass, event)
        self.restart()

    def restart(self) -> None:
        """Start over with a new coordinator; only the storage survives."""
        children = ChildrenIndex.from_entry(self.entry)
        client = SimpleNamespace(**{self.method: self.fetch})
        self.coord = self.cls(
            self.hass,
            self.entry,
            children,
            {c.key: client for c in children.children},  # pyright: ignore[]
        )

    async def check(self, *mids: str, **fields: Any) -> None:
        """Run one check that finds these messages."""
        self.fetch.return_value = [
            parse_message(raw_message(m, **fields)) for m in mids
        ]
        await self.coord.async_refresh()
        await self.hass.async_block_till_done()

    @property
    def reported(self) -> list[str]:
        """IDs of the reported messages, in order."""
        return [e.data["message"]["mid"] for e in self.events]


@pytest.fixture(params=list(KINDS))
async def box(hass: HomeAssistant, request, freezer) -> Box:
    """Both coordinators, at noon in Prague."""
    await hass.config.async_set_time_zone("Europe/Prague")
    freezer.move_to("2026-10-06 12:00:00+02:00")
    return Box(hass, request.param)


async def test_first_check_reports_nothing_then_only_new(box: Box) -> None:
    """The existing mailbox is not news."""
    await box.check("1", "2")
    assert box.reported == []
    await box.check("3", "1", "2")
    await box.check("3", "1", "2")
    assert box.reported == ["3"]
    assert box.events[0].data["child_name"] == "Anna"
    assert box.events[0].data["child_key"] == "https://example.com|Anna"


async def test_same_title_is_still_a_new_message(box: Box) -> None:
    """Teachers reuse titles."""
    await box.check("1", title="Informace")
    await box.check("2", "1", title="Informace")
    assert box.reported == ["2"]


async def test_several_new_messages_are_reported_oldest_first(box: Box) -> None:
    """The chat reads top to bottom."""
    await box.check()
    box.fetch.return_value = [
        parse_message(raw_message("b", SentDate="2026-10-06T11:00:00+02:00")),
        parse_message(raw_message("a", SentDate="2026-10-06T09:00:00+02:00")),
    ]
    await box.coord.async_refresh()
    assert box.reported == ["a", "b"]


async def test_restart_repeats_nothing_and_loses_nothing(box: Box) -> None:
    """A message that came while Home Assistant was down is reported after start."""
    await box.check("1")
    box.restart()
    box.hass.set_state(CoreState.starting)
    await box.check("2", "1")
    assert box.reported == []  # automations are not listening yet
    box.hass.set_state(CoreState.running)
    await box.check("2", "1")
    assert box.reported == ["2"]


async def test_failed_check_is_a_failure(box: Box) -> None:
    """A failed first check must not turn the whole mailbox into news."""
    box.fetch.return_value = None
    await box.coord.async_refresh()
    assert box.coord.last_update_success is False
    with pytest.raises(UpdateFailed):
        await box.coord._async_update_data()
    await box.check("1", "2")
    assert box.coord.last_update_success is True
    assert box.reported == []


async def test_quiet_hours(box: Box, freezer) -> None:
    """No requests at night; the first morning check delivers."""
    await box.check("1")
    calls = box.fetch.await_count
    for night in ("2026-10-06 20:00:00+02:00", "2026-10-07 05:59:00+02:00"):
        freezer.move_to(night)
        await box.check("2", "1")
    assert box.fetch.await_count == calls
    assert (box.reported, box.coord.last_update_success) == ([], True)
    freezer.move_to("2026-10-07 06:00:00+02:00")
    await box.check("2", "1")
    assert box.reported == ["2"]


async def test_quiet_hours_do_not_hide_a_failure(box: Box, freezer) -> None:
    """An outage keeps showing as one overnight."""
    await box.check("1")
    box.fetch.return_value = None
    await box.coord.async_refresh()
    freezer.move_to("2026-10-06 22:00:00+02:00")
    await box.coord.async_refresh()
    assert box.coord.last_update_success is False


async def test_marking_before_the_first_check_is_not_a_first_check(
    hass: HomeAssistant, freezer
) -> None:
    """Otherwise the rest of the mailbox would become news."""
    await hass.config.async_set_time_zone("Europe/Prague")
    freezer.move_to("2026-10-06 12:00:00+02:00")
    box = Box(hass, "messages")
    client = box.coord._clients["https://example.com|Anna"]
    client.message_mark_as_read = AsyncMock()  # pyright: ignore[]
    await box.coord.async_mark_message_seen("1", "https://example.com|Anna")
    client.message_mark_as_read.assert_awaited_once_with("1")  # pyright: ignore[]
    await box.check("1", "2")
    assert box.reported == []


async def test_child_added_later_starts_quietly(hass: HomeAssistant, freezer) -> None:
    """The second child's old messages are not news either."""
    await hass.config.async_set_time_zone("Europe/Prague")
    freezer.move_to("2026-10-06 12:00:00+02:00")
    box = Box(hass, "messages")
    await box.check("1")
    options = {CONF_CHILDREN: {n: _child(n, n) for n in ("Anna", "Boris")}}
    hass.config_entries.async_update_entry(box.entry, options=options)
    box.restart()
    await box.check("1", "2")
    assert [(e.data["child_name"], e.data["message"]["mid"]) for e in box.events] == [
        ("Anna", "2")
    ]


async def test_removed_and_added_again_starts_quietly(
    hass: HomeAssistant, freezer
) -> None:
    """What came in between is not news, like for any added child."""
    await hass.config.async_set_time_zone("Europe/Prague")
    freezer.move_to("2026-10-06 12:00:00+02:00")
    box = Box(hass, "messages")
    for names, mids in (
        (("Anna", "Boris"), "1"),
        (("Anna",), "1"),
        (("Anna", "Boris"), "12"),
    ):
        options = {CONF_CHILDREN: {n: _child(n, n) for n in names}}
        hass.config_entries.async_update_entry(box.entry, options=options)
        box.restart()
        await box.check(*mids)
    assert [e.data["child_name"] for e in box.events] == ["Anna"]


async def test_check_interrupted_by_a_reload_reports_nothing(box: Box) -> None:
    """The new coordinator reports it, the old one must not do it as well."""
    await box.check("1")

    async def _reload_meanwhile(*_: Any) -> list[dict[str, Any]]:
        await box.coord.async_shutdown()
        return [parse_message(raw_message("2"))]

    box.fetch.side_effect = _reload_meanwhile
    await box.coord.async_refresh()
    assert box.reported == []
    box.fetch.side_effect = None
    box.restart()
    await box.check("2", "1")
    assert box.reported == ["2"]


async def test_actions_work_while_the_first_check_reports(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None, freezer
) -> None:
    """After a reload an automation reacts before the setup is finished."""
    await hass.config.async_set_time_zone("Europe/Prague")
    freezer.move_to("2026-10-06 12:00:00+02:00")
    PAYLOAD.clear()
    PAYLOAD.update(
        {"PercentageThreshold": 0.18, "Absences": [], "AbsencesPerSubject": []}
    )
    entry = _entry(hass, "Anna")
    available: list[bool] = []
    hass.bus.async_listen(
        "bakalari_new_message",
        callback(
            lambda _: available.append(
                hass.services.has_service(DOMAIN, "mark_message_as_seen")
            )
        ),
    )
    with patch(
        "custom_components.bakalari.api.BakalariClient.async_get_messages",
        AsyncMock(return_value=[]),
    ) as fetch:
        assert await hass.config_entries.async_setup(entry.entry_id)
        fetch.return_value = [parse_message(raw_message("1"))]
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert available == [True]


async def test_setup_checks_again_once_started_and_cleans_up(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None, freezer
) -> None:
    """Through the real setup: down server = unavailable, start = another check."""
    await hass.config.async_set_time_zone("Europe/Prague")
    freezer.move_to("2026-10-06 12:00:00+02:00")
    PAYLOAD.clear()
    PAYLOAD.update(
        {"PercentageThreshold": 0.18, "Absences": [], "AbsencesPerSubject": []}
    )
    entry = _entry(hass, "Anna")
    hass.set_state(CoreState.starting)
    with patch(
        "custom_components.bakalari.api.BakalariClient.async_get_messages",
        AsyncMock(return_value=None),
    ) as fetch:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        state = next(s for s in hass.states.async_all() if "messages" in s.entity_id)
        assert state.state == STATE_UNAVAILABLE

        fetch.return_value = [parse_message(raw_message("1"))]
        await hass.async_start()
        await hass.async_block_till_done()
        assert hass.states.get(state.entity_id).state == "1"  # pyright: ignore[]

    assert await hass.config_entries.async_remove(entry.entry_id)
    with patch("homeassistant.helpers.storage.Store.async_save") as save:
        box = Box(hass, "messages")
        await box.check("1", "2")
        assert box.reported == []  # nothing remembered from the removed entry
        assert save.called
