"""The BDD environment in your-dev-project-id (owner 2026-09-23): the same datasets as prod, the
same table shapes, invented data from tests/fixtures/dev_data.py, marts built by dbt from it.

    uv run python scripts/dev_env.py bootstrap   # datasets + empty tables copied from prod
    uv run python scripts/dev_env.py seed        # empty them, load the fixtures, run dbt

Runs with ADC (the app's service account, which holds bigquery.admin in the dev project only).
Refuses to touch any project but the dev one."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from google.cloud import bigquery

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.fixtures.dev_data import tables

PROD = "your-project-id"
DEV = "your-dev-project-id"
COPIED = ("raw", "core", "recaps")  # written by jobs and the app; dbt builds staging and marts
BUILT = ("staging", "marts")
DBT_SEEDS = {"core.categories", "core.merchant_rules"}
# columns added to tables.tf after the dev tables were copied (bootstrap never alters a table);
# additive and idempotent, so every seed runs them
ADDED_COLUMNS = {
    "core.accounts": [("last_sync_error_at", "TIMESTAMP"), ("last_sync_error_reason", "STRING")],
}


def _client() -> bigquery.Client:
    client = bigquery.Client(project=DEV, location="EU")
    if client.project != DEV:
        raise SystemExit(f"refusing to run against {client.project}, only {DEV}")
    return client


def _add_columns(dev: bigquery.Client) -> None:
    for name, columns in ADDED_COLUMNS.items():
        additions = ", ".join(
            f"add column if not exists {column} {kind}" for column, kind in columns
        )
        dev.query(f"alter table `{DEV}.{name}` {additions}").result()


def bootstrap() -> None:
    dev, prod = _client(), bigquery.Client(project=PROD, location="EU")
    for dataset_name in (*COPIED, *BUILT):
        dataset = bigquery.Dataset(f"{DEV}.{dataset_name}")
        dataset.location = "EU"
        dev.create_dataset(dataset, exists_ok=True)
    for dataset_name in COPIED:
        for item in prod.list_tables(f"{PROD}.{dataset_name}"):
            name = f"{dataset_name}.{item.table_id}"
            if item.table_type != "TABLE" or name in DBT_SEEDS:
                continue
            source_table = prod.get_table(f"{PROD}.{name}")
            table = bigquery.Table(f"{DEV}.{name}", schema=source_table.schema)
            table.time_partitioning = source_table.time_partitioning
            table.clustering_fields = source_table.clustering_fields
            dev.create_table(table, exists_ok=True)
            print("table", name)


def seed(today: date | None = None) -> None:
    dev = _client()
    _add_columns(dev)
    rows = tables(today or datetime.now(ZoneInfo("Europe/Zagreb")).date())
    for dataset_name in COPIED:
        for item in dev.list_tables(f"{DEV}.{dataset_name}"):
            name = f"{dataset_name}.{item.table_id}"
            if item.table_type != "TABLE" or name in DBT_SEEDS:
                continue
            dev.query(f"truncate table `{DEV}.{name}`").result()
            if rows.get(name):
                table = dev.get_table(f"{DEV}.{name}")
                job = dev.load_table_from_json(
                    rows[name],
                    table,
                    job_config=bigquery.LoadJobConfig(
                        schema=table.schema, write_disposition="WRITE_APPEND"
                    ),
                )
                job.result()
                print("loaded", name, len(rows[name]))
    # staging is incremental: a fresh environment starts from nothing
    for dataset_name in BUILT:
        for item in dev.list_tables(f"{DEV}.{dataset_name}"):
            dev.delete_table(f"{DEV}.{dataset_name}.{item.table_id}")
    env = {**os.environ, "GCP_PROJECT": DEV}
    for cmd in (["dbt", "seed", "--target", "prod"], ["dbt", "run", "--target", "prod"]):
        subprocess.run(["uv", "run", *cmd], cwd=ROOT / "dbt", env=env, check=True)


if __name__ == "__main__":
    commands = {"bootstrap": bootstrap, "seed": seed}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise SystemExit(f"usage: dev_env.py {'|'.join(commands)}")
    commands[sys.argv[1]]()
