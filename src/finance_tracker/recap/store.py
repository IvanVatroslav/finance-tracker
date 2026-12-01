"""Where a written recap goes: a row in recaps.monthly and one markdown object
per version in gs://<landing>/recaps/<user_id>/. A recap for (user, month, model,
prompt_version) is written once unless forced."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from google.cloud import bigquery, storage

from finance_tracker.llm import Authorship
from finance_tracker.recap.rows import rounded_rows
from finance_tracker.settings import Settings


@dataclass(frozen=True)
class WrittenRecap:
    user_id: str
    period_start: date  # the month's first day
    markdown: str
    aggregates: dict
    authorship: Authorship
    created_at: datetime


def already_done(
    bq: bigquery.Client, project: str, user_id: str, month: date, authorship: Authorship
) -> bool:
    rows = rounded_rows(
        bq,
        f"""
        select count(*) as n from `{project}.recaps.monthly`
        where user_id = @user_id and month = @month and model = @model and prompt_version = @version
        """,
        user_id=user_id,
        month=month,
        model=authorship.model,
        version=authorship.prompt_version,
    )
    return rows[0]["n"] > 0


def store(
    bq: bigquery.Client, gcs: storage.Client, settings: Settings, recap: WrittenRecap
) -> None:
    month, now = recap.period_start, recap.created_at
    bq.load_table_from_json(
        [
            {
                "user_id": recap.user_id,
                "month": month.isoformat(),
                "markdown": recap.markdown,
                "aggregates_json": recap.aggregates,
                "model": recap.authorship.model,
                "prompt_version": recap.authorship.prompt_version,
                "created_at": now.isoformat(),
            }
        ],
        f"{settings.project}.recaps.monthly",
        job_config=bigquery.LoadJobConfig(write_disposition="WRITE_APPEND"),
    ).result()
    gcs.bucket(settings.landing_bucket).blob(
        f"recaps/{recap.user_id}/{month.isoformat()[:7]}/{now.strftime('%Y%m%dT%H%M%SZ')}.md"  # one object per version: objectCreator cannot overwrite
    ).upload_from_string(recap.markdown, content_type="text/markdown; charset=utf-8")
