"""Resume on the Sessions page asks what the start lacks first (direct-fix round 0.2.87, G2; the user: "Wir wollen immer
direkt aus der App eine Lösung haben!"): before, a resume ran in the background and a refusal ended in "What fixes it
(copy these lines), then start again". Now the session's host is asked (`sandbox-ai resume NAME --fix-plan`), the one
question of the Board is asked (Fix all / Choose… / Cancel), what was chosen is made there, and the resume goes on -
for one session here and one of another host (Resume of several only thaws paused ones). fix_step itself: what sandbox-ai cannot do is said
with "Try anyway", a fix that failed stops the start, an older host is offered its update."""
import json

from conftest import read_now  # noqa: F401
from sandbox_ai_app import backend, fix_step, widgets  # noqa: F401
from test_ui import env, fake_run, pytestmark, window  # noqa: F401

TITLE = "What the start lacks"


def fix(kind, name, missing, title, commands, **more):
    item = {"id": f"{kind}:{name}", "kind": kind, "name": name, "missing": missing, "title": title,
            "commands": commands, "command": " && ".join(" ".join(c) for c in commands), "duration": "",
            "unsigned": False, "security": "", "terminal": False, "needed": True,
            "verdict": "offered" if commands else "manual", "why": ""}
    item.update(more)
    return item


BUILD = fix("image", "claude", "the image of claude is not built on this host", "build it",
            [["sandbox-ai", "build", "claude"]], duration="~5 min")
TOOL = fix("tool", "tmux", "tmux is not installed", "install it", [["sudo", "apt-get", "install", "tmux"]],
           verdict="manual", why="it needs root: sandbox-ai never runs sudo for you")


def plan_host(monkeypatch, sai, plans, ran, failing=()):
    """sai.host_run answers `resume NAME --fix-plan` with PLANS[(host, name)] (a fix that ran is taken off it) and
    records every other command in RAN."""
    def host_run(host, *args, timeout=120, **kw):
        if args[-1:] == ("--fix-plan",) and args[:1] == ("resume",):
            return 0, json.dumps({"fixes": plans.get((host, args[1]), []), "questions": "all",
                                  "mode": "medium"}), ""
        ran.append((host, args))
        if args in failing:
            return 1, "", "sandbox-ai build: it broke (fake)"
        for items in plans.values():
            for item in list(items):
                if any(tuple(command[1:]) == args for command in item["commands"]):
                    items.remove(item)
        return 0, "", ""
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(sai, "fix_questions", lambda: "all")


def sessions(window, monkeypatch, wait, *instances):
    page = window.sandboxes
    here = [i for i in instances if i.host == "local"]
    there = [i for i in instances if i.host != "local"]
    monkeypatch.setattr(window.sai, "instances", lambda: (here, []))
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: sorted({i.host for i in there}))
    monkeypatch.setattr(window.sai, "host_instances", lambda name, timeout=60: [i for i in there if i.host == name])
    monkeypatch.setattr(window.sai, "review_home", lambda name, host="local": (_ for _ in ()).throw(
        ValueError("keeps no HOME: there is nothing to review")))
    monkeypatch.setattr(window.sai, "ended_starts", lambda name="local": [])
    monkeypatch.setattr(window.sai, "remembered_again", lambda *a, **k: None, raising=False)
    page.show_ended.setChecked(True)
    read_now(page)
    if there:
        page.refresh_remote()
    assert wait(lambda: page.table.rowCount() == len(instances), 15)
    return page


def test_resume_here_asks_the_plan_fixes_it_and_resumes(window, monkeypatch, wait):
    here = backend.Instance("session", "session:work", "work", session="work", state="stopped")
    calls, ran = [], []
    plans = {("local", "work"): [dict(BUILD)]}
    plan_host(monkeypatch, window.sai, plans, ran)
    monkeypatch.setattr(window.sai, "call", lambda *args, timeout=120, input=None: calls.append(args) or (0, "", ""))
    page = sessions(window, monkeypatch, wait, here)
    page.table.selectRow(widgets.find_row(page.table, "session:work"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    widgets.SHOWN.clear()
    page.session("resume")
    assert wait(lambda: ("session", "resume", "work") in calls, 20), (calls, ran, widgets.SHOWN)
    asked = [text for title, text, _ in widgets.SHOWN if title == TITLE]
    assert asked and "the resume of work" in asked[0] and "sandbox-ai build claude" in asked[0], widgets.SHOWN
    assert ("local", ("build", "claude")) in ran, "made on this machine, before the resume"


def test_cancel_resumes_nothing(window, monkeypatch, wait):
    here = backend.Instance("session", "session:work", "work", session="work", state="stopped")
    calls, ran = [], []
    plan_host(monkeypatch, window.sai, {("local", "work"): [dict(BUILD)]}, ran)
    monkeypatch.setattr(window.sai, "call", lambda *args, timeout=120, input=None: calls.append(args) or (0, "", ""))
    page = sessions(window, monkeypatch, wait, here)
    page.table.selectRow(widgets.find_row(page.table, "session:work"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "cancel-it")  # (no such key: its first - Fix all; so: AUTO_ANSWER off)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    widgets.SHOWN.clear()
    page.session("resume")
    assert wait(lambda: any(title == TITLE for title, _t, _d in widgets.SHOWN) and not widgets.busy(page), 20)
    assert ("session", "resume", "work") not in calls and not ran


def test_another_hosts_resume_is_fixed_there(window, monkeypatch, wait):
    there = backend.Instance("session", backend.remote_key("ct1", "web"), "web", state="stopped", host="ct1")
    ran = []
    plan_host(monkeypatch, window.sai, {("ct1", "web"): [dict(BUILD)]}, ran)
    page = sessions(window, monkeypatch, wait, there)
    page.table.selectRow(widgets.find_row(page.table, backend.remote_key("ct1", "web")))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    widgets.SHOWN.clear()
    page.session("resume")
    assert wait(lambda: any(args[:1] == ("resume",) for host, args in ran if host == "ct1"), 20), ran
    assert ran.index(("ct1", ("build", "claude"))) < next(
        index for index, (host, args) in enumerate(ran) if args[:1] == ("resume",)), "the fix first, on ct1"
    asked = [text for title, text, _ in widgets.SHOWN if title == TITLE]
    assert asked and "on ct1" in asked[0]


def test_several_never_start_a_stopped_one_so_nothing_is_read(window, monkeypatch, wait):
    """Resume of several thaws paused starts only (a stopped one is resumed alone, its HOME reviewed): no plan."""
    page = window.sandboxes
    assert "resume it alone" in page.bulk_why(backend.Instance("session", "session:a", "a", session="a",
                                                               state="stopped"), "resume")


def test_what_sandbox_ai_cannot_do_is_said_and_can_be_tried_anyway(qapp, monkeypatch):
    done, ran = [], []
    sai = type("Sai", (), {"host_run": lambda self, *a, **k: ran.append(a) or (0, "", ""),
                           "fix_questions": lambda self: "all"})()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "go")
    widgets.SHOWN.clear()
    fix_step.before(None, sai, [("local", lambda: {"fixes": [dict(TOOL)]})], lambda: done.append(1), "the test")
    from conftest import wait_until
    assert wait_until(qapp, lambda: done, 10)
    text = widgets.SHOWN[-1][1]
    assert "tmux is not installed" in text and "sudo apt-get install tmux" in text and not ran


def test_a_fix_that_fails_stops_the_start(qapp, monkeypatch):
    done = []
    sai = type("Sai", (), {"host_run": lambda self, *a, **k: (1, "", "it broke (fake)"),
                           "fix_questions": lambda self: "all"})()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    widgets.SHOWN.clear()
    fix_step.before(None, sai, [("lab", lambda: {"fixes": [dict(BUILD)]})], lambda: done.append(1), "the test")
    from conftest import wait_until
    assert wait_until(qapp, lambda: any("it broke" in text for _t, text, _d in widgets.SHOWN), 10)
    assert not done


def test_an_older_host_is_offered_its_update_from_here(qapp, monkeypatch):
    done, ran = [], []
    old = [True]

    def read():
        if old[0]:
            raise backend.HostTooOld("lab", ("resume",), ["--fix-plan"])
        return {"fixes": []}

    def host_run(self, host, *args, **kw):
        ran.append((host, args))
        old[0] = False
        return 0, "", ""
    sai = type("Sai", (), {"host_run": host_run, "fix_questions": lambda self: "all"})()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    fix_step.before(None, sai, [("lab", read)], lambda: done.append(1), "the test")
    from conftest import wait_until
    assert wait_until(qapp, lambda: done, 10)
    assert ran == [("local", ("hosts", "update", "lab"))], "on this machine"


def test_the_app_runs_every_command_a_fix_of_sandbox_ai_may_be():
    """fixes.COMMANDS (sandbox/fixes.py) is what a host's plan may run: the app's FIX_COMMANDS lacked `wizard` (the
    project file's trust: `sandbox-ai wizard trust FILE`), so that fix was only shown; and an MCP image Podman lost
    is `sandbox-ai mcp pull` now - offered, a button (it was `podman pull`, never run by the app)."""
    import importlib.util
    import os
    from pathlib import Path
    home = Path(os.environ.get("SANDBOX_AI_HOME") or Path(__file__).resolve().parents[3])
    spec = importlib.util.spec_from_file_location("sandbox_fixes_for_app_test", home / "sandbox/fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    assert set(fixes.COMMANDS) <= set(backend.FIX_COMMANDS)
    image = "ghcr.io/x/jadx@sha256:" + "d" * 64
    plan = backend.checked_fix_plan(json.dumps({"fixes": [
        fix("mcp-image", "jadx", "the image of jadx is gone", "pull it again",
            [["sandbox-ai", "mcp", "pull", "jadx", "--image", image]]),
        fix("project", "f", "the project file is not trusted", "trust it",
            [["sandbox-ai", "wizard", "trust", "--yes", "/w/.sandbox-ai.json"]]),
        # (a resume's kept folder that overlaps: `workspace` was missing from the three tables - shown, never run)
        fix("workspace", "/a/b", "/a/b overlaps /a", "start without that folder",
            [["sandbox-ai", "workspace", "remove", "web", "/a/b"]])]}))
    assert [item["verdict"] for item in plan["fixes"]] == ["offered", "offered", "offered"]
    assert tuple(backend.FIX_COMMANDS) == tuple(fixes.COMMANDS)  # (the web's table is held equal the same way)


# -- what only a terminal can do (root's commands, a fix that asks): run in a tab of the app, then the start goes on
# (dead-end audit r2 A2: before, "- tmux is not installed: it needs root (sudo apt-get install tmux)" with Try anyway)

class TabSai:
    """A host whose plan lists PLAN until its fix ran in a terminal tab."""

    def __init__(self, plan):
        self.plan, self.ran = list(plan), []

    def read(self):
        return {"fixes": [dict(item) for item in self.plan]}

    def host_run(self, host, *args, **kw):
        self.ran.append((host, args))
        self.plan = [item for item in self.plan if not any(tuple(c[1:]) == args for c in item["commands"])]
        return 0, "", ""

    def fix_questions(self):
        return "all"

    def host_commands_terminal(self, host, commands):
        return ["on", host, *[" ".join(command) for command in commands]]

    def host_terminal(self, host, *words):
        return ["ssh", host, "sandbox-ai", *words]

    def command(self, *words):
        return ["sandbox-ai", *words]


def tab_window(sai, status=0):
    from PySide6.QtWidgets import QWidget

    class Window(QWidget):
        tabs = []

        def in_terminal(self, argv, title, embedded=None, cwd=None, ended=None):
            self.tabs.append((argv, embedded))
            if status == 0:
                sai.plan = [item for item in sai.plan if argv[2:] != [" ".join(c) for c in item["commands"]]
                            and argv[-len(item["commands"][0]):] != item["commands"][0]]
            ended(status)
            return True
    window = Window()
    window.tabs = []
    return window


def test_roots_fix_runs_in_a_terminal_tab_on_the_host_then_the_start_goes_on(qapp, monkeypatch):
    from conftest import wait_until
    sai, done = TabSai([TOOL, BUILD]), []
    window = tab_window(sai)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    widgets.SHOWN.clear()
    fix_step.before(window, sai, [("lab", sai.read)], lambda: done.append(1), "the test")
    assert wait_until(qapp, lambda: done, 10), widgets.SHOWN
    asked = [text for title, text, _ in widgets.SHOWN if title == TITLE]
    assert len(asked) == 1, "one question, for both"
    assert "tmux is not installed" in asked[0] and "sudo asks for the password" in asked[0]
    assert "Not done for you" not in asked[0] and "Try anyway" not in asked[0]
    assert sai.ran == [("lab", ("build", "claude"))], "sandbox-ai's own first, in the background"
    assert window.tabs == [(["on", "lab", "sudo apt-get install tmux"], True)], "root's in a tab on that host"


def test_a_fix_that_asks_in_a_terminal_runs_there_too(qapp, monkeypatch):
    from conftest import wait_until
    review = fix("plugin", "p", "the hooks of p are not reviewed", "review them",
                 [["sandbox-ai", "plugins", "p", "trust-hooks"]], terminal=True)
    sai, done = TabSai([review]), []
    window = tab_window(sai)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    widgets.SHOWN.clear()
    fix_step.before(window, sai, [("lab", sai.read), ("local", lambda: {"fixes": []})], lambda: done.append(1), "it")
    assert wait_until(qapp, lambda: done, 10), widgets.SHOWN
    assert window.tabs == [(["ssh", "lab", "sandbox-ai", "plugins", "p", "trust-hooks"], True)] and not sai.ran


def test_a_terminal_fix_that_fails_stops_the_start(qapp, monkeypatch):
    from conftest import wait_until
    sai, done, cancelled = TabSai([TOOL]), [], []
    window = tab_window(sai, status=1)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    widgets.SHOWN.clear()
    fix_step.before(window, sai, [("local", sai.read)], lambda: done.append(1), "it",
                    cancelled=lambda: cancelled.append(1))
    assert wait_until(qapp, lambda: cancelled, 10), widgets.SHOWN
    assert not done and "exit status 1" in widgets.SHOWN[-1][1] and "tmux is not installed" in widgets.SHOWN[-1][1]


def test_without_a_terminal_it_is_said_as_before(qapp, monkeypatch):
    """No window whose terminal tab could run it (a dialog's test stand-in): said, the start can be tried."""
    from conftest import wait_until
    sai, done = TabSai([TOOL]), []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "go")
    fix_step.before(None, sai, [("local", sai.read)], lambda: done.append(1), "it")
    assert wait_until(qapp, lambda: done, 10)


def test_a_dialog_of_the_window_runs_it_in_the_windows_tab(qapp, monkeypatch):
    """Copy/Move, New from this sandbox and the wizard ask from a dialog: the tab is the main window's."""
    from conftest import wait_until
    from PySide6.QtWidgets import QDialog
    sai, done = TabSai([TOOL]), []
    window = tab_window(sai)
    dialog = QDialog(window)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    fix_step.before(dialog, sai, [("local", sai.read)], lambda: done.append(1), "it")
    assert wait_until(qapp, lambda: done, 10), widgets.SHOWN
    assert window.tabs == [(["on", "local", "sudo apt-get install tmux"], True)]
