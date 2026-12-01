"""Pretplate godišnje (BACKLOG ideas 7, owner 2026-09-23): every merchant in the Pretplate
category with what it will cost over a year at today's price, what the last 12 months actually
cost, and when the next charge is due. Ended subscriptions are listed too, so one that starts
charging again is noticed."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from itertools import pairwise

CATEGORY = "subscriptions"
YEARLY_GAP_DAYS = 300  # charges this far apart are a yearly plan
MONTHLY_GRACE_DAYS = 45  # a monthly plan with no charge for this long has ended
YEARLY_GRACE_DAYS = 400
# a plan with extra usage on top (Anthropic: 112,50 on the 30th, 25 mid-month now and then) is
# priced by the median month of the last three, and its next charge follows the plan's own charge
PRICE_MONTHS = 3


def _to_float(value) -> float:
    return float(value or 0)


def _add_months(start: date, months: int) -> date:
    month = start.month - 1 + months
    year, month = start.year + month // 12, month % 12 + 1
    return start.replace(
        year=year, month=month, day=min(start.day, calendar.monthrange(year, month)[1])
    )


def _median(values: list[float]) -> float:
    values = sorted(values)
    count = len(values)
    return values[count // 2] if count % 2 else (values[count // 2 - 1] + values[count // 2]) / 2


def _monthly_price(rows: list[dict]) -> tuple[float, date]:
    """The median monthly total of the last PRICE_MONTHS charged months, and the latest charge of
    the largest amount among them (the plan itself, not the usage on top)."""
    totals: dict[str, float] = {}
    for row in rows:
        totals[row["booking_date"][:7]] = totals.get(row["booking_date"][:7], 0.0) + _to_float(
            row["spend"]
        )
    recent = sorted(totals)[-PRICE_MONTHS:]
    in_recent = [row for row in rows if row["booking_date"][:7] in recent]
    top = max(_to_float(row["spend"]) for row in in_recent)
    plan = [row for row in in_recent if _to_float(row["spend"]) == top][-1]
    return _median([totals[month] for month in recent]), date.fromisoformat(
        plan["booking_date"][:10]
    )


def _is_plan_charge(charge: dict) -> bool:
    return (
        charge["category_id"] == CATEGORY
        and _to_float(charge["spend"]) > 0
        and not charge.get("is_refund")
    )


def plan_merchant_keys(txns: list[dict]) -> set[str]:
    """Every merchant key behind a plan, active or ended. A plan groups by its name on screen, so
    one plan can span several keys (Google Cloud); marts.recurring rows carry a single key."""
    return {
        charge.get("merchant_key") or charge["counterparty_name_norm"]
        for charge in txns
        if _is_plan_charge(charge)
    }


def subscriptions(txns: list[dict], today: date) -> dict:
    """Active plans (dearest per year first) and ended ones (latest first), with the yearly total."""
    charges: dict[str, list[dict]] = {}
    for charge in txns:
        if not _is_plan_charge(charge):
            continue
        # by the name on screen: Google Cloud puts an invoice code in every descriptor, so each
        # charge has its own merchant key
        key = (
            charge.get("merchant_display")
            or charge.get("merchant_key")
            or charge["counterparty_name_norm"]
        )
        charges.setdefault(key.lower(), []).append(charge)
    active, ended = [], []
    year_ago = (today - timedelta(days=365)).isoformat()
    for rows in charges.values():
        rows.sort(key=lambda charge: charge["booking_date"])
        days = [date.fromisoformat(charge["booking_date"][:10]) for charge in rows]
        last = days[-1]
        gaps = [(later - earlier).days for earlier, later in pairwise(days)]
        is_yearly = bool(gaps) and _median(gaps) >= YEARLY_GAP_DAYS
        if is_yearly:
            price, anchor = _to_float(rows[-1]["spend"]), last
        else:
            price, anchor = _monthly_price(rows)
        item = {
            "merchant_key": rows[-1].get("merchant_key") or rows[-1]["counterparty_name_norm"],
            "name": rows[-1].get("merchant_display") or rows[-1].get("merchant_key"),
            "cadence": "yearly" if is_yearly else "monthly",
            "price": round(price, 2),
            "per_year": round(price if is_yearly else price * 12, 2),
            "paid_last_12m": round(
                sum(
                    _to_float(charge["spend"])
                    for charge in rows
                    if charge["booking_date"][:10] >= year_ago
                ),
                2,
            ),
            "paid_total": round(sum(_to_float(charge["spend"]) for charge in rows), 2),
            "charges": len(rows),
            "first_charge": days[0].isoformat(),
            "last_charge": last.isoformat(),
        }
        grace = YEARLY_GRACE_DAYS if is_yearly else MONTHLY_GRACE_DAYS
        if (today - last).days <= grace:
            next_charge = _add_months(anchor, 12 if is_yearly else 1)
            while next_charge < today:
                next_charge = _add_months(next_charge, 12 if is_yearly else 1)
            active.append({**item, "next_charge": next_charge.isoformat()})
        else:
            ended.append(item)
    active.sort(key=lambda plan: -plan["per_year"])
    ended.sort(key=lambda plan: plan["last_charge"], reverse=True)
    per_year = round(sum(plan["per_year"] for plan in active), 2)
    return {
        "per_year": per_year,
        "per_month": round(per_year / 12, 2),
        "active": active,
        "ended": ended,
    }
