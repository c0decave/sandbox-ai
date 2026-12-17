"""The Connections page and Activity (user 2026-11-25): a connection the sandbox allowed that the host could not make
reads "failed" - the address with its pinned name, how it failed, "not refused by the sandbox" - in amber, never as a
refusal; a refusal before its destination was allowed during the run says so."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import activity_page, backend, theme, ui  # noqa: E402

FAILED = {"time": "2026-11-25T10:00:00Z", "event": "error", "destination": "18.190.81.45:443",
          "error": "connect: [Errno 111] Connection refused", "failure": "refused", "errno": "ECONNREFUSED",
          "names": ["upload.pypi.org"]}


def test_a_failed_connection_is_no_refusal():
    row = backend.summary(FAILED)
    assert row[1] == "failed"
    assert row[4] == "18.190.81.45:443 (upload.pypi.org)  (did not answer from the host: connection refused: " \
                     "ECONNREFUSED - not refused by the sandbox)"
    from sandbox_ai_app import i18n
    i18n.set_language("de")  # (the reviewers' fact of 2026-11-26: it had no German)
    try:
        assert backend.summary(FAILED)[4] == "18.190.81.45:443 (upload.pypi.org)  (vom Host aus keine Antwort: " \
            "Verbindung abgelehnt: ECONNREFUSED - nicht von der Sandbox verweigert)"
        # (each failure a whole phrase of its own: no "connection" + a slotted word, which Polish could not inflect)
        timed_out = dict(FAILED, failure="timed out", errno="")
        i18n.set_language("pl")
        assert "brak odpowiedzi z hosta: przekroczono limit czasu połączenia - " in backend.summary(timed_out)[4]
        i18n.set_language("fi")
        assert "isännältä: yhteyden aikakatkaisu - " in backend.summary(timed_out)[4]
    finally:
        i18n.set_language("en")
    old = backend.summary({"event": "error", "destination": "192.0.2.1:443", "error": "connect: timed out"})
    assert old[1] == "failed" and "connection timed out" in old[4]
    assert backend.summary({"event": "error", "destination": "x", "error": "ValueError: bad"})[1] == "error"
    assert backend.summary({"event": "tls-upstream-failed", "host": "h", "error": "certificate verify failed",
                            "failure": "certificate"})[1] == "tls-upstream-failed"


def test_the_connections_rows_colour_it_amber_and_say_a_later_allowance(qapp):
    records = [dict(FAILED),
               {"time": "2026-11-25T10:01:00Z", "event": "denied", "destination": "203.0.113.9:443",
                "reason": "not allowed by the network options"},
               {"time": "2026-11-25T10:02:00Z", "event": "tls", "destination": "203.0.113.9:443", "host": "x.example",
                "approval": {"decision": "allow", "scope": "run"}},
               {"time": "2026-11-25T10:03:00Z", "event": "denied", "destination": "203.0.113.7:443",
                "reason": "not allowed by the network options"}]
    page = ui.ConnectionsPage.__new__(ui.ConnectionsPage)  # (only its rows)
    page.filter, page.refused, page.row_cache = QtWidgets.QLineEdit(), QtWidgets.QCheckBox(), {}
    page.limits, page.row_show = type("Feed", (), {"data": None})(), "left"  # (no setting read: left)
    shown = page.rows(records, 0)
    assert [bad for _, _, bad, _ in shown] == ["warn", True, False, True]
    assert shown[1][0][4].endswith("- before it was allowed at 2026-11-25T10:02:00Z")
    assert "before it was allowed" not in shown[3][0][4]
    page.refused.setChecked(True)
    shown = page.rows(records, 0)
    assert len(shown) == 3, "only refused and errors: the failure stays in the list"
    assert shown[1][0][4].endswith("- before it was allowed at 2026-11-25T10:02:00Z"), "the allowance is known"


def test_activity_colours_a_failure_as_a_warning(qapp):
    assert activity_page.kind_color({"kind": "network", "details": {"verdict": "failed"}}) == theme.color("warn")
    assert activity_page.kind_color({"kind": "network", "details": {"verdict": "denied"}}) == theme.color("bad")
