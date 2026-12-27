"""A host whose sandbox-ai is too old: its update offered right where that is met (user 2026-12-25: "Wir wollen immer
direkt aus der App eine Lösung haben!"), never "sandbox-ai hosts update HOST --from-here" to copy.

The warning that says it has "Update sandbox-ai on HOST" beside OK (update_offer.box_button); pressed, `hosts update
HOST` runs (with this machine's copy where it has what the host lacks), an update whose sudo must ask runs in a
terminal tab of the app, and what failed runs again."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton, QWidget  # noqa: E402

from sandbox_ai_app import backend, update_offer, widgets  # noqa: E402


class Sai:
    """The SandboxAI calls the offer makes: hosts update (answered RESULT), its terminal form, this machine's update."""

    def __init__(self, result=None):
        self.result, self.updates, self.forgotten = result or {"before": "0.2.1", "after": "0.2.87"}, [], []
        self.directory = "/nonexistent/sandbox"

    def secrets_unlock(self, *_):  # (unlock_offer.sai_of takes a widget's sai that has it)
        return 0, "", ""

    def host_update(self, name, sudo=None, from_here=False, installation=None):
        self.updates.append((name, from_here))
        return self.result

    def host_update_from_here_supported(self):
        return True

    def host_update_terminal(self, name, installation=None):
        return ["ssh", "-tt", name, "sandbox-ai", "update"]

    def forget_host_options(self, name):
        self.forgotten.append(name)

    def command(self, *args):
        return ["python3", "sandbox-ai", *args]


class Window(QWidget):
    """A page inside a window that runs terminal tabs: in_terminal records them, ends each with STATUS."""

    def __init__(self, sai, status=0):
        super().__init__()
        self.sai, self.status, self.tabs = sai, status, []

    def in_terminal(self, argv, title, embedded=None, cwd=None, ended=None):
        self.tabs.append((list(argv), str(title)))
        if ended is not None:
            ended(self.status)
        return True


@pytest.fixture
def real_boxes(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    yield
    for w in QApplication.topLevelWidgets():
        if isinstance(w, (QMessageBox, QDialog)) and w.isVisible():
            w.close()
    qapp.processEvents()


def open_box():
    boxes = [w for w in QApplication.topLevelWidgets() if isinstance(w, (QMessageBox, QDialog)) and w.isVisible()
             and w.findChildren(QPushButton)]
    return boxes[-1] if boxes else None


def button(box, text):
    return next((b for b in box.findChildren(QPushButton) if b.text() == text), None)


def test_the_words_of_an_old_host_name_no_command_to_copy_and_are_known_as_too_old():
    newer = str(backend.HostTooOld("ct1", ("tor", "status"), ["tor"], needs="0.2.53"))
    older = str(backend.HostTooOld("ct2", ("session", "parts"), ["--all"]))
    for text in (newer, older):
        assert "sandbox-ai hosts update" not in text and "Hosts ›" not in text and "try again" not in text, text
    assert "ct1" in newer and "0.2.53" in newer and "--all" in older
    assert backend.too_old_said(f"Not done: {newer}\nmore") == ("ct1", True), "found inside a longer message"
    assert backend.too_old_said(older) == ("ct2", False) and backend.too_old_said("something else") is None


def test_the_warning_of_an_old_host_offers_its_update_and_runs_what_failed_again(qapp, real_boxes, wait):
    sai = Sai()
    page = Window(sai)
    again = []
    widgets.warn(page, "Not done", str(backend.HostTooOld("ct1", ("kits", "market"), ["--json"], needs="0.2.80")),
                 unlock=lambda: again.append(1))
    box = open_box()
    offer = button(box, "Update sandbox-ai on ct1")
    assert offer is not None and button(box, "OK") is not None, [b.text() for b in box.findChildren(QPushButton)]
    offer.click()
    assert wait(lambda: again)
    assert sai.updates == [("ct1", True)], "with this machine's copy: it has what ct1 lacks"
    assert sai.forgotten == ["ct1"] and again == [1]
    page.deleteLater()


def test_an_update_whose_sudo_asks_runs_in_a_terminal_tab_then_goes_on(qapp, wait):
    sai = Sai({"error": "sudo wants a password", "needs_password": True})
    page = Window(sai)
    again = []
    update_offer.run(page, sai, "ct1", lambda: again.append(1))
    assert wait(lambda: again)
    assert page.tabs == [(["ssh", "-tt", "ct1", "sandbox-ai", "update"], "ct1: update")] and sai.updates == [("ct1", False)]
    page.deleteLater()


def test_a_failed_update_is_said_and_nothing_runs_again(qapp, wait, monkeypatch):
    shown = []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", shown)
    sai = Sai({"error": "no network"})
    page = Window(sai)
    again = []
    update_offer.run(page, sai, "ct1", lambda: again.append(1))
    assert wait(lambda: shown)
    assert shown[0][0] == "Not updated" and "no network" in shown[0][1] and again == []
    page.deleteLater()


def test_this_machine_updates_in_a_terminal_tab(qapp, wait, monkeypatch):
    sai = Sai()
    page = Window(sai)
    monkeypatch.setattr(backend, "update_route", lambda directory: ("user", "/home/u/.local/lib/sandbox-ai"))
    again = []
    assert update_offer.run(page, sai, "local", lambda: again.append(1))
    assert page.tabs == [(["python3", "sandbox-ai", "update"], "Update sandbox-ai")] and again == [1]
    page.deleteLater()


def test_a_page_notice_gets_the_button_beside_it(qapp, wait):
    sai = Sai()
    page = Window(sai)
    again = []
    offer = update_offer.UpdateButton(page, lambda: again.append(1))
    assert not offer.show_for(None) and offer.isHidden()
    assert offer.show_for("ct3") and offer.text() == "Update sandbox-ai on ct3"
    offer.click()
    assert wait(lambda: again) and sai.updates == [("ct3", False)]
    page.deleteLater()


def test_a_text_that_names_the_update_command_gets_the_offer_in_any_language():
    """The older texts that still name the command (the same in every language) are offered the update too: another
    host's (sandbox-ai hosts update HOST), this machine's (sandbox-ai update); the placeholders and other update
    commands are not."""
    from sandbox_ai_app import backend
    assert backend.too_old_said("Dieses sandbox-ai hat noch keine Zeitleiste; aktualisieren mit: sandbox-ai update") \
        == ("local", False)
    assert backend.too_old_said("(update it: sandbox-ai hosts update lab-box)") == ("lab-box", False)
    assert backend.too_old_said("sandbox-ai hosts update NAME") is None
    assert backend.too_old_said("sandbox-ai update --rollback goes back") is None
    assert backend.too_old_said("sandbox-ai update mode notify") is None
    assert backend.too_old_said("nothing to do with it") is None


# -- live audit 2026-12-25, R3: a host's own "(sandbox-ai update)" hint updated THIS machine ------------------------

HOSTS_OWN_HINT = "kit web: its keys are missing: a newer sandbox-ai brings the keys (sandbox-ai update)"


def test_a_hosts_own_update_hint_updates_that_host_not_this_machine(qapp, real_boxes, wait):
    """The words name no host ("sandbox-ai update" is what the host's sandbox-ai says of itself): the button updates
    the host the page works on - where the command ran."""
    sai = Sai()
    page = Window(sai)
    page.host = lambda: "mac"
    again = []
    widgets.warn(page, "Kits", HOSTS_OWN_HINT, unlock=lambda: again.append(1))
    box = open_box()
    assert button(box, "Update sandbox-ai") is None, "never this machine for a host's words"
    offer = button(box, "Update sandbox-ai on mac")
    assert offer is not None, [b.text() for b in box.findChildren(QPushButton)]
    offer.click()
    assert wait(lambda: again)
    assert sai.updates == [("mac", False)] and page.tabs == []
    page.deleteLater()


def test_the_host_the_command_ran_on_wins_over_the_pages(qapp, real_boxes):
    sai = Sai()
    page = Window(sai)
    page.host = lambda: "mac"
    widgets.warn(page, "Kits", HOSTS_OWN_HINT, unlock_host="local")  # (a command of this machine on that page)
    assert button(open_box(), "Update sandbox-ai") is not None
    open_box().close()
    widgets.warn(page, "Kits", HOSTS_OWN_HINT, unlock_host="ct9")
    assert button(open_box(), "Update sandbox-ai on ct9") is not None
    page.deleteLater()


def test_a_warning_with_the_update_beside_ok_closes_on_escape_and_on_its_windows_close(qapp, real_boxes):
    """Full run of 0.2.87: the test above found the first box now and then - it had never closed. A QMessageBox with
    two buttons and no escape button ignores Escape and its window's close; a short text's warning is one."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    page = Window(Sai())
    for close in (lambda box: box.close(), lambda box: QTest.keyClick(box, Qt.Key.Key_Escape)):
        widgets.warn(page, "Kits", HOSTS_OWN_HINT, unlock_host="ct9")
        box = open_box()
        assert isinstance(box, QMessageBox) and button(box, "Update sandbox-ai on ct9") is not None
        close(box)
        assert open_box() is None, "the warning is still open"
    assert page.sai.updates == [], "closed, not updated"
    page.deleteLater()


def test_words_noted_for_this_machine_stay_this_machines_on_a_hosts_page(qapp, real_boxes):
    sai = Sai()
    page = Window(sai)
    page.host = lambda: "mac"
    text = backend.too_old("This sandbox-ai cannot extend images yet; update it (sandbox-ai update).", "local")
    widgets.warn(page, "Images", text)
    assert button(open_box(), "Update sandbox-ai") is not None
    page.deleteLater()
