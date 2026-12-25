"""Security review of Tor Browser at run time and the browser's resize path (0.2.50, review 4 of 2026-11-28: revtb).

Each finding of docs/reviews/release-2026-11-28/review-4-torbrowser.md has its test here: a fixed one as a regression
test, a reported one as xfail(strict=True) with "revtb N" in its reason - it fails while the finding stands and must
be turned into a plain test by its fix."""
import contextlib
import ctypes
import ctypes.util
import errno
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import sys
import tempfile
import threading
import time
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("launcher_for_revtb_tests", "sandbox/agent_sandbox.py")
b = load("browser_for_revtb_tests", "sandbox/browser.py")
vpn = load("vpn_for_revtb_tests", "sandbox/vpn.py")
rt = load("runtime_for_revtb_tests", "sandbox/runtime.py")
b._launcher = s
TOR = {"type": "tor", "name": "anon", "tor": {}}


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(s, "load_browser_module", lambda: b)
    monkeypatch.setattr(s, "on_machine", lambda a: False)
    return tmp_path


def tor_start(agent="claude", *options):
    a = s.parse_args([agent, *options])
    a.vpn_profile, a.vpn, a.run_id, a.services = dict(TOR), "anon", "claude-1234abcd", []
    return a


# -- revtb 1: the browser's X display is the agent's to take (an abstract socket in the shared network namespace) ------

def x_client():
    """libX11 as Firefox, Tor Browser, Chromium and x11vnc use it, or None where it is not installed."""
    name = ctypes.util.find_library("X11")
    if not name or not sys.platform.startswith("linux"):
        return None
    library = ctypes.CDLL(name)
    library.XOpenDisplay.restype = ctypes.c_void_p
    library.XOpenDisplay.argtypes = [ctypes.c_char_p]
    return library


def listening(sock, name, hits):
    sock.listen(4)

    def accept():
        with contextlib.suppress(OSError):
            connection, _ = sock.accept()
            hits.append(name)
            connection.close()
    thread = threading.Thread(target=accept, daemon=True)
    thread.start()
    return thread


def test_an_x_client_takes_an_abstract_socket_of_its_displays_name_before_the_servers_own_socket():
    """The browser's Xvfb listens only on its file socket /tmp/.X11-unix/X42 in its own container (-nolisten local: no
    abstract socket, so that the agent cannot connect to it through the pod's shared network namespace). But abstract
    Unix socket names belong to the NETWORK namespace, which the agent shares: the agent may bind
    "@/tmp/.X11-unix/X42" itself, and libxcb (Debian bookworm's 1.15, the browser images') tries that abstract name
    FIRST for DISPLAY=:42 and uses the file socket only when nobody listens there. Every X client of the browser's
    container - the browser itself, again at each of its restarts (a closed window, New identity, a URL handed over),
    and x11vnc - then talks to the agent's X server: the agent sees what the human sees and types, and types itself.
    Proven here with this machine's libX11, a stand-in for the server's file socket and one for the agent's."""
    library = x_client()
    if library is None:
        pytest.skip("no libX11 here")
    number = 600 + os.getpid() % 300
    folder = Path("/tmp/.X11-unix")
    path = folder / f"X{number}"
    try:
        folder.mkdir(mode=0o1777, exist_ok=True)
        real = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        real.bind(str(path))
    except OSError as exc:
        pytest.skip(f"no X socket folder to use here ({exc})")
    hits = []
    squatter = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        listening(real, "the server's file socket", hits)
        squatter.bind(f"\0{path}")  # what any process of the pod can do: no privilege, no file of the browser's
        listening(squatter, "the squatter's abstract socket", hits)
        library.XOpenDisplay(f":{number}".encode())  # (fails: neither stand-in answers the X protocol)
        deadline = time.monotonic() + 5
        while not hits and time.monotonic() < deadline:
            time.sleep(0.05)
        assert hits == ["the squatter's abstract socket"]
    finally:
        squatter.close()
        real.close()
        path.unlink()


class FakeProcess:
    pid = None

    def poll(self):
        return None

    def terminate(self):
        pass

    def kill(self):
        pass

    def wait(self, timeout=None):
        return 0


@pytest.fixture
def display(monkeypatch):
    """A private display's number no one uses, Xvfb as a stand-in (its file socket listening, in a short folder of
    its own: the container's /tmp/.X11-unix), its guards in a table of the test's - and every guard closed after."""
    if not sys.platform.startswith("linux"):
        pytest.skip("abstract Unix sockets are Linux's")
    folder = Path(tempfile.mkdtemp(prefix="revtb-x-", dir="/tmp"))
    number = 300 + (os.getpid() + len(str(folder))) % 299
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(folder / f"X{number}"))
    server.listen(8)
    started, guards = [], {}
    monkeypatch.setattr(rt, "DISPLAY_GUARDS", guards)
    monkeypatch.setattr(rt.subprocess, "Popen", lambda argv, **kwargs: started.append(argv) or FakeProcess())
    monkeypatch.setattr(rt, "x_socket", lambda name: folder / f"X{name[1:]}")
    yield types.SimpleNamespace(name=f":{number}", number=number, folder=folder, started=started, guards=guards,
                                cfg={"display": f":{number}", "screen": "1280x800x24", "vnc": False, "private": True})
    for guard in guards.values():
        guard.close()
    server.close()
    shutil.rmtree(folder, ignore_errors=True)


def test_the_private_display_holds_its_abstract_name_from_before_xvfb_starts(display):
    """revtb 1 (fixed): the runtime binds the display's abstract name before Xvfb starts and keeps it, bound and never
    listening: whoever connects there is refused (an X client goes on to the file socket), no one else can bind it."""
    assert len(rt.start_gui(display.cfg)) == 1 and "local" in display.started[0]
    name = rt.abstract_x_name(display.name)
    assert name == f"\0/tmp/.X11-unix/X{display.number}" and display.name in display.guards
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as agent:
        with pytest.raises(ConnectionRefusedError):
            agent.connect(name)
        with pytest.raises(OSError) as taken:
            agent.bind(name)
        assert taken.value.errno == errno.EADDRINUSE
    assert rt.prove_display(display.name) is True
    assert len(rt.start_gui(display.cfg)) == 1, "started again (Xvfb ended): the same guard, held all along"
    assert list(display.guards) == [display.name]


def test_the_private_display_is_not_started_while_another_process_holds_its_name(display):
    """The agent bound the name first (it runs before a browser started while the run goes on): nothing of the display
    starts, and why is said."""
    squatter = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    squatter.bind(rt.abstract_x_name(display.name))
    squatter.listen(1)
    try:
        with pytest.raises(rt.DisplayTaken, match="holds the name of this display's X socket") as refused:
            rt.start_gui(display.cfg)
        assert refused.value.taken is True and f"@/tmp/.X11-unix/X{display.number}" in str(refused.value)
        assert display.started == [], "no Xvfb, no x11vnc"
    finally:
        squatter.close()


def test_the_proof_fails_once_the_name_is_no_longer_the_runtimes(display):
    rt.start_gui(display.cfg)
    display.guards.pop(display.name).close()  # (its guard gone: whoever binds the name now is someone else)
    squatter = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    squatter.bind(rt.abstract_x_name(display.name))
    squatter.listen(1)
    try:
        with pytest.raises(rt.DisplayTaken):
            rt.prove_display(display.name)
    finally:
        squatter.close()


def test_a_display_whose_xvfb_does_not_answer_is_not_proven(display):
    other = f":1{display.number}"  # (held, but no Xvfb listens on its file socket)
    rt.hold_display_name(other)
    with pytest.raises(RuntimeError, match="Xvfb does not answer"):
        rt.prove_display(other, timeout=0.2)


def test_with_the_guard_a_real_x_client_reaches_the_servers_file_socket():
    """The fix, with this machine's libX11/libxcb: the abstract name bound by the guard (not listening), the client's
    first try is refused and it goes on to the display's file socket in /tmp/.X11-unix."""
    library = x_client()
    if library is None:
        pytest.skip("no libX11 here")
    number = 600 + (os.getpid() + 7) % 300
    path = Path("/tmp/.X11-unix") / f"X{number}"
    try:
        path.parent.mkdir(mode=0o1777, exist_ok=True)
        real = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        real.bind(str(path))
    except OSError as exc:
        pytest.skip(f"no X socket folder to use here ({exc})")
    hits, guards = [], {}  # (not the display fixture: it stands in for subprocess.Popen, which libX11's lookup uses)
    try:
        listening(real, "the server's file socket", hits)
        rt.hold_display_name(f":{number}", guards)
        library.XOpenDisplay(f":{number}".encode())
        deadline = time.monotonic() + 5
        while not hits and time.monotonic() < deadline:
            time.sleep(0.05)
        assert hits == ["the server's file socket"]
    finally:
        for guard in guards.values():
            guard.close()
        real.close()
        path.unlink()


class Refusing:
    """browser_runtime's runtime whose display is refused at its start (TAKEN: "start") or before the browser's second
    start (TAKEN: "browser")."""
    VNC_DIR = None

    def __init__(self, taken):
        self.taken, self.proofs = taken, 0

    def start_gui(self, cfg):
        if self.taken == "start":
            raise rt.DisplayTaken(rt.DISPLAY_TAKEN.format(name="@/tmp/.X11-unix/X42"))
        return [FakeProcess(), FakeProcess()]

    def prove_display(self, name):
        self.proofs += 1
        if self.taken == "browser" and self.proofs > 1:
            raise rt.DisplayTaken(rt.DISPLAY_TAKEN.format(name="@/tmp/.X11-unix/X42"))
        return True

    def stop_process(self, process):
        pass


@pytest.mark.parametrize("taken", ["start", "browser"])
def test_the_browsers_runtime_says_a_refused_display_and_starts_no_browser_on_it(tmp_path, monkeypatch, taken):
    brt = load("browser_runtime_for_revtb_tests", "sandbox/browser_runtime.py")
    mount = tmp_path / "mount"
    (mount / "vnc").mkdir(parents=True)
    (mount / "config.json").write_text(json.dumps({"kind": "chromium", "control": "human", "screen": "1280x800x24",
                                                   "display": ":42", "cdp_port": None, "profile": "fresh",
                                                   "tor": False}))
    monkeypatch.setattr(brt.signal, "signal", lambda number, handler: None)
    monkeypatch.setattr(brt.os, "environ", dict(os.environ))
    browsers = []

    class Browser:
        def __init__(self, argv, **kwargs):
            browsers.append(argv)

        def poll(self):
            return 0  # (closed at once: started again - after its proof)
    runtime = Refusing(taken)
    assert brt.main(mount, tmp_path / "home", runtime, Browser, lambda seconds: None, x11=False) == 1
    assert len(browsers) == (0 if taken == "start" else 1)
    state = b.display_state(mount / "vnc")
    assert state["refused"] is True and "holds the name of this display's X socket" in state["why"]
    assert not b.display_state(mount / "vnc").get("resizable")


# -- revtb 2 (fixed): Tor Browser's SocksPort opens only in a Tor start where Tor Browser can ever run ---------------

@pytest.mark.parametrize("mode", ["high", "paranoid"])
def test_a_strict_modes_tor_start_opens_no_tor_browser_port(mode):
    """Both modes refuse Tor Browser (high: its connections pass the connection proxy by; paranoid: every browser),
    at a start and while it runs: its port, its rules and its kill-switch entry would be surface without a use."""
    a = tor_start("claude")
    a.mode = mode
    assert vpn.tor_browser_wanted(a) is False


@pytest.mark.parametrize("forbid, wanted", [(["--browser"], False), (["--browser=torbrowser"], False),
                                            (["--browser=chromium"], True), (["--cairn"], True), ([], True)])
def test_a_policy_that_forbids_tor_browser_leaves_its_port_closed(forbid, wanted):
    a = tor_start("claude")
    a.mode, a.policy = "medium", {"forbid": forbid}
    assert vpn.tor_browser_wanted(a) is wanted


def test_where_the_browsers_view_cannot_be_shown_tor_browser_has_no_port(monkeypatch):
    """Tor Browser is yours alone (control human), whose view is Linux-only and this host's engine's only: a Podman
    service elsewhere (--podman-url) or podman machine (macOS) get no port either."""
    a = tor_start("claude")
    a.mode, a.podman_url = "medium", "unix:///elsewhere.sock"
    assert vpn.tor_browser_wanted(a) is False
    a.podman_url = None
    monkeypatch.setattr(vpn.sys, "platform", "darwin")
    assert vpn.tor_browser_wanted(a) is False


def test_a_medium_tor_start_has_the_port_ready():
    a = tor_start("claude")
    a.mode = "medium"
    assert vpn.tor_browser_wanted(a) is True


def test_a_run_without_the_port_says_why_its_restart_helps():
    """A Tor run whose Tor has no SocksPort for Tor Browser (an older sandbox-ai, or a strict mode or policy at its
    start): `browser start NAME torbrowser` offers the restart and says both reasons."""
    bl = load("browser_live_for_revtb_tests", "sandbox/browser_live.py")
    refused = bl.tor_browser_refusal({"name": "web"}, {"vpn_type": "tor", "tor_browser_socks": None},
                                     ["--browser", "torbrowser"])
    assert refused.code == "restart" and "older sandbox-ai" in str(refused) and "high or paranoid" in str(refused)


def test_on_macos_a_tor_run_says_tor_browser_does_not_run_there_instead_of_a_restart_that_cannot_help(monkeypatch):
    """Live matrix 2026-12-21 (macOS): `browser start NAME torbrowser` in a Tor run said "started by an older
    sandbox-ai, or in the mode high or paranoid ...: sandbox-ai resume NAME --restart --browser torbrowser" - but on
    podman machine no Tor start opens Tor Browser's SocksPort (vpn.tor_browser_wanted), so that restart refused again."""
    bl = load("browser_live_for_revtb_mac_tests", "sandbox/browser_live.py")
    monkeypatch.setattr(sys, "platform", "darwin")
    refused = bl.tor_browser_refusal({"name": "web"}, {"vpn_type": "tor", "tor_browser_socks": None,
                                                       "backend": "podman"}, ["--browser", "torbrowser"])
    assert refused.code == "refused" and "macOS" in str(refused) and "--restart" not in str(refused), str(refused)
    monkeypatch.setattr(sys, "platform", "linux")
    refused = bl.tor_browser_refusal({"name": "web"}, {"vpn_type": "tor", "tor_browser_socks": None,
                                                       "backend": "podman"}, ["--browser", "torbrowser"])
    assert refused.code == "restart"


# -- revtb 3 (fixed): a Tor Browser started while the run goes on is in the connection log, as a start's is -----------

def test_the_supervisor_records_a_tor_browser_added_while_it_runs():
    """browser start NAME torbrowser asks the supervisor (op "component") with "tor_browser": it writes the connection
    log's record a start with --browser torbrowser gets from its proxy (log_tor_browser) - "Tor Browser, not inspected"
    - and nothing for another browser."""
    logged = []
    answer = rt.component_control({"action": "add", "component": "browser", "ports": [], "ca": False,
                                   "tor_browser": {"socks_port": 9150}}, log=logged.append, opened=lambda p, t: False)
    assert answer["ok"] and len(logged) == 1
    assert logged[0]["event"] == "tor-browser" and logged[0]["inspected"] is False and logged[0]["socks"] == \
        "127.0.0.1:9150" and logged[0]["note"].startswith("Tor Browser, not inspected") and logged[0]["added"] is True
    rt.component_control({"action": "add", "component": "browser", "ports": [], "ca": True}, log=logged.append,
                         opened=lambda p, t: False)
    assert len(logged) == 1, "Chromium and Firefox pass the proxy: no such record"
    with pytest.raises(ValueError):
        rt.component_control({"action": "add", "component": "browser", "ports": [], "ca": False,
                              "tor_browser": {"socks_port": "9150; rm"}}, log=logged.append, opened=lambda p, t: False)
    assert "connection log says once" in b.TOR_BROWSER_NOTE


def test_the_start_and_the_run_time_record_are_the_same():
    logged = []
    rt.log_tor_browser(types.SimpleNamespace(log=logged.append), {"tor_browser": {"socks_port": 9150}})
    rt.component_control({"action": "add", "component": "browser", "ports": [], "ca": False,
                          "tor_browser": {"socks_port": 9150}}, log=logged.append, opened=lambda p, t: False)
    start, live = logged
    assert {**start, "added": True} == live


# -- revtb 4 (fixed): DeepSeek Harness' web UI is never handed to Tor Browser ------------------------------------------

def test_dsh_hands_its_web_ui_to_chromium_or_firefox_never_to_tor_browser():
    """The web UI is on the pod's loopback, which Tor Browser does not reach (its connections go to Tor's SocksPort
    alone; its group is refused everything else); and Tor Browser is started anew for every URL handed over - a URL the
    sandbox's side names (dsh_web.py on the browser socket, up to dsh.BROWSER_OPENS times) would close the human's
    Tor Browser, its tabs with it, each time."""
    for kind, wanted in (("chromium", True), ("firefox", True), ("torbrowser", False)):
        a = tor_start("dsh", "--browser", kind) if kind == "torbrowser" else s.parse_args(["dsh", "--browser", kind])
        a.run_id, a.services, a.probe = "dsh-1234abcd", [], False
        b.check(a, s)
        assert bool(s.dsh_session_browser(a)) is wanted, kind


# -- revtb 5 (fixed): what the app and the launcher write into the VNC folder never waits on a FIFO --------------------

def finishes(call, seconds=5):
    """Whether CALL returns (or raises) within SECONDS: a FIFO opened for writing or reading waits for its other end."""
    done = []

    def run():
        try:
            call()
        except Exception as exc:  # noqa: BLE001 (any refusal is fine: only a wait is not)
            done.append(exc)
        else:
            done.append(None)
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    if not done:  # (the FIFO's other end, so that the thread ends)
        return False
    return True


def unblock(path):
    with contextlib.suppress(OSError):
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        os.close(fd)
    with contextlib.suppress(OSError):
        fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
        os.close(fd)


@pytest.mark.parametrize("request_name, call", [
    ("size.req", lambda folder: b.request_size(folder, 1600, 1000)),
    ("open.url", lambda folder: b.request_open(folder, "http://127.0.0.1:8080/")),
    ("new-identity", lambda folder: b.request_new_identity(folder))])
def test_a_request_never_waits_on_a_fifo_the_browsers_container_put_in_its_place(tmp_path, request_name, call):
    """The VNC folder is the browser container's to write (a hostile page that took the browser over). A FIFO at the
    temporary name the launcher writes first (".size.req.PID": the PID is the launcher's or the app's, few enough to
    make one for each) held its write forever - the app's window with it."""
    folder = tmp_path / "vnc"
    folder.mkdir()
    fifo = folder / f".{request_name}.{os.getpid()}"
    os.mkfifo(fifo)
    try:
        assert finishes(lambda: call(folder)), "it waited on the FIFO"
    finally:
        unblock(fifo)
    assert stat.S_ISREG(os.lstat(folder / request_name).st_mode)
    assert not fifo.exists() or stat.S_ISFIFO(os.lstat(fifo).st_mode), "(the FIFO is left alone)"


def test_the_display_state_is_never_read_from_a_fifo(tmp_path, monkeypatch):
    """display.json is checked and then read: a container that swaps a FIFO in between held the read forever (the app
    polls it). Read through one descriptor that cannot wait (O_NONBLOCK) and is checked itself (fstat)."""
    folder = tmp_path / "vnc"
    folder.mkdir()
    os.mkfifo(folder / b.DISPLAY_STATE)
    regular = os.stat(tmp_path)  # (a stand-in: what the check saw an instant before the swap)
    real_stat = Path.stat
    real_is_file = Path.is_file
    monkeypatch.setattr(Path, "is_file", lambda self: True if self.name == b.DISPLAY_STATE else real_is_file(self))
    monkeypatch.setattr(Path, "stat", lambda self, **kw: types.SimpleNamespace(st_size=10, st_mode=stat.S_IFREG,
                                                                                st_uid=regular.st_uid)
                        if self.name == b.DISPLAY_STATE else real_stat(self, **kw))
    try:
        assert finishes(lambda: b.display_state(folder)), "it waited on the FIFO"
    finally:
        unblock(folder / b.DISPLAY_STATE)
    monkeypatch.undo()
    (folder / b.DISPLAY_STATE).unlink()
    (folder / b.DISPLAY_STATE).write_text('{"size": [1600, 1000], "resizable": true}')
    assert b.display_state(folder)["size"] == [1600, 1000]


def test_the_why_of_the_display_state_is_shown_safe_review_2026_12_02_r4_6(tmp_path):
    """review 2026-12-02 r4-6: `why` is written by the browser's container, which the agent can influence: control
    characters, escape sequences and bidi marks reach a terminal and the web page through the launcher."""
    folder = tmp_path / "vnc"
    folder.mkdir()
    (folder / b.DISPLAY_STATE).write_text(json.dumps({"size": [1280, 800], "why": "\x1b[31mred\x1b[0m \u202eevil <b>x</b>\r\x07"}))
    why = b.display_state(folder)["why"]
    assert "\x1b" not in why and "\u202e" not in why and "\x07" not in why and "\r" not in why
    assert "red" in why and "evil" in why
    (folder / b.DISPLAY_STATE).write_text(json.dumps({"size": [1280, 800], "why": "x" * 1000}))
    assert len(b.display_state(folder)["why"]) <= 600
