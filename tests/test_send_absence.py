"""Sending an absence: once, only when asked, and honest about the result."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

from async_bakalari_api.exceptions import Ex
from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.bakalari import api
from custom_components.bakalari.api import BakalariClient

TZ = ZoneInfo("Europe/Prague")
START = datetime(2026, 12, 18, 7, 0, tzinfo=TZ)
END = datetime(2026, 12, 18, 8, 40, tzinfo=TZ)


def _teacher(code: str = "UABC", default: bool = True) -> dict[str, Any]:
    return {
        "Code": code,
        "IsDefault": default,
        "DisplayName": f"Učitel {code}",
        "Name": f"Učitel {code}",
    }


def _sent(mid: str, start: str, end: str, kind: str = "OMLUVENKA") -> dict[str, Any]:
    return {
        "Id": mid,
        "Type": kind,
        "DateFrom": start,
        "DateTo": end,
        "Title": "omluvenka",
        "Text": "x",
    }


class Server:
    """Komens with message types, a sent box and a send endpoint."""

    def __init__(
        self,
        *sent: dict[str, Any],
        teachers: list[dict[str, Any]] | None = None,
        post_error: Exception | None = None,
        stores: bool = True,
    ) -> None:
        """`post_error` is raised by the send, `stores` says if the send took effect."""
        self.sent = list(sent)
        self.teachers = [_teacher()] if teachers is None else teachers
        self.post_error, self.stores = post_error, stores
        self.posts: list[dict[str, Any]] = []

    async def send_auth_request(
        self, endpoint: Any, extend: str | None = None, **kw: Any
    ) -> Any:
        """Answer like the real server."""
        await asyncio.sleep(0)
        if endpoint.endpoint == "/api/3/komens/message-types":
            return {
                "MessageTypes": [
                    {
                        "Abbreviation": "OBECNA",
                        "RecipientsTypes": [
                            {"Code": "U", "Recipients": [_teacher("X", True)]}
                        ],
                    },
                    {
                        "Abbreviation": "OMLUVENKA",
                        "RecipientsTypes": [{"Code": "U", "Recipients": self.teachers}],
                    },
                ]
            }
        if endpoint.endpoint == "/api/3/komens/messages/sent":
            assert endpoint.method == "post"
            return {"Messages": list(self.sent)}
        assert (endpoint.endpoint, endpoint.method) == ("/api/3/komens/message", "post")
        body = kw["json"]
        self.posts.append(body)
        if self.stores:
            self.sent.append(
                _sent(f"n{len(self.posts)}", body["DateFrom"], body["DateTo"])
            )
        if self.post_error:
            raise self.post_error
        return {"Message": ""}


def _client(server: Any) -> BakalariClient:
    client = BakalariClient(hass=object(), entry=object(), child_id="c1")  # pyright: ignore[]
    client._is_lib = AsyncMock(return_value=server)
    client._save_tokens_if_changed = AsyncMock()
    client._reset_tokens_and_client = AsyncMock()
    client._start_reauth = AsyncMock()
    return client


@pytest.fixture(autouse=True)
def _no_wait(monkeypatch: pytest.MonkeyPatch) -> None:  # pyright: ignore[reportUnusedFunction]
    monkeypatch.setattr(api, "READBACK_DELAY", 0)
    # The module-wide lock binds to the first event loop that waits on it.
    monkeypatch.setattr(api, "_fetch_lock", asyncio.Lock())


async def test_draft_sends_nothing() -> None:
    """Draft sends nothing."""
    server = Server()
    result = await _client(server).async_absence_draft(START, END)
    assert result == {"status": "draft", "teacher": "Učitel UABC", "message": ""}
    assert server.posts == []


async def test_send_once_with_the_right_body() -> None:
    """Send once with the right body."""
    server = Server(
        _sent("1", "2026-12-03T00:00:00+01:00", "2026-12-03T23:59:59+01:00")
    )
    result = await _client(server).async_send_absence(START, END, "Logopedie")
    assert result["status"] == "sent"
    assert result["teacher"] == "Učitel UABC"
    assert len(server.posts) == 1
    body = server.posts[0]
    assert body["MessageType"] == "OMLUVENKA"
    assert body["RecipientType"] == "U"
    assert body["Recipients"] == ["UABC"]
    assert body["Text"] == "Logopedie"
    assert body["Title"] == ""
    assert body["DateFrom"] == "2026-12-18T07:00:00+01:00"
    assert body["DateTo"] == "2026-12-18T08:40:00+01:00"
    assert body["RequireConfirmation"] is False


@pytest.mark.parametrize("method", ["draft", "send"])
async def test_overlap_refused(method: str) -> None:
    """Overlap refused."""
    server = Server(
        _sent("1", "2026-12-18T08:00:00+01:00", "2026-12-18T09:35:00+01:00")
    )
    client = _client(server)
    if method == "draft":
        result = await client.async_absence_draft(START, END)
    else:
        result = await client.async_send_absence(START, END, "x")
    assert result["status"] == "refused"
    assert "already" in result["message"]
    assert server.posts == []


async def test_touching_absence_is_not_overlap() -> None:
    """Touching absence is not overlap."""
    server = Server(
        _sent("1", "2026-12-18T08:40:00+01:00", "2026-12-18T09:35:00+01:00")
    )
    assert (await _client(server).async_send_absence(START, END, "x"))[
        "status"
    ] == "sent"


async def test_other_message_types_ignored() -> None:
    """Other message types ignored."""
    server = Server(
        _sent(
            "1", "2026-12-18T00:00:00+01:00", "2026-12-18T23:59:59+01:00", kind="OBECNA"
        )
    )
    assert (await _client(server).async_send_absence(START, END, "x"))[
        "status"
    ] == "sent"


@pytest.mark.parametrize(
    "teachers", [[], [_teacher("A", False)], [_teacher("A"), _teacher("B")]]
)
async def test_needs_exactly_one_default_teacher(
    teachers: list[dict[str, Any]],
) -> None:
    """Needs exactly one default teacher."""
    server = Server(teachers=teachers)
    result = await _client(server).async_send_absence(START, END, "x")
    assert result["status"] == "refused"
    assert server.posts == []


async def test_timeout_but_it_arrived_is_sent() -> None:
    """Timeout but it arrived is sent."""
    server = Server(post_error=Ex.TimeoutException("slow"))
    assert (await _client(server).async_send_absence(START, END, "x"))[
        "status"
    ] == "sent"
    assert len(server.posts) == 1


async def test_not_in_readback_is_unknown() -> None:
    """Not in readback is unknown."""
    server = Server(post_error=Ex.TimeoutException("slow"), stores=False)
    result = await _client(server).async_send_absence(START, END, "x")
    assert result["status"] == "unknown"
    assert len(server.posts) == 1  # never resends by itself


async def test_ok_reply_alone_is_not_proof() -> None:
    """Ok reply alone is not proof."""
    server = Server(stores=False)
    assert (await _client(server).async_send_absence(START, END, "x"))[
        "status"
    ] == "unknown"


async def test_readback_failing_is_unknown() -> None:
    """Readback failing is unknown."""
    server = Server()
    client = _client(server)
    real = server.send_auth_request
    calls = {"sent": 0}

    async def flaky(endpoint: Any, extend: str | None = None, **kw: Any) -> Any:
        if endpoint.endpoint == "/api/3/komens/messages/sent":
            calls["sent"] += 1
            if calls["sent"] > 1:
                raise Ex.TimeoutException("down")
        return await real(endpoint, extend, **kw)

    server.send_auth_request = flaky  # type: ignore[method-assign]
    assert (await client.async_send_absence(START, END, "x"))["status"] == "unknown"
    assert len(server.posts) == 1


async def test_two_sends_at_once_send_one() -> None:
    """Two sends at once send one."""
    server = Server()
    client = _client(server)
    results = await asyncio.gather(
        client.async_send_absence(START, END, "x"),
        client.async_send_absence(START, END, "x"),
    )
    assert sorted(r["status"] for r in results) == ["refused", "sent"]
    assert len(server.posts) == 1


async def test_server_down_before_sending_raises() -> None:
    """Server down before sending raises."""
    server = Server()

    async def down(*_: Any, **__: Any) -> Any:
        raise Ex.TimeoutException("down")

    server.send_auth_request = down  # type: ignore[method-assign]
    with pytest.raises(HomeAssistantError):
        await _client(server).async_send_absence(START, END, "x")
    assert server.posts == []
