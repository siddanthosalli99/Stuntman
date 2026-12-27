# Progress

## Now
Phase 0 is finished (28 December 2026). Phase 1 step A, the emulator check, is next. It has not started.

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

## Problems and fixes
- **Bucket creation failed** (`lookup 000000000000.floci`): the provider calls S3 Control at `<account>.<endpoint host>`. Added that name as a network alias.
- **The isolation test failed on its second run:** its role already existed. Each run now uses its own ID.

## To remember
- Phase 1: IAM enforcement is switched on but **not tested yet**. The `test` key skips it.
- Phase 2: a user's own provider block won't have `s3_use_path_style` or `allowed_account_ids`. The engine must add them.
- Phase 3: check that the GitHub runner's Docker supports the `isolated` gateway mode.
