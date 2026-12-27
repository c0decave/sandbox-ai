"""go_to: "open page P and start action A (for host H)" - the one helper behind every text that pointed somewhere
(dead-end audits r5 S15/S16, r6 F15; the user: "Wir wollen immer direkt aus der App eine Lösung haben!").

The helper itself on a window with real widgets (a page whose button can act only a moment later, its host chooser,
its tabs), then the places wired to it or to the fix in place:

- Copy to host… / Move to host… without any host: "Add a host…" in the dialog (the Hosts page's own dialog), and
  the host added is the one chosen - not "add one on the Hosts page (sandbox-ai hosts add)".
- the project bar's state icon: a click reviews the project's file (changed, untrusted) or opens Save as project
  configuration… (none) - not "(Review and trust… on the Board page)".
- the Git logins step of the wizard: its line of commands is an explanation (the setting, off by default), and the
  way in place is a row's "typed here (kept as a secret)".

The last test is the guard of the class: a text of the app that tells the human to go to a page stands in a module
that uses go_to (or names a fix of its own), or is listed here with why it is no pointer.
"""
import ast
import pathlib
import re

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QComboBox, QMainWindow, QPushButton, QTabWidget, QVBoxLayout, QWidget  # noqa: E402

from sandbox_ai_app import go_to, hosts_page, session_transfer, ui_shell, widgets  # noqa: E402
from r6_fake import Asks, settle, wait  # noqa: E402
from test_r6_read_again import top  # noqa: E402,F401
from test_r7_canary_marked import Transfers  # noqa: E402
from test_ui import env  # noqa: E402,F401

APP = pathlib.Path(go_to.__file__).parent


class Page(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        self.hosts = QComboBox()
        for host in ("local", "h1", "h2"):
            self.hosts.addItem(host, host)
        self.tabs, self.one, self.secrets = QTabWidget(), QWidget(), QWidget()
        self.tabs.addTab(self.one, "One")
        self.tabs.addTab(self.secrets, "Secrets")
        self.add_button, self.pressed, self.called = QPushButton("Add…"), [], []
        self.add_button.clicked.connect(lambda: self.pressed.append(self.hosts.currentData()))
        for part in (self.hosts, self.tabs, self.add_button):
            layout.addWidget(part)

    def keep(self, *args):
        self.called.append(args)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.shown, self.settings, self.inner = [], [], QWidget()
        self.setCentralWidget(self.inner)

    def in_terminal(self, *_a, **_k):
        return True

    def show_page(self, key):
        if key not in ("hosts", "credentials"):
            raise KeyError(key)
        if not hasattr(self, key):
            setattr(self, key, Page())
        self.shown.append(key)

    def open_settings(self, tab=None, host=None):
        self.settings.append((tab, host))


@pytest.fixture
def window(qapp):
    one = Window()
    one.show()
    yield one
    one.close()
    one.deleteLater()
    qapp.processEvents()


def test_the_page_is_shown_its_host_and_tab_chosen_and_its_button_pressed(window, qapp):
    assert go_to.open(window.inner, "credentials", "add_button", host="h2", tab="secrets")
    page = window.credentials
    assert window.shown == ["credentials"] and page.hosts.currentData() == "h2"
    assert page.tabs.currentWidget() is page.secrets
    assert wait(qapp, lambda: page.pressed == ["h2"])


def test_a_button_that_cannot_act_yet_is_pressed_once_it_can_and_only_once(window, qapp, monkeypatch):
    monkeypatch.setattr(go_to, "STEP", 20)
    window.show_page("hosts")
    page = window.hosts
    page.add_button.setEnabled(False)
    assert go_to.open(window.inner, "hosts", "add_button")
    settle(qapp, 0.1)
    assert page.pressed == []
    page.add_button.setEnabled(True)
    assert wait(qapp, lambda: page.pressed == ["local"])
    settle(qapp, 0.15)
    assert page.pressed == ["local"]


def test_a_method_or_a_callable_is_the_action_and_settings_is_the_dialog(window, qapp):
    assert go_to.open(window.inner, "hosts", "keep", args=("a", 1))
    assert wait(qapp, lambda: window.hosts.called == [("a", 1)])
    seen = []
    assert go_to.open(window.inner, "hosts", lambda page: seen.append(page))
    assert wait(qapp, lambda: seen == [window.hosts])
    assert go_to.open(window.inner, "settings", tab="Storage", host="h1") and window.settings == [("Storage", "h1")]
    assert go_to.open(window.inner, "nowhere") is False  # (no such page: said in the log, never an exception)


def test_its_button_and_its_entry_open_the_place(window, qapp):
    one = go_to.button("Add a host…", window.inner, "hosts", "add_button")
    QTest.mouseClick(one, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: window.hosts.pressed == ["local"])
    words, act = go_to.entry("Open the Credentials page", window.inner, "credentials", host="h1")
    act()
    assert words == "Open the Credentials page" and window.credentials.hosts.currentData() == "h1"


# -- the places --

def test_a_transfer_without_any_host_adds_one_from_the_dialog(top, qapp, monkeypatch):  # noqa: F811
    Asks(monkeypatch, session_transfer)
    launcher = Transfers(monkeypatch, top.sai, "nowhere")
    hosts = [{"name": "local", "kind": "local"}]
    monkeypatch.setattr(top.sai, "host_entries", lambda: [dict(host) for host in hosts], raising=False)
    asked = []

    def add_host_from(parent, sai, then=None, source=None):
        asked.append(parent)
        hosts.append({"name": "h9", "kind": "ssh", "ssh": "admin@192.0.2.19"})
        then("h9", {})
        return True
    monkeypatch.setattr(hosts_page, "add_host_from", add_host_from)
    dialog = session_transfer.SessionTransferDialog(top.page, top.sai, "web1", owner=top.page)
    dialog.show()
    assert wait(qapp, lambda: dialog.edits)
    settle(qapp)
    assert dialog.host.host() is None and dialog.no_host.isVisible()
    assert "Hosts page" not in dialog.no_host.text() and "sandbox-ai hosts add" not in dialog.no_host.text()
    add = dialog.findChild(QPushButton, "add_host_button")
    assert add is not None and add.isVisible() and add.isEnabled() and add.text() == "Add a host…"
    QTest.mouseClick(add, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: dialog.host.host() == "h9"), dialog.host.host()
    assert asked == [dialog] and not dialog.no_host.isVisible() and not add.isVisible()
    assert launcher is not None
    dialog.close()


@pytest.mark.parametrize("state, action", [("untrusted", "review"), ("changed", "review"), ("none", "write")])
def test_the_project_bars_state_is_pressed_for_what_its_words_name(window, qapp, monkeypatch, state, action):
    did = []

    class Launch(QWidget):
        def __init__(self):
            super().__init__()
            self.write_button = QPushButton("Save as project configuration…", self)
            self.write_button.clicked.connect(lambda: did.append(("write", None)))

        def load_project(self, directory=None):
            did.append(("review", directory))
    window.launch = Launch()
    monkeypatch.setattr(window, "show_page", lambda key: window.shown.append(key))
    bar = ui_shell.ProjectBar(None)
    QVBoxLayout(window.inner).addWidget(bar)
    bar.show_project("/srv/project", state)
    settle(qapp)
    tip = bar.state.toolTip()
    assert "on the Board page" not in tip and "click" in tip.lower(), tip
    assert bar.state.focusPolicy() != Qt.FocusPolicy.NoFocus  # (the keyboard reaches it too)
    QTest.mouseClick(bar.state, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: did == [(action, "/srv/project" if action == "review" else None)]), did
    assert window.shown == ["launch"]
    did.clear()
    bar.state.setFocus()
    QTest.keyClick(bar.state, Qt.Key.Key_Return)
    assert wait(qapp, lambda: len(did) == 1), did


@pytest.mark.parametrize("state", ["trusted", "unreadable"])
def test_a_state_with_nothing_to_do_is_not_pressed(window, qapp, state):
    bar = ui_shell.ProjectBar(None)
    QVBoxLayout(window.inner).addWidget(bar)
    bar.show_project("/srv/project", state)
    QTest.mouseClick(bar.state, Qt.MouseButton.LeftButton)
    settle(qapp)
    assert window.shown == [] and "click" not in bar.state.toolTip().lower()


def test_a_server_without_a_model_to_pair_opens_the_llm_servers_page(window, qapp):
    from sandbox_ai_app import use_case_view
    pairs = use_case_view.PairList(window.inner)
    QVBoxLayout(window.inner).addWidget(pairs)
    window.show_page = lambda key: window.shown.append(key)
    pairs.set({"pairs": []})
    pairs.show()
    settle(qapp)
    assert pairs.empty.isVisible() and "page" not in pairs.empty.text()
    (button,) = [b for b in pairs.findChildren(QPushButton) if b.text() == "Open the LLM servers page"]
    assert button.isVisibleTo(pairs) and button.isEnabled()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert window.shown == ["llm"]


def test_the_wizards_line_of_commands_is_an_explanation(qapp):
    from sandbox_ai_app import wizard
    source = (APP / "wizard.py").read_text(encoding="utf-8")
    at = source.index("How a token gets here")
    assert "widgets.explanation(" in source[at - 400:at] or "explanation(" in source[at - 400:at]
    assert wizard is not None and not widgets.explanations_shown()


# -- the guard of the class --

POINTER = re.compile(r"\([\w ›]*\bpage[,)]|… on the \w+ page\b|\blook at the \w+ page\b|\bRun this in a terminal\b"
                     r"|\badd (?:it|one) on the\b")
# A module whose text matches POINTER and that neither uses go_to nor is named here fails the guard. LEFT: why its
# texts are no pointer the human is left with. OPEN: pointers known and not wired yet (the rest of S15) - an entry
# goes when its place is wired, none is added.
LEFT = {
    "files_page_04_transfers.py": "the last resort of open_terminal: no terminal tab and no terminal program at all "
                                  "(nothing can run it from here); the command is selectable in the status line",
    "board_01_model.py": "the same errors of the model, offered by fix_step.offer_images at the start",
    "board_view_03_images.py": "tooltip and empty-list words of the image list, whose own entry \"Add a service "
                               "image (Images page)…\" opens that page; the too-old text has its Update button "
                               "(too_old_texts)",
    "board_view_04_options.py": "the tooltip of the button that opens the server's Properties itself",
    "ui_launch.py": "the refusal for an image that is none of yours: images_wanted opens the Images page with it",
    "install_view.py": "a too-old text: its Update button is offered with it (too_old_texts)",
    "presets.py": "too-old texts: their Update button is offered with them (too_old_texts)",
    "images_page.py": "names its own page (\"this page\"): the list's Add is beside it",
    "guide.py": "a question's help text of the guide (descriptive)",
    "agents_live_view.py": "a question before a removal says where what is kept can be deleted later (descriptive)",
    "settings.py": "a setting's label and an explanation (the setting, off by default) that name what they are "
                   "about",
    "team_page.py": "a field's tooltip: says where the names it takes come from",
    "terminal.py": "the question at a tab's close (what attaching again means) and a status line beside the "
                   "notice that says the same in full",
    "wizard.py": "a wizard step's subtitle: names the page that shows the same servers later",
}
OPEN = {
    "board_04_capabilities.py": "an MCP node without a definition: \"add it on the MCP servers page\"",
}


def texts_of(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("tr", "N_") and node.args \
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            yield node.lineno, node.args[0].value


def test_no_text_points_to_a_page_without_a_way_there():
    left = {}
    for path in sorted(APP.glob("*.py")):
        if path.name.startswith(("help_", "tours", "tips", "videos")):
            continue  # (the Help area and the tours describe the pages: they are the manual)
        source = path.read_text(encoding="utf-8")
        hits = [(line, text) for line, text in texts_of(path) if POINTER.search(text)]
        if hits and "go_to." not in source and path.name not in LEFT and path.name not in OPEN:
            left[path.name] = [f"{line}: {text[:90]}" for line, text in hits]
    assert not left, "texts that send the human to a page, in a module without go_to (wire them, or list the " \
                     "module in LEFT with why):\n" + "\n".join(f"  {name}: {found}" for name, found in left.items())
    stale = [name for name in (*LEFT, *OPEN) if not (APP / name).is_file()
             or not any(POINTER.search(text) for _line, text in texts_of(APP / name))]
    assert not stale, f"listed, and no text of it points anywhere (any more): {stale}"
    assert len(OPEN) <= 1, "OPEN only shrinks"
