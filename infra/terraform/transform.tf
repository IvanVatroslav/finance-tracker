# M4: the transform job (dbt seed + staging, categorize with an LLM on the Gemini Enterprise
# Agent Platform in the EU, dbt marts). Runs on the ft-categorize service account. The ingest job
# triggers it when it finishes (FT_NEXT_JOB), so there is no separate schedule.

variable "categorize_model" {
  type        = string
  description = "Model for unknown merchants: gemini-* (REST, europe-west1) or claude-* (Anthropic SDK, region eu; needs partner-model quota)"
  default     = "gemini-2.5-flash"
}

variable "categorize_region" {
  type        = string
  description = "Platform region for the model; empty picks europe-west1 for Gemini and eu for Claude"
  default     = ""
}

locals {
  transform_sa = google_service_account.job["categorize"].email
}

resource "google_project_iam_member" "transform_bq_jobuser" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${local.transform_sa}"
}

# dbt rewrites staging and marts and reads raw; categorize writes core.merchants
resource "google_bigquery_dataset_iam_member" "transform_editor" {
  for_each   = toset(["staging", "core", "marts"])
  dataset_id = google_bigquery_dataset.ds[each.value].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${local.transform_sa}"
}

resource "google_bigquery_dataset_iam_member" "transform_raw_viewer" {
  dataset_id = google_bigquery_dataset.ds["raw"].dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${local.transform_sa}"
}

resource "google_project_iam_member" "transform_aiplatform" {
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${local.transform_sa}"
}

resource "google_cloud_run_v2_job" "transform" {
  depends_on = [google_project_service.apis]
  name       = "transform"
  location   = var.region

  template {
    task_count = 1
    template {
      service_account = local.transform_sa
      max_retries     = 0
      timeout         = "1800s"
      containers {
        image   = local.image
        command = ["python", "-m", "finance_tracker.jobs.transform"]
        env {
          name  = "GCP_PROJECT"
          value = var.project_id
        }
        env {
          name  = "BQ_LOCATION"
          value = var.bq_location
        }
        env {
          name  = "CATEGORIZE_MODEL"
          value = var.categorize_model
        }
        env {
          name  = "CATEGORIZE_REGION"
          value = var.categorize_region
        }
        env {
          name  = "APP_URL"
          value = google_cloud_run_v2_service.app.uri
        }
        resources {
          limits = { cpu = "1", memory = "1Gi" }
        }
      }
    }
  }
}

# ingest starts transform when it is done
resource "google_cloud_run_v2_job_iam_member" "ingest_runs_transform" {
  name     = google_cloud_run_v2_job.transform.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.job["ingest"].email}"
}

resource "google_monitoring_alert_policy" "transform_failed" {
  count        = var.alert_email == "" ? 0 : 1
  display_name = "transform job failed"
  combiner     = "OR"
  conditions {
    display_name = "failed task attempt"
    condition_threshold {
      filter          = "resource.type = \"cloud_run_job\" AND resource.labels.job_name = \"transform\" AND metric.type = \"run.googleapis.com/job/completed_task_attempt_count\" AND metric.labels.result = \"failed\""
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
