import json
import questionary
import subprocess
import sys
import os


# Project root folder (one level above the agent folder)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def run_command(command):
    """Runs a CLI command."""
    subprocess.run([sys.executable, "-m", "agent.cli"] + command, cwd=BASE_DIR)

def get_command_json(command):
    """Runs a CLI command that returns JSON. Returns the result, or None if it fails."""
    result = subprocess.run(
        [sys.executable, "-m", "agent.cli"] + command,
        capture_output=True,
        text=True,
        cwd=BASE_DIR
    )

    if result.returncode != 0:
        return None

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return None


def get_test_cases():
    """Returns the list of test cases from the CLI, or an empty list if it fails."""
    return get_command_json(["list-tests", "--json"]) or []

def wait_for_menu():
    """Waits for the user to press Enter before returning to the menu."""
    input("\nPress Enter to return to the menu...")

def get_changed_files():
    """Returns the list of files with uncommitted changes."""
    result = subprocess.run(
        ["git", "status", "--porcelain"],
        capture_output=True,
        text=True
    )

    files = []
    for line in result.stdout.splitlines():
        path = line[3:].strip('"')
        if " -> " in path:
            path = path.split(" -> ")[1]
        files.append(path)
    return files
def clear_screen():
    """Clears the terminal screen on macOS, Linux and Windows."""
    os.system("cls" if os.name == "nt" else "clear")


def test_cases_menu():
    """Submenu for Test Cases."""
    while True:
        clear_screen()
        print("\n📋 Test Cases\n")

        choice = questionary.select(
            "What would you like to do?",
            choices=[
                "👁️  View Test Cases",
                "🔍 Search Test Cases",
                "➕ Create Test Case",
                "📥 Import Test Cases",
                "🤖 Generate Test Case with AI",
                "✏️  Update Test Case",
                "👤 Assign Test Case",
                "🎭 Run Playwright Test",
                "🧪 Run Multiple Tests",
                "📦 Test Suites",
                "🗑️  Delete Test Case",
                "📊 Stats",
                "📤 Export Test Cases History",
                "⬅️  Back"
            ]
        ).ask()

        if choice == "👁️  View Test Cases":
            run_command(["list-tests"])
            wait_for_menu()

        elif choice == "🔍 Search Test Cases":
            search_by = questionary.select(
                "Search by:",
                choices=[
                    "🔤 Keyword (searches everything)",
                    "👤 Assignee",
                    "📁 Area",
                    "🔵 State",
                ]
            ).ask()

            if search_by == "🔤 Keyword (searches everything)":
                value = questionary.text("Keyword:").ask()
                run_command(["search", "--keyword", value])

            elif search_by == "👤 Assignee":
                value = questionary.text("Assignee name:").ask()
                run_command(["search", "--assignee", value])

            elif search_by == "📁 Area":
                value = questionary.text("Area:").ask()
                run_command(["search", "--area", value])

            elif search_by == "🔵 State":
                value = questionary.select(
                    "Select state:",
                    choices=["Active", "Passed", "Failed", "Blocked", "In Progress"]
                ).ask()
                run_command(["search", "--state", value])

            wait_for_menu()

        elif choice == "➕ Create Test Case":
            run_command(["add-test"])
            wait_for_menu()
        
        elif choice == "📥 Import Test Cases":
            print("\n💡 You can import an Excel file (.xlsx) directly, or a CSV file saved as 'CSV UTF-8'.")
            print("💡 You can drag the file into this window to write its path.\n")

            path = questionary.path("File to import (.xlsx or .csv):").ask()
            if not path:
                continue

            path = path.strip().strip("'\"").replace("\\ ", " ")
            command = ["import-tests", os.path.abspath(path)]

            if path.lower().endswith(".xlsx"):
                sheet = questionary.text("Sheet name (leave blank for the first one):").ask()
                if sheet is None:
                    continue
                if sheet.strip():
                    command += ["--sheet", sheet.strip()]

            run_command(command)
            wait_for_menu()
        
        elif "Generate Test Case with AI" in choice:
            run_command(["generate-test"])
            wait_for_menu()

        elif choice == "✏️  Update Test Case":
            test_id = questionary.text("Test Case ID (e.g. TC-001):").ask()
            run_command(["update-test", test_id])
            wait_for_menu()

        elif choice == "👤 Assign Test Case":
            test_id = questionary.text("Test Case ID (e.g. TC-001):").ask()
            run_command(["assign", test_id])
            wait_for_menu()

        elif choice == "🎭 Run Playwright Test":
            test_id = questionary.text("Test Case ID (e.g. TC-001):").ask()
            mode = questionary.select(
                "Run mode:",
                choices=[
                    "🌐 Real (requires Playwright installed)",
                    "🎭 Simulate (demo mode)"
                ]
            ).ask()

            if mode == "🎭 Simulate (demo mode)":
                run_command(["run-test", test_id, "--simulate"])
            else:
                run_command(["run-test", test_id])
            wait_for_menu()
        
        elif choice == "🧪 Run Multiple Tests":
            run_by = questionary.select(
                "Which tests do you want to run?",
                                choices=[
                    "❌ Failed tests",
                    "☑️  Choose from a list",
                    "📁 By area",
                    "👤 By assignee",
                    "🔤 By keyword",
                    "🌐 All tests",
                    "⬅️  Back"
                ]
            ).ask()

            if run_by is None or run_by == "⬅️  Back":
                continue

            filters = []
            if run_by == "❌ Failed tests":
                filters = ["--state", "Failed"]
            elif run_by == "☑️  Choose from a list":
                test_cases = get_test_cases()

                if not test_cases:
                    print("\n❌ Could not load the test cases.\n")
                    wait_for_menu()
                    continue

                if not any(tc["has_playwright"] for tc in test_cases):
                    print("\n❌ None of the test cases has a Playwright test linked.\n")
                    wait_for_menu()
                    continue

                choices = [
                    questionary.Choice(
                        title=f"{tc['id']} | {tc['title']}",
                        value=tc["id"],
                        disabled=None if tc["has_playwright"] else "no Playwright test"
                    )
                    for tc in test_cases
                ]

                selected = questionary.checkbox(
                    "Select the tests to run (Space to select, Enter to confirm):",
                    choices=choices
                ).ask()

                if not selected:
                    continue

                for test_id in selected:
                    filters += ["--id", test_id]
            elif run_by == "📁 By area":
                value = questionary.text("Area:").ask()
                if not value:
                    continue
                filters = ["--area", value]
            elif run_by == "👤 By assignee":
                value = questionary.text("Assignee name:").ask()
                if not value:
                    continue
                filters = ["--assignee", value]
            elif run_by == "🔤 By keyword":
                value = questionary.text("Keyword:").ask()
                if not value:
                    continue
                filters = ["--keyword", value]

            mode = questionary.select(
                "Run mode:",
                choices=[
                    "🌐 Real (requires Playwright installed)",
                    "🎭 Simulate (demo mode)"
                ]
            ).ask()

            if mode is None:
                continue

            command = ["run-tests"] + filters
            if mode == "🎭 Simulate (demo mode)":
                command.append("--simulate")

            run_command(command)
            wait_for_menu()

        elif choice == "📦 Test Suites":
            suites_menu()
            
        elif choice == "🗑️  Delete Test Case":
            test_id = questionary.text("Test Case ID (e.g. TC-001):").ask()
            run_command(["delete-test", test_id])
            wait_for_menu()

        elif choice == "📊 Stats":
            run_command(["stats"])
            wait_for_menu()

        elif choice == "📤 Export Test Cases History":
            run_command(["export-tests-history"])
            wait_for_menu()

        elif choice == "⬅️  Back":
            break

def suites_menu():
    """Submenu for test suites."""
    while True:
        clear_screen()
        print("\n📦 Test Suites\n")

        choice = questionary.select(
            "What would you like to do?",
            choices=[
                "▶️  Run a Suite",
                "👁️  View Suites",
                "➕ Create or Edit a Suite",
                "🗑️  Delete a Suite",
                "⬅️  Back"
            ]
        ).ask()

        if choice == "👁️  View Suites":
            run_command(["suites"])
            wait_for_menu()

        elif choice in ("▶️  Run a Suite", "🗑️  Delete a Suite"):
            suites = get_command_json(["suites", "--json"])

            if suites is None:
                print("\n❌ Could not load the suites. Run 'suites' in the terminal to see the error.\n")
                wait_for_menu()
                continue

            if not suites:
                print("\n📦 No suites saved yet. Create one first.\n")
                wait_for_menu()
                continue

            name = questionary.select(
                "Select a suite:",
                choices=[
                    questionary.Choice(
                        title=f"{suite_name} ({len(suite.get('test_ids', []))} tests) — {suite.get('description', '')}",
                        value=suite_name
                    )
                    for suite_name, suite in suites.items()
                ] + [questionary.Choice(title="⬅️  Back", value=False)]
            ).ask()

            if not name:
                continue

            if choice == "▶️  Run a Suite":
                mode = questionary.select(
                    "Run mode:",
                    choices=[
                        "🌐 Real (requires Playwright installed)",
                        "🎭 Simulate (demo mode)"
                    ]
                ).ask()

                if mode is None:
                    continue

                command = ["run-suite", name]
                if mode == "🎭 Simulate (demo mode)":
                    command.append("--simulate")
                run_command(command)
            else:
                run_command(["suite-delete", name])

            wait_for_menu()

        elif choice == "➕ Create or Edit a Suite":
            name = questionary.text("Suite name (an existing name edits that suite):").ask()
            if not name:
                continue

            suites = get_command_json(["suites", "--json"]) or {}
            # Same name rules as the CLI (suite-save): no extra spaces, lowercase, spaces become dashes.
            key = name.strip().lower().replace(" ", "-")
            current = suites.get(key, {})
            current_ids = current.get("test_ids", [])

            description = questionary.text(
                "Description (optional):",
                default=current.get("description", "")
            ).ask()
            if description is None:
                continue

            test_cases = get_test_cases()
            if not test_cases:
                print("\n❌ Could not load the test cases.\n")
                wait_for_menu()
                continue

            selected = questionary.checkbox(
                "Select the tests for this suite (Space to select, Enter to confirm):",
                choices=[
                    questionary.Choice(
                        title=f"{tc['id']} | {tc['title']}",
                        value=tc["id"],
                        checked=tc["id"] in current_ids
                    )
                    for tc in test_cases
                ]
            ).ask()

            if not selected:
                continue

            command = ["suite-save", name, "--description", description]
            for test_id in selected:
                command += ["--id", test_id]

            run_command(command)
            wait_for_menu()

        else:
            break


def history_menu():
    """Submenu for History."""
    while True:
        clear_screen()
        print("\n📜 History\n")

        choice = questionary.select(
            "What would you like to do?",
            choices=[
                "📜 View History",
                "📤 Export History",
                "⬅️  Back"
            ]
        ).ask()

        if choice == "📜 View History":
            run_command(["history"])
            wait_for_menu()

        elif choice == "📤 Export History":
            run_command(["export-history"])
            wait_for_menu()

        elif choice == "⬅️  Back":
            break

def create_pull_request(platform="GitHub"):
    """Interactive flow to create a Pull Request."""

    clear_screen()
    print(f"\n🔀 Create Pull Request — {platform}\n")

    title = questionary.text("PR Title (leave blank to cancel):").ask()
    if not title:
        print("\n❌ PR creation cancelled.\n")
        return

    template_path = ".github/pull_request_template.md"
    if os.path.exists(template_path):
        with open(template_path, "r", encoding="utf-8") as f:
            template = f.read()
    else:
        template = "## Description\n\n## How to Test\n\n## Checklist\n"

    print("\n📝 PR Description (edit the template below):")
    print("💡 Tip: Press Option + Enter (Mac) or Alt + Enter (Windows) when finished.")
    print("─" * 50)
    input("Press Enter to open the description editor...")
    description = questionary.text(
        "Description:",
        default=template,
        multiline=True,
        instruction=""
    ).ask()

    if not description:
        print("\n❌ PR creation cancelled.\n")
        return

    confirm = questionary.select(
        "\nWhat would you like to do?",
        choices=["✅ Create Pull Request", "❌ Cancel"]
    ).ask()

    if confirm == "❌ Cancel":
        print("\n❌ PR creation cancelled.\n")
        return

    current_branch = subprocess.run(
        ["git", "branch", "--show-current"],
        capture_output=True,
        text=True
    ).stdout.strip()

    if current_branch == "main":
        print("\n⚠️  You are on the 'main' branch. Please switch to a feature branch before creating a PR.")
        print("💡 Tip: Run 'git checkout -b feature/your-feature-name' to create a new branch.\n")
        return

    changed_files = get_changed_files()

    if changed_files:
        selected = questionary.checkbox(
            "Select the files to include (Space to select, Enter to confirm):",
            choices=changed_files
        ).ask()

        if selected:
            subprocess.run(["git", "add", "--"] + selected)
            subprocess.run(["git", "commit", "-m", title])
        else:
            next_step = questionary.select(
                "No files selected. What would you like to do?",
                choices=[
                    "⬅️  Cancel and go back (nothing is lost)",
                    "📤 Continue with existing commits only"
                ]
            ).ask()

            if next_step != "📤 Continue with existing commits only":
                print("\n❌ PR creation cancelled.")
                print("💡 Tip: use Space to select files, then Enter to confirm.\n")
                return

    print("\n⏳ Preparing your Pull Request...\n")

    subprocess.run(["git", "push", "--set-upstream", "origin", current_branch])

    if platform == "GitHub":
        result = subprocess.run(
            ["gh", "pr", "create", "--title", title, "--body", description],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            print(f"\n✅ Pull Request created successfully!")
            print(f"🔗 {result.stdout.strip()}\n")
        else:
            print(f"\n❌ Error creating PR: {result.stderr}\n")

    elif platform == "GitLab":
        print("\n⚠️  GitLab integration coming soon.\n")

def pull_requests_menu():
    """Submenu for Pull Requests."""
    while True:
        clear_screen()
        print("\n🔀 Pull Requests\n")

        platform = questionary.select(
            "Select platform:",
            choices=["GitHub", "GitLab", "Bitbucket", "⬅️  Back to main menu"]
        ).ask()

        if platform == "⬅️  Back to main menu":
            return

        if platform == "GitLab":
            print("\n⚠️  GitLab integration coming soon.\n")
            wait_for_menu()
            continue

        if platform == "Bitbucket":
            print("\n⚠️  Bitbucket integration coming soon.\n")
            wait_for_menu()
            continue

        while True:
            clear_screen()
            print(f"\n🔀 Pull Requests — {platform}\n")

            choice = questionary.select(
                "What would you like to do?",
                choices=[
                    "📋 View All PRs",
                    "🔍 Search PRs",
                    "➕ Create Pull Request",
                    "⬅️  Back"
                ]
            ).ask()

            if choice == "📋 View All PRs":
                state = questionary.select(
                    "Show PRs with state:",
                    choices=["🟢 Open", "🔴 Closed", "🟣 Merged", "📋 All"]
                ).ask()

                state_map = {
                    "🟢 Open": "open",
                    "🔴 Closed": "closed",
                    "🟣 Merged": "merged",
                    "📋 All": "all"
                }

                run_command(["search-prs", "--state", state_map[state]])
                wait_for_menu()

            elif choice == "🔍 Search PRs":
                search_by = questionary.select(
                    "Search by:",
                    choices=[
                        "🔤 Title",
                        "👤 Author",
                        "👥 Reviewer",
                        "🔵 State",
                        "⬅️  Back"
                    ]
                ).ask()

                if search_by == "⬅️  Back":
                    continue

                if search_by == "🔤 Title":
                    value = questionary.text("Title (min. 3 characters):").ask()
                    run_command(["search-prs", "--title", value])

                elif search_by == "👤 Author":
                    value = questionary.text("Author username:").ask()
                    run_command(["search-prs", "--author", value])

                elif search_by == "👥 Reviewer":
                    value = questionary.text("Reviewer username:").ask()
                    run_command(["search-prs", "--reviewer", value])

                elif search_by == "🔵 State":
                    value = questionary.select(
                        "Select state:",
                        choices=["🟢 Open", "🔴 Closed", "🟣 Merged", "📋 All"]
                    ).ask()

                    state_map = {
                        "🟢 Open": "open",
                        "🔴 Closed": "closed",
                        "🟣 Merged": "merged",
                        "📋 All": "all"
                    }

                    run_command(["search-prs", "--state", state_map[value]])

                wait_for_menu()

            elif choice == "➕ Create Pull Request":
                create_pull_request(platform)
                wait_for_menu()

            elif choice == "⬅️  Back":
                break

def roadmap_menu():
    """Submenu for Roadmap management."""
    while True:
        clear_screen()
        print("\n🗺️  Roadmap\n")

        choice = questionary.select(
            "What would you like to do?",
            choices=[
                "👁️  View Roadmap",
                "➕ Add Item",
                "🔄 Move Item",
                "✅ Mark as Completed",
                "🗑️  Remove Item",
                "⬅️  Back"
            ]
        ).ask()

        if choice == "👁️  View Roadmap":
            run_command(["roadmap"])
            wait_for_menu()

        elif choice == "➕ Add Item":
            section = questionary.select(
                "Select section:",
                choices=[
                    "🟢 In Progress",
                    "🟡 To Do",
                    "🔴 Backlog"
                ]
            ).ask()

            section_map = {
                "🟢 In Progress": "inprogress",
                "🟡 To Do": "todo",
                "🔴 Backlog": "backlog"
            }

            item = questionary.text("Item description:").ask()
            run_command(["roadmap-add", section_map[section], item])
            wait_for_menu()

        elif choice == "🔄 Move Item":
            item = questionary.text("Item to move (exact text):").ask()
            section = questionary.select(
                "Move to section:",
                choices=[
                    "🟢 In Progress",
                    "🟡 To Do",
                    "🔴 Backlog"
                ]
            ).ask()

            section_map = {
                "🟢 In Progress": "inprogress",
                "🟡 To Do": "todo",
                "🔴 Backlog": "backlog"
            }

            run_command(["roadmap-move", item, section_map[section]])
            wait_for_menu()

        elif choice == "✅ Mark as Completed":
            item = questionary.text("Item to mark as completed (exact text):").ask()
            run_command(["roadmap-complete", item])
            wait_for_menu()

        elif "Remove Item" in choice:
            item = questionary.text("Item to remove (exact text):").ask()
            run_command(["roadmap-remove", item])
            wait_for_menu()

        elif choice == "⬅️  Back":
            break

def choose_cycle(message="Select a cycle:"):
    """Asks the user to pick a test cycle. Returns the cycle, or None."""
    cycles = get_command_json(["cycles", "--json"])

    if cycles is None:
        print("\n❌ Could not load the cycles. Run 'cycles' in the terminal to see the error.\n")
        wait_for_menu()
        return None

    if not cycles:
        print("\n🔄 No test cycles yet. Create one first.\n")
        wait_for_menu()
        return None

    return questionary.select(
        message,
        choices=[
            questionary.Choice(title=f"{c['name']} — {c['progress']}", value=c)
            for c in cycles
        ] + [questionary.Choice(title="⬅️  Back", value=False)]
    ).ask()


def create_cycle_flow():
    """Asks for the name, description and tests of a new cycle, and creates it."""
    name = questionary.text("Cycle name (e.g. Release 2.3):").ask()
    if not name:
        return

    description = questionary.text("Description (optional):").ask()
    if description is None:
        return

    source = questionary.select(
        "Which tests should the cycle include?",
        choices=["📦 From a suite", "☑️  Choose from a list", "🌐 All test cases", "⬅️  Back"]
    ).ask()

    command = ["cycle-create", name, "--description", description]

    if source == "📦 From a suite":
        suites = get_command_json(["suites", "--json"]) or {}
        if not suites:
            print("\n📦 No suites saved yet.\n")
            wait_for_menu()
            return

        suite = questionary.select(
            "Select a suite:",
            choices=list(suites) + [questionary.Choice(title="⬅️  Back", value=False)]
        ).ask()
        if not suite:
            return
        command += ["--suite", suite]

    elif source == "☑️  Choose from a list":
        test_cases = get_test_cases()
        if not test_cases:
            print("\n❌ Could not load the test cases.\n")
            wait_for_menu()
            return

        selected = questionary.checkbox(
            "Select the tests for this cycle (Space to select, Enter to confirm):",
            choices=[
                questionary.Choice(title=f"{tc['id']} | {tc['title']}", value=tc["id"])
                for tc in test_cases
            ]
        ).ask()
        if not selected:
            return
        for test_id in selected:
            command += ["--id", test_id]

    elif source != "🌐 All test cases":
        return

    run_command(command)
    wait_for_menu()


def record_results_flow(name):
    """Lets the user record results in a cycle, one test at a time, until they choose Done."""
    while True:
        clear_screen()
        cycles = get_command_json(["cycles", "--json"]) or []
        cycle = next((c for c in cycles if c["name"] == name), None)

        if cycle is None:
            print("\n❌ Could not load the cycle.\n")
            wait_for_menu()
            return

        print(f"\n✏️  Recording results in '{name}' — {cycle['progress']}\n")

        test_id = questionary.select(
            "Select a test:",
            choices=[
                questionary.Choice(title=f"{r['icon']} {r['id']} | {r['title']}", value=r["id"])
                for r in cycle["results"]
            ] + [questionary.Choice(title="✅ Done", value=False)]
        ).ask()
        if not test_id:
            return

        # Same results as CYCLE_STATUSES in agent/cycles.py.
        status = questionary.select(
            "Result:",
            choices=["Passed", "Failed", "Blocked", "Not Run", "⬅️  Back"]
        ).ask()
        if status in (None, "⬅️  Back"):
            continue

        note = questionary.text("Note (optional, e.g. the bug number):").ask()
        if note is None:
            continue

        run_command(["cycle-mark", name, test_id, status, "--note", note])


def cycles_menu():
    """Submenu for test cycles."""
    while True:
        clear_screen()
        print("\n🔄 Test Cycles\n")

        choice = questionary.select(
            "What would you like to do?",
            choices=[
                "👁️  View Cycles",
                "➕ Create a Cycle",
                "📋 Show a Cycle",
                "✏️  Record Results",
                "▶️  Run Automated Tests",
                "⬅️  Back"
            ]
        ).ask()

        if choice == "👁️  View Cycles":
            run_command(["cycles"])
            wait_for_menu()

        elif choice == "➕ Create a Cycle":
            create_cycle_flow()

        elif choice == "📋 Show a Cycle":
            cycle = choose_cycle()
            if cycle:
                run_command(["cycle-show", cycle["name"]])
                wait_for_menu()

        elif choice == "✏️  Record Results":
            cycle = choose_cycle()
            if cycle:
                record_results_flow(cycle["name"])

        elif choice == "▶️  Run Automated Tests":
            cycle = choose_cycle()
            if not cycle:
                continue

            mode = questionary.select(
                "Run mode:",
                choices=[
                    "🌐 Real (requires Playwright installed)",
                    "🎭 Simulate (demo mode)"
                ]
            ).ask()
            if mode is None:
                continue

            command = ["cycle-run", cycle["name"]]
            if mode == "🎭 Simulate (demo mode)":
                command.append("--simulate")

            run_command(command)
            wait_for_menu()

        else:
            break

def main():
    while True:
        clear_screen()
        print("\n🤖 QA Agent\n")

        choice = questionary.select(
            "What would you like to do?",
            choices=[
                "📋 Test Cases",
                "🔄 Test Cycles",
                "🗺️  Roadmap",
                "📜 History",
                "🤖 Ask AI",
                "🔀 Pull Requests",
                "🩺 Check Installation",
                "❌ Exit"
            ]
        ).ask()

        if choice == "📋 Test Cases":
            test_cases_menu()

        elif choice == "🔄 Test Cycles":
            cycles_menu()

        elif choice == "🗺️  Roadmap":
            roadmap_menu()

        elif choice == "📜 History":
            history_menu()

        elif choice == "🤖 Ask AI":
            ai_menu()

        elif choice == "🔀 Pull Requests":
            pull_requests_menu()
        
        elif choice == "🩺 Check Installation":
            run_command(["doctor"])
            wait_for_menu()

        elif choice == "❌ Exit":
            print("\n👋 Goodbye!\n")
            break

def ai_menu():
    """Submenu for AI features."""
    while True:
        clear_screen()
        print("\n🤖 Ask AI\n")

        choice = questionary.select(
            "What would you like to do?",
            choices=[
                "💬 Ask a Question",
                "🔄 Ask Again (ignore saved answers)",
                "🧹 Clear Saved Answers",
                "⬅️  Back"
            ]
        ).ask()

        if choice == "💬 Ask a Question":
            question = questionary.text("What would you like to ask?").ask()
            if question:
                run_command(["ask", question])
            wait_for_menu()

        elif choice == "🔄 Ask Again (ignore saved answers)":
            question = questionary.text("What would you like to ask?").ask()
            if question:
                run_command(["ask", question, "--no-cache"])
            wait_for_menu()

        elif choice == "🧹 Clear Saved Answers":
            run_command(["clear-cache"])
            wait_for_menu()

        else:
            break

if __name__ == "__main__":
    main()