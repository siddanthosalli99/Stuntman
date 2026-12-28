# Stuntman

A rehearsal for Terraform changes. `terraform plan` says what Terraform intends to do. Stuntman does it on a stand-in for AWS, sends traffic while it happens, and reports on the pull request what broke. It also says what it could not check.

[![The report of a rehearsal. Verdict: Failed. The apply finished and no request failed, but 40 of 40 test records in the DynamoDB table were lost.](docs/report.png)](https://siddanthosalli99.github.io/Stuntman/)

This change added a sort key to a table. The apply finished, no request failed, and all data was gone. **[Open the full report](https://siddanthosalli99.github.io/Stuntman/)** (a recorded run), or read the comments on [five example pull requests](https://github.com/siddanthosalli99/Stuntman/pulls).

<a href="https://youtu.be/gQKtwWROBYA"><img src="docs/video.png" width="640" alt="Watch the Stuntman video on YouTube"></a>

**[▶ Watch the video](https://youtu.be/gQKtwWROBYA)**: a real rehearsal of a change that applies cleanly and loses all the data, then recorded results: the report on the pull request and the gate to real AWS. No voice, only captions.

## What it does

1. Builds the **current** version of your code on a local AWS emulator, writes test records and starts traffic.
2. Applies the **pull request** on top, like a real deploy.
3. Checks: did the apply finish, did requests fail, is the data still there, do the permissions still work?
4. Goes **back** to the old version and checks everything again.
5. Writes one comment on the pull request.

| Verdict | Meaning |
|---|---|
| `Passed` | Nothing we checked broke. **Not** a proof that it is safe on AWS |
| `Needs attention` | Requests failed only during the change, going back didn't work, or the emulator can't check something important |
| `Failed` | The apply stopped, data was lost, or the app is broken |
| `Could not rehearse` | It says nothing about your change |

Fixed rules decide, not AI. The rehearsal has no AWS account, no secrets and no way to the internet.

## Can you trust it?

I ran 20 changes in the emulator and once on real AWS, and compared:

| | |
|---|---|
| Right verdicts | **18 of 20** |
| Right on the 5 changes it had never seen | **3 of 5** |
| Said `Passed` for a change that AWS refused | 0. Before I improved the rules: **1** |
| Problems that `terraform plan` and Trivy together missed | 5 of 13. Stuntman missed none of the 13 |
| Harmless changes without a plain `Passed` | 3 of 7. The plan and Trivy: 0 of 7 |

This is one small stack, and I wrote both the tool and the changes. So it shows where the tool fails, not a percentage for your code. [All results and every miss](docs/results.md).

## Add it to your repo

You need Terraform code for AWS in a GitHub repo. It is free on public repos.

**1.** `.github/workflows/stuntman.yml` rehearses the change. It has no secrets and can't write anything:

```yaml
name: Stuntman
on: pull_request
permissions: {contents: read}
jobs:
  rehearse:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v7
        with: {fetch-depth: 2, persist-credentials: false}
      - uses: siddanthosalli99/Stuntman@74a70e519e5ab8496cbc56f1a7bea7e4fa293669
```

**2.** `.github/workflows/stuntman-comment.yml` posts the comment. It never runs the pull request's code:

```yaml
name: Stuntman comment
on:
  workflow_run: {workflows: [Stuntman], types: [completed]}
permissions: {actions: read, pull-requests: write}
jobs:
  comment:
    if: github.event.workflow_run.event == 'pull_request' && github.event.workflow_run.conclusion != 'cancelled'
    runs-on: ubuntu-24.04
    steps:
      - uses: siddanthosalli99/Stuntman/comment@74a70e519e5ab8496cbc56f1a7bea7e4fa293669
```

**3.** `stuntman.yaml` in the top folder says how to run and reach your app:

```yaml
terraform: infra                # folder with your Terraform code
variables: {name: rehearsal}    # values for your Terraform variables, never real secrets
packages: {app.zip: app.py}     # zip files to build first, inside that folder
traffic:
  url: aws_lambda_function_url.api.function_url    # the Terraform attribute with the app's address
  method: POST
  headers: {Content-Type: application/json}
  body: '{"id": "{id}"}'        # {id} is new for each request
  expect: 200                   # the status code of a good answer
  saved_in: [aws_dynamodb_table.notes]    # where each id must turn up
```

Leave out what you don't have. Without `traffic`, the app itself is not checked and the best verdict is `Needs attention`. [All settings](src/stuntman/config.py).

**4.** Put these files on your main branch first. The next pull request gets its comment after 3 to 4 minutes, and later pushes update it ([tested in a new repo](https://github.com/siddanthosalli99/stuntman-readme-test/pulls)). The check turns red for `Failed` and `Could not rehearse`. `Needs attention` is only a warning.

**The comment is advice, not a lock.** Someone who can open a pull request can also change the workflow in it and fake a report. Look at changes in `.github/` yourself.

## Only deploy what was rehearsed

After a merge, the gate compares the real Terraform plan with a new rehearsal and blocks the deploy if they differ. Then a person approves, and exactly that plan is applied. It has deployed to real AWS, and blocked [a failed rehearsal](docs/evidence/phase-4/gate/4-failed-rehearsal.txt), [a missing one](docs/evidence/phase-4/gate/2-no-rehearsal.txt), [an empty state file](docs/evidence/phase-4/gate/3-empty-state.txt) and [an old plan](docs/evidence/phase-4/gate/7-old-plan.txt).

It is not a ready-made Action: copy [the workflow](.github/workflows/deploy.yml) and [the AWS setup](infra/aws), and adapt them. [How it works](docs/architecture.md#from-main-to-real-aws).

## Limits

- **An emulator is not AWS.** It doesn't know your account's limits, bucket names that others own, real timing, or how long permissions take to spread. The report lists what it couldn't check.
- **Only a few resource types were compared with real AWS:** S3, SQS, DynamoDB, Lambda, IAM roles, log groups and security groups, and only [some changes](coverage/floci-2.7.0.yaml) to them. Everything else gives `Needs attention`.
- EC2 and ECS are only simulated. Nothing runs on them.
- Terraform 1.16.1 only, Linux on x86 only, and no modules from the internet.
- It builds the current version from code. It can't see changes that someone made by hand in the AWS console.

Other tools do parts of this, and [keepstack](https://github.com/sanlega/keepstack) comes closest. [How they compare](docs/prior-art.md).

## Try it on a laptop

Needs Linux on x86, Docker 28 or later, Git, `make` and Python 3.14.

```bash
git clone https://github.com/siddanthosalli99/Stuntman
cd Stuntman
make install    # Python packages, in .venv
make prepare    # emulator images and the AWS provider (the first run downloads about 1.6 GB)
scenarios/make_repo.sh /tmp/orders    # a small example repo, with one branch per change
.venv/bin/stuntman rehearse --repo /tmp/orders --base main --head 2-table-key    # about 2 minutes
```

It says `FAILED`: the data was lost. For your own repo, first run `stuntman prepare` with the same `--repo`, `--base` and `--head`.

**Only rehearse code you trust.** The emulator ([Floci](https://github.com/floci-io/floci)) needs the Docker socket, which gives it control of the whole machine. The private network stops accidents, not attackers. [Threat model](docs/threat-model.md).

## More

[How a rehearsal works](docs/architecture.md) · [Results](docs/results.md) · [Threat model](docs/threat-model.md) · [What the emulator really does](docs/emulator-check.md) · [Progress](PROGRESS.md) · MIT licence
