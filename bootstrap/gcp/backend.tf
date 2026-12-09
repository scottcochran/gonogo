# State lives in the bucket this layer creates. The bucket name is supplied
# at init time, because it contains the project ID:
#
#   tofu init -backend-config=backend.hcl
#
# See backend.hcl.example. The first apply runs on local state through
# backend_override.tf; then `tofu init -migrate-state` (see ../README.md).
terraform {
  backend "gcs" {
    prefix = "bootstrap/gcp"
  }
}
