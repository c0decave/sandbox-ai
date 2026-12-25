"""An address is released because its name is (docs/design/address-by-name.md): the connection proxy end to end - real
TLS on both sides, a fake upstream with a certificate for the released name and one for another name, the real
supervisor's side (NameRelease, RuntimeNetwork, serve_asks) over the real channel, a resolver stub for the host's
lookups. The firewall's redirect is replaced by a fixed original destination and the upstream connection by one to
the fake server; everything else is the real code."""
import contextlib
import http.server
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import socketserver
import ssl
import threading
import time

import pytest
from test_proxy import complete_records  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_runtime_by_name", ROOT / "sandbox/runtime.py")
rt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rt)

pytestmark = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")

NAME, OTHER = "cdn.example.com", "other.example.com"
PUBLIC, PINNED, PRIVATE = "93.184.216.34", "93.184.216.1", "10.1.2.3"
LEFT = []


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        body = json.dumps({"path": self.path, "host": self.headers.get("Host")}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


@pytest.fixture(autouse=True)
def stop_what_tests_left():
    yield
    while LEFT:
        with contextlib.suppress(Exception):
            LEFT.pop()()


def serve(context=None):
    server = Server(("127.0.0.1", 0), Handler)
    if context is not None:
        server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    LEFT.append(lambda: (server.shutdown(), server.server_close()))
    return server.server_address[1]


@pytest.fixture
def pki(tmp_path):
    """The proxy's session CA, and an upstream CA (the host's trusted roots) with a certificate for NAME and one for
    OTHER."""
    session, upstream = tmp_path / "session-run", tmp_path / "upstream-run"
    rt.create_ca(session, tmp_path / "session-ca", bundles=())
    rt.create_ca(upstream, tmp_path / "upstream-ca", bundles=())
    servers = {}
    for name in (NAME, OTHER):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(rt.server_certificate(upstream, name)), str(upstream / "leaf.key"))
        servers[name] = context
    return {"run": session, "ca": tmp_path / "session-ca" / "ca.pem", "servers": servers,
            "upstream": ssl.create_default_context(cafile=str(upstream / "ca.pem")),
            "upstream_ca": tmp_path / "upstream-ca" / "ca.pem"}


class Run:
    """One sandbox's proxy and supervisor: the proxy connects to UPSTREAM_PORT whatever the agent dialled
    (DESTINATION); the supervisor's NameRelease answers it over the channel and opens the firewall (RULES)."""

    def __init__(self, tmp_path, pki, upstream_port, destination=(PUBLIC, 443), setting="verified", no_inspect=(),
                 hosts=f"{PINNED} {NAME}\n", wildcards=(), mode=None, resolve=None, asker=None, cut=None, allow=None,
                 names=None):
        base = {"https": [f"{PINNED}/32"], **(allow or {})}
        self.lookups = []
        if names is not None:  # the supervisor's side given (a broker's NameRelease and network)
            self.names, self.network, self.hosts = names, names.network, names.hosts_file
            self.rules, self.allow_path = None, Path(names.network.allow_file)
            base = dict(names.network.base)
        else:
            self.hosts = tmp_path / "hosts"
            self.hosts.write_text("127.0.0.1 localhost\n" + hosts)
            self.rules, self.allow_path = [], tmp_path / "allow.json"
            self.network = rt.RuntimeNetwork(base, self.allow_path, self.rules.append)

            def resolving(name):
                self.lookups.append(name)
                return resolve(name) if callable(resolve) else resolve
            self.names = rt.NameRelease(self.network, setting=setting, hosts_file=self.hosts,
                                        wildcards=lambda: set(wildcards), no_inspect=list(no_inspect),
                                        mode=mode or {}, resolve=resolving if resolve is not None else None)
        self.network.cut_settings = rt.cut_settings({}) if cut else self.network.cut_settings
        self.names.refresh()  # the released names into the proxy's allow file (the supervisor's NameRelease.watch)
        proxy_end, supervisor_end = socket.socketpair()
        LEFT.extend([proxy_end.close, supervisor_end.close])
        threading.Thread(target=rt.serve_asks, args=(supervisor_end, None), kwargs={"names": self.names},
                         daemon=True).start()
        self.channel = rt.AskChannel(proxy_end, timeout=10)
        self.log = tmp_path / "connections.jsonl"
        self.fd = os.open(self.log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        LEFT.append(lambda: os.close(self.fd))
        if cut:
            self.network.set_cut(cut)
        config = {"body_limit": 65536, "allow": base, "allow_file": str(self.allow_path),
                  "no_inspect": list(no_inspect), "address_by_name": setting}
        self.server = rt.ProxyServer(config, self.fd, run_dir=pki["run"], destination=lambda sock: destination,
                                     upstream=pki["upstream"], who=self.channel, asker=asker,
                                     connect=lambda target, timeout=30: socket.create_connection(
                                         ("127.0.0.1", upstream_port), timeout=timeout))
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        self.port = listener.getsockname()[1]
        self.server.serve([listener])
        self.upstream_port = upstream_port
        LEFT.append(lambda: (self.server.close([listener]), listener.close()))

    def records(self, until, wait=5.0):
        deadline = time.monotonic() + wait
        while True:
            found = complete_records(self.log.read_text())
            if any(until(r) for r in found) or time.monotonic() > deadline:
                return found

    def record(self, event, wait=5.0):
        found = self.records(lambda r: r.get("event") == event, wait)
        matching = [r for r in found if r.get("event") == event]
        assert matching, found
        return matching[-1]

    def allow(self):
        return json.loads(self.allow_path.read_text()) if self.allow_path.exists() else {}


def https(port, ca, request, name=NAME):
    context = ssl.create_default_context(cafile=str(ca))
    with socket.create_connection(("127.0.0.1", port), timeout=10) as raw, \
            context.wrap_socket(raw, server_hostname=name) as tls:
        tls.sendall(request)
        data = b""
        while True:
            chunk = tls.recv(65536)
            if not chunk:
                return data
            data += chunk


def plain(port, request):
    with socket.create_connection(("127.0.0.1", port), timeout=10) as raw:
        raw.sendall(request)
        data = b""
        with contextlib.suppress(OSError):
            while True:
                chunk = raw.recv(65536)
                if not chunk:
                    break
                data += chunk
        return data


def get(name=NAME, host=None):
    return f"GET /x HTTP/1.1\r\nHost: {host or name}\r\nConnection: close\r\n\r\n".encode()


# --- inspected TLS: the certificate proves the name ------------------------------------------------------------------

def test_a_released_name_passes_at_an_address_nobody_released_when_its_certificate_proves_it(tmp_path, pki):
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]))
    answer = https(run.port, pki["ca"], get())
    assert answer.startswith(b"HTTP/1.1 200") and NAME.encode() in answer
    record = run.record("http")
    assert record["by_name"] == {"name": NAME, "proof": "certificate", "released": "pinned", "checked": "near"}
    assert record["destination"] == f"{PUBLIC}:443" and record["host"] == NAME
    # Opened for that name alone: the firewall reaches it, the proxy's allow-list keeps it apart from what you released.
    assert f"add element inet agent_sandbox run_tcp4 {{ {PUBLIC} . 6 . 443 }}" in run.rules[-1]  # (the lists are in sets: 0.2.83)
    allow = run.allow()
    assert allow["by_name"] == [[PUBLIC, 443, [NAME]]] and [PUBLIC, 443] not in allow.get("tcp", [])
    assert not rt.allowed_destination(allow, PUBLIC, 443) and rt.by_name_allowed(allow, PUBLIC, 443, NAME)
    assert run.network.shown()["by_name"] == [{"address": PUBLIC, "port": 443, "names": [NAME]}]


def test_a_certificate_for_another_name_fails_closed_and_closes_the_address_again(tmp_path, pki):
    run = Run(tmp_path, pki, serve(pki["servers"][OTHER]))  # the address serves OTHER, the agent names NAME
    answer = https(run.port, pki["ca"], get())
    # nothing of the server reached the agent: the sandbox's refusal, said (ARTEX review r2, finding 9)
    assert answer.startswith(b"HTTP/1.1 403") and b"sandbox-ai: refused:" in answer and b"other" not in answer
    record = run.record("tls-upstream-failed")
    assert record["by_name"]["name"] == NAME and record["failure"] == "certificate"
    deadline = time.monotonic() + 5
    while run.allow().get("by_name") and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not run.allow().get("by_name") and run.network.by_name == {}


FAR = "151.101.1.1"  # public, and nowhere near the name's pinned address


class Counted:
    """The proxy's way to its destination, counted: what was contacted at all."""

    def __init__(self, port):
        self.port, self.calls = port, []

    def __call__(self, target, timeout=30):
        self.calls.append(target)
        return socket.create_connection(("127.0.0.1", self.port), timeout=timeout)


def test_an_address_far_from_the_name_is_never_contacted_unasked(tmp_path, pki):
    """The certificate is checked by connecting there: an address the agent chose that the host's resolver does not
    give the name, nor next to one, is not dialled at all (a channel out through the addresses it picks)."""
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), destination=(FAR, 443), resolve=lambda name: [PUBLIC])
    counted = Counted(run.upstream_port)
    run.server.connect = counted
    with pytest.raises((ssl.SSLError, OSError)):
        https(run.port, pki["ca"], get())
    assert "nothing is sent there unasked" in run.record("denied")["by_name_refused"]["why"]
    assert counted.calls == [] and run.lookups == [NAME]


def test_an_address_the_hosts_resolver_gives_the_name_passes_wherever_it_lies(tmp_path, pki):
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), destination=(FAR, 443), resolve=lambda name: [FAR])
    assert https(run.port, pki["ca"], get()).startswith(b"HTTP/1.1 200")
    assert run.record("http")["by_name"]["checked"] == "resolver"


def test_next_to_what_the_hosts_resolver_gives_counts_too(tmp_path, pki):
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), destination=(FAR, 443), resolve=lambda name: ["151.101.1.9"])
    assert https(run.port, pki["ca"], get()).startswith(b"HTTP/1.1 200")
    assert run.record("http")["by_name"]["checked"] == "near"


def test_after_too_many_failed_certificates_only_the_hosts_resolver_opens(tmp_path, pki, monkeypatch):
    monkeypatch.setattr(rt, "BY_NAME_FAILURES", 1)
    run = Run(tmp_path, pki, serve(pki["servers"][OTHER]))
    with contextlib.suppress(ssl.SSLError, OSError):
        https(run.port, pki["ca"], get())
    run.record("tls-upstream-failed")
    deadline = time.monotonic() + 5
    while run.names.failures < 1 and time.monotonic() < deadline:
        time.sleep(0.02)
    verdict = run.names.decide({"address": "93.184.216.35", "port": 443, "name": NAME, "protocol": "tls"})
    assert verdict["pass"] is False and "1 certificates did not prove their name" in verdict["why"]


def test_a_host_header_other_than_the_name_is_refused_no_domain_fronting(tmp_path, pki):
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]))
    answer = https(run.port, pki["ca"], get(host=OTHER))
    assert answer.startswith(b"HTTP/1.1 403") and b"must name cdn.example.com" in answer
    record = run.record("denied")
    assert record["rule"] == "(by-name)" and record["host_header"] == OTHER and record["by_name"]["name"] == NAME


def test_a_name_nobody_released_does_not_pass(tmp_path, pki):
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), hosts=f"{PINNED} elsewhere.example.com\n")
    with pytest.raises((ssl.SSLError, OSError)):
        https(run.port, pki["ca"], get())
    record = run.record("denied")
    assert record["reason"] == "not allowed by the network options"
    # (not in the allow file's names: the supervisor is not even asked - as before the rule)
    assert "by_name_refused" not in record and NAME not in run.allow()["names"]["pinned"]
    assert not run.allow().get("by_name") and not any(PUBLIC in rules for rules in run.rules)


def test_a_name_below_a_wildcard_of_the_run_passes(tmp_path, pki):
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), hosts="", wildcards={"example.com"},
              resolve=lambda name: [PUBLIC])
    assert https(run.port, pki["ca"], get()).startswith(b"HTTP/1.1 200")
    assert run.record("http")["by_name"]["released"] == "*.example.com"


def test_an_untrusted_certificate_under_a_wildcard_is_logged_and_shown_as_the_server_shows_it(tmp_path, pki):
    """A target reached by its name under a wildcard of the run whose certificate nothing trusts (a lab's self-signed
    one): the domain the human allowed wins (the user's decision 2026-12-24) - no question, the failed proof is logged
    with what lifts it, and the program is shown a certificate nothing trusts, as by any allowed host whose certificate
    does not verify: it fails as it would on the server itself (ARTEX review r2, finding 9: never a bare end)."""
    rt.create_ca(tmp_path / "lab-run", tmp_path / "lab-ca", bundles=())
    lab = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    lab.load_cert_chain(str(rt.server_certificate(tmp_path / "lab-run", NAME)), str(tmp_path / "lab-run" / "leaf.key"))
    asked = []
    run = Run(tmp_path, pki, serve(lab), hosts="", wildcards={"example.com"}, resolve=lambda name: [PUBLIC],
              asker=lambda kind, details: asked.append((kind, details)) or {"decision": "deny", "scope": "once"})
    with pytest.raises(ssl.SSLCertVerificationError):
        https(run.port, pki["ca"], get())
    record = run.record("tls-upstream-failed")
    assert record["by_name"]["name"] == NAME and record["by_name"]["checked"] == "domain"
    assert record["failure"] == "certificate" and record["mirrored"] is True
    assert f"--upstream-ca {NAME}=FILE" in record["hint"] and f"untrusted-certs@{NAME}=allow" in record["hint"]
    assert not [r for r in run.records(lambda r: False, wait=0.3) if r.get("event") == "http"]
    assert asked == []


@pytest.mark.parametrize("address", [PRIVATE, "127.0.0.9", "169.254.169.254", "100.64.0.1", "fd00::1", "fe80::1",
                                     "64:ff9b::a00:1"])
def test_a_public_name_never_opens_a_private_address(tmp_path, pki, address):
    """Rebinding: the agent's own DNS (or none) points a released name into the LAN, at this host, at a cloud's
    metadata service, through NAT64: never opened by name (unless you released that address)."""
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), destination=(address, 443))
    with pytest.raises((ssl.SSLError, OSError)):
        https(run.port, pki["ca"], get())
    record = run.record("denied")
    assert "is not a public address" in record["by_name_refused"]["why"]
    assert not run.allow().get("by_name")


def test_the_setting_ask_asks_about_every_address(tmp_path, pki):
    asked = []
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), setting="ask",
              asker=lambda kind, details: asked.append(details) or {"decision": "deny", "scope": "once",
                                                                    "reason": "answered"})
    with pytest.raises((ssl.SSLError, OSError)):
        https(run.port, pki["ca"], get())
    assert asked and asked[0]["host"] == NAME and asked[0]["address"] == PUBLIC
    assert "by_name" not in run.record("denied") and not run.allow().get("by_name")


def test_the_kill_switch_holds_whatever_the_name(tmp_path, pki):
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), cut="all")
    with pytest.raises((ssl.SSLError, OSError)):
        https(run.port, pki["ca"], get())
    assert "kill switch" in run.record("denied")["reason"]
    # The supervisor refuses it too, whatever the proxy asks.
    verdict = run.names.decide({"address": PUBLIC, "port": 443, "name": NAME, "protocol": "tls"})
    assert verdict["pass"] is False and "kill switch" in verdict["why"] and not run.network.by_name


@pytest.mark.parametrize("mode", ["lax", "low", "medium", "high", "paranoid"])
def test_each_mode_takes_the_certificate(tmp_path, pki, mode):
    """A name the human (or the mode's own network) released stays theirs in every mode; by name opens nothing wider
    than that name."""
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), mode={"name": mode})
    assert https(run.port, pki["ca"], get()).startswith(b"HTTP/1.1 200")
    assert run.record("http")["by_name"]["proof"] == "certificate"


# --- unopened TLS and plain HTTP: the host's resolver proves the name -----------------------------------------------

def test_no_inspect_passes_by_the_hosts_resolver(tmp_path, pki):
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), no_inspect=[NAME], resolve=lambda name: [PUBLIC])
    answer = https(run.port, pki["upstream_ca"], get())  # unopened: the agent sees the server's own certificate
    assert answer.startswith(b"HTTP/1.1 200")
    record = run.record("tls-passthrough")
    assert record["by_name"] == {"name": NAME, "proof": "resolver", "released": "pinned", "checked": "resolver"}
    assert run.lookups == [NAME]


def test_no_inspect_is_refused_when_the_hosts_resolver_gives_the_name_other_addresses(tmp_path, pki):
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), no_inspect=[NAME], resolve=lambda name: ["93.184.216.99"])
    with pytest.raises((ssl.SSLError, OSError)):
        https(run.port, pki["upstream_ca"], get())
    assert "does not give cdn.example.com the address" in run.record("denied")["by_name_refused"]["why"]


def test_no_inspect_without_the_hosts_resolver_is_asked_as_before(tmp_path, pki):
    """--ask off: no launcher watches the run's approvals, so nothing proves an unopened connection's name."""
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), no_inspect=[NAME])
    with pytest.raises((ssl.SSLError, OSError)):
        https(run.port, pki["upstream_ca"], get())
    assert "could not be asked" in run.record("denied")["by_name_refused"]["why"]


def test_paranoid_takes_no_resolver_proof(tmp_path, pki):
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), no_inspect=[NAME], resolve=lambda name: [PUBLIC],
              mode={"name": "paranoid"})
    with pytest.raises((ssl.SSLError, OSError)):
        https(run.port, pki["upstream_ca"], get())
    assert "certificate as proof only" in run.record("denied")["by_name_refused"]["why"] and run.lookups == []


def test_plain_http_on_the_names_port_passes_by_the_hosts_resolver_and_keeps_to_its_host(tmp_path, pki):
    run = Run(tmp_path, pki, serve(), resolve=lambda name: [PUBLIC])
    answer = plain(run.port, get())
    assert answer.startswith(b"HTTP/1.1 200")
    assert run.record("http")["by_name"]["proof"] == "resolver"
    # The second request of a connection names another host: refused (the first one proved NAME only).
    answer = plain(run.port, b"GET /a HTTP/1.1\r\nHost: cdn.example.com\r\n\r\nGET /b HTTP/1.1\r\nHost: "
                             b"other.example.com\r\nConnection: close\r\n\r\n")
    assert b"HTTP/1.1 200" in answer and b"HTTP/1.1 403" in answer


def test_plain_http_on_a_port_the_name_is_not_released_for_is_asked_as_before(tmp_path, pki):
    run = Run(tmp_path, pki, serve(), destination=(PUBLIC, 80), resolve=lambda name: [PUBLIC])
    plain(run.port, get())
    # (the name is released for 443 only: the supervisor is not asked - the record says why, from the allow file)
    record = run.record("denied")
    assert "released for port 443 only" in record["by_name_refused"]["why"] and run.lookups == []


def test_an_unnamed_connection_never_passes_by_name(tmp_path, pki):
    run = Run(tmp_path, pki, serve(), resolve=lambda name: [PUBLIC])
    plain(run.port, b"\x00\x01binary\r\n\r\n")
    record = run.record("denied")
    assert "by_name" not in record and "by_name_refused" not in record and run.lookups == []


# --- the supervisor's side ---------------------------------------------------------------------------------------------

def test_the_targets_opened_by_name_are_bounded_and_go_with_a_stricter_mode(tmp_path, monkeypatch):
    rules = []
    network = rt.RuntimeNetwork({}, tmp_path / "allow.json", rules.append)
    monkeypatch.setattr(rt, "BY_NAME_TARGETS", 2)
    assert network.allow_by_name("93.184.216.10", 443, NAME) is True
    assert network.allow_by_name("93.184.216.10", 443, NAME) is False  # (open for it already)
    assert network.allow_by_name("93.184.216.10", 443, OTHER) is True  # (the same address, a second name)
    assert network.allow_by_name("93.184.216.11", 443, NAME) is True
    with pytest.raises(ValueError, match="2 addresses were opened by name"):
        network.allow_by_name("93.184.216.12", 443, NAME)
    assert network.drop_by_name("93.184.216.10", 443, OTHER) and network.by_name[("93.184.216.10", 443)] == {NAME}
    network.start_base = {"all": False, "nets": [], "https": [], "tcp": [], "dns": [], "loopback": [], "passes": [],
                          "log": False}
    network.set_base(None, reset=True)  # a stricter mode takes back what was opened during the run
    assert network.by_name == {} and "by_name" not in json.loads((tmp_path / "allow.json").read_text())


def test_the_administrators_networks_hold_for_what_passes_by_name(tmp_path):
    network = rt.RuntimeNetwork({"https": [f"{PINNED}/32"]}, None, lambda script: None, within=["198.51.100.0/24"])
    names = rt.NameRelease(network, hosts_file=tmp_path / "hosts")
    (tmp_path / "hosts").write_text(f"{PINNED} {NAME}\n")
    verdict = names.decide({"address": PUBLIC, "port": 443, "name": NAME, "protocol": "tls"})
    assert verdict["pass"] is False and "outside the networks" in verdict["why"]


def test_a_name_whose_addresses_a_stricter_mode_closed_is_released_no_more(tmp_path):
    """`sandbox-ai mode` narrowed what the start opened (low -> high: the development hosts closed): the names stay in
    /etc/hosts, but nothing passes by them; a wildcard's names neither."""
    (tmp_path / "hosts").write_text(f"{PINNED} {NAME}\n")
    network = rt.RuntimeNetwork({"https": [f"{PINNED}/32"]}, None, lambda script: None)
    network.start_base = {"all": False, "nets": [], "https": [f"{PINNED}/32"], "tcp": [], "dns": [], "loopback": [],
                          "passes": [], "log": False}
    names = rt.NameRelease(network, hosts_file=tmp_path / "hosts", wildcards=lambda: {"example.org"})
    details = {"address": PUBLIC, "port": 443, "name": NAME, "protocol": "tls"}
    assert names.decide(details)["pass"] is True
    assert network.by_name == {(PUBLIC, 443): {NAME}}
    network.set_base({"all": False, "nets": [], "https": [], "tcp": [], "dns": [], "loopback": []})
    assert network.by_name == {}, "what passed by the name is closed with its addresses"
    assert names.decide(details) == {"pass": False, "why": f"{NAME} is not released for this run"}
    assert names.released("a.example.org") is None


def test_a_name_with_a_canary_token_never_passes(tmp_path):
    (tmp_path / "hosts").write_text(f"{PINNED} {NAME}\n")
    names = rt.NameRelease(rt.RuntimeNetwork({}, None, lambda script: None), hosts_file=tmp_path / "hosts",
                           canary=lambda name: name == NAME)
    assert "canary token" in names.decide({"address": PUBLIC, "port": 443, "name": NAME, "protocol": "tls"})["why"]


def test_names_released_during_the_run_count_and_a_revoked_one_no_more(tmp_path):
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n")
    names = rt.NameRelease(rt.RuntimeNetwork({}, None, lambda script: None), hosts_file=hosts)
    details = {"address": PUBLIC, "port": 443, "name": NAME, "protocol": "tls"}
    assert names.decide(details)["pass"] is False
    hosts.write_text(f"127.0.0.1 localhost\n{PINNED} {NAME}\n")  # sandbox-ai net allow --allow-host NAME: pinned
    assert names.decide(details)["pass"] is False, "its addresses not opened (yet): not released"
    names.network.change({"op": "allow", "https": [PINNED]})  # ... and its addresses opened
    assert names.decide(details)["pass"] is True
    assert names.network.by_name == {(PUBLIC, 443): {NAME}}
    names.network.change({"op": "revoke", "https": [PINNED]})  # sandbox-ai net revoke --allow-host NAME ...
    assert names.network.by_name == {}, "... closes what passed by it"
    hosts.write_text("127.0.0.1 localhost\n")  # ... and unpins it: new connections are asked
    assert names.decide(details) == {"pass": False, "why": f"{NAME} is not released for this run"}


def test_host_lookups_go_through_the_approvals_directory_and_are_kept(tmp_path):
    directory = tmp_path / "approvals"
    directory.mkdir()
    lookups = rt.HostLookups(directory, wait=3, poll=0.01)
    answered = []

    def host():  # the launcher's watch (approvals.answer_lookup), simplified
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and not answered:
            for path in directory.glob("*.lookup"):
                request = json.loads(path.read_text())
                temporary = path.with_suffix(".resolving")  # whole or not at all, as approvals.answer_lookup
                temporary.write_text(json.dumps({"name": request["name"], "addresses": [PUBLIC, "not one"]}))
                os.replace(temporary, path.with_suffix(".resolved"))
                answered.append(request)
            time.sleep(0.01)
    thread = threading.Thread(target=host)
    thread.start()
    assert lookups(NAME) == [PUBLIC]
    thread.join()
    assert answered[0]["name"] == NAME and list(directory.iterdir()) == []  # nothing is left behind
    assert lookups(NAME) == [PUBLIC] and len(answered) == 1  # kept: not asked again
    assert rt.HostLookups(directory, wait=0.2, poll=0.01)("nobody.example") is None  # no answer: no proof


# --- Review 24h (docs/reviews/release-2026-11-28/review-1-network.md) -------------------------------------------------

def test_a_pending_name_passes_by_name_where_the_hosts_resolver_gives_it_the_address(tmp_path, pki):
    """Review 24h (2): a name released at the start that did not resolve then (config.json "pending_hosts", 0.2.36)
    counts as released (NameRelease.released: "pending") and is to prove each address on its connection - through
    the real proxy, which asks the supervisor only about the names of its allow file."""
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n")  # (not pinned: it did not resolve at the start)
    network = rt.RuntimeNetwork({"https": []}, tmp_path / "allow.json", lambda script: None)
    names = rt.NameRelease(network, hosts_file=hosts, resolve=lambda name: [PUBLIC], pending={NAME})
    run = Run(tmp_path, pki, serve(pki["servers"][NAME]), names=names)
    answer = https(run.port, pki["ca"], get())
    assert answer.startswith(b"HTTP/1.1 200"), run.records(lambda r: r.get("event") == "denied")
    assert run.record("http")["by_name"] == {"name": NAME, "proof": "certificate", "released": "pending",
                                             "checked": "resolver"}
    # another name, not released, is still not asked about by name
    assert rt.ProxyServer.released_claim(run.server, OTHER, PUBLIC, 443) is None


def test_a_name_revoked_while_another_keeps_its_address_closes_what_passed_by_it(tmp_path):
    """Review 24h (3): `net revoke --allow-host NAME` keeps an address another name released during the run still
    needs (a CDN serves both); the supervisor's revoke comes before the launcher unpins NAME. What passed by NAME must
    still be closed once NAME is unpinned (the watch of /etc/hosts), not only at the next revoke."""
    hosts = tmp_path / "hosts"
    hosts.write_text(f"127.0.0.1 localhost\n{PINNED} {NAME}\n{PINNED} {OTHER}\n")
    network = rt.RuntimeNetwork({}, tmp_path / "allow.json", lambda script: None)
    names = rt.NameRelease(network, hosts_file=hosts)
    network.change({"op": "allow", "https": [PINNED]})  # both names allowed during the run: one address
    assert names.decide({"address": PUBLIC, "port": 443, "name": NAME, "protocol": "tls"})["pass"] is True
    assert network.by_name == {(PUBLIC, 443): {NAME}}
    network.change({"op": "revoke", "https": []})  # net revoke --allow-host NAME: PINNED kept for OTHER
    hosts.write_text(f"127.0.0.1 localhost\n{PINNED} {OTHER}\n")  # ... then NAME unpinned (net.update_hosts)
    stop = threading.Event()
    watch = threading.Thread(target=names.watch, args=(stop,), kwargs={"every": 0.01}, daemon=True)
    watch.start()
    try:
        deadline = time.monotonic() + 3
        while network.by_name and time.monotonic() < deadline:
            time.sleep(0.02)
    finally:
        stop.set()
        watch.join(2)
    assert network.by_name == {}, "what passed by the revoked name is closed with it"
    assert "by_name" not in json.loads((tmp_path / "allow.json").read_text())
