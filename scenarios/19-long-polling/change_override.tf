resource "aws_sqs_queue" "orders" {
  receive_wait_time_seconds = 20
}
