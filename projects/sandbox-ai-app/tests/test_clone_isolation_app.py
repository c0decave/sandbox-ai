"""A duplicate and its original work in one folder, and the Board is the project's (user report 2026-12-14: "after
cloning a session, changes to the new one are changes to the old one"): what the Board shows and keeps for the one was
what it showed and kept for the other. Each of two sessions of a folder has a board of its own now, made from the
options it starts with; a change on one is never seen on the other, and the project's own board stays as it was left.

Offscreen through the real pages; the sessions' records as `sandbox-ai list --json` and the saved options give them."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, board_follow  # noqa: E402

import test_board_todos  # noqa: E402
from test_board_todos import projects, window  # noqa: E402,F401
from test_pages_follow_host import close, isolated, make_window, sai, wait_for  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def stopped(name, folder, ident=None):
    return backend.Instance("session", f"session:{ident or name}", name, session=name, project=str(folder),
                            agent="claude", state="stopped", record={"workspace": str(folder)}, ident=ident or name)


@pytest.fixture
def twins(projects, monkeypatch):
    """The session orig and its duplicate copy (both stopped), in the project web; task alone in api."""
    web, api = projects
    found = [stopped("orig", web), stopped("copy", web), stopped("alone", api)]
    monkeypatch.setattr(test_board_todos, "local_starts", lambda *_: found)
    return found


@pytest.fixture
def started(monkeypatch):
    """The options each session starts with (session_start): the clone's own memory limit."""
    def options(folder, memory):
        return ("claude", ["--no-config", "--workspace", str(folder), "--memory", memory], [])
    return options


def limits_of(board):
    node = board.board.first("limits")
    return node.props.get("--memory") if node is not None else None


def test_two_sessions_of_one_folder_have_each_a_board_of_their_own(qapp, twins, window, projects, started, monkeypatch):
    web, api = projects
    records = {"orig": started(web, "4g"), "copy": started(web, "8g"), "alone": started(api, "2g")}
    monkeypatch.setattr(window.sai, "session_start", lambda ident: records.get(ident))
    board = window.board
    first, second, alone = twins
    assert board_follow.shares_folder(window, first) and board_follow.shares_folder(window, second)
    assert not board_follow.shares_folder(window, alone), "a session alone in its folder keeps the project's board"
    # the original on the Board, changed (not applied) ...
    assert board_follow.show(window, first, quiet=True)
    assert board.active is not None and board.active["own"] and limits_of(board) == "4g"
    board.change("a change of the original", lambda: board.board.first("limits").props.__setitem__("--memory", "5g"))
    assert board.dirty()
    # ... the duplicate's board is its own: its options, not the original's change
    assert board_follow.show(window, second, quiet=True)
    assert board.active["name"] == "copy" and limits_of(board) == "8g" and not board.dirty()
    board.change("a change of the duplicate", lambda: board.board.first("limits").props.__setitem__("--memory", "9g"))
    # back: the original's board is as it was left, its change and not the duplicate's
    assert board_follow.show(window, first, quiet=True)
    assert board.active["name"] == "orig" and limits_of(board) == "5g" and board.dirty()
    assert board_follow.show(window, second, quiet=True)
    assert limits_of(board) == "9g"
    # and the project's own board is a third one: no change of either is on it, and it is not changed by either
    assert board.show_saved_board()
    assert board.active is None and not board.dirty() and limits_of(board) != "9g" and limits_of(board) != "5g"
    assert not (web / ".sandbox-ai.json").exists(), "nothing was written"


def test_the_tab_of_a_session_shows_its_own_board_and_the_projects_tab_the_projects(qapp, twins, window, projects,
                                                                                   started, monkeypatch):
    web, _ = projects
    records = {"orig": started(web, "4g"), "copy": started(web, "8g")}
    monkeypatch.setattr(window.sai, "session_start", lambda ident: records.get(ident))
    board = window.board
    window.show_page("sandboxes")
    first, second = twins[:2]
    window.open_tab(__import__("sandbox_ai_app.ui", fromlist=["instance_entry"]).instance_entry(first))
    assert board.active is not None and board.active["name"] == "orig" and limits_of(board) == "4g"
    window.open_tab(__import__("sandbox_ai_app.ui", fromlist=["instance_entry"]).instance_entry(second))
    assert board.active["name"] == "copy" and limits_of(board) == "8g", "a click on the other tab: that session's board"
    window.set_project(str(web))
    wait_for(qapp, lambda: board.active is None or not board.active.get("own"), 3.0)
    assert board.active is None, "the project's tab: the project's board"


# --- the Board's Clone: a new project is a board of its own ----------------------------------------------------------

from test_board_view import page  # noqa: E402,F401


def test_a_board_cloned_to_a_new_project_changes_independently_of_the_original_in_both_directions(page, tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    page.open_project(str(old), quiet=True)
    page.board.first("workspace").props["path"] = str(old)
    page.board.first("network").props["--allow-tcp"] = ["10.0.0.5:22"]
    assert page.clone_to_project(str(new))
    page.change("an edit of the clone", lambda: page.board.first("network").props.__setitem__("--allow-tcp", ["10.0.0.9:22"]))
    assert page.dirty_for(str(new)) and not page.dirty_for(str(old))
    page.activate(str(old))
    assert page.board.first("network").props["--allow-tcp"] == ["10.0.0.5:22"] and not page.dirty()
    page.change("an edit of the original", lambda: page.board.first("network").props.__setitem__("--allow-tcp", ["10.0.0.7:22"]))
    page.activate(str(new))
    assert page.board.first("network").props["--allow-tcp"] == ["10.0.0.9:22"], "the clone has its own, not the original's"
    assert page.dirty_for(str(old)) and page.dirty_for(str(new))
    assert not (old / ".sandbox-ai.json").exists() and not (new / ".sandbox-ai.json").exists(), "nothing was applied"


def test_the_untrusted_mark_of_a_cloned_board_is_its_own_and_not_the_originals(page, tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    (old / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "claude", "options": ["--memory", "2g"]}))
    assert page.open_project(str(old))
    marked = page.key_of(old) in page.untrusted
    assert page.clone_to_project(str(new))
    page.untrusted.pop(page.key_of(new), None)  # (Apply of the clone lifted its own mark)
    assert (page.key_of(old) in page.untrusted) == marked, "the original's mark is not the clone's to lift"
    assert page.sources[page.key_of(new)]["digest"] is None
