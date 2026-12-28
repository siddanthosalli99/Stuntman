# Pinned versions

Recorded on 28 December 2026. Change them on purpose, and note why.

| Item | Version | Pinned in |
|---|---|---|
| Floci (emulator) | 2.7.0, standard image | `compose.yaml`, by digest |
| Terraform | 1.16.1 (same as Self-Heal) | `compose.yaml`, by digest |
| Lambda runtime image | `public.ecr.aws/lambda/python:3.14` | `compose.yaml`, by digest |
| Images for `make emulator` only | `postgres:16-alpine`, `alpine:latest` | Not pinned. Floci chooses them, and no rehearsal uses them |
| Terraform AWS provider | 6.75.0 (same as Self-Heal) | The example and `tests/smoke/provider.tf`, with checksums in `.terraform.lock.hcl`. The example's lock file pins it too |
| Trivy (comparison only) | 0.77.0. Version 0.69.4 was malicious (March 2026), so it runs without internet and is pinned | `scenarios/trivy.sh`, by digest |
| Python packages | pydantic 2.14.4, python-hcl2 8.3.0, PyYAML 6.0.5, typer 0.30.1. For development: ruff 0.17.8, mypy 2.5.0, pytest 9.2.0 | `pyproject.toml`, everything with checksums in `uv.lock` |
| uv (installs from the lock file) | 0.14.0 | `Makefile` |

On the laptop: Ubuntu 26.04, Docker 29.10.2, Compose 5.3.1, Python 3.14.4.

GitHub runner `ubuntu-24.04`, image 20261129: Docker 28.0.4, Compose 2.38.2. The `isolated` gateway mode in `compose.yaml` works there: the isolation test runs on every push.

| GitHub Action | Version | Pinned in |
|---|---|---|
| actions/checkout | 7.0.1 | the workflows, by commit |
| actions/setup-python | 7.1.0 | `action.yml` files and `checks.yml`, by commit |
| actions/upload-artifact | 7.0.2 | `action.yml` files, by commit |
| actions/download-artifact | 8.0.2 | `comment/action.yml` and `deploy.yml`, by commit |
| aws-actions/configure-aws-credentials | 6.3.3 | `deploy.yml`, by commit |
| hashicorp/setup-terraform | 4.0.1 | `deploy.yml`, by commit. It installs Terraform 1.16.1 |
