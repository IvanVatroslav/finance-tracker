"""One recap run over every user with data in the period: pick the users (the app's one-user
regenerate, the scheduler's slots), skip what is already written, build the facts, let the model
write, check the structure, store. A failed user fails the run after the others are done."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime

from google.cloud import bigquery, storage

from finance_tracker.clock import ZAGREB
from finance_tracker.llm import Authorship
from finance_tracker.recap.compose import DEFAULT_MODEL, compose_month, prompt_text
from finance_tracker.recap.monthly import build_aggregates, users_for_month
from finance_tracker.recap.rows import rounded_rows
from finance_tracker.recap.schedule import RecapSchedule, is_due
from finance_tracker.recap.store import WrittenRecap, already_done, store
from finance_tracker.settings import Settings

log = logging.getLogger("recap")


@dataclass(frozen=True)
class RunOptions:
    model: str = DEFAULT_MODEL
    region: str | None = None
    is_forced: bool = False
    only_user: str | None = None
    is_scheduled_run: bool = False


def user_schedules(bq: bigquery.Client, project: str) -> dict[str, RecapSchedule]:
    return {
        row["user_id"]: RecapSchedule(
            row["recap_rule"], int(row["recap_day"]), int(row["recap_hour"])
        )
        for row in rounded_rows(
            bq,
            f"select user_id, recap_rule, recap_day, recap_hour from `{project}.core.user_settings`",
        )
    }


def run_month(
    settings: Settings, bq: bigquery.Client, gcs: storage.Client, month: date, options: RunOptions
) -> dict:
    model = options.model
    system, version = prompt_text()
    authorship = Authorship(model, version)
    now = datetime.now(UTC)
    users = users_for_month(bq, settings.project, month)
    # the app's "Novi pregled" button regenerates for one user only
    if options.only_user:
        users = [candidate for candidate in users if candidate == options.only_user]
    # the scheduler's runs: only users whose own day and hour this is (recap/schedule.py)
    if options.is_scheduled_run:
        local = now.astimezone(ZAGREB)
        schedules = user_schedules(bq, settings.project)
        users = [
            candidate
            for candidate in users
            if is_due(schedules.get(candidate, RecapSchedule()), local.date(), local.hour)
        ]
    written = skipped = failed = 0
    for user_id in users:
        if not options.is_forced and already_done(bq, settings.project, user_id, month, authorship):
            skipped += 1
            continue
        try:
            aggregates = build_aggregates(bq, settings.project, user_id, month)
            markdown = compose_month(
                settings.project, system, aggregates, model=model, region=options.region
            )
            if "## Ukratko" not in markdown:
                raise RuntimeError("answer does not follow the recap structure")
            store(
                bq,
                gcs,
                settings,
                WrittenRecap(user_id, month, markdown, aggregates, authorship, now),
            )
            written += 1
        except Exception:
            failed += 1
            log.exception("recap failed for one user")
    summary = {
        "month": month.isoformat()[:7],
        "model": model,
        "prompt_version": version,
        "users": len(users),
        "written": written,
        "skipped": skipped,
        "failed": failed,
    }
    if failed:
        raise SystemExit(f"recap: {failed} user(s) failed; {json.dumps(summary)}")
    return summary
