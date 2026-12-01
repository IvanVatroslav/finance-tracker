"""One user's marts in memory, the snapshot every read endpoint is served from.

BigQuery is the store, not a serving database: one query costs about a second and a screen fires
several. So the first request for a user loads that user's marts (a few thousand rows) with a
handful of parallel queries, and every read endpoint is a plain Python function over those rows:
instant, and the same numbers on every screen. A snapshot lives SNAPSHOT_TTL seconds, is dropped
on sync, and a category change is patched into it so the tap shows immediately (the transform job
bakes it into the marts later).
"""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from finance_tracker.app.store.categories import Categories
from finance_tracker.app.store.core import Store, param
from finance_tracker.app.store.monthly import (
    apply_live_decisions,
    apply_one_offs,
    compute_monthly,
    patch_summary,
)
from finance_tracker.settlements import apply_settlements

SNAPSHOT_TTL = 10 * 60
log = logging.getLogger("app.store")


@dataclass
class Snapshot:
    """One user's marts as plain dicts. Dates are ISO strings, amounts floats."""

    loaded_at: float
    txns: list[dict] = field(default_factory=list)  # marts.transactions_enriched, newest first
    summary: list[dict] = field(default_factory=list)  # marts.monthly_summary, newest first
    monthly_category: list[dict] = field(default_factory=list)
    monthly_merchant: list[dict] = field(default_factory=list)
    recurring: list[dict] = field(default_factory=list)
    anomalies: list[dict] = field(default_factory=list)
    balances: list[dict] = field(default_factory=list)  # latest bank balance per account
    broker: list[dict] = field(default_factory=list)  # latest broker snapshot, zero or one row
    goals: list[dict] = field(default_factory=list)  # core.savings_goals, patched on every write
    settlements: list[dict] = field(default_factory=list)  # core.settlement_links


TXN_COLUMNS = (
    "transaction_id, account_id, booking_date, amount, currency, status, counterparty_name, "
    "counterparty_name_norm, merchant_key, merchant_display, remittance_info, category_id, "
    "category_name, category_source, suggested_category_id, merchant_confidence, is_transfer, "
    "is_internal_transfer, is_refund, is_person, is_one_off, spend, refund, income, spend_net, month"
)


def goals_sql(project: str) -> str:
    """The snapshot's goals, also re-read on its own after every goal write."""
    return f"""
            select goal_id, name, target_amount, deadline, baseline_bank, baseline_broker, created_at
            from `{project}.core.savings_goals` where user_id = @user_id order by deadline, created_at"""


class SnapshotCache:
    """The per-user snapshots of this process. `lock` guards the dict and in-place patches."""

    def __init__(self, store: Store, categories: Categories, ttl: float = SNAPSHOT_TTL):
        self._store = store
        self._categories = categories
        self._ttl = ttl
        self._snapshots: dict[str, Snapshot] = {}
        self._refreshing: set[str] = set()
        self._load_locks: dict[str, threading.Lock] = {}
        self.lock = threading.Lock()

    def _snapshot_sql(self) -> dict[str, str]:
        project = self._store.project
        return {
            "txns": f"""
                select {TXN_COLUMNS} from `{project}.marts.transactions_enriched`
                where user_id = @user_id order by booking_date desc, transaction_id""",
            "summary": f"""
                select month, income, outflow, outflow_gross, refunds, one_off, net, net_regular, savings_rate, transfer_volume,
                       txn_count, pending_count, uncategorized_count, uncategorized_spend,
                       uncategorized_share, outflow_prev_month, outflow_avg_3m, income_prev_month
                from `{project}.marts.monthly_summary` where user_id = @user_id order by month desc""",
            "recurring": f"""
                select merchant_key, merchant_display, category_id, months_present, expected_amount,
                       amount_cv, last_seen, charges_per_month, cadence, missing_last_month
                from `{project}.marts.recurring` where user_id = @user_id order by expected_amount desc""",
            "anomalies": f"""
                select kind, month, category_id, category_name, transaction_id, booking_date,
                       merchant_display, merchant_key, amount, reference_amount
                from `{project}.marts.anomalies` where user_id = @user_id order by month desc, amount desc""",
            "balances": f"""
                select a.account_id, cast(json_value(b.payload, '$.balance_amount.amount') as float64) as amount,
                       json_value(b.payload, '$.balance_amount.currency') as currency, b.as_of
                from `{project}.raw.eb_balances` b
                join `{project}.core.accounts` a on a.provider_account_uid = b.account_uid
                where a.user_id = @user_id and not coalesce(a.hidden, false)
                qualify row_number() over (partition by b.account_uid order by b.as_of desc) = 1""",
            "broker": f"""
                select as_of, currency, total_value from `{project}.raw.broker_positions`
                where user_id = @user_id order by as_of desc limit 1""",
            "goals": goals_sql(project),
            "settlements": f"""
                select credit_transaction_id, bill_transaction_id
                from `{project}.core.settlement_links` where user_id = @user_id
                qualify row_number() over (partition by credit_transaction_id order by decided_at desc) = 1""",
            "one_offs": f"""
                select transaction_id, is_one_off from `{project}.core.one_off_marks` where user_id = @user_id
                qualify row_number() over (partition by transaction_id order by set_at desc) = 1""",
            "overrides": f"""
                select transaction_id, category_id from `{project}.core.category_overrides`
                qualify row_number() over (partition by transaction_id order by set_at desc) = 1""",
            "manual": f"""
                select merchant_key, category_id from `{project}.core.merchants` where source = 'manual'
                qualify row_number() over (partition by merchant_key order by classified_at desc) = 1""",
        }

    def _load(self, user_id: str) -> Snapshot:
        user_params = [param("user_id", "STRING", user_id)]
        queries = self._snapshot_sql()
        with ThreadPoolExecutor(max_workers=len(queries)) as pool:
            futures = {
                name: pool.submit(self._store.read, sql, user_params if "@user_id" in sql else [])
                for name, sql in queries.items()
            }
            got = {name: future.result() for name, future in futures.items()}
        snapshot = Snapshot(
            loaded_at=time.monotonic(),
            txns=got["txns"],
            summary=got["summary"],
            recurring=got["recurring"],
            anomalies=got["anomalies"],
            balances=got["balances"],
            broker=got["broker"],
            goals=got["goals"],
            settlements=got["settlements"],
        )
        apply_live_decisions(
            snapshot.txns,
            {row["transaction_id"]: row["category_id"] for row in got["overrides"]},
            {row["merchant_key"]: row["category_id"] for row in got["manual"]},
        )
        apply_settlements(snapshot.txns, snapshot.settlements)
        apply_one_offs(
            snapshot.txns, {row["transaction_id"]: row["is_one_off"] for row in got["one_offs"]}
        )
        self.derive(snapshot, user_id)
        return snapshot

    def derive(self, snapshot: Snapshot, user_id: str) -> None:
        """Month aggregates follow the live rows, not the marts (a category change shows at once)."""
        names = {
            category["category_id"]: category["name"]
            for category in self._categories.categories(user_id)
        }
        snapshot.monthly_category, snapshot.monthly_merchant = compute_monthly(snapshot.txns, names)
        patch_summary(snapshot.summary, snapshot.txns)

    def snapshot(self, user_id: str) -> Snapshot:
        """Stale-while-revalidate: an expired snapshot is served at once and refreshed in the
        background, so only the very first request of a user waits for BigQuery."""
        with self.lock:
            snapshot = self._snapshots.get(user_id)
            if snapshot is not None:
                is_stale = time.monotonic() - snapshot.loaded_at >= self._ttl
                if is_stale and user_id not in self._refreshing:
                    self._refreshing.add(user_id)
                    threading.Thread(target=self._refresh, args=(user_id,), daemon=True).start()
                return snapshot
            load_lock = self._load_locks.setdefault(user_id, threading.Lock())
        # single-flight: a cold instance gets ~15 requests at once, and one copy of the marts each
        # went over 512 MiB on 2026-10-01; the others wait for the first load and reuse it
        with load_lock:
            with self.lock:
                snapshot = self._snapshots.get(user_id)
            if snapshot is not None:
                return snapshot
            snapshot = self._load(user_id)
            with self.lock:
                self._snapshots[user_id] = snapshot
            return snapshot

    def _refresh(self, user_id: str) -> None:
        try:
            snapshot = self._load(user_id)
            with self.lock:
                self._snapshots[user_id] = snapshot
        except Exception:  # the stale snapshot stays, the next request retries
            log.exception("snapshot refresh failed")
        finally:
            with self.lock:
                self._refreshing.discard(user_id)

    def peek(self, user_id: str) -> Snapshot | None:
        """The loaded snapshot, if any; never loads one (a write patches only what is there)."""
        with self.lock:
            return self._snapshots.get(user_id)

    def replace_goals(self, user_id: str, goals: list[dict]) -> None:
        with self.lock:
            snapshot = self._snapshots.get(user_id)
            if snapshot is not None:
                snapshot.goals = goals

    def drop(self, user_id: str) -> None:
        with self.lock:
            self._snapshots.pop(user_id, None)

    def invalidate(self, user_id: str | None = None) -> None:
        with self.lock:
            if user_id:
                self._snapshots.pop(user_id, None)
            else:
                self._snapshots.clear()
        self._store.cache.clear()
