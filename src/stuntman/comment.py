"""The pull request comment. The report can come from anyone's pull request, so every value in it is untrusted text."""

import re

from .page import LOOK
from .report import Report, rows

LONGEST = 300  # Characters of one value.
MOST = 10  # Items of one list. GitHub allows 65,536 characters in all.


def plain(text: str) -> str:
    """Show text as it is: no Markdown, no HTML, no links, and nobody gets a notification."""
    text = " ".join(text.split())
    text = text[:LONGEST] + ("…" if len(text) > LONGEST else "")
    text = re.sub(r"(@|#|:(?=//)|www(?=\.))", "\\1\u200b", text, flags=re.IGNORECASE)
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"([\\`*_{}\[\]()+!|~])", r"\\\1", text)
    return text.replace("$", "<span>$</span>")  # GitHub's own way to stop it from being maths.


def bullets(items: list[str]) -> list[str]:
    more = [f"- and {len(items) - MOST} more"] if len(items) > MOST else []
    return [f"- {plain(item)}" for item in items[:MOST]] + more


def comment(report: Report) -> str:
    """The verdict first, then what broke, then what wasn't covered."""
    _, symbol, meaning = LOOK[report.verdict]
    lines = [f"### {symbol} Stuntman: {report.verdict}", "", *(bullets(report.reasons) or [meaning]), ""]
    if table := rows(report):
        titles = ["Check", "After the change", "After going back"][: len(table[0][2]) + 1]
        lines += [f"| {' | '.join(titles)} |", "|---" * len(titles) + "|"]
        for name, address, cells in table[: MOST * 2]:
            shown = [("" if ok is None else "✓ " if ok else "✕ ") + plain(text) for ok, text in cells]
            lines.append(f"| {f'{name} {plain(address)}'.strip()} | {' | '.join(shown)} |")
        lines.append("")
    known = [c for c in report.changes if c.coverage != "Not covered"]
    missing = [f"{c.address}: {c.why}" for c in report.changes if c not in known] + report.not_checked
    if missing:
        lines += ["**Not covered**", "", *bullets(missing), ""]
    partly = [f"{c.address}: {c.why}" for c in known if c.coverage == "Partly tested"]
    if partly:
        lines += ["**Partly tested**", "", *bullets(partly), ""]
    lines.append(
        "Rehearsed on an emulator, not on AWS. Passed means that nothing we checked broke, not that it is safe."
    )
    return "\n".join(lines) + "\n"
