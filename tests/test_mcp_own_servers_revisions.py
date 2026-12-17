"""sandbox-ai's own MCP servers - the demo (mcp_demo.py), a helper agent (agent_mcp.py), a team's board
(team_board.py), a bridge between two sessions (bridge.py), the sandbox's Firefox and Tor Browser
(browser_mcp.py) - answer the newest MCP revision they support
(docs/design/mcp-protocol-2026.md): the handshake era up to 2025-11-25 (initialize answered with the client's version
when they know it, else 2025-11-25 - they echoed whatever the client said) and 2026-07-28 statelessly (the version and
the client's capabilities in each request's _meta; server/discover; resultType; serverInfo in the result's _meta;
caching hints on lists; an unknown version -32022 with the versions they speak; a request without its _meta -32602).

Recorded message sequences of each revision, played against each server's handler; the demo also end to end as the
process --mcp demo starts (python3 -I mcp_demo.py)."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from parts_source import module_source  # noqa: E402


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


demo = load("mcp_demo_revisions", "mcp_demo.py")
helper = load("agent_mcp_revisions", "agent_mcp.py")
board = load("team_board_revisions", "team_board.py")
bridge = load("bridge_revisions", "bridge.py")
browser = load("browser_mcp_revisions", "browser_mcp.py")
ssh = load("ssh_mcp_revisions", "ssh_mcp.py")

MODERN = "2026-07-28"
CAPS = {"io.modelcontextprotocol/clientCapabilities": {}}


def meta(version=MODERN, **more):
    return {"_meta": {"io.modelcontextprotocol/protocolVersion": version, **CAPS,
                      "io.modelcontextprotocol/clientInfo": {"name": "t", "version": "1"}, **more}}


def bridge_handler():
    broker = bridge.Broker.__new__(bridge.Broker)
    broker.data = {"a": {"name": "left"}, "b": {"name": "right"}}
    broker.ident = "br-1"
    broker.tools = lambda side: ["info"]
    broker.call = lambda side, tool, arguments: (f"no tool {tool}", True)  # the bridge's calls: tests/test_bridge*
    return lambda message: broker.handle("a", message)


@pytest.fixture(params=["demo", "helper", "board", "bridge", "browser", "ssh"])
def handle(request, tmp_path):
    if request.param == "demo":
        return demo.handle
    if request.param == "helper":
        return helper.Helper("claude", cwd=str(tmp_path), lock=tmp_path / "lock").handle
    if request.param == "board":
        return board.Board(["claude", "codex"], tmp_path).handle
    if request.param == "browser":  # (no browser behind it: the calls here are of no tool it has)
        found = browser.Browser(browser.Bidi("ws://127.0.0.1:9/session"))
        return lambda message: browser.handle(found, message)
    if request.param == "ssh":  # (a key's tools; the calls here are of no tool it has)
        found = ssh.Server({"targets": ["example.org"]}, tmp_path / "key", tmp_path / "state")
        return lambda message: ssh.handle(found, message)
    return bridge_handler()


def rpc(method, params=None, ident=1):
    return {"jsonrpc": "2.0", "id": ident, "method": method, **({"params": params} if params is not None else {})}


@pytest.mark.parametrize("offered, answered", [("2025-11-25", "2025-11-25"), ("2025-06-18", "2025-06-18"),
                                               ("2025-03-26", "2025-03-26"), ("2024-11-05", "2024-11-05"),
                                               ("2099-01-01", "2025-11-25"), (None, "2025-11-25"),
                                               (MODERN, "2025-11-25")])
def test_initialize_answers_the_clients_version_when_known_else_the_newest(handle, offered, answered):
    params = {"capabilities": {}, "clientInfo": {"name": "t", "version": "1"},
              **({"protocolVersion": offered} if offered else {})}
    result = handle(rpc("initialize", params))["result"]
    assert result["protocolVersion"] == answered and result["capabilities"] == {"tools": {}}
    assert "resultType" not in result


def test_handshake_era_lists_and_calls_as_before(handle):
    listed = handle(rpc("tools/list", {}))["result"]
    assert listed["tools"] and "resultType" not in listed and "ttlMs" not in listed
    assert handle(rpc("ping"))["result"] == {}


def test_discover(handle):
    result = handle(rpc("server/discover", meta()))["result"]
    assert result["resultType"] == "complete"
    assert result["supportedVersions"][0] == MODERN and "2025-11-25" in result["supportedVersions"]
    assert result["capabilities"] == {"tools": {}}
    assert result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"].startswith("sandbox-ai-")
    assert isinstance(result["ttlMs"], int) and result["cacheScope"] == "private"


def test_modern_requests_are_answered_statelessly(handle):
    """No initialize before: each request carries what the server needs."""
    listed = handle(rpc("tools/list", meta(), ident=2))["result"]
    assert listed["resultType"] == "complete" and listed["tools"] and listed["cacheScope"] == "private"
    assert listed["_meta"]["io.modelcontextprotocol/serverInfo"]
    called = handle(rpc("tools/call", {**meta(), "name": "no_such_tool", "arguments": {}}, ident=3))["result"]
    assert called["resultType"] == "complete" and called["isError"] is True


def test_an_unknown_modern_version_is_refused_with_the_supported_ones(handle):
    error = handle(rpc("tools/list", meta("2099-01-01")))["error"]
    assert error["code"] == -32022 and error["data"]["requested"] == "2099-01-01"
    assert error["data"]["supported"][0] == MODERN


def test_a_modern_request_without_its_meta_is_invalid(handle):
    error = handle(rpc("server/discover", {}))["error"]
    assert error["code"] == -32602
    no_caps = {"_meta": {"io.modelcontextprotocol/protocolVersion": MODERN}}
    assert handle(rpc("tools/list", no_caps))["error"]["code"] == -32602


def test_the_five_servers_carry_the_same_revision_lines():
    """Each server runs alone (no sibling imports): the lines that say what they speak are the same in each."""
    def block(name):
        text = module_source(name[:-3])  # (bridge.py's code is in its parts: the lines of the others are in their file)
        start = text.index("# The MCP revisions this server answers")
        end = text.index("    return result\n", text.index("def modern_result")) + len("    return result\n")
        return text[start:end]
    blocks = {name: block(name) for name in ("mcp_demo.py", "agent_mcp.py", "team_board.py", "bridge.py",
                                                    "browser_mcp.py")}
    assert len(set(blocks.values())) == 1, sorted(blocks)


def test_the_demo_process_end_to_end():
    """python3 -I mcp_demo.py as --mcp demo starts it: a modern client's probe, a list, a call; then a legacy
    client's handshake on the same process (a dual-era server serves both)."""
    lines = [rpc("server/discover", meta(), ident=1), rpc("tools/list", meta(), ident=2),
             rpc("tools/call", {**meta(), "name": "list_directory", "arguments": {"path": str(ROOT / "docs")}},
                 ident=3),
             rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}}, ident=4),
             {"jsonrpc": "2.0", "method": "notifications/initialized"}, rpc("tools/list", {}, ident=5)]
    done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "mcp_demo.py")],
                          input="\n".join(map(json.dumps, lines)) + "\n", capture_output=True, text=True, timeout=30)
    answers = {answer["id"]: answer for answer in map(json.loads, done.stdout.splitlines())}
    assert answers[1]["result"]["supportedVersions"][0] == MODERN
    assert answers[2]["result"]["resultType"] == "complete"
    assert answers[3]["result"]["isError"] is False and "design" in answers[3]["result"]["content"][0]["text"]
    assert answers[4]["result"]["protocolVersion"] == "2025-06-18"
    assert "resultType" not in answers[5]["result"]


def test_our_clients_offer_the_newest_handshake_revision():
    """mcp check and the build smoke offer 2025-11-25: python-sdk 1.30 and 2.x servers answer it, older ones their
    own (the smoke says which: tests/test_mcp_build.py, end to end)."""
    check = load("mcp_for_revisions", "mcp.py")
    build = load("mcp_build_for_revisions", "mcp_build.py")
    assert check.CHECK_REQUESTS[0]["params"]["protocolVersion"] == "2025-11-25" == build.PROTOCOL_VERSION
