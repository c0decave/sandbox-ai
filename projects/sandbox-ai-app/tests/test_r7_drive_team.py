"""Driven with real clicks (round 7, part C): the Team page on a host with a FILLED list - Post… with its dialog
filled in - while the host's sandbox-ai refuses `team post`: the secrets locked, too old (status 2), a block of lines.

What must hold: the fix is asked or offered in place, and after it the same task is posted by itself - the human
types and presses nothing again. (Holds: the page's failure goes through the one funnel, which finds the call that
failed - again.py.)"""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPushButton  # noqa: E402

from sandbox_ai_app import team_page, widgets  # noqa: E402
from r6_fake import Asks, Launcher, password, settle, wait  # noqa: E402
from test_r6_read_again import top  # noqa: E402,F401
from test_ui import env  # noqa: E402,F401

SHOW = {"name": "alpha", "members": ["claude", "codex"], "lead": "claude", "workspace": "/srv/w", "options": [],
        "states": {"claude": "running", "codex": "running"}, "board": {"tasks": []}}


class Hosted(Launcher):
    def call(self, *args):
        if args[:2] == ("hosts", "update"):
            self.asked.append((str(args[2]), ("update",)))
            self.modes[str(args[2])] = "ok"
            return 0, json.dumps([{"name": str(args[2]), "before": "0.2.70", "after": "0.2.87", "changed": True}]), ""
        return super().call(*args)


def answers(host, words):
    if words[:2] == ("team", "list"):
        return 0, "alpha  claude, codex  /srv/w\n", ""
    if words[:2] == ("team", "show"):
        return 0, json.dumps(SHOW), ""
    return None


@pytest.mark.parametrize("mode", ["locked", "too-old", "block"])
def test_a_task_the_host_refuses_is_posted_after_its_fix(top, qapp, monkeypatch, mode):  # noqa: F811
    Asks(monkeypatch, team_page)
    password(monkeypatch)
    launcher = Hosted(monkeypatch, top.sai, {"h1": mode}, answer=answers,
                      refuses=lambda host, words: words[:2] == ("team", "post"))
    ran_in_tab = top.in_terminal

    def in_terminal(argv, title, **kw):
        launcher.modes["h1"] = "ok"
        return ran_in_tab(argv, title, **kw)
    monkeypatch.setattr(top, "in_terminal", in_terminal)
    real = widgets.exec_dropped

    def exec_dropped(dialog, *args):
        if not isinstance(dialog, team_page.PostDialog):
            return real(dialog, *args)
        dialog.show()
        qapp.processEvents()
        if not dialog.task.toPlainText():
            QTest.keyClicks(dialog.task, "run the tests")
        post = next(b for b in dialog.findChild(QDialogButtonBox).buttons() if b.text() == "Post")
        QTest.mouseClick(post, Qt.MouseButton.LeftButton)
        return dialog.result()
    monkeypatch.setattr(widgets, "exec_dropped", exec_dropped)
    page = team_page.TeamPage(top.sai, top.in_terminal)
    top.page.layout().addWidget(page)
    page.show()
    page.hosts.set_host("h1")
    assert wait(qapp, lambda: page.table.rowCount() == 1), launcher.asked
    page.table.selectRow(0)
    assert wait(qapp, lambda: launcher.sent("team", "show", host="h1")), launcher.asked
    settle(qapp, 0.3)
    assert page.chosen() == "alpha" and page.post_button.isEnabled(), page.post_button.toolTip()
    QTest.mouseClick(page.post_button, Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: launcher.sent("team", "post", host="h1")), launcher.asked
    if mode != "locked":
        assert wait(qapp, lambda: [w for w in QtWidgets.QApplication.topLevelWidgets()
                                   if w.isVisible() and w is not top and w.windowTitle() == "Team alpha"])
        settle(qapp, 0.3)
        box = next(w for w in QtWidgets.QApplication.topLevelWidgets()
                   if w.isVisible() and w is not top and w.windowTitle() == "Team alpha")
        fixes = [b for b in box.findChildren(QPushButton) if b.isVisibleTo(box) and b.isEnabled()
                 and b.text().startswith(("Update sandbox-ai", "Run in a"))]
        assert fixes, f"{mode}: no fix in the box: {[b.text() for b in box.findChildren(QPushButton)]}"
        QTest.mouseClick(fixes[0], Qt.MouseButton.LeftButton)
    assert wait(qapp, lambda: len(launcher.sent("team", "post", host="h1")) == 2), launcher.asked
    posts = [said for _at, said in launcher.sent("team", "post", host="h1")]
    assert posts[0] == posts[1] and posts[0][-1] == "run the tests"
    if mode == "locked":
        assert launcher.sent("secrets", "unlock", host="h1")
