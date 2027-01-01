"""Disk-full audit 2027-01-01 (the desktop app): sandbox-ai's own words of a full disk ("the disk is full", "disk
quota exceeded", Podman's "database or disk is full") offered no Free space… - only the OS's "No space left on device"
was known; `gc --json` that exits 1 on a full disk (its JSON, its words on stderr) read as "Removed"; the storage
dialog tried every ticked item on a full disk, one "Not done" each, and wiped them with "Measuring…" at once."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, storage_view, widgets  # noqa: E402

FULL = ("error: the disk is full (/home/alice/.local/share/containers: 0 B free) - Podman cannot even write its "
        "lists: 6 pod(s) not removed\n  nothing here could be freed without Podman")


@pytest.mark.parametrize("said", [
    FULL,
    "q1: the disk is full - Podman cannot write its state, so its pod agent-x cannot be stopped",
    "sandbox-ai defaults: /home/alice/.config/x could not be written (Disk quota exceeded): a file system sandbox-ai "
    "writes is full",
    "Error: database or disk is full",
])
def test_sandbox_ais_words_of_a_full_disk_are_known(said):
    assert widgets.no_room(said)


def test_not_every_full_is_a_full_disk():
    assert not widgets.no_room("the queue is full of questions") and not widgets.no_room("Started: claude-1")


def test_the_words_of_a_failure_keep_the_full_disk_line():
    text = "x" * 2000 + "\n" + FULL + "\n" + "y" * 900
    assert backend.failure_words(text).startswith("error: the disk is full")
    assert backend.failure_words("a\nb" + "z" * 900).endswith("z")


def test_gc_that_failed_on_a_full_disk_is_no_removal(monkeypatch):
    sai = backend.SandboxAI()
    answers = {"--dry-run": (0, json.dumps({"dry_run": True, "removed": []}), "")}

    def host_run(host, *args, timeout=120):
        return answers.get(args[-2], (1, json.dumps({"dry_run": False, "removed": []}), FULL))
    monkeypatch.setattr(sai, "host_run", host_run)
    assert sai.collect("local", True)["dry_run"] is True
    with pytest.raises(ValueError) as failed:
        sai.collect("local", False)
    assert str(failed.value).startswith("error: the disk is full")


class FakeSai:
    def __init__(self):
        self.applied = []

    def storage_check(self, host, name=None, dry_run=False):
        return {"plan": [{"kind": "caches", "what": f"caches {n}", "start": f"s{n}", "bytes": 1000 * n,
                          "argv": ["gc", "--only", "--caches", "--home", f"s{n}", "--yes"], "command": f"gc {n}",
                          "checked": True} for n in range(1, 4)], "total": 6000, "threshold": 1}

    def storage_report(self, host):
        return {"projects": [], "starts": []}

    def storage_apply(self, host, argv):
        self.applied.append(argv)
        raise ValueError(FULL)


def at_once(function, *args, done, **kw):
    try:
        result = function(*args)
    except Exception as exc:  # noqa: BLE001 - as background hands it on
        done(None, exc)
        return
    done(result, None)


def test_the_storage_dialog_stops_at_a_full_disk_and_keeps_saying_it(qapp, monkeypatch):
    monkeypatch.setattr(storage_view, "background", at_once)
    monkeypatch.setattr(storage_view, "ask_first", lambda *a, **k: True)
    sai = FakeSai()
    dialog = storage_view.StorageDialog(None, sai, "local")
    try:
        assert len(dialog.items) == 3
        dialog.apply()
        assert len(sai.applied) == 1  # (the later ones would fail the same way: not tried)
        text = dialog.status.text()
        assert text.count("the disk is full") == 1 and "Measuring" not in text and "3 item(s)" in text, text
        assert "Applied 0" not in text
    finally:
        dialog.close()


def test_a_warning_of_a_full_disk_offers_free_space_beside_ok(qapp, monkeypatch):
    """Settings' "Not saved", the Board's "Not written", a bulk action's failures: a full disk offered only OK."""
    from PySide6.QtWidgets import QPushButton, QWidget
    from sandbox_ai_app import unlock_offer

    class Box:
        def __init__(self):
            self.buttons = []

        def addButton(self, words, role):  # noqa: N802
            self.buttons.append(QPushButton(words))
            return self.buttons[-1]

        def setEscapeButton(self, button):  # noqa: N802
            self.escape = button
    boxes, opened, again = [], [], []
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(widgets, "_box", lambda *a, **k: boxes.append(Box()) or boxes[-1])
    monkeypatch.setattr(widgets, "show_veiled", lambda box: None)
    monkeypatch.setattr(unlock_offer, "sai_of", lambda widget: FakeSai())
    monkeypatch.setattr(storage_view, "open_dialog", lambda parent, sai, host="local", **k: opened.append(host))
    parent = QWidget()
    widgets.inform(parent, "Not saved", "/home/alice/.config/sandbox-ai/x.json: [Errno 28] No space left on device",
                   warning=True, unlock=lambda: again.append(1), unlock_host="ct1")
    offer = [b for b in boxes[-1].buttons if b.objectName() == "room_offer_button"]
    assert offer and "ct1" in offer[0].text()
    offer[0].click()
    assert opened == ["ct1"]
    widgets.inform(parent, "Not saved", "the name is taken", warning=True, unlock=lambda: None)
    assert not [b for b in boxes[-1].buttons if b.objectName() == "room_offer_button"]
    parent.close()


def test_the_apps_own_storage_check_says_a_full_disk_once(qapp):
    """The app's own storage check that failed on a full disk went to its log only: the one moment its notice
    mattered most was silent."""
    from sandbox_ai_app import ui_window_notices
    said = []

    class Window(ui_window_notices.WindowNoticesMixin):
        storage_running = True

        def notify(self, title, text, level="warning", action=None):
            said.append((title, text, level, action))
    window = object.__new__(Window)
    error = ValueError("sandbox-ai gc: /home/alice/.local/state/sandbox-ai/x could not be written (No space left on "
                       "device): a file system sandbox-ai writes is full")
    window.storage_checked(None, error)
    window.storage_checked(None, error)
    assert len(said) == 1 and said[0][2] == "error" and said[0][3][0] == "Free space…", said
    window.storage_checked(None, ValueError("Podman does not answer"))
    assert len(said) == 1


def test_a_theme_image_that_could_not_be_written_never_replaces_the_good_one(qapp, tmp_path, monkeypatch):
    """QPixmap.save on a full disk says False: the empty image replaced the check mark - ticked boxes looked
    unticked."""
    from PySide6.QtGui import QPixmap
    from sandbox_ai_app import theme
    good = tmp_path / "check.png"
    good.write_bytes(b"\\x89PNG good")
    monkeypatch.setattr(QPixmap, "save", lambda self, *args: (open(args[0], "wb").close(), False)[1])
    theme._paint(good, 16, lambda painter, size: None)
    assert good.read_bytes() == b"\\x89PNG good" and not list(tmp_path.glob(".*.tmp"))
    with pytest.raises(OSError):
        theme._paint(tmp_path / "cross.png", 13, lambda painter, size: None)
