#!/usr/bin/env python3
"""Phase 1 rehearsal: build the base, change it under traffic, check, go back, check again.

Usage: rehearse.py <scenario> <output folder>
A plain script on purpose. The real engine comes in Phase 2.
"""
import json
import os
import secrets
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETTLE = 20  # Seconds of traffic after each apply before judging.
FINAL = 8    # The last seconds of that decide whether requests still fail.

# What the emulator can't check, and that could stop an apply, break the app or lose data.
GAPS = {("aws_s3_bucket", "create"): "S3 names are unique across all of AWS. The emulator can't know if another account owns this name"}


class CouldNotRehearse(Exception):
    pass


class Rehearsal:
    services = ("floci", "probe", "terraform")
    provider = ROOT / "tests/smoke/provider.tf"
    pass_env = ()  # Extra environment variables for the containers. Used on real AWS only.

    def __init__(self, scenario, out):
        self.scenario, self.out = scenario, out
        self.id = f"stuntman-{secrets.token_hex(3)}"
        self.token = secrets.token_hex(16)
        self.secrets = [self.token]
        self.env = os.environ | {"STUNTMAN_ID": self.id, "TF_VAR_token": self.token, "TOKEN": self.token}
        self.result = {"scenario": scenario.name, "target": "emulator", "seconds": {}}

    # --- plumbing ---

    def refresh(self):
        """Real AWS needs fresh keys before every step. The emulator doesn't."""

    def clean(self, text):
        for secret in self.secrets:
            text = text.replace(secret, "<hidden>")
        return text

    def exec_flags(self, *names):
        return [flag for name in (*names, *self.pass_env) for flag in ("-e", name)]

    def compose(self, *args, **kwargs):
        return subprocess.run(["docker", "compose", "-p", self.id, "--profile", "tools", *args],
                              cwd=ROOT, env=self.env, text=True, capture_output=True, **kwargs)

    def terraform(self, name, script, timeout=300):
        """Run a script in the Terraform container and keep its output."""
        self.refresh()
        started = time.time()
        done = self.compose("exec", "-T", *self.exec_flags("TF_VAR_token"), "-e", "TF_VAR_suffix=" + self.id[-6:],
                            "terraform", "sh", "-c", script, timeout=timeout)
        self.result["seconds"][name] = round(time.time() - started, 1)
        (self.out / f"{name}.txt").write_text(self.clean(done.stdout + done.stderr))
        return done

    def probe_command(self, command):
        return ["docker", "compose", "-p", self.id, "exec", "-T", *self.exec_flags("APP", "TOKEN"), "probe", "python", "/probe.py", command]

    def probe(self, command):
        # Names come from the resources in the state. After a failed apply, outputs already
        # show the new names, even for resources that were never created.
        state = json.loads(self.compose("exec", "-T", "terraform", "terraform", "show", "-json").stdout)
        found = {r["address"]: r["values"] for r in state["values"]["root_module"]["resources"]}
        name = lambda address, key: found.get(address, {}).get(key, "")
        self.env["APP"] = json.dumps({"url": name("aws_lambda_function_url.api", "function_url"),
                                      "bucket": name("aws_s3_bucket.receipts", "bucket"),
                                      "table": name("aws_dynamodb_table.orders", "name")})
        self.refresh()
        done = subprocess.run(self.probe_command(command), cwd=ROOT, env=self.env, text=True, capture_output=True, timeout=300)
        if done.returncode:
            raise CouldNotRehearse(f"probe {command} crashed: {done.stderr[-500:]}")
        return json.loads(done.stdout)

    # --- the steps ---

    def start(self):
        done = self.compose("up", "-d", "--wait", *self.services)
        if done.returncode:
            raise CouldNotRehearse(f"emulator did not start: {done.stderr[-500:]}")
        # One zip for both versions, so the code never looks changed.
        package = self.out / "app.zip"
        with zipfile.ZipFile(package, "w") as archive:
            archive.write(ROOT / "examples/orders/app.py", "app.py")
        self.copy(package, *sorted((ROOT / "examples/orders").glob("*.tf")), self.provider,
                  ROOT / "tests/smoke/.terraform.lock.hcl")
        package.unlink()

    def copy(self, *files):
        for file in files:
            done = subprocess.run(["docker", "compose", "-p", self.id, "exec", "-T", "terraform", "sh", "-c", f"cat > {file.name}"],
                                  cwd=ROOT, env=self.env, input=file.read_bytes(), capture_output=True)
            if done.returncode:
                raise CouldNotRehearse(f"could not copy {file.name}")

    def build_base(self):
        base = self.terraform("1-base", "terraform init -no-color -input=false -lockfile=readonly && "
                                        "terraform apply -no-color -input=false -auto-approve")
        if base.returncode:
            raise CouldNotRehearse("the base version did not build")
        noise = self.terraform("2-noise", "terraform plan -no-color -input=false -detailed-exitcode")
        if noise.returncode not in (0, 2):
            raise CouldNotRehearse("the noise baseline failed")
        self.result["noise"] = noise.returncode == 2
        seeded = self.probe("seed")
        if not seeded["ok"]:
            raise CouldNotRehearse(f"the base version is not healthy: {seeded}")
        self.before = self.probe("snapshot")
        self.result["seeded"] = len(self.before)
        if len(self.before) != 40:
            raise CouldNotRehearse(f"expected 20 rows and 20 receipts, found {len(self.before)}")

    def requests(self, since, until):
        found = [json.loads(line) for line in (self.out / "traffic.jsonl").read_text().splitlines()]
        found = [r for r in found if since <= r["t"] < until]
        return {"sent": len(found), "failed": sum(r["status"] != 202 for r in found)}

    def check(self, started, applied):
        """Let traffic run on, then look at requests, data and one new order."""
        time.sleep(SETTLE)
        end = time.time()
        time.sleep(1)
        new_order = self.probe("new_order")
        after = self.probe("snapshot")
        return {
            "requests_during": self.requests(started, end - FINAL),
            "requests_at_the_end": self.requests(end - FINAL, end),
            "new_order": new_order,
            "data_lost_or_changed": sorted(k for k, v in self.before.items() if after.get(k) != v),
            "apply_ok": applied.returncode == 0,
        }

    def change(self):
        self.copy(*sorted(self.scenario.glob("*.tf")))
        plan = self.terraform("3-plan", "terraform plan -no-color -input=false -out=change.tfplan")
        if plan.returncode:
            raise CouldNotRehearse("the change could not be planned")
        shown = json.loads(self.compose("exec", "-T", "terraform", "terraform", "show", "-json", "change.tfplan").stdout)
        self.result["plan"] = [{"address": r["address"], "type": r["type"], "actions": r["change"]["actions"]}
                               for r in shown["resource_changes"] if r["change"]["actions"] not in (["no-op"], ["read"])]
        started = time.time()
        applied = self.terraform("4-change", "terraform apply -no-color -input=false change.tfplan")
        self.result["after_change"] = self.check(started, applied)
        self.result["apply_error"] = next((line.strip(" │") for line in self.clean(applied.stderr).splitlines() if "Error:" in line), None)

    def go_back(self):
        names = " ".join(f.name for f in self.scenario.glob("*.tf"))
        started = time.time()
        applied = self.terraform("5-go-back", f"rm {names} && terraform apply -no-color -input=false -auto-approve")
        self.result["after_going_back"] = self.check(started, applied)

    def run(self):
        begun = time.time()
        live = None
        try:
            self.start()
            self.build_base()
            with open(self.out / "traffic.jsonl", "w") as log:
                live = subprocess.Popen(self.probe_command("traffic"), cwd=ROOT, env=self.env, stdout=log, stderr=subprocess.DEVNULL)
            time.sleep(8)
            warm = self.requests(0, time.time() - 1)
            self.result["requests_before"] = warm
            if warm["sent"] < 8 or warm["failed"]:
                raise CouldNotRehearse(f"the base version is not healthy under traffic: {warm}")
            self.change()
            self.go_back()
            if live.poll() is not None:
                raise CouldNotRehearse("the traffic stopped by itself")
            self.result |= verdict(self.result)
        except (CouldNotRehearse, subprocess.TimeoutExpired, ValueError, KeyError) as error:
            self.result |= {"verdict": "Could not rehearse", "reasons": [self.clean(f"{type(error).__name__}: {error}")]}
        finally:
            if live:
                live.terminate()
            logs = self.compose("logs", "--no-color", "floci").stdout
            (self.out / "emulator.log").write_text("\n".join(self.clean(logs).splitlines()[-400:]) + "\n")
            self.clean_up()
        self.result["seconds"]["total"] = round(time.time() - begun, 1)
        (self.out / "result.json").write_text(json.dumps(self.result, indent=2) + "\n")
        return self.result

    def clean_up(self):
        label = f"label=floci_namespace={self.id}"
        self.compose("down", "--volumes", "--timeout", "5", "--remove-orphans")
        for find, remove in ((["ps", "-aq"], ["rm", "-f"]), (["volume", "ls", "-q"], ["volume", "rm"]), (["network", "ls", "-q"], ["network", "rm"])):
            ids = subprocess.run(["docker", *find, "--filter", label], text=True, capture_output=True).stdout.split()
            if ids:
                subprocess.run(["docker", *remove, *ids], capture_output=True)
        left = subprocess.run(["docker", "ps", "-aq", "--filter", f"name={self.id}"], text=True, capture_output=True).stdout.split()
        self.result["containers_left"] = len(left)


def verdict(result):
    """The rules of CLAUDE.md section 4. The worst one wins."""
    after, back = result["after_change"], result["after_going_back"]
    failed, attention = [], []
    if not after["apply_ok"]:
        failed.append("the apply stopped")
    if after["data_lost_or_changed"]:
        failed.append(f"data was lost: {len(after['data_lost_or_changed'])} of {result['seeded']} records")
    if after["requests_at_the_end"]["failed"] or not after["new_order"]["saved"]:
        failed.append("the app is broken after the change")
    elif after["requests_during"]["failed"]:
        attention.append(f"{after['requests_during']['failed']} requests failed during the change")
    if not back["apply_ok"] or back["requests_at_the_end"]["failed"] or not back["new_order"]["saved"]:
        attention.append("going back didn't work")
    gaps = [f"{r['address']}: {GAPS[r['type'], a]}" for r in result["plan"] for a in r["actions"] if (r["type"], a) in GAPS]
    attention += [f"not covered: {gap}" for gap in gaps]
    return {"verdict": "Failed" if failed else "Needs attention" if attention else "Passed", "reasons": failed + attention}


def self_check():
    good = {"apply_ok": True, "data_lost_or_changed": [], "requests_during": {"failed": 0},
            "requests_at_the_end": {"failed": 0}, "new_order": {"saved": True}}
    case = lambda plan=(), back=good, **change: verdict(
        {"plan": list(plan), "seeded": 40, "after_change": good | change, "after_going_back": back})["verdict"]
    bucket = {"address": "b", "type": "aws_s3_bucket", "actions": ["create"]}
    assert case() == "Passed"
    assert case(apply_ok=False) == case(data_lost_or_changed=["row"]) == "Failed"
    assert case(requests_at_the_end={"failed": 1}) == case(new_order={"saved": False}) == "Failed"
    assert case(requests_during={"failed": 1}) == case(back=good | {"apply_ok": False}) == case([bucket]) == "Needs attention"
    assert case([bucket], apply_ok=False) == "Failed"


if __name__ == "__main__":
    self_check()
    folder = Path(sys.argv[2]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    answer = Rehearsal(ROOT / "scenarios" / sys.argv[1], folder).run()
    print(f"{answer['scenario']}: {answer['verdict']} in {answer['seconds']['total']}s {answer['reasons']}")
