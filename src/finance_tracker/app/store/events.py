"""Putovanja i projekti: named date ranges and the transactions ticked into them."""

from __future__ import annotations

import uuid
from datetime import date

from finance_tracker.app.store.core import Store, param
from finance_tracker.app.store.snapshot import TXN_COLUMNS, SnapshotCache
from finance_tracker.events import members as event_members
from finance_tracker.events import summary as event_summary


class Events:
    def __init__(self, store: Store, snapshots: SnapshotCache):
        self._store = store
        self._snapshots = snapshots

    def _events(self, user_id: str) -> tuple[list[dict], dict[str, dict[str, bool]]]:
        """The user's events (newest first) and their marks, {event_id: {transaction_id: bool}}."""
        user_params = [param("user_id", "STRING", user_id)]
        events = self._store.read(
            f"""select event_id, name, date_from, date_to, created_at from `{self._store.project}.core.events`
                where user_id = @user_id order by date_from desc, created_at desc""",
            user_params,
        )
        marks: dict[str, dict[str, bool]] = {}
        for row in self._store.read(
            f"""select event_id, transaction_id, included from `{self._store.project}.core.event_marks`
                where user_id = @user_id
                qualify row_number() over (
                    partition by event_id, transaction_id order by set_at desc) = 1""",
            user_params,
        ):
            marks.setdefault(row["event_id"], {})[row["transaction_id"]] = row["included"]
        return events, marks

    def _event_rows(self, user_id: str, event: dict, marks: dict[str, bool]) -> list[dict]:
        snapshot = self._snapshots.snapshot(user_id)
        recurring = {row["merchant_key"] for row in snapshot.recurring}
        return event_members(event, snapshot.txns, marks, recurring)

    def events(self, user_id: str) -> list[dict]:
        events, marks = self._events(user_id)
        return [
            event_summary(event, self._event_rows(user_id, event, marks.get(event["event_id"], {})))
            for event in events
        ]

    def event(self, user_id: str, event_id: str) -> dict | None:
        """One event with every row it offers; `included` on each row is the tick."""
        events, marks = self._events(user_id)
        event = next((event for event in events if event["event_id"] == event_id), None)
        if event is None:
            return None
        rows = self._event_rows(user_id, event, marks.get(event_id, {}))
        keep = TXN_COLUMNS.replace(" ", "").split(",")
        return {
            **event_summary(event, rows),
            "transactions": [
                {
                    **{k: row.get(k) for k in keep},
                    "included": row["included"],
                    "suggested": row["suggested"],
                }
                for row in rows
            ],
        }

    def _event_params(self, user_id: str, name: str, date_from: date, date_to: date) -> list:
        return [
            param("user_id", "STRING", user_id),
            param("name", "STRING", name),
            param("date_from", "DATE", date_from),
            param("date_to", "DATE", date_to),
        ]

    def add_event(self, user_id: str, name: str, date_from: date, date_to: date) -> str:
        event_id = uuid.uuid4().hex[:12]
        self._store.run(
            f"""insert into `{self._store.project}.core.events`
                (user_id, event_id, name, date_from, date_to, created_at)
                values (@user_id, @event_id, @name, @date_from, @date_to, current_timestamp())""",
            [
                *self._event_params(user_id, name, date_from, date_to),
                param("event_id", "STRING", event_id),
            ],
        )
        return event_id

    def update_event(
        self, user_id: str, event_id: str, name: str, date_from: date, date_to: date
    ) -> bool:
        from google.cloud import bigquery

        job = self._store.bq.query(
            f"""update `{self._store.project}.core.events`
                set name = @name, date_from = @date_from, date_to = @date_to
                where user_id = @user_id and event_id = @event_id""",
            job_config=bigquery.QueryJobConfig(
                query_parameters=[
                    *self._event_params(user_id, name, date_from, date_to),
                    param("event_id", "STRING", event_id),
                ]
            ),
        )
        job.result()
        return bool(job.num_dml_affected_rows)

    def delete_event(self, user_id: str, event_id: str) -> bool:
        from google.cloud import bigquery

        params = [param("user_id", "STRING", user_id), param("event_id", "STRING", event_id)]
        job = self._store.bq.query(
            f"""delete from `{self._store.project}.core.events`
                where user_id = @user_id and event_id = @event_id""",
            job_config=bigquery.QueryJobConfig(query_parameters=params),
        )
        job.result()
        if not job.num_dml_affected_rows:
            return False
        self._store.run(
            f"""delete from `{self._store.project}.core.event_marks`
                where user_id = @user_id and event_id = @event_id""",
            params,
        )
        return True

    def mark_event(
        self, user_id: str, event_id: str, transaction_id: str, is_included: bool
    ) -> bool:
        """Tick or untick one transaction. False when the event or the row is not the caller's."""
        events, _ = self._events(user_id)
        if not any(event["event_id"] == event_id for event in events):
            return False
        if not any(
            txn["transaction_id"] == transaction_id
            for txn in self._snapshots.snapshot(user_id).txns
        ):
            return False
        self._store.run(
            f"""insert into `{self._store.project}.core.event_marks`
                (user_id, event_id, transaction_id, included, set_at)
                values (@user_id, @event_id, @transaction_id, @included, current_timestamp())""",
            [
                param("user_id", "STRING", user_id),
                param("event_id", "STRING", event_id),
                param("transaction_id", "STRING", transaction_id),
                param("included", "BOOL", is_included),
            ],
        )
        return True
