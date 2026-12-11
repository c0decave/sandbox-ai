"""No window flashes up while the app builds its windows (user 2026-11-11 and 2026-12-10: the start of the app flickers
under spectrwm, a tiling window manager). A widget that is shown before it has a parent is a top-level window for as long
as it is - `box.setVisible(True)` and then `layout.addWidget(box)`: Qt makes it a window of its own, the X server maps it,
a tiling window manager tiles it over the whole screen (and every other window of the app with it), and a moment later
it is made a child and the window is unmapped again: the whole screen flickered at every start, measured under spectrwm
(scripts/flicker_wm.sh, scripts/xwatch.py: a 640x480 window of the app mapped for 100 ms before the main window).

Offscreen no window manager is needed to see it: the Show event a widget without a parent gets is the same. This watches
every widget that is a window of its own while the main window is built (all its pages, polling) and while each page is
shown, a dialog is made and is shown: only the windows that are meant to be windows may be shown."""
import os

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, terminal, ui, widgets  # noqa: E402

from flicker_probe import settle  # noqa: E402
from test_dialog_sizes import screens  # noqa: E402,F401
from test_ui import env, window  # noqa: E402,F401 - the isolated home, the window of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


class Windows(QtCore.QObject):
    """The widgets that were shown while they were windows of their own: [(class, name, where it was made)]."""

    def __init__(self):
        super().__init__()
        self.shown = []

    def eventFilter(self, watched, event):  # noqa: N802
        if event.type() == QtCore.QEvent.Type.Show and watched.isWidgetType() and watched.isWindow():
            self.shown.append((type(watched).__name__, watched.objectName(), watched.windowTitle()))
        return False


def test_no_widget_is_shown_as_a_window_of_its_own_while_the_main_window_is_built(qapp, env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    watch = Windows()
    qapp.installEventFilter(watch)
    try:
        window = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
        settle(300)
        assert watch.shown == [], f"shown before the window was: {watch.shown}"
        window.show()
        settle(600)
        for key, _ in ui.PAGES:
            window.show_page(key, raise_window=False)
            settle(200)
        window.shutdown()
        window.close()
    finally:
        qapp.removeEventFilter(watch)
    assert [name for name, *_ in watch.shown if name != "MainWindow"] == [], \
        f"widgets shown as windows of their own: {watch.shown}"


def test_no_widget_is_shown_as_a_window_of_its_own_while_a_dialog_is_made_and_shown(window, screens, qapp):  # noqa: F811
    """Every dialog of the app (test_dialog_sizes.dialogs): made and shown - the only window shown is the dialog."""
    from test_dialog_sizes import dialogs
    found = {}
    for what, make in dialogs(window):
        watch = Windows()
        qapp.installEventFilter(watch)
        try:
            dialog = make()
            dialog.show()
            settle(150)
        finally:
            qapp.removeEventFilter(watch)
        stray = [shown for shown in watch.shown if shown[0] not in (type(dialog).__name__, "MainWindow")]
        if stray:
            found[what] = stray
        dialog.close()
        dialog.deleteLater()
    assert not found, f"widgets shown as windows of their own: {found}"
