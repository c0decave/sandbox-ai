"""A running session shows everything it runs - on the Sessions page and as "the active board" (the user 2026-11-28):

1. "ich habe einen browser gestartet der aber unter 127.0.0.1:8000 direkt zugriff auf cairn hat ... wenn ich mir das
   board anzeigen lasse ist CAIRN nicht dabei" - Show on the Board showed the project folder's SAVED board, not what
   the session ran with (Cairn and its browser, from a preset).
2. "in der sitzung fenster sollte man unter der sitzung alle komponenten / items sehen die laufen. und wenn man auf
   board wechselt von einem aktiven board, dann sollte dort auch das aktive board mit allen einstellungen wie es
   gerade ist zu sehen sein. mit der info dass das das aktive board ist".

Offscreen through the real pages: the session's facts as `sandbox-ai session parts --json` gives them (a stand-in for
its host's answer: no Podman runs here), its project's saved board without Cairn and the browser."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, board_active, i18n, widgets  # noqa: E402
from sandbox_ai_app.start_tree import row_id  # noqa: E402

from test_board_todos import FakeView, local_starts, projects, window  # noqa: E402,F401
from test_pages_follow_host import close, isolated, make_window, sai, wait_for  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

SAVED = {"version": 1, "agent": "codex", "options": ["--memory", "6g"]}


def facts(api, notes=(), components=True, removed=(), added=()):
    """What `sandbox-ai session parts task --json` says of the session task: started with --cairn and the browser."""
    parts = [{"kind": "cairn", "option": ["--cairn"], "how": "start"},
             {"kind": "browser", "option": ["--browser", "chromium"], "how": "start"},
             {"kind": "workspace", "option": ["--workspace", str(api)], "how": "start"},
             *[{"kind": option[0].lstrip("-"), "option": list(option), "how": "added"} for option in added]]
    data = {"start": "task", "run": "session-task", "state": "running", "agent": "codex", "backend": "podman",
            "started": "2026-11-28T09:12:00Z", "parts": parts, "removed": [list(r) for r in removed],
            "options": [], "verdicts": {"--cairn": {"verdict": "restart", "why": "..."},
                                        "--browser": {"verdict": "live", "command": "browser start"}},
            "notes": list(notes)}
    if components:
        data["components"] = [
            {"kind": "agent", "name": "codex", "state": "running", "fact": "", "detail": {"backend": "podman"},
             "option": None, "how": None, "container": "agent-task-agent", "since": "2026-11-28T09:12:00Z",
             "why": "", "expected": True},
            {"kind": "proxy", "name": "proxy", "state": "running", "fact": "", "detail": {}, "option": None,
             "how": None, "container": None, "since": None, "why": "", "expected": True},
            {"kind": "browser", "name": "chromium", "state": "running", "fact": "",
             "detail": {"browser": "chromium", "control": "both"}, "option": ["--browser", "chromium"], "how": "start",
             "container": "agent-task-service-browser", "since": None, "why": "", "expected": True},
            {"kind": "cairn", "name": "Cairn", "state": "running", "fact": "",
             "detail": {"address": "http://127.0.0.1:8000", "port": "8000"}, "option": ["--cairn"], "how": "start",
             "container": "agent-task-service-cairn", "since": None, "why": "", "expected": True},
            {"kind": "container", "name": "agent-task-service-odd", "state": "running", "fact": "",
             "detail": {"service": "odd"}, "option": None, "how": None, "container": "agent-task-service-odd",
             "since": None, "why": "no option names it", "expected": False},
            {"kind": "mcp", "name": "github", "state": "running", "fact": "", "detail": {}, "option": ["--mcp", "github"],
             "how": "start", "container": None, "since": None, "why": "", "expected": True}]
    return data


@pytest.fixture
def running(window, projects, monkeypatch):
    """The session task (project api) runs with Cairn and the browser; api's saved board has neither."""
    web, api = projects
    (api / ".sandbox-ai.json").write_text(json.dumps(SAVED))
    asked = []
    answer = {"data": facts(api)}

    def session_parts(host, start):
        asked.append((host, start))
        return json.loads(json.dumps(answer["data"]))
    monkeypatch.setattr(window.sai, "session_parts", session_parts)
    window.asked, window.answer = asked, answer
    return window


def open_task(qapp, window):
    page = window.sandboxes
    window.show_page("sandboxes")
    item = page.table.find_item(row_id("local", "session:task"))
    assert item is not None
    item.setExpanded(True)  # (its group opened: what runs for it is read)
    assert wait_for(qapp, lambda: part_rows(page)), "the parts of the running session are listed"
    return page


def part_rows(page):
    from sandbox_ai_app.start_tree import ID_ROLE
    return {item.text(0): item for item in page.table.every_item() if "\ncomponent\n" in str(item.data(0, ID_ROLE))}


def test_the_users_case_cairn_and_its_browser_are_listed_under_the_running_session(qapp, running):
    page = open_task(qapp, running)
    rows = part_rows(page)
    assert {"Agent", "Connection proxy", "Browser", "Cairn", "Container"} <= set(rows), sorted(rows)
    cairn = rows["Cairn"]
    assert cairn.text(1) == "Cairn" and "port 8000 on this sandbox's loopback" in cairn.text(2)
    assert cairn.text(6) == "running" and "--cairn" in cairn.toolTip(0)
    assert not cairn.icon(0).isNull(), "its kind's icon"
    assert "you and the agent" in rows["Browser"].text(2)
    # a container no option names: in the warning colour, said in its tooltip
    from sandbox_ai_app import theme
    odd = rows["Container"]
    assert odd.foreground(0).color().name().lower() == theme.color("warn").lower()
    assert "no option of its start names it" in odd.toolTip(0)
    # the MCP server: the tree's own row (one list, not two)
    assert "MCP server" not in rows
    # one read per start, not one per refresh
    before = len(running.asked)
    page.show_instances()
    page.show_instances()
    assert len(running.asked) == before


def test_a_parts_right_click_offers_its_kinds_commands_and_show_on_the_board(qapp, running):
    page = open_task(qapp, running)
    rows = part_rows(page)
    page.table.select_item(rows["Cairn"])
    entries = widgets.menu_entries(widgets.menu_of(page.table))
    texts = [text for text, _ in entries]
    assert texts[0] == "Show on the Board"
    assert "Open its board in the sandbox's browser" in texts
    page.table.select_item(rows["Browser"])
    assert "Show its browser" in [text for text, _ in widgets.menu_entries(widgets.menu_of(page.table))]


def test_show_on_the_board_from_a_running_session_shows_its_active_board_and_says_so(qapp, running, projects):
    web, api = projects
    before = (api / ".sandbox-ai.json").read_bytes()
    page = open_task(qapp, running)
    page.table.select_item(part_rows(page)["Cairn"])
    menu = widgets.menu_of(page.table)
    next(a for a in menu.actions() if a.text() == "Show on the Board").trigger()
    board = running.board
    assert wait_for(qapp, lambda: board.active is not None), board.active_title.text()
    assert running.current_page() == "board"
    title = board.active_title.text()
    assert title.startswith("Active board of task: what this session runs with now (started ")
    assert "0 changes since" in title and board.active_banner.isVisibleTo(board)
    assert board.board.first("cairn") is not None and board.board.first("browser") is not None
    assert wait_for(qapp, lambda: board.items[board.board.first("cairn").id].isSelected()), "the part asked for"
    differs = board.active_differs.text()
    assert "only in the session: " in differs and "Cairn" in differs and "Browser" in differs
    assert "Limits" in differs.split("only on the saved board:")[1], "the saved board's own"
    assert (api / ".sandbox-ai.json").read_bytes() == before, "nothing written to the project's file"
    # the saved board one click away, never overwritten
    board.active_saved_button.click()
    assert board.active is None and board.board.first("cairn") is None
    assert board.board.first("limits").props["--memory"] == "6g"
    assert board.active_again_button.isVisibleTo(board) and "runs with its active board" in \
        board.active_title.text()
    board.active_again_button.click()
    assert wait_for(qapp, lambda: board.active is not None and board.board.first("cairn") is not None)
    assert (api / ".sandbox-ai.json").read_bytes() == before


def test_an_edit_of_the_active_board_stays_its_own_and_save_says_which_board_goes_where(qapp, running, projects,
                                                                                       monkeypatch):
    web, api = projects
    page = open_task(qapp, running)
    page.table.select_item(page.table.find_item(row_id("local", "session:task")))
    page.board_button.click()
    board = running.board
    assert wait_for(qapp, lambda: board.active is not None)
    board.add_node("limits", **{"--memory": "2g"})
    assert board.dirty()
    board.active_saved_button.click()
    assert board.board.first("limits").props["--memory"] == "6g", "the saved board as it was"
    board.active_again_button.click()
    assert wait_for(qapp, lambda: board.active is not None)
    assert board.board.first("limits").props["--memory"] == "2g", "the active board's edit kept"
    leads = []
    monkeypatch.setattr(board, "apply", lambda then=None, lead="": leads.append(lead) or False)
    board.save_board()
    assert leads and "active board of task" in leads[0] and str(api) in leads[0] and "replaced" in leads[0]


def test_the_banner_counts_the_changes_says_an_older_run_and_says_when_it_ended(qapp, running, projects):
    web, api = projects
    running.answer["data"] = facts(api, notes=["its run recorded no start options (an older sandbox-ai started it): "
                                               "its session's saved options stand for them"],
                                   removed=[["--mcp", "old"]], added=[["--toolchain", "go"]])
    running.show_page("sandboxes")
    assert running.show_instance("session:task")
    running.sandboxes.board_button.click()
    board = running.board
    assert wait_for(qapp, lambda: board.active is not None)
    assert "2 changes since" in board.active_title.text()
    assert "Its run recorded no start options (an older sandbox-ai)" in board.active_differs.text()
    # the session ends: said, the board stays readable as what it ran with
    board.set_running({})
    assert "task ended: this board shows what it ran with." in board.active_title.text()
    assert board.board.first("cairn") is not None


def test_a_sandbox_ai_that_does_not_report_its_parts_gets_one_line_never_an_error_box(qapp, running, projects):
    web, api = projects
    running.answer["data"] = facts(api, components=False)
    page = running.sandboxes
    running.show_page("sandboxes")
    item = page.table.find_item(row_id("local", "session:task"))
    item.setExpanded(True)
    assert wait_for(qapp, lambda: any("does not report the parts" in i.text(1) for i in page.table.every_item()))
    assert running.notices == []


def test_what_cannot_be_read_leaves_the_saved_board_and_says_so(qapp, running, monkeypatch):
    monkeypatch.setattr(running.sai, "session_parts", lambda host, start: (_ for _ in ()).throw(ValueError("gone")))
    running.show_page("sandboxes")
    assert running.show_instance("session:task")
    running.sandboxes.board_button.click()
    board = running.board
    assert wait_for(qapp, lambda: "could not be read" in board.active_title.text()), board.active_title.text()
    assert board.active is None and board.board.first("limits").props["--memory"] == "6g"


def test_active_options_keep_every_part_and_never_invent_a_secret_value():
    data = {"parts": [{"option": ["--cairn"], "how": "start"}, {"option": ["--env", "TOKEN"], "how": "start"},
                      {"option": ["--env", "OTHER"], "how": "start"}, {"option": ["--toolchain", "go"], "how": "added"}],
            "removed": [["--mcp", "x"]]}
    words, left = board_active.active_options(data, ["--env", "TOKEN=abc"])
    assert words == ["--cairn", "--env", "TOKEN=abc", "--toolchain", "go"] and left == ["--env OTHER"]
    assert board_active.changes(data) == 2


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_the_banner_and_the_rows_in_every_language(language):
    i18n.set_language(language)
    try:
        for key in ("Active board of {name}: what this session runs with now (started {time}, {count} changes since)",
                    "Show the saved board", "Show the active board", "port {port} on this sandbox's loopback",
                    "Open its board in the sandbox's browser"):
            values = {name: "x" for name in ("name", "time", "count", "port")}
            assert i18n.tr(key, **values) != key.format(**values), (language, key)
    finally:
        i18n.set_language("en")


def test_the_app_state_never_keeps_the_active_board_as_the_projects_draft(qapp, running, projects):
    """What the app keeps between its starts (keep_boards: a project's draft) is the saved board's: an edit of the
    active board never comes back as the project's board."""
    web, api = projects
    running.show_page("sandboxes")
    assert running.show_instance("session:task")
    running.sandboxes.board_button.click()
    board = running.board
    assert wait_for(qapp, lambda: board.active is not None)
    board.add_node("limits", **{"--memory": "2g"})
    assert board.state is not None
    board.keep_boards()
    entry = board.state.data["boards"].get(board.key_of(str(api))) or {}
    assert "cairn" not in json.dumps(entry.get("draft") or {}) and "2g" not in json.dumps(entry), entry
    assert board.active is not None and board.board.first("cairn") is not None, "the active board still shown"
