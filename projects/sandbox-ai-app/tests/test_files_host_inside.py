"""A host's sandbox folder in the File manager (0.2.87, remote parity P19, P28): Copy path in the sandbox and Open in
the session's browser work for a file of a running start on one of sandbox-ai's hosts - its `list --folders --json`
says where the agent has each folder ("sandbox"), `browser open` runs there. Before: this machine's files only."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, files_page  # noqa: E402
from test_files_host_sandboxes import remote as hosted  # noqa: E402,F401 - the fixture
from test_files_page import select, settle, setup  # noqa: E402,F401
from test_files_remote import FAKE, served  # noqa: E402,F401


def test_the_backend_keeps_where_the_agent_has_a_hosts_folders(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    if not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"):
        pytest.skip("set SANDBOX_AI_HOME to a sandbox-ai checkout")
    sai = backend.SandboxAI()
    listed = [{"kind": "run", "name": "web", "id": "web", "path": "/srv/p", "sandbox": "/work"},
              {"kind": "run", "name": "web", "id": "web", "path": "/srv/extra", "sandbox": "/workspaces/extra"},
              {"kind": "session-home", "name": "web", "id": "web", "path": "/state/web/home", "sandbox": "/root"},
              {"kind": "session", "name": "old", "id": "old", "path": "/srv/old"},
              {"kind": "run", "name": "bad", "id": "bad", "path": "/srv/bad", "sandbox": "relative\n"}]
    monkeypatch.setattr(sai, "host_run", lambda name, *args, **kw: (0, json.dumps(listed), ""))
    assert sai.host_sandbox_paths("lab") == {}
    assert len(sai.host_file_roots("lab")) == 5
    assert sai.host_sandbox_paths("lab") == {"/srv/p": ("/work", "web"), "/srv/extra": ("/workspaces/extra", "web"),
                                             "/state/web/home": ("/root", None)}


def test_copy_path_in_the_sandbox_and_the_sessions_browser_for_a_hosts_file(hosted, wait):
    page, home, ws, reader = hosted
    left = page.left
    folder = str(home / "lab" / "proj")
    page.sai.host_sandbox_paths = lambda host: {folder: ("/work", "claude-abc")} if host == "lab" else {}
    lab = files_page.host_folder("lab", folder)
    assert wait(lambda: left.roots.findData(lab) >= 0, 10)
    left.roots.setCurrentIndex(left.roots.findData(lab))
    assert wait(lambda: left.root is not None and left.remote() and left.listing is None, 15), page.message.text()
    settle(left)
    page.activate(left)
    path = folder + "/notes.txt"
    assert page.sandbox_base(path, left) == (folder, "/work")
    assert page.path_forms(left, path) == {"absolute": path, "relative": "notes.txt", "sandbox": "/work/notes.txt"}
    assert page.sandbox_base("/elsewhere/x", left) is None
    select(left, "notes.txt")
    entry = left.chosen()[0]
    options, why = page.session_browser_options(left, entry)
    assert why is None and [(o["start"], o["host"], o["sandbox_path"]) for o in options] == [
        ("claude-abc", "lab", "/work/notes.txt")]
    opened = []
    page.sai.browser_open = lambda host, start, where: opened.append((host, start, where)) or {
        "ok": True, "message": "opened there"}
    page.browser_targets_at = 1e18  # (this machine's sessions: read already)
    page.open_in_session_browser(left, entry)
    assert wait(lambda: opened == [("lab", "claude-abc", path)], 15), page.message.text()
    assert wait(lambda: "opened there" in page.message.text(), 15)


def test_a_folder_of_a_host_that_is_no_sandboxes_is_shown_in_the_hosts_own_entry(hosted, wait):
    """P26, P23: a host start's log folder (the log viewer's Open in the file manager) and an MCP server's exchange
    folder there are no sandbox's folder: the host's own entry opens at them (before: "Only for a start of this
    machine", the button hidden)."""
    page, home, ws, reader = hosted
    left = page.left
    folder = str(home / "lab" / "kept")
    assert wait(lambda: left.roots.findData(files_page.HOST_PREFIX + "lab") >= 0, 10)
    assert page.show_start("lab", folder, True)
    assert wait(lambda: left.root is not None and left.remote() and left.listing is None and
                left.path_text() == folder, 15), (left.path_text(), page.message.text())
    assert left.roots.currentData() == files_page.HOST_PREFIX + "lab"
    assert page.show_start("nowhere", "/x", True) and "nowhere" in page.message.text()


def test_the_log_viewer_and_the_exchange_folder_ask_for_the_hosts_folder(qapp):
    from sandbox_ai_app import mcp_fields, run_logs
    asked = []
    viewer = run_logs.LogViewer.__new__(run_logs.LogViewer)
    viewer.host, viewer.path = "lab", "/var/log/sai/run-1/supervisor.log"
    viewer.folder_request = lambda *args: asked.append(args)
    run_logs.LogViewer.open_folder(viewer)
    assert asked == [("/var/log/sai/run-1", "lab", True)]

    class Window(QtWidgets.QWidget):
        def show_local_folder(self, folder, host="local", anywhere=False):
            asked.append((folder, host, anywhere))
    window = Window()
    box = mcp_fields.ExchangeFolder.__new__(mcp_fields.ExchangeFolder)
    QtWidgets.QWidget.__init__(box, window)
    box.host, box.rows = "lab", [{"path": "/srv/exchange/files"}]
    assert box.host_opener() is not None
    mcp_fields.ExchangeFolder.open_it(box)
    assert asked[-1] == ("/srv/exchange/files", "lab", True)
    window.deleteLater()
