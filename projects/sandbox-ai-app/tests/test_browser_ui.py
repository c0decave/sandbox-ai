"""The sandbox's browser view (vnc_view.BrowserPanel) as the human uses it: Reconnect that shows it works, a link and an
owner said by icons (their words on hover) instead of lines of words, the display's size chosen. A display faked by its
Unix socket (a server speaking RFB as x11vnc does), the panel is the real one."""
import os
from pathlib import Path
import shutil
import socket
import tempfile
import threading

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import button_icons, vnc_view as V  # noqa: E402
from test_live_regressions_browser import FakeDisplay  # noqa: E402


@pytest.fixture
def folder():
    made = Path(tempfile.mkdtemp(prefix="sai-ui-")) / "run.browser-vnc"
    yield made
    shutil.rmtree(made.parent, ignore_errors=True)


@pytest.fixture
def panels():
    made = []

    def make(path, **kwargs):
        made.append(V.BrowserPanel("Browser: web", path, **kwargs))
        return made[-1]
    yield make
    for panel in made:
        panel.shutdown()


class SilentDisplay:
    """A display that takes the connection and never says a word (a hung x11vnc)."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path.parent.chmod(0o700)
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(str(self.path))
        self.server.listen(4)
        self.held = []
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                self.held.append(self.server.accept()[0])
            except OSError:
                return

    def close(self):
        self.server.close()
        for connection in self.held:
            connection.close()


def test_connected_says_nothing_in_words_its_icon_says_it_on_hover(qapp, wait, folder, panels):
    """The user (2026-11-29): lines like "Verbunden ... nur Sie steuern diesen Browser" only cost space - an icon says
    it on hover: human, human and AI, only the AI."""
    server = FakeDisplay(folder / "vnc.sock", 1280, 800)
    try:
        for control, words in (("human", "Only you drive"), ("both", "You and the agent drive"),
                               ("agent", "The agent drives")):
            panel = panels(folder / "vnc.sock", control=control)
            assert wait(lambda: panel.client.ready and "Connected" in panel.status.text(), 10)
            assert not panel.status.isVisibleTo(panel), "no line of words for a link that works"
            assert not panel.note.text().startswith(words), "who controls it is not repeated in a line"
            assert words in panel.who.toolTip() and words in panel.strip.toolTip()
            assert panel.who.pixmap() is not None and not panel.who.pixmap().isNull()
            assert "Connected: 1280×800" in panel.link.toolTip()
            assert panel.link_state == V.LINK_OK
    finally:
        server.close()


def test_the_three_control_icons_and_the_link_icons_are_drawn_in_every_theme(qapp):
    from sandbox_ai_app import theme
    assert set(V.CONTROL_ICONS) == {"human", "both", "agent"}
    keys = list(V.CONTROL_ICONS.values()) + [key for key, _ in V.LINK_ICONS.values()]
    seen = set()
    try:
        for name in ("light", "dark"):
            theme.apply(name)
            for key in keys:
                made = button_icons.pixmap(key, 16, theme.colors()["text"], 1.0)
                image = made.toImage()
                painted = any(image.pixelColor(x, y).alpha() for x in range(image.width())
                              for y in range(image.height()))
                assert painted, f"{key} draws nothing in {name}"
                seen.add(key)
    finally:
        theme.apply("system")
    assert seen == set(keys)
    # three distinct drawings for who controls it
    assert len({button_icons.SVGS[k] for k in V.CONTROL_ICONS.values()}) == 3


def test_reconnect_says_it_tries_and_how_it_went(qapp, wait, folder, panels):
    """The user (2026-11-29): "Wenn ich auf 'Neu verbinden' klicke, passiert scheinbar nichts." - a connection that
    worked looked the same after it as before: the click now says "Reconnecting…" (the button too) and then
    "Reconnected" for a moment."""
    server = FakeDisplay(folder / "vnc.sock")
    try:
        panel = panels(folder / "vnc.sock")
        assert wait(lambda: panel.client.ready, 10)
        assert server.connections == 1
        panel.again.click()
        assert panel.link_state == V.LINK_WAIT and panel.status.isVisibleTo(panel)
        assert "Reconnecting" in panel.status.text() and "Reconnecting" in panel.again.text()
        assert not panel.again.isEnabled(), "not pressed again while it tries"
        assert wait(lambda: server.connections == 2 and panel.client.ready, 10)
        assert "Reconnected" in panel.status.text() and panel.status.isVisibleTo(panel)
        assert panel.again.isEnabled() and panel.again.text() == "Reconnect"
        panel.settle()  # (what its timer does after a few seconds)
        assert "Connected" in panel.status.text() and not panel.status.isVisibleTo(panel)
    finally:
        server.close()


def test_reconnect_after_the_tries_are_used_up_tries_again(qapp, wait, folder, panels, monkeypatch):
    """The user (2026-11-29): "Neu verbinden: nichts scheint zu passieren" - once the tries (RETRIES) were used up the
    same message came back at once and nothing was tried: a Reconnect starts again from the first try, and a display
    that comes up meanwhile is connected."""
    monkeypatch.setattr(V, "RETRY_MS", 20)
    monkeypatch.setattr(V, "RETRIES", 3)
    folder.mkdir(mode=0o700, parents=True)
    path = folder / "vnc.sock"
    stale = socket.socket(socket.AF_UNIX)  # a socket file with nobody behind it: refused
    stale.bind(str(path))
    stale.listen(1)
    stale.close()
    panel = panels(path)
    assert wait(lambda: panel.retries >= 3 and panel.link_state == V.LINK_LOST, 10), (panel.retries, panel.status.text())
    assert not panel.timer.isActive(), "given up"
    asked = panel.status.text()
    os.unlink(path)
    server = FakeDisplay(path)  # the browser came back
    try:
        panel.again.click()
        assert panel.retries <= 1 and panel.status.text() != asked, "tried again at once, said so"
        assert wait(lambda: panel.client.ready, 10), panel.status.text()
        assert panel.link_state in (V.LINK_INFO, V.LINK_OK)
    finally:
        server.close()


def test_reconnect_with_the_display_still_down_keeps_trying_and_says_why(qapp, wait, folder, panels, monkeypatch):
    monkeypatch.setattr(V, "RETRY_MS", 20)
    monkeypatch.setattr(V, "RETRIES", 2)
    folder.mkdir(mode=0o700, parents=True)
    path = folder / "vnc.sock"
    stale = socket.socket(socket.AF_UNIX)
    stale.bind(str(path))
    stale.listen(1)
    stale.close()
    panel = panels(path)
    assert wait(lambda: panel.retries >= 2 and not panel.timer.isActive(), 10)
    panel.again.click()
    assert wait(lambda: panel.retries >= 2 and not panel.timer.isActive(), 10), "it tries its tries again"
    assert panel.link_state == V.LINK_LOST and panel.again.isEnabled() and panel.status.isVisibleTo(panel)
    assert panel.status.text(), "and says why it did not work"


def test_a_display_that_says_nothing_is_given_up_and_said(qapp, wait, folder, panels, monkeypatch):
    monkeypatch.setattr(V, "HANDSHAKE_MS", 80)
    monkeypatch.setattr(V, "RETRIES", 0)
    silent = SilentDisplay(folder / "vnc.sock")
    try:
        panel = panels(folder / "vnc.sock")
        assert wait(lambda: panel.link_state == V.LINK_LOST, 10), panel.status.text()
        assert "did not answer" in panel.status.text()
    finally:
        silent.close()
