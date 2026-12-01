"""recap job (SPEC section 3 component 6, section 7). Monthly, on each user's day and hour.

For every user with data in the target month (default: the previous month, FT_RECAP_MONTH=YYYY-MM
overrides): build one aggregates JSON from marts.* (recap/monthly.py), send it with
recap/prompt.md to a model on the platform (SPEC D5, D6: aggregates only, never raw transactions),
store the markdown in recaps.monthly and gs://<landing>/recaps/<user_id>/<yyyy-mm>.md
(recap/store.py). The loop is recap/runs.py; this module turns the env into calls.

A recap for (user, month, model, prompt_version) is written once; FT_RECAP_FORCE=1 writes again.
Env: GCP_PROJECT, LANDING_BUCKET, RECAP_MODEL (default gemini-2.5-flash), RECAP_REGION,
FT_RECAP_USER (one user), FT_RECAP_SLOT=1 (only users whose day and hour it is).
Logs counts only.

FT_RECAP_YEAR (with FT_RECAP_USER) writes a yearly recap (jobs/recap_year.py); FT_RECAP_EVAL=1
runs the prompt eval (jobs/recap_eval.py); FT_RECAP_WEEKLY=1 writes the weekly verdict for the
week that just ended (jobs/recap_weekly.py; FT_RECAP_WEEK=YYYY-MM-DD, a Monday, overrides).
"""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, date, datetime

from google.cloud import bigquery, storage

from finance_tracker.job_logging import configure_job_logging
from finance_tracker.recap.compose import DEFAULT_MODEL
from finance_tracker.recap.monthly import previous_month
from finance_tracker.recap.runs import RunOptions, run_month
from finance_tracker.settings import Settings

log = logging.getLogger("recap")


def options_from_env() -> RunOptions:
    return RunOptions(
        model=os.environ.get("RECAP_MODEL", DEFAULT_MODEL),
        region=os.environ.get("RECAP_REGION") or None,
        is_forced=os.environ.get("FT_RECAP_FORCE") == "1",
        only_user=os.environ.get("FT_RECAP_USER"),
        is_scheduled_run=os.environ.get("FT_RECAP_SLOT") == "1",
    )


def main() -> None:
    configure_job_logging()
    settings = Settings.from_env()
    bq = bigquery.Client(project=settings.project, location=settings.bq_location)
    gcs = storage.Client(project=settings.project)
    if os.environ.get("FT_RECAP_EVAL") == "1":
        from finance_tracker.jobs import recap_eval

        recap_eval.main()
        return
    year = os.environ.get("FT_RECAP_YEAR")
    if year:
        from finance_tracker.jobs import recap_year

        user_id = os.environ.get("FT_RECAP_USER")
        if not user_id:
            raise SystemExit(
                "FT_RECAP_YEAR needs FT_RECAP_USER: a yearly recap is written on demand"
            )
        target_year = recap_year.year_from_env(year, datetime.now(UTC).date())
        log.info(
            "yearly recap %s", json.dumps(recap_year.run_year(settings, bq, target_year, user_id))
        )
        return
    if os.environ.get("FT_RECAP_WEEKLY") == "1":
        from finance_tracker.clock import today_in_zagreb
        from finance_tracker.jobs import recap_weekly
        from finance_tracker.recap.weekly import last_week

        week_override = os.environ.get("FT_RECAP_WEEK")
        week = date.fromisoformat(week_override) if week_override else last_week(today_in_zagreb())
        if week.weekday() != 0:
            raise SystemExit(f"FT_RECAP_WEEK={week_override} is not a Monday")
        week_options = recap_weekly.WeekOptions(
            model=os.environ.get("RECAP_MODEL", DEFAULT_MODEL),
            region=os.environ.get("RECAP_REGION") or None,
            is_forced=os.environ.get("FT_RECAP_FORCE") == "1",
            only_user=os.environ.get("FT_RECAP_USER"),
        )
        log.info(
            "weekly verdict %s", json.dumps(recap_weekly.run_week(settings, bq, week, week_options))
        )
        return
    override = os.environ.get("FT_RECAP_MONTH")
    month = (
        date.fromisoformat(override + "-01")
        if override
        else previous_month(datetime.now(UTC).date())
    )
    log.info("recap %s", json.dumps(run_month(settings, bq, gcs, month, options_from_env())))


if __name__ == "__main__":
    main()
