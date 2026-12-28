# AWS wants a batching window for more than 10 messages.
resource "aws_lambda_event_source_mapping" "worker" {
  batch_size = 100
}
