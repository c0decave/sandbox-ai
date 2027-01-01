"""End to end through ./sandbox-ai with live_fakes.py: `sandbox-ai browser start|status|stop` for a running session
(the user's report 2026-11-27: the Operator's browser could not be started because the session was started without
--browser). The session stand-in: its supervisor a process whose command line names the session's tmux folder (as the
launcher's does), its run registered, its control socket served by the sandbox's real supervisor code in this test;
Podman the fake one, which takes containers into a running pod (FAKE_PODMAN_MEMBERS)."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

import pytest

from live_fakes import Host, ROOT

BROWSER_IMAGE = "localhost/sandbox-ai-browser:latest"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("runtime_browser_e2e", "runtime.py")


@pytest.fixture
def session(tmp_path, monkeypatch):
    """A running session "web" (claude, Podman) of a fake host's user, with its supervisor's control socket."""
    host = Host(Path(tempfile.mkdtemp(prefix="bre-", dir="/tmp")))  # (short: the control socket's path)
    host.env["FAKE_PODMAN_MEMBERS"] = "1"
    state = host.home / ".local/state/sandbox-ai/sessions/web"
    tmux = state / "tmux"
    for folder in (state / "home", tmux):
        folder.mkdir(parents=True)
    supervisor = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", "agent_sandbox.py",
                                   "--tmux-socket-dir", str(tmux)])
    (state / "session.json").write_text(json.dumps({
        "agent": "claude", "options": ["--backend", "podman"], "agent_args": [], "backend": "podman",
        "workspace": str(host.workspace), "cwd": str(host.workspace), "created": "2026-11-27T08:00:00Z",
        "pod": "agent-session-web", "name": "web", "pid": supervisor.pid, "started": "2026-11-27T08:00:01Z",
        "run": "session-web"}))
    run = host.runtime / "sandbox-ai/runs/session-web"
    run.mkdir(parents=True)
    folder, logs = host.directory / "session-folder", host.directory / "logs"
    folder.mkdir()
    logs.mkdir()
    (run / "run.json").write_text(json.dumps({
        "run": "session-web", "agent": "claude", "kind": "agent", "name": "web", "pid": supervisor.pid,
        "start": "web", "backend": "podman", "pod": "agent-session-web", "session": "agent-session-web",
        "workspace": str(host.workspace), "session_dir": str(folder), "log_dir": str(logs), "proxy": False,
        "mcp_servers": [], "mcp_live": True, "components_live": ["browser", "service"],
        "mode": {"name": "medium"}}))
    monkeypatch.setattr(rt, "port_open", lambda port, timeout=1.0: False)
    stop = threading.Event()
    server = threading.Thread(target=rt.control_server, args=(run / "control.sock", rt.RuntimeNetwork(
        {}, None, lambda script: None), stop, [], None), daemon=True)
    server.start()
    deadline = time.monotonic() + 5
    while not (run / "control.sock").exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    yield SimpleNamespace(host=host, run=run, folder=folder, logs=logs, state=state)
    stop.set()
    server.join(5)
    supervisor.kill()
    supervisor.wait()
    shutil.rmtree(host.directory, ignore_errors=True)


def containers(host):
    path = host.store / "fake-containers.json"
    return json.loads(path.read_text()) if path.exists() else {}


def test_browser_start_status_stop_through_the_entry_point(session):
    host = session.host
    host.add_image(BROWSER_IMAGE, labels={"sandbox-ai.role": "browser"})
    shown = host.run("browser", "status", "web")
    assert shown.returncode == 0 and "no browser; sandbox-ai browser start web gives it one now" in shown.stdout, \
        shown.stderr
    started = host.run("browser", "start", "web", "--json")
    assert started.returncode == 0, started.stdout + started.stderr
    result = json.loads(started.stdout)
    assert result["ok"] and result["kind"] == "chromium" and result["control"] == "human"
    made = containers(host)["agent-session-web-service-browser"]
    assert made["state"] == "running" and "--pod" in made["args"] and "agent-session-web" in made["args"]
    record = json.loads((session.run / "run.json").read_text())
    assert record["browser"]["vnc"] == str(session.run.with_name("session-web.browser-vnc") / "vnc.sock")
    assert Path(record["browser"]["vnc"]).exists()
    assert json.loads((session.folder / "browser.json").read_text())["kind"] == "chromium"
    assert "(added while it runs)" in host.run("browser", "status", "web").stdout
    stopped = host.run("browser", "stop", "web")
    assert stopped.returncode == 0 and "its browser was stopped" in stopped.stdout, stopped.stderr
    assert "agent-session-web-service-browser" not in containers(host)
    assert json.loads((session.run / "run.json").read_text())["browser"] is None


def test_a_browser_whose_container_ended_is_said_by_status_and_started_anew_by_start(session):
    """Live on the Mac (2027-01-01; the user: "Browser gestartet, er beendet sich einfach wieder"): the browser's
    container ended - its runtime killed, nothing in it could write why - and `browser status` still called it
    running. Status asks Podman: said first, with how it ended and the way on; `browser start` starts it anew."""
    host = session.host
    host.add_image(BROWSER_IMAGE, labels={"sandbox-ai.role": "browser"})
    assert host.run("browser", "start", "web", "--json").returncode == 0
    made = containers(host)
    made["agent-session-web-service-browser"].update(state="exited", exit_code=137, oom_killed=True)
    (host.store / "fake-containers.json").write_text(json.dumps(made))
    shown = host.run("browser", "status", "web")
    assert shown.returncode == 0, shown.stderr
    lines = shown.stdout.splitlines()
    assert lines[1] == ("  error: its browser does not run: its container ended (exit status 137; killed by the "
                        "out-of-memory killer: its memory limit was reached) - sandbox-ai browser start web starts "
                        "it anew"), shown.stdout
    answer = json.loads(host.run("browser", "status", "web", "--json").stdout)
    assert answer["container"]["ended"] and answer["container"]["oom_killed"]
    assert answer["display"]["gone"].startswith("its container ended (exit status 137")
    again = host.run("browser", "start", "web")
    assert again.returncode == 0, again.stdout + again.stderr
    assert "its browser did not run any more (its container ended (exit status 137" in again.stdout, again.stdout
    assert "web has its browser now" in again.stdout, again.stdout
    assert containers(host)["agent-session-web-service-browser"]["state"] == "running"
    assert (session.logs / "service-browser-session-web.log").exists(), "the ended one's output is kept"
    answer = json.loads(host.run("browser", "status", "web", "--json").stdout)
    assert answer["container"]["running"] and not (answer["display"] or {}).get("gone")
    # (its runtime ran - its display's state is there, as it writes it at once - and then its container went; one
    # never made yet, with no display state, is one still to come: check 5, test_browser_remote_ends.py)
    (session.run.with_name("session-web.browser-vnc") / "display.json").write_text(json.dumps({"size": [1280, 800]}))
    made = containers(host)
    del made["agent-session-web-service-browser"]  # removed from outside (podman rm, a system reset)
    (host.store / "fake-containers.json").write_text(json.dumps(made))
    answer = json.loads(host.run("browser", "status", "web", "--json").stdout)
    assert answer["display"]["gone"] == "its container is gone (removed)"


def test_a_missing_image_is_refused_with_its_build(session):
    """Without a terminal nothing is built: the refusal names the build, as a start does (the app offers it)."""
    done = session.host.run("browser", "start", "web", "--json")
    assert done.returncode == 1
    answer = json.loads(done.stdout)
    assert answer["code"] == "image-missing" and answer["build"] == ["build", "browser"]
    assert "sandbox-ai build browser" in answer["error"] and not containers(session.host)


def test_main_help_names_the_command(session):
    done = session.host.run("--help")
    assert "browser" in done.stdout and "The sandbox's own browser for a running start" in done.stdout


def test_service_add_and_remove_through_the_entry_point(session):
    """sandbox-ai service add|remove (service_live.py): your recorded image beside the running session, its name on
    the sandbox's loopback in its hosts file, run.json naming it; then ended again."""
    host = session.host
    digest = "sha256:" + "d" * 64
    config = host.home / ".config" / "sandbox-ai"
    config.mkdir(parents=True, exist_ok=True)
    (config / "user-images.json").write_text(json.dumps({"version": 1, "images": {"redis": {
        "kind": "pulled", "image": f"docker.io/library/redis@{digest}", "digest": digest, "id": "sha256:" + "f" * 64,
        "user": "999:1000", "ports": [6379], "os": {"ID": "alpine"}, "reviewed": False, "added": "2026-11-27"}}}))
    host.add_image(f"localhost/{'f' * 64}:latest")  # (the fake looks an ID up as a name)
    (session.folder / "hosts").write_text("127.0.0.1 localhost agent-session-web\n::1 localhost agent-session-web\n")
    added = host.run("service", "add", "web", "db:image=redis,port=6379,ready=none", "--json")
    assert added.returncode == 0, added.stdout + added.stderr
    assert json.loads(added.stdout)["container"] == "agent-session-web-service-db"
    assert containers(host)["agent-session-web-service-db"]["state"] == "running"
    assert (session.folder / "hosts").read_text().splitlines()[0].endswith(" db")
    record = json.loads((session.run / "run.json").read_text())
    assert record["services"][-1]["name"] == "db" and record["services"][-1]["live"] is True
    removed = host.run("service", "remove", "web", "db")
    assert removed.returncode == 0, removed.stderr
    assert "agent-session-web-service-db" not in containers(host)


def test_mcp_change_through_the_entry_point_names_the_restart_or_what_comes_first(session):
    """`sandbox-ai mcp change`: a run whose supervisor cannot switch a relay gets the exact restart; one that can is
    asked what it relays (this stand-in's supervisor relays none: said as it says it; the switch itself, and "attach
    it first": tests/test_mcp_change_live.py)."""
    host = session.host
    refused = host.run("mcp", "change", "demo", "web", "--limits", "memory=1g", "--json")
    answer = json.loads(refused.stdout)
    assert refused.returncode == 1 and answer["code"] == "restart", refused.stdout + refused.stderr
    assert answer["restart"] == ["resume", "web", "--restart", "--mcp-limits", "demo:memory=1g"]
    record = json.loads((session.run / "run.json").read_text())
    (session.run / "run.json").write_text(json.dumps({**record, "mcp_switch": True}))
    told = host.run("mcp", "change", "demo", "web", "--limits", "memory=1g")
    assert told.returncode == 1 and "its supervisor: the sandbox refused: this sandbox relays no MCP servers" in \
        told.stderr, told.stderr
    assert "--limits" in host.run("mcp", "change", "--help").stdout


def on_terminal(host, *words, answer=b"2\n", timeout=120):
    """(exit status, everything said) of `sandbox-ai WORDS` on a pseudo-terminal (its input, output and error), ANSWER
    typed once it asks."""
    import os
    import pty
    import select
    leader, follower = pty.openpty()
    process = subprocess.Popen(host.command(*words), cwd=host.workspace, env=host.env, stdin=follower,
                               stdout=follower, stderr=follower, close_fds=True)
    os.close(follower)
    chunks, typed, deadline = [], False, time.monotonic() + timeout
    while time.monotonic() < deadline:
        ready, _, _ = select.select([leader], [], [], 1)
        if not ready:
            if process.poll() is not None:
                break
            continue
        try:
            chunk = os.read(leader, 65536)
        except OSError:
            break
        if not chunk:
            break
        chunks.append(chunk)
        if not typed and b"Choose" in b"".join(chunks):
            os.write(leader, answer)
            typed = True
    os.close(leader)
    return process.wait(timeout=30), b"".join(chunks).decode("utf-8", "replace").replace("\r\n", "\n")


def test_which_browser_opens_now_is_asked_on_a_terminal(session):
    """The user (2026-11-28): a browser started in a session that predefines none - asked which one opens now. On a
    terminal a numbered question; the answer is remembered for the session's next browser start; without a terminal
    Chromium, said."""
    host = session.host
    host.add_image(BROWSER_IMAGE, labels={"sandbox-ai.role": "browser"})
    status, said = on_terminal(host, "browser", "start", "web")
    assert status == 0, said
    assert "Which browser opens now in web?" in said and "2) Firefox ESR - you, or the agent too (WebDriver BiDi)" in said, said
    assert "web has its browser now (Firefox ESR, control human" in said, said
    assert json.loads((session.folder / "browser.json").read_text())["kind"] == "firefox"
    assert json.loads((session.state / "session.json").read_text())["browser_chosen"]["kind"] == "firefox"
    assert host.run("browser", "stop", "web").returncode == 0
    again = host.run("browser", "start", "web", "--json")  # (no terminal: the kind chosen before, not asked)
    assert json.loads(again.stdout)["kind"] == "firefox" and json.loads(again.stdout)["chosen_by"] == "chosen"
    assert host.run("browser", "stop", "web").returncode == 0
    listed = [entry for entry in json.loads(host.run("list", "--json").stdout) if entry.get("name") == "web"]
    assert listed and listed[0]["browser_preset"] == {"kind": "firefox", "control": "human", "from": "chosen"}


def test_without_a_terminal_the_default_is_said(session):
    host = session.host
    host.add_image(BROWSER_IMAGE, labels={"sandbox-ai.role": "browser"})
    done = host.run("browser", "start", "web")
    assert done.returncode == 0, done.stderr
    assert "no browser is set for web: Chromium, the default" in done.stdout, done.stdout


def test_browser_size_through_the_entry_point(session):
    """`sandbox-ai browser size web 1600x1000`: asked through the browser's VNC folder (only you and its container
    reach it), answered by its runtime (here a stand-in that does what browser_runtime.py does with it)."""
    host = session.host
    host.add_image(BROWSER_IMAGE, labels={"sandbox-ai.role": "browser"})
    assert host.run("browser", "start", "web", "chromium").returncode == 0
    folder = session.run.with_name("session-web.browser-vnc")
    refused = host.run("browser", "size", "web", "1600x1000")
    assert refused.returncode == 1 and "keeps its size" in refused.stderr, refused.stderr
    state = {"size": [1280, 800], "max": [2560, 1600], "min": [640, 480], "resizable": True, "why": None}
    (folder / "display.json").write_text(json.dumps(state))
    stop = threading.Event()

    def runtime():
        while not stop.is_set():
            request = folder / "size.req"
            if request.exists():
                width, height = request.read_text().split("x")
                request.unlink()
                (folder / "display.json").write_text(json.dumps({**state, "size": [int(width), int(height)]}))
            time.sleep(0.05)
    worker = threading.Thread(target=runtime, daemon=True)
    worker.start()
    try:
        done = host.run("browser", "size", "web", "1600x1000", "--json")
        assert done.returncode == 0, done.stdout + done.stderr
        assert json.loads(done.stdout)["size"] == [1600, 1000]
        wrong = host.run("browser", "size", "web", "9000x9000")
        assert wrong.returncode == 1 and "2560x1600 at the most" in wrong.stderr, wrong.stderr
    finally:
        stop.set()
        worker.join(5)


def test_status_says_a_browser_that_runs_as_the_pods_root_instead_of_its_own_user(session):
    """Its runtime could not run the browser as its own user (review round 2, R2 #2): it runs as the pod's root without
    capabilities, and the display's state says why - `browser status` shows it (it was said in the container's log
    alone, and the dry run still names user 953)."""
    host = session.host
    host.add_image(BROWSER_IMAGE, labels={"sandbox-ai.role": "browser"})
    assert host.run("browser", "start", "web", "--json").returncode == 0
    vnc = session.run.with_name("session-web.browser-vnc")
    (vnc / "display.json").write_text(json.dumps({"size": [1280, 800], "resizable": True, "why": None,
                                                  "root": "it could not run as its own user (refused)"}))
    shown = host.run("browser", "status", "web")
    assert shown.returncode == 0, shown.stderr
    assert ("its browser runs as the pod's root (without capabilities), not as its own user: it could not run as its "
            "own user (refused)") in shown.stdout
    answer = json.loads(host.run("browser", "status", "web", "--json").stdout)
    assert answer["display"]["root"] == "it could not run as its own user (refused)"
    (vnc / "display.json").write_text(json.dumps({"size": [1280, 800], "resizable": True, "why": None}))
    assert "pod's root" not in host.run("browser", "status", "web").stdout


def test_status_says_why_the_browser_ended_and_was_not_started_again(session):
    """The user's report (2026-12-21): the browser's window was there briefly and closed, no error anywhere - its
    runtime had given up after it ended again and again, said in the container's log alone, and `browser status` still
    named a running Chromium. Its display's state says each end and the giving up; status shows both, short."""
    host = session.host
    host.add_image(BROWSER_IMAGE, labels={"sandbox-ai.role": "browser"})
    assert host.run("browser", "start", "web", "--json").returncode == 0
    vnc = session.run.with_name("session-web.browser-vnc")
    (vnc / "display.json").write_text(json.dumps({"size": [1280, 800], "resizable": True, "why": None,
                                                  "ended": {"why": "signal SIGSEGV", "count": 2}}))
    shown = host.run("browser", "status", "web")
    assert shown.returncode == 0, shown.stderr
    assert "  its browser ended 2 times (last: signal SIGSEGV); started again" in shown.stdout
    gone = "it ended (signal SIGSEGV) 21 times within 10 minutes; not started again"
    (vnc / "display.json").write_text(json.dumps({"size": [1280, 800], "resizable": True, "why": None,
                                                  "ended": {"why": "signal SIGSEGV", "count": 21}, "gone": gone}))
    shown = host.run("browser", "status", "web")
    assert shown.stdout.splitlines()[1] == (f"  error: its browser does not run: {gone} - sandbox-ai browser start "
                                            "web starts it anew"), shown.stdout
    assert not any("started again" in line for line in shown.stdout.splitlines()[2:])
    answer = json.loads(host.run("browser", "status", "web", "--json").stdout)
    assert answer["display"]["gone"] == gone and answer["display"]["ended"] == {"why": "signal SIGSEGV", "count": 21}
    again = host.run("browser", "start", "web")  # (the way on it names: the one that gave up goes, a new one starts)
    assert again.returncode == 0 and f"its browser did not run any more ({gone}): started anew" in again.stdout, \
        again.stdout + again.stderr
    assert not (vnc / "display.json").exists() or "gone" not in (vnc / "display.json").read_text()


def test_a_browser_stop_on_a_full_disk_is_not_said_stopped(session, tmp_path):
    """`browser stop` whose `podman rm` failed on a full disk: not "its browser was stopped" with run.json without it
    (the container is still there, nothing offers its removal again) - the full disk said, the way on, run.json
    keeps it; once there is room the same stop works."""
    host = session.host
    host.add_image(BROWSER_IMAGE, labels={"sandbox-ai.role": "browser"})
    assert host.run("browser", "start", "web", "--json").returncode == 0
    scenario = tmp_path / "full.json"
    scenario.write_text(json.dumps({"fail": {"rm": "125:Error: write /home/alice/.local/share/containers/storage/"
                                                   "overlay-containers/.tmp-containers.json: no space left on device"}}))
    stopped = host.run("browser", "stop", "web", env={"FAKE_PODMAN_ORPHAN": str(scenario)})
    assert stopped.returncode != 0 and "its browser was stopped" not in stopped.stdout, stopped.stdout
    assert stopped.stderr.count("the disk is full") == 1 and "gc --check" in stopped.stderr, stopped.stderr
    assert json.loads((session.run / "run.json").read_text())["browser"] is not None
    assert "agent-session-web-service-browser" in containers(host)
    again = host.run("browser", "stop", "web")
    assert again.returncode == 0 and "its browser was stopped" in again.stdout, again.stderr
    assert json.loads((session.run / "run.json").read_text())["browser"] is None
