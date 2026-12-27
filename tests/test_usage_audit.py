"""The audit of the usage numbers (user 2026-12-27: "the Claude subscription displays and calculations seem wrong, in
the Statistics for one"): the real connection proxy is fed what Anthropic's API sends a Claude plan login and an API
key today - a streamed Messages answer of claude-opus-5-6 with the prompt cache's detail, a token count, the plan's
anthropic-ratelimit-unified-* headers - and every number is followed from the spend and connection logs to
`sandbox-ai spend --json`, `sandbox-ai logs --json` and `sandbox-ai llm limits --json`. Never a real provider or key."""
import http.server
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_runtime_usage_audit", "sandbox/runtime.py")
spend = load("sandbox_spend_usage_audit", "sandbox/spend.py")
spend._modules["runtime"] = rt
TABLE = spend.builtin_prices()
RESET_5H, RESET_7D = 1_900_000_000, 1_900_400_000
ORG_A, ORG_B = "4f1d2c3b-0000-4000-8000-00000000000a", "4f1d2c3b-0000-4000-8000-00000000000b"


def sse(*events):
    return b"".join(f"event: {e['type']}\n".encode() + b"data: " + json.dumps(e).encode() + b"\n\n" for e in events)


# What the Messages API streams today (the cache's write split by TTL in usage.cache_creation; message_delta repeats the
# input counts beside the output's; server tools counted in usage.server_tool_use).
CLAUDE_STREAM = sse(
    {"type": "message_start", "message": {
        "id": "msg_01", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "content": [],
        "stop_reason": None, "usage": {"input_tokens": 3, "cache_creation_input_tokens": 2000,
                                       "cache_read_input_tokens": 50000,
                                       "cache_creation": {"ephemeral_5m_input_tokens": 0,
                                                          "ephemeral_1h_input_tokens": 2000},
                                       "output_tokens": 1, "service_tier": "standard"}}},
    {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
    {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Done."}},
    {"type": "content_block_stop", "index": 0},
    {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
     "usage": {"input_tokens": 3, "cache_creation_input_tokens": 2000, "cache_read_input_tokens": 50000,
               "output_tokens": 812, "server_tool_use": {"web_search_requests": 0}}},
    {"type": "message_stop"})
# claude-opus-5-6 at the claude-api skill's prices (cached 2026-12-10): USD 4 in, 20 out, 0.20 a cache read, a write
# for an hour 2 x in = 8 (per million tokens)
OPUS_56_COST = (3 * 4 + 50000 * 0.2 + 2000 * 8 + 812 * 20) / 1e6


def plan_headers(five, seven, opus, org):
    return [("anthropic-ratelimit-unified-status", "allowed"),
            ("anthropic-ratelimit-unified-5h-status", "allowed"),
            ("anthropic-ratelimit-unified-5h-utilization", str(five)),
            ("anthropic-ratelimit-unified-5h-reset", str(RESET_5H)),
            ("anthropic-ratelimit-unified-7d-status", "allowed"),
            ("anthropic-ratelimit-unified-7d-utilization", str(seven)),
            ("anthropic-ratelimit-unified-7d-reset", str(RESET_7D)),
            ("anthropic-ratelimit-unified-7d_opus-utilization", str(opus)),
            ("anthropic-ratelimit-unified-7d_opus-reset", str(RESET_7D)),
            ("anthropic-ratelimit-unified-representative-claim", "five_hour"),
            ("anthropic-ratelimit-unified-overage-status", "rejected"),
            ("anthropic-organization-id", org)]


class Anthropic(http.server.BaseHTTPRequestHandler):
    """A fake api.anthropic.com: the Messages stream above; a plan login's answer carries the plan's headers (two
    accounts: tokens ...-a and ...-b), a key's the per-minute buckets; count_tokens answers its count."""
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        auth = self.headers.get("Authorization") or ""
        if self.path.startswith("/v1/messages/count_tokens"):
            data, kind, extra = json.dumps({"input_tokens": 52003}).encode(), "application/json", []
        else:
            data, kind = CLAUDE_STREAM, "text/event-stream"
            extra = plan_headers(0.42, 0.13, 0.2, ORG_A) if auth.endswith("-a") else \
                plan_headers(0.9, 0.5, 0.6, ORG_B) if auth.endswith("-b") else \
                [("anthropic-ratelimit-requests-limit", "50"), ("anthropic-ratelimit-requests-remaining", "49"),
                 ("anthropic-organization-id", ORG_A)]
        self.send_response(200)
        self.send_header("Content-Type", kind)
        for name, value in extra:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Relay:
    """The real ProxyServer with the spend meter (the built-in prices), its connection and spend logs in a project's
    log folder as a start keeps them; the fake provider stands for api.anthropic.com."""

    def __init__(self, folder, port, monkeypatch):
        run_dir = folder.parent / "run"
        rt.create_ca(run_dir, folder.parent / "ca", bundles=())
        monkeypatch.setattr(rt, "PROXY_RUN", run_dir)
        monkeypatch.setitem(rt.LIMIT_HOSTS, "127.0.0.1", "anthropic")
        monkeypatch.setitem(rt.SPEND_HOSTS, "127.0.0.1", "anthropic")
        self.log = folder / "connections-20261227-100000-run-7.jsonl"
        self.fd = os.open(self.log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        self.spend_fd = rt.open_spend_log({"spend": "spend-20261227-100000-run-7.jsonl"}, folder)
        self.path = folder / "spend-20261227-100000-run-7.jsonl"
        config = {"body_limit": 65536, "allow": {"loopback": [port]},
                  "spend": {"run": "run-7", "name": "box", "project": "/home/me/proj", "project_key": "proj-1",
                            "agent": "claude", "prices": TABLE, "budgets": []}}
        self.server = rt.ProxyServer(config, self.fd, None, run_dir=run_dir,
                                     destination=lambda sock: ("127.0.0.1", port))
        self.server.spend = rt.SpendMeter(config["spend"], self.spend_fd, run_dir / rt.SPEND_CONTROL)
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.port = self.listener.getsockname()[1]
        self.server.serve([self.listener])

    def post(self, path, credential):
        body = json.dumps({"model": "claude-opus-5-6", "max_tokens": 32000, "stream": True,
                           "messages": [{"role": "user", "content": "hi"}]}).encode()
        with socket.create_connection(("127.0.0.1", self.port), timeout=20) as sock:
            sock.sendall(b"POST " + path.encode() + b" HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
                         b"anthropic-version: 2023-06-01\r\nanthropic-beta: oauth-2025-04-20\r\n" + credential +
                         b"\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body) + body)
            data = b""
            while chunk := sock.recv(65536):
                data += chunk
        return data

    def close(self):
        self.server.close([self.listener])
        self.listener.close()
        os.close(self.fd)
        os.close(self.spend_fd)


needs_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
PLAN_A = b"Authorization: Bearer sk-ant-oat01-test-a"
PLAN_B = b"Authorization: Bearer sk-ant-oat01-test-b"
KEY = b"x-api-key: sk-ant-api03-fixture-key"


def sandbox_ai(home, *argv):
    env = {**os.environ, "XDG_CONFIG_HOME": str(home / "cfg"), "XDG_STATE_HOME": str(home / "state"),
           "XDG_DATA_HOME": str(home / "data"), "HOME": str(home / "home"), "NO_COLOR": "1",
           "SANDBOX_AI_SECRETS": "file"}
    return subprocess.run([str(ROOT / "sandbox-ai"), *argv], capture_output=True, text=True, env=env, timeout=120)


@pytest.fixture(scope="module")
def ran(tmp_path_factory):
    """One run: two requests of plan login A, one of plan login B, one with an API key, two token counts."""
    home = tmp_path_factory.mktemp("audit")
    folder = home / "state" / "sandbox-ai" / "logs" / "proj-0123456789ab"
    folder.mkdir(parents=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Anthropic)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch = pytest.MonkeyPatch()
    try:
        relay = Relay(folder, server.server_address[1], monkeypatch)
        answers = [relay.post("/v1/messages?beta=true", PLAN_A),
                   relay.post("/v1/messages/count_tokens?beta=true", PLAN_A),
                   relay.post("/v1/messages?beta=true", PLAN_B), relay.post("/v1/messages?beta=true", KEY),
                   relay.post("/v1/messages/count_tokens", KEY)]
        relay.server.limits_recorder.last.clear()  # (a minute later: account A told again)
        answers.append(relay.post("/v1/messages?beta=true", PLAN_A))
        relay.close()
    finally:
        server.shutdown()
        monkeypatch.undo()
    assert all(b" 200 " in a.split(b"\r\n")[0] for a in answers)
    assert b"message_stop" in answers[0]  # (streamed through whole)
    return home, folder, relay


@needs_openssl
def test_the_spend_log_counts_each_answer_once_with_the_cache_split_and_its_billing(ran):
    _, _, relay = ran
    requests = [json.loads(line) for line in relay.path.read_text().splitlines() if '"event"' not in line]
    # the token counts are free and say no usage: never a model request of the spend
    assert [r["billing"] for r in requests] == ["subscription", "subscription", "api", "subscription"]
    for record in requests:
        assert (record["in"], record["cached"], record["write"], record["write_1h"], record["out"]) == \
            (3, 50000, 2000, 2000, 812), record
        assert record["model"] == "claude-opus-5-6" and record["provider"] == "anthropic"
    assert all(r["usd"] is None for r in requests if r["billing"] == "subscription")  # never a price per token
    # today's Opus is priced (it was "unknown": the table had no claude-opus-5-6)
    assert requests[2]["usd"] == pytest.approx(OPUS_56_COST)


@needs_openssl
def test_spend_json_shows_the_plan_s_tokens_as_subscription_and_the_key_s_price(ran):
    home, _, _ = ran
    found = sandbox_ai(home, "spend", "--by", "billing", "--json")
    assert found.returncode == 0, found.stderr
    rows = {row["key"]: row for row in json.loads(found.stdout)["rows"]}
    assert rows["subscription"]["requests"] == 3 and rows["subscription"]["usd"] == 0
    assert rows["subscription"]["cached"] == 150000 and rows["subscription"]["out"] == 3 * 812
    assert rows["api"]["usd"] == pytest.approx(OPUS_56_COST, abs=1e-6) and rows["api"]["unknown"] == 0
    text = sandbox_ai(home, "spend", "--by", "billing")
    assert text.returncode == 0, text.stderr
    assert "no price for claude-opus-5-6" not in text.stdout and "USD 0.04" in text.stdout


@needs_openssl
def test_logs_json_tokens_are_the_kinds_of_tokens_not_the_api_s_raw_counters(ran):
    """The Statistics' Tokens table: what was sent, read from and written to the cache, and the output - the sum of the
    API's counters by name (input_tokens beside cache_read_input_tokens, ephemeral_1h_input_tokens beside
    cache_creation_input_tokens, OpenAI's total_tokens beside prompt_tokens) was neither."""
    home, folder, _ = ran
    found = sandbox_ai(home, "logs", str(folder), "--json")
    assert found.returncode == 0, found.stderr
    seen = json.loads(found.stdout)["telemetry"]
    assert seen["model_calls"] == {"claude-opus-5-6": 4}
    assert seen["tokens"] == {"in": 12, "cached": 200000, "write": 8000, "write_1h": 8000, "out": 3248}
    spent = seen["spend"]
    assert spent["total"]["requests"] == 4 and spent["total"]["subscription"] == 3
    [row] = spent["models"]
    # the same numbers as the Tokens table: both read the same answers
    assert (row["in"], row["cached"], row["write"], row["out"]) == (12, 200000, 8000, 3248)
    assert row["cost"] == "USD 0.04 + subscription" and spent["total"]["usd"] == pytest.approx(OPUS_56_COST, abs=1e-6)
    text = sandbox_ai(home, "logs", str(folder))
    assert "input_tokens" not in text.stdout and "cache read 200000" in text.stdout, text.stdout


def test_today_s_models_have_a_price_and_one_the_table_does_not_name_has_none():
    for model, price in (("claude-opus-5-6", (4, 20, 0.2, 5, 8)), ("claude-sonnet-5-6", (2, 10, 0.1, 2.5, 4)),
                         ("claude-haiku-5-5", (0.1, 0.5, 0.01, 0.125, 0.2))):
        found = rt.spend_price(TABLE, "anthropic", model)
        assert found and found[1] == model, model
        assert tuple(found[2][k] for k in ("in", "out", "cached", "write", "write_1h")) == price, model
    # never the price of a neighbour: claude-opus-5-7 is no claude-opus-5 (USD 5/25) - its own entry or none
    assert rt.spend_price(TABLE, "anthropic", "claude-opus-5-7") is None
    assert rt.spend_price(TABLE, "anthropic", "anthropic.claude-sonnet-5-6")[1] == "claude-sonnet-5-6"


@needs_openssl
def test_two_plan_logins_are_two_accounts_with_their_own_windows(ran):
    """Two Claude plan logins (a session's own and the central one) used to be one record "login": the bars of one
    showed the other's 5 h and weekly use in turn."""
    home, _, relay = ran
    lim = load("sandbox_limits_usage_audit", "sandbox/limits.py")
    lim._modules["runtime"] = rt
    lines = [json.loads(line) for line in relay.path.read_text().splitlines() if '"event":"limits"' in line]
    plans = [line for line in lines if line["kind"] == "subscription"]
    assert len({line["alias"] for line in plans}) == 2 and all(line["alias"].startswith("login-") for line in plans)
    assert ORG_A not in relay.path.read_text()  # (a fingerprint of the account, never its id)
    env = {"XDG_STATE_HOME": str(home / "state"), "XDG_CONFIG_HOME": str(home / "cfg"), "HOME": str(home / "home")}
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        watch = lim.LimitsWatch(relay.path, lambda events: None, clock=lambda: RESET_5H - 3600)
        watch.look()
    finally:
        for key, value in old.items():
            os.environ.pop(key) if value is None else os.environ.__setitem__(key, value)
    found = sandbox_ai(home, "llm", "limits", "--json")
    assert found.returncode == 0, found.stderr
    accounts = [a for a in json.loads(found.stdout)["accounts"] if a["kind"] == "subscription"]
    assert len(accounts) == 2
    by_five = sorted(accounts, key=lambda a: [w for w in a["windows"] if w["name"] == "5h"][0]["used_pct"])
    assert [w["used_pct"] for w in by_five[0]["windows"] if w["name"] == "5h"] == [42.0]
    assert [w["used_pct"] for w in by_five[1]["windows"] if w["name"] == "5h"] == [90.0]
    # the weekly Opus window has the name a poll gives it (weekly-opus): one window, its own words
    assert {w["name"] for w in by_five[0]["windows"]} == {"5h", "weekly", "weekly-opus"}
    assert by_five[0]["label"].startswith("Claude plan login")


WEB = ROOT / "sandbox" / "web"
WEB_DRIVER = r"""
const fs = require("fs"), vm = require("vm"), path = require("path");
const [,, appjs, language] = process.argv;
const source = fs.readFileSync(appjs, "utf8");
const cut = (start) => { const at = source.indexOf(start); return source.slice(at, source.indexOf("\n}\n", at) + 3); };
const limits = source.slice(source.indexOf("const LIMIT_WORDS"), source.indexOf("function usageLimitsView"));
const context = vm.createContext({ localStorage: { getItem: () => null, setItem() {} }, navigator: { language },
  console });
const dir = path.dirname(appjs);
vm.runInContext(fs.readFileSync(path.join(dir, "i18n.js"), "utf8"), context);
vm.runInContext(cut("function spendCost(") + limits, context);
vm.runInContext("LANGUAGE = " + JSON.stringify(language), context);
console.log(JSON.stringify(vm.runInContext(`[
  spendCost({ usd: 0.0067, requests: 1 }), spendCost({ usd: 0.042252, requests: 4, subscription: 3 }),
  spendCost({ usd: 0, requests: 3, subscription: 3 }), spendCost({ usd: 12.5, requests: 9 }),
  limitLabel({ provider: "anthropic", kind: "subscription", alias: "login" }),
  limitLabel({ provider: "anthropic", kind: "subscription", alias: "login-1a2b3c4d" }),
  limitLabel({ provider: "openai", kind: "subscription", alias: "login" }),
  limitLabel({ provider: "anthropic", kind: "api", alias: "key-a1b2c3d4" })]`, context)));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_web_says_the_cost_and_the_accounts_as_the_command_does(tmp_path):
    """The web interface's words (spendCost, limitLabel) are spend.cost_text's and limits.account_label's: four places
    below a cent, a plan login's requests "subscription", a plan login by its product and its account's fingerprint."""
    driver = tmp_path / "driver.js"
    driver.write_text(WEB_DRIVER)
    done = subprocess.run(["node", str(driver), str(WEB / "app.js"), "en"], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    lim = load("sandbox_limits_usage_audit_web", "sandbox/limits.py")
    rows = [{"usd": 0.0067, "requests": 1}, {"usd": 0.042252, "requests": 4, "subscription": 3},
            {"usd": 0.0, "requests": 3, "subscription": 3}, {"usd": 12.5, "requests": 9}]
    expected = [spend.cost_text({"unknown": 0, "local": 0, "subscription": 0, **row}) for row in rows] + [
        lim.account_label("anthropic", "subscription", "login"),
        lim.account_label("anthropic", "subscription", "login-1a2b3c4d"),
        lim.account_label("openai", "subscription", "login"), lim.account_label("anthropic", "api", "key-a1b2c3d4")]
    found = json.loads(done.stdout)
    # (the web joins the parts with " + " as the app does; the command's text "USD 0.04 + subscription" is the same)
    assert found == expected, (found, expected)
    assert found[:4] == ["USD 0.0067", "USD 0.04 + subscription", "subscription", "USD 12.50"]
    assert found[4:] == ["Claude plan login", "Claude plan login 1a2b3c4d", "ChatGPT plan login",
                         "Anthropic API key key-a1b2c3d4"]


@needs_openssl
def test_a_poll_of_a_plan_login_is_the_account_its_answers_are(ran):
    """The poll of the central Claude login (/api/oauth/usage) names the account as its answers' headers do: one
    account with both readings, not a second card "Claude plan login" beside "Claude plan login 1a2b3c4d"."""
    _, _, relay = ran
    lim = load("sandbox_limits_usage_audit_poll", "sandbox/limits.py")
    lim._modules["runtime"] = rt
    body = json.dumps({"five_hour": {"utilization": 42.0, "resets_at": "2030-03-17T17:46:40Z"},
                       "seven_day": {"utilization": 13.0}}).encode()
    job = lim.subscription_job("claude", lambda: ("fixture-access", None))
    record = job.run(lambda url, headers: (200, {"anthropic-organization-id": ORG_A}, body), RESET_5H - 3600)
    lines = [json.loads(line) for line in relay.path.read_text().splitlines() if '"event":"limits"' in line]
    first = [line["alias"] for line in lines if line["kind"] == "subscription"][0]  # (login A's answers)
    assert record["alias"] == first == rt.limits_login_alias(ORG_A) and job.alias == first
    # a ChatGPT plan by its account id, as Codex's requests send it
    chatgpt = lim.subscription_job("codex", lambda: ("fixture-access", "acct-1"))
    found = chatgpt.run(lambda url, headers: (200, {}, json.dumps({"rate_limit": {"primary_window": {
        "used_percent": 5, "limit_window_seconds": 18000}}}).encode()), RESET_5H - 3600)
    assert found["alias"] == rt.limits_alias(None, [("chatgpt-account-id", "acct-1")], "subscription",
                                             account=rt.limits_account([("chatgpt-account-id", "acct-1")], []))
