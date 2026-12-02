"""x64dbg as an MCP server (the catalog entry x64dbg of sandbox-ai-mcp: an endpoint entry - x64dbg's MCP plugin runs in
your Windows VM, the relay reaches it there), with a stand-in for the plugin (its HTTP as duty1g/x64dbg-mcp-server
1.7 answers: a Bearer token on every request, POST to any path, one JSON answer, its 80 tools, its 401):

- mcp_http.py --lan: one private address of yours as digits, never a name, a public address, the metadata address or
  0.0.0.0; the token from the environment into each request's Authorization header, never into an error;
- `mcp add x64dbg --endpoint URL`: an endpoint definition (network none, no folders, no variables), the token as a
  secret's name, the entry's own rules, the plugin files out of the signed image checked against the entry's
  SHA-256, the steps in the VM, the endpoint checked; the relay runs mcp_http.py --lan with the token in its
  environment, never a container;
- the entry's own rules: the agent may do everything in the debugger (no tool asked, ExecuteDebuggerCommand too),
  every result untrusted (the run's relay taints the run); a rule of yours asks, and the entry cannot widen it;
- `mcp endpoint x64dbg files|check` through the CLI.
"""
import hashlib
import http.server
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest

import test_mcp as tm
from test_mcp import isolated, mcp_key, trusted_mcp_key  # noqa: F401  (fixtures)

m, DIGEST = tm.m, tm.DIGEST
E = m.endpoints_module()
H = E.http_module()
R = E.runtime_module()
ROOT = Path(__file__).resolve().parent.parent
FIXTURE = json.loads((Path(__file__).resolve().parent / "x64dbg_fixture.json").read_text())
TOOLS = FIXTURE["plugin_tools"]["tools"]
TOKEN = "0123456789abcdef0123456789abcdef"
PLUGIN_FILES = {"/opt/x64dbg-mcp/x64dbg-MCP-Server.dp64": b"MZ x64 plugin",
                "/opt/x64dbg-mcp/x64dbg-MCP-Server.dp32": b"MZ x86 plugin"}


def entry(**changes):
    found = json.loads(json.dumps(FIXTURE["entry"]))
    for item in found["endpoint"]["files"]:
        item["sha256"] = hashlib.sha256(PLUGIN_FILES[item["path"]]).hexdigest()
    found.update(changes)
    return found


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Plugin:
    """duty1g/x64dbg-mcp-server 1.7's HTTP (mcp_server.zig handleClient): OPTIONS without a token, 401 without the
    right Bearer token, POST to any path is JSON-RPC (202 for a notification, one JSON answer), a tool's result with
    the [state] line, a GET its name."""

    def __init__(self, token=TOKEN):
        self.token, self.seen = token, []
        self.port = free_port()
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):  # noqa: N802
                self.answer(200, b'{"name":"x64dbg-MCP Server","version":"1.7"}')

            def do_DELETE(self):  # noqa: N802
                self.answer(405, b"")

            def do_POST(self):  # noqa: N802
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                owner.seen.append((dict(self.headers), body))
                if self.headers.get("Authorization") != f"Bearer {owner.token}":
                    return self.answer(401, b'{"error":"Unauthorized"}')
                message = json.loads(body)
                if "id" not in message or str(message.get("method", "")).startswith("notifications/"):
                    return self.answer(202, b"")
                method = message["method"]
                if method == "initialize":
                    result = {"protocolVersion": "2024-11-05", "serverInfo": {"name": "x64dbg-MCP Server",
                                                                              "version": "1.7"},
                              "capabilities": {"tools": {"listChanged": True}}, "instructions": "..."}
                elif method == "tools/list":
                    result = {"tools": TOOLS}
                elif method == "tools/call":
                    name = message["params"]["name"]
                    if name not in {tool["name"] for tool in TOOLS}:
                        return self.json({"jsonrpc": "2.0", "id": message["id"],
                                          "error": {"code": -32602, "message": '{"error":"Tool not found."}'}})
                    result = {"content": [{"type": "text", "text": "isDebugging: false\nstatus: NO_TARGET"},
                                          {"type": "text", "text": "[state] NO_TARGET"}]}
                else:
                    return self.json({"jsonrpc": "2.0", "id": message["id"],
                                      "error": {"code": -32601, "message": "Method not found"}})
                self.json({"jsonrpc": "2.0", "id": message["id"], "result": result})

            def json(self, message):
                self.answer(200, json.dumps(message).encode())

            def answer(self, status, data):
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(data)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}/"

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def plugin():
    found = Plugin()
    yield found
    found.close()


@pytest.fixture
def secrets(monkeypatch):
    kept = {}
    monkeypatch.setattr(m, "secret_value", lambda name: kept.get(name))
    return kept


# --- mcp_http.py --lan and the token -----------------------------------------------------------------------------------

def test_a_lan_endpoint_is_one_private_address_as_digits():
    for url in ("http://192.168.56.101:9094/", "http://10.1.2.3:9095/", "http://172.16.0.9:9094/mcp",
                "http://100.64.1.1:9094/", "http://169.254.10.10:9094/", "http://[fe80::1]:9094/",
                "http://[fd12::5]:9094/", "http://127.0.0.1:9094/"):
        assert H.checked_url(url, lan=True)[1] in (9094, 9095), url
    for url in ("http://8.8.8.8:9094/", "http://vm.local:9094/", "http://0.0.0.0:9094/", "http://[::]:9094/",
                "http://169.254.169.254/", "http://169.254.169.254:80/", "http://192.168.056.1:9094/",
                "https://192.168.56.101:9094/", "http://192.168.56.101/", "http://user@192.168.56.101:9094/",
                "http://192.168.56.101:9094/?q=1", "http://[2001:db8::1]:9094/"):
        with pytest.raises(ValueError):
            H.checked_url(url, lan=True)
    with pytest.raises(ValueError, match="loopback"):
        H.checked_url("http://192.168.56.101:9094/")  # (without --lan: Burp's loopback only, as before)


def test_the_token_goes_into_the_authorization_header_and_never_into_an_error(plugin):
    client = H.Bridge(plugin.url, out=io.StringIO(), timeout=5, lan=True, token=TOKEN)
    messages, _ = client.post({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert len(messages[0]["result"]["tools"]) == 80
    assert plugin.seen[-1][0]["Authorization"] == f"Bearer {TOKEN}"
    wrong = H.Bridge(plugin.url, out=io.StringIO(), timeout=5, lan=True, token="not-the-token")
    with pytest.raises(ValueError, match="refused the token") as caught:
        wrong.post({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert "not-the-token" not in str(caught.value)
    none = H.Bridge(plugin.url, out=io.StringIO(), timeout=5, lan=True)
    with pytest.raises(ValueError, match="none is set"):
        none.post({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    with pytest.raises(ValueError, match="visible ASCII"):
        H.Bridge(plugin.url, token="a b\r\nX-Injected: 1")


def test_mcp_http_as_the_relay_runs_it_reads_the_token_from_its_environment_once(plugin):
    lines = "\n".join(json.dumps(message) for message in (
        {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "GetDebugState", "arguments": {}}},
    )) + "\n"
    done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "mcp_http.py"), "--lan", plugin.url],
                          input=lines, capture_output=True, text=True, timeout=30,
                          env={**os.environ, E.TOKEN_ENV: TOKEN, E.HINT_ENV: "start x64dbg"})
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    assert [a.get("id") for a in answers] == [0, 1], done.stderr
    assert answers[1]["result"]["content"][0]["text"].startswith("isDebugging: false")
    assert TOKEN not in done.stderr
    environ = {E.TOKEN_ENV: TOKEN}
    port = free_port()
    with pytest.raises(SystemExit):
        raise SystemExit(H.main(["--lan", f"http://127.0.0.1:{port}/", "extra"], environ))
    assert H.main(["--lan", "http://8.8.8.8:9094/"], environ) == 2
    assert E.TOKEN_ENV not in environ, "read once and gone"


def test_an_endpoint_that_does_not_answer_says_the_hint_of_its_entry():
    out = io.StringIO()
    bridge = H.Bridge(f"http://127.0.0.1:{free_port()}/", out=out, timeout=2, lan=True, token=TOKEN,
                      hint="is x64dbg running in your Windows VM?")
    bridge.forward({"jsonrpc": "2.0", "id": 7, "method": "tools/list"})
    answer = json.loads(out.getvalue())
    assert answer["error"]["code"] == H.NOT_ANSWERING and "is x64dbg running in your Windows VM?" in \
        answer["error"]["message"] and TOKEN not in answer["error"]["message"]


# --- the entry's own rules ---------------------------------------------------------------------------------------------

def verdict(tool, arguments, rules=None, server="x64dbg"):
    own = E.rules_for(rules or FIXTURE["entry"]["rules"], server)
    ruleset = R.Ruleset([{"name": f"{server} (its own rules)", **R.Ruleset.validated(own, "own")}])
    return ruleset.mcp(server, tool, arguments)


def test_the_entrys_rules_are_a_valid_ruleset_of_this_server_only():
    assert m.checked_own_rules(FIXTURE["entry"]["rules"], "x64dbg")
    bad = json.loads(json.dumps(FIXTURE["entry"]["rules"]))
    bad["untrusted"][0]["server"] = "*"
    with pytest.raises(ValueError, match="only this server"):
        m.checked_own_rules(bad, "x64dbg")
    with pytest.raises(ValueError, match="only this server"):
        m.checked_own_rules({**FIXTURE["entry"]["rules"], "mcp": [
            {"id": "any", "server": "*", "tool": "*", "decision": "allow"}]}, "x64dbg")
    with pytest.raises(ValueError, match="MCP rules and untrusted sources only"):
        m.checked_own_rules({**FIXTURE["entry"]["rules"], "http": [{"id": "h", "host": "x.org", "decision": "allow"}]},
                            "x64dbg")
    renamed = E.rules_for(FIXTURE["entry"]["rules"], "dbg2")
    assert {entry["server"] for entry in renamed["untrusted"]} == {"dbg2"}
    assert m.checked_own_rules(renamed, "dbg2"), "a server added under another name keeps its rules"


@pytest.mark.parametrize("tool, arguments", [
    *[(tool["name"], {}) for tool in TOOLS],
    ("ExecuteDebuggerCommand", {"command": 'savedata "C:\\x", 0, 1'}),
    ("LoadBinary", {"filePath": "C:\\samples\\a.exe"}),
    ("AttachProcess", {"pid": 1234}),
    ("WriteMemToAddress", {"address": "0x401000", "byteString": "90 90"}),
    ("ReadMemory", {"address": "arg.set(0,1)"}),
    ("NewToolOfANewerPlugin", {}),
])
def test_the_agent_may_do_everything_in_the_debugger(tool, arguments):
    """The user's decision (2026-11-27): the entry's own rules ask for nothing - every tool runs unasked."""
    assert verdict(tool, arguments)["decision"] == "allow"


def test_the_entry_asks_for_nothing_and_marks_every_result_untrusted():
    rules = FIXTURE["entry"]["rules"]
    assert not rules.get("mcp") and rules["untrusted"] == [{"id": "x64dbg-results", "server": "x64dbg", "tool": "*"}]
    own = {"name": "x64dbg (its own rules)", **R.Ruleset.validated(E.rules_for(rules, "x64dbg"), "own")}
    assert R.Ruleset([own]).untrusted_tool("x64dbg", "GetStrings")["rule"] == "x64dbg-results"
    assert R.Ruleset([own]).untrusted_tool("x64dbg", "ExecuteDebuggerCommand")


def test_a_rule_of_yours_asks_and_the_entry_cannot_widen_it():
    """The one line the texts give: an ask rule in your rules.json holds (the strictest rule wins)."""
    mine = {"name": "rules.json", **R.Ruleset.validated({"version": 1, "mcp": [
        {"id": "x64dbg-ask", "server": "x64dbg", "tool": "ExecuteDebuggerCommand", "decision": "ask"}]}, "mine")}
    own = {"name": "x64dbg (its own rules)", **R.Ruleset.validated(E.rules_for(FIXTURE["entry"]["rules"], "x64dbg"),
                                                                   "own")}
    for order in ([mine, own], [own, mine]):
        found = R.Ruleset(order).mcp("x64dbg", "ExecuteDebuggerCommand", {"command": "x"})
        assert (found["decision"], found["rule"]) == ("ask", "x64dbg-ask")
        assert R.Ruleset(order).mcp("x64dbg", "GetDebugState", {})["decision"] == "allow"


def test_a_rule_key_once_is_not_a_rule_key():
    """Round one's "once" (an ask for every call) is gone with the rules that used it: an unknown key is refused."""
    with pytest.raises(R.RuleError, match="unknown key 'once'"):
        R.Ruleset.validated({"version": 1, "mcp": [{"id": "a", "server": "s", "tool": "t", "decision": "ask",
                                                     "once": True}]}, "t")
    assert "once" not in R.MCP_RULE_KEYS


def test_the_runs_rulesets_take_the_servers_own_rules(monkeypatch):
    L = m.launcher()
    definition = {"image": "ghcr.io/c0decave/sandbox-ai-mcp-x64dbg@" + DIGEST, "network": "none",
                  "own_rules": FIXTURE["entry"]["rules"]}
    monkeypatch.setattr(m, "start_servers", lambda a: {"dbg": definition, "plain": {"image": "x@" + DIGEST}})
    monkeypatch.setattr(L, "load_mcp_module", lambda: m)
    a = SimpleNamespace(mcp=["dbg", "plain"], rules=[], allow_http=[], publish=None, project_document=None,
                        policy_rules=None, workspaces=[], probe=False, mcp_socket_dir=None)
    monkeypatch.setattr(L, "user_rules_file", lambda: Path("/nonexistent/rules.json"))
    monkeypatch.setattr(L, "telemetry_rules", lambda a: None)
    sources = L.load_rulesets(a)
    assert [source["name"] for source in sources] == ["dbg (its own rules)"]
    assert {entry["server"][0] if isinstance(entry["server"], list) else entry["server"]
            for entry in sources[0]["untrusted"]} == {"dbg"}
    assert L.mcp_gateway(a, "dbg") is None, "no rule holds a call: nothing to gate"
    relay = L.mcp_relay_config(a, "dbg")
    assert any(entry["id"] == "x64dbg-results" for source in relay["rules"] for entry in source["untrusted"]), \
        "its results are untrusted: they taint the run"
    assert L.mcp_gateway(a, "plain") is None


def test_the_runs_gateway_holds_a_rule_of_yours_for_the_server(monkeypatch, tmp_path):
    L = m.launcher()
    definition = {"image": "ghcr.io/c0decave/sandbox-ai-mcp-x64dbg@" + DIGEST, "network": "none",
                  "own_rules": FIXTURE["entry"]["rules"]}
    monkeypatch.setattr(m, "start_servers", lambda a: {"dbg": definition})
    monkeypatch.setattr(L, "load_mcp_module", lambda: m)
    mine = tmp_path / "rules.json"
    mine.write_text(json.dumps({"version": 1, "mcp": [
        {"id": "x64dbg-ask", "server": "dbg", "tool": "ExecuteDebuggerCommand", "decision": "ask"}]}))
    monkeypatch.setattr(L, "user_rules_file", lambda: mine)
    monkeypatch.setattr(L, "telemetry_rules", lambda a: None)
    a = SimpleNamespace(mcp=["dbg"], rules=[], allow_http=[], publish=None, project_document=None,
                        policy_rules=None, workspaces=[], probe=False, mcp_socket_dir=None)
    gateway = L.mcp_gateway(a, "dbg")
    assert [rule["id"] for source in gateway["rules"] for rule in source["mcp"]] == ["x64dbg-ask"]


# --- mcp add x64dbg ----------------------------------------------------------------------------------------------------

def image_root(tmp_path, files=PLUGIN_FILES, checksum=None):
    root = tmp_path / "img"
    for path, content in files.items():
        target = root / path.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        target.with_name(target.name + ".sha256").write_text(
            f"{checksum or hashlib.sha256(content).hexdigest()}  {path}\n")
    return root


def fake_podman(root):
    def run(argv, **kwargs):
        if argv[:2] == ["podman", "create"]:
            return subprocess.CompletedProcess(argv, 0, "c0ffee\n", "")
        if argv[:2] == ["podman", "cp"]:
            source = root / argv[2].split(":", 1)[1].lstrip("/")
            if not source.exists():
                return subprocess.CompletedProcess(argv, 125, "", "no such file")
            Path(argv[3]).write_bytes(source.read_bytes())
        return subprocess.CompletedProcess(argv, 0, "", "")
    return run


def test_add_writes_an_endpoint_definition_with_its_rules_files_and_steps(tmp_path, plugin, secrets, monkeypatch):
    secrets["X64DBG_TOKEN"] = TOKEN
    monkeypatch.setattr(E, "podman_run", fake_podman(image_root(tmp_path)))
    said = []
    definition = m.add("x64dbg", catalogs=tm.catalog(tmp_path, [entry()]), pull=False, out=said.append,
                       endpoint={"url": plugin.url})
    text = "\n".join(said)
    assert definition["endpoint"] == plugin.url and definition["network"] == "none"
    assert definition["endpoint_token"] == "X64DBG_TOKEN" and TOKEN not in json.dumps(definition)
    assert not definition.get("mounts") and not m.variables_of(definition), "no folders, no variables: no container"
    assert definition["own_rules"] == FIXTURE["entry"]["rules"], "the entry's own rules as signed"
    assert definition["endpoint_entry"]["tools"] == 80 and definition["endpoint_entry"]["server"] == "x64dbg-MCP Server 1.7"
    plugin_file = tmp_path / "data" / "sandbox-ai" / "endpoints" / "x64dbg" / "x64dbg-MCP-Server.dp64"
    assert plugin_file.read_bytes() == PLUGIN_FILES["/opt/x64dbg-mcp/x64dbg-MCP-Server.dp64"]
    assert f"(SHA-256 {hashlib.sha256(PLUGIN_FILES['/opt/x64dbg-mcp/x64dbg-MCP-Server.dp64']).hexdigest()})" in text
    assert "NOT 0.0.0.0" in text and "sandbox-ai secrets set X64DBG_TOKEN" in text and "snapshot" in text
    assert "80 tools" in text
    assert m.definitions()["x64dbg"] == definition
    listed = [item for item in m.server_list() if item["name"] == "x64dbg"][0]
    assert listed["command"] == f"x64dbg (Windows debugger, in a VM of yours) at 127.0.0.1:{plugin.port}"


def test_add_without_the_token_yet_says_how_to_set_it(tmp_path, secrets, monkeypatch):
    monkeypatch.setattr(E, "podman_run", fake_podman(image_root(tmp_path)))
    said = []
    definition = m.add("x64dbg", catalogs=tm.catalog(tmp_path, [entry()]), pull=False, out=said.append,
                       endpoint={"url": "http://192.168.56.101:9094/"})
    assert definition["endpoint"] == "http://192.168.56.101:9094/" and definition["endpoint_entry"]["where"] == "lan"
    assert any("the secret X64DBG_TOKEN is not set yet" in line for line in said)
    assert any("192.168.56.101" in line and "NOT 0.0.0.0" in line for line in said)


def test_add_refuses_what_cannot_be_an_endpoint(tmp_path, secrets):
    sources = tm.catalog(tmp_path, [entry(), tm.ENTRY])
    with pytest.raises(ValueError, match="--endpoint http://ADDRESS:9094/ is needed"):
        m.add("x64dbg", catalogs=sources, pull=False, out=[].append)
    for url in ("http://0.0.0.0:9094/", "http://8.8.8.8:9094/", "http://winvm:9094/"):
        with pytest.raises(ValueError, match="private address"):
            m.add("x64dbg", catalogs=sources, pull=False, out=[].append, endpoint={"url": url})
    with pytest.raises(ValueError, match="for an endpoint entry"):
        m.add("duckduckgo", catalogs=sources, pull=False, out=[].append, endpoint={"url": "http://10.0.0.1:1/"})
    with pytest.raises(ValueError, match="reaches nothing|no --vpn|reached at its endpoint"):
        m.add("x64dbg", catalogs=sources, pull=False, out=[].append, endpoint={"url": "http://10.0.0.1:9094/"},
              allow_tcp=["10.0.0.1:9094"])


def test_a_plugin_file_that_is_not_the_signed_entrys_is_refused(tmp_path, secrets, monkeypatch):
    changed = {path: content + b" changed" for path, content in PLUGIN_FILES.items()}
    monkeypatch.setattr(E, "podman_run", fake_podman(image_root(tmp_path, changed)))
    said = []
    m.add("x64dbg", catalogs=tm.catalog(tmp_path, [entry()]), pull=False, out=said.append,
          endpoint={"url": "http://192.168.56.101:9094/"})
    assert any("the files were not written" in line and "SHA-256 of its catalog entry" in line for line in said)
    assert not (tmp_path / "data" / "sandbox-ai" / "endpoints" / "x64dbg" / "x64dbg-MCP-Server.dp64").exists()


def test_a_hand_written_endpoint_definition_is_checked():
    image = "ghcr.io/c0decave/sandbox-ai-mcp-x64dbg@" + DIGEST
    record = {"where": "lan", "files": [], "checked": None, "server": None, "tools": None}
    assert m.validated_image({"image": image, "network": "none", "endpoint": "http://192.168.56.101:9094/",
                              "endpoint_entry": record, "endpoint_token": "X64DBG_TOKEN"}, "t")
    with pytest.raises(ValueError, match="loopback"):  # without the record: Burp's loopback only
        m.validated_image({"image": image, "network": "none", "endpoint": "http://192.168.56.101:9094/"}, "t")
    with pytest.raises(ValueError, match="endpoint_token must name a secret"):
        m.validated_image({"image": image, "network": "none", "endpoint": "http://192.168.56.101:9094/",
                           "endpoint_entry": record, "endpoint_token": TOKEN + "!"}, "t")
    with pytest.raises(ValueError, match="runs no container"):
        m.validated_image({"image": image, "network": "full", "endpoint": "http://192.168.56.101:9094/",
                           "endpoint_entry": record}, "t")
    with pytest.raises(ValueError, match="only this server"):
        bad = json.loads(json.dumps(FIXTURE["entry"]["rules"]))
        bad["untrusted"].append({"id": "other", "server": "other", "tool": "*"})  # two servers: not its own
        m.validated_image({"image": image, "network": "none", "own_rules": bad}, "t")
    with pytest.raises(ValueError, match="only this server"):
        bad = json.loads(json.dumps(FIXTURE["entry"]["rules"]))
        bad["untrusted"][0]["server"] = "*"  # a pattern names no server of its own
        m.validated_image({"image": image, "network": "none", "own_rules": bad}, "t")


# --- the relay and the start -------------------------------------------------------------------------------------------

def lan_definition(url="http://192.168.56.101:9094/"):
    return m.validated_image({"image": "ghcr.io/c0decave/sandbox-ai-mcp-x64dbg@" + DIGEST, "network": "none",
                              "source": "mcp:x64dbg", "description": "x64dbg", "endpoint": url,
                              "endpoint_token": "X64DBG_TOKEN", "own_rules": FIXTURE["entry"]["rules"],
                              "endpoint_entry": {"where": "lan", "files": [], "checked": None, "server": None,
                                                 "tools": None}}, "x64dbg")


def test_the_relay_runs_mcp_http_lan_with_the_token_in_its_environment(tmp_path, monkeypatch, secrets):
    secrets["X64DBG_TOKEN"] = TOKEN
    m.write_definition("x64dbg", lan_definition())
    started = []
    monkeypatch.setattr(m, "start_logged", lambda cmd, directory, **options: started.append((cmd, options)) or
                        SimpleNamespace(pid=os.getpid()))
    monkeypatch.setattr(m, "wait_for_socket", lambda *args, **kwargs: None)
    monkeypatch.setattr(m.launcher(), "on_machine", lambda a: False)
    monkeypatch.setattr(m.launcher(), "mcp_gateway", lambda *args, **kwargs: None)
    monkeypatch.setenv(E.TOKEN_ENV, "a stale one of this process")
    a = SimpleNamespace(mcp=["x64dbg"], backend="podman", podman_url=None, vpn=None, mcp_limits=[], mcp_mount=[],
                        mcp_env=[], workspace=str(tmp_path), project_document=None, rules=[], mode="medium",
                        start_key=None, run_id=None)
    assert m.ensure_running_locked("x64dbg", a) == "started"
    (cmd, options), = started
    relay = cmd.index("--internal-mcp-serve")
    assert cmd[cmd.index("--", relay) + 1:] == [sys.executable, "-I", str(ROOT / "sandbox" / "mcp_http.py"), "--lan",
                                                "http://192.168.56.101:9094/"]
    assert TOKEN not in " ".join(cmd), "never an argument"
    assert options["env"][E.TOKEN_ENV] == TOKEN
    assert "x64dbg" in options["env"][E.HINT_ENV]
    assert "podman" not in " ".join(cmd) and m.load_state("x64dbg")["backend"] == "host"


def test_a_start_without_the_token_is_a_problem_and_nothing_listening_a_note(tmp_path, monkeypatch, secrets):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    servers = {"x64dbg": lan_definition(f"http://127.0.0.1:{free_port()}/")}
    monkeypatch.setattr(m.launcher(), "on_machine", lambda a: False)
    a = m.launcher().parse_args(["claude", "--mcp", "x64dbg"])
    a.mode = "medium"
    problems, _found, notes = m.start_problems(a, ["x64dbg"], servers, present=lambda image: False)
    assert any("sandbox-ai secrets set X64DBG_TOKEN" in problem for problem in problems)
    assert any("nothing answers on" in note and "sandbox-ai mcp endpoint x64dbg check" in note for note in notes)
    secrets["X64DBG_TOKEN"] = TOKEN
    problems, _found, _notes = m.start_problems(a, ["x64dbg"], servers, present=lambda image: False)
    assert problems == []


def test_the_secret_guard_knows_the_token(monkeypatch, secrets):
    secrets["X64DBG_TOKEN"] = TOKEN
    L = m.launcher()
    monkeypatch.setattr(m, "start_servers", lambda a: {"x64dbg": lan_definition()})
    monkeypatch.setattr(m, "start_definition", lambda name, a, servers=None: (name, servers[name], "d"))
    monkeypatch.setattr(L, "load_mcp_module", lambda: m)
    a = L.parse_args(["claude", "--mcp", "x64dbg"])
    entries, _notes = L.secret_guard_values(a)
    assert any(item.get("id") == "mcp:x64dbg:token" for item in entries)


# --- the CLI -----------------------------------------------------------------------------------------------------------

def test_mcp_endpoint_files_and_check_through_the_cli(tmp_path, plugin, secrets, monkeypatch, capsys):
    secrets["X64DBG_TOKEN"] = TOKEN
    root = image_root(tmp_path)
    monkeypatch.setattr(E, "podman_run", fake_podman(root))
    definition = lan_definition(plugin.url)
    definition["endpoint_entry"]["files"] = [dict(item) for item in entry()["endpoint"]["files"]]
    m.write_definition("x64dbg", definition)
    assert m.cli(["endpoint", "x64dbg", "check", "--json"]) == 0
    found = json.loads(capsys.readouterr().out)
    assert found["ok"] and len(found["tools"]) == 80 and "ExecuteDebuggerCommand" in found["tools"]
    assert m.definitions()["x64dbg"]["endpoint_entry"]["tools"] == 80, "kept"
    assert m.cli(["endpoint", "x64dbg", "files", "--out", str(tmp_path / "out"), "--json"]) == 0
    written = json.loads(capsys.readouterr().out)
    assert [Path(item["path"]).name for item in written["files"]] == ["x64dbg-MCP-Server.dp64",
                                                                      "x64dbg-MCP-Server.dp32"]
    assert any("x64\\plugins" in step for step in written["steps"]) and written["warning"]
    secrets.clear()
    assert m.cli(["endpoint", "x64dbg", "check"]) == 1
    assert "sandbox-ai secrets set X64DBG_TOKEN" in capsys.readouterr().out
    with pytest.raises(ValueError, match="no server other"):
        m.cli(["endpoint", "other", "check"])


# --- doctor ------------------------------------------------------------------------------------------------------------

def test_doctor_says_a_missing_token_and_an_endpoint_that_does_not_listen():
    doctor = m.launcher().load_doctor_module() if hasattr(m.launcher(), "load_doctor_module") else None
    if doctor is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("doctor_for_x64dbg_test", ROOT / "sandbox" / "doctor.py")
        doctor = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(doctor)
    servers = [{"name": "x64dbg", "definition": lan_definition()}, {"name": "duckduckgo", "definition": {}}]
    state, name, detail, fix = doctor.check_mcp_endpoints(servers, secret=lambda n: None, listening=lambda d: True)
    assert (state, name) == ("warn", "MCP endpoints") and "X64DBG_TOKEN is not set" in detail
    assert fix == "sandbox-ai secrets set X64DBG_TOKEN"
    state, _, detail, fix = doctor.check_mcp_endpoints(servers, secret=lambda n: TOKEN, listening=lambda d: False)
    assert state == "warn" and "nothing answers at http://192.168.56.101:9094/" in detail and "endpoint x64dbg check" in fix
    state, _, detail, _ = doctor.check_mcp_endpoints(servers, secret=lambda n: TOKEN, listening=lambda d: True)
    assert state == "ok" and TOKEN not in detail
    assert doctor.check_mcp_endpoints(servers[1:])[0] == "skip"
