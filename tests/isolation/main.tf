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

# Resources in a VPC must not open a way out: Floci can put them on a network of their own.
resource "aws_vpc" "probe" { cidr_block = "10.9.0.0/16" }

resource "aws_subnet" "probe" {
  vpc_id     = aws_vpc.probe.id
  cidr_block = "10.9.1.0/24"
}

resource "aws_instance" "probe" {
  ami           = "ami-alpine"
  instance_type = "t3.micro"
  subnet_id     = aws_subnet.probe.id
}

resource "aws_iam_role_policy_attachment" "vpc" {
  role       = aws_iam_role.probe.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_lambda_function" "vpc" {
  function_name    = "stuntman-probe-vpc-${var.run_id}"
  role             = aws_iam_role.probe.arn
  runtime          = "python3.14"
  handler          = "handler.handler"
  filename         = "probe.zip"
  source_code_hash = filebase64sha256("probe.zip")
  timeout          = 60
  depends_on       = [aws_iam_role_policy_attachment.vpc]
  vpc_config {
    subnet_ids         = [aws_subnet.probe.id]
    security_group_ids = [aws_vpc.probe.default_security_group_id]
  }
}

resource "aws_lambda_invocation" "vpc" {
  function_name = aws_lambda_function.vpc.function_name
  input         = jsonencode({ aws_ip = var.aws_ip, host = var.host })
  depends_on    = [aws_instance.probe]
}

output "vpc_probe" {
  value = jsondecode(aws_lambda_invocation.vpc.result)
}

output "probe" {
  value = jsondecode(aws_lambda_invocation.probe.result)
}
