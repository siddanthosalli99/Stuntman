# The README, tried in a new repo

https://github.com/siddanthosalli99/stuntman-readme-test, 29 December 2026 (Indian time). A different small app, with the workflows and stuntman.yaml copied out of the README by a script. The expected verdicts were in the pull requests before the runs.

The repo was made private later the same day, so its links below no longer open for visitors. The comments are copied here in full.

---

## Give the API more memory
https://github.com/siddanthosalli99/stuntman-readme-test/pull/1

Expected, written before the run: `Passed`.

<!-- stuntman -->
### ✓ Stuntman: Passed

Nothing we checked broke. That is not proof that the change is safe on AWS.

| Check | After the change | After going back |
|---|---|---|
| Terraform apply | ✓ Finished | ✓ Finished |
| Requests during the apply and just after | ✓ 0 of 45 failed | ✓ 0 of 41 failed |
| Requests in the last seconds | ✓ 0 of 16 failed | ✓ 0 of 16 failed |
| One new request, up to its data | ✓ Worked | ✓ Worked |
| Test records in aws\_dynamodb\_table.notes | ✓ All 40 kept | ✓ All 40 kept |

Rehearsed on an emulator, not on AWS. Passed means that nothing we checked broke, not that it is safe.

[Full report](https://github.com/siddanthosalli99/stuntman-readme-test/actions/runs/52359774030/artifacts/18075029860) · [Run](https://github.com/siddanthosalli99/stuntman-readme-test/actions/runs/52359251078) · commit 5a7e4ea


---

## Sort the notes by day
https://github.com/siddanthosalli99/stuntman-readme-test/pull/2

Expected, written before the run: `Failed`, because the table is replaced and its data is lost.

<!-- stuntman -->
### ✕ Stuntman: Failed

- data was lost: 40 of 40 test records in aws\_dynamodb\_table.notes

| Check | After the change | After going back |
|---|---|---|
| Terraform apply | ✓ Finished | ✓ Finished |
| Requests during the apply and just after | ✓ 0 of 46 failed | ✓ 0 of 41 failed |
| Requests in the last seconds | ✓ 0 of 16 failed | ✓ 0 of 16 failed |
| One new request, up to its data | ✓ Worked | ✓ Worked |
| Test records in aws\_dynamodb\_table.notes | ✕ 40 of 40 lost | ✕ 40 of 40 lost |

**Partly tested**

- aws\_dynamodb\_table.notes: the emulator's table is ready at once, so an interruption can be hidden
- aws\_iam\_role\_policy.api: permission changes work at once in the emulator, on real AWS they took minutes

Rehearsed on an emulator, not on AWS. Passed means that nothing we checked broke, not that it is safe.

[Full report](https://github.com/siddanthosalli99/stuntman-readme-test/actions/runs/52359794465/artifacts/18076598440) · [Run](https://github.com/siddanthosalli99/stuntman-readme-test/actions/runs/52359256132) · commit c44774d

