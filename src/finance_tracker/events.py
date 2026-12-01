"""Putovanja i projekti (BACKLOG ideas 1, owner 2026-09-23): a name and a date range. Every
spending in the range is offered except what runs anyway at home (subscriptions, recurring
charges, bills and fees); the user unticks what does not belong. A tick or an untick is a mark,
the latest one wins. An event is a view only: months and averages do not change."""

from __future__ import annotations

from datetime import date, timedelta

from finance_tracker.amounts import to_float

AT_HOME = {"subscriptions", "housing_utilities", "fees"}


def _counts(txn: dict) -> bool:
    """Spending or money back for it; transfers and income are not what a trip cost."""
    return not txn.get("is_transfer") and (
        to_float(txn["spend"]) > 0 or to_float(txn["refund"]) > 0
    )


def members(
    event: dict, txns: list[dict], marks: dict[str, bool], recurring: set[str]
) -> list[dict]:
    """Every row the event shows: in range and suggested, or marked in; `included` says which count."""
    first_day, last_day = str(event["date_from"])[:10], str(event["date_to"])[:10]
    out = []
    for txn in txns:
        mark = marks.get(txn["transaction_id"])
        is_in_range = first_day <= txn["booking_date"][:10] <= last_day
        if not (is_in_range or mark) or not _counts(txn):
            continue
        is_suggested = (
            is_in_range
            and txn["category_id"] not in AT_HOME
            and txn.get("merchant_key") not in recurring
        )
        out.append(
            {
                **txn,
                "included": is_suggested if mark is None else mark,
                "suggested": is_suggested,
            }
        )
    return out


def summary(event: dict, rows: list[dict]) -> dict:
    """The event with its total, categories and days, from the included rows."""
    included = [row for row in rows if row["included"]]
    categories: dict[str, dict] = {}
    days: dict[str, float] = {}
    for row in included:
        category = categories.setdefault(
            row["category_id"],
            {"category_id": row["category_id"], "name": row.get("category_name"), "total": 0.0},
        )
        category["total"] += to_float(row["spend_net"])
        days[row["booking_date"][:10]] = days.get(row["booking_date"][:10], 0.0) + to_float(
            row["spend_net"]
        )
    first_day, last_day = (
        date.fromisoformat(str(event["date_from"])[:10]),
        date.fromisoformat(str(event["date_to"])[:10]),
    )
    n_days = (last_day - first_day).days + 1
    total = sum(to_float(row["spend_net"]) for row in included)
    return {
        "event_id": event["event_id"],
        "name": event["name"],
        "date_from": first_day.isoformat(),
        "date_to": last_day.isoformat(),
        "total": round(total, 2),
        "per_day": round(total / n_days, 2) if n_days > 0 else None,
        "count": len(included),
        "categories": sorted(
            (
                {**category, "total": round(category["total"], 2)}
                for category in categories.values()
            ),
            key=lambda category: -category["total"],
        ),
        "days": [
            {
                "day": (first_day + timedelta(days=i)).isoformat(),
                "total": round(days.get((first_day + timedelta(days=i)).isoformat(), 0.0), 2),
            }
            for i in range(n_days)
        ]
        if n_days <= 62
        else [],
    }
