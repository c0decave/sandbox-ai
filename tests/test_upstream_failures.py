"""A connection the sandbox allowed that the host could not make (user 2026-11-25: a connection to upload.pypi.org's
pinned address showed {"verdict": "denied", "event": "error", "target": "18.190.81.45:443", ...} - the host could
not reach that address, but the app and `sandbox-ai logs` called it "denied", and the user hunted a sandbox rule).

The proxy records how the upstream connection failed ("failure": refused, timed out, reset, unreachable; "errno") and
the run's pinned names of the address ("names"); every reader says "did not answer from the host - not refused by the
sandbox" with a verdict of its own (failed, amber), the address with its name; a record from before this (only its
"connect: ..." error) is read the same. A refusal stays a refusal, a certificate the proxy did not trust too."""
import errno
import importlib.util
import json
from pathlib import Path
import socket
import ssl
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_proxy import Proxy, pki, rt  # noqa: E402,F401 - the proxy's test harness, its fixture

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_upstream_test", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


activity, logs = load("activity"), load("logs")

FAILED = {"time": "2026-11-25T10:00:00Z", "event": "error", "destination": "18.190.81.45:443",
          "error": "connect: [Errno 111] Connection refused", "stage": "connect", "failure": "refused",
          "errno": "ECONNREFUSED", "names": ["upload.pypi.org"]}
OLD = {"time": "2026-11-25T10:00:01Z", "event": "error", "destination": "18.190.81.46:443",
       "error": "connect: [Errno 110] Connection timed out"}  # (a record before the proxy said how it failed)
DENIED = {"time": "2026-11-25T10:00:02Z", "event": "denied", "destination": "203.0.113.9:443",
          "reason": "not allowed by the network options"}
CERT = {"time": "2026-11-25T10:00:03Z", "event": "tls-upstream-failed", "destination": "203.0.113.8:443",
        "host": "self-signed.example", "error": "certificate verify failed", "failure": "certificate"}


@pytest.mark.parametrize("exc, failure, code", [
    (ConnectionRefusedError(errno.ECONNREFUSED, "Connection refused"), "refused", "ECONNREFUSED"),
    (socket.timeout("timed out"), "timed out", "ETIMEDOUT"),
    (ConnectionResetError(errno.ECONNRESET, "reset"), "reset", "ECONNRESET"),
    (OSError(errno.EHOSTUNREACH, "No route to host"), "unreachable", "EHOSTUNREACH"),
    (ssl.SSLCertVerificationError("certificate verify failed"), "certificate", None),
    (OSError(errno.EACCES, "Permission denied"), "other", "EACCES"),
])
def test_the_proxy_names_how_the_upstream_connection_failed(exc, failure, code):
    found = rt.upstream_failure(exc)
    assert found["failure"] == failure and found.get("errno") == code


def test_a_refused_upstream_is_recorded_as_such_with_the_pinned_name(tmp_path, pki):
    """e2e through the proxy: an allowed destination nobody listens on - the record says refused, ECONNREFUSED, the
    pinned name of its address, and that it failed connecting."""
    closed = socket.socket()
    closed.bind(("127.0.0.1", 0))
    port = closed.getsockname()[1]
    closed.close()  # (nobody listens there now)
    proxy = Proxy(tmp_path, pki, port, config={"pinned": {"example.test": ["127.0.0.1"]}})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=10) as client:
            client.sendall(b"GET / HTTP/1.1\r\nHost: example.test\r\n\r\n")
            try:
                client.recv(100)
            except OSError:
                pass
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "error")
                      if r.get("event") == "error")
    finally:
        proxy.close()
    assert record["failure"] == "refused" and record["errno"] == "ECONNREFUSED" and record["stage"] == "connect"
    assert record["names"] == ["example.test"] and record["error"].startswith("connect: ")


def test_the_timeline_says_failed_not_denied(tmp_path):
    directory = tmp_path / "logs"
    directory.mkdir()
    (directory / "connections-20261125-100000-claude-1.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in (FAILED, OLD, DENIED, CERT, dict(FAILED, time="2026-11-25T10:00:09Z"))))
    reader = activity.Connections(directory, "connections-20261125-100000-claude-1.jsonl")
    events = reader.poll([1 << 20], 0, final=True)
    by_target = {}
    for event in events:
        by_target.setdefault(event["details"]["target"], []).append(event)
    failed = by_target["18.190.81.45:443 (upload.pypi.org)"]
    assert failed[0]["details"]["verdict"] == "failed" and failed[0]["details"]["failure"] == "refused"
    assert "did not answer from the host (connection refused: ECONNREFUSED) - not refused by the sandbox" in \
        failed[0]["summary"] and failed[0]["summary"].startswith("failed: connection to 18.190.81.45:443")
    assert failed[1]["details"]["repeats"] and failed[1]["summary"].startswith("failed: 1 more connection(s)") and \
        "not refused by the sandbox" in failed[1]["summary"]
    assert by_target["18.190.81.46:443"][0]["details"]["verdict"] == "failed" and \
        "connection timed out" in by_target["18.190.81.46:443"][0]["summary"]
    assert by_target["203.0.113.9:443"][0]["details"]["verdict"] == "denied"
    assert by_target["self-signed.example"][0]["details"]["verdict"] == "denied", "a certificate stays a refusal"
    assert activity.record_style({"kind": "network", "details": failed[0]["details"]}) == "warn"
    assert activity.record_style({"kind": "network", "details": {"verdict": "denied"}}) == "bad"


def test_sandbox_ai_logs_lists_them_apart_from_the_refusals(tmp_path):
    directory = tmp_path / "logs"
    directory.mkdir()
    (directory / "connections-20261125-100000-claude-1.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in (FAILED, OLD, DENIED)))
    seen = logs.telemetry(directory)
    assert seen["failed"] == [("18.190.81.45:443 (upload.pypi.org): connection refused (ECONNREFUSED)", 1),
                              ("18.190.81.46:443: connection timed out", 1)]
    assert [entry for entry, _ in seen["refused"]] == ["denied 203.0.113.9:443"]
    lines = []
    summary = logs.summarize(directory)
    summary.update(telemetry=seen, tool_calls={}, refusals=[])
    logs.report(summary, lines.append)
    text = "\n".join(lines)
    assert "did not answer from the host (not refused by the sandbox): 18.190.81.45:443 (upload.pypi.org)" in text


def test_the_report_counts_them_as_failed_with_why():
    report = load("report")
    assert report.module("activity").failure_text(FAILED, "refused") == \
        "did not answer from the host (connection refused: ECONNREFUSED) - not refused by the sandbox"


def own_address():
    """An address of this machine that is not loopback (the route's source; no packet is sent), or None."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            address = probe.getsockname()[0]
    except OSError:
        return None
    return None if address.startswith("127.") or address == "0.0.0.0" else address


def test_a_refused_dial_of_the_sandboxs_own_address_says_why(tmp_path, pki):
    """CI 13 (ARTEX's target on the runner's own address, which pasta gave the sandbox too): the proxy's dial stayed
    inside the sandbox and its record said only "error" - now it says that the address is the sandbox's own and what
    to do (an allowed destination added during the run: the start's network of its own was not chosen for it). The
    dial is a stand-in that is refused, as the kernel refused it there (a real one from inside a sandbox-ai sandbox
    would meet that sandbox's own proxy); whether the address is this machine's own is asked of the kernel."""
    address = own_address()
    if address is None:
        pytest.skip("this machine has no address of its own besides loopback")
    dialed = []

    def refused(destination, timeout=None):
        dialed.append(destination)
        raise ConnectionRefusedError(errno.ECONNREFUSED, "Connection refused")
    proxy = Proxy(tmp_path, pki, 8080, config={"allow": {"loopback": [], "tcp": [[address, 8080]]}})
    proxy.server.destination, proxy.server.connect = (lambda sock: (address, 8080)), refused
    try:
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=10) as client:
            client.sendall(b"GET / HTTP/1.1\r\nHost: target\r\n\r\n")
            try:
                client.recv(100)
            except OSError:
                pass
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "error")
                      if r.get("event") == "error")
    finally:
        proxy.close()
    assert dialed == [(address, 8080)]
    assert record["failure"] == "refused" and record["stage"] == "connect", record
    assert f"{address} is the sandbox's own address" in record.get("reason", ""), record
    assert "--subnet" in record["reason"], record

