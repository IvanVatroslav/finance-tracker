"""Neobično: the anomalies the marts do not know, computed over the snapshot rows."""

from __future__ import annotations

from datetime import date, timedelta
from itertools import pairwise

from finance_tracker.amounts import to_float


def _median(values: list[float]) -> float:
    values = sorted(values)
    count = len(values)
    if not count:
        return 0.0
    return values[count // 2] if count % 2 else (values[count // 2 - 1] + values[count // 2]) / 2


SKIPPED_CATEGORIES = {"other", "transfers", "investments", "people"}


def _signal(kind: str, txn: dict, amount: float, reference: float) -> dict:
    return {
        "kind": kind,
        "month": txn["month"],
        "category_id": txn["category_id"],
        "transaction_id": txn["transaction_id"],
        "booking_date": txn["booking_date"][:10],
        "merchant_display": txn.get("merchant_display"),
        "merchant_key": txn.get("merchant_key"),
        "amount": amount,
        "reference_amount": reference,
    }


def _is_plain_spend(txn: dict) -> bool:
    return (
        to_float(txn["spend"]) > 0
        and not txn.get("is_refund")
        and not txn.get("is_transfer")
        and not txn.get("is_one_off")
        and txn["category_id"] not in SKIPPED_CATEGORIES
        and txn["status"] != "pending"
    )


def _price_changes(spend: list[dict], recurring: list[dict], window_start: str) -> list[dict]:
    """A recurring charge whose latest payment moved by more than 15 % and 2 €."""
    expected = {
        row["merchant_key"]: to_float(row["expected_amount"])
        for row in recurring
        if row.get("months_present", 0) >= 4
    }
    out: list[dict] = []
    seen: set[str] = set()
    for row in spend:  # newest first
        merchant_key = row.get("merchant_key")
        if (
            not merchant_key
            or merchant_key in seen
            or merchant_key not in expected
            or row["booking_date"] < window_start
        ):
            continue
        seen.add(merchant_key)
        expected_amount, got = expected[merchant_key], to_float(row["spend"])
        if expected_amount > 0 and abs(got - expected_amount) >= max(2.0, 0.15 * expected_amount):
            out.append(_signal("price_change", row, round(got, 2), round(expected_amount, 2)))
    return out


def _first_seen(txns: list[dict]) -> dict[str, str]:
    """merchant_key -> the first booking day, over every row but private persons."""
    first: dict[str, str] = {}
    for txn in txns:
        merchant_key = txn.get("merchant_key")
        if not merchant_key or txn.get("is_person"):
            continue
        day = txn["booking_date"][:10]
        if day < first.get(merchant_key, "9999"):
            first[merchant_key] = day
    return first


def _new_merchants(txns: list[dict], spend: list[dict], window_start: str) -> list[dict]:
    """A merchant paid for the first time ever, 50 € or more, in the window."""
    first_seen = _first_seen(txns)
    out: list[dict] = []
    seen: set[str] = set()
    for txn in spend:
        merchant_key = txn.get("merchant_key")
        if (
            not merchant_key
            or first_seen.get(merchant_key) != txn["booking_date"][:10]
            or merchant_key in seen
        ):
            continue
        if txn["booking_date"] < window_start or to_float(txn["spend"]) < 50:
            continue
        seen.add(merchant_key)
        out.append(_signal("new_merchant", txn, round(to_float(txn["spend"]), 2), 0.0))
    return out


def _big_days(spend: list[dict], today: date, window_start: str) -> list[dict]:
    """A day far above the usual: more than 3x the median of spending days in the last 90 days."""
    by_day: dict[str, float] = {}
    for txn in spend:
        by_day[txn["booking_date"][:10]] = by_day.get(txn["booking_date"][:10], 0.0) + to_float(
            txn["spend"]
        )
    since = (today - timedelta(days=90)).isoformat()
    median = _median([total for day, total in by_day.items() if day >= since])
    if median <= 0:
        return []
    return [
        {
            "kind": "big_day",
            "month": day[:7] + "-01",
            "category_id": "",
            "transaction_id": None,
            "booking_date": day,
            "merchant_display": None,
            "merchant_key": None,
            "amount": round(total, 2),
            "reference_amount": round(median, 2),
        }
        for day, total in by_day.items()
        if day >= window_start and total > 3 * median and total >= 250
    ]


def _duplicates(spend: list[dict], window_start: str) -> list[dict]:
    """A possible double charge: same merchant, same amount, within two days."""
    by_key: dict[tuple[str, float], list[dict]] = {}
    for txn in spend:
        merchant_key = txn.get("merchant_key")
        if merchant_key and txn["booking_date"] >= window_start and to_float(txn["spend"]) >= 20:
            by_key.setdefault((merchant_key, round(to_float(txn["spend"]), 2)), []).append(txn)
    out: list[dict] = []
    for (merchant_key, amount), rows in by_key.items():
        rows = sorted(rows, key=lambda row: row["booking_date"])
        for earlier, later in pairwise(rows):
            earlier_day = date.fromisoformat(earlier["booking_date"][:10])
            later_day = date.fromisoformat(later["booking_date"][:10])
            if (later_day - earlier_day).days <= 2:
                out.append(
                    {
                        **_signal("duplicate", later, amount, amount),
                        "other_date": earlier["booking_date"][:10],
                    }
                )
    return out


def compute_signals(txns: list[dict], recurring: list[dict], today: date) -> list[dict]:
    """The anomalies the marts do not know (owner likes Neobično, 2026-09-21): a recurring
    charge that changed price, a new merchant with a real amount, a day far above the usual, and
    a possible double charge. Spend only, no transfers, persons or "other"; last two months."""
    window_start = (today.replace(day=1) - timedelta(days=1)).replace(day=1).isoformat()
    spend = [txn for txn in txns if _is_plain_spend(txn)]
    out = [
        *_price_changes(spend, recurring, window_start),
        *_new_merchants(txns, spend, window_start),
        *_big_days(spend, today, window_start),
        *_duplicates(spend, window_start),
    ]
    return sorted(out, key=lambda txn: (txn["booking_date"], txn["amount"]), reverse=True)


def signal_ref(signal: dict) -> str:
    """What identifies one signal across recomputations: the transaction, the day, or the
    category month. The same key is stored in core.dismissed_signals."""
    if signal["kind"] == "big_day":
        return signal["booking_date"]
    if signal["kind"] == "category":
        return f"{signal['month'][:10]}|{signal['category_id']}"
    return signal["transaction_id"] or ""
