"""The sandbox's own browser for a start while it runs (sandbox-ai browser start|stop|status, browser_live.py): the same
container a start with --browser gives (its podman create compared with a start's, never restated), every refusal of
a start and those of a running sandbox, the supervisor's control-socket op "component" (runtime.component_control),
and what it leaves: run.json (the app's Browser button), the history, the activity, the report, keep's list, the
agent's intro, the run's end."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bl = load("browser_live_test", "browser_live.py")
rt = load("runtime_browser_live_test", "runtime.py")
L = bl.launcher()
NS = L.launcher_namespace()
B = L.load_browser_module()
CA = "-----BEGIN CERTIFICATE-----\nMIIBfake\n-----END CERTIFICATE-----\n"
ALL_LIMITS = {"memory", "cpus", "pids"}


class Podman:
    """podman as browser_live calls it (subprocess.run's stand-in): every call kept; the browser's image there (or
    MISSING); create, init, start, rm, logs answered; a started browser makes its VNC socket."""

    def __init__(self):
        self.calls, self.missing, self.fail = [], False, None

    def __call__(self, argv, **kwargs):
        args = [str(x) for x in argv[1:]]
        self.calls.append(args)
        out, status = "", 0
        if args[:2] == ["image", "inspect"]:
            role = "torbrowser" if args[-1].startswith("localhost/sandbox-ai-torbrowser") else "browser"
            out, status = ("", 125) if self.missing else (f"{'f' * 64} {role}", 0)
        elif args[:2] == ["image", "exists"]:
            status = 1 if self.missing else 0
        elif args[:2] == ["pod", "inspect"]:
            out = "a" * 64
        elif args[:1] == ["inspect"]:
            out = f"{os.getpid()}\n{os.getpid()}"
        elif args[:1] == self.fail:
            status = 125
        elif args[:1] == ["start"]:
            created = next(call for call in self.calls if call[:1] == ["create"])
            for item in created:
                if item.startswith("type=bind,") and "dst=/sandbox-browser/vnc," in item:
                    Path(item.split("src=", 1)[1].split(",", 1)[0], "vnc.sock").write_text("")
        elif args[:1] == ["logs"]:
            out = "browser said this"
        return SimpleNamespace(returncode=status, stdout=out, stderr="refused by podman" if status else "")

    def created(self):
        return [call for call in self.calls if call[:1] == ["create"]]


@pytest.fixture
def live(tmp_path, monkeypatch):
    """A kept session "web" (claude, Podman) whose run is registered and running, with a real supervisor on its
    control socket (FORBID and MODE as given), a CA of its proxy, and PORTS in use in its network namespace."""
    short = Path(tempfile.mkdtemp(prefix="brl-", dir="/tmp"))
    for key, value in (("XDG_RUNTIME_DIR", short), ("XDG_STATE_HOME", tmp_path / "state"),
                       ("XDG_CONFIG_HOME", tmp_path / "cfg"), ("XDG_DATA_HOME", tmp_path / "data")):
        monkeypatch.setenv(key, str(value))
    m = bl.mcp()
    starts = m.starts_module()
    sessions, net = starts.module("sessions"), m.net_module()
    monkeypatch.setattr(sessions, "PROC", tmp_path / "proc")
    monkeypatch.setattr(net, "USER_RUNTIME", tmp_path / "run-user")
    monkeypatch.setattr(starts.module("net"), "USER_RUNTIME", tmp_path / "run-user")
    policy = {}
    monkeypatch.setattr(L, "load_policy", lambda path=None: policy)
    monkeypatch.setattr(bl.services(), "enforceable", lambda a, l: set(ALL_LIMITS))
    ports = set()
    monkeypatch.setattr(rt, "port_open", lambda port, timeout=1.0: port in ports)
    ca_dir = tmp_path / "ca"
    ca_dir.mkdir()
    (ca_dir / "ca.pem").write_text(CA)
    monkeypatch.setattr(rt, "CA_DIR", ca_dir)
    folder = tmp_path / "projects" / "web"
    folder.mkdir(parents=True)
    session, logs = tmp_path / "session-folder", tmp_path / "logs"
    session.mkdir()
    logs.mkdir()
    servers = []
    podman = Podman()

    def make(options=("--backend", "podman"), record=None, forbid=(), mode=None, state="running"):
        directory = sessions.session_dir("web")
        for path in (directory, directory / "home", directory / "tmux"):
            path.mkdir(parents=True, exist_ok=True)
        pid = 4321
        entry = tmp_path / "proc" / str(pid)
        entry.mkdir(parents=True, exist_ok=True)
        (entry / "cmdline").write_bytes(b"\0".join(os.fsencode(str(part)) for part in [
            "python3", "agent_sandbox.py", "--tmux-socket-dir", directory / "tmux"]) + b"\0")
        (entry / "stat").write_text(f"{pid} (python3) S 1 1 1 0 -1\n")
        sessions.save("web", {"agent": "claude", "options": list(options), "agent_args": [], "backend": "podman",
                              "workspace": str(folder), "cwd": str(folder), "created": "2026-11-01T10:00:00Z",
                              "pod": "agent-session-web", "pid": pid, "started": "2026-11-02T09:30:00Z"})
        run = L.runs_dir() / "session-web"
        run.mkdir(parents=True, exist_ok=True)
        (run / "run.json").write_text(json.dumps({
            "run": "session-web", "agent": "claude", "kind": "agent", "backend": "podman", "workspace": str(folder),
            "pid": os.getpid(), "start": "web", "name": "web", "session": "agent-session-web",
            "pod": "agent-session-web", "session_dir": str(session), "log_dir": str(logs), "proxy": True,
            "mcp_servers": [], "mcp_live": True, "components_live": ["browser", "service"],
            "mode": {"name": "medium", "refuses": []}, **(record or {})}))
        if state == "paused":
            (run / "paused").write_text("")
            (directory / "paused").write_text("")
        monkeypatch.setattr(rt, "CONTROL_DIR", run)
        stop = threading.Event()
        network = rt.RuntimeNetwork({}, None, lambda script: None)
        # (its Taint writes the run's connection log, as the supervisor's does: logs/connections.jsonl)
        taint = rt.Taint(log=logs / "connections.jsonl")
        thread = threading.Thread(target=rt.control_server, args=(run / "control.sock", network, stop, list(forbid),
                                                                  mode, taint), daemon=True)
        thread.start()
        deadline = time.monotonic() + 5
        while not (run / "control.sock").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        servers.append((stop, thread))
        return run

    said, spawned = [], []

    def popen(argv, **kwargs):
        spawned.append((list(argv), kwargs))
        return SimpleNamespace(pid=99999)

    def start(*args, **kwargs):
        # (its DevTools answer once it was waited for: the supervisor's "ready" says so at the next look)
        return bl.start("web", *args, out=said.append, run=podman, popen=popen, sleep=lambda s: ports.add(9222),
                        **kwargs)
    yield SimpleNamespace(make=make, start=start, podman=podman, said=said, spawned=spawned, policy=policy,
                          ports=ports, session=session, logs=logs, folder=folder, sessions=sessions, starts=starts,
                          net=net, popen=popen)
    for stop, thread in servers:
        stop.set()
        thread.join(5)
    shutil.rmtree(short, ignore_errors=True)


def run_json(live):
    return json.loads((L.runs_dir() / "session-web" / "run.json").read_text())


def start_arguments(live, run, option, session_options=("--backend", "podman")):
    """The launcher's arguments of the session's own start with OPTION - as its supervisor (the session's launcher)
    gets them: --tmux-socket-dir, --state-dir and --start-id of the session -, checked as a start checks --browser."""
    directory = live.sessions.session_dir("web")
    a = L.parse_args(["claude", *session_options, *option, "--tmux-socket-dir", str(directory / "tmux"),
                      "--state-dir", str(directory / "home"), "--start-id", "web", "--workspace", str(live.folder)])
    a.run_id, a.control_dir = "session-web", run
    L.check_browser(a)
    B.prepare(a, NS, run=live.podman)
    return a


@pytest.mark.parametrize("option", [[], ["firefox"], ["chromium", "agent"], ["chromium", "both", "session"]])
def test_the_container_is_the_one_a_start_with_the_option_creates(live, option):
    """podman create of the browser added now equals the start's (browser.create_command for a start with the same
    --browser options in this run's pod, directory and session folder): image, user, capabilities, read-only root,
    /dev/shm of its own, limits, labels, mounts (the run's CA, the VNC folder, the profile) - compared, not restated."""
    run = live.make()
    kind = option[0] if option else None
    control = option[1] if len(option) > 1 else None
    profile = option[2] if len(option) > 2 else None
    result = live.start(kind, control, profile)
    assert result["ok"] and not result["already"]
    created = live.podman.created()
    assert len(created) == 1
    words = bl.words(kind or "chromium", control, profile)
    a = start_arguments(live, run, words)
    expected, _ = B.create_command(a, "agent-session-web", a.browser_container, live.session, NS, limits=ALL_LIMITS)
    assert created[0] == expected[1:]
    assert any(item.endswith(f"dst={B.MOUNT}/ca.pem,ro,nodev,nosuid") for item in created[0]), "the run's CA"
    # Created, initialised, proven in the pod's user namespace, only then started (services.start_member).
    order = [call[0] for call in live.podman.calls if call[0] in ("create", "init", "inspect", "start")]
    assert order == ["create", "init", "inspect", "start"]


def test_the_record_the_app_reads_and_what_it_leaves(live):
    """run.json "browser" is the start's record (browser.record: the VNC socket the app's Browser button opens),
    marked as added; the history, the activity and the report name it; keep offers --browser for the project file."""
    run = live.make()
    live.start()
    record = run_json(live)
    browser = record["browser"]
    assert browser["kind"] == "chromium" and browser["control"] == "human" and browser["live"] is True
    assert browser["vnc"] == str(run.with_name(run.name + ".browser-vnc") / "vnc.sock")
    assert browser["container"] == "agent-session-web-service-browser"
    assert record["components_added"][0]["option"] == ["--browser", "chromium"]
    history = live.starts.history("web")
    assert history[-1]["event"] == "component-add" and history[-1]["component"] == "browser"
    assert history[-1]["by"] == "human"
    events = [json.loads(line) for line in (live.logs / "activity.jsonl").read_text().splitlines()]
    assert any("browser: Chromium, control human" in event["summary"] for event in events), events
    keep = bl.module("keep")
    keep.module("starts").module("sessions").PROC = live.sessions.PROC  # (keep's own copies, as the test's)
    keep.module("starts").module("net").USER_RUNTIME = keep.module("net").USER_RUNTIME = live.net.USER_RUNTIME
    entry, found = keep.target("web")
    items = [item for item in keep.build(entry, found)["items"] if item["kind"] == "browser"]
    assert items and items[0]["option"] == ["--browser", "chromium"] and items[0]["ticked"]
    assert items[0]["source"] == "browser start"
    report = bl.module("report")
    assert report.run_from_record("session-web", {**found, "directory": str(run)})["added_live"] == \
        ["--browser chromium"]


def test_agent_control_waits_for_devtools_and_tells_the_agent_through_its_intro(live):
    """--control agent: done once the supervisor says its DevTools answer; the agent's intro names their address
    (its environment cannot: it was started without the browser) - said so in the message."""
    run = live.make()
    intro = bl.module("intro")
    intro.write_state(run, {"version": 1, "agent": "claude", "folders": []})
    result = live.start(control="agent")
    assert result["agent_told"] is True and "environment does not name the browser" in result["message"]
    text = (live.session / intro.FILE).read_text()
    assert "## Browser" in text and "http://127.0.0.1:9222" in text


def test_human_control_tells_the_agent_nothing(live):
    live.make()
    result = live.start()
    assert result["agent_told"] is False and "reaches nothing of it" in result["message"]


@pytest.mark.parametrize("given", [(None, None), ("chromium", "human")])
def test_the_humans_choice_of_who_drives_it_is_not_the_project_files(live, monkeypatch, given):
    """Review 2026-11-28 (revtb 6): a start's own browser options leave the defaults out (--browser chromium for
    "you drive it", no --browser-control human, no --browser-profile fresh). The project file its start read is
    merged BEFORE them (merge_config: the command line wins only where it says something), so the file's
    --browser-control agent took the place of the human's choice - Chromium came with DevTools for the agent while the
    app's question, the web's confirmation and the terminal said "you". (Simulated here as merge_config orders it.)"""
    live.make()
    m = bl.mcp()
    real = m.start_arguments
    monkeypatch.setattr(m, "start_arguments", lambda data, extra=(), run=None: real(
        data, ["--browser", "chromium", "--browser-control", "agent", "--browser-profile", "session", *extra],
        run=run))
    result = live.start(*given, None, False, True)
    assert result["control"] == "human" and result["plan"]["control"] == "human"
    assert result["plan"]["tcp_ports"] == [] and result["plan"]["profile"]["kind"] == "fresh"


@pytest.mark.parametrize("change, words, code", [
    ({"state": "paused"}, "is paused: resume it first", "paused"),
    ({"record": {"backend": "bwrap"}}, "Bubblewrap has no pod", "restart"),
    ({"record": {"components_live": None}}, "cannot take the browser while it runs", "restart"),
    ({"record": {"podman_url": "ssh://elsewhere"}}, "another machine's Podman", "refused"),
    ({"record": {"kind": "mcp"}}, "no agent's sandbox", "refused"),
])
def test_what_the_running_start_itself_refuses(live, change, words, code):
    live.make(**change)
    with pytest.raises(bl.Refused, match=words) as caught:
        live.start()
    assert caught.value.code == code, str(caught.value)
    if code == "restart":
        assert caught.value.restart[:3] == ["resume", "web", "--restart"] and "--browser" in caught.value.restart
    assert not live.podman.created()


@pytest.mark.parametrize("given, words", [
    ({"profile": "relative/dir"}, "absolute folder"),
])
def test_what_a_start_with_the_option_refuses_is_refused(live, given, words):
    live.make()
    with pytest.raises(bl.Refused, match=words):
        live.start(**given)
    assert not live.podman.created()


def test_on_macos_the_view_is_the_hosts_own_socket(live, monkeypatch):
    """Live audit r3, R2: "you drive it" (the default) was refused on a macOS host as Linux-only. The browser starts,
    the host's relay to its display is made for the run's pod, and the record names the socket the host serves."""
    live.make()
    monkeypatch.setattr(L, "on_machine", lambda a: True)
    made = []

    def relay(folder, watched, command, **_):
        made.append((folder, watched, command))
        folder.mkdir(mode=0o700, exist_ok=True)
        (folder / "vnc.sock").write_text("")
    monkeypatch.setattr(B, "start_view_relay", relay)
    monkeypatch.setattr(B, "_launcher", L)
    monkeypatch.setattr(L, "load_browser_module", lambda: B)  # (one module: what is replaced in it is what runs)
    result = live.start()
    folder, watched, command = made[0]
    assert result["control"] == "human" and result["vnc"] == str(folder / "vnc.sock")
    assert folder.name == "session-web.browser-view" and watched[0].name == "session-web.browser-vnc"
    assert command[:5] == ["podman", "exec", "--interactive", "--user=0:0", "agent-session-web-service-browser"]
    bl.stop("web", out=lambda line: None, run=live.podman)
    assert not folder.exists() and not watched[0].exists()


def test_the_administrators_policy_and_the_security_modes(live):
    """The policy: refused on the host (as at a start) and by the supervisor (a request written by hand); the security
    mode of the start (paranoid refuses --browser) and the one the run has now (`sandbox-ai mode` made it stricter)."""
    live.make(forbid=["--browser"])
    with pytest.raises(bl.Refused, match="not allowed by the administrator's policy"):
        live.start()
    live.policy["forbid"] = ["--browser"]
    with pytest.raises(bl.Refused, match="--browser"):
        live.start()
    live.policy.clear()
    assert not live.podman.created()


def test_a_stricter_mode_now_refuses_it(live):
    live.make(record={"mode": {"name": "paranoid", "refuses": []}})
    with pytest.raises(bl.Refused, match="widens the security mode paranoid of this run"):
        live.start()


def test_the_starts_own_mode_refuses_it(live):
    live.make(options=("--backend", "podman", "--mode", "paranoid"))
    with pytest.raises(bl.Refused, match="paranoid"):
        live.start()
    assert not live.podman.created()


def test_a_missing_image_names_its_build(live):
    """As a start's image check says it (the Board's and the app's Build now read it), with its fix."""
    live.make()
    live.podman.missing = True
    with pytest.raises(bl.Refused, match=r"is not built on this host \(nothing is pulled at a start\): sandbox-ai "
                                         r"build browser") as caught:
        live.start()
    assert caught.value.code == "image-missing" and caught.value.build == ["build", "browser"]
    assert caught.value.fixes and caught.value.fixes[0]["commands"] == [["sandbox-ai", "build", "browser"]]


def test_a_devtools_port_in_use_in_the_sandbox_is_refused_by_the_supervisor(live):
    """At a start nothing of the agent's runs yet; now a program of the agent may listen on 9222: refused, never a
    browser whose DevTools would be someone else's."""
    live.make()
    live.ports.add(9222)
    with pytest.raises(bl.Refused, match="port 9222 of the sandbox is in use already"):
        live.start(control="agent")
    assert not live.podman.created()


def test_a_container_that_does_not_start_leaves_nothing(live):
    run = live.make()
    live.podman.fail = ["start"]
    with pytest.raises(bl.Refused, match="the browser did not start") as caught:
        live.start()
    assert caught.value.code == "failed"
    assert ["rm", "--force", "--time", "0", "agent-session-web-service-browser"] in live.podman.calls
    assert not run.with_name(run.name + ".browser-vnc").exists()
    assert run_json(live).get("browser") is None


def test_twice_is_once_and_another_kind_is_refused(live):
    live.make()
    live.start()
    again = live.start()
    assert again["already"] is True and len(live.podman.created()) == 1
    with pytest.raises(bl.Refused, match="stop it first"):
        live.start("firefox")


def test_keep_puts_it_into_the_options_of_the_start(live):
    live.make(options=("--backend", "podman", "--browser", "firefox", "--gui"))
    result = live.start("chromium", "both", keep=True)
    assert result["kept"] is True
    options = live.sessions.load("web")["options"]
    assert options == ["--backend", "podman", "--gui", "--browser", "chromium", "--browser-control", "both"]


def test_the_starts_own_options_are_the_default(live):
    """The case "the session's options have the browser but this run was started without it": its kind and control."""
    live.make(options=("--backend", "podman", "--browser", "chromium", "--browser-control", "both"))
    result = live.start()
    assert result["control"] == "both"


def test_a_kept_profile_is_held_while_the_browser_runs(live, tmp_path):
    live.make()
    profile = tmp_path / "my-profile"
    live.start(profile=str(profile))
    (argv, kwargs), = live.spawned
    assert argv[-2:] == ["wait", "agent-session-web-service-browser"] and kwargs["pass_fds"]
    assert (profile / L.STATE_LOCK).read_text().strip() == "99999"


def test_stop_ends_it(live):
    run = live.make()
    live.start()
    result = bl.stop("web", out=live.said.append, run=live.podman)
    assert result["stopped"]
    assert ["rm", "--force", "--time", "5", "agent-session-web-service-browser"] in live.podman.calls
    assert not run.with_name(run.name + ".browser-vnc").exists()
    record = run_json(live)
    assert record["browser"] is None and record["components_added"] == []
    assert (live.logs / "service-browser-session-web.log").read_text() == "browser said this"
    assert live.starts.history("web")[-1]["event"] == "component-remove"
    with pytest.raises(bl.Refused, match="has no browser now"):
        bl.stop("web", run=live.podman)


def test_status(live):
    live.make()
    assert bl.status("web")["can_start"] is True
    live.start()
    shown = bl.status("web")
    assert shown["browser"]["kind"] == "chromium" and shown["added_live"] and not shown["can_start"]


def test_the_command_line_and_its_json(live, capsys, monkeypatch):
    live.make(record={"components_live": []})
    assert bl.main(["start", "web", "--json"]) == 1
    answer = json.loads(capsys.readouterr().out)
    assert answer["ok"] is False and answer["code"] == "restart"
    assert answer["restart"] == ["resume", "web", "--restart", "--browser", "chromium"]
    with pytest.raises(SystemExit):
        bl.main(["start", "web", "opera"])


def test_dry_run_starts_nothing(live):
    live.make()
    result = bl.start("web", dry_run=True, run=live.podman)
    assert result["dry_run"] and result["plan"]["container"] == "agent-session-web-service-browser"
    assert not live.podman.created()


# --- the supervisor's part ------------------------------------------------------------------------------------------

def test_component_control(tmp_path):
    """op "component": the policy and the mode refuse as for net allow, a port in use is refused, the CA is shared
    only when asked (never a key), "ready" looks once."""
    ca = tmp_path / "ca"
    ca.mkdir()
    (ca / "ca.pem").write_text(CA)
    opened = {9222}
    with pytest.raises(ValueError, match="not allowed by the administrator's policy"):
        rt.component_control({"action": "add", "component": "browser"}, forbid=["--browser"], directory=tmp_path)
    with pytest.raises(ValueError, match="widens the security mode paranoid"):
        rt.component_control({"action": "add", "component": "browser"},
                             mode={"name": "paranoid", "refuses": ["--browser"]}, directory=tmp_path)
    with pytest.raises(ValueError, match="port 9222 of the sandbox is in use"):
        rt.component_control({"action": "add", "component": "browser", "ports": [9222]}, directory=tmp_path,
                             opened=lambda port, timeout=1: port in opened)
    with pytest.raises(ValueError, match="a component is one of"):
        rt.component_control({"action": "add", "component": "gui"})
    with pytest.raises(ValueError, match="a port"):
        rt.component_control({"action": "ready", "component": "browser", "port": "9222"})
    rt.CA_DIR, saved = ca, rt.CA_DIR
    try:
        assert rt.component_control({"action": "add", "component": "browser", "ca": False}, directory=tmp_path,
                                    opened=lambda *a: False) == {"ok": True, "ca": False}
        assert not (tmp_path / "browser-ca.pem").exists()
        assert rt.component_control({"action": "add", "component": "browser", "ca": True}, directory=tmp_path,
                                    opened=lambda *a: False) == {"ok": True, "ca": True}
        assert (tmp_path / "browser-ca.pem").read_text() == CA
    finally:
        rt.CA_DIR = saved
    assert rt.component_control({"action": "ready", "component": "browser", "port": 9222},
                                opened=lambda port, timeout=1: port in opened) == {"ok": True, "ready": True}


# --- the run's end ----------------------------------------------------------------------------------------------------

def test_the_launcher_marks_what_can_be_added_and_collects_its_output(tmp_path):
    a = L.parse_args(["claude", "--backend", "podman"])
    assert L.live_components(a) == ["browser", "service"]
    for argv in (["claude", "--backend", "bwrap"], ["claude", "--backend", "podman", "--podman-url",
                                                         "ssh://x/run/podman.sock"]):
        assert L.live_components(L.parse_args(argv)) == []
    services = bl.services()
    a.control_dir, a.log_dir, a.run_id = tmp_path, str(tmp_path / "logs"), "r1"
    (tmp_path / "logs").mkdir()
    (tmp_path / "run.json").write_text(json.dumps({"browser": {"kind": "chromium", "live": True}}))
    assert services.live_members(a) == [{"name": "browser"}]
    asked = []

    def run(argv, **kwargs):
        asked.append(argv)
        return SimpleNamespace(returncode=0, stdout=b"out", stderr=b"")
    written = services.collect_logs(a, "pod", L.launcher_namespace(), run)
    assert asked[0][-1] == "pod-service-browser" and written[0].name == "service-browser-r1.log"
    (tmp_path / "run.json").write_text(json.dumps({"browser": {"kind": "chromium"}}))  # a start's: members() has it
    assert services.live_members(a) == []


def test_review24_a_supervisor_that_fails_while_the_browser_comes_up_leaves_no_container(live, monkeypatch):
    """Review 24h: the browser started, then its supervisor's "ready" failed (no answer, an error): the container
    must not run on without its record - it is removed, as when it does not come up."""
    run = live.make()
    net = bl.mcp().net_module()
    real = net.ask

    def ask(directory, request, *args, **kwargs):
        if request.get("action") == "ready":
            raise ValueError("the supervisor did not answer")
        return real(directory, request, *args, **kwargs)
    monkeypatch.setattr(net, "ask", ask)
    with pytest.raises(bl.Refused, match="did not answer"):
        live.start(control="agent")
    assert ["start", "agent-session-web-service-browser"] in live.podman.calls
    assert any(call[:2] == ["rm", "--force"] and call[-1] == "agent-session-web-service-browser"
               for call in live.podman.calls)
    assert run_json(live).get("browser") is None


# --- which browser opens now (the user, 2026-11-28): asked when the session predefines none ----------------------------

def test_nothing_predefined_and_no_terminal_takes_chromium_and_says_which(live):
    live.make()
    result = live.start()
    assert result["kind"] == "chromium" and result["chosen_by"] == "default"
    assert "no browser is set for web: Chromium, the default" in result["message"], result["message"]


def test_a_question_asks_which_opens_now_when_none_is_predefined(live):
    live.make()
    asked = []

    def choose(name, offered):
        asked.append((name, [item["kind"] for item in offered]))
        return "firefox"
    result = live.start(choose=choose)
    assert asked == [("web", ["chromium", "firefox", "torbrowser"])], "Tor Browser greyed: no Tor start"
    assert result["kind"] == "firefox" and result["chosen_by"] == "asked"


def test_the_kind_the_start_names_is_not_asked(live):
    live.make(options=("--backend", "podman", "--browser", "firefox"))
    result = live.start(choose=lambda name, offered: pytest.fail("asked although the start names firefox"))
    assert result["kind"] == "firefox" and result["chosen_by"] == "start"


def test_the_kind_chosen_earlier_in_the_session_is_not_asked_again(live):
    live.make()
    live.start(choose=lambda name, offered: "firefox")
    assert live.sessions.load("web")["browser_chosen"] == {"kind": "firefox", "control": "human"}
    bl.stop("web", out=live.said.append, run=live.podman)
    again = live.start(choose=lambda name, offered: pytest.fail("asked again"))
    assert again["kind"] == "firefox" and again["chosen_by"] == "chosen"
    assert bl.status("web")["predefined"] == {"kind": "firefox", "control": "human", "from": "chosen"}


def test_a_kind_given_is_never_asked(live):
    live.make()
    result = live.start("firefox", choose=lambda name, offered: pytest.fail("asked although KIND was given"))
    assert result["chosen_by"] == "given"


def test_a_refused_start_asks_nothing(live):
    live.make(record={"components_live": []})
    with pytest.raises(bl.Refused):
        live.start(choose=lambda name, offered: pytest.fail("asked before the refusal"))


def test_the_listing_says_what_the_session_predefines(live):
    """sandbox-ai list --json "browser_preset": the app and the web ask which browser opens when it is None."""
    live.make()
    assert live.starts.entries()[0]["browser_preset"] is None
    live.make(options=("--backend", "podman", "--browser", "--browser-control", "both"))
    assert live.starts.entries()[0]["browser_preset"] == {"kind": "chromium", "control": "both", "from": "start"}


def test_the_terminal_question_is_numbered(live, monkeypatch, capsys):
    live.make()
    monkeypatch.setattr(bl, "on_terminal", lambda: True)
    answers = iter(["7", "2"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(bl, "start", lambda *args, **kwargs: {"ok": True, "kind": kwargs["choose"](
        "web", bl.offers(None))})
    assert bl.main(["start", "web"]) == 0
    said = capsys.readouterr()
    text = said.out + said.err
    assert "Which browser opens now in web?" in text and "1) Chromium" in text and "2) Firefox ESR" in text, text
    assert "1 or 2" in text, "an answer out of range is asked again"


# --- its display's size while it runs (sandbox-ai browser size) ------------------------------------------------------

def display_folder(run):
    return run.with_name(run.name + ".browser-vnc")


def test_size_asks_the_runtime_through_the_vnc_folder_and_waits_for_it(live):
    run = live.make()
    live.start()
    folder = display_folder(run)
    (folder / B.DISPLAY_STATE).write_text(json.dumps({"size": [1280, 800], "max": [2560, 1600], "min": [640, 480],
                                                      "resizable": True, "why": None}))

    def runtime(_seconds):  # (the browser's runtime: takes the request, says the size)
        request = folder / B.SIZE_REQUEST
        if request.exists():
            w, h = request.read_text().split("x")
            request.unlink()
            (folder / B.DISPLAY_STATE).write_text(json.dumps({"size": [int(w), int(h)], "max": [2560, 1600],
                                                              "min": [640, 480], "resizable": True, "why": None}))
    result = bl.size("web", "1600x1000", out=live.said.append, sleep=runtime)
    assert result["size"] == [1600, 1000] and "is 1600x1000 now" in result["message"]
    assert live.starts.history("web")[-1]["event"] == "component-change"
    assert "already" in bl.size("web", "1600x1000", out=live.said.append, sleep=runtime)["message"]
    for wrong in ("3000x2000", "big", "100x100"):
        with pytest.raises(bl.Refused):
            bl.size("web", wrong, sleep=runtime)


def test_size_of_a_display_that_cannot_change_says_the_way_out(live):
    run = live.make()
    live.start()
    with pytest.raises(bl.Refused, match="keeps its size .*browser stop web, then browser start web"):
        bl.size("web", "1600x1000", sleep=lambda s: None)  # (a runtime of an older sandbox-ai: no display.json)
    (display_folder(run) / B.DISPLAY_STATE).write_text(json.dumps({"size": [1280, 800], "resizable": True}))
    clock = iter(range(0, 100, 5))
    with pytest.raises(bl.Refused, match="did not take 1600x1000"):
        bl.size("web", "1600x1000", sleep=lambda s: None, clock=lambda: next(clock))


def test_a_refused_display_is_the_reason_of_the_start_that_did_not_come_up(tmp_path):
    """browser-x-socket-live (CI 2026-12-02): the agent holds the abstract name of the display's X socket, the browser's
    runtime refuses the display (DISPLAY_STATE "refused") and its container ends - no VNC socket ever appears. The
    start's wait read only the socket: it said "did not appear within 60 s" and removed the folder with the reason in
    it, so `browser status` knew nothing either. It reads the state while it waits and gives the reason at once."""
    run = tmp_path / "run1"
    a = SimpleNamespace(control_dir=run, browser_control="human")
    folder = B.vnc_dir(a)
    folder.mkdir()
    why = "a process of the sandbox's pod holds the name of this display's X socket (@/tmp/.X11-unix/X42)"
    (folder / B.DISPLAY_STATE).write_text(json.dumps({"size": [1280, 800], "max": [1280, 800], "min": [1280, 800],
                                                      "resizable": False, "why": why, "refused": True}))
    now = [0.0]
    pauses = []

    def sleep(seconds):
        pauses.append(seconds)
        now[0] += seconds
    answer = bl.wait_ready(a, {}, {"ready": "none"}, None, sleep=sleep, clock=lambda: now[0])
    assert answer == f"its display was refused: {why}" and pauses == [] and now[0] < bl.VNC_WAIT
    # A display that only has not answered yet is waited for as before, and a socket that appears ends the wait.
    (folder / B.DISPLAY_STATE).write_text(json.dumps({"size": [1280, 800], "resizable": False, "why": None}))
    assert "did not appear within" in bl.wait_ready(a, {}, {"ready": "none"}, None, sleep=sleep, clock=lambda: now[0])
    (folder / B.VNC_SOCKET).write_text("")
    assert bl.wait_ready(a, {}, {"ready": "none"}, None, sleep=sleep, clock=lambda: now[0]) is None


def test_size_without_a_browser_is_refused(live):
    live.make()
    with pytest.raises(bl.Refused, match="has no browser now"):
        bl.size("web", "1600x1000")


# --- Tor Browser while it runs (sandbox-ai browser start NAME torbrowser) ---------------------------------------------

@pytest.fixture
def tor_profile(monkeypatch):
    vpn = L.load_vpn_module()
    profiles = {"anon": {"name": "anon", "type": "tor", "tor": {}}}
    monkeypatch.setattr(vpn, "load_profile", lambda name: profiles[name])
    monkeypatch.setattr(vpn, "list_profiles", lambda: sorted(profiles))
    monkeypatch.setattr(L, "load_vpn_module", lambda: vpn)  # (the launcher loads vpn.py anew each time)
    return profiles


def test_tor_browser_without_tor_is_refused_with_the_way_out(live, tor_profile):
    live.make()
    with pytest.raises(bl.Refused) as refused:
        live.start("torbrowser")
    assert "runs without Tor" in str(refused.value) and "never with a tor of its own" in str(refused.value)
    assert refused.value.code == "restart" and refused.value.restart == [
        "resume", "web", "--restart", "--vpn", "anon", "--browser", "torbrowser"], "the Tor profile the human has"
    tor_profile.clear()
    with pytest.raises(bl.Refused, match=r"sandbox-ai vpn add anon --tor") as refused:
        live.start("torbrowser")
    assert refused.value.code == "refused" and not live.podman.created()


def test_tor_browser_in_a_tor_run_of_an_older_sandbox_ai_offers_the_restart(live, tor_profile):
    live.make(record={"vpn_profile": "anon", "vpn_type": "tor"})
    with pytest.raises(bl.Refused, match="has no SocksPort for Tor Browser - started by an older sandbox-ai") as refused:
        live.start("torbrowser")
    assert refused.value.code == "restart" and refused.value.restart == ["resume", "web", "--restart", "--browser",
                                                                         "torbrowser"]


def test_tor_browser_starts_while_a_tor_run_runs_its_socks_port_ready(live, tor_profile):
    """Every Tor start of this sandbox-ai has Tor Browser's SocksPort ready (run.json tor_browser_socks): no restart.
    Its container runs with Tor Browser's group, gets no CA of the run, and the history says it is not inspected."""
    live.make(record={"vpn_profile": "anon", "vpn_type": "tor", "tor_browser_socks": 9150})
    behind = []  # (services.check_vpn, as at a start: proven behind the Tor container's kill switch - its own tests)
    import pytest as _pytest
    patch = _pytest.MonkeyPatch()
    patch.setattr(bl.services(), "check_vpn", lambda a, pod, service, l, run=None, started=True: behind.append(
        (a.vpn, started)))
    try:
        result = live.start("torbrowser", security="safest")
    finally:
        patch.undo()
    assert ("anon", False) in behind and ("anon", True) in behind, behind
    assert result["kind"] == "torbrowser" and result["control"] == "human"
    created, = live.podman.created()
    assert created[created.index("--user") + 1] == "0:951"
    assert not any("ca.pem" in item for item in created), "no CA of the run in Tor Browser"
    assert json.loads((live.session / "browser.json").read_text())["security"] == "safest"
    assert "not inspected" in live.starts.history("web")[-1]["note"]
    assert any("not inspected" in line for line in result["notes"])
    assert run_json(live)["browser"]["kind"] == "torbrowser" and run_json(live)["browser"]["inspected"] is False
    # The connection log says it, as a start's proxy does (review 2026-11-28, revtb 3: the supervisor writes it).
    records = [json.loads(line) for line in (live.logs / "connections.jsonl").read_text().splitlines()]
    assert [r["event"] for r in records] == ["tor-browser"] and records[0]["note"].startswith(
        "Tor Browser, not inspected") and records[0]["added"] is True


def test_tor_browser_driven_by_the_agent_while_it_runs_is_said(live, tor_profile):
    """While it runs too: never refused, said (what the agent sends there is not inspected)."""
    live.make(record={"vpn_profile": "anon", "vpn_type": "tor", "tor_browser_socks": 9150})
    patch = pytest.MonkeyPatch()
    patch.setattr(bl.services(), "check_vpn", lambda *args, **kwargs: None)  # (its own tests: behind the kill switch)
    try:
        found = live.start("torbrowser", "both")
    finally:
        patch.undo()
    assert found["ok"] and found["control"] == "both" and found["bidi"] == "ws://127.0.0.1:9222/session"
    assert any("the agent drives Tor Browser" in note for note in found["notes"])


def test_in_a_tor_run_tor_browser_is_offered_first_elsewhere_greyed_with_why():
    tor = bl.offers({"vpn_type": "tor"})
    assert tor[0]["kind"] == "torbrowser" and tor[0]["available"] and "Tor exit" in tor[1]["line"]
    plain = bl.offers({})
    item = next(i for i in plain if i["kind"] == "torbrowser")
    assert plain[0]["kind"] == "chromium" and not item["available"] and "only in a Tor start" in item["why"]


def test_start_with_a_size_asks_the_display_for_it_once_the_browser_runs(live, monkeypatch, capsys):
    """The user (2026-11-29): "Resolution should be settable." - beside the app's Display size and `browser size`,
    `browser start NAME --size 1600x1000` starts the browser and has its display at that size at once."""
    live.make()
    seen = []
    monkeypatch.setattr(bl, "start", lambda *args, **kwargs: seen.append("start") or {"ok": True, "kind": "chromium"})
    monkeypatch.setattr(bl, "size", lambda name, value, out=print, **kw: seen.append(("size", name, value)) or {
        "ok": True, "size": [1600, 1000], "message": "web: its browser's display is 1600x1000 now"})
    assert bl.main(["start", "web", "chromium", "--size", "1600x1000"]) == 0
    assert seen == ["start", ("size", "web", "1600x1000")]
    # a size out of bounds is refused before anything starts
    seen.clear()
    assert bl.main(["start", "web", "chromium", "--size", "9000x9000"]) == 1 and seen == []
    assert "at the most" in capsys.readouterr().err
    # a display that does not take it: the browser runs, and it is said
    monkeypatch.setattr(bl, "size", lambda *a, **k: (_ for _ in ()).throw(bl.Refused("its display keeps its size")))
    assert bl.main(["start", "web", "chromium", "--size", "1600x1000"]) == 0
    said = capsys.readouterr()
    assert "started, but its display keeps its size" in (said.out + said.err).replace("\n", " ")


def test_browser_status_through_the_command(live):
    """`sandbox-ai browser status NAME` ended in a NameError (main's own variable took the name of the function it
    calls; seen live on the Mac, 2026-12-25): the command itself, with and without --json."""
    live.make()
    said = []
    assert bl.main(["status", "web"], out=said.append) == 0
    assert said[0].startswith("web: no browser")
    assert bl.main(["status", "web", "--json"], out=said.append) == 0
    assert json.loads(said[-1])["browser"] is None
