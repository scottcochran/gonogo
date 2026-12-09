# One-time foundations for Azure: remote state, the image registry and the
# secret store (ADR 0002, ADR 0012). The network is in network.tf, the cluster
# in aks.tf, the read-only CI identity in ci.tf.
#
# Unlike multi-cloud's bootstrap, this is not free to keep idle: the nodes and
# the NAT gateway are billed by the hour. The AKS control plane is on the
# Free tier.

data "azurerm_client_config" "current" {}

# Created outside OpenTofu (az group create), so that deleting the group
# remains the one-step teardown for everything in Azure.
data "azurerm_resource_group" "this" {
  name = var.resource_group_name
}

locals {
  tags = {
    project    = var.name
    managed-by = "opentofu"
    layer      = "bootstrap"
  }

  rg       = data.azurerm_resource_group.this.name
  location = data.azurerm_resource_group.this.location

  # Storage accounts, registries and key vaults need globally unique names,
  # some with no hyphens. The suffix is stable for a subscription; the
  # shortened prefix (langchainc) differs from multi-cloud's (multicloud).
  suffix = substr(sha1(data.azurerm_client_config.current.subscription_id), 0, 10)
  short  = substr(replace(var.name, "-", ""), 0, 10)
}

# ---------------------------------------------------------------------------
# Remote state for the Azure layers
# ---------------------------------------------------------------------------

resource "azurerm_storage_account" "state" {
  name                = "${local.short}tf${local.suffix}"
  resource_group_name = local.rg
  location            = local.location

  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false
  default_to_oauth_authentication = true

  blob_properties {
    versioning_enabled = true

    delete_retention_policy {
      days = 30
    }
  }

  tags = local.tags

  lifecycle {
    prevent_destroy = true
  }
}

resource "azurerm_storage_container" "state" {
  name               = "tfstate"
  storage_account_id = azurerm_storage_account.state.id
}

# Keys are disabled, so whoever applies this layer reads and writes state
# through a role, as CI does.
resource "azurerm_role_assignment" "operator_state" {
  scope                = azurerm_storage_account.state.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = data.azurerm_client_config.current.object_id
}

# ---------------------------------------------------------------------------
# Image registry (ADR 0013). Nodes pull with the kubelet identity (aks.tf).
# ---------------------------------------------------------------------------

resource "azurerm_container_registry" "this" {
  name                = "${local.short}${local.suffix}"
  resource_group_name = local.rg
  location            = local.location
  sku                 = "Basic"
  admin_enabled       = false

  tags = local.tags
}

# ---------------------------------------------------------------------------
# Secret store. External Secrets reads it with workload identity (ADR 0012).
# ---------------------------------------------------------------------------

resource "azurerm_key_vault" "this" {
  name                = "${local.short}-${local.suffix}"
  resource_group_name = local.rg
  location            = local.location
  tenant_id           = data.azurerm_client_config.current.tenant_id
  sku_name            = "standard"

  rbac_authorization_enabled = true
  soft_delete_retention_days = 7
  purge_protection_enabled   = false

  tags = local.tags
}

# Lets whoever applies this layer create and update the secret values.
resource "azurerm_role_assignment" "operator_secrets" {
  scope                = azurerm_key_vault.this.id
  role_definition_name = "Key Vault Secrets Officer"
  principal_id         = data.azurerm_client_config.current.object_id
}
