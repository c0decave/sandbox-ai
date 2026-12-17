"""A test that installs the dialogs' rule (widgets.fitting_dialogs patches QDialog and QMessageBox for the process) does
not leave it to the tests after it (0.2.83: test_details_window's size check failed after test_dialog_sizes). The pair
below runs in this order: the first installs the rule and leaves it, the second finds none."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QDialog, QMessageBox  # noqa: E402

from sandbox_ai_app import widgets  # noqa: E402


def rules():
    return [getattr(cls.showEvent, "fits", False) for cls in (QDialog, QMessageBox)] + \
        [getattr(QDialog.hideEvent, "fits", False)]


def test_a_test_installs_the_rule_and_does_not_take_it_back(qapp):
    assert rules() == [False, False, False], "no rule at the start of a test"
    widgets.fitting_dialogs()
    assert rules() == [True, True, True]


def test_the_next_test_starts_without_it(qapp):
    assert rules() == [False, False, False]


def test_every_test_starts_with_qts_own_show_and_hide_of_a_dialog(qapp):
    """Not only the rule: the [x] of window_close_controls patches showEvent too. Installed by a test module as it was
    imported (test_close_controls, test_minimize_windows), it stayed for every test of the run - the margin it makes
    without the rule that sizes for it: the Add agent dialog's reason was cut (70 px needed, 48 had; app part 4 of the
    0.2.83 run). Every test starts with Qt's own methods."""
    import conftest
    for cls, name, own in conftest.QT_DIALOG_METHODS:
        assert getattr(cls, name) is own, (cls.__name__, name)
    assert not getattr(QDialog.showEvent, "closeControls", False)


def test_no_test_module_patches_the_dialogs_as_it_is_imported():
    """A patch of the dialogs belongs in a test or a fixture (the conftest takes it back after each test), never at
    a module's top level, where it runs at collection - before every test of the run."""
    import ast
    from pathlib import Path
    patches = {"fitting_dialogs", "window_close_controls"}
    found = []
    for path in sorted(Path(__file__).parent.glob("*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            for call in (n for n in ast.walk(node) if isinstance(n, ast.Call)) \
                    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else ():
                name = getattr(call.func, "attr", None) or getattr(call.func, "id", None)
                if name in patches:
                    found.append(f"{path.name}:{call.lineno}: {name}() at import")
    assert not found, "\n".join(found)
