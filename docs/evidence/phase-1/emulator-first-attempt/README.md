# First attempt, replaced

All 15 verdicts were right, but change 4 also reported "data was lost: 20 of 40 records". That was a bug in our check, not in the emulator. After a failed apply, Terraform's outputs already show the new bucket name, although that bucket was never created. The check looked there and found nothing. The files were safe in the old bucket.

The check now takes names from the resources in the state. All 15 runs were repeated. Kept here: every `result.json`, and all files of one run of change 4.
