# Only for this change: a security group that a network interface uses. All of it is free.
resource "aws_vpc" "main" {
  cidr_block = "10.90.0.0/16"
  tags       = { Name = local.name }
}

resource "aws_subnet" "main" {
  vpc_id     = aws_vpc.main.id
  cidr_block = "10.90.1.0/24"
  tags       = { Name = local.name }
}

resource "aws_security_group" "app" {
  name        = local.name
  description = "Orders"
  vpc_id      = aws_vpc.main.id
  tags        = { Name = local.name }
  # Otherwise the provider keeps trying for 15 minutes.
  timeouts { delete = "1m" }
}

resource "aws_network_interface" "app" {
  subnet_id       = aws_subnet.main.id
  security_groups = [aws_security_group.app.id]
  tags            = { Name = local.name }
}
