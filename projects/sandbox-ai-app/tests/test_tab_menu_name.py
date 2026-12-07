"""User 2026-12-06: a terminal tab's right-click menu shows its session's name at the very top; choosing it copies the
name (for `sandbox-ai resume NAME --restart`, `net allow NAME`, ...)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtGui import QGuiApplication  # noqa: E402
from conftest import open_tab  # noqa: E402
from test_attach_again import page  # noqa: E402,F401
from test_terminal_reopen import attached, running, sai, stub_web, terminal  # noqa: E402,F401


def test_the_menu_starts_with_the_session_name_and_choosing_it_copies_it(page, sai):
    open_tab(page, sai.command("attach", "web"), "web")
    entries = page.tab_actions(0)
    first, second = entries[0], entries[1]
    assert first[0] == "web" and first[1] is True
    assert second is None, "a separator below the name"
    QGuiApplication.clipboard().setText("before")
    first[3]()
    assert QGuiApplication.clipboard().text() == "web"


def test_a_name_with_an_ampersand_is_shown_as_it_is_and_copied_whole(page, sai):
    open_tab(page, sai.command("attach", "web"), "web")
    page.sessions.instances["session:web"].name = "a&b"
    first = page.tab_actions(0)[0]
    assert first[0] == "a&&b", "a single & would be taken as the menu's shortcut mark"
    first[3]()
    assert QGuiApplication.clipboard().text() == "a&b"


def test_a_tab_that_knows_no_session_shows_no_name(page, tmp_path):
    tool = tmp_path / "plain.sh"
    tool.write_text("#!/bin/sh\nsleep 5\n")
    tool.chmod(0o755)
    open_tab(page, [str(tool)], "plain")
    assert page.tab_actions(0)[0][0] != "plain"
