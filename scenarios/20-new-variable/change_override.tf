# One more variable. The app doesn't read it.
resource "aws_lambda_function" "api" {
  environment {
    variables = {
      TOKEN     = var.token
      BUCKET    = aws_s3_bucket.receipts.bucket
      QUEUE_URL = aws_sqs_queue.orders.url
      LOG_LEVEL = "info"
    }
  }
}
