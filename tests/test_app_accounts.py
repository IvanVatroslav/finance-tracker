"""Renaming and hiding an account: the write is scoped to the caller, and a miss is a miss."""

import time

from finance_tracker.app.store import Stores
from finance_tracker.app.store.core import QueryCache
from finance_tracker.app.store.snapshot import Snapshot


class _Job:
    def __init__(self, affected):
        self.num_dml_affected_rows = affected

    def result(self):
        return []


class _FakeBQ:
    def __init__(self, affected=1):
        self.affected = affected
        self.sql = ""
        self.params = {}

    def query(self, sql, job_config=None):
        self.sql = sql
        self.params = {p.name: p.value for p in (job_config.query_parameters if job_config else [])}
        return _Job(self.affected)


def _stores(bq):
    q = Stores(bq, "p", QueryCache(ttl=60))
    q.snapshots._snapshots["u1"] = Snapshot(loaded_at=time.monotonic())
    return q


def test_set_account_updates_only_the_callers_own_row():
    bq = _FakeBQ(affected=1)
    q = _stores(bq)
    assert q.accounts.set_account("u1", "pbz-0315", "Žiro", True) is True
    assert "where user_id = @user_id and account_id = @account_id" in bq.sql
    assert bq.params == {
        "user_id": "u1",
        "account_id": "pbz-0315",
        "nickname": "Žiro",
        "hidden": True,
    }
    # the balance changes with it, so the cached snapshot must go
    assert "u1" not in q.snapshots._snapshots


def test_set_account_of_another_user_changes_nothing():
    bq = _FakeBQ(affected=0)
    q = _stores(bq)
    assert q.accounts.set_account("u1", "someone-else", None, False) is False
    assert "u1" in q.snapshots._snapshots


def test_a_hidden_account_is_left_out_of_the_balances():
    sql = Stores(_FakeBQ(), "p", QueryCache(ttl=60)).snapshots._snapshot_sql()["balances"]
    assert "not coalesce(a.hidden, false)" in sql


def test_a_new_consent_state_purges_the_expired_ones(monkeypatch):
    from datetime import UTC, datetime, timedelta

    from finance_tracker.app.routes import accounts

    now = datetime(2026, 9, 23, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(
        accounts,
        "_pending_states",
        {
            "old": (now - timedelta(seconds=1), "u1"),
            "live": (now + timedelta(minutes=5), "u2"),
        },
    )
    accounts._remember_state("new", "u3", now)
    assert accounts._pending_states == {
        "live": (now + timedelta(minutes=5), "u2"),
        "new": (now + accounts.STATE_TTL, "u3"),
    }


def test_the_consent_return_address_is_configured_never_guessed(monkeypatch):
    import pytest

    from finance_tracker.settings import Settings

    monkeypatch.setenv("CONSENT_REDIRECT_URL", "https://app.example/callback")
    assert Settings("p", "r", "b").consent_redirect_url == "https://app.example/callback"
    monkeypatch.delenv("CONSENT_REDIRECT_URL")
    with pytest.raises(RuntimeError, match="CONSENT_REDIRECT_URL is required"):
        _ = Settings("p", "r", "b").consent_redirect_url


def test_the_query_cache_drops_the_soonest_expiring_entry_when_full():
    clock = iter([0.0, 1.0, 2.0, 3.0]).__next__
    cache = QueryCache(ttl=10, max_entries=2, clock=clock)
    for key in ("a", "b", "c"):
        cache.get_or_set(key, lambda key=key: key.upper())
    assert len(cache) == 2
    assert cache.get_or_set("a", lambda: "recomputed") == "recomputed"
