"""The Hosts page at the window's smallest size, 640x480, in English, German, Polish and Finnish (user 2026-12-12: cramped).
The table with its button rows (left) and the host's tabs (right) side by side left no room: the host list shrank to a
sliver (three columns), the rows of buttons were laid out beside each other's heights (a button cut in half, two on top
of each other) and the page scrolled sideways. Now the two panes stack when the page is narrow, the left column asks for
the height its wrapped rows need (the page scrolls up and down, never squeezes), and a table keeps a few rows."""
import time

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, i18n, theme, ui, widgets  # noqa: E402

from test_layout import clipped, settle  # noqa: E402
from test_ui import env  # noqa: E402,F401

CONTROLS = (QtWidgets.QPushButton, QtWidgets.QComboBox, QtWidgets.QCheckBox)


def open_hosts(qapp, monkeypatch, language, mode, size):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    i18n.set_language(language)
    theme.apply(mode, qapp)
    window = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    window.resize(*size)
    window.show()
    window.show_page("hosts", raise_window=False)
    settle(qapp)
    deadline = time.monotonic() + 1  # (the page's first reads come in the background)
    while time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    settle(qapp)
    return window


def findings(window):
    page = window.hosts
    scroll = page.parentWidget()
    while scroll is not None and not isinstance(scroll, QtWidgets.QScrollArea):
        scroll = scroll.parentWidget()  # (the page's PageScroll)
    assert scroll is not None
    found = []
    if scroll.horizontalScrollBar().isVisible():
        found.append("the page scrolls sideways")
    controls = [w for kind in CONTROLS for w in page.findChildren(kind)
                if w.isVisibleTo(page) and w.width() > 0 and w.parentWidget() is not None
                and not isinstance(w.parentWidget().parentWidget(), QtWidgets.QTabWidget)
                and not page.tabs.isAncestorOf(w)]
    rects = []
    for w in controls:
        rect = QtCore.QRect(w.mapTo(page, QtCore.QPoint(0, 0)), w.size())
        label = f"{type(w).__name__} {(w.text() if hasattr(w, 'text') else '')[:30]!r}"
        if rect.right() > page.width() + 1:
            found.append(f"{label} reaches {rect.right() - page.width()} px beyond the page")
        if w.height() < w.sizeHint().height() - 2:
            found.append(f"{label} is {w.height()} px high, needs {w.sizeHint().height()}")
        for other, other_label in rects:
            if rect.intersects(other):
                found.append(f"{label} overlaps {other_label}")
        rects.append((rect, label))
    if page.table.height() < 90:
        found.append(f"the host list is {page.table.height()} px high")
    if page.table.width() < 300:
        found.append(f"the host list is {page.table.width()} px wide")
    found += clipped(page)
    return found


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
def test_the_hosts_page_fits_the_smallest_window(qapp, env, monkeypatch, language):  # noqa: F811
    try:
        window = open_hosts(qapp, monkeypatch, language, "light", (640, 480))
        found = findings(window)
        window.shutdown()
        window.close()
        window.deleteLater()
        qapp.processEvents()
        assert found == [], "\n".join(found)
    finally:
        i18n.set_language("en")
        theme.apply("system", qapp)


@pytest.mark.parametrize("language", ["en", "de"])
def test_the_hosts_page_beside_each_other_in_a_wide_window(qapp, env, monkeypatch, language):  # noqa: F811
    """A window as wide as a laptop's screen: the list and the host's tabs stand side by side as before."""
    try:
        window = open_hosts(qapp, monkeypatch, language, "light", (1200, 760))
        page = window.hosts
        assert page.split.orientation() == QtCore.Qt.Orientation.Horizontal
        found = findings(window)
        window.shutdown()
        window.close()
        window.deleteLater()
        qapp.processEvents()
        assert found == [], "\n".join(found)
    finally:
        i18n.set_language("en")
        theme.apply("system", qapp)


def test_the_panes_stack_when_the_page_is_narrow_and_unstack_when_wide(qapp, env, monkeypatch):  # noqa: F811
    try:
        window = open_hosts(qapp, monkeypatch, "en", "light", (640, 480))
        page = window.hosts
        assert page.split.orientation() == QtCore.Qt.Orientation.Vertical
        window.resize(1200, 760)
        settle(qapp)
        assert page.split.orientation() == QtCore.Qt.Orientation.Horizontal
        window.resize(640, 480)
        settle(qapp)
        assert page.split.orientation() == QtCore.Qt.Orientation.Vertical
        window.shutdown()
        window.close()
        window.deleteLater()
        qapp.processEvents()
    finally:
        i18n.set_language("en")
        theme.apply("system", qapp)
