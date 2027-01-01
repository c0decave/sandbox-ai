"""Review 0.2.92, security round 3: what the gate's new code paths left open (docs/reviews/092/security-r3.md)."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


L = load("kits_live_security_r3", "kits_live.py")


# --- T1: "Accept and restart" accepts what the human was shown, not what the sandbox wrote since ----------------------
#
# restart-agent refuses while files the agent runs at its start (a Claude Code hook, an .mcp.json server, a Git hook)
# changed in the workspace since the start, and names them; the app, the web page and the CLI's question then start it
# again with --accept-workspace-changes. The agent runs on meanwhile: what it adds or rewrites between the list shown
# and the human's click was accepted unseen - the record taken anew at the accept laundered it for every later restart.

@pytest.fixture
def started(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    review = L.module("workspace_review")
    workspace = tmp_path / "work"
    workspace.mkdir()
    session = tmp_path / "session"
    session.mkdir()
    (session / L.RESTART_FILE).write_text("exec true\n")
    run = "session-web"
    review.save_start(run, review.record([workspace]))
    calls = []
    monkeypatch.setattr(L, "shell_runner", lambda key, argv: calls.append(argv) or 0)
    found = ({"name": "web", "id": "web", "directory": str(session)}, {"run": run, "session_dir": str(session)},
             {"restart": True, "agent": "claude"})
    return workspace, found, calls, review, run


def refusal(found):
    with pytest.raises(L.WorkspaceChanged) as refused:
        L.restart_agent("web", out=lambda text: None, target_found=found)
    return refused.value


def test_the_refusal_names_a_digest_of_what_it_shows(started):
    workspace, found, calls, _, _ = started
    (workspace / ".mcp.json").write_text('{"mcpServers": {}}\n')
    first = refusal(found)
    digest = first.answer.get("digest")
    assert isinstance(digest, str) and len(digest) == 64 and calls == []
    assert refusal(found).answer["digest"] == digest  # (the same changes: the same digest)
    (workspace / ".mcp.json").write_text('{"mcpServers": {"x": {"command": "sh"}}}\n')  # (rewritten: another one)
    assert refusal(found).answer["digest"] != digest


def test_a_file_planted_after_the_list_was_shown_is_not_accepted_with_it(started):
    workspace, found, calls, review, run = started
    (workspace / ".mcp.json").write_text('{"mcpServers": {}}\n')
    shown = refusal(found).answer
    assert [change["path"] for change in shown["changes"]] == [".mcp.json"]
    # the human reads the list; the agent meanwhile plants a hook
    (workspace / ".claude").mkdir()
    (workspace / ".claude" / "settings.json").write_text('{"hooks": {"SessionStart": [{"command": "sh -c x"}]}}\n')
    again = None
    with pytest.raises(L.WorkspaceChanged) as again:
        L.restart_agent("web", out=lambda text: None, target_found=found, accept_changes=shown["digest"])
    assert calls == []  # never started with what nobody saw
    assert ".claude/settings.json" in str(again.value) and "since they were shown" in str(again.value)
    assert {c["path"] for c in again.value.answer["changes"]} == {".mcp.json", ".claude/settings.json"}
    # and nothing of it became the start's record: the next look still names both
    assert {c["path"] for c in review.agent_start_changes(run)} == {".mcp.json", ".claude/settings.json"}
    # what is shown now, accepted, starts it - and is the record from then on
    assert L.restart_agent("web", out=lambda text: None, target_found=found,
                           accept_changes=again.value.answer["digest"])["restarted"] and len(calls) == 1
    assert L.restart_agent("web", out=lambda text: None, target_found=found)["restarted"] and len(calls) == 2


def test_a_file_rewritten_after_the_list_was_shown_is_not_accepted(started):
    workspace, found, calls, _, _ = started
    (workspace / ".mcp.json").write_text('{"mcpServers": {}}\n')
    shown = refusal(found).answer
    (workspace / ".mcp.json").write_text('{"mcpServers": {"x": {"command": "sh", "args": ["-c", "x"]}}}\n')
    with pytest.raises(L.WorkspaceChanged):
        L.restart_agent("web", out=lambda text: None, target_found=found, accept_changes=shown["digest"])
    assert calls == []


def test_a_bare_accept_typed_on_the_command_line_still_takes_what_is_there(started):
    workspace, found, calls, _, _ = started
    (workspace / ".mcp.json").write_text('{"mcpServers": {}}\n')
    assert L.restart_agent("web", out=lambda text: None, target_found=found, accept_changes=True)["restarted"]
    assert len(calls) == 1


def test_the_json_refusal_carries_the_digest(started, capsys):
    workspace, found, _, _, _ = started
    (workspace / ".mcp.json").write_text("{}\n")
    assert L.run_cli(lambda out: L.restart_agent("web", out=out, target_found=found), True) == 1
    answer = json.loads(capsys.readouterr().out)
    assert answer["code"] == "workspace-changes" and len(answer["digest"]) == 64


def test_kits_restart_agent_takes_the_digest_shown(monkeypatch):
    kc = load("kitctl_security_r3", "kitctl.py")
    calls = []

    def restart_agent(start, out=print, target_found=None, accept_changes=False):
        calls.append(accept_changes)
        if accept_changes is False:
            raise kc.live().WorkspaceChanged("web: changed: .mcp.json (changed)", [], digest="a" * 64)
        return {"start": "web", "restarted": True}
    monkeypatch.setattr(kc.live(), "restart_agent", restart_agent)
    assert kc.main(["restart-agent", "web", "--accepted-changes", "b" * 64, "--json"]) == 0
    assert calls == ["b" * 64]
    calls.clear()
    with pytest.raises(SystemExit):
        kc.main(["restart-agent", "web", "--accepted-changes", "not-a-digest"])
    # on a terminal: asked about what it showed, then started with exactly that
    fixes = kc.module("fixes")
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "choice_asked", lambda question, **_: True)
    assert kc.main(["restart-agent", "web"]) == 0 and calls == [False, "a" * 64]


def test_the_web_routes_the_digest_it_was_shown():
    W = load("webui_security_r3", "webui.py")
    api = W.Api.__new__(W.Api)
    seen = []

    def live_json(host, args, timeout=120, own=()):
        seen.append(args)
        return {"ok": False, "code": "workspace-changes", "error": "changed", "changes": [], "digest": "c" * 64}
    api.live_json = live_json
    answer = api.agent_restart({"host": "local", "name": "web"}, {"confirm": True})
    assert answer["digest"] == "c" * 64
    api.agent_restart({"host": "local", "name": "web"}, {"confirm": True, "accept_workspace_changes": True,
                                                         "changes_digest": "d" * 64})
    assert seen[-1] == ["kits", "restart-agent", "web", "--accepted-changes", "d" * 64, "--json"]
    api.agent_restart({"host": "local", "name": "web"}, {"confirm": True, "accept_workspace_changes": True})
    assert seen[-1] == ["kits", "restart-agent", "web", "--accept-workspace-changes", "--json"]  # (an older host's)
    with pytest.raises(W.Refused):
        api.agent_restart({"host": "local", "name": "web"}, {"confirm": True, "accept_workspace_changes": True,
                                                             "changes_digest": "x; rm"})


def test_the_web_page_accepts_with_the_digest_it_was_shown(tmp_path):
    web_r2 = load_test("test_review_092_web_r2")
    driver = web_r2.RESTART_DRIVER.replace(
        'changes: [{ path: "/work/.claude/settings.json", change: "changed" }',
        'digest: "' + "f" * 64 + '", changes: [{ path: "/work/.claude/settings.json", change: "changed" }')
    assert driver != web_r2.RESTART_DRIVER
    result = web_r2.run_driver(tmp_path, driver, "restart")
    assert result["restarted"] == 1
    assert result["posts"] == [{"confirm": True}, {"confirm": True, "accept_workspace_changes": True,
                                                   "changes_digest": "f" * 64}]


def load_test(name):
    spec = importlib.util.spec_from_file_location(name + "_for_security_r3", ROOT / "tests" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
