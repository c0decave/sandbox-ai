"""The DNS blocklists in a run: the real connection proxy (real TLS on both sides, the real log) refuses a listed name
at the TLS server name, the Host of plain HTTP and a listed address - and a name below a listed one - passes an
unlisted name and the human's exception, and asks nobody; the DNS stub answers no address for a listed name, whatever
else would have answered it. A hit shows as the safeguard "dns-list" and in `dns-lists hits`."""
import http.server
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import struct
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
rt = tp.rt


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dl = load("sandbox_dns_lists_proxy", "dns_lists.py")
safeguards = load("sandbox_safeguards_dns_lists", "safeguards.py")
needs_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
HOSTS = ("ads.tracker.test", "exempt.tracker.test", "fine.example.test", "www.other.test")


def write_list(directory, ident, names, kind="domains"):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{ident}.list").write_bytes(dl.list_bytes(names, kind))


def settings(directory, allow=(), asker="agent", extra=()):
    return {"directory": str(directory), "allow": list(allow), "asker": asker,
            "lists": [{"id": "fake-ads", "name": "Fake ads", "category": "ads-tracking", "kind": "domains",
                       "file": "fake-ads.list"}, *extra]}


class Upstream(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    reached = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        Upstream.reached.append((self.headers.get("Host"), self.path))
        body = b"hello"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def world(tmp_path):
    session, upstream = tmp_path / "session-run", tmp_path / "upstream-run"
    rt.create_ca(session, tmp_path / "session-ca", bundles=())
    rt.create_ca(upstream, tmp_path / "upstream-ca", bundles=())
    contexts = {}
    for host in HOSTS:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(rt.server_certificate(upstream, host)), str(upstream / "leaf.key"))
        contexts[host] = context
    front = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    front.load_cert_chain(str(rt.server_certificate(upstream, HOSTS[0])), str(upstream / "leaf.key"))

    def choose(sock, name, _context):
        if name in contexts:
            sock.context = contexts[name]
    front.sni_callback = choose
    pki = {"run": session, "ca": tmp_path / "session-ca" / "ca.pem", "server": front,
           "upstream": ssl.create_default_context(cafile=str(upstream / "ca.pem"))}
    Upstream.reached = []
    server = tp.serve(Upstream, front)
    plain = tp.serve(Upstream)
    made = []

    class World:
        directory = tmp_path / "lists"

        def start(self, names=("tracker.test",), allow=(), asker="agent", plain_server=False, addresses=None):
            write_list(self.directory, "fake-ads", names)
            extra = []
            if addresses:
                write_list(self.directory, "fake-ips", addresses, "ip")
                extra = [{"id": "fake-ips", "name": "Fake IPs", "category": "dns-bypass", "kind": "ip",
                          "file": "fake-ips.list"}]
            port = (plain if plain_server else server).server_address[1]
            proxy = tp.Proxy(tmp_path, pki, port, {"dns_lists": settings(self.directory, allow, asker, extra)})
            made.append(proxy)
            self.proxy, self.pki = proxy, pki
            return self

        def tls(self, name, path="/"):
            request = f"GET {path} HTTP/1.1\r\nHost: {name}\r\nConnection: close\r\n\r\n".encode()
            return tp.https_request(self.proxy.port, pki["ca"], request, name=name)

        def refused_tls(self, name):
            """True when the TLS connection for NAME is closed on the client before a handshake."""
            context = ssl.create_default_context(cafile=str(pki["ca"]))
            with socket.create_connection(("127.0.0.1", self.proxy.port)) as raw:
                raw.settimeout(5)
                try:
                    with context.wrap_socket(raw, server_hostname=name):
                        return False
                except (ssl.SSLError, ConnectionError, OSError):
                    return True

        def plain_get(self, host):
            with socket.create_connection(("127.0.0.1", self.proxy.port)) as client:
                client.settimeout(5)
                client.sendall(f"GET / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
                data = b""
                try:
                    while True:
                        chunk = client.recv(65536)
                        if not chunk:
                            break
                        data += chunk
                except ConnectionError:
                    pass
                return data

        def records(self, until):
            return [r for r in self.proxy.records(until=until) if until(r)]
    yield World()
    for proxy in made:
        proxy.close()


@needs_openssl
def test_a_listed_name_and_the_names_below_it_are_refused_at_the_tls_server_name(world):
    world.start()
    assert world.refused_tls("ads.tracker.test")
    assert Upstream.reached == []  # (the server was never reached)
    record = world.records(lambda r: r.get("event") == "denied")[0]
    assert record["reason"] == "on the DNS blocklist Fake ads (ads-tracking)"
    assert record["ruleset"] == "dns-blocklist"
    hit = record["dns_list"]
    assert (hit["list"], hit["category"], hit["host"], hit["matched"], hit["asker"], hit["via"], hit["hits"]) == \
        ("fake-ads", "ads-tracking", "ads.tracker.test", "tracker.test", "agent", "sni", 1)
    assert world.refused_tls("ads.tracker.test")
    hits = [r["dns_list"]["hits"] for r in world.records(lambda r: len([x for x in world.proxy.records()]) >= 2)
            if r.get("event") == "denied"]
    assert hits == [1, 2]


@needs_openssl
def test_an_unlisted_name_passes_and_so_does_a_neighbour_with_the_same_ending(world):
    world.start(names=("tracker.test",))
    assert world.tls("fine.example.test").startswith(b"HTTP/1.1 200")
    assert world.tls("www.other.test").startswith(b"HTTP/1.1 200")
    assert [host for host, _ in Upstream.reached] == ["fine.example.test", "www.other.test"]
    assert not [r for r in world.proxy.records() if "dns_list" in r]


@needs_openssl
def test_the_humans_exception_passes_a_listed_name_and_nothing_else(world):
    world.start(allow=["exempt.tracker.test"])
    assert world.tls("exempt.tracker.test").startswith(b"HTTP/1.1 200")
    assert world.refused_tls("ads.tracker.test")  # (a sibling stays refused)


@needs_openssl
def test_a_host_header_naming_a_listed_host_is_refused_also_behind_another_name_or_in_plain_http(world):
    world.start()
    # behind TLS: the handshake names a fine host, the request names a listed one (domain fronting)
    fronted = tp.https_request(world.proxy.port, world.pki["ca"],
                               b"GET / HTTP/1.1\r\nHost: ads.tracker.test\r\nConnection: close\r\n\r\n",
                               name="fine.example.test")
    assert fronted.startswith(b"HTTP/1.1 403") and b"on the DNS blocklist Fake ads (ads-tracking)" in fronted
    assert Upstream.reached == []
    record = world.records(lambda r: "dns_list" in r)[0]
    assert record["dns_list"]["via"] == "host" and record["dns_list"]["host"] == "ads.tracker.test"


def test_plain_http_to_a_listed_host_is_refused_and_an_unlisted_one_passes(world):
    world.start(plain_server=True)
    refused = world.plain_get("ADS.tracker.test:80")
    assert refused.startswith(b"HTTP/1.1 403") and b"on the DNS blocklist" in refused
    assert Upstream.reached == []
    assert world.plain_get("fine.example.test").startswith(b"HTTP/1.1 200")


def test_a_listed_address_is_refused_before_anything_is_asked(world):
    asked = []
    world.start(addresses=["127.0.0.1"], plain_server=True)
    world.proxy.server.asker = lambda kind, details: asked.append((kind, details)) or {"decision": "allow"}
    assert world.plain_get("fine.example.test") == b""  # (reset)
    record = world.records(lambda r: r.get("event") == "denied")[0]
    assert record["dns_list"]["via"] == "address" and record["dns_list"]["list"] == "fake-ips"
    assert record["reason"] == "on the DNS blocklist Fake IPs (dns-bypass)" and asked == []


def test_a_listed_name_is_refused_without_a_question_even_where_a_rule_would_have_asked(world):
    asked = []
    world.start(plain_server=False)
    world.proxy.server.config["allow"] = {}  # (an address nobody opened: a question would be asked)
    world.proxy.server.asker = lambda kind, details: asked.append((kind, details)) or {"decision": "allow"}
    assert world.refused_tls("ads.tracker.test")
    assert asked == []
    record = world.records(lambda r: r.get("event") == "denied")[0]
    assert record["dns_list"]["host"] == "ads.tracker.test" and "approval" not in record


def test_the_asker_of_an_mcp_server_start_is_in_the_record(world):
    world.start(asker="MCP server web")
    assert world.refused_tls("ads.tracker.test")
    assert world.records(lambda r: "dns_list" in r)[0]["dns_list"]["asker"] == "MCP server web"


def test_a_start_without_lists_changes_nothing(tmp_path):
    guard = rt.DnsBlocklists({})
    assert not guard and guard.find("ads.tracker.test") is None and guard.find_address("127.0.0.1") is None
    guard = rt.DnsBlocklists({"lists": [{"id": "x", "file": "../escape.list"}, {"id": "y", "file": "missing.list"}]},
                             tmp_path)
    assert not guard  # (a file name that is none, a file that is not there: nothing is searched)


# --- the DNS stub -------------------------------------------------------------------------------------------------

def written(path, count, wait=3.0):
    """The records of PATH once it holds COUNT of them (the stub writes after it has answered)."""
    deadline = time.monotonic() + wait
    while True:
        lines = path.read_text().splitlines() if path.exists() else []
        if len(lines) >= count or time.monotonic() > deadline:
            return [json.loads(line) for line in lines]
        time.sleep(0.05)


def query(name, ident=0x1234):
    labels = b"".join(bytes([len(part)]) + part.encode() for part in name.split("."))
    return struct.pack("!HHHHHH", ident, 0x0100, 1, 0, 0, 0) + labels + b"\0" + struct.pack("!HH", 1, 1)


class Stub:
    """rt.dns_logger on a free loopback port, with pinned names and a recording broker."""

    def __init__(self, tmp_path, monkeypatch, blocklists, pinned=("ads.tracker.test", "fine.example.test"),
                 pins=None):
        monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(("127.0.0.1", 0))
        self.port = probe.getsockname()[1]
        probe.close()
        self.stop, self.asked, self.tmp = threading.Event(), [], tmp_path
        stub = self

        class Broker:
            def ask(self, kind, details, wait=True):
                stub.asked.append((kind, details))
                return {"decision": "allow", "addresses": ["192.0.2.1"]}
        held = {"fine.example.test": ["192.0.2.9"], "ads.tracker.test": ["192.0.2.8"]} if pins is None else pins
        self.thread = threading.Thread(target=rt.dns_logger, args=(set(pinned), self.port, self.stop, Broker(), (),
                                                                  None, None, None, 53,
                                                                  lambda: {"wild.test"}, lambda: held,
                                                                  lambda: frozenset(), blocklists), daemon=True)
        self.thread.start()
        time.sleep(0.2)

    def ask(self, name):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.settimeout(3)
            client.sendto(query(name), ("127.0.0.1", self.port))
            data, _ = client.recvfrom(4096)
        flags, _, answers = struct.unpack("!HHH", data[2:8])
        return flags & 0xF, answers

    def close(self):
        self.stop.set()
        self.thread.join(3)


def test_the_dns_stub_answers_no_address_for_a_listed_name_even_when_it_is_pinned(tmp_path, monkeypatch):
    write_list(tmp_path / "lists", "fake-ads", ["tracker.test", "wild.test"])
    guard = rt.DnsBlocklists(settings(tmp_path / "lists", allow=["exempt.tracker.test"], asker="agent"))
    stub = Stub(tmp_path, monkeypatch, guard)
    try:
        assert stub.ask("ads.tracker.test") == (3, 0)  # NXDOMAIN, though /etc/hosts pins it
        assert stub.ask("fine.example.test") == (0, 1)  # an unlisted pinned name: its address
        assert stub.ask("deep.sub.wild.test") == (3, 0) and stub.asked == []  # (below a wildcard: never asked about)
        records = written(tmp_path / "egress-denied.jsonl", 2)
        assert [r["host"] for r in records] == ["ads.tracker.test", "deep.sub.wild.test"]
        assert records[0]["reason"] == "on the DNS blocklist Fake ads (ads-tracking)"
        assert records[0]["dns_list"] == {**records[0]["dns_list"], "list": "fake-ads", "via": "dns", "hits": 1,
                                          "asker": "agent", "matched": "tracker.test"}
    finally:
        stub.close()


def test_a_name_asked_again_and_again_is_written_at_its_first_tenth_and_hundredth_time(tmp_path, monkeypatch):
    write_list(tmp_path / "lists", "fake-ads", ["tracker.test"])
    stub = Stub(tmp_path, monkeypatch, rt.DnsBlocklists(settings(tmp_path / "lists")))
    try:
        for _ in range(25):
            stub.ask("ads.tracker.test")
        records = [r["dns_list"]["hits"] for r in written(tmp_path / "egress-denied.jsonl", 2)]
        assert records == [1, 10]
    finally:
        stub.close()


def test_the_human_exception_is_answered_by_the_stub_as_without_lists(tmp_path, monkeypatch):
    write_list(tmp_path / "lists", "fake-ads", ["tracker.test"])
    guard = rt.DnsBlocklists(settings(tmp_path / "lists", allow=["ads.tracker.test"]))
    stub = Stub(tmp_path, monkeypatch, guard)
    try:
        assert stub.ask("ads.tracker.test") == (0, 1)
        assert stub.ask("other.tracker.test") == (3, 0)
    finally:
        stub.close()


# --- the safeguard, the muting and the hits ---------------------------------------------------------------------

def connection_entry(host, hits, run="r1", via="sni", asker="agent"):
    return {"time": "2026-11-30T10:00:00Z", "event": "denied", "connection": 1, "destination": "192.0.2.1:443",
            "host": host, "reason": "on the DNS blocklist Fake ads (ads-tracking)", "ruleset": "dns-blocklist",
            "process": {"comm": "curl", "pid": 7},
            "dns_list": {"list": "fake-ads", "list_name": "Fake ads", "category": "ads-tracking", "host": host,
                         "matched": "tracker.test", "asker": asker, "via": via, "hits": hits}}


def test_a_refusal_is_the_safeguard_dns_list_with_the_fix_and_the_process():
    entry = safeguards.from_connection(connection_entry("ads.tracker.test", 1), "r1", safeguards.Redactor())
    assert entry["kind"] == "dns-list" and entry["level"] == "warning" and entry["target"] == "Fake ads"
    assert entry["what"] == "ads.tracker.test (agent asked)"
    assert "on the DNS blocklist Fake ads (ads-tracking): its TLS connection was refused" in entry["why"]
    assert "sandbox-ai dns-lists allow ads.tracker.test" in entry["fix"] and "--no-dns-lists" in entry["fix"]
    assert entry["process"].startswith("curl") and entry["details"]["list"] == "fake-ads"
    assert not entry["stays"]
    stub = {"time": "2026-11-30T10:00:00Z", "host": "ads.tracker.test", "reason": "x",
            "dns_list": connection_entry("ads.tracker.test", 10, via="dns")["dns_list"]}
    assert safeguards.from_egress(stub, "r1", safeguards.Redactor())["why"].endswith("its lookup was refused, 10 times so far")


def test_the_watch_tells_a_name_asked_in_a_loop_at_1_10_100_and_once_more_at_the_end(tmp_path):
    told = []
    watch = safeguards.Watch("r1", log_dir=tmp_path, connection_log="connections.jsonl", notify=told.append,
                             muted_kinds=lambda: set(), interval=3600)
    log = tmp_path / "connections.jsonl"
    with open(log, "w") as stream:
        for hits in range(1, 124):
            stream.write(json.dumps(connection_entry("ads.tracker.test", hits)) + "\n")
        stream.write(json.dumps(connection_entry("x.tracker.test", 1, asker="MCP server web")) + "\n")
    watch.poll()
    records = safeguards.read(tmp_path / safeguards.FILE)
    assert [r["details"]["hits"] for r in records if r["details"]["host"] == "ads.tracker.test"] == [1, 10, 100]
    lines = watch.stop()
    records = safeguards.read(tmp_path / safeguards.FILE)
    assert [r["details"]["hits"] for r in records if r["details"]["host"] == "ads.tracker.test"] == [1, 10, 100, 123]
    assert lines[0] == ("DNS blocklists: 124 refused (2 names; Fake ads): sandbox-ai dns-lists hits r1")
    rows = dl.hits_from(records)
    assert [(r["host"], r["count"], r["asker"]) for r in rows] == [("ads.tracker.test", 123, "agent"),
                                                                   ("x.tracker.test", 1, "MCP server web")]


def test_a_muted_list_is_recorded_and_never_announced(tmp_path, monkeypatch):
    told = []
    watch = safeguards.Watch("r1", log_dir=tmp_path, connection_log="connections.jsonl", notify=told.append,
                             muted_kinds=lambda: set(), interval=3600)
    monkeypatch.setattr(safeguards.Watch, "muted_lists", staticmethod(lambda: {"fake-ads"}))
    watch.notifier.muted_lists = watch.muted_lists
    (tmp_path / "connections.jsonl").write_text(json.dumps(connection_entry("ads.tracker.test", 1)) + "\n")
    watch.poll(final=True)
    assert told == [] and len(safeguards.read(tmp_path / safeguards.FILE)) == 1


def test_hits_of_a_run_are_found_by_its_id_and_shown(tmp_path, monkeypatch, capsys):
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    with open(log_dir / "connections.jsonl", "w") as stream:
        stream.write(json.dumps(connection_entry("ads.tracker.test", 1, run="run-1")) + "\n")
    watch = safeguards.Watch("run-1", log_dir=log_dir, connection_log="connections.jsonl", interval=3600)
    watch.poll(final=True)
    rows = dl.run_hits(files=[log_dir / safeguards.FILE])
    assert rows[0]["host"] == "ads.tracker.test" and rows[0]["count"] == 1
    monkeypatch.setattr(dl, "run_hits", lambda run=None, files=None: rows)
    out = []
    assert dl.main(["hits", "run-1"], out.append) == 0
    assert "ads.tracker.test" in "\n".join(out) and "Fake ads" in "\n".join(out)
    out.clear()
    assert dl.main(["hits", "run-1", "--json"], out.append) == 0
    assert json.loads(out[0])["summary"]["total"] == 1


def test_hits_of_a_run_nobody_knows_are_said_and_a_run_of_the_default_log_directory_is_found(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(safeguards, "running", lambda: {})
    with pytest.raises(ValueError, match="no records of a run"):
        dl.run_hits("no-such-run")
    assert dl.main(["hits", "no-such-run"], print) == 2
    assert "no records of a run" in capsys.readouterr().err
    log_dir = safeguards.logs_root() / "proj-abc"
    log_dir.mkdir(parents=True)
    watch = safeguards.Watch("claude-7", log_dir=log_dir, connection_log="connections.jsonl", interval=3600)
    (log_dir / "connections.jsonl").write_text(json.dumps(connection_entry("ads.tracker.test", 1, run="claude-7")) + "\n")
    watch.poll(final=True)
    rows = dl.run_hits("claude-7")
    assert [(row["host"], row["count"], row["run"]) for row in rows] == [("ads.tracker.test", 1, "claude-7")]
