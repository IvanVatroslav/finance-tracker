"""What every store shares: the BigQuery client, the project and a short TTL cache for the small,
rarely read tables (accounts, recaps, categories). User marts are served from the snapshot."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from google.cloud import bigquery

CACHE_TTL_SECONDS = 60


class QueryCache:
    """Tiny in-process TTL cache keyed by (sql, params). Cleared on writes. With `max_entries`,
    a write into a full cache drops the expired entries first, then the one expiring soonest."""

    def __init__(
        self,
        ttl: float = CACHE_TTL_SECONDS,
        max_entries: int | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._ttl = ttl
        self._max_entries = max_entries
        self._clock = clock
        self._data: dict[str, tuple[float, Any]] = {}

    def __len__(self) -> int:
        return len(self._data)

    def get_or_set(self, key: str, compute: Callable[[], Any]) -> Any:
        now = self._clock()
        hit = self._data.get(key)
        if hit and hit[0] > now:
            return hit[1]
        value = compute()
        self._make_room(key, now)
        self._data[key] = (now + self._ttl, value)
        return value

    def _make_room(self, key: str, now: float) -> None:
        if self._max_entries is None or key in self._data or len(self._data) < self._max_entries:
            return
        for k in [k for k, (expiry, _) in self._data.items() if expiry <= now]:
            del self._data[k]
        if len(self._data) >= self._max_entries:
            del self._data[min(self._data, key=lambda k: self._data[k][0])]

    def clear(self) -> None:
        self._data.clear()


def _jsonable(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime | date):
        return v.isoformat()
    return v


def rows(bq: bigquery.Client, sql: str, params: list[bigquery.ScalarQueryParameter]) -> list[dict]:
    from google.cloud import bigquery

    job = bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params))
    return [{k: _jsonable(v) for k, v in dict(row).items()} for row in job.result()]


def param(name: str, type_name: str, value: Any) -> bigquery.ScalarQueryParameter:
    from google.cloud import bigquery

    return bigquery.ScalarQueryParameter(name, type_name, value)


class Store:
    """The client, the project and the query cache, shared by every domain store."""

    def __init__(self, bq: bigquery.Client, project: str, cache: QueryCache | None = None):
        self.bq = bq
        self.project = project
        self.cache = cache or QueryCache()

    def read(self, sql: str, params: list) -> list[dict]:
        """Uncached rows, for what the app polls or patches into the snapshot."""
        return rows(self.bq, sql, params)

    def cached(self, key: str, sql: str, params: list) -> list[dict]:
        # the SQL is part of the key: a flag that changes the text without a parameter
        # must never share an entry
        cache_key = (
            key
            + "|"
            + hashlib.sha1(sql.encode("utf-8")).hexdigest()[:12]
            + "|"
            + "|".join(
                f"{query_param.name}={getattr(query_param, 'values', None) or getattr(query_param, 'value', None)}"
                for query_param in params
            )
        )
        return self.cache.get_or_set(cache_key, lambda: rows(self.bq, sql, params))

    def run(self, sql: str, params: list) -> None:
        from google.cloud import bigquery

        self.bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params)).result()
