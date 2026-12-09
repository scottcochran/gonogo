# Inputs for the Azure bootstrap layer. Defaults are the sandbox shape (ADR 0003).

variable "resource_group_name" {
  description = "Existing resource group that holds everything this repo creates in Azure. Created with az group create, so that deleting it is the one-step teardown."
  type        = string
  default     = "langchain-cloud-sandbox"
}

variable "name" {
  description = "Prefix for resource names. Shares the subscription with multi-cloud, whose prefix is multi-cloud."
  type        = string
  default     = "langchain-cloud"
}

variable "vnet_cidr" {
  description = "Address space of the cluster virtual network."
  type        = string
  default     = "10.50.0.0/16"
}

variable "nodes_cidr" {
  description = "Subnet for nodes and internal load balancers. Pods use the overlay range, not this one."
  type        = string
  default     = "10.50.0.0/22"
}

variable "pod_cidr" {
  description = "Overlay range for pod addresses. Never routed outside the cluster."
  type        = string
  default     = "192.168.0.0/16"
}

variable "service_cidr" {
  description = "Range for Service cluster IPs."
  type        = string
  default     = "172.16.0.0/16"
}

variable "kubernetes_version" {
  description = "AKS Kubernetes version. null takes AKS's default at creation; the patch channel then keeps it current within that minor version (ADR 0003)."
  type        = string
  default     = null
}

variable "api_public_cidrs" {
  description = "Addresses allowed to reach the public Kubernetes API endpoint. Authentication is still Microsoft Entra ID; narrow this to your own address for more safety."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

# Standard_D2s_v7, not v5: on 2026-12-09 eastus2 did not offer D2s_v5 to
# this subscription (az vm list-skus -l eastus2 --size Standard_D2s_v).

variable "system_vm_size" {
  description = "VM size of the system node pool (cluster add-ons only)."
  type        = string
  default     = "Standard_D2s_v7"
}

variable "apps_vm_size" {
  description = "VM size of the apps node pool (operators, agents, MM2, Postgres)."
  type        = string
  default     = "Standard_D2s_v7"
}

variable "apps_node_count" {
  description = "Nodes in the apps node pool, spread over zones 1 and 2."
  type        = number
  default     = 2
}

# Upgrade surge for the apps and Kafka pools. The default adds a node, then
# drains one. A subscription without spare vCPU quota (an Azure Free Trial
# has 4 per region) needs max_unavailable "1" instead, which replaces nodes in
# place; max_surge is then ignored. The system pool always surges one node.

variable "node_upgrade_max_surge" {
  description = "Extra nodes added during an upgrade of the apps and Kafka pools, as a count or percentage."
  type        = string
  default     = "10%"
}

variable "node_upgrade_max_unavailable" {
  description = "Nodes that may be unavailable during an upgrade of the apps and Kafka pools. null uses max_surge; \"1\" replaces nodes in place."
  type        = string
  default     = null
}

variable "kafka_vm_size" {
  description = "VM size of the Kafka node pools."
  type        = string
  default     = "Standard_D2s_v7"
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
