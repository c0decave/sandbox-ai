"""The forcing test of dead-end audit r5 S1: whatever a session of host h1 is asked from the Sessions page, from the
dialogs its buttons open and from its Operator window, with h1 answering "the secrets are locked" / "too old: update
it" / "What fixes it (copy these lines)" to every command, each fix that comes up - the primary password's question,
"Update sandbox-ai", "Run in a terminal…" - is h1's. Never this machine's: before, all of them unlocked this
computer's store and updated this machine (the Sessions page has no host of its own, its dialogs and the Operator
window keep theirs as a plain attribute, and 68 warnings passed none).

Every button and every menu entry of the page and of what it opens is pressed once; the three doers every fix runs
through (unlock_offer.offer, update_offer.run, said_fix.run) are recorded, and so is every command (SandboxAI._call):
no `secrets unlock` and no update of this machine may be among them."""
import contextlib
import json
import os
import sys
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QDialog, QFileDialog, QInputDialog, QMainWindow, QMenu, QPushButton  # noqa: E402

from sandbox_ai_app import backend, said_fix, short_notices, unlock_offer, update_offer, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the real window in a home of its own

LOCKED = "sandbox-ai: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock\n"
OLD = "sandbox-ai: this needs a newer version: update it (sandbox-ai update)\n"
BLOCK = ("sandbox-ai: the proxy of web1 is not there\nWhat fixes it (copy these lines), then run it again:\n"
         "  sudo modprobe tun\n")
ANSWERS = {"locked": (1, "", LOCKED), "too-old": (1, "", OLD), "block": (1, "", BLOCK)}
SKIPPED = ("quit", "exit", "close")
LISTING = [{"kind": "session", "name": "web1", "session": "web1", "run": "codex-web1", "agent": "codex",
            "state": "running", "attachable": True}]


def where(args):
    if args[:2] == ("hosts", "run") and len(args) > 3:
        return args[2], tuple(args[4:] if args[3] == "--" else args[3:])
    return "local", tuple(args)


class Drive:
    """The real window with a running session web1 on h1 selected; h1 answers every command with ANSWERS[mode]."""

    def __init__(self, window, qapp, monkeypatch, mode):  # noqa: F811
        self.window, self.qapp, self.mode = window, qapp, mode
        self.asked, self.fixes, self.clicked, self.pressed, self.kept = [], [], 0, set(), None
        sai = window.sai
        monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                          {"name": "h1", "kind": "ssh", "ssh": "admin@192.0.2.10"}])

        def fake(self_, *args, timeout=120, input=None, argv=None, limit=None):
            host, words = where(args)
            self.asked.append((host, words))
            if host != "h1":
                return 0, "", ""
            if words[:2] == ("list", "--json"):
                return 0, json.dumps(LISTING), ""
            return ANSWERS[mode]
        monkeypatch.setattr(type(sai), "_call", fake)
        monkeypatch.setattr(sai, "host_terminal", lambda host, *words, **kw: ["ssh", host, "sandbox-ai", *words])
        monkeypatch.setattr(sai, "host_commands_terminal", lambda host, commands: ["ssh", host, "ROOT"])
        monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_AT", {})
        monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_RECENT", 0)  # (every warning asks: none is "asked just now")
        monkeypatch.setattr(widgets, "AUTO_FIX", True)
        monkeypatch.setattr(short_notices, "SHOWN", [])
        monkeypatch.setattr(unlock_offer, "offer", lambda parent, sai_, host, then=None, note="":
                            self.fixes.append(("unlock", host or "local")))
        monkeypatch.setattr(update_offer, "run", lambda parent, sai_, host, then=None, from_here=False:
                            self.fixes.append(("update", host or "local")))
        monkeypatch.setattr(said_fix, "run", lambda parent, sai_, host, fix, then=None, ask=False, said="":
                            self.fixes.append(("commands", host or "local")))
        drive = self

        class Box:
            def __init__(self):
                self.buttons = []

            def addButton(self, words, role):  # noqa: N802
                self.buttons.append(QPushButton(words))
                return self.buttons[-1]

            def setEscapeButton(self, button):  # noqa: N802 - (OK is every message's escape button: inform sets it)
                self.escape = button

            def press(self):
                for button in self.buttons:
                    if button.objectName() in ("update_offer_button", "said_fix_button"):
                        button.click()
        monkeypatch.setattr(widgets, "_box", lambda *args, **kw: Box())
        monkeypatch.setattr(widgets, "show_veiled", lambda box: box.press() if isinstance(box, Box) else None)
        monkeypatch.setattr(widgets, "show_modeless", lambda box: box.press() if isinstance(box, Box) else None)
        # (a dialog that waits is looked at - its fixes pressed - and cancelled; a menu shows nothing)
        monkeypatch.setattr(QDialog, "exec", lambda dialog, *args: drive.waited(dialog))
        monkeypatch.setattr(QMenu, "exec", lambda menu, *args, **kw: None)
        monkeypatch.setattr(widgets, "exec_dropped", lambda shown, *args: None if isinstance(shown, QMenu)
                            else drive.waited(shown))
        monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda parent, title, label, items, *a, **k:
                                                                  (list(items)[0] if items else "", bool(items))))
        monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("", False)))
        for name in ("getOpenFileName", "getSaveFileName", "getOpenFileNames"):
            monkeypatch.setattr(QFileDialog, name, staticmethod(lambda *args, **kw: ("", "")))
        monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *args, **kw: ""))
        monkeypatch.setattr(window, "in_terminal", lambda argv, title="", embedded=None, cwd=None, ended=None:
                            self.fixes.append(("terminal", " ".join(map(str, argv)))) or True)
        self.instance = backend.Instance("session", "session:web1", "web1", run="codex-web1", session="web1",
                                         agent="codex", state="running", host="h1",
                                         record={"kind": "session", "state": "running", "attachable": True})

    def settle(self, seconds=0.1):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.qapp.processEvents()
            time.sleep(0.005)

    def waited(self, dialog):
        dialog.show()
        self.settle(0.05)
        self.fix_buttons(dialog)
        dialog.close()
        return 0

    def fix_buttons(self, top):
        """Every fix a notice of TOP offers now is pressed (the button beside it, or the click on its words)."""
        for button in top.findChildren(QPushButton):
            if button.objectName() in ("unlock_button", "update_button", "own_fix_button") and button.isVisibleTo(top) \
                    and button.isEnabled() and id(button) not in self.pressed:
                self.pressed.add(id(button))
                button.click()
                self.settle(0.02)
        for label in top.findChildren(widgets.NoticeLabel):
            if label.isVisibleTo(top) and id(label) not in self.pressed and (
                    getattr(label, "too_old", None) and label.__dict__.get("update_offer") is None):
                self.pressed.add(id(label))
                QTest.mouseClick(label, Qt.MouseButton.LeftButton)

    def look(self):
        for top in [top for top in QApplication.topLevelWidgets() if top.isVisible()]:
            if not widgets._alive(top):
                continue
            self.fix_buttons(top)
            if top is not self.window and top is not self.kept:
                self.click_all(top, depth=1)
                with contextlib.suppress(RuntimeError):
                    if hasattr(top, "closing"):
                        top.closing = True
                    top.close()
        if self.kept is None and self.window.current_page() != "sandboxes":  # (a button that went to another page)
            self.window.show_page("sandboxes", raise_window=False)
            self.settle(0.05)

    def press(self, act, name):
        if os.environ.get("R5_TRACE"):
            print(name, file=sys.stderr, flush=True)
        self.clicked += 1
        before = len(self.fixes)
        act()
        self.settle()
        self.look()
        self.settle(0.03)
        if os.environ.get("R5_TRACE"):
            print("   ", self.fixes[before:], file=sys.stderr, flush=True)

    def click_all(self, holder, depth=0):
        try:
            self.clicks(holder, depth)
        except RuntimeError as exc:  # (what was clicked closed the window it is in)
            if "already deleted" not in str(exc):
                raise

    def clicks(self, holder, depth):
        for index in range(len(holder.findChildren(QAbstractButton))):
            buttons = holder.findChildren(QAbstractButton)
            if index >= len(buttons):
                break
            button = buttons[index]
            name = (button.text() or button.toolTip()).replace("&", "").lower()
            if id(button) in self.pressed or not button.isVisibleTo(holder.window()) or not button.isEnabled() \
                    or any(name.startswith(word) for word in SKIPPED) or button.isCheckable():
                if os.environ.get("R5_TRACE") and id(button) not in self.pressed:
                    print("  not pressed:", name[:50], button.isVisibleTo(holder.window()), button.isEnabled(),
                          file=sys.stderr)
                continue
            self.pressed.add(id(button))
            if getattr(button, "menu", lambda: None)() is not None:
                for action in button.menu().actions():
                    if action.isEnabled() and not action.isSeparator() and action.menu() is None and depth == 0:
                        self.press(action.trigger, f"{name[:40]!r} > {action.text()!r}")
                continue
            if depth:  # (inside what a button opened: pressed, its fixes looked at, nothing opened from there is driven)
                self.clicked += 1
                button.click()
                self.settle(0.05)
                self.fix_buttons(holder.window())
            else:
                self.press(lambda: QTest.mouseClick(button, Qt.MouseButton.LeftButton), repr(name[:60]))

    def check(self, least):
        local = [(kind, host) for kind, host in self.fixes if kind != "terminal" and host != "h1"]
        assert local == [], f"fixes that went to another machine than h1: {sorted(set(local))}"
        here = [words for host, words in self.asked if host == "local" and (
            words[:2] == ("secrets", "unlock") or words[:1] == ("update",))]
        assert here == [], f"this machine was unlocked or updated: {here}"
        terminal = [argv for kind, argv in self.fixes if kind == "terminal" and (
            " update" in argv or "pull --ff-only" in argv or "install.sh" in argv) and "h1" not in argv]
        assert terminal == [], f"this machine's update in a terminal: {terminal}"
        kind = {"locked": "unlock", "too-old": "update", "block": "commands"}[self.mode]
        count = sum(1 for found, _host in self.fixes if found == kind)
        assert count >= least, (count, self.clicked, sorted(set(self.fixes)))


@pytest.mark.parametrize("mode", ["locked", "too-old", "block"])
def test_every_fix_of_a_hosts_session_on_the_sessions_page_is_that_hosts(window, qapp, monkeypatch, mode):  # noqa: F811
    drive = Drive(window, qapp, monkeypatch, mode)
    page = window.sandboxes
    window.show()
    window.show_page("sandboxes", raise_window=False)
    monkeypatch.setattr(page, "current", lambda: drive.instance)
    monkeypatch.setattr(page, "several", lambda: False, raising=False)
    monkeypatch.setattr(page, "stale", lambda instance: None, raising=False)
    page.instances = {drive.instance.key: drive.instance}
    page.update_buttons()
    drive.settle(0.3)
    drive.click_all(page)
    if os.environ.get("R5_TRACE"):
        print(f"clicked {drive.clicked}, fixes {len(drive.fixes)}", file=sys.stderr)
    drive.check(least=10)


@pytest.mark.parametrize("mode", ["locked", "too-old", "block"])
def test_every_fix_in_the_operator_window_of_a_hosts_sandbox_is_that_hosts(window, qapp, monkeypatch, mode):  # noqa: F811
    from sandbox_ai_app import operator_window
    drive = Drive(window, qapp, monkeypatch, mode)
    window.show()
    window.sandboxes.instances = {drive.instance.key: drive.instance}
    opened = operator_window.OperatorWindow(window, drive.instance)
    opened.show()
    drive.kept = opened
    try:
        drive.settle(0.5)
        drive.fix_buttons(opened)
        drive.click_all(opened)
        for menu in opened.menuBar().findChildren(QMenu):
            for action in menu.actions():
                if action.isEnabled() and not action.isSeparator() and action.menu() is None \
                        and not any(word in action.text().replace("&", "").lower() for word in SKIPPED):
                    drive.press(action.trigger, f"menu {menu.title()!r} > {action.text()!r}")
        drive.fix_buttons(opened)
        if os.environ.get("R5_TRACE"):
            print(f"clicked {drive.clicked}, fixes {len(drive.fixes)}", file=sys.stderr)
        drive.check(least=2)
    finally:
        opened.closing = True
        opened.close()
        opened.deleteLater()
        drive.settle(0.1)
