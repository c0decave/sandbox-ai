"""A start's own logs from the right-click menus (user 2026-11-25: "Terminals / Sessions & Sitzungen rechte Maustaste
Menü: Logfile der Sandbox öffnen"), offscreen: Look inside › Logs on the Sessions page and Logs on a terminal tab, an
entry per log, greyed with why for a start that has none (by its kind and state); the log viewer against a stand-in
of sandbox-ai (`sandbox-ai logs NAME --supervisor|--launcher|--mcp-calls --json [--since END]` here or over SSH):
what it asked, Follow appending what was written, Find round the end, control and bidi characters escaped, the bound
said, one window per start and log, a host too old said so; and once through the real sandbox-ai of this checkout."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, run_logs, widgets  # noqa: E402

from test_projects import env, project, window  # noqa: E402,F401 - shared fixtures
from test_tab_run_actions import running  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def at_once(function, *args, done, **kw):
    """widgets.background, but on this thread: DONE gets the result or the error at once."""
    try:
        result = function(*args)
    except Exception as exc:  # noqa: BLE001 - as background hands it on
        done(None, exc)
        return
    done(result, None)


def submenu(menu, *titles):
    """The submenu of MENU reached through TITLES."""
    for title in titles:
        menu = next(a.menu() for a in menu.actions() if a.menu() is not None and a.text() == title)
    return menu


def entries(menu):
    return {a.text(): (a.isEnabled(), a.toolTip()) for a in menu.actions() if not a.isSeparator()}


LOG_TITLES = ["Supervisor log", "Launcher log", "Connection log", "MCP calls", "Blocked egress and file access",
              "Approvals history", "Tor log"]


def test_look_inside_has_the_logs_of_the_selected_start(window):  # noqa: F811
    running(window).project = "/w"
    page = window.sandboxes
    page.table.selectRow(0)
    page.update_buttons()
    menu = widgets.context_menu(page.table, page.table.menu_entries())
    try:
        logs = submenu(menu, "Look inside", "Logs")
        assert list(entries(logs)) == LOG_TITLES
        assert all(enabled for title, (enabled, _) in entries(logs).items() if title != "Tor log"), entries(logs)
        assert entries(logs)["Tor log"][0] is False, "greyed: a start behind no Tor has no Tor log"
    finally:
        menu.deleteLater()


@pytest.mark.parametrize("kind, state, greyed", [
    ("run", "running", {"Supervisor log": "no supervisor log", "Tor log": "behind Tor"}),
    ("mcp", "running", {"Blocked egress and file access": "MCP server has no log folder", "Tor log": "behind Tor"}),
    ("session", "stopped", {"Approvals history": "Only while it runs", "Tor log": "behind Tor"}),
    ("unregistered", "running", {t: "not registered" for t in LOG_TITLES if t != "Launcher log"}),
])
def test_a_log_a_start_has_not_is_greyed_with_why(kind, state, greyed):
    instance = backend.Instance(kind, f"{kind}:x", "x", run="claude-x" if kind != "session" else None, session="x"
                                if kind == "session" else None, mcp="x" if kind == "mcp" else None, state=state,
                                project="/w")
    found = {}
    for text, enabled, why, _callback in run_logs.menu_entries(instance, lambda which: None, lambda: None):
        found[text] = (enabled, why)
    for title in LOG_TITLES:
        if title in greyed:
            assert found[title][0] is False and greyed[title].lower() in found[title][1].lower(), (title, found)
        else:
            assert found[title] == (True, None), (title, found)


def test_a_terminal_tab_has_the_same_logs(window):  # noqa: F811
    instance = running(window)
    group = window.sandboxes.logs_group(instance)
    assert group.title == "Logs" and [entry[0] for entry in group.entries] == LOG_TITLES
    terminals = window.built("terminals")
    if terminals is None or not hasattr(terminals, "logs_entry"):
        pytest.skip("no terminal page here (QtWebEngine)")
    entry = terminals.logs_entry(instance)
    assert isinstance(entry, widgets.MenuGroup) and [e[0] for e in entry.entries] == LOG_TITLES
    assert terminals.logs_entry(None)[1] is False


def test_the_tab_menu_lists_logs_beside_the_file_manager():
    import inspect
    from sandbox_ai_app import terminal
    source = inspect.getsource(terminal.TerminalsPage.tab_actions)
    assert "self.files_entry(instance),\n                self.logs_entry(instance)," in source


class Stand:
    """A SandboxAI stand-in: host_run answers from LOOKS (one per call, the last again), records what was asked."""

    def __init__(self, looks):
        self.looks, self.asked = list(looks), []

    def host_run(self, host, *args, timeout=120, input=None):
        self.asked.append((host, args))
        answer = self.looks.pop(0) if len(self.looks) > 1 else self.looks[0]
        return answer if isinstance(answer, tuple) else (0, json.dumps(answer), "")

    start_log = backend.SandboxAI.start_log
    start_logs_summary = backend.SandboxAI.start_logs_summary
    host_approvals_history = backend.SandboxAI.host_approvals_history


def look(lines, end, size=None, skipped=0, restarted=False, path="/s/sessions/web/supervisor.log"):
    return {"log": "supervisor", "path": path, "size": size or end, "start": skipped, "end": end,
            "skipped_bytes": skipped, "restarted": restarted, "lines": lines, "limit": 8 << 20}


@pytest.fixture
def viewer(qapp, monkeypatch):
    monkeypatch.setattr(run_logs, "background", at_once)
    made = []

    def make(looks, which="supervisor", host="local", folder_request=None):
        window = run_logs.LogViewer(None, Stand(looks), host, "web", which, folder_request=folder_request)
        made.append(window)
        return window
    yield make
    for window in made:
        window.timer.stop()
        window.deleteLater()


def test_the_viewer_reads_the_end_escapes_and_follows(viewer):
    window = viewer([look(["agent-sandbox: started", "\x1b[2Jforged\u202eevil"], 40),
                     look(["agent-sandbox: later"], 61)])
    assert window.sai.asked[0] == ("local", ("logs", "web", "--supervisor", "--json", "--lines", "20000"))
    text = window.text.toPlainText()
    assert text.splitlines() == ["agent-sandbox: started", "\\x1b[2Jforged\\u202eevil"]
    assert window.follow.isChecked() and window.timer.isActive()
    window.tick()
    assert window.sai.asked[-1][1][-2:] == ("--since", "40")
    assert window.text.toPlainText().splitlines()[-1] == "agent-sandbox: later" and window.end == 61
    window.follow.setChecked(False)
    assert not window.timer.isActive()
    asked = len(window.sai.asked)
    window.tick()
    assert len(window.sai.asked) == asked, "nothing read while Follow is off"


def test_a_rotated_log_is_shown_anew_and_the_bound_is_said(viewer):
    window = viewer([look(["old"], 9 << 20, size=20 << 20, skipped=12 << 20), look(["new"], 4, restarted=True)])
    assert "only the last 8 MiB of its 20.0 MiB" in window.status.text()
    window.tick()
    assert window.text.toPlainText() == "new" and "began anew" in window.status.text()


def test_find_goes_round_the_end_both_ways(viewer):
    window = viewer([look(["alpha", "beta", "alpha again"], 30)])
    window.find_field.setText("alpha")
    assert window.find() and window.text.textCursor().blockNumber() == 0
    assert window.find() and window.text.textCursor().blockNumber() == 2
    assert window.find() and window.text.textCursor().blockNumber() == 0 and "from the other end" in \
        window.status.text()
    assert window.find(backward=True) and window.text.textCursor().blockNumber() == 2
    window.find_field.setText("gamma")
    assert not window.find() and "Not found" in window.status.text()


def test_wrap_copy_save_and_the_folder(viewer, tmp_path, monkeypatch):
    opened = []
    window = viewer([look(["one", "two"], 8)], folder_request=opened.append)
    assert window.wrap.isChecked() and \
        window.text.lineWrapMode() == QtWidgets.QPlainTextEdit.LineWrapMode.WidgetWidth  # (wrapped by default)
    window.wrap.setChecked(False)
    assert window.text.lineWrapMode() == QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap
    window.copy()
    assert QtWidgets.QApplication.clipboard().text() == "one\ntwo"
    from sandbox_ai_app import state
    monkeypatch.setattr(state, "choose_save", lambda *a, **k: str(tmp_path / "copy.log"))
    window.save_copy()
    assert (tmp_path / "copy.log").read_text() == "one\ntwo\n" and "Saved" in window.status.text()
    assert window.folder_button.isEnabled()
    window.open_folder()
    assert opened == ["/s/sessions/web"]
    # (0.2.87: a host start's log folder opens in the Files page too - that host's own entry, at the folder)
    there = []
    remote = viewer([look(["x"], 2)], host="build-box", folder_request=lambda *args: there.append(args))
    assert remote.folder_button.isEnabled()
    remote.open_folder()
    assert there == [("/s/sessions/web", "build-box", True)]


def test_a_host_too_old_says_update_it(viewer):
    window = viewer([(2, "", "sandbox-ai logs: error: unrecognized arguments: --supervisor --lines 20000")],
                    host="build-box")
    assert window.sai.asked[0][0] == "build-box"
    assert "build-box's sandbox-ai is too old for this log: update it" in window.status.text()
    assert window.end is None and not window.timer.isActive()


def test_the_summary_and_the_approvals_are_read_whole(viewer):
    window = viewer([(0, "Blocked egress: none\n\x07bell\n", "")], which="summary")
    assert window.sai.asked[0] == ("local", ("logs", "web"))
    assert window.text.toPlainText() == "Blocked egress: none\n\\x07bell\n"
    assert not window.follow.isEnabled() and not window.folder_button.isEnabled()
    approvals = viewer([(0, "TIME  SANDBOX  ANSWER\n", "")], which="approvals")
    assert approvals.sai.asked[0][1][:2] == ("approvals", "history")


def test_one_window_per_start_and_log_raised_again(window, monkeypatch):  # noqa: F811
    monkeypatch.setattr(run_logs, "background", lambda *a, **k: None)  # (nothing read)
    instance = running(window)
    first = window.sandboxes.open_run_log(instance, "launcher")
    again = window.sandboxes.open_run_log(instance, "launcher")
    other = window.sandboxes.open_run_log(instance, "supervisor")
    try:
        assert first is again and other is not first
        assert run_logs.WINDOWS[("local", "web", "launcher")] is first
    finally:
        for made in (first, other):
            made.close()
    widgets.AUTO_ANSWER, saved = True, widgets.AUTO_ANSWER
    try:
        plain = backend.Instance("run", "run:r", "r", run="claude-r", state="running")
        assert window.sandboxes.open_run_log(plain, "supervisor") is None  # greyed: said, nothing opened
    finally:
        widgets.AUTO_ANSWER = saved


def test_the_real_sandbox_ai_reads_a_session_log(qapp, tmp_path, monkeypatch):
    """e2e: the viewer asks this checkout's sandbox-ai for a kept start's supervisor.log."""
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir(mode=0o700)
    directory = tmp_path / "state" / "sandbox-ai" / "sessions" / "web"
    directory.mkdir(parents=True)
    (directory / "session.json").write_text(json.dumps({"name": "web", "agent": "claude", "options": [],
                                                        "cwd": str(tmp_path)}))
    (directory / "supervisor.log").write_text("agent-sandbox: GITHUB_TOKEN=ghp_" + "a" * 36 + "\nready\n")
    monkeypatch.setattr(run_logs, "background", at_once)
    window = run_logs.LogViewer(None, backend.SandboxAI(), "local", "web", "supervisor")
    try:
        text = window.text.toPlainText()
        assert text.endswith("ready") and "ghp_" + "a" * 36 not in text, (text, window.status.text())
        assert window.where.text() == str(directory / "supervisor.log")
    finally:
        window.timer.stop()
        window.deleteLater()


# -- a start's folders: Look inside › Open in the file manager, a terminal tab's File manager (user 2026-11-25:
# "Im Sessions-Bereich scheint bei rechter Maustaste -> Dateimanager und dort dann den Ordner von der Sitzung öffnen
# zu fehlen") --

class Folders:
    """A SandboxAI stand-in for start_folders: host_run answers `list --folders --json` with LISTED."""

    def __init__(self, listed, packed=False):
        self.listed, self.packed, self.asked = listed, packed, []

    def host_run(self, host, *args, timeout=120, input=None):
        self.asked.append((host, args))
        return 0, json.dumps(self.listed), ""

    def module(self, name):
        import types
        if name == "homepack":
            return types.SimpleNamespace(state=lambda directory: "packed" if self.packed else "none")
        if name == "starts":  # (this machine's listing: in the app's process)
            return types.SimpleNamespace(folders=lambda: self.asked.append(("local", "folders")) or self.listed)
        return backend.SandboxAI().module(name)

    start_folders = backend.SandboxAI.start_folders


def test_the_folders_of_a_session_with_why_where_one_is_not_there(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    run_dir = tmp_path / "state" / "sandbox-ai" / "sessions" / "web"
    run_dir.mkdir(parents=True)
    listed = [{"kind": "session", "name": "web", "id": "web", "path": "/srv/web"},
              {"kind": "session", "name": "web", "id": "web", "path": "/srv/lib"},
              {"kind": "session", "name": "other", "id": "other", "path": "/srv/other"}]
    instance = backend.Instance("session", "session:web", "web", session="web", state="stopped", ident="web")
    stand = Folders(listed, packed=True)
    found = stand.start_folders(instance)
    assert stand.asked == [("local", "folders")]
    assert found == [{"kind": "workspace", "path": "/srv/web", "why": None},
                     {"kind": "workspace", "path": "/srv/lib", "why": None},
                     {"kind": "home", "path": None, "why": "home-packed"},
                     {"kind": "run-dir", "path": str(run_dir), "why": None}]
    remote = backend.Instance("session", "host:lab:web", "web", host="lab", state="running", ident="web")
    remote_stand = Folders(listed + [{"kind": "session-home", "name": "web", "id": "web", "path": "/h/web/home"}])
    found = remote_stand.start_folders(remote)
    assert remote_stand.asked == [("lab", ("list", "--folders", "--json"))], "a host's: over SSH"
    assert [item["kind"] for item in found] == ["workspace", "workspace", "home", "run-dir"]
    assert found[2]["path"] == "/h/web/home" and found[3] == {"kind": "run-dir", "path": None, "why": "run-dir-host"}


def test_look_inside_lists_the_folders_and_opens_one(window, monkeypatch):  # noqa: F811
    instance = running(window)
    page = window.sandboxes
    monkeypatch.setattr(page, "read_folders", lambda i: None)  # (read below by hand)
    page.folders_known.pop(instance.key, None)
    group = page.folders_group(instance)
    assert group.title == "Open in the file manager" and group.entries[0][:2] == ("Reading its folders…", False)
    page.folders_known[instance.key] = (backend.time.monotonic(), [
        {"kind": "workspace", "path": "/srv/web", "why": None},
        {"kind": "home", "path": None, "why": "home-packed"},
        {"kind": "run-dir", "path": "/s/sessions/web", "why": None}], None)
    group = page.folders_group(instance)
    texts = [(entry[0], entry[1]) for entry in group.entries]
    assert texts == [("Workspace: /srv/web", True), ("HOME", False), ("Session folder: /s/sessions/web", True),
                     ("Copy session folder path", True)]
    assert "packed" in group.entries[1][2]
    opened = []
    monkeypatch.setattr(page, "folder_request", lambda path, host="local": opened.append((host, path)))
    group.entries[0][3]()
    assert opened == [("local", "/srv/web")]
    page.table.selectRow(0)
    page.update_buttons()
    menu = widgets.context_menu(page.table, page.table.menu_entries())
    try:
        folders = submenu(menu, "Look inside", "Open in the file manager")
        assert list(entries(folders))[0] == "Workspace: /srv/web"
    finally:
        menu.deleteLater()
    terminals = window.built("terminals")
    if terminals is not None and hasattr(terminals, "files_entry"):
        tab = terminals.files_entry(instance)
        assert isinstance(tab, widgets.MenuGroup) and tab.title == "File manager" and \
            [e[0] for e in tab.entries] == [e[0] for e in group.entries], "both menus agree"


def test_the_window_opens_a_hosts_folder_over_ssh(window, monkeypatch):  # noqa: F811
    asked = []
    window.show_page("files")
    files = window.built("files")
    monkeypatch.setattr(files, "show_start", lambda host, folder: asked.append((host, folder)) or True)
    assert window.show_local_folder("/home/me/proj", "lab") and asked == [("lab", "/home/me/proj")]
    assert window.show_local_folder("/s/sessions/web") and asked[-1] == ("local", "/s/sessions/web")


def test_the_real_sandbox_ai_lists_a_sessions_folders(tmp_path, monkeypatch):
    """e2e: this checkout's sandbox-ai (its listing, in the app's process) names a kept session's workspace and HOME,
    and the session's own folder is its run directory."""
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir(mode=0o700)
    workspace = tmp_path / "project"
    workspace.mkdir()
    directory = tmp_path / "state" / "sandbox-ai" / "sessions" / "web"
    (directory / "home").mkdir(parents=True)
    (directory / "session.json").write_text(json.dumps({"name": "web", "agent": "claude", "options": [],
                                                        "cwd": str(tmp_path), "workspace": str(workspace)}))
    instance = backend.Instance("session", "session:web", "web", session="web", state="stopped", ident="web")
    found = backend.SandboxAI().start_folders(instance)
    assert {"kind": "workspace", "path": str(workspace), "why": None} in found, found
    assert {"kind": "home", "path": str(directory / "home"), "why": None} in found, found
    assert found[-1] == {"kind": "run-dir", "path": str(directory), "why": None}


@pytest.mark.parametrize("host", ["local", "lab"])
def test_a_packed_home_is_unpacked_from_its_entry_then_opened(window, monkeypatch, host):  # noqa: F811
    """Dead-end round R16: Look inside › Open in the file manager › HOME of a session whose HOME is packed was greyed
    ("Resume unpacks it": a whole start for a look at its files). Its entry now asks once, unpacks it on its host
    (sandbox-ai gc --unpack NAME) and opens it on the Files page."""
    instance = running(window)
    instance.state, instance.host = "stopped", host
    page = window.sandboxes
    reads = []

    def read(which):
        reads.append(which.key)
        page.folders_known[which.key] = (backend.time.monotonic(), [
            {"kind": "home", "path": "/s/sessions/web/home", "why": None}], None)
        for fill in page.folders_waiting.pop(which.key, []):
            fill()
    monkeypatch.setattr(page, "read_folders", read)
    page.folders_known[instance.key] = (backend.time.monotonic(), [
        {"kind": "home", "path": None, "why": "home-packed" if host == "local" else "home-host"}], None)
    ran = []
    monkeypatch.setattr(page.sai, "host_run", lambda h, *args, **kw: ran.append((h, *args)) or (0, "", ""))
    from sandbox_ai_app import ui_sessions_actions
    monkeypatch.setattr(ui_sessions_actions, "background", at_once)
    monkeypatch.setattr(widgets, "choose", lambda parent, title, text, choices, **kw: "do")
    opened = []
    monkeypatch.setattr(page, "folder_request", lambda path, host="local", *rest: opened.append((host, path)))
    group = page.folders_group(instance)
    home = next(entry for entry in group.entries if entry[0] == "HOME")
    fix = home[6] if len(home) > 6 else None
    assert fix is not None, "greyed with nothing to press: " + str(home[2])
    fix()
    assert ran == [(host, "gc", "--unpack", "web")], ran
    assert opened == [(host, "/s/sessions/web/home")], "then opened"
