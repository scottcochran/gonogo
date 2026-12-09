# Read-only identity for CI (ADR 0002, ADR 0012). GitHub Actions exchanges its
# own short-lived token for this service account through Workload Identity
# Federation, so no Google keys are stored in GitHub. The account can read
# infrastructure and Kubernetes objects to produce a plan and cannot change
# anything.
#
# multi-cloud already has a pool named github in this project, so this pool
# carries the prefix. A deleted pool's ID stays reserved for 30 days.

variable "github_repository" {
  description = "GitHub repository, as owner/name, whose workflows may plan."
  type        = string
  default     = "scottcochran/langchain-cloud"
}

variable "github_repository_id" {
  description = "Numeric ID of the repository on GitHub. Checked as well as the name, so that a renamed or re-created repository cannot inherit this trust."
  type        = string
  default     = "1489776926"
}

resource "google_project_service" "ci" {
  for_each = toset([
    "iamcredentials.googleapis.com",
    "sts.googleapis.com",
  ])

  service            = each.value
  disable_on_destroy = false
}

resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "${var.name}-github"
  display_name              = "langchain-cloud GitHub"

  depends_on = [google_project_service.ci]
}

resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github"
  display_name                       = "GitHub Actions"

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }

  attribute_mapping = {
    "google.subject"          = "assertion.sub"
    "attribute.repository"    = "assertion.repository"
    "attribute.repository_id" = "assertion.repository_id"
  }

  # Tokens from any other repository are rejected outright.
  attribute_condition = "assertion.repository == \"${var.github_repository}\" && assertion.repository_id == \"${var.github_repository_id}\""
}

resource "google_service_account" "ci_plan" {
  account_id   = "${var.name}-ci-plan"
  display_name = "langchain-cloud CI plan"
  description  = "Read-only identity for OpenTofu plans from GitHub Actions"

  depends_on = [google_project_service.this]
}

resource "google_service_account_iam_member" "ci_plan_github" {
  service_account_id = google_service_account.ci_plan.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repository/${var.github_repository}"
}

# Viewer also grants read access to Kubernetes objects in GKE, except Secrets.
resource "google_project_iam_member" "ci_plan_viewer" {
  project = local.project_id
  role    = "roles/viewer"
  member  = google_service_account.ci_plan.member
}

# Viewer does not include reading IAM policies on buckets and repositories,
# which a plan needs to refresh their grants.
resource "google_project_iam_member" "ci_plan_security_reviewer" {
  project = local.project_id
  role    = "roles/iam.securityReviewer"
  member  = google_service_account.ci_plan.member
}

# Viewer does not include reading objects, which a plan needs for the state.
resource "google_storage_bucket_iam_member" "ci_plan_state" {
  bucket = google_storage_bucket.state.name
  role   = "roles/storage.objectViewer"
  member = google_service_account.ci_plan.member
}
