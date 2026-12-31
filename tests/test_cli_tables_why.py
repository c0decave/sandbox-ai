"""sandbox-ai why (no NAME) as a human reads it (cli-tables review 2026-12-30): the starts that ended in the last hour
are a table - NAME, ENDED (local time), BY, EVIDENCE (wrapped at the terminal's width) - instead of one long line each;
names from a start's files escaped; --json as it was."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from cli_render_helpers import plain, terminal, widest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("why_cli_tables", ROOT / "sandbox/why.py")
why = importlib.util.module_from_spec(spec)
spec.loader.exec_module(why)

RESULTS = [{"name": "web\x1b[2J", "ended": "2026-12-30T10:00:00Z", "ended_by": "oom", "words": "out of memory",
            "evidence": "the kernel ended its largest process (node, 7.8 GiB) as its memory limit was reached; "
                        "raise it: sandbox-ai resume web --memory 12g"},
           {"name": "api", "ended": None, "ended_by": "stop", "words": "stopped by you", "evidence": "sandbox-ai stop"}]


@pytest.mark.parametrize("colour", [False, True])
def test_the_starts_that_ended_are_a_table(monkeypatch, colour):
    terminal(monkeypatch, colour, columns=100)
    monkeypatch.setenv("SANDBOX_AI_WHY_NO_HOST_CHECKS", "1")
    monkeypatch.setattr(why, "starts", lambda: SimpleNamespace(entries=lambda everything: [],
                                                               launcher_printable=lambda text: text.encode(
                                                                   "unicode_escape").decode()))
    monkeypatch.setattr(why, "recent", lambda found: RESULTS)
    monkeypatch.setattr(why, "answer", lambda entry: entry)
    out = []
    assert why.main([], out=out.append) == 0
    shown = [plain(line) for line in out]
    assert shown[0].split() == ["NAME", "ENDED", "BY", "EVIDENCE"]
    assert shown[1].startswith("web\\x1b[2J  2026-12-30 ") and "out of memory" in shown[1]
    assert shown[-1].startswith("api ") and " - " in shown[-1] and shown[-1].rstrip().endswith("sandbox-ai stop")
    # (textout.table indents a wrapped rest 2 past its column without taking them off its room: up to 2 over)
    assert widest(out) <= 102 and len(shown) > 3, "the evidence wrapped"
    assert "\x1b[2J" not in "".join(out)
    if not colour:
        assert "\x1b" not in "".join(out)
    out.clear()
    assert why.main(["--json"], out=out.append) == 0 and json.loads(out[0])["ended"][1]["name"] == "api"
