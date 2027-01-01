"""Regressions from live use of the sandbox's own browser (--browser, its live view vnc_view.py): each test quotes what
the user reported. The real app (MainWindow offscreen, its Sandboxes & sessions page reading this account's sessions
and runs with sandbox-ai's own modules), a session and its run as sandbox-ai records them (session.json, run.json with
the "browser" record the launcher writes - browser.record of SANDBOX_AI_HOME), and the browser's container faked by
its VNC socket: a server on a Unix socket in a folder only this user can open, speaking RFB as x11vnc does."""
import contextlib
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import types

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import applog, backend, start_tree, vnc_view as V, widgets  # noqa: E402

HOME = os.environ.get("SANDBOX_AI_HOME")
pytestmark = pytest.mark.skipif(not HOME and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

from test_ui import window  # noqa: E402,F401 - the page's fixtures
from conftest import read_now  # noqa: E402


# -- the user's host: a session that runs, its run with a browser, the browser's display --------------------------

def live_fakes():
    """sandbox-ai's tests/live_fakes.py: a user's host with only Podman, tmux, ssh and npm faked on PATH."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("live_fakes_for_app", Path(HOME) / "tests/live_fakes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def env(tmp_path, monkeypatch):
    """The user's host (live_fakes.Host: their HOME, XDG folders, Podman's image store, the fakes on PATH) that the app
    and the sandbox-ai it calls run in; the runtime folder short (a Unix socket's path is at most 107 bytes)."""
    host = live_fakes().Host(tmp_path / "host") if HOME else None
    if host is not None:
        for name in ("SANDBOX_AI_NO_AUTO_BUILD", "SANDBOX_AI_MCP_NO_IMAGE_CHECK"):
            monkeypatch.delenv(name, raising=False)
        for name, value in host.env.items():
            if name.startswith(("FAKE_", "XDG_", "SANDBOX_AI_BUILD")) or name in ("HOME", "PATH"):
                monkeypatch.setenv(name, value)
    else:
        for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
            monkeypatch.setenv(name, str(tmp_path / sub))
    runtime = Path(tempfile.mkdtemp(prefix="sai-br-"))
    runtime.chmod(0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    workspace = tmp_path / "ws"
    workspace.mkdir(exist_ok=True)
    yield tmp_path
    shutil.rmtree(runtime, ignore_errors=True)


@pytest.fixture
def logged():
    """The app's log entries (what goes to app.log) while the test runs."""
    found = []
    listener = applog.add_listener(found.append)
    yield found
    applog.remove_listener(listener)


@pytest.fixture(autouse=True)
def no_windows_left():
    yield
    for window_ in list(V._open.values()):
        try:
            window_.close()
        except RuntimeError:
            pass
    V._open.clear()


def browser_module():
    """sandbox-ai's browser.py (SANDBOX_AI_HOME): what the launcher records of the browser in run.json."""
    import importlib.util
    root = Path(HOME) if HOME else Path(backend.shutil.which("sandbox-ai")).resolve().parent
    spec = importlib.util.spec_from_file_location("sandbox_browser_for_app", root / "sandbox" / "browser.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Session:
    """A kept session NAME that runs (its supervisor: a process of this test), its run RUN registered as the launcher
    registers it, with a browser of CONTROL when BROWSER (--browser, OPTIONS its session's options)."""

    def __init__(self, env, name="web-shop", run="claude-5e55a0b1", browser=True, control=None, options=None):
        self.env, self.name, self.run = env, name, run
        workspace = env / "ws"
        directory = Path(os.environ["XDG_STATE_HOME"]) / "sandbox-ai" / "sessions" / name
        (directory / "tmux").mkdir(parents=True)
        (directory / "home").mkdir()
        self.supervisor = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)",
                                            str(directory / "tmux")])
        options = (["--backend", "podman", "--browser", "chromium"] + (["--browser-control", control] if control
                                                                         else [])) if options is None else options
        (directory / "session.json").write_text(json.dumps({
            "agent": "claude", "options": options, "agent_args": [], "backend": "podman", "workspace": str(workspace),
            "cwd": str(workspace), "created": "2026-11-14T10:00:00Z", "started": "2026-11-14T10:00:00Z", "name": name,
            "ready": True, "keep": True, "mode": "tmux", "pid": self.supervisor.pid}))
        self.run_dir = Path(os.environ["XDG_RUNTIME_DIR"]) / "sandbox-ai" / "runs" / run
        (self.run_dir / "approvals").mkdir(parents=True)
        self.run_dir.parent.chmod(0o700)
        self.run_dir.chmod(0o700)
        pod = f"agent-session-{name}"
        record = {"run": run, "agent": "claude", "kind": "agent", "backend": "podman", "workspace": str(workspace), "pid": os.getpid(),
                  "session": pod, "session_dir": str(env / "s"), "name": name, "start": name, "pod": pod,
                  "started": "2026-11-14T10:00:05Z", "proxy": True, "browser": None}
        if browser:  # as agent_sandbox.register_run records it (browser.record), with the run's directory
            a = types.SimpleNamespace(browser="chromium", browser_control=control, browser_profile=None,
                                      browser_container={"name": "browser"}, control_dir=self.run_dir, run_id=run)
            record["browser"] = browser_module().record(a, pod)
        (self.run_dir / "run.json").write_text(json.dumps(record))
        self.record = record

    def end_run(self):
        """Its run ends (the session stops: its supervisor and its run's directory go)."""
        self.supervisor.kill()
        self.supervisor.wait()
        shutil.rmtree(self.run_dir, ignore_errors=True)

    @property
    def vnc(self):
        return Path(self.record["browser"]["vnc"])

    def end(self):
        self.end_run()


@pytest.fixture
def sessions(env):
    made = []

    def make(**kwargs):
        made.append(Session(env, **kwargs))
        return made[-1]
    yield make
    for session in made:
        session.end()


class FakeDisplay:
    """The browser container's x11vnc on its Unix socket (RUN.browser-vnc/vnc.sock, its folder 0700): RFB 3.8,
    security None, a display of WIDTH x HEIGHT; every connection is answered in a thread of its own."""

    def __init__(self, path, width=4, height=2):
        self.path, self.width, self.height, self.connections = Path(path), width, height, 0
        self.held = []  # its connections (drop: the container ended under them)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path.parent.chmod(0o700)
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(str(self.path))
        self.server.listen(4)
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while True:
            try:
                connection, _ = self.server.accept()
            except OSError:
                return
            self.connections += 1
            self.held.append(connection)
            threading.Thread(target=self.answer, args=(connection,), daemon=True).start()

    def answer(self, connection):
        try:
            connection.sendall(b"RFB 003.008\n")
            connection.recv(12)
            connection.sendall(b"\x01\x01")  # one security type: None
            connection.recv(1)
            connection.sendall(struct.pack(">I", 0))
            connection.recv(1)  # ClientInit
            connection.sendall(struct.pack(">HH", self.width, self.height) + b"\0" * 16 + struct.pack(">I", 7) +
                               b"browser")
            while connection.recv(4096):
                pass
        except OSError:
            pass
        finally:
            connection.close()

    def close(self):
        self.server.close()

    def drop(self):
        """The container ended: the display is gone, its connections closed under the viewer."""
        self.close()
        for connection in self.held:
            with contextlib.suppress(OSError):
                connection.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(OSError):
            os.unlink(self.path)


@pytest.fixture
def display():
    made = []

    def make(path, **kwargs):
        made.append(FakeDisplay(path, **kwargs))
        return made[-1]
    yield make
    for server in made:
        server.close()


def select(page, key):
    page.only_project.setChecked(False)
    read_now(page)
    item = page.table.find_item(start_tree.row_id("local", key))
    assert item is not None, f"{key} is not listed: {list(page.instances)}"
    page.table.select_item(item)
    return page.current()


def browser_entry(page):
    """The Browser entry of the right click on the selected row (Sandboxes & sessions)."""
    menu = widgets.menu_of(page.table)
    return next(action for action in menu.actions() if action.text() == "Browser")


def browser_tabs(window):  # noqa: F811
    terminals = window.built("terminals")
    if terminals is None:
        return []
    return [(index, terminals.tabs.tabText(index), terminals.tabs.widget(index))
            for index in range(terminals.tabs.count()) if terminals.tabs.tabText(index).startswith("Browser")]


def own_windows():
    """The browser views shown in a window of their own (on the desktop, outside the app's window)."""
    return [w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, V.BrowserWindow) and w.isVisible()]


# == "auf Browser geklickt, aber es passiert nichts" (2026-11-14) ======================================================

def test_the_browser_of_the_context_menu_opens_as_a_tab_in_the_app(window, env, sessions, display, logged,  # noqa: F811
                                                                    wait):
    """User: "Bei einer Session, die auch im Board einen Browser hat, auf Browser geklickt (Sitzung & Sessions → rechte
    Maustaste → Browser), aber es passiert nichts. Wo sollte der Browser dann überhaupt aufgehen? Brauchen wir nicht
    eine Kategorie wie Browser links und dann so etwas wie die Terminal-Fenster? Oder dass die Browser bei Terminals
    aufgehen?" -
    the cause: Browser opened the live view in a separate top-level window of its own (no
    parent: placed by the desktop wherever it liked - behind the app's window, on another screen -, never raised or
    activated, and a click again on one that was minimised or covered only "raised" it, which shows nothing). Now the
    browser opens where the terminals are: a tab "Browser: NAME" in the Terminals' tab row, shown at once, its display
    connected; no window of its own on the desktop."""
    session = sessions()
    server = display(session.vnc)
    page = window.sandboxes
    instance = select(page, f"session:{session.name}")
    assert V.browser_record(instance) is not None, "the session's run carries its browser (run.json)"
    entry = browser_entry(page)
    assert entry.isEnabled(), entry.toolTip()
    entry.trigger()
    assert own_windows() == [], "no window of its own, somewhere on the desktop"
    tabs = browser_tabs(window)
    assert [text for _, text, _ in tabs] == [f"Browser: {session.name}"], tabs
    index, _, panel = tabs[0]
    terminals = window.terminals
    assert window.current_page() == "terminals" and terminals.tabs.currentIndex() == index, "shown at once"
    assert not terminals.tabs.tabIcon(index).isNull(), "a browser icon"
    assert wait(lambda: "Connected" in panel.status.text(), 10), panel.status.text()
    assert server.connections == 1
    said = [e["message"] for e in logged if e["where"] == "browser"]
    assert any("tab" in line and session.name in line for line in said), said
    # Asked again (the button, the menu, the tab of its session): the same tab is shown, no second connection.
    terminals.tabs.setCurrentIndex(-1 if terminals.tabs.count() == 1 else 0)
    page.open_browser(instance)
    assert len(browser_tabs(window)) == 1 and terminals.tabs.currentWidget() is panel
    assert server.connections == 1


def test_every_reason_it_does_not_open_is_a_dialog_and_in_the_log(window, env, sessions, logged,  # noqa: F811
                                                                    monkeypatch):
    """User: "Bei einer Session, die auch im Board einen Browser hat, auf Browser geklickt (Sitzung & Sessions → rechte
    Maustaste → Browser), aber es passiert nichts. Wo sollte der Browser dann überhaupt aufgehen? Brauchen wir nicht
    eine Kategorie wie Browser links und dann so etwas wie die Terminal-Fenster? Oder dass die Browser bei Terminals
    aufgehen?" -
    when the browser cannot be shown, the Browser entry was greyed out (its reason only in a
    tooltip) or nothing came: a click did nothing. Now the entry can be clicked for every start that has a browser or has it in its options, and
    the reason is a real dialog (not a notice that goes by itself) and a line in app.log: a session whose options
    have the browser but whose run was started without it (the Board's browser part added later), a run whose
    browser only the agent drives, and a display socket that is not this user's alone. (2026-11-27: a run of an
    older sandbox-ai, which cannot take its browser while it runs, is asked "Restart with it" - declined here; one that
    can is offered "Start its browser now": test_browser_start_app.py.)"""
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # (the restart offered for added-later: declined)
    later = sessions(name="added-later", run="claude-0a0a0a0a", browser=False)
    agent = sessions(name="agent-only", run="claude-0b0b0b0b", control="agent")
    foreign = sessions(name="open-folder", run="claude-0c0c0c0c")
    foreign.vnc.parent.mkdir(mode=0o755)
    foreign.vnc.parent.chmod(0o755)
    page = window.sandboxes
    expected = {"added-later": "started without it", "agent-only": "Only the agent drives",
                "open-folder": "not yours alone"}
    for session in (later, agent, foreign):
        widgets.SHOWN.clear()
        select(page, f"session:{session.name}")
        entry = browser_entry(page)
        assert entry.isEnabled(), f"{session.name}: a click must answer ({entry.toolTip()})"
        entry.trigger()
        assert widgets.SHOWN, f"{session.name}: a dialog says why"
        title, text, _ = widgets.SHOWN[-1]
        assert title == "Browser" and expected[session.name] in text, (session.name, text)
        assert browser_tabs(window) == [] and own_windows() == []
        said = [e for e in logged if e["where"] == "browser" and session.name in e["message"]]
        assert said and expected[session.name] in said[-1]["message"], said


def test_a_session_the_listing_has_not_read_yet_still_knows_its_browser_option(window, sessions):  # noqa: F811
    """The complete run of 2026-11-28: under load "added-later" was told "This start has no browser of its own" - the
    Browser entry asked for the session's options as the listing last read them, and it had not read this one yet.
    Its options come from its own file then."""
    later = sessions(name="added-later", run="claude-0a0a0a0a", browser=False)
    page = window.sandboxes
    instance = select(page, f"session:{later.name}")
    window.sai.__dict__["_session_starts"] = {}  # (not read yet)
    assert window.sai.session_start(instance.ident) is None
    assert any(option in ("--browser", "-bw") for option in window.sai.session_options(instance.ident))
    assert page.wants_browser(instance)
    assert window.sai.session_options("no-such-session") == []


def terminal_tab(window, env, name):  # noqa: F811
    """A terminal tab attached to the start NAME (`sandbox-ai attach NAME`; a stand-in that waits), as Attach in the
    app opens it."""
    from sandbox_ai_app import terminal
    if terminal.MISSING:
        pytest.skip(f"QtWebEngine is not installed: {terminal.MISSING}")
    script = env / "bin" / "sandbox-ai"
    if not script.exists():
        script.parent.mkdir(exist_ok=True)
        script.write_text("#!/bin/sh\nexec sleep 60\n")
        script.chmod(0o755)
    return window.terminals.make_tab([str(script), "attach", name], name)


def test_the_browser_tab_sits_beside_its_terminal_and_moves_to_a_window_and_back(window, env, sessions,  # noqa: F811
                                                                                 display, wait):
    """User: "... Oder dass die Browser bei Terminals aufgehen?" - the browser's tab comes right after its session's
    terminal tab (not at the end of the row); its right click opens it in its own window (raised on the app's screen,
    the same connection) and its Back into the tabs puts it back beside the terminal; Focus in Sandboxes & sessions
    selects its start; Close tab ends its connection."""
    session = sessions()
    other = sessions(name="other", run="claude-0d0d0d0d", browser=False, options=[])
    server = display(session.vnc)
    page = window.sandboxes
    read_now(page)
    terminal_tab(window, env, session.name)
    terminal_tab(window, env, other.name)
    terminals = window.terminals
    page.open_browser(page.instances[f"session:{session.name}"])
    tabs = terminals.tabs
    assert [tabs.tabText(i) for i in range(tabs.count())] == [session.name, f"Browser: {session.name}", other.name]
    panel = tabs.widget(1)
    assert wait(lambda: "Connected" in panel.status.text(), 10), panel.status.text()
    menu = [entry[0] if entry else None for entry in terminals.tab_actions(1)]
    assert menu == ["Open in its own window", "Reconnect", "Other browser…", "Stop its browser", "Focus in Sessions", None,
                    "Close tab", "Close other tabs"]
    assert [e[0] for e in terminals.tab_actions(0) if isinstance(e, tuple)][1] == "Rename…", "a terminal tab keeps its own menu"
    actions = {entry[0]: entry for entry in terminals.tab_actions(1) if entry}
    actions["Open in its own window"][3]()
    assert [tabs.tabText(i) for i in range(tabs.count())] == [session.name, other.name]
    frame = panel.window()
    assert frame is not window and frame.isVisible() and frame.windowTitle() == f"Browser: {session.name}"
    area = (window.screen() or QtWidgets.QApplication.primaryScreen()).availableGeometry()
    assert area.intersects(frame.frameGeometry()), "on the app's screen"
    assert not panel.back.isHidden() and "Esc closes this window" in panel.strip.toolTip()
    assert server.connections == 1 and "Connected" in panel.status.text(), "the same connection"
    page.open_browser(page.instances[f"session:{session.name}"])  # asked again: its window, no tab
    assert tabs.count() == 2 and server.connections == 1
    panel.back.click()
    assert [tabs.tabText(i) for i in range(tabs.count())] == [session.name, f"Browser: {session.name}", other.name]
    assert tabs.widget(1) is panel and panel.back.isHidden() and not frame.isVisible()
    assert "Esc closes" not in panel.strip.toolTip(), "in a tab every key is the browser's"
    actions = {entry[0]: entry for entry in terminals.tab_actions(1) if entry}
    actions["Focus in Sessions"][3]()
    assert window.current_page() == "sandboxes" and page.current().key == f"session:{session.name}"
    actions["Close tab"][3]()
    assert [tabs.tabText(i) for i in range(tabs.count())] == [session.name, other.name]
    assert panel.down and not panel.client.socket.isOpen()


def test_the_browser_tab_closes_when_its_session_ends(window, env, sessions, display, logged, wait,  # noqa: F811
                                                     monkeypatch):
    """User: "... so etwas wie die Terminal-Fenster?" - as a terminal tab of a session that ended: the browser's tab
    says so and closes AUTO_CLOSE_MS later; one opened in its own window too."""
    from sandbox_ai_app import browser_tabs
    monkeypatch.setattr(browser_tabs, "AUTO_CLOSE_MS", 200)
    first = sessions()
    second = sessions(name="docs", run="claude-0e0e0e0e")
    display(first.vnc)
    display(second.vnc)
    page = window.sandboxes
    read_now(page)
    page.open_browser(page.instances[f"session:{first.name}"])
    page.open_browser(page.instances[f"session:{second.name}"])
    terminals = window.terminals
    browsers = terminals.browsers
    browsers.to_window(browsers.find(f"session:{second.name}"))
    assert len(browsers.panels()) == 2 and len(browsers.frames) == 1
    first.end_run()
    second.end_run()
    read_now(page)
    read_now(page)  # (its end is confirmed by the next read too: browser_tabs.CONFIRM_READS)
    titles = [terminals.tabs.tabText(i) for i in range(terminals.tabs.count())]
    assert titles == [f"Browser: {first.name} (ended)"], titles
    assert browsers.frames[0].windowTitle() == f"Browser: {second.name} (ended)"
    assert wait(lambda: not browsers.panels(), 5), "closed by itself, the window too"
    assert terminals.tabs.count() == 0
    said = [e["message"] for e in logged if e["where"] == "browser"]
    assert any("closed by itself" in line for line in said), said


def test_browser_tabs_come_back_at_the_next_start_only_while_their_session_runs(window, env, sessions,  # noqa: F811
                                                                                 display, logged):
    """User: "... so etwas wie die Terminal-Fenster?" - like the terminal tabs, the browser tabs open when the app ended
    come back at its next start: only those whose session still runs with a browser; the others are left out, and
    app.log says which and why."""
    from sandbox_ai_app import browser_tabs
    running = sessions()
    display(running.vnc)
    read_now(window.sandboxes)  # (the read the window began before)
    terminals = window.terminals
    store = terminals.store
    assert store is not None, "the Terminals page keeps its tabs in the app's state"
    store.set(browser_tabs.SAVED, [{"key": f"session:{running.name}", "name": running.name},
                                   {"key": "session:gone", "name": "gone"}])
    terminals.browsers.restored = False  # (the app's next start)
    shown = window.current_page()
    read_now(window.sandboxes)
    titles = [terminals.tabs.tabText(i) for i in range(terminals.tabs.count())]
    assert titles == [f"Browser: {running.name}"], titles
    assert window.current_page() == shown, "reopened in the background, not shown over the page chosen"
    said = [e["message"] for e in logged if e["where"] == "browser"]
    assert any("reopened web-shop" in line and "not reopened: gone (It does not run.)" in line for line in said), said
    assert store.get(browser_tabs.SAVED) == [{"key": f"session:{running.name}", "name": running.name}]
    # Renamed (sandbox-ai rename: its id, so its key, stays): the tab follows the name.
    renamed = backend.Instance("session", f"session:{running.name}", "shop", session="shop", state="running",
                               record=running.record)
    terminals.browsers.sync({renamed.key: renamed})
    assert [terminals.tabs.tabText(i) for i in range(terminals.tabs.count())] == ["Browser: shop"]
    assert store.get(browser_tabs.SAVED) == [{"key": f"session:{running.name}", "name": "shop"}]


def at_once(function, *args, done, **kwargs):
    try:
        result = function(*args)
    except Exception as exc:  # noqa: BLE001
        return done(None, exc)
    return done(result, None)


def test_the_boards_browser_part_to_a_session_whose_browser_opens_in_its_tab(window, env, display, wait,  # noqa: F811
                                                                            monkeypatch, sessions):
    """User: "Bei einer Session, die auch im Board einen Browser hat, auf Browser geklickt (Sitzung & Sessions → rechte
    Maustaste → Browser), aber es passiert nichts." - end to end: the Board's Browser part, the launcher's check of the
    board (the real sandbox-ai's dry run, Podman faked) accepts it and plans the browser's display socket, the start
    as a session goes to a terminal with --browser; the session it starts (registered as the launcher registers it,
    its browser's container faked by its display) is listed with its browser, and Browser in its right click opens the
    tab with the live view."""
    from sandbox_ai_app import board_view, prerequisites
    from sandbox_ai_app.board_view import BoardPage
    from sandbox_ai_app import terminal
    if not HOME:
        pytest.skip("needs SANDBOX_AI_HOME (its tests/live_fakes.py)")
    monkeypatch.setattr(board_view, "background", at_once)
    monkeypatch.setattr(prerequisites, "background", at_once)
    monkeypatch.setattr(terminal, "available", lambda web=None: (True, ""))
    live_fakes().Host(env / "host").add_image("localhost/claude-sandbox:latest", "localhost/sandbox-ai-browser:latest")
    workspace = env / "ws"
    started = []
    board_page = BoardPage(backend.SandboxAI(), lambda argv, title, **kw: started.append(argv) or True,
                           lambda: {"board_grid": 20})
    board_page.prerequisite_terminal = lambda: (lambda argv, title, ended: False)
    try:
        from sandbox_ai_app import board as B
        board = B.from_argv(board_page.sai, "claude", ["--backend", "podman"], [], workspaces=[str(workspace)])
        board_page.set_board(board, workspace)
        board_page.add_node("browser")
        board_page.check()
        assert board_page.verdict.text() == "The launcher accepts these options.", board_page.verdict.text()
        options = B.launcher_argv(board_page.sai, board_page.board)
        plan, message = board_page.sai.dry_run("claude", options)
        assert plan is not None, message
        assert plan["browser"]["control"] == "human" and plan["browser"]["display"]["vnc_socket"].endswith(
            ".browser-vnc/vnc.sock"), plan["browser"]
        assert board_page.start(session="web-shop") is not False, widgets.SHOWN
        argv = started[-1]
        assert argv[argv.index("--browser") + 1] == "chromium" and argv[argv.index("--session") + 1] == "web-shop"
    finally:
        board_page.deleteLater()
    # The session runs: registered as the launcher registers it (run.json "browser": browser.record), the browser's
    # container serving its display on the socket the record names.
    session = sessions(name="web-shop", options=argv[argv.index("claude") + 1:argv.index("--session")])
    server = display(session.vnc)
    page = window.sandboxes
    select(page, "session:web-shop")
    entry = browser_entry(page)
    assert entry.isEnabled()
    entry.trigger()
    tabs = browser_tabs(window)
    assert [text for _, text, _ in tabs] == ["Browser: web-shop"] and own_windows() == []
    panel = tabs[0][2]
    assert wait(lambda: "Connected" in panel.status.text(), 10), panel.status.text()
    assert server.connections == 1 and panel.control == "human"


def test_the_browser_tab_maximised_fills_the_app_framed_and_comes_back(window, env, sessions,  # noqa: F811
                                                                       display, wait):
    """User (2026-11-28): "vergrößern oder z.b. sogar maximieren in der app aber immernoch mit rahmen, damit man sieht
    das man in der ai sandbox ist" - the real app: its browser tab maximised (its Maximise button) fills the app's
    window, the frame says it is the AI sandbox's browser; the tab row keeps its place and its menu; Shift+F11 puts it
    back into its tab, connected all along; closed while maximised, nothing is left over the window."""
    session = sessions()
    server = display(session.vnc)
    page = window.sandboxes
    read_now(page)
    terminal_tab(window, env, session.name)
    page.open_browser(page.instances[f"session:{session.name}"])
    tabs = window.terminals.tabs
    panel = tabs.widget(1)
    assert wait(lambda: "Connected" in panel.status.text(), 10), panel.status.text()
    assert panel.frame_text().startswith(f"AI sandbox {session.name}: its browser (Chromium)")
    assert "127.0.0.1 in this browser is the sandbox's own loopback" in panel.note.text(), "where 127.0.0.1 is"
    panel.maximise.click()
    assert panel.maximised() and panel.overlay.geometry() == window.rect() and panel.isVisible()
    assert tabs.tabText(1) == f"Browser: {session.name}" and V.panel_of(tabs.widget(1)) is panel
    assert [entry[0] if entry else None for entry in window.terminals.tab_actions(1)][0] == "Open in its own window"
    assert window.terminals.views() == [tabs.widget(0)], "its held place is no terminal"
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    QtWidgets.QApplication.sendEvent(panel.view, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_F11,
                                                           Qt.KeyboardModifier.ShiftModifier, ""))
    assert tabs.widget(1) is panel and not panel.maximised() and server.connections == 1
    panel.toggle_maximised()
    actions = {entry[0]: entry for entry in window.terminals.tab_actions(1) if entry}
    actions["Close tab"][3]()
    assert tabs.count() == 1 and panel.down
    assert not window.findChildren(QtWidgets.QWidget, "browserMaximised") or all(
        not w.isVisible() for w in window.findChildren(QtWidgets.QWidget, "browserMaximised"))


# == 2026-11-29: the browser in Terminals, in the session's parts, reconnecting ======================================

def browser_group(window, index):  # noqa: F811
    from sandbox_ai_app import widgets as W
    group = next(entry for entry in window.terminals.tab_actions(index) if isinstance(entry, W.MenuGroup))
    return group, {entry[0]: entry for entry in group.entries}


def test_a_terminal_tabs_menu_has_the_browser_with_choose_reconnect_and_stop(window, env, sessions, display,  # noqa: F811
                                                                              wait, monkeypatch):
    """User (2026-11-29): "Man kann bei Terminals den Browser noch nicht auswählen - zwischen Firefox, Chromium, Tor
    Browser." - the terminal tab's right click has Browser > Open, Reconnect, Other browser…, Stop; for a session that
    has none, Start its browser… and Other browser… ask which browser opens now (the one dialog of Sessions' Browser)."""
    from sandbox_ai_app import browser_start
    has = sessions()
    none = sessions(name="no-browser", run="claude-0f0f0f0f", browser=False,
                    options=["--backend", "podman", "--browser", "chromium"])
    record = json.loads((none.run_dir / "run.json").read_text())  # (a sandbox-ai that can start it while it runs)
    (none.run_dir / "run.json").write_text(json.dumps({**record, "components_live": ["browser"]}))
    server = display(has.vnc)
    page = window.sandboxes
    read_now(page)
    terminal_tab(window, env, has.name)
    terminal_tab(window, env, none.name)
    group, entries = browser_group(window, 0)
    assert group.title == "Browser" and list(entries) == ["Open its browser", "Reconnect", "Other browser…",
                                                          "Stop its browser"]
    assert all(entry[1] for entry in entries.values()), {k: v[2] for k, v in entries.items()}
    entries["Open its browser"][3]()
    panel = browser_tabs(window)[0][2]
    assert wait(lambda: panel.client.ready, 10)
    assert server.connections == 1
    entries["Reconnect"][3]()  # (the same list: its callbacks act on the session of this tab)
    assert wait(lambda: server.connections == 2 and "Reconnected" in panel.status.text(), 10), panel.status.text()
    # a session with no browser: the choice is offered, Stop and Reconnect say why not
    _group, nothing = browser_group(window, 1 if window.terminals.tabs.tabText(1) == none.name else 2)
    assert nothing["Start its browser…"][1] and not nothing["Stop its browser"][1]
    assert nothing["Stop its browser"][2] == "It has no browser now."
    seen = []
    monkeypatch.setattr(widgets, "exec_dropped", lambda dialog: seen.append(dialog) or QtWidgets.QDialog.DialogCode.Rejected)
    nothing["Other browser…"][3]()
    assert seen and isinstance(seen[0], browser_start.OptionsDialog), "the dialog: which browser opens now"
    assert list(seen[0].radio) == ["chromium", "firefox", "torbrowser"]


def test_a_sessions_browser_is_a_part_with_its_kind_and_who_drives_it_and_its_actions(window, env, sessions,  # noqa: F811
                                                                                       monkeypatch):
    """User (2026-11-29): "Der Browser fehlt in der Sitzungsübersicht - wir wollen alles sehen, was die Session gerade
    bietet." - the running session's browser is a row of its parts (kind as people name it, who drives it, its state)
    with Open, Reconnect, Other browser…, Stop on its right click."""
    from sandbox_ai_app import session_components as SC
    session = sessions(control="both")
    page = window.sandboxes
    instance = select(page, f"session:{session.name}")
    item = {"kind": "browser", "name": "firefox", "state": "running", "detail": {"browser": "firefox",
                                                                              "control": "both"}, "expected": True,
            "option": ["--browser", "firefox"], "how": "start", "container": "pod-service-browser"}
    fields = SC.row_fields("local", item)
    assert fields["cells"][:3] == ["Browser", "Firefox ESR", "Firefox ESR, used by you and the agent"], fields["cells"]
    assert fields["icon"] == "browser"
    page.component_of["row"] = (instance.key, item)

    class Row:
        def data(self, _column, _role):
            return "row"
    monkeypatch.setattr(page, "component_at", lambda row: (instance, item))
    menu = page.part_menu(Row())
    texts = [entry[0] for entry in menu if isinstance(entry, tuple)]
    assert texts[:5] == ["Show on the Board", "Show its browser", "Reconnect", "Other browser…", "Stop its browser"], texts


def test_reconnect_of_a_browser_tab_works_after_the_tries_are_used_up_and_says_so(window, env, sessions, display,  # noqa: F811
                                                                                   wait, monkeypatch):
    """User (2026-11-29): "Wenn ich auf 'Neu verbinden' klicke, passiert scheinbar nichts." - the cause: a Reconnect
    started from the tries an earlier loss had used up (RETRIES), so the same message came back at once and nothing
    was tried; and a connection that worked looked the same after the click as before. Now Reconnect (the button, the
    tab's right click) starts from the first try, says "Reconnecting…" (the button too) and "Reconnected" after."""
    monkeypatch.setattr(V, "RETRY_MS", 20)
    monkeypatch.setattr(V, "RETRIES", 2)
    session = sessions()
    server = display(session.vnc)
    page = window.sandboxes
    read_now(page)
    page.open_browser(page.instances[f"session:{session.name}"])
    panel = browser_tabs(window)[0][2]
    assert wait(lambda: panel.client.ready, 10)
    # the browser's display goes (its container restarts) and stays away until the tries are used up
    server.close()
    session.vnc.unlink()
    panel.client.close()
    panel.lost("The browser's display was closed (the run ended?)")
    assert wait(lambda: panel.retries >= 2 and panel.link_state == V.LINK_LOST, 10), panel.status.text()
    given_up = panel.status.text()
    server = display(session.vnc)  # it comes back
    actions = {entry[0]: entry for entry in window.terminals.tab_actions(window.terminals.tabs.indexOf(panel)) if entry}
    actions["Reconnect"][3]()
    assert panel.status.text() != given_up and panel.link_state in (V.LINK_WAIT, V.LINK_INFO, V.LINK_OK)
    assert wait(lambda: panel.client.ready and server.connections == 1, 10), panel.status.text()
    assert "Reconnected" in panel.status.text() and panel.again.isEnabled()


# == "Browser gestartet, er beendet sich einfach wieder" (2026-12-21, again 2027-01-01: "serious issue") ===============

def test_a_browser_opened_while_its_start_was_listed_by_its_run_stays_once_the_session_is_listed(  # noqa: F811
        window, env, sessions, display, wait):
    """A start the Sessions page listed by its run for a moment (run:RUN: its session's row was not read yet) whose
    browser was opened then: its tab closed 3 s after the next read, which listed it as session:ID - taken for a start
    that ended. The same start is found by its display; the tab stays and follows the session's key."""
    session = sessions()
    display(session.vnc)
    page = window.sandboxes
    read_now(page)
    listed = page.instances[f"session:{session.name}"]
    early = backend.Instance("session", f"run:{session.run}", session.name, run=session.run, session=session.name,
                             state="running", record=listed.record)
    browsers = window.terminals.browsers
    panel = browsers.open(early)
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    for _ in range(2):
        read_now(page)
        wait(lambda: False, 1.0)
    tabs = window.terminals.tabs
    assert panel.ended_at is None and tabs.indexOf(panel) >= 0, tabs.tabText(tabs.indexOf(panel))
    assert panel.instance_key == f"session:{session.name}"
    session.end_run()
    read_now(page)
    read_now(page)  # (its end is confirmed by the next read too: browser_tabs.CONFIRM_READS)
    assert tabs.tabText(tabs.indexOf(panel)).endswith("(ended)"), "a start that really ended is still said so"


def mac_layout(session):
    """The run's record as on macOS (podman machine): the view connects to the host's own socket in RUN.browser-view,
    the runtime writes its display's state into RUN.browser-vnc (shared with the VM) - browser.view_socket."""
    view = session.run_dir.with_name(f"{session.run}.browser-view")
    view.mkdir(mode=0o700)
    vnc = session.vnc
    vnc.parent.mkdir(mode=0o700, exist_ok=True)
    session.record["browser"]["vnc"] = str(view / "vnc.sock")
    (session.run_dir / "run.json").write_text(json.dumps(session.record))
    state = {"size": [4, 2], "max": [2560, 1600], "min": [640, 480], "resizable": True, "why": None}
    (vnc.parent / "display.json").write_text(json.dumps(state))
    return view / "vnc.sock", vnc.parent, state


def test_on_macos_the_view_reads_the_displays_state_beside_the_runs_directory_not_the_relays(  # noqa: F811
        window, env, sessions, display, wait, monkeypatch):
    """Live on the Mac (2027-01-01): the view read the display's state from the folder of the socket it connects to -
    the relay's (RUN.browser-view), where there is none - so a display size chosen took the browser for one of an
    older sandbox-ai and STOPPED it and started it again (each time, and the size never came), and an end of the
    browser (its window closed, a crash) was never said in the view. It reads RUN.browser-vnc, as the runtime writes."""
    session = sessions()
    socket_path, folder, state = mac_layout(session)
    display(socket_path)
    page = window.sandboxes
    read_now(page)
    panel = page.open_browser(page.instances[f"session:{session.name}"])
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    restarted = []
    monkeypatch.setattr(panel, "start_again", lambda *a, **k: restarted.append(True))
    assert panel.resizable() == (True, None) and not panel.older()
    panel.choose_size((1600, 1000))
    assert restarted == [], "a size is asked of the display, the browser is not stopped for it"
    assert (folder / V.SIZE_REQUEST).read_text().strip() == "1600x1000"
    (folder / "display.json").write_text(json.dumps({**state, "ended": {"why": "signal SIGKILL", "count": 1}}))
    assert wait(lambda: "Its browser ended (signal SIGKILL); it starts again." in panel.status.text(), 10), \
        panel.status.text()


def test_a_browser_whose_container_ended_is_said_with_start_it_again(window, env, sessions, display, wait,  # noqa: F811
                                                                      monkeypatch):
    """Live on the Mac (2027-01-01): the browser's container ended (its runtime killed: nothing in it wrote why) and the
    view said "... connecting again…" for two minutes, then only what the socket said; `browser status` called it
    running. After a few tries the view asks `sandbox-ai browser status` (the real entry point, Podman faked): the
    container ended - said, error first, with how it ended, and its button starts it again."""
    session = sessions()
    server = display(session.vnc)
    page = window.sandboxes
    read_now(page)
    panel = page.open_browser(page.instances[f"session:{session.name}"])
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    store = Path(subprocess.run(["podman", "info", "--format", "{{.Store.GraphRoot}}"], capture_output=True,
                                text=True).stdout.strip())
    store.mkdir(parents=True, exist_ok=True)
    container = session.record["browser"]["container"]
    (store / "fake-containers.json").write_text(json.dumps({container: {"args": [], "state": "exited",
                                                                        "exit_code": 137, "oom_killed": True}}))
    monkeypatch.setenv("FAKE_PODMAN_MEMBERS", "1")
    server.drop()  # (its x11vnc went with the container)
    assert wait(lambda: panel.gone, 30), panel.status.text()
    text = panel.status.text()
    assert text.startswith("Its browser does not run: its container ended"), text
    assert "out-of-memory killer" in text and "exit status 137" in text, text
    assert panel.again.text() == "Start it again" and panel.again.isEnabled()


def test_a_paused_sessions_browser_says_it_stands_still_and_is_connected_again_on_resume(  # noqa: F811
        window, env, sessions, display, wait):
    """Live on the Mac (2027-01-01): a session paused in the app - its browser's container paused with it - and its
    browser's tab went on saying "Connected" with its link green, while the browser stood still and took no key or
    click. Now the tab says its session is paused (its title too), once; resumed, it is "Connected" again on the same
    connection."""
    session = sessions()
    server = display(session.vnc)
    page = window.sandboxes
    read_now(page)
    panel = page.open_browser(page.instances[f"session:{session.name}"])
    assert wait(lambda: "Connected" in panel.status.text(), 10), panel.status.text()
    terminals = window.terminals
    browsers = terminals.browsers

    def listed(state):
        return {f"session:{session.name}": backend.Instance("session", f"session:{session.name}", session.name,
                                                            session=session.name, state=state, record=session.record)}
    browsers.sync(listed("paused"))
    index = terminals.tabs.indexOf(panel)
    assert terminals.tabs.tabText(index) == f"Browser: {session.name} (paused)"
    assert "paused" in panel.status.text() and panel.link_state == V.LINK_WAIT, panel.status.text()
    assert not panel.status.isHidden(), "said in the tab, not only by the link's colour"
    browsers.sync(listed("paused"))
    assert terminals.tabs.tabText(index) == f"Browser: {session.name} (paused)" and browsers.panels() == [panel]
    browsers.sync(listed("running"))
    assert terminals.tabs.tabText(index) == f"Browser: {session.name}"
    assert "Connected" in panel.status.text() and panel.link_state == V.LINK_OK, panel.status.text()
    assert server.connections == 1, "the same connection: nothing was connected again"


def test_a_browser_that_gave_up_and_was_started_anew_elsewhere_is_connected_again_by_itself(  # noqa: F811
        window, env, sessions, display, wait, monkeypatch):
    """Live (2027-01-01, the app on Linux, the session on a Mac host): its browser gave up ("it ended 21 times within
    10 minutes; not started again") - said, with Start it again - and was started anew from elsewhere (`sandbox-ai
    hosts run mac1 browser start bs4s`, the web interface): it ran, and the tab went on saying "Its browser does not
    run" for good (its button would have stopped the new one to start yet another). While it says so, the view asks
    its start's host now and then whether its browser runs again, and once it does it connects to it by itself."""
    monkeypatch.setattr(V, "GONE_CHECK_MS", 300)
    session = sessions()
    server = display(session.vnc)
    page = window.sandboxes
    read_now(page)
    panel = page.open_browser(page.instances[f"session:{session.name}"])
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    store = Path(subprocess.run(["podman", "info", "--format", "{{.Store.GraphRoot}}"], capture_output=True,
                                text=True).stdout.strip())
    store.mkdir(parents=True, exist_ok=True)
    container = session.record["browser"]["container"]
    states = store / "fake-containers.json"
    states.write_text(json.dumps({container: {"args": [], "state": "exited", "exit_code": 1}}))
    monkeypatch.setenv("FAKE_PODMAN_MEMBERS", "1")
    server.drop()
    assert wait(lambda: panel.gone, 30), panel.status.text()
    wait(lambda: False, 1.5)  # (asked again while it is gone: still gone, nothing connected)
    assert panel.gone and panel.again.text() == "Start it again" and server.connections == 1
    states.write_text(json.dumps({container: {"args": [], "state": "running", "exit_code": 0}}))  # started anew
    again = display(session.vnc)
    assert wait(lambda: not panel.gone and again.connections == 1 and panel.link_state in (V.LINK_OK, V.LINK_INFO),
                30), panel.status.text()
    assert panel.client.ready and panel.again.text() == "Reconnect"
    assert "Connected" in panel.status.text() or "Reconnected" in panel.status.text(), panel.status.text()


def test_a_browser_tab_stays_while_its_session_runs_on_without_its_supervisor(window, env, sessions, display,  # noqa: F811
                                                                             wait, monkeypatch):
    """Check 5 (2027-01-01, the user: "closed again and again after about 5 s"): a session whose supervisor ended while
    its pod runs on (orphaned: tmux killed, the out-of-memory killer) still runs its browser's container - its display
    answers, its terminal tab stays (ui_shell.ACTIVE_TAB_STATES) - but the browser's tab took "orphaned" for ended and
    closed 3 s later, saying "Its session ended: its browser ended with it". It stays, connected, as the terminal's does;
    it goes once the session really ended (its pod too)."""
    session = sessions()
    server = display(session.vnc)
    directory = Path(os.environ["XDG_STATE_HOME"]) / "sandbox-ai" / "sessions" / session.name
    data = json.loads((directory / "session.json").read_text())
    data.update({"pod": f"agent-session-{session.name}", "run": session.run})
    (directory / "session.json").write_text(json.dumps(data))
    page = window.sandboxes
    read_now(page)
    panel = page.open_browser(page.instances[f"session:{session.name}"])
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    store = Path(subprocess.run(["podman", "info", "--format", "{{.Store.GraphRoot}}"], capture_output=True,
                                text=True).stdout.strip())
    store.mkdir(parents=True, exist_ok=True)
    (store / "fake-pods.json").write_text(json.dumps({f"agent-session-{session.name}": {}}))
    monkeypatch.setenv("FAKE_PODMAN_POD_LIVE", "1")  # (its pod runs on)
    session.supervisor.kill()  # its supervisor ends without its cleanup
    session.supervisor.wait()
    tabs = window.terminals.tabs
    for _ in range(3):
        read_now(page)
        assert page.instances[f"session:{session.name}"].state == "orphaned"
        wait(lambda: False, 1.2)
    assert tabs.indexOf(panel) >= 0 and panel.ended_at is None, tabs.tabText(tabs.indexOf(panel))
    assert tabs.tabText(tabs.indexOf(panel)) == f"Browser: {session.name}"
    assert panel.client.ready and server.connections == 1, panel.status.text()
    (directory / "exit.json").write_text(json.dumps({"run": session.run, "status": 0}))  # its end recorded (stop)
    session.end_run()
    read_now(page)
    assert page.instances[f"session:{session.name}"].state == "stopped"
    read_now(page)  # (its end is taken on the second read that does not list it running: browser_tabs.end_confirmed)
    assert tabs.tabText(tabs.indexOf(panel)).endswith("(ended)")


def test_a_browser_that_ended_with_its_display_is_still_said_once_the_view_is_connected_again(  # noqa: F811
        window, env, sessions, display, wait):
    """Check 5 (2027-01-01, live on the Mac): its X server ended, its runtime started the display and the browser
    again (said now: DISPLAY_STATE "ended"); the view said it - and a moment later its reconnect said "Connected"
    over it: nobody could read that the browser, its pages, had ended. The reconnect says it once more."""
    session = sessions()
    server = display(session.vnc)
    page = window.sandboxes
    read_now(page)
    panel = page.open_browser(page.instances[f"session:{session.name}"])
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    folder = session.vnc.parent
    server.drop()  # (its display went)
    assert wait(lambda: panel.link_state == V.LINK_WAIT, 10), panel.status.text()  # (connecting again)
    (folder / "display.json").write_text(json.dumps({"size": [4, 2], "resizable": False, "why": "fixed",
                                                    "ended": {"why": "its display ended (Xvfb)", "count": 1}}))
    assert wait(lambda: "Its browser ended (its display ended (Xvfb))" in panel.status.text(), 10), \
        panel.status.text()
    wait(lambda: False, V.RETRY_MS / 1000 * 2 + 0.3)  # (two more tries to reach its display: the end stays said -
    assert "Its browser ended (its display ended (Xvfb))" in panel.status.text(), panel.status.text()  # CI #266)
    display(session.vnc)  # its display is back
    assert wait(lambda: panel.client.ready and panel.status.text().startswith("Connected"), 15), panel.status.text()
    assert panel.status.text() == ("Connected again: 4×2 - its browser had ended (its display ended (Xvfb)) and was "
                                   "started again."), panel.status.text()


def test_a_browser_opened_while_its_container_is_not_made_yet_waits_for_it(window, env, sessions, display,  # noqa: F811
                                                                          wait, monkeypatch):
    """Check 5 (2027-01-01): run.json names the browser from the start's first moment (register_run), its container is
    made later - with its pod, once the image is checked (seconds, a minute on a slow host). A view opened in between
    found no display, asked `browser status` after three tries - "no such container": taken for one removed - and said
    "Its browser does not run: its container is gone (removed)" and stopped trying, while the browser came up a
    moment later. A container that was never there is one that is still to come (its display's state is not there
    either: its runtime has not run); the view waits and connects once it is up."""
    session = sessions()
    monkeypatch.setenv("FAKE_PODMAN_MEMBERS", "1")  # (Podman knows no container of it yet)
    page = window.sandboxes
    read_now(page)
    panel = page.open_browser(page.instances[f"session:{session.name}"])
    wait(lambda: panel.gone, 8)
    assert not panel.gone, panel.status.text()
    assert "Waiting for the browser's display" in panel.status.text(), panel.status.text()
    display(session.vnc)  # its container is up: its display answers
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
