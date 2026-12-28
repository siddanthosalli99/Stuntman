#!/usr/bin/env bash
# What Trivy says about each version of the orders stack. No internet: the rules are inside the image.
# Usage: trivy.sh <repo from make_repo.sh> <output folder> <branch>...
set -euo pipefail
repo=$1 out=$2; shift 2
image=aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36
mkdir -p "$out"
export repo out image
printf '%s\n' "$@" | xargs -P 4 -I{} bash -c '
  code=$(mktemp -d); trap "rm -rf $code" EXIT; chmod 755 "$code"
  git -C "$repo" archive {} infra | tar -x -C "$code"
  docker run --rm --network none -v "$code:/code:ro" -w /code "$image" config --quiet --skip-check-update \
    --skip-version-check --format json infra |
    jq "[.Results[]?.Misconfigurations[]? | {id: .ID, severity: .Severity, title: .Title, resource: .CauseMetadata.Resource}] | sort_by(.id, .resource)" >"$out/{}.json"'
