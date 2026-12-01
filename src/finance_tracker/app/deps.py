"""What every route module shares: settings, the stores, the caller and the path-value checks."""

from __future__ import annotations

from datetime import UTC, date, datetime
from functools import lru_cache

from fastapi import HTTPException, Request

from finance_tracker.app.auth import Caller, caller_from_request
from finance_tracker.app.store import Stores


@lru_cache
def get_settings():
    from finance_tracker.settings import Settings

    return Settings.from_env()


@lru_cache
def get_stores() -> Stores:
    from google.cloud import bigquery

    settings = get_settings()
    return Stores(
        bigquery.Client(project=settings.project, location=settings.bq_location), settings.project
    )


def caller(request: Request) -> Caller:
    return caller_from_request(request)


def parse_month(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:7] + "-01")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="month must be YYYY-MM") from exc


def parse_year(value: int) -> int:
    if not 2000 <= value <= datetime.now(UTC).year:
        raise HTTPException(status_code=422, detail="year must be a past or current year")
    return value
