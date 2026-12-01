"""The weekly verdict run (the recap job with FT_RECAP_WEEKLY=1, Mondays after the ingest): for
every user with transactions in the week that just ended, the rule decides chill, usual or over
(recap/weekly.py), the model writes one sentence around the numbers, and the row lands in
recaps.weekly_verdict. One row per (user, week) unless forced. A sentence with a number the facts
do not hold is sent back once, then that user fails; the run fails after the others are done."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from google.cloud import bigquery

from finance_tracker import llm
from finance_tracker.recap.compose import DEFAULT_MODEL, prompt_text
from finance_tracker.recap.number_check import day_and_month, foreign_numbers
from finance_tracker.recap.rows import rounded_rows
from finance_tracker.recap.weekly import load_rows, users_for_week, weekly_facts
from finance_tracker.settings import Settings

log = logging.getLogger("recap.weekly")

PROMPT_PATH = Path(__file__).resolve().parent.parent / "recap" / "prompt_week.md"
SCHEMA = {
    "type": "object",
    "properties": {"sentence": {"type": "string"}},
    "required": ["sentence"],
}
TABLE = "recaps.weekly_verdict"


@dataclass(frozen=True)
class WeekOptions:
    model: str = DEFAULT_MODEL
    region: str | None = None
    is_forced: bool = False
    only_user: str | None = None


def allowed_numbers(facts: dict) -> set[str]:
    """The dates of the week, written as a sentence writes them."""
    return day_and_month(date.fromisoformat(facts["week_start"])) | day_and_month(
        date.fromisoformat(facts["week_end"])
    )


def write_sentence(facts: dict, complete) -> str:
    """One sentence with only the facts' numbers in it. `complete(user)` is the model call."""
    user = json.dumps(facts, ensure_ascii=False)
    for attempt in range(2):
        sentence = (llm.parse_json(complete(user)).get("sentence") or "").strip()
        wrong = foreign_numbers(sentence, facts, allowed_numbers(facts)) if sentence else []
        if sentence and not wrong:
            return sentence
        log.warning(
            "weekly verdict attempt %d refused: empty=%s, unknown numbers=%d",
            attempt + 1,
            not sentence,
            len(wrong),
        )
        user += (
            "\n\nPrethodni odgovor je odbijen. Brojevi kojih nema u ulazu: "
            + json.dumps(wrong, ensure_ascii=False)
            + ". Napiši rečenicu ponovno, samo s brojevima iz ulaza."
        )
    raise RuntimeError("the model kept writing numbers that are not in the facts")


def already_done(
    bq: bigquery.Client, project: str, user_id: str, week: date, model: str, version: str
) -> bool:
    rows = rounded_rows(
        bq,
        f"""
        select count(*) as n from `{project}.{TABLE}`
        where user_id = @user_id and week_start = @week_start and model = @model
          and prompt_version = @version
        """,
        user_id=user_id,
        week_start=week,
        model=model,
        version=version,
    )
    return rows[0]["n"] > 0


def store(bq: bigquery.Client, project: str, row: dict) -> None:
    bq.load_table_from_json(
        [row],
        f"{project}.{TABLE}",
        job_config=bigquery.LoadJobConfig(write_disposition="WRITE_APPEND"),
    ).result()


def run_week(settings: Settings, bq: bigquery.Client, week: date, options: WeekOptions) -> dict:
    system, version = prompt_text(PROMPT_PATH)
    users = users_for_week(bq, settings.project, week)
    if options.only_user:
        users = [candidate for candidate in users if candidate == options.only_user]

    def complete(user: str) -> str:
        return llm.generate(
            settings.project,
            llm.Prompt(system, user, SCHEMA),
            llm.ModelOptions(options.model, options.region, max_tokens=1000, temperature=0.3),
        )

    written = skipped = failed = no_history = 0
    for user_id in users:
        if not options.is_forced and already_done(
            bq, settings.project, user_id, week, options.model, version
        ):
            skipped += 1
            continue
        try:
            facts = weekly_facts(load_rows(bq, settings.project, user_id, week), week)
            if facts is None:
                no_history += 1
                continue
            sentence = write_sentence(facts, complete)
            store(
                bq,
                settings.project,
                {
                    "user_id": user_id,
                    "week_start": week.isoformat(),
                    "verdict": facts["verdict"],
                    "sentence": sentence,
                    "facts_json": facts,
                    "model": options.model,
                    "prompt_version": version,
                    "created_at": datetime.now(UTC).isoformat(),
                },
            )
            written += 1
        except Exception:
            failed += 1
            log.exception("weekly verdict failed for one user")
    summary = {
        "week_start": week.isoformat(),
        "model": options.model,
        "prompt_version": version,
        "users": len(users),
        "written": written,
        "skipped": skipped,
        "no_history": no_history,
        "failed": failed,
    }
    if failed:
        raise SystemExit(f"weekly verdict: {failed} user(s) failed; {json.dumps(summary)}")
    return summary
