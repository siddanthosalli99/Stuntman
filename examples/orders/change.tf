# A public dataset bucket that belongs to another AWS account.
resource "aws_s3_bucket" "taken" {
  bucket = "noaa-ghcn-pds"
}
