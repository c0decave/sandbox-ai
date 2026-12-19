"""The web interface's side of the capture of connections that are no HTTP (0.2.84): the Requests and answers card shows
such a connection as its conversation (sandbox-ai logs --connections --wire there: "source": "capture"), its light
parse behind Parsed, Copy as Python script and hex dump only; the protocol filter and --as=hex go to the host's logs
command; the default tcp_capture_limit is checked before a host and lowers nothing."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_web import WEB, FakeRunner, logged_in, w  # noqa: E402,F401


def card():
    script = (WEB / "app.js").read_text()
    return script, script[script.index("function requestsCard("):script.index("// What a privacy check found")]


def test_the_card_shows_a_captured_conversation_with_its_parse_behind_a_toggle_and_its_exports():
    script, found = card()
    for needle in ('const captured = foundWire && x.request && x.request.source === "capture"', 'N_("Conversation")',
                   'el("details", {}, el("summary", {}, t("Parsed"))', "view.parsed.map(String)",
                   "(captured ? CAPTURE_EXPORTS : udp ? UDP_EXPORTS : REQUEST_EXPORTS)", 'id: "requests-protocol"', 'protocol: fProtocol'):
        assert needle in found, needle
    assert '["hex", N_("Copy as hex dump")]' in script and 'kind === "python" || kind === "hex"' in script
    assert 'if (view.source === "capture") return String((view.body || {}).text || "")' in script
    for kind in ("capture-cut", "capture-masked", "capture-redacted", "capture-port", "capture-lost",
                 "capture-unreadable"):
        assert f'"{kind}": ' in script, kind


def test_the_protocol_filter_and_the_hex_export_go_to_the_hosts_logs_command(logged_in):
    path = "/api/hosts/ct1/connections"
    status, out = logged_in("POST", path, {"project": "/p", "protocol": "postgres,redis", "count": 5})
    assert status == 200 and logged_in.runner.calls[-1][1] == [
        "logs", "--project=/p", "--connections", "--wire", "--protocol=postgres,redis", "-n", "5"]
    status, out = logged_in("POST", path, {"project": "/p", "protocol": "a\nb"})
    assert status == 400
    logged_in.runner.answers[("logs",)] = (0, "# sandbox-ai: connection 5\n00000000  2a 31\n", "")
    status, out = logged_in("POST", path, {"project": "/p", "export": "hex", "id": "5.1"})
    assert status == 200 and logged_in.runner.calls[-1][1] == ["logs", "--project=/p", "--connections", "--as=hex",
                                                              "--id=5.1"]
    assert "2a 31" in out["export"]
    status, out = logged_in("POST", path, {"project": "/p", "export": "pcap", "id": "5.1"})
    assert status == 400
    assert any(test(["logs", "/d", "--connections", "--wire", "--protocol=redis"]) for _, _, test in w.NEWER)
    assert any(test(["logs", "/d", "--connections", "--as=hex", "--id=1.1"]) for _, _, test in w.NEWER)


def test_the_capture_limit_default_is_checked_before_a_host_and_needs_no_question(logged_in):
    path = "/api/hosts/ct1/defaults"
    for good in (0, 1024, 65536):
        status, out = logged_in("POST", path, {"key": "tcp_capture_limit", "value": good})
        assert status == 200, out
        assert logged_in.runner.calls[-1] == ("ct1", ["defaults", "set", "tcp_capture_limit", json.dumps(good)])
    for bad in (-1, 65537, "256", True, 1.5):
        status, out = logged_in("POST", path, {"key": "tcp_capture_limit", "value": bad})
        assert status == 400 and "tcp_capture_limit" in out["error"], bad
    assert "tcp_capture_limit" in w.DEFAULT_KEYS
    assert any(test(["defaults", "set", "tcp_capture_limit", "0"]) for _, _, test in w.NEWER)
