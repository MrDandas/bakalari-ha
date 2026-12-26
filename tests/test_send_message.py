"""Sending a message: one teacher, only when asked, and honest about the result."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

from async_bakalari_api.exceptions import Ex
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
import voluptuous as vol

from custom_components.bakalari.api import BakalariClient
from custom_components.bakalari.const import DOMAIN

from .test_send_absence import _client, _no_wait  # noqa: F401  # pyright: ignore[reportUnusedImport]
from .test_send_absence_action import setup  # noqa: F401  # pyright: ignore[reportUnusedImport]

NAMES = ["Nováková Eva Mgr.", "Nováková_ŠD Eva", "Malá Jana", "Malá Petra", "Dub Jan"]


class Server:
    """Komens with teachers, teacher groups, a sent box and a send endpoint."""

    def __init__(self, *, stores: bool = True, error: Exception | None = None) -> None:
        """Set if the send takes effect (`stores`) and what it raises (`error`)."""
        self.stores, self.error = stores, error
        self.sent: list[dict[str, Any]] = []
        self.posts: list[dict[str, Any]] = []

    async def send_auth_request(self, endpoint: Any, **kw: Any) -> Any:
        """Answer like the real server."""
        await asyncio.sleep(0)
        if endpoint.endpoint == "/api/3/komens/message-types":
            people = [{"Code": f"U{i}", "DisplayName": n} for i, n in enumerate(NAMES)]
            group = [{"Code": "**", "DisplayName": "UČÍ LETOS"}]
            return {
                "MessageTypes": [
                    {"Abbreviation": "OMLUVENKA", "RecipientsTypes": []},
                    {
                        "Abbreviation": "OBECNA",
                        "RecipientsTypes": [
                            {"Code": "U", "Recipients": people},
                            {"Code": "US", "Recipients": group},
                            {"Code": "UV", "Recipients": []},
                            {"Code": "UM", "Recipients": people},
                        ],
                    },
                ]
            }
        if endpoint.endpoint == "/api/3/komens/messages/sent":
            return {"Messages": list(self.sent)}
        body = kw["json"]
        self.posts.append(body)
        if self.stores:
            self.store(body["Title"], body["Text"], body["Recipients"][0])
        if self.error:
            raise self.error
        return {"Message": ""}

    def store(
        self, title: str, text: str, code: str = "U4", minutes_ago: int = 0
    ) -> None:
        """Put a message in the sent box, the text as HTML like the server does."""
        when = dt_util.now() - timedelta(minutes=minutes_ago)
        self.sent.append(
            {
                "Id": str(len(self.sent)),
                "Type": "OBECNA",
                "Title": title,
                "Text": "<p>" + text.replace("\n", "<br>") + "</p>",
                "SentDate": when.isoformat(),
                # The sent box says "Mgr. Eva Nováková", the teacher list "Nováková Eva Mgr."
                "RelevantName": " ".join(reversed(NAMES[int(code[1:])].split())),
            }
        )


async def test_draft_sends_nothing() -> None:
    """The preview names the teacher and sends nothing."""
    server = Server()
    r = await _client(server).async_message_draft("dub", "Kroužek", "Dnes nejde.")
    assert r == {"status": "draft", "teacher": "Dub Jan", "message": ""}
    assert server.posts == []


async def test_send_once_to_one_teacher() -> None:
    """One post, to one person, with the text untouched."""
    server = Server()
    text = "Dobrý den,\ndnes nejde.\n\nDěkuji"
    r = await _client(server).async_send_message("Dub Jan", "Kroužek", text)
    assert r == {"status": "sent", "teacher": "Dub Jan", "message": ""}
    assert len(server.posts) == 1
    body = server.posts[0]
    assert (body["MessageType"], body["RecipientType"]) == ("OBECNA", "U")
    assert body["Recipients"] == ["U4"]
    assert (body["Title"], body["Text"]) == ("Kroužek", text)
    assert body["DateFrom"] is None
    assert body["DateTo"] is None


@pytest.mark.parametrize(
    ("to", "teacher"),
    [
        ("Nováková", "Nováková Eva Mgr."),
        ("eva novakova", "Nováková Eva Mgr."),
        ("Nováková_ŠD", "Nováková_ŠD Eva"),
        ("mala petra", "Malá Petra"),
    ],
)
async def test_finds_the_teacher(to: str, teacher: str) -> None:
    """Any order, no accents needed, whole words only."""
    r = await _client(Server()).async_message_draft(to, "x", "y")
    assert r["teacher"] == teacher


@pytest.mark.parametrize("to", ["Malá", "Eva", "Nov", "Nikdo", "UČÍ LETOS", "**", " "])
@pytest.mark.parametrize("method", ["async_message_draft", "async_send_message"])
async def test_anything_but_one_teacher_is_refused(to: str, method: str) -> None:
    """Two matches, no match and groups are refused, never guessed."""
    server = Server()
    r = await getattr(_client(server), method)(to, "x", "y")
    if to == "Eva":  # only "Nováková Eva Mgr." and "Nováková_ŠD Eva" have it
        assert "Nováková Eva Mgr., Nováková_ŠD Eva" in r["message"]
    assert r["status"] == "refused"
    assert server.posts == []


async def test_same_message_twice() -> None:
    """A repeat within minutes is refused, a later one is fine."""
    server = Server()
    client = _client(server)
    results = await asyncio.gather(
        client.async_send_message("Dub Jan", "x", "y"),
        client.async_send_message("Dub Jan", "x", "y"),
    )
    assert sorted(r["status"] for r in results) == ["refused", "sent"]
    assert len(server.posts) == 1
    assert (await client.async_message_draft("Dub", "x", "y"))["status"] == "refused"
    assert (await client.async_message_draft("Dub", "x", "z"))["status"] == "draft"

    old = Server()
    old.store("x", "y", minutes_ago=11)
    assert (await _client(old).async_send_message("Dub Jan", "x", "y"))[
        "status"
    ] == "sent"


async def test_same_note_to_another_teacher() -> None:
    """The same text to somebody else is not a repeat."""
    client = _client(Server())
    for name in ("Dub Jan", "Malá Jana"):
        assert (await client.async_send_message(name, "x", "y"))["status"] == "sent"


async def test_repeat_known_from_the_sent_box() -> None:
    """After a restart only the sent box remembers."""
    server = Server()
    server.store("x", "y", minutes_ago=5)
    r = await _client(server).async_send_message("Dub Jan", "x", "y")
    assert r["status"] == "refused"
    assert server.posts == []


async def test_retry_after_unknown_is_refused() -> None:
    """Not seen in the sent box doesn't mean it didn't leave."""
    server = Server(stores=False)
    client = _client(server)
    results = [await client.async_send_message("Dub Jan", "x", "y") for _ in range(2)]
    assert [r["status"] for r in results] == ["unknown", "refused"]
    assert len(server.posts) == 1


async def test_sending_needs_the_full_name() -> None:
    """Part of a name is fine for the preview only; the name it returns can be sent to."""
    server = Server()
    client = _client(server)
    r = await client.async_send_message("Dub", "x", "y")
    assert r["status"] == "refused"
    assert "Dub Jan" in r["message"]
    assert server.posts == []
    name = (await client.async_message_draft("Nováková", "x", "y"))["teacher"]
    assert (await client.async_send_message(name, "x", "y"))["status"] == "sent"


@pytest.mark.parametrize(
    ("stores", "error", "status"),
    [
        (True, Ex.TimeoutException("slow"), "sent"),
        (False, Ex.TimeoutException("slow"), "unknown"),
        (False, None, "unknown"),
    ],
)
async def test_only_the_sent_box_counts(
    stores: bool, error: Exception | None, status: str
) -> None:
    """The reply to the send proves nothing, and it's never sent again."""
    server = Server(stores=stores, error=error)
    r = await _client(server).async_send_message("Dub Jan", "x", "y")
    assert r["status"] == status
    assert len(server.posts) == 1


async def test_action(hass: HomeAssistant, setup: None) -> None:  # noqa: F811
    """Preview by default, send with confirm, empty texts refused by the schema."""
    draft = {"status": "draft", "teacher": "Dub Jan", "message": ""}
    data = {"to": "Dub", "title": "Kroužek", "text": "Dnes nejde."}

    async def call(**extra: Any) -> Any:
        return await hass.services.async_call(
            DOMAIN, "send_message", data | extra, blocking=True, return_response=True
        )

    with (
        patch.object(
            BakalariClient, "async_message_draft", AsyncMock(return_value=draft)
        ) as preview,
        patch.object(
            BakalariClient,
            "async_send_message",
            AsyncMock(return_value=draft | {"status": "sent"}),
        ) as send,
    ):
        r = await call()
        assert r == draft | {"child": "Anna", "title": "Kroužek", "text": "Dnes nejde."}
        preview.assert_awaited_once_with("Dub", "Kroužek", "Dnes nejde.")
        send.assert_not_awaited()
        assert (await call(confirm=True))["status"] == "sent"
        send.assert_awaited_once_with("Dub", "Kroužek", "Dnes nejde.")
        for field in data:
            with pytest.raises(vol.Invalid):
                await call(**{field: "  "})
