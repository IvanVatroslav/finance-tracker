"""One-off: move every row from a legacy user_id to the id derived from an email.

    uv run python scripts/migrate_user_id.py owner owner@gmail.com

Touches core.users, core.accounts, raw.eb_transactions.normalized (JSON), raw.csv_transactions.payload
and staging.transactions; marts are rebuilt by dbt afterwards. Idempotent.
"""

from __future__ import annotations

import sys

from google.cloud import bigquery

from finance_tracker.app.auth import user_id_for
from finance_tracker.settings import Settings


def main(old: str, email: str) -> None:
    settings = Settings.from_env()
    new = user_id_for(email)
    bq = bigquery.Client(project=settings.project, location=settings.bq_location)
    params = [
        bigquery.ScalarQueryParameter("old", "STRING", old),
        bigquery.ScalarQueryParameter("new", "STRING", new),
    ]
    statements = [
        f"""merge `{settings.project}.core.users` u using (select @new as user_id) n on u.user_id = n.user_id
            when not matched then insert (user_id, created_at) values (@new, current_timestamp())""",
        f"update `{settings.project}.core.accounts` set user_id = @new where user_id = @old",
        f"delete from `{settings.project}.core.users` where user_id = @old",
        f"""update `{settings.project}.raw.eb_transactions` set normalized = json_set(normalized, '$.user_id', @new)
            where json_value(normalized, '$.user_id') = @old""",
        f"""update `{settings.project}.raw.csv_transactions` set payload = json_set(payload, '$.user_id', @new)
            where json_value(payload, '$.user_id') = @old""",
        f"update `{settings.project}.staging.transactions` set user_id = @new where user_id = @old",
    ]
    for sql in statements:
        job = bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params))
        job.result()
        print(
            f"{job.num_dml_affected_rows if job.num_dml_affected_rows is not None else '-':>6}  {sql.strip().splitlines()[0][:70]}"
        )
    print("new user_id:", new)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
