"""The sandbox's browser larger, maximised, always in its frame (the user, 2026-11-28: "vergrößern oder z.b. sogar
maximieren in der app aber immernoch mit rahmen, damit man sieht das man in der ai sandbox ist"), offscreen:

- the frame and its title strip ("AI sandbox NAME: its browser (KIND)", behind Tor, who controls it, Restore) are the
  app's, outside the area the display is painted in - at every size, maximised too; the strip elides, never clips;
  its colours have contrast in every theme;
- Maximise (the button, Shift+F11 - which the browser never gets -, the right click) fills the app's window in a tab
  and the Operator's window in its pane, its place held, and Restore puts it back where it was; in a window of its own
  the window is maximised or full screen;
- the right click on the bar and the strip has the buttons' commands; on the display it is the browser's;
- Display size asks the display itself for a size (fit to the view, or a fixed one) through the VNC folder, kept per
  session; a display that cannot change says why."""
import json
import os
from pathlib import Path
import struct

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QEvent, QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QContextMenuEvent, QKeyEvent  # noqa: E402

from sandbox_ai_app import theme, vnc_view as V, widgets  # noqa: E402

from test_browser_view import handshake  # noqa: E402


def connected(panel, width=1280, height=800):
    """PANEL's client as if its x11vnc answered (WIDTH x HEIGHT); what it sends is kept in panel.sent."""
    client = panel.client
    panel.sent = []
    client.send = panel.sent.append
    client.parser, client.buffer = client.protocol(), bytearray()
    client.need, client.dead = next(client.parser), False
    handshake(client, width, height)
    return panel


def folder_with_state(tmp_path, size=(1280, 800), resizable=True, why=None):
    folder = tmp_path / "run.browser-vnc"
    folder.mkdir(mode=0o700, exist_ok=True)
    (folder / V.DISPLAY_STATE).write_text(json.dumps({"size": list(size), "max": [2560, 1600], "min": [640, 480],
                                                      "resizable": resizable, "why": why}))
    return folder


@pytest.fixture(autouse=True)
def fresh_sizes():
    V._sizes.clear()
    yield
    V._sizes.clear()


def test_the_frame_says_what_this_is_and_who_controls_it(qapp, tmp_path):
    panel = V.BrowserPanel("Browser: api", tmp_path / "none" / "vnc.sock", "both", kind="chromium", name="api")
    assert panel.frame_text() == "AI sandbox api: its browser (Chromium) · for you and the agent"
    assert not panel.tor_badge.isVisibleTo(panel) and not panel.restore.isVisibleTo(panel)
    tor = V.BrowserPanel("Browser: web", tmp_path / "none" / "vnc.sock", tor="firefox", kind="firefox", name="web")
    assert tor.frame_text() == "AI sandbox web: its browser (Firefox ESR) · behind Tor · for you only"
    assert tor.tor_badge.isVisibleTo(tor)
    panel.name = "api-2"  # (renamed: the frame follows)
    assert panel.frame_text().startswith("AI sandbox api-2: its browser")


@pytest.mark.parametrize("size", [(1200, 800), (420, 300)])
def test_the_strip_and_the_frame_lie_outside_the_display(qapp, tmp_path, size):
    """The display is painted only inside the view's rectangle (VncView.paintEvent); the strip and the frame are the
    panel's own, around it: no page can draw over them. At a small size the title elides (never clips)."""
    from test_layout import clipped
    window = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(window)
    panel = V.BrowserPanel("Browser: api", tmp_path / "none" / "vnc.sock", tor="chromium", kind="chromium",
                           name="a-sandbox-with-a-rather-long-name-indeed")
    layout.addWidget(panel)
    window.resize(*size)
    window.show()
    qapp.processEvents()
    view, strip = panel.view.geometry(), panel.strip.geometry()
    inner = panel.rect().adjusted(V.FRAME, V.FRAME, -V.FRAME, -V.FRAME)
    assert inner.contains(strip) and not view.intersects(strip) and strip.bottom() < view.top()
    assert not view.intersects(QRect(0, 0, panel.width(), V.FRAME)), "the frame's top is not the display's"
    if size[1] >= 600:
        assert inner.contains(view)
    # the ring is drawn above every child (the display too), over the whole edge, and takes no mouse
    assert panel.children()[-1] is panel.ring or panel.ring.isVisible()
    assert panel.ring.geometry() == panel.rect() and panel.ring.testAttribute(
        Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    order = [child for child in panel.children() if isinstance(child, QtWidgets.QWidget)]
    assert order.index(panel.ring) > order.index(panel.view), "above the display"
    mask = panel.ring.mask()
    assert mask.contains(QPoint(1, 1)) and mask.contains(QPoint(panel.width() - 2, panel.height() - 2))
    assert not mask.contains(panel.view.geometry().center()), "see-through inside: the display shows"
    assert not clipped(panel.strip), clipped(panel.strip)
    window.close()


def test_its_colours_have_contrast_in_every_theme(qapp):
    old = theme._current
    try:
        for name in theme.THEMES_DATA:
            theme._current = name
            colors = theme.colors()
            frame, background, text = V.frame_colours()
            assert theme.contrast(frame, colors["window"]) >= 3, (name, frame)
            assert theme.contrast(text, background) >= 4.5, (name, text, background)
            assert frame != V.TOR_MARK, "behind Tor its marking differs from the frame"
    finally:
        theme._current = old  # (no theme left on)


def key(kind, code, modifiers=Qt.KeyboardModifier.NoModifier):
    return QKeyEvent(kind, code, modifiers, "")


def test_maximise_in_a_tab_fills_the_apps_window_and_restore_puts_it_back(qapp, tmp_path):
    window = QtWidgets.QMainWindow()
    tabs = QtWidgets.QTabWidget()
    window.setCentralWidget(tabs)
    tabs.addTab(QtWidgets.QLabel("terminal"), "api")
    panel = connected(V.BrowserPanel("Browser: api", tmp_path / "none" / "vnc.sock", kind="chromium", name="api"))
    tabs.addTab(panel, "Browser: api")
    tabs.setCurrentIndex(1)
    window.resize(1000, 700)
    window.show()
    qapp.processEvents()
    panel.maximise.click()
    qapp.processEvents()
    assert panel.maximised() and panel.overlay.geometry() == window.rect()
    assert panel.window() is window and panel.parentWidget() is panel.overlay
    assert isinstance(tabs.widget(1), V.MaximisedPlace) and V.panel_of(tabs.widget(1)) is panel
    assert tabs.count() == 2 and tabs.tabText(1) == "Browser: api"
    assert panel.maximise.text() == "Restore" and panel.restore.isVisibleTo(panel), "Restore in the frame's strip"
    window.resize(1200, 800)
    qapp.processEvents()
    assert panel.overlay.geometry() == window.rect(), "it follows the window"
    panel.sent.clear()
    QtWidgets.QApplication.sendEvent(panel.view, key(QEvent.Type.KeyPress, Qt.Key.Key_F11,
                                                     Qt.KeyboardModifier.ShiftModifier))
    qapp.processEvents()
    assert not panel.maximised() and tabs.widget(1) is panel and tabs.indexOf(panel) == 1
    assert not panel.sent, "Shift+F11 is the app's: the browser never gets it"
    QtWidgets.QApplication.sendEvent(panel.view, key(QEvent.Type.KeyPress, Qt.Key.Key_F11))
    assert panel.sent and not panel.maximised(), "F11 alone is the page's"
    window.close()


def test_maximise_in_the_operators_pane_keeps_its_layout(qapp, tmp_path):
    window = QtWidgets.QWidget()
    outer = QtWidgets.QHBoxLayout(window)
    splitter = QtWidgets.QSplitter()
    outer.addWidget(splitter)
    other, pane = QtWidgets.QLabel("its terminal"), QtWidgets.QWidget()
    inside = QtWidgets.QVBoxLayout(pane)
    panel = connected(V.BrowserPanel("Browser: api", tmp_path / "none" / "vnc.sock", kind="firefox", name="api"))
    inside.addWidget(QtWidgets.QLabel("note"))
    inside.addWidget(panel, 1)
    splitter.addWidget(other)
    splitter.addWidget(pane)
    window.resize(1000, 600)
    window.show()
    qapp.processEvents()
    splitter.setSizes([300, 700])
    qapp.processEvents()
    sizes = splitter.sizes()
    panel.toggle_maximised()
    qapp.processEvents()
    assert panel.overlay.geometry() == window.rect() and inside.indexOf(panel.place) == 1
    panel.toggle_maximised()
    qapp.processEvents()
    assert inside.indexOf(panel) == 1 and splitter.sizes() == sizes, "the saved layout is not changed"
    assert other.isVisible() and panel.isVisible()
    panel.toggle_maximised()
    panel.shutdown()  # (the pane closes while it is maximised: back in its place first)
    assert panel.place is None and inside.indexOf(panel) == 1
    window.close()


def test_in_a_window_of_its_own_maximised_and_full_screen(qapp, tmp_path):
    window = V.BrowserWindow("Browser of api", tmp_path / "none" / "vnc.sock", kind="chromium", name="api")
    window.show()
    qapp.processEvents()
    keys = [entry[0] for entry in window.commands() if entry]
    assert keys[:2] == ["maximise", "full-screen"]
    window.toggle_maximised()
    qapp.processEvents()
    assert window.isMaximized() and window.maximise.text() == "Restore"
    window.toggle_maximised()
    qapp.processEvents()
    assert not window.isMaximized()
    window.toggle_full_screen()
    qapp.processEvents()
    assert window.isFullScreen() and window.frame_text().startswith("AI sandbox api"), "framed in full screen too"
    window.toggle_full_screen()
    window.close()


def test_the_right_click_has_the_buttons_commands_and_on_the_display_is_the_browsers(qapp, tmp_path, monkeypatch):
    panel = V.BrowserPanel("Browser: api", tmp_path / "none" / "vnc.sock", kind="chromium", name="api")
    keys = [entry[0] for entry in panel.commands() if entry]
    assert keys == ["maximise", "fit", *(f"{w}x{h}" for w, h in V.DISPLAY_SIZES), "other", "share", "reconnect"]
    shown = []
    monkeypatch.setattr(widgets, "exec_dropped", lambda menu, *args: shown.append(
        [a.text() for a in menu.actions() if a.text()]))
    QtWidgets.QApplication.sendEvent(panel.bar, QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), QPoint(5, 5)))
    QtWidgets.QApplication.sendEvent(panel.strip, QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), QPoint(5, 5)))
    assert len(shown) == 2 and shown[0][:2] == ["Maximize", "Fit the display to the view"]
    assert "Share the clipboard" in shown[0] and "Reconnect" in shown[0]
    QtWidgets.QApplication.sendEvent(panel.view, QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), QPoint(5, 5)))
    assert len(shown) == 2, "a right click on the display is the browser's (sent to it), no menu of the app's"


def test_display_size_asks_the_display_itself_and_is_kept_per_session(qapp, tmp_path):
    folder = folder_with_state(tmp_path)
    panel = connected(V.BrowserPanel("Browser: api", folder / "vnc.sock", kind="chromium", name="api"))
    panel.instance_key = "session:api"
    commands = {entry[0]: entry for entry in panel.size_commands()}
    assert all(entry[2] for entry in commands.values()), "resizable: every size offered"
    commands["1600x1000"][5]()
    request = folder / V.SIZE_REQUEST
    assert request.read_text() == "1600x1000\n" and (request.stat().st_mode & 0o777) == 0o600
    assert V.saved_sizes() == {"session:api": "1600x1000"}
    again = connected(V.BrowserPanel("Browser: api", folder / "vnc.sock", kind="chromium", name="api"))
    again.instance_key = "session:api"
    assert again.size_choice() == (1600, 1000), "the next view of the session takes it"
    request.unlink()
    panel.client.feed(b"\x00\x00\x00\x01" + struct.pack(">HHHHi", 0, 0, 1600, 1000, -223))  # DesktopSize
    assert panel.client.image.width() == 1600 and "1600×1000" in panel.status.text()
    assert panel.size_asked is None, "shown: nothing waits for it any more"


def test_fit_asks_for_the_views_size_in_its_pixels_within_the_bounds(qapp, tmp_path):
    folder = folder_with_state(tmp_path)
    panel = connected(V.BrowserPanel("Browser: api", folder / "vnc.sock", kind="chromium", name="api"))
    panel.resize(1100, 800)
    panel.show()
    qapp.processEvents()
    panel.choose_size("fit")
    ratio = panel.view.devicePixelRatioF()
    wanted = V.bounded(panel.view.width() * ratio, panel.view.height() * ratio)
    assert (folder / V.SIZE_REQUEST).read_text() == f"{wanted[0]}x{wanted[1]}\n"
    assert V.bounded(100, 100) == (640, 480) and V.bounded(5000, 3000) == (2560, 1600)
    (folder / V.SIZE_REQUEST).unlink()
    panel.resize(900, 700)
    qapp.processEvents()
    assert panel.fit_timer.isActive(), "the view's new size: the display follows once it settles"
    panel.close()


def test_a_display_that_cannot_change_says_why(qapp, tmp_path, monkeypatch):
    older = tmp_path / "older"
    older.mkdir(mode=0o700)
    panel = connected(V.BrowserPanel("Browser: api", older / "vnc.sock", kind="chromium", name="api"))
    _key, _text, enabled, _checked, why, _call = panel.size_commands()[0]
    # (dead-end round R07: offered - a click starts its browser again, asked first, then the size is taken)
    assert enabled and "started by an older sandbox-ai" in why and widgets.FIX_HINT() in why
    started = []
    monkeypatch.setattr(panel, "start_again", lambda asked=False: started.append(asked))
    panel.choose_size((1600, 1000))
    assert not (older / V.SIZE_REQUEST).exists(), "nothing asked of a runtime that cannot take it"
    assert started == [False] and panel.size_choice() == (1600, 1000), "its browser started again (asked there)"
    fixed = folder_with_state(tmp_path, resizable=False, why="its X server did not take 1280x800: no RandR")
    panel = connected(V.BrowserPanel("Browser: api", fixed / "vnc.sock", kind="chromium", name="api"))
    assert "no RandR" in panel.size_commands()[1][4]


def test_the_app_and_the_launcher_name_the_same_files_and_bounds():
    import importlib.util
    home = Path(os.environ.get("SANDBOX_AI_HOME") or Path(__file__).resolve().parents[3])
    spec = importlib.util.spec_from_file_location("browser_for_frame_test", home / "sandbox" / "browser.py")
    browser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(browser)
    assert (V.SIZE_REQUEST, V.DISPLAY_STATE) == (browser.SIZE_REQUEST, browser.DISPLAY_STATE)
    assert (V.MIN_DISPLAY, V.MAX_DISPLAY, V.DISPLAY_SIZES) == (browser.MIN_SCREEN, browser.MAX_SCREEN, browser.SIZES)


def test_the_note_says_where_127_0_0_1_is(qapp, tmp_path):
    """The user (2026-11-28): "ich habe einen browser gestartet der aber unter 127.0.0.1:8000 direkt zugriff auf cairn
    hat ... was ist da los?" - the browser's note says what it opens on and that 127.0.0.1 there is the sandbox's own
    loopback, never your machine's - except the host ports released, named."""
    record = {"browser": {"kind": "chromium", "control": "human", "vnc": str(tmp_path / "r.browser-vnc" / "vnc.sock"),
                          "opens": {"page": "cairn", "url": "http://127.0.0.1:8000/"}, "host_ports": [5037, 3080]}}
    browser = V.browser_record(type("Instance", (), {"record": record})())
    assert browser["where"] == {"opens": "cairn", "address": "127.0.0.1:8000", "host_ports": [3080, 5037]}
    panel = V.BrowserPanel("Browser: api", tmp_path / "none" / "vnc.sock", kind="chromium", name="api",
                           where=browser["where"])
    note = panel.note.text()
    assert "It opens on Cairn's board (127.0.0.1:8000 is this sandbox, not your machine)." in note
    assert "127.0.0.1 in this browser is the sandbox's own loopback" in note and "never your machine's" in note
    assert "Except the ports released to your machine's loopback: 3080, 5037 (--allow-host-port)." in note
    plain = V.BrowserPanel("Browser: api", tmp_path / "none" / "vnc.sock", kind="chromium", name="api")
    assert "own loopback" in plain.note.text() and "opens on" not in plain.note.text() and "Except" not in \
        plain.note.text()
    forged = V.where_of({"opens": {"page": "cairn", "url": "https://evil.example/"}, "host_ports": ["x", 70000]})
    assert forged == {"opens": None, "address": None, "host_ports": []}, "only the sandbox's loopback is named"


def test_other_size_is_typed_checked_against_the_bounds_and_asked(qapp, tmp_path, monkeypatch):
    """The user (2026-11-29): "Resolution should be settable": beside the common sizes and "fit to the view", any size
    within the display's bounds is typed (Other size…) - kept per session, asked of the running display."""
    from PySide6.QtWidgets import QInputDialog
    folder = folder_with_state(tmp_path)
    panel = connected(V.BrowserPanel("Browser: api", folder / "vnc.sock", kind="chromium", name="api"))
    panel.instance_key = "session:api"
    assert [key for key, *_ in panel.size_commands()][-1] == "other"
    assert (1024, 768) in V.DISPLAY_SIZES and (2560, 1440) in V.DISPLAY_SIZES
    answers = iter([("1440 × 900", True), ("99999x5", True), ("nonsense", True), ("1500x900", False)])
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: next(answers)))
    other = {entry[0]: entry for entry in panel.size_commands()}["other"]
    assert other[2] and other[5]()
    assert (folder / V.SIZE_REQUEST).read_text() == "1440x900\n" and V.saved_sizes() == {"session:api": "1440x900"}
    assert {entry[0]: entry for entry in panel.size_commands()}["other"][3], "checked: it is the size chosen"
    (folder / V.SIZE_REQUEST).unlink()
    assert not panel.ask_size() and "Not a size the display can have" in panel.status.text()
    assert not panel.ask_size() and not panel.ask_size()
    assert not (folder / V.SIZE_REQUEST).exists() and V.saved_sizes() == {"session:api": "1440x900"}
    assert V.parse_size("1600x1000") == (1600, 1000) and V.parse_size("640x479") is None
    assert V.parse_size("2561x1600") is None and V.parse_size("1600") is None and V.parse_size("ax1") is None
