"""Images page: several images at once (user 2026-12-09: "Warum kann man in der App nicht alle claude/codex/opencode...
Images bauen - mit 'alle markieren und bauen' oder 'Alle bauen' als Option?"). Build builds every image selected, one
after the other (sandbox-ai build A B C for the agents in one terminal: its progress per image and its summary; a
variant is a build of its own, after it), Build missing builds those not built yet, Build all is a button of its own
(sandbox-ai build all). The long ones are asked first; the page's status line says what was built and what failed."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QApplication  # noqa: E402

from sandbox_ai_app import widgets  # noqa: E402
from sandbox_ai_app.images_page import ImagesPage  # noqa: E402
from test_host_pages import env, sai  # noqa: E402,F401

DOCUMENT = [
    {"agent": "claude", "present": True, "image": "localhost/claude-sandbox:latest", "status": "current"},
    {"agent": "codex", "present": False, "image": "localhost/codex-sandbox:latest", "status": "not-built"},
    {"agent": "opencode", "present": False, "image": "localhost/opencode-sandbox:latest", "status": "not-built"},
    {"agent": "claude", "variant": "gpu", "target": "gpu", "present": True, "image": "localhost/claude-sandbox-gpu:latest",
     "extended": True},
]


@pytest.fixture
def page(qapp, sai, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    opened = []

    def terminal(argv, title, embedded=None, ended=None, **kw):
        opened.append((argv, title))
        terminal.ended = ended
        return True
    terminal.ended = None
    page = ImagesPage(sai, terminal)
    page.opened = opened
    page.terminal_call = terminal
    page.refresh = lambda: None  # (no podman here: the list read again after the builds)
    page.show_images(DOCUMENT)
    yield page
    page.deleteLater()


def select(page, *targets):
    widgets.select_keys(page.images, list(targets))
    QApplication.processEvents()


def test_several_agents_selected_are_one_build_command_that_builds_them_one_after_the_other(page):
    select(page, "claude", "codex")
    assert page.build_button.isEnabled(), "Build acts on every image selected"
    page.build()
    assert page.opened == [(page.sai.command("build", "claude", "codex"), "sandbox-ai build claude codex")]
    assert widgets.SHOWN and "2" in widgets.SHOWN[-1][1], "a long job: asked first, naming how many"


def test_one_image_selected_is_built_as_before_without_a_question(page):
    select(page, "codex")
    page.build()
    assert page.opened == [(page.sai.command("build", "codex"), "sandbox-ai build codex")]
    assert widgets.SHOWN == []


def test_a_variant_among_them_is_a_build_of_its_own_after_the_others(page):
    select(page, "claude", "gpu", "codex")
    page.build()
    assert [title for _argv, title in page.opened] == ["sandbox-ai build claude codex"], "one command at a time"
    assert "building 1 of 2" in page.status.text().lower() or "1 of 2" in page.status.text()
    page.terminal_call.ended(0)  # (the first ended: the variant follows)
    assert page.opened[1] == (page.sai.command("build", "--variant", "gpu"), "sandbox-ai build gpu")
    page.terminal_call.ended(1)
    assert "gpu" in page.status.text() and ("failed" in page.status.text().lower())
    assert page.build_queue == []


def test_a_failed_one_is_named_in_the_summary_and_the_others_still_run(page):
    select(page, "claude", "gpu")
    page.build()
    page.terminal_call.ended(2)
    assert len(page.opened) == 2, "the variant is built although the first failed: each build is its own"
    page.terminal_call.ended(0)
    said = page.status.text()
    assert "claude" in said and "gpu" in said


def test_build_missing_builds_exactly_the_images_not_built_yet(page):
    page.build_missing()
    assert page.opened == [(page.sai.command("build", "codex", "opencode"), "sandbox-ai build codex opencode")]
    assert widgets.SHOWN, "asked first"


def test_build_missing_with_everything_built_says_so(page):
    page.show_images([dict(item, present=True) for item in DOCUMENT])
    page.build_missing()
    assert page.opened == [] and widgets.SHOWN and "built" in widgets.SHOWN[-1][1]


def test_build_all_is_a_button_that_asks_then_runs_build_all(page):
    assert page.build_all_button.isVisibleTo(page) or not page.isVisible()
    page.build_all_button.click()
    assert widgets.SHOWN and widgets.SHOWN[-1][0] == "Build all images"
    assert page.opened[-1][0] == page.sai.command("build", "all")


def test_build_all_declined_builds_nothing(page, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    page.build_all_button.click()
    assert page.opened == []


def test_the_new_builds_are_in_the_right_click_menu_too(page):
    names = [text for text, _ in widgets.menu_entries(widgets.menu_of(page.images))]
    assert "Build missing" in names and "Build all" in names


def test_another_queue_is_not_started_while_one_runs(page):
    select(page, "claude", "gpu")
    page.build()
    select(page, "codex", "opencode")
    page.build()
    assert len(page.opened) == 1 and "running" in widgets.SHOWN[-1][1].lower()


def test_a_build_ended_by_the_human_closing_its_terminal_stops_the_rest(page):
    """Closing the tab ends the command by a signal (a negative status): that is the human's no, not one more failed
    build - no terminal opens that was not asked for; what was left is named."""
    select(page, "claude", "gpu", "codex")
    page.build()
    page.terminal_call.ended(-1)
    assert len(page.opened) == 1 and page.build_queue == [] and page.build_running is None
    said = page.status.text()
    assert "Stopped, not built: gpu" in said and "claude" in said and "codex" in said.split("Stopped")[0]


def test_stop_builds_leaves_the_ones_waiting_and_names_them(page):
    select(page, "claude", "gpu")
    page.build()
    assert not page.stop_builds_button.isHidden(), "a queue waits: there is something to stop"
    page.stop_builds_button.click()
    assert page.stop_builds_button.isHidden() and page.build_queue == []
    page.terminal_call.ended(0)
    assert len(page.opened) == 1
    assert "Built: claude" in page.status.text() and "Stopped, not built: gpu" in page.status.text()
    assert page.build_stopped == [] and not page.build_running


def test_the_stop_button_is_there_only_while_something_waits(page):
    select(page, "claude", "codex")
    page.build()
    assert page.stop_builds_button.isHidden(), "one command builds both: nothing waits"
    page.terminal_call.ended(0)
    select(page, "claude", "gpu")
    page.build()
    assert not page.stop_builds_button.isHidden()
    page.terminal_call.ended(0)
    assert page.stop_builds_button.isHidden(), "the last one runs: nothing waits"
