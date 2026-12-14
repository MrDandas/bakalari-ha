"""Confirming and marking as read either work or say that they did not."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

from async_bakalari_api.const import EndPoint
from async_bakalari_api.exceptions import Ex
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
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
from tests.fakes import PAYLOAD, raw_message


class Server:
    """Server with one mailbox that accepts confirmations."""

    def __init__(
        self,
        *messages: dict[str, Any],
        put: Exception | None = None,
        works: bool = True,
    ) -> None:
        """Store the mailbox; `put` is raised, `works` says if it took effect."""
        self.messages = {m["Id"]: m for m in messages}
        self.put, self.works = put, works
        self.puts: list[str | None] = []

    async def send_auth_request(
        self, endpoint: EndPoint, extend: str | None = None, **_: Any
    ) -> dict[str, Any] | None:
        """Answer like the real server."""
        if endpoint is EndPoint.KOMENS_UNREAD:
            return {"Messages": list(self.messages.values())}
        assert endpoint is EndPoint.KOMENS_MARK_READ
        self.puts.append(extend)
        if self.works and extend and extend.endswith("/mark-as-confirmed"):
            self.messages[extend.split("/")[1]]["Confirmed"] = True
        if self.put:
            raise self.put
        return None


def _client(server: Any) -> BakalariClient:
    client = BakalariClient(hass=object(), entry=object(), child_id="c1")  # pyright: ignore[]
    client._is_lib = AsyncMock(return_value=server)
    client._save_tokens_if_changed = AsyncMock()
    client._reset_tokens_and_client = AsyncMock()
    client._start_reauth = AsyncMock()
    return client


def _asks(mid: str = "1", **fields: Any) -> dict[str, Any]:
    return raw_message(mid, **{"CanConfirm": True, "Confirmed": False, **fields})


async def test_confirm() -> None:
    """The message is confirmed on the server."""
    server = Server(_asks("1"), _asks("2"))
    await _client(server).async_confirm_message("1")
    assert server.puts == ["/1/mark-as-confirmed"]
    assert not server.messages["2"]["Confirmed"]


async def test_confirming_twice_is_fine() -> None:
    """Both parents may tap the button."""
    server = Server(_asks("1", Confirmed=True))
    await _client(server).async_confirm_message("1")
    assert server.puts == []


@pytest.mark.parametrize(
    "error", [Ex.TimeoutException("x"), Ex.BadRequestException("x")]
)
async def test_error_after_it_worked_is_a_success(error: Exception) -> None:
    """The server may confirm and still fail to answer."""
    await _client(Server(_asks(), put=error)).async_confirm_message("1")


@pytest.mark.parametrize("error", [None, Ex.TimeoutException("x")])
async def test_not_confirmed_afterwards_is_an_error(error: Exception | None) -> None:
    """A reply without an error is no proof."""
    with pytest.raises(HomeAssistantError):
        await _client(Server(_asks(), put=error, works=False)).async_confirm_message(
            "1"
        )


@pytest.mark.parametrize(
    "message", [raw_message("other"), raw_message("1", Confirmed=False)]
)
async def test_nothing_is_sent_for_a_wrong_message(message: dict[str, Any]) -> None:
    """Unknown, or does not ask for it."""
    server = Server(message)
    with pytest.raises(HomeAssistantError):
        await _client(server).async_confirm_message("1")
    assert server.puts == []


async def test_expired_login_is_an_error_and_asks_for_a_new_one() -> None:
    """The caller hears about it and Home Assistant asks to log in."""
    server = AsyncMock()
    server.send_auth_request.side_effect = Ex.RefreshTokenExpired("x")
    client = _client(server)
    with pytest.raises(HomeAssistantError):
        await client.async_confirm_message("1")
    client._start_reauth.assert_awaited_once()  # pyright: ignore[]


async def test_no_login_is_an_error() -> None:
    """Without tokens there is no library to call."""
    with pytest.raises(HomeAssistantError):
        await _client(None).async_confirm_message("1")


async def test_mark_as_read_reports_a_failure() -> None:
    """It used to look like it worked."""
    server = Server(raw_message("1"), put=Ex.BadRequestException("x"))
    with pytest.raises(HomeAssistantError):
        await _client(server).message_mark_as_read("1")
    server.put = None
    await _client(server).message_mark_as_read("1")
    assert server.puts == ["/1/mark-as-read"] * 2


async def test_actions(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    """The child is optional, the message is not, a failure reaches the caller."""
    PAYLOAD.clear()
    PAYLOAD.update(
        {"PercentageThreshold": 0.18, "Absences": [], "AbsencesPerSubject": []}
    )
    child = {
        "user_id": "c1",
        "username": "user",
        "server": "https://example.com",
        "name": "Anna",
        "surname": "Svoboda",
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

    async def call(action: str, **data: Any) -> None:
        await hass.services.async_call(DOMAIN, action, data, blocking=True)

    for action, method in (
        ("confirm_message", "async_confirm_message"),
        ("mark_message_as_seen", "message_mark_as_read"),
    ):
        with patch.object(BakalariClient, method, AsyncMock()) as done:
            await call(action, message_id="1")
            # Templates may turn a numeric ID into a number
            await call(action, message_id=1, child_key="https://example.com|c1")
            assert [c.args for c in done.await_args_list] == [("1",), ("1",)]
            with pytest.raises(vol.Invalid):
                await call(action)
            with pytest.raises(HomeAssistantError):
                await call(action, message_id="1", child_key="nobody")
            done.side_effect = HomeAssistantError("down")
            with pytest.raises(HomeAssistantError):
                await call(action, message_id="1")
