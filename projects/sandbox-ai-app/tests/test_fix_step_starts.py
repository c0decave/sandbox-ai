"""Starts outside the Board read what they lack first (direct-fix round 0.2.87, G2): Copy/Move of a session to a host
asks the TARGET host (its `session plan` start there, `AGENT --no-config OPTIONS --fix-plan`), New from this sandbox,
the board import, the team start - each the one question of fix_step, made on that host, then the action. Before, each
ended in the host's refusal: "It failed (exit N): see what sandbox-ai said below" with the copy-text of the fixes."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, widgets  # noqa: E402
from test_fix_step_resume import BUILD, TITLE  # noqa: E402
from test_session_transfer import at_once, dialog_of, sai, ui  # noqa: E402,F401


def recorder(sai, monkeypatch, plan):
    """sai.host_run records what runs on a host; a fix's command takes it off PLAN."""
    ran = []

    def host_run(host, *args, timeout=120, **kw):
        ran.append((host, args))
        for item in list(plan):
            if any(tuple(command[1:]) == args for command in item["commands"]):
                plan.remove(item)
        return 0, "", ""
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(sai, "fix_questions", lambda: "all")
    return ran


def test_a_copy_reads_the_target_hosts_plan_makes_it_there_then_copies(ui, sai, monkeypatch):
    plan = [dict(BUILD)]
    read = []
    monkeypatch.setattr(sai, "transfer_fix_plan", lambda name, host, maps=(): read.append((name, host, list(maps)))
                        or {"fixes": plan, "questions": "all", "mode": "medium"})
    ran = recorder(sai, monkeypatch, plan)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    dialog, succeeded = dialog_of(ui, sai, monkeypatch)
    dialog.host.set_host("ct2")
    dialog.edits["/srv/data"].setText("/data")
    sai.answer = (0, "sandbox-ai session copy: web runs on ct2\n", "")
    widgets.SHOWN.clear()
    dialog.go_button.click()
    assert read[0] == ("web", "ct2", [("/srv/data", "/data")]), "the target's plan, with the folders as moved"
    assert ("ct2", ("build", "claude")) in ran, "made on the target host"
    assert sai.calls[-1][:4] == ("session", "copy", "web", "ct2") and succeeded == ["ct2"]
    asked = [text for title, text, _ in widgets.SHOWN if title == TITLE]
    assert asked and "the copy of web to ct2" in asked[0] and "on ct2" in asked[0]


def test_cancel_copies_nothing(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "transfer_fix_plan", lambda name, host, maps=(): {"fixes": [dict(BUILD)]})
    ran = recorder(sai, monkeypatch, [])
    dialog, succeeded = dialog_of(ui, sai, monkeypatch, move=True)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    monkeypatch.setattr(ui, "answer_yes", True)
    dialog.check_button.click()
    assert not [call for call in sai.calls if call[:2] == ("session", "move")] and not ran and not succeeded


def test_the_backend_asks_the_target_what_the_copy_starts_with(sai, monkeypatch):
    sai.answer = (0, json.dumps({"agent": "codex", "options": ["--mcp", "jadx", "--workspace", "/srv/w"]}), "")
    asked = []
    monkeypatch.setattr(sai, "host_fix_plan", lambda host, agent, argv: asked.append((host, agent, argv)) or {})
    sai.transfer_fix_plan("web", "ct1", [("/srv/w", "/data/w")])
    assert sai.calls[-1] == ("session", "plan", "web", "--map=/srv/w=/data/w", "--json")
    assert asked == [("ct1", "codex", ["--no-config", "--mcp", "jadx", "--workspace", "/srv/w"])]
    sai.answer = (1, "", "sandbox-ai session: no session web")
    with pytest.raises(ValueError):
        sai.transfer_fix_plan("web", "ct1")


def test_new_from_this_sandbox_makes_what_the_new_start_lacks_on_its_host_then_starts(ui, sai, monkeypatch):
    from sandbox_ai_app import session_new_dialogs as SND
    from test_session_new_app import PLAN
    from test_session_transfer import session
    monkeypatch.setattr(SND, "background", at_once)
    monkeypatch.setattr(sai, "session_new_supported", lambda host="local": True)
    plan = [dict(BUILD)]
    asked = []
    monkeypatch.setattr(sai, "host_fix_plan", lambda host, agent, argv: asked.append((host, agent, argv))
                        or {"fixes": plan, "questions": "all", "mode": "medium"})
    sai.answer = (0, json.dumps(PLAN), "")
    dialog = SND.NewFromDialog(None, sai, session(), True)
    real = sai.host_run
    ran = recorder(sai, monkeypatch, plan)
    fixes_run = sai.host_run
    monkeypatch.setattr(sai, "host_run", lambda host, *args, **kw: real(host, *args, **kw)
                        if args[:2] == ("session", "new-from") else fixes_run(host, *args, **kw))
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    widgets.SHOWN.clear()
    dialog.start_button.click()
    assert asked[0] == ("local", "codex", ["--no-config", *PLAN["options"]])
    assert len(asked) == 2 and asked[1] == asked[0], "read again after the fix"
    assert ("local", ("build", "claude")) in ran
    assert sai.calls[-1][:3] == ("session", "new-from", "web") and "--start" in sai.calls[-1]
    asked_texts = [text for title, text, _ in widgets.SHOWN if title == TITLE]
    assert asked_texts and "the new sandbox web-2" in asked_texts[0]
    # Cancelled: nothing starts, and Start is offered again.
    plan.append(dict(BUILD))
    sai.calls.clear()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    dialog = SND.NewFromDialog(None, sai, session(), True)
    dialog.start_button.click()
    assert not [call for call in sai.calls if "--start" in call] and dialog.start_button.isEnabled()


def test_a_team_start_makes_what_its_members_lack_on_its_host_before_the_terminal_opens(ui, sai, monkeypatch):
    from PySide6.QtWidgets import QDialog
    from sandbox_ai_app import team_page
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                        {"name": "lab", "kind": "ssh", "ssh": "a@192.0.2.1"}])
    monkeypatch.setattr(sai, "host_vpn_profiles", lambda host_: [])
    monkeypatch.setattr(sai, "team_start_argv", lambda host_, *a, **k: ["ssh", host_, "sandbox-ai", "team", "start"])
    plan, read = [dict(BUILD)], []
    monkeypatch.setattr(sai, "team_fix_plan", lambda host_, name, agents, workspace, options=(), **kw:
                        read.append((host_, name, list(agents), workspace)) or
                        {"fixes": plan, "questions": "all", "mode": "medium"})
    ran = recorder(sai, monkeypatch, plan)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    opened = []
    page = team_page.TeamPage(sai, lambda argv, title, **kw: opened.append(argv))
    monkeypatch.setattr(team_page, "background", at_once)
    page.hosts.set_host("lab")

    def start(dialog):
        dialog.name.setText("duo")
        dialog.members["codex"].setChecked(True)
        dialog.workspace.setText("/srv/w")
        dialog.accept()
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(team_page.StartDialog, "exec", start)
    widgets.SHOWN.clear()
    page.start()
    assert read and read[0][0] == "lab" and read[0][1] == "duo" and "codex" in read[0][2]
    assert ("lab", ("build", "claude")) in ran and opened, "made on lab, then the terminal opened"
    assert any("the team duo" in text for title, text, _ in widgets.SHOWN if title == TITLE)
    plan.append(dict(BUILD))
    opened.clear()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    page.start()
    assert opened == [], "cancelled: no terminal"
    page.deleteLater()


def test_the_backend_reads_the_team_plan_on_its_host(sai, monkeypatch):  # noqa: F811
    ran = []
    answers = [(0, json.dumps({"fixes": [BUILD], "questions": "all", "mode": "medium"}), ""),
               (1, json.dumps({"fixes": [], "error": "duo-codex: --dns is not allowed"}), ""),
               (2, "", "sandbox-ai team: error: unrecognized arguments: --fix-plan")]
    monkeypatch.setattr(sai, "host_run", lambda host, *args, **kw: ran.append((host, args)) or answers.pop(0))
    plan = sai.team_fix_plan("lab", "duo", ["claude", "codex"], "/srv/w", ["--allow-pypi"])
    assert [item["id"] for item in plan["fixes"]] == ["image:claude"]
    host_, args = ran[0]
    assert host_ == "lab" and args[:2] == ("team", "start") and args[args.index("--fix-plan") + 1] == "duo"
    assert args[args.index("--") + 1:][-1] == "--allow-pypi" and "--no-login-question" in args
    with pytest.raises(ValueError, match="--dns is not allowed"):
        sai.team_fix_plan("lab", "duo", ["claude", "codex"], "/srv/w")
    with pytest.raises(backend.HostTooOld):
        sai.team_fix_plan("lab", "duo", ["claude", "codex"], "/srv/w")
