# Existing tools vs. this project (research 2026-09-20)

Question: does a free or open-source tool already do PBZ auto-import + categorization + AI recap?

**Verdict: partial.** Nothing covers PBZ auto-import, rules+LLM categorization AND an AI monthly recap
under this project's constraints (LLM only via Vertex AI in an EU region, aggregates-only prompt,
Croatian output). Two pieces are commodity now (bank sync via Enable Banking, rules-based
categorization); the recap and the data-residency discipline are not.

| Tool | PBZ auto-connect | Cost / hosting | Categorization / AI | T212 / Revolut | Maturity 2026 |
|---|---|---|---|---|---|
| Firefly III + Data Importer | Yes, native Enable Banking (restricted mode works); cron-able | Free, self-host PHP/MySQL | Rules engine; no native AI (maintainer refuses, issue #9753); 3rd-party LLM categorizers; no recap | Revolut via EB; T212 none | Very active |
| Actual Budget (+ actual-ai) | Yes, Enable Banking, labelled experimental, user-triggered sync | Free, self-host | Rules; actual-ai does LLM categorization; no recap | Revolut via EB; T212 none | Active |
| Sure (Maybe fork) | Enable Banking beta; re-sync bug open (#750) | Free AGPL, self-host | LLM categorization + chat (OpenAI-compatible); no recap | Manual | Community-run; Maybe archived 2025-07 |
| open-banking-rails / myfinances | Yes, Enable Banking, scheduled | Free MIT | Closest match: rules -> LLM + monthly AI summary, but LLM called directly (not EU/Vertex) | No | 1-2 stars, single author, no releases |
| Ghostfolio | No bank accounts | Free AGPL | None | T212 via API (T212-Sync-buddy); CSV imports | Active |
| Wallet (BudgetBakers) / Spendee | Salt Edge; PBZ coverage unverified | Paid SaaS, no residency control | Auto-categorization, no recap | Revolut likely | Mature commercial |

Ruled out: YNAB (no Croatia), Monarch (US), Lunch Money (no Croatia), Kresus (no HR module found),
Wallos (subscriptions only), Cashew/Buckets/Budget Zen (manual), Beancount/hledger/Paisa (CSV or a
paid bridge that is itself built on Enable Banking). No Croatian-made PFM with PSD2 sync found.

Nothing handles the PBZ quirk (holder name as creditor, merchant in remittance line 1); Firefly or
Actual would show the owner as payee on every card payment.

**Reuse option:** Firefly III as store + UI with its Enable Banking importer on cron and a
third-party LLM categorizer; keep only the recap custom. Replaces ingest, dbt, categorize and the
consent service; loses BigQuery/dbt (D4), adds PHP hosting, and the PBZ merchant extraction still
has to be built. Decision left to the owner; the current design stands until then.

Worth borrowing: Firefly Data Importer's EB client edge cases, actual-ai's prompt/confidence
approach, T212-Sync-buddy for the Trading 212 backlog item.

Sources: docs.firefly-iii.org/tutorials/data-importer/eb/, github.com/firefly-iii/firefly-iii/issues/9753,
actualbudget.org/docs/advanced/bank-sync/enable-banking/, github.com/sakowicz/actual-ai,
github.com/we-promise/sure (issue #750), github.com/maciejb2k/open-banking-rails,
github.com/marcodonghiaa/myfinances, github.com/dominatos/T212-Sync-buddy,
support.ynab.com/en_us/direct-import-in-europe-Syae1z_A9, support.lunchmoney.app/guides/automatic-imports
