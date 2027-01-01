"""Review 0.2.92, area cli, round 1 (docs/reviews/092/cli-r1.md): the app's side of F1. A failing `sandbox-ai ...
--json` now answers {"ok": false, "error": ..., "status": N} on standard output (main.json_failure); the app's readers
took standard output whatever the status (host_json, json.loads(out) ...) and said standard error's words when it held
no JSON - call() leaves that shared answer out, so each still says what failed instead of reading it as data."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sandbox_ai_app import backend  # noqa: E402

SHARED = json.dumps({"ok": False, "error": "no MCP server x; sandbox-ai mcp list shows them", "status": 1}) + "\n"


def sai_answering(status, out, err):
    return backend.SandboxAI(runner=lambda argv, **k: subprocess.CompletedProcess(argv, status, out, err))


def test_call_leaves_the_shared_failure_answer_out():
    status, out, err = sai_answering(1, SHARED, "sandbox-ai mcp: no MCP server x\n").call("mcp", "show", "x", "--json")
    assert (status, out) == (1, "") and "no MCP server x" in err


def test_host_json_of_a_failing_command_still_raises_what_it_said():
    sai = sai_answering(1, SHARED, "sandbox-ai mcp: no MCP server x\n")
    try:
        sai.host_json("local", "mcp", "show", "x", "--json")
    except ValueError as exc:
        assert "no MCP server x" in str(exc)
    else:
        raise AssertionError("host_json took the failure for an answer")


def test_a_commands_own_json_answer_and_a_success_are_kept():
    own = json.dumps({"ok": False, "error": "no VPN profile v", "code": "fixes", "fixes": []})
    assert sai_answering(1, own, "").call("vpn", "show", "v", "--json")[1] == own
    assert sai_answering(0, SHARED, "").call("mcp", "show", "x", "--json")[1] == SHARED
