# Pins OpenTofu and the azurerm provider for the Azure bootstrap layer.

terraform {
  required_version = ">= 1.10"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}

# Credentials are the Azure CLI sign-in; the subscription comes from the
# environment (ARM_SUBSCRIPTION_ID in .env).
provider "azurerm" {
  features {}

  # Reach storage with the signed-in identity, never with account keys.
  storage_use_azuread = true

  # Register exactly the resource providers this layer uses, in code, and
  # leave every other provider on the subscription alone.
  resource_provider_registrations = "none"
  resource_providers_to_register = [
    "Microsoft.Compute",
    "Microsoft.ContainerRegistry",
    "Microsoft.ContainerService",
    "Microsoft.KeyVault",
    "Microsoft.ManagedIdentity",
    "Microsoft.Network",
    "Microsoft.Storage",
  ]
}
