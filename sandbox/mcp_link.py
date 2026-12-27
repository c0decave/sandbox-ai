#!/usr/bin/env python3
"""An MCP server's link to one port of one service of its start (--mcp-service; docs/design/mcp-service-link.md).

A service runs in the agent's Podman pod, an MCP image server in a container of its own per connection: their network
namespaces never meet. --mcp-service NAME:VAR=SERVICE:PORT gives the server NAME exactly one way in: 127.0.0.1:PORT of
its own container, which is PORT of the service SERVICE, and nothing else of the run.

Each connection of such a server goes through mcp_egress.py's guard; between `podman init` (its namespace made,
nothing of the server run) and `podman start` the guard opens the link (open_link):
  - the service's container is found by its labels (sandbox-ai.run=RUN, sandbox-ai.service=SERVICE): exactly one,
    running, of this run; its PID 1 and its ID from podman;
  - the forwarder (this file, --internal-forward, under `podman unshare`: root of rootless Podman's user namespace,
    which owns both namespaces) binds 127.0.0.1:PORT in the connection container's network namespace, then enters the
    service's (/proc/PID/ns/net) and stays there, and says READY - only then the server starts;
  - for each TCP connection it checks that the service still runs (a pidfd of its PID 1) and that every socket
    listening on PORT for 127.0.0.1 there is held by a process of the service's container (listener_problem): an agent
    that bound the port after the service ended is never reached. Then it connects to 127.0.0.1:PORT there and copies
    bytes both ways; at most MAX_CONNECTIONS at once. It ends when its stdin closes (the guard ended) or the service.
No packet of the link leaves a network interface (loopback to loopback through this process): neither through a VPN's
tunnel nor around it. Tool rules, the relay, the records and the server's own egress rules are as without it.

Threat model: a compromised linked server gains the service's one port - what the service does for whoever reaches it
(an adb server: its device, its own commands); never the agent's sandbox, other ports or services, the proxy, the host.

  mcp_link.py --internal-forward CONFIG     (CONFIG: base64 JSON {listen, pid, id, port}; run by open_link)

Linux only (pidfd: Linux 5.3). Standard library only.
"""
import base64
import contextlib
import ctypes
import json
import os
from pathlib import Path
import re
import select
import socket
import struct
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
RUN_LABEL = "sandbox-ai.run"  # (agent_sandbox.RUN_LABEL: every container of a run)
SERVICE_LABEL = "sandbox-ai.service"  # (services.SERVICE_LABEL: a service's container)
ADDRESS = "127.0.0.1"
READY = "ready"
MAX_CONNECTIONS = 16
READY_SECONDS = 30
CONNECT_SECONDS = 10
CLONE_NEWNET = 0x40000000
CONTAINER_ID = re.compile(r"[0-9a-f]{64}")
NETNS_PATH = re.compile(r"/[A-Za-z0-9_./-]{1,250}")
RUN_ID = re.compile(r"[A-Za-z0-9_.-]{1,80}")
SERVICE_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,23}")  # (services.SERVICE_NAME)
LISTEN = "0A"
# The addresses whose listeners take a connection to 127.0.0.1 (IPv4 any, and IPv6's any and its mapped forms).
TAKES_LOOPBACK = {"127.0.0.1", "0.0.0.0", "::", "::ffff:127.0.0.1", "::ffff:0.0.0.0"}


def encoded(config):
    return base64.urlsafe_b64encode(json.dumps(config, separators=(",", ":"), sort_keys=True).encode()).decode()


def decoded(text):
    """The forwarder's CONFIG, checked: {listen: a namespace's path, pid, id: a container's, port}."""
    try:
        config = json.loads(base64.urlsafe_b64decode(str(text).encode()))
    except (ValueError, RecursionError):
        raise ValueError("the link's configuration is not readable") from None
    if not isinstance(config, dict) or set(config) != {"listen", "pid", "id", "port"} or \
            not isinstance(config["listen"], str) or not NETNS_PATH.fullmatch(config["listen"]) or \
            ".." in config["listen"].split("/") or not isinstance(config["pid"], int) or config["pid"] < 2 or \
            not isinstance(config["id"], str) or not CONTAINER_ID.fullmatch(config["id"]) or \
            not isinstance(config["port"], int) or not 0 < config["port"] < 65536:
        raise ValueError("the link's configuration is not one of a link")
    return config


def checked_link(value):
    """{service, port, run} of a guard's "link", checked; ValueError otherwise."""
    if not isinstance(value, dict) or set(value) != {"service", "port", "run"} or \
            not isinstance(value["service"], str) or not SERVICE_NAME.fullmatch(value["service"]) or \
            not isinstance(value["port"], int) or not 0 < value["port"] < 65536 or \
            not isinstance(value["run"], str) or not RUN_ID.fullmatch(value["run"]):
        raise ValueError("the MCP server's link to a service is not one of a link")
    return value


# --- the guard's side: the service found, the forwarder started --------------------------------------------------

def podman_answer(run, command, what, timeout=60):
    try:
        done = run(command, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise ValueError(f"{what}: podman did not answer within {timeout} s") from None
    except OSError as exc:
        raise ValueError(f"{what}: {exc}") from None
    if done.returncode != 0:
        raise ValueError(f"{what} failed: {(done.stderr or '').strip()[-300:] or done.returncode}")
    return (done.stdout or "").strip()


def find_service(podman, link, run):
    """(container ID, PID) of the service LINK names in the run LINK["run"]: exactly one container with both labels,
    running, its labels as asked. ValueError otherwise."""
    link = checked_link(link)
    service = link["service"]
    ids = podman_answer(run, [*podman, "ps", "--no-trunc", "--filter", f"label={RUN_LABEL}={link['run']}",
                              "--filter", f"label={SERVICE_LABEL}={service}", "--format", "{{.ID}}"],
                        "looking for the service's container").split()
    if not ids:
        raise ValueError(f"no running container of the service {service} in the run {link['run']}: the link to "
                         f"{service}:{link['port']} has nothing to reach (did the service end?)")
    if len(ids) > 1 or not CONTAINER_ID.fullmatch(ids[0]):
        raise ValueError(f"more than one container (or none known) is the service {service} of the run {link['run']}")
    fields = podman_answer(run, [*podman, "container", "inspect", "--format",
                                 "{{.State.Running}}|{{.State.Pid}}|{{index .Config.Labels \"" + RUN_LABEL + "\"}}|"
                                 "{{index .Config.Labels \"" + SERVICE_LABEL + "\"}}", ids[0]],
                           "asking about the service's container").split("|")
    if len(fields) != 4:
        raise ValueError("podman's answer about the service's container is not understood")
    running, pid, owner, name = fields
    if running != "true" or not pid.isdigit() or int(pid) < 2:
        raise ValueError(f"the service {service} does not run: the link to {service}:{link['port']} is not opened")
    if owner != link["run"] or name != service:
        raise ValueError(f"the container found for the service {service} is not this run's ({owner!r}, {name!r})")
    return ids[0], int(pid)


def forwarder_command(podman, listen, container, pid, port):
    return [*podman, "unshare", sys.executable, "-I", str(HERE / "mcp_link.py"), "--internal-forward",
            encoded({"listen": listen, "pid": pid, "id": container, "port": port})]


def open_link(podman, link, listen, run=None, popen=None, timeout=READY_SECONDS):
    """The forwarder of one connection whose container's network namespace is LISTEN (its path), started and READY:
    127.0.0.1:PORT there is the service's PORT. Its stdin is its lifeline (close_link). ValueError otherwise (nothing
    left running)."""
    run = run or subprocess.run
    popen = popen or subprocess.Popen
    link = checked_link(link)
    if not isinstance(listen, str) or not NETNS_PATH.fullmatch(listen):
        raise ValueError(f"the server's network namespace is not known ({str(listen)[:80]!r})")
    container, pid = find_service(podman, link, run)
    process = popen(forwarder_command(podman, listen, container, pid, link["port"]), stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, text=True)
    try:
        ready, _, _ = select.select([process.stdout], [], [], timeout)
        line = process.stdout.readline().strip() if ready else ""
    except (OSError, ValueError):
        line = ""
    if line != READY:
        close_link(process)
        raise ValueError(f"the link to {link['service']}:{link['port']} was not opened: "
                         + (line[:300] or f"its forwarder said nothing within {timeout} s"))
    return process


def close_link(process):
    """The forwarder ended: its lifeline closed, then killed if it lingers."""
    if process is None:
        return
    with contextlib.suppress(OSError, ValueError, AttributeError):
        if process.stdin:
            process.stdin.close()
    with contextlib.suppress(OSError, ValueError, AttributeError, subprocess.SubprocessError):
        if process.poll() is None:
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


# --- the forwarder's checks: is what listens the service's? -------------------------------------------------------

def socket_address(text):
    """The address of a /proc/net/tcp{,6} field (the kernel prints each 32-bit word as a number of this host's byte
    order), or None."""
    try:
        if len(text) == 8:
            return socket.inet_ntop(socket.AF_INET, struct.pack("=I", int(text, 16)))
        if len(text) == 32:
            return socket.inet_ntop(socket.AF_INET6, b"".join(struct.pack("=I", int(text[i:i + 8], 16))
                                                              for i in range(0, 32, 8)))
    except (ValueError, OSError, struct.error):
        return None
    return None


def listening_inodes(port, texts):
    """{inode} of the sockets in TEXTS (/proc/net/tcp and tcp6 of a namespace) listening on PORT for 127.0.0.1."""
    found = set()
    for text in texts:
        for line in str(text).splitlines()[1:]:
            fields = line.split()
            if len(fields) < 10 or fields[3] != LISTEN:
                continue
            address, _, number = fields[1].partition(":")
            try:
                if int(number, 16) != port:
                    continue
            except ValueError:
                continue
            if socket_address(address) in TAKES_LOOPBACK and fields[9].isdigit():
                found.add(fields[9])
    return found


def process_tree(pid, proc=Path("/proc")):
    """{pid} of PID and every process below it (their /proc/N/stat's parent)."""
    parents = {}
    with contextlib.suppress(OSError):
        for entry in os.listdir(proc):
            if not entry.isdigit():
                continue
            with contextlib.suppress(OSError, ValueError, IndexError):
                stat = (Path(proc) / entry / "stat").read_text()
                parents[int(entry)] = int(stat.rpartition(")")[2].split()[1])
    tree, added = {pid}, True
    while added:
        added = False
        for child, parent in parents.items():
            if parent in tree and child not in tree:
                tree.add(child)
                added = True
    return tree


def held_sockets(pids, proc=Path("/proc")):
    """{inode} of the sockets the processes PIDS hold open."""
    found = set()
    for pid in pids:
        folder = Path(proc) / str(pid) / "fd"
        with contextlib.suppress(OSError):
            for entry in os.listdir(folder):
                with contextlib.suppress(OSError):
                    target = os.readlink(folder / entry)
                    match = re.fullmatch(r"socket:\[([0-9]+)\]", target)
                    if match:
                        found.add(match[1])
    return found


def listener_problem(port, pid, texts, proc=Path("/proc")):
    """Why a connection to 127.0.0.1:PORT would not reach the service whose PID 1 is PID, or None: something must
    listen there, and every listener that takes it must be held by a process of the service's tree."""
    inodes = listening_inodes(port, texts)
    if not inodes:
        return f"nothing listens on port {port} of the service"
    if not inodes <= held_sockets(process_tree(pid, proc), proc):
        return f"a socket listening on port {port} is not the service's (another process bound it): refused"
    return None


def service_identity_problem(pid, container, proc=Path("/proc")):
    """Why PID is not the container CONTAINER's process, or None: where Podman gives its containers cgroups of their
    own (libpod-ID), PID's must name it."""
    try:
        text = (Path(proc) / str(pid) / "cgroup").read_text()
    except OSError:
        return f"process {pid} is not the container {container[:12]}'s: it is gone"
    if "libpod" in text and container not in text:
        return f"process {pid} is not the container {container[:12]}'s (its cgroup names another)"
    return None


# --- the forwarder ---------------------------------------------------------------------------------------------------

def setns(fd, libc=None):
    libc = libc or ctypes.CDLL(None, use_errno=True)
    if libc.setns(fd, CLONE_NEWNET) != 0:
        error = ctypes.get_errno()
        raise OSError(error, f"setns: {os.strerror(error)}")


def copy(source, target, done):
    """Bytes from SOURCE to TARGET until SOURCE ends; then TARGET's writing half is shut."""
    try:
        while True:
            data = source.recv(65536)
            if not data:
                break
            target.sendall(data)
    except OSError:
        pass
    finally:
        with contextlib.suppress(OSError):
            target.shutdown(socket.SHUT_WR)
        done()


def pair(client, port, log, finished):
    """CLIENT (accepted in the server's namespace) joined to 127.0.0.1:PORT (this thread's namespace: the service's).
    (What listens there was checked just before - listener_problem; between that check and this connect the service
    would have to end and another process bind the port within microseconds.)"""
    try:
        upstream = socket.create_connection((ADDRESS, port), timeout=CONNECT_SECONDS)
        upstream.settimeout(None)
        client.settimeout(None)
    except OSError as exc:
        log(f"the service's port {port} did not take the connection: {exc}")
        client.close()
        finished()
        return
    left = [2]
    lock = threading.Lock()

    def one_done():
        with lock:
            left[0] -= 1
            last = left[0] == 0
        if last:
            for end in (client, upstream):
                with contextlib.suppress(OSError):
                    end.close()
            finished()
    threading.Thread(target=copy, args=(client, upstream, one_done), daemon=True).start()
    threading.Thread(target=copy, args=(upstream, client, one_done), daemon=True).start()


def serve(listener, port, service_gone, lifeline, check, log, limit=MAX_CONNECTIONS):
    """Accept on LISTENER until LIFELINE (a descriptor) ends or SERVICE_GONE (the service's pidfd) is readable; each
    connection joined to the service's PORT once CHECK() names no problem, at most LIMIT at once."""
    active = [0]
    lock = threading.Lock()

    def finished():
        with lock:
            active[0] -= 1
    try:
        while True:
            ready, _, _ = select.select([listener, service_gone, lifeline], [], [])
            if service_gone in ready:
                log("the service ended: the link is closed")
                return
            if lifeline in ready:
                return
            try:
                client, _ = listener.accept()
            except OSError:  # (a connection that went before it was taken)
                continue
            with lock:
                full = active[0] >= limit
            problem = f"at most {limit} connections at once" if full else check()
            if problem:
                log(f"connection refused: {problem}")
                client.close()
                continue
            with lock:
                active[0] += 1
            try:
                threading.Thread(target=pair, args=(client, port, log, finished), daemon=True).start()
            except RuntimeError:  # no thread to be had (the pids limit): this connection only, its count given back
                log("connection refused: no thread could be started")
                client.close()
                finished()
                time.sleep(0.1)
    finally:
        listener.close()


def forward(config, out=None, libc=None, proc=Path("/proc")):
    """--internal-forward: the listener in the server's namespace, this process in the service's, READY said, then
    serve until the guard (stdin) or the service ends. Returns 0; ValueError/OSError before READY say why."""
    out = out or sys.stdout
    log = lambda text: print(f"sandbox-ai mcp: link: {text}", file=sys.stderr, flush=True)  # noqa: E731
    libc = libc or ctypes.CDLL(None, use_errno=True)
    pid, port = config["pid"], config["port"]
    if not hasattr(os, "pidfd_open"):  # (macOS: the service runs in podman machine's VM, never linked from here)
        raise ValueError("a link into a service's network namespace needs Linux (pidfd, setns)")
    gone = os.pidfd_open(pid)
    problem = service_identity_problem(pid, config["id"], proc)
    if problem:
        raise ValueError(problem)
    service_ns = os.open(f"{proc}/{pid}/ns/net", os.O_RDONLY | os.O_CLOEXEC)
    server_ns = os.open(config["listen"], os.O_RDONLY | os.O_CLOEXEC)
    if select.select([gone], [], [], 0)[0]:
        raise ValueError("the service ended before the link was opened")
    setns(server_ns, libc)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.bind((ADDRESS, port))
    except OSError as exc:
        raise ValueError(f"the port {port} is taken in the server's container: {exc.strerror or exc}") from None
    listener.listen(MAX_CONNECTIONS)
    setns(service_ns, libc)  # this thread (and every thread it starts) in the service's namespace from here on
    os.close(server_ns)
    os.close(service_ns)

    def check():
        texts = []
        for name in ("tcp", "tcp6"):
            with contextlib.suppress(OSError):
                texts.append((Path(proc) / "thread-self" / "net" / name).read_text())
        return listener_problem(port, pid, texts, proc)
    print(READY, file=out, flush=True)
    serve(listener, port, gone, sys.stdin.fileno(), check, log)
    return 0


def main(argv):
    if len(argv) == 2 and argv[0] == "--internal-forward":
        try:
            return forward(decoded(argv[1]))
        except (ValueError, OSError) as exc:
            print(f"the link's forwarder did not start: {exc}", flush=True)  # (the guard reads it instead of READY)
            return 125
    print("mcp_link.py is used by sandbox-ai mcp (see its docstring)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
