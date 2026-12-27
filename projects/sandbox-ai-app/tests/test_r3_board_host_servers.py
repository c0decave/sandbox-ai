"""A board with MCP servers the project defines starts on a host too (round-3 audit A1, high).

It was refused there - "On {host}, use MCP servers registered there (sandbox-ai mcp list)" - with the reason that
Apply writes the project file on this machine only. Apply writes and trusts the file on the host (apply_on_host), so
the start takes the same route as here: the file there read by that host's sandbox-ai; trusted and exactly the board,
the start runs from it; else Apply's one question, the file written and trusted there, and the start goes on."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, board as B, host_project, widgets  # noqa: E402
from test_remote_parity import MADE, board, cleaned, env, sai  # noqa: E402,F401 - the fixtures


@pytest.fixture
def page(board, sai, monkeypatch):
    board.board.add("workspace", path="/srv/work/project")
    board.board.add("mcp", name="search", project=True, definition={"command": ["search-mcp"]})
    assert B.project_servers(board.board) == ["search"]
    board.ran = []
    monkeypatch.setattr(board, "run_start", lambda argv, embedded, session, **kw: board.ran.append(list(argv)) or True)
    return board


def shown(document, trusted=True):
    digest = "a" * 64
    return {"path": "/srv/work/project/.sandbox-ai.json", "digest": digest, "document": document,
            "trusted": trusted, "trusted_digest": digest if trusted else None, "problem": None}


def test_the_start_on_a_host_takes_the_trusted_project_file_there(page, sai, monkeypatch):
    import json
    document, main = B.project_document(sai, page.board)
    asked = []
    monkeypatch.setattr(sai, "host_project_show", lambda host, path: asked.append((host, path)) or
                        shown(json.loads(json.dumps(document))), raising=False)
    assert page.start_now(["search"], True, None) is True
    assert asked == [("ct1", "/srv/work/project/.sandbox-ai.json")]
    assert page.ran == [B.file_start_argv(sai, page.board)], "from the file: its servers are known to the launcher"
    assert "--no-config" not in page.ran[0] and "--workspace" in page.ran[0]
    assert not [title for title, _text, _ in widgets.SHOWN if title == "Not started"]


@pytest.mark.parametrize("state", ["missing", "differs", "untrusted"])
def test_a_file_that_is_not_the_trusted_board_is_written_and_trusted_there_then_it_starts(page, sai, monkeypatch,
                                                                                          state):
    import json
    document, main = B.project_document(sai, page.board)

    def show(host, path):
        if state == "missing":
            raise ValueError("no project file there")
        return shown({"version": 1, "agent": "codex"}) if state == "differs" else \
            shown(json.loads(json.dumps(document)), trusted=False)
    monkeypatch.setattr(sai, "host_project_show", show, raising=False)
    written = []

    def ask_and_write(parent, sai_, host, directory, doc, intro, source=None, done=None):
        written.append((host, directory, doc, intro))
        done(f"{directory}/.sandbox-ai.json")
    monkeypatch.setattr(host_project, "ask_and_write", ask_and_write)
    assert page.start_now(["search"], True, None) is True
    assert [(host, directory) for host, directory, _doc, _intro in written] == [("ct1", "/srv/work/project")]
    assert written[0][2] == document and "MCP servers the project defines (search)" in written[0][3]
    assert "written and trusted now, then the sandbox starts" in written[0][3]
    assert page.ran == [B.file_start_argv(sai, page.board)], "the start goes on by itself"


def test_a_declined_apply_starts_nothing(page, sai, monkeypatch):
    monkeypatch.setattr(sai, "host_project_show", lambda host, path: (_ for _ in ()).throw(ValueError("none")),
                        raising=False)
    monkeypatch.setattr(host_project, "ask_and_write",
                        lambda parent, sai_, host, directory, doc, intro, source=None, done=None: done(None))
    assert page.start_now(["search"], True, None) is True
    assert page.ran == []


def test_a_host_that_is_too_old_to_show_the_file_offers_its_update(page, sai, monkeypatch):
    def show(host, path):
        raise backend.HostTooOld(host, ("wizard", "trust"), ["--show"])
    monkeypatch.setattr(sai, "host_project_show", show, raising=False)
    page.start_now(["search"], True, None)
    title, text, _ = widgets.SHOWN[-1]
    assert title == "Not started" and backend.too_old_said(text) == ("ct1", False)
    assert page.ran == []


def test_the_board_no_longer_refuses_project_servers_on_a_host():
    from pathlib import Path
    source = (Path(B.__file__).parent / "board_view_05_projects.py").read_text(encoding="utf-8")
    assert "On {host}, use MCP servers registered" not in source
    assert "Apply writes the project file on this machine; on {host}" not in source
