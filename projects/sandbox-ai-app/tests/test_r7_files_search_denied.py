"""The search window's delete that is refused for permissions (dead-end audit r6 F7, its rest in round 7).

Delete… from the search window ran as the page's job: the line "[Errno 13] Permission denied" stood on the page behind
the window, and the page's row offered the folder the SEARCH began in - not the folder of the hit that refused, which
is the one whose permissions decide. Now the window shows the line itself, with Permissions…, Owner… and Take
ownership… below it for the hit's own folder; pressed, the fix runs and then the delete again, and the hit's row goes.
Real FilesPage and search window, the file system's refusal faked at files.Root (the tests run as any user)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

from test_files_search import pick, rows, searched  # noqa: E402
from test_r6_files_fixes import FIXES, Refusing, answers, setup  # noqa: E402,F401


@pytest.mark.parametrize("fix", sorted(FIXES))
def test_a_refused_delete_from_the_search_window_is_said_and_fixed_there(setup, qapp, monkeypatch, wait, fix):  # noqa: F811
    page, ws, _host = setup
    refusing = Refusing(monkeypatch, ws)
    answers(monkeypatch, page)
    dialog = page.search_dialog(page.left)  # (the search begins in the sandbox's folder, the hit is one below)
    dialog.show()
    searched(dialog, wait, "*.txt")
    pick(dialog, "sub/b.txt")
    assert dialog.delete_hits()
    assert wait(lambda: "Permission denied" in dialog.state.text()), dialog.state.text()
    assert (ws / "sub" / "b.txt").exists() and "sub/b.txt" in rows(dialog)
    row = dialog.denied_row
    assert wait(lambda: row.isVisible())
    buttons = {button.text(): button for button in row.findChildren(QPushButton)}
    assert sorted(buttons) == sorted(FIXES) and buttons[fix].isEnabled()
    QTest.mouseClick(buttons[fix], Qt.MouseButton.LeftButton)
    assert wait(lambda: refusing.fixed), "the fix did not run"
    assert refusing.fixed[0] == (FIXES[fix], str(ws / "sub")), "the fix is for the hit's own folder"
    assert wait(lambda: not (ws / "sub" / "b.txt").exists()), dialog.state.text()
    assert wait(lambda: "sub/b.txt" not in rows(dialog)) and wait(lambda: not row.isVisible())
    assert "Permission denied" not in dialog.state.text()
    dialog.close()


def test_a_fix_that_does_not_help_keeps_the_offer_in_the_search_window(setup, qapp, monkeypatch, wait):  # noqa: F811
    page, ws, _host = setup
    refusing = Refusing(monkeypatch, ws, fixes_lift=False)
    answers(monkeypatch, page)
    dialog = page.search_dialog(page.left)
    dialog.show()
    searched(dialog, wait, "*.txt")
    pick(dialog, "sub/b.txt")
    assert dialog.delete_hits()
    row = dialog.denied_row
    assert wait(lambda: row.isVisible())
    QTest.mouseClick(next(b for b in row.findChildren(QPushButton) if b.text() == "Permissions…"),
                     Qt.MouseButton.LeftButton)
    assert wait(lambda: len(refusing.fixed) == 1)
    assert wait(lambda: not page.task.running)
    assert wait(lambda: "Permission denied" in dialog.state.text() and row.isVisible()), dialog.state.text()
    assert (ws / "sub" / "b.txt").exists()
    dialog.close()
