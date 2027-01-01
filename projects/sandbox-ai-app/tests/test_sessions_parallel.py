"""The Sessions page acts on several starts side by side (0.2.92, the user 2026-12-31: "why can't one start, stop and
restart several sessions in parallel - why always wait?"): a command holds only the row(s) it acts on - their buttons
greyed with what runs, their State cell saying so ("stopping…") - while every other row's buttons stay usable;
several selected run their commands at once (at most widgets.PARALLEL), each reported; Stop is an icon in the session
row, beside Restart."""
import os
import threading
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QItemSelectionModel  # noqa: E402
from sandbox_ai_app import backend, button_icons, row_work, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
STATE = 6  # the State column


def three_sessions(window, monkeypatch):
    """This machine: the sessions a, b and c, all running; ct1: the session web, running."""
    from conftest import read_now
    found = [backend.Instance("session", f"session:{name}", name, session=name, state="running", run=f"claude-{name}")
             for name in ("a", "b", "c")]
    web = backend.Instance("session", backend.remote_key("ct1", "web"), "web", state="running", host="ct1",
                           record={"attachable": True})
    monkeypatch.setattr(window.sai, "instances", lambda: (found, []))
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1"])
    monkeypatch.setattr(window.sai, "host_instances", lambda name, timeout=60: [web])
    monkeypatch.setattr(window.sai, "keep_list", lambda *a, **k: None, raising=False)
    page = window.sandboxes
    read_now(page)
    page.refresh_remote()
    return page


def items_of(page):
    from sandbox_ai_app import start_tree
    return {item.data(0, start_tree.KEY_ROLE): item for item in page.table.start_items()}


def select(page, *keys):
    flags = QItemSelectionModel.SelectionFlag
    found = items_of(page)
    page.table.clearSelection()
    for key in keys:
        page.table.selectionModel().select(page.table.indexFromItem(found[key]), flags.Select | flags.Rows)


class Held:
    """A fake sandbox-ai stop that waits until released, counting how many wait at once."""

    def __init__(self):
        self.release, self.lock, self.inside, self.most, self.calls = threading.Event(), threading.Lock(), 0, 0, []

    def __call__(self, *args, **kw):
        if "stop" not in args and "pause" not in args:  # (the page's reads meanwhile: answered at once)
            return 0, "", ""
        with self.lock:
            self.calls.append(args)
            self.inside += 1
            self.most = max(self.most, self.inside)
        try:
            self.release.wait(20)
            return 0, "", ""
        finally:
            with self.lock:
                self.inside -= 1


def test_run_parallel_runs_side_by_side_bounded_and_reports_in_order(qapp, wait):
    held = Held()
    got = []
    def work(item):
        if item == "bad":
            raise RuntimeError("broke")
        return held("stop", item)
    widgets.run_parallel(work, ["a", "bad", "b", "c", "d", "e"], done=got.append, limit=4)
    assert wait(lambda: held.inside == 4), "four at once"
    time.sleep(0.2)
    assert held.inside == 4 and held.most == 4, "never more than the limit"
    held.release.set()
    assert wait(lambda: got)
    assert [item for item, _result, _error in got[0]] == ["a", "bad", "b", "c", "d", "e"], "in the order given"
    assert [item for item, _ in widgets.failed(got[0])] == ["bad"]
    done = []
    widgets.run_parallel(lambda item: item, [], done=done.append)
    assert wait(lambda: done == [[]])


def test_two_sessions_stop_at_once_and_only_the_first_rows_buttons_wait(window, monkeypatch, wait):
    page = three_sessions(window, monkeypatch)
    assert wait(lambda: len(items_of(page)) == 4 and page.remote_reading is None, 15)
    held = Held()
    monkeypatch.setattr(page.sai, "call", held)
    monkeypatch.setattr(page.sai, "host_run", lambda host, *args, **kw: held(host, *args))
    select(page, "session:a")
    page.stop()
    assert wait(lambda: held.inside == 1, 15)
    # the row it acts on: held, and its State says what runs
    assert row_work.doing(page, page.current()) is not None
    assert not page.stop_button.isEnabled() and "stopping" in page.stop_button.toolTip()
    assert not page.restart_button.isEnabled() and not page.session_buttons["pause"].isEnabled()
    assert "stopping" in items_of(page)["session:a"].text(STATE)
    assert widgets.working(page), "closing the window still asks"
    # another row: its buttons are not greyed while the first stop runs
    select(page, "session:b")
    assert page.stop_button.isEnabled(), page.stop_button.toolTip()
    # (and Restart of a session of this machine at all: it was always greyed, "Select a row first.")
    assert page.session_buttons["pause"].isEnabled() and page.restart_button.isEnabled(), page.restart_button.toolTip()
    assert page.rename_button.isEnabled(), "Rename waits for its own row only"
    page.stop()
    assert wait(lambda: held.inside == 2, 15), "the second stop runs while the first does"
    # a start of another host too: its own command, beside the two
    select(page, backend.remote_key("ct1", "web"))
    assert page.stop_button.isEnabled(), page.stop_button.toolTip()
    page.stop()
    assert wait(lambda: held.inside == 3, 15)
    assert page.cut_button.isEnabled(), "the kill switch is never held"
    held.release.set()
    assert wait(lambda: not widgets.busy(page), 20)
    stops = sorted(call for call in held.calls if "stop" in call)
    assert stops == [("ct1", "stop", "web"), ("session", "stop", "a"), ("session", "stop", "b")], held.calls
    assert row_work.doing(page, page.current()) is None and "stopping" not in items_of(page)["session:a"].text(STATE)


def test_bulk_stop_of_three_runs_concurrently(window, monkeypatch, wait):
    page = three_sessions(window, monkeypatch)
    assert wait(lambda: len(items_of(page)) == 4 and page.remote_reading is None, 15)
    held = Held()
    monkeypatch.setattr(page.sai, "call", held)
    widgets.SHOWN.clear()
    select(page, "session:a", "session:b", "session:c")
    page.stop()
    assert wait(lambda: held.inside == 3, 15), f"all three at once ({held.inside} waiting)"
    for key in ("session:a", "session:b", "session:c"):
        assert "stopping" in items_of(page)[key].text(STATE)
    # the row of another host is free meanwhile
    select(page, backend.remote_key("ct1", "web"))
    assert page.stop_button.isEnabled() and page.session_buttons["pause"].isEnabled()
    # the held rows are left out of another several-rows action, with why
    select(page, "session:a", "session:b")
    assert not page.stop_button.isEnabled() and "stopping" in page.stop_button.toolTip()
    held.release.set()
    assert wait(lambda: not widgets.busy(page), 20)
    assert sorted(held.calls) == [("session", "stop", "a"), ("session", "stop", "b"), ("session", "stop", "c")]


def test_bulk_reports_each_failure_in_the_order_of_the_rows(window, monkeypatch, wait):
    page = three_sessions(window, monkeypatch)
    assert wait(lambda: len(items_of(page)) == 4 and page.remote_reading is None, 15)
    monkeypatch.setattr(page.sai, "call", lambda *args, **kw: (1, "", f"{args[-1]} refused") if args[-1] != "b"
                        else (0, "", ""))
    widgets.SHOWN.clear()
    select(page, "session:a", "session:b", "session:c")
    page.session("pause")
    assert wait(lambda: not widgets.busy(page) and any(t == "Pause" for t, _, _ in widgets.SHOWN), 20)
    title, text, _ = widgets.SHOWN[-1]
    assert text.startswith("2 of 3 failed:") and text.index("- a: a refused") < text.index("- c: c refused"), text


def test_stop_is_an_icon_in_the_session_row_beside_restart(window, monkeypatch, wait):
    assert "stop" in button_icons.SVGS
    page = three_sessions(window, monkeypatch)
    assert isinstance(page.stop_button, button_icons.IconButton)
    assert page.stop_button.accessibleName() == "Stop"
    row = page.session_row
    assert row.isAncestorOf(page.stop_button) and row.isAncestorOf(page.restart_button)
    flow = page.stop_button.parentWidget().layout()
    order = [flow.itemAt(i).widget() for i in range(flow.count())]
    assert order.index(page.stop_button) == order.index(page.restart_button) + 1
    select(page, "session:a")
    assert "End the selected sandbox" in page.stop_button.toolTip()
    # the right click of a row: Stop, Resume and Restart too
    entries = page.table_menu_entries()
    assert page.stop_button in entries and page.restart_button in entries and page.session_buttons["resume"] in entries
