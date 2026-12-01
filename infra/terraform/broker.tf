# Trading 212 (BACKLOG investments 1). The key is connected in the app (Postavke > Ulaganja), not
# in a terminal: the app writes it into that user's own secret `t212-<user_id>` and can never read
# one back (custom role without versions.access), the broker job reads it and takes a snapshot.
resource "google_bigquery_table" "core_broker_connections" {
  dataset_id          = google_bigquery_dataset.ds["core"].dataset_id
  table_id            = "broker_connections"
  deletion_protection = false
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "provider", type = "STRING", mode = "REQUIRED" },
    { name = "secret_name", type = "STRING", mode = "REQUIRED" },
    { name = "connected_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
}

# filled orders and paid dividends, appended by the same job; one row per broker event
resource "google_bigquery_table" "raw_broker_events" {
  dataset_id          = google_bigquery_dataset.ds["raw"].dataset_id
  table_id            = "broker_events"
  deletion_protection = false
  schema = jsonencode([
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "provider", type = "STRING", mode = "REQUIRED" },
    { name = "kind", type = "STRING", mode = "REQUIRED", description = "order | dividend" },
    { name = "event_id", type = "STRING", mode = "REQUIRED", description = "the broker's own id; one row per id per user" },
    { name = "occurred_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "ticker", type = "STRING", mode = "NULLABLE" },
    { name = "instrument_name", type = "STRING", mode = "NULLABLE" },
    { name = "quantity", type = "NUMERIC", mode = "NULLABLE" },
    { name = "price", type = "NUMERIC", mode = "NULLABLE", description = "per share, in the instrument's own currency" },
    { name = "price_currency", type = "STRING", mode = "NULLABLE" },
    { name = "amount", type = "NUMERIC", mode = "NULLABLE", description = "what the wallet did, signed: a purchase is negative, a sale and a dividend positive" },
    { name = "currency", type = "STRING", mode = "NULLABLE", description = "the wallet's currency, the one `amount` is in" },
    { name = "status", type = "STRING", mode = "NULLABLE", description = "FILLED, CANCELLED, ... ; dividends are PAID" },
    { name = "ingested_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "payload", type = "JSON", mode = "REQUIRED" },
  ])
}

# write-only on secrets: create, add a version, hand the job read access; never versions.access
resource "google_project_iam_custom_role" "app_secret_writer" {
  role_id = "appSecretWriter"
  title   = "Create broker secrets and add versions, without reading them"
  # No setIamPolicy: with it the app could grant itself accessor on a secret it wrote and read the
  # key back, which is exactly what this split is meant to prevent.
  permissions = [
    "secretmanager.secrets.create", "secretmanager.secrets.get", "secretmanager.secrets.list",
    "secretmanager.versions.add", "secretmanager.versions.destroy", "secretmanager.versions.list",
    "secretmanager.versions.get", "secretmanager.locations.get", "secretmanager.locations.list",
  ]
}

# the job reads broker keys and nothing else: accessor, conditioned on the `t212-` name prefix
resource "google_project_iam_member" "broker_reads_broker_secrets" {
  project = var.project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = "serviceAccount:${google_service_account.job["broker"].email}"
  condition {
    title      = "only broker key secrets"
    expression = "resource.name.startsWith(\"projects/${data.google_project.this.number}/secrets/t212-\")"
  }
}

resource "google_project_iam_member" "app_secret_writer" {
  project = var.project_id
  role    = google_project_iam_custom_role.app_secret_writer.name
  member  = "serviceAccount:${local.app_sa}"
}

resource "google_bigquery_dataset_iam_member" "broker_raw_editor" {
  dataset_id = google_bigquery_dataset.ds["raw"].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.job["broker"].email}"
}

resource "google_bigquery_dataset_iam_member" "broker_core_viewer" {
  dataset_id = google_bigquery_dataset.ds["core"].dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.job["broker"].email}"
}

resource "google_project_iam_member" "broker_bq_jobuser" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.job["broker"].email}"
}

resource "google_cloud_run_v2_job" "broker" {
  depends_on          = [google_project_service.apis]
  name                = "broker"
  location            = var.region
  deletion_protection = false

  template {
    task_count = 1
    template {
      service_account = google_service_account.job["broker"].email
      max_retries     = 1
      timeout         = "600s"
      containers {
        image   = local.image
        command = ["python", "-m", "finance_tracker.jobs.broker"]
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

resource "google_cloud_run_v2_job_iam_member" "app_runs_broker" {
  name     = google_cloud_run_v2_job.broker.name
  location = var.region
  role     = "roles/run.developer" # run_job with container overrides
  member   = "serviceAccount:${local.app_sa}"
}

resource "google_cloud_run_v2_job_iam_member" "scheduler_invokes_broker" {
  name     = google_cloud_run_v2_job.broker.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.scheduler.email}"
}

resource "google_cloud_scheduler_job" "broker_daily" {
  depends_on = [google_project_service.apis]
  name       = "broker-daily"
  region     = var.region
  schedule   = "30 6 * * *"
  time_zone  = "Europe/Zagreb"

  # Same as ingest_daily: a transient Run API error must not skip the day.
  retry_config {
    retry_count          = 2
    min_backoff_duration = "300s"
  }

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.project_id}/locations/${var.region}/jobs/${google_cloud_run_v2_job.broker.name}:run"
    oauth_token {
      service_account_email = google_service_account.scheduler.email
    }
  }
}
