# Pinned versions

Recorded on 28 December 2026. Change them on purpose, and note why.

| Item | Version | Pinned in |
|---|---|---|
| Floci (emulator) | 2.7.0, standard image | `compose.yaml`, by digest |
| Terraform | 1.16.1 (same as Self-Heal) | `compose.yaml`, by digest |
| Lambda runtime image | `public.ecr.aws/lambda/python:3.14` | `compose.yaml`, by digest |
| Images for `make emulator` only | `postgres:16-alpine`, `alpine:latest` | Not pinned. Floci chooses them, and no rehearsal uses them |
| Terraform AWS provider | 6.75.0 (same as Self-Heal) | `tests/smoke/provider.tf` and `scenarios/aws/provider.tf`, with checksums in `.terraform.lock.hcl` |

On the laptop: Ubuntu 26.04, Docker 29.10.2, Compose 5.3.1, Python 3.14.4.

The `isolated` gateway mode in `compose.yaml` needs a recent Docker Engine. Check the version on the GitHub runner in Phase 3.
