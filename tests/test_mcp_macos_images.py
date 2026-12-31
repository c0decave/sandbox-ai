"""macOS: catalog MCP servers (container images) run in podman machine's VM, which is their Linux host (mcp_machine.py).

Before 0.2.89 every catalog image server was refused on a Mac ("on macOS such servers are not supported yet"), after
`mcp add` had downloaded its image (R1-C #10: all 59 failed `mcp check --all` there). Now the Linux bridge - the same
command line, the egress guard, the watch, the limits, the folders, the gateway - runs in the VM through `podman
machine ssh`, listening in the Podman volume the agents' sandboxes mount. What does not run there yet is refused
before anything is made or downloaded, with why and what works."""
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import signal
import socket
import subprocess
import sys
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


m = load("sandbox_mcp_macos_images", "mcp.py")
mm = load("sandbox_mcp_machine_test", "mcp_machine.py")
s = m.launcher()
DIGEST = "sha256:" + "a" * 64
VM_VOLUMES = "/var/home/core/.local/share/containers/storage/volumes"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    monkeypatch.setattr(m.machine_module(), "_tools", {})


class Machine:
    """podman (the Mac's remote client) and `podman machine ssh` as recorders: volumes, images, the VM's tools."""

    def __init__(self, arch="arm64", tools="", images=None):
        self.calls, self.arch, self.tools, self.images = [], arch, tools, images or {}

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        if argv[:3] == ["podman", "volume", "create"]:
            return SimpleNamespace(returncode=0, stdout=argv[-1] + "\n", stderr="")
        if argv[:3] == ["podman", "volume", "inspect"]:
            return SimpleNamespace(returncode=0, stdout=f"{VM_VOLUMES}/{argv[-1]}/_data\n", stderr="")
        if argv[:3] == ["podman", "machine", "ssh"]:
            return SimpleNamespace(returncode=0, stdout=self.tools, stderr="")
        if argv[:3] == ["podman", "image", "inspect"]:
            image = argv[-1]
            return SimpleNamespace(returncode=0 if image in self.images else 125,
                                   stdout=self.images.get(image, "") + "\n", stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")


@pytest.fixture
def mac(monkeypatch):
    """A Mac with podman machine: sys.platform darwin, the start on the machine, podman a recorder."""
    machine = Machine()
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(m.sys, "platform", "darwin")
    monkeypatch.setattr(m.machine_module().subprocess, "run", machine)
    monkeypatch.setattr(m.machine_module(), "arch", lambda value=None: mm.arch(value or machine.arch))
    monkeypatch.setattr(m, "image_present", lambda image, run=None: True)
    monkeypatch.setattr(m, "image_there_before", lambda a, clock=None: lambda image: True)
    monkeypatch.setattr(s, "engine_cpus", lambda a: 4)
    monkeypatch.setattr(s, "process_start", lambda pid, proc=None: 4242)  # (sysctl: a Mac's own, not here)
    return machine


def write_config(servers):
    config = m.config_file()
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps(servers))


class Started:
    """subprocess.Popen of the mcp module as a recorder: the supervisor it would start."""

    def __init__(self):
        self.calls = []

    def __call__(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        return SimpleNamespace(pid=os.getpid(), poll=lambda: None)


def test_an_image_server_runs_its_linux_bridge_in_podman_machine(mac, monkeypatch, tmp_path):
    """The real start path (ensure_running) of a catalog server with network, a variable and limits on a Mac: the
    supervisor is the tether, whose ssh runs mcp_machine.py in the VM, which runs exactly the Linux bridge - the
    egress guard, the watch, podman run with the limits and the system call filter - listening in the Podman volume
    the agents' sandboxes mount. Before: "on macOS such servers are not supported yet"."""
    write_config({"ddg": {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-duckduckgo@{DIGEST}", "network": "full",
                          "env": ["KEY"], "memory": "1g", "cpus": 2, "pids": 256}})
    monkeypatch.setenv("KEY", "the-secret-value")
    started = Started()
    monkeypatch.setattr(m.subprocess, "Popen", started)
    waited = []
    monkeypatch.setattr(m, "wait_for_socket", lambda *a, **kw: waited.append(kw))
    a = s.parse_args(["codex"])
    assert s.on_machine(a)
    assert m.ensure_running("ddg", a) == "started"
    cmd, kwargs = [call for call in started.calls if "--internal-log" not in call[0]][-1]
    volume = s.mcp_volume(s.mcp_socket_dir("ddg"))
    vm_socket = f"{VM_VOLUMES}/{volume}/_data/server.sock"
    # The Mac's supervisor: the tether, with the socket directory in its command line (mcp.status).
    assert cmd[:5] == [sys.executable, "-I", str(ROOT / "sandbox/mcp_machine.py"), "--internal-machine-tether",
                       str(s.mcp_socket_dir("ddg"))]
    # One word after --: podman machine ssh joins its words with spaces into a line the VM's shell reads (the Mac,
    # 2026-12-27: `sh -c SCRIPT` as words was `sh -c for` there) - quoted, the shell gives back exactly these words.
    assert cmd[5:9] == ["--", "podman", "machine", "ssh"] and cmd[9] == "--" and len(cmd) == 11
    inner = shlex.split(cmd[10])
    assert inner[:4] == ["python3", "-I", str(ROOT / "sandbox/mcp_machine.py"), "--internal-machine-run"]
    assert inner[4] == str(m.state_dir("ddg")) and inner[6] == vm_socket and inner[7] == "--"
    bridge = inner[8:]
    # The Linux bridge, as it runs on Linux, in the VM's python3 (never the Mac's interpreter).
    assert sys.executable not in bridge
    assert bridge[:5] == ["python3", "-I", str(ROOT / "sandbox/runcached.py"), str(ROOT / "sandbox/runtime.py"),
                          "--internal-mcp-serve"] and bridge[5] == vm_socket
    assert bridge.index("--internal-watch") < bridge.index("--internal-egress-guard") < bridge.index("run")
    run = bridge[bridge.index("run") - 1:]
    assert run[:2] == ["podman", "run"] and run[-1] == f"ghcr.io/c0decave/sandbox-ai-mcp-duckduckgo@{DIGEST}"
    for flag in ("--memory=1g", "--memory-swap=1g", "--pids-limit=256", "--cpus=2", "--cap-drop=ALL", "--read-only",
                 "--security-opt=no-new-privileges", "--env=KEY", "--network=pasta"):
        assert any(word == flag or word.startswith(flag) for word in run), flag
    assert any(word.startswith("--security-opt=seccomp=") for word in run)
    # The variables go to the VM on standard input (the tether's environment and FORWARD_ENV), never as words.
    assert "the-secret-value" not in " ".join(cmd)
    environment = kwargs["env"]
    assert environment["KEY"] == "the-secret-value"
    names = json.loads(environment[mm.FORWARD_ENV])
    assert {"KEY", "SANDBOX_AI_MCP_MOUNTS", "SANDBOX_AI_MCP_NAME", "SANDBOX_AI_MCP_RECORDS"} <= set(names)
    # Ready once the VM said its bridge listens: its ready file, not the Mac's socket folder.
    state = m.load_state("ddg")
    assert state["machine"]["socket"] == vm_socket and state["machine"]["volume"] == volume
    ready = waited[-1]["ready"]
    assert not ready()
    mm.ready_file(m.state_dir("ddg"), state["machine"]["token"]).write_text("{}")
    assert ready()
    # The VM's tools were looked at (python3, nft, nsenter), the volume made before the bridge listens in it.
    assert any(call[:3] == ["podman", "volume", "create"] and call[-1] == volume for call in mac.calls)


def test_the_check_reaches_the_servers_socket_in_the_vm(mac, monkeypatch):
    """mcp check's handshake on a Mac: mcp_bridge.py in the VM, connected to the socket in the volume (before: podman
    exec into a server container, which an image server does not have)."""
    m.save_state("ddg", {"pid": 1, "machine": {"socket": "/vm/x/server.sock", "volume": "v", "token": "0" * 16}})
    a = SimpleNamespace(backend="podman", podman_url=None)
    command = m.machine_bridge("ddg", a)
    assert command[:4] == ["podman", "machine", "ssh", "--"] and len(command) == 5
    assert shlex.split(command[4]) == ["python3", "-I", str(ROOT / "sandbox/mcp_bridge.py"), "--internal-mcp-bridge",
                                       "/vm/x/server.sock"]


def test_what_runs_in_the_vm_is_one_line_its_shell_reads_back_word_for_word():
    """podman machine ssh -- WORDS runs WORDS joined with spaces in the VM's shell: each word quoted, a script, a path
    with a space or a quote and a $ arrive as they were (never expanded, never split)."""
    words = ["sh", "-c", "for t in a b; do echo $t; done", "/Users/a b/it's $HOME", ""]
    command = mm.ssh(words)
    assert command[:4] == ["podman", "machine", "ssh", "--"] and len(command) == 5
    assert shlex.split(command[4]) == words
    done = subprocess.run(["sh", "-c", command[4]], capture_output=True, text=True)  # (as the VM's shell runs it)
    assert done.stdout == "a\nb\n"
    assert mm.ssh(["true"], "other")[:5] == ["podman", "machine", "ssh", "other", "--"]


def test_a_server_behind_a_vpn_is_refused_on_a_mac_before_anything_is_made(mac, monkeypatch):
    write_config({"x": {"image": f"ghcr.io/a/b@{DIGEST}", "network": "full", "vpn": "wg0"}})
    started = Started()
    monkeypatch.setattr(m.subprocess, "Popen", started)
    a = s.parse_args(["codex"])
    problems = m.start_problems(a, ["x"], m.definitions())[0]
    assert any("behind the VPN wg0" in problem for problem in problems), problems
    assert not any("not supported yet: start without it" in problem for problem in problems)
    with pytest.raises(ValueError, match="behind the VPN wg0"):
        m.ensure_running("x", a)
    assert not [call for call in started.calls if "--internal-machine-tether" in call[0]]


def test_a_server_with_a_vpn_of_its_own_on_a_mac_is_offered_without_it(mac, monkeypatch):
    """Dead-end round R01: the refusal said "without it: sandbox-ai mcp set x --vpn none" - which set a VPN profile
    named "none". It names --no-vpn, and the start, mcp start and mcp check offer it as a fix (the server's own VPN
    taken from its definition), never for a VPN the start itself puts in front."""
    write_config({"x": {"image": f"ghcr.io/a/b@{DIGEST}", "network": "full", "vpn": "wg0"}})
    monkeypatch.setattr(m.subprocess, "Popen", Started())
    a = s.parse_args(["codex"])
    fixes = []
    problems = m.start_problems(a, ["x"], m.definitions(), fixes=fixes)[0]
    assert not any("--vpn none" in problem for problem in problems), problems
    assert any("sandbox-ai mcp set x --no-vpn" in problem for problem in problems), problems
    assert [item["commands"] for item in fixes] == [[["sandbox-ai", "mcp", "set", "x", "--no-vpn"]]]
    with pytest.raises(ValueError) as refused:
        m.ensure_running("x", a)
    assert [item["commands"] for item in refused.value.fixes] == [[["sandbox-ai", "mcp", "set", "x", "--no-vpn"]]]
    behind = s.parse_args(["codex", "--vpn", "home"])
    fixes = []
    m.start_problems(behind, ["x"], m.definitions(), fixes=fixes)
    assert [item for item in fixes if item["kind"] == "mcp"] == [], \
        "the start's own VPN is the start's choice: not taken away by a fix"


@pytest.mark.parametrize("definition, said", [
    ({"image": "i", "endpoint": "127.0.0.1:9876"}, "reached at its endpoint"),
    ({"image": "i", "service_link": {"service": "s", "port": 80, "run": "r"}}, "linked to a service"),
    ({"rootfs": {"sha256": "0" * 64}}, "Bubblewrap, which is Linux only"),
    ({"image": "i"}, None),
])
def test_what_does_not_run_in_the_vm_yet_is_named(definition, said):
    found = mm.unsupported("x", definition, machine="arm64")
    assert (found is None) if said is None else said in found


def test_duckdb_is_refused_on_an_arm64_mac_and_runs_on_an_intel_one(mac, monkeypatch):
    """duckdb's amd64 image crashes under emulation on arm64 (R1-C #9): refused there with why, not on an Intel Mac,
    and not once its image is built for arm64."""
    image = f"ghcr.io/c0decave/sandbox-ai-mcp-duckdb@{DIGEST}"
    write_config({"duckdb": {"image": image, "network": "none"}})
    a = s.parse_args(["codex"])
    problems = m.start_problems(a, ["duckdb"], m.definitions())[0]
    assert any("crashes under amd64 emulation" in problem for problem in problems), problems
    mac.images[image] = "arm64"
    assert not any("emulation" in p for p in m.start_problems(a, ["duckdb"], m.definitions())[0])
    mac.images.clear()
    mac.arch = "x86_64"
    assert not any("emulation" in p for p in m.start_problems(a, ["duckdb"], m.definitions())[0])


def catalog(tmp_path, entries):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": entries}))
    return [("t", str(path))]


DUCKDB = {"id": "mcp:duckdb", "name": "duckdb", "title": "DuckDB", "kind": "oci",
          "image": "ghcr.io/c0decave/sandbox-ai-mcp-duckdb", "digest": DIGEST, "network": "none"}
TIME = {"id": "mcp:time", "name": "time", "title": "Time", "kind": "oci",
        "image": "ghcr.io/c0decave/sandbox-ai-mcp-time", "digest": DIGEST, "network": "none"}


def test_add_refuses_before_the_download_what_does_not_run_on_this_mac(mac, monkeypatch, tmp_path):
    """`mcp add duckdb` on an arm64 Mac: refused before its image is pulled (about 6 GiB for all of them, R1-C #10),
    with why; nothing is written. `mcp add time` there is added without the old "do not run yet" warning."""
    pulled = []
    monkeypatch.setattr(m, "pull_image", lambda image, local, out=print, popen=None: pulled.append(image))
    monkeypatch.setattr(m, "check_pull_room", lambda local, entry: None)
    sources = catalog(tmp_path, [DUCKDB, TIME])
    out = []
    with pytest.raises(ValueError, match="crashes under amd64 emulation") as refused:
        m.add("duckdb", catalogs=sources, out=out.append, unsigned=True)
    assert "nothing was downloaded" in str(refused.value)
    assert pulled == [] and "duckdb" not in m.definitions()
    m.add("time", catalogs=sources, out=out.append, unsigned=True)
    assert pulled and "time" in m.definitions()
    assert not any("do not run yet" in line for line in out), out


def test_add_offers_the_hosts_that_run_it(mac, monkeypatch, tmp_path):
    """No dead end: the refusal of duckdb on this Mac offers to add it on a host of yours (sandbox-ai hosts run HOST --
    mcp add duckdb), as a fix the app shows as a button and a terminal asks once."""
    monkeypatch.setattr(m, "pull_image", lambda *a, **k: pytest.fail("pulled"))
    monkeypatch.setattr(m.machine_module(), "host_names", lambda: ["lab"])
    with pytest.raises(ValueError) as refused:
        m.add("duckdb", catalogs=catalog(tmp_path, [DUCKDB]), out=lambda line: None, unsigned=True)
    fixes = getattr(refused.value, "fixes", [])
    assert [f["commands"] for f in fixes] == [["sandbox-ai hosts run lab -- mcp add duckdb".split()]]


def test_the_cli_add_refuses_with_its_reason(mac, monkeypatch, tmp_path, capsys):
    """Through `sandbox-ai mcp add` (mcp.cli): one line why, status 1, nothing pulled."""
    monkeypatch.setattr(m, "pull_image", lambda *a, **k: pytest.fail("pulled"))
    monkeypatch.setattr(m.machine_module(), "host_names", lambda: [])
    path = catalog(tmp_path, [DUCKDB])[0][1]
    with pytest.raises(ValueError, match="does not run on this Mac yet"):
        m.cli(["add", "duckdb", "-c", path, "--unsigned"])


def test_presets_name_only_what_does_not_run_on_a_mac(monkeypatch):
    presets = load("sandbox_presets_macos_images", "presets.py")
    preset = {"mcp": ["mcp:time", "mcp:duckdb", "hub:binwalk"]}
    monkeypatch.setattr(presets, "machine_arch", lambda: "arm64")
    found = presets.macos_missing(preset, {}, platform="darwin")
    assert len(found) == 1 and "duckdb" in found[0] and "emulation" in found[0], found
    monkeypatch.setattr(presets, "machine_arch", lambda: "amd64")
    assert presets.macos_missing(preset, {}, platform="darwin") == []


# --- the VM's side: mcp_machine.py --internal-machine-run -------------------------------------------------------

BRIDGE = r"""
import json, os, signal, socket, sys, time
sock, out = sys.argv[1], sys.argv[2]
names = ("HOME", "XDG_STATE_HOME", "KEY", "SANDBOX_AI_MACHINE_SIDE", "SANDBOX_AI_MCP_MOUNTS", "PATH")
with open(out, "w") as f:
    json.dump({k: os.environ.get(k) for k in names}, f)
server = socket.socket(socket.AF_UNIX)
server.bind(sock)
server.listen(1)
signal.signal(signal.SIGTERM, lambda *_: (open(out + ".term", "w").close(), sys.exit(0)))
while True:
    time.sleep(0.1)
"""


def test_the_vm_runs_the_bridge_with_the_macs_variables_and_ends_it_with_its_input(tmp_path, monkeypatch):
    """--internal-machine-run as a real process: the first line of its input are the Mac's variables (the server's,
    HOME and XDG folders); the folders are recorded again as this side sees them; the ready file is written once the
    socket is there; the end of its input (the tether stopped) ends the bridge with SIGTERM; podman on its PATH is the
    VM's with the VM's own HOME."""
    state = tmp_path / "state"
    state.mkdir()
    folder = tmp_path / "work"
    folder.mkdir()
    sock = tmp_path / "server.sock"
    script = tmp_path / "bridge.py"
    script.write_text(BRIDGE)
    seen = tmp_path / "seen.json"
    token = "0123456789abcdef"
    given = {"HOME": "/Users/someone", "XDG_STATE_HOME": str(state), "KEY": "value",
             "SANDBOX_AI_MCP_MOUNTS": json.dumps([{"path": str(folder), "dev": 1, "ino": 2}]),
             "PATH": "/opt/homebrew/bin"}
    environment = {**os.environ, "HOME": str(tmp_path / "vmhome"), "XDG_RUNTIME_DIR": str(tmp_path)}
    process = subprocess.Popen([sys.executable, "-I", str(ROOT / "sandbox/mcp_machine.py"), "--internal-machine-run",
                                str(state), token, str(sock), "--", sys.executable, "-I", str(script), str(sock),
                                str(seen)], stdin=subprocess.PIPE, env=environment)
    process.stdin.write((json.dumps(given) + "\n").encode())
    process.stdin.flush()
    ready = mm.ready_file(state, token)
    deadline = time.monotonic() + 20
    while not ready.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert ready.exists()
    found = json.loads(seen.read_text())
    assert found["HOME"] == "/Users/someone" and found["XDG_STATE_HOME"] == str(state) and found["KEY"] == "value"
    assert found["SANDBOX_AI_MACHINE_SIDE"] == "1"
    info = os.stat(folder)
    assert json.loads(found["SANDBOX_AI_MCP_MOUNTS"]) == [{"path": str(folder), "dev": info.st_dev, "ino": info.st_ino}]
    shim = Path(found["PATH"].split(os.pathsep)[0]) / "podman"
    assert "/opt/homebrew/bin" not in found["PATH"]
    assert f"HOME={tmp_path / 'vmhome'}" in shim.read_text()
    process.stdin.close()
    assert process.wait(timeout=30) == 0
    assert Path(str(seen) + ".term").exists() and not ready.exists() and not shim.exists()


def test_the_vm_refuses_a_folder_that_became_a_link(tmp_path):
    target = tmp_path / "elsewhere"
    target.mkdir()
    (tmp_path / "work").symlink_to(target)
    with pytest.raises(ValueError, match="has become a link"):
        mm.recorded_mounts(json.dumps([{"path": str(tmp_path / "work"), "dev": 1, "ino": 2}]))


def test_the_tether_hands_the_variables_on_and_closes_the_pipe_on_sigterm(tmp_path, monkeypatch):
    """--internal-machine-tether as a real process: the variables FORWARD_ENV names (and HOME, SANDBOX_AI_*) on the
    command's standard input, nothing else of its environment; SIGTERM closes that input, which ends the VM's side."""
    out = tmp_path / "got"
    reader = tmp_path / "reader.py"
    reader.write_text("import sys\nfirst = sys.stdin.readline()\nopen(sys.argv[1], 'w').write(first)\n"
                      "sys.stdin.read()\nopen(sys.argv[1] + '.eof', 'w').close()\n")
    environment = {**os.environ, "KEY": "v", "OTHER": "never", "SANDBOX_AI_DEBUG": "1",
                   mm.FORWARD_ENV: json.dumps(["KEY"])}
    process = subprocess.Popen([sys.executable, "-I", str(ROOT / "sandbox/mcp_machine.py"), "--internal-machine-tether",
                                str(tmp_path), "--", sys.executable, "-I", str(reader), str(out)], env=environment)
    deadline = time.monotonic() + 20
    while not out.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    time.sleep(0.2)
    given = json.loads(out.read_text())
    assert given["KEY"] == "v" and given["SANDBOX_AI_DEBUG"] == "1" and "OTHER" not in given and "PATH" not in given
    process.send_signal(signal.SIGTERM)
    assert process.wait(timeout=30) == 0
    assert Path(str(out) + ".eof").exists()


# --- the VM's side of net.py: the Mac's runs -----------------------------------------------------------------------

def test_in_the_vm_the_macs_runs_are_never_taken_for_ended(tmp_path, monkeypatch):
    """A session server's guard in the VM looks up the session's run (net.running): the Mac's launcher PIDs are not
    there, so they are unknown, never "ended" - which would remove a live run's folder from the VM."""
    net = load("sandbox_net_macos_images", "net.py")
    monkeypatch.setenv(mm.MACHINE_SIDE_ENV, "1")
    assert net.alive(2 ** 22 + 12345, 5)
    monkeypatch.delenv(mm.MACHINE_SIDE_ENV)
    assert not net.alive(2 ** 22 + 12345, 5)


def test_in_the_vm_a_session_is_asked_through_podman_exec(monkeypatch):
    """Its supervisor's control socket is in the agent's container: asked as on the Mac (machine_record)."""
    record = {"backend": "podman", "pod": "agent-x"}
    monkeypatch.setattr(sys, "platform", "linux")
    assert not s.machine_record(record)
    monkeypatch.setenv(mm.MACHINE_SIDE_ENV, "1")
    assert s.machine_record(record)
    assert s.machine_record({**record, "podman_url": "ssh://x"}) is False


def test_the_vms_podman_runs_with_the_vms_home_and_without_the_macs_folders(tmp_path):
    """The shim in front of the VM's podman: the VM's HOME, the XDG folders it has none of unset (the Mac, 2026-12-27:
    `env HOME=... -u XDG_CONFIG_HOME` - an option after an assignment - ran `-u` as the command, exit 127)."""
    shim = mm.podman_shim(tmp_path, {"HOME": "/var/home/core", "XDG_DATA_HOME": "/var/home/core/.local/share"},
                          real="/usr/bin/env")
    done = subprocess.run([str(shim)], capture_output=True, text=True, check=True,
                          env={"PATH": "/usr/bin:/bin", "HOME": "/Users/user", "XDG_CONFIG_HOME": "/Users/user/x",
                               "XDG_STATE_HOME": "/Users/user/y"})
    seen = dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)
    assert seen["HOME"] == "/var/home/core" and seen["XDG_DATA_HOME"] == "/var/home/core/.local/share"
    assert not {"XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"} & set(seen)


def test_the_filter_written_on_a_mac_carries_linuxs_numbers(monkeypatch):
    """The servers' system call filter is written on the Mac and read by the VM's Linux: its errors as Linux numbers
    (the Mac, 2026-12-27: Python's errno there has ENOSYS 78 - for Linux EREMCHG -, so clone3 failed with an error the
    C library and qemu do not fall back from: "qemu_thread_create: Remote address changed", every amd64 image)."""
    import errno
    rt = m.launcher().RUNTIME
    monkeypatch.setattr(errno, "ENOSYS", 78)  # (Darwin's)
    monkeypatch.setattr(errno, "EPERM", 1)
    rules = {name: rule for rule in rt.mcp_seccomp_profile()["syscalls"] for name in rule["names"]}
    assert rules["clone3"]["errnoRet"] == 38 and rules["unshare"]["errnoRet"] == 1 and rules["setns"]["errnoRet"] == 1
