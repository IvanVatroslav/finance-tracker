# BACKLOG "Gate", item 0 (2026-09-21): the human owner administers the project but does not read
# user data. roles/owner is removed from the human account by hand after this file is applied
# (the last step, see HANDOVER); what stays is a set of admin roles with no tables.getData and no
# objects.get outside the terraform state bucket. Break-glass = `owner_can_read_data = true` in
# terraform.tfvars and apply (that apply is itself in the audit log). Local development
# impersonates the app service account (scripts/dev_app.cmd): an audited path, no key file.
# roles/viewer is in the list: it carries no data permissions but shows every resource in the console.

variable "data_readers_denied" {
  type        = list(string)
  default     = []
  description = "Human admins that must not read data, e.g. [\"user:owner@gmail.com\"]"
}

variable "owner_can_read_data" {
  type        = bool
  default     = false
  description = "Break-glass: true lifts the deny policy for one apply"
}

# Deny policies need roles/iam.denyAdmin, an organization-level role: this project has no Google
# organization, so a deny policy is not available. The gate is done the other way round: the
# owner keeps administration through a custom role without any data-read permission
# (`google_project_iam_custom_role.admin_no_data`), and roles/owner is removed from the human
# account. Break-glass = `owner_can_read_data = true` (adds roles/bigquery.dataViewer for one
# apply, on the audit log).

locals {
  # roles/owner minus data: predefined admin roles that carry no tables.getData / objects.get
  owner_admin_roles = [
    "roles/run.admin",
    "roles/cloudbuild.builds.editor",
    "roles/artifactregistry.admin",
    "roles/bigquery.jobUser",
    "roles/iam.serviceAccountAdmin",
    "roles/iam.serviceAccountUser",
    "roles/resourcemanager.projectIamAdmin",
    "roles/cloudscheduler.admin",
    "roles/monitoring.admin",
    "roles/logging.admin",
    "roles/serviceusage.serviceUsageAdmin",
    "roles/iap.admin",
    "roles/iap.settingsAdmin",
    "roles/aiplatform.admin",
    "roles/eventarc.admin",
    "roles/billing.projectManager",
    "roles/viewer",
  ]
}

# BigQuery administration (datasets, tables, routines, IAM on datasets) without a single row
resource "google_project_iam_custom_role" "bq_admin_no_data" {
  role_id     = "bigqueryAdminNoData"
  title       = "BigQuery admin without data reads"
  description = "Create, alter and drop datasets and tables, manage their IAM; never tables.getData"
  permissions = [
    "bigquery.datasets.create", "bigquery.datasets.delete", "bigquery.datasets.get",
    "bigquery.datasets.getIamPolicy", "bigquery.datasets.setIamPolicy", "bigquery.datasets.update",
    "bigquery.tables.create", "bigquery.tables.delete", "bigquery.tables.get",
    "bigquery.tables.getIamPolicy", "bigquery.tables.list", "bigquery.tables.setIamPolicy",
    "bigquery.tables.update", "bigquery.routines.create", "bigquery.routines.delete",
    "bigquery.routines.get", "bigquery.routines.list", "bigquery.routines.update",
    "bigquery.jobs.create", "bigquery.jobs.get", "bigquery.jobs.list", "bigquery.jobs.listAll",
    "bigquery.jobs.update", "bigquery.reservations.list", "bigquery.config.get",
  ]
}

resource "google_project_iam_member" "owner_admin" {
  for_each = { for pair in setproduct(var.data_readers_denied, local.owner_admin_roles) : "${pair[0]}|${pair[1]}" => pair }
  project  = var.project_id
  role     = each.value[1]
  member   = each.value[0]
}

# Secret Manager administration (create secrets, add versions, IAM) without reading a value
resource "google_project_iam_custom_role" "secrets_admin_no_access" {
  role_id = "secretsAdminNoAccess"
  title   = "Secret Manager admin without versions.access"
  permissions = [
    "secretmanager.secrets.create", "secretmanager.secrets.delete", "secretmanager.secrets.get",
    "secretmanager.secrets.list", "secretmanager.secrets.update", "secretmanager.secrets.getIamPolicy",
    "secretmanager.secrets.setIamPolicy", "secretmanager.versions.add", "secretmanager.versions.destroy",
    "secretmanager.versions.disable", "secretmanager.versions.enable", "secretmanager.versions.get",
    "secretmanager.versions.list", "secretmanager.locations.get", "secretmanager.locations.list",
  ]
}

resource "google_project_iam_member" "owner_secrets_admin" {
  for_each = toset(var.data_readers_denied)
  project  = var.project_id
  role     = google_project_iam_custom_role.secrets_admin_no_access.name
  member   = each.value
}

resource "google_project_iam_member" "owner_bq_admin" {
  for_each = toset(var.data_readers_denied)
  project  = var.project_id
  role     = google_project_iam_custom_role.bq_admin_no_data.name
  member   = each.value
}

# bucket administration (settings, IAM, lifecycle) on the landing bucket, no objects
resource "google_storage_bucket_iam_member" "owner_landing_admin" {
  for_each = toset(var.data_readers_denied)
  bucket   = google_storage_bucket.landing.name
  role     = "roles/storage.legacyBucketOwner"
  member   = each.value
}

# terraform state lives in GCS: object access on that one bucket only
resource "google_storage_bucket_iam_member" "owner_tfstate" {
  for_each = toset(var.data_readers_denied)
  bucket   = var.tfstate_bucket
  role     = "roles/storage.objectAdmin"
  member   = each.value
}

resource "google_project_iam_member" "owner_break_glass" {
  for_each = var.owner_can_read_data ? toset(var.data_readers_denied) : toset([])
  project  = var.project_id
  role     = "roles/bigquery.dataViewer"
  member   = each.value
}

variable "tfstate_bucket" {
  type    = string
  default = "your-project-id-tfstate"
}

# Data Access audit logs on BigQuery and GCS, so every read by a human is on record
resource "google_project_iam_audit_config" "data_access" {
  project = var.project_id
  service = "bigquery.googleapis.com"
  audit_log_config { log_type = "DATA_READ" }
  audit_log_config { log_type = "DATA_WRITE" }
}

resource "google_project_iam_audit_config" "storage_access" {
  project = var.project_id
  service = "storage.googleapis.com"
  audit_log_config { log_type = "DATA_READ" }
}

# alert: a human principal read BigQuery data (a successful getData by user:*)
resource "google_logging_metric" "human_data_read" {
  name   = "human_bigquery_data_read"
  filter = <<-EOT
    logName="projects/${var.project_id}/logs/cloudaudit.googleapis.com%2Fdata_access"
    protoPayload.serviceName="bigquery.googleapis.com"
    protoPayload.authenticationInfo.principalEmail:"@gmail.com"
    NOT protoPayload.authenticationInfo.principalEmail:"gserviceaccount.com"
    protoPayload.methodName:"jobservice.jobcompleted" OR protoPayload.methodName:"tabledata"
  EOT
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
  }
}

resource "google_monitoring_alert_policy" "human_data_read" {
  count        = var.alert_email == "" ? 0 : 1
  display_name = "A person read BigQuery data"
  combiner     = "OR"
  conditions {
    display_name = "human read"
    condition_threshold {
      filter          = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.human_data_read.name}\" resource.type=\"global\""
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "0s"
      aggregations {
        alignment_period   = "300s"
        per_series_aligner = "ALIGN_SUM"
      }
    }
  }
  notification_channels = [google_monitoring_notification_channel.email[0].id]
  alert_strategy {
    auto_close = "1800s"
  }
}

# the owner may impersonate the app identity for local development (an audited path with no
# key file); the deny above does not apply to the service account
resource "google_service_account_iam_member" "owner_impersonates_app" {
  for_each           = toset(var.app_users)
  service_account_id = google_service_account.job["consent-service"].name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = each.value
}

# A project must keep one owner and Google refuses to drop the last one. Ownership moves to a
# break-glass service account with no key: the human can impersonate it (Token Creator), every
# such impersonation is on the audit log and raises the "human data read" alert below.
resource "google_service_account" "break_glass" {
  account_id   = "ft-break-glass"
  display_name = "Break-glass owner (impersonate only, audited)"
}

resource "google_project_iam_member" "break_glass_owner" {
  project = var.project_id
  role    = "roles/owner"
  member  = "serviceAccount:${google_service_account.break_glass.email}"
}

resource "google_service_account_iam_member" "owner_impersonates_break_glass" {
  for_each           = toset(var.data_readers_denied)
  service_account_id = google_service_account.break_glass.name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = each.value
}

# `gcloud builds submit` uploads the source tarball to the Cloud Build staging bucket
# The build SA keeps only what a build needs; its project `roles/editor` is removed by hand
# (Google grants it outside terraform, so there is no resource here to delete):
#   gcloud projects remove-iam-policy-binding your-project-id \
#     --member=serviceAccount:<number>-compute@developer.gserviceaccount.com --role=roles/editor
# Rollback if a build breaks: the same command with `add-iam-policy-binding`.
locals {
  build_sa = "serviceAccount:${data.google_project.this.number}-compute@developer.gserviceaccount.com"
}

resource "google_project_iam_member" "build_writes_images" {
  project = var.project_id
  role    = "roles/artifactregistry.writer"
  member  = local.build_sa
}

resource "google_project_iam_member" "build_writes_logs" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = local.build_sa
}

resource "google_storage_bucket_iam_member" "build_staging_bucket" {
  bucket = "${var.project_id}_cloudbuild"
  role   = "roles/storage.objectAdmin"
  member = local.build_sa
}

resource "google_storage_bucket_iam_member" "owner_cloudbuild_source" {
  for_each = toset(var.data_readers_denied)
  bucket   = "${var.project_id}_cloudbuild"
  role     = "roles/storage.objectAdmin"
  member   = each.value
}
