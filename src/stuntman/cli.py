"""The command line."""

import sys
from pathlib import Path
from typing import Annotated

import typer

from .comment import comment
from .engine import Rehearsal
from .errors import CouldNotRehearse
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

app = typer.Typer(add_completion=False, pretty_exceptions_enable=False)


@app.callback()
def main() -> None:
    """Rehearse a Terraform change on a stand-in for AWS."""


@app.command()
def prepare(
    base: Annotated[str, typer.Option(help="The version that runs now, as a Git ref")] = "HEAD",
    head: Annotated[str, typer.Option(help="The version to try")] = "HEAD",
    repo: Annotated[Path, typer.Option(help="The Git repo")] = Path("."),
) -> None:
    """Download the Terraform providers that both versions need. A rehearsal itself has no internet."""
    try:
        shas = [commit(repo, ref) for ref in (base, head)]
        settings = read_config(repo, shas[1])
        versions = [v for v in (Version(repo, sha, settings) for sha in dict.fromkeys(shas)) if v.code]
        if not versions:
            raise CouldNotRehearse(f"there is no Terraform code in {settings.terraform}")
        for version in versions:
            download_providers(version)
    except CouldNotRehearse as error:
        print(f"Could not prepare: {error}", file=sys.stderr)
        raise typer.Exit(1) from error


@app.command()
def render(folder: Annotated[Path, typer.Argument(help="Folder with report.json")]) -> None:
    """Make report.html and comment.md again from report.json. The file can come from anyone."""
    try:
        file = folder / "report.json"
        if file.stat().st_size > LARGEST:
            raise ValueError("too large")
        report = Report.model_validate_json(file.read_bytes())
        if report.verdict != "Could not rehearse":
            again = report.model_copy(update={"verdict": "Could not rehearse"})
            decide(again)
            if again.verdict != report.verdict:
                raise ValueError("the verdict does not fit the results")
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
) -> None:
    """Build BASE, apply HEAD on top under traffic, check, go back and check again.

    Only rehearse code you trust: the emulator controls Docker on this machine.
    Exit code: 0 Passed, 3 Needs attention, 4 Failed, 5 Could not rehearse.
    """
    report = Rehearsal(repo, base, head, out.resolve(), lambda step: print(step, file=sys.stderr, flush=True)).run()
    print(summary(report))
    print(f"\nReport: {out / 'report.json'}")
    raise typer.Exit(EXIT[report.verdict])
