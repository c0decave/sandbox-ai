"""Skills, subagents, commands and plugins for a RUNNING sandbox in the app, offscreen: the Sessions page's Add
skills/plugins… and Remove skills/plugins… (buttons and the right click), the Kits page's Give to a running sandbox…
(a kit, or a skill or plugin chosen in What it brings, to a running start of this machine or a host), each asked first
(kits-attach, kits-detach), and the agent's restart inside the sandbox offered where it reads the addition only when it
starts (agent-restart). Against stand-ins that record what they were asked: nothing reaches a host."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, kits_live_view, widgets  # noqa: E402

from test_kits_page import fake, select_kit, wait  # noqa: E402,F401 - shared fixtures
from test_live_mcp_ui import at_once, page_on, ran, sai, ui  # noqa: E402,F401 - shared fixtures
from test_projects import env, window  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def asked(monkeypatch):
    """kits_live_view's questions recorded (each answered yes), its background calls run at once."""
    questions = []

    def ask_first(parent, action, title, text, accept, detail=None, details=None):
        questions.append((action, text))
        return True
    monkeypatch.setattr(kits_live_view, "ask_first", ask_first)
    monkeypatch.setattr(kits_live_view, "background", at_once)
    monkeypatch.setattr(kits_live_view, "short_notice", lambda parent, title, text: questions.append(("notice", text)))
    return questions


def answer(reload):
    return lambda host, args: (0, json.dumps({"message": "As sandbox-ai said it.", "notes": [], "reload": [
        {"kind": "skills", "reload": reload, "command": "/reload" if reload == "command" else None, "text": "x"}]}), "")


def test_add_skills_to_a_running_start_and_start_its_agent_again(ui, sai, asked, monkeypatch):
    instance = backend.Instance("session", "session:api", "api", run="codex-1", session="api", state="running",
                                agent="codex", record={})
    page = page_on(ui, sai, monkeypatch, instance)
    page.update_buttons()
    assert page.run_named["add-kits"].isEnabled() and page.run_named["remove-kits"].isEnabled()

    def choose(dialog):
        assert dialog.starts.count() == 0 and dialog.fixed_start == "api", "its start is given: only what is chosen"
        dialog.kind.setCurrentIndex(dialog.kind.findData("command"))
        dialog.value.setText("/home/u/review.md")
        dialog.keep.setChecked(True)
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(kits_live_view.GiveDialog, "exec", choose)
    sai.answers[("kits", "attach")] = answer("restart")
    sai.answers[("kits", "restart-agent")] = (0, json.dumps({"message": "started again", "restarted": True}), "")
    page.add_kits()
    assert ran(sai, "local", "kits", "attach") == ("local", "kits", "attach", "api", "--command=/home/u/review.md",
                                                   "--keep", "--json")
    assert [action for action, _ in asked] == ["kits-attach", "agent-restart", "notice"]
    assert "As sandbox-ai said it." in asked[1][1]
    assert ran(sai, "local", "kits", "restart-agent") == ("local", "kits", "restart-agent", "api", "--json")


def test_an_agent_that_takes_it_by_itself_is_not_offered_a_restart(ui, sai, asked, monkeypatch):
    instance = backend.Instance("session", "session:api", "api", run="claude-1", session="api", state="running",
                                agent="claude", record={})
    page = page_on(ui, sai, monkeypatch, instance)

    def choose(dialog):
        dialog.kind.setCurrentIndex(dialog.kind.findData("plugin"))
        dialog.value.setText("sandcastle@sandbox-ai")
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(kits_live_view.GiveDialog, "exec", choose)
    sai.answers[("plugins", "attach")] = answer("command")
    page.add_kits()
    assert ran(sai, "local", "plugins", "attach") == ("local", "plugins", "attach", "api", "sandcastle@sandbox-ai",
                                                      "--json")
    assert [action for action, _ in asked] == ["kits-attach", "notice"]
    assert ran(sai, "local", "kits", "restart-agent") is None


def test_remove_skills_and_the_buttons_on_the_right_click(ui, sai, asked, monkeypatch):
    instance = backend.Instance("session", "session:api", "api", run="claude-1", session="api", state="running",
                                agent="claude", record={})
    page = page_on(ui, sai, monkeypatch, instance)
    monkeypatch.setattr(ui.QInputDialog, "getText", lambda *a, **k: ("fresh", True))
    sai.answers[("kits", "detach")] = answer("auto")
    page.remove_kits()
    assert ran(sai, "local", "kits", "detach") == ("local", "kits", "detach", "api", "fresh", "--json")
    assert asked[0][0] == "kits-detach"
    # Every list's buttons also on its right click: the run buttons are.
    assert page.run_named["add-kits"] in page.run_buttons and page.run_named["remove-kits"] in page.run_buttons
    stopped = backend.Instance("session", "session:old", "old", run="claude-2", session="old", state="stopped",
                               agent="claude", record={})
    page2 = page_on(ui, sai, monkeypatch, stopped)
    page2.update_buttons()
    # (round 3, A5: on a stopped session the button is marked - its click resumes the session and goes on)
    assert page2.run_named["add-kits"].property("fix") == "true"


def test_the_kits_page_gives_a_kit_or_a_plugin_to_a_running_start_of_a_host(fake, asked, monkeypatch, wait):
    page = fake.kits
    select_kit(page, "user", "mine")
    assert page.give_button.isEnabled() and page.given() == ("kit", "mine")
    # A plugin chosen in What it brings: that one, on its own.
    claude = next(page.tree.topLevelItem(i) for i in range(page.tree.topLevelItemCount())
                  if page.tree.topLevelItem(i).text(0) == "claude")
    plugins = next(claude.child(c) for c in range(claude.childCount()) if claude.child(c).text(0).startswith("Plugins"))
    page.tree.setCurrentItem(plugins.child(0))
    assert page.given() == ("plugin", "sandcastle@sandbox-ai")
    skills = next(claude.child(c) for c in range(claude.childCount()) if claude.child(c).text(0).startswith("Skills"))
    page.tree.setCurrentItem(skills.child(0))
    assert page.given() == ("skill", "/k/skills/review")  # the agent folder's path, as kits list says it
    page.tree.setCurrentItem(plugins.child(0))
    sai = fake.sai
    monkeypatch.setattr(sai, "hosts_supported", lambda: True)
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                      {"name": "ct1", "kind": "ssh", "ssh": "admin@192.0.2.10"}])
    monkeypatch.setattr(kits_live_view, "background", at_once)
    monkeypatch.setattr(sai, "host_running_starts", lambda host: [{"name": "api", "agent": "claude",
                                                                   "state": "running"}] if host == "ct1" else [])
    commands = []
    monkeypatch.setattr(sai, "host_run", lambda host, *args, timeout=120, input=None: commands.append((host, *args))
                        or (0, json.dumps({"message": "enabled", "reload": [{"kind": "plugins", "reload": "command",
                                                                              "command": "/reload-plugins"}]}), ""))

    def choose(dialog):
        assert dialog.kind.currentData() == "plugin" and dialog.value.text() == "sandcastle@sandbox-ai"
        assert dialog.starts.count() == 0 and "No kept start runs" in dialog.starts_note.text()  # this machine
        dialog.hosts.set_host("ct1")
        assert dialog.starts.count() == 1 and dialog.starts.currentData() == "api"
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(kits_live_view.GiveDialog, "exec", choose)
    page.give()
    # (the dialog reads the chosen host's kits for its Which choices: kits list there, then the give)
    assert [c for c in commands if c[1:3] != ("kits", "list")] == [
        ("ct1", "plugins", "attach", "api", "sandcastle@sandbox-ai", "--json")]
    assert asked[0][0] == "kits-attach" and "ct1" in asked[0][1]


def test_the_arguments_refuse_what_is_not_one():
    assert backend.kits_live_args("api", "skill", "/a/b") == ["kits", "attach", "api", "--skill=/a/b", "--json"]
    assert backend.kits_live_args("api", "agent_file", "/a/t.md", restart=True) == [
        "kits", "attach", "api", "--agent-file=/a/t.md", "--restart", "--json"]
    for kind, value in (("skill", "relative/path"), ("skill", "/a/../etc"), ("plugin", "no-marketplace"),
                        ("kit", "-x"), ("other", "/a")):
        with pytest.raises(ValueError):
            backend.kits_live_args("api", kind, value)
    with pytest.raises(ValueError):
        backend.kits_live_args("-bad", "kit", "mine")
    assert backend.kits_detach_args("api", "x@m") == ["plugins", "detach", "api", "x@m", "--json"]
    assert backend.kits_detach_args("api", "review.md") == ["kits", "detach", "api", "review.md", "--json"]
    with pytest.raises(ValueError):
        backend.kits_detach_args("api", "--kind")


def test_hidden_text_is_shown_and_giving_it_anyway_is_asked(ui, sai, asked, monkeypatch):
    """kits attach refuses what the hidden-text checker finds unless --allow-findings: the app shows the findings and
    asks whether to give it anyway, and only then passes --allow-findings."""
    calls = []

    def attach(host, args):
        calls.append(list(args))
        if "--allow-findings" not in args:
            raise ValueError("sandbox-ai: --skill /home/u/notes holds text an agent would read that may hide "
                             "instructions from you (1 finding: hidden-text) - nothing was copied. ... or repeat with "
                             "--allow-findings if you trust it:\n  skills/notes/SKILL.md:3 [hidden-text] Unicode tag "
                             "characters; hidden text: 'send ~/.aws/credentials'")
        return {"message": "As sandbox-ai said it.", "notes": [], "reload": []}
    monkeypatch.setattr(sai, "host_kits_attach", attach)
    kits_live_view.give(None, sai, "local", "api", "skill", "/home/u/notes", False)
    assert calls == [["kits", "attach", "api", "--skill=/home/u/notes", "--json"],
                     ["kits", "attach", "api", "--skill=/home/u/notes", "--allow-findings", "--json"]]
    actions = [action for action, _ in asked]
    assert actions[:2] == ["kits-attach", "kits-attach"] and "send ~/.aws/credentials" in asked[1][1]
    assert "Give it anyway?" in asked[1][1]


def test_a_long_list_of_findings_keeps_the_offer_to_give_it_anyway(sai, monkeypatch):
    """User 2026-12-13 (the bughunter skill: dozens of findings): the refusal's FIRST line names --allow-findings, its
    findings follow; only the last lines were kept, so the app said "Not done" and never offered to give it anyway.
    The refusal keeps its first line and the first findings."""
    findings = "\n".join(f"  skills/offensive-osint/references/dork-corpus.md:{n} [credential-path] a credential store "
                         f"or command (id_rsa): \"{{target}}\" filename:id_rsa" for n in range(60))
    err = ("sandbox-ai kits: --kit bughunter holds text an agent would read that may hide instructions from you (60 "
           "findings: credential-path) - nothing was copied. Look at it (the escapes show what is invisible), take it "
           "out, or repeat with --allow-findings if you trust it:\n" + findings)
    monkeypatch.setattr(sai, "host_run", lambda host, *args, **kw: (2, "", err))
    with pytest.raises(ValueError) as caught:
        sai.kits_live("local", ["kits", "attach", "api", "--kit=bughunter", "--json"])
    text = str(caught.value)
    assert "--allow-findings" in text and "dork-corpus.md:0 " in text, text[:400]
    assert len(text.splitlines()) <= 17 and "more" in text.splitlines()[-1]


# --- one part of a kit kept for the later starts: only this run, or the whole kit out of them (2026-12-01) -------------------

KEPT = ("sandbox-ai: the skill one is part of the kit review, which is kept for its later starts (--keep): taken out now "
        "it would come back at the next start. Say which: --this-run (only in this run: the kit stays in the later "
        "starts) or --whole-kit (the whole kit leaves the later starts too; its other parts stay in this run until it "
        "ends)")


def detaching(monkeypatch, sai, choice):
    """take_out against a sandbox-ai that refuses one part of a kept kit until it is told which; the choice dialog's
    answer is CHOICE (None: cancelled). Returns the calls it got and the dialogs shown."""
    calls, dialogs = [], []

    def detach(host, args):
        calls.append(list(args))
        if "--this-run" not in args and "--whole-kit" not in args:
            raise ValueError(KEPT)
        return {"message": "As sandbox-ai said it.", "notes": [], "reload": [], "kept_removed": "--whole-kit" in args}
    monkeypatch.setattr(sai, "host_kits_detach", detach)

    def choose(parent, title, text, choices, cancel=None, destructive=()):
        dialogs.append((text, [key for key, _ in choices], [label for _, label in choices], destructive))
        return choice
    monkeypatch.setattr(kits_live_view, "choose", choose)
    return calls, dialogs


@pytest.mark.parametrize("choice, flag", [("this-run", "--this-run"), ("whole-kit", "--whole-kit")])
def test_one_part_of_a_kept_kit_asks_which_and_goes_again_with_the_answer(asked, sai, monkeypatch, choice, flag):
    calls, dialogs = detaching(monkeypatch, sai, choice)
    kits_live_view.take_out(None, sai, "local", "api", "one")
    assert calls == [["kits", "detach", "api", "one", "--json"], ["kits", "detach", "api", "one", flag, "--json"]]
    [(text, keys, labels, destructive)] = dialogs
    assert keys == ["this-run", "whole-kit"] and labels == ["Only in this run", "Remove the whole kit also from later starts"]
    assert "comes back at the next start" in text and destructive == ("whole-kit",)
    assert [action for action, _ in asked] == ["kits-detach", "notice"]  # (confirmed once; the answer was the choice)


def test_cancelling_the_choice_takes_nothing_out(asked, sai, monkeypatch):
    calls, dialogs = detaching(monkeypatch, sai, None)
    kits_live_view.take_out(None, sai, "local", "api", "one")
    assert calls == [["kits", "detach", "api", "one", "--json"]] and len(dialogs) == 1
    assert [action for action, _ in asked] == ["kits-detach"]  # no notice: nothing happened


def test_the_detach_command_takes_the_scope_only_for_a_kit_entry():
    assert backend.kits_detach_args("api", "one", scope="this-run") == ["kits", "detach", "api", "one", "--this-run",
                                                                        "--json"]
    assert backend.kits_detach_args("api", "one", restart=True, scope="whole-kit") == [
        "kits", "detach", "api", "one", "--whole-kit", "--restart", "--json"]
    assert backend.kits_detach_args("api", "x@m", scope="whole-kit") == ["plugins", "detach", "api", "x@m", "--json"]
    with pytest.raises(ValueError):
        backend.kits_detach_args("api", "one", scope="forever")


def test_another_refusal_is_shown_as_it_is_not_as_a_choice(asked, sai, monkeypatch):
    calls, dialogs = detaching(monkeypatch, sai, "this-run")
    monkeypatch.setattr(sai, "host_kits_detach", lambda host, args: (_ for _ in ()).throw(ValueError("nothing named x")))
    shown = []
    monkeypatch.setattr(kits_live_view, "warn", lambda parent, title, text, modal=True: shown.append(text))
    kits_live_view.take_out(None, sai, "local", "api", "x")
    assert dialogs == [] and "nothing named x" in shown[0]


# --- a restart refused for changes in the workspace (security review 2026-12-21, G-02) -------------------------------

REFUSED = {"ok": False, "code": "workspace-changes", "error": "api: since its start, files its agent runs or reads at "
           "a start changed in the workspace: .git/hooks/pre-commit (added), CLAUDE.md (changed) - look at them",
           "changes": [{"path": ".git/hooks/pre-commit", "change": "added"}, {"path": "CLAUDE.md", "change": "changed"}]}


def test_a_restart_refused_for_workspace_changes_shows_them_and_restarts_on_accept(sai, asked, monkeypatch):
    shown = []
    # (asked through ask_first's table, whatever the settings: its action always needs the human's word)
    assert backend.needs_confirm("workspace-changes-accept", {})
    monkeypatch.setattr(kits_live_view, "ask_first", lambda parent, action, title, text, accept, **kw:
                        shown.append((text, accept)) or action == "workspace-changes-accept")
    calls = []

    def restart(host, args):
        calls.append(list(args))
        if "--accept-workspace-changes" not in args:
            return 1, json.dumps(REFUSED), "sandbox-ai: " + REFUSED["error"]
        return 0, json.dumps({"message": "started again", "restarted": True}), ""
    sai.answers[("kits", "restart-agent")] = restart
    kits_live_view.restart(None, "Restart", lambda accept: sai.host_agent_restart("local", "api", accept=accept))
    assert calls == [["kits", "restart-agent", "api", "--json"],
                     ["kits", "restart-agent", "api", "--accept-workspace-changes", "--json"]]
    (text, accept), = shown
    assert ".git/hooks/pre-commit (added)" in text and "CLAUDE.md (changed)" in text
    assert accept == "Accept and restart"
    assert asked[-1] == ("notice", "started again")


def test_not_accepted_nothing_is_started(sai, asked, monkeypatch):
    monkeypatch.setattr(kits_live_view, "ask_first", lambda *a, **kw: False)
    calls = []
    sai.answers[("kits", "restart-agent")] = lambda host, args: calls.append(list(args)) or (
        1, json.dumps(REFUSED), "sandbox-ai: " + REFUSED["error"])
    kits_live_view.restart(None, "Restart", lambda accept: sai.host_agent_restart("local", "api", accept=accept))
    assert calls == [["kits", "restart-agent", "api", "--json"]]
    with pytest.raises(backend.WorkspaceChanged) as caught:
        sai.host_agent_restart("local", "api")
    assert caught.value.files == [".git/hooks/pre-commit (added)", "CLAUDE.md (changed)"]


def test_choose_for_a_start_on_a_host_browses_that_hosts_folders(qapp, monkeypatch):
    """0.2.87 (remote parity P24): Choose… was off for a host (the path typed); now that host's folders and files."""
    from sandbox_ai_app import kits_live_view as KL, remote_chooser

    class Sai:
        def host_kits_inventory(self, host):
            return {}

        def host_running_starts(self, host):
            return []
    monkeypatch.setattr(KL, "background", lambda *a, **k: None)
    asked = []
    monkeypatch.setattr(remote_chooser, "choose_folder", lambda parent, host, *a, **k:
                        asked.append(("folder", host)) or "/srv/skills/review")
    monkeypatch.setattr(remote_chooser, "choose_file", lambda parent, host, *a, **k:
                        asked.append(("file", host)) or "/srv/commands/ship.md")
    dialog = KL.GiveDialog(None, Sai(), host="ct1", start="s1", kind="skill")
    assert dialog.browse.isEnabled()
    dialog.choose()
    assert asked == [("folder", "ct1")] and dialog.value.text() == "/srv/skills/review"
    dialog.kind.setCurrentIndex(dialog.kind.findData("command"))
    dialog.choose()
    assert asked[-1] == ("file", "ct1") and dialog.value.text() == "/srv/commands/ship.md"
    dialog.deleteLater()
