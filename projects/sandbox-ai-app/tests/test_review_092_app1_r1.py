"""Review 0.2.92, area app1 (desktop app: Sessions, Terminals, start wizard, limits, monitor, hosts, window), round 1:
regression tests of what it found (docs/reviews/092/app1-r1.md)."""
import os
import threading

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, row_work, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the fixtures
from test_sessions_parallel import items_of, select, three_sessions  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_a_read_of_the_page_never_holds_the_rows_buttons(window, monkeypatch, wait):
    """F1: what runs for a start (session parts, read every little while in the background with the page as its
    owner, up to 240 s from a slow host) greyed every row's Rename, History, Copy… and a host's start's Stop, Pause,
    Restart with "A command runs." - no command ran."""
    page = three_sessions(window, monkeypatch)
    assert wait(lambda: len(items_of(page)) == 4 and page.remote_reading is None, 15)
    release = threading.Event()
    monkeypatch.setattr(page.sai, "session_parts", lambda host, target: release.wait(20) and {}, raising=False)
    page.read_components_of("ct1", page.rows[backend.remote_key("ct1", "web")])
    try:
        assert widgets.busy(page)
        select(page, backend.remote_key("ct1", "web"))
        page.update_buttons()
        assert page.stop_button.isEnabled(), page.stop_button.toolTip()
        assert page.session_buttons["pause"].isEnabled(), page.session_buttons["pause"].toolTip()
        select(page, "session:a")
        page.update_buttons()
        assert page.rename_button.isEnabled(), page.rename_button.toolTip()
        assert page.manage_buttons["history"].isEnabled(), page.manage_buttons["history"].toolTip()
    finally:
        release.set()
    assert wait(lambda: not widgets.busy(page), 20)


def test_a_non_row_work_still_holds_the_page(window, monkeypatch, wait):
    """(F1's other side) A command that is no row's (Clean up's removal, a live change: work) still holds the page."""
    page = three_sessions(window, monkeypatch)
    assert wait(lambda: len(items_of(page)) == 4 and page.remote_reading is None, 15)
    release = threading.Event()
    widgets.background(lambda: release.wait(20), owner=page, work=True, timeout=60, done=lambda *_: None)
    try:
        assert row_work.page_busy(page)
        select(page, "session:a")
        page.update_buttons()
        assert not page.rename_button.isEnabled()
    finally:
        release.set()
    assert wait(lambda: not widgets.busy(page), 20)
    assert not row_work.page_busy(page)


def test_limits_not_read_offer_keep_unticked(qapp):
    """F2: the limits of a start of this machine could not be read (LimitsDialog without CURRENT): "Keep for later
    starts" was ticked anyway - for a run without a kept start (a task, --no-keep) `limits RUN ... --keep` refuses
    the whole change ("--keep: nothing to keep them in"): the raise the human asked for was not made. Offered, not
    ticked; known to have a kept start: ticked, as before."""
    from sandbox_ai_app import ui
    dialog = ui.LimitsDialog(None, "claude-abc", current=None, note="not read")
    assert dialog.keep.isEnabled() and not dialog.keep.isChecked() and dialog.keep_value() is False
    dialog.keep.setChecked(True)
    assert dialog.keep_value() is True, "the human may still tick it"
    dialog.deleteLater()
    dialog = ui.LimitsDialog(None, "claude-abc", current={"memory": 8 << 30, "cpus": 2, "pids": None, "keep": True})
    assert dialog.keep.isChecked() and dialog.keep_value() is True
    dialog.deleteLater()
