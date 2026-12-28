# The URL belongs to the function, so callers of the old URL get no answer.
resource "aws_lambda_function" "api" {
  function_name = "${local.name}-orders-api"
}
