"""The operator window, robust and fast (review docs/reviews/operator-2026-11-26-2.md): what an operator window left
open for hours, opened and closed a hundred times, or closed with work in it must not do - a pane that cannot be
closed, changes not saved dropped without a question, a layout that never reaches the disk, a state that grows with
every sandbox ever opened, text panes without a bound, a sandbox gone under the window that still offers its actions,
reads of a host that pile up. Each bound has headroom (the numbers measured are in the report)."""
import gc
import json
import os
import sys
import tempfile
import threading
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore  # noqa: E402

from sandbox_ai_app import operator_agents as OA, operator_window as OW, widgets  # noqa: E402

from test_projects import env, window  # noqa: E402,F401 - shared fixtures
from test_operator_window import ops, running, settle  # noqa: E402,F401


@pytest.fixture
def errors(monkeypatch):
    """What a slot or an event handler raised (PySide hands it to sys.excepthook and goes on)."""
    found = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, value, tb: found.append(value))
    return found


def idle(qapp, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.005)


def deleted(qapp):
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    qapp.processEvents()


# -- closing --

def test_closing_a_browser_pane_ends_its_display_connection_and_the_window_closes_whole(ops, qapp, wait, errors):
    """Measured: the pane's close called the panel's QObject.disconnect() (the first of the names it tried), which
    raises TypeError - the pane stayed listed, its display's connection open, and closing the window stopped at it:
    the terminals of the panes after it were not closed and the window stayed in the list of open ones."""
    folder = tempfile.mkdtemp(prefix="op-")  # (yours alone, 0700, and short: a socket's path)
    instance = running(ops, browser={"kind": "chromium", "control": "human", "vnc": f"{folder}/vnc.sock"})
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    panel = operator.open_pane("browser").widget().panel
    assert panel is not None, "its display is shown (the socket comes when the browser has started)"
    operator.close_pane("browser")
    qapp.processEvents()
    assert errors == [] and "browser" not in operator.panes
    assert panel.down, "its display's connection ended"
    operator.open_pane("browser")
    closed = []
    shell = operator.panes["shell"].widget()
    shell.close_terminal = lambda: closed.append("shell")
    operator.close()
    deleted(qapp)
    assert errors == [] and closed == ["shell"] and OW._windows == {}
    os.rmdir(folder)


class Dirty(QtWidgets.QDialog):
    """An editor window of the file manager with changes not saved (file_editor.EditorWindow's part may_quit uses)."""

    def __init__(self, parent, keep):
        super().__init__(parent)
        self.dirty, self.keep, self.asked, self.docked = True, keep, 0, False

    def bring_forward(self):  # (EditorWindow: its tab chosen or its window raised before it asks)
        self.raise_()

    def may_close(self):
        self.asked += 1
        return not self.keep[0]


def test_a_files_pane_with_changes_not_saved_or_a_copy_running_asks_before_it_closes(ops, qapp, wait, monkeypatch):
    """Measured: the editors of the pane's file manager are its children - closing the pane, the window or the app
    deleted an editor with changes not saved without a question; a copy running in it went on unseen (and at a quit
    was not cancelled, so what it had created stayed)."""
    operator = ops.open_operator(running(ops))
    settle(qapp, wait, operator)
    page = operator.open_pane("files").widget().page
    keep = [True]
    editor = Dirty(page, keep)
    page.keep(page.editors, editor)
    editor.show()
    operator.close_pane("files")
    qapp.processEvents()
    assert editor.asked == 1 and "files" in operator.panes and OW.alive(editor), "Keep editing: the pane stays"
    operator.close()
    qapp.processEvents()
    assert editor.asked == 2 and OW.alive(operator) and operator in OW.windows(), "and the window too"
    closing = ops.close()
    assert editor.asked == 3 and not closing, "and the app"
    keep[0] = False
    editor.dirty = False
    cancelled = []
    monkeypatch.setattr(page.task, "cancel", lambda: cancelled.append(True))
    monkeypatch.setattr(widgets, "working", lambda owner: owner is page)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    widgets.SHOWN.clear()
    operator.close_pane("files")
    qapp.processEvents()
    assert "files" in operator.panes and cancelled == [] and any("copy" in t.lower() for _t, t, *_ in widgets.SHOWN)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    operator.close_pane("files")
    qapp.processEvents()
    assert "files" not in operator.panes and cancelled == [True], "stopped, then closed"


def test_quitting_with_operator_windows_open_keeps_their_layout_and_ends_them(ops, qapp, wait):
    """Measured: the main window's shutdown wrote the state before the operator windows had saved theirs (nothing of
    the windows open at a quit was kept), and the windows stayed, reading their agents every 15 s."""
    instance = running(ops)
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    operator.apply_layout("analysis")
    operator.panes["files"].setFloating(True)
    qapp.processEvents()
    ops.shutdown()
    deleted(qapp)
    kept = json.loads(ops.state.path.read_text())[OW.STATE_KEY][instance.key]
    assert set(kept["panes"]) == {"agent:lead", "files", "network"}
    assert OW.windows() == [] and not OW.alive(operator)


def test_the_layout_reaches_the_disk_without_waiting_for_the_next_write(ops, qapp, wait):
    """Measured: save_layout changed the state's section in place, then set() found it unchanged - no write was
    scheduled; the layout reached the disk only with another page's next write (an app killed: lost)."""
    instance = running(ops)
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    ops.state.flush()
    operator.apply_layout("analysis")
    operator.close()
    qapp.processEvents()
    assert ops.state.timer.isActive(), "written soon"
    assert wait(lambda: not ops.state.timer.isActive() and not ops.state.writing, 5)
    kept = json.loads(ops.state.path.read_text())[OW.STATE_KEY][instance.key]
    assert set(kept["panes"]) == {"agent:lead", "files", "network"}


# -- the kept state --

@pytest.mark.parametrize("saved", [{"panes": "shell"}, {"panes": ["agent:companion:gone", "tor-browser", 5]},
                                   {"panes": {"shell": 1}}, {"panes": ["files"] * 5000, "state": "!!", "geometry": 7},
                                   ["damaged"], 7])
def test_a_saved_layout_that_names_nothing_there_any_more_gives_the_first_layout(ops, qapp, wait, errors, saved):
    """Measured: a kept layout whose panes are all gone (an agent no longer there, a pane kind of another version, a
    damaged entry: its "panes" a text) opened a window with no pane at all."""
    instance = running(ops)
    ops.state.section(OW.STATE_KEY)[instance.key] = saved
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    many = isinstance(saved, dict) and saved.get("panes") == ["files"] * 5000
    wanted = {"files"} if many else {"agent:lead", "shell"}
    assert set(operator.panes) == wanted and errors == []


def test_the_kept_layouts_are_bounded(ops, qapp, wait):
    """Measured: ~2.1 KB per sandbox ever opened, never let go - a start's key is new at every start; past 4 MiB the
    state file is refused as damaged, and with it every window's state and the board's changes not applied."""
    operator = ops.open_operator(running(ops))
    settle(qapp, wait, operator)
    key = operator.key
    for number in range(OW.STATE_KEPT + 30):
        operator.key = f"local:claude-{number}"
        operator.save_layout()
    operator.key = key
    kept = ops.state.section(OW.STATE_KEY)
    assert len(kept) == OW.STATE_KEPT and f"local:claude-{OW.STATE_KEPT + 29}" in kept and "local:claude-0" not in kept
    operator.save_layout()
    assert list(ops.state.section(OW.STATE_KEY))[-1] == key, "the one saved last is the newest"


# -- bounds --

def test_the_alarms_and_the_answers_are_bounded(ops, qapp, wait):
    """Measured: 20,000 safeguard alarms - 20,000 lines kept, 6 s to add them; 3,000 answers of 1,000 characters -
    3 MB in the pane."""
    operator = ops.open_operator(running(ops))
    settle(qapp, wait, operator)
    record = {"run": "claude-abc", "kind": "canary", "what": "x" * 200, "time": "2026-11-25T10:00:00Z"}
    began = time.monotonic()
    for _ in range(100):
        operator.safeguards_arrived([record] * 100)
    assert operator.alarms.blockCount() <= OW.ALARMS_KEPT + 1 and time.monotonic() - began < 4
    pane = operator.open_pane("agent:lead").widget()
    for _ in range(OW.ANSWER_LINES + 500):
        pane.say("y")
    pane.say("z" * (OW.ANSWER_LIMIT * 3))
    assert pane.answers.blockCount() <= OW.ANSWER_LINES + 1
    assert len(pane.answers.toPlainText()) < OW.ANSWER_LINES * 2 + OW.ANSWER_LIMIT + 200


# -- the sandbox gone, a host that hangs --

def test_a_sandbox_that_ends_under_the_window_greys_its_actions_and_comes_back(ops, qapp, wait, errors):
    instance = running(ops, companions=["codex"])
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    companion = operator.open_pane("agent:companion:codex").widget()
    ops.sandboxes.instances.pop(instance.key, None)
    ops.sandboxes.updated.emit(dict(ops.sandboxes.instances))
    qapp.processEvents()
    assert "no longer runs" in operator.heading.text()
    for widget in (operator.cut_button, operator.add_agent_button, operator.broadcast_button, companion.task):
        assert not widget.isEnabled(), widget
    asked = len(ops.asked)
    operator.agents_timer.timeout.emit()
    assert wait(lambda: not operator.agents_reading, 5) and len(ops.asked) == asked, "nothing asked of it any more"
    ops.sandboxes.instances[instance.key] = instance
    ops.sandboxes.updated.emit(dict(ops.sandboxes.instances))
    settle(qapp, wait, operator)
    assert operator.cut_button.isEnabled() and "no longer runs" not in operator.heading.text()
    assert errors == []


def test_a_host_that_hangs_never_holds_up_the_window_and_its_reads_do_not_pile_up(ops, qapp, wait, monkeypatch):
    """Every read of a host that does not answer runs in the background; the monitor's own wait is shorter than its
    call's (it waited 120 s inside a call given up after 60 s: the next one started while it still hung)."""
    release, asked = threading.Event(), []

    def host_run(host, *args, timeout=120, input=None):
        asked.append((args[:1], timeout, threading.current_thread() is threading.main_thread()))
        if host == "lab":
            release.wait(20)
            return 255, "", "ssh: connect to host lab: Connection timed out"
        return 2, "", "invalid choice"
    monkeypatch.setattr(ops.sai, "host_run", host_run)
    instance = running(ops, "api", run="codex-1", host="lab", agent="codex")
    try:
        began = time.monotonic()
        operator = ops.open_operator(instance)
        for ident in ("files", "network", "approvals", "connections", "monitor", "browser", "shell"):
            operator.open_pane(ident)
            qapp.processEvents()
        assert time.monotonic() - began < 3
        monitor = operator.panes["monitor"].widget()
        assert wait(lambda: any(words == ("top",) for words, _t, _gui in asked), 5)
        assert "lab" in monitor.status.text(), monitor.status.text()
        assert not any(gui for _w, _t, gui in asked), "never on the GUI thread"
        top = [t for words, t, _gui in asked if words == ("top",)]
        assert top and all(t < OW.MONITOR_WAIT for t in top), top
    finally:
        release.set()
    assert wait(lambda: "Connection timed out" in monitor.status.text(), 10)
    settle(qapp, wait, operator)


def test_an_older_sandbox_ai_is_not_asked_for_its_agents_every_15_seconds(ops, qapp, wait):
    operator = ops.open_operator(running(ops))
    settle(qapp, wait, operator)
    lists = lambda: len([w for _h, w, _i in ops.asked if w[:2] == ["agents", "list"]])  # noqa: E731
    once = lists()
    assert once == 1 and operator.agents_source == "stand-in"
    for _ in range(3):
        operator.agents_timer.timeout.emit()
        settle(qapp, wait, operator)
    assert lists() == once, "remembered for a while (OA.TOO_OLD_AGAIN)"
    operator.read_agents()  # (asked for: the Sessions page saw a change, an agent added)
    settle(qapp, wait, operator)
    assert lists() == once + 1


def test_the_agent_list_is_not_made_again_while_nothing_changed(ops, qapp, wait):
    """It was made anew at each read (every 15 s): the keyboard's focus on one of its buttons was lost each time."""
    operator = ops.open_operator(running(ops, companions=["codex"]))
    settle(qapp, wait, operator)
    before = [operator.agent_list.itemAt(i).widget() for i in range(operator.agent_list.count())]
    operator.read_agents()
    settle(qapp, wait, operator)
    deleted(qapp)
    after = [operator.agent_list.itemAt(i).widget() for i in range(operator.agent_list.count())]
    assert after == before and all(OW.alive(b) for b in before) and len(before) == 2


# -- many windows, open and close --

def counts(qapp):
    idle(qapp, 0.3)
    deleted(qapp)
    gc.collect()
    repeating = 0
    for timer in [o for o in gc.get_objects() if isinstance(o, QtCore.QTimer)]:
        try:
            repeating += timer.isActive() and not timer.isSingleShot()
        except RuntimeError:
            pass
    return {"widgets": len(QtWidgets.QApplication.allWidgets()),
            "windows": len(QtWidgets.QApplication.topLevelWidgets()), "calls": len(widgets.ThreadCall._alive),
            "threads": threading.active_count(), "fds": len(os.listdir("/proc/self/fd")) if
            os.path.isdir("/proc/self/fd") else 0, "repeating timers": repeating}


def test_opening_and_closing_the_window_again_and_again_leaves_nothing(ops, qapp, wait):
    """Measured (100 times, each of the four layouts in turn): no widget, window, thread, file descriptor or repeating
    timer left; ~110 ms an open and close; what grows is the log's bounded buffer and transient single-shot timers
    of deleted file panes (they go when due)."""
    instance = running(ops, companions=["codex"])
    layouts = [key for key, _title in OW.LAYOUTS]

    def cycle(number):
        operator = ops.open_operator(instance)
        settle(qapp, wait, operator)
        operator.apply_layout(layouts[number % len(layouts)])
        qapp.processEvents()
        operator.close()
        qapp.processEvents()
        return operator
    for number in range(len(layouts)):
        cycle(number)
    assert wait(lambda: not widgets.ThreadCall._alive, 20)
    before = counts(qapp)
    made = [cycle(number) for number in range(24)]
    assert wait(lambda: not widgets.ThreadCall._alive, 20)
    after = counts(qapp)
    assert not any(OW.alive(operator) for operator in made) and OW.windows() == []
    assert after["widgets"] <= before["widgets"] and after["windows"] <= before["windows"], (before, after)
    assert after["threads"] <= before["threads"] + 2 and after["fds"] <= before["fds"] + 3, (before, after)
    assert after["repeating timers"] <= before["repeating timers"], (before, after)


def test_five_sandboxes_five_windows_and_one_opened_twice_is_raised(ops, qapp, wait):
    instances = [running(ops, f"s{number}", run=f"claude-{number}") for number in range(5)]
    opened = []
    for instance in instances:
        began = time.monotonic()
        opened.append(ops.open_operator(instance))
        assert time.monotonic() - began < 2, "opening is quick (measured ~12 ms)"
    for operator in opened:
        settle(qapp, wait, operator)
    assert len(OW.windows()) == 5 and len({id(w) for w in opened}) == 5
    assert ops.open_operator(instances[2]) is opened[2]
    began = time.monotonic()
    for _ in range(50):
        ops.sandboxes.updated.emit(dict(ops.sandboxes.instances))
        ops.approvals.pending_changed.emit(0, [])
    assert (time.monotonic() - began) / 50 < 0.05, "the reads of Sessions and Approvals followed by every window"
