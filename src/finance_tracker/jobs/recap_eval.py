"""Recap prompt eval (BACKLOG Up next 3): before a prompt change, run the current prompt over a
fixed set of months and diff against the last accepted text, with the mechanical checks the
reviews asked for. Writes nothing to BigQuery or GCS.

    GCP_PROJECT=... uv run python -m finance_tracker.jobs.recap_eval            # months in evals/months.txt
    uv run python -m finance_tracker.jobs.recap_eval --accept                    # store today's output as the baseline

Outputs land in evals/<month>.md (current) and evals/<month>.accepted.md (baseline); the report
is evals/REPORT.md. Cheap model only (Gemini Flash), a few cents per run."""

from __future__ import annotations

import difflib
import os
import re
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from google.cloud import bigquery

from finance_tracker.recap.compose import DEFAULT_MODEL, compose_month, prompt_text
from finance_tracker.recap.monthly import build_aggregates
from finance_tracker.settings import Settings

# the repo's evals/ locally; FT_EVALS_DIR in the jobs image (the package is not editable there)
EVALS = Path(os.environ.get("FT_EVALS_DIR") or Path(__file__).resolve().parents[3] / "evals")
SECTIONS = [
    "## Ukratko",
    "## Što se pomaknulo",
    "## Ponavljajući troškovi",
    "## Anomalije",
    "## 3 konkretne akcije",
]


def _style_slips(markdown: str) -> list[str]:
    """Number, date and name formats the prompt forbids."""
    out = []
    if re.search(r"\d+%", markdown):
        out.append('percent without a space ("86%")')
    if re.search(r"\d,\d\d €", markdown):
        out.append("cents in an amount")
    if re.search(r"\d{4}-\d{2}-\d{2}", markdown):
        out.append("ISO date")
    if "TL;DR" in markdown:
        out.append("TL;DR")
    if re.search(r"kategoriji Osobe.*[A-ZČĆŠŽĐ][a-zčćšžđ]+ [A-ZČĆŠŽĐ][a-zčćšžđ]+", markdown):
        out.append("a person's name next to Osobe")
    return out


def _content_slips(markdown: str, aggregates: dict) -> list[str]:
    """What the reviews caught in the text itself: stale sections, repetition, grammar."""
    out = []
    if "## Treba pogledati" in markdown and aggregates["uncategorized"]["count"] == 0:
        out.append("Treba pogledati section although everything is sorted")
    lines = [line.strip() for line in markdown.splitlines() if line.strip().startswith("-")]
    tails = [line[-40:] for line in lines]
    if len(tails) - len(set(tails)) >= 3:
        out.append("three or more list items end with the same words")
    if re.search(r"^- Osobe:", markdown, re.MULTILINE):
        out.append("Osobe listed under Što se pomaknulo (the prompt says skip it)")
    for match in re.finditer(
        r"na (Restorani i kafići|Namirnice|Gorivo|Pretplate|Zdravlje|Kupovina)\b", markdown
    ):
        out.append(f"nominative after 'na': {match.group(0)}")
    return out


def checks(markdown: str, aggregates: dict) -> list[str]:
    """Mechanical expectations from the prompt and the UX reviews; each failure is one line."""
    missing = [f"missing section {section}" for section in SECTIONS if section not in markdown]
    return [*missing, *_style_slips(markdown), *_content_slips(markdown, aggregates)]


def main() -> None:
    should_accept = "--accept" in sys.argv
    settings = Settings.from_env()
    bq = bigquery.Client(project=settings.project, location=settings.bq_location)
    months = [
        line.strip()
        for line in (EVALS / "months.txt").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    user_id = os.environ["FT_EVAL_USER"]
    system, version = prompt_text()
    model = os.environ.get("RECAP_MODEL", DEFAULT_MODEL)
    report = [f"# Recap eval, prompt {version}, {model}, {datetime.now(UTC).date()}", ""]
    for month_text in months:
        month = date.fromisoformat(month_text + "-01")
        aggregates = build_aggregates(bq, settings.project, user_id, month)
        markdown = compose_month(
            settings.project,
            system,
            aggregates,
            model=model,
            region=os.environ.get("RECAP_REGION") or None,
        )
        (EVALS / f"{month_text}.md").write_text(markdown, encoding="utf-8")
        fails = checks(markdown, aggregates)
        base = EVALS / f"{month_text}.accepted.md"
        report.append(f"## {month_text}: {'OK' if not fails else f'{len(fails)} check(s) failed'}")
        report.extend(f"- {failure}" for failure in fails)
        if base.exists() and not should_accept:
            diff = list(
                difflib.unified_diff(
                    base.read_text(encoding="utf-8").splitlines(),
                    markdown.splitlines(),
                    "accepted",
                    "current",
                    lineterm="",
                    n=1,
                )
            )
            changed = sum(1 for line in diff if line[:1] in "+-" and line[:3] not in ("+++", "---"))
            report.append(f"- {changed} changed line(s) vs accepted")
            report.extend("      " + line for line in diff[:80])
        if should_accept:
            base.write_text(markdown, encoding="utf-8")
            report.append("- accepted as the new baseline")
        report.append("")
    (EVALS / "REPORT.md").write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))
    # in the cloud (no model access from a laptop, gate 0) the outputs go to the landing bucket
    prefix = os.environ.get("FT_EVAL_UPLOAD")
    if prefix:
        from google.cloud import storage

        bucket = storage.Client(project=settings.project).bucket(settings.landing_bucket)
        for path in EVALS.glob("*.md"):
            bucket.blob(f"{prefix}/{path.name}").upload_from_filename(str(path))
        print(f"uploaded to gs://{settings.landing_bucket}/{prefix}/")


if __name__ == "__main__":
    main()
