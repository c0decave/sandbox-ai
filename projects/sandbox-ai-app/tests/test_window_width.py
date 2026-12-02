"""The window never grows by itself: whatever a page shows at run time (the launcher's refusal with the buttons of its
ways out, long messages in the status lines and the notices, a project name or a path without a space), the least
width the window asks for stays what it was - Qt never shrinks a window back, and one that has grown is wider than the
screen ("the width of the window changes sometimes; with ALT and the left mouse button I frame it to the screen
again", user 2026-12-01).

Found: the Board (the one page that is not in a scroll area, so it sets the window's least width itself) puts the
buttons of the launcher's verdict - Create now, Build now, Keep the key NAME…, Reach HOST past Tor…, three ways out
whose titles are the launcher's - in one row beside the verdict line: all shown at once they asked for more than
1900 px."""
import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, ui  # noqa: E402

from test_ui import env, window  # noqa: E402,F401 - the isolated home and the window of the UI tests

START_WIDTH, SCREEN = 1280, 1280
NO_SPACE = "/home/someone/" + "very-long-folder-name/" * 20 + "x" * 60  # 500+ characters, no space
LONG_TEXT = "The launcher refused the start because " + "something is wrong with this and that, " * 12


def settle(qapp):
    qapp.processEvents()
    for _ in range(5):
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.LayoutRequest)
        qapp.processEvents()


def refusal(window_):
    """A launcher's refusal that offers everything at once: a folder to create, an image to build, a key to keep, a
    host past Tor and three ways out with the longest titles the app shows (60 characters)."""
    page = window_.board
    page.board.add("workspace")  # (its folder is not there: Create now)
    text = ("agent-sandbox: image sandbox-ai/claude is not built; no secret " + "ANTHROPIC_API_KEY_OF_A_LONG_NAME_" * 2
            + "; keep one with: sandbox-ai secrets set " + "ANTHROPIC_API_KEY_OF_A_LONG_NAME_" * 2
            + " --vpn-bypass-tcp 192.168.100.200:11434")
    message = backend.Refusal(text)
    message.fixes = tuple({"id": f"x:{i}", "verdict": "offered", "options": {"add": ["--x"], "remove": [], "flags": []},
                           "title": f"Start without the thing number {i} that the launcher names, "[:60]}
                          for i in range(3))
    page.check_token = getattr(page, "check_token", 0)
    page.check_running, page.check_pending = True, False
    page.checking_state = page.board.state()
    page.checked(page.check_token, (None, message), None)
    for button in (page.create_button, page.build_button):
        button.setVisible(True)
    return page


def least_width(window_, qapp):
    settle(qapp)
    return window_.minimumSizeHint().width()


def test_the_launchers_refusal_with_all_its_buttons_does_not_widen_the_window(qapp, window):
    window.resize(START_WIDTH, 800)
    window.show()
    window.show_page("board", raise_window=False)
    before = least_width(window, qapp)
    page = refusal(window)
    visible = [b for b in (page.create_button, page.build_button, page.secret_button, page.bypass_button,
                           *page.way_buttons) if not b.isHidden()]
    assert len(visible) >= 5, "the test must show the row's buttons"
    after = least_width(window, qapp)
    assert after <= max(before, 1000), f"the Board asks for {after} px of the window (was {before})"
    assert window.width() <= START_WIDTH
    for button in visible:  # (each is whole where it is: not cut by the row)
        assert button.geometry().right() <= page.width(), button.text()


def test_no_page_widens_the_window_for_a_long_text_of_its_own(qapp, window):
    """Every label of every page (a status line, a hint, a notice) given a long text, with and without spaces."""
    window.resize(START_WIDTH, 800)
    window.show()
    qapp.processEvents()
    found = []
    for key, _ in ui.PAGES:
        window.show_page(key, raise_window=False)
        before = least_width(window, qapp)
        for label in window.findChildren(QtWidgets.QLabel):
            if not label.isVisibleTo(window) or getattr(label, "elides", False) or label.objectName() == "brand" \
                    or not label.pixmap().isNull():
                continue  # (the brand is the app's name, set once; an icon is no text)
            old = label.text()
            for text in (NO_SPACE, LONG_TEXT):
                label.setText(text)
                grown = least_width(window, qapp)
                if grown > max(before, 1000):
                    found.append(f"{key}: {type(label).__name__} {old[:30]!r} <- {text[:12]!r}: {grown} px")
            label.setText(old)
        settle(qapp)
    assert not found, "\n".join(found)
    assert window.width() <= START_WIDTH
