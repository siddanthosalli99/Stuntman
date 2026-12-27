# Stuntman

A rehearsal for Terraform changes: perform the change on a stand-in for AWS, show what happened, and say what could not be checked.

**Status: early and unproven.** Only the isolated emulator works so far. Next is a five-change test that decides whether the idea is worth building. See [PROGRESS.md](PROGRESS.md).

## Try the setup

Needs Linux, Docker 28 or later, Terraform 1.16.1, `make`, `jq`, `unzip` and Python 3.

```bash
make up         # start the emulator (the first run downloads about 1.6 GB of images)
make test       # create one bucket, and prove the isolation
make down       # remove everything
```

**Only rehearse code you trust.** The emulator ([Floci](https://github.com/floci-io/floci)) needs the Docker socket, which gives it control of the whole machine. The private network stops accidents, not attackers.

MIT licence.
