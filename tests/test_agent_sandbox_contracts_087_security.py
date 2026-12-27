"""Happy/sad/edge contracts of the launcher and runtime functions the security review of 2026-12-21 added (the manifest
test of tests/test_agent_sandbox_contracts.py finds them in this file too). Same module objects as there: `s` the
launcher, `rt` the runtime with its parts. The behaviour through the real entry points: tests/test_security_review_087.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_agent_sandbox_contracts import isolated_host, rt, s, scenario  # noqa: E402,F401


# --- G-04: no user namespace in an MCP server's container (runtime_02) ------------------------------------------------

def test_mcp_seccomp_profile(scenario):
    profile = rt.mcp_seccomp_profile()
    rules = {name: rule for rule in profile["syscalls"] for name in rule["names"]}
    if scenario == "happy":  # a user namespace refused, by clone's and unshare's flag
        assert rules["unshare"]["args"][0]["value"] == rt.CLONE_NEWUSER and rules["unshare"]["errnoRet"] == 1
        assert rules["clone"] is rules["unshare"] and rules["setns"]["errnoRet"] == 1
    elif scenario == "sad":  # clone3's flags cannot be read: ENOSYS, so that the C library uses clone
        assert rules["clone3"]["errnoRet"] == 38 and "args" not in rules["clone3"]
    else:  # what Podman's own filter gives every container stays open; the same document each time
        assert not set(rt.MCP_SECCOMP_KEPT) & set(rules) and profile == rt.mcp_seccomp_profile()
        assert profile["defaultAction"] == "SCMP_ACT_ALLOW"


# --- G-05: claude.ai's connectors off in the sandbox (launcher_09) -----------------------------------------------------

def test_claude_connectors_env(scenario):
    if scenario == "happy":  # off by default
        assert s.claude_connectors_env(s.parse_args(["claude"])) == {"ENABLE_CLAUDEAI_MCP_SERVERS": "false"}
    elif scenario == "sad":  # the human's --claude-connectors: nothing pinned
        assert s.claude_connectors_env(s.parse_args(["claude", "--claude-connectors"])) == {}
    else:  # a start's namespace without the option (an older record): off
        assert s.claude_connectors_env(object()) == {"ENABLE_CLAUDEAI_MCP_SERVERS": "false"}


def test_claude_connector_notes(scenario):
    if scenario == "happy":
        (note,) = s.claude_connector_notes(s.parse_args(["claude", "--claude-connectors"]))
        assert note.startswith("warning:") and "bypass" in note
    elif scenario == "sad":  # off: nothing to say
        assert s.claude_connector_notes(s.parse_args(["claude"])) == []
    else:  # no Claude Code in the sandbox
        assert s.claude_connector_notes(s.parse_args(["codex", "--claude-connectors"])) == []


# --- G-03: the catalog's questions before code execution (launcher_06) --------------------------------------------------

def test_catalog_asks_lifted(scenario):
    if scenario == "happy":  # a run that asks: the catalog's questions hold
        assert s.catalog_asks_lifted(s.parse_args(["claude"])) is None
    elif scenario == "sad":  # nobody to ask, or --pentest-all: none
        assert s.catalog_asks_lifted(s.parse_args(["claude", "--ask", "off"])) == "--ask off"
        a = s.parse_args(["claude", "--pentest-all"])
        a.pentest_profile_doc = s.pentest_profile_given(a)
        assert s.catalog_asks_lifted(a) == "--pentest-all"
    else:  # a part of a start's options (no ask, no proxy settings): it asks
        assert s.catalog_asks_lifted(object()) is None


def test_human_allowed_tools(scenario, tmp_path, monkeypatch):
    mine = tmp_path / "rules.json"
    monkeypatch.setattr(s, "user_rules_file", lambda: mine)
    if scenario == "happy":  # your exact exception for the server's tool
        mine.write_text('{"version": 1, "mcp": [{"id": "a", "server": "exec", "tool": "run_command", '
                        '"decision": "allow"}]}')
        assert s.human_allowed_tools(s.parse_args(["claude"]), "exec") == {"run_command"}
    elif scenario == "sad":  # a pattern, another server, an ask: no word for the tool
        mine.write_text('{"version": 1, "mcp": [{"id": "a", "server": "*", "tool": "run_command", "decision": "allow"},'
                        ' {"id": "b", "server": "exec", "tool": "run_*", "decision": "allow"},'
                        ' {"id": "c", "server": "exec", "tool": "start_job", "decision": "ask"}]}')
        assert s.human_allowed_tools(s.parse_args(["claude"]), "exec") == set()
    else:  # rulesets that cannot be read: none (the start says why elsewhere)
        mine.write_text("{broken")
        assert s.human_allowed_tools(s.parse_args(["claude"]), "exec") == set()


# --- G-05, second layer: the proxy refuses claude.ai's MCP proxy while the connectors are off ---------------------------

def test_claude_connectors_proxy(scenario):
    if scenario == "happy":  # a Claude Code: its managed settings are the switch while it runs
        assert s.claude_connectors_proxy(s.parse_args(["claude"])) == {
            "on": False, "settings": "/etc/claude-code/managed-settings.json"}
    elif scenario == "sad":  # no Claude Code: off, no file
        assert s.claude_connectors_proxy(s.parse_args(["codex"])) == {"on": False}
    else:  # on at the start
        assert s.claude_connectors_proxy(s.parse_args(["claude", "--claude-connectors"]))["on"] is True


def test_claude_connectors_on(scenario):
    if scenario == "happy":
        assert rt.claude_connectors_on({"env": {"DISABLE_TELEMETRY": "1"}}, False) is True
    elif scenario == "sad":
        assert rt.claude_connectors_on({"env": {"ENABLE_CLAUDEAI_MCP_SERVERS": "false"}}, True) is False
    else:  # not such settings: the default
        assert rt.claude_connectors_on([], True) is True and rt.claude_connectors_on({"env": 1}, False) is False


def test_connectors_refusal(scenario):
    if scenario == "happy":  # off: refused, the switch named
        assert "--claude-connectors" in rt.connectors_refusal("MCP-Proxy.Anthropic.com.", False)
    elif scenario == "sad":  # on, or another name (api.anthropic.com shares its address)
        assert rt.connectors_refusal("mcp-proxy.anthropic.com", True) is None
        assert rt.connectors_refusal("api.anthropic.com", False) is None
    else:  # no plain name
        assert rt.connectors_refusal(None, False) is None and rt.connectors_refusal("a b", False) is None


# --- R8-02 (G-15): the run's relay ends a tool call nobody answers --------------------------------------------------------

def test_mcp_call_timeout(scenario, monkeypatch):
    monkeypatch.setattr(s, "mcp_tool_timeouts_of", lambda a, names: {name: {"exec": 900, "short": 10}.get(name, 660)
                                                                       for name in names})
    a = s.parse_args(["claude", "--mcp", "exec", "--mcp", "short"])
    if scenario == "happy":  # a few seconds before the agent stops waiting
        assert s.mcp_call_timeout(a, "exec") == 895
    elif scenario == "sad":  # never below 10
        assert s.mcp_call_timeout(a, "short") == 10
    else:  # a server not of this start (attached later): its own time
        assert s.mcp_call_timeout(a, "other") == 655


# --- the start of an outdated image: built anew in the background (launcher_03, sandbox/image_refresh.py) -----------

def test_refresh_check(scenario, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_NO_AUTO_BUILD", raising=False)
    begun = []

    class Loader:  # image_refresh.py as the launcher loads it, its start_check a fake
        def create_module(self, spec):
            return None

        def exec_module(self, module):
            module.start_check = lambda image: begun.append(image) or (lambda: "a note")
    monkeypatch.setattr(s.importlib.util, "spec_from_file_location",
                        lambda name, path: s.importlib.machinery.ModuleSpec(name, Loader()))
    a = s.parse_args(["claude"])
    if scenario == "happy":  # the start's own image, looked at meanwhile
        assert s.refresh_check(a)() == "a note" and begun == [a.image]
    elif scenario == "sad":  # a dry run, another Podman, no automatic builds: nothing looked at
        a.dry_run = True
        assert s.refresh_check(a) is None
        a.dry_run, a.podman_url = False, "unix:///elsewhere.sock"
        assert s.refresh_check(a) is None
        a.podman_url = None
        monkeypatch.setenv("SANDBOX_AI_NO_AUTO_BUILD", "1")
        assert s.refresh_check(a) is None and begun == []
    else:  # an image not the agent's own (--image): not sandbox-ai's to build anew
        a.image = "docker.io/library/debian:12"
        assert s.refresh_check(a) is None and begun == []
