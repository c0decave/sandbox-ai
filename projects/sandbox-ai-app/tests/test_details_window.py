"""The details of a message (a host's install output, a command's output): readable and sized to their content (user
2026-12-09: "Details-Fenster zu klein fuer den ganzen Output ... Buchstabenchaos"). Terminal escapes and progress
lines (carriage returns) are resolved, the text is fixed-width and not wrapped (a table stays a table, a scroll bar
where the screen is too small), the window grows to the content within the screen, and the output can be copied."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QApplication, QMessageBox, QPlainTextEdit  # noqa: E402

from sandbox_ai_app import widgets  # noqa: E402

OUTPUT = ("\x1b[1;32m==> Installing sandbox-ai\x1b[0m\n"
          "  0%\r 40%\r 80%\r100% done\n"
          "\x1b]0;title\x07" + "\n".join(f"step {n:02d}: " + "y" * 50 for n in range(30)) + "\nlast line\n")


def make(qapp, details=OUTPUT):
    dialog = widgets.MessageDialog(None, QMessageBox.Icon.Information, "Install sandbox-ai on box", "box: installed", details)
    dialog.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    dialog.show()
    QApplication.processEvents()
    return dialog


def test_screen_text_resolves_escapes_and_progress_lines():
    text = widgets.screen_text(OUTPUT)
    assert "\x1b" not in text and "\r" not in text and "==> Installing sandbox-ai\n" in text
    assert "100% done\n" in text and "40%" not in text, "a progress line drawn over itself is its last state"
    assert widgets.screen_text("a\r\nb\r\n") == "a\nb\n"


def test_details_are_clean_fixed_width_and_not_wrapped(qapp):
    dialog = make(qapp)
    assert isinstance(dialog.details, QPlainTextEdit)
    shown = dialog.details.toPlainText()
    assert "\x1b" not in shown and "\r" not in shown and "100% done" in shown and "40%" not in shown
    assert dialog.details.font().family() == widgets.MONO.family()
    assert dialog.details.lineWrapMode() == QPlainTextEdit.LineWrapMode.NoWrap, "a table must stay a table"
    dialog.close()


def test_details_window_is_sized_to_the_output_within_the_screen(qapp):
    dialog = make(qapp)
    closed = dialog.size()
    dialog.details_button.click()
    QApplication.processEvents()
    area = widgets.screen_area(dialog)
    lines = widgets.screen_text(OUTPUT).count("\n") + 1
    assert dialog.height() > closed.height()
    assert dialog.width() <= area.width() + 2 and dialog.height() <= area.height() + 2
    view = dialog.details
    need = view.fontMetrics().horizontalAdvance("step 00: " + "y" * 50)
    assert view.viewport().width() >= min(need, area.width() - 120), "wide enough for the widest line, or the screen"
    assert view.viewport().height() >= min(lines * view.fontMetrics().lineSpacing(), area.height() // 2), \
        "high enough for the output (up to the screen), not the old ten lines"
    dialog.close()


def test_the_output_can_be_copied_whole(qapp):
    dialog = make(qapp)
    dialog.details_button.click()
    QApplication.processEvents()
    assert dialog.copy_button.isVisible()
    dialog.copy_button.click()
    assert QApplication.clipboard().text() == widgets.screen_text(OUTPUT)
    dialog.close()


def test_the_window_can_be_resized_by_the_human(qapp):
    dialog = make(qapp)
    dialog.details_button.click()
    QApplication.processEvents()
    assert dialog.isSizeGripEnabled()
    dialog.resize(dialog.width() + 40, dialog.height() + 30)
    QApplication.processEvents()
    assert dialog.details.width() > 100
    dialog.close()


def test_output_the_core_already_escaped_is_resolved_too():
    """`sandbox-ai hosts install --json` hands the output over as sandbox/hosts.py printable() made it: the escape
    character as the text \\x1b, a carriage return as \\x0d - the app must resolve those, or the window shows the
    letter chaos the user reported."""
    import importlib.util
    from pathlib import Path
    core = Path(__file__).resolve().parents[3] / "sandbox" / "hosts.py"  # (this checkout's core, alone or not)
    spec = importlib.util.spec_from_file_location("core_hosts_for_details", core)
    hosts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hosts)
    sent = hosts.printable(OUTPUT)
    assert "\x1b" not in sent and "\\x1b[1;32m" in sent, "(the premise: what the core delivers)"
    assert widgets.screen_text(sent) == widgets.screen_text(OUTPUT)


def test_a_huge_output_is_bounded(qapp):
    """A hostile or runaway host cannot hang the window: the text is cut to a bound (its end kept) and every line too."""
    import time
    text = "x" * 3_000_000 + "\n" + "\n".join(f"line {n}" for n in range(400_000)) + "\nthe end\n"
    began = time.monotonic()
    shown = widgets.screen_text(text)
    dialog = make(qapp, text)
    dialog.details_button.click()
    QApplication.processEvents()
    assert time.monotonic() - began < 10
    assert len(shown) <= widgets.DETAILS_LIMIT + 200 and shown.rstrip().endswith("the end")
    assert max(len(line) for line in shown.split("\n")) <= widgets.DETAILS_LINE + 100
    dialog.close()


def test_a_title_sequence_without_its_end_hides_no_later_line():
    assert widgets.screen_text("a\x1b]0;title with no bell\nsecond line\nthird") == "a\nsecond line\nthird"
    assert widgets.screen_text("a\\x1b]0;t\\x07b\nc") == "ab\nc"


def test_a_window_grown_for_its_details_stays_inside_the_screen(qapp):
    """It grows where it stands: a window low or far right on the screen must not end past the edge."""
    dialog = make(qapp)
    area = widgets.screen_area(dialog)
    dialog.move(area.right() - dialog.width() // 2, area.bottom() - 120)
    QApplication.processEvents()
    dialog.details_button.click()
    QApplication.processEvents()
    geometry = dialog.geometry()
    assert geometry.right() <= area.right() + 6 and geometry.bottom() <= area.bottom() + 6
    assert dialog.x() >= area.left() - 2 and dialog.y() >= area.top() - 2
    dialog.close()
