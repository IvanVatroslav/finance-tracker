# M0 (SPEC section 10): bucket, datasets, service accounts, secrets, scheduler.
# Security baseline: SPEC section 9. Hardened version: BACKLOG gate.

locals {
  datasets = ["raw", "staging", "core", "marts", "recaps"]
  jobs     = ["ingest", "csv-load", "categorize", "recap", "consent-service", "erase", "broker"]
}

resource "google_project_service" "apis" {
  for_each = toset([
    "cloudresourcemanager.googleapis.com", "run.googleapis.com", "cloudscheduler.googleapis.com", "bigquery.googleapis.com",
    "storage.googleapis.com", "secretmanager.googleapis.com", "aiplatform.googleapis.com",
    "artifactregistry.googleapis.com", "cloudbuild.googleapis.com", "eventarc.googleapis.com",
    "iap.googleapis.com", "iamcredentials.googleapis.com", "iam.googleapis.com",
  ])
  service            = each.value
  disable_on_destroy = false
}

resource "google_storage_bucket" "landing" {
  depends_on                  = [google_project_service.apis]
  name                        = var.landing_bucket
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  # Raw bank payloads (landing/eb/) carry counterparty IBANs and free text: deleted after 90 days,
  # like the raw partitions (owner, 2026-09-22). Recaps are aggregates and stay.
  lifecycle_rule {
    condition {
      age            = 90
      matches_prefix = ["landing/"]
    }
    action { type = "Delete" }
  }
  lifecycle_rule {
    condition { age = 90 }
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
  }
}

resource "google_bigquery_dataset" "ds" {
  depends_on = [google_project_service.apis]
  for_each   = toset(local.datasets)
  dataset_id = each.value
  location   = var.bq_location
}

resource "google_service_account" "job" {
  for_each     = toset(local.jobs)
  account_id   = "ft-${each.value}"
  display_name = "finance-tracker ${each.value}"
}

resource "google_secret_manager_secret" "eb_app_id" {
  depends_on = [google_project_service.apis]
  secret_id  = "enable-banking-application-id"
  replication {
    user_managed {
      replicas { location = var.region }
    }
  }
}

resource "google_secret_manager_secret" "eb_private_key" {
  depends_on = [google_project_service.apis]
  secret_id  = "enable-banking-private-key"
  replication {
    user_managed {
      replicas { location = var.region }
    }
  }
}

# TODO(M0): org policy constraints/gcp.resourceLocations = in:eu-locations (needs org-level
# permission; if the project has no org, document the manual check instead).

# Budget alert (SPEC section 9). Email goes to the billing account admins by default.
resource "google_project_service" "billingbudgets" {
  count              = var.billing_account == "" ? 0 : 1
  service            = "billingbudgets.googleapis.com"
  disable_on_destroy = false
}

resource "google_billing_budget" "monthly" {
  count           = var.billing_account == "" ? 0 : 1
  depends_on      = [google_project_service.billingbudgets]
  billing_account = var.billing_account
  display_name    = "finance-tracker monthly"

  budget_filter {
    projects = ["projects/${data.google_project.this.number}"]
  }

  amount {
    specified_amount {
      currency_code = var.budget_currency
      units         = tostring(var.budget_amount)
    }
  }

  threshold_rules {
    threshold_percent = 0.5
  }
  threshold_rules {
    threshold_percent = 0.9
  }
  threshold_rules {
    threshold_percent = 1.0
    spend_basis       = "FORECASTED_SPEND"
  }

  # the owner's e-mail explicitly (owner, 2026-09-21: "javi kad je preslo 5 eura"), plus the
  # billing admins Google mails by default
  all_updates_rule {
    monitoring_notification_channels = var.alert_email == "" ? [] : [google_monitoring_notification_channel.email[0].id]
    disable_default_iam_recipients   = false
  }
}

data "google_project" "this" {}
