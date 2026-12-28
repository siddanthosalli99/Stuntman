# How far can a rehearsal be trusted?

**Result: Stuntman gave the right verdict for 18 of 20 changes, and no false "Passed" with its final rules. Before we improved it, it said `Passed` for one change that real AWS refused.** It raised one false alarm, and for one change it only said that it could not know.

Please read the limits too: one small stack, one AWS run per change, and the same author wrote the tool and the changes. Of the five changes that were kept unseen, **3 of 5** were right.

All runs were on 28 December 2026. The [expected results and the scoring rules](../scenarios/README.md) were committed in `53fd6bd`, before any of the new changes ran. The raw output shows [older commit IDs](evidence/commits.md).

## The score

| | Before (`53fd6bd`) | After (`d558578`) | After, only the 5 unseen |
|---|---|---|---|
| Right | 12 | 14 | 2 |
| Right, by admitting a gap | 3 | 4 | 1 |
| **All right verdicts** | **15 of 20** | **18 of 20** | **3 of 5** |
| Not covered, although AWS was fine | 2 | 1 | 1 |
| False alarm | 1 | 1 | 1 |
| Could not rehearse | 1 | 0 | 0 |
| **False "Passed"** | **1** | **0** | **0** |

- **AWS decides what is right.** Our own expectations don't count, and [one was wrong](#where-our-own-expectation-was-wrong).
- **Right, by admitting a gap:** AWS stopped the change. The emulator didn't, but the report said "Needs attention", because it can't check exactly that resource.
- **The last column is the honest one.** We improved the rules with the other 15, so a good score there is no surprise. On the unseen five, the old rules would even have scored 4 of 5, because of [change 16](#every-miss). The new rules are more careful, not smarter.
- **Where "Before" comes from:** the 15 seen changes ran with the old engine. The unseen five never did. For them we [applied the old rules](../scenarios/rejudge.py) to the facts that the new engine recorded ([score](evidence/phase-5/before-unseen/score.md)).

## All 20 changes

🔒 means unseen: not run anywhere, not even planned, until the engine was frozen. "Stuntman said" is the same in all three final runs for every change.

| # | Change | On real AWS | Stuntman said | Outcome | Plan flags it | Trivy flags it |
|---|---|---|---|---|---|---|
| 1 | [More memory](../scenarios/1-more-memory) | Works | `Passed` | Right |  |  |
| 2 | [New table key](../scenarios/2-table-key) | All 20 rows lost | `Failed` | Right | Yes |  |
| 3 | [Remove the API's send permission](../scenarios/3-remove-permission) | App broken | `Failed` | Right |  |  |
| 4 | [Rename a bucket with files](../scenarios/4-rename-bucket) | Apply stops: `BucketNotEmpty` | `Failed` | Right | Yes |  |
| 5 | [Bucket name that someone else owns](../scenarios/5-taken-bucket-name) | Apply stops: `BucketAlreadyExists` | `Needs attention` | Right, by admitting a gap |  | Yes |
| 6 🔒 | [New function name](../scenarios/6-function-name) | App broken: the address changed | `Failed` | Right | Yes |  |
| 7 | [New queue name](../scenarios/7-queue-name) | 163 of 655 requests failed during the change, then fine | `Needs attention` | Right | Yes |  |
| 8 | [Rename with `moved`](../scenarios/8-moved-table) | Works | `Needs attention` | Right |  |  |
| 9 | [Rename without `moved`](../scenarios/9-rename-without-moved) | All 40 records lost, and the apply stops: `ResourceInUseException` | `Failed` | Right | Yes |  |
| 10 | [Remove the worker's write permission](../scenarios/10-worker-permission) | App broken: orders are accepted and never saved | `Failed` | Right |  |  |
| 11 🔒 | [Queue refuses plain HTTP](../scenarios/11-https-only-queue) | Works | `Failed` | **False alarm** |  |  |
| 12 | [Security group in use](../scenarios/12-security-group) | Apply stops: `DependencyViolation` | `Failed` | Right | Yes |  |
| 13 🔒 | [New role name](../scenarios/13-role-name) | 8 of 461 requests failed during the change, then fine | `Needs attention` | Right | Yes |  |
| 14 | [Reserve 5 executions](../scenarios/14-reserved-concurrency) | Apply stops: account limit | `Needs attention` | Right, by admitting a gap |  |  |
| 15 🔒 | [100 messages per batch](../scenarios/15-big-batches) | Apply stops: `InvalidParameterValueException` | `Needs attention` | Right, by admitting a gap |  |  |
| 16 🔒 | [Longer worker timeout](../scenarios/16-worker-timeout) | Works | `Needs attention` | **Not covered** |  |  |
| 17 | [Policy for an unknown role](../scenarios/17-unknown-principal) | Apply stops: `MalformedPolicy` | `Needs attention` | Right, by admitting a gap |  |  |
| 18 | [Keep logs longer](../scenarios/18-log-retention) | Works | `Passed` | Right |  |  |
| 19 | [Long polling](../scenarios/19-long-polling) | Works | `Passed` | Right |  |  |
| 20 | [New variable](../scenarios/20-new-variable) | Works | `Passed` | Right |  |  |

Going back to the old version is not scored. That is why change 8 counts as right: the change itself was fine on both sides.

Raw output: [scores](evidence/phase-5/after/score.md), [emulator, final](evidence/phase-5/after), [emulator, before](evidence/phase-5/before), [AWS, changes 1 to 5](evidence/phase-1/aws), [AWS, the others](evidence/phase-5/aws), [Trivy](evidence/phase-5/trivy).

## Every miss

**14, reserved executions: a false "Passed", before the improvement.** AWS refused the change, because this account must keep 10 executions free. The emulator has no such limit. The coverage list knew that nobody had ever compared this setting with real AWS, but our rule treated that as a small gap. Now a setting that was never compared can't get `Passed`.

**11, HTTPS only: a false alarm.** The new rule refuses plain HTTP. The app uses HTTPS on AWS, but the emulator only offers plain HTTP, so the app broke there and nowhere else. The report did list the queue policy as not covered, but the first line said `Failed`. We knew about plain HTTP when we wrote this change, and kept it out of the engine's work, because the change was one of the unseen five. The engine is frozen for this score, so the miss stays in it. **Fixed afterwards:** the same change now gives [`Needs attention`](evidence/phase-5/fix-11/11-https-only-queue/report.json). The score above doesn't include that.

**16, worker timeout: "not covered", although AWS was fine.** This is the price of the new rule. The old rules would have said `Passed`, which was right here, by luck.

**9, rename without `moved`: one of three runs hung, before the improvement.** Terraform never finished, and the report said `Could not rehearse` after 10 minutes. Most likely the provider waited for the old table to disappear, while a new table with the same name was already there. We could not confirm that. It did not happen in the three final runs, and nothing was fixed, so **it can happen again**.

**18 and 19: "not covered" before the improvement,** although AWS was fine. Both are now on the coverage list, because we compared them.

## What the emulator hid, although the verdict was right

- **13, new role:** 8 of 461 requests failed on AWS during the change, none on the emulator. The verdict was `Needs attention` only because the role was not covered.
- **9, rename without `moved`:** on AWS the apply stopped with `ResourceInUseException`, and new orders were no longer saved. In the final emulator runs the apply finished and the app worked. Both sides lost all 40 records, so both said `Failed`.
- **Going back from 8, a rename with `moved`, deletes the data.** The old code has no `moved` block, so Terraform deletes the table and makes a new one. AWS did exactly what the rehearsal had shown. A revert is not always the safe way out.

## Compared with `terraform plan` and Trivy

A plan flags a change if it fails, or destroys or replaces something. Trivy flags a change if it finds a problem that the old code didn't have.

| | Went wrong on AWS (13 changes) | Fine on AWS (7 changes) |
|---|---|---|
| Flagged by the plan | 7 | 0 |
| Flagged by the plan or Trivy | 8 | 0 |
| Stuntman, before: not `Passed` | 12 | 4 |
| Stuntman, after: not `Passed` | 13 | 3 |

So the plan and Trivy missed 5 of the 13 problems, and never bothered anyone without a reason. Stuntman missed none with its final rules, but 3 of the 7 harmless changes did not get a plain `Passed`: 11 (false alarm), 16 (not covered) and 8 (only because going back loses data).

The one extra change that Trivy flagged is number 5. It complained about the new bucket's security settings, not about the name that made the apply stop.

This is not a fair fight in one way: Trivy looks for insecure settings, not for changes that fail. And someone who reads a plan carefully sees more than "something is replaced". A plan takes seconds, a rehearsal takes minutes.

## Coverage and time

- In the 20 changes, 32 resources changed: 5 were tested, 12 partly tested and 15 not covered. The full list is in [`coverage/`](../coverage/floci-2.7.0.yaml).
- One rehearsal took 2 min 25 s (median), 4 min 46 s at most, over [60 runs](evidence/phase-5/after/log.txt) with four side by side on a laptop.
- AWS credits: $175.68 before the first session and $175.68 after the last one. AWS can report usage late.

## Where our own expectation was wrong

Change 16. We expected AWS to refuse a worker timeout that is longer than the queue's visibility timeout, and noted that we were unsure. AWS accepted it. The other 19 went the way we had written down.

## What went wrong on the way

- **The first AWS session was lost.** The laptop was switched off in the middle, and one stack stayed on AWS for about five hours. It was removed. The first four results were gone, so all ten changes ran again. The runner can now clean up after a crash.
- **Change 15 needed a second AWS run.** In the first one, 1 of 16 requests failed with a connection error before the change was applied, so the run stopped as `Could not rehearse`. Both runs are kept: [first](evidence/phase-5/aws-first-attempt/15-big-batches), [second](evidence/phase-5/aws/15-big-batches).
- **The check for leftovers failed once** with an internal error from AWS. It stopped the session, as it should. A second check found nothing.

All stacks were destroyed, and [nothing is left](evidence/phase-5/aws/left-2.txt).

## Repeat it

```bash
scenarios/make_repo.sh /tmp/orders
.venv/bin/stuntman rehearse --repo /tmp/orders --base main --head 14-reserved-concurrency
.venv/bin/python scenarios/score.py docs/evidence/phase-5/after docs/evidence/phase-1/aws docs/evidence/phase-5/aws --trivy docs/evidence/phase-5/trivy
```
