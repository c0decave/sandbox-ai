"""The live view of a sandbox's own browser (sandbox-ai's --browser): a VNC client of the app's own, in Qt.

The browser runs in its own container in the sandbox's pod, with a virtual display whose x11vnc listens only on a Unix
socket in a folder beside the run's directory that only you can open (RUN.browser-vnc/vnc.sock, recorded in run.json
and listed by `sandbox-ai list --json` as "browser": {"vnc": PATH}). This client talks to that socket directly
(QLocalSocket): no TCP port, no web view, no bridge - nothing of the app listens anywhere. A socket that is not
yours, not a socket, or in a folder others can open is refused before anything is sent to it.

The protocol is RFB 3.8 (3.3 and 3.7 too) with security type None only (the socket's folder is the access control),
a 32-bit true-colour pixel format and the encodings Raw, CopyRect and the DesktopSize pseudo-encoding - what x11vnc
sends over a socket on this machine, where bandwidth does not matter. Every size the server names is bounded (a
framebuffer at most MAX_SIZE pixels wide and high, a rectangle inside it, a clipboard text at most CUT_LIMIT bytes):
a server that says otherwise is disconnected.

The view (BrowserPanel, one per run): in the app a tab of Terminals beside its start's terminal (browser_tabs.py), or
in a window of its own (BrowserWindow; a tab opened in its own window). The display scaled to it, the mouse and the
keyboard - in a tab every key is the browser's; in a window plain Esc closes it like every extra window of the app
(Shift+Esc sends Esc to the browser) - and the clipboard only when "Share the clipboard" is ticked (off by default;
with the agent's control too, what you copy into the browser the agent can read there, and what it copies reaches
your clipboard).

A start on ANOTHER host (sandbox-ai hosts) is shown through an SSH forward of its display's socket to a private socket
here (browser_forward.py): the view connects to that as to a local one.

Linux only for now: on macOS the socket lives in podman machine's VM, which macOS cannot connect to through a shared
folder (sandbox-ai refuses a browser for you there).
"""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
import tempfile
import time

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen
from PySide6.QtNetwork import QLocalSocket
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QMenu, QPushButton, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from . import applog, button_icons, tor_view, widgets
from .files import error_words, printable, printable_text
from .i18n import N_, tr
from .widgets import ElidedLabel, fix_tip, safe_tooltip, shown_as_text

MAX_SIZE = 8192
CUT_LIMIT = 1 << 20
NAME_LIMIT = 4096
RETRY_MS = 1000  # the socket is not there yet (the browser starts): looked for again this often
RETRIES = 120
STATUS_AFTER = 3  # failed tries to reach the display, then its start is asked whether its browser runs (ask_running)
HANDSHAKE_MS = 8000  # a display that accepts and then says nothing (a hung x11vnc): given up after this long
ENDED_PENDING_S = 60  # an end of the browser said this long ago is still said by the "Connected" that follows it
NOTICE_MS = 6000  # a message that only tells what just happened (a new identity, a size) stays this long
# The SSH forward of another host's browser that dropped (the network, the host) is made again by itself after these
# pauses, one try each, then Reconnect; no try is spent while the Sessions page's reads of that host fail (looked at
# again every FORWARD_HOST_WAIT_MS). Check s3 of 2027-01-01: it stayed ended until Reconnect, a local one came back.
FORWARD_AGAIN_MS = (2000, 5000, 10000, 20000, 30000)
FORWARD_HOST_WAIT_MS = 5000
ENCODING_RAW, ENCODING_COPYRECT, ENCODING_DESKTOP_SIZE = 0, 1, -223
ENCODINGS = (ENCODING_RAW, ENCODING_COPYRECT, ENCODING_DESKTOP_SIZE)
# 32 bits per pixel, depth 24, little endian, true colour, 255 per channel, red at bit 16: QImage.Format_RGB32.
PIXEL_FORMAT = struct.pack(">BBBBHHHBBB3x", 32, 24, 0, 1, 255, 255, 255, 16, 8, 0)
BUTTONS = {Qt.MouseButton.LeftButton: 1, Qt.MouseButton.MiddleButton: 2, Qt.MouseButton.RightButton: 4}
KEYSYMS = {
    Qt.Key.Key_Backspace: 0xFF08, Qt.Key.Key_Tab: 0xFF09, Qt.Key.Key_Backtab: 0xFF09, Qt.Key.Key_Return: 0xFF0D,
    Qt.Key.Key_Enter: 0xFF8D, Qt.Key.Key_Escape: 0xFF1B, Qt.Key.Key_Insert: 0xFF63, Qt.Key.Key_Delete: 0xFFFF,
    Qt.Key.Key_Home: 0xFF50, Qt.Key.Key_End: 0xFF57, Qt.Key.Key_Left: 0xFF51, Qt.Key.Key_Up: 0xFF52,
    Qt.Key.Key_Right: 0xFF53, Qt.Key.Key_Down: 0xFF54, Qt.Key.Key_PageUp: 0xFF55, Qt.Key.Key_PageDown: 0xFF56,
    Qt.Key.Key_Shift: 0xFFE1, Qt.Key.Key_Control: 0xFFE3, Qt.Key.Key_Alt: 0xFFE9, Qt.Key.Key_AltGr: 0xFE03,
    Qt.Key.Key_Meta: 0xFFEB, Qt.Key.Key_CapsLock: 0xFFE5, Qt.Key.Key_Menu: 0xFF67, Qt.Key.Key_Print: 0xFF61,
    Qt.Key.Key_Space: 0x0020,
    **{getattr(Qt.Key, f"Key_F{n}"): 0xFFBE + n - 1 for n in range(1, 13)},
}


class RfbError(Exception):
    pass


def socket_problem(path):
    """Why the VNC socket PATH must not be used, or None: it is a socket of yours in a folder of yours that only you
    can open (what sandbox-ai makes: RUN.browser-vnc, 0700)."""
    try:
        path = Path(path)
        if not path.is_absolute() or len(str(path)) > NAME_LIMIT:
            return tr("not an absolute path")
        folder = os.lstat(path.parent)
        if not stat.S_ISDIR(folder.st_mode) or folder.st_uid != os.getuid() or folder.st_mode & 0o077:
            return tr("its folder is not yours alone")
        own = os.lstat(path)
    except FileNotFoundError:
        return tr("it is not there (yet)")
    except OSError as exc:
        return error_words(exc, named=False)
    if not stat.S_ISSOCK(own.st_mode):
        return tr("not a socket")
    if own.st_uid != os.getuid():
        return tr("not yours")
    return None


# The longest path a Unix socket is connected to by (struct sockaddr_un's sun_path, its closing NUL counted): 104 bytes
# on macOS and the BSDs, 108 on Linux. The display's socket under a longer folder (a long user name, XDG_STATE_HOME
# elsewhere) is longer: live on the Mac 2027-01-01, 106 bytes - "QLocalSocket::connectToServer: Invalid name" 120 times.
SOCKET_PATH_LIMIT = 108 if sys.platform.startswith("linux") else 104


def short_link(path):
    """A link to the socket PATH at a short path: vnc.sock in a new folder only you can open (mkdtemp: 0700) in the
    system's shortest temporary folder; connecting to it connects to PATH (checked by socket_problem before)."""
    bases = [base for base in ("/tmp", tempfile.gettempdir()) if os.path.isdir(base)]
    base = min(bases, key=len) if bases else None
    folder = tempfile.mkdtemp(prefix="sai-vnc-", dir=base)
    link = os.path.join(folder, "vnc.sock")
    try:
        os.symlink(path, link)
    except OSError:
        os.rmdir(folder)
        raise
    if len(os.fsencode(link)) >= SOCKET_PATH_LIMIT:  # (a temporary folder that long: no shorter way here)
        os.unlink(link)
        os.rmdir(folder)
        raise OSError(36, "its path is too long for a socket")
    return link


def keysym(key, text):
    """The X keysym of a key event (Qt KEY, its TEXT), or None."""
    if key in KEYSYMS:
        return KEYSYMS[key]
    if text and len(text) == 1 and text.isprintable():
        code = ord(text)
        return code if code < 0x100 else 0x01000000 | code
    if Qt.Key.Key_A <= key <= Qt.Key.Key_Z:  # with Ctrl, Qt gives no printable text
        return ord("a") + key - Qt.Key.Key_A
    if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
        return ord("0") + key - Qt.Key.Key_0
    return None


class RfbClient(QObject):
    """One RFB connection over a QLocalSocket. The protocol is a generator fed with exactly the bytes it asks for."""

    connected = Signal(int, int, str)  # width, height, the desktop's name
    resized = Signal(int, int)
    updated = Signal(QRect)
    cut_text = Signal(str)
    failed = Signal(str)
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.socket = QLocalSocket(self)
        self.socket.readyRead.connect(self.read)
        self.socket.disconnected.connect(self.gone)
        self.socket.errorOccurred.connect(lambda _error: self.fail(self.socket.errorString()))
        self.image = QImage()
        self.buffer = bytearray()
        self.parser, self.need, self.ready, self.dead = None, 0, False, False
        self.protocol_error = False  # the last failure was the server's protocol (not its socket: closed, refused)
        self.link = None  # a path too long for a Unix socket: the short link connected to instead (short_link)

    def open(self, path):
        problem = socket_problem(path)
        if problem:
            self.fail(tr("The browser's display socket {path} is refused: {why}", path=str(path), why=problem))
            return False
        self.parser, self.buffer, self.ready, self.dead = self.protocol(), bytearray(), False, False
        self.protocol_error = False
        self.need = next(self.parser)
        self.drop_link()
        target = str(path)
        if len(os.fsencode(target)) >= SOCKET_PATH_LIMIT:
            try:
                target = self.link = short_link(target)
            except OSError as exc:  # (said as the connection's failure: the words of why, not "Invalid name")
                self.fail(tr("The browser's display socket {path} is refused: {why}", path=str(path),
                             why=error_words(exc, named=False)))
                return False
        applog.log("DEBUG", "browser", f"connecting to the browser's display at {path}"
                                       + (f" (through {target}: its path is too long for a socket)" if self.link else ""))
        self.socket.connectToServer(target)
        return True

    def drop_link(self):
        """The short link of the last connection (short_link) and its folder, gone."""
        link, self.link = self.link, None
        if link is not None:
            with contextlib.suppress(OSError):
                os.unlink(link)
            with contextlib.suppress(OSError):
                os.rmdir(os.path.dirname(link))

    def close(self):
        self.dead = True
        self.socket.abort()
        self.drop_link()

    def fail(self, why):
        if self.dead:
            return
        applog.log("WARNING", "browser", f"the browser's display connection failed: {applog.redact(why)}")
        self.dead = True
        self.socket.abort()
        self.failed.emit(why)

    def gone(self):
        if not self.dead:
            applog.log("INFO", "browser", "the browser's display closed the connection")
            self.dead = True
            self.closed.emit()

    def send(self, data):
        if not self.dead and self.socket.state() == QLocalSocket.LocalSocketState.ConnectedState:
            self.socket.write(bytes(data))

    def read(self):
        self.feed(bytes(self.socket.readAll()))

    def feed(self, data):
        """DATA from the server, into the protocol (also the tests' way in)."""
        if self.dead or self.parser is None:
            return
        self.buffer += data
        try:
            while len(self.buffer) >= self.need:
                chunk = bytes(self.buffer[:self.need])
                del self.buffer[:self.need]
                self.need = self.parser.send(chunk)
        except (RfbError, struct.error, StopIteration) as exc:
            self.protocol_error = True
            self.fail(str(exc) or tr("the server ended the protocol"))

    # -- the protocol --

    def protocol(self):
        version = yield 12
        if not version.startswith(b"RFB 003.") or not version.endswith(b"\n"):
            raise RfbError(tr("not a VNC server"))
        minor = int(version[8:11]) if version[8:11].isdigit() else 0
        if minor < 3:
            raise RfbError(tr("an RFB version this viewer does not speak"))
        minor = 8 if minor >= 8 else 7 if minor == 7 else 3
        self.send(b"RFB 003.%03d\n" % minor)
        if minor == 3:
            kind = struct.unpack(">I", (yield 4))[0]
            if kind == 0:
                raise RfbError((yield from self.reason()))
            if kind != 1:
                raise RfbError(tr("the server asks for a password; the browser's display needs none"))
        else:
            count = (yield 1)[0]
            if count == 0:
                raise RfbError((yield from self.reason()))
            types = yield count
            if 1 not in types:
                raise RfbError(tr("the server asks for a password; the browser's display needs none"))
            self.send(b"\x01")
            if minor == 8:
                result = struct.unpack(">I", (yield 4))[0]
                if result != 0:
                    raise RfbError((yield from self.reason()))
        self.send(b"\x01")  # ClientInit: shared (more viewers at once)
        width, height = struct.unpack(">HH", (yield 4))
        yield 16  # the server's pixel format: replaced by ours below
        length = struct.unpack(">I", (yield 4))[0]
        if length > NAME_LIMIT:
            raise RfbError(tr("the server's name is too long"))
        name = (yield length).decode("utf-8", "replace") if length else ""
        self.resize(width, height)
        self.send(b"\x00\x00\x00\x00" + PIXEL_FORMAT)  # SetPixelFormat
        self.send(struct.pack(">BxH", 2, len(ENCODINGS)) + b"".join(struct.pack(">i", e) for e in ENCODINGS))
        self.ready = True
        self.connected.emit(width, height, name)
        self.request(False)
        while True:
            kind = (yield 1)[0]
            if kind == 0:
                yield from self.framebuffer_update()
                self.request(True)
            elif kind == 1:  # SetColourMapEntries (never used with true colour): skipped
                _, _, count = struct.unpack(">BHH", (yield 5))
                if count:
                    yield count * 6
            elif kind == 2:  # Bell
                pass
            elif kind == 3:
                _, length = struct.unpack(">3sI", (yield 7))
                if length > CUT_LIMIT:
                    raise RfbError(tr("the server's clipboard text is too long"))
                text = (yield length) if length else b""
                self.cut_text.emit(text.decode("latin-1"))
            else:
                raise RfbError(tr("an RFB message this viewer does not know ({kind})", kind=kind))

    def reason(self):
        length = struct.unpack(">I", (yield 4))[0]
        text = (yield min(length, 4096)) if length else b""
        return tr("the server refused: {reason}", reason=text.decode("utf-8", "replace") or "?")

    def resize(self, width, height):
        # Never larger than the browser's display can be (MAX_DISPLAY: its Xvfb is started at that size): a server that
        # names more - a browser's container taken over by a page - made this window hold 256 MiB per DesktopSize, again
        # and again (review 2026-11-28).
        if not (0 < width <= min(MAX_SIZE, MAX_DISPLAY[0]) and 0 < height <= min(MAX_SIZE, MAX_DISPLAY[1])):
            raise RfbError(tr("the server names a display of {width}x{height}", width=width, height=height))
        image = QImage(width, height, QImage.Format.Format_RGB32)
        image.fill(QColor(0, 0, 0))
        if not self.image.isNull():
            with_painter(image, lambda p: p.drawImage(0, 0, self.image))
        self.image = image
        self.resized.emit(width, height)

    def framebuffer_update(self):
        _, count = struct.unpack(">BH", (yield 3))
        for _ in range(count):
            x, y, width, height, encoding = struct.unpack(">HHHHi", (yield 12))
            if encoding == ENCODING_DESKTOP_SIZE:
                self.resize(width, height)
                continue
            area = QRect(x, y, width, height)
            if width == 0 or height == 0:
                if encoding == ENCODING_COPYRECT:
                    yield 4  # (its source position comes all the same: read, or the stream is out of step)
                elif encoding != ENCODING_RAW:
                    raise RfbError(tr("an encoding this viewer did not ask for ({encoding})", encoding=encoding))
                continue
            if x + width > self.image.width() or y + height > self.image.height():
                raise RfbError(tr("the server sends a rectangle outside its display"))
            if encoding == ENCODING_RAW:
                data = yield width * height * 4
                tile = QImage(data, width, height, width * 4, QImage.Format.Format_RGB32)
                with_painter(self.image, lambda p, t=tile: p.drawImage(x, y, t))
            elif encoding == ENCODING_COPYRECT:
                source_x, source_y = struct.unpack(">HH", (yield 4))
                if source_x + width > self.image.width() or source_y + height > self.image.height():
                    raise RfbError(tr("the server copies from outside its display"))
                copy = self.image.copy(source_x, source_y, width, height)
                with_painter(self.image, lambda p, c=copy: p.drawImage(x, y, c))
            else:
                raise RfbError(tr("an encoding this viewer did not ask for ({encoding})", encoding=encoding))
            self.updated.emit(area)

    # -- what the viewer sends --

    def request(self, incremental=True):
        if self.ready and not self.image.isNull():
            self.send(struct.pack(">BBHHHH", 3, 1 if incremental else 0, 0, 0, self.image.width(),
                                  self.image.height()))

    def key(self, symbol, down):
        if self.ready:
            self.send(struct.pack(">BBxxI", 4, 1 if down else 0, symbol & 0xFFFFFFFF))

    def pointer(self, x, y, mask):
        if self.ready and not self.image.isNull():
            x = max(0, min(int(x), self.image.width() - 1))
            y = max(0, min(int(y), self.image.height() - 1))
            self.send(struct.pack(">BBHH", 5, mask & 0xFF, x, y))

    def cut(self, text):
        if self.ready:
            data = text.encode("latin-1", "replace")[:CUT_LIMIT]
            self.send(struct.pack(">BxxxI", 6, len(data)) + data)


def with_painter(image, draw):
    painter = QPainter(image)
    try:
        draw(painter)
    finally:
        painter.end()


class VncView(QWidget):
    """The display, scaled to the widget with its aspect kept; mouse and keyboard go to the browser."""

    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client, self.buttons, self.pressed = client, 0, {}
        self.esc_closes = True  # in a window of its own: plain Esc closes it; in a tab every Esc is the browser's
        self.maximise = None  # Shift+F11 (MAXIMISE_KEY): its panel's Maximise / Restore, never the browser's
        self.resized = None  # its panel's: the display may follow the view's size
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(240, 150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName(tr("The browser's display"))
        client.updated.connect(self.display_changed)
        client.resized.connect(lambda _w, _h: self.update())

    def display_changed(self, rect):
        """RECT of the display (its own pixels) changed: only that part of the view is painted again (every rectangle a
        browser sends - a cursor, a spinner, a scrolled line - painted the whole view, scaled, twice)."""
        area, image = self.target(), self.client.image
        if area.isEmpty() or image.isNull() or not rect.isValid():
            self.update()
            return
        scale = area.width() / image.width()
        mapped = QRectF(area.x() + rect.x() * scale, area.y() + rect.y() * scale, rect.width() * scale,
                        rect.height() * scale)
        self.update(mapped.toAlignedRect().adjusted(-2, -2, 2, 2))  # (a pixel or two more: what the scaling blends)

    def target(self):
        """Where the display is drawn in the widget (scaled, centred)."""
        image = self.client.image
        if image.isNull():
            return QRectF()
        scale = min(self.width() / image.width(), self.height() / image.height())
        width, height = image.width() * scale, image.height() * scale
        return QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)

    def to_display(self, point):
        area = self.target()
        if area.isEmpty():
            return None
        image = self.client.image
        return ((point.x() - area.x()) * image.width() / area.width(),
                (point.y() - area.y()) * image.height() / area.height())

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(32, 32, 32))
        if not self.client.image.isNull():
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(self.target(), self.client.image)
        painter.end()

    def send_pointer(self, event, extra=0):
        where = self.to_display(event.position())
        if where is not None:
            self.client.pointer(where[0], where[1], self.buttons | extra)

    def mousePressEvent(self, event):  # noqa: N802
        self.setFocus()
        self.buttons |= BUTTONS.get(event.button(), 0)
        self.send_pointer(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        self.buttons &= ~BUTTONS.get(event.button(), 0)
        self.send_pointer(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        self.send_pointer(event)

    def wheelEvent(self, event):  # noqa: N802
        delta = event.angleDelta()
        bit = 8 if delta.y() > 0 else 16 if delta.y() < 0 else 32 if delta.x() > 0 else 64 if delta.x() < 0 else 0
        if bit:
            self.send_pointer(event, bit)  # pressed and released: one step of the wheel
            self.send_pointer(event)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if self.resized is not None:
            self.resized()

    def contextMenuEvent(self, event):  # noqa: N802 - the right button is the browser's (mousePressEvent sent it)
        event.accept()

    def keyPressEvent(self, event):  # noqa: N802
        if (event.key(), event.modifiers()) == MAXIMISE_KEY and self.maximise is not None:
            self.maximise()  # (the app's: Maximise / Restore - the browser never gets Shift+F11)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape and event.modifiers() == Qt.KeyboardModifier.NoModifier and \
                self.esc_closes:
            event.ignore()  # plain Esc closes the window (as every extra window's); Shift+Esc goes to the browser
            return
        symbol = keysym(event.key(), event.text())
        if symbol is None:
            event.ignore()
            return
        self.pressed[event.key()] = symbol
        self.client.key(symbol, True)
        event.accept()

    def keyReleaseEvent(self, event):  # noqa: N802
        symbol = self.pressed.pop(event.key(), None)
        if symbol is None:
            event.ignore()
            return
        self.client.key(symbol, False)
        event.accept()

    def focusNextPrevChild(self, _next):  # noqa: N802 - Tab goes to the browser, not to the next field
        return False

    def focusOutEvent(self, event):  # noqa: N802
        for symbol in self.pressed.values():  # nothing stays held in the browser
            self.client.key(symbol, False)
        self.pressed.clear()
        super().focusOutEvent(event)


CONTROL_NOTES = {
    "human": N_("Only you drive this browser; the agent cannot reach it."),
    "both": N_("You and the agent drive this browser: whatever you sign in to here, the agent can use."),
    "agent": N_("The agent drives this browser; you watch (and may take over)."),
}
# Who controls it, in the frame's title strip (short).
CONTROL_SHORT = {"human": N_("for you only"), "both": N_("for you and the agent"), "agent": N_("driven by the agent")}
# Its icon (button_icons "control-KEY"): what says it on hover, instead of a line of words.
CONTROL_ICONS = {"human": "control-human", "both": "control-both", "agent": "control-agent"}
# The link to the display: connected (no line of words: the icon says it on hover), waiting, lost.
LINK_OK, LINK_WAIT, LINK_LOST, LINK_INFO = "ok", "wait", "lost", "info"
LINK_ICONS = {LINK_OK: ("link-ok", "ok"), LINK_WAIT: ("link-wait", "warn"), LINK_LOST: ("link-lost", "bad"),
              LINK_INFO: ("link-ok", "ok")}
ESC_NOTE = N_("Esc closes this window; Shift+Esc sends Esc to the browser.")
# A browser of a start through Tor (run.json "browser": {"tor": true}): said in its tab and window, where you browse.
TOR_NOTE = N_("Behind Tor this is {name}, not Tor Browser: sites can fingerprint it and link its visits to each other "
              "(and to you, if you sign in). Use Tor Browser for anonymity.")
KIND_NAMES = {"chromium": "Chromium", "firefox": "Firefox ESR", "torbrowser": "Tor Browser"}
# Tor Browser (run.json "browser": {"kind": "torbrowser"}): what passes it, said where you browse.
TOR_BROWSER_NOTE = N_("This is Tor Browser, yours alone: it goes straight to Tor's SocksPort, past the connection "
                      "proxy - what passes it is not inspected and not seen by the privacy check of uploads; approvals, "
                      "canaries, the allow-list, the DNS blocklists and the secret guard do not apply. sandbox-ai net "
                      "cut still stops it.")
# The request the browser's container takes (browser.NEW_IDENTITY, in the folder of its VNC socket): Tor Browser started
# anew on new circuits, a fresh profile emptied first.
NEW_IDENTITY = "new-identity"

# The display's size (browser.py MIN_SCREEN, MAX_SCREEN, SIZES, SIZE_REQUEST, DISPLAY_STATE: the launcher's names, the
# runtime takes them): asked for through the VNC socket's folder - yours alone, never the agent's.
MIN_DISPLAY, MAX_DISPLAY = (640, 480), (2560, 1600)
DISPLAY_SIZES = ((1024, 768), (1280, 800), (1366, 768), (1600, 1000), (1920, 1080), (2560, 1440))
SIZE_REQUEST, DISPLAY_STATE = "size.req", "display.json"
SIZES_SAVED = "browser-display-sizes"  # the app's state: {session: "fit" or "WxH"} - kept per session
FIT_DELAY_MS = 400  # the view's size settles (a window dragged larger) before the display follows
SIZE_CHECK_MS = 6000  # a size asked for and not shown by then: said
_sizes = {}  # (without the app's state: the tests)
# The key that maximises and restores it: Shift+F11 - F11 alone is the page's (its full screen), Esc the browser's;
# neither Chromium nor Firefox ESR binds Shift+F11. The view takes it before the browser sees it.
MAXIMISE_KEY = (Qt.Key.Key_F11, Qt.KeyboardModifier.ShiftModifier)
FRAME = 4  # px: the coloured frame around the view, at every size
TOR_MARK = "#7d4698"  # Tor's own purple: behind Tor, a second line inside the frame and the badge


def display_state(folder):
    """The browser's runtime's word on its display (DISPLAY_STATE in FOLDER: {"size", "max", "min", "resizable", "why",
    "refused", "root", "ended", "gone"}), or None (a runtime of an older sandbox-ai, not started yet, a file that is not yours)."""
    path = Path(folder) / DISPLAY_STATE
    try:
        # One descriptor that cannot wait (O_NONBLOCK), itself checked (fstat): the browser's container writes this
        # folder too and may swap a FIFO in between a check and the read - this window would wait on it for ever.
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        own = os.fstat(fd)
        if not stat.S_ISREG(own.st_mode) or own.st_uid != os.getuid() or own.st_size > 4096:
            return None
        data = json.loads(os.read(fd, 4097).decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    finally:
        os.close(fd)

    def pair(value):
        return tuple(value) if isinstance(value, list) and len(value) == 2 and all(
            isinstance(v, int) and not isinstance(v, bool) and 0 < v <= MAX_SIZE for v in value) else None
    if not isinstance(data, dict) or pair(data.get("size")) is None:
        return None
    return {"size": pair(data["size"]), "max": pair(data.get("max")) or MAX_DISPLAY,
            "min": pair(data.get("min")) or MIN_DISPLAY, "resizable": data.get("resizable") is True,
            # (escaped: the browser's container writes it and the agent can influence that container - review
            # 2026-12-02 r4-6; the status label shows it as plain text as well)
            "why": printable_text(str(data["why"])[:600]) if isinstance(data.get("why"), str) else None,
            # (not started, or ended, for WHY: the name of its X socket was another process's - the agent's can be)
            "refused": data.get("refused") is True,
            # (why the browser runs as the pod's root, without capabilities, although its own user was asked for)
            "root": printable_text(str(data["root"])[:600]) if isinstance(data.get("root"), str) else None,
            # (how the browser ended last and how often - started again each time -, and why it is not started again:
            # browser_runtime.main; the user's report 2026-12-21: a window that closed without a word)
            "ended": ended_of(data.get("ended")),
            "gone": printable_text(str(data["gone"])[:600]) if isinstance(data.get("gone"), str) else None}


VIEW_SUFFIX, DISPLAY_SUFFIX = ".browser-view", ".browser-vnc"  # browser.view_dir, browser.vnc_dir


def display_folder(path):
    """The folder of the display whose socket the view connects to at PATH. On Linux the socket is the display's own
    (RUN.browser-vnc/vnc.sock). On macOS (podman machine) it is the host's relay to it, RUN.browser-view/vnc.sock
    (browser.view_socket): the display's state and the requests are beside it, in RUN.browser-vnc - read there, the
    view had no state at all (live on the Mac, 2027-01-01: a size chosen stopped the browser and started it again,
    and none of its ends was said)."""
    folder = Path(path).parent
    if folder.name.endswith(VIEW_SUFFIX) and len(folder.name) > len(VIEW_SUFFIX):
        return folder.with_name(folder.name[:-len(VIEW_SUFFIX)] + DISPLAY_SUFFIX)
    return folder


def ended_of(value):
    """DISPLAY_STATE's "ended" ({"why", "count"}), checked; else None."""
    if not isinstance(value, dict) or not isinstance(value.get("why"), str) or \
            not isinstance(value.get("count"), int) or isinstance(value.get("count"), bool) or value["count"] < 1:
        return None
    return {"why": printable_text(value["why"][:200]), "count": min(value["count"], 1 << 20)}


ENDED_CHECK_MS = 2000  # how often the view looks whether its browser ended (DISPLAY_STATE "ended", "gone")
# While it says its browser does not run (said_gone): how often its start's host is asked whether it runs again -
# started anew from elsewhere (`sandbox-ai browser start`, the web interface, another app): then it connects by itself.
GONE_CHECK_MS = 15000


SIZE_TEXT = re.compile(r"\s*([0-9]{3,4})\s*[x×X*]\s*([0-9]{3,4})\s*")


def parse_size(text, low=MIN_DISPLAY, high=MAX_DISPLAY):
    """(width, height) of TEXT ("1600x1000", "1600 × 1000") when it lies within LOW and HIGH, else None."""
    found = SIZE_TEXT.fullmatch(str(text or ""))
    if found is None:
        return None
    width, height = int(found[1]), int(found[2])
    return (width, height) if low[0] <= width <= high[0] and low[1] <= height <= high[1] else None


def bounded(width, height, state=None):
    """(width, height) within the display's bounds (STATE's, else MIN_DISPLAY to MAX_DISPLAY), even numbers."""
    low, high = (state or {}).get("min") or MIN_DISPLAY, (state or {}).get("max") or MAX_DISPLAY
    return (max(low[0], min(high[0], int(width))) // 2 * 2, max(low[1], min(high[1], int(height))) // 2 * 2)


def request_size(folder, width, height):
    """The display of the browser whose VNC socket is in FOLDER at WIDTH x HEIGHT (browser.request_size: replaced at
    once, 0600, never through a link); its runtime takes it within a second. ValueError outside the bounds."""
    if not (MIN_DISPLAY[0] <= width <= MAX_DISPLAY[0] and MIN_DISPLAY[1] <= height <= MAX_DISPLAY[1]):
        raise ValueError(f"{width}x{height} is outside the display's bounds")
    write_request(folder, SIZE_REQUEST, f"{int(width)}x{int(height)}\n")


def write_request(folder, name, text):
    """TEXT as NAME in the browser's VNC folder FOLDER, replaced at once (0600; browser.write_request): its temporary
    file a new one of a name nobody knows (O_EXCL) - never through a link, never a FIFO the browser's container put
    there to hold this window."""
    folder = Path(folder)
    fd, temporary = tempfile.mkstemp(prefix=f".{name}.", dir=folder)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
        os.replace(temporary, folder / name)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def saved_sizes():
    from . import state
    store = state.current()
    found = store.get(SIZES_SAVED, {}) if store is not None else _sizes
    return dict(found) if isinstance(found, dict) else {}


def save_size(key, value):
    from . import state
    found = saved_sizes()
    if value is None:
        found.pop(key, None)
    else:
        found[key] = value
    found = dict(list(found.items())[-50:])
    store = state.current()
    if store is not None:
        store.set(SIZES_SAVED, found)
    else:
        _sizes.clear()
        _sizes.update(found)


def frame_colours():
    """(frame, strip background, strip text) of the theme in use: its accent, unless that is too faint beside the
    window (under 3:1) - then its text colour; the strip's text has 4.5:1 at the least on it."""
    from . import theme
    c = theme.colors()
    window = c.get("window", "#f5f6f8")
    frame = c.get("accent", "#2563eb")
    if theme.contrast(frame, window) < 3:
        frame = c.get("text", "#1d1f23")
    text = c.get("accent_text", "#ffffff") if frame == c.get("accent") else c.get("window", "#ffffff")
    if theme.contrast(text, frame) < 4.5:
        text = "#ffffff" if theme.contrast("#ffffff", frame) >= theme.contrast("#000000", frame) else "#000000"
    return frame, frame, text


class GlyphLabel(QLabel):
    """A small drawing of the app's own icon set (button_icons.SVGS) that says what it means on hover: drawn in the
    colour given, again when the theme or the screen's scale changes."""

    SIZE = 18

    def __init__(self, key=None, color=None, tip="", parent=None):
        super().__init__(parent)
        self.key, self.tint = None, None
        self.setFixedSize(self.SIZE + 4, self.SIZE + 4)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_glyph(key, color, tip)

    def set_glyph(self, key, color=None, tip=""):
        self.key, self.tint = key, color
        self.setToolTip(safe_tooltip(tip) if tip else "")
        self.setAccessibleName(tip)
        self.draw()

    def draw(self):
        ratio = self.devicePixelRatioF() or 1.0
        if self.key:
            self.setPixmap(button_icons.pixmap(self.key, self.SIZE, self.tint, ratio))
        else:
            self.clear()

    def changeEvent(self, event):  # noqa: N802 - another scale (a screen with another ratio): drawn again
        super().changeEvent(event)
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            self.draw()


class FrameRing(QWidget):
    """The frame itself: a ring of the theme's accent around the whole panel (behind Tor a second line in Tor's purple
    inside it), a child of the panel's above every other one - also above the display, should a small size squeeze
    it into the edge - that takes no mouse and no keys. Drawn by the app, never by the page."""

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.setObjectName("browserFrameRing")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, _event):  # noqa: N802
        frame, _background, _text = frame_colours()
        painter = QPainter(self)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(frame))
        area = self.rect()
        inner = area.adjusted(FRAME, FRAME, -FRAME, -FRAME)
        for part in (QRect(area.left(), area.top(), area.width(), FRAME),
                     QRect(area.left(), inner.bottom() + 1, area.width(), FRAME),
                     QRect(area.left(), area.top(), FRAME, area.height()),
                     QRect(inner.right() + 1, area.top(), FRAME, area.height())):
            painter.drawRect(part)
        if self.panel.tor:  # behind Tor: a second line, Tor's purple, inside the frame
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(TOR_MARK), 2))
            painter.drawRect(inner.adjusted(0, 0, -1, -1))
        painter.end()

    def setGeometry(self, *args):  # noqa: N802 - (a ring: only its edge is drawn, the rest is see-through)
        super().setGeometry(*args)
        area = self.rect()
        inner = area.adjusted(FRAME, FRAME, -FRAME, -FRAME)
        from PySide6.QtGui import QRegion
        self.setMask(QRegion(area).subtracted(QRegion(inner.adjusted(2, 2, -2, -2) if self.panel.tor else inner)))


class MaximisedPlace(QWidget):
    """Where a maximised browser's view was (its tab, its pane): it holds the place until Restore; PANEL is the view."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.setObjectName("browserMaximisedPlace")


def panel_of(widget):
    """The BrowserPanel WIDGET is or holds the place of (maximised), else None."""
    if isinstance(widget, BrowserPanel):
        return widget
    if isinstance(widget, MaximisedPlace):
        return widget.panel
    return None


class BrowserPanel(QWidget):
    """The live browser of one run, always in a coloured frame of the app's with a title strip that says what it is
    ("AI sandbox NAME: its browser (KIND)", behind Tor, who controls it, Restore when maximised): its display, a
    status line, Share the clipboard, Display size, Maximise, Reconnect. A tab of the Terminals page beside its start's
    terminal (browser_tabs.py), the Operator's pane, or the whole of a window of its own (BrowserWindow, or a tab
    opened in its own window). INSTANCE_KEY and NAME: the start it shows (Sessions).

    The frame and the strip are the app's, outside the area the display is painted in (VncView paints only inside its
    own rectangle): a page cannot draw over them or imitate them away. Maximise (Shift+F11 too) fills the app's window
    with it (in the Operator: the Operator's window; its other panes come back on Restore, its saved layout is not
    touched), in a window of its own the screen (maximised, or full screen). The display follows its size when asked
    (Display size: fit to the view, or a fixed size; kept per session), not only scaled."""

    def __init__(self, title, path, control="human", parent=None, flags=Qt.WindowType.Widget, in_window=False,
                 tor=None, kind=None, name="", where=None, forward=None):
        super().__init__(parent, flags)
        # FORWARD (browser_forward.Forward): the start is on another host - its display is a socket there, forwarded to
        # the socket here that the view connects to as to a local one.
        self.forward = forward
        self.path, self.control, self.retries, self.title = str(forward.local if forward is not None else path), \
            control, 0, title
        self.where = where  # where_of: the page it opens on, the host ports released (its note says where 127.0.0.1 is)
        self.tor = tor  # behind Tor: the browser's kind (chromium, firefox, torbrowser), else None
        self.kind = kind or tor or "chromium"
        self._name, self.in_window, self.place, self.overlay, self.host = str(name or ""), False, None, None, None
        self.instance_key, self.ended_at, self.down = None, None, False
        self.address = None  # a URL to type into its address bar once connected (type_address)
        self.size_asked, self.state = None, None  # the size asked for last, the runtime's word on its display
        self.setObjectName("browserPanel")
        self.client = RfbClient(self)
        self.view = VncView(self.client, self)
        self.view.maximise = self.toggle_maximised
        self.view.resized = self.view_resized
        self.setFocusProxy(self.view)
        # the frame's title strip: what this is, behind Tor, who controls it, Restore
        self.strip = QWidget()
        self.strip.setObjectName("browserFrameStrip")
        self.strip.setAutoFillBackground(True)
        self.heading = ElidedLabel(about=70)
        self.heading.setObjectName("browserFrameTitle")
        self.tor_badge = QLabel(tr("behind Tor"))
        self.tor_badge.setObjectName("browserTorBadge")
        self.tor_indicator = tor_view.TorIndicator(self.strip)  # (hidden until tor_view.bind_panel gives it its start)
        self.who = GlyphLabel()  # who controls it: an icon, its words on hover (CONTROL_ICONS)
        self.who.setObjectName("browserFrameWho")
        self.restore = QPushButton(tr("Restore"))
        self.restore.setToolTip(tr("Back to its place (Shift+F11)"))
        self.restore.clicked.connect(lambda _=False: self.toggle_maximised())
        strip = QHBoxLayout(self.strip)
        strip.setContentsMargins(8, 3, 4, 3)
        strip.addWidget(self.heading, 1)
        strip.addWidget(self.tor_badge)
        strip.addWidget(self.tor_indicator)
        strip.addWidget(self.who)
        strip.addWidget(self.restore)
        # The link to the display: an icon (its words on hover); a line of words only while there is something to say
        # - connecting, waiting, a failure -, never "Connected" beside a display that shows it.
        self.link = GlyphLabel()
        self.link.setObjectName("browserLink")
        # (a status line of the app: what it says of a refusal - a locked store, a too-old sandbox-ai, the lines to
        # copy, a canary's pause - has its fix beside it, on the start's host; then what failed again - audit r6 F5)
        self.status = widgets.plain_label("")  # (plain text: it can hold what a container wrote - never markup)
        self.status.update_then = lambda: self.fixed()
        self.failed_again = None  # what a fix of the line's words runs: the start again, the size again
        self.status.setObjectName("browserStatus")
        self.link_state, self.reconnecting = LINK_WAIT, False
        self.notice_timer = QTimer(self)
        self.notice_timer.setSingleShot(True)
        self.notice_timer.setInterval(NOTICE_MS)
        self.notice_timer.timeout.connect(self.settle)
        self.share = QCheckBox(tr("Share the clipboard"))
        self.share.setToolTip(tr("Off: nothing you copy reaches the browser, nothing copied there reaches your "
                                 "clipboard. On: both ways, while this window is open"))
        self.share.toggled.connect(self.share_toggled)
        self.sizes = QToolButton()
        self.sizes.setText(tr("Display size"))
        self.sizes.setToolTip(tr("The browser's display itself at another size, not only scaled: fit to this view, or "
                                 "a fixed size (kept for this session)"))
        self.sizes.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.size_menu = QMenu(self.sizes)
        self.size_menu.aboutToShow.connect(self.fill_size_menu)
        self.sizes.setMenu(self.size_menu)
        self.maximise = QPushButton(tr("Maximize"))
        self.maximise.setCheckable(True)
        self.maximise.clicked.connect(lambda _=False: self.toggle_maximised())
        self.again = QPushButton(tr("Reconnect"))
        self.again.setToolTip(tr("Connect to the browser's display again"))
        self.gone = False  # its browser does not run any more: the button starts it again (offer_start_again)
        self.again.clicked.connect(lambda _=False: self.start_again() if self.gone else self.reconnect())
        # In a window of its own that was a tab: back into the Terminals' tabs (set by browser_tabs.py).
        self.back = QPushButton(tr("Back into the tabs"))
        self.back.setToolTip(tr("Show this browser as a tab of Terminals again, beside its session's terminal"))
        self.back.hide()
        # Tor Browser: a new identity (its container starts it again on new circuits, a fresh profile emptied first).
        self.identity = QPushButton(tr("New identity"))
        self.identity.setToolTip(tr("Starts Tor Browser again on new Tor circuits for every site; a fresh profile is "
                                    "emptied first (its cookies, cache and history go), a kept one stays"))
        self.identity.clicked.connect(lambda _=False: self.new_identity())
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.bar = QWidget()
        self.bar.setObjectName("browserBar")
        bar = QHBoxLayout(self.bar)
        bar.setContentsMargins(0, 0, 0, 0)
        self.bar_layout = bar
        bar.addWidget(self.link)
        bar.addWidget(self.status)  # (index 1: takes the room while it has words)
        bar.addStretch(1)  # (index 2: and this while it has none)
        bar.addWidget(self.share)
        bar.addWidget(self.sizes)
        bar.addWidget(self.maximise)
        bar.addWidget(self.identity)
        bar.addWidget(self.again)
        bar.addWidget(self.back)
        self.identity.setVisible(self.kind == "torbrowser")  # (once in the bar: shown before it, it flashed as a window)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(FRAME + 2, FRAME + 2, FRAME + 2, FRAME + 2)
        layout.setSpacing(4)
        layout.addWidget(self.strip)
        layout.addWidget(self.bar)
        layout.addWidget(self.note)
        layout.addWidget(self.view, 1)
        self.ring = FrameRing(self)
        self.fit_timer = QTimer(self)
        self.fit_timer.setSingleShot(True)
        self.fit_timer.setInterval(FIT_DELAY_MS)
        self.fit_timer.timeout.connect(self.apply_size)
        self.size_timer = QTimer(self)
        self.size_timer.setSingleShot(True)
        self.size_timer.setInterval(SIZE_CHECK_MS)
        self.size_timer.timeout.connect(self.size_not_shown)
        self.set_in_window(in_window)
        self.client.connected.connect(self.on_connected)
        self.client.resized.connect(lambda _w, _h: self.size_shown())
        self.client.failed.connect(self.lost)
        self.client.closed.connect(lambda: self.lost(tr("The browser's display was closed (the run ended?)")))
        self.client.cut_text.connect(self.on_cut_text)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.connect_now)
        # a dropped forward made again by itself (forward_again): its tries, whether they run, and whether its host
        # answers the Sessions page's reads (browser_tabs sets it; a view of its own: as far as it knows, yes)
        self.forward_tries, self.forward_again_on = 0, False
        self.host_answers = lambda: True
        self.forward_timer = QTimer(self)
        self.forward_timer.setSingleShot(True)
        self.forward_timer.timeout.connect(self.forward_retry)
        self.handshake = QTimer(self)
        self.handshake.setSingleShot(True)
        self.handshake.setInterval(HANDSHAKE_MS)
        self.handshake.timeout.connect(self.no_answer)
        # the browser's ends said already (DISPLAY_STATE "ended": its count) - those before the view opened are not
        # news; one right after it is (the first look came 2 s later and took it for old)
        self.ended_seen = ((display_state(self.folder()) or {}).get("ended") or {}).get("count", 0) \
            if forward is None else None
        self.ended_timer = QTimer(self)
        self.ended_timer.setInterval(ENDED_CHECK_MS)
        self.ended_timer.timeout.connect(self.check_ended)
        self.ended_timer.start()
        self.gone_timer = QTimer(self)
        self.gone_timer.timeout.connect(self.check_back)
        QGuiApplication.clipboard().dataChanged.connect(self.clipboard_changed)
        self.say(tr("Connecting to the browser's display…"), LINK_WAIT)
        self.connect_now()

    @property
    def name(self):
        return self._name

    @name.setter
    def name(self, value):
        self._name = str(value or "")
        if hasattr(self, "heading"):
            self.refresh_frame()

    @property
    def running(self):
        """Its start runs (as far as the app knows): False once it ended (browser_tabs.py: the tab closes then)."""
        return self.ended_at is None

    # -- the frame --

    def frame_title(self):
        return tr("AI sandbox {name}: its browser ({kind})", name=self.name or "?",
                  kind=KIND_NAMES.get(self.kind, self.kind))

    def refresh_frame(self):
        """The strip's words and colours (the theme's accent; behind Tor its badge in Tor's purple)."""
        self.heading.setText(self.frame_title())
        self.tor_badge.setVisible(bool(self.tor))
        control = self.control if self.control in CONTROL_ICONS else "human"
        self.who.set_glyph(CONTROL_ICONS[control], frame_colours()[2], tr(CONTROL_NOTES[control]))
        self.strip.setToolTip(safe_tooltip(tr(CONTROL_NOTES[control]) + ("\n" + tr(ESC_NOTE) if self.in_window else "")))
        self.draw_link()
        self.restore.setVisible(self.maximised())
        frame, background, text = frame_colours()
        widgets.set_sheet(self.strip, f"QWidget#browserFrameStrip {{ background: {background}; }} "
                                      f"QLabel#browserFrameTitle, QLabel#browserFrameWho {{ color: {text}; "
                                      "font-weight: 600; } "
                                      f"QLabel#browserTorBadge {{ background: {TOR_MARK}; color: #ffffff; "
                                      "border-radius: 3px; padding: 1px 6px; font-weight: 600; }")
        self.setAccessibleName(self.frame_title())
        self.ring.update()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self.ring.setGeometry(self.rect())
        self.ring.raise_()

    def frame_text(self):
        """What the frame says, in one line (tests, the log)."""
        return " · ".join(part for part in (self.heading.whole_text(), self.tor_badge.text() if self.tor else "",
                                            tr(CONTROL_SHORT.get(self.control, CONTROL_SHORT["human"]))) if part)

    def set_in_window(self, in_window):
        """In a window of its own plain Esc closes the window (Shift+Esc goes to the browser); in a tab every key is
        the browser's."""
        self.in_window = bool(in_window)
        self.view.esc_closes = bool(in_window)
        # (who controls it and how Esc works are on the strip, as an icon and a tooltip: not a line that only says it)
        self.note.setText((tr(TOR_BROWSER_NOTE) if self.kind == "torbrowser" else
                           tr(TOR_NOTE, name=KIND_NAMES.get(self.tor, "Chromium")) if self.tor else "")
                          + (" " if self.kind == "torbrowser" or self.tor else "") + self.where_text())
        self.refresh_maximise()
        self.refresh_frame()

    def where_text(self):
        """Where 127.0.0.1 is (the user, 2026-11-28: the browser reached Cairn at 127.0.0.1:8000): the page it opens
        on, the sandbox's own loopback, the ports of your machine released to it."""
        where = self.where or {}
        found = []
        if where.get("opens") and where.get("address"):
            found.append(tr("It opens on {page} ({address} is this sandbox, not your machine).",
                            page=tr(OPENS[where["opens"]]), address=where["address"]))
        found.append(tr("127.0.0.1 in this browser is the sandbox's own loopback - what the agent, Cairn or a service "
                        "serves there -, never your machine's."))
        if where.get("host_ports"):
            found.append(tr("Except the ports released to your machine's loopback: {ports} (--allow-host-port).",
                            ports=", ".join(str(port) for port in where["host_ports"])))
        return " ".join(found)

    # -- maximised --

    def maximised(self):
        if self.in_window:
            window = self.window()
            return bool(window.isMaximized() or window.isFullScreen())
        return self.place is not None

    def refresh_maximise(self):
        on = self.maximised()
        self.maximise.setChecked(on)
        self.maximise.setText(tr("Restore") if on else tr("Maximize"))
        self.maximise.setToolTip(
            tr("Back to its size (Shift+F11)") if on else
            tr("The browser fills the screen, in its frame (Shift+F11)") if self.in_window else
            tr("The browser fills this window, in its frame (Shift+F11); Restore puts it back"))
        if hasattr(self, "restore"):
            self.restore.setVisible(on)

    def toggle_maximised(self):
        """Maximise or Restore (the button, the strip's Restore, Shift+F11, the right click)."""
        if self.in_window:
            window = self.window()
            if window.isMaximized() or window.isFullScreen():
                window.showNormal()
            else:
                window.showMaximized()
        elif self.place is None:
            self.maximise_in(self.window())
        else:
            self.restore_view()
        self.refresh_maximise()
        applog.log("INFO", "browser", f"the browser of {self.name or '?'}: "
                                      + ("maximised" if self.maximised() else "back to its size"))
        self.view.setFocus()

    def toggle_full_screen(self):
        """In a window of its own: the whole screen, still in its frame."""
        if not self.in_window:
            return
        window = self.window()
        window.showNormal() if window.isFullScreen() else window.showFullScreen()
        self.refresh_maximise()

    def maximise_in(self, host):
        """The view over the whole of HOST (the app's window, the Operator's), its place held (MaximisedPlace) in its
        tab or pane - whose layout is not changed otherwise."""
        parent = self.parentWidget()
        layout = parent.layout() if parent is not None else None
        if layout is None or host is None or host is self:
            return False
        place = MaximisedPlace(self)
        if layout.replaceWidget(self, place) is None:
            place.deleteLater()
            return False
        overlay = QWidget(host)
        overlay.setObjectName("browserMaximised")
        overlay.setAutoFillBackground(True)
        inside = QVBoxLayout(overlay)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addWidget(self)
        overlay.setGeometry(host.rect())
        self.place, self.overlay, self.host = place, overlay, host
        host.installEventFilter(self)  # (that window's resizes only: the overlay follows them)
        overlay.show()
        self.show()
        overlay.raise_()
        return True

    def restore_view(self):
        """Back to its place (its tab, its pane)."""
        place, overlay, host = self.place, self.overlay, self.host
        if place is None:
            return
        self.place = self.overlay = self.host = None
        with contextlib.suppress(RuntimeError):
            host.removeEventFilter(self)
        with contextlib.suppress(RuntimeError):
            overlay.layout().removeWidget(self)
            home = place.parentWidget()
            if home is not None and home.layout() is not None:
                home.layout().replaceWidget(place, self)
                self.show()
            else:
                self.setParent(None)
        for gone in (place, overlay):
            with contextlib.suppress(RuntimeError):
                gone.hide()
                gone.deleteLater()

    def eventFilter(self, watched, event):  # noqa: N802
        if watched is self.host and event.type() == QEvent.Type.Resize and self.overlay is not None:
            self.overlay.setGeometry(self.host.rect())
        return False

    # -- the display's size --

    def size_key(self):
        return str(self.instance_key or self.name or self.path)

    def size_choice(self):
        """"fit", (width, height) or None (as it started) - kept per session."""
        value = saved_sizes().get(self.size_key())
        if value == "fit":
            return "fit"
        if isinstance(value, str) and "x" in value:
            with contextlib.suppress(ValueError):
                width, height = (int(part) for part in value.split("x", 1))
                return width, height
        return None

    def choose_size(self, value):
        """VALUE ("fit" or (width, height)) for this session's browser from now on, applied at once."""
        save_size(self.size_key(), "fit" if value == "fit" else f"{value[0]}x{value[1]}")
        applog.log("INFO", "browser", f"the browser of {self.name or '?'}: its display "
                                      + ("fits the view" if value == "fit" else f"at {value[0]}x{value[1]}"))
        if self.older():
            # (its runtime keeps the size it started with: its browser started again - asked first -, which takes
            # the size kept just now once it is connected; dead-end round R07: greyed, "stop and start it again")
            self.start_again()
            return
        self.apply_size()

    def older(self):
        """Whether this machine's browser was started by an older sandbox-ai, whose display keeps its size until the
        browser starts again (resizable's reason)."""
        able, _why = self.resizable()
        return not able and self.forward is None and self.state is None and bool(self.name)

    def folder(self):
        """The display's folder: where its runtime writes DISPLAY_STATE and takes the requests (display_folder)."""
        return display_folder(self.path)

    def resizable(self):
        """(True, None) when the display can change its size, else (False, why)."""
        if self.forward is not None:
            # Another host's browser: its display is asked there (`sandbox-ai browser size START WxH`: apply_size) -
            # audit r4 P21: it said "its display keeps its size there". Its bounds are the display's own there.
            self.state = None
            if not self._name:
                return False, tr("The start of this browser is not known yet.")
            return True, None
        self.state = display_state(self.folder())
        if self.state is None:
            return False, tr("Its browser was started by an older sandbox-ai, which keeps the display's size (it is "
                             "scaled to the view): stop and start its browser again.")
        if not self.state["resizable"]:
            return False, tr("Its display keeps its size: {why}", why=self.state.get("why") or "?")
        return True, None

    def wanted_size(self):
        choice = self.size_choice()
        if choice == "fit":
            ratio = self.view.devicePixelRatioF() or 1.0
            return bounded(self.view.width() * ratio, self.view.height() * ratio, self.state)
        if isinstance(choice, tuple):
            return bounded(*choice, self.state)
        return None

    def apply_size(self):
        """The size chosen (fit: the view's, in its pixels), asked of the display when it differs from the one shown."""
        if not self.client.ready or self.down:
            return
        able, _why = self.resizable()
        wanted = self.wanted_size() if able else None
        image = self.client.image
        if wanted is None or (image.width(), image.height()) == wanted or wanted == self.size_asked:
            return
        if self.forward is not None:
            self.size_there(wanted)
            return
        try:
            request_size(self.folder(), *wanted)
        except (OSError, ValueError) as exc:
            self.say(tr("The display's size could not be asked for: {why}", why=error_words(exc)), LINK_INFO)
            return
        self.size_asked = wanted
        self.size_timer.start()
        applog.log("INFO", "browser", f"the browser of {self.name or '?'}: its display asked for {wanted[0]}x"
                                      f"{wanted[1]}")

    def size_there(self, wanted):
        """The size WANTED asked of the display of a browser on another host: `sandbox-ai browser size START
        WIDTHxHEIGHT` there, in the background; what it refuses is said."""
        sai, host, start = self.forward.sai, self.forward.host, self._name
        me = __import__("weakref").ref(self)
        self.size_asked = wanted
        # (the check belongs to the size asked last and starts with its answer: one started by the answer to the size
        # before fired while this one's answer was on its way - "did not take" for ~5 s, then it was taken; check s1
        # of 2027-01-01, fast Fit resizes)
        self.size_timer.stop()

        def done(result, error):
            panel = me()
            if panel is None or panel.size_asked != wanted:
                # (asked again since - Fit follows the view as it is resized -: the last one's answer counts; a late
                # "did not take" of one before it was said while the display had the size asked last - live on the
                # Mac 2027-01-01)
                return
            status, out, err = (1, "", str(error)) if error is not None else result
            if status != 0:
                panel.size_asked = None
                panel.failed_again = lambda: panel.size_there(wanted)
                # (a notice with a fix stays until it is pressed or another takes its place: settle)
                panel.say(tr("The display's size could not be asked for: {why}",
                             why=printable_text(refusal_words(out, err))[-1500:]), LINK_INFO)
                return
            panel.size_timer.start()
        applog.log("INFO", "browser", f"the browser of {start} on {host}: its display asked for {wanted[0]}x"
                                      f"{wanted[1]} there")
        widgets.background(lambda: sai.host_run(host, "browser", "size", start, f"{wanted[0]}x{wanted[1]}", "--json",
                                                timeout=60), owner=self, timeout=90, done=done)

    def size_shown(self):
        image = self.client.image
        if self.size_asked == (image.width(), image.height()):
            self.size_timer.stop()
            self.size_asked = None
        if self.client.ready and self.link_state != LINK_INFO:  # (a notice shown stays its time: settle)
            self.say_connected(image.width(), image.height())

    def size_not_shown(self):
        wanted, self.size_asked = self.size_asked, None
        if wanted is not None:
            state = display_state(self.folder()) or {}
            self.say(tr("The display did not take {width}×{height}: {why}", width=wanted[0], height=wanted[1],
                        why=state.get("why") or tr("its runtime did not answer")), LINK_INFO)

    def view_resized(self):
        if self.size_choice() == "fit":
            self.fit_timer.start()

    def size_commands(self):
        """[(key, text, enabled, checked, why, callback)] of Display size (the bar's menu and the right click)."""
        able, why = self.resizable()
        if self.older():  # (a click starts its browser again, asked first, with the size chosen: choose_size)
            able, why = True, fix_tip(why)
        choice = self.size_choice()
        found = [("fit", tr("Fit the display to the view"), able, choice == "fit", why,
                  lambda: self.choose_size("fit"))]
        for width, height in DISPLAY_SIZES:
            found.append((f"{width}x{height}", tr("{width}×{height}", width=width, height=height), able,
                          choice == (width, height), why, lambda w=width, h=height: self.choose_size((w, h))))
        other = isinstance(choice, tuple) and choice not in DISPLAY_SIZES
        found.append(("other", tr("Other size…") if not other else tr("Other size: {width}×{height}…", width=choice[0],
                                                                      height=choice[1]),
                      able, other, why, self.ask_size))
        return found

    def ask_size(self):
        """Other size…: WIDTH×HEIGHT typed (within the display's bounds), for this session's browser from now on."""
        from PySide6.QtWidgets import QInputDialog
        self.resizable()
        low, high = (self.state or {}).get("min") or MIN_DISPLAY, (self.state or {}).get("max") or MAX_DISPLAY
        image = self.client.image
        now = f"{image.width()}x{image.height()}" if not image.isNull() else ""
        text, ok = QInputDialog.getText(
            self, tr("Display size"), shown_as_text(tr(
                "The browser's display as WIDTH×HEIGHT, from {low} to {high} (e.g. 1600x1000):",
                low=f"{low[0]}×{low[1]}", high=f"{high[0]}×{high[1]}")), text=now)
        if not ok:
            return False
        wanted = parse_size(text, low, high)
        if wanted is None:
            self.say(tr("Not a size the display can have: {text} (from {low} to {high})", text=printable_text(text)[:40],
                        low=f"{low[0]}×{low[1]}", high=f"{high[0]}×{high[1]}"), LINK_INFO)
            return False
        self.choose_size(wanted)
        return True

    def fill_size_menu(self):
        self.size_menu.clear()
        for _key, text, enabled, checked, why, callback in self.size_commands():
            action = self.size_menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(checked)
            action.setEnabled(enabled)
            if why:
                action.setToolTip(safe_tooltip(why))
            action.triggered.connect(lambda _=False, c=callback: c())
        self.size_menu.setToolTipsVisible(True)

    # -- the right click: the bar's and the strip's commands --

    def commands(self):
        """[(key, text, enabled, checked or None, why, callback) or None] of the right click on the bar and the strip:
        the same commands as their buttons."""
        on = self.maximised()
        found = [("maximise", tr("Restore") if on else tr("Maximize"), True, None, None, self.toggle_maximised)]
        if self.in_window:
            full = self.window().isFullScreen()
            found.append(("full-screen", tr("Leave full screen") if full else tr("Full screen"), True, None, None,
                          self.toggle_full_screen))
        found.append(None)
        found += [(key, text, enabled, checked, why, callback)
                  for key, text, enabled, checked, why, callback in self.size_commands()]
        if self.kind == "torbrowser":
            found += [None, ("identity", tr("New identity"), True, None, None, self.new_identity)]
        found += [None, ("share", tr("Share the clipboard"), True, self.share.isChecked(), None,
                         lambda: self.share.setChecked(not self.share.isChecked())),
                  ("reconnect", tr("Reconnect"), True, None, None, self.reconnect)]
        if not self.back.isHidden():
            found.append(("back", tr("Back into the tabs"), True, None, None, self.back.click))
        return found

    def contextMenuEvent(self, event):  # noqa: N802 - (the view's own right click is the browser's: VncView)
        menu = QMenu(self)
        for entry in self.commands():
            if entry is None:
                menu.addSeparator()
                continue
            _key, text, enabled, checked, why, callback = entry
            action = menu.addAction(text)
            action.setEnabled(enabled)
            if checked is not None:
                action.setCheckable(True)
                action.setChecked(checked)
            if why:
                action.setToolTip(safe_tooltip(why))
            action.triggered.connect(lambda _=False, c=callback: c())
        menu.setToolTipsVisible(True)
        from .widgets import exec_dropped
        exec_dropped(menu, event.globalPos())

    def new_identity(self):
        """Tor Browser of this run started anew (NEW_IDENTITY beside its VNC socket, 0600, replaced at once): its
        container takes it within a second. True when asked."""
        if self.forward is not None:  # (another host's browser: its tor takes new circuits there - tor new-identity)
            return self.new_identity_there()
        try:
            write_request(self.folder(), NEW_IDENTITY, "1\n")
        except OSError as exc:
            self.say(tr("No new identity: {why}", why=error_words(exc, named=False)), LINK_INFO)
            return False
        applog.log("INFO", "browser", f"the browser of {self.name or '?'}: a new identity asked for (Tor Browser)")
        self.say(tr("A new identity: Tor Browser starts again…"), LINK_INFO)
        return True

    def new_identity_there(self):
        """The browser on another host: `sandbox-ai tor new-identity START` there (tor's NEWNYM), in the background;
        its answer said. True when asked."""
        indicator = self.tor_indicator
        sai = getattr(indicator, "sai", None) or self.forward.sai
        host = getattr(indicator, "host", None) or self.forward.host
        start = getattr(indicator, "start", None) or self._name
        if not start or sai is None:
            self.say(tr("No new identity: the start of this browser is not known yet."), LINK_INFO)
            return False
        me = __import__("weakref").ref(self)

        def done(result, error):
            panel = me()
            if panel is None:
                return
            if error is not None:
                panel.say(tr("No new identity: {why}", why=printable_text(str(error))[-200:]), LINK_INFO)
                return
            message = result.get("message") if isinstance(result, dict) else ""
            panel.say(printable_text(str(message or tr("New circuits on {host}.", host=printable(host))))[:200],
                      LINK_INFO)
        applog.log("INFO", "browser", f"the browser of {self.name or '?'} on {host}: a new identity asked for (tor)")
        self.say(tr("A new identity…"), LINK_INFO)
        widgets.background(lambda: sai.tor_new_identity(host, start), owner=self, timeout=120, done=done,
                           what=f"a new Tor identity for {start} on {host}")
        return True

    # -- the link to the display: an icon, words only for what needs them --

    def say(self, text, state):
        """TEXT about the link to the display in STATE (LINK_*): the icon's colour and its words on hover always, the
        line of words only while it says something that is not "connected" (a notice goes by itself after NOTICE_MS)."""
        self.link_state = state
        self.status.setText(text)
        shown = state != LINK_OK and bool(text)
        self.status.setVisible(shown)
        self.bar_layout.setStretch(1, 1 if shown else 0)
        self.bar_layout.setStretch(2, 0 if shown else 1)
        waiting = state == LINK_WAIT and self.reconnecting
        self.again.setEnabled(not waiting)
        self.again.setText(tr("Reconnecting…") if waiting else tr("Start it again") if self.gone else tr("Reconnect"))
        if state == LINK_INFO:
            self.notice_timer.start()
        else:
            self.notice_timer.stop()
        self.draw_link()

    def draw_link(self):
        from . import theme
        key, status = LINK_ICONS.get(self.link_state, LINK_ICONS[LINK_WAIT])
        self.link.set_glyph(key, theme.color(status), self.status.text())

    def settle(self):
        """A notice has been shown long enough: back to what the link is."""
        if self.down or not self.client.ready or self.link_state != LINK_INFO:
            return
        if self.status.fix_entry() is not None:  # (a refusal with its fix beside it: it stays until it is pressed)
            return
        image = self.client.image
        self.say(tr("Connected: {width}×{height}", width=image.width(), height=image.height()), LINK_OK)

    def reconnect(self):
        """Reconnect (the button, the right click): from the start, never counted against the tries an earlier loss
        used up (the user, 2026-11-29: "Neu verbinden: nichts scheint zu passieren" - after the tries were used up the
        same message came back at once, and a connection that worked looked the same as before). It says at once that
        it tries (the button too) and how it went."""
        if self.down:
            return
        self.gone = self.start_failed = False
        self.again.setToolTip(tr("Connect to the browser's display again"))
        self.retries, self.reconnecting = 0, True
        self.forward_tries, self.forward_again_on = 0, False
        self.forward_timer.stop()
        applog.log("INFO", "browser", f"the browser of {self.name or '?'}: reconnecting to its display {self.path}")
        self.say(tr("Reconnecting to the browser's display…"), LINK_WAIT)
        if self.forward is not None:
            self.forward.remake()  # (a forward that dropped is made again)
        self.connect_now()

    def no_answer(self):
        """The display took the connection and said nothing (its x11vnc hangs): given up, tried again as a loss is."""
        if self.down or self.client.ready:
            return
        applog.log("WARNING", "browser", f"the browser's display {self.path} did not answer within "
                                         f"{HANDSHAKE_MS // 1000} s")
        self.client.close()
        self.lost(tr("The browser's display did not answer"))

    def stop_trying(self):
        """Its start ended (browser_tabs.py said so in it): no try to reach its display is left running."""
        self.timer.stop()
        self.handshake.stop()
        self.forward_timer.stop()
        self.reconnecting = False

    def forward_again(self, held):
        """The forward of this host's browser ended (HELD: forward.check's kind and words): True when it is made again
        by itself in a moment - after it dropped, and on each try of those that failed, until FORWARD_AGAIN_MS is used
        up (then Reconnect, said as before). A forward that could never be made (a refused login) is not tried again."""
        if held[0] == "lost":
            self.forward_again_on = True  # (it was up: the network, the host went away)
        if not self.forward_again_on or self.forward_tries >= len(FORWARD_AGAIN_MS):
            return False
        if not self.forward_timer.isActive():
            delay = FORWARD_AGAIN_MS[self.forward_tries]
            why = (self.forward.why or "").rstrip()
            why = why + ("" if not why or why.endswith((".", "!", "?", "…")) else ".")
            self.say((why + " " if why else "") + tr(
                "It is made again by itself in {seconds} s (try {count} of {total}).", seconds=max(1, delay // 1000),
                count=self.forward_tries + 1, total=len(FORWARD_AGAIN_MS)), LINK_LOST)
            self.forward_timer.start(delay)
        return True

    def forward_retry(self):
        """A try of forward_again: the forward made again - not while its host does not answer the Sessions page's
        reads (no try spent: looked at again in FORWARD_HOST_WAIT_MS)."""
        if self.down or not self.running or self.gone or self.forward is None:
            return
        try:
            answers = bool(self.host_answers())
        except Exception as exc:  # noqa: BLE001 - (a page gone: as far as it is known, it answers)
            applog.swallowed("browser", "BrowserPanel.forward_retry: host_answers", exc)
            answers = True
        if not answers:
            self.say(tr("{host} does not answer: its browser's display is forwarded again once it does.",
                        host=printable(str(self.forward.host))), LINK_LOST)
            self.forward_timer.start(FORWARD_HOST_WAIT_MS)
            return
        self.forward_tries += 1
        applog.log("INFO", "browser", f"the browser of {self.name or '?'}: its forward from "
                                      f"{printable(str(self.forward.host))} is made again by itself (try "
                                      f"{self.forward_tries} of {len(FORWARD_AGAIN_MS)})")
        self.retries = 0
        self.forward.remake()
        self.connect_now()

    def connect_now(self):
        if self.down or getattr(self, "start_failed", False) or self.gone:  # (gone: said, until Reconnect or Start)
            return
        if not self.running:  # (its start ended: a try still due finds nothing to reach)
            self.stop_trying()
            return
        self.timer.stop()
        self.handshake.stop()
        self.client.close()
        state = display_state(self.folder())
        if state and state.get("refused"):
            # Its runtime did not start the display (or ended it): its X socket's name was another process's of the
            # pod, which the browser and this view would have talked to instead (review 2026-11-28). Not asked again.
            applog.log("WARNING", "browser", f"the browser of {self.name or '?'}: its display was refused: "
                                             f"{applog.redact(state.get('why') or '?')[:600]}")
            self.on_failed(tr("Its display was not started: {why}", why=printable_text(state.get("why") or "?")))
            return
        if self.said_gone(state):
            return
        held = self.forward.check() if self.forward is not None else None
        if held is not None and held[0] in ("lost", "failed") and self.forward_again(held):
            return  # (its ssh ended: made again by itself in a moment, a few times)
        if held is not None and (held[0] != "wait" or self.retries >= RETRIES):  # (its ssh ended: said, not retried)
            self.on_failed(held[1])
            return
        problem = socket_problem(self.path)
        if held is not None or (problem == tr("it is not there (yet)") and self.retries < RETRIES):
            self.count_try()
            applog.log("DEBUG", "browser", f"the browser's display {self.path} is not there yet (try {self.retries} "
                                           f"of {RETRIES})")
            pending = getattr(self, "ended_pending", None)
            if held is None and pending and time.monotonic() - pending[1] < ENDED_PENDING_S:
                # (its end, just said, stays while its display comes back: "Waiting for ..." took its place at the
                # next try - CI #266, on a slow machine it could not be read)
                self.say(tr("Its browser ended ({why}); it starts again.", why=pending[0]), LINK_INFO)
            else:
                self.say(held[1] if held is not None else tr("Waiting for the browser's display (it starts)…"),
                         LINK_WAIT)
            self.timer.start(RETRY_MS)
            return
        if problem:
            self.on_failed(tr("The browser's display socket {path} is refused: {why}", path=self.path, why=problem))
            return
        if self.client.open(self.path):
            self.handshake.start()

    def retarget(self, path):
        """The start runs again with another run (a resumed session): its display is at PATH now."""
        if self.forward is not None:  # (PATH is the host's: its forward is made for it, the view's socket stays)
            if self.forward.retarget(path):
                self.retries = 0
                self.connect_now()
            return
        if str(path) != self.path:
            applog.log("INFO", "browser", f"the browser of {self.name or '?'}: its display moved to {path} (a new "
                                          "run of its start)")
            self.path, self.retries = str(path), 0
            self.connect_now()

    def on_connected(self, width, height, _name):
        applog.log("INFO", "browser", f"connected to the browser's display {self.path}: {width}x{height} (control "
                                      f"{getattr(self, 'control', '?')})")
        self.retries = 0
        self.forward_tries, self.forward_again_on = 0, False
        self.handshake.stop()
        if self.reconnecting:  # (said for a moment: it did something - the display looks the same as before)
            self.reconnecting = False
            self.say(tr("Reconnected: {width}×{height}", width=width, height=height), LINK_INFO)
            self.notice_timer.start()
        else:
            self.say_connected(width, height)
        root = (display_state(self.folder()) or {}).get("root")
        if root:  # (its runtime could not run it as its own user: said here, not in the container's log alone)
            applog.log("WARNING", "browser", f"the browser of {self.name or '?'} runs as the pod's root (without "
                                             f"capabilities), not as its own user: {applog.redact(root)}")
            self.say(tr("Its browser runs as the pod's root (without capabilities), not as its own user: {why}",
                        why=root), LINK_INFO)
        self.size_asked = None
        self.apply_size()  # (the size chosen for this session: fit, or a fixed one)
        if self.isVisible():
            self.view.setFocus()
        if self.share.isChecked():
            self.clipboard_changed()
        if self.address:
            self.type_address(self.address)

    def type_address(self, url):
        """URL into the browser's address bar - Ctrl+L, the URL, Enter (Chromium's and Firefox's) - now, or once
        connected: an address of the sandbox's loopback from its terminal (a web UI in it), which only this browser
        reaches."""
        if not self.client.ready:
            self.address = str(url)
            return
        self.address = None
        applog.log("INFO", "browser", f"the browser of {self.name or '?'}: an address of the sandbox typed into its "
                                      "address bar")
        control, letter = KEYSYMS[Qt.Key.Key_Control], ord("l")
        for symbol, down in ((control, True), (letter, True), (letter, False), (control, False)):
            self.client.key(symbol, down)
        for char in str(url):
            symbol = ord(char) if ord(char) < 0x100 else 0x01000000 | ord(char)
            self.client.key(symbol, True)
            self.client.key(symbol, False)
        self.client.key(KEYSYMS[Qt.Key.Key_Return], True)
        self.client.key(KEYSYMS[Qt.Key.Key_Return], False)

    def on_failed(self, why):
        self.handshake.stop()
        self.reconnecting = False
        self.say(why, LINK_LOST)

    def lost(self, why):
        """The connection failed or was closed. While its start runs the display may come back (the browser's
        container starts it again when its x11vnc or Xvfb ended, on the same socket): connected again by itself,
        RETRIES times RETRY_MS apart at most; a server that breaks the protocol is not asked again."""
        if self.down or getattr(self, "start_failed", False) or self.gone:
            return
        if not self.running:  # (its start ended - said by its tab, which closes in a moment: no more tries, and the
            self.stop_trying()  # socket's words never over the end; live check 2027-01-01: "QLocalSocket: Remote closed")
            return
        if self.said_gone(display_state(self.folder()) if self.forward is None else None):
            return
        if self.client.protocol_error or self.retries >= RETRIES:
            self.on_failed(why)
            return
        self.count_try()
        applog.log("DEBUG", "browser", f"the browser's display {self.path}: {applog.redact(why)}; connecting again "
                                       f"(try {self.retries} of {RETRIES})")
        self.reconnecting = False  # (the first try of a Reconnect is over: the button can be pressed again)
        self.say(tr("{why} - connecting again…", why=why), LINK_WAIT)
        self.timer.start(RETRY_MS)

    def count_try(self):
        """One more try to reach the display; after STATUS_AFTER of them its start is asked whether its browser runs."""
        self.retries += 1
        if self.retries == STATUS_AFTER:
            self.ask_running()

    def ask_running(self):
        """The display does not answer: `sandbox-ai browser status` on its start's host says whether its browser's
        container still runs. One that ended - its runtime killed (the out-of-memory killer), its container stopped
        or removed: nothing in it could write why - is said as its runtime's own end is (said_gone), with how it
        ended and Start it again; never "connecting again…" for minutes (live on the Mac, 2027-01-01)."""
        from . import unlock_offer
        sai, name = unlock_offer.sai_of(self), self.name
        status = getattr(sai, "browser_status", None)
        if status is None or not name or self.down:
            return
        host = getattr(self.forward, "host", None) or "local"
        me = __import__("weakref").ref(self)

        def done(result, error):
            panel = me()
            if panel is None or panel.down or panel.gone or (panel.client.ready and panel.client.socket.state() ==
                                                             QLocalSocket.LocalSocketState.ConnectedState):
                return  # (connected again meanwhile, or said already)
            if error is not None or not isinstance(result, dict):
                applog.log("DEBUG", "browser", f"the browser of {name}: its status was not read: "
                                               f"{applog.redact(str(error or result))[:300]}")
                return
            shown = result.get("display") if isinstance(result.get("display"), dict) else {}
            gone = shown.get("gone")
            if isinstance(gone, str) and gone:
                panel.said_gone({"gone": printable_text(gone[:600])})
        widgets.background(lambda: status(host, name), owner=self, timeout=90, done=done,
                           what=f"browser status {name}")

    def said_gone(self, state):
        """STATE (display_state) says its browser is not started again (it ended too often, its runtime failed): said
        - error first, short - and not connected again. True when it was."""
        gone = (state or {}).get("gone")
        if not gone:
            return False
        applog.log("WARNING", "browser", f"the browser of {self.name or '?'} does not run: {applog.redact(gone)}")
        self.timer.stop()
        self.on_failed(tr("Its browser does not run: {why}.", why=printable_text(gone)))
        self.offer_start_again()
        return True

    def offer_start_again(self):
        """Its browser is not started again by its runtime (said_gone): the button beside the line starts it again
        from here - stopped and started on its host, then connected - instead of "Stop it and start it again (right
        click)" (audit r3 A5). Reconnect is the button's word again once it is connected."""
        self.gone = True
        self.gone_timer.start(GONE_CHECK_MS)  # (started anew from elsewhere: connected by itself - check_back)
        self.again.setEnabled(True)
        self.again.setText(tr("Start it again"))
        self.again.setToolTip(tr("Stop its browser and start it again on its host, then connect"))
        self.again.setText(tr("Start it again"))

    def check_back(self):
        """Every GONE_CHECK_MS while it says its browser does not run: `sandbox-ai browser status` on its start's host
        (in the background) - a browser started anew from elsewhere (the CLI, the web interface, another app) runs
        again: connected to it by itself, instead of "Its browser does not run" for good (live 2027-01-01)."""
        from . import unlock_offer
        sai, name = unlock_offer.sai_of(self), self.name
        status = getattr(sai, "browser_status", None)
        if self.down or not self.gone or status is None or not name or getattr(self, "checking_back", False):
            if self.down or not self.gone:
                self.gone_timer.stop()
            return
        host = getattr(self.forward, "host", None) or "local"
        me = __import__("weakref").ref(self)
        self.checking_back = True

        def done(result, error):
            panel = me()
            if panel is None:
                return
            panel.checking_back = False
            if panel.down or not panel.gone or error is not None or not isinstance(result, dict):
                return
            shown = result.get("display") if isinstance(result.get("display"), dict) else {}
            container = result.get("container") if isinstance(result.get("container"), dict) else {}
            if result.get("ok") is True and isinstance(result.get("browser"), dict) and not shown.get("gone") and \
                    container.get("running") is True:
                applog.log("INFO", "browser", f"the browser of {name} runs again (started anew elsewhere): "
                                              "connecting to it")
                panel.gone, panel.start_failed = False, False
                panel.gone_timer.stop()
                panel.again.setToolTip(tr("Connect to the browser's display again"))
                panel.reconnect()
        widgets.background(lambda: status(host, name), owner=self, timeout=90, done=done,
                           what=f"browser status {name}")

    def fixed(self):
        """The fix of what the line says is done (the store unlocked, the host updated, its commands run, the start
        resumed): what failed runs again - the start of its browser, the size asked for -, else connected again."""
        again, self.failed_again = self.failed_again, None
        (again or self.reconnect)()

    def start_again(self, asked=False):
        """offer_start_again's click: `sandbox-ai browser stop` and `browser start` (the same kind and control) for
        its start, in the background; then Reconnect. What fails is said in the line, with its fix. A start a canary
        paused: the canary's own question first (canary_pause.instead), and for its refusal (done). ASKED: after a
        fix - the question was answered."""
        from . import canary_pause, unlock_offer
        from .widgets import background
        sai, name = unlock_offer.sai_of(self), self.name
        host = getattr(self.forward, "host", None) or "local"
        if sai is None or not name:
            return self.reconnect()
        if not asked and canary_pause.instead(self, sai, host, name, lambda: self.start_again(asked=True)):
            return None
        # (its browser ended by itself, and the button said what it does: the click is the answer - asked=True)
        from .widgets import ask_first
        if not asked and not ask_first(self, "browser-stop", tr("Browser"), tr(
                "Stop the browser of {name}? Its open pages go, and with a fresh profile its cookies and history.",
                name=printable(name)), tr("Stop its browser"), detail={"asked": True}):
            return None
        self.gone, self.start_failed = False, False
        self.again.setEnabled(False)
        self.say(tr("Starting its browser again… (a minute at most)"), LINK_WAIT)

        def work():
            try:
                sai.browser_stop(host, name)
            except ValueError as exc:  # (it may be gone already: the start says what matters)
                applog.swallowed("browser", "start_again: its browser was not stopped", exc)
            return sai.browser_start(host, name, self.kind, self.control)

        def done(_result, error):
            if error is not None:
                self.timer.stop()
                # (the reason stays: nothing looks for a display that was not started - audit r6 F5: "Waiting for
                # the browser's display (it starts)…" took its place at once)
                self.start_failed, self.failed_again = True, lambda: self.start_again(asked=True)
                self.on_failed(tr("Its browser did not start: {why}", why=printable_text(str(error))[:1500]))
                self.offer_start_again()
                if canary_pause.said(str(error)) is not None:  # (the canary's own question, on the start's host)
                    canary_pause.at_once(self, str(error), lambda: self.start_again(asked=True), host)
                return
            self.reconnect()
        background(work, owner=self, work=True, timeout=900, done=done, what=f"browser restart {name}")

    def check_ended(self):
        """Every ENDED_CHECK_MS: its browser ended since the last look (its window went, its runtime starts it again):
        said, with how - never a window that closes without a word (the user's report 2026-12-21)."""
        if self.down or self.forward is not None:  # (another host's: follow_remote, at each read of its list)
            return
        state = display_state(self.folder()) or {}
        if state.get("gone"):  # (said once its connection is lost: lost, connect_now)
            return
        self.note_ended(state.get("ended"))

    def follow_remote(self, shown):
        """A browser of another host: SHOWN (remote_display) - its display's state as the host's list names it, read
        every few seconds - said as check_ended says a local one's: a new end once, and one its runtime does not start
        again (said_gone, with Start it again). Before (check 5, 2027-01-01) nothing of it was said in the tab."""
        if self.down or self.forward is None or shown is None:
            return
        if shown.get("gone"):
            if not self.gone:
                self.said_gone({"gone": shown["gone"]})
            return
        self.note_ended(shown.get("ended"))

    def note_ended(self, ended):
        """ENDED ({"why", "count"} or None): the browser's ends so far; one more than seen is said."""
        count = ended["count"] if ended else 0
        if self.ended_seen is None or count <= self.ended_seen:
            self.ended_seen = count if self.ended_seen is None or count < self.ended_seen else self.ended_seen
            return
        self.ended_seen = count
        applog.log("WARNING", "browser", f"the browser of {self.name or '?'} ended ({applog.redact(ended['why'])}; "
                                         f"{count} times); its runtime starts it again")
        # (its display went with it - an X server that ended: the "Connected" of its reconnect a moment later still
        # says it, check 5 live: the notice was gone before it could be read)
        self.ended_pending = (ended["why"], time.monotonic())
        self.say(tr("Its browser ended ({why}); it starts again.", why=ended["why"]), LINK_INFO)

    def say_connected(self, width, height):
        """Connected (at WIDTH x HEIGHT): said - with the end of its browser just before (ENDED_PENDING_S), once."""
        pending, self.ended_pending = getattr(self, "ended_pending", None), None
        why = pending[0] if pending and time.monotonic() - pending[1] < ENDED_PENDING_S else None
        if why:
            self.say(tr("Connected again: {width}×{height} - its browser had ended ({why}) and was started again.",
                        width=width, height=height, why=why), LINK_INFO)
        else:
            self.say(tr("Connected: {width}×{height}", width=width, height=height), LINK_OK)

    def share_toggled(self, on):
        if on:
            self.clipboard_changed()

    def on_cut_text(self, text):
        if self.share.isChecked():
            self.received = text  # (its own dataChanged must not send it back: an echo the server may answer again)
            QGuiApplication.clipboard().setText(text)

    def clipboard_changed(self):
        if self.share.isChecked() and self.client.ready:
            text = QGuiApplication.clipboard().text()
            if text and text != getattr(self, "received", None):
                self.client.cut(text)
            self.received = None

    def shutdown(self):
        """Its connection ends (the tab or the window closes); once."""
        if self.down:
            return
        self.down = True
        self.timer.stop()
        self.forward_timer.stop()
        self.handshake.stop()
        self.ended_timer.stop()
        self.gone_timer.stop()
        self.notice_timer.stop()
        self.fit_timer.stop()
        self.size_timer.stop()
        self.restore_view()  # (maximised: back into its place first, which its owner then removes)
        self.client.close()
        if self.forward is not None:
            self.forward.release()  # (its ssh ends with the last view that shows it)
        try:
            QGuiApplication.clipboard().dataChanged.disconnect(self.clipboard_changed)
        except (RuntimeError, TypeError):
            pass

    def closeEvent(self, event):  # noqa: N802
        self.shutdown()
        super().closeEvent(event)


class BrowserWindow(BrowserPanel):
    """The live browser of one run in a window of its own: an [x] at its top right, Esc closes it."""

    def __init__(self, title, path, control="human", parent=None, tor=None, kind=None, name="", where=None,
                 forward=None):
        super().__init__(title, path, control, parent, Qt.WindowType.Window, in_window=True, tor=tor, kind=kind,
                         name=name, where=where, forward=forward)
        from .widgets import close_controls
        self.setWindowTitle(title)
        self.setObjectName("browserWindow")
        self.resize(1080, 760)
        close_controls(self)  # an [x] at its top right, Esc closes it

    def changeEvent(self, event):  # noqa: N802 - maximised or full screen by the window manager too: said in the bar
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self.refresh_maximise()


_open = {}  # {socket path: BrowserWindow}: one window per run's browser


def refusal_words(out, err):
    """What a failing `sandbox-ai ... --json` said: the "error" of its answer on standard output ({"ok": false,
    "error": ...}, also printed over several lines), else standard error's words, else what it printed."""
    with contextlib.suppress(ValueError, RecursionError, TypeError):
        found = json.loads(out or "")
        if isinstance(found, dict) and found.get("ok") is False and isinstance(found.get("error"), str):
            return found["error"].strip()
    return (err or out or "").strip()


def remote_display(instance):
    """What the listing of another host says of the display of INSTANCE's browser (list --json browser "display":
    {"ended", "gone"}), checked; None when it says nothing (a host of an older sandbox-ai)."""
    record = getattr(instance, "record", None) or {}
    browser = record.get("browser") if isinstance(record, dict) else None
    shown = browser.get("display") if isinstance(browser, dict) else None
    if not isinstance(shown, dict):
        return None
    gone = shown.get("gone")
    return {"ended": ended_of(shown.get("ended")),
            "gone": printable_text(gone[:600]) if isinstance(gone, str) and gone else None}


def browser_record(instance):
    """The browser of a listed start (sandbox-ai list --json "browser"), or None."""
    record = getattr(instance, "record", None) or {}
    browser = record.get("browser") if isinstance(record, dict) else None
    if not isinstance(browser, dict) or browser.get("kind") not in ("chromium", "firefox", "torbrowser") or \
            browser.get("control") not in ("human", "agent", "both"):
        return None
    vnc = browser.get("vnc")
    vnc = vnc if isinstance(vnc, str) and vnc.startswith("/") and vnc.endswith("/vnc.sock") and \
        len(vnc) < NAME_LIMIT and "\n" not in vnc else None
    return {"kind": browser["kind"], "control": browser["control"], "vnc": vnc, "tor": browser.get("tor") is True,
            "where": where_of(browser)}


OPENS = {"cairn": N_("Cairn's board"), "openhands": N_("OpenHands' Agent Canvas")}
REMOTE_SOCKET = re.compile(r"/[A-Za-z0-9_.@+=,~/-]{1,4000}")  # hosts.FORWARD_REMOTE: what is forwarded, nothing else
LOOPBACK = re.compile(r"http://(127\.0\.0\.1:[0-9]{1,5})/")


def where_of(browser):
    """What the browser's record says of where it is (sandbox-ai list's "opens": the page it starts on, "host_ports":
    the ports of your machine's loopback released to the sandbox): {"opens", "address", "host_ports"}, checked."""
    opens = browser.get("opens") if isinstance(browser.get("opens"), dict) else {}
    found = LOOPBACK.fullmatch(str(opens.get("url") or ""))
    ports = browser.get("host_ports")
    ports = sorted({int(p) for p in ports if isinstance(p, int) and not isinstance(p, bool) and 0 < p < 65536}
                   )[:20] if isinstance(ports, list) else []
    return {"opens": opens.get("page") if opens.get("page") in OPENS and found else None,
            "address": found[1] if found else None, "host_ports": ports}


def tor_of(browser):
    """The browser's kind when it is behind Tor (BrowserPanel's TOR), else None."""
    return browser["kind"] if browser.get("tor") else None


def why_not(instance):
    """Why the Browser button cannot show INSTANCE's browser, or None."""
    if instance is None:
        return tr("Select a start first.")
    browser = browser_record(instance)
    if browser is None:
        return tr("This start has no browser of its own (start it with --browser).")
    if not browser.get("vnc"):
        if getattr(instance, "host", "local") != "local" and browser["control"] != "agent":
            return tr("The sandbox-ai on {host} does not report its browser's display (an older version): update it, "
                      "then try again.", host=printable(str(instance.host)))
        return tr("Only the agent drives this browser (--browser-control agent): it has no display for you.")
    if getattr(instance, "host", "local") != "local" and forward_problem(browser["vnc"]):
        return tr("The browser's display of {host} is at a path that is not forwarded: {path}",
                  host=printable(str(instance.host)), path=printable(browser["vnc"])[:200])
    # (orphaned: its launcher gone, its pod and its browser on - the listing names the browser only while its
    # container runs; check s3 of 2027-01-01: once its tab was closed it could not be opened again)
    if getattr(instance, "state", None) not in ("running", "orphaned"):
        return tr("It does not run.")
    return None


def forward_problem(path):
    """Why the socket PATH of a browser on another host is not forwarded (a host chooses it), or None."""
    return None if REMOTE_SOCKET.fullmatch(str(path)) and ".." not in str(path).split("/") else "path"


def display_problem(instance):
    """Why INSTANCE's display socket is refused (socket_problem; a start of this machine), or None - for a start of
    another host the socket is that host's: its forward is checked when it is made (browser_forward)."""
    if getattr(instance, "host", "local") != "local":
        return None
    return socket_problem(browser_record(instance)["vnc"])


def open_browser(instance, parent=None, sai=None):
    """The window of INSTANCE's browser (shown and raised; one per run). None when why_not says no (or a start of
    another host and no SAI, which makes the forward)."""
    refused = why_not(instance)
    if refused is None and getattr(instance, "host", "local") != "local" and sai is None:
        refused = tr("Its browser's display is a socket on that host: only a browser of this machine is shown here.")
    if refused is not None:
        applog.log("INFO", "browser", f"the browser of {getattr(instance, 'name', '?')} is not opened: "
                                      f"{applog.redact(refused)}")
        return None
    browser = browser_record(instance)
    path = browser["vnc"]
    if getattr(instance, "host", "local") != "local":
        path = f"{instance.host}:{path}"  # (its own key: the same socket's path on two hosts is two browsers)
    window = _open.get(path)
    try:
        if window is not None and window.isVisible():
            window.raise_()
            window.activateWindow()
            return window
    except RuntimeError:  # (deleted meanwhile)
        pass
    title = tr("Browser of {name}", name=str(getattr(instance, "name", "") or getattr(instance, "run", "")))
    forward = None
    if getattr(instance, "host", "local") != "local":
        from . import browser_forward
        forward = browser_forward.of(sai, instance, browser)
    window = BrowserWindow(title, browser["vnc"], browser.get("control") or "human", parent, tor=tor_of(browser),
                           kind=browser["kind"], name=str(getattr(instance, "name", "") or ""),
                           where=browser.get("where"), forward=forward)
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    window.destroyed.connect(lambda _=None, p=path: _open.pop(p, None))
    _open[path] = window
    window.show()
    return window
