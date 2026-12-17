"""The right-click menu of a terminal tab offers Copy for a selection that is shown - also where the program has the
mouse (tmux's mouse mode, Claude Code, vim: text is selected there with Shift held, and a right click without Shift is
reported to the program, which xterm.js counts as input and ends the selection with: the menu then had a disabled Copy
and nothing to copy). Real mouse events on the real terminal view (vendored xterm.js, offscreen)."""
import re

import pytest

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from test_terminal_tools import clipboard, js, open_view, screen, settings, terminal  # noqa: F401

MOUSE_ON = "printf '\\033[?1000h\\033[?1006h'; "  # the program asks for mouse reports (tmux mouse on, a TUI)
ROW_Y = 10  # (pixels: the first row; the page starts at x 6, y 4)


@pytest.fixture
def vendored(terminal):  # noqa: F811
    ready, why = terminal.available()
    if not ready:
        pytest.skip(f"needs xterm.js vendored by scripts/vendor_xterm.py: {why}")
    return terminal.WEB


def surface(view):
    """The widget Chromium's page sits on: where the mouse events go."""
    return view.view.findChildren(QWidget)[0]


def drag(widget, start, end, modifiers, wait):
    QTest.mousePress(widget, Qt.MouseButton.LeftButton, modifiers, QPoint(start, ROW_Y))
    for x in range(start + 10, end, 10):
        QApplication.sendEvent(widget, QMouseEvent(QEvent.Type.MouseMove, QPointF(x, ROW_Y),
                                                   widget.mapToGlobal(QPointF(x, ROW_Y)), Qt.MouseButton.NoButton,
                                                   Qt.MouseButton.LeftButton, modifiers))
        wait(lambda: False, 0.05)
    QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, modifiers, QPoint(end, ROW_Y))
    wait(lambda: False, 0.3)


def right_click(widget, wait, modifiers=Qt.KeyboardModifier.NoModifier):
    QTest.mouseClick(widget, Qt.MouseButton.RightButton, modifiers, QPoint(40, ROW_Y))
    assert wait(lambda: QApplication.activePopupWidget() is not None, 5), "no context menu"
    return QApplication.activePopupWidget()


def entry(menu, name):
    return next(a for a in menu.actions() if a.text().split("\t")[0] == name)


@pytest.mark.parametrize("mouse_mode", [False, True], ids=["plain", "program-has-the-mouse"])
def test_right_click_copy_works_for_a_shown_selection(terminal, vendored, wait, settings, mouse_mode):  # noqa: F811
    prefix = MOUSE_ON if mouse_mode else ""
    view = open_view(terminal, vendored, wait, ["sh", "-c", prefix + "echo HELLOWORLD; stty -echo; sleep 30"])
    try:
        assert screen(view, wait, "HELLOWORLD")
        widget = surface(view)
        held = Qt.KeyboardModifier.ShiftModifier if mouse_mode else Qt.KeyboardModifier.NoModifier
        clipboard().setText("before")
        drag(widget, 8, 90, held, wait)
        assert '"selection":true' in js(view, wait, "window.sandboxTerminal.menuState()")
        menu = right_click(widget, wait)
        copy = entry(menu, "Copy")
        assert copy.isEnabled(), "Copy is disabled although text is selected"
        copy.trigger()
        assert wait(lambda: clipboard().text() != "before", 5), "nothing reached the clipboard"
        assert clipboard().text().startswith("HELLOWOR"), clipboard().text()
    finally:
        view.close_terminal()


def test_a_right_press_whose_release_never_came_does_not_swallow_the_next_click(terminal, vendored, wait,  # noqa: F811
                                                                              settings):
    """Review of 0.2.83: keepSelection was set by a right press on a selection and cleared only by a right release that
    reached the host. A release that never came (the menu took it) left it set: the next right click, without a
    selection, lost its release, and a program with the mouse had a press without a release. Every press sets it
    anew: only a press on a selection stays with the app."""
    argv = ["sh", "-c", MOUSE_ON + "echo HELLOWORLD; stty -echo -icanon; cat -v"]
    view = open_view(terminal, vendored, wait, argv)
    try:
        assert screen(view, wait, "HELLOWORLD")
        widget = surface(view)
        drag(widget, 8, 90, Qt.KeyboardModifier.ShiftModifier, wait)
        assert '"selection":true' in js(view, wait, "window.sandboxTerminal.menuState()")
        QTest.mousePress(widget, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, QPoint(40, ROW_Y))
        wait(lambda: QApplication.activePopupWidget() is not None, 3)
        popup = QApplication.activePopupWidget()
        if popup is not None:
            popup.close()  # (the menu took the release: it never reaches the page)
        wait(lambda: False, 0.3)
        js(view, wait, "window.sandboxTerminal.clearSelection()")
        assert '"selection":false' in js(view, wait, "window.sandboxTerminal.menuState()")
        QTest.mouseClick(widget, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, QPoint(40, ROW_Y))
        # the program gets both reports of the click (cat -v shows them): press ^[[<2;col;rowM, release ^[[<2;col;rowm
        def reports():
            return re.findall(r"\^\[\[<2;\d+;\d+([Mm])", (js(view, wait, "window.sandboxTerminal.text()") or "")
                              .replace("\n", ""))
        wait(lambda: len(reports()) >= 2, 5)
        assert reports()[-2:] == ["M", "m"], (reports(), js(view, wait, "window.sandboxTerminal.text()"))
    finally:
        view.close_terminal()
