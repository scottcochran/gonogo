# The AKS cluster (ADR 0003): a system pool for AKS's own add-ons, an apps
# pool, and one Kafka pool per zone.
#
# - Control plane: Free tier, which has no uptime SLA. The Standard tier adds
#   one for about $73 a month, the same as EKS and regional GKE.
# - Access: Microsoft Entra ID with Azure RBAC; local accounts are disabled,
#   so no static admin credential exists. Whoever applies this layer gets
#   cluster admin through a role assignment. kubectl needs kubelogin.
# - Pod credentials: AKS Workload Identity (ADR 0012), through the cluster's
#   OIDC issuer.
# - Versions: the patch channel applies patch releases automatically; minor
#   upgrades are made on purpose, by changing kubernetes_version.

# ---------------------------------------------------------------------------
# Control-plane identity. A user-assigned identity, so that its rights on the
# network can be granted before the cluster exists.
# ---------------------------------------------------------------------------

resource "azurerm_user_assigned_identity" "cluster" {
  name                = "${var.name}-aks"
  resource_group_name = local.rg
  location            = local.location

  tags = local.tags
}

# AKS joins nodes to the subnet and checks its NAT gateway, and later creates
# load balancers in it.
resource "azurerm_role_assignment" "cluster_network" {
  scope                = azurerm_virtual_network.this.id
  role_definition_name = "Network Contributor"
  principal_id         = azurerm_user_assigned_identity.cluster.principal_id
}

# ---------------------------------------------------------------------------
# Cluster
# ---------------------------------------------------------------------------

resource "azurerm_kubernetes_cluster" "this" {
  name                = var.name
  resource_group_name = local.rg
  location            = local.location
  dns_prefix          = var.name
  node_resource_group = "${local.rg}-aks-nodes"

  kubernetes_version        = var.kubernetes_version
  sku_tier                  = "Free"
  automatic_upgrade_channel = "patch"
  node_os_upgrade_channel   = "NodeImage"

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.cluster.id]
  }

  oidc_issuer_enabled       = true
  workload_identity_enabled = true

  local_account_disabled            = true
  role_based_access_control_enabled = true

  azure_active_directory_role_based_access_control {
    tenant_id          = data.azurerm_client_config.current.tenant_id
    azure_rbac_enabled = true
  }

  # Left out when the API is open to any address, which is AKS's default.
  dynamic "api_server_access_profile" {
    for_each = contains(var.api_public_cidrs, "0.0.0.0/0") ? [] : [1]

    content {
      authorized_ip_ranges = var.api_public_cidrs
    }
  }

  # The system pool runs only AKS's critical add-ons (CoreDNS, metrics
  # server, Cilium's operator); it carries the CriticalAddonsOnly taint.
  default_node_pool {
    name                         = "system"
    vm_size                      = var.system_vm_size
    node_count                   = 1
    zones                        = ["1"]
    vnet_subnet_id               = azurerm_subnet.nodes.id
    only_critical_addons_enabled = true
    os_disk_size_gb              = 64
    temporary_name_for_rotation  = "systemtmp"

    node_labels = {
      "langchain-cloud/pool" = "system"
    }

    upgrade_settings {
      max_surge = "10%"
    }

    tags = local.tags
  }

  # Azure CNI overlay with Cilium: pods get overlay addresses, nodes get
  # subnet addresses, and Cilium enforces network policy.
  network_profile {
    network_plugin      = "azure"
    network_plugin_mode = "overlay"
    network_data_plane  = "cilium"
    network_policy      = "cilium"
    pod_cidr            = var.pod_cidr
    service_cidr        = var.service_cidr
    dns_service_ip      = cidrhost(var.service_cidr, 10)
    load_balancer_sku   = "standard"
    outbound_type       = "userAssignedNATGateway"
  }

  tags = local.tags

  depends_on = [
    azurerm_role_assignment.cluster_network,
    azurerm_subnet_nat_gateway_association.nodes,
    azurerm_nat_gateway_public_ip_association.this,
  ]
}

# ---------------------------------------------------------------------------
# Node pools. Kafka has one pool per zone, so a replacement node, and the
# broker's zonal disk, stay in the same zone (ADR 0004).
# ---------------------------------------------------------------------------

locals {
  node_pools = merge(
    {
      apps = {
        vm_size = var.apps_vm_size
        count   = var.apps_node_count
        zones   = ["1", "2"]
        taints  = []
      }
    },
    {
      for z in ["1", "2", "3"] : "kafka${z}" => {
        vm_size = var.kafka_vm_size
        count   = var.kafka_nodes_per_zone
        zones   = [z]
        taints  = ["dedicated=kafka:NoSchedule"]
      }
    }
  )
}

resource "azurerm_kubernetes_cluster_node_pool" "this" {
  for_each = local.node_pools

  name                  = each.key
  kubernetes_cluster_id = azurerm_kubernetes_cluster.this.id
  mode                  = "User"
  vm_size               = each.value.vm_size
  node_count            = each.value.count
  zones                 = each.value.zones
  vnet_subnet_id        = azurerm_subnet.nodes.id
  os_disk_size_gb       = 64
  node_taints           = each.value.taints

  node_labels = {
    "langchain-cloud/pool" = startswith(each.key, "kafka") ? "kafka" : each.key
  }

  upgrade_settings {
    # The provider takes one or the other.
    max_surge       = var.node_upgrade_max_unavailable == null ? var.node_upgrade_max_surge : null
    max_unavailable = var.node_upgrade_max_unavailable
  }

  tags = local.tags
}

# ---------------------------------------------------------------------------
# Access
# ---------------------------------------------------------------------------

# Nodes pull images from the registry with the kubelet identity AKS creates.
resource "azurerm_role_assignment" "kubelet_pull" {
  scope                            = azurerm_container_registry.this.id
  role_definition_name             = "AcrPull"
  principal_id                     = azurerm_kubernetes_cluster.this.kubelet_identity[0].object_id
  skip_service_principal_aad_check = true
}

# Whoever applies this layer: fetch credentials, and act as cluster admin.
resource "azurerm_role_assignment" "operator_cluster_user" {
  scope                = azurerm_kubernetes_cluster.this.id
  role_definition_name = "Azure Kubernetes Service Cluster User Role"
  principal_id         = data.azurerm_client_config.current.object_id
}

resource "azurerm_role_assignment" "operator_cluster_admin" {
  scope                = azurerm_kubernetes_cluster.this.id
  role_definition_name = "Azure Kubernetes Service RBAC Cluster Admin"
  principal_id         = data.azurerm_client_config.current.object_id
}
