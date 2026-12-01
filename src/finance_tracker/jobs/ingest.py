"""ingest job (SPEC section 3, component 2). Daily.

For every active Enable Banking account:
  1. fetch transactions since (last booked booking_date - 3 days); on the first run since
     FIRST_RUN_DAYS ago, with strategy=longest so a bank that gives less answers with what it
     has. date_from must always be sent: without it PBZ returns only ~90 days, with it the full
     history (verified 2026-09-20). FT_BACKFILL_FROM=YYYY-MM-DD forces the start date for a
     one-off backfill; dedup makes overlaps harmless;
  2. write the raw page to gs://<landing>/landing/eb/<account_uid>/<utc timestamp>.json;
  3. batch-load new rows into raw.eb_transactions: skip entry_references already stored as
     booked; pending rows are re-loaded so a later booked version supersedes them in staging;
  4. store balances in raw.eb_balances;
  5. stamp core.accounts.last_synced_at (clearing last_sync_error_*) and warn when the consent
     is about to expire.

A failed account does not stop the others: it is logged with the bank error's reason and a hint
(adapters.enable_banking.BankError), the reason is stamped on core.accounts
(last_sync_error_at/_reason, shown in the app until a pull works), and the job fails at the end.
Logs counts only, never counterparties or IBANs (SPEC section 9).
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from google.cloud import bigquery, storage

from finance_tracker.accounts import active_accounts
from finance_tracker.adapters.enable_banking import (
    STRATEGY_LONGEST,
    BankError,
    BankErrorReason,
    EnableBankingClient,
    SourceAccount,
    map_transaction,
)
from finance_tracker.contract import Status
from finance_tracker.job_logging import configure_job_logging
from finance_tracker.settings import Settings

log = logging.getLogger("ingest")

OVERLAP_DAYS = 3
FIRST_RUN_DAYS = 730
CONSENT_WARN_DAYS = 7

RecordFailure = Callable[[dict, BankErrorReason], None]


@dataclass(frozen=True)
class IngestClients:
    bq: bigquery.Client
    gcs: storage.Client
    bank: EnableBankingClient


def since_date(
    last_booked: date | None,
    today: date,
    overlap_days: int = OVERLAP_DAYS,
    first_run_days: int = FIRST_RUN_DAYS,
    backfill_from: date | None = None,
) -> date:
    """Start date for the fetch. Always a date: the API needs date_from for full history."""
    if backfill_from:
        return backfill_from
    if last_booked is None:
        return today - timedelta(days=first_run_days)
    return last_booked - timedelta(days=overlap_days)


def fetch_strategy(last_booked: date | None) -> str | None:
    """A first pull asks for FIRST_RUN_DAYS, more than many banks give once the hour after the
    consent has passed (Enable Banking FAQ: then 90 days); "longest" gets what there is instead
    of an error. Later pulls ask for a few days and need no strategy."""
    return STRATEGY_LONGEST if last_booked is None else None


def select_new(raw_rows: list[dict], booked_refs: set[str]) -> list[dict]:
    """Rows to load: everything not already stored as booked, one row per entry_reference."""
    seen: set[str] = set()
    out = []
    for row in raw_rows:
        ref = str(row.get("entry_reference") or "")
        if not ref or ref in booked_refs or ref in seen:
            continue
        seen.add(ref)
        out.append(row)
    return out


def superseded_pending(stored_pending: dict[str, dict], reported: set[str]) -> list[dict]:
    """PBZ books a card authorization under a NEW entry_reference and stops listing the pending
    one, so the stored pending row would count twice forever. Every stored pending the bank no
    longer reports gets a superseding copy (status superseded, newest ingest wins in staging)."""
    out = []
    for ref, normalized in stored_pending.items():
        if ref in reported:
            continue
        out.append({**normalized, "status": Status.SUPERSEDED.value})
    return out


def consent_state(
    valid_until: datetime | None, now: datetime, warn_days: int = CONSENT_WARN_DAYS
) -> str:
    if valid_until is None:
        return "unknown"
    if valid_until <= now:
        return "expired"
    if valid_until - now <= timedelta(days=warn_days):
        return "expiring"
    return "active"


def _last_booked(bq: bigquery.Client, project: str, account_uid: str) -> date | None:
    row = next(
        iter(
            bq.query(
                f"""
                select max(date(json_value(normalized, '$.booking_date'))) as d
                from `{project}.raw.eb_transactions`
                where account_uid = @uid and json_value(normalized, '$.status') = 'booked'
                """,
                job_config=bigquery.QueryJobConfig(
                    query_parameters=[bigquery.ScalarQueryParameter("uid", "STRING", account_uid)]
                ),
            ).result()
        ),
        None,
    )
    return row["d"] if row else None


def _booked_refs(bq: bigquery.Client, project: str, account_uid: str, since: date) -> set[str]:
    sql = f"""
        select entry_reference from `{project}.raw.eb_transactions`
        where account_uid = @uid and json_value(normalized, '$.status') = 'booked'
          and date(json_value(normalized, '$.booking_date')) >= @since
    """
    params = [
        bigquery.ScalarQueryParameter("uid", "STRING", account_uid),
        bigquery.ScalarQueryParameter("since", "DATE", since),
    ]
    return {
        row["entry_reference"]
        for row in bq.query(
            sql, job_config=bigquery.QueryJobConfig(query_parameters=params)
        ).result()
    }


def _pending_rows(bq: bigquery.Client, project: str, account_uid: str, since: date) -> dict:
    """entry_reference -> latest normalized row of every pending still on file."""
    sql = f"""
        select entry_reference, normalized from `{project}.raw.eb_transactions`
        where account_uid = @uid and date(json_value(normalized, '$.booking_date')) >= @since
        qualify row_number() over (partition by entry_reference order by ingested_at desc) = 1
    """
    params = [
        bigquery.ScalarQueryParameter("uid", "STRING", account_uid),
        bigquery.ScalarQueryParameter("since", "DATE", since),
    ]
    out = {}
    for row in bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params)).result():
        normalized = (
            row["normalized"]
            if isinstance(row["normalized"], dict)
            else json.loads(row["normalized"])
        )
        if normalized.get("status") == Status.PENDING.value:
            out[row["entry_reference"]] = normalized
    return out


def _load_rows(bq: bigquery.Client, table: str, rows: list[dict]) -> None:
    if not rows:
        return
    job = bq.load_table_from_json(
        rows,
        table,
        job_config=bigquery.LoadJobConfig(write_disposition="WRITE_APPEND"),
    )
    job.result()


def ingest_account(
    settings: Settings, clients: IngestClients, account: dict, now: datetime
) -> dict:
    bq, gcs, client = clients.bq, clients.gcs, clients.bank
    uid = account["provider_account_uid"]
    backfill = os.environ.get("FT_BACKFILL_FROM")
    last_booked = _last_booked(bq, settings.project, uid)
    since = since_date(
        last_booked,
        now.date(),
        backfill_from=date.fromisoformat(backfill) if backfill else None,
    )
    raw_rows = list(client.transactions(uid, since, fetch_strategy(last_booked)))

    # Timestamped name: the job only has objectCreator, so it must never overwrite.
    blob = gcs.bucket(settings.landing_bucket).blob(
        f"landing/eb/{uid}/{now.strftime('%Y-%m-%dT%H%M%SZ')}.json"
    )
    blob.upload_from_string(
        json.dumps(raw_rows, ensure_ascii=False), content_type="application/json"
    )

    new_rows = select_new(raw_rows, _booked_refs(bq, settings.project, uid, since))
    source = SourceAccount(
        user_id=account["user_id"],
        account_id=account["account_id"],
        account_uid=uid,
        holder_name=account.get("holder_name"),
        bank_id=account["bank_id"],
    )
    load = []
    for row in new_rows:
        txn = map_transaction(row, source, ingested_at=now)
        load.append(
            {
                "account_uid": uid,
                "entry_reference": txn.entry_reference,
                "ingested_at": now.isoformat(),
                # JSON columns take the object itself in a load job, not a string
                "payload": row,
                "normalized": json.loads(txn.model_dump_json()),
            }
        )
    reported = {str(row.get("entry_reference") or "") for row in raw_rows}
    for normalized in superseded_pending(_pending_rows(bq, settings.project, uid, since), reported):
        load.append(
            {
                "account_uid": uid,
                "entry_reference": normalized["entry_reference"],
                "ingested_at": now.isoformat(),
                "payload": {"superseded": True, "ingested_at": now.isoformat()},
                "normalized": normalized,
            }
        )
    _load_rows(bq, f"{settings.project}.raw.eb_transactions", load)

    balances = client.balances(uid)
    _load_rows(
        bq,
        f"{settings.project}.raw.eb_balances",
        [
            {"account_uid": uid, "as_of": now.isoformat(), "payload": balance}
            for balance in balances
        ],
    )

    # a pull that worked clears the error the app shows (last_sync_error_*)
    bq.query(
        f"update `{settings.project}.core.accounts` set last_synced_at = @now, updated_at = @now, "
        "last_sync_error_at = null, last_sync_error_reason = null "
        "where provider_account_uid = @uid",
        job_config=bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("now", "TIMESTAMP", now),
                bigquery.ScalarQueryParameter("uid", "STRING", uid),
            ]
        ),
    ).result()

    state = consent_state(account.get("consent_valid_until"), now)
    summary = {
        "account_id": account["account_id"],
        "since": since.isoformat(),
        "fetched": len(raw_rows),
        "loaded": len(load),
        "balances": len(balances),
        "consent": state,
        "consent_valid_until": account.get("consent_valid_until").isoformat()
        if account.get("consent_valid_until")
        else None,
    }
    if state in ("expiring", "expired"):
        log.warning(
            "consent %s for %s (valid_until=%s)",
            state,
            account["account_id"],
            summary["consent_valid_until"],
            extra={"account_id": account["account_id"], "consent": state},
        )
    return summary


def record_sync_failure(
    bq: bigquery.Client, project: str, account: dict, reason: BankErrorReason, now: datetime
) -> None:
    """Stamp the failed pull on the account so the app can say why the data is old."""
    bq.query(
        f"update `{project}.core.accounts` set last_sync_error_at = @now, "
        "last_sync_error_reason = @reason, updated_at = @now where provider_account_uid = @uid",
        job_config=bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("now", "TIMESTAMP", now),
                bigquery.ScalarQueryParameter("reason", "STRING", reason.value),
                bigquery.ScalarQueryParameter("uid", "STRING", account["provider_account_uid"]),
            ]
        ),
    ).result()


def _took(started: float) -> dict:
    return {"duration_ms": round((time.perf_counter() - started) * 1000)}


def _record(record_failure: RecordFailure, account: dict, reason: BankErrorReason) -> None:
    try:
        record_failure(account, reason)
    except Exception:  # the job fails anyway and says why; only the app's note is missing
        log.exception(
            "could not record the failed sync of %s",
            account["account_id"],
            extra={"account_id": account["account_id"]},
        )


def sync_accounts(
    accounts: list[dict], sync_one: Callable[[dict], dict], record_failure: RecordFailure
) -> int:
    """Sync every account, even after one fails, and return how many failed. A bank error is
    logged with its reason and a hint for a human, anything else with its traceback; either
    way the reason is recorded on the account for the app."""
    failures = 0
    for account in accounts:
        account_id = account["account_id"]
        started = time.perf_counter()
        try:
            summary = sync_one(account)
            log.info("ingest %s", json.dumps(summary), extra={**summary, **_took(started)})
        except BankError as exc:
            failures += 1
            log.error(
                "bank sync failed for %s: %s. %s",
                account_id,
                exc,
                exc.hint,
                extra={
                    "account_id": account_id,
                    "reason": exc.reason.value,
                    "status": exc.status,
                    "provider_code": exc.provider_code,
                    "operation": exc.operation,
                    **_took(started),
                },
            )
            _record(record_failure, account, exc.reason)
        except Exception:  # one broken account must not stop the others; the job still fails
            failures += 1
            log.exception(
                "ingest failed for %s: %s",
                account_id,
                BankErrorReason.UNEXPECTED,
                extra={
                    "account_id": account_id,
                    "reason": BankErrorReason.UNEXPECTED.value,
                    **_took(started),
                },
            )
            _record(record_failure, account, BankErrorReason.UNEXPECTED)
    return failures


def main() -> None:
    configure_job_logging()
    settings = Settings.from_env()
    bq = bigquery.Client(project=settings.project, location=settings.bq_location)
    clients = IngestClients(
        bq,
        storage.Client(project=settings.project),
        EnableBankingClient(settings.eb_application_id, settings.eb_private_key),
    )
    now = datetime.now(UTC)
    accounts = active_accounts(bq, settings.project)
    if not accounts:
        log.warning("no active enable_banking accounts in core.accounts")
    failures = sync_accounts(
        accounts,
        lambda account: ingest_account(settings, clients, account, now),
        lambda account, reason: record_sync_failure(bq, settings.project, account, reason, now),
    )
    if failures:
        log.error("%d of %d account(s) failed", failures, len(accounts), extra={"failed": failures})
        raise SystemExit(f"{failures} account(s) failed")
    trigger_next_job(settings)


def trigger_next_job(settings: Settings) -> None:
    """Start the transform job (dbt + categorize) once new rows are in; FT_NEXT_JOB names it.
    Not awaited: the marts refresh a minute or two after the sync."""
    name = os.environ.get("FT_NEXT_JOB")
    if not name:
        return
    from finance_tracker.cloud_run import start_job

    start_job(settings.project, settings.region, name)
    log.info("triggered job %s", name)


if __name__ == "__main__":
    main()
