"""The help beside the ruleset files (--rules FILE) on the Board and the Start page, offscreen: what to enter (a
placeholder, an example in the tooltip), New from example… (a starter written outside every workspace, refused inside
one, then added) and Check (the launcher's own dry run: the rules it reads, or why it refuses a file)."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, rules_tools, widgets  # noqa: E402

from test_projects import env  # noqa: E402,F401 - shared fixture

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def tools(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    (tmp_path / "work").mkdir()
    listed = []
    widget = rules_tools.RulesetTools(backend.SandboxAI(), lambda: list(listed), listed.append,
                                      lambda: [str(tmp_path / "work")])
    widget.listed = listed
    yield widget
    widgets.ThreadCall.wait_all(60)
    widget.deleteLater()


def test_the_example_is_a_ruleset_the_launcher_reads(tools, tmp_path, wait):
    path = tools.new_from_example(str(tmp_path / "config" / "github.json"))
    assert path and tools.listed == [path] and os.stat(path).st_mode & 0o077 == 0
    data = json.loads(open(path).read())
    assert data["version"] == 1 and [r["id"] for r in data["http"]] == ["no-gists", "no-issue-writes", "releases"]
    assert "Written" in tools.result.text()
    tools.check()
    assert wait(lambda: tools.result.text().startswith(("✔", "✘")), 90), tools.result.text()
    assert tools.result.text().startswith("✔"), tools.result.text()
    assert "3 HTTP and 3 MCP rules" in tools.result.text()


def test_a_ruleset_inside_a_workspace_is_refused_with_the_reason(tools, tmp_path):
    assert tools.new_from_example(str(tmp_path / "work" / "rules.json")) is None
    assert not (tmp_path / "work" / "rules.json").exists() and tools.listed == []
    title, text, _ = widgets.SHOWN[-1]
    assert "inside the workspace" in text and "~/.config/sandbox-ai/" in text


def test_check_shows_why_the_launcher_refuses_a_file(tools, tmp_path, wait):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"version": 1, "http": [{"id": "x y", "decision": "maybe"}]}))
    tools.listed.append(str(bad))
    tools.check()
    assert wait(lambda: tools.result.text().startswith(("✔", "✘")), 90), tools.result.text()
    assert tools.result.text().startswith("✘") and "id" in tools.result.text()
    assert tools.result.wordWrap()
    tools.listed.clear()
    tools.check()
    assert "Add a ruleset file first" in tools.result.text()


def test_the_field_says_what_to_enter(qapp):
    assert "~/.config/sandbox-ai/github.json" in rules_tools.placeholder()
    tip = rules_tools.tooltip()
    assert "no-gists" in tip and "outside every workspace" in tip


def test_the_board_and_the_start_page_offer_them(qapp, monkeypatch, tmp_path, env):  # noqa: F811
    from test_projects import close, make_window
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    window = make_window(monkeypatch)
    try:
        board = window.board
        board.add_node("approvals", **{"--rules": []})
        board.inspect(board.board.first("approvals"))
        tools = board.rules_tools
        assert isinstance(tools, rules_tools.RulesetTools) and tools.new_button.text() == "New from example…"
        written = tools.new_from_example(str(tmp_path / "cfg" / "github.json"))
        lines = tools.parent().findChild(QtWidgets.QPlainTextEdit)
        assert lines.toPlainText() == written and "~/.config/sandbox-ai/github.json" in lines.placeholderText()
        assert "no-gists" in lines.toolTip()
        field = window.launch.form.widgets["--rules"]
        assert field.field.edit.placeholderText() == rules_tools.placeholder()
        field.tools.new_from_example(str(tmp_path / "cfg" / "start.json"))
        assert window.launch.form.values()["--rules"] == [str(tmp_path / "cfg" / "start.json")]
        window.launch.form.set_values({"--rules": ["/a.json"]})
        assert field.value() == ["/a.json"]
    finally:
        close(window)


def test_check_refuses_a_file_inside_a_workspace_and_all_rules_lists_every_ruleset(tools, tmp_path, wait):
    """Check is sandbox-ai rules check (a file inside a workspace refused as the start refuses it); All rules… is
    sandbox-ai rules show: every ruleset of the start in order, with where it comes from."""
    inside = tmp_path / "work" / "rules.json"
    rules_tools.write_example(str(inside))
    tools.listed.append(str(inside))
    tools.check()
    assert wait(lambda: tools.result.text().startswith(("✔", "✘")), 90), tools.result.text()
    assert tools.result.text().startswith("✘") and "inside the workspace" in tools.result.text()
    tools.listed[:] = [rules_tools.write_example(str(tmp_path / "config" / "github.json"))]
    tools.show_all()
    assert wait(lambda: widgets.SHOWN and widgets.SHOWN[-1][0] == "All rules of this start", 90), tools.result.text()
    text = widgets.SHOWN[-1][1]
    assert f"--rules github.json — from {tmp_path / 'config' / 'github.json'}" in text
    assert "no-gists: deny" in text and "files-deletes: ask" in text
    assert rules_tools.all_rules_text({"rulesets": []}).startswith("This start has no rulesets")


def test_ready_made_rulesets_are_added_and_checked(tools, wait):
    """Ready-made… offers sandbox-ai's own rulesets (--rules builtin:NAME); one picked is added once, and Check asks
    the launcher, which reads it."""
    actions = tools.builtin_button.menu().actions()
    assert [action.text().split(" — ")[0] for action in actions] == [
        "builtin:github-persistence", "builtin:destructive", "builtin:mcp-no-credentials", "builtin:secret-files"]
    actions[1].trigger()
    tools.add_builtin("destructive")
    assert tools.listed == ["builtin:destructive"], "added once"
    tools.check()
    assert wait(lambda: tools.result.text().startswith(("✔", "✘")), 90), tools.result.text()
    assert tools.result.text().startswith("✔"), tools.result.text()


def test_the_board_and_the_start_page_take_files_to_hide(qapp, monkeypatch, env):  # noqa: F811
    from test_projects import close, make_window
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    window = make_window(monkeypatch)
    try:
        board = window.board
        board.add_node("approvals", **{"--hide": []})
        board.inspect(board.board.first("approvals"))
        field = board.option_fields["--hide"]
        lines = field.findChild(QtWidgets.QPlainTextEdit)
        assert ".env" in lines.placeholderText()
        suggest = [b for b in field.findChildren(QtWidgets.QPushButton) if b.text() == "Suggested"][0]
        suggest.click()
        assert lines.toPlainText().splitlines() == list(rules_tools.HIDE_SUGGESTED)
        assert board.board.first("approvals").props["--hide"] == list(rules_tools.HIDE_SUGGESTED)
        start = window.launch.form.widgets["--hide"]
        assert ".env" in start.edit.placeholderText()
        window.launch.form.set_values({"--hide": [".env"]})
        assert window.launch.form.values()["--hide"] == [".env"]
    finally:
        close(window)


def test_check_with_a_host_chosen_asks_that_hosts_sandbox_ai(qapp, tmp_path, monkeypatch, wait):
    """0.2.87 (remote parity): before, "The start is on another host: its launcher checks the files at the start"."""
    sai, asked = backend.SandboxAI(), []
    answer = {"ok": False, "rulesets": [{"path": "/etc/r/ok.json", "ok": True, "counts": {"http": 2, "mcp": 1}},
                                        {"path": "/etc/r/bad.json", "ok": False, "error": "no JSON object"}]}
    monkeypatch.setattr(sai, "host_run", lambda host, *args, **kw: asked.append((host, args)) or
                        (1, json.dumps(answer), ""))
    listed = ["/etc/r/ok.json", "/etc/r/bad.json"]
    widget = rules_tools.RulesetTools(sai, lambda: list(listed), listed.append, lambda: [], local=lambda: False,
                                      host=lambda: "far")
    widget.check()
    assert wait(lambda: "bad.json" in widget.result.text(), 20), widget.result.text()
    assert asked == [("far", ("rules", "check", "--json", "/etc/r/ok.json", "/etc/r/bad.json"))]
    assert "2 HTTP and 1 MCP" in widget.result.text() and "no JSON object" in widget.result.text()
    with pytest.raises(ValueError, match="absolute"):
        sai.rules_check(["relative.json"], "far")
    widget.deleteLater()


def test_audit_r3_r10_the_example_and_show_work_for_a_start_on_a_host(qapp, monkeypatch, wait):
    """Live audit r3, R10: with a host chosen "New from example…" and "Show" said "The start is on another host:
    write the ruleset there ..." - the example is written on that host (rules receive, over its SSH connection) and
    added with its path there; Show asks that host's sandbox-ai (rules show)."""
    sai, asked = backend.SandboxAI(), []
    shown = {"agent": "claude", "rulesets": [{"name": "example", "from": "--rules", "http": [], "mcp": []}]}

    def host_run(host, *args, **kw):
        asked.append((host, args, kw.get("input")))
        if args[:2] == ("rules", "receive"):
            return 0, json.dumps({"path": "/home/u/.config/sandbox-ai/received-rules/abc.json"}), ""
        return 0, json.dumps(shown), ""
    monkeypatch.setattr(sai, "host_run", host_run)
    monkeypatch.setattr(rules_tools, "show_text", lambda parent, title, text: asked.append(("shown", title, text)))
    listed = []
    widget = rules_tools.RulesetTools(sai, lambda: list(listed), listed.append, lambda: ["/srv/work"],
                                      local=lambda: False, host=lambda: "far")
    widget.new_from_example()
    assert wait(lambda: listed == ["/home/u/.config/sandbox-ai/received-rules/abc.json"], 20), widget.result.text()
    assert asked[0][:2] == ("far", ("rules", "receive", "--json")) and json.loads(asked[0][2]) == rules_tools.EXAMPLE
    assert "far" in widget.result.text() and "another host" not in widget.result.text()
    widget.show_all()
    assert wait(lambda: any(one[0] == "shown" for one in asked), 20), widget.result.text()
    assert asked[1][:2] == ("far", ("rules", "show", "--agent", "claude", "--json", "--", "--rules",
                                    "/home/u/.config/sandbox-ai/received-rules/abc.json", "--workspace", "/srv/work"))
    widget.deleteLater()
