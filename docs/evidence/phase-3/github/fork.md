# The rehearsal of a pull request from a fork

https://github.com/siddanthosalli99/Stuntman/pull/7, from siddant-launchpad/Stuntman, 28 December 2026. From GitHub's own log of run 52228870417:

```
GITHUB_TOKEN Permissions
Contents: read
Metadata: read

Secret source: None
```

## The comment

<!-- stuntman -->
### ✓ Stuntman: Passed

Nothing we checked broke. That is not proof that the change is safe on AWS.

| Check | After the change | After going back |
|---|---|---|
| Terraform apply | ✓ Finished | ✓ Finished |
| Requests during the apply and just after | ✓ 0 of 40 failed | ✓ 0 of 40 failed |
| Requests in the last seconds | ✓ 0 of 16 failed | ✓ 0 of 16 failed |
| One new request, up to its data | ✓ Worked | ✓ Worked |
| Test records in aws\_dynamodb\_table.orders | ✓ All 40 kept | ✓ All 40 kept |
| Test records in aws\_s3\_bucket.receipts | ✓ All 40 kept | ✓ All 40 kept |

**Not covered**

- data in aws\_sqs\_queue.orders: a Lambda function takes the messages out

Rehearsed on an emulator, not on AWS. Passed means that nothing we checked broke, not that it is safe.

[Full report](https://github.com/siddanthosalli99/Stuntman/actions/runs/52229278517/artifacts/18023781433) · [Run](https://github.com/siddanthosalli99/Stuntman/actions/runs/52228870417) · commit 9690071

