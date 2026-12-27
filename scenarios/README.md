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

The verdict rules are in [`rehearse.py`](rehearse.py), function `verdict`.
