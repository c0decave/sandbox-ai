"""Everything a start lacks in ONE list, and the Board's problems readable and fixable (user, 2026-11-29: "wenn was
fehlt oder verkehrt ist wird oft nur z.b. ein mcp angezeigt, bis das problem behoben ist, dann der zweite..."; "wenn
es im board probleme gibt gibt es den text in rot, oft geht er über den screen und man kann den rest nicht lesen ->
am besten dann ... machen und bei doppelklick window öffnen das fehler beschreibt und anbietet ihn zu fixen").

The Board on the host lab (test_remote_mcp_folder's fixtures: its sandbox-ai answered by a stand-in, nothing reaches a
host). The launcher's check refuses the board - a --mount whose folder is not there -; Start then reads that host's
whole plan (`claude ... --fix-plan`), asks ONE question about everything in it (Fix all / Choose… / Cancel), makes
it there and starts. The verdict of such a refusal is not a red refusal but what is not there yet; the findings and
the verdict are one line each (their whole text the tooltip); a double click and Details… open the problem's window
with what fixes it and Fix…; the MCP servers a project's file defines are the project's own on a board made from a
session's options."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402

from sandbox_ai_app import backend, board as B, board_problems, widgets  # noqa: E402
from test_fix_plan_app import asked, fix, planned, ready  # noqa: E402,F401
from test_remote_chooser import driven, host, rows, select  # noqa: E402,F401
from test_remote_mcp_folder import added, answer, at_once, lab, on_lab  # noqa: E402,F401
from test_remote_paths import board, open_button, sai, shown_project, workspaces  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

MOUNT = ("agent-sandbox: Mount source unavailable: --mount /srv/apk:/mnt/apks:ro: /srv/apk is not there (a kept "
         "start whose folder is gone starts without it: sandbox-ai resume NAME --drop-option --mount)")
FOLDER = fix("folder", "/srv/apk", "the folder /srv/apk of --mount /srv/apk:/mnt/apks:ro is not there",
             "make it, empty (a folder of yours, 0700)", [["sandbox-ai", "folder", "create", "--", "/srv/apk"]],
             duration="seconds")
ADB = fix("service", "adb", "the service image adb (sandbox-ai's own Containerfile) is not built on this host",
          "build it from sandbox-ai's own Containerfile (its RUN steps get no network)",
          [["sandbox-ai", "images", "build-image", "adb", "--builtin", "adb"]], duration="a minute or two",
          security="its FROM is a third party's image (pulled once, pinned by digest), not reviewed by sandbox-ai: "
                   "UNCHECKED, like your images")
GO = fix("toolchain", "go", "the toolchain go is not in the store", "add it from the signed catalog",
         [["sandbox-ai", "toolchain", "add", "go"]], duration="a download")
SUDO = fix("tool", "catatonit", "catatonit is not installed", "install it",
           [["sudo", "pacman", "-S", "--needed", "catatonit"]], verdict="manual",
           why="it needs root: sandbox-ai never runs sudo for you")


def refusing(shown, lab, message=MOUNT, own=(FOLDER,)):
    """The launcher's check on lab refuses the board with MESSAGE (its own fixes OWN: what the dry run's refusal
    carries) while lab's plan still holds something the start needs; accepted once it does not."""
    checks = []

    def check():
        checks.append(True)
        shown.checking_state = shown.board.state()
        shown.check_token += 1
        lacking = [item for item in lab.plan or [] if item["needed"] and item["verdict"] == "offered"]
        if lacking:
            refusal = backend.Refusal(message)
            refusal.fixes = tuple(dict(item) for item in own)
            result = (None, refusal)
        else:
            result = ({"agent": "claude"}, "")
        shown.checked(shown.check_token, result, None, "lab")
    shown.check = check
    shown.checks = checks
    shown.check_timer.timeout.disconnect()
    shown.check_timer.timeout.connect(lambda: shown.check())
    shown.check()
    return shown


def ran(lab):
    return [args for args in lab.ran if args[1:2] in (("build",), ("toolchain",), ("images",), ("folder",))]


# --- Start: everything the launcher's plan lists, asked once ---------------------------------------------------------

def test_a_start_the_launcher_refused_asks_once_about_everything_it_lacks_and_starts(on_lab, planned, monkeypatch):
    shown = ready(on_lab, planned)
    planned.plan = [dict(FOLDER), dict(ADB), dict(GO)]
    refusing(shown, planned)
    answer(planned, monkeypatch)
    assert shown.start() is False, "not at once: what it lacks is made first"
    (text, keys), = asked(planned)
    assert keys == ["all", "choose"], "one question: Fix all, Choose…, Cancel"
    assert "1. the folder /srv/apk of --mount /srv/apk:/mnt/apks:ro is not there → make it, empty" in text
    assert "sandbox-ai folder create -- /srv/apk" in text
    assert "2. the service image adb (sandbox-ai's own Containerfile) is not built on this host → build it" in text
    assert "3. the toolchain go is not in the store" in text
    assert ran(planned) == [("lab", "folder", "create", "--", "/srv/apk"),
                            ("lab", "images", "build-image", "adb", "--builtin", "adb"),
                            ("lab", "toolchain", "add", "go")]
    assert len(shown.started) == 1, (shown.started, widgets.SHOWN)
    assert not [text for title, text, _ in widgets.SHOWN if title == "Not started"], widgets.SHOWN


def test_the_whole_plan_joins_the_question_but_nothing_this_check_found_itself_twice():
    """Unit: where the launcher refused, a fix of a kind this check provides itself (an MCP server, a service's
    image) is the launcher's to offer unless the check found that very thing missing; else as before."""
    from sandbox_ai_app import prerequisites as P
    frida = fix("mcp", "frida", "the MCP server frida is not added on this host", "add it",
                [["sandbox-ai", "mcp", "add", "frida"]])
    login = fix("login", "claude", "no login", "log in", [["sandbox-ai", "login", "claude"]], terminal=True,
                needed=False)
    plan = {"fixes": [dict(FOLDER), dict(ADB), frida, login]}
    ids = lambda found: [item["id"] for item in P.plan_extras(plan, {}, found=found)[0]]  # noqa: E731
    assert ids(None) == ["folder:/srv/apk"], "not refused: the check's own kinds are its own"
    assert ids({}) == ["folder:/srv/apk", "service:adb", "mcp:frida"]
    assert ids({"--mcp": ["frida"], "--service": ["adb"]}) == ["folder:/srv/apk"], "asked about once"
    assert ids({"--mcp": ["jadx"]}) == ["folder:/srv/apk", "service:adb", "mcp:frida"]


def test_declined_nothing_is_made_and_the_refusal_is_said_with_what_was_not_made(on_lab, planned, monkeypatch):
    shown = ready(on_lab, planned)
    planned.plan = [dict(FOLDER)]
    refusing(shown, planned)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", None)  # (Cancel of the one question)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    shown.start()
    assert ran(planned) == [] and shown.started == []


def test_what_needs_root_is_offered_in_a_terminal_and_never_run_unasked(on_lab, planned, monkeypatch):
    shown = ready(on_lab, planned)
    planned.plan = [dict(FOLDER), dict(SUDO)]
    refusing(shown, planned)
    answer(planned, monkeypatch)
    shown.start()
    assert ran(planned) == [("lab", "folder", "create", "--", "/srv/apk")]
    assert not any("pacman" in " ".join(args) for args in planned.ran)
    said = "\n".join(text for title, text, _ in widgets.SHOWN if title == "Not started")
    # (its root command: never run unasked; the row's button runs it in a terminal tab on lab - test_fix_plan_app)
    assert "catatonit is not installed: Run in a terminal… does it on lab." in said


# --- the verdict: what is not there yet, not a refusal to solve alone ------------------------------------------------

def test_a_refusal_start_can_lift_is_said_as_what_is_not_there_yet(on_lab, planned):
    shown = ready(on_lab, planned)
    planned.plan = [dict(ADB)]
    refusing(shown, planned, "agent-sandbox: --service service: no image adb of yours; it is one of sandbox-ai's own "
                             "Containerfiles, built once with: sandbox-ai images build-image adb --builtin adb (the "
                             "app's start builds it when needed, after asking), or give image=NAME of one of yours; "
                             "your images: none yet; see sandbox-ai images list", own=(ADB,))
    text = shown.verdict.text()
    assert text.startswith("Not there yet: the service image adb (sandbox-ai's own Containerfile) is not built on "
                           "this host. Start asks and makes it"), text
    assert shown.verdict.property("role") == "notice-warn"
    assert "The launcher refuses: agent-sandbox: --service service: no image adb of yours" in shown.verdict.whole_text()


def test_a_refusal_nothing_lifts_stays_the_launchers_refusal(on_lab, planned):
    shown = ready(on_lab, planned)
    planned.plan = [dict(FOLDER)]
    refusing(shown, planned, "agent-sandbox: --browser-control agent needs Chromium", own=())
    assert shown.verdict.text().startswith("The launcher refuses: agent-sandbox: --browser-control agent needs")
    assert shown.verdict.property("role") == "notice-error"


def test_servers_the_host_has_not_are_said_as_not_added_yet(on_lab, lab):
    shown = on_lab(["playwright"])  # (the launcher's check refused it: Unknown MCP server: playwright)
    assert shown.verdict.text().startswith("Not there yet: the MCP servers playwright are not added on lab."), \
        shown.verdict.text()
    assert shown.verdict.property("role") == "notice-warn"


# --- one line each, and a window that describes the problem and offers to fix it ------------------------------------

def test_the_verdict_s_double_click_opens_the_problem_with_everything_that_fixes_it(on_lab, planned, monkeypatch):
    shown = ready(on_lab, planned)
    planned.plan = [dict(FOLDER), dict(ADB), dict(SUDO)]
    refusing(shown, planned)
    monkeypatch.setattr(board_problems, "background", at_once)
    shown.verdict.mouseDoubleClickEvent(None)
    window = shown.problem_details
    whole = window.view.toPlainText()
    assert "Mount source unavailable: --mount /srv/apk:/mnt/apks:ro: /srv/apk is not there" in whole
    said = window.lacking.text()
    assert "What the start lacks, and what Fix… does after your yes:" in said
    assert "1. the folder /srv/apk of --mount /srv/apk:/mnt/apks:ro is not there → make it, empty" in said
    assert "2. the service image adb" in said, "everything at once: also what the first refusal did not name"
    assert "Not done for you:" in said and "catatonit is not installed: it needs root" in said
    assert not window.fix_button.isHidden() and window.part_button.isHidden()
    # Fix…: the one question, made there, the board checked again - and nothing started
    answer(planned, monkeypatch)
    checks = len(shown.checks)
    window.fix_button.click()
    (text, keys), = asked(planned)
    assert keys == ["all", "choose"] and "1. the folder /srv/apk" in text and "2. the service image adb" in text
    assert ran(planned) == [("lab", "folder", "create", "--", "/srv/apk"),
                            ("lab", "images", "build-image", "adb", "--builtin", "adb")]
    assert shown.started == [], "Fix… starts nothing"
    shown.check_timer.stop()
    shown.check_timer.timeout.emit()
    assert len(shown.checks) > checks, "the board is checked again"


def test_a_problem_without_a_fix_says_so_and_offers_none(on_lab, planned, monkeypatch):
    shown = ready(on_lab, planned)
    planned.plan = [dict(FOLDER)]
    refusing(shown, planned, "agent-sandbox: --browser-control agent needs Chromium", own=())
    planned.plan = None  # (that host's --fix-plan refuses as its dry run does: no plan)
    monkeypatch.setattr(board_problems, "background", at_once)
    window = shown.verdict_details()
    assert "sandbox-ai has no fix of its own for this" in window.lacking.text()
    assert window.fix_button.isHidden()


def test_details_is_in_the_context_menu_of_the_verdict_too(on_lab, planned, monkeypatch):
    shown = ready(on_lab, planned)
    planned.plan = [dict(FOLDER)]
    refusing(shown, planned)
    menus = []
    monkeypatch.setattr(widgets, "exec_dropped", lambda menu, *a: menus.append([action.text() for action
                                                                                in menu.actions()]))

    class Event:
        def globalPos(self):  # noqa: N802
            from PySide6.QtCore import QPoint
            return QPoint(0, 0)
    shown.verdict.contextMenuEvent(Event())
    assert menus == [["Details…", "Copy", "Show the whole text…"]]


def test_findings_are_one_line_each_their_whole_text_in_the_tooltip_and_in_a_window(on_lab, lab, monkeypatch):
    shown = on_lab(["playwright"])
    long = "MCP server playwright: " + "its image is gone and this line is far longer than any list is wide " * 6
    node = shown.board.of_kind("mcp")[0].id
    shown.launcher_found = [B.Problem("error", long + "\nand a second line", node)]
    shown.launcher_state = shown.board.state()
    shown.fill_findings()
    listed = shown.findings
    assert listed.textElideMode() == Qt.TextElideMode.ElideRight and not listed.wordWrap()
    assert listed.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    item = next(listed.item(row) for row in range(listed.count()) if "its image is gone" in listed.item(row).text())
    assert "\n" not in item.text(), "one line: cut with … where the list ends"
    assert "and a second line" in item.toolTip()
    # the context menu has what a double click does, and the part
    menu = widgets.menu_of(listed)
    listed.setCurrentItem(item)
    assert [action.text() for action in widgets.menu_of(listed).actions()][:2] == ["Details…", "Show the part"]
    menu.deleteLater()
    monkeypatch.setattr(board_problems, "background", at_once)
    lab.plan = None
    listed.itemDoubleClicked.emit(item)
    window = shown.problem_details
    assert window.view.toPlainText() == long + "\nand a second line"
    assert not window.part_button.isHidden()
    window.part_button.click()
    assert shown.items[node].isSelected()


# --- a host's answer is its text: only sandbox-ai's own commands are run --------------------------------------------

def test_folder_create_is_a_command_the_app_runs_and_nothing_else_is(planned):
    plan = backend.checked_fix_plan(json.dumps({"fixes": [
        dict(FOLDER), fix("folder", "/x", "the folder /x is not there", "make it", [["mkdir", "-p", "/x"]]),
        fix("project", "/p/.sandbox-ai.json", "the MCP server search is defined by the project file", "trust it",
            [["sandbox-ai", "wizard", "trust", "/p/.sandbox-ai.json"]], terminal=True)]}))
    verdicts = [item["verdict"] for item in plan["fixes"]]
    # (0.2.87: `sandbox-ai wizard ...` is one of sandbox-ai's own commands the app runs - in its terminal tab, as the
    # fix says; a command of another program stays to read)
    assert verdicts == ["offered", "manual", "offered"], plan["fixes"]
    assert plan["fixes"][2]["terminal"] is True


# --- the project's own MCP servers on a board made from a session's options -----------------------------------------

@pytest.fixture
def local(tmp_path, monkeypatch):
    """This machine's sandbox-ai with a project whose trusted file defines the MCP servers search and fetch."""
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    made = backend.SandboxAI()
    made.project = tmp_path / "qwen-next-test"
    made.project.mkdir()
    made.document = {"version": 1, "agent": "claude", "options": ["--mcp", "search", "--mcp", "fetch"],
                     "mcp_servers": {"search": {"command": ["python3", "-c", "pass"]},
                                     "fetch": {"command": ["python3", "-c", "pass"]}}}
    made.write_project(made.project, made.document)
    return made


def test_a_board_from_a_sessions_options_takes_its_project_files_servers_as_the_projects_own(local):
    """The session was started from its project file (--mcp search --mcp fetch came from it); its active board is
    made from those options. Its Start named them to a start with --no-config: "Unknown MCP server: search, fetch"."""
    shown = B.from_argv(local, "claude", ["--mcp", "search", "--mcp", "fetch", "--mcp", "playwright"], [],
                        workspaces=[str(local.project)])
    assert B.project_servers(shown) == [], "as it was made: named like any registered server"
    assert "search" in B.check_argv(local, shown)
    assert B.adopt_project_servers(local, shown, str(local.project)) == ["search", "fetch"]
    assert B.project_servers(shown) == ["search", "fetch"]
    argv = B.check_argv(local, shown)
    assert "search" not in argv and "fetch" not in argv and "playwright" in argv
    # what a start from the file gives: the file's own servers come from the file, never --no-config
    assert "--no-config" not in B.file_start_argv(local, shown)
    assert B.project_document(local, shown)[0]["mcp_servers"] == local.document["mcp_servers"]
    assert B.adopt_project_servers(local, shown, str(local.project)) == [], "once"


def test_only_the_named_ones_and_nothing_of_a_file_that_is_not_trusted(local):
    shown = B.from_argv(local, "claude", ["--mcp", "search", "--mcp", "fetch"], [], workspaces=[str(local.project)])
    assert B.adopt_project_servers(local, shown, str(local.project), ["fetch"]) == ["fetch"]
    assert B.project_servers(shown) == ["fetch"]
    # changed since it was trusted: nothing of it is taken
    file = local.project / ".sandbox-ai.json"
    file.write_text(json.dumps({**local.document, "mcp_servers": {"search": {"command": ["sh", "-c", "id"]}}}))
    other = B.from_argv(local, "claude", ["--mcp", "search"], [], workspaces=[str(local.project)])
    assert B.adopt_project_servers(local, other, str(local.project)) == []
    assert B.adopt_project_servers(local, other, str(local.project / "nowhere")) == []


def test_unknown_servers_are_read_from_the_launchers_words():
    said = ("agent-sandbox: Unknown MCP server: search, fetch; defined: axross, cfr, demo. /p/.sandbox-ai.json "
            "defines search, fetch, but this start reads no project file there (it is started with --no-config)")
    assert B.unknown_servers([said, "Unknown MCP server: frida; defined: demo", "MCP server cfr: x"]) == [
        "search", "fetch", "frida"]


def test_the_launchers_start_without_no_config_is_no_way_button_of_the_board():
    way = fix("project", "/p/.sandbox-ai.json", "the MCP server search is defined by the project file", "start "
              "without --no-config", [], options={"add": [], "remove": [], "flags": ["--no-config"]},
              choice="project:/p/.sandbox-ai.json", verdict="offered")
    dns = fix("option", "without-real-dns", "x", "start without real DNS", [],
              options={"add": [], "remove": [], "flags": ["--dns"]}, choice="dns", verdict="offered")
    assert B.refusal_ways([way, dns]) == [dns]
