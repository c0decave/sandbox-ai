"""What is left, by default (sandbox-ai 0.2.83), in the app: the Monitor page's Usage limits bars and the header's
indicator say how much of a window is left and fill the bar with it; the setting usage_limits "show": "used" (Settings
> Usage limits: Show the share used) turns it back. The colour follows what is left: green, orange at 30 % left or
less, red at 5 % or less - not the warn share, which only says when you are told."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore  # noqa: E402
from sandbox_ai_app import backend, i18n, limits_text, usage_view  # noqa: E402
from sandbox_ai_app.monitor_page import MonitorPage  # noqa: E402

from test_usage_bars_app import CLAUDE, MELIOUS, env, read_done, rows_of, stage  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

NOW = 1_800_000_000.0


def shown_as(env, show):
    path = env / "config" / "sandbox-ai" / "defaults.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "usage_limits": {"show": show}}))


@pytest.fixture
def page(qapp, env):
    stage(env, [CLAUDE, MELIOUS])
    made = MonitorPage(backend.SandboxAI())
    made.resize(1000, 1000)
    made.show()
    yield made
    made.close()
    made.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def test_the_bars_say_and_fill_what_is_left_by_default(page, wait):
    read_done(page, wait)
    claude = page.usage.boxes["anthropic/subscription/login"]
    five, week = rows_of(claude)
    assert five[:3] == ("5h", "37 % left", "ok") and week[:3] == ("weekly", "15 % left", "warn")
    assert [r.bar.share for r in claude.rows[:2]] == [37.0, 15.0]
    assert claude.rows[0].bar.accessibleName() == "5h: 37 % left"
    [melious] = rows_of(page.usage.boxes["llm:melious/api/melious"])
    assert melious[1:3] == ("0 % left", "bad")  # (past the limit: nothing left, never less; red)


def test_the_setting_turns_it_back_to_the_share_used(qapp, env, wait):
    shown_as(env, "used")
    stage(env, [CLAUDE])
    made = MonitorPage(backend.SandboxAI())
    made.show()
    try:
        read_done(made, wait)
        five, week = rows_of(made.usage.boxes["anthropic/subscription/login"])
        assert five[:3] == ("5h", "63 % used", "ok") and week[:3] == ("weekly", "85 % used", "warn")
        assert made.usage.boxes["anthropic/subscription/login"].rows[0].bar.share == 63.0
    finally:
        made.close()


def test_the_words_follow_the_language(page, wait):
    read_done(page, wait)
    i18n.set_language("de")
    page.usage.show_data()
    five, _week = rows_of(page.usage.boxes["anthropic/subscription/login"])
    assert five[1] == "37 % übrig"


@pytest.fixture
def indicator(qapp, env):
    made = usage_view.UsageIndicator(backend.SandboxAI())
    holder = QtWidgets.QWidget()
    QtWidgets.QHBoxLayout(holder).addWidget(made)
    holder.show()
    yield made
    made.stop()
    holder.close()
    holder.deleteLater()


def test_the_indicator_says_what_is_left_of_the_window_most_used(indicator, env, wait):
    stage(env, [CLAUDE])
    indicator.start()
    assert wait(lambda: indicator.has_data)
    assert indicator.text == "Claude weekly 15 %" and indicator.level == "warn"
    assert indicator.accessibleName() == "Usage limit: Claude weekly 15 % left"
    assert "  5h: 37 % left - resets in 2 h" in indicator.toolTip()


def test_the_line_of_a_connection_follows_the_setting():
    account = {"windows": [{"name": "5h", "bucket": "window", "used_pct": 54.0, "resets_at": NOW + 600}]}
    assert limits_text.line(account, NOW).startswith("5h 46% left")
    assert limits_text.line(account, NOW, show="used").startswith("5h 54% used")


def test_the_settings_tab_has_the_switch_and_saves_only_used(qapp, tmp_path, monkeypatch):
    from sandbox_ai_app import settings
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    sai = backend.SandboxAI()
    saved = []
    monkeypatch.setattr(sai, "save_sandbox_default", lambda key, value: saved.append((key, value)))
    monkeypatch.setattr(sai, "llm_endpoints", lambda: [])
    dialog = settings.SettingsDialog(sai)
    switch = dialog.fields["usage_limits_used"]
    assert not switch.isChecked()
    switch.setChecked(True)
    assert saved[-1] == ("usage_limits", {"show": "used"})
    switch.setChecked(False)
    assert saved[-1] == ("usage_limits", None)


def test_the_copied_text_says_what_the_screen_says(qapp, env, wait):
    shown_as(env, "used")
    stage(env, [CLAUDE])
    made = MonitorPage(backend.SandboxAI())
    made.show()
    try:
        read_done(made, wait)
        made.usage.copy_text()
        text = QtWidgets.QApplication.clipboard().text()
        assert "63 % used" in text and "left" not in text
    finally:
        made.close()


@pytest.mark.parametrize("used, left_text, used_text, level", [
    (69.4, "31 %", "69 %", "ok"), (69.5, "31 %", "69 %", "ok"), (69.6, "30 %", "70 %", "warn"),
    (94.4, "6 %", "94 %", "warn"), (94.6, "5 %", "95 %", "bad"), (99.6, "0 %", "100 %", "bad"),
    (112.4, "0 %", "112 %", "bad")])
def test_the_colour_is_decided_on_the_number_shown_whatever_the_host_said(used, left_text, used_text, level):
    # (a host that decides on the unrounded share, or before 0.2.83: its "level" never overrules the number shown)
    row = {"state": "ok", "used_pct": used, "share": min(100.0, used), "level": "ok" if level != "ok" else "bad"}
    assert usage_view.percent_text(row, "left") == left_text and usage_view.percent_text(row, "used") == used_text
    assert usage_view.level_of(row) == level
    account = {"windows": [{"name": "5h", "bucket": "window", "used_pct": used, "resets_at": NOW + 600}]}
    assert limits_text.line(account, NOW, show="left").startswith(f"5h {left_text.replace(' ', '')} left")
    assert limits_text.line(account, NOW, show="used").startswith(f"5h {used_text.replace(' ', '')} used")


def test_a_row_without_a_share_keeps_the_level_of_its_host_or_its_state():
    assert usage_view.level_of({"state": "unknown", "used_pct": None, "level": "muted"}) == "muted"
    assert usage_view.level_of({"state": "reset", "used_pct": 99.0, "share": 99.0, "level": "bad"}) == "muted"
    assert usage_view.level_of({"state": "warn", "used_pct": None}) == "warn"


def test_a_per_minute_bucket_without_a_count_says_the_word_of_the_setting():
    bucket = {"name": "minute", "bucket": "minute", "scope": "tokens", "used_pct": 25.4, "state": "ok", "limit": None,
              "remaining": None, "resets_at": None, "share": 25.4}
    for show, items in (("left", "tokens/min 75 % left"), ("used", "tokens/min 25 % used")):
        model = {"others": [], "buckets": [bucket], "bars": [{}], "credits": None, "show": show}
        assert usage_view.account_lines(model, NOW) == [f"Per minute (refills as it is used): {items}"]


# --- the Connections page's column follows the setting of the host whose records it shows ------------------------------

PLAIN = {"time": "2026-12-11T10:01:00Z", "event": "http", "method": "GET", "status": 200, "url": "https://x.example/"}
RECORD = {"time": "2026-12-11T10:00:00Z", "event": "http", "method": "POST", "status": 200,
          "url": "https://api.anthropic.com/v1/messages",
          "limits": {"windows": [{"name": "5h", "bucket": "window", "used_pct": 54.0, "resets_at": NOW + 600}]}}


def limit_cells(page):
    return [page.table.item(r, 6).text() for r in range(page.table.rowCount())]


def still(monkeypatch):
    """The page reads no logs of its own here: the records the test hands it stay."""
    from sandbox_ai_app import ui
    for name in ("refresh_directories", "load", "refresh_remote_sources"):
        monkeypatch.setattr(ui.ConnectionsPage, name, lambda self, *a, **k: None)


def limits_json(show):
    return json.dumps({"accounts": [], "settings": {"warn": 80, "show": show}})


@pytest.fixture
def connections(qapp, env, monkeypatch):
    from sandbox_ai_app import ui
    still(monkeypatch)
    made = ui.ConnectionsPage(backend.SandboxAI())
    yield made
    made.close()
    made.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def test_the_column_says_left_by_default_and_the_share_used_when_the_setting_is_turned(connections, env, wait):
    connections.apply(("log", 1), [PLAIN, RECORD])
    assert limit_cells(connections)[1].startswith("5h 46% left")
    shown_as(env, "used")
    connections.limits.refresh(user=True)  # (what the window does when the Settings saved usage_limits)
    assert wait(lambda: limit_cells(connections)[1].startswith("5h 54% used"))  # (rows made before are made again)
    shown_as(env, "left")
    connections.limits.refresh(user=True)
    assert wait(lambda: limit_cells(connections)[1].startswith("5h 46% left"))


def test_a_setting_saved_in_the_settings_reaches_the_page_through_the_window(qapp, env, wait, monkeypatch):
    from sandbox_ai_app import terminal
    from sandbox_ai_app.ui import MainWindow
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    still(monkeypatch)
    window = MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    if window.tray is not None:
        window.tray.hide()
        window.tray = None
    try:
        window.show()
        window.show_page("connections")
        page = window.connections
        page.apply(("log", 1), [PLAIN, RECORD])
        assert limit_cells(page)[1].startswith("5h 46% left")
        shown_as(env, "used")
        window.apply_setting("usage_limits")
        assert wait(lambda: limit_cells(page)[1].startswith("5h 54% used"))
    finally:
        window.shutdown()


def test_a_remote_hosts_setting_is_its_own_never_overwritten_by_the_local_settings(connections, env, wait, monkeypatch):
    shown_as(env, "left")  # (this machine's setting)
    shows = {"box": "used", "other": "left"}
    asked = []

    def host_run(host, *args, **kwargs):
        asked.append((host, args))
        return (0, limits_json(shows[host]), "") if args[:2] == ("llm", "limits") else (1, "", "not in this test")
    monkeypatch.setattr(connections.sai, "host_run", host_run)
    current = ["box"]
    monkeypatch.setattr(connections, "host", lambda: current[0])
    connections.show()
    connections.host_changed()
    connections.apply(("log", 1), [PLAIN, RECORD])
    assert wait(lambda: limit_cells(connections)[1].startswith("5h 54% used")), limit_cells(connections)
    assert ("box", ("llm", "limits", "--json")) in asked
    shown_as(env, "left")  # (the local Settings save "left" again: not for the host shown)
    connections.limits.refresh(user=True)
    assert limit_cells(connections)[1].startswith("5h 54% used")
    current[0] = "other"  # (another host: its own setting; what was read of the first is not shown for it)
    connections.host_changed()
    connections.apply(("log", 2), [PLAIN, RECORD])
    assert wait(lambda: limit_cells(connections)[1].startswith("5h 46% left")), limit_cells(connections)
    current[0] = "box"
    connections.host_changed()
    connections.apply(("log", 3), [PLAIN, RECORD])
    assert wait(lambda: limit_cells(connections)[1].startswith("5h 54% used")), limit_cells(connections)


def test_no_module_wide_choice_is_kept_that_a_host_change_could_leave_stale():
    assert not hasattr(limits_text, "SHOW") and not hasattr(limits_text, "set_show")


# --- the header's indicator says the word when it fits, in the width it always has ----------------------------------

def test_the_indicator_says_left_beside_the_number_and_never_changes_its_size(indicator, env, wait):
    stage(env, [CLAUDE])
    size_before = indicator.size()
    indicator.start()
    assert wait(lambda: indicator.has_data)
    assert indicator.size() == size_before
    label, number = indicator.drawn()
    assert number == "15 % left" and label == "Claude weekly"  # (the whole text fits in the 210 px of the default font)
    assert indicator.accessibleName() == "Usage limit: Claude weekly 15 % left"


def test_the_word_goes_before_the_window_name_when_both_do_not_fit(indicator):
    metrics = indicator.fontMetrics()
    indicator.what, indicator.short, indicator.percent, indicator.word = "OpenRouter work weekly", "OpenRouter work", "100 %", "left"
    label, number = indicator.drawn()
    assert number == "100 %"
    assert metrics.horizontalAdvance(label) + metrics.horizontalAdvance(number) + 4 <= indicator.width() - 62
    indicator.what, indicator.short, indicator.percent = "Claude weekly", "Claude", "100 %"  # (weekly with the word: too wide)
    assert indicator.drawn() == ("Claude weekly", "100 %")
    indicator.what, indicator.percent = "Claude 5h", "100 %"
    assert indicator.drawn() == ("Claude 5h", "100 % left")
    indicator.percent = "--"  # (a window that has reset: no word after the dashes)
    assert indicator.drawn() == ("Claude 5h", "--")


def test_the_indicator_says_used_and_in_german_the_word_of_the_language(indicator, env, wait):
    shown_as(env, "used")
    stage(env, [{"provider": "anthropic", "kind": "subscription", "alias": "login",
                 "windows": [{"name": "5h", "bucket": "window", "used_pct": 63.0, "in": 7800}]}])
    indicator.start()
    assert wait(lambda: indicator.has_data)
    assert indicator.drawn() == ("Claude 5h", "63 % used")
    assert indicator.accessibleName() == "Usage limit: Claude 5h 63 % used"
    i18n.set_language("de")
    try:
        indicator.feed.changed.emit()
        label, number = indicator.drawn()
        assert label == "Claude 5h" and number == "63 % " + limits_text.say("used") and indicator.word == limits_text.say("used")
    finally:
        i18n.set_language("en")
