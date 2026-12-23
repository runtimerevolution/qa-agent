import click
import json
import os
from agent.doctor import run_doctor, ICONS, ERROR, WARNING
from agent.ai_cache import make_key, get_cached_answer, save_answer, clear_cache
from agent.importer import DEFAULT_COLUMNS, next_test_id, parse_file, plan_import
from agent.cycles import list_cycles, load_cycle, new_cycle, save_cycle, summarize
from agent.cycles import (
    CYCLE_ICONS, CYCLE_STATUSES, list_cycles, load_cycle, mark_result, new_cycle, save_cycle, summarize,
)
from datetime import datetime
from agent.reports import build_markdown_report
from agent.reports import build_html_report, build_markdown_report

# Path to knowledge base
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_CASES_PATH = os.path.join(BASE_DIR, "knowledge_base", "test_cases", "test_cases.json")
HISTORY_PATH = os.path.join(BASE_DIR, "knowledge_base", "history.json")
SUITES_PATH = os.path.join(BASE_DIR, "knowledge_base", "suites", "suites.json")
CYCLES_DIR = os.path.join(BASE_DIR, "knowledge_base", "cycles")
VALID_STATES = ["Active", "Passed", "Failed", "Blocked", "In Progress"]
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
CACHE_PATH = os.path.join(os.path.dirname(CONFIG_PATH), ".ai_cache.json")

def load_config():
    """Loads the project configuration. Falls back to defaults if not found."""
    defaults = {
        "ai_enabled": True,
        "ai_cache_enabled": True,
        "ai_provider": "ollama",
        "ai_models": {"ollama": "llama3.2"},
        "reports_dir": "reports",
        "report_format": "html",
    }
    if not os.path.exists(CONFIG_PATH):
        return defaults

    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            config = json.load(f)
        return {**defaults, **config}
    except Exception:
        return defaults

def get_ai_settings(config):
    """Returns (enabled, provider, model) from the configuration."""
    enabled = config.get("ai_enabled", True)
    provider = config.get("ai_provider", "ollama").lower()
    models = config.get("ai_models", {})

    # Fallback for older config files that still use a single "ai_model" field.
    model = models.get(provider) or config.get("ai_model", "")

    return enabled, provider, model

def get_import_columns(config):
    """Returns the CSV column names to import, with any changes from config.json."""
    return {**DEFAULT_COLUMNS, **config.get("import_columns", {})}

def normalize_name(name):
    """Names for suites and cycles: no extra spaces, lowercase, spaces and slashes become dashes."""
    return name.strip().lower().replace(" ", "-").replace("/", "-").replace("\\", "-")

def find_cycle(name):
    """Returns a cycle by its name. If it does not exist, explains it and returns None."""
    cycle = load_cycle(CYCLES_DIR, name)

    if cycle is None:
        names = [c["name"] for c in list_cycles(CYCLES_DIR)]
        available = ", ".join(names) if names else "none yet"
        click.echo(f"\n❌ Cycle '{name}' not found. Available cycles: {available}\n")

    return cycle

def check_ai_enabled():
    """Returns True if the AI is turned on. If not, explains how to turn it on."""
    enabled, _, _ = get_ai_settings(load_config())

    if not enabled:
        click.echo("\n⚪ AI features are turned off.")
        click.echo('💡 To turn them on, set "ai_enabled" to true in config.json.\n')

    return enabled


def show_ai_thinking(message="🤔 Thinking..."):
    """Shows which AI provider and model are being used."""
    _, provider, model = get_ai_settings(load_config())
    click.echo(f"\n{message} (using {provider} / {model})\n")

def ask_ai(prompt):
    """Sends a prompt to the configured AI provider and returns the answer."""
    config = load_config()
    _, provider, model = get_ai_settings(config)

    if provider == "ollama":
        import ollama
        response = ollama.chat(
            model=model,
            messages=[{"role": "user", "content": prompt}]
        )
        return response["message"]["content"]

    elif provider == "claude":
        raise NotImplementedError(
            "Claude integration is not enabled yet.\n"
            "   It will require an Anthropic API key in the ANTHROPIC_API_KEY environment variable.\n"
            "   Set 'ai_provider' to 'ollama' in config.json to continue."
        )

    elif provider == "openai":
        raise NotImplementedError(
            "OpenAI integration is not enabled yet.\n"
            "   It will require an OpenAI API key in the OPENAI_API_KEY environment variable.\n"
            "   Set 'ai_provider' to 'ollama' in config.json to continue."
        )

    else:
        available = ", ".join(config.get("ai_models", {}))
        raise ValueError(f"Unknown AI provider: '{provider}'. Use one of: {available}")
    
def log_event(event_type, test_id, details):
    """Logs an event to the project history."""
    from datetime import datetime

    with open(HISTORY_PATH, "r", encoding="utf-8") as f:
        history = json.load(f)

    event = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "type": event_type,
        "test_id": test_id,
        "details": details
    }

    history["events"].append(event)

    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2, ensure_ascii=False)

def filter_test_cases(test_cases, keyword=None, assignee=None, area=None, state=None, ids=None):
    """Returns the test cases that match all the given filters."""
    results = test_cases

    if ids:
        wanted = {test_id.upper() for test_id in ids}
        results = [tc for tc in results if tc["id"].upper() in wanted]

    if keyword:
        keyword_lower = keyword.lower()
        results = [
            tc for tc in results
            if keyword_lower in tc["title"].lower()
            or keyword_lower in tc["area_path"].lower()
            or keyword_lower in tc["assigned_to"].lower()
        ]

    if assignee:
        results = [
            tc for tc in results
            if assignee.lower() in tc["assigned_to"].lower()
        ]

    if area:
        results = [
            tc for tc in results
            if area.lower() in tc["area_path"].lower()
        ]

    if state:
        results = [
            tc for tc in results
            if state.lower() == tc["state"].lower()
        ]

    return results

def execute_test(test, simulate=False):
    """Runs the Playwright test linked to a test case. Returns 'Passed' or 'Failed'."""
    import subprocess as sp
    import sys
    import time

    playwright_file = test["playwright_file"]

    if simulate:
        click.echo(f"   📄 Test file: {playwright_file}")
        click.echo(f"   🌐 Browser: Chromium")
        click.echo(f"   ⏳ Running steps:\n")
        for step in test["steps"]:
            click.echo(f"      Step {step['step']}: {step['action']}")
            time.sleep(0.5)
            click.echo(f"      ✅ {step['expected']}\n")
        return "Passed"

    result = sp.run(
        [sys.executable, "-m", "pytest", playwright_file, "-v"],
        capture_output=False
    )
    return "Passed" if result.returncode == 0 else "Failed"

def load_suites():
    """Returns the saved test suites, or an empty set of suites if there are none yet."""
    if not os.path.exists(SUITES_PATH):
        return {}

    try:
        with open(SUITES_PATH, "r", encoding="utf-8") as f:
            return json.load(f).get("suites", {})
    except json.JSONDecodeError as e:
        raise click.ClickException(
            f"suites.json has a formatting error (line {e.lineno}). Fix it and try again."
        )


def save_suites(suites):
    """Saves the test suites to the suites file."""
    os.makedirs(os.path.dirname(SUITES_PATH), exist_ok=True)

    with open(SUITES_PATH, "w", encoding="utf-8") as f:
        json.dump({"suites": suites}, f, indent=2, ensure_ascii=False)


# Main entry point
@click.group()
def cli():
    """QA Agent — QA Assistant for your team."""
    pass

# Command: list all test cases
@cli.command()
@click.option("--json", "as_json", is_flag=True, help="Show the test cases as JSON (used by the menu)")
def list_tests(as_json):
    """List all available test cases."""
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    if as_json:
        summary = [
            {
                "id": tc["id"],
                "title": tc["title"],
                "state": tc["state"],
                "has_playwright": bool(tc.get("playwright_file")),
            }
            for tc in data["test_cases"]
        ]
        click.echo(json.dumps(summary))
        return

    click.echo("\n📋 Available test cases:\n")
    for tc in data["test_cases"]:
        click.echo(f"  {tc['id']} | {tc['title']} | {tc['state']} | {tc['assigned_to']}")
    click.echo("")

# Command: show details of a specific test case
@cli.command()
@click.argument("test_id")
def show(test_id):
    """Show details of a specific test case. Ex: python agent/cli.py show TC-001"""
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    test = next((tc for tc in data["test_cases"] if tc["id"] == test_id), None)

    if test is None:
        click.echo(f"\n❌ Test case '{test_id}' not found.\n")
        return

    click.echo(f"\n📋 {test['id']} — {test['title']}")
    click.echo(f"   State:       {test['state']}")
    click.echo(f"   Assigned to: {test['assigned_to']}")
    click.echo(f"   Area:        {test['area_path']}")
    click.echo(f"\n   Steps:")
    for step in test["steps"]:
        click.echo(f"\n   {step['step']}. {step['action']}")
        click.echo(f"      ✅ Expected: {step['expected']}")
    click.echo("")

# Command: update the state of a test case
@cli.command()
@click.argument("test_id")
@click.argument("new_state")
def update_state(test_id, new_state):
    """Update the state of a test case. Ex: python agent/cli.py update-state TC-001 Passed"""
    if new_state not in VALID_STATES:
        click.echo(f"\n❌ Invalid state. Available states: {', '.join(VALID_STATES)}\n")
        return

    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    test = next((tc for tc in data["test_cases"] if tc["id"] == test_id), None)

    if test is None:
        click.echo(f"\n❌ Test case '{test_id}' not found.\n")
        return
    

    old_state = test["state"]
    test["state"] = new_state

    with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    log_event("state_change", test_id, f"{old_state} → {new_state}")

    click.echo(f"\n✅ TC '{test_id}' updated: {old_state} → {new_state}\n")

# Command: add a new test case
@cli.command()
def add_test():
    """Add a new test case to the database."""
    click.echo("\n➕ Add new Test Case")
    click.echo("   💡 Type 'cancel' at any point to abort.\n")

    test_id = click.prompt("   ID (ex: TC-003)")
    if test_id.lower() == "cancel":
        click.echo("\n❌ Test case creation cancelled.\n")
        return

    title = click.prompt("   Title")
    if title.lower() == "cancel":
        click.echo("\n❌ Test case creation cancelled.\n")
        return

    area_path = click.prompt("   Area (ex: Project/Login)")
    if area_path.lower() == "cancel":
        click.echo("\n❌ Test case creation cancelled.\n")
        return

    assigned_to = click.prompt("   Assigned to")
    if assigned_to.lower() == "cancel":
        click.echo("\n❌ Test case creation cancelled.\n")
        return

    steps = []
    step_num = 1
    click.echo("\n   Add the test steps (leave action blank to finish):\n")

    while True:
        action = click.prompt(f"   Step {step_num} — Action", default="")
        if action.lower() == "cancel":
            click.echo("\n❌ Test case creation cancelled.\n")
            return
        if action == "":
            break
        expected = click.prompt(f"   Step {step_num} — Expected result")
        if expected.lower() == "cancel":
            click.echo("\n❌ Test case creation cancelled.\n")
            return
        steps.append({
            "step": step_num,
            "action": action,
            "expected": expected
        })
        step_num += 1

    new_test = {
        "id": test_id,
        "work_item_type": "Test Case",
        "title": title,
        "area_path": area_path,
        "assigned_to": assigned_to,
        "state": "Active",
        "playwright_file": "",
        "steps": steps
    }

    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    data["test_cases"].append(new_test)

    with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    log_event("test_created", test_id, f"Test case '{title}' created")

    click.echo(f"\n✅ Test case '{test_id}' successfully added!\n")

@cli.command()
@click.argument("file", type=click.Path(exists=True, dir_okay=False))
@click.option("--sheet", default=None, help="Excel sheet to import (default: the first one)")
def import_tests(file, sheet):
    """Import test cases from a .csv or .xlsx file (one row per step). Ex: import-tests test_cases.xlsx"""
    columns = get_import_columns(load_config())
    file_name = os.path.basename(file)

    try:
        parsed, problems = parse_file(file, columns, sheet)
    except UnicodeDecodeError:
        click.echo("\n❌ Could not read the file. In Excel, save it as 'CSV UTF-8' and try again.\n")
        return

    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    to_add, skipped, invalid = plan_import(parsed, data["test_cases"], VALID_STATES)
    invalid = problems + invalid

    click.echo(f"\n📥 Import preview: {file_name}\n")
    click.echo(f"  ✅ To import:      {len(to_add)}")
    click.echo(f"  ⏭️  Already exist:  {len(skipped)}")
    click.echo(f"  ❌ With problems:  {len(invalid)}")

    if to_add:
        click.echo("\n✅ To import:\n")
        for tc in to_add:
            click.echo(f"  {tc['id']} | {tc['title']} ({len(tc['steps'])} steps)")

    if skipped:
        click.echo("\n⏭️  Already exist (not changed):\n")
        for message in skipped:
            click.echo(f"  {message}")

    if invalid:
        click.echo("\n❌ With problems (not imported):\n")
        for message in invalid:
            click.echo(f"  {message}")

    if not to_add:
        click.echo("\nNothing to import.\n")
        return

    if not click.confirm(f"\n   Import {len(to_add)} test case(s)?", default=True):
        click.echo("\n❌ Import cancelled.\n")
        return

    data["test_cases"].extend(to_add)

    with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    for tc in to_add:
        log_event("test_created", tc["id"], f"Test case '{tc['title']}' imported from {file_name}")

    click.echo(f"\n✅ {len(to_add)} test case(s) imported!\n")

# Command: update an existing test case
@cli.command()
@click.argument("test_id")
def update_test(test_id):
    """Update an existing test case. Ex: python agent/cli.py update-test TC-001"""
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    test = next((tc for tc in data["test_cases"] if tc["id"] == test_id), None)

    if test is None:
        click.echo(f"\n❌ Test case '{test_id}' not found.\n")
        return

    click.echo(f"\n✏️  Updating test case '{test_id}' — {test['title']}")
    click.echo("   Leave blank to keep the current value.")
    click.echo("   💡 Type 'cancel' at any point to abort.\n")

    title = click.prompt(f"   Title", default=test["title"])
    if title.lower() == "cancel":
        click.echo("\n❌ Update cancelled.\n")
        return

    area_path = click.prompt(f"   Area", default=test["area_path"])
    if area_path.lower() == "cancel":
        click.echo("\n❌ Update cancelled.\n")
        return

    assigned_to = click.prompt(f"   Assigned to", default=test["assigned_to"])
    if assigned_to.lower() == "cancel":
        click.echo("\n❌ Update cancelled.\n")
        return

    playwright_file = click.prompt(f"   Playwright file", default=test.get("playwright_file", ""))
    if playwright_file.lower() == "cancel":
        click.echo("\n❌ Update cancelled.\n")
        return

    test["title"] = title
    test["area_path"] = area_path
    test["assigned_to"] = assigned_to
    test["playwright_file"] = playwright_file

    with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    log_event("test_updated", test_id, f"Test case '{test_id}' updated")

    click.echo(f"\n✅ Test case '{test_id}' successfully updated!\n")

# Command: search test cases
@cli.command()
@click.option("--keyword", "-k", default=None, help="Search by keyword")
@click.option("--assignee", "-a", default=None, help="Search by assignee")
@click.option("--area", "-ar", default=None, help="Search by area")
@click.option("--state", "-s", default=None, help="Search by state")
def search(keyword, assignee, area, state):
    """Search test cases by different criteria."""
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    results = filter_test_cases(data["test_cases"], keyword, assignee, area, state)

    if not results:
        click.echo(f"\n❌ No test cases found.\n")
        return

    click.echo(f"\n🔍 Search results:\n")
    for tc in results:
        click.echo(f"  {tc['id']} | {tc['title']} | {tc['state']} | {tc['assigned_to']}")
    click.echo("")

# Command: show test cases statistics
@cli.command()
def stats():
    """Show test cases statistics."""
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    total = len(data["test_cases"])
    states = {}
    for tc in data["test_cases"]:
        state = tc["state"]
        states[state] = states.get(state, 0) + 1

    click.echo(f"\n📊 Test Cases Statistics\n")
    click.echo(f"  Total:        {total}")
    for state, count in states.items():
        percentage = round((count / total) * 100)
        click.echo(f"  {state:<15} {count}  ({percentage}%)")
    click.echo("")

# Command: assign a test case to a team member
@cli.command()
@click.argument("test_id")
def assign(test_id):
    """Assign a test case to a team member. Ex: python agent/cli.py assign TC-001"""
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    test = next((tc for tc in data["test_cases"] if tc["id"] == test_id), None)

    if test is None:
        click.echo(f"\n❌ Test case '{test_id}' not found.\n")
        return

    click.echo(f"\n👤 Assigning test case '{test_id}' — {test['title']}")
    click.echo(f"   Current assignee: {test['assigned_to']}")
    click.echo("   💡 Type 'cancel' to abort.\n")

    new_assignee = click.prompt("   New assignee")

    if new_assignee.lower() == "cancel":
        click.echo("\n❌ Assignment cancelled.\n")
        return

    old_assignee = test["assigned_to"]
    test["assigned_to"] = new_assignee

    with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    log_event("test_assigned", test_id, f"Assigned from '{old_assignee}' to '{new_assignee}'")

    click.echo(f"\n✅ TC '{test_id}' assigned to '{new_assignee}'!\n")

# Command: delete a test case
@cli.command()
@click.argument("test_id")
def delete_test(test_id):
    """Delete a test case from the database. Ex: python agent/cli.py delete-test TC-001"""
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    test = next((tc for tc in data["test_cases"] if tc["id"] == test_id), None)

    if test is None:
        click.echo(f"\n❌ Test case '{test_id}' not found.\n")
        return

    click.echo(f"\n🗑️  You are about to delete the following test case:")
    click.echo(f"   {test['id']} | {test['title']} | {test['state']} | {test['assigned_to']}\n")

    confirm = click.confirm("   Are you sure you want to delete this test case?", default=False)

    if not confirm:
        click.echo(f"\n❌ Deletion cancelled.\n")
        return

    data["test_cases"] = [tc for tc in data["test_cases"] if tc["id"] != test_id]

    with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    log_event("test_deleted", test_id, f"Test case '{test['title']}' deleted")

    click.echo(f"\n✅ Test case '{test_id}' successfully deleted!\n")


# Command: run a playwright test
@cli.command()
@click.argument("test_id")
@click.option("--simulate", is_flag=True, default=False, help="Simulate test run without browser")
def run_test(test_id, simulate):
    """Run a Playwright test for a specific test case. Ex: python agent/cli.py run-test TC-001"""
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    test = next((tc for tc in data["test_cases"] if tc["id"] == test_id), None)

    if test is None:
        click.echo(f"\n❌ Test case '{test_id}' not found.\n")
        return

    if not test.get("playwright_file"):
        click.echo(f"\n❌ No Playwright test linked to '{test_id}'.\n")
        click.echo(f"   Add a 'playwright_file' field to the test case in test_cases.json.\n")
        return

    click.echo(f"\n🎭 Running Playwright test for '{test_id}' — {test['title']}\n")

    new_state = execute_test(test, simulate)

    if new_state == "Passed":
        click.echo(f"\n✅ Test passed!\n")
    else:
        click.echo(f"\n❌ Test failed!\n")

    test["state"] = new_state

    with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    log_event("test_run", test_id, f"Playwright test ran — result: {new_state}")

    click.echo(f"📝 State updated to '{new_state}' automatically.\n")

@cli.command()
@click.option("--keyword", "-k", default=None, help="Run tests matching a keyword")
@click.option("--assignee", "-a", default=None, help="Run tests assigned to someone")
@click.option("--area", "-ar", default=None, help="Run tests from an area")
@click.option("--state", "-s", default=None, help="Run tests with a given state (e.g. Failed)")
@click.option("--simulate", is_flag=True, default=False, help="Simulate test runs without browser")
@click.option("--id", "ids", multiple=True, help="Run a specific test case (can be repeated)")
def run_tests(keyword, assignee, area, state, ids, simulate):
    """Run the Playwright tests of all test cases that match the filters. Ex: run-tests --state Failed"""
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    matches = filter_test_cases(data["test_cases"], keyword, assignee, area, state, ids)

    if ids:
        found = {tc["id"].upper() for tc in matches}
        missing = [test_id for test_id in ids if test_id.upper() not in found]
        if missing:
            click.echo(f"\n⚠️  Test cases not found: {', '.join(missing)}")

    if not matches:
        click.echo("\n❌ No test cases found with these filters.\n")
        return

    to_run = [tc for tc in matches if tc.get("playwright_file")]
    skipped = [tc for tc in matches if not tc.get("playwright_file")]

    click.echo(f"\n🎭 Tests to run ({len(to_run)}):\n")
    for tc in to_run:
        click.echo(f"  {tc['id']} | {tc['title']}")

    if skipped:
        click.echo(f"\n⏭️  Skipped, no Playwright test linked ({len(skipped)}):\n")
        for tc in skipped:
            click.echo(f"  {tc['id']} | {tc['title']}")

    if not to_run:
        click.echo("\n❌ None of these test cases has a Playwright test to run.\n")
        return

    no_filters = not any([keyword, assignee, area, state, ids])
    if no_filters:
        confirm = click.confirm("\n   ⚠️  No filters given. Run ALL tests?", default=False)
    else:
        confirm = click.confirm("\n   Run these tests?", default=True)

    if not confirm:
        click.echo("\n❌ Test run cancelled.\n")
        return

    results = {"Passed": [], "Failed": []}

    for number, tc in enumerate(to_run, start=1):
        click.echo(f"\n[{number}/{len(to_run)}] 🎭 {tc['id']} — {tc['title']}\n")
        new_state = execute_test(tc, simulate)
        tc["state"] = new_state
        results[new_state].append(tc)
        log_event("test_run", tc["id"], f"Playwright test ran — result: {new_state}")

    with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    click.echo("\n📊 Summary\n")
    click.echo(f"  ✅ Passed:  {len(results['Passed'])}")
    click.echo(f"  ❌ Failed:  {len(results['Failed'])}")
    click.echo(f"  ⏭️  Skipped: {len(skipped)}")

    if results["Failed"]:
        click.echo("\n❌ Failed tests:\n")
        for tc in results["Failed"]:
            click.echo(f"  {tc['id']} | {tc['title']}")
        click.echo("\n💡 To run only the failed tests again: run-tests --state Failed")

    click.echo(f"\n📝 States updated automatically.\n")

@cli.command()
@click.option("--json", "as_json", is_flag=True, help="Show the suites as JSON (used by the menu)")
def suites(as_json):
    """List the saved test suites."""
    saved = load_suites()

    if as_json:
        click.echo(json.dumps(saved))
        return

    if not saved:
        click.echo("\n📦 No suites saved yet.\n")
        return

    click.echo("\n📦 Saved suites:\n")
    for name, suite in saved.items():
        count = len(suite.get("test_ids", []))
        description = suite.get("description", "")
        click.echo(f"  {name} ({count} tests) — {description}")
    click.echo("")

@cli.command()
@click.argument("name")
@click.option("--simulate", is_flag=True, default=False, help="Simulate test runs without browser")
@click.pass_context
def run_suite(ctx, name, simulate):
    """Run all the tests in a saved suite. Ex: run-suite smoke"""
    name = normalize_name(name)
    saved = load_suites()

    if name not in saved:
        available = ", ".join(saved) if saved else "none yet"
        click.echo(f"\n❌ Suite '{name}' not found. Available suites: {available}\n")
        return

    suite = saved[name]
    test_ids = suite.get("test_ids", [])

    if not test_ids:
        click.echo(f"\n❌ Suite '{name}' has no tests.\n")
        return

    click.echo(f"\n📦 Suite: {name} — {suite.get('description', '')}")
    ctx.invoke(run_tests, ids=tuple(test_ids), simulate=simulate)

@cli.command()
@click.argument("name")
@click.option("--id", "ids", multiple=True, required=True, help="Test case to include (repeat for each one)")
@click.option("--description", "-d", default="", help="Short description of the suite")
def suite_save(name, ids, description):
    """Create or replace a test suite. Ex: suite-save smoke --id TC-001 --id TC-002"""
    name = normalize_name(name)

    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    existing = {tc["id"].upper(): tc["id"] for tc in data["test_cases"]}
    unknown = [test_id for test_id in ids if test_id.upper() not in existing]

    if unknown:
        click.echo(f"\n❌ Test cases not found: {', '.join(unknown)}. Suite not saved.\n")
        return

    test_ids = []
    for test_id in ids:
        real_id = existing[test_id.upper()]
        if real_id not in test_ids:
            test_ids.append(real_id)

    saved = load_suites()

    if name in saved:
        replace = click.confirm(f"\n   Suite '{name}' already exists. Replace it?", default=False)
        if not replace:
            click.echo("\n❌ Suite not saved.\n")
            return

    saved[name] = {"description": description, "test_ids": test_ids}
    save_suites(saved)

    click.echo(f"\n✅ Suite '{name}' saved with {len(test_ids)} test(s).\n")

@cli.command()
@click.argument("name")
def suite_delete(name):
    """Delete a saved test suite. Ex: suite-delete smoke"""
    name = normalize_name(name)
    saved = load_suites()

    if name not in saved:
        available = ", ".join(saved) if saved else "none yet"
        click.echo(f"\n❌ Suite '{name}' not found. Available suites: {available}\n")
        return

    confirm = click.confirm(
        f"\n   Delete suite '{name}'? (the test cases themselves are not deleted)",
        default=False
    )
    if not confirm:
        click.echo("\n❌ Suite not deleted.\n")
        return

    del saved[name]
    save_suites(saved)

    click.echo(f"\n✅ Suite '{name}' deleted.\n")

@cli.command()
@click.argument("name")
@click.option("--description", "-d", default="", help="Short description, for example the release")
@click.option("--suite", default=None, help="Include the tests of a saved suite")
@click.option("--id", "ids", multiple=True, help="Include a specific test case (can be repeated)")
@click.option("--area", "-ar", default=None, help="Include the tests from an area")
@click.option("--keyword", "-k", default=None, help="Include the tests matching a keyword")
def cycle_create(name, description, suite, ids, area, keyword):
    """Create a test cycle, for example for a release. Ex: cycle-create release-2.3 --suite smoke"""
    name = normalize_name(name)

    if load_cycle(CYCLES_DIR, name) is not None:
        click.echo(f"\n❌ Cycle '{name}' already exists. Choose another name.\n")
        return

    if suite:
        suite_name = normalize_name(suite)
        saved = load_suites()
        if suite_name not in saved:
            available = ", ".join(saved) if saved else "none yet"
            click.echo(f"\n❌ Suite '{suite_name}' not found. Available suites: {available}\n")
            return
        ids = tuple(ids) + tuple(saved[suite_name].get("test_ids", []))

    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    selected = filter_test_cases(data["test_cases"], keyword=keyword, area=area, ids=ids)

    if not selected:
        click.echo("\n❌ No test cases found with these filters.\n")
        return

    click.echo(f"\n🔄 Cycle '{name}' will include {len(selected)} test case(s):\n")
    for tc in selected:
        click.echo(f"  {tc['id']} | {tc['title']}")

    if any([suite, ids, area, keyword]):
        confirm = click.confirm("\n   Create this cycle?", default=True)
    else:
        confirm = click.confirm("\n   No filters given. Include ALL test cases?", default=True)

    if not confirm:
        click.echo("\n❌ Cycle not created.\n")
        return

    save_cycle(CYCLES_DIR, new_cycle(name, selected, description))
    click.echo(f"\n✅ Cycle '{name}' created with {len(selected)} test case(s).\n")


@cli.command()
@click.option("--json", "as_json", is_flag=True, help="Show the cycles as JSON (used by the menu)")
def cycles(as_json):
    """List the test cycles and their progress."""
    all_cycles = list_cycles(CYCLES_DIR)

    if as_json:
        output = []
        for cycle in all_cycles:
            s = summarize(cycle)
            output.append({
                "name": cycle["name"],
                "description": cycle["description"],
                "progress": f"{s['tested']}/{s['total']} tested ({s['progress']}%)",
                "results": [
                    {"id": r["id"], "title": r["title"], "status": r["status"], "icon": CYCLE_ICONS[r["status"]]}
                    for r in cycle["results"]
                ],
            })
        click.echo(json.dumps(output))
        return

    if not all_cycles:
        click.echo("\n🔄 No test cycles yet.\n")
        return

    click.echo("\n🔄 Test cycles:\n")
    for cycle in all_cycles:
        s = summarize(cycle)
        click.echo(f"  {cycle['name']} — {cycle['description']}")
        click.echo(
            f"     {s['tested']}/{s['total']} tested ({s['progress']}%)  "
            f"✅ {s['Passed']}  ❌ {s['Failed']}  ⛔ {s['Blocked']}  ⏳ {s['Not Run']}\n"
        )

@cli.command()
@click.argument("name")
@click.option("--status", "-s", type=click.Choice(CYCLE_STATUSES, case_sensitive=False),
default=None, help="Show only the tests with this result")
def cycle_show(name, status):
    """Show the results of a test cycle. Ex: cycle-show release-2.3 --status Failed"""
    name = normalize_name(name)
    cycle = find_cycle(name)
    if cycle is None:
        return

    s = summarize(cycle)
    click.echo(f"\n🔄 {cycle['name']} — {cycle['description']}")
    click.echo(f"   Created: {cycle['created']}")
    click.echo(
        f"   {s['tested']}/{s['total']} tested ({s['progress']}%)  "
        f"✅ {s['Passed']}  ❌ {s['Failed']}  ⛔ {s['Blocked']}  ⏳ {s['Not Run']}\n"
    )

    results = [r for r in cycle["results"] if not status or r["status"] == status]

    if not results:
        click.echo(f"  No tests with the result '{status}'.\n")
        return

    for r in results:
        click.echo(f"  {CYCLE_ICONS[r['status']]} {r['id']} | {r['title']}")
        if r["note"]:
            click.echo(f"       📝 {r['note']}")
    click.echo("")

@cli.command()
@click.argument("name")
@click.argument("test_id")
@click.argument("status", type=click.Choice(CYCLE_STATUSES, case_sensitive=False))
@click.option("--note", "-n", default="", help="Short note, for example why it failed or the bug number")
def cycle_mark(name, test_id, status, note):
    """Record the result of a test case in a cycle. Ex: cycle-mark release-2.3 TC-001 Failed -n 'Bug #123'"""
    name = normalize_name(name)
    cycle = find_cycle(name)
    if cycle is None:
        return

    result = mark_result(cycle, test_id, status, note)
    if result is None:
        click.echo(f"\n❌ Test case '{test_id}' is not in cycle '{name}'.\n")
        return

    save_cycle(CYCLES_DIR, cycle)

    if status != "Not Run":
        with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)

        test = next((tc for tc in data["test_cases"] if tc["id"] == result["id"]), None)
        if test is not None:
            test["state"] = status
            with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

    details = f"{name}: {status}" + (f" — {note}" if note else "")
    log_event("cycle_result", result["id"], details)

    click.echo(f"\n{CYCLE_ICONS[status]} {result['id']} marked as {status} in '{name}'.\n")

@cli.command()
@click.argument("name")
@click.option("--status", "-s", type=click.Choice(CYCLE_STATUSES, case_sensitive=False),
              default="Not Run", show_default=True,
              help="Run the automated tests that have this result in the cycle")
@click.option("--simulate", is_flag=True, default=False, help="Simulate test runs without browser")
def cycle_run(name, status, simulate):
    """Run the automated tests of a cycle and record the results. Ex: cycle-run release-2.3"""
    name = normalize_name(name)
    cycle = find_cycle(name)
    if cycle is None:
        return

    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    test_cases = {tc["id"]: tc for tc in data["test_cases"]}

    candidates = [r for r in cycle["results"] if r["status"] == status]
    if not candidates:
        click.echo(f"\n✅ No tests with the result '{status}' in cycle '{name}'.\n")
        return

    to_run = [r for r in candidates if test_cases.get(r["id"], {}).get("playwright_file")]
    manual = [r for r in candidates if r not in to_run]

    click.echo(f"\n🎭 Automated tests to run ({len(to_run)}):\n")
    for r in to_run:
        click.echo(f"  {r['id']} | {r['title']}")

    if manual:
        click.echo(f"\n✋ Manual tests, record their results with cycle-mark ({len(manual)}):\n")
        for r in manual:
            click.echo(f"  {r['id']} | {r['title']}")

    if not to_run:
        click.echo("\n❌ None of these tests is automated.\n")
        return

    if not click.confirm("\n   Run these tests?", default=True):
        click.echo("\n❌ Test run cancelled.\n")
        return

    note = "Simulated run" if simulate else "Automated run"

    for number, r in enumerate(to_run, start=1):
        tc = test_cases[r["id"]]
        click.echo(f"\n[{number}/{len(to_run)}] 🎭 {tc['id']} — {tc['title']}\n")
        new_state = execute_test(tc, simulate)
        mark_result(cycle, tc["id"], new_state, note)
        tc["state"] = new_state
        log_event("cycle_result", tc["id"], f"{name}: {new_state} — {note}")

    save_cycle(CYCLES_DIR, cycle)

    with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    s = summarize(cycle)
    click.echo(
        f"\n📊 Cycle '{name}': {s['tested']}/{s['total']} tested ({s['progress']}%)  "
        f"✅ {s['Passed']}  ❌ {s['Failed']}  ⛔ {s['Blocked']}  ⏳ {s['Not Run']}\n"
    )

REPORT_BUILDERS = {"html": build_html_report, "md": build_markdown_report}


@cli.command()
@click.argument("name")
@click.option("--format", "report_format", type=click.Choice(list(REPORT_BUILDERS), case_sensitive=False),
              default=None, help="Report format: html or md (default: report_format in config.json)")
@click.option("--output-dir", "-o", default=None,
              help="Folder for the report (default: reports_dir in config.json)")
@click.option("--open", "open_report", is_flag=True, help="Open the report after creating it")
def cycle_report(name, report_format, output_dir, open_report):
    """Create a report of a test cycle, ready to share. Ex: cycle-report release-2.3 --open"""
    name = normalize_name(name)
    cycle = find_cycle(name)
    if cycle is None:
        return

    config = load_config()
    report_format = (report_format or config.get("report_format", "html")).lower()
    build_report = REPORT_BUILDERS.get(report_format)

    if build_report is None:
        click.echo(f"\n❌ Unknown report_format '{report_format}' in config.json. Use: html or md.\n")
        return

    reports_dir = output_dir or os.path.join(BASE_DIR, config.get("reports_dir", "reports"))
    os.makedirs(reports_dir, exist_ok=True)

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    report = build_report(cycle, config.get("project", ""), generated_at)

    path = os.path.join(reports_dir, f"{name}.{report_format}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(report)

    click.echo(f"\n📄 Report created: {path}\n")

    if open_report:
        click.launch(path)

# Command: search pull requests
@cli.command()
@click.option("--title", "-t", default=None, help="Search by title")
@click.option("--author", "-a", default=None, help="Search by author")
@click.option("--reviewer", "-r", default=None, help="Search by reviewer")
@click.option("--state", "-s", default="open", help="Search by state (open, closed, merged, all)")
def search_prs(title, author, reviewer, state):
    """Search pull requests on GitHub."""
    import subprocess as sp

    click.echo(f"\n🔍 Searching Pull Requests...\n")

    if state == "all":
        cmd = ["gh", "pr", "list", "--state", "open", "--json",
               "number,title,author,reviewRequests,state,url,mergedAt"]
        cmd2 = ["gh", "pr", "list", "--state", "closed", "--json",
                "number,title,author,reviewRequests,state,url,mergedAt"]
        result2 = sp.run(cmd2, capture_output=True, text=True)
    elif state == "merged":
        cmd = ["gh", "pr", "list", "--state", "closed", "--json",
               "number,title,author,reviewRequests,state,url,mergedAt"]
    else:
        cmd = ["gh", "pr", "list", "--state", state, "--json",
               "number,title,author,reviewRequests,state,url,mergedAt"]

    result = sp.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        click.echo(f"\n❌ Error connecting to GitHub: {result.stderr}\n")
        return

    import json as json_module
    prs = json_module.loads(result.stdout)

    if state == "all" and result2.returncode == 0:
        prs += json_module.loads(result2.stdout)
    elif state == "merged":
        prs = [pr for pr in prs if pr.get("mergedAt")]
    elif state == "closed":
        prs = [pr for pr in prs if not pr.get("mergedAt")]

    if title:
        prs = [pr for pr in prs if title.lower() in pr["title"].lower()]

    if author:
        prs = [pr for pr in prs if author.lower() in pr["author"]["login"].lower()]

    if reviewer:
        prs = [pr for pr in prs
               if any(reviewer.lower() in r["login"].lower()
               for r in pr.get("reviewRequests", []))]

    if not prs:
        click.echo(f"\n❌ No pull requests found.\n")
        return

    click.echo(f"  {'#':<5} {'Title':<45} {'Author':<15} {'State':<10} URL")
    click.echo(f"  {'─'*5} {'─'*45} {'─'*15} {'─'*10} {'─'*40}")
    for pr in prs:
        number = f"#{pr['number']}"
        title_short = pr["title"][:43] + ".." if len(pr["title"]) > 43 else pr["title"]
        author_name = pr["author"]["login"][:13]
        pr_state = pr["state"]
        url = pr["url"]
        click.echo(f"  {number:<5} {title_short:<45} {author_name:<15} {pr_state:<10} {url}")
    click.echo("")

# Command: show the team roadmap
@cli.command()
def roadmap():
    """Show the current team roadmap."""
    roadmap_path = os.path.join(BASE_DIR, "knowledge_base", "roadmap", "roadmap.md")

    with open(roadmap_path, "r", encoding="utf-8") as f:
        content = f.read()

    click.echo("\n🗺️  Team roadmap:\n")
    click.echo(content)

# Command: add item to roadmap
@cli.command()
@click.argument("section")
@click.argument("item")
def roadmap_add(section, item):
    """Add an item to the roadmap. Sections: inprogress, todo, backlog"""
    roadmap_path = os.path.join(BASE_DIR, "knowledge_base", "roadmap", "roadmap.md")

    section_map = {
        "inprogress": "### 🟢 In Progress",
        "todo": "### 🟡 To Do",
        "backlog": "### 🔴 Backlog"
    }

    if section not in section_map:
        click.echo(f"\n❌ Invalid section. Use: inprogress, todo, backlog\n")
        return

    with open(roadmap_path, "r", encoding="utf-8") as f:
        content = f.read()

    section_header = section_map[section]
    content = content.replace(section_header, f"{section_header}\n- {item}")

    with open(roadmap_path, "w", encoding="utf-8") as f:
        f.write(content)

    click.echo(f"\n✅ Item added to '{section}': {item}\n")

# Command: move item in roadmap
@cli.command()
@click.argument("item")
@click.argument("to_section")
def roadmap_move(item, to_section):
    """Move an item to another section. Sections: inprogress, todo, backlog"""
    roadmap_path = os.path.join(BASE_DIR, "knowledge_base", "roadmap", "roadmap.md")

    section_map = {
        "inprogress": "### 🟢 In Progress",
        "todo": "### 🟡 To Do",
        "backlog": "### 🔴 Backlog"
    }

    if to_section not in section_map:
        click.echo(f"\n❌ Invalid section. Use: inprogress, todo, backlog\n")
        return

    with open(roadmap_path, "r", encoding="utf-8") as f:
        content = f.read()

    if f"- {item}" not in content:
        click.echo(f"\n❌ Item '{item}' not found in roadmap.\n")
        return

    content = content.replace(f"- {item}\n", "")
    section_header = section_map[to_section]
    content = content.replace(section_header, f"{section_header}\n- {item}")

    with open(roadmap_path, "w", encoding="utf-8") as f:
        f.write(content)

    click.echo(f"\n✅ Item moved to '{to_section}': {item}\n")

# Command: mark roadmap item as completed
@cli.command()
@click.argument("item")
def roadmap_complete(item):
    """Mark a roadmap item as completed."""
    roadmap_path = os.path.join(BASE_DIR, "knowledge_base", "roadmap", "roadmap.md")

    with open(roadmap_path, "r", encoding="utf-8") as f:
        content = f.read()

    if f"- {item}" not in content:
        click.echo(f"\n❌ Item '{item}' not found in roadmap.\n")
        return

    content = content.replace(f"- {item}\n", "")
    content = content.replace("### ✅ Completed", f"### ✅ Completed\n- {item}")

    with open(roadmap_path, "w", encoding="utf-8") as f:
        f.write(content)

    click.echo(f"\n✅ Item marked as completed: {item}\n")

# Command: remove roadmap item
@cli.command()
@click.argument("item")
def roadmap_remove(item):
    """Remove an item from the roadmap."""
    roadmap_path = os.path.join(BASE_DIR, "knowledge_base", "roadmap", "roadmap.md")

    with open(roadmap_path, "r", encoding="utf-8") as f:
        content = f.read()

    if f"- {item}" not in content:
        click.echo(f"\n❌ Item '{item}' not found in roadmap.\n")
        return

    confirm = click.confirm(f"   Are you sure you want to remove '{item}'?", default=False)

    if not confirm:
        click.echo(f"\n❌ Removal cancelled.\n")
        return

    content = content.replace(f"- {item}\n", "")

    with open(roadmap_path, "w", encoding="utf-8") as f:
        f.write(content)

    click.echo(f"\n✅ Item removed from roadmap: {item}\n")

# Command: show the project history
@cli.command()
def history():
    """Show the project change history."""
    with open(HISTORY_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not data["events"]:
        click.echo("\n📜 No events recorded yet.\n")
        return

    click.echo("\n📜 Project history:\n")
    for event in data["events"]:
        click.echo(f"  {event['timestamp']} | {event['test_id']} | {event['details']}")
    click.echo("")

# Command: export change history to Markdown
@cli.command()
def export_history():
    """Export the project history to a Markdown file."""
    with open(HISTORY_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not data["events"]:
        click.echo("\n📜 No events to export yet.\n")
        return

    export_path = os.path.join(BASE_DIR, "knowledge_base", "history.md")

    with open(export_path, "w", encoding="utf-8") as f:
        f.write("# Project Change History\n\n")

        current_date = None
        for event in data["events"]:
            date, time = event["timestamp"].split(" ")

            if date != current_date:
                current_date = date
                f.write(f"\n## {date}\n\n")

            f.write(f"- {time} | {event['test_id']} | {event['details']}\n")

    click.echo(f"\n✅ History exported to knowledge_base/history.md\n")

# Command: export test cases history to Markdown
@cli.command()
def export_tests_history():
    """Export the list of created test cases to a Markdown file."""
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not data["test_cases"]:
        click.echo("\n📋 No test cases to export yet.\n")
        return

    export_path = os.path.join(BASE_DIR, "knowledge_base", "test_cases_history.md")

    with open(export_path, "w", encoding="utf-8") as f:
        f.write("# Test Cases History\n\n")
        f.write(f"Project: {data['project']}\n")
        f.write(f"Last updated: {data['last_updated']}\n\n")

        for tc in data["test_cases"]:
            f.write(f"- {tc['id']} | {tc['title']} | {tc['state']} | {tc['assigned_to']}\n")

    click.echo(f"\n✅ Test cases history exported to knowledge_base/test_cases_history.md\n")

# Command: generate test case with AI
@cli.command()
def generate_test():
    """Generate a test case automatically using AI."""
    if not check_ai_enabled():
        return
    click.echo("\n🤖 AI Test Case Generator")
    click.echo("   💡 Type 'cancel' at any point to abort.\n")

    feature = click.prompt("   Describe the feature to test")
    if feature.lower() == "cancel":
        click.echo("\n❌ Generation cancelled.\n")
        return

    area = click.prompt("   Area (ex: Project/Login)")
    if area.lower() == "cancel":
        click.echo("\n❌ Generation cancelled.\n")
        return

    assigned_to = click.prompt("   Assigned to")
    if assigned_to.lower() == "cancel":
        click.echo("\n❌ Generation cancelled.\n")
        return

    prompt = f"""
You are a QA expert. Generate a test case for the following feature:

Feature: {feature}
Area: {area}

Respond ONLY in this exact JSON format, nothing else:
{{
    "title": "test case title",
    "steps": [
        {{
            "step": 1,
            "action": "action description",
            "expected": "expected result"
        }}
    ]
}}

Generate between 3 and 5 steps. Be specific and technical.
"""

    show_ai_thinking("⏳ Generating test case...")
    try:
        raw = ask_ai(prompt)
    except NotImplementedError as e:
        click.echo(f"\n⚠️  {e}\n")
        return
    except Exception as e:
        click.echo(f"\n❌ Error contacting the AI provider: {e}\n")
        return

    import json as json_module
    try:
        start = raw.find("{")
        end = raw.rfind("}") + 1
        generated = json_module.loads(raw[start:end])
    except Exception:
        click.echo("\n❌ Error generating test case. Please try again.\n")
        return

    click.echo(f"\n📋 Generated Test Case:\n")
    click.echo(f"   Title: {generated['title']}")
    click.echo(f"\n   Steps:")
    for step in generated["steps"]:
        click.echo(f"\n   {step['step']}. {step['action']}")
        click.echo(f"      ✅ Expected: {step['expected']}")

    click.echo("")
    confirm = click.confirm("   Save this test case?", default=True)

    if not confirm:
        click.echo("\n❌ Test case not saved.\n")
        return

    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    existing_ids = [tc["id"] for tc in data["test_cases"]]
    next_id = next_test_id([tc["id"] for tc in data["test_cases"]])
    new_test = {
        "id": next_id,
        "work_item_type": "Test Case",
        "title": generated["title"],
        "area_path": area,
        "assigned_to": assigned_to,
        "state": "Active",
        "playwright_file": "",
        "steps": generated["steps"]
    }

    data["test_cases"].append(new_test)

    with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    log_event("test_created", next_id, f"Test case '{generated['title']}' generated by AI")

    click.echo(f"\n✅ Test case '{next_id}' saved successfully!\n")

# Command: ask a question to the AI agent
@cli.command()
@click.argument("question")
@click.option("--no-cache", is_flag=True, help="Ignore saved answers and ask the AI again.")
def ask(question, no_cache):
    """Ask a question to the AI agent based on the Knowledge Base."""
    if not check_ai_enabled():
        return

    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        test_cases = json.load(f)

    roadmap_path = os.path.join(BASE_DIR, "knowledge_base", "roadmap", "roadmap.md")
    with open(roadmap_path, "r", encoding="utf-8") as f:
        roadmap = f.read()

    guidelines_path = os.path.join(BASE_DIR, "knowledge_base", "guidelines", "guidelines.md")
    with open(guidelines_path, "r", encoding="utf-8") as f:
        guidelines = f.read()

    context = f"""
You are a QA assistant. Answer based only on the following project information:

TEAM ROADMAP:
{roadmap}

QA GUIDELINES:
{guidelines}

TEST CASES:
{json.dumps(test_cases, indent=2)}

Answer the following question: {question}
"""

    config = load_config()
    _, provider, model = get_ai_settings(config)
    cache_enabled = config.get("ai_cache_enabled", True)
    key = make_key(provider, model, context)

    if cache_enabled and not no_cache:
        cached_answer = get_cached_answer(CACHE_PATH, key)
        if cached_answer:
            click.echo("\n💾 Answer from cache (use --no-cache to ask the AI again)\n")
            click.echo(f"{cached_answer}\n")
            return

    show_ai_thinking()
    try:
        answer = ask_ai(context)
    except NotImplementedError as e:
        click.echo(f"\n⚠️  {e}\n")
        return
    except Exception as e:
        click.echo(f"\n❌ Error contacting the AI provider: {e}\n")
        return

    if cache_enabled:
        save_answer(CACHE_PATH, key, answer)

    click.echo(f"{answer}\n")

@cli.command("clear-cache")
def clear_cache_command():
    """Delete all saved AI answers."""
    if clear_cache(CACHE_PATH):
        click.echo("\n🧹 AI answer cache cleared.\n")
    else:
        click.echo("\nℹ️  The cache is already empty.\n")

@cli.command()
def doctor():
    """Check that everything needed by the QA Agent is installed."""
    click.echo("\n🩺 Checking your QA Agent installation...\n")

    results = run_doctor(CONFIG_PATH, get_ai_settings(load_config()))

    for status, message in results:
        click.echo(f"  {ICONS[status]} {message}")

    errors = sum(1 for status, _ in results if status == ERROR)
    warnings = sum(1 for status, _ in results if status == WARNING)

    if errors:
        click.echo(f"\n{errors} problem(s) found. Fix them and run 'doctor' again.\n")
    elif warnings:
        click.echo(f"\nThe QA Agent works, but {warnings} feature(s) may be limited. See the warnings above.\n")
    else:
        click.echo("\nEverything looks good! 🎉\n")
        
if __name__ == "__main__":
    cli()