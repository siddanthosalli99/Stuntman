# The orders service as it runs on real AWS. Only .github/workflows/deploy.yml applies it.
# Same as examples/orders, plus delete protection, backups and a limit on what its roles can ever do.

variable "token" {
  type        = string
  sensitive   = true
  description = "Random secret that callers must send, because the URL is public on AWS."
}

variable "permissions_boundary" {
  type        = string
  default     = null # A rehearsal has none, because the policy lives in infra/aws.
  description = "Policy that limits both roles. CI may not create a role without it."
}

locals {
  name = "stuntman-orders-live"
  assume_lambda = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_s3_bucket" "receipts" {
  bucket = "${local.name}-receipts"
  lifecycle { prevent_destroy = true }
}

resource "aws_s3_bucket_versioning" "receipts" {
  bucket = aws_s3_bucket.receipts.id
  versioning_configuration { status = "Enabled" }
}

resource "aws_sqs_queue" "orders" {
  name                       = local.name
  visibility_timeout_seconds = 30
}

resource "aws_dynamodb_table" "orders" {
  name                        = local.name
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "id"
  deletion_protection_enabled = true
  attribute {
    name = "id"
    type = "S"
  }
  point_in_time_recovery { enabled = true }
  lifecycle { prevent_destroy = true }
}

# --- API: public URL -> receipt in S3 -> message on the queue ---

resource "aws_iam_role" "api" {
  name                 = "${local.name}-api"
  assume_role_policy   = local.assume_lambda
  permissions_boundary = var.permissions_boundary
}

resource "aws_iam_role_policy" "api" {
  name = "app"
  role = aws_iam_role.api.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "s3:PutObject", Resource = "${aws_s3_bucket.receipts.arn}/*" },
      { Effect = "Allow", Action = "sqs:SendMessage", Resource = aws_sqs_queue.orders.arn },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.api.arn}:*" },
    ]
  })
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${local.name}-api"
  retention_in_days = 1
}

resource "aws_lambda_function" "api" {
  function_name    = "${local.name}-api"
  role             = aws_iam_role.api.arn
  runtime          = "python3.14"
  handler          = "app.api"
  filename         = "app.zip"
  source_code_hash = filebase64sha256("app.zip")
  memory_size      = 512
  timeout          = 10
  environment {
    variables = {
      TOKEN     = var.token
      BUCKET    = aws_s3_bucket.receipts.bucket
      QUEUE_URL = aws_sqs_queue.orders.url
    }
  }
  depends_on = [aws_iam_role_policy.api]
}

resource "aws_lambda_function_url" "api" {
  function_name = aws_lambda_function.api.function_name
  # The app checks the token itself. The provider adds the public permissions.
  authorization_type = "NONE"
}

# --- Worker: queue -> table ---

resource "aws_iam_role" "worker" {
  name                 = "${local.name}-worker"
  assume_role_policy   = local.assume_lambda
  permissions_boundary = var.permissions_boundary
}

resource "aws_iam_role_policy" "worker" {
  name = "app"
  role = aws_iam_role.worker.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"], Resource = aws_sqs_queue.orders.arn },
      { Effect = "Allow", Action = "dynamodb:PutItem", Resource = aws_dynamodb_table.orders.arn },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.worker.arn}:*" },
    ]
  })
}

resource "aws_cloudwatch_log_group" "worker" {
  name              = "/aws/lambda/${local.name}-worker"
  retention_in_days = 1
}

resource "aws_lambda_function" "worker" {
  function_name    = "${local.name}-worker"
  role             = aws_iam_role.worker.arn
  runtime          = "python3.14"
  handler          = "app.worker"
  filename         = "app.zip"
  source_code_hash = filebase64sha256("app.zip")
  memory_size      = 256
  timeout          = 10
  environment {
    variables = { TABLE = aws_dynamodb_table.orders.name }
  }
  depends_on = [aws_iam_role_policy.worker]
}

resource "aws_lambda_event_source_mapping" "worker" {
  event_source_arn = aws_sqs_queue.orders.arn
  function_name    = aws_lambda_function.worker.arn
}

output "url" { value = aws_lambda_function_url.api.function_url }
output "table" { value = aws_dynamodb_table.orders.name }
