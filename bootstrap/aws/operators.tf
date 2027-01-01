# operators.tf: the AWS identities of the platform's operators (ADR 0012).
#
# Each operator's Kubernetes service account gets one IAM role through EKS
# Pod Identity, with only what that operator needs. The EBS CSI driver's role
# is in eks.tf, with its add-on. The operators themselves are installed with
# Helm by scripts/deploy.sh (ADR 0013); these are only their identities.

# The AWS Load Balancer Controller makes the Network Load Balancers of Kafka's
# external listener, and turns their source ranges into security group rules
# (ADR 0007). Its policy is the one its release publishes, kept unchanged in
# policies/ and named after the chart version pinned in
# platform/versions.yaml. Move the two together.
resource "aws_iam_policy" "load_balancer_controller" {
  name        = "${var.name}-aws-load-balancer-controller"
  description = "The AWS Load Balancer Controller's own policy, as published with v3.8.0"
  policy      = file("${path.module}/policies/aws-load-balancer-controller-3.8.0.json")
}

resource "aws_iam_role" "load_balancer_controller" {
  name               = "${var.name}-aws-load-balancer-controller"
  assume_role_policy = data.aws_iam_policy_document.pod_identity_assume.json
}

resource "aws_iam_role_policy_attachment" "load_balancer_controller" {
  role       = aws_iam_role.load_balancer_controller.name
  policy_arn = aws_iam_policy.load_balancer_controller.arn
}

resource "aws_eks_pod_identity_association" "load_balancer_controller" {
  cluster_name    = aws_eks_cluster.this.name
  namespace       = "kube-system"
  service_account = "aws-load-balancer-controller"
  role_arn        = aws_iam_role.load_balancer_controller.arn
}

# External Secrets reads SecureString parameters under /gonogo/ and nothing
# else, decrypting them with the account's default key for Parameter Store.
# Values are written by scripts/set-secret.sh and sync-mm2-certs.sh.
data "aws_iam_policy_document" "external_secrets" {
  statement {
    sid       = "ReadProjectParameters"
    actions   = ["ssm:GetParameter", "ssm:GetParameters", "ssm:GetParametersByPath"]
    resources = ["arn:aws:ssm:${var.region}:${local.account_id}:parameter/${var.name}/*"]
  }

  statement {
    sid       = "DecryptThroughParameterStore"
    actions   = ["kms:Decrypt"]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${var.region}.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "external_secrets" {
  name               = "${var.name}-external-secrets"
  assume_role_policy = data.aws_iam_policy_document.pod_identity_assume.json
}

resource "aws_iam_role_policy" "external_secrets" {
  name   = "read-project-parameters"
  role   = aws_iam_role.external_secrets.id
  policy = data.aws_iam_policy_document.external_secrets.json
}

resource "aws_eks_pod_identity_association" "external_secrets" {
  cluster_name    = aws_eks_cluster.this.name
  namespace       = "external-secrets"
  service_account = "external-secrets"
  role_arn        = aws_iam_role.external_secrets.arn
}
