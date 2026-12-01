"""A one-off (the owner's car, 2026-09-23) counts in the totals, never in averages and comparisons."""

from datetime import date

from finance_tracker.app.store.analysis import compute_pace
from finance_tracker.app.store.monthly import apply_one_offs, compute_monthly, patch_summary
from finance_tracker.goals import savings_pace
from tests.test_app_snapshot import txn


def _rows() -> list[dict]:
    return [
        txn("car", "2024-07-18", -15300.0, "transport", merchant="doluno"),
        txn("bus", "2024-07-02", -50.0, "transport", merchant="zet"),
        txn("bus6", "2024-06-02", -40.0, "transport", merchant="zet"),
        txn("pay", "2024-07-10", 2000.0, "income", income=2000.0),
    ]


def test_a_mark_only_sticks_to_spending():
    rows = _rows()
    apply_one_offs(rows, {"car": True, "pay": True})
    assert [r["transaction_id"] for r in rows if r.get("is_one_off")] == ["car"]


def test_category_total_keeps_the_car_but_the_delta_does_not():
    rows = _rows()
    apply_one_offs(rows, {"car": True})
    cats, _ = compute_monthly(rows)
    july = next(r for r in cats if r["month"] == "2024-07-01" and r["category_id"] == "transport")
    assert july["total"] == 15350.0
    assert july["delta_vs_prev_month"] == 10.0


def test_pace_counts_the_car_in_to_date_only():
    rows = _rows()
    apply_one_offs(rows, {"car": True})
    july = compute_pace(rows, date(2024, 7, 1), date(2024, 9, 1))
    assert (july["to_date"], july["one_off"]) == (15350.0, 15300.0)
    august = compute_pace(rows, date(2024, 8, 1), date(2024, 9, 1))
    assert august["prev_full"] == 50.0


def test_summary_and_goal_pace_leave_the_car_out():
    rows = _rows()
    apply_one_offs(rows, {"car": True})
    summary = [
        {"month": "2024-07-01", "income": 2000.0, "outflow": 15350.0, "net": -13350.0},
        {"month": "2024-06-01", "income": 2000.0, "outflow": 40.0, "net": 1960.0},
    ]
    patch_summary(summary, rows)
    july = summary[0]
    assert (july["one_off"], july["net_regular"], july["outflow_prev_month"]) == (
        15300.0,
        1950.0,
        40.0,
    )
    assert savings_pace(summary, date(2024, 8, 5)) == 1955.0
