# Handover, 2026-10-23 (the next session starts here)

Read this, then docs/PROJECT.md (how to write to the owner: SHORT; design "Tihi izvadak"), then
docs/SPEC.md. Open work is in docs/BACKLOG.md. Session history lives in git (`git log -p docs/HANDOVER.md`).

## State

- 2026-10-22: the 06:00 ingest never started (Cloud Scheduler got a 503 from the Run API and had
  no retry); the freshness alert caught it and ingest ran by hand from the owner's terminal
  (`ingest-62j7k`, transform after it). Deployed 2026-10-23 (not pushed): `retry_config` (2
  retries, 5 min backoff) on ingest, broker, freshness and recap-weekly; a single-flight snapshot
  load (the 10-01 memory kills were a cold instance loading one copy of the marts per concurrent
  request), app `app-00115-npr`; rule r067 for the PBZ card top-up of Revolut (jobs image built,
  the seed lands with the next transform). Full `terraform apply` from the owner's terminal: 7
  changed, 0 destroyed, which also cleared the 3 pending items. Prod Pregled checked in the
  owner's Chrome: all `/api/` 200, no console errors.
- 2026-10-18: good-vibes submodule moved from 2026-09-27 to a6ce73b (105 commits), CLAUDE.md and
  the skills regenerated.
- 2026-10-18, weekly verdict (owner: "shout out to chill or that you are overspending"): one line on
  Pregled under the month's pace, "Prošli tjedan: opušteno / po običaju / preko mjere" plus one
  Gemini Flash sentence. The rule (`recap/weekly.py`) compares the week's regular spend with the
  median of the 8 weeks before (85 % / 115 %; under 4 weeks of history, nothing); the model only
  phrases, a foreign number is refused (SPEC 7). Job: `recap` with `FT_RECAP_WEEKLY=1`, scheduler
  `recap-weekly` Mondays 07:00. Jobs image built and pushed (runs at the next execution). pytest
  271, svelte-check 0, BDD 56 on dev (the dev table was created by hand, bootstrap copies prod).
  Applied the same evening from the owner's terminal (the agent's guard refuses the apply): the prod
  table, the scheduler and the recap job's `run.jobsExecutorWithOverrides` role for `ft-scheduler`.
  Deployed app `app-00114-jpk`; the job ran once by hand (`recap-dh249`, the week of 5 to 11 Oct)
  and prod Pregled shows "Prošli tjedan: po običaju." with the sentence, no console errors. The
  first sentence said "ovaj tjedan": prompt w3 asks for the past tense, jobs image rebuilt; the
  stored w2 row keeps its wording. First scheduled run: Monday 2026-10-19 07:00.
- Found 2026-10-18: the recap job has not run since 2026-09-23. `ft-scheduler` still holds only
  `run.invoker` on it, so every scheduled run with env overrides (the monthly recap on the 1st) ends
  PERMISSION_DENIED (scheduler status code 7, last attempt 2026-10-18 10:00 UTC). The one September
  row in `recaps.monthly` is from mid-month (no execution after 09-23). Fixed by the same apply,
  after which the catch-up slots (17:00, 20:00) failed with a 403 on `raw.broker_positions`: the
  recap SA never had the table (prompt v7 added the broker line on 09-22, hidden until the
  scheduler worked). Grant added in recap.tf and applied the same night; September's recap then
  ran green by hand (`recap-6v6bg`). The "recap job failed" alert mails fired twice that evening.
- Deployed 2026-09-25: app `app-00107-ctt` (terraform then rolled one env-only revision), jobs image
  rebuilt, terraform applied (14 destroyed, 5 changed), transform ran green on the new image. Prod
  checked in the owner's Chrome: Više, Neobično > Pretplate, Analiza po trgovcu, Ulaganja, Mjesečni,
  Pregled, no console errors.
- 2026-09-28: both images were built from main with the bank-error work, but only the jobs picked it
  up (they run `jobs:latest`); the app stayed on the 09-25 image and terraform was not applied.
  Ingest then failed 09-29 to 10-01 on the missing `core.accounts.last_sync_error_*` columns.
- 2026-10-01: the two columns went in with a targeted apply of `google_bigquery_table.core_accounts`;
  ingest and transform ran green after it. The bank 400 of 09-27 never came back and left no body.
- Deployed 2026-10-01: the jobs image and app `app-00113-vqd`, both from 2e1ce6b, with the
  env var `CONSENT_REDIRECT_URL` set by `gcloud run deploy --update-env-vars` (also in app.tf, not
  applied). Until then the in-app consent could never start: the return address was built from the
  request and Enable Banking answered `REDIRECT_URI_NOT_ALLOWED`. Since the morning: the
  month strip is back on desktop in the band above the page header (owner; `MonthPicker` is gone),
  and Revolut can be connected (below). Prod checked in the owner's Chrome: Pregled with the strip,
  Postavke with PBZ and Revolut "nije povezana", Neobično. The jobs image built today has not run
  yet; the 06:00 ingest on 10-02 is its first run.
- Revolut, slice 1 (owner 2026-10-01, BACKLOG Banks 3): `BANKS` in the adapter, the bank chosen per
  consent (`/api/consent/start?bank=`), the bank read from the session's `aspsp`, euro accounts
  only, ingest started by the callback, a first pull with `strategy=longest`. The owner connected
  it on 2026-10-01 (one euro account). The first pull failed on `bank_transaction_code` (an object
  at Revolut); fixed in the adapter, and a `TOPUP` is an internal transfer in the marts (SPEC 13).
  Next: check that a pull of the Revolut account is green (06:00 on 10-02 at the latest) and how
  the PBZ side of a top-up is categorised; BACKLOG Banks 3 has the rest.
- Revolut investments (owner, 2026-10-01, decided, do not reopen): stocks and ETFs held at Revolut
  have no API, so they stay out of net worth. He refused a manual value, an at-cost value and a
  market-price estimate, the last one angrily. The move to the investment account is filed as
  Ulaganja (rule r065) and Analiza > Stanje shows it as "Uloženo izvan praćenja", not as a market
  loss. Live values exist only for Trading 212.
- The app instance was killed twice for memory on 2026-10-01 (12:17 and 15:40 UTC, 520 and 578 MiB
  of 512), both on a fresh instance under a burst of 9 and 17 requests, none since; fixed and
  deployed 2026-10-23 (single-flight load).
- Tests: pytest 260, svelte-check 0/0, BDD 55 (`npm --prefix web run test:bdd`, ~4 min). The dev
  data keeps a dinner, the Keks paybacks and a Lidl run in the current month, so the journeys pass
  on the 1st too (they did not until 2026-10-01).
- Push to GitHub only when the owner says so; CI starts by hand, so start it after. `scripts/pre-push.sh` (installed as
  `.git/hooks/pre-push.local`, README Setup) runs ruff, format and pytest before the push; the web
  job still runs only in CI. pip-audit, npm audit and the Trivy image scan moved to `audit.yml`
  (on demand) on 2026-10-18: a push is never red for a new advisory.
- Local leftovers the classifier would not delete: `infra/terraform/*.tfplan`, `terraform.tfstate`
  (empty) and `terraform.tfstate.backup` (stale; state is in `gs://your-project-id-tfstate`).

## The eleventh session: prune (2026-09-24/25)

Measured first (code per feature, `/api/*` use from Cloud Run request logs, cost), the owner picked:
- **Removed**: category budgets, web push (never subscribed; VAPID secret gone), the weekly recap
  (3 rows exported to `gs://your-project-id-landing/exports/recaps_weekly_2026-09-25.json`),
  the capital gains tax estimate on Ulaganja, docs/UX_REVIEW*.md (design moved into PROJECT.md),
  shipped BACKLOG items, stale terraform TODOs, eval texts with real amounts from git (local only now).
- **Merged**: Trgovci into Analiza ("po trgovcu" tab, "· ponavljajuće" mark); Pretplate into Neobično
  (section "Pretplate", `#pretplate`; the recurring sub-list shows only charges that are not a plan).
- **Kept**: Pregled, Transakcije, Keks uplate, Analiza incl. Stanje, Mjesečni, Godišnji, Kategorije,
  Neobično, Ciljevi, Putovanja i projekti, Ulaganja, Pitaj, Postavke, every pipeline job.
- **Cost**: ~3.3 USD/month, ~3.0 of it Artifact Registry (30 GB of untagged digests); a cleanup
  policy (delete untagged, keep the last 5) now runs daily. Everything else sits in free tiers.
- Use from logs means little yet: the app is days old and almost every request came from the
  owner's desktop Chrome, which is also where sessions check prod.

## Decisions the owner made (do not reopen)

- The app is the product: mobile-first PWA, desktop is the same app wider; no bots, no mailed reports.
- Multi-user by construction; IAP for sign-in (in-app Google sign-in stays as the `iap = false` fallback).
- Cloud Run stays cold, no min instances. Costs watched closely; cheap models only (Gemini Flash,
  Claude Haiku) for jobs and testing.
- Nav: Pregled, Transakcije, Analiza, Mjesečni, Više. Mjesečni opens on the latest month with a recap.
- Refunds net against spend; Trading 212 deposits are `investments` (transfer); `people` is spending;
  Keks Pay money in is a settlement, not income. One-off costs count in totals, not in averages.
- Recurring = Pretplate, Naknade, Stanovanje i režije only (`marts.recurring`).
- Month links from recaps and lists carry `&visit=1` and never move the shared month.
- Parked, do not pick up alone: FX rates, domain + Cloud Identity org, user-written alerts (BACKLOG).
- Claude does not place trades, move money or give personalised investment advice.

## How the owner works

- Reads on a phone: outcome first, a few bullets, one question. Decisions as AskUserQuestion options.
- Talk first, cut or build second; one item = one commit, BDD + pytest green after each, then deploy
  and check prod in his Chrome (claude-in-chrome) with a screenshot.
- He notices what you do not check (CI was red once because only `ruff check` ran, not `--format`).
- Walking him through data one row at a time annoys him: test the write path once, leave the rest to him.

## Gotchas

- Never `cd` in Bash: the GoodVibes hooks resolve `good-vibes/` from the cwd. Recover with PowerShell
  `Set-Location C:\Users\ivanv\Projekti\FinanceTracker`.
- `bq` runs as the human account and fires the gate-0 mail on any data read. Read data through Python
  ADC (it impersonates the app SA `ft-consent-service`), or use the dev project `your-dev-project-id`.
  Terraform needs the human token: `GOOGLE_OAUTH_ACCESS_TOKEN=$(gcloud auth print-access-token)`.
- Local ADC = app SA: no reads on `staging`, no `aiplatform.user`, no writes to the landing bucket.
  Model-calling jobs run in the cloud.
- Deploy: `gcloud builds submit --region europe-west3 --config cloudbuild.app.yaml .` then
  `gcloud run deploy app --image europe-west3-docker.pkg.dev/your-project-id/finance-tracker/app:latest
  --region europe-west3`; jobs: `gcloud builds submit --region europe-west3 --tag .../jobs:latest .`
  after any change under src/ or dbt/. Both are allowed in `.claude/settings.local.json` (gitignored),
  but only as plain commands: with a pipe or `2>&1` the rule does not match and the classifier refuses.
- Deploy code before a terraform apply that removes env vars or secrets the old code reads.
- Every job runs `jobs:latest`, so building the jobs image deploys it at the next run: apply a schema
  change before the build. A failed ingest task retries once (`maxRetries: 1`), 4 bank calls an account.
- On Windows sync with `uv sync --group dev --extra dbt`: without the extra `tzdata` goes and pytest
  fails at collection with `ZoneInfoNotFoundError`.
- Terraform on a job env change can fail once with "Permission denied on secret" (IAM propagation):
  `gcloud run jobs update <job> --update-secrets=...` fixes it.
- Commit hooks: subject only, <= 70 chars, no trailers; big diffs need `SIZE_OVERRIDE="reason"` (also on
  push); a comment run of 6+ lines in a touched file is refused. `git rm` stages at once.
- BDD (`npm --prefix web run test:bdd`, ~4 min, reseeds dev) and the shots harness
  (`npx playwright test -c playwright.shots.config.ts` from web/) both use :8001: one at a time. BDD
  serves `web/build`, so build first. Two Playwright configs wipe `web/test-results/`.
- The preview tool refuses :8000; start the app with `Start-Process cmd /c scripts\dev_app.cmd`. After a
  build the service worker serves the old shell: update the registration or open a fresh tab.
- Bash heredocs mangle backslashes (`\b`, `\d`): write scripts to the scratchpad with the Write tool.
- BigQuery regexes are RE2 (no lookahead). `staging.transactions` is the only full history (raw keeps
  90 days): a normalizer change goes through `dbt run-operation renormalize`, never `--full-refresh`.
- Gemini 2.5 Flash thinking tokens share maxOutputTokens (llm.py sets the budget). Gemini lives in
  europe-west1/global, Claude in `eu`/`global` (partner-model quota still pending).
- Chrome: the default Google account is not the project owner (`&authuser=1` on console URLs); a
  tab-suspender kills background tabs, so navigate and act in one batch.
- Never print IBANs or private persons' names in logs or docs; the classifier blocks reading OAuth secrets.
