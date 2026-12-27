"""Round-3 audit A7: "do X, then do it again" where the app can do X - it does it and goes on by itself."""
import ast
import json
import os
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QWidget  # noqa: E402

from sandbox_ai_app import backend, board_live_parts, i18n, images_page, live_fixes, widgets  # noqa: E402

APP = Path(widgets.__file__).parent


class Page:
    def __init__(self):
        self.reads, self.added, self.instances = 0, [], {}

    def refresh_soon(self, again=False):
        self.reads += 1

    def add_service(self, instance, value):
        self.added.append((instance.name, value))
        return True


class Instance:
    host, name, session, run = "lab", "work", "work", "work"


class Board(QWidget, board_live_parts.BoardLiveParts):
    def __init__(self, page):
        QWidget.__init__(self)
        self.said = []
        self.live_parts = {"host": "lab", "start": "work", "data": {"start": "work"}}
        self.sessions_page = lambda: page

    def show_notice(self, text, role="secondary"):
        self.said.append(text)


def test_add_now_reads_the_sessions_again_and_goes_on_once_the_start_is_listed(qapp, monkeypatch):
    waits = []
    monkeypatch.setattr(live_fixes, "wait_then", lambda widget, ready, then, seconds=None, late=None:
                        waits.append((ready, then, late)))
    page = Page()
    board = Board(page)
    row = {"option": "--service", "value": "db"}
    assert board.add_now(row) is None
    assert page.reads == 1 and page.added == [], "the page reads again by itself"
    assert not any("read it again there" in text for text in board.said)
    ready, then, late = waits[0]
    assert not ready()
    page.instances["x"] = Instance()
    assert ready()
    then()
    assert page.added == [("work", "db")], "then Add now goes on"
    # Not listed after the read: said once, no loop.
    page.instances.clear()
    late()
    assert page.reads == 1 and len(waits) == 1 and "does not run any more" in board.said[-1]


@pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                    reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
def test_a_build_with_unsaved_changes_saves_and_builds_after_one_question(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "SHOWN", [])
    built, asked, saves = [], [], []
    page = images_page.ImagesPage(backend.SandboxAI(), lambda argv, title, **k: built.append(argv))
    document = {"agent": "claude", "target": "claude", "apt": ["jq"], "npm": [], "pip": [], "files": []}
    page.target, page.description = "claude", dict(document)
    monkeypatch.setattr(page, "agent", lambda: "claude")
    monkeypatch.setattr(page, "chosen_entries", lambda: [])
    monkeypatch.setattr(page, "dirty", lambda: not saves)
    monkeypatch.setattr(page, "save_argv", lambda: (["sandbox-ai", "images", "extend"], None))
    monkeypatch.setattr(page.task, "run", lambda argv, done, *a, **k: saves.append(done))
    monkeypatch.setattr(page, "start_build", lambda target, options, embedded: built.append((target, options)))
    monkeypatch.setattr(widgets, "choose", lambda parent, title, text, options, **k:
                        asked.append((text, [words for _key, words in options])) or "do")
    page.build()
    assert asked and asked[0][1] == ["Save and build"] and "Save the extension first" not in asked[0][0]
    assert len(saves) == 1 and built == []
    saves[0](0, json.dumps(document), "")
    assert built == [("claude", {"extension_only": False})], "saved, then the build that asked for it"
    assert page.build_now_button.isHidden()
    # A save that fails builds nothing.
    saves.clear(), built.clear()
    monkeypatch.setattr(page, "dirty", lambda: True)
    page.build()
    saves[0](1, "", "refused")
    assert built == []
    # Declined: nothing saved.
    saves.clear()
    monkeypatch.setattr(widgets, "choose", lambda *a, **k: None)
    page.build()
    assert saves == []


def test_operator_mode_of_a_project_that_does_not_run_starts_it(qapp, monkeypatch):
    from sandbox_ai_app import ui_window_projects

    class Sessions:
        instances = {}

    class Started:
        host, kind, state, project, record = "local", "session", "running", "/w/app", {"workspace": "/w/app"}

    class BoardPage:
        started = 0

        def start(self):
            BoardPage.started += 1

    class Window(QWidget, ui_window_projects.WindowProjectsMixin):
        sandboxes, board = Sessions(), BoardPage()

        def open_operator(self, instance):
            opened.append(instance)

    opened, waits, asked = [], [], []
    monkeypatch.setattr(live_fixes, "wait_then", lambda widget, ready, then, seconds=None, late=None:
                        waits.append((ready, then)))
    monkeypatch.setattr(widgets, "choose", lambda parent, title, text, options, **k:
                        asked.append((text, [words for _key, words in options])) or "do")
    window = Window()
    window.open_operator_for_project("local", "/w/app")
    assert asked == [("No sandbox runs this project now.", ["Start the project"])]
    assert BoardPage.started == 1 and opened == []
    ready, then = waits[0]
    assert not ready()
    Sessions.instances = {"a": Started()}
    assert ready()
    then()
    assert opened == [Sessions.instances["a"]], "the operator window once it runs"


def test_forget_closes_the_login_browsers_windows_itself(qapp, monkeypatch):
    from sandbox_ai_app import login_browser, settings
    window = QWidget()
    window.show()
    monkeypatch.setattr(login_browser, "windows", lambda: [window])
    monkeypatch.setattr(login_browser, "browsers", lambda: [])
    assert "(1)" in settings.login_browser_open()
    with pytest.raises(ValueError):
        login_browser.forget()
    monkeypatch.setattr(login_browser, "_profile", [])
    monkeypatch.setattr(login_browser, "profile_folder", lambda: "/nonexistent/none", raising=False)
    try:
        login_browser.forget(close=True)
    except (OSError, ValueError) as exc:  # (no folder to remove here: only the refusal counts)
        assert "Close the sign-in windows" not in str(exc)
    assert not window.isVisible()


GONE = ("open it once, then", "read it again there, then", "Refresh first", "Read again first",
        "Save the extension first", "Make it a team… first", "start it first", "list one of its folders first")


def test_the_do_it_first_texts_of_the_audit_are_gone():
    found = []
    for path in sorted(APP.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("tr", "N_") and node.args and \
                    isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str) and \
                    any(words in node.args[0].value for words in GONE):
                found.append(f"{path.name}:{node.lineno}: {node.args[0].value[:80]}")
    assert not found, "\n".join(found)
    assert i18n.tr("Save and build")


def test_the_files_pages_ssh_terminal_is_a_tab_of_the_app_with_its_continuation(qapp, monkeypatch):
    """A8: the passphrase terminal of an SSH target was a terminal window outside the app (sai.in_terminal)."""
    from sandbox_ai_app import files_page

    class Window(QWidget):
        ran = []

        def in_terminal(self, argv, title, embedded=None, cwd=None, ended=None):
            Window.ran.append((argv, title, ended))
            return True

    class Inner(QWidget):
        open_terminal = files_page.FilesPage.open_terminal
        sai = None
    window = Window()
    inner = Inner(window)
    done = []
    assert inner.open_terminal(["ssh", "--", "lab"], "lab", ended=done.append) is True
    (argv, title, ended), = Window.ran
    assert argv == ["ssh", "--", "lab"] and title == "ssh lab"
    ended(0)
    assert done == [0]


def test_the_terminals_page_switches_web_views_without_chromiums_sandbox_on_itself(qapp, monkeypatch):
    """A8: "… Or switch on Settings › Window › "Use web views without Chromium's sandbox"" - words only."""
    from sandbox_ai_app import chromium, terminal
    saved, asked = [], []

    class Sai:
        def save_setting(self, key, value):
            saved.append((key, value))

    class Bare(QWidget):
        switch_sandbox_off = terminal.TerminalsPage.switch_sandbox_off
        sai = Sai()

    page = Bare()
    page.without_sandbox, page.restart_button = QtWidgets.QPushButton(page), QtWidgets.QPushButton(page)
    page.restart_button.hide()
    monkeypatch.setattr(terminal, "choose", lambda parent, title, text, options, **k: asked.append(text) or None)
    assert page.switch_sandbox_off() is False and saved == []
    assert "can reach your files" in asked[0], "the risk is in the question"
    monkeypatch.setattr(terminal, "choose", lambda parent, title, text, options, **k: "do")
    assert page.switch_sandbox_off() is True
    assert saved == [(chromium.SETTING, True)]
    assert page.without_sandbox.isHidden() and not page.restart_button.isHidden()
    source = (APP / "terminal.py").read_text(encoding="utf-8")
    assert "self.without_sandbox.setVisible(bool(ok and self.sandbox_problem)" in source


def test_the_problem_window_runs_what_needs_root_in_a_terminal_tab(qapp, monkeypatch):
    """A8: "Not done for you: · podman: … (sudo apt install podman)" - the command only to copy."""
    from sandbox_ai_app import board_problems, root_fix
    ran = []
    monkeypatch.setattr(root_fix, "run", lambda parent, sai, host, commands, title, ended=None, ask=True, what="":
                        ran.append((host, commands, ended)) or True)

    class BoardPage:
        sai = object()

        def host(self):
            return "lab"

        def fixable_itself(self):
            return []

    class Window(QWidget):
        show_plan = board_problems.ProblemDetails.show_plan
        run_others = board_problems.ProblemDetails.run_others
        page = BoardPage()

    window = Window()
    window.lacking, window.fix_button = QtWidgets.QLabel(window), QtWidgets.QPushButton(window)
    window.root_button = QtWidgets.QPushButton(window)
    window.root_button.hide()
    reads = []
    window.read_plan = lambda: reads.append(1)
    window.show_plan({"fixes": [{"missing": "newuidmap", "why": "needs root", "needed": True, "verdict": "manual",
                                 "command": "sudo apt install uidmap",
                                 "commands": [["sudo", "apt", "install", "uidmap"]]}]})
    assert not window.root_button.isHidden() and "newuidmap" in window.root_button.toolTip()
    assert window.run_others() is True
    host, commands, ended = ran[0]
    assert host == "lab" and commands == [["sudo", "apt", "install", "uidmap"]]
    ended(0)
    assert reads == [1], "then the plan is read again"
    window.show_plan({"fixes": [{"missing": "x", "why": "refused", "needed": True, "verdict": "refused"}]})
    assert window.root_button.isHidden()
