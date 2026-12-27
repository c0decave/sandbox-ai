"""widgets.page_read finds the page's own read again, never a Qt method of the same name (dead-end audit r8 A8-7).

A status line's fix runs "the page's read again" once it is done (NoticeLabel.fix_then). page_read walked the
label's parents for a callable `refresh` and took the first one: QSplitter's own C++ refresh() (it does nothing for
this) stood between 40 labels on 10 pages and their page, so the read after an unlock, an update or a terminal's
fix silently did nothing. The scan: every NoticeLabel of every page of the real window resolves to Python code.
"""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QSplitter, QVBoxLayout, QWidget  # noqa: E402

from sandbox_ai_app import widgets  # noqa: E402
from sandbox_ai_app.widgets import NoticeLabel  # noqa: E402
from r6_fake import settle  # noqa: E402
from test_ui import env, window  # noqa: E402,F401


def qt_own(read):
    """Whether READ (what page_read found) is a method of Qt's own classes."""
    owner = getattr(read, "__self__", None)
    if owner is None:
        return False
    for klass in type(owner).__mro__:
        if "refresh" in vars(klass):
            return klass.__module__.startswith(("PySide6", "shiboken"))
    return False


class Page(QWidget):
    def __init__(self):
        super().__init__()
        self.reads = 0
        layout = QVBoxLayout(self)
        self.splitter = QSplitter()
        inner = QWidget()
        self.status = widgets.plain_label("")
        QVBoxLayout(inner).addWidget(self.status)
        self.splitter.addWidget(inner)
        layout.addWidget(self.splitter)

    def refresh(self):
        self.reads += 1


def test_a_line_inside_a_splitter_reads_its_page_again(qapp):
    page = Page()
    found = widgets.page_read(page.status)
    assert found is not None and not qt_own(found), found
    found()
    assert page.reads == 1
    page.deleteLater()


def test_an_own_refresh_of_a_part_between_still_counts(qapp):
    page = Page()
    part = page.status.parentWidget()
    seen = []
    part.refresh = lambda: seen.append("part")  # (a part of the page with a read of its own: the nearer one)
    widgets.page_read(page.status)()
    assert seen == ["part"] and page.reads == 0
    page.deleteLater()


def test_no_status_line_of_any_page_reads_with_a_qt_method(window, qapp):  # noqa: F811
    bad, good = {}, 0
    for key in list(window.keys):
        window.show_page(key, raise_window=False)
        settle(qapp, 0.2)
        page = window.built(key)
        if page is None:
            continue
        for label in page.findChildren(NoticeLabel):
            read = widgets.page_read(label)
            if read is not None and qt_own(read):
                bad.setdefault(key, []).append(label.accessibleName() or label.text()[:40] or type(label).__name__)
            else:
                good += 1
    assert good > 100
    assert not bad, "status lines whose read again is a Qt method:\n" + "\n".join(
        f"  {key}: {names}" for key, names in bad.items())
