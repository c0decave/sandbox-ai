"""HTTP/3 records in the wire view (wire_view.py: the CLI's `logs --connections`, the web interface, the app's Connections
page): a request that came over QUIC shows first its HEADERS frame as the HTTP/3 gateway received it (QPACK decoded),
then the HTTP/1.1 the proxy sent on - which stays byte for byte (wire_bytes() unchanged) - with a note "h3". The record
of a finished stream ("h3-stream", or a malformed request the gateway refused) has no HTTP/1.1: it shows its frames."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("sandbox_wire_view_q", ROOT / "sandbox" / "wire_view.py")
wv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wv)

HEADERS = [[":method", "GET"], [":scheme", "https"], [":authority", "example.org"], [":path", "/one"],
           ["user-agent", "curl/8"]]
WIRE = "GET /one HTTP/1.1\r\nHost: example.org\r\nuser-agent: curl/8"


def h3_record(**more):
    record = {"time": "t", "event": "http", "connection": 7, "protocol": "h3", "method": "GET",
              "url": "https://example.org/one", "status": 200,
              "h3": {"quic_conn": 3, "stream": 0, "request": [{"type": "HEADERS", "headers": HEADERS}]},
              "request": {"headers": [["Host", "example.org"]], "wire": {"head": WIRE}},
              "response": {"headers": [], "wire": {"head": "HTTP/1.1 200 OK\r\ncontent-length: 2"},
                           "body": {"text": "ok", "size": 2}}}
    record.update(more)
    return record


def test_request_head_starts_with_the_http3_headers_then_the_http11_sent_on():
    view = wv.message(h3_record(), "request")
    head = view["head"]
    assert head.startswith("HTTP/3 HEADERS (QUIC connection 3, stream 0)\n")
    assert ":path: /one" in head and ":method: GET" in head
    assert head.index(":path: /one") < head.index("GET /one HTTP/1.1")
    assert head.endswith(WIRE.replace("\r\n", "\n"))
    notes = [note for note in view["notes"] if note["kind"] == "h3"]
    assert notes and notes[0]["stream"] == 0 and notes[0]["quic_conn"] == 3
    assert "HTTP/1.1" in notes[0]["text"] and notes[0]["sent_on"] is True


def test_wire_bytes_stay_the_http11_bytes():
    plain = h3_record()
    del plain["h3"]
    assert wv.wire_bytes(h3_record(), "request") == wv.wire_bytes(plain, "request")
    assert wv.wire_bytes(h3_record(), "request").startswith(b"GET /one HTTP/1.1\r\n")
    assert wv.wire_bytes(h3_record(), "response") == wv.wire_bytes(plain, "response")


def test_response_side_untouched_without_response_frames():
    plain = h3_record()
    del plain["h3"]
    assert wv.message(h3_record(), "response")["head"] == wv.message(plain, "response")["head"]


def test_render_record_shows_the_block():
    text = wv.render_record(h3_record())
    assert "HTTP/3 HEADERS (QUIC connection 3, stream 0)" in text
    assert "GET /one HTTP/1.1" in text


def test_stream_record_shows_its_frames_with_data_summed():
    record = {"time": "t", "event": "h3-stream", "connection": 7, "protocol": "h3", "host": "example.org",
              "h3": {"quic_conn": 3, "stream": 4,
                     "request": [{"type": "HEADERS", "headers": HEADERS}, {"type": "DATA", "size": 10},
                                 {"type": "DATA", "size": 5}],
                     "response": [{"type": "HEADERS", "headers": [[":status", "200"]]},
                                  {"type": "DATA", "size": 2}]}}
    request = wv.message(record, "request")
    assert request["source"] == "h3" and not request["exact"]
    assert "HTTP/3 HEADERS (QUIC connection 3, stream 4)" in request["head"]
    assert "HTTP/3 DATA: 2 frames, 15 bytes" in request["head"]
    response = wv.message(record, "response")
    assert response["source"] == "h3" and ":status: 200" in response["head"]
    assert "HTTP/3 DATA: 1 frame, 2 bytes" in response["head"]
    assert "--- request" in wv.render_record(record) and "--- response" in wv.render_record(record)


def test_reset_stream_is_said():
    record = {"event": "denied", "protocol": "h3", "reason": "a malformed HTTP/3 request: x",
              "h3": {"quic_conn": 1, "stream": 0, "request": [{"type": "HEADERS", "headers": [[":method", "GET"]]}],
                     "response": [], "reset": 0x10E}}
    view = wv.message(record, "request")
    assert view["source"] == "h3"
    assert any(note["kind"] == "h3" and "0x10e" in note["text"] for note in view["notes"])
    assert wv.message(record, "response")["source"] == "none"


def test_bad_h3_values_are_ignored():
    for h3 in ("x", {"request": "x"}, {"request": [None, {"type": "HEADERS", "headers": "x"}]}):
        record = h3_record(h3=h3)
        view = wv.message(record, "request")
        assert "GET /one HTTP/1.1" in view["head"]


def test_the_web_interface_says_the_h3_note_in_its_words():
    web = ROOT / "sandbox" / "web"
    script = (web / "app.js").read_text()
    notes = script[script.index("const WIRE_NOTES = {"):script.index("const WIRE_PARTS")]
    assert "  h3: (n) => " in notes
    keys = ("HTTP/3 (QUIC connection {connection}, stream {stream}): first the frames as the proxy's gateway received "
            "them, then the HTTP/1.1 it sent on to the server.",
            "HTTP/3 (QUIC connection {connection}, stream {stream}): the frames as the proxy's gateway received them.",
            "The stream was reset ({code}).")
    for key in keys:
        assert key in notes
        for name in ("i18n.js", "lang/fi.js", "lang/pl.js"):
            assert f'"{key}"' in (web / name).read_text().replace("\\\"", '"'), (name, key)


def test_the_cli_json_line_of_an_h3_record(capsys):
    spec = importlib.util.spec_from_file_location("sandbox_logs_q", ROOT / "sandbox" / "logs.py")
    logs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(logs)
    import json
    logs.show_wire([("7.1", h3_record())], "all", True)
    line = json.loads(capsys.readouterr().out)
    assert line["protocol"] == "h3" and line["request"]["text"].startswith("HTTP/3 HEADERS")
