"""School events (plán akcí): which are his, which are school-wide."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from .messages import html_to_text

AFTER_SCHOOL_CLUB = "AŠD"  # akce školní družiny, he goes there


@dataclass(frozen=True)
class SchoolEvent:
    """One time slot of a school event, ready for a calendar."""

    uid: str
    title: str
    start: date | datetime
    end: date | datetime
    all_day: bool
    description: str


def _classes(event: dict[str, Any]) -> list[str]:
    """Class names an event is for: `2.C (celá)` -> `2.C`. Unknown ones are dropped."""
    return [
        (c.get("Abbrev") or "").split(" (")[0].strip()
        for c in event.get("Classes") or []
        if c.get("Id")
    ]


def _description(event: dict[str, Any]) -> str:
    def names(key: str, field: str) -> list[str]:
        return [
            " ".join(x[field].split()) for x in event.get(key) or [] if x.get(field)
        ]

    first = " · ".join(
        [
            " ".join(((event.get("EventType") or {}).get("Name") or "").split()),
            *names("Rooms", "Abbrev"),
            *names("Teachers", "Name"),
        ]
    ).strip(" ·")
    lines = [
        first,
        html_to_text(event.get("Description")),
        (event.get("Note") or "").strip(),
    ]
    return "\n".join(line for line in lines if line)


def _slots(event: dict[str, Any]) -> list[SchoolEvent]:
    """One SchoolEvent per time slot; whole days as dates with an exclusive end."""
    result = []
    for i, slot in enumerate(event.get("Times") or []):
        try:
            start = datetime.fromisoformat(slot["StartTime"])
            end = datetime.fromisoformat(slot["EndTime"])
        except (KeyError, TypeError, ValueError):
            continue
        if start.tzinfo is None or end.tzinfo is None or end < start:
            continue  # HA refuses such an event and would drop the whole calendar
        all_day = bool(slot.get("WholeDay"))
        result.append(
            SchoolEvent(
                uid=f"{event['Id']}-{i}",
                title=event.get("Title") or "Akce",
                start=start.date() if all_day else start,
                # API ends whole days at 23:59; also right if it ever sends 00:00 next day
                end=(end - timedelta(minutes=1)).date() + timedelta(days=1)
                if all_day
                else end,
                all_day=all_day,
                description=_description(event),
            )
        )
    return result


def parse_events(
    my: list[dict[str, Any]],
    public: list[dict[str, Any]],
    school_class: str | None,
) -> tuple[list[SchoolEvent], list[SchoolEvent]]:
    """Split events into (his, school-wide).

    His: everything from `events/my`, public events for his class, družina events
    without a class. School-wide: the other public events without a class.
    Events only for other classes are dropped.
    """
    mine: dict[str, dict[str, Any]] = {str(e["Id"]): e for e in my}
    school: dict[str, dict[str, Any]] = {}
    for event in public:
        eid = str(event["Id"])
        if eid in mine:
            continue
        classes = _classes(event)
        if school_class and school_class in classes:
            mine[eid] = event
        elif not classes:
            kind = (event.get("EventType") or {}).get("Abbrev")
            (mine if kind == AFTER_SCHOOL_CLUB else school)[eid] = event
    return (
        [s for e in mine.values() for s in _slots(e)],
        [s for e in school.values() for s in _slots(e)],
    )
