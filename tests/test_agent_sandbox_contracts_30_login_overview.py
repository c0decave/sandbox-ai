"""Happy/sad/edge contracts of the launcher functions the login overview added (2026-12-30): host_auth_sources (this
computer's own login files of an agent, also while sandbox-ai's login store holds one)."""
import shutil

import pytest  # noqa: F401

from test_agent_sandbox_contracts import s, scenario  # noqa: F401
from test_agent_sandbox_contracts_02_exit_eof import claude_credentials


def test_host_auth_sources(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "custom-codex"))
    if scenario == "happy":  # (the store holds a login: auth_sources names the store's, this one the host's)
        claude_credentials(s.auth_store("claude") / ".claude/.credentials.json", 4102444800000)
        assert s.auth_sources("claude")[0][0].is_relative_to(s.auth_store("claude"))
        host = s.host_auth_sources("claude")
        assert host[0][1] == ".claude/.credentials.json" and not host[0][0].is_relative_to(s.auth_store())
    elif scenario == "sad":  # (nothing there: the paths all the same, never an error)
        assert s.host_auth_sources("codex") == [(tmp_path / "custom-codex/auth.json", ".codex/auth.json")]
    else:  # (no store login: the same as auth_sources)
        shutil.rmtree(s.auth_store(), ignore_errors=True)
        for agent in ("claude", "codex", "opencode", "hermes", "qwen", "pi"):
            assert s.host_auth_sources(agent) == s.auth_sources(agent)
