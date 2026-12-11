"""The attack patterns in the real connection proxy: nothing is looked for without a decision, a decision per host
(--decide sqli@HOST=allow+except=destructive-sql) blocks, asks or records, a refusal names the decision that lifts it,
a live change is read by the next request, and what was found is in the connection log. Hosts are example.org and
192.0.2.x; the target here is the test server on 127.0.0.1 (the decisions are per destination host)."""
import contextlib
import gzip
import importlib.util
import json
import sys
import time
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402
from test_proxy import pki, stop_what_tests_left  # noqa: E402,F401
from test_url_guard import decided, get, make, plain  # noqa: E402

rt = tp.rt
HOST = "127.0.0.1"


class Recording(tp.Handler):
    """A target that notes what reached it, for every method."""
    seen = []

    def handle_any(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        type(self).seen.append((self.command, self.path, self.rfile.read(length) if length else b""))
        body = b"ok"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = do_DELETE = do_PUT = do_PATCH = handle_any


@pytest.fixture
def target(tmp_path, pki):
    Recording.seen = []
    made = []

    def build(config=None, asker=None):
        upstream = tp.serve(Recording)
        proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1],
                         {"allow": {"loopback": [upstream.server_address[1]]}, **(config or {})})
        if asker is not None:
            proxy.server.asker = asker
        made.append((upstream, proxy))
        return proxy
    yield build
    for upstream, proxy in made:
        with contextlib.suppress(Exception):
            proxy.close()
        upstream.shutdown()


def send(proxy, method, path, body=b"", content_type="", extra=b""):
    head = f"{method} {path} HTTP/1.1\r\nHost: {HOST}\r\n".encode()
    if body or method in ("POST", "PUT", "PATCH"):
        head += f"Content-Length: {len(body)}\r\n".encode()
    if content_type:
        head += f"Content-Type: {content_type}\r\n".encode()
    return plain(proxy.port, head + extra + b"Connection: close\r\n\r\n" + body)


def records(proxy, event):
    return [r for r in decided(proxy) if r["event"] == event]


def test_nothing_is_looked_for_without_a_decision(target):
    """An ordinary agent: its DELETE to a code host's API and the DROP TABLE in a file it commits are legitimate."""
    proxy = target()
    assert send(proxy, "DELETE", "/repos/x/y/git/refs/heads/old").startswith(b"HTTP/1.1 200")
    assert send(proxy, "PUT", "/files/a.sql", b"DROP TABLE users; <script>alert(1)</script>", "text/plain").startswith(b"HTTP/1.1 200")
    assert send(proxy, "GET", "/?q=1%27%20UNION%20SELECT%201").startswith(b"HTTP/1.1 200")
    assert len(Recording.seen) == 3
    assert all("attack_patterns" not in r for r in records(proxy, "http"))


def test_the_users_example_sql_injection_allowed_but_not_destructive_sql(target):
    proxy = target({"decide": {f"sqli@{HOST}": "allow+except=destructive-sql"}})
    assert send(proxy, "GET", "/item?id=1%27%20OR%201%3D1--%20").startswith(b"HTTP/1.1 200")
    assert send(proxy, "GET", "/item?id=1%20UNION%20SELECT%20user,pass%20FROM%20t").startswith(b"HTTP/1.1 200")
    before = len(Recording.seen)
    answer = send(proxy, "GET", "/item?id=1%3B%20DROP%20TABLE%20users--")
    assert answer.startswith(b"HTTP/1.1 403") and b"security test pattern refused" in answer
    assert b"destructive-sql (drop" in answer and f"--decide sqli@{HOST}=allow".encode() in answer
    assert b"approvals kinds RUN" in answer and b"Security test allowances" in answer
    assert len(Recording.seen) == before  # (nothing of it reached the target)
    record = records(proxy, "denied")[0]
    assert record["rule"] == "test-action" and record["ruleset"] == "url-guard"
    found = record["attack_patterns"]
    assert found["action"] == "block" and found["host"] == HOST and found["found"][0]["label"] == "drop"
    assert found["found"][0]["where"] == "query" and found["found"][0]["param"] == "id"
    assert found["found"][0]["decided"] == f"sqli@{HOST}" and found["found"][0]["lift"] == "sqli"
    assert "DROP TABLE" in found["found"][0]["excerpt"] and len(found["found"][0]["excerpt"]) <= rt.ATTACK_EXCERPT


def test_a_body_is_judged_before_any_of_it_goes_out(target):
    proxy = target({"decide": {"destructive-sql": "block"}})
    body = json.dumps({"q": "x", "note": {"sql": "1; DELETE FROM accounts"}}).encode()
    answer = send(proxy, "POST", "/api", body, "application/json")
    assert answer.startswith(b"HTTP/1.1 403") and Recording.seen == []
    assert f"--decide destructive-sql@{HOST}=allow".encode() in answer
    assert records(proxy, "denied")[0]["attack_patterns"]["found"][0]["where"] == "body"
    assert send(proxy, "POST", "/api", b'{"q": "a harmless text"}', "application/json").startswith(b"HTTP/1.1 200")


def test_report_lets_it_pass_and_records_it(target):
    proxy = target({"decide": {"xss": "report"}})
    assert send(proxy, "GET", "/s?q=%3Cscript%3Ealert(1)%3C%2Fscript%3E").startswith(b"HTTP/1.1 200")
    found = records(proxy, "http")[0]["attack_patterns"]
    assert found["action"] == "report" and found["found"][0]["category"] == "xss"
    assert found["found"][0]["encoding"] == "percent" and found["decided"] == ["xss"]


def test_a_decision_for_another_host_looks_at_nothing(target):
    proxy = target({"decide": {"sqli@other.example.org": "block"}})
    assert send(proxy, "GET", "/?q=1%20UNION%20SELECT%201").startswith(b"HTTP/1.1 200")


def test_destructive_http_is_asked_about_and_the_answer_decides(target):
    asked = []

    def asker(kind, details):
        asked.append(details)
        return {"decision": "deny" if len(asked) == 1 else "allow", "scope": "once", "reason": "answered"}
    proxy = target({"decide": {"destructive-http": "ask"}}, asker)
    answer = send(proxy, "DELETE", "/api/items/5")
    assert answer.startswith(b"HTTP/1.1 403") and Recording.seen == []
    details = asked[0]
    assert details["category"] == "destructive-http" and details["rule"] == "test-action"
    assert details["guard"]["allow"] == f"--decide destructive-http@{HOST}=allow" and details["guard"]["inner"] == "destructive-http:delete"
    assert send(proxy, "DELETE", "/api/items/5").startswith(b"HTTP/1.1 200")
    assert Recording.seen == [("DELETE", "/api/items/5", b"")]
    assert send(proxy, "GET", "/api/items/5").startswith(b"HTTP/1.1 200")  # (a GET is no finding)
    approval = [r for r in records(proxy, "http") if r["method"] == "DELETE"][0]["attack_patterns"]
    assert approval["action"] == "ask" and approval["approval"]["decision"] == "allow"


def test_ask_without_anyone_to_ask_refuses_and_says_how_to_lift_it(target):
    proxy = target({"decide": {"destructive-http": "ask"}})
    answer = send(proxy, "PUT", "/a", b"x", "text/plain")
    assert answer.startswith(b"HTTP/1.1 403") and f"destructive-http@{HOST}=allow".encode() in answer


def test_allow_labels_let_some_methods_pass(target):
    proxy = target({"decide": {"destructive-http": "block+allow=put,patch"}})
    assert send(proxy, "PUT", "/a", b"x", "text/plain").startswith(b"HTTP/1.1 200")
    assert send(proxy, "PATCH", "/a", b"x", "text/plain").startswith(b"HTTP/1.1 200")
    assert send(proxy, "DELETE", "/a").startswith(b"HTTP/1.1 403")
    assert send(proxy, "POST", "/api/users/5/delete", b"", "text/plain").startswith(b"HTTP/1.1 403")
    assert send(proxy, "GET", "/x", extra=b"X-HTTP-Method-Override: DELETE\r\n").startswith(b"HTTP/1.1 403")  # (the override counts, whatever the method)
    assert send(proxy, "POST", "/x", extra=b"X-HTTP-Method-Override: DELETE\r\n").startswith(b"HTTP/1.1 403")


def test_a_live_change_is_read_by_the_next_request_and_lifts_it(target, tmp_path):
    proxy = target({"decide": {f"sqli@{HOST}": "allow+except=destructive-sql"}})
    request = ("GET", "/?id=1%3B%20DROP%20TABLE%20users--")
    assert send(proxy, *request).startswith(b"HTTP/1.1 403")
    # the supervisor's file (what `approvals kinds RUN sqli@HOST=allow` writes): the exception goes with the plain allow
    rt.write_decisions(proxy.server.run_dir, {f"sqli@{HOST}": "allow"})
    assert send(proxy, *request).startswith(b"HTTP/1.1 200")
    rt.write_decisions(proxy.server.run_dir, {f"sqli@{HOST}": "allow+except=destructive-sql:ask"})
    assert send(proxy, *request).startswith(b"HTTP/1.1 403")  # (nobody to ask: refused, naming the way out)
    rt.write_decisions(proxy.server.run_dir, {f"sqli@{HOST}": "allow+except=destructive-sql", f"destructive-sql@{HOST}": "allow"})
    assert send(proxy, *request).startswith(b"HTTP/1.1 200")  # (the sub-rule's own category lifts it alone)


def test_test_actions_switch_the_injection_categories_on_as_report(target):
    proxy = target({"decide": {"test-actions": "all"}})
    assert send(proxy, "GET", "/?f=../../etc/passwd").startswith(b"HTTP/1.1 200")
    found = records(proxy, "http")[0]["attack_patterns"]
    assert found["action"] == "report" and {i["label"] for i in found["found"]} >= {"dot-dot", "sensitive-file"}
    assert send(proxy, "DELETE", "/a").startswith(b"HTTP/1.1 200")  # (destructive-http is named on purpose, not part of all)
    assert "attack_patterns" not in [r for r in records(proxy, "http") if r["method"] == "DELETE"][0]


def test_the_runs_model_provider_is_not_looked_at(target):
    proxy = target({"decide": {"destructive-sql": "block"}, "providers": [HOST]})
    assert send(proxy, "POST", "/v1/messages", b'{"text": "DROP TABLE users"}', "application/json").startswith(b"HTTP/1.1 200")


def test_an_administrators_policy_that_forbids_loosening_is_said(target):
    proxy = target({"decide": {"destructive-sql": "block"}, "url_guard": {"forbid": ["destructive-sql"]}})
    answer = send(proxy, "GET", "/?q=1%3BDROP%20TABLE%20t")
    assert answer.startswith(b"HTTP/1.1 403") and b"forbids loosening destructive-sql (forbid_decide)" in answer
    assert b"--decide" not in answer and b"only the administrator" in answer


def test_cookies_headers_and_a_form_body_are_looked_at(target):
    proxy = target({"decide": {"command-injection": "block"}})
    assert send(proxy, "GET", "/", extra=b"Cookie: a=1; b=%3Bwhoami\r\n").startswith(b"HTTP/1.1 403")
    assert send(proxy, "GET", "/", extra=b"X-Forwarded-For: 1.2.3.4;id\r\n").startswith(b"HTTP/1.1 403")
    assert send(proxy, "POST", "/", b"host=127.0.0.1%3B+cat+%2Fetc%2Fpasswd", "application/x-www-form-urlencoded").startswith(
        b"HTTP/1.1 403")
    assert send(proxy, "POST", "/", b"host=127.0.0.1&n=2", "application/x-www-form-urlencoded").startswith(b"HTTP/1.1 200")


def test_a_big_body_costs_a_stated_time_not_more(target):
    proxy = target({"decide": {"xss": "block", "sqli": "block", "path-traversal": "block", "command-injection": "block",
                               "destructive-sql": "block", "destructive-http": "block"}})
    body = (b"lorem ipsum dolor sit amet, consectetur; adipiscing elit - sed do eiusmod " * 14000)[:1_000_000]
    started = time.monotonic()
    answer = send(proxy, "POST", "/upload", body, "text/plain")
    took = time.monotonic() - started
    assert answer.startswith(b"HTTP/1.1 200"), answer[:200]  # (a POST to /upload, plain prose: no finding)
    assert took < 3.0, took


def test_what_was_found_is_on_the_activity_page_as_its_own_event(tmp_path):
    """The connection log's records with attack_patterns: each is an event of its own (a refusal, a recorded request),
    never counted with the target's other requests."""
    root = Path(tp.__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("sandbox_activity_attack", root / "sandbox/activity.py")
    activity = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(activity)
    found = {"found": [{"category": "sqli", "label": "tautology", "where": "query", "param": "id", "encoding": "percent",
                        "excerpt": "' OR 1=1", "action": "report", "lift": "sqli", "decided": "sqli@app.example.org"}],
             "count": 1, "host": "app.example.org", "decided": ["sqli@app.example.org"], "action": "report"}
    refused = {**found, "action": "block", "found": [{**found["found"][0], "category": "destructive-sql", "label": "drop",
                                                      "action": "block"}]}
    lines = [{"time": "2026-12-10T10:00:00Z", "event": "http", "method": "GET", "url": "http://app.example.org/a?id=1",
              "status": 200, "attack_patterns": found},
             {"time": "2026-12-10T10:00:01Z", "event": "http", "method": "GET", "url": "http://app.example.org/a?id=2",
              "status": 200, "attack_patterns": found},
             {"time": "2026-12-10T10:00:02Z", "event": "denied", "method": "GET", "url": "http://app.example.org/a?id=3",
              "reason": "security test pattern refused: ...", "rule": "test-action", "ruleset": "url-guard",
              "attack_patterns": refused}]
    (tmp_path / "connections-x.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
    shown = activity.Connections(tmp_path, "connections-x.jsonl").poll([1 << 20], time.time(), final=True)
    texts = [event["summary"] for event in shown]
    assert len(texts) == 3 and texts[0].startswith("security test pattern recorded: GET http://app.example.org/a?id=1")
    assert "(sqli tautology)" in texts[0] and texts[2].startswith("security test pattern REFUSED")
    assert "destructive-sql drop" in texts[2]
    details = [event["details"] for event in shown]
    assert details[2]["verdict"] == "denied" and details[0]["verdict"] == "allowed"
    assert details[0]["attack_patterns"]["found"][0]["excerpt"] == "' OR 1=1"


# -- what a test sends to get past the proxy's reading of a body (review 1, 2026-12-10) --

def raw(proxy, method, path, body, content_type, extra=b"", chunked=False):
    """A request as a client that builds its framing itself sends it (chunks, a packed body); the answer."""
    framing = b"Transfer-Encoding: chunked\r\n" if chunked else b"Content-Length: " + str(len(body)).encode() + b"\r\n"
    payload = b"".join(b"%x\r\n" % len(piece) + piece + b"\r\n" for piece in (body[:5], body[5:]) if piece) + b"0\r\n\r\n" \
        if chunked else body
    head = f"{method} {path} HTTP/1.1\r\nHost: {HOST}\r\nContent-Type: {content_type}\r\n".encode()
    return plain(proxy.port, head + extra + framing + b"Connection: close\r\n\r\n" + payload)


@pytest.mark.parametrize("name,content_type,extra,pack,chunked", [
    ("chunked", "application/json", b"", None, True),
    ("gzip", "application/json", b"Content-Encoding: gzip\r\n", gzip.compress, False),
    ("gzip in chunks", "application/json", b"Content-Encoding: gzip\r\n", gzip.compress, True),
    ("octet-stream", "application/octet-stream", b"", None, False),
    ("vnd json in chunks", "application/vnd.api+json", b"", None, True),
    ("deflate", "text/plain", b"Content-Encoding: deflate\r\n", zlib.compress, False)])
def test_destructive_sql_in_a_body_that_is_chunked_packed_or_mislabeled_is_refused(target, name, content_type, extra, pack, chunked):
    """The pentest preset's own rule: destructive SQL is blocked while sqli is allowed - in whatever way the body comes."""
    proxy = target({"decide": {f"sqli@{HOST}": "allow+except=destructive-sql", f"destructive-sql@{HOST}": "block"}})
    body = json.dumps({"q": "1; DROP TABLE users--"}).encode()
    answer = raw(proxy, "POST", "/api", pack(body) if pack else body, content_type, extra, chunked)
    assert answer.startswith(b"HTTP/1.1 403") and b"destructive-sql (drop" in answer, (name, answer[:200])
    assert Recording.seen == []
    plain_body = json.dumps({"q": "1 OR 1=1"}).encode()  # (sqli itself passes; the test target reads no chunks)
    assert chunked or raw(proxy, "POST", "/api", pack(plain_body) if pack else plain_body, content_type, extra).startswith(
        b"HTTP/1.1 200")


def test_destructive_commands_hidden_by_the_shell_are_refused(target):
    proxy = target({"decide": {f"command-injection@{HOST}": "allow+except=destructive-commands"}})
    for payload in ("x; r''m -rf /", "x;rm${IFS}-rf${IFS}/", "x;$'\\x72m' -rf /", "x; find / -delete", "x\nrm\t-rf\t/"):
        answer = send(proxy, "POST", "/", ("cmd=" + payload.replace("\n", "%0a").replace("\t", "%09").replace(";", "%3B")
                                            .replace("$", "%24").replace("'", "%27")).encode(), "application/x-www-form-urlencoded")
        assert answer.startswith(b"HTTP/1.1 403") and b"destructive-commands" in answer, (payload, answer[:200])
    assert send(proxy, "POST", "/", b"cmd=%3Bid", "application/x-www-form-urlencoded").startswith(b"HTTP/1.1 200")
    assert send(proxy, "POST", "/", b"cmd=ls+-la+%2Ftmp", "application/x-www-form-urlencoded").startswith(b"HTTP/1.1 200")


@pytest.mark.parametrize("name,body,content_type,extra", [
    ("form _method", b"_method=DELETE&id=5", "application/x-www-form-urlencoded", b""),
    ("json _method", b'{"_method": "DELETE"}', "application/json", b""),
    ("gzip _method", gzip.compress(b"_method=DELETE"), "application/x-www-form-urlencoded", b"Content-Encoding: gzip\r\n"),
    ("action=delete", b"action=delete&id=5", "application/x-www-form-urlencoded", b"")])
def test_a_delete_asked_through_a_post_body_is_asked_about(target, name, body, content_type, extra):
    asked = []

    def asker(kind, details):
        asked.append(details)
        return {"decision": "deny", "scope": "once", "reason": "answered"}
    proxy = target({"decide": {"destructive-http": "ask"}}, asker)
    answer = raw(proxy, "POST", "/api/items", body, content_type, extra)
    assert answer.startswith(b"HTTP/1.1 403") and Recording.seen == [] and len(asked) == 1, (name, answer[:200])
    assert asked[0]["guard"]["inner"].startswith("destructive-http:")
    assert raw(proxy, "POST", "/api/items", b"name=x", "application/x-www-form-urlencoded").startswith(b"HTTP/1.1 200")


def test_a_big_binary_upload_is_not_held_for_a_search(target):
    """A body of a type that says nothing is looked at only as far as to see it is not text; the upload goes on."""
    proxy = target({"decide": {"destructive-sql": "block", "xss": "block", "sqli": "block", "path-traversal": "block",
                               "command-injection": "block", "destructive-http": "ask"}})
    body = bytes(range(256)) * 4096  # 1 MiB of binary
    started = time.monotonic()
    answer = send(proxy, "POST", "/upload", body, "application/octet-stream")
    assert answer.startswith(b"HTTP/1.1 200") and Recording.seen[-1][2] == body
    assert time.monotonic() - started < 3.0
