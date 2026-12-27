# The runner adds the provider block, because it differs between the emulator and AWS.
variable "suffix" {
  type        = string
  description = "Makes names unique, for example S3 bucket names on real AWS."
}

variable "token" {
  type        = string
  sensitive   = true
  description = "Random secret that callers must send, because the URL is public on AWS."
}

locals {
  name = "stuntman-orders-${var.suffix}"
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
}

resource "aws_sqs_queue" "orders" {
  name                       = local.name
  visibility_timeout_seconds = 30
}

resource "aws_dynamodb_table" "orders" {
  name         = local.name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "id"
  attribute {
    name = "id"
    type = "S"
  }
}

# --- API: public URL -> receipt in S3 -> message on the queue ---

resource "aws_iam_role" "api" {
  name               = "${local.name}-api"
  assume_role_policy = local.assume_lambda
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
  memory_size      = 256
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
  name               = "${local.name}-worker"
  assume_role_policy = local.assume_lambda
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

output "app" {
  value = {
    url    = aws_lambda_function_url.api.function_url
    bucket = aws_s3_bucket.receipts.bucket
    table  = aws_dynamodb_table.orders.name
  }
}
