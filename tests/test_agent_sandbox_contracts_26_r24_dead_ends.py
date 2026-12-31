"""Happy/sad/edge contracts of the launcher functions dead-end round R24 (0.2.91) added: plugin_hook_fixes."""
from types import SimpleNamespace

from test_agent_sandbox_contracts import (  # noqa: F401
    isolated_host, one_claude_account, s, scenario,
)


def test_plugin_hook_fixes(scenario, monkeypatch):
    monkeypatch.setattr(s, "kits_apply", lambda a: True)
    plan = {"hooks": [], "plugins": {"enabled": ["guard@team", "calm@team"], "missing": [],
                                     "approval": {"guard@team": "not approved", "calm@team": "approved",
                                                  "odd@team": "cannot run: no manifest"}}}
    monkeypatch.setattr(s, "kit_plan", lambda a: plan)
    if scenario == "happy":  # Codex: each plugin whose hooks wait for an approval, offered (not needed)
        (item,) = s.plugin_hook_fixes(SimpleNamespace(agent="codex", no_plugins=False))
        assert item["id"] == "plugin-hooks:codex:guard@team" and item["kind"] == "plugin"
        assert item["commands"] == [["sandbox-ai", "plugins", "codex", "trust-hooks", "guard@team"]]
        assert item["terminal"] and item["needed"] is False and "its hooks do not run" in item["missing"]
        (item,) = s.plugin_hook_fixes(SimpleNamespace(agent="opencode2", no_plugins=False))
        assert "its code is not loaded" in item["missing"] and item["commands"][0][2] == "opencode2"
    elif scenario == "sad":  # without plugins, for an agent without a plugin store, or nothing to approve
        assert s.plugin_hook_fixes(SimpleNamespace(agent="codex", no_plugins=True)) == []
        assert s.plugin_hook_fixes(SimpleNamespace(agent="qwen", no_plugins=False)) == []
        plan["plugins"]["approval"] = {"calm@team": "approved"}
        assert s.plugin_hook_fixes(SimpleNamespace(agent="codex", no_plugins=False)) == []
    else:  # Claude Code: only where managed hooks run its plugins' hooks (else it runs them itself)
        kits = SimpleNamespace(installed=lambda agent="claude": ({}, {}), stage_plugin_hooks=lambda plugins, installed: [
            {"plugin": "guard@team", "trusted": False, "errors": []},
            {"plugin": "calm@team", "trusted": True, "errors": []}])
        monkeypatch.setattr(s, "load_kits_module", lambda: kits)
        monkeypatch.setattr(s, "hooks_active", lambda a: False)
        a = SimpleNamespace(agent="claude", no_plugins=False)
        assert s.plugin_hook_fixes(a) == []
        monkeypatch.setattr(s, "hooks_active", lambda a: True)
        (item,) = s.plugin_hook_fixes(a)
        assert item["commands"] == [["sandbox-ai", "plugins", "claude", "trust-hooks", "guard@team"]]
