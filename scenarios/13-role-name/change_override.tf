resource "aws_iam_role" "api" {
  name = "${local.name}-orders-api"
}
