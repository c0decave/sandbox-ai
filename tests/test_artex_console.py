"""ARTEX review round 1 (0.2.84), its image, console and forward: what a human meets when ARTEX's image is older than
sandbox-ai, when a start is restarted quickly, when a start crashed, when ARTEX is still starting or failed, when the
console is asked for by a script or the app, and when the start runs on another host.

  3  an image built from other files than this sandbox-ai's (its patches) is refused, named by sandbox-ai outdated
     and doctor (its label sandbox-ai.build-hash)
  4  the forward binds again at once after a quick restart (SO_REUSEADDR: a connection the forward closed is in
     TIME_WAIT)
  8  `artex console --json`: a named start always its object (several of that name: exit 2 naming them), no name
     always a list ([] when none)
  9  a console.json of a run that crashed is never shown
  10 "starting" and "not forwarded: WHY" are kept in ARTEX's folder and said by `artex console`
  12 the start's note names only the port asked for; the forward's failure is an error
  17 at most MAX_CONNECTIONS console connections at once (each is a podman exec), the rest answered 503
  macOS (on_machine): the start and the forward as there"""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_artex as T  # noqa: E402  (its modules, loaded once; its tests are not collected here)

s, artex, ROOT = T.s, T.artex, T.ROOT
IMAGE_ID = T.IMAGE_ID


from test_artex import config, engine  # noqa: E402,F401  (its fixtures: the autouse configuration, a podman)


def started_dir(a, config):
    a.control_dir = config / "runs" / "claude-1234abcd"
    a.control_dir.mkdir(parents=True, exist_ok=True)
    (a.control_dir / s.RUNTIME.SERVICES_STARTED).write_text(json.dumps({"ok": True, "services": ["artex"]}))
    (a.control_dir / s.RUNTIME.SERVICES_READY).write_text(json.dumps({"ready": ["artex"]}))
    return a.control_dir


def free_port():
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def wait_for(condition, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return condition()


# -- 3: the image's build hash --

def inspected(words, calls=None):
    def run(argv, **kwargs):
        if calls is not None:
            calls.append(argv)
        return subprocess.CompletedProcess(argv, 0 if words else 125, words, "" if words else "no such image")
    return run


def test_3_the_build_hash_covers_the_containerfile_and_every_file_of_artex_build(tmp_path):
    root = tmp_path / "sandbox"
    root.mkdir()
    shutil.copy(ROOT / "sandbox/Containerfile.artex", root)
    shutil.copytree(ROOT / "sandbox/artex-build", root / "artex-build")
    first = artex.build_hash(root)
    assert first == artex.build_hash() and len(first) == 64
    patch = sorted((root / "artex-build/patches").glob("*.patch"))[0]
    patch.write_text(patch.read_text() + "\n")
    assert artex.build_hash(root) != first, "a patch changed: another hash"
    patch.write_text(patch.read_text()[:-1])
    assert artex.build_hash(root) == first
    (root / "artex-build/tools/package-lock.json").write_text("{}")
    assert artex.build_hash(root) != first, "a pinned tool changed"


def test_3_build_artex_labels_the_image_with_its_build_hash(engine):
    result = T.build("artex")
    assert result.returncode == 0, result.stderr
    [built] = [call for call in engine() if "build" in call]
    assert f"sandbox-ai.build-hash={artex.build_hash()}" in built


def test_3_an_image_of_other_files_or_of_none_is_refused_with_the_one_command(monkeypatch):
    monkeypatch.delenv("SSH_CONNECTION", raising=False)
    a = T.checked("--artex")
    l = s.launcher_namespace()
    current = f"sha256:{IMAGE_ID} artex {artex.build_hash()}\n"
    assert artex.prepare(a, l, run=inspected(current)) == IMAGE_ID
    assert a.artex_container["record"]["id"] == IMAGE_ID
    for words in (f"sha256:{IMAGE_ID} artex {'0' * 64}\n", f"sha256:{IMAGE_ID} artex <no value>\n"):
        a = T.checked("--artex")
        with pytest.raises(ValueError) as caught:
            artex.prepare(a, l, run=inspected(words))
        said = str(caught.value)
        assert said.startswith("--artex: ARTEX's image is outdated") and said.endswith("sandbox-ai build artex"), said
        assert a.artex_container["record"]["id"] is None
    with pytest.raises(ValueError, match="not there.*sandbox-ai build artex"):
        artex.prepare(T.checked("--artex"), l, run=inspected(""))
    with pytest.raises(ValueError, match="not there"):  # not sandbox-ai's (another role)
        artex.prepare(T.checked("--artex"), l, run=inspected(f"sha256:{IMAGE_ID} cairn {artex.build_hash()}\n"))


def test_3_outdated_and_doctor_name_an_outdated_artex_image():
    outdated = T.load("outdated_artex_tests", "sandbox/outdated.py")
    doctor = T.load("doctor_artex_tests", "sandbox/doctor.py")
    stale = f"sha256:{IMAGE_ID} artex {'0' * 64}\n"
    [found] = outdated.artex_items(run=inspected(stale))
    assert found["kind"] == "image" and found["name"] == "artex" and found["command"] == "sandbox-ai build artex"
    assert "refuses" in found["what"]
    assert outdated.artex_items(run=inspected(f"sha256:{IMAGE_ID} artex {artex.build_hash()}\n")) == []
    assert outdated.artex_items(run=inspected("")) == [], "not built: nothing to update"
    status, title, detail, fix = doctor.check_artex_image(found=stale.split()[1:])
    assert (status, title, fix) == ("warn", "Image artex", "sandbox-ai build artex") and "--artex refuses" in detail
    assert doctor.check_artex_image(found=["artex", artex.build_hash()])[0] == "ok"
    assert doctor.check_artex_image(found=None)[0] == "skip", "not built: only --artex needs it"


# -- 4: binding again after a quick restart --

def test_4_the_forward_binds_its_port_again_while_a_closed_connection_is_in_time_wait():
    port = free_port()
    listener = artex.bind(port)
    client = socket.create_connection(("127.0.0.1", port), timeout=5)
    served, _ = listener.accept()
    served.close()  # the forward's side closes first (the pod went): its side of the connection is in TIME_WAIT
    assert client.recv(1) == b""
    client.close()
    listener.close()
    again = artex.bind(port)  # the start again, at once: the same port, so the same origin and its login
    assert again.getsockname() == ("127.0.0.1", port)
    again.close()


def test_4_a_port_in_use_by_a_listener_is_still_refused():
    port = free_port()
    taken = socket.socket()
    taken.bind(("127.0.0.1", port))
    taken.listen(1)
    try:
        with pytest.raises(OSError, match=f"no free port of 127.0.0.1 among {port}"):
            artex.bind(port)
    finally:
        taken.close()


# -- 8: artex console --json --

def console_run(runs, run, name, pid=None, console=True, url=None):
    (runs / run).mkdir(parents=True, exist_ok=True)
    record = {"name": name, "artex": {"server": "x", "data": "fresh"}}
    if pid is not None:
        record["pid"] = pid
    (runs / run / "run.json").write_text(json.dumps(record))
    (runs / f"{run}.artex").mkdir(exist_ok=True)
    if console:
        (runs / f"{run}.artex" / "console.json").write_text(json.dumps({
            "url": url or "http://127.0.0.1:8787", "user": "ARTEX", "password": f"pw-{run}", "container": "c"}))


def test_8_a_named_start_is_always_its_object_and_no_name_always_a_list(config, capsys):
    runs = config / "runs"
    shown = []
    assert artex.console_command(["console", "--json"], out=shown.append, runs=runs) == 0
    assert json.loads(shown[-1]) == [], "none: an empty list, exit 0"
    console_run(runs, "r1", "lab")
    assert artex.console_command(["console", "--json"], out=shown.append, runs=runs) == 0
    assert [entry["name"] for entry in json.loads(shown[-1])] == ["lab"], "one, no name: still a list"
    assert artex.console_command(["console", "lab", "--json"], out=shown.append, runs=runs) == 0
    assert json.loads(shown[-1])["password"] == "pw-r1"
    console_run(runs, "r2", "lab2")
    assert artex.console_command(["console", "--json"], out=shown.append, runs=runs) == 0
    assert [entry["name"] for entry in json.loads(shown[-1])] == ["lab", "lab2"]
    assert json.loads(shown[-1])[1]["password"] == "pw-r2"
    assert artex.console_command(["console", "r2", "--json"], out=shown.append, runs=runs) == 0
    assert json.loads(shown[-1])["name"] == "lab2"


def test_8_a_name_of_several_starts_is_refused_naming_them_never_a_list_or_the_first(config, capsys):
    runs = config / "runs"
    console_run(runs, "r1", "lab")
    console_run(runs, "r2", "lab")
    shown = []
    capsys.readouterr()
    for argv in (["console", "lab", "--json"], ["console", "lab"]):
        assert artex.console_command(argv, out=shown.append, runs=runs) == 2, argv
        err = capsys.readouterr().err
        assert "r1" in err and "r2" in err and "pw-" not in err, err
    assert shown == []
    assert artex.console_command(["console", "r2"], out=shown.append, runs=runs) == 0
    assert "pw-r2" in "\n".join(shown)


def test_8_its_help_states_the_shapes(capsys):
    with pytest.raises(SystemExit):
        artex.console_command(["console", "--help"])
    said = " ".join(capsys.readouterr().out.split())
    assert "its object" in said and "a list" in said and "exit status 2" in said


# -- 9: a stale console.json --

def test_9_a_new_start_removes_the_console_of_the_last_one(config):
    a = T.checked("--artex")
    a.control_dir = config / "runs" / "claude-1234abcd"
    folder = artex.console_dir(a, s.launcher_namespace())
    folder.mkdir(parents=True)
    (folder / artex.CONSOLE_FILE).write_text(json.dumps({"url": "http://127.0.0.1:8787", "password": "old"}))
    (folder / artex.STATE_FILE).write_text(json.dumps({"state": "forwarded"}))
    assert artex.prepare_folders(a, s.launcher_namespace(), token=lambda n: "n" * n) == folder
    assert not (folder / artex.CONSOLE_FILE).exists()
    assert json.loads((folder / artex.STATE_FILE).read_text())["state"] == "starting"


def test_9_the_console_of_a_run_whose_launcher_is_gone_is_not_shown(config, capsys):
    runs = config / "runs"
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    console_run(runs, "r1", "lab", pid=gone.pid)
    console_run(runs, "r2", "live", pid=os.getpid())
    assert [entry["run"] for entry in artex.consoles(runs)] == ["r2"]
    shown = []
    assert artex.console_command(["console", "lab", "--json"], out=shown.append, runs=runs) == 1
    assert "pw-r1" not in capsys.readouterr().err and shown == []


# -- 10: starting, not forwarded --

def test_10_the_forward_keeps_its_state_and_the_console_command_says_it(config, capsys):
    a = T.checked("--artex")
    a.control_dir = config / "runs" / "claude-1234abcd"
    a.control_dir.mkdir(parents=True)
    (a.control_dir / "run.json").write_text(json.dumps({"name": "lab", "artex": {"server": "x"}, "pid": os.getpid()}))
    l = s.launcher_namespace()
    folder = artex.prepare_folders(a, l, token=lambda n: "q" * n)
    runs = config / "runs"
    shown = []
    assert artex.console_command(["console", "lab"], out=shown.append, runs=runs) == 1
    err = capsys.readouterr().err
    assert "lab: ARTEX is starting" in err and "--artex" not in err.split("starting")[0], err
    (a.control_dir / s.RUNTIME.SERVICES_STARTED).write_text(json.dumps({"ok": False, "error": "its image is gone"}))
    assert artex.forward(a, "pod", lambda: True, l, out=shown.append) is None
    state = json.loads((folder / artex.STATE_FILE).read_text())
    assert state["state"] == "not forwarded" and "its image is gone" in state["why"]
    assert artex.console_command(["console", "lab", "--json"], out=shown.append, runs=runs) == 1
    err = capsys.readouterr().err
    assert err.startswith("sandbox-ai artex: error: lab: ARTEX's console is not forwarded:"), err
    assert "its image is gone" in err
    assert artex.console_command(["console"], out=shown.append, runs=runs) == 1
    assert "not forwarded" in capsys.readouterr().err


def test_10_12_a_port_not_free_is_an_error_kept_as_the_state(config):
    a = T.checked("--artex", "--artex-port", "9999")
    started_dir(a, config)
    l = s.launcher_namespace()
    folder = artex.prepare_folders(a, l, token=lambda n: "q" * n)
    said = []

    def refuse(*_):
        class Refuses:
            def setsockopt(self, *_):
                pass

            def bind(self, _):
                raise OSError(98, "Address already in use")

            def close(self):
                pass
        return Refuses()
    assert artex.forward(a, "pod", lambda: True, l, out=said.append, make=refuse) is None
    assert said[-1].startswith("error: ARTEX's console is not forwarded: no free port of 127.0.0.1 among 9999"), said
    state = json.loads((folder / artex.STATE_FILE).read_text())
    assert state["state"] == "not forwarded" and "9999" in state["why"]


# -- 12: the start's note --

def test_12_the_note_names_only_the_port_asked_for():
    asked = artex.notes(T.checked("--artex", "--artex-port", "9100"))
    assert any("127.0.0.1:9100 once it runs" in note for note in asked)
    assert not any("next free port" in note for note in asked)
    default = artex.notes(T.checked("--artex"))
    assert any("127.0.0.1:8787 (or the next free port)" in note for note in default)


# -- 17: a cap on the console's connections --

def test_17_connections_beyond_the_cap_are_answered_503_and_never_start_a_podman_exec(config):
    a = T.checked("--artex")
    started_dir(a, config)
    l = s.launcher_namespace()
    artex.prepare_folders(a, l, token=lambda n: "q" * n)
    a.artex_port = free_port()
    running = threading.Event()
    running.set()
    calls = []

    def popen(argv, **kwargs):
        calls.append(argv)
        return subprocess.Popen(["cat"], **kwargs)
    thread = threading.Thread(target=artex.forward, args=(a, "pod", running.is_set, l),
                              kwargs={"popen": popen, "out": lambda _: None, "limit": 2}, daemon=True)
    thread.start()
    assert wait_for(lambda: (artex.console_dir(a, l) / artex.CONSOLE_FILE).exists())
    held = []
    try:
        for number in range(2):
            connection = socket.create_connection(("127.0.0.1", a.artex_port), timeout=5)
            connection.sendall(b"ping%d" % number)
            assert connection.recv(10) == b"ping%d" % number
            held.append(connection)
        with socket.create_connection(("127.0.0.1", a.artex_port), timeout=5) as extra:
            answer = b""
            while True:
                part = extra.recv(4096)
                if not part:
                    break
                answer += part
        assert answer.startswith(b"HTTP/1.1 503 ") and b"Connection: close" in answer
        assert len(calls) == 2, "no podman exec for a connection beyond the cap"
        held.pop().close()
        assert wait_for(lambda: artex_slots_free(a, l))
    finally:
        for connection in held:
            connection.close()
        running.clear()
        thread.join(timeout=5)
    assert not thread.is_alive()
    assert artex.MAX_CONNECTIONS == 64


def artex_slots_free(a, l):
    """A connection after one closed is relayed again."""
    try:
        with socket.create_connection(("127.0.0.1", a.artex_port), timeout=5) as connection:
            connection.sendall(b"again")
            return connection.recv(10) == b"again"
    except OSError:
        return False


# -- macOS: podman machine (on_machine) --

def test_macos_the_start_and_the_forward_with_podman_machine(config, monkeypatch):
    """On a Mac the agent's Podman is podman machine's VM (on_machine): ARTEX's start is checked, made and forwarded
    as on Linux - its mounts as the launcher's mount_option gives them for the VM, its console through podman exec
    on the Mac's 127.0.0.1."""
    monkeypatch.setattr(s, "on_machine", lambda a: True)
    monkeypatch.setattr(sys, "platform", "darwin")
    a = T.checked("--artex")
    assert a.artex_container and a.artex_container["keep"] is False
    l = s.launcher_namespace()
    started_dir(a, config)
    artex.prepare_folders(a, l, token=lambda n: "m" * n)
    assert artex.prepare(a, l, run=inspected(f"sha256:{IMAGE_ID} artex {artex.build_hash()}\n")) == IMAGE_ID
    session = config / "session"
    session.mkdir()
    argv, env = artex.create_command(a, "pod", a.artex_container, session, l, limits=set())
    assert env == {artex.PASSWORD_ENV: "m" * 24} and "m" * 24 not in " ".join(argv)
    assert argv[argv.index("--entrypoint") + 2] == IMAGE_ID
    a.artex_port = free_port()
    running = threading.Event()
    running.set()
    calls = []

    def popen(argv, **kwargs):
        calls.append(argv)
        return subprocess.Popen(["cat"], **kwargs)
    thread = threading.Thread(target=artex.forward, args=(a, "pod", running.is_set, l),
                              kwargs={"popen": popen, "out": lambda _: None}, daemon=True)
    thread.start()
    try:
        assert wait_for(lambda: (artex.console_dir(a, l) / artex.CONSOLE_FILE).exists())
        with socket.create_connection(("127.0.0.1", a.artex_port), timeout=5) as connection:
            connection.sendall(b"mac")
            assert connection.recv(10) == b"mac"
        assert calls[0][-5:] == ["pod-service-artex", "/usr/bin/python3", "-I", "/sandbox-artex/artex_runtime.py",
                                 "connect"]
        state = json.loads((artex.console_dir(a, l) / artex.STATE_FILE).read_text())
        assert state["state"] == "forwarded"
    finally:
        running.clear()
        thread.join(timeout=5)


def test_4_on_macos_a_port_another_program_answers_on_is_never_taken(monkeypatch):
    """macOS lets SO_REUSEADDR bind 127.0.0.1:PORT beside another program's listener on 0.0.0.0:PORT (and take its
    loopback connections): there the port is asked first."""
    monkeypatch.setattr(sys, "platform", "darwin")
    port = free_port()
    taken = socket.socket()
    taken.bind(("127.0.0.1", port))
    taken.listen(1)
    bound = []

    class Binds:  # (a bind that would succeed, as macOS's beside a wildcard listener)
        def __init__(self, *_):
            pass

        def setsockopt(self, *_):
            pass

        def bind(self, address):
            bound.append(address)

        def listen(self, _):
            pass

        def close(self):
            pass
    try:
        with pytest.raises(OSError, match="is in use"):
            artex.bind(port, make=Binds)
    finally:
        taken.close()
    assert bound == []
    assert isinstance(artex.bind(port, make=Binds), Binds) and bound == [("127.0.0.1", port)]


# -- review round 4 of 0.2.84 --

def ended_run(runs, run, name, log="/logs/service-artex-r1.log"):
    console_run(runs, run, name)
    path = runs / f"{run}.artex" / "console.json"
    entry = json.loads(path.read_text())
    entry.update({"state": "ended", "exit": 69, "log": log})
    path.write_text(json.dumps(entry))
    record = json.loads((runs / run / "run.json").read_text())
    record["artex"]["volume"] = f"sandbox-ai-svc-{name}_artex-0"
    (runs / run / "run.json").write_text(json.dumps(record))


def test_r4_1_an_ended_artex_is_an_error_first_with_exit_1_its_log_and_the_restart(config, capsys):
    """Finding 1: an ARTEX that ended looked usable (address and password first, the error last, exit 0). Now the
    error alone, first, exit status 1: its output's file and how to get a new ARTEX (restart the session)."""
    runs = config / "runs"
    ended_run(runs, "r1", "lab")
    capsys.readouterr()
    for argv in (["console"], ["console", "lab"]):
        shown = []
        assert artex.console_command(argv, out=shown.append, runs=runs) == 1, argv
        assert shown == [], "no address, no password of an ARTEX that ended"
        err = capsys.readouterr().err
        assert err.startswith("sandbox-ai artex: error: lab: ARTEX ended (exit 69"), err
        assert "/logs/service-artex-r1.log" in err and "restart the session" in err, err
        assert "sandbox-ai stop lab" in err and "sandbox-ai resume lab" in err, err
        assert "pw-" not in err
    shown = []
    assert artex.console_command(["console", "lab", "--json"], out=shown.append, runs=runs) == 1
    assert json.loads(shown[-1])["state"] == "ended", "named: still its object (scripts), with its state"
    assert capsys.readouterr().err.startswith("sandbox-ai artex: error: lab: ARTEX ended")
    assert artex.console_command(["console", "--json"], out=shown.append, runs=runs) == 0, "a list: exit 0"
    assert json.loads(shown[-1])[0]["state"] == "ended"
    assert "ARTEX ended" in capsys.readouterr().err


def test_r4_2_no_run_while_another_start_is_still_starting_names_the_runs(config, capsys):
    """Finding 2: `artex console` without RUN took the one forwarded start although another was still starting."""
    runs = config / "runs"
    console_run(runs, "r1", "lab")
    console_run(runs, "r2", "lab2", console=False)
    shown = []
    capsys.readouterr()
    assert artex.console_command(["console"], out=shown.append, runs=runs) == 2
    err = capsys.readouterr().err
    assert "r1" in err and "r2" in err and "name one" in err and "pw-" not in err, err
    assert shown == []
    assert artex.console_command(["console", "lab"], out=shown.append, runs=runs) == 0
    assert "pw-r1" in "\n".join(shown)


def test_r4_8_on_macos_a_machine_too_small_for_the_agent_and_artex_is_warned_at_the_start(config, monkeypatch):
    """Review round 4 of 0.2.84, finding 8: on a Mac ARTEX's 4 GiB come on top of the agent's limit in podman
    machine's VM; `doctor` cannot know a start's options, so the start says it (a warning, first): the machine's
    memory, what this start needs, how to give it more. Enough memory, or Linux: nothing."""
    monkeypatch.setattr(s, "on_machine", lambda a: True)
    monkeypatch.setattr(sys, "platform", "darwin")
    machine = {"Name": "podman-machine-default", "Resources": {"CPUs": 4, "Memory": 8192}}
    monkeypatch.setattr(s, "podman_machine", lambda runner=None: machine)
    a = T.checked("--artex")
    l = s.launcher_namespace()
    said = artex.notes(a, l)
    assert said[0].startswith("artex: warning: podman machine podman-machine-default has 8 GiB"), said
    assert "13 GiB" in said[0] and "podman machine set --memory 14336" in said[0], said[0]
    a = T.checked("--artex", "--memory", "2g")
    assert not artex.notes(a, l)[0].startswith("artex: warning"), "2 GiB + 4 GiB + the VM's own: enough"
    machine["Resources"]["Memory"] = 16384
    assert not artex.notes(T.checked("--artex"), l)[0].startswith("artex: warning")
    monkeypatch.setattr(sys, "platform", "linux")
    machine["Resources"]["Memory"] = 1024
    assert not artex.notes(T.checked("--artex"), l)[0].startswith("artex: warning")


def test_r4_11_a_start_over_ssh_says_the_console_is_on_this_host_whatever_named_artex(config, monkeypatch):
    """Review round 4 of 0.2.84, finding 11: `hosts run` says the tunnel only when its own words name --artex; a
    project file or a preset of the host's could turn ARTEX on unseen. The start itself, reached over SSH, says it."""
    monkeypatch.delenv("SSH_CONNECTION", raising=False)
    a = T.checked("--artex", "--artex-port", "9100")
    assert not any("over SSH" in note for note in artex.notes(a))
    monkeypatch.setenv("SSH_CONNECTION", "192.0.2.1 50000 192.0.2.10 22")
    said = [note for note in artex.notes(a) if "over SSH" in note]
    assert len(said) == 1 and "this host's 127.0.0.1:9100, not your computer's" in said[0], said
    assert "ssh -N -L 9100:127.0.0.1:9100" in said[0] and "--artex-tunnel -- artex console" in said[0], said


def test_r4_s3_over_ssh_the_build_is_said_as_the_command_for_that_host(monkeypatch):
    """Review round 4 of 0.2.84, S3 (real): a start on another host (hosts run, the app, the web: over SSH) refused
    an outdated image with `sandbox-ai build artex` - run on the user's computer, that builds there, not on the host.
    Over SSH it says how to build on this host from there too."""
    monkeypatch.setenv("SSH_CONNECTION", "192.0.2.1 50000 192.0.2.10 22")
    l = s.launcher_namespace()
    for words in (f"sha256:{IMAGE_ID} artex {'0' * 64}\n", ""):
        with pytest.raises(ValueError) as caught:
            artex.prepare(T.checked("--artex"), l, run=inspected(words))
        said = str(caught.value)
        assert "sandbox-ai build artex on this host" in said and "sandbox-ai hosts run HOST -- build artex" in said, \
            said


def test_r4_s4_a_connection_podman_cannot_hand_to_artex_is_answered_503_with_why(tmp_path):
    """Review round 4 of 0.2.84, S4 (real): while the session is paused (sandbox-ai pause freezes its pod) `podman
    exec` into ARTEX's container fails at once, and the browser got an empty answer. A connection whose podman exec
    ends without a byte and with an error is answered 503 saying why and what helps."""
    for status, said in ((125, True), (0, False)):
        here, there = socket.socketpair()
        argv = [sys.executable, "-c", f"import sys; sys.stdin.read(); sys.exit({status})"]
        thread = threading.Thread(target=artex.relay, args=(there, argv), daemon=True)
        thread.start()
        here.sendall(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        here.shutdown(socket.SHUT_WR)
        here.settimeout(10)
        answer = b""
        while True:
            chunk = here.recv(4096)
            if not chunk:
                break
            answer += chunk
        thread.join(10)
        here.close()
        if said:
            assert answer.startswith(b"HTTP/1.1 503") and b"paused" in answer and b"sandbox-ai resume" in answer, \
                answer
        else:
            assert answer == b"", "an exec that ended well without a byte: nothing invented"
