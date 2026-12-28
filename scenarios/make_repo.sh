#!/usr/bin/env bash
# A small Git repo like a user's: the orders stack on `main`, and one branch per change.
# Usage: make_repo.sh <new folder>
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$1/infra"; cd "$1"
git init -q -b main
git config user.name stuntman; git config user.email stuntman@example.com; git config commit.gpgsign false
cp "$root"/examples/orders/{*.tf,app.py,.terraform.lock.hcl} infra/
sed "s|^terraform: .*|terraform: infra|" "$root/stuntman.yaml" >stuntman.yaml
git add -A; git commit -qm "The orders stack"
for change in "$root"/scenarios/[0-9]-*/; do
  git switch -qc "$(basename "$change")" main
  cp "$change"/*.tf infra/
  git add -A; git commit -qm "$(basename "$change")"
done
git switch -q main
