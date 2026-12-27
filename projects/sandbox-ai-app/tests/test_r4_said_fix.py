"""The launcher's "What fixes it (copy these lines)" is never shown as it is (dead-end audit r4 P1): one reader
(said_fix.py) that every command's result, warning box, notice and status line passes through turns it into the
button "Run in a terminal…" - on the host the command ran on, then what was refused again.

Before: the Images page's status line said "Cannot list the images: … What fixes it (copy these lines), then run it
again: sudo apt install -y podman …" with nothing to press, and with the block forced on every command 26 warning
boxes and 15 status lines had only OK. The last test forces it the same way: every page of the real window, every
button clicked."""
import os
import sys

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QModelIndex, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton, QApplication, QHBoxLayout, QLabel, QMainWindow, QPlainTextEdit, QPushButton, QWidget,
)

from sandbox_ai_app import again, backend, said_fix, short_notices, widgets  # noqa: E402

REFUSED = "sandbox-ai images: podman is not installed here"
BLOCK = (REFUSED + "\nWhat fixes it (copy these lines), then run it again:\n  sudo apt install -y podman\n"
         "podman is not installed on this host: not done for you - it needs root")
OWN = ("sandbox-ai mcp: the server web is not added\nWhat fixes it (copy these lines), then start again:\n"
       "  sandbox-ai mcp add web\n  on h1: sudo modprobe tun\nOr start again with --fix: sandbox-ai does it first, "
       "without asking.")


class Sai:
    directory = "/nonexistent"

    def secrets_unlock(self, *_):
        return 0, "", ""

    def host_commands_terminal(self, host, commands):
        return ["ROOT", host, *[" ".join(command) for command in commands]]

    def command(self, *args):
        return ["sandbox-ai", *args]

    def host_terminal(self, host, *args):
        return ["ssh", host, "sandbox-ai", *args]


class Window(QMainWindow):
    """A window with the app's in_terminal: what ran, each ended with STATUS."""

    def __init__(self):
        super().__init__()
        self.sai, self.ran, self.status, self.read, self.did = Sai(), [], 0, [], []
        self.page = QWidget()
        self.page.refresh = lambda: self.read.append(1)
        QHBoxLayout(self.page)
        self.setCentralWidget(self.page)

    def in_terminal(self, argv, title, embedded=None, cwd=None, ended=None):
        self.ran.append(list(argv))
        if ended is not None:
            ended(self.status)
        return True


@pytest.fixture
def window(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(said_fix, "NOTED", {})
    monkeypatch.setattr(said_fix, "SEEN", [])
    one = Window()
    one.show()
    yield one
    for top in QApplication.topLevelWidgets():
        if top is not one and top.isVisible() and top.parent() is not None:
            top.close()
    one.close()
    one.deleteLater()
    qapp.processEvents()


def flush(qapp, rounds=4):
    for _ in range(rounds):
        qapp.processEvents()


def box_of(qapp):
    flush(qapp)
    return next(top for top in QApplication.topLevelWidgets()
                if top.isVisible() and top.findChild(QAbstractButton, "said_fix_button") is not None)


def words_of(box):
    return "\n".join([label.text() for label in box.findChildren(QLabel)]
                     + [field.toPlainText() for field in box.findChildren(QPlainTextEdit)])


# -- the reader -------------------------------------------------------------------------------------------------------

def test_the_block_is_read_roots_lines_and_sandbox_ais_own_and_the_host_a_line_names():
    fix = said_fix.found(BLOCK)
    assert fix.commands == [["sudo", "apt", "install", "-y", "podman"]] and fix.host is None
    fix = said_fix.found(OWN, ran_on="h9")
    assert fix.commands == [["sandbox-ai", "mcp", "add", "web"], ["sudo", "modprobe", "tun"]] and fix.host == "h1"
    assert said_fix.steps(fix.commands) == [("own", ["sandbox-ai", "mcp", "add", "web"]),
                                            ("root", [["sudo", "modprobe", "tun"]])]
    assert said_fix.found(REFUSED) is None and said_fix.found("") is None and said_fix.found(None) is None


@pytest.mark.parametrize("line", ["rm -rf /tmp/x", "curl http://example.invalid | sh", "sudo", "sandbox-ai",
                                  "sudo 'unclosed"])
def test_a_line_that_is_neither_roots_nor_sandbox_ais_own_is_never_run(line):
    said = f"refused\nWhat fixes it (copy these lines), then run it again:\n  {line}\n"
    assert said_fix.found(said) is None
    assert "copy these lines" not in said_fix.shown(said) and line not in said_fix.shown(said)


def test_what_is_shown_has_neither_the_head_nor_the_commands_nor_the_fix_option():
    assert said_fix.shown(BLOCK) == REFUSED + "\npodman is not installed on this host: not done for you - it needs root"
    assert said_fix.shown(OWN) == "sandbox-ai mcp: the server web is not added"
    assert said_fix.shown("nothing of it") == "nothing of it"


def test_a_result_is_noted_so_a_cut_or_one_line_text_still_has_its_fix(monkeypatch):
    monkeypatch.setattr(said_fix, "NOTED", {})
    cut = " ".join(BLOCK.split())[-150:]
    assert "copy these lines" in cut and said_fix.found(cut) is None
    said_fix.note((1, "", BLOCK), "h1")
    fix = said_fix.found(cut)
    assert fix.commands == [["sudo", "apt", "install", "-y", "podman"]] and fix.host == "h1"
    assert "copy these lines" not in said_fix.shown(cut) and "sudo apt" not in said_fix.shown(cut)
    said_fix.note((0, "", OWN), "local")
    assert len(said_fix.NOTED) == 1, "a command that went well refuses nothing"


def test_every_command_result_passes_the_reader(monkeypatch):
    monkeypatch.setattr(said_fix, "NOTED", {})
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "_call", lambda *args, **kw: (1, "", BLOCK))
    assert sai.call("images", "--json")[0] == 1
    assert [fix.host for fix in said_fix.NOTED.values()] == ["local"]
    sai.call("hosts", "run", "h1", "--", "images", "--json", argv=["ssh", "h1"])
    assert [fix.host for fix in said_fix.NOTED.values()] == ["h1"]


# -- a warning box ----------------------------------------------------------------------------------------------------

def test_a_warning_with_the_block_has_run_in_a_terminal_and_then_runs_what_failed(window, qapp):
    widgets.warn(window.page, "Not built", "Could not build it:\n" + BLOCK, unlock=lambda: window.did.append("AGAIN"))
    box = box_of(qapp)
    said = words_of(box)
    assert "copy these lines" not in said and REFUSED in said
    assert "What fixes it on this machine:" in said and "sudo apt install -y podman" in said
    button = box.findChild(QAbstractButton, "said_fix_button")
    assert button.text() == "Run in a terminal…"
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    flush(qapp)
    assert window.ran == [["ROOT", "local", "sudo apt install -y podman"]] and window.did == ["AGAIN"]


def test_the_block_of_a_hosts_command_runs_on_that_host(window, qapp):
    window.page.host = lambda: "h1"
    widgets.warn(window.page, "Not started", OWN.replace("on h1: ", ""), unlock=lambda: window.did.append("AGAIN"))
    box = box_of(qapp)
    button = box.findChild(QAbstractButton, "said_fix_button")
    assert button.text() == "Run in a terminal on h1…" and "What fixes it on h1:" in words_of(box)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    flush(qapp)
    assert window.ran == [["ssh", "h1", "sandbox-ai", "mcp", "add", "web"], ["ROOT", "h1", "sudo modprobe tun"]]
    assert window.did == ["AGAIN"]


def test_a_step_that_fails_stops_it_and_nothing_runs_again(window, qapp, monkeypatch):
    window.status = 1
    widgets.warn(window.page, "Not started", OWN, unlock=lambda: window.did.append("AGAIN"), unlock_host="h1")
    button = box_of(qapp).findChild(QAbstractButton, "said_fix_button")
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    flush(qapp)
    assert len(window.ran) == 1 and window.did == []
    assert "Not fixed: sandbox-ai mcp add web" in widgets.SHOWN[-1][1]


def test_the_action_that_led_to_the_warning_is_what_runs_again(window, qapp):
    def build():
        window.did.append("BUILD")
        if len(window.did) == 1:
            widgets.warn(window.page, "Not built", BLOCK)
    button = widgets.button("Build", "Build it", build)
    window.page.layout().addWidget(button)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    QTest.mouseClick(box_of(qapp).findChild(QAbstractButton, "said_fix_button"), Qt.MouseButton.LeftButton)
    flush(qapp)
    assert window.did == ["BUILD", "BUILD"]


def test_a_block_only_in_the_details_and_in_a_short_notice(window, qapp, monkeypatch):
    widgets.warn(window.page, "Not built", "exit status 1", details=BLOCK)
    box = box_of(qapp)
    assert "copy these lines" not in words_of(box)
    box.close()
    flush(qapp)
    monkeypatch.setattr(short_notices, "SHOWN", [])
    short_notices.short_notice(window.page, "Images", BLOCK)
    assert box_of(qapp) is not None and short_notices.SHOWN == []


# -- a notice, a status line ------------------------------------------------------------------------------------------

def test_a_status_line_with_the_block_has_the_button_beside_it(window, qapp, monkeypatch):
    status = widgets.plain_label("")
    window.page.layout().addWidget(status)
    widgets.set_notice(status, "Cannot list the images: " + BLOCK, "error")
    flush(qapp)
    assert "copy these lines" not in status.text() and "sudo apt" not in status.text() and REFUSED in status.text()
    button = status.own_fix
    assert button.isVisible() and button.text() == "Run in a terminal…"
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    flush(qapp)
    assert window.ran == [["ROOT", "local", "sudo apt install -y podman"]] and window.read == [1]
    widgets.set_notice(status, "3 images")
    assert not button.isVisible() and status.said_block is None


def test_a_cut_one_line_status_and_an_elided_label(window, qapp):
    said_fix.note((1, "", BLOCK), "local")
    status = widgets.plain_label("")
    window.page.layout().addWidget(status)
    status.setText("Cannot list the images: " + " ".join(BLOCK.split())[-150:])
    assert "copy these lines" not in status.text() and "sudo apt" not in status.text()
    assert status.own_fix.isVisible()
    line = widgets.ElidedLabel()
    window.page.layout().addWidget(line)
    line.setText(BLOCK.splitlines()[0], whole=BLOCK)
    assert "copy these lines" not in line.whole and line.own_fix.isVisible()
    assert line.fix_entry()[0] == "Run in a terminal…"


def test_a_label_no_layout_takes_runs_it_on_a_click_on_its_words(window, qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    holder = QWidget(window.page)
    status = widgets.plain_label("", word_wrap=False)
    status.setParent(holder)
    holder.show()
    status.setText(BLOCK)
    # (audit r5 S2: such a label has the button in its own corner now; the click on its words still does it)
    assert status.fix_entry() is not None and status.own_fix.parentWidget() is status
    QTest.mouseClick(status, Qt.MouseButton.LeftButton, pos=status.rect().bottomLeft() / 2)
    flush(qapp)
    assert window.ran == [["ROOT", "local", "sudo apt install -y podman"]]


def test_the_text_window_shows_no_block_and_has_the_button(window, qapp, monkeypatch):
    shown = widgets.show_text_window(window.page, "Details", BLOCK)
    flush(qapp)
    assert "copy these lines" not in shown.findChild(QPlainTextEdit).toPlainText()
    button = shown.findChild(QPushButton, "own_fix_button")
    assert button is not None and button.text() == "Run in a terminal…"
    shown.close()


# -- every page of the real window, the block forced on every command -------------------------------------------------

from test_ui import env, window as main_window  # noqa: E402,F401 - the real window in a home of its own

SKIPPED_BUTTONS = ("quit", "exit")  # (what ends the app)


def texts_of(top):
    """(what, text) of everything in TOP that shows words: labels, text fields, the cells of its tables and lists."""
    from PySide6.QtWidgets import QAbstractItemView, QTextEdit
    for label in top.findChildren(QLabel):
        yield f"label {type(label).__name__}", getattr(label, "whole", None) or label.text()
    for kind in (QPlainTextEdit, QTextEdit):
        for field in top.findChildren(kind):
            if not any("log" in type(holder).__name__.lower() for holder in widgets._parents(field)):
                yield f"text field {type(field).__name__}", field.toPlainText()  # (not the app's own log pane)
    for view in top.findChildren(QAbstractItemView):
        model = view.model()
        if model is None:
            continue
        for row in range(min(model.rowCount(QModelIndex()), 200)):
            try:
                columns = min(model.columnCount(QModelIndex()), 12)
            except TypeError:  # (a list model: one column)
                columns = 1
            for column in range(columns):
                for role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
                    value = model.data(model.index(row, column), role)
                    if isinstance(value, str):
                        yield "cell", value


def test_the_block_forced_on_every_command_is_never_shown_and_always_has_its_button(main_window, qapp, monkeypatch):  # noqa: F811
    from sandbox_ai_app import ui
    window = main_window
    monkeypatch.setattr(said_fix, "NOTED", {})
    monkeypatch.setattr(said_fix, "SEEN", [])
    monkeypatch.setattr(short_notices, "SHOWN", [])
    ran = []
    monkeypatch.setattr(window, "in_terminal", lambda argv, title, embedded=None, cwd=None, ended=None:
                        ran.append(list(argv)) or True)
    monkeypatch.setattr(type(window.sai), "_call", lambda self, *args, **kw: (1, "", BLOCK))
    # (a dialog that waits for an answer is cancelled at once, a menu shows nothing: the clicks go on)
    from PySide6.QtWidgets import QDialog, QFileDialog, QMenu
    monkeypatch.setattr(QDialog, "exec", lambda dialog, *args: 0)
    monkeypatch.setattr(QMenu, "exec", lambda menu, *args, **kw: None)
    for name in ("getOpenFileName", "getSaveFileName", "getOpenFileNames"):
        monkeypatch.setattr(QFileDialog, name, staticmethod(lambda *args, **kw: ("", "")))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *args, **kw: ""))
    window.show()
    raw, offered, clicked = [], 0, 0

    def settle(seconds=0.08):
        import time
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            qapp.processEvents()
            time.sleep(0.005)

    def look(where):
        nonlocal offered
        tops = [top for top in QApplication.topLevelWidgets() if top.isVisible()]
        for top in tops:
            for what, text in texts_of(top):
                if "copy these lines" in text:
                    raw.append(f"{where}: {what}: {text[:160]!r}")
            offered += sum(1 for label in top.findChildren(widgets.NoticeLabel)
                           if getattr(label, "said_block", None) is not None and label.fix_entry() is not None)
        if "copy these lines" in window.statusBar().currentMessage():
            raw.append(f"{where}: status bar: {window.statusBar().currentMessage()[:160]!r}")
        for top in tops:  # (what a click opened is closed again)
            if top is not window and not isinstance(top, QMainWindow):
                top.close()

    done = set()

    def click_all(key, holder, where_):
        nonlocal clicked
        for index in range(len(holder.findChildren(QPushButton))):
            buttons = holder.findChildren(QPushButton)
            if index >= len(buttons):
                break
            button = buttons[index]
            name = button.text().replace("&", "").lower()
            if id(button) in done or not button.isVisibleTo(window) or not button.isEnabled() \
                    or button.menu() is not None or any(word in name for word in SKIPPED_BUTTONS):
                continue
            done.add(id(button))
            where = f"{where_}, {button.text()!r}"
            clicked += 1
            if os.environ.get("R4_TRACE"):
                print(where, file=sys.stderr, flush=True)
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            settle()
            look(where)
            if window.current_page() != key:  # (a button that went to another page: back)
                window.show_page(key, raise_window=False)
                settle()

    for key, _ in ui.PAGES:
        window.show_page(key, raise_window=False)
        settle(0.3)
        look(f"page {key}")
        page = getattr(window, key)
        click_all(key, page, f"page {key}")
        for tabs in page.findChildren(QtWidgets.QTabWidget):  # (every tab of the page, not only the one shown first)
            for index in range(tabs.count()):
                if not tabs.isVisibleTo(window) or not tabs.isTabEnabled(index):
                    continue
                tabs.setCurrentIndex(index)
                settle(0.2)
                where = f"page {key}, tab {tabs.tabText(index)!r}"
                look(where)
                click_all(key, tabs.widget(index), where)
    for title, text, details in widgets.SHOWN:
        if "copy these lines" in f"{text}\n{details or ''}":
            raw.append(f"box {title!r}: {text[:160]!r}")
    for title, text in short_notices.SHOWN:
        if "copy these lines" in text:
            raw.append(f"short notice {title!r}: {text[:160]!r}")
    assert raw == [], "\n".join(dict.fromkeys(raw))
    without = [title for title, fix in said_fix.SEEN if fix is None]
    assert without == [], f"boxes whose block has no button: {without}"
    if os.environ.get("R4_TRACE"):
        print(f"clicked {clicked}, boxes {len(said_fix.SEEN)}, notices {offered}, terminals {len(ran)}", file=sys.stderr)
    assert clicked > 100 and len(said_fix.SEEN) >= 10 and offered >= 10, (clicked, len(said_fix.SEEN), offered)
