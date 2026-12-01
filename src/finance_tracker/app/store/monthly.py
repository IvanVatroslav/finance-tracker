"""Month aggregates recomputed from the live-patched transactions, the same definitions as the
dbt marts, so a category change or a one-off mark shows before the transform job runs."""

from __future__ import annotations

from datetime import date, timedelta

from finance_tracker.amounts import to_float


def apply_live_decisions(
    txns: list[dict], overrides: dict[str, str], manual: dict[str, str]
) -> None:
    """Overrides and manual merchant rows written since the last transform, in place.
    Precedence as in the mart: override > manual merchant (never on an internal transfer)."""
    for txn in txns:
        override_category = overrides.get(txn["transaction_id"])
        if override_category:
            txn["category_id"], txn["category_source"], txn["suggested_category_id"] = (
                override_category,
                "override",
                None,
            )
            continue
        manual_category = manual.get(txn.get("merchant_key") or "")
        if manual_category and not txn.get("is_internal_transfer"):
            txn["category_id"], txn["category_source"], txn["suggested_category_id"] = (
                manual_category,
                "manual",
                None,
            )


def apply_one_offs(txns: list[dict], marks: dict[str, bool]) -> None:
    """One-off marks ("jednokratni trošak") written since the last transform, in place; only spending can be
    one."""
    for txn in txns:
        mark = marks.get(txn["transaction_id"])
        if mark is not None:
            txn["is_one_off"] = mark and to_float(txn["amount"]) < 0 and not txn.get("is_transfer")


def regular_spend(txn: dict) -> float:
    """spend_net without a one-off: what averages and comparisons count."""
    return 0.0 if txn.get("is_one_off") else to_float(txn["spend_net"])


def _empty_category_month() -> dict:
    return {
        "total": 0.0,
        "total_gross": 0.0,
        "refunds": 0.0,
        "income_total": 0.0,
        "txn_count": 0,
        "total_regular": 0.0,
    }


def _add_to_category(category_months: dict[tuple[str, str], dict], txn: dict) -> None:
    entry = category_months.setdefault((txn["month"], txn["category_id"]), _empty_category_month())
    entry["total"] += to_float(txn["spend_net"])
    entry["total_regular"] += regular_spend(txn)
    entry["total_gross"] += to_float(txn["spend"])
    entry["refunds"] += to_float(txn["refund"])
    entry["income_total"] += to_float(txn["income"])
    entry["txn_count"] += 1


def _counts_for_merchant(txn: dict) -> bool:
    if not txn.get("merchant_key") or txn.get("is_person"):
        return False
    return to_float(txn["spend"]) > 0 or to_float(txn["refund"]) > 0


def _add_to_merchant(merchant_months: dict[tuple[str, str], dict], txn: dict) -> None:
    entry = merchant_months.setdefault(
        (txn["month"], txn["merchant_key"]),
        {
            "merchant_display": txn.get("merchant_display"),
            "category_id": txn["category_id"],
            "total": 0.0,
            "total_gross": 0.0,
            "refunds": 0.0,
            "txn_count": 0,
            "last_seen": txn["booking_date"][:10],
        },
    )
    entry["total"] += to_float(txn["spend_net"])
    entry["total_gross"] += to_float(txn["spend"])
    entry["refunds"] += to_float(txn["refund"])
    entry["txn_count"] += 1 if to_float(txn["spend"]) > 0 else 0
    entry["last_seen"] = max(entry["last_seen"], txn["booking_date"][:10])


def _month_spine(first: str, last: str) -> list[str]:
    months: list[str] = []
    month_start = date.fromisoformat(first)
    while month_start.isoformat() <= last:
        months.append(month_start.isoformat())
        month_start = (month_start + timedelta(days=32)).replace(day=1)
    return months


def _rounded(row: dict) -> dict:
    return {k: round(v, 2) if isinstance(v, float) else v for k, v in row.items()}


def _category_rows(
    category_months: dict[tuple[str, str], dict], names: dict[str, str]
) -> list[dict]:
    """monthly_category over a month x category spine, so deltas and averages see the zero
    months."""
    months = _month_spine(
        min(month for month, _ in category_months), max(month for month, _ in category_months)
    )
    category_ids = sorted({category_id for _, category_id in category_months})
    month_total = {
        month: sum(
            entry["total"]
            for (entry_month, _), entry in category_months.items()
            if entry_month == month
        )
        for month in months
    }
    out: list[dict] = []
    for category_id in category_ids:
        # a one-off counts in the month's total, not in its deltas and averages
        series = [
            category_months.get((month, category_id), {}).get("total_regular", 0.0)
            for month in months
        ]
        for i, month in enumerate(months):
            entry = category_months.get((month, category_id)) or _empty_category_month()
            prev = series[max(0, i - 3) : i]
            avg = sum(prev) / len(prev) if prev else None
            out.append(
                {
                    "month": month,
                    "category_id": category_id,
                    "category_name": names.get(category_id, category_id),
                    **_rounded(entry),
                    "delta_vs_prev_month": round(series[i] - series[i - 1], 2) if i else None,
                    "delta_vs_3m_avg": round(series[i] - avg, 2) if avg is not None else None,
                    "avg_3m": round(avg, 2) if avg is not None else None,
                    "share_of_month": (entry["total"] / month_total[month])
                    if month_total.get(month)
                    else None,
                }
            )
    out.sort(key=lambda row: (row["month"], -row["total"]), reverse=False)
    return out


def _merchant_rows(merchant_months: dict[tuple[str, str], dict]) -> list[dict]:
    """monthly_merchant: per month, merchants ranked by total, new ones marked."""
    first_month = {}
    for (month, merchant_key), _entry in sorted(merchant_months.items()):
        first_month.setdefault(merchant_key, month)
    out: list[dict] = []
    for month in sorted({month for month, _ in merchant_months}):
        rows = sorted(
            (
                (merchant_key, entry)
                for (entry_month, merchant_key), entry in merchant_months.items()
                if entry_month == month
            ),
            key=lambda keyed_entry: -keyed_entry[1]["total"],
        )
        for rank, (merchant_key, entry) in enumerate(rows, start=1):
            out.append(
                {
                    "month": month,
                    "merchant_key": merchant_key,
                    **_rounded(entry),
                    "is_new_this_month": first_month[merchant_key] == month,
                    "rank_in_month": rank,
                }
            )
    return out


def compute_monthly(
    txns: list[dict], names: dict[str, str] | None = None
) -> tuple[list[dict], list[dict]]:
    """monthly_category and monthly_merchant rows from the (live-patched) transactions, the same
    definitions as the dbt marts. Recomputed after every category change so the app never shows
    a total the transform job has not caught up with yet."""
    category_months: dict[tuple[str, str], dict] = {}
    merchant_months: dict[tuple[str, str], dict] = {}
    for txn in txns:
        if not txn.get("is_transfer"):
            _add_to_category(category_months, txn)
        if _counts_for_merchant(txn):
            _add_to_merchant(merchant_months, txn)
    if not category_months:
        return [], []
    return _category_rows(category_months, names or {}), _merchant_rows(merchant_months)


def patch_summary(summary: list[dict], txns: list[dict]) -> None:
    """uncategorized_count/spend per month from the live rows (the nav badge and the task block),
    and the one-offs with everything the mart derives from them (a mark shows at once)."""
    count: dict[str, int] = {}
    spend: dict[str, float] = {}
    one_off: dict[str, float] = {}
    for txn in txns:
        if txn["category_id"] == "other" and not txn.get("is_transfer"):
            count[txn["month"]] = count.get(txn["month"], 0) + 1
            spend[txn["month"]] = spend.get(txn["month"], 0.0) + to_float(txn["spend_net"])
        if txn.get("is_one_off"):
            one_off[txn["month"]] = one_off.get(txn["month"], 0.0) + to_float(txn["spend_net"])
    for month_row in summary:
        month_row["uncategorized_count"] = count.get(month_row["month"], 0)
        month_row["uncategorized_spend"] = round(spend.get(month_row["month"], 0.0), 2)
        month_row["one_off"] = round(one_off.get(month_row["month"], 0.0), 2)
        month_row["net_regular"] = round(
            to_float(month_row.get("income"))
            - to_float(month_row.get("outflow"))
            + month_row["one_off"],
            2,
        )
    oldest_first = sorted(summary, key=lambda month_row: str(month_row["month"]))
    regular = [
        to_float(month_row.get("outflow")) - month_row["one_off"] for month_row in oldest_first
    ]
    for i, month_row in enumerate(oldest_first):
        prev = regular[max(0, i - 3) : i]
        month_row["outflow_prev_month"] = round(regular[i - 1], 2) if i else None
        month_row["outflow_avg_3m"] = round(sum(prev) / len(prev), 2) if prev else None
