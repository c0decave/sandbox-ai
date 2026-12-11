"""Several windows of the app at once under a real window manager (tests/test_flicker_wm.py says how and why): the main
window, an Operator window, the log window, a note and the video player are tiled together (each gets a share of the
screen, all of them again whenever one comes or goes). While they all stand there, nothing may be resized, moved, shown
or hidden: the tiles are told the minimum size of each (WM_NORMAL_HINTS), and a window that wants more than its tile
fights for it."""
import json
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, ui, widgets  # noqa: E402
from sandbox_ai_app import video_player as P, videos as V  # noqa: E402

from flicker_probe import Probe, describe, fast_timers, spin  # noqa: E402
from test_flicker_wm import REAL, trace  # noqa: E402,F401
from test_operator_window import ops, running  # noqa: E402,F401 - an Operator window of a running sandbox
from test_projects import env, window  # noqa: E402,F401 - shared fixtures
from test_video_player import FakeMedia  # noqa: E402
from test_videos import series  # noqa: E402

pytestmark = [pytest.mark.skipif(not REAL, reason="set SANDBOX_AI_APP_REAL_WM=1 (scripts/flicker_wm.sh)"),
              pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                 reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")]
IDLE_MS = int(os.environ.get("IDLE_MS", "3000"))


def test_windows_tiled_side_by_side_keep_still(ops, monkeypatch, trace, tmp_path):  # noqa: F811
    from sandbox_ai_app import logview, notes
    fast_timers(monkeypatch)
    widgets.fitting_dialogs()
    main = ops
    main.show()
    spin(1500)
    instance = running(ops)
    operator = ops.open_operator(instance)
    spin(1500)
    log = logview.LogWindow()
    log.show()
    spin(1000)
    note = notes.NotesWindow(main, instance)
    note.show()
    spin(1000)
    folder = series(tmp_path / "videos", pages=(("board", 2),))
    catalog = V.catalog([folder], "en")
    player = P.VideoPlayer(V.for_page(catalog, "board"), catalog, media=FakeMedia())
    player.show()
    spin(1500)
    start = len(trace.rows)
    with Probe() as probe:
        spin(IDLE_MS)
    rows = trace.rows[start:]
    found = {}
    shown = (main, operator, log, note, player)
    for each in shown:
        top = probe.top(each, kinds={"Resize", "Move", "Show", "Hide", "WindowStateChange", "WinIdChange",
                                     "PlatformSurface"})
        for kind, number in top.items():
            found[type(each).__name__, f"idle {kind}"] = number
        for (place, kind), number in probe.churn(each, repeats=5).items():
            found[f"{type(each).__name__}: {place}", f"idle {kind}"] = number
    out = os.environ.get("SANDBOX_AI_APP_REAL_WM_OUT")
    if out:
        with open(out, "a") as handle:
            handle.write(json.dumps({"window": "tiled together", "phase": "idle", "counts": {}, "paint": 0,
                                     "layout_all": 0, "churn": {}, "geometry": rows[:24],
                                     "extra": {"sizes": {type(w).__name__: [w.width(), w.height(),
                                                                            w.minimumSizeHint().width()]
                                                         for w in shown}}}) + "\n")
    for each in (player, note, log, operator):
        each.close()
    assert not found, "tiled windows that do not keep still:\n" + describe(found)


def test_a_main_window_in_half_a_screen_follows_no_page_in_size(ops, monkeypatch, trace):  # noqa: F811
    """The main window tiled beside another window (half the screen: 683 px of 1366), gone through every page: its size
    changes once at most (see below)."""
    from PySide6 import QtWidgets
    fast_timers(monkeypatch)
    widgets.fitting_dialogs()
    neighbour = QtWidgets.QWidget()
    neighbour.setWindowTitle("neighbour")
    neighbour.resize(300, 200)
    neighbour.show()
    spin(1000)
    main = ops
    main.show()
    spin(2500)
    found = {}
    sizes = []
    for key, _ in ui.PAGES:
        main.show_page(key, raise_window=False)
        spin(500)
        handle = main.windowHandle().minimumSize()
        sizes.append((key, main.width(), main.height(), handle.width(), handle.height()))
    out = os.environ.get("SANDBOX_AI_APP_REAL_WM_OUT")
    if out:
        with open(out, "a") as stream:
            stream.write(json.dumps({"window": "main window in half a screen", "phase": "pages", "counts": {}, "paint": 0,
                                     "layout_all": 0, "churn": {}, "geometry": [], "extra": {"sizes": sizes}}) + "\n")
    # (The minimum width follows the page - the docks a page shows add to it, 686 to 900 px - and a tiling window manager
    # grows the window to it once and does not make it smaller again: reported in the results file (extra.sizes), not
    # judged. What is judged is a window that goes on changing: its size changing more than once while the pages are
    # gone through.)
    changes = sum(1 for before, after in zip(sizes, sizes[1:]) if before[1:3] != after[1:3])
    if changes > 1:
        found["main window in half a screen", "changes of its size over the pages"] = changes
    neighbour.close()
    assert not found, f"{describe(found)}\n{sizes}"
