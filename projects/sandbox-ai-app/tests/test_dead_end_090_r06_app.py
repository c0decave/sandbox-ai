"""Dead-end round R06 of the 0.2.90 gate in the app (2026-12-28): what `sandbox-ai net allow|revoke` refuses for a
running sandbox - a restart gives it, the sandbox is paused - is offered right here (live_fixes: Restart with it,
Resume and go on), never its text with a command to copy."""
import json
import os
import types

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, live_fixes  # noqa: E402

RESTART = ["resume", "web", "--restart", "--address-by-name", "verified", "--allow-host", "*.example.org"]


def page_for(answer):
    """A sessions page whose host answers every `net ...` with ANSWER ((status, out, err)): what ran, what was said."""
    from sandbox_ai_app import ui
    ran, said = [], []

    class Recorder(backend.SandboxAI):
        def host_run(self, host, *args, timeout=120, input=None):
            ran.append((host, *args))
            return answer

    page = types.SimpleNamespace(sai=Recorder(), run_buttons=[], update_buttons=lambda: None,
                                 reported=lambda title, result, error, draft=None: said.append(result))
    page.network_run = lambda *a: ui.SandboxesPage.network_run(page, *a)
    return page, ran, said


def test_a_refused_allow_offers_the_restart_that_gives_it(qapp, monkeypatch):
    from sandbox_ai_app import ui
    refused = {"ok": False, "error": "it needs a restart", "refused": "it needs a restart", "code": "restart",
               "restart": RESTART, "resume": None, "fixes": []}
    page, ran, said = page_for((1, json.dumps(refused), ""))
    offered = []
    monkeypatch.setattr(live_fixes, "handled", lambda page_, sai, host, error, again, title, start=None:
                        offered.append((host, error.code, error.restart, start)) or True)
    monkeypatch.setattr(ui, "background", lambda function, *args, done=None, **kw: done(function(*args), None))
    ui.SandboxesPage.network_run(page, "ct1", "web", "allow", "Allow for web", ["--allow-host", "*.example.org"],
                                 None, True)
    assert ran == [("ct1", "net", "allow", "web", "--allow-host", "*.example.org", "--json")]
    assert offered == [("ct1", "restart", RESTART, "web")] and said == []  # (asked there: no text to copy)


def test_an_allow_done_with_json_says_its_words_not_the_json(qapp, monkeypatch):
    from sandbox_ai_app import ui
    page, ran, said = page_for((0, json.dumps({"ok": True, "output": "web: allowed until the sandbox ends"}), ""))
    monkeypatch.setattr(ui, "background", lambda function, *args, done=None, **kw: done(function(*args), None))
    ui.SandboxesPage.network_run(page, "local", "web", "allow", "Allow", ["--dns"], None, True)
    assert said == [(0, "web: allowed until the sandbox ends", "")]


def test_an_older_sandbox_ai_without_json_is_asked_as_before(qapp, monkeypatch):
    from sandbox_ai_app import ui
    page, ran, said = page_for((1, "", "sandbox-ai net: something"))
    monkeypatch.setattr(ui, "background", lambda function, *args, done=None, **kw: done(function(*args), None))
    ui.SandboxesPage.network_run(page, "ct1", "web", "revoke", "Revoke", ["--dns"], None, False)
    assert ran == [("ct1", "net", "revoke", "web", "--dns")] and said == [(1, "", "sandbox-ai net: something")]


# --- Pentest: no request filtering, for a run without a target of its own: asked for every host, then done --------

def test_pentest_all_without_a_scope_is_asked_for_every_host_and_sent(qapp, monkeypatch):
    from sandbox_ai_app import test_actions_profiles as tap, widgets
    sent, said = [], []
    tab = types.SimpleNamespace(owner=types.SimpleNamespace(run_name="web", say=said.append),
                                send=lambda args, done, **kw: sent.append(args), all_switched=lambda out, on: None)
    monkeypatch.setattr(widgets, "confirm", lambda *a, **k: True)
    refusal = "sandbox-ai approvals: " + tap.NO_SCOPE_SAID + " - the run has no target of its own ..."
    assert tap.ProfilePanel.all_unscoped(tab, refusal) is True
    assert sent == [["approvals", "all", "web", "on", "--scope", "all", "--json"]]
    monkeypatch.setattr(widgets, "confirm", lambda *a, **k: False)  # (declined: nothing sent, said why)
    sent.clear()
    assert tap.ProfilePanel.all_unscoped(tab, refusal) is True and sent == [] and said
    assert tap.ProfilePanel.all_unscoped(tab, "sandbox-ai approvals: something else") is False


def test_the_app_knows_sandbox_ais_words_for_no_scope():
    import importlib.util
    from pathlib import Path
    from sandbox_ai_app import test_actions_profiles as tap
    root = Path(os.environ.get("SANDBOX_AI_HOME") or Path(__file__).resolve().parents[3])
    text = (root / "sandbox" / "approvals_03_browser_guard_profiles_cli.py").read_text()
    assert f'ALL_NO_SCOPE = ("{tap.NO_SCOPE_SAID}' in text


# --- a lookup whose name points only into the LAN (nas.lan): opened by the human's choice here, not with a command ---

LAN_REFUSED = ("sandbox-ai approvals: nas.lan resolves only to non-public addresses (192.168.1.10: this host, your "
               "network or a VPN); open them anyway only if you mean it: --private")


def approvals_page(confirmed):
    from sandbox_ai_app import pages
    sent, asked = [], []
    page = types.SimpleNamespace(message=QtWidgets.QLabel(),
                                 answer=lambda decision, scope=None, entry=None, **kw: sent.append((decision, scope,
                                                                                                     entry, kw)))
    page.private_offered = lambda *a: pages.ApprovalsPage.private_offered(page, *a)
    return page, sent, asked


def test_a_lan_name_refused_is_offered_to_open_anyway(qapp, monkeypatch):
    from sandbox_ai_app import pages, widgets
    page, sent, asked = approvals_page(True)
    monkeypatch.setattr(widgets, "confirm", lambda parent, title, text, button, *a, **k: asked.append(text) or True)
    entry = ("claude-1", {"id": "1700000000-1-9", "kind": "dns", "name": "nas.lan"}, "ct1")
    assert pages.ApprovalsPage.private_offered(page, LAN_REFUSED, "allow", "run", entry) is True
    assert sent == [("allow", "run", entry, {"private": True})]
    assert "192.168.1.10" in asked[0] and "--private" not in asked[0]  # (the choice, no option to type)


def test_a_lan_name_declined_stays_unanswered(qapp, monkeypatch):
    from sandbox_ai_app import pages, widgets
    page, sent, asked = approvals_page(False)
    monkeypatch.setattr(widgets, "confirm", lambda *a, **k: False)
    entry = ("claude-1", {"id": "1700000000-1-9", "kind": "dns", "name": "nas.lan"}, "local")
    assert pages.ApprovalsPage.private_offered(page, LAN_REFUSED, "allow", "run", entry) is True
    assert sent == [] and "--private" not in page.message.text()
    assert pages.ApprovalsPage.private_offered(page, "something else", "allow", "run", entry) is False


def test_the_answer_with_private_is_one_option_here_and_on_a_host(qapp, monkeypatch):
    calls = []
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "call", lambda *args, timeout=0: calls.append(args) or (0, "", ""))
    sai.answer("1700000000-1-9", "allow", "run", private=True)
    assert calls[-1][:2] == ("approvals", "allow") and "--private" in calls[-1]
    assert "--private" in backend.ANSWER_OPTIONS  # (a host that does not know it says to update it)
    assert sai.answer("1700000000-1-9", "deny", "run", private=True)[0] == 2
