# Financier

A personal finance app on my own bank data. It pulls transactions from PBZ every morning through open banking, models them in BigQuery, sorts every payment into a category and writes a monthly recap with concrete suggestions. It runs on GCP in an EU region, and the app is a phone-first web app in Croatian.

I use it daily. It is single-user by policy and multi-user by design: every Google account is its own user with its own banks and data, and admission is an allowlist until the security gate below is passed.

## How it works

- **Ingest.** A Cloud Run job pulls new transactions daily through Enable Banking and lands the raw payloads unchanged. A failed run and a bank consent about to expire each send an email.
- **Model.** dbt builds staging, core and mart layers: enriched transactions, monthly summaries, recurring charges, anomalies. Raw stays raw, so every number can be rebuilt.
- **Categorize.** A normalizer strips the bank's terminal prefixes, 65 rules catch the known merchants, and an LLM classifies the unknown ones in batches against a JSON schema. Below 0.6 confidence a payment stays uncategorized and the app shows the model's guess for one tap to accept. Transfers to private people never reach the model. Uncategorized spend fell from about half to 7-13 % a month.
- **Recap.** Once a month, on the day and hour each user picked, a job builds one aggregates file per user from the marts and asks the model for the month's story and what to change. The model sees totals, never transactions.
- **App.** FastAPI behind Identity-Aware Proxy. Reads come from an in-memory snapshot of the user's marts, patched on writes, so screens open instantly instead of querying BigQuery per request.

## What I took seriously

- **Infrastructure is code.** Terraform for the project, datasets, service accounts, jobs and budget alert. One service account per job, each with only the access its job needs.
- **The owner is not a reader.** Audit logs and an alert on any human read of financial data. Making it impossible, not just visible, needs an organization-level deny policy; that is the first item of the gate before a second user, written up in [docs/BACKLOG.md](docs/BACKLOG.md).
- **Tests run the real app.** Gherkin journeys in Croatian drive the app in a phone-sized browser, against a dev project seeded with invented data.

## Setup

    uv sync --group dev
    uv run pytest -q

Terraform and dbt commands are in [CLAUDE.md](CLAUDE.md). The spec and its decisions are in [docs/SPEC.md](docs/SPEC.md), the milestone log in [docs/STATUS.md](docs/STATUS.md).
