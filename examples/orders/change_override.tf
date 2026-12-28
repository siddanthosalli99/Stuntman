resource "aws_s3_bucket" "receipts" {
  bucket = "${local.name}-order-receipts"
}
