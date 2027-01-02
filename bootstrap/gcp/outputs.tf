# What later layers and people need from the GCP bootstrap: where state and
# images live, how to reach the cluster, and the fixed egress address that the
# other two clouds allow through to their Kafka listeners (ADR 0007).

output "state_bucket" {
  description = "GCS bucket for OpenTofu state. Put it in backend.hcl."
  value       = google_storage_bucket.state.name
}

output "image_repository" {
  description = "Artifact Registry path for the agents image (ADR 0013)."
  value       = "${var.region}-docker.pkg.dev/${local.project_id}/${google_artifact_registry_repository.this.repository_id}"
}

output "egress_ip" {
  description = "Fixed public address of all outbound traffic from the cluster. AWS and Azure allow it to their Kafka listeners."
  value       = google_compute_address.egress.address
}

output "cluster_name" {
  description = "GKE cluster name."
  value       = google_container_cluster.this.name
}

output "kubernetes_version" {
  description = "Kubernetes version the control plane runs, including the patch."
  value       = google_container_cluster.this.master_version
}

output "kubeconfig_command" {
  description = "Adds the cluster to your kubeconfig as context gonogo-gcp. Needs gke-gcloud-auth-plugin on PATH."
  value       = "gcloud container clusters get-credentials ${google_container_cluster.this.name} --region ${var.region} --project ${local.project_id} && kubectl config rename-context gke_${local.project_id}_${var.region}_${google_container_cluster.this.name} ${var.name}-gcp"
}

output "network" {
  description = "Cluster VPC network."
  value       = google_compute_network.this.name
}

output "workload_pool" {
  description = "Workload Identity pool that Kubernetes service accounts map into (ADR 0012)."
  value       = "${local.project_id}.svc.id.goog"
}

output "ci_plan_service_account" {
  description = "Service account that GitHub Actions impersonates to plan."
  value       = google_service_account.ci_plan.email
}

output "ci_workload_identity_provider" {
  description = "Workload Identity Federation provider that GitHub Actions authenticates through."
  value       = google_iam_workload_identity_pool_provider.github.name
}

output "external_secrets_service_account" {
  description = "The Google service account External Secrets acts as. Its Kubernetes service account is annotated with it."
  value       = google_service_account.external_secrets.email
}

output "project_id" {
  description = "The project this layer is in. The ClusterSecretStore reads Secret Manager in it."
  value       = local.project_id
}
