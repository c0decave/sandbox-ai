"""Weekly bug-class review 2026-12-27, R3-B (GC x app): scans that hold the patterns fixed there, so a new site of
one fails here (no Qt needed).

- B11/B12: a copy, move or delete of the Files page names its budget (limit=/entries=, read when it runs - not
  copy_entry's defaults, bound when files.py was imported) and catches files.OverBudget: the human is offered to go
  on without the limit. Only a copy whose small budget is its purpose (a file handed to another program) is exempt.
- B6: every process the backend holds in SandboxAI._processes reads _closing when it is added: one begun while the
  app closes its commands is ended at once (an ARTEX console's ssh -N outlived the app)."""
import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "sandbox_ai_app"
BUDGETED = {"copy_entry", "move_entry", "delete_entry"}
# (file, function): a budget that is the operation's purpose, not a refusal to offer a way past
EXEMPT = {("files_page_05_menus.py", "copy_for_system_browser")}


def functions(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def calls_in(function, names):
    for node in ast.walk(function):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in names:
            yield node


def catches(function, name):
    for node in ast.walk(function):
        if isinstance(node, ast.ExceptHandler) and node.type is not None:
            for part in ast.walk(node.type):
                if isinstance(part, ast.Attribute) and part.attr == name or isinstance(part, ast.Name) and part.id == name:
                    return True
    return False


def budget_sites(paths):
    """[(file, line, function, problem)] of every budgeted file operation that does not offer a way past its limit."""
    found = []
    for path in paths:
        tree = ast.parse(path.read_text())
        inner = {id(node) for f in functions(tree) for node in ast.walk(f) if node is not f and isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef))}
        for function in functions(tree):
            if id(function) in inner:
                continue  # (an inner function is looked at as a part of the one it is in)
            for call in calls_in(function, BUDGETED):
                if (path.name, function.name) in EXEMPT:
                    continue
                words = {keyword.arg for keyword in call.keywords}
                problems = [word for word in ("entries",) if word not in words]
                if call.func.attr != "delete_entry" and "limit" not in words:
                    problems.append("limit")
                if not catches(function, "OverBudget"):
                    problems.append("no except files.OverBudget")
                if problems:
                    found.append((path.name, call.lineno, function.name, ", ".join(problems)))
    return found


def test_every_budgeted_file_operation_of_the_files_page_offers_a_way_past_its_limit():
    paths = sorted(PACKAGE.glob("files_page*.py"))
    assert len(paths) >= 6
    found = budget_sites(paths)
    assert not found, "a copy, move or delete that stops at its budget with nothing to press:\n" + "\n".join(
        f"{file}:{line} {function}: {problem}" for file, line, function, problem in found)


def test_the_budget_scan_sees_a_site_without_its_offer(tmp_path):
    bad = tmp_path / "files_page_99.py"
    bad.write_text("def work():\n    files.copy_entry(a, b, c)\n\n\ndef good():\n    try:\n"
                   "        files.copy_entry(a, b, c, limit=1, entries=2)\n    except files.OverBudget:\n        pass\n")
    assert budget_sites([bad]) == [("files_page_99.py", 2, "work", "entries, limit, no except files.OverBudget")]


def held_processes_without_the_closing_check(source):
    """[line] of every `self._processes.add(...)` whose function never reads self._closing."""
    found = []
    for function in functions(ast.parse(source)):
        adds = [node for node in ast.walk(function) if isinstance(node, ast.Call) and isinstance(
            node.func, ast.Attribute) and node.func.attr == "add" and isinstance(node.func.value, ast.Attribute)
            and node.func.value.attr == "_processes"]
        reads = any(isinstance(node, ast.Attribute) and node.attr == "_closing" for node in ast.walk(function))
        if adds and not reads:
            found += [node.lineno for node in adds]
    return found


def test_every_process_the_backend_holds_is_ended_when_it_begins_while_the_app_closes():
    for path in sorted(PACKAGE.glob("backend*.py")):
        found = held_processes_without_the_closing_check(path.read_text())
        assert not found, f"{path.name}: a process held without the closing check at lines {found}"
    assert held_processes_without_the_closing_check(
        "def open(self):\n    p = 1\n    self._processes.add(p)\n") == [3]
