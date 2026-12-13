"""The Approvals page with its Sandbox chooser and the buttons for a whole sandbox, at the smallest window the app allows
(640 x 480), in English, German, Polish and Finnish: nothing is cut (the chooser and its label, the four buttons - also
in the longest words of a language), the page needs no more width than the window gives it, the rows of buttons wrap
instead of growing, and the buttons are all there to reach (user 2026-12-12; the page must still fit)."""
import json
import os
import time

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, i18n, terminal, theme, ui, widgets  # noqa: E402

from flicker_probe import settle  # noqa: E402
from test_approvals_allowed_tab import BASE, ask, fake_run  # noqa: E402
from test_layout import clipped  # noqa: E402
from test_ui import env  # noqa: E402,F401 - the isolated home of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

SIZE = (640, 480)
LANGUAGES = ["en", "de", "pl", "fi"]


def made_page(monkeypatch, env, language, theme_name="light"):  # noqa: F811
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    i18n.set_language(language)
    theme.apply(theme_name, QtWidgets.QApplication.instance())
    now = int(time.time())
    for number, name in enumerate(("a-sandbox-with-a-rather-long-name-1", "claude-r")):
        directory = fake_run(env, name)
        ask(directory, f"{BASE + number}-9-1", now - 20, address=f"192.0.2.{number}0", destination=f"192.0.2.{number}0:8443")
    window = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    window.resize(*SIZE)
    window.show()
    window.show_page("approvals", raise_window=False)
    settle(300)
    page = window.approvals
    page.poll()
    combo = page.sandbox_filter
    combo.setCurrentIndex(1)
    page.sandbox_chosen()  # (a sandbox chosen: its name is in the chooser, the buttons name it in their tooltips)
    window.resize(*SIZE)
    settle(300)
    return window, page


def scroll_of(page):
    widget = page
    while widget is not None and not isinstance(widget, QtWidgets.QScrollArea):
        widget = widget.parentWidget()
    return widget


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_page_fits_the_smallest_window_in_every_language(qapp, env, monkeypatch, language):  # noqa: F811
    try:
        window, page = made_page(monkeypatch, env, language)
        try:
            assert (window.width(), window.height()) == SIZE or window.width() <= SIZE[0] + 2
            found = [f"{language}: {item}" for item in clipped(page)]
            # (the page's tab row needs 542 px in German: it may scroll sideways a little, as before; what is new
            # - the chooser and the buttons - adds nothing to it)
            area = scroll_of(page)
            with_new = area.horizontalScrollBar().maximum()
            holders = [page.sandbox_filter.parentWidget(), page.bulk_buttons[0].parentWidget()]
            for holder in holders:
                holder.hide()
            settle(200)
            without = area.horizontalScrollBar().maximum()
            for holder in holders:
                holder.show()
            settle(200)
            assert with_new <= without, f"{language}: the new widgets make the page scroll sideways ({with_new} > {without})"
            views = [page.host_filter, page.sandbox_filter, *page.bulk_buttons]
            for widget in views:
                assert widget.isVisibleTo(page), f"{language}: {widget.accessibleName() or widget.text()} not shown"
                left = widget.mapTo(page, QtCore.QPoint(0, 0)).x()
                right = left + widget.width()
                if left < 0 or right > page.width() + 1:
                    found.append(f"{language}: {widget.accessibleName() or widget.text()!r} reaches {left}..{right} of "
                                 f"{page.width()} px")
                if isinstance(widget, QtWidgets.QPushButton) and widget.sizeHint().width() > page.width():
                    found.append(f"{language}: button {widget.text()!r} wider than the page")
            assert not found, "\n".join(found)
        finally:
            window.shutdown()
            window.close()
    finally:
        i18n.set_language("en")
        theme.apply("system", QtWidgets.QApplication.instance())


@pytest.mark.parametrize("language", ["en", "de", "fi"])
def test_the_buttons_wrap_into_rows_instead_of_widening_the_page(qapp, env, monkeypatch, language):  # noqa: F811
    try:
        window, page = made_page(monkeypatch, env, language)
        try:
            tops = sorted({widget.mapTo(page, QtCore.QPoint(0, 0)).y() for widget in page.bulk_buttons})
            assert tops, "no row of buttons"
            wide = window.width()
            window.resize(1200, 800)
            settle(300)
            one_row = {widget.mapTo(page, QtCore.QPoint(0, 0)).y() for widget in page.bulk_buttons}
            assert len(one_row) <= len(tops), f"{language}: more rows at 1200 px ({sorted(one_row)}) than at 640 ({tops})"
            assert wide <= 700, "the window did not grow for them"
            window.resize(*SIZE)
            settle(300)
            again = sorted({widget.mapTo(page, QtCore.QPoint(0, 0)).y() for widget in page.bulk_buttons})
            assert again == tops, "the rows are the same when the window is small again"
        finally:
            window.shutdown()
            window.close()
    finally:
        i18n.set_language("en")


@pytest.mark.parametrize("theme_name", ["dark", "win311"])
def test_it_fits_in_other_themes_too(qapp, env, monkeypatch, theme_name):  # noqa: F811
    try:
        window, page = made_page(monkeypatch, env, "de", theme_name)
        try:
            found = [item for item in clipped(page)]
            assert not found, "\n".join(found)
        finally:
            window.shutdown()
            window.close()
    finally:
        i18n.set_language("en")
        theme.apply("system", QtWidgets.QApplication.instance())
