# How a rehearsal works

```
stuntman rehearse --base main --head my-branch

Git commits --(in memory)--> Terraform container --> Floci (AWS emulator) --> app containers
                             probe container ------> traffic and data checks
                             all on one private Docker network with no way out
```

| Step | What happens | If it goes wrong |
|---|---|---|
| 0 | Start a clean emulator. Check that the network is closed and that the account is the emulator's | `Could not rehearse` |
| 1 | Build the base version, then plan it again. Differences in that second plan are noise | `Could not rehearse` |
| 2 | Put test records in S3, DynamoDB and SQS, and send requests through the app | `Could not rehearse` |
| 3 | Start traffic: 2 requests a second. It must work before anything changes | `Could not rehearse` |
| 4 | Apply the change on top of the base version | A failed apply is a result: `Failed` |
| 5 | Check requests, the content of every test record, and one new request all the way to its data | `Failed` or `Needs attention` |
| 6 and 7 | Go back to the base version and check everything again | `Needs attention` |
| 8 | Choose the verdict, clean up, write the report | |

## On a pull request

```
pull_request: read-only token, no secrets          workflow_run: runs from the main branch, may comment
  rehearse the change --> report.json (artifact) -->  check its format and size --> new report.html
                                                                                --> one comment, updated
```

The first job runs code from the pull request, so it gets nothing worth stealing. The second one may write, so it never runs that code. It treats `report.json` as text from a stranger: it makes the page and the comment again from checked data, and asks GitHub which pull request the run belongs to.

What is compared: the target branch (`HEAD^1`) and the pull request merged into it (`HEAD`), because that is what a merge would deploy.

## From main to real AWS

```
merge --> rehearse again, on main        no access to AWS
      --> make the real plan             role that can only read
      --> gate: same actions? ---no----> blocked, with every reason
      --> approval by a person           with a written reason if the rehearsal wasn't sure
      --> apply exactly that plan        role that exists only for the approved environment
      --> send one order through the app
      --> audit record                   also for everything that was blocked
```

[`deploy.yml`](../.github/workflows/deploy.yml) deploys the [`live`](../live) stack. The gate blocks when:

| Reason | How it is noticed |
|---|---|
| No rehearsal for this commit | The report is missing, damaged or names another commit |
| The rehearsal says `Failed` or `Could not rehearse` | The verdict |
| The real plan does something else than the rehearsed one | Action and address are compared, and for an update also which attributes change. More **or** less is a difference |
| The real plan is missing or not complete | Terraform's own plan output |
| A new S3 bucket name is taken | S3 is asked on real AWS, because the emulator can't know |
| The state changed after the plan | Terraform refuses the old plan |
| The approval has no reason, but needs one | GitHub's review history. The gate sees that there is a reason, not if it is a good one |

- **The gate doesn't use the pull request's report.** A pull request can change its own workflow and fake one.
- **The base is what runs on AWS, not the commit before.** If a merge was blocked, it never got there. GitHub's record of deployments says which commit was the last to succeed.
- **The plan is not a GitHub artifact.** In a public repo anyone can download those, and a plan can hold secrets. It waits in the private bucket for a day. Its checksum goes through GitHub, so another plan can't take its place.
- **Two locks on data.** `prevent_destroy` stops the plan, and the apply role may not delete the table or the bucket even if someone removes that line.
- **The app's roles have a permissions boundary.** CI must create roles for the app. Without a limit it could create one that can do anything.

If an apply fails halfway, the next real plan differs from the rehearsal, and the gate stays closed until a person has repaired it.

## The parts

| File | Job |
|---|---|
| [`engine.py`](../src/stuntman/engine.py) | The steps in order, signals, and the promise to always write a report |
| [`terraform.py`](../src/stuntman/terraform.py) | Reads a version from Git, adds our safety settings, reads plans and state |
| [`emulator.py`](../src/stuntman/emulator.py) | One emulator per rehearsal, the isolation check and the clean-up |
| [`probes/probe.py`](../src/stuntman/probes/probe.py) | Traffic and data checks, run inside the private network |
| [`verdict.py`](../src/stuntman/verdict.py) | The rules, and the lookup in the [coverage list](../coverage) |
| [`report.py`](../src/stuntman/report.py) | The JSON format (`"format": 1`) and the terminal summary |
| [`page.py`](../src/stuntman/page.py) and [`comment.py`](../src/stuntman/comment.py) | The HTML report and the pull request comment |
| [`action.yml`](../action.yml) and [`comment/action.yml`](../comment/action.yml) | The two halves of the GitHub Action |
| [`gate.py`](../src/stuntman/gate.py) | Compares the real plan with the rehearsal |
| [`infra/aws`](../infra/aws) | The two roles, the state bucket, and how to set them up |
| [`config.py`](../src/stuntman/config.py) | `stuntman.yaml` |

## Decisions

- **The report starts as `Could not rehearse`.** It is written before anything runs and replaced only at the very end, after the clean-up. So a killed rehearsal can't leave a `Passed` behind.
- **A guard process cleans up after a kill.** Nobody can catch `SIGKILL`. A second process waits for the first one to disappear and then removes its containers.
- **Your files are not changed.** Terraform override files replace the backend with a local one and add our settings to every AWS provider block in the main folder. Provider blocks inside modules are not changed. The private network still protects those.
- **Data is found through the state, by address, and `moved` blocks are followed.** A renamed resource is not reported as lost data.
- **Only records that we put there are compared.** Records that the app writes or changes on its own don't cause false alarms.
- **An unknown resource type is `Not covered`, and that means `Needs attention`.** The list has only what we compared with real AWS.
- **A rule against plain HTTP is no proof of a broken app.** The emulator only has plain HTTP. If the app breaks and the change touched such a rule, the verdict is `Needs attention`. Lost data or a stopped apply is still `Failed`.
- **Noise needs an exact match.** A difference counts as noise only if the unchanged base shows the same resource, action and values.

- **The Action runs from its own checkout.** The code, the pinned images and the coverage list always belong to the same commit.
- **Providers are downloaded before the rehearsal,** in a container with internet that never runs them. The rehearsal then has them, and no internet.

## Limits today

- Linux and x86 only, run from a checkout of this repo, after `stuntman prepare`.
- Terraform 1.16.1 only. Code that needs a module from the internet gives `Could not rehearse`.
- Other versions of the AWS provider work, but the coverage list was made with 6.75.0.
- Queues that a Lambda function reads, and queues with a dead-letter queue, are not checked for lost messages.
- The app is reached through one URL. Without `traffic` in `stuntman.yaml` the best possible verdict is `Needs attention`.
- The gate compares actions and attribute names, not values. Values differ between the emulator and AWS, for example account IDs.
- The permissions boundary is not rehearsed. If it is too strict, only the check after the deploy notices.
- Seconds in the report are emulator seconds, not AWS seconds.
