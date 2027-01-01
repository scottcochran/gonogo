# operators.tf: the Azure identities of the platform's operators (ADR 0012).
#
# Each operator's Kubernetes service account acts as one user-assigned managed
# identity through AKS Workload Identity: a federated credential trusts the
# cluster's issuer for that service account alone. The operators themselves
# are installed with Helm by scripts/deploy.sh (ADR 0013); these are only their
# identities. AKS makes its own load balancers, so Azure needs no load balancer
# controller.

# External Secrets reads the secrets in this project's Key Vault, which holds
# nothing else. Values are written by scripts/set-secret.sh and
# sync-mm2-certs.sh.
resource "azurerm_user_assigned_identity" "external_secrets" {
  name                = "${var.name}-external-secrets"
  resource_group_name = local.rg
  location            = local.location

  tags = local.tags
}

resource "azurerm_federated_identity_credential" "external_secrets" {
  name      = "external-secrets"
  parent_id = azurerm_user_assigned_identity.external_secrets.id
  issuer    = azurerm_kubernetes_cluster.this.oidc_issuer_url
  audience  = ["api://AzureADTokenExchange"]
  subject   = "system:serviceaccount:external-secrets:external-secrets"
}

resource "azurerm_role_assignment" "external_secrets" {
  scope                = azurerm_key_vault.this.id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_user_assigned_identity.external_secrets.principal_id
}
