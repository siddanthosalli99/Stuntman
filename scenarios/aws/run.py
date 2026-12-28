#!/usr/bin/env python3
"""The same rehearsal, by the same engine, but on REAL AWS, to compare with the emulator.

Run one at a time: a new AWS account allows only 10 Lambda executions at once.

Usage: run.py plan <scenario>...              show what each would create (reads, changes nothing)
       run.py --approved <scenario> <folder>  build, change, go back and destroy, on real AWS
       run.py destroy <name in .cache/aws>    remove a stack that a crash left on AWS
"""

import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from stuntman import engine, terraform
from stuntman.emulator import ROOT, Emulator
from stuntman.report import Change
from stuntman.verdict import action_name

CREDENTIALS = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN")
SLOW = ("3-", "7-", "10-", "11-", "13-")  # Permission changes take minutes to spread on AWS.
LEFT = sys.argv[1:2] == ["destroy"]
SUFFIX = sys.argv[2] if LEFT and len(sys.argv) > 2 else secrets.token_hex(4)
TOKEN = secrets.token_hex(16)  # The URL is public on AWS.


def aws(*args: str) -> str:
    return subprocess.run(["aws", *args], text=True, capture_output=True, check=True).stdout.strip()


class RealAws(Emulator):
    """Two containers with internet and our own sign-in, instead of the emulator."""

    def __init__(self) -> None:
        super().__init__()
        # On disk, so a crash can't lose track of real resources. The folder is git-ignored.
        self.work = ROOT / ".cache/aws" / SUFFIX
        if (self.work / "state/terraform.tfstate").exists() != LEFT:
            raise SystemExit(f"{self.work}: expected {'a' if LEFT else 'no'} state there")
        self.work.mkdir(parents=True, mode=0o700, exist_ok=LEFT)
        self.env |= {"WORK_DIR": str(self.work), "HOST_USER": f"{os.getuid()}:{os.getgid()}"}

    def command(self, *args: str) -> list[str]:
        command = super().command(*args)
        at = command.index("-p")
        return [*command[:at], "-f", str(ROOT / "scenarios/aws/compose.yaml"), *command[at:]]

    def start(self) -> None:
        done = self.run("up", "-d", "--wait", "--pull", "never", "probe", "terraform")
        self.started = self.state()
        if done.returncode or len(self.started) != 2:
            raise engine.CouldNotRehearse(f"the containers did not start: {done.stderr.decode()[-500:]}")

    def exec(self, service, *command, env=None, data=None, timeout=300):
        # The sign-in's keys last minutes, so fetch current ones for every step.
        keys = json.loads(aws("configure", "export-credentials", "--format", "process"))
        values = (keys["AccessKeyId"], keys["SecretAccessKey"], keys["SessionToken"])
        self.env |= dict(zip(CREDENTIALS, values, strict=True))
        flags = [part for name in CREDENTIALS for part in ("-e", name)]
        flags += [part for name, value in (env or {}).items() for part in ("-e", f"{name}={value}")]
        return self.run("exec", "-T", *flags, service, *command, data=data, timeout=timeout)

    def check_alive(self) -> None:
        if self.state() != self.started:
            raise engine.CouldNotRehearse("one of our own containers crashed")

    def logs(self) -> str:
        return ""

    def stop(self) -> int:
        """Stop the traffic, empty our buckets, destroy, and only then forget the state."""
        destroyed = not (self.work / "state/terraform.tfstate").exists()
        if not destroyed:
            self.run("restart", "-t", "1", "probe")
            # After a timeout Terraform still runs in there. Let it save its state, or the destroy can't start.
            wait = "for _ in $(seq 120); do pgrep -x terraform >/dev/null || break; sleep 1; done"
            self.exec("terraform", "sh", "-c", f"pkill -INT -x terraform; {wait}")
        for _ in range(3):
            if destroyed:
                break
            try:
                names = json.loads(aws("s3api", "list-buckets", "--query", "Buckets[].Name", "--output", "json"))
                for name in (n for n in names if n.startswith(f"stuntman-orders-{SUFFIX}")):
                    aws("s3", "rm", f"s3://{name}", "--recursive", "--quiet")
                done = self.exec(
                    "terraform", "sh", "-c", "cd /work/src/infra && terraform destroy -no-color -input=false "
                    f"-auto-approve -var-file={terraform.VARIABLES}", env={"TF_DATA_DIR": "/work/data"}, timeout=1200,
                )  # fmt: skip
                destroyed = done.returncode == 0
                print((done.stdout if destroyed else done.stderr).decode()[-300:], file=sys.stderr)
            except Exception as error:  # Never give up on the destroy because of one mistake.
                print(f"destroy: {type(error).__name__}", file=sys.stderr)
        left = super().stop()
        if destroyed:
            shutil.rmtree(self.work)
        else:
            print(f"NOT DESTROYED. The state is in {self.work}", file=sys.stderr)
        return left + (not destroyed)


def use_real_aws(account: str) -> None:
    """Swap the emulator, the account check, the provider settings and the names. The checks stay the same."""
    read = engine.read_config

    def read_config(*args):
        config = read(*args)
        config.variables = {"suffix": SUFFIX, "token": TOKEN}
        config.traffic.headers["x-token"] = TOKEN
        return config

    def no_gaps(found, coverage, noise):
        return Change(address=found["address"], type=found["type"], action=action_name(found["actions"]),
                      attributes=found["attributes"], coverage="Tested", why="this is real AWS")  # fmt: skip

    engine.Emulator, engine.ACCOUNT, engine.read_config, engine.cover = RealAws, account, read_config, no_gaps
    engine.https_only = lambda state, changed: []  # Real AWS has HTTPS, so a broken app is really broken.
    terraform.SETTINGS.clear()
    terraform.SETTINGS.update(allowed_account_ids=[account], default_tags=[{"tags": {"project": "stuntman"}}])


def plan(repo: Path, names: list[str]) -> None:
    target = RealAws()
    try:
        target.start()
        config = engine.read_config(repo, terraform.commit(repo, "main"), engine.FILE)
        with tempfile.TemporaryDirectory() as out:
            tool = terraform.Terraform(target, config, Path(out))
            for name in names:
                tool.load(terraform.Version(repo, terraform.commit(repo, name), config))
                print(f"== {name}")
                for r in tool.plan(name)["resource_changes"]:
                    if r["mode"] == "managed":
                        tag = ((r["change"]["after"] or {}).get("tags_all") or {}).get("project", "cannot be tagged")
                        print(f"{'/'.join(r['change']['actions']):8} {r['address']:42} project={tag}")
    finally:
        target.stop()


def main() -> None:
    if len(sys.argv) < 3 or sys.argv[1] not in ("plan", "--approved", "destroy"):
        sys.exit(__doc__)
    account = aws("sts", "get-caller-identity", "--query", "Account", "--output", "text")
    if LEFT:
        target = RealAws()
        target.start()
        sys.exit(target.stop())
    use_real_aws(account)
    with tempfile.TemporaryDirectory() as folder:
        repo = Path(folder) / "orders"
        subprocess.run([str(ROOT / "scenarios/make_repo.sh"), str(repo)], check=True)
        if sys.argv[1] == "plan":
            plan(repo, sys.argv[2:])
            return
        name, out = sys.argv[2], Path(sys.argv[3]).resolve()
        if name.startswith("5-"):
            # Change 5 only makes sense while somebody else owns the name.
            urllib.request.urlopen("https://noaa-ghcn-pds.s3.amazonaws.com/?max-keys=1", timeout=10)
        engine.SETTLE, engine.FINAL = 240 if name.startswith(SLOW) else 60, 30
        base = f"{name}-base" if (ROOT / "scenarios" / name / "base").is_dir() else "main"
        rehearsal = engine.Rehearsal(repo, base, name, out, lambda step: print(step, file=sys.stderr, flush=True))
        rehearsal.report.emulator = "none: real AWS, ap-south-1"
        report = rehearsal.run()
    for file in out.iterdir():
        file.write_text(file.read_text().replace(account, "<account>").replace(TOKEN, "<token>"))
    print(f"{name}: {report.verdict} | {' | '.join(report.reasons)}")


if __name__ == "__main__":
    main()
