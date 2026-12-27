"""Round-3 audit A9: a pointer to another page with nothing to press - the thing is done from the spot."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QWidget  # noqa: E402

from sandbox_ai_app import credentials_page, hosts_page, mcp_copy_view, widgets  # noqa: E402


class Sai:
    def __init__(self):
        self.added, self.hosts = [], []

    def host_add(self, name, ssh, port, identity, description, **extra):
        self.added.append((name, ssh))
        self.hosts.append(name)
        return "connection: ok"

    def remote_hosts(self):
        return list(self.hosts)


@pytest.fixture
def adding(monkeypatch):
    """Add host… answered: lab, admin@192.0.2.10; the command runs at once (no thread)."""
    class Dialog:
        def __init__(self, parent, draft=None):
            pass

        def values(self):
            return "lab", "admin@192.0.2.10", None, None, ""

        def extra(self):
            return {"command": ""}
    monkeypatch.setattr(hosts_page, "AddHostDialog", Dialog)
    monkeypatch.setattr(widgets, "exec_dropped", lambda dialog: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(hosts_page.widgets, "exec_dropped", lambda dialog: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(hosts_page, "background", lambda function, *a, done, **k: done(function(), None))


def test_add_host_from_anywhere_runs_the_hosts_pages_add_and_goes_on(qapp, adding):
    sai, then = Sai(), []
    parent = QWidget()
    assert hosts_page.add_host_from(parent, sai, lambda name, said: then.append((name, said))) is True
    assert sai.added == [("lab", "admin@192.0.2.10")] and then == [("lab", "connection: ok")]


def test_sending_a_secret_with_no_host_offers_add_a_host_and_goes_on(qapp, adding, monkeypatch):
    sai, asked, dialogs = Sai(), [], []
    parent, message = QWidget(), QLabel()
    reads = iter([[], ["local", "lab"]])
    monkeypatch.setattr(credentials_page, "background", lambda function, *a, done, **k: done(next(reads), None))
    monkeypatch.setattr(widgets, "choose", lambda p, title, text, options, **k:
                        asked.append((text, [words for _key, words in options])) or "add")

    class HostDialog:
        def __init__(self, parent, hosts, secret):
            dialogs.append(hosts)
    monkeypatch.setattr(credentials_page, "HostDialog", HostDialog)
    monkeypatch.setattr(widgets, "exec_dropped", lambda dialog: QDialog.DialogCode.Rejected
                        if isinstance(dialog, HostDialog) else QDialog.DialogCode.Accepted)
    credentials_page.send_then(parent, sai, "api-key", message, None, lambda host: None)
    assert asked == [("No other host is known.", ["Add a host…"])]
    assert sai.added == [("lab", "admin@192.0.2.10")]
    assert dialogs == [["lab"]], "then the question which host, with the one added"


def test_the_mcp_copy_dialog_adds_a_host_from_itself(qapp, adding, monkeypatch):
    sai = Sai()

    class Bare(QWidget):
        add_host = mcp_copy_view.McpCopyDialog.add_host
    dialog = Bare()
    dialog.sai = sai
    dialog.target_choice = QtWidgets.QComboBox(dialog)
    dialog.target_choice.addItem("No other host", None)
    dialog.target_choice.setEnabled(False)
    dialog.add_host_button = QPushButton(dialog)
    assert dialog.add_host() is True
    assert dialog.target_choice.isEnabled() and dialog.target_choice.currentData() == "lab"
    assert dialog.add_host_button.isHidden()


def test_a_greyed_control_that_names_a_setting_opens_it(qapp):
    opened = []

    class Window(QWidget):
        def open_settings(self, **where):
            opened.append(where)

    class Page(QWidget):
        settings_fix = hosts_page.HostsPage.settings_fix
    window = Window()
    page = Page(window)
    button = QPushButton("Roll back…", page)
    widgets.set_enabled(button, False, "This machine: Settings › Updates › Roll back…",
                        fix=page.settings_fix(updates=True))
    assert button.isEnabled() and button.property("fix") == "true"
    widgets.press(button)
    for _ in range(3):
        qapp.processEvents()
    assert opened == [{"updates": True}]
    # (the window is asked at the click since audit r8: a page set up before it is in its window gets its fix too;
    # without a window the click opens nothing)
    Page().settings_fix(tab="Storage")()
    assert opened == [{"updates": True}]
