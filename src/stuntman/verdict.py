"""The rules. No AI, no guesses: the same facts always give the same verdict."""

from typing import Any

import yaml

from .emulator import ROOT, image
from .report import Change, Check, Report

PROVIDER = "6.75.0"  # The version of the AWS provider in all our comparisons with real AWS.
NEVER = "Stuntman has no test for this yet"


def load_coverage() -> dict[str, Any]:
    """The list for exactly this emulator version. An old list says nothing about a new emulator."""
    name = image().split("/")[1].split("@")[0].replace(":", "-")
    found: dict[str, Any] = yaml.safe_load((ROOT / "coverage" / f"{name}.yaml").read_text())
    return found


def action_name(actions: list[str]) -> str:
    return "replace" if set(actions) == {"create", "delete"} else "/".join(actions)


def cover(found: dict[str, Any], coverage: dict[str, Any], noise: set[str]) -> Change:
    """How far the emulator can be trusted for one change. Unknown means not covered, and that is serious."""
    action = action_name(found["actions"])
    known = coverage.get(found["type"], {}).get(action)
    change = Change(address=found["address"], type=found["type"], action=action, attributes=found["attributes"],
                    coverage="Not covered", why=NEVER, serious=True, noise=found["fingerprint"] in noise)  # fmt: skip
    if known is None:
        return change
    update = found["attributes"] if action == "update" else []
    differs = [why for attribute, why in known.get("differs", {}).items() if attribute in update]
    untested = [a for a in update if a not in known.get("compared", []) and a not in known.get("differs", {})]
    reasons = [known["gap"]] if "gap" in known else []
    reasons += differs
    if untested:
        reasons.append(f"never compared with real AWS: {', '.join(untested)}")
    change.serious = bool(known.get("serious") or differs or untested)
    change.coverage = "Not covered" if change.serious else "Partly tested" if reasons else "Tested"
    change.why = ". ".join(reasons) or "matched real AWS in our tests"
    return change


def broken(check: Check) -> bool:
    end, new = check.requests_at_the_end, check.new_request
    return bool((end and end.failed) or (new and not new.ok))


def decide(report: Report) -> None:
    """The worst one wins. A report without a finished check stays "Could not rehearse"."""
    after, back = report.after_change, report.after_going_back
    if after is None or (back is None and not report.first_deploy):
        return
    failed, attention = [], []
    if after.apply_errors:
        failed.append(f"the apply stopped: {'; '.join(after.apply_errors)}")
    for address, count in after.lost.items():
        failed.append(f"data was lost: {count} of {report.seeded[address]} test records in {address}")
    if broken(after) and report.https_only:
        attention.append(
            "not covered: the app is broken after the change, but the emulator only has plain HTTP, and "
            f"{', '.join(report.https_only)} has a rule about that. Real AWS uses HTTPS, so the app may work there"
        )
    elif broken(after):
        failed.append("the app is broken after the change")
    elif after.requests_during and after.requests_during.failed:
        attention.append(f"{after.requests_during.failed} requests failed during the change")
    if after.new_request is None:
        attention.append("not covered: the app itself was not checked, because stuntman.yaml has no traffic")
    if back:
        if back.apply_errors or broken(back):
            attention.append("going back didn't work")
        attention += [f"going back lost data in {a}" for a in back.lost if a not in after.lost]
    attention += [f"not covered: {c.address}: {c.why}" for c in report.changes if c.serious and not c.noise]
    report.verdict = "Failed" if failed else "Needs attention" if attention else "Passed"
    report.reasons = failed + attention
