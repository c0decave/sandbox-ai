"""The properties of every kind of Board part open big enough and centred (todos 2026-11-26, again: "property fenster
der items müssen immer groß genug gestartet werden das alles sichtbar ist und immer auch zentriert" - the earlier fix,
MainWindow.fit_inspector, checked for EVERY kind; a new kind is checked by itself, B.KINDS). For each kind, in English
and German, with the theme's font and with the largest reading font: floating, the panel opens centred over the
window, as big as its rows need (within the screen), no text cut, no scroll bar while the screen has room; More
options opened makes it grow the same way; docked at the side, it is as wide as its rows need (within its share of the
window) and nothing is cut sideways."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QRect  # noqa: E402

from sandbox_ai_app import backend, dock_fold, i18n  # noqa: E402
from sandbox_ai_app import board as B  # noqa: E402

from test_board_todos import inspect, projects, window  # noqa: E402,F401 - the window of the Board's tests
from test_dialog_changes import looks  # noqa: E402,F401 - the theme's font or the largest reading font
from test_layout import clipped  # noqa: E402
from test_pages_follow_host import isolated, sai, wait_for  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

CENTRED = 4  # px
# English and German with both fonts; Polish with the largest (its words a little longer than German's) and Finnish
# (the longest) with both - every kind passed in both languages with both fonts on 2026-11-26 (about 12 s a run).
RUNS = [(language, font) for language in ("en", "de") for font in ("usual", "largest")] + \
    [("pl", "largest"), ("fi", "usual"), ("fi", "largest")]
ROOM = 8  # px: a panel this much smaller than the most the screen gives it has room: its rows must not scroll


def settled(qapp):
    wait_for(qapp, lambda: False, 0.3)


def floating_problems(window, kind):
    """What is wrong with the floating properties of KIND as they are shown now: [text]."""
    board, dock = window.board, window.docks["inspector"]
    found = [f"cut: {item}" for item in clipped(board.side)]
    screen = dock.screen().availableGeometry()
    cap = (int(screen.width() * dock_fold.SCREEN_SHARE), int(screen.height() * dock_fold.SCREEN_SHARE))
    need = dock_fold.content_size(dock)
    if dock.width() < min(need.width(), cap[0]) - 2 or dock.height() < min(need.height(), cap[1]) - 2:
        found.append(f"{dock.width()}x{dock.height()}, its rows need {need.width()}x{need.height()}")
    if not screen.contains(dock.geometry()):
        found.append(f"at {dock.geometry()}, beyond the screen {screen}")
    bars = board.inspector_scroll.verticalScrollBar(), board.inspector_scroll.horizontalScrollBar()
    if bars[0].isVisible() and dock.height() < cap[1] - ROOM:
        found.append(f"its rows scroll at {dock.height()} px high, the screen gives it {cap[1]}")  # (90%)
    if bars[1].isVisible() and dock.width() < cap[0] - ROOM:
        found.append(f"its rows scroll sideways at {dock.width()} px wide, the screen gives it {cap[0]}")
    return [f"{kind} floating: {item}" for item in found]


@pytest.mark.parametrize("language, font", RUNS)
def test_the_floating_properties_of_every_kind_open_centred_and_big_enough(qapp, window, looks, language, font):
    """Each kind of part in turn, its properties' panel closed before: opened floating, centred over the window and
    as big as its rows need; More options opened and folded again: it grows for them and stays inside the screen."""
    i18n.set_language(language)
    looks("light", font)
    board, dock = window.board, window.docks["inspector"]
    window.setGeometry(40, 30, 700, 560)  # (inside the offscreen screen: there is room to centre a panel over it)
    window.show_page("board")
    dock.setFloating(True)
    found = []
    for kind in B.KINDS:
        dock.setGeometry(QRect(5, 5, 200, 150))  # where and how small it was left
        window.closed_docks.add("inspector")
        window.update_docks()
        settled(qapp)
        inspect(qapp, board, kind)
        settled(qapp)
        if not (dock.isVisible() and dock.isFloating()):
            found.append(f"{kind}: its properties did not open floating")
            continue
        found += floating_problems(window, kind)
        screen = dock.screen().availableGeometry()
        wanted = dock_fold.float_geometry(dock.size(), dock.size(), window.frameGeometry(), screen)
        if (dock.geometry().center() - wanted.center()).manhattanLength() > CENTRED:
            found.append(f"{kind} floating: at {dock.geometry()}, not centred over the window {window.frameGeometry()} "
                         f"(as far as the screen {screen} lets it: {wanted})")
        header = board.more_header
        if header is not None and header.isVisible():
            for opened in (not header.isChecked(), header.isChecked()):
                header.setChecked(opened)
                settled(qapp)
                found += [f"{item} (More options {'opened' if opened else 'folded'})"
                          for item in floating_problems(window, kind)]
    assert found == [], "\n".join(found)


@pytest.mark.parametrize("language, font", RUNS)
def test_the_docked_properties_of_every_kind_show_their_rows_whole(qapp, window, looks, language, font):
    """Each kind of part in turn, docked at the side: as wide as its rows need (at most dock_fold.DOCK_SHARE of the
    window), nothing cut, no row scrolled sideways."""
    i18n.set_language(language)
    looks("light", font)
    board, dock = window.board, window.docks["inspector"]
    window.show_page("board")
    found = []
    for kind in B.KINDS:
        inspect(qapp, board, kind)
        settled(qapp)
        cap = int(window.workspace.width() * dock_fold.DOCK_SHARE)
        # (rows read in the background - an MCP server's variables from its catalog, a list of hosts - size the panel
        # again when they come: the panel is given the time they take, a few seconds on a busy machine)
        wait_for(qapp, lambda: dock.width() >= min(dock_fold.least_width(dock), cap) - 2, 5)
        if dock.width() < min(dock_fold.least_width(dock), cap) - 2:
            found.append(f"{kind} docked: {dock.width()} px wide, its rows need {dock_fold.least_width(dock)}")
        if board.inspector_scroll.horizontalScrollBar().isVisible() and dock.width() < cap - ROOM:
            found.append(f"{kind} docked: its rows scroll sideways at {dock.width()} px, it may take {cap}")
        found += [f"{kind} docked: cut: {item}" for item in clipped(board.side)
                  if dock.width() < cap - ROOM]
    assert found == [], "\n".join(found)
