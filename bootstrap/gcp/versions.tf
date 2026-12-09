# Pins OpenTofu and the Google provider for the GCP bootstrap layer.

terraform {
  required_version = ">= 1.10"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 7.0"
    }
  }
}

# Credentials are the application-default credentials; the project comes from
# the environment (GOOGLE_PROJECT in .env).
provider "google" {
  region = var.region

  default_labels = local.labels
}
