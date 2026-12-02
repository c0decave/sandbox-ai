"""The Approvals page's Allowed, Refused, Timed out and All tabs keep the answers of ended runs (user 2026-12-02: they
must not vanish when the session ends): greyed out, with the session's name, in the order of the answers like every other
row, with the buttons that need a live run (Allow, Deny, Ask again, Block, Release…) disabled and saying why - for this
machine's runs (sandbox-ai writes what a run asked and what was answered when it ends: approvals.keep_ended) and for
another host's (its `approvals list --json`, "ended": true)."""
import json
import os
import shutil
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtGui import QColor  # noqa: E402

from sandbox_ai_app import backend, pages, short_notices, theme, widgets  # noqa: E402

from test_approvals_allowed_tab import BASE, answer, ask, choose, env, fake_run, page, shown_ids, stamp  # noqa: E402,F401


def end_run(page, directory):
    """The run ends: what it asked and what was answered is kept (as the launcher does), its directory goes."""
    kept = page.sai.module("approvals").keep_ended(directory.parent)
    assert kept is not None
    shutil.rmtree(directory.parent)


def ended_run(env, page, name="old-session", answered=50, **kwargs):
    directory = fake_run(env, name)
    now = int(time.time())
    answer(directory, f"{BASE + 1}-7-1", now - 900, now - answered, **kwargs)
    answer(directory, f"{BASE + 2}-7-2", now - 800, now - answered - 100, decision="deny", scope="run")
    end_run(page, directory)
    return directory


def row_of(page, ident):
    return shown_ids(page).index(ident)


def test_the_answers_of_an_ended_run_stay_in_the_answered_tabs_greyed_out_with_the_sessions_name(env, page):
    ended_run(env, page)
    page.poll()
    choose(page, "allowed")
    assert shown_ids(page) == [f"{BASE + 1}-7-1"]
    assert "old-session" in page.open.item(0, 0).text()
    muted = QColor(theme.color("muted"))
    assert page.open.item(0, 0).foreground().color() == muted and page.open.item(0, 4).foreground().color() == muted
    assert "ended" in page.open.item(0, 4).text()
    assert "ended" in page.open.item(0, 0).toolTip()
    choose(page, "refused")
    assert shown_ids(page) == [f"{BASE + 2}-7-2"]
    choose(page, "all")
    assert shown_ids(page) == [f"{BASE + 1}-7-1", f"{BASE + 2}-7-2"]
    choose(page, "open")
    assert shown_ids(page) == []
    assert page.state_tabs.tabText(1).endswith("(1)") and page.state_tabs.tabText(2).endswith("(1)")


def test_an_ended_run_is_sorted_in_with_the_answers_of_the_runs_that_live(env, page):
    now = int(time.time())
    ended_run(env, page, answered=300)  # answered 300 s ago
    live = fake_run(env, "live-session")
    answer(live, f"{BASE + 9}-8-9", now - 500, now - 100)
    answer(live, f"{BASE + 8}-8-8", now - 500, now - 600)
    page.poll()
    choose(page, "allowed")
    assert shown_ids(page) == [f"{BASE + 9}-8-9", f"{BASE + 1}-7-1", f"{BASE + 8}-8-8"]
    assert page.open.item(0, 0).foreground().color() != QColor(theme.color("muted")), "a live run is not greyed"
    assert page.open.item(1, 0).foreground().color() == QColor(theme.color("muted"))
    assert "ago" in page.open.item(1, 3).text() and "?" not in page.open.item(1, 3).text()


def test_nothing_that_needs_a_live_run_is_offered_for_an_ended_answer(env, page):
    ended_run(env, page)
    page.poll()
    choose(page, "allowed")
    page.open.selectRow(0)
    page.update_buttons()
    for button in (page.allow_button, page.allow_run_button, page.allow_always_button, page.deny_button,
                   page.deny_once_button, page.block_button, page.ask_again_button):
        assert not button.isEnabled(), button.text()
        assert "ended" in button.toolTip(), (button.text(), button.toolTip())
    entry = page.current()
    assert "ended" in page.fits(entry, "deny") and "ended" in page.fits(entry, "ask-again")
    assert page.past_actions(entry) == []
    assert "ended" in page.answer_rules(entry)["allow"]
    assert "ended" in page.release_refused(entry, "run") and "ended" in page.add_release_refused(entry)
    assert "ended" in pages.name_refused(page, entry, "run")


def test_an_ended_answer_cannot_be_answered_by_a_key_either(env, page, monkeypatch):
    ended_run(env, page)
    page.poll()
    choose(page, "allowed")
    page.open.selectRow(0)
    sent = []
    monkeypatch.setattr(page.sai, "answer", lambda *args, **kwargs: sent.append(args) or (0, "", ""))
    page.act("deny")
    page.act("ask-again")
    assert sent == []


def test_another_hosts_ended_answers_are_greyed_and_unchangeable_too(env, page):
    now = int(time.time())
    far = [{"id": f"{BASE + 5}-3-1", "run": "far-1", "sandbox": "far-1 (~/p, name far-session)", "kind": "connect",
            "time": stamp(now - 900), "question": "connect to 192.0.2.50:443", "state": "allowed",
            "answered": stamp(now - 200), "ended": True, "ended_at": stamp(now - 100), "answerable": False,
            "actions": ["allow", "deny", "ask-again"], "max_scope": "always",
            "result": {"decision": "allow", "scope": "run"}}]
    page.remote["far"] = backend.remote_questions("far", far, page.sai.question_id)
    page.poll()
    choose(page, "allowed")
    assert shown_ids(page) == [f"{BASE + 5}-3-1"]
    assert "far-session" in page.open.item(0, 0).text()
    assert page.open.item(0, 0).foreground().color() == QColor(theme.color("muted"))
    page.open.selectRow(0)
    page.update_buttons()
    assert not page.deny_button.isEnabled() and "ended" in page.deny_button.toolTip()
    assert not page.ask_again_button.isEnabled()
    assert page.past_actions(page.current()) == [], "whatever that host offers: the run is over"


def test_the_ended_ones_leave_with_their_days(env, page):
    directory = ended_run(env, page)
    page.poll()
    choose(page, "allowed")
    assert len(shown_ids(page)) == 1
    store = env / "state" / "sandbox-ai" / "approvals-ended"
    for path in store.iterdir():
        old = time.time() - 40 * 86400
        os.utime(path, (old, old))
    page.poll()
    assert shown_ids(page) == []


def test_the_scan_reads_the_ended_store_again_only_when_it_changed(env, page, monkeypatch):
    ended_run(env, page)
    calls = []
    real = page.sai.module("approvals").ended_listed
    monkeypatch.setattr(page.sai.module("approvals"), "ended_listed", lambda *a, **k: calls.append(1) or real(*a, **k))
    page.poll()
    page.poll()
    page.poll()
    assert len(calls) == 1
    ended_run(env, page, "other-session")
    page.poll()
    assert len(calls) == 2
