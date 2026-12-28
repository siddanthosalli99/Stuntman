# New AWS accounts allow 10 executions at once and refuse to reserve any of them.
resource "aws_lambda_function" "api" {
  reserved_concurrent_executions = 5
}
