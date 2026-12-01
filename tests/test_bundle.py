"""The month bundle and the merchant check call the reads through their request types; a
signature change that misses a caller must fail here, not in the browser."""

import time
from datetime import date

from finance_tracker.app.store import Stores
from finance_tracker.app.store.core import QueryCache
from finance_tracker.app.store.snapshot import Snapshot

TXN = {
    "transaction_id": "t1",
    "account_id": "a1",
    "booking_date": "2026-09-10",
    "month": "2026-09-01",
    "amount": -12.5,
    "spend": 12.5,
    "spend_net": 12.5,
    "refund": 0.0,
    "income": 0.0,
    "category_id": "groceries",
    "category_source": "rule",
    "merchant_key": "LIDL",
    "merchant_display": "Lidl",
    "is_transfer": False,
    "is_internal_transfer": False,
    "status": "booked",
}


class _EmptyBQ:
    def query(self, sql, job_config=None):
        return self

    def result(self):
        return []


def _stores() -> Stores:
    stores = Stores(_EmptyBQ(), "p", QueryCache(ttl=60))
    stores.snapshots._snapshots["u1"] = Snapshot(loaded_at=time.monotonic(), txns=[dict(TXN)])
    return stores


def test_bundle_carries_the_months_transactions_and_analysis():
    bundle = _stores().bundle("u1", date(2026, 9, 1), date(2026, 9, 23))
    assert [row["transaction_id"] for row in bundle["transactions"]] == ["t1"]
    assert bundle["analysis"]["total"] == 12.5


def test_a_merchant_lookup_by_key_finds_its_rows():
    from finance_tracker.app.store.analysis import TransactionFilter

    rows = _stores().reads.transactions("u1", TransactionFilter(merchant_key="LIDL", limit=1))
    assert len(rows) == 1
