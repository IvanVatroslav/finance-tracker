"""Export and erase one user's data (GDPR art. 15 and 17; BACKLOG gate 8, security 4).

Erase order matters: the marts are rebuilt from staging, so it deletes the rows the user owns
everywhere they live - raw (their bank rows, keyed by their accounts' provider uids, plus manual
entries), staging and the marts, core, recaps, and the recap objects in GCS. Rows shared across
users by design (core.merchants, the seeded taxonomy) stay; category overrides are keyed by
transaction_id, so only the caller's transactions' ones go. The broker key lives in Secret Manager,
not in a table; it is destroyed first, so a missing permission costs a failed job and not a user
whose rows are gone and whose key is still there.
"""

from __future__ import annotations

import json
import logging

from google.api_core import exceptions as gcp_exceptions
from google.cloud import bigquery

log = logging.getLogger("app.erase")


def _string_param(name: str, value):
    return bigquery.ScalarQueryParameter(name, "STRING", value)


def export(bq: bigquery.Client, project: str, user_id: str) -> dict:
    """Everything stored about this user, as plain JSON-able rows (art. 15)."""
    queries = {
        "accounts": f"select * from `{project}.core.accounts` where user_id = @user_id",
        "transactions": f"select * from `{project}.marts.transactions_enriched` where user_id = @user_id",
        "manual_transactions": f"select * from `{project}.raw.manual_transactions` where user_id = @user_id",
        "categories": f"select * from `{project}.core.user_categories` where user_id = @user_id",
        "savings_goals": f"select * from `{project}.core.savings_goals` where user_id = @user_id",
        "settlement_links": f"select * from `{project}.core.settlement_links` where user_id = @user_id",
        "one_off_marks": f"select * from `{project}.core.one_off_marks` where user_id = @user_id",
        "events": f"select * from `{project}.core.events` where user_id = @user_id",
        "event_marks": f"select * from `{project}.core.event_marks` where user_id = @user_id",
        "settings": f"select * from `{project}.core.user_settings` where user_id = @user_id",
        "recaps": f"select month, markdown, model, prompt_version, created_at from `{project}.recaps.monthly` where user_id = @user_id",
        "yearly_recaps": f"select year, cards_json, model, prompt_version, created_at from `{project}.recaps.yearly` where user_id = @user_id",
        "weekly_verdicts": f"select week_start, verdict, sentence, facts_json, model, prompt_version, created_at from `{project}.recaps.weekly_verdict` where user_id = @user_id",
    }
    out: dict[str, list[dict]] = {}
    for name, sql in queries.items():
        rows = bq.query(
            sql,
            job_config=bigquery.QueryJobConfig(
                query_parameters=[_string_param("user_id", user_id)]
            ),
        ).result()
        out[name] = [json.loads(json.dumps(dict(row), default=str)) for row in rows]
    return out


def erase(bq: bigquery.Client, project: str, user_id: str, landing_bucket: str | None) -> dict:
    """Delete every row and object of this user. Returns rows deleted per table."""
    statements = {
        "raw.eb_transactions": f"""
            delete from `{project}.raw.eb_transactions`
            where account_uid in (
                select provider_account_uid from `{project}.core.accounts` where user_id = @user_id)""",
        "raw.eb_balances": f"""
            delete from `{project}.raw.eb_balances`
            where account_uid in (
                select provider_account_uid from `{project}.core.accounts` where user_id = @user_id)""",
        "raw.manual_transactions": f"delete from `{project}.raw.manual_transactions` where user_id = @user_id",
        "raw.csv_transactions": f"""
            delete from `{project}.raw.csv_transactions`
            where json_value(payload, '$.user_id') = @user_id""",
        "core.category_overrides": f"""
            delete from `{project}.core.category_overrides`
            where transaction_id in (
                select transaction_id from `{project}.staging.transactions` where user_id = @user_id)""",
        "staging.transactions": f"delete from `{project}.staging.transactions` where user_id = @user_id",
        "marts.transactions_enriched": f"delete from `{project}.marts.transactions_enriched` where user_id = @user_id",
        "marts.monthly_summary": f"delete from `{project}.marts.monthly_summary` where user_id = @user_id",
        "marts.monthly_category": f"delete from `{project}.marts.monthly_category` where user_id = @user_id",
        "marts.monthly_merchant": f"delete from `{project}.marts.monthly_merchant` where user_id = @user_id",
        "marts.recurring": f"delete from `{project}.marts.recurring` where user_id = @user_id",
        "marts.anomalies": f"delete from `{project}.marts.anomalies` where user_id = @user_id",
        "marts.balance_history": f"delete from `{project}.marts.balance_history` where user_id = @user_id",
        "core.user_categories": f"delete from `{project}.core.user_categories` where user_id = @user_id",
        "core.savings_goals": f"delete from `{project}.core.savings_goals` where user_id = @user_id",
        "core.settlement_links": f"delete from `{project}.core.settlement_links` where user_id = @user_id",
        "core.one_off_marks": f"delete from `{project}.core.one_off_marks` where user_id = @user_id",
        "core.events": f"delete from `{project}.core.events` where user_id = @user_id",
        "core.event_marks": f"delete from `{project}.core.event_marks` where user_id = @user_id",
        "core.dismissed_signals": f"delete from `{project}.core.dismissed_signals` where user_id = @user_id",
        "core.user_settings": f"delete from `{project}.core.user_settings` where user_id = @user_id",
        "core.broker_connections": f"delete from `{project}.core.broker_connections` where user_id = @user_id",
        "raw.broker_positions": f"delete from `{project}.raw.broker_positions` where user_id = @user_id",
        "raw.broker_events": f"delete from `{project}.raw.broker_events` where user_id = @user_id",
        "recaps.monthly": f"delete from `{project}.recaps.monthly` where user_id = @user_id",
        "recaps.yearly": f"delete from `{project}.recaps.yearly` where user_id = @user_id",
        "recaps.weekly_verdict": f"delete from `{project}.recaps.weekly_verdict` where user_id = @user_id",
        "core.accounts": f"delete from `{project}.core.accounts` where user_id = @user_id",
        "core.users": f"delete from `{project}.core.users` where user_id = @user_id",
    }
    deleted: dict[str, int] = {}
    try:
        from finance_tracker import brokers

        brokers.forget_key(project, user_id)
        deleted["secret.broker_key"] = 1
    except gcp_exceptions.NotFound:  # this user never connected a broker
        log.info("no broker key to destroy")
    for table, sql in statements.items():
        job = bq.query(
            sql,
            job_config=bigquery.QueryJobConfig(
                query_parameters=[_string_param("user_id", user_id)]
            ),
        )
        job.result()
        deleted[table] = int(job.num_dml_affected_rows or 0)
    objects = 0
    if landing_bucket:
        from google.cloud import storage

        bucket = storage.Client(project=project).bucket(landing_bucket)
        for blob in bucket.list_blobs(prefix=f"recaps/{user_id}/"):
            blob.delete()
            objects += 1
    deleted["gcs.recaps"] = objects
    log.info("erased a user: %d table(s), %d object(s)", len(statements), objects)
    return deleted
