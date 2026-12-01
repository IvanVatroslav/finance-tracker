"""Category decisions: one transaction, one merchant, a one-off mark, and their undo. Each write
is patched into the snapshot so the tap shows at once."""

from __future__ import annotations

from finance_tracker.amounts import to_float
from finance_tracker.app.store.core import Store, param
from finance_tracker.app.store.monthly import apply_live_decisions, apply_one_offs
from finance_tracker.app.store.snapshot import SnapshotCache


class Overrides:
    def __init__(self, store: Store, snapshots: SnapshotCache):
        self._store = store
        self._snapshots = snapshots

    def set_override(
        self, user_id: str, transaction_id: str, category_id: str, note: str | None
    ) -> None:
        self._store.run(
            f"""
            insert into `{self._store.project}.core.category_overrides` (transaction_id, category_id, note, set_at)
            values (@transaction_id, @category_id, @note, current_timestamp())
            """,
            [
                param("transaction_id", "STRING", transaction_id),
                param("category_id", "STRING", category_id),
                param("note", "STRING", note),
            ],
        )
        self._store.cache.clear()
        snapshot = self._snapshots.peek(user_id)
        if snapshot:
            apply_live_decisions(snapshot.txns, {transaction_id: category_id}, {})
            self._snapshots.derive(snapshot, user_id)

    def set_one_off(self, user_id: str, transaction_id: str, is_one_off: bool) -> bool:
        """Mark or unmark a spend as one-off. False when it is not the caller's spending."""
        snapshot = self._snapshots.snapshot(user_id)
        row = next((txn for txn in snapshot.txns if txn["transaction_id"] == transaction_id), None)
        if row is None or to_float(row["amount"]) >= 0 or row.get("is_transfer"):
            return False
        self._store.run(
            f"""insert into `{self._store.project}.core.one_off_marks` (user_id, transaction_id, is_one_off, set_at)
                values (@user_id, @transaction_id, @is_one_off, current_timestamp())""",
            [
                param("user_id", "STRING", user_id),
                param("transaction_id", "STRING", transaction_id),
                param("is_one_off", "BOOL", is_one_off),
            ],
        )
        self._store.cache.clear()
        with self._snapshots.lock:
            apply_one_offs(snapshot.txns, {transaction_id: is_one_off})
        self._snapshots.derive(snapshot, user_id)
        return True

    def set_merchant_category(self, user_id: str, merchant_key: str, category_id: str) -> None:
        """'Apply to all from this merchant': a manual row in core.merchants. Keeps the display
        name the model or a rule already gave the merchant."""
        self._store.run(
            f"""
            insert into `{self._store.project}.core.merchants`
                (merchant_key, display_name, category_id, source, confidence, classified_at, model, prompt_version)
            select @merchant_key,
                   (select display_name from `{self._store.project}.core.merchants`
                    where merchant_key = @merchant_key and display_name is not null
                    order by classified_at desc limit 1),
                   @category_id, 'manual', 1.0, current_timestamp(), null, null
            """,
            [
                param("merchant_key", "STRING", merchant_key),
                param("category_id", "STRING", category_id),
            ],
        )
        self._store.cache.clear()
        snapshot = self._snapshots.peek(user_id)
        if snapshot:
            for txn in snapshot.txns:
                if (
                    txn.get("merchant_key") == merchant_key
                    and not txn.get("is_internal_transfer")
                    and txn["category_source"] != "override"
                ):
                    txn["category_id"], txn["category_source"] = category_id, "manual"
                    txn["suggested_category_id"] = None
            self._snapshots.derive(snapshot, user_id)

    def clear_override(self, user_id: str, transaction_id: str) -> None:
        """Undo: the transaction falls back to its rule or model category."""
        self._store.run(
            f"delete from `{self._store.project}.core.category_overrides` where transaction_id = @transaction_id",
            [param("transaction_id", "STRING", transaction_id)],
        )
        self._snapshots.invalidate(user_id)

    def clear_merchant_category(self, user_id: str, merchant_key: str) -> None:
        """Undo of 'apply to all from this merchant': drops the manual rows only."""
        self._store.run(
            f"delete from `{self._store.project}.core.merchants` where merchant_key = @merchant_key and source = 'manual'",
            [param("merchant_key", "STRING", merchant_key)],
        )
        self._snapshots.invalidate(user_id)
