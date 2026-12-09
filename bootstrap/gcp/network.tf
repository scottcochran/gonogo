# The cluster network. Nodes have private addresses only and reach the
# internet through Cloud NAT with one reserved address, so every outbound
# connection leaves from one fixed address. The other clouds' Kafka allowlists
# name that address (ADR 0007). Cloud NAT is a regional, managed service, so
# unlike AWS there is no single zone to lose.
#
# Pods and Services get secondary ranges (VPC-native). The ranges do not
# overlap the other clouds' ranges, so a VPN could replace public listeners
# later without renumbering (ADR 0007, decided against for now).

resource "google_compute_network" "this" {
  name                    = var.name
  auto_create_subnetworks = false
  routing_mode            = "REGIONAL"

  depends_on = [google_project_service.this]
}

resource "google_compute_subnetwork" "nodes" {
  name          = "${var.name}-nodes"
  network       = google_compute_network.this.id
  region        = var.region
  ip_cidr_range = var.nodes_cidr

  # Private nodes reach Google APIs (Artifact Registry, Secret Manager,
  # Vertex AI) without going through NAT.
  private_ip_google_access = true

  secondary_ip_range {
    range_name    = "pods"
    ip_cidr_range = var.pods_cidr
  }

  secondary_ip_range {
    range_name    = "services"
    ip_cidr_range = var.services_cidr
  }
}

resource "google_compute_address" "egress" {
  name         = "${var.name}-egress"
  region       = var.region
  address_type = "EXTERNAL"
  network_tier = "PREMIUM"
  description  = "Fixed egress address of the cluster; named in the other clouds' Kafka allowlists"

  # Releasing it would change the address every allowlist names.
  lifecycle {
    prevent_destroy = true
  }

  depends_on = [google_project_service.this]
}

resource "google_compute_router" "this" {
  name    = var.name
  region  = var.region
  network = google_compute_network.this.id
}

resource "google_compute_router_nat" "this" {
  name   = var.name
  router = google_compute_router.this.name
  region = var.region

  # Only the reserved address, never an automatically allocated one.
  nat_ip_allocate_option = "MANUAL_ONLY"
  nat_ips                = [google_compute_address.egress.self_link]

  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"

  log_config {
    enable = true
    filter = "ERRORS_ONLY"
  }
}
