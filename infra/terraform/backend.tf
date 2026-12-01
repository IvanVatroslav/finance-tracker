# State in GCS (versioned bucket, EU region) since 2026-09-21; before that it was a local file.
# The bucket is created outside terraform (gcloud storage buckets create ... --versioning).
terraform {
  backend "gcs" {
    bucket = "your-project-id-tfstate"
    prefix = "m0"
  }
}
