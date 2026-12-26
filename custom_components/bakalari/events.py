"""School events: which are his, which are school-wide."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import re
from typing import Any

from .messages import html_to_text

AFTER_SCHOOL_CLUB = "AŠD"  # after-school club event, the type's code in Bakaláři


@dataclass(frozen=True)
class EventFilter:
    """Per-child rules on top of "his own + his class". Any rule matching = his event."""

    club: bool = True  # goes to the after-school club
    club_group: str = ""  # his club group ("oddělení" in the event texts), e.g. "3"; empty = all groups
    teachers: tuple[str, ...] = ()  # any event with one of these teachers

    @classmethod
    def from_options(cls, child: dict[str, Any]) -> EventFilter:
        """Build from the child's settings (names as comma-separated text)."""

        def names(key: str) -> tuple[str, ...]:
            return tuple(
                n.strip() for n in (child.get(key) or "").split(",") if n.strip()
            )

        return cls(
            club=bool(child.get("events_club", True)),
            club_group=str(child.get("events_club_group") or "").strip().rstrip("."),
            teachers=names("events_teachers"),
        )


def _has_teacher(event: dict[str, Any], names: tuple[str, ...]) -> bool:
    """Whether a listed name (case-insensitive, part of "Surname Name") teaches it."""
    teachers = [(t.get("Name") or "").casefold() for t in event.get("Teachers") or []]
    return any(n.casefold() in t for n in names for t in teachers)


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
                title=event.get("Title") or "Event",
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


def club_groups(event: dict[str, Any]) -> set[str]:
    """Club groups an event names: "akce 1., 3. a 5. odd. ŠD" -> {"1", "3", "5"}."""
    text = html_to_text(event.get("Description"))
    match = re.search(r"((?:\d+\.\s*(?:,|a)?\s*)+)odd", text)
    return set(re.findall(r"\d+", match.group(1))) if match else set()


def _is_his_club(event: dict[str, Any], flt: EventFilter) -> bool:
    if not flt.club:
        return False
    groups = club_groups(event)
    # No group named = the whole club
    return not flt.club_group or not groups or flt.club_group in groups


def parse_events(
    my: list[dict[str, Any]],
    public: list[dict[str, Any]],
    school_class: str | None,
    flt: EventFilter | None = None,
) -> tuple[list[SchoolEvent], list[SchoolEvent]]:
    """Split events into (his, school-wide).

    His: everything from `events/my`, public events for his class, his club
    events, events with one of his teachers. School-wide: the other public events
    without a class (other club groups excluded). Events only for other
    classes are dropped.
    """
    flt = flt or EventFilter()
    mine: dict[str, dict[str, Any]] = {str(e["Id"]): e for e in my}
    school: dict[str, dict[str, Any]] = {}
    for event in public:
        eid = str(event["Id"])
        if eid in mine:
            continue
        classes = _classes(event)
        club = (
            not classes
            and (event.get("EventType") or {}).get("Abbrev") == AFTER_SCHOOL_CLUB
        )
        if (
            (school_class and school_class in classes)
            or (club and _is_his_club(event, flt))
            or (flt.teachers and _has_teacher(event, flt.teachers))
        ):
            mine[eid] = event
        elif not classes and not club:
            school[eid] = event
    return (
        [s for e in mine.values() for s in _slots(e)],
        [s for e in school.values() for s in _slots(e)],
    )
