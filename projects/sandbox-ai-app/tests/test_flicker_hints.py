"""The main window's minimum size does not follow the pages that the Help's screenshots show for a moment (user 2026-12-10,
spectrwm: the window flickers for seconds after the start). The Help page makes its pictures from the live window
(MainWindow.showing: the page and its panels shown, grabbed, put away - no event loop runs, so nothing is painted); but
the window's minimum size is what its layout needs, which differs from page to page (598 to 900 px wide), and the window
system is told each at once (WM_NORMAL_HINTS: measured with scripts/xwatch.py, 250 changes of it in 6 s of the real app
under spectrwm, and with a second window beside it the tile was made as wide as a page and left so)."""
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, terminal, ui, widgets  # noqa: E402

from flicker_probe import settle  # noqa: E402
from test_ui import env  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def sizes(window):
    handle = window.windowHandle().minimumSize()  # (what the window system is told: xcb's WM_NORMAL_HINTS)
    return (window.minimumSize().width(), window.minimumSize().height()), (handle.width(), handle.height())


def test_the_window_minimum_size_stays_while_the_help_makes_a_picture_of_each_page(qapp, env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    window = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    window.resize(1000, 640)
    window.show()
    settle(600)
    before = sizes(window)
    found = {}
    for key, _ in ui.PAGES:
        with window.showing(key):
            inside = sizes(window)
        if inside != before:
            found[key] = (before, inside)
        if sizes(window) != before:
            found[f"{key} afterwards"] = (before, sizes(window))
    window.shutdown()
    window.close()
    assert not found, f"the window's minimum size (layout's, told to the window system) changed: {found}"


def test_held_minimum_size_gives_the_layouts_back(qapp):
    from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
    window = QWidget()
    layout = QVBoxLayout(window)
    label = QLabel("x" * 60)
    layout.addWidget(label)
    window.show()
    settle(100)
    wide = window.minimumSize().width()
    with widgets.held_minimum_size(window):
        label.setText("x" * 200)
        qapp.sendPostedEvents(None, 0)
        settle(50)
        assert window.minimumSize().width() == wide, "held while the block runs"
    settle(100)
    assert window.minimumSize().width() > wide, "the layout's again afterwards"
    window.close()
