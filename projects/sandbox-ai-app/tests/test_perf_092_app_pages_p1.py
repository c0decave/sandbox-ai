"""Performance round 0.2.92 (brief perf-092, area app pages, round p1): the Sessions page's look at 1500 starts (every
sandboxes_interval, 3 s) - what it reads and sets again for rows that did not change, counted, never a time.

Measured (1500 starts, the whole window): a look that changes a third of the rows' memory share 165 -> 98 ms of the GUI
thread, one that changes nothing 146 -> 84 ms; 1650 -> 500 (or 0) memory.json opens a look; 300 rows held by a Stop of
the selection 885 -> 16 ms (every row was found by a walk over the whole tree)."""
import json
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402

from sandbox_ai_app import backend, i18n, l10n, row_work, start_tree, widgets  # noqa: E402
from sandbox_ai_app.files import printable  # noqa: E402

from test_projects import env  # noqa: E402,F401 - the isolated XDG folders

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def write_share(folder, used, limit=1000):
    """memory.json as the launcher's watch writes it: a new file put in place (os.replace)."""
    temporary = folder / ".memory.json.tmp"
    temporary.write_text(json.dumps({"used_bytes": used, "limit_bytes": limit}))
    os.replace(temporary, folder / "memory.json")


def starts(tmp_path, count):
    found = []
    for k in range(count):
        folder = tmp_path / "sessions" / f"s{k}"
        folder.mkdir(parents=True, exist_ok=True)
        write_share(folder, 100 + k)
        kind = "session" if k % 3 else "run"
        found.append(backend.Instance(kind, f"{kind}:s{k}", f"s{k}", run=f"claude-s{k}", session=f"s{k}",
                                      state="running" if k % 5 else "paused", agent="claude", project=f"/p/{k % 4}",
                                      started="2026-12-30T10:00:00Z", host="local",
                                      record={"session_dir": str(folder), "mcp_servers": ["fs"], "pod": f"pod{k}"}))
    return found


@pytest.fixture
def page(qapp, env):  # noqa: F811
    from sandbox_ai_app import ui
    made = ui.SandboxesPage(backend.SandboxAI(), lambda *a, **k: None)
    made.timer.stop()
    made.remote_timer.stop()
    yield made
    made.close()
    made.deleteLater()


def snapshot(tree):
    """Every row's every cell as the tree shows it: text, sort value, tooltip, colour, bold."""
    roles = (Qt.ItemDataRole.DisplayRole, widgets.SORT_ROLE, Qt.ItemDataRole.ToolTipRole)
    found = []
    for item in tree.every_item():
        row = [item.data(0, start_tree.ID_ROLE), item.childIndicatorPolicy()]
        for column in range(tree.columnCount()):
            brush = item.data(column, Qt.ItemDataRole.ForegroundRole)
            row.append((*(item.data(column, role) for role in roles), brush.color().name() if brush else None,
                        item.font(column).bold()))
        found.append(row)
    return found


# -- memory.json: read again only when the watch wrote it anew --


def reference_share(instance):
    """memory_share as it was before (each call opened and parsed the file)."""
    record = getattr(instance, "record", None) or {}
    directory = record.get("session_dir") if isinstance(record, dict) else None
    if getattr(instance, "host", "local") != "local" or not isinstance(directory, str):
        return None
    try:
        with open(os.path.join(directory, "memory.json"), "rb") as stream:
            data = json.loads(stream.read(4096))
        used, limit = int(data["used_bytes"]), int(data["limit_bytes"])
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    if used < 0 or limit <= 0:
        return None
    return round(100 * used / limit, 1), used, limit


def test_the_memory_share_says_what_it_said_before_and_reads_a_file_once_per_writing(tmp_path, monkeypatch):
    reads = []
    real = backend._memory_share_read
    monkeypatch.setattr(backend, "_memory_share_read", lambda path: reads.append(path) or real(path))
    folder = tmp_path / "session"
    folder.mkdir()
    instance = backend.Instance("run", "r", "r", record={"session_dir": str(folder)}, state="running")
    for data in ({"used_bytes": 7 << 30, "limit_bytes": 8 << 30}, "not json", {"used_bytes": 1, "limit_bytes": 0},
                 {"used_bytes": "7g", "limit_bytes": 8}, ["x"], {"used_bytes": 3, "limit_bytes": 4}):
        temporary = folder / ".m"
        temporary.write_text(data if isinstance(data, str) else json.dumps(data))
        os.replace(temporary, folder / "memory.json")
        reads.clear()
        for _ in range(5):  # (the looks until the watch writes it again)
            assert backend.memory_share(instance) == reference_share(instance), data
        assert len(reads) == 1, (data, reads)
    (folder / "memory.json").unlink()
    assert backend.memory_share(instance) is None and reference_share(instance) is None
    write_share(folder, 1, 2)
    assert backend.memory_share(instance) == (50.0, 1, 2)
    assert backend.memory_share(backend.Instance("run", "r", "r", host="ct1", record={"session_dir": str(folder)})) \
        is None
    assert backend.memory_share(backend.Instance("run", "r", "r", record={"session_dir": "/a\0b"})) is None


def test_the_memory_shares_kept_are_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "_memory_shares", {})
    monkeypatch.setattr(backend, "MEMORY_SHARES_KEPT", 8)
    for k in range(30):
        folder = tmp_path / f"s{k}"
        folder.mkdir()
        write_share(folder, k + 1, 100)
        instance = backend.Instance("run", "r", "r", record={"session_dir": str(folder)}, state="running")
        assert backend.memory_share(instance) == (float(k + 1), k + 1, 100)
    assert len(backend._memory_shares) <= 8


# -- the Sessions page: a look that finds the same reads and sets nothing again --


def test_a_look_at_1500_unchanged_starts_opens_no_memory_file_and_sets_no_cell(page, tmp_path, monkeypatch):
    found = starts(tmp_path, 1500)
    page.apply((list(found), []), None)
    before = snapshot(page.table)
    reads, cells = [], []
    real = backend._memory_share_read
    monkeypatch.setattr(backend, "_memory_share_read", lambda path: reads.append(path) or real(path))
    plain = start_tree.StartTree.set_cells

    def counted(self, *args, **kwargs):
        cells.append(kwargs.get("columns"))
        return plain(self, *args, **kwargs)
    monkeypatch.setattr(start_tree.StartTree, "set_cells", counted)
    page.apply((list(found), []), None)
    assert reads == [] and cells == []
    assert snapshot(page.table) == before


def test_a_look_that_finds_new_memory_shares_sets_those_cells_alone_as_a_new_tree_would(page, tmp_path, monkeypatch):
    found = starts(tmp_path, 60)
    page.apply((list(found), []), None)
    items = page.table.every_item()
    changed = [k for k in range(0, 60, 3)]
    for k in changed:
        write_share(tmp_path / "sessions" / f"s{k}", 200 + k)  # (20 %: the same colour)
    reads, cells = [], []
    real = backend._memory_share_read
    monkeypatch.setattr(backend, "_memory_share_read", lambda path: reads.append(path) or real(path))
    plain = start_tree.StartTree.set_cells

    def counted(self, *args, **kwargs):
        cells.append(kwargs.get("columns"))
        return plain(self, *args, **kwargs)
    monkeypatch.setattr(start_tree.StartTree, "set_cells", counted)
    page.apply((list(found), []), None)
    assert len(reads) == len(changed)
    memory = 9  # the Memory column
    assert len(cells) == len(changed) and all(columns == {memory} for columns in cells), cells
    assert page.table.every_item() == items  # (in place)
    shown = snapshot(page.table)
    page.table.clear()  # a tree built anew for the same look shows the same
    page.show_instances()
    assert snapshot(page.table) == shown
    texts = {item.text(1): item.text(memory) for item in page.table.start_items()}
    assert texts["s3"] == "20 %" and texts["s1"] == "10 %"


def test_a_changed_colour_or_tooltip_still_sets_its_whole_row(page, tmp_path):
    found = starts(tmp_path, 6)
    page.apply((list(found), []), None)
    write_share(tmp_path / "sessions" / "s1", 990)  # 99 %: the row turns red, its tooltip stays
    found[2].state = "paused"  # its state, colour and every column's foreground
    page.apply((list(found), []), None)
    shown = snapshot(page.table)
    page.table.clear()
    page.show_instances()
    assert snapshot(page.table) == shown
    rows = {item.text(1): item for item in page.table.start_items()}
    assert rows["s1"].text(9) == "99 %"
    assert "paused" in rows["s2"].text(6).lower()


# -- a command on many rows: each row found by the tree's index, not by a walk over every row --


def test_holding_300_rows_walks_no_tree_and_the_next_look_sees_what_they_show(page, tmp_path, monkeypatch):
    found = starts(tmp_path, 300)
    page.apply((list(found), []), None)
    walks = []
    plain = start_tree.StartTree.every_item
    monkeypatch.setattr(start_tree.StartTree, "every_item", lambda self: walks.append(1) or plain(self))
    row_work.mark(page, found, "stop")
    assert walks == []
    rows = {item.text(1): item for item in page.table.start_items()}
    walks.clear()
    assert rows["s7"].text(6).startswith("stopping")
    ident = start_tree.row_id("local", found[7].key)
    assert page.table.plan[ident]["cells"][6] == rows["s7"].text(6)  # (the tree's record of what it shows says it too)
    row_work.unmark(page, found)
    assert walks == [] and not rows["s7"].text(6).startswith("stopping")
    found[7].state = "paused"
    page.apply((list(found), []), None)
    assert "paused" in rows["s7"].text(6).lower()
    shown = snapshot(page.table)
    page.table.clear()
    page.show_instances()
    assert snapshot(page.table) == shown


# -- local_time: the same words, worked out once per text, language and time zone --


def reference_local_time(text, seconds=False):
    moment = backend.parse_time(text)
    if moment is None:
        return printable(str(text or "")[:widgets.LOCAL_TIME_LIMIT])[:widgets.LOCAL_TIME_LIMIT]
    return l10n.date_time(moment, seconds=seconds)


def test_local_time_says_what_it_said_before_in_each_language_and_time_zone(monkeypatch):
    texts = ["2026-12-30T10:00:00Z", "2026-06-30T23:59:59Z", "", None, 5, "not a time\x1b[31m", "x" * 200,
             "1970-01-01T00:00:00Z"]
    try:
        for zone in ("UTC", "Asia/Kolkata", "America/New_York"):
            monkeypatch.setenv("TZ", zone)
            time.tzset()
            for language in ("en", "de"):
                monkeypatch.setattr(i18n, "_language", language)
                for text in texts:
                    for seconds in (False, True):
                        assert widgets.local_time(text, seconds) == reference_local_time(text, seconds), \
                            (zone, language, text, seconds)
                        assert widgets.local_time(text, seconds) == reference_local_time(text, seconds)
    finally:
        monkeypatch.undo()
        time.tzset()


def test_local_times_kept_are_bounded(monkeypatch):
    monkeypatch.setattr(widgets, "_local_times", {})
    monkeypatch.setattr(widgets, "LOCAL_TIMES_KEPT", 16)
    for k in range(100):
        widgets.local_time(f"2026-12-{1 + k % 28:02d}T10:{k % 60:02d}:00Z")
    assert len(widgets._local_times) <= 16


# -- the session folder: the same folder, its path and check worked out once --


def test_the_session_folder_is_kept_while_its_root_stays_and_follows_a_new_root(tmp_path, monkeypatch):
    sai = backend.SandboxAI()

    def session(ident, host="local", record=None):
        return backend.Instance("session", f"session:{ident}", ident, session=ident, ident=ident, host=host,
                                state="stopped", record=record or {})
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "one"))
    assert sai.session_folder(session("s-1")) == str(tmp_path / "one" / "sandbox-ai" / "sessions" / "s-1")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "two"))
    assert sai.session_folder(session("s-1")) == str(tmp_path / "two" / "sandbox-ai" / "sessions" / "s-1")
    assert sai.session_folder(session("bad name/..", record={"directory": "/kept/s"})) == "/kept/s"
    for bad in ("/a\nb", "/a\x85b", "/a\u2028b", "relative", "/" + "a" * 2000 + "\n"):
        assert sai.session_folder(session("s-1", host="lab", record={"directory": bad})) is None, bad
    assert sai.session_folder(session("s-1", host="lab", record={"directory": "/" + "a" * 2000})) == "/" + "a" * 2000
    monkeypatch.setattr(backend, "_session_dirs", {})
    monkeypatch.setattr(backend, "FOLDERS_KEPT", 8)
    for k in range(40):
        sai.session_folder(session(f"s-{k}"))
    assert len(backend._session_dirs) <= 8
