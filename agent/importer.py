import os

import click

"""Reads test cases from a CSV file with one row per step (like the Azure DevOps export)."""

import csv
import click
import pytest
from openpyxl import Workbook

# Default column names, the same as the Azure DevOps export.
# Each team can change them with "import_columns" in config.json.
DEFAULT_COLUMNS = {
    "id": "ID",
    "title": "Title",
    "area": "Area Path",
    "assigned_to": "Assigned To",
    "state": "State",
    "step_action": "Step Action",
    "step_expected": "Step Expected",
}

# Without these columns, there is nothing to import.
REQUIRED_COLUMNS = ["title", "step_action"]


def detect_delimiter(sample):
    """Returns the column separator used in the file: ',' or ';'."""
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;").delimiter
    except csv.Error:
        return ","


def cell(row, columns, key):
    """Returns the value of one column in a row, as text, without extra spaces."""
    value = row.get(columns[key])
    return "" if value is None else str(value).strip()

def next_test_id(existing_ids):
    """Returns the next free I in the TC-001 format."""
    numbers = [
        int(test_id[3:]) for test_id in existing_ids
        if test_id.upper().startswith("TC-") and test_id[3:].isdigit()
    ]
    return f"TC-{max(numbers, default=0) + 1:03d}"

def plan_import(parsed, existing_test_cases, valid_states):
    """Decides what to do with each test case read from the file.
    Returns (to_add, skipped, invalid)."""
    states = {state.lower(): state for state in valid_states}
    taken = {tc["id"].upper() for tc in existing_test_cases}
    used_ids = [tc["id"] for tc in existing_test_cases]

    to_add, skipped, invalid, needs_id = [], [], [], []

    for tc in parsed:
        label = f"Line {tc['line']} | {tc['title']}"

        if not tc["steps"]:
            invalid.append(f"{label}: no steps")
            continue

        state = states.get(tc["state"].lower())
        if state is None:
            invalid.append(f"{label}: invalid state '{tc['state']}'")
            continue

        record = {
            "id": tc["id"],
            "work_item_type": "Test Case",
            "title": tc["title"],
            "area_path": tc["area_path"],
            "assigned_to": tc["assigned_to"],
            "state": state,
            "playwright_file": "",
            "steps": tc["steps"],
        }

        if tc["id"]:
            if tc["id"].upper() in taken:
                skipped.append(f"{tc['id']} | {tc['title']}: already exists")
                continue
            taken.add(tc["id"].upper())
            used_ids.append(tc["id"])
        else:
            needs_id.append(record)

        to_add.append(record)

    for record in needs_id:
        record["id"] = next_test_id(used_ids)
        used_ids.append(record["id"])

    return to_add, skipped, invalid

def read_csv_rows(path):
    """Reads a CSV file. Returns (column names, rows)."""
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        reader = csv.DictReader(f, delimiter=detect_delimiter(sample))
        rows = list(reader)
        return reader.fieldnames or [], rows


def read_xlsx_rows(path, sheet=None):
    """Reads one sheet of an Excel file (the first one, by default). Returns (column names, rows)."""
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise click.ClickException(
            "Reading .xlsx files needs openpyxl. Install it with: pip install -r requirements.txt"
        )

    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception:
        raise click.ClickException(
            "Could not read the Excel file. Make sure it is a .xlsx file (old .xls files are not supported)."
        )

    try:
        if sheet:
            if sheet not in workbook.sheetnames:
                raise click.ClickException(
                    f"Sheet '{sheet}' not found. Available sheets: {', '.join(workbook.sheetnames)}"
                )
            worksheet = workbook[sheet]
        else:
            worksheet = workbook.worksheets[0]

        lines = worksheet.iter_rows(values_only=True)
        header = next(lines, None)
        if header is None:
            return [], []

        fieldnames = ["" if name is None else str(name).strip() for name in header]
        rows = [dict(zip(fieldnames, line)) for line in lines]
        return fieldnames, rows
    finally:
        workbook.close()


def parse_rows(fieldnames, rows, columns):
    """Turns the rows of a spreadsheet into test cases. Returns (test_cases, problems)."""
    test_cases = []
    problems = []
    current = None

    missing = [columns[key] for key in REQUIRED_COLUMNS if columns[key] not in fieldnames]
    if missing:
        return [], [f"Missing columns: {', '.join(missing)}"]

    for line_number, row in enumerate(rows, start=2):
        title = cell(row, columns, "title")
        action = cell(row, columns, "step_action")

        if title:
            current = {
                "id": cell(row, columns, "id"),
                "title": title,
                "area_path": cell(row, columns, "area"),
                "assigned_to": cell(row, columns, "assigned_to"),
                "state": cell(row, columns, "state") or "Active",
                "steps": [],
                "line": line_number,
            }
            test_cases.append(current)
        elif not action:
            continue
        elif current is None:
            problems.append(f"Line {line_number}: step without a test case above it")
            continue

        if action:
            current["steps"].append({
                "step": len(current["steps"]) + 1,
                "action": action,
                "expected": cell(row, columns, "step_expected"),
            })

    return test_cases, problems


def parse_file(path, columns, sheet=None):
    """Reads test cases from a .csv or .xlsx file. Returns (test_cases, problems)."""
    extension = os.path.splitext(path)[1].lower()

    if extension == ".xlsx":
        fieldnames, rows = read_xlsx_rows(path, sheet)
    elif extension == ".csv":
        fieldnames, rows = read_csv_rows(path)
    else:
        raise click.ClickException(f"Unsupported file type '{extension}'. Use a .csv or .xlsx file.")

    return parse_rows(fieldnames, rows, columns)

# --- Excel files ---

def write_xlsx(tmp_path, sheets):
    """Writes an Excel file with the given sheets ({name: rows}) and returns its path."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, rows in sheets.items():
        worksheet = workbook.create_sheet(name)
        for row in rows:
            worksheet.append(row)

    path = tmp_path / "import.xlsx"
    workbook.save(path)
    return path


XLSX_HEADER = ["ID", "Title", "Step Action", "Step Expected", "State"]


def test_reads_xlsx_files(tmp_path):
    path = write_xlsx(tmp_path, {"Tests": [
        XLSX_HEADER,
        ["TC-101", "Login", "Open the login page", "Login page is shown", "Active"],
        [None, None, "Enter valid credentials", "User is logged in", None],
    ]})

    test_cases, problems = parse_file(str(path), DEFAULT_COLUMNS)

    assert problems == []
    assert test_cases[0]["title"] == "Login"
    assert len(test_cases[0]["steps"]) == 2


def test_xlsx_numbers_become_text(tmp_path):
    path = write_xlsx(tmp_path, {"Tests": [
        XLSX_HEADER,
        [101, "Login", "Open the login page", "Login page is shown", "Active"],
    ]})

    test_cases, _ = parse_file(str(path), DEFAULT_COLUMNS)

    assert test_cases[0]["id"] == "101"


def test_reads_the_first_sheet_by_default(tmp_path):
    path = write_xlsx(tmp_path, {
        "Smoke": [XLSX_HEADER, ["TC-101", "Login", "Open the page", "Page shown", "Active"]],
        "Regression": [XLSX_HEADER, ["TC-201", "Checkout", "Pay", "Paid", "Active"]],
    })

    test_cases, _ = parse_file(str(path), DEFAULT_COLUMNS)

    assert test_cases[0]["id"] == "TC-101"


def test_reads_another_sheet_with_sheet_option(tmp_path):
    path = write_xlsx(tmp_path, {
        "Smoke": [XLSX_HEADER, ["TC-101", "Login", "Open the page", "Page shown", "Active"]],
        "Regression": [XLSX_HEADER, ["TC-201", "Checkout", "Pay", "Paid", "Active"]],
    })

    test_cases, _ = parse_file(str(path), DEFAULT_COLUMNS, sheet="Regression")

    assert test_cases[0]["id"] == "TC-201"


def test_unknown_sheet_lists_the_available_ones(tmp_path):
    path = write_xlsx(tmp_path, {"Smoke": [XLSX_HEADER]})

    with pytest.raises(click.ClickException) as error:
        parse_file(str(path), DEFAULT_COLUMNS, sheet="Nope")

    assert "Available sheets: Smoke" in error.value.message


def test_unsupported_file_types_are_refused(tmp_path):
    path = tmp_path / "import.txt"
    path.write_text("Title\nLogin\n", encoding="utf-8")

    with pytest.raises(click.ClickException) as error:
        parse_file(str(path), DEFAULT_COLUMNS)

    assert "Unsupported file type '.txt'" in error.value.message