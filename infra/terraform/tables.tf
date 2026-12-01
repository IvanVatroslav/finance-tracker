# Tables that jobs write to (SPEC section 5). dbt owns staging.* and marts.*; seeds own
# core.categories and core.merchant_rules.

locals {
  raw_eb_transactions_schema = jsonencode([
    { name = "account_uid", type = "STRING", mode = "REQUIRED" },
    { name = "entry_reference", type = "STRING", mode = "REQUIRED" },
    { name = "ingested_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "payload", type = "JSON", mode = "REQUIRED", description = "Enable Banking transaction as returned" },
    { name = "normalized", type = "JSON", mode = "REQUIRED", description = "finance_tracker.contract.Transaction produced by the adapter" },
  ])
  raw_csv_transactions_schema = jsonencode([
    { name = "source_file", type = "STRING", mode = "REQUIRED" },
    { name = "row_number", type = "INT64", mode = "REQUIRED" },
    { name = "ingested_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "payload", type = "JSON", mode = "REQUIRED", description = "finance_tracker.contract.Transaction produced by the CSV adapter" },
  ])
  raw_eb_balances_schema = jsonencode([
    { name = "account_uid", type = "STRING", mode = "REQUIRED" },
    { name = "as_of", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "payload", type = "JSON", mode = "REQUIRED" },
  ])
  core_users_schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "created_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
  core_accounts_schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "account_id", type = "STRING", mode = "REQUIRED" },
    { name = "bank_id", type = "STRING", mode = "REQUIRED" },
    { name = "provider", type = "STRING", mode = "REQUIRED" },
    { name = "provider_account_uid", type = "STRING", mode = "NULLABLE" },
    { name = "holder_name", type = "STRING", mode = "NULLABLE", description = "Used to detect 'counterparty is the owner' on card payments" },
    { name = "iban_masked", type = "STRING", mode = "NULLABLE", description = "last 4 only" },
    { name = "currency", type = "STRING", mode = "NULLABLE" },
    { name = "product", type = "STRING", mode = "NULLABLE" },
    { name = "consent_valid_until", type = "TIMESTAMP", mode = "NULLABLE" },
    { name = "consent_status", type = "STRING", mode = "REQUIRED", description = "active | expiring | expired | revoked" },
    { name = "last_synced_at", type = "TIMESTAMP", mode = "NULLABLE" },
    { name = "nickname", type = "STRING", mode = "NULLABLE", description = "the user's own name for the account" },
    { name = "hidden", type = "BOOL", mode = "NULLABLE", description = "true: not listed and not counted in the balance; its transactions still count" },
    { name = "updated_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "last_sync_error_at", type = "TIMESTAMP", mode = "NULLABLE", description = "the last pull from the bank failed; cleared by the next one that works" },
    { name = "last_sync_error_reason", type = "STRING", mode = "NULLABLE", description = "consent | bank_unavailable | rate_limited | invalid_request | app_access | unexpected" },
  ])
  core_merchants_schema = jsonencode([
    { name = "merchant_key", type = "STRING", mode = "REQUIRED" },
    { name = "display_name", type = "STRING", mode = "NULLABLE" },
    { name = "category_id", type = "STRING", mode = "REQUIRED" },
    { name = "source", type = "STRING", mode = "REQUIRED", description = "rule | llm | manual" },
    { name = "confidence", type = "FLOAT64", mode = "NULLABLE" },
    { name = "classified_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "model", type = "STRING", mode = "NULLABLE" },
    { name = "prompt_version", type = "STRING", mode = "NULLABLE" },
  ])
  raw_manual_transactions_schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "transaction_ref", type = "STRING", mode = "REQUIRED", description = "uuid; transaction_id = sha256('manual|manual|' || ref)" },
    { name = "booking_date", type = "DATE", mode = "REQUIRED" },
    { name = "amount", type = "NUMERIC", mode = "REQUIRED", description = "signed, negative = spend" },
    { name = "currency", type = "STRING", mode = "REQUIRED" },
    { name = "counterparty_name", type = "STRING", mode = "REQUIRED" },
    { name = "remittance_info", type = "STRING", mode = "NULLABLE" },
    { name = "created_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
  core_user_categories_schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "category_id", type = "STRING", mode = "REQUIRED", description = "u_<slug>, unique per user" },
    { name = "name", type = "STRING", mode = "REQUIRED" },
    { name = "created_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
  core_category_overrides_schema = jsonencode([
    { name = "transaction_id", type = "STRING", mode = "REQUIRED" },
    { name = "category_id", type = "STRING", mode = "REQUIRED" },
    { name = "note", type = "STRING", mode = "NULLABLE" },
    { name = "set_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
}

# Raw payloads carry counterparty IBANs and free text: partitions expire after 90 days (owner,
# 2026-09-22). staging.transactions is incremental and keeps the history; a normalizer change is
# applied there with `dbt run-operation renormalize`, never with a full refresh of staging.
resource "google_bigquery_table" "raw_eb_transactions" {
  dataset_id          = google_bigquery_dataset.ds["raw"].dataset_id
  table_id            = "eb_transactions"
  schema              = local.raw_eb_transactions_schema
  deletion_protection = true
  time_partitioning {
    type          = "DAY"
    field         = "ingested_at"
    expiration_ms = 90 * 24 * 3600 * 1000
  }
  clustering = ["account_uid"]
}

resource "google_bigquery_table" "raw_csv_transactions" {
  dataset_id          = google_bigquery_dataset.ds["raw"].dataset_id
  table_id            = "csv_transactions"
  schema              = local.raw_csv_transactions_schema
  deletion_protection = true
  time_partitioning {
    type  = "DAY"
    field = "ingested_at"
  }
}

resource "google_bigquery_table" "raw_eb_balances" {
  dataset_id          = google_bigquery_dataset.ds["raw"].dataset_id
  table_id            = "eb_balances"
  schema              = local.raw_eb_balances_schema
  deletion_protection = false
  time_partitioning {
    type  = "DAY"
    field = "as_of"
  }
}

resource "google_bigquery_table" "core_users" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "users"
  schema              = local.core_users_schema
  deletion_protection = false
}

resource "google_bigquery_table" "core_accounts" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "accounts"
  schema              = local.core_accounts_schema
  deletion_protection = true
}

resource "google_bigquery_table" "core_merchants" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "merchants"
  schema              = local.core_merchants_schema
  deletion_protection = false
}

resource "google_bigquery_table" "core_category_overrides" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "category_overrides"
  schema              = local.core_category_overrides_schema
  deletion_protection = false
}

resource "google_bigquery_table" "recaps_monthly" {
  dataset_id = google_bigquery_dataset.ds["recaps"].dataset_id
  table_id   = "monthly"
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "month", type = "DATE", mode = "REQUIRED" },
    { name = "markdown", type = "STRING", mode = "REQUIRED" },
    { name = "aggregates_json", type = "JSON", mode = "NULLABLE" },
    { name = "model", type = "STRING", mode = "NULLABLE" },
    { name = "prompt_version", type = "STRING", mode = "NULLABLE" },
    { name = "created_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
  deletion_protection = false
}

# entered by hand in the app (cash, things the bank never sees); staging unions them in
resource "google_bigquery_table" "raw_manual_transactions" {
  dataset_id          = google_bigquery_dataset.ds["raw"].dataset_id
  table_id            = "manual_transactions"
  schema              = local.raw_manual_transactions_schema
  deletion_protection = false
}

resource "google_bigquery_table" "core_user_categories" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "user_categories"
  schema              = local.core_user_categories_schema
  deletion_protection = false
}

# savings goals (finance_tracker.goals): "5.000 more than on the day it was set, by the deadline"
resource "google_bigquery_table" "core_savings_goals" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "savings_goals"
  deletion_protection = false
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "goal_id", type = "STRING", mode = "REQUIRED" },
    { name = "name", type = "STRING", mode = "REQUIRED" },
    { name = "target_amount", type = "NUMERIC", mode = "REQUIRED", description = "EUR to save on top of the baseline" },
    { name = "deadline", type = "DATE", mode = "REQUIRED" },
    { name = "baseline_bank", type = "NUMERIC", mode = "REQUIRED", description = "bank balance when the goal was set" },
    { name = "baseline_broker", type = "NUMERIC", mode = "NULLABLE", description = "broker value then; null = no broker" },
    { name = "created_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
}

# Keks Pay money a friend sent back for a bill the user paid (owner, 2026-09-22): the credit then
# nets against that bill's merchant and category instead of Osobe. bill null = "not for a bill".
resource "google_bigquery_table" "core_settlement_links" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "settlement_links"
  deletion_protection = false
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "credit_transaction_id", type = "STRING", mode = "REQUIRED" },
    { name = "bill_transaction_id", type = "STRING", mode = "NULLABLE" },
    { name = "decided_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
}

# "Jednokratni trošak" (owner, 2026-09-23): a big one-off (a car) counts in the totals but not in
# averages and comparisons. The latest row per transaction wins, so unmarking is a new row.
resource "google_bigquery_table" "core_one_off_marks" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "one_off_marks"
  deletion_protection = false
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "transaction_id", type = "STRING", mode = "REQUIRED" },
    { name = "is_one_off", type = "BOOLEAN", mode = "REQUIRED" },
    { name = "set_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
}

# Putovanja i projekti (owner, 2026-09-23): a name and a range; the marks tick or untick a
# transaction (latest row per event and transaction wins). A view only, the marts never read it.
resource "google_bigquery_table" "core_events" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "events"
  deletion_protection = false
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "event_id", type = "STRING", mode = "REQUIRED" },
    { name = "name", type = "STRING", mode = "REQUIRED" },
    { name = "date_from", type = "DATE", mode = "REQUIRED" },
    { name = "date_to", type = "DATE", mode = "REQUIRED" },
    { name = "created_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
}

resource "google_bigquery_table" "core_event_marks" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "event_marks"
  deletion_protection = false
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "event_id", type = "STRING", mode = "REQUIRED" },
    { name = "transaction_id", type = "STRING", mode = "REQUIRED" },
    { name = "included", type = "BOOLEAN", mode = "REQUIRED" },
    { name = "set_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
}

# "Riješeno" on Neobično: a signal the user has looked at stays hidden (kind + ref)
resource "google_bigquery_table" "core_dismissed_signals" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "dismissed_signals"
  deletion_protection = false
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "kind", type = "STRING", mode = "REQUIRED" },
    { name = "ref", type = "STRING", mode = "REQUIRED", description = "transaction_id, the day (big_day) or month|category_id (category)" },
    { name = "dismissed_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
}

# per-user preferences the app writes; today only the recap slot (finance_tracker.recap.schedule)
resource "google_bigquery_table" "core_user_settings" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "user_settings"
  deletion_protection = false
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "recap_rule", type = "STRING", mode = "REQUIRED", description = "first | first_workday | day" },
    { name = "recap_day", type = "INT64", mode = "REQUIRED", description = "1..28, used by rule day" },
    { name = "recap_hour", type = "INT64", mode = "REQUIRED", description = "7 | 12 | 17 | 20, Europe/Zagreb" },
    { name = "updated_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
}

# Broker snapshots (BACKLOG investments 1): a broker is a balance feed, one row per run
resource "google_bigquery_table" "raw_broker_positions" {
  dataset_id          = google_bigquery_dataset.ds["raw"].dataset_id
  table_id            = "broker_positions"
  deletion_protection = false
  time_partitioning {
    type  = "DAY"
    field = "as_of"
  }
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "provider", type = "STRING", mode = "REQUIRED" },
    { name = "as_of", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "currency", type = "STRING", mode = "REQUIRED" },
    { name = "total_value", type = "FLOAT64", mode = "REQUIRED" },
    { name = "cash", type = "FLOAT64", mode = "REQUIRED" },
    { name = "invested_value", type = "FLOAT64", mode = "REQUIRED" },
    { name = "unrealized_pl", type = "FLOAT64", mode = "REQUIRED" },
    { name = "positions_count", type = "INT64", mode = "REQUIRED" },
    { name = "payload", type = "JSON", mode = "REQUIRED", description = "summary + positions as returned" },
  ])
}
