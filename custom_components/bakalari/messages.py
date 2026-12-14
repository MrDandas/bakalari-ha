"""Turn raw Komens messages into dicts.

The library's MessageContainer drops the time a message was sent and whether it
needs confirming, so the integration parses the server reply itself.
"""

from __future__ import annotations

from html.parser import HTMLParser
import re
from typing import Any


class _TextExtractor(HTMLParser):
    """Collect readable plain text from message HTML."""

    _LINE = frozenset({"div", "li", "tr", "ul", "ol", "table"})
    _PARAGRAPH = frozenset({"p", "h1", "h2", "h3", "h4", "h5", "h6"})
    _SKIP = frozenset({"style", "script"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text = ""
        self._skip = 0
        self._link: tuple[str, int] | None = None

    def _break(self, lines: int) -> None:
        """Make sure the text so far ends with at least this many new lines."""
        self.text = self.text.rstrip(" ")
        have = len(self.text) - len(self.text.rstrip("\n"))
        self.text += "\n" * max(0, lines - have)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._SKIP:
            self._skip += 1
        elif tag == "br":
            self.text += "\n"
        elif tag in self._PARAGRAPH:
            self._break(2)
        elif tag in self._LINE:
            self._break(1)
            if tag == "li":
                self.text += "• "
        elif tag == "a":
            self._link = (dict(attrs).get("href") or "", len(self.text))

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag in self._PARAGRAPH:
            self._break(2)
        elif tag in self._LINE:
            self._break(1)
        elif tag in ("td", "th"):
            self.text += " "
        elif tag == "a" and self._link:
            href, start = self._link
            self._link = None
            label = self.text[start:].strip()
            if href.startswith(("http://", "https://")) and href != label:
                self.text += f" ({href})" if label else href

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.text += re.sub(r"\s+", " ", data)


def html_to_text(html: str | None) -> str:
    """Return the message as plain text that keeps its lines and links."""
    parser = _TextExtractor()
    parser.feed(html or "")
    parser.close()
    lines = (re.sub(r" {2,}", " ", line).strip() for line in parser.text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def parse_message(raw: dict[str, Any]) -> dict[str, Any]:
    """Return one message from the server as a JSON-serializable dict."""
    sent_at = str(raw["SentDate"])
    return {
        "mid": str(raw["Id"]),
        "title": raw.get("Title") or "",
        "text": raw.get("Text") or "",
        "text_plain": html_to_text(raw.get("Text")),
        "sent": sent_at[:10],
        "sent_at": sent_at,
        "sender": (raw.get("Sender") or {}).get("Name") or "",
        "read": bool(raw.get("Read")),
        "attachments": [
            {"id": a.get("Id"), "name": a.get("Name")}
            for a in raw.get("Attachments") or []
        ],
        "needs_confirm": bool(raw.get("CanConfirm")) and not raw.get("Confirmed"),
    }
