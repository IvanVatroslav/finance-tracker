# M5: the recap job (aggregates from marts -> model on the platform -> recaps.monthly + GCS),
# monthly on the 1st at 07:00 Zagreb, on the ft-recap service account.

variable "recap_model" {
  type        = string
  description = "Model for the monthly recap: gemini-* or claude-* (see categorize_model)"
  default     = "gemini-2.5-flash"
}

locals {
  recap_sa = google_service_account.job["recap"].email
}

resource "google_project_iam_member" "recap_bq_jobuser" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${local.recap_sa}"
}

resource "google_bigquery_dataset_iam_member" "recap_marts_viewer" {
  dataset_id = google_bigquery_dataset.ds["marts"].dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${local.recap_sa}"
}

resource "google_bigquery_dataset_iam_member" "recap_recaps_editor" {
  dataset_id = google_bigquery_dataset.ds["recaps"].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${local.recap_sa}"
}

resource "google_storage_bucket_iam_member" "recap_landing" {
  bucket = google_storage_bucket.landing.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${local.recap_sa}"
}

resource "google_project_iam_member" "recap_aiplatform" {
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${local.recap_sa}"
}

resource "google_cloud_run_v2_job" "recap" {
  depends_on = [google_project_service.apis]
  name       = "recap"
  location   = var.region

  template {
    task_count = 1
    template {
      service_account = local.recap_sa
      max_retries     = 1
      timeout         = "900s"
      containers {
        image   = local.image
        command = ["python", "-m", "finance_tracker.jobs.recap"]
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
          name  = "RECAP_MODEL"
          value = var.recap_model
        }
        env {
          name  = "RECAP_REGION"
          value = var.categorize_region
        }
        env {
          name  = "APP_URL"
          value = google_cloud_run_v2_service.app.uri
        }
        resources {
          limits = { cpu = "1", memory = "512Mi" }
        }
      }
    }
  }
}

# The schedule passes env overrides (FT_RECAP_SLOT), which run.invoker does not allow
# (run.jobs.runWithOverrides): every scheduled run was PERMISSION_DENIED until 2026-09-27.
resource "google_cloud_run_v2_job_iam_member" "scheduler_invokes_recap" {
  name     = google_cloud_run_v2_job.recap.name
  location = var.region
  role     = "roles/run.jobsExecutorWithOverrides"
  member   = "serviceAccount:${google_service_account.scheduler.email}"
}

# The monthly recap lands on each user's own day and hour (Postavke: the 1st, the first working
# day, or a day of the month; 07/12/17/20 Zagreb). The job runs at every slot hour of the first
# days of a month with FT_RECAP_SLOT=1 and writes only for users whose slot this is.
resource "google_cloud_scheduler_job" "recap_monthly" {
  depends_on = [google_project_service.apis]
  name       = "recap-monthly"
  region     = var.region
  schedule   = "0 7,12,17,20 1-28 * *"
  time_zone  = "Europe/Zagreb"

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.project_id}/locations/${var.region}/jobs/${google_cloud_run_v2_job.recap.name}:run"
    headers     = { "Content-Type" = "application/json" }
    body = base64encode(jsonencode({
      overrides = {
        containerOverrides = [{ env = [{ name = "FT_RECAP_SLOT", value = "1" }] }]
      }
    }))
    oauth_token {
      service_account_email = google_service_account.scheduler.email
    }
  }
}

# The weekly verdict (finance_tracker.recap.weekly, owner 2026-10-18): Mondays at 07:00 Zagreb,
# after the 06:00 ingest, one row per user and week.
resource "google_cloud_scheduler_job" "recap_weekly" {
  depends_on = [google_project_service.apis]
  name       = "recap-weekly"
  region     = var.region
  schedule   = "0 7 * * 1"
  time_zone  = "Europe/Zagreb"

  # Once a week with no catch-up slot (recap_monthly has four a day): retry like ingest_daily.
  retry_config {
    retry_count          = 2
    min_backoff_duration = "300s"
  }

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.project_id}/locations/${var.region}/jobs/${google_cloud_run_v2_job.recap.name}:run"
    headers     = { "Content-Type" = "application/json" }
    body = base64encode(jsonencode({
      overrides = {
        containerOverrides = [{ env = [{ name = "FT_RECAP_WEEKLY", value = "1" }] }]
      }
    }))
    oauth_token {
      service_account_email = google_service_account.scheduler.email
    }
  }
}

resource "google_bigquery_table" "recaps_weekly_verdict" {
  dataset_id = google_bigquery_dataset.ds["recaps"].dataset_id
  table_id   = "weekly_verdict"
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "week_start", type = "DATE", mode = "REQUIRED", description = "the Monday" },
    { name = "verdict", type = "STRING", mode = "REQUIRED", description = "chill | usual | over, decided by the rule" },
    { name = "sentence", type = "STRING", mode = "REQUIRED", description = "the model's one sentence" },
    { name = "facts_json", type = "JSON", mode = "REQUIRED", description = "the numbers the sentence was written from" },
    { name = "model", type = "STRING", mode = "NULLABLE" },
    { name = "prompt_version", type = "STRING", mode = "NULLABLE" },
    { name = "created_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
  deletion_protection = false
}

# Godišnji pregled (finance_tracker.recap.year): written on demand, every version kept
resource "google_bigquery_table" "recaps_yearly" {
  dataset_id = google_bigquery_dataset.ds["recaps"].dataset_id
  table_id   = "yearly"
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "year", type = "INT64", mode = "REQUIRED" },
    { name = "cards_json", type = "JSON", mode = "REQUIRED", description = "[{key, title, figure, rows, text}]" },
    { name = "facts_json", type = "JSON", mode = "REQUIRED", description = "the aggregates the cards were written from" },
    { name = "model", type = "STRING", mode = "NULLABLE" },
    { name = "prompt_version", type = "STRING", mode = "NULLABLE" },
    { name = "created_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
  deletion_protection = false
}

resource "google_monitoring_alert_policy" "recap_failed" {
  count        = var.alert_email == "" ? 0 : 1
  display_name = "recap job failed"
  combiner     = "OR"
  conditions {
    display_name = "failed task attempt"
    condition_threshold {
      filter          = "resource.type = \"cloud_run_job\" AND resource.labels.job_name = \"recap\" AND metric.type = \"run.googleapis.com/job/completed_task_attempt_count\" AND metric.labels.result = \"failed\""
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

# core is not a dataset the recap job may read (gate 0: no person data for the model's job);
# only the one table it needs. Never a seed table: `dbt seed` recreates it and drops table IAM.
resource "google_bigquery_table_iam_member" "recap_core_tables" {
  for_each   = toset(["user_settings"])
  dataset_id = google_bigquery_dataset.ds["core"].dataset_id
  table_id   = each.value
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${local.recap_sa}"
}

# The recap's balance line puts the broker value beside the bank balance (prompt v7, 2026-09-22);
# the positions live in raw, which the recap job may not read as a dataset. Missing until
# 2026-10-18: every scheduled run was PERMISSION_DENIED before, so the 403 never showed.
resource "google_bigquery_table_iam_member" "recap_raw_tables" {
  for_each   = toset(["broker_positions"])
  dataset_id = google_bigquery_dataset.ds["raw"].dataset_id
  table_id   = each.value
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${local.recap_sa}"
}
