terraform {
  required_version = "1.16.1"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
  }
}

provider "aws" {
  region = "ap-south-1"
  # Terraform stops here if the account is not the emulator's.
  allowed_account_ids = ["000000000000"]
  s3_use_path_style   = true
  max_retries         = 1
}
