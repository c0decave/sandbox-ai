"""The review of the usage limits (0.2.82): the section's commands on every right click and the Menu key, a malformed
reading that never raises in a slot, the room of the section, a poll that is not silent, old hosts, the header's
indicator, the German units and the mounts' last word. Offscreen, against the real `sandbox-ai llm limits --json`."""
import html
import json
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore, QtGui  # noqa: E402
from sandbox_ai_app import backend, i18n, usage_view, widgets  # noqa: E402
from sandbox_ai_app.monitor_page import MonitorPage  # noqa: E402
from test_usage_bars_app import (CLAUDE, CODEX, MELIOUS, OPENAI, big_page, env, indicator, page, read_done,  # noqa: E402,F401
                                 stage)

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

ENTRIES = ["Refresh", "Poll now", "Copy as text"]


@pytest.fixture
def menus(monkeypatch):
    """The menus the app would show, as [[(text, enabled)]] (none is really shown)."""
    shown = []

    def grab(menu, *args):
        shown.append([(a.text(), a.isEnabled()) for a in menu.actions() if not a.isSeparator()])
        return None
    monkeypatch.setattr(widgets, "exec_dropped", grab)
    return shown


def right_click(widget, reason=QtGui.QContextMenuEvent.Reason.Mouse):
    point = QtCore.QPoint(min(5, widget.width() - 1), min(5, widget.height() - 1))
    event = QtGui.QContextMenuEvent(reason, point, widget.mapToGlobal(point))
    QtWidgets.QApplication.sendEvent(widget, event)


# --- 1. the section's commands on every right click and the Menu key ---------------------------------------------------

def test_every_part_of_the_section_shows_its_commands_on_the_right_click(page, wait, menus, qapp):
    read_done(page, wait)
    page.usage.feed.data["servers"] = [{"name": "orr", "url": "https://openrouter.ai/api/v1"}]
    page.usage.show_data()
    qapp.processEvents()
    box = page.usage.boxes["openai/api/a1b2c3d4"]
    page.usage.set_status("a status line")
    targets = {"title": box.title, "age": box.age, "detail": box.rows[0].detail, "lines": box.lines,
               "name": box.rows[0].name, "bar": box.rows[0].bar, "box": box, "status": page.usage.status,
               "waiting": page.usage.waiting, "empty space": page.usage.inner, "viewport": page.usage.scroll.viewport()}
    for what, widget in targets.items():
        menus.clear()
        right_click(widget)
        assert len(menus) == 1, f"{what}: {len(menus)} menus"
        texts = [text for text, _ in menus[0]]
        assert all(entry in texts for entry in ENTRIES), f"{what}: {texts}"
    # (the label's own entries stay: Copy and the whole text)
    menus.clear()
    right_click(box.title)
    assert [t for t, _ in menus[0]][:2] == ["Copy", "Show the whole text…"]
    menus.clear()
    right_click(box.lines)
    assert "Copy" in [t for t, _ in menus[0]]


def test_the_menu_key_opens_the_menu_when_the_section_has_the_focus(page, wait, menus, qapp):
    read_done(page, wait)
    page.show_usage()
    qapp.processEvents()
    assert page.usage.scroll.hasFocus() or page.usage.scroll.viewport().hasFocus()
    # (the Menu key and Shift+F10 reach the focus widget as a keyboard context menu event: Qt's own key handling)
    focus = QtWidgets.QApplication.focusWidget() or page.usage.scroll
    assert focus is page.usage.scroll or page.usage.scroll.isAncestorOf(focus)
    right_click(focus, QtGui.QContextMenuEvent.Reason.Keyboard)
    assert len(menus) == 1 and all(e in [t for t, _ in menus[0]] for e in ENTRIES)


# --- 2. a malformed reading never raises in a slot ----------------------------------------------------------------------

BAD = {
    "windows as a dict": {"provider": "anthropic", "kind": "subscription", "alias": "login", "windows": {"5h": 1}},
    "key as a list": {"key": ["a", "b"], "provider": "anthropic", "kind": "subscription", "alias": "login",
                      "windows": [{"name": "5h", "bucket": "window", "used_pct": 10.0}]},
    "reached as an int": {"provider": "openai", "kind": "api", "alias": "k", "status": "reached", "reached": 7,
                          "windows": [{"name": "daily", "bucket": "window", "used_pct": 10.0}]},
}


def malformed(account):
    return {"accounts": [account], "warn": 80, "poll": [], "allowed": []}


@pytest.mark.parametrize("what", sorted(BAD))
def test_a_malformed_reading_gives_no_accounts_and_a_note_never_an_exception(page, wait, what, monkeypatch):
    read_done(page, wait)
    logged = []
    from sandbox_ai_app import applog
    original = applog.log
    monkeypatch.setattr(applog, "log", lambda level, where, text, *a, **k: (logged.append(text), original(level, where, text, *a, **k))[1])
    page.usage.feed.data = malformed(BAD[what])
    page.usage.show_data()  # (a slot: an exception here is a traceback on the console and a section left half drawn)
    assert page.usage.feed.models() == [] and page.usage.boxes == {}
    status = page.usage.status
    assert not status.isHidden() and "unreadable usage limits from this host" in status.text()
    assert page.usage.feed.error is None
    first = len(logged)
    page.usage.show_data()
    page.usage.show_data()
    assert len(logged) == first, "the same bad reading was told again"


@pytest.mark.parametrize("what", sorted(BAD))
def test_the_indicator_survives_a_malformed_reading(indicator, env, wait, what):
    stage(env, [CLAUDE])
    indicator.start()
    assert wait(lambda: indicator.has_data)
    indicator.feed.data = malformed(BAD[what])
    indicator.follow()
    indicator.follow()
    assert indicator.isHidden() and not indicator.has_data


# --- 5. Refresh / Poll now while a read runs ----------------------------------------------------------------------------

def allow(env, **usage_limits):
    path = env / "config" / "sandbox-ai" / "defaults.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "usage_limits": usage_limits}))


class Slow:
    """host_run of the page's backend that holds a read until the test lets it go (and tells what it was asked)."""

    def __init__(self, sai, monkeypatch):
        import threading
        self.gate, self.asked, self.original = threading.Event(), [], sai.host_run
        self.gate.set()
        monkeypatch.setattr(sai, "host_run", self.run)

    def run(self, host, *args, **kwargs):
        self.asked.append(args)
        self.gate.wait(20)
        return self.original(host, *args, **kwargs)


def test_a_click_while_a_read_runs_is_never_a_silent_nothing(page, wait, env, monkeypatch, qapp):
    allow(env, subscription={"claude": True})
    read_done(page, wait)
    page.usage.feed.refresh()
    assert wait(lambda: page.usage.poll_button.isEnabled())
    slow = Slow(page.usage.feed.sai, monkeypatch)
    slow.gate.clear()
    # a read of the timer is in flight: its buttons stay as they are (no flicker every 15 seconds) ...
    page.usage.feed.refresh()
    assert page.usage.feed.reading and page.usage.refresh_button.isEnabled() and page.usage.poll_button.isEnabled()
    # ... a click on Poll now is queued behind it, and says so: both buttons off, the reason in the tooltip
    page.usage.poll_button.click()
    assert page.usage.feed.pending == "poll" and page.usage.feed.polling
    assert not page.usage.poll_button.isEnabled() and not page.usage.refresh_button.isEnabled()
    assert "Asking the providers you allowed now" in html.unescape(page.usage.refresh_button.toolTip())
    assert page.usage.status.text() == "Asking the providers you allowed now…"
    slow.gate.set()
    assert wait(lambda: page.usage.feed.poll_state is not None and not page.usage.feed.polling)
    assert ("llm", "limits", "--poll", "--json") in slow.asked
    qapp.processEvents()
    assert page.usage.refresh_button.isEnabled() and page.usage.poll_button.isEnabled()
    assert page.usage.feed.pending is None


def test_refresh_clicked_while_a_read_runs_reads_again_when_it_is_done_and_says_so(page, wait, monkeypatch, qapp):
    read_done(page, wait)
    slow = Slow(page.usage.feed.sai, monkeypatch)
    slow.gate.clear()
    page.usage.feed.refresh()
    reads = page.usage.feed.reads
    page.usage.refresh_button.click()
    assert page.usage.feed.pending == "read" and not page.usage.refresh_button.isEnabled()
    assert "Reading the usage limits" in html.unescape(page.usage.refresh_button.toolTip())
    assert not page.usage.poll_button.isEnabled()
    slow.gate.set()
    assert wait(lambda: page.usage.feed.reads >= reads + 2 and page.usage.refresh_button.isEnabled())
    assert page.usage.feed.pending is None and not page.usage.feed.waiting()


# --- 6. old hosts ----------------------------------------------------------------------------------------------------

def test_a_host_without_settings_cannot_poll_and_says_why_not_that_nothing_is_allowed(page, wait):
    read_done(page, wait)
    page.usage.feed.data = usage_view.parse(json.dumps({"accounts": []}))  # (a sandbox-ai before 0.2.82: no settings)
    assert page.usage.feed.data["old"] is True
    page.usage.show_data()
    tip = html.unescape(page.usage.poll_button.toolTip())
    assert not page.usage.poll_button.isEnabled()
    assert "This host's sandbox-ai is too old to poll (needs 0.2.82)." in tip and "Nothing is allowed" not in tip
    page.usage.feed.data = usage_view.parse(json.dumps({"accounts": [], "settings": {"warn": 80}}))
    assert page.usage.feed.data["old"] is False


def test_a_host_without_llm_limits_is_told_as_too_old_not_as_its_usage_text(env, monkeypatch):
    sai = backend.SandboxAI()
    usage = ("usage: sandbox-ai llm [-h] {list,add,remove} ...\nsandbox-ai llm: error: argument command: "
             "invalid choice: 'limits' (choose from 'list', 'add', 'remove')")
    monkeypatch.setattr(sai, "host_run", lambda host, *a, **k: (2, "", usage))
    with pytest.raises(ValueError) as caught:
        usage_view.read(sai, "box")
    text = str(caught.value)
    assert "usage:" not in text and "invalid choice" not in text
    assert "`sandbox-ai llm limits`" in text and backend.too_old_said(text) == ("box", True)  # (its update button)


# --- 8. an error is shown before the poll's note ---------------------------------------------------------------------

def test_the_error_of_a_failed_read_is_shown_before_the_poll_note(page, wait):
    read_done(page, wait)
    feed = page.usage.feed
    feed.poll_state = {"report": ["anthropic/login: asked"], "error": None, "at": time.time()}
    page.usage.show_data()
    assert page.usage.status.text().startswith("Asked now: ")
    feed.error = "ssh: connection refused"
    page.usage.show_data()
    assert page.usage.status.text() == "Could not read the usage limits again: ssh: connection refused"
    feed.error = None
    page.usage.show_data()
    assert page.usage.status.text().startswith("Asked now: ")


# --- 9. the poll's time covers its reading ---------------------------------------------------------------------------

def test_the_background_time_covers_the_command_and_the_listing_of_the_servers(page, wait, monkeypatch):
    asked = []
    monkeypatch.setattr(usage_view, "background", lambda function, *a, **k: asked.append(k.get("timeout")))
    feed = page.usage.feed
    feed.reading = False
    feed.refresh()
    feed.reading = False
    feed.poll()
    assert asked[0] >= usage_view.READ_SECONDS + usage_view.LIST_SECONDS and asked[1] >= usage_view.POLL_SECONDS
    assert usage_view.LIST_SECONDS >= 90 and usage_view.POLL_SECONDS >= 150
    assert usage_view.read_timeout(True, True) >= 150 + 90


def test_a_poll_does_not_list_the_servers_a_slow_listing_never_takes_a_good_poll_with_it(page, wait, env, monkeypatch):
    allow(env, subscription={"claude": True})
    read_done(page, wait)
    page.usage.feed.refresh()
    assert wait(lambda: page.usage.poll_button.isEnabled() and not page.usage.feed.reading)
    listed = []
    monkeypatch.setattr(page.usage.feed.sai, "host_llm_endpoints", lambda host: listed.append(host) or [])
    page.usage.feed.poll()
    assert wait(lambda: page.usage.feed.poll_state is not None)
    assert listed == [] and page.usage.feed.poll_state["error"] is None


# --- 3, 4, 11. the room of the section ---------------------------------------------------------------------------------

OPENROUTER = {"provider": "llm:orr", "kind": "api", "alias": "orr", "windows": [
    {"name": "monthly", "bucket": "window", "scope": "usd", "limit": 50, "remaining": 20, "used_pct": 60.0, "in": 86400 * 9}]}
FIVE = [CLAUDE, CODEX, OPENAI, MELIOUS, OPENROUTER]


def settle(qapp, rounds=8):
    for _ in range(rounds):
        qapp.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, 0)


def whole_in_sight(page, count):
    usage = page.usage
    view = usage.scroll.viewport()
    found = []
    for key in usage.order[:count]:
        box = usage.boxes[key]
        top = box.mapTo(view, QtCore.QPoint(0, 0)).y()
        found.append((box.title.text(), top >= 0 and top + box.height() <= view.height()))
    return found


def test_the_first_click_on_a_page_never_shown_gives_the_asked_accounts_whole_and_leaves_the_runs_their_height(
        qapp, env, wait, monkeypatch):
    from sandbox_ai_app import terminal
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    stage(env, FIVE)
    window = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    if window.tray is not None:
        window.tray.hide()
        window.tray = None
    try:
        window.resize(1300, 1050)
        window.show()
        window.start_usage()
        assert wait(lambda: window.usage_indicator.has_data and not window.usage_indicator.isHidden())
        assert window.current_page() != "monitor" and not window.monitor.isVisible()  # (never shown)
        window.usage_indicator.click()  # the first header click
        usage = window.monitor.usage
        assert wait(lambda: len(usage.boxes) == 5), "the limits were not read"
        settle(qapp)
        asked = usage_view.ROOM_ASK  # (what a page of this height can give without squeezing the runs: the first three)
        wait(lambda: all(whole for _, whole in whole_in_sight(window.monitor, asked)), 3)
        numbers = (window.monitor.split.sizes(), window.monitor.height(), usage.room_for(asked), window.monitor.tree.height())
        assert len(whole_in_sight(window.monitor, asked)) == asked and all(
            whole for _, whole in whole_in_sight(window.monitor, asked)), numbers
        tree = window.monitor.tree
        from sandbox_ai_app.monitor_page import USABLE_RUNS
        assert tree.height() >= USABLE_RUNS - 5, f"the runs were squeezed to {tree.height()} px"
    finally:
        window.shutdown()


def test_room_a_page_still_being_laid_out_could_not_give_comes_as_it_grows_unless_the_user_moved_the_split(
        qapp, env, wait, monkeypatch):
    """CI #259 (a slow runner): the first click asked for the accounts' room while the page was still 931 px high, was
    given what that page could spare, and the page then grew to its full height - the split shared the growth out and
    the asked accounts stayed cut. A page that grows gives the rest; a split the user moved is theirs."""
    shown = MonitorPage(backend.SandboxAI())
    shown.resize(1100, 700)
    shown.show()
    try:
        assert wait(lambda: shown.usage.feed.reads >= 1)  # (the read of its showing done: a refresh is not dropped)
        stage(env, FIVE)
        shown.usage.feed.refresh()
        assert wait(lambda: len(shown.usage.boxes) == 5)
        settle(qapp)
        index = shown.split.indexOf(shown.usage)
        wanted = shown.usage.room_for(5)
        shown.make_room(wanted)
        settle(qapp)
        assert shown.split.sizes()[index] < wanted, "the small page gave all it was asked: this test needs it short"
        shown.resize(1100, 1500)  # (laid out at last: the window's own height)
        assert wait(lambda: shown.split.sizes()[index] >= wanted, 3), (shown.split.sizes(), wanted)
        assert shown.room_short is None
        # a split the user moves afterwards is theirs: the page's growth no longer takes from it
        shown.resize(1100, 700)
        settle(qapp)
        shown.make_room(wanted)
        settle(qapp)
        assert shown.room_short == wanted
        shown.split.splitterMoved.emit(100, index)
        assert shown.room_short is None
        asked = []
        monkeypatch.setattr(shown, "make_room", asked.append)
        shown.resize(1100, 1500)
        settle(qapp)
        assert asked == []
    finally:
        shown.close()


def test_the_page_minimum_does_not_grow_with_the_accounts_the_room_comes_from_the_splitter(qapp, env, wait):
    shown = MonitorPage(backend.SandboxAI())
    shown.resize(1100, 1500)
    shown.show()
    try:
        assert wait(lambda: shown.usage.feed.reads >= 1)
        before = shown.minimumSizeHint().height()  # (no limits yet: what the page needs without any account)
        stage(env, FIVE)
        shown.usage.feed.refresh()
        assert wait(lambda: len(shown.usage.boxes) == 5)
        settle(qapp)
        assert shown.minimumSizeHint().height() <= before, (before, shown.minimumSizeHint().height())
        assert shown.usage.scroll.minimumHeight() < 80
        # the room is the splitter's: the section is given the room for its first accounts
        assert shown.split.sizes()[shown.split.indexOf(shown.usage)] >= shown.usage.room_for(3) - 2
    finally:
        shown.close()


def test_the_room_is_asked_again_when_the_height_needed_changes_not_only_with_the_accounts(big_page, qapp, wait, env):
    usage = big_page.usage
    stage(env, [CLAUDE, CODEX])
    usage.feed.refresh()
    assert wait(lambda: len(usage.boxes) == 2)
    settle(qapp)
    asked = []
    usage.room_wanted.connect(asked.append)
    # a window more on an account (a row more: the same number of accounts)
    more = {**CLAUDE, "windows": CLAUDE["windows"] + [{"name": "weekly-sonnet", "bucket": "window", "used_pct": 5.0, "in": 86400}]}
    stage(env, [more, CODEX])
    usage.feed.refresh()
    assert wait(lambda: len(usage.boxes["anthropic/subscription/login"].rows) == 3 and
                not usage.boxes["anthropic/subscription/login"].rows[2].isHidden())
    settle(qapp)
    assert len(asked) == 1 and asked[0] == usage.room_for(usage_view.ROOM_ASK)
    # the explanations switched on (the section's own explanation is shown: taller)
    asked.clear()
    try:
        widgets.set_explanations_shown(True)
        settle(qapp)
        assert len(asked) == 1 and asked[0] > 0
    finally:
        widgets.set_explanations_shown(False)
    settle(qapp)
    # (the same needs: nothing again)
    asked.clear()
    usage.show_data()
    usage.make_room()
    settle(qapp)
    assert asked == []


def test_a_narrower_page_asks_for_the_room_its_wrapped_lines_need(big_page, qapp, wait, env):
    usage = big_page.usage
    asked = []
    usage.room_wanted.connect(asked.append)
    i18n.set_language("de")
    usage.show_data()
    settle(qapp)
    asked.clear()
    big_page.resize(560, 1300)
    settle(qapp)
    wait(lambda: False, 0.6) if False else None
    assert asked, "a narrower section (its lines wrap) asked for no room"
    assert asked[-1] == usage.room_for(usage_view.ROOM_ASK)


# --- 7, 10. the header's indicator -------------------------------------------------------------------------------------

@pytest.fixture
def window(qapp, env, monkeypatch):
    from sandbox_ai_app import terminal
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    shown = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    if shown.tray is not None:
        shown.tray.hide()
        shown.tray = None
    shown.resize(1300, 1000)
    yield shown
    shown.shutdown()


def test_the_indicator_reads_the_host_the_monitor_has_chosen_and_says_which(window, env, wait, monkeypatch):
    stage(env, [CLAUDE])
    monitor = window.monitor  # (built: the host chooser exists)
    indicator = window.usage_indicator
    assert indicator.feed.host() == "local"
    asked = []
    original = window.sai.host_run
    monkeypatch.setattr(window.sai, "host_run", lambda host, *a, **k: (asked.append(host), original("local", *a, **k))[1])
    monkeypatch.setattr(monitor, "host", lambda: "box")
    asked_before = indicator.feed.asked
    monitor.hosts.changed.emit("box")  # (the host chooser's signal: what choosing a host there does)
    assert indicator.feed.asked == asked_before + 1 and indicator.feed.host() == "box"
    window.show()
    window.start_usage()
    assert wait(lambda: indicator.has_data)
    assert "box" in asked
    assert "Usage limits on box - click to open" in indicator.toolTip()
    monkeypatch.setattr(monitor, "host", lambda: "local")
    monitor.hosts.changed.emit("local")
    assert indicator.feed.host() == "local" and indicator.feed.data is None  # (the other host's reading is not shown)


def test_the_indicator_stops_in_the_tray_and_starts_again_when_the_window_is_shown(window, env, wait):
    stage(env, [CLAUDE])
    window.show()
    window.start_usage()
    assert wait(lambda: window.usage_indicator.has_data)
    timer = window.usage_indicator.feed.timer
    assert timer.isActive()
    window.hide()  # (to the tray)
    assert not timer.isActive()
    reads = window.usage_indicator.feed.reads
    window.show()
    assert timer.isActive()
    assert wait(lambda: window.usage_indicator.feed.reads > reads), "no read when the window came back"
    window.hide()
    window.start_usage()  # (a start posted before the window went to the tray never starts it there)
    assert not timer.isActive()


def test_the_indicator_follows_the_sections_reading_without_asking_again(window, env, wait, monkeypatch):
    stage(env, [CLAUDE])
    window.show()
    window.show_page("monitor")
    assert wait(lambda: window.monitor.usage.feed.data is not None)
    indicator = window.usage_indicator
    assert wait(lambda: indicator.has_data)
    monkeypatch.setattr(window.sai, "host_run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("asked again")))
    feed = window.monitor.usage.feed
    changed = json.loads(json.dumps({**{k: v for k, v in feed.data.items()}}))
    changed["accounts"][0]["windows"][0]["used_pct"] = 97.0
    feed.data = changed  # (what a Poll now brings)
    feed.changed.emit()
    assert wait(lambda: " 3 %" in indicator.text) or " 3 %" in indicator.text  # (97 % used: 3 % left)


def test_a_hidden_indicator_takes_no_room_in_the_header(indicator):
    # (a kept place was a blank 210 px gap for every user who never has usage limits: one shift at the first reading
    # is the lesser evil)
    assert indicator.isHidden()
    assert not indicator.sizePolicy().retainSizeWhenHidden()


def test_a_focused_indicator_has_a_ring(indicator, env, wait, qapp):
    stage(env, [CLAUDE])
    indicator.start()
    assert wait(lambda: indicator.has_data)
    indicator.window().activateWindow()
    indicator.setFocus()
    qapp.processEvents()
    if not indicator.hasFocus():
        pytest.skip("the offscreen platform gave no focus")
    with_ring = indicator.grab().toImage()
    indicator.clearFocus()
    qapp.processEvents()
    without = indicator.grab().toImage()
    # the ring is two pixels wide at the edge, in the accent colour, whole opaque: the plain edge is faint
    point = QtCore.QPoint(indicator.width() // 2, 1)
    assert with_ring.pixelColor(point).alpha() > without.pixelColor(point).alpha() or \
        with_ring.pixelColor(point) != without.pixelColor(point)
    assert with_ring.pixelColor(QtCore.QPoint(indicator.width() // 2, 2)) != without.pixelColor(QtCore.QPoint(indicator.width() // 2, 2))


def test_with_large_fonts_the_indicator_grows_to_keep_a_short_label_not_only_the_percent(qapp, env, wait):
    holder = QtWidgets.QWidget()
    font = holder.font()
    font.setPointSize(font.pointSize() * 2 + 4)
    holder.setFont(font)
    layout = QtWidgets.QHBoxLayout(holder)
    stage(env, [CLAUDE])
    big = usage_view.UsageIndicator(backend.SandboxAI(), holder)
    layout.addWidget(big)
    holder.show()
    try:
        big.start()
        assert wait(lambda: big.has_data)
        assert big.width() > usage_view.INDICATOR_WIDTH
        room = big.width() - 62 - big.fontMetrics().horizontalAdvance("100 %") - 4
        label = big.label_for(room)
        assert label.startswith("Claude") and "…" not in label
        # (and at a width that cannot hold the whole text: the short label, cut with "…" at the very last)
        assert big.label_for(big.fontMetrics().horizontalAdvance("Claude") + 2) == "Claude"
    finally:
        big.stop()
        holder.close()
        holder.deleteLater()


# --- 12. the German units of a duration are one style ---------------------------------------------------------------

def test_german_durations_use_one_style_the_unit_symbols_of_the_rest_of_the_app(env):
    i18n.set_language("de")
    assert usage_view.duration(20) == "unter 1 min"
    assert usage_view.duration(45 * 60) == "45 min"
    assert usage_view.duration(2 * 3600 + 10 * 60) == "2 h 10 min"
    assert usage_view.duration(3 * 86400 + 4 * 3600) == "3 d 4 h"
    from sandbox_ai_app.monitor_page import duration_text
    assert duration_text(3 * 60).split()[-1] == "min" and duration_text(3 * 3600).split()[-1] == "h"  # (the run's own: the same symbols)
    assert not any(word in usage_view.duration(100000) for word in ("Tg.", "Min.", "Std."))


# --- 13. the mounts of a start: the last word for a target wins, also when it is a sandbox's view -----------------------

def test_a_later_mount_of_the_same_target_that_is_a_sandbox_path_overrides_an_earlier_host_folder(tmp_path):
    from sandbox_ai_app import prerequisites as P
    folder = tmp_path / "data"
    folder.mkdir()
    sandbox_view = "/workspaces/not-there-on-this-machine"
    assert not os.path.isdir(sandbox_view) and P.sandbox_path(sandbox_view)
    first = ["--mcp-mount", f"srv:/data={folder}"]
    assert P.start_mounts(first, "srv", P.LOCAL) == [f"/data={folder}"]
    # the start says last that /data is a sandbox's view: not a folder of this machine, asked for instead - the earlier
    # host folder is not the start's any more
    both = [*first, "--mcp-mount", f"srv:/data={sandbox_view}"]
    assert P.start_mounts(both, "srv", P.LOCAL) == []
    # (another target stays; the order the other way round: the folder is the last word)
    other = [*both, "--mcp-mount", f"srv:/more={folder}"]
    assert P.start_mounts(other, "srv", P.LOCAL) == [f"/more={folder}"]
    back = ["--mcp-mount", f"srv:/data={sandbox_view}", "--mcp-mount", f"srv:/data={folder}"]
    assert P.start_mounts(back, "srv", P.LOCAL) == [f"/data={folder}"]


# --- the tests the review missed ---------------------------------------------------------------------------------------

def test_the_read_of_an_old_host_that_comes_after_forget_is_dropped(page, wait, monkeypatch):
    read_done(page, wait)
    feed = page.usage.feed
    slow = Slow(feed.sai, monkeypatch)
    slow.gate.clear()
    feed.refresh()  # (the old host's read is on its way)
    assert feed.reading
    ticket = feed.asked
    feed.forget()  # (another host was chosen)
    assert feed.data is None and not feed.reading and feed.asked == ticket + 1
    reads = feed.reads
    feed.done(ticket, {"accounts": [CLAUDE], "warn": 80, "poll": [], "allowed": []}, None)  # (its answer, late)
    feed.polled(ticket, {"accounts": [CLAUDE], "warn": 80, "poll": [], "allowed": [], "report": []}, None)
    assert feed.data is None and feed.error is None and feed.reads == reads and feed.poll_state is None
    slow.gate.set()
    page.usage.show_data()
    assert page.usage.boxes == {}


def test_a_first_read_that_fails_says_so_and_a_later_failure_says_again(page, wait, monkeypatch):
    feed = page.usage.feed
    feed.forget()
    feed.done(feed.asked, None, RuntimeError("ssh: connection refused"))
    assert feed.data is None and feed.error == "ssh: connection refused"
    assert page.usage.status.text() == "Could not read the usage limits: ssh: connection refused"
    assert page.usage.boxes == {} and page.usage.poll_button.isEnabled() is False
    # a good reading, then a failed one: the bars stay and the line says "again"
    feed.done(feed.asked, usage_view.parse(json.dumps({"accounts": [{
        "provider": "anthropic", "kind": "subscription", "alias": "login", "seen_at": time.time() - 60, "windows": [
            {"name": "5h", "bucket": "window", "used_pct": 63.0, "seen_at": time.time() - 60}]}], "settings": {"warn": 80}})), None)
    assert wait(lambda: page.usage.boxes)
    assert page.usage.status.isHidden()
    feed.done(feed.asked, None, RuntimeError("timed out"))
    assert page.usage.boxes and page.usage.status.text() == "Could not read the usage limits again: timed out"


def test_hiding_the_section_stops_its_timers_and_showing_it_starts_them_again(page, wait, qapp):
    read_done(page, wait)
    usage = page.usage
    assert usage.feed.timer.isActive() and usage.tick.isActive()
    page.hide()
    assert not usage.feed.timer.isActive() and not usage.tick.isActive()
    reads = usage.feed.reads
    page.show()
    assert usage.feed.timer.isActive() and usage.tick.isActive()
    assert wait(lambda: usage.feed.reads > reads), "no read when the section came back"
