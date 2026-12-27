"""Approvals: what the page names as the way on is a button of the row (dead-end audit r4 P6, P7, P14).

P6: Refused said "… until the cut is lifted (Sessions › Kill switch).", "… (Inspection › Remembered › Forget lifts
it).", "`sandbox-ai net untaint` takes that back" - another page or a command. Now Lift the cut, Forget… and Untaint…
are buttons beside the reason, done on the host of the start shown."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import widgets  # noqa: E402
from test_remote_parity import BLOCKED, answer, approvals, asked, env, sai  # noqa: E402,F401

REFUSED = [
    {"time": "2026-11-16T10:00:00Z", "run": "claude-7", "kind": "cut", "what": "pypi.org:443", "count": 1,
     "actions": []},
    {"time": "2026-11-16T10:01:00Z", "run": "claude-7", "kind": "blocked", "what": "evil.example:443", "count": 1,
     "target": {"host": "evil.example"}, "actions": []},
    {"time": "2026-11-16T10:02:00Z", "run": "claude-7", "kind": "taint", "what": "api.x:443", "count": 1,
     "actions": []},
    {"time": "2026-11-16T10:03:00Z", "run": "claude-7", "kind": "policy", "what": "api.y:443", "count": 1,
     "actions": []},
]


@pytest.fixture
def refused(approvals, sai):  # noqa: F811
    _header, blocked, _allowed = approvals
    answer(sai, ["approvals", "blocked", "wild-dromouse", "--json"], REFUSED)
    blocked.show()
    blocked.refresh(force=True)
    assert blocked.table.rowCount() == 4
    return blocked


def choose(blocked, what):
    blocked.table.clearSelection()
    blocked.table.selectRow(next(row for row in range(blocked.table.rowCount())
                                 if blocked.table.item(row, 3).text() == what))
    return blocked.detail


def press(detail, qapp):
    button = detail.own_fix
    assert button.isVisible()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    for _ in range(3):
        qapp.processEvents()


def test_a_cut_refusal_has_lift_the_cut_which_lifts_it_on_the_starts_host(refused, sai, qapp):  # noqa: F811
    detail = choose(refused, "pypi.org:443")
    assert "Sessions ›" not in detail.text() and detail.own_fix.text() == "Lift the cut"
    press(detail, qapp)
    assert ("net", "cut", "claude-7", "off", "--json") in asked(sai)
    assert asked(sai)[-1] == ("approvals", "blocked", "wild-dromouse", "--json"), "then read again"
    assert not [entry for entry in sai.asked if entry[0] == "local"], "nothing to this machine"


def test_an_always_blocked_one_has_forget_asked_first_on_the_starts_host(refused, sai, qapp):  # noqa: F811
    detail = choose(refused, "evil.example:443")
    assert "Inspection ›" not in detail.text() and detail.own_fix.text() == "Forget…"
    press(detail, qapp)
    assert ("approvals", "forget", "/srv/work/project", "evil.example") in asked(sai)
    assert any("Forget the block of evil.example" in text for _title, text, *_ in widgets.SHOWN)


def test_a_tainted_runs_refusal_has_untaint_asked_first(refused, sai, qapp, monkeypatch):  # noqa: F811
    detail = choose(refused, "api.x:443")
    assert "sandbox-ai net untaint" not in detail.text() and detail.own_fix.text() == "Untaint…"
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    press(detail, qapp)
    assert ("net", "untaint", "claude-7") not in asked(sai), "declined: nothing is done"
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    press(detail, qapp)
    assert ("net", "untaint", "claude-7") in asked(sai)


def test_a_refusal_nothing_here_lifts_and_several_selected_have_no_button(refused, sai):  # noqa: F811
    detail = choose(refused, "api.y:443")
    assert "own_fix" not in detail.__dict__ or not detail.own_fix.isVisible()
    choose(refused, "pypi.org:443")
    assert detail.own_fix.isVisible()
    refused.table.selectAll()
    assert not detail.own_fix.isVisible()


# -- P14: a host's question without its text ---------------------------------------------------------------------------

KINDS = ("bridge", "browser", "canary", "connect", "device", "dns", "http", "mcp", "mcp-egress", "mcp-tools", "mode",
         "name", "push", "ssh-legacy-crypto", "ssh-pin-host", "ssh-sign", "tool")


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize("kind", KINDS)
def test_a_hosts_question_without_its_text_is_never_shown_as_its_kinds_identifier(kind, language):
    from sandbox_ai_app import backend, i18n, pages
    i18n.set_language(language)
    try:
        for fields in ({"kind": kind}, {"kind": kind, "question": ""}, {"kind": kind, "question": None}):
            question = backend.RemoteQuestion("h1", {"id": "1763500000-1-1", "run": "claude-7", **fields})
            assert question.get("kind") == kind
            said = pages.describe(question)
            assert said == pages.kind_name(kind) and said != "?", said
            if "-" in kind or language == "de" and kind not in ("canary", "push"):
                assert kind not in said.split(), said  # (the identifier itself: "mcp-egress", "ssh-pin-host", "dns")
        said = pages.describe(backend.RemoteQuestion("h1", {"id": "1763500000-1-1", "run": "claude-7", "kind": kind,
                                                            "question": "what the host said"}))
        assert said == "what the host said"
    finally:
        i18n.set_language("en")
