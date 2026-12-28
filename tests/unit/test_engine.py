"""The rules and the parts that change user code. Real rehearsals are in tests/engine."""

import io
import json
import re
import subprocess
import tarfile

import pytest
from typer.testing import CliRunner

from stuntman import config
from stuntman.cli import LARGEST, app
from stuntman.comment import comment, plain
from stuntman.emulator import ROOT, image
from stuntman.errors import CouldNotRehearse
from stuntman.gate import explain, gate
from stuntman.page import page
from stuntman.report import ApplyStep, Change, Check, NewRequest, Report, Requests
from stuntman.terraform import Version, apply_steps, changes, https_only, readable, safety_files
from stuntman.verdict import cover, decide, load_coverage

COVERAGE = load_coverage()


def check(**changed):
    good = {
        "apply_errors": [],
        "requests_during": Requests(sent=9, failed=0),
        "requests_at_the_end": Requests(sent=9, failed=0),
        "new_request": NewRequest(status=200, ok=True),
    }
    return Check(**good | changed)


def verdict(change=(), back=(), **report):
    made = Report(
        **{"seeded": {"t": 20}, "after_change": check(**dict(change)), "after_going_back": check(**dict(back))} | report
    )
    decide(made)
    return made.verdict


def changed(serious, noise=False):
    return Change(address="a", type="t", action="update", coverage="Not covered", why="x", serious=serious, noise=noise)


def test_a_report_starts_as_could_not_rehearse():
    assert Report().verdict == "Could not rehearse"
    assert verdict(after_change=None) == "Could not rehearse"
    assert verdict(after_going_back=None) == "Could not rehearse"


def test_passed_needs_everything_to_be_fine():
    assert verdict() == "Passed"
    assert verdict(changes=[changed(serious=False)]) == "Passed"
    assert verdict(after_going_back=None, first_deploy=True) == "Passed"


@pytest.mark.parametrize(
    "bad",
    [
        {"apply_errors": ["Error: x"]},
        {"lost": {"t": 1}},
        {"requests_at_the_end": Requests(sent=9, failed=1)},
        {"new_request": NewRequest(status=200, ok=False)},
    ],
)
def test_failed(bad):
    assert verdict(change=bad) == "Failed"
    assert verdict(change=bad, changes=[changed(serious=True)]) == "Failed"  # The worst one wins.
    assert verdict(back=bad) == "Needs attention"


def test_a_rule_against_plain_http_is_no_proof_that_the_app_is_broken():
    broken = {"requests_at_the_end": Requests(sent=9, failed=9)}
    assert verdict(change=broken, https_only=["p"]) == "Needs attention"
    assert verdict(change=broken | {"lost": {"t": 1}}, https_only=["p"]) == "Failed"
    assert verdict(change=broken | {"apply_errors": ["Error: x"]}, https_only=["p"]) == "Failed"
    policy = {"values": {"policy": '{"Condition": {"Bool": {"AWS:SecureTransport": "false"}}}'}}
    state = {"p": policy, "old": policy, "other": {"values": {"policy": "{}"}}}
    assert https_only(state, ["p", "other", "destroyed"]) == ["p"]  # Only what the change touched.


def test_needs_attention():
    assert verdict(change={"requests_during": Requests(sent=9, failed=1)}) == "Needs attention"
    assert verdict(change={"new_request": None}) == "Needs attention"  # Nobody looked at the app.
    assert verdict(changes=[changed(serious=True)]) == "Needs attention"
    assert verdict(changes=[changed(serious=True, noise=True)]) == "Passed"


def found(kind, actions, *attributes):
    return {"address": "a", "type": kind, "actions": actions, "attributes": list(attributes), "fingerprint": "f"}


def test_coverage_never_claims_more_than_was_tested():
    memory = cover(found("aws_lambda_function", ["update"], "memory_size"), COVERAGE, set())
    assert (memory.coverage, memory.serious) == ("Tested", False)
    other = cover(found("aws_lambda_function", ["update"], "memory_size", "runtime"), COVERAGE, set())
    assert (other.coverage, other.serious) == ("Not covered", True) and "runtime" in other.why
    limit = cover(found("aws_lambda_function", ["update"], "reserved_concurrent_executions"), COVERAGE, set())
    assert (limit.coverage, limit.serious) == ("Not covered", True) and "limit" in limit.why
    bucket = cover(found("aws_s3_bucket", ["delete", "create"]), COVERAGE, set())
    assert (bucket.action, bucket.coverage, bucket.serious) == ("replace", "Not covered", True)
    for unknown in (found("aws_db_instance", ["create"]), found("aws_lambda_function", ["delete"])):
        result = cover(unknown, COVERAGE, set())
        assert (result.coverage, result.serious) == ("Not covered", True)


def test_coverage_list_is_backed_by_evidence():
    assert "floci/floci:2.7.0@" in image()  # A new version needs its own list.
    for kind, actions in COVERAGE.items():
        for action, entry in actions.items():
            named = entry["evidence"] if isinstance(entry["evidence"], list) else [entry["evidence"]]
            folders = [ROOT / "docs/evidence" / name for name in named]
            assert all(f.is_dir() for f in folders), f"{kind} {action}"
            if action != "update":
                continue
            seen = set()
            for folder in folders:
                old, new = folder / "result.json", folder / "report.json"
                if old.exists():  # Phase 1 saved the names of the resources, not of the attributes.
                    planned = json.loads(old.read_text())["plan"]
                    assert {"type": kind, "actions": ["update"]} in [
                        {k: p[k] for k in ("type", "actions")} for p in planned
                    ]
                    seen |= {"memory_size", "policy"}
                else:
                    seen |= {
                        a for c in json.loads(new.read_text())["changes"] if c["type"] == kind for a in c["attributes"]
                    }
            assert {*entry.get("compared", []), *entry.get("differs", {})} <= seen, f"{kind} {action}"


def test_plan_reading():
    def change(before, after, unknown=None, actions=("update",), mode="managed"):
        content = {"actions": list(actions), "before": before, "after": after, "after_unknown": unknown or {}}
        return {"address": "a", "type": "t", "mode": mode, "change": content}

    first, second, third = changes({
        "resource_changes": [
            change({"x": "secret", "y": 1}, {"x": "other", "y": 1}, {"seen_at": True}),
            change({"x": "secret", "y": 1}, {"x": "third", "y": 1}, {"seen_at": True}),
            change({"arn": "old"}, {}, {"arn": True}),
            change({}, {}, actions=["no-op"]),
            change({}, {}, actions=["read"], mode="data"),
        ]
    })  # fmt: skip
    assert first["attributes"] == ["x"] and third["attributes"] == ["arn"]
    assert first["fingerprint"] != second["fingerprint"]  # So a real change can't hide as noise.
    assert "secret" not in json.dumps(first)


def test_every_provider_block_gets_our_settings():
    code = {
        "main.tf": b'provider "aws" {\n  region = "x"\n}\nprovider "aws" {\n  alias = "us"\n}\nprovider "random" {}\n',
        "more.tf.json": b'{"provider": {"aws": {"alias": "eu"}}}',
    }
    files = safety_files(code)
    override = files.pop("zzzz_stuntman_override.tf.json")
    assert [p.get("alias") for p in override["provider"]["aws"]] == [None, "us", "eu"]
    assert all(p["allowed_account_ids"] == ["000000000000"] for p in override["provider"]["aws"])
    assert list(override["terraform"]["backend"]) == ["local"]
    assert not files
    assert "stuntman_provider.tf.json" in safety_files({"main.tf": b""})
    with pytest.raises(CouldNotRehearse):
        safety_files({"main.tf": b'provider "aws" {'})


def test_config_mistakes_are_explained():
    assert config.parse("").seed.requests == 20
    with pytest.raises(CouldNotRehearse, match="trafic"):
        config.parse("trafic: {}")
    with pytest.raises(CouldNotRehearse, match="traffic.url"):
        config.parse("traffic: {url: api}")
    with pytest.raises(CouldNotRehearse, match="YAML"):
        config.parse("a: [")


def test_version_comes_from_git_and_packages_are_stable(tmp_path):
    def git(*args):
        subprocess.run(["git", "-C", tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True)

    git("init", "-q")
    (tmp_path / "infra").mkdir()
    (tmp_path / "infra/main.tf").write_text("")
    (tmp_path / "infra/app.py").write_text("x = 1")
    git("add", "-A")
    git("commit", "-qm", "one")
    (tmp_path / "infra/main.tf").write_text("uncommitted")
    settings = config.parse("{terraform: infra, packages: {app.zip: app.py}}")
    version = Version(tmp_path, "HEAD", settings)
    assert version.code == {"main.tf": b""}
    assert version.package("app.py") == Version(tmp_path, "HEAD", settings).package("app.py")
    with tarfile.open(fileobj=io.BytesIO(version.tar())) as archive:
        names = archive.getnames()
    assert {"infra/main.tf", "infra/app.zip", "infra/stuntman.tfvars.json"} <= set(names)
    with pytest.raises(CouldNotRehearse):
        version.package("missing.py")
    with pytest.raises(CouldNotRehearse):
        Version(tmp_path, "HEAD", config.parse("terraform: ../other"))


def test_apply_steps_get_their_times():
    def event(kind, second, addr="a"):
        stamp = f"2026-12-28T10:00:0{second}.500000Z"
        return {"type": kind, "@timestamp": stamp, "hook": {"resource": {"addr": addr}, "action": "create"}}

    began = 1798452000  # 2026-12-28T10:00:00Z
    events = [event("apply_start", 1), event("apply_start", 2, "b"), event("apply_complete", 3),
              {"type": "outputs"}, event("apply_errored", 4, "b")]  # fmt: skip
    assert [(s.address, s.start, s.end, s.ok) for s in apply_steps(events, began)] == [
        ("a", 1.5, 3.5, True), ("b", 2.5, 4.5, False)]  # fmt: skip


def test_errors_are_readable():
    text = "deleting S3 Bucket (b): StatusCode: 409, RequestID: 1-a, HostID: 1-a, api error BucketNotEmpty: x\nmore"
    assert readable(text) == "deleting S3 Bucket (b): StatusCode: 409, api error BucketNotEmpty: x"


def test_page_escapes_everything_and_loads_nothing():
    bad = "<script>alert(1)</script>"
    step = ApplyStep(address=bad, action=bad, start=1, end=2, ok=False)
    change = Change(address=bad, type=bad, action=bad, coverage="Tested", why=bad)
    lost = check(apply_errors=[bad], new_request=NewRequest(status=bad, ok=False))
    html = page(Report(
        reasons=[bad], base=bad, head=bad, emulator=bad, changes=[change], noise=[bad], seeded={bad: 1},
        not_checked=[bad], after_change=lost, after_going_back=lost, apply_steps=[step], traffic=[(1, False)],
        seconds_in_the_emulator={"3 start traffic": 5, bad: 1},
    ))  # fmt: skip
    assert "<script" not in html and "http" not in html.replace("http-equiv", "")
    assert "Could not rehearse" in page(Report())


def test_comment_shows_untrusted_text_as_text():
    text = plain("@someone #1 https://x.example www.x.example <b> `a` [x](y) | a_b\n# title")
    for danger in ("@someone", "#1", "://", "www.", "<b>", " `", " [", " |", "\n"):
        assert danger not in text
    report = Report(reasons=["x" * 5000] * 500, not_checked=["y" * 5000] * 500, seeded={"z" * 5000: 1})
    report.after_change = check()
    text = comment(report)
    assert len(text) < 30000 and "and 490 more" in text


def test_comment_gives_the_verdict_first_and_the_gaps_later():
    report = Report(verdict="Failed", reasons=["it broke"], after_change=check(), after_going_back=check(),
                    seeded={"t": 2}, changes=[changed(serious=True)], not_checked=["the queue"])  # fmt: skip
    lines = comment(report).splitlines()
    assert lines[0] == "### ✕ Stuntman: Failed" and lines[2] == "- it broke"
    assert "| Test records in t | ✓ All 2 kept | ✓ All 2 kept |" in lines
    assert "- a: x" in lines and "- the queue" in lines


@pytest.mark.parametrize("content", [None, "", "[]", '{"verdict": "Safe"}', '{"format": 2}', " " * (LARGEST + 1)])
def test_a_damaged_report_is_never_passed(tmp_path, content):
    if content is not None:
        (tmp_path / "report.json").write_text(content)
    assert CliRunner().invoke(app, ["render", str(tmp_path)]).exit_code == 0
    assert "Could not rehearse" in (tmp_path / "comment.md").read_text()
    assert "Could not rehearse" in (tmp_path / "report.html").read_text()


def test_a_report_that_contradicts_itself_is_not_shown(tmp_path):
    def shown(**changed):
        made = Report(after_going_back=check(), **changed)
        (tmp_path / "report.json").write_text(made.model_dump_json())
        CliRunner().invoke(app, ["render", str(tmp_path)])
        return (tmp_path / "comment.md").read_text().splitlines()[0]

    assert shown(verdict="Passed", after_change=check()) == "### ✓ Stuntman: Passed"
    assert "Could not" in shown(verdict="Passed", after_change=check(apply_errors=["Error: x"]))
    assert "Could not" in shown(verdict="Failed", after_change=check(lost={"unknown": 1}))


def test_image_is_pinned():
    assert re.fullmatch(r"floci/floci:[\d.]+@sha256:[0-9a-f]{64}", image())


# --- the gate ---

COMMIT = "a" * 40


def real_plan(*wanted, **more):
    found = []
    for address, kind, actions, after in wanted:
        before = {"memory_size": 1, "timeout": 1} if "create" not in actions else None
        found.append({"address": address, "type": kind, "mode": "managed",
                      "change": {"actions": actions, "before": before, "after": after}})  # fmt: skip
    return {"complete": True, "resource_changes": found} | more


MEMORY = ("f", "aws_lambda_function", ["update"], {"memory_size": 2, "timeout": 1})


def rehearsed(plan, verdict="Passed", **more):
    done = [cover(c, COVERAGE, set()) for c in changes(plan)]
    return Report(**{"verdict": verdict, "reasons": ["why"], "head": COMMIT, "changes": done} | more)


def test_gate_lets_only_the_rehearsed_plan_through():
    plan = real_plan(MEMORY)
    assert gate(rehearsed(plan), plan, COMMIT).allowed
    assert not gate(rehearsed(plan), plan, COMMIT).needs_reason
    both = real_plan(MEMORY, ("t", "aws_sqs_queue", ["create"], {}))
    more = real_plan(("f", "aws_lambda_function", ["update"], {"memory_size": 2, "timeout": 2}))
    for rehearsal, real, message in (
        (plan, both, "not rehearsed, but in the real plan: create t"),
        (both, plan, "rehearsed, but not in the real plan: create t"),
        (plan, more, "not rehearsed, but in the real plan: update f (memory_size, timeout)"),
        (plan, None, "there is no real plan"),
        (plan, plan | {"complete": False}, "not complete"),
        (plan, plan | {"errored": True}, "not complete"),
        (plan, plan | {"action_invocations": [{}]}, "Terraform actions"),
    ):
        decision = gate(rehearsed(rehearsal), real, COMMIT)
        assert not decision.allowed and any(message in b for b in decision.blocked), message


def test_gate_needs_a_good_rehearsal_of_this_commit():
    plan = real_plan(MEMORY)
    assert "no rehearsal" in gate(None, plan, COMMIT).blocked[0]
    assert "no rehearsal" in gate(rehearsed(plan, head="b" * 40), plan, COMMIT).blocked[0]
    assert "no rehearsal" in gate(Report(), plan, COMMIT).blocked[0]
    for bad in ("Failed", "Could not rehearse"):
        assert not gate(rehearsed(plan, bad), plan, COMMIT).allowed
    unsure = gate(rehearsed(plan, "Needs attention"), plan, COMMIT)
    assert unsure.allowed and unsure.needs_reason and unsure.open_questions == ["why"]


def test_gate_accepts_noise_in_the_rehearsal_only():
    plan = real_plan(MEMORY)
    report = rehearsed(real_plan(MEMORY, ("n", "aws_sqs_queue", ["update"], {"memory_size": 9})))
    assert not gate(report, plan, COMMIT).allowed
    report.changes[1].noise = True
    assert gate(report, plan, COMMIT).allowed


@pytest.mark.parametrize(
    ("answer", "message"),
    [(404, None), (403, "taken"), (200, "taken"), (301, "taken"), (503, "answer 503"), (OSError(), "OSError")],
)
def test_gate_asks_if_a_bucket_name_is_free(monkeypatch, answer, message):
    def status(name):
        assert name == "mine"
        if isinstance(answer, OSError):
            raise answer
        return answer

    monkeypatch.setattr("stuntman.gate.bucket_status", status)
    plan = real_plan(("b", "aws_s3_bucket", ["create"], {"bucket": "mine"}))
    blocked = gate(rehearsed(plan), plan, COMMIT).blocked
    assert (message in blocked[0]) if message else not blocked
    unknown = real_plan(("b", "aws_s3_bucket", ["create"], {}))
    assert "not known" in gate(rehearsed(unknown), unknown, COMMIT).blocked[0]


def test_gate_says_when_there_is_nothing_to_deploy():
    for plan, title in ((real_plan(applyable=False), "nothing to deploy"), (real_plan(), "waiting for approval")):
        decision = gate(rehearsed(plan), plan, COMMIT)
        assert decision.allowed and title in explain(decision)


def test_gate_page_shows_every_action():
    plan = real_plan(*((f"q{n}", "aws_sqs_queue", ["create"], {}) for n in range(50)))
    assert explain(gate(rehearsed(plan), plan, COMMIT)).count("- create q") == 50


def test_gate_command_blocks_when_files_are_missing(tmp_path):
    def run():
        files = ["--report", tmp_path / "report.json", "--plan", tmp_path / "plan.json", "--out", tmp_path / "out"]
        return CliRunner().invoke(app, ["gate", "--commit", COMMIT, *map(str, files)]).exit_code

    assert run() == 4
    good = Report(head=COMMIT, after_change=check(), after_going_back=check(), verdict="Passed")
    (tmp_path / "report.json").write_text(good.model_dump_json())
    assert run() == 4
    secret = real_plan() | {"variables": {"token": {"value": "secret"}}}
    (tmp_path / "plan.json").write_text(json.dumps(secret))
    assert run() == 0
    assert json.loads((tmp_path / "out/decision.json").read_text())["allowed"] is True
    assert "secret" not in (tmp_path / "out/gate.md").read_text() + (tmp_path / "out/decision.json").read_text()
