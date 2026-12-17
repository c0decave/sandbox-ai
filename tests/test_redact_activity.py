"""The setting redact_activity (user 2026-12-10): the records of a start - the connection log, the LLM traffic log, the MCP
calls, the processes, the Activity timeline - keep what the agent sent and received by default (api.melious.ai's chat
requests showed many "[redacted]" fields: session_id, signature, a max_tokens string); true redacts them as before.

Off (the user, 2026-12-12): NOTHING is masked in any record - no pattern, no value of the run's secrets or canary
tokens - the proxy's records, the timeline, the process log, the MCP calls, the hooks' record. On: all of it masked.
Always masked, on or off: what is no record - a question's text, a safeguard warning, what the agent is told.
Every key here is assembled at run time and worthless."""
import importlib.util
import io
import json
from pathlib import Path
import shutil
import ssl
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_llm_traffic as tl  # noqa: E402
import test_proxy as tp  # noqa: E402
from test_proxy import pki  # noqa: E402,F401
from parts_source import module_source  # noqa: E402
from test_egress_dlp import API_TOKEN, GIT_TOKEN, OTHER_GITHUB, settings, world  # noqa: E402,F401
from launcher_source import launcher_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
rt = tp.rt


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launcher = load("sandbox_launcher_redact", "agent_sandbox.py")
activity = load("sandbox_activity_redact", "activity.py")
request_view = load("sandbox_request_view_redact", "request_view.py")
needs_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
# What the melious.ai request carried: fields whose names look like secrets and are none.
CHAT = {"model": "m", "max_tokens": "256", "session_id": "s-17", "signature": "sig-1",
        "messages": [{"role": "user", "content": "hello"}]}
REAL_KEY = "mk-" + "REAL0123456789abcdefXYZ"
PLACEHOLDER = "sandbox-ai-placeholder-0001"
CANARY = "canary-token-" + "0123456789abcdef"


@pytest.fixture(autouse=True)
def _off_again():
    """The flag is the process's: every test starts from the default and leaves it there."""
    rt.set_activity_redaction(False)
    tl.rt.set_activity_redaction(False)
    yield
    rt.set_activity_redaction(False)
    tl.rt.set_activity_redaction(False)


# -- the setting -------------------------------------------------------------------------------------------------

def test_the_default_is_off_and_the_key_is_known(monkeypatch):
    assert "redact_activity" in launcher.DEFAULTS_KEYS
    assert launcher.redact_activity(launcher.parse_args(["claude"])) is False
    assert rt.activity_redaction() is False


def test_the_options_win_over_the_default():
    on = launcher.parse_args(["claude", "--redact-activity"])
    assert launcher.redact_activity(on) is True
    a = launcher.parse_args(["claude", "--no-redact-activity"])
    a.redact_activity_default = True
    assert launcher.redact_activity(a) is False
    b = launcher.parse_args(["claude"])
    b.redact_activity_default = True
    assert launcher.redact_activity(b) is True
    b.redact_activity_default = "yes"  # (anything but true: off)
    assert launcher.redact_activity(b) is False


def test_the_proxy_configuration_carries_the_setting():
    for chosen, expected in ((["--redact-activity"], True), ([], False), (["--no-redact-activity"], False)):
        a = launcher.parse_args(["codex", *chosen])
        assert launcher.proxy_config(a, {}, "connections-x.jsonl")["redact_activity"] is expected
    a = launcher.parse_args(["codex"])
    a.redact_activity_default = True  # (your default, as the start read it)
    assert launcher.proxy_config(a, {}, "connections-x.jsonl")["redact_activity"] is True


def test_the_start_hands_the_setting_to_the_proxy_the_supervisor_and_the_gateways(monkeypatch):
    for chosen, expected in ((["--redact-activity"], True), ([], False), (["--no-redact-activity"], False)):
        a = launcher.parse_args(["claude", *chosen])
        assert launcher.mcp_relay_config(a, "x")["redact_activity"] is expected
    a = launcher.parse_args(["claude"])
    a.redact_activity_default = True
    assert launcher.mcp_relay_config(a, "x")["redact_activity"] is True


def test_a_defaults_file_takes_true_or_false_only(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "sandbox-ai" / "defaults.json"
    path.parent.mkdir()
    a = launcher.parse_args(["claude"])
    for good in (True, False):
        path.write_text(json.dumps({"version": 1, "redact_activity": good}))
        assert launcher.load_user_defaults(a)["redact_activity"] is good
    path.write_text(json.dumps({"version": 1, "redact_activity": "yes"}))
    with pytest.raises(ValueError, match="redact_activity is true or false"):
        launcher.load_user_defaults(a)


@needs_openssl
def test_a_proxy_takes_the_setting_from_its_configuration(tmp_path, pki):
    tp.Proxy(tmp_path, pki, 1, {"redact_activity": True}).close()
    assert rt.activity_redaction() is True
    tp.Proxy(tmp_path, pki, 1, {"redact_activity": False}).close()
    assert rt.activity_redaction() is False
    rt.set_activity_redaction(True)
    tp.Proxy(tmp_path, pki, 1, {}).close()  # (no word of it: as it was)
    assert rt.activity_redaction() is True


# -- the connection log through the real proxy -----------------------------------------------------------------

class Echo(tp.Handler):
    """Gives back what reached it - the real key a proxy put in, a cookie - so that a log could hold them."""
    seen = []

    def answer(self):
        length = int(self.headers.get("Content-Length") or 0)
        Echo.seen.append((dict(self.headers.items()), self.rfile.read(length)))
        body = json.dumps({"authorization": self.headers.get("Authorization"), "session_id": "srv-9",
                           "signature": "srv-sig", "max_tokens": "64"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Set-Cookie", "sid=cookie-value-123")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = answer


def chat_through_proxy(tmp_path, pki, config, request_headers=b""):
    """POST CHAT to a proxy of CONFIG; the connection log's text and its http record."""
    upstream = tp.serve(Echo, pki["server"])
    port = upstream.server_address[1]
    proxy = tp.Proxy(tmp_path, pki, port, {**config(port)})
    body = json.dumps(CHAT).encode()
    try:
        tp.https_request(proxy.port, pki["ca"],
                         b"POST /v1/chat/completions?token=u-123&q=x HTTP/1.1\r\nHost: example.test\r\n"
                         b"Content-Type: application/json\r\nCookie: sid=agent-cookie-9\r\n" + request_headers +
                         b"Content-Length: %d\r\nConnection: close\r\n\r\n" % len(body) + body)
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "http") if r.get("event") == "http")
        return proxy.log.read_text(), record
    finally:
        proxy.close()
        upstream.shutdown()


@needs_openssl
def test_off_the_records_keep_what_was_sent_and_received_logins_included(tmp_path, pki):
    """The user, 2026-12-11: redaction ONLY if enabled, NO MATTER which creds - what the agent sent and what the server
    answered stands in the record as it was, an Authorization header, a cookie and a Set-Cookie included."""
    text, record = chat_through_proxy(tmp_path, pki, lambda port: {}, b"Authorization: Bearer agent-login-value\r\n")
    body = json.loads(record["request"]["body"]["text"])
    assert body == CHAT  # session_id, signature and max_tokens "256": as the agent sent them
    assert record["url"].endswith("?token=u-123&q=x")  # the query as it was
    answer = json.loads(record["response"]["body"]["text"])
    assert answer["session_id"] == "srv-9" and answer["signature"] == "srv-sig" and answer["max_tokens"] == "64"
    headers = dict(record["request"]["headers"])
    assert headers["Authorization"] == "Bearer agent-login-value" and headers["Cookie"] == "sid=agent-cookie-9"
    assert dict(record["response"]["headers"])["Set-Cookie"] == "sid=cookie-value-123"


@needs_openssl
def test_on_the_records_are_redacted_as_before(tmp_path, pki):
    text, record = chat_through_proxy(tmp_path, pki, lambda port: {"redact_activity": True},
                                      b"Authorization: Bearer agent-login-value\r\n")
    body = json.loads(record["request"]["body"]["text"])
    assert body["session_id"] == "[redacted]" and body["signature"] == "[redacted]" and body["model"] == "m"
    assert body["max_tokens"] == "[redacted]"  # (a string under a name that has "token" in it: the present behaviour)
    assert record["url"].endswith("?token=[redacted]&q=x")
    assert json.loads(record["response"]["body"]["text"])["session_id"] == "[redacted]"
    assert dict(record["request"]["headers"])["Authorization"] == "[redacted]"
    assert "agent-login-value" not in json.dumps(record["request"])


@needs_openssl
@pytest.mark.parametrize("redact", [False, True])
def test_a_real_key_the_proxy_added_is_in_the_log_only_with_redaction_off(tmp_path, pki, redact):
    """--api-key: the proxy puts the key where the agent sent its placeholder; the server echoes it back. Redaction on:
    the real key is in no line; off (the user, 2026-12-11: nothing masked, the proxy's own keys too): as it went out."""
    Echo.seen = []

    def config(port):
        return {"redact_activity": redact, "api_keys": [{"name": "melious", "host": "example.test", "port": port,
                                                         "placeholder": PLACEHOLDER, "key": REAL_KEY}]}
    text, record = chat_through_proxy(tmp_path, pki, config, f"Authorization: Bearer {PLACEHOLDER}\r\n".encode())
    assert Echo.seen[-1][0]["Authorization"] == f"Bearer {REAL_KEY}"  # (it did go out on the wire)
    assert record["api_keys"] == ["melious"]
    if redact:
        assert REAL_KEY not in text
        assert PLACEHOLDER not in text  # (the Authorization header of the record is masked with the setting on)
        assert json.loads(record["response"]["body"]["text"])["authorization"] != f"Bearer {REAL_KEY}"
    else:
        assert dict(record["request"]["headers"])["Authorization"] == f"Bearer {PLACEHOLDER}"  # as the agent sent it
        assert json.loads(record["response"]["body"]["text"])["authorization"] == f"Bearer {REAL_KEY}"  # as received


@needs_openssl
@pytest.mark.parametrize("redact", [False, True])
def test_a_git_token_the_proxy_added_is_in_the_log_only_with_redaction_off(tmp_path, pki, redact):
    token = "tok-" + "GIT0123456789abcdefQRS"

    def config(port):
        return {"redact_activity": redact, "git_tokens": [{"host": "example.test", "port": port, "user": "x-access-token",
                                                           "token": token}]}
    upstream = tp.serve(tp.EchoAuthorization, pki["server"])
    port = upstream.server_address[1]
    proxy = tp.Proxy(tmp_path, pki, port, config(port))
    try:
        tp.https_request(proxy.port, pki["ca"], b"GET /o/r.git/info/refs?service=git-upload-pack HTTP/1.1\r\n"
                         b"Host: example.test\r\nConnection: close\r\n\r\n")
        proxy.records(until=lambda r: r.get("event") == "http")
        log = proxy.log.read_text()
    finally:
        proxy.close()
        upstream.shutdown()
    import base64
    login = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    assert (token not in log and login not in log) is redact  # (off: the echoed login as received)
    assert '"token_added": true' in log


@needs_openssl
@pytest.mark.parametrize("redact", [False, True])
def test_the_runs_registered_secrets_and_what_the_guard_found_are_masked_only_with_redaction(world, redact):  # noqa: F811
    world.start(settings(), redact_activity=redact)
    body = json.dumps({"session_id": "s-1", "token": API_TOKEN, "note": "hi",
                       "found": OTHER_GITHUB}).encode()  # (a registered value, and a token shape no one registered)
    assert world.send("paste.example", "/api/paste", body,
                      [f"Authorization: token {GIT_TOKEN}"]).startswith(b"HTTP/1.1 200")
    text = world.log.read_text()
    if redact:
        assert API_TOKEN not in text and GIT_TOKEN not in text and OTHER_GITHUB not in text
    else:  # (the user, 2026-12-11: redaction off masks nothing - the start's secrets as sent too)
        assert API_TOKEN in text and GIT_TOKEN in text and OTHER_GITHUB in text
    sent = json.loads(next(r for r in world.records(lambda r: r.get("event") == "http"))["request"]["body"]["text"])
    assert sent["note"] == "hi"
    assert (sent["session_id"] == "s-1") is (not redact)  # the rest depends on the setting


def test_canary_tokens_are_masked_in_every_line_a_log_writes_with_redaction_on():
    server = rt.ProxyServer.__new__(rt.ProxyServer)
    server.config = {"canary": {"forms": [[CANARY, "aws-key", "plain"], ["short", "x", "plain"]]}}
    server.secret_guard = None
    assert server.canary_secrets() == [CANARY]  # (a form shorter than 8 characters is none: the matcher's rule)
    before = rt.ACTIVITY_REDACTION["on"]
    try:
        rt.set_activity_redaction(True)
        assert CANARY in server.logged_secrets()
        rt.set_activity_redaction(False)
        assert server.logged_secrets() == []  # (off: nothing masked, the canaries too)
    finally:
        rt.set_activity_redaction(before)
    server.config = {}
    server._canary_secrets = None
    assert server.canary_secrets() == []


# -- the LLM traffic log -------------------------------------------------------------------------------------------

def traffic_text(tmp_path, redact, secrets=()):
    tl.rt.set_activity_redaction(redact)
    log, finish, path = tl.recorder(tmp_path, secrets=secrets, record_limit=1 << 16)
    document = {**CHAT, "messages": [{"role": "user", "content": f"use {secrets[0]} and {REAL_KEY}" if secrets else "x"}]}
    assert log.submit(tl.item(document, tl.rt.LlmAnswer("chat")))
    finish()
    return path.read_text()


def test_the_llm_traffic_log_keeps_the_fields_off_and_redacts_them_on(tmp_path):
    off = json.loads(traffic_text(tmp_path / "a", False).splitlines()[0]) if (tmp_path / "a").mkdir() is None else None
    assert off["request"]["session_id"] == "s-17" and off["request"]["signature"] == "sig-1"
    assert off["request"]["max_tokens"] == "256"
    (tmp_path / "b").mkdir()
    on = json.loads(traffic_text(tmp_path / "b", True).splitlines()[0])
    assert on["request"]["session_id"] == "[redacted]" and on["request"]["signature"] == "[redacted]"


@pytest.mark.parametrize("redact", [False, True])
def test_the_llm_traffic_log_never_holds_the_credential_the_proxy_adds(tmp_path, redact):
    own = "my-endpoint-" + "secret-value-77"
    text = traffic_text(tmp_path, redact, secrets=(own,))
    assert own not in text and "[redacted]" in text


# -- the activity timeline -----------------------------------------------------------------------------------------

def timeline(patterns, values=()):
    redact = activity.Redactor(values, patterns=patterns)
    event = activity.raw("tool", "run curl -H 'Authorization: Bearer abc.def.ghi-1234567' --token sk-" + "a" * 20,
                         details={"command": "export API_KEY=hunter2-value", "session_id": "s-1", "password": "pw-1",
                                  "max_tokens": "256", "env": {"HOME": "/root", "API_KEY": "hunter2-value"}})
    return activity.finalize(event, "run-1", "box", "claude", redact)


def test_the_timeline_keeps_what_the_agent_did_off_and_redacts_it_on():
    off = timeline(False)
    assert off["details"]["session_id"] == "s-1" and off["details"]["password"] == "pw-1"
    assert "hunter2-value" in off["details"]["command"] and "Bearer abc.def.ghi" in off["summary"]
    assert off["details"]["env"] == ["API_KEY", "HOME"]  # (an environment: its names only, either way)
    on = timeline(True)
    assert on["details"]["session_id"] == "s-1" and on["details"]["password"] == "[redacted]"
    assert "hunter2-value" not in on["details"]["command"] and "abc.def.ghi" not in on["summary"]


def test_the_timeline_masks_the_secret_values_and_the_canary_tokens_only_with_redaction_on():
    def record(patterns):
        event = activity.raw("tool", f"cat {CANARY}", details={"command": f"echo {API_TOKEN} {CANARY}"})
        return json.dumps(activity.finalize(event, "run-1", "box", "claude",
                                            activity.Redactor([API_TOKEN, CANARY], patterns=patterns)))
    on, off = record(True), record(False)
    assert API_TOKEN not in on and CANARY not in on and "[redacted]" in on
    assert API_TOKEN in off and CANARY in off and "[redacted]" not in off


def test_a_redactor_off_still_tells_the_launchers_log_the_values_it_learns(tmp_path):
    live = tmp_path / "secret-env.json"
    live.write_text(json.dumps({"given": [{"value": API_TOKEN}]}))
    learnt = []
    redact = activity.Redactor(live=live, learn=learnt.append, patterns=False)
    redact.refresh()
    assert learnt == [API_TOKEN] and redact(f"x {API_TOKEN}") == f"x {API_TOKEN}"  # (the launcher's log masks it itself)
    on = activity.Redactor(live=live, patterns=True)
    on.refresh()
    assert API_TOKEN not in on(f"x {API_TOKEN}")


def test_the_events_the_host_writes_later_follow_the_runs_setting(tmp_path):
    for flag in (False, True):
        log_dir = tmp_path / f"l{flag}"
        log_dir.mkdir()
        activity.component_event({"run": "run-1", "name": "box", "agent": "claude", "log_dir": str(log_dir),
                                  "redact_activity": flag}, "component-add", "Chromium password=hunter2hunter2")
        text = (log_dir / activity.ACTIVITY_FILE).read_text()
        assert ("hunter2hunter2" not in text) is flag


# -- the pieces ----------------------------------------------------------------------------------------------------

def test_record_text_headers_and_json_follow_the_setting():
    rt.set_activity_redaction(False)
    assert rt.record_text("password=abc123 api_key=zz") == "password=abc123 api_key=zz"
    assert rt.record_headers([["Authorization", "Bearer x"], ["X-Api-Key", "k"], ["Cookie", "a=b"],
                              ["Set-Cookie", "a=b"], ["X-Session", "s-1"], ["Accept", "*/*"]]) == [
        ["Authorization", "Bearer x"], ["X-Api-Key", "k"], ["Cookie", "a=b"], ["Set-Cookie", "a=b"],
        ["X-Session", "s-1"], ["Accept", "*/*"]]  # (off: exactly as sent or received, logins too)
    assert json.loads(rt.record_json({"session_id": "s", "n": 1})) == {"session_id": "s", "n": 1}
    assert rt.redacted_json({"session_id": "s"}) == '{"session_id": "[redacted]"}'  # a question's text: always
    rt.set_activity_redaction(True)
    assert rt.record_text("password=abc123") == "password=[redacted]"
    assert dict(rt.record_headers([["X-Session", "s-1"]]))["X-Session"] == "[redacted]"
    assert dict(rt.record_headers([["Authorization", "Bearer x"]]))["Authorization"] == "[redacted]"
    assert json.loads(rt.record_json({"session_id": "s"})) == {"session_id": "[redacted]"}


def test_a_body_the_log_keeps_as_base64_is_the_bytes_off_and_redacted_on():
    data = b"\x00\x01token=abcdef123456\xff"
    rt.set_activity_redaction(False)
    assert rt.body_record(data, len(data), [], 1000)["base64"] == __import__("base64").b64encode(data).decode()
    rt.set_activity_redaction(True)
    assert b"abcdef123456" not in __import__("base64").b64decode(rt.body_record(data, len(data), [], 1000)["base64"])


# -- the setting reaches a start on another host -----------------------------------------------------------------

def test_the_option_is_taken_by_every_agent_with_its_short_names():
    for agent in ("claude", "codex", "opencode"):
        assert launcher.parse_args([agent, "--redact-activity"]).redact_activity is True
        assert launcher.parse_args([agent, "-ra"]).redact_activity is True
        assert launcher.parse_args([agent, "-nr"]).redact_activity is False


def test_the_web_default_keys_agree_with_the_launcher():
    web = load("sandbox_webui_redact", "webui.py")
    assert "redact_activity" in web.DEFAULT_KEYS and "redact_activity" in launcher.DEFAULTS_KEYS


# -- the supervisor's records: processes and MCP calls --------------------------------------------------------------

def process_log(tmp_path, monkeypatch, redact, secret):
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path / "log")
    (tmp_path / "log").mkdir()
    proc = tmp_path / "proc"
    (proc / "7").mkdir(parents=True)
    (proc / "7" / "stat").write_text("7 (x) S 1 " + " ".join(["0"] * 17) + " 100 0 0")
    (proc / "7" / "cmdline").write_bytes(b"\0".join([b"curl", b"-H", f"Authorization: Bearer {OTHER_GITHUB}".encode(),
                                                      f"https://x.test/?token=u-1&k={secret}".encode()]) + b"\0")
    rt.set_activity_redaction(redact)

    class Stop:
        calls = 0

        def wait(self, interval):
            Stop.calls += 1
            return Stop.calls > 1
    rt.process_logger(Stop(), proc=proc, secret_values=[secret])
    return json.loads((tmp_path / "log/processes.jsonl").read_text().splitlines()[0])["command"]


def test_a_command_line_keeps_all_its_words_off_and_masks_them_on(tmp_path, monkeypatch):
    (tmp_path / "off").mkdir()
    off = process_log(tmp_path / "off", monkeypatch, False, API_TOKEN)
    assert OTHER_GITHUB in off and "token=u-1" in off and API_TOKEN in off and "[redacted]" not in off
    (tmp_path / "on").mkdir()
    on = process_log(tmp_path / "on", monkeypatch, True, API_TOKEN)
    assert OTHER_GITHUB not in on and "token=u-1" not in on and API_TOKEN not in on


def test_an_mcp_call_logs_its_arguments_as_sent_and_asks_with_them_redacted(monkeypatch):
    arguments = {"session_id": "s-1", "signature": "sig", "max_tokens": "256", "note": "hi"}
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)
    assert json.loads(rt.McpGateway.arguments(arguments)) == arguments  # the log: as sent
    assert json.loads(rt.McpGateway.arguments(arguments, False)) == {
        "session_id": "[redacted]", "signature": "[redacted]", "max_tokens": "[redacted]", "note": "hi"}  # a question
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)
    assert json.loads(rt.McpGateway.arguments(arguments))["session_id"] == "[redacted]"


def gateway_records(redact, arguments):
    rt.set_activity_redaction(redact)
    out = io.StringIO()
    gate = rt.McpGateway({"server": "files"}, out, values=[API_TOKEN])
    gate.decide("open_file", arguments, 1)
    return [json.loads(line.split(" ", 1)[1]) for line in out.getvalue().splitlines()
            if line.startswith("sandbox-ai-mcp-call ")]


def test_an_mcp_call_record_masks_the_runs_values_only_with_redaction_on():
    arguments = {"key": API_TOKEN, "note": "hi"}
    off, = gateway_records(False, arguments)
    assert API_TOKEN in off["arguments"] and "[redacted]" not in off["arguments"]
    on, = gateway_records(True, arguments)
    assert API_TOKEN not in on["arguments"] and "[redacted]" in on["arguments"]


def test_an_mcp_questions_text_masks_the_runs_values_either_way():
    asked = []
    for redact in (False, True):
        rt.set_activity_redaction(redact)
        rules = rt.Ruleset([{"name": "r", "version": 1, "mcp": [{"id": "a", "server": "*", "tool": "*", "decision": "ask"}]}])
        gate = rt.McpGateway({"server": "files", "rules": rules.rules if hasattr(rules, "rules") else []},
                             io.StringIO(), asker=lambda kind, question: asked.append(question) or {"decision": "deny"},
                             values=[API_TOKEN])
        gate.rules = rules
        gate.decide("open_file", {"key": API_TOKEN}, 1)
    assert len(asked) == 2
    for question in asked:
        assert API_TOKEN not in json.dumps(question) and "[redacted]" in json.dumps(question)


def test_the_hooks_record_masks_the_runs_values_only_with_redaction_on():
    server = rt.HookServer(rt.Ruleset([]), secret_values=[API_TOKEN])
    command = {"command": f"echo {API_TOKEN}"}
    rt.set_activity_redaction(False)
    assert API_TOKEN in server.text(command)
    rt.set_activity_redaction(True)
    assert API_TOKEN not in server.text(command)
    window, size = rt.arguments_window(command)  # what its question shows: masked either way
    for redact in (False, True):
        rt.set_activity_redaction(redact)
        assert API_TOKEN not in server.call({"input_window": window, "input_size": size}, command)[0]


def test_a_process_of_a_connection_keeps_its_command_off_and_a_question_about_it_never():
    record = {"process": {"pid": 3, "argv": ["curl", f"https://x.test/?k={API_TOKEN}"]}, "sandbox": {}}
    holder = type("Holder", (), {"who": rt.Attribution(secret_values=[API_TOKEN]),
                                 "resolve": staticmethod(lambda entry, timeout=None: None)})
    for redact in (False, True):
        rt.set_activity_redaction(redact)
        found = rt.ProxyServer.asked_by(holder, {"process": dict(record["process"]), "sandbox": {}})
        assert API_TOKEN not in json.dumps(found)
    tree = {"process": {"argv": ["x"], "tree": [{"pid": 1, "argv": [f"sh -c {API_TOKEN}"]}]}, "sandbox": {}}
    assert API_TOKEN not in json.dumps(rt.ProxyServer.asked_by(holder, tree))  # (the debug tree too)


def test_the_runs_record_says_its_setting_for_what_the_host_writes_later():
    source = launcher_source()
    assert '"redact_activity": redact_activity(a),' in source  # run.json: session events, bridge events, the canary log
    assert '"redact_activity": record.get("redact_activity") is True,' in module_source("bridge")
