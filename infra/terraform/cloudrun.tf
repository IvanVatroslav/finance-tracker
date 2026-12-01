# M1: ingest as a Cloud Run job on a daily schedule, minimal IAM per job, alerts on failure
# and on consent expiry (SPEC section 3 component 2, section 9).

variable "alert_email" {
  type        = string
  description = "Where failure and consent-expiry alerts go; empty disables the channel"
  default     = ""
}

variable "image_tag" {
  type    = string
  default = "latest"
}

locals {
  image = "${var.region}-docker.pkg.dev/${var.project_id}/finance-tracker/jobs:${var.image_tag}"
}

resource "google_artifact_registry_repository" "jobs" {
  depends_on    = [google_project_service.apis]
  location      = var.region
  repository_id = "finance-tracker"
  format        = "DOCKER"

  # every build leaves the previous digest untagged; 30 GB of them were ~90 % of the bill.
  # KEEP wins over DELETE, so the last 5 digests per image stay for a rollback.
  cleanup_policy_dry_run = false
  cleanup_policies {
    id     = "delete-untagged"
    action = "DELETE"
    condition {
      tag_state = "UNTAGGED"
    }
  }
  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"
    most_recent_versions {
      keep_count = 5
    }
  }
}

# ---- IAM for the ingest service account: only what the job touches ----------------------

resource "google_project_iam_member" "ingest_bq_jobuser" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.job["ingest"].email}"
}

resource "google_bigquery_dataset_iam_member" "ingest_raw" {
  dataset_id = google_bigquery_dataset.ds["raw"].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.job["ingest"].email}"
}

resource "google_bigquery_dataset_iam_member" "ingest_core" {
  dataset_id = google_bigquery_dataset.ds["core"].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.job["ingest"].email}"
}

resource "google_storage_bucket_iam_member" "ingest_landing" {
  bucket = google_storage_bucket.landing.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${google_service_account.job["ingest"].email}"
}

resource "google_secret_manager_secret_iam_member" "ingest_secrets" {
  for_each  = { app_id = google_secret_manager_secret.eb_app_id.secret_id, key = google_secret_manager_secret.eb_private_key.secret_id }
  secret_id = each.value
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.job["ingest"].email}"
}

# ---- The job ----------------------------------------------------------------------------

resource "google_cloud_run_v2_job" "ingest" {
  depends_on = [google_project_service.apis]
  name       = "ingest"
  location   = var.region

  template {
    task_count = 1
    template {
      service_account = google_service_account.job["ingest"].email
      max_retries     = 1
      timeout         = "900s"
      containers {
        image   = local.image
        command = ["python", "-m", "finance_tracker.jobs.ingest"]
        env {
          name  = "GCP_PROJECT"
          value = var.project_id
        }
        env {
          name  = "LANDING_BUCKET"
          value = google_storage_bucket.landing.name
        }
        env {
          name  = "BQ_LOCATION"
          value = var.bq_location
        }
        env {
          name  = "FT_NEXT_JOB"
          value = "transform" # google_cloud_run_v2_job.transform; a literal avoids a dependency cycle
        }
        resources {
          limits = { cpu = "1", memory = "512Mi" }
        }
      }
    }
  }
}

# ---- Daily schedule, 06:00 Europe/Zagreb ------------------------------------------------

resource "google_service_account" "scheduler" {
  account_id   = "ft-scheduler"
  display_name = "finance-tracker scheduler"
}

resource "google_cloud_run_v2_job_iam_member" "scheduler_invokes_ingest" {
  name     = google_cloud_run_v2_job.ingest.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.scheduler.email}"
}

resource "google_cloud_scheduler_job" "ingest_daily" {
  depends_on = [google_project_service.apis]
  name       = "ingest-daily"
  region     = var.region
  schedule   = "0 6 * * *"
  time_zone  = "Europe/Zagreb"

  # One 503 from the Run API skipped the whole day on 2026-10-22; retry 5 then 10 minutes later.
  retry_config {
    retry_count          = 2
    min_backoff_duration = "300s"
  }

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.project_id}/locations/${var.region}/jobs/${google_cloud_run_v2_job.ingest.name}:run"
    oauth_token {
      service_account_email = google_service_account.scheduler.email
    }
  }
}

# ---- Alerts -----------------------------------------------------------------------------

resource "google_monitoring_notification_channel" "email" {
  count        = var.alert_email == "" ? 0 : 1
  display_name = "finance-tracker owner"
  type         = "email"
  labels       = { email_address = var.alert_email }
}

# A log-match alert, not the task-failure metric, so the mail names the bank error's reason
# (jsonPayload.reason from finance_tracker.job_logging). Every ingest failure logs an ERROR: each
# failed account, the "N account(s) failed" line and an uncaught crash (the excepthook). A task
# killed without a word (timeout, OOM) is caught by "ingest did not land today" at 07:30.
# A log-match policy holds exactly one condition, so it replaces the metric one (same count).
resource "google_monitoring_alert_policy" "ingest_failed" {
  count        = var.alert_email == "" ? 0 : 1
  display_name = "ingest job failed"
  combiner     = "OR"
  conditions {
    display_name = "ingest logged an error"
    condition_matched_log {
      filter = "resource.type=\"cloud_run_job\" AND resource.labels.job_name=\"ingest\" AND severity>=ERROR"
      label_extractors = {
        reason     = "EXTRACT(jsonPayload.reason)"
        account_id = "EXTRACT(jsonPayload.account_id)"
      }
    }
  }
  notification_channels = [google_monitoring_notification_channel.email[0].id]
  alert_strategy {
    notification_rate_limit {
      period = "3600s"
    }
    auto_close = "86400s"
  }
  documentation {
    mime_type = "text/markdown"
    content   = <<-EOT
      Bank sync failed: reason **$${log.extracted_label.reason}**, account $${log.extracted_label.account_id}.
      - consent: renew the bank consent in the app (Postavke > bank > Obnovi suglasnost).
      - bank_unavailable, rate_limited: usually temporary; the next daily run catches up.
      - invalid_request, app_access, unexpected: read the job log (the message and stack_trace).
      An empty reason means a crash outside the bank calls: see the job log.
    EOT
  }
}

resource "google_logging_metric" "consent_expiring" {
  name = "consent_expiring"
  # textPayload until the jobs image with JSON logs is deployed, jsonPayload.message after
  filter = "resource.type=\"cloud_run_job\" AND resource.labels.job_name=\"ingest\" AND severity>=WARNING AND (textPayload:\"consent expir\" OR jsonPayload.message:\"consent expir\")"
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
  }
}

resource "google_monitoring_alert_policy" "consent_expiring" {
  count        = var.alert_email == "" ? 0 : 1
  display_name = "bank consent expiring"
  combiner     = "OR"
  conditions {
    display_name = "consent expiring or expired logged by ingest"
    condition_threshold {
      filter          = "resource.type = \"cloud_run_job\" AND metric.type = \"logging.googleapis.com/user/${google_logging_metric.consent_expiring.name}\""
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "0s"
      aggregations {
        alignment_period   = "3600s"
        per_series_aligner = "ALIGN_SUM"
      }
    }
  }
  notification_channels = [google_monitoring_notification_channel.email[0].id]
  alert_strategy {
    auto_close = "86400s"
  }
}

# "Did the ingest land by 07:00?" Cloud Monitoring cannot watch a daily cadence (absence
# conditions stop at 23h30m), so a tiny job at 07:30 Zagreb runs `dbt source freshness` on
# core.accounts (ingest stamps last_synced_at on every run, rows or not; error after 25 h) and
# fails when it is stale; the failure alerts like every other job.
resource "google_cloud_run_v2_job" "freshness" {
  depends_on = [google_project_service.apis]
  name       = "freshness"
  location   = var.region

  template {
    task_count = 1
    template {
      service_account = local.transform_sa
      max_retries     = 0
      timeout         = "600s"
      containers {
        image   = local.image
        command = ["python", "-m", "dbt.cli.main", "source", "freshness", "--select", "source:core.accounts", "--target", "prod"]
        env {
          name  = "GCP_PROJECT"
          value = var.project_id
        }
        resources {
          limits = { cpu = "1", memory = "1Gi" }
        }
      }
    }
  }
}

resource "google_cloud_run_v2_job_iam_member" "scheduler_invokes_freshness" {
  name     = google_cloud_run_v2_job.freshness.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.scheduler.email}"
}

resource "google_cloud_scheduler_job" "freshness_daily" {
  depends_on = [google_project_service.apis]
  name       = "freshness-daily"
  region     = var.region
  schedule   = "30 7 * * *"
  time_zone  = "Europe/Zagreb"

  retry_config {
    retry_count          = 2
    min_backoff_duration = "300s"
  }

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.project_id}/locations/${var.region}/jobs/${google_cloud_run_v2_job.freshness.name}:run"
    oauth_token {
      service_account_email = google_service_account.scheduler.email
    }
  }
}

resource "google_monitoring_alert_policy" "ingest_not_landed" {
  count        = var.alert_email == "" ? 0 : 1
  display_name = "ingest did not land today"
  combiner     = "OR"
  conditions {
    display_name = "freshness job failed: core.accounts.last_synced_at older than 25 h"
    condition_threshold {
      filter          = "resource.type = \"cloud_run_job\" AND resource.labels.job_name = \"freshness\" AND metric.type = \"run.googleapis.com/job/completed_task_attempt_count\" AND metric.labels.result = \"failed\""
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "0s"
      aggregations {
        alignment_period   = "3600s"
        per_series_aligner = "ALIGN_SUM"
      }
    }
  }
  notification_channels = [google_monitoring_notification_channel.email[0].id]
  alert_strategy {
    auto_close = "86400s"
  }
}
