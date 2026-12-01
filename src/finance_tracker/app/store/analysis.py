"""Pure reads over the snapshot rows: the month's pace, the Analiza report and the
transaction filter."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

from finance_tracker.amounts import to_float
from finance_tracker.app.store.monthly import regular_spend


@dataclass(frozen=True)
class AnalysisRequest:
    """The Analiza report's span and shape, as the route validated it."""

    date_from: date
    date_to: date
    granularity: str = "month"
    group_by: str = "category"
    top: int = 8


@dataclass(frozen=True)
class TransactionFilter:
    """The transaction list's filters and page, as the route validated them."""

    month: date | None = None
    category_id: str | None = None
    merchant_key: str | None = None
    search: str | None = None
    uncategorized: bool = False
    limit: int = 100
    offset: int = 0


def period_of(booking_date: str, granularity: str) -> str:
    if granularity == "day":
        return booking_date[:10]
    day = date.fromisoformat(booking_date[:10])
    if granularity == "week":
        return (day - timedelta(days=day.weekday())).isoformat()
    return day.replace(day=1).isoformat()


@dataclass(frozen=True)
class MonthSpan:
    """A month up to its cutoff (today in the running month, else its last day) and what it is
    compared with: the same days of the month before while it runs, the whole month before once it
    is over. The one baseline of every "change" (UX review 7, top 2)."""

    month_key: str
    cutoff: str
    cutoff_day: int
    days_in_month: int
    prev_month_key: str
    prev_cutoff: str


def month_span(month: date, today: date) -> MonthSpan:
    days_in_month = calendar.monthrange(month.year, month.month)[1]
    is_current_month = (today.year, today.month) == (month.year, month.month)
    cutoff_day = today.day if is_current_month else days_in_month
    prev_first = (month.replace(day=1) - timedelta(days=1)).replace(day=1)
    prev_days = calendar.monthrange(prev_first.year, prev_first.month)[1]
    return MonthSpan(
        month_key=month.isoformat(),
        cutoff=month.replace(day=min(cutoff_day, days_in_month)).isoformat(),
        cutoff_day=cutoff_day,
        days_in_month=days_in_month,
        prev_month_key=prev_first.isoformat(),
        prev_cutoff=prev_first.replace(
            day=min(cutoff_day, prev_days) if is_current_month else prev_days
        ).isoformat(),
    )


def compute_pace(txns: list[dict], month: date, today: date) -> dict:
    """Spend to date in `month`, the same span of the previous month, and a projection. A one-off
    is in to_date and in `one_off`; the previous month and the projection leave one-offs out."""
    span = month_span(month, today)
    to_date = prev_same = prev_full = uncategorized_spend = one_off = 0.0
    uncategorized_count = pending = 0
    for txn in txns:
        txn_month = txn["month"]
        if txn_month == span.month_key:
            if txn["booking_date"] <= span.cutoff:
                to_date += to_float(txn["spend_net"])
                one_off += to_float(txn["spend_net"]) - regular_spend(txn)
            if txn["category_id"] == "other" and not txn["is_transfer"]:
                uncategorized_count += 1
                uncategorized_spend += to_float(txn["spend_net"])
            if txn["status"] == "pending":
                pending += 1
        elif txn_month == span.prev_month_key:
            prev_full += regular_spend(txn)
            if txn["booking_date"] <= span.prev_cutoff:
                prev_same += regular_spend(txn)
    regular = to_date - one_off
    cutoff_day, days_in_month = span.cutoff_day, span.days_in_month
    projected = (regular / cutoff_day * days_in_month if cutoff_day else regular) + one_off
    return {
        "month": span.month_key,
        "day": cutoff_day,
        "days_in_month": days_in_month,
        "prev_from": span.prev_month_key,
        "prev_to": span.prev_cutoff,
        "to_date": round(to_date, 2),
        "one_off": round(one_off, 2),
        "prev_same_span": round(prev_same, 2),
        "prev_full": round(prev_full, 2),
        "projected": round(projected, 2),
        "uncategorized_count": uncategorized_count,
        "uncategorized_spend": round(uncategorized_spend, 2),
        "pending_count": pending,
    }


def _change(regular: float, prev_regular: float) -> float | None:
    """The hero's rule for every delta: without one-offs, and only against a baseline that had
    spending (a first month is "novo", not "+100 %")."""
    return round(regular - prev_regular, 2) if prev_regular > 0 else None


def with_changes(
    category_rows: list[dict], txns: list[dict], month: date, today: date
) -> list[dict]:
    """The month's category rows with `change`: the category's spend to date against the same
    days of the month before, as the headline compares (never the 3-month average, which the
    bars draw as a tick). The totals stay the marts' spend_net, so the rows sum to the headline."""
    span = month_span(month, today)
    current: dict[str, float] = {}
    prev: dict[str, float] = {}
    for txn in txns:
        if txn.get("is_transfer"):
            continue
        category_id = txn["category_id"]
        if txn["month"] == span.month_key and txn["booking_date"] <= span.cutoff:
            current[category_id] = current.get(category_id, 0.0) + regular_spend(txn)
        elif txn["month"] == span.prev_month_key and txn["booking_date"] <= span.prev_cutoff:
            prev[category_id] = prev.get(category_id, 0.0) + regular_spend(txn)
    return [
        {
            **row,
            "prev_same_span": round(prev.get(row["category_id"], 0.0), 2),
            "change": _change(
                current.get(row["category_id"], 0.0), prev.get(row["category_id"], 0.0)
            ),
        }
        for row in category_rows
    ]


def _previous_span(date_from: date, date_to: date, today: date | None) -> tuple[date, date]:
    """The span the report compares with. Whole calendar months compare with the same number of
    calendar months before them ("kolovoz", not "2.8. do 31.8."; UX review 3, top 1); any other
    span shifts back by itself."""
    last_day = calendar.monthrange(date_to.year, date_to.month)[1]
    if date_from.day != 1 or date_to.day != last_day:
        span = (date_to - date_from).days + 1
        return date_from - timedelta(days=span), date_from - timedelta(days=1)
    n_months = (date_to.year - date_from.year) * 12 + date_to.month - date_from.month + 1
    prev_to = date_from - timedelta(days=1)
    prev_from = prev_to.replace(day=1)
    for _ in range(n_months - 1):
        prev_from = (prev_from - timedelta(days=1)).replace(day=1)
    # a month still running compares with the same days of the month before, as Pregled does
    # (UX review 4, top 3): 1.-22. 9. against 1.-22. 8., never 22 days against 31; on its last day
    # too, so 1.-30. 9. meets 1.-30. 8. as in compute_pace
    if today and date_from <= today <= date_to:
        prev_to = prev_to.replace(
            day=min(today.day, calendar.monthrange(prev_to.year, prev_to.month)[1])
        )
    return prev_from, prev_to


def _group_key(txn: dict, group_by: str) -> str:
    if group_by == "category":
        return txn["category_id"]
    if group_by == "merchant":
        return txn.get("merchant_key") or txn.get("counterparty_name_norm") or "nepoznato"
    return txn["account_id"]


def _group_label(txn: dict, group_by: str) -> str | None:
    if group_by == "category":
        return txn.get("category_name")
    if group_by == "merchant":
        return txn.get("merchant_display")
    return txn["account_id"]


def _in_span(txns: list[dict], start: str, end: str) -> list[dict]:
    return [
        txn for txn in txns if start <= txn["booking_date"][:10] <= end and not txn["is_transfer"]
    ]


def _ranked_groups(current: list[dict], prev: list[dict], group_by: str) -> list[dict]:
    """One row per group, largest first, with its share, rank, the previous span's total and the
    change without one-offs. The share is of the headline (spend net of every refund), so a
    netted-negative group (Keks money in Osobe) has a negative share and all shares sum to 1."""
    groups: dict[str, dict] = {}
    regular: dict[str, float] = {}
    for txn in current:
        key = _group_key(txn, group_by)
        group = groups.setdefault(
            key, {"key": key, "label": _group_label(txn, group_by), "total": 0.0, "txn_count": 0}
        )
        group["total"] += to_float(txn["spend_net"])
        regular[key] = regular.get(key, 0.0) + regular_spend(txn)
        if to_float(txn["spend"]) > 0:
            group["txn_count"] += 1
    prev_by_key: dict[str, float] = {}
    prev_regular: dict[str, float] = {}
    for txn in prev:
        key = _group_key(txn, group_by)
        prev_by_key[key] = prev_by_key.get(key, 0.0) + to_float(txn["spend_net"])
        prev_regular[key] = prev_regular.get(key, 0.0) + regular_spend(txn)
    ordered = sorted(groups.values(), key=lambda group: -group["total"])
    headline = sum(group["total"] for group in ordered)
    for i, group in enumerate(ordered, 1):
        key = group["key"]
        group["prev_total"] = round(prev_by_key.get(key, 0.0), 2)
        group["change"] = _change(regular[key], prev_regular.get(key, 0.0))
        group["share"] = group["total"] / headline if headline > 0 else None
        group["rank"] = i
        group["total"] = round(group["total"], 2)
    return ordered


def _period_series(
    current: list[dict], granularity: str, group_by: str, top_set: set[str]
) -> tuple[list[dict], list[dict]]:
    """(total per period per top group, the rest as "__other__"; totals per period)."""
    periods: dict[tuple[str, str], float] = {}
    totals: dict[str, dict] = {}
    for txn in current:
        period = period_of(txn["booking_date"], granularity)
        key = _group_key(txn, group_by)
        series_key = key if key in top_set else "__other__"
        periods[(period, series_key)] = periods.get((period, series_key), 0.0) + to_float(
            txn["spend_net"]
        )
        period_total = totals.setdefault(
            period, {"period": period, "spend": 0.0, "income": 0.0, "refunds": 0.0}
        )
        period_total["spend"] += to_float(txn["spend_net"])
        period_total["income"] += to_float(txn["income"])
        period_total["refunds"] += to_float(txn["refund"])
    by_period = [
        {"period": period, "key": series_key, "total": round(v, 2)}
        for (period, series_key), v in sorted(periods.items())
    ]
    period_totals = [
        {
            **period_total,
            "spend": round(period_total["spend"], 2),
            "income": round(period_total["income"], 2),
            "refunds": round(period_total["refunds"], 2),
        }
        for _, period_total in sorted(totals.items())
    ]
    return by_period, period_totals


def compute_analysis(txns: list[dict], request: AnalysisRequest, today: date | None = None) -> dict:
    """GCP-billing style report: totals per period per group, a table with share and the change
    against the previous span of equal length (a running month: the same days of the month before,
    as Pregled). Spend only (net of refunds, no transfers); changes leave one-offs out."""
    date_from, date_to = request.date_from, request.date_to
    granularity, group_by = request.granularity, request.group_by
    prev_from, prev_to = _previous_span(date_from, date_to, today)
    from_iso, to_iso, prev_from_iso, prev_to_iso = (
        date_from.isoformat(),
        date_to.isoformat(),
        prev_from.isoformat(),
        prev_to.isoformat(),
    )
    current = _in_span(txns, from_iso, to_iso)
    prev = _in_span(txns, prev_from_iso, prev_to_iso)
    ordered = _ranked_groups(current, prev, group_by)
    top_keys = [group["key"] for group in ordered[: request.top]]
    periods, period_totals = _period_series(current, granularity, group_by, set(top_keys))
    return {
        "from": from_iso,
        "to": to_iso,
        "prev_from": prev_from_iso,
        "prev_to": prev_to_iso,
        "granularity": granularity,
        "group_by": group_by,
        "groups": ordered,
        "top_keys": top_keys,
        "periods": periods,
        "period_totals": period_totals,
        "total": round(sum(to_float(txn["spend_net"]) for txn in current), 2),
        "prev_total": round(sum(to_float(txn["spend_net"]) for txn in prev), 2),
        "change": _change(
            sum(regular_spend(txn) for txn in current), sum(regular_spend(txn) for txn in prev)
        ),
        "income_total": round(sum(to_float(txn["income"]) for txn in current), 2),
        "prev_income_total": round(sum(to_float(txn["income"]) for txn in prev), 2),
    }


def filter_transactions(txns: list[dict], filters: TransactionFilter) -> list[dict]:
    month_key = filters.month.isoformat() if filters.month else None
    needle = filters.search.strip().lower() if filters.search else None
    out = []
    for txn in txns:
        if month_key and txn["month"] != month_key:
            continue
        if filters.category_id and txn["category_id"] != filters.category_id:
            continue
        if filters.merchant_key and txn.get("merchant_key") != filters.merchant_key:
            continue
        if filters.uncategorized and not (txn["category_id"] == "other" and not txn["is_transfer"]):
            continue
        if (
            needle
            and needle
            not in (
                (txn.get("counterparty_name") or "") + " " + (txn.get("remittance_info") or "")
            ).lower()
        ):
            continue
        out.append(txn)
    return out[filters.offset : filters.offset + filters.limit]
