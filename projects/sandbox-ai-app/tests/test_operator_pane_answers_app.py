"""Approvals review 2026-12-21 r3 L8: the operator window's Approvals pane had Allow x3, Allow the name, Deny for this
run and Block always - not Deny once, nor All of this kind (with "Allow pushes to HOST without asking"): a push or
young-package flood could not be answered by kind there. The pane offers them as the Approvals page does. (Ask again
changes an answered question; the pane lists open questions only.)"""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from test_operator_window import ops, question, running, settle  # noqa: E402,F401
from test_projects import env, window  # noqa: E402,F401


def test_the_pane_offers_deny_once_and_all_of_this_kind(ops, qapp, wait, monkeypatch):  # noqa: F811
    instance = running(ops)
    page = ops.approvals
    push = {**question("q1", kind="push"), "category": "pushes"}
    page.show_open([("local", "claude-abc", {"workspace": "/srv/web"}, push)])
    monkeypatch.setattr(page, "answer_rules", lambda entry: {"allow": None, "deny": None, "block": None}
                        if entry else {"allow": "x", "deny": "x", "block": "x"})
    monkeypatch.setattr(page, "scope_refused", lambda entry, scope: None)
    answered = []
    monkeypatch.setattr(page, "answer", lambda decision, scope=None, entry=None, **kw: answered.append(
        (decision, scope, entry[1]["id"], bool(kw.get("all_of_kind")))))
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    pane = operator.open_pane("approvals").widget()
    pane.table.selectRow(0)
    assert pane.deny_once_button.isEnabled()
    pane.deny_once_button.click()
    assert answered[-1] == ("deny", "once", "q1", False)
    kinds = {name: action for name, action in pane.kind_actions.items()}
    kinds["kind-deny"].trigger()
    assert answered[-1] == ("deny", "run", "q1", True)
