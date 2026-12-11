"""What the code audit of flicker review 3 (2026-12-10: every call that can move, resize, show, hide or lay out a window
again, in a timer, in the answer of a background read or in a handler that fires again and again) found, each with the
test that failed before its fix. The static rules of the audit are in tests/test_no_flash.py."""
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, terminal, ui, widgets  # noqa: E402

from flicker_probe import settle  # noqa: E402
from test_ui import env  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_showing_a_page_asks_the_window_manager_for_nothing_when_the_window_is_in_front(qapp, env, monkeypatch):  # noqa: F811
    """show_page raised and activated the window at every call (the tour's every step): a tiling window manager answers
    each request for the active window by tiling again - under spectrwm the window moved to the other tile when the
    tour began (measured with scripts/xwatch.py)."""
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    window = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    window.show()
    window.activateWindow()
    settle(300)
    if not window.isActiveWindow():
        pytest.skip("this platform does not activate a window")
    asked = []
    for name in ("raise_", "activateWindow"):
        monkeypatch.setattr(type(window), name, lambda self, name=name: asked.append(name))
    window.show_page("sandboxes")
    window.show_page("system")
    assert asked == [], "a window in front is not asked to come to the front"
    window.hide()
    window.show_page("sandboxes")
    assert asked == ["raise_", "activateWindow"], "hidden (in the tray): shown, in front, active"
    window.shutdown()
    window.close()


def test_a_status_line_coloured_at_every_poll_is_styled_once(qapp):
    """llm_page.colored, secret_ask.colored, the doctor's summary and the editor's note set their style sheet at every
    call: Qt styles the label (and asks for its layout) anew also for the sheet it has."""
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QLabel
    from sandbox_ai_app import llm_page, secret_ask

    class Count(QObject):
        def __init__(self):
            super().__init__()
            self.styled = 0

        def eventFilter(self, _watched, event):  # noqa: N802
            self.styled += event.type() == QEvent.Type.StyleChange
            return False

    for colored in (llm_page.colored, secret_ask.colored, widgets.set_sheet):
        label = QLabel("status")
        count = Count()
        label.installEventFilter(count)
        for _ in range(5):
            colored(label, "ok") if colored is not widgets.set_sheet else colored(label, "color: red;")
        assert count.styled == 1, f"{colored.__module__}.{colored.__name__}: styled {count.styled} times for one sheet"
        colored(label, None) if colored is not widgets.set_sheet else colored(label, "")
        assert label.styleSheet() == "" and count.styled == 2
