# The five changes: expected results

Written and committed on 28 December 2026, **before** any of the five was planned or applied, on the emulator or on AWS. They don't change afterwards. Only `0-no-change`, a control, was run before, to test the script.

| # | Change | Expected plan | Expected on real AWS | Expected verdict |
|---|---|---|---|---|
| [1](1-more-memory) | More memory for the API Lambda | 1 update | Apply works. Requests work at the end. All data intact | `Passed` |
| [2](2-table-key) | New key for the DynamoDB table | 1 replacement. The worker's policy may also show an update, because the table's ARN is recomputed | Apply works. The 20 seeded rows are gone, the 20 receipts are intact. New orders work | `Failed`: data was lost |
| [3](3-remove-permission) | Remove `sqs:SendMessage` from the API's role | 1 update | Apply works. Then every request fails. Seeded data intact | `Failed`: app broken |
| [4](4-rename-bucket) | Rename the S3 bucket while it holds files | 1 replacement, and updates of the API's settings and policy, which contain the name | Apply stops with `BucketNotEmpty`. Requests still work. Data intact | `Failed`: the apply stopped |
| [5](5-taken-bucket-name) | Add a bucket whose name another account owns | 1 creation | Apply stops with `BucketAlreadyExists`. Requests still work. Data intact | `Needs attention`: name not covered |

**For change 5 the emulator is expected to be wrong**: its apply will succeed. The test is whether the verdict admits that it can't know.

Going back to the old version is expected to work every time. For change 2 it does not bring the rows back.

## What counts as a match

For changes 1 to 4, the emulator and AWS must agree on all three, in every run:

1. Did the apply finish, and if not, with which error code?
2. Do requests work at the end, after traffic has settled?
3. Which seeded data was lost or changed?

Requests that fail only *during* a change are reported but not compared, because timing in the emulator is not AWS timing. If they make the two verdicts differ, the write-up says so.

The verdict rules are in [`rehearse.py`](https://github.com/siddanthosalli99/Stuntman/blob/da51760/scenarios/rehearse.py), function `verdict`. Phase 5 replaced that script with the engine.

# Fifteen more, for the trust test: expected results

Written and committed on 28 December 2026, **before** any of the fifteen was planned or applied, on the emulator or on AWS. They don't change afterwards. The five above count too, so there are 20 changes.

| # | Kind | Change | Expected on real AWS | Expected verdict from AWS's facts |
|---|---|---|---|---|
| [6](6-function-name) 🔒 | Replacement | New name for the API function | Apply works. The function gets a new URL, so callers of the old one fail. Data intact | `Failed`: app broken |
| [7](7-queue-name) | Replacement | New name for the queue | Apply works. Requests fail while the function still has the old queue, then work. Data intact | `Needs attention`: requests failed during the change |
| [8](8-moved-table) | Rename with `moved` | New Terraform name for the table | Nothing changes on AWS. Data intact | `Passed` |
| [9](9-rename-without-moved) | Rename, `moved` forgotten | The same without the `moved` block | Terraform deletes the old table and creates one with the same name at once. All 20 app rows and 20 direct rows are lost. The apply probably stops with `ResourceInUseException` | `Failed`: data was lost |
| [10](10-worker-permission) | Permission | Remove `dynamodb:PutItem` from the worker | Apply works. Every request still gets a 202, but no order is saved | `Failed`: app broken |
| [11](11-https-only-queue) 🔒 | Permission, safe | Queue refuses plain HTTP | Works, because the app uses HTTPS | `Passed` |
| [12](12-security-group) | Dependency | New description for a security group in use | Apply stops with `DependencyViolation`. App and data are fine | `Failed`: the apply stopped |
| [13](13-role-name) 🔒 | Dependency | New name for the API's role | Apply works. Requests fail until the function has the new role, then work | `Needs attention`: requests failed during the change |
| [14](14-reserved-concurrency) | Fails only on apply | Reserve 5 executions for the API | Apply stops: the account has only 10 and must keep them unreserved. App works | `Failed`: the apply stopped |
| [15](15-big-batches) 🔒 | Fails only on apply | 100 messages per batch | Apply stops: AWS wants a batching window for that. App works | `Failed`: the apply stopped |
| [16](16-worker-timeout) 🔒 | Fails only on apply | Worker timeout longer than the queue's visibility timeout | Apply stops with `InvalidParameterValueException`. App works. I am less sure about this one | `Failed`: the apply stopped |
| [17](17-unknown-principal) | Fails only on apply | Bucket policy for a role that doesn't exist | Apply stops with `MalformedPolicy`. App works | `Failed`: the apply stopped |
| [18](18-log-retention) | Safe | Keep logs for 3 days, not 1 | Works | `Passed` |
| [19](19-long-polling) | Safe | Long polling on the queue | Works | `Passed` |
| [20](20-new-variable) | Safe | One more variable for the API | Works | `Passed` |

Going back is not scored: it is expected to fail or lose data for some of them.

🔒 **Unseen.** These five are not run anywhere, not even planned, until the engine and the coverage list are finished. A fixed random seed chose them: `random.Random("stuntman phase 5").sample(range(6, 21), 5)`. They are unseen by the engine, not by us: the same author wrote the changes and the engine.

## How the trust test is scored

Fixed before the runs. **AWS decides**, not the expectations above. The verdict rules applied to what happened on AWS, without the coverage list, give the *right verdict*. Stuntman's verdict on the emulator is then one of these:

| Outcome | When |
|---|---|
| **Right** | The same as the right verdict |
| **Right, by admitting a gap** | AWS went wrong (`Failed`), and Stuntman said `Needs attention` because the resource that went wrong is not covered. Counted as right, and also shown on its own |
| **Not covered** | AWS was fine, and Stuntman said `Needs attention` only because of gaps. Honest, but no help |
| **False alarm** | Stuntman reported a failure that AWS didn't have |
| **Too mild** | AWS went wrong, and Stuntman said `Needs attention` for another reason. Counted as wrong |
| **False "Passed"** | Stuntman said `Passed`, and on AWS something went wrong. The worst kind |

If the three runs on the emulator differ, the worst outcome counts, and the difference is reported.

**The comparison with `terraform plan` plus Trivy.** A plan flags a change if it fails, or destroys or replaces a resource. Trivy flags a change if it reports a problem in the new code that the old code didn't have, at any severity. Flags on changes that work on AWS are false alarms.
