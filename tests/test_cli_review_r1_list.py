"""CLI output review R1 (2026-12-30): `sandbox-ai list` on an 80-column terminal - its table was 108 to 119 columns
wide (nine columns before the workspace), its notes below one line each far past the edge, the empty list one line of
106 characters. Now the columns it can do without are left out where the terminal is too narrow (--json and a wide
terminal keep them all), every line below the table wraps under itself."""
import pytest

from test_starts import isolated, make_mcp, make_start, register, st  # noqa: F401
from cli_render_helpers import assert_aligned, coloured, plain, terminal, widest

LONG = "/home/alice/c0de/projects/clients/2026/press-the-awesome-way"
NAME = "web-frontend-with-a-long-name"


def several(tmp_path):
    make_start(NAME, tmp_path, pid=101, workspace=LONG, agent="claude")
    make_start("api", tmp_path, pid=102, workspace="/srv/api", paused=True)
    make_start("old", None, workspace="/srv/old")
    register("claude-1", start=NAME, version="0.2.72", mode={"name": "medium"})
    register("codex-1", start="api", version="0.2.90", mode={"name": "strict"}, pentest={"on": True})
    register("loose-run", version="0.2.90")
    make_mcp(tmp_path, "github", pid=103)


@pytest.mark.parametrize("colour", [False, True])
@pytest.mark.parametrize("columns", [80, 160])
def test_list_fits_the_terminal(tmp_path, monkeypatch, colour, columns):
    monkeypatch.setenv("HOME", "/home/alice")
    monkeypatch.setattr(st, "installed_version", lambda: "0.2.90")
    terminal(monkeypatch, colour, columns=columns)
    several(tmp_path)
    for argv in (["list"], ["list", "--all"]):
        lines = []
        assert st.main(argv, out=lines.append) == 0
        shown = [plain(line) for line in lines]
        assert widest(lines) <= columns, "\n".join(shown)
        header = shown[0].split()
        assert header[:1] == ["NAME"] and "STATE" in header and "AGENT" in header and header[-1] == "WORKSPACE"
        if columns == 160:
            assert header == st.HEADERS, header
        else:
            assert "HOME" not in header and "KIND" not in header, header
        names = (NAME, "api", "loose-run", "old", "mcp-github")
        table = [lines[0]] + [line for line in lines[1:] if plain(line).split("  ")[0].strip() in names]
        assert len(table) >= 4
        assert_aligned(table, header)
        assert any("pentest" in line for line in shown), shown  # (MODE stays: the red word of a start in pentest)
        older = [index for index, line in enumerate(shown) if "runs on an older sandbox-ai" in line]
        assert len(older) == 1, shown
        rest = " ".join(line.strip() for line in shown[older[0]:older[0] + 3])
        assert f"sandbox-ai resume {NAME} --restart" in rest
        if colour:
            assert coloured("\n".join(lines), "33", f"{NAME} runs on an older")
            assert coloured("\n".join(lines), "32", "running") and coloured("\n".join(lines), "31", "pentest")
        else:
            assert "\x1b" not in "".join(lines)


def test_list_json_keeps_every_field_at_80_columns(tmp_path, monkeypatch):
    terminal(monkeypatch, False, columns=80)
    several(tmp_path)
    lines = []
    assert st.main(["list", "--json"], out=lines.append) == 0
    import json
    found = json.loads("\n".join(lines))
    assert {"name", "kind", "agent", "state", "mode", "version", "started", "home", "workspace"} <= set(found[0])


@pytest.mark.parametrize("colour", [False, True])
def test_the_empty_list_is_one_short_line(tmp_path, monkeypatch, colour):
    terminal(monkeypatch, colour, columns=80)
    lines = []
    assert st.main(["list"], out=lines.append) == 0
    assert [plain(line) for line in lines] == [st.EMPTY] and len(st.EMPTY) <= 80
    assert ("\x1b[90m" in lines[0]) == colour


@pytest.mark.parametrize("colour", [False, True])
def test_list_folders_is_a_table_with_home_short_paths(tmp_path, monkeypatch, colour):
    """`list --folders`: hand-made "ljust" padding, its header without weight, a path past the edge at 80 columns.
    Now textout.table: a bold header on a terminal, the folder last (wrapped), your HOME as ~."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    terminal(monkeypatch, colour, columns=80)
    long = tmp_path / "home" / "c0de" / "clients" / ("a-very-long-project-folder-" * 3).strip("-")
    make_start("web", None, workspace=str(long))
    lines = []
    assert st.main(["list", "--folders"], out=lines.append) == 0
    shown = [plain(line) for line in lines]
    assert shown[0].split() == ["NAME", "KIND", "FOLDER"]
    assert ("\x1b[1mNAME" in lines[0]) == colour
    assert widest(lines) <= 80, "\n".join(shown)
    assert any(line.startswith("web ") and line.split()[1] == "session-home" and line.endswith("/home")
               for line in shown), shown
