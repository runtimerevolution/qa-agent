"""Tests for test cycles."""

import json

from agent.cli import cli
from agent.cycles import new_cycle, summarize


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