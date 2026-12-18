"""Builds reports of test cycles, ready to share."""

from agent.cycles import CYCLE_ICONS, CYCLE_STATUSES, summarize
from html import escape as html_escape

REPORT_CSS = """
body { font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
color: #1f2933; max-width: 960px; margin: 40px auto; padding: 0 24px; line-height: 1.5; }
h1 { margin-bottom: 4px; }
h2 { margin-top: 40px; padding-bottom: 6px; border-bottom: 1px solid #e4e7eb; }
.meta { color: #616e7c; margin: 2px 0; }
.verdict { margin: 24px 0; padding: 16px 20px; border-radius: 8px; font-size: 1.2em; font-weight: 600; }
.verdict.issues { background: #fde8e8; color: #9b1c1c; }
.verdict.progress { background: #fef3c7; color: #92400e; }
.verdict.passed { background: #def7ec; color: #03543f; }
.cards { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
.card { border: 1px solid #e4e7eb; border-top-width: 4px; border-radius: 8px; padding: 12px 16px; }
.card .count { display: block; font-size: 2em; font-weight: 700; }
.card .label { color: #616e7c; }
.card.passed { border-top-color: #0e9f6e; }
.card.failed { border-top-color: #e02424; }
.card.blocked { border-top-color: #ff8a4c; }
.card.not-run { border-top-color: #9aa5b1; }
.bar { display: flex; height: 12px; margin-top: 16px; border-radius: 6px; overflow: hidden; background: #e4e7eb; }
.bar .passed { background: #0e9f6e; }
.bar .failed { background: #e02424; }
.bar .blocked { background: #ff8a4c; }
.bar .not-run { background: #9aa5b1; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 0.85em; white-space: nowrap; }
.badge.passed { background: #def7ec; color: #03543f; }
.badge.failed { background: #fde8e8; color: #9b1c1c; }
.badge.blocked { background: #feecdc; color: #8a2c0d; }
.badge.not-run { background: #f0f2f4; color: #3e4c59; }
.problems { list-style: none; padding: 0; }
.problems li { padding: 12px 0; border-bottom: 1px solid #e4e7eb; }
.note { margin-top: 4px; color: #3e4c59; font-style: italic; }
.table-wrapper { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th, td { text-align: left; padding: 8px; border-bottom: 1px solid #e4e7eb; vertical-align: top; }
th { color: #616e7c; font-weight: 600; }
footer { margin: 40px 0 20px; color: #9aa5b1; font-size: 0.85em; }
@media print {
body { margin: 0; }
.verdict, .card, .bar span, .badge { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
}
"""


VERDICTS = {
    "issues": "❌ Issues found",
    "progress": "⏳ Testing in progress",
    "passed": "✅ All tests passed",
}


def verdict_kind(summary):
    """Returns the kind of verdict: issues, progress or passed."""
    if summary["Failed"] or summary["Blocked"]:
        return "issues"
    if summary["Not Run"]:
        return "progress"
    return "passed"


def verdict(summary):
    """Answers the question 'can we release?' in one line."""
    return VERDICTS[verdict_kind(summary)]


def escape(text):
    """Makes text safe to put inside a Markdown table."""
    return str(text).replace("|", "\\|").replace("\n", " ")


def build_markdown_report(cycle, project, generated_at):
    """Returns the report of a cycle, as Markdown text."""
    s = summarize(cycle)

    lines = [
        f"# Test Report: {cycle['name']}",
        "",
        f"**Project:** {project or '-'}  ",
        f"**Description:** {cycle['description'] or '-'}  ",
        f"**Cycle created:** {cycle['created']}  ",
        f"**Report generated:** {generated_at}",
        "",
        "## Summary",
        "",
        f"**{verdict(s)}**: {s['tested']} of {s['total']} tests run ({s['progress']}%)",
        "",
        "| Result | Tests |",
        "|--------|-------|",
    ]
    for status in CYCLE_STATUSES:
        lines.append(f"| {CYCLE_ICONS[status]} {status} | {s[status]} |")

    problems = [r for r in cycle["results"] if r["status"] in ("Failed", "Blocked")]
    if problems:
        lines += ["", "## Failed and blocked tests", ""]
        for r in problems:
            note = f": {r['note']}" if r["note"] else ""
            lines.append(f"- {CYCLE_ICONS[r['status']]} **{r['id']}** {r['title']}{note}")

    lines += [
        "",
        "## All results",
        "",
        "| ID | Test case | Result | Note | Updated |",
        "|----|-----------|--------|------|---------|",
    ]
    for r in cycle["results"]:
        lines.append(
            f"| {escape(r['id'])} | {escape(r['title'])} | {CYCLE_ICONS[r['status']]} {r['status']} "
            f"| {escape(r['note']) or '-'} | {r['updated'] or '-'} |"
        )

    lines.append("")
    return "\n".join(lines)

def css_class(status):
    """Turns a result into a CSS class: 'Not Run' becomes 'not-run'."""
    return status.lower().replace(" ", "-")


def status_badge(status):
    """Returns the coloured label of a result."""
    return f'<span class="badge {css_class(status)}">{CYCLE_ICONS[status]} {status}</span>'


def build_html_report(cycle, project, generated_at):
    """Returns the report of a cycle, as a complete HTML page."""
    s = summarize(cycle)
    e = html_escape

    cards = "".join(
        f'<div class="card {css_class(status)}">'
        f'<span class="count">{s[status]}</span>'
        f'<span class="label">{CYCLE_ICONS[status]} {status}</span></div>'
        for status in CYCLE_STATUSES
    )

    bar = "".join(
        f'<span class="{css_class(status)}" style="width: {s[status] / s["total"] * 100:.1f}%"></span>'
        for status in CYCLE_STATUSES
        if s[status]
    )

    problems = [r for r in cycle["results"] if r["status"] in ("Failed", "Blocked")]
    problems_html = ""
    if problems:
        items = "".join(
            f'<li>{status_badge(r["status"])} <strong>{e(r["id"])}</strong> {e(r["title"])}'
            + (f'<div class="note">{e(r["note"])}</div>' if r["note"] else "")
            + "</li>"
            for r in problems
        )
        problems_html = f'<h2>Failed and blocked tests</h2><ul class="problems">{items}</ul>'

    rows = "".join(
        f'<tr><td>{e(r["id"])}</td><td>{e(r["title"])}</td><td>{status_badge(r["status"])}</td>'
        f'<td>{e(r["note"]) or "-"}</td><td>{e(r["updated"]) or "-"}</td></tr>'
        for r in cycle["results"]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Test Report: {e(cycle["name"])}</title>
<style>{REPORT_CSS}</style>
</head>
<body>
<h1>Test Report: {e(cycle["name"])}</h1>
<p class="meta"><strong>Project:</strong> {e(project) or "-"}</p>
<p class="meta"><strong>Description:</strong> {e(cycle["description"]) or "-"}</p>
<p class="meta"><strong>Cycle created:</strong> {e(cycle["created"])} &middot;
<strong>Report generated:</strong> {e(generated_at)}</p>

<div class="verdict {verdict_kind(s)}">{verdict(s)}: {s["tested"]} of {s["total"]} tests run ({s["progress"]}%)</div>

<div class="cards">{cards}</div>
<div class="bar">{bar}</div>

{problems_html}

<h2>All results</h2>
<div class="table-wrapper">
<table>
<thead><tr><th>ID</th><th>Test case</th><th>Result</th><th>Note</th><th>Updated</th></tr></thead>
<tbody>{rows}</tbody>
</table>
</div>

<footer>Generated by QA Agent</footer>
</body>
</html>
"""