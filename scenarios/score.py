#!/usr/bin/env python3
"""Compare Stuntman's verdicts with real AWS, by the rules in scenarios/README.md. Prints Markdown tables.

Usage: score.py <emulator folder> <AWS folder>... [--trivy <folder>]
The emulator folder has run-1, run-2 and run-3, the others have one folder per change.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

WORST = [
    "False Passed", "Too mild", "Could not rehearse", "False alarm", "Not covered",
    "Right, by admitting a gap", "Right",
]  # fmt: skip


def without_going_back(verdict: str, reasons: list[str]) -> tuple[str, list[str]]:
    """Going back is not scored."""
    kept = [r for r in reasons if not r.startswith("going back")]
    return ("Passed" if verdict == "Needs attention" and not kept else verdict), kept


def outcome(real: str, said: str, reasons: list[str], went_wrong: set[str]) -> str:
    """`real` is the verdict that AWS's facts give, `went_wrong` the resources whose apply step failed there."""
    if said == real:
        return "Right"
    if said == "Passed":
        return "False Passed"
    if said == "Could not rehearse":
        return said
    if said == "Failed":
        return "False alarm"
    gaps = [r for r in reasons if r.startswith("not covered: ")]
    if real == "Failed":
        admitted = any(gap.startswith(f"not covered: {address}: ") for gap in gaps for address in went_wrong)
        return "Right, by admitting a gap" if admitted else "Too mild"
    return "Not covered" if gaps == reasons else "False alarm"


def on_aws(folder: Path) -> tuple[str, list[str], set[str]]:
    """Verdict, reasons and failed resources. Phase 1 used an older format, without the failed resources."""
    old = folder / "result.json"
    if old.exists():
        found = json.loads(old.read_text())
        failed = set() if found["after_change"]["apply_ok"] else {p["address"] for p in found["plan"]}
        return found["verdict"], found["reasons"], failed
    found = json.loads((folder / "report.json").read_text())
    return found["verdict"], found["reasons"], {s["address"] for s in found["apply_steps"] if not s["ok"]}


def new_in_trivy(old: list[dict], new: list[dict]) -> set[str]:
    """Rules with more hits than before. A resource counts once, because override files show it twice."""

    def hits(found):
        return Counter(rule for rule, _ in {(f["id"], f["resource"]) for f in found})

    return set(hits(new) - hits(old))


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("emulator", type=Path)
    options.add_argument("aws", type=Path, nargs="+")
    options.add_argument("--trivy", type=Path)
    given = options.parse_args()
    real = {f.name: f for folder in given.aws for f in folder.iterdir() if f.is_dir()}
    names = sorted({f.name for f in given.emulator.glob("run-*/*")}, key=lambda n: int(n.split("-")[0]))
    total: Counter[str] = Counter()
    flags: Counter[str] = Counter()
    print("| Change | On AWS | Stuntman said | Outcome | Plan | Trivy |\n|---|---|---|---|---|---|")
    for name in names:
        runs = [json.loads(file.read_text()) for file in sorted(given.emulator.glob(f"run-*/{name}/report.json"))]
        said = " / ".join(sorted({r["verdict"] for r in runs}))
        if name not in real:
            print(f"| {name} | not run | {said} | | | |")
            continue
        verdict, reasons, went_wrong = on_aws(real[name])
        verdict = without_going_back(verdict, reasons)[0]
        results = [outcome(verdict, *without_going_back(r["verdict"], r["reasons"]), went_wrong) for r in runs]
        worst = min(results, key=WORST.index)
        total[worst] += 1
        plan = any(c["action"] in ("replace", "delete") for c in runs[0]["changes"])
        trivy: set[str] = set()
        if given.trivy:
            base = given.trivy / f"{name}-base.json"
            before = base if base.exists() else given.trivy / "main.json"
            trivy = new_in_trivy(json.loads(before.read_text()), json.loads((given.trivy / f"{name}.json").read_text()))
        kind = "fine on AWS" if verdict == "Passed" else "went wrong on AWS"
        either = plan or bool(trivy)
        flags.update({kind: 1, f"{kind}, flagged by plan": int(plan), f"{kind}, flagged by either": int(either)})
        varied = f", differs: {', '.join(results)}" if len(set(results)) > 1 else ""
        flagged = "flagged" if plan else ""
        print(f"| {name} | {verdict} | {said} | {worst}{varied} | {flagged} | {', '.join(sorted(trivy))} |")
    print(f"\n{sum(total.values())} changes compared:", ", ".join(f"{n} {k}" for k, n in total.most_common()))
    print("Plan and Trivy:", ", ".join(f"{k}: {n}" for k, n in flags.items()))


def self_check() -> None:
    gap = ["not covered: b.x: why"]
    assert outcome("Failed", "Failed", [], set()) == "Right"
    assert outcome("Failed", "Passed", [], set()) == outcome("Needs attention", "Passed", [], set()) == "False Passed"
    assert outcome("Passed", "Failed", [], set()) == "False alarm"
    assert outcome("Passed", "Needs attention", gap, set()) == "Not covered"
    assert outcome("Passed", "Needs attention", [*gap, "3 requests failed during the change"], set()) == "False alarm"
    assert outcome("Failed", "Needs attention", gap, {"b.x"}) == "Right, by admitting a gap"
    assert outcome("Failed", "Needs attention", gap, {"b.y"}) == "Too mild"
    assert outcome("Failed", "Needs attention", gap, set()) == "Too mild"
    assert without_going_back("Needs attention", ["going back didn't work"]) == ("Passed", [])
    assert without_going_back("Needs attention", gap) == ("Needs attention", gap)
    one, two = {"id": "A", "resource": "r"}, {"id": "A", "resource": "s"}
    assert not new_in_trivy([one], [one, one]) and not new_in_trivy([one], [two])
    assert new_in_trivy([one], [one, two]) == {"A"}


if __name__ == "__main__":
    self_check()
    main()
