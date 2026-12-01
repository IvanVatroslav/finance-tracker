"""transform job: the daily pipeline after ingest (SPEC section 3, components 4 and 5).

    dbt seed  ->  dbt run staging  ->  categorize (LLM for unknown merchants)  ->  dbt run marts

Runs as its own Cloud Run job; ingest triggers it when it finishes (FT_NEXT_JOB), and the app's
"Sinkroniziraj sada" therefore refreshes the marts too. dbt is called as a subprocess with the
prod target; the project dir and profiles come from DBT_PROJECT_DIR / DBT_PROFILES_DIR (the
image sets both). FT_DBT_RENORMALIZE=1 rewrites counterparty_name_norm in place after a normalizer
change (raw keeps 90 days, so staging is never rebuilt from it).
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import time

from google.cloud import bigquery

from finance_tracker.job_logging import configure_job_logging
from finance_tracker.jobs import categorize

log = logging.getLogger("transform")


def dbt(*args: str, check: bool = True) -> int:
    project_dir = os.environ.get("DBT_PROJECT_DIR", "dbt")
    cmd = [
        sys.executable,
        "-m",
        "dbt.cli.main",
        *args,
        "--project-dir",
        project_dir,
        "--target",
        os.environ.get("DBT_TARGET", "prod"),
    ]
    log.info("dbt %s", " ".join(args))
    started = time.perf_counter()
    returncode = subprocess.run(cmd, check=check).returncode
    log.info(
        "dbt %s finished with %d",
        args[0],
        returncode,
        extra={
            "step": " ".join(args),
            "returncode": returncode,
            "duration_ms": round((time.perf_counter() - started) * 1000),
        },
    )
    return returncode


def main() -> None:
    configure_job_logging()
    project = os.environ["GCP_PROJECT"]
    dbt("seed")
    if os.environ.get("FT_DBT_FULL_REFRESH") == "1":
        # raw keeps 90 days: a full refresh would throw the history away (owner, 2026-09-22)
        raise SystemExit("FT_DBT_FULL_REFRESH is retired; use FT_DBT_RENORMALIZE=1")
    dbt("run", "--select", "staging")
    if os.environ.get("FT_DBT_RENORMALIZE") == "1":
        dbt("run-operation", "renormalize")
    bq = bigquery.Client(project=project, location=os.environ.get("BQ_LOCATION", "EU"))
    try:
        log.info("categorize %s", json.dumps(categorize.run(bq, project)))
    except SystemExit as exc:
        # a failed model batch must not leave the marts stale; report after the run
        log.error("%s", exc)
        dbt("run", "--select", "marts")
        raise
    dbt("run", "--select", "marts")
    # marts are rebuilt from scratch every run: a failing test means bad numbers in the app
    dbt("test")
    # informative (the ingest-not-landed alert lives in Cloud Monitoring); a stale source is logged
    if dbt("source", "freshness", check=False) != 0:
        log.warning("dbt source freshness reported a stale source (see above)")


if __name__ == "__main__":
    main()
