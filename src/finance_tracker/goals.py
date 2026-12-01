"""Savings goals (BACKLOG "Where the app goes next" 2). "5.000 EUR do lipnja" means 5.000 more
than the net worth on the day the goal was set. Net worth is the bank accounts plus the broker,
the same number as the recap's net worth line, so a transfer into the broker is not spending.
Pace is income minus spending over the last full months: what the user saves, without the
market in it (the broker history is too short to read a net worth trend from). A pace that
does not get there is shown on the screen only, never pushed (owner, 2026-09-22)."""

from __future__ import annotations

from datetime import date

from finance_tracker.amounts import to_float

PACE_MONTHS = 3
DAYS_PER_MONTH = 365.25 / 12


def savings_pace(summary: list[dict], today: date) -> float | None:
    """Average monthly net (income - spending) over the last PACE_MONTHS full months, one-offs
    left out (a car bought once says nothing about the pace)."""
    this_month = today.replace(day=1).isoformat()
    full = sorted(
        (row for row in summary if str(row["month"])[:10] < this_month),
        key=lambda row: str(row["month"]),
        reverse=True,
    )[:PACE_MONTHS]
    if not full:
        return None
    return round(sum(to_float(row.get("net_regular", row["net"])) for row in full) / len(full), 2)


def goal_status(goal: dict, net_worth: float | None, pace: float | None, today: date) -> dict:
    """Saved so far, what is still needed per month and whether the pace gets there.
    `on_track` is None when either side is unknown: the screen shows grey, not red."""
    target = to_float(goal["target_amount"])
    baseline = to_float(goal["baseline_bank"]) + to_float(goal["baseline_broker"])
    deadline = date.fromisoformat(str(goal["deadline"])[:10])
    saved = None if net_worth is None else round(net_worth - baseline, 2)
    is_done = saved is not None and saved >= target
    is_overdue = not is_done and deadline < today
    remaining = None if saved is None else round(max(target - saved, 0.0), 2)
    needed = None
    if remaining is not None and not is_done and not is_overdue:
        # the last month asks for everything that is left, not for a multiple of it
        months_left = max((deadline - today).days / DAYS_PER_MONTH, 1.0)
        needed = round(remaining / months_left, 2)
    if is_done:
        is_on_track = True
    elif is_overdue:
        is_on_track = False
    elif needed is None or pace is None:
        is_on_track = None
    else:
        is_on_track = pace >= needed
    return {
        "goal_id": goal["goal_id"],
        "name": goal["name"],
        "target_amount": round(target, 2),
        "deadline": deadline.isoformat(),
        "created_at": str(goal["created_at"]),
        "baseline": round(baseline, 2),
        "saved": saved,
        "remaining": remaining,
        "progress": None if saved is None else min(max(saved / target, 0.0), 1.0),
        "needed_per_month": needed,
        "on_track": is_on_track,
        "done": is_done,
        "overdue": is_overdue,
    }
