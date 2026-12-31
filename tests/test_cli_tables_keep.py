"""sandbox-ai keep NAME as a human reads it (cli-tables review 2026-12-30): what a run got that its project file lacks
is a table - SAVE ([x] ticked), ID (for --only), WHAT - under the start's heading; before: "[x] WHAT  id ID" lines."""
import json

import pytest

from cli_render_helpers import coloured, plain, terminal
from test_keep import keep, run  # noqa: F401
from test_net import fake_resolver, net, no_login_runtime, sandbox  # noqa: F401


@pytest.mark.parametrize("colour", [False, True])
def test_keep_lists_its_items_as_a_table(keep, run, monkeypatch, colour):  # noqa: F811
    terminal(monkeypatch, colour)
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    lines = []
    assert keep.main(["codex-1234abcd"], out=lines.append) == 0
    shown = [plain(line) for line in lines]
    assert shown[1].split() == ["SAVE", "ID", "WHAT"]
    assert shown[2].split()[:2] == ["[x]", "device:/dev/ttyUSB0"], shown
    if colour:
        assert coloured(lines[2], "32", "[x]")
    else:
        assert "\x1b" not in "".join(lines)
