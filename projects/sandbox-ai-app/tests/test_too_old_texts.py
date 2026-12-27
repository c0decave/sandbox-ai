"""Every text that says a sandbox-ai is too old offers its update, by one mechanism (dead-end audit r2 A5, S1, S2; the
user: "Wir wollen immer direkt aus der App eine Lösung haben!").

too_old_texts.TEXTS is the list; tr() notes each of them when it is put together, so the box, the label or the disabled
control that shows it offers "Update sandbox-ai on HOST" - no site has to call backend.too_old (about fifty did not).
The first test reads every text of the app: one that sounds like these and is in neither list fails here."""
import ast
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget  # noqa: E402

from sandbox_ai_app import backend, i18n, too_old_texts, update_offer, widgets  # noqa: E402

APP = Path(too_old_texts.__file__).parent


def app_texts():
    """{text: [file:line]} of every tr()/N_() text of the app's modules."""
    found = {}
    for path in sorted(APP.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and node.args and getattr(node.func, "id", getattr(node.func, "attr", "")) \
                    in ("tr", "N_", "text_in"):
                for first in node.args[:2]:
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        found.setdefault(first.value, []).append(f"{path.name}:{node.lineno}")
    return found


def test_every_text_that_sounds_too_old_is_listed_with_its_offer_or_said_to_be_something_else():
    texts = app_texts()
    assert len(texts) > 5000, "the app's texts were read"
    unlisted = {text: where for text, where in texts.items() if too_old_texts.sounds_too_old(text)
                and text not in too_old_texts.TEXTS and text not in too_old_texts.OTHER}
    assert not unlisted, (
        "texts that sound like \"this sandbox-ai is too old\" and are not in too_old_texts.TEXTS (then the update is "
        "offered with them) nor in too_old_texts.OTHER (with the reason why not):\n"
        + "\n".join(f"  {where[0]}: {text!r}" for text, where in sorted(unlisted.items(), key=lambda row: row[1])))


def test_the_lists_hold_only_texts_the_app_has_and_no_text_twice():
    texts = app_texts()
    gone = [text for text in [*too_old_texts.TEXTS, *too_old_texts.OTHER] if text not in texts]
    assert not gone, f"listed, but no text of the app any more: {gone}"
    assert not set(too_old_texts.TEXTS) & set(too_old_texts.OTHER)
    assert len(too_old_texts.TEXTS) >= 90
    for text, whose in too_old_texts.TEXTS.items():
        assert whose in (too_old_texts.LOCAL, too_old_texts.HOST, too_old_texts.PAGE)
        assert whose != too_old_texts.HOST or "{host}" in text, text
    assert all(why.strip() for why in too_old_texts.OTHER.values()), "each with its reason"


@pytest.fixture
def clean(monkeypatch):
    monkeypatch.setattr(backend, "TOO_OLD_SAID", {})
    language = i18n.language()
    yield
    i18n.set_language(language)


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
def test_tr_notes_a_listed_text_with_its_host_in_every_language(clean, language):
    i18n.set_language(language)
    there = i18n.tr("The sandbox-ai of {host} has no schedules yet; update it.", host="lab")
    assert backend.too_old_said("Schedules: " + there) == ("lab", False)
    here = i18n.tr("This sandbox-ai has no schedules yet; update it.")
    assert backend.too_old_said(here) == ("local", False)
    page = i18n.tr("That host's sandbox-ai offers no answer for a host: update it.")
    assert backend.too_old_said(page) == (None, False), "no host named: the page's (update_offer.host_for)"
    assert backend.too_old_said(i18n.tr("Close")) is None


def test_a_host_that_is_no_name_is_the_pages(clean):
    said = i18n.tr("The sandbox-ai of {host} has no schedules yet; update it.", host="this computer")
    assert backend.too_old_said(said) == (None, False)


class Sai:
    directory = "/nonexistent"

    def secrets_unlock(self, *_):
        return 0, "", ""


class Page(QWidget):
    """A page on the host HOST with a label and a button in a row."""

    def __init__(self, host="lab"):
        super().__init__()
        self.sai, self.on, self.read = Sai(), host, []
        row = QHBoxLayout(self)
        self.label = widgets.plain_label()
        self.button = QPushButton("Do")
        self.clicks = []
        self.button.clicked.connect(lambda: self.clicks.append(1))
        row.addWidget(self.label)
        row.addWidget(self.button)

    def host(self):
        return self.on

    def refresh(self):
        self.read.append(1)


@pytest.fixture
def updates(monkeypatch):
    ran = []
    monkeypatch.setattr(update_offer, "run", lambda parent, sai, host, then=None, from_here=False:
                        ran.append((host, then)) or True)
    return ran


def test_a_label_that_names_the_update_has_its_button_though_nothing_was_noted_before(qapp, clean, updates):
    """S2: `if backend.TOO_OLD_SAID` - while no text had been noted in this run, a status line never looked."""
    page = Page()
    assert not backend.TOO_OLD_SAID
    page.label.setText("This sandbox-ai has no LLM traffic log yet; update it with: sandbox-ai update")
    offer = page.label.__dict__.get("update_offer")
    assert offer is not None and not offer.isHidden() and offer.text() == "Update sandbox-ai"
    offer.click()
    assert updates and updates[0][0] == "local"
    updates[0][1]()
    assert page.read == [1], "then the page reads again"


def test_a_label_with_a_text_about_the_sandbox_ai_there_updates_the_pages_host(qapp, clean, updates):
    page = Page("lab")
    page.label.setText(i18n.tr("The sandbox-ai there does not have the system monitor yet: update it."))
    offer = page.label.__dict__["update_offer"]
    assert offer.text() == "Update sandbox-ai on lab"
    offer.click()
    assert updates[0][0] == "lab"
    page.label.setText("fine")
    assert offer.isHidden()


def test_a_box_with_such_a_text_updates_the_pages_host(qapp, clean, updates, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    page = Page("lab")
    box = QMessageBox(page)
    button = update_offer.box_button(box, page, i18n.tr("That host's sandbox-ai offers no answer for a host: "
                                                        "update it."))
    assert button is not None and button.text() == "Update sandbox-ai on lab"


def test_a_control_that_cannot_for_a_too_old_sandbox_ai_stays_enabled_and_offers_the_update(qapp, clean, updates,
                                                                                            monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    page = Page("lab")
    page.resize(400, 80)
    page.show()
    why = i18n.tr("This sandbox-ai cannot update hosts yet: update it.")
    widgets.set_enabled(page.button, False, why)
    assert page.button.isEnabled() and widgets.fix_of(page.button) is not None
    assert "cannot update hosts" in page.button.toolTip()
    QTest.mouseClick(page.button, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    QTest.qWait(20)
    assert not page.clicks, "its own action does not run"
    assert widgets.SHOWN and widgets.SHOWN[-1][0] == "Update sandbox-ai" and why in widgets.SHOWN[-1][1]
    assert [host for host, _then in updates] == ["local"]
    QTest.keyClick(page.button, Qt.Key.Key_Space)
    QTest.qWait(20)
    assert not page.clicks and len(updates) == 2
    widgets.set_enabled(page.button, True)
    assert widgets.fix_of(page.button) is None
    QTest.mouseClick(page.button, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    assert page.clicks == [1]
    updates[0][1]()
    assert page.clicks == [1, 1], "after the update: its own action, now that it can"


def test_another_reason_disables_as_before_and_a_fix_of_the_callers_is_the_click(qapp, clean):
    page = Page()
    page.show()
    widgets.set_enabled(page.button, False, "Select a row first.")
    assert not page.button.isEnabled() and widgets.fix_of(page.button) is None
    fixed = []
    widgets.set_enabled(page.button, False, "It is paused.", fix=lambda: fixed.append(1))
    assert page.button.isEnabled()
    QTest.mouseClick(page.button, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    QTest.qWait(20)
    assert fixed == [1] and not page.clicks
