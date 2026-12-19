"""Copy as curl command / Python script / Ruby script on the Connections page (sandbox-ai 0.2.84; the user, 2026-12-19):
a right click on a request and the request pane's Copy as… button offer the same three entries (a list's buttons and
its right-click menu offer the same commands); each puts the request on the clipboard as it went over the wire, the
credential the proxy put in still stars with a comment that names the header - never a real secret. A record that
holds no HTTP request, or several chosen: off, with the reason. Offscreen."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtGui import QGuiApplication  # noqa: E402
from sandbox_ai_app import backend, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

ENTRIES = ["Copy as curl command", "Copy as Python script", "Copy as Ruby script", "Copy as hex dump"]


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    return tmp_path


def wired():
    return {"time": "2026-12-19T10:00:00Z", "connection": 4, "event": "http", "method": "POST",
            "url": "https://x.example/up", "status": 200, "api_keys": ["x.example"],
            "request": {"headers": [["host", "x.example"]], "body": {"size": 5, "text": "hel'o"},
                        "wire": {"head": "POST /up HTTP/1.1\r\nhost: x.example\r\nAuthorization: Bearer **********\r\n"
                                         "X-dup: 1\r\nx-DUP: 2\r\nContent-Length: 5", "kept": 5,
                                 "masked": ["Authorization"]}},
            "response": {"status_line": "HTTP/1.1 200 OK", "headers": [], "body": {"size": 0, "text": ""},
                         "wire": {"head": "HTTP/1.1 200 OK", "kept": 0}}}


def raw():
    return {"time": "2026-12-19T10:00:01Z", "connection": 5, "event": "raw", "destination": "192.0.2.1:22",
            "bytes_out": 10, "bytes_in": 20}


def page_with(qapp, records):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    page.listing += 1  # (the listing of this machine's log folders still on its way is dropped: these records stay)
    page.records, page.base = list(records), 0
    page.show_records()
    qapp.processEvents()
    return page


def menu_texts(page):
    return [(text, enabled) for text, enabled in widgets.menu_entries(widgets.menu_of(page.table))]


def test_right_click_and_the_button_offer_the_three_exports(qapp, env):
    page = page_with(qapp, [wired(), raw()])
    page.table.selectRow(0)
    qapp.processEvents()
    entries = dict(menu_texts(page))
    assert all(entries.get(text) is True for text in ENTRIES), entries
    assert [text for text, _ in menu_texts(page)][:4] == ENTRIES  # (first: the request's own commands)
    assert [action.text() for action in page.copy_as.menu().actions()] == ENTRIES
    assert page.copy_as.isEnabled()
    for action, kind in zip(page.copy_as.menu().actions(), ("curl", "python", "ruby")):
        QGuiApplication.clipboard().setText("")
        action.trigger()
        copied = QGuiApplication.clipboard().text()
        assert "Authorization: Bearer **********" in copied or "b'Bearer **********'" in copied, kind
        assert "Authorization: the credential sandbox-ai put in is stars here - fill in its value" in copied, kind
        assert {"curl": "curl --http1.1", "python": "http.client", "ruby": "Net::HTTPResponse"}[kind] in copied
    QGuiApplication.clipboard().setText("")
    widgets.menu_of(page.table).actions()[0].trigger()  # (the right click's entry does the same)
    assert QGuiApplication.clipboard().text().splitlines()[-1].startswith("printf 'hel'\\''o' | curl --http1.1")


def test_no_request_or_several_rows_turn_it_off_with_the_reason(qapp, env):
    page = page_with(qapp, [wired(), raw()])
    page.table.selectRow(1)
    qapp.processEvents()
    assert not page.copy_as.isEnabled() and "This record holds no HTTP request." in page.copy_as.toolTip()
    assert all(dict(menu_texts(page)).get(text) is False for text in ENTRIES)
    assert all(not action.isEnabled() for action in page.copy_as.menu().actions())
    page.table.selectAll()
    qapp.processEvents()
    assert not page.copy_as.isEnabled() and "Choose one request." in page.copy_as.toolTip()
