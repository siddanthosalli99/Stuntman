#!/usr/bin/env bash
# Rehearse several "base head" pairs, four at a time. One folder per pair.
# Usage: runs.sh <repo> <output folder> <base:head[:folder]>...
set -euo pipefail
repo=$1 out=$2; shift 2
bin=$(cd "$(dirname "$0")/../.." && pwd)/.venv/bin/stuntman
mkdir -p "$out"
export repo out bin
printf '%s\n' "$@" | xargs -P 4 -I{} bash -c '
  IFS=: read -r base head folder <<<"{}"; to="$out/${folder:-$base--$head}"; mkdir -p "$to"; begun=$SECONDS; code=0
  "$bin" rehearse --repo "$repo" --base "$base" --head "$head" --out "$to" >"$to/summary.txt" 2>"$to/steps.txt" || code=$?
  echo "${to#"$out/"}: exit $code after $((SECONDS - begun)) s: $(jq -r ".verdict + \" | \" + (.reasons | join(\" | \"))" "$to/report.json")"'
