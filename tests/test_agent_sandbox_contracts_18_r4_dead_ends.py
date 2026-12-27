"""Happy/sad/edge contracts of the launcher functions the dead-end audit round 4 added (class-review/r4-cli-web.md):
the host tools a start needs, looked at before its session is handed over, and the locked secret store unlocked where
the start was typed."""
import types

from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, isolated_host, one_claude_account, s, scenario,
)


def test_lacking_tools(scenario, monkeypatch):
    a = s.parse_args(["claude"])
    if scenario == "happy":  # everything installed: nothing lacks
        monkeypatch.setattr(s.shutil, "which", lambda tool: f"/usr/bin/{tool}")
        assert s.lacking_tools(a) == []
    elif scenario == "sad":  # no Podman: named, and the start's late fixes carry its package fix first
        monkeypatch.setattr(s.shutil, "which", lambda tool: None)
        assert s.lacking_tools(a) == ["podman"]
        monkeypatch.setattr(s.os, "geteuid", lambda: 1000)
        fixes = s.late_fixes(a)
        assert fixes[0]["id"] == "tool:podman" and fixes[0]["verdict"] == "manual"
        assert s.late_fixes(a, {"tool:podman"}) == []
    else:  # the bwrap backend names its own tools, tmux only for its session
        a = s.parse_args(["claude", "--backend", "bwrap", "--offline"])
        monkeypatch.setattr(s.shutil, "which", lambda tool: None if tool in ("nft", "tmux", "slirp4netns") else "/x")
        a.tmux, a.tmux_socket_dir, a.probe = False, None, False
        assert s.lacking_tools(a) == ["nft"]
        a.tmux = True
        assert s.lacking_tools(a) == ["nft", "tmux"]


def test_unlocked_here(scenario, monkeypatch):
    a = s.parse_args(["claude", "--secret-env", "FOO"])
    asked = []
    store = types.SimpleNamespace(get=lambda name: asked.append(name) or "value", LOCKED_SAID="the secrets are locked")
    monkeypatch.setattr(s, "load_secret_store_module", lambda: store)
    if scenario == "happy":  # on a terminal the store's own question is asked: unlocked
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: True)
        assert s.unlocked_here(a, "FOO") is True and asked == ["FOO"]
    elif scenario == "sad":  # the password not given: still locked
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: True)

        def locked(name):
            raise ValueError("the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock")
        store.get = locked
        assert s.unlocked_here(a, "FOO") is False
    else:  # nobody to ask (no terminal), a dry run or a plan: nothing is asked
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: False)
        assert s.unlocked_here(a, "FOO") is False
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: True)
        a.dry_run = True
        assert s.unlocked_here(a, "FOO") is False and asked == []
