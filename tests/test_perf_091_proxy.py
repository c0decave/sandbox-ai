"""Performance and RAM round before 0.2.91, area proxy: what runs per running session for the network - the connection
proxy (its dial first, its log), the supervisor's attribution of a connection to its process and its SYN gate's watch.
Each guard counts (table reads, lines parsed, descriptors read, entries kept), never a time."""
import os
import ssl

import pytest

import test_proxy as tp
from test_attribution import fake_process, fake_socket
from test_proxy import pki, stop_what_tests_left  # noqa: F401  (fixtures)

rt = tp.rt
DEFAULT_ALLOW = {"all": False, "nets": [], "https": ["192.0.2.10/32", "2001:db8::/48"], "tcp": [], "loopback": [],
                 "hidden": ["169.254.1.2"]}  # (a start's allow-list without --allow, --allow-tcp: the model's HTTPS)


class Server:
    def __init__(self, allow):
        self.allowed, self.records = allow, []

    def allow(self):
        return self.allowed

    def log(self, record):
        self.records.append(record)


# --- dial first: no look at the socket tables while nothing is held for a dial ------------------------------------

def counting_probe(allow, proc):
    probe = rt.SynProbe(Server(allow), lambda kind, details: None, proc=proc)
    reads = []
    real = probe.waiting

    def waiting():
        reads.append(1)
        return real()
    probe.waiting = waiting
    return probe, reads


def test_dial_first_reads_the_socket_tables_once_while_the_allow_list_holds_nothing_for_a_dial(tmp_path):
    """Each look of dial first read /proc/net/tcp and tcp6 - five times a second, in every run, also where the firewall
    holds no SYN for a dial (a start's allow-list: the model provider's HTTPS, which goes to the proxy at once). The
    kernel walks its whole table of connections for each read, the run's TIME_WAIT sockets among them: 20-60 ms of CPU a
    second of an idle proxy, a third of its CPU while the agent connects. Now the first look reads them (that they can
    be read: "probe-off" otherwise) and the next ones only once the allow-list holds something a SYN waits for."""
    fake_socket(tmp_path, "tcp", ("10.0.2.100", 40000), ("203.0.113.9", 8080), 7001, state=2)
    probe, reads = counting_probe(dict(DEFAULT_ALLOW), tmp_path)
    for _ in range(50):
        assert probe.look() is True
    assert len(reads) == 1 and not probe.flight
    # What a dial is for comes into the allow-list (sandbox-ai net allow --allow-net, an answer "once", a name released):
    # every look reads the tables again, and dials what waits.
    for key, value in (("nets", ["203.0.113.0/24"]), ("tcp", [["203.0.113.9", 8080]]), ("all", True),
                       ("once", [["203.0.113.9", 8080]]), ("by_name", [["203.0.113.9", 8080, ["example.org"]]])):
        probe, reads = counting_probe({**DEFAULT_ALLOW, key: value}, tmp_path)
        for _ in range(5):
            probe.look()
        assert len(reads) == 5, key
        assert rt.SynProbe.may_want({**DEFAULT_ALLOW, key: value})
    assert not rt.SynProbe.may_want(DEFAULT_ALLOW) and not rt.SynProbe.may_want({})


def test_dial_first_still_says_at_its_first_look_that_it_cannot_read_the_tables(tmp_path):
    reports = []
    probe = rt.SynProbe(Server(dict(DEFAULT_ALLOW)), lambda kind, details: reports.append(kind), proc=tmp_path)
    assert probe.look() is False and reports == ["probe-off"]


# --- the supervisor's attribution: the lines and processes a lookup reads ------------------------------------------

def busy_proc(proc, lines=400, processes=40, fds=20):
    """A fake /proc of a busy sandbox: LINES TCP sockets (TIME_WAIT, ESTABLISHED, a few SYN_SENT) and UDP ones, and
    PROCESSES processes with FDS descriptors each, a socket among them."""
    for n in range(lines):
        state = 2 if n % 10 == 0 else (6, 1)[n % 2]
        fake_socket(proc, "tcp", ("10.0.2.100", 20000 + n), ("198.51.100.%d" % (n % 200 + 1), 443), 50000 + n,
                    state=state)
    for n in range(lines // 10):
        fake_socket(proc, "udp", ("10.0.2.100", 30000 + n), ("10.0.2.3", 53), 60000 + n, state=7)
    for pid in range(100, 100 + processes):
        fake_process(proc, pid, "node", ["node", "x.js"], sockets=[50000 + (pid - 100) * fds + k for k in range(fds)])


@pytest.fixture
def counted(monkeypatch):
    found = {"endpoint": 0, "readlink": 0}
    endpoint, readlink = rt.Attribution.endpoint, os.readlink

    def counting_endpoint(text):
        found["endpoint"] += 1
        return endpoint(text)

    def counting_readlink(path, *args, **kwargs):
        found["readlink"] += 1
        return readlink(path, *args, **kwargs)
    monkeypatch.setattr(rt.Attribution, "endpoint", staticmethod(counting_endpoint))
    monkeypatch.setattr(rt.os, "readlink", counting_readlink)
    return found


def test_a_lookup_parses_only_the_lines_of_its_port_and_reads_up_to_its_holder(tmp_path, counted):
    """The proxy asks the supervisor which process is behind each connection, the DNS stub for each query. A lookup
    parsed every line of /proc/net/tcp, tcp6, udp and udp6 (twice where the process was not found), and a new socket -
    every new connection's - had the descriptors of every process of the sandbox read: 16 ms of the supervisor's CPU for
    one connection of a sandbox with 700 sockets and 110 processes. Now only the tables of its protocol are read, only
    the lines that hold its port parsed, and the processes read up to the first that holds the socket - the one a whole
    scan names."""
    # (800 TCP lines: every process' 20 descriptors are sockets of the table, whichever process a scan of this
    # machine's folder lists first - 400 held only the first 20 processes' and the order of os.scandir is the file
    # system's: on a CI runner its first was one without a TCP socket, CI #256)
    busy_proc(tmp_path, lines=800)
    who = rt.Attribution(proc=tmp_path)
    full = who.sockets()
    assert len(full) == 880
    first = int(next(entry.name for entry in os.scandir(tmp_path) if entry.name.isdigit()))  # (a scan's first process)
    target = next(s for s in full if s["inode"] == 50000 + (first - 100) * 20 + 7)
    counted.update(endpoint=0, readlink=0)
    owners = who.scan()
    whole = counted["readlink"]
    assert whole >= 40 * 20
    who.owners = {}
    counted.update(endpoint=0, readlink=0)
    found = who.lookup("tcp", *target["local"])
    assert found["process"]["pid"] == owners[target["inode"]][0] == first
    assert counted["endpoint"] <= 2 * 2  # (its line, and a line whose other end has the same port: both ends parsed)
    assert counted["readlink"] <= 21 + 5, counted  # (the first process's descriptors, its exe and cwd)


def test_the_filtered_tables_are_the_whole_tables_filtered(tmp_path):
    """sockets(PROTOCOLS, PORTS, INODES, STATES) skips lines by their text only: what it gives is exactly what the
    callers' own comparisons kept of the whole tables before."""
    busy_proc(tmp_path, lines=200, processes=2)
    fake_socket(tmp_path, "tcp", ("::ffff:10.0.2.100", 41000), ("2001:db8::5", 443), 90001, state=1)
    fake_socket(tmp_path, "udp", ("0.0.0.0", 20003), ("0.0.0.0", 0), 90002, state=7)
    who = rt.Attribution(proc=tmp_path)
    full = who.sockets()
    for protocol in ("tcp", "udp"):
        for port in (20003, 20007, 41000, 443, 53, 9):
            wanted = [s for s in full if s["protocol"] == protocol and port in (s["local"][1], s["remote"][1])]
            assert [s for s in who.sockets(protocols=(protocol,), ports=(port,))
                    if port in (s["local"][1], s["remote"][1])] == wanted
    inodes = {50003, 50077, 60001, 90001, 123}
    assert [s for s in who.sockets(inodes=inodes) if s["inode"] in inodes] == [s for s in full if s["inode"] in inodes]
    syn_sent = [s for s in full if s["protocol"] == "tcp" and s["state"] == "SYN_SENT"]
    assert len(syn_sent) >= 20
    assert [s for s in who.sockets(protocols=("tcp",), states=(2,)) if s["state"] == "SYN_SENT"] == syn_sent


def test_the_syn_gates_watch_parses_only_the_sockets_in_syn_sent(tmp_path, counted):
    """SynWatch looks every second for the sockets the SYN gate holds: it parsed every line of all four tables (a run's
    TIME_WAIT and ESTABLISHED ones are most of them). Now it reads the TCP tables and parses the SYN_SENT lines."""
    busy_proc(tmp_path, lines=400, processes=1)
    who = rt.Attribution(proc=tmp_path)
    syn_sent = [s for s in who.sockets() if s["state"] == "SYN_SENT"]
    counted.update(endpoint=0)

    class Network:
        vpn_mark = None
    watch = rt.SynWatch(Network(), None, who)
    assert set(watch.waiting()) == {s["remote"] for s in syn_sent}
    assert counted["endpoint"] == 2 * len(syn_sent) < 400 // 2


# --- the upstream TLS sessions: read once per full handshake ------------------------------------------------------

@pytest.fixture
def session_reads(monkeypatch):
    """The reads of SSLSocket.session (each keeps a copy of the session for good: Python 3.11 with OpenSSL 3.0)."""
    reads = []
    real = ssl.SSLSocket.session

    def read(sock):
        reads.append(1)
        return real.fget(sock)
    monkeypatch.setattr(ssl.SSLSocket, "session", property(read, real.fset))
    return reads


def test_the_upstream_session_is_read_once_per_full_handshake_not_after_every_connection(tmp_path, pki, session_reads):
    """The proxy read the TLS session of the server after every connection, to resume the next handshake with it: with
    the images' Python (3.11, OpenSSL 3.0) each read keeps about 6 KiB for good - the proxy grew from 28 to 61 MiB in
    5000 HTTPS connections to one server, to 115 MiB in 15000. Now a handshake that resumed the kept session leaves it
    kept: one read for the first connection, none for the next ones, which all resume; a full handshake (the kept one
    gone: expired, refused) is read again."""
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        request = b"GET / HTTP/1.1\r\nHost: example.test\r\nConnection: close\r\n\r\n"
        for _ in range(12):
            assert tp.https_request(proxy.port, pki["ca"], request).startswith(b"HTTP/1.1 200")
        stats = proxy.server.upstream.session_stats()
        assert stats["hits"] == 11 and stats["connect_good"] == 12  # (every connection after the first resumed)
        assert len(session_reads) == 1
        assert list(proxy.server.sessions) == [("127.0.0.1", upstream.server_address[1], "example.test")]
        proxy.server.sessions.clear()  # (as if it expired: a full handshake, whose session is read and kept)
        for _ in range(3):
            assert tp.https_request(proxy.port, pki["ca"], request).startswith(b"HTTP/1.1 200")
        assert len(session_reads) == 2 and len(proxy.server.sessions) == 1
        assert proxy.server.upstream.session_stats()["hits"] == 13
    finally:
        proxy.close()
        upstream.shutdown()
