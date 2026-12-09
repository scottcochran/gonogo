# State lives in the storage account this layer creates. The account name is
# supplied at init time, because it is derived from the subscription ID:
#
#   tofu init -backend-config=backend.hcl
#
# See backend.hcl.example. The first apply runs on local state through
# backend_override.tf; then `tofu init -migrate-state` (see ../README.md).
terraform {
  backend "azurerm" {
    container_name   = "tfstate"
    key              = "bootstrap/azure/terraform.tfstate"
    use_azuread_auth = true
  }
}
