"""The gate: does the real plan do what was rehearsed, and nothing else? It can only say no. A person says yes."""

import http.client
from typing import Any
from urllib.parse import quote

from pydantic import BaseModel

from .comment import plain
from .report import Report
from .terraform import changes
from .verdict import action_name

Action = tuple[str, str, tuple[str, ...]]  # What, where, and for an update which attributes.


class Decision(BaseModel):
    allowed: bool
    nothing_to_do: bool  # AWS already is as the code says.
    needs_reason: bool  # The person who approves must write why.
    blocked: list[str]
    open_questions: list[str]
    verdict: str
    commit: str
    base: str
    actions: list[str]


def bucket_status(name: str) -> int:
    """What S3 says to a stranger who asks for this bucket. 404 means that nobody has the name."""
    connection = http.client.HTTPSConnection("s3.amazonaws.com", timeout=10)
    try:
        connection.request("HEAD", f"/{quote(name, safe='')}")
        return connection.getresponse().status
    finally:
        connection.close()


def bucket_problems(plan: dict[str, Any]) -> list[str]:
    """The rehearsal can't know if someone else owns a bucket name, so ask real AWS."""
    found = []
    for r in plan.get("resource_changes", []):
        if r["type"] != "aws_s3_bucket" or "create" not in r["change"]["actions"]:
            continue
        name = (r["change"]["after"] or {}).get("bucket")
        if not name:
            found.append(f"{r['address']}: the bucket name is not known before the apply, so nobody can check it")
            continue
        try:
            status = bucket_status(name)
        except (OSError, http.client.HTTPException) as error:
            found.append(f"{r['address']}: could not ask AWS if the name is free ({type(error).__name__})")
            continue
        if status in (200, 301, 307, 403):
            found.append(f"{r['address']}: the bucket name {name} is already taken")
        elif status != 404:
            found.append(f"{r['address']}: could not ask AWS if the name is free (answer {status})")
    return found


def action(address: str, name: str, attributes: list[str]) -> Action:
    return name, address, tuple(sorted(attributes)) if name == "update" else ()


def show(one: Action) -> str:
    name, address, attributes = one
    return f"{name} {address}" + (f" ({', '.join(attributes)})" if attributes else "")


def gate(report: Report | None, plan: dict[str, Any] | None, commit: str) -> Decision:
    """Collect every reason to stop. No reason means that a person may approve."""
    blocked: list[str] = []
    real: set[Action] = set()
    if report is None or report.head != commit:
        other = f". The report is for {report.head[:7] or 'no commit'}" if report else ""
        blocked.append(f"there is no rehearsal for commit {commit[:7]}{other}")
    elif report.verdict not in ("Passed", "Needs attention"):
        blocked += [f"the rehearsal says {report.verdict}: {reason}" for reason in report.reasons]
    if plan is None:
        blocked.append("there is no real plan, because terraform plan failed")
    else:
        real = {action(c["address"], action_name(c["actions"]), c["attributes"]) for c in changes(plan)}
        if plan.get("errored") or not plan.get("complete", True):
            blocked.append("the real plan is not complete")
        if plan.get("action_invocations"):
            blocked.append("the real plan runs Terraform actions, and a rehearsal doesn't check those")
        if report is not None:
            done = {action(c.address, c.action, c.attributes) for c in report.changes}
            noise = {action(c.address, c.action, c.attributes) for c in report.changes if c.noise}
            blocked += [f"not rehearsed, but in the real plan: {show(a)}" for a in sorted(real - done)]
            blocked += [f"rehearsed, but not in the real plan: {show(a)}" for a in sorted(done - noise - real)]
        blocked += bucket_problems(plan)
    unsure = report is not None and report.verdict == "Needs attention"
    return Decision(
        allowed=not blocked, nothing_to_do=plan is not None and plan.get("applyable") is False,
        needs_reason=unsure, blocked=blocked,
        open_questions=report.reasons if report and unsure else [],
        verdict=report.verdict if report else "No rehearsal", commit=commit, base=report.base if report else "",
        actions=[show(a) for a in sorted(real)],
    )  # fmt: skip


def bullets(items: list[str]) -> list[str]:
    """All of them: nobody can approve what they can't see."""
    return [f"- {plain(item)}" for item in items]


def explain(decision: Decision) -> str:
    """For the page of the workflow run, where the approval button is."""
    title = "✓ Gate: waiting for approval" if decision.allowed else "✕ Gate: blocked, nothing was deployed"
    if decision.allowed and decision.nothing_to_do:
        title = "✓ Gate: nothing to deploy"
    lines = [f"### {title}", "", *bullets(decision.blocked)]
    if decision.allowed:
        lines.append("The real plan does exactly what was rehearsed.")
    lines += ["", f"Rehearsal: **{decision.verdict}** · commit {decision.commit[:7]}", ""]
    if decision.allowed and decision.needs_reason:
        lines += [
            "**Your approval needs a written reason**, because of this:",
            "",
            *bullets(decision.open_questions),
            "",
        ]
    return "\n".join([*lines, "**The real plan**", "", *(bullets(decision.actions) or ["No changes"]), ""])
