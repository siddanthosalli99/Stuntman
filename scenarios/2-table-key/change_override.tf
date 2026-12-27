# Every order already has "created", so the app itself fits the new key.
resource "aws_dynamodb_table" "orders" {
  range_key = "created"
  attribute {
    name = "id"
    type = "S"
  }
  attribute {
    name = "created"
    type = "S"
  }
}
