"""Driven with real clicks (round 7, part C): the file manager's copy and move when the target has no room
("[Errno 28] No space left on device"), in a FILLED pane.

What must hold: the line that says it has Free space… (the storage clean-up, the app's own), and when that window
is closed the copy or move runs again by itself - never "free some space, then copy again" left to the human. The real
FilesPage; the file system's refusal raised by files.copy_entry / move_entry until the clean-up ran."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QDialog, QPushButton  # noqa: E402

from sandbox_ai_app import files, storage_view  # noqa: E402
from test_r6_files_fixes import do, setup  # noqa: E402,F401


@pytest.mark.parametrize("op", ["copy", "move"])
def test_a_copy_without_room_offers_the_clean_up_and_then_runs_again(setup, qapp, monkeypatch, wait, op):  # noqa: F811
    page, ws, host = setup
    # (the page's sandbox-ai is the real one in the app: the faked one of these tests is known as one by this)
    monkeypatch.setattr(page.sai, "secrets_unlock", lambda *a, **k: (0, "", ""), raising=False)
    full = [True]

    def refusing(real):
        def method(*args, **kwargs):
            if full[0]:
                raise OSError(28, "No space left on device", "b.txt")
            return real(*args, **kwargs)
        return method
    for name in ("copy_entry", "move_entry"):
        monkeypatch.setattr(files, name, refusing(getattr(files, name)))
    opened = []

    def open_dialog(parent, sai, host_="local", *args, **kw):
        dialog = QDialog(parent)
        opened.append((host_, dialog))
        dialog.show()
        return dialog
    monkeypatch.setattr(storage_view, "open_dialog", open_dialog)
    _folder, went = do(page, op, ws, host)
    assert wait(lambda: "No space left on device" in page.message.text()), page.message.text()
    assert not went()
    offers = [button for button in page.findChildren(QPushButton)
              if button.isVisibleTo(page) and button.isEnabled() and button.text() == "Free space…"]
    assert len(offers) == 1, [b.text() for b in page.findChildren(QPushButton) if b.isVisibleTo(page)][-12:]
    assert not page.denied_row.isVisible(), "no room is not a refusal of permissions"
    QTest.mouseClick(offers[0], Qt.MouseButton.LeftButton)
    assert wait(lambda: len(opened) == 1) and opened[0][0] == "local"
    full[0] = False  # (the clean-up freed it)
    opened[0][1].accept()
    assert wait(went), f"{op} did not run again after the clean-up: {page.message.text()}"
    assert wait(lambda: "No space left" not in page.message.text()), page.message.text()  # (its job's end says so)
