# Progress

## Now
**Phase 6, the launch: everything is done except the Marketplace** (29 December 2026). The `v0.1.0` release is a draft on GitHub, and I publish it myself. The [video](https://youtu.be/gQKtwWROBYA) is on YouTube and in the README (2 min 36 s, captions, no voice).

**On AWS now:** only the setup in `infra/aws` (sign-in, roles, state bucket) and AWS's own free backup of the deleted table, which expires on 1 February 2027. The live orders stack (14 resources) was removed on 28 December 2026 with `infra/aws/destroy-live.sh` ([removal](docs/evidence/phase-4/removal/destroy.txt), [what is left](docs/evidence/phase-4/removal/left.txt)). The next deploy is rehearsed as a first deploy.

## Phase 6: Launch
| "Done when" | Result | Evidence |
|---|---|---|
| A fresh repo made only from the README gets a correct report | Passed: 2 of 2 pull requests, as expected beforehand | [comments](docs/evidence/phase-6/readme/comments.md), [repo](https://github.com/siddanthosalli99/stuntman-readme-test) |

Also done:
- The README's laptop steps [work on a clean GitHub runner](docs/evidence/phase-6/readme/laptop-steps.txt). Only the exit code check was added.
- [Sample report](https://siddanthosalli99.github.io/Stuntman/) on GitHub Pages, from a recorded run and labelled as such. `make sample` makes it again.
- [Threat model](docs/threat-model.md), [video script](docs/video-script.md), and a [last search](docs/prior-art.md) for similar tools.
- The five example pull requests stay open in this repo, so there is no separate example repo.

Not tested: a repo made by another person. This one is new, but it has the same author, and its app uses the same few AWS services.

**Check it yourself:** open [the test repo](https://github.com/siddanthosalli99/stuntman-readme-test/pulls) and read the two comments.

## Phase 5: How far can it be trusted?
| "Done when" | Result | Evidence |
|---|---|---|
| `docs/results.md` has the full table with every miss | Done: 18 of 20 right, 1 false alarm, 1 not covered, no false "Passed". Before the improvement 15 of 20, with 1 false "Passed". On the 5 unseen changes 3 of 5 | [results.md](docs/results.md) |
| All AWS resources of the test are gone | Passed | [left](docs/evidence/phase-5/aws/left-2.txt) |

Also run: the [isolation test](docs/evidence/phase-5/after/isolation.txt) with the frozen engine.

**Check it yourself**
1. Run the last command in [results.md](docs/results.md#repeat-it). It works out the score from the raw reports in a second.
2. `scenarios/make_repo.sh /tmp/orders`, then `.venv/bin/stuntman rehearse --repo /tmp/orders --base main --head 14-reserved-concurrency`. It says `NEEDS ATTENTION` and names the account limit. Before Phase 5 it said `PASSED`.

## Phase 4: The gate to real AWS
| "Done when" | Result | Evidence |
|---|---|---|
| A good change reaches AWS | Passed: the first deploy (14 resources) and a later change (2 updates). A real order reached the table both times | [first](docs/evidence/phase-4/gate/1-first-deploy.txt), [change](docs/evidence/phase-4/gate/6-good-change.txt) |
| Blocked: a failed rehearsal | Passed. A removed permission was really merged and never reached AWS | [log](docs/evidence/phase-4/gate/4-failed-rehearsal.txt) |
| Blocked: a commit without a rehearsal | Passed, as a drill | [log](docs/evidence/phase-4/gate/2-no-rehearsal.txt) |
| Blocked: a real plan made with an empty state | Passed, as a drill. A drill can't deploy | [log](docs/evidence/phase-4/gate/3-empty-state.txt) |
| Blocked: an old plan | Passed: approved, and still refused | [log](docs/evidence/phase-4/gate/7-old-plan.txt) |

Also run:
- [What the two roles may and may not do](docs/evidence/phase-4/setup/roles.txt), with AWS's policy simulator.
- Changes 2 and 4 of the five [again](docs/evidence/phase-4/regression), because the engine changed a little. The other three did not run again.

Not tested on GitHub: an approval without a reason when one is needed, a plan that was swapped, a re-run, and an apply that fails halfway. The code for them is there.

**Check it yourself:** open [the refused old plan](https://github.com/siddanthosalli99/Stuntman/actions/runs/52233877031) and read the summary and the red step.

## Phase 3: GitHub Action and report
| "Done when" | Result | Evidence |
|---|---|---|
| Five real pull requests, one per change, each get the right comment | Passed, 5 of 5, 3 to 3.5 minutes each on GitHub | [pull requests](https://github.com/siddanthosalli99/Stuntman/pulls), [copies](docs/evidence/phase-3/github/comments.md) |
| A pull request from a fork works without any secret | Passed: read-only token, `Secret source: None`, right comment | [fork](docs/evidence/phase-3/github/fork.md) |

Also run:
- The [isolation test](docs/evidence/phase-3/github/isolation.txt) passes on GitHub's runner with Docker 28.0.4. It runs on every push.
- The engine changed, so the Phase 2 tests ran again: [15 of 15 verdicts](docs/evidence/phase-3/five-changes/results.txt) and [30 of 30 kills](docs/evidence/phase-3/kill/results.txt). After those runs the engine changed once more, to name an AWS provider version that we never compared. Three single rehearsals ran after that.
- [Another provider version](docs/evidence/phase-3/provider-6.70.0/report.json) works, and the report says that we only compared 6.75.0.
- A second run updates the same comment.
- A [report full of hostile text](docs/evidence/phase-3/github/hostile-report.md) from a test pull request did no harm.

**Check it yourself:** open [example 3](https://github.com/siddanthosalli99/Stuntman/pull/3), read the comment and open "Full report" (GitHub asks you to sign in).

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

- Phase 3: two workflow files, not one. Only `workflow_run` can comment on a pull request from a fork without giving its code a token that can write.
- Phase 3: the Action installs from its own checkout and not from an image, so code, images and coverage list can't drift apart.
- Phase 3: `Needs attention` gives a warning, and the check stays green. `Failed` and `Could not rehearse` turn it red.
- Phase 3: the comment job makes the HTML itself. It never publishes HTML from a pull request.

- Phase 4: the gate compares actions, and for updates also the names of the attributes. Not values, because they always differ.
- Phase 4: the base of a rehearsal is the last commit that GitHub records as deployed, not the commit before.
- Phase 4: `live/` is a copy of the example, because Terraform allows no variable in `prevent_destroy`.
- Phase 4: only `Needs attention` asks for a reason. The queue whose messages can't be checked is always listed, so it doesn't count.
- Phase 4: no new budget alert. The account already has a zero-spend budget.

- Phase 5: a setting that was never compared with real AWS is `Not covered` and can't be `Passed`. The price is more "Needs attention".
- Phase 5: the engine stays as it was when it was frozen. The false alarm of change 11 was fixed after the score, and the published score doesn't include that.
- Phase 5: the old scripts `rehearse.py` and `probe.py` are gone. The emulator and AWS now use the same engine.

- Phase 6: no image on GHCR. The Action doesn't need one, and the laptop steps work from a checkout.
- Phase 6: the README pins the Action to a full commit, because a tag can be moved. Update it when the engine changes.

## Problems and fixes
- **A false alarm** for a queue policy that refuses plain HTTP: the emulator has nothing else, so the app broke only there. The report now says that it can't tell ([four rehearsals](docs/evidence/phase-5/fix-11)).
- **A false "Passed"** for reserved executions: a setting that nobody had compared counted as a small gap. Fixed in `1a5ed22`.
- **One AWS session was lost** when the laptop was switched off, and a stack stayed there for about five hours. Results are now saved in the project folder, and `scenarios/aws/run.py destroy` removes what a crash left.
- **The approval page showed only 10 of 14 actions.** It used the short list of the pull request comment. Now it shows all.
- **The state bucket's name is in the logs of the first two deploy runs.** It was a variable, and is now a secret. The bucket is private, so the name gives no access.
- **A push went out with a failing style check,** because its output was shortened and hid the exit code. Fixed in the next commit.
- **A faked report could say `Passed` although its own data said that the apply stopped.** The comment job now works out the verdict again and rejects a report that doesn't fit. A consistent fake is still possible, so the comment is advice and Phase 4 must not trust it.
- **"Matched real AWS" was shown for provider versions that we never compared.** The report now names the version.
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
- The fork `siddant-launchpad/Stuntman` was only for the fork test and can be deleted.
- The gate can check that a reason exists, not that it is good. The first deploy says "approved production".
- An AWS account can have GitHub as identity provider only once. If Self-Heal needs it later, it must use the existing one.
- The emulator only has plain HTTP. If a **change** adds a rule about that and the app breaks, the verdict is `Needs attention`, also when something else in the same change broke the app. If the **base** already has such a rule, the app is broken before the change, and the verdict is `Could not rehearse`.
- Known risk: renaming a table without `moved` can hang on the emulator, seen in 1 of 6 runs. The report then says `Could not rehearse` after 10 minutes.
