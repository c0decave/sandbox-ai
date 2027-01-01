"""The usage limits as bars in the app (sandbox-ai 0.2.82), offscreen, against the real `sandbox-ai llm limits --json`
of the checkout in SANDBOX_AI_HOME and a limits.json staged in the state folder: the Monitor page's Usage limits
section (a bar per account and window, what is left, the reset, the age, the colours at the warn share and at 100 %),
no new widgets and no painting when a reading says the same, values changed in place, the header's indicator (the most
used window, a fixed size, hidden without data, a click opens the section), the words in German."""
import html
import json
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore  # noqa: E402
from sandbox_ai_app import backend, i18n, usage_view, widgets  # noqa: E402
from sandbox_ai_app.monitor_page import MonitorPage  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setenv("TZ", "UTC")
    (tmp_path / "runtime").mkdir(mode=0o700)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    i18n.set_language("en")
    yield tmp_path
    i18n.set_language("en")


def stage(env, accounts):
    """limits.json with ACCOUNTS ({provider, kind, alias, seen_ago, windows}), as the proxy's watch keeps it."""
    now = time.time()
    store = {"version": 1, "accounts": {}, "history": {}, "polls": {}}
    for account in accounts:
        account = dict(account)
        seen = now - account.pop("seen_ago", 120)
        windows = [{**w, "seen_at": seen, **({"resets_at": now + w.pop("in")} if "in" in w else {})}
                   for w in (dict(w) for w in account["windows"])]
        key = f"{account['provider']}/{account['kind']}/{account['alias']}"
        store["accounts"][key] = {**account, "windows": windows, "seen_at": seen, "status": "ok"}
    path = env / "state" / "sandbox-ai" / "limits.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(store))


CLAUDE = {"provider": "anthropic", "kind": "subscription", "alias": "login", "windows": [
    {"name": "5h", "bucket": "window", "used_pct": 63.0, "in": 7800},
    {"name": "weekly", "bucket": "window", "used_pct": 85.0, "in": 3 * 86400}]}
OPENAI = {"provider": "openai", "kind": "api", "alias": "a1b2c3d4", "seen_ago": 5 * 3600, "windows": [
    {"name": "daily", "bucket": "window", "scope": "requests", "limit": 10000, "remaining": 7500, "used_pct": 25.0},
    {"name": "minute", "bucket": "minute", "scope": "tokens", "limit": 40000, "remaining": 30000, "used_pct": 25.0}]}
MELIOUS = {"provider": "llm:melious", "kind": "api", "alias": "melious", "windows": [
    {"name": "monthly", "bucket": "window", "scope": "tokens", "limit": 1000000, "remaining": -124000, "used_pct": 112.4,
     "in": 100000}]}


def made(qapp, factory):
    shown = factory()
    shown.resize(900, 900)
    shown.show()
    return shown


@pytest.fixture
def page(qapp, env):
    stage(env, [CLAUDE, OPENAI, MELIOUS])
    shown = MonitorPage(backend.SandboxAI())
    shown.resize(1000, 1000)
    shown.show()
    yield shown
    shown.close()
    shown.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def read_done(page, wait, reads=1):
    assert wait(lambda: page.usage.feed.reads >= reads and page.usage.boxes), "the limits were not read"


def rows_of(box):
    return [(r.name.text(), r.bar.text, r.bar.level, r.detail.text()) for r in box.rows if not r.isHidden()]


def test_the_section_has_a_bar_per_account_and_window(page, wait):
    read_done(page, wait)
    boxes = page.usage.boxes
    assert sorted(b.title.text() for b in boxes.values()) == ["Claude plan login", "OpenAI API key a1b2c3d4",
                                                              "melious (LLM server)"]
    claude = boxes["anthropic/subscription/login"]
    five, week = rows_of(claude)
    assert five[:3] == ("5h", "37 % left", "ok") and five[3].startswith("resets in 2 h ")
    assert week[:3] == ("weekly", "15 % left", "warn") and week[3].startswith("resets in 2 d 23 h")
    assert claude.age.text() == "as of 2 min ago"
    melious = rows_of(boxes["llm:melious/api/melious"])
    assert melious[0][:3] == ("monthly tokens", "0 % left", "bad") and melious[0][3] == "resets in 1 d 3 h - 0 of 1,000,000 tokens left"
    assert boxes["llm:melious/api/melious"].rows[0].bar.share == 0.0  # (nothing left: an empty bar, red; never less)
    assert page.usage.status.isHidden()


def test_what_has_no_bar_is_a_smaller_line_and_an_old_reading_says_so(page, wait):
    read_done(page, wait)
    openai = page.usage.boxes["openai/api/a1b2c3d4"]
    assert rows_of(openai)[0][0] == "daily requests" and rows_of(openai)[0][3] == "reset time unknown - 7,500 of 10,000 requests left"
    assert openai.lines.text() == "Per minute (refills as it is used): tokens/min 30,000 of 40,000 left"
    assert openai.age.text() == "as of 5 h ago (may be out of date)"
    assert "may be out of date" in openai.rows[0].bar.toolTip()
    assert len(openai.rows) == 1  # (the per-minute bucket has no bar)


def test_a_look_that_says_the_same_changes_nothing_on_the_screen(page, wait, monkeypatch):
    read_done(page, wait)
    before = {key: (box, list(box.rows)) for key, box in page.usage.boxes.items()}
    painted, texts = [], []
    monkeypatch.setattr(usage_view.UsageBar, "update", lambda self, *a: painted.append(self))
    original = usage_view.set_text
    monkeypatch.setattr(usage_view, "set_text", lambda label, text, tip=None: (texts.append(text) if label.text() != text else None,
                                                                original(label, text, tip)))
    page.usage.show_data()
    page.usage.show_data()
    assert painted == [] and texts == [], "an unchanged reading restaged widgets"
    after = {key: (box, list(box.rows)) for key, box in page.usage.boxes.items()}
    assert after == before


def test_new_values_change_the_same_widgets_in_place(page, wait, env):
    read_done(page, wait)
    box = page.usage.boxes["anthropic/subscription/login"]
    row = box.rows[0]
    stage(env, [{**CLAUDE, "windows": [{**CLAUDE["windows"][0], "used_pct": 91.0}, CLAUDE["windows"][1]]}, OPENAI, MELIOUS])
    page.usage.feed.refresh()
    assert wait(lambda: row.bar.text == "9 % left")
    assert page.usage.boxes["anthropic/subscription/login"] is box and box.rows[0] is row and row.bar.level == "warn"
    # a window that goes: its row is hidden, not destroyed
    stage(env, [{**CLAUDE, "windows": [CLAUDE["windows"][1]]}])
    page.usage.feed.refresh()
    assert wait(lambda: len(page.usage.boxes) == 1)
    assert [r for r in box.rows if not r.isHidden()] == [box.rows[0]] and box.rows[0].bar.text == "15 % left"


def test_without_data_the_section_says_how_to_get_some(qapp, env, wait):
    shown = MonitorPage(backend.SandboxAI())
    shown.show()
    try:
        assert wait(lambda: shown.usage.feed.reads >= 1)
        assert shown.usage.status.text().startswith("No usage limits seen yet. Use an agent or an API once")
        assert not shown.usage.status.isHidden() and shown.usage.boxes == {}
    finally:
        shown.close()


def test_a_server_without_limits_yet_is_told_how_to_get_some(page, wait, monkeypatch):
    read_done(page, wait)
    page.usage.feed.data["servers"] = [
        {"name": "orr", "url": "https://openrouter.ai/api/v1"}, {"name": "lms", "url": "http://localhost:1234/v1"},
        {"name": "melious", "url": "https://api.melious.ai/v1"}, {"name": "oa", "url": "https://api.openai.com/v1"}]
    page.usage.show_data()
    text = page.usage.waiting.text()
    assert "orr: no limits seen yet. Use it once, or allow polling for it in Settings > Usage limits." in text
    assert "oa: no limits seen yet. Use it once." in text and "lms" not in text and "melious:" not in text
    assert not page.usage.waiting.isHidden()


def test_the_section_follows_the_language(page, wait):
    read_done(page, wait)
    i18n.set_language("de")
    page.usage.show_data()
    claude = page.usage.boxes["anthropic/subscription/login"]
    assert claude.age.text() == "Stand: vor 2 Min." and rows_of(claude)[0][3].startswith("Reset in 2 h ")
    assert rows_of(claude)[1][0] == "wöchentlich"


def test_a_long_reset_line_is_cut_with_an_ellipsis_never_clipped(page, wait, qapp):
    """The German reset line of a window with a request count ("Reset-Zeit unbekannt - noch 7.500 von 10.000
    Anfragen") at a 1000 px page was cut at the edge without "…" (0.2.82 screenshot): it elides, whole in its
    tooltip."""
    read_done(page, wait)
    i18n.set_language("de")
    page.usage.show_data()
    page.resize(1000, 1000)
    qapp.processEvents()
    for box in page.usage.boxes.values():
        for row in box.rows:
            if row.isHidden():
                continue
            label = row.detail
            fits = label.fontMetrics().horizontalAdvance(label.text()) <= label.contentsRect().width()
            assert fits or getattr(label, "elides", False), f"clipped: {label.text()!r}"
            assert label.text() in html.unescape(label.toolTip()) or label.text() in getattr(label, "whole", "")


def test_the_section_is_on_the_page_and_its_buttons_are_on_the_right_click_too(page, wait):
    read_done(page, wait)
    assert page.split.indexOf(page.usage) >= 0 and page.usage.title() == "Usage limits"
    entries = page.usage.menu_entries()
    assert entries == [page.usage.refresh_button, page.usage.poll_button, page.usage.copy_button]
    page.usage.copy_button.click()
    text = QtWidgets.QApplication.clipboard().text()
    assert "Claude plan login:" in text and "  [####--------]  37 % left  5h  resets in 2 h" in text


# --- Poll now: `sandbox-ai llm limits --poll` for what the user allowed (Settings > Usage limits) -------------------------

def allow(env, **usage_limits):
    """The user's defaults file with a usage_limits setting (what Settings > Usage limits writes)."""
    path = env / "config" / "sandbox-ai" / "defaults.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "usage_limits": usage_limits}))


def test_poll_now_is_disabled_with_its_reason_when_no_provider_is_allowed_to_be_polled(page, wait):
    read_done(page, wait)
    button = page.usage.poll_button
    assert button.text() == "Poll now" and not button.isEnabled()
    tip = html.unescape(button.toolTip())
    assert "Nothing is allowed to be asked yet" in tip and "Settings > Usage limits" in tip
    assert page.usage.poll_button in page.usage.menu_entries()  # (also on the right click, disabled there too)
    calls = []
    page.usage.feed.poll = lambda: calls.append(1)
    page.usage.poll_now()
    button.click()
    assert calls == []


def test_poll_now_runs_the_poll_for_what_is_allowed_and_tells_the_result(page, wait, env, qapp):
    allow(env, subscription={"claude": True})
    read_done(page, wait)  # (the page's first read is done: the refresh reads the setting - it raced the
    #  file before the read ran in the app's process, perf app-start p2)
    page.usage.feed.refresh()
    assert wait(lambda: page.usage.poll_button.isEnabled())
    tip = html.unescape(page.usage.poll_button.toolTip())
    assert "Claude plan" in tip and "sandbox-ai llm limits --poll" in tip
    boxes = {key: (box, list(box.rows)) for key, box in page.usage.boxes.items()}
    status = page.usage.status
    page.usage.poll_button.click()
    assert not page.usage.poll_button.isEnabled() and page.usage.feed.polling  # (one at a time)
    assert page.usage.status.text() == "Asking the providers you allowed now…"
    assert wait(lambda: not page.usage.feed.polling and page.usage.feed.poll_state is not None)
    qapp.processEvents()
    # the real command ran (nothing holds a Claude login here: it says so) and what it said is the status line
    assert page.usage.status.text().startswith("Asked now: anthropic/login: not asked: sandbox-ai holds no claude login")
    assert page.usage.poll_button.isEnabled() and page.usage.status is status
    # (the same boxes and rows: values changed in place, no new widgets)
    assert all(page.usage.boxes[key] is box and page.usage.boxes[key].rows == rows
               for key, (box, rows) in boxes.items() if key in page.usage.boxes)
    assert page.usage.feed.error is None


def test_poll_now_that_fails_says_why_in_the_status_line_and_goes_on(page, wait, env, monkeypatch):
    allow(env, poll=["orr"])
    read_done(page, wait)  # (the page's first read is done: the refresh reads the setting - it raced the
    #  file before the read ran in the app's process, perf app-start p2)
    page.usage.feed.refresh()
    assert wait(lambda: page.usage.poll_button.isEnabled())
    original = page.usage.feed.sai.host_run

    def failing(host, *args, **kwargs):
        if "--poll" in args:
            raise RuntimeError("ssh: connection refused")
        return original(host, *args, **kwargs)
    monkeypatch.setattr(page.usage.feed.sai, "host_run", failing)
    page.usage.poll_button.click()
    assert wait(lambda: page.usage.feed.poll_state is not None)
    assert page.usage.status.text() == "Could not poll the usage limits: ssh: connection refused"
    assert page.usage.poll_button.isEnabled() and page.usage.boxes  # (the bars stay)


def test_poll_now_in_german_and_the_poll_asks_the_command_with_poll_and_json(page, wait, env, monkeypatch):
    allow(env, admin={"openai": True})
    i18n.set_language("de")
    read_done(page, wait)  # (the page's first read is done: the refresh reads the setting - it raced the
    #  file before the read ran in the app's process, perf app-start p2)
    page.usage.feed.refresh()
    assert wait(lambda: page.usage.poll_button.isEnabled())
    asked = []
    original = page.usage.feed.sai.host_run
    monkeypatch.setattr(page.usage.feed.sai, "host_run", lambda host, *a, **k: (asked.append(a), original(host, *a, **k))[1])
    page.usage.feed.poll()
    assert wait(lambda: page.usage.feed.poll_state is not None)
    assert asked == [("llm", "limits", "--poll", "--json")]
    page.usage.show_data()
    assert page.usage.status.text().startswith("Jetzt abgefragt: ")
    tip = html.unescape(page.usage.poll_button.toolTip())
    assert "OpenAI admin key" in tip and "Die erlaubten Anbieter" in tip


def test_an_old_poll_result_leaves_the_status_line_and_another_host_forgets_it(page, wait, env):
    allow(env, subscription={"codex": True})
    read_done(page, wait)  # (the page's first read is done: the refresh reads the setting - it raced the
    #  file before the read ran in the app's process, perf app-start p2)
    page.usage.feed.refresh()
    assert wait(lambda: page.usage.poll_button.isEnabled())
    page.usage.poll_button.click()
    assert wait(lambda: page.usage.feed.poll_state is not None)
    assert page.usage.status.text().startswith("Asked now: ")
    page.usage.feed.poll_state["at"] -= 3600
    page.usage.show_data()
    assert page.usage.status.isHidden() and page.usage.feed.poll_state is None
    page.usage.feed.poll_state = {"report": [], "error": None, "at": time.time()}
    page.usage.feed.forget()
    assert page.usage.feed.poll_state is None and not page.usage.feed.polling


# --- the room the section gets (the screenshot of 0.2.82: one account, a cut title, the age under the scrollbar) --------

CODEX = {"provider": "openai", "kind": "subscription", "alias": "login", "windows": [
    {"name": "5h", "bucket": "window", "used_pct": 40.0, "in": 5000}, {"name": "weekly", "bucket": "window", "used_pct": 20.0, "in": 86400}]}


@pytest.fixture
def big_page(qapp, env, wait):
    stage(env, [CLAUDE, CODEX, OPENAI, MELIOUS])
    shown = MonitorPage(backend.SandboxAI())
    shown.resize(1100, 1000)
    shown.show()
    assert wait(lambda: shown.usage.feed.reads >= 1 and len(shown.usage.boxes) == 4), "the limits were not read"
    qapp.processEvents()
    yield shown
    shown.close()
    shown.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def seen(page, wait, boxes):
    """(box, fully in sight in the scroll area, title cut, age cut by the right edge) of the first BOXES accounts."""
    usage = page.usage
    view = usage.scroll.viewport()
    ordered = [usage.boxes[k] for k in usage.order][:boxes]
    found = []
    for box in ordered:
        top = box.mapTo(view, QtCore.QPoint(0, 0)).y()
        age_right = box.age.mapTo(view, QtCore.QPoint(box.age.width(), 0)).x()
        found.append((box.title.text(), top >= 0 and top + box.height() <= view.height(),
                      box.title.height() < box.title.sizeHint().height(), age_right > view.width()))
    return found


def test_the_section_shows_at_least_two_accounts_with_their_bars_without_scrolling(big_page, wait):
    for first in (2,):
        for title, whole, cut, under in seen(big_page, wait, first):
            assert whole, f"{title} is not whole in sight: the section is too small ({big_page.usage.height()} px)"
            assert not cut and not under, title
    assert big_page.usage.scroll.verticalScrollBar().value() == 0


def test_the_section_is_as_high_as_its_first_accounts_up_to_three_then_it_scrolls(big_page, qapp, wait):
    usage = big_page.usage
    # (the room comes from the page's splitter, no raised minimum: the page's own smallest size stays what it was)
    assert usage.scroll.minimumHeight() == usage_view.SCROLL_MIN
    # (3 accounts' room at most: the fourth is behind the scrollbar, the page's other parts keep theirs)
    assert usage.room_for(3) < usage.room_for(4) and usage.height() < usage.room_for(4)
    assert usage.scroll.verticalScrollBar().maximum() > 0
    assert big_page.split.sizes()[big_page.split.indexOf(usage)] >= usage.room_for(2)


def test_the_age_is_never_under_the_scrollbar_in_german_and_is_whole_in_its_tooltip(big_page, wait):
    i18n.set_language("de")
    big_page.usage.show_data()
    QtWidgets.QApplication.processEvents()
    for title, whole, cut, under in seen(big_page, wait, 4):
        assert not under and not cut, title
    box = big_page.usage.boxes["openai/api/a1b2c3d4"]
    assert "veraltet" in box.age.toolTip() or "veraltet" in box.age.text()
    view = big_page.usage.scroll.viewport()
    assert box.age.mapTo(view, QtCore.QPoint(box.age.width(), 0)).x() <= view.width()


def test_a_taller_page_shows_three_accounts_and_a_narrow_one_cuts_the_age_not_the_page(big_page, qapp, wait):
    big_page.resize(1100, 1500)
    big_page.usage.room_asked = None  # (as when the accounts come: the room is asked for again)
    big_page.usage.make_room()
    for _ in range(5):
        qapp.processEvents()
    assert all(whole for _, whole, _, _ in seen(big_page, wait, 3))
    i18n.set_language("de")
    big_page.usage.show_data()
    big_page.resize(520, 1500)
    for _ in range(5):
        qapp.processEvents()
    view = big_page.usage.scroll.viewport()
    for box in big_page.usage.boxes.values():
        assert box.age.mapTo(view, QtCore.QPoint(box.age.width(), 0)).x() <= view.width() and box.width() <= view.width()
    assert not big_page.usage.scroll.horizontalScrollBar().isVisible()
    stale = big_page.usage.boxes["openai/api/a1b2c3d4"]
    assert "veraltet" in stale.age.toolTip() and stale.age.text().startswith("Stand: vor 5 Std.")


def test_the_indicators_click_gives_the_section_room_for_all_its_accounts(big_page, qapp, wait):
    big_page.resize(1100, 1300)
    qapp.processEvents()
    big_page.split.setSizes([700, 100, 40, 60, 40])  # (the user made it small)
    big_page.show_usage()
    qapp.processEvents()

    usage = big_page.usage
    index = big_page.split.indexOf(usage)
    assert big_page.split.sizes()[index] >= min(usage.room_for(len(usage.boxes)), usage.room_for(3))
    assert all(whole for _, whole, _, _ in seen(big_page, wait, 3))


def test_the_room_follows_the_number_of_accounts_without_a_flicker(big_page, qapp, wait, env):
    usage = big_page.usage
    asked = []
    usage.room_wanted.connect(asked.append)
    stage(env, [CLAUDE])
    usage.feed.refresh()
    assert wait(lambda: len(usage.boxes) == 1)
    qapp.processEvents()
    assert usage.room_for(2) == usage.room_for(1)  # (one account: no more room than its own)
    one = usage.room_ask()
    stage(env, [CLAUDE, CODEX, OPENAI, MELIOUS])
    usage.feed.refresh()
    assert wait(lambda: len(usage.boxes) == 4)
    qapp.processEvents()
    assert usage.room_ask() > one and asked[-1] == usage.room_ask()
    # the same reading again changes nothing: the room is asked for only when the height needed is another
    calls = []
    original = usage.scroll.setMinimumHeight
    usage.scroll.setMinimumHeight = lambda h: (calls.append(h), original(h))
    asked.clear()
    sizes = big_page.split.sizes()
    usage.show_data()
    usage.show_data()
    usage.feed.refresh()
    assert wait(lambda: usage.feed.reads >= 4)
    qapp.processEvents()
    assert calls == [] and asked == [] and big_page.split.sizes() == sizes


# --- the header's indicator -------------------------------------------------------------------------------------------

@pytest.fixture
def indicator(qapp, env):
    shown = usage_view.UsageIndicator(backend.SandboxAI())
    holder = QtWidgets.QWidget()
    layout = QtWidgets.QHBoxLayout(holder)
    layout.addWidget(shown)
    holder.show()
    yield shown
    shown.stop()
    holder.close()
    holder.deleteLater()


def test_the_indicator_is_hidden_without_data_and_shows_the_most_used_window(indicator, env, wait):
    indicator.start()
    assert wait(lambda: indicator.feed.reads >= 1)
    assert indicator.isHidden() and not indicator.has_data
    stage(env, [CLAUDE, OPENAI, MELIOUS])
    indicator.feed.refresh()
    assert wait(lambda: indicator.has_data)
    assert indicator.text == "melious monthly 0 %"
    assert indicator.level == "bad" and not indicator.isHidden()
    tip = indicator.toolTip()
    assert "Usage limits - click to open\n\nClaude plan login - as of 2 min ago" in tip
    assert "  5h: 37 % left - resets in 2 h" in tip and "  weekly: 15 % left" in tip and "OpenAI API key a1b2c3d4" in tip
    assert indicator.accessibleName() == "Usage limit: melious monthly 0 % left"


def test_the_indicator_never_changes_its_size_and_a_failed_read_keeps_what_it_shows(indicator, env, wait):
    stage(env, [CLAUDE])
    size = indicator.size()
    indicator.start()
    assert wait(lambda: indicator.has_data)
    assert indicator.text == "Claude weekly 15 %" and indicator.size() == size == QtCore.QSize(
        usage_view.INDICATOR_WIDTH, size.height())
    stage(env, [{**CLAUDE, "windows": [{**CLAUDE["windows"][0], "used_pct": 30.0}, {**CLAUDE["windows"][1],
                                                                                    "used_pct": 20.0}]}])
    indicator.feed.refresh()
    assert wait(lambda: indicator.text == "Claude 5h 70 %") and indicator.level == "ok" and indicator.size() == size
    indicator.feed.done(indicator.feed.asked, None, RuntimeError("boom"))  # (a read that failed)
    assert indicator.text == "Claude 5h 70 %" and not indicator.isHidden() and indicator.feed.error


def test_an_unchanged_reading_does_not_paint_the_indicator_again(indicator, env, wait, monkeypatch):
    stage(env, [CLAUDE])
    indicator.start()
    assert wait(lambda: indicator.has_data)
    painted = []
    monkeypatch.setattr(usage_view.UsageIndicator, "update", lambda self, *a: painted.append(1))
    indicator.follow()
    indicator.follow()
    assert painted == []


def test_a_click_on_the_indicator_opens_the_usage_section(qapp, env, wait, monkeypatch):
    from sandbox_ai_app import terminal
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    stage(env, [CLAUDE])
    window = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    if window.tray is not None:
        window.tray.hide()
        window.tray = None
    try:
        indicator = window.usage_indicator
        assert indicator.isHidden() and indicator.parent() is not None  # (no data read yet: nothing in the header)
        window.show()  # (a hidden window - in the tray - reads nothing)
        window.start_usage()
        assert wait(lambda: indicator.has_data)
        assert wait(lambda: not indicator.isHidden())
        # in the header's row of buttons, beside the emergency stop, without covering it or any other button
        assert indicator.parent() is window.emergency_button.parent() and indicator.width() == usage_view.INDICATOR_WIDTH
        assert not indicator.geometry().intersects(window.emergency_button.geometry())
        assert indicator.geometry().right() < window.emergency_button.geometry().left()
        shown = []
        monkeypatch.setattr(MonitorPage, "show_usage", lambda self: shown.append(self))
        indicator.click()
        assert window.current_page() == "monitor" and len(shown) == 1
    finally:
        window.shutdown()
