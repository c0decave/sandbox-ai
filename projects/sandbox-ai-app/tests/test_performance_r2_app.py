"""Performance round 2 of 0.2.54 (the app): what the app's start no longer loads before its first paint, and the one
scan of the starts' folders the Sessions page shares between the rows chosen - counted, never timed."""
import subprocess
import sys
import threading

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend  # noqa: E402

from test_projects import env, window  # noqa: E402,F401 - shared fixtures


# -- the folders of the starts: one scan for every row chosen --

class Scanned:
    """A SandboxAI stand-in for start_folders: this machine's listing is LISTED, and each scan of it counted."""

    def __init__(self, listed):
        self.listed, self.scans = listed, 0

    def module(self, name):
        import types
        assert name == "starts"

        def folders():
            self.scans += 1
            return self.listed
        return types.SimpleNamespace(folders=folders)

    start_folders = backend.SandboxAI.start_folders


def session(name):
    return backend.Instance("session", f"session:{name}", name, session=name, state="stopped", ident=name)


def test_starts_asked_in_a_row_share_one_scan_of_the_folders():
    listed = [{"kind": "session", "name": f"s{i}", "id": f"s{i}", "path": f"/srv/s{i}"} for i in range(30)]
    stand, scan = Scanned(listed), backend.FoldersScan()
    for i in range(30):
        found = stand.start_folders(session(f"s{i}"), scan)
        assert {"kind": "workspace", "path": f"/srv/s{i}", "why": None} in found
    assert stand.scans == 1, "one scan, not one for each start"
    plain = Scanned(listed)
    plain.start_folders(session("s1"))
    plain.start_folders(session("s2"))
    assert plain.scans == 2, "without a scan to share: as it was"


def test_a_scan_is_forgotten_when_asked_to_and_when_it_is_old():
    stand, scan = Scanned([]), backend.FoldersScan(kept=0.2)
    stand.start_folders(session("a"), scan)
    scan.forget()
    stand.start_folders(session("a"), scan)
    assert stand.scans == 2, "an action or a change of the starts: the folders are read again"
    stand.start_folders(session("a"), scan)
    assert stand.scans == 2
    import time
    time.sleep(0.25)
    stand.start_folders(session("a"), scan)
    assert stand.scans == 3, "kept for a few seconds only"


def test_a_scan_forgotten_while_it_runs_is_not_taken_for_a_fresh_one():
    started, release = threading.Event(), threading.Event()
    reads = []

    def read():
        reads.append(1)
        started.set()
        release.wait(5)
        return ["old"] if len(reads) == 1 else ["new"]
    scan, results = backend.FoldersScan(), []
    thread = threading.Thread(target=lambda: results.append(scan.listing(read)))
    thread.start()
    assert started.wait(5)
    scan.forget()  # (never waits for the scan: the GUI thread calls it)
    release.set()
    thread.join(5)
    assert results == [["old"]]
    assert scan.listing(read) == ["new"], "what was read before the change is read again"


def test_two_starts_asked_at_once_wait_for_one_scan():
    started, release = threading.Event(), threading.Event()
    reads = []

    def read():
        reads.append(1)
        started.set()
        release.wait(5)
        return ["listing"]
    scan, results = backend.FoldersScan(), []
    threads = [threading.Thread(target=lambda: results.append(scan.listing(read))) for _ in range(4)]
    threads[0].start()
    assert started.wait(5)
    for thread in threads[1:]:
        thread.start()
    release.set()
    for thread in threads:
        thread.join(5)
    assert results == [["listing"]] * 4 and len(reads) == 1


def test_the_sessions_page_reads_every_start_through_one_scan_and_forgets_it_on_a_change(window, monkeypatch):  # noqa: F811
    from sandbox_ai_app import ui
    page = window.sandboxes
    asked = []
    monkeypatch.setattr(ui, "background", lambda function, *args, done=None, **kw: asked.append((function, args)))
    for name in ("one", "two"):
        page.read_folders(session(name))
    assert [args[1] for _, args in asked] == [page.folders_scan, page.folders_scan], "the page's scan, for each"
    generation = page.folders_scan.generation
    page.apply(([session("one")], []), None)
    assert page.folders_scan.generation == generation + 1, "a new list of starts"
    page.apply(([session("one")], []), None)
    assert page.folders_scan.generation == generation + 1, "the same list again (every poll): kept"
    page.apply(([backend.Instance("session", "session:one", "one", session="one", state="running", ident="one")], []),
               None)
    assert page.folders_scan.generation == generation + 2, "a start that runs now"
    page.refresh_soon(again=True)
    assert page.folders_scan.generation == generation + 3, "after an action"


# -- the app's start: what loads with the window, and what when it is first used --

def modules_after(code):
    """The sandbox_ai_app modules (and urllib.request) a fresh interpreter has loaded after CODE, as a sorted list."""
    import os
    script = ("import sys\nfrom PySide6.QtWidgets import QApplication\napp = QApplication([])\n" + code +
              "\nprint(sorted(m for m in sys.modules if m.startswith('sandbox_ai_app.') or m == 'urllib.request'))")
    out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert out.returncode == 0, out.stderr[-2000:]
    return eval(out.stdout.strip().splitlines()[-1])


LATER = ("activity_page", "credentials_page", "files_page", "hosts_page", "images_page", "kits_page", "mcp_copy_view",
         "traffic_page", "file_editor", "markdown_view")


def test_the_pages_made_after_the_first_paint_are_not_imported_with_the_window_module():
    loaded = modules_after("from sandbox_ai_app import ui")
    assert "sandbox_ai_app.ui" in loaded
    assert not [name for name in LATER if f"sandbox_ai_app.{name}" in loaded], loaded
    assert "urllib.request" not in loaded, "the video downloads' module loads with the first download"


def test_a_lazy_page_is_the_class_when_it_is_used():
    loaded = modules_after(
        "from sandbox_ai_app import ui\n"
        "page_class = ui.ImagesPage\n"
        "assert page_class.__name__ == 'ImagesPage'  # (asking it loads the module)\n"
        "from sandbox_ai_app import images_page\n"
        "assert ui.__dict__['ImagesPage'] is images_page.ImagesPage, 'the real class now takes the name'\n"
        "from sandbox_ai_app import pages\n"
        "assert pages.CredentialsPage.__name__ == 'CredentialsPage' and ui.FilesPage.__name__ == 'FilesPage'\n"
        "assert isinstance(ui.key_text('Ctrl+F'), str)")
    assert "sandbox_ai_app.images_page" in loaded and "sandbox_ai_app.files_page" in loaded


def test_a_name_that_loads_when_first_used_stays_patchable_and_is_never_overwritten(monkeypatch):
    from sandbox_ai_app import lazy
    space = {"__package__": "sandbox_ai_app", "__name__": "sandbox_ai_app.fake"}
    lazy.lazy(space, "Models", ".backend", "Instance")
    stand_in = space["Models"]
    assert "lazy" in repr(stand_in)
    real = stand_in._resolve()
    assert space["Models"] is real, "the real object takes the name once loaded"
    lazy.lazy(space, "Models", ".backend", "Instance")
    stand_in = space["Models"]
    space["Models"] = "a test's patch"
    assert stand_in._resolve() is real and space["Models"] == "a test's patch", "a patch is not overwritten"
    lazy.lazy_module(space, "W", ".widgets")
    assert space["W"].plain_label is __import__("sandbox_ai_app.widgets", fromlist=["x"]).plain_label


def test_a_lazy_class_answers_isinstance_and_takes_patches_like_the_class():
    from sandbox_ai_app import lazy
    space = {"__package__": "sandbox_ai_app"}
    lazy.lazy(space, "Folders", ".backend", "FoldersScan")
    stand_in = space["Folders"]
    made = stand_in(kept=3)
    assert isinstance(made, stand_in) and made.kept == 3 and issubclass(type(made), stand_in)
    backend_class = backend.FoldersScan
    try:
        stand_in.KEPT = 99
        assert backend_class.KEPT == 99, "set on the class, not on the stand-in"
    finally:
        backend_class.KEPT = 8


def test_the_icon_of_a_kind_is_made_once_and_set_once(qapp, monkeypatch):
    from PySide6.QtCore import QEvent
    from sandbox_ai_app import button_icons
    first = button_icons.icon("credentials", "#112233")
    assert button_icons.icon("credentials", "#112233") is first, "the same icon for the same colours"
    assert button_icons.icon("credentials", "#445566") is not first
    button = button_icons.IconButton("credentials", "Credentials")
    sets = []
    set_icon = button.setIcon
    monkeypatch.setattr(button, "setIcon", lambda made: sets.append(1) or set_icon(made))
    button.changeEvent(QEvent(QEvent.Type.StyleChange))
    assert not sets, "a style change that changed no colour sets no icon"
    assert not button.icon().isNull()


def test_the_scan_of_modules_for_pyside_is_skipped_by_the_start_and_leaves_a_pyside_without_it_alone(monkeypatch):
    shibokensupport = pytest.importorskip("shibokensupport")
    import types
    from shibokensupport import feature
    from sandbox_ai_app import main
    monkeypatch.setattr(feature, "_mod_uses_pyside", feature._mod_uses_pyside)  # (put back after the test)
    assert main.skip_source_scan() is True and feature._mod_uses_pyside(types.ModuleType("x")) is False
    monkeypatch.delattr(feature, "_mod_uses_pyside")
    assert main.skip_source_scan() is False, "no such hook: nothing set"
    assert shibokensupport is not None


def test_the_boards_drawings_are_read_ahead_by_a_thread(monkeypatch, tmp_path):
    from sandbox_ai_app import board_icons
    (tmp_path / "alpha.svg").write_text("<svg/>")
    (tmp_path / "beta.svg").write_text("<svg/>")
    monkeypatch.setattr(board_icons, "FOLDER", tmp_path)
    monkeypatch.setattr(board_icons, "_sources", {})
    seen = []
    real = board_icons.source
    monkeypatch.setattr(board_icons, "source", lambda name: seen.append(name) or real(name))
    board_icons.warm()
    for thread in threading.enumerate():
        if thread.name == "board-icons":
            thread.join(5)
    assert seen == ["alpha", "beta"] and board_icons._sources == {"alpha": "<svg/>", "beta": "<svg/>"}
