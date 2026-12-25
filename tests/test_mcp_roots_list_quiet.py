"""An MCP server's roots/list - which folders the agent works in - only returns the agent's folder names to a server
that runs in a sandbox of its own: it was asked about in every run ("for this run") although no answer told the
human anything (review D 2026-12-20, D8). The run's relay (its configuration from the launcher's mcp_relay_config, the
real McpGateway) now lets it pass without a question and records it (event server-request, rule "(own folders)").
In the strict security modes (high, paranoid) it is asked as before, and "Allow always" is remembered for the project
as before. A rule naming roots/list (a ruleset's deny, an MCP default of deny) holds over this, as it does today."""
import importlib.util
import io
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("runtime_roots_quiet", "sandbox/runtime.py")
s = load("agent_sandbox_roots_quiet", "sandbox/agent_sandbox.py")


class Asker:
    def __init__(self, decision):
        self.decision, self.asked = decision, []

    def __call__(self, kind, details, **_):
        self.asked.append((kind, details))
        return {"decision": self.decision, "scope": "run", "reason": "answered"}


PLAYWRIGHT = {"image": "mcr.microsoft.com/playwright/mcp@sha256:" + "0" * 64, "network": "full"}


def gate(tmp_path, monkeypatch, *words, rules=None, name="playwright", definition=PLAYWRIGHT):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    extra = []
    if rules is not None:
        path = tmp_path / "rules.json"
        path.write_text(json.dumps(rules))
        extra = ["--rules", str(path)]
    a = s.parse_args(["claude", *words, *extra])
    a.workspaces = [str(tmp_path / "work")]
    # (its definition as the start read it: the relays' definitions of this start, read once - mcp_reaches_on_its_own)
    a.relay_definitions = {name: definition} if definition is not None else {}
    config = s.mcp_relay_config(a, name)
    out, asker = io.StringIO(), Asker("deny")
    return rt.McpGateway(config, out=out, plain=True, asker=asker), out, asker


def records(out):
    return [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]


def test_roots_list_passes_without_a_question_and_is_recorded(tmp_path, monkeypatch):
    gateway, out, asker = gate(tmp_path, monkeypatch)
    allowed, _ = gateway.decide_request("roots/list", {}, 1, "request")
    assert allowed and asker.asked == []
    record, = [r for r in records(out) if r.get("event") == "server-request"]
    assert record["method"] == "roots/list" and record["decision"] == "allow" and record["rule"] == "(own folders)"
    # (what else a server asks of the agent's side is asked as before)
    assert not gateway.decide_request("sampling/createMessage", {"messages": []}, 2, "request")[0]
    assert not gateway.decide_request("elicitation/create", {"mode": "form", "message": "x"}, 3, "request")[0]
    assert [details["tool"] for _, details in asker.asked] == ["sampling/createMessage", "elicitation/create"]


@pytest.mark.parametrize("mode", ["high", "paranoid"])
def test_the_strict_modes_ask_as_before_and_always_is_remembered_for_the_project(tmp_path, monkeypatch, mode):
    gateway, out, asker = gate(tmp_path, monkeypatch, "--mode", mode)
    assert not gateway.decide_request("roots/list", {}, 1, "request")[0]
    (kind, details), = asker.asked
    assert kind == "mcp" and details["tool"] == "roots/list" and details["remember"] == "mcp:playwright:roots/list"


@pytest.mark.parametrize("name, definition", [
    ("demo", {"command": ["python3", "-I", "/opt/sandbox-ai/mcp_demo.py"], "options": ["--offline"]}),
    ("helper-codex", {"helper": "codex", "workspace": "/work", "workspace_ro": False}),
    ("tools", {"rootfs": {"sha256": "0" * 64}, "network": "none"}),
])
def test_every_server_in_a_sandbox_of_its_own_gets_its_roots_without_a_question(tmp_path, monkeypatch, name,
                                                                                definition):
    gateway, out, asker = gate(tmp_path, monkeypatch, name=name, definition=definition)
    assert gateway.decide_request("roots/list", {}, 1, "request")[0] and asker.asked == []


@pytest.mark.parametrize("name, definition", [
    # Burp's MCP extension in your own Burp, x64dbg's plugin in your Windows VM: reached at their endpoint, outside
    # any sandbox of sandbox-ai's
    ("burp", {"image": "localhost/burp-mcp", "endpoint": "http://127.0.0.1:9876/mcp", "network": "none"}),
    ("x64dbg", {"image": "localhost/x64dbg", "endpoint": "http://192.168.1.20:8888/mcp",
                "endpoint_entry": {"where": "lan"}, "network": "none"}),
    ("unknown", None),  # (a definition that could not be read: asked)
])
def test_a_server_outside_a_sandbox_of_its_own_is_asked_for_the_agents_folder_names(tmp_path, monkeypatch, name,
                                                                                    definition):
    """Review round 2 (R2 #7): the quiet roots/list held for every relayed server - one reached at its endpoint on
    this host or your network got the agent's folder names without a question. It is asked, in every mode."""
    gateway, out, asker = gate(tmp_path, monkeypatch, name=name, definition=definition)
    assert not gateway.decide_request("roots/list", {}, 1, "request")[0]
    (kind, details), = asker.asked
    assert kind == "mcp" and details["tool"] == "roots/list"


def test_a_rule_that_denies_roots_list_still_denies(tmp_path, monkeypatch):
    rules = {"version": 1, "mcp": [{"id": "no-roots", "server": "*", "tool": "roots/list", "decision": "deny"}]}
    gateway, out, asker = gate(tmp_path, monkeypatch, rules=rules)
    allowed, reason = gateway.decide_request("roots/list", {}, 1, "request")
    assert not allowed and "no-roots" in reason and asker.asked == []
