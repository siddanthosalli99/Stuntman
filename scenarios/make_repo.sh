#!/usr/bin/env bash
# A small Git repo like a user's: the orders stack on `main`, and one branch per change.
# A scenario's *.tf files are added, and its change.sed edits main.tf.
# A scenario with a base/ folder starts from its own branch, <scenario>-base.
# Usage: make_repo.sh <new folder>
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$1/infra"; cd "$1"
git init -q -b main
git config user.name stuntman; git config user.email stuntman@example.com; git config commit.gpgsign false
cp "$root"/examples/orders/{*.tf,app.py,.terraform.lock.hcl} infra/
sed "s|^terraform: .*|terraform: infra|" "$root/stuntman.yaml" >stuntman.yaml
git add -A; git commit -qm "The orders stack"
shopt -s nullglob
for change in "$root"/scenarios/[0-9]*-*/; do
  name=$(basename "$change"); base=main
  if [ -d "$change/base" ]; then
    base=$name-base
    git switch -qc "$base" main
    cp "$change"/base/*.tf infra/
    git add -A; git commit -qm "$base"
  fi
  git switch -qc "$name" "$base"
  for file in "$change"/*.tf; do cp "$file" infra/; done
  if [ -f "$change/change.sed" ]; then sed -i -f "$change/change.sed" infra/main.tf; fi
  git add -A; git commit -qm "$name"
done
git switch -q main
