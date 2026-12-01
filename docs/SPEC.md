# Finance Tracker MVP: Spec

Status: v2, 2026-09-20 (v1 had no UI; owner decision the same day: the app IS the product)
Owner: Ivan
Scope: multi-user from the start (each Google account = one user with own banks and data), admission
by allowlist; multi-bank ready.

## 1. Goal

Pull PBZ transactions automatically, land them in BigQuery, categorize them, and give the owner a
fully fledged personal finance app on the phone: statistics, analysis views, transactions with
category overrides, recurring charges, anomalies, and a monthly recap with concrete suggestions
written by Claude on Vertex AI. Everything runs on GCP in an EU region from day one.

Non-goals for MVP:
- Receipt line items (Lidl Plus, OCR). Backlog.
- Banks other than PBZ. Data model is ready, adapters are not.
- Hardened security (CMEK, VPC-SC, pseudonymization). Backlog with a hard gate before the first external user.
- Native app store apps. The app is a mobile-first web app installed to the home screen (PWA).
- Open registration. The app is multi-user by construction (owner decision 2026-09-20: every Google
  account is its own user with its own banks and data), but admission is an explicit allowlist (IAP +
  ALLOWED_EMAILS) until the security/legal gate in BACKLOG is passed.

Hard requirement (owner, 2026-09-20): everything the owner touches works on a phone from day one.
The app, the consent re-authorization, category overrides, the recap: all mobile-first, desktop is a
larger viewport of the same thing, never a separate product.

## 2. Decisions (ADR-lite)

| # | Decision | Why |
|---|----------|-----|
| D1 | Bank data via Enable Banking, Restricted Production mode | GoCardless Bank Account Data closed to new signups since July 2025. Enable Banking is a licensed EEA AISP (FIN-FSA), supports PBZ, free for own accounts, and has a commercial path later. |
| D2 | Provider-agnostic ingestion | One normalized transaction schema; Enable Banking is adapter #1, CSV is adapter #2, others later (OTP gap, Revolut). |
| D3 | CSV export from PBZ365 as fallback adapter | No dependency on consent for local dev and backfill; same raw shape. |
| D4 | BigQuery as the only store, dbt for transforms | Matches existing skills, cheap at this volume, needed later for product. |
| D5 | LLM calls only through Vertex AI in an EU region | Data stays in the GCP project and region, covered by Google's DPA, no training on inputs. |
| D6 | LLM receives aggregates, never raw transactions, for the recap | Prevents invented numbers and limits data exposure. |
| D7 | Single GCP project for MVP, `europe-west3` (Frankfurt) for regional resources, BigQuery `EU` multi-region | Simplicity now; prod/dev split is in backlog. |
| D8 | Cloud Run jobs + Cloud Scheduler, no Airflow | Three jobs on a cron do not justify a scheduler. |
| D9 | Python 3.12, FastAPI for the consent service, dbt-bigquery for models | Existing stack. |
| D10 | The app is a mobile-first PWA: SvelteKit frontend, FastAPI API, one Cloud Run service behind Identity-Aware Proxy (custom OAuth client because the project has no organization; allowlist of one account). In-app Google sign-in exists as the `iap = false` fallback | Home-screen install without app stores; zero auth code in the app for a single user; scales to zero; SvelteKit was already the backlog's pick. |
| D11 | The app reads marts.* and recaps.* through the API; it never queries raw.* or the bank API directly | One place to enforce what leaves BigQuery; the recap job and the app show the same numbers. |

## 3. Architecture

```
PBZ (PSD2 API) ──> Enable Banking ──> [ingest job] ──> GCS landing (raw JSON)
                                                      └─> BigQuery raw.*
PBZ365 CSV export ──────────────────> [csv_load job] ──> BigQuery raw.*

BigQuery raw.* ──> dbt ──> staging.* ──> core.* ──> marts.*
                                  └─> [categorize job] (rules first, Vertex LLM for unknowns, cache)

marts.* ──> [recap job, monthly] ──> Vertex AI (Claude) ──> recaps.*
marts.* + recaps.* + core.* ──> [api] ──> [app (PWA on the phone)] ──> core.category_overrides
```

Components:

1. `consent-service` (Cloud Run service, FastAPI, public ingress only on `/callback`)
   - Starts the Enable Banking authorization flow, receives the redirect, creates the session, stores account UIDs and `valid_until` in `core.accounts`.
   - Exposes nothing else publicly. Admin actions behind IAM-authenticated invocation.

2. `ingest` (Cloud Run job, daily 06:00 Europe/Zagreb)
   - For every active account: fetch transactions since last `entry_reference` / last booking date minus 3 days overlap.
   - Write raw JSON to `gs://<bucket>/landing/eb/<account_uid>/<yyyy-mm-dd>.json`.
   - Load into `raw.eb_transactions` (append only, idempotent by `entry_reference`).
   - Log counts per account as JSON (`jsonPayload`: account_id, reason on failure); the "ingest job failed"
     alert matches its ERROR lines and names the reason.

3. `csv_load` (Cloud Run job, triggered by GCS object finalize on `landing/csv/`)
   - Parses the PBZ365 export, maps to the same raw contract, loads into `raw.csv_transactions`.
   - Not built. The unused stubs (`jobs/csv_load.py`, `adapters/base.py`, `adapters/csv_pbz.py`)
     were removed on 2026-09-23 (owner); M6 starts from a real export header.

4. `dbt` (run inside the ingest job after load, or as its own job)
   - `staging.transactions`: union of providers, normalized.
   - `core.*`: accounts, merchants, categories, overrides.
   - `marts.*`: monthly aggregates, recurring charges, anomalies.

5. `categorize` (Cloud Run job, runs after dbt)
   - Step 1: rules table (`core.merchant_rules`, regex on normalized counterparty name).
   - Step 2: unknown normalized merchants batched to the Gemini Enterprise Agent Platform (Google renamed Vertex AI on 2026-04-22; `aiplatform.googleapis.com` and the Anthropic `AnthropicVertex` client are unchanged). Gemini 2.5 Flash in europe-west1 by default, Claude Haiku 4.5 (region `eu`) once partner-model quota is granted; structured JSON output, written to `core.merchants` with `source = 'llm'`, model, prompt version and confidence. Private persons (transfer counterparties without a legal-form token) are never sent.
   - Step 3: `core.category_overrides` wins over everything; a manual merchant row (`source = 'manual'`, "apply to all from this merchant") beats rules.
   - Each merchant name is classified once. Cache key is the normalized name. Implemented 2026-09-21 as the `transform` job (dbt seed + staging, categorize, dbt marts), started by ingest when it finishes.

6. `recap` (Cloud Run job, monthly, 1st of month 07:00)
   - Builds an aggregates JSON from `marts.*` for the previous month.
   - Calls Claude on Vertex AI with the recap prompt (see section 7).
   - Stores markdown in `recaps.monthly` and `gs://<bucket>/recaps/<yyyy-mm>.md`.
   - Delivers via the channel in section 8.

7. `app` (Cloud Run service: FastAPI serving the API under `/api` and the built SvelteKit PWA)
   - Google sign-in via IAP, allowlist = the owner's account. Nothing is reachable without it except
     the consent callback route.
   - Screens (v1): Overview (month totals, savings rate, category bars, deltas), Transactions (list,
     search, filter by category/merchant/month, tap to override category), Categories (drill-down,
     month over month), Merchants (top, new; since 2026-09-24 Analiza's merchant tab), Anomalies (since 2026-09-25 also Pretplate: yearly cost, recurring charges, ended plans), Recap (current and past months,
     "needs a look" list with one-tap categorization), Settings (linked accounts, consent status,
     re-authorize button, sync now).
   - Overrides write `core.category_overrides`; the next dbt run picks them up, the API also applies
     them live so the tap is reflected immediately.
   - The API is the only reader of BigQuery for the app; queries hit marts.* (small, pre-aggregated).

Secrets in Secret Manager: Enable Banking application ID and RSA private key. No service account keys anywhere; jobs run with their own service accounts.

## 4. Enable Banking integration

Verify every endpoint and field against https://enablebanking.com/docs/api/reference/ before coding. Summary as understood on 2026-09-20:

- Register an application in the Enable Banking Control Panel as production with Restricted mode. Generate an RSA key pair, upload the public key. Restricted mode only returns data for accounts explicitly linked to the app, which is exactly the own-account case, and needs no contract or KYB.
- Auth to the API: JWT signed with the app private key (RS256), `kid` = application ID, short expiry, sent as Bearer.
- Flow:
  1. `POST /auth` with the `aspsp` of the bank chosen in Postavke, `redirect_url`, `psu_type = personal`, `valid_until` (PBZ and Revolut allow exactly 180 days; request 179), `state`. The banks the app can connect are `BANKS` in `adapters/enable_banking.py` (`GET /api/banks`): PBZ `{ name: "PBZ", country: "HR" }` and Revolut `{ name: "Revolut", country: "HR" }`, spelled as `GET /aspsps` lists them. `GET /api/consent/start?bank=<bank_id>` starts the flow; the bank is required. `redirect_url` is the env var `CONSENT_REDIRECT_URL`, one of the redirect URLs registered in the Control Panel, to the letter; it is never built from the request (behind Cloud Run that gave `http://` and Enable Banking answered `REDIRECT_URI_NOT_ALLOWED`, 2026-10-01).
  2. Redirect the user to the returned URL. On a phone with the PBZ app installed the flow bounces into the app; SCA for private customers is #withKEY in the PBZ app, PBZ mToken, or a hardware token, plus credentials.
  3. Callback receives `code`. `POST /sessions` with the code returns `session_id`, `accounts[]` (each with `uid`, IBAN, currency), `aspsp` and `access.valid_until`. The session's `aspsp` names the bank (`bank_for_aspsp`), so `bank_id` is never a default. Only euro accounts are linked: there is no FX (BACKLOG, parked), so an account in another currency, or a multi-currency one reported as `XXX`, is skipped and Postavke says so. Two linked accounts that would share an `account_id` are refused. The callback then starts the ingest job: the Enable Banking FAQ says many banks give the full history only for about an hour after the authorisation and 90 days afterwards.
  4. `GET /accounts/{uid}/transactions?date_from=...` with `continuation_key` pagination. Store `entry_reference` per transaction; it is the dedup key. An account's first pull adds `strategy=longest` (API reference, `TransactionsFetchStrategy`: the longest period the bank still gives, instead of an error for a `date_from` it refuses).
  5. Optionally `GET /accounts/{uid}/balances` daily for a balance history table.
- Rate limits: PSD2 allows 4 unattended accesses per account per day without the user present. One daily run is safe. Do not poll more often.
- Errors come as `ErrorResponse {message, code, error, detail}` (reference, `ErrorCode`). The adapter
  raises one `BankError` with a reason: `consent` (EXPIRED/REVOKED/CLOSED_SESSION, ASPSP_PSU_ACTION_REQUIRED,
  account not accessible), `bank_unavailable` (ASPSP_ERROR, ASPSP_TIMEOUT, 408, 5xx, network),
  `rate_limited` (ASPSP_RATE_LIMIT_EXCEEDED, 429), `app_access` (ACCESS_DENIED, UNAUTHORIZED_*, 401/403),
  `invalid_request` (any other 4xx), `unexpected`. Ingest logs the reason and a hint per account.
  The unattended reads (transactions, balances) retry once after 60 s for `bank_unavailable` and
  Enable Banking's own 429, never for ASPSP_RATE_LIMIT_EXCEEDED (the FAQ: wait 6 hours).
- Consent expiry: store `valid_until` on the account. Alert 7 days before expiry and again at 1 day. Re-auth is a manual step on the phone; the consent-service exposes a one-click link for it.
- History depth on first pull: bank dependent, typically up to 12 months, sometimes 90 days. Backfill older history via CSV.
- Data quality to expect from PBZ: counterparty names for card payments are terminal descriptors, pending transactions may appear then change, remittance info varies. Normalization lives in staging, not in the adapter.

## 5. Data model (BigQuery)

Datasets: `raw`, `staging`, `core`, `marts`, `recaps`. All in `EU` multi-region.

### raw
- `raw.eb_transactions`: `account_uid`, `entry_reference`, `ingested_at`, `payload` (JSON). Partition by `ingested_at`.
- `raw.csv_transactions`: `source_file`, `row_number`, `ingested_at`, `payload` (JSON with the same keys as the normalized contract).
- `raw.eb_balances`: `account_uid`, `as_of`, `payload`.

### staging
- `staging.transactions` (dbt, incremental):
  - `transaction_id` STRING: `sha256(provider || account_id || entry_reference)`; for CSV rows without a reference use `sha256(account_id || booking_date || amount || counterparty_name || remittance_info || row_number)`.
  - `user_id`, `account_id`, `bank_id` (`PBZ`, `ZABA`, ...), `provider` (`enable_banking`, `csv`)
  - `booking_date` DATE, `value_date` DATE
  - `amount` NUMERIC (signed, negative = outflow), `currency`
  - `direction` (`debit`/`credit`), `status` (`booked`/`pending`)
  - `counterparty_name`, `counterparty_name_norm` (upper, stripped of terminal IDs, city suffixes, card masks)
  - `counterparty_iban`, `remittance_info`, `bank_transaction_code`
  - `raw_ref` (pointer to the raw row)
  - Tests: unique `transaction_id`, not null on dates and amount, accepted values on `direction`/`status`.

### core
- `core.users`: `user_id`, `created_at`. One row for now.
- `core.accounts`: `user_id`, `account_id`, `bank_id`, `provider`, `provider_account_uid`, `iban_masked` (last 4 only), `currency`, `consent_valid_until`, `consent_status` (`active`/`expiring`/`expired`/`revoked`), `last_synced_at`, `last_sync_error_at` and `last_sync_error_reason` (the last failed pull and its `BankError` reason, cleared by the next pull that works; the app shows it under "Podaci od" and in Postavke).
- `core.categories`: `category_id`, `parent_id`, `name`, `is_transfer`, `is_income`.
- `core.merchant_rules`: `rule_id`, `pattern` (regex on `counterparty_name_norm`), `merchant_key`, `category_id`, `priority`.
- `core.merchants`: `merchant_key`, `display_name`, `category_id`, `source` (`rule`/`llm`/`manual`), `confidence`, `classified_at`, `model`, `prompt_version`.
- `core.category_overrides`: `transaction_id`, `category_id`, `note`, `set_at`.

### marts
- `marts.transactions_enriched`: staging + merchant + final category (override > merchant > uncategorized), `is_recurring` flag.
- `marts.monthly_category`: `user_id`, `month`, `category_id`, `total`, `txn_count`, `delta_vs_prev_month`, `delta_vs_3m_avg`.
- `marts.monthly_merchant`: top merchants per month with totals and counts, `is_new_this_month`.
- `marts.recurring`: subscription-like merchants (Pretplate, Naknade, Stanovanje i režije; owner 2026-09-24) with a charge in at least 3 of the last 4 months with amount variance under 15%; `expected_amount`, `last_seen`, `cadence`.
- `marts.anomalies`: transactions above `p95` for their category over the trailing 6 months, and categories where the month is more than 40% over the 3-month average.
- `marts.monthly_summary`: income, outflow, net, savings rate, transfer volume excluded from spending.

### recaps
- `recaps.monthly`: `user_id`, `month`, `markdown`, `aggregates_json`, `model`, `prompt_version`, `created_at`.

## 6. Categorization

Taxonomy v1 (top level, sub-categories optional):
`groceries`, `dining`, `transport`, `fuel`, `housing_utilities`, `subscriptions`, `health`, `shopping`, `entertainment`, `travel`, `cash`, `fees`, `transfers`, `income`, `other`.

Order of precedence: manual override > rule > LLM > `other`.

Rules cover the obvious Croatian merchants first (Konzum, Lidl, Kaufland, Spar, Plodine, INA, Petrol, HEP, Vodovod, A1, HT, Telemach, Netflix, Spotify, Bolt, Uber, ZET, HAC, ljekarna). Expect rules to cover 70 to 80% of volume within a month.

LLM classification: batch of up to 50 unknown normalized names per call, JSON schema output `{name, display_name, category_id, confidence}`, temperature 0. Anything under 0.6 confidence lands in `other`; the answer is kept as `suggested_category_id` in `marts.transactions_enriched`, shown first in the app's category sheet and listed in the recap under "needs a look".

Precedence as built (2026-09-21): transaction override > internal transfer > manual merchant decision > rule > LLM with confidence >= 0.6 > `other`.

Open (owner): person-to-person money. Keks Pay top-ups (`KEKS PAY ZAGREB`, the spend happens inside the wallet), `KEKS*<person>` payments and IBAN transfers to private persons stay `other` on purpose; the options are a `people` category (counted as spending) or `transfers` (excluded from spending).

## 7. Monthly recap

Input: one JSON built from `marts.*` for the target month. Contents:
- totals: income, outflow, net, savings rate, and the same for previous month and 3-month average
- per category: total, count, delta vs previous month, delta vs 3-month average
- top 10 merchants by spend, new merchants this month
- recurring charges with expected amount and any change
- anomalies (list, each with date, merchant, amount, category, why flagged)
- uncategorized share and the top uncategorized names

Prompt rules (prompt lives in `recap/prompt.md`, versioned):
- Use only numbers from the input. Never compute new totals, never estimate.
- Output in Croatian, informal, no filler, no em-dashes.
- Sections: TL;DR (3 lines), what moved and why (ranked by absolute delta), recurring charges check, anomalies, 3 concrete actions ranked by expected monthly saving, needs a look.
- Every action must reference a specific category or merchant and an amount from the input.

Model: Claude on Vertex AI, EU region where available (check the current Vertex model/region matrix). Fallback: Gemini in the same region. Log model id and prompt version with every recap.

Cost at MVP volume: well under 1 EUR per month.

### Weekly verdict (owner, 2026-10-18)

One line on Pregled under the month's pace, written Mondays at 07:00 after the ingest: the rule in
`recap/weekly.py` compares the week's regular spend (no one-offs, transfers, investments or Osobe)
with the median of the 8 weeks before and says `chill` (under 85 %), `usual` or `over` (above
115 %); fewer than 4 weeks of history, no verdict. The model (Gemini Flash, `prompt_week.md`) only
writes one sentence around those numbers; a sentence with a number not in the facts is refused
once, then that user fails. Stored in `recaps.weekly_verdict`, read by `GET /api/verdict`. Not the
five-line weekly recap removed on 2026-09-24: a judgement, not a summary.

## 8. Delivery

The recap lives in the app (Recap screen, history per month). Web push notifications were built and
then removed (owner, 2026-09-24: nobody ever subscribed, so no push was ever sent). No Telegram, no
standalone markdown delivery, no push.

## 9. Security baseline for MVP

This is the minimum; the hardened version is in `BACKLOG.md` with a gate.

- All resources in EU regions. Org Policy `constraints/gcp.resourceLocations` set to EU only.
- Secrets in Secret Manager. No service account keys. Each job has its own service account with the minimum roles.
- Cloud Run: jobs are not publicly invokable. Only the consent-service `/callback` route is public, and it validates `state`.
- No PII in logs. Log counts, account_id, not IBANs or counterparty names.
- IBANs stored masked (last 4). Card numbers never stored.
- Budget alert on the project.
- Raw landing bucket: uniform bucket-level access, no public access, 90-day lifecycle to Nearline.

## 10. Milestones

- M0 Project setup. DONE 2026-09-20.
- M1 Ingestion: Cloud Run job, PBZ linked, history back to 2023-01, alerts. DONE 2026-09-20.
  Consent service (re-auth from the phone) moves into the app's Settings screen.
- M2 Model: dbt core/marts with tests; the numbers every screen shows.
- M3 App v1: PWA behind IAP with Overview, Transactions (with overrides), Categories, Merchants,
  Settings (consent status, re-authorize, sync now). Usable on the phone from this milestone on.
- M4 Categorization: rules seeded, LLM job for unknowns, "needs a look" in the app. DONE 2026-09-21.
- M5 Recap: recap job, prompt v2, Recap and Anomalies screens. DONE 2026-09-21 (Gemini 2.5 Flash
  until the project has Claude quota).
- M6 CSV adapter for backfill beyond what the bank returns (currently 2023-01), Trading 212.

## 11. Open decisions

- Sub-categories in taxonomy v1 or later.
- Whether IAP on Cloud Run (no load balancer) is available in europe-west3 at build time; fallback is
  Identity Platform with Google sign-in inside the app.

## 12. Registration notes (2026-09-20, what the Control Panel actually required)

- Production applications need a self-signed X.509 certificate (PEM), not a bare public key:
  `openssl req -new -x509 -days 3650 -key private.pem -out public.crt -subj "/C=HR/O=Financier/CN=your-project-id"`.
- Production applications require description, data protection email, privacy URL and terms URL
  (docs/PRIVACY.md, docs/TERMS.md). Redirect URLs must be https; `https://localhost:8000/callback`
  is registered for the first manual flow, the Cloud Run URL gets added after deployment.
- "Restricted mode" is not a checkbox: a new production app is Inactive and offers
  "Activate by linking accounts" (own accounts only) vs "Request activation" (general availability,
  commercial). Linking one own account activates it.
- Application id: `<your-enable-banking-app-id>` (identifier, not a secret; also in
  Secret Manager `enable-banking-application-id`). Private key only in Secret Manager
  `enable-banking-private-key` and in the owner's local `~/.secrets/enable-banking/`.
- Enable Banking's Croatia list (Control Panel, 2026-09-20): Addiko, Agram, BKS, Croatia Banka, Erste,
  HPB, IKB, OTP banka, PBZ, Podravska, Raiffeisen, Samoborska, Slatinska, Zagrebačka banka, plus
  Revolut, Wise, N26, bunq, PayPal and other EMIs. OTP banka IS listed, contrary to BACKLOG.
- An inactive application gets 403 "Application is not active" on every endpoint except
  `GET /application`; activation happens through the Control Panel's "Activate by linking accounts"
  (country, ASPSP, usage type personal, Link), which runs the bank's SCA in the browser.

## 13. Verified against the live API (2026-09-20, PBZ, personal)

- Revolut (2026-10-01, `GET /aspsps?country=HR` only, no account linked yet): listed as
  `{ name: "Revolut", country: "HR" }`, personal and business, REDIRECT, `maximum_consent_validity`
  180 days, not beta, no required PSU headers. The logo URL takes the same spelling
  (`/brands/HR/Revolut/`; `REVOLUT` is a 404).
- Revolut, first consent 2026-10-01 (personal): the session gave one account, EUR, with an IBAN and
  no `product`. Transactions carry a unique `entry_reference`, `status` BOOK, one remittance line,
  and `bank_transaction_code` as an object `{description, code, sub_code}` (codes seen: `TOPUP`,
  `TRANSFER`), which the adapter keeps as `CODE` or `CODE/SUB_CODE`. A top-up has no counterparty
  name or IBAN, so `marts.transactions_enriched` treats `bank_id = REVOLUT` with code `TOPUP` as an
  internal transfer (dbt test `revolut_topup_is_a_transfer`). The PBZ side of a card top-up
  (`REVOLUT**<card>* DUBLIN`) is a transfer by merchant rule r067. Balances come as `ITAV`. Only the
  payment account is visible: money moved to Revolut's investments shows as a transfer out, the
  holding itself does not.

- PBZ `maximum_consent_validity` = 15552000 s = 180 days exactly; `valid_until` further out is
  rejected with 422, so the flow requests 179 days. First consent runs until 2027-03-18.
  Auth approach REDIRECT, `required_psu_headers: ["psu-ip-address"]` (relevant for attended calls).
- `POST /sessions` returns `session_id`, `accounts[]` (uid, account_id.iban, currency, cash_account_type
  CACC, product, name = holder name, psu_status), `access.valid_until`. Two accounts linked.
- `GET /accounts/{uid}/transactions` without `date_from` returned the full history in ONE page
  (18 months, from 2025-03-20; 1515 rows on the main account), `continuation_key` null.
- Transaction fields: `entry_reference` always present (dedup key confirmed), `status` BOOK or PDNG,
  `credit_debit_indicator` CRDT/DBIT with an always-positive `transaction_amount.amount` string,
  `booking_date`, `value_date`, `remittance_information` list, `creditor`/`debtor` party objects,
  `creditor_account`/`debtor_account` with iban or BBAN "other". `bank_transaction_code`,
  `merchant_category_code`, `transaction_id`, `balance_after_transaction` were null everywhere.
- Card payments: `creditor.name` is the ACCOUNT HOLDER (and creditor_account is an internal BBAN),
  the merchant is in `remittance_information[1]` like "PBZ POS <TERMINAL> ZAGREB" or
  "POS BOLT.EU/D/2504161541 Viimsi"; line 0 is a payment reference "HR0541572-…". Fees have
  creditor "-" and the text in remittance. The adapter therefore takes the party name only when it
  is not the holder / "-" / empty, otherwise the first non-reference remittance line.
- Balances: only `XPCD` (expected balance) is returned.
- Data model consequence: `raw.eb_transactions` carries both `payload` (raw) and `normalized`
  (contract row produced by the adapter), so the mapping above lives in Python once and dbt
  staging reads `normalized`; raw stays for re-mapping.
- History depth depends on `date_from`: WITHOUT it PBZ returns only ~90 days (334 rows); WITH it the
  bank goes back years (2023-01-01 gave 2811 rows on the main account). The earlier 18-month
  observation was an attended call right after SCA. The ingest job therefore always sends
  `date_from` (first run: 730 days back; `FT_BACKFILL_FROM` for a deeper one-off), and the
  `psu-ip-address` header made no difference to depth.
- Dedup in practice: `entry_reference` is stable across calls; a re-fetch with overlap loads 0 new
  booked rows. Pending rows (PDNG) are re-loaded and superseded in staging by ingested_at.

## 14. Model decisions after first use (2026-09-20)

- Identity: `user_id = "u_" + sha256(lower(email))[:20]` (`app/auth.py: user_id_for`). Derived, not
  stored with the email, so BigQuery holds no address; IAP supplies the email per request. The first
  `/api/me` of a new account creates its `core.users` row; Settings > "Poveži banku" runs the Enable
  Banking consent for that user; ingest, marts and every API query are scoped by user_id. The owner's
  data was migrated from the provisional id `owner` with scripts/migrate_user_id.py.

- Refunds: a credit from a counterparty that received a debit from the same user in the previous
  90 days is `is_refund` (e.g. "Povrat frizure"). It is not income; it reduces `spend_net` of that
  merchant and category, and `monthly_summary.outflow` is net of refunds (`outflow_gross` and
  `refunds` are kept). Found by the owner on 2026-09-20: a person paid 700 and refunded 500 was
  shown as a 700 merchant.
- Person-to-person payments (Keks Pay, transfers to private persons) stay in `other` until the LLM
  step (M4) or a manual override; they are not merchants in any meaningful sense and will get their
  own treatment there.
