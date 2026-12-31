"""The sandbox's own browser (--browser [chromium|firefox], --browser-control, --browser-profile), with podman replaced
by recorded answers: the options and their short forms, the launcher's checks (backend, remote engine, Firefox and
the agent's control, macOS, profiles, ports), the browser's podman line (the pod's network, its mounts, the CA, no
TCP port, DevTools only for agent and both), the handshake with the supervisor (the CA shared before the go), the dry
run, run.json, the agent's environment, the security modes, project files and presets, the image's build (its base
pinned by digest), and the runtime inside its container (browser_runtime.py)."""
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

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


s = load("launcher_for_browser_tests", "sandbox/agent_sandbox.py")
b = load("browser_tests", "sandbox/browser.py")
sv = load("services_for_browser_tests", "sandbox/services.py")
rt = load("browser_runtime_tests", "sandbox/browser_runtime.py")
b._launcher = s
sv._launcher = s
sv._browser = b
IMAGE_ID = "e" * 64
CA = b"-----BEGIN CERTIFICATE-----\nMIIBfake\n-----END CERTIFICATE-----\n"
KEY_BLOCK = b"-----BEGIN " + b"PRIVATE KEY-----\nx\n-----END " + b"PRIVATE KEY-----\n"  # (split: no key marker in the source)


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


def start(*options, tor=False, keep=False):
    a = s.parse_args(["claude", *options])
    a.vpn_profile = {"type": "tor", "name": "t"} if tor else None
    a.run_id = "claude-1234abcd"
    a.keep_home = keep
    a.services = []
    return a


# -- the options --

def test_browser_alone_is_chromium_and_the_kind_can_be_named():
    assert s.parse_args(["claude", "--browser"]).browser == "chromium"
    assert s.parse_args(["claude", "--browser", "firefox"]).browser == "firefox"
    assert s.parse_args(["claude", "-bw", "firefox", "-bc", "human", "-bp", "session"]).browser_profile == "session"
    plain = s.parse_args(["claude"])
    assert plain.browser is None and plain.browser_control is None and plain.browser_profile is None
    with pytest.raises(SystemExit):
        s.parse_args(["claude", "--browser", "opera"])
    with pytest.raises(SystemExit):
        s.parse_args(["claude", "--browser", "chromium", "--browser-control", "robot"])


def test_canonical_options_never_take_the_next_option_for_the_browsers_kind():
    """--browser has an optional value: written --browser=chromium when it has none, so that whatever walks the options
    (project files, the modes, sessions, the app) never takes the next option for it."""
    assert s.canonical_options(["--browser", "--gui"]) == ["--browser=chromium", "--gui"]
    assert s.canonical_options(["--browser"]) == ["--browser=chromium"]
    assert s.canonical_options(["-bw", "--", "-p", "x"]) == ["--browser=chromium", "--", "-p", "x"]
    assert s.canonical_options(["--browser", "firefox", "-bc", "agent"]) == ["--browser", "firefox",
                                                                              "--browser-control", "agent"]
    assert s.canonical_options(["-bw", "firefox"]) == ["--browser", "firefox"]
    assert s.parse_args(["claude", *s.canonical_options(["--browser", "--gui"])]).browser == "chromium"
    modes = s.MODES
    assert modes.option_items(s, ["--browser", "--gui"]) == [("--browser", "chromium"), ("--gui", None)]


def test_help_names_the_options_in_their_group():
    text = s.build_parser().format_help()
    assert "-bw, --browser [KIND]" in text and "-bc, --browser-control" in text and "-bp, --browser-profile" in text


# -- the launcher's checks --

def test_check_happy():
    a = start("--browser")
    found = b.check(a, s)
    assert found is a.browser_container and found["name"] == "browser" and found["browser"]
    assert found["control"] == "human" and found["ports"] == [] and found["ready"] == "none"
    assert found["user"] == "0:0" and found["profile"] == "fresh"
    agent = start("--browser", "--browser-control", "agent")
    found = b.check(agent, s)
    assert found["ports"] == [9222] and found["ready"] == 9222 and found["ready_timeout"] == b.READY_TIMEOUT
    assert b.check(start(), s) is None and start().browser is None


@pytest.mark.parametrize("options, match", [
    (["--backend", "bwrap"], "Podman backend"),
    (["--podman-url", "unix:///x.sock"], "--podman-url"),
    (["--browser-control", "agent"], None),
])
def test_check_refuses_the_setups_it_cannot_serve(options, match):
    a = start("--browser", *options)
    if match is None:
        assert b.check(a, s)["control"] == "agent"
    else:
        with pytest.raises(ValueError, match=match):
            b.check(a, s)


@pytest.mark.parametrize("options, match", [
    (["--browser", "firefox", "--browser-control", "agent", "--mcp", "sandbox-browser"], "sandbox-browser"),
    (["--browser-control", "agent"], "add --browser"),
    (["--browser-profile", "session"], "add --browser"),
    (["--browser", "--browser-profile", "session"], "keeps none"),
    (["--browser", "--browser-profile", "relative/dir"], "absolute folder"),
    (["--browser", "--browser-profile", "/a,b"], "absolute folder"),
    (["--browser", "--browser-control", "agent", "--allow-host-port", "9222"], "port of the host"),
])
def test_check_refuses(options, match):
    with pytest.raises(ValueError, match=match):
        b.check(start(*options), s)


def test_a_kept_profile_folder_of_another_user_is_refused(tmp_path, monkeypatch):
    """Regression (cbaa3a635, 2026-11-14): --browser-profile DIR with an existing folder another user owns was used -
    its owner could read and plant the browser's logins and cookies. check() refuses a folder that is not yours."""
    folder = tmp_path / "profiles" / "firefox"
    folder.mkdir(parents=True)
    a = start("--browser", "--browser-profile", str(folder), "--workspace", str(tmp_path / "work"))
    assert b.check(a, s)["profile_dir"] == str(folder)  # yours: given
    mine = os.getuid()
    monkeypatch.setattr(b.os, "getuid", lambda: mine + 1)  # (the folder's owner is now another user's)
    with pytest.raises(ValueError, match="not your folder"):
        b.check(start("--browser", "--browser-profile", str(folder), "--workspace", str(tmp_path / "work")), s)


def test_check_edges(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "1")  # (a risk you chose: a note of what worked, said in debug mode)
    # a profile of yours: a folder outside the agent's reach (not a workspace, not in one)
    folder = tmp_path / "profiles" / "chromium"
    a = start("--browser", "--browser-profile", str(folder), "--workspace", str(tmp_path / "work"))
    assert b.check(a, s)["profile_dir"] == str(folder)
    assert "warning" not in capsys.readouterr().err
    # one in the workspace: you decide - given, with a warning that the agent can read and change its logins
    inside = start("--browser", "--browser-profile", str(tmp_path / "work" / "p"), "--workspace", str(tmp_path / "work"))
    assert b.check(inside, s)["profile_dir"] == str(tmp_path / "work" / "p")
    said = capsys.readouterr().err
    assert "agent-sandbox: warning: --browser-profile" in said and "logins and cookies" in said
    (tmp_path / "file").write_text("x")
    with pytest.raises(ValueError, match="not a folder"):
        b.check(start("--browser", "--browser-profile", str(tmp_path / "file")), s)
    # a session profile in a start that keeps its HOME (a session, a kept start)
    assert b.check(start("--browser", "--browser-profile", "session", keep=True), s)["profile"] == "session"
    supervisor = start("--browser", "--browser-profile", "session", "--state-dir", str(tmp_path / "s" / "home"))
    supervisor.tmux_socket_dir, supervisor.start_id = tmp_path / "s" / "tmux", "brisk-otter"
    assert b.check(supervisor, s)["profile"] == "session"
    # macOS: every control works there - the view through the host's own socket (test_browser_view_macos.py; it was
    # refused as "Linux-only" until the live audit r3, R2)
    monkeypatch.setattr(s, "on_machine", lambda a: True)
    for control in ("human", "both", "agent"):
        assert b.check(start("--browser", "--browser-control", control), s)["control"] == control
    seen = start("--browser")
    seen.browser_container = True
    assert b.record(seen, "agent-x")["vnc"].endswith(".browser-view/vnc.sock")
    monkeypatch.setattr(s, "on_machine", lambda a: False)
    # behind Tor it is allowed, and said not to be Tor Browser
    tor = start("--browser", tor=True)
    b.check(tor, s)
    assert any("not Tor Browser" in note for note in b.notes(tor))
    # an MCP server's or a helper's sandbox has none
    helper = start("--browser")
    helper.helper_of = "lead"
    with pytest.raises(ValueError, match="an agent's start"):
        b.check(helper, s)


def test_a_service_cannot_take_the_browsers_name_or_port():
    a = start("--browser", "--browser-control", "agent")
    a.services = [{"name": "browser", "ports": []}]
    with pytest.raises(ValueError, match="the sandbox's browser's"):
        b.check(a, s)
    a.services = [{"name": "devtools", "ports": [9222]}]
    with pytest.raises(ValueError, match="DevTools port"):
        b.check(a, s)
    human = start("--browser")
    human.services = [{"name": "devtools", "ports": [9222]}]
    assert b.check(human, s)  # no DevTools port without the agent's control


def test_notes_say_who_drives_it_and_where_its_traffic_goes(tmp_path):
    for control, words in (("human", "for you only"), ("agent", "driven by the agent"), ("both", "the agent can use")):
        a = start("--browser", "--browser-control", control)
        b.check(a, s)
        found = " ".join(b.notes(a))
        assert words in found and "passes the proxy" in found and "credentials redacted" in found
    kept = start("--browser", "--browser-profile", str(tmp_path / "p"))
    b.check(kept, s)
    assert any(str(tmp_path / "p") in note for note in b.notes(kept))
    assert b.notes(start()) == []


# -- the container --

def checked(*options, **kwargs):
    a = start(*options, **kwargs)
    b.check(a, s)
    a.browser_container["record"]["id"] = IMAGE_ID
    return a


def test_create_command_runs_in_the_pods_network_without_a_port(tmp_path):
    a = checked("--browser")
    a.control_dir = tmp_path / "runs" / "claude-1234abcd"
    a.control_dir.mkdir(parents=True)
    argv, env = b.create_command(a, "agent-claude-1234abcd", a.browser_container, tmp_path, s,
                                 {"memory", "cpus", "pids"})
    joined = " ".join(argv)
    assert argv[:2] == ["podman", "create"] and "--pull=never" in argv and env == {}
    for flag in ("--cap-drop=ALL", "--security-opt=no-new-privileges", "--read-only"):
        assert flag in argv
    # (no --init: that would be the host's catatonit - its PID 1 is sandbox-ai's own init, mounted with the runtime)
    assert "--init" not in argv and "dst=/sandbox-browser/pid1.py,ro" in joined
    assert "--pod agent-claude-1234abcd" in joined and "--name agent-claude-1234abcd-service-browser" in joined
    assert "--user 0:0" in joined and "--memory 2g" in joined and "--pids-limit 1024" in joined
    # the pod's network: no network of its own, no port published, no host network
    for word in ("--network", "--publish", "-p ", "--net=", "--expose", "--privileged"):
        assert word not in joined
    # its runtime's capabilities to run the browser as its own user, and nothing else (review D2)
    assert [word for word in argv if word.startswith("--cap-add")] == CAPS_FOR_OWN_USER
    assert f"type=bind,src={tmp_path}/resolv.conf,dst=/etc/resolv.conf,ro,nodev" in joined
    assert f"type=bind,src={tmp_path}/hosts,dst=/etc/hosts,ro,nodev" in joined
    assert f"src={tmp_path}/browser.json,dst=/sandbox-browser/config.json,ro" in joined
    assert f"src={a.control_dir.with_name('claude-1234abcd.browser-vnc')},dst=/sandbox-browser/vnc,rw" in joined
    assert "dst=/sandbox-browser/runtime.py,ro" in joined and "dst=/sandbox-browser/browser_runtime.py,ro" in joined
    assert "ca.pem" not in joined  # no CA shared (no proxy): nothing mounted
    assert "dst=/sandbox-browser/profile" not in joined  # fresh: a tmpfs in its container
    assert argv[-6:] == [IMAGE_ID, "-I", "/sandbox-browser/pid1.py", "/usr/bin/python3", "-I",
                         "/sandbox-browser/browser_runtime.py"]
    assert argv[argv.index("--entrypoint") + 1] == "/usr/bin/python3"
    argv, _ = b.create_command(a, "pod", a.browser_container, tmp_path, s, set())
    assert "--memory" not in argv and "--cpus" not in argv


def test_create_command_mounts_the_runs_ca_and_the_profile(tmp_path):
    a = checked("--browser", "--browser-profile", str(tmp_path / "profile"))
    a.control_dir = tmp_path / "runs" / "claude-1234abcd"
    a.control_dir.mkdir(parents=True)
    (a.control_dir / b.CA_FILE).write_bytes(CA)
    session = tmp_path / "session"
    session.mkdir()
    argv, _ = b.create_command(a, "pod", a.browser_container, session, s, set())
    joined = " ".join(argv)
    assert f"src={session}/browser-ca.pem,dst=/sandbox-browser/ca.pem,ro" in joined
    assert (session / "browser-ca.pem").read_bytes() == CA
    assert f"src={tmp_path / 'profile'},dst=/sandbox-browser/profile,rw" in joined
    with pytest.raises(ValueError, match="sandbox-ai build browser"):
        a.browser_container["record"]["id"] = None
        b.create_command(a, "pod", a.browser_container, session, s, set())


@pytest.mark.parametrize("data, ok", [
    (CA, True),
    (CA + KEY_BLOCK, False),  # never a key
    (CA + CA, False),  # one certificate only
    (b"junk", False),
    (b"-----BEGIN CERTIFICATE-----\n" + b"A" * (70 << 10) + b"\n-----END CERTIFICATE-----\n", False),
])
def test_read_ca(tmp_path, data, ok):
    (tmp_path / b.CA_FILE).write_bytes(data)
    assert (b.read_ca(tmp_path) == data) is ok
    assert b.read_ca(tmp_path / "none") is None
    (tmp_path / b.CA_FILE).unlink()
    (tmp_path / b.CA_FILE).symlink_to(tmp_path / "elsewhere")
    assert b.read_ca(tmp_path) is None


def test_prepare_needs_sandbox_ais_browser_image(tmp_path):
    a = start("--browser")
    b.check(a, s)

    def inspect(answer, code=0):
        return lambda argv, **kwargs: subprocess.CompletedProcess(argv, code, answer, "")
    assert b.prepare(a, s, inspect(f"sha256:{IMAGE_ID} browser\n")) == IMAGE_ID
    assert a.browser_container["record"]["id"] == IMAGE_ID
    with pytest.raises(ValueError, match="sandbox-ai build browser"):
        b.prepare(a, s, inspect("", 125))
    with pytest.raises(ValueError, match="sandbox-ai build browser"):
        b.prepare(a, s, inspect(f"sha256:{IMAGE_ID} vpn\n"))  # another image under that tag: not the browser
    with pytest.raises(ValueError, match="sandbox-ai build browser"):
        b.prepare(a, s, inspect("nothing\n"))
    assert b.prepare(start(), s, inspect("")) is None


def test_the_supervisor_waits_for_devtools_only_when_the_agent_drives_it():
    human = checked("--browser")
    assert sv.supervisor_config(human) == [{"name": "browser", "ready": None, "timeout": 90, "ca": True}]
    agent = checked("--browser", "--browser-control", "both")
    assert sv.supervisor_config(agent) == [{"name": "browser", "ready": 9222, "timeout": 90, "ca": True}]
    assert sv.members(start()) == []


def test_launch_starts_the_browser_like_a_service(tmp_path):
    a = checked("--browser")
    a.control_dir = tmp_path / "run"
    a.control_dir.mkdir()
    (a.control_dir / s.RUNTIME.SERVICES_GO).touch()
    (a.control_dir / b.CA_FILE).write_bytes(CA)
    calls = []

    def fake(argv, **kwargs):
        calls.append(argv)
        args = argv[1:]
        if args[:2] == ["pod", "inspect"]:
            return subprocess.CompletedProcess(argv, 0, "f" * 64 + "\n", "")
        if args[:3] == ["inspect", "--type", "container"]:
            return subprocess.CompletedProcess(argv, 0, "100\n200\n", "")
        return subprocess.CompletedProcess(argv, 0, "id\n", "")
    answer = sv.launch(a, "agent-x", tmp_path, lambda: True, s, fake, out=lambda _: None,
                       readlink=lambda path: "user:[1]")
    assert answer == {"ok": True, "services": ["browser"]}
    verbs = [c[1] for c in calls if c[1] in ("create", "init", "start")]
    assert verbs == ["create", "init", "start"]
    create = next(c for c in calls if c[1] == "create")
    assert "agent-x-service-browser" in create and "dst=/sandbox-browser/ca.pem,ro" in " ".join(create)


# -- the supervisor's half: the CA shared before the go --

def test_share_browser_ca(tmp_path):
    ca_dir, run = tmp_path / "ca", tmp_path / "run"
    ca_dir.mkdir()
    run.mkdir()
    assert s.RUNTIME.share_browser_ca(run, ca_dir) is False  # no proxy: no CA
    (ca_dir / "ca.pem").write_bytes(CA)
    assert s.RUNTIME.share_browser_ca(run, ca_dir) is True
    assert (run / "browser-ca.pem").read_bytes() == CA and s.RUNTIME.BROWSER_CA == b.CA_FILE
    (ca_dir / "ca.pem").write_bytes(CA + KEY_BLOCK)
    assert s.RUNTIME.share_browser_ca(tmp_path / "gone", ca_dir) is False


def test_await_services_shares_the_ca_before_the_go(tmp_path, monkeypatch):
    shared = []
    monkeypatch.setattr(s.RUNTIME, "share_browser_ca", lambda directory: shared.append(
        (directory / s.RUNTIME.SERVICES_GO).exists()))
    (tmp_path / s.RUNTIME.SERVICES_STARTED).write_text(json.dumps({"ok": True}))
    assert s.RUNTIME.await_services([{"name": "browser", "ready": None, "timeout": 90, "ca": True}], tmp_path) is None
    assert shared == [False]  # before the go: the launcher reads it once the go is there
    shared.clear()
    assert s.RUNTIME.await_services([{"name": "db", "ready": None, "timeout": 5}], tmp_path) is None
    assert shared == []


def test_the_browsers_display_has_no_abstract_socket_and_no_shared_memory(monkeypatch, tmp_path):
    started = []

    class Process:
        pid = 0

        def poll(self):
            return None
    monkeypatch.setattr(s.RUNTIME.subprocess, "Popen", lambda argv, **kwargs: started.append(argv) or Process())
    monkeypatch.setattr(s.RUNTIME, "x_socket", lambda display: tmp_path)
    monkeypatch.setattr(s.RUNTIME, "wait_for_unix_listener", lambda *args: None)
    monkeypatch.setattr(s.RUNTIME, "inet_listeners", lambda pid: [])
    monkeypatch.setattr(s.RUNTIME, "VNC_DIR", tmp_path / "vnc")
    # Its X socket's abstract name held before Xvfb, proven before x11vnc (review 2026-11-28: the agent could listen
    # there for the display's clients; tests/test_review_torbrowser_runtime.py holds the real thing).
    monkeypatch.setattr(s.RUNTIME, "hold_display_name", lambda display, guards=None: started.append(("hold", display)))
    monkeypatch.setattr(s.RUNTIME, "prove_display", lambda display, **kw: started.append(("prove", display)))
    s.RUNTIME.start_gui({"display": ":42", "screen": "1280x800x24", "vnc": True, "private": True,
                         "selection": True})
    assert started[0] == ("hold", ":42") and started[2] == ("prove", ":42")
    xvfb, vnc = (argv for argv in started if isinstance(argv, list))
    assert xvfb[xvfb.index("Xvfb"):][:4] == ["Xvfb", ":42", "-screen", "0"]
    assert "-nolisten" in xvfb and "local" in xvfb and "tcp" in xvfb and "MIT-SHM" in xvfb
    assert "-noshm" in vnc and "-nosel" not in vnc and "-rfbport" in vnc and vnc[vnc.index("-rfbport") + 1] == "0"
    assert vnc[vnc.index("-rfbportv6") + 1] == "-1" and "-noipv6" in vnc  # (no IPv6 listener either)
    assert str(tmp_path / "vnc" / "vnc.sock") in vnc
    started.clear()
    s.RUNTIME.start_gui({"display": ":99", "screen": "1920x1080x24", "vnc": True})  # the agent's: as before
    xvfb, vnc = started  # (nothing held or proven: the agent's own display, its Xvfb's abstract name its own)
    assert "local" not in xvfb and "-nosel" in vnc and "-noshm" not in vnc


# -- the dry run, run.json, the agent's environment --

def dry_run(capsys, *options):
    assert s.main(["claude", "--dry-run", *options]) == 0
    captured = capsys.readouterr()
    return json.loads(captured.out), captured.err


def test_dry_run_shows_the_browser(capsys, tmp_path, monkeypatch):
    (tmp_path / "work").mkdir()
    monkeypatch.chdir(tmp_path / "work")
    plan, err = dry_run(capsys, "--browser")
    browser = plan["browser"]
    assert browser["kind"] == "chromium" and browser["control"] == "human" and browser["image"] == b.IMAGE
    assert browser["network"].startswith("the pod's own") and browser["tcp_ports"] == [] and browser["cdp"] is None
    assert browser["display"]["tcp"] is False and browser["display"]["vnc_socket"].endswith(".browser-vnc/vnc.sock")
    assert browser["ca"].startswith("the run's CA") and "NSS" in browser["ca"]
    mounts = {m["container"]: m for m in browser["mounts"]}
    assert mounts["/sandbox-browser/vnc"]["mode"] == "rw" and mounts["/etc/resolv.conf"]["mode"] == "ro"
    assert mounts["/sandbox-browser/ca.pem"]["mode"] == "ro" and "/sandbox-browser/profile" not in mounts
    assert browser["container"].endswith("-service-browser") and browser["profile"]["kind"] == "fresh"
    assert "for you only" in err and "passes the proxy" in err
    plan, _ = dry_run(capsys, "--browser", "--browser-control", "agent")
    assert plan["browser"]["tcp_ports"] == [9222] and plan["browser"]["cdp"] == "http://127.0.0.1:9222"
    plan, _ = dry_run(capsys, "--browser", "firefox", "--no-proxy")
    assert plan["browser"]["ca"] is None and "/sandbox-browser/ca.pem" not in {
        m["container"] for m in plan["browser"]["mounts"]}
    plan, _ = dry_run(capsys)
    assert plan["browser"] is None
    plan, _ = dry_run(capsys, "--browser", "--browser-profile", str(tmp_path / "mine"))
    assert plan["browser"]["profile"] == {"kind": "dir", "where": str(tmp_path / "mine")}
    assert {m["container"]: m["host"] for m in plan["browser"]["mounts"]}["/sandbox-browser/profile"] == \
        str(tmp_path / "mine")


def test_the_agent_is_told_whether_it_may_drive_it():
    human = checked("--browser")
    env = s.agent_environment(human)
    assert env["SANDBOX_AI_BROWSER"] == "chromium" and env["SANDBOX_AI_BROWSER_CONTROL"] == "human"
    assert "SANDBOX_AI_BROWSER_CDP" not in env and "SANDBOX_AI_SERVICES" not in env
    agent = checked("--browser", "--browser-control", "agent")
    assert s.agent_environment(agent)["SANDBOX_AI_BROWSER_CDP"] == "http://127.0.0.1:9222"
    assert "SANDBOX_AI_BROWSER" not in s.agent_environment(start())


def test_record_and_starts_listing(tmp_path):
    st = load("starts_for_browser_tests", "sandbox/starts.py")
    a = checked("--browser", "--browser-control", "both")
    a.control_dir = tmp_path / "runs" / "claude-1234abcd"
    found = b.record(a, "agent-claude-1234abcd")
    assert found == {"kind": "chromium", "control": "both", "profile": "fresh",
                     "vnc": str(tmp_path / "runs" / "claude-1234abcd.browser-vnc" / "vnc.sock"),
                     "cdp": "http://127.0.0.1:9222", "bidi": None,
                     "container": "agent-claude-1234abcd-service-browser",
                     "tor": False, "opens": None, "host_ports": [], "workspaces": ["/work"],
                     "workspaces_why": None,
                     "workspace_mounts": [{"host": found["workspace_mounts"][0]["host"], "sandbox": "/work"}]}
    assert os.path.isabs(found["workspace_mounts"][0]["host"])
    assert st.record_browser({"browser": found}) == found
    # (a damaged mount entry is dropped, the rest kept; a record without the key stays as it is)
    assert st.record_browser({"browser": {**found, "workspace_mounts": [{"host": "rel", "sandbox": "/x"}, 3,
                                                                       {"host": "/h\n", "sandbox": "/w"},
                                                                       found["workspace_mounts"][0]]}}) == found
    assert "workspace_mounts" not in st.record_browser({"browser": {k: v for k, v in found.items()
                                                                    if k != "workspace_mounts"}})
    agent = checked("--browser", "--browser-control", "agent")
    agent.control_dir = a.control_dir
    assert b.record(agent, "pod")["vnc"] is None  # nothing for you to see: the app offers no Browser button
    for damaged in ({"browser": {"kind": "opera", "control": "human"}}, {"browser": "x"}, {},
                    {"browser": {"kind": "chromium", "control": "robot"}}):
        assert st.record_browser(damaged) is None
    odd = st.record_browser({"browser": {**found, "vnc": "relative/vnc.sock", "cdp": "http://evil:1"}})
    assert odd["vnc"] is None and odd["cdp"] is None


def test_a_start_with_the_browser(tmp_path, monkeypatch):
    """A real start (the pod replaced): the image checked before anything runs, the supervisor told to share the CA,
    run.json naming the browser and its socket, the agent told, the VNC folder made and removed with the run."""
    monkeypatch.setattr(s.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(s, "prepare_home", lambda *args: [])
    monkeypatch.setattr(s, "resolve_pod_hosts", lambda a, hosts: {host: ["203.0.113.5"] for host in hosts})
    prepared, seen = [], {}
    monkeypatch.setattr(b, "prepare", lambda a, l=None, run=None: prepared.append(a.browser_container["name"]))

    def run(a, session, home):
        seen["config"] = json.loads((session / "config.json").read_text())
        seen["browser.json"] = json.loads((session / "browser.json").read_text())
        seen["record"] = json.loads((a.control_dir / "run.json").read_text())
        seen["vnc"] = a.browser_vnc_dir
        seen["vnc_mode"] = oct(a.browser_vnc_dir.stat().st_mode & 0o777)
        return 0
    monkeypatch.setattr(s, "run_pod", run)
    work = tmp_path / "work"
    assert s.main(["claude", "--workspace", str(work), "--no-auth", "--no-tmux", "--no-keep", "--browser",
                   "--browser-control", "both"]) == 0
    assert prepared == ["browser"]
    assert seen["config"]["services"] == [{"name": "browser", "ready": 9222, "timeout": 90, "ca": True}]
    assert seen["config"]["env"]["SANDBOX_AI_BROWSER_CDP"] == "http://127.0.0.1:9222"
    assert seen["browser.json"] == {"kind": "chromium", "control": "both", "screen": "1280x800x24", "display": ":42",
                                    "screen_max": "2560x1600x24", "cdp_port": 9222, "profile": "fresh", "tor": False,
                                    "uid": 953, "workspaces": ["/work"]}
    assert seen["record"]["browser"]["vnc"] == str(seen["vnc"] / "vnc.sock") and seen["vnc_mode"] == "0o700"
    assert not seen["vnc"].exists()  # gone with the run
    with pytest.raises(ValueError, match="Podman backend"):
        s.main(["claude", "--workspace", str(work), "--backend", "bwrap", "--browser"])


def test_the_pod_gets_room_for_chromium(tmp_path):
    a = checked("--browser")
    a.kit_mounts = []
    create, _ = s.pod_commands(a, "agent-x", tmp_path, tmp_path)
    assert "--shm-size=1g" in create


def test_a_session_with_the_browser_waits_longer_for_its_start():
    se = load("sessions_for_browser_tests", "sandbox/sessions.py")
    assert se.services_wait(s.parse_args(["claude", "--browser"])) == 120
    assert se.services_wait(s.parse_args(["claude"])) == 0


# -- security modes, project files, presets --

def test_paranoid_refuses_the_browser_and_high_its_folder_for_the_agent(capsys, tmp_path, monkeypatch):
    (tmp_path / "work").mkdir()
    monkeypatch.chdir(tmp_path / "work")
    with pytest.raises(ValueError, match="paranoid"):
        s.main(["claude", "--dry-run", "--mode", "paranoid", "--browser"])
    capsys.readouterr()  # (a dry run's refusal with fixes: its plan as one JSON line - dead-end round R02)
    plan, _ = dry_run(capsys, "--mode", "high", "--browser")
    assert plan["browser"]["control"] == "human"
    plan, _ = dry_run(capsys, "--mode", "high", "--browser", "--browser-control", "agent")
    assert plan["browser"]["control"] == "agent"
    with pytest.raises(ValueError, match="folder of yours through its profile"):
        s.main(["claude", "--dry-run", "--mode", "high", "--browser", "--browser-control", "agent",
                "--browser-profile", str(tmp_path / "p")])
    capsys.readouterr()
    plan, _ = dry_run(capsys, "--mode", "high", "--browser", "--browser-profile", str(tmp_path / "p"))
    assert plan["browser"]["profile"]["kind"] == "dir"  # you drive it: your folder, your browser
    for option in ("--browser", "--browser-control", "--browser-profile"):
        assert option in s.MODES.WEAKENING_OPTIONS


# -- the image --

def test_the_containerfile_builds_sandbox_ais_browser():
    text = (ROOT / "sandbox" / "Containerfile.browser").read_text()
    assert "LABEL sandbox-ai.role=browser" in text and "ARG DEBIAN_IMAGE=docker.io/library/debian:bookworm-slim" in text
    for package in ("chromium", "firefox-esr", "xvfb", "x11vnc", "libnss3-tools", "python3", "util-linux"):
        assert f" {package}" in text
    assert '"Certificates": {"Install": ["/sandbox-browser/ca.pem"]}' in text
    assert 'ENTRYPOINT ["/usr/bin/python3", "-I", "/sandbox-browser/browser_runtime.py"]' in text
    assert "browser" in load("images_for_browser_tests", "sandbox/images.py").BUILD_TARGETS


def test_sandbox_ai_build_browser_pins_its_base_by_digest(tmp_path, monkeypatch):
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
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", "browser"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert calls[0][:2] == ["pull", "-q"] and calls[0][-1] == "docker.io/library/debian:bookworm-slim"
    build = next(c for c in calls if c[:1] == ["build"])
    assert "--pull=never" in build and f"DEBIAN_IMAGE=docker.io/library/debian@{digest}" in build
    assert build[build.index("--tag") + 1] == "localhost/sandbox-ai-browser:latest"
    assert "sandbox-ai.role=browser" in build and build[-1] == str(ROOT / "sandbox")
    assert build[build.index("--file") + 1] == str(ROOT / "sandbox" / "Containerfile.browser")
    # a base given is used as given
    log.unlink()
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", "browser", "--build-arg",
                             f"DEBIAN_IMAGE=docker.io/library/debian@{digest}"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert not any(c[:1] == ["pull"] for c in calls)
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", "--podman-url", "unix:///x", "browser"],
                            capture_output=True, text=True)
    assert result.returncode == 2 and "without --podman-url" in result.stderr


# -- the runtime in its container --

def test_chromium_command():
    cfg = {"kind": "chromium", "screen": "1280x800x24", "display": ":42", "cdp_port": None}
    argv = rt.chromium_command(cfg, Path("/tmp/home/profile"))
    assert argv[0] == "chromium" and "--user-data-dir=/tmp/home/profile" in argv and "--no-sandbox" in argv
    assert "--disable-dev-shm-usage" in argv and "--window-size=1280,800" in argv and argv[-1] == "about:blank"
    assert not any(word.startswith("--remote-debugging") for word in argv)  # human: no DevTools port at all
    argv = rt.chromium_command({**cfg, "cdp_port": 9222}, Path("/p"))
    assert "--remote-debugging-port=9222" in argv and "--remote-debugging-address=127.0.0.1" in argv


def test_firefox_command():
    argv = rt.command({"kind": "firefox", "screen": "1024x768x24", "cdp_port": None}, Path("/p"))
    assert argv[:3] == ["firefox-esr", "--profile", "/p"] and "-width" in argv and "1024" in argv
    assert not any("remote-debugging" in word for word in argv)


def test_trust_ca(tmp_path):
    calls = []
    assert rt.trust_ca({"kind": "chromium"}, tmp_path, tmp_path / "none.pem", calls.append) is False
    (tmp_path / "ca.pem").write_bytes(CA)
    assert rt.trust_ca({"kind": "chromium"}, tmp_path, tmp_path / "ca.pem",
                       lambda argv, **k: calls.append(argv)) is True
    assert calls[0][:2] == ["certutil", "-N"] and calls[1][:2] == ["certutil", "-A"] and "C,," in calls[1]
    assert f"sql:{tmp_path / '.pki' / 'nssdb'}" in calls[1]
    calls.clear()
    assert rt.trust_ca({"kind": "firefox"}, tmp_path, tmp_path / "ca.pem", calls.append) is True and calls == []


LISTED = """
Certificate Nickname                                         Trust Attributes
                                                             SSL,S/MIME,JAR/XPI

sandbox-ai session CA (this run only)                        CT,C,
My bank's own CA                                             CT,,
sandbox-ai session CA (this run only) #2                     CT,C,
"""


def test_a_kept_firefox_profile_keeps_no_ca_of_a_run(tmp_path):
    """Firefox's policy Certificates.Install adds the run's CA to the profile's own certificate database (cert9.db)
    for good: a profile kept with the session or in a folder of yours trusted every earlier run's CA (30 days each)
    at every later start - and in Firefox outside the sandbox, when the folder is one it uses. Before Firefox starts
    and once the run ends, every CA of sandbox-ai's runs leaves that database (certutil); nothing else of it."""
    profile = tmp_path / "profile"
    profile.mkdir()
    # (the second listing: certutil -D removes one certificate a time - one of that nickname is left, then none)
    calls, listed = [], [LISTED, LISTED.replace("sandbox-ai session CA (this run only) #2", "x"), "My bank's CA  CT,,"]

    def run(argv, **kwargs):
        calls.append(argv)
        out = listed.pop(0) if argv[1] == "-L" and listed else ""
        return subprocess.CompletedProcess(argv, 0, out, "")
    assert rt.forget_run_cas({"kind": "firefox", "profile": "fresh"}, profile, run) == 0 and calls == []
    assert rt.forget_run_cas({"kind": "firefox", "profile": "session"}, profile, run) == 0 and calls == []  # no db
    (profile / "cert9.db").write_bytes(b"")
    assert rt.forget_run_cas({"kind": "chromium", "profile": "session"}, profile, run) == 0 and calls == []
    assert rt.forget_run_cas({"kind": "firefox", "profile": "dir"}, profile, run) == 3
    deleted = [argv[argv.index("-n") + 1] for argv in calls if argv[1] == "-D"]
    assert deleted == ["sandbox-ai session CA (this run only)", "sandbox-ai session CA (this run only) #2",
                       "sandbox-ai session CA (this run only)"]
    assert [argv[1] for argv in calls].count("-L") == 3  # listed until none of them is left
    assert all(argv[0] == "certutil" and f"sql:{profile}" in argv for argv in calls)
    assert not any("My bank" in " ".join(argv) for argv in calls)

    def broken(argv, **kwargs):
        raise OSError("no certutil")
    assert rt.forget_run_cas({"kind": "firefox", "profile": "dir"}, profile, broken) == 0  # (said, never fatal)


def test_the_runtime_forgets_the_run_cas_of_a_kept_firefox_profile_before_and_after(tmp_path, monkeypatch):
    mount = tmp_path / "mount"
    (mount / "vnc").mkdir(parents=True)
    (mount / "profile").mkdir()
    (mount / "config.json").write_text(json.dumps({"kind": "firefox", "control": "human", "screen": "800x600x24",
                                                   "display": ":42", "cdp_port": None, "profile": "session"}))
    events = []

    class Process:
        def poll(self):
            return None

    class Runtime:
        VNC_DIR = None

        @staticmethod
        def start_gui(cfg):
            return [Process(), Process()]

        @staticmethod
        def prove_display(display):  # (runtime.prove_display: the display's name is the runtime's)
            return True

        @staticmethod
        def stop_process(process):
            events.append("stop")
    handlers = {}
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))
    monkeypatch.setattr(rt, "forget_run_cas", lambda cfg, profile, *a, **k: events.append(("forget", profile)) or 0)

    def popen(argv, **kwargs):
        events.append("browser")
        return Process()
    assert rt.main(mount, tmp_path / "home", Runtime, popen, lambda _: handlers[signal.SIGTERM]()) == 0
    assert events == [("forget", mount / "profile"), "browser", "stop", "stop", "stop", ("forget", mount / "profile")]


def test_clear_locks_and_restarts(tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()
    for name in ("SingletonLock", "SingletonSocket", "Default"):
        (profile / name).symlink_to("elsewhere-1234") if name != "Default" else (profile / name).mkdir()
    rt.clear_locks("chromium", profile)
    assert sorted(p.name for p in profile.iterdir()) == ["Default"]
    now = [0.0]
    restarts = rt.Restarts(limit=2, window=10, clock=lambda: now[0])
    assert restarts.allowed() and restarts.allowed() and not restarts.allowed()
    now[0] = 100.0
    assert restarts.allowed()  # an old burst no longer counts


def test_runtime_main_starts_display_then_browser_and_stops_on_sigterm(tmp_path, monkeypatch):
    mount = tmp_path / "mount"
    (mount / "vnc").mkdir(parents=True)
    (mount / "config.json").write_text(json.dumps({"kind": "chromium", "control": "human", "screen": "800x600x24",
                                                   "display": ":42", "cdp_port": None, "profile": "fresh"}))
    events, stopped = [], []

    class Process:
        def __init__(self, name):
            self.name = name

        def poll(self):
            return None

    class Runtime:
        VNC_DIR = None

        @staticmethod
        def start_gui(cfg):
            events.append(("gui", cfg["private"], cfg["selection"], str(Runtime.VNC_DIR)))
            return [Process("xvfb"), Process("x11vnc")]

        @staticmethod
        def prove_display(display):  # (runtime.prove_display: the display's name is the runtime's)
            return True

        @staticmethod
        def stop_process(process):
            stopped.append(process.name)
    handlers = {}
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))

    def popen(argv, **kwargs):
        events.append(("browser", *argv[:len(rt.DROP_ALL) + 1]))
        return Process("browser")

    def sleep(_):
        handlers[signal.SIGTERM]()  # the run ends
    assert rt.main(mount, tmp_path / "home", Runtime, popen, sleep) == 0
    # (as the pod's root - no user of its own in its configuration - without any capability: setpriv, DROP_ALL)
    assert events == [("gui", True, True, str(mount / "vnc")), ("browser", *rt.DROP_ALL, "chromium")]
    assert stopped == ["browser", "x11vnc", "xvfb"]
    assert (tmp_path / "home" / "profile").is_dir()  # fresh: in HOME, a tmpfs of its container
    (mount / "config.json").write_text(json.dumps({"kind": "opera"}))
    assert rt.main(mount, tmp_path / "home", Runtime, popen, sleep) == 2


@pytest.mark.parametrize("kind", ["firefox", "chromium"])
def test_the_browser_keeps_its_shared_memory_out_of_the_pods_dev_shm(tmp_path, kind):
    """The pod shares its IPC namespace - and with it its /dev/shm - with the agent's container. Chromium keeps its
    shared memory in /tmp (--disable-dev-shm-usage); Firefox has no such switch: what it puts in /dev/shm (POSIX shared
    memory where memfd is not there, named semaphores) - pages, what you type - the agent could read and change. The
    browser's container gets a /dev/shm of its own (a tmpfs, nothing executable), whichever browser it runs."""
    a = checked("--browser", kind)
    a.control_dir = tmp_path / "runs" / "claude-1234abcd"
    a.control_dir.mkdir(parents=True)
    argv, _ = b.create_command(a, "pod", a.browser_container, tmp_path, s, set())
    shm = [argv[index + 1] for index, flag in enumerate(argv[:-1]) if flag == "--tmpfs"
           and argv[index + 1].startswith("/dev/shm:")]
    assert len(shm) == 1, argv
    assert {"rw", "nosuid", "nodev", "noexec"} <= set(shm[0].split(":", 1)[1].split(","))
    assert "size=512m" in shm[0]


# -- review 2026-12-02 r4-7 ----------------------------------------------------------------------------------------

def test_a_lock_of_a_live_browser_is_left_a_stale_one_is_cleared(tmp_path, monkeypatch):
    """review 2026-12-02 r4-7: clear_locks removed Firefox's lock files without a look: a Firefox of yours that uses the
    same kept profile folder lost its lock and a second one opened the profile. A lock names its owner (IP:+PID,
    host-PID): one whose process is a live browser stays."""
    profile = tmp_path / "profile"
    profile.mkdir()

    def lock(target):
        for name in ("lock", ".parentlock"):
            (profile / name).unlink(missing_ok=True)
        (profile / "lock").symlink_to(target)
        (profile / ".parentlock").write_text("")
    live = {4242: "firefox-esr"}
    monkeypatch.setattr(rt, "browser_process_name", lambda pid: live.get(pid))
    lock("127.0.0.1:+4242")
    assert rt.clear_locks("firefox", profile) == ["lock"], "a live Firefox holds it"
    assert (profile / "lock").is_symlink() and (profile / ".parentlock").exists()
    lock("127.0.0.1:+4343")  # (no such process: stale)
    assert rt.clear_locks("firefox", profile) == []
    assert not (profile / "lock").is_symlink() and not (profile / ".parentlock").exists()
    live[5000] = None  # (a process of that number that is no browser: the number was reused)
    lock("10.0.0.2:+5000")
    assert rt.clear_locks("firefox", profile) == []
    assert not (profile / "lock").is_symlink()
    lock("not-a-lock")  # (no owner told: as before, cleared)
    assert rt.clear_locks("firefox", profile) == []
    # the real probe: this very process is no browser; a number nobody has is none
    monkeypatch.undo()
    assert rt.browser_process_name(2 ** 22 + 12345) is None and rt.browser_process_name(os.getpid()) is None


def test_the_profile_folders_chmod_is_said_and_never_follows_a_link_at_its_end(tmp_path):
    """review 2026-12-02 r4-7: --browser-profile DIR was chmodded 0700 following a link at its end, and the start did
    not say it changed the folder's mode."""
    real = tmp_path / "real"
    real.mkdir(mode=0o755)
    real.chmod(0o755)
    link = tmp_path / "link"
    link.symlink_to(real)
    a = start("--browser", "--browser-profile", str(link), "--workspace", str(tmp_path / "work"))
    a.control_dir = tmp_path / "run" / "claude-1234abcd"
    a.control_dir.parent.mkdir()
    b.prepare_folders(a, s.launcher_namespace())
    assert oct(real.stat().st_mode & 0o777) == "0o755", "the link's target was not touched"
    note = " ".join(b.profile_folder_notes(a))
    assert str(link) in note and "0700" in note and "link" in note
    plain = tmp_path / "plain"
    plain.mkdir(mode=0o755)
    plain.chmod(0o755)
    c = start("--browser", "--browser-profile", str(plain), "--workspace", str(tmp_path / "work"))
    c.control_dir = a.control_dir
    b.prepare_folders(c, s.launcher_namespace())
    assert oct(plain.stat().st_mode & 0o777) == "0o700"
    assert "0700" in " ".join(b.profile_folder_notes(c))
    assert b.profile_folder_notes(start("--browser")) == []


def test_the_run_cas_are_forgotten_on_the_host_when_the_run_ended_without_the_runtime(tmp_path, monkeypatch):
    """review 2026-12-02 r4-7: forget_run_cas ran only on the container's clean exit - a killed container left the run's
    CA in a kept Firefox profile. The launcher's own cleanup does it too, where certutil is on the host."""
    profile = tmp_path / "profile"
    profile.mkdir()
    (profile / "cert9.db").write_bytes(b"")
    a = start("--browser", "firefox", "--browser-profile", str(profile), "--workspace", str(tmp_path / "work"))
    calls = []
    monkeypatch.setattr(b.shutil, "which", lambda name: "/usr/bin/certutil")

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, LISTED if argv[1] == "-L" and not calls[:-1] else "", "")
    assert b.forget_run_cas_on_host(a, s.launcher_namespace(), run=run) == 2
    assert calls and all(f"sql:{profile}" in argv for argv in calls)
    calls.clear()
    monkeypatch.setattr(b.shutil, "which", lambda name: None)
    assert b.forget_run_cas_on_host(a, s.launcher_namespace(), run=run) == 0 and calls == []  # (no certutil here)
    monkeypatch.setattr(b.shutil, "which", lambda name: "/usr/bin/certutil")
    assert b.forget_run_cas_on_host(start("--browser", "chromium", "--browser-profile", str(profile)),
                                    s.launcher_namespace(), run=run) == 0 and calls == []
    assert b.forget_run_cas_on_host(start("--browser", "firefox"), s.launcher_namespace(), run=run) == 0


# -- the session browser's own background traffic (review D, finding D5) -------------------------------------------
# Chromium called out by itself - clients2.google.com:80 (network time), passwordsleakcheck-pa.googleapis.com,
# variations, extension updates, update.googleapis.com, accounts.google.com - and every call was an approval question.

NEW_CHROMIUM_POLICIES = {"BrowserNetworkTimeQueriesEnabled": False, "PasswordLeakDetectionEnabled": False,
                         "ChromeVariations": 2, "ExtensionInstallBlocklist": ["*"], "BrowserSignin": 0,
                         "SyncDisabled": True, "ComponentUpdatesEnabled": False}


def containerfile_policy(path):
    """The JSON the Containerfile's printf writes to PATH (its single-quoted parts, joined)."""
    import re
    text = (ROOT / "sandbox" / "Containerfile.browser").read_text()
    head, _, _ = text.partition(f"> {path}")
    command = head.rpartition("printf '%s\\n'")[2]
    return json.loads(" ".join(re.findall(r"'([^']*)'", command)))


def test_chromium_gets_its_policies_at_every_start_without_a_new_image(tmp_path):
    """The policies are mounted from the session folder at every start (a file of its own in Chromium's managed policy
    folder): an image built before them gets them too. They hold all of the image's own, and the new ones."""
    a = checked("--browser")
    a.control_dir = tmp_path / "runs" / "claude-1234abcd"
    a.control_dir.mkdir(parents=True)
    argv, _ = b.create_command(a, "pod", a.browser_container, tmp_path, s, set())
    joined = " ".join(argv)
    assert f"src={tmp_path}/{b.POLICY_FILE},dst={b.POLICY_MOUNT},ro" in joined
    assert b.POLICY_MOUNT.startswith("/etc/chromium/policies/managed/") and b.POLICY_MOUNT.endswith(".json")
    policies = json.loads((tmp_path / b.POLICY_FILE).read_text())
    assert policies == b.CHROMIUM_POLICIES and (tmp_path / b.POLICY_FILE).stat().st_mode & 0o777 == 0o644
    for name, value in NEW_CHROMIUM_POLICIES.items():
        assert policies[name] == value, name
    image = containerfile_policy("/etc/chromium/policies/managed/sandbox-ai.json")
    assert {**image, **policies} == policies  # (the image's own, the same values: no conflict between the two files)
    assert image == policies  # a new build carries them too
    # Firefox (its own preferences, user.js) and Tor Browser (its own image) get no Chromium policy.
    other = checked("--browser", "firefox")
    other.control_dir = a.control_dir
    (tmp_path / "firefox").mkdir()
    argv, _ = b.create_command(other, "pod", other.browser_container, tmp_path / "firefox", s, set())
    assert "/etc/chromium/policies" not in " ".join(argv) and not (tmp_path / "firefox" / b.POLICY_FILE).exists()


def test_chromium_turns_its_network_time_off_by_flag_too():
    argv = rt.chromium_command({"kind": "chromium", "screen": "1280x800x24", "display": ":42"}, Path("/p"))
    features = next(word for word in argv if word.startswith("--disable-features="))
    assert "NetworkTimeServiceQuerying" in features.split("=", 1)[1].split(",")


def test_firefox_installs_and_updates_no_extension_and_checks_no_breach():
    prefs = rt.firefox_prefs({})
    for name, value in {"extensions.update.enabled": False, "extensions.update.autoUpdateDefault": False,
                        "xpinstall.enabled": False, "signon.management.page.breach-alerts.enabled": False,
                        "extensions.getAddons.showPane": False,
                        "extensions.htmlaboutaddons.recommendations.enabled": False}.items():
        assert prefs[name] == value, name
    policies = containerfile_policy("/usr/lib/firefox-esr/distribution/policies.json")["policies"]
    assert policies["ExtensionSettings"] == {"*": {"installation_mode": "blocked"}}
    assert policies["ExtensionUpdate"] is False


# -- the browser as a user of its own (review D, finding D2) --------------------------------------------------------
# Its container shares only the pod's network with the agent: the supervisor sees its sockets in /proc/net, never
# its processes, and its user was root like the agent's - every lookup of the browser's was "a process not
# identified (... ended ...)". Chromium and Firefox with a fresh profile now run as a user of their own (BROWSER_UID),
# which the supervisor names "the session's browser". A kept profile (session, a folder of yours) stays the pod's root:
# its files are yours on the host, which another user's could not be. Tor Browser is unchanged (its own group).

CAPS_FOR_OWN_USER = ["--cap-add=SETUID", "--cap-add=SETGID", "--cap-add=SETPCAP", "--cap-add=KILL"]


def test_the_browsers_user_is_the_same_everywhere():
    runtime = load("runtime_for_browser_uid", "sandbox/runtime.py")
    assert b.BROWSER_UID == rt.BROWSER_UID == runtime.BROWSER_UID == 953
    assert b.BROWSER_UID in s.nested_reserved_ids()
    assert sv.reserved_uids(s)[b.BROWSER_UID] == "the session browser's"


@pytest.mark.parametrize("options, own", [
    (["--browser"], True), (["--browser", "firefox"], True),
    (["--browser", "chromium", "--browser-profile", "session"], False), (["--browser", "firefox", "--browser-profile", "DIR"], False),
])
def test_a_fresh_chromium_or_firefox_runs_as_its_own_user_a_kept_profile_as_the_pods_root(tmp_path, options, own):
    options = [str(tmp_path / "profile") if word == "DIR" else word for word in options]
    a = checked(*options, keep=True)
    a.control_dir = tmp_path / "runs" / "claude-1234abcd"
    a.control_dir.mkdir(parents=True)
    argv, _ = b.create_command(a, "pod", a.browser_container, tmp_path, s, set())
    assert argv[argv.index("--user") + 1] == "0:0"  # (its runtime: the VNC folder and a kept profile stay yours)
    added = [word for word in argv if word.startswith("--cap-add")]
    assert "--cap-drop=ALL" in argv and "--security-opt=no-new-privileges" in argv
    if own:
        # Its runtime becomes the browser's user for the browser alone (setuid, setgid), signals it (kill), and drops
        # every capability of the display's processes (setpcap: setpriv --bounding-set=-all, as the supervisor's).
        assert added == CAPS_FOR_OWN_USER and b.config(a)["uid"] == b.BROWSER_UID
        assert b.plan(a, s)["user"] == "0:0" and b.plan(a, s)["browser_user"] == b.BROWSER_UID
    else:
        assert added == [] and "uid" not in b.config(a) and b.plan(a, s)["browser_user"] is None


def test_tor_browser_keeps_its_group_and_no_capability(tmp_path):
    a = checked("--browser", "torbrowser", tor=True)
    a.control_dir = tmp_path / "runs" / "claude-1234abcd"
    a.control_dir.mkdir(parents=True)
    argv, _ = b.create_command(a, "pod", a.browser_container, tmp_path, s, set())
    assert not any(word.startswith("--cap-add") for word in argv) and "uid" not in b.config(a)


class OwnUserRuntime:
    """runtime.py's display for the runtime's main(): started, proven, stopped - recorded."""
    VNC_DIR = None
    stopped = []

    class Process:
        def __init__(self, name):
            self.name = name

        def poll(self):
            return None

    @classmethod
    def start_gui(cls, cfg):
        return [cls.Process("xvfb"), cls.Process("x11vnc")]

    @staticmethod
    def prove_display(display):
        return True

    @classmethod
    def stop_process(cls, process):
        cls.stopped.append(process.name)


def own_user_mount(tmp_path, kind="chromium", profile="fresh"):
    mount = tmp_path / "mount"
    (mount / "vnc").mkdir(parents=True)
    (mount / "config.json").write_text(json.dumps({"kind": kind, "control": "human", "screen": "800x600x24",
                                                   "display": ":42", "cdp_port": None, "profile": profile,
                                                   "uid": 953}))
    return mount


@pytest.mark.parametrize("kind", ["chromium", "firefox"])
def test_the_runtime_starts_the_browser_as_its_own_user_prepared_by_that_user(tmp_path, monkeypatch, kind):
    mount = own_user_mount(tmp_path, kind)
    handlers, started, switched = {}, [], []
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))

    def popen(argv, **kwargs):
        started.append((argv, kwargs))
        kwargs["preexec_fn"]()  # (in the child, before the browser runs: becomes its user, then prepares its profile)
        return OwnUserRuntime.Process("browser")
    browser_home = tmp_path / "browser"
    assert rt.main(mount, tmp_path / "home", OwnUserRuntime, popen, lambda _: handlers[signal.SIGTERM](),
                   browser_home=browser_home, capable=lambda: True, switch=switched.append) == 0
    (argv, kwargs), = started
    assert switched == [953]  # its user, taken in the child before anything of it ran
    assert kwargs["env"]["HOME"] == str(browser_home) and kwargs["env"]["XDG_RUNTIME_DIR"] == str(browser_home)
    profile = browser_home / "profile"
    assert (f"--user-data-dir={profile}" in argv) if kind == "chromium" else (argv[argv.index("--profile") + 1]
                                                                              == str(profile))
    # Its profile was made and its settings written by the child (as the browser's user), not by the runtime (root).
    assert (profile / ("Local State" if kind == "chromium" else "user.js")).is_file()
    assert not (tmp_path / "home" / "profile").exists()


def test_without_the_capabilities_it_runs_as_root_as_before(tmp_path, monkeypatch, capsys):
    """A container made by an older sandbox-ai (no capability to change its user) runs the browser as the pod's root,
    and says so: never no browser."""
    mount = own_user_mount(tmp_path)
    handlers, started = {}, []
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))

    def popen(argv, **kwargs):
        started.append((argv, kwargs))
        return OwnUserRuntime.Process("browser")
    assert rt.main(mount, tmp_path / "home", OwnUserRuntime, popen, lambda _: handlers[signal.SIGTERM](),
                   browser_home=tmp_path / "browser", capable=lambda: False, switch=lambda uid: 1 / 0) == 0
    (argv, kwargs), = started
    assert "preexec_fn" not in kwargs and f"--user-data-dir={tmp_path / 'home' / 'profile'}" in argv
    assert "runs as the pod's root" in capsys.readouterr().err


def test_a_browser_that_cannot_become_its_user_starts_as_root_instead(tmp_path, monkeypatch, capsys):
    """Its user not to be had after all (the child could not take it): the browser starts again as root with a profile
    of root's - it never stays away."""
    mount = own_user_mount(tmp_path)
    handlers, started = {}, []
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))
    ticks = []

    def popen(argv, **kwargs):
        started.append((argv, kwargs))
        if "preexec_fn" in kwargs:
            raise subprocess.SubprocessError("Exception occurred in preexec_fn.")
        return OwnUserRuntime.Process("browser")

    def sleep(_):
        ticks.append(1)
        if len(ticks) > 2:
            handlers[signal.SIGTERM]()
    assert rt.main(mount, tmp_path / "home", OwnUserRuntime, popen, sleep, browser_home=tmp_path / "browser",
                   capable=lambda: True, switch=lambda uid: None) == 0
    assert len(started) == 2 and "preexec_fn" in started[0][1] and "preexec_fn" not in started[1][1]
    assert f"--user-data-dir={tmp_path / 'home' / 'profile'}" in started[1][0]
    assert "as the pod's root" in capsys.readouterr().err


# A browser run as the pod's root keeps none of its container's capabilities (review round 2, R2 #2): the container of
# a browser of its own user carries SETUID, SETGID, SETPCAP and KILL for its runtime; a root process keeps them across
# execve (its bounding set is those four), so a --no-sandbox browser the agent drives could have become the proxy's,
# the QUIC gateway's or tor's user, whose sockets the pod's firewall lets past. Every root browser - the fallback, a
# kept profile, Tor Browser, Chromium handing a URL over - starts through runtime.DROP_ALL as Xvfb and x11vnc do, the
# runtime itself drops its own capabilities once its browser runs as root (it needs none then), and the fallback is
# said in the display's state, where the app and `sandbox-ai browser status` read it.

def root_fallback(tmp_path, monkeypatch, capable=True, kind="chromium", profile="fresh", url=None, mount=None):
    """rt.main with a child that cannot take the browser's user (CAPABLE: the container has the capabilities): what
    popen started [(argv, kwargs)] and how often the runtime dropped its capabilities."""
    mount = mount or own_user_mount(tmp_path, kind, profile)
    handlers, started, ticks, dropped = {}, [], [], []
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))
    monkeypatch.setattr(rt, "TOR_BROWSER_DIR", tmp_path / "tor-browser")

    def popen(argv, **kwargs):
        started.append((argv, kwargs))
        if "preexec_fn" in kwargs:
            raise subprocess.SubprocessError("Exception occurred in preexec_fn.")  # setresuid(953) refused
        return OwnUserRuntime.Process("browser")

    def sleep(_):
        ticks.append(1)
        if len(ticks) == 1 and url:
            (mount / "vnc" / rt.OPEN_REQUEST).write_text(url)
        if len(ticks) > 2:
            handlers[signal.SIGTERM]()
    assert rt.main(mount, tmp_path / "home", OwnUserRuntime, popen, sleep, browser_home=tmp_path / "browser",
                   capable=lambda: capable, switch=lambda uid: None, drop=lambda: dropped.append(True)) == 0
    return started, dropped


def test_the_browser_that_falls_back_to_root_starts_without_any_capability_and_says_so(tmp_path, monkeypatch,
                                                                                        capsys):
    started, dropped = root_fallback(tmp_path, monkeypatch)
    (own_argv, own_kwargs), (argv, kwargs) = started
    assert "preexec_fn" in own_kwargs and own_argv[:1] == ["chromium"]  # (its own user: the child's switch, no setpriv)
    assert argv[:len(rt.DROP_ALL)] == rt.DROP_ALL and argv[len(rt.DROP_ALL)] == "chromium"
    assert "preexec_fn" not in kwargs and f"--user-data-dir={tmp_path / 'home' / 'profile'}" in argv
    assert dropped == [True]  # (the runtime needs none once its browser runs as root)
    state = json.loads((tmp_path / "mount" / "vnc" / rt.DISPLAY_STATE).read_text())
    assert "could not run as its own user" in state["root"]
    shown = b.display_state(tmp_path / "mount" / "vnc")
    assert "could not run as its own user" in shown["root"] and shown["size"] == [800, 600]
    assert "as the pod's root" in capsys.readouterr().err


def test_a_container_without_the_capabilities_runs_its_root_browser_without_any_either_and_says_so(tmp_path,
                                                                                                   monkeypatch):
    started, dropped = root_fallback(tmp_path, monkeypatch, capable=False)
    (argv, kwargs), = started
    assert argv[:len(rt.DROP_ALL)] == rt.DROP_ALL and "preexec_fn" not in kwargs and dropped == [True]
    assert "made by an older sandbox-ai" in b.display_state(tmp_path / "mount" / "vnc")["root"]


def test_chromium_of_root_hands_a_url_over_without_any_capability(tmp_path, monkeypatch):
    started, _ = root_fallback(tmp_path, monkeypatch, url="https://example.org/")
    handed = [argv for argv, _ in started if argv[-1] == "https://example.org/"]
    assert handed and all(argv[:len(rt.DROP_ALL)] == rt.DROP_ALL for argv in handed)


@pytest.mark.parametrize("kind, profile", [("chromium", "session"), ("firefox", "dir"), ("torbrowser", "fresh")])
def test_a_browser_that_runs_as_root_by_its_kind_starts_without_any_capability(tmp_path, monkeypatch, kind, profile):
    """A kept profile and Tor Browser run as the pod's root by design (no user of their own was asked for): through
    DROP_ALL too, with Tor Browser's own folder and environment kept - and nothing said, nothing fell back."""
    mount = own_user_mount(tmp_path, kind, profile)
    (mount / "profile").mkdir()
    started, dropped = root_fallback(tmp_path, monkeypatch, kind=kind, profile=profile, mount=mount)
    (argv, kwargs), = started
    assert argv[:len(rt.DROP_ALL)] == rt.DROP_ALL and "preexec_fn" not in kwargs and dropped == [True]
    if kind == "torbrowser":
        assert kwargs["cwd"] == str(tmp_path / "tor-browser") and kwargs["env"]["TOR_PROVIDER"] == "none"
    assert b.display_state(mount / "vnc")["root"] is None


def test_a_browser_of_its_own_user_keeps_the_runtimes_capabilities_for_its_restarts(tmp_path, monkeypatch):
    """Its own user: the runtime keeps SETUID, SETGID (each start's child takes the user), KILL (it stops the browser)
    and SETPCAP (Xvfb's and x11vnc's setpriv at a restart of the display) - nothing dropped, nothing said."""
    mount = own_user_mount(tmp_path)
    handlers, started, dropped = {}, [], []
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))

    def popen(argv, **kwargs):
        started.append(argv)
        return OwnUserRuntime.Process("browser")
    assert rt.main(mount, tmp_path / "home", OwnUserRuntime, popen, lambda _: handlers[signal.SIGTERM](),
                   browser_home=tmp_path / "browser", capable=lambda: True, switch=lambda uid: None,
                   drop=lambda: dropped.append(True)) == 0
    assert started[0][:1] == ["chromium"] and dropped == []
    assert b.display_state(mount / "vnc")["root"] is None


def test_the_runtimes_drop_is_pid1s_beside_it_and_a_failure_is_said_never_fatal(tmp_path, monkeypatch, capsys):
    """The runtime's own drop (the container's start passes none: main's default) is pid1.drop_capabilities of the
    pid1.py mounted beside it; one that fails leaves the browser started all the same."""
    mount = own_user_mount(tmp_path, profile="session")
    (mount / "profile").mkdir()
    (mount / "pid1.py").write_text(f"def drop_capabilities():\n    open({str(tmp_path / 'dropped')!r}, 'w').close()\n")
    handlers, started = {}, []
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))

    def popen(argv, **kwargs):
        started.append(argv)
        return OwnUserRuntime.Process("browser")
    assert rt.main(mount, tmp_path / "home", OwnUserRuntime, popen, lambda _: handlers[signal.SIGTERM]()) == 0
    assert (tmp_path / "dropped").exists() and started[0][:len(rt.DROP_ALL)] == rt.DROP_ALL
    (mount / "pid1.py").write_text("def drop_capabilities():\n    raise OSError(1, 'Operation not permitted')\n")
    assert rt.main(mount, tmp_path / "home", OwnUserRuntime, popen, lambda _: handlers[signal.SIGTERM]()) == 0
    assert "keeps its capabilities" in capsys.readouterr().err and len(started) == 2


def test_the_browsers_drop_all_is_the_supervisors():
    assert rt.DROP_ALL == s.RUNTIME.DROP_ALL


@pytest.mark.parametrize("profile", ["session", "dir"])
def test_a_kept_profile_runs_as_root_even_when_asked(tmp_path, monkeypatch, profile):
    mount = own_user_mount(tmp_path, profile=profile)
    (mount / "profile").mkdir()
    handlers, started = {}, []
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))

    def popen(argv, **kwargs):
        started.append((argv, kwargs))
        return OwnUserRuntime.Process("browser")
    assert rt.main(mount, tmp_path / "home", OwnUserRuntime, popen, lambda _: handlers[signal.SIGTERM](),
                   browser_home=tmp_path / "browser", capable=lambda: True, switch=lambda uid: 1 / 0) == 0
    (argv, kwargs), = started
    assert "preexec_fn" not in kwargs and f"--user-data-dir={mount / 'profile'}" in argv


def test_capable_reads_the_runtimes_own_capabilities(tmp_path):
    status = tmp_path / "status"
    status.write_text("Name:\tpython3\nCapEff:\t00000000000001e0\n")  # setuid, setgid, setpcap, kill
    assert rt.can_become(status) is True
    status.write_text("Name:\tpython3\nCapEff:\t00000000000000c0\n")  # setuid, setgid: no kill
    assert rt.can_become(status) is False
    status.write_text("Name:\tpython3\nCapEff:\t0000000000000000\n")
    assert rt.can_become(status) is False
    assert rt.can_become(tmp_path / "absent") is False


def test_the_switch_takes_every_id_and_no_group(monkeypatch):
    calls = []
    monkeypatch.setattr(rt.os, "setgroups", lambda groups: calls.append(("groups", groups)))
    monkeypatch.setattr(rt.os, "setresgid", lambda *ids: calls.append(("gid", ids)))
    monkeypatch.setattr(rt.os, "setresuid", lambda *ids: calls.append(("uid", ids)))
    monkeypatch.setattr(rt.os, "umask", lambda mask: calls.append(("umask", mask)))
    rt.switch_user(953)
    assert calls == [("groups", []), ("gid", (953, 953, 953)), ("uid", (953, 953, 953)), ("umask", 0o077)]


def test_a_url_handed_to_chromium_of_its_own_user_is_handed_as_that_user(tmp_path, monkeypatch):
    """Chromium's second start hands a URL to the running one through its profile's singleton socket: as root it could
    not reach that profile of another user's (0700), so it runs as the browser's user too (without preparing it)."""
    mount = own_user_mount(tmp_path)
    handlers, started, switched = {}, [], []
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))
    monkeypatch.setattr(rt, "prepare_own", lambda *args: started.append("prepared"))

    def popen(argv, **kwargs):
        started.append(argv[-1])
        kwargs["preexec_fn"]()
        return OwnUserRuntime.Process("browser")
    ticks = []

    def sleep(_):
        ticks.append(1)
        if len(ticks) == 1:  # (once it runs: a URL to open)
            (mount / "vnc" / rt.OPEN_REQUEST).write_text("https://example.org/")
        else:
            handlers[signal.SIGTERM]()
    assert rt.main(mount, tmp_path / "home", OwnUserRuntime, popen, sleep, browser_home=tmp_path / "browser",
                   capable=lambda: True, switch=switched.append) == 0
    # its first start (prepared by its user), then the URL handed over (its user too, nothing prepared)
    assert started == ["about:blank", "prepared", "https://example.org/"] and switched == [953, 953]


@pytest.mark.skipif(rt.can_become(), reason="this process may change its user: the switch would succeed")
def test_a_switch_that_is_refused_is_the_subprocess_error_the_runtime_falls_back_on():
    """What the runtime catches (test_a_browser_that_cannot_become_its_user_starts_as_root_instead) is what a real
    popen raises when the child may not take the browser's user."""
    with pytest.raises(subprocess.SubprocessError):
        subprocess.Popen(["true"], preexec_fn=rt.as_browser(rt.BROWSER_UID), stdin=subprocess.DEVNULL)


def test_a_profile_its_user_could_not_prepare_starts_no_browser_without_its_settings(monkeypatch, capsys):
    ended = []

    class Ended(Exception):
        pass

    def exit_(code):
        ended.append(code)
        raise Ended
    monkeypatch.setattr(rt.os, "_exit", exit_)

    def prepare():
        raise OSError("read-only file system")
    with pytest.raises(Ended):
        rt.as_browser(953, prepare, switch=lambda uid: None)()
    assert ended == [rt.PREPARE_FAILED] and "could not be prepared (read-only file system)" in capsys.readouterr().err


def ending_runtime(events):
    """runtime.py's display for main(): it stays up; its processes stopped are recorded."""
    class Process:
        returncode = None

        def poll(self):
            return None

    class Runtime:
        VNC_DIR = None

        @staticmethod
        def start_gui(cfg):
            return [Process(), Process()]

        @staticmethod
        def prove_display(display):
            return True

        @staticmethod
        def stop_process(process):
            events.append("stop")
    return Runtime


def test_a_browser_that_ends_is_said_and_its_display_state_says_why_it_was_not_started_again(tmp_path, monkeypatch,
                                                                                             capsys):
    """The user's report (0.2.85, 2026-12-21): the browser's window was there briefly and closed, no error anywhere.
    Each end of the browser is said (its exit status or signal) and kept in the display's state; once it ended too
    often the state says why it is not started again - `sandbox-ai browser status` and the app's view read it."""
    mount = tmp_path / "mount"
    (mount / "vnc").mkdir(parents=True)
    (mount / "config.json").write_text(json.dumps({"kind": "chromium", "control": "human", "screen": "800x600x24",
                                                   "display": ":42", "cdp_port": None, "profile": "fresh"}))
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: None)
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))
    monkeypatch.setattr(rt, "RESTARTS", 3)
    events = []

    class Crashing:
        returncode = -signal.SIGSEGV

        def poll(self):
            return self.returncode

    def popen(argv, **kwargs):
        events.append("browser")
        return Crashing()
    assert rt.main(mount, tmp_path / "home", ending_runtime(events), popen, lambda _: None) == 1
    assert events.count("browser") == 4  # (its first start and RESTARTS more)
    err = capsys.readouterr().err
    assert err.count("sandbox-ai browser: it ended (signal SIGSEGV); started again") == 3
    assert "sandbox-ai browser: it ended (signal SIGSEGV) 4 times within 10 minutes; not started again" in err
    state = json.loads((mount / "vnc" / rt.DISPLAY_STATE).read_text())
    assert state["ended"] == {"why": "signal SIGSEGV", "count": 4}
    assert state["gone"] == "it ended (signal SIGSEGV) 4 times within 10 minutes; not started again"
    shown = b.display_state(mount / "vnc")
    assert shown["gone"] == state["gone"] and shown["ended"] == {"why": "signal SIGSEGV", "count": 4}
    assert rt.ended_why(0) == "its window was closed" and rt.ended_why(1) == "exit status 1"
    assert rt.ended_why(-200) == "signal 200"


def test_firefox_runs_without_its_user_namespace_sandbox_which_crashed_every_tab(tmp_path, monkeypatch):
    """Live on podman machine (2026-12-21): Firefox's content processes died at once ("Sandbox: chroot: EPERM" as its
    own user, "writing /proc/self/uid_map: EPERM" as root) - every tab "Gah. Your tab just crashed". With
    MOZ_ASSUME_USER_NS=0 its sandbox keeps seccomp and needs no user namespace: the page renders."""
    for kind in ("firefox", "torbrowser", "chromium"):
        mount = tmp_path / kind
        (mount / "vnc").mkdir(parents=True)
        (mount / "config.json").write_text(json.dumps({"kind": kind, "control": "human", "screen": "800x600x24",
                                                       "display": ":42", "cdp_port": None, "profile": "fresh"}))
        handlers, seen = {}, []
        monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
        monkeypatch.setattr(rt.os, "environ", {k: v for k, v in os.environ.items() if k != "MOZ_ASSUME_USER_NS"})
        monkeypatch.setattr(rt, "tor_browser_environment", lambda cfg, home: {})
        monkeypatch.setattr(rt, "settings", lambda cfg, profile: None)

        class Process:
            def poll(self):
                return None

        def popen(argv, **kwargs):
            seen.append((kwargs.get("env") or rt.os.environ).get("MOZ_ASSUME_USER_NS"))
            return Process()
        assert rt.main(mount, tmp_path / f"home-{kind}", ending_runtime([]), popen,
                       lambda _: handlers[signal.SIGTERM]()) == 0
        assert seen == (["0"] if kind != "chromium" else [None]), kind
