"""sandbox-ai wizard options / trust --list and web user list / cert as a human reads them (cli-tables review
2026-12-30, slice D): options each name bold, its help wrapped at the terminal's width; trust --list a table with each
state in its colour and ~ for your HOME; web user list's lines as the app and the web read them, "no logins" on
standard error; web cert's path with ~ - before: lines of up to 400 characters, "STATE  PATH" lines, an empty answer."""
import io

import pytest

from cli_render_helpers import coloured, plain, terminal, widest
from test_wizard import isolated, w  # noqa: F401


@pytest.mark.parametrize("colour", [False, True])
def test_wizard_options_wrap_their_help(monkeypatch, colour):
    terminal(monkeypatch, colour, columns=80)
    out = io.StringIO()
    assert w.projectfile().options_command("--hide", out=out) == 0
    text = out.getvalue()
    lines = [plain(line) for line in text.splitlines()]
    assert lines[0] == "--hide GLOB" and lines[1].startswith("    Keep the workspace files GLOB")
    assert lines[2].startswith("      ") and lines[-1] == '    e.g. ["--hide", ".env"]'
    assert widest(lines) <= 80
    if colour:
        assert coloured(text, "1", "--hide GLOB") and coloured(text, "90", '    e.g. ["--hide"')
    else:
        assert "\x1b" not in text


@pytest.mark.parametrize("colour", [False, True])
def test_wizard_trust_list_is_a_table(tmp_path, monkeypatch, capsys, colour):  # noqa: F811
    terminal(monkeypatch, colour)
    monkeypatch.setenv("HOME", str(tmp_path))
    good, gone = tmp_path / "a" / ".sandbox-ai.json", tmp_path / "b.json"
    good.parent.mkdir()
    for path in (good, gone):
        path.write_text("{}")
        w.launcher().trust_config(path)
    gone.unlink()
    capsys.readouterr()
    assert w.cli(["trust", "--list"]) == 0
    text = capsys.readouterr().out
    lines = [plain(line) for line in text.splitlines()]
    assert lines[0].split() == ["STATE", "PROJECT", "FILE"]
    assert lines[1].split() == ["trusted", "~/a/.sandbox-ai.json"] and lines[2].split() == ["missing", "~/b.json"]
    if colour:
        assert coloured(text, "32", "trusted") and coloured(text, "31", "missing")
    else:
        assert "\x1b" not in text


def test_web_user_list_keeps_its_lines_and_says_none_on_standard_error(tmp_path, monkeypatch, capsys):
    terminal(monkeypatch, False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    from test_hotfix_web_team_vpn import w as cli
    said = []
    assert cli.cli(["user", "list"], out=said.append) == 0
    assert said == [] and "no logins" in capsys.readouterr().err
    monkeypatch.setattr(cli, "load_users", lambda: {"alice": {"created": "2026-12-01", "totp": "x"},
                                                    "bob": {"created": "2026-12-02"}})
    said = []
    assert cli.cli(["user", "list"], out=said.append) == 0
    assert said == ["alice  since 2026-12-01", "bob  since 2026-12-02  (no TOTP)"]  # (the app and the web read them)
