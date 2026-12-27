"""A text window that shows a command's refusal has the fix of what it says in a row of its own (dead-end audit r6
F8): one class for every such window (widgets.TextWindow: show_text, show_text_window). Before, Kits › "Show what is
installed", Credentials › Publish › Kinds and the identities' check showed "… the secrets are locked …: sandbox-ai
secrets unlock" or a too-old sandbox-ai's words in a text field with Close only. And the LLM servers' list line had
no Unlock… because the page has one for another line."""
import pathlib
import re

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QPushButton  # noqa: E402

from sandbox_ai_app import again, update_offer, widgets  # noqa: E402
from r6_fake import BLOCK, LOCKED, REFUSED, Launcher, fix_button, password, settle, wait  # noqa: E402
from test_r6_read_again import top  # noqa: E402,F401 - a window with the app's terminal, a page and a real SandboxAI
from test_ui import env  # noqa: E402,F401

APP = pathlib.Path(widgets.__file__).parent


def windows():
    return [one for one in QApplication.topLevelWidgets() if isinstance(one, widgets.TextWindow) and one.isVisible()]


@pytest.mark.parametrize("modal", [True, False])
@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("mode", ["locked", "too-old", "block"])
def test_a_text_window_offers_the_fix_of_what_it_says_and_then_the_action_again(top, qapp, monkeypatch, host, mode,  # noqa: F811
                                                                             modal):
    launcher = Launcher(monkeypatch, top.sai, {host: mode})
    password(monkeypatch)
    updated, shown = [], []

    def update(parent, sai, host_, then=None, from_here=False):
        updated.append(host_ or "local")
        launcher.modes[host] = "ok"
        if then is not None:
            then()
    monkeypatch.setattr(update_offer, "run", update)

    def act():
        """A button's action: the command, and what it said in a text window."""
        def done(result, error):
            status, out, err = result
            shown.append(status)
            widgets.show_text(top.page, "Plugins", out if status == 0 else err or out, modal=modal)
        widgets.background(lambda: top.sai.host_run(host, "plugins", "--status"), owner=top.page, done=done)
    again.run(act)
    assert wait(qapp, lambda: windows())
    (window,) = windows()
    said = window.findChild(QPlainTextEdit).toPlainText()
    assert "copy these lines" not in said and (mode != "block" or REFUSED in said)
    (button,) = fix_button(window)
    words = {"locked": "Unlock…", "too-old": "Update sandbox-ai" + (" on h1" if host == "h1" else ""),
             "block": "Run in a terminal" + (" on h1" if host == "h1" else "") + "…"}[mode]
    assert button.text() == words
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)  # (the block's question: yes)
    if mode == "block":
        launcher.modes[host] = "ok"
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    assert wait(qapp, lambda: shown == [shown[0], 0]), "the action did not run again after the fix"
    if mode == "locked":
        assert launcher.sent("secrets", "unlock", host=host) and len(launcher.sent("secrets", "unlock")) == 1
    elif mode == "too-old":
        assert updated == [host]
    else:
        assert top.ran == [["ROOT", host, "sudo modprobe tun"]]
    settle(qapp)
    assert not any(window is one for one in windows()), "the window of the refusal stays open"


def test_the_window_of_a_whole_text_is_the_same_class(top, qapp, monkeypatch):  # noqa: F811
    Launcher(monkeypatch, top.sai, {})
    window = widgets.show_text_window(top.page, "Details", LOCKED)
    settle(qapp)
    assert isinstance(window, widgets.TextWindow) and [button.text() for button in fix_button(window)] == ["Unlock…"]
    plain = widgets.show_text_window(top.page, "Details", "3 kits")
    settle(qapp)
    assert fix_button(plain) == [] and not plain.fix_line.isVisible()
    window.close()
    plain.close()


def test_every_text_window_of_the_app_is_that_class():
    """The scan: no module builds a read-only text window of its own for what a command said - a QDialog whose
    QPlainTextEdit is filled from a result - but through show_text / show_text_window (TextWindow)."""
    made = {}
    for path in sorted(APP.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        count = len(re.findall(r"\bdialog\.view = QPlainTextEdit\(|view = QPlainTextEdit\((?:str\()?text", text))
        if count:
            made[path.name] = count
    assert made == {
        "widgets_01_text_messages.py": 1,  # TextWindow
        "board_problems.py": 1,  # a problem of the Board: its window has Fix… of its own (the start's fix plan)
        "settings.py": 1,  # the administrator's policy file as it is: no command's words
    }, made


# -- the places audit r6 F8 named, through the real window ------------------------------------------------------------

from test_ui import window as main_window  # noqa: E402,F401


def kits_button(window):
    return window.kits.status_button


def kinds_button(window):
    return next(box for box in window.credentials.findChildren(QtWidgets.QWidget)
                if type(box).__name__ == "PublishLoginsBox").kinds_button


def identities_button(window):
    return next(box for box in window.credentials.findChildren(QtWidgets.QWidget)
                if type(box).__name__ == "IdentitiesBox").check_button


PLACES = {"kits": ("kits", kits_button, ("plugins", "--status")),
          "kinds": ("credentials", kinds_button, ("publish-logins", "kinds")),
          "identities": ("credentials", identities_button, ("identities", "check"))}


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("place", sorted(PLACES))
def test_the_windows_of_kits_publish_kinds_and_the_identities_check_have_unlock(main_window, qapp, monkeypatch, place,  # noqa: F811
                                                                              host):
    window, (key, button_of, words) = main_window, PLACES[place]
    launcher = Launcher(monkeypatch, window.sai, {})
    password(monkeypatch)
    window.show()
    window.show_page(key, raise_window=False)
    page = getattr(window, key)
    page.hosts.load()
    page.hosts.set_host(host)
    settle(qapp, 0.4)
    button = button_of(window)
    for tabs in page.findChildren(QtWidgets.QTabWidget):  # (the tab the button is on)
        for index in range(tabs.count()):
            if tabs.widget(index).isAncestorOf(button):
                tabs.setCurrentIndex(index)
    settle(qapp, 0.3)
    launcher.modes[host] = "locked"
    launcher.refuses = lambda host_, said: said[:len(words)] == words  # (the lists are read: the action is refused)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    assert button.isEnabled(), button.toolTip()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: windows()), "no text window"
    (shown,) = windows()
    assert "secrets are locked" in shown.findChild(QPlainTextEdit).toPlainText()
    (unlock,) = fix_button(shown)
    assert unlock.text() == "Unlock…"
    before = len(launcher.sent(*words, host=host))
    QTest.mouseClick(unlock, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(launcher.sent(*words, host=host)) > before), "the action did not run again"
    assert [at for at, _ in launcher.sent("secrets", "unlock")] == [host]
    assert wait(qapp, lambda: all("secrets are locked" not in one.findChild(QPlainTextEdit).toPlainText()
                                  for one in windows()))
    for one in windows():
        one.close()


@pytest.mark.parametrize("host", ["local", "h1"])
def test_the_llm_servers_list_line_has_unlock_although_the_page_has_one_for_the_status(main_window, qapp, monkeypatch,  # noqa: F811
                                                                                     host):
    window = main_window
    launcher = Launcher(monkeypatch, window.sai, {}, refuses=lambda host_, said: said[:2] == ("llm", "list"))
    password(monkeypatch)
    window.show()
    window.show_page("llm", raise_window=False)
    page = window.llm
    settle(qapp, 0.3)
    at = page.host_box.findData(host)
    assert at >= 0
    launcher.modes[host] = "locked"
    page.host_box.setCurrentIndex(at)
    page.refresh()
    assert wait(qapp, lambda: "secrets are locked" in page.status.text()), page.status.text()
    settle(qapp, 0.2)
    buttons = [button for button in fix_button(page) if button.text() == "Unlock…"]
    assert len(buttons) == 1, [button.text() for button in fix_button(page)]
    before = len(launcher.sent("llm", "list", host=host))
    QTest.mouseClick(buttons[0], Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(launcher.sent("llm", "list", host=host)) > before), "the list was not read again"
    assert [at_ for at_, _ in launcher.sent("secrets", "unlock")] == [host]
    assert wait(qapp, lambda: "secrets are locked" not in page.status.text())
    settle(qapp, 0.2)
    assert not [button for button in fix_button(page) if button.text() == "Unlock…"]
