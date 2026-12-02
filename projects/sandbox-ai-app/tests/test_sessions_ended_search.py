"""The Sessions page (2026-12-01): an "Ended" column to sort the starts that ended by, and a search above the tree
(name, session, run id, project, workspace folders). User: "In the Sessions table there should also be a column for
when it ended, so that one can sort by it when 'Ended' is switched on at the top" and "There should also be a search
function in Sessions by name, session, workspace folder."."""
import os
import time

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QKeySequence  # noqa: E402,F401
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, i18n, widgets  # noqa: E402
from sandbox_ai_app.start_tree import KIND_ROLE  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

from test_ui import env, read_now, window  # noqa: E402,F401 - the page's fixtures

ENDED = 11  # the column: appended after Size (the saved header states and every index before it stay valid)


def ended_start(host, ident, ended, name=None, workspace="", kind="session", **record):
    """A start `sandbox-ai list --all --json` lists as ended (backend.SandboxAI.ended_starts builds it so)."""
    entry = {"name": name or ident, "id": ident, "kind": kind, "state": "stopped", "workspace": workspace,
             "started": "2026-10-01T08:00:00Z", **({"ended": ended} if ended else {}), **record}
    return backend.Instance(kind, f"ended:{host}:{ident}", entry["name"], project=workspace, agent="claude",
                            started=entry["started"], state="stopped", record=entry, host=host, ident=ident,
                            session=entry["name"] if kind == "session" else None)


def running_start(name, workspace="", ident=None, **record):
    return backend.Instance("session", f"session:{ident or name}", name, run=f"run-{name}", session=name,
                            project=workspace, agent="codex", state="running", started="2026-12-01T07:00:00Z",
                            record={"workspace": workspace, **record}, host="local", ident=ident or name)


def setup(window, monkeypatch, local=(), remote=None, ended=None):
    """The page with LOCAL (this machine's starts), REMOTE ({host: [Instance]}) and ENDED ({host: [Instance]})."""
    page = window.sandboxes
    ended = ended or {}
    monkeypatch.setattr(window.sai, "instances", lambda: (list(local), []))
    monkeypatch.setattr(window.sai, "ended_starts", lambda name="local": list(ended.get(name, [])))
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: list(remote or {}))  # (what the page's own reads ask)
    monkeypatch.setattr(window.sai, "host_instances", lambda name, timeout=60: list((remote or {}).get(name, [])))
    page.remote_names = list(remote or {})
    for name, found in (remote or {}).items():
        page.remote[name], page.remote_seen[name] = list(found), time.time()
    page.fill_host_filter()
    read_now(page)
    page.merge_remote()
    return page


def show_ended(page, wait, hosts=("local",)):
    page.show_ended.setChecked(True)
    assert wait(lambda: all(host in page.ended for host in hosts), 15), page.ended


def order(page, host=0):
    """The names of the start rows of the HOST-th host row (0: this machine), top to bottom as the tree shows them."""
    found, number = [], -1
    for item in page.table.every_item():
        if item.data(0, KIND_ROLE) == "host":
            number += 1
        elif item.data(0, KIND_ROLE) == "start" and number == host:
            found.append(item.text(1))
    return found


def visible_names(page):
    return [item.text(1) for item in page.table.every_item()
            if item.data(0, KIND_ROLE) == "start" and not item.isHidden()]


# == the Ended column ===================================================================================================

def test_the_ended_column_is_there_after_size_and_only_with_ended(window, monkeypatch, wait):  # noqa: F811
    page = setup(window, monkeypatch, [running_start("work")],
                 ended={"local": [ended_start("local", "old", "2026-11-30T10:00:00Z")]})
    header = page.table.headerItem()
    assert page.table.columnCount() == ENDED + 1 and header.text(ENDED) == "Ended" and header.text(10) == "Size"
    assert page.table.isColumnHidden(ENDED), "off with Ended unchecked: nothing is ended then"
    show_ended(page, wait)
    assert not page.table.isColumnHidden(ENDED)
    page.show_ended.setChecked(False)
    assert page.table.isColumnHidden(ENDED)


def test_the_ended_column_says_when_it_ended_and_is_empty_for_a_running_start(window, monkeypatch, wait):  # noqa: F811
    setup_ = setup(window, monkeypatch, [running_start("work")],
                   ended={"local": [ended_start("local", "old", "2026-11-30T10:00:00Z")]})
    show_ended(setup_, wait)
    page = setup_
    old = widgets.find_row(page.table, "ended:local:old")
    work = widgets.find_row(page.table, "session:work")
    assert page.table.item(old, ENDED).text() == widgets.local_time("2026-11-30T10:00:00Z")
    assert page.table.item(work, ENDED).text() == ""


def test_a_stopped_session_of_this_machine_has_its_ended_time_too(window, monkeypatch, wait):  # noqa: F811
    """The stopped session of backend.instances has no "ended" in its record; list --all --json has (and the row of
    the second is dropped as the same start): its time is looked up there."""
    stopped = backend.Instance("session", "session:kept", "kept", session="kept", state="stopped", host="local",
                               ident="kept", started="2026-10-01T08:00:00Z", record={"mcp": []})
    page = setup(window, monkeypatch, [stopped],
                 ended={"local": [ended_start("local", "kept", "2026-11-29T12:30:00Z", name="kept")]})
    show_ended(page, wait)
    row = widgets.find_row(page.table, "session:kept")
    assert row >= 0 and widgets.find_row(page.table, "ended:local:kept") < 0
    assert page.table.item(row, ENDED).text() == widgets.local_time("2026-11-29T12:30:00Z")


def sorted_by_ended(page, direction):
    page.table.sortByColumn(ENDED, direction)
    return order(page)


def test_sorting_by_ended_is_chronological_not_by_text(window, monkeypatch, wait):  # noqa: F811
    """In German the text is "01.12.2026 09:00" < "30.11.2026 10:00": the order is by the moment, on every host."""
    i18n.set_language("de")
    try:
        mine = [ended_start("local", "a-mid", "2026-11-30T10:00:00Z"), ended_start("local", "b-new", "2026-12-01T09:00:00Z"),
                ended_start("local", "c-old", "2025-12-31T23:00:00Z")]
        there = [ended_start("ct1", "x-new", "2026-12-01T05:00:00Z"), ended_start("ct1", "y-old", "2026-01-02T05:00:00Z"),
                 ended_start("ct1", "z-mid", "2026-11-30T10:00:01Z")]
        page = setup(window, monkeypatch, [running_start("zz-running")], remote={"ct1": []},
                     ended={"local": mine, "ct1": there})
        show_ended(page, wait, ("local", "ct1"))
        assert i18n.tr("column|Ended") == "Beendet" and i18n.tr("Ended") == "Beendete"
        assert sorted_by_ended(page, Qt.SortOrder.AscendingOrder) == ["zz-running", "c-old", "a-mid", "b-new"]
        assert order(page, 1) == ["y-old", "z-mid", "x-new"]
        assert sorted_by_ended(page, Qt.SortOrder.DescendingOrder) == ["b-new", "a-mid", "c-old", "zz-running"]
        assert order(page, 1) == ["x-new", "z-mid", "y-old"]
    finally:
        i18n.set_language("en")


def test_switching_ended_off_drops_a_sort_by_it(window, monkeypatch, wait):  # noqa: F811
    page = setup(window, monkeypatch, [running_start("work")],
                 ended={"local": [ended_start("local", "old", "2026-11-30T10:00:00Z")]})
    show_ended(page, wait)
    page.table.sortByColumn(ENDED, Qt.SortOrder.DescendingOrder)
    page.show_ended.setChecked(False)
    assert page.table.header().sortIndicatorSection() != ENDED, "sorted by a column nobody sees"


def test_the_started_column_sorts_by_the_moment_too(window, monkeypatch, wait):  # noqa: F811
    i18n.set_language("de")
    try:
        first = running_start("first")
        first.started = "2026-12-01T09:00:00Z"
        second = running_start("second")
        second.started = "2026-11-30T09:00:00Z"
        page = setup(window, monkeypatch, [first, second])
        page.table.sortByColumn(5, Qt.SortOrder.AscendingOrder)
        assert order(page) == ["second", "first"]
    finally:
        i18n.set_language("en")


# == the search ========================================================================================================

def three(window, monkeypatch, wait):
    local = [running_start("alpha", "/home/dash/projects/orchid", ident="id-alpha-1", run_hint="x"),
             running_start("beta", "/srv/data/lily", ident="id-beta-2",
                           workspaces=["/mnt/extra/tulip", "/mnt/more"]),
             running_start("gamma", "/home/dash/projects/rose", ident="id-gamma-3")]
    local[0].project = "orchid-project"
    return setup(window, monkeypatch, local)


@pytest.mark.parametrize("text, shown", [
    ("ALPHA", ["alpha"]),                  # the name, any case
    ("id-beta", ["beta"]),                 # the session's id
    ("run-gamma", ["gamma"]),              # the run id
    ("orchid-project", ["alpha"]),         # the project
    ("/srv/data", ["beta"]),               # the workspace folder
    ("tulip", ["beta"]),                   # a further workspace
    ("projects", ["alpha", "gamma"]),      # the folder of two
    ("nothing like it", []),
    ("", ["alpha", "beta", "gamma"]),
])
def test_the_search_matches_name_session_project_and_workspaces(window, monkeypatch, wait, text, shown):  # noqa: F811
    page = three(window, monkeypatch, wait)
    page.search.setText(text)
    assert visible_names(page) == shown


def test_a_host_without_a_matching_start_is_hidden_too(window, monkeypatch, wait):  # noqa: F811
    other = backend.listed_instance("ct1", {"name": "far", "id": "far", "kind": "session", "state": "running",
                                            "workspace": "/data/remote-lab", "agent": "claude"})
    page = setup(window, monkeypatch, [running_start("alpha", "/home/a")], remote={"ct1": [other]})
    hosts = [i for i in page.table.every_item() if i.data(0, KIND_ROLE) == "host"]
    assert len(hosts) == 2 and not any(h.isHidden() for h in hosts)
    page.search.setText("remote-lab")
    assert [h.isHidden() for h in hosts] == [True, False] and visible_names(page) == ["far"]
    page.search.setText("")
    assert not any(h.isHidden() for h in hosts)


def test_what_belongs_to_a_start_follows_it(window, monkeypatch, wait):  # noqa: F811
    owner = running_start("lead", "/w/lead", pod="pod-lead")
    server = backend.Instance("mcp", "mcp:fetch", "fetch", mcp="fetch", state="running", host="local", project="/w/srv",
                              record={"started_for": "lead"})
    page = setup(window, monkeypatch, [owner, server, running_start("other", "/w/other")])
    everything = [i for i in page.table.every_item() if i.data(0, KIND_ROLE) != "host"]
    assert len(everything) >= 3
    page.search.setText("lead")
    shown = [i.text(1) for i in everything if not i.isHidden() and i.data(0, KIND_ROLE) in ("start", "part")]
    assert "lead" in shown and "other" not in shown
    parts = [i for i in everything if i.data(0, KIND_ROLE) == "part"]
    assert parts and all(not p.isHidden() for p in parts), "the parts below a start that is shown"
    page.search.setText("other")
    assert all(p.isHidden() for p in parts), "...and gone with it"


def test_a_start_below_another_stays_reachable_when_only_it_matches(window, monkeypatch, wait):  # noqa: F811
    owner = running_start("lead", "/w/lead")
    helper = backend.Instance("mcp", "mcp:fetch", "fetch", mcp="fetch", state="running", host="local",
                              project="/w/srv-unique", record={"started_for": "lead"})
    page = setup(window, monkeypatch, [owner, helper])
    page.search.setText("srv-unique")
    shown = visible_names(page)
    assert "fetch" in shown and "lead" in shown, "the row it hangs below is shown, or it could not be reached"
    lead = next(i for i in page.table.start_items() if i.text(1) == "lead")
    assert lead.isExpanded(), "...and opened, so that the match is seen"


def test_the_ended_starts_are_searched_too(window, monkeypatch, wait):  # noqa: F811
    page = setup(window, monkeypatch, [running_start("work", "/w")],
                 ended={"local": [ended_start("local", "old", "2026-11-30T10:00:00Z", workspace="/w/archive")]})
    show_ended(page, wait)
    page.search.setText("archive")
    assert visible_names(page) == ["old"]


def test_the_count_is_said_while_it_filters(window, monkeypatch, wait):  # noqa: F811
    page = three(window, monkeypatch, wait)
    assert page.search_count.text() == "" and page.search_count.isHidden()
    page.search.setText("projects")
    assert page.search_count.text() == "2 of 3" and not page.search_count.isHidden()
    page.search.setText("")
    assert page.search_count.text() == "" and page.search_count.isHidden()


def test_the_filter_survives_the_refresh(window, monkeypatch, wait):  # noqa: F811
    page = three(window, monkeypatch, wait)
    page.search.setText("lily")
    assert visible_names(page) == ["beta"]
    read_now(page)                                    # the same rows: set in place
    assert visible_names(page) == ["beta"]
    fresh = [running_start("alpha", "/home/dash/projects/orchid", ident="id-alpha-1"),
             running_start("beta", "/srv/data/lily", ident="id-beta-2"),
             running_start("delta", "/srv/data/lily-pond", ident="id-delta-4"),   # a new start: the rows are built again
             running_start("gamma", "/x", ident="id-gamma-3")]
    monkeypatch.setattr(window.sai, "instances", lambda: (fresh, []))
    read_now(page)
    assert visible_names(page) == ["beta", "delta"]
    assert page.search_count.text() == "2 of 4"


def test_escape_empties_the_search(window, monkeypatch, wait):  # noqa: F811
    page = three(window, monkeypatch, wait)
    window.show()
    page.search.setText("lily")
    page.search.setFocus()
    QTest.keyClick(page.search, Qt.Key.Key_Escape)
    assert page.search.text() == "" and visible_names(page) == ["alpha", "beta", "gamma"]


def test_ctrl_f_goes_to_the_search(window, monkeypatch, wait):  # noqa: F811
    page = three(window, monkeypatch, wait)
    window.show()
    page.search.setText("lily")
    page.focus_search()
    assert page.search_shortcut.key().toString() == "Ctrl+F", "the Files page's key"
    assert "Ctrl+F" in page.search.toolTip()


def test_a_selected_row_that_is_hidden_is_no_longer_selected(window, monkeypatch, wait):  # noqa: F811
    page = three(window, monkeypatch, wait)
    page.table.selectRow(widgets.find_row(page.table, "session:id-beta-2"))
    assert page.current() is not None and page.current().name == "beta"
    page.search.setText("alpha")
    assert page.current() is None, "the buttons do not act on a row nobody sees"
    assert page.table.selectedItems() == []
    assert not page.stop_button.isEnabled()
    page.search.setText("")
    assert page.current() is None, "(it is not selected again by itself)"


def test_a_selected_row_that_still_matches_stays_selected(window, monkeypatch, wait):  # noqa: F811
    page = three(window, monkeypatch, wait)
    page.table.selectRow(widgets.find_row(page.table, "session:id-beta-2"))
    page.search.setText("lily")
    assert page.current() is not None and page.current().name == "beta"
    read_now(page)
    assert page.current() is not None and page.current().name == "beta"


def test_a_row_chosen_from_elsewhere_is_shown_even_when_the_search_hides_it(window, monkeypatch, wait):  # noqa: F811
    """Show in Sessions (another page, the tray) selects a start: a search that hides it is emptied, not obeyed."""
    page = three(window, monkeypatch, wait)
    page.search.setText("alpha")
    page.table.selectRow(widgets.find_row(page.table, "session:id-gamma-3"))
    assert page.search.text() == "" and page.current() is not None and page.current().name == "gamma"
    assert "gamma" in visible_names(page)


def test_the_search_leaves_the_right_click_menu_alone(window, monkeypatch, wait):  # noqa: F811
    page = three(window, monkeypatch, wait)
    page.search.setText("alpha")
    page.table.selectRow(widgets.find_row(page.table, "session:id-alpha-1"))
    assert page.current().name == "alpha"
    assert page.table.contextMenuPolicy() == Qt.ContextMenuPolicy.CustomContextMenu


def test_the_search_is_named_and_has_a_tooltip(window, monkeypatch, wait):  # noqa: F811
    page = three(window, monkeypatch, wait)
    assert page.search.accessibleName() and page.search.placeholderText().endswith("…")
    assert "Escape" in page.search.toolTip()
    assert page.search.isClearButtonEnabled()
