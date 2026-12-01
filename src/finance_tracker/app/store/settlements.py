"""Keks settlements: credits linked to the bill they paid back."""

from __future__ import annotations

from datetime import date

from finance_tracker.amounts import to_float
from finance_tracker.app.store.core import Store, param
from finance_tracker.app.store.snapshot import SnapshotCache
from finance_tracker.settlements import apply_settlements, is_keks_credit
from finance_tracker.settlements import suggestions as settlement_suggestions


class Settlements:
    def __init__(self, store: Store, snapshots: SnapshotCache):
        self._store = store
        self._snapshots = snapshots

    def settlements(self, user_id: str, today: date) -> list[dict]:
        snapshot = self._snapshots.snapshot(user_id)
        return settlement_suggestions(snapshot.txns, snapshot.settlements, today)

    def settle(self, user_id: str, bill_id: str | None, credit_ids: list[str]) -> bool:
        """Link Keks credits to the bill they paid back, or (bill_id None) mark them as not for a
        bill. False when a credit or the bill is not the caller's."""
        snapshot = self._snapshots.snapshot(user_id)
        by_id = {txn["transaction_id"]: txn for txn in snapshot.txns}
        # a credit linked before already carries the bill's merchant, so it counts as one too
        linked = {link["credit_transaction_id"] for link in snapshot.settlements}
        if not credit_ids or not all(
            credit_id in by_id and (is_keks_credit(by_id[credit_id]) or credit_id in linked)
            for credit_id in credit_ids
        ):
            return False
        if bill_id is not None and (
            bill_id not in by_id or to_float(by_id[bill_id]["amount"]) >= 0
        ):
            return False
        from google.cloud import bigquery

        self._store.run(
            f"""insert into `{self._store.project}.core.settlement_links`
                (user_id, credit_transaction_id, bill_transaction_id, decided_at)
                select @user_id, credit, @bill, current_timestamp() from unnest(@credits) credit""",
            [
                param("user_id", "STRING", user_id),
                param("bill", "STRING", bill_id),
                bigquery.ArrayQueryParameter("credits", "STRING", credit_ids),
            ],
        )
        # a changed mind ("Glovo was mine after all") cannot be patched back in place: the rows
        # already carry the bill's merchant, so the snapshot is read again with the latest links
        if set(credit_ids) & linked:
            self._snapshots.invalidate(user_id)
            return True
        links = [
            {"credit_transaction_id": credit_id, "bill_transaction_id": bill_id}
            for credit_id in credit_ids
        ]
        with self._snapshots.lock:
            snapshot.settlements.extend(links)
            apply_settlements(snapshot.txns, links)
        self._snapshots.derive(snapshot, user_id)
        return True
