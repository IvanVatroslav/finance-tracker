"""Reads over the snapshot: the month screens, recurring, Neobično, balances, Analiza."""

from __future__ import annotations

from datetime import date, timedelta

from finance_tracker.amounts import to_float
from finance_tracker.app.store.analysis import (
    AnalysisRequest,
    TransactionFilter,
    compute_analysis,
    compute_pace,
    filter_transactions,
    with_changes,
)
from finance_tracker.app.store.core import Store, param
from finance_tracker.app.store.signals import compute_signals, signal_ref
from finance_tracker.app.store.snapshot import SnapshotCache
from finance_tracker.clock import today_in_zagreb
from finance_tracker.subscriptions import plan_merchant_keys
from finance_tracker.subscriptions import subscriptions as subscription_list


class Reads:
    def __init__(self, store: Store, snapshots: SnapshotCache):
        self._store = store
        self._snapshots = snapshots

    def summary(self, user_id: str, months: int = 13) -> list[dict]:
        return self._snapshots.snapshot(user_id).summary[:months]

    def categories_for_month(self, user_id: str, month: date, today: date) -> list[dict]:
        month_key = month.isoformat()
        snapshot = self._snapshots.snapshot(user_id)
        rows = [row for row in snapshot.monthly_category if row["month"] == month_key]
        rows = with_changes(rows, snapshot.txns, month, today)
        return sorted(rows, key=lambda row: -to_float(row["total"]))

    def category_history(self, user_id: str, category_id: str, months: int = 13) -> list[dict]:
        rows = [
            {
                k: row[k]
                for k in (
                    "month",
                    "total",
                    "total_regular",
                    "txn_count",
                    "delta_vs_prev_month",
                    "avg_3m",
                )
            }
            for row in self._snapshots.snapshot(user_id).monthly_category
            if row["category_id"] == category_id
        ]
        return sorted(rows, key=lambda row: row["month"], reverse=True)[:months]

    def merchants_for_month(self, user_id: str, month: date, limit: int = 20) -> list[dict]:
        month_key = month.isoformat()
        # wallet top-ups and people are not merchants; a netted month can be negative
        rows = [
            row
            for row in self._snapshots.snapshot(user_id).monthly_merchant
            if row["month"] == month_key
            and row["category_id"] not in ("people", "cash")
            and to_float(row["total"]) > 0
        ]
        return sorted(rows, key=lambda row: row["rank_in_month"])[:limit]

    def recurring(self, user_id: str) -> list[dict]:
        """The mart looks at closed months only; a charge already booked this month moves
        `last_seen` forward so the screen never says "expected" under a paid row (UX review 4)."""
        snapshot = self._snapshots.snapshot(user_id)
        latest: dict[str, str] = {}
        for row in snapshot.txns:
            merchant_key = row.get("merchant_key")
            if merchant_key and to_float(row["spend"]) > 0 and row["status"] != "pending":
                day = row["booking_date"][:10]
                if day > latest.get(merchant_key, ""):
                    latest[merchant_key] = day
        rows = [
            {
                **row,
                "last_seen": max(str(row["last_seen"])[:10], latest.get(row["merchant_key"], "")),
            }
            for row in snapshot.recurring
        ]
        return sorted(rows, key=lambda row: -to_float(row["expected_amount"]))

    def anomalies(self, user_id: str) -> list[dict]:
        out = []
        for row in self._snapshots.snapshot(user_id).anomalies:
            if row["category_id"] in ("other", "transfers", "investments", "people"):
                continue
            amount, ref = to_float(row["amount"]), to_float(row["reference_amount"])
            if row["kind"] != "transaction" and amount - ref < 50:
                continue
            out.append({**row, "pct_over": (amount - ref) / ref if ref else None})
        snapshot = self._snapshots.snapshot(user_id)
        out.extend(compute_signals(snapshot.txns, snapshot.recurring, today_in_zagreb()))
        # "Riješeno": the user has looked at it; it stays in the answer, flagged, so it can be undone
        gone = self.dismissed_signals(user_id)
        for row in out:
            row["ref"] = signal_ref(row)
            row["dismissed"] = (row["kind"], row["ref"]) in gone
        return sorted(out, key=lambda row: (row["month"], to_float(row["amount"])), reverse=True)

    def dismissed_signals(self, user_id: str) -> set[tuple[str, str]]:
        rows = self._store.cached(
            "dismissed",
            f"select kind, ref from `{self._store.project}.core.dismissed_signals` where user_id = @user_id",
            [param("user_id", "STRING", user_id)],
        )
        return {(row["kind"], row["ref"]) for row in rows}

    def dismiss_signal(self, user_id: str, kind: str, ref: str, is_dismissed: bool) -> None:
        params = [
            param("user_id", "STRING", user_id),
            param("kind", "STRING", kind),
            param("ref", "STRING", ref),
        ]
        self._store.run(
            f"""delete from `{self._store.project}.core.dismissed_signals`
                where user_id = @user_id and kind = @kind and ref = @ref""",
            params,
        )
        if is_dismissed:
            self._store.run(
                f"""insert into `{self._store.project}.core.dismissed_signals` (user_id, kind, ref, dismissed_at)
                    values (@user_id, @kind, @ref, current_timestamp())""",
                params,
            )
        self._store.cache.clear()

    def balance_history(self, user_id: str, months: int = 13) -> dict:
        """Money on the accounts: today, and at the end of each month, walked back from the
        latest bank balance with the booked transactions (no balance history is stored before
        2026-09-20). Manual entries never touch the balance."""
        snapshot = self._snapshots.snapshot(user_id)
        if not snapshot.balances:
            return {"current": None, "as_of": None, "months": []}
        current = sum(
            to_float(balance["amount"])
            for balance in snapshot.balances
            if (balance.get("currency") or "EUR") == "EUR"
        )
        as_of = max(str(balance["as_of"])[:10] for balance in snapshot.balances)
        month_ends = sorted({row["month"] for row in snapshot.summary}, reverse=True)[:months]
        out = []
        for month_key in month_ends:
            end = (date.fromisoformat(month_key) + timedelta(days=32)).replace(
                day=1
            )  # first of next month
            after = sum(
                to_float(row["amount"])
                for row in snapshot.txns
                if row["account_id"] != "manual"
                and row["status"] != "pending"
                and row["booking_date"][:10] >= end.isoformat()
            )
            out.append({"month": month_key, "balance": round(current - after, 2)})
        return {"current": round(current, 2), "as_of": as_of, "months": out}

    def balance_series(self, user_id: str, date_from: date, date_to: date) -> dict:
        """Balance at the end of every day in [date_from, date_to] (Analiza, measure "Stanje"):
        walked back from today's balance, so days after the latest balance are not known."""
        base = self.balance_history(user_id, months=1)
        if base["current"] is None:
            return {"current": None, "as_of": None, "days": []}
        snapshot = self._snapshots.snapshot(user_id)
        as_of = date.fromisoformat(base["as_of"])
        date_to = min(date_to, as_of)
        # per-day net movement, only booked bank rows
        by_day: dict[str, float] = {}
        for row in snapshot.txns:
            if row["account_id"] == "manual" or row["status"] == "pending":
                continue
            day = row["booking_date"][:10]
            by_day[day] = by_day.get(day, 0.0) + to_float(row["amount"])
        # balance at the end of date_to: today's balance minus everything booked after it
        balance = base["current"] - sum(
            movement for day, movement in by_day.items() if day > date_to.isoformat()
        )
        days = []
        day = date_to
        while day >= date_from:
            days.append({"date": day.isoformat(), "balance": round(balance, 2)})
            balance -= by_day.get(day.isoformat(), 0.0)
            day -= timedelta(days=1)
        days.reverse()
        return {"current": base["current"], "as_of": base["as_of"], "days": days}

    def pace(self, user_id: str, month: date, today: date) -> dict:
        return compute_pace(self._snapshots.snapshot(user_id).txns, month, today)

    def analysis(self, user_id: str, request: AnalysisRequest) -> dict:
        return compute_analysis(self._snapshots.snapshot(user_id).txns, request, today_in_zagreb())

    def transactions(self, user_id: str, filters: TransactionFilter) -> list[dict]:
        return filter_transactions(self._snapshots.snapshot(user_id).txns, filters)

    def subscriptions(self, user_id: str, today: date) -> dict:
        """The plans, plus the recurring charges that are no plan (fees, utilities): Neobično's
        Pretplate section lists each charge once (owner, 2026-09-25)."""
        txns = self._snapshots.snapshot(user_id).txns
        plan_keys = plan_merchant_keys(txns)
        return {
            **subscription_list(txns, today),
            "recurring": [
                row for row in self.recurring(user_id) if row["merchant_key"] not in plan_keys
            ],
        }
