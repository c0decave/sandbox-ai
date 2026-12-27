"""The Connections page without explanatory notes (the user, 2026-12-21: "wieso schreibst du immer solche Erklaertexte
dazu??? ... weg damit - an allen Stellen"): what is not shown byte for byte, a body cut, decoded, rebuilt ... follows the
setting explanations (off by default, switched live); a cut body ends in one marker line "…"; what happened on a flow
(an ICMP error, why it ended) and what could not be read stay shown. And Format JSON ("pretty parsing fuer json als
option mit haekchen"): off by default and remembered; on, every JSON body of the page is indented - request and answer,
All and Body, wire and Parsed, JSON Lines and server-sent events -, the search marks in what is shown, Save body as…
writes the original bytes. Offscreen."""
import base64
import os
from types import SimpleNamespace

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, response_panes, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

REQUEST_JSON = '{"b":1,"a":[1,2.50],"t":"ä\u202e","e":{},"b":3}'
REQUEST_SHOWN = ('{\n  "b": 1,\n  "a": [\n    1,\n    2.50\n  ],\n  "t": "ä\\u202e",\n  "e": {},\n  "b": 3\n}')


def framed(text):
    """FRAMING of TEXT sent as one chunk (wire_view: [[offset, piece]])."""
    size = len(text.encode("utf-8"))
    return size, [[0, f"{size:x}\r\n"], [size, "\r\n0\r\n\r\n"]]


def record(request=REQUEST_JSON, answer='{"ok":1,"list":[true,null]}', answer_type="application/json",
           chunked_answer=False, **more):
    size, framing = framed(request)
    answer_size, answer_framing = framed(answer)
    response_wire = {"head": f"HTTP/1.1 200 OK\r\nContent-Type: {answer_type}", "kept": answer_size}
    if chunked_answer:
        response_wire = {"head": f"HTTP/1.1 200 OK\r\nContent-Type: {answer_type}\r\nTransfer-Encoding: chunked",
                         "kept": answer_size, "framing": answer_framing}
    return {"time": "2026-12-21T10:00:00Z", "connection": 4, "event": "http", "method": "POST",
            "url": "https://api.example/v1/up", "status": 200, "rule": "(allow)",
            "request": {"headers": [["host", "api.example"], ["content-type", "application/json"]],
                        "body": {"size": size, "truncated": False, "text": request},
                        "wire": {"head": "POST /v1/up HTTP/1.1\r\nhost: api.example\r\ncontent-type: application/json"
                                         "\r\nTransfer-Encoding: chunked", "kept": size, "framing": framing}},
            "response": {"status_line": "HTTP/1.1 200 OK", "headers": [["Content-Type", answer_type]],
                         "body": {"size": answer_size, "truncated": False, "text": answer},
                         "wire": response_wire}, **more}


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    return tmp_path


def choose(page, qapp, chosen):
    page.records, page.base = [chosen], 0
    page.show_records()
    page.table.selectRow(0)
    qapp.processEvents()


def page_of():
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    page.listing += 1  # (the listing of this machine's log folders still on its way is dropped: the records stay)
    return page


# -- the notes follow the setting explanations --

def test_the_request_notes_are_hidden_by_default_and_follow_the_setting_live(qapp, env):
    page = page_of()
    old = record()
    del old["request"]["wire"], old["response"]["wire"]
    choose(page, qapp, old)
    assert "Rebuilt from the parsed record" in page.request_notes.text()
    assert page.request_notes.isHidden(), "an explanation: not shown with the setting off"
    widgets.set_explanations_shown(True)
    assert not page.request_notes.isHidden()
    widgets.set_explanations_shown(False)
    assert page.request_notes.isHidden()
    page.deleteLater()


def test_the_response_notes_are_hidden_by_default_and_follow_the_setting_live(qapp, env):
    page = page_of()
    page.parsed.setChecked(True)
    cut = record(answer="x" * 100)
    cut["response"]["body"] = {"size": 99999, "truncated": True, "limit": 65536, "decoded_from": "gzip",
                               "text": "x" * 100}
    cut["response"]["headers"] = [["Content-Encoding", "gzip"]]
    choose(page, qapp, cut)
    notes = page.response.notes
    assert "Cut at 64 KiB of 99999 bytes" in notes.text() and notes.isHidden()
    assert page.response.text.toPlainText() == "x" * 100 + "\n…", "a cut body ends in one marker line"
    assert page.response.all.toPlainText().endswith("x" * 100 + "\n…")
    widgets.set_explanations_shown(True)
    assert not notes.isHidden()
    page.parsed.setChecked(False)  # (the wire: the same notes, the same marker)
    qapp.processEvents()
    assert "Cut at 64 KiB" in notes.text() and not notes.isHidden()
    assert page.response.text.toPlainText().endswith("x" * 100 + "\n…")
    widgets.set_explanations_shown(False)
    assert notes.isHidden()
    page.deleteLater()


def test_a_body_larger_than_the_pane_ends_in_the_marker_and_says_it_only_with_explanations(qapp, env, monkeypatch):
    monkeypatch.setattr(response_panes, "SHOWN_MOST", 1000)
    pane = response_panes.ResponsePane()
    views = backend.SandboxAI().module("response_view")
    big = "line\n" * 2000
    pane.show_record({**record(), "response": {"status_line": "HTTP/1.1 200 OK", "headers": [["Content-Type", "text/plain"]],
                                               "body": {"size": len(big), "truncated": False, "text": big}}}, views)
    assert pane.text.toPlainText() == big[:1000] + "\n…"
    assert pane.notes.isHidden() and "Shown: the first" in pane.notes.text()
    pane.deleteLater()


def test_a_cut_request_body_ends_in_the_marker(qapp, env):
    page = page_of()
    cut = record()
    cut["request"]["body"].update(truncated=True, limit=8, size=500)
    choose(page, qapp, cut)
    assert page.detail.toPlainText().endswith("\n…")
    page.request_part.setCurrentIndex(1)  # (Headers: no body, no marker)
    assert not page.detail.toPlainText().endswith("…")
    page.deleteLater()


def test_what_happened_on_a_udp_flow_stays_shown_its_explanations_do_not(qapp, env):
    snmp = bytes.fromhex("302902010104067075626c6963a01c02040b1d6e8b020100020100300e300c06082b060102010101000500")
    flow = {"time": "2026-12-21T10:00:00Z", "connection": 9, "event": "udp", "transport": "udp",
            "source": "10.0.2.100:40000", "destination": "192.0.2.10:161", "protocol": "snmp", "protocol_by": "port",
            "part": 1, "datagrams_out": 1, "datagrams_in": 0, "bytes_out": len(snmp), "bytes_in": 0, "ms": 1,
            "chunks": [{"dir": "out", "ms": 0, "size": len(snmp), "base64": base64.b64encode(snmp).decode()}],
            "errors": [{"ms": 3, "error": "port unreachable"}], "ended": "idle"}
    page = page_of()
    choose(page, qapp, flow)
    assert "port unreachable" in page.request_facts.text() and not page.request_facts.isHidden()
    assert "idle" in page.request_facts.text()
    assert "(an ICMP error" not in page.request_facts.text(), "the fact, not its explanation"
    assert "told by the port alone" in page.request_notes.text() and page.request_notes.isHidden()
    widgets.set_explanations_shown(True)
    assert not page.request_notes.isHidden()
    page.deleteLater()


def test_another_hosts_note_on_the_connections_page_is_an_explanation(qapp, env):
    page = page_of()
    assert isinstance(page.remote_note, widgets.Explanation)
    page.deleteLater()


def test_the_tls_pane_says_no_more_why_a_lookup_is_not_measured():
    text = "\n".join(response_panes.tls_lines({"answered_by": "server", "timings": {"dns_ms": None, "total_ms": 5}}))
    assert "name lookup: -" in text and "resolver" not in text


# -- Format JSON --

def test_format_json_is_off_by_default_and_remembered(qapp, env, tmp_path):
    from sandbox_ai_app import state
    from sandbox_ai_app.ui_window_chrome import WindowChromeMixin
    page = page_of()
    assert page.format_json.text() == "Format JSON" and not page.format_json.isChecked()
    kept = state.State(tmp_path / "state.json", delay=10 ** 6)
    WindowChromeMixin.register_page_state(SimpleNamespace(state=kept, connections=page), "connections")
    page.format_json.setChecked(True)
    kept.flush()
    again = page_of()
    later = state.State(tmp_path / "state.json")
    WindowChromeMixin.register_page_state(SimpleNamespace(state=later, connections=again), "connections")
    assert again.format_json.isChecked()
    page.deleteLater()
    again.deleteLater()


def test_off_the_request_and_the_answer_are_as_they_went_over_the_wire(qapp, env):
    page = page_of()
    choose(page, qapp, record())
    assert page.detail.toPlainText().endswith(REQUEST_JSON.replace("\u202e", "\\u202e") + "\n0\n\n")
    assert page.response.text.toPlainText() == '{"ok":1,"list":[true,null]}'
    page.deleteLater()


def test_on_the_request_and_the_answer_are_indented_in_all_and_body(qapp, env):
    page = page_of()
    choose(page, qapp, record())
    page.format_json.setChecked(True)
    qapp.processEvents()
    head = "POST /v1/up HTTP/1.1\nhost: api.example\ncontent-type: application/json\nTransfer-Encoding: chunked"
    assert page.detail.toPlainText() == head + "\n\n" + REQUEST_SHOWN, "the payload indented: numbers, order, " \
        "a key twice, non-ASCII as they are; a bidi control escaped"
    page.request_part.setCurrentIndex(2)
    assert page.detail.toPlainText() == REQUEST_SHOWN
    page.request_part.setCurrentIndex(1)
    assert page.detail.toPlainText() == head
    answer = '{\n  "ok": 1,\n  "list": [\n    true,\n    null\n  ]\n}'
    assert page.response.text.toPlainText() == answer
    assert page.response.all.toPlainText() == "HTTP/1.1 200 OK\nContent-Type: application/json\n\n" + answer
    page.format_json.setChecked(False)
    qapp.processEvents()
    assert page.response.text.toPlainText() == '{"ok":1,"list":[true,null]}'
    page.deleteLater()


def test_on_with_parsed_the_record_holds_the_body_indented(qapp, env):
    page = page_of()
    page.parsed.setChecked(True)
    choose(page, qapp, record(answer='{"a":1}\n{"b":[2]}\n', answer_type="application/x-ndjson"))
    assert '"text": "{\\"b\\":1' in page.detail.toPlainText()
    assert page.response.text.toPlainText() == '{"a":1}\n{"b":[2]}\n'
    page.format_json.setChecked(True)
    qapp.processEvents()
    shown = page.detail.toPlainText()
    assert '"text": {\n        "b": 1,\n        "a": [\n' in shown, shown
    assert page.response.text.toPlainText() == '{\n  "a": 1\n}\n{\n  "b": [\n    2\n  ]\n}\n'
    assert page.response.all.toPlainText().endswith('{\n  "a": 1\n}\n{\n  "b": [\n    2\n  ]\n}\n')
    page.deleteLater()


def test_json_lines_and_server_sent_events_each_value_indented(qapp, env):
    page = page_of()
    page.format_json.setChecked(True)
    choose(page, qapp, record(answer='{"a":1}\n{"b":2}\n', answer_type="application/jsonl"))
    assert page.response.text.toPlainText() == '{\n  "a": 1\n}\n{\n  "b": 2\n}\n'
    events = 'event: delta\ndata: {"x":[1]}\n\ndata: [DONE]\n\n'
    choose(page, qapp, record(answer=events, answer_type="text/event-stream", chunked_answer=True))
    assert page.response.text.toPlainText() == \
        'event: delta\ndata: {\n  "x": [\n    1\n  ]\n}\n\ndata: [DONE]\n\n', "the chunk framing left out"
    page.deleteLater()


def test_text_that_is_no_json_and_a_cut_json_stay_as_they_are(qapp, env):
    page = page_of()
    page.format_json.setChecked(True)
    choose(page, qapp, record(answer="hello {world}", answer_type="text/plain"))
    assert page.response.text.toPlainText() == "hello {world}"
    cut = record(answer='{"a":[1,2')
    cut["response"]["body"].update(truncated=True, limit=9, size=900)
    choose(page, qapp, cut)
    assert page.response.text.toPlainText() == '{"a":[1,2\n…'
    page.deleteLater()


def test_the_search_marks_in_the_formatted_text_and_save_writes_the_original(qapp, env, tmp_path, monkeypatch):
    page = page_of()
    page.format_json.setChecked(True)
    choose(page, qapp, record())
    page.response.search.setText('"ok": 1')
    assert page.response.found.text() == "1 found"
    page.search.setText('"b": 1')
    page.apply_search()
    assert page.search_found and page.search_found[0][0] is page.detail
    target = tmp_path / "body.json"
    monkeypatch.setattr(response_panes, "choose_save", lambda *args, **kw: str(target))
    page.response.save.click()
    assert target.read_bytes() == b'{"ok":1,"list":[true,null]}'
    from PySide6.QtGui import QGuiApplication
    page.response.copy.click()
    assert QGuiApplication.clipboard().text() == page.response.text.toPlainText()
    page.deleteLater()


def test_formatting_is_bounded():
    big = "[" + ",".join(["1"] * (response_panes.FORMAT_MOST // 2 + 10)) + "]"
    assert response_panes.formatted_json(big) is None, "larger than FORMAT_MOST: shown as it is"
    assert response_panes.formatted_json('{"a":1}') == '{\n  "a": 1\n}'
    assert response_panes.formatted_json("not json") is None
