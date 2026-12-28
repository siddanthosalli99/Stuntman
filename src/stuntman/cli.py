"""The command line."""

import json
import sys
from pathlib import Path
from typing import Annotated

import typer

from .comment import comment
from .config import FILE
from .engine import Rehearsal
from .errors import CouldNotRehearse
from .gate import explain, gate
from .page import page
from .report import Report, summary
from .terraform import Version, commit, download_providers, read_config
from .verdict import decide

EXIT = {
    "Passed": 0,
    "Needs attention": 3,
    "Failed": 4,
    "Could not rehearse": 5,
}  # 1 and 2 mean a crash or a wrong option.

LARGEST = 1_000_000  # Bytes of a report.json that we did not make ourselves.

Settings = Annotated[str, typer.Option("--config", help="The settings file, inside the repo")]

app = typer.Typer(add_completion=False, pretty_exceptions_enable=False)


@app.callback()
def main() -> None:
    """Rehearse a Terraform change on a stand-in for AWS."""


@app.command()
def prepare(
    base: Annotated[str, typer.Option(help="The version that runs now, as a Git ref")] = "HEAD",
    head: Annotated[str, typer.Option(help="The version to try")] = "HEAD",
    repo: Annotated[Path, typer.Option(help="The Git repo")] = Path("."),
    config: Settings = FILE,
) -> None:
    """Download the Terraform providers that both versions need. A rehearsal itself has no internet."""
    try:
        shas = [commit(repo, ref) for ref in (base, head)]
        settings = read_config(repo, shas[1], config)
        versions = [v for v in (Version(repo, sha, settings) for sha in dict.fromkeys(shas)) if v.code]
        if not versions:
            raise CouldNotRehearse(f"there is no Terraform code in {settings.terraform}")
        for version in versions:
            download_providers(version)
    except CouldNotRehearse as error:
        print(f"Could not prepare: {error}", file=sys.stderr)
        raise typer.Exit(1) from error


def read_report(file: Path) -> Report:
    """Raises an error if the report is damaged or contradicts itself."""
    if file.stat().st_size > LARGEST:
        raise ValueError("too large")
    report = Report.model_validate_json(file.read_bytes())
    if report.verdict != "Could not rehearse":
        again = report.model_copy(update={"verdict": "Could not rehearse"})
        decide(again)
        if again.verdict != report.verdict:
            raise ValueError("the verdict does not fit the results")
    return report


@app.command()
def package(config: Settings = FILE) -> None:
    """Build the zip files for a real deploy, exactly as the rehearsal builds them from the last commit."""
    try:
        sha = commit(Path("."), "HEAD")
        version = Version(Path("."), sha, read_config(Path("."), sha, config))
        for name, source in version.config.packages.items():
            (Path(version.folder) / name).write_bytes(version.package(source))
    except CouldNotRehearse as error:
        print(f"Could not package: {error}", file=sys.stderr)
        raise typer.Exit(1) from error


@app.command("gate")
def gate_command(
    report: Annotated[Path, typer.Option(help="report.json of the rehearsal")],
    plan: Annotated[Path, typer.Option(help="The real plan, from `terraform show -json`")],
    commit: Annotated[str, typer.Option(help="The full ID of the commit that will be deployed")],
    out: Annotated[Path, typer.Option(help="Folder for decision.json and gate.md")],
) -> None:
    """Compare the real plan with the rehearsal. Exit code: 0 a person may approve, 4 blocked."""
    try:
        rehearsal = read_report(report)
    except OSError, ValueError, ArithmeticError, LookupError:
        rehearsal = None
    try:
        real = json.loads(plan.read_text())
    except OSError, ValueError:
        real = None
    decision = gate(rehearsal, real, commit)
    out.mkdir(parents=True, exist_ok=True)
    (out / "decision.json").write_text(decision.model_dump_json(indent=2) + "\n")
    (out / "gate.md").write_text(explain(decision))
    print(explain(decision))
    raise typer.Exit(0 if decision.allowed else 4)


@app.command()
def render(folder: Annotated[Path, typer.Argument(help="Folder with report.json")]) -> None:
    """Make report.html and comment.md again from report.json. The file can come from anyone."""
    try:
        report = read_report(folder / "report.json")
        html, text = page(report), comment(report)
    except OSError, ValueError, ArithmeticError, LookupError:
        report = Report(reasons=["the rehearsal left no report, or a damaged one"])
        html, text = page(report), comment(report)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.html").write_text(html)
    (folder / "comment.md").write_text(text)


@app.command()
def rehearse(
    base: Annotated[str, typer.Option(help="The version that runs now, as a Git ref")],
    head: Annotated[str, typer.Option(help="The version to try. Only committed files count")] = "HEAD",
    repo: Annotated[Path, typer.Option(help="The Git repo")] = Path("."),
    out: Annotated[Path, typer.Option(help="Folder for the report. Terraform's output in it can be secret")] = Path(
        "stuntman-report"
    ),
    config: Settings = FILE,
) -> None:
    """Build BASE, apply HEAD on top under traffic, check, go back and check again.

    Only rehearse code you trust: the emulator controls Docker on this machine.
    Exit code: 0 Passed, 3 Needs attention, 4 Failed, 5 Could not rehearse.
    """
    report = Rehearsal(
        repo, base, head, out.resolve(), lambda step: print(step, file=sys.stderr, flush=True), config
    ).run()
    print(summary(report))
    print(f"\nReport: {out / 'report.json'}")
    raise typer.Exit(EXIT[report.verdict])
