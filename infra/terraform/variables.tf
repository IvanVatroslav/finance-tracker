variable "project_id" { type = string }
variable "region" {
  type    = string
  default = "europe-west3" # Frankfurt (SPEC D7)
}
variable "bq_location" {
  type    = string
  default = "EU"
}
variable "landing_bucket" { type = string }
variable "budget_amount" {
  type        = number
  default     = 5
  description = "Monthly budget alert amount, in the billing account currency"
}
variable "budget_currency" {
  type    = string
  default = "USD" # must equal the billing account currency (gcloud billing accounts describe)
}
variable "billing_account" {
  type        = string
  description = "Billing account id (XXXXXX-XXXXXX-XXXXXX) for the budget alert; empty disables it"
  default     = ""
}
