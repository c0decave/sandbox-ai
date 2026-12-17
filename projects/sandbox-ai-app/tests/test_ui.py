"""The windows, offscreen: every page builds, the form drives the command line, the new pages work against
a fake run registry, log directory and session (no sandbox runs in these tests)."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest
import shiboken6

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore, QtGui  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from sandbox_ai_app import backend, i18n, theme, widgets  # noqa: E402
from conftest import read_now, settle_files  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
HERE = Path(__file__).resolve().parent


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    return tmp_path


@pytest.fixture
def window(qapp, env, monkeypatch):
    from sandbox_ai_app import terminal
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)  # confirm() says yes, messages are collected
    monkeypatch.setattr(widgets, "SHOWN", [])
    started = []
    w = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    if w.tray is not None:  # tests choose their tray (see FakeTray)
        w.tray.hide()
        w.tray = None
    w.sai.in_terminal = lambda argv, title="": ["term", *argv]
    monkeypatch.setattr("sandbox_ai_app.ui.QProcess.startDetached", lambda program, args: started.append([program, *args]) or True)
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", lambda *a, **k: None)
    w.started = started
    yield w
    w.shutdown()
    w.close()
    w.deleteLater()
    # Without an event loop deleteLater() never runs: every test's window would stay alive (and be restyled,
    # polled and repainted by all later tests).
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def fake_run(env, name="claude-abc", session=None):
    directory = env / "runtime" / "sandbox-ai" / "runs" / name
    (directory / "approvals").mkdir(parents=True)
    workspace = env / "project"
    workspace.mkdir(exist_ok=True)
    (directory / "run.json").write_text(json.dumps({
        "run": name, "agent": "claude", "backend": "podman", "workspace": str(workspace), "pid": os.getpid(),
        "session": session, "session_dir": str(env / "s"), "started": "2026-11-03T10:00:00Z", "proxy": True}))
    return directory


def ask(run, ident, seconds_ago=0, **question):
    asked = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - seconds_ago))
    (run / "approvals" / f"{ident}.json").write_text(json.dumps({"id": ident, "time": asked, "timeout": 60, **question}))


def texts(widget):
    """Every text the user can see in WIDGET (labels, buttons, line edits, table cells)."""
    found = []
    for child in widget.findChildren(QtWidgets.QWidget):
        for getter in ("text", "toPlainText", "title", "placeholderText"):
            if hasattr(child, getter) and not isinstance(child, QtWidgets.QLineEdit) or getter == "text" and \
                    isinstance(child, QtWidgets.QLineEdit) and child.echoMode() == QtWidgets.QLineEdit.EchoMode.Normal:
                try:
                    found.append(str(getattr(child, getter)()))
                except TypeError:
                    pass
        if isinstance(child, QtWidgets.QTableWidget):
            found += [child.item(r, c).text() for r in range(child.rowCount()) for c in range(child.columnCount())
                      if child.item(r, c)]
    return found


def row_of(table, text, column=0):
    """The visual row whose COLUMN shows TEXT."""
    return next(r for r in range(table.rowCount()) if table.item(r, column).text() == text)


# -- files --


def copy(page, wait, start):
    """Start a copy of the Files page and wait for its report."""
    assert start() is True
    assert wait(lambda: not page.task.running, 60)
    settle_files(page)  # (the panes are listed again, in a thread)
    return page.last_report



def open_dialog():
    """The dialog open now: a modal one, else the newest visible dialog (exec() no longer makes them modal)."""
    modal = QtWidgets.QApplication.activeModalWidget()
    if modal is not None:
        return modal
    shown = [w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, QtWidgets.QDialog) and w.isVisible()]
    return shown[-1] if shown else None


def close_modals_after(seconds):
    """A safety net for tests that open a real modal dialog: whatever is modal after SECONDS is closed, and
    again every second after that (a test that fails must not leave exec() running for ever). The timer."""
    def close():
        timer.setInterval(1000)
        for widget in QtWidgets.QApplication.topLevelWidgets():
            # (dialogs run with exec() are not modal any more - widgets.nonblocking_dialogs: every one open goes)
            if isinstance(widget, QtWidgets.QDialog) and widget.isVisible():
                widget.reject()
    timer = QtCore.QTimer()
    timer.timeout.connect(close)
    timer.start(int(seconds * 1000))
    return timer


# -- the tray, allowed always, what a question means --


class FakeTray:
    def __init__(self):
        self.messages = []

    def showMessage(self, *args):  # noqa: N802
        self.messages.append(args)

    def hide(self):
        pass


# -- other hosts: their questions, their running starts, their kept HOMEs --


def remote_question(host="ct1", **item):
    return backend.RemoteQuestion(host, {"run": "claude-r", "sandbox": "claude-r (~/srv)", "timeout": 60,
                                         "seconds_left": 40, "max_scope": "always", **item})


def question_toast(window, qapp, key):
    toast = window.question_toasts.get(key)
    assert toast is not None and toast.isVisible(), "the question came as a toast with its answers"
    return toast, {button.text(): button for button in toast.actions}


# -- the Sessions page's tree: hosts, their starts, what belongs to each start --


def sandboxes_tree(window, monkeypatch):
    """This machine: a session that reaches an MCP server and a helper, in a Podman pod, and that MCP server; ct1: a
    start that reaches an MCP server at its next start, and that server (which says whom it serves); ct2 does not
    answer."""
    work = backend.Instance("session", "session:work", "work", session="work", state="running", run="claude-abc",
                            record={"mcp_servers": ["fetch", "helper-codex-1234abcd"], "pod": "sandbox-work"})
    fetch = backend.Instance("mcp", "mcp:fetch", "fetch", mcp="fetch", state="running", run="mcp-fetch")
    web = backend.Instance("session", backend.remote_key("ct1", "web"), "web", state="running", host="ct1",
                           record={"attachable": True, "mcp": ["docs"], "mcp_running": []})
    docs = backend.Instance("mcp", backend.remote_key("ct1", "mcp-docs"), "mcp-docs", state="running", host="ct1",
                            record={"id": "mcp-docs", "serves": ["web"]}, ident="mcp-docs")
    monkeypatch.setattr(window.sai, "instances", lambda: ([work, fetch], []))
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1", "ct2"])
    monkeypatch.setattr(window.sai, "host_instances", lambda name, timeout=60: [web, docs] if name == "ct1" else (
        _ for _ in ()).throw(ValueError("ssh: connection timed out")))
    page = window.sandboxes
    read_now(page)
    page.refresh_remote()
    return page


def tree_item(page, host, ident=""):
    from sandbox_ai_app import start_tree
    return page.table.find_item(start_tree.row_id(host, ident))


def children(item, column=0):
    return [item.child(i).text(column) for i in range(item.childCount())]
