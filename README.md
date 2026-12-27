# Stuntman

A rehearsal for Terraform changes: perform the change on a stand-in for AWS, show what happened, and say what could not be checked.

**Status: early and unproven.** In a first test, the rehearsal matched real AWS for four of five Terraform changes. For the fifth it said that it could not know, which was right. That is one small stack and one AWS run per change. See [the test](docs/five-change-test.md). See [PROGRESS.md](PROGRESS.md).

## Try it

Needs Linux on x86, Docker 28 or later, Terraform 1.16.1, `make`, `jq`, `unzip` and Python 3.14.

```bash
make install    # Python packages, in .venv
make prepare    # emulator images and the AWS provider (the first run downloads about 1.6 GB)
scenarios/make_repo.sh /tmp/orders    # a small example repo, with one branch per change
.venv/bin/stuntman rehearse --repo /tmp/orders --base main --head 2-table-key    # about 2 minutes
```

This change looks harmless in a pull request, and it deletes every row in the table. The settings are in [`stuntman.yaml`](examples/orders/stuntman.yaml), and [how it works](docs/architecture.md) has the steps and the limits.

`make unit` checks the code in seconds. `make up`, `make test` and `make down` check the emulator and the isolation.

**Only rehearse code you trust.** The emulator ([Floci](https://github.com/floci-io/floci)) needs the Docker socket, which gives it control of the whole machine. The private network stops accidents, not attackers.

MIT licence.
