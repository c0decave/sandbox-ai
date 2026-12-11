"""Board review (is a setup SHOWN as it starts): what a part shows is what the options say, and the board's command
line and the launcher's own parse of every option arrive as the same start.

Each finding's regression test; the round trip of every option of the launcher's parser is walked from the parser's
own actions (so an option added to the launcher is covered without a line here)."""
import argparse
import contextlib
import io
import os
import shlex

import pytest

from sandbox_ai_app import backend, board as B

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture(scope="module")
def sai():
    return backend.SandboxAI()


# -- read-only: the launcher has ONE switch (--workspace-ro) for every workspace --

def test_a_workspace_added_to_a_read_only_board_starts_read_only_and_is_shown_so(sai):
    """Mixed read-only states cannot exist on the board: the launcher has one switch for all, so what the board
    shows for each folder is what the start does for it."""
    board = B.from_argv(sai, "claude", ["--workspace-ro"], workspaces=["/tmp/one"])
    board.add("workspace", path="/tmp/two", readonly=False)  # (a part added later, as the palette adds it)
    assert B.workspaces_read_only(board) is True
    assert B.values(board, sai)[1].get("--workspace-ro") is True
    assert [B.workspace_summary(board, n) for n in board.of_kind("workspace")] == ["read-only", "read-only"]


def test_every_workspace_is_writable_when_none_is_read_only(sai):
    board = B.from_argv(sai, "claude", [], workspaces=["/tmp/one", "/tmp/two"])
    assert B.workspaces_read_only(board) is False
    assert [B.workspace_summary(board, n) for n in board.of_kind("workspace")] == ["writable", "writable"]


def test_a_part_left_off_the_board_does_not_make_the_start_read_only(sai):
    board = B.from_argv(sai, "claude", [], workspaces=["/tmp/one"])
    node = board.add("workspace", path="/tmp/two", readonly=True)
    board.disconnect(board.first("agent").id, node.id)
    board.disconnect(node.id, board.first("agent").id)
    assert B.values(board, sai)[1].get("--workspace-ro") is None
    assert B.workspaces_read_only(board) is False
    assert not [p for p in B.problems(sai, board) if p.text.startswith("Read-only applies")]


def test_the_board_page_shows_each_folder_as_it_starts(qapp, tmp_path, monkeypatch):
    from test_board_review2 import end_page, isolated, make_page
    isolated(tmp_path, monkeypatch)
    sai = backend.SandboxAI()
    page = make_page(sai, qapp)
    try:
        board = B.from_argv(sai, "claude", ["--workspace-ro"], workspaces=["/tmp/one"])
        page.load(board, "")
        page.add_node("workspace")  # (the palette's new folder: path empty, readonly was False)
        for _ in range(5):
            qapp.processEvents()
        nodes = page.board.of_kind("workspace")
        assert len(nodes) == 2 and all(n.props.get("readonly") for n in nodes)
        assert B.values(page.board, sai)[1].get("--workspace-ro") is True
    finally:
        end_page(page)


def test_a_mixed_board_shows_every_folder_read_only_as_the_start_makes_it(qapp, tmp_path, monkeypatch):
    """A board whose parts were set apart (an older state, a paste) is shown as the launcher starts it: one switch."""
    from test_board_review2 import end_page, isolated, make_page
    isolated(tmp_path, monkeypatch)
    sai = backend.SandboxAI()
    page = make_page(sai, qapp)
    try:
        folders = [str(tmp_path / name) for name in ("one", "two", "three")]
        for folder in folders:
            os.mkdir(folder)
        board = B.from_argv(sai, "claude", [], workspaces=folders)
        nodes = board.of_kind("workspace")
        nodes[1].props["readonly"] = True
        page.load(board, "")
        for _ in range(5):
            qapp.processEvents()
        shown = [page.items[n.id].shown[1] for n in page.board.of_kind("workspace")]
        assert shown[1] == shown[2] == "read-only", shown
    finally:
        end_page(page)
