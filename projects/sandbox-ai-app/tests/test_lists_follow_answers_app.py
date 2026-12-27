"""Review 2026-12-21 r3 L3 (app): lists that did not follow answers given elsewhere - Inspection › Allowed now (no
timer: on a tab or sandbox change only), Remembered (loaded once), the operator window's Network pane (at its
creation and after its own Allow). An answer given anywhere (the web, the CLI, a notification) changes this machine's
answered questions: Allowed now is read again while shown, Remembered when the project file of approvals changed."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from test_approvals_buttons import CONNECT, env, fake_run, page, question  # noqa: E402,F401


def test_an_answer_given_elsewhere_refreshes_allowed_now_and_remembered(env, qapp, page, monkeypatch):
    directory = fake_run(env)
    question(directory, "1766300000-1-1", **CONNECT)
    page.poll()
    page.page_tabs.setCurrentWidget(page.inspection)
    page.sections.setCurrentWidget(page.allowed)
    reads, loads = [], []
    monkeypatch.setattr(page.allowed, "refresh", lambda *a, **kw: reads.append(1))
    monkeypatch.setattr(page, "load_always", lambda *a, **kw: loads.append(1))
    page.always_loaded = True
    signature = [(1, 10)]
    monkeypatch.setattr(page.sai, "approved_signature", lambda: signature[0], raising=False)
    page.poll()  # (nothing new)
    assert reads == [] and loads == []
    # answered on the web: its .done appears; approved.json changed too (Allow always)
    (directory / "1766300000-1-1.done").write_text(json.dumps({"id": "1766300000-1-1", "decision": "allow",
                                                               "scope": "run", "reason": "answered"}))
    signature[0] = (2, 20)
    page.poll()
    assert reads == [1] and loads == [1]
    question(directory, "1766300000-1-2", done={"decision": "deny", "scope": "run", "reason": "answered"}, **CONNECT)
    page.poll()  # (the file of approvals as it was: Remembered not read again)
    assert reads == [1, 1] and loads == [1]



from test_operator_window import ops, question as op_question, running, settle  # noqa: E402,F401
from test_projects import window  # noqa: E402,F401


def test_the_operator_windows_network_pane_follows_an_answer_given_anywhere(ops, qapp, wait):  # noqa: F811
    instance = running(ops)
    page = ops.approvals
    page.show_open([("local", "claude-abc", {"workspace": "/srv/web"}, op_question("q1"))])
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    pane = operator.open_pane("network").widget()
    reads = []
    pane.refresh = lambda: reads.append(1)
    operator.questions_changed()
    page.show_open([])  # (answered elsewhere: the question is gone)
    operator.questions_changed()
    assert reads == [1]
