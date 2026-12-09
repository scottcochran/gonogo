# One-time foundations for Google Cloud: the APIs the cluster depends on,
# remote state, and the image registry (ADR 0002, ADR 0003). The network is in
# network.tf, the cluster in gke.tf, the read-only CI identity in ci.tf.
#
# Unlike multi-cloud's bootstrap, this is not free to keep idle: the GKE
# control plane, the nodes and Cloud NAT are billed by the hour.

data "google_client_config" "current" {}

data "google_compute_zones" "available" {
  region = var.region
  status = "UP"

  depends_on = [google_project_service.this]
}

locals {
  labels = {
    project    = var.name
    managed-by = "opentofu"
    layer      = "bootstrap"
  }

  project_id = data.google_client_config.current.project

  # Three zones: Kafka spreads one broker per zone (ADR 0004).
  zones = slice(sort(data.google_compute_zones.available.names), 0, 3)

  services = [
    "artifactregistry.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "compute.googleapis.com",
    "container.googleapis.com",
    "iam.googleapis.com",
    "secretmanager.googleapis.com",
    "storage.googleapis.com",
  ]
}

# ---------------------------------------------------------------------------
# APIs
# ---------------------------------------------------------------------------

resource "google_project_service" "this" {
  for_each = toset(local.services)

  service = each.value

  # Leave an API enabled if this layer is destroyed; multi-cloud uses some.
  disable_on_destroy = false
}

# ---------------------------------------------------------------------------
# Remote state for the GCP layers. The project already holds multi-cloud's
# <project>-tofu-state, so this name carries the prefix.
# ---------------------------------------------------------------------------

resource "google_storage_bucket" "state" {
  name     = "${local.project_id}-${var.name}-tofu-state"
  location = var.region

  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition {
      days_since_noncurrent_time = 90
    }
    action {
      type = "Delete"
    }
  }

  lifecycle {
    prevent_destroy = true
  }

  depends_on = [google_project_service.this]
}

# ---------------------------------------------------------------------------
# Image registry: one repository for the agents image (ADR 0013)
# ---------------------------------------------------------------------------

resource "google_artifact_registry_repository" "this" {
  repository_id = var.name
  location      = var.region
  format        = "DOCKER"
  description   = "Container images for langchain-cloud"

  docker_config {
    immutable_tags = true
  }

  # Keep the twenty newest versions; delete untagged versions after a week.
  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"

    most_recent_versions {
      keep_count = 20
    }
  }

  cleanup_policies {
    id     = "delete-untagged"
    action = "DELETE"

    condition {
      tag_state  = "UNTAGGED"
      older_than = "604800s"
    }
  }

  depends_on = [google_project_service.this]
}
