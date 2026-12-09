# The EKS cluster (ADR 0003): three node groups (system, apps, and Kafka with
# one group per zone), the add-ons every later layer needs, and access for
# whoever applies this layer.
#
# - Access: API mode only (access entries, no aws-auth ConfigMap). EKS grants
#   cluster admin to the identity that creates the cluster, which handles
#   IAM Identity Center session roles correctly. Other people get access
#   entries of their own.
# - Pod credentials: EKS Pod Identity (ADR 0012). Node instance metadata is
#   limited to one hop, so pods cannot borrow the node's role.
# - Versions: upgrade_policy STANDARD, so a version leaving standard support is
#   upgraded instead of moving to extended support, which costs six times as
#   much per hour.

# ---------------------------------------------------------------------------
# Cluster
# ---------------------------------------------------------------------------

data "aws_iam_policy_document" "cluster_assume" {
  statement {
    actions = ["sts:AssumeRole", "sts:TagSession"]

    principals {
      type        = "Service"
      identifiers = ["eks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "cluster" {
  name               = "${var.name}-eks-cluster"
  assume_role_policy = data.aws_iam_policy_document.cluster_assume.json
}

resource "aws_iam_role_policy_attachment" "cluster" {
  role       = aws_iam_role.cluster.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"
}

resource "aws_eks_cluster" "this" {
  name     = var.name
  version  = var.kubernetes_version
  role_arn = aws_iam_role.cluster.arn

  access_config {
    authentication_mode                         = "API"
    bootstrap_cluster_creator_admin_permissions = true
  }

  vpc_config {
    subnet_ids              = aws_subnet.private[*].id
    endpoint_private_access = true
    endpoint_public_access  = true
    public_access_cidrs     = var.api_public_cidrs
  }

  upgrade_policy {
    support_type = "STANDARD"
  }

  depends_on = [aws_iam_role_policy_attachment.cluster]
}

# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

data "aws_iam_policy_document" "node_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "node" {
  name               = "${var.name}-eks-node"
  assume_role_policy = data.aws_iam_policy_document.node_assume.json
}

# The VPC CNI keeps its permissions on the node role: it must run before Pod
# Identity can, so it cannot use Pod Identity itself.
resource "aws_iam_role_policy_attachment" "node" {
  for_each = toset([
    "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",
    "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy",
    "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryPullOnly",
  ])

  role       = aws_iam_role.node.name
  policy_arn = each.value
}

# IMDSv2 only, one hop: processes on the node can reach instance metadata,
# pods cannot. Root volumes are encrypted gp3.
resource "aws_launch_template" "node" {
  name_prefix = "${var.name}-node-"

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  block_device_mappings {
    device_name = "/dev/xvda"

    ebs {
      volume_size           = 40
      volume_type           = "gp3"
      encrypted             = true
      delete_on_termination = true
    }
  }

  tag_specifications {
    resource_type = "instance"
    tags          = merge(local.tags, { Name = "${var.name}-node" })
  }

  update_default_version = true
}

locals {
  # name -> settings. Kafka has one group per zone, so a replacement node, and
  # the broker's zonal EBS volume, stay in the same zone (ADR 0004).
  node_groups = merge(
    {
      system = {
        instance_type = var.system_instance_type
        size          = 1
        subnets       = [aws_subnet.private[0].id]
        taint         = null
      }
      apps = {
        instance_type = var.apps_instance_type
        size          = var.apps_node_count
        subnets       = aws_subnet.private[*].id
        taint         = null
      }
    },
    {
      for i, az in local.azs : "kafka-${substr(az, -1, 1)}" => {
        instance_type = var.kafka_instance_type
        size          = var.kafka_nodes_per_zone
        subnets       = [aws_subnet.private[i].id]
        taint         = { key = "dedicated", value = "kafka", effect = "NO_SCHEDULE" }
      }
    }
  )
}

resource "aws_eks_node_group" "this" {
  for_each = local.node_groups

  cluster_name    = aws_eks_cluster.this.name
  node_group_name = each.key
  node_role_arn   = aws_iam_role.node.arn
  subnet_ids      = each.value.subnets
  ami_type        = "AL2023_x86_64_STANDARD"
  instance_types  = [each.value.instance_type]
  capacity_type   = "ON_DEMAND"

  launch_template {
    id      = aws_launch_template.node.id
    version = aws_launch_template.node.latest_version
  }

  scaling_config {
    desired_size = each.value.size
    min_size     = each.value.size
    max_size     = max(each.value.size, 1)
  }

  update_config {
    max_unavailable = 1
  }

  node_repair_config {
    enabled = true
  }

  labels = {
    "langchain-cloud/pool" = startswith(each.key, "kafka") ? "kafka" : each.key
  }

  dynamic "taint" {
    for_each = each.value.taint == null ? [] : [each.value.taint]

    content {
      key    = taint.value.key
      value  = taint.value.value
      effect = taint.value.effect
    }
  }

  depends_on = [
    aws_iam_role_policy_attachment.node,
    aws_eks_addon.before_nodes,
    aws_route_table_association.private,
  ]
}

# ---------------------------------------------------------------------------
# Add-ons. Versions are EKS's defaults for the cluster version; EKS reports
# newer ones, and they are upgraded on purpose, not on every apply.
# ---------------------------------------------------------------------------

# Networking and Pod Identity must be in place before nodes join.
resource "aws_eks_addon" "before_nodes" {
  for_each = toset(["vpc-cni", "kube-proxy", "eks-pod-identity-agent"])

  cluster_name                = aws_eks_cluster.this.name
  addon_name                  = each.value
  resolve_conflicts_on_create = "OVERWRITE"
  resolve_conflicts_on_update = "PRESERVE"
}

# CoreDNS needs nodes to schedule on.
resource "aws_eks_addon" "coredns" {
  cluster_name                = aws_eks_cluster.this.name
  addon_name                  = "coredns"
  resolve_conflicts_on_create = "OVERWRITE"
  resolve_conflicts_on_update = "PRESERVE"

  depends_on = [aws_eks_node_group.this]
}

# The EBS CSI driver provisions Kafka's and Postgres's volumes. Its controller
# gets AWS permissions through Pod Identity. The gp3 StorageClass itself is a
# Kubernetes object, created with the Kafka platform in phase 2.
data "aws_iam_policy_document" "pod_identity_assume" {
  statement {
    actions = ["sts:AssumeRole", "sts:TagSession"]

    principals {
      type        = "Service"
      identifiers = ["pods.eks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "ebs_csi" {
  name               = "${var.name}-ebs-csi"
  assume_role_policy = data.aws_iam_policy_document.pod_identity_assume.json
}

resource "aws_iam_role_policy_attachment" "ebs_csi" {
  role       = aws_iam_role.ebs_csi.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy"
}

resource "aws_eks_addon" "ebs_csi" {
  cluster_name                = aws_eks_cluster.this.name
  addon_name                  = "aws-ebs-csi-driver"
  resolve_conflicts_on_create = "OVERWRITE"
  resolve_conflicts_on_update = "PRESERVE"

  pod_identity_association {
    role_arn        = aws_iam_role.ebs_csi.arn
    service_account = "ebs-csi-controller-sa"
  }

  depends_on = [aws_eks_node_group.this, aws_iam_role_policy_attachment.ebs_csi]
}
