"""The by-name rule never holds a refusal and never loads the supervisor for a name nobody released (regression of
0.2.29: every connection to an address nobody released that claimed a name asked the supervisor and waited up to 10 s
for it). The supervisor writes the run's released names into the proxy's allow file; the proxy asks it only for a
claimed name in that set, and waits at most BY_NAME_WAIT_KNOWN (the address next to the name's pins: no lookup) or
BY_NAME_WAIT (the host's resolver has to be asked). A supervisor that does not answer in time is no refusal of its
own: the connection goes on as before the rule - asked about its address, or refused at once without a question."""
import json
import os
import random
import socket
import string
import threading
import time

import pytest

import test_address_by_name as tb
from test_address_by_name import pki, stop_what_tests_left  # noqa: F401  (fixtures)

rt = tb.rt
NAME, PUBLIC, PINNED = tb.NAME, tb.PUBLIC, tb.PINNED
pytestmark = tb.pytestmark


class Recording:
    """The proxy's channel to a supervisor that records every request and answers none of them (SILENT), or answers
    "by-name" with ANSWER."""

    def __init__(self, answer=None):
        self.kinds, self.answer = [], answer

    def request(self, kind, details):
        self.kinds.append(kind)
        if kind != "by-name":
            return None  # (which process: not looked up here)
        reply = self.answer

        class Pending:
            def result(self, timeout):
                if reply is None:
                    time.sleep(timeout)  # silent: the whole wait
                return reply
        return Pending()

    def send(self, kind, details):
        self.kinds.append(kind)

    def by_name(self):
        return self.kinds.count("by-name")


def proxy(tmp_path, pki, names, who, asker=None, destination=(PUBLIC, 443)):
    """A proxy whose allow file names NAMES as released (the supervisor's "names"), its channel WHO."""
    allow_file = tmp_path / "allow.json"
    allow = {"https": [f"{PINNED}/32"], "names": names}
    allow_file.write_text(json.dumps(allow))
    log = tmp_path / "connections.jsonl"
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    tb.LEFT.append(lambda: os.close(fd))
    server = rt.ProxyServer({"body_limit": 65536, "allow": allow, "allow_file": str(allow_file),
                             "address_by_name": "verified"}, fd, run_dir=pki["run"],
                            destination=lambda sock: destination, upstream=pki["upstream"], who=who, asker=asker,
                            connect=lambda target, timeout=30: socket.create_connection(("127.0.0.1", 9), timeout=1))
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(256)
    server.serve([listener])
    tb.LEFT.append(lambda: (server.close([listener]), listener.close()))
    server.port, server.log_path = listener.getsockname()[1], log
    return server


def refused_in(port, host, wait=20.0):
    """Seconds until a plain HTTP request claiming HOST is refused (closed or reset)."""
    started = time.monotonic()
    with socket.create_connection(("127.0.0.1", port)) as client:
        client.sendall(f"GET / HTTP/1.1\r\nHost: {host}\r\n\r\n".encode())
        client.settimeout(wait)
        try:
            assert client.recv(10) == b""
        except ConnectionResetError:
            pass
    return time.monotonic() - started


PINS = {"pinned": {NAME: [PINNED]}, "wildcards": ["example.org"]}


def test_a_name_nobody_released_makes_no_request_and_is_refused_at_once(tmp_path, pki):
    who = Recording()  # silent: a request would cost its whole wait
    server = proxy(tmp_path, pki, PINS, who)
    assert refused_in(server.port, "not-released.example.com") < rt.PEEK_TIMEOUT
    assert who.by_name() == 0, "no supervisor request for a name that is not released"


def test_a_released_name_asks_the_supervisor(tmp_path, pki):
    who = Recording(answer={"pass": False, "why": "not proven"})
    server = proxy(tmp_path, pki, PINS, who)
    refused_in(server.port, NAME)
    refused_in(server.port, "a.b.example.org")  # below a wildcard of the run
    assert who.by_name() == 2


@pytest.mark.parametrize("address, bound", [(PUBLIC, "known"), ("151.101.1.1", "resolver")])
def test_a_silent_supervisor_with_a_released_name_ends_within_its_bound(tmp_path, pki, address, bound):
    """Next to the name's pins (the certificate proof, no lookup): BY_NAME_WAIT_KNOWN; elsewhere: BY_NAME_WAIT (the
    host's resolver). Then refused at once, as before the rule (no asker here)."""
    who = Recording()
    server = proxy(tmp_path, pki, PINS, who, destination=(address, 443))
    limit = rt.BY_NAME_WAIT_KNOWN if bound == "known" else rt.BY_NAME_WAIT
    took = refused_in(server.port, NAME)
    assert who.by_name() == 1 and limit - 0.1 < took < limit + 1.0, took
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not server.log_path.read_text().strip():
        time.sleep(0.02)
    record = [json.loads(line) for line in server.log_path.read_text().splitlines()][-1]
    assert record["event"] == "denied" and "did not answer" in record["by_name_refused"]["why"]


def test_a_silent_supervisor_falls_back_to_the_question_about_the_address(tmp_path, pki):
    asked = []
    server = proxy(tmp_path, pki, PINS, Recording(), asker=lambda kind, details: asked.append(details) or {
        "decision": "deny", "scope": "once", "reason": "answered"})
    refused_in(server.port, NAME)
    assert asked and asked[0]["address"] == PUBLIC and asked[0]["host"] == NAME, "asked as before the rule"


def test_two_hundred_connections_with_made_up_names_cost_the_supervisor_nothing(tmp_path, pki):
    who = Recording()
    server = proxy(tmp_path, pki, PINS, who)
    started = time.monotonic()
    threads = []
    for _ in range(200):
        made_up = "".join(random.choice(string.ascii_lowercase) for _ in range(12)) + ".example.net"
        thread = threading.Thread(target=refused_in, args=(server.port, made_up))
        thread.start()
        threads.append(thread)
    for thread in threads:
        thread.join(30)
    assert who.by_name() == 0 and time.monotonic() - started < 15


def test_the_names_in_the_allow_file_follow_releases_revokes_and_a_narrowed_mode(tmp_path):
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n")
    allow_file = tmp_path / "allow.json"
    network = rt.RuntimeNetwork({}, allow_file, lambda script: None)
    network.start_base = {"all": False, "nets": [], "https": [f"{PINNED}/32"], "tcp": [], "dns": [], "loopback": [],
                          "passes": [], "log": False}
    names = rt.NameRelease(network, hosts_file=hosts, wildcards=lambda: {"example.org"})

    def written():
        return json.loads(allow_file.read_text()).get("names")
    network.change({"op": "allow", "https": [PINNED]})  # net allow --allow-host NAME: its addresses first ...
    hosts.write_text(f"127.0.0.1 localhost\n{PINNED} {NAME}\n")  # ... then the pin (net.update_hosts)
    names.refresh()  # (the supervisor's watch of /etc/hosts: NameRelease.watch)
    assert written() == {"pinned": {NAME: [PINNED]}, "wildcards": ["example.org"]}
    network.change({"op": "revoke", "https": [PINNED]})  # net revoke: its addresses closed - released no more
    assert written() == {"pinned": {}, "wildcards": ["example.org"]}
    network.change({"op": "allow", "https": [PINNED]})
    assert NAME in written()["pinned"]
    network.set_base({"all": False, "nets": [], "https": [], "tcp": [], "dns": [], "loopback": []}, reset=True)
    assert written() == {"pinned": {}, "wildcards": []}, "a narrowed mode: neither the pins nor the wildcards"


def test_the_watch_refreshes_the_names_when_etc_hosts_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "BY_NAME_WATCH", 0.02)
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n")
    allow_file = tmp_path / "allow.json"
    network = rt.RuntimeNetwork({"https": [f"{PINNED}/32"]}, allow_file, lambda script: None)
    names = rt.NameRelease(network, hosts_file=hosts)
    stop = threading.Event()
    threading.Thread(target=names.watch, args=(stop,), daemon=True).start()
    try:
        hosts.write_text(f"127.0.0.1 localhost\n{PINNED} {NAME}\n")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not (allow_file.exists() and
                                                   NAME in json.loads(allow_file.read_text())["names"]["pinned"]):
            time.sleep(0.02)
        assert NAME in json.loads(allow_file.read_text())["names"]["pinned"]
    finally:
        stop.set()
