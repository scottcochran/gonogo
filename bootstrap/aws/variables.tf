variable "region" {
  description = "AWS Region for all resources. The project is limited to this one Region."
  type        = string
  default     = "us-east-2"
}

variable "name" {
  description = "Prefix for resource names. Shares the account with multi-cloud, whose prefix is multi-cloud."
  type        = string
  default     = "langchain-cloud"
}

variable "vpc_cidr" {
  description = "CIDR block for the cluster VPC. multi-cloud uses 10.20.0.0/16 in the same account."
  type        = string
  default     = "10.30.0.0/16"
}

variable "kubernetes_version" {
  description = "EKS Kubernetes minor version. All three clusters run the same minor (ADR 0003); upgrade them together, AWS first."
  type        = string
  default     = "1.36"
}

variable "api_public_cidrs" {
  description = "Addresses allowed to reach the public Kubernetes API endpoint. Authentication is still IAM; narrow this to your own address for more safety."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

# Node types are limited to Free Tier-eligible types while the AWS project is
# on the Free Plan (`aws ec2 describe-instance-types --filters
# Name=free-tier-eligible,Values=true`). The flex types give 2 vCPUs at full
# speed about 95% of the time, which suits a sandbox.

variable "system_instance_type" {
  description = "Instance type of the system node group (cluster add-ons, operators)."
  type        = string
  default     = "c7i-flex.large"
}

variable "apps_instance_type" {
  description = "Instance type of the apps node group (agents, MM2, Postgres)."
  type        = string
  default     = "m7i-flex.large"
}

variable "apps_node_count" {
  description = "Nodes in the apps node group."
  type        = number
  default     = 2
}

variable "kafka_instance_type" {
  description = "Instance type of the Kafka node groups."
  type        = string
  default     = "m7i-flex.large"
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
