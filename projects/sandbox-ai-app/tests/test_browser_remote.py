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


def ended_there(remote, sandboxes):
    """The start has ended on the host: its reads list it no more - two answers of the host in a row, which confirm
    its end (browser_tabs.CONFIRM_READS: one read alone closed the tab of a session that ran on), each judged by a read
    of this machine."""
    remote.listed.write_text("[]")
    for _ in range(2):
        sandboxes.remote["web1"] = []  # (a new answer of the host each time)
        sandboxes.apply(([], []), None)


def read_once_more(sandboxes, wait):
    """The host's next answer (its long poll: the fake answers at once), judged by this machine's next read."""
    before = sandboxes.remote.get("web1")
    assert wait(lambda: sandboxes.remote.get("web1") is not before, 30)
    sandboxes.apply(([], []), None)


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


def test_a_forward_that_dropped_is_said_made_again_by_itself_a_few_times_then_by_reconnect(qapp, remote, panels, wait,
                                                                                          monkeypatch):
    """A dropped forward (the network, the host) is said with its reason, then made again BY ITSELF - a bounded number
    of tries with a growing pause (FORWARD_AGAIN_MS), as a local browser's view reconnects by itself -, and once those
    tries are used up it waits for Reconnect. Was (until check s3 of 2027-01-01): "not made again and again by itself"
    - it stayed ended until the human pressed Reconnect, while a local browser came back alone; now deliberately
    bounded, never an endless loop of ssh."""
    monkeypatch.setattr(V, "FORWARD_AGAIN_MS", (300, 300, 300))
    panel = panels(remote, remote.instance())
    assert wait(lambda: panel.client.ready, 15)
    (pid,) = remote.running()
    os.kill(pid, signal.SIGKILL)  # the network or the host went away: ssh ends
    assert wait(lambda: "made again by itself" in panel.status.text(), 15), panel.status.text()
    text = panel.status.text()
    # (check s3, 2027-01-01: ssh killed says nothing - "…display ended Reconnect makes it again." was one sentence)
    assert "web1" in text and "display ended. " in text and "(try 1 of 3)" in text, text
    assert wait(lambda: len(remote.calls()) == 2 and panel.link_state == V.LINK_OK and not panel.client.dead, 15), \
        panel.status.text()
    assert remote.calls()[1] == remote.calls()[0], "the same forward again"
    assert len(remote.running()) == 1, "one forward again, not two"
    # dropped again while the host cannot be reached: each try fails, three of them, then it waits for Reconnect
    monkeypatch.setenv("FAKE_SSH_FAIL", "ssh: connect to host 192.0.2.10 port 2222: Connection refused")
    (pid,) = remote.running()
    os.kill(pid, signal.SIGKILL)
    assert wait(lambda: len(remote.calls()) == 5 and panel.status.text().endswith("Reconnect makes it again."), 20), \
        (len(remote.calls()), panel.status.text())
    assert "Connection refused" in panel.status.text() and panel.link_state == V.LINK_LOST, panel.status.text()
    wait(lambda: False, 1.5)
    assert len(remote.calls()) == 5, "its tries used up: no more by itself"
    monkeypatch.delenv("FAKE_SSH_FAIL")
    panel.reconnect()
    assert wait(lambda: panel.client.ready and "Connected" in panel.status.text(), 15), panel.status.text()
    assert len(remote.calls()) == 6 and len(remote.running()) == 1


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
    ended_there(remote, sandboxes)  # its host's reads: the start there has ended
    assert tabs.tabText(tabs.indexOf(panel)) == "Browser: web (ended)"
    assert "ended" in panel.status.text(), panel.status.text()
    assert wait(lambda: tabs.indexOf(panel) < 0, 10), "its start ended there: its tab goes, as a local one's does"


def test_a_hosts_browser_opened_while_its_start_was_listed_by_its_run_stays_once_its_session_is_listed(  # noqa: F811
        remote, window, wait):
    """Check s3 of 2027-01-01 (the app here, the session on a host): a start the host lists by its run first (list
    --json: "id" its run, a moment before its session's row carries it) and by its session a read later has another
    key (host:H:RUN, then host:H:ID). A local browser tab finds its start again by its display (same_start); one of
    another host did not - its panel's socket is its forward's, never the host's path - and it was taken for ended:
    "(ended)", closed 3 s later, while its browser ran on. Found again by the host's socket its forward carries."""
    sandboxes = window.sandboxes
    session = remote.instance()
    record = {**session.record, "kind": "run"}
    by_run = backend.Instance("run", backend.remote_key("web1", "claude-5e55a0b1"), "web", state="running",
                              host="web1", ident="claude-5e55a0b1", record=record)
    remote.list_it(by_run)
    sandboxes.refresh_remote(["web1"])
    assert wait(lambda: by_run.key in sandboxes.instances, 30), list(sandboxes.instances)
    panel = sandboxes.open_browser(sandboxes.instances[by_run.key])
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    remote.list_it(session)  # the next read of the host: its session's row
    sandboxes.refresh_remote(["web1"])
    assert wait(lambda: session.key in sandboxes.instances and by_run.key not in sandboxes.instances, 30)
    tabs = window.terminals.tabs
    for _ in range(2):
        sandboxes.apply(([], []), None)  # this machine's reads judge the tabs (BrowserTabs.sync)
        wait(lambda: False, 1.2)
        assert panel.ended_at is None and tabs.indexOf(panel) >= 0, panel.status.text()
    assert tabs.tabText(tabs.indexOf(panel)) == "Browser: web" and panel.instance_key == session.key
    assert panel.client.ready and len(remote.calls()) == 1, "the same forward carries it on"
    assert BF._forwards.get(session.key) is panel.forward and by_run.key not in BF._forwards
    assert sandboxes.open_browser(sandboxes.instances[session.key]) is panel and len(remote.calls()) == 1
    remote.list_it(backend.Instance("session", backend.remote_key("web1", "other"), "other", state="running",
                                    host="web1", ident="other", record={"name": "other", "kind": "session",
                                                                        "state": "running", "browser": None}))
    sandboxes.refresh_remote(["web1"])
    assert wait(lambda: session.key not in sandboxes.instances, 30)
    sandboxes.apply(([], []), None)
    read_once_more(sandboxes, wait)  # (its end confirmed by the host's next read: CONFIRM_READS)
    assert tabs.tabText(tabs.indexOf(panel)) == "Browser: web (ended)", "its start ended there: it goes, said"


def test_a_forward_ended_as_the_app_quits_logs_no_error_when_its_process_object_goes_first(qapp, remote, panels,
                                                                                           wait, monkeypatch):
    """Check s3 of 2027-01-01: the app quit with two browser tabs of a host open - "QProcess: Destroyed while process
    ("ssh") is still running" and an ERROR in app.log for each forward: its ssh killed, the event loop over before its
    finish was seen, the QProcess went with the app and its finish (sent as it went) asked the object being deleted
    to deleteLater() - "Internal C++ object (PySide6.QtCore.QProcess) already deleted"."""
    import shiboken6
    panel = panels(remote, remote.instance())
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    raised = []
    monkeypatch.setattr(sys, "excepthook", lambda *exc: raised.append(exc))
    BF.stop_all()  # (the app's aboutToQuit)
    dying = list(BF._dying)
    assert dying, "its ssh was killed, its finish not seen yet"
    for process in dying:
        shiboken6.delete(process)  # (the app's objects go: no event loop any more)
    assert raised == [], [str(exc[1]) for exc in raised]
    assert wait(lambda: remote.running() == [], 10)


def test_a_hosts_browser_tabs_come_back_at_the_next_start_once_that_host_answers(remote, window, wait,  # noqa: F811
                                                                                 logged):
    """Check s3 of 2027-01-01 (the app here, the sessions on a host): the app quit with two browser tabs of a host's
    sessions open; at its next start neither came back, and app.log said "not reopened: s3-chrome (It does not run.)"
    while both ran on: the tabs kept were judged by this machine's first read alone, which lists no start of another
    host - and the list kept was written anew without them, so they were lost for good. Now each is judged by its own
    host's read: reopened once that host has answered (kept while it has not), left out when it lists it no more."""
    from sandbox_ai_app import browser_tabs
    sandboxes, terminals = window.sandboxes, window.terminals
    running = remote.instance()
    store = terminals.store
    kept = [{"key": running.key, "name": "web"}, {"key": backend.remote_key("web1", "gone"), "name": "gone"},
            {"key": backend.remote_key("far", "away"), "name": "away"}]
    store.set(browser_tabs.SAVED, kept)
    terminals.browsers.restored = False  # (the app's next start)
    sandboxes.remote.pop("web1", None)  # (no host has answered yet)
    sandboxes.apply(([], []), None)  # this machine's first read
    assert [terminals.tabs.tabText(i) for i in range(terminals.tabs.count())] == []
    assert store.get(browser_tabs.SAVED) == kept, "kept while their hosts have not answered"
    sandboxes.refresh_remote(["web1"])
    assert wait(lambda: running.key in sandboxes.instances, 30)
    sandboxes.apply(([], []), None)
    tabs = [terminals.tabs.tabText(i) for i in range(terminals.tabs.count())]
    assert tabs == ["Browser: web"], tabs
    panel = terminals.tabs.widget(0)
    assert panel.forward is not None and wait(lambda: panel.client.ready, 15), panel.status.text()
    said = [e["message"] for e in logged if e["where"] == "browser" and "last run" in e["message"]]
    assert any("reopened web" in line and "not reopened: gone (It does not run.)" in line for line in said), said
    assert store.get(browser_tabs.SAVED) == [{"key": running.key, "name": "web", "host": "web1"}, kept[2]], \
        "the one of the host that has not answered is kept for later"


def test_a_browser_tab_stays_while_its_session_is_orphaned_and_its_pod_runs_on(remote, window, wait):  # noqa: F811
    """Check s3 of 2027-01-01: the launcher (supervisor) of a session on the host was killed - `list` says
    "orphaned: its supervisor is gone, its pod still runs", its browser's container ran on (Up 41 minutes), its
    terminal tab stayed (ui_shell.ACTIVE_TAB_STATES) - and its browser tab closed 3 s later: "its start ended". An
    orphaned start keeps its browser's tab as it keeps its terminal's; it goes once the start is stopped."""
    sandboxes = window.sandboxes
    instance = remote.instance()
    assert wait(lambda: instance.key in sandboxes.instances, 30)
    panel = sandboxes.open_browser(sandboxes.instances[instance.key])
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    remote.list_it(remote.instance(state="orphaned"))
    sandboxes.refresh_remote(["web1"])
    assert wait(lambda: sandboxes.instances[instance.key].state == "orphaned", 30)
    tabs = window.terminals.tabs
    for _ in range(2):
        sandboxes.apply(([], []), None)
        wait(lambda: False, 1.2)
        assert panel.ended_at is None and tabs.indexOf(panel) >= 0, panel.status.text()
    assert panel.client.ready and tabs.tabText(tabs.indexOf(panel)) == "Browser: web"
    remote.list_it(remote.instance(state="stopped"))
    sandboxes.refresh_remote(["web1"])
    assert wait(lambda: sandboxes.instances.get(instance.key) is None or
                sandboxes.instances[instance.key].state == "stopped", 30)
    sandboxes.apply(([], []), None)
    read_once_more(sandboxes, wait)  # (its end confirmed by the host's next read: CONFIRM_READS)
    assert tabs.tabText(tabs.indexOf(panel)) == "Browser: web (ended)"
def test_a_dropped_forward_says_its_reason_and_the_way_on_as_two_sentences(qapp):
    # (live check 2027-01-01: the forward's ssh killed said "... the browser's display ended Reconnect makes it again."
    # - ssh said nothing on its way out, and its reason ran into the next sentence)
    forward = BF.Forward(None, "mac", "/home/alice/run/vnc.sock")
    forward.state = "dropped"
    for line, ends in (("", "display ended. Reconnect makes it again."),
                       ("client_loop: send disconnect: Broken pipe", "Broken pipe. Reconnect makes it again."),
                       ("Connection to mac closed.", "mac closed. Reconnect makes it again.")):
        forward.why = forward.reason(line)
        kind, text = forward.check()
        assert kind == "lost" and text.endswith(ends), text
    forward.state = "failed"
    forward.why = forward.reason("")
    assert forward.check()[1].endswith("could not be made. Reconnect makes it again."), forward.check()[1]


def test_a_hosts_browser_tab_comes_back_at_the_apps_next_start_once_its_host_has_answered(remote, window, wait,  # noqa: F811
                                                                                          logged):
    """Live check 2027-01-01 (app on Linux, the session on a Mac host): the app quit and started again while the
    session ran on - its terminal tab came back, its browser tab did not, and app.log said "not reopened: s2-chromium
    (It does not run.)". The tabs kept were judged by this machine's first read alone, which lists this machine's starts
    only; the entry was dropped for good. A host's browser tab is judged by its host's read: kept while that host has
    not answered yet, reopened once it lists the start running, left out (and said why) once it does not."""
    from sandbox_ai_app import browser_tabs
    instance = remote.instance()
    sandboxes = window.sandboxes
    assert wait(lambda: instance.key in sandboxes.instances, 30), "the app has read the host's starts"
    terminals = window.terminals
    store, browsers = terminals.store, terminals.browsers
    gone = backend.remote_key("web1", "gone")
    kept = [{"key": instance.key, "name": "web", "host": "web1"}, {"key": gone, "name": "gone", "host": "web1"}]
    store.set(browser_tabs.SAVED, kept)
    browsers.restored = False  # (the app's next start)
    sandboxes.remote_problems["web1"] = "not answered yet"  # its host's read is not there yet: nothing known of it
    sandboxes.apply(([], []), None)  # this machine's first read
    assert not browsers.panels(), "nothing known of it yet: not opened"
    assert store.get(browser_tabs.SAVED) == kept, "kept until its host has answered, not dropped"
    del sandboxes.remote_problems["web1"]  # the host answers: its start runs there
    sandboxes.remote["web1"] = [sandboxes.instances[instance.key]]
    sandboxes.apply(([], []), None)
    panel = browsers.find(instance.key)
    assert panel is not None and panel.forward is not None, [terminals.tabs.tabText(i) for i in
                                                              range(terminals.tabs.count())]
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    said = [e["message"] for e in logged if e["where"] == "browser"]
    assert any("reopened web" in line and "not reopened: gone (It does not run.)" in line for line in said), said
    assert store.get(browser_tabs.SAVED) == [kept[0]], "the one that runs is kept, the ended one is not"
    sandboxes.apply(([], []), None)  # later reads of this machine: it stays
    assert browsers.find(instance.key) is panel and panel.ended_at is None


def test_a_hosts_browser_whose_session_ended_keeps_saying_so_until_its_tab_closes(remote, window, wait,  # noqa: F811
                                                                                   monkeypatch):
    """Live check 2027-01-01 (session on a Mac host stopped from Sessions): its tab said "(ended)", but the line in it
    read "QLocalSocket: Remote closed" - the view's next try to reach the display (it had dropped a moment before)
    failed after the end was said and put the socket's words over it. Once its start ended the view tries no more and
    what it says stays: its session ended."""
    from sandbox_ai_app import browser_tabs
    monkeypatch.setattr(browser_tabs, "AUTO_CLOSE_MS", 4000)  # (long enough to see a try after the end)
    instance = remote.instance()
    sandboxes = window.sandboxes
    assert wait(lambda: instance.key in sandboxes.instances, 30), "the app has read the host's starts"
    panel = sandboxes.open_browser(sandboxes.instances[instance.key])
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    remote.display.drop()  # the session is stopped there: its browser's display goes first
    assert wait(lambda: "connecting again" in panel.status.text(), 10), panel.status.text()
    ended_there(remote, sandboxes)  # ... then the host's reads have the start no more
    tabs = window.terminals.tabs
    assert tabs.tabText(tabs.indexOf(panel)) == "Browser: web (ended)"
    ended = panel.status.text()
    assert "session ended" in ended, ended
    wait(lambda: False, 2.5)  # (past the next try: RETRY_MS)
    assert panel.status.text() == ended and panel.link_state == V.LINK_LOST, panel.status.text()
    assert not panel.timer.isActive(), "no more tries after its start ended"
    assert wait(lambda: tabs.indexOf(panel) < 0, 10), "its tab goes by itself"


def test_a_forward_ended_as_the_app_quits_leaves_no_error_behind(qapp, tmp_path, monkeypatch):
    """Live check 2027-01-01: each quit of the app with a host's browser open wrote an ERROR to app.log - "Internal C++
    object (PySide6.QtCore.QProcess) already deleted" at browser_forward.py's reaper: the forward's ssh, killed by
    stop_all, was still running when the app's end destroyed its QProcess, whose last finished signal then reached the
    reaper with the object gone. Reaped once, quietly, whenever its finish comes."""
    import shiboken6

    class Sai:
        def forward_folder(self):
            folder = tmp_path / "fwd" / "f1"
            folder.mkdir(parents=True)
            return folder, folder / "v.sock"

        def forward_argv(self, host, local, remote):
            return [sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                    "time.sleep(30)"]
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *exc: errors.append(exc))
    forward = BF.Forward(Sai(), "mac", "/home/alice/run/vnc.sock", key="k1")
    assert forward.start()
    process = forward.process
    assert process.waitForStarted(5000)
    forward.stop()  # (stop_all as the app quits: killed, kept until its finish is seen)
    assert process in BF._dying
    shiboken6.delete(process)  # the app's end destroys it while its ssh is still being reaped
    qapp.processEvents()
    assert not errors, [str(exc[1]) for exc in errors]
    assert process not in BF._dying
def test_a_hosts_browser_tab_open_when_the_app_ended_comes_back_once_its_host_answers(remote, window, wait):  # noqa: F811
    """Live on the Mac 2027-01-01: the browser tab of a session on another host, open when the app ended, never came
    back at the app's next start, while that session and its browser ran on ("not reopened: ... (It does not run.)"):
    the tabs kept were judged by this machine's first read alone, which lists this machine's starts only. A tab of a
    host's start waits for that host's read: reopened when it lists the start running with its browser, left out (and
    said) when it lists it no more - kept meanwhile, also while the host does not answer."""
    from sandbox_ai_app import browser_tabs
    instance = remote.instance()
    tabs = window.terminals.browsers
    store = window.terminals.store
    sandboxes = window.sandboxes
    tabs.restored = False
    store.set(browser_tabs.SAVED, [{"key": instance.key, "name": "web"}])
    sandboxes.remote_problems["web1"] = "No route to host"  # its host has not answered yet
    sandboxes.remote.pop("web1", None)
    sandboxes.apply(([], []), None)  # this machine's first read: nothing of it runs here
    assert tabs.find(instance.key) is None
    assert store.get(browser_tabs.SAVED) == [{"key": instance.key, "name": "web"}], "kept while its host is not read"
    del sandboxes.remote_problems["web1"]
    assert wait(lambda: instance.key in sandboxes.instances, 30), "the app has read the host's starts"
    assert wait(lambda: (sandboxes.apply(([], []), None), tabs.find(instance.key))[1] is not None, 15), \
        "reopened once its host lists it running"
    panel = tabs.find(instance.key)
    assert panel.forward is not None and wait(lambda: panel.client.ready, 15), panel.status.text()
    # a kept tab of a start its host lists no more: left out, not kept
    panel_key = instance.key
    tabs.close(panel)
    tabs.restored = False
    store.set(browser_tabs.SAVED, [{"key": "host:web1:gone", "name": "gone"}])
    sandboxes.apply(([], []), None)
    assert tabs.find("host:web1:gone") is None and panel_key != "host:web1:gone"
    assert store.get(browser_tabs.SAVED) == []
def test_a_hosts_browser_tab_comes_back_after_an_app_restart_check_s4(remote, window,  # noqa: F811
                                                                                          wait):
    """Live (2027-01-01, the app on Linux, the session on a Mac host): the app quit with the browser tabs of two
    sessions on the host open, and started again - "browser tabs of the app's last run: reopened none; not reopened:
    bs4r (It does not run.); bs4s (It does not run.)", while both ran. The first read of this machine judged them
    (only this machine's starts are in it) and dropped them from what is kept. Now each is judged by its own host's
    read: kept until that host has answered, then reopened while it runs there; one its host no longer runs is left
    out, said."""
    from sandbox_ai_app import browser_tabs
    instance = remote.instance()
    sandboxes, terminals = window.sandboxes, window.terminals
    assert wait(lambda: instance.key in sandboxes.instances, 30), "the app has read the host's starts"
    store = terminals.store
    saved = [{"key": instance.key, "name": "web"}, {"key": backend.remote_key("web1", "gone"), "name": "gone"}]
    # the app's next start: nothing of the host is read yet, this machine's first read comes first
    sandboxes.remote.pop("web1", None)
    store.set(browser_tabs.SAVED, saved)
    browsers = terminals.browsers
    browsers.restored = False
    sandboxes.apply(([], []), None)
    assert browsers.panels() == [] and store.get(browser_tabs.SAVED) == saved, "kept until its host answers"
    sandboxes.remote_problems["web1"] = "No route to host"  # its host does not answer (yet): still kept
    sandboxes.apply(([], []), None)
    assert browsers.panels() == [] and store.get(browser_tabs.SAVED) == saved
    del sandboxes.remote_problems["web1"]
    sandboxes.remote["web1"] = [instance]  # its host's read: it runs there
    sandboxes.apply(([], []), None)
    tabs = terminals.tabs
    assert [tabs.tabText(i) for i in range(tabs.count())] == ["Browser: web"]
    (panel,) = browsers.panels()
    assert panel.forward is not None and wait(lambda: panel.client.ready, 15), panel.status.text()
    assert store.get(browser_tabs.SAVED) == [{"key": instance.key, "name": "web", "host": "web1"}], "the one it runs no more is left out"
    sandboxes.apply(([], []), None)  # later reads: it stays, opened once
    assert browsers.panels() == [panel]


def test_a_hosts_browser_that_ended_and_came_back_there_is_said_in_its_tab(remote, window, wait):  # noqa: F811
    """Check 5 (2027-01-01, the user's setup: the app here, the session on a host): a browser on another host that
    ended (its window closed, a crash) was started again there by its runtime and the tab never said it - the view
    looked for its display's state beside a local socket only. The host's listing names it now (list --json browser
    "display"); each of this machine's reads says a new end in the tab, once; one from before the tab opened is not
    news. A browser its runtime does not start again any more is said with Start it again."""
    instance = remote.instance()
    instance.record["browser"]["display"] = {"ended": {"why": "its window was closed", "count": 1}, "gone": None}
    remote.list_it(instance)
    assert wait(lambda: instance.key in window.sandboxes.instances, 30), "the app has read the host's starts"
    sandboxes = window.sandboxes
    panel = sandboxes.open_browser(sandboxes.instances[instance.key])
    assert wait(lambda: panel.client.ready, 15), panel.status.text()
    sandboxes.apply(([], []), None)
    assert "ended" not in panel.status.text(), "an end from before the tab opened is not news"

    def listed(display):
        again = remote.instance()
        again.record["browser"]["display"] = display
        sandboxes.remote["web1"] = [again]
        sandboxes.apply(([], []), None)
    listed({"ended": {"why": "signal SIGSEGV", "count": 2}, "gone": None})
    assert panel.status.text() == "Its browser ended (signal SIGSEGV); it starts again.", panel.status.text()
    listed({"ended": {"why": "it ended", "count": 21}, "gone": "it ended 21 times within 10 minutes"})
    assert panel.gone and panel.status.text().startswith("Its browser does not run: it ended 21 times"), \
        panel.status.text()
    assert panel.again.text() == "Start it again"
