"""The Connections page shows a request and its answer as they went over the wire by default (sandbox-ai 0.2.84; the user,
2026-12-19: "so die Anfragen wie sie tatsaechlich ans target geschickt worden sind"): All (head and body), Headers or
Body of each, All first; sandbox-ai's own representation (the parsed record, its views) only with Parsed on, which is
remembered. Offscreen."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, response_panes, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def wired():
    return {"time": "2026-12-19T10:00:00Z", "connection": 4, "event": "http", "method": "POST",
            "url": "https://x.example/up", "status": 200, "rule": "(allow)",
            "request": {"headers": [["host", "x.example"]], "body": {"size": 5, "truncated": False, "text": "hello"},
                        "wire": {"head": "POST /up HTTP/1.1\r\nhost: x.example\r\nX-dup: 1\r\nx-DUP: 2\r\n"
                                         "Transfer-Encoding: chunked", "kept": 5,
                                 "framing": [[0, "5\r\n"], [5, "\r\n0\r\n\r\n"]]}},
            "response": {"status_line": "HTTP/1.1 200 OK", "headers": [["content-TYPE", "application/json"]],
                         "body": {"size": 8, "truncated": False, "text": '{"ok":1}'},
                         "wire": {"head": "HTTP/1.1 200 OK\r\ncontent-TYPE: application/json", "kept": 8}}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    return tmp_path


def choose(page, qapp, record):
    page.records, page.base = [record], 0
    page.show_records()
    page.table.selectRow(0)
    qapp.processEvents()


REQUEST_ALL = "POST /up HTTP/1.1\nhost: x.example\nX-dup: 1\nx-DUP: 2\nTransfer-Encoding: chunked\n\n5\nhello\n0\n\n"


def test_the_wire_is_the_default_of_request_and_answer_all_first(qapp, env):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    assert not page.parsed.isChecked() and page.view_box.isHidden()  # (its views are of the parsed record)
    assert [page.request_part.tabText(i) for i in range(3)] == ["All", "Headers", "Body"]
    assert [page.response.tabs.tabText(i) for i in range(3)] == ["All", "Headers", "Body"]
    choose(page, qapp, wired())
    assert page.request_part.currentIndex() == 0 and page.detail.toPlainText() == REQUEST_ALL
    assert page.response.tabs.currentIndex() == 0
    assert page.response.all.toPlainText() == 'HTTP/1.1 200 OK\ncontent-TYPE: application/json\n\n{"ok":1}'
    assert page.response.headers.toPlainText() == "HTTP/1.1 200 OK\ncontent-TYPE: application/json"
    assert page.response.text.toPlainText() == '{"ok":1}'  # (as it came: not indented)
    page.request_part.setCurrentIndex(1)
    assert page.detail.toPlainText() == REQUEST_ALL.split("\n\n")[0]
    page.request_part.setCurrentIndex(2)
    assert page.detail.toPlainText() == "5\nhello\n0\n\n"
    page.deleteLater()


def test_parsed_shows_sandbox_ai_s_own_representation_and_is_remembered(qapp, env, tmp_path):
    from sandbox_ai_app import state
    from sandbox_ai_app.ui import ConnectionsPage
    sai = backend.SandboxAI()
    page = ConnectionsPage(sai)
    choose(page, qapp, wired())
    kept = state.State(tmp_path / "state.json", delay=10 ** 6)
    kept.check("connections-parsed", page.parsed)
    page.parsed.setChecked(True)
    assert not page.view_box.isHidden() and page.request_part.isHidden()
    assert '"rule": "(allow)"' in page.detail.toPlainText()
    assert page.response.text.toPlainText() == '{\n  "ok": 1\n}'  # (the parsed view: indented)
    kept.flush()
    again = ConnectionsPage(sai)
    later = state.State(tmp_path / "state.json")
    later.check("connections-parsed", again.parsed)
    assert again.parsed.isChecked()
    page.deleteLater()
    again.deleteLater()


def test_an_older_record_says_it_is_rebuilt_and_a_masked_key_is_named(qapp, env):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    old = wired()
    del old["request"]["wire"], old["response"]["wire"]
    choose(page, qapp, old)
    assert page.detail.toPlainText().startswith("POST /up HTTP/1.1\nhost: x.example\n\nhello")
    assert "Rebuilt from the parsed record" in page.request_notes.text()
    assert page.request_notes.isHidden()  # (an explanation: only with the setting explanations on, 2026-12-21)
    widgets.set_explanations_shown(True)
    assert not page.request_notes.isHidden()
    masked = wired()
    masked["request"]["wire"]["head"] += "\r\nAuthorization: Bearer " + "*" * 20
    masked["request"]["wire"]["masked"] = ["Authorization"]
    choose(page, qapp, masked)
    assert "Authorization" in page.request_notes.text() and "*" * 20 in page.detail.toPlainText()
    page.deleteLater()


def test_the_response_search_still_finds_in_the_body_tab(qapp, env):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    choose(page, qapp, wired())
    page.response.search.setText("ok")
    assert page.response.tabs.currentIndex() == 2 and page.response.found.text() == "1 found"
    assert response_panes.SAVE_TYPES  # (Save body as… is the same)
    json.dumps(page.viewed(wired(), "recorded"))
    page.deleteLater()
