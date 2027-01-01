# What later layers and people need from the Azure bootstrap: where state,
# images and secrets live, how to reach the cluster, and the fixed egress
# address that the other two clouds allow through to their Kafka listeners
# (ADR 0007).

output "state_storage_account" {
  description = "Storage account holding OpenTofu state for Azure. Put it in backend.hcl."
  value       = azurerm_storage_account.state.name
}

output "resource_group_name" {
  description = "Resource group the foundations were created in."
  value       = local.rg
}

output "location" {
  description = "Region the foundations were created in."
  value       = local.location
}

output "image_repository" {
  description = "Registry login server to push the agents image to (ADR 0013)."
  value       = azurerm_container_registry.this.login_server
}

output "registry_id" {
  description = "Resource ID of the image registry."
  value       = azurerm_container_registry.this.id
}

output "egress_ip" {
  description = "Fixed public address of all outbound traffic from the cluster. AWS and GCP allow it to their Kafka listeners."
  value       = azurerm_public_ip.egress.ip_address
}

output "cluster_name" {
  description = "AKS cluster name."
  value       = azurerm_kubernetes_cluster.this.name
}

output "kubernetes_version" {
  description = "Kubernetes version the cluster runs, including the patch."
  value       = azurerm_kubernetes_cluster.this.current_kubernetes_version
}

output "kubeconfig_command" {
  description = "Adds the cluster to your kubeconfig, signing in through the Azure CLI. Needs kubelogin."
  value       = "az aks get-credentials --resource-group ${local.rg} --name ${azurerm_kubernetes_cluster.this.name} --context ${var.name}-azure && kubelogin convert-kubeconfig -l azurecli"
}

output "oidc_issuer_url" {
  description = "The cluster's OIDC issuer, which workload identities trust (ADR 0012)."
  value       = azurerm_kubernetes_cluster.this.oidc_issuer_url
}

output "key_vault_uri" {
  description = "Key Vault that holds secrets for External Secrets."
  value       = azurerm_key_vault.this.vault_uri
}

output "key_vault_id" {
  description = "Resource ID of the Key Vault, used when granting a workload access to its secrets."
  value       = azurerm_key_vault.this.id
}

output "ci_plan_client_id" {
  description = "Client ID of the identity that GitHub Actions signs in as to plan."
  value       = azurerm_user_assigned_identity.ci_plan.client_id
}

output "external_secrets_client_id" {
  description = "The client id of the identity External Secrets acts as. Its Kubernetes service account is annotated with it."
  value       = azurerm_user_assigned_identity.external_secrets.client_id
}

output "tenant_id" {
  description = "The Entra ID tenant. External Secrets' service account names it, with the client id, for Workload Identity."
  value       = data.azurerm_client_config.current.tenant_id
}
