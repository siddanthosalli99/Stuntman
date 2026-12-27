# The five-change test

**Result: the emulator matched real AWS for changes 1 to 4. For change 5 it was wrong, as expected, and the verdict said so.** Both sides ran on 28 December 2026.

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

Going back worked in all 15 runs, but it did not bring the rows of change 2 back. The unchanged stack showed no plan noise. The control without a change [passed](evidence/phase-1/control-2/result.json).

**Time:** 1 min 57 s to 2 min 11 s for one rehearsal (median 1 min 58 s), with three running side by side on the laptop. The limit is 10 minutes.

Raw output of every run: [evidence/phase-1/emulator](evidence/phase-1/emulator).

## Real AWS, one run per change

One session on 28 December 2026 in `ap-south-1`, one change after another, each on a newly built stack. "Requests at the end" are the last 30 seconds, after settling for 60 seconds (240 seconds for change 3).

| # | Change | Apply | Requests during | Requests at the end | Seeded data | Matches the emulator? |
|---|---|---|---|---|---|---|
| 1 | More Lambda memory | Finished | 0 of 77 failed | 0 of 60 failed | Intact | **Yes** |
| 2 | New table key | Finished | 0 of 101 failed | 0 of 59 failed | **20 of 20 rows lost**, receipts intact | **Yes** |
| 3 | Remove `sqs:SendMessage` | Finished | 386 of 427 failed | **60 of 60 failed** | Intact | **Yes** |
| 4 | Rename a bucket that holds files | **Stopped**, `BucketNotEmpty` | 0 of 65 failed | 0 of 60 failed | Intact | **Yes** |
| 5 | Bucket name owned by another account | **Stopped**, `BucketAlreadyExists` | 0 of 66 failed | 0 of 60 failed | Intact | **No, as expected.** The emulator accepted the name, and the verdict said that it can't know |

"Matches" means the three points that were [fixed before the runs](../scenarios/README.md#what-counts-as-a-match): how the apply ended, whether requests work at the end, and which data was lost.

**One expectation was wrong.** Going back was expected to work every time. After change 3 on AWS, 1 of the last 60 requests still failed, about 4 minutes after the permission was restored, so our rule says "going back didn't work". The emulator showed no such failure. Most likely the restored permission had not reached every part of AWS yet. The verdict is `Failed` on both sides anyway, and we did not change the rule.

All five stacks were destroyed, and [nothing is left](evidence/phase-1/aws/left.txt). Raw output: [evidence/phase-1/aws](evidence/phase-1/aws).

## Against the decision table

The rules were written before the test.

| Rule for "Go" | Result |
|---|---|
| Changes 1 to 4 match AWS in all three emulator runs | Met |
| Change 5 gives `Needs attention`, with the name marked as not covered | Met, in all three emulator runs |
| A rehearsal takes under 10 minutes | Met: 2 min 11 s at most |

The result meets the "Go" row. Whether to continue is a separate decision, recorded in [PROGRESS.md](../PROGRESS.md).

## What went wrong on the way

**The first 15 runs had a false alarm.** The verdicts were right, but change 4 also reported lost data. Nothing was lost: our check looked in the new bucket, which was never created. We fixed the check, left the verdict rules alone, and repeated all 15 runs. [The first results are kept](evidence/phase-1/emulator-first-attempt/README.md).

**The first AWS attempt stopped before any change.** The app answered with errors, so the script said `Could not rehearse` and destroyed everything. Our traffic script had labelled its JSON as form data. AWS encodes such a body before it reaches the function, and the emulator doesn't. The script now sends the right label, and all emulator runs above were made with it. [The attempt is kept](evidence/phase-1/aws-first-attempt/README.md).

## Limits
- Five changes on one small stack say little about other services. Phase 5 tests 20.
- AWS ran only once per change.
- In the emulator, permission changes work at once. On AWS they took minutes to spread, in both directions, so the emulator can't show how long an interruption lasts.
- A table is ready at once in the emulator, so an interruption during change 2 could be hidden.
