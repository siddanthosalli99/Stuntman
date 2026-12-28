# Video script: 2 minutes

Record it from real pages, no mock-ups. The rehearsal takes about 3 minutes, so cut the waiting and say so on screen ("shortened").

| Time | On screen | Say |
|---|---|---|
| 0:00 | [Example 2](https://github.com/siddanthosalli99/Stuntman/pull/2), "Files changed" | "This pull request adds a sort key to a DynamoDB table. The app already fits the new key, and it's only a few lines." |
| 0:15 | The word `replaced` in a `terraform plan` | "The plan says the table will be replaced. If you know Terraform, that's a warning. If you're in a hurry, it's one word in a long output." |
| 0:28 | [`stuntman.yaml`](../stuntman.yaml), then the running check | "Stuntman performs the change first. It builds the current version on a local AWS emulator, writes test records, sends traffic, and applies the pull request on top." |
| 0:48 | The comment, first line: `Failed` | "The apply finished. No request failed. And all 40 test records are gone." |
| 1:00 | The [report](https://siddanthosalli99.github.io/Stuntman/): the checks, then the timeline | "Monitoring would have stayed green. Then it goes back to the old version, and the data doesn't come back. So a revert wouldn't have saved us." |
| 1:18 | "Partly tested" and "Not checked" in the report | "It also says what it can't know. The emulator makes a table at once, AWS doesn't." |
| 1:28 | The [blocked deploy](evidence/phase-4/gate/4-failed-rehearsal.txt), its summary page on GitHub | "And if someone merges anyway? This is another change that failed its rehearsal: a removed permission. It was really merged. The gate compared, blocked it, and it never reached AWS." |
| 1:43 | The score table in [results.md](results.md) | "I ran 20 changes here and on real AWS. 18 verdicts were right. On the five it had never seen, 3 of 5. Every miss is published." |
| 1:55 | The repo | "Other tools predict if a change is risky. This one performs it, and says what it couldn't check." |

**Don't say:** "safe", "guaranteed", "the first tool that...", or that the gate blocked the table change. The gate was tested with a removed permission.
