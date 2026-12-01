"""The written recaps: monthly, the yearly story and the weekly verdict."""

from __future__ import annotations

import json

from finance_tracker.app.store.core import Store, param
from finance_tracker.app.store.snapshot import SnapshotCache


class Recaps:
    def __init__(self, store: Store, snapshots: SnapshotCache):
        self._store = store
        self._snapshots = snapshots

    def recaps(self, user_id: str) -> list[dict]:
        return self._store.cached(
            "recaps",
            f"""
            select month, markdown, model, prompt_version, created_at
            from `{self._store.project}.recaps.monthly`
            where user_id = @user_id
            order by month desc, created_at desc
            """,
            [param("user_id", "STRING", user_id)],
        )

    def years(self, user_id: str) -> list[dict]:
        """Every year with spending, newest first, and whether a story is already written."""
        with_data = sorted(
            {row["booking_date"][:4] for row in self._snapshots.snapshot(user_id).txns},
            reverse=True,
        )
        written = {
            str(row["year"])
            for row in self._store.read(
                f"select distinct year from `{self._store.project}.recaps.yearly` where user_id = @user_id",
                [param("user_id", "STRING", user_id)],
            )
        }
        return [{"year": int(year), "written": year in written} for year in with_data]

    def year_story(self, user_id: str, year: int) -> dict | None:
        """The newest story for a year; read fresh, because the app polls it after asking."""
        rows = self._store.read(
            f"""select year, cards_json, prompt_version, created_at from `{self._store.project}.recaps.yearly`
                where user_id = @user_id and year = @year order by created_at desc limit 1""",
            [param("user_id", "STRING", user_id), param("year", "INT64", year)],
        )
        if not rows:
            return None
        cards = rows[0]["cards_json"]
        return {
            "year": year,
            "cards": json.loads(cards) if isinstance(cards, str) else cards,
            "prompt_version": rows[0]["prompt_version"],
            "created_at": rows[0]["created_at"],
        }

    def latest_verdict(self, user_id: str) -> dict | None:
        """The newest weekly verdict (recap/weekly.py); None until the first Monday run."""
        rows = self._store.cached(
            "verdict",
            f"""
            select week_start, verdict, sentence, facts_json, created_at
            from `{self._store.project}.recaps.weekly_verdict`
            where user_id = @user_id
            order by week_start desc, created_at desc limit 1
            """,
            [param("user_id", "STRING", user_id)],
        )
        if not rows:
            return None
        row = rows[0]
        facts = row["facts_json"]
        facts = json.loads(facts) if isinstance(facts, str) else facts
        return {
            "week_start": str(row["week_start"])[:10],
            "week_end": facts["week_end"],
            "verdict": row["verdict"],
            "sentence": row["sentence"],
            "spend": facts["spend"],
            "baseline": facts["baseline"],
            "created_at": row["created_at"],
        }
