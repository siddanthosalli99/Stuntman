#!/usr/bin/env python3
"""Apply the verdict rules and the coverage list of any version of the engine to recorded reports.

Usage: rejudge.py <folder with run-*/> <new folder>
For an older version: git archive <commit> src coverage compose.yaml | tar x -C <old>, then set PYTHONPATH=<old>/src
"""

import json
import sys
from pathlib import Path

from stuntman.report import Report
from stuntman.verdict import cover, decide, load_coverage

old, new = Path(sys.argv[1]), Path(sys.argv[2])
coverage = load_coverage()
for file in sorted(old.glob("run-*/*/report.json")):
    report = Report(**json.loads(file.read_text()))
    report.changes = [
        cover({"address": c.address, "type": c.type, "attributes": c.attributes, "fingerprint": str(c.noise),
               "actions": ["delete", "create"] if c.action == "replace" else [c.action]}, coverage, {"True"})
        for c in report.changes
    ]  # fmt: skip
    decide(report)
    target = new / file.relative_to(old)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report.model_dump_json(indent=2))
