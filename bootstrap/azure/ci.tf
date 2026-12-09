# Read-only identity for CI (ADR 0002, ADR 0012). GitHub Actions exchanges its
# own short-lived token for this managed identity through a federated
# credential, so no Azure secrets are stored in GitHub. The identity can read
# infrastructure and Kubernetes objects to produce a plan and cannot change
# anything.

variable "github_repository" {
  description = "GitHub repository, as owner/name, whose workflows may plan."
  type        = string
  default     = "scottcochran/langchain-cloud"
}

variable "github_owner_id" {
  description = "Numeric ID of the repository's owner on GitHub. GitHub includes it in the identity it presents, so that a renamed or re-created account cannot inherit this trust."
  type        = string
  default     = "5066685"
}

variable "github_repository_id" {
  description = "Numeric ID of the repository on GitHub, included for the same reason."
  type        = string
  default     = "1489776926"
}

locals {
  # The subject GitHub presents: repo:<owner>@<owner id>/<name>@<repo id>:<context>
  github_owner   = split("/", var.github_repository)[0]
  github_name    = split("/", var.github_repository)[1]
  github_subject = "repo:${local.github_owner}@${var.github_owner_id}/${local.github_name}@${var.github_repository_id}"
}

resource "azurerm_user_assigned_identity" "ci_plan" {
  name                = "${var.name}-ci-plan"
  resource_group_name = local.rg
  location            = local.location

  tags = local.tags
}

# Pull requests in this repository, and runs on its main branch.
resource "azurerm_federated_identity_credential" "ci_plan" {
  for_each = {
    pull-request = "${local.github_subject}:pull_request"
    main         = "${local.github_subject}:ref:refs/heads/main"
  }

  name                = "github-${each.key}"
  resource_group_name = local.rg
  parent_id           = azurerm_user_assigned_identity.ci_plan.id
  issuer              = "https://token.actions.githubusercontent.com"
  audience            = ["api://AzureADTokenExchange"]
  subject             = each.value
}

resource "azurerm_role_assignment" "ci_plan_reader" {
  scope                = data.azurerm_resource_group.this.id
  role_definition_name = "Reader"
  principal_id         = azurerm_user_assigned_identity.ci_plan.principal_id
}

# Reading state through Microsoft Entra sign-in; the account has no keys.
resource "azurerm_role_assignment" "ci_plan_state" {
  scope                = azurerm_storage_account.state.id
  role_definition_name = "Storage Blob Data Reader"
  principal_id         = azurerm_user_assigned_identity.ci_plan.principal_id
}

# The provider fetches the cluster's user kubeconfig whenever it refreshes
# the cluster, and Reader does not allow that. With local accounts disabled
# the kubeconfig holds no credential, only the address and the CA.
resource "azurerm_role_definition" "ci_plan_refresh" {
  name        = "${var.name}-ci-plan-refresh"
  scope       = data.azurerm_resource_group.this.id
  description = "Lets an OpenTofu plan refresh AKS clusters"

  permissions {
    actions = [
      "Microsoft.ContainerService/managedClusters/listClusterUserCredential/action",
    ]
  }

  assignable_scopes = [data.azurerm_resource_group.this.id]
}

resource "azurerm_role_assignment" "ci_plan_refresh" {
  scope              = data.azurerm_resource_group.this.id
  role_definition_id = azurerm_role_definition.ci_plan_refresh.role_definition_resource_id
  principal_id       = azurerm_user_assigned_identity.ci_plan.principal_id
}

# Read-only access to Kubernetes objects, except Secrets.
resource "azurerm_role_assignment" "ci_plan_cluster_reader" {
  scope                = azurerm_kubernetes_cluster.this.id
  role_definition_name = "Azure Kubernetes Service RBAC Reader"
  principal_id         = azurerm_user_assigned_identity.ci_plan.principal_id
}
