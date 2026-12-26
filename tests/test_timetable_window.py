"""The timetable reaches past a two-week break."""

from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

from async_bakalari_api.timetable import TimetableWeek

from custom_components.bakalari.coordinator_timetable import (
    BakalariTimetableCoordinator,
)


async def test_window_covers_three_weeks_ahead(hass) -> None:
    """On 26.12. the week of 11.1. is fetched too."""
    client = MagicMock()
    client.async_get_timetable_actual = AsyncMock(return_value=TimetableWeek())
    client.async_get_timetable_permanent = AsyncMock(return_value=TimetableWeek())
    child = MagicMock(key="k", short_name="M")
    children = MagicMock(children=[child])
    entry = MagicMock(entry_id="e", options={})
    coord = BakalariTimetableCoordinator(hass, entry, children, {"k": client})
    coord.get_client = lambda _k: client  # type: ignore[method-assign]
    with patch(
        "custom_components.bakalari.coordinator_timetable.ha_dt.now",
        return_value=MagicMock(date=lambda: date(2026, 12, 26)),
    ):
        await coord._async_update_data()
    asked = sorted(c.args[0] for c in client.async_get_timetable_actual.await_args_list)
    assert asked[0] == date(2026, 12, 19)
    assert asked[-1] == date(2027, 1, 16)
    assert date(2027, 1, 9) in asked
