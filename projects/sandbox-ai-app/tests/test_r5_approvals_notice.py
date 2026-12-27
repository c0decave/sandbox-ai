"""Approvals: a host's answers that cannot be read are a notice with its fix (dead-end audit r5 S11).

Before: "{host}: no answer (…)" was put into the history's text box, where no fix can stand - a changed host key, a
locked store, a too-old sandbox-ai there had nothing to press. Now the box only says that the host is being asked;
why it did not answer is a status line (widgets.NoticeLabel) with the fix beside it, and the history is read again
after it. (The page keeps this box hidden since its history became tabs of the one table: the test shows it.)"""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402

from sandbox_ai_app import backend, ssh_offer  # noqa: E402
from test_approvals_buttons import env, page  # noqa: E402,F401


def test_a_hosts_answers_that_cannot_be_read_are_a_notice_with_the_fix(page, qapp, monkeypatch, wait):  # noqa: F811
    one = page
    one.resize(1000, 700)
    one.show()
    one.history_box.show()
    calls = []

    def questions(name, *a, **k):
        calls.append(name)
        if len(calls) == 1:
            raise ValueError(backend.ssh_noted("h1: its host key changed", "h1", "host-key-changed"))
        return []
    monkeypatch.setattr(one.sai, "host_questions", questions)
    monkeypatch.setattr(one.sai, "host_key_review", lambda *a, **k: {}, raising=False)
    monkeypatch.setattr(ssh_offer, "named", lambda sai_, host_: host_)
    monkeypatch.setattr(ssh_offer, "offer", lambda parent, sai_, host_, problem, then=None: then())
    one.fill_hosts(["h1"])
    one.history_host.setCurrentIndex(one.history_host.findData("h1"))
    one.load_history()
    assert wait(lambda: "no answer" in one.history_note.text())
    assert "no answer" not in one.history_text.toPlainText() and not one.history_text.isVisibleTo(one.history_box)
    assert one.history_note.property("role") == "notice-error" and one.history_note.isVisibleTo(one.history_box)
    fix = [b for b in one.findChildren(QPushButton) if b.objectName() == "ssh_fix_button" and b.isVisibleTo(one.history_box)]
    assert len(fix) == 1
    QTest.mouseClick(fix[0], Qt.MouseButton.LeftButton)
    assert wait(lambda: len(calls) == 2 and not one.history_note.isVisibleTo(one.history_box)), "read again, the notice gone"


def test_this_machines_history_shows_no_notice(page, qapp):  # noqa: F811
    page.show()
    page.load_history()
    assert not page.history_note.isVisibleTo(page) and page.history_note.text() == ""
