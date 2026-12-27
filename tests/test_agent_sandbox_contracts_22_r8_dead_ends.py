"""Happy/sad/edge contracts of the launcher functions the dead-end audit round 8 added (class-review/r8-cli-web.md):
C8-9, a pod in the way of a start is a fix of the start's plan (podman pod rm --force), never for one that runs."""
import json
from unittest.mock import Mock

from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, isolated_host, one_claude_account, s, scenario,
)


def test_leftover_pod_fixes(scenario, monkeypatch):
    state = {"happy": "Exited", "sad": "Running", "edge": "Running"}[scenario]
    monkeypatch.setattr(s.subprocess, "run", lambda cmd, **k: Mock(returncode=0, stdout=state + "\n"))
    engine = Mock(podman_url=None)
    fixes = s.leftover_pod_fixes(engine, "agent-session-x", "it was not created here", running_ok=scenario == "edge")
    if scenario == "sad":  # (one that runs may be another start's: never offered)
        assert fixes == []
        return
    assert [item["id"] for item in fixes] == ["pod:agent-session-x"] and fixes[0]["verdict"] == "offered"
    assert fixes[0]["commands"] == [["podman", "pod", "rm", "--force", "agent-session-x"]]
    assert json.dumps(fixes)  # (a plan entry: --fix-plan prints it)
