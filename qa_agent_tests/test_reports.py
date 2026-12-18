"""Tests for the cycle reports."""

from agent.cli import cli
from agent.reports import build_markdown_report, verdict
from agent.reports import build_html_report, build_markdown_report, verdict

def make_cycle(*statuses):
    """Creates a cycle with one test case for each status, for the tests below."""
    return {
        "name": "release-1",
        "description": "First release",
        "created": "2026-01-01 10:00",
        "results": [
            {"id": f"TC-{n:03d}", "title": f"Test {n}", "status": status, "note": "", "updated": ""}
            for n, status in enumerate(statuses, start=1)
        ],
    }


# --- verdict ---

def test_verdict_issues_found_when_something_failed():
    cycle = make_cycle("Passed", "Failed", "Not Run")
    assert verdict(summarize_cycle(cycle)) == "❌ Issues found"


def test_verdict_in_progress_when_tests_are_missing():
    cycle = make_cycle("Passed", "Not Run")
    assert verdict(summarize_cycle(cycle)) == "⏳ Testing in progress"


def test_verdict_all_passed():
    cycle = make_cycle("Passed", "Passed")
    assert verdict(summarize_cycle(cycle)) == "✅ All tests passed"


def summarize_cycle(cycle):
    from agent.cycles import summarize
    return summarize(cycle)


# --- Markdown report ---

def test_report_shows_verdict_and_summary():
    report = build_markdown_report(make_cycle("Passed", "Failed"), "Team Allocator", "2026-01-02 09:00")

    assert "# Test Report: release-1" in report
    assert "**Project:** Team Allocator" in report
    assert "❌ Issues found" in report
    assert "1 of 2 tests run" not in report
    assert "2 of 2 tests run (100%)" in report


def test_report_lists_failed_tests_with_their_notes():
    cycle = make_cycle("Passed", "Failed")
    cycle["results"][1]["note"] = "Bug #123"

    report = build_markdown_report(cycle, "", "2026-01-02 09:00")

    assert "## Failed and blocked tests" in report
    assert "**TC-002** Test 2: Bug #123" in report


def test_report_without_problems_has_no_failed_section():
    report = build_markdown_report(make_cycle("Passed"), "", "2026-01-02 09:00")

    assert "## Failed and blocked tests" not in report


def test_report_escapes_pipes_in_titles():
    cycle = make_cycle("Passed")
    cycle["results"][0]["title"] = "Login | Logout"

    report = build_markdown_report(cycle, "", "2026-01-02 09:00")

    assert "Login \\| Logout" in report


# --- command ---

def test_cycle_report_creates_the_file(kb, runner, tmp_path):
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-001"], input="y\n")
    output_dir = tmp_path / "my_reports"

    result = runner.invoke(
        cli, ["cycle-report", "release", "--format", "md", "--output-dir", str(output_dir)]
    )
    report = (output_dir / "release.md").read_text(encoding="utf-8")

    assert result.exit_code == 0
    assert "# Test Report: release" in report
    assert "TC-001" in report

# --- HTML report ---

def test_html_report_has_verdict_with_its_colour_class():
    report = build_html_report(make_cycle("Passed", "Failed"), "Team Allocator", "2026-01-02 09:00")

    assert '<div class="verdict issues">' in report
    assert "Team Allocator" in report


def test_html_report_progress_bar_widths():
    report = build_html_report(make_cycle("Passed", "Failed"), "", "2026-01-02 09:00")

    assert '<span class="passed" style="width: 50.0%">' in report
    assert '<span class="failed" style="width: 50.0%">' in report
    assert '<span class="blocked"' not in report


def test_html_report_shows_notes_of_failed_tests():
    cycle = make_cycle("Failed")
    cycle["results"][0]["note"] = "Bug #123"

    report = build_html_report(cycle, "", "2026-01-02 09:00")

    assert '<div class="note">Bug #123</div>' in report


def test_html_report_escapes_text_from_the_cycle():
    cycle = make_cycle("Passed")
    cycle["results"][0]["title"] = "Check that <b> tags are not shown"

    report = build_html_report(cycle, "", "2026-01-02 09:00")

    assert "Check that &lt;b&gt; tags are not shown" in report
    assert "<b> tags" not in report


def test_cycle_report_creates_html_by_default(kb, runner, tmp_path):
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-001"], input="y\n")
    output_dir = tmp_path / "my_reports"

    result = runner.invoke(cli, ["cycle-report", "release", "--output-dir", str(output_dir)])

    assert result.exit_code == 0
    assert (output_dir / "release.html").exists()


def test_cycle_report_rejects_unknown_format_in_config(kb, runner, tmp_path):
    (kb / "config.json").write_text('{"report_format": "pdf"}', encoding="utf-8")
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-001"], input="y\n")

    result = runner.invoke(cli, ["cycle-report", "release", "--output-dir", str(tmp_path / "r")])

    assert "Unknown report_format 'pdf'" in result.output