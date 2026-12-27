# Progress

## Now
Phase 1 has run completely (28 December 2026). The result meets the "Go" rules. **Next: my decision, go, narrow or stop.** Phase 2 does not start before that.

## Phase 1: The five-change test
| Step | Result | Evidence |
|---|---|---|
| A. Emulator check | Done. The exact-queue permission works | [emulator-check.md](docs/emulator-check.md) |
| B. Sample stack healthy under traffic | Done. The control `0-no-change` passed | [examples/orders](examples/orders) |
| C. Five changes, three runs each on the emulator | Done | [five-change-test.md](docs/five-change-test.md) |
| D. Five changes on real AWS | Done. Changes 1 to 4 match, change 5 differs as expected. Nothing is left | [runs](docs/evidence/phase-1/aws), [leftover check](docs/evidence/phase-1/aws/left.txt) |

## Phase 0: Setup
| "Done when" | Result | Evidence |
|---|---|---|
| `make up` starts the emulator | Passed | [up.txt](docs/evidence/phase-0/up.txt) |
| A one-bucket apply works | Passed twice | [1](docs/evidence/phase-0/smoke-1.txt), [2](docs/evidence/phase-0/smoke-2.txt) |
| The isolation test passes | Passed twice, and failed when the network was opened on purpose | [1](docs/evidence/phase-0/isolation-1.txt), [2](docs/evidence/phase-0/isolation-2.txt), [sabotage](docs/evidence/phase-0/isolation-sabotage.txt) |
| `make down` leaves nothing | Passed | [down.txt](docs/evidence/phase-0/down.txt) |

**Names.** No Marketplace page exists for "stuntman" or "stuntman-for-terraform" (both 404). That is a hint, not a reservation. The image name is under our own GitHub account, so nobody else can take it.

## Decisions
- One `AWS_ENDPOINT_URL` instead of a list of endpoints per service, so no service can be forgotten.
- `allowed_account_ids` makes Terraform itself stop on a wrong account.
- Terraform keeps its state in memory during a rehearsal, never on disk.
- Floci's Docker network is isolated from the laptop too, not only from the internet.
- EC2 and ECS run in Floci's mock mode, because their real containers can reach the internet.
- Each change is a small Terraform override file on top of the sample stack. Going back means deleting that file.
- On AWS the changes run one after another: the account allows only 10 Lambda executions at once.

## Problems and fixes
- **Bucket creation failed** (`lookup 000000000000.floci`): the provider calls S3 Control at `<account>.<endpoint host>`. Added that name as a network alias.
- **VPC containers could reach the internet.** Floci puts EC2 and ECS containers on its own open network. Mock mode closes it, and the isolation test now covers it.
- **False "data was lost" for change 4.** After a failed apply, Terraform's outputs show names of resources that don't exist. The check now reads the state. All 15 runs were repeated.
- **The app failed on AWS only.** JSON labelled as form data is base64-encoded by AWS and not by the emulator. The traffic script now sends `application/json`.
- **`docker compose down` left a container behind**, because it ignores one-off containers. Terraform is now a normal service.
- **The isolation test failed on its second run:** its role already existed. Each run now uses its own ID.

## To remember
- The `test` key skips all permission checks. Only Terraform may use it.
- Phase 2: killing the script (SIGTERM) leaves containers behind. The engine must handle it at every step.
- Phase 2: read names from the state, never from outputs.
- Phase 2: list slow permission changes and encoded request bodies as known gaps.
- Phase 2: a user's own provider block won't have `s3_use_path_style` or `allowed_account_ids`. The engine must add them.
- Phase 3: check that the GitHub runner's Docker supports the `isolated` gateway mode.
