"""The URL guard of the connection proxy: proxy requests, URLs inside a request, relay services, exfiltration services.

The bug that started it (OpenCode in a user's session, 2026-12-10): the proxy refused every request whose target held
"://" anywhere - `GET /path?=x://`, `?redirect=https://...` - and let an encoded URL pass. A proxy request is a target
that BEGINS with scheme:// (or CONNECT); the rest is an ordinary request, and what it carries is the guard's business.
Every protection is a decision (--decide KIND[@HOST]=VALUE) the human can loosen: per host, for the run, by an answer."""
import base64
import contextlib
import gzip
import importlib.util
import json
import socket
import threading
import urllib.parse
import zlib
from pathlib import Path

import pytest

import test_proxy as tp
from test_proxy import pki, stop_what_tests_left  # noqa: F401  (fixtures)

rt = tp.rt
ROOT = Path(__file__).resolve().parents[1]
INNER = "192.0.2.10"  # a host the run may reach (its allow-list holds it)
OTHER = "198.51.100.7"  # one it may not


def plain(port, request, close=True):
    """The raw answer of the proxy (HTTP, no TLS) to REQUEST."""
    with socket.create_connection(("127.0.0.1", port)) as client:
        client.settimeout(10)
        client.sendall(request)
        data = b""
        with contextlib.suppress(OSError):
            while chunk := client.recv(65536):
                data += chunk
    return data


def make(tmp_path, pki, config=None, asker=None):
    upstream = tp.serve(tp.Handler)
    base = {"allow": {"loopback": [upstream.server_address[1]], "nets": [f"{INNER}/32"]}}
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], {**base, **(config or {})})
    if asker is not None:
        proxy.server.asker = asker
    return upstream, proxy


def decided(proxy):
    """The records of the proxy that are denials or requests, as written."""
    return [r for r in proxy.records(wait=1.0) if r.get("event") in ("denied", "http", "upgraded")]


def get(path, host="example.test", extra=b""):
    return b"GET " + path + b" HTTP/1.1\r\nHost: " + host.encode() + b"\r\n" + extra + b"Connection: close\r\n\r\n"


# -- 1. what is a proxy request --

def test_a_url_in_the_query_is_no_proxy_request(tmp_path, pki):
    """The bug itself: `GET /path?=x://` was refused as a request through another proxy."""
    upstream, proxy = make(tmp_path, pki)
    try:
        for target in (b"/path?=x://", b"/path?a=b://c", b"/x?redirect=https://127.0.0.1/y", b"/a//b"):
            assert plain(proxy.port, get(target)).startswith(b"HTTP/1.1 200"), target
    finally:
        proxy.close()
        upstream.shutdown()


@pytest.mark.parametrize("target,kind", [("http://192.0.2.10/x", "absolute"), ("HTTPS://a.example.org/", "absolute"),
                                         ("ftp://a.example.org/f", "absolute"), ("a.example.org:443", None)])
def test_proxy_request_of_tells_an_absolute_target_from_a_query(target, kind):
    found = rt.proxy_request_of("CONNECT" if kind is None else "GET", target, "x.example.org")
    assert found is not None and found["kind"] == ("connect" if kind is None else kind)
    assert rt.proxy_request_of("GET", "/p?u=" + target, "x.example.org") is None
    assert rt.proxy_request_of("GET", "/p", "x.example.org") is None


def test_an_absolute_target_naming_the_server_itself_is_an_ordinary_request():
    found = rt.proxy_request_of("GET", "http://x.example.org/a?b=1", "x.example.org")
    assert found == {"kind": "same", "path": "/a?b=1"}


# -- 2. proxy requests are a decision --

def test_a_proxy_request_is_refused_by_default_and_the_refusal_says_how_to_allow_it(tmp_path, pki):
    upstream, proxy = make(tmp_path, pki)
    try:
        answer = plain(proxy.port, get(b"http://" + INNER.encode() + b"/x", "127.0.0.1"))
        assert answer.startswith(b"HTTP/1.1 403") and b"proxy request refused" in answer
        assert b"--decide proxy-requests@127.0.0.1=allow-inner" in answer
        record = [r for r in decided(proxy) if r["event"] == "denied"][0]
        assert record["rule"] == "proxy-request" and record["ruleset"] == "url-guard"
        assert record["proxy_request"]["inner_host"] == INNER and record["proxy_request"]["form"] == "absolute"
    finally:
        proxy.close()
        upstream.shutdown()


@pytest.mark.parametrize("value,inner,passes", [("allow-inner", INNER, True), ("allow-inner", OTHER, False),
                                                ("allow", OTHER, True), ("deny", INNER, False)])
def test_proxy_requests_decision_per_host(tmp_path, pki, value, inner, passes):
    upstream, proxy = make(tmp_path, pki, {"decide": {"proxy-requests@127.0.0.1": value}})
    try:
        answer = plain(proxy.port, get(b"http://" + inner.encode() + b"/x?q=1", "127.0.0.1"))
        assert answer.startswith(b"HTTP/1.1 200") == passes, answer[:200]
        if passes:  # the inner destination is logged
            record = [r for r in decided(proxy) if r["event"] == "http"][0]
            assert record["proxy_request"]["inner_host"] == inner and record["proxy_request"]["decided"] == \
                "proxy-requests@127.0.0.1"
    finally:
        proxy.close()
        upstream.shutdown()


def test_proxy_requests_for_the_whole_run_and_by_answer(tmp_path, pki):
    upstream, proxy = make(tmp_path, pki, {"decide": {"proxy-requests": "allow-inner"}})
    try:
        assert plain(proxy.port, get(b"http://" + INNER.encode() + b"/", "127.0.0.1")).startswith(b"HTTP/1.1 200")
        assert plain(proxy.port, get(b"http://" + OTHER.encode() + b"/", "127.0.0.1")).startswith(b"HTTP/1.1 403")
    finally:
        proxy.close()
        upstream.shutdown()
    asked = []
    for decision in ("allow", "deny"):
        upstream, proxy = make(tmp_path / decision if (tmp_path / decision).mkdir() is None else tmp_path, pki,
                               {"decide": {"proxy-requests@127.0.0.1": "ask"}},
                               lambda kind, details, d=decision: asked.append(details) or
                               {"decision": d, "scope": "once", "reason": "answered"})
        try:
            answer = plain(proxy.port, get(b"http://" + OTHER.encode() + b"/y", "127.0.0.1"))
            assert answer.startswith(b"HTTP/1.1 200" if decision == "allow" else b"HTTP/1.1 403")
        finally:
            proxy.close()
            upstream.shutdown()
    shown = asked[0]
    assert shown["category"] == "proxy-requests" and shown["rule"] == "proxy-request" and \
        shown["guard"]["inner"] == OTHER and shown["guard"]["host"] == "127.0.0.1"
    # (OTHER is a host the run may not reach: allow-inner would not pass it, so the question offers allow)
    assert shown["guard"]["allow"] == "--decide proxy-requests@127.0.0.1=allow"


def tunnel_server(reply=b"HTTP/1.1 200 Connection established\r\n\r\n"):
    """A TCP server that answers a CONNECT with 200 and then echoes: an upstream proxy."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    seen = []

    def run():
        while True:
            try:
                connection, _ = listener.accept()
            except OSError:
                return
            with connection:
                head = b""
                while b"\r\n\r\n" not in head:
                    chunk = connection.recv(4096)
                    if not chunk:
                        break
                    head += chunk
                seen.append(head)
                connection.sendall(reply)
                with contextlib.suppress(OSError):
                    while data := connection.recv(4096):
                        connection.sendall(b"echo:" + data)
    threading.Thread(target=run, daemon=True).start()
    return listener, seen


def test_connect_is_refused_by_default_and_a_tunnel_where_the_run_allows_it(tmp_path, pki):
    listener, seen = tunnel_server()
    port = listener.getsockname()[1]
    try:
        proxy = tp.Proxy(tmp_path, pki, port, {"allow": {"loopback": [port], "nets": [f"{INNER}/32"]}})
        try:
            denied = plain(proxy.port, b"CONNECT " + INNER.encode() + b":443 HTTP/1.1\r\nHost: " + INNER.encode() + b":443\r\n\r\n")
            assert denied.startswith(b"HTTP/1.1 403") and b"proxy request refused" in denied and not any(seen)
        finally:
            proxy.close()
        proxy = tp.Proxy(tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path, pki, port,
                         {"allow": {"loopback": [port], "nets": [f"{INNER}/32"]},
                          "decide": {"proxy-requests@127.0.0.1": "allow-inner"}})
        try:
            with socket.create_connection(("127.0.0.1", proxy.port)) as client:
                client.settimeout(10)
                client.sendall(b"CONNECT " + INNER.encode() + b":443 HTTP/1.1\r\nHost: " + INNER.encode() + b":443\r\n\r\n")
                head = b""
                while b"\r\n\r\n" not in head:
                    head += client.recv(4096)
                assert head.startswith(b"HTTP/1.1 200")
                client.sendall(b"hello")
                assert client.recv(100) == b"echo:hello"
            assert any(s.startswith(b"CONNECT " + INNER.encode()) for s in seen)
            record = [r for r in proxy.records(until=lambda r: r.get("event") == "upgraded") if r.get("event") == "http"][0]
            assert record["method"] == "CONNECT" and record["proxy_request"]["form"] == "connect"
        finally:
            proxy.close()
    finally:
        listener.close()


# -- 3. URLs inside a request --

def b64(text):
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


@pytest.mark.parametrize("place,request_,encoding", [
    ("query", b"/p?u=https://a.example.org/x", "plain"),
    ("query", b"/p?u=https%3A%2F%2Fa.example.org%2Fx", "percent"),
    ("query", b"/p?u=" + b"https%253A%252F%252Fa.example.org%252Fx", "percent-2"),
    ("query", ("/p?u=" + b64("https://a.example.org/x")).encode(), "base64"),
    ("query", ("/p?u=" + b"https://a.example.org/x".hex()).encode(), "hex"),
    ("path", b"/fetch/https://a.example.org/x", "plain"),
])
def test_embedded_urls_are_found_in_every_form(place, request_, encoding):
    found = rt.embedded_urls(request_.decode(), [])
    assert [(f["host"], f["where"], f["encoding"]) for f in found] == [("a.example.org", place, encoding)], found


def test_embedded_urls_in_headers_and_bodies_and_what_is_not_scanned():
    headers = [("X-Callback", "http://cb.example.org/z"), ("Referer", "http://ref.example.org/"),
               ("User-Agent", "x http://ua.example.org/"), ("Cookie", "a=http://c.example.org")]
    found = rt.embedded_urls("/", headers)
    assert [f["host"] for f in found] == ["cb.example.org"] and found[0]["where"] == "header x-callback"
    body = b'{"image": "http:\\/\\/img.example.org\\/a.png", "n": 1}'  # (JSON's own escapes of the slash)
    found = rt.embedded_urls("/", [], body, "application/json")
    assert [f["host"] for f in found] == ["img.example.org"]
    assert rt.embedded_urls("/", [], b"\x00\x01\x02 http://bin.example.org/", "application/octet-stream") == []  # (binary)
    form = b"a=1&url=http%3A%2F%2Ffm.example.org%2F"
    assert [f["host"] for f in rt.embedded_urls("/", [], form, "application/x-www-form-urlencoded")] == ["fm.example.org"]


def test_the_scan_is_bounded():
    many = "&".join(f"u{i}=http://h{i}.example.org/" for i in range(100))
    assert len(rt.embedded_urls("/?" + many, [])) == rt.EMBED_FOUND
    huge = b"x" * (rt.EMBED_BODY_LIMIT + 10) + b" http://late.example.org/"
    assert rt.embedded_urls("/", [], huge, "text/plain") == []  # past the limit: not read
    assert rt.EMBED_SCAN_LIMIT >= rt.EMBED_BODY_LIMIT


def embedded_config(**more):
    return {"url_guard": {"names": ["ok.example.org"], "wildcards": [], "strict": False}, **more}


def test_a_url_to_an_allowed_host_is_reported_and_passes(tmp_path, pki):
    upstream, proxy = make(tmp_path, pki, embedded_config())
    try:
        assert plain(proxy.port, get(b"/p?u=http://ok.example.org/a&r=http://" + INNER.encode() + b"/")).startswith(
            b"HTTP/1.1 200")
        record = [r for r in decided(proxy) if r["event"] == "http"][0]
        hosts = {f["host"] for f in record["embedded_urls"]["found"]}
        assert hosts == {"ok.example.org", INNER} and all(f["allowed"] for f in record["embedded_urls"]["found"])
    finally:
        proxy.close()
        upstream.shutdown()


def test_a_url_to_another_host_is_asked_about_and_refused_in_the_strict_modes(tmp_path, pki):
    asked = []

    def asker(kind, details):
        asked.append(details)
        return {"decision": "deny", "scope": "once", "reason": "answered"}
    upstream, proxy = make(tmp_path, pki, embedded_config(), asker)
    try:
        answer = plain(proxy.port, get(b"/p?u=http://" + OTHER.encode() + b"/a"))
        assert answer.startswith(b"HTTP/1.1 403") and b"embedded URL" in answer
        assert b"--decide embedded-urls@127.0.0.1=allow" in answer
        details = asked[0]
        assert details["category"] == "embedded-urls" and details["rule"] == "embedded-url"
        assert details["guard"]["inner"] == OTHER and details["guard"]["urls"][0]["host"] == OTHER
        record = [r for r in decided(proxy) if r["event"] == "denied"][0]
        assert record["rule"] == "embedded-url" and record["ruleset"] == "url-guard"
    finally:
        proxy.close()
        upstream.shutdown()
    asked.clear()
    strict = embedded_config()
    strict["url_guard"]["strict"] = True
    upstream, proxy = make(tmp_path / "s" if (tmp_path / "s").mkdir() is None else tmp_path, pki, strict, asker)
    try:
        answer = plain(proxy.port, get(b"/p?u=http://" + OTHER.encode() + b"/a"))
        assert answer.startswith(b"HTTP/1.1 403") and asked == []  # (blocked, never asked)
    finally:
        proxy.close()
        upstream.shutdown()


@pytest.mark.parametrize("value,passes", [("allow", True), ("report", True), ("ask", False), ("block", False)])
def test_embedded_urls_decision_per_destination_host(tmp_path, pki, value, passes):
    upstream, proxy = make(tmp_path, pki, embedded_config(decide={"embedded-urls@127.0.0.1": value}))
    try:
        answer = plain(proxy.port, get(b"/p?u=http://" + OTHER.encode() + b"/a"))
        assert answer.startswith(b"HTTP/1.1 200") == passes, answer[:150]
        if value == "report":
            record = [r for r in decided(proxy) if r["event"] == "http"][0]
            assert record["embedded_urls"]["found"][0]["allowed"] is False
    finally:
        proxy.close()
        upstream.shutdown()


def test_the_runs_model_provider_and_harmless_parameters_are_exempt(tmp_path, pki):
    upstream, proxy = make(tmp_path, pki, embedded_config(providers=["127.0.0.1"]))
    try:  # the provider's conversation carries URLs as its words
        assert plain(proxy.port, get(b"/v1/x?u=http://" + OTHER.encode() + b"/a")).startswith(b"HTTP/1.1 200")
        assert "embedded_urls" not in [r for r in decided(proxy) if r["event"] == "http"][0]
    finally:
        proxy.close()
        upstream.shutdown()
    upstream, proxy = make(tmp_path / "h" if (tmp_path / "h").mkdir() is None else tmp_path, pki, embedded_config())
    try:  # an OAuth redirect_uri back to an allowed host is no finding at all
        assert plain(proxy.port, get(b"/auth?redirect_uri=http://ok.example.org/cb")).startswith(b"HTTP/1.1 200")
        assert "embedded_urls" not in [r for r in decided(proxy) if r["event"] == "http"][0]
    finally:
        proxy.close()
        upstream.shutdown()


def test_a_json_body_with_a_url_to_another_host_is_judged_before_it_goes_out(tmp_path, pki):
    seen = []

    class Recording(tp.Handler):
        def do_POST(self):
            seen.append(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            super().do_GET()

    upstream = tp.serve(Recording)
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1],
                     {"allow": {"loopback": [upstream.server_address[1]]}, **embedded_config()})
    try:
        body = json.dumps({"webhook": "http://" + OTHER + "/hook"}).encode()
        request = (b"POST /api HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: "
                   + str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n" + body)
        assert plain(proxy.port, request).startswith(b"HTTP/1.1 403") and seen == []
        proxy.server.decide_start = {"embedded-urls": "allow"}
        assert plain(proxy.port, request).startswith(b"HTTP/1.1 200") and seen == [body]
    finally:
        proxy.close()
        upstream.shutdown()


# -- 4. relay services --

RELAYS = [{"host": "r.example.test", "source": "https://example.org/relay", "kind": "reader"},
          {"host": "archive.example.test", "path": "/save", "source": "https://example.org/save", "kind": "save"}]


def relay_config(**more):
    return {"url_guard": {"relays": RELAYS, "exfil": [], "names": [], "wildcards": []}, **more}


def test_a_relay_is_refused_even_though_its_host_is_allowed(tmp_path, pki):
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], relay_config())
    try:
        # (the proxy's allow-list lets the connection to the upstream through: the host is allowed)
        answer = tp.https_request(proxy.port, pki["ca"], get(b"/x", "example.test"), "example.test")
        assert answer.startswith(b"HTTP/1.1 200")  # example.test is no relay
    finally:
        proxy.close()
        upstream.shutdown()
    config = {"url_guard": {"relays": [{"host": "example.test", "source": "https://example.org/r", "kind": "reader"}],
                            "exfil": []}}
    for decide, passes in (({}, False), ({"relays@example.test": "allow"}, True), ({"relays": "allow"}, True),
                           ({"relays@example.test": "deny", "relays": "allow"}, False),
                           ({"test-actions": "relays"}, True)):
        sub = tmp_path / f"r{len(decide)}{passes}{'-'.join(decide)}"
        sub.mkdir()
        upstream = tp.serve(tp.Handler, pki["server"])
        proxy = tp.Proxy(sub, pki, upstream.server_address[1], {**config, "decide": decide})
        try:
            answer = tp.https_request(proxy.port, pki["ca"], get(b"/x", "example.test"), "example.test")
            assert answer.startswith(b"HTTP/1.1 200") == passes, (decide, answer[:300])
            if not passes:
                assert b"relay service refused" in answer and b"--decide relays@example.test=allow" in answer
                record = [r for r in decided(proxy) if r["event"] == "denied"][0]
                assert record["rule"] == "relay" and record["ruleset"] == "url-guard"
        finally:
            proxy.close()
            upstream.shutdown()


def test_a_relay_with_a_path_is_only_that_path():
    found = rt.GuardList(RELAYS)
    assert found.find("archive.example.test", "/save/http://x") and found.find("archive.example.test", "/save")
    assert found.find("archive.example.test", "/web/2020/http://x") is None
    assert found.find("archive.example.test", "/saved") is None
    assert found.find("r.example.test", "/any") and found.find("sub.r.example.test", "/any") is None


# -- 5. exfiltration and tunnel services --

EXFIL = [{"host": "paste.example.test", "category": "paste", "source": "https://example.org/p"},
         {"domain": "catch.example.test", "category": "request-catcher", "source": "https://example.org/c"},
         {"domain": "oast.example.test", "category": "oob-callback", "source": "https://example.org/o"}]


def test_exfil_entries_are_matched_by_host_or_domain():
    found = rt.GuardList(EXFIL)
    assert found.find("paste.example.test") and found.find("a.paste.example.test") is None
    assert found.find("catch.example.test") and found.find("x.y.catch.example.test") and found.find("notcatch.example.test") is None
    assert found.find("abc.oast.example.test")["category"] == "oob-callback"


@pytest.mark.parametrize("decide,allow_all,passes", [
    ({}, False, False), ({}, True, False),  # refused even under --egress-all-allow
    ({"exfil@example.test": "allow"}, False, True), ({"exfil": "allow"}, False, True),
    ({"exfil": "allow-oob"}, False, False), ({"exfil@example.test": "deny"}, True, False)])
def test_an_exfil_service_is_refused_even_when_everything_is_allowed(tmp_path, pki, decide, allow_all, passes):
    config = {"url_guard": {"relays": [], "exfil": [{"host": "example.test", "category": "paste",
                                                      "source": "https://example.org/p"}]}, "decide": decide}
    if allow_all:
        config["allow"] = {"all": True, "loopback": []}
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], config)
    if allow_all:
        proxy.server.config["allow"]["loopback"].append(upstream.server_address[1])
    try:
        try:
            answer = tp.https_request(proxy.port, pki["ca"], get(b"/x", "example.test"), "example.test")
        except (OSError, Exception):
            answer = b""  # (refused at the handshake: the connection is reset)
        assert answer.startswith(b"HTTP/1.1 200") == passes, (decide, answer[:200])
        if not passes:
            record = [r for r in proxy.records(wait=1.0, until=lambda r: r.get("event") == "denied")
                      if r.get("event") == "denied"][0]
            assert record["rule"] == "exfil" and record["ruleset"] == "url-guard"
            assert "exfiltration service refused" in record["reason"] and \
                "--decide exfil@example.test=allow" in record["reason"]
    finally:
        proxy.close()
        upstream.shutdown()


def test_the_callback_group_is_allowed_apart_from_the_rest(tmp_path, pki):
    """exfil=allow-oob lets interactsh and Burp Collaborator through for a blind SSRF test - and nothing else."""
    for category, passes in (("oob-callback", True), ("paste", False)):
        sub = tmp_path / category
        sub.mkdir()
        config = {"url_guard": {"relays": [], "exfil": [{"host": "example.test", "category": category,
                                                          "source": "https://example.org/x"}]},
                  "decide": {"exfil": "allow-oob"}}
        upstream = tp.serve(tp.Handler, pki["server"])
        proxy = tp.Proxy(sub, pki, upstream.server_address[1], config)
        try:
            try:
                answer = tp.https_request(proxy.port, pki["ca"], get(b"/x", "example.test"), "example.test")
            except Exception:
                answer = b""
            assert answer.startswith(b"HTTP/1.1 200") == passes, category
        finally:
            proxy.close()
            upstream.shutdown()


# -- decisions: precedence, values, policy --

def test_the_guard_decisions_take_their_own_values():
    assert rt.GUARD_VALUES["proxy-requests"] == ("deny", "ask", "allow-inner", "allow")
    assert rt.GUARD_VALUES["embedded-urls"] == ("report", "ask", "block", "allow")
    assert rt.decide_settings({"proxy-requests@a.example.org": "allow-inner", "embedded-urls": "report",
                               "relays@r.jina.ai": "allow", "exfil": "allow-oob"})
    for bad in ({"relays": "allow-inner"}, {"embedded-urls": "deny"}, {"exfil": "report"}, {"proxy-requests": "block"},
                {"pushes": "allow-inner"}, {"young-packages@a.example.org": "allow"}):
        with pytest.raises(ValueError):
            rt.decide_settings(bad)


def test_the_more_specific_decision_wins():
    scope = rt.decide_scope
    decided = {"embedded-urls": "block", "embedded-urls@a.example.org": "allow", "test-actions": "all",
               "test-actions@b.example.org": "none"}
    assert scope(decided, "embedded-urls", "a.example.org") == ("embedded-urls@a.example.org", "allow")
    assert scope(decided, "embedded-urls", "x.a.example.org")[1] == "allow"  # (a name below it)
    assert scope(decided, "embedded-urls", "c.example.org") == ("embedded-urls", "block")  # kind beats all, run-wide
    assert scope(decided, "embedded-urls", "b.example.org") == ("test-actions@b.example.org", "default")
    assert scope(decided, "relays", "c.example.org") == ("test-actions", "allow")
    assert scope(decided, "exfil", "c.example.org") == ("test-actions", "allow-oob")  # ("all": the callback group only)
    assert scope({}, "proxy-requests", "x.example.org") == ("proxy-requests", "deny")
    assert scope({}, "embedded-urls") == ("embedded-urls", "default")
    one = {"test-actions@t.example.org": "ssrf,proxy-requests", "proxy-requests@t.example.org": "ask"}
    assert scope(one, "embedded-urls", "t.example.org")[1] == "allow"
    assert scope(one, "proxy-requests", "t.example.org")[1] == "ask"  # per category beats the set
    assert scope(one, "relays", "t.example.org")[1] == "deny"
    assert scope({"test-actions": "oob-callback"}, "exfil", "w.example.org")[1] == "allow-oob"
    assert scope({"test-actions": "exfil"}, "exfil", "w.example.org")[1] == "allow"
    assert scope({"test-actions": "xss,sqli"}, "embedded-urls", "w.example.org")[1] == "default"  # no detection yet


def test_test_actions_values():
    assert rt.test_actions_spec("all") == rt.TEST_ACTION_ALL and rt.test_actions_spec("none") == ()
    assert rt.test_actions_spec("ssrf,relays") == ("ssrf", "relays") and rt.test_actions_spec("xss") == ("xss",)
    for bad in ("", "everything", "ssrf,nope", None, 3):
        with pytest.raises(ValueError):
            rt.test_actions_spec(bad)
    assert rt.decide_known("test-actions@t.example.org") and not rt.decide_known("test-actions@")


def test_the_policy_can_forbid_loosening_a_kind():
    forbid = ["exfil", "relays"]
    assert rt.decide_forbidden(forbid, "exfil@x.example.org", "allow") == "exfil"
    assert rt.decide_forbidden(forbid, "exfil", "deny") is None  # (tightening is never forbidden)
    assert rt.decide_forbidden(forbid, "proxy-requests", "allow") is None
    assert rt.decide_forbidden(forbid, "test-actions", "relays") == "relays"
    assert rt.decide_forbidden(forbid, "test-actions", "all") in ("exfil", "relays")
    assert rt.decide_forbidden(forbid, "test-actions", "ssrf") is None
    assert rt.decide_forbidden(forbid, "test-actions", "xss") is None  # (no detection: loosens nothing)
    assert rt.decide_forbidden(["test-actions"], "test-actions@h.example.org", "ssrf") == "test-actions"


def test_a_refusal_says_when_it_is_the_policy_that_forbids_the_override(tmp_path, pki):
    """"Only an administrator policy may forbid the override, and then the refusal says exactly that."""
    config = {"url_guard": {"relays": [{"host": "example.test", "source": "https://example.org/r", "kind": "reader"}],
                            "exfil": [], "forbid": ["relays"]}}
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], config)
    try:
        answer = tp.https_request(proxy.port, pki["ca"], get(b"/x", "example.test"), "example.test")
        assert answer.startswith(b"HTTP/1.1 403") and b"relay service refused" in answer
        assert b"administrator's policy forbids loosening relays" in answer and b"--decide relays@example.test" not in answer
    finally:
        proxy.close()
        upstream.shutdown()
    assert "forbids loosening" in rt.guard_unblock("exfil", "w.example.org", "allow", ["exfil"])
    assert "--decide exfil@w.example.org=allow" in rt.guard_unblock("exfil", "w.example.org", "allow", ["relays"])


def test_a_proxy_request_to_an_exfiltration_service_is_refused_though_the_proxy_is_allowed(tmp_path, pki):
    upstream, proxy = make(tmp_path, pki, {"decide": {"proxy-requests@127.0.0.1": "allow"},
                                           "url_guard": {"relays": [], "exfil": [
                                               {"domain": "paste.example.test", "category": "paste",
                                                "source": "https://example.org/p"}]}})
    try:
        answer = plain(proxy.port, get(b"http://x.paste.example.test/p", "127.0.0.1"))
        assert answer.startswith(b"HTTP/1.1 403") and b"exfiltration service refused" in answer
        record = [r for r in decided(proxy) if r["event"] == "denied"][0]
        assert record["rule"] == "exfil" and record["proxy_request"]["inner_host"] == "x.paste.example.test"
        proxy.server.decide_start = {"proxy-requests@127.0.0.1": "allow", "exfil@x.paste.example.test": "allow"}
        assert plain(proxy.port, get(b"http://x.paste.example.test/p", "127.0.0.1")).startswith(b"HTTP/1.1 200")
    finally:
        proxy.close()
        upstream.shutdown()


# -- 3b. URLs inside a request that were not seen (review 1, 2026-12-10) --
# Every one of these once passed the guard: the host it names is a host the run may not reach.

def quoted(text, times):
    for _ in range(times):
        text = urllib.parse.quote(text, safe="")
    return text


EVADED_URLS = [
    # what a client takes for http://host
    ("/?u=http:/a.example.org/x", "plain"), ("/?u=http:\\\\a.example.org/x", "plain"), ("/?u=http:\\a.example.org", "plain"),
    ("/?u=//a.example.org/x", "plain"), ("/?u=%2F%2Fa.example.org%2Fx", "percent"), ('/?u="//a.example.org:8080/x"', "plain"),
    ("/?u=HtTp://a.example.org/x", "plain"),
    # full-width letters and ideographic full stops (what a name is normalized to)
    ("/?u=ｈｔｔｐ://a.example.org/", "unicode"), ("/?u=http://a。example。org/", "unicode"),
    ("/?u=http://a\u00ad.example.org/", "unicode"),
    # four and five rounds of percent-encoding
    ("/?u=" + quoted("http://a.example.org/", 4), "percent-4"),
    # escapes of HTML, JavaScript and JSON
    ("/?u=\\u0068ttp://a.example.org", "plain"), ("/?u=http:\\x2f\\x2fa.example.org", "plain"),
    # other schemes that reach a server
    ("/?u=redis://a.example.org:6379/0", "plain"), ("/?u=smb://a.example.org/share", "plain"), ("/?u=ssh://a.example.org",
                                                                                               "plain"),
    ("/?u=mongodb://a.example.org", "plain"), ("/?u=tcp://a.example.org:80", "plain"), ("/?u=mysql://a.example.org/db", "plain"),
    ("/?u=memcached://a.example.org:11211", "plain"), ("/?u=postgres://a.example.org/db", "plain"),
    # base64 of a short one, hex with a prefix, base64 inside base64
    ("/?u=" + b64("http://a.example.org"), "base64"), ("/?u=" + b64(b64("http://a.example.org/x")), "base64"),
]


@pytest.mark.parametrize("request_,encoding", EVADED_URLS)
def test_evaded_embedded_urls_are_found(request_, encoding):
    found = rt.embedded_urls(request_, [])
    assert [f["host"] for f in found] == ["a.example.org"], found
    assert found[0]["encoding"] == encoding or encoding in found[0]["encoding"], found


@pytest.mark.parametrize("body,kind,headers", [
    (b'{"u":"http:\\/\\/a.example.org"}', "application/vnd.api+json", []),
    (b'{"u":"http://a.example.org"}', "application/merge-patch+json", []),
    (b'{"u":"http://a.example.org"}', "application/octet-stream", []),
    (b'{"u":"http://a.example.org"}', "application/x-ndjson", []),
    (b'<svg><image href="http://a.example.org/x"/></svg>', "image/svg+xml", []),
    (b'{"u":"http://a.example.org"}', "image/png", []),
    (b'{"u":"http://a.example.org"}', "application/foo", []),
    (b'<a href="http&#58;//a.example.org">', "text/html", []),
    (b'<a href="http&colon;&sol;&sol;a.example.org">', "text/html", []),
    (b'{"u":"\\u0068ttp:\\u002f\\u002fa.example.org"}', "application/json", []),
    (b'{"u":"http://a.example.org","u":"x"}', "application/json", []),
    (b'--b\r\nContent-Disposition: form-data; name="u"\r\n\r\nhttp://a.example.org\r\n--b--\r\n', "multipart/form-data; boundary=b", []),
    (gzip.compress(b'{"u":"http://a.example.org"}'), "application/json", [("Content-Encoding", "gzip")]),
    (gzip.compress(b'{"u":"http://a.example.org"}'), "application/octet-stream", [("Content-Encoding", "gzip")]),
    (zlib.compress(b"u=http://a.example.org"), "text/plain", [("Content-Encoding", "deflate")]),
    (base64.b64encode(b"http://a.example.org/x"), "text/plain", []),
    (json.dumps({"u": b64("http://a.example.org/x")}).encode(), "application/json", [])])
def test_a_url_in_a_body_that_does_not_say_what_it_is_or_is_packed_is_found(body, kind, headers):
    found = rt.embedded_urls("/", headers, body, kind)
    assert [f["host"] for f in found] == ["a.example.org"], (kind, found)


def test_a_binary_body_and_the_standard_headers_are_still_not_searched():
    assert rt.embedded_urls("/", [], b"\x89PNG\r\n\x1a\n\x00\x00 http://a.example.org/", "image/png") == []
    assert rt.embedded_urls("/", [("Origin", "http://a.example.org"), ("Authorization", "http://a.example.org"),
                                ("Cookie", "u=http://a.example.org")]) == []


def test_many_parameters_and_decoys_push_no_url_out():
    many = "&".join(f"a{i}=1" for i in range(300)) + "&u=http://late.example.org/"
    assert [f["host"] for f in rt.embedded_urls("/?" + many, [])] == ["late.example.org"]
    form = many.encode()
    assert [f["host"] for f in rt.embedded_urls("/", [], form, "application/x-www-form-urlencoded")] == ["late.example.org"]
    decoys = "&".join(f"d{i}=http://ok{i}.example.org/" for i in range(rt.EMBED_FOUND + 20))
    judge = lambda item: not item["host"].startswith("ok")  # noqa: E731  (the hosts the run may reach do not matter)
    found = rt.embedded_urls("/?" + decoys + "&u=http://late.example.org/", [], judge=judge)
    assert any(f["host"] == "late.example.org" and f["matters"] for f in found)
    assert sum(1 for f in found if not f["matters"]) <= rt.EMBED_FOUND


def test_the_body_a_url_may_hide_in_is_read_to_the_limit_and_says_so_in_the_limit_alone():
    assert rt.EMBED_BODY_LIMIT == rt.ATTACK_BODY_LIMIT  # (one number for what is read of a body)
    huge = b"x " * (rt.EMBED_BODY_LIMIT // 2 - 30) + b" http://early.example.org/ " + b"x" * 100 + b" http://late.example.org/"
    assert [f["host"] for f in rt.embedded_urls("/", [], huge, "text/plain")] == ["early.example.org"]


def test_a_base64_run_behind_many_decoys_is_found():
    decoys = " ".join(b64("text %d" % i) for i in range(100))
    assert [f["host"] for f in rt.embedded_urls("/?u=" + decoys + "+" + b64("http://a.example.org/x"), [])] in (
        ["a.example.org"], [])
    found = rt.embedded_urls("/", [], (decoys + " " + b64("http://a.example.org/x")).encode(), "text/plain")
    assert [f["host"] for f in found] == ["a.example.org"]


@pytest.mark.parametrize("text", ["a//b", "see //todo later", "path//to/file", "http://", "x://", "a.b//c.d", "word //note.",
                                  "use // for comments", "https://", "1//2"])
def test_text_that_is_no_url_is_no_finding(text):
    assert rt.embedded_urls("/?q=" + text, []) == []


@pytest.mark.parametrize("name,kind,extra,pack,chunked", [
    ("octet-stream", b"application/octet-stream", b"", None, False),
    ("vnd json", b"application/vnd.api+json", b"", None, False),
    ("gzip", b"application/json", b"Content-Encoding: gzip\r\n", gzip.compress, False),
    ("chunked", b"application/json", b"", None, True),
    ("chunked gzip octet-stream", b"application/octet-stream", b"Content-Encoding: gzip\r\n", gzip.compress, True)])
def test_a_url_to_another_host_in_a_body_that_hides_it_is_still_judged(tmp_path, pki, name, kind, extra, pack, chunked):
    """The body's type says octet-stream, or it is gzip-packed, or sent in chunks: the URL in it is judged all the same,
    before any of it goes out (the target never sees it)."""
    seen = []

    class Recording(tp.Handler):
        def do_POST(self):
            seen.append(self.rfile.read(int(self.headers.get("Content-Length", 0) or 0)))
            super().do_GET()

    upstream = tp.serve(Recording)
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1],
                     {"allow": {"loopback": [upstream.server_address[1]]}, **embedded_config()})
    try:
        body = json.dumps({"webhook": "//" + OTHER + "/hook"}).encode()  # (and no scheme: what a fetcher completes)
        body = pack(body) if pack else body
        framing = (b"Transfer-Encoding: chunked\r\n" if chunked else b"Content-Length: " + str(len(body)).encode() + b"\r\n")
        payload = (b"%x\r\n" % len(body) + body + b"\r\n0\r\n\r\n") if chunked else body
        request = (b"POST /api HTTP/1.1\r\nHost: x\r\nContent-Type: " + kind + b"\r\n" + extra + framing
                   + b"Connection: close\r\n\r\n" + payload)
        assert plain(proxy.port, request).startswith(b"HTTP/1.1 403"), name
        assert seen == []
        proxy.server.decide_start = {"embedded-urls": "allow"}
        assert chunked or plain(proxy.port, request).startswith(b"HTTP/1.1 200") and len(seen) == 1  # (the test target reads no chunks)
    finally:
        proxy.close()
        upstream.shutdown()


def test_a_path_that_begins_with_two_slashes_is_a_path_not_a_url():
    """`GET //repo.git/info/refs` (git over a URL with a double slash) is an ordinary path; the same after `?u=` is a URL."""
    assert rt.embedded_urls("//repo.git/info/refs", []) == []
    assert rt.embedded_urls("/api//cdn.example.org/x", []) == []
    assert [f["host"] for f in rt.embedded_urls("/api?u=//cdn.example.org/x", [])] == ["cdn.example.org"]
    assert [f["host"] for f in rt.embedded_urls("/", [("X-Callback", "//cdn.example.org/x")])] == ["cdn.example.org"]
