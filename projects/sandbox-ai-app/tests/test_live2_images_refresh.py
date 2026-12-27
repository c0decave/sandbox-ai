"""LIVE-2 (user, 2026-12-25, the app of 0.2.86): "Images and variants" showed the old content and build state of the
images two hours after they had been rebuilt - until Refresh was pressed. The page read its list at its first show
only (showEvent: `if not self.loaded`), had no tick, and nothing told it that a build had ended anywhere else (Update
all, a start's fix plan, a terminal tab, the Board's build, the CLI outside the app).

Now: every command of the app that changes images says so when it ends (image_changes: the terminal tabs, the
commands without a terminal, the backend's calls) and the Images page, the Board and the outdated list read again; the
page reads again each time it is shown and, while it is shown, on its tick - quietly, and only what changed is shown
anew; a row being built says so and flips to the result by itself."""
import json
import re
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QApplication  # noqa: E402

from sandbox_ai_app import image_changes, images_page, widgets  # noqa: E402
from sandbox_ai_app.images_page import ImagesPage  # noqa: E402
from test_host_pages import env, sai  # noqa: E402,F401

APP = Path(__file__).resolve().parents[1] / "sandbox_ai_app"
OLD = [
    {"agent": "claude", "present": True, "image": "localhost/claude-sandbox:latest", "status": "rebuild",
     "agent_version": "2.0.1", "created": "2026-12-20T08:00:00"},
    {"agent": "codex", "present": False, "image": "localhost/codex-sandbox:latest", "status": "not-built"},
]
NEW = [
    {"agent": "claude", "present": True, "image": "localhost/claude-sandbox:latest", "status": "current",
     "agent_version": "2.1.0", "created": "2026-12-25T15:00:00"},
    {"agent": "codex", "present": True, "image": "localhost/codex-sandbox:latest", "status": "current",
     "agent_version": "0.9.0", "created": "2026-12-25T15:05:00"},
]


class Podman:
    """What `sandbox-ai images --json` answers now (the images change outside the page), and how often it was asked."""

    def __init__(self):
        self.document, self.asked = OLD, 0


@pytest.fixture
def podman():
    return Podman()


@pytest.fixture
def page(qapp, sai, monkeypatch, podman):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    opened = []

    def terminal(argv, title, embedded=None, ended=None, **kw):
        opened.append((argv, title))
        terminal.ended = ended
        return True
    page = ImagesPage(sai, terminal)
    page.opened, page.terminal_call = opened, terminal

    def start(argv, input=None):  # (the list command: answered at once, as Podman has it now)
        podman.asked += 1
        page.images_listed(0, json.dumps(podman.document), "")
        return True
    monkeypatch.setattr(page.list_command, "start", start)
    monkeypatch.setattr(page, "refresh_user_images", lambda: None)
    monkeypatch.setattr(page, "selection_changed", lambda: None)  # (the packages and the extension: other commands)
    yield page
    page.hide()
    page.deleteLater()
    QApplication.processEvents()


def rows(page):
    return {page.images.item(row, 0).text(): [page.images.item(row, column).text()
                                              for column in range(page.images.columnCount())]
            for row in range(page.images.rowCount())}


def test_rebuilt_two_hours_ago_and_the_page_shown_again_shows_the_new_values_without_refresh(page, podman):
    page.show()
    QApplication.processEvents()
    assert rows(page)["claude"][4] == "2.0.1" and rows(page)["codex"][2] == "not built"
    page.hide()
    podman.document = NEW  # (rebuilt outside the page: Update all…, a terminal, the CLI)
    page.show()
    QApplication.processEvents()
    assert rows(page)["claude"][4] == "2.1.0" and "2026-12-25 15:00:00" in rows(page)["claude"][5], rows(page)
    assert rows(page)["codex"][2] == "yes", rows(page)


def test_while_it_is_shown_the_page_looks_again_on_its_tick_and_only_what_changed_is_shown_anew(page, podman):
    page.show()
    QApplication.processEvents()
    assert page.tick_timer.isActive() and page.tick_timer.interval() == images_page.TICK_SECONDS * 1000
    asked = podman.asked
    widgets.select_keys(page.images, ["codex"])
    said = page.status.text()
    filled = []
    real = page.show_images
    page.show_images = lambda document: (filled.append(1), real(document))[1]
    page.tick()
    assert podman.asked == asked + 1 and filled == [], "asked, unchanged: nothing is filled anew"
    assert page.status.text() == said, "a quiet look: the status line does not flash"
    assert widgets.selected_keys(page.images) == ["codex"]
    podman.document = NEW
    page.tick()
    assert filled == [1] and rows(page)["claude"][4] == "2.1.0"
    page.hide()
    assert not page.tick_timer.isActive(), "hidden: no look (shown again, it reads at once)"


def test_a_tick_never_runs_over_a_build_of_the_page_nor_over_a_read_under_way(page, podman, monkeypatch):
    page.show()
    QApplication.processEvents()
    asked = podman.asked
    monkeypatch.setattr(type(page.list_command), "running", property(lambda self: True))
    page.tick()
    assert podman.asked == asked


@pytest.mark.parametrize("words, changes", [
    (["build", "codex"], True), (["build", "all"], True), (["images", "pull", "postgres"], True),
    (["images", "remove", "x"], True), (["images", "new", "gpu", "--agent", "claude"], True),
    (["images", "extend", "claude", "--json"], True), (["update", "--apply"], True),
    (["update", "--all", "--yes", "--no-restart", "--json"], True),
    (["images", "--json"], False), (["images", "list", "--json"], False), (["images", "packages", "claude"], False),
    (["update", "--check"], False), (["update", "--all", "--dry-run", "--json"], False),
    (["approvals", "list"], False), (["claude", "--workspace", "/srv/build"], False),
])
def test_which_commands_change_images(sai, words, changes):
    assert image_changes.changes(sai.command(*words)) is changes, words
    assert image_changes.changes(sai.command("hosts", "run", "lab", "--", *words)) is changes, words
    assert image_changes.changes(words) is changes  # (the backend's call: the words alone)
    if changes:
        assert image_changes.host_of(sai.command("hosts", "run", "lab", "--", *words)) == "lab"
        assert image_changes.host_of(sai.command(*words)) == "local"


def test_a_build_that_ended_anywhere_in_the_app_is_read_by_the_page_it_shows(page, podman, sai):
    page.show()
    QApplication.processEvents()
    podman.document = NEW
    image_changes.ended(sai.command("approvals", "list"), 0)  # (no image changed: nothing read)
    QApplication.processEvents()
    assert rows(page)["claude"][4] == "2.0.1"
    image_changes.ended(sai.command("build", "all"), 0)  # (Update all…, a fix plan, a terminal tab)
    QApplication.processEvents()
    assert rows(page)["claude"][4] == "2.1.0" and rows(page)["codex"][2] == "yes", rows(page)


def test_a_failed_build_is_read_too_and_a_hidden_page_reads_when_it_is_shown(page, podman, sai):
    page.show()
    QApplication.processEvents()
    page.hide()
    asked = podman.asked
    podman.document = NEW
    image_changes.ended(sai.command("build", "all"), 1)  # (some of them built before it failed)
    QApplication.processEvents()
    assert podman.asked == asked, "hidden: not read behind the human's back"
    page.show()  # (right away: no time passed)
    QApplication.processEvents()
    assert rows(page)["codex"][2] == "yes"


def test_a_build_on_another_host_does_not_read_this_ones_list(page, podman, sai):
    page.show()
    QApplication.processEvents()
    asked = podman.asked
    image_changes.ended(sai.command("hosts", "run", "lab", "--", "build", "all"), 0)
    QApplication.processEvents()
    assert podman.asked == asked


def test_the_row_being_built_says_so_and_flips_to_the_result_by_itself(page, podman):
    page.show()
    QApplication.processEvents()
    widgets.select_keys(page.images, ["codex"])
    QApplication.processEvents()
    page.build()
    assert rows(page)["codex"][2] == "building…", rows(page)
    assert rows(page)["claude"][2] == "yes"
    page.tick()  # (a look meanwhile keeps the row's word)
    assert rows(page)["codex"][2] == "building…"
    podman.document = NEW
    page.terminal_call.ended(0)
    QApplication.processEvents()
    assert rows(page)["codex"][2] == "yes" and rows(page)["codex"][4] == "0.9.0", rows(page)


def test_every_way_the_app_runs_a_command_says_when_it_ended():
    """The scan: the three places a command of the app ends - a terminal tab, a command without a terminal
    (AsyncCommand), the backend's call - hand it to image_changes.ended; no build path has to remember it."""
    for name, function in (("terminal.py", "_ended"), ("widgets_03_asking_background.py", "_done"),
                           ("backend_01_core.py", "call")):
        text = (APP / name).read_text()
        body = text[text.index(f"    def {function}(self"):]
        body = body[:body.index("\n    def ", 10)]
        assert re.search(r"image_changes\.ended\(|COMMAND_ENDED", body), (name, function)


def test_the_board_and_the_outdated_list_follow_too():
    assert "image_changes.follow(" in (APP / "board_view_01_frame.py").read_text() or any(
        "image_changes.follow(" in (APP / name).read_text() for name in ("board_view_03_images.py", "board_view.py"))
    assert "image_changes.follow(" in (APP / "ui_window.py").read_text()


def test_a_follower_that_went_is_not_kept_by_the_hub(qapp):
    """Merge of 0.2.87: the hub (as old as the app) held each follower and its method - a Board that went, a closed
    window with its backend and pages stayed in memory (test_board_review2, test_performance). Held weakly now."""
    import gc
    import weakref
    from PySide6.QtWidgets import QWidget

    class Page(QWidget):
        heard = []

        def images_changed(self, host):
            Page.heard.append(host)
    page = Page()
    image_changes.follow(page, page.images_changed)
    image_changes.hub().deliver("lab")
    assert Page.heard == ["lab"]
    gone = weakref.ref(page)
    del page
    gc.collect()
    assert gone() is None, "the hub kept its follower"
    image_changes.hub().deliver("lab")
    assert Page.heard == ["lab"] and all(entry[0]() is not None for entry in image_changes.hub().followers)
    with pytest.raises(TypeError):
        image_changes.follow(Page(), lambda host: None)
