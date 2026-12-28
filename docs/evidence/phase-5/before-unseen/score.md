| Change | On AWS | Stuntman said | Outcome | Plan | Trivy |
|---|---|---|---|---|---|
| 6-function-name | Failed | Failed | Right | flagged |  |
| 11-https-only-queue | Passed | Failed | False alarm |  |  |
| 13-role-name | Needs attention | Needs attention | Right | flagged |  |
| 15-big-batches | Failed | Needs attention | Right, by admitting a gap |  |  |
| 16-worker-timeout | Passed | Passed | Right |  |  |

5 changes compared: 3 Right, 1 False alarm, 1 Right, by admitting a gap
Plan and Trivy: went wrong on AWS: 3, went wrong on AWS, flagged by plan: 2, went wrong on AWS, flagged by either: 2, fine on AWS: 2, fine on AWS, flagged by plan: 0, fine on AWS, flagged by either: 0
