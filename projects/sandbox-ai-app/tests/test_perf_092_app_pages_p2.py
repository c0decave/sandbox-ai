"""Performance round 0.2.92 (brief perf-092, area app pages, round p2): the Sessions page's tree when the rows change
- a host's answer with a new start there, a start of this machine that came, a selection of hundreds of rows kept
over a rebuild - counted (rows made, walks over the tree), never a time.

Measured (1500 starts here, 4 hosts with 50 each, 5105 rows): a host's answer with a new start there built every row
of every host again; now only that host's rows (see docs/reviews/092/perf-app-pages-p2.md for the numbers)."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402

from sandbox_ai_app import backend, start_tree  # noqa: E402

from test_projects import env  # noqa: E402,F401 - the isolated XDG folders
from test_perf_092_app_pages_p1 import page, snapshot, starts  # noqa: E402,F401 - the page and its 1500 starts

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

HOSTS = ("nas", "ct1", "ct2")


def remote(host, count, state="running"):
    return [backend.Instance("session", f"{host}:session:r{k}", f"r{k}", run=f"claude-r{k}", session=f"r{k}",
                             state=state, agent="claude", project=f"/p/{k % 3}", started="2026-12-30T10:00:00Z",
                             host=host, record={"mcp_servers": ["fs"], "pod": f"pod{k}"}) for k in range(count)]


def answer(page, host, found):
    page.remote_flight[host] = 1
    page.host_read(host, found, None, 1)


def fleet(page, tmp_path, local=60, each=8):
    found = starts(tmp_path, local)
    page.remote_names = list(HOSTS)
    page.read_host = lambda *a, **k: None  # (no SSH: the answers come from the test)
    page.apply((list(found), []), None)
    for host in HOSTS:
        answer(page, host, remote(host, each))
    return found


def folds(tree):
    return [(item.data(0, start_tree.ID_ROLE), item.isExpanded()) for item in tree.every_item()]


def built_anew(page):
    """What the tree shows when it is built from nothing for the same look: rows, cells, folds."""
    page.table.clear()
    page.show_instances()
    return snapshot(page.table), folds(page.table)


@pytest.fixture
def made(monkeypatch):
    """The rows made (new_item) and the walks over every row (every_item), counted."""
    counts = {"rows": 0, "walks": 0}
    new_item, every_item = start_tree.StartTree.new_item, start_tree.StartTree.every_item

    def counted_new(self, *args, **kwargs):
        counts["rows"] += 1
        return new_item(self, *args, **kwargs)

    def counted_walk(self):
        counts["walks"] += 1
        return every_item(self)
    monkeypatch.setattr(start_tree.StartTree, "new_item", counted_new)
    monkeypatch.setattr(start_tree.StartTree, "every_item", counted_walk)
    return counts


def test_a_host_with_a_new_start_builds_its_own_rows_alone_and_the_tree_is_what_a_whole_build_shows(page, tmp_path,
                                                                                                        made):
    fleet(page, tmp_path)
    tree = page.table
    local_items = [item for item in tree.every_item() if start_tree.id_host(item.data(0, start_tree.ID_ROLE)) == "local"]
    other = tree.items_by_id[start_tree.row_id("ct1")]
    made["rows"] = 0
    answer(page, "nas", remote("nas", 9))
    nas = [ident for ident in tree.plan if start_tree.id_host(ident) == "nas"]
    assert made["rows"] == len(nas)  # (9 starts, each with its MCP server and pod, and the host's row)
    assert all(tree.items_by_id[item.data(0, start_tree.ID_ROLE)] is item for item in local_items)
    assert tree.items_by_id[start_tree.row_id("ct1")] is other
    shown = snapshot(tree), folds(tree)
    assert built_anew(page) == shown
    # a start of this machine that came: this machine's rows built again, the hosts' kept
    other = tree.items_by_id[start_tree.row_id("ct1")]
    made["rows"] = 0
    found = starts(tmp_path, 61)
    page.apply((list(found), []), None)
    assert 0 < made["rows"] < len(tree.plan)
    assert tree.items_by_id[start_tree.row_id("ct1")] is other
    shown = snapshot(tree), folds(tree)
    assert built_anew(page) == shown


def test_the_folds_selection_and_current_row_are_as_after_a_whole_build(page, tmp_path):
    fleet(page, tmp_path)
    tree = page.table
    local = tree.items_by_id[start_tree.row_id("local")]
    tree.blockSignals(True)
    local.setExpanded(False)  # (closed with its signals blocked: the page did not keep it - a whole build opens it)
    tree.blockSignals(False)
    chosen = tree.items_by_id[start_tree.row_id("ct2", "ct2:session:r3")]
    tree.clearSelection()
    chosen.setSelected(True)
    tree.items_by_id[start_tree.row_id("nas", "nas:session:r1")].setSelected(True)
    answer(page, "nas", remote("nas", 10))
    assert tree.items_by_id[start_tree.row_id("local")].isExpanded()
    selected = sorted(item.data(0, start_tree.ID_ROLE) for item in tree.selectedItems())
    assert selected == sorted([start_tree.row_id("ct2", "ct2:session:r3"), start_tree.row_id("nas", "nas:session:r1")])
    assert tree.currentItem() is not None and tree.currentItem().isSelected()
    # nothing selected: no row is current, as after a whole build
    tree.clearSelection()
    tree.setCurrentItem(tree.items_by_id[start_tree.row_id("ct1", "ct1:session:r2")], 0,
                        start_tree.QItemSelectionModel.SelectionFlag.NoUpdate)
    answer(page, "nas", remote("nas", 11))
    assert tree.currentItem() is None and tree.selectedItems() == []


def test_a_column_the_human_sorts_by_still_builds_the_whole_tree(page, tmp_path, made):
    fleet(page, tmp_path)
    tree = page.table
    tree.sortByColumn(1, Qt.SortOrder.DescendingOrder)
    made["rows"] = 0
    answer(page, "nas", remote("nas", 9))
    assert made["rows"] == len(tree.plan)
    order = snapshot(tree)
    page.table.clear()
    page.show_instances()
    assert snapshot(tree) == order


def test_a_host_gone_or_come_and_another_theme_build_the_whole_tree(page, tmp_path, made):
    fleet(page, tmp_path)
    tree = page.table
    made["rows"] = 0
    page.forget_host("ct2")
    assert made["rows"] == len(tree.plan)
    assert start_tree.row_id("ct2") not in tree.plan
    shown = snapshot(tree), folds(tree)
    assert built_anew(page) == shown


def test_300_selected_rows_are_selected_again_after_a_rebuild_without_a_walk_each(page, tmp_path, made):
    fleet(page, tmp_path, local=300)
    tree = page.table
    tree.clearSelection()
    for item in tree.start_items()[:300]:
        item.setSelected(True)
    before = sorted(item.data(0, start_tree.ID_ROLE) for item in tree.selectedItems())
    made["walks"] = 0
    found = starts(tmp_path, 301)  # (this machine's rows built again: every selected row found again)
    page.apply((list(found), []), None)
    assert made["walks"] <= 4, made  # (the page's own: the selected starts, the search; never one per row)
    assert sorted(item.data(0, start_tree.ID_ROLE) for item in tree.selectedItems()) == before


def test_find_item_finds_what_a_walk_finds(page, tmp_path):
    fleet(page, tmp_path, local=12)
    tree = page.table
    for item in tree.every_item():
        ident = item.data(0, start_tree.ID_ROLE)
        assert tree.find_item(ident) is item
    assert tree.find_item("no such row") is None
    tree.clear()
    assert tree.find_item(start_tree.row_id("local")) is None


def test_tops_splits_a_plan_by_its_top_rows():
    tops = start_tree._tops
    assert tops([(None, "a", "host", None), ("a", "a1", "start", 1), ("a1", "a2", "part", 1),
                 (None, "b", "host", None), ("b", "b1", "start", 2)]) == [("a", 0, 3), ("b", 3, 5)]
    assert tops([]) == []
    assert tops([(None, "a", "host", None), (None, "b", "host", None), ("a", "a1", "start", 1)]) is None  # (apart)
    assert tops([(None, "a", "host", None), ("a", "a", "start", 1)]) is None  # (an id twice)
    assert tops([(None, "a", "host", None), ("x", "y", "start", 1)]) == [("a", 0, 1), ("y", 1, 2)]  # (no parent)


# -- the rows selected: from the selection, in the order shown, not by a walk over every row --


def walked_selection(tree):
    return [item for item in tree.every_item() if item.isSelected()]


def test_the_rows_selected_are_those_a_walk_finds_in_its_order(page, tmp_path):
    fleet(page, tmp_path, local=40)
    tree = page.table
    items = tree.every_item()
    tree.clearSelection()
    for number in (37, 3, 4, 5, 90, 12, 60, 61, 1, len(items) - 1):  # (ranges, single rows, a host's, a part's)
        items[number].setSelected(True)
    assert tree.selected_in_order() == walked_selection(tree)
    items[4].setHidden(True)  # (hidden, or in a folded group: a walk lists it too)
    items[0].setExpanded(False)
    assert tree.selected_in_order() == walked_selection(tree)
    tree.sortByColumn(1, Qt.SortOrder.DescendingOrder)  # (the order shown after a sort by a column)
    assert tree.selected_in_order() == walked_selection(tree)
    tree.clearSelection()
    assert tree.selected_in_order() == []


def test_each_ended_command_of_300_selected_rows_walks_no_tree(page, tmp_path, made):
    from sandbox_ai_app import row_work
    fleet(page, tmp_path, local=300)
    tree = page.table
    tree.clearSelection()
    for item in tree.start_items()[:300]:
        item.setSelected(True)
    chosen = page.selected_starts()
    assert len(chosen) == 300 and chosen == [page.rows[item.data(0, start_tree.KEY_ROLE)]
                                              for item in walked_selection(tree)
                                              if item.data(0, start_tree.KIND_ROLE) == "start"]
    row_work.mark(page, chosen, "stop")
    made["walks"] = 0
    for instance in chosen[:50]:  # (row_work.each: each row freed once its own command ended)
        row_work.unmark(page, [instance])
    assert made["walks"] == 0, made
    assert page.stop_button.isEnabled()  # (the 250 still held are left out, the 50 freed can stop again)


# -- the Activity page: what the filter searches in, made once the filter asks --


def reference_search(record):
    """Entry.search as it was made for each event at its read (before 0.2.92 p2)."""
    import json
    from sandbox_ai_app import activity_page as AP
    kind = str(record.get("kind") or "")
    summary = AP.printable(record.get("summary") or "")
    words = AP.printable(AP.BR.event_summary(record)) if kind == "bridge" else \
        AP.printable(AP.session_summary(record)) if kind == "session" else summary
    details = json.dumps(record.get("details"), ensure_ascii=False)[:4000]
    return " ".join([summary, *([words] if words != summary else []), AP.agent_text(record), kind,
                     details]).lower()


def test_the_activity_filter_finds_what_it_found_and_its_words_are_made_once_asked(qapp, env):  # noqa: F811
    import json
    from sandbox_ai_app import activity_page as AP
    records = [{"kind": kind, "summary": f"Event {k} on /Work/Ä{k}", "time": "2026-12-31T10:00:00Z", "id": f"{k:016x}",
                "agent": "claude", "details": {"input": "X" * (k * 50), "status": "ok", "nested": {"k": k}}}
               for k, kind in enumerate(["tool", "command", "file", "network", "prompt", "reply"] * 40)]
    records += [{"kind": "session", "summary": "started", "time": "2026-12-31T10:00:00Z", "run": "claude-a",
                 "details": {"event": "start", "agent": "codex"}},
                {"kind": "bridge", "summary": "bridge made", "details": {"event": "made", "a": "s1", "b": "s2"}},
                {"kind": "odd", "summary": None, "details": None}, {"kind": "tool", "details": "x" * 9000}]
    page = AP.ActivityPage(backend.SandboxAI())
    try:
        page.poll.stop()
        page.add_lines([json.dumps(record).encode() for record in records])
        entries = page.model.entries
        assert len(entries) == len(records)
        assert all(entry.found is None for entry in entries)  # (none made while nobody filters)
        assert [entry.search for entry in entries] == [reference_search(record) for record in records]
        for text in ("event 1", "xxxx", "codex", "ä1", "status", "nothing like it"):
            page.filter.setText(text)
            wanted = sum(1 for record in records if text.strip().lower() in reference_search(record))
            assert page.proxy.rowCount() == wanted, text
        page.filter.setText("")
        assert page.proxy.rowCount() == len(records)
    finally:
        page.stop()
        page.deleteLater()
