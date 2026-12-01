"""Savings goals: progress from the baseline, the monthly amount still needed, the pace verdict,
and writes that only ever touch the caller's own goal."""

import time
from datetime import date

from finance_tracker.app.store import Stores
from finance_tracker.app.store.core import QueryCache
from finance_tracker.app.store.snapshot import Snapshot
from finance_tracker.goals import goal_status, savings_pace

TODAY = date(2026, 9, 22)
SUMMARY = [
    {"month": "2026-09-01", "net": -900.0},  # the running month never counts
    {"month": "2026-08-01", "net": 300.0},
    {"month": "2026-07-01", "net": 500.0},
    {"month": "2026-06-01", "net": 430.0},
    {"month": "2026-05-01", "net": 5000.0},  # older than three full months
]


def _goal(target=5000.0, deadline="2027-06-30", bank=16000.0, broker=6000.0) -> dict:
    return {
        "goal_id": "g1",
        "name": "Auto",
        "target_amount": target,
        "deadline": deadline,
        "baseline_bank": bank,
        "baseline_broker": broker,
        "created_at": "2026-09-22T08:00:00+00:00",
    }


def test_pace_is_the_last_three_full_months():
    assert savings_pace(SUMMARY, TODAY) == 410.0
    assert savings_pace(SUMMARY[:1], TODAY) is None


def test_progress_counts_from_the_baseline_not_from_zero():
    got = goal_status(_goal(), 23000.0, 410.0, TODAY)
    assert got["baseline"] == 22000.0
    assert got["saved"] == 1000.0
    assert got["remaining"] == 4000.0
    assert got["progress"] == 0.2
    # 281 days is 9.23 months: 4000 / 9.23
    assert 430 < got["needed_per_month"] < 435
    assert got["on_track"] is False and not got["done"] and not got["overdue"]


def test_a_pace_above_the_need_is_on_track():
    got = goal_status(_goal(target=2000.0), 22000.0, 410.0, TODAY)
    assert got["saved"] == 0.0
    assert got["needed_per_month"] < 410
    assert got["on_track"] is True


def test_net_worth_below_the_baseline_shows_a_loss_and_an_empty_bar():
    got = goal_status(_goal(), 21500.0, 410.0, TODAY)
    assert got["saved"] == -500.0
    assert got["remaining"] == 5500.0
    assert got["progress"] == 0.0


def test_the_last_month_asks_for_everything_left():
    got = goal_status(_goal(deadline="2026-09-30"), 22000.0, 410.0, TODAY)
    assert got["needed_per_month"] == 5000.0


def test_reached_and_overdue():
    done = goal_status(_goal(deadline="2026-01-31"), 27500.0, None, TODAY)
    assert done["done"] and not done["overdue"] and done["on_track"] is True
    assert done["needed_per_month"] is None and done["progress"] == 1.0
    late = goal_status(_goal(deadline="2026-08-31"), 23000.0, 410.0, TODAY)
    assert late["overdue"] and late["on_track"] is False and late["needed_per_month"] is None


def test_unknown_net_worth_or_pace_is_not_a_verdict():
    assert goal_status(_goal(), None, 410.0, TODAY)["on_track"] is None
    assert goal_status(_goal(), 23000.0, None, TODAY)["on_track"] is None


def test_no_broker_at_the_start_counts_as_zero():
    got = goal_status(_goal(broker=None), 16500.0, 410.0, TODAY)
    assert got["baseline"] == 16000.0 and got["saved"] == 500.0


class _Job:
    def __init__(self, affected, rows=()):
        self.num_dml_affected_rows = affected
        self._rows = list(rows)

    def result(self):
        return self._rows


class _FakeBQ:
    def __init__(self, affected=1):
        self.affected = affected
        self.calls: list[tuple[str, dict]] = []

    def query(self, sql, job_config=None):
        params = {p.name: p.value for p in (job_config.query_parameters if job_config else [])}
        self.calls.append((sql, params))
        return _Job(self.affected)


def _stores(bq) -> Stores:
    q = Stores(bq, "p", QueryCache(ttl=60))
    q.snapshots._snapshots["u1"] = Snapshot(
        loaded_at=time.monotonic(),
        balances=[
            {"account_id": "a1", "amount": 16000.0, "currency": "EUR", "as_of": "2026-09-22"}
        ],
        broker=[{"as_of": "2026-09-22", "currency": "EUR", "total_value": 6000.0}],
        goals=[_goal()],
    )
    return q


def test_net_worth_is_bank_plus_broker_in_euros():
    q = _stores(_FakeBQ())
    assert q.goals.net_worth("u1") == {"total": 22000.0, "bank": 16000.0, "broker": 6000.0}
    q.snapshots._snapshots["u1"].broker = [
        {"as_of": "2026-09-22", "currency": "USD", "total_value": 9.0}
    ]
    assert q.goals.net_worth("u1")["broker"] is None


def test_a_new_goal_starts_from_todays_bank_and_broker():
    bq = _FakeBQ()
    q = _stores(bq)
    assert q.goals.add_goal("u1", "Auto", 5000.0, date(2027, 6, 30))
    sql, params = bq.calls[0]
    assert "insert into `p.core.savings_goals`" in sql
    assert params["user_id"] == "u1"
    assert float(params["bank"]) == 16000.0 and float(params["broker"]) == 6000.0
    # the snapshot's goals were re-read for the caller only
    assert "where user_id = @user_id" in bq.calls[1][0] and bq.calls[1][1] == {"user_id": "u1"}


def test_no_goal_without_a_bank_balance():
    bq = _FakeBQ()
    q = _stores(bq)
    q.snapshots._snapshots["u1"].balances = []
    assert q.goals.add_goal("u1", "Auto", 5000.0, date(2027, 6, 30)) is None
    assert bq.calls == []


def test_update_and_delete_are_scoped_to_the_caller():
    bq = _FakeBQ(affected=1)
    q = _stores(bq)
    assert q.goals.update_goal("u1", "g1", "Auto", 6000.0, date(2027, 6, 30)) is True
    sql, params = bq.calls[0]
    assert "where user_id = @user_id and goal_id = @goal_id" in sql
    assert "baseline" not in sql.split("where")[0]  # the starting point never moves
    assert params["user_id"] == "u1" and params["goal_id"] == "g1"
    assert q.goals.delete_goal("u1", "g1") is True
    assert "where user_id = @user_id and goal_id = @goal_id" in bq.calls[2][0]


def test_someone_elses_goal_is_a_miss():
    bq = _FakeBQ(affected=0)
    q = _stores(bq)
    assert q.goals.update_goal("u1", "other", "x", 1.0, date(2027, 1, 31)) is False
    assert q.goals.delete_goal("u1", "other") is False
    assert len(bq.calls) == 2  # no reload after a miss
