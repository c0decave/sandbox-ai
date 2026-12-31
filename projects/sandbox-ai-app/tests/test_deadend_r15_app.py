"""Approvals › Blocked: a refusal of the run's security mode has its way on as a button (dead-end round R15).

Before, the reason said "Start again with a laxer mode if you mean it." and nothing beside it changed the mode: now
Security mode… asks which mode and changes it on the run's host as the Sessions page's menu does
(security_mode.change: its plan, its one question, a restart where one is needed)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import security_mode, widgets  # noqa: E402
from test_remote_parity import answer, approvals, env, sai  # noqa: E402,F401

REFUSED = [
    {"time": "2026-12-29T10:00:00Z", "run": "claude-7", "kind": "mode", "what": "api.y:443", "count": 1,
     "actions": []},
    {"time": "2026-12-29T10:01:00Z", "run": "claude-7", "kind": "policy", "what": "api.z:443", "count": 1,
     "actions": []},
]


@pytest.fixture
def refused(approvals, sai):  # noqa: F811
    _header, blocked, _allowed = approvals
    answer(sai, ["approvals", "blocked", "wild-dromouse", "--json"], REFUSED)
    blocked.show()
    blocked.refresh(force=True)
    assert blocked.table.rowCount() == 2
    return blocked


def select(blocked, what):
    blocked.table.clearSelection()
    blocked.table.selectRow(next(row for row in range(blocked.table.rowCount())
                                 if blocked.table.item(row, 3).text() == what))
    return blocked.detail


def test_a_mode_refusal_has_security_mode_which_changes_it_on_the_runs_host(refused, qapp, monkeypatch):
    changed = []
    monkeypatch.setattr(security_mode, "change", lambda page, sai, instance, mode, **kw: changed.append(
        (instance.host, security_mode.run_of(instance), mode)))
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "low")
    detail = select(refused, "api.y:443")
    assert detail.own_fix.isVisible() and detail.own_fix.text() == "Security mode…"
    QTest.mouseClick(detail.own_fix, Qt.MouseButton.LeftButton)
    for _ in range(3):
        qapp.processEvents()
    assert changed == [("ct1", ("claude-7", "ct1"), "low")], changed


def test_declined_nothing_changes_and_the_policys_refusal_keeps_no_button(refused, qapp, monkeypatch):
    changed = []
    monkeypatch.setattr(security_mode, "change", lambda *a, **kw: changed.append(a))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    detail = select(refused, "api.y:443")
    QTest.mouseClick(detail.own_fix, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert changed == []
    select(refused, "api.z:443")
    assert not detail.own_fix.isVisible(), "the administrator's policy: only the administrator changes it"
