# Inputs for the GCP bootstrap layer. Defaults are the sandbox shape (ADR 0003).

variable "region" {
  description = "Google Cloud region for regional resources. us-east1, not multi-cloud's us-east5 (ADR 0015)."
  type        = string
  default     = "us-east1"
}

variable "name" {
  description = "Prefix for resource names. Shares the project with multi-cloud, whose prefix is multi-cloud."
  type        = string
  default     = "langchain-cloud"
}

variable "nodes_cidr" {
  description = "Primary range of the cluster subnet, for nodes and internal load balancers."
  type        = string
  default     = "10.40.0.0/20"
}

variable "pods_cidr" {
  description = "Secondary range for pod addresses."
  type        = string
  default     = "10.44.0.0/14"
}

variable "services_cidr" {
  description = "Secondary range for Service cluster IPs."
  type        = string
  default     = "10.48.0.0/20"
}

variable "kubernetes_version" {
  description = "GKE Kubernetes minor version. All three clusters run the same minor (ADR 0003). A maintenance exclusion stops the release channel from moving past it; patches still apply."
  type        = string
  default     = "1.36"
}

variable "api_public_cidrs" {
  description = "Addresses allowed to reach the public Kubernetes API endpoint. Authentication is still Google IAM; narrow this to your own address for more safety."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

# N2, not E2: chosen on 2026-12-09 when us-east5 had no E2 capacity. The
# region has since moved to us-east1 (ADR 0015); going back to the cheaper E2
# types there is an open question in that ADR.

variable "system_machine_type" {
  description = "Machine type of the system node pool (cluster add-ons, operators), and of the temporary default pool GKE creates with the cluster."
  type        = string
  default     = "n2-standard-2"
}

variable "apps_machine_type" {
  description = "Machine type of the apps node pool (agents, MM2, Postgres)."
  type        = string
  default     = "n2-standard-2"
}

variable "apps_zone_count" {
  description = "Zones the apps node pool spans, one node in each."
  type        = number
  default     = 2
}

variable "kafka_machine_type" {
  description = "Machine type of the Kafka node pool."
  type        = string
  default     = "n2-standard-2"
}

variable "kafka_nodes_per_zone" {
  description = "Kafka nodes in each of the three zones: 0 until phase 2 needs brokers, then 1 (ADR 0004)."
  type        = number
  default     = 0

  validation {
    condition     = contains([0, 1], var.kafka_nodes_per_zone)
    error_message = "kafka_nodes_per_zone is 0 (no brokers yet) or 1 (one broker per zone)."
  }
}
