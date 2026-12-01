"""The query cache must never hand one filter's rows to another (UX review 2, top 1)."""

from finance_tracker.app.store import Stores
from finance_tracker.app.store.core import QueryCache, param


class _Job:
    def __init__(self, rows):
        self._rows = rows

    def result(self):
        return self._rows


class _FakeBQ:
    """Answers with a row that echoes the SQL, so two texts give two results."""

    def __init__(self):
        self.calls = 0

    def query(self, sql, job_config=None):
        self.calls += 1
        return _Job([{"sql": sql}])


def test_cache_key_includes_sql_text():
    bq = _FakeBQ()
    q = Stores(bq, "p", QueryCache(ttl=60)).core
    params = [param("user_id", "STRING", "u1")]
    a = q.cached("txns", "select 1 where all", params)
    b = q.cached("txns", "select 1 where uncategorized", params)
    assert a != b
    assert bq.calls == 2
    # same text and params: served from the cache
    assert q.cached("txns", "select 1 where all", params) == a
    assert bq.calls == 2


def test_cache_key_includes_params():
    bq = _FakeBQ()
    q = Stores(bq, "p", QueryCache(ttl=60)).core
    q.cached("k", "select 1", [param("month", "DATE", "2026-08-01")])
    q.cached("k", "select 1", [param("month", "DATE", "2026-09-01")])
    assert bq.calls == 2


def test_stale_snapshot_is_served_and_refreshed_in_the_background(monkeypatch):
    import time

    from finance_tracker.app.store.snapshot import Snapshot

    # no real sleeps against a short TTL (a slow first import made that flaky): the first
    # snapshot is born stale, the reload is fresh, and the test waits for the refresh to land
    q = Stores(_FakeBQ(), "p", QueryCache(ttl=60), snapshot_ttl=60).snapshots
    loads = []

    def fake_load(user_id):
        loads.append(user_id)
        age = 120 if len(loads) == 1 else 0
        return Snapshot(loaded_at=time.monotonic() - age)

    monkeypatch.setattr(q, "_load", fake_load)
    first = q.snapshot("u1")
    assert loads == ["u1"]
    # expired: the old rows come back at once, a thread reloads
    assert q.snapshot("u1") is first
    deadline = time.monotonic() + 5
    while (len(loads) < 2 or "u1" in q._refreshing) and time.monotonic() < deadline:
        time.sleep(0.005)
    assert q.snapshot("u1") is not first
    assert len(loads) == 2


def test_concurrent_first_requests_load_the_snapshot_once(monkeypatch):
    import threading
    import time

    from finance_tracker.app.store.snapshot import Snapshot

    q = Stores(_FakeBQ(), "p", QueryCache(ttl=60)).snapshots
    loads = []
    release = threading.Event()

    def slow_load(user_id):
        loads.append(user_id)
        release.wait(5)
        return Snapshot(loaded_at=time.monotonic())

    monkeypatch.setattr(q, "_load", slow_load)
    got = []
    threads = [threading.Thread(target=lambda: got.append(q.snapshot("u1"))) for _ in range(8)]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + 5
    while not loads and time.monotonic() < deadline:
        time.sleep(0.005)
    time.sleep(0.05)  # let the other seven reach the load lock
    release.set()
    for thread in threads:
        thread.join(5)
    assert loads == ["u1"]
    assert len(got) == 8 and all(snapshot is got[0] for snapshot in got)
