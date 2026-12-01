"""Query rows for the recaps with money rounded to cents, so the facts a model sees are stable."""

from __future__ import annotations

from decimal import Decimal

from google.cloud import bigquery

from finance_tracker.bigquery_io import query_rows


def rounded(v):
    if v is None:
        return None
    if isinstance(v, Decimal):
        return float(round(v, 2))
    if isinstance(v, float):
        return round(v, 2)
    return v


def rounded_rows(bq: bigquery.Client, sql: str, **params) -> list[dict]:
    return [{k: rounded(v) for k, v in row.items()} for row in query_rows(bq, sql, **params)]
