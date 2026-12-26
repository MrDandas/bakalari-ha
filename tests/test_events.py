"""School events -> his calendar and the school-wide one."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from custom_components.bakalari.events import parse_events


def _ev(
    eid: str,
    title: str = "Akce",
    classes: list[str] | None = None,
    kind: str = "VAŽ",
    times: list[tuple[bool, str, str]] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    return {
        "Id": eid,
        "Title": title,
        "Description": extra.get("Description", ""),
        "Times": [
            {"WholeDay": w, "StartTime": s, "EndTime": e}
            for w, s, e in times
            or [(False, "2026-10-15T07:55:00+02:00", "2026-10-15T09:40:00+02:00")]
        ],
        "EventType": {"Id": "X", "Abbrev": kind, "Name": f"typ  {kind}"},
        "Classes": [{"Id": c, "Abbrev": c, "Name": ""} for c in classes or []],
        "Teachers": [{"Id": "T", "Abbrev": "Ha", "Name": "Učitelka Jana"}],
        "Rooms": [{"Id": "R", "Abbrev": "2c", "Name": ""}],
        "Students": [],
        "Note": extra.get("Note"),
    }


def _ids(events) -> list[str]:
    return [e.uid for e in events]


def test_split() -> None:
    """His class, his own and družina go to his calendar; other no-class ones to school."""
    public = [
        _ev("A", classes=["2.C (celá)", "2.D (celá)"]),
        _ev("B", classes=["4.E (celá)"]),
        _ev("C", kind="AŠD"),
        _ev("D", kind="SpSR", title="Třídní schůzky 3. a 4. ročník"),
        _ev("E", classes=["2.C (sk1)"]),
    ]
    my = [_ev("A", classes=["2.C (celá)", "2.D (celá)"]), _ev("F", title="Jen pro něj")]
    mine, school = parse_events(my, public, "2.C")
    assert sorted(_ids(mine)) == ["A-0", "C-0", "E-0", "F-0"]
    assert _ids(school) == ["D-0"]


def test_class_change_switches_filter() -> None:
    """3.C next year sees 3.C events, not 2.C ones."""
    public = [_ev("A", classes=["2.C (celá)"]), _ev("B", classes=["3.C (celá)"])]
    mine, _ = parse_events([], public, "3.C")
    assert _ids(mine) == ["B-0"]


def test_old_year_empty_class_counts_as_none() -> None:
    """Classes the server no longer knows come as Id "" and land with the school ones."""
    public = [_ev("A")]
    public[0]["Classes"] = [{"Id": "", "Abbrev": " ()", "Name": " ()"}]
    mine, school = parse_events([], public, "2.C")
    assert (_ids(mine), _ids(school)) == ([], ["A-0"])


def test_time_slots_and_whole_day() -> None:
    """Each slot is its own event; whole days are dates with an exclusive end."""
    e = _ev(
        "A",
        classes=["2.C (celá)"],
        times=[
            (True, "2026-09-25T00:00:00+02:00", "2026-09-26T23:59:00+02:00"),
            (False, "2026-09-28T08:00:00+02:00", "2026-09-28T10:45:00+02:00"),
        ],
    )
    mine, _ = parse_events([], [e], "2.C")
    a, b = mine
    assert (a.all_day, a.start, a.end) == (True, date(2026, 9, 25), date(2026, 9, 27))
    assert (b.all_day, b.uid) == (False, "A-1")
    assert b.start == datetime.fromisoformat("2026-09-28T08:00:00+02:00")
    assert b.end == datetime.fromisoformat("2026-09-28T10:45:00+02:00")


def test_description() -> None:
    """Type, room, teacher, description and note, empty parts left out."""
    e = _ev(
        "A",
        classes=["2.C (celá)"],
        Description="<p>Vezmi <b>plavky</b></p>",
        Note="Sraz u šaten",
    )
    (ev,), _ = parse_events([], [e], "2.C")
    assert ev.title == "Akce"
    assert ev.description == "typ VAŽ · 2c · Učitelka Jana\nVezmi plavky\nSraz u šaten"


def test_no_class_known_keeps_only_own_and_unclassed() -> None:
    """If the class can't be read, class-targeted public events are left out, not guessed."""
    public = [_ev("A", classes=["2.C (celá)"]), _ev("C", kind="AŠD")]
    mine, _ = parse_events([_ev("F")], public, None)
    assert sorted(_ids(mine)) == ["C-0", "F-0"]


def test_bad_times_skipped() -> None:
    """A slot without a usable time is skipped, the rest stays."""
    e = _ev("A", classes=["2.C (celá)"])
    e["Times"].append({"WholeDay": False, "StartTime": None, "EndTime": None})
    mine, _ = parse_events([], [e], "2.C")
    assert _ids(mine) == ["A-0"]


def test_bad_or_odd_slots() -> None:
    """No time zone or end before start is skipped; whole day ending 00:00 next day is one day."""
    e = _ev(
        "A",
        classes=["2.C (celá)"],
        times=[
            (False, "2026-10-15T08:00:00", "2026-10-15T09:00:00"),
            (False, "2026-10-15T09:00:00+02:00", "2026-10-15T08:00:00+02:00"),
            (True, "2026-10-16T00:00:00+02:00", "2026-10-17T00:00:00+02:00"),
        ],
    )
    (ev,), _ = parse_events([], [e], "2.C")
    assert (ev.uid, ev.start, ev.end) == ("A-2", date(2026, 10, 16), date(2026, 10, 17))
