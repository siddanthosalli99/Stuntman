# The policy names a role that doesn't exist.
data "aws_caller_identity" "current" {}

resource "aws_s3_bucket_policy" "receipts" {
  bucket = aws_s3_bucket.receipts.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/${local.name}-reports" }
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.receipts.arn}/*"
    }]
  })
}
