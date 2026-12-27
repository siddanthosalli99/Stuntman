# provider.tf and the lock file are copied from tests/smoke by run.sh.
variable "aws_ip" { type = string }
variable "host" { type = string }
variable "run_id" { type = string }

resource "aws_iam_role" "probe" {
  name = "stuntman-probe-${var.run_id}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_lambda_function" "probe" {
  function_name    = "stuntman-probe-${var.run_id}"
  role             = aws_iam_role.probe.arn
  runtime          = "python3.14"
  handler          = "handler.handler"
  filename         = "probe.zip"
  source_code_hash = filebase64sha256("probe.zip")
  timeout          = 60
}

resource "aws_lambda_invocation" "probe" {
  function_name = aws_lambda_function.probe.function_name
  input         = jsonencode({ aws_ip = var.aws_ip, host = var.host })
}

output "probe" {
  value = jsondecode(aws_lambda_invocation.probe.result)
}
