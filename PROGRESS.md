# Progress

## Now
**Phase 2, the rehearsal engine, is finished** (28 December 2026). **Phase 3**, the GitHub Action and the report, has started.

## Phase 3: GitHub Action and report
- Draft: `report.html` next to `report.json`, made by `src/stuntman/page.py`. The design waits for approval.
- The engine now records when each request was sent and when each Terraform step ran. All five verdicts stayed the same in one run each.
- Next: pack the tool as an image, other AWS provider versions, the Action, the comment job, five real pull requests and one from a fork.
- GitHub's `ubuntu-24.04` runner has Docker 28.0.4. A real run there must still prove the closed network.

## Phase 2: The rehearsal engine
| "Done when" | Result | Evidence |
|---|---|---|
| The five changes give the right verdict through the CLI, three times in a row | Passed, 15 of 15, 130 to 147 seconds each | [five changes](docs/evidence/phase-2/five-changes/results.txt) |
| Killing it at every step leaves no containers and never gives `Passed` | Passed, 30 of 30: killed, stopped, Ctrl+C, and our own containers dying | [kill test](docs/evidence/phase-2/kill/results.txt) |

Also run: [edge cases](docs/evidence/phase-2/edge-cases/README.md) and the [isolation test](docs/evidence/phase-2/isolation.txt) again.

The five changes ran with an earlier commit than the kill test. The only change to the engine in between hides key IDs in the emulator's log.

**Check it yourself**
1. `make install prepare unit`
2. `scenarios/make_repo.sh /tmp/orders`
3. `.venv/bin/stuntman rehearse --repo /tmp/orders --base main --head 2-table-key` says `FAILED`, data was lost.
4. Run it again and press Ctrl+C in the middle. `docker ps -a` shows no `stuntman-` containers, and `stuntman-report/report.json` says `Could not rehearse`.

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

- Phase 2: the probe uses Python's standard library and not httpx, because it runs in the Lambda image, which has no httpx and no internet.
- Phase 2: a slow permission change is listed as a gap, but does not change the verdict. Phase 5 should show if that is right.
- Phase 2: the Phase 1 scripts stay until Phase 5, because the real-AWS runs use them.

## Problems and fixes
- **The first engine run never ended.** The data check read the app's own queue, which live traffic kept filling. Queues that a Lambda function reads are now skipped, and the report says so.
- **A crashed Terraform container would have looked like a failed change.** The engine now watches all three of its containers.
- **Bucket creation failed** (`lookup 000000000000.floci`): the provider calls S3 Control at `<account>.<endpoint host>`. Added that name as a network alias.
- **VPC containers could reach the internet.** Floci puts EC2 and ECS containers on its own open network. Mock mode closes it, and the isolation test now covers it.
- **False "data was lost" for change 4.** After a failed apply, Terraform's outputs show names of resources that don't exist. The check now reads the state. All 15 runs were repeated.
- **The app failed on AWS only.** JSON labelled as form data is base64-encoded by AWS and not by the emulator. The traffic script now sends `application/json`.
- **`docker compose down` left a container behind**, because it ignores one-off containers. Terraform is now a normal service.
- **The isolation test failed on its second run:** its role already existed. Each run now uses its own ID.

## To remember
- The `test` key skips all permission checks. Only Terraform may use it.
- Phase 3: the engine only knows the AWS provider 6.75.0 and runs only from a checkout. Strangers will need other providers, and a packaged version.
- Phase 3: check that the GitHub runner's Docker supports the `isolated` gateway mode.
