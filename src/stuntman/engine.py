"""The eight steps of a rehearsal."""

import contextlib
import json
import os
import signal
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from types import FrameType
from typing import IO, Any

from .config import FILE
from .emulator import ACCOUNT, Emulator, image
from .errors import CouldNotRehearse
from .page import page
from .report import Check, NewRequest, Report, Requests
from .terraform import Terraform, Version, changes, commit, https_only, moves, read_config
from .verdict import PROVIDER, cover, decide, load_coverage

SETTLE = 20  # Seconds of traffic after each apply before judging.
FINAL = 8  # The last seconds of that decide whether requests still fail.
ANSWER = 3  # Seconds that a request gets before we count it as failed.
STORES = {
    "aws_dynamodb_table": ("dynamodb", "name"),
    "aws_s3_bucket": ("s3", "bucket"),
    "aws_sqs_queue": ("sqs", "url"),
}


class Interrupted(Exception):
    pass


class Rehearsal:
    def __init__(
        self, repo: Path, base: str, head: str, out: Path, say: Callable[[str], None], settings: str = FILE
    ) -> None:
        self.repo, self.refs, self.out, self.say, self.settings = repo, (base, head), out, say, settings
        self.report = Report(emulator=image())
        self.emulator: Emulator | None = None
        self.live: subprocess.Popen[bytes] | None = None
        self.log: IO[bytes] | None = None
        self.stores: dict[str, dict[str, Any]] = {}
        self.readable: list[str] = []  # The stores whose content we can compare.
        self.url = ""
        self.before: dict[str, dict[str, str]] = {}
        self.current: tuple[str, float] | None = None
        self.began = time.time()
        self.judged = 0.0  # The last request that a check looked at was sent before this.
        self.cleaning = False
        self.interrupted = False

    # --- run and clean up ---

    def run(self) -> Report:
        """Always writes a report and always cleans up. A crash of any kind is "Could not rehearse"."""
        self.prepare_folder()
        signals = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
        old = {s: signal.signal(s, self.on_signal) for s in signals}
        verdict = Report.model_validate(self.report.model_dump())  # Used if anything below goes wrong.
        try:
            self.steps()
            self.step("8 report")
            decide(self.report)
            verdict = self.report
        except CouldNotRehearse as error:
            verdict = self.give_up(str(error))
        except Interrupted:
            verdict = self.give_up("interrupted")
        except Exception as error:
            verdict = self.give_up(f"Stuntman crashed: {type(error).__name__}: {error}")
        finally:
            self.cleaning = True
            left = self.clean_up()
            self.stop_clock()
        if self.interrupted:
            verdict = self.give_up("interrupted")
        if left:
            verdict = self.give_up(f"{left} containers, volumes or networks could not be removed")
        self.report = verdict
        self.write()
        for number, handler in old.items():
            signal.signal(number, handler)
        return self.report

    def on_signal(self, number: int, frame: FrameType | None) -> None:
        self.interrupted = True
        if not self.cleaning:
            raise Interrupted

    def give_up(self, reason: str) -> Report:
        return self.report.model_copy(update={"verdict": "Could not rehearse", "reasons": [reason]})

    def prepare_folder(self) -> None:
        """Old results go first, and an unfinished report is there from the start."""
        self.out.mkdir(parents=True, exist_ok=True, mode=0o700)
        for name in ("base", "noise", "change", "go-back"):
            (self.out / f"{name}.txt").unlink(missing_ok=True)
        for name in ("traffic.jsonl", "emulator.log"):
            (self.out / name).unlink(missing_ok=True)
        (self.out / ".gitignore").write_text("*\n")  # Terraform output can contain secrets.
        self.write()

    def write(self) -> None:
        part = self.out / "report.json.part"
        part.write_text(self.report.model_dump_json(indent=2) + "\n")
        os.replace(part, self.out / "report.json")
        (self.out / "report.html").write_text(page(self.report))

    def clean_up(self) -> int:
        if self.live:
            self.live.kill()
            self.live.wait()
        if self.log:
            self.log.close()
        if not self.emulator:
            return 0
        with contextlib.suppress(CouldNotRehearse, OSError):  # The log is a help, and the clean-up matters more.
            (self.out / "emulator.log").write_text(self.emulator.logs())
        return self.emulator.stop()

    def step(self, name: str) -> None:
        if self.emulator and self.emulator.started:
            self.emulator.check_alive()
        self.stop_clock()
        self.current = (name, time.monotonic())
        self.say(name)

    def stop_clock(self) -> None:
        if self.current:
            name, begun = self.current
            self.report.seconds_in_the_emulator[name] = round(time.monotonic() - begun, 1)

    # --- the steps ---

    def steps(self) -> None:
        self.step("0 start a clean emulator")
        coverage = load_coverage()
        base, head = (commit(self.repo, ref) for ref in self.refs)
        self.report.base, self.report.head = base, head
        self.config = read_config(self.repo, head, self.settings)
        old, new = Version(self.repo, base, self.config), Version(self.repo, head, self.config)
        if not new.code:
            raise CouldNotRehearse(f"there is no Terraform code in {self.config.terraform} at {self.refs[1]}")
        self.emulator = Emulator()
        self.emulator.start()
        self.terraform = Terraform(self.emulator, self.config, self.out)
        if self.probe("account") != ACCOUNT:
            raise CouldNotRehearse("the account is not the emulator's, so nothing was applied")

        self.report.first_deploy = not old.code
        if self.report.first_deploy:
            self.first_deploy(new, coverage)
            return

        self.step("1 build the base version")
        self.terraform.load(old)
        self.terraform.plan("base")
        if problems := self.terraform.apply("base")[0]:
            raise CouldNotRehearse(f"the base version did not build: {'; '.join(problems)}")
        noise = changes(self.terraform.plan("noise"))
        self.report.noise = [f"{c['address']}: {', '.join(c['attributes'])}" for c in noise]

        self.step("2 seed data")
        self.seed()
        self.step("3 start traffic")
        self.start_traffic()

        self.step("4 apply the change")
        self.terraform.load(new)
        plan = self.terraform.plan("change")
        self.report.changes = [cover(c, coverage, {n["fingerprint"] for n in noise}) for c in changes(plan)]
        started = time.time()
        problems = self.apply("change")
        self.find_https_only()
        self.step("5 check")
        self.report.after_change = self.check(started, problems, moves(plan))

        self.step("6 go back")
        self.terraform.load(old)
        self.terraform.plan("go-back")
        started = time.time()
        problems = self.apply("go-back")
        self.step("7 check again")
        self.report.after_going_back = self.check(started, problems, {})
        if self.live:
            self.report.traffic = [(round(at - self.began, 1), ok) for at, ok in self.answers() if at < self.judged]

    def first_deploy(self, new: Version, coverage: dict[str, Any]) -> None:
        """Nothing to compare with and nothing to go back to: does it build, and does it work?"""
        self.step("4 apply the first version")
        self.terraform.load(new)
        self.report.changes = [cover(c, coverage, set()) for c in changes(self.terraform.plan("change"))]
        problems = self.apply("change")
        self.find_https_only()
        self.report.not_checked.append("data and going back: there is no older version")
        self.step("5 check")
        check = Check(apply_errors=problems)
        if self.config.traffic:
            self.look_at(self.terraform.state(), {})
            check.new_request = NewRequest(**self.probe("new_request"))
        self.report.after_change = check

    def apply(self, name: str) -> list[str]:
        gap = f"AWS provider {self.terraform.provider}: we compared only {PROVIDER} with real AWS"
        if self.terraform.provider != PROVIDER and gap not in self.report.not_checked:
            self.report.not_checked.append(gap)
        problems, steps = self.terraform.apply(name, self.began)
        self.report.apply_steps += steps
        return problems

    def find_https_only(self) -> None:
        changed = [c.address for c in self.report.changes if not c.noise]
        self.report.https_only = https_only(self.terraform.state(), changed)

    # --- data and traffic ---

    def probe(self, command: str) -> Any:
        assert self.emulator
        done = self.emulator.exec("probe", "python", "/probes/probe.py", command, env=self.job())
        self.emulator.check_alive()
        if done.returncode:
            lines = done.stderr.decode(errors="replace").strip().splitlines() or ["no output"]
            raise CouldNotRehearse(f"the {command} check crashed: {lines[-1]}")
        return json.loads(done.stdout)

    def job(self) -> dict[str, str]:
        traffic = self.config.traffic
        return {"JOB": json.dumps({
            "traffic": traffic.model_dump() if traffic else None,
            "url": self.url,
            "stores": self.stores,
            "saved_in": traffic.saved_in if traffic else [],
            "seed_requests": self.config.seed.requests,
            "readable": self.readable,
                    "put_directly": self.readable if self.config.seed.direct else [],
        })}  # fmt: skip

    def look_at(self, state: dict[str, dict[str, Any]], moved: dict[str, str]) -> None:
        """Find the app's URL and the data stores. A store that left the state keeps its old name:
        if it was destroyed its data is gone, and if Terraform only forgot it the data is still there."""
        for address in self.stores or [a for a, r in state.items() if r["type"] in STORES]:
            if found := state.get(moved.get(address, address)):
                values = found["values"]
                kind, name = STORES[found["type"]]
                self.stores[address] = {"kind": kind, "name": values[name], "region": values["region"]}
                if kind == "dynamodb":
                    wanted = {values["hash_key"], values.get("range_key")}
                    self.stores[address]["keys"] = {
                        a["name"]: a["type"] for a in values["attribute"] if a["name"] in wanted
                    }
        if self.config.traffic:
            address, _, attribute = self.config.traffic.url.rpartition(".")
            self.url = state.get(moved.get(address, address), {}).get("values", {}).get(attribute) or ""

    def seed(self) -> None:
        state = self.terraform.state()
        self.look_at(state, {})
        traffic = self.config.traffic
        if traffic:
            if not self.url:
                raise CouldNotRehearse(f"stuntman.yaml: traffic.url: {traffic.url} does not exist in the base version")
            if unknown := [a for a in traffic.saved_in if a not in self.stores or self.stores[a]["kind"] == "sqs"]:
                raise CouldNotRehearse(
                    f"stuntman.yaml: traffic.saved_in: no table or bucket called {', '.join(unknown)}"
                )
        self.readable = sorted(a for a in self.stores if not self.unreadable(a, state))
        if problem := self.probe("seed")["problem"]:
            raise CouldNotRehearse(f"the base version is not healthy: {problem}")
        self.before = self.probe("snapshot")
        self.report.seeded = {a: len(records) for a, records in self.before.items() if records}
        if self.config.seed.direct and (lost := [a for a in self.readable if a not in self.report.seeded]):
            raise CouldNotRehearse(f"the test records did not arrive in {', '.join(lost)}")
        for address in sorted(self.stores.keys() - self.report.seeded.keys()):
            why = self.unreadable(address, state) or "it holds no test records"
            self.report.not_checked.append(f"data in {address}: {why}")

    def unreadable(self, address: str, state: dict[str, dict[str, Any]]) -> str:
        """Why test messages can't wait in a queue until we look again."""
        values = state[address]["values"]
        if state[address]["type"] != "aws_sqs_queue":
            return ""
        if any(r["values"].get("event_source_arn") == values["arn"] for r in state.values()):
            return "a Lambda function takes the messages out"
        return "reading them moves them to another queue" if values.get("redrive_policy") else ""

    def start_traffic(self) -> None:
        if not self.config.traffic:
            return
        assert self.emulator
        flags = ["-e", f"JOB={self.job()['JOB']}"]
        command = self.emulator.command("exec", "-T", *flags, "probe", "python", "/probes/probe.py", "traffic")
        self.log = (self.out / "traffic.jsonl").open("wb")
        self.live = subprocess.Popen(command, env=self.emulator.env, stdout=self.log, stderr=subprocess.DEVNULL)
        time.sleep(8)
        until = time.time()
        time.sleep(ANSWER)
        warm = self.requests(0, until)
        if warm.sent < 8 or warm.failed:
            raise CouldNotRehearse(f"the base version is not healthy: {warm.failed} of {warm.sent} requests failed")

    def answers(self) -> list[tuple[float, bool]]:
        """When each request was sent, and if it got the right answer. No answer yet counts as failed."""
        assert self.config.traffic
        sent, status = {}, {}
        for line in (self.out / "traffic.jsonl").read_text().splitlines(keepends=True):
            if line.endswith("\n"):  # The last line can still be half written.
                entry = json.loads(line)
                if "sent" in entry:
                    sent[entry["n"]] = entry["sent"]
                else:
                    status[entry["n"]] = entry["status"]
        return [(at, status.get(n) == self.config.traffic.expect) for n, at in sent.items()]

    def requests(self, since: float, until: float) -> Requests:
        chosen = [ok for at, ok in self.answers() if since <= at < until]
        return Requests(sent=len(chosen), failed=chosen.count(False))

    def check(self, started: float, problems: list[str], moved: dict[str, str]) -> Check:
        """Let the traffic run on, then look at requests, data and one new request."""
        check = Check(apply_errors=problems)
        if self.live:
            time.sleep(SETTLE)
            end = self.judged = time.time()
            time.sleep(ANSWER)
            check.requests_during = self.requests(started, end - FINAL)
            check.requests_at_the_end = self.requests(end - FINAL, end)
            if self.live.poll() is not None or check.requests_at_the_end.sent < FINAL:
                raise CouldNotRehearse("the traffic stopped by itself")
        self.look_at(self.terraform.state(), moved)
        if self.live:
            check.new_request = NewRequest(**self.probe("new_request"))
        after = self.probe("snapshot")
        for address in self.report.seeded:
            if count := sum(after[address].get(k) != v for k, v in self.before[address].items()):
                check.lost[address] = count
        return check
