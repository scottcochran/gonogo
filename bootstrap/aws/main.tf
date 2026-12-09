# One-time foundations for AWS: remote state, the image registry, the network
# with its one fixed egress address, and the EKS cluster that Kafka, MM2 and
# the agents run on (ADR 0002, ADR 0003, ADR 0007). The network is in
# network.tf, the cluster in eks.tf, the read-only CI identity in ci.tf.
#
# Unlike multi-cloud's bootstrap, this is not free to keep idle: the EKS
# control plane, the nodes and the NAT gateway are billed by the hour.

data "aws_caller_identity" "current" {}

data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  tags = {
    project    = var.name
    managed-by = "opentofu"
    layer      = "bootstrap"
  }

  account_id = data.aws_caller_identity.current.account_id

  # Three zones: Kafka spreads one broker per zone (ADR 0004).
  azs = slice(data.aws_availability_zones.available.names, 0, 3)
}

# ---------------------------------------------------------------------------
# Remote state for the AWS layers
# ---------------------------------------------------------------------------

resource "aws_s3_bucket" "state" {
  bucket = "${var.name}-tofu-state-${local.account_id}-${var.region}"

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket = aws_s3_bucket.state.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    id     = "expire-old-state-versions"
    status = "Enabled"

    filter {}

    noncurrent_version_expiration {
      noncurrent_days = 90
    }
  }

  depends_on = [aws_s3_bucket_versioning.state]
}

# ---------------------------------------------------------------------------
# Image registry: one repository for the agents image (ADR 0013). As in
# multi-cloud, an image agents:1.0.0 is stored as the tag agents-1.0.0.
# ---------------------------------------------------------------------------

resource "aws_ecr_repository" "this" {
  name                 = var.name
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "this" {
  repository = aws_ecr_repository.this.name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the 20 newest images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 20
      }
      action = { type = "expire" }
    }]
  })
}
