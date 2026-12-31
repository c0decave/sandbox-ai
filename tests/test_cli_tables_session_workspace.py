"""sandbox-ai session list / status / options and workspace list as a human reads them (cli-tables review 2026-12-30,
slice D): session list's status in the colour of its state word (textout.STATES, not a map of its own), status the name
and state as the heading with aligned fields, options one option (with its value) per line; workspace list textout's
table with ~ for your HOME - before: "NAME: STATE - SEEN" prose, every option in one line, an ljust table."""
import importlib.util
from pathlib import Path

import pytest

from cli_render_helpers import coloured, plain, terminal
from test_session_options import isolated, m, make  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("colour", [False, True])
def test_session_options_are_one_per_line(capsys, monkeypatch, colour):
    terminal(monkeypatch, colour)
    make()
    assert m.cli(["options", "s"]) == 0
    text = capsys.readouterr().out
    lines = [plain(line) for line in text.splitlines()]
    assert lines[0] == "s  stopped  saved options"
    assert lines[1:] == ["  --workspace /srv/w", "  --cpus 2", "  --allow-host=a.example", "  --allow-pypi",
                         "  --allow-host b.example", "  --allow-tcp 192.0.2.4:22"]
    if colour:
        assert coloured(text, "90", "stopped")  # (STATES: stopped)
    else:
        assert "\x1b" not in text


@pytest.mark.parametrize("colour", [False, True])
def test_session_status_is_a_heading_and_fields(capsys, monkeypatch, colour):
    terminal(monkeypatch, colour)
    make()
    assert m.cli(["status", "s"]) == 0
    text = capsys.readouterr().out
    lines = [plain(line) for line in text.splitlines()]
    assert lines[0] == "s  stopped"
    assert lines[1].startswith("  seen    ") and lines[2].startswith("  attach  ")
    assert lines[1].index(lines[1].split()[1]) == lines[2].index(lines[2].split()[1])  # the values in one column
    if colour:
        assert coloured(text, "90", "stopped")
    else:
        assert "\x1b" not in text


def test_session_list_colours_its_status_as_every_table_does(capsys, monkeypatch):
    terminal(monkeypatch, True)
    make()
    assert m.cli(["list"]) == 0
    text = capsys.readouterr().out
    assert coloured(text, "90", "stopped")  # (STATES: stopped - the same as in every other table)
    assert plain(text).splitlines()[1].split()[:3] == ["s", "codex", "stopped"]


def workspaces():
    spec = importlib.util.spec_from_file_location("sandbox_workspaces_cli_tables", ROOT / "sandbox" / "workspaces.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("colour", [False, True])
def test_workspace_list_is_textout_s_table(tmp_path, monkeypatch, colour):
    terminal(monkeypatch, colour)
    monkeypatch.setenv("HOME", str(tmp_path))
    entries = [{"sandbox": "/work", "mode": "rw", "source": "start", "host": str(tmp_path / "src" / "app")},
               {"sandbox": "/workspaces/lib", "mode": "ro", "source": "added", "host": "/srv/lib", "state": "pending"}]
    lines = workspaces().list_lines({"run": "r1"}, entries)
    shown = [plain(line) for line in lines]
    assert shown[0].split() == ["SANDBOX", "MODE", "SOURCE", "HOST"]
    assert shown[1].split() == ["/work", "rw", "start", "~/src/app"]
    assert shown[2].split() == ["/workspaces/lib", "ro", "added,", "pending", "/srv/lib"]
    assert shown[1].index("~/src/app") == shown[2].index("/srv/lib")
    if colour:
        assert coloured("\n".join(lines), "1", "SANDBOX") and coloured("\n".join(lines), "33", ", pending")
    else:
        assert "\x1b" not in "".join(lines)
