#!/usr/bin/env python3
"""sandbox-ai llm tunnel: a shared LLM server a host cannot reach, reached through a tunnel from this machine.

  sandbox-ai llm tunnel NAME HOST [--check] [--yes] [--run RUN] [--json]
                                  --check: whether HOST reaches NAME (llm share) directly, or a tunnel is possible
                                  else: open the tunnel and hold it until it is closed (SIGTERM, ^C, or RUN's end)
  sandbox-ai llm tunnels [--json] [--close ID | --close-all]
                                  the tunnels open now (one per start), and close them
  sandbox-ai hosts run HOST [--llm-tunnel yes|no|ask] -- AGENT --llm NAME ...
                                  a start on HOST whose --llm server HOST cannot reach: asked about the tunnel
                                  (--llm-tunnel yes|no answers it), made for this start, closed with it

A server shared from this machine (llm share) is reached by each host from its own network: where a host cannot reach
it but this machine can (another network, a firewall between them), a tunnel is offered - only offered: it is made after
the human says yes (a question; --llm-tunnel yes / --yes), never by itself.

The tunnel is one SSH connection of this machine to the host, over the host's own entry of sandbox-ai hosts:

  ssh ... -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=4
         -R 127.0.0.1:PORT:SERVER:SERVERPORT  USER@HOST

PORT is a free one on the host (asked of it), bound to the host's loopback only (127.0.0.1: never its network), the
forward made from this machine to the server's address as it is registered. The start there is given --llm-via PORT:
its --llm server is then 127.0.0.1:PORT on that host and the sandbox reaches it as it reaches any port of the host's
loopback, through --allow-host-port PORT - the sandbox's firewall and connection proxy see and log it as they do any
other connection; nothing passes them. Plain http only (a certificate names the server's address, not 127.0.0.1), and
no server that needs a VPN profile.

One tunnel per start: it ends with the start (hosts run: when the command ends; the app: when the run is gone from the
host's list, RUN), and is made again when the connection drops (1, 2, 5, 10, 30 seconds apart). Its record is kept in
~/.config/sandbox-ai/llm-tunnels/ while it is open (llm tunnels lists it; one whose process is gone is closed and its
ssh stopped). Opened, dropped, made again and closed are lines of launcher.log (the server's address, never a key).

The administrator's policy may forbid it: "forbid": ["--llm-via"] (the option the start there takes).

Standard library only; llm.py hands itself over (bind)."""
import contextlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time

OPTION = "--llm-via"      # the launcher option the start on the host gets; the policy forbids it by this name
POLICY_FILE = Path("/etc/sandbox-ai/policy.json")  # the administrator's policy (agent_sandbox.POLICY_FILE)
SETTLE = 2.0              # seconds ssh must stay up before the tunnel counts as made
BACKOFF = (1, 2, 5, 10, 30)  # seconds before ssh is started again after a drop
RUN_POLL = 15             # seconds between two looks at whether the run is still on the host
RUN_GRACE = 1800          # seconds a run may take to appear on the host (its preparation: images ...) before it counts as gone
ASK_TIMEOUT = 90          # seconds a command on the host may take (the free port, the check through the tunnel)
LIMIT = 1 << 16           # bytes of a tunnel's record
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}")
OFFER_KEYS, MAKE_KEYS = ("hosts", "reach_here", "forbidden", "get"), ("hosts", "spawn", "settle", "run")
STATES = ("direct", "possible", "unreachable", "forbidden", "unsupported", "none", "unknown")

_llm = None


def bind(module):
    """llm.py (the module that loaded this one)."""
    global _llm
    _llm = module


def llm():
    global _llm
    if _llm is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("sandbox_llm_for_tunnel", Path(__file__).resolve().parent / "llm.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _llm = loaded
    return _llm


def share():
    return llm().share_module()


def hosts_module():
    return share().hosts_module()


def printable(text):
    return share().printable(text)


def log(level, message):
    llm().LOG.log(level, "llm", message)


class TunnelError(ValueError):
    """Why a tunnel is not offered or not made (words for a human)."""


# --- the policy -------------------------------------------------------------------------------------------------

def policy_forbids(load=None):
    """(forbidden, why): the administrator's policy forbids the option the start takes (OPTION); a policy that cannot
    be read forbids it too (fail closed, as the launcher does)."""
    if load is None and not os.path.lexists(POLICY_FILE):
        return False, None  # (no policy: the launcher is not loaded for nothing)
    try:
        if load is None:
            import importlib.util
            spec = importlib.util.spec_from_file_location("agent_sandbox_for_tunnel",
                                                          Path(__file__).resolve().parent / "agent_sandbox.py")
            launcher = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(launcher)
            def load():
                return launcher.load_policy(POLICY_FILE)
        policy = load() or {}
    except (OSError, ValueError) as exc:
        return True, f"the administrator's policy cannot be read ({printable(exc)}): no tunnel"
    if any(str(entry).split("=", 1)[0] == OPTION for entry in policy.get("forbid") or []):
        return True, f"the administrator's policy forbids {OPTION}: no tunnel to an LLM server"
    return False, None


# --- what is offered ---------------------------------------------------------------------------------------------

def server_target(endpoint):
    """(address, port) the tunnel's far end connects to from this machine, or a TunnelError why none can be made."""
    parsed = endpoint["parsed"]
    if parsed["scheme"] != "http":
        raise TunnelError(f"{endpoint['name']} is reached with https: its certificate names {parsed['host']}, not the "
                          "127.0.0.1 a tunnel ends at (plain http servers only)")
    if endpoint.get("vpn"):
        raise TunnelError(f"{endpoint['name']} needs the VPN profile {endpoint['vpn']}, which a tunnel from this machine "
                          "does not bring up")
    if parsed["loopback"]:
        raise TunnelError(f"{endpoint['name']} is on this machine's loopback: it is not shared")
    return parsed["hostform"], parsed["port"]


def shared_origin(name):
    """This machine's name as the hosts know it (llm share), or a TunnelError when NAME is not shared from here."""
    sharing = share()
    document = sharing.load_shares() if sharing.shares_path().exists() else {"shares": {}}
    entry = document["shares"].get(name)
    if entry is None or entry.get("removing") or not document.get("origin"):
        raise TunnelError(f"{name} is not shared with the hosts (sandbox-ai llm share {name}): a tunnel is made for "
                          "a shared server only")
    return document["origin"]


def ask_host(host, args, input=None, timeout=ASK_TIMEOUT, hosts=None):
    """The JSON object `sandbox-ai ARGS` printed on HOST; a TunnelError when it did not answer or refused."""
    status, said, err = (hosts or hosts_module()).run(host, args, input=input, timeout=timeout)
    if status in share().OFFLINE:
        raise TunnelError(f"{host} did not answer over SSH ({printable((err or '').strip()[-200:]) or status})")
    try:
        found = json.loads(said)
    except (ValueError, RecursionError):
        older = getattr(hosts or hosts_module(), "too_old_there", None)  # (its version, never the words: B2)
        if older is not None and older(host, status, said, err):
            text = f"the sandbox-ai of {host} is too old for tunnels: update it there (sandbox-ai hosts update {host})"
            # (its update offered on a terminal and done there, then asked once more - dead-end r9 s5a)
            updating = getattr(hosts or hosts_module(), "update_offered", None)
            if updating is not None and updating(host, text, again="ask it again"):
                return ask_host(host, args, input, timeout, hosts)
            raise TunnelError(text) from None
        raise TunnelError(f"{host}: exit status {status}: {printable((err or said).strip()[-300:])}") from None
    if not isinstance(found, dict) or not found.get("ok"):
        said_error = found.get("error") if isinstance(found, dict) else None
        raise TunnelError(f"{host}: " + (printable(said_error) if said_error else f"refused (exit status {status})"))
    return found


def offer(name, host, hosts=None, reach_here=None, forbidden=None, get=None):
    """What a tunnel to NAME on HOST comes to: {"name", "host", "state", "reason", "server"} with state one of
    "direct" (HOST reaches the server itself), "possible" (it does not, this machine does), "unreachable" (neither),
    "forbidden" (the policy), "unsupported" (https, a VPN), "none" (NAME is not shared, or not copied to HOST yet) and
    "unknown" (HOST did not answer). Nothing is changed."""
    found = {"name": name, "host": host, "state": "none", "reason": None, "server": None}
    llm_ = llm()
    hosts = hosts or hosts_module()
    try:
        endpoint = llm_.endpoint(name)
        origin = shared_origin(name)
    except (OSError, ValueError) as exc:
        found["reason"] = printable(exc)
        return found
    if host not in hosts.load():
        found["reason"] = f"no host {printable(host)} in sandbox-ai hosts"
        return found
    stop, why = forbidden() if callable(forbidden) else (policy_forbids() if forbidden is None else forbidden)
    if stop:
        return {**found, "state": "forbidden", "reason": why}
    try:
        answer = ask_host(host, ["llm", "receive", "--from", origin, "--check", name], hosts=hosts)
    except TunnelError as exc:
        return {**found, "state": "unknown", "reason": printable(exc)}
    if not answer.get("present"):
        return {**found, "reason": f"{name} is not copied to {host} yet (sandbox-ai llm sync {name})"}
    if answer.get("reachable"):
        return {**found, "state": "direct", "reason": f"{host} reaches {name} itself"}
    try:
        address, port = server_target(endpoint)
    except TunnelError as exc:
        return {**found, "state": "unsupported", "reason": printable(exc)}
    found["server"] = f"{address}:{port}"
    sharing = share()
    getter = get or llm_.load_secret_store_module().get
    if reach_here is not None:
        reachable, error = reach_here(endpoint)
    else:
        reachable, _, error = sharing.reach(endpoint, sharing.key_states(endpoint, getter), getter)
    if not reachable:
        return {**found, "state": "unreachable",
                "reason": f"neither {host} nor this machine reaches {name}" + (f" ({printable(error)})" if error else "")}
    return {**found, "state": "possible", "reason": f"{host} does not reach {name} ({printable(answer.get('reach_error') or 'no answer')}), "
                                                   "this machine does"}


def offer_text(found):
    """The question's sentence for a "possible" offer (and its one line otherwise)."""
    if found["state"] != "possible":
        return f"{found['name']} on {found['host']}: {found['state']}: {found['reason']}"
    return (f"{found['host']} cannot reach the LLM server {found['name']} ({found['server']}), this machine can. Open a "
            f"tunnel for this start? An SSH connection from this machine to {found['host']} carries it to the server; "
            f"it is bound to 127.0.0.1 there only, the sandbox reaches it through --allow-host-port (its firewall and "
            f"proxy still see it), and it ends with the start.")


# --- the records -------------------------------------------------------------------------------------------------

def folder():
    return llm().config_dir() / "llm-tunnels"


def record_path(ident):
    if not ID.fullmatch(ident or ""):
        raise ValueError(f"not a tunnel: {printable(ident)!r}")
    return folder() / f"{ident}.json"


def alive(pid):
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 1:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


_procinfo = None


def process_start(pid):
    """PID's start time (procinfo.py: /proc on Linux, sysctl on macOS), or None when it is gone. Kept in a tunnel's
    record with its PID, so a PID given out again to another process is never taken for the tunnel."""
    global _procinfo
    if _procinfo is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("sandbox_ai_procinfo_for_tunnel",
                                                      Path(__file__).resolve().parent / "procinfo.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _procinfo = loaded
    try:
        return _procinfo.start_time(int(pid))
    except (ValueError, TypeError, OSError):
        return None


def record_alive(record):
    """The process that holds RECORD's tunnel still runs: its PID alive and started when the record says (pid_start);
    a record of an older version (no pid_start) only when the process is a sandbox-ai one (its command line)."""
    pid = record.get("pid")
    if not alive(pid):
        return False
    start = record.get("pid_start")
    if start is not None:
        return process_start(pid) == start
    return any("sandbox" in word for word in command_of(pid) or [])


def terminate(pid, start):
    """SIGTERM to PID if it still is the process started at START: through a pidfd where there is one (the check
    and the signal hit the same process, a PID given out again meanwhile is never hit). True when it was told."""
    pidfd = None
    if hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal"):
        try:
            pidfd = os.pidfd_open(pid)
        except ProcessLookupError:
            return False
        except OSError:
            pidfd = None  # no pidfd support (old kernel, seccomp, macOS): the plain signal below
    try:
        if start is not None and process_start(pid) != start:
            return False
        if pidfd is not None:
            signal.pidfd_send_signal(pidfd, signal.SIGTERM)
        else:
            os.kill(pid, signal.SIGTERM)
        return True
    except OSError:
        return False
    finally:
        if pidfd is not None:
            os.close(pidfd)


def command_of(pid):
    """The command line of process PID (its words), or None."""
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().decode(errors="replace").split("\0")
    except OSError:
        pass
    try:
        # (-ww: every word; without a terminal ps cuts the line at 80 columns, and the forward is one of the last)
        result = subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(pid)], capture_output=True, text=True,
                                timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.split() if result.returncode == 0 and result.stdout.strip() else None


def stop_ssh(pid, forward, grace=3.0):
    """Stop the ssh PID when it still is the one that holds FORWARD (a process of another command is never touched)."""
    words = command_of(pid) if alive(pid) else None
    if not words or forward not in words:
        return False
    with contextlib.suppress(OSError):
        os.kill(pid, signal.SIGTERM)
    end = time.monotonic() + grace
    while alive(pid) and time.monotonic() < end:
        time.sleep(0.05)
    if alive(pid):
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGKILL)
    return True


def read_records(prune=True):
    """[record] of the tunnels open: a record whose process is gone is closed (its ssh stopped) and not listed."""
    found = []
    try:
        names = sorted(p for p in folder().glob("*.json"))
    except OSError:
        return found
    for path in names:
        try:
            record = json.loads(llm().read_private(path, LIMIT, "A tunnel's record").decode())
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(record, dict) or not isinstance(record.get("id"), str) or path.stem != record["id"]:
            continue
        if not record_alive(record):
            if prune:
                stop_ssh(record.get("ssh_pid"), record.get("forward"))
                with contextlib.suppress(OSError):
                    path.unlink()
                log("INFO", f"tunnel {record['id']}: its process {record.get('pid')} is gone: closed")
            continue
        found.append(record)
    return found


def close(ident):
    """Close the tunnel IDENT of another process: it is told to end (SIGTERM, only the process that holds it: PID and
    start time). True when it was open and told."""
    for record in read_records():
        if record["id"] == ident:
            return terminate(record["pid"], record.get("pid_start"))
    return False


def view(record):
    return {key: record.get(key) for key in ("id", "name", "host", "port", "server", "run", "since", "state",
                                             "reconnects", "pid")}


# --- the tunnel --------------------------------------------------------------------------------------------------

class Tunnel:
    """One tunnel: ssh -R held up (made again when it drops) until close(). HOSTS: the sandbox-ai hosts module (its
    ssh_base and run), SPAWN: how ssh starts (subprocess.Popen), WAIT: how a pause is made (an Event's wait)."""

    def __init__(self, name, host, port, server, origin, run=None, hosts=None, spawn=None, settle=SETTLE):
        self.name, self.host, self.port, self.origin, self.run = name, host, port, origin, run
        self.server = server  # "ADDRESS:PORT" (address as a URL writes it)
        self.hosts = hosts or hosts_module()
        self.spawn = spawn or subprocess.Popen
        self.settle = settle
        self.ident = f"{name}-{host}-{port}"
        self.process = None
        self.stopped = threading.Event()
        self.thread = None
        self.reconnects = 0
        self.state = "starting"
        self.since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.error = None

    @property
    def forward(self):
        return f"127.0.0.1:{self.port}:{self.server}"

    def argv(self):
        """The ssh command line: the host's own connection settings (hosts.ssh_base), no terminal, no shared master
        (the tunnel's connection is its own: its loss is seen), the forward bound to 127.0.0.1 on the host."""
        entry = self.hosts.load()[self.host]
        base = self.hosts.ssh_base(entry)
        cut = base.index("--")
        return [*base[:cut], "-N", "-o", "ExitOnForwardFailure=yes", "-o", "ControlPath=none", "-o",
                "ControlMaster=no", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4",
                "-R", self.forward, *base[cut:]]

    def launch(self):
        """ssh started; True when it was still there after SETTLE seconds (the forward made: ExitOnForwardFailure
        ends it at once otherwise), else False with self.error."""
        errors = tempfile.TemporaryFile()
        try:
            self.process = self.spawn(self.argv(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors,
                                      start_new_session=True)
        except OSError as exc:
            self.error = f"ssh could not be started: {printable(exc)}"
            errors.close()
            return False
        end = time.monotonic() + self.settle
        while time.monotonic() < end:
            if self.process.poll() is not None:
                break
            time.sleep(0.05)
        if self.process.poll() is None:
            self.error = None
            errors.close()
            return True
        errors.seek(0)
        text = errors.read().decode(errors="replace").strip()
        errors.close()
        self.error = printable(text[-300:]) or f"ssh ended with status {self.process.returncode}"
        return False

    def check(self):
        """HOST asked to reach the server through the tunnel (llm receive --via PORT --check): (reachable, error)."""
        try:
            answer = ask_host(self.host, ["llm", "receive", "--from", self.origin, "--via", str(self.port), "--check",
                                          self.name], hosts=self.hosts)
        except TunnelError as exc:
            return False, printable(exc)
        return bool(answer.get("reachable")), answer.get("reach_error")

    # -- the record --

    def write(self):
        record = {"id": self.ident, "name": self.name, "host": self.host, "port": self.port, "server": self.server,
                  "forward": self.forward, "run": self.run, "since": self.since, "state": self.state,
                  "reconnects": self.reconnects, "pid": os.getpid(), "pid_start": process_start(os.getpid()),
                  "ssh_pid": self.process.pid if self.process is not None else None}
        llm().write_private(record_path(self.ident), (json.dumps(record, indent=2, sort_keys=True) + "\n").encode())

    def forget(self):
        with contextlib.suppress(OSError):
            record_path(self.ident).unlink()

    # -- the life --

    def open(self):
        """Made and checked, or a TunnelError (nothing is left open then)."""
        if not self.launch():
            self.state = "failed"
            raise TunnelError(f"the tunnel to {self.host} could not be made: {self.error}")
        self.state = "up"
        self.write()
        reachable, error = self.check()
        if not reachable:
            self.close("the server did not answer through the tunnel")
            raise TunnelError(f"{self.host} does not reach {self.name} through the tunnel either"
                              + (f" ({printable(error)})" if error else ""))
        log("INFO", f"llm tunnel {self.ident}: open, 127.0.0.1:{self.port} on {self.host} to {self.server} "
                    f"(ssh -R {self.forward}), for {'the run ' + self.run if self.run else 'one start'}")
        self.thread = threading.Thread(target=self.hold, name=f"llm-tunnel-{self.ident}", daemon=True)
        self.thread.start()
        return self

    def hold(self):
        """Until closed: ssh made again when it drops; the run's end ends it."""
        delays, seen, last = iter(BACKOFF), False, time.monotonic()
        begun = last
        while not self.stopped.is_set():
            if self.process.poll() is not None:
                self.state = "reconnecting"
                log("WARNING", f"llm tunnel {self.ident}: dropped (ssh ended with status {self.process.returncode})")
                delay = next(delays, BACKOFF[-1])
                self.write()
                if self.stopped.wait(delay):
                    break
                if self.launch():
                    self.reconnects += 1
                    self.state = "up"
                    delays = iter(BACKOFF)
                    log("INFO", f"llm tunnel {self.ident}: made again ({self.reconnects}. time)")
                else:
                    log("WARNING", f"llm tunnel {self.ident}: not made again: {self.error}")
                self.write()
                continue
            if self.run and time.monotonic() - last >= RUN_POLL:
                last = time.monotonic()
                there = self.run_there()
                seen = seen or there is True
                if there is False and seen or there is False and time.monotonic() - begun > RUN_GRACE:
                    log("INFO", f"llm tunnel {self.ident}: the run {self.run} is gone from {self.host}")
                    self.stopped.set()
                    break
            if self.stopped.wait(0.5):
                break
        self.shut("the run ended" if self.run else "closed")

    def run_there(self):
        """True while the run is on the host's list of starts, False when it is not, None when HOST did not say."""
        status, said, _ = self.hosts.run(self.host, ["list", "--json"], timeout=ASK_TIMEOUT)
        if status != 0:
            return None
        try:
            entries = json.loads(said)
        except (ValueError, RecursionError):
            return None
        return any(isinstance(e, dict) and e.get("name") == self.run and e.get("state") in (None, "running", "starting",
                                                                                           "paused")
                   for e in entries) if isinstance(entries, list) else None

    def shut(self, why):
        if self.process is not None and self.process.poll() is None:
            stop_ssh(self.process.pid, self.forward)
            with contextlib.suppress(OSError):
                self.process.terminate()
            with contextlib.suppress(Exception):
                self.process.wait(timeout=5)
        self.forget()
        self.state = "closed"
        log("INFO", f"llm tunnel {self.ident}: closed ({why})")

    def close(self, why="closed"):
        """Ends the tunnel (and waits for the thread that holds it)."""
        first = not self.stopped.is_set()
        self.stopped.set()
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(10)
        elif self.thread is None and first:
            self.shut(why)

    def view(self):
        return {"id": self.ident, "name": self.name, "host": self.host, "port": self.port, "server": self.server,
                "run": self.run, "since": self.since, "state": self.state, "reconnects": self.reconnects}


def free_port(host, origin, hosts=None):
    """A free port of HOST's loopback, asked of it (llm receive --free-port) and checked there by binding it."""
    answer = ask_host(host, ["llm", "receive", "--from", origin, "--free-port"], hosts=hosts)
    port = answer.get("port")
    if not isinstance(port, int) or isinstance(port, bool) or not 1024 <= port <= 65535:
        raise TunnelError(f"{host} named no usable port for the tunnel")
    return port


def make(name, host, run=None, hosts=None, spawn=None, found=None, settle=SETTLE):
    """The tunnel for NAME on HOST, open (a Tunnel), after OFFER said "possible"; a TunnelError otherwise. The port is
    asked of HOST; a port taken meanwhile (ExitOnForwardFailure ends ssh) is asked for again."""
    found = found or offer(name, host, hosts=hosts)
    if found["state"] != "possible":
        raise TunnelError(offer_text(found))
    origin = shared_origin(name)
    last = None
    for _ in range(3):
        port = free_port(host, origin, hosts=hosts)
        tunnel = Tunnel(name, host, port, found["server"], origin, run=run, hosts=hosts, spawn=spawn, settle=settle)
        try:
            return tunnel.open()
        except TunnelError as exc:
            last = exc
            if "could not be made" not in str(exc):
                break
    raise last


# --- a start on a host (hosts run) ------------------------------------------------------------------------------

def llm_of(args):
    """The --llm value among a start's ARGS (before a bare --), or None."""
    words = list(args)
    if "--" in words:
        words = words[:words.index("--")]
    for index, word in enumerate(words):
        if word in ("--llm", "-lm") and index + 1 < len(words):
            return words[index + 1].partition(":")[0]
        if word.startswith("--llm="):
            return word[len("--llm="):].partition(":")[0]
    return None


def with_port(args, port):
    """ARGS with --llm-via PORT before the agent's own arguments (before a bare --), the one already there replaced."""
    words, index = list(args), 0
    kept = []
    while index < len(words):
        if words[index] == "--":
            break
        if words[index] == OPTION:
            index += 2
            continue
        if words[index].startswith(OPTION + "="):
            index += 1
            continue
        kept.append(words[index])
        index += 1
    return [*kept, OPTION, str(port), *words[index:]]


def for_start(host, args, mode, err=None, ask=None, tty=None, **kwargs):
    """(ARGS to start with, the Tunnel or None) for a start of ARGS on HOST: where its --llm server is a shared one that
    HOST cannot reach and this machine can, MODE says whether a tunnel is made - "yes", "no", or "ask" (the question,
    on a terminal; no terminal: no tunnel). A tunnel not made is said on ERR, never silently."""
    err = err or (lambda line: print(line, file=sys.stderr))
    name = llm_of(args)
    if name is None or mode == "no":  # (no: no question, no tunnel; the start's own check says what is unreachable)
        return list(args), None
    try:
        found = offer(name, host, **{k: v for k, v in kwargs.items() if k in OFFER_KEYS})
    except (OSError, ValueError) as exc:
        err(f"note: no tunnel for {name} on {host}: {printable(exc)}")
        return list(args), None
    if found["state"] in ("none", "direct"):
        return list(args), None
    if found["state"] != "possible":
        err(f"note: {offer_text(found)}")
        return list(args), None
    answer = mode
    if mode == "ask":
        tty = sys.stdin.isatty() if tty is None else tty
        if not tty:
            err(f"note: {found['host']} cannot reach {name}, a tunnel is possible: no terminal to ask, so none is made "
                f"(--llm-tunnel yes makes it)")
            return list(args), None
        reply = (ask or input)(offer_text(found) + " [y/N] ")
        answer = "yes" if str(reply).strip().lower() in ("y", "yes", "j", "ja") else "no"
    if answer != "yes":
        err(f"note: {found['host']} cannot reach {name}: the start goes on without a tunnel")
        return list(args), None
    try:
        tunnel = make(name, host, found=found, **{k: v for k, v in kwargs.items() if k in MAKE_KEYS})
    except TunnelError as exc:
        err(f"note: no tunnel: {printable(exc)}; the start goes on without one")
        return list(args), None
    err(f"note: tunnel open: 127.0.0.1:{tunnel.port} on {host} to {tunnel.server} (ends with this start)")
    return with_port(args, tunnel.port), tunnel


# --- the commands -------------------------------------------------------------------------------------------------

def tunnels(out=print, as_json=False, close_id=None, close_all=False):
    """llm tunnels: the open ones; --close ID / --close-all end them."""
    found = read_records()
    if close_id is not None or close_all:
        targets = [r["id"] for r in found if close_all or r["id"] == close_id]
        if not targets:
            raise ValueError(f"no tunnel {printable(close_id)} is open" if close_id else "no tunnel is open")
        for ident in targets:
            close(ident)
            out(f"{ident}: told to close")
        return 0
    if as_json:
        out(json.dumps([view(r) for r in found], indent=2))
        return 0
    if not found:
        out("no LLM tunnel is open")
    for record in found:
        out(printable(f"{record['id']}  {record['name']} on {record['host']}: 127.0.0.1:{record['port']} -> "
                      f"{record['server']}  {record.get('state')}"
                      + (f", made again {record['reconnects']} times" if record.get("reconnects") else "")
                      + (f"  run {record['run']}" if record.get("run") else "") + f"  since {record.get('since')}"))
    return 0


def command(name, host, check=False, yes=False, run=None, as_json=False, out=print, ask=None, tty=None, hold=True):
    """llm tunnel NAME HOST: --check says what is offered; else the tunnel is opened (after the question: --yes
    answers it) and held until SIGTERM / SIGINT / the run's end. 0 when it was held and ended well."""
    if run is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}", run):
        raise ValueError(f"--run: not a start's name: {printable(run)!r}")
    found = offer(name, host)
    if check:
        out(json.dumps(found, indent=2) if as_json else offer_text(found))
        return 0
    if found["state"] != "possible":
        raise ValueError(offer_text(found))
    if not yes:
        tty = sys.stdin.isatty() if tty is None else tty
        if not tty:
            raise ValueError("a tunnel is made only after a yes: no terminal to ask; answer with --yes")
        if str((ask or input)(offer_text(found) + " [y/N] ")).strip().lower() not in ("y", "yes", "j", "ja"):
            out("no tunnel made")
            return 1
    tunnel = make(name, host, run=run, found=found)
    stop = threading.Event()
    old = {}
    for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        with contextlib.suppress(ValueError, OSError):
            old[number] = signal.signal(number, lambda *_: stop.set())
    try:
        view_ = tunnel.view()
        out(json.dumps({"ok": True, **view_}) if as_json else
            f"tunnel {view_['id']} open: 127.0.0.1:{view_['port']} on {host} to {view_['server']}; start with --llm-via "
            f"{view_['port']}")
        sys.stdout.flush()
        while hold and not stop.is_set() and not tunnel.stopped.is_set():
            stop.wait(0.5)
    finally:
        tunnel.close("signal" if stop.is_set() else "ended")
        for number, handler in old.items():
            with contextlib.suppress(ValueError, OSError):
                signal.signal(number, handler)
    return 0


def free_port_answer(out=print, sock=None):
    """On the host: llm receive --free-port: a port of this host's loopback that is free now (bound once, and
    released), as one JSON object."""
    import socket
    probe = sock or socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    except OSError as exc:
        out(json.dumps({"ok": False, "error": f"no free port on the loopback: {printable(exc)}"}))
        return 1
    finally:
        probe.close()
    out(json.dumps({"ok": True, "port": port}))
    return 0
