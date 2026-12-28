#!/usr/bin/env bash
# Removes the live orders stack from REAL AWS, with all its data. CI can't do this on purpose.
# Needs STATE_BUCKET, the name of the state bucket.
# Usage: destroy-live.sh              show what would be destroyed
#        destroy-live.sh --approved   destroy it
set -euo pipefail
cd "$(dirname "$0")/../.."
bucket=${STATE_BUCKET:?Set it to the name of the state bucket}
export AWS_REGION=ap-south-1 AWS_PAGER= TF_VAR_token=unused
eval "$(aws configure export-credentials --format env)"
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cp -r live/. "$work"
sed -i 's/prevent_destroy = true/prevent_destroy = false/' "$work/main.tf"
.venv/bin/stuntman package --config live/stuntman.yaml && cp live/app.zip "$work"
tf() { terraform -chdir="$work" "$@"; }
tf init -input=false -lockfile=readonly -backend-config="bucket=$bucket" >/dev/null
tf plan -destroy -input=false -no-color -out=destroy.tfplan >"$work/log"
grep -E 'will be destroyed|^Plan' "$work/log" || true
[ "${1:-}" = --approved ] || exit 0

app=stuntman-orders-live
aws dynamodb update-table --table-name $app --no-deletion-protection-enabled >/dev/null
aws dynamodb wait table-exists --table-name $app
# S3 deletes a versioned bucket only when every version is gone.
while objects=$(aws s3api list-object-versions --bucket $app-receipts --max-items 500 \
  --query '{Objects: [Versions, DeleteMarkers][][].{Key: Key, VersionId: VersionId}, Quiet: `true`}' --output json) &&
  [ "$(jq '.Objects | length' <<<"$objects")" -gt 0 ]; do
  aws s3api delete-objects --bucket $app-receipts --delete "$objects" >/dev/null
done
# The state is the same as in the plan, so Terraform accepts it.
tf apply -input=false -no-color destroy.tfplan | grep -E 'Apply complete'
# So the next deploy rehearses a first deploy, and not a change.
repo=$(gh repo view --json nameWithOwner --jq .nameWithOwner)
for id in $(gh api "repos/$repo/deployments?environment=production&per_page=100" --jq '.[].id'); do
  gh api "repos/$repo/deployments/$id/statuses" -f state=inactive --silent
done
echo "The live stack is gone"
