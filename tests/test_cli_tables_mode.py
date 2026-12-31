"""sandbox-ai mode NAME as a human reads it (cli-tables review 2026-12-30): its mode as a heading, what may change it
with the keys aligned, the modes as a table (the one it has marked, a refused one red); --json as it was."""
import importlib.util
import json
from pathlib import Path

import pytest

from cli_render_helpers import coloured, plain, terminal, widest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("mode_cmd_cli_tables", ROOT / "sandbox/mode_cmd.py")
mode_cmd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mode_cmd)

FOUND = {"name": "web", "run": "claude-abc", "mode": "high", "started": "medium", "changed": "2026-12-30T10:00:00Z",
         "origin": "cli", "floor": {"mode": "medium", "by": "a preset"}, "live": True, "live_why": None,
         "restartable": False, "restart_why": "it is a task without a kept start", "pending": ["its CPU limit"],
         "modes": [{"name": "open", "summary": "every restriction lifted", "direction": "laxer",
                    "refused": "below the floor medium (a preset)"},
                   {"name": "medium", "summary": "the default", "direction": "laxer", "refused": None},
                   {"name": "high", "summary": "fewer hosts", "direction": "same", "refused": None},
                   {"name": "paranoid", "summary": "nothing leaves", "direction": "stricter", "refused": None}]}


@pytest.mark.parametrize("colour", [False, True])
def test_the_mode_of_a_running_sandbox_is_a_heading_fields_and_a_table(monkeypatch, colour):
    terminal(monkeypatch, colour)
    monkeypatch.setattr(mode_cmd, "show", lambda run: FOUND)
    out = []
    assert mode_cmd.main(["web"], out=out.append) == 0
    text = "\n".join(out)
    lines = [plain(line) for line in out]
    assert lines[0].startswith("web: security mode high") and "started as medium" in lines[0]
    fields = [line for line in lines[1:] if line.startswith("  ") and not line.startswith("   ")]
    values = {line[:2 + len("needs a restart")].strip(): line[2 + len("needs a restart") + 2:] for line in fields[:4]}
    assert values == {"floor": "medium (a preset)", "needs a restart": "its CPU limit",
                      "while it runs": "it can be changed: sandbox-ai mode web MODE",
                      "with a restart": "not possible: it is a task without a kept start"}, fields
    header = next(line for line in lines if "DIRECTION" in line)
    assert header.split() == ["MODE", "DIRECTION", "WHAT"]
    high = next(line for line in lines if " high " in line and "fewer hosts" in line)
    assert high.split()[:3] == ["*", "high", "same"]
    assert widest(out) <= 100
    if colour:
        assert coloured(text, "31", "refused: below the floor") and coloured(text, "36", "web: security mode")
    else:
        assert "\x1b" not in text
    out.clear()
    assert mode_cmd.main(["web", "--json"], out=out.append) == 0 and json.loads(out[0]) == FOUND
