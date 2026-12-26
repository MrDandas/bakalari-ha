"""`/omluvenka` text -> from, to, reason."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from custom_components.bakalari.absence_command import (
    DEFAULT_REASON,
    describe,
    parse_absence_command,
)

TZ = ZoneInfo("Europe/Prague")
TODAY = date(2026, 12, 26)


def _p(text: str, today: date = TODAY):
    return parse_absence_command(text, today, TZ)


def _dt(*args: int) -> datetime:
    return datetime(*args, tzinfo=TZ)


def test_whole_day_default_reason() -> None:
    """Whole day default reason."""
    r = _p("18.12.")
    assert (r.start, r.end) == (_dt(2026, 12, 18), _dt(2026, 12, 18, 23, 59, 59))
    assert r.whole_day
    assert r.reason == DEFAULT_REASON == "Rodinné důvody"


def test_part_day_with_reason() -> None:
    """Part day with reason."""
    r = _p("18.12. 7:00-8:40 Logopedie u paní X")
    assert (r.start, r.end) == (_dt(2026, 12, 18, 7, 0), _dt(2026, 12, 18, 8, 40))
    assert not r.whole_day
    assert r.reason == "Logopedie u paní X"


@pytest.mark.parametrize(
    "times",
    ["7-8:40", "7:00–8:40", "7.00-8.40", "07:00-08:40", "7:00 - 8:40", "7 –8:40"],
)
def test_time_forms(times: str) -> None:
    """Time forms."""
    r = _p(f"18.12. {times}")
    assert (r.start.hour, r.start.minute, r.end.hour, r.end.minute) == (7, 0, 8, 40)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("18.12", date(2026, 12, 18)),
        ("18.12.2026", date(2026, 12, 18)),
        ("5.1.", date(2027, 1, 5)),  # nearest year: next January, not last one
        ("dnes", date(2026, 12, 26)),
        ("zítra", date(2026, 12, 27)),
        ("Zitra", date(2026, 12, 27)),
        ("včera", date(2026, 12, 25)),
        ("today", date(2026, 12, 26)),
        ("Tomorrow", date(2026, 12, 27)),
        ("yesterday", date(2026, 12, 25)),
        ("vcera", date(2026, 12, 25)),
    ],
)
def test_dates(text: str, expected: date) -> None:
    """Dates."""
    assert _p(text).start.date() == expected


def test_nearest_year_in_january() -> None:
    """Nearest year in january."""
    assert _p("18.12.", today=date(2027, 1, 4)).start.date() == date(2026, 12, 18)


def test_range_of_days() -> None:
    """Range of days."""
    r = _p("18.12.-19.12. Hory")
    assert (r.start, r.end) == (_dt(2026, 12, 18), _dt(2026, 12, 19, 23, 59, 59))
    assert r.whole_day
    assert r.reason == "Hory"


def test_range_with_spaces() -> None:
    """`18.12. - 19.12.` is a range, not a day with reason "- 19.12."."""
    r = _p("18.12. - 19.12. Hory")
    assert (r.start.date(), r.end.date(), r.reason) == (
        date(2026, 12, 18),
        date(2026, 12, 19),
        "Hory",
    )


def test_reason_with_dash_inside_kept() -> None:
    """A dash inside the reason only loses its spaces."""
    assert _p("18.12. 7:00-8:40 Logopedie - kontrola").reason == "Logopedie-kontrola"


def test_reason_only_after_date() -> None:
    """Reason only after date."""
    assert _p("zítra nemoc").reason == "nemoc"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "pondělí",
        "32.12.",
        "18.13.",
        "18.12. 9:00-8:00",
        "18.12. 25:00-26:00",
        "18.12. 7:60-8:00",
        "19.12.-18.12.",
        "18.12.-19.12. 7:00-8:00",
        "1.12.-31.1.",
        "18.12. 7:00-",
        "18.12. 8 Logopedie",
        "18.12. 7:00 8:40",
    ],
)
def test_refused(text: str) -> None:
    """Refused."""
    with pytest.raises(ValueError) as err:
        _p(text)
    assert str(err.value)  # Czech message for the chat


def test_describe_range() -> None:
    """Several whole days read as a range."""
    assert describe(_p("18.12.-19.12. Hory"), "Anna") == (
        "Anna · Fri 18.12.–Sat 19.12.2026 · whole days · Hory"
    )
