"""The dialog for long messages (widgets.MessageDialog): showing the details makes room for them, nothing lies over
anything else, and hiding them works and shrinks the dialog back."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from backend_source import head_of  # noqa: E402
from sandbox_ai_app import widgets  # noqa: E402

LONG = ("sandbox-ai mcp: telegram: its catalog is not signed by a trusted key "
        "(https://raw.githubusercontent.com/c0decave/sandbox-ai-mcp/main/catalog.json.sig cannot be read), so nobody "
        "vouched that it is built from its pinned sources and works with sandbox-ai; --unsigned adds it anyway")


def rect_in(widget, dialog):
    return widget.geometry().translated(widget.parentWidget().mapTo(dialog, widget.parentWidget().rect().topLeft())) \
        if widget.parentWidget() is not dialog else widget.geometry()


def test_details_make_room_and_hide_again(qapp):
    dialog = widgets.MessageDialog(None, QMessageBox.Icon.Warning, "MCP", LONG, details="\n".join(
        f"line {n}: " + "x" * 120 for n in range(60)))
    dialog.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    dialog.show()
    QApplication.processEvents()
    closed = dialog.size()
    assert dialog.details_button.isVisible() and not dialog.details.isVisible()
    dialog.details_button.click()
    QApplication.processEvents()
    assert dialog.details.isVisible() and dialog.details_button.text() == widgets.tr("Hide details…")
    text, details, button = (rect_in(w, dialog) for w in (dialog.text, dialog.details, dialog.details_button))
    assert not text.intersects(details), (text, details)
    assert not details.intersects(button), (details, button)
    assert dialog.rect().contains(button), "the button stays inside the dialog, where it can be clicked"
    assert dialog.height() > closed.height()
    dialog.details_button.click()
    QApplication.processEvents()
    assert not dialog.details.isVisible() and dialog.details_button.text() == widgets.tr("Show details…")
    assert dialog.height() <= closed.height() + 2
    dialog.close()


def test_a_message_with_details_never_gets_qts_small_details_box(qapp):
    """User 2026-11-28 ("box mit details ist zu klein"): QMessageBox shows details in a small box of a fixed size.
    A message with details is the app's own dialog, whose details have room, wrap and can be resized."""
    box = widgets._box(None, QMessageBox.Icon.Information, "Make it a team", "web leads the team web now.",
                       "a prompt of several lines\n" * 12)
    assert isinstance(box, widgets.MessageDialog) and box.details is not None
    plain = widgets._box(None, QMessageBox.Icon.Information, "Make it a team", "Done.")
    assert isinstance(plain, QMessageBox), "a short message without details stays a plain box"


def test_details_that_are_the_message_are_shown_at_once_with_room(qapp, monkeypatch):
    """What the human has to read or pass on (the words for a team's lead) is not hidden behind Show details…: it is
    open when the dialog comes up, with room for it, and the dialog can be made larger."""
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    shown = []
    monkeypatch.setattr(widgets, "show_modeless", lambda box: shown.append(box) or box.show())
    prompt = "\n".join(f"line {n} of what to tell the lead about its team and its task board" for n in range(30))
    widgets.inform(None, "Make it a team", "web leads the team web now. Tell it about its team:", details=prompt,
                   modal=False, details_shown=True)
    QApplication.processEvents()
    box = shown[0]
    assert isinstance(box, widgets.MessageDialog) and box.details.isVisible()
    assert box.details.toPlainText() == prompt and box.details_button.text() == widgets.tr("Hide details…")
    lines = box.details.fontMetrics().lineSpacing()
    assert box.details.height() >= 10 * lines, "room for ten lines at least, not Qt's small box"
    assert box.isSizeGripEnabled(), "the human can make it larger"
    assert not rect_in(box.text, box).intersects(rect_in(box.details, box))
    box.close()


# --- Qt's own message boxes: never outside widgets.py (findings 11/12 of the review of 2026-11-28) ---------------------

import io  # noqa: E402
from pathlib import Path  # noqa: E402
import re  # noqa: E402
import tokenize  # noqa: E402

SOURCES = Path(widgets.__file__).resolve().parent
# Qt's statics (QMessageBox.information/warning/critical/question/about) and a QMessageBox made by hand: a box of a
# fixed size whose text Qt reads as rich text unless told otherwise, whose details are a small box. The app's messages
# go through widgets.inform/warn/confirm/choose/question_box (a long text or details: a MessageDialog that wraps,
# scrolls, can be copied from and made larger). ALLOWED: {(file, line text): why} - widgets.py itself is the one
# place that makes them.
QT_BOXES = re.compile(r"\bQMessageBox\.(information|warning|critical|question|about|aboutQt)\s*\(|"
                      r"\bQMessageBox\s*\(|\(\s*QMessageBox\s*\)")
ALLOWED = {}
STRINGS = {tokenize.STRING, tokenize.COMMENT} | {getattr(tokenize, name) for name in (
    "FSTRING_START", "FSTRING_MIDDLE", "FSTRING_END") if hasattr(tokenize, name)}


def code_lines(text):
    """{line number: its code} of the Python source TEXT, strings and comments left out (they may name them)."""
    lines = {}
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type not in STRINGS:
            lines[token.start[0]] = lines.get(token.start[0], "") + token.string
    return lines


def test_no_source_of_the_app_makes_a_qt_message_box_but_widgets():
    found = []
    for path in sorted(SOURCES.rglob("*.py")):
        if head_of(path.name) == "widgets.py":
            continue
        text = path.read_text(encoding="utf-8")
        source = text.splitlines()
        for number, code in sorted(code_lines(text).items()):
            line = source[number - 1].strip() if number <= len(source) else ""
            if QT_BOXES.search(code) and (path.name, line) not in ALLOWED:
                found.append(f"{path.relative_to(SOURCES.parent)}:{number}: {line}")
    assert not found, "Qt's message boxes outside widgets.py (use widgets.inform/warn/confirm/choose):\n" + \
        "\n".join(found)


def test_the_box_guard_finds_what_it_is_for():
    def caught(line):
        return any(QT_BOXES.search(code) for code in code_lines(line + "\n").values())
    for line in ('QMessageBox.information(self, "a", "b")', "QMessageBox.warning (self, t, x)",
                 "QMessageBox.critical(None, t, x)", "QMessageBox.question(self, t, x)",
                 "box = QMessageBox(QMessageBox.Icon.Warning, t, x)", "class Box(QMessageBox):",
                 "QMessageBox.about(self, t, x)"):
        assert caught(line), line
    for line in ("QMessageBox.Icon.Warning", "QMessageBox.ButtonRole.AcceptRole", "isinstance(box, QMessageBox)",
                 "from PySide6.QtWidgets import QMessageBox", "widgets.inform(self, t, x)",
                 'f(1)  # QMessageBox.warning(self) went', '"""never QMessageBox(...)"""'):
        assert not caught(line), line


def test_a_command_line_in_a_message_keeps_its_lines_in_the_fixed_width_font(qapp, monkeypatch):
    """"Not started" with the terminal's whole command line, "No terminal" with the one to run: the command line is
    the details, open, in the fixed-width font (it used to be the text of Qt's box, as rich text)."""
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    shown = []
    monkeypatch.setattr(widgets, "show_veiled", lambda box: shown.append(box) or box.show())
    command = "konsole -e sh -c 'sandbox-ai attach web' --title 'web <b>x</b>'\nsecond line"
    widgets.warn(None, widgets.tr("Not started"), widgets.tr("The terminal window did not start. Its command:"),
                 details=command, details_shown=True)
    QApplication.processEvents()
    box = shown[0]
    assert isinstance(box, widgets.MessageDialog) and box.details.isVisible()
    assert box.details.toPlainText() == command and box.details.font().family() == widgets.MONO.family()
    box.close()


def test_a_long_text_given_to_qts_statics_gets_a_message_dialog_with_their_buttons(qapp, monkeypatch):
    """What reaches QMessageBox.information/question all the same (a library, a plugin): with a long text a
    MessageDialog, its buttons Qt's own, the one clicked returned as the StandardButton."""
    widgets.nonblocking_dialogs()
    made = []

    def run(box):
        made.append(box)
        next(b for b in box.buttons.buttons() if box.buttons.standardButton(b) ==
             QtWidgets.QDialogButtonBox.StandardButton.No).click()
        return 0
    monkeypatch.setattr(QMessageBox, "exec", run)
    long_text = "\n".join(f"line {n} of what was said" for n in range(40))
    answer = QMessageBox.question(None, "Sessions", long_text)
    assert isinstance(made[-1], widgets.MessageDialog) and answer == QMessageBox.StandardButton.No


def test_a_message_before_the_window_waits_for_its_ok(qapp, monkeypatch):
    """The app's start (sandbox-ai not found, already running): no window yet - the message waits for OK (exec),
    else the app would end with it unread."""
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    ran = []
    monkeypatch.setattr(widgets, "exec_dropped", lambda box, *a: ran.append(box) or 0)
    monkeypatch.setattr(widgets, "show_veiled", lambda box: pytest.fail("shown without waiting"))
    widgets.warn(None, "sandbox-ai not found", "It is not where the app looked.", wait=True)
    assert ran and isinstance(ran[0], (QMessageBox, widgets.MessageDialog))


def test_the_question_box_of_lift_every_cut(qapp):
    box, lift = widgets.question_box(None, "Lift every cut", "Lift every cut, on every host?", "Lift every cut",
                                     destructive=True)
    assert lift.property("role") == "danger" and lift.text() == "Lift every cut"
    box.deleteLater()
