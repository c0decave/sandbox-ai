"""A team whose board uses MCP servers the project defines (dead-end audit r4 P9): they are registered on the
team's host (`sandbox-ai mcp import` there, its folders kept), then team start runs - never "Use MCP servers
registered with sandbox-ai mcp" with only OK."""
import json
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, board as B, team_servers, widgets  # noqa: E402
from test_board_view import page  # noqa: E402,F401 - the fixture
from test_board_team import teamed  # noqa: E402,F401 - the fixture

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

IMAGE = "ghcr.io/x/y@sha256:" + "a" * 64


def own_server(page, name="used", definition=None):  # noqa: F811
    node = page.board.add("mcp", name=name, project=True, definition=definition or {"command": ["x"]})
    page.rebuild()
    assert name in B.project_servers(page.board), "the board uses it"
    return node


def answering(page, monkeypatch, there=(), plan=None, refuse=None):  # noqa: F811
    """host_run of PAGE's sandbox-ai answered as a host's `mcp list` and `mcp import` would; the calls."""
    calls = []

    def host_run(host, *args, timeout=120, input=None, limit=None):
        calls.append((host, args, input))
        if args[:2] == ("mcp", "list"):
            return 0, json.dumps([{"name": name} for name in there]), ""
        if args[:2] == ("mcp", "import"):
            document = json.loads(input)
            if refuse:
                return 1, json.dumps({"server": document["name"], "problems": [{"kind": "secret", "text": refuse,
                                                                              "fix": "sandbox-ai secrets set K"}],
                                      "paths": [], "ok": False, "written": False}), ""
            paths = (plan or {}).get("paths", [])
            given = [a for a in args if a.startswith("--path=")]
            missing = [p for p in paths if f"--path={p}={p}" not in given]
            return (1 if missing else 0), json.dumps({
                "server": document["name"], "paths": [{"path": p, "to": None} for p in paths],
                "problems": [{"kind": "path", "text": f"the folder {p} is the source's", "fix": "--path"}
                             for p in missing], "ok": not missing, "written": "--dry-run" not in args and not missing,
            }), ""
        raise AssertionError(args)
    monkeypatch.setattr(page.sai, "host_run", host_run)
    monkeypatch.setattr(page.sai, "host_mcp_list", lambda host: [{"name": name} for name in there])
    return calls


def test_the_export_document_is_what_mcp_import_reads():
    document = team_servers.document("used", {"image": IMAGE, "network": "none"})
    assert document["schema"] == "sandbox-ai-mcp-export" and document["version"] == 1
    assert document["kind"] == "image" and document["name"] == "used"
    assert team_servers.document("c", {"command": ["x"]})["kind"] == "command"


def test_a_team_with_the_projects_own_servers_registers_them_on_its_host_and_starts(teamed, monkeypatch):  # noqa: F811
    page, _node = teamed  # noqa: F811
    own_server(page)
    calls = answering(page, monkeypatch)
    page.check()
    before = len(page.started)
    page.start()
    imports = [(host, args) for host, args, _ in calls if args[:2] == ("mcp", "import")]
    assert imports and all(host == "local" for host, _ in imports), calls
    assert any("--dry-run" not in args for _, args in imports), "written, not only planned"
    assert json.loads([i for _, a, i in calls if a[:2] == ("mcp", "import")][-1])["definition"] == {"command": ["x"]}
    assert len(page.started) == before + 1 and page.started[-1][1] == "sandbox-ai team start rev"
    assert not any("registered with sandbox-ai mcp" in str(shown) for shown in widgets.SHOWN)


def test_a_server_of_that_name_there_is_used_as_it_is(teamed, monkeypatch):  # noqa: F811
    page, _node = teamed  # noqa: F811
    own_server(page)
    calls = answering(page, monkeypatch, there=["used"])
    page.check()
    before = len(page.started)
    page.start()
    assert not [args for _, args, _ in calls if args[:2] == ("mcp", "import")]
    assert len(page.started) == before + 1


def test_its_folders_are_kept_as_the_project_names_them(teamed, monkeypatch, tmp_path):  # noqa: F811
    page, _node = teamed  # noqa: F811
    folder = str(tmp_path / "fw")
    own_server(page, definition={"image": IMAGE, "network": "none",
                                 "mounts": [{"target": "/data", "host": folder, "mode": "ro"}]})
    calls = answering(page, monkeypatch, plan={"paths": [folder]})
    page.check()
    before = len(page.started)
    page.start()
    written = [args for _, args, _ in calls if args[:2] == ("mcp", "import") and "--dry-run" not in args]
    assert written and f"--path={folder}={folder}" in written[-1], calls
    assert len(page.started) == before + 1


def test_what_the_host_cannot_take_is_said_and_nothing_starts(teamed, monkeypatch):  # noqa: F811
    page, _node = teamed  # noqa: F811
    own_server(page)
    answering(page, monkeypatch, refuse="the secret K is not kept here")
    page.check()
    before = len(page.started)
    page.start()
    assert len(page.started) == before
    said = [str(shown) for shown in widgets.SHOWN if "the secret K is not kept here" in str(shown)]
    assert said and "used" in said[-1]


def test_e2e_the_real_sandbox_ai_takes_the_projects_server(teamed, monkeypatch):  # noqa: F811
    page, _node = teamed  # noqa: F811
    made, problems = team_servers.register(page.sai, "local", {"used": {"command": ["x"]}})
    assert (made, problems) == (["used"], [])
    assert "used" in {entry["name"] for entry in page.sai.host_mcp_list("local")}
    assert team_servers.register(page.sai, "local", {"used": {"command": ["x"]}}) == ([], []), "there already"
