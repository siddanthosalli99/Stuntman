#!/usr/bin/env python3
"""The same rehearsal steps, but on REAL AWS, to compare with the emulator.

Run one at a time: a new AWS account allows only 10 Lambda executions at once.

Usage: run.py                                  plan the base version only (reads, changes nothing)
       run.py --approved <scenario> <folder>   build, change, go back and destroy, on real AWS
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rehearse

ROOT = rehearse.ROOT
CREDENTIALS = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN")
rehearse.FINAL = 30


def aws(*args):
    return subprocess.run(["aws", *args], text=True, capture_output=True, check=True).stdout.strip()


class OnAws(rehearse.Rehearsal):
    services = ("probe", "terraform")
    provider = ROOT / "scenarios/aws/provider.tf"
    pass_env = (*CREDENTIALS, "TF_VAR_account_id")

    def __init__(self, scenario, out):
        super().__init__(scenario, out)
        self.result["target"] = "aws"
        self.work = ROOT / ".cache/aws" / self.id  # Holds the real state until everything is destroyed.
        self.work.mkdir(parents=True, mode=0o700)
        account = aws("sts", "get-caller-identity", "--query", "Account", "--output", "text")
        self.secrets.append(account)
        self.env |= {"TF_VAR_account_id": account, "WORK_DIR": str(self.work), "HOST_USER": f"{os.getuid()}:{os.getgid()}",
                     "COMPOSE_FILE": f"{ROOT}/compose.yaml:{ROOT}/scenarios/aws/compose.yaml"}

    def refresh(self):
        # The sign-in's keys last minutes, so fetch current ones for every step.
        keys = json.loads(aws("configure", "export-credentials", "--format", "process"))
        self.env |= dict(zip(CREDENTIALS, (keys["AccessKeyId"], keys["SecretAccessKey"], keys["SessionToken"])))

    def clean_up(self):
        """Stop the traffic, empty our bucket, destroy, and only then forget the state."""
        self.compose("restart", "-t", "1", "probe")
        for attempt in range(3):
            if (self.work / "terraform.tfstate").exists():
                try:
                    self.probe("empty_bucket")
                except Exception as error:  # Never skip the destroy because of this.
                    print(f"emptying the bucket: {type(error).__name__}", file=sys.stderr)
            names = " ".join(f.name for f in self.scenario.glob("*.tf"))
            destroyed = self.terraform("6-destroy", f"rm -f {names}; terraform destroy -no-color -input=false -auto-approve", timeout=900)
            if destroyed.returncode == 0:
                break
            time.sleep(10)
        self.result["destroyed"] = destroyed.returncode == 0
        self.compose("down", "--timeout", "5")
        if self.result["destroyed"]:
            subprocess.run(["rm", "-rf", str(self.work)])
        else:
            print(f"NOT DESTROYED. The state is in {self.work}", file=sys.stderr)


def plan_only():
    run = OnAws(ROOT / "scenarios/0-no-change", ROOT / ".cache/aws-plan")
    try:
        run.start()
        done = run.terraform("plan", "terraform init -no-color -input=false -lockfile=readonly && terraform plan -no-color -input=false -out=base.tfplan")
        shown = json.loads(run.compose("exec", "-T", "terraform", "terraform", "show", "-json", "base.tfplan").stdout)
        for r in shown["resource_changes"]:
            after = r["change"]["after"]
            print(f"{'/'.join(r['change']['actions']):8} {r['address']:40} tags: {(after.get('tags_all') or {}).get('project', 'cannot be tagged')}")
        return done.returncode
    finally:
        run.compose("down", "--timeout", "5")
        subprocess.run(["rm", "-rf", str(run.work)])


if __name__ == "__main__":
    if len(sys.argv) == 1:
        (ROOT / ".cache/aws-plan").mkdir(parents=True, exist_ok=True)
        sys.exit(plan_only())
    if sys.argv[1] != "--approved":
        sys.exit(__doc__)
    scenario, folder = ROOT / "scenarios" / sys.argv[2], Path(sys.argv[3]).resolve()
    if scenario.name.startswith("5-"):
        # Change 5 only makes sense while somebody else owns the name.
        urllib.request.urlopen("https://noaa-ghcn-pds.s3.amazonaws.com/?max-keys=1", timeout=10)
    # Permission changes take time to spread on AWS.
    rehearse.SETTLE = 240 if scenario.name.startswith("3-") else 60
    folder.mkdir(parents=True, exist_ok=True)
    answer = OnAws(scenario, folder).run()
    print(f"{answer['scenario']}: {answer['verdict']} in {answer['seconds']['total']}s {answer['reasons']} destroyed: {answer['destroyed']}")
