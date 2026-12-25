"""The limits an account or an API key has left (usage limits), read by the connection proxy from the answers' headers
of the model APIs: the normalised record (runtime.rate_limit_record), what it writes (LimitsRecorder: the spend log's
"limits" lines, the connection log's "limits") and, end to end, the real proxy with a fake provider that sends the
headers of Anthropic's API and plans, OpenAI's, Codex's ChatGPT login, Mistral's - never a real provider, never a real
key."""
import http.server
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import threading

import pytest
from test_proxy import complete_records  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_runtime_limits", "sandbox/runtime.py")
NOW = 1_800_000_000.0


def windows_of(record):
    return {(w["name"], w.get("scope")): w for w in record["windows"]}


# --- the records ------------------------------------------------------------------------------------------------------

def test_anthropic_api_key_per_minute_buckets():
    headers = [("Anthropic-RateLimit-Requests-Limit", "50"), ("anthropic-ratelimit-requests-remaining", "49"),
               ("anthropic-ratelimit-requests-reset", "2027-01-15T08:00:30Z"),
               ("anthropic-ratelimit-tokens-limit", "40000"), ("anthropic-ratelimit-tokens-remaining", "30000"),
               ("anthropic-ratelimit-tokens-reset", "2027-01-15T08:00:10Z"),
               ("anthropic-ratelimit-input-tokens-limit", "30000"), ("anthropic-ratelimit-input-tokens-remaining", "0"),
               ("anthropic-ratelimit-output-tokens-limit", "8000"), ("anthropic-ratelimit-output-tokens-remaining", "8000")]
    record = rt.rate_limit_record("anthropic", headers, now=NOW, kind="api")
    found = windows_of(record)
    assert record["kind"] == "api" and record["provider"] == "anthropic"
    assert set(found) == {("minute", "requests"), ("minute", "tokens"), ("minute", "input_tokens"),
                          ("minute", "output_tokens")}
    assert all(w["bucket"] == "minute" for w in found.values())  # a per-minute bucket, never a 5 h or weekly one
    assert found[("minute", "tokens")]["used_pct"] == 25.0 and found[("minute", "tokens")]["remaining"] == 30000
    assert found[("minute", "requests")]["resets_at"] == rt.rate_reset("2027-01-15T08:00:30Z")
    assert record["status"] == "reached" and record["reached"] == ["minute/input_tokens"]  # remaining 0


def test_claude_plan_5h_and_weekly_windows():
    headers = [("anthropic-ratelimit-unified-5h-utilization", "0.54"), ("anthropic-ratelimit-unified-5h-status", "allowed"),
               ("anthropic-ratelimit-unified-5h-reset", "1800003600"),
               ("anthropic-ratelimit-unified-7d-utilization", "0.08"), ("anthropic-ratelimit-unified-7d-reset", "1800500000"),
               ("anthropic-ratelimit-unified-status", "allowed"), ("anthropic-ratelimit-unified-overage-status", "rejected"),
               ("anthropic-ratelimit-unified-representative-claim", "five_hour"),
               ("anthropic-ratelimit-unified-fallback-percentage", "0.5")]
    record = rt.rate_limit_record("anthropic", headers, now=NOW)
    found = windows_of(record)
    assert record["kind"] == "subscription" and record["status"] == "ok"
    assert found[("5h", None)]["used_pct"] == 54.0 and found[("5h", None)]["resets_at"] == 1800003600.0
    assert found[("weekly", None)]["used_pct"] == 8.0 and found[("5h", None)]["bucket"] == "window"
    assert "overage" not in {w["name"] for w in record["windows"]}
    assert record["extra"]["representative-claim"] == "five_hour" and record["extra"]["overage-status"] == "rejected"


def test_claude_plan_utilization_may_pass_one_and_is_reached():
    headers = [("anthropic-ratelimit-unified-5h-utilization", "1.07"), ("anthropic-ratelimit-unified-5h-status", "rejected"),
               ("anthropic-ratelimit-unified-7d-utilization", "0.2")]
    record = rt.rate_limit_record("anthropic", headers, now=NOW, status=429)
    assert windows_of(record)[("5h", None)]["used_pct"] == 107.0
    assert record["status"] == "reached" and record["reached"] == ["5h"] and record["http"] == 429


def test_openai_x_ratelimit_headers_and_durations():
    headers = [("x-ratelimit-limit-requests", "500"), ("x-ratelimit-remaining-requests", "499"),
               ("x-ratelimit-reset-requests", "120ms"), ("x-ratelimit-limit-tokens", "30000"),
               ("x-ratelimit-remaining-tokens", "29000"), ("x-ratelimit-reset-tokens", "1m6s")]
    record = rt.rate_limit_record("openai", headers, now=NOW)
    found = windows_of(record)
    assert found[("minute", "requests")]["resets_at"] == pytest.approx(NOW + 0.12)
    assert found[("minute", "tokens")]["resets_at"] == NOW + 66
    assert found[("minute", "tokens")]["used_pct"] == pytest.approx(3.3)
    assert record["kind"] == "api"


def test_groq_request_limit_is_per_day():
    headers = [("x-ratelimit-limit-requests", "14400"), ("x-ratelimit-remaining-requests", "14370"),
               ("x-ratelimit-reset-requests", "2m59.56s"), ("x-ratelimit-limit-tokens", "6000"),
               ("x-ratelimit-remaining-tokens", "5900"), ("x-ratelimit-reset-tokens", "7.66s")]
    found = windows_of(rt.rate_limit_record("groq", headers, now=NOW))
    assert found[("daily", "requests")]["bucket"] == "window" and found[("minute", "tokens")]["bucket"] == "minute"


def test_codex_chatgpt_plan_windows_credits_and_plan():
    headers = [("x-codex-primary-used-percent", "42"), ("x-codex-primary-window-minutes", "300"),
               ("x-codex-primary-reset-at", "1800010000"), ("x-codex-secondary-used-percent", "12.5"),
               ("x-codex-secondary-window-minutes", "10080"), ("x-codex-secondary-reset-after-seconds", "86400"),
               ("x-codex-plan-type", "plus"), ("x-codex-credits-has-credits", "true"),
               ("x-codex-credits-unlimited", "false"), ("x-codex-credits-balance", "12.50"),
               ("x-codex-bengalfox-primary-used-percent", "10"), ("x-codex-bengalfox-primary-window-minutes", "300")]
    record = rt.rate_limit_record("openai", headers, now=NOW)
    found = windows_of(record)
    assert record["kind"] == "subscription" and record["plan"] == "plus"
    assert found[("5h", None)]["used_pct"] == 42.0 and found[("5h", None)]["resets_at"] == 1800010000.0
    assert found[("weekly", None)]["resets_at"] == NOW + 86400
    assert found[("5h", "bengalfox")]["used_pct"] == 10.0  # a model's own limit set keeps apart
    assert record["credits"] == {"has": True, "unlimited": False, "balance": 12.5}


def test_codex_reached_type_names_a_window_reached():
    headers = [("x-codex-primary-used-percent", "100"), ("x-codex-primary-window-minutes", "300"),
               ("x-codex-rate-limit-reached-type", "primary")]
    record = rt.rate_limit_record("openai", headers, now=NOW, status=429)
    assert record["status"] == "reached" and record["reached"] == ["5h"] and record["extra"]["reached_type"] == "primary"


def test_mistral_and_the_plain_headers():
    headers = [("x-ratelimit-limit-tokens-minute", "500000"), ("x-ratelimit-remaining-tokens-minute", "499000"),
               ("x-ratelimit-limit-req-minute", "60"), ("x-ratelimit-remaining-req-minute", "59"),
               ("x-ratelimit-limit-tokens-month", "1000000000"), ("x-ratelimit-remaining-tokens-month", "900000000")]
    found = windows_of(rt.rate_limit_record("mistral", headers, now=NOW))
    assert found[("minute", "tokens")]["remaining"] == 499000 and found[("minute", "requests")]["limit"] == 60
    assert found[("monthly", "tokens")]["bucket"] == "window" and found[("monthly", "tokens")]["used_pct"] == 10.0
    plain = rt.rate_limit_record("melious", [("X-RateLimit-Limit", "100"), ("X-RateLimit-Remaining", "0"),
                                             ("X-RateLimit-Reset", "30")], now=NOW)
    assert plain["windows"][0]["resets_at"] == NOW + 30 and plain["reached"] == ["minute"]


def test_a_429_without_any_header_is_still_a_limit_reached_and_says_when():
    record = rt.rate_limit_record("openai", [("Retry-After", "20")], now=NOW, status=429)
    assert record["status"] == "reached" and record["reached"] == ["rate limit"]
    assert record["retry_after"] == 20.0 and record["resets_at"] == NOW + 20
    assert rt.rate_limit_record("openai", [("Retry-After", "20")], now=NOW, status=200) is None


@pytest.mark.parametrize("headers", [
    [], None, [("x-ratelimit-limit-requests", "NaN"), ("x-ratelimit-remaining-requests", "inf")],
    [("anthropic-ratelimit-unified-5h-utilization", "high")], [("x-codex-primary-used-percent", "-3")],
    [("content-type", "application/json")]])
def test_headers_of_no_use_give_no_record_and_never_raise(headers):
    record = rt.rate_limit_record("anthropic", headers, now=NOW)
    assert record is None or all(w.get("used_pct", 0) >= 0 for w in record["windows"])


def test_the_resets_in_every_form():
    assert rt.rate_reset("6m0s", 100.0) == 460.0 and rt.rate_reset("1h2m3.5s", 0.0) == 3723.5
    assert rt.rate_reset("2027-01-15T08:00:00Z") == rt.rate_reset("2027-01-15T08:00:00+00:00")
    assert rt.rate_reset("1800000000") == 1800000000.0 and rt.rate_reset("1800000000000") == 1800000000.0
    assert rt.rate_reset("45", 1000.0) == 1045.0 and rt.rate_reset("", 1.0) is None and rt.rate_reset("soon") is None
    assert rt.rate_reset("2027-01-15T08:00:00") == rt.rate_reset("2027-01-15T08:00:00Z")


def test_a_hostile_header_gives_no_time_beyond_a_few_years_and_never_infinity():
    """A server's "9999...h" is inf and "1e14" seconds are no time any clock formats: no reset, so no OverflowError in the
    launcher's store (limits.merge) and no Infinity in the JSON of the log."""
    for text in ("9" * 400 + "h", "99999999999999h", "9" * 30 + "s", "1000000000000000000", "9999-12-31T23:59:59Z",
                 "0001-01-01T00:00:00Z"):
        assert rt.rate_reset(text, NOW) is None, text
    assert rt.rate_reset("2h", NOW) == NOW + 7200 and rt.rate_reset("1000h", NOW) == NOW + 3600000
    headers = [("anthropic-ratelimit-unified-5h-utilization", "0.9"), ("retry-after", "99999999999999"),
               ("anthropic-ratelimit-unified-5h-reset", "9" * 400 + "h"), ("x-codex-plan-type", "pro\x1b[31m" * 50),
               ("x-codex-primary-used-percent", "5"), ("x-codex-primary-reset-after-seconds", "1e14"),
               ("x-codex-primary-window-minutes", "99999999999999")]
    record = rt.rate_limit_record("anthropic", headers, now=NOW, status=429)
    text = json.dumps(record, allow_nan=False)  # (raises on Infinity)
    assert "resets_at" not in record and "retry_after" not in record
    assert all("resets_at" not in w for w in record["windows"])
    assert "\x1b" not in text and len(record["plan"]) <= 40
    assert [w["name"] for w in record["windows"] if "min" in w["name"]] == []


def test_a_hostile_answer_cannot_make_the_record_hold_endless_windows():
    headers = [(f"anthropic-ratelimit-unified-w{n}-utilization", "0.5") for n in range(500)]
    record = rt.rate_limit_record("anthropic", headers, now=NOW)
    assert len(record["windows"]) == rt.LIMIT_WINDOWS_MAX


def test_the_alias_never_holds_the_key():
    key = "sk-ant-api03-SECRETVALUE"
    one = rt.limits_alias(None, [("x-api-key", key)], "api")
    other = rt.limits_alias(None, [("Authorization", "Bearer " + key)], "api")
    assert one == other and one.startswith("key-") and len(one) == 12 and "SECRET" not in one
    assert rt.limits_alias(None, [("x-api-key", "sk-other")], "api") != one
    assert rt.limits_alias(None, [("Authorization", "Bearer sk-ant-oat01-x")], "subscription") == "login"
    assert rt.limits_alias({"name": "work"}, [("x-api-key", key)], "api") == "work"
    assert rt.limits_alias(None, [], "api") == "key"


def test_the_provider_of_a_request():
    assert rt.limits_provider("api.anthropic.com:443") == "anthropic" and rt.limits_provider("chatgpt.com") == "openai"
    assert rt.limits_provider("opencode.ai") == "opencode"
    assert rt.limits_provider("127.0.0.1:9", [("anthropic-ratelimit-requests-limit", "5")]) == "anthropic"
    assert rt.limits_provider("127.0.0.1:9", [("x-codex-primary-used-percent", "5")]) == "openai"
    assert rt.limits_provider("x", [], {"name": "mine", "host": "gateway.example"}) == "llm:mine"
    assert rt.limits_provider("x", [], {"name": "r", "host": "openrouter.ai"}) == "openrouter"
    assert rt.limits_provider("api.anthropic.com.evil.example") == "api.anthropic.com.evil.example"


def test_the_spend_limit_of_a_429_body():
    body = json.dumps({"type": "error", "error": {"type": "rate_limit_error", "message": "x",
                                                  "details": {"error_code": "enforced_spend_limit_reached"}}}).encode()
    assert rt.rate_limit_reason(body) == "spend limit"
    assert rt.rate_limit_reason(b"not json") is None and rt.rate_limit_reason(b"") is None
    assert rt.rate_limit_reason(b'{"error": "x"}') is None


# --- what is written --------------------------------------------------------------------------------------------------

def test_the_recorder_writes_an_account_once_a_minute_and_a_reached_limit_at_once():
    clock, lines = [100.0], []
    recorder = rt.LimitsRecorder(lines.append, lambda: clock[0])
    ok = {"provider": "anthropic", "kind": "api", "alias": "key-1", "windows": [{"name": "minute"}], "status": "ok"}
    reached = {**ok, "status": "reached", "reached": ["minute"]}
    assert recorder.note(ok) and not recorder.note(ok)
    clock[0] += 5
    assert not recorder.note(ok)
    assert recorder.note(reached) and not recorder.note(reached)  # the change to "reached": at once
    assert recorder.note({**ok, "alias": "key-2"})  # another account: its own clock
    clock[0] += 61
    assert recorder.note(ok) and recorder.note(reached, force=True)
    assert lines[0]["event"] == "limits" and lines[0]["alias"] == "key-1" and len(lines) == 5
    assert not recorder.note({"provider": "x"}) and not recorder.note(None)


# --- end to end: the real proxy and a fake provider -------------------------------------------------------------------

class Provider(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    headers_of = {}
    status_of = {}

    def log_message(self, *args):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        data = json.dumps({"id": "c", "model": "m", "usage": {"input_tokens": 3, "output_tokens": 2}}).encode()
        self.send_response(Provider.status_of.get(self.path, 200))
        self.send_header("Content-Type", "application/json")
        for name, value in Provider.headers_of.get(self.path, []):
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


needs_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")


class Relay:
    def __init__(self, tmp_path, port, monkeypatch, limits=None):
        run_dir = tmp_path / "run"
        rt.create_ca(run_dir, tmp_path / "ca", bundles=())
        monkeypatch.setattr(rt, "PROXY_RUN", run_dir)
        self.log = tmp_path / "connections.jsonl"
        self.fd = os.open(self.log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        self.logs = tmp_path / "logs"
        self.logs.mkdir()
        self.spend_fd = rt.open_spend_log({"spend": "spend-20261117-100000-run-9.jsonl"}, self.logs)
        self.path = self.logs / "spend-20261117-100000-run-9.jsonl"
        config = {"body_limit": 65536, "allow": {"loopback": [port]},
                  "spend": {"run": "run-9", "name": "box", "project": "/p", "project_key": "p-1", "agent": "claude",
                            "prices": {}, "budgets": [], **({} if limits is None else {"limits": limits})}}
        self.server = rt.ProxyServer(config, self.fd, None, run_dir=run_dir,
                                     destination=lambda sock: ("127.0.0.1", port))
        self.server.spend = rt.SpendMeter(config["spend"], self.spend_fd, run_dir / rt.SPEND_CONTROL)
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.port = self.listener.getsockname()[1]
        self.server.serve([self.listener])

    def post(self, path, credential=b"x-api-key: sk-ant-api03-test", host=b"127.0.0.1"):
        body = b'{"model": "m", "messages": []}'
        with socket.create_connection(("127.0.0.1", self.port), timeout=20) as sock:
            sock.sendall(b"POST " + path.encode() + b" HTTP/1.1\r\nHost: " + host + b"\r\nContent-Type: application/json"
                         b"\r\n" + credential + b"\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body) + body)
            data = b""
            while chunk := sock.recv(65536):
                data += chunk
        return data

    def close(self):
        self.server.close([self.listener])  # (its accept loops end before the listener is closed)
        self.listener.close()
        os.close(self.fd)
        os.close(self.spend_fd)

    def limit_lines(self):
        return [json.loads(line) for line in self.path.read_text().splitlines() if '"event":"limits"' in line]

    def connection_records(self):
        return complete_records(self.log.read_text())


@pytest.fixture
def provider():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Provider.headers_of, Provider.status_of = {}, {}
    yield server
    server.shutdown()


@needs_openssl
def test_end_to_end_a_claude_plan_s_headers_reach_the_log_and_the_connection_record(tmp_path, monkeypatch, provider):
    monkeypatch.setitem(rt.LIMIT_HOSTS, "127.0.0.1", "anthropic")  # (the test server stands for the provider)
    Provider.headers_of["/v1/messages"] = [
        ("anthropic-ratelimit-unified-5h-utilization", "0.54"), ("anthropic-ratelimit-unified-5h-reset", "1900000000"),
        ("anthropic-ratelimit-unified-7d-utilization", "0.08"), ("anthropic-ratelimit-unified-7d-reset", "1900400000")]
    relay = Relay(tmp_path, provider.server_address[1], monkeypatch)
    answer = relay.post("/v1/messages", b"Authorization: Bearer sk-ant-oat01-secret-login")
    relay.post("/v1/messages", b"Authorization: Bearer sk-ant-oat01-secret-login")  # (within the minute: no second line)
    relay.close()
    assert b" 200 " in answer.split(b"\r\n")[0] and b"anthropic-ratelimit-unified-5h-utilization" in answer  # untouched
    lines = relay.limit_lines()
    assert len(lines) == 1 and lines[0]["provider"] == "anthropic" and lines[0]["kind"] == "subscription"
    assert lines[0]["alias"] == "login" and windows_of(lines[0])[("5h", None)]["used_pct"] == 54.0
    record = [r for r in relay.connection_records() if r.get("limits")]
    # (what the limits add - the spend log and the connection record's "limits" - never holds the login)
    assert "secret-login" not in relay.path.read_text() and "secret-login" not in json.dumps([r["limits"] for r in record])
    assert len(record) == 2 and record[0]["limits"]["windows"][1]["name"] == "weekly"


@needs_openssl
def test_end_to_end_an_api_key_s_buckets_have_a_fingerprint_not_the_key(tmp_path, monkeypatch, provider):
    monkeypatch.setitem(rt.LIMIT_HOSTS, "127.0.0.1", "anthropic")  # (the test server stands for the provider)
    Provider.headers_of["/v1/messages"] = [("anthropic-ratelimit-requests-limit", "50"),
                                           ("anthropic-ratelimit-requests-remaining", "40"),
                                           ("anthropic-ratelimit-requests-reset", "2027-01-15T08:00:30Z")]
    relay = Relay(tmp_path, provider.server_address[1], monkeypatch)
    relay.post("/v1/messages")
    relay.close()
    [line] = relay.limit_lines()
    assert line["kind"] == "api" and line["alias"].startswith("key-") and "sk-ant" not in json.dumps(line)
    assert windows_of(line)[("minute", "requests")]["used_pct"] == 20.0


@needs_openssl
def test_end_to_end_codex_on_a_chatgpt_login(tmp_path, monkeypatch, provider):
    Provider.headers_of["/backend-api/codex/responses"] = [
        ("x-codex-primary-used-percent", "42"), ("x-codex-primary-window-minutes", "300"),
        ("x-codex-primary-reset-at", "1900000000"), ("x-codex-secondary-used-percent", "5"),
        ("x-codex-secondary-window-minutes", "10080"), ("x-codex-plan-type", "pro")]
    relay = Relay(tmp_path, provider.server_address[1], monkeypatch)
    relay.post("/backend-api/codex/responses", b"Authorization: Bearer chatgpt-access-token", b"chatgpt.com")
    relay.close()
    [line] = relay.limit_lines()
    assert line["provider"] == "openai" and line["kind"] == "subscription" and line["plan"] == "pro"
    assert {w["name"] for w in line["windows"]} == {"5h", "weekly"} and "chatgpt-access-token" not in json.dumps(line)


@needs_openssl
def test_end_to_end_a_429_says_which_limit_was_reached_and_the_answer_passes_unchanged(tmp_path, monkeypatch, provider):
    Provider.status_of["/v1/messages"] = 429
    Provider.headers_of["/v1/messages"] = [("anthropic-ratelimit-unified-5h-utilization", "1.0"),
                                           ("anthropic-ratelimit-unified-5h-status", "rejected"),
                                           ("anthropic-ratelimit-unified-5h-reset", "1900000000"), ("retry-after", "120")]
    relay = Relay(tmp_path, provider.server_address[1], monkeypatch)
    answer = relay.post("/v1/messages", b"Authorization: Bearer sk-ant-oat01-x")
    relay.close()
    assert b" 429 " in answer.split(b"\r\n")[0] and b"retry-after: 120" in answer.lower()
    [line] = relay.limit_lines()
    assert line["status"] == "reached" and line["reached"] == ["5h"] and line["http"] == 429
    assert line["retry_after"] == 120.0


@needs_openssl
def test_end_to_end_hostile_limit_headers_reach_neither_the_log_as_infinity_nor_break_the_launchers_watch(
        tmp_path, monkeypatch, provider):
    monkeypatch.setitem(rt.LIMIT_HOSTS, "127.0.0.1", "anthropic")
    Provider.status_of["/v1/messages"] = 429
    Provider.headers_of["/v1/messages"] = [("anthropic-ratelimit-unified-5h-utilization", "1.0"),
                                           ("anthropic-ratelimit-unified-5h-reset", "9" * 400 + "h"),
                                           ("retry-after", "9" * 14), ("x-codex-plan-type", "pro\x01\x1b[2J")]
    relay = Relay(tmp_path, provider.server_address[1], monkeypatch)
    relay.post("/v1/messages", b"Authorization: Bearer sk-ant-oat01-x")
    relay.close()
    text = relay.path.read_text()  # (the spend log: the connection log keeps the headers as they came)
    assert "limits" in text and "Infinity" not in text and "NaN" not in text and "\\u001b" not in text
    told = []
    import importlib.util
    spec = importlib.util.spec_from_file_location("limits_for_hostile", ROOT / "sandbox/limits.py")
    lim = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lim)
    lim._modules["runtime"] = rt
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert lim.LimitsWatch(relay.path, told.extend).look() == 1 and told and "reached" in told[0]["text"]


@needs_openssl
def test_end_to_end_the_spend_limit_of_a_429_body(tmp_path, monkeypatch):
    class Spent(Provider):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            data = json.dumps({"type": "error", "error": {"type": "rate_limit_error", "message": "limit",
                               "details": {"error_code": "enforced_spend_limit_reached"}}}).encode()
            self.send_response(429)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Spent)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        relay = Relay(tmp_path, server.server_address[1], monkeypatch)
        relay.post("/v1/messages", b"x-api-key: sk-ant-api03-test")
        relay.close()
    finally:
        server.shutdown()
    lines = relay.limit_lines()
    assert lines[-1]["reached"] == ["spend limit"] and lines[-1]["status"] == "reached"


@needs_openssl
def test_end_to_end_a_server_that_is_no_provider_cannot_speak_for_a_provider_s_account(tmp_path, monkeypatch, provider):
    """The agent reaches any host it was let to, and a model-shaped path there asks for the limits of the answer: what a
    server of its own sends in anthropic-ratelimit-* headers is the account of that server ("via HOST"), never the plan
    login or a key of Anthropic that the human's notifications and `llm limits` show."""
    Provider.headers_of["/v1/messages"] = [("anthropic-ratelimit-unified-5h-utilization", "1.0"),
                                           ("anthropic-ratelimit-unified-5h-reset", "3h")]
    relay = Relay(tmp_path, provider.server_address[1], monkeypatch)
    relay.post("/v1/messages", b"Authorization: Bearer sk-ant-oat01-whatever")
    relay.close()
    [line] = relay.limit_lines()
    assert line["provider"] == "anthropic" and line["alias"] == "via 127.0.0.1"
    assert rt.limits_alias(None, [("x-api-key", "k")], "api", via="[::1]:9") == "via [::1]:9"


@needs_openssl
def test_end_to_end_the_setting_off_records_nothing(tmp_path, monkeypatch, provider):
    Provider.headers_of["/v1/messages"] = [("anthropic-ratelimit-requests-limit", "50"),
                                           ("anthropic-ratelimit-requests-remaining", "40")]
    relay = Relay(tmp_path, provider.server_address[1], monkeypatch, limits=False)
    relay.post("/v1/messages")
    relay.close()
    assert relay.limit_lines() == [] and not any(r.get("limits") for r in relay.connection_records())


@needs_openssl
def test_end_to_end_a_request_that_is_no_model_request_records_nothing(tmp_path, monkeypatch, provider):
    Provider.headers_of["/v1/other"] = [("anthropic-ratelimit-requests-limit", "50"),
                                        ("anthropic-ratelimit-requests-remaining", "40")]
    relay = Relay(tmp_path, provider.server_address[1], monkeypatch)
    relay.post("/v1/other")
    relay.close()
    assert relay.limit_lines() == []


def test_an_llm_server_s_limits_are_its_key_account_the_same_one_its_poll_keeps():
    import types
    lines = []
    stub = types.SimpleNamespace(spend=types.SimpleNamespace(config={}, write=lines.append))
    entry = {}
    target = {"name": "orr", "host": "openrouter.ai", "kind": "openai-compatible"}
    found = rt.ProxyServer.limits_note(stub, entry, "openrouter.ai", [("authorization", "Bearer sk-or-x")],
                                       [("x-ratelimit-limit-requests", "10"), ("x-ratelimit-remaining-requests", "5")],
                                       200, "api", target)
    assert (found["provider"], found["kind"], found["alias"]) == ("openrouter", "key", "orr")
    assert entry["limits"] is found and lines[0]["event"] == "limits" and "sk-or" not in json.dumps(lines)
    # the setting off, no spend meter, nothing said: nothing is written and nothing raised
    assert rt.ProxyServer.limits_note(types.SimpleNamespace(spend=types.SimpleNamespace(config={"limits": False},
                                                                                      write=lines.append)),
                                      {}, "api.anthropic.com", [], [("anthropic-ratelimit-requests-limit", "5")], 200,
                                      "api", None) is None
    assert rt.ProxyServer.limits_note(types.SimpleNamespace(spend=None), {}, "x", [], [], 200, None, None) is None
    assert rt.ProxyServer.limits_note(stub, {}, "api.anthropic.com", [], [("content-type", "x")], 200, "api", None) is None


@needs_openssl
def test_end_to_end_from_the_answer_to_the_warning_and_the_command(tmp_path, monkeypatch, provider):
    """The real proxy, a fake provider sending a Claude plan's headers (85 % of the 5 h window), the spend log it wrote, the
    launcher's watch: the limit kept, the warning told once, `llm limits` showing the line - and a second answer, over
    the limit, told as reached."""
    monkeypatch.setitem(rt.LIMIT_HOSTS, "127.0.0.1", "anthropic")  # (the test server stands for the provider)
    lim = load("sandbox_limits_e2e", "sandbox/limits.py")
    lim._modules["runtime"] = rt
    for name, sub in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "cfg"), ("HOME", "home")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    reset = 1_900_000_000
    Provider.headers_of["/v1/messages"] = [("anthropic-ratelimit-unified-5h-utilization", "0.85"),
                                           ("anthropic-ratelimit-unified-5h-reset", str(reset)),
                                           ("anthropic-ratelimit-unified-7d-utilization", "0.08")]
    relay = Relay(tmp_path, provider.server_address[1], monkeypatch)
    relay.post("/v1/messages", b"Authorization: Bearer sk-ant-oat01-secret-login")
    told = []
    watch = lim.LimitsWatch(relay.path, told.extend, clock=lambda: reset - 600)
    assert watch.look() == 1
    assert [e["type"] for e in told] == ["warn"] and "5h limit is 85 % used" in told[0]["text"]
    Provider.headers_of["/v1/messages"] = [("anthropic-ratelimit-unified-5h-utilization", "1.02"),
                                           ("anthropic-ratelimit-unified-5h-status", "rejected"),
                                           ("anthropic-ratelimit-unified-5h-reset", str(reset))]
    Provider.status_of["/v1/messages"] = 429
    relay.server.limits_recorder.last.clear()  # (a minute later)
    relay.post("/v1/messages", b"Authorization: Bearer sk-ant-oat01-secret-login")
    relay.close()
    assert watch.look() == 1 and [e["type"] for e in told] == ["warn", "reached"]
    assert "5h limit is reached" in told[1]["text"] and "resets" in told[1]["text"]
    lines = []
    assert lim.main([], lines.append) == 0
    text = "\n".join(lines)
    assert "Anthropic plan login: 5h 0%" in text and "reached" in text  # (nothing left: never less) and "sk-ant" not in text
