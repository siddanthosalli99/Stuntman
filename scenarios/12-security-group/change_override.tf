# AWS can't edit a description, so Terraform deletes the group first, while it is in use.
resource "aws_security_group" "app" {
  description = "Orders service"
}
