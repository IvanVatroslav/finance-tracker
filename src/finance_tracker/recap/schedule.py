"""When each user's monthly recap is written (owner, 2026-09-22: "my employer pays on the first
working day, so the recap should land then, around five"). The recap job runs a few times a day
(Cloud Scheduler, RECAP_SLOT_HOURS); for every user it asks `is_due` whether this run is their
slot for the previous month, and `already_done` keeps it to one recap per month.

Rules: `first` = the 1st of the month; `first_workday` = the first day that is neither a weekend
nor a Croatian public holiday; `day` = a fixed day of the month (1..28)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

DEFAULT_RULE = "first"
DEFAULT_HOUR = 7
SLOT_HOURS = (7, 12, 17, 20)


@dataclass(frozen=True)
class RecapSchedule:
    rule: str = DEFAULT_RULE
    day: int = 1
    hour: int = DEFAULT_HOUR


def easter(year: int) -> date:
    """Gregorian Easter Sunday (Anonymous Gregorian algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d = b // 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    k = c % 4
    m = (a + 11 * h + 22 * k) // 451
    month, day = divmod(h + k - 7 * m + 114, 31)
    return date(year, month, day + 1)


def croatian_holidays(year: int) -> set[date]:
    """Public holidays in Croatia (Zakon o blagdanima, as of 2020)."""
    fixed = [
        (1, 1),
        (1, 6),
        (5, 1),
        (5, 30),
        (6, 22),
        (8, 5),
        (8, 15),
        (11, 1),
        (11, 18),
        (12, 25),
        (12, 26),
    ]
    out = {date(year, month, day) for month, day in fixed}
    easter_sunday = easter(year)
    out.add(easter_sunday)
    out.add(easter_sunday + timedelta(days=1))  # Easter Monday
    out.add(easter_sunday + timedelta(days=60))  # Corpus Christi
    return out


def is_workday(day: date) -> bool:
    return day.weekday() < 5 and day not in croatian_holidays(day.year)


def recap_date(schedule: RecapSchedule, month_after: date) -> date:
    """The day in `month_after` (its 1st) on which the previous month's recap is written."""
    first = month_after.replace(day=1)
    if schedule.rule == "first_workday":
        day = first
        while not is_workday(day):
            day += timedelta(days=1)
        return day
    if schedule.rule == "day":
        return first.replace(day=max(1, min(28, schedule.day)))
    return first


def is_due(schedule: RecapSchedule, now_local_date: date, now_local_hour: int) -> bool:
    """True when this run (local Zagreb date and hour) is the user's slot for last month's recap:
    the scheduled day at the scheduled hour, or any later slot the same month if that one was
    missed (already_done keeps it to one recap)."""
    due = recap_date(schedule, now_local_date.replace(day=1))
    if now_local_date < due:
        return False
    if now_local_date == due:
        return now_local_hour >= schedule.hour
    return True
