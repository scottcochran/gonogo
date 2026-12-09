# What later layers and people need from the AWS bootstrap: where state and
# images live, how to reach the cluster, and the fixed egress address that the
# other two clouds allow through to their Kafka listeners (ADR 0007).

output "state_bucket" {
  description = "S3 bucket for OpenTofu state. Put it in backend.hcl."
  value       = aws_s3_bucket.state.bucket
}

output "image_repository" {
  description = "ECR repository URL for the agents image (ADR 0013)."
  value       = aws_ecr_repository.this.repository_url
}

output "egress_ip" {
  description = "Fixed public address of all outbound traffic from the cluster. GCP and Azure allow it to their Kafka listeners."
  value       = aws_eip.egress.public_ip
}

output "cluster_name" {
  description = "EKS cluster name."
  value       = aws_eks_cluster.this.name
}

output "kubernetes_version" {
  description = "Kubernetes version the cluster runs. Pin kubernetes_version to it."
  value       = aws_eks_cluster.this.version
}

output "kubeconfig_command" {
  description = "Adds the cluster to your kubeconfig."
  value       = "aws eks update-kubeconfig --region ${var.region} --name ${aws_eks_cluster.this.name} --alias ${var.name}-aws"
}

output "vpc_id" {
  description = "Cluster VPC."
  value       = aws_vpc.this.id
}

output "private_subnet_ids" {
  description = "Private subnets, one per zone, where nodes run."
  value       = aws_subnet.private[*].id
}

output "public_subnet_ids" {
  description = "Public subnets, one per zone, for internet-facing load balancers."
  value       = aws_subnet.public[*].id
}

output "ci_plan_role_arn" {
  description = "Role that GitHub Actions assumes to plan."
  value       = aws_iam_role.ci_plan.arn
}
