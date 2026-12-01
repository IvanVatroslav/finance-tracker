"""Savings goals, measured against the net worth (bank plus broker)."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from finance_tracker.amounts import to_float
from finance_tracker.app.store.core import Store, param
from finance_tracker.app.store.reads import Reads
from finance_tracker.app.store.snapshot import SnapshotCache, goals_sql
from finance_tracker.goals import goal_status, savings_pace


class Goals:
    def __init__(self, store: Store, snapshots: SnapshotCache, reads: Reads):
        self._store = store
        self._snapshots = snapshots
        self._reads = reads

    def net_worth(self, user_id: str) -> dict:
        """Bank accounts plus the broker's latest value, EUR only (no FX yet, like the recap)."""
        snapshot = self._snapshots.snapshot(user_id)
        bank = self._reads.balance_history(user_id, months=0)["current"]
        broker = next(
            (
                to_float(broker_total["total_value"])
                for broker_total in snapshot.broker
                if (broker_total.get("currency") or "EUR") == "EUR"
            ),
            None,
        )
        total = None if bank is None else round(bank + (broker or 0.0), 2)
        return {"total": total, "bank": bank, "broker": broker}

    def goals(self, user_id: str, today: date) -> dict:
        """Every goal with its progress, plus the net worth and pace they are measured against."""
        snapshot = self._snapshots.snapshot(user_id)
        worth = self.net_worth(user_id)
        pace = savings_pace(snapshot.summary, today)
        return {
            "net_worth": worth,
            "pace": pace,
            "goals": [goal_status(goal, worth["total"], pace, today) for goal in snapshot.goals],
        }

    def _goal_params(self, user_id: str, name: str, target_amount: float, deadline: date) -> list:
        return [
            param("user_id", "STRING", user_id),
            param("name", "STRING", name),
            param("target", "NUMERIC", Decimal(str(round(target_amount, 2)))),
            param("deadline", "DATE", deadline),
        ]

    def _reload_goals(self, user_id: str) -> None:
        """A write shows at once: the snapshot's goals are re-read, the rest of it stays."""
        rows = self._store.read(
            goals_sql(self._store.project), [param("user_id", "STRING", user_id)]
        )
        self._snapshots.replace_goals(user_id, rows)

    def add_goal(self, user_id: str, name: str, target_amount: float, deadline: date) -> str | None:
        """A new goal measured from today's net worth. None when there is no bank balance yet,
        because a goal without a starting point would count the whole balance as saved."""
        worth = self.net_worth(user_id)
        if worth["bank"] is None:
            return None
        goal_id = uuid.uuid4().hex[:12]
        self._store.run(
            f"""insert into `{self._store.project}.core.savings_goals`
                (user_id, goal_id, name, target_amount, deadline, baseline_bank, baseline_broker,
                 created_at)
                values (@user_id, @goal_id, @name, @target, @deadline, @bank, @broker,
                        current_timestamp())""",
            [
                *self._goal_params(user_id, name, target_amount, deadline),
                param("goal_id", "STRING", goal_id),
                param("bank", "NUMERIC", Decimal(str(worth["bank"]))),
                param(
                    "broker",
                    "NUMERIC",
                    None if worth["broker"] is None else Decimal(str(worth["broker"])),
                ),
            ],
        )
        self._reload_goals(user_id)
        return goal_id

    def update_goal(
        self, user_id: str, goal_id: str, name: str, target_amount: float, deadline: date
    ) -> bool:
        """Name, amount and deadline change; the starting point never does. False when the goal
        is not the caller's."""
        from google.cloud import bigquery

        job = self._store.bq.query(
            f"""update `{self._store.project}.core.savings_goals`
                set name = @name, target_amount = @target, deadline = @deadline
                where user_id = @user_id and goal_id = @goal_id""",
            job_config=bigquery.QueryJobConfig(
                query_parameters=[
                    *self._goal_params(user_id, name, target_amount, deadline),
                    param("goal_id", "STRING", goal_id),
                ]
            ),
        )
        job.result()
        if not job.num_dml_affected_rows:
            return False
        self._reload_goals(user_id)
        return True

    def delete_goal(self, user_id: str, goal_id: str) -> bool:
        from google.cloud import bigquery

        job = self._store.bq.query(
            f"""delete from `{self._store.project}.core.savings_goals`
                where user_id = @user_id and goal_id = @goal_id""",
            job_config=bigquery.QueryJobConfig(
                query_parameters=[
                    param("user_id", "STRING", user_id),
                    param("goal_id", "STRING", goal_id),
                ]
            ),
        )
        job.result()
        if not job.num_dml_affected_rows:
            return False
        self._reload_goals(user_id)
        return True
