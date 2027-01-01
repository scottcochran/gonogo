# operators.tf: the GCP identities of the platform's operators (ADR 0012).
#
# Each operator's Kubernetes service account acts as one Google service
# account through Workload Identity Federation for GKE, with only what that
# operator needs. The operators themselves are installed with Helm by
# scripts/deploy.sh (ADR 0013); these are only their identities. GKE makes its
# own load balancers, so GCP needs no load balancer controller.

data "google_project" "this" {
  project_id = local.project_id
}

# External Secrets reads the secrets named gonogo-* in Secret Manager and no
# others. Values are written by scripts/set-secret.sh and sync-mm2-certs.sh.
resource "google_service_account" "external_secrets" {
  account_id   = "${var.name}-external-secrets"
  display_name = "External Secrets"
  description  = "Reads the gonogo-* secrets for External Secrets in the gonogo cluster"

  depends_on = [google_project_service.this]
}

resource "google_project_iam_member" "external_secrets" {
  project = local.project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = google_service_account.external_secrets.member

  condition {
    title       = "gonogo secrets only"
    description = "Secret Manager secrets whose names start with gonogo-"
    expression  = "resource.name.startsWith(\"projects/${data.google_project.this.number}/secrets/${var.name}-\")"
  }
}

# The Kubernetes service account external-secrets/external-secrets may act as
# it. The cluster's workload pool exists once the cluster does.
resource "google_service_account_iam_member" "external_secrets" {
  service_account_id = google_service_account.external_secrets.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${local.project_id}.svc.id.goog[external-secrets/external-secrets]"

  depends_on = [google_container_cluster.this]
}
