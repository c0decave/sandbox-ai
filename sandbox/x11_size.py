#!/usr/bin/env python3
"""The size of the sandbox's browser's display (--browser), changed while it runs: a small X11 client of its own,
standard library only, for the browser's container (browser_runtime.py; its image has no xrandr and no xdotool).

Xvfb (xorg-server 21.1, Debian bookworm's; hw/vfb/InitOutput.c since 2015, "vfb: add randr support") speaks RandR
1.2: the screen's size may change between 1x1 and the size it was started with (RRScreenSetSize only sets the
screen's width and height: its framebuffer stays the one made at the start, so the largest size is held from the
start), each size a mode of its one output "screen" (a mode it validates against that range). resize() makes the
mode WxH if it is not there, sets the CRTC to it and the screen's size around it (growing: the screen first; shrinking:
the CRTC first - a CRTC never lies outside the screen), then gives every mapped top-level window (the browser's: there
is no window manager) the whole screen. x11vnc started with -xrandr follows the screen's size and tells its viewers
(the RFB DesktopSize pseudo-encoding, which the app's viewer asks for).

The display is Xvfb's Unix socket of the browser's container (/tmp/.X11-unix/XN): no TCP, no abstract socket, no
access control of its own (none is needed: only the browser's container reaches its /tmp).
"""
import os
from pathlib import Path
import socket
import struct

RANDR = b"RANDR"
OP_GET_WINDOW_ATTRIBUTES, OP_CONFIGURE_WINDOW, OP_QUERY_TREE, OP_QUERY_EXTENSION = 3, 12, 15, 98
RR_QUERY_VERSION, RR_SET_SCREEN_SIZE, RR_GET_SCREEN_RESOURCES, RR_CREATE_MODE = 0, 7, 8, 16
RR_ADD_OUTPUT_MODE, RR_GET_CRTC_INFO, RR_SET_CRTC_CONFIG = 18, 20, 21
VIEWABLE = 2
DPI = 96  # the millimetres the screen is said to have (as Xvfb's own default)
LIMIT = 1 << 20  # bytes of a reply at most


class X11Error(Exception):
    pass


def pad(length):
    return (4 - length % 4) % 4


class Display:
    """One connection to the X server of DISPLAY (":42") through its Unix socket in FOLDER."""

    def __init__(self, display, folder="/tmp/.X11-unix", timeout=5.0):
        number = str(display).lstrip(":").split(".")[0]
        if not number.isdigit():
            raise X11Error(f"not a display: {display!r}")
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(timeout)
        try:
            self.sock.connect(str(Path(folder) / f"X{number}"))
            self.setup()
        except BaseException:
            self.sock.close()
            raise
        self.sequence = 0

    def close(self):
        self.sock.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def read(self, length):
        data = bytearray()
        while len(data) < length:
            chunk = self.sock.recv(length - len(data))
            if not chunk:
                raise X11Error("the X server closed the connection")
            data += chunk
        return bytes(data)

    def setup(self):
        self.sock.sendall(struct.pack("<cxHHHHxx", b"l", 11, 0, 0, 0))
        status, _, _major, _minor, length = struct.unpack("<BBHHH", self.read(8))
        data = self.read(length * 4)
        if status != 1:
            raise X11Error("the X server refused the connection: " + data[:200].decode("latin-1", "replace"))
        self.id_base, self.id_mask = struct.unpack_from("<II", data, 4)
        vendor_length, _max_request, screens, formats = struct.unpack_from("<HHBB", data, 16)
        offset = 32 + vendor_length + pad(vendor_length) + 8 * formats
        if screens < 1:
            raise X11Error("the X server has no screen")
        self.root, = struct.unpack_from("<I", data, offset)
        self.width, self.height = struct.unpack_from("<HH", data, offset + 20)

    def request(self, opcode, data=1, body=b"", reply=True):
        """Request OPCODE (DATA: its second byte) with BODY; its reply (all 32 + n bytes) when REPLY, else None (an
        error it causes comes with the next reply - sync() asks for one)."""
        body = body + b"\0" * pad(len(body))
        self.sock.sendall(struct.pack("<BBH", opcode, data, 1 + len(body) // 4) + body)
        self.sequence = (self.sequence + 1) & 0xFFFF
        return self.answer(self.sequence) if reply else None

    def answer(self, sequence):
        while True:
            head = self.read(32)
            kind = head[0]
            if kind == 0:
                code, = struct.unpack_from("<B", head, 1)
                raise X11Error(f"the X server answered error {code} (request {head[10]}.{head[8]})")
            if kind == 1:
                length, = struct.unpack_from("<I", head, 4)
                if length * 4 > LIMIT:
                    raise X11Error("the X server's reply is too long")
                data = head + self.read(length * 4)
                if struct.unpack_from("<H", head, 2)[0] == sequence:
                    return data
                continue
            # an event (none is selected; the server may send some all the same): skipped

    def sync(self):
        """A round trip: an error of the requests before it is raised now."""
        self.request(OP_QUERY_EXTENSION, 0, struct.pack("<Hxx", 5) + RANDR)

    # -- RandR --

    def randr(self):
        if getattr(self, "_randr", None) is None:
            name = RANDR
            reply = self.request(OP_QUERY_EXTENSION, 0, struct.pack("<Hxx", len(name)) + name)
            present, major = reply[8], reply[9]
            if not present:
                raise X11Error("the X server has no RandR")
            self._randr = major
            reply = self.rr(RR_QUERY_VERSION, struct.pack("<II", 1, 5))
            self.rr_version = struct.unpack_from("<II", reply, 8)
            if self.rr_version < (1, 2):
                raise X11Error(f"the X server's RandR is {self.rr_version[0]}.{self.rr_version[1]} (1.2 is needed)")
        return self._randr

    def rr(self, minor, body=b"", reply=True):
        return self.request(self.randr(), minor, body, reply)

    def resources(self):
        """(timestamp, config timestamp, [crtc], [output], {name: mode id})."""
        reply = self.rr(RR_GET_SCREEN_RESOURCES, struct.pack("<I", self.root))
        stamp, config, crtcs, outputs, modes, _names = struct.unpack_from("<IIHHHH", reply, 8)
        offset = 32
        crtc_ids = list(struct.unpack_from(f"<{crtcs}I", reply, offset))
        offset += 4 * crtcs
        output_ids = list(struct.unpack_from(f"<{outputs}I", reply, offset))
        offset += 4 * outputs
        infos = [struct.unpack_from("<IHHIHHHHHHHHI", reply, offset + 32 * i) for i in range(modes)]
        offset += 32 * modes
        found = {}
        for info in infos:
            length = info[11]
            found[reply[offset:offset + length].decode("latin-1")] = info[0]
            offset += length
        return stamp, config, crtc_ids, output_ids, found

    def crtc_info(self, crtc, config):
        """(x, y, width, height, mode, [outputs]) of CRTC."""
        reply = self.rr(RR_GET_CRTC_INFO, struct.pack("<II", crtc, config))
        x, y, width, height, mode, _rotation, _rotations, outputs, _possible = \
            struct.unpack_from("<hhHHIHHHH", reply, 12)
        return x, y, width, height, mode, list(struct.unpack_from(f"<{outputs}I", reply, 32))

    def make_mode(self, width, height):
        name = f"{width}x{height}".encode()
        info = struct.pack("<IHHIHHHHHHHHI", 0, width, height, 60 * width * height, width, width, width, 0, height,
                           height, height, len(name), 0)
        reply = self.rr(RR_CREATE_MODE, struct.pack("<I", self.root) + info + name)
        return struct.unpack_from("<I", reply, 8)[0]

    def screen_size(self, width, height):
        self.rr(RR_SET_SCREEN_SIZE, struct.pack("<IHHII", self.root, width, height, round(width * 25.4 / DPI),
                                                round(height * 25.4 / DPI)), reply=False)

    def set_crtc(self, crtc, stamp, config, mode, outputs):
        reply = self.rr(RR_SET_CRTC_CONFIG, struct.pack("<IIIhhIHxx", crtc, stamp, config, 0, 0, mode, 1)
                        + struct.pack(f"<{len(outputs)}I", *outputs))
        if reply[1] != 0:
            raise X11Error(f"the X server refused the size (RandR status {reply[1]})")

    def current_size(self):
        """(width, height) of the screen now (the CRTC's: the screen's size is the CRTC's after resize())."""
        _stamp, config, crtcs, _outputs, _modes = self.resources()
        if crtcs:
            _x, _y, width, height, mode, _ = self.crtc_info(crtcs[0], config)
            if mode:
                return width, height
        return self.width, self.height

    # -- the windows --

    def top_windows(self):
        """The mapped top-level windows that are not override-redirect (menus, tooltips): the browser's."""
        reply = self.request(OP_QUERY_TREE, 0, struct.pack("<I", self.root))
        count, = struct.unpack_from("<H", reply, 16)
        found = []
        for window in struct.unpack_from(f"<{count}I", reply, 32):
            try:
                attributes = self.request(OP_GET_WINDOW_ATTRIBUTES, 0, struct.pack("<I", window))
            except X11Error:  # (gone meanwhile)
                continue
            if attributes[26] == VIEWABLE and not attributes[27]:
                found.append(window)
        return found

    def fill(self, window, width, height):
        self.request(OP_CONFIGURE_WINDOW, 0, struct.pack("<IHxxiiII", window, 1 | 2 | 4 | 8, 0, 0, width, height),
                     reply=False)


def resize(display, width, height, folder="/tmp/.X11-unix"):
    """The screen of DISPLAY at WIDTH x HEIGHT (within what it was started with) and the browser's windows filling it.
    X11Error when the server cannot (no RandR 1.2, a size out of its range). Returns the windows resized."""
    with Display(display, folder) as x:
        stamp, config, crtcs, outputs, modes = x.resources()
        if not crtcs or not outputs:
            raise X11Error("the X server has no CRTC or output to resize")
        crtc, output = crtcs[0], outputs[0]
        old = x.crtc_info(crtc, config)
        name = f"{width}x{height}"
        mode = modes.get(name)
        if mode is None:
            mode = x.make_mode(width, height)
            x.rr(RR_ADD_OUTPUT_MODE, struct.pack("<II", output, mode), reply=False)
        growing = width >= old[2] and height >= old[3]
        if growing:
            x.screen_size(width, height)
            x.sync()
        x.set_crtc(crtc, stamp, config, mode, old[5] or [output])
        if not growing:
            x.screen_size(width, height)
        x.sync()
        windows = x.top_windows()
        for window in windows:
            x.fill(window, width, height)
        x.sync()
        return windows


def size_of(display, folder="/tmp/.X11-unix"):
    with Display(display, folder) as x:
        return x.current_size()


if __name__ == "__main__":  # (by hand: python3 x11_size.py :42 1600x1000)
    import sys
    if len(sys.argv) == 3:
        w, h = (int(part) for part in sys.argv[2].split("x"))
        print(resize(sys.argv[1], w, h, os.environ.get("X11_FOLDER", "/tmp/.X11-unix")))
    print(size_of(sys.argv[1]))
