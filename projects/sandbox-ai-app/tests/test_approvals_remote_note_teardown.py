"""The Approvals page's note about hosts that did not answer is written when a background read of the hosts ends
(hosts_listed, a host's read): such a result can arrive while the page is being taken down - the page still valid, its
note label already deleted (test_layout, 2026-12-02: "Internal C++ object (PySide6.QtWidgets.QLabel) already deleted"
from show_remote_note). Then there is nothing to show: no error."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
shiboken6 = pytest.importorskip("shiboken6")

from sandbox_ai_app import backend, pages, short_notices, widgets  # noqa: E402


@pytest.fixture
def page(qapp, tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setattr(short_notices, "SHOWN", [])
    made = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    yield made
    made.timer.stop()
    made.blocked.timer.stop()
    made.deleteLater()


def test_a_hosts_result_after_the_note_was_deleted_is_no_error(page):
    page.remote_problems["far"] = "no route to host"
    shiboken6.delete(page.remote_note)
    page.show_remote_note()  # (raised RuntimeError: Internal C++ object already deleted)


def test_the_note_still_names_a_host_that_did_not_answer(page):
    page.remote_problems["far"] = "no route to host"
    page.show_remote_note()
    assert "far" in page.remote_note.text() and not page.remote_note.isHidden()
