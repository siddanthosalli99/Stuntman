# https://github.com/siddanthosalli99/Stuntman/pull/1#issuecomment-8138179595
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

[Full report](https://github.com/siddanthosalli99/Stuntman/actions/runs/52218690388/artifacts/18020100399) · [Run](https://github.com/siddanthosalli99/Stuntman/actions/runs/52218278197) · commit ad46a52


# https://github.com/siddanthosalli99/Stuntman/pull/2#issuecomment-8138182842
<!-- stuntman -->
### ✕ Stuntman: Failed

- data was lost: 40 of 40 test records in aws\_dynamodb\_table.orders

| Check | After the change | After going back |
|---|---|---|
| Terraform apply | ✓ Finished | ✓ Finished |
| Requests during the apply and just after | ✓ 0 of 41 failed | ✓ 0 of 40 failed |
| Requests in the last seconds | ✓ 0 of 16 failed | ✓ 0 of 16 failed |
| One new request, up to its data | ✓ Worked | ✓ Worked |
| Test records in aws\_dynamodb\_table.orders | ✕ 40 of 40 lost | ✕ 40 of 40 lost |
| Test records in aws\_s3\_bucket.receipts | ✓ All 40 kept | ✓ All 40 kept |

**Not covered**

- data in aws\_sqs\_queue.orders: a Lambda function takes the messages out

**Partly tested**

- aws\_dynamodb\_table.orders: the emulator's table is ready at once, so an interruption can be hidden
- aws\_iam\_role\_policy.worker: permission changes work at once in the emulator, on real AWS they took minutes

Rehearsed on an emulator, not on AWS. Passed means that nothing we checked broke, not that it is safe.

[Full report](https://github.com/siddanthosalli99/Stuntman/actions/runs/52218709312/artifacts/18018379036) · [Run](https://github.com/siddanthosalli99/Stuntman/actions/runs/52218284516) · commit dd82f91


# https://github.com/siddanthosalli99/Stuntman/pull/3#issuecomment-8138173782
<!-- stuntman -->
### ✕ Stuntman: Failed

- the app is broken after the change

| Check | After the change | After going back |
|---|---|---|
| Terraform apply | ✓ Finished | ✓ Finished |
| Requests during the apply and just after | ✕ 24 of 28 failed | ✕ 4 of 28 failed |
| Requests in the last seconds | ✕ 16 of 16 failed | ✓ 0 of 16 failed |
| One new request, up to its data | ✕ Failed \(answer: 502\) | ✓ Worked |
| Test records in aws\_dynamodb\_table.orders | ✓ All 40 kept | ✓ All 40 kept |
| Test records in aws\_s3\_bucket.receipts | ✓ All 40 kept | ✓ All 40 kept |

**Not covered**

- data in aws\_sqs\_queue.orders: a Lambda function takes the messages out

**Partly tested**

- aws\_iam\_role\_policy.api: permission changes work at once in the emulator, on real AWS they took minutes

Rehearsed on an emulator, not on AWS. Passed means that nothing we checked broke, not that it is safe.

[Full report](https://github.com/siddanthosalli99/Stuntman/actions/runs/52218653738/artifacts/18019726294) · [Run](https://github.com/siddanthosalli99/Stuntman/actions/runs/52218288985) · commit c65dde7


# https://github.com/siddanthosalli99/Stuntman/pull/4#issuecomment-8138179603
<!-- stuntman -->
### ✕ Stuntman: Failed

- the apply stopped: Error: deleting S3 Bucket \(stuntman-orders-rehearsal-receipts\): operation error S3: DeleteBucket, https response error StatusCode: 409, api error BucketNotEmpty: The bucket you tried to delete is not empty
- not covered: aws\_s3\_bucket.receipts: S3 names are unique across all of AWS. The emulator can't know if another account owns the new name

| Check | After the change | After going back |
|---|---|---|
| Terraform apply | ✕ Stopped | ✓ Finished |
| Requests during the apply and just after | ✓ 0 of 30 failed | ✓ 0 of 30 failed |
| Requests in the last seconds | ✓ 0 of 16 failed | ✓ 0 of 16 failed |
| One new request, up to its data | ✓ Worked | ✓ Worked |
| Test records in aws\_dynamodb\_table.orders | ✓ All 40 kept | ✓ All 40 kept |
| Test records in aws\_s3\_bucket.receipts | ✓ All 40 kept | ✓ All 40 kept |

**Not covered**

- aws\_s3\_bucket.receipts: S3 names are unique across all of AWS. The emulator can't know if another account owns the new name
- data in aws\_sqs\_queue.orders: a Lambda function takes the messages out

**Partly tested**

- aws\_iam\_role\_policy.api: permission changes work at once in the emulator, on real AWS they took minutes
- aws\_lambda\_function.api: never compared with real AWS: environment

Rehearsed on an emulator, not on AWS. Passed means that nothing we checked broke, not that it is safe.

[Full report](https://github.com/siddanthosalli99/Stuntman/actions/runs/52218691805/artifacts/18018293597) · [Run](https://github.com/siddanthosalli99/Stuntman/actions/runs/52218293807) · commit 17460ec


# https://github.com/siddanthosalli99/Stuntman/pull/5#issuecomment-8138181299
<!-- stuntman -->
### ! Stuntman: Needs attention

- not covered: aws\_s3\_bucket.taken: S3 names are unique across all of AWS. The emulator can't know if another account owns this name

| Check | After the change | After going back |
|---|---|---|
| Terraform apply | ✓ Finished | ✓ Finished |
| Requests during the apply and just after | ✓ 0 of 29 failed | ✓ 0 of 29 failed |
| Requests in the last seconds | ✓ 0 of 16 failed | ✓ 0 of 16 failed |
| One new request, up to its data | ✓ Worked | ✓ Worked |
| Test records in aws\_dynamodb\_table.orders | ✓ All 40 kept | ✓ All 40 kept |
| Test records in aws\_s3\_bucket.receipts | ✓ All 40 kept | ✓ All 40 kept |

**Not covered**

- aws\_s3\_bucket.taken: S3 names are unique across all of AWS. The emulator can't know if another account owns this name
- data in aws\_sqs\_queue.orders: a Lambda function takes the messages out

Rehearsed on an emulator, not on AWS. Passed means that nothing we checked broke, not that it is safe.

[Full report](https://github.com/siddanthosalli99/Stuntman/actions/runs/52218706065/artifacts/18020105501) · [Run](https://github.com/siddanthosalli99/Stuntman/actions/runs/52218298022) · commit f784a8b


