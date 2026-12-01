"""The read endpoints are plain functions over the snapshot rows; these are their contract."""

from datetime import date

from finance_tracker.app.store.analysis import (
    AnalysisRequest,
    TransactionFilter,
    compute_analysis,
    compute_pace,
    filter_transactions,
    period_of,
)
from finance_tracker.app.store.monthly import apply_live_decisions


def txn(
    id_: str,
    day: str,
    amount: float,
    category: str = "groceries",
    *,
    merchant: str = "lidl",
    transfer: bool = False,
    refund: float = 0.0,
    income: float = 0.0,
    status: str = "booked",
    account: str = "a1",
) -> dict:
    spend = -amount if amount < 0 and not transfer else 0.0
    return {
        "transaction_id": id_,
        "account_id": account,
        "booking_date": day,
        "amount": amount,
        "status": status,
        "counterparty_name": merchant.upper(),
        "counterparty_name_norm": merchant.upper(),
        "merchant_key": merchant,
        "merchant_display": merchant.title(),
        "remittance_info": None,
        "category_id": category,
        "category_name": category,
        "category_source": "rule",
        "suggested_category_id": None,
        "is_transfer": transfer,
        "is_internal_transfer": False,
        "is_refund": refund > 0,
        "spend": spend,
        "refund": refund,
        "income": income,
        "spend_net": spend - refund,
        "month": day[:7] + "-01",
    }


ROWS = [
    txn("t1", "2026-09-20", -50),
    txn("t2", "2026-09-10", -30, "dining", merchant="glovo"),
    txn("t3", "2026-09-05", 2000, "income", merchant="employer", income=2000),
    txn("t4", "2026-09-02", -10, "other", merchant="prt"),
    txn("t5", "2026-09-21", -5, status="pending"),
    txn("t6", "2026-08-15", -40),
    txn("t7", "2026-08-25", -60, "dining", merchant="glovo"),
    txn("t8", "2026-08-03", -500, "transfers", merchant="own", transfer=True),
]


def test_pace_counts_to_date_and_same_span_last_month():
    p = compute_pace(ROWS, date(2026, 9, 1), date(2026, 9, 21))
    assert p["to_date"] == 95  # 50 + 30 + 10 + 5 (pending counts, it is spend)
    assert p["prev_same_span"] == 40  # only t6 falls before the 21st of August
    assert p["prev_full"] == 100
    assert p["uncategorized_count"] == 1 and p["uncategorized_spend"] == 10
    assert p["pending_count"] == 1
    assert p["day"] == 21 and p["days_in_month"] == 30


def test_pace_past_month_uses_the_whole_month():
    p = compute_pace(ROWS, date(2026, 8, 1), date(2026, 9, 21))
    assert p["to_date"] == 100 and p["day"] == 31 and p["projected"] == 100


def test_analysis_totals_do_not_depend_on_grouping():
    kw = {"date_from": date(2026, 9, 1), "date_to": date(2026, 9, 21), "granularity": "day"}
    by_cat = compute_analysis(ROWS, AnalysisRequest(group_by="category", **kw))
    by_merchant = compute_analysis(ROWS, AnalysisRequest(group_by="merchant", **kw))
    assert by_cat["total"] == by_merchant["total"] == 95
    assert by_cat["prev_total"] == by_merchant["prev_total"]  # same previous span either way
    assert by_cat["income_total"] == 2000
    top = by_cat["groups"][0]
    assert top["key"] == "groceries" and top["total"] == 55 and top["rank"] == 1
    assert abs(sum(g["share"] for g in by_cat["groups"] if g["share"]) - 1) < 1e-9
    assert by_cat["period_totals"][0]["period"] == "2026-09-02"


def test_analysis_previous_span_and_weeks():
    a = compute_analysis(
        ROWS, AnalysisRequest(date(2026, 8, 1), date(2026, 8, 31), granularity="week")
    )
    assert a["total"] == 100 and a["prev_total"] == 0
    assert a["prev_from"] == "2026-07-01" and a["prev_to"] == "2026-07-31"
    assert {p["period"] for p in a["periods"]} == {"2026-08-10", "2026-08-24"}
    assert period_of("2026-09-21", "week") == "2026-09-21"  # a Monday
    assert period_of("2026-09-21", "month") == "2026-09-01"


def test_analysis_running_month_compares_same_days():
    a = compute_analysis(
        ROWS, AnalysisRequest(date(2026, 9, 1), date(2026, 9, 30)), today=date(2026, 9, 22)
    )
    assert a["prev_from"] == "2026-08-01" and a["prev_to"] == "2026-08-22"
    # a closed month keeps the whole previous month; a 31st clamps to the shorter month
    b = compute_analysis(
        ROWS, AnalysisRequest(date(2026, 9, 1), date(2026, 9, 30)), today=date(2026, 10, 3)
    )
    assert b["prev_to"] == "2026-08-31"
    c = compute_analysis(
        ROWS, AnalysisRequest(date(2026, 3, 1), date(2026, 3, 31)), today=date(2026, 3, 31)
    )
    assert c["prev_to"] == "2026-02-28"


def test_filter_transactions():
    def ids(**filters):
        return [
            r["transaction_id"] for r in filter_transactions(ROWS, TransactionFilter(**filters))
        ]

    assert ids(month=date(2026, 9, 1)) == ["t1", "t2", "t3", "t4", "t5"]
    assert ids(uncategorized=True) == ["t4"]
    assert ids(merchant_key="glovo") == ["t2", "t7"]
    assert ids(search="GLO") == ["t2", "t7"]
    assert len(ids(limit=2, offset=1)) == 2


def test_live_decisions_precedence():
    rows = [txn("a", "2026-09-01", -1, merchant="m"), txn("b", "2026-09-01", -1, merchant="m")]
    rows[1]["is_internal_transfer"] = True
    apply_live_decisions(rows, {"a": "dining"}, {"m": "shopping"})
    assert rows[0]["category_id"] == "dining" and rows[0]["category_source"] == "override"
    assert rows[1]["category_id"] == "groceries"  # manual never touches an internal transfer
    rows2 = [txn("c", "2026-09-01", -1, merchant="m")]
    apply_live_decisions(rows2, {}, {"m": "shopping"})
    assert rows2[0]["category_source"] == "manual"


def test_monthly_aggregates_follow_a_live_category_change():
    from finance_tracker.app.store.monthly import compute_monthly, patch_summary

    rows = [
        txn("a", "2026-09-02", -250, "fuel", merchant="prt"),
        txn("b", "2026-09-08", -46, "fuel", merchant="tifon"),
        txn("c", "2026-08-10", -30, "fuel", merchant="tifon"),
    ]
    cats, merchants = compute_monthly(rows, {"fuel": "Gorivo"})
    sept = {r["category_id"]: r for r in cats if r["month"] == "2026-09-01"}
    assert (
        sept["fuel"]["total"] == 296
        and sept["fuel"]["delta_vs_prev_month"] == 266
        and sept["fuel"]["avg_3m"] == 30
    )
    # the owner moves PRT to repairs: fuel drops, repairs appears, merchant keeps its own category
    apply_live_decisions(rows, {"a": "repairs"}, {})
    cats, merchants = compute_monthly(rows, {})
    sept = {r["category_id"]: r for r in cats if r["month"] == "2026-09-01"}
    assert sept["fuel"]["total"] == 46 and sept["repairs"]["total"] == 250
    aug = {r["category_id"]: r for r in cats if r["month"] == "2026-08-01"}
    assert aug["repairs"]["total"] == 0  # spine: the zero month exists so deltas are right
    m = {r["merchant_key"]: r for r in merchants if r["month"] == "2026-09-01"}
    assert (
        m["prt"]["category_id"] == "repairs"
        and m["prt"]["rank_in_month"] == 1
        and m["prt"]["is_new_this_month"]
    )
    summary = [{"month": "2026-09-01", "uncategorized_count": 9, "uncategorized_spend": 9.0}]
    rows.append(txn("d", "2026-09-09", -5, "other", merchant="x"))
    patch_summary(summary, rows)
    assert summary[0]["uncategorized_count"] == 1 and summary[0]["uncategorized_spend"] == 5


def test_analysis_whole_month_compares_with_the_calendar_month_before():
    a = compute_analysis(
        ROWS, AnalysisRequest(date(2026, 9, 1), date(2026, 9, 30), granularity="day")
    )
    assert (a["prev_from"], a["prev_to"]) == ("2026-08-01", "2026-08-31")
    q = compute_analysis(
        ROWS, AnalysisRequest(date(2026, 7, 1), date(2026, 9, 30), granularity="month")
    )
    assert (q["prev_from"], q["prev_to"]) == ("2026-04-01", "2026-06-30")
    # a partial span still shifts by its own length
    b = compute_analysis(
        ROWS, AnalysisRequest(date(2026, 9, 1), date(2026, 9, 21), granularity="day")
    )
    assert (b["prev_from"], b["prev_to"]) == ("2026-08-11", "2026-08-31")


def test_signals_price_change_new_merchant_big_day_duplicate():
    from finance_tracker.app.store.signals import compute_signals

    today = date(2026, 9, 21)
    rows = [
        txn("s1", "2026-09-14", -12.99, "subscriptions", merchant="spotify"),  # was 6.99
        txn("n1", "2026-09-10", -180, "shopping", merchant="ikea"),  # first ever, 180
        txn("n2", "2026-09-10", -8, "dining", merchant="newcafe"),  # first ever but small
        txn("d1", "2026-09-05", -30, "dining", merchant="glovo"),
        txn("d2", "2026-09-06", -30, "dining", merchant="glovo"),  # same amount next day, above 20
        txn("b1", "2026-09-02", -400, "shopping", merchant="lidl"),  # big day
    ] + [txn(f"o{i}", f"2026-08-{i:02d}", -20, "groceries", merchant="lidl") for i in range(1, 29)]
    recurring = [{"merchant_key": "spotify", "expected_amount": 6.99, "months_present": 4}]
    kinds = {
        (s["kind"], s.get("merchant_key") or s["booking_date"])
        for s in compute_signals(rows, recurring, today)
    }
    assert ("price_change", "spotify") in kinds
    assert ("new_merchant", "ikea") in kinds and ("new_merchant", "newcafe") not in kinds
    assert ("duplicate", "glovo") in kinds
    assert ("big_day", "2026-09-02") in kinds
