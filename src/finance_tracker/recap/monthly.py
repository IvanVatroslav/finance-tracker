"""Monthly recap facts from the marts (SPEC section 7): totals with the previous month and the
3-month average, categories with deltas, top and new merchants, recurring charges, anomalies,
people, balance with the broker beside it, and the uncategorized share with its biggest names."""

from __future__ import annotations

from datetime import date

from google.cloud import bigquery

from finance_tracker.recap.rows import rounded_rows

TOP_MERCHANTS = 10
TOP_UNCATEGORIZED = 8


def previous_month(today: date) -> date:
    first = today.replace(day=1)
    return (
        first.replace(year=first.year - 1, month=12)
        if first.month == 1
        else first.replace(month=first.month - 1)
    )


def users_for_month(bq: bigquery.Client, project: str, month: date) -> list[str]:
    return [
        row["user_id"]
        for row in rounded_rows(
            bq,
            f"select distinct user_id from `{project}.marts.monthly_summary` where month = @month",
            month=month,
        )
    ]


def build_aggregates(bq: bigquery.Client, project: str, user_id: str, month: date) -> dict:
    """Everything the prompt may quote, nothing else. Amounts in EUR, rounded to cents."""
    summary = rounded_rows(
        bq,
        f"""
        select month, income, outflow, net, savings_rate, txn_count, uncategorized_count,
               uncategorized_spend, uncategorized_share, outflow_prev_month, outflow_avg_3m,
               income_prev_month
        from `{project}.marts.monthly_summary` where user_id = @user_id and month = @month
        """,
        user_id=user_id,
        month=month,
    )
    if not summary:
        raise ValueError("no summary row")
    summary_row = summary[0]
    categories = rounded_rows(
        bq,
        f"""
        select category_id, category_name as name, total, txn_count, delta_vs_prev_month,
               delta_vs_3m_avg, avg_3m, share_of_month as share
        from `{project}.marts.monthly_category`
        where user_id = @user_id and month = @month and category_id not in ('income')
          and (total != 0 or coalesce(delta_vs_prev_month, 0) != 0)
        order by total desc
        """,
        user_id=user_id,
        month=month,
    )
    merchants = rounded_rows(
        bq,
        f"""
        select merchant_display as name, category_id, total, txn_count, is_new_this_month
        from `{project}.marts.monthly_merchant`
        where user_id = @user_id and month = @month and total > 0
        order by total desc limit @limit
        """,
        user_id=user_id,
        month=month,
        limit=TOP_MERCHANTS,
    )
    new_merchants = rounded_rows(
        bq,
        f"""
        select merchant_display as name, category_id, total, txn_count
        from `{project}.marts.monthly_merchant`
        where user_id = @user_id and month = @month and is_new_this_month and total >= 20
        order by total desc limit @limit
        """,
        user_id=user_id,
        month=month,
        limit=TOP_MERCHANTS,
    )
    recurring = rounded_rows(
        bq,
        f"""
        select r.merchant_display as name, r.category_id, r.expected_amount, r.months_present,
               mm.total as actual_this_month
        from `{project}.marts.recurring` r
        left join `{project}.marts.monthly_merchant` mm
          on mm.user_id = r.user_id and mm.merchant_key = r.merchant_key and mm.month = @month
        where r.user_id = @user_id and r.months_present >= 4
        order by r.expected_amount desc
        """,
        user_id=user_id,
        month=month,
    )
    anomalies = rounded_rows(
        bq,
        f"""
        select kind, booking_date as date, merchant_display as merchant, amount, category_name as category,
               reference_amount, reason
        from `{project}.marts.anomalies`
        where user_id = @user_id and month = @month
          -- persons are never named to the model; transfers and "other" are not spending news
          and category_id not in ('people', 'other', 'transfers', 'investments')
        order by amount desc
        """,
        user_id=user_id,
        month=month,
    )
    people = rounded_rows(
        bq,
        f"""
        select round(sum(spend), 2) as given, round(sum(refund) + sum(income), 2) as received,
               round(sum(spend_net) - sum(income), 2) as net, count(*) as txn_count
        from `{project}.marts.transactions_enriched`
        where user_id = @user_id and month = @month and category_id = 'people'
        """,
        user_id=user_id,
        month=month,
    )
    balance = rounded_rows(
        bq,
        f"""
        select balance_end, change_in_month
        from `{project}.marts.balance_history` where user_id = @user_id and month = @month
        """,
        user_id=user_id,
        month=month,
    )
    investments = rounded_rows(
        bq,
        f"""
        select total_value, currency, as_of
        from `{project}.raw.broker_positions`
        where user_id = @user_id and as_of < timestamp(date_add(@month, interval 1 month))
        order by as_of desc limit 1
        """,
        user_id=user_id,
        month=month,
    )
    uncategorized = rounded_rows(
        bq,
        f"""
        select merchant_display as name, sum(spend_net) as total, count(*) as txn_count
        from `{project}.marts.transactions_enriched`
        where user_id = @user_id and month = @month and category_id = 'other' and not is_transfer
          and spend_net > 0
        group by 1 order by total desc limit @limit
        """,
        user_id=user_id,
        month=month,
        limit=TOP_UNCATEGORIZED,
    )
    return {
        "month": month.isoformat()[:7],
        "currency": "EUR",
        "totals": {
            "income": summary_row["income"],
            "outflow": summary_row["outflow"],
            "net": summary_row["net"],
            "savings_rate": summary_row["savings_rate"],
            "txn_count": summary_row["txn_count"],
            "previous_month": {
                "income": summary_row["income_prev_month"],
                "outflow": summary_row["outflow_prev_month"],
            },
            "outflow_avg_3m": summary_row["outflow_avg_3m"],
        },
        "categories": categories,
        "top_merchants": merchants,
        "new_merchants": new_merchants,
        "recurring": recurring,
        "anomalies": [
            {**anomaly, "date": str(anomaly["date"]) if anomaly.get("date") else None}
            for anomaly in anomalies
        ],
        "people": people[0] if people and people[0]["txn_count"] else None,
        # money at month end: the accounts, how they moved, and the broker beside them
        "balance": _balance_block(balance, investments),
        "uncategorized": {
            "share": summary_row["uncategorized_share"],
            "spend": summary_row["uncategorized_spend"],
            "count": summary_row["uncategorized_count"],
            "top": uncategorized,
        },
    }


def _balance_block(balance: list[dict], investments: list[dict]) -> dict | None:
    """Bank balance at month end plus the broker value beside it (owner, 2026-09-22: net worth is
    bank + broker, with the parts still visible). A non-EUR broker account is left out until the
    FX rates land (BACKLOG investments 4)."""
    if not balance:
        return None
    block = {
        "end_of_month": balance[0]["balance_end"],
        "change": balance[0]["change_in_month"],
    }
    snapshot = investments[0] if investments else None
    if snapshot and snapshot["total_value"] is not None and snapshot["currency"] == "EUR":
        block["investments"] = round(float(snapshot["total_value"]), 2)
        block["net_worth"] = round(float(balance[0]["balance_end"]) + block["investments"], 2)
    return block
