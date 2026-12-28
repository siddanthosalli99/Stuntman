# Stuntman

A rehearsal for Terraform changes: perform the change on a stand-in for AWS, show what happened, and say what could not be checked.

**Status: early.** In [a test with 20 changes](docs/results.md), each also run once on real AWS, the rehearsal gave the right verdict for 18, and for 3 of the 5 changes that it had never seen before. One was a false alarm, and one it could not judge. Before we improved the rules, it said `Passed` for a change that AWS refused. All of that is one small stack, written by the author of the tool. See [PROGRESS.md](PROGRESS.md).

## Add it to your repo

Each pull request gets one comment, updated after every push. [These five](https://github.com/siddanthosalli99/Stuntman/pulls) show what it looks like. There is no release yet, so replace `COMMIT` by the newest commit of this repo.

`.github/workflows/stuntman.yml` rehearses the change. It has no secrets and can't write anything:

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
      - uses: siddanthosalli99/Stuntman@COMMIT
```

`.github/workflows/stuntman-comment.yml` posts the comment. It must be on your main branch first, and it never runs the pull request's code:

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
      - uses: siddanthosalli99/Stuntman/comment@COMMIT
```

Tell it about your code in a `stuntman.yaml` in the top folder, like [this one](stuntman.yaml). The check turns red for `Failed` and `Could not rehearse`. `Needs attention` only gives a warning.

**The comment is advice, not a lock.** Someone who can open a pull request can also change the workflow in it and fake a report. Look at changes in `.github/` yourself.

## Only deploy what was rehearsed

After a merge, the gate compares the real Terraform plan with the rehearsal and blocks the deploy if they differ. [How it works](docs/architecture.md#from-main-to-real-aws), [the workflow](.github/workflows/deploy.yml) and [the AWS setup](infra/aws). This repo uses it for its own [`live`](live) stack. It is not a ready-made Action yet: copy the workflow and adapt it.

## Try it on a laptop

Needs Linux on x86, Docker 28 or later, `make`, `jq` and Python 3.14.

```bash
make install    # Python packages, in .venv
make prepare    # emulator images and the AWS provider (the first run downloads about 1.6 GB)
scenarios/make_repo.sh /tmp/orders    # a small example repo, with one branch per change
.venv/bin/stuntman rehearse --repo /tmp/orders --base main --head 2-table-key    # about 2 minutes
```

This change looks harmless in a pull request, and it deletes every row in the table. The settings are in [`stuntman.yaml`](stuntman.yaml), and [how it works](docs/architecture.md) has the steps and the limits.

`make unit` checks the code in seconds. `make up`, `make test` and `make down` check the emulator and the isolation.

**Only rehearse code you trust.** The emulator ([Floci](https://github.com/floci-io/floci)) needs the Docker socket, which gives it control of the whole machine. The private network stops accidents, not attackers.

MIT licence.
