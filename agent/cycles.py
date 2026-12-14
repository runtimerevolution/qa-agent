"""Test cycles: the test cases tested for a release, with the result of each one in that release."""

import json
import os
from datetime import datetime

import click

CYCLE_STATUSES = ["Not Run", "Passed", "Failed", "Blocked"]
CYCLE_ICONS = {"Not Run": "⏳", "Passed": "✅", "Failed": "❌", "Blocked": "⛔"}


def cycle_path(cycles_dir, name):
    """Returns the path of the file of a cycle."""
    return os.path.join(cycles_dir, f"{name}.json")


def new_cycle(name, test_cases, description=""):
    """Creates a new cycle, with every test case not run yet."""
    return {
        "name": name,
        "description": description,
        "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "results": [
            {"id": tc["id"], "title": tc["title"], "status": "Not Run", "note": "", "updated": ""}
            for tc in test_cases
        ],
    }


def load_cycle(cycles_dir, name):
    """Returns a cycle, or None if it does not exist."""
    path = cycle_path(cycles_dir, name)
    if not os.path.exists(path):
        return None

    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise click.ClickException(
            f"{name}.json has a formatting error (line {e.lineno}). Fix it and try again."
        )


def save_cycle(cycles_dir, cycle):
    """Saves a cycle in its own file."""
    os.makedirs(cycles_dir, exist_ok=True)

    with open(cycle_path(cycles_dir, cycle["name"]), "w", encoding="utf-8") as f:
        json.dump(cycle, f, indent=2, ensure_ascii=False)


def list_cycles(cycles_dir):
    """Returns all the cycles, from the oldest to the newest."""
    if not os.path.isdir(cycles_dir):
        return []

    cycles = [
        load_cycle(cycles_dir, file_name[:-5])
        for file_name in os.listdir(cycles_dir)
        if file_name.endswith(".json")
    ]
    return sorted(cycles, key=lambda cycle: cycle["created"])


def summarize(cycle):
    """Counts the results of a cycle and how much of it has been tested."""
    counts = {status: 0 for status in CYCLE_STATUSES}
    for result in cycle["results"]:
        counts[result["status"]] = counts.get(result["status"], 0) + 1

    total = len(cycle["results"])
    tested = total - counts["Not Run"]
    progress = round(tested / total * 100) if total else 0

    return {**counts, "total": total, "tested": tested, "progress": progress}

def mark_result(cycle, test_id, status, note=""):
    """Records the result of a test case in a cycle.
    Returns the updated result, or None if the test case is not in the cycle."""
    for result in cycle["results"]:
        if result["id"].upper() == test_id.upper():
            result["status"] = status
            result["note"] = note
            result["updated"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            return result
    return None