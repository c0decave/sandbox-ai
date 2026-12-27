"""The one restart question wherever a running session can get something only with a restart (restart_question.py):
the Sessions page's Restart with… (its right click and a terminal tab's menu with it, the Operator's Resources), the
Credentials page's kinds a running sandbox gets only so (a publish login, an identity, a VPN or Tor profile) - each
asked once, naming why in one clause (the inventory's words, the same as sandbox-ai's session_parts.RESTART), and on
yes `sandbox-ai resume NAME --restart OPTION [VALUE]` in a terminal tab on the session's host. Security-critical
options get the restart, never a live shortcut."""
import importlib.util
import os
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, credentials_page, restart_question as RQ, widgets  # noqa: E402
from test_remote_parity import MADE, SESSION, answer, cleaned, env, sai, sandboxes, synchronous  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
RUN = "wild-dromouse"


def session_parts():
    spec = importlib.util.spec_from_file_location("parts_for_app", Path(os.environ.get("SANDBOX_AI_HOME") or
                                                                         Path(__file__).resolve().parents[3])
                                                  / "sandbox/session_parts.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture(autouse=True)
def team_image_read_at_once(monkeypatch):
    """A restart reads whether the host has the team image its agents need (team_build, in the background; tested in
    test_team_image_restart_app): here at once - these stand-ins name no other agent, so the restart is as it was."""
    from sandbox_ai_app import team_build

    def at_once(function, *args, done, **kw):
        try:
            result = function(*args)
        except Exception as exc:  # noqa: BLE001 - as background hands it on
            return done(None, exc)
        return done(result, None)
    monkeypatch.setattr(team_build, "background", at_once)


@pytest.fixture
def asked(monkeypatch):
    questions = []

    def ask_first(parent, action, title, text, accept, detail=None, details=None, reject=None):
        questions.append((action, text))
        return True
    monkeypatch.setattr(RQ, "ask_first", ask_first)
    return questions


def test_the_apps_reasons_are_sandbox_ais_for_every_restart():
    parts = session_parts()
    assert set(RQ.WHY) == set(parts.RESTART)
    assert {option: str(text) for option, text in RQ.WHY.items()} == parts.RESTART, "the same words"
    assert all(option in parts.RESTART for _, _, option, _ in RQ.COMPONENTS)
    assert not {option for _, _, option, _ in RQ.COMPONENTS} & set(parts.LIVE), "nothing live is offered as a restart"


@pytest.mark.parametrize("key, option, value", [
    ("display", "--gui", None), ("sound", "--audio", "virtual"), ("gpu", "--gpu", "nvidia"), ("vpn", "--vpn", "tor-1"),
    ("cairn", "--cairn", None), ("artex", "--artex", None), ("tmp", "--tmp-size", "8g"),
    ("nested", "--nested-containers", None), ("identity", "--identity", "work"), ("publish", "--publish", "npm")])
def test_restart_with_asks_once_with_why_and_restarts_with_it(sandboxes, asked, monkeypatch, key, option, value):
    page, instance = sandboxes
    opened = []
    monkeypatch.setattr(page, "terminal", lambda argv, title, **kw: opened.append(argv))
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: (value, True))
    monkeypatch.setattr(QtWidgets.QInputDialog, "getItem", lambda *a, **k: (value, True))
    monkeypatch.setattr(widgets, "AUTO_CHOICE", key)
    page.update_buttons()
    button = page.run_named["restart-with"]
    assert button.isEnabled(), button.toolTip()
    assert page.restart_with() is True
    what = " ".join([option, *([value] if value else [])])
    assert len(asked) == 1 and asked[0][0] == "start-restart"
    assert asked[0][1].startswith(f"{RUN} needs a restart for {what}: restart it now with {what}? Its state is kept")
    assert asked[0][1].endswith(str(RQ.WHY[option])), "why, in one clause"
    assert opened == [["ssh", "-tt", "ct1", "sandbox-ai", "resume", RUN, "--restart", *what.split()]]


def test_a_value_that_is_no_option_value_is_never_sent(sandboxes, asked, monkeypatch):
    page, _instance = sandboxes
    opened = []
    monkeypatch.setattr(page, "terminal", lambda argv, title, **kw: opened.append(argv))
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("--no-proxy", True))
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "vpn")
    assert page.restart_with() is False and not asked and not opened


def test_restart_with_is_in_the_right_click_and_not_for_a_stopped_session(sandboxes):
    page, instance = sandboxes
    page.update_buttons()
    add = next(entry for entry in page.run_menu_entries() if isinstance(entry, widgets.MenuGroup) and
               page.run_named["add-mcp"] in entry.entries)
    assert add.entries[-1] is page.run_named["restart-with"], "Add… ▸ Restart with… (a terminal tab's menu too)"
    instance.state = "stopped"
    page.update_buttons()
    # (round 3, A5: a stopped session's button is marked, its click resumes it and goes on - no greyed button)
    assert page.run_named["restart-with"].property("fix") == "true"


@pytest.mark.parametrize("kind, option, value", [("publish", "--publish", "npm"), ("vpn", "--vpn", "tor-1"),
                                                  ("identities", "--identity", "work")])
def test_the_credentials_kinds_that_need_a_restart_ask_the_one_question(qapp, sai, asked, monkeypatch, kind, option,
                                                                        value):
    answer(sai, ["list", "--json"], [SESSION, {**SESSION, "name": "other", "id": "s-2"}])
    monkeypatch.setattr(sai, "has_identities", lambda: True)
    page = credentials_page.CredentialsPage(sai, lambda *a, **k: None)
    MADE.append(page)
    opened = []
    page.terminal = lambda argv, title, **kw: opened.append(argv)
    monkeypatch.setattr(page, "host", lambda: "ct1")
    monkeypatch.setattr(credentials_page, "background", synchronous)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", RUN)
    box = {"publish": page.publish, "vpn": page.vpn, "identities": page.identities}[kind]
    assert box.give_button.isEnabled() and "Only a restart" in box.give_button.toolTip()
    page.give_by_restart(box, kind, value)
    assert len(asked) == 1 and f"needs a restart for {option} {value}" in asked[0][1]
    assert opened == [["ssh", "-tt", "ct1", "sandbox-ai", "resume", RUN, "--restart", option, value]]
    asked.clear()
    page.give_by_restart(box, kind, None)
    assert not asked, "nothing chosen: nothing asked"


def test_the_operator_has_restart_with_beside_the_resources(qapp):
    source = (Path(__file__).resolve().parents[1] / "sandbox_ai_app/operator_window.py").read_text()
    assert 'self.act("run", "restart-with")' in source
