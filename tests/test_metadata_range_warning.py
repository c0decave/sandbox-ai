"""The agent's own --allow-net range that holds a cloud's metadata service (the user's decision, 2026-12-28: "the human
decides", the same rules for agent and MCP server): it stays open as before and is said with the warning an exact
--allow-tcp of it gets - at the start and at `sandbox-ai net allow` (the app and the web: their own tests)."""
import importlib.util
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_agent_sandbox_contracts import isolated_host, one_claude_account, s  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_net_metadata_range", ROOT / "sandbox/net.py")
net = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(net)
WARNING = ("--allow-net 169.254.0.0/16 holds a cloud's metadata service (169.254.169.254, 169.254.170.2, "
           "169.254.170.23): the sandbox reaches it and can take this host's cloud credentials there (its instance "
           "role, tokens)")


@pytest.fixture
def routes(monkeypatch):
    monkeypatch.setattr(s, "host_routes", lambda files=None: [])
    monkeypatch.setattr(s, "_WARNED", set(), raising=False)


def test_the_start_says_it(routes, capsys, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_NOTES", "1")  # (a risk you chose: a note of what worked, said in debug mode)
    a = s.parse_args(["claude", "--allow-net", "169.254.0.0/16,10.0.0.0/8"])
    s.settle_network(a, {}, lambda names: {})
    err = capsys.readouterr().err
    assert WARNING in err, err
    assert "10.0.0.0/8 holds a cloud" not in err
    assert "169.254.0.0/16" in a.allow  # (opened as before: said, not refused)


def test_the_start_says_nothing_for_a_range_without_one(routes, capsys):
    s.settle_network(s.parse_args(["claude", "--allow-net", "169.254.1.0/24"]), {}, lambda names: {})
    assert "metadata" not in capsys.readouterr().err


def test_net_allow_says_it(capsys):
    args = net.parser().parse_args(["allow", "r", "--allow-net", "169.254.0.0/16"])
    request = net.request_for(args, "allow", resolver=lambda hosts: {})[0]
    assert request["nets"] == ["169.254.0.0/16"]
    assert f"sandbox-ai net: WARNING: {WARNING}" in capsys.readouterr().err


def test_net_revoke_says_nothing(capsys):
    args = net.parser().parse_args(["revoke", "r", "--allow-net", "169.254.0.0/16"])
    net.request_for(args, "revoke", resolver=lambda hosts: {})
    assert "metadata" not in capsys.readouterr().err
