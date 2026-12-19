"""The views of a recorded request (request_view.py): as recorded, as the agent sent it, as the proxy forwarded it.

The proxy keeps the minimal difference it applied to a request (request.changes for the body, request.header_changes for
the headers; the LLM traffic log's "changes") and never a secret value: the records can show the request as the agent
sent it (none of sandbox-ai's own fields, none of what the proxy added or changed) and as it went on (the changes named).
User, 2026-12-10: "NUR der tatsaechlich geschickte Traffic". Every key here is assembled at run time and worthless."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_llm_traffic as tl  # noqa: E402
import test_spend as ts  # noqa: E402
from test_proxy import pki  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
rt = ts.rt
views = None


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


views = load("sandbox_request_view_t", "request_view.py")
logs = load("sandbox_logs_request_view", "logs.py")
traffic_cli = load("sandbox_llm_traffic_request_view", "llm_traffic.py")
REAL_KEY = "mk-" + "REAL0123456789abcdefXYZ"
PLACEHOLDER = "sandbox-ai-placeholder-0002"
AGENT = {"model": "m", "stream": True, "max_tokens": "256", "messages": [{"role": "user", "content": "hi"}]}


# -- the pieces ----------------------------------------------------------------------------------------------------

def test_a_body_that_differs_names_the_fields_the_proxy_added_changed_and_took_out():
    before = json.dumps({"model": "m", "temperature": 0.1, "tools": [1], "stream": True}).encode()
    after = json.dumps({"model": "m", "temperature": 0.7, "stream": True,
                        "stream_options": {"include_usage": True}}).encode()
    changes = rt.body_changes(before, after, lambda field: "budget" if field.startswith("stream_options") else None)
    assert changes == [{"field": "stream_options", "to": {"include_usage": True}, "why": "budget"},
                       {"field": "temperature", "from": 0.1, "to": 0.7, "why": "proxy"},
                       {"field": "tools", "from": [1], "why": "proxy"}]
    assert rt.body_changes(before, before) == [] and rt.body_changes(b"a", b"a") == []
    assert rt.body_changes(b"not json", b"also not")[0]["field"] == "(body)"


def test_a_nested_field_is_named_by_its_path_and_a_long_value_by_its_size():
    before = json.dumps({"extra": {"a": 1, "b": 2}, "big": "x"}).encode()
    after = json.dumps({"extra": {"a": 1, "b": 3}, "big": "y" * 9000}).encode()
    found = {c["field"]: c for c in rt.body_changes(before, after)}
    assert found["extra.b"] == {"field": "extra.b", "from": 2, "to": 3, "why": "proxy"}
    assert found["big"]["to"]["size"] > 9000 and "too long" in found["big"]["to"]["note"]


def test_sent_body_keeps_what_the_agent_sent_while_the_proxy_rewrites_it():
    body = json.dumps(AGENT).encode()
    sent = rt.SentBody()
    parts = sent.watch(iter([(body, body)]))
    head, rewritten, added = rt.spend_include_usage(b"POST /v1/chat/completions HTTP/1.1\r\nContent-Length: %d\r\n\r\n"
                                                    % len(body), parts, [("Content-Type", "application/json")])
    assert added
    forwarded = rt.Capture(rt.CHANGES_BODY_LIMIT)
    for _, payload in rewritten:
        forwarded.add(payload)
    assert sent.changes(forwarded, rt.change_reasons({"spend_include_usage": True})) == [
        {"field": "stream_options", "to": {"include_usage": True}, "why": "budget"}]
    # a body over the limit is none to compare; an unchanged one has no changes
    big = rt.SentBody()
    list(big.watch(iter([(b"x", b"x" * (rt.CHANGES_BODY_LIMIT + 1))])))
    assert big.over and big.changes(forwarded) == []
    same = rt.SentBody()
    list(same.watch(iter([(body, body)])))
    whole = rt.Capture(rt.CHANGES_BODY_LIMIT)
    whole.add(body)
    assert same.changes(whole) == []


@pytest.mark.parametrize("redact", [True, False])
def test_header_changes_name_what_the_proxy_put_in_and_a_logins_value_only_without_redaction(redact):
    agent = [["Host", "example.test"], ["Authorization", f"Bearer {PLACEHOLDER}"], ["Accept-Encoding", "br"]]
    head = (f"POST / HTTP/1.1\r\nHost: example.test\r\nAuthorization: Bearer {REAL_KEY}\r\nAccept-Encoding: identity\r\n"
            "X-Added: yes\r\nContent-Length: 4\r\n\r\n").encode()
    before = rt.ACTIVITY_REDACTION["on"]
    rt.set_activity_redaction(redact)
    try:
        found = rt.header_changes(agent, head)
    finally:
        rt.set_activity_redaction(before)
    shown = ("[redacted]", "[redacted]") if redact else (f"Bearer {PLACEHOLDER}", f"Bearer {REAL_KEY}")
    assert found == [{"header": "Authorization", "change": "changed", "from": shown[0], "to": shown[1]},
                     {"header": "X-Added", "change": "added", "to": "yes"}]
    assert (REAL_KEY not in json.dumps(found)) is redact and rt.header_changes(agent, b"garbled") == []


# -- the views of a record -----------------------------------------------------------------------------------------

def connection_record(**more):
    """A record of the connection log as the proxy writes it for AGENT's request with the budget's include_usage added."""
    forwarded = {**AGENT, "stream_options": {"include_usage": True}}
    text = json.dumps(forwarded)
    return {"time": "2026-12-10T10:00:00Z", "connection": 3, "destination": "203.0.113.5:443", "host": "api.example",
            "event": "http", "method": "POST", "url": "https://api.example/v1/chat/completions",
            "decision": "allow", "rule": "(llm)", "process": {"pid": 7}, "spend_include_usage": True,
            "llm_params": {"temperature": 0.7}, "api_keys": ["melious"],
            "request": {"headers": [["Authorization", "[redacted]"], ["Content-Type", "application/json"]],
                        "body": {"size": len(text), "truncated": False, "text": text},
                        "changes": [{"field": "stream_options", "to": {"include_usage": True}, "why": "budget"}],
                        "header_changes": [{"header": "Authorization", "change": "changed", "from": "[redacted]",
                                            "to": "[redacted]"}]},
            "status": 200, "response": {"headers": [], "body": {"size": 2, "text": "{}"}}, "ms": 12, **more}


def test_as_sent_shows_the_agents_request_without_the_addition_nor_sandbox_ai_s_fields():
    record = connection_record()
    shown = views.view(record, "sent")
    assert json.loads(shown["request"]["body"]["text"]) == AGENT  # no stream_options
    assert shown["request"]["body"]["size"] == len(shown["request"]["body"]["text"])
    assert shown["request"]["headers"] == record["request"]["headers"]
    for field in ("rule", "decision", "process", "spend_include_usage", "llm_params", "api_keys", "connection", "ms",
                  "response", "destination"):
        assert field not in shown  # sandbox-ai's own fields, and the answer
    assert shown["method"] == "POST" and shown["url"] == record["url"] and shown["view"] == "sent"
    assert "proxy_changes" not in shown and "proxy_headers" not in shown


def test_as_forwarded_keeps_the_body_that_went_on_and_names_what_the_proxy_did():
    shown = views.view(connection_record(), "upstream")
    assert json.loads(shown["request"]["body"]["text"])["stream_options"] == {"include_usage": True}
    assert shown["proxy_changes"] == [{"field": "stream_options", "to": {"include_usage": True}, "why": "budget"}]
    assert shown["proxy_headers"][0]["header"] == "Authorization" and "rule" not in shown


def test_the_views_never_hold_a_logins_value_and_recorded_is_the_record():
    record = connection_record()
    assert views.view(record, "recorded") == record == views.view(record, None) or views.check_mode(None) == "recorded"
    for mode in views.MODES:
        text = json.dumps(views.view(record, mode))
        assert REAL_KEY not in text and "Bearer" not in text
    with pytest.raises(ValueError):
        views.check_mode("nonsense")


def test_a_record_that_keeps_no_changes_says_so_and_a_cut_body_is_not_undone():
    old = connection_record()
    del old["request"]["changes"], old["request"]["header_changes"]
    assert "keeps no changes" in views.view(old, "sent")["note"]
    cut = connection_record()
    cut["request"]["body"]["truncated"] = True
    assert "not shown whole" in views.view(cut, "sent")["note"]
    plain = {"time": "t", "method": "GET", "url": "https://x/", "event": "http", "request": {"headers": [], "body": None}}
    assert "note" not in views.view(plain, "sent")


def test_an_added_field_a_changed_one_and_a_removed_one_are_undone():
    document = {"a": 1, "extra": {"k": 2}, "added": True}
    changes = [{"field": "added", "to": True}, {"field": "extra.k", "from": 1, "to": 2}, {"field": "gone", "from": "x"},
               {"field": "messages", "note": "a note"}]
    assert views.undo(document, changes) == {"a": 1, "extra": {"k": 1}, "gone": "x"}
    assert document["added"] is True  # (a copy)


def traffic_record():
    request = {"model": "m", "temperature": 0.7, "max_tokens": 2048, "messages": [{"role": "user", "content": "hi"}]}
    return {"version": 1, "n": 4, "time": "2026-12-10T10:00:00.000Z", "run": "run-1", "source": "llm", "endpoint": "gpu",
            "host": "127.0.0.1:1", "url": "http://127.0.0.1:1/v1/chat/completions", "api": "chat", "model": "m",
            "digests": ["a"], "request": request,
            "changes": [{"field": "temperature", "from": 0.1, "to": 0.7, "why": "parameter"},
                        {"field": "max_tokens", "from": 32000, "to": 2048, "why": "parameter"},
                        {"field": "top_p", "to": 0.9, "why": "parameter"}],
            "response": {"text": "ok"}}


def test_a_traffic_record_as_sent_has_the_agents_parameters_and_none_of_the_relays():
    sent = views.view(traffic_record(), "sent")
    assert sent["request"] == {"model": "m", "temperature": 0.1, "max_tokens": 32000,
                               "messages": [{"role": "user", "content": "hi"}]}
    assert "digests" not in sent and "changes" not in sent and "response" not in sent and sent["n"] == 4
    upstream = views.view(traffic_record(), "upstream")
    assert upstream["request"]["temperature"] == 0.7 and [c["field"] for c in upstream["proxy_changes"]] == [
        "temperature", "max_tokens", "top_p"]
    delta = {**traffic_record(), "delta": {"from": 3}}
    assert "delta" in views.view(delta, "sent")["note"]


# -- through the real proxy, the log and the command line --------------------------------------------------------

needs_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")


@needs_openssl
@pytest.mark.parametrize("redact", [False, True])
def test_a_request_with_include_usage_added_and_a_replaced_key_through_the_proxy(tmp_path, monkeypatch, redact):
    """The budget adds stream_options.include_usage; the proxy puts the real key where the agent sent its placeholder.
    The log holds the forwarded body, the minimal changes, and no key: the views show the rest."""
    import http.server
    import threading
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ts.Provider)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    ts.Provider.seen = []
    monkeypatch.setattr(rt, "api_key_head", lambda entries, scheme, origin, port, head: (
        head.replace(PLACEHOLDER.encode(), REAL_KEY.encode()), ["melious"] if PLACEHOLDER.encode() in head else []))
    relay = ts.Relay(tmp_path, server.server_address[1], [
        {"id": "run", "scope": "run", "usd": 5.0, "used": 0, "label": "budget of this run (--budget)"}], monkeypatch)
    relay.server.config["api_keys"] = [{"name": "melious", "key": REAL_KEY}]
    monkeypatch.setattr(rt.ProxyServer, "credential_host_refusal", lambda *args: None)  # (plain http here, not the key's host)
    rt.set_activity_redaction(redact)
    try:
        answer = relay.post("/v1/chat/completions", AGENT, f"x-api-key: {PLACEHOLDER}".encode())
        assert answer.startswith(b"HTTP/1.1 200")
        sent_upstream = json.loads(ts.Provider.seen[-1][1])
        assert sent_upstream["stream_options"] == {"include_usage": True}  # (it did go out)
        deadline = __import__("time").monotonic() + 3
        while not relay.log.read_text().strip() and __import__("time").monotonic() < deadline:
            __import__("time").sleep(0.05)
        text = relay.log.read_text()
        record = next(json.loads(line) for line in text.splitlines() if '"event": "http"' in line)
    finally:
        rt.set_activity_redaction(False)
        relay.close()
        server.shutdown()
    assert (REAL_KEY not in text) is redact  # (off: the key as it went out, in the header changes - nothing masked)
    assert record["request"]["changes"] == [{"field": "stream_options", "to": {"include_usage": True}, "why": "budget"}]
    change = next(c for c in record["request"]["header_changes"] if c["header"] == "x-api-key")
    assert change["change"] == "changed" and (change["to"] == "[redacted]") is redact
    assert redact or change["to"] == REAL_KEY
    shown = views.view(record, "sent")
    wanted = {**AGENT, "max_tokens": "[redacted]"} if redact else AGENT  # (what the setting redacted is so in every view)
    assert json.loads(shown["request"]["body"]["text"]) == wanted and REAL_KEY not in json.dumps(shown)
    assert "stream_options" not in json.dumps(shown) and "spend_include_usage" not in shown
    upstream = views.view(record, "upstream")
    assert upstream["proxy_changes"][0]["field"] == "stream_options"
    assert (REAL_KEY not in json.dumps(upstream)) is redact
    assert json.loads(upstream["request"]["body"]["text"])["stream_options"] == {"include_usage": True}


def test_logs_connections_shows_the_records_in_the_chosen_view(tmp_path, capsys):
    directory = tmp_path / "logs"
    directory.mkdir()
    (directory / "connections-20261210-100000-run-1.jsonl").write_text(
        json.dumps(connection_record()) + "\n" + json.dumps({"event": "denied", "url": "https://x/", "reason": "no"}) + "\n")
    for option, expected in (("--as-sent", "sent"), ("--upstream", "upstream"), ("--parsed", None)):
        capsys.readouterr()
        assert logs.cli([str(directory), "--connections", *([option] if option else [])]) == 0
        lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        assert len(lines) == 2 and lines[0].get("view") == expected
        assert ("rule" in lines[0]) is (expected is None)
    with pytest.raises(SystemExit):
        logs.cli([str(directory), "--as-sent"])  # (only with --connections)
    capsys.readouterr()
    assert logs.cli([str(tmp_path / "logs"), "--connections", "--parsed", "-n", "1"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 1


def test_llm_traffic_as_sent_shows_the_agents_parameters(tmp_path, capsys):
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    (logs_dir / "llm-traffic-20261210-100000-run-1.jsonl").write_text(json.dumps(traffic_record()) + "\n")
    lines = []
    assert traffic_cli.cli(["--log-dir", str(logs_dir), "--json", "--as-sent"], out=lines.append) == 0
    assert json.loads(lines[0])["request"]["temperature"] == 0.1
    lines.clear()
    assert traffic_cli.cli(["--log-dir", str(logs_dir), "--json", "--upstream"], out=lines.append) == 0
    assert json.loads(lines[0])["request"]["temperature"] == 0.7 and json.loads(lines[0])["proxy_changes"]
    lines.clear()
    assert traffic_cli.cli(["--log-dir", str(logs_dir), "--json", "--request", "4", "--as-sent"], out=lines.append) == 0
    document = json.loads(lines[0])
    assert document["record"]["request"]["max_tokens"] == 32000 and document["view"]
    lines.clear()
    assert traffic_cli.cli(["--log-dir", str(logs_dir), "--json"], out=lines.append) == 0
    assert json.loads(lines[0])["request"]["temperature"] == 0.7 and "view" not in json.loads(lines[0])
    assert tl is not None
