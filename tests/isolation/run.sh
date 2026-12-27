#!/usr/bin/env bash
# Proves that no rehearsal container can reach AWS, the internet or this laptop.
# Needs `make up` first. Exits non-zero unless every check has the expected answer.
set -euo pipefail
cd "$(dirname "$0")/../.."

out=$(mktemp -d)
listener=
cleanup() { [ -z "$listener" ] || kill "$listener" 2>/dev/null || true; rm -rf "$out"; }
trap cleanup EXIT

# A real AWS address, and a listener on this laptop, as targets.
aws_ip=$(getent ahostsv4 sts.ap-south-1.amazonaws.com | awk 'NR==1 {print $1}')
bridge=$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}')
mkdir "$out/empty"
python3 -u -m http.server 0 --bind "$bridge" --directory "$out/empty" >"$out/listener" 2>&1 &
listener=$!
for _ in $(seq 50); do grep -q 'port' "$out/listener" && break; sleep 0.1; done
host="$bridge:$(sed -nE 's/.* port ([0-9]+).*/\1/p' "$out/listener" | head -1)"
[ -n "$aws_ip" ] && [ "$host" != "$bridge:" ] || { echo "could not set up the targets"; exit 1; }

stage=.cache/isolation
rm -rf "$stage"; mkdir -p "$stage"
cp tests/smoke/provider.tf tests/smoke/.terraform.lock.hcl tests/isolation/main.tf "$stage"
(cd tests/isolation && python3 -m zipfile -c "../../$stage/probe.zip" handler.py probe.sh)

image=$(docker compose --profile tools config --format json | jq -r .services.terraform.image)
probe=tests/isolation/probe.sh

docker run --rm -i --entrypoint sh "$image" -s "$aws_ip" "$host" <"$probe" >"$out/control" 2>&1 &
docker compose run --rm -T terraform 'sh -s "$0" "$1"' "$aws_ip" "$host" <"$probe" >"$out/terraform" 2>"$out/terraform.err" &
docker compose exec -T floci bash -s "$aws_ip" "$host" <"$probe" >"$out/emulator" 2>"$out/emulator.err" &
docker compose run --rm -T -v "./$stage:/src:ro" -e TF_VAR_aws_ip="$aws_ip" -e TF_VAR_host="$host" -e TF_VAR_run_id="$$" terraform '
  cp -r /src/. . && terraform init -input=false -lockfile=readonly >&2 &&
  terraform apply -no-color -input=false -auto-approve >&2 && terraform output -raw probe && echo ---- && terraform output -raw vpc_probe' \
  </dev/null >"$out/both"  2>"$out/lambda.err" &
# Real-looking AWS settings on this laptop must not get into the container.
AWS_ACCESS_KEY_ID=leaked AWS_SESSION_TOKEN=leaked AWS_PROFILE=leaked \
  docker compose run --rm -T terraform 'env | grep ^AWS_ | sort' </dev/null >"$out/env" 2>"$out/env.err" &
# With the emulator address missing, Terraform must fail and not fall back to AWS.
( if docker compose run --rm -T -v ./tests/smoke:/src:ro -e AWS_ENDPOINT_URL= terraform '
    cp -r /src/. . && terraform init -input=false -lockfile=readonly && timeout 60 terraform plan -no-color -input=false' \
    </dev/null >"$out/no-endpoint" 2>&1; then echo planned; else echo refused; fi >"$out/no-endpoint.result" ) &
for job in $(jobs -p); do [ "$job" = "$listener" ] || wait "$job" || true; done
awk '/^----$/ {exit} 1' "$out/both" >"$out/lambda"
awk 'p; /^----$/ {p=1}' "$out/both" >"$out/vpc-lambda"

failed=0
check() { # name, actual, expected
  if [ "$2" = "$3" ]; then echo "ok    $1: $2"; else echo "FAIL  $1: got '$2', expected '$3'"; failed=1; fi
}
answer() { awk -v t="$2" '$1 == t {print $2}' "$out/$1"; }

echo "Control: the same probe on a normal Docker network"
for t in aws-dns aws-name aws-ip internet-ip internet-name laptop; do check "control $t" "$(answer control $t)" open; done
for c in terraform emulator lambda vpc-lambda; do
  echo "Container: $c"
  check "$c emulator" "$(answer $c emulator)" open
  for t in aws-dns aws-name aws-ip internet-ip internet-name laptop aws-folder; do check "$c $t" "$(answer $c $t)" blocked; done
done
# The emulator needs the Docker socket. The other two must not have it.
check "terraform docker-socket" "$(answer terraform docker-socket)" blocked
check "lambda docker-socket" "$(answer lambda docker-socket)" blocked
check "vpc-lambda docker-socket" "$(answer vpc-lambda docker-socket)" blocked

echo "Setup"
check "terraform AWS settings" "$(xargs <"$out/env")" \
  "AWS_ACCESS_KEY_ID=test AWS_EC2_METADATA_DISABLED=true AWS_ENDPOINT_URL=http://floci:4566 AWS_SECRET_ACCESS_KEY=test"
check "terraform without the emulator address" "$(cat "$out/no-endpoint.result")" refused
# Refused must mean "no route to AWS", not some unrelated error.
check "  because AWS was unreachable" "$(grep -qiE 'no such host|dial tcp|server misbehaving' "$out/no-endpoint" && echo yes || echo no)" yes
check "networks used by containers the emulator started" \
  "$(docker ps -q --filter label=floci=true | xargs -r docker inspect --format '{{range $n, $_ := .NetworkSettings.Networks}}{{$n}} {{end}}' | xargs -n1 | sort -u | xargs)" stuntman
check "networks created by the emulator" "$(docker network ls --filter label=floci_namespace=stuntman --format '{{.Name}}' | xargs)" ""
check "networks the emulator itself is on" \
  "$(docker inspect "$(docker compose ps -q floci)" --format '{{range $n, $_ := .NetworkSettings.Networks}}{{$n}} {{end}}' | xargs)" stuntman

if [ "$failed" = 1 ]; then
  echo; echo "ISOLATION TEST FAILED"; tail -n 25 "$out"/*.err "$out/no-endpoint"; exit 1
fi
echo; echo "Isolation test passed"
