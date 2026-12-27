"""No greyed button without its reason (dead-end audit r5 S14): a scan over the Settings dialog's tabs, here and
for a host - every button that is disabled says why in its tooltip. Offscreen."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QAbstractButton, QTabBar  # noqa: E402

from sandbox_ai_app import settings  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests


def silent(root):
    found = []
    for button in root.findChildren(QAbstractButton):
        name = button.text() or button.objectName() or type(button).__name__
        if name.startswith("qt_") or button.objectName().startswith("qt_") or button.isEnabled() or \
                isinstance(button.parentWidget(), QTabBar):  # (Qt's own: the tab row's scroll arrows)
            continue
        if button.parentWidget() is not None and not button.parentWidget().isEnabled():
            continue  # (its group is off as a whole: the group says it)
        if not button.toolTip().strip():
            found.append(name)
    return found


def test_every_greyed_button_of_settings_says_why(window, qapp, wait):  # noqa: F811
    dialog = settings.SettingsDialog(window.sai, window)
    dialog.show()
    for index in range(dialog.tabs.count()):
        dialog.tabs.setCurrentIndex(index)
        for _ in range(3):
            qapp.processEvents()
    wait(lambda: False, 1.5)  # (the tabs' reads in the background come back)
    assert not silent(dialog), silent(dialog)
    dialog.close()
    dialog.deleteLater()


def test_the_named_greyed_buttons_say_why(window, qapp):  # noqa: F811
    """Prompts › Duplicate…, Export… with nothing selected; a request's Save body as… with none chosen."""
    from sandbox_ai_app import prompts_page, response_panes
    page = next(iter(window.findChildren(prompts_page.PromptsPage)), None) or prompts_page.PromptsPage(window.sai)
    page.list.clearSelection() if hasattr(page, "list") else None
    page.update_buttons()
    for button in (page.duplicate_button, page.export_button):
        assert button.isEnabled() or button.toolTip().strip(), button.text()
    for pane in window.findChildren(response_panes.ResponsePane)[:1]:
        assert pane.save.isEnabled() or pane.save.toolTip().strip()
