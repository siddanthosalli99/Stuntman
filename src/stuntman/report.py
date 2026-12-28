"""The report: a JSON file with a versioned format, and a short summary for the terminal."""

from typing import Literal

from pydantic import BaseModel

Verdict = Literal["Passed", "Needs attention", "Failed", "Could not rehearse"]
Coverage = Literal["Tested", "Partly tested", "Not covered"]


class Change(BaseModel):
    address: str
    type: str
    action: str
    attributes: list[str] = []
    coverage: Coverage
    why: str
    serious: bool = False  # The gap could stop the apply, break the app or lose data.
    noise: bool = False  # The unchanged base version shows the same difference.


class Requests(BaseModel):
    sent: int
    failed: int


class NewRequest(BaseModel):
    status: int | str
    ok: bool


class ApplyStep(BaseModel):
    """One thing Terraform did. Times are seconds since the rehearsal began."""

    address: str
    action: str
    start: float
    end: float
    ok: bool


class Check(BaseModel):
    apply_errors: list[str]
    requests_during: Requests | None = None
    requests_at_the_end: Requests | None = None
    new_request: NewRequest | None = None
    lost: dict[str, int] = {}  # Test records that are gone or different, by resource.


class Report(BaseModel):
    format: Literal[1] = 1
    verdict: Verdict = "Could not rehearse"
    reasons: list[str] = ["the rehearsal did not finish"]
    base: str = ""
    head: str = ""
    emulator: str = ""
    first_deploy: bool = False
    changes: list[Change] = []
    noise: list[str] = []
    https_only: list[str] = []  # Changed resources with a rule about plain HTTP. The emulator has nothing else.
    seeded: dict[str, int] = {}
    not_checked: list[str] = []
    after_change: Check | None = None
    after_going_back: Check | None = None
    seconds_in_the_emulator: dict[str, float] = {}
    apply_steps: list[ApplyStep] = []
    traffic: list[tuple[float, bool]] = []  # When each request was sent, and if the answer was right.


Cell = tuple[bool | None, str]


def rows(report: Report) -> list[tuple[str, str, list[Cell]]]:
    """What was checked, for the page and the comment: a name, a resource, and one result per check."""
    both = [c for c in (report.after_change, report.after_going_back) if c]
    if not both:
        return []

    def requests(r: Requests | None) -> Cell:
        return (not r.failed, f"{r.failed} of {r.sent} failed") if r else (None, "Not checked")

    def new(r: NewRequest | None) -> Cell:
        return (r.ok, "Worked" if r.ok else f"Failed (answer: {r.status})") if r else (None, "Not checked")

    found: list[tuple[str, str, list[Cell]]] = [
        ("Terraform apply", "", [(not c.apply_errors, "Stopped" if c.apply_errors else "Finished") for c in both]),
        ("Requests during the apply and just after", "", [requests(c.requests_during) for c in both]),
        ("Requests in the last seconds", "", [requests(c.requests_at_the_end) for c in both]),
        ("One new request, up to its data", "", [new(c.new_request) for c in both]),
    ]
    for address, seeded in report.seeded.items():
        lost = [c.lost.get(address, 0) for c in both]
        cells: list[Cell] = [(not n, f"{n} of {seeded} lost" if n else f"All {seeded} kept") for n in lost]
        found.append(("Test records in", address, cells))
    return found


def summary(report: Report) -> str:
    lines = [f"{report.verdict.upper()}", *(f"  - {reason}" for reason in report.reasons)]
    if report.changes:
        lines += ["", "Changed resources:"]
    for c in report.changes:
        noise = " (noise: the base version shows this too)" if c.noise else ""
        lines.append(f"  {c.action:8} {c.address}{noise}\n           {c.coverage}: {c.why}")
    for title, check in (("After the change", report.after_change), ("After going back", report.after_going_back)):
        if check:
            lines += ["", f"{title}:", f"  apply: {'; '.join(check.apply_errors) or 'finished'}"]
            for name, r in (("during", check.requests_during), ("at the end", check.requests_at_the_end)):
                if r:
                    lines.append(f"  requests {name}: {r.failed} of {r.sent} failed")
            for address, seeded in report.seeded.items():
                lines.append(f"  data in {address}: {check.lost.get(address, 0)} of {seeded} test records lost")
    if report.not_checked:
        lines += ["", "Not covered:", *(f"  - {item}" for item in report.not_checked)]
    if report.noise:
        lines += ["", "Noise (differences without any change):", *(f"  - {item}" for item in report.noise)]
    return "\n".join(lines)
