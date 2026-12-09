# State lives in the bucket this layer creates. The bucket name is supplied
# at init time, because it contains the account ID:
#
#   tofu init -backend-config=backend.hcl
#
# See backend.hcl.example. Locking uses a lock file in the bucket itself.
# The first apply runs on local state through backend_override.tf; then
# `tofu init -migrate-state` (see ../README.md).
terraform {
  backend "s3" {
    key          = "bootstrap/aws/terraform.tfstate"
    encrypt      = true
    use_lockfile = true
  }
}
