"""Connections with a host chosen (0.2.87, remote parity): the request chosen is read on that host as its proxy
recorded it (`logs SOURCE --connections --parsed`) and shown with its headers, body and answer - before, a host's list
had the event's summary only and Parsed, the request views and the Response pane were hidden. Offscreen."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, ui_connections as UC, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
FULL = [{"time": "2026-12-25T10:00:00.120Z", "event": "http", "method": "POST", "url": "https://api.example/v1",
         "status": 200, "connection": 3, "request_headers": {"content-type": "application/json"},
         "request_body": "{\"q\": \"far-question\"}", "response": {"status_line": "HTTP/1.1 200 OK", "headers": [["content-type", "text/plain"]],
                      "body": "far-answer"}},
        {"time": "2026-12-25T10:00:09.000Z", "event": "http", "method": "POST", "url": "https://api.example/v1",
         "status": 200, "connection": 4, "request_body": "later"}]
ACTIVITY = [{"kind": "network", "time": "2026-12-25T10:00:00.120Z", "summary": "allowed: POST https://api.example/v1",
             "details": {"verdict": "allowed", "event": "http", "method": "POST", "url": "https://api.example/v1",
                         "status": 200}}]


def test_the_record_of_a_list_entry_is_found_by_what_it_names_and_its_time():
    entry = {**ACTIVITY[0]["details"], "time": ACTIVITY[0]["time"]}
    assert UC.matching_record(entry, FULL) is FULL[0]
    assert UC.matching_record({**entry, "time": "2026-12-25T10:00:08.500Z"}, FULL) is FULL[1]
    assert UC.matching_record({**entry, "time": "2026-12-25T11:00:00Z"}, FULL) is None
    assert UC.matching_record({**entry, "status": 500}, FULL) is None
    assert UC.record_seconds({"time": "2026-12-25T10:00:00"}) == UC.record_seconds({"time": "2026-12-25T10:00:00Z"})


def test_the_backend_asks_the_host_for_the_records_as_recorded(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    sai, asked = backend.SandboxAI(), []
    monkeypatch.setattr(sai, "host_run", lambda host, *args, **kw: asked.append((host, args)) or (
        0, "\n".join(json.dumps(r) for r in FULL) + "\nnot json\n", ""))
    assert sai.host_connection_records("far", ["run-1"]) == FULL
    assert asked[-1] == ("far", ("logs", "run-1", "--connections", "--parsed", "-n", "300"))
    sai.host_connection_records("far", ["--session", "mine"], 20)
    assert asked[-1][1][:2] == ("logs", "mine") and asked[-1][1][-1] == "20"
    sai.host_connection_records("far", ["--project", "/srv/p"])
    assert asked[-1][1][:2] == ("logs", "--project=/srv/p")
    sai.host_connection_records("far", ["--log-dir", "/srv/logs"])
    assert asked[-1][1][:2] == ("logs", "/srv/logs")
    with pytest.raises(ValueError):
        sai.host_connection_records("far", ["--evil"])
    monkeypatch.setattr(sai, "host_run", lambda host, *args, **kw: (1, "", "sandbox-ai logs: no connection log"))
    with pytest.raises(ValueError, match="no connection log"):
        sai.host_connection_records("far", ["run-1"])


def test_a_hosts_request_is_shown_as_recorded_with_its_answer(qapp, wait, tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    sai = backend.SandboxAI()
    monkeypatch.setattr(sai, "hosts_supported", lambda: True)
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "far", "kind": "ssh", "ssh": "me@far.example"}])

    def host_run(host, *args, **kw):
        if args[:1] == ("activity",):
            return 0, "\n".join(json.dumps(r) for r in ACTIVITY), ""
        if args[:1] == ("logs",) and "--parsed" in args:
            return 0, "\n".join(json.dumps(r) for r in FULL), ""
        if args[:1] == ("list",):
            return 0, json.dumps([{"name": "run-1", "status": "running"}]), ""
        return 1, "", "not answered"
    monkeypatch.setattr(sai, "host_run", host_run)
    page = UC.ConnectionsPage(sai)
    page.show()
    try:
        page.open_remote("far", ["run-1"])
        assert wait(lambda: page.table.rowCount() == 1, 20), page.detail.toPlainText()
        assert not page.parsed.isHidden() and not page.show_response.isHidden()  # (before: hidden for a host)
        page.parsed.setChecked(True)
        page.show_response.setChecked(True)
        page.table.selectRow(0)
        assert wait(lambda: "far-question" in page.detail.toPlainText(), 20), page.detail.toPlainText()
        assert wait(lambda: "HTTP/1.1 200 OK" in page.response.all.toPlainText(), 20), page.response.all.toPlainText()
    finally:
        page.timer.stop()
        page.close()
        widgets.ThreadCall.wait_all(30)
        page.deleteLater()
