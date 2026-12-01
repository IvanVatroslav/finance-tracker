"""The app's reads and writes, one class per domain over one shared Store and snapshot cache.

User marts are served from an in-memory snapshot (store/snapshot.py); small, rarely read tables
(accounts, recaps, categories) go to BigQuery through a short TTL cache (store/core.py). Every
method that reads user data takes the user_id and only ever sees that user's rows.
"""

from __future__ import annotations

import calendar
from datetime import date
from typing import TYPE_CHECKING

from finance_tracker.app.store.accounts import Accounts
from finance_tracker.app.store.analysis import AnalysisRequest, TransactionFilter
from finance_tracker.app.store.categories import Categories
from finance_tracker.app.store.core import QueryCache, Store
from finance_tracker.app.store.events import Events
from finance_tracker.app.store.goals import Goals
from finance_tracker.app.store.investments import Investments
from finance_tracker.app.store.manual import ManualEntries
from finance_tracker.app.store.overrides import Overrides
from finance_tracker.app.store.reads import Reads
from finance_tracker.app.store.recaps import Recaps
from finance_tracker.app.store.settlements import Settlements
from finance_tracker.app.store.snapshot import SNAPSHOT_TTL, SnapshotCache

if TYPE_CHECKING:
    from google.cloud import bigquery


class Stores:
    """The composition root: every domain store wired to the same Store and snapshot cache."""

    def __init__(
        self,
        bq: bigquery.Client,
        project: str,
        cache: QueryCache | None = None,
        snapshot_ttl: float = SNAPSHOT_TTL,
    ):
        self.core = Store(bq, project, cache)
        self.categories = Categories(self.core)
        self.snapshots = SnapshotCache(self.core, self.categories, snapshot_ttl)
        self.reads = Reads(self.core, self.snapshots)
        self.goals = Goals(self.core, self.snapshots, self.reads)
        self.settlements = Settlements(self.core, self.snapshots)
        self.events = Events(self.core, self.snapshots)
        self.investments = Investments(self.core, self.snapshots)
        self.accounts = Accounts(self.core, self.snapshots)
        self.recaps = Recaps(self.core, self.snapshots)
        self.overrides = Overrides(self.core, self.snapshots)
        self.manual = ManualEntries(self.core, self.snapshots, self.categories, self.overrides)

    def bundle(self, user_id: str, month: date, today: date) -> dict:
        """Everything the month-bound screens show for one month, in one response."""
        return {
            "month": month.isoformat()[:7],
            "pace": self.reads.pace(user_id, month, today),
            "categories": self.reads.categories_for_month(user_id, month, today),
            "merchants": self.reads.merchants_for_month(user_id, month, 60),
            "transactions": self.reads.transactions(
                user_id, TransactionFilter(month=month, limit=400)
            ),
            # the Analiza default ("Ovaj mjesec", by category, by day) for the same month
            "analysis": self.reads.analysis(
                user_id,
                AnalysisRequest(
                    date_from=month,
                    date_to=month.replace(day=calendar.monthrange(month.year, month.month)[1]),
                    granularity="day",
                    group_by="category",
                    top=8,
                ),
            ),
        }

    def bootstrap(self, user_id: str, month: date, today: date) -> dict:
        """What the app needs at start: the per-session lists plus the selected month's bundle."""
        return {
            "accounts": self.accounts.accounts(user_id),
            "summary": self.reads.summary(user_id, 36),
            "categories": self.categories.categories(user_id),
            "recurring": self.reads.recurring(user_id),
            "anomalies": self.reads.anomalies(user_id),
            "balances": self.reads.balance_history(user_id),
            "settings": self.accounts.user_settings(user_id),
            "goals": self.goals.goals(user_id, today),
            "month": self.bundle(user_id, month, today),
        }
