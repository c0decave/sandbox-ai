"""Round 3, the app's side of what fix/087-r3a left: R3 (an MCP server for a running start on a macOS host: the CLI
answers code "restart" with `mcp attach SERVER START --restart` - the app asks the restart question and runs it)."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QWidget  # noqa: E402

from sandbox_ai_app import backend, live_fixes, restart_question, widgets  # noqa: E402


def test_the_restart_words_of_an_mcp_attach_are_taken():
    words = ["mcp", "attach", "demo", "aud3", "--restart"]
    assert restart_question.checked_words("aud3", words) == words
    assert restart_question.name_of(words) == "aud3" and restart_question.options_of(words) == []
    assert "demo" in restart_question.what_of(words)
    assert restart_question.checked_words("aud3", ["mcp", "attach", "demo", "aud3", "--restart", "--force"]) is None
    assert restart_question.checked_words("aud3", ["mcp", "attach", "de mo;rm", "aud3", "--restart"]) is None
    assert restart_question.checked_words("aud3", ["mcp", "remove", "demo", "aud3", "--restart"]) is None
    assert restart_question.name_of(["resume", "aud3", "--restart", "--browser"]) == "aud3"
    assert restart_question.options_of(["resume", "aud3", "--restart", "--browser"]) == ["--browser"]


def test_an_mcp_attach_that_needs_a_restart_asks_once_and_restarts_on_the_host(qapp, monkeypatch):
    out = json.dumps({"ok": False, "code": "restart", "refused": "on macOS a running start cannot take an MCP server",
                      "restart": ["mcp", "attach", "demo", "aud3", "--restart"]})
    refused = live_fixes.refusal((1, out, ""))
    assert refused is not None and refused.code == "restart"
    asked, ran = [], []
    monkeypatch.setattr(restart_question, "ask_first", lambda page, action, title, text, accept, **k:
                        asked.append((action, text)) or True)
    monkeypatch.setattr(restart_question, "restart_in_tab", lambda page, sai, host, name, words:
                        ran.append((host, name, words)))
    page = QWidget()
    assert live_fixes.handled(page, object(), "mac", refused, lambda: None, "Add MCP server", start="aud3") is True
    assert [action for action, _ in asked] == ["start-restart"]
    assert "demo" in asked[0][1] and "aud3" in asked[0][1] and "cannot take an MCP server" in asked[0][1]
    assert ran == [("mac", "aud3", ["mcp", "attach", "demo", "aud3", "--restart"])]


def test_the_restart_runs_the_hosts_own_command_in_a_terminal_tab(qapp, monkeypatch):
    from sandbox_ai_app import secret_copy, team_build
    tabs, gated = [], []

    class Sai:
        def host_terminal(self, host, *words):
            return ["ssh", host, "sandbox-ai", *words]

    class Page(QWidget):
        def terminal(self, argv, title, embedded=None):
            tabs.append(argv)
    monkeypatch.setattr(secret_copy, "gate", lambda page, host, options, run, **k: (gated.append(options), run(), True)[2])
    monkeypatch.setattr(team_build, "restart", lambda page, sai, host, name, values, argv, open_tab: open_tab(argv))
    restart_question.restart_in_tab(Page(), Sai(), "mac", "aud3", ["mcp", "attach", "demo", "aud3", "--restart"])
    assert tabs == [["ssh", "mac", "sandbox-ai", "mcp", "attach", "demo", "aud3", "--restart"]] and gated == [[]]


def test_the_checkout_folder_is_checked_when_it_is_saved(qapp, tmp_path):
    """Round 2's A1, the field's half: a folder that holds no sandbox-ai was saved on every keystroke and the app
    did not start any more."""
    from sandbox_ai_app import settings
    saved = []

    class Bare(QWidget):
        save_home = settings.SettingsDialog.save_home

        def save(self, key, value):
            saved.append((key, value))
    dialog = Bare()
    dialog.home_problem = QtWidgets.QLabel(dialog)
    dialog.home_problem.hide()
    assert dialog.save_home(str(tmp_path / "nowhere")) is False and saved == []
    assert not dialog.home_problem.isHidden() and "holds no sandbox-ai" in dialog.home_problem.text()
    good = tmp_path / "checkout" / "sandbox"
    good.mkdir(parents=True)
    (good / "agent_sandbox.py").write_text("")
    (good / "main.py").write_text("")
    assert backend.holds_sandbox_ai(tmp_path / "checkout") and backend.holds_sandbox_ai(good)
    assert dialog.save_home(str(tmp_path / "checkout")) is True
    assert dialog.save_home("") is True, "empty: the sandbox-ai command"
    assert saved == [("sandbox_ai_home", str(tmp_path / "checkout")), ("sandbox_ai_home", "")]
    assert dialog.home_problem.isHidden()


def test_resume_with_of_a_hosts_session_offers_the_board_page(qapp, monkeypatch):
    """A12: Resume with… › On the Board page… was greyed for a host's session ("not known here (a session of
    another host…)"): its start is read there (session new-from NAME --json: the plan only)."""
    from sandbox_ai_app import ui_sessions_live

    class Sai:
        def session_new_from(self, name, host="local", **kw):
            assert not kw, "the plan only: nothing started, no name"
            return {"agent": "claude", "options": ["--workspace", "/srv/app", "--browser"], "agent_args": ["-c"],
                    "problems": []}

    assert ui_sessions_live.start_of_plan(Sai().session_new_from("aud3", "mac")) == (
        "claude", ["--workspace", "/srv/app", "--browser"], ["-c"])
    assert ui_sessions_live.start_of_plan(None) is None  # (an older sandbox-ai there: not answered)
    assert ui_sessions_live.start_of_plan({"problems": ["x"]}) is None

    # the page: the host's servers and the session's start read in one background call, then the dialog with it
    seen, wanted = [], []

    class Instance:
        kind, state, ident = "session", "stopped", None

    mixin = next(value for value in vars(ui_sessions_live).values() if isinstance(value, type)
                 and "resume_with" in vars(value))

    class Host(Sai):
        def host_mcp_servers(self, host):
            return [("demo", {})]

    class Bare(QWidget):
        resume_with = mixin.resume_with
        sai = Host()
        resume_with_button = None

        def start_host(self, instance):
            return "mac", "aud3"

        def resume_dialog(self, instance, host, name, servers, start=None):
            seen.append((host, name, servers, start))
    monkeypatch.setattr(ui_sessions_live, "background", lambda function, *a, done, **k: done(function(), None))
    Bare().resume_with(Instance())
    assert seen == [("mac", "aud3", ["demo"], ("claude", ["--workspace", "/srv/app", "--browser"], ["-c"]))]
