#!/usr/bin/env bash
# Step A: check the emulator's behaviour. Needs `make up` first.
# Usage: run.sh [check ...]   Runs the checks side by side; exits non-zero on any difference.
# ec2_instance and ecs_task only mean something with unsafe-vpc.yaml, so they are not in the default list.
set -uo pipefail
cd "$(dirname "$0")/../.."
[ $# -gt 0 ] || set -- sqs_direct lambda_role queue_policy api_policy security_groups s3_names timing rds plan_noise
image=$(grep -om1 'public.ecr.aws/lambda/python:3.14@sha256:[0-9a-f]*' compose.yaml)
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT

one() {
  if [ "$1" = plan_noise ]; then
    # Exit code 2 from the second plan would mean changes that don't exist.
    docker compose run --rm -T -v ./tests/smoke:/src:ro terraform 'cp -r /src/. . && terraform init -input=false -lockfile=readonly >/dev/null &&
      terraform apply -no-color -input=false -auto-approve >/dev/null && terraform plan -no-color -input=false -detailed-exitcode; code=$?
      terraform destroy -no-color -input=false -auto-approve >/dev/null; echo "exit code of the second plan: $code"; exit $code' </dev/null
  else
    timeout 100 docker run --rm --network stuntman -e AWS_ACCESS_KEY_ID=test -e AWS_SECRET_ACCESS_KEY=test \
      -e AWS_ENDPOINT_URL=http://floci:4566 -v ./tests/emulator:/t:ro --entrypoint python "$image" /t/check.py "$1" "$image"
  fi
}
for c in "$@"; do (one "$c" >"$out/$c" 2>&1; echo $? >"$out/$c.code") & done; wait

failed=0
for c in "$@"; do
  echo "== $c"; cat "$out/$c"
  [ "$(cat "$out/$c.code")" = 0 ] || { failed=1; echo "== $c FAILED"; }
done
echo "== containers the emulator started"
docker ps --filter label=floci_namespace=stuntman --format '{{.Image}}  {{.Status}}' | sed 's/@sha256.*  /  /'
exit $failed
