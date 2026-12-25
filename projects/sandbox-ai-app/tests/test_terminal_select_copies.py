"""Text marked with the mouse in a terminal tab is copied at once (the user, 2026-12-21: "früher wenn ich was markiert
hab ... wurde das direkt ... Zwischenablage, das ist auch weg"): the primary selection always (where there is one), the
clipboard with the setting copy_on_select - also where the program has the mouse (tmux, a TUI: Shift+drag). Real mouse
events on the real terminal view (vendored xterm.js, offscreen)."""
import pytest

from PySide6.QtCore import Qt
from PySide6.QtGui import QClipboard

from test_terminal_copy_menu import MOUSE_ON, drag, surface, vendored  # noqa: F401
from test_terminal_tools import clipboard, open_view, screen, settings, terminal  # noqa: F401


@pytest.mark.parametrize("mouse_mode", [False, True], ids=["plain", "program-has-the-mouse"])
def test_marking_copies_to_the_clipboard_with_copy_on_select(terminal, vendored, wait, settings, mouse_mode):  # noqa: F811
    settings["copy_on_select"] = True
    view = open_view(terminal, vendored, wait, ["sh", "-c", (MOUSE_ON if mouse_mode else "") +
                                                "echo HELLOWORLD; stty -echo; sleep 30"])
    try:
        assert screen(view, wait, "HELLOWORLD")
        clipboard().setText("before")
        held = Qt.KeyboardModifier.ShiftModifier if mouse_mode else Qt.KeyboardModifier.NoModifier
        drag(surface(view), 8, 90, held, wait)
        assert wait(lambda: clipboard().text() != "before", 5), "marking put nothing on the clipboard"
        assert clipboard().text().startswith("HELLOWOR"), clipboard().text()
    finally:
        view.close_terminal()


def test_marking_fills_the_primary_selection(terminal, vendored, wait, settings):  # noqa: F811
    if not clipboard().supportsSelection():
        pytest.skip("no primary selection on this platform")
    view = open_view(terminal, vendored, wait, ["sh", "-c", "echo HELLOWORLD; stty -echo; sleep 30"])
    try:
        assert screen(view, wait, "HELLOWORLD")
        clipboard().setText("before", QClipboard.Mode.Selection)
        drag(surface(view), 8, 90, Qt.KeyboardModifier.NoModifier, wait)
        assert wait(lambda: clipboard().text(QClipboard.Mode.Selection) != "before", 5)
        assert clipboard().text(QClipboard.Mode.Selection).startswith("HELLOWOR")
    finally:
        view.close_terminal()


def test_marking_copies_by_default(terminal, vendored, wait, settings):  # noqa: F811
    """The user, 2026-12-21: copying what is marked is on by default (off only when unticked in Settings)."""
    from sandbox_ai_app import backend
    assert backend.SETTINGS["copy_on_select"] is True
    assert backend.setting("copy_on_select", {}) is True
    view = open_view(terminal, vendored, wait, ["sh", "-c", "echo HELLOWORLD; stty -echo; sleep 30"])
    try:
        assert screen(view, wait, "HELLOWORLD")
        clipboard().setText("before")
        drag(surface(view), 8, 90, Qt.KeyboardModifier.NoModifier, wait)
        assert wait(lambda: clipboard().text() != "before", 5), "marking put nothing on the clipboard by default"
        assert clipboard().text().startswith("HELLOWOR"), clipboard().text()
    finally:
        view.close_terminal()


def test_unticked_marking_leaves_the_clipboard_alone(terminal, vendored, wait, settings):  # noqa: F811
    settings["copy_on_select"] = False
    view = open_view(terminal, vendored, wait, ["sh", "-c", "echo HELLOWORLD; stty -echo; sleep 30"])
    try:
        assert screen(view, wait, "HELLOWORLD")
        clipboard().setText("before")
        drag(surface(view), 8, 90, Qt.KeyboardModifier.NoModifier, wait)
        wait(lambda: False, 0.6)
        assert clipboard().text() == "before"
    finally:
        view.close_terminal()
