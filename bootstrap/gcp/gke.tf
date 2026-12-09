# The GKE Standard cluster (ADR 0003): a regional control plane, private
# nodes, and three node pools (system, apps, and Kafka with one node per zone).
#
# - Regional, not zonal: the control plane survives a zone loss, as EKS's and
#   AKS's do. A zonal cluster would fall under GKE's free tier, which removes
#   the control-plane fee, but its API goes down during upgrades and zone
#   outages.
# - Access: Google IAM. Whoever applies this layer has project-level rights,
#   which GKE maps to cluster admin.
# - Pod credentials: Workload Identity Federation for GKE (ADR 0012). Pods see
#   the GKE metadata server, never the node's service account.
# - Versions: pinned to kubernetes_version's minor. The REGULAR release
#   channel applies patches in maintenance windows GKE picks; a maintenance
#   exclusion stops it from moving to the next minor until 1.36 leaves
#   support. Raise kubernetes_version to upgrade.

# ---------------------------------------------------------------------------
# Node identity: a minimal service account, not the Compute Engine default
# ---------------------------------------------------------------------------

resource "google_service_account" "node" {
  account_id   = "${var.name}-node"
  display_name = "GKE nodes"
  description  = "Identity of the langchain-cloud GKE nodes: logs, metrics and image pulls"

  depends_on = [google_project_service.this]
}

resource "google_project_iam_member" "node" {
  project = local.project_id
  role    = "roles/container.defaultNodeServiceAccount"
  member  = google_service_account.node.member
}

resource "google_artifact_registry_repository_iam_member" "node_pull" {
  repository = google_artifact_registry_repository.this.name
  location   = google_artifact_registry_repository.this.location
  role       = "roles/artifactregistry.reader"
  member     = google_service_account.node.member
}

# ---------------------------------------------------------------------------
# Cluster
# ---------------------------------------------------------------------------

resource "google_container_cluster" "this" {
  name     = var.name
  location = var.region

  min_master_version  = var.kubernetes_version
  deletion_protection = false

  # Node pools are separate resources; GKE requires a default pool at
  # creation, so it is created with one node and removed straight away.
  remove_default_node_pool = true
  initial_node_count       = 1

  node_config {
    machine_type    = var.system_machine_type
    service_account = google_service_account.node.email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]
  }

  network         = google_compute_network.this.id
  subnetwork      = google_compute_subnetwork.nodes.id
  networking_mode = "VPC_NATIVE"

  ip_allocation_policy {
    cluster_secondary_range_name  = "pods"
    services_secondary_range_name = "services"
  }

  # Nodes have no public addresses; the API endpoint stays public, limited
  # to api_public_cidrs.
  private_cluster_config {
    enable_private_nodes    = true
    enable_private_endpoint = false
  }

  master_authorized_networks_config {
    dynamic "cidr_blocks" {
      for_each = var.api_public_cidrs

      content {
        cidr_block   = cidr_blocks.value
        display_name = "api-${cidr_blocks.key}"
      }
    }
  }

  # Dataplane V2 (Cilium): network policy without a separate add-on.
  datapath_provider = "ADVANCED_DATAPATH"

  release_channel {
    channel = "REGULAR"
  }

  # Patches only, in a daily window at 07:00 UTC (2-3 a.m. US Eastern). No
  # automatic minor upgrades until this minor's end of support. The
  # exclusion's start time is fixed so that the plan stays clean.
  maintenance_policy {
    daily_maintenance_window {
      start_time = "07:00"
    }

    maintenance_exclusion {
      exclusion_name = "pin-minor-version"
      start_time     = "2026-12-09T00:00:00Z"

      exclusion_options {
        scope             = "NO_MINOR_UPGRADES"
        end_time_behavior = "UNTIL_END_OF_SUPPORT"
      }
    }
  }

  workload_identity_config {
    workload_pool = "${local.project_id}.svc.id.goog"
  }

  # System logs only. Workload logs would be billed by volume; ADR 0014
  # decides what to collect.
  logging_config {
    enable_components = ["SYSTEM_COMPONENTS"]
  }

  resource_labels = local.labels

  lifecycle {
    # node_config only shapes the temporary default pool.
    ignore_changes = [node_config]
  }

  depends_on = [
    google_project_iam_member.node,
    google_compute_router_nat.this,
  ]
}

# ---------------------------------------------------------------------------
# Node pools. Each pool lists its zones; node_count is per zone.
# ---------------------------------------------------------------------------

locals {
  node_pools = {
    system = {
      machine_type = var.system_machine_type
      zones        = [local.zones[0]]
      per_zone     = 1
      taint        = null
    }
    apps = {
      machine_type = var.apps_machine_type
      zones        = slice(local.zones, 0, var.apps_zone_count)
      per_zone     = 1
      taint        = null
    }
    # One pool across three zones: GKE keeps a replacement node in the zone
    # it replaces, so a broker's zonal disk stays usable (ADR 0004).
    kafka = {
      machine_type = var.kafka_machine_type
      zones        = local.zones
      per_zone     = var.kafka_nodes_per_zone
      taint        = { key = "dedicated", value = "kafka", effect = "NO_SCHEDULE" }
    }
  }
}

resource "google_container_node_pool" "this" {
  for_each = local.node_pools

  name           = each.key
  cluster        = google_container_cluster.this.id
  location       = var.region
  node_locations = each.value.zones
  node_count     = each.value.per_zone

  management {
    auto_repair  = true
    auto_upgrade = true
  }

  upgrade_settings {
    max_surge       = 1
    max_unavailable = 0
  }

  node_config {
    machine_type    = each.value.machine_type
    disk_type       = "pd-balanced"
    disk_size_gb    = 50
    image_type      = "COS_CONTAINERD"
    service_account = google_service_account.node.email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]

    labels = {
      "langchain-cloud/pool" = each.key
    }

    resource_labels = local.labels

    workload_metadata_config {
      mode = "GKE_METADATA"
    }

    shielded_instance_config {
      enable_secure_boot          = true
      enable_integrity_monitoring = true
    }

    dynamic "taint" {
      for_each = each.value.taint == null ? [] : [each.value.taint]

      content {
        key    = taint.value.key
        value  = taint.value.value
        effect = taint.value.effect
      }
    }
  }
}
