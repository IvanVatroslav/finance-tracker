"""Godišnji pregled, written on demand for one user and one year (the app starts the recap job
with FT_RECAP_YEAR and FT_RECAP_USER). Facts come from the marts; the model writes the sentences;
a sentence with a number the facts do not hold is sent back once, then the run fails loud."""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, date, datetime
from pathlib import Path

from google.cloud import bigquery

from finance_tracker import llm
from finance_tracker.bigquery_io import query_rows
from finance_tracker.recap.compose import DEFAULT_MODEL, prompt_text
from finance_tracker.recap.number_check import unknown_numbers
from finance_tracker.recap.year_cards import CARD_KEYS, cards
from finance_tracker.recap.year_facts import year_facts
from finance_tracker.settings import Settings

log = logging.getLogger("recap.year")

PROMPT_PATH = Path(__file__).resolve().parent.parent / "recap" / "prompt_year.md"
SCHEMA = {
    "type": "object",
    "properties": {
        "cards": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"key": {"type": "string"}, "text": {"type": "string"}},
                "required": ["key", "text"],
            },
        }
    },
    "required": ["cards"],
}


def load(bq: bigquery.Client, project: str, user_id: str, year: int) -> tuple[list, dict]:
    """This year's and last year's transactions, and every month-end bank balance."""
    txns = query_rows(
        bq,
        f"""
        select cast(booking_date as string) as booking_date, category_id, category_name,
               merchant_key, merchant_display, is_person, is_transfer, is_one_off,
               cast(spend as float64) as spend, cast(spend_net as float64) as spend_net,
               cast(income as float64) as income
        from `{project}.marts.transactions_enriched`
        where user_id = @user_id
          and booking_date between date(@year - 1, 1, 1) and date(@year, 12, 31)""",
        user_id=user_id,
        year=year,
    )
    balances = query_rows(
        bq,
        f"""select format_date('%Y-%m', month) as m, cast(balance_end as float64) as balance
            from `{project}.marts.balance_history` where user_id = @user_id""",
        user_id=user_id,
    )
    return txns, {row["m"]: row["balance"] for row in balances}


def write(facts: dict, frame: list[dict], complete) -> list[dict]:
    """The cards with the model's sentences. `complete(user)` is the model call."""
    user = json.dumps({"facts": facts, "cards": frame}, ensure_ascii=False)
    for attempt in range(2):
        answer = llm.parse_json(complete(user))
        texts = {
            card.get("key"): (card.get("text") or "").strip() for card in answer.get("cards") or []
        }
        missing = [key for key in CARD_KEYS if not texts.get(key)]
        wrong = {
            key: unknown_numbers(card_text, facts)
            for key, card_text in texts.items()
            if unknown_numbers(card_text, facts)
        }
        if not missing and not wrong:
            return [{**card, "text": texts[card["key"]]} for card in frame]
        log.warning(
            "yearly recap attempt %d refused: %d missing, %d cards with unknown numbers",
            attempt + 1,
            len(missing),
            len(wrong),
        )
        user += (
            "\n\nPrethodni odgovor je odbijen. Nedostaju kartice: "
            + (", ".join(missing) or "nijedna")
            + ". Brojevi kojih nema u facts: "
            + json.dumps(wrong, ensure_ascii=False)
            + ". Napiši sve kartice ponovno, samo s brojevima iz facts."
        )
    raise RuntimeError("the model kept writing numbers that are not in the facts")


def run_year(settings: Settings, bq: bigquery.Client, year: int, user_id: str) -> dict:
    model = os.environ.get("RECAP_MODEL", DEFAULT_MODEL)
    text, version = prompt_text(PROMPT_PATH)
    txns, balances = load(bq, settings.project, user_id, year)
    if not txns:
        raise SystemExit(f"yearly recap: no transactions in {year} for this user")
    facts = year_facts(txns, balances, year, datetime.now(UTC).date())
    frame = cards(facts)

    def complete(user: str) -> str:
        return llm.generate(
            settings.project,
            llm.Prompt(text, user, SCHEMA),
            llm.ModelOptions(
                model,
                os.environ.get("RECAP_REGION") or None,
                max_tokens=6000,
                temperature=0.3,
                thinking_budget=1024,
            ),
        )

    written = write(facts, frame, complete)
    now = datetime.now(UTC)
    bq.load_table_from_json(
        [
            {
                "user_id": user_id,
                "year": year,
                "cards_json": written,
                "facts_json": facts,
                "model": model,
                "prompt_version": version,
                "created_at": now.isoformat(),
            }
        ],
        f"{settings.project}.recaps.yearly",
        job_config=bigquery.LoadJobConfig(write_disposition="WRITE_APPEND"),
    ).result()
    return {"year": year, "model": model, "prompt_version": version, "cards": len(written)}


def year_from_env(value: str, today: date) -> int:
    year = int(value)
    if not 2000 <= year <= today.year:
        raise SystemExit(f"FT_RECAP_YEAR={value} is not a past or current year")
    return year
