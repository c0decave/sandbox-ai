#!/usr/bin/env python3
"""An MCP server's way out: the internet, not your network. The launcher's side of vpn_runtime.py's egress rules.

A catalog MCP server with network ("full", "allowlist" or "lan" in its definition) reaches the network only through
the nftables table vpn_runtime.egress_rules writes, loaded into its network namespace before the server runs there:

  internet ("full")       every public address; never your local network (RFC 1918, carrier-grade NAT, loopback,
                          link-local with the clouds' metadata service 169.254.169.254, IPv6's unique-local and
                          link-local ones, multicast) nor this host's own addresses - whatever a DNS answer said
  hosts ("allowlist")     only the hosts its catalog entry declares (NAME:PORT): looked up when its connection begins,
                          public answers only, pinned in the table and in its /etc/hosts; no DNS of its own
  lan ("lan")             everything but the metadata services: you chose it (mcp add/set --network lan), with a warning
  targets ("targets")     only what you released for it (docs/design/mcp-targets.md): --allow-tcp IP:PORT,
                          --allow-private CIDR, --allow-host NAME:PORT (looked up when its connection begins, pinned
                          in the table and its /etc/hosts, answers in your network too - you named it); no DNS of its
                          own, nothing else. The server's own target (a device, your Gitea, your cluster).
  --allow-private CIDR and --allow-tcp IP:PORT (mcp add/set) open a part of your network to a server of any kind; the
  clouds' metadata services are refused before anything is opened, whatever was.

What every kind refuses is recorded (TCP and UDP: address, protocol, port; vpn_runtime's refused sets) and read by
each connection's watch (Watch: vpn_runtime.py egress-watch in its namespace): one line per destination in the
server's egress-refused.jsonl (its name, the destination, why, the command that releases it), said on its stderr
too (supervisor.log); `sandbox-ai logs` and `sandbox-ai mcp show` show them. The same watch opens what you release
while the server runs (`sandbox-ai mcp allow NAME --allow-tcp IP:PORT`: its egress-released.json) in every
connection, the next ones too.

Where it is loaded (one table, the same rules everywhere):
  Podman    each connection (the bridge's command): `podman create` the server's container, `podman init` it (its
            network namespace and pasta exist, nothing of the server runs), the table loaded into that namespace
            (`podman unshare nsenter --net=SANDBOXKEY nft -f -`: rootless Podman's namespaces belong to its user
            namespace) and listed back, only then `podman start`. Anything else removes the container unstarted.
  bwrap     each connection (mcp_rootfs.py): bwrap waits on --block-fd until slirp4netns is attached and the table is
            loaded into the sandbox's namespaces (nft run in its user and network namespace with CAP_NET_ADMIN, which
            the server never has), then the server starts.
  VPN/Tor   the VPN container of the server loads it into its namespace, which the server's containers join
            (vpn_runtime.load_mcp_egress; each connection checks it again, vpn.mcp_guard).
macOS: catalog servers do not run there yet (mcp.py says so); a server defined with a command is a sandbox of the
launcher with the start's own firewall.

  mcp_egress.py --internal-egress-guard CONFIG -- podman run ... IMAGE   (CONFIG: base64 JSON, egress_config;
                                                                         its "link": --mcp-service, mcp_link.py)

Threat model. Against: an MCP server that is hostile, compromised or steered by the agent (a fetch or a browser goes
wherever it is told: "open http://169.254.169.254/latest/meta-data/", "scan 192.168.1.0/24", a name whose DNS answer
points into your network). Protected: your local network and its services, this host's own services (pasta and
slirp4netns reach them through any of its addresses), the clouds' metadata services (instance credentials), and for
an allowlist server everything but its hosts, DNS included (no channel out through lookups). The server cannot change
the rules: they are loaded before it runs, and it never has CAP_NET_ADMIN in that namespace (--cap-drop=ALL,
no-new-privileges; bwrap --cap-drop ALL as a user who is not root there); each connection is checked again before it
starts. Not protected: what a full server sends to the internet (the agent decides what it fetches - its MCP rules
and the gateway's records are the control there); a resolver of the namespace on port 53 (DNS questions reach it, as
the server's lookups must); an allowlist host's address, which may serve other names too (a CDN: the rules pin
addresses, not names - the hosts file and the lack of DNS keep the server to its names, a raw connection with
another SNI to the same address is not refused); what you opened with --network lan, --allow-private or --allow-tcp.
A refused TCP connection of an allowlist or targets server to an address one of its names has now (this host's
resolver, asked again at most every few seconds: a CDN's moving addresses) is re-pinned for that name's port, with the
checks of its pins (Watch.repin): the server gains no address its names do not have.
A host without nft runs no server with network at all (fail closed), never one without its rules.

Standard library only.
"""
import base64
import contextlib
import ctypes
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
EGRESS_ENV = "SANDBOX_AI_MCP_EGRESS"  # behind a VPN: the server's egress (JSON), for its wrapper and each connection
KINDS = {"full": "internet", "allowlist": "hosts", "lan": "lan", "targets": "targets"}  # a definition's network -> kind
PINNED = ("hosts", "targets")  # (vpn_runtime.EGRESS_PINNED_KINDS: names pinned in /etc/hosts, no DNS of their own)
REFUSED_LOG = "egress-refused.jsonl"  # a server's state directory: what its rules refused, a line per destination
RELEASED_FILE = "egress-released.json"  # what you released while it runs (sandbox-ai mcp allow)
REFUSED_LOG_LIMIT = 8 << 20  # the log's size at most: beyond it, said once per connection and not written
WATCH_READY_SECONDS = 15
# A refused connection of a server with pinned names ("hosts", "targets") to an address one of its names has now, as
# this host's resolver says (a CDN moved it, a program asked a resolver of its own): opened for that name's port
# (re-pinned), at most REPIN_LIMIT addresses per connection; a name is looked up at most every REPIN_LOOKUP_SECONDS.
REPIN_LIMIT = 64
REPIN_LOOKUP_SECONDS = 5.0
CONTAINER_ID = re.compile(r"[0-9a-f]{64}")
NETNS_PATH = re.compile(r"/[A-Za-z0-9_./-]{1,250}")
# Options of podman run|create that choose or widen a network (= vpn.NETWORK_OPTIONS): the run line has its one
# --network=pasta:... and nothing else of them.
NETWORK_OPTIONS = ("--network", "--net", "--pod", "--pod-id-file", "--publish", "-p", "--publish-all", "-P", "--dns",
                   "--dns-option", "--dns-search", "--add-host", "--http-proxy", "--expose", "--network-alias",
                   "--mac-address", "--ip", "--ip6")
CAP_NET_ADMIN = 12
_runtime = None


def runtime():
    """vpn_runtime.py, where the rules live (the VPN container loads the same ones)."""
    global _runtime
    if _runtime is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_vpn_runtime_for_egress", HERE / "vpn_runtime.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _runtime = module
    return _runtime


def egress_config(definition, hosts_file=None, network=None, server=None, state=None):
    """The egress of an image server DEFINITION ({"kind", "hosts": ["NAME:PORT"], "allow_private": [CIDR],
    "allow_tcp": ["IP:PORT"], "hosts_file", "network", "server", "log", "released"}), or None for one without network.
    HOSTS_FILE: where its /etc/hosts is kept (a "hosts" or "targets" server: its catalog entry's hosts, or the names you
    released with --allow-host); NETWORK: the one podman --network option its connections have (pasta). SERVER (its
    instance's name) and STATE (its state directory): where its refused connections are logged (REFUSED_LOG) and
    what you release while it runs is read (RELEASED_FILE)."""
    kind = KINDS.get(definition.get("network", "none"))
    if kind is None:
        return None
    hosts = definition.get("hosts") if kind == "hosts" else definition.get("allow_hosts") if kind == "targets" else []
    config = {"kind": kind, "hosts": list(hosts or []),
              "allow_private": list(definition.get("allow_private") or []),
              "allow_tcp": list(definition.get("allow_tcp") or [])}
    if kind in PINNED and hosts_file is not None:
        config["hosts_file"] = str(hosts_file)
    if network is not None:
        config["network"] = network
    if server is not None and state is not None:
        config.update(server=str(server), log=str(Path(state) / REFUSED_LOG),
                      released=str(Path(state) / RELEASED_FILE))
    return config


def encoded(config):
    return base64.urlsafe_b64encode(json.dumps(config, separators=(",", ":"), sort_keys=True).encode()).decode()


def decoded(text):
    try:
        config = json.loads(base64.urlsafe_b64decode(text.encode()))
    except (ValueError, RecursionError):
        raise ValueError("the MCP server's egress configuration is not readable") from None
    # "none": a server without network, guarded only for its link to a service of its start (mcp_link.py).
    if not isinstance(config, dict) or config.get("kind") not in runtime().EGRESS_KINDS and not (
            config.get("kind") == "none" and config.get("network") == "none" and config.get("link")):
        raise ValueError("the MCP server's egress configuration names no kind (internet, hosts, lan or targets)")
    if config.get("link") is not None:
        link_module().checked_link(config["link"])
    return config


_link = None


def link_module():
    """mcp_link.py: the link of a server to one port of one service of its start (--mcp-service)."""
    global _link
    if _link is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_link_for_egress", HERE / "mcp_link.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _link = module
    return _link


def host_addresses(fib_trie=Path("/proc/net/fib_trie"), if_inet6=Path("/proc/net/if_inet6")):
    """This host's own addresses (IPv4 from the kernel's local routes, IPv6 of its interfaces): a server reaches none
    of them - over pasta or slirp4netns an address of this host is this host, its services listening there."""
    found = set()
    with contextlib.suppress(OSError):
        last = None
        for line in fib_trie.read_text().splitlines():
            match = re.search(r"\|-- ([0-9.]+)$", line)
            if match:
                last = match[1]
            elif last and re.search(r"/32 host LOCAL", line):
                found.add(last)
    with contextlib.suppress(OSError):
        for line in if_inet6.read_text().splitlines():
            field = line.split()[:1]
            if field and re.fullmatch(r"[0-9a-f]{32}", field[0]):
                found.add(str(ipaddress.IPv6Address(int(field[0], 16))))
    with contextlib.suppress(ValueError):
        return sorted(found, key=lambda text: (ipaddress.ip_address(text).version, ipaddress.ip_address(text)))
    return sorted(found)


def system_lookup(name, port):
    """[addresses] of NAME as this host's resolver answers (getaddrinfo, TCP)."""
    try:
        answers = socket.getaddrinfo(name, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return []
    return sorted({answer[4][0].split("%", 1)[0] for answer in answers})


def pinned(hosts, lookup=None, private=False):
    """(pins [(address, port)], {name: [addresses]}, dropped) of a "hosts" server's HOSTS, looked up with LOOKUP:
    public answers only (vpn_runtime.egress_pins); PRIVATE (names you released): answers in your network too, never a
    metadata service. ValueError when a host has none."""
    rt = runtime()
    lookup = lookup or system_lookup
    resolved = {}
    for host in hosts:
        name, port = rt.egress_host(host)
        resolved[name] = sorted(set(resolved.get(name, [])) | set(lookup(name, port)))
    return rt.egress_pins(hosts, resolved, private=private)


def write_hosts(path, names):
    """The server's /etc/hosts (its pinned NAMES), replaced in one step: a connection's container keeps the file it
    was created with."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    temporary.write_text(runtime().egress_hosts_file(names))
    temporary.chmod(0o644)  # the server's own user reads it (the container's root is you)
    os.replace(temporary, path)
    return path


def resolvers(text):
    """The nameservers of a resolv.conf TEXT."""
    found = []
    for line in str(text).splitlines():
        words = line.split()
        if len(words) >= 2 and words[0] == "nameserver":
            with contextlib.suppress(ValueError):
                found.append(str(ipaddress.ip_address(words[1].split("%", 1)[0])))
    return found


SBIN = ("/usr/local/sbin", "/usr/sbin", "/sbin")  # nft and nsenter on Debian and Ubuntu: not on a user's PATH


def tool_path(name, which=shutil.which, sbin=SBIN):
    """The full path of the program NAME: on your PATH, else in a sbin folder (an executable file there), else None
    (user report 2026-12-03: "nft is not on this host" on a host whose nft is /usr/sbin/nft)."""
    found = which(name)
    if found:
        return found
    for folder in sbin:
        candidate = os.path.join(folder, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def prerequisite_problem(engine, which=shutil.which, sbin=SBIN):
    """Why this host cannot give a server with network its egress rules (ENGINE podman or bwrap), or None: nft (and
    for Podman nsenter) must be there (tool_path: on your PATH or in a sbin folder); without them the server would
    reach your network, so it does not start."""
    missing = [tool for tool in (("nft", "nsenter") if engine == "podman" else ("nft",))
               if not tool_path(tool, which, sbin)]
    if not missing:
        return None
    return (f"{' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} not on this host: an MCP server with "
            "network gets rules that keep it out of your local network, loaded with them (install nftables"
            + (" and util-linux" if "nsenter" in missing else "") + "); without them it does not start")


def run_line(command, network):
    """(podman, options, image) of a connection's podman run line COMMAND with its one network option exactly
    --network=NETWORK and nothing else that chooses or widens a network; ValueError otherwise."""
    try:
        at = command.index("run")
    except ValueError:
        raise ValueError("an MCP server's command must be a podman run line") from None
    podman, options, image = command[:at], command[at + 1:-1], command[-1:]
    if not podman or Path(podman[0]).name != "podman" or not image or image[0].startswith("-"):
        raise ValueError("an MCP server's command must be a podman run line ending in its image")
    wanted = f"--network={network}"
    found = 0
    for token in options:
        if not token.startswith("-"):
            raise ValueError(f"an MCP server's run line takes every option as --NAME=VALUE ({token!r})")
        if token.split("=", 1)[0] in NETWORK_OPTIONS:
            if token != wanted:
                raise ValueError(f"an MCP server with network runs with exactly {wanted}, not {token}")
            found += 1
    if found != 1:
        raise ValueError(f"an MCP server with network runs with exactly one {wanted}")
    return podman, options, image[0]


def checked(run, command, what, data=None, timeout=60):
    try:
        done = run(command, input=data, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ValueError(f"{what}: podman did not answer within {timeout} s") from None
    except OSError as exc:
        raise ValueError(f"{what}: {exc}") from None
    if done.returncode != 0:
        raise ValueError(f"{what} failed: {(done.stderr or '').strip()[-300:] or done.returncode}")
    return done


def pins_of(config, lookup=None):
    """(pins, {name: [addresses]}) of a "hosts" server's CONFIG, looked up now (([], {}) for another kind); what was
    dropped (a private answer) is said."""
    if config["kind"] not in PINNED:
        return [], {}
    pins, names, dropped = pinned(config.get("hosts") or [], lookup, private=config["kind"] == "targets")
    for line in dropped:
        print(f"sandbox-ai mcp: egress: not pinned (a private address, refused): {line}", file=sys.stderr, flush=True)
    return pins, names


def rules_for(config, resolver_text="", own=None, pins=()):
    """The egress rules of CONFIG for a namespace whose resolv.conf is RESOLVER_TEXT, a "hosts" server's PINS."""
    return runtime().egress_rules(config["kind"], own=host_addresses() if own is None else own,
                                  resolvers=resolvers(resolver_text), pins=pins,
                                  allow_private=config.get("allow_private") or [],
                                  allow_tcp=config.get("allow_tcp") or [])


def guard(config, command, run=None, popen=None, own=None, lookup=None, read=None):
    """--internal-egress-guard: one connection's container of an MCP image server without a VPN, created, its
    network namespace given the egress rules (loaded, listed back, checked), its link to a service of its start
    opened where it has one (CONFIG "link": mcp_link.open_link; kind "none": a server without network, no rules),
    started only then; removed at the end. Returns the server's exit status; ValueError when anything is not as
    checked (nothing of the server ran)."""
    run = run or subprocess.run
    read = read or (lambda path: Path(path).read_text())
    if not config.get("network"):
        raise ValueError("the MCP server's egress configuration names no network")
    offline = config.get("kind") == "none"
    if offline and (config["network"] != "none" or not config.get("link")):
        raise ValueError("an MCP server without network is guarded only for its link to a service")
    podman, options, image = run_line(command, config["network"])
    if config["kind"] in PINNED:
        mount = f"--volume={config.get('hosts_file')}:/etc/hosts:ro"
        if not config.get("hosts_file") or mount not in options:
            raise ValueError(f"an {'allowlist' if config['kind'] == 'hosts' else 'targets'} server's run line must "
                             "mount its /etc/hosts")
    # Its hosts looked up now (public answers only), its /etc/hosts written before its container is made with it.
    pins, names = pins_of(config, lookup)
    if config["kind"] in PINNED:
        write_hosts(config["hosts_file"], names)
    created = checked(run, [*podman, "create", *options, image], "podman create", timeout=120)
    server = ((created.stdout or "").strip().splitlines() or [""])[-1]
    if not CONTAINER_ID.fullmatch(server):
        raise ValueError(f"podman create gave no container: {server[:80] or 'no answer'}")
    process = forwarder = watch = None
    try:
        checked(run, [*podman, "init", server], "podman init")
        fields = checked(run, [*podman, "container", "inspect", "--format",
                               "{{.HostConfig.NetworkMode}}|{{.NetworkSettings.SandboxKey}}|{{.ResolvConfPath}}|"
                               "{{.State.Running}}", server], "podman inspect").stdout.strip().split("|")
        if len(fields) != 4:
            raise ValueError("podman's answer about the server's container is not understood")
        mode, key, resolv, running = fields
        if offline and mode == "none" and not key:
            # (Podman names no namespace path of a container without network: its PID 1's, made by podman init)
            pid = checked(run, [*podman, "container", "inspect", "--format", "{{.State.Pid}}", server],
                          "podman inspect").stdout.strip()
            key = f"/proc/{pid}/ns/net" if pid.isdigit() and int(pid) > 1 else ""
        if not (mode == "none" if offline else mode.startswith("pasta")) or not NETNS_PATH.fullmatch(key) or \
                running != "false":
            raise ValueError(f"the server's container is not as created (network {mode!r}, namespace {key!r}, "
                             f"running {running!r}): removed unstarted")
        if not offline:
            text = ""
            with contextlib.suppress(OSError, UnicodeError):
                text = read(resolv) if resolv else ""
            rules = rules_for(config, text, own, pins)
            # (by their full paths: podman unshare runs them with your PATH, which may not name /usr/sbin)
            nsenter, nft = tool_path("nsenter") or "nsenter", tool_path("nft") or "nft"
            enter = [*podman, "unshare", nsenter, f"--net={key}"]
            checked(run, [*enter, nft, "-f", "-"], "loading the egress rules", data=rules)
            listing = checked(run, [*enter, nft, "list", "table", "inet", runtime().EGRESS_TABLE],
                              "listing the egress rules").stdout
            problem = runtime().egress_problem(listing, config["kind"])
            if problem:
                raise ValueError(f"{problem}: removed unstarted")
        if config.get("link"):
            # 127.0.0.1:PORT of its namespace is the service's PORT, and nothing else of the run (mcp_link.py).
            forwarder = link_module().open_link(podman, config["link"], key, run=run, popen=popen)
        if not offline and config.get("log"):
            # What its rules refuse, logged; what you release while it runs, opened (in this namespace alone).
            watch = Watch.started(config, [*podman, "unshare", tool_path("nsenter") or "nsenter", f"--net={key}",
                                           sys.executable, "-I",
                                            str(HERE / "vpn_runtime.py"), "egress-watch"], popen=popen, lookup=lookup)
        process = (popen or subprocess.Popen)([*podman, "start", "--attach", "--interactive", server])
        forward = lambda signum, _frame: process.send_signal(signum)  # noqa: E731  (podman proxies it on)
        with contextlib.suppress(ValueError):  # (not the main thread: tests)
            for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                signal.signal(sig, forward)
        return process.wait()
    except BaseException:
        if process is not None and process.poll() is None:
            process.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(timeout=10)
        raise
    finally:
        if forwarder is not None:
            link_module().close_link(forwarder)
        if watch is not None:
            watch.close()
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            run([*podman, "rm", "--force", "--time", "0", server], capture_output=True, timeout=60)


# --- what the rules refused, and what you release while a server runs -------------------------------------------

def release_command(server, address, protocol, port):
    """The command that releases ADDRESS (PROTOCOL, PORT) for the server SERVER (an instance: its server's name) while
    it runs, or None: never a metadata service."""
    name = str(server).split(".", 1)[0]
    ip = ipaddress.ip_address(address)
    if runtime().egress_metadata(ip):
        return None
    if protocol == "tcp":
        return f"sandbox-ai mcp allow {name} --allow-tcp {f'[{ip}]' if ip.version == 6 else ip}:{port}"
    return f"sandbox-ai mcp allow {name} --allow-private {ip}/{32 if ip.version == 4 else 128}"


def refusal(config, address, protocol, port, own=()):
    """{"time", "server", "kind", "address", "protocol", "port", "why", "release"} of a destination the egress rules of
    CONFIG refused (OWN: this host's addresses)."""
    rt = runtime()
    kind = config.get("kind")
    ip = ipaddress.ip_address(address)
    if rt.egress_metadata(ip):
        why = "a cloud's metadata service (instance credentials): never reached"
    elif port == 53 and kind in PINNED:
        why = "a DNS lookup of its own: it has none (its names are pinned in its /etc/hosts)"
    elif str(ip) in {str(value) for value in own}:
        why = "an address of this host"
    elif kind in ("internet", "hosts", "targets") and rt.egress_refused(ip):
        why = "your local network (or another private or reserved address)"
    elif kind == "hosts":
        why = "not one of its catalog entry's hosts"
    elif kind == "targets":
        why = "not released for it (only the targets you released)"
    else:
        why = "refused by its egress rules"
    release = release_command(config.get("server") or "?", str(ip), protocol, port)
    if port == 53 and kind in PINNED and release:
        release = (f"sandbox-ai mcp allow {str(config.get('server') or '?').split('.', 1)[0]} --allow-host NAME:PORT "
                   "(the name it looked up, with its port)")
    return {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "server": str(config.get("server") or "?"),
            "kind": kind, "address": str(ip), "protocol": str(protocol), "port": int(port), "why": why,
            "release": release}


def refusal_line(record):
    """A refused connection RECORD (refusal) as said on the server's stderr: one line."""
    target = f"[{record['address']}]" if ":" in record["address"] else record["address"]
    return (f"sandbox-ai mcp: egress: {record['server']}: refused {target}:{record['port']}/{record['protocol']} - "
            f"{record['why']}" + (f"; release it: {record['release']}" if record.get("release") else ""))


def write_refusal(path, record, said=None):
    """RECORD as a line of the log PATH (0600, appended, never through a link), unless the log holds REFUSED_LOG_LIMIT
    already (SAID: a list - said once then). Never raises."""
    with contextlib.suppress(OSError, ValueError, TypeError):
        path = Path(path)
        with contextlib.suppress(FileNotFoundError):
            if path.stat().st_size >= REFUSED_LOG_LIMIT:
                if said is not None and not said:
                    said.append(True)
                    print(f"sandbox-ai mcp: egress: {path} is full ({REFUSED_LOG_LIMIT >> 20} MiB): refused "
                          "connections are said here only", file=sys.stderr, flush=True)
                return
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with open(fd, "a") as stream:
            stream.write(json.dumps(record, sort_keys=True) + "\n")


def read_released(path):
    """{"allow_tcp", "allow_private", "allow_hosts"} you released for a running server (RELEASED_FILE at PATH, written
    by `sandbox-ai mcp allow`), each checked; {} when there is none or it is not readable."""
    try:
        document = json.loads(Path(path).read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(document, dict):
        return {}
    rt = runtime()
    found = {}
    for key, check in (("allow_tcp", rt.egress_endpoint), ("allow_private", lambda v: ipaddress.ip_network(v, strict=False)),
                       ("allow_hosts", rt.egress_host)):
        kept = []
        for value in document.get(key) or [] if isinstance(document.get(key), list) else []:
            with contextlib.suppress(ValueError, TypeError):
                if isinstance(value, str):
                    check(value)
                    kept.append(value)
        if kept:
            found[key] = kept[:256]
    return found


class Watch:
    """One connection's watch of its egress rules: vpn_runtime.py egress-watch in its network namespace (PROCESS),
    what it says refused written to the server's log (CONFIG "log": refusal, write_refusal) and said; what you release
    while it runs (CONFIG "released": read_released, polled) handed to it - names looked up (LOOKUP) and pinned (in
    your network too: you named them; for a server with pinned names its /etc/hosts gets them, appended in place, the
    file its container has). Started before the server, which runs only once the watch is there and what you released
    so far is open (started); its end ends nothing of the server."""

    def __init__(self, config, process, lookup=None, own=None, every=1.0):
        self.config, self.process, self.lookup, self.every = config, process, lookup, every
        self.own = host_addresses() if own is None else own
        self.applied = {"allow_tcp": set(), "allow_private": set(), "allow_hosts": set()}
        self.answers = []
        self.answered = threading.Condition()
        self.full, self.unresolved = [], set()
        self.sending = threading.Lock()  # one release line at a time: its answer is the next one read
        self.hosted = set()  # (name, address) lines this watch appended to the server's /etc/hosts
        self.repinned, self.looked = set(), {}  # (address, port) re-pinned; {name: (when, addresses)}
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.settled = threading.Event()  # ready, or its output ended before it was
        self.reader = threading.Thread(target=self.read, name="egress-watch", daemon=True)
        self.poller = threading.Thread(target=self.poll, name="egress-release", daemon=True)

    @classmethod
    def started(cls, config, command, popen=None, lookup=None, own=None, every=1.0, timeout=WATCH_READY_SECONDS):
        """The watch of COMMAND (egress-watch in the connection's namespace), ready and what you released so far
        opened; None when it could not start (said: the server runs with its rules, its refusals are not logged)."""
        try:
            process = (popen or subprocess.Popen)(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        except OSError as exc:
            print(f"sandbox-ai mcp: egress: the watch of its rules did not start ({exc}): what they refuse is not "
                  "logged for this connection", file=sys.stderr, flush=True)
            return None
        watch = cls(config, process, lookup, own, every)
        watch.reader.start()
        watch.settled.wait(timeout)
        if not watch.ready.is_set():
            print("sandbox-ai mcp: egress: the watch of its rules " + ("ended before it was ready" if
                  watch.settled.is_set() else f"did not answer within {timeout} s") + ": what they refuse is not "
                  "logged for this connection", file=sys.stderr, flush=True)
            watch.close()
            return None
        watch.release(wait=timeout)
        watch.poller.start()
        return watch

    def read(self):
        try:
            self.read_lines()
        finally:
            self.settled.set()

    def read_lines(self):
        stream = getattr(self.process, "stdout", None)
        if stream is None:
            return
        for line in stream:
            try:
                message = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(message, dict):
                continue
            if message.get("watching"):
                self.ready.set()
                self.settled.set()
            elif isinstance(message.get("refused"), list) and len(message["refused"]) == 3:
                with contextlib.suppress(ValueError, TypeError):
                    record = refusal(self.config, *message["refused"], own=self.own)
                    print(refusal_line(record), file=sys.stderr, flush=True)
                    write_refusal(self.config["log"], record, self.full)
                    if self.config.get("kind") in PINNED and record["protocol"] == "tcp":
                        # (in a thread: its release waits for an answer this reader has to read)
                        threading.Thread(target=self.repin, args=(record["address"], record["port"]),
                                         name="egress-repin", daemon=True).start()
            elif "released" in message or "problem" in message:
                with self.answered:
                    self.answers.append(message)
                    self.answered.notify_all()

    def wanted(self):
        """What you released that this connection has not opened yet: {"allow_tcp", "allow_private", "pins"}, the
        names looked up now (a name without an address is said and tried again)."""
        released = read_released(self.config["released"]) if self.config.get("released") else {}
        new = {key: [value for value in released.get(key, []) if value not in self.applied[key]]
               for key in self.applied}
        pins, names = [], {}
        for host in new["allow_hosts"]:
            try:
                found, resolved, _dropped = pinned([host], self.lookup, private=True)
            except ValueError as exc:
                if host not in self.unresolved:  # (said once; tried again at each look)
                    self.unresolved.add(host)
                    print(f"sandbox-ai mcp: egress: released {host} is not opened yet: {exc}", file=sys.stderr,
                          flush=True)
                new["allow_hosts"] = [h for h in new["allow_hosts"] if h != host]
                continue
            pins += [list(pin) for pin in found]
            names.update(resolved)
        return new, pins, names

    def release(self, wait=10.0):
        """What you released since the last look, opened: True when there was something and the watch opened it."""
        new, pins, names = self.wanted()
        if not any(new.values()):
            return False
        if names and self.config.get("kind") in PINNED and self.config.get("hosts_file"):
            # Appended in place: the container keeps the file it was made with (a bind mount of its inode). Each
            # line once: a release the watch refuses is tried again at each look (the file grew by the same lines).
            lines = [(name, address) for name in sorted(names) for address in names[name]
                     if (name, address) not in self.hosted]
            with contextlib.suppress(OSError):
                with open(self.config["hosts_file"], "a") as stream:
                    stream.write("".join(f"{address}\t{name}\n" for name, address in lines))
                self.hosted.update(lines)
        request = {"allow_tcp": new["allow_tcp"], "allow_private": new["allow_private"], "pins": pins}
        answer = self.send(request, wait)
        if answer is None:
            return False
        if "problem" in answer:
            print(f"sandbox-ai mcp: egress: what you released was not opened: {answer['problem']}", file=sys.stderr,
                  flush=True)
            return False
        with self.sending:
            for key in self.applied:
                self.applied[key].update(new[key])
        opened = [*new["allow_tcp"], *new["allow_private"], *new["allow_hosts"]]
        print(f"sandbox-ai mcp: egress: {self.config.get('server') or '?'} reaches {', '.join(opened)} now "
              "(released while it runs)", file=sys.stderr, flush=True)
        return True

    def send(self, request, wait=10.0):
        """REQUEST ({"allow_tcp", "allow_private", "pins"}) to the watch, its answer ({"released"} or {"problem"}); None
        when it could not be sent."""
        with self.sending:
            with self.answered:
                self.answers.clear()
            try:
                self.process.stdin.write(json.dumps({"release": request}) + "\n")
                self.process.stdin.flush()
            except (OSError, ValueError, AttributeError):
                return None
            with self.answered:
                self.answered.wait_for(lambda: self.answers, timeout=wait)
                return self.answers[0] if self.answers else {"problem": f"no answer within {wait} s"}

    def repin(self, address, port, wait=10.0):
        """The refused ADDRESS:PORT opened when one of the server's names for PORT (its catalog entry's hosts, the names
        you released) has that address now, as this host's resolver gives it (LOOKUP) - with the same checks as its pins
        at the start: a "hosts" server's public answers only, never a metadata service. Logged and said. The name, or
        None."""
        rt = runtime()
        kind = self.config.get("kind")
        if kind not in PINNED or (address, port) in self.repinned or len(self.repinned) >= REPIN_LIMIT:
            return None
        with self.sending:
            hosts = [*(self.config.get("hosts") or []), *sorted(self.applied["allow_hosts"])]
        for host in hosts:
            try:
                name, wanted = rt.egress_host(host)
            except ValueError:
                continue
            if wanted != port:
                continue
            now = time.monotonic()
            with self.sending:
                seen = self.looked.get(name)
            if seen is None or now - seen[0] >= REPIN_LOOKUP_SECONDS:
                seen = (now, (self.lookup or system_lookup)(name, port))
                with self.sending:
                    self.looked[name] = seen
            if address not in seen[1]:
                continue
            try:
                pins, _, _ = rt.egress_pins([host], {name: [address]}, private=kind == "targets")
            except ValueError:  # (a "hosts" server: a private answer is never opened)
                return None
            answer = self.send({"allow_tcp": [], "allow_private": [], "pins": [list(pin) for pin in pins]}, wait)
            if not answer or "problem" in answer:
                return None
            self.repinned.add((address, port))
            target = f"[{address}]" if ":" in address else address
            record = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                      "server": str(self.config.get("server") or "?"), "kind": kind, "address": address,
                      "protocol": "tcp", "port": int(port), "repinned": name,
                      "why": f"an address of {name} as this host's resolver gives it now: opened for it (re-pinned)",
                      "release": None}
            write_refusal(self.config["log"], record, self.full)
            print(f"sandbox-ai mcp: egress: {record['server']}: {target}:{port} is an address of {name} now (this "
                  "host's resolver): re-pinned", file=sys.stderr, flush=True)
            return name
        return None

    def poll(self):
        while not self.stop.wait(self.every):
            with contextlib.suppress(Exception):  # (a damaged file, a lookup that fails: tried again)
                self.release()

    def close(self):
        self.stop.set()
        with contextlib.suppress(OSError, ValueError, AttributeError):
            self.process.stdin.close()
        with contextlib.suppress(OSError, ValueError, AttributeError, subprocess.SubprocessError):
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        if self.reader.is_alive():
            self.reader.join(timeout=5)


# --- Bubblewrap: nft in the sandbox's namespaces --------------------------------------------------------------------

class CapHeader(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint32), ("pid", ctypes.c_int)]


class CapData(ctypes.Structure):
    _fields_ = [("effective", ctypes.c_uint32), ("permitted", ctypes.c_uint32), ("inheritable", ctypes.c_uint32)]


def enter_namespaces(pid, libc=None, net_admin=True):
    """In a child about to exec nft: the network namespace of PID and the user namespace that owns it (a bwrap
    sandbox of this user, whose user namespace gives the child every capability there), and CAP_NET_ADMIN kept
    across exec (ambient): nft runs as the sandbox's user, with the right to change its network namespace's rules
    and nothing of the host's. NET_ADMIN=False: the namespaces only (slirp4netns's anchor, mcp_rootfs)."""
    libc = libc or ctypes.CDLL(None, use_errno=True)
    # The user namespace that OWNS the network namespace: bwrap --unshare-user --uid U puts the sandboxed process
    # into a second, nested user namespace, where a process entering only that one has no right over the network
    # namespace (setns(CLONE_NEWNET): EPERM). NS_GET_USERNS (Linux 4.9) names the owner; without it, PID's own.
    net = os.open(f"/proc/{int(pid)}/ns/net", os.O_RDONLY | os.O_CLOEXEC)
    try:
        user = libc.ioctl(net, 0xB701)  # NS_GET_USERNS: a new descriptor of the owning user namespace
        if user < 0:
            user = os.open(f"/proc/{int(pid)}/ns/user", os.O_RDONLY | os.O_CLOEXEC)
        try:
            if libc.setns(user, 0x10000000) != 0:  # CLONE_NEWUSER
                raise OSError(ctypes.get_errno(), "setns(user) failed")
        finally:
            os.close(user)
        if libc.setns(net, 0x40000000) != 0:  # CLONE_NEWNET
            raise OSError(ctypes.get_errno(), "setns(net) failed")
    finally:
        os.close(net)
    if not net_admin:
        return
    header = CapHeader(0x20080522, 0)  # _LINUX_CAPABILITY_VERSION_3
    data = (CapData * 2)()
    if libc.capget(ctypes.byref(header), data) != 0:
        raise OSError(ctypes.get_errno(), "capget failed")
    data[0].inheritable |= 1 << CAP_NET_ADMIN
    if libc.capset(ctypes.byref(header), data) != 0:
        raise OSError(ctypes.get_errno(), "capset failed")
    if libc.prctl(47, 2, CAP_NET_ADMIN, 0, 0) != 0:  # PR_CAP_AMBIENT, PR_CAP_AMBIENT_RAISE
        raise OSError(ctypes.get_errno(), "the ambient capability could not be raised")


def load_into_sandbox(pid, rules, kind, run=None, nft=None):
    """The egress RULES loaded into the network namespace of the bwrap sandbox PID (still blocked: nothing of the
    server runs yet) and listed back; ValueError when they are not in place."""
    nft = nft or tool_path("nft")
    if not nft:
        raise ValueError(prerequisite_problem("bwrap"))
    if run is None:
        # libc is loaded here, before the fork: a dlopen() in the child of a process with threads can wait forever
        # on a loader lock another thread held at the fork.
        libc = ctypes.CDLL(None, use_errno=True)
        run = lambda command, **options: subprocess.run(  # noqa: E731
            command, preexec_fn=lambda: enter_namespaces(pid, libc), **options)
    for command, data, what in (([nft, "-f", "-"], rules, "loading the egress rules"),
                                ([nft, "list", "table", "inet", runtime().EGRESS_TABLE], None,
                                 "listing the egress rules")):
        try:
            done = run(command, input=data, capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError(f"{what}: {exc}") from None
        if done.returncode != 0:
            raise ValueError(f"{what} failed: {(done.stderr or '').strip()[-300:] or done.returncode}")
    problem = runtime().egress_problem(done.stdout, kind)
    if problem:
        raise ValueError(problem)


def main(argv):
    if len(argv) > 3 and argv[0] == "--internal-egress-guard" and argv[2] == "--":
        try:
            return guard(decoded(argv[1]), argv[3:])
        except ValueError as exc:
            print(f"sandbox-ai mcp: egress: MCP server refused: {exc}", file=sys.stderr, flush=True)
            return 125
    print("mcp_egress.py is used by sandbox-ai mcp (see its docstring)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
