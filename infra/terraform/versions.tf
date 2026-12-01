terraform {
  required_version = ">= 1.6"
  required_providers {
    google = { source = "hashicorp/google", version = ">= 6.0, < 8.0" }
    tls    = { source = "hashicorp/tls", version = ">= 4.0" }
  }
  # the GCS backend is in backend.tf
}

provider "google" {
  project = var.project_id
  region  = var.region
  # Quota project for APIs that require one under user ADC (billing budgets).
  user_project_override = true
  billing_project       = var.project_id
}
