"""sandbox-ai limits RUN --show as a human reads it (cli-tables review 2026-12-30): one field a line, the keys aligned,
"none" (no limit) muted - before: one line "memory 8g, swap none, ..."; --json as it was."""
import json

import pytest

from cli_render_helpers import coloured, plain, terminal
from test_devices import d, limits_world, world  # noqa: F401


@pytest.mark.parametrize("colour", [False, True])
def test_limits_show_is_aligned_fields(world, tmp_path, monkeypatch, colour):  # noqa: F811
    terminal(monkeypatch, colour)
    proc, record = world
    root, finder = limits_world(tmp_path)
    monkeypatch.setattr(d.module("net"), "running", lambda: {"mine": {**record, "run": "mine"}})
    real = d.current_limits
    monkeypatch.setattr(d, "current_limits", lambda r: real(r, finder, root))
    lines = []
    assert d.main(["mine", "--show"], out=lines.append, prog="limits") == 0
    shown = [plain(line) for line in lines]
    assert shown == ["limits of mine", "  memory       8g", "  swap         none", "  memory.high  7.4g",
                     "  cpus         4", "  pids         4096"]
    if colour:
        assert coloured(lines[0], "36", "limits of mine") and coloured(lines[2], "90", "none")
    else:
        assert "\x1b" not in "".join(lines)
    lines.clear()
    assert d.main(["mine", "--show", "--json"], out=lines.append, prog="limits") == 0 and "\x1b" not in lines[0]
    assert json.loads(lines[0])["memory"] == 8589934592
