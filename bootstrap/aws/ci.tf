# Read-only identity for CI (ADR 0002, ADR 0012). GitHub Actions exchanges its
# own short-lived token for this role, so no AWS keys are stored in GitHub. The
# role can read infrastructure to produce a plan and cannot change anything.
#
# An account holds one OIDC provider per issuer URL, and multi-cloud's
# bootstrap already created GitHub's in this account. This layer reads it and
# does not own it: destroying multi-cloud's bootstrap would break this trust.

variable "github_repository" {
  description = "GitHub repository, as owner/name, whose workflows may plan."
  type        = string
  default     = "scottcochran/langchain-cloud"
}

variable "github_owner_id" {
  description = "Numeric ID of the repository's owner on GitHub. GitHub includes it in the identity it presents, so that a renamed or re-created account cannot inherit this trust."
  type        = string
  default     = "5066685"
}

variable "github_repository_id" {
  description = "Numeric ID of the repository on GitHub, included for the same reason."
  type        = string
  default     = "1489776926"
}

locals {
  # The subject GitHub presents: repo:<owner>@<owner id>/<name>@<repo id>:<context>
  github_owner   = split("/", var.github_repository)[0]
  github_name    = split("/", var.github_repository)[1]
  github_subject = "repo:${local.github_owner}@${var.github_owner_id}/${local.github_name}@${var.github_repository_id}"
}

data "aws_iam_openid_connect_provider" "github" {
  url = "https://token.actions.githubusercontent.com"
}

data "aws_iam_policy_document" "ci_plan_assume" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [data.aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    # Pull requests in this repository, and runs on its main branch.
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values = [
        "${local.github_subject}:pull_request",
        "${local.github_subject}:ref:refs/heads/main",
      ]
    }
  }
}

resource "aws_iam_role" "ci_plan" {
  name                 = "${var.name}-ci-plan"
  description          = "Read-only role for OpenTofu plans from GitHub Actions"
  assume_role_policy   = data.aws_iam_policy_document.ci_plan_assume.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "ci_plan_read_only" {
  role       = aws_iam_role.ci_plan.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

# ReadOnlyAccess includes reading secret values, which a plan never needs.
data "aws_iam_policy_document" "ci_plan_no_secrets" {
  statement {
    sid    = "NoSecretValues"
    effect = "Deny"
    actions = [
      "ssm:GetParameter",
      "ssm:GetParameters",
      "ssm:GetParametersByPath",
      "ssm:GetParameterHistory",
      "secretsmanager:GetSecretValue",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "ci_plan_no_secrets" {
  name   = "deny-secret-values"
  role   = aws_iam_role.ci_plan.id
  policy = data.aws_iam_policy_document.ci_plan_no_secrets.json
}

# A plan of the stacks reads Kubernetes objects, so CI needs a view-only entry
# in the cluster as well as IAM read access.
resource "aws_eks_access_entry" "ci_plan" {
  cluster_name  = aws_eks_cluster.this.name
  principal_arn = aws_iam_role.ci_plan.arn
}

resource "aws_eks_access_policy_association" "ci_plan" {
  cluster_name  = aws_eks_cluster.this.name
  principal_arn = aws_iam_role.ci_plan.arn
  policy_arn    = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSViewPolicy"

  access_scope {
    type = "cluster"
  }

  depends_on = [aws_eks_access_entry.ci_plan]
}
