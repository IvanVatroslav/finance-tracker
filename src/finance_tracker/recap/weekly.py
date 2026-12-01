"""The weekly verdict (owner, 2026-10-18): one word about the week that just ended, "chill" or
"over", decided by a rule, never by the model. Regular spend of the week (no one-offs, transfers,
investments or payments to people) against the median of the weeks before it; the model only
writes one sentence around the numbers it is given (SPEC D6)."""

from __future__ import annotations

from datetime import date, timedelta
from statistics import median

from google.cloud import bigquery

from finance_tracker.amounts import to_float
from finance_tracker.recap.rows import rounded_rows

BASELINE_WEEKS = 8
MIN_BASELINE_WEEKS = 4
# within these bounds the week is "po običaju"; below is chill, above is over
CHILL_BELOW = 0.85
OVER_ABOVE = 1.15
CHILL, USUAL, OVER = "chill", "usual", "over"
# spending that says nothing about the week's habits
NOT_SPENDING = frozenset({"people", "investments", "transfers"})


def week_start(day: date) -> date:
    """The Monday of the week `day` is in."""
    return day - timedelta(days=day.weekday())


def last_week(today: date) -> date:
    """The Monday of the last week that is over."""
    return week_start(today) - timedelta(days=7)


def users_for_week(bq: bigquery.Client, project: str, week: date) -> list[str]:
    return [
        row["user_id"]
        for row in rounded_rows(
            bq,
            f"""
            select distinct user_id from `{project}.marts.transactions_enriched`
            where booking_date between @week_start and date_add(@week_start, interval 6 day)
            """,
            week_start=week,
        )
    ]


def load_rows(bq: bigquery.Client, project: str, user_id: str, week: date) -> list[dict]:
    """The week and the baseline weeks before it. The person flag travels with the row so that
    `weekly_facts` never names a person."""
    return rounded_rows(
        bq,
        f"""
        select cast(booking_date as string) as booking_date, category_id, category_name,
               merchant_display, is_person, is_transfer, is_one_off, spend_net
        from `{project}.marts.transactions_enriched`
        where user_id = @user_id
          and booking_date between date_sub(@week_start, interval @weeks week)
                               and date_add(@week_start, interval 6 day)
        """,
        user_id=user_id,
        week_start=week,
        weeks=BASELINE_WEEKS,
    )


def is_regular(txn: dict) -> bool:
    return (
        not txn.get("is_transfer")
        and not txn.get("is_one_off")
        and txn["category_id"] not in NOT_SPENDING
        and to_float(txn["spend_net"]) > 0
    )


def verdict(spend: float, baseline: float) -> str:
    if spend < baseline * CHILL_BELOW:
        return CHILL
    if spend > baseline * OVER_ABOVE:
        return OVER
    return USUAL


def weekly_facts(txns: list[dict], week: date) -> dict | None:
    """Whole euros only, so every number the sentence may quote is in here as written. None when
    the user has fewer than MIN_BASELINE_WEEKS whole weeks of history before this one."""
    regular = [txn for txn in txns if is_regular(txn)]
    if not regular:
        return None
    week_end = week + timedelta(days=6)
    first_day = date.fromisoformat(min(txn["booking_date"][:10] for txn in txns))
    by_week: dict[date, float] = {}
    for txn in regular:
        monday = week_start(date.fromisoformat(txn["booking_date"][:10]))
        by_week[monday] = by_week.get(monday, 0.0) + to_float(txn["spend_net"])
    # a week counts once the history has started in it; a quiet week after that is a real 0
    baseline_weeks = [
        week - timedelta(days=7 * back)
        for back in range(1, BASELINE_WEEKS + 1)
        if week - timedelta(days=7 * back - 6) >= first_day
    ]
    if len(baseline_weeks) < MIN_BASELINE_WEEKS:
        return None
    this_week = [
        txn
        for txn in regular
        if week.isoformat() <= txn["booking_date"][:10] <= week_end.isoformat()
    ]
    spend = round(by_week.get(week, 0.0))
    baseline = round(median(by_week.get(monday, 0.0) for monday in baseline_weeks))
    return {
        "week_start": week.isoformat(),
        "week_end": week_end.isoformat(),
        "currency": "EUR",
        "spend": spend,
        "baseline": baseline,
        "baseline_weeks": len(baseline_weeks),
        "delta": spend - baseline,
        "verdict": verdict(spend, baseline),
        "top_category": _top_category(this_week),
        "largest": _largest(this_week),
    }


def _top_category(txns: list[dict]) -> dict | None:
    totals: dict[str, float] = {}
    for txn in txns:
        totals[txn["category_name"]] = totals.get(txn["category_name"], 0.0) + to_float(
            txn["spend_net"]
        )
    if not totals:
        return None
    name, total = max(totals.items(), key=lambda item: item[1])
    return {"name": name, "spend": round(total)}


def _largest(txns: list[dict]) -> dict | None:
    """The biggest single payment; none when it went to a person, who is never named to the model
    (a smaller merchant in its place would mislead)."""
    if not txns:
        return None
    biggest = max(txns, key=lambda txn: to_float(txn["spend_net"]))
    if biggest.get("is_person"):
        return None
    return {
        "merchant": biggest["merchant_display"],
        "amount": round(to_float(biggest["spend_net"])),
        "date": biggest["booking_date"][:10],
    }
