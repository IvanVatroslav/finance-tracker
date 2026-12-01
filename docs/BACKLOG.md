# Finance Tracker: Backlog

Status: v3, 2026-09-25 (pruned; see docs/HANDOVER.md for the current state). Ranked within each section. Tags: `[security]` `[product]` `[data]` `[legal]` `[ops]`.

## Gate: before the first external user

Nothing below this line ships to anyone other than Ivan until every item in this block is done. No exceptions, no "just one friend".

State on 2026-09-21 (owner asked "could I see anything concrete with two users?"): yes, everything.
Separation exists only in the app (every query filtered by `user_id`), not in the data. The project
owner can open BigQuery and read the second user's raw transactions (counterparty names, IBANs,
remittance text, amounts), `core.accounts.holder_name`, the recap text, and `user_id` is
`sha256(email)[:20]`, a pseudonym that anyone with the e-mail recomputes in a second. Concretely,
in this order, with the file or resource to touch:

0. `[security]` PARTLY DONE 2026-09-21 night (admin roles without data reads, audit logs, alert on
   human reads, break-glass SA; see HANDOVER "Gate 0"). BLOCKED on Google: a project without an
   organization must keep a human owner (removing the last one fails with INVALID_ARGUMENT even
   with a service-account owner in place), and IAM deny policies need an organization too. So the
   owner can still read data; today it is only visible (audit + mail), not impossible. Real fix:
   create a free Cloud Identity organization for a domain the owner controls, move the project
   under it, then a deny policy on `bigquery.tables.getData` for the human, and drop roles/owner.
   **Owner is not a reader.** Remove `roles/bigquery.dataViewer` / `owner` data access
   from the human account on `raw`, `staging`, `core`, `marts`, `recaps`; keep `bigquery.jobUser`
   for admin and grant data access only to the job service accounts (`infra/terraform/main.tf`
   IAM). Break-glass: a separate admin account with alerting on use. Same for the landing bucket
   (`recaps/`, `eb/` prefixes hold raw payloads) and Secret Manager.
1. `[security]` **Pseudonymization at the boundary.** `user_id` becomes a random id
   (`core.users.user_id` = uuid, minted at first sign-in) and the mapping e-mail -> user_id lives
   in a separate dataset `identity` (or Firestore) under its own KMS key that the app SA can read
   and the job SAs cannot; `auth.user_id_for` (`src/finance_tracker/app/auth.py`) looks it up
   instead of hashing. Migrate the owner's rows. `holder_name` and full IBAN leave `core.accounts`
   (identity dataset only); `iban_masked` stays. `raw.eb_transactions.payload` keeps counterparty
   IBAN and free text: partition-expire raw after 90 days once staging is rebuilt from it, and drop
   `counterparty_iban` from `staging.transactions` once `is_internal_transfer` reads a masked form.
2. `[security]` **CMEK.** Cloud KMS keys (EU, rotation 90 d) on every BigQuery dataset, the landing
   bucket, Secret Manager secrets and the identity store (`infra/terraform/tables.tf`, `main.tf`).
3. `[security]` **Row-level security** by `user_id` on every user-scoped table, policy applied to
   the app SA (which impersonates nobody, so it needs a filter that comes from the request: the app
   passes `@user_id` and the policy checks `SESSION_USER()` per job SA; simplest: one authorized
   view per table filtered by `user_id` and the app SA reads only views). Policy tags on
   `counterparty_name`, `remittance_info`, `holder_name`.
4. `[security]` **Per-job service accounts, minimal roles**, separate prod/dev projects (dev on
   scrubbed data only), Workload Identity, no human keys. `scripts/dev_app.cmd` against prod
   BigQuery stops being allowed.
5. `[security]` **VPC Service Controls** perimeter around BigQuery, GCS, KMS, Secret Manager.
6. `[security]` **Data Access audit logs** on BigQuery and GCS with an alert on any read by a human
   principal; logs checked for PII (`log.info` lines in `ingest.py`, `app/main.py` must never carry
   names or IBANs: today they log counts only, keep it so).
7. `[security]` **LLM boundary re-verified**: `categorize` sends business names only (`ORG_PATTERN`
   test), `recap` sends aggregates without persons (prompt v4 + SQL filter, 2026-09-21); add a test
   that fails if an aggregate JSON contains a person name or an IBAN.
8. `[legal]` DPIA (financial data = high risk), Enable Banking commercial contract + DPA + KYB (the
   restricted app covers only the owner's own accounts), Croatian legal opinion on the TSP/agent
   position, privacy policy + terms + complaints procedure, GDPR art. 15/17 endpoints (export and
   delete a user: `DELETE /api/me` cascading raw -> marts -> recaps -> GCS -> identity), retention
   24 months, deletion of closed users automated.
9. `[security]` End-user auth stays IAP (Google) for friends; Identity Platform with MFA only if
   the product goes public. Cloud Armor + rate limit on the service.
10. `[ops]` Incident runbook, backup/restore tested (BigQuery snapshots + bucket versioning), one
    named on-call contact (the owner).
11. `[ops]` A second user is onboarded only into the separate prod project, never into
    your-project-id as it is today.

Estimate: 0-3 are two to three working days; 4-7 another two; 8 depends on the lawyer and Enable
Banking. Until 0-3 and 8 are done the app is single-user in practice.

## Investments and brokers (owner request 2026-09-20, extra feature, after MVP)

1. `[product]` Open: Analiza's "Stanje" measure with a broker line - it needs more than the few
   snapshots that exist today, so pick it up once a week of daily runs has landed.
2. `[product]` Revolut as a bank: see Banks 3 (started 2026-10-01). It also covers the Revolut card
   spend that currently only appears as a top-up transfer from PBZ.
3. `[product]` Other brokers on demand (Interactive Brokers Flex queries, Finax, Degiro CSV).
   Common contract: `raw.broker_positions` (as_of, instrument, quantity, price, currency, value) and
   `raw.broker_cash_movements`; net worth line in the recap = bank balances + broker value.
5. `[legal]` Broker data is not PSD2; API keys are the owner's own credentials and stay in
   Secret Manager. For other users this needs the same gate as bank data.
6. `[product]` CFD account (owner, 2026-09-22: "moze se radit cdf, to cu iduce dodat za 212"). Read it
   the same way as Invest: value, open positions, realized and unrealized P/L, and the funding moves
   between the Invest and the CFD wallet, so net worth stays one number. First check what the public
   API actually exposes: the documented v0 endpoints are equity-only, so the CFD account may need a
   different endpoint or may not be readable at all - verify against docs.trading212.com before
   promising the screen. Leverage means the value can go negative; the recap line must survive that.
7. `[product]` NOT this app: placing orders. The owner asked whether Claude could trade for him;
   the agent does not execute trades, transfers or any other financial transaction, and the T212 key
   is asked for read-only on purpose. What is in scope: reading the positions, the numbers, alerts on
   moves, and writing down what the owner decides himself.

## Postavke

1. `[product]` Account picker when a bank has many accounts (only two today), and per-account colours.

## Security

1. `[security]` Left for the owner: remove `roles/editor` from the default compute SA (it can act as
   `ft-broker` and read the broker key); the agent's permission mode refuses a project IAM removal:

       gcloud projects remove-iam-policy-binding your-project-id --member=serviceAccount:<project-number>-compute@developer.gserviceaccount.com --role=roles/editor --condition=None

   Then run one build to prove it (`gcloud builds submit --region europe-west3 --config cloudbuild.app.yaml .`).
   Rollback if a build fails: the same command with `add-iam-policy-binding`.
2. `[security]` Penetration test before public launch.
3. `[security]` Signed images, Binary Authorization for the jobs/app images.
4. `[security]` Secret rotation schedule for Enable Banking keys and delivery credentials.

## Tests

1. `[test]` Run the audit harness (`web/e2e`) on dev data too, not just real prod data.

## Native mobile app (owner, 2026-09-22: "I don't want a page on the phone, I want an app; the PWA is fine for now")

1. `[product]` Decide the shape. Three routes, each keeps the FastAPI backend and the marts as they are:
   (a) **Capacitor wrapper** around the existing SvelteKit build: one codebase, real app icon and
   splash, native push (APNs/FCM), biometric unlock, App Store / Play listing;
   the UI stays a webview, so scroll and gestures are 95 % native, not 100 %.
   (b) **Native rewrite** (SwiftUI / Kotlin, or one Flutter / React Native codebase): the best feel,
   widgets and Face ID for free, but every screen is written twice (web stays for desktop) and each
   change ships through review.
   (c) **Stay a PWA** (installed-app polish already shipped: splash, pull-to-refresh, haptics, icons).
   Cost driver, not code: Apple developer account 99 USD/year, Google Play 25 USD once, and an app
   that reads bank data needs its own privacy review in both stores. The gate before a second user
   (this file's "Gate" section) applies to a store listing too.

## Up next

1. `[ops]` Requested 2026-09-21 (Case 2caa6c89, 0 -> 30/min for claude-haiku-4-5); waiting for Google.
   Request partner-model quota for Anthropic models on the Gemini Enterprise Agent Platform (EU),
   then set `categorize_model` / `recap_model` = "claude-haiku-4-5@20251001" in terraform.tfvars.
   Gemini 2.5 Flash is the working default for both jobs.
2. `[product]` UI polish batches from the owner's desktop and phone use; known: person-to-person
   payments (Keks Pay, private transfers) should not look like merchants.
3. `[ops]` Rotate the IAP OAuth client secret (owner, console).
4. `[product]` Still open from UX review 6 (not asked): Više order and icons, desktop layout, "riješi"
   and "svi" wording.
5. `[product]` **Pitaj: better and more ready-made questions** (owner, 2026-09-24, backlog only). The
   example questions under the Pitaj field (each maps to one of the fixed queries) should look better
   and there should be more of them. Open: how many and which (per fixed query, per season, from the
   user's own top categories/merchants?), and how they look (chips, a list, a rotating placeholder).
6. `[product]` `people` (Osobe): open question - a plain IBAN transfer from a person is income unless
   the same person got money in the last 90 days (family support vs settlement cannot be told apart
   by name). Insurance premiums map to `fees`; an `insurance` category is the alternative.
7. `[product]` Ideas considered and declined, do not re-offer: "Osobe i dugovi" (who owes what),
   spend by weekday, splitting ATM cash into
   categories, Pitaj v2 (follow-ups, income, last time), this year over last year in Analiza, a daily
   "koliko smijem potrositi" allowance number, Rezije lani vs sad (too few billers on these accounts
   to be worth it). Taken after all (UX review 8, 2026-09-28): merchants inside a category detail and
   a merchant view with 6 months of history.
8. `[product]` **One definition of averages and comparisons, with change on hover** (owner,
   2026-09-28, backlog for now). Today Ciljevi count the unfinished month in the 3-month average and
   Prihodi / category detail compare with the whole previous month while Pregled and Analiza compare
   the same days. Owner's wish on top: every category (everywhere it is listed) shows on hover / long
   press its change in amount and percent against the last snapshot, the previous month and the
   average, at the finest granularity available, with statistics where possible.

## Banks

1. `[product]` OTP banka. Listed in the Enable Banking Croatia list on 2026-09-20 (earlier note said unsupported). Verify consent duration and data quality with a real OTP account before relying on it; Salt Edge remains the fallback.
2. `[product]` Verify Enable Banking's Croatia list (https://enablebanking.com/open-banking-apis?country=HR) for HPB, Addiko, Podravska, Agram, IKB, Karlovačka. Record which are supported and which are not.
3. `[product]` Revolut, started 2026-10-01: the app can connect it (Postavke > Revolut > Poveži banku; listed for HR, consent 180 days, euro accounts only, first pull right after the consent). Connected by the owner the same day: one euro account; the mapping takes Revolut's transaction-code object and a `TOPUP` counts as an internal transfer (SPEC 13). The first pulls are green, and the PBZ side of a card top-up is a transfer by rule r067 (2026-10-23; before that only the model's 0.9 guess kept it out of spend). Left: a move to or from Revolut's investment account ("To investment account"; "From ..." is assumed, not yet seen) is filed as Ulaganja by rule r065, and the holding itself is invisible (no API for personal investment accounts, checked on developer.revolut.com 2026-10-01), so net worth misses it. The owner decided 2026-10-01 to leave it out: no manual value, no at-cost value, no market-price estimate; do not re-offer them. Other currencies wait for FX (Parked 1).
4. `[product]` Wise and other EMIs on demand.
5. `[data]` Banks with "modified client interfaces" per HNB (Kovanica, Imex, J&T, KentBank) will not be reachable through any aggregator. Document as unsupported, offer CSV only.

## Receipt line items

1. `[product]` Lidl Plus receipts via the unofficial Python API (`lidl-plus` / `lidlplus-api`). Reverse engineered, can break on app updates. Pull receipts as JSON, match to bank transactions by date, amount, merchant. Store in `raw.receipts` and `staging.receipt_lines`. Owner tests the login flow and what the API returns before anything is built; bank data (PSD2) never carries line items, so merchant apps and receipt photos are the only sources.
2. `[product]` Paper receipts by photo: Gemini Flash or Claude Haiku with a JSON schema, validation rule sum(lines) == total, retry once, else manual queue. Around 0.2 to 0.5 cent per receipt. Delete the image after extraction.
3. `[product]` Kaufland Card and Konzum app receipts. No known libraries; investigate.
4. `[data]` Item-level taxonomy (groceries sub-categories) and per-item price history for the recap.
5. `[product]` Telegram bot as the input channel for receipt photos and the output channel for recaps.

## Product

1. `[product]` Delivery channel decision: email, Telegram, or both. Telegram becomes the obvious choice once receipts are in.
2. `[product]` Multi-user onboarding flow: sign up, link bank, first recap within 24h.
3. `[product]` Pricing model. Provider cost is per connected account per month; price must cover it with margin.

## Data and pipeline

1. `[data]` 12-month backfill from PBZ365 CSV export and reconciliation against Enable Banking data (dedup by date, amount, counterparty, remittance).
2. `[data]` Open: city suffixes in merchant names; uncategorized share as a KPI (owner declined casing normalization).
3. `[data]` FX handling for non-EUR transactions (Revolut, travel).
4. `[ops]` Billing export to BigQuery needed for euros-per-SKU costs (owner, billing account).
5. `[ops]` Cloud Run stays cold on purpose: no min-instances, no warm-up ping (owner, 2026-09-21 night).

## Regulatory watch

1. `[legal]` PSD3/PSR: provisional agreement reached 2025-11, texts expected in the Official Journal in 2026, application likely around 2028. AISP regime changes then; re-check the TSP/agent position.
2. `[legal]` FIDA: still in trilogue, would extend access beyond payment accounts (savings, investments, pensions). Relevant only if the product expands beyond current accounts.
3. `[legal]` Enable Banking terms and pricing changes. Re-read on every renewal.

## Parked (owner, 2026-09-22: not the MVP, do not pick these up on your own)

1. `[data]` **FX rates.** The ECB daily rate, so a broker or bank account that is not in euros can
   join the net worth line. Owner: "necu dodat racun u dolarima" - Trading 212 already converts to
   the wallet's currency, so nothing is wrong today. Only needed the day an account is opened in
   another currency.
2. `[ops]` **Domain + Cloud Identity organization.** The real fix for gate 0: an organization makes
   deny policies possible, so the owner stops being able to read the data. Cloud Identity Free costs
   nothing, the domain is ~10 EUR/year, and the move has two sharp edges - `user_id` is
   sha256(email), so signing in as ivan@<domain> looks like a new user until
   `scripts/migrate_user_id.py` runs, and the IAP OAuth client belongs to a project without an
   organization, so the consent screen may have to be made again. Owner parked it 2026-09-22.
3. `[product]` **Tvoja pravila i alarmi** (user-written alerts). Picked on 2026-09-22 morning, parked
   the same day once the options were on the table. The four rule types offered (daily spend over X,
   a merchant over X this month, a single payment over X, balance under X) and the repeat policies:
   "ovo je sve zakurac ... backloggao bi ovo skroz". The two answers he did give, for whoever
   reopens it: a form first with a sentence parsed by the model later, and alerts in the morning
   after the 06:00 ingest, not more ingests a day.
