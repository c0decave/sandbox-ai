"""ARTEX console… on the right click (review round 4 of 0.2.84, finding 5; the project's rule: every command of a
list's buttons is also on its right click): a session's row on the Sessions page and its terminal tab offer it for a
start with ARTEX, greyed with why while it does not run; a double-click on ARTEX's part row opens the console
instead of the Board."""
import inspect
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, terminal_entries, widgets  # noqa: E402
from test_artex_console_app import ARTEX_PART, FakeSai, Page, instance  # noqa: E402
from test_remote_parity import MADE, SESSION, answer, cleaned, env, sai, sandboxes, synchronous  # noqa: E402,F401

needs_home = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def with_artex(found, state="running"):
    found.record = {**(found.record or {}), "artex": True}
    found.state = state
    return found


def entry_of(entries, text="ARTEX console…"):
    return next((e for e in entries if isinstance(e, tuple) and e and e[0] == text), None)


@needs_home
def test_the_session_row_s_right_click_offers_artex_s_console(sandboxes, monkeypatch):
    page, found = sandboxes
    assert entry_of(page.table_menu_entries()) is None, "no ARTEX: no entry"
    with_artex(found)
    opened = []
    monkeypatch.setattr(page, "open_artex_console", lambda inst, opener=None: opened.append(inst))
    entry = entry_of(page.table_menu_entries())
    assert entry is not None and entry[1] is True, entry
    entry[3]()
    assert opened == [found]
    found.state = "stopped"
    entry = entry_of(page.table_menu_entries())
    assert entry[1] is False and entry[2], entry


def test_a_terminal_tab_s_right_click_offers_it_too():
    page = Page(FakeSai(), with_artex(instance()))

    class Tab(terminal_entries.TabEntries):
        pass
    tab = Tab()
    tab.sessions_page = lambda: page
    entry = tab.artex_entry(page.inst)
    assert entry[0] == "ARTEX console…" and entry[1] is True
    tab.sessions_page = None
    assert tab.artex_entry(page.inst) is None
    from sandbox_ai_app import terminal
    assert "self.artex_entry(instance)" in inspect.getsource(terminal.TerminalsPage.tab_actions)


def test_a_double_click_on_artex_s_part_opens_its_console_not_the_board(monkeypatch):
    page = Page(FakeSai(), instance())
    opened, boards = [], []
    monkeypatch.setattr(page, "open_artex_console", lambda inst, opener=None: opened.append(inst), raising=False)
    monkeypatch.setattr(page, "show_part_on_board", lambda *a, **k: boards.append(a), raising=False)
    assert page.open_component(object()) is True
    assert opened == [page.inst] and boards == []
    gone = {**ARTEX_PART, "state": "not running", "why": "ARTEX ended (exit 69)"}
    monkeypatch.setattr(page, "component_at", lambda item: (page.inst, gone))
    warned = []
    monkeypatch.setattr(widgets, "inform", lambda *a, **k: warned.append(a))
    opened.clear()
    page.open_component(object())
    assert opened == [], "an ARTEX that does not run: its console is not asked for"
    assert warned and "ARTEX ended" in warned[-1][2], warned
