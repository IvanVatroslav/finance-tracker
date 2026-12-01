"""Bank accounts, the user's row and preferences."""

from __future__ import annotations

import logging
import threading

from finance_tracker.app.store.core import Store, param
from finance_tracker.app.store.snapshot import SnapshotCache

log = logging.getLogger("app.store")


class Accounts:
    def __init__(self, store: Store, snapshots: SnapshotCache):
        self._store = store
        self._snapshots = snapshots
        self._known_users: set[str] = set()

    def accounts(self, user_id: str) -> list[dict]:
        return self._store.cached(
            "accounts",
            f"""
            select account_id, bank_id, provider, iban_masked, currency, product, holder_name,
                   consent_valid_until, consent_status, last_synced_at, last_sync_error_at,
                   last_sync_error_reason, nickname, coalesce(hidden, false) as hidden
            from `{self._store.project}.core.accounts`
            where user_id = @user_id order by account_id
            """,
            [param("user_id", "STRING", user_id)],
        )

    def user_settings(self, user_id: str) -> dict:
        """The caller's preferences; the recap slot defaults to the 1st at 07:00."""
        rows = self._store.cached(
            "user_settings",
            f"""select recap_rule, recap_day, recap_hour from `{self._store.project}.core.user_settings`
                where user_id = @user_id""",
            [param("user_id", "STRING", user_id)],
        )
        if not rows:
            return {"recap_rule": "first", "recap_day": 1, "recap_hour": 7}
        row = rows[0]
        return {
            "recap_rule": row["recap_rule"],
            "recap_day": int(row["recap_day"]),
            "recap_hour": int(row["recap_hour"]),
        }

    def set_user_settings(self, user_id: str, rule: str, day: int, hour: int) -> None:
        self._store.run(
            f"delete from `{self._store.project}.core.user_settings` where user_id = @user_id",
            [param("user_id", "STRING", user_id)],
        )
        self._store.run(
            f"""insert into `{self._store.project}.core.user_settings`
                (user_id, recap_rule, recap_day, recap_hour, updated_at)
                values (@user_id, @rule, @day, @hour, current_timestamp())""",
            [
                param("user_id", "STRING", user_id),
                param("rule", "STRING", rule),
                param("day", "INT64", day),
                param("hour", "INT64", hour),
            ],
        )
        self._store.cache.clear()

    def set_account(
        self, user_id: str, account_id: str, nickname: str | None, is_hidden: bool
    ) -> bool:
        """The user's own name for an account and whether it counts in the balance. False when
        the account is not theirs."""
        from google.cloud import bigquery

        job = self._store.bq.query(
            f"""update `{self._store.project}.core.accounts`
                set nickname = @nickname, hidden = @hidden, updated_at = current_timestamp()
                where user_id = @user_id and account_id = @account_id""",
            job_config=bigquery.QueryJobConfig(
                query_parameters=[
                    param("user_id", "STRING", user_id),
                    param("account_id", "STRING", account_id),
                    param("nickname", "STRING", nickname),
                    bigquery.ScalarQueryParameter("hidden", "BOOL", is_hidden),
                ]
            ),
        )
        job.result()
        if not job.num_dml_affected_rows:
            return False
        self._store.cache.clear()
        self._snapshots.drop(user_id)
        return True

    def ensure_user(self, user_id: str) -> None:
        """First sign-in creates the core.users row; cached per process afterwards. Runs in the
        background: /api/me is the first request of a cold instance and must not wait a second
        for a BigQuery merge that changes nothing for an existing user."""
        if user_id in self._known_users:
            return
        self._known_users.add(user_id)

        def merge() -> None:
            from google.cloud import bigquery

            try:
                self._store.bq.query(
                    f"""
                    merge `{self._store.project}.core.users` u using (select @user_id as user_id) s
                    on u.user_id = s.user_id
                    when not matched then insert (user_id, created_at) values (s.user_id, current_timestamp())
                    """,
                    job_config=bigquery.QueryJobConfig(
                        query_parameters=[param("user_id", "STRING", user_id)]
                    ),
                ).result()
            except Exception:  # the next process tries again
                log.exception("ensure_user failed")
                self._known_users.discard(user_id)

        threading.Thread(target=merge, daemon=True).start()

    def forget_user(self, user_id: str) -> None:
        """After an erase: the next sign-in creates the core.users row again."""
        self._known_users.discard(user_id)
