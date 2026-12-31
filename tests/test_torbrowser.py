"""Tor Browser as the sandbox's browser (--browser torbrowser, --browser-tor-security): user 2026-11-24 "Haben wir auch
Tor-Browser-Support? Falls nicht, sollten wir das auch einbauen."

What is checked here, with Podman, gpgv, tor and the browser replaced: the refusals (no Tor profile, the agent's
control, Cairn, its port as a host port, the security level without it), its container (its own image, the group
that alone reaches its SocksPort, no CA of the run, no DevTools), the notes and the dry run (not inspected, said),
the runtime's launch (no tor of its own: TOR_PROVIDER=none, TOR_SKIP_LAUNCH=1, the SocksPort; its preferences only
those, the security level; a new identity), the Tor container's torrc (its SocksPort only for such a start), the
agent's firewall (the port only for its group, nothing else of that group), the kill switch (sandbox-ai net cut stops
it), the connection log's one record, and the image's build (the pinned version, SHA-256 and signing key, checked
with fakes: torbrowser_fetch.py). The end-to-end checks through ./sandbox-ai are in test_torbrowser_e2e.py; what only a
real Tor Browser behind a real Tor proves is the live check (tests/test_torbrowser_live.py)."""
import importlib.util
import io
import json
import lzma
import os
from pathlib import Path
import signal
import subprocess
import sys
import tarfile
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


s = load("launcher_for_torbrowser_tests", "sandbox/agent_sandbox.py")
b = load("browser_for_torbrowser_tests", "sandbox/browser.py")
sv = load("services_for_torbrowser_tests", "sandbox/services.py")
brt = load("browser_runtime_for_torbrowser_tests", "sandbox/browser_runtime.py")
vpn = load("vpn_for_torbrowser_tests", "sandbox/vpn.py")
vrt = load("vpn_runtime_for_torbrowser_tests", "sandbox/vpn_runtime.py")
fetch = load("torbrowser_fetch_tests", "sandbox/torbrowser_fetch.py")
b._launcher = s
sv._launcher = s
sv._browser = b
IMAGE_ID = "f" * 64
CA = b"-----BEGIN CERTIFICATE-----\nMIIBfake\n-----END CERTIFICATE-----\n"
TOR = {"type": "tor", "name": "anon", "tor": {}}


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "state" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "state" / "sandbox-ai" / "exposed.json").write_text("[]")
    monkeypatch.setattr(s, "load_browser_module", lambda: b)
    monkeypatch.setattr(s, "load_services_module", lambda: sv)
    monkeypatch.setattr(s, "on_machine", lambda a: False)
    return tmp_path


def start(*options, tor=True, vpn_type="tor", keep=False):
    a = s.parse_args(["claude", *options])
    a.vpn_profile = {"type": vpn_type, "name": "anon", vpn_type: {}} if tor else None
    a.vpn = "anon" if tor else None
    a.run_id = "claude-1234abcd"
    a.keep_home = keep
    a.services = []
    return a


def checked(*options, **kwargs):
    a = start(*options, **kwargs)
    b.check(a, s)
    a.browser_container["record"]["id"] = IMAGE_ID
    return a


# -- the options -------------------------------------------------------------------------------------------------

def test_the_options_name_tor_browser_and_its_security_level():
    a = s.parse_args(["claude", "--browser", "torbrowser", "--browser-tor-security", "safest"])
    assert a.browser == "torbrowser" and a.browser_tor_security == "safest"
    assert s.parse_args(["claude", "-bw", "torbrowser", "-bt", "standard"]).browser_tor_security == "standard"
    assert s.parse_args(["claude"]).browser_tor_security is None
    with pytest.raises(SystemExit):
        s.parse_args(["claude", "--browser", "torbrowser", "--browser-tor-security", "paranoid"])
    text = s.build_parser().format_help()
    assert "-bt, --browser-tor-security" in text and "torbrowser" in text
    assert s.SHORT_OPTIONS["--browser-tor-security"] == "-bt"


# -- the launcher's checks ---------------------------------------------------------------------------------------

def test_tor_browser_runs_only_with_a_tor_profile_and_says_why():
    with pytest.raises(ValueError, match="needs a Tor profile as --vpn") as found:
        b.check(start("--browser", "torbrowser", tor=False), s)
    assert "never starts a tor of its own" in str(found.value) and "SocksPort" in str(found.value)
    with pytest.raises(ValueError, match="needs a Tor profile"):
        b.check(start("--browser", "torbrowser", vpn_type="wireguard"), s)


@pytest.mark.parametrize("control", ["agent", "both"])
def test_tor_browser_driven_by_the_agent_is_said_never_refused(control):
    """User (2026-11-29): 'warum kann nicht firefox oder tor-browser vom agent gesteuert werden??' - it can now, through
    its WebDriver BiDi; what that means is said (tests/test_browser_agent_firefox.py), nothing is refused."""
    a = start("--browser", "torbrowser", "--browser-control", control)
    found = b.check(a, s)
    assert found["control"] == control and found["ports"] == [9222]
    assert any("the agent drives Tor Browser" in note for note in b.notes(a))


@pytest.mark.parametrize("options, match", [
    (["--browser", "torbrowser", "--allow-host-port", "9150", "--vpn-bypass-host-ports"], "--allow-host-port 9150"),
    (["--browser", "chromium", "--browser-tor-security", "safer"], "Chromium has none"),
    (["--browser-tor-security", "safest"], "add --browser"),
    (["--browser", "torbrowser", "--backend", "bwrap"], "Podman backend"),
])
def test_tor_browser_refusals(options, match):
    with pytest.raises(ValueError, match=match):
        b.check(start(*options), s)


def test_tor_browser_is_refused_with_cairns_board():
    a = start("--browser", "torbrowser")
    a.cairn = True
    with pytest.raises(ValueError, match="Cairn's board is a page of the pod's loopback"):
        b.check(a, s)


def test_tor_browser_on_macos_is_refused_as_the_live_view_is(monkeypatch):
    # (the view itself works on a macOS host since 381be8002, so "Linux-only" left the text: what is refused there
    # is Tor Browser, whose SocksPort no Tor start on a Mac opens)
    monkeypatch.setattr(s, "on_machine", lambda a: True)
    with pytest.raises(ValueError, match="does not run on macOS yet: no Tor start there opens its SocksPort"):
        b.check(start("--browser", "torbrowser"), s)


@pytest.mark.parametrize("control", ["agent", "both"])
def test_tor_browser_on_macos_is_refused_for_the_agent_too(monkeypatch, control):
    """Live (0.2.87 matrix, a Mac): `pi --vpn TOR --browser torbrowser --browser-control agent` started Tor Browser,
    but no Tor start on a Mac opens its SocksPort (vpn.tor_browser_wanted: SocksPort 0) - a browser that reaches
    nothing, said nowhere; `sandbox-ai browser start NAME torbrowser` refused the same. The start refuses it as that
    does, with the way: Chromium or Firefox the agent drives."""
    monkeypatch.setattr(s, "on_machine", lambda a: True)
    with pytest.raises(ValueError, match="does not run on macOS yet") as found:
        b.check(start("--browser", "torbrowser", "--browser-control", control), s)
    assert "SocksPort" in str(found.value) and "--browser chromium --browser-control agent" in str(found.value)


def test_its_container_is_of_its_own_image_and_group_for_you_only():
    a = checked("--browser", "torbrowser")
    found = a.browser_container
    assert found["kind"] == "torbrowser" and found["control"] == "human" and found["image"] == "torbrowser"
    assert found["user"] == "0:951" and found["ports"] == [] and found["ready"] == "none"
    assert found["record"]["image"] == "localhost/sandbox-ai-torbrowser:latest" == s.TORBROWSER_IMAGE
    assert found["tor_browser"] == {"socks_port": 9150, "gid": 951, "security": "safer"}
    assert b.TOR_BROWSER_SOCKS_PORT == vrt.TOR_BROWSER_SOCKS_PORT == brt.TOR_BROWSER_SOCKS_PORT
    assert b.TOR_BROWSER_GID == vrt.TOR_BROWSER_GID and b.NEW_IDENTITY == brt.NEW_IDENTITY
    assert b.agent_environment(a) == {"SANDBOX_AI_BROWSER": "torbrowser", "SANDBOX_AI_BROWSER_CONTROL": "human"}
    assert checked("--browser", "torbrowser", "-bt", "safest").browser_container["tor_browser"]["security"] == "safest"


def test_notes_say_it_is_not_inspected_and_what_does_not_apply(tmp_path):
    a = checked("--browser", "torbrowser")
    notes = " ".join(b.notes(a))
    for words in ("Tor Browser 16.0.3", "for you only", "past the connection proxy: not inspected",
                  "the privacy check does not see what you upload", "approvals and canaries do not apply",
                  "The kill switch (sandbox-ai net cut) still stops it", "security level is safer",
                  "New identity"):
        assert words in notes, words
    assert "not Tor Browser" not in notes and "passes the proxy" not in notes
    kept = checked("--browser", "torbrowser", "--browser-profile", str(tmp_path / "p"))
    assert any("site can link" in note and str(tmp_path / "p") in note for note in b.notes(kept))
    assert not any("site can link" in note for note in b.notes(a))


def test_create_command_has_its_group_no_ca_and_no_port(tmp_path):
    a = checked("--browser", "torbrowser")
    a.control_dir = tmp_path / "runs" / "claude-1234abcd"
    a.control_dir.mkdir(parents=True)
    (a.control_dir / b.CA_FILE).write_bytes(CA)  # the proxy made a CA: never Tor Browser's
    session = tmp_path / "session"
    session.mkdir()
    argv, env = b.create_command(a, "pod", a.browser_container, session, s, set())
    joined = " ".join(argv)
    assert "--user 0:951" in joined and "--cap-drop=ALL" in argv and "--read-only" in argv
    assert "ca.pem" not in joined and not (session / b.CA_FILE).exists()
    for word in ("--network", "--publish", "--cap-add", "--privileged"):
        assert word not in joined
    assert argv[-6] == IMAGE_ID and env == {}
    a.browser_container["record"]["id"] = None
    with pytest.raises(ValueError, match="sandbox-ai build torbrowser"):
        b.create_command(a, "pod", a.browser_container, session, s, set())


def test_its_image_is_checked_by_its_own_label():
    a = checked("--browser", "torbrowser")
    seen = []

    def run(argv, **kwargs):
        seen.append(argv)
        return subprocess.CompletedProcess(argv, 0, f"sha256:{IMAGE_ID} torbrowser\n", "")
    assert b.image_id(a, s, run) == IMAGE_ID and seen[0][-1] == "localhost/sandbox-ai-torbrowser:latest"

    def browser_role(argv, **kwargs):  # the other browsers' image under its tag: not Tor Browser's
        return subprocess.CompletedProcess(argv, 0, f"sha256:{IMAGE_ID} browser\n", "")
    assert b.image_id(a, s, browser_role) is None

    def missing(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 1, "", "no such image")
    with pytest.raises(ValueError, match="build it once: sandbox-ai build torbrowser"):
        b.prepare(a, s, missing)
    assert s.image_fix(a, "claude", s.TORBROWSER_IMAGE) == "sandbox-ai build torbrowser"


def test_config_plan_and_record():
    a = checked("--browser", "torbrowser", "--browser-tor-security", "standard")
    cfg = b.config(a)
    assert cfg == {"kind": "torbrowser", "control": "human", "screen": b.SCREEN, "display": b.DISPLAY,
                   "screen_max": "2560x1600x24",
                   "cdp_port": None, "profile": "fresh", "tor": True, "socks_port": 9150, "security": "standard",
                   "workspaces": ["/work"]}
    assert b.start_url(a) is None  # no page of the pod's loopback (Cairn, OpenHands' Canvas): it does not reach them
    a.agent = "openhands"
    assert b.start_url(a) is None and "start_url" not in b.config(a)
    a.agent = "claude"
    plan = b.plan(a, s)
    assert plan["name"] == "Tor Browser" and plan["image"] == s.TORBROWSER_IMAGE
    assert plan["build"] == "sandbox-ai build torbrowser" and plan["user"] == "0:951"
    assert plan["ca"] is None and plan["tor"] is None and plan["cdp"] is None and plan["tcp_ports"] == []
    assert "only Tor's SocksPort 127.0.0.1:9150" in plan["network"] and "not inspected" in plan["network"]
    assert not any("ca.pem" in entry["container"] for entry in plan["mounts"])
    assert plan["tor_browser"]["inspected"] is False and plan["tor_browser"]["version"] == fetch.VERSION
    assert "TOR_PROVIDER=none" in plan["settings"][0] and "standard" in plan["settings"][0]
    record = b.record(a, "agent-claude-1234abcd")
    assert record["kind"] == "torbrowser" and record["inspected"] is False and record["tor"] is True
    assert record["vnc"].endswith("/vnc.sock") and record["cdp"] is None


def test_sandbox_ai_list_names_its_display_for_the_apps_browser_button(tmp_path):
    """sandbox-ai list --json (starts.record_browser) carries Tor Browser's record: the app's Browser button finds its
    VNC socket there, and that it is not inspected."""
    st = load("starts_for_torbrowser_tests", "sandbox/starts.py")
    a = checked("--browser", "torbrowser")
    a.control_dir = tmp_path / "runs" / "claude-1234abcd"
    found = st.record_browser({"browser": b.record(a, "agent-claude-1234abcd")})
    assert found["kind"] == "torbrowser" and found["inspected"] is False and found["tor"] is True
    assert found["vnc"] == str(tmp_path / "runs" / "claude-1234abcd.browser-vnc" / "vnc.sock") and found["cdp"] is None
    assert "inspected" not in st.record_browser({"browser": {**b.record(a, "pod"), "kind": "firefox"}})


def test_request_new_identity_is_a_private_file_the_runtime_takes(tmp_path):
    b.request_new_identity(tmp_path)
    path = tmp_path / b.NEW_IDENTITY
    assert path.read_text() == "1\n" and (path.stat().st_mode & 0o777) == 0o600
    assert brt.take_new_identity(tmp_path) is True and not path.exists()
    assert brt.take_new_identity(tmp_path) is False


# -- the runtime in its container --------------------------------------------------------------------------------

def tb_config(**more):
    return {"kind": "torbrowser", "control": "human", "screen": "1280x800x24", "display": ":42", "cdp_port": None,
            "profile": "fresh", "tor": True, "socks_port": 9150, "security": "safer", **more}


def test_its_launch_starts_no_tor_of_its_own_and_uses_the_socks_port(tmp_path):
    cfg = tb_config()
    argv = brt.command(cfg, tmp_path / "profile")
    assert argv[0] == "/opt/tor-browser/Browser/firefox" and "--profile" in argv and "--no-remote" in argv
    assert not any(word.startswith("http") or word == "about:blank" for word in argv)  # its own start page
    assert brt.command(cfg, tmp_path, "https://check.torproject.org/")[-1] == "https://check.torproject.org/"
    options = brt.launch_options(cfg, tmp_path / "home")
    env = options["env"]
    assert options["cwd"] == "/opt/tor-browser/Browser"  # its fonts.conf names its fonts from there
    assert env["TOR_PROVIDER"] == "none" and env["TOR_SKIP_LAUNCH"] == "1" and env["TOR_SKIP_CONTROLPORTTEST"] == "1"
    assert env["TOR_SOCKS_HOST"] == "127.0.0.1" and env["TOR_SOCKS_PORT"] == "9150"
    assert env["FONTCONFIG_PATH"] == "/opt/tor-browser/Browser/fontconfig" and env["HOME"] == str(tmp_path / "home")
    assert "TOR_CONTROL_PORT" not in env and "TOR_CONTROL_PASSWD" not in env  # no control port: nothing of tor's
    assert brt.launch_options({"kind": "firefox"}, tmp_path) == {}


@pytest.mark.parametrize("level, slider", [("standard", 4), ("safer", 2), ("safest", 1), (None, 2), ("x", 2)])
def test_its_preferences_are_only_the_socks_port_its_launcher_and_the_level(level, slider, tmp_path):
    prefs = brt.tor_browser_prefs(tb_config(security=level))
    assert prefs["browser.security_level.security_slider"] == slider
    assert prefs["network.proxy.socks"] == "127.0.0.1" and prefs["network.proxy.socks_port"] == 9150
    assert prefs["network.proxy.socks_remote_dns"] is True and prefs["extensions.torlauncher.start_tor"] is False
    # Nothing of Firefox ESR's list: what a site sees stays any Tor Browser's.
    assert not set(prefs) & set(brt.FIREFOX_PREFS) - {"network.proxy.socks_remote_dns", "app.update.auto"}
    assert not set(prefs) & set(brt.FIREFOX_TOR[True])
    brt.settings(tb_config(security=level), tmp_path)
    text = (tmp_path / "user.js").read_text()
    assert f'user_pref("browser.security_level.security_slider", {slider});' in text
    assert "media.peerconnection" not in text and "network.trr.mode" not in text


def test_it_never_trusts_the_runs_ca(tmp_path):
    ca = tmp_path / "ca.pem"
    ca.write_bytes(CA)

    def run(*args, **kwargs):
        raise AssertionError("certutil for Tor Browser")
    assert brt.trust_ca(tb_config(), tmp_path / "home", ca, run) is False


class Process:
    def __init__(self, name, ended=None):
        self.name, self.ended = name, ended

    def poll(self):
        return self.ended


def test_a_new_identity_starts_it_again_with_an_empty_profile(tmp_path, monkeypatch):
    mount, home = tmp_path / "mount", tmp_path / "home"
    (mount / "vnc").mkdir(parents=True)
    (mount / "config.json").write_text(json.dumps(tb_config()))
    started, stopped, handlers, ticks = [], [], {}, []
    runtime = types.SimpleNamespace(
        prove_display=lambda display: True, start_gui=lambda cfg: [Process("xvfb"), Process("x11vnc")], VNC_DIR=None,
                                    stop_process=lambda process: (stopped.append(process.name),
                                                                  setattr(process, "ended", 0)))
    monkeypatch.setattr(brt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(brt.os, "environ", dict(os.environ))

    def popen(argv, **kwargs):
        started.append((argv, kwargs))
        return Process(f"tor browser {len(started)}")

    def sleep(_):
        ticks.append(1)
        profile = home / "profile"
        if len(ticks) == 1:  # it browsed: cookies, a cache
            (profile / "cookies.sqlite").write_text("a cookie")
            (profile / "cache2").mkdir()
            (profile / "cache2" / "entry").write_text("a page")
            b.request_new_identity(mount / "vnc")  # the app's New identity
        else:
            handlers[signal.SIGTERM]()
    assert brt.main(mount, home, runtime, popen, sleep) == 0
    assert len(started) == 2 and stopped[0] == "tor browser 1"
    profile = home / "profile"
    assert sorted(p.name for p in profile.iterdir()) == ["user.js"]  # emptied, then its user.js written again
    argv, kwargs = started[1]
    # (as the pod's root it runs without capabilities: brt.DROP_ALL first, review 2026-12-20 R2 #2)
    assert argv[:len(brt.DROP_ALL)] == brt.DROP_ALL
    assert argv[len(brt.DROP_ALL)] == "/opt/tor-browser/Browser/firefox" and kwargs["env"]["TOR_PROVIDER"] == "none"
    assert kwargs["cwd"] == "/opt/tor-browser/Browser"


def test_a_new_identity_keeps_a_kept_profile(tmp_path, monkeypatch):
    mount, home = tmp_path / "mount", tmp_path / "home"
    (mount / "vnc").mkdir(parents=True)
    (mount / "profile").mkdir()
    (mount / "config.json").write_text(json.dumps(tb_config(profile="session")))
    started, handlers, ticks = [], {}, []
    runtime = types.SimpleNamespace(
        prove_display=lambda display: True, start_gui=lambda cfg: [Process("xvfb"), Process("x11vnc")], VNC_DIR=None,
                                    stop_process=lambda process: setattr(process, "ended", 0))
    monkeypatch.setattr(brt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(brt.os, "environ", dict(os.environ))

    def sleep(_):
        ticks.append(1)
        if len(ticks) == 1:
            (mount / "profile" / "places.sqlite").write_text("bookmarks")
            b.request_new_identity(mount / "vnc")
        else:
            handlers[signal.SIGTERM]()
    assert brt.main(mount, home, runtime, lambda argv, **kw: started.append(argv) or Process("tb"), sleep) == 0
    assert len(started) == 2 and (mount / "profile" / "places.sqlite").read_text() == "bookmarks"


def test_the_other_browsers_ignore_a_new_identity_request(tmp_path, monkeypatch):
    mount = tmp_path / "mount"
    (mount / "vnc").mkdir(parents=True)
    (mount / "config.json").write_text(json.dumps({**tb_config(), "kind": "chromium"}))
    started, handlers, ticks = [], {}, []
    runtime = types.SimpleNamespace(
        prove_display=lambda display: True, start_gui=lambda cfg: [], VNC_DIR=None, stop_process=lambda process: None)
    monkeypatch.setattr(brt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(brt.os, "environ", dict(os.environ))

    def sleep(_):
        ticks.append(1)
        if len(ticks) == 1:
            b.request_new_identity(mount / "vnc")
        else:
            handlers[signal.SIGTERM]()
    assert brt.main(mount, tmp_path / "home", runtime, lambda argv, **kw: started.append(argv) or Process("c"),
                    sleep) == 0
    assert len(started) == 1


# -- the Tor container and the agent's firewall ------------------------------------------------------------------

def test_tor_opens_its_socks_port_only_for_a_start_with_tor_browser():
    plain = vrt.tor_config({}).splitlines()
    assert not any("9150" in line for line in plain) and "SocksPort 0" in plain
    lines = vrt.tor_config({}, browser=True).splitlines()
    assert "SocksPort 127.0.0.1:9150 IPv6Traffic PreferIPv6 KeepAliveIsolateSOCKSAuth" in lines
    # No SocksPort for the agent (9050 stays closed: tor opens only the SocksPort lines given) and no control port.
    # Never "SocksPort 0" beside it: tor refuses a nonzero SocksPort along with "SocksPort 0" in one configuration
    # ("Did you mean to disable SocksPort or not?") and would not start - every Tor profile without --socks.
    assert "SocksPort 0" not in lines and "ControlPort 0" in lines
    assert [line for line in lines if line.startswith("SocksPort")] == [
        "SocksPort 127.0.0.1:9150 IPv6Traffic PreferIPv6 KeepAliveIsolateSOCKSAuth"]
    both = vrt.tor_config({"socks": True}, browser=True).splitlines()
    assert sum(1 for line in both if line.startswith("SocksPort 127.0.0.1:")) == 2
    assert not any("0.0.0.0" in line for line in lines)


def test_the_payload_asks_for_it_only_for_a_tor_profile(monkeypatch):
    monkeypatch.setattr(vpn, "secret_store", lambda: types.SimpleNamespace(get=lambda name: None))
    profile = {"name": "anon", "type": "tor", "tor": {}}
    assert vpn.payload(profile, "serve", tor_browser=True)["tor_browser"] is True
    assert "tor_browser" not in vpn.payload(profile, "serve")


def test_up_tor_writes_the_socks_port_and_says_it(tmp_path, monkeypatch):
    monkeypatch.setattr(vrt, "RUN", tmp_path / "run")
    monkeypatch.setattr(vrt, "load_killswitch", lambda runner, rules: None)
    monkeypatch.setattr(vrt, "own_data_directory", lambda uid: None)
    monkeypatch.setattr(vrt, "bootstrap", lambda *args, **kwargs: None)
    front = types.SimpleNamespace(start=lambda: None)
    payload = {"profile": {"name": "anon", "type": "tor", "tor": {}}, "secrets": {}, "tor_browser": True}
    tunnel = vrt.up_tor(payload, runner=None, uid_of=lambda: vrt.TOR_UID, front=front)
    assert tunnel["tor"]["browser_socks"] == "127.0.0.1:9150"
    assert "SocksPort 127.0.0.1:9150" in (tmp_path / "run" / "torrc").read_text()
    payload.pop("tor_browser")
    assert vrt.up_tor(payload, runner=None, uid_of=lambda: vrt.TOR_UID, front=front)["tor"]["browser_socks"] is None
    assert "9150" not in (tmp_path / "run" / "torrc").read_text()


def test_the_agents_firewall_lets_only_its_group_reach_its_port():
    rules = vpn.tor_browser_rules()
    assert rules == ["ip saddr 127.0.0.1 tcp sport 9150 meta skuid ne 950 reject with tcp reset",
                     "ip daddr 127.0.0.1 tcp dport 9150 meta skgid 951 accept",
                     "ip daddr 127.0.0.1 tcp dport 9150 reject with icmpx type admin-prohibited",
                     "ip saddr 127.0.0.1 ip daddr 127.0.0.1 tcp sport 9222 ct direction reply meta skgid 951 accept",
                     "meta skgid 951 reject with icmpx type admin-prohibited"]
    table = s.firewall_rules([], [], vpn_rules=vpn.tor_agent_rules(False, s.PROXY_UID) + rules,
                             proxy={"port": s.PROXY_PORT, "loopback": []})
    output = table.split(" chain output {")[1].split("\n }")[0].splitlines()
    position = {line.strip(): index for index, line in enumerate(output)}
    # Before loopback is accepted (the agent reaches no other way in), after the kill switch's chain.
    assert position["jump cut"] < position[rules[0]] < position[rules[1]] < position[rules[2]] < \
        position[rules[3]] < position[rules[4]] < position['oifname "lo" accept']
    # and before the proxy's redirect is accepted: whatever of its group the NAT hook sent to the proxy is refused
    assert position[rules[4]] < position[f"ct status dnat ip daddr 127.0.0.1 tcp dport {s.PROXY_PORT} accept"]


def test_only_tor_answers_on_tor_browsers_socks_port():
    """Port 9150 is free to bind for anyone in the pod while tor does not hold it (before it listens, after it ended):
    a server of the agent's there would get Tor Browser's connections (its group may reach that port) and see every
    site the human opens, and answer for .onion sites over plain HTTP. Whatever leaves 127.0.0.1:9150 must be tor's
    (its user, TOR_UID): the agent's answers are reset before loopback is accepted."""
    rules = vpn.tor_browser_rules()
    assert rules[0] == f"ip saddr 127.0.0.1 tcp sport 9150 meta skuid ne {vrt.TOR_UID} reject with tcp reset"
    table = s.firewall_rules([], [], vpn_rules=rules, proxy={"port": s.PROXY_PORT, "loopback": []})
    output = [line.strip() for line in table.split(" chain output {")[1].split("\n }")[0].splitlines()]
    assert output.index(rules[0]) < output.index('oifname "lo" accept')


def test_with_nested_containers_the_agent_cannot_take_on_tor_browsers_group():
    """--nested-containers: the agent is root in a user namespace of its own, with CAP_SETGID there - every ID it maps
    it can take on. Tor Browser's group (951) mapped through, it would setgid(951) and reach Tor Browser's SocksPort,
    past the connection proxy (no allow-list, inspection, approvals or log). Reserved as the proxy's and tor's are."""
    assert vrt.TOR_BROWSER_GID in s.nested_reserved_ids()
    rt = load("runtime_for_torbrowser_nested_tests", "sandbox/runtime.py")
    own = [(0, 1000, 1), (1, 100000, 65536)]
    mapped = rt.nested_id_map(own, s.nested_reserved_ids())
    inside_to_outside = {}
    for inside, outside, count in mapped:
        for offset in range(count):
            inside_to_outside[inside + offset] = outside + offset
    assert vrt.TOR_BROWSER_GID not in inside_to_outside.values()


def test_a_host_port_relayed_during_the_run_never_takes_tor_browsers_socks_port():
    """sandbox-ai net allow --allow-host-port 9150 in a run with Tor Browser: the relay's redirect would take the pod's
    127.0.0.1:9150 - Tor Browser would meet the proxy (and be refused), the agent the host's port. Refused, as DSH's
    web UI's port and a service's are."""
    net = load("net_for_torbrowser_tests", "sandbox/net.py")
    record = {"run": "claude-1234abcd", "browser": {"kind": "torbrowser", "control": "human", "socks_port": 9150}}
    with pytest.raises(ValueError, match="Tor Browser"):
        net.own_port(record, [9150])
    net.own_port(record, [9151])
    net.own_port({"run": "x", "browser": {"kind": "firefox", "control": "human"}}, [9150])


def test_validate_tor_adds_the_rules_to_every_agent_tor_start(monkeypatch):
    """Tor Browser's SocksPort is ready in every Tor start of an agent (it may come while it runs, without a restart),
    so its rules are there too; an MCP server's or a helper's Tor has neither. 9150 is no port of the host then."""
    launcher = types.SimpleNamespace(host_ports=lambda a: [], PROXY_UID=s.PROXY_UID,
                                     within_ceiling=lambda a, network=None: True)
    monkeypatch.setattr(vpn, "check_tor_llm", lambda a, option, l: None)
    for browser, extra, wanted in (("torbrowser", {}, True), ("firefox", {}, True), (None, {}, True),
                                   (None, {"mcp_socket_dir": "/x"}, False), (None, {"helper_of": "lead"}, False)):
        a = types.SimpleNamespace(no_proxy=False, dns=False, egress_all_allow=False, allow=[], vpn="anon",
                                  vpn_bypass_tcp=[], vpn_bypass_host_ports=False, browser=browser, policy=None,
                                  **extra)
        vpn.validate_tor(a, {"name": "anon", "type": "tor", "tor": {}}, "--vpn", launcher)
        assert (vpn.tor_browser_rules()[0] in a.vpn_firewall) is wanted
        assert vpn.tor_browser_wanted(a) is wanted
    released = types.SimpleNamespace(**{**vars(launcher), "host_ports": lambda a: [9150]})
    a = types.SimpleNamespace(no_proxy=False, dns=False, egress_all_allow=False, allow=[], vpn="anon",
                              vpn_bypass_tcp=[], vpn_bypass_host_ports=False, browser=None, policy=None)
    with pytest.raises(ValueError, match="9150"):
        vpn.validate_tor(a, {"name": "anon", "type": "tor", "tor": {}}, "--vpn", released)


# -- the kill switch and the connection log ----------------------------------------------------------------------

def test_net_cut_stops_tor_browser_too():
    run = load("runtime_for_torbrowser_tests", "sandbox/runtime.py")
    cut = run.cut_settings({"tor": True, "tor_browser_socks": 9150})
    assert cut["tor_browser_socks"] == 9150
    assert run.cut_settings({"tor": False, "tor_browser_socks": 9150})["tor_browser_socks"] is None
    with pytest.raises(ValueError):
        run.cut_settings({"tor": True, "tor_browser_socks": 0})
    rule = ("ct original ip daddr 127.0.0.1 meta l4proto tcp ct original proto-dst 9150 reject with icmpx type "
            "admin-prohibited")
    for mode in ("remote", "api", "all"):
        assert rule in run.cut_mode_rules(cut, mode), mode
    assert rule not in run.cut_mode_rules(cut, "local")  # the local network cut: Tor (the internet) stays
    assert run.cut_class(cut, "127.0.0.1", 9150) == "remote"
    assert run.cut_class(run.cut_settings({"tor": True}), "127.0.0.1", 9150) == "own"


def test_the_kill_switch_of_a_start_knows_its_port(monkeypatch):
    a = start("--browser", "torbrowser")
    a.vpn_profile = {"type": "tor", "name": "anon", "tor": {}}
    monkeypatch.setattr(s, "load_vpn_module", lambda: vpn)
    a.mcp_socket_dir = a.probe = None
    a.llm = None
    found = s.killswitch_config(a, {})
    assert found["tor_browser_socks"] == 9150 and found["tor"] is True
    other = start("--browser", "firefox")  # (every agent's Tor start: Tor Browser may come while it runs)
    other.vpn_profile = {"type": "tor", "name": "anon", "tor": {}}
    other.mcp_socket_dir = other.probe = other.llm = None
    assert s.killswitch_config(other, {})["tor_browser_socks"] == 9150
    plain = start("--browser", "firefox")
    plain.vpn_profile, plain.mcp_socket_dir, plain.probe, plain.llm = None, None, None, None
    assert s.killswitch_config(plain, {})["tor_browser_socks"] is None


def test_the_connection_log_says_once_that_it_is_not_inspected():
    run = load("runtime_for_torbrowser_log", "sandbox/runtime.py")
    logged = []
    server = types.SimpleNamespace(log=logged.append)
    assert run.log_tor_browser(server, {"tor_browser": {"socks_port": 9150}}) is True
    assert logged[0]["event"] == "tor-browser" and logged[0]["inspected"] is False
    assert logged[0]["socks"] == "127.0.0.1:9150" and logged[0]["note"].startswith("Tor Browser, not inspected")
    assert run.log_tor_browser(server, {}) is False and len(logged) == 1


# -- the image: the pinned release, its signature, nothing else --------------------------------------------------

def test_the_pin():
    assert fetch.VERSION == "16.0.3" and fetch.RELEASED == "2026-11-24"
    assert set(fetch.SHA256) == {"x86_64", "aarch64"} == set(fetch.PLATFORMS)
    assert all(len(value) == 64 and int(value, 16) for value in fetch.SHA256.values())
    assert fetch.KEY_FINGERPRINT == "EF6E286DDA85EA2A4BA7DE684E2C6E8793298290"
    assert [url for url, _ in fetch.urls("x86_64")] == [
        "https://archive.torproject.org/tor-package-archive/torbrowser/16.0.3/tor-browser-linux-x86_64-16.0.3.tar.xz",
        "https://dist.torproject.org/torbrowser/16.0.3/tor-browser-linux-x86_64-16.0.3.tar.xz"]
    assert fetch.urls("aarch64")[0][1].endswith("/tor-browser-linux-aarch64-16.0.3.tar.xz.asc")
    containerfile = (ROOT / "sandbox" / "Containerfile.torbrowser").read_text()
    assert f"LABEL sandbox-ai.torbrowser-version={fetch.VERSION}" in containerfile


def test_the_committed_key_is_the_tor_browser_developers():
    ring = fetch.keyring()
    assert fetch.primary_fingerprints(ring) == [fetch.KEY_FINGERPRINT]


def test_a_changed_key_file_is_refused(tmp_path):
    text = (ROOT / "sandbox" / fetch.KEY_FILE).read_bytes()
    changed = tmp_path / "key.asc"
    changed.write_bytes(text.replace(b"mQINBFSOr7oBEAD", b"mQINBFSOr7oBEAE"))
    with pytest.raises(ValueError, match="not the signing key file pinned here"):
        fetch.keyring(changed)


def test_the_armor_checksum_is_checked():
    text = (ROOT / "sandbox" / fetch.KEY_FILE).read_text()
    lines = text.splitlines()
    index = next(i for i, line in enumerate(lines) if i > 3 and len(line) == 64)
    flipped = lines[index][:10] + ("A" if lines[index][10] != "A" else "B") + lines[index][11:]
    with pytest.raises(ValueError, match="CRC-24"):
        fetch.dearmor("\n".join(lines[:index] + [flipped] + lines[index + 1:]))
    with pytest.raises(ValueError, match="not an armored"):
        fetch.dearmor("nothing")


@pytest.mark.parametrize("machine, arch", [("x86_64", "x86_64"), ("amd64", "x86_64"), ("aarch64", "aarch64"),
                                           ("arm64", "aarch64")])
def test_the_architectures_the_tor_project_builds(machine, arch):
    assert fetch.platform_of(machine) == (arch, fetch.PLATFORMS[arch])


@pytest.mark.parametrize("machine", ["i686", "armv7l", "riscv64", "ppc64le", "s390x"])
def test_another_architecture_is_refused_with_the_reason(machine):
    with pytest.raises(ValueError, match="ships no official Tor Browser for Linux"):
        fetch.platform_of(machine)


GOOD = ("[GNUPG:] NEWSIG\n[GNUPG:] GOODSIG 316C1FACD62D07D9 Tor Browser Developers (signing key)\n"
        "[GNUPG:] VALIDSIG 022DA248432D2A0E0F54E65E316C1FACD62D07D9 2026-11-09 1762700000 0 4 0 1 10 00 "
        "EF6E286DDA85EA2A4BA7DE684E2C6E8793298290\n")


def gpgv(stdout, status=0):
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, status, stdout, "")
    run.calls = calls
    return run


def test_a_good_signature_by_a_subkey_of_the_pinned_key(tmp_path):
    run = gpgv(GOOD)
    assert fetch.verify_signature(tmp_path / "a.tar.xz", tmp_path / "a.tar.xz.asc", tmp_path / "ring", run) == \
        "022DA248432D2A0E0F54E65E316C1FACD62D07D9"
    argv = run.calls[0]
    assert argv[0] == "gpgv" and argv[argv.index("--keyring") + 1] == str(tmp_path / "ring")
    assert argv[-2:] == [str(tmp_path / "a.tar.xz.asc"), str(tmp_path / "a.tar.xz")]
    expired = GOOD.replace("GOODSIG", "EXPKEYSIG")  # signed while the subkey was valid, expired since
    assert fetch.verify_signature("a", "b", "c", gpgv(expired))


@pytest.mark.parametrize("stdout, status, match", [
    (GOOD.replace("EF6E286DDA85EA2A4BA7DE684E2C6E8793298290", "0" * 40), 0, "signed by another key"),
    ("[GNUPG:] BADSIG 316C1FACD62D07D9 x\n", 1, "BADSIG"),
    ("[GNUPG:] ERRSIG 316C1FACD62D07D9 1 10 00 1762700000 9 -\n[GNUPG:] NO_PUBKEY 316C1FACD62D07D9\n", 2, "NO_PUBKEY"),
    (GOOD.replace("GOODSIG", "REVKEYSIG"), 0, "REVKEYSIG"),
    (GOOD.split("[GNUPG:] VALIDSIG")[0], 0, "does not verify"),
    (GOOD, 1, "does not verify"),
    ("", 2, "does not verify"),
])
def test_anything_but_a_good_signature_of_the_pinned_key_is_refused(stdout, status, match):
    with pytest.raises(ValueError, match=match):
        fetch.verify_signature("a", "b", "c", gpgv(stdout, status))


def archive(path, members):
    """A tar.xz at PATH with MEMBERS [(name, kind, data or link target)]."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for name, kind, data in members:
            info = tarfile.TarInfo(name)
            if kind == "dir":
                info.type, info.mode = tarfile.DIRTYPE, 0o755
                tar.addfile(info)
            elif kind == "link":
                info.type, info.linkname = tarfile.SYMTYPE, data
                tar.addfile(info)
            elif kind == "device":
                info.type = tarfile.CHRTYPE
                tar.addfile(info)
            else:
                info.size, info.mode = len(data), 0o4755 if kind == "setuid" else 0o755
                tar.addfile(info, io.BytesIO(data))
    path.write_bytes(lzma.compress(buffer.getvalue()))
    return path


BUNDLE = [("tor-browser", "dir", None), ("tor-browser/Browser", "dir", None),
          ("tor-browser/Browser/firefox", "file", b"\x7fELF fake"),
          ("tor-browser/Browser/start-tor-browser", "setuid", b"#!/bin/sh\n"),
          ("tor-browser/Browser/libxul.so.link", "link", "firefox"),
          ("tor-browser/Browser/TorBrowser", "dir", None), ("tor-browser/Browser/TorBrowser/Tor", "dir", None),
          ("tor-browser/Browser/TorBrowser/Tor/tor", "file", b"\x7fELF tor"),
          ("tor-browser/Browser/TorBrowser/Tor/libevent.so", "file", b"lib"),
          ("tor-browser/Browser/TorBrowser/Tor/PluggableTransports", "dir", None),
          ("tor-browser/Browser/TorBrowser/Tor/PluggableTransports/lyrebird", "file", b"pt")]


@pytest.mark.parametrize("member", [("../evil", "file", b"x"), ("/etc/evil", "file", b"x"),
                                    ("tor-browser/../../evil", "file", b"x"), ("elsewhere/file", "file", b"x"),
                                    ("tor-browser/out", "link", "../../etc/passwd"),
                                    ("tor-browser/abs", "link", "/etc/passwd"), ("tor-browser/dev", "device", None)])
def test_an_archive_with_anything_outside_tor_browser_is_not_unpacked(tmp_path, member):
    path = archive(tmp_path / "a.tar.xz", BUNDLE + [member])
    with pytest.raises(ValueError, match="holds what is not unpacked"):
        fetch.unpack(path, tmp_path / "dest")
    assert not (tmp_path / "dest").exists() and not (tmp_path / "evil").exists()


def serve(files):
    """An opener for urllib's place serving FILES {url: bytes}; others fail as an unreachable host does."""
    asked = []

    def opener(url, timeout=None):
        asked.append(url)
        if url not in files:
            raise OSError(f"no route to {url}")
        return io.BytesIO(files[url])
    opener.asked = asked
    return opener


def test_install_checks_the_sha256_and_the_signature_then_unpacks_without_its_tor(tmp_path, monkeypatch):
    data = archive(tmp_path / "bundle.tar.xz", BUNDLE).read_bytes()
    import hashlib
    monkeypatch.setitem(fetch.SHA256, "x86_64", hashlib.sha256(data).hexdigest())
    (url, sig), (second, second_sig) = fetch.urls("x86_64")
    opener = serve({second: data, second_sig: b"signature"})  # archive.torproject.org unreachable: the second
    run = gpgv(GOOD)
    dest = tmp_path / "opt" / "tor-browser"
    dest.parent.mkdir()
    manifest = fetch.install("x86_64", dest, opener, run, work=tmp_path)
    assert opener.asked[:1] == [sig] and opener.asked[-2:] == [second_sig, second]
    assert manifest["version"] == "16.0.3" and manifest["sha256"] == hashlib.sha256(data).hexdigest()
    assert manifest["signing_key"] == fetch.KEY_FINGERPRINT and manifest["platform"] == "linux-x86_64"
    assert sorted(manifest["removed"]) == sorted(fetch.TOR_REMOVED)
    assert (dest / "Browser" / "firefox").read_bytes() == b"\x7fELF fake"
    assert not (dest / "Browser" / "TorBrowser" / "Tor" / "tor").exists()
    assert not (dest / "Browser" / "TorBrowser" / "Tor" / "PluggableTransports").exists()
    assert (dest / "Browser" / "TorBrowser" / "Tor" / "libevent.so").exists()
    assert not (dest / "Browser" / "start-tor-browser").stat().st_mode & 0o7000  # no set-ID bit kept
    assert json.loads((dest / fetch.MANIFEST).read_text())["removed"] == manifest["removed"]
    ring = run.calls[0][run.calls[0].index("--keyring") + 1]
    assert not Path(ring).exists()  # the work folder went


def test_a_wrong_sha256_stops_before_the_signature_and_unpacks_nothing(tmp_path):
    data = archive(tmp_path / "bundle.tar.xz", BUNDLE).read_bytes()
    url, sig = fetch.urls("x86_64")[0]
    run = gpgv(GOOD)
    with pytest.raises(ValueError, match="not the release pinned here"):
        fetch.install("x86_64", tmp_path / "dest", serve({url: data, sig: b"s"}), run, work=tmp_path)
    assert run.calls == [] and not (tmp_path / "dest").exists()


def test_a_bad_signature_unpacks_nothing(tmp_path, monkeypatch):
    data = archive(tmp_path / "bundle.tar.xz", BUNDLE).read_bytes()
    import hashlib
    monkeypatch.setitem(fetch.SHA256, "aarch64", hashlib.sha256(data).hexdigest())
    url, sig = fetch.urls("aarch64")[0]
    with pytest.raises(ValueError, match="BADSIG"):
        fetch.install("arm64", tmp_path / "dest", serve({url: data, sig: b"s"}),
                      gpgv("[GNUPG:] BADSIG 1 x\n", 1), work=tmp_path)
    assert not (tmp_path / "dest").exists()


def test_no_mirror_reachable_says_each(tmp_path):
    with pytest.raises(ValueError, match="could not be downloaded: .*archive.torproject.org.*dist.torproject.org"):
        fetch.install("x86_64", tmp_path / "dest", serve({}), gpgv(GOOD), work=tmp_path)


def test_a_download_has_a_limit_and_https_only(tmp_path):
    with pytest.raises(ValueError, match="larger than"):
        fetch.download("https://x/a", tmp_path / "a", 1 << 20, serve({"https://x/a": b"x" * ((1 << 20) + 1)}))
    with pytest.raises(ValueError, match="not an https URL"):
        fetch.download("http://x/a", tmp_path / "a", 10, serve({}))


def test_missing_libraries_are_named(tmp_path):
    (tmp_path / "Browser").mkdir()
    (tmp_path / "Browser" / "firefox").write_bytes(b"\x7fELF")
    (tmp_path / "Browser" / "libxul.so").write_bytes(b"\x7fELF")

    def ldd(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 0, "\tlibgtk-3.so.0 => not found\n\tlibc.so.6 => /lib/libc.so.6\n"
                                           if argv[-1].endswith("libxul.so") else "\tlibc.so.6 => /lib/libc.so.6\n",
                                           "")
    assert fetch.missing_libraries(tmp_path, ldd) == ["libgtk-3.so.0"]
    with pytest.raises(ValueError, match="no firefox binary"):
        fetch.missing_libraries(tmp_path / "none", ldd)


def test_main_says_the_pin_and_its_usage(capsys):
    assert fetch.main(["pin"]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["version"] == fetch.VERSION and said["signing_key"] == fetch.KEY_FINGERPRINT
    assert fetch.main(["what"]) == 2 and "usage" in capsys.readouterr().err


def test_the_recipe_installs_it_checked_in_its_own_image_never_an_agents():
    text = (ROOT / "sandbox" / "Containerfile.torbrowser").read_text()
    assert "COPY torbrowser_fetch.py torbrowser-signing-key.asc" in text
    assert 'torbrowser_fetch.py install "$(uname -m)" /opt/tor-browser' in text
    assert "torbrowser_fetch.py libraries /opt/tor-browser" in text and "gpgv" in text
    assert '"DisableAppUpdate": true' in text and '"DisableTelemetry": true' in text
    assert "test ! -e /opt/tor-browser/Browser/TorBrowser/Tor/tor" in text
    assert "LABEL sandbox-ai.role=torbrowser" in text and "chromium" not in text and "firefox-esr" not in text
    assert "--allow-insecure" not in text and "curl" not in text and "wget" not in text
    for other in (ROOT / "sandbox").glob("Containerfile.*"):
        if other.name != "Containerfile.torbrowser":
            assert "torbrowser_fetch" not in other.read_text() and "tor-browser-linux" not in other.read_text()


def test_the_build_target_and_its_place_beside_the_other_images():
    script = (ROOT / "sandbox" / "build_image.sh").read_text()
    assert "torbrowser) vpn=torbrowser; shift; break ;;" in script
    assert '--file "$script_dir/Containerfile.$vpn"' in script
    main = load("main_for_torbrowser_tests", "sandbox/main.py")
    assert "torbrowser" in main.BUILD_PLAIN_TARGETS and "torbrowser" in main.BUILD_NOT_IN_ALL
    install = load("install_for_torbrowser_tests", "sandbox/install.py")
    assert install.OTHER_IMAGES["torbrowser"][0] == s.TORBROWSER_IMAGE == b.TORBROWSER_IMAGE
    images = load("images_for_torbrowser_tests", "sandbox/images.py")
    assert "torbrowser" in images.BUILD_TARGETS


def test_build_all_leaves_it_out_and_several_take_it(monkeypatch):
    main = load("main_for_torbrowser_all", "sandbox/main.py")
    monkeypatch.setattr(main, "find_bash", lambda: "/bin/bash")
    ran = []

    def run(argv, **kwargs):
        ran.append(argv[2:])
        return types.SimpleNamespace(returncode=0)
    assert main.build_all(["all"], run=run, out=lambda text: None) == 0
    assert not any("torbrowser" in argv for argv in ran) and any("browser" in argv for argv in ran)
    ran.clear()
    assert main.build_all(["claude", "torbrowser"], run=run, out=lambda text: None) == 0
    assert [argv[-1] for argv in ran] == ["claude", "torbrowser"]


# -- the security modes and project files ------------------------------------------------------------------------

def test_high_refuses_it_as_it_refuses_no_inspect(tmp_path, monkeypatch):
    """Tor Browser passes the connection proxy by on purpose: in the mode high (as --no-inspect there) refused, with
    why;
    in paranoid every browser is refused already. Its options are marked in a project file before it is trusted."""
    (tmp_path / "work").mkdir()
    monkeypatch.chdir(tmp_path / "work")
    with pytest.raises(ValueError, match="neither inspected nor checked"):
        s.main(["claude", "--dry-run", "--mode", "high", "--browser", "torbrowser"])
    with pytest.raises(ValueError, match="paranoid"):
        s.main(["claude", "--dry-run", "--mode", "paranoid", "--browser", "torbrowser"])
    assert {"--browser", "--browser-tor-security"} <= s.MODES.WEAKENING_OPTIONS


def test_sandbox_ai_build_torbrowser_pins_its_base_and_builds_its_own_recipe(tmp_path, monkeypatch):
    """`sandbox-ai build torbrowser` (the real entry point, Podman faked): the Debian base pulled once and pinned by
    digest, Containerfile.torbrowser with the label torbrowser, the image localhost/sandbox-ai-torbrowser; this
    machine's Podman only."""
    log = tmp_path / "podman.log"
    script = tmp_path / "bin" / "podman"
    script.parent.mkdir()
    digest = "sha256:" + "d" * 64
    script.write_text(f"""#!{sys.executable}
import json, sys
args = [a for a in sys.argv[1:] if not a.startswith("--cgroup-manager")]
with open({str(log)!r}, "a") as handle:
    handle.write(json.dumps(args) + "\\n")
if args[:2] == ["image", "inspect"]:
    print({digest!r})
""")
    script.chmod(0o700)
    monkeypatch.setenv("PATH", f"{script.parent}:/usr/bin:/bin")
    monkeypatch.setenv("SANDBOX_AI_PYTHON", sys.executable)
    monkeypatch.setenv("SANDBOX_AI_BUILD_NO_DNS_CHECK", "1")
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", "torbrowser"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    build = next(c for c in calls if c[:1] == ["build"])
    assert "--pull=never" in build and f"DEBIAN_IMAGE=docker.io/library/debian@{digest}" in build
    assert build[build.index("--tag") + 1] == "localhost/sandbox-ai-torbrowser:latest"
    assert "sandbox-ai.role=torbrowser" in build and build[-1] == str(ROOT / "sandbox")
    assert build[build.index("--file") + 1] == str(ROOT / "sandbox" / "Containerfile.torbrowser")
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", "--podman-url", "unix:///x", "torbrowser"],
                            capture_output=True, text=True)
    assert result.returncode == 2 and "without --podman-url" in result.stderr
    help_text = subprocess.run([str(ROOT / "sandbox-ai"), "build", "--help"], capture_output=True, text=True).stdout
    # (laid out anew within the terminal's 80 columns since the CLI review R2 of 0.2.91: read with its blanks joined)
    assert "torbrowser" in help_text and "EF6E 286D DA85 EA2A 4BA7 DE68 4E2C" in " ".join(help_text.split())


# -- ready at every Tor start (sandbox-ai browser start NAME torbrowser while it runs) ---------------------------------

def test_the_run_record_says_a_tor_start_has_tor_browsers_port_ready(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    a = s.parse_args(["claude", "--workspace", str(tmp_path / "app")])
    s.validate(a)
    record = json.loads((s.register_run(a, "claude-1234abcd", tmp_path / "session") / "run.json").read_text())
    assert record["tor_browser_socks"] is None, "no Tor: no such port"
    a.vpn_profile = {"type": "tor", "name": "anon", "tor": {}}
    record = json.loads((s.register_run(a, "claude-5678abcd", tmp_path / "session") / "run.json").read_text())
    assert record["tor_browser_socks"] == 9150


def test_no_service_may_take_tor_browsers_group_or_port():
    """The firewall lets group 951 reach Tor Browser's SocksPort (past the connection proxy): a service of yours with
    that group would too - refused, as the proxy's and tor's users are; in a Tor start its port is no service's."""
    services = load("services_for_torbrowser_tests", "sandbox/services.py")
    assert services.reserved_gids(s) == {951: "Tor Browser's"}
    tor = types.SimpleNamespace(vpn_profile={"type": "tor"}, allow_host_port=[])
    plain = types.SimpleNamespace(vpn_profile=None, allow_host_port=[])
    assert 9150 in services.reserved_ports(s, tor) and 9150 not in services.reserved_ports(s, plain)
