"""Review 0.2.81 f (the Board, the new dialogs, the Sessions page): one permanent test per finding."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, widgets  # noqa: E402
from test_remote_chooser import host  # noqa: E402,F401
from test_remote_paths import board, sai, shown_project, workspaces  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

UNTRUSTED = {"version": 1, "agent": "claude", "mode": "lax", "options": ["--egress-all-allow"]}


@pytest.fixture
def untrusted_of_a_host(board, sai, host, monkeypatch, wait):
    """The board of lab's folder proj, read from a project file nobody trusted there; then this machine chosen."""
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    shown_project(sai, monkeypatch, UNTRUSTED, trusted=False)
    assert board.open_remote_project(str(host / "proj"))
    assert wait(lambda: board.remote_project == ("lab", str(host / "proj")), 20)
    assert board.untrusted.get(""), "Start asks before it starts it there as shown"
    monkeypatch.setattr(sai, "review_project", backend.SandboxAI.review_project.__get__(sai))
    assert board.host_choice.choose("local")
    return board


def test_a_hosts_untrusted_board_changed_to_a_folder_here_is_not_trusted_either(untrusted_of_a_host, tmp_path, wait):
    """A board read from another host's project file that nobody trusted, then this machine chosen and Change folder…
    to a folder here: the mark that Start waits for Apply was dropped (only a board with a folder of this machine
    carried it), and Start ran the untrusted file's settings unasked - also those no part shows."""
    board, new = untrusted_of_a_host, tmp_path / "new"
    new.mkdir()
    assert board.change_folder(str(new))
    assert wait(lambda: board.directory == str(new), 20)
    assert board.untrusted.get(board.key_of(str(new))), "not trusted on the new folder either: Start waits for Apply"
    assert board.sources[board.key_of(str(new))]["trusted"] is False


def test_a_clone_of_a_hosts_untrusted_board_into_a_folder_here_is_not_trusted_either(untrusted_of_a_host, tmp_path):
    board, new = untrusted_of_a_host, tmp_path / "clone"
    new.mkdir()
    assert board.clone_to_project(str(new))
    assert board.directory == str(new)
    assert board.untrusted.get(board.key_of(str(new))), "a clone of an untrusted board is not trusted either"
    assert board.sources[board.key_of(str(new))]["trusted"] is False
