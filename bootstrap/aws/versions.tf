terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

# Credentials and profile come from the environment (AWS_PROFILE in .env).
provider "aws" {
  region = var.region

  default_tags {
    tags = local.tags
  }
}
