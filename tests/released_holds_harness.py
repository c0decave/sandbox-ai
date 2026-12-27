"""One running sandbox for tests/test_released_holds*.py, every part of it the real code that decides what it may
reach once the human released something, without Podman or a kernel:

  - the supervisor's state (runtime.RuntimeNetwork), its firewall's runtime and mode chains (the nft text it applies,
    judged packet by packet by `firewall`, an oracle written here), its approval broker (runtime.ApprovalBroker) and
    its control socket (runtime.control_server: what `sandbox-ai net`, `approvals decided|ask-again` and the app ask);
  - the connection proxy (runtime.ProxyServer with its allow-list file, the supervisor's real channel to it:
    runtime.AskChannel and runtime.serve_asks), its connections sent to a local echo service (CONNECT) instead of the
    destination the firewall's redirect would name;
  - the sandbox's /etc/hosts (the session's hosts file `net allow` and an answered lookup write) and its DNS stub
    (runtime.dns_logger) for names it does not hold;
  - the host's side: `sandbox-ai net` (net.main) and `sandbox-ai approvals` (approvals.main, approvals.answer) against
    this run, registered as a running one.
"""
import contextlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import tempfile
import threading
import time
from test_proxy import complete_records  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_net_released_holds", ROOT / "sandbox/net.py")
net = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(net)
rt = net.launcher().RUNTIME
ap = net.approvals_module()

RUN = "codex-1234abcd"
# Public addresses (approvals open only those for a name): a CDN's IPv4 and IPv6 of one name, and a second one.
CDN4, CDN6, OTHER4 = "93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946", "151.101.1.69"


def tcp_echo():
    """Every destination the proxy reaches: a line comes back with "echo:" before it."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(64)

    def serve(connection):
        with connection, contextlib.suppress(OSError):
            for line in connection.makefile("rb"):
                connection.sendall(b"echo:" + line)

    def accept():
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            threading.Thread(target=serve, args=(connection,), daemon=True).start()
    threading.Thread(target=accept, daemon=True).start()
    return server


# --- the firewall: what the runtime and mode chains the supervisor applied do with one packet -------------------------

RULE = re.compile(r"add rule inet agent_sandbox (runtime|mode) (.*) (accept|return|drop)$")
PROTOCOLS = {"tcp": 6, "udp": 17}  # (runtime.TCP_PROTOCOL: the sets key the protocol by number)


def chain_lines(scripts, chain):
    """The rules of CHAIN as the last script that flushed it left them."""
    lines = None
    for script in scripts:
        for line in script.splitlines():
            if line == f"flush chain inet agent_sandbox {chain}":
                lines = []
            else:
                found = RULE.fullmatch(line)
                if found and found[1] == chain and lines is not None:
                    lines.append((found[2], found[3]))
    return lines or []


SET_ELEMENTS = re.compile(r"(add|delete) element inet agent_sandbox (\S+) \{ (.*) \}")


def set_members(scripts):
    """The named sets' elements (NAME -> {element as text}) as the scripts left them: `flush set`, `add element` and
    `delete element` in order (the allow-lists of the run are in sets since 0.2.83, the rules look them up)."""
    members = {}
    for script in scripts:
        for line in script.splitlines():
            line = line.strip()
            flushed = re.fullmatch(r"flush set inet agent_sandbox (\S+)", line)
            if flushed:
                members[flushed[1]] = set()
                continue
            found = SET_ELEMENTS.fullmatch(line)
            if found:
                items = {item.strip() for item in found[3].split(",") if item.strip()}
                held = members.setdefault(found[2], set())
                held.update(items) if found[1] == "add" else held.difference_update(items)
    return members


def in_set(ip, elements):
    """True if the address IP is in one of ELEMENTS (an address, a network or a range A-B)."""
    for element in elements:
        if "-" in element:
            first, last = (ipaddress.ip_address(part.strip()) for part in element.split("-", 1))
            if first.version == ip.version and first <= ip <= last:
                return True
        elif ip.version == ipaddress.ip_network(element, strict=False).version and \
                ip in ipaddress.ip_network(element, strict=False):
            return True
    return False


def matches(condition, address, port, proto, mark, members=None):
    ip = ipaddress.ip_address(address)
    rest = condition.strip()
    matched = True
    members = members or {}
    while rest:
        found = re.match(r"meta skuid (\d+)", rest)
        if found:  # (the proxy's user, 0.2.84's UDP relay: these packets are the agent's, never its)
            matched &= False
            rest = rest[found.end():].strip()
            continue
        found = re.match(r"meta nfproto ipv([46]) (ip6?) daddr \. meta l4proto \. th dport @(\S+)", rest)
        if found:
            pair = f"{ip} . {PROTOCOLS.get(proto, proto)} . {port}"
            matched &= ip.version == int(found[1]) and pair in members.get(found[3], ())
            rest = rest[found.end():].strip()
            continue
        found = re.match(r"(ip6?) daddr @(\S+)", rest)
        if found:
            matched &= ip.version == (4 if found[1] == "ip" else 6) and in_set(ip, members.get(found[2], ()))
            rest = rest[found.end():].strip()
            continue
        found = re.match(r"meta mark (0x[0-9a-f]+) ", rest + " ")
        if found:
            matched &= mark == int(found[1], 16)
            rest = rest[found.end():].strip()
            continue
        found = re.match(r"(ip6?) daddr (\S+)", rest)
        if found:
            network = ipaddress.ip_network(found[2], strict=False)
            matched &= ip.version == (4 if found[1] == "ip" else 6) and ip.version == network.version and ip in network
            rest = rest[found.end():].strip()
            continue
        found = re.match(r"(tcp|udp) dport (\d+)", rest)
        if found:
            matched &= proto == found[1] and port == int(found[2])
            rest = rest[found.end():].strip()
            continue
        if rest.startswith("meta nfproto") or rest.startswith("ct ") or rest.startswith("oifname"):
            return None  # (a pass of the start's: not one of these packets)
        raise AssertionError(f"the oracle does not know {rest!r}")
    return matched


def firewall(scripts, address, port, proto="tcp", mark=0):
    """True if the run-time part of the firewall (the runtime chain's accepts) lets a new packet to ADDRESS:PORT over
    PROTO pass, and the mode chain (when the run's mode narrowed the start) does not drop it."""
    members = set_members(scripts)
    accepted = any(verdict == "accept" and matches(condition, address, port, proto, mark, members)
                   for condition, verdict in chain_lines(scripts, "runtime"))
    mode = chain_lines(scripts, "mode")
    if mode:
        for condition, verdict in mode:
            if condition == "" and verdict == "drop":
                return False
            if matches(condition, address, port, proto, mark, members):
                break
    return accepted


# --- the run ------------------------------------------------------------------------------------------------------

class Sandbox:
    """A registered running sandbox RUN (as tests/test_net.py's), its supervisor and proxy threads of this process."""

    def __init__(self, tmp_path, monkeypatch, base=None, timeout=2, resolver=None, broker_options=None,
                 address_by_name="verified"):
        self.short = Path(tempfile.mkdtemp(prefix="hold-", dir="/tmp"))
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(self.short))
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
        monkeypatch.setattr(rt, "WILDCARDS", set())
        monkeypatch.setattr(net, "USER_RUNTIME", tmp_path / "run-user")
        monkeypatch.setattr(net.liveness(), "inside_sandbox", lambda *a, **k: False)

        def no_podman(*args, **kwargs):
            raise FileNotFoundError("podman")
        monkeypatch.setattr(net.liveness(), "RUNNER", no_podman)
        net.liveness()._cache.clear()
        monkeypatch.setattr(ap, "policy_scope", lambda: "always")
        self.tmp, self.monkeypatch, self.timeout = tmp_path, monkeypatch, timeout
        self.session = tmp_path / "session"
        self.session.mkdir()
        self.hosts = self.session / "hosts"
        self.hosts.write_text("127.0.0.1 localhost\n")
        self.workspace = tmp_path / "app"
        self.workspace.mkdir()
        self.dir = net.launcher().runs_dir() / RUN
        (self.dir / "approvals").mkdir(parents=True)
        self.record = {"run": RUN, "agent": "codex", "pid": os.getpid(), "workspace": str(self.workspace),
                       "session_dir": str(self.session), "started": "now", "session": None, "proxy": True,
                       "ask": "on", "ask_timeout": timeout, "net_cut": True}
        (self.dir / "run.json").write_text(json.dumps(self.record))
        (self.dir / net.CUT_READY).write_text("")  # its supervisor takes the kill switch (net cut)
        self.record["directory"] = str(self.dir)
        self.resolver = resolver or (lambda name: [CDN4, CDN6])
        self.scripts, self.stop = [], threading.Event()
        self.allow_file = self.dir / "allow.json"
        self.base = dict(base or {"loopback": []})
        self.network = rt.RuntimeNetwork(self.base, self.allow_file, self.scripts.append)
        self.broker = rt.ApprovalBroker(self.dir / "approvals", self.network, timeout=timeout, poll=0.02,
                                        hosts_file=self.hosts, verify_seconds=1, **(broker_options or {}))
        # The supervisor's NameRelease (runtime.run_names): an address of a released name that proves it passes by
        # name; the host's resolver (approvals.answer_lookup) stands in as self.resolver.
        self.names = rt.NameRelease(self.network, setting=address_by_name, hosts_file=self.hosts,
                                    resolve=lambda name: list(self.resolver(name)))
        self.broker.names = self.names
        # (as the supervisor runs it: net allow pins a name after the firewall opened its addresses - network review 1 -,
        # so the allow file's names follow /etc/hosts a moment later, by this watch)
        threading.Thread(target=self.names.watch, args=(self.stop, 0.05), daemon=True).start()
        self.control = threading.Thread(target=rt.control_server, args=(self.dir / "control.sock", self.network,
                                                                         self.stop),
                                         kwargs={"broker": self.broker}, daemon=True)
        self.control.start()
        deadline = time.monotonic() + 5
        while not (self.dir / "control.sock").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        # The proxy and its channel to the supervisor.
        self.echo = tcp_echo()
        self.log = tmp_path / "connections.jsonl"
        self.fd = os.open(self.log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        self.destinations, self.reached = {}, []
        target = self.echo.getsockname()

        def connect(address, timeout=None):
            self.reached.append(address)
            return socket.create_connection(target, timeout)
        self.proxy = rt.ProxyServer({"allow": self.base, "allow_file": str(self.allow_file), "body_limit": 65536,
                                     "address_by_name": address_by_name},
                                    self.fd, run_dir=tmp_path, connect=connect,
                                    destination=lambda client: self.destinations[client.getpeername()[1]])
        supervisor_end, proxy_end = socket.socketpair()
        self.channel_ends = (supervisor_end, proxy_end)
        threading.Thread(target=rt.serve_asks, args=(supervisor_end, self.broker), kwargs={"names": self.names},
                         daemon=True).start()
        self.proxy.asker = self.proxy.who = rt.AskChannel(proxy_end, timeout=timeout + 15)
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(64)
        self.proxy.serve([self.listener])
        self.answered = []

    # -- the agent's side ----------------------------------------------------------------------------------------

    def open(self, address, port):
        """A connection of the agent to ADDRESS:PORT (the proxy takes it, as the firewall's redirect would)."""
        client = socket.socket()
        client.bind(("127.0.0.1", 0))
        self.destinations[client.getsockname()[1]] = (address, int(port))
        client.settimeout(15)
        client.connect(("127.0.0.1", self.listener.getsockname()[1]))
        return client

    @staticmethod
    def talk(client, line=b"hello\n"):
        """The echo of LINE through CLIENT, b"" when the proxy refused (closed or reset) it."""
        try:
            client.sendall(line)
            data = b""
            while not data.endswith(b"\n"):
                chunk = client.recv(4096)
                if not chunk:
                    break
                data += chunk
            return data
        except OSError:
            return b""

    def questions(self, kind=None):
        found = []
        for path in sorted((self.dir / "approvals").glob("*.json")):
            if rt.QUESTION_ID.fullmatch(path.stem):
                question = json.loads(path.read_text())
                if kind is None or question.get("kind") == kind:
                    found.append(question)
        return found

    def wait_question(self, seen, kind=None, wait=8.0):
        """The first question not in SEEN (IDs) - None after WAIT seconds."""
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            for question in self.questions(kind):
                if question["id"] not in seen:
                    return question
            time.sleep(0.02)
        return None

    def answer_next(self, decision, scope, seen=None, kind=None, how=None):
        """Answer the next new question in a thread, as `sandbox-ai approvals allow|deny ID --scope SCOPE` does
        (approvals.answer; HOW: another way, called with the question). The thread."""
        seen = set(q["id"] for q in self.questions()) if seen is None else seen

        def answer():
            question = self.wait_question(seen, kind)
            if question is None:
                return
            if how is not None:
                self.answered.append((question, how(question)))
                return
            lines = []
            ap.answer(question["id"], decision, scope, runs={RUN: self.record}, resolver=self.resolver,
                      out=lines.append, wait=3.0)
            self.answered.append((question, lines))
        thread = threading.Thread(target=answer, daemon=True)
        thread.start()
        return thread

    def attempt(self, address, port, decision=None, scope=None, kind=None, host="x.example"):
        """("pass" | "refused", the question asked or None): one connection to ADDRESS:PORT, its question (if one is
        asked) answered DECISION SCOPE."""
        seen = {q["id"] for q in self.questions()}
        thread = self.answer_next(decision, scope, seen, kind) if decision else None
        before = len(self.reached)
        wanted = (str(ipaddress.ip_address(address)), int(port))

        def passed():
            return wanted in [(str(ipaddress.ip_address(a)), int(p)) for a, p in self.reached[before:]]
        client = self.open(address, port)
        with client:
            if int(port) == 443:  # TLS or HTTP only there: an HTTP request, passed once the proxy connects for it
                client.sendall(f"GET / HTTP/1.1\r\nHost: {host}\r\n\r\n".encode())
                client.settimeout(0.05)
                deadline = time.monotonic() + self.timeout + 8
                while not passed() and time.monotonic() < deadline:
                    try:
                        if client.recv(4096) == b"":
                            break  # refused: closed
                    except socket.timeout:
                        continue
                    except OSError:
                        break
            else:
                self.talk(client)
        if thread is not None:
            thread.join(10)
        asked = [q for q in self.questions() if q["id"] not in seen]
        return ("pass" if passed() else "refused"), (asked[0] if asked else None)

    def stub(self, pinned=(), forward=None, wildcards=None):
        """The sandbox's DNS stub (runtime.dns_logger) for this run, its logs in LOG_DIR; PINNED: the names of the
        start's own pins (config.json "pinned")."""
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(("127.0.0.1", 0))
        self.stub_port = probe.getsockname()[1]
        probe.close()
        self.logs = self.tmp / "log"
        self.logs.mkdir(exist_ok=True)
        self.monkeypatch.setattr(rt, "LOG_DIR", self.logs)
        threading.Thread(target=rt.dns_logger, args=(set(pinned), self.stub_port, self.stop, self.broker, (), None,
                                                      None, forward, 53, wildcards, rt.HostsPins(self.hosts)),
                         daemon=True).start()
        time.sleep(0.1)

    def lookup(self, name, qtype=1, wait=5):
        """(RCODE, [addresses]) of the stub's answer to a query of NAME for QTYPE (1: A, 28: AAAA), waited for WAIT
        seconds."""
        query = struct.pack("!HHHHHH", 0x1234, 0x0100, 1, 0, 0, 0) + b"".join(
            bytes([len(part)]) + part.encode() for part in name.split(".")) + b"\0" + struct.pack("!HH", qtype, 1)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(wait)
            sock.sendto(query, ("127.0.0.1", self.stub_port))
            answer = sock.recv(4096)
        flags, _, count = struct.unpack("!HHH", answer[2:8])
        position, found = len(query), []
        for _ in range(count):
            if answer[position] & 0xC0 == 0xC0:
                position += 2
            else:
                while answer[position]:
                    position += 1 + answer[position]
                position += 1
            kind, _, _, size = struct.unpack("!HHIH", answer[position:position + 10])
            data = answer[position + 10:position + 10 + size]
            position += 10 + size
            if kind in (1, 28):
                found.append(str(ipaddress.ip_address(data)))
        return flags & 0xF, found

    def denied_names(self):
        path = self.logs / "egress-denied.jsonl"
        return [json.loads(line).get("host") for line in path.read_text().splitlines()] if path.exists() else []

    # -- the layers ----------------------------------------------------------------------------------------------

    def firewall(self, address, port, proto="tcp", mark=0):
        return firewall(self.scripts, address, port, proto, mark)

    def allow_list(self):
        """The proxy's allow-list as the proxy reads it now."""
        return self.proxy.allow()

    def proxy_allows(self, address, port):
        return rt.allowed_destination(self.proxy.allow(), address, int(port))

    def pinned(self):
        """{name: [addresses]} of the sandbox's /etc/hosts."""
        names = {}
        for line in self.hosts.read_text().splitlines():
            fields = line.split("#", 1)[0].split()
            for name in fields[1:]:
                names.setdefault(name, []).append(fields[0])
        return names

    def show(self):
        lines = []
        assert net.main(["show", RUN, "--json"], out=lines.append) == 0
        return json.loads("\n".join(lines))

    def net(self, *argv, resolver=None):
        lines = []
        status = net.main(list(argv), out=lines.append,
                          resolver=resolver or (lambda hosts: {h: self.resolver(h) for h in hosts}))
        return status, lines

    def approvals(self, *argv):
        lines = []
        status = ap.main(list(argv), out=lines.append)
        return status, lines

    def records(self, event=None):
        found = complete_records(self.log.read_text())
        return [r for r in found if event is None or r.get("event") == event]

    def close(self):
        self.stop.set()
        self.network.allow_file = None  # a "once" that ends later writes nothing into a removed folder
        with contextlib.suppress(Exception):
            self.proxy.close([self.listener])  # (its accept loops end before the listener is closed)
        with contextlib.suppress(OSError):
            self.listener.close()
        with contextlib.suppress(OSError):
            self.echo.close()
        for end in self.channel_ends:
            with contextlib.suppress(OSError):
                end.close()
        self.control.join(5)
        shutil.rmtree(self.short, ignore_errors=True)
