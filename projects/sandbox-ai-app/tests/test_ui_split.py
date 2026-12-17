"""ui.py was one module of 16000 lines; its code is in the ui_*.py modules since 0.2.83 (code maintenance, no change of
behaviour). What must stay as it was: every name is still ui.NAME (callers, tests), a patch of ui.NAME (the tests
replace background, ask_first, ... for a while) still reaches the code that moved, the MRO of the two classes that
became mixins has no method twice, and a lazy page is still not imported with the window's module."""
import ast
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import ui, ui_hooks  # noqa: E402

PACKAGE = Path(__file__).resolve().parents[1] / "sandbox_ai_app"
NEW = sorted(path for path in PACKAGE.glob("ui_*.py") if path.name != "ui_hooks.py")
# What a test of the app replaces in ui: functions looked up in ui at each call (ui_hooks), constants and classes
# read with late("NAME") where the moved code uses them.
FUNCTIONS = ("background", "ask_first", "inform", "warn", "short_notice", "confirm", "fill", "report")
LATE = ("REMOTE_SHOWN_SECONDS", "AUTO_CLOSE_MS", "QUIT_WAIT", "LAZY_STEP", "LAZY_START", "LAZY_BUSY",
        "DeviceDialog", "WorkspaceDialog", "LimitsDialog", "NetworkDialog")


def defined(path):
    """The names a module defines at its top level (classes, functions, assignments)."""
    names = set()
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(x.id for target in node.targets for x in ast.walk(target) if isinstance(x, ast.Name))
    return names


def test_ui_has_every_name_of_the_modules_its_code_moved_to():
    import importlib
    missing = []
    for path in NEW:
        module = importlib.import_module(f"sandbox_ai_app.{path.stem}")
        for name in defined(path):
            if getattr(ui, name, None) is not getattr(module, name):
                missing.append(f"{path.name}: {name}")
    assert not missing, missing


@pytest.mark.parametrize("name", FUNCTIONS)
def test_a_patch_of_a_function_of_ui_reaches_the_moved_code(name, monkeypatch):
    seen = []
    monkeypatch.setattr(ui, name, lambda *a, **k: seen.append((a, k)) or "patched")
    assert getattr(ui_hooks, name)(1, key=2) == "patched" and seen == [((1,), {"key": 2})]
    import importlib
    for path in NEW:
        module = importlib.import_module(f"sandbox_ai_app.{path.stem}")
        if name in vars(module) and name != "report":
            assert vars(module)[name] is getattr(ui_hooks, name), f"{path.name} has its own {name}"


@pytest.mark.parametrize("name", LATE)
def test_a_patch_of_a_constant_or_class_of_ui_is_read_by_the_moved_code(name, monkeypatch):
    marker = object()
    monkeypatch.setattr(ui, name, marker)
    assert ui_hooks.late(name) is marker
    users = [path.name for path in NEW if f'late("{name}")' in path.read_text()]
    assert users, f"no module reads {name} through late(): its patch would reach nothing"


def test_no_moved_module_reads_a_patched_name_of_ui_from_its_own_globals():
    """A name the tests patch is not imported or used bare in ui_*.py (the patch would not reach it)."""
    found = []
    for path in NEW:
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module in ("widgets", "short_notices"):
                found += [f"{path.name}: from .{node.module} import {a.name}" for a in node.names if a.name in FUNCTIONS]
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in LATE:
                found.append(f"{path.name}:{node.lineno}: {node.id} read as a global")
    assert not found, found


def test_no_method_is_defined_twice_in_the_classes_of_the_split_windows():
    for cls in (ui.MainWindow, ui.SandboxesPage):
        seen = {}
        for base in cls.__mro__:
            if not base.__module__.startswith("sandbox_ai_app.ui"):
                continue
            for name, value in vars(base).items():
                if callable(value) and not name.startswith("__"):
                    assert name not in seen, f"{cls.__name__}.{name} is in {seen[name]} and in {base.__name__}"
                    seen[name] = base.__name__
        assert cls.__mro__[0] is cls and cls.__mro__[1].__name__.endswith("Mixin")


def test_importing_ui_does_not_load_the_pages_that_are_made_after_the_first_paint():
    code = ("import sys; import sandbox_ai_app.ui; "
            "late = [m for m in ('files_page', 'hosts_page', 'kits_page', 'images_page', 'activity_page', "
            "'traffic_page', 'credentials_page', 'prompts_page', 'mcp_copy_view') if 'sandbox_ai_app.' + m in sys.modules]; "
            "print(late)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         env={"PYTHONPATH": str(PACKAGE.parent), "QT_QPA_PLATFORM": "offscreen",
                              "LD_LIBRARY_PATH": __import__("os").environ.get("LD_LIBRARY_PATH", ""),
                              "HOME": str(PACKAGE)}).stdout
    assert out.strip() == "[]", out


def test_no_ui_module_imports_ui_when_it_loads():
    """ui.py imports them: one that imported ui back at its top would be a cycle (ui_hooks looks ui up when called)."""
    for path in sorted(PACKAGE.glob("ui_*.py")):
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                assert node.module != "ui", f"{path.name} imports ui at its top"
            if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module is None:
                assert "ui" not in [a.name for a in node.names], f"{path.name} imports ui at its top"
