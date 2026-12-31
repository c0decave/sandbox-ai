#!/usr/bin/env python3
"""macOS: a catalog MCP server (a container image) runs in podman machine's VM, which is its Linux host.

On Linux an image server's bridge (runtime.py --internal-mcp-serve) runs on the host: it listens on the server's
socket and starts a container for each connection, through the egress guard (mcp_egress.py: the rules loaded into
the container's network namespace with nft before the server runs), under the watch (mcp.py --internal-watch), with
the limits, folders and system call filter of image_command and the gateway of the start's MCP rules (ask_tools).
On a Mac the containers run in podman machine's Linux VM, and a Unix socket does not cross its shared folders: the
agents' sandboxes (in the VM) cannot reach a socket on the Mac. So the same bridge, with the same command line, runs
IN the VM - the VM is the Linux host - and listens in the Podman volume the agents' sandboxes mount
(agent_sandbox.mcp_volume, as a command server's socket on a Mac): nothing of it is built a second time.

  the Mac   mcp_machine.py --internal-machine-tether SOCKDIR -- podman machine ssh -- python3 -I mcp_machine.py
                --internal-machine-run STATE TOKEN SOCKET -- BRIDGE...
            The supervisor the launcher records (its PID; SOCKDIR in its command line, as the bridge's on Linux:
            mcp.status). Its variables (the server's own, secrets among them, and what the bridge is told) go to the
            VM on standard input, never on a command line; the pipe stays open while it runs - SIGTERM closes it.
  the VM    mcp_machine.py --internal-machine-run: the bridge with those variables and the Mac's HOME and XDG folders
            (sandbox-ai's state, configuration and cache are shared with the VM at the same paths), Podman with the
            VM's own (a `podman` in front on PATH restores them), MACHINE_SIDE_ENV set (net.py: the Mac's processes
            are not seen here; the supervisor of a session is asked through podman exec, as on the Mac). The host
            folders are recorded again as the VM sees them (their device numbers are the VM's). Once the socket is
            there it writes STATE/machine-ready-TOKEN (the start waits for that file); when its standard input ends
            (the tether stopped, the Mac's ssh went away) the bridge gets SIGTERM, its group SIGKILL after
            STOP_SECONDS.

A remote server (hosted on the internet, an OAuth login: mcp_remote.py) runs the same way - its relay, mcp_http.py
--remote, in the VM - while its login stays on the Mac (the Keychain, the Mac's refreshes under its lock): the tether
is told the server (OAUTH_ENV, OAUTH_URL_ENV, never forwarded) and the VM's side a token broker (BROKER_ENV "1"); the
VM listens on a Unix socket of its own (in its private folder) that the relay asks, sends each request as one line
{TOKEN_REQUEST: id, "force"} on its standard output, and the tether answers it on the VM's standard input
({"id", "access_token", "expires_at"} or {"id", "error", "login"}: mcp_oauth.broker_answer). The bridge's own output
goes to standard error there. No token is ever on a command line, in a file or in an environment.

What does not run there yet is refused before anything is made or downloaded (unsupported): a server behind a VPN
or linked to a service of its start, one reached at an endpoint of the Mac (Burp's host mode, x64dbg's plugin), one
under Bubblewrap (Linux only), and one whose amd64 image crashes under emulation on an arm64 Mac (EMULATION_FAILS).

Standard library only (it runs in the VM's own Python as well).
"""
import contextlib
import importlib.util
import itertools
import json
import os
from pathlib import Path
import platform
import re
import shlex
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
MACHINE_SIDE_ENV = "SANDBOX_AI_MACHINE_SIDE"  # "1" in the VM's processes of a server's bridge
FORWARD_ENV = "SANDBOX_AI_MACHINE_FORWARD"  # the tether: JSON list of the variables that go to the VM
VM_PYTHON = "python3"  # the VM's (Fedora CoreOS has one)
READY_PREFIX = "machine-ready-"
STOP_SECONDS = 10  # the VM: SIGTERM to the bridge, then its group SIGKILL
TETHER_SECONDS = 15  # the Mac: its standard input closed, then the ssh's group ended
ENV_LIMIT = 1 << 20
# Of the Mac's environment, besides what the launcher names: where sandbox-ai's folders are, the language its texts
# are said in, and sandbox-ai's own settings (SANDBOX_AI_*: the debug log, the system call filter ...).
HOME_ENV = ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME")
LANGUAGE_ENV = ("LANG", "LANGUAGE", "LC_ALL", "LC_MESSAGES")
KEPT_FROM_MAC = (*HOME_ENV, *LANGUAGE_ENV)
OAUTH_ENV = "SANDBOX_AI_MCP_HTTP_OAUTH"  # the tether: the remote server whose login it keeps here (mcp_http.OAUTH_ENV)
OAUTH_URL_ENV = "SANDBOX_AI_MCP_HTTP_OAUTH_URL"  # its URL (the login's record is of that URL)
BROKER_ENV = "SANDBOX_AI_MCP_HTTP_BROKER"  # the VM: "1" from the Mac, the broker's socket for the relay (mcp_http)
TOKEN_REQUEST = "sandbox_ai_token_request"
BROKER_WAIT = 60  # seconds the VM's broker waits for the Mac's answer
NEVER_FORWARDED = {"PATH", "TMPDIR", "XDG_RUNTIME_DIR", "SSH_AUTH_SOCK", FORWARD_ENV, MACHINE_SIDE_ENV, OAUTH_ENV,
                   OAUTH_URL_ENV}
# A catalog image that does not run under emulation (all of them are built for linux/amd64 only; podman machine on an
# arm64 Mac runs them through qemu-user): its repository -> {"arch": the machine's architecture, "why"}. Lifted where
# the image is built for that architecture (image_arch).
EMULATION_FAILS = {
    "ghcr.io/c0decave/sandbox-ai-mcp-duckdb": {
        "arch": "arm64", "entry": "mcp:duckdb",
        "why": "its image is built for amd64 only, and DuckDB crashes under amd64 emulation on an arm64 Mac (qemu: "
               "signal 11 as it loads); it needs an arm64 build in the catalog"},
}


def arch(machine=None):
    """The architecture of this Mac (and so of its podman machine): arm64 or amd64 (MACHINE: platform.machine())."""
    value = (machine or platform.machine() or "").lower()
    return {"aarch64": "arm64", "arm64": "arm64", "x86_64": "amd64", "amd64": "amd64"}.get(value, value)


def repository(image):
    """IMAGE without its digest and tag: ghcr.io/x/y."""
    text = str(image or "").split("@", 1)[0]
    head, _, tail = text.rpartition("/")
    return f"{head}/{tail.split(':', 1)[0]}" if head else tail.split(":", 1)[0]


def image_arch(image, runner=None):
    """The architecture of the local IMAGE (podman image inspect), or None when it is not there or not said."""
    runner = runner or subprocess.run
    try:
        done = runner(["podman", "image", "inspect", "--format", "{{.Architecture}}", str(image)],
                      stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    value = (done.stdout or "").strip().splitlines()
    return arch(value[0]) if done.returncode == 0 and value else None


def emulation_problem(name, definition, machine=None, local_arch=None):
    """Why the image server NAME (DEFINITION) does not run on this Mac's architecture (EMULATION_FAILS), or None.
    LOCAL_ARCH: the architecture of its image where it is there already (image_arch), which lifts it when it fits."""
    known = EMULATION_FAILS.get(repository(definition.get("image")))
    if not known or arch(machine) != known["arch"] or local_arch == known["arch"]:
        return None
    return f"MCP server {name} does not run on this Mac yet: {known['why']}"


def entry_problem(entry, machine=None):
    """emulation_problem for a catalog entry named as a preset names it (ENTRY: "mcp:duckdb"), or None."""
    for image, known in EMULATION_FAILS.items():
        if known.get("entry") == entry:
            return emulation_problem(entry, {"image": image}, machine)
    return None


def unsupported(name, definition, vpn=None, machine=None, local_arch=None):
    """Why the image server NAME (DEFINITION; VPN: the profile a start puts it behind) does not run in podman machine's
    VM yet, or None: said before anything is made or downloaded (`mcp add`, a start's own check, `mcp check`)."""
    if "image" not in definition and "rootfs" in definition:
        return (f"MCP server {name} runs under Bubblewrap, which is Linux only: on macOS its catalog image runs in "
                f"podman machine (sandbox-ai mcp add {name} --backend podman)")
    if isinstance(definition.get("remote"), dict):
        return None  # (its relay runs in the VM, its login stays on the Mac: the tether's token broker)
    if definition.get("endpoint"):
        burp = isinstance(definition.get("burp"), dict)
        return (f"MCP server {name} is reached at its endpoint {definition['endpoint']}: on macOS its relay would run in "
                "podman machine's VM, which does not reach that endpoint yet; not supported on macOS yet"
                + (f" (Burp's container mode runs here: sandbox-ai mcp add burp --as {name} --burp-mode container "
                   "--burp-jar JAR)" if burp else ""))
    if vpn or definition.get("vpn"):
        return (f"MCP server {name} runs behind the VPN {vpn or definition.get('vpn')}: a catalog server behind a VPN "
                f"does not run on macOS yet" + (f" (without it: sandbox-ai mcp set {name} --no-vpn)" if not vpn or
                                                vpn == definition.get("vpn") else ""))
    if definition.get("service_link"):
        return (f"MCP server {name} is linked to a service of its start: not supported on macOS yet (start it without "
                "--mcp-service)")
    return emulation_problem(name, definition, machine, local_arch)


def host_names():
    """The names of your hosts (sandbox-ai hosts: ~/.config/sandbox-ai/hosts.json), [] when there are none or the file
    cannot be read."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("sandbox_ai_hosts_for_machine", HERE / "hosts.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return sorted(module.load())
    except Exception:  # noqa: BLE001 - no hosts known: nothing offered
        return []


def unsupported_fixes(name, definition, vpn=None, fix=None):
    """The fixes (FIX: fixes.fix) of what unsupported() says of server NAME on this Mac: a VPN of its own definition
    taken away (sandbox-ai mcp set NAME --no-vpn; dead-end round R01: the refusal named `--vpn none`, which set a
    profile named "none") - never the VPN a start itself puts in front (VPN, another one: the start's choice). []
    for everything else."""
    own = definition.get("vpn")
    if fix is None or not own or (vpn and vpn != own) or unsupported(name, {**definition, "vpn": None}) is not None:
        return []
    return [fix("mcp", name, f"MCP server {name} runs behind the VPN {own}, which does not run on macOS yet",
                "take its VPN away (it then reaches the network from this Mac's address)",
                [["sandbox-ai", "mcp", "set", name, "--no-vpn"]], duration="seconds",
                security="its connections leave from your own address, not through the VPN", choice=f"mcp-vpn:{name}",
                ident=f"mcp-novpn:{name}")]


def add_refusal(problem, entry_name, fix=None, hosts=None):
    """The ValueError `mcp add ENTRY_NAME` raises on this Mac for PROBLEM (unsupported), before anything is downloaded:
    with a fix for each host of yours that can run it (sandbox-ai hosts run HOST -- mcp add NAME; FIX: fixes.fix), as
    the app's button and a terminal's question."""
    hosts = host_names() if hosts is None else hosts
    error = ValueError(f"{problem}; nothing was downloaded" + (
        f" - it runs on a Linux host of yours: sandbox-ai hosts run {hosts[0]} -- mcp add {entry_name}" if hosts else
        " - it runs on a Linux host (sandbox-ai hosts add NAME USER@HOST, then add it there)"))
    if fix is not None and hosts:
        error.fixes = [fix("mcp-host", f"{entry_name}@{host}", f"{entry_name} on this Mac",
                           f"Add {entry_name} on {host}",
                           commands=[["sandbox-ai", "hosts", "run", host, "--", "mcp", "add", entry_name]], network=True)
                       for host in hosts]
    return error


def ssh(args, machine=None):
    """`podman machine ssh [MACHINE] -- LINE`: ARGS run in podman machine's VM, as its user (rootless Podman's). One
    word, each of ARGS quoted: podman machine ssh joins its words with spaces into a line the VM's shell reads (the
    Mac, 2026-12-27: `sh -c SCRIPT` as words ran `sh -c for` there)."""
    return ["podman", "machine", "ssh", *([machine] if machine else []), "--", shlex.join(str(word) for word in args)]


_tools = {}


def tools_problem(runner=None):
    """Why podman machine's VM cannot run an image server's bridge (it needs python3, and nft and nsenter for the
    egress rules of a server with network), or None; asked once per process."""
    if "problem" in _tools:
        return _tools["problem"]
    runner = runner or subprocess.run
    script = "for t in python3 nft nsenter; do command -v $t >/dev/null 2>&1 || " \
             "[ -x /usr/sbin/$t ] || [ -x /sbin/$t ] || echo $t; done"
    try:
        done = runner(ssh(["sh", "-c", script]), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                      timeout=60, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        _tools["problem"] = f"podman machine ssh did not run ({getattr(exc, 'strerror', None) or exc})"
        return _tools["problem"]
    missing = (done.stdout or "").split()
    if done.returncode != 0:
        why = ((done.stderr or "").strip().splitlines() or [f"status {done.returncode}"])[-1][:300]
        problem = f"podman machine's VM did not answer (podman machine ssh: {why}); is it running? (podman machine start)"
    elif missing:
        problem = (f"podman machine's VM has no {', '.join(missing)}: an image server's bridge and its egress rules run "
                   "there")
    else:
        problem = None
    _tools["problem"] = problem
    return problem


def volume_socket(volume, runner=None):
    """The path in the VM of server.sock in the Podman VOLUME (made when it is not there): where the bridge listens and
    the agents' sandboxes, which mount VOLUME, reach it."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,250}", str(volume)):
        raise ValueError(f"not a volume name: {volume!r}")
    runner = runner or subprocess.run
    made = runner(["podman", "volume", "create", "--ignore", str(volume)], stdin=subprocess.DEVNULL,
                  capture_output=True, text=True, timeout=120, check=False)
    if made.returncode != 0:
        raise ValueError(f"the Podman volume {volume} could not be made: "
                         + ((made.stderr or "").strip().splitlines() or [f"status {made.returncode}"])[-1][:300])
    found = runner(["podman", "volume", "inspect", "--format", "{{.Mountpoint}}", str(volume)],
                   stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
    point = (found.stdout or "").strip()
    if found.returncode != 0 or not point.startswith("/") or "\n" in point:
        raise ValueError(f"the Podman volume {volume} has no folder in the VM ({point[:200] or 'none said'})")
    return f"{point}/server.sock"


def vm_command(command, executable=None):
    """COMMAND (the bridge's command line, made on the Mac) as the VM runs it: the Mac's Python is the VM's python3
    there; everything else (sandbox-ai's files, the server's folders and state) is at the same path in the VM."""
    executable = executable or sys.executable
    return [VM_PYTHON if word == executable else word for word in command]


def forwarded(names, environ=None):
    """{name: value} of the variables that go to the VM: NAMES (the launcher's: the server's own, what its bridge is
    told), the Mac's HOME, XDG folders and language (KEPT_FROM_MAC) and its SANDBOX_AI_* settings."""
    environ = os.environ if environ is None else environ
    wanted = [*KEPT_FROM_MAC, *(key for key in environ if key.startswith("SANDBOX_AI_")), *names]
    return {key: environ[key] for key in dict.fromkeys(wanted)
            if isinstance(key, str) and key in environ and key not in NEVER_FORWARDED}


def tether_command(sockdir, state, token, vm_socket, bridge, executable=None):
    """The Mac's supervisor of the image server whose socket directory is SOCKDIR (STATE its state folder, TOKEN the
    start's): the bridge BRIDGE (as on Linux, its socket VM_SOCKET) in the VM."""
    inner = [VM_PYTHON, "-I", str(HERE / "mcp_machine.py"), "--internal-machine-run", str(state), str(token),
             str(vm_socket), "--", *vm_command(bridge, executable)]
    return [executable or sys.executable, "-I", str(HERE / "mcp_machine.py"), "--internal-machine-tether",
            str(sockdir), "--", *ssh(inner)]


def bridge_command(vm_socket):
    """A connection to the server's socket in the VM from the Mac (mcp check's handshake): mcp_bridge.py there."""
    return ssh([VM_PYTHON, "-I", str(HERE / "mcp_bridge.py"), "--internal-mcp-bridge", str(vm_socket)])


def ready_file(state, token):
    return Path(state) / f"{READY_PREFIX}{token}"


def forget_ready(state):
    """The ready files of earlier starts in STATE, removed."""
    for path in Path(state).glob(f"{READY_PREFIX}*"):
        try:
            path.unlink()
        except OSError:
            pass


def ready_probe(state, token):
    """wait_for_socket's READY for the start TOKEN: the VM wrote its ready file (its bridge listens)."""
    path = ready_file(state, token)
    return lambda: path.is_file()


# --- the Mac: the tether ---------------------------------------------------------------------------------------

def tether_main(argv):
    """--internal-machine-tether SOCKDIR -- COMMAND: COMMAND (podman machine ssh ...) with the variables FORWARD_ENV
    names on its standard input, which stays open until SIGTERM, SIGINT or SIGHUP; its exit status."""
    if len(argv) < 3 or argv[1] != "--":
        print("usage: mcp_machine.py --internal-machine-tether SOCKDIR -- COMMAND", file=sys.stderr)
        return 2
    try:
        names = json.loads(os.environ.get(FORWARD_ENV) or "[]")
    except (ValueError, RecursionError):
        names = []
    given = forwarded([name for name in names if isinstance(name, str)] if isinstance(names, list) else [])
    server, url = os.environ.get(OAUTH_ENV), os.environ.get(OAUTH_URL_ENV)
    broker = bool(server and url)
    if broker:
        given[BROKER_ENV] = "1"
    stopping = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda *_: stopping.set())
    process = subprocess.Popen(argv[2:], stdin=subprocess.PIPE, stdout=subprocess.PIPE if broker else None,
                               start_new_session=True)
    writing = threading.Lock()
    try:
        with writing:
            process.stdin.write((json.dumps(given) + "\n").encode())
            process.stdin.flush()
    except OSError:
        pass
    if broker:
        threading.Thread(target=serve_tokens, args=(process, server, url, writing), name="machine-tokens",
                         daemon=True).start()
    while process.poll() is None and not stopping.wait(0.5):
        pass
    if process.poll() is None:
        end(process, TETHER_SECONDS)
        return 0
    return process.returncode if process.returncode >= 0 else 128 - process.returncode


def oauth_module():
    """mcp_oauth.py beside this file (the Mac's side of a remote server's login), loaded once."""
    loaded = sys.modules.get("sandbox_ai_mcp_oauth_for_machine")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_oauth_for_machine", HERE / "mcp_oauth.py")
        loaded = importlib.util.module_from_spec(spec)
        sys.modules["sandbox_ai_mcp_oauth_for_machine"] = loaded
        spec.loader.exec_module(loaded)
    return loaded


def serve_tokens(process, server, url, writing, out=None):
    """The Mac's token broker: each line of PROCESS's output (the VM's side) that is a token request is answered on
    its input with the login of SERVER at URL (its TokenSource: the Keychain, refreshed under its lock); every other
    line is the bridge's own and goes to OUT (the supervisor's log)."""
    out = out or sys.stdout.buffer
    source = []

    def answer(ident, request):
        try:
            if not source:
                source.append(oauth_module().TokenSource(server, url))
            reply = oauth_module().broker_answer(source[0], request)
        except Exception as exc:  # noqa: BLE001 - its module did not load: said to the relay's client
            reply = {"error": f"the login of {server} could not be read here ({exc})"[:1000]}
        line = (json.dumps({"id": ident, **reply}) + "\n").encode()
        try:
            with writing:
                process.stdin.write(line)
                process.stdin.flush()
        except (OSError, ValueError):
            pass
    for raw in iter(process.stdout.readline, b""):
        try:
            message = json.loads(raw) if raw.startswith(b"{") else None
        except (ValueError, RecursionError):
            message = None
        if isinstance(message, dict) and isinstance(message.get(TOKEN_REQUEST), int):
            threading.Thread(target=answer, args=(message[TOKEN_REQUEST], message), daemon=True).start()
            continue
        with contextlib.suppress(OSError, ValueError):
            out.write(raw)
            out.flush()


def end(process, seconds):
    """PROCESS (the ssh, in a group of its own) ended: its standard input closed (the VM ends the bridge), after
    SECONDS its group SIGTERM, then SIGKILL."""
    try:
        process.stdin.close()
    except OSError:
        pass
    for sig in (None, signal.SIGTERM, signal.SIGKILL):
        if sig is not None:
            try:
                os.killpg(process.pid, sig)
            except (ProcessLookupError, PermissionError):
                return
        try:
            process.wait(timeout=seconds if sig is None else 5)
            return
        except subprocess.TimeoutExpired:
            continue


# --- the VM: the bridge ----------------------------------------------------------------------------------------

def podman_shim(folder, environ, real=None):
    """FOLDER/podman: the VM's podman (REAL) with the VM's own HOME and XDG folders (ENVIRON: the VM's environment) -
    its storage and configuration are the VM's, whatever sandbox-ai's processes were given."""
    real = real or next((os.path.join(d, "podman") for d in ("/usr/bin", "/usr/local/bin", "/bin")
                         if os.access(os.path.join(d, "podman"), os.X_OK)), "/usr/bin/podman")
    # (env's options first: after an assignment, -u would be the command)
    words = ["exec", "env", *[word for key in HOME_ENV if not environ.get(key) for word in ("-u", key)],
             *[f"{key}={environ[key]}" for key in HOME_ENV if environ.get(key)]]
    text = "#!/bin/sh\n" + " ".join(shlex.quote(word) for word in [*words, real]) + ' "$@"\n'
    path = Path(folder) / "podman"
    path.write_text(text)
    path.chmod(0o700)
    return path


def recorded_mounts(text):
    """SANDBOX_AI_MCP_MOUNTS (TEXT: [{"path", "dev", "ino"}], recorded on the Mac) as the VM sees the folders: their
    device and inode here (the bridge compares them before each connection). ValueError for a link or a gone one."""
    records = json.loads(text or "[]")
    found = []
    for record in records if isinstance(records, list) else []:
        path = str(record.get("path")) if isinstance(record, dict) else ""
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode):
            raise ValueError(f"{path} has become a link")
        found.append({"path": path, "dev": info.st_dev, "ino": info.st_ino})
    return json.dumps(found)


def run_main(argv, stdin=None):
    """--internal-machine-run STATE TOKEN SOCKET -- BRIDGE: the bridge, with the Mac's variables (the first line of
    standard input); STATE/machine-ready-TOKEN once SOCKET is there; ended when standard input ends."""
    if len(argv) < 5 or argv[3] != "--":
        print("usage: mcp_machine.py --internal-machine-run STATE TOKEN SOCKET -- COMMAND", file=sys.stderr)
        return 2
    state, token, sock, command = argv[0], argv[1], argv[2], argv[4:]
    if not re.fullmatch(r"[0-9a-f]{8,64}", token):
        print("mcp_machine.py: not a start's token", file=sys.stderr)
        return 2
    stream = stdin or sys.stdin.buffer
    try:
        given = json.loads(stream.readline(ENV_LIMIT) or b"{}")
        if not isinstance(given, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in given.items()):
            raise ValueError("not a table of variables")
        if "SANDBOX_AI_MCP_MOUNTS" in given:
            given["SANDBOX_AI_MCP_MOUNTS"] = recorded_mounts(given["SANDBOX_AI_MCP_MOUNTS"])
    except (OSError, ValueError, RecursionError) as exc:
        print(f"agent-sandbox: MCP server: its start in podman machine's VM was refused: {exc}", file=sys.stderr,
              flush=True)
        return 1
    folder = tempfile.mkdtemp(prefix="sandbox-ai-machine-", dir=os.environ.get("XDG_RUNTIME_DIR") or None)
    environment = {key: value for key, value in os.environ.items() if key not in HOME_ENV}
    podman_shim(folder, os.environ)
    wants_broker = given.pop(BROKER_ENV, None) == "1"
    environment.pop(BROKER_ENV, None)
    environment.update({key: value for key, value in given.items() if key not in NEVER_FORWARDED})
    broker = None
    if wants_broker:  # (a remote server's relay: its tokens asked of the Mac, on a socket of this folder alone)
        broker = Broker(Path(folder) / "tokens.sock", out=sys.stdout.buffer)
        environment[BROKER_ENV] = str(broker.path)
    environment["PATH"] = folder + os.pathsep + os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin")
    environment[MACHINE_SIDE_ENV] = "1"
    ready = ready_file(state, token)
    try:
        Path(sock).unlink()
    except OSError:
        pass
    child = subprocess.Popen(command, env=environment, stdin=subprocess.DEVNULL, start_new_session=True,
                             stdout=2 if broker is not None else None)  # (standard output: the broker's to the Mac)
    ended = threading.Event()

    def stop(*_):
        ended.set()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, stop)

    def watch_input():
        try:
            if broker is None:
                while stream.read(4096):
                    pass
            else:  # (the Mac's answers to the broker's requests, one line each)
                for line in iter(lambda: stream.readline(ENV_LIMIT), b""):
                    broker.deliver(line)
        except (OSError, ValueError):
            pass
        ended.set()
    threading.Thread(target=watch_input, daemon=True).start()
    written = False
    try:
        while child.poll() is None and not ended.is_set():
            if not written and os.path.exists(sock):
                try:
                    ready.write_text(json.dumps({"pid": os.getpid(), "bridge": child.pid}))
                    written = True
                except OSError:
                    pass
            ended.wait(0.05 if not written else 0.5)
        if child.poll() is None:
            stop_child(child)
        end_group(child.pid)  # (what of its connections is left: they are its own)
        code = child.wait()
    finally:
        if broker is not None:
            broker.close()
        for path in (ready, Path(folder) / "podman", Path(folder) / "tokens.sock"):
            try:
                path.unlink()
            except OSError:
                pass
        try:
            os.rmdir(folder)
        except OSError:
            pass
    return code if code >= 0 else 128 - code


class Broker:
    """The VM's side of the token broker: a Unix socket at PATH (0600, in the run's private folder) where the relay
    (mcp_oauth.BrokerSource) asks for the login's token; each request goes to the Mac as one line on OUT (TOKEN_REQUEST)
    and its answer (deliver: a line of standard input) back to the relay. Nothing of it is kept here."""

    def __init__(self, path, out, wait=BROKER_WAIT):
        self.path, self.out, self.wait = Path(path), out, wait
        self.waiting, self.lock, self.writing = {}, threading.Lock(), threading.Lock()
        self.counter = itertools.count(1)
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        old = os.umask(0o177)
        try:
            self.server.bind(str(self.path))
        finally:
            os.umask(old)
        os.chmod(self.path, 0o600)
        self.server.listen(16)
        self.thread = threading.Thread(target=self.serve, name="machine-broker", daemon=True)
        self.thread.start()

    def serve(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self.handle, args=(conn,), daemon=True).start()

    def handle(self, conn):
        with conn:
            try:
                conn.settimeout(self.wait + 30)
                with conn.makefile("rb") as reading:
                    request = json.loads(reading.readline(4096) or b"{}")
            except (OSError, ValueError, RecursionError):
                return
            ident = next(self.counter)
            slot = {"event": threading.Event()}
            with self.lock:
                self.waiting[ident] = slot
            line = (json.dumps({TOKEN_REQUEST: ident, "force": bool(isinstance(request, dict) and
                                                                    request.get("force"))}) + "\n").encode()
            try:
                with self.writing:
                    self.out.write(line)
                    self.out.flush()
            except (OSError, ValueError):
                slot["reply"] = {"error": "the Mac's side of this server's login is gone"}
                slot["event"].set()
            if not slot["event"].wait(self.wait):
                slot["reply"] = {"error": f"the Mac did not give this server's login within {self.wait} s"}
            with self.lock:
                self.waiting.pop(ident, None)
            reply = {key: value for key, value in (slot.get("reply") or {}).items()
                     if key in ("access_token", "expires_at", "error", "login")}
            with contextlib.suppress(OSError):
                conn.sendall(json.dumps(reply).encode() + b"\n")

    def deliver(self, line):
        """An answer of the Mac (a line of standard input): handed to the request it names."""
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            return
        if not isinstance(message, dict):
            return
        with self.lock:
            slot = self.waiting.get(message.get("id"))
        if slot is not None:
            slot["reply"] = message
            slot["event"].set()

    def close(self):
        with contextlib.suppress(OSError):
            self.server.shutdown(socket.SHUT_RDWR)  # (accept() ends)
        self.thread.join(5)
        with contextlib.suppress(OSError):
            self.server.close()
        with self.lock:
            waiting = list(self.waiting.values())
        for slot in waiting:
            slot.setdefault("reply", {"error": "the server's relay ends"})
            slot["event"].set()


def stop_child(child, seconds=None):
    """The bridge CHILD ended as on Linux: SIGTERM (it ends its connections), SIGKILL after SECONDS."""
    try:
        child.send_signal(signal.SIGTERM)
        child.wait(timeout=STOP_SECONDS if seconds is None else seconds)
    except ProcessLookupError:
        return
    except subprocess.TimeoutExpired:
        child.kill()


def end_group(group, seconds=5.0, clock=time.monotonic):
    """What is left of the process group GROUP (the bridge's: its connections' watches and podman run lines): SIGTERM
    (podman run passes it to its container, which --rm then removes), SIGKILL for what is still there after SECONDS."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(group, sig)
        except (ProcessLookupError, PermissionError):
            return
        deadline = clock() + seconds
        while clock() < deadline:
            try:
                os.killpg(group, 0)
            except (ProcessLookupError, PermissionError):
                return
            time.sleep(0.1)


def main(argv):
    if len(argv) > 1 and argv[1] == "--internal-machine-tether":
        return tether_main(argv[2:])
    if len(argv) > 1 and argv[1] == "--internal-machine-run":
        return run_main(argv[2:])
    print("usage: mcp_machine.py --internal-machine-tether|--internal-machine-run ...", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
