"""sandbox-ai update mode as a human reads it (cli-tables review 2026-12-30): one field a line with the keys aligned -
before: "mode: ...", "last check: ...", "next check: ..." of different widths; a failed image build red."""
import importlib.util
from pathlib import Path

import pytest

from cli_render_helpers import coloured, plain, terminal

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("updates_cli_tables", ROOT / "sandbox/updates.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

STATUS = {"mode": "auto", "chosen": True, "window": "02:00-04:30", "source": "https://example.org/sandbox-ai",
          "last_check": None, "result": None, "next_check": None, "timer": {"installed": True}, "manual": None,
          "downloaded": None, "waiting": None, "last_install": None, "rollback": "0.2.89", "notes": None,
          "images": {"setting": "daily", "failed": {"claude": {"time": None, "error": "no space left"}}}}


@pytest.mark.parametrize("colour", [False, True])
def test_update_mode_is_aligned_fields(monkeypatch, colour):
    terminal(monkeypatch, colour)
    monkeypatch.setattr(P, "status", lambda info, run: STATUS)
    lines = []
    assert P.show(out=lines.append) == 0
    shown = [plain(line) for line in lines]
    keys = [line.split("  ")[0] for line in shown if not line.startswith(" ")]
    assert keys == ["mode", "window", "source", "last check", "next check", "rollback", "images"], shown
    starts = {line.index(line.split("  ", 1)[1].lstrip()) for line in shown if not line.startswith(" ")}
    assert len(starts) == 1, "the values start in one column"
    error = next(line for line in lines if "its build failed" in line)
    if colour:
        assert coloured(error, "31", "  error: claude")
    else:
        assert "\x1b" not in "".join(lines)
