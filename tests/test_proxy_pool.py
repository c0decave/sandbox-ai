"""The proxy's upstream connections: one kept for the next connection of the agent to the same verified server."""
import contextlib
import socket
import ssl
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402
from test_proxy import Handler, Proxy, pki, rt, serve  # noqa: E402,F401

pytestmark = tp.pytestmark


@pytest.fixture(autouse=True)
def _records_redacted():
    """The records as redacted (redact_activity on: off, the default since 0.2.77, masks nothing - the proxy's own key
    too; the tests of the default are in test_redact_activity.py)."""
    rt.set_activity_redaction(True)
    yield
    rt.set_activity_redaction(False)


class CountingServer(tp.Server):
    """An upstream that counts its TCP connections and TLS handshakes (and the resumed ones) and, like a far away
    server, waits DELAY seconds for each new connection and for each handshake."""
    delay = 0.0

    def __init__(self, *args, **kwargs):
        self.accepted, self.handshakes, self.resumed = 0, 0, 0
        self.tls_context = None
        super().__init__(*args, **kwargs)

    def get_request(self):
        raw, address = self.socket.accept()
        self.accepted += 1
        time.sleep(self.delay)
        if self.tls_context is None:
            return raw, address
        raw.settimeout(10)
        tls = self.tls_context.wrap_socket(raw, server_side=True)
        time.sleep(self.delay)
        self.handshakes += 1
        self.resumed += bool(tls.session_reused)
        return tls, address


class Prompt(Handler):
    """The upstream's handler as a real server sends (TCP_NODELAY, as nginx on a kept connection): http.server writes
    an answer's head and its body separately, and with Nagle's algorithm the body waited for the proxy's delayed ACK -
    some 40 ms an answer, on a kept connection more often than on a new one (the delayed ACKs a connection starts with
    are quick ones). That wait, not the handshakes, decided the benchmark's times: CI of 0.2.84, 3.10: 116 ms a
    request with the pool, 97 without (here: 42 ms each of most requests, either way)."""
    disable_nagle_algorithm = True


def counting(pki, delay=0.0):
    server = CountingServer(("127.0.0.1", 0), Prompt)
    server.delay, server.tls_context = delay, pki["server"]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    tp.LEFT["servers"].append(server)
    return server


def read_answer(tls):
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = tls.recv(65536)
        assert chunk, "closed before an answer"
        data += chunk
    head, _, body = data.partition(b"\r\n\r\n")
    length = int(next(line.split(b":")[1] for line in head.split(b"\r\n") if line.lower().startswith(b"content-length")))
    while len(body) < length:
        body += tls.recv(65536)
    return head + b"\r\n\r\n" + body


def conversation(port, ca, paths, name="example.test", extra=""):
    """One connection of the agent with a request for each of PATHS (keep-alive), closed without a goodbye as a short
    command does; the answers."""
    context = ssl.create_default_context(cafile=str(ca))
    answers = []
    with socket.create_connection(("127.0.0.1", port)) as raw, context.wrap_socket(raw, server_hostname=name) as tls:
        for path in paths:
            tls.sendall(f"GET {path} HTTP/1.1\r\nHost: {name}\r\n{extra}\r\n".encode())
            answers.append(read_answer(tls))
    return answers


def settled(proxy, count, wait=3.0):
    """Wait until the proxy has logged COUNT requests (a connection's end, its pooling, comes after the last)."""
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if len([r for r in proxy.records(wait=0) if r.get("event") == "http"]) >= count:
            break
        time.sleep(0.01)
    time.sleep(0.05)


def run_ten(tmp_path, pki, delay=0.0, per_connection=2):
    """Ten connections of the agent; the milliseconds a request of the last nine took, the agent's connections alone
    (the waits for the proxy's log between them are not the agent's). The first connection is not timed: it opens the
    upstream connection with or without the pool, and pays alone what happens once - the proxy's certificate for the
    name (an openssl process, kept in the run directory both runs share), its contexts, the process's first use of
    the code."""
    upstream = counting(pki, delay)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    spent = 0.0
    for index in range(10):
        paths = [f"/r{index}-{n}" for n in range(per_connection)]
        began = time.monotonic()
        answers = conversation(proxy.port, pki["ca"], paths)
        spent += (time.monotonic() - began) if index else 0.0
        assert all(b'"path": "%s"' % path.encode() in answer for path, answer in zip(paths, answers))
        settled(proxy, (index + 1) * per_connection)
    ms = spent * 1000 / (9 * per_connection)
    return upstream, proxy, ms


def test_ten_connections_of_two_requests_each_need_one_handshake_instead_of_ten(tmp_path, pki, monkeypatch, capsys):
    """With 50 ms for each connect and each handshake of the (simulated) far server: the numbers of the change."""
    kept, ms_kept = run_ten(tmp_path, pki, 0.05)[::2]
    monkeypatch.setattr(rt.ProxyServer, "pool_park", lambda self, key, server: False)  # as before this change
    monkeypatch.setattr(rt.ProxyServer, "remember_session", lambda self, key, server: None)
    other = tmp_path / "other"
    other.mkdir()
    unkept, ms_unkept = run_ten(other, pki, 0.05)[::2]
    with capsys.disabled():
        print(f"\nBENCH kept: tcp={kept.accepted} handshakes={kept.handshakes} ms/request={ms_kept:.0f}; "
              f"before: tcp={unkept.accepted} handshakes={unkept.handshakes} resumed={unkept.resumed} "
              f"ms/request={ms_unkept:.0f}")
    # What the change promises: one connection and one handshake for the ten. The time follows from it - each new
    # connection costs the simulated far server's 100 ms (connect and handshake) - and is held loosely: what the pool
    # saves is at least half of that, a request (two a connection) at least 25 ms, whatever else the runner does.
    assert (kept.accepted, kept.handshakes, unkept.handshakes) == (1, 1, 10)
    assert ms_unkept - ms_kept >= 25, (ms_kept, ms_unkept)


def test_a_later_connection_of_the_agent_reuses_the_upstream_connection(tmp_path, pki):
    upstream, proxy, _ = run_ten(tmp_path, pki)
    assert upstream.accepted == 1 and upstream.handshakes == 1
    records = [r for r in proxy.records() if r.get("event") == "http"]
    assert len(records) == 20  # every request is logged on its own, as before
    assert [r["url"] for r in records] == [f"https://example.test/r{i}-{n}" for i in range(10) for n in range(2)]
    assert len({r["connection"] for r in records}) == 10  # (the agent's connections are still 10)


def test_each_request_of_a_reused_connection_is_still_checked(tmp_path, pki):
    upstream = counting(pki)
    config = {"http_rules": [{"host": "example.test", "methods": ["GET"], "path": "/ok/**", "addresses": ["127.0.0.1"]}]}
    proxy = Proxy(tmp_path, pki, upstream.server_address[1], config)
    assert b'"/ok/1"' in conversation(proxy.port, pki["ca"], ["/ok/0", "/ok/1"])[1]
    settled(proxy, 2)
    answers = conversation(proxy.port, pki["ca"], ["/ok/2", "/nope"][:1])
    assert b'"/ok/2"' in answers[0]
    context = ssl.create_default_context(cafile=str(pki["ca"]))
    with socket.create_connection(("127.0.0.1", proxy.port)) as raw, \
            context.wrap_socket(raw, server_hostname="example.test") as tls:
        tls.sendall(b"GET /nope HTTP/1.1\r\nHost: example.test\r\n\r\n")
        assert b" 403 " in tls.recv(65536).split(b"\r\n")[0]
    assert upstream.accepted == 1 or upstream.accepted == 2
    assert "/nope" not in "".join(str(r.get("path")) for r in proxy.records() if r.get("status") == 200)


def test_a_connection_that_asked_to_close_is_not_kept(tmp_path, pki):
    upstream = counting(pki)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    conversation(proxy.port, pki["ca"], ["/a"], extra="Connection: close\r\n")
    conversation(proxy.port, pki["ca"], ["/b"], extra="Connection: close\r\n")
    settled(proxy, 2)
    assert upstream.accepted == 2


def test_a_cut_or_mode_change_closes_the_kept_connections_and_none_is_used(tmp_path, pki, monkeypatch):
    upstream = counting(pki)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    conversation(proxy.port, pki["ca"], ["/a", "/b"])
    settled(proxy, 2)
    assert sum(len(v) for v in proxy.server.pool.values()) == 1
    # (a cut that leaves the destination alone keeps it)
    monkeypatch.setattr(rt, "cut_allows", lambda *args, **kwargs: True)
    proxy.server.close_cut({"mode": "off"})
    assert sum(len(v) for v in proxy.server.pool.values()) == 1
    kept = next(iter(proxy.server.pool.values()))[0][0]
    monkeypatch.setattr(rt, "cut_allows", lambda *args, **kwargs: False)
    proxy.server.close_cut({"mode": "all"})
    assert not proxy.server.pool and kept.fileno() == -1
    monkeypatch.undo()
    conversation(proxy.port, pki["ca"], ["/c", "/d"])
    assert upstream.accepted == 2  # a new connection, not the closed one


def test_a_destination_the_mode_no_longer_allows_closes_the_kept_connections(tmp_path, pki):
    upstream = counting(pki)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    conversation(proxy.port, pki["ca"], ["/a", "/b"])
    settled(proxy, 2)
    assert proxy.server.pool
    proxy.server.config["allow"] = {}
    proxy.server.close_unallowed(2)
    assert not proxy.server.pool


def test_a_denied_destination_never_meets_the_kept_connection(tmp_path, pki):
    """The checks of a new connection come before the pool: with the destination no longer allowed, it is refused."""
    upstream = counting(pki)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    conversation(proxy.port, pki["ca"], ["/a", "/b"])
    settled(proxy, 2)
    proxy.server.config["allow"] = {}
    with pytest.raises((ssl.SSLError, OSError)):
        conversation(proxy.port, pki["ca"], ["/c"])
    assert upstream.accepted == 1
    assert any(r.get("event") == "denied" for r in proxy.records())


def test_another_name_on_the_same_address_does_not_share_a_connection(tmp_path, pki):
    upstream = counting(pki)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    conversation(proxy.port, pki["ca"], ["/a", "/b"])
    settled(proxy, 2)
    with pytest.raises((ssl.SSLError, OSError)):  # the upstream's certificate is for example.test only
        conversation(proxy.port, pki["ca"], ["/c", "/d"], name="other.test")
    assert len(proxy.server.pool) == 1 and next(iter(proxy.server.pool))[2] == "example.test"


def test_a_connection_closed_by_the_server_is_not_used(tmp_path, pki):
    upstream = counting(pki)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    conversation(proxy.port, pki["ca"], ["/a", "/b"])
    settled(proxy, 2)
    for entries in proxy.server.pool.values():  # the server's side ended it meanwhile
        entries[0][0].shutdown(socket.SHUT_RDWR)
    answers = conversation(proxy.port, pki["ca"], ["/c", "/d"])
    assert b'"/d"' in answers[1] and upstream.accepted == 2


def test_an_idle_connection_expires(tmp_path, pki, monkeypatch):
    upstream = counting(pki)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    conversation(proxy.port, pki["ca"], ["/a", "/b"])
    settled(proxy, 2)
    monkeypatch.setattr(rt, "PROXY_POOL_IDLE", -1.0)
    conversation(proxy.port, pki["ca"], ["/c", "/d"])
    assert upstream.accepted == 2


def test_an_idle_connection_is_closed_when_it_expires_not_only_when_another_connection_comes(tmp_path, pki, monkeypatch):
    """Review 5: expiry was looked at only when a connection was kept or taken: an idle one outlived its 30 s (a socket
    of the proxy and of the real server held open, for as long as the agent made no connection to any server)."""
    upstream = counting(pki)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    conversation(proxy.port, pki["ca"], ["/a", "/b"])
    settled(proxy, 2)
    kept = [server for entries in proxy.server.pool.values() for server, _ in entries]
    assert len(kept) == 1
    monkeypatch.setattr(rt, "PROXY_POOL_IDLE", -1.0)
    deadline = time.monotonic() + 3 * rt.CUT_POLL + 2
    while proxy.server.pool and time.monotonic() < deadline:  # (the proxy's own watch looks every CUT_POLL)
        time.sleep(0.05)
    assert not proxy.server.pool and kept[0].fileno() == -1


def test_the_kept_connection_is_closed_when_the_proxy_is(tmp_path, pki):
    upstream = counting(pki)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    conversation(proxy.port, pki["ca"], ["/a", "/b"])
    settled(proxy, 2)
    proxy.server.close([])
    assert not proxy.server.pool


def test_the_key_goes_only_to_its_host_and_prefix_over_a_reused_connection(tmp_path, pki):
    """The key is put in per request: over a connection that was kept it goes in as over a new one, and a request
    outside the endpoint's prefix on the same connection gets none."""
    upstream = CountingServer(("127.0.0.1", 0), tp.EchoHeaders)
    upstream.tls_context = pki["server"]
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    tp.LEFT["servers"].append(upstream)
    port = upstream.server_address[1]
    proxy = Proxy(tmp_path, pki, port, {"llm": [tp.llm_entry(port)]})
    bearer = f"Authorization: Bearer {tp.PLACEHOLDER}\r\n"
    conversation(proxy.port, pki["ca"], ["/team/v1/models", "/team/v1/models"], extra=bearer)
    settled(proxy, 2)
    for path, expected in (("/team/v1/models", f"Bearer {tp.LLM_KEY}"), ("/other/v1/models", f"Bearer {tp.PLACEHOLDER}")):
        conversation(proxy.port, pki["ca"], [path, path], extra=bearer)
        assert tp.EchoHeaders.got["authorization"] == expected, path
        settled(proxy, 2)
    assert upstream.accepted == 1
    assert tp.LLM_KEY not in proxy.log.read_text()
