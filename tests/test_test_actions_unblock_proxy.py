"""Review 3 of the test actions (2026-12-10), through the real proxy: the way a refusal names is followed (the live file
the supervisor writes), and the next request passes. Hosts are example.org / 192.0.2.x; the target is the test server."""
import contextlib
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402
from test_attack_patterns_proxy import HOST as TARGET, Recording, send, target  # noqa: E402,F401
from test_proxy import pki, stop_what_tests_left  # noqa: E402,F401
from test_url_guard import INNER, OTHER, decided, get, make, plain  # noqa: E402

rt = tp.rt

WORDS = r"((?:[a-z-]+(?:@[\w.:-]+)?=[\w+=:,-]+(?:, )?)+)"
DECIDE_WORDS = re.compile(r"--decide " + WORDS)
KINDS_WORDS = re.compile(r"approvals kinds RUN " + WORDS)


def named_ways(text):
    """([start words], [live words]) a refusal's TEXT names, each as "key=value"."""
    text = text.decode() if isinstance(text, bytes) else text
    starts, lives = DECIDE_WORDS.findall(text), KINDS_WORDS.findall(text)
    assert starts and lives, text
    return [w.strip(", ") for w in starts[0].split(", ")], [w.strip(", ") for w in lives[0].split(", ")]


def follow(proxy, answer, decided_now=None):
    """Set live (the supervisor's file the proxy reads on its next request) what the refusal ANSWER names."""
    starts, lives = named_ways(answer)
    assert starts == lives, (starts, lives)
    now = dict(decided_now or {})
    for word in starts:
        key, _, value = word.partition("=")
        assert rt.decide_known(key) and rt.decide_value_ok(rt.decide_split(key)[0], value), word
        now[key] = value
    rt.write_decisions(proxy.server.run_dir, now)
    return now


def test_a_proxy_request_to_a_host_the_run_may_not_reach_names_a_value_that_passes_it(tmp_path, pki):
    """allow-inner does not pass an inner host the run may not reach: naming it was a dead end."""
    upstream, proxy = make(tmp_path, pki)
    try:
        request = get(b"http://" + OTHER.encode() + b"/x", "127.0.0.1")
        answer = plain(proxy.port, request)
        assert answer.startswith(b"HTTP/1.1 403")
        follow(proxy, answer)
        assert plain(proxy.port, request).startswith(b"HTTP/1.1 200"), answer
    finally:
        proxy.close()
        upstream.shutdown()


def test_a_proxy_request_refused_after_allow_inner_still_names_a_way(tmp_path, pki):
    upstream, proxy = make(tmp_path, pki, {"decide": {"proxy-requests@127.0.0.1": "allow-inner"}})
    try:
        request = get(b"http://" + OTHER.encode() + b"/x", "127.0.0.1")
        answer = plain(proxy.port, request)
        assert answer.startswith(b"HTTP/1.1 403")
        follow(proxy, answer, {"proxy-requests@127.0.0.1": "allow-inner"})
        assert plain(proxy.port, request).startswith(b"HTTP/1.1 200"), answer
    finally:
        proxy.close()
        upstream.shutdown()


def test_a_proxy_request_to_a_reachable_host_names_allow_inner(tmp_path, pki):
    upstream, proxy = make(tmp_path, pki)
    try:
        request = get(b"http://" + INNER.encode() + b"/x", "127.0.0.1")
        answer = plain(proxy.port, request)
        assert b"proxy-requests@127.0.0.1=allow-inner" in answer
        follow(proxy, answer)
        assert plain(proxy.port, request).startswith(b"HTTP/1.1 200")
    finally:
        proxy.close()
        upstream.shutdown()


def test_a_proxy_request_that_was_asked_about_and_denied_still_says_how_to_lift_it(tmp_path, pki):
    upstream, proxy = make(tmp_path, pki, {"decide": {"proxy-requests@127.0.0.1": "ask"}},
                           lambda kind, details: {"decision": "deny", "scope": "once", "reason": "answered"})
    try:
        request = get(b"http://" + OTHER.encode() + b"/x", "127.0.0.1")
        answer = plain(proxy.port, request)
        assert answer.startswith(b"HTTP/1.1 403") and b"not approved" in answer
        follow(proxy, answer, {"proxy-requests@127.0.0.1": "ask"})
        assert plain(proxy.port, request).startswith(b"HTTP/1.1 200")
    finally:
        proxy.close()
        upstream.shutdown()


@pytest.mark.parametrize("decide", [{}, {"embedded-urls": "ask"}, {"embedded-urls": "block"},
                                    {"test-actions@127.0.0.1": "none", "embedded-urls": "block"}])
def test_an_embedded_url_refusal_names_the_decision_that_passes_it(tmp_path, pki, decide):
    config = {"url_guard": {"names": [], "wildcards": [], "strict": True}, "decide": decide}
    upstream, proxy = make(tmp_path, pki, config)
    try:
        request = get(b"/p?u=http://" + OTHER.encode() + b"/a")
        answer = plain(proxy.port, request)
        assert answer.startswith(b"HTTP/1.1 403"), answer
        follow(proxy, answer, decide)
        assert plain(proxy.port, request).startswith(b"HTTP/1.1 200")
    finally:
        proxy.close()
        upstream.shutdown()


RELAY = {"host": "example.test", "source": "https://example.org/r", "kind": "reader"}


@pytest.mark.parametrize("decide", [{}, {"relays": "deny"}, {"relays@example.test": "deny", "relays": "allow"}])
def test_a_relay_refusal_names_the_decision_that_passes_it(tmp_path, pki, decide):
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], {"url_guard": {"relays": [RELAY], "exfil": []},
                                                                 "decide": decide})
    try:
        answer = tp.https_request(proxy.port, pki["ca"], get(b"/x", "example.test"), "example.test")
        assert answer.startswith(b"HTTP/1.1 403"), answer
        follow(proxy, answer, decide)
        assert tp.https_request(proxy.port, pki["ca"], get(b"/x", "example.test"), "example.test").startswith(
            b"HTTP/1.1 200")
    finally:
        proxy.close()
        upstream.shutdown()


@pytest.mark.parametrize("category,value", [("paste", "allow"), ("oob-callback", "allow-oob")])
def test_an_exfil_refusal_in_the_log_names_the_decision_that_passes_it(tmp_path, pki, category, value):
    config = {"url_guard": {"relays": [], "exfil": [{"host": "example.test", "category": category,
                                                      "source": "https://example.org/p"}]}}
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], config)
    try:
        with contextlib.suppress(Exception):
            tp.https_request(proxy.port, pki["ca"], get(b"/x", "example.test"), "example.test")
        record = [r for r in proxy.records(wait=2.0, until=lambda r: r.get("event") == "denied")
                  if r.get("event") == "denied"][0]
        assert f"--decide exfil@example.test={value}" in record["reason"]
        follow(proxy, record["reason"])
        assert tp.https_request(proxy.port, pki["ca"], get(b"/x", "example.test"), "example.test").startswith(
            b"HTTP/1.1 200")
    finally:
        proxy.close()
        upstream.shutdown()


PAYLOADS = {
    "xss": ("GET", "/?q=%3Cscript%3Ealert(1)%3C%2Fscript%3E", b""),
    "sqli": ("GET", "/?id=1%27%20OR%201%3D1--%20", b""),
    "path-traversal": ("GET", "/?f=../../etc/passwd", b""),
    "command-injection": ("GET", "/?h=1%3Bcat%20%2Fetc%2Fpasswd", b""),
    "destructive-http": ("DELETE", "/api/items/5", b""),
    "destructive-sql": ("GET", "/?id=1%3B%20DROP%20TABLE%20users--", b""),
}


@pytest.mark.parametrize("category", rt.ATTACK_CATEGORIES)
@pytest.mark.parametrize("base", ["block", "ask"])
def test_every_attack_refusal_names_the_decision_that_passes_it(target, category, base):
    method, path, body = PAYLOADS[category]
    config = {"decide": {category: base}}
    proxy = target(config, (lambda kind, details: {"decision": "deny", "scope": "once", "reason": "answered"})
                   if base == "ask" else None)
    answer = send(proxy, method, path, body)
    assert answer.startswith(b"HTTP/1.1 403"), answer
    follow(proxy, answer, config["decide"])
    assert send(proxy, method, path, body).startswith(b"HTTP/1.1 200")


@pytest.mark.parametrize("held_by,sub", [
    ({f"sqli@{TARGET}": "allow+except=destructive-sql"}, "sqli"),
    ({f"sqli@{TARGET}": "allow+except=destructive-sql:ask"}, "sqli"),
    ({"sqli": "allow+except=destructive-sql"}, "sqli"),
    ({"sqli": "allow+except=destructive-sql", "test-actions": "all"}, "sqli"),
    ({"sqli": "allow+except=destructive-sql", "destructive-sql": "block"}, "destructive-sql"),
    ({"sqli": "allow+except=destructive-sql", f"destructive-sql@{TARGET}": "block+allow=update"}, "destructive-sql"),
    ({"command-injection": "allow+except=destructive-commands"}, "command-injection")])
def test_a_sub_rule_refusal_names_a_decision_that_passes_it(target, held_by, sub):
    path = "/?h=1%3B%20rm%20-rf%20%2F" if sub == "command-injection" else PAYLOADS["destructive-sql"][1]
    proxy = target({"decide": held_by})
    answer = send(proxy, "GET", path)
    assert answer.startswith(b"HTTP/1.1 403"), answer
    follow(proxy, answer, held_by)
    assert send(proxy, "GET", path).startswith(b"HTTP/1.1 200")


def test_lifting_destructive_sql_leaves_sqli_where_it_was(target):
    """sqli stays allow+except=destructive-sql for the injection itself: the destructive-sql decision of its own lifts the
    sub-rule alone."""
    decided_now = {f"sqli@{TARGET}": "allow+except=destructive-sql"}
    proxy = target({"decide": decided_now})
    assert send(proxy, "GET", PAYLOADS["destructive-sql"][1]).startswith(b"HTTP/1.1 403")
    rt.write_decisions(proxy.server.run_dir, {**decided_now, f"destructive-sql@{TARGET}": "allow"})
    assert send(proxy, "GET", PAYLOADS["destructive-sql"][1]).startswith(b"HTTP/1.1 200")
    assert send(proxy, "GET", PAYLOADS["sqli"][1]).startswith(b"HTTP/1.1 200")


@pytest.mark.parametrize("host", ["juice-shop", "localhost", "my_app", "web_1.lab_net", "2001:db8::1", "192.0.2.5",
                                  "app.example.org"])
def test_every_host_a_lab_target_can_have_can_be_named_by_a_decision_and_by_the_blocked_list(host):
    """A security test's target is often a single label (a container's name), has an underscore (a compose service) or is an
    IPv6 address: the decision names it, the refusal's advice parses, and the Blocked list's "Allow this..." exists."""
    from test_decide_approvals import ap
    assert rt.decide_host(host) == host and rt.decide_known(f"sqli@{host}") and rt.decide_known(f"test-actions@{host}")
    assert rt.decide_value_ok("sqli", "allow") and rt.decide_settings({f"destructive-sql@{host}": "block"})
    url_host = f"[{host}]" if ":" in host else host
    found = ap.guard_decision("test-action", {"url": f"http://{url_host}:3000/x", "attack_patterns": {
        "found": [{"lift": "sqli", "action": "block"}]}})
    assert found and found["key"] == f"sqli@{host}" and found["command"].endswith(f"sqli@{host}=allow")
    words = rt.attack_unblock([{"lift": "sqli", "action": "block"}], host)
    assert DECIDE_WORDS.search(words).group(1).startswith(f"sqli@{host}=allow")
    for bad in ("2001:DB8::1", "2001:db8:0::1", "my app", "a.b.", "[::1]"):
        assert not rt.decide_known(f"sqli@{bad}"), bad


def test_the_blocked_list_and_the_question_offer_allow_for_an_inner_host_the_run_may_not_reach(tmp_path, pki):
    """The Blocked list's "Allow this..." and the question's buttons name the value the proxy accepts for that request."""
    from test_decide_approvals import ap
    from test_url_guard_approvals import guard_question
    record = {"url": "http://127.0.0.1/", "proxy_request": {"inner_host": OTHER, "reachable": False}}
    found = ap.guard_decision("proxy-request", record)
    assert found["value"] == "allow" and found["key"] == "proxy-requests@127.0.0.1"
    assert ap.guard_decision("proxy-request", {**record, "proxy_request": {"inner_host": INNER, "reachable": True}})["value"] \
        == "allow-inner"
    question = {"kind": "http", **guard_question("proxy-requests", "proxy-request", "127.0.0.1", OTHER)}
    question["guard"] = {**question["guard"], "reachable": "no"}
    assert ap.guard_value(question, "proxy-requests", "allow") == "allow"
    assert ap.guard_key(question) == ("proxy-requests@127.0.0.1", "allow")
    question["guard"] = {**question["guard"], "reachable": "yes"}
    assert ap.guard_value(question, "proxy-requests", "allow") == "allow-inner"
    # and the proxy's own record carries it for the Blocked list
    upstream, proxy = make(tmp_path, pki)
    try:
        plain(proxy.port, get(b"http://" + OTHER.encode() + b"/x", "127.0.0.1"))
        refused = [r for r in decided(proxy) if r["event"] == "denied"][0]
        assert refused["proxy_request"]["reachable"] is False
        assert ap.guard_decision("proxy-request", refused)["value"] == "allow"
    finally:
        proxy.close()
        upstream.shutdown()
