"""Driven with real clicks (round 7, part C): the Images page's build queue with a FILLED list, on this machine and on
a host - three images selected, Build pressed, one build of the queue fails, another was stopped.

Found: the end of the queue said "Built: … Failed: gpu (see its terminal)" - where to look, and nothing to press: to
build the failed ones again one had to select them again and press Build. Now the status line has "Build again: NAMES"
for what failed or was stopped; pressed, exactly those are built (on the host the queue ran on), without the question
of a long job asked again."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

from sandbox_ai_app import widgets  # noqa: E402
from test_host_pages import choose, env, sai  # noqa: E402,F401
from test_images_build_many import DOCUMENT, page, select  # noqa: E402,F401


def again_buttons(page):  # noqa: F811
    return [button for button in page.findChildren(QPushButton)
            if button.isVisibleTo(page) and button.isEnabled() and button.text().startswith("Build again")]


@pytest.mark.parametrize("host", ["local", "ct1"])
def test_what_failed_in_the_queue_is_built_again_from_the_line_that_says_it(page, qapp, host):  # noqa: F811
    page.show()
    if host != "local":
        choose(page.hosts, host)
        page.show_images(DOCUMENT)
    select(page, "claude", "gpu", "codex")
    QTest.mouseClick(page.build_button, Qt.MouseButton.LeftButton)
    assert len(page.opened) == 1 and "1 of 2" in page.status.text()
    assert again_buttons(page) == []
    page.terminal_call.ended(0)   # claude and codex built
    page.terminal_call.ended(1)   # the variant failed
    assert "Failed: gpu" in page.status.text() and page.build_queue == []
    qapp.processEvents()
    (again,) = again_buttons(page)
    assert again.text() == "Build again: gpu"
    asked = len(widgets.SHOWN)
    QTest.mouseClick(again, Qt.MouseButton.LeftButton)
    assert len(page.opened) == 3, [title for _argv, title in page.opened]
    argv, title = page.opened[-1]
    assert "gpu" in title and (host == "local" or (host in title and argv[:3] == ["ssh", "-tt", host]))
    assert [shown for shown in widgets.SHOWN[asked:] if "long time" in str(shown)] == [], "not asked a second time"
    assert again_buttons(page) == [], "the line says the build now"
    page.terminal_call.ended(0)
    assert "Built: gpu" in page.status.text() and again_buttons(page) == []


def test_what_was_stopped_is_offered_again_too(page, qapp):  # noqa: F811
    page.show()
    select(page, "claude", "gpu", "codex")
    QTest.mouseClick(page.build_button, Qt.MouseButton.LeftButton)
    assert page.stop_builds_button.isVisible()
    QTest.mouseClick(page.stop_builds_button, Qt.MouseButton.LeftButton)
    page.terminal_call.ended(0)
    assert "Stopped, not built: gpu" in page.status.text()
    qapp.processEvents()
    (again,) = again_buttons(page)
    assert again.text() == "Build again: gpu"
