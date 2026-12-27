"""No greyed button or field without its reason, window-wide (dead-end audit r5 S14, its rest in round 7).

Every page of the real window is shown in turn (an empty home: nothing selected, nothing running - the state in
which most of a page is greyed), and every button and field of it that is shown and disabled says why in its tooltip.
EXEMPT names what may stay silent, each with its reason; an entry that no page shows greyed any more fails too (the
list only says what is true). The Settings dialog has its own scan (test_r5_greyed_reasons); here also the two the
audit named outside the window's pages: Settings › Privacy (Choose…, Save) and Duplicate session's "…".
Offscreen, real classes.
"""
import re

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit, QPlainTextEdit, QTabBar, QTextEdit)

from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests

KINDS = (QAbstractButton, QLineEdit, QComboBox, QAbstractSpinBox, QPlainTextEdit, QTextEdit)
# (page, the widget's name as named() gives it): why it may be greyed without a tooltip of its own.
EXEMPT = {
}


# A reason that names what one click from here can do (an update, a setting, a page, a project to open, the unlock, a
# command): such a widget must carry that click (widgets.set_enabled(fix=...)) - audit r8: the round-7 scan took any
# tooltip as a reason, so a reason whose fix exists passed while greyed (A8-9, A8-19, A8-24).
FIXABLE = re.compile(r"update it\b|Settings ?[›>]|[Oo]pen a project|on the [A-Z][\w &]+ page|Credentials ›|"
                     r"\bUnlock\b|\(sandbox-ai [a-z]")
# (page, the widget's name): why its reason names a fix the widget cannot run from here.
FIXLESS = {
}


def named(widget):
    text = widget.text() if isinstance(widget, QAbstractButton) else ""
    return (text or widget.objectName() or widget.accessibleName() or type(widget).__name__).strip()


def silent(root):
    """The names of ROOT's shown, disabled buttons and fields that say nothing about why."""
    found = []
    for widget in root.findChildren(QtWidgets.QWidget):
        if not isinstance(widget, KINDS) or widget.isEnabled() or not widget.isVisibleTo(root):
            continue
        if widget.objectName().startswith("qt_") or isinstance(widget.parentWidget(), (QTabBar, QAbstractSpinBox,
                                                                                         QComboBox)):
            continue  # (Qt's own parts: a tab row's arrows, a spin box's or an editable combo's line)
        parent = widget.parentWidget()
        if parent is not None and not parent.isEnabled():
            continue  # (its group is off as a whole: the group says it)
        if not widget.toolTip().strip():
            found.append(named(widget))
    return found


def unfixed(root):
    """The names (with their reasons) of ROOT's shown, disabled buttons whose reason names a fix they do not run."""
    from sandbox_ai_app import widgets
    found = []
    for widget in root.findChildren(QAbstractButton):
        if widget.isEnabled() or not widget.isVisibleTo(root) or widget.objectName().startswith("qt_"):
            continue
        parent = widget.parentWidget()
        if parent is not None and not parent.isEnabled() or isinstance(parent, QTabBar):
            continue
        if FIXABLE.search(widget.toolTip()) and widgets.fix_of(widget) is None:
            found.append((named(widget), widget.toolTip().strip()[:160]))
    return found


def test_every_greyed_button_and_field_of_every_page_says_why(window, qapp, wait):  # noqa: F811
    left, met, fixless, fixless_met = {}, set(), {}, set()
    for key in list(window.keys):
        window.show_page(key, raise_window=False)
        for _ in range(3):
            qapp.processEvents()
        wait(lambda: False, 0.4)  # (the page's first reads come back)
        page = window.built(key)
        if page is None:
            continue
        for name in silent(page):
            if (key, name) in EXEMPT:
                met.add((key, name))
            else:
                left.setdefault(key, []).append(name)
        for name, why in unfixed(page):
            if (key, name) in FIXLESS:
                fixless_met.add((key, name))
            else:
                fixless.setdefault(key, []).append(f"{name}: {why}")
    assert not left, "greyed without a reason (a tooltip that says why, or a fix on its click):\n" + "\n".join(
        f"  {key}: {sorted(set(names))}" for key, names in left.items())
    stale = sorted(set(EXEMPT) - met)
    assert not stale, f"exempt, and not greyed without a reason (any more): {stale}"
    assert not fixless, "greyed with a reason that names its fix, and no click that does it:\n" + "\n".join(
        f"  {key}: {sorted(set(names))}" for key, names in fixless.items())
    stale = sorted(set(FIXLESS) - fixless_met)
    assert not stale, f"listed as fixless, and not greyed so (any more): {stale}"


def test_the_scan_finds_a_reason_whose_fix_is_not_wired(qapp):
    """The scan itself: a button greyed with "update it" and fix=False is found; with its fix it is not."""
    from sandbox_ai_app import widgets
    root = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(root)
    plain, wired = QtWidgets.QPushButton("A"), QtWidgets.QPushButton("B")
    layout.addWidget(plain)
    layout.addWidget(wired)
    widgets.set_enabled(plain, False, "Open a project first.", fix=False)
    widgets.set_enabled(wired, False, "Open a project first.", fix=lambda: None)
    root.show()
    assert [name for name, _ in unfixed(root)] == ["A"]
    root.close()
    root.deleteLater()


def test_privacy_and_duplicate_session_say_why(window, qapp, wait):  # noqa: F811
    from sandbox_ai_app import session_state_dialogs, settings
    dialog = settings.SettingsDialog(window.sai, window)
    dialog.show()
    for index in range(dialog.tabs.count()):
        if "rivacy" in dialog.tabs.tabText(index):
            dialog.tabs.setCurrentIndex(index)
    wait(lambda: False, 1.0)
    assert not silent(dialog.tabs.currentWidget()), silent(dialog.tabs.currentWidget())
    dialog.close()
    dialog.deleteLater()
    one = session_state_dialogs.DuplicateDialog(window, window.sai, "web1", workspace="/srv/w")
    one.show()
    wait(lambda: False, 0.5)
    assert not silent(one), silent(one)
    # (the audit's "…": the other folder's field and its button are greyed as one, and the field says for which
    # choice they are)
    assert not one.folders.other_path.isEnabled() and "Another folder" in one.folders.other_path.toolTip()
    one.folders.other.setChecked(True)
    assert one.folders.other_path.isEnabled() and not one.folders.other_path.toolTip()
    assert "A copy of its files" in one.folders.copy_path.toolTip()
    one.close()
    one.deleteLater()
