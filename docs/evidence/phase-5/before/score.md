| Change | On AWS | Stuntman said | Outcome | Plan | Trivy |
|---|---|---|---|---|---|
| 1-more-memory | Passed | Passed | Right |  |  |
| 2-table-key | Failed | Failed | Right | flagged |  |
| 3-remove-permission | Failed | Failed | Right |  |  |
| 4-rename-bucket | Failed | Failed | Right | flagged |  |
| 5-taken-bucket-name | Failed | Needs attention | Right, by admitting a gap |  | AWS-0086, AWS-0087, AWS-0089, AWS-0090, AWS-0091, AWS-0093, AWS-0094, AWS-0132 |
| 7-queue-name | Needs attention | Needs attention | Right | flagged |  |
| 8-moved-table | Passed | Needs attention | Right |  |  |
| 9-rename-without-moved | Failed | Could not rehearse / Failed | Could not rehearse, differs: Right, Could not rehearse, Right | flagged |  |
| 10-worker-permission | Failed | Failed | Right |  |  |
| 12-security-group | Failed | Failed | Right | flagged |  |
| 14-reserved-concurrency | Failed | Passed | False Passed |  |  |
| 17-unknown-principal | Failed | Needs attention | Right, by admitting a gap |  |  |
| 18-log-retention | Passed | Needs attention | Not covered |  |  |
| 19-long-polling | Passed | Needs attention | Not covered |  |  |
| 20-new-variable | Passed | Passed | Right |  |  |

15 changes compared: 9 Right, 2 Right, by admitting a gap, 2 Not covered, 1 Could not rehearse, 1 False Passed
Plan and Trivy: fine on AWS: 5, fine on AWS, flagged by plan: 0, fine on AWS, flagged by either: 0, went wrong on AWS: 10, went wrong on AWS, flagged by plan: 5, went wrong on AWS, flagged by either: 6
