"""The report as one HTML file: no scripts, nothing loaded from elsewhere, every value escaped."""

from html import escape

from .report import ApplyStep, Check, Report, Requests

LOOK = {  # Class, symbol and one plain sentence for each verdict.
    "Passed": ("pass", "✓", "Nothing we checked broke. That is not proof that the change is safe on AWS."),
    "Needs attention": ("warn", "!", "Someone should read the points below before merging."),
    "Failed": ("fail", "✕", "The change broke something in the rehearsal."),
    "Could not rehearse": ("none", "?", "This says nothing about the change, good or bad."),
}
PHASES = {
    "3 start traffic": "Before the change",
    "4 apply the change": "Apply the change",
    "4 apply the first version": "Apply the first version",
    "5 check": "Check",
    "6 go back": "Go back to the old version",
    "7 check again": "Check again",
}
DONE = {"create": "created", "update": "updated", "delete": "deleted"}
COVERED = {"Tested": "●", "Partly tested": "◐", "Not covered": "○"}

CSS = """
:root{color-scheme:light dark;--page:#eef1f3;--card:#fff;--ink:#16202a;--soft:#52606d;--line:#d5dce1;
--ok:#2f6f9f;--bad:#c0261c;--good:#17663c;--track:#e8edf0;--band:#52606d}
.pass{--band:#17663c}.warn{--band:#8a5200}.fail{--band:#a81f16}.none{--band:#46525e}
@media(prefers-color-scheme:dark){:root{--page:#0d1216;--card:#141b21;--ink:#e6ecf0;--soft:#9fadb8;--line:#2b363f;
--ok:#4a93c4;--bad:#e5564a;--good:#6cc495;--track:#1d262e}
.pass{--band:#12502f}.warn{--band:#6d4100}.fail{--band:#871a13}.none{--band:#38434d}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
header,main,footer{max-width:60rem;margin:0 auto;padding:0 1.25rem}
.band{background:var(--band);color:#fff;padding:1.25rem 0 2rem}
.top{display:flex;flex-wrap:wrap;justify-content:space-between;gap:.25rem 1.5rem;font-size:.9rem}
.top b{font-size:1rem}
h1{display:flex;align-items:center;gap:.9rem;margin:2.2rem 0 .3rem;font-size:clamp(2.1rem,8vw,3.6rem);line-height:1.05;
letter-spacing:-.025em}
h1 span{flex:none;display:grid;place-items:center;width:1.15em;height:1.15em;border:.07em solid;border-radius:50%;
font-size:.72em}
.band p{margin:0;max-width:44rem}
.reasons{margin:1.4rem 0 0;padding:0;list-style:none;font-size:1.15rem;font-weight:600}
.reasons li{padding:.6rem 0;border-top:1px solid #ffffff59;overflow-wrap:anywhere}
section{margin:1.25rem 0;padding:1.4rem 1.25rem;background:var(--card);border:1px solid var(--line);border-radius:6px}
h2{margin:0 0 .2rem;font-size:1.3rem;letter-spacing:-.01em}
.note{margin:0 0 1rem;color:var(--soft);font-size:.92rem;max-width:44rem}
code{font:.88em/1.45 ui-monospace,Menlo,Consolas,monospace;overflow-wrap:anywhere}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:.6rem .75rem .6rem 0;border-top:1px solid var(--line);text-align:left;vertical-align:top}
thead th{border:0;color:var(--soft);font-size:.88rem}
tbody th{width:40%;font-weight:400}
.y,.n{font-weight:600;overflow-wrap:anywhere}.y{color:var(--good)}.n{color:var(--bad)}
.key{display:flex;flex-wrap:wrap;gap:.3rem 1.4rem;margin:0 0 1rem;font-size:.88rem}
.key i{display:inline-block;width:3px;height:12px;margin-right:.45rem;background:var(--ok)}
.key .down{background:var(--bad);width:4px;transform:translateY(5px)}
.key .step{width:18px;height:6px;margin-bottom:2px;background:var(--ink);border-radius:2px}
.phase{padding:.7rem 0 .8rem;border-top:1px solid var(--line)}
.phase h3{display:flex;justify-content:space-between;gap:1rem;margin:0 0 .35rem;font-size:1rem}
.phase h3 small{font-weight:400;font-size:.88rem;color:var(--soft);white-space:nowrap}
.track{position:relative;height:36px;background:var(--track);border-radius:3px;overflow:hidden}
.track div{position:absolute;inset:0 auto 0 0;background:var(--card);border:1px solid var(--line)}
.track svg{position:absolute;inset:0;width:100%;height:100%}
.track path{fill:none;stroke-width:1.6;vector-effect:non-scaling-stroke}
.right{stroke:var(--ok)}.track .wrong{stroke:var(--bad);stroke-width:2.6}
.did{display:flex;flex-wrap:wrap;justify-content:space-between;gap:0 1rem;margin:.6rem 0 .2rem;font-size:.92rem}
.bar{position:relative;height:6px;background:var(--track);border-radius:3px}
.bar i{position:absolute;height:6px;min-width:4px;background:var(--ink);border-radius:2px}
.bar .n{background:var(--bad)}
.axis{display:flex;justify-content:space-between;color:var(--soft);font-size:.85rem}
.res{padding:.75rem 0;border-top:1px solid var(--line)}
.res div{display:flex;flex-wrap:wrap;justify-content:space-between;gap:0 1rem}
.res p{margin:.15rem 0 0;color:var(--soft);font-size:.92rem;overflow-wrap:anywhere}
.plain{margin:0;padding-left:1.1rem;overflow-wrap:anywhere}
footer{padding-bottom:2.5rem;color:var(--soft);font-size:.88rem;overflow-wrap:anywhere}
@media(max-width:30rem){section{padding:1.1rem .9rem}table{font-size:.9rem}th,td{padding-right:.5rem}}
"""


def page(report: Report) -> str:
    kind, symbol, meaning = LOOK[report.verdict]
    reasons = "".join(f"<li>{escape(r[:1].upper() + r[1:])}</li>" for r in report.reasons)
    versions = f"<code>{escape(report.base[:7] or '?')}</code> → <code>{escape(report.head[:7] or '?')}</code>"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{escape(report.verdict)}: Stuntman report</title><style>{CSS}</style></head><body>
<div class="band {kind}"><header><div class="top"><b>Stuntman</b><span>{versions}</span></div>
<h1><span aria-hidden="true">{symbol}</span>{escape(report.verdict)}</h1><p>{meaning}</p>
{f'<ul class="reasons">{reasons}</ul>' if reasons else ""}</header></div>
<main>{checks(report)}{timeline(report)}{resources(report)}{gaps(report)}</main>
<footer>Rehearsed on an emulator, not on AWS: <code>{escape(report.emulator)}</code></footer>
</body></html>
"""


def section(title: str, note: str, body: str) -> str:
    return f'<section><h2>{title}</h2><p class="note">{note}</p>{body}</section>' if body else ""


def mark(ok: bool, text: str) -> str:
    return f'<span class="{"y" if ok else "n"}">{"✓" if ok else "✕"} {escape(text)}</span>'


def checks(report: Report) -> str:
    both = [c for c in (report.after_change, report.after_going_back) if c]
    if not both:
        return ""

    def requests(r: Requests | None) -> str:
        return mark(not r.failed, f"{r.failed} of {r.sent} failed") if r else "Not checked"

    def new(check: Check) -> str:
        r = check.new_request
        return mark(r.ok, "Worked" if r.ok else f"Failed (answer: {r.status})") if r else "Not checked"

    rows = [
        ("Terraform apply", [mark(not c.apply_errors, "Stopped" if c.apply_errors else "Finished") for c in both]),
        ("Requests during the apply and just after", [requests(c.requests_during) for c in both]),
        ("Requests in the last seconds", [requests(c.requests_at_the_end) for c in both]),
        ("One new request, up to its data", [new(c) for c in both]),
    ]
    for address, seeded in report.seeded.items():
        lost = [c.lost.get(address, 0) for c in both]
        cells = [mark(not n, f"{n} of {seeded} lost" if n else f"All {seeded} kept") for n in lost]
        rows.append((f"Test records in <code>{escape(address)}</code>", cells))
    body = "".join(f'<tr><th scope="row">{name}</th><td>{"</td><td>".join(cells)}</td></tr>' for name, cells in rows)
    titles = "".join(f'<th scope="col">{t}</th>' for t in ("After the change", "After going back")[: len(both)])
    table = f'<table><thead><tr><th scope="col">Check</th>{titles}</tr></thead><tbody>{body}</tbody></table>'
    return section("What we checked", "Test records were written before the change and compared afterwards.", table)


def timeline(report: Report) -> str:
    phases, at = [], 0.0
    for name, seconds in report.seconds_in_the_emulator.items():
        if name in PHASES:
            phases.append((PHASES[name], at, at + seconds))
        at += seconds
    if not phases or not (report.traffic or report.apply_steps):
        return ""
    first, last = phases[0][1], phases[-1][2]
    total = last - first or 1

    def percent(moment: float) -> float:
        return round((min(max(moment, first), last) - first) / total * 100, 2)

    rows = ""
    for title, start, end in phases:
        sent = [(t, ok) for t, ok in report.traffic if start <= t < end]
        failed = sum(not ok for _, ok in sent)
        count = f"{failed} of {len(sent)} requests failed" if sent else ""
        right = "".join(f"M{percent(t)} 5V19" for t, ok in sent if ok)
        wrong = "".join(f"M{percent(t)} 17V31" for t, ok in sent if not ok)
        rows += (
            f'<div class="phase"><h3>{title}<small>{count}</small></h3><div class="track">'
            f'<div style="left:{percent(start)}%;width:{percent(end) - percent(start):.2f}%"></div>'
            f'<svg viewBox="0 0 100 36" preserveAspectRatio="none" aria-hidden="true">'
            f'<path class="right" d="{right}"/><path class="wrong" d="{wrong}"/></svg></div>'
        )
        by_address: dict[str, list[ApplyStep]] = {}
        for step in report.apply_steps:
            if start <= step.start < end:
                by_address.setdefault(step.address, []).append(step)
        for address, steps in by_address.items():
            did = ", ".join(
                f"{DONE.get(s.action, s.action) if s.ok else s.action + ' failed'} in {s.end - s.start:.1f} s"
                for s in steps
            )
            bars = "".join(
                f'<i class="{"" if s.ok else "n"}" style="left:{percent(s.start)}%;'
                f'width:{percent(s.end) - percent(s.start):.2f}%"></i>'
                for s in steps
            )
            rows += f'<div class="did"><code>{escape(address)}</code><span>{escape(did)}</span></div>'
            rows += f'<div class="bar">{bars}</div>'
        rows += "</div>"
    key = (
        '<div class="key"><span><i></i>Request answered</span><span><i class="down"></i>Request failed</span>'
        '<span><i class="step"></i>Terraform step</span></div>'
    )
    axis = f'<div class="axis"><span>0 s</span><span>{total / 2:.0f} s</span><span>{total:.0f} s</span></div>'
    note = "Every row uses the same clock. These are seconds in the emulator, AWS can be much slower."
    return section("What happened, second by second", note, key + rows + axis)


def resources(report: Report) -> str:
    rows = ""
    for c in report.changes:
        action = escape(c.action.capitalize())
        noise = " The unchanged version shows this difference too." if c.noise else ""
        rows += (
            f'<div class="res"><div><span><b>{action}</b> <code>{escape(c.address)}</code></span>'
            f"<span>{COVERED[c.coverage]} {c.coverage}</span></div>"
            f"<p>{escape(c.why[:1].upper() + c.why[1:])}.{noise}</p></div>"
        )
    return section("How far to trust this", "What this change touches, and how well the emulator covers it.", rows)


def gaps(report: Report) -> str:
    items = [*report.not_checked, *(f"noise, shown without any change: {n}" for n in report.noise)]
    rows = "".join(f"<li>{escape(i[:1].upper() + i[1:])}</li>" for i in items)
    return section("Not checked", "Stuntman did not look at these.", f'<ul class="plain">{rows}</ul>' if rows else "")
