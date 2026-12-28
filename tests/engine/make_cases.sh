#!/usr/bin/env bash
# Extra branches for the edge cases, on top of a repo from scenarios/make_repo.sh.
# Usage: make_cases.sh <repo>
set -euo pipefail
repo=$(cd "$1" && pwd)
cd "$(dirname "$0")/../.."; cd "$repo"
branch() { git switch -qC "$1" "${2:-main}"; }
save() { git add -A; git commit -qm "$(git branch --show-current)"; }

branch empty; git rm -rqf infra; save

# The base version stops on apply: the role does not exist.
branch broken-base; sed -i 's/aws_iam_role.worker.arn/"arn:aws:iam::000000000000:role\/missing"/' infra/main.tf
cat >> infra/main.tf <<'T'
resource "aws_sqs_queue_policy" "broken" {
  queue_url = "http://floci:4566/000000000000/missing"
  policy    = "{}"
}
T
save

# The base version builds, but every request is refused.
branch sick-base; sed -i 's/x-token: rehearsal-token/x-token: wrong/' stuntman.yaml; save

branch typo; sed -i 's/^traffic:/trafic:/' stuntman.yaml; save
branch no-traffic 1-more-memory; sed -i '/^traffic:/,$d' stuntman.yaml; save

# The apply of the change never ends.
branch hangs; echo 'timeout_minutes: 1' >> stuntman.yaml
cat >> infra/main.tf <<'T'
resource "terraform_data" "hangs" {
  provisioner "local-exec" { command = "sleep 600" }
}
T
save

# Renamed in the code only: `moved` keeps the table and its rows.
branch moved
sed -i 's/aws_dynamodb_table" "orders"/aws_dynamodb_table" "renamed"/; s/aws_dynamodb_table\.orders/aws_dynamodb_table.renamed/' infra/main.tf
cat >> infra/main.tf <<'T'
moved {
  from = aws_dynamodb_table.orders
  to   = aws_dynamodb_table.renamed
}
T
save

# Real noise: this tag changes on every plan. The change on top is harmless, so the verdict is "Passed".
branch noisy; sed -i 's/^  visibility_timeout_seconds = 30/&\n  tags = { planned = timestamp() }/' infra/main.tf; save
branch noisy-change noisy; cp "$OLDPWD/scenarios/1-more-memory/change_override.tf" infra/; save

# A stack without an app: a module, a second provider, a number as key, a plain queue and a FIFO queue.
branch stores; git rm -rqf infra; mkdir -p infra/store
echo 'terraform: infra' > stuntman.yaml
cat > infra/main.tf <<'T'
provider "aws" { region = "ap-south-1" }
provider "aws" {
  alias  = "other"
  region = "eu-west-1"
}
module "store" { source = "./store" }
resource "aws_s3_bucket" "other" {
  provider = aws.other
  bucket   = "stuntman-other-region"
}
resource "aws_sqs_queue" "plain" { name = "plain" }
resource "aws_sqs_queue" "fifo" {
  name       = "ordered.fifo"
  fifo_queue = true
}
T
cat > infra/store/main.tf <<'T'
resource "aws_dynamodb_table" "numbers" {
  name         = "numbers"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "n"
  attribute {
    name = "n"
    type = "N"
  }
}
T
save
branch stores-lost stores; sed -i 's/name = "plain"/name = "renamed"/' infra/main.tf; sed -i 's/"numbers"$/"other"/' infra/store/main.tf; save
git switch -q main
