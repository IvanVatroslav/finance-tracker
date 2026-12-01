# GDPR art. 17: deleting a user touches raw, staging, core, marts, recaps and the bucket, which
# the app must not be able to write. Its own job and service account; the app only starts it.
locals {
  erase_sa = google_service_account.job["erase"].email
}

resource "google_project_iam_member" "erase_bq_jobuser" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${local.erase_sa}"
}

resource "google_bigquery_dataset_iam_member" "erase_editor" {
  for_each   = toset(["raw", "staging", "core", "marts", "recaps"])
  dataset_id = google_bigquery_dataset.ds[each.value].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${local.erase_sa}"
}

# the key is not a row: the job destroys it, with the app's write-only role (no versions.access)
# and only on `t212-*`, so a GDPR erase cannot leave the broker credentials behind.
resource "google_project_iam_member" "erase_destroys_broker_secrets" {
  project = var.project_id
  role    = google_project_iam_custom_role.app_secret_writer.name
  member  = "serviceAccount:${local.erase_sa}"
  condition {
    title      = "only broker key secrets"
    expression = "resource.name.startsWith(\"projects/${data.google_project.this.number}/secrets/t212-\")"
  }
}

resource "google_storage_bucket_iam_member" "erase_landing" {
  bucket = google_storage_bucket.landing.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${local.erase_sa}"
}

resource "google_cloud_run_v2_job" "erase" {
  depends_on = [google_project_service.apis]
  name       = "erase"
  location   = var.region

  template {
    task_count = 1
    template {
      service_account = local.erase_sa
      max_retries     = 0
      timeout         = "900s"
      containers {
        image   = local.image
        command = ["python", "-m", "finance_tracker.jobs.erase"]
        env {
          name  = "GCP_PROJECT"
          value = var.project_id
        }
        env {
          name  = "BQ_LOCATION"
          value = var.bq_location
        }
        env {
          name  = "LANDING_BUCKET"
          value = google_storage_bucket.landing.name
        }
        resources {
          limits = { cpu = "1", memory = "512Mi" }
        }
      }
    }
  }
}

resource "google_cloud_run_v2_job_iam_member" "app_runs_erase" {
  name     = google_cloud_run_v2_job.erase.name
  location = var.region
  role     = "roles/run.developer" # run_job with container overrides
  member   = "serviceAccount:${local.app_sa}"
}
