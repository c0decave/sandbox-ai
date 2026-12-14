"""No part of a page lies over another one: what a layout places side by side or below each other never shares
pixels, and nothing reaches beyond the box it stands in (review 0.2.80; the user: "overlapping texts").

test_layout.clipped() finds a text cut by its own widget. This finds what it cannot: two widgets of one layout laid
over each other, because the box they stand in was given less height than its rows need at its width - rows of
buttons that wrap (widgets.FlowLayout) and texts that wrap need more height in a narrow window, and a container that
does not hand that on (a splitter asks for the least size, which names one row; a tab widget asked for the height it
would like where a part's least height is higher) squeezes them into each other:

- Images (760 and 1100 px): the buttons under the list of images stood ON the list and its scroll bar once they
  wrapped into two rows (and the line that says why the images cannot be listed wrapped too);
- Approvals (760 px, German): "Nothing is waiting for an answer." stood on the list's lower edge and the third row
  of the answers was cut by the row below it.
"""
import os

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, i18n, terminal, theme, widgets  # noqa: E402

from test_ui import env  # noqa: E402,F401 - the isolated home of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

# Containers that place their children themselves, over each other on purpose or beyond their own rectangle.
OWN_PLACING = (QtWidgets.QAbstractScrollArea, QtWidgets.QSplitter, QtWidgets.QTabBar, QtWidgets.QStackedWidget,
               QtWidgets.QTabWidget, QtWidgets.QMainWindow, QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox,
               QtWidgets.QLineEdit)
SLACK = 2  # px two neighbours may share (a frame, a focus ring)


def named(widget):
    text = ""
    if callable(getattr(widget, "text", None)):
        try:
            text = str(widget.text())[:40]
        except (RuntimeError, TypeError):
            text = ""
    return f"{type(widget).__name__}[{widget.objectName()}]{text!r}"


def overlapping(top):
    """[text] of what lies over something else below TOP: two widgets of one layout whose rectangles share more than
    SLACK px each way, and a widget of a layout that reaches beyond the widget the layout fills."""
    found = []
    for parent in [top, *top.findChildren(QtWidgets.QWidget)]:
        if (parent is not top and not parent.isVisibleTo(top)) or isinstance(parent, OWN_PLACING) or \
                parent.layout() is None or parent.height() <= 0:
            continue
        laid = [child for child in parent.findChildren(QtWidgets.QWidget,
                                                       options=QtCore.Qt.FindChildOption.FindDirectChildrenOnly)
                if child.isVisibleTo(parent) and not child.isWindow() and child.width() > 0 and child.height() > 0
                and parent.layout().indexOf(child) >= 0]
        for index, one in enumerate(laid):
            rect = one.geometry()
            for other in laid[index + 1:]:
                shared = rect.intersected(other.geometry())
                if shared.width() > SLACK and shared.height() > SLACK:
                    found.append(f"{named(one)} {rect.getRect()} lies over {named(other)} {other.geometry().getRect()}")
            if rect.bottom() > parent.height() + SLACK or rect.right() > parent.width() + SLACK:
                found.append(f"{named(one)} {rect.getRect()} reaches beyond {named(parent)} "
                             f"{parent.width()}x{parent.height()}")
    return found


def settle(qapp):
    qapp.processEvents()
    for _ in range(5):
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.LayoutRequest)
        qapp.processEvents()


@pytest.fixture
def made_window(qapp, env, monkeypatch):  # noqa: F811
    """make(language, mode="light") -> a main window in that language and theme."""
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    made = []

    def make(language, mode="light"):
        i18n.set_language(language)
        theme.apply(mode, qapp)
        window = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
        if window.tray is not None:
            window.tray.hide()
            window.tray = None
        made.append(window)
        return window
    yield make
    for window in made:
        window.shutdown()
        window.close()
        window.deleteLater()
    i18n.set_language("en")
    theme.apply("system", qapp)
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def shown(window, qapp, key, width, height=700):
    window.resize(width, height)
    window.show()
    window.show_page(key, raise_window=False)
    settle(qapp)
    return getattr(window, key)


@pytest.mark.parametrize("language, mode", [("de", "dark"), ("en", "light"), ("fi", "win2000")])
@pytest.mark.parametrize("width", [760, 1100])
def test_the_buttons_under_the_images_never_stand_on_the_list(qapp, made_window, language, mode, width):
    window = made_window(language, mode)
    page = shown(window, qapp, "images", width)
    # (a listing that failed says why in the line under the buttons: two lines of it in a narrow window)
    widgets.set_notice(page.status, "The images cannot be listed: sandbox-ai images: podman is not installed here; "
                                    "sandbox-ai doctor says what to install", "error")
    settle(qapp)
    assert overlapping(page) == []
    window.resize(1600, 700)  # (wider: the rows need less again, and the box gives the room back)
    settle(qapp)
    assert overlapping(page) == []


@pytest.mark.parametrize("language, mode", [("de", "dark"), ("pl", "win311"), ("fi", "light")])
def test_the_answers_of_the_approvals_page_never_stand_on_each_other(qapp, made_window, language, mode, capfd):
    window = made_window(language, mode)
    page = shown(window, qapp, "approvals", 760)
    assert overlapping(page) == []
    assert page.none_waiting.geometry().top() >= page.open.geometry().bottom(), \
        "the line under the list of questions stands under it"
    # (Qt's minimumHeightForWidth asks the layout's own heightForWidth: an override that asks it back never ended -
    # Qt printed the error for each of a thousand levels and went on with the value it had)
    assert "Error calling Python override" not in capfd.readouterr().err


def test_the_steady_column_asks_for_its_least_height_and_ends(qapp):
    """pages.SteadyColumn alone: a part that ignores its size hint and has a least height counts in the height the
    column asks for (a plain QVBoxLayout leaves it out), and asking ends: Qt's minimumHeightForWidth asks the layout's
    own heightForWidth, which must not ask it back again and again."""
    from sandbox_ai_app import pages

    class Counted(pages.SteadyColumn):
        asked = 0

        def heightForWidth(self, width):  # noqa: N802 - Qt's name
            Counted.asked += 1
            return super().heightForWidth(width)

    heights = {}
    for kind in (QtWidgets.QVBoxLayout, Counted):
        box = QtWidgets.QWidget()
        column = kind(box)
        column.setContentsMargins(0, 0, 0, 0)
        label = QtWidgets.QLabel("some words that wrap in a narrow box " * 6)
        label.setWordWrap(True)
        column.addWidget(label)
        steady = QtWidgets.QTableWidget()
        pages.steady_list(steady)
        column.addWidget(steady, 1)
        Counted.asked = 0
        heights[kind] = (column.heightForWidth(300), column.minimumHeightForWidth(300), steady.minimumHeight())
        box.deleteLater()
    plain, steady_column = heights[QtWidgets.QVBoxLayout], heights[Counted]
    assert plain[0] < plain[1], "the premise: Qt's column likes less than the least it needs"
    assert steady_column[0] == steady_column[1] == plain[1] and steady_column[0] > steady_column[2]
    assert Counted.asked <= 6, f"asked {Counted.asked} times for two heights: it asks itself back"


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_the_sessions_page_fits_a_window_of_1100_px(qapp, made_window, language):
    """The Sessions page at 1100 px (the navigation open): it asked for 845 px in German, 857 in Polish and 808 in
    Finnish where it has 837 (789 in Finnish) - a scroll bar sideways, Refresh and Stop cut at its edge, two icons
    squeezed to slivers - and its line "N running on this account" stood beside the check boxes as a column of one
    word per line (five lines; with a host that does not answer, dozens). The two status lines are one line each now
    (cut with "…", whole in the tooltip), and give their room to the row's buttons."""
    window = made_window(language)
    page = shown(window, qapp, "sandboxes", 1100, 760)
    frame = window.pages.frame_of(page)
    line = page.refresh_button.height() + 4
    assert page.minimumSizeHint().width() <= frame.viewport().width(), "it does not scroll sideways"
    assert not frame.horizontalScrollBar().isVisible()
    assert page.summary.height() <= line and page.detail.height() <= line
    assert overlapping(page) == []
    # (no read of the page's own from here on: what is said next stays said while it is measured)
    from conftest import wait_until
    page.timer.stop()
    page.remote_timer.stop()
    assert wait_until(qapp, lambda: page.reading is None, 30)
    page.problems = ["builder-with-a-long-name: ssh: connect to host builder.example.org port 22: Connection timed "
                     "out; gpu: ssh: connect to host gpu.example.org port 22: Connection refused"]
    page.show_instances()
    settle(qapp)
    assert "Connection timed out" in page.summary.text() and "Connection refused" in page.summary.toolTip()
    assert page.summary.height() <= line, "one line, whatever it says"
    assert page.minimumSizeHint().width() <= frame.viewport().width()
