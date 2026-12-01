"""Godišnji pregled (BACKLOG ideas 3, owner 2026-09-23): the facts behind a year told as a story
in cards. Every number on a card comes from here. A running year is compared with the same days
of the year before it. A one-off (a car, owner 2026-09-23) is in the totals and the rankings, not
in the months, the averages or the comparisons with the year before; it gets its own row."""

from __future__ import annotations

from datetime import date

from finance_tracker.amounts import to_float

MONTHS = [
    "siječanj", "veljača", "ožujak", "travanj", "svibanj", "lipanj",
    "srpanj", "kolovoz", "rujan", "listopad", "studeni", "prosinac",
]  # fmt: skip
WEEKDAYS = ["ponedjeljak", "utorak", "srijeda", "četvrtak", "petak", "subota", "nedjelja"]


def _span(txns: list[dict], first_day: str, last_day: str) -> list[dict]:
    return [
        txn
        for txn in txns
        if first_day <= txn["booking_date"][:10] <= last_day and not txn.get("is_transfer")
    ]


def _regular(rows: list[dict]) -> list[dict]:
    return [row for row in rows if not row.get("is_one_off")]


def _totals(rows: list[dict]) -> dict:
    spend = sum(to_float(row["spend_net"]) for row in rows)
    income = sum(to_float(row["income"]) for row in rows)
    one_off = sum(to_float(row["spend_net"]) for row in rows if row.get("is_one_off"))
    saved = income - spend
    return {
        "spend": round(spend),
        "income": round(income),
        "saved": round(saved),
        "savings_rate_pct": round(saved / income * 100) if income > 0 else None,
        "one_off": round(one_off),
        "saved_without_one_off": round(saved + one_off),
    }


def _spend_by(rows: list[dict], key: str, label: str) -> dict[str, dict]:
    """Spending per key; money in (salary, a refund on its own) is not a place money went."""
    out: dict[str, dict] = {}
    for row in rows:
        if to_float(row["spend"]) <= 0 and to_float(row["spend_net"]) >= 0:
            continue
        group_key = row.get(key)
        if not group_key:
            continue
        group = out.setdefault(
            group_key, {"name": row.get(label) or group_key, "spend": 0.0, "count": 0}
        )
        group["spend"] += to_float(row["spend_net"])
        group["count"] += 1 if to_float(row["spend"]) > 0 else 0
    return out


def year_facts(
    txns: list[dict], month_end_balances: dict[str, float], year: int, today: date
) -> dict:
    """Everything the cards say, in whole euros. `txns` holds this year and the one before;
    `month_end_balances` maps "YYYY-MM" to the bank balance at that month's end."""
    is_complete = today.year > year
    through = date(year, 12, 31) if is_complete else today
    first_day, last_day = f"{year}-01-01", through.isoformat()
    # the same days a year earlier; 29 February has no twin, so the 28th stands in
    prev_last_day = through.replace(
        year=year - 1, day=min(through.day, 28 if through.month == 2 else 31)
    )
    rows = _span(txns, first_day, last_day)
    prev = _span(txns, f"{year - 1}-01-01", prev_last_day.isoformat())
    has_prev = any(row["booking_date"][:7] == f"{year - 1}-01" for row in txns)

    months: dict[int, float] = {}
    for row in _regular(rows):
        month = int(row["booking_date"][5:7])
        months[month] = months.get(month, 0.0) + to_float(row["spend_net"])
    full_months = {
        month: spend for month, spend in months.items() if is_complete or month < today.month
    }
    top_month = max(full_months, key=full_months.get) if full_months else None
    low_month = min(full_months, key=full_months.get) if full_months else None

    category_spend = _spend_by(rows, "category_id", "category_name")
    prev_category_spend = (
        _spend_by(_regular(prev), "category_id", "category_name") if has_prev else {}
    )
    regular_category_spend = _spend_by(_regular(rows), "category_id", "category_name")
    categories = [
        {
            "name": group["name"],
            "spend": round(group["spend"]),
            "prev_spend": round(prev_category_spend[key]["spend"])
            if key in prev_category_spend
            else None,
        }
        for key, group in sorted(category_spend.items(), key=lambda entry: -entry[1]["spend"])[:5]
    ]
    changes = sorted(
        (
            {
                "name": group["name"],
                "change": round(
                    group["spend"] - prev_category_spend.get(key, {"spend": 0})["spend"]
                ),
            }
            for key, group in regular_category_spend.items()
            if has_prev
        ),
        key=lambda change: -change["change"],
    )
    business = [row for row in rows if not row.get("is_person")]
    merchants = _spend_by(business, "merchant_key", "merchant_display")
    top_merchants = [
        {"name": group["name"], "spend": round(group["spend"]), "count": group["count"]}
        for group in sorted(merchants.values(), key=lambda group: -group["spend"])[:5]
    ]
    most_visited = max(merchants.values(), key=lambda group: group["count"], default=None)

    payments = [row for row in _regular(rows) if to_float(row["spend"]) > 0]
    one_offs = [
        {"name": row.get("merchant_display") or "–", "spend": round(to_float(row["spend_net"]))}
        for row in rows
        if row.get("is_one_off")
    ]
    by_day = [0.0] * 7
    for row in payments:
        by_day[date.fromisoformat(row["booking_date"][:10]).weekday()] += to_float(row["spend"])
    busiest = max(range(7), key=lambda weekday: by_day[weekday]) if payments else None

    start = month_end_balances.get(f"{year - 1}-12")
    end_key = (
        f"{year}-12"
        if is_complete
        else max((key for key in month_end_balances if key.startswith(str(year))), default=None)
    )
    end = month_end_balances.get(end_key) if end_key else None

    return {
        "year": year,
        "complete": is_complete,
        "through": through.isoformat(),
        "totals": _totals(rows),
        "prev_totals": _totals(prev) if has_prev else None,
        "months": {
            "most_expensive": {
                "month": MONTHS[top_month - 1],
                "spend": round(full_months[top_month]),
            }
            if top_month
            else None,
            "cheapest": {"month": MONTHS[low_month - 1], "spend": round(full_months[low_month])}
            if low_month
            else None,
            "average_spend": round(sum(full_months.values()) / len(full_months))
            if full_months
            else None,
        },
        "categories": categories,
        "one_offs": one_offs,
        "changes": {
            "up": [change for change in changes if change["change"] > 0][:2],
            "down": [change for change in reversed(changes) if change["change"] < 0][:2],
        },
        "merchants": top_merchants,
        "habits": {
            "payments": len(payments),
            "average_payment": round(
                sum(to_float(row["spend"]) for row in payments) / len(payments)
            )
            if payments
            else None,
            "busiest_weekday": WEEKDAYS[busiest] if busiest is not None else None,
            "most_visited": {"name": most_visited["name"], "count": most_visited["count"]}
            if most_visited
            else None,
        },
        "balance": {
            "start": round(start) if start is not None else None,
            "end": round(end) if end is not None else None,
            "change": round(end - start) if start is not None and end is not None else None,
        },
    }
