# Finance Tracker: status log

Pulls PBZ transactions automatically, lands them in BigQuery, categorizes them and writes a
monthly spending recap with concrete suggestions, using models on Google's Gemini Enterprise Agent
Platform (formerly Vertex AI; same `aiplatform.googleapis.com` API) in an EU region.
Single user for now, built so multi-user and multi-bank need no schema rewrite.

- Spec and decisions: [docs/SPEC.md](SPEC.md)
- Backlog and the gate before any external user: [docs/BACKLOG.md](BACKLOG.md)
- Working notes for the repo: [CLAUDE.md](../CLAUDE.md)
- Current state and next steps: [docs/HANDOVER.md](HANDOVER.md)
- Design direction ("Tihi izvadak"): [docs/PROJECT.md](PROJECT.md)

## Status

| Milestone | State |
|-----------|-------|
| M0 project setup (GCP, Terraform, Enable Banking app) | applied 2026-09-20 on `your-project-id`: APIs, landing bucket, 5 datasets, 5 service accounts, 2 empty secrets, 5 USD/month budget alert. Missing: per-job IAM, Enable Banking app + keys in the secrets |
| M1 ingestion (consent-service, ingest job) | ingest deployed as Cloud Run job `ingest`, daily 06:00 Europe/Zagreb, verified run 2026-09-20; two PBZ accounts linked, history back to 2023-01 in raw.eb_transactions; failure + consent-expiry alerts by email. Consent service still local-only (re-auth due 2027-03-18) |
| M2 model (dbt marts) | done 2026-09-20: transactions_enriched, monthly_summary, monthly_category, monthly_merchant, recurring, anomalies, 26 checks green, built into the prod datasets |
| M3 app v1 (PWA behind IAP) | deployed 2026-09-20 at https://<your-app-url>, multi-user (each Google account = own user, allowlist admission). Redesign "Tihi izvadak" (docs/PROJECT.md): morning overview (date, data freshness, spend to date with pace and same-span comparison, needs-a-look task, 6-month columns, categories vs 3-month average), day-grouped Transakcije with counts in chips, Analiza (date presets, day/week/month, group by category/merchant/account, stacked columns, table with share and change; Trgovci merged into its merchant tab 2026-09-24), Neobično (with Pretplate and the recurring charges since 2026-09-25), Mjesečni pregled (empty until M5), Postavke with sync polling and consent renewal. Review items 6 and 7 (category suggestions, apply to all from a merchant) wait for M4. |
| M4 categorization (rules, LLM for unknowns, overrides) | done 2026-09-21: normalizer strips PBZ terminal prefixes (`PBZ9KAUFLAND` -> `KAUFLAND`), 61 rules, `categorize` job classifies unknown merchants in batches with a JSON schema (Gemini 2.5 Flash in europe-west1 by default, Claude Haiku 4.5 once the project has partner-model quota) into `core.merchants` with confidence; under 0.6 the transaction stays "Bez kategorije" with the model's suggestion shown in the app. `transform` Cloud Run job (dbt seed + staging, categorize, dbt marts) runs after every ingest. App: suggestion first in the category sheet, "Za sve od ovog trgovca" writes a manual merchant decision. Uncategorized share of spend fell from ~50% to 7-13% per month (September 27%, mostly Keks Pay top-ups and private persons, which wait for an owner decision). |
| M5 recap (job, prompt, Recap screen) | done 2026-09-21: `recap` Cloud Run job (1st of the month 07:00 Zagreb, or `gcloud run jobs execute recap`) builds one aggregates JSON per user from the marts, asks the model (prompt v2, Gemini 2.5 Flash by default) and stores markdown in `recaps.monthly` + GCS; Mjesečni pregled shows it. First real recap generated for August 2026. |
| People | 2026-09-21: category `people` (Osobe) for transfers to and from private persons, Keks Pay top-ups and KEKS*person; Keks Pay credits net against people spend (friends settling a bill); persons never reach the model and never appear in Pregled's top merchants. |
| Instant screens | 2026-09-21: the API serves every read from an in-memory snapshot of the user's marts (loaded once per user, patched on writes, dropped on sync) instead of a BigQuery query per request. |
| Manual entries and own categories | 2026-09-21: "+ unos" on Transakcije writes `raw.manual_transactions` (staging unions provider `manual`), delete from the row's sheet; "Nova kategorija" in the sheets writes `core.user_categories` (view `core.categories_all`). |
| E2E | `cd web && npm run test:e2e`: Playwright scenarios (BDD names, phone + desktop) against the local app, read-only. |

## Setup

    uv sync --group dev
    uv run pytest -q
    cp scripts/pre-push.sh .git/hooks/pre-push.local && chmod +x .git/hooks/pre-push.local

The last line runs the python CI checks (ruff, format, pytest) before every push; good-vibes'
pre-push chains it after its own gates.

GCP project: `your-project-id` (EU only). Terraform and dbt commands are in [CLAUDE.md](../CLAUDE.md).
