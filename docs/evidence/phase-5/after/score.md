| Change | On AWS | Stuntman said | Outcome | Plan | Trivy |
|---|---|---|---|---|---|
| 1-more-memory | Passed | Passed | Right |  |  |
| 2-table-key | Failed | Failed | Right | flagged |  |
| 3-remove-permission | Failed | Failed | Right |  |  |
| 4-rename-bucket | Failed | Failed | Right | flagged |  |
| 5-taken-bucket-name | Failed | Needs attention | Right, by admitting a gap |  | AWS-0086, AWS-0087, AWS-0089, AWS-0090, AWS-0091, AWS-0093, AWS-0094, AWS-0132 |
| 6-function-name | Failed | Failed | Right | flagged |  |
| 7-queue-name | Needs attention | Needs attention | Right | flagged |  |
| 8-moved-table | Passed | Needs attention | Right |  |  |
| 9-rename-without-moved | Failed | Failed | Right | flagged |  |
| 10-worker-permission | Failed | Failed | Right |  |  |
| 11-https-only-queue | Passed | Failed | False alarm |  |  |
| 12-security-group | Failed | Failed | Right | flagged |  |
| 13-role-name | Needs attention | Needs attention | Right | flagged |  |
| 14-reserved-concurrency | Failed | Needs attention | Right, by admitting a gap |  |  |
| 15-big-batches | Failed | Needs attention | Right, by admitting a gap |  |  |
| 16-worker-timeout | Passed | Needs attention | Not covered |  |  |
| 17-unknown-principal | Failed | Needs attention | Right, by admitting a gap |  |  |
| 18-log-retention | Passed | Passed | Right |  |  |
| 19-long-polling | Passed | Passed | Right |  |  |
| 20-new-variable | Passed | Passed | Right |  |  |

20 changes compared: 14 Right, 4 Right, by admitting a gap, 1 False alarm, 1 Not covered
Plan and Trivy: fine on AWS: 7, fine on AWS, flagged by plan: 0, fine on AWS, flagged by either: 0, went wrong on AWS: 13, went wrong on AWS, flagged by plan: 7, went wrong on AWS, flagged by either: 8
