"""One way for jobs and helpers to run a parameterised BigQuery query."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from google.cloud import bigquery


def _param_type(value: object) -> str:
    if isinstance(value, date):
        return "DATE"
    if isinstance(value, int) and not isinstance(value, bool):
        return "INT64"
    return "STRING"


def query_rows(bq: bigquery.Client, sql: str, **params) -> list[dict]:
    """Rows as plain dicts; each keyword becomes @name, typed DATE, INT64 or STRING by its value."""
    from google.cloud import bigquery

    query_params = [
        bigquery.ScalarQueryParameter(name, _param_type(value), value)
        for name, value in params.items()
    ]
    job = bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=query_params))
    return [dict(row) for row in job.result()]
