"""A status line offers the fix of what it says wherever it stands (dead-end audit r5 S2).

Before, the button came only for a label that was a direct item of its parent's top layout, and only a box layout:
a line inside a row of the page (Kits "Cannot list the kits: …", LLM servers, Activity › Canaries, Safeguards,
Workspace review, MCP tool pins), a form row (the project wizard's Model page, Add MCP server to a start) or a grid
had none; a click on the words did the update or the SSH fix, nothing for a locked store or a full disk, and the
Sessions page's one-line summary (an ElidedLabel) never looked for a locked store at all. One mechanism now
(widgets.NoticeLabel.beside): beside the label in the box layout that holds it, however deep; else in the label's
own corner."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from sandbox_ai_app import backend, ssh_offer, storage_view, unlock_offer, update_offer, widgets  # noqa: E402

LOCKED = "Cannot list the kits: sandbox-ai: the secrets are locked (encrypted with the primary password): " \
         "sandbox-ai secrets unlock"
FULL = "Could not write it: No space left on device"
BLOCK = ("Cannot list the images: sandbox-ai images: podman is not installed here\nWhat fixes it (copy these lines), "
         "then run it again:\n  sudo apt install -y podman\n")


class Sai:
    directory = "/nonexistent"

    def secrets_unlock(self, *_):
        return 0, "", ""

    def host_key_review(self, *_):
        return {}


def direct(page, label):
    QVBoxLayout(page).addWidget(label)


def row(page, label):
    outer = QVBoxLayout(page)
    line = QHBoxLayout()
    line.addWidget(QLabel("Kits"))
    line.addWidget(label, 1)
    line.addWidget(QPushButton("Refresh"))
    outer.addLayout(line)


def deep_row(page, label):
    outer = QVBoxLayout(page)
    middle = QVBoxLayout()
    line = QHBoxLayout()
    line.addWidget(label, 1)
    middle.addLayout(line)
    outer.addLayout(middle)


def form_field(page, label):
    form = QFormLayout(page)
    form.addRow("Name", QLineEdit())
    form.addRow("Model", label)


def form_row(page, label):
    form = QFormLayout(page)
    form.addRow("Name", QLineEdit())
    form.addRow(label)


def grid(page, label):
    cells = QGridLayout(page)
    cells.addWidget(QLabel("Servers"), 0, 0)
    cells.addWidget(label, 0, 1)
    cells.addWidget(QLineEdit(), 1, 1)


CONTAINERS = [direct, row, deep_row, form_field, form_row, grid]


@pytest.fixture
def page(qapp, monkeypatch):
    one = QWidget()
    one.sai, one.host, one.read = Sai(), (lambda: "h1"), []
    one.refresh = lambda: one.read.append(1)
    one.resize(700, 200)
    monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_AT", {})
    yield one
    one.close()
    one.deleteLater()
    qapp.processEvents()


def made(page, container, kind, qapp):
    label = widgets.ElidedLabel(60) if kind == "elided" else widgets.plain_label(
        "", log="test" if kind == "logged" else None)
    container(page, label)
    page.show()
    qapp.processEvents()
    return label


def fix_buttons(page):
    return [button for button in page.findChildren(QPushButton) if button.isVisibleTo(page) and button.objectName() in (
        "own_fix_button", "update_button", "ssh_fix_button", "unlock_button")]


def said_too_old():
    return backend.too_old("The sandbox-ai on h1 does not know `sandbox-ai kits list` yet: it needs a newer version.",
                           "h1", True)


def cases(monkeypatch, done):
    monkeypatch.setattr(unlock_offer, "offer", lambda parent, sai, host, then=None, note="":
                        done.append(("unlock", host)) or (then() if then else None))
    monkeypatch.setattr(update_offer, "run", lambda parent, sai, host, then=None, from_here=False:
                        done.append(("update", host)) or (then() if then else None))
    monkeypatch.setattr(storage_view, "open_dialog", lambda window, sai, host: done.append(("room", host)))
    monkeypatch.setattr(ssh_offer, "offer", lambda parent, sai, host, problem, then=None:
                        done.append((problem, host)) or (then() if then else None))
    monkeypatch.setattr(ssh_offer, "named", lambda sai, host: host)
    from sandbox_ai_app import said_fix
    monkeypatch.setattr(said_fix, "run", lambda parent, sai, host, fix, then=None, ask=False, said="":
                        done.append(("commands", host)))
    return [(LOCKED, "Unlock…", ("unlock", "h1")),
            (said_too_old(), "Update sandbox-ai on h1", ("update", "h1")),
            (FULL, "Free space on h1…", ("room", "h1")),
            (backend.ssh_noted("h1: its host key changed", "h1", "host-key-changed"), None, ("host-key-changed", "h1")),
            (BLOCK, "Run in a terminal on h1…", ("commands", "h1"))]


@pytest.mark.parametrize("kind", ["plain", "logged", "elided"])
@pytest.mark.parametrize("container", CONTAINERS, ids=lambda made_: made_.__name__)
def test_the_fix_button_stands_with_the_line_in_any_container(page, qapp, monkeypatch, container, kind):
    label = made(page, container, kind, qapp)
    done = []
    for text, words, outcome in cases(monkeypatch, done):
        del done[:]
        label.setText(text)
        qapp.processEvents()
        buttons = fix_buttons(page)
        assert len(buttons) == 1, (text[:40], [b.text() for b in buttons])
        if words:
            assert buttons[0].text() == words
        assert buttons[0].width() > 20 and buttons[0].height() > 10
        inside = buttons[0].parentWidget() is label
        if inside:  # (in the label's own corner: the words keep their room beside it)
            assert label.contentsMargins().right() >= buttons[0].width()
            assert label.rect().contains(buttons[0].geometry())
        QTest.mouseClick(buttons[0], Qt.MouseButton.LeftButton)
        qapp.processEvents()
        assert done == [outcome], text[:40]
    label.setText("12 kits")
    qapp.processEvents()
    assert fix_buttons(page) == [], "gone with the words"
    assert label.contentsMargins().right() == 0


@pytest.mark.parametrize("container", CONTAINERS, ids=lambda made_: made_.__name__)
def test_a_click_on_the_words_does_the_fix_too(page, qapp, monkeypatch, container):
    label = made(page, container, "plain", qapp)
    done = []
    for text, _words, outcome in cases(monkeypatch, done):
        del done[:]
        label.setText(text)
        qapp.processEvents()
        QTest.mouseClick(label, Qt.MouseButton.LeftButton, pos=label.rect().topLeft() + label.rect().center() / 4)
        qapp.processEvents()
        assert done == [outcome], text[:40]
    label.setText("12 kits")
    del done[:]
    QTest.mouseClick(label, Qt.MouseButton.LeftButton)
    assert done == []


def test_words_that_can_be_marked_are_not_a_button(page, qapp, monkeypatch):
    label = widgets.plain_label("", selectable=True)
    row(page, label)
    page.show()
    done = []
    cases(monkeypatch, done)
    label.setText(LOCKED)
    qapp.processEvents()
    QTest.mouseClick(label, Qt.MouseButton.LeftButton)
    assert done == [], "a click there marks text: its button is beside it"
    assert [b.text() for b in fix_buttons(page)] == ["Unlock…"]


def test_a_text_set_before_the_line_is_laid_out_gets_its_button_when_shown(page, qapp, monkeypatch):
    label = widgets.plain_label(LOCKED)
    done = []
    cases(monkeypatch, done)
    form_field(page, label)
    page.show()
    qapp.processEvents()
    assert [b.text() for b in fix_buttons(page)] == ["Unlock…"]
