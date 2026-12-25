"""User 2026-12-20: "außerdem ist nicht genug Platz in dem Freigabenbereich z.B. beim Namen oder den angefragten URLs
... deswegen per default zweizeilig und default ausgeklappt, kann aber alles eingeklappt dargestellt werden mit
Häkchen". The Approvals page's lists (the questions and the history of the answers) show every row on two lines by
default, a long sandbox name or question wrapped instead of cut; one check box folds them all to one line, and the
choice is kept for the next start."""
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import state, widgets  # noqa: E402
from test_approvals_allowed_tab import ask, env, fake_run, page  # noqa: E402,F401

LONG_URL = "https://cdn.example.org/" + "/".join(f"part-{n}" for n in range(30)) + "/asset.png"


def lines_for(view, height):
    """How many lines of text a row HEIGHT px high has room for in VIEW (its padding: what a row of one line has
    beside its line)."""
    spacing = view.fontMetrics().lineSpacing()
    return (height - max(0, widgets.ROW_HEIGHT - spacing)) // spacing


def lines_of(view, row=0):
    return lines_for(view, view.rowHeight(row))


def test_by_default_every_row_has_two_lines_and_wraps_its_long_texts(env, page):
    directory = fake_run(env, "claude-9cc152e2")
    now = int(time.time())
    ask(directory, f"{now}-7-1", now, kind="browser", url=LONG_URL)
    page.poll()
    assert page.open.rowCount() == 1
    assert not page.one_line.isChecked()  # unfolded: the default
    for view in (page.open, page.history):
        assert view.wordWrap(), view.accessibleName()
    assert lines_of(page.open) >= 2
    assert lines_for(page.history, page.history.verticalHeader().defaultSectionSize()) >= 2


def test_the_check_box_folds_every_row_to_one_line_and_back(env, page):
    directory = fake_run(env, "claude-9cc152e2")
    now = int(time.time())
    ask(directory, f"{now}-7-1", now, kind="browser", url=LONG_URL)
    page.poll()
    page.one_line.setChecked(True)
    for view in (page.open, page.history):
        assert not view.wordWrap(), view.accessibleName()
    assert lines_of(page.open) == 1
    assert lines_for(page.history, page.history.verticalHeader().defaultSectionSize()) == 1
    ask(directory, f"{now}-7-2", now, kind="browser", url=LONG_URL + "?second")
    page.poll()  # a row that comes later is folded too
    assert page.open.rowCount() == 2 and all(lines_of(page.open, row) == 1 for row in range(2))
    page.one_line.setChecked(False)
    assert page.open.wordWrap() and all(lines_of(page.open, row) >= 2 for row in range(2))


def test_the_choice_is_kept_for_the_next_start(env, page, tmp_path, qapp):
    store = state.State(tmp_path / "state.json")
    page.keep_details(store)
    assert not page.one_line.isChecked()
    page.one_line.setChecked(True)
    store.flush()
    again = state.State(tmp_path / "state.json")
    from sandbox_ai_app import backend, pages
    later = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    try:
        later.keep_details(again)
        assert later.one_line.isChecked()
        assert not later.open.wordWrap()
    finally:
        later.timer.stop()
        later.blocked.timer.stop()
        later.deleteLater()
