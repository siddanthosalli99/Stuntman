#!/usr/bin/env python3
"""Stop a rehearsal at every step, in different ways. It must never say "Passed" and never leave anything behind.

The change is a harmless one, so a rehearsal that is not stopped would end with "Passed".
Usage: kill.py <repo from make_repo.sh> <output folder>
"""

import json
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
STUNTMAN = Path(sys.executable).parent / "stuntman"
STEPS = range(9)
# Ctrl+C and SIGTERM share one handler, so Ctrl+C gets three steps and the other two get all.
CASES = [("SIGKILL", s) for s in STEPS] + [("SIGTERM", s) for s in STEPS] + [("SIGINT", s) for s in (1, 4, 8)]
CASES += [("floci dies", s) for s in range(1, 8)] + [("terraform dies", 4), ("probe dies", 5)]


def owned(run_id):
    """Everything in Docker that belongs to this rehearsal."""
    found = []
    for label in (f"com.docker.compose.project={run_id}", f"floci_namespace={run_id}"):
        for kind in (["ps", "-aq"], ["volume", "ls", "-q"], ["network", "ls", "-q"]):
            found += subprocess.run(
                ["docker", *kind, "--filter", f"label={label}"], text=True, capture_output=True
            ).stdout.split()
    return found


def guard_of(pid):
    """The rehearsal's ID, from the command line of its guard process."""
    for _ in range(100):
        shown = subprocess.run(
            ["pgrep", "-af", "-P", str(pid), "stuntman.emulator"], text=True, capture_output=True
        ).stdout
        if shown:
            return shown.split()[-1]
        time.sleep(0.1)
    raise RuntimeError("no guard process")


def one(case):
    how, step = case
    out = OUT / f"{how.replace(' ', '-')}-{step}"
    command = [STUNTMAN, "rehearse", "--repo", REPO, "--base", "main", "--head", "1-more-memory", "--out", out]
    run = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    for line in run.stderr:
        if line.startswith(f"{step} "):
            break
    run_id = guard_of(run.pid)
    if step < 8:
        time.sleep(1)  # Into the step, not only at its first line.
    if how.endswith(" dies"):
        subprocess.run(["docker", "kill", f"{run_id}-{how.split()[0]}-1"], capture_output=True)
    else:
        run.send_signal(getattr(signal, how))
    run.communicate()
    stopped = time.time()
    while (left := owned(run_id)) and time.time() - stopped < 90:
        time.sleep(1)
    seconds = round(time.time() - stopped)
    time.sleep(10)  # Nothing may come back either.
    left = owned(run_id)
    report = json.loads((out / "report.json").read_text())
    ok = report["verdict"] == "Could not rehearse" and not left and run.returncode != 0
    print(f"{'ok  ' if ok else 'FAIL'}  {how:14} at step {step}: {report['verdict']} ({report['reasons'][0][:60]}), "
          f"exit {run.returncode}, clean after {seconds} s, {len(left)} left", flush=True)  # fmt: skip
    return ok


with ThreadPoolExecutor(4) as pool:
    results = list(pool.map(one, CASES))
print(f"{sum(results)} of {len(results)} ok")
sys.exit(not all(results))
