"""The views of a recorded answer (response_view.py: the Response and TLS proxy panes, the CLI's --response and --proxy)."""
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


views = load("sandbox_response_view_t", "response_view.py")
logs = load("sandbox_logs_response_view", "logs.py")


def record(body, headers=(("Content-Type", "application/json"),), **more):
    return {"time": "2026-12-11T10:00:00Z", "connection": 7, "event": "http", "method": "GET", "url": "https://example.org/x",
            "status": 200, "response": {"status_line": "HTTP/1.1 200 OK", "headers": [list(h) for h in headers],
                                        "body": body}, **more}


def test_json_is_pretty_printed_unless_it_was_cut():
    shown = views.response_view(record({"size": 15, "truncated": False, "text": '{"a":1,"b":[2,3]}'}))
    assert shown["status"] == 200 and shown["status_line"] == "HTTP/1.1 200 OK"
    assert shown["body"]["kind"] == "json" and shown["body"]["text"] == '{\n  "a": 1,\n  "b": [\n    2,\n    3\n  ]\n}'
    cut = views.response_view(record({"size": 99, "truncated": True, "limit": 2048, "text": '{"a":1,"b":'}))["body"]
    assert cut["kind"] == "text" and cut["text"] == '{"a":1,"b":'
    assert cut["notes"][0]["kind"] == "truncated" and cut["notes"][0]["text"] == "truncated at 2 KiB of 99 bytes"


def test_server_sent_events_are_assembled_into_events():
    text = ': keep-alive\n\nevent: message_start\ndata: {"type": "start"}\n\nevent: text\nid: 4\ndata: line one\ndata: line two\n\n'
    shown = views.response_view(record({"size": len(text), "truncated": False, "text": text},
                                       [("Content-Type", "text/event-stream")]))["body"]
    assert shown["kind"] == "events" and len(shown["events"]) == 3
    assert shown["events"][0] == {"comment": "keep-alive"}
    assert shown["events"][1]["event"] == "message_start" and '"type": "start"' in shown["events"][1]["json"]
    assert shown["events"][2] == {"event": "text", "id": "4", "data": "line one\nline two"}
    assert "event: message_start" in shown["text"] and "line one\nline two" in shown["text"]


def test_events_are_found_without_the_content_type_too():
    text = "data: {\"n\": 1}\n\ndata: [DONE]\n\n"
    assert views.response_view(record({"size": 1, "text": text}, []))["body"]["kind"] == "events"
    assert views.response_view(record({"size": 1, "text": "plain words"}, []))["body"]["kind"] == "text"


def test_a_text_that_only_begins_like_a_field_name_is_no_stream_and_is_never_shown_empty():
    # (review 0.2.77 e: "id,name" of a CSV, "data export", "retry later" matched the stream's start and came out empty)
    for text in ("id,name\n1,foo\n2,bar\n", "data export done\nrow\n", "retry later\nplease", "identity ok\nx", "event log\ny"):
        shown = views.response_view(record({"size": len(text), "text": text}, [("Content-Type", "text/plain")]))["body"]
        assert shown["kind"] == "text" and shown["text"] == text
    # a stream by its type that holds no event (no data line) is shown as the text it is
    odd = views.response_view(record({"size": 5, "text": "hello\n\nworld"}, [("Content-Type", "text/event-stream")]))["body"]
    assert odd["text"] == "hello\n\nworld"


def test_a_media_body_that_was_not_stored_shows_its_type_size_and_hash_and_why():
    sha = hashlib.sha256(b"png bytes").hexdigest()
    body = {"size": 9, "media": {"kind": "image", "type": "image/png", "sha256": sha, "stored": False,
                                 "reason": "images, videos and audio are not stored (the setting response_media)"}}
    shown = views.response_view(record(body, [("Content-Type", "image/png")]))["body"]
    assert shown["kind"] == "media" and shown["media"]["sha256"] == sha and shown["stored"] is False
    assert views.body_bytes(body) is None
    lines = views.render_response(views.response_view(record(body)))
    assert any(sha in line and "not stored" in line for line in lines)


def test_a_binary_body_is_a_hex_dump_and_its_bytes_come_back_for_save():
    data = bytes(range(40))
    body = {"size": 40, "truncated": False, "base64": base64.b64encode(data).decode()}
    shown = views.response_view(record(body, [("Content-Type", "application/zip")]))["body"]
    assert shown["kind"] == "binary" and shown["text"].startswith("00000000  00 01 02 03")
    assert views.body_bytes(body) == data
    stored_media = {**body, "media": {"kind": "image", "type": "image/png", "stored": True}}
    assert views.response_view(record(stored_media))["body"]["media"]["stored"] is True


def test_a_body_decoded_by_the_proxy_says_so_and_a_digest_only_download_says_what_it_is():
    decoded = views.response_view(record({"size": 30, "truncated": False, "decoded_from": "gzip", "decoded_size": 90,
                                          "text": "x" * 90}, [("Content-Encoding", "gzip")]))["body"]
    assert decoded["notes"][0]["text"] == "decoded from gzip (30 bytes on the wire)"
    digest = views.response_view(record({"size": 5000, "truncated": True,
                                         "binary": {"logged": 64, "sha256": "ab" * 32, "head": "AA=="}}))["body"]
    assert digest["kind"] == "binary" and digest["binary"]["sha256"] == "ab" * 32 and digest["text"] is None
    br = views.response_view(record({"size": 5, "truncated": False, "encoding": "br", "base64": "AAA="}))["body"]
    assert br["notes"][0]["kind"] == "encoded"


def test_a_record_without_an_answer_has_no_response_view_and_a_reference_is_said():
    assert views.response_view({"event": "denied", "reason": "x"}) is None
    assert views.response_view("x") is None
    reference = views.response_view(record({"size": 9, "same_as": {"connection": 3, "digest": "d", "note": "logged once"}}))
    assert reference["body"]["kind"] == "reference" and reference["body"]["notes"][0]["connection"] == 3
    assert views.response_view(record(None))["body"]["kind"] == "none"


def test_the_proxy_view_is_the_debug_record_or_none():
    debug = {"answered_by": "proxy", "answer": {"status": 403, "text": "HTTP/1.1 403 Forbidden%0D%0A"},
             "tls": {"upstream": {"version": "TLSv1.3", "cipher": {"name": "X", "bits": 256}, "verify": "ok", "chain": [
                 {"subject": "CN=a", "issuer": "CN=b", "not_before": "x", "not_after": "y"}]}},
             "decisions": [{"step": "rules", "detail": {"rule": "r1"}}],
             "request_changes": {"headers": [{"header": "Authorization", "change": "changed"}]},
             "timings": {"dns_ms": None, "connect_ms": 3, "total_ms": 9}}
    assert views.proxy_view({"tls_proxy": debug}) == debug and views.proxy_view({}) is None
    text = "\n".join(views.render_proxy(debug))
    assert "answered by: proxy" in text and "403" in text and "TLSv1.3" in text and "rules" in text and "dns -" in text


def test_the_cli_shows_the_answers_and_the_debug_records(tmp_path, capsys):
    log = tmp_path / "connections-run1.jsonl"
    answered = record({"size": 3, "truncated": False, "text": '{"a":1}'}, tls_proxy={"answered_by": "upstream", "timings": {}})
    refused = {"time": "t", "event": "denied", "reason": "no"}
    log.write_text(json.dumps(answered) + "\n" + json.dumps(refused) + "\n")
    assert logs.show_connections(tmp_path, 10, "response") == 0
    out = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert len(out) == 1 and out[0]["url"] == "https://example.org/x" and out[0]["response"]["body"]["kind"] == "json"
    assert logs.show_connections(tmp_path, 10, "proxy") == 0
    out = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert out[0]["tls_proxy"]["answered_by"] == "upstream"
    log.write_text(json.dumps(refused) + "\n")
    assert logs.show_connections(tmp_path, 10, "proxy") == 0
    captured = capsys.readouterr()
    assert captured.out == "" and "tls_debug" in captured.err


def test_the_cli_takes_the_flags_only_with_connections(tmp_path):
    base = [sys.executable, str(ROOT / "sandbox" / "logs.py"), str(tmp_path)]
    for flag in ("--response", "--proxy"):
        done = subprocess.run([*base, flag], capture_output=True, text=True)
        assert done.returncode == 2 and "go with --connections" in done.stderr
    both = subprocess.run([*base, "--connections", "--response", "--proxy"], capture_output=True, text=True)
    assert both.returncode == 2 and "not allowed with" in both.stderr
    (tmp_path / "connections-run1.jsonl").write_text(json.dumps(record({"size": 1, "text": "x"})) + "\n")
    done = subprocess.run([*base, "--connections", "--response"], capture_output=True, text=True)
    assert done.returncode == 0 and json.loads(done.stdout)["response"]["body"]["text"] == "x"


def test_a_damaged_record_is_shown_as_far_as_it_reads_and_never_ends_the_listing(tmp_path, capsys):
    """Review 0.2.77 c: a record whose headers were no list of pairs ended `logs --connections --response` with a traceback
    (and the web interface's Requests and answers with a 502): the damaged header is left out, the rest is shown."""
    broken = record({"size": 1, "text": "x"})
    broken["response"]["headers"] = [["Content-Type", "text/plain"], ["lonely"], None, [1, 2], "nope"]
    assert views.response_view(broken)["headers"] == [["Content-Type", "text/plain"]]
    broken["response"]["headers"] = "nope"
    assert views.response_view(broken)["headers"] == []
    log = tmp_path / "connections-run1.jsonl"
    log.write_text(json.dumps(broken) + "\n" + json.dumps(record({"size": 1, "text": "y"})) + "\n")
    assert logs.show_connections(tmp_path, 10, "response") == 0
    assert len(capsys.readouterr().out.splitlines()) == 2


def test_an_answer_longer_than_a_line_of_the_other_logs_is_shown_not_dropped(tmp_path, capsys):
    """Review 0.2.77 c: logs --connections read lines up to 1 MiB (LINE_BYTES) and dropped a longer record without a word - the
    answer of a request is the one thing that makes a record long (response_body_limit: up to 64 MiB; 512 KiB of JSON with
    quotes is more than 1 MiB escaped)."""
    log = tmp_path / "connections-run1.jsonl"
    log.write_text("".join(json.dumps(record({"size": size, "text": "x" * size})) + "\n" for size in (10, 2 << 20, 10)))
    for mode in ("response", "sent"):
        assert logs.show_connections(tmp_path, 10, mode) == 0
        assert len(capsys.readouterr().out.splitlines()) == 3, mode
