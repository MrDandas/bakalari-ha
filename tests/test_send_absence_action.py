"""The `bakalari.send_absence` action as automations see it."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import voluptuous as vol

from custom_components.bakalari.api import BakalariClient
from custom_components.bakalari.const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)
from tests.fakes import PAYLOAD

DRAFT = {"status": "draft", "teacher": "Učitelka", "message": ""}
SENT = {"status": "sent", "teacher": "Učitelka", "message": ""}


@pytest.fixture
async def setup(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    """One child, Matyáš, in Prague."""
    await hass.config.async_set_time_zone("Europe/Prague")
    PAYLOAD.clear()
    PAYLOAD.update(
        {"PercentageThreshold": 0.18, "Absences": [], "AbsencesPerSubject": []}
    )
    child = {
        "user_id": "c1",
        "username": "user",
        "server": "https://example.com",
        "name": "Matyáš",
        "surname": "S",
        "school": "School",
    }
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={
            CONF_CREDENTIALS: {"c1": {CONF_ACCESS_TOKEN: "a", CONF_REFRESH_TOKEN: "r"}}
        },
        options={CONF_CHILDREN: {"c1": child}},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _call(hass: HomeAssistant, **data: Any) -> dict[str, Any]:
    return await hass.services.async_call(
        DOMAIN, "send_absence", data, blocking=True, return_response=True
    )  # type: ignore[return-value]


async def test_preview_from_command(hass: HomeAssistant, setup: None) -> None:
    """Default is a preview; nothing is sent."""
    with (
        patch.object(
            BakalariClient, "async_absence_draft", AsyncMock(return_value=DRAFT)
        ) as draft,
        patch.object(BakalariClient, "async_send_absence", AsyncMock()) as send,
    ):
        r = await _call(hass, command="18.12. 7:00-8:40 Logopedie", today="2026-12-26")
    assert send.await_count == 0
    start, end = draft.await_args.args
    assert start.isoformat() == "2026-12-18T07:00:00+01:00"
    assert end.isoformat() == "2026-12-18T08:40:00+01:00"
    assert r["status"] == "draft"
    assert r["child"] == "Matyáš"
    assert r["teacher"] == "Učitelka"
    assert r["reason"] == "Logopedie"
    assert r["whole_day"] is False
    assert r["summary"] == "Matyáš · pá 18.12.2026 · 7:00–8:40 · Logopedie"


async def test_today_pins_relative_words(hass: HomeAssistant, setup: None) -> None:
    """`zítra` means the day after the command was written."""
    with patch.object(
        BakalariClient, "async_send_absence", AsyncMock(return_value=SENT)
    ) as send:
        r = await _call(hass, command="zítra", today="2026-12-26", confirm=True)
    assert r["status"] == "sent"
    start, end, reason = send.await_args.args
    assert (start.isoformat(), end.isoformat()) == (
        "2026-12-27T00:00:00+01:00",
        "2026-12-27T23:59:59+01:00",
    )
    assert reason == "Rodinné důvody"
    assert r["summary"] == "Matyáš · ne 27.12.2026 · celý den · Rodinné důvody"


async def test_start_end(hass: HomeAssistant, setup: None) -> None:
    """Structured fields work too; naive times are local."""
    with patch.object(
        BakalariClient, "async_send_absence", AsyncMock(return_value=SENT)
    ) as send:
        r = await _call(
            hass,
            start="2026-12-18 07:00",
            end="2026-12-18 08:40",
            reason="Zubař",
            confirm=True,
        )
    assert send.await_args.args == (
        datetime(2026, 12, 18, 7, 0, tzinfo=dt_util.get_default_time_zone()),
        datetime(2026, 12, 18, 8, 40, tzinfo=dt_util.get_default_time_zone()),
        "Zubař",
    )
    assert r["status"] == "sent"


@pytest.mark.parametrize(
    "data",
    [
        {"command": "pondělí"},
        {"start": "2026-12-18 07:00"},
        {"start": "2026-12-18 09:00", "end": "2026-12-18 08:00"},
        {},
    ],
)
async def test_bad_input_is_refused_not_sent(
    hass: HomeAssistant, setup: None, data: dict[str, Any]
) -> None:
    """The chat gets the reason back; nothing is called."""
    with (
        patch.object(BakalariClient, "async_absence_draft", AsyncMock()) as draft,
        patch.object(BakalariClient, "async_send_absence", AsyncMock()) as send,
    ):
        r = await _call(hass, confirm=True, **data)
    assert r["status"] == "refused"
    assert r["message"]
    assert draft.await_count == send.await_count == 0


async def test_command_and_start_together_invalid(
    hass: HomeAssistant, setup: None
) -> None:
    """Either text or fields, not both."""
    with pytest.raises(vol.Invalid):
        await _call(hass, command="zítra", start="2026-12-18 07:00")


async def test_errors_reach_the_caller(hass: HomeAssistant, setup: None) -> None:
    """Server down before sending -> error; unknown child -> error."""
    with (
        patch.object(
            BakalariClient,
            "async_send_absence",
            AsyncMock(side_effect=HomeAssistantError("down")),
        ),
        pytest.raises(HomeAssistantError),
    ):
        await _call(hass, command="zítra", confirm=True)
    with pytest.raises(HomeAssistantError):
        await _call(hass, command="zítra", child_key="nobody")
