# Does the emulator behave as we expect?

Floci 2.7.0, pinned by digest, checked on 28 December 2026 with `make emulator`. This is step A of Phase 1. It checks the emulator, not the five changes.

| Area | Observed | What it means for us |
|---|---|---|
| Role limited to one exact SQS queue ARN | Allowed on that queue. Refused on another queue, for another action, and with no policy | The biggest risk to change 3 is gone |
| Lambda permissions | The function runs as its own role and is refused when the policy is removed, even while warm | Permission changes can be rehearsed |
| `test` key | Skips all permission checks | Only Terraform may use it |
| SQS queue policy with a Deny | Enforced | Covered |
| API Gateway resource policy with a Deny | Enforced (REST API) | Not used by our stack |
| Deleting a security group in use | Refused with `DependencyViolation` | No longer a gap |
| Security groups as a firewall | **Not enforced**: a task whose group allows nothing in was reachable | Not covered |
| S3 name owned by another AWS account | **Accepted** | Never covered. This is change 5 |
| Time until a DynamoDB table is ready | At once | Emulator seconds are not AWS seconds |
| Second plan after an apply | No false changes, for one S3 bucket only | Still needs a noise baseline for each stack |
| Function URL body sent as form data | Passed on as plain text. **AWS base64-encodes it** ([found on AWS](evidence/phase-1/aws-first-attempt/README.md)) | An app can work here and fail on AWS |
| Permission changes | Work at once. **On AWS they took minutes** ([test](five-change-test.md)) | The length of an interruption is not covered |
| Lambda and RDS | Real containers. PostgreSQL answers on its port | Good for real traffic |
| EC2 and ECS | Real containers, but **they can reach the internet and AWS** | Switched to mock mode, so not covered |

Raw output: [checks](evidence/phase-1/step-a/checks.txt), [real EC2 and ECS](evidence/phase-1/step-a/real-ec2-ecs.txt), [the open network](evidence/phase-1/step-a/vpc-hole.txt).

## The hole we found

Floci puts EC2 instances and `awsvpc` ECS tasks on a second Docker network, one per VPC. That network has a way out, and the emulator joins it too. So one EC2 instance was enough to give the emulator internet access, although our own network was closed. Phase 0 missed this because it tested only Terraform, the emulator and a Lambda function without a VPC.

- **Fix:** EC2 and ECS run in mock mode. Their API answers, but no container and no extra network is created.
- **Cost:** what runs on EC2 or ECS can't be rehearsed.
- **Guard:** the isolation test now creates a VPC, an EC2 instance and a Lambda function in the VPC, and checks that no extra network exists. [It passes](evidence/phase-1/step-a/isolation.txt), and [it fails when the hole is reopened](evidence/phase-1/step-a/isolation-sabotage.txt).
