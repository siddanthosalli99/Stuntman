# What GitHub Actions needs on real AWS: a private bucket for the state, and two roles without any stored key.
# Applied by hand, once. See README.md.
terraform {
  required_version = "~> 1.16.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
  }
}

variable "state_bucket" {
  type        = string
  description = "Name for the new bucket. S3 names are unique across all of AWS."
}

variable "account_id" {
  type        = string
  description = "Terraform stops if it is signed in to another account."
}

provider "aws" {
  region              = "ap-south-1"
  allowed_account_ids = [var.account_id]
  default_tags {
    tags = { project = "stuntman" }
  }
}

locals {
  # GitHub's format with the numeric IDs, so nobody can take over a deleted name.
  repo     = "repo:siddanthosalli99@77923058/Stuntman@1514164945"
  app      = "stuntman-orders-live"
  boundary = "stuntman-orders-boundary"
  arn = {
    bucket = "arn:aws:s3:::${local.app}-receipts"
    queue  = "arn:aws:sqs:ap-south-1:${var.account_id}:${local.app}"
    table  = "arn:aws:dynamodb:ap-south-1:${var.account_id}:table/${local.app}"
    lambda = "arn:aws:lambda:ap-south-1:${var.account_id}:function:${local.app}-*"
    logs   = "arn:aws:logs:ap-south-1:${var.account_id}:log-group:/aws/lambda/${local.app}-*"
    role   = "arn:aws:iam::${var.account_id}:role/${local.app}-*"
    events = "arn:aws:lambda:ap-south-1:${var.account_id}:event-source-mapping:*"
    state  = "arn:aws:s3:::${var.state_bucket}"
    limit  = "arn:aws:iam::${var.account_id}:policy/${local.boundary}"
  }
}

# --- The bucket: state, plans for a day, and the audit record ---

resource "aws_s3_bucket" "state" {
  bucket = var.state_bucket
  lifecycle { prevent_destroy = true }
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration { status = "Enabled" }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "state" {
  bucket     = aws_s3_bucket.state.id
  depends_on = [aws_s3_bucket_versioning.state]
  rule {
    id     = "plans" # They can hold secrets, and an old one must not be applied.
    status = "Enabled"
    filter { prefix = "plans/" }
    expiration { days = 1 }
    noncurrent_version_expiration { noncurrent_days = 1 }
  }
  rule {
    id     = "old-states"
    status = "Enabled"
    filter { prefix = "live/" }
    noncurrent_version_expiration { noncurrent_days = 30 }
  }
}

resource "aws_s3_bucket_policy" "state" {
  bucket     = aws_s3_bucket.state.id
  depends_on = [aws_s3_bucket_public_access_block.state]
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "OnlyEncryptedConnections"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [local.arn.state, "${local.arn.state}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}

# --- Who may sign in ---

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

resource "aws_iam_role" "ci" {
  for_each = {
    plan  = "ref:refs/heads/main"    # Pull requests and other branches get a different subject.
    apply = "environment:production" # GitHub gives this one only after the approval.
  }
  name                 = "stuntman-ci-${each.key}"
  max_session_duration = 3600
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Condition = { StringEquals = {
        "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
        "token.actions.githubusercontent.com:sub" = "${local.repo}:${each.value}"
      } }
    }]
  })
}

# --- What they may do ---

locals {
  read = [
    { Effect = "Allow", Action = ["s3:GetBucket*", "s3:GetEncryptionConfiguration", "s3:GetLifecycleConfiguration", "s3:GetReplicationConfiguration", "s3:GetAccelerateConfiguration", "s3:ListBucket", "s3:ListTagsForResource"], Resource = local.arn.bucket },
    { Effect = "Allow", Action = ["sqs:GetQueueAttributes", "sqs:GetQueueUrl", "sqs:ListQueueTags"], Resource = local.arn.queue },
    { Effect = "Allow", Action = ["dynamodb:Describe*", "dynamodb:ListTagsOfResource", "dynamodb:GetResourcePolicy"], Resource = local.arn.table },
    { Effect = "Allow", Action = ["lambda:GetFunction*", "lambda:GetPolicy", "lambda:ListVersionsByFunction", "lambda:ListTags"], Resource = local.arn.lambda },
    { Effect = "Allow", Action = ["lambda:GetEventSourceMapping", "lambda:ListTags"], Resource = local.arn.events },
    { Effect = "Allow", Action = ["logs:ListTagsForResource"], Resource = local.arn.logs },
    { Effect = "Allow", Action = ["logs:DescribeLogGroups"], Resource = "*" }, # AWS has no smaller scope for it.
    { Effect = "Allow", Action = ["iam:GetRole", "iam:GetRolePolicy", "iam:ListRolePolicies", "iam:ListAttachedRolePolicies"], Resource = local.arn.role },
    { Effect = "Allow", Action = "s3:ListBucket", Resource = local.arn.state },
  ]
  write = [
    { Effect = "Allow", Action = ["s3:CreateBucket", "s3:PutBucketVersioning", "s3:PutBucketTagging", "s3:TagResource", "s3:UntagResource"], Resource = local.arn.bucket },
    { Effect = "Allow", Action = ["sqs:CreateQueue", "sqs:SetQueueAttributes", "sqs:TagQueue", "sqs:UntagQueue", "sqs:DeleteQueue"], Resource = local.arn.queue },
    { Effect = "Allow", Action = ["dynamodb:CreateTable", "dynamodb:UpdateTable", "dynamodb:UpdateContinuousBackups", "dynamodb:TagResource", "dynamodb:UntagResource", "dynamodb:GetItem"], Resource = local.arn.table },
    { Effect = "Allow", Action = ["lambda:CreateFunction", "lambda:UpdateFunction*", "lambda:DeleteFunction*", "lambda:CreateFunctionUrlConfig", "lambda:AddPermission", "lambda:RemovePermission", "lambda:TagResource", "lambda:UntagResource"], Resource = local.arn.lambda },
    { Effect = "Allow", Action = ["lambda:CreateEventSourceMapping", "lambda:UpdateEventSourceMapping", "lambda:DeleteEventSourceMapping"], Resource = "*", Condition = { ArnLike = { "lambda:FunctionArn" = local.arn.lambda } } },
    { Effect = "Allow", Action = ["lambda:TagResource", "lambda:UntagResource"], Resource = local.arn.events },
    { Effect = "Allow", Action = ["logs:CreateLogGroup", "logs:DeleteLogGroup", "logs:PutRetentionPolicy", "logs:TagResource", "logs:UntagResource"], Resource = local.arn.logs },
    # CI may make roles for the app, but never one that can do more than the boundary, and it can't remove the boundary.
    { Effect = "Allow", Action = ["iam:CreateRole", "iam:PutRolePolicy", "iam:DeleteRolePolicy"], Resource = local.arn.role, Condition = { StringEquals = { "iam:PermissionsBoundary" = local.arn.limit } } },
    { Effect = "Allow", Action = ["iam:DeleteRole", "iam:TagRole", "iam:UntagRole", "iam:ListInstanceProfilesForRole"], Resource = local.arn.role },
    { Effect = "Allow", Action = "iam:PassRole", Resource = local.arn.role, Condition = { StringEquals = { "iam:PassedToService" = "lambda.amazonaws.com" } } },
    { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject"], Resource = "${local.arn.state}/live/terraform.tfstate" },
    { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], Resource = "${local.arn.state}/live/terraform.tfstate.tflock" },
    { Effect = "Allow", Action = "s3:GetObject", Resource = "${local.arn.state}/plans/*" },
    { Effect = "Allow", Action = "s3:PutObject", Resource = ["${local.arn.state}/audit/*", "${local.arn.state}/plans/*/apply.log"] },
    # Data is only ever deleted by hand, even if someone removes prevent_destroy.
    { Effect = "Deny", Action = ["s3:DeleteBucket", "dynamodb:DeleteTable", "dynamodb:DeleteBackup"], Resource = "*" },
  ]
}

resource "aws_iam_role_policy" "plan" {
  name = "read-and-save-the-plan"
  role = aws_iam_role.ci["plan"].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(local.read, [
      { Effect = "Allow", Action = "s3:GetObject", Resource = ["${local.arn.state}/live/terraform.tfstate", "${local.arn.state}/drill/*"] },
      { Effect = "Allow", Action = "s3:PutObject", Resource = ["${local.arn.state}/plans/*", "${local.arn.state}/audit/*"] },
    ])
  })
}

resource "aws_iam_role_policy" "apply" {
  name   = "deploy-the-orders-service"
  role   = aws_iam_role.ci["apply"].id
  policy = jsonencode({ Version = "2012-10-17", Statement = concat(local.read, local.write) })
}

# The most that any role of the app can ever do.
resource "aws_iam_policy" "boundary" {
  name = local.boundary
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["s3:PutObject", "s3:GetObject"], Resource = "${local.arn.bucket}/*" },
      { Effect = "Allow", Action = ["sqs:SendMessage", "sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"], Resource = local.arn.queue },
      { Effect = "Allow", Action = ["dynamodb:PutItem", "dynamodb:GetItem"], Resource = local.arn.table },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${local.arn.logs}:*" },
    ]
  })
}
