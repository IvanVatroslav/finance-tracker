"""One definition of the month's spending on every screen (UX review 7, top 2): the category rows
add up to Pregled's headline (a Keks refund with no bill of its own is a negative row, shown as
"Povrati"), Analiza's total is the same number, and every change compares with the same days of
the month before, one-offs left out, as the headline does."""

from datetime import date

import pytest

from finance_tracker.app.store.analysis import (
    AnalysisRequest,
    compute_analysis,
    compute_pace,
    with_changes,
)
from finance_tracker.app.store.monthly import apply_one_offs, compute_monthly
from tests.test_app_snapshot import txn

TODAY = date(2026, 9, 24)
SEPTEMBER = date(2026, 9, 1)


def _rows() -> list[dict]:
    rows = [
        txn("lidl9", "2026-09-03", -100.0, "groceries", merchant="lidl"),
        txn("car", "2026-09-10", -900.0, "transport", merchant="auto_kuca"),
        txn("own", "2026-09-05", -500.0, "transfers", merchant="own", transfer=True),
        txn("pay", "2026-09-05", 2000.0, "income", merchant="employer", income=2000.0),
        txn("dinner", "2026-09-21", -96.0, "dining", merchant="panorama"),
        txn("glovo", "2026-09-22", -14.5, "dining", merchant="glovo"),
        txn("keks1", "2026-09-22", 32.0, "people", merchant="keks_person", refund=32.0),
        txn("keks2", "2026-09-22", 32.0, "people", merchant="keks_person", refund=32.0),
        txn("lidl8", "2026-08-10", -80.0, "groceries", merchant="lidl"),
        txn("glovo8", "2026-08-20", -50.0, "dining", merchant="glovo"),
        txn("late8", "2026-08-28", -40.0, "dining", merchant="glovo"),
    ]
    apply_one_offs(rows, {"car": True})
    return rows


def _september_categories(rows: list[dict]) -> list[dict]:
    categories, _ = compute_monthly(rows)
    september = [row for row in categories if row["month"] == SEPTEMBER.isoformat()]
    return with_changes(september, rows, SEPTEMBER, TODAY)


def _analysis(rows: list[dict], group_by: str) -> dict:
    request = AnalysisRequest(date_from=SEPTEMBER, date_to=date(2026, 9, 30), group_by=group_by)
    return compute_analysis(rows, request, TODAY)


def test_category_rows_and_the_refund_row_sum_to_the_headline():
    rows = _rows()
    headline = compute_pace(rows, SEPTEMBER, TODAY)["to_date"]
    categories = _september_categories(rows)
    spending = sum(row["total"] for row in categories if row["total"] > 0)
    refunds = sum(row["total"] for row in categories if row["total"] < 0)
    assert headline == 1046.5
    assert refunds == -64.0
    assert spending + refunds == headline


@pytest.mark.parametrize("group_by", ["category", "merchant", "account"])
def test_analysis_total_and_its_groups_are_the_headline(group_by):
    rows = _rows()
    analysis = _analysis(rows, group_by)
    assert analysis["total"] == compute_pace(rows, SEPTEMBER, TODAY)["to_date"]
    assert sum(group["total"] for group in analysis["groups"]) == pytest.approx(analysis["total"])
    assert sum(group["share"] for group in analysis["groups"]) == pytest.approx(1.0)


def test_every_change_compares_with_the_same_days_of_last_month_without_one_offs():
    rows = _rows()
    pace = compute_pace(rows, SEPTEMBER, TODAY)
    categories = {row["category_id"]: row for row in _september_categories(rows)}
    groups = {group["key"]: group for group in _analysis(rows, "category")["groups"]}
    # dining: 110,50 against 1.-24.8. (50; the 28th is after the cutoff), not the 3-month average
    assert categories["dining"]["change"] == 60.5
    assert categories["groceries"]["change"] == 20.0
    # the car is a one-off and transport had no spending last month: no change to show
    assert categories["transport"]["change"] is None
    for category_id, row in categories.items():
        assert groups[category_id]["change"] == row["change"]
    headline_change = pace["to_date"] - pace["one_off"] - pace["prev_same_span"]
    assert _analysis(rows, "category")["change"] == pytest.approx(headline_change)


@pytest.mark.parametrize("today", [date(2026, 9, 1), TODAY, date(2026, 9, 30), date(2026, 10, 2)])
def test_analysis_and_pregled_compare_with_the_same_days(today):
    rows = _rows()
    request = AnalysisRequest(date_from=SEPTEMBER, date_to=date(2026, 9, 30))
    analysis = compute_analysis(rows, request, today)
    pace = compute_pace(rows, SEPTEMBER, today)
    assert (analysis["prev_from"], analysis["prev_to"]) == (pace["prev_from"], pace["prev_to"])
