"""sandbox-ai safeguards as a human reads it (cli-tables review 2026-12-30): a record of an error level (a canary, a
failed safety check, out of memory) in red, a warning yellow - the error colour was asked for by a name textout has
not ("fail"), so an error looked like nothing; the kinds table's levels in their state colours."""
import importlib.util
import json
from pathlib import Path

import pytest

from cli_render_helpers import coloured, plain, terminal

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("safeguards_cli_tables", ROOT / "sandbox/safeguards.py")
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)


@pytest.fixture(autouse=True)
def own_config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))


def records(tmp_path):
    folder = tmp_path / "logs"
    folder.mkdir()
    (folder / S.FILE).write_text("".join(json.dumps(entry) + "\n" for entry in (
        {"kind": "canary", "level": "error", "time": "2026-12-30T10:00:00Z", "run": "claude-abc",
         "what": "the decoy ~/.aws/credentials was read", "why": "a planted credential", "fix": "sandbox-ai canaries"},
        {"kind": "dns", "level": "warning", "time": "2026-12-30T10:01:00Z", "run": "claude-abc",
         "what": "pypi.org refused", "fix": "sandbox-ai net allow claude-abc --allow-host pypi.org"})))
    return folder


@pytest.mark.parametrize("colour", [False, True])
def test_an_error_record_is_red_a_warning_yellow(tmp_path, monkeypatch, colour):
    terminal(monkeypatch, colour)
    out = []
    assert S.cli(["--log-dir", str(records(tmp_path))], out.append) == 0
    text = "\n".join(out)
    assert "canary" in plain(text) and "pypi.org refused" in plain(text)
    if colour:
        assert coloured(text, "31", "canary") and coloured(text, "33", "dns")
    else:
        assert "\x1b" not in text


@pytest.mark.parametrize("colour", [False, True])
def test_the_kinds_table_colours_its_levels(monkeypatch, colour):
    terminal(monkeypatch, colour)
    out = []
    assert S.cli(["kinds"], out.append) == 0
    text = "\n".join(out)
    assert plain(out[0]).split() == ["KIND", "LEVEL", "WHAT", "MUTED"]
    if colour:
        assert coloured(text, "31", "error") and coloured(text, "33", "warning")
    else:
        assert "\x1b" not in text
