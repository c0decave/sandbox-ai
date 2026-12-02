"""The build smoke (mcp_build.run_checks) against servers of each MCP era: the handshake revisions (initialize) and
2026-07-28 only (server/discover and the version in each request's _meta; docs/design/mcp-protocol-2026.md). It
used to fail a server without initialize with "initialize: JSON-RPC error", although the server was fine."""
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import mcp_standins  # noqa: E402

_spec = importlib.util.spec_from_file_location("sandbox_mcp_for_smoke_revisions", ROOT / "sandbox" / "mcp.py")
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
B = M.build_module()

SPEC = {"expect_tools": ["echo"], "calls": [{"tool": "echo", "arguments": {"a": 1}, "expect": "echo {\"a\": 1}"}]}


def run(era, tmp_path):
    said = []
    failures = B.run_checks(SPEC, ["echo"], mcp_standins.command(era), {}, {}, False, tmp_path / "log", said.append)
    return failures, said


def test_a_handshake_server_passes_the_smoke(tmp_path):
    failures, said = run("legacy", tmp_path)
    assert failures == [] and any("speaks MCP 2025-11-25" in line for line in said)


def test_a_server_of_2026_07_28_only_passes_the_smoke(tmp_path):
    failures, said = run("modern", tmp_path)
    assert failures == [], failures
    assert any("speaks MCP 2026-07-28" in line for line in said)


def test_a_server_that_answers_nothing_sensible_still_fails_with_the_reason(tmp_path):
    spec = {"expect_tools": ["echo"]}
    failures = B.run_checks(spec, ["echo"], [sys.executable, "-c",
                            "import sys,json\nfor l in sys.stdin:\n m=json.loads(l)\n print(json.dumps({'jsonrpc':'2.0','id':m['id'],'error':{'code':-32601,'message':'Method not found'}}),flush=True)"],
                            {}, {}, False, tmp_path / "log", lambda text: None)
    assert failures and failures[0].startswith("initialize:") and "Method not found" in failures[0]


def test_mcp_check_reads_a_server_of_each_era(tmp_path):
    """`mcp check`'s handshake (the relay's bridge replaced by the stand-in server itself)."""
    import subprocess

    def popen_of(era):
        return lambda argv, **kw: subprocess.Popen(mcp_standins.command(era), **kw)
    assert M.handshake("unused", timeout=20, popen=popen_of("legacy")) == (["echo"], None)
    assert M.handshake("unused", timeout=20, popen=popen_of("modern")) == (["echo"], None)
