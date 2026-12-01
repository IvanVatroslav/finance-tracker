"""The app's calendar day. Users live in Croatia, so "today" and "this month" follow Zagreb, not
UTC: between midnight and 02:00 the two disagree by a day (UX review 6, item 3)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

ZAGREB = ZoneInfo("Europe/Zagreb")


def today_in_zagreb(now: datetime | None = None) -> date:
    """The calendar date in Zagreb at `now` (an aware datetime; default: the current instant)."""
    return (now or datetime.now(UTC)).astimezone(ZAGREB).date()
