"""The project wizard: "Fill in later" goes on (dead-end audit r5 S6), and no button of any of its pages raises.

Before: Start page, a preset with placeholders (the default "Development"), "Fill in later" in its form -
PlaceholderForm.values() is None for that, wizard.py did dict(None): a TypeError in the slot, the wizard stayed on
the page and nothing was said. The second test presses every button of every page once (dialogs answered or
cancelled) and fails on any exception a slot raised."""
import sys
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QDialog, QFileDialog, QInputDialog, QMenu, QWizard  # noqa: E402

from sandbox_ai_app import backend, preset_gallery, widgets  # noqa: E402
from sandbox_ai_app import board as B  # noqa: E402
from test_wizard import walk, wizard  # noqa: E402,F401


def with_placeholders(page):
    """The Start page's choice set to a preset that leaves something to fill in; that preset."""
    for index in range(page.preset.count()):
        page.preset.setCurrentIndex(index)
        preset = page.chosen_preset()
        if preset is not None and preset.placeholders:
            return preset
    pytest.skip("no preset with placeholders in this sandbox-ai")


def test_fill_in_later_goes_on_with_every_placeholder_left(wizard, tmp_path, monkeypatch):  # noqa: F811
    project = tmp_path / "project"
    project.mkdir()
    wizard.folder_page.path.edit.setText(str(project))
    walk(wizard, wizard.folder_page, wizard.agent_page)
    page = wizard.start_page
    page.initializePage()
    preset = with_placeholders(page)
    asked = []

    def later(form, *args):
        asked.append(type(form).__name__)
        form.fill_later()  # (the form's own button)
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(widgets, "exec_dropped", later)
    assert page.validatePage(), "Fill in later: the wizard goes on"
    assert asked == ["PlaceholderForm"] and wizard.board is not None
    assert page.validatePage() and asked == ["PlaceholderForm"], "Back and Next again does not ask once more"
    assert page.values is None and page.values_for == preset.key


def test_the_other_callers_of_the_form_take_fill_in_later(qapp, monkeypatch):
    """PlaceholderForm.values() is None for "Fill in later": every caller reads it as nothing filled in."""
    import ast
    from pathlib import Path
    bad = []
    for path in sorted(Path(preset_gallery.__file__).parent.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("dict", "list", "len", "sorted") \
                    and node.args and "form.values()" in ast.unparse(node.args[0]) \
                    and " or " not in ast.unparse(node.args[0]):
                bad.append(f"{path.name}:{node.lineno}: {ast.unparse(node)[:80]}")
    assert bad == []


def test_every_button_of_every_wizard_page_is_pressed_without_an_exception(wizard, qapp, tmp_path, monkeypatch):  # noqa: F811
    raised = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, value, trace: raised.append(f"{kind.__name__}: {value}"))
    from sandbox_ai_app import applog
    real_log = applog.log
    monkeypatch.setattr(applog, "log", lambda level, where, text, *a, **k: (
        raised.append(text[:300]) if level == "ERROR" and "Traceback" in str(text) else None,
        real_log(level, where, text, *a, **k))[1])

    def waited(form, *args):  # (the preset's form: Fill in later; any other dialog: cancelled)
        if isinstance(form, preset_gallery.PlaceholderForm):
            form.fill_later()
            return QDialog.DialogCode.Accepted
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(widgets, "exec_dropped", lambda shown, *args: None if isinstance(shown, QMenu)
                        else waited(shown))
    monkeypatch.setattr(QDialog, "exec", lambda dialog, *args: waited(dialog))
    monkeypatch.setattr(QMenu, "exec", lambda menu, *args, **kw: None)
    monkeypatch.setattr(widgets, "confirm", lambda *a, **k: False)
    monkeypatch.setattr(widgets, "inform", lambda *a, **k: None)
    monkeypatch.setattr(widgets, "warn", lambda *a, **k: None)
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **k: ("", False)))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("", False)))
    for name in ("getOpenFileName", "getSaveFileName", "getOpenFileNames"):
        monkeypatch.setattr(QFileDialog, name, staticmethod(lambda *args, **kw: ("", "")))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *args, **kw: ""))
    project = tmp_path / "project"
    project.mkdir()
    wizard.folder_page.path.edit.setText(str(project))
    wizard.show()

    def settle(seconds=0.05):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            qapp.processEvents()
            time.sleep(0.005)

    pressed, seen = 0, set()
    own = {wizard.button(which) for which in (QWizard.WizardButton.BackButton, QWizard.WizardButton.CancelButton,
                                             QWizard.WizardButton.FinishButton, QWizard.WizardButton.CommitButton)}
    for _step in range(len(wizard.pageIds()) + 2):
        page = wizard.currentPage()
        if page is None or wizard.currentId() in seen:
            break
        seen.add(wizard.currentId())
        if page is wizard.start_page:
            with_placeholders(page)
        for index in range(len(page.findChildren(QAbstractButton))):
            buttons = page.findChildren(QAbstractButton)
            if index >= len(buttons):
                break
            button = buttons[index]
            if not button.isVisibleTo(wizard) or not button.isEnabled() or button in own:
                continue
            pressed += 1
            where = f"{type(page).__name__}: {(button.text() or button.toolTip())[:50]!r}"
            before = len(raised)
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            settle()
            for top in QApplication.topLevelWidgets():  # (what it opened is closed again)
                if top is not wizard and top.isVisible() and isinstance(top, QDialog):
                    top.reject()
            assert raised[before:] == [], where
            if wizard.currentPage() is not page:
                break
        if wizard.currentPage() is page:
            nexts = wizard.button(QWizard.WizardButton.NextButton)
            if not nexts.isVisible() or not nexts.isEnabled():
                break
            before = len(raised)
            QTest.mouseClick(nexts, Qt.MouseButton.LeftButton)
            settle(0.2)
            assert raised[before:] == [], f"{type(page).__name__}: Next"
    assert raised == []
    assert pressed >= 20 and len(seen) >= 5, (pressed, [type(wizard.page(i)).__name__ for i in seen])
