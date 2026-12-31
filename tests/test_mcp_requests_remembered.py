"""'Allow always' on a question about what an MCP server asks of the agent's side (human, 2026-11-25): remembered for
the project as exactly that server and that kind - mcp:SERVER:METHOD, for a URL elicitation or an upload also the one
host of its URL (never a wildcard of hosts), sampling and roots the kind only - in approved.json ("mcp_requests"), as
"always" answers go; listed under Remembered with Forget (CLI, app, web). 'Allow for this run' stays per run.

What a server asks is judged in one place, the run's relay (config from the launcher's mcp_relay_config: the rules
naming such methods, the project's remembered entries, the run's broker); the server's own end (mcp_serve) passes it
on - judging there too would ask twice, and without an approvals folder it refused everything."""
import importlib.util
import io
import json
import re
import os
from pathlib import Path
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("runtime_requests_remembered", "sandbox/runtime.py")
ap = load("approvals_requests_remembered", "sandbox/approvals.py")
revisions = load("revisions_for_remembered", "tests/test_mcp_protocol_revisions.py")

URL_PARAMS = {"mode": "url", "message": "Log in", "url": "https://login.example/start?x=1"}
URL_ENTRY = "mcp:bank:elicitation/create@login.example"
REMEMBERED_REASON = f"allowed always for this project ({URL_ENTRY}; sandbox-ai approvals forget)"


# --- what is remembered: exactly the server and the kind (and the one host) -----------------------------------------

def test_the_entry_names_the_server_the_kind_and_the_one_host():
    entry = rt.server_request_entry
    assert entry("bank", "elicitation/create", URL_PARAMS) == URL_ENTRY
    assert entry("bank", "elicitation/create", {"mode": "form", "message": "Name?"}) == "mcp:bank:elicitation/create"
    assert entry("bank", "sampling/createMessage", {"messages": [], "includeContext": "allServers"}) == \
        "mcp:bank:sampling/createMessage"
    assert entry("bank", "roots/list", {}) == "mcp:bank:roots/list"
    assert entry("bank", "files/upload", {"uploads": [{"url": "https://up.example/a"}, {"url": "https://UP.example/b"}]}) \
        == "mcp:bank:files/upload@up.example"
    # never a wildcard, never a host parsers read differently: such a request is allowed at most for the run
    for url in ("https://good.example@evil.example/", "https://evil.example\\@good.example/", "javascript:alert(1)",
                "https://login.example/a b", "ftp://login.example/"):
        assert entry("bank", "elicitation/create", {"mode": "url", "url": url}) is None, url
    assert entry("bank", "files/upload", {"uploads": [{"url": "https://a.example/"}, {"url": "https://b.example/"}]}) \
        is None
    assert entry("bank", "tools/call", {}) is None


def gateway(remembered=(), rules=(), asker=None):
    out = io.StringIO()
    return rt.McpGateway({"server": "bank", "rules": list(rules), "server_requests": "ask",
                          "remembered_requests": list(remembered)}, out=out, plain=True, asker=asker), out


def test_a_remembered_request_is_let_through_without_a_question():
    asker = revisions.Asker("deny")
    gate, out = gateway([URL_ENTRY, "mcp:bank:sampling/createMessage"], asker=asker)
    assert gate.decide_request("elicitation/create", URL_PARAMS, 1, "request") == (True, REMEMBERED_REASON)
    assert gate.decide_request("sampling/createMessage", {"messages": []}, 2, "input_required")[0]
    assert not asker.asked
    records = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [r["rule"] for r in records] == ["(remembered)", "(remembered)"]
    # another host, the form mode, another kind, another server: asked as before
    for method, params in (("elicitation/create", {**URL_PARAMS, "url": "https://evil.example/"}),
                           ("elicitation/create", {"mode": "form", "message": "x"}), ("roots/list", {})):
        assert not gate.decide_request(method, params, 3, "request")[0]
    assert len(asker.asked) == 3
    other, _ = gateway([URL_ENTRY], asker=revisions.Asker("deny"))
    other.server = "other-bank"
    assert not other.decide_request("elicitation/create", URL_PARAMS, 4, "request")[0]


def test_a_rule_that_denies_or_asks_holds_over_what_is_remembered():
    rules = [{"name": "rules.json", "version": 1, "mcp": [
        {"id": "no-urls", "server": "*", "tool": "elicitation/create", "decision": "deny"}]}]
    gate, _ = gateway([URL_ENTRY], rules=rules, asker=revisions.Asker("allow"))
    allowed, reason = gate.decide_request("elicitation/create", URL_PARAMS, 1, "request")
    assert not allowed and "no-urls" in reason


def test_the_question_carries_what_always_would_remember():
    asker = revisions.Asker("allow")
    gate, _ = gateway(asker=asker)
    gate.decide_request("elicitation/create", URL_PARAMS, 1, "request")
    gate.decide_request("elicitation/create", {"mode": "url", "url": "https://a.example\\@b.example/"}, 2, "request")
    assert [details["remember"] for _, details in asker.asked] == [URL_ENTRY, None]


def test_for_the_run_covers_that_entry_only():
    """The broker's key of a server's request: "run" covers what "always" would remember, not another host."""
    key = rt.ApprovalBroker.key
    base = {"ruleset": "sandbox-ai", "rule": "(server request)", "server": "bank", "tool": "elicitation/create",
            "server_request": "elicitation/create"}
    assert key("mcp", {**base, "remember": URL_ENTRY}) != key("mcp", {**base, "remember": URL_ENTRY + "x"})
    assert key("mcp", {**base, "remember": URL_ENTRY}) == key("mcp", {**base, "remember": URL_ENTRY})
    plain = {k: v for k, v in base.items() if k != "server_request"}
    assert json.loads(key("mcp", plain)[1]) == ["sandbox-ai", "(server request)", "bank", "elicitation/create"]


# --- one judging point: the server's own end passes them to the run's relay -------------------------------------------

def test_the_servers_own_end_passes_them_on(tmp_path):
    """mcp_serve with a configuration from mcp.py (a dict, or none): the request reaches the run's relay as it came."""
    session = revisions.Session(gateway=rt.McpGateway({"server": "bank"}, out=io.StringIO(), plain=True))
    session.gateway.requests = "relay"  # what mcp_serve sets for its server's end
    try:
        session.say(revisions.ELICIT_URL)
        assert session.got() == revisions.ELICIT_URL
        record, = session.events("server-request")
        assert record["decision"] == "pass" and record["why"] == "judged by the run's relay"
    finally:
        session.close()


def test_mcp_serve_sets_the_servers_end_to_pass(tmp_path, monkeypatch):
    seen = {}

    def listen(path):
        raise SystemExit  # stop before serving: the gateway is what this test looks at
    original = rt.McpGateway.__init__

    def keep(self, *args, **kwargs):
        original(self, *args, **kwargs)
        seen.setdefault("gates", []).append(self)
    monkeypatch.setattr(rt.McpGateway, "__init__", keep)
    monkeypatch.setattr(rt, "listen_unix", listen)
    for config, expected in (({"server": "bank"}, "relay"), (None, "relay"),
                             ({"server": "bank", "server_requests": "ask"}, "ask")):
        with pytest.raises(SystemExit):
            rt.mcp_serve(str(tmp_path / "s.sock"), ["true"], gateway=config, out=io.StringIO())
        assert seen["gates"][-1].requests == expected, config


def test_the_launcher_gives_the_runs_relay_the_rules_and_what_is_remembered(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    s = load("agent_sandbox_requests_remembered", "sandbox/agent_sandbox.py")
    work = tmp_path / "app"
    work.mkdir()
    ap_loaded = s.load_approvals_module()
    ap_loaded.remember(work, mcp_request=URL_ENTRY, details={"question": "1-1-1"})
    ap_loaded.remember(work, mcp_request="mcp:other:roots/list")
    rules = tmp_path / "mine.json"
    rules.write_text(json.dumps({"version": 1, "mcp": [
        {"id": "forms", "server": "bank", "tool": "elicitation/create", "decision": "allow"},
        {"id": "reads", "server": "bank", "tool": "read_file", "decision": "ask"}]}))
    a = s.parse_args(["codex", "--rules", str(rules), "--workspace", str(work)])
    config = s.mcp_relay_config(a, "bank")
    assert config["server_requests"] == "ask" and config["remembered_requests"] == [URL_ENTRY]
    assert [rule["id"] for source in config["request_rules"] for rule in source["mcp"]] == ["forms"]


# --- the answer: CLI (the app and the web answer through it: sandbox-ai approvals allow ID --scope always) ----------

@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    session = tmp_path / "session"
    session.mkdir()
    directory = tmp_path / "runs" / "claude-1"
    (directory / "approvals").mkdir(parents=True)
    return {"claude-1": {"run": "claude-1", "directory": str(directory), "session_dir": str(session),
                         "workspace": str(tmp_path / "app"), "pid": os.getpid()}}


def ask(run, ident, remember=URL_ENTRY, tool="elicitation/create", params=URL_PARAMS):
    directory = Path(run["claude-1"]["directory"]) / "approvals"
    (directory / f"{ident}.json").write_text(json.dumps({
        "id": ident, "time": "now", "kind": "mcp", "server": "bank", "tool": tool, "rule": "(server request)",
        "ruleset": "sandbox-ai", "server_request": tool, "via": "request", "remember": remember,
        "arguments": json.dumps(params), "reason": rt.server_request_reason("bank", tool, params)}))
    return directory


def supervisor(run):
    """The sandbox's side: each answer applied (its .done)."""
    directory, stop = Path(run["claude-1"]["directory"]) / "approvals", threading.Event()

    def loop():
        while not stop.wait(0.02):
            for path in directory.glob("*.answer"):
                done = path.with_suffix(".done")
                if not done.exists():
                    done.write_text(path.read_text())
    threading.Thread(target=loop, daemon=True).start()
    return stop


def test_always_remembers_it_for_the_project(run, tmp_path):
    """sandbox-ai approvals allow ID --scope always (the app and the web interface answer through it)."""
    stop = supervisor(run)
    try:
        directory = ask(run, "1-1-1")
        question = json.loads((directory / "1-1-1.json").read_text())
        offered = {(c["decision"], c["scope"]): c for c in ap.choices(question)}
        assert offered[("allow", "always")]["enabled"] and URL_ENTRY in offered[("allow", "always")]["why"]
        lines = []
        reply = ap.answer("1-1-1", "allow", "always", runs=run, out=lines.append)
        assert reply["scope"] == "run"  # this run: for the run; its later starts: remembered
        assert ap.requests_for(tmp_path / "app") == [URL_ENTRY]
        assert ap.requests_for(tmp_path / "app", "other") == []
        assert f"remembered for this project ({URL_ENTRY})" in lines[0], lines
        details = ap.remembered()[str((tmp_path / "app").resolve())]["details"][f"mcp_requests:{URL_ENTRY}"]
        assert details["question"] == "1-1-1" and details["method"] == "elicitation/create"
    finally:
        stop.set()


def test_always_of_what_cannot_be_named_exactly_is_for_the_run(run, tmp_path):
    stop = supervisor(run)
    try:
        directory = ask(run, "1-1-2", remember=None)
        question = json.loads((directory / "1-1-2.json").read_text())
        offered = {(c["decision"], c["scope"]): c for c in ap.choices(question)}
        assert not offered[("allow", "always")]["enabled"] and "cannot be named exactly" in \
            offered[("allow", "always")]["why"]
        lines = []
        reply = ap.answer("1-1-2", "allow", "always", runs=run, out=lines.append)
        assert reply["scope"] == "run" and ap.requests_for(tmp_path / "app") == []
        assert "cannot be named exactly" in lines[0]
    finally:
        stop.set()


def test_for_the_run_is_not_remembered(run, tmp_path):
    stop = supervisor(run)
    try:
        ask(run, "1-1-3")
        ap.answer("1-1-3", "allow", "run", runs=run, out=lambda line: None)
        assert ap.requests_for(tmp_path / "app") == []
    finally:
        stop.set()


def test_remembered_lists_it_and_forget_takes_it_back(run, tmp_path):
    ap.remember(tmp_path / "app", mcp_request=URL_ENTRY, details={"question": "1-1-1", "server": "bank"})
    ap.remember(tmp_path / "app", host="pypi.org")
    project = str((tmp_path / "app").resolve())
    assert ap.remembered()[project]["mcp_requests"] == [URL_ENTRY]
    lines = []
    assert ap.main(["remembered"], out=lines.append) == 0
    assert any(re.match(rf"  allow +{re.escape(URL_ENTRY)} +MCP server request; added", line) for line in lines), lines
    assert ap.main(["forget", project, URL_ENTRY], out=lines.append) == 0
    assert ap.requests_for(tmp_path / "app") == [] and ap.approved_for(tmp_path / "app")["hosts"] == ["pypi.org"]
    with pytest.raises(ValueError):
        ap.remember(tmp_path / "app", mcp_request="mcp:bank:elicitation/create@*.example")  # never a wildcard


# --- the web and the app list and forget it -------------------------------------------------------------------------

def test_the_web_takes_the_entry_to_forget_and_lists_it():
    webui = load("webui_requests_remembered", "sandbox/webui.py")
    assert webui.REMEMBERED_ENTRY.fullmatch(URL_ENTRY) and webui.REMEMBERED_ENTRY.fullmatch("mcp:bank:roots/list")
    assert not webui.REMEMBERED_ENTRY.fullmatch("mcp:bank:tools/call")
    assert '["mcp_requests", N_("allowed")]' in (ROOT / "sandbox/web/app.js").read_text()
