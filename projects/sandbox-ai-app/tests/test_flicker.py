"""Every window of the app, still while nothing happens (user 2026-12-10: "bitte alle windows in-depth nach flickers
prüfen"). A window that flickers is one that is resized, moved, shown, hidden or laid out again and again without
anyone asking: a size fight with the window manager (tests/test_dialog_wm_fight.py), a timer that refills a table
with the rows it has, a status line that says "Reading…" and the answer at every poll, a scroll bar that comes and
goes, a column that is widened after it was fitted. Measured with tests/flicker_probe.py: an event filter on the
application counts what every widget got (Resize, Move, Show, Hide, LayoutRequest, StyleChange, WinIdChange,
PlatformSurface, ...), the app's own calls that rebuild what is shown are counted (Calls), and the timers that poll run
every 120 ms, so that a few seconds see twenty rounds of every poll.

- the main window, every page of it, with three runs and their questions (the Sessions, Approvals, Connections... pages
  read real data), polled; the window's minimum size does not wander either (a window manager is told it at each
  change);
- every dialog and message box the app makes (test_dialog_sizes.dialogs), under a window manager that gives each the
  size of a tile (WindowManager: the stand-in of test_dialog_wm_fight.py): shown, then idle - no size asked for once
  it has settled, nothing laid out again (in full also after each drop-down, tick, tab and field changed);
- the other windows: the log, the notes, the video download, a toast.

The slow parts - every dialog under three window sizes and every change - run with SANDBOX_AI_APP_FLICKER_FULL=1
(about 25 minutes); ONLY=name restricts a run to the pages or dialogs whose name contains it."""
import os
import time

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, notifications, terminal, ui, widgets  # noqa: E402

from flicker_probe import Calls, Probe, describe, fast_timers, settle, sizes_over, spin, where  # noqa: E402
from test_approvals_steady import KINDS  # noqa: E402
from test_dialog_sizes import dialogs, screens  # noqa: E402,F401 - every dialog of the app, and the screen they are shown on
from test_dialog_wm_fight import WindowManager, window_system  # noqa: E402,F401 - the window manager's stand-in
from test_ui import env, fake_run, ask, window  # noqa: E402,F401 - the isolated home and the window of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

FULL = os.environ.get("SANDBOX_AI_APP_FLICKER_FULL") == "1"
ONLY = os.environ.get("ONLY", "")
TILE = QtCore.QSize(683, 768)  # (half of a 1366 px screen, as high as it)
GIVES = [TILE, QtCore.QSize(520, 380), QtCore.QSize(1000, 700)] if FULL else [TILE]


def wanted(name):
    return not ONLY or ONLY in name


# -- the main window --

def test_every_page_of_the_window_is_still_while_it_polls(qapp, env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    for number in range(3):  # (three runs, each with every kind of question)
        run = fake_run(env, name=f"claude-abc{number}", session=f"alpha-{number}")
        for index, (_, question) in enumerate(KINDS):
            ask(run, f"q{number}{index}", **question)
    fast_timers(monkeypatch)
    calls = Calls(monkeypatch)
    window = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=1000)
    window.resize(1000, 640)
    window.show()
    settle(1500)
    found = {}
    for key, _ in ui.PAGES:
        if not wanted(key):
            continue
        window.show_page(key, raise_window=False)
        settle(800)
        if key == "launch":
            # The answer to what the host has (its VPN profiles, identities, images: sandbox-ai subprocesses, seconds on
            # a slow machine, GitHub CI 0.2.81) fills the four choosers once - the page's data coming, not a flicker:
            # measured after it, as in the data tests (tests/test_flicker_data.py: measure(answered=...)).
            end = time.monotonic() + 60
            while not window.launch.choices_read_at and time.monotonic() < end:
                spin(50)
            assert window.launch.choices_read_at, "the answer to what the host has did not come in 60 s"
            settle(400)
        with Probe() as probe, calls:
            sizes = sizes_over(window, 1300)
        for what, values in sizes.items():
            if what != "size" and len(values) > 2:
                found[key, f"the window's {what} size"] = len(values)  # (a window manager is told each)
        if sizes["size"] != sizes["size"][:1]:
            found[key, "the window's size"] = len(sizes["size"])
        found.update({(f"{key}: {place}", kind): number for (place, kind), number in probe.churn(window).items()})
        found.update({(f"{key}: {place}", method): number for (method, place), number in calls.of(window).items()})
    window.shutdown()
    window.close()
    assert not found, "what repeats while nothing happens:\n" + describe(found)


# -- the dialogs --

def steps_of(dialog, limit):
    """[(what, do)]: what can be changed in DIALOG without doing anything: drop-downs (LIMIT entries each), ticks and
    folds, tabs, fields."""
    found = []
    for combo in dialog.findChildren(QtWidgets.QComboBox):
        if combo.isVisibleTo(dialog) and combo.isEnabled():
            start = combo.currentIndex()
            for index in range(min(combo.count(), limit)):
                found.append((f"{where(combo)[-50:]} -> entry {index}", lambda c=combo, i=index: c.setCurrentIndex(i)))
            found.append((f"{where(combo)[-50:]} back", lambda c=combo, i=start: c.setCurrentIndex(i)))
    for box in dialog.findChildren(QtWidgets.QAbstractButton) + dialog.findChildren(QtWidgets.QGroupBox):
        if box.isCheckable() and box.isVisibleTo(dialog) and box.isEnabled():
            found.append((f"{where(box)[-50:]} toggled", lambda b=box: b.setChecked(not b.isChecked())))
            found.append((f"{where(box)[-50:]} toggled back", lambda b=box: b.setChecked(not b.isChecked())))
    for tabs in dialog.findChildren(QtWidgets.QTabWidget):
        for index in range(tabs.count()):
            found.append((f"tab {index}", lambda t=tabs, i=index: t.setCurrentIndex(i)))
    if FULL:
        for field in dialog.findChildren(QtWidgets.QLineEdit):
            if field.isVisibleTo(dialog) and field.isEnabled() and not field.isReadOnly():
                found.append((f"{where(field)[-50:]} filled", lambda f=field: f.setText("x" * 70)))
                found.append((f"{where(field)[-50:]} emptied", lambda f=field: f.setText("")))
    return found


def built(dialog, seconds=20):
    """DIALOG has made what it makes piece by piece after it is shown: the preset gallery's cards come in batches
    with the event loop between two (preset_gallery.next_batch) - on a busy machine they were still coming when the
    dialog was watched for standing still (full run of 0.2.87: "12 Move preset gallery …/QWidget, 5 LayoutRequest
    …/PresetCard"). A dialog that never stops making them fails here."""
    from sandbox_ai_app import preset_gallery
    if not isinstance(dialog, preset_gallery.PresetGallery):
        return
    deadline = time.monotonic() + seconds
    while getattr(dialog, "queue", None) and time.monotonic() < deadline:
        spin(50)
    assert not getattr(dialog, "queue", None), f"{type(dialog).__name__} is still making its content"
    spin(50)


def test_every_dialog_is_still_under_a_window_manager(window, screens, window_system, monkeypatch):  # noqa: F811
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    fast_timers(monkeypatch)
    found, made = {}, 0
    for what, make in dialogs(window):
        if not wanted(what):
            continue
        for give in GIVES:
            dialog = make()
            made += 1
            dialog.show()
            settle(200)
            built(dialog)
            manager = WindowManager(dialog, give)
            window_system.append(manager)
            spin(60)
            for step, do in steps_of(dialog, 6) if FULL else ():  # (the changes: the slow part)
                try:
                    do()
                except RuntimeError:  # (a part of the dialog went with the change)
                    continue
                spin(100)
                before = len(manager.asked)
                with Probe() as probe:
                    spin(200)
                churn = probe.churn(dialog, repeats=5)
                if len(manager.asked) != before or churn:
                    found[f"{what} on {give.width()}x{give.height()}: {step}", "size asked"] = len(manager.asked) - before
                    found.update({(f"{what}: {place}", kind): number for (place, kind), number in churn.items()})
                    break
            settle(150)
            before = len(manager.asked)
            with Probe() as probe:
                spin(400)
            if len(manager.asked) != before:
                found[f"{what} on {give.width()}x{give.height()}", "size asked when idle"] = \
                    len(manager.asked) - before
            found.update({(f"{what}: {place}", kind): number for (place, kind), number in probe.churn(dialog).items()})
            window_system.clear()
            dialog.close()
            dialog.deleteLater()
    assert made or ONLY, "no dialog"
    assert not found, "dialogs that do not keep still:\n" + describe(found)


# -- the other windows --

def test_the_other_windows_are_still(window, monkeypatch):  # noqa: F811
    """The log window with lines coming in, the notes of a session, the videos' download and a toast."""
    from sandbox_ai_app import applog, logview, notes, video_player
    fast_timers(monkeypatch)
    instance = backend.Instance("session", "local:alpha", "alpha", run="claude-abc", state="running", agent="claude",
                                session="alpha", host="local", record={}, project="/srv/web")
    notifier = notifications.Notifier(window)
    made = [("log window", logview.LogWindow()), ("notes", notes.NotesWindow(window, instance)),
            ("video download", video_player.VideoDownload(window.sai)),
            ("toast", notifier.show("info", "Title", "Some text " * 8, seconds=60, style="themed"))]
    found = {}
    for what, shown in made:
        if shown is None or not wanted(what):
            continue
        shown.show()
        settle(400)
        if what == "log window":  # (a few lines first: it follows the log)
            for number in range(5):
                applog.log("INFO", "flicker", f"line {number}")
                spin(50)
            settle(300)
        with Probe() as probe:
            spin(1200)
        found.update({(f"{what}: {place}", kind): number for (place, kind), number in probe.churn(shown).items()})
        shown.close()
    assert not found, "windows that do not keep still:\n" + describe(found)
