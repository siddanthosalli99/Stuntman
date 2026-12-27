# The five-change test

**Status: half done.** The emulator side ran on 28 December 2026. Real AWS has not run yet, so there is no go or no-go decision, and nothing here shows that the emulator matches AWS.

The [expected results](../scenarios/README.md) were committed in `442027d`, before any of the five changes was planned or applied.

## Emulator, three runs per change

Each run used its own clean emulator. "Requests at the end" are the last 8 seconds, after traffic had settled for 20 seconds.

| # | Change | Apply | Requests during | Requests at the end | Seeded data | Verdict, all 3 runs | As expected? |
|---|---|---|---|---|---|---|---|
| 1 | More Lambda memory | Finished | 0 failed | 0 failed | Intact | `Passed` | Yes |
| 2 | New table key | Finished | 0 failed | 0 failed | **20 of 20 rows lost**, receipts intact | `Failed`: data was lost | Yes |
| 3 | Remove `sqs:SendMessage` | Finished | Failed from the change on | **All failed** | Intact | `Failed`: app broken | Yes |
| 4 | Rename a bucket that holds files | **Stopped**, `BucketNotEmpty` | 0 failed | 0 failed | Intact | `Failed`: the apply stopped | Yes |
| 5 | Bucket name owned by another account | Finished, **which is wrong** | 0 failed | 0 failed | Intact | `Needs attention`: name not covered | Yes |

Going back worked in all 15 runs, but it did not bring the rows of change 2 back. The unchanged stack showed no plan noise. The control without a change [passed](evidence/phase-1/control/result.json).

**Time:** 1 min 57 s to 2 min 12 s for one rehearsal, with three running side by side on the laptop. The limit is 10 minutes.

Raw output of every run: [evidence/phase-1/emulator](evidence/phase-1/emulator).

## Real AWS

Not run yet.

| # | Expected on AWS | AWS result | Matches the emulator? |
|---|---|---|---|
| 1 | Works | Not run | Not known |
| 2 | Rows lost | Not run | Not known |
| 3 | Requests fail | Not run | Not known |
| 4 | `BucketNotEmpty` | Not run | Not known |
| 5 | `BucketAlreadyExists` | Not run | Expected to differ |

## What went wrong on the way

**The first 15 runs had a false alarm.** The verdicts were right, but change 4 also reported lost data. Nothing was lost: our check looked in the new bucket, which was never created. We fixed the check, left the verdict rules alone, and repeated all 15 runs. [The first results are kept](evidence/phase-1/emulator-first-attempt/README.md).

## Limits
- Five changes on one small stack say little about other services.
- In the emulator, permission changes work at once. On AWS they take time to spread.
- A table is ready at once in the emulator, so an interruption during change 2 could be hidden.
