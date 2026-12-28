# Longer than the 30 seconds for which the queue hides a message.
resource "aws_lambda_function" "worker" {
  timeout = 60
}
