# What a normal repo has. The rehearsal adds its own safety settings on top.
terraform {
  required_version = "~> 1.16"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }
  # The real state. Never used in a rehearsal.
  backend "s3" {
    bucket       = "example-terraform-state"
    key          = "orders/terraform.tfstate"
    region       = "ap-south-1"
    use_lockfile = true
  }
}

provider "aws" {
  region = "ap-south-1"
}
