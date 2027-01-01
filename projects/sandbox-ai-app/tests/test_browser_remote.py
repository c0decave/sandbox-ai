"""The browser of a start on ANOTHER host (sandbox-ai hosts), shown through an SSH forward of its display's Unix socket
(browser_forward.py): "Show its browser" of a session that runs on a host with --browser used to say "only a browser of
this machine is shown here" (the user, 2026-12-13). A fake ssh on PATH records its argv and does what `ssh -N -L
LOCAL:REMOTE` does - it binds LOCAL and bridges every connection to the socket REMOTE (here a fake x11vnc of this
machine) -; the panel, the tab and the window are the real ones."""
import contextlib
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import sys
import tempfile
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, browser_forward as BF, vnc_view as V  # noqa: E402

HOME = os.environ.get("SANDBOX_AI_HOME")
pytestmark = pytest.mark.skipif(not HOME and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

from test_live_regressions_browser import FakeDisplay, env, logged, no_windows_left  # noqa: E402,F401
from test_ui import window  # noqa: E402,F401
from conftest import wait_until  # noqa: E402

FAKE_SSH = """#!{python}
import json, os, signal, socket, sys, threading
args = sys.argv[1:]
if "-L" not in args:  # a command of the app to the host (its list of starts): answered from FAKE_SSH_LIST
    entries = json.load(open(os.environ["FAKE_SSH_LIST"]))
    watched = "--watch" in " ".join(args)
    print(json.dumps({"entries": entries, "stamp": "s1"} if watched else entries))
    sys.exit(0)
log = os.environ["FAKE_SSH_LOG"]
with open(log, "a") as stream:
    stream.write(json.dumps(args) + "\\n")
with open(os.environ["FAKE_SSH_PIDS"], "a") as stream:
    stream.write(str(os.getpid()) + "\\n")
if os.environ.get("FAKE_SSH_FAIL"):
    sys.stderr.write(os.environ["FAKE_SSH_FAIL"] + "\\n")
    sys.exit(255)
spec = args[args.index("-L") + 1]
local, remote = spec.split(":")
if os.path.exists(local):
    os.unlink(local)
server = socket.socket(socket.AF_UNIX)
server.bind(local)
server.listen(8)


def bridge(source, target):
    try:
        while True:
            data = source.recv(65536)
            if not data:
                break
            target.sendall(data)
    except OSError:
        pass
    for end in (source, target):
        try:
            end.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


while True:
    conn, _ = server.accept()
    upstream = socket.socket(socket.AF_UNIX)
    try:
        upstream.connect(remote)
    except OSError as exc:
        sys.stderr.write("channel: open failed: " + str(exc) + "\\n")
        conn.close()
        continue
    threading.Thread(target=bridge, args=(conn, upstream), daemon=True).start()
    threading.Thread(target=bridge, args=(upstream, conn), daemon=True).start()
"""


class Remote:
    """The other host: its entry in sandbox-ai hosts, the fake ssh, the browser's display there (a socket of this
    machine the fake ssh connects to), and what the fake ssh was asked."""

    def __init__(self, env, monkeypatch):
        self.dir = Path(tempfile.mkdtemp(prefix="sai-rm-"))
        self.log, self.pids = self.dir / "ssh.log", self.dir / "ssh.pids"
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        ssh = self.bin / "ssh"
        ssh.write_text(FAKE_SSH.replace("{python}", sys.executable))
        ssh.chmod(0o755)
        monkeypatch.setenv("PATH", f"{self.bin}{os.pathsep}{os.environ['PATH']}")
        monkeypatch.setenv("FAKE_SSH_LOG", str(self.log))
        monkeypatch.setenv("FAKE_SSH_PIDS", str(self.pids))
        self.listed = self.dir / "list.json"
        self.listed.write_text("[]")
        monkeypatch.setenv("FAKE_SSH_LIST", str(self.listed))
        monkeypatch.delenv("FAKE_SSH_FAIL", raising=False)
        self.socket = self.dir / "run" / "web.browser-vnc" / "vnc.sock"
        self.display = FakeDisplay(self.socket)
        sai = backend.SandboxAI()
        hosts = sai.module("hosts")
        hosts.save({"web1": hosts.check("web1", {"ssh": "me@192.0.2.10", "port": 2222})})
        self.sai = sai
        self.list_it(self.instance())

    def instance(self, control="both", vnc=True, state="running", host="web1", name="web"):
        browser = {"kind": "chromium", "control": control, "profile": "fresh",
                   "vnc": str(self.socket) if vnc is True else vnc or None}
        return backend.Instance("session", backend.remote_key(host, name), name, state=state, host=host, ident=name,
                                record={"name": name, "kind": "session", "state": state, "browser": browser})

    def list_it(self, instance):
        """The host's `sandbox-ai list --json` names this start (the app's reads of the host)."""
        self.listed.write_text(json.dumps([{**instance.record, "name": instance.name, "id": instance.ident}]))

    def calls(self):
        try:
            return [json.loads(line) for line in self.log.read_text().splitlines()]
        except OSError:
            return []

    def running(self):
        found = []
        try:
            for line in self.pids.read_text().split():
                try:
                    os.kill(int(line), 0)
                    found.append(int(line))
                except OSError:
                    pass
        except OSError:
            pass
        return found

    def close(self):
        for pid in self.running():
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        self.display.close()
        shutil.rmtree(self.dir, ignore_errors=True)


@pytest.fixture
def remote(env, monkeypatch):  # noqa: F811
    made = Remote(env, monkeypatch)
    yield made
    BF.stop_all()
    made.close()


@pytest.fixture
def panels():
    made = []

    def make(remote, instance, **kwargs):
        browser = V.browser_record(instance)
        forward = BF.of(remote.sai, instance, browser)
        made.append(V.BrowserPanel("Browser: web", browser["vnc"], browser["control"], name="web", forward=forward,
                                   **kwargs))
        return made[-1]
    yield make
    for panel in made:
        panel.shutdown()


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


# -- why it opens now ---------------------------------------------------------------------------------------------


def test_a_browser_of_another_host_is_shown_not_refused(remote):
    instance = remote.instance()
    assert V.why_not(instance) is None, "it said: only a browser of this machine is shown here (2026-12-13)"
    assert V.display_problem(instance) is None, "the host's socket is not looked for on this machine"
    assert V.why_not(remote.instance(state="stopped")) == "It does not run."
    assert "Only the agent drives" in V.why_not(remote.instance(control="agent", vnc=None))


def test_a_host_that_does_not_say_where_its_display_is_is_told_to_update(remote):
    """The host's list gave no socket for a browser a human drives: an older sandbox-ai there - said as the other
    commands say it, with the update to do."""
    text = V.why_not(remote.instance(control="both", vnc=None))
    # (round 7: the words name no button of another page any more - the update is offered with them, for that host)
    assert "web1" in text and "older version" in text and "update it" in text, text
    assert "Hosts" not in text and backend.too_old_said(text) is not None and backend.too_old_said(text)[0] == "web1"
    # the same record of this machine says what it always did
    local = backend.Instance("session", "session:web", "web", state="running", record={
        "browser": {"kind": "chromium", "control": "both", "vnc": None}})
    assert "Only the agent drives" in V.why_not(local)


def test_a_path_the_host_names_that_ssh_would_read_differently_is_not_forwarded(remote):
    for bad in ("/a:b/vnc.sock", "/a/../b/vnc.sock", "/a b/vnc.sock"):
        text = V.why_not(remote.instance(vnc=bad))
        assert text and "not forwarded" in text, (bad, text)


# -- the forward ----------------------------------------------------------------------------------------------------


def test_the_view_connects_through_a_forward_made_with_the_hosts_own_ssh_settings(qapp, remote, panels, wait):
    instance = remote.instance()
    panel = panels(remote, instance)
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    assert remote.display.connections == 1
    (argv,) = remote.calls()
    expected = remote.sai.forward_argv("web1", panel.path, str(remote.socket))[1:]
    assert argv == expected, "the app's own builder: the host's identity, port, known_hosts, no prompt"
    assert argv[argv.index("-p") + 1] == "2222" and "BatchMode=yes" in argv
    assert argv[argv.index("-L") + 1] == f"{panel.path}:{remote.socket}"
    for option in ("ExitOnForwardFailure=yes", "StreamLocalBindUnlink=yes", "ControlPath=none"):
        assert option in argv
    assert "-N" in argv and argv[-2:] == ["--", "me@192.0.2.10"]
    assert panel.path != str(remote.socket) and Path(panel.path).name == "v.sock"
    assert panel.link_state == V.LINK_OK


def test_its_socket_is_in_a_private_folder_of_this_user_that_no_sandbox_mounts(qapp, remote, panels, wait, env):  # noqa: F811
    panel = panels(remote, remote.instance())
    assert wait(lambda: panel.client.ready, 15)
    path = Path(panel.path)
    for folder in (path.parent, path.parent.parent):
        info = os.lstat(folder)
        assert stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077, folder
    assert stat.S_ISSOCK(os.lstat(path).st_mode)
    assert V.socket_problem(path) is None, "the view's own check of a display socket passes"
    assert len(os.fsencode(str(path))) <= 103, "macOS: 104 bytes"
    # under sandbox-ai's private runtime folder, nowhere a sandbox is given: not the workspaces, not the session's
    # folders, not the run's
    runtime = Path(os.environ["XDG_RUNTIME_DIR"]).resolve()
    assert path.resolve().is_relative_to(runtime) or str(path).startswith(tempfile.gettempdir())
    assert not str(path).startswith(str(env / "ws"))


def test_the_forward_ends_with_its_tab_or_window(qapp, remote, panels, wait):
    panel = panels(remote, remote.instance())
    assert wait(lambda: panel.client.ready, 15)
    pids = remote.running()
    assert len(pids) == 1
    folder = Path(panel.path).parent
    panel.shutdown()
    assert wait(lambda: not any(alive(pid) and not is_zombie(pid) for pid in pids), 10), "ssh ended"
    assert not folder.exists(), "its folder and socket removed"
    assert BF._forwards == {}, "forgotten"


def is_zombie(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z"
    except OSError:
        return False


def test_two_views_of_one_remote_browser_share_one_forward_that_ends_with_the_last(qapp, remote, panels, wait):
    """A tab and the Operator's pane of the same start: one ssh, and closing one never cuts the other."""
    instance = remote.instance()
    first, second = panels(remote, instance), panels(remote, instance)
    assert first.forward is second.forward and len(BF._forwards) == 1
    assert wait(lambda: first.client.ready and second.client.ready, 15)
    (pid,) = remote.running()
    first.shutdown()
    qapp.processEvents()
    assert alive(pid) and Path(second.path).exists() and second.client.ready, "the other view still has it"
    second.shutdown()
    assert wait(lambda: not alive(pid) or is_zombie(pid), 10) and BF._forwards == {}


def test_the_app_quitting_ends_every_forward(qapp, remote, panels, wait):
    first, second = remote.instance(), remote.instance(name="web2")
    p1, p2 = panels(remote, first), panels(remote, second)
    assert wait(lambda: p1.client.ready and p2.client.ready, 15)
    pids = remote.running()
    assert len(pids) == 2 and len(BF._forwards) == 2, "one forward per remote browser"
    BF.stop_all()
    assert wait(lambda: not any(alive(pid) and not is_zombie(pid) for pid in pids), 10)
    assert BF._forwards == {}


def test_a_forward_that_dropped_is_said_and_made_again_by_reconnect(qapp, remote, panels, wait):
    panel = panels(remote, remote.instance())
    assert wait(lambda: panel.client.ready, 15)
    (pid,) = remote.running()
    os.kill(pid, signal.SIGKILL)  # the network or the host went away: ssh ends
    assert wait(lambda: panel.link_state == V.LINK_LOST, 15), panel.status.text()
    text = panel.status.text()
    assert "web1" in text and "ended" in text and "Reconnect makes it again" in text, text
    assert len(remote.calls()) == 1, "not made again and again by itself"
    panel.reconnect()
    assert wait(lambda: panel.client.ready and "Connected" in panel.status.text(), 15), panel.status.text()
    assert len(remote.calls()) == 2 and remote.calls()[1] == remote.calls()[0], "the same forward again"
    assert remote.display.connections == 2
    assert len(remote.running()) == 1, "one forward again, not two"


def test_a_forward_that_cannot_be_made_says_why_and_is_not_tried_again_by_itself(qapp, remote, panels, wait,
                                                                                 monkeypatch):
    monkeypatch.setenv("FAKE_SSH_FAIL", "me@192.0.2.10: Permission denied (publickey).")
    panel = panels(remote, remote.instance())
    assert wait(lambda: panel.link_state == V.LINK_LOST, 15), panel.status.text()
    text = panel.status.text()
    assert "could not be made" in text and "Permission denied (publickey)" in text, text
    time.sleep(1.5)
    qapp.processEvents()
    assert len(remote.calls()) == 1, "one try, then it waits for Reconnect"
    monkeypatch.delenv("FAKE_SSH_FAIL")
    panel.reconnect()
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    assert len(remote.calls()) == 2


def test_a_browser_that_is_not_there_on_the_host_is_retried_like_a_local_one(qapp, remote, panels, wait):
    """The host's browser starts (or restarts): the forward is up, the socket there is not - the view waits, the
    forward stays, and it connects when the display is there."""
    remote.display.close()
    os.unlink(remote.socket)
    panel = panels(remote, remote.instance())
    assert wait(lambda: len(remote.running()) == 1 and Path(panel.path).exists(), 15)
    assert wait(lambda: "connecting again" in panel.status.text() or panel.link_state == V.LINK_WAIT, 15), \
        panel.status.text()
    assert not panel.client.ready and len(remote.calls()) == 1
    remote.display = FakeDisplay(remote.socket)
    assert wait(lambda: panel.client.ready, 20), panel.status.text()


def test_the_start_running_again_with_another_socket_moves_the_forward(qapp, remote, panels, wait):
    panel = panels(remote, remote.instance())
    assert wait(lambda: panel.client.ready, 15)
    moved = remote.dir / "run2" / "web.browser-vnc" / "vnc.sock"
    second = FakeDisplay(moved)
    try:
        panel.retarget(str(moved))
        assert wait(lambda: second.connections == 1 and panel.client.ready, 15), panel.status.text()
        assert remote.calls()[-1][remote.calls()[-1].index("-L") + 1].endswith(f":{moved}")
        assert len(remote.running()) == 1, "the old forward ended"
        panel.retarget(str(moved))  # (the Sessions page's every read says the same path)
        qapp.processEvents()
        assert len(remote.calls()) == 2
    finally:
        second.close()


def test_display_size_says_it_is_not_from_here_and_new_identity_asks_tor_there(qapp, remote, panels, wait,
                                                                                 monkeypatch):
    """(user, 2026-12-23: "immer direkt aus der App eine Lösung") a new identity for a browser on another host: `tor
    new-identity START` there (SandboxAI.tor_new_identity), its answer said - no command to run there by hand."""
    panel = panels(remote, remote.instance())
    assert wait(lambda: panel.client.ready, 15)
    # (audit r4 P21: its display's size is asked on its host - `browser size START WxH` there; tests/test_r4_low.py)
    able, why = panel.resizable()
    assert able and why is None
    sized = []
    monkeypatch.setattr(remote.sai, "host_run", lambda host, *args, timeout=120, **kw:
                        sized.append((host, args)) or (0, "{}", ""))
    panel.choose_size((1600, 1000))
    assert wait(lambda: sized == [(panel.forward.host, ("browser", "size", "web", "1600x1000", "--json"))], 15), sized
    asked = []
    monkeypatch.setattr(remote.sai, "tor_new_identity", lambda host, start: asked.append((host, start)) or
                        {"ok": True, "wait": 0, "message": "new circuits (fake)"})
    assert panel.new_identity() is True
    assert wait(lambda: "new circuits (fake)" in panel.status.text(), 15), panel.status.text()
    assert asked == [(panel.forward.host, "web")]


# -- the local case stays as it was ---------------------------------------------------------------------------------


def test_a_local_start_uses_its_own_socket_and_no_forward(qapp, remote, wait, tmp_path):
    folder = Path(tempfile.mkdtemp(prefix="sai-lc-")) / "run.browser-vnc"
    display = FakeDisplay(folder / "vnc.sock")
    try:
        local = backend.Instance("session", "session:web", "web", state="running", record={
            "browser": {"kind": "chromium", "control": "both", "vnc": str(folder / "vnc.sock")}})
        assert V.why_not(local) is None and V.display_problem(local) is None
        assert BF.of(remote.sai, local) is None
        panel = V.BrowserPanel("Browser: web", str(folder / "vnc.sock"), "both", name="web")
        try:
            assert panel.forward is None and panel.path == str(folder / "vnc.sock")
            assert wait(lambda: panel.client.ready, 10)
            assert remote.calls() == [], "ssh was never run"
            assert panel.resizable()[1] is None or "another host" not in (panel.resizable()[1] or "")
        finally:
            panel.shutdown()
        # a socket of this machine that is refused is still refused (the folder open to others)
        folder.chmod(0o755)
        assert V.display_problem(local) == "its folder is not yours alone"
    finally:
        display.close()
        shutil.rmtree(folder.parent, ignore_errors=True)


# -- in the app: the tab, the window, the reasons ------------------------------------------------------------------


def test_the_browser_of_a_session_on_a_host_opens_as_a_tab_and_closes_with_it(remote, window, wait):  # noqa: F811
    instance = remote.instance()
    assert wait(lambda: instance.key in window.sandboxes.instances, 30), "the app has read the host's starts"
    instance = window.sandboxes.instances[instance.key]
    sandboxes = window.sandboxes
    assert sandboxes.browser_why(instance) is None, sandboxes.browser_why(instance)
    panel = sandboxes.open_browser(instance)
    assert isinstance(panel, V.BrowserPanel) and panel.forward is not None
    assert wait(lambda: "Connected" in panel.status.text(), 15), panel.status.text()
    tabs = window.terminals.tabs
    assert tabs.tabText(tabs.indexOf(panel)) == "Browser: web"
    assert remote.display.connections == 1 and len(remote.calls()) == 1
    sandboxes.open_browser(instance)  # asked again: its tab is shown, no second forward
    assert len(remote.calls()) == 1 and remote.display.connections == 1
    # the tab's menu has Reconnect, which makes a forward that dropped again
    (pid,) = remote.running()
    os.kill(pid, signal.SIGKILL)
    assert wait(lambda: panel.link_state == V.LINK_LOST, 15)
    actions = {entry[0]: entry for entry in window.terminals.tab_actions(tabs.indexOf(panel)) if entry}
    actions["Reconnect"][3]()
    assert wait(lambda: panel.client.ready and len(remote.running()) == 1, 15), panel.status.text()
    folder = Path(panel.path).parent
    pids = remote.running()
    actions["Close tab"][3]()
    assert wait(lambda: not any(alive(p) and not is_zombie(p) for p in pids), 10) and not folder.exists()


def test_the_browser_in_a_window_of_its_own_uses_the_forward_too(qapp, remote, wait):
    instance = remote.instance()
    window_ = V.open_browser(instance, sai=remote.sai)
    assert window_ is not None
    try:
        assert window_.forward is not None
        assert wait(lambda: window_.client.ready, 15), window_.status.text()
        assert V.open_browser(instance, sai=remote.sai) is window_, "one window per remote browser"
        pids = remote.running()
        window_.close()
        assert wait(lambda: not any(alive(p) and not is_zombie(p) for p in pids), 10)
    finally:
        with contextlib.suppress(RuntimeError):
            window_.close()
    # without the app's SandboxAI (nothing makes the forward) it says so, as it always did
    assert V.open_browser(instance) is None


def test_stale_forward_folders_of_an_app_that_did_not_end_are_cleared(qapp, remote, env):  # noqa: F811
    base = Path(tempfile.mkdtemp(prefix="sai-sw-"))
    try:
        dead = base / "aaaaaaaa"
        dead.mkdir()
        (dead / "v.sock").write_text("")
        (dead / "pid").write_text("999999 999998\n")  # neither runs
        empty = base / "bbbbbbbb"
        empty.mkdir()
        other_app = base / "cccccccc"  # an app that runs (this test's parent) owns it
        other_app.mkdir()
        (other_app / "pid").write_text(f"999999 {os.getppid()}\n")
        mine = base / "dddddddd"
        mine.mkdir()
        BF.sweep(base, keep=mine)
        assert not dead.exists() and not empty.exists()
        assert other_app.exists() and mine.exists()
    finally:
        shutil.rmtree(base, ignore_errors=True)



def test_a_hosts_browser_tab_stays_through_this_machines_reads_and_goes_with_its_start_there(remote, window,  # noqa: F811
                                                                                             wait):
    """The user's report (0.2.85, 2026-12-21, again 2027-01-01): the browser's window was there briefly and closed, no
    error anywhere. A browser of a session on another host closed 3 s after this machine's next read (every few
    seconds): that read lists this machine's starts only, and the host's start was not among them - taken for ended,
    "(ended)" for a moment, then gone, only app.log said it. Its host's own read judges it: it stays while the host
    lists it running (and while the host does not answer), and goes - said - once the host's read has it no more."""
    instance = remote.instance()
    assert wait(lambda: instance.key in window.sandboxes.instances, 30), "the app has read the host's starts"
    sandboxes = window.sandboxes
    instance = sandboxes.instances[instance.key]
    panel = sandboxes.open_browser(instance)
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    tabs = window.terminals.tabs
    for _ in range(3):  # this machine's reads: nothing of it runs here
        sandboxes.apply(([], []), None)
        wait(lambda: False, 1.2)
        assert panel.ended_at is None and tabs.indexOf(panel) >= 0, tabs.tabText(tabs.indexOf(panel))
        assert tabs.tabText(tabs.indexOf(panel)) == "Browser: web"
    sandboxes.remote_problems["web1"] = "No route to host"  # the host does not answer: nothing is known of it
    sandboxes.apply(([], []), None)
    wait(lambda: False, 1.2)
    assert panel.ended_at is None and tabs.indexOf(panel) >= 0
    del sandboxes.remote_problems["web1"]
    sandboxes.remote["web1"] = []  # its host's read: the start there has ended
    sandboxes.apply(([], []), None)
    assert tabs.tabText(tabs.indexOf(panel)) == "Browser: web (ended)"
    assert "ended" in panel.status.text(), panel.status.text()
    assert wait(lambda: tabs.indexOf(panel) < 0, 10), "its start ended there: its tab goes, as a local one's does"
