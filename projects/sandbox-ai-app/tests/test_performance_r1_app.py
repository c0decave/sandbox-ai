"""Performance round 1 of 0.2.54 (the app): what a list of 10,000 files, a board of 120 workspaces and the Terminals page
no longer cost at every step - counted, never timed (one loose bound where an old cost grew with the square of the
size), and compared with what the code before gave."""
import json
import os
import random
import subprocess

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QItemSelectionModel, QModelIndex, Qt  # noqa: E402
from sandbox_ai_app import backend, board as B, files_page, widgets  # noqa: E402


def file_rows(count):
    """A FileRows model of "." and ".." and COUNT entries: names, sizes, and the sort keys files_page gives them."""
    model = files_page.FileRows(["Name", "Size"], numeric=(1,))
    values = [[files_page.HERE, ""], [files_page.UP, ""], *[[f"file{i:05d}", i % 97] for i in range(count)]]
    sorts = [None, None, *[((i % 5 != 0), i) for i in range(count)]]
    model.set_rows(model.make_rows(values, sort=sorts))
    return model


def test_a_row_model_gives_its_flags_without_working_them_out_again(qapp):
    model = file_rows(50)
    assert model.flags(model.index(5, 0)) is widgets.ROW_FLAGS
    assert model.flags(model.index(5, 1)) == Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
    assert model.flags(model.index(0, 0)) == Qt.ItemFlag.ItemIsEnabled  # "." is shown, never selected
    model.up_enabled = False
    assert model.flags(model.index(1, 0)) == Qt.ItemFlag.NoItemFlags  # ".." at the top of a pane: greyed out
    model.up_enabled = True
    assert model.flags(model.index(1, 0)) == Qt.ItemFlag.ItemIsEnabled
    assert model.flags(QModelIndex()) == widgets.ROW_FLAGS
    assert widgets.RowModel(["a"]).flags(QModelIndex()) == widgets.ROW_FLAGS


def test_sorting_moves_the_persistent_indexes_without_asking_for_an_index_each(qapp, monkeypatch):
    """Measured with 10,000 rows (all selected): Qt keeps a persistent index for each selected row while a list is
    sorted; model.index() for each of them asked the Python rowCount and columnCount (~40,000 calls a sort);
    createIndex asks for none."""
    from PySide6.QtCore import QPersistentModelIndex
    model = file_rows(1500)
    held = [QPersistentModelIndex(model.index(row, 0)) for row in range(2, 1502)]
    keys = [model.rows[index.row()].values[0] for index in held]
    asked = []
    index = model.index
    monkeypatch.setattr(model, "index", lambda *a, **k: asked.append(1) or index(*a, **k))
    model.sort(1, Qt.SortOrder.DescendingOrder)
    sizes = [model.rows[r].values[1] for r in range(2, len(model.rows))]
    assert sizes == sorted(sizes, reverse=True) and not asked, len(asked)
    assert [model.rows[i.row()].values[0] for i in held] == keys  # each still on its own row


def reference_overlaps(board):
    """workspace_overlaps as it was before 0.2.54: each folder compared with every one before it."""
    from pathlib import PurePosixPath
    import posixpath
    found, seen = [], []
    for node in board.included():
        path = str(node.props.get("path", "")).strip() if node.kind == "workspace" else ""
        if not path or B.remote_source.is_remote(path) or B.PLACEHOLDER.search(path) or \
                not os.path.isabs(os.path.expanduser(path)):
            continue
        here = PurePosixPath(posixpath.normpath(path))
        for other in seen:
            if here == other or other in here.parents or here in other.parents:
                found.append((str(other), str(here), node.id))
                break
        seen.append(here)
    return found


def workspace_board(paths):
    board = B.Board()
    agent = board.add("agent")
    for path in paths:
        node = board.add("workspace", path=path)
        board.connect(node.id, agent.id)
    return board


def test_the_overlap_check_finds_what_the_comparison_one_by_one_found():
    rng = random.Random(7)
    parts = ["a", "b", "c", "x y", "..", "."]
    for round_ in range(60):
        paths = []
        for _ in range(rng.randint(2, 14)):
            depth = rng.randint(0, 4)
            path = "/" + "/".join(rng.choice(parts) for _ in range(depth))
            paths.append(rng.choice([path, path + "/", path + "//", "/./" + path.lstrip("/"), "//" + path.lstrip("/"),
                                     "~/p", "", "rel/x", path.upper()]))
        board = workspace_board(paths)
        found = [(p.text, p.node) for p in B.workspace_overlaps(board)]
        expected = [(B.tr("Workspaces must not overlap: {first} and {second}", first=f, second=s), n)
                    for f, s, n in reference_overlaps(board)]
        assert found == expected, paths


def test_the_overlap_check_does_not_compare_every_pair(monkeypatch):
    import time
    paths = [f"/srv/projects/p{i // 10}/w{i}" for i in range(900)]
    board = workspace_board(paths)
    begin = time.perf_counter()
    assert B.workspace_overlaps(board) == []
    assert time.perf_counter() - begin < 0.5  # (before: ~800 ms for 900 - 400,000 comparisons of paths)
    loose = board.add("workspace", path="/srv/projects/p3")
    board.disconnect(loose.id, board.first("agent").id)
    assert B.workspace_overlaps(board) == []  # (not connected: not in use)
    board.connect(loose.id, board.first("agent").id)
    assert [p.node for p in B.workspace_overlaps(board)] == [loose.id]


def test_a_board_looks_for_its_agent_once_for_all_its_parts(monkeypatch):
    board = workspace_board([f"/srv/w{i}" for i in range(60)])
    mount = board.add("mount", source="/srv/data", dest="/mnt/data", mode="ro")
    board.disconnect(mount.id, board.first("agent").id)  # (not connected)
    asked = []
    first = B.Board.first
    monkeypatch.setattr(B.Board, "first", lambda self, kind: asked.append(kind) or first(self, kind))
    assert len(board.included()) == 61  # the agent and the 60 workspaces
    assert asked.count("agent") == 1, asked
    assert board.connected(board.nodes[1]) and not board.connected(board.nodes[-1])
    assert board.connected(board.nodes[-1], board.nodes[0]) is False
    assert board.connected(board.nodes[1], None) is False  # (an agent given as none: no edge to take part by)
    assert asked.count("agent") == 3  # (a call without it looks it up, as before)
    asked.clear()
    B.missing_workspaces(board)
    assert asked.count("agent") == 1, "missing_workspaces walks the parts once, not once for each workspace"


def test_a_tooltip_set_again_unchanged_sends_the_button_no_event(qapp):
    button = QtWidgets.QPushButton("x")
    widgets.set_enabled(button, True, tooltip="Do it")
    changes = []

    class Count(QtWidgets.QPushButton):
        def event(self, event):
            if event.type() == event.Type.ToolTipChange:
                changes.append(1)
            return super().event(event)
    counted = Count("y")
    widgets.set_enabled(counted, True, tooltip="Do it")
    first = len(changes)
    for _ in range(5):
        widgets.set_enabled(counted, True)
    assert len(changes) == first and counted.toolTip() == "Do it" and counted.isEnabled()
    widgets.set_enabled(counted, False, "Not now")
    assert counted.toolTip() == widgets.safe_tooltip("Not now") and not counted.isEnabled() and len(changes) == first + 1
    widgets.set_enabled(counted, False, "Not now")
    assert len(changes) == first + 1
    widgets.set_enabled(counted, True)
    assert counted.toolTip() == "Do it" and counted.isEnabled()


def test_the_list_of_starts_here_is_read_in_the_process_and_is_the_commands(tmp_path, monkeypatch):
    """The Terminals page read it with a Python start every few seconds for as long as it was shown (70 ms of a core
    and Podman each time): sandbox-ai's own starts module gives the same listing in the process."""
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    # (no real Podman or ssh: stand-ins that list nothing, first on PATH, as test_performance.fake_programs makes them)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for program in ("podman", "ssh"):
        (bin_dir / program).write_text("#!/bin/sh\necho '[]'\nexit 0\n")
        (bin_dir / program).chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ.get('PATH', '')}")
    for index in range(3):
        run = tmp_path / "runtime" / "sandbox-ai" / "runs" / f"run{index}"
        (run / "approvals").mkdir(parents=True)
        (run / "run.json").write_text(json.dumps({
            "run": f"run{index}", "agent": "claude", "backend": "bwrap", "workspace": str(tmp_path), "pid": os.getpid(),
            "session": None, "session_dir": str(tmp_path / "s"), "started": "2026-11-03T10:00:00Z", "proxy": True}))
    sai = backend.SandboxAI()
    started = []
    original = subprocess.Popen.__init__
    monkeypatch.setattr(subprocess.Popen, "__init__", lambda self, args, *a, **k: started.append(args) or
                        original(self, args, *a, **k))
    status, out, err = sai.host_run("local", "list", "--json")
    assert status == 0 and err == "" and not started, started
    listed = json.loads(out)
    assert sorted(e["name"] for e in listed if e.get("kind") == "run") == ["run0", "run1", "run2"] or len(listed) == 3
    assert sai.host_json("local", "list", "--json") == listed
    status, out, err = sai.call("list", "--json")  # the command itself: the same entries
    assert started and status == 0 and json.loads(out) == listed
    # a runner of the tests, a command with input or other words: the command, as before
    started.clear()
    assert sai.host_run("local", "list", "--json", timeout=5)[0] == 0 and not started
    sai.host_run("local", "list")
    assert started
