# Stuntman

A rehearsal for Terraform changes: perform the change on a stand-in for AWS, show what happened, and say what could not be checked.

**Status: early and unproven.** In a first test, the rehearsal matched real AWS for four of five Terraform changes. For the fifth it said that it could not know, which was right. That is one small stack and one AWS run per change. See [the test](docs/five-change-test.md). See [PROGRESS.md](PROGRESS.md).

## Try the setup

Needs Linux, Docker 28 or later, Terraform 1.16.1, `make`, `jq`, `unzip` and Python 3.

```bash
make up         # start the emulator (the first run downloads about 1.6 GB of images)
make test       # create one bucket, prove the isolation, and check the emulator
make down       # remove everything

python3 scenarios/rehearse.py 3-remove-permission /tmp/rehearsal   # rehearse one change (about 2 minutes)
```

**Only rehearse code you trust.** The emulator ([Floci](https://github.com/floci-io/floci)) needs the Docker socket, which gives it control of the whole machine. The private network stops accidents, not attackers.

MIT licence.
