resource "aws_sqs_queue" "orders" {
  name = "${local.name}-v2"
}
