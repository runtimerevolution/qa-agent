"""Tests for the cycle reports."""

from agent.cli import cli
from agent.reports import build_markdown_report, verdict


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

    result = runner.invoke(cli, ["cycle-report", "release", "--output-dir", str(output_dir)])
    report = (output_dir / "release.md").read_text(encoding="utf-8")

    assert result.exit_code == 0
    assert "# Test Report: release" in report
    assert "TC-001" in report