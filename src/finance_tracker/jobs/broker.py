"""broker job: one snapshot of the Trading 212 account into raw.broker_positions.

Daily after the bank ingest, for every user who connected a broker in Postavke: the key lives in
that user's own Secret Manager secret (finance_tracker.brokers), which only this job can read.
One snapshot row per user per run plus whatever filled orders and paid dividends are new in
raw.broker_events. Read-only endpoints, never an order. Logs counts only, never a key.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime

from google.cloud import bigquery

from finance_tracker import brokers
from finance_tracker.adapters.trading212 import (
    DEMO_BASE,
    LIVE_BASE,
    Trading212Client,
    history,
    snapshot,
)
from finance_tracker.job_logging import configure_job_logging
from finance_tracker.settings import Settings

log = logging.getLogger("broker")


def _known_event_ids(bq: bigquery.Client, project: str, user_id: str) -> set[str]:
    rows = bq.query(
        f"select event_id from `{project}.raw.broker_events` where user_id = @user_id",
        job_config=bigquery.QueryJobConfig(
            query_parameters=[bigquery.ScalarQueryParameter("user_id", "STRING", user_id)]
        ),
    ).result()
    return {row["event_id"] for row in rows}


def _append(bq: bigquery.Client, project: str, table: str, rows: list[dict]) -> None:
    if not rows:
        return
    bq.load_table_from_json(
        rows,
        f"{project}.raw.{table}",
        job_config=bigquery.LoadJobConfig(write_disposition="WRITE_APPEND"),
    ).result()


def main() -> None:
    configure_job_logging()
    settings = Settings.from_env()
    bq = bigquery.Client(project=settings.project, location=settings.bq_location)
    base = DEMO_BASE if os.environ.get("T212_DEMO") == "1" else LIVE_BASE
    users = brokers.connected_users(bq, settings.project)
    only = os.environ.get("FT_BROKER_USER")
    if only:
        users = [candidate for candidate in users if candidate == only]
    written = failed = 0
    for user_id in users:
        try:
            key, secret = brokers.read_key(settings.project, user_id)
            client = Trading212Client(key, secret, base_url=base)
            row = snapshot(client, user_id, datetime.now(UTC))
            _append(bq, settings.project, "broker_positions", [row])
            events = history(client, user_id, _known_event_ids(bq, settings.project, user_id))
            _append(bq, settings.project, "broker_events", events)
            written += 1
        except Exception:
            failed += 1
            log.exception("broker snapshot failed for one user")
    log.info("broker %s", json.dumps({"users": len(users), "written": written, "failed": failed}))
    if failed:
        raise SystemExit(f"broker: {failed} user(s) failed")


if __name__ == "__main__":
    main()
