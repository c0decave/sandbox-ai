"""Flicker under a REAL window manager (user 2026-12-10: the windows still flicker; the window manager is spectrwm, a
tiling one). The other flicker tests run offscreen with a stand-in that answers a resize with one fixed size; a real
window manager does more: it re-tiles at every map, answers with ConfigureNotify events of its own, honours or ignores
WM_NORMAL_HINTS (the minimum size a window sets), floats a transient dialog, and moves a window it has tiled.

This module measures on xcb under whatever window manager runs on DISPLAY (scripts/flicker_wm.sh starts Xvfb and
spectrwm, or any other window manager of the human's, and runs it): per top-level window, how often it got Resize,
Move, Show, Hide, WindowStateChange, PlatformSurface, WinIdChange, LayoutRequest and Paint events while it opened
("open": the first 1.5 s) and while nothing happened ("idle": IDLE_MS, 3000 by default), and after each change of a
drop-down, a tick or a tab ("change"). Counts of a window that keeps still are zero when idle; it is a flicker when a
counter grows while idle, or a burst of more than a few resizes or moves comes with nothing that changed the size.

Run only with SANDBOX_AI_APP_REAL_WM=1 (and QT_QPA_PLATFORM=xcb): the results are written as JSON lines to
SANDBOX_AI_APP_REAL_WM_OUT (default: a file in the tests' temp folder) and the table is printed. ONLY=name restricts
the windows measured to those whose name contains it."""
import json
import os
import time

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, notifications, terminal, ui, widgets  # noqa: E402

from flicker_probe import Probe, describe, fast_timers, settle, spin  # noqa: E402
from test_approvals_steady import KINDS  # noqa: E402
from test_dialog_sizes import dialogs  # noqa: E402
from test_flicker import steps_of  # noqa: E402
from test_ui import env, fake_run, ask  # noqa: E402,F401

REAL = os.environ.get("SANDBOX_AI_APP_REAL_WM") == "1"
pytestmark = [
    pytest.mark.skipif(not REAL, reason="set SANDBOX_AI_APP_REAL_WM=1 and QT_QPA_PLATFORM=xcb under a window manager "
                                        "(scripts/flicker_wm.sh)"),
    pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                       reason="set SANDBOX_AI_HOME to a sandbox-ai checkout"),
]
ONLY = os.environ.get("ONLY", "")
IDLE_MS = int(os.environ.get("IDLE_MS", "3000"))
OUT = os.environ.get("SANDBOX_AI_APP_REAL_WM_OUT", "")
Kind = QtCore.QEvent.Type
# What counts as a flicker when it repeats while idle (Paint and UpdateRequest are reported, not judged).
WINDOW_KINDS = ("Resize", "Move", "Show", "Hide", "WindowStateChange", "PlatformSurface", "WinIdChange")
START_MS = int(os.environ.get("START_MS", "14000"))
BURST = 8  # resizes + moves a window may get while it opens or changes (a layout settling, the window manager's tile)


class Trace(QtCore.QObject):
    """The sequence of geometry events of the top-level windows: [(seconds, window name, kind, a, b)] - what the
    window manager answered, in order."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.start = time.monotonic()

    def eventFilter(self, watched, event):  # noqa: N802
        kind = event.type()
        if watched.isWidgetType() and watched.isWindow():
            if kind == Kind.Resize:
                self.rows.append((round(time.monotonic() - self.start, 3), type(watched).__name__, "Resize",
                                  event.size().width(), event.size().height()))
            elif kind == Kind.Move:
                self.rows.append((round(time.monotonic() - self.start, 3), type(watched).__name__, "Move",
                                  event.pos().x(), event.pos().y()))
            elif kind in (Kind.Show, Kind.Hide, Kind.WindowStateChange, Kind.WinIdChange):
                self.rows.append((round(time.monotonic() - self.start, 3), type(watched).__name__,
                                  {Kind.Show: "Show", Kind.Hide: "Hide", Kind.WindowStateChange: "State",
                                   Kind.WinIdChange: "WinId"}[kind], 0, 0))
        return False


def record(what, phase, window, probe, trace_from, trace, found, extra=None):
    """Writes the counts of WINDOW in PHASE and judges them."""
    top = probe.top(window, kinds=set(WINDOW_KINDS) | {"LayoutRequest", "StyleChange"})
    paints = probe.of(window, kinds={"Paint"})
    total_layout = sum(n for (_, k), n in probe.of(window, kinds={"LayoutRequest"}).items())
    churn = probe.churn(window, repeats=5)
    row = {"window": what, "phase": phase, "counts": top, "paint": sum(paints.values()), "layout_all": total_layout,
           "churn": {f"{p} {k}": n for (p, k), n in churn.items()},
           "geometry": [r[1:] for r in trace.rows[trace_from:]][:24], "extra": extra or {}}
    if OUT:
        with open(OUT, "a") as handle:
            handle.write(json.dumps(row) + "\n")
    moves = top.get("Resize", 0) + top.get("Move", 0)
    if phase == "idle":
        for kind in WINDOW_KINDS:
            if top.get(kind):
                found[what, f"idle {kind}"] = top[kind]
        for (place, kind), number in churn.items():
            found[f"{what}: {place}", f"idle {kind}"] = number
    elif moves > BURST:
        found[what, f"{phase}: resizes+moves"] = moves
    return row


def measure_open(what, shown, found, trace, opening, start, steps=True):
    """SHOWN is on (OPENING, a Probe started before it was shown, has counted since START in TRACE's rows): opened
    (1.5 s), idle (IDLE_MS), then its changes."""
    spin(1500)
    record(what, "open", shown, opening, start, trace, found)
    opening.stop()
    settle(300)
    start = len(trace.rows)
    with Probe() as probe:
        spin(IDLE_MS)
        record(what, "idle", shown, probe, start, trace, found)
    if not steps:
        return
    for step, do in steps_of(shown, 4):
        try:
            do()
        except RuntimeError:
            continue
        spin(150)
        start = len(trace.rows)
        with Probe() as probe:
            spin(500)
            row = record(f"{what} / {step}", "change", shown, probe, start, trace, found)
        if any(row["counts"].get(k) for k in ("Resize", "Move")) and row["counts"].get("Resize", 0) + \
                row["counts"].get("Move", 0) > BURST:
            break


def measure_and_reject(what, dialog, found, trace, opening, start):
    """measure_open for a dialog run by exec(), then closed (a dialog the measurement itself closes or deletes is
    reported, not fatal)."""
    try:
        measure_open(what, dialog, found, trace, opening, start)
    except RuntimeError as error:
        found[what, f"went away while measured ({error})"] = 1
    try:
        dialog.reject()
    except RuntimeError:
        pass


def real_look(app):
    """The app as sandbox-ai-app's main() sets it up before the window is made: the fonts and the theme (a style sheet
    on the whole app - widgets measure and lay out differently with it than the tests' bare Qt style does: a flicker that
    the tests did not show came from here)."""
    from sandbox_ai_app import fonts, reading_fonts, theme
    settings = {}
    reading_fonts.register()
    fonts.use(settings, app)
    theme.apply(settings.get("theme", "system"), app)


@pytest.fixture
def trace(qapp):
    real_look(qapp)
    tracer = Trace()
    qapp.installEventFilter(tracer)
    yield tracer
    qapp.removeEventFilter(tracer)


def test_the_platform_is_xcb(qapp):
    assert qapp.platformName() == "xcb", "this module measures under a real window manager: QT_QPA_PLATFORM=xcb"


def test_the_main_window_and_every_page_under_the_window_manager(qapp, env, monkeypatch, trace):  # noqa: F811
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    for number in range(3):
        run = fake_run(env, name=f"claude-abc{number}", session=f"alpha-{number}")
        for index, (_, question) in enumerate(KINDS):
            ask(run, f"q{number}{index}", **question)
    fast_timers(monkeypatch)
    widgets.fitting_dialogs()
    window = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=1000)
    found = {}
    start = len(trace.rows)
    with Probe() as probe:
        window.show()
        spin(2500)
        record("main window", "open", window, probe, start, trace, found)
    for key, _ in ui.PAGES:
        if ONLY and ONLY not in key:
            continue
        with Probe() as probe:
            start = len(trace.rows)
            window.show_page(key, raise_window=False)
            spin(800)
            record(f"page {key}", "open", window, probe, start, trace, found)
        settle(300)
        with Probe() as probe:
            start = len(trace.rows)
            spin(IDLE_MS)
            record(f"page {key}", "idle", window, probe, start, trace, found)
    window.shutdown()
    window.close()
    assert not found, "the main window under the window manager:\n" + describe(found)


def test_the_start_of_the_app_under_the_window_manager(qapp, env, monkeypatch, trace):  # noqa: F811
    """The window as main() makes it (lazy: the first page now, the others one at a time in idle time, the Help's pictures
    made from the live window): its geometry events and the minimum size the window system is told, for START_MS (14 s) -
    a minimum that changes is told to the window manager each time (WM_NORMAL_HINTS), a tiling one resizes the window to
    it."""
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    widgets.fitting_dialogs()
    sheet = qapp.styleSheet()
    qapp.setStyleSheet("")  # (as main() makes it)
    try:
        window = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0, lazy=True)
    finally:
        qapp.setStyleSheet(sheet)
    start, found = len(trace.rows), {}
    with Probe() as probe:
        window.show()
        minimums, end = [], time.monotonic() + START_MS / 1000
        while time.monotonic() < end:
            spin(5)
            handle = window.windowHandle()
            now = (handle.minimumSize().width(), handle.minimumSize().height()) if handle is not None else None
            if not minimums or minimums[-1] != now:
                minimums.append(now)
        row = record("start of the app", "open", window, probe, start, trace, found, extra={"minimums": minimums})
    if len(minimums) > 4:
        found["start of the app", "minimum sizes told to the window system"] = len(minimums)
    window.shutdown()
    window.close()
    assert not found, "the start of the app under the window manager:\n" + describe(found) + f"\n{minimums}"


def test_every_dialog_under_the_window_manager(qapp, env, monkeypatch, trace):  # noqa: F811
    from test_ui import window as window_fixture  # noqa: F401
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    fast_timers(monkeypatch)
    widgets.fitting_dialogs()
    main = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    main.show()
    spin(1000)
    found = {}
    for what, make in dialogs(main):
        if ONLY and ONLY not in what:
            continue
        try:
            dialog = make()
        except Exception as error:  # noqa: BLE001 - a dialog the stand-ins cannot make is reported, not fatal
            found[what, "could not be made"] = 1
            print("COULD NOT MAKE", what, error)
            continue
        modal = isinstance(dialog, QtWidgets.QDialog)
        opening, start = Probe(), len(trace.rows)
        opening.start()
        if modal:  # (as the app runs one: modal, in a nested event loop)
            dialog.setModal(True)
            QtCore.QTimer.singleShot(0, lambda d=dialog, w=what, o=opening, s=start: measure_and_reject(w, d, found, trace,
                                                                                                         o, s))
            dialog.exec()
        else:
            dialog.show()
            measure_open(what, dialog, found, trace, opening, start)
            dialog.close()
        opening.stop()
        try:
            dialog.deleteLater()
        except RuntimeError:  # (deleted when closed: WA_DeleteOnClose)
            pass
        spin(50)
    main.shutdown()
    main.close()
    assert not found, "dialogs under the window manager:\n" + describe(found)


def test_the_other_windows_under_the_window_manager(qapp, env, monkeypatch, trace):  # noqa: F811
    from sandbox_ai_app import applog, logview, notes, video_player
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    fast_timers(monkeypatch)
    widgets.fitting_dialogs()
    main = ui.MainWindow(backend.SandboxAI(), check_updates=False, approvals_interval=0)
    main.show()
    spin(800)
    instance = backend.Instance("session", "local:alpha", "alpha", run="claude-abc", state="running", agent="claude",
                                session="alpha", host="local", record={}, project="/srv/web")
    notifier = notifications.Notifier(main)
    made = [("log window", logview.LogWindow()), ("notes", notes.NotesWindow(main, instance)),
            ("video download", video_player.VideoDownload(main.sai)),
            ("toast", notifier.show("info", "Title", "Some text " * 8, seconds=60, style="themed"))]
    found = {}
    for what, shown in made:
        if shown is None or (ONLY and ONLY not in what):
            continue
        opening, start = Probe(), len(trace.rows)
        opening.start()
        shown.show()
        if what == "log window":
            for number in range(5):
                applog.log("INFO", "flicker", f"line {number}")
                spin(50)
        measure_open(what, shown, found, trace, opening, start, steps=False)
        shown.close()
    main.shutdown()
    main.close()
    assert not found, "other windows under the window manager:\n" + describe(found)
