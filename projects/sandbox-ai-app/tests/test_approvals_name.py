"""A connection question whose name can be proven offers the NAME beside its address (sandbox-ai approvals allow ID
--name): the Approvals page's Allow the name (once, for this run, always) - its menu, the table's right-click menu,
the Questions window, a question's notification - each one click, capped as the address's scope is; never offered
where the name cannot be proven. Allowed now lists the addresses that passed by name apart (never revoked there).
Settings: address_by_name (follow, the default; verified; ask)."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import approvals_sections, backend, i18n, pages, settings, widgets  # noqa: E402
from test_approvals_buttons import env, fake_run, page, question, select  # noqa: E402,F401  (fixtures)

NAMED = {"kind": "connect", "destination": "93.184.216.34:443", "address": "93.184.216.34", "port": 443,
         "protocol": "tls", "host": "cdn.example.com",
         "name_offer": {"name": "cdn.example.com", "proof": "certificate", "claimed": "sni"}}
UNNAMED = {"kind": "connect", "destination": "192.0.2.7:8443", "address": "192.0.2.7", "port": 8443}


def answers_to(page, monkeypatch):
    calls = []

    def answer(ident, decision, scope="once", name=False, open_only=False):
        calls.append((ident, decision, scope, name))
        return 0, "done", ""
    monkeypatch.setattr(page.sai, "answer", answer)
    return calls


def test_allow_the_name_answers_with_its_scope(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-1-1", **NAMED)
    page.poll()
    calls = answers_to(page, monkeypatch)
    select(page, "1763600000-1-1")
    button = page.allow_name_button
    assert button.text() == "Allow the name" and button.isEnabled()
    assert "cdn.example.com at every address that proves to be it (its certificate" in button.toolTip()
    # (Allow the name at every address is shown only where it is offered: tests/test_approvals_every_address.py)
    assert [a.text() for a in button.menu().actions() if a.isVisible()] == [
        "Allow the name once", "Allow the name for this run", "Allow the name always"]
    assert all(a.isEnabled() for a in button.menu().actions() if a.isVisible())
    page.name_actions["run"].trigger()
    assert wait(lambda: calls and not page.answers)
    assert calls == [("1763600000-1-1", "allow", "run", True)]
    assert widgets.SHOWN == [], "one click, no question first"


def test_not_offered_where_the_name_cannot_be_proven(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763600000-2-1", **UNNAMED)
    page.poll()
    select(page, "1763600000-2-1")
    assert not page.allow_name_button.isEnabled()
    assert "names no host name" in page.allow_name_button.toolTip()
    assert not any(a.isEnabled() for a in page.name_actions.values())


def test_the_runs_security_mode_caps_the_names_scope(env, qapp, page):
    directory = fake_run(env, mode={"name": "paranoid", "approval_scope": "once"})
    question(directory, "1763600000-3-1", **NAMED)
    page.poll()
    select(page, "1763600000-3-1")
    assert page.name_actions["once"].isEnabled()
    assert not page.name_actions["run"].isEnabled() and not page.name_actions["always"].isEnabled()
    assert "security mode" in page.name_actions["run"].toolTip()


def test_the_right_click_menu_and_the_questions_window_have_it(env, qapp, page, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-4-1", **NAMED)
    page.poll()
    select(page, "1763600000-4-1")
    texts = [text.strip() for text, _ in widgets.menu_entries(widgets.menu_of(page.open))]
    # (one entry for the name: Release more › All addresses of NAME - tests/test_approvals_release.py)
    assert "All addresses of cdn.example.com" in texts and "For this run" in texts and "Always" in texts
    answers = []
    monkeypatch.setattr(page, "answer", lambda decision, scope=None, **kwargs: answers.append(
        (decision, scope, kwargs.get("name"))))
    window = pages.QuestionsWindow(page)
    try:
        window.show_questions()
        assert window.allow_name_button.isEnabled()
        window.name_actions["always"].trigger()
        assert answers == [("allow", "always", True)]
    finally:
        window.deleteLater()


def test_another_hosts_question_keeps_its_checked_offer(env, qapp, page, wait, monkeypatch):
    remote = backend.RemoteQuestion("ct1", {"id": "1763600000-5-1", "run": "claude-r", "kind": "connect",
                                            "question": "connect to 93.184.216.34:443", "max_scope": "always",
                                            "seconds_left": 40,
                                            "name_offer": {"name": "cdn.example.com", "proof": "resolver"}})
    assert backend.name_offer(remote) == ("cdn.example.com", "resolver")
    bad = backend.RemoteQuestion("ct1", {"id": "1763600000-5-2", "kind": "connect", "question": "x",
                                         "name_offer": {"name": "*.example.com", "proof": "resolver"}})
    assert backend.name_offer(bad) is None, "a wildcard is never offered"
    sent = []
    monkeypatch.setattr(page.sai, "host_answer", lambda host, argv, timeout=None: sent.append((host, argv)) or
                        (0, "done", ""))
    page.questions[("ct1", "claude-r", "1763600000-5-1")] = ("claude-r", remote, "ct1")
    page.answer("allow", "run", entry=("claude-r", remote, "ct1"), name=True)
    assert wait(lambda: sent)
    assert sent[0] == ("ct1", ["approvals", "allow", "1763600000-5-1", "--scope", "run", "--name"])


def test_the_notification_offers_the_name_for_the_run_and_always(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763600000-6-1", **NAMED)
    page.poll()

    class Window:
        approvals = page
        question_actions = __import__("sandbox_ai_app.ui", fromlist=["MainWindow"]).MainWindow.question_actions

        def open_question(self, key):
            pass

        def answer_question(self, key, decision, scope, name=False):
            pass
    key = next(iter(page.questions))
    labels = [label for label, _ in Window().question_actions(key)]
    assert "Allow the name for this run" in labels and "Allow the name always" in labels
    assert "Allow the name once" not in labels  # (a notification has room for few buttons)


def test_allowed_now_lists_what_passed_by_name_apart(qapp):
    rows = approvals_sections.allowed_rows({"https": [], "by_name": [
        {"address": "93.184.216.34", "port": 443, "names": ["cdn.example.com"]},
        {"address": "2606:2800::1", "port": 443, "names": ["cdn.example.com"]}]})
    assert [(r["destination"], r["names"], r["kind"], r["revoke"]) for r in rows] == [
        ("93.184.216.34:443", "cdn.example.com", "passed by name", None),
        ("[2606:2800::1]:443", "cdn.example.com", "passed by name", None)]
    assert "not released by you" in rows[0]["why"]


def test_settings_save_address_by_name(env, qapp, monkeypatch):
    saved = []
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "save_sandbox_default", lambda key, value: saved.append((key, value)))
    dialog = settings.SettingsDialog(sai) if hasattr(settings, "SettingsDialog") else None
    if dialog is None:
        pytest.skip("no SettingsDialog")
    try:
        box = dialog.address_by_name
        assert [box.itemData(i) for i in range(box.count())] == ["follow", "verified", "ask"]
        assert box.currentData() == "follow"
        box.setCurrentIndex(box.findData("ask"))
        box.setCurrentIndex(box.findData("verified"))
        box.setCurrentIndex(box.findData("follow"))
        assert saved == [("address_by_name", "ask"), ("address_by_name", "verified"), ("address_by_name", None)]
    finally:
        dialog.deleteLater()


def test_every_new_text_is_in_german(qapp):
    for text in ("Allow the name", "Allow the name once", "Allow the name for this run", "Allow the name always",
                 "passed by name", "Addresses of released names", "ask about each address",
                 "pass once the name is proven", "follow the name to all its addresses (the default)"):
        assert i18n.TEXTS[text]["de"] and i18n.TEXTS[text]["de"] != text
