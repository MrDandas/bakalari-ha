"""Parse the `/omluvenka` chat command: when and why, nothing else."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
import re

DEFAULT_REASON = "Rodinné důvody"  # goes to the school, so it stays Czech
MAX_DAYS = 14
USAGE = "Example: 18.12. 7:00-8:40 Logopedie"

_WORDS = {
    "dnes": 0,
    "zitra": 1,
    "zítra": 1,
    "vcera": -1,
    "včera": -1,
    "today": 0,
    "tomorrow": 1,
    "yesterday": -1,
}
_DATE = r"(\d{1,2})\.(\d{1,2})\.?(\d{4})?"
_DAY_RE = re.compile(rf"^{_DATE}$")
_RANGE_RE = re.compile(rf"^{_DATE}-{_DATE}$")
_TIME_RE = re.compile(r"^(\d{1,2})(?:[:.](\d{2}))?[-–](\d{1,2})(?:[:.](\d{2}))?$")


@dataclass(frozen=True)
class AbsenceRequest:
    """One absence: local start and end, and the reason for the teacher."""

    start: datetime
    end: datetime
    reason: str
    whole_day: bool


def _day(d: str, m: str, y: str | None, today: date) -> date:
    """Build a date; without a year, take the one nearest to today."""
    try:
        if y:
            return date(int(y), int(m), int(d))
        candidates = [date(today.year + k, int(m), int(d)) for k in (-1, 0, 1)]
    except ValueError as err:
        raise ValueError(f"Invalid date: {d}.{m}.") from err
    return min(candidates, key=lambda c: abs(c - today))


def _days(token: str, today: date) -> tuple[date, date] | None:
    """Return first and last day for a date, a range or a word, else None."""
    word = token.lower()
    if word in _WORDS:
        day = today + timedelta(days=_WORDS[word])
        return day, day
    if m := _DAY_RE.match(token):
        day = _day(m[1], m[2], m[3], today)
        return day, day
    if m := _RANGE_RE.match(token):
        g = m.groups()
        return _day(g[0], g[1], g[2], today), _day(g[3], g[4], g[5], today)
    return None


def _clock(h: str, m: str | None) -> time:
    try:
        return time(int(h), int(m or 0))
    except ValueError as err:
        raise ValueError(f"Invalid time: {h}:{m or '00'}") from err


def parse_absence_command(text: str, today: date, tz: tzinfo) -> AbsenceRequest:
    """Turn `18.12. 7:00-8:40 Logopedie` into an AbsenceRequest.

    Raises ValueError with a message meant for the user.
    """
    # Phones add spaces around dashes: "7:00 - 8:40", "18.12. – 19.12."
    tokens = re.sub(r"\s*[-–]\s*", "-", text.strip()).split()
    days = _days(tokens[0], today) if tokens else None
    if days is None:
        raise ValueError(f"Which day? {USAGE}")
    first, last = days
    if last < first:
        raise ValueError("The end is before the start.")
    if (last - first).days >= MAX_DAYS:
        raise ValueError(f"At most {MAX_DAYS} days at once.")

    rest = tokens[1:]
    times = _TIME_RE.match(rest[0]) if rest else None
    if times:
        if first != last:
            raise ValueError("A time works for a single day only.")
        rest = rest[1:]
        h1, m1, h2, m2 = times.groups()
        start = datetime.combine(first, _clock(h1, m1), tz)
        end = datetime.combine(first, _clock(h2, m2), tz)
        if end <= start:
            raise ValueError("The end is before the start.")
    else:
        start = datetime.combine(first, time(0, 0), tz)
        end = datetime.combine(last, time(23, 59, 59), tz)
        if rest and re.match(r"^[\d-]", rest[0]):
            raise ValueError(f'Can\'t read the time "{rest[0]}". {USAGE}')

    return AbsenceRequest(
        start=start,
        end=end,
        reason=" ".join(rest) or DEFAULT_REASON,
        whole_day=times is None,
    )


_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def describe(request: AbsenceRequest, child: str) -> str:
    """One line for the chat: `Anna · Fri 18.12.2026 · 7:00–8:40 · Logopedie`."""

    def day(d: datetime) -> str:
        return f"{_WEEKDAYS[d.weekday()]} {d.day}.{d.month}."

    start, end = request.start, request.end
    if request.whole_day and start.date() == end.date():
        when = f"{day(start)}{start.year} · whole day"
    elif request.whole_day:
        when = f"{day(start)}–{day(end)}{end.year} · whole days"
    else:
        when = f"{day(start)}{start.year} · {start:%-H:%M}–{end:%-H:%M}"
    return f"{child} · {when} · {request.reason}"
