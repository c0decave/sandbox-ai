"""Split out of test_ui.py: test_ui_background."""
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import shutil  # noqa: F401
import sys  # noqa: F401
import time  # noqa: F401
from PySide6 import QtCore  # noqa: F401
from conftest import read_now  # noqa: F401
from pathlib import Path  # noqa: F401
from sandbox_ai_app import backend  # noqa: F401
from sandbox_ai_app import widgets  # noqa: F401
from test_ui import (  # noqa: F401
    FakeTray, HERE, QtWidgets, ask, close_modals_after, env, fake_run, open_dialog, pytestmark, row_of, texts, window,
)


def test_async_command_does_not_block_and_times_out(qapp, wait):
    from sandbox_ai_app.widgets import AsyncCommand
    results = []
    command = AsyncCommand(timeout=30)
    command.finished.connect(lambda *r: results.append(r))
    began = time.monotonic()
    assert command.start([sys.executable, "-c", "import time; time.sleep(0.5); print('done')"])
    assert time.monotonic() - began < 0.4 and not command.start(["true"])
    assert wait(lambda: results, 10) and results[0][0] == 0 and results[0][1].strip() == "done"
    slow = AsyncCommand(timeout=0.3)
    slow.finished.connect(lambda *r: results.append(r))
    slow.start([sys.executable, "-c", "import time; time.sleep(30)"])
    assert wait(lambda: len(results) == 2, 10) and results[1][0] == -1
    missing = AsyncCommand()
    missing.finished.connect(lambda *r: results.append(r))
    missing.start(["/nonexistent/program"])
    assert wait(lambda: len(results) == 3, 10) and results[2][0] == -1



def test_stopping_a_command_does_not_wait_on_the_gui_thread(qapp, tmp_path, wait):
    """Regression: AsyncCommand.stop() waited up to 1.5 s + 3 s on the GUI thread (on every selection change of
    the Images page, every timeout, at shutdown). It sends SIGTERM, reports the command stopped at once, and
    a timer sends SIGKILL to the group later if it still runs."""
    from sandbox_ai_app.widgets import AsyncCommand
    pid_file = tmp_path / "pid"
    stubborn = ("import os, signal, sys, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                "open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(60)")
    results = []
    command = AsyncCommand(timeout=60)
    command.finished.connect(lambda *r: results.append(r))
    command.start([sys.executable, "-c", stubborn, str(pid_file)])
    assert wait(lambda: pid_file.exists() and pid_file.read_text(), 20)
    pid = int(pid_file.read_text())
    began = time.monotonic()
    command.stop()
    assert time.monotonic() - began < 0.1, "stop() returns at once"
    assert results and results[0][0] == -1 and not command.running, "reported stopped at once"
    assert command.start([sys.executable, "-c", "print('next')"]), "a new command may start right away"
    assert wait(lambda: len(results) == 2, 20) and results[1][1].strip() == "next"

    def gone():
        try:
            return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] == "Z"
        except OSError:
            return True
    assert not gone(), "it ignores SIGTERM: still there right after stop()"
    assert wait(gone, 10), "killed later by the timer"
    assert len(results) == 2, "the stopped command reports nothing more"


# -- credentials --


def test_credentials_page_logins_and_secrets(window, env, wait, monkeypatch):
    page = window.credentials
    page.refresh()  # in a thread: asking the keyring may take seconds
    assert wait(lambda: not widgets.busy(page))
    assert [page.logins.item(r, 0).text() for r in range(page.logins.rowCount())] == list(window.sai.login_agents())
    assert "private files" in page.backend_label.text()
    page.name.setText("DEMO_TOKEN")
    page.value.setText("very-secret-value")
    assert page.value.property("secret_value") and page.value.show_toggle.isChecked(), "Show value: on"
    page.set_secret()
    # (cleared once it is kept, not at once: a primary password declined or wrong leaves it typed)
    assert not page.secret_buttons[0].isEnabled() or not widgets.busy(page)
    assert wait(lambda: not widgets.busy(page) and page.secrets.rowCount() == 1, 60)
    assert wait(lambda: page.value.text() == ""), "cleared once kept"
    assert [page.secrets.item(r, 0).text() for r in range(page.secrets.rowCount())] == ["DEMO_TOKEN"]
    stored = env / "data" / "sandbox-ai" / "secrets" / "DEMO_TOKEN"
    assert stored.read_text() == "very-secret-value"
    assert not any("very-secret-value" in text for text in texts(window)), "a secret's value is never shown"
    page.name.setText("bad name")
    page.value.setText("x")
    # (its nearest valid name is offered since 6f69eff86 - Use BAD_NAME; declined here: nothing runs)
    with monkeypatch.context() as declined:
        declined.setattr(widgets, "confirm", lambda *args, **kwargs: False)
        page.set_secret()
    assert page.value.text() == "x" and page.name.text() == "bad name"  # refused before anything ran
    page.name.setText("DEMO_TOKEN")
    page.delete_secret()
    assert wait(lambda: not widgets.busy(page) and page.secrets.rowCount() == 0, 60)
    assert not stored.exists()
    page.logins.selectRow(row_of(page.logins, "codex"))
    page.login(False)
    assert window.started[-1][-2:] == ["login", "codex"]
    page.login(True)
    assert window.started[-1][-3:] == ["login", "codex", "--logout"]


# -- terminals --


def test_terminal_tabs_or_the_terminal_window(window, env, monkeypatch, tmp_path, wait):
    from sandbox_ai_app import terminal
    window.set_project(str(env))
    # Without QtWebEngine or xterm.js: a terminal window.
    window.launch.start_in_app()
    assert window.started[-1][0] == "term" and window.terminals.tabs.count() == 0
    if terminal.MISSING:
        pytest.skip("QtWebEngine is not installed")
    web = tmp_path / "web"
    (web / "vendor").mkdir(parents=True)
    for name in ("terminal.html", "terminal.js"):
        shutil.copy(HERE.parent / "sandbox_ai_app" / "web" / name, web)
    for name in ("xterm.js", "addon-fit.js", "xterm.css"):
        shutil.copy(HERE / "fake_xterm" / name, web / "vendor")
    monkeypatch.setattr(terminal, "available", lambda w=None: (True, ""))
    window.terminals.web = web
    window.launch.agent.setCurrentText("codex")
    count = len(window.started)
    window.launch.start_in_app()  # the tab follows Chromium's sandbox check, in a thread
    assert wait(lambda: window.terminals.tabs.count() == 1, 30) and len(window.started) == count
    view = window.terminals.views()[0]
    assert view.argv[-5:] == ["codex", "--workspace", str(env), "--no-config", "--workspaces-as-given"]
    assert window.pages.currentWidget() is window.terminals
    assert window.terminals.tabs.tabText(0) == "codex"
    # A session attached in the app.
    session = env / "state" / "sandbox-ai" / "sessions" / "work"
    (session / "home").mkdir(parents=True)
    (session / "session.json").write_text(json.dumps({"agent": "claude", "options": [], "backend": "podman",
                                                      "workspace": str(env), "cwd": str(env), "created": "x"}))
    monkeypatch.setattr(window.sai, "ended_starts", lambda name="local": [])
    window.sandboxes.show_ended.setChecked(True)  # a stopped session is listed with "Ended" only
    read_now(window.sandboxes)
    window.sandboxes.table.selectRow(widgets.find_row(window.sandboxes.table, "session:work"))
    window.sandboxes.session("attach-app")
    assert wait(lambda: window.terminals.tabs.count() == 2, 30)
    assert window.terminals.views()[1].argv[-3:] == ["session", "attach", "work"]
    # Commands such as builds follow the setting.
    window.sai.save_setting("terminal", "window")
    window.system.tool(("build", "all"))
    assert window.started[-1][-2:] == ["build", "all"] and window.terminals.tabs.count() == 2
    window.terminals.close_all()
    assert window.terminals.tabs.count() == 0


# -- nothing slow on the GUI thread --


def test_slow_commands_do_not_block_the_window(window, env, monkeypatch, wait):
    import threading
    release = threading.Event()

    def slow_call(*args, timeout=120, input=None):
        release.wait(30)
        return 0, "done " + " ".join(args), ""
    monkeypatch.setattr(window.sai, "call", slow_call)
    monkeypatch.setattr(window.sai, "doctor", lambda backend="podman": release.wait(30) and [("ok", "Podman", "5", "")])
    monkeypatch.setattr(window.sai, "dry_run", lambda agent, argv: release.wait(30) and ({"plan": 1}, ""))
    # (the Board's and the Start page's dry run on this machine too: host_dry_run, since its timeout is said as one)
    monkeypatch.setattr(window.sai, "host_dry_run",
                        lambda host, agent, argv: release.wait(30) and ({"plan": 1}, ""))
    monkeypatch.setattr(window.sai, "mcp_catalog", lambda: release.wait(30) and ([], []))
    monkeypatch.setattr(window.sai, "rules_reload", lambda run, host="local": release.wait(30) and {"rules": []})
    monkeypatch.setattr("sandbox_ai_app.state.run_dialog", lambda dialog: [str(env)])
    from sandbox_ai_app import ui
    monkeypatch.setattr(ui.PrivacyDialog, "exec", lambda dialog: (dialog.paths.set_value([str(env)]),
                                                                  QtWidgets.QDialog.DialogCode.Accepted)[-1])
    run = fake_run(env)
    window.set_project(str(env))
    began = time.monotonic()
    window.system.privacy()
    window.system.check()
    window.launch.dry_run()
    window.mcp.load_catalog()
    read_now(window.sandboxes)
    window.sandboxes.table.selectRow(0)
    window.sandboxes.reload_rules()
    assert time.monotonic() - began < 3, "the commands run in the background"
    live_mcp = [window.sandboxes.run_named[key] for key in ("add-mcp", "remove-mcp", "add-kits", "remove-kits",
                                                              "agents-add", "agents-team", "agents-member-add",
                                                              "agents-member-remove", "agents-swap", "add-service",
                                                              "remove-service", "restart-with")]  # for kept starts only
    live_mcp.append(window.sandboxes.run_named["browser"])  # for a start with --browser only
    buttons = [window.system.privacy_button, window.system.check_button, window.launch.dry_button,
               window.mcp.load_button, *[b for b in window.sandboxes.run_buttons if b not in live_mcp]]
    assert not any(button.isEnabled() for button in buttons), "the buttons that started them wait"
    # Questions are still read and shown while the commands run.
    ask(run, "1700000000-1-7", kind="dns", name="pypi.org")
    window.approvals.poll_soon()
    assert wait(lambda: window.approvals.open.rowCount() == 1)
    release.set()
    pages = (window.system, window.launch, window.mcp, window.sandboxes)
    assert wait(lambda: not any(widgets.busy(page) for page in pages), 30)
    assert all(button.isEnabled() for button in buttons)
    assert window.system.checks.rowCount() == 1
    titles = [title for title, *_ in widgets.SHOWN]
    # (the Start page's folder followed the project opened meanwhile: its plan is said to be out of date - R2-20)
    assert any(t.startswith("Plan (dry run)") for t in titles) and any(t.startswith("Privacy check") for t in titles) \
        and "Reload the rules of claude-abc" in titles


def test_background_timeout_answers_at_once_but_keeps_the_button_until_the_thread_ends(qapp, wait):
    """A timeout tells DONE at once; the thread cannot be stopped, so its button stays disabled (and its owner busy)
    until it really ends - a second click meanwhile would run the same action twice. The late result is dropped."""
    import threading
    release, results = threading.Event(), []
    button = QtWidgets.QPushButton("x")
    owner = QtWidgets.QWidget()
    try:
        widgets.background(lambda: release.wait(30) and "late", owner=owner, source=button, timeout=0.2, work=True,
                           done=lambda result, error: results.append((result, error)))
        assert not button.isEnabled() and widgets.busy(owner) and widgets.working(owner)
        assert wait(lambda: results, 10)
        assert results[0][0] is None and isinstance(results[0][1], TimeoutError)
        assert not button.isEnabled() and widgets.busy(owner), "the thread still runs"
    finally:
        release.set()
    assert wait(lambda: button.isEnabled() and not widgets.busy(owner) and not widgets.working(owner), 10)
    assert not wait(lambda: len(results) > 1, 0.5), "the late result is dropped, done runs once"


def test_a_button_shared_by_two_calls_works_again_when_both_ended(qapp, wait):
    import threading
    first, second, done = threading.Event(), threading.Event(), []
    button = QtWidgets.QPushButton("x")
    disabled = QtWidgets.QPushButton("off")
    disabled.setEnabled(False)  # (nothing selected, say): stays as it was
    try:
        for event in (first, second):
            widgets.background(lambda e=event: e.wait(30), source=[button, disabled], done=lambda *r: done.append(r))
        first.set()
        assert wait(lambda: len(done) == 1, 10) and not button.isEnabled(), "the second call still runs"
    finally:
        first.set()
        second.set()
    assert wait(lambda: len(done) == 2, 10) and button.isEnabled() and not disabled.isEnabled()


def test_canonical_options_build_the_launchers_parser_once(monkeypatch):
    """A preset catalogue asks for the canonical form of every preset's options (the gallery: about 50); the launcher
    built its whole option parser at each call (0.6 s for the gallery). Remembered per option list, the parser once."""
    sai = backend.SandboxAI()
    launcher, built = sai.launcher, []
    real = launcher.build_parser
    monkeypatch.setattr(launcher, "build_parser", lambda: built.append(1) or real())
    first, second = ["-w", "/srv/a", "--allow-github"], ["--allow-pypi", "--workspace=/srv/b"]
    found = [sai.canonical_options(first), sai.canonical_options(second), sai.canonical_options(first)]
    assert len(built) <= 1, "the parser is built once at most (the launcher keeps its options by name since 0.1.92)"
    assert found == [launcher.canonical_options(first), launcher.canonical_options(second),
                     launcher.canonical_options(first)], "the same as the launcher's own"
    assert launcher.build_parser is not real and len(built) <= 1, "the launcher's own builds no parser again"


def test_a_worker_that_exits_reports_back(qapp, wait):
    """SystemExit (argparse, sys.exit in a module) in a worker: an error for DONE, not a thread that ends silently."""
    import sys
    results, owner = [], QtWidgets.QWidget()
    widgets.background(lambda: sys.exit(2), owner=owner, work=True, done=lambda r, e: results.append(e))
    assert wait(lambda: results, 10) and isinstance(results[0], SystemExit) and not widgets.busy(owner)


def test_background_calls_leave_nothing_alive(qapp, wait):
    """A page that polls makes thousands of calls a day: once delivered, a call, its closures and what they hold are
    gone (a connected closure that refers to its call used to keep both alive for good)."""
    import gc
    import weakref
    owner, button, done, refs = QtWidgets.QWidget(), QtWidgets.QPushButton("x"), [], []

    class Held:  # what a done callback refers to (a page's data, say)
        pass
    held = []
    for index in range(1000):
        thing = Held()
        held.append(weakref.ref(thing))
        call = widgets.background(lambda i=index: i, owner=owner, source=button, timeout=30,
                                  done=lambda result, error, t=thing: done.append(result))
        refs.append(weakref.ref(call))
        del call, thing
        if index % 100 == 99:
            assert wait(lambda: len(done) > index - 50, 10)
    assert wait(lambda: len(done) == 1000, 30)
    loop = QtCore.QEventLoop()  # deleteLater() runs in an event loop
    QtCore.QTimer.singleShot(100, loop.quit)
    loop.exec()
    gc.collect()
    assert sum(1 for ref in refs if ref() is not None) == 0, "ThreadCalls still alive"
    assert sum(1 for ref in held if ref() is not None) == 0, "what the callbacks held is still alive"
    assert not widgets.busy(owner) and button.isEnabled() and not widgets._keeper().children()


def test_an_abandoned_call_emits_nothing(qapp, wait):
    import threading
    release, results = threading.Event(), []
    call = widgets.ThreadCall(lambda: release.wait(30) and "result")
    call.finished.connect(lambda *r: results.append(r))
    call.start()
    widgets.ThreadCall.abandon_all()  # what the window does when it closes
    release.set()
    call.thread.join(10)
    assert not wait(lambda: results, 0.5) and call not in widgets.ThreadCall._alive


def test_closing_while_work_runs_asks_and_stops_copies(window, monkeypatch, wait):
    import threading
    from PySide6.QtGui import QCloseEvent
    release = threading.Event()
    widgets.background(lambda: release.wait(30), owner=window.system, work=True, done=lambda *r: None)
    widgets.background(lambda: release.wait(30), owner=window.kits, done=lambda *r: None)  # a read: never asked about
    stopped = []

    def copy(cancelled):  # a long copy: runs until it is cancelled
        while not cancelled():
            time.sleep(0.01)
        stopped.append(True)
    window.files.task.thread(copy, lambda *r: None, "copy", cancellable=True)
    assert window.running_work() == ["File manager", "System"]
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # "Keep working"
    event = QCloseEvent()
    window.closeEvent(event)
    assert not event.isAccepted() and window.files.task.running
    title, text, _ = widgets.SHOWN[-1]
    assert title == "Quit" and "File manager, System" in text
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)  # "Stop and quit"
    monkeypatch.setattr("sandbox_ai_app.ui.QUIT_WAIT", 1)
    release.set()
    event = QCloseEvent()
    window.closeEvent(event)
    # Stopped in a thread (the window keeps painting and says so), then closed for good.
    assert not event.isAccepted() and not window.isEnabled() and "Stopping" in window.busy_label.text()
    assert wait(lambda: window.finished, 10) and stopped == [True], "the copy was cancelled and waited for"
    assert widgets.ThreadCall.running(work_only=True) == []


def test_pages_scroll_instead_of_squeezing_when_the_window_is_low(window, qapp):
    """Every page but the board's canvas and the terminals sits in a scroll area: in a low window its sections keep
    the height they need and the page scrolls up and down (never sideways)."""
    from sandbox_ai_app.ui import PageScroll
    assert isinstance(window.pages.frame_of(window.system), PageScroll)
    assert window.pages.frame_of(window.board) is window.board and window.pages.frame_of(window.terminals) is window.terminals
    window.show()
    for key in ("system", "credentials"):
        window.show_page(key, raise_window=False)
        assert window.pages.currentWidget() is getattr(window, key) and window.current_page() == key
    window.show_page("system", raise_window=False)
    window.resize(window.minimumSizeHint())
    qapp.processEvents()
    frame = window.pages.frame_of(window.system)
    page = window.system
    assert frame.viewport().height() < page.minimumSizeHint().height(), "the window is lower than the page"
    assert page.height() >= page.minimumSizeHint().height(), "the page keeps its height"
    assert frame.verticalScrollBar().maximum() > 0 and frame.horizontalScrollBar().maximum() == 0


def test_quitting_asks_only_about_terminals_that_really_end(window, monkeypatch):
    """A session's tab only detaches when the app quits (the sandbox and its agent run on): no question for it.
    Commands that end with the app are named in the question."""
    from PySide6.QtGui import QCloseEvent
    monkeypatch.setattr(window.terminals, "ending", lambda: [])
    monkeypatch.setattr(window.terminals, "detaching", lambda: ["a session"])
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    event = QCloseEvent()
    window.closeEvent(event)
    assert event.isAccepted() and not [t for t, *_ in widgets.SHOWN if t == "Quit"], "sessions: nobody was asked"


def test_quitting_names_the_commands_that_end_with_the_app(window, monkeypatch):
    from PySide6.QtGui import QCloseEvent
    monkeypatch.setattr(window.terminals, "ending", lambda: ["doctor", "build"])
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # "Keep the window"
    event = QCloseEvent()
    window.closeEvent(event)
    title, text, _ = widgets.SHOWN[-1]
    assert not event.isAccepted() and title == "Quit" and "doctor, build" in text and "Sessions keep running" in text


def test_an_answer_that_hangs_frees_the_buttons_after_a_while(window, env, monkeypatch, wait):
    """Regression: the answer ran in a ThreadCall without a timeout; a sandbox-ai call that never returned
    kept self.answering set, and Allow and Deny greyed out, for good."""
    import threading
    from sandbox_ai_app import pages
    run = fake_run(env)
    ask(run, "1700000000-1-9", kind="connect", destination="192.0.2.7:5432", address="192.0.2.7", port=5432)
    release = threading.Event()
    monkeypatch.setattr(window.sai, "answer", lambda *a, **k: release.wait(30) and (0, "", ""))
    monkeypatch.setattr(pages, "ANSWER_WAIT", 0.5)
    page = window.approvals
    page.poll()
    page.open.selectRow(0)
    try:
        page.answer("deny")
        assert page.answering is not None and not page.deny_button.isEnabled()
        assert wait(lambda: page.answering is None, 10), "given up after its timeout"
        assert page.deny_button.isEnabled() and page.message.text().startswith("Not answered")
    finally:
        release.set()


def test_a_question_can_be_answered_while_a_dialog_is_open(window, env, monkeypatch, wait):
    """Regression: a modal dialog (a message, confirm(), the wizard, Settings) blocked the main window and with
    it Allow and Deny; a question asked meanwhile was refused unanswered after 60 s. Dialogs block no window now
    (widgets.nonblocking_dialogs): the Approvals page answers while one is open; the Questions window is offered
    only above a dialog that is still modal (a file dialog)."""
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)  # real dialogs
    run = fake_run(env)
    page = window.approvals
    window.show()
    seen = {}

    def while_open():
        try:
            seen["dialog"] = open_dialog()
            seen["modal"] = QtWidgets.QApplication.activeModalWidget()
            ask(run, "1700000000-1-7", kind="connect", destination="192.0.2.7:5432", address="192.0.2.7", port=5432)
            page.poll()
            seen["blocked"] = page.blocked_by_dialog()
            seen["listed"] = wait(lambda: page.current() is not None, 10)
            page.answer("deny")
            seen["answered"] = wait(lambda: page.answering is None and
                                    (run / "approvals" / "1700000000-1-7.answer").exists(), 60)
        finally:
            if seen.get("dialog") is not None:
                seen["dialog"].reject()
    net = close_modals_after(90)
    QtCore.QTimer.singleShot(200, while_open)
    widgets.confirm(window, "Something else", "A question of another page", "OK")
    widgets.AUTO_ANSWER = True  # the window's teardown asks no real questions
    net.stop()
    assert seen.get("dialog") is not None and seen.get("modal") is None, "confirm() was open, blocking nothing"
    assert seen.get("blocked") is False and seen.get("listed")
    assert seen.get("answered"), "Deny worked on the page while the dialog was open"
    assert json.loads((run / "approvals" / "1700000000-1-7.answer").read_text())["decision"] == "deny"


def test_results_of_background_jobs_do_not_block(window, monkeypatch, wait):
    """Regression: the outcome of a finished job (ui.report, the Kits page, the privacy check, "Not answered")
    was a modal message box: while it was open, no question could be answered."""
    from sandbox_ai_app import ui
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    window.show()
    net = close_modals_after(3)
    began = time.monotonic()
    ui.report(window.sandboxes, "session stop", (0, "stopped", ""), None)
    window.kits.done("local", "sandbox-ai kits new", (0, "created", ""), None)  # in the page's message area
    assert time.monotonic() - began < 1.5, "nothing waited for a click"
    assert window.kits.message.text() == "sandbox-ai kits new: created"
    widgets.show_text(window.system, "Privacy check", "nothing found", modal=False)
    assert QtWidgets.QApplication.activeModalWidget() is None
    shown = [w for w in QtWidgets.QApplication.topLevelWidgets() if w.isVisible()
             and isinstance(w, (QtWidgets.QMessageBox, QtWidgets.QDialog))]
    assert len(shown) >= 1
    # A job that worked only says so: a short notice in the window, no box (test_live_regressions_toasts).
    from sandbox_ai_app import short_notices
    assert short_notices.SHOWN[-1] == ("session stop", "stopped")
    assert any(n.text == "stopped" for n in window.findChildren(short_notices.Notice))
    for widget in shown:
        widget.close()
    widgets.AUTO_ANSWER = True
    net.stop()


def test_connections_retry_after_a_read_error(window, env, monkeypatch, wait):
    logs = env / "state" / "sandbox-ai" / "logs" / "app-err"
    logs.mkdir(parents=True)
    (logs / "connections-1.jsonl").write_text(json.dumps({"time": "t1", "event": "http", "url": "https://a/"}) + "\n")
    real = backend.read_connections
    failing = [True]

    def flaky(*args, **kwargs):
        if failing:
            failing.clear()
            raise OSError("temporarily unreadable")
        return real(*args, **kwargs)
    monkeypatch.setattr(backend, "read_connections", flaky)
    page = window.connections
    page.refresh_directories()
    # (said in the page's own error line with its Try again since e5a64e88b, no longer in the detail pane)
    assert wait(lambda: "temporarily unreadable" in page.read_error.text() and not widgets.busy(page))
    assert page.table.rowCount() == 0 and page.state is None, "a failed read is not recorded as read"
    page.load()  # what the next tick does
    assert wait(lambda: page.table.rowCount() == 1)
    assert page.read_error.isHidden() and not page.read_error.text(), "the error goes once it is read"


def test_connections_look_at_the_log_off_the_gui_thread_one_look_at_a_time(window, env, monkeypatch, wait):
    import threading
    logs = env / "state" / "sandbox-ai" / "logs" / "app-stuck"
    logs.mkdir(parents=True)
    (logs / "connections-1.jsonl").write_text(json.dumps({"time": "t1", "event": "http", "url": "https://a/"}) + "\n")
    release, looks, gui = threading.Event(), [], threading.get_ident()
    real = backend.log_state

    def stuck(path):  # a stat that hangs (a network file system)
        looks.append(threading.get_ident())
        release.wait(30)
        return real(path)
    monkeypatch.setattr(backend, "log_state", stuck)
    page = window.connections
    page.refresh_directories()
    page.load()
    page.load()
    assert wait(lambda: looks, 5) and not wait(lambda: len(looks) > 1, 0.5), "no second look while one is stuck"
    assert looks[0] != gui, "log_state runs in a thread"
    release.set()
    assert wait(lambda: page.table.rowCount() == 1)


SPAWNER = """
import subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
open(sys.argv[1], "w").write(str(child.pid))
time.sleep(120)
"""


def test_quitting_stops_running_commands_with_their_children(window, env, monkeypatch, wait):
    # The window's own reads (the board's dry run, a slow subprocess on a CI runner, started again by its timer
    # whenever events are processed) end first and start no more: what is measured below is the stopped
    # command's thread alone.
    window.board.check_timer.stop()
    window.board.check_timer.blockSignals(True)  # its timeout is wired to check() itself: no new dry run
    widgets.ThreadCall.wait_all(120)
    pid_file = env / "child"
    monkeypatch.setattr(window.sai, "command", lambda *args: [sys.executable, "-c", SPAWNER, str(pid_file)])
    from sandbox_ai_app import ui
    monkeypatch.setattr(ui.PrivacyDialog, "exec", lambda dialog: (dialog.paths.set_value([str(env)]),
                                                                  QtWidgets.QDialog.DialogCode.Accepted)[-1])
    window.system.privacy()  # sandbox-ai privacy-check, up to 600 s
    assert wait(lambda: pid_file.exists() and pid_file.read_text(), 20)
    child = int(pid_file.read_text())
    assert window.running_work() == ["System"]
    left = window.stop_work(timeout=10)
    assert left == [], ("the command was stopped, so its thread ended; still running: "
                        + ", ".join(getattr(c.function, "__qualname__", repr(c.function)) for c in left))
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            os.kill(child, 0)
            if Path(f"/proc/{child}/stat").read_text().rpartition(")")[2].split()[0] == "Z":
                break
        except (ProcessLookupError, FileNotFoundError):
            break
        time.sleep(0.05)
    else:
        pytest.fail("the command's child process outlived the quit")


def test_sigterm_quits_without_questions(window, monkeypatch):
    import threading
    from PySide6.QtGui import QCloseEvent
    release = threading.Event()
    widgets.background(lambda: release.wait(30), owner=window.system, work=True, done=lambda *r: None)
    quit_called = []
    monkeypatch.setattr(QtWidgets.QApplication, "quit", staticmethod(lambda: quit_called.append(True)))
    monkeypatch.setattr("sandbox_ai_app.ui.QUIT_WAIT", 0.5)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # a question would be answered "Keep working"
    window.terminate()
    assert quit_called and window.quitting
    event = QCloseEvent()
    window.closeEvent(event)  # what quit() sends to the window
    assert event.isAccepted() and not [t for t, *_ in widgets.SHOWN if t == "Quit"], "nobody was asked"
    release.set()


def test_the_keyboard_starts_in_the_navigation(window, qapp):
    """Design review 0.1.95: with the focus visible, the window opened with its ring on the small « button that folds
    the navigation (the first in the tab order): the keyboard starts in the navigation instead, on the page shown."""
    window.show()
    window.activateWindow()
    qapp.processEvents()
    assert qapp.focusWidget() is window.nav


def orange_dot(icon):
    picture = icon.pixmap(64, 64).toImage()
    return picture.pixelColor(51, 13).name() == "#e8710a"


def test_the_window_and_the_tray_show_the_app_s_icon_with_a_dot_while_questions_wait(window):
    """Design review 0.1.95: theme.app_icon (the logo, an orange dot while a question waits) was never used: the
    window had no icon of its own and the tray showed Qt's question-mark icon, the same with or without questions."""
    assert not window.windowIcon().isNull() and not orange_dot(window.windowIcon())
    icons = []

    class Tray(FakeTray):
        def setIcon(self, icon):  # noqa: N802
            icons.append(icon)
    window.tray = Tray()
    window.pending_count = 2
    window.show_question_count()
    assert icons and orange_dot(icons[-1])
    window.pending_count = 0
    window.show_question_count()
    assert not orange_dot(icons[-1])


def test_closing_hides_to_the_tray_and_answering_goes_on(window, env, monkeypatch, wait):
    from PySide6.QtGui import QCloseEvent
    monkeypatch.setattr(backend, "setting", lambda key, *a: True if key == "notifications" else
                        backend.app_settings().get(key, backend.SETTINGS.get(key)))
    window.tray = FakeTray()
    window.show()
    event = QCloseEvent()
    window.closeEvent(event)
    assert not event.isAccepted() and not window.isVisible(), "hidden, not closed"
    notices = [t for t in window.notifier.toasts if "tray" in t.text.text()]
    assert len(notices) == 1 and notices[0].level == "info", "a one-line notice in the app's theme, once"
    assert window.tray.messages == [], "not the desktop's notification as well"
    window.show()
    window.closeEvent(QCloseEvent())
    assert len([t for t in window.notifier.toasts if "tray" in t.text.text()]) == 1
    window.notifier.close_all()
    run = fake_run(env)
    ask(run, "1700000000-1-8", kind="dns", name="pypi.org")
    window.approvals.poll_soon()
    assert wait(lambda: window.approvals.open.rowCount() == 1), "the questions are still read while hidden"
    closed = []
    window.closed.connect(lambda: closed.append(True))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    assert not window.quit_app(), "Quit in the tray menu asks first: a sandbox runs"
    assert "fails after" in widgets.SHOWN[-1][1] and not closed
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    asked = len(widgets.SHOWN)
    assert window.quit_app() and closed == [True] and window.finished and not window.approvals.timer.isActive()
    assert len(widgets.SHOWN) == asked + 1, "asked once"
    event = QCloseEvent()
    window.closeEvent(event)  # app.quit() closing the windows once more
    assert event.isAccepted() and closed == [True] and len(widgets.SHOWN) == asked + 1, "no second question"
    window.tray = None


def test_closing_closes_when_the_tray_setting_is_off(window):
    from PySide6.QtGui import QCloseEvent
    window.tray = FakeTray()
    window.sai.save_setting("tray", False)
    event = QCloseEvent()
    window.closeEvent(event)
    assert event.isAccepted() and window.finished
    window.tray = None


def test_logout_stops_the_work_and_asks_nothing(window, env, monkeypatch):
    from PySide6.QtGui import QCloseEvent
    fake_run(env)  # would make a normal close ask
    stopped = []
    monkeypatch.setattr(window, "stop_work", lambda timeout=None: stopped.append(True) or [])
    window.end_of_session(None)
    assert window.quitting and stopped == [True] and window.session_timer.isActive()
    window.session_goes_on()  # the logout was cancelled: back to normal
    assert not window.quitting
    window.end_of_session(None)
    event = QCloseEvent()
    window.closeEvent(event)
    assert event.isAccepted() and not [t for t, *_ in widgets.SHOWN if t == "Quit"]
    window.session_goes_on()
    assert window.quitting, "a session that ended stays ended"


def test_a_start_at_login_waits_for_the_tray(window, monkeypatch, wait):
    made = []
    monkeypatch.setattr(window, "make_tray", lambda: made.append(True))
    answers = iter([False, False, True])
    window.start_hidden(seconds=10, interval=20, available=lambda: next(answers))
    assert wait(lambda: made, 5) and not window.isVisible(), "the tray appeared: the window stays hidden"
    window.start_hidden(seconds=0.2, interval=20, available=lambda: False)
    assert wait(lambda: window.isVisible(), 5), "no tray in time: the window is shown"


def test_without_a_tray_closing_warns_that_questions_will_be_refused(window, env, monkeypatch):
    from PySide6.QtGui import QCloseEvent
    fake_run(env)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    event = QCloseEvent()
    window.closeEvent(event)
    title, text, _ = widgets.SHOWN[-1]
    assert not event.isAccepted() and title == "Quit"
    assert f"fails after {window.sai.approval_seconds} seconds" in text and "stays open" in text  # (24h review B)


def test_autostart_is_a_setting_written_only_when_ticked(window, env, wait):
    path = env / "config" / "autostart" / "sandbox-ai-app.desktop"
    assert not path.exists() and not window.system.autostart_box.isChecked()
    window.system.autostart_box.setChecked(True)
    assert wait(path.exists), "written once the folders sandboxes can write are read (in the background)"
    assert "--hidden" in path.read_text()
    window.system.autostart_box.setChecked(False)
    assert not path.exists()


def test_allowed_always_lists_and_forgets(window, env, wait):
    approvals = window.sai.module("approvals")
    if not hasattr(approvals, "remembered"):
        pytest.skip("this sandbox-ai has no approvals.remembered")
    project = env / "project"
    project.mkdir(exist_ok=True)
    approvals.remember(project, host="pypi.org")
    approvals.remember(project, tcp="192.0.2.5:5432")
    page = window.approvals
    page.load_always()
    assert wait(lambda: page.always.rowCount() == 2)
    page.always.selectRow(row_of(page.always, "pypi.org", 1))
    page.forget()
    assert "Forget pypi.org for" in widgets.SHOWN[-1][1]
    assert wait(lambda: not widgets.busy(page) and page.always.rowCount() == 1, 60)
    assert page.always.item(0, 1).text() == "192.0.2.5:5432" and page.always_message.text() == "Forgotten."


def test_a_question_shows_what_it_means(window, env, wait):
    run = fake_run(env)
    logs = window.sai.launcher.default_log_dir(env / "project")
    logs.mkdir(parents=True)
    (logs / "connections-20261103-100000-claude-abc.jsonl").write_text(json.dumps(
        {"time": "2026-11-03T09:59:00Z", "event": "denied", "destination": "192.0.2.7:5432"}) + "\n")
    ask(run, "1700000000-1-1", kind="dns", name="localhost")
    ask(run, "1700000000-1-2", kind="connect", destination="192.0.2.7:5432", address="192.0.2.7", port=5432,
        protocol="tls", host="db.example")
    page = window.approvals
    page.poll()
    page.open.selectRow(0)
    assert wait(lambda: "Nothing is looked up before you answer" in page.context.text(), 20), page.context.text()
    assert "127.0.0.1" not in page.context.text(), "the agent's name is never resolved before the answer"
    page.open.selectRow(1)
    assert wait(lambda: "not verified" in page.context.text(), 20), page.context.text()
    text = page.context.text()
    assert "Address 192.0.2.7, port 5432, protocol tls." in text and "db.example" in text
    # The run's log entries are quoted apart: monospace, read-only, labelled as the agent's text.
    assert "2026-11-03T09:59:00Z" not in text
    assert not page.context_log.isHidden() and page.context_log.isReadOnly()
    assert page.context_log.font().styleHint() == widgets.MONO.styleHint()
    assert page.context_log.toPlainText() == "> 2026-11-03T09:59:00Z  denied  192.0.2.7:5432"
    # (the caption is short; whose words they are: its tooltip - class review R5-4)
    assert page.context_log_label.text() == "Last connections:"
    assert "text the agent chose" in page.context_log_label.toolTip()
    page.open.selectRow(0)
    assert page.context_log.isHidden(), "no log entries for this one"
