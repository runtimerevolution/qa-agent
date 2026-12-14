"""Tests for test cycles."""

import json

from agent.cli import cli
from agent.cycles import new_cycle, summarize
from agent.cycles import mark_result, new_cycle, summarize


# --- cycles.py ---

def test_new_cycle_starts_with_every_test_not_run():
    cycle = new_cycle("release-1", [{"id": "TC-001", "title": "Login"}], "First release")

    assert cycle["name"] == "release-1"
    assert cycle["results"] == [
        {"id": "TC-001", "title": "Login", "status": "Not Run", "note": "", "updated": ""}
    ]


def test_summarize_counts_results_and_progress():
    cycle = {"results": [
        {"status": "Passed"}, {"status": "Failed"}, {"status": "Not Run"}, {"status": "Not Run"},
    ]}

    s = summarize(cycle)

    assert s["Passed"] == 1
    assert s["Failed"] == 1
    assert s["Not Run"] == 2
    assert s["tested"] == 2
    assert s["progress"] == 50


def test_summarize_empty_cycle_has_no_progress():
    assert summarize({"results": []})["progress"] == 0

def test_mark_result_updates_status_note_and_date():
    cycle = new_cycle("release", [{"id": "TC-001", "title": "Login"}])

    result = mark_result(cycle, "tc-001", "Failed", "Bug #123")

    assert result["status"] == "Failed"
    assert result["note"] == "Bug #123"
    assert result["updated"] != ""


def test_mark_result_returns_none_for_tests_not_in_the_cycle():
    cycle = new_cycle("release", [{"id": "TC-001", "title": "Login"}])

    assert mark_result(cycle, "TC-999", "Passed") is None

# --- commands ---

def read_cycle(kb, name):
    return json.loads((kb / "cycles" / f"{name}.json").read_text(encoding="utf-8"))


def test_cycle_create_from_a_suite(kb, runner):
    runner.invoke(cli, ["suite-save", "smoke", "--id", "TC-001"])
    result = runner.invoke(cli, ["cycle-create", "Release 2.3", "--suite", "smoke"], input="y\n")

    cycle = read_cycle(kb, "release-2.3")

    assert result.exit_code == 0
    assert [r["id"] for r in cycle["results"]] == ["TC-001"]


def test_cycle_create_without_filters_includes_all(kb, runner):
    runner.invoke(cli, ["cycle-create", "full"], input="y\n")

    assert len(read_cycle(kb, "full")["results"]) == 2


def test_cycle_create_never_replaces_an_existing_cycle(kb, runner):
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-001"], input="y\n")
    result = runner.invoke(cli, ["cycle-create", "release", "--id", "TC-002"], input="y\n")

    assert "already exists" in result.output
    assert [r["id"] for r in read_cycle(kb, "release")["results"]] == ["TC-001"]


def test_cycle_names_with_slashes_become_dashes(kb, runner):
    runner.invoke(cli, ["cycle-create", "release/hotfix", "--id", "TC-001"], input="y\n")

    assert (kb / "cycles" / "release-hotfix.json").exists()


def test_cycles_shows_the_progress(kb, runner):
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-001"], input="y\n")
    result = runner.invoke(cli, ["cycles"])

    assert "release" in result.output
    assert "0/1 tested (0%)" in result.output

def read_state(kb, test_id):
    data = json.loads((kb / "test_cases.json").read_text(encoding="utf-8"))
    return next(tc["state"] for tc in data["test_cases"] if tc["id"] == test_id)


def test_cycle_mark_updates_the_cycle_and_the_test_case(kb, runner):
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-002"], input="y\n")
    result = runner.invoke(cli, ["cycle-mark", "release", "TC-002", "failed", "-n", "Bug #123"])

    cycle_result = read_cycle(kb, "release")["results"][0]

    assert result.exit_code == 0
    assert cycle_result["status"] == "Failed"
    assert cycle_result["note"] == "Bug #123"
    assert read_state(kb, "TC-002") == "Failed"


def test_cycle_mark_not_run_does_not_change_the_test_case(kb, runner):
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-002"], input="y\n")
    runner.invoke(cli, ["cycle-mark", "release", "TC-002", "Not Run"])

    assert read_state(kb, "TC-002") == "Active"


def test_cycle_mark_rejects_unknown_results(kb, runner):
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-002"], input="y\n")
    result = runner.invoke(cli, ["cycle-mark", "release", "TC-002", "Done"])

    assert result.exit_code != 0
    assert read_cycle(kb, "release")["results"][0]["status"] == "Not Run"


def test_cycle_mark_test_not_in_the_cycle(kb, runner):
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-001"], input="y\n")
    result = runner.invoke(cli, ["cycle-mark", "release", "TC-002", "Passed"])

    assert "is not in cycle" in result.output


def test_cycle_show_filters_by_result(kb, runner):
    runner.invoke(cli, ["cycle-create", "release"], input="y\n")
    runner.invoke(cli, ["cycle-mark", "release", "TC-001", "Failed", "-n", "Bug #123"])

    result = runner.invoke(cli, ["cycle-show", "release", "--status", "Failed"])

    assert "TC-001" in result.output
    assert "Bug #123" in result.output
    assert "TC-002" not in result.output

# --- cycle-run ---

def test_cycle_run_runs_only_automated_tests_not_run_yet(kb, runner):
    runner.invoke(cli, ["cycle-create", "release"], input="y\n")
    result = runner.invoke(cli, ["cycle-run", "release", "--simulate"], input="y\n")

    results = {r["id"]: r for r in read_cycle(kb, "release")["results"]}

    assert result.exit_code == 0
    assert "Manual tests" in result.output
    assert results["TC-001"]["status"] == "Passed"
    assert results["TC-001"]["note"] == "Simulated run"
    assert results["TC-002"]["status"] == "Not Run"
    assert read_state(kb, "TC-001") == "Passed"


def test_cycle_run_does_not_replace_results_by_default(kb, runner):
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-001"], input="y\n")
    runner.invoke(cli, ["cycle-mark", "release", "TC-001", "Failed", "-n", "Bug #123"])

    result = runner.invoke(cli, ["cycle-run", "release", "--simulate"], input="y\n")

    assert "No tests with the result 'Not Run'" in result.output
    assert read_cycle(kb, "release")["results"][0]["status"] == "Failed"


def test_cycle_run_can_run_the_failed_tests_again(kb, runner):
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-001"], input="y\n")
    runner.invoke(cli, ["cycle-mark", "release", "TC-001", "Failed", "-n", "Bug #123"])

    runner.invoke(cli, ["cycle-run", "release", "--status", "Failed", "--simulate"], input="y\n")
    cycle_result = read_cycle(kb, "release")["results"][0]

    assert cycle_result["status"] == "Passed"
    assert cycle_result["note"] == "Simulated run"


def test_cycle_run_cancelled_changes_nothing(kb, runner):
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-001"], input="y\n")
    runner.invoke(cli, ["cycle-run", "release", "--simulate"], input="n\n")

    assert read_cycle(kb, "release")["results"][0]["status"] == "Not Run"

def test_cycles_json_has_progress_and_icons(kb, runner):
    runner.invoke(cli, ["cycle-create", "release", "--id", "TC-001"], input="y\n")

    data = json.loads(runner.invoke(cli, ["cycles", "--json"]).output)

    assert data[0]["name"] == "release"
    assert data[0]["progress"] == "0/1 tested (0%)"
    assert data[0]["results"][0]["icon"] == "⏳"