"""Builds reports of test cycles, ready to share."""

from agent.cycles import CYCLE_ICONS, CYCLE_STATUSES, summarize


def verdict(summary):
    """Answers the question 'can we release?' in one line."""
    if summary["Failed"] or summary["Blocked"]:
        return "❌ Issues found"
    if summary["Not Run"]:
        return "⏳ Testing in progress"
    return "✅ All tests passed"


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