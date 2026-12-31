"""sandbox-ai team as a human reads it (cli-tables review 2026-12-30, slice D): list's lines as they were (the app and
the web read them) under a header they leave out, "(damaged)" red on a terminal; show a heading with the workspace (~
for your HOME), the members and the board as tables, each state in its colour - before: f-string padding."""
import json

import pytest

from cli_render_helpers import coloured, plain, terminal
from test_agent_teams import state, team, tb  # noqa: F401
from test_hotfix_web_team_vpn import w


def teams(tmp_path):
    team.teams_dir().mkdir(parents=True)
    good = {"version": 1, "name": "ok", "members": ["claude", "codex"], "lead": "claude", "workspace": "/srv/x",
            "options": [], "created": "2026-11-08T00:00:00Z"}
    (team.teams_dir() / "ok").mkdir()
    (team.teams_dir() / "ok" / "team.json").write_text(json.dumps(good))
    (team.teams_dir() / "t1").mkdir()
    (team.teams_dir() / "t1" / "team.json").write_text("{bad")


def test_list_has_a_header_and_keeps_the_lines_the_app_and_the_web_read(tmp_path, monkeypatch):
    terminal(monkeypatch, False)
    teams(tmp_path)
    lines = []
    assert team.main(["list"], out=lines.append) == 0
    assert lines[0].split() == ["NAME", "MEMBERS", "WORKSPACE"]
    assert lines[1] == f"{'ok':<20} {'claude, codex':<24} /srv/x"
    assert lines[2] == f"{'t1':<20} {'(damaged)':<24} remove it with: sandbox-ai team delete t1 --yes"
    text = "\n".join(lines) + "\n"
    api = w.Api(lambda host, args, timeout=120, input=None: (0, text, ""))
    assert api.teams({"host": "local"}, {}) == [
        {"name": "ok", "members": ["claude", "codex"], "workspace": "/srv/x"},
        {"name": "t1", "members": [], "workspace": "", "damaged": True}], "the header is no team"


def test_list_s_damaged_team_is_red_on_a_terminal(tmp_path, monkeypatch):
    terminal(monkeypatch, True)
    teams(tmp_path)
    lines = []
    team.main(["list"], out=lines.append)
    assert coloured(lines[2], "31", "(damaged)") and plain(lines[2]).split()[:2] == ["t1", "(damaged)"]
    assert plain(lines[2]).index("remove") == plain(lines[1]).index("/srv/x")


@pytest.mark.parametrize("colour", [False, True])
def test_show_is_a_heading_and_two_tables(tmp_path, monkeypatch, colour):
    terminal(monkeypatch, colour)
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "app").mkdir()
    team.start("app", ["claude", "codex"], tmp_path / "app", [], lambda line: None,
               lambda argv, **kw: __import__("subprocess").CompletedProcess(argv, 0, "", ""))
    team.post("app", "codex", "look at the logs", lambda line: None)
    monkeypatch.setattr(team, "member_states", lambda data: {"claude": "running", "codex": "stopped"})
    lines = []
    team.show("app", lines.append)
    shown = [plain(line) for line in lines]
    assert shown[0] == "team app  ~/app"
    assert shown[1].split() == ["MEMBER", "ROLE", "STATE", "VPN"]
    assert shown[2].split() == ["app-claude", "lead", "running", "-"]
    assert shown[3].split() == ["app-codex", "member", "stopped", "-"]
    assert shown[4] == "board" and shown[5].split()[:3] == ["TASK", "FROM", "->"]
    assert shown[6].split()[:5] == ["#1", "human", "->", "codex", "open"] and shown[6].endswith("look at the logs")
    if colour:
        assert coloured(lines[2], "32", "running") and coloured(lines[3], "90", "stopped")
    else:
        assert "\x1b" not in "".join(lines)
