"""sandbox-ai outdated as a human reads it (cli-tables review 2026-12-30): what has an update a table under a bold
header whose last column (what changes) wraps at the terminal's width, the command whole - before: hand-padded columns, as wide as the longest command;
nothing coloured when colour is off."""
import importlib.util
from pathlib import Path

import pytest

from cli_render_helpers import plain, terminal, widest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("outdated_cli_tables", ROOT / "sandbox/outdated.py")
o = importlib.util.module_from_spec(spec)
spec.loader.exec_module(o)

FOUND = {"count": 2, "read": 1767088800, "modes": {"mcp": "notify", "toolchain": "notify"}, "window": None,
         "security_mode": "medium",
         "items": [{"kind": "mcp", "name": "playwright", "what": "1.2.0 -> 1.3.0 (signed by the catalog's key)",
                    "command": "sandbox-ai mcp update playwright --restart"},
                   {"kind": "toolchain", "name": "go", "what": "1.25.1 -> 1.26.0",
                    "command": "sandbox-ai toolchain update go"}]}


@pytest.mark.parametrize("colour", [False, True])
def test_outdated_is_a_table_that_fits_the_terminal(monkeypatch, colour):
    terminal(monkeypatch, colour, columns=90)
    lines = o.text_lines(FOUND)
    shown = [plain(line) for line in lines]
    assert shown[0].startswith("2 outdated; as the catalogs were read ")
    assert shown[1].split() == ["KIND", "NAME", "TAKE", "IT", "WITH", "WHAT"]
    assert shown[2].split()[:3] == ["MCP", "server", "playwright"]
    assert "sandbox-ai mcp update playwright --restart" in shown[2], "the command whole, to copy"
    assert widest(lines) <= 90, "\n".join(shown)
    if colour:
        assert lines[1].lstrip().startswith("\x1b[1m")
    else:
        assert "\x1b" not in "".join(lines)
