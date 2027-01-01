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
  clouds' metadata services are refused before anything else is opened - only as you name one, --allow-tcp
  ADDRESS:PORT or an --allow-private network that holds it (the human decides: the user, 2026-12-28), is it opened
  (with a warning: it hands this host's cloud credentials to the server), never by a kind's own reach, a name, a pin
  or a redirect.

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
macOS: the same, in podman machine's VM - the Linux host of the server's containers, where its bridge, this guard and
nft run (mcp_machine.py); a server defined with a command is a sandbox of the launcher with the start's own firewall.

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
import queue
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
# A definition's network -> kind. "full" (egress-all) is the session's: what the agent of the server's start may reach and
# a question for the rest (mcp_session_egress.py); "internet" is the whole public internet, your explicit choice.
KINDS = {"full": "session", "internet": "internet", "allowlist": "hosts", "lan": "lan", "targets": "targets"}
PINNED = ("hosts", "targets")  # (vpn_runtime.EGRESS_PINNED_KINDS: names pinned in /etc/hosts, no DNS of their own)
SESSION_DNS = "127.0.0.1"  # a "session" server's only resolver: the stub in its namespace (vpn_runtime.DnsStub)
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
CAP_NET_BIND_SERVICE = 10  # (the watch's DNS stub of a "session" server listens on port 53)
LOOKUPS_AT_ONCE = 32  # lookups of a "session" server this launcher answers at a time (each a thread); more fail
CUT_LOOK_SECONDS = 3.0  # an "internet" server looks at the runs that reach it at most this often (cut_source)
DEFAULT_EGRESS = "session"  # the default of a network egress-all server (sandbox-ai defaults mcp_egress_default)
EGRESS_DEFAULTS = ("session", "internet")  # (agent_sandbox.MCP_EGRESS_DEFAULTS: a test keeps them alike)
REFUSALS_WAITING = 4096  # refused connections of one that wait to be judged (the refused sets hold as many)
# A "session" server's pins are looked at this often for what its session took back since (sandbox-ai net revoke, a
# stricter mode: Watch.look_at_revoked) - a look is a question to the session's supervisor.
REVOKE_LOOK_SECONDS = 3.0
REVOKE_LOOK_SHARE = 10  # a look that took T seconds (a session slow to answer) is followed by none for 10 T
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


def settings(read=None, path=None):
    """What your defaults say of the way out of egress-all servers, read now (each connection reads them anew: a change
    reaches a running server's next connection): {"egress": "session"|"internet" (mcp_egress_default, else the
    session's), "tls_check": bool (mcp_tls_check, else off)}. A file that cannot be read says the defaults. READ()
    (tests): the document. PATH: the defaults file the launcher's plan named (egress_config "defaults") - a guard's own
    environment holds the server's variables, and one named XDG_CONFIG_HOME or HOME would say where it is."""
    found = {"egress": DEFAULT_EGRESS, "tls_check": False}
    try:
        if read is None:
            configio = sibling("configio")
            document = json.loads(configio.read_config_bytes(Path(path) if path else configio.defaults_file()))
        else:
            document = read()
    except Exception:  # noqa: BLE001 - no file, a damaged one: sandbox-ai's own defaults
        return found
    if isinstance(document, dict):
        if document.get("mcp_egress_default") in EGRESS_DEFAULTS:
            found["egress"] = document["mcp_egress_default"]
        if document.get("mcp_tls_check") is True:
            found["tls_check"] = True
    return found


def resolved(config, current=None):
    """CONFIG of a connection as it is now: an egress-all server (kind "session" that does not keep to its session by
    its own choice, "scope") goes out to the internet where your default says so (settings), and the TLS name check
    is on where the server says so (its "tls_check"), else where your default does - only for a server that is the
    session's (the internet's has no names to keep to). CURRENT (tests): the settings."""
    config = dict(config)
    current = current if current is not None else settings(path=config.get("defaults"))
    if config.get("kind") == "session" and config.get("scope") != "session" and current["egress"] == "internet":
        config["kind"] = "internet"
        config.pop("session", None)
    wanted = config.get("tls_check")
    config["tls_check"] = bool(current["tls_check"] if wanted is None else wanted) and config.get("kind") == "session"
    return config


def egress_config(definition, hosts_file=None, network=None, server=None, state=None, session=None, vpn=False):
    """The egress of an image server DEFINITION ({"kind", "hosts": ["NAME:PORT"], "allow_private": [CIDR],
    "allow_tcp": ["IP:PORT"], "hosts_file", "network", "server", "log", "released"}), or None for one without network.
    HOSTS_FILE: where its /etc/hosts is kept (a "hosts" or "targets" server: its catalog entry's hosts, or the names you
    released with --allow-host); NETWORK: the one podman --network option its connections have (pasta). SERVER (its
    instance's name) and STATE (its state directory): where its refused connections are logged (REFUSED_LOG) and
    what you release while it runs is read (RELEASED_FILE). SESSION: the start whose agent the server serves (a
    "full" server's kind "session": {"key", "kind"}; none: a server started on its own, which asks into its own
    queue). VPN: the server runs behind a VPN container: a "session" server asks there as anywhere - the container's
    table redirects its lookups to the stub of each connection's watch (vpn_runtime.egress_rules dns "stub",
    vpn.guarded_start), whose gate looks the names up through the tunnel; no TLS name check there (its relay is not)."""
    kind = KINDS.get(definition.get("network", "none"))
    if kind is None:
        return None
    hosts = definition.get("hosts") if kind == "hosts" else definition.get("allow_hosts") if kind == "targets" else []
    if kind == "session" and vpn and definition.get("scope") != "session" and settings()["egress"] == "internet":
        # (where your default says internet and the server did not choose its session: the internet, through the VPN;
        # read when this plan is made - a VPN's rules load with the container)
        kind = "internet"
    config = {"kind": kind, "hosts": list(hosts or []),
              "allow_private": list(definition.get("allow_private") or []),
              "allow_tcp": list(definition.get("allow_tcp") or [])}
    if kind in PINNED and hosts_file is not None:
        config["hosts_file"] = str(hosts_file)
    if network is not None:
        config["network"] = network
    if kind == "session":
        # (which session: its run is found when each connection begins, session_gate)
        config["session"] = {key: (session or {}).get(key) for key in ("key", "kind") if (session or {}).get(key)}
        if definition.get("scope") == "session":
            config["scope"] = "session"  # (kept to its session whatever your default says: mcp set NAME --network session)
        if vpn:
            config["tls_check"] = False  # (its relay is not behind a VPN)
        elif isinstance(definition.get("tls_check"), bool):
            config["tls_check"] = definition["tls_check"]  # (absent: your default mcp_tls_check, resolved)
        with contextlib.suppress(Exception):
            # (where your defaults are, said here by the launcher: each connection's guard reads that file, resolved)
            config["defaults"] = str(sibling("configio").defaults_file())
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


_session = None


def session_module():
    """mcp_session_egress.py: what a "session" server may reach, and the questions for the rest."""
    global _session
    if _session is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_session_egress", HERE / "mcp_session_egress.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _session = module
    return _session


def sibling(name):
    """The module NAME.py beside this file (approvals, net), loaded for its functions; None when it cannot be."""
    try:
        spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_session_egress", HERE / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:  # noqa: BLE001 - nothing known: the session allows nothing more (more questions)
        return None


def session_gate(config, lookup=None):
    """The gate (mcp_session_egress.Gate) of one connection of a "session" server of CONFIG: its policy is the
    session's (its hosts file, wildcards and what its supervisor says it allows now), its questions go to the session's
    approvals queue - a server started on its own: its state directory's, as run mcp-NAME - and what you answered
    "for the run" (the state directory) or "always" (the project's approved.json) is known from the start."""
    sm = session_module()
    session = resolve_session(config.get("session"))
    state = Path(config["log"]).parent
    server = str(config.get("server") or "?")
    base = server.split(".", 1)[0]
    decisions = sm.load_decisions(state, session.get("run"))  # (the answers of this run of the session, no other's)
    directory = session.get("directory") or str(state)
    if session.get("workspace"):
        approvals = sibling("approvals")
        for entry in (approvals.egress_for(session["workspace"], base) if approvals is not None else []):
            name, _, port = entry.split(":", 2)[2].rpartition(":")
            name = name[1:-1] if name.startswith("[") and name.endswith("]") else name  # (an IPv6 address: as refused)
            decisions["allow"].setdefault(name, [])
            if int(port) not in decisions["allow"][name]:
                decisions["allow"][name].append(int(port))
    if session.get("directory"):
        net = sibling("net")
        if net is not None:
            session["show"] = lambda: net.ask(session["directory"], {"op": "show"}, timeout=5)
    gate = None
    policy = sm.Policy(sm.session_reader(session) if session.get("directory") else None,
                       kept=lambda: gate.decisions["allow"] if gate is not None else {}, ttl=2.0)
    questions = sm.Questions(directory, {"server": base, "instance": server, "session": session.get("label") or
                                         session.get("run"), "run": session.get("run")})
    gate = sm.Gate(policy, questions, lambda addresses, port: False, lambda name: lookup_names(name, lookup),
                   decisions, lambda value: sm.save_decisions(state, value, session.get("run")),
                   say=lambda text: print(text, file=sys.stderr, flush=True), server=server,
                   public=lambda address: sm.Gate.is_public(address) and public_for_the_table(address),
                   record=lambda fields: write_refusal(config["log"], fields) if config.get("log") else None)
    with contextlib.suppress(Exception):
        questions.sweep()  # (an earlier connection of this instance whose guard was killed left questions open)
    return gate


def cut_source(config, running=None):
    """READ() -> what the human's kill switch (sandbox-ai net cut) means for this server now (mcp_session_egress.
    cut_effect: None, "public", "local" or "all"), or None for a server no cut can reach. A "session" server: the cut
    of the run of its session (cut.json of its directory). An "internet" server: the cuts of the runs that reach it
    (net.running, looked at every CUT_LOOK_SECONDS: it is a look at every run), the strongest. RUNNING() (tests)."""
    sm = session_module()
    if config.get("kind") == "session":
        session = resolve_session(config.get("session"))
        directory = session.get("directory")
        return sm.cut_reader(lambda: [directory] if directory else []) if directory else None
    if config.get("kind") != "internet" or not config.get("server"):
        return None
    server = str(config["server"])
    seen = [0.0, []]

    def directories():
        now = time.monotonic()
        if now - seen[0] >= CUT_LOOK_SECONDS:
            try:
                found = running() if running is not None else (sibling("net").running() or {})
                seen[1] = [record["directory"] for record in reaching_runs(server, found)]
            except Exception:  # noqa: BLE001 - what was seen stays: a look that fails cuts nothing and lifts nothing
                pass
            seen[0] = now
        return seen[1]
    return sm.cut_reader(directories)


def sweep_instance(server, state, running=None):
    """The questions of the instance SERVER whose guard was killed (SIGKILL: nothing closed them), in its own queue
    (STATE) and in the queue of every run that reaches it, closed. Never raises; the number closed."""
    sm = session_module()
    closed = 0
    with contextlib.suppress(Exception):
        closed += sm.sweep_questions(state, server)
        found = running() if running is not None else (sibling("net").running() or {})
        for record in (found or {}).values():
            if isinstance(record, dict) and isinstance(record.get("directory"), str):
                closed += sm.sweep_questions(record["directory"], server)
    return closed


def reaching_runs(server, runs):
    """The records of RUNS (net.running) that reach the instance SERVER of an MCP server (their "mcp_servers" and the
    instances of their --mcp-limits), never an MCP server's own run."""
    found = []
    for run, record in (runs or {}).items():
        if not isinstance(record, dict) or record.get("kind") == "mcp" or str(run).startswith("mcp-") or \
                not isinstance(record.get("directory"), str):
            continue
        instances = record.get("mcp_instances") if isinstance(record.get("mcp_instances"), dict) else {}
        names = {name for name in record.get("mcp_servers") or [] if isinstance(name, str) and
                 not isinstance(instances.get(name), str)} | {v for v in instances.values() if isinstance(v, str)}
        if server in names:
            found.append(record)
    return found


def public_for_the_table(address):
    """Whether the egress rules call ADDRESS public (vpn_runtime.egress_refused: also NAT64 and the other prefixes that
    embed an IPv4 address, which Python reads as global and a translator turns into an address of your network)."""
    try:
        return not runtime().egress_refused(address) and not runtime().egress_metadata(address)
    except ValueError:
        return False


def resolve_session(held, running=None):
    """The session HELD ({"key", "kind": "start"|"run"}: the start the server serves) as the run that carries it now:
    {"key", "run", "label", "directory", "session_dir", "workspace"} (from net.running: the run whose "start" or "run" is
    the key), or what is known when none runs (the server then asks into its own queue)."""
    session = dict(held or {})
    if not session.get("key"):
        return {}
    found = running
    if found is None:
        net = sibling("net")
        try:
            found = net.running() if net is not None else {}
        except Exception:  # noqa: BLE001 - no run is known: the server's own queue
            found = {}
    for run, record in sorted((found or {}).items()):
        if isinstance(record, dict) and session["key"] in (record.get("start"), record.get("run"), run) and \
                record.get("kind") != "mcp" and not str(run).startswith("mcp-"):
            session.update(run=record.get("run") or run, directory=record.get("directory"),
                           session_dir=record.get("session_dir"), workspace=record.get("workspace"),
                           label=record.get("name") or record.get("run") or run)
            break
    return session


def lookup_names(name, lookup=None):
    """The addresses of NAME as this host's resolver gives them (LOOKUP(name, port) in tests)."""
    return list((lookup or system_lookup)(name, 443))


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


FORWARD_TIMEOUT = 3.0  # seconds a nameserver of this host has for a forwarded query (a transfer: between its messages)
FORWARD_MESSAGES = 4096  # answer messages of one forwarded query (a zone transfer's) taken at most
FORWARD_BYTES = 32 << 20  # ... and bytes in all
RESOLV_CONF = Path("/etc/resolv.conf")


def host_nameservers(path=None):
    """[address] of the nameservers this host's resolv.conf names (PATH: another file in tests); [] when none."""
    found = []
    with contextlib.suppress(OSError, UnicodeError):
        for line in Path(path or RESOLV_CONF).read_text().splitlines():
            words = line.split()
            if len(words) >= 2 and words[0] == "nameserver":
                with contextlib.suppress(ValueError):
                    found.append(str(ipaddress.ip_address(words[1].split("%", 1)[0])))
    return list(dict.fromkeys(found))


def dns_failure(packet, rcode=2):
    """A header-only answer to PACKET with RCODE (SERVFAIL): what a forwarded query gets when no nameserver answered."""
    flags = int.from_bytes(packet[2:4], "big") if len(packet) >= 4 else 0
    return bytes(packet[:2]) + (0x8000 | (flags & 0x7900) | 0x0080 | (rcode & 0xF)).to_bytes(2, "big") + bytes(8)


def tcp_message(sock):
    """One DNS message of the TCP stream SOCK (without its two bytes of length), or None at its end."""
    data = b""
    while len(data) < 2:
        chunk = sock.recv(2 - len(data))
        if not chunk:
            return None
        data += chunk
    size, body = int.from_bytes(data, "big"), b""
    while len(body) < size:
        chunk = sock.recv(size - len(body))
        if not chunk:
            return None
        body += chunk
    return body


def forward_query(packet, tcp=False, servers=None, port=53, timeout=FORWARD_TIMEOUT):
    """[answer messages] of this host's nameservers (SERVERS: host_nameservers) to the DNS query PACKET as it came (an
    MCP server's of a session in the mode open: the stub's DnsStub.answers). UDP first unless TCP (the query came over
    TCP: a transfer, a truncated answer's retry), each answer with the query's id; over TCP every message the server
    sends until it ends or is silent TIMEOUT seconds (a zone transfer), at most FORWARD_MESSAGES / FORWARD_BYTES.
    [SERVFAIL] when none answered."""
    packet = bytes(packet)
    for server in servers if servers is not None else host_nameservers():
        family = socket.AF_INET6 if ":" in server else socket.AF_INET
        if not tcp:
            with contextlib.suppress(OSError):
                with socket.socket(family, socket.SOCK_DGRAM) as sock:
                    sock.settimeout(timeout)
                    sock.connect((server, port))
                    sock.send(packet)
                    deadline = time.monotonic() + timeout
                    while time.monotonic() < deadline:
                        answer = sock.recv(65535)
                        if len(answer) >= 12 and answer[:2] == packet[:2]:
                            return [answer]
            continue
        found, size = [], 0
        with contextlib.suppress(OSError):
            with socket.create_connection((server, port), timeout=timeout) as sock:
                sock.sendall(len(packet).to_bytes(2, "big") + packet)
                while len(found) < FORWARD_MESSAGES and size < FORWARD_BYTES:
                    try:
                        message = tcp_message(sock)
                    except socket.timeout:
                        break
                    if message is None:
                        break
                    found.append(message)
                    size += len(message)
        if found:
            return found
    return [dns_failure(packet)]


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


def run_line(command, network, dns=None):
    """(podman, options, image) of a connection's podman run line COMMAND with its one network option exactly
    --network=NETWORK and nothing else that chooses or widens a network; ValueError otherwise. DNS (a "session"
    server): its one --dns=DNS, the stub of its namespace, is the only resolver option it has."""
    try:
        at = command.index("run")
    except ValueError:
        raise ValueError("an MCP server's command must be a podman run line") from None
    podman, options, image = command[:at], command[at + 1:-1], command[-1:]
    if not podman or Path(podman[0]).name != "podman" or not image or image[0].startswith("-"):
        raise ValueError("an MCP server's command must be a podman run line ending in its image")
    wanted = f"--network={network}"
    found, resolvers = 0, 0
    for token in options:
        if not token.startswith("-"):
            raise ValueError(f"an MCP server's run line takes every option as --NAME=VALUE ({token!r})")
        if dns is not None and token == f"--dns={dns}":
            resolvers += 1
        elif token.split("=", 1)[0] in NETWORK_OPTIONS:
            if token != wanted:
                raise ValueError(f"an MCP server with network runs with exactly {wanted}, not {token}")
            found += 1
    if found != 1:
        raise ValueError(f"an MCP server with network runs with exactly one {wanted}")
    if dns is not None and resolvers != 1:
        raise ValueError(f"a server of its session's network runs with exactly one --dns={dns}")
    return podman, options, image[0]


def checked(run, command, what, data=None, timeout=60):
    try:
        done = run(command, input=data, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ValueError(f"{what}: podman did not answer within {timeout} s") from None
    except OSError as exc:
        raise ValueError(f"{what}: {exc}") from None
    if done.returncode != 0:
        said = (done.stderr or '').strip()
        raise ValueError(f"{what} failed: {said[-300:] or done.returncode}" + broken_program(command, said))
    return done


def broken_program(command, said):
    """" - PROGRAM of this machine is broken: ..." when SAID (its standard error) is the dynamic linker's refusal - a
    library of another version (a partial system update) or one that is missing - else "". The MCP server is refused
    all the same (never without its firewall); this says why in words and what to do (user 2026-12-13: playwright and
    duckduckgo "broken" by the host's nft)."""
    if not ("not found (required by" in said or "error while loading shared libraries" in said):
        return ""
    program = os.path.basename(str(command[-3] if len(command) >= 3 and command[-2:] == ["-f", "-"] else command[0]))
    return (f" - the program {program} of this machine is broken: a library it needs is missing or of another version "
            "(usually a partial system update); update the system (Arch: sudo pacman -Syu; Debian/Ubuntu: sudo apt "
            "full-upgrade; Fedora: sudo dnf upgrade), then start the MCP server again (sandbox-ai mcp restart NAME)")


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
                                  allow_tcp=config.get("allow_tcp") or [],
                                  relay_mark=runtime().EGRESS_RELAY_MARK if config.get("tls_check") else None)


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
    if config.get("tls_check") and not (config.get("kind") == "session" and config.get("log")):
        raise ValueError("the TLS name check is for a server of its session, whose connections are watched")
    offline = config.get("kind") == "none"
    if offline and (config["network"] != "none" or not config.get("link")):
        raise ValueError("an MCP server without network is guarded only for its link to a service")
    session = config.get("kind") == "session"
    tls = session and config.get("tls_check") is True  # (the check of the names its connections say: Watch, TlsRelay)
    podman, options, image = run_line(command, config["network"], dns=SESSION_DNS if session else None)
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
            try:
                calls = runtime().egress_calls(rules)  # (a long list of pins: in calls of bounded size)
                for number, call in enumerate(calls):
                    checked(run, [*enter, nft, "-f", "-"], loading_what(number, calls), data=call)
            except BaseException:
                if len(runtime().egress_calls(rules)) > 1:  # (nothing half loaded)
                    with contextlib.suppress(Exception):
                        checked(run, [*enter, nft, "delete", "table", "inet", runtime().EGRESS_TABLE],
                                "taking the egress table back")
                raise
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
                                            str(HERE / "vpn_runtime.py"), "egress-watch",
                                           *(["--dns-gate"] if session else []),
                                           *(["--tls-check"] if tls else [])], popen=popen, lookup=lookup,
                                 gate=session_gate(config, lookup) if session else None,
                                 cut=cut_source(config))
        if session and (watch is None or not watch.dns):
            # Its only resolver is the stub the watch runs: without it the server could look up nothing at all
            raise ValueError("the DNS stub of the server's namespace did not start: removed unstarted")
        if tls and (watch is None or not watch.tls):
            # (fail closed: with the check on, no connection passes unchecked - not one without its relay)
            raise ValueError("the TLS name check's relay in the server's namespace did not start: removed unstarted")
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
        why = ("a cloud's metadata service (instance credentials): refused unless you name it exactly (--allow-tcp "
               "ADDRESS:PORT)")
    elif port == 53 and kind == "session":
        why = "a DNS lookup of its own: its only resolver is the stub of its namespace"
    elif port == 53 and kind in PINNED:
        why = "a DNS lookup of its own: it has none (its names are pinned in its /etc/hosts)"
    elif str(ip) in {str(value) for value in own}:
        why = "an address of this host"
    elif kind in ("internet", "hosts", "targets", "session") and rt.egress_refused(ip):
        why = "your local network (or another private or reserved address)"
    elif kind == "session":
        why = "not reachable for its session (what its agent may reach): asked, see sandbox-ai approvals"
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


def read_released(path, endpoint=None, host=None):
    """{"allow_tcp", "allow_private", "allow_hosts"} you released for a running server (RELEASED_FILE at PATH, written
    by `sandbox-ai mcp allow`), each checked (ENDPOINT, HOST: vpn_runtime's egress_endpoint and egress_host, or the
    same checks of mcp.py's, which a listing takes without loading vpn_runtime.py); {} when there is none or it is not
    readable."""
    try:
        document = json.loads(Path(path).read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(document, dict):
        return {}
    if endpoint is None or host is None:
        rt = runtime()
        endpoint, host = endpoint or rt.egress_endpoint, host or rt.egress_host
    found = {}
    for key, check in (("allow_tcp", endpoint), ("allow_private", lambda v: ipaddress.ip_network(v, strict=False)),
                       ("allow_hosts", host)):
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

    def __init__(self, config, process, lookup=None, own=None, every=1.0, gate=None, cut=None):
        self.config, self.process, self.lookup, self.every = config, process, lookup, every
        # The human's kill switch (sandbox-ai net cut): CUT() is what it means for this server now (cut_source), CUT_HELD
        # what the table has been given (apply_cut: its released chain emptied, one rule at its head that rejects).
        self.cut, self.cut_held = cut, None
        self.forward = None  # (forward_query; tests: another)
        self.gate, self.dns, self.tls = gate, False, False  # (a "session" server's gate, mcp_session_egress; its stub
        # is up: dns; its TLS name check's relay is: tls)
        self.writing = threading.Lock()  # what goes to the watch's input, one line at a time
        # A server sends lookups and connections as fast as it likes, and this is a process of yours outside its
        # limits: its lookups are answered LOOKUPS_AT_ONCE at a time (more fail: tried again by its resolver), what
        # its table refused is judged by one thread, in order (a "session" server's by its gate; one with pinned names:
        # whether the address is one of a name of its now, repin).
        self.looking = threading.BoundedSemaphore(LOOKUPS_AT_ONCE)
        self.refusals, self.judge = queue.Queue(REFUSALS_WAITING), None
        self.serial = 0  # the requests to the watch are numbered: an answer is its request's (send)
        self.revoke_looked = None  # when the gate's pins were last looked at for what the session took back
        self.revoke_pause = REVOKE_LOOK_SECONDS  # ... and how long before the next look
        if gate is not None:
            gate.pin = self.pin
            gate.released = self.released_address
            gate.open_nets = self.open_nets
        self.own = host_addresses() if own is None else own
        self.applied = {"allow_tcp": set(), "allow_private": set(), "allow_hosts": set()}
        self.answers = []
        self.answered = threading.Condition()
        self.full, self.unresolved = [], set()
        self.checks_said = set()  # (address, port, name) the TLS name check refused, said and logged once
        self.sending = threading.Lock()  # one release line at a time: its answer is the next one read
        self.hosted = set()  # (name, address) lines this watch appended to the server's /etc/hosts
        self.repinned, self.looked = set(), {}  # (address, port) re-pinned; {name: (when, addresses)}
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.settled = threading.Event()  # ready, or its output ended before it was
        self.reader = threading.Thread(target=self.read, name="egress-watch", daemon=True)
        self.poller = threading.Thread(target=self.poll, name="egress-release", daemon=True)

    @classmethod
    def started(cls, config, command, popen=None, lookup=None, own=None, every=1.0, timeout=WATCH_READY_SECONDS,
                gate=None, cut=None):
        """The watch of COMMAND (egress-watch in the connection's namespace), ready and what you released so far
        opened; None when it could not start (said: the server runs with its rules, its refusals are not logged)."""
        try:
            process = (popen or subprocess.Popen)(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        except OSError as exc:
            print(f"sandbox-ai mcp: egress: the watch of its rules did not start ({exc}): what they refuse is not "
                  "logged for this connection", file=sys.stderr, flush=True)
            return None
        watch = cls(config, process, lookup, own, every, gate, cut)
        watch.reader.start()
        watch.settled.wait(timeout)
        if not watch.ready.is_set():
            print("sandbox-ai mcp: egress: the watch of its rules " + ("ended before it was ready" if
                  watch.settled.is_set() else f"did not answer within {timeout} s") + ": what they refuse is not "
                  "logged for this connection", file=sys.stderr, flush=True)
            watch.close()
            return None
        watch.look_at_cut(wait=timeout)  # (a server that starts while the kill switch holds starts behind it)
        watch.release(wait=timeout)
        if gate is not None and callable(getattr(gate, "open_session", None)):
            with contextlib.suppress(Exception):  # (the session's networks open before the server dials them)
                gate.open_session()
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
                self.dns = message.get("dns") is True
                self.tls = message.get("tls") is True
                self.ready.set()
                self.settled.set()
            elif self.gate is not None and isinstance(message.get("query"), int) and \
                    isinstance(message.get("packet"), str):
                # (any other query of the stub: forwarded as it came in a session in the mode open - raw_answer)
                started = self.looking.acquire(blocking=False)
                try:
                    if started:
                        threading.Thread(target=self.raw_answer, name="egress-dns-raw", daemon=True,
                                         args=(message["query"], message["packet"], message.get("tcp") is True)).start()
                except RuntimeError:  # (no thread to be had)
                    self.looking.release()
                    started = False
                if not started:
                    self.write({"answer": message["query"], "packets": None})
            elif self.gate is not None and isinstance(message.get("query"), int) and \
                    isinstance(message.get("name"), str) and isinstance(message.get("type"), int):
                # (in a thread: a lookup pins addresses, and the watch's answer to that is read by this reader)
                started = self.looking.acquire(blocking=False)
                try:
                    if started:
                        threading.Thread(target=self.lookup_answer, name="egress-dns", daemon=True,
                                         args=(message["query"], message["name"], message["type"])).start()
                except RuntimeError:  # (no thread to be had)
                    self.looking.release()
                    started = False
                if not started:
                    self.write({"answer": message["query"], "rcode": 2, "addresses": []})
            elif self.gate is not None and isinstance(message.get("check"), int) and \
                    isinstance(message.get("address"), str) and isinstance(message.get("port"), int) and \
                    isinstance(message.get("kind"), str):
                # (the TLS name check's relay asks what a connection that says this name may do; in a thread as a lookup)
                started = self.looking.acquire(blocking=False)
                try:
                    if started:
                        threading.Thread(target=self.check_answer, name="egress-tls", daemon=True,
                                         args=(message["check"], message["address"], message["port"], message["kind"],
                                               message.get("name") if isinstance(message.get("name"), str) else None)
                                         ).start()
                except RuntimeError:
                    self.looking.release()
                    started = False
                if not started:
                    self.write({"answer": message["check"], "allow": False})
            elif isinstance(message.get("refused"), list) and len(message["refused"]) == 3:
                with contextlib.suppress(ValueError, TypeError):
                    record = refusal(self.config, *message["refused"], own=self.own)
                    print(refusal_line(record), file=sys.stderr, flush=True)
                    write_refusal(self.config["log"], record, self.full)
                    if (self.gate is not None or self.config.get("kind") in PINNED) and record["protocol"] == "tcp":
                        # (in a thread: opening it waits for an answer this reader has to read. One thread, in order -
                        # a server refused at thousands of addresses never has a thread for each; none to be had: the
                        # refusal waits for the next one's - the reader goes on, it answers the lookups and checks)
                        with contextlib.suppress(queue.Full, RuntimeError):
                            self.refusals.put_nowait((record["address"], record["port"]))
                            if self.judge is None:
                                judge = threading.Thread(target=self.judge_refusals, name="egress-ask", daemon=True)
                                judge.start()
                                self.judge = judge
            elif "released" in message or "flushed" in message or "problem" in message:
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
        if self.cut_held in ("all", "public"):
            return False  # (the kill switch cuts the internet: opened again when it is lifted)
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
        if self.gate is not None and callable(getattr(self.gate, "grant", None)):
            # A "session" server: a name you released for it is one its stub answers (and pins on that port).
            for host in new["allow_hosts"]:
                with contextlib.suppress(ValueError):
                    self.gate.grant(*runtime().egress_host(host))
        opened = [*new["allow_tcp"], *new["allow_private"], *new["allow_hosts"]]
        print(f"sandbox-ai mcp: egress: {self.config.get('server') or '?'} reaches {', '.join(opened)} now "
              "(released while it runs)", file=sys.stderr, flush=True)
        return True

    def look_at_cut(self, wait=10.0):
        """The kill switch's state read; a change applied (apply_cut). True when it changed."""
        if self.cut is None:
            return False
        try:
            effect = self.cut()
        except Exception:  # noqa: BLE001 - a state that cannot be read changes nothing
            return False
        return effect != self.cut_held and self.apply_cut(effect, wait)

    def apply_cut(self, effect, wait=10.0):
        """The table given what the kill switch EFFECT (None: lifted) means: the gate stops pinning and asking first
        (it forgets what it pinned), the released chain of the table is emptied - which also ends the connections its
        pins carried - and gets the rule that rejects what is cut (vpn_runtime.egress_flush_rules). What you released
        is opened again by the next look (release) and the gate pins again from the session's policy once it is lifted:
        a cut is temporary, it forgets nothing. False when the table did not take it (tried again at the next look)."""
        blocked = effect in ("all", "public")
        if self.gate is not None and blocked and callable(getattr(self.gate, "set_cut", None)):
            self.gate.set_cut(True)
        problem = self.flush_table(effect, wait)
        if problem:
            print(f"sandbox-ai mcp: egress: {self.config.get('server') or '?'}: the kill switch could not be applied "
                  f"to its rules ({problem}); tried again", file=sys.stderr, flush=True)
            return False
        if self.gate is not None and not blocked and callable(getattr(self.gate, "reopen", None)):
            # (also where the gate was not cut - "local", and its lift: the flush emptied its pins all the same, and a
            # gate that still took them for open never pinned them again)
            self.gate.reopen()
        print(f"sandbox-ai mcp: egress: {self.config.get('server') or '?'}: " + (
            {"all": "everything is cut (sandbox-ai net cut)", "public": "the internet is cut (sandbox-ai net cut)",
             "local": "your local network and this host are cut (sandbox-ai net cut)"}[effect] if effect else
            "the cut is lifted: what it may reach is opened again"), file=sys.stderr, flush=True)
        return True

    def flush_table(self, effect, wait=10.0):
        """The released chain of the table emptied - which ends the connections its pins carried - with the rule at
        its head that rejects what the kill switch EFFECT cuts (None: nothing; vpn_runtime.egress_flush_rules). As one
        step with the gate's forgetting (Gate.table: no pin crosses a flush); what you released is opened again by the
        next look (release). None when the table took it, else what it said (nothing is forgotten then)."""
        table = getattr(self.gate, "table", None)
        with table if table is not None else contextlib.nullcontext():
            answer = self.send({"block": effect, "own": [str(a) for a in self.own] if effect == "local" else []},
                               wait, "flush")
            if not answer or "problem" in answer:
                return str((answer or {}).get("problem", "no answer"))
            with self.sending:
                self.cut_held = effect
                for key in self.applied:
                    self.applied[key].clear()
            if callable(getattr(self.gate, "forget", None)):
                self.gate.forget()
        return None

    def look_at_revoked(self, wait=10.0, now=None, clock=time.monotonic):
        """What the session of a "session" server took back since its pins were opened (sandbox-ai net revoke, a
        wildcard, a stricter mode: Gate.stale, looked at every REVOKE_LOOK_SECONDS - less often where the look is slow:
        REVOKE_LOOK_SHARE), closed: the table knows no way to take one pin back, so its released chain is emptied as the
        kill switch empties it - with the block that holds now - and the gate pins again what the session still allows,
        your answers and, at the next look, what you released. True when the table was flushed. Nothing while the kill
        switch cuts the internet (nothing is open)."""
        stale = getattr(self.gate, "stale", None)
        if not callable(stale) or self.cut_held in ("all", "public"):
            return False
        now = time.monotonic() if now is None else now
        if self.revoke_looked is not None and 0 <= now - self.revoke_looked < self.revoke_pause:
            return False
        self.revoke_looked, began = now, clock()
        gone = sorted(stale())
        # (the look asks the session's supervisor; this thread applies the kill switch and your answers too)
        self.revoke_pause = max(REVOKE_LOOK_SECONDS, REVOKE_LOOK_SHARE * (clock() - began))
        if not gone:
            if callable(getattr(self.gate, "open_session", None)):
                self.gate.open_session()  # (a network the session allowed since: open before the server dials it)
            return False
        server = self.config.get("server") or "?"
        shown = ", ".join(a if "/" in a else f"[{a}]:{p}" if ":" in a else f"{a}:{p}" for a, p in gone[:8]) + (
            f" and {len(gone) - 8} more" if len(gone) > 8 else "")
        problem = self.flush_table(self.cut_held, wait)
        if problem:
            print(f"sandbox-ai mcp: egress: {server}: its session no longer allows {shown}, and its rules could not "
                  f"be emptied ({problem}); tried again", file=sys.stderr, flush=True)
            return False
        print(f"sandbox-ai mcp: egress: {server}: its session no longer allows {shown}: closed, with the connections "
              "there (what it may still reach is opened again)", file=sys.stderr, flush=True)
        if callable(getattr(self.gate, "reopen", None)):
            self.gate.reopen()
        return True

    def send(self, request, wait=10.0, op="release"):
        """REQUEST ({"allow_tcp", "allow_private", "pins"}; OP "flush": {"block", "own"}) to the watch, its answer
        ({"released"}, {"flushed"} or {"problem"}); None when it could not be sent. The request carries a number and
        its answer repeats it: one that comes after its time is not the next request's (a watch that repeats none -
        an older vpn_runtime.py in a VPN container - answers the request in flight)."""
        with self.sending:
            self.serial += 1
            number = self.serial
            with self.answered:
                self.answers.clear()
            if not self.write({op: request, "id": number}):
                return None

            def mine():
                return [answer for answer in self.answers if answer.get("id") in (None, number)]
            with self.answered:
                self.answered.wait_for(mine, timeout=wait)
                found = mine()
                return found[0] if found else {"problem": f"no answer within {wait} s"}

    def write(self, message):
        """MESSAGE (a dict) as one line to the watch; False when it could not be written."""
        with self.writing:
            try:
                self.process.stdin.write(json.dumps(message) + "\n")
                self.process.stdin.flush()
            except (OSError, ValueError, AttributeError):
                return False
        return True

    def lookup_answer(self, number, name, qtype):
        """The gate's answer to the stub's question NUMBER (a lookup of NAME), written to the watch."""
        try:
            try:
                rcode, addresses = self.gate.query(name, qtype)
            except Exception:  # noqa: BLE001 - a lookup that fails fails for the server only
                rcode, addresses = 2, []
            # (None: a name of no public host - one label, .arpa, .local - in a session in the mode open: the stub
            # forwards its query as it came, raw_answer)
            self.write({"answer": number, "forward": True} if rcode is None else
                       {"answer": number, "rcode": rcode, "addresses": addresses})
        finally:
            self.looking.release()

    def raw_answer(self, number, packet, tcp):
        """The answer to the stub's query NUMBER that is no plain question for an address (PACKET, base64: another type,
        class or opcode, several questions, a transfer over TCP): in a session in the mode open (Gate.forwards: Pentest
        Mode, P3-E1) forwarded as it came to this host's nameservers, their answers back as they came; any other:
        "packets" null - the stub answers it as before (no data, refused, dropped)."""
        try:
            packets = None
            with contextlib.suppress(Exception):  # (a query that fails fails for the server only: answered as before)
                if self.gate.forwards():
                    data = base64.b64decode(packet, validate=True)
                    if len(data) >= 12:
                        packets = [base64.b64encode(m).decode("ascii") for m in (self.forward or forward_query)(data, tcp)]
            self.write({"answer": number, "packets": packets})
        finally:
            self.looking.release()

    def check_answer(self, number, address, port, kind, name):
        """The gate's verdict on a connection of the server that the TLS name check's relay holds (ADDRESS:PORT, KIND and
        NAME as it said them), written to the watch. A connection refused for what it said is logged and said."""
        try:
            try:
                allow = self.gate.check(address, port, kind, name)
            except Exception:  # noqa: BLE001 - a verdict that fails closes the connection
                allow = False
            if not allow and kind != "address":
                with contextlib.suppress(ValueError, TypeError, KeyError):
                    # (the name is the server's bytes - an SNI is any ASCII, escapes and line ends too: said and
                    # logged as the host name the gate read, never as it came; review 0.2.81 a)
                    shown = session_module().clean_name(name) if name else None
                    with self.answered:  # (once for what it said: a server repeats a connection as fast as it likes)
                        told = (str(address), int(port), shown)
                        if told in self.checks_said or len(self.checks_said) >= REFUSALS_WAITING:
                            raise KeyError(told)
                        self.checks_said.add(told)
                    record = refusal(self.config, address, "tcp", port, own=self.own)
                    record["why"] = ("TLS name check: the connection says " + (f"the name {shown}" if shown else
                                                                               "no host name")
                                     + ", which its session does not allow (asked, see sandbox-ai approvals)")
                    record["name"] = shown
                    print(refusal_line(record), file=sys.stderr, flush=True)
                    write_refusal(self.config["log"], record, self.full)
            self.write({"answer": number, "allow": allow})
        finally:
            self.looking.release()

    def released_address(self, address, port):
        """Whether you released ADDRESS:PORT for the server by address (mcp allow --allow-tcp, --allow-private, or its
        start's own options): such a connection passes the TLS name check unread."""
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return False
        with self.sending:
            tcp, nets = set(self.applied["allow_tcp"]), set(self.applied["allow_private"])
        tcp |= set(self.config.get("allow_tcp") or [])
        nets |= set(self.config.get("allow_private") or [])
        rt = runtime()
        with contextlib.suppress(ValueError, TypeError):
            if any(rt.egress_endpoint(value) == (str(ip), int(port)) for value in tcp):
                return True
            return any(ip in ipaddress.ip_network(str(net), strict=False) for net in nets
                       if ipaddress.ip_network(str(net), strict=False).version == ip.version)
        return False

    def judge_refusals(self):
        """What the table refused, one after the other, until the watch ends: opened where the session allows it, else
        asked (the gate); a server with pinned names: opened where the address is one of a name of its now (repin)."""
        while not self.stop.is_set():
            try:
                address, port = self.refusals.get(timeout=0.5)
            except queue.Empty:
                continue
            if self.gate is not None:
                self.gate_refused(address, port)
            else:
                with contextlib.suppress(Exception):  # (a lookup that fails: this refusal stays one)
                    self.repin(address, port)

    def gate_refused(self, address, port):
        with contextlib.suppress(Exception):  # (a question that could not be filed: the connection stays refused)
            self.gate.refused(address, "tcp", port)

    def session_open(self):
        """The gate's session is in the security mode open (Pentest Mode): its agent reaches every address, this host's
        own too (the user 2026-12-30, "lift everything": P3-E2) - so does the server."""
        with contextlib.suppress(Exception):  # (a session that cannot be read: as it was, this host stays out)
            return self.gate is not None and self.gate.policy.open()
        return False

    def pin(self, addresses, port, wait=10.0):
        """The gate's ADDRESSES opened for PORT (TCP) in the server's table: only public addresses, never one of this
        host's own (but in a session in the mode open: session_open), never a metadata service (the watch refuses
        that). True when they are open."""
        own = set() if self.session_open() else {str(v) for v in self.own}
        usable = [a for a in addresses if a not in own]
        if not usable:
            return False
        answer = self.send({"allow_tcp": [], "allow_private": [], "pins": [[a, int(port)] for a in usable]}, wait)
        return bool(answer) and "problem" not in answer

    def open_nets(self, nets, wait=10.0, everything=False):
        """The gate's NETS (its session's networks, Gate.open_session) opened in the server's table, without this host's
        own addresses and the metadata services in them (a network of yours holds this host: the rest of it is opened);
        never every address. EVERYTHING (a session in the security mode open, Pentest Mode: its agent reaches every
        address): every address too, as its two halves (a release of 0.0.0.0/0 is refused), the clouds' metadata
        services and this host's own addresses in it (its agent reaches them in the mode open: P3-E2). The networks it
        opened (Gate.nets: NETS, what is taken back is judged by them)."""
        rt = runtime()
        holes = [] if everything else [*rt.EGRESS_METADATA, *(ipaddress.ip_network(str(a)) for a in self.own)]
        usable, whole = [], []
        for net in map(ipaddress.ip_network, nets):
            pieces = [net] if net.prefixlen > 0 else list(net.subnets()) if everything else []
            for hole in holes:
                pieces = [rest for piece in pieces if not (piece.version == hole.version and piece.subnet_of(hole))
                          for rest in (piece.address_exclude(hole) if piece.version == hole.version and
                                       hole.subnet_of(piece) else [piece])]
            usable += [str(piece) for piece in sorted(pieces)]
            whole += [str(net)] if pieces else []
        answer = self.send({"allow_tcp": [], "allow_private": usable, "pins": []}, wait) if usable else None
        return whole if answer and "problem" not in answer else []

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
            with contextlib.suppress(Exception):
                self.look_at_cut()
            with contextlib.suppress(Exception):  # (before the releases: its flush empties them, they follow at once)
                self.look_at_revoked()
            with contextlib.suppress(Exception):  # (a damaged file, a lookup that fails: tried again)
                self.release()
            if self.gate is not None:
                with contextlib.suppress(Exception):
                    self.gate.poll()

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
        if self.gate is not None:
            # Its questions end with it: an answer could open nothing for this connection any more.
            with contextlib.suppress(Exception):
                self.gate.close()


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
    data[0].inheritable |= (1 << CAP_NET_ADMIN) | (1 << CAP_NET_BIND_SERVICE)
    if libc.capset(ctypes.byref(header), data) != 0:
        raise OSError(ctypes.get_errno(), "capset failed")
    for capability in (CAP_NET_ADMIN, CAP_NET_BIND_SERVICE):
        if libc.prctl(47, 2, capability, 0, 0) != 0:  # PR_CAP_AMBIENT, PR_CAP_AMBIENT_RAISE
            raise OSError(ctypes.get_errno(), "the ambient capability could not be raised")


def loading_what(number, calls):
    """What the call NUMBER of CALLS (egress_calls) loads, for its failure: which of how many, and its size."""
    return "loading the egress rules" + (f" (call {number + 1} of {len(calls)}, {len(calls[number].encode())} bytes)"
                                         if len(calls) > 1 else "")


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
    calls = runtime().egress_calls(rules)  # (a long list of pins: in calls of bounded size)
    steps = [([nft, "-f", "-"], call, loading_what(number, calls)) for number, call in enumerate(calls)]
    steps.append(([nft, "list", "table", "inet", runtime().EGRESS_TABLE], None, "listing the egress rules"))
    for number, (command, data, what) in enumerate(steps):
        try:
            done = run(command, input=data, capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError(f"{what}: {exc}") from None
        if done.returncode != 0:
            if number and data is not None:  # (a call after the first failed: nothing half loaded)
                with contextlib.suppress(OSError, subprocess.SubprocessError):
                    run([nft, "delete", "table", "inet", runtime().EGRESS_TABLE], capture_output=True, text=True,
                        timeout=30)
            raise ValueError(f"{what} failed: {(done.stderr or '').strip()[-300:] or done.returncode}")
    problem = runtime().egress_problem(done.stdout, kind)
    if problem:
        raise ValueError(problem)


def main(argv):
    if len(argv) > 3 and argv[0] == "--internal-egress-guard" and argv[2] == "--":
        try:
            planned = decoded(argv[1])
            config, command = resolved(planned), argv[3:]
            if planned.get("kind") == "session" and config.get("kind") != "session":
                # Your default sends it to the internet: its run line was made for a server of its session, whose one
                # resolver is the stub of its namespace - no stub runs now, and the guard refuses a resolver option
                # on an internet server's line. It gets its container's own resolver, as --network internet does.
                command = [token for token in command if token != f"--dns={SESSION_DNS}"]
            return guard(config, command)
        except ValueError as exc:
            print(f"sandbox-ai mcp: egress: MCP server refused: {exc}", file=sys.stderr, flush=True)
            return 125
    print("mcp_egress.py is used by sandbox-ai mcp (see its docstring)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
