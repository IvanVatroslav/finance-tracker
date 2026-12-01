"""categorize job (SPEC section 3 component 5, section 6).

Rules live in the dbt seed core.merchant_rules and are applied by dbt. This job handles what the
rules miss: every normalized counterparty name that no rule matches and core.merchants has not
seen yet is sent, in batches, to a model on the Gemini Enterprise Agent Platform (formerly
Vertex AI, EU region, SPEC D5) and the answer is written to core.merchants with source = 'llm',
the model id, the prompt version and a confidence. marts.transactions_enriched applies the
confidence floor: under CONFIDENCE_FLOOR the transaction stays 'other' and the answer is shown
as a suggestion ("needs a look"). Each name is classified once; re-running is idempotent.

Private persons are not sent anywhere: a counterparty reached only by bank transfer whose name
carries no legal-form or institution token is skipped (their category is the owner's call).

Backends, chosen by CATEGORIZE_MODEL:
  claude-*   Anthropic SDK AnthropicVertex, region CATEGORIZE_REGION (default eu). Needs quota for
             Anthropic models on the platform (request it in the console once).
  gemini-*   REST generateContent with a response schema, region default europe-west1.

Env: GCP_PROJECT, CATEGORIZE_MODEL (default gemini-2.5-flash), CATEGORIZE_REGION,
FT_CATEGORIZE_LIMIT (cap on names per run), FT_CATEGORIZE_DRY_RUN=1 (list candidates, no calls).
Logs counts only, never names (SPEC section 9).
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from google.cloud import bigquery

from finance_tracker import llm
from finance_tracker.job_logging import configure_job_logging

log = logging.getLogger("categorize")

CONFIDENCE_FLOOR = 0.6
BATCH_SIZE = 50
DEFAULT_MODEL = "gemini-2.5-flash"
PROMPT_PATH = Path(__file__).resolve().parent.parent / "categorize" / "prompt.md"

# A transfer counterparty is treated as a business only when its name carries one of these.
# Card payments (no counterparty IBAN) are always businesses. Kept RE2-compatible: it runs in
# BigQuery and in the unit test.
ORG_PATTERN = (
    r"\b(D\.?O\.?O|J\.?D\.?O\.?O|D\.?D|DOO|DD|OBRT|UDRUGA|ZAVOD|HOLDING|BANKA|BANK|LTD|GMBH|KFT|INC"
    r"|CORP|S\.?R\.?O|OY|AG|PLC|LLC|OSIGURANJE|PODRU[ZŽ]|PLINARA|VODOVOD|POREZ|KAMAT[AE]|[CČ]LANARINA"
    r"|NAKNADA|HZZO|HRVATSK[AI]|GRAD|OP[CĆ]INA|MINISTARSTVO|FOND|[SŠ]KOLA|FAKULTET|SVEU[CČ]ILI[SŠ]TE"
    r"|KLUB|CENTAR|SERVIS|TRGOVINA|STUDIO|SALON|ORDINACIJA|POLIKLINIKA|LJEKARNA|APOTEKA|AGENCIJA"
    r"|ZAKLADA|[ZŽ]UPA|CRKVA|VRTI[CĆ]|ODVJETNI[KC]|JAVNI BILJE[ZŽ]NIK|TRANSFERWISE|WISE|REVOLUT"
    r"|PAYPAL|POVRAT|TRADING)\b"
)


def prompt_text() -> tuple[str, str]:
    """(prompt body, prompt_version) from categorize/prompt.md; the version is in line 1."""
    text = PROMPT_PATH.read_text(encoding="utf-8")
    match = re.search(r"prompt_version:\s*(\S+)", text.splitlines()[0])
    if not match:
        raise RuntimeError("categorize/prompt.md must carry prompt_version in line 1")
    return text, match.group(1)


@dataclass(frozen=True)
class Candidate:
    name: str
    txn_count: int
    card_count: int
    debit_count: int

    def as_input(self) -> dict:
        return {
            "name": self.name,
            "transactions": self.txn_count,
            "kind": "card" if self.card_count * 2 >= self.txn_count else "transfer",
            "money": "out" if self.debit_count * 2 >= self.txn_count else "in",
        }


def candidates(bq: bigquery.Client, project: str, limit: int | None = None) -> list[Candidate]:
    """Names no rule matches and core.merchants has not seen, businesses only, busiest first."""
    sql = f"""
        with t as (
            select counterparty_name_norm as name,
                   counterparty_iban is null as is_card,
                   amount < 0 as is_debit
            from `{project}.staging.transactions`
            where counterparty_name_norm is not null
        ),
        agg as (
            select name, count(*) as txn_count, countif(is_card) as card_count,
                   countif(is_debit) as debit_count
            from t
            group by name
        ),
        -- BigQuery cannot anti-join on a regexp condition, so rule hits are listed first
        rule_hits as (
            select distinct a.name
            from agg a
            join `{project}.core.merchant_rules` r on regexp_contains(a.name, r.pattern)
        )
        select a.*
        from agg a
        where a.name not in (select name from rule_hits)
          and a.name not in (select merchant_key from `{project}.core.merchants`)
          and (a.card_count > 0 or regexp_contains(a.name, @org_pattern))
        order by a.txn_count desc, a.name
        {"limit @limit" if limit else ""}
    """
    params = [bigquery.ScalarQueryParameter("org_pattern", "STRING", ORG_PATTERN)]
    if limit:
        params.append(bigquery.ScalarQueryParameter("limit", "INT64", limit))
    rows = bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params)).result()
    return [
        Candidate(
            row["name"], int(row["txn_count"]), int(row["card_count"]), int(row["debit_count"])
        )
        for row in rows
    ]


def category_ids(bq: bigquery.Client, project: str) -> list[str]:
    return [
        row["category_id"]
        for row in bq.query(
            f"select category_id from `{project}.core.categories` order by category_id"
        ).result()
    ]


def batches(items: list, size: int = BATCH_SIZE) -> list[list]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def response_schema(categories: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "results": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "display_name": {"type": "string"},
                        "category_id": {"type": "string", "enum": categories},
                        "confidence": {"type": "number"},
                    },
                    "required": ["name", "display_name", "category_id", "confidence"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["results"],
        "additionalProperties": False,
    }


def validate_results(
    raw: dict, batch: list[Candidate], categories: list[str]
) -> tuple[list[dict], int]:
    """One clean row per candidate. Missing or invalid answers become 'other' with confidence 0
    so the name is never sent again; the app shows them under 'needs a look'.
    Returns (rows, invalid_count)."""
    by_name: dict[str, dict] = {}
    for result in raw.get("results", []) if isinstance(raw, dict) else []:
        if isinstance(result, dict) and isinstance(result.get("name"), str):
            by_name.setdefault(result["name"], result)
    rows, invalid = [], 0
    for candidate in batch:
        result = by_name.get(candidate.name)
        category_id = result.get("category_id") if result else None
        try:
            confidence = float(result.get("confidence")) if result else 0.0
        except (TypeError, ValueError):
            confidence = 0.0
        if result is None or category_id not in categories or not (0.0 <= confidence <= 1.0):
            invalid += 1
            category_id, confidence = "other", 0.0
        display = (result or {}).get("display_name")
        display = display.strip() if isinstance(display, str) and display.strip() else None
        rows.append(
            {
                "merchant_key": candidate.name,
                "display_name": display,
                "category_id": category_id,
                "confidence": round(confidence, 3),
            }
        )
    return rows, invalid


# ---- model call ---------------------------------------------------------------------------


class Classifier:
    """One batch in, validated JSON out, through finance_tracker.llm (Claude or Gemini)."""

    def __init__(self, project: str, model: str, region: str | None, system: str):
        self.project, self.model, self.system = project, model, system
        self.region = region or llm.default_region(model)

    def classify(self, batch: list[Candidate], categories: list[str]) -> dict:
        user = json.dumps([candidate.as_input() for candidate in batch], ensure_ascii=False)
        text = llm.generate(
            self.project,
            llm.Prompt(self.system, user, response_schema(categories)),
            llm.ModelOptions(self.model, self.region),
        )
        return llm.parse_json(text)


# ---- job ----------------------------------------------------------------------------------


def write_merchants(
    bq: bigquery.Client, project: str, rows: list[dict], authorship: llm.Authorship, now: datetime
) -> None:
    if not rows:
        return
    payload = [
        {
            **row,
            "source": "llm",
            "classified_at": now.isoformat(),
            "model": authorship.model,
            "prompt_version": authorship.prompt_version,
        }
        for row in rows
    ]
    bq.load_table_from_json(
        payload,
        f"{project}.core.merchants",
        job_config=bigquery.LoadJobConfig(write_disposition="WRITE_APPEND"),
    ).result()


def run(bq: bigquery.Client, project: str, *, is_dry_run: bool = False) -> dict:
    model = os.environ.get("CATEGORIZE_MODEL", DEFAULT_MODEL)
    limit = int(os.environ.get("FT_CATEGORIZE_LIMIT") or 0) or None
    system, version = prompt_text()
    cats = category_ids(bq, project)
    todo = candidates(bq, project, limit)
    summary = {"model": model, "prompt_version": version, "candidates": len(todo)}
    if is_dry_run or not todo:
        summary["dry_run"] = is_dry_run
        return summary

    clf = Classifier(project, model, os.environ.get("CATEGORIZE_REGION"), system)
    authorship = llm.Authorship(model, version)
    now = datetime.now(UTC)
    written = invalid = low = failed_batches = 0
    for batch in batches(todo):
        try:
            raw = clf.classify(batch, cats)
        except Exception:
            failed_batches += 1
            log.exception("model call failed for a batch of %d", len(batch))
            continue
        rows, bad = validate_results(raw, batch, cats)
        write_merchants(bq, project, rows, authorship, now)
        written += len(rows)
        invalid += bad
        low += sum(1 for row in rows if row["confidence"] < CONFIDENCE_FLOOR)
    summary.update(
        {
            "written": written,
            "invalid": invalid,
            "low_confidence": low,
            "failed_batches": failed_batches,
        }
    )
    if failed_batches:
        raise SystemExit(f"categorize: {failed_batches} batch(es) failed; {json.dumps(summary)}")
    return summary


def main() -> None:
    configure_job_logging()
    project = os.environ.get("GCP_PROJECT")
    if not project:
        raise RuntimeError("environment variable GCP_PROJECT is required")
    bq = bigquery.Client(project=project, location=os.environ.get("BQ_LOCATION", "EU"))
    is_dry_run = os.environ.get("FT_CATEGORIZE_DRY_RUN") == "1"
    log.info("categorize %s", json.dumps(run(bq, project, is_dry_run=is_dry_run)))


if __name__ == "__main__":
    main()
