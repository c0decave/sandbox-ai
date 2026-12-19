"""The Connections page shows a connection that was no HTTP (a database, mail, raw TCP: sandbox-ai 0.2.84 captures its
bytes) as it went over the wire: the conversation, both directions turn after turn, read from the run's capture file
beside the log; Parsed: the light reading of its protocol; Copy as Python script and hex dump (curl and Ruby are for
HTTP); a protocol filter; the search reads the captured bytes. Offscreen."""
import json
import os
import struct
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

TURNS = [(b">", 0, b"*3\r\n$3\r\nSET\r\n$1\r\nk\r\n$6\r\nsecret\r\n"), (b"<", 3, b"+OK\r\n")]


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    return tmp_path


def logged(folder, turns=TURNS):
    """A run's connection log with one captured redis connection and its capture file (the block as the proxy writes
    it); the log's path and the record."""
    folder.mkdir(parents=True, exist_ok=True)
    block = b"SAICAP1\n" + struct.pack(">II", 5, len(turns)) + b"".join(
        struct.pack(">cII", way, ms, len(data)) + data for way, ms, data in turns)
    (folder / "capture-20261219-101010-run1.bin").write_bytes(block)
    record = {"time": "2026-12-19T10:10:11Z", "connection": 5, "event": "tcp", "protocol": "redis",
              "destination": "127.0.0.1:6379", "bytes_out": 32, "bytes_in": 5,
              "capture": {"file": "capture-20261219-101010-run1.bin", "offset": 0, "length": len(block), "turns": 2,
                          "out": 32, "in": 5, "limit": 262144}}
    path = folder / "connections-20261219-101010-run1.jsonl"
    path.write_text(json.dumps(record) + "\n")
    return path, record


def wait_for(qapp, condition, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def shown_page(qapp, env, turns=TURNS):
    from sandbox_ai_app.ui import ConnectionsPage
    path, record = logged(env / "logs", turns)
    page = ConnectionsPage(backend.SandboxAI())
    page.load = lambda force=False: None  # (the records are the test's: no listing or read of the folder replaces them)
    page.source_changed = lambda: None
    page.files_listed = lambda *args, **kwargs: None
    page.file.blockSignals(True)
    page.file.addItem(path.name, str(path))
    page.file.setCurrentIndex(page.file.count() - 1)
    page.file.blockSignals(False)
    page.records, page.base = [record], 0
    page.show_records()
    page.table.selectRow(0)
    qapp.processEvents()
    return page


def test_the_conversation_is_shown_as_it_went_and_parsed_on_toggle(qapp, env):
    page = shown_page(qapp, env)
    assert wait_for(qapp, lambda: "+OK" in page.detail.toPlainText())
    text = page.detail.toPlainText()
    assert text.startswith(">>> client -> server, 32 bytes, +0.000 s\n*3\n$3\nSET")
    assert "<<< server -> client, 5 bytes, +0.003 s\n+OK" in text
    assert page.shown[0][0][2] == "redis"  # (the Method column says what it spoke)
    page.parsed.setChecked(True)
    assert wait_for(qapp, lambda: page.detail.toPlainText().startswith("C: SET k secret\nS: +OK"))
    assert '"protocol": "redis"' in page.detail.toPlainText() and "_capture" not in page.detail.toPlainText()
    page.deleteLater()


def test_copy_as_python_and_hex_only(qapp, env, monkeypatch):
    from sandbox_ai_app import copying
    copied = []
    monkeypatch.setattr(copying, "copy_text", copied.append)
    page = shown_page(qapp, env)
    assert wait_for(qapp, lambda: page.copy_as.isEnabled())
    entries = {text: on for text, on, _, _ in page.copy_entries()}
    assert entries == {"Copy as curl command": False, "Copy as Python script": True, "Copy as Ruby script": False,
                       "Copy as hex dump": True}
    page.copy_export("python")
    page.copy_export("hex")
    assert "socket.create_connection" in copied[0] and "(\"receive\", 5)" in copied[0]
    assert "2a 33 0d 0a" in copied[1]
    page.deleteLater()


def test_the_protocol_filter_and_the_search_in_the_captured_bytes(qapp, env):
    page = shown_page(qapp, env)
    page.f_protocol.setText("postgres")
    page.show_records()
    assert len(page.shown) == 0
    page.f_protocol.setText("redis, postgres")
    page.show_records()
    assert len(page.shown) == 1
    page.search_only.setChecked(True)
    page.search.setText("secret")
    page.apply_search()
    assert wait_for(qapp, lambda: page.search_job is None and len(page.shown) == 1)
    page.search.setText("nothere")
    page.apply_search()
    assert wait_for(qapp, lambda: page.search_job is None and len(page.shown) == 0)
    page.deleteLater()


def test_the_notes_of_a_capture_in_the_apps_words(qapp, env):
    from sandbox_ai_app.response_panes import note_text
    assert note_text({"kind": "capture-cut", "way": "out", "why": "limit", "limit": 262144}) == \
        "The client's bytes are cut (at 256 KiB: the setting tcp_capture_limit)."
    assert note_text({"kind": "capture-cut", "way": "in", "why": "memory"}) == \
        "The server's bytes are cut (the proxy held too much at once)."
    assert note_text({"kind": "capture-masked", "count": 2}).startswith("2 credential(s)")
    assert note_text({"kind": "capture-port", "protocol": "postgres"}) == "postgres: told by the port alone."
    assert note_text({"kind": "capture-unknown", "text": "as it is"}) == "as it is"


def test_terminal_and_bidi_controls_of_the_captured_bytes_are_shown_escaped(qapp, env):
    """What a server sent (ESC ]52, cursor up + erase line, a lone CR, the C1 CSI, a bidi override) is plain text,
    its controls escaped - in the conversation and with Parsed on (review 2026-12-19)."""
    hostile = b"+OK\r\n\x1b]52;c;cHduZWQ=\x07\x1b[1A\x1b[2K\rhidden\xc2\x9b2J \xe2\x80\xae evil\r\n"
    page = shown_page(qapp, env, [TURNS[0], (b"<", 3, hostile)])
    assert wait_for(qapp, lambda: "hidden" in page.detail.toPlainText())
    for parsed in (False, True):
        page.parsed.setChecked(parsed)
        assert wait_for(qapp, lambda: "hidden" in page.detail.toPlainText())
        text = page.detail.toPlainText()
        assert not [c for c in ("\x1b", "\x07", "\r", "\x9b", "\u202e") if c in text], repr(text)
        assert "\\x1b]52;c;" in text and "\\u202e" in text
    from PySide6.QtCore import Qt
    assert page.request_notes.textFormat() == Qt.TextFormat.PlainText
