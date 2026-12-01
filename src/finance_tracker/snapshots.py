"""Analiza > Stanje, like Wealthy Exile (owner 2026-09-23): a snapshot is every bank pull (the
daily run and each Osvjezi), the accounts' balances plus the broker value nearest to it. Between
two snapshots: the net change and its pace, money in and out by category and merchant, and the
broker's market move apart from what was paid into it. Bank rows carry a date and no time, so a
span counts the rows booked after the first snapshot's day up to the second's; the per-hour
figure is an average over the span, never a clock."""

from __future__ import annotations

from datetime import datetime, timedelta

from finance_tracker.amounts import to_float
from finance_tracker.clock import ZAGREB

BROKER_NEAR = timedelta(hours=12)  # the broker job runs half an hour after the bank pull
AUTO_HOUR = 6  # the daily pull, 06:00 Zagreb
# merchant_rules r023: the one place money is invested whose value the app reads. Anything else in
# category investments (Revolut's investment account has no API, owner 2026-10-01) left the
# accounts without arriving in a value the snapshots know.
BROKER_MERCHANT_KEY = "trading212"


def _as_datetime(value) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


def build(balances: list[dict], broker: list[dict]) -> list[dict]:
    """balances: one row per account and pull (taken_at, account_id, amount); broker: (as_of,
    total_value). Oldest first."""
    pulls: dict[datetime, dict[str, float]] = {}
    for row in balances:
        pulls.setdefault(_as_datetime(row["taken_at"]), {})[row["account_id"]] = to_float(
            row["amount"]
        )
    marks = sorted(
        (_as_datetime(broker_row["as_of"]), to_float(broker_row["total_value"]))
        for broker_row in broker
    )
    out = []
    for taken_at in sorted(pulls):
        near = [
            (abs(marked_at - taken_at), mark_value)
            for marked_at, mark_value in marks
            if abs(marked_at - taken_at) <= BROKER_NEAR
        ]
        before = [mark_value for marked_at, mark_value in marks if marked_at <= taken_at]
        value = min(near)[1] if near else (before[-1] if before else None)
        bank = round(sum(pulls[taken_at].values()), 2)
        local = taken_at.astimezone(ZAGREB)
        out.append(
            {
                "taken_at": taken_at.isoformat(),
                "source": "auto" if local.hour == AUTO_HOUR and local.minute < 15 else "manual",
                "bank": bank,
                "broker": None if value is None else round(value, 2),
                "total": round(bank + (value or 0.0), 2),
            }
        )
    return out


def by_granularity(snapshots: list[dict], granularity: str) -> list[dict]:
    """All of them, or the last one of each day, week or month."""
    if granularity == "all":
        return snapshots
    last: dict[str, dict] = {}
    for snapshot in snapshots:
        day = _as_datetime(snapshot["taken_at"]).astimezone(ZAGREB).date()
        if granularity == "week":
            key = (day - timedelta(days=day.weekday())).isoformat()
        elif granularity == "month":
            key = day.isoformat()[:7]
        else:
            key = day.isoformat()
        last[key] = snapshot
    return list(last.values())


def diff(earlier: dict, later: dict, txns: list[dict]) -> dict:
    """What happened from snapshot a to snapshot b (a is the earlier one)."""
    if _as_datetime(earlier["taken_at"]) > _as_datetime(later["taken_at"]):
        earlier, later = later, earlier
    earlier_at, later_at = _as_datetime(earlier["taken_at"]), _as_datetime(later["taken_at"])
    from_day, to_day = (
        earlier_at.astimezone(ZAGREB).date().isoformat(),
        later_at.astimezone(ZAGREB).date().isoformat(),
    )
    rows = [txn for txn in txns if from_day < txn["booking_date"][:10] <= to_day]
    categories: dict[str, dict] = {}
    merchants: dict[str, dict] = {}
    deposits = 0.0
    untracked = 0.0
    for txn in rows:
        if txn["category_id"] == "investments":
            # money sent to invest is not spending; only the broker's share explains its move
            if txn.get("merchant_key") == BROKER_MERCHANT_KEY:
                deposits -= to_float(txn["amount"])
            else:
                untracked -= to_float(txn["amount"])
        if txn.get("is_transfer"):
            continue
        category = categories.setdefault(
            txn["category_id"], {"category_id": txn["category_id"], "income": 0.0, "spend": 0.0}
        )
        category["income"] += to_float(txn["income"])
        category["spend"] += to_float(txn["spend_net"])
        if to_float(txn["spend"]) > 0 and not txn.get("is_person"):
            merchant_key = txn.get("merchant_key") or txn["counterparty_name_norm"]
            merchant = merchants.setdefault(
                merchant_key, {"name": txn.get("merchant_display") or merchant_key, "spend": 0.0}
            )
            merchant["spend"] += to_float(txn["spend_net"])
    hours = (later_at - earlier_at).total_seconds() / 3600
    broker_change = (
        None
        if earlier["broker"] is None or later["broker"] is None
        else to_float(later["broker"]) - to_float(earlier["broker"])
    )
    # a broker connected in between is not a gain: like is compared with like
    change = to_float(later["bank"]) - to_float(earlier["bank"]) + (broker_change or 0.0)
    income = sum(category["income"] for category in categories.values())
    spend = sum(category["spend"] for category in categories.values())
    return {
        "from": earlier["taken_at"],
        "to": later["taken_at"],
        "hours": round(hours, 1),
        "change": round(change, 2),
        "per_hour": round(change / hours, 2) if hours > 0 else None,
        "per_day": round(change / hours * 24, 2) if hours > 0 else None,
        "bank_change": round(to_float(later["bank"]) - to_float(earlier["bank"]), 2),
        "broker_change": None if broker_change is None else round(broker_change, 2),
        "deposits": round(deposits, 2),
        "invested_untracked": round(untracked, 2),
        "market": None if broker_change is None else round(broker_change - deposits, 2),
        "income": round(income, 2),
        "spend": round(spend, 2),
        "days": {"from": from_day, "to": to_day},
        "categories": sorted(
            (
                {
                    **category,
                    "income": round(category["income"], 2),
                    "spend": round(category["spend"], 2),
                }
                for category in categories.values()
                if category["income"] or category["spend"]
            ),
            key=lambda category: -(category["spend"] + category["income"]),
        ),
        "merchants": [
            {**merchant, "spend": round(merchant["spend"], 2)}
            for merchant in sorted(merchants.values(), key=lambda merchant: -merchant["spend"])[:8]
        ],
    }
