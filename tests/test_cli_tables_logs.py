"""sandbox-ai logs (the summary) as a human reads it (cli-tables review 2026-12-30): each part a heading, its counts a
table under a header with the count right-aligned and last - the names before it come from the agent, never wrapped
into a line of their own; before: "{count:5}  NAME" and "{option:40}" padding."""
import pytest

from cli_render_helpers import coloured, plain, terminal
from test_tools import log_dir, logs  # noqa: F401


@pytest.mark.parametrize("colour", [False, True])
def test_the_summary_is_headings_and_tables(tmp_path, monkeypatch, colour):
    terminal(monkeypatch, colour)
    directory = log_dir(tmp_path, [{"host": "pypi.org"}, {"host": "pypi.org"},
                                   {"address": "192.0.2.9", "protocol": "tcp", "port": 8080}],
                        [{"action": "write", "path": "/work/a.txt"}, {"action": "read", "path": "/work/b"}])
    lines = []
    logs.report(logs.summarize(directory), lines.append)
    shown = [plain(line) for line in lines]
    assert shown[0].startswith("Logs in ")
    assert "Blocked egress: 3 event(s)" in shown
    at = shown.index("Blocked egress: 3 event(s)")
    assert shown[at + 1].split() == ["TARGET", "COUNT"] and shown[at + 2].split()[-1] == "2"
    allow = shown.index("To allow them (each widens the sandbox; review first):")
    assert shown[allow + 1].split() == ["OPTION", "WHY", "COUNT"]
    assert shown[allow + 2].lstrip().startswith("--allow-pypi ") and shown[allow + 2].rstrip().endswith("2x")
    assert any(line.split() == ["FOLDER", "COUNT"] for line in shown)
    if colour:
        assert coloured("\n".join(lines), "36", "Blocked egress: 3 event(s)")
    else:
        assert "\x1b" not in "".join(lines)
