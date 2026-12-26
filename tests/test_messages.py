"""Komens messages are read from the raw reply: real IDs, readable text, confirmation flag."""

from __future__ import annotations

from datetime import date
from typing import Any
from unittest.mock import AsyncMock, patch

from async_bakalari_api.const import EndPoint
from async_bakalari_api.exceptions import Ex
import pytest

from custom_components.bakalari.api import BakalariClient
from custom_components.bakalari.messages import html_to_text, parse_message
from tests.fakes import raw_message


@pytest.mark.parametrize(
    ("html", "text"),
    [
        ("<div>Dobrý den,<br>zítra plavání.</div>", "Dobrý den,\nzítra plavání."),
        ("<p>První</p><p>Druhý</p>", "První\n\nDruhý"),
        ("a &amp; b&nbsp;c", "a & b c"),
        (
            'Přihláška <a href="https://example.com/x">zde</a>.',
            "Přihláška zde (https://example.com/x).",
        ),
        (
            '<a href="https://example.com">https://example.com</a>',
            "https://example.com",
        ),
        ("<div><br></div><div><br></div><div>Text</div>", "Text"),
        ("řádek\nvedle", "řádek vedle"),
        ("<table><tr><td>Po</td><td>8:00</td></tr></table>", "Po 8:00"),
        ("", ""),
        (None, ""),
    ],
)
def test_html_to_text(html: str | None, text: str) -> None:
    """The text stays readable in a plain-text chat."""
    assert html_to_text(html) == text


def test_parse_message_keeps_the_old_keys_and_adds_new_ones() -> None:
    """Frontend cards read the old keys, automations the new ones."""
    msg = parse_message(
        raw_message(
            "42", title="Výlet", text="<p>Ahoj</p>", attachments=[("a1", "x.pdf")]
        )
    )
    assert msg == {
        "mid": "42",
        "title": "Výlet",
        "text": "<p>Ahoj</p>",
        "text_plain": "Ahoj",
        "sent": "2026-10-05",
        "sent_at": "2026-10-05T14:30:00+02:00",
        "sender": "Učitel",
        "read": False,
        "attachments": [{"id": "a1", "name": "x.pdf"}],
        "needs_confirm": False,
    }


@pytest.mark.parametrize(
    ("can_confirm", "confirmed", "needs"),
    [(True, False, True), (True, True, False), (False, False, False)],
)
def test_needs_confirm(can_confirm: bool, confirmed: bool, needs: bool) -> None:
    """Only an unconfirmed message that asks for it needs confirming."""
    raw = raw_message("1", CanConfirm=can_confirm, Confirmed=confirmed)
    assert parse_message(raw)["needs_confirm"] is needs


def test_parse_message_survives_missing_optional_fields() -> None:
    """A message without sender or attachments is still a message."""
    msg = parse_message({"Id": 7, "SentDate": "2026-10-05T14:30:00+02:00"})
    assert (msg["mid"], msg["title"], msg["sender"]) == ("7", "", "")
    assert msg["attachments"] == []


def _client(reply: Any) -> BakalariClient:
    """Client whose library answers every request with `reply`."""
    client = BakalariClient(hass=object(), entry=object(), child_id="c1")  # pyright: ignore[]
    lib = AsyncMock()
    lib.send_auth_request = AsyncMock(
        **(
            {"side_effect": reply}
            if isinstance(reply, Exception)
            else {"return_value": reply}
        )
    )
    client._is_lib = AsyncMock(return_value=lib)
    client._save_tokens_if_changed = AsyncMock()
    client.test_lib = lib  # pyright: ignore[]
    return client


@pytest.mark.parametrize(
    ("method", "endpoint"),
    [
        ("async_get_messages", EndPoint.KOMENS_UNREAD),
        ("async_fetch_noticeboard", EndPoint.NOTICEBOARD_ALL),
    ],
)
async def test_fetch_returns_this_school_year(method: str, endpoint: EndPoint) -> None:
    """Older messages are dropped, the rest is parsed."""
    client = _client(
        {
            "Messages": [
                raw_message("new"),
                raw_message("first-day", SentDate="2026-09-01T08:00:00+02:00"),
                # Sent after the last check before the new school year
                raw_message("last-evening", SentDate="2026-08-31T20:30:00+02:00"),
                raw_message("no-date", SentDate=""),
                raw_message("old", SentDate="2026-08-01T08:00:00+02:00"),
            ]
        }
    )
    with patch("custom_components.bakalari.api._today", return_value=date(2027, 1, 1)):
        messages = await getattr(client, method)()
    assert [m["mid"] for m in messages] == [
        "new",
        "first-day",
        "last-evening",
        "no-date",
    ]
    assert client.test_lib.send_auth_request.await_args.args[0] is endpoint  # pyright: ignore[]


@pytest.mark.parametrize("method", ["async_get_messages", "async_fetch_noticeboard"])
@pytest.mark.parametrize(
    "reply", [Ex.BadRequestException("down"), Ex.TimeoutException("slow"), None, {}]
)
async def test_failed_fetch_is_none_not_empty(method: str, reply: Any) -> None:
    """A failure must not look like an empty mailbox."""
    assert await getattr(_client(reply), method)() is None


@pytest.mark.parametrize("method", ["async_get_messages", "async_fetch_noticeboard"])
async def test_empty_mailbox_is_an_empty_list(method: str) -> None:
    """No messages is a valid answer."""
    assert await getattr(_client({"Messages": []}), method)() == []
