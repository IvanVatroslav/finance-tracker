"""Manual entries: cash or anything the bank never sees, written to raw and shown at once."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from finance_tracker.app.store.categories import Categories
from finance_tracker.app.store.core import Store, param
from finance_tracker.app.store.overrides import Overrides
from finance_tracker.app.store.snapshot import SnapshotCache

MANUAL_ACCOUNT = "manual"


@dataclass(frozen=True)
class ManualEntry:
    """One hand-entered transaction; amount is signed, negative = spend."""

    booking_date: date
    amount: float
    name: str
    note: str | None
    category_id: str | None


def manual_transaction_id(ref: str) -> str:
    """The same id staging.transactions derives: sha256(provider|account_id|entry_reference)."""
    return hashlib.sha256(f"manual|{MANUAL_ACCOUNT}|{ref}".encode()).hexdigest()


def manual_row(ref: str, entry: ManualEntry, *, is_transfer: bool = False) -> dict:
    """A transaction row shaped like the mart, for the snapshot until the transform runs."""
    booking_date, amount, name = entry.booking_date, entry.amount, entry.name
    category_id = entry.category_id
    spend = -amount if amount < 0 and not is_transfer else 0.0
    income = amount if amount > 0 and not is_transfer else 0.0
    return {
        "transaction_id": manual_transaction_id(ref),
        "account_id": MANUAL_ACCOUNT,
        "booking_date": booking_date.isoformat(),
        "amount": amount,
        "currency": "EUR",
        "status": "booked",
        "counterparty_name": name,
        "counterparty_name_norm": name.upper(),
        "merchant_key": name.upper(),
        "merchant_display": name,
        "remittance_info": entry.note,
        "category_id": category_id or "other",
        "category_name": None,
        "category_source": "override" if category_id else "none",
        "suggested_category_id": None,
        "merchant_confidence": None,
        "is_transfer": is_transfer,
        "is_internal_transfer": False,
        "is_refund": False,
        "spend": spend,
        "refund": 0.0,
        "income": income,
        "spend_net": spend,
        "month": booking_date.replace(day=1).isoformat(),
    }


class ManualEntries:
    def __init__(
        self, store: Store, snapshots: SnapshotCache, categories: Categories, overrides: Overrides
    ):
        self._store = store
        self._snapshots = snapshots
        self._categories = categories
        self._overrides = overrides

    def add_manual_transaction(self, user_id: str, entry: ManualEntry) -> dict:
        """Cash or anything the bank never sees. Lands in raw.manual_transactions (staging unions
        it in on the next transform), the category as an override, and the snapshot right away."""
        ref = uuid.uuid4().hex
        category_id = entry.category_id
        self._store.run(
            f"""
            insert into `{self._store.project}.raw.manual_transactions`
                (user_id, transaction_ref, booking_date, amount, currency, counterparty_name, remittance_info, created_at)
            values (@user_id, @ref, @booking_date, @amount, 'EUR', @name, @note, current_timestamp())
            """,
            [
                param("user_id", "STRING", user_id),
                param("ref", "STRING", ref),
                param("booking_date", "DATE", entry.booking_date),
                param("amount", "NUMERIC", Decimal(str(round(entry.amount, 2)))),
                param("name", "STRING", entry.name.strip()),
                param("note", "STRING", entry.note),
            ],
        )
        categories_by_id = {
            category["category_id"]: category for category in self._categories.categories(user_id)
        }
        chosen_category = categories_by_id.get(category_id or "")
        row = manual_row(
            ref,
            replace(entry, amount=round(entry.amount, 2), name=entry.name.strip()),
            is_transfer=bool(chosen_category and chosen_category.get("is_transfer")),
        )
        if category_id:
            self._overrides.set_override(
                user_id, row["transaction_id"], category_id, "manual entry"
            )
        snapshot = self._snapshots.peek(user_id)
        if snapshot:
            snapshot.txns.append(row)
            snapshot.txns.sort(
                key=lambda txn: (txn["booking_date"], txn["transaction_id"]), reverse=True
            )
        return row

    def delete_manual_transaction(self, user_id: str, transaction_id: str) -> bool:
        """Only the caller's own manual rows can go; returns whether one was found."""
        from google.cloud import bigquery

        job = self._store.bq.query(
            f"""
            delete from `{self._store.project}.raw.manual_transactions`
            where user_id = @user_id
              and to_hex(sha256(concat('manual|manual|', transaction_ref))) = @transaction_id
            """,
            job_config=bigquery.QueryJobConfig(
                query_parameters=[
                    param("user_id", "STRING", user_id),
                    param("transaction_id", "STRING", transaction_id),
                ]
            ),
        )
        job.result()
        found = bool(job.num_dml_affected_rows)
        if found:
            self._store.run(
                f"delete from `{self._store.project}.core.category_overrides` where transaction_id = @transaction_id",
                [param("transaction_id", "STRING", transaction_id)],
            )
            snapshot = self._snapshots.peek(user_id)
            if snapshot:
                snapshot.txns[:] = [
                    txn for txn in snapshot.txns if txn["transaction_id"] != transaction_id
                ]
            self._store.cache.clear()
        return found
