"""The emergency stop says a host it did not reach in the window, with that host's fix (dead-end audit r8 A8-2, A8-20).

Before: "Not cut: h1: …" went only into a notification - and notifications are off by default, so only the log had
it: the human believed every sandbox was cut while h1's still ran. Now each host that failed is a warning in the
window, the error first: a locked store is the primary password's question at once (that host's), a too-old
sandbox-ai has its Update beside OK, any other failure has "Try again on HOST" - and then the cut runs once more on
that host alone. The notification's way back is its button "Lift every cut…", never menus and a command in words."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

from sandbox_ai_app import backend, update_offer, widgets  # noqa: E402
from r6_fake import Launcher, password, settle, wait  # noqa: E402
from test_ui import env, window  # noqa: E402,F401


def cut_answer(host, words):
    if words[:2] == ("net", "cut"):
        return 0, json.dumps({"runs": [{"run": f"web-{host}", "name": f"web-{host}", "ok": True, "cut": "all"}]}), ""
    return None


@pytest.fixture
def stop(window, qapp, monkeypatch):  # noqa: F811
    """(window, launcher factory): h1 is the one remote host; the notifications as by default (off)."""
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["h1"], raising=False)
    assert not backend.setting("notifications")

    def launcher(mode, refuses=None):
        return Launcher(monkeypatch, window.sai, {"h1": mode}, answer=cut_answer,
                        refuses=refuses or (lambda host, words: words[:2] == ("net", "cut")))
    yield window, launcher
    wait(qapp, lambda: not window.running_work(), 10)  # (a cut on its way: the window's end would ask)
    for one in boxes(window):
        one.close()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)


def cuts(launcher, host):
    return launcher.sent("net", "cut", host=host)


def boxes(window):
    return [one for one in QtWidgets.QApplication.topLevelWidgets() if one.isVisible() and one is not window
            and "Emergency stop" in one.windowTitle()]


def test_a_locked_host_is_its_password_question_at_once_then_cut_alone(stop, qapp, monkeypatch):
    window, make = stop
    launcher = make("locked")
    password(monkeypatch)
    window.request_cut("all")
    assert wait(qapp, lambda: launcher.sent("secrets", "unlock", host="h1")), "the password was not asked for h1"
    assert wait(qapp, lambda: len(cuts(launcher, "h1")) == 2), cuts(launcher, "h1")
    settle(qapp, 0.3)
    assert len(cuts(launcher, "local")) == 1, "this machine is cut once: the retry is h1's alone"
    assert not boxes(window)


def test_a_too_old_host_has_its_update_beside_ok_then_is_cut_again(stop, qapp, monkeypatch):
    window, make = stop
    launcher = make("too-old")
    updated = []

    def update(parent, sai, host, then=None, from_here=False):
        updated.append(host)
        launcher.modes["h1"] = "ok"
        then()
    monkeypatch.setattr(update_offer, "run", update)
    window.request_cut("all")
    assert wait(qapp, lambda: boxes(window)), "nothing is said in the window"
    (box,) = boxes(window)
    texts = " ".join(label.text() for label in box.findChildren(QtWidgets.QLabel))
    assert "Not cut on h1" in texts, texts
    (button,) = [one for one in box.findChildren(QPushButton) if one.isVisible() and "Update" in one.text()]
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(cuts(launcher, "h1")) == 2) and updated == ["h1"]
    assert len(cuts(launcher, "local")) == 1


def test_a_failure_without_a_fix_has_try_again_on_that_host(stop, qapp, monkeypatch):
    window, make = stop
    launcher = make("ok")
    failing = [True]

    def answer(host, words):
        if words[:2] == ("net", "cut") and host == "h1" and failing[0]:
            return 1, "", "sandbox-ai: the proxy of web-h1 did not answer in time"
        return cut_answer(host, words)
    launcher.answer = answer
    window.request_cut("all")
    assert wait(qapp, lambda: boxes(window)), "nothing is said in the window"
    (box,) = boxes(window)
    (again,) = [one for one in box.findChildren(QPushButton) if one.text() == "Try again on h1"]
    asked, failing[0] = len(cuts(launcher, "h1")), False
    QTest.mouseClick(again, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(cuts(launcher, "h1")) == asked + 1)
    settle(qapp, 0.3)
    assert len(cuts(launcher, "local")) == 1 and not boxes(window)


def test_the_way_back_is_a_button_never_menus_in_words(stop, qapp, monkeypatch):
    window, make = stop
    make("ok", refuses=lambda host, words: False)
    said = []
    monkeypatch.setattr(window, "notify", lambda title, text, level="warning", action=None: said.append(
        (text, action)))
    window.request_cut("all")
    assert wait(qapp, lambda: said)
    text, action = said[0]
    assert "File ›" not in text and "net cut --all-runs off" not in text, text
    assert action is not None and action[0] == "Lift every cut…" and action[1] == window.lift_every_cut
