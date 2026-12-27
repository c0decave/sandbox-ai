"""Audit round 8 A8-12: a filter this sandbox-ai cannot apply yet is marked on its field - the outcome too (it was
dropped without a word) - and "Update sandbox-ai" stands beside the filters; the update loads the filters afresh and
applies them again. A wrong value of a field is told in that field's own words, never another field's."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, conn_page_filters, ui_connections, update_offer  # noqa: E402
from r6_fake import Launcher, settle  # noqa: E402
from test_ui import env  # noqa: E402,F401


def records():
    return [{"time": "2026-12-26T09:00:0%dZ" % i, "event": event, "method": "GET", "url": f"https://h{i}.example/x",
             "host": f"h{i}.example", "status": 200 if event == "http" else None}
            for i, event in enumerate(["http", "denied", "http", "denied"])]


@pytest.fixture
def page(qapp, env, monkeypatch):  # noqa: F811
    sai = backend.SandboxAI()
    Launcher(monkeypatch, sai, {})
    shown = ui_connections.ConnectionsPage(sai)
    shown.resize(1200, 800)
    shown.show()
    settle(qapp, 0.5)
    yield shown
    shown.close()
    shown.deleteLater()
    settle(qapp, 0.2)


def test_an_older_sandbox_ai_marks_the_outcome_and_offers_its_update(page, qapp, monkeypatch):
    monkeypatch.setattr(page, "finder", lambda: None)  # (a sandbox-ai with no conn_filter yet)
    page.apply(("x", 4), records())
    settle(qapp, 0.3)
    assert not page.filter_update.isVisible()
    page.f_outcome.setCurrentIndex(page.f_outcome.findData("refused"))
    settle(qapp, 0.5)
    assert page.f_outcome.property("invalid") is True, page.f_outcome.toolTip()
    assert "update it" in page.f_outcome.toolTip()
    assert page.filter_update.isVisible() and page.filter_update.text().startswith("Update sandbox-ai")
    ran = []
    monkeypatch.setattr(update_offer, "run", lambda parent, sai, host, then=None, from_here=False: ran.append(host)
                        or then())
    forgotten = []
    monkeypatch.setattr(page.sai, "forget_module", lambda name: forgotten.append(name))
    monkeypatch.setattr(page, "finder", lambda: backend.SandboxAI.module(page.sai, "conn_filter"))  # (updated)
    page.filter_update.click()
    settle(qapp, 0.5)
    assert ran == ["local"] and forgotten == ["conn_filter"]
    assert not page.filter_update.isVisible() and page.f_outcome.property("invalid") is not True


def test_a_wrong_value_is_told_in_its_own_fields_words(page, qapp, monkeypatch):
    """A field with no wording of its own is not told the Kind field's words."""
    class Filters:
        def __init__(self, **given):
            if "protocol" in given or "outcome" in given:
                raise ValueError("no")

    class Found:
        pass
    found = Found()
    found.Filters = Filters
    monkeypatch.setattr(page, "finder", lambda: found)
    monkeypatch.setitem(conn_page_filters.WRONG, "protocol", None)
    conn_page_filters.WRONG.pop("protocol")
    page.apply(("x", 4), records())
    page.more_filters.setChecked(True)
    page.f_protocol.setText("redis")
    page.current_filters()
    assert "kind" not in page.f_protocol.toolTip().lower(), page.f_protocol.toolTip()
    assert "protocol" in page.f_protocol.toolTip().lower() and page.filter_update.isVisible()
