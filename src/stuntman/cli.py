"""The command line."""

import sys
from pathlib import Path
from typing import Annotated

import typer

from .engine import Rehearsal
from .report import summary

EXIT = {
    "Passed": 0,
    "Needs attention": 3,
    "Failed": 4,
    "Could not rehearse": 5,
}  # 1 and 2 mean a crash or a wrong option.

app = typer.Typer(add_completion=False, pretty_exceptions_enable=False)


@app.callback()
def main() -> None:
    """Rehearse a Terraform change on a stand-in for AWS."""


@app.command()
def rehearse(
    base: Annotated[str, typer.Option(help="The version that runs now, as a Git ref")],
    head: Annotated[str, typer.Option(help="The version to try. Only committed files count")] = "HEAD",
    repo: Annotated[Path, typer.Option(help="The Git repo")] = Path("."),
    out: Annotated[Path, typer.Option(help="Folder for the report. Terraform's output in it can be secret")] = Path(
        "stuntman-report"
    ),
) -> None:
    """Build BASE, apply HEAD on top under traffic, check, go back and check again.

    Only rehearse code you trust: the emulator controls Docker on this machine.
    Exit code: 0 Passed, 3 Needs attention, 4 Failed, 5 Could not rehearse.
    """
    report = Rehearsal(repo, base, head, out.resolve(), lambda step: print(step, file=sys.stderr, flush=True)).run()
    print(summary(report))
    print(f"\nReport: {out / 'report.json'}")
    raise typer.Exit(EXIT[report.verdict])
