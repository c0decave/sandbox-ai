"""Every dialog of the app's own can be used from the keyboard (round 2, 2026-11-22, the user's rule for every page
and dialog): it has a default button - Enter presses it - and Esc closes it (Cancel, Close). The dialogs as
test_dialog_sizes makes them (dialogs, more_dialogs: every dialog class with realistic content), shown as the app
shows them (widgets.fitting_dialogs), in English and German."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from shiboken6 import isValid  # noqa: E402

from sandbox_ai_app import backend, i18n, widgets  # noqa: E402

from test_dialog_sizes import dialogs, more_dialogs, screens  # noqa: E402,F401
from test_ui import env, window  # noqa: E402,F401 - the isolated home and the window of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def default_buttons(dialog):
    return [button for button in dialog.findChildren(QtWidgets.QPushButton)
            if button.isDefault() and button.isVisibleTo(dialog)]


def key_problems(what, dialog):
    """What keeps DIALOG (shown) from the keyboard: no default button, Esc that does not close it."""
    app = QtWidgets.QApplication.instance()
    dialog.show()
    for _ in range(3):
        app.processEvents()
    found = []
    name = f"{what} ({type(dialog).__name__} {dialog.windowTitle()!r})"
    # (a reader or an editor whose buttons take no Enter - Help, a chat, the editor's toggles - has none to press)
    takes = [button for button in dialog.findChildren(QtWidgets.QPushButton)
             if button.isVisibleTo(dialog) and button.autoDefault()]
    if not isinstance(dialog, QtWidgets.QWizard) and takes and not default_buttons(dialog):
        found.append(f"{name}: no default button (Enter does nothing)")
    dialog.activateWindow()
    QTest.keyClick(dialog.focusWidget() or dialog, Qt.Key.Key_Escape)
    for _ in range(3):
        app.processEvents()
    if isValid(dialog) and dialog.isVisible():  # (one that deletes itself on close: gone)
        found.append(f"{name}: Esc does not close it")
        dialog.reject()
        dialog.hide()
    return found


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
def test_every_dialog_has_a_default_button_and_closes_on_esc(window, screens, monkeypatch, language):  # noqa: F811
    i18n.set_language(language)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    found = []
    for what, make in [*dialogs(window), *more_dialogs(window)]:
        dialog = make()
        if isinstance(dialog, QtWidgets.QDialog):
            found += key_problems(what, dialog)
        if isValid(dialog):
            dialog.deleteLater()
    assert found == [], "\n".join(found)


MNEMONIC_KINDS = (QtWidgets.QAbstractButton, QtWidgets.QLabel, QtWidgets.QGroupBox)


def alt_letters(dialog):
    """{letter: [texts]} of what has an Alt letter in DIALOG (shown): its buttons (Qt's own too: "&Tak", "&Kyllä"),
    labels with a buddy, group boxes and tabs."""
    found = {}

    def add(text):
        letter = widgets.mnemonic(text)
        if letter is not None:
            found.setdefault(letter, []).append(text.replace("&", ""))
    for kind in MNEMONIC_KINDS:
        for widget in dialog.findChildren(kind):
            if not widget.isVisibleTo(dialog) or isinstance(widget, QtWidgets.QLabel) and widget.buddy() is None:
                continue
            add(widget.title() if isinstance(widget, QtWidgets.QGroupBox) else widget.text())
    for bar in dialog.findChildren(QtWidgets.QTabBar):
        if bar.isVisibleTo(dialog):
            for index in range(bar.count()):
                add(bar.tabText(index))
    return found


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
def test_no_two_alt_letters_alike_in_a_dialog_in_any_language(window, screens, monkeypatch, qapp, language):  # noqa: F811
    """Every dialog of the app (and Qt's words in it, from Qt's translation of the language: main.qt_translations):
    no two of its buttons, labels, groups or tabs with the same Alt letter."""
    from sandbox_ai_app import main
    i18n.set_language(language)
    translator = main.qt_translations(qapp)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    found, made = [], 0
    try:
        for what, make in [*dialogs(window), *more_dialogs(window)]:
            dialog = make()
            if isinstance(dialog, QtWidgets.QDialog):
                dialog.show()
                qapp.processEvents()
                made += 1
                found += [f"{what}: Alt+{letter.upper()} for {texts}" for letter, texts in alt_letters(dialog).items()
                          if len(texts) > 1]
                dialog.hide()
            if isValid(dialog):
                dialog.deleteLater()
    finally:
        if translator is not None:
            qapp.removeTranslator(translator)
    assert made > 90
    assert found == [], "\n".join(found)
