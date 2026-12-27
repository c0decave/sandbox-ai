"""The SSH sessions on the Sessions page (a key of mode proxy: sandbox-ai ssh-keys sessions|watch|inject|kill|replay): the box
lists the sessions of the running sandboxes that have an SSH proxy, Watch, Watch and type and Replay open terminal tabs
with the command line that does the playing, Type… and End session… go to the proxy in the background (End asked first),
and the words are in German, Polish and Finnish."""
import json
import os
from pathlib import Path
import socket
import threading

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, i18n, ssh_sessions_view as V, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the fixtures

ROOT = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture(autouse=True)
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("en")


LIVE = {"id": "s0001", "kind": "shell", "target": "www.example.org:22", "user": "deploy", "command": None, "started": 1.0,
        "ended": None, "live": True, "status": None, "reason": None, "bytes_in": 12, "bytes_out": 3400,
        "recording": "s0001.cast", "input": True, "run": "run-1", "name": "web-run"}
ENDED = {**LIVE, "id": "s0002", "kind": "exec", "command": "ls -l", "live": False, "ended": 2.0, "status": 0,
         "reason": "closed", "input": False}
SFTP = {**ENDED, "id": "s0003", "kind": "sftp", "command": None, "recording": None}


def fake(sai, monkeypatch, rows):
    monkeypatch.setattr(sai, "ssh_proxy_supported", lambda: True)
    monkeypatch.setattr(sai, "ssh_sessions", lambda: list(rows))


def shown(window, monkeypatch, wait, rows=(LIVE, ENDED, SFTP)):
    window.sai.in_terminal = lambda argv, title="": None
    fake(window.sai, monkeypatch, rows)
    page = window.sandboxes
    opened = []
    page.ssh_box.in_terminal = lambda argv, title: opened.append((argv, title))
    page.ssh_box.refresh()
    assert wait(lambda: page.ssh_box.reading is None and page.ssh_box.rows == list(rows), 10)
    return page.ssh_box, opened


def test_the_box_is_hidden_until_a_run_has_ssh_sessions_and_lists_them(window, monkeypatch, wait):
    page = window.sandboxes
    assert not page.ssh_box.isVisibleTo(page)
    box, _ = shown(window, monkeypatch, wait)
    assert box.isVisibleTo(page) and box.title() == "SSH sessions" and box.table.rowCount() == 3
    rows = [[box.table.item(r, c).text() for c in range(box.table.columnCount())] for r in range(3)]
    assert rows[0][:4] == ["web-run", "s0001", "shell", "deploy@www.example.org:22"] and rows[0][6] == "live"
    assert rows[1][2:5] == ["command", "deploy@www.example.org:22", "ls -l"] and rows[1][6] == "ended: closed"
    assert rows[2][2] == "SFTP"
    shown_none, _ = shown(window, monkeypatch, wait, rows=())
    assert not shown_none.isVisibleTo(page)


def test_the_buttons_follow_the_selected_session(window, monkeypatch, wait):
    box, _ = shown(window, monkeypatch, wait)
    assert not box.buttons["watch"].isEnabled() and box.buttons["file"].isEnabled()
    box.table.selectRow(widgets.find_row(box.table, "run-1:s0001"))
    assert all(box.buttons[k].isEnabled() for k in ("watch", "type", "line", "end", "replay"))
    box.table.selectRow(widgets.find_row(box.table, "run-1:s0002"))
    assert box.buttons["watch"].isEnabled() and box.buttons["replay"].isEnabled()
    assert not box.buttons["end"].isEnabled() and "live session" in box.buttons["end"].toolTip()
    assert not box.buttons["type"].isEnabled()
    box.table.selectRow(widgets.find_row(box.table, "run-1:s0003"))   # SFTP: listed, nothing to play
    assert not box.buttons["replay"].isEnabled() and not box.buttons["watch"].isEnabled()
    assert "SFTP, scp and forwards are listed" in box.buttons["replay"].toolTip()


def test_watch_and_replay_open_terminal_tabs_with_the_command_lines_that_do_it(window, monkeypatch, wait):
    box, opened = shown(window, monkeypatch, wait)
    box.table.selectRow(widgets.find_row(box.table, "run-1:s0001"))
    box.watch()
    box.watch(True)
    box.replay()
    commands = [argv[-5:] if argv[-1] == "--type" else argv[-4:] for argv, _ in opened]
    assert commands == [["ssh-keys", "watch", "run-1", "s0001"], ["ssh-keys", "watch", "run-1", "s0001", "--type"],
                        ["ssh-keys", "replay", "run-1", "s0001"]]
    assert [title for _, title in opened] == ["SSH watch s0001 (web-run)", "SSH watch s0001 (web-run)",
                                              "SSH replay s0001 (web-run)"]
    box.table.selectRow(widgets.find_row(box.table, "run-1:s0002"))   # an ended one: Watch plays its recording
    box.watch()
    assert opened[-1][0][-4:] == ["ssh-keys", "replay", "run-1", "s0002"]


def test_the_command_lines_are_what_the_launcher_parses():
    """The words the box builds are taken by `sandbox-ai ssh-keys`'s own parser."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("ssh_keys_for_app_tests", ROOT / "sandbox" / "ssh_keys.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sai = backend.SandboxAI()
    for argv in (V.watch_argv(sai, LIVE), V.watch_argv(sai, LIVE, True), V.replay_argv(sai, LIVE)):
        words = argv[argv.index("ssh-keys") + 1:]
        parsed = module.parser().parse_args(words)
        assert (parsed.command, getattr(parsed, "run", None) or parsed.target, parsed.session) == (words[0], "run-1", "s0001")
    assert module.parser().parse_args(["watch", "r", "s0001", "--type"]).type is True


def test_type_goes_to_the_proxy_marked_as_the_humans_and_end_is_asked_first(window, monkeypatch, wait):
    box, _ = shown(window, monkeypatch, wait)
    calls = []
    monkeypatch.setattr(window.sai, "ssh_inject", lambda run, session, text: calls.append(("inject", run, session, text)))
    monkeypatch.setattr(window.sai, "ssh_kill", lambda run, session: calls.append(("kill", run, session)))
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("ls -l", True))
    box.table.selectRow(widgets.find_row(box.table, "run-1:s0001"))
    box.type_line()
    assert wait(lambda: calls == [("inject", "run-1", "s0001", "ls -l\n")], 10)
    asked = []
    monkeypatch.setattr("sandbox_ai_app.ssh_sessions_view.ask_first", lambda parent, action, *a, **k: asked.append(action) or False)
    box.end()
    assert asked == ["ssh-session-end"] and calls[-1][0] == "inject"      # refused: nothing was ended
    monkeypatch.setattr("sandbox_ai_app.ssh_sessions_view.ask_first", lambda parent, action, *a, **k: asked.append(action) or True)
    box.end()
    assert wait(lambda: ("kill", "run-1", "s0001") in calls, 10)
    assert backend.needs_confirm("ssh-session-end", {}) is not None


def test_nothing_is_typed_when_the_human_cancels_or_types_nothing(window, monkeypatch, wait):
    box, _ = shown(window, monkeypatch, wait)
    calls = []
    monkeypatch.setattr(window.sai, "ssh_inject", lambda *a: calls.append(a))
    box.table.selectRow(widgets.find_row(box.table, "run-1:s0001"))
    for answer in (("x", False), ("", True)):
        monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, answer=answer, **k: answer)
        box.type_line()
    assert calls == []


def test_a_recording_file_of_an_ended_run_is_replayed_by_its_folder_and_session(window, monkeypatch, wait, tmp_path):
    box, opened = shown(window, monkeypatch, wait)
    folder = tmp_path / "ssh-20261212-101010-run-1"
    folder.mkdir()
    (folder / "s0007.cast").write_text("{}\n")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName", lambda *a, **k: (str(folder / "s0007.cast"), ""))
    box.replay_file()
    assert opened[-1][0][-4:] == ["ssh-keys", "replay", str(folder), "s0007"]
    assert opened[-1][1] == "SSH replay s0007.cast"


# -- the backend: what the page reads and sends, without Podman --

def serve_ctl(path, answers, seen):
    """A one-request stand-in of the proxy's control socket at PATH (an older socket file there is replaced)."""
    if Path(path).exists():
        Path(path).unlink()
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(str(path))
    listener.listen(1)

    def run():
        connection, _ = listener.accept()
        stream = connection.makefile("rwb")
        request = json.loads(stream.readline())
        seen.append(request)
        stream.write(json.dumps(answers(request)).encode() + b"\n")
        stream.flush()
        connection.close()
        listener.close()
    threading.Thread(target=run, daemon=True).start()


def test_the_backend_reads_the_sessions_from_the_proxy_and_falls_back_to_the_recordings(env, tmp_path):
    ctl = Path("/tmp") / f"ssh-app-{os.getpid()}"
    ctl.mkdir(exist_ok=True)
    try:
        folder = tmp_path / "rec"
        folder.mkdir()
        (folder / "events.jsonl").write_text(json.dumps({"type": "session-start", "session": "s0009", "kind": "exec",
                                                         "command": "uptime", "target": "h:22", "user": "u", "ts": 5.0}) + "\n")
        record = {"name": "web-run", "pod": "agent-run-1", "podman_url": None,
                  "ssh_proxy": {"keys": [{"key": "web", "container": "agent-run-1-service-sp-web"}], "ctl": str(ctl),
                                "recordings": str(folder), "python": "/p", "server": "/s"}}
        sai = backend.SandboxAI()
        sai.live_runs = lambda: {"run-1": record}
        # no socket: the recordings
        rows = sai.ssh_sessions()
        assert [(r["id"], r["command"], r["run"], r["name"]) for r in rows] == [("s0009", "uptime", "run-1", "web-run")]
        # a proxy that answers: its live list; inject and kill go to it
        seen = []
        serve_ctl(ctl / "ctl.sock", lambda request: {"ok": True, "sessions": [{"id": "s0001", "live": True}]}, seen)
        assert [r["id"] for r in sai.ssh_sessions()] == ["s0001"] and seen == [{"op": "sessions"}]
        serve_ctl(ctl / "ctl.sock", lambda request: {"ok": True, "bytes": 3}, seen)
        assert sai.ssh_inject("web-run", "s0001", "ls\n")["bytes"] == 3
        assert seen[-1]["op"] == "inject" and seen[-1]["session"] == "s0001" and seen[-1]["data"] == "bHMK"
        serve_ctl(ctl / "ctl.sock", lambda request: {"ok": False, "error": "no session 's0042'"}, seen)
        with pytest.raises(ValueError, match="no session"):
            sai.ssh_kill("web-run", "s0042")
        with pytest.raises(ValueError, match="no running sandbox"):
            sai.ssh_kill("nobody", "s0001")
    finally:
        for path in ctl.glob("*"):
            path.unlink()
        ctl.rmdir()


# -- the words --

@pytest.mark.parametrize("language, title", [("de", "SSH-Sitzungen"), ("pl", "Sesje SSH"), ("fi", "SSH-istunnot")])
def test_the_box_speaks_german_polish_and_finnish(window, monkeypatch, wait, language, title):
    i18n.set_language(language)
    box = V.SshSessionsBox(window.sai, lambda argv, title: None)
    assert box.title() == title
    assert box.buttons["end"].text() != "End session…" and box.buttons["replay"].text() != "Replay"
    assert V.state_of({"live": False, "reason": "closed"}) != "ended: closed"


# -- a host's sandboxes: the same box, the same buttons, over SSH (remote parity P3) --

REMOTE = {**LIVE, "id": "s0005", "run": "run-9", "name": "far-run", "host": "mac"}


def test_the_backend_reads_and_controls_a_hosts_sessions_over_ssh(env, monkeypatch):
    sai = backend.SandboxAI()
    calls = []

    def host_run(name, *args, timeout=120, input=None, limit=None):
        calls.append((name, args, input))
        if args[:2] == ("ssh-keys", "sessions"):
            return 0, json.dumps([{"id": "s0005", "live": True, "run": "run-9", "name": "far-run"}, {"id": "old"}, 7]), ""
        if args[:2] == ("ssh-keys", "kill") and args[3] == "s0042":
            return 1, "", "sandbox-ai ssh-keys: no session 's0042'\n"
        return 0, "typed 3 bytes\n", ""
    monkeypatch.setattr(sai, "host_run", host_run)
    rows = sai.ssh_sessions("mac")
    assert rows == [{"id": "s0005", "live": True, "run": "run-9", "name": "far-run", "host": "mac"}]  # (a row without its run: an older host)
    assert calls[-1] == ("mac", ("ssh-keys", "sessions", "--json"), None)
    sai.ssh_inject("run-9", "s0005", "ls\n", host="mac")
    assert calls[-1] == ("mac", ("ssh-keys", "inject", "run-9", "s0005", "--stdin"), "ls\n")   # (never an argument there)
    sai.ssh_kill("run-9", "s0005", host="mac")
    assert calls[-1] == ("mac", ("ssh-keys", "kill", "run-9", "s0005"), None)
    with pytest.raises(ValueError, match="no session"):
        sai.ssh_kill("run-9", "s0042", host="mac")
    for hostile in ("--all", "-x", ""):
        with pytest.raises(ValueError):
            sai.ssh_kill("run-9", hostile, host="mac")
        with pytest.raises(ValueError):
            sai.ssh_inject(hostile, "s0005", "x", host="mac")


def remote_box(window, monkeypatch, wait):
    window.sai.in_terminal = lambda argv, title="": None
    monkeypatch.setattr(window.sai, "ssh_proxy_supported", lambda: True)
    monkeypatch.setattr(window.sai, "ssh_sessions", lambda host="local": [dict(REMOTE)] if host == "mac" else [dict(LIVE)])
    monkeypatch.setattr(window.sai, "host_terminal", lambda name, *args, env=None: ["ssh", "-tt", name, "sandbox-ai", *args])
    page = window.sandboxes
    opened = []
    page.ssh_box.in_terminal = lambda argv, title: opened.append((argv, title))
    page.ssh_box.hosts = lambda: ["mac"]
    page.ssh_box.refresh()
    assert wait(lambda: page.ssh_box.reading is None and len(page.ssh_box.rows) == 2, 10)
    return page.ssh_box, opened


def test_a_hosts_sessions_are_listed_with_their_host_and_watched_there(window, monkeypatch, wait):
    box, opened = remote_box(window, monkeypatch, wait)
    runs = [box.table.item(r, 0).text() for r in range(box.table.rowCount())]
    assert runs == ["web-run", "far-run (mac)"]
    box.table.selectRow(widgets.find_row(box.table, "mac:run-9:s0005"))
    assert all(box.buttons[k].isEnabled() for k in ("watch", "type", "line", "end", "replay"))
    box.watch()
    box.watch(True)
    box.replay()
    assert [argv for argv, _ in opened] == [
        ["ssh", "-tt", "mac", "sandbox-ai", "ssh-keys", "watch", "run-9", "s0005"],
        ["ssh", "-tt", "mac", "sandbox-ai", "ssh-keys", "watch", "run-9", "s0005", "--type"],
        ["ssh", "-tt", "mac", "sandbox-ai", "ssh-keys", "replay", "run-9", "s0005"]]
    assert opened[0][1] == "SSH watch s0005 (far-run (mac))"


def test_type_and_end_of_a_hosts_session_go_to_that_host(window, monkeypatch, wait):
    box, _ = remote_box(window, monkeypatch, wait)
    calls = []
    monkeypatch.setattr(window.sai, "ssh_inject", lambda run, session, text, host="local": calls.append(("inject", run, session, text, host)))
    monkeypatch.setattr(window.sai, "ssh_kill", lambda run, session, host="local": calls.append(("kill", run, session, host)))
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("uptime", True))
    monkeypatch.setattr("sandbox_ai_app.ssh_sessions_view.ask_first", lambda parent, action, *a, **k: True)
    box.table.selectRow(widgets.find_row(box.table, "mac:run-9:s0005"))
    box.type_line()
    box.end()
    assert wait(lambda: len(calls) == 2, 10)
    assert sorted(calls) == [("inject", "run-9", "s0005", "uptime\n", "mac"), ("kill", "run-9", "s0005", "mac")]


def test_a_host_that_does_not_answer_leaves_the_other_sessions_listed(window, monkeypatch, wait):
    window.sai.in_terminal = lambda argv, title="": None
    monkeypatch.setattr(window.sai, "ssh_proxy_supported", lambda: True)

    def sessions(host="local"):
        if host == "mac":
            raise ValueError("ssh: connect to host mac port 22: Connection refused")
        return [dict(LIVE)]
    monkeypatch.setattr(window.sai, "ssh_sessions", sessions)
    box = window.sandboxes.ssh_box
    box.hosts = lambda: ["mac"]
    box.refresh()
    assert wait(lambda: box.reading is None and len(box.rows) == 1, 10)
    assert box.error is None and box.table.rowCount() == 1


def test_the_sessions_page_names_the_hosts_with_running_starts(window):
    from sandbox_ai_app.backend import Instance
    page = window.sandboxes
    running = Instance("run", "mac:far-run", "far-run", state="running", host="mac")
    stopped = Instance("session", "nas:old", "old", state="stopped", host="nas")
    page.remote = {"mac": [running], "nas": [stopped]}
    assert page.ssh_box.hosts() == ["mac"]
