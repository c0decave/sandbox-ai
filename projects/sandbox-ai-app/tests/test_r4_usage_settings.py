"""Usage limits: "allow … in Settings > Usage limits first" is a click (dead-end audit r4 P10): Poll now opens that
setting for the host shown, the status lines that name it carry its button, and the limits are read again after."""
import html
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

from sandbox_ai_app import backend, widgets  # noqa: E402
from sandbox_ai_app.monitor_page import MonitorPage  # noqa: E402
from test_usage_bars_app import env, page, read_done  # noqa: E402,F401 - the fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def opened(usage, monkeypatch):
    """The Settings USAGE opens, recorded instead of shown: [(host, tab)]."""
    seen = []
    monkeypatch.setattr(usage, "open_usage_settings", lambda host: seen.append(host))
    usage.show_data()  # (the section in the app's window, where the Settings can be opened)
    return seen


def test_poll_now_with_nothing_allowed_opens_the_setting_and_reads_again(page, wait, monkeypatch):  # noqa: F811
    read_done(page, wait)
    usage = page.usage
    seen = opened(usage, monkeypatch)
    button = usage.poll_button
    assert button.isEnabled() and widgets.fix_of(button) is not None, "a click fixes it: never greyed with a pointer"
    tip = html.unescape(button.toolTip())
    assert "Nothing is allowed to be asked yet" in tip and widgets.FIX_HINT() in tip
    polls, reads = [], usage.feed.reads
    monkeypatch.setattr(usage.feed, "poll", lambda: polls.append(1))
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(lambda: seen == ["local"]) and polls == [], "the setting, not a poll of nothing"
    assert wait(lambda: usage.feed.reads > reads), "what was allowed there is read"


def test_the_setting_opened_is_the_usage_limits_tab_of_the_host_shown(page, wait, monkeypatch):  # noqa: F811
    read_done(page, wait)
    usage = page.usage
    calls = []

    class Window:
        def open_settings(self, **where):
            calls.append(where)
    monkeypatch.setattr(usage, "window", lambda: Window())
    usage.open_usage_settings("local")
    assert calls == [{"tab": "Usage limits"}]
    usage.open_usage_settings("h1")
    assert calls[-1] == {"tab": "Usage limits", "host": "h1"}


def test_while_reading_or_too_old_the_button_is_plainly_greyed(page, wait):  # noqa: F811
    read_done(page, wait)
    usage = page.usage
    usage.feed.data = None
    usage.show_buttons()
    assert not usage.poll_button.isEnabled() and widgets.fix_of(usage.poll_button) is None


def test_the_empty_sections_line_has_the_settings_button(qapp, env, wait, monkeypatch):  # noqa: F811
    shown = MonitorPage(backend.SandboxAI())
    shown.resize(1000, 1000)
    shown.show()
    try:
        assert wait(lambda: shown.usage.feed.reads >= 1)
        seen = opened(shown.usage, monkeypatch)
        assert "Settings > Usage limits" in shown.usage.status.text()
        buttons = [b for b in shown.usage.findChildren(QPushButton, "own_fix_button") if not b.isHidden()]
        assert len(buttons) == 1 and "Usage limits" in buttons[0].text()
        buttons[0].click()
        assert seen == ["local"]
    finally:
        shown.close()


def test_a_server_waiting_for_polling_has_the_settings_button(page, wait, monkeypatch):  # noqa: F811
    read_done(page, wait)
    usage = page.usage
    seen = opened(usage, monkeypatch)
    usage.feed.data["servers"] = [{"name": "orr", "url": "https://openrouter.ai/api/v1"}]
    usage.show_data()
    assert "allow polling for it in Settings > Usage limits" in usage.waiting.text()
    buttons = [b for b in usage.findChildren(QPushButton, "own_fix_button") if not b.isHidden()]
    assert buttons, "the line's button"
    buttons[0].click()
    assert seen == ["local"]
    usage.feed.data["servers"] = [{"name": "oa", "url": "https://api.openai.com/v1"}]
    usage.show_data()
    assert "Settings" not in usage.waiting.text()
    assert not [b for b in usage.findChildren(QPushButton, "own_fix_button") if not b.isHidden()]
