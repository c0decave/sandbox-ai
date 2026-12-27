"""The Response pane and the TLS proxy pane of the Connections page (sandbox-ai 0.2.77): beside the request, the server's
answer (status, headers, body: JSON indented, events assembled, media only by type and hash unless stored, search, copy,
save) shown by default and remembered; the proxy's debug record offered only while the default tls_debug is on; the
settings (body size, media, TLS debug) in Settings > Privacy. Offscreen."""
import base64
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, response_panes, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
JSON_BODY = {"size": 17, "truncated": False, "text": '{"id":1,"ok":true}'}


def answered(body=JSON_BODY, headers=(("Content-Type", "application/json"), ("X-Trace", "t-1")), **more):
    return {"time": "2026-12-11T10:00:00Z", "connection": 4, "event": "http", "method": "GET",
            "url": "https://example.org/v1/items", "status": 200,
            "request": {"headers": [["Host", "example.org"]], "body": None},
            "response": {"status_line": "HTTP/1.1 200 OK", "headers": [list(h) for h in headers], "body": body}, **more}


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    return tmp_path


def choose(page, qapp, record, parsed=True):
    """RECORD chosen on PAGE; PARSED: sandbox-ai's own representation (these tests are of it; the wire, the default
    since 0.2.84: test_wire_view_app.py)."""
    page.parsed.setChecked(parsed)
    page.records, page.base = [record], 0
    page.show_records()
    page.table.selectRow(0)
    qapp.processEvents()


def test_the_response_pane_is_there_by_default_and_the_proxy_pane_is_not(qapp, env):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    assert page.show_response.isChecked() and not page.response.isHidden()
    assert page.show_proxy.isHidden() and page.proxy.isHidden()  # (the default tls_debug is off)
    assert [page.panes.widget(i) is pane for i, pane in ((1, page.response), (2, page.proxy))] == [True, True]
    page.deleteLater()


def test_a_chosen_request_shows_its_answer_beside_it(qapp, env):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    choose(page, qapp, answered())
    assert page.response.status.text() == "HTTP/1.1 200 OK"
    assert "X-Trace: t-1" in page.response.headers.toPlainText()
    assert page.response.text.toPlainText() == '{\n  "id": 1,\n  "ok": true\n}'  # indented
    assert '"response"' not in page.detail.toPlainText() and '"url"' in page.detail.toPlainText()  # (the request's own)
    page.show_response.setChecked(False)  # hidden: the request pane holds the whole record again
    assert page.response.isHidden() and '"response"' in page.detail.toPlainText()
    page.show_response.setChecked(True)
    assert not page.response.isHidden() and '"response"' not in page.detail.toPlainText()
    page.deleteLater()


def test_a_request_without_an_answer_says_so_and_nothing_chosen_clears_the_pane(qapp, env):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    choose(page, qapp, {"time": "t", "event": "denied", "reason": "no", "url": "https://example.org/x"})
    assert "No answer" in page.response.status.text() and page.response.headers.toPlainText() == ""
    assert not page.response.save.isEnabled()
    page.table.clearSelection()
    page.details()
    assert "Choose a request" in page.response.status.text()
    page.deleteLater()


def test_the_body_is_searched_copied_and_saved(qapp, env, monkeypatch, tmp_path):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    text = "alpha beta\nbeta gamma\nbeta"
    choose(page, qapp, answered({"size": len(text), "truncated": False, "text": text}, [("Content-Type", "text/plain")]))
    pane = page.response
    pane.search.setText("beta")
    assert pane.found.text() == "3 found" and len(pane.text.extraSelections()) == 3
    assert pane.text.textCursor().selectedText() == "beta" and pane.tabs.currentIndex() == pane.body_tab
    first = pane.text.textCursor().position()
    pane.step(True)
    assert pane.text.textCursor().position() > first
    pane.step(False)
    assert pane.text.textCursor().position() == first
    pane.search.setText("nothing here")
    assert pane.found.text() == "none found"
    pane.copy.click()
    assert QtWidgets.QApplication.clipboard().text() == text
    target = tmp_path / "out.txt"
    monkeypatch.setattr(response_panes, "choose_save", lambda *args, **kw: str(target))
    pane.save.click()
    assert target.read_text() == text
    page.deleteLater()


def test_a_media_body_that_was_not_stored_shows_type_size_hash_and_why_and_cannot_be_saved(qapp, env):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    sha = "ab" * 32
    body = {"size": 5000, "media": {"kind": "image", "type": "image/png", "sha256": sha, "stored": False, "reason": "x"}}
    choose(page, qapp, answered(body, [("Content-Type", "image/png")]))
    text = page.response.text.toPlainText()
    assert "image (image/png), 5000 bytes" in text and sha in text and "Not stored" in text
    # what stores it is a click away: Privacy settings… beside it, and Save's click (audit r8 A8-14)
    assert "Settings >" not in text and not page.response.privacy.isHidden()
    from sandbox_ai_app import widgets
    assert widgets.fix_of(page.response.save) is not None and page.response.save.toolTip()
    page.deleteLater()


def test_a_binary_body_is_a_hex_dump_and_is_saved_as_the_bytes(qapp, env, monkeypatch, tmp_path):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    data = bytes(range(64))
    choose(page, qapp, answered({"size": 64, "truncated": False, "base64": base64.b64encode(data).decode()},
                                [("Content-Type", "application/zip")]))
    assert page.response.text.toPlainText().startswith("00000000  00 01 02 03")
    target = tmp_path / "body.bin"
    monkeypatch.setattr(response_panes, "choose_save", lambda *args, **kw: str(target))
    assert page.response.save.isEnabled()
    page.response.save.click()
    assert target.read_bytes() == data
    page.deleteLater()


def test_a_cut_decoded_or_encoded_body_says_so(qapp, env):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    choose(page, qapp, answered({"size": 99999, "truncated": True, "limit": 65536, "decoded_from": "gzip",
                                 "text": "x" * 100}, [("Content-Encoding", "gzip")]))
    notes = page.response.notes.text()
    assert "Cut at 64 KiB of 99999 bytes" in notes and "Decoded from gzip" in notes
    assert page.response.notes.isHidden()  # (an explanation: only with the setting explanations on, 2026-12-21)
    assert page.response.text.toPlainText().endswith("\n…")  # (the cut body's marker line instead)
    widgets.set_explanations_shown(True)
    assert not page.response.notes.isHidden()
    page.deleteLater()


def test_the_proxy_pane_is_offered_with_the_setting_and_shows_the_debug_record(qapp, env):
    from sandbox_ai_app.ui import ConnectionsPage
    sai = backend.SandboxAI()
    sai.save_sandbox_default("tls_debug", True)
    page = ConnectionsPage(sai)
    page.panes_changed()
    assert not page.show_proxy.isHidden() and not page.show_proxy.isChecked() and page.proxy.isHidden()  # (off until ticked)
    page.show_proxy.setChecked(True)
    debug = {"answered_by": "proxy", "answer": {"status": 403, "text": "HTTP/1.1 403 Forbidden%0D%0A%0D%0Ano\x0a"},
             "tls": {"upstream": {"sni": "example.org", "version": "TLSv1.3", "cipher": {"name": "AES", "bits": 256},
                                  "alpn": "http/1.1", "resumed": False, "verify": "ok: fine",
                                  "chain": [{"subject": "CN=example.org", "issuer": "CN=CA", "not_before": "a",
                                             "not_after": "b", "sha256": "cd"}]}},
             "decisions": [{"step": "rules", "detail": {"rule": "r-1"}}],
             "timings": {"dns_ms": None, "connect_ms": 2, "total_ms": 9}}
    record = answered(tls_proxy=debug)
    choose(page, qapp, record)
    text = page.proxy.text.toPlainText()
    assert "Answered by: the proxy (sandbox-ai)" in text and "status 403" in text and "HTTP/1.1 403 Forbidden" in text
    assert "TLSv1.3" in text and "CN=example.org" in text and "rules: rule r-1" in text and "connect: 2" in text
    assert '"tls_proxy"' not in page.detail.toPlainText()  # (it has its pane)
    sai.save_sandbox_default("tls_debug", None)
    page.panes_changed()
    assert page.show_proxy.isHidden() and page.proxy.isHidden()
    assert '"tls_proxy"' in page.detail.toPlainText()  # (no pane: the request pane holds it)
    page.deleteLater()


def test_a_record_without_a_debug_record_says_why_in_the_proxy_pane(qapp, env):
    from sandbox_ai_app.ui import ConnectionsPage
    sai = backend.SandboxAI()
    sai.save_sandbox_default("tls_debug", True)
    page = ConnectionsPage(sai)
    page.show_proxy.setChecked(True)
    page.panes_changed()
    choose(page, qapp, answered())
    assert "no debug record" in page.proxy.text.toPlainText()
    page.deleteLater()


def test_the_toggles_are_remembered(qapp, env, tmp_path):
    from sandbox_ai_app import state
    from sandbox_ai_app.ui import ConnectionsPage
    sai = backend.SandboxAI()
    page = ConnectionsPage(sai)
    kept = state.State(tmp_path / "state.json", delay=10 ** 6)
    kept.check("connections-response", page.show_response)
    kept.check("connections-proxy", page.show_proxy)
    page.show_response.setChecked(False)
    page.show_proxy.setChecked(True)
    kept.flush()
    again = ConnectionsPage(sai)
    later = state.State(tmp_path / "state.json")
    later.check("connections-response", again.show_response)
    later.check("connections-proxy", again.show_proxy)
    assert not again.show_response.isChecked() and again.show_proxy.isChecked()
    page.deleteLater()
    again.deleteLater()


def test_the_settings_are_in_privacy_and_saved(qapp, env):
    from sandbox_ai_app.settings import SettingsDialog
    sai = backend.SandboxAI()
    path = sai.sandbox_defaults_file()
    read = lambda: json.loads(path.read_text()) if path.exists() else {}  # noqa: E731
    dialog = SettingsDialog(sai)
    limit, media, debug = (dialog.fields[name] for name in ("response_body_limit", "response_media", "tls_debug"))
    assert limit.value() == 512 and not media.isChecked() and not debug.isChecked()  # the defaults
    limit.setValue(2048)
    limit.editingFinished.emit()
    media.setChecked(True)
    debug.setChecked(True)
    assert read()["response_body_limit"] == 2048 and read()["response_media"] is True and read()["tls_debug"] is True
    limit.setValue(512)
    limit.editingFinished.emit()
    media.setChecked(False)
    debug.setChecked(False)
    assert not {"response_body_limit", "response_media", "tls_debug"} & set(read())  # (unset: the defaults again)
    dialog.deleteLater()


def test_the_settings_are_checked_before_they_are_kept(env):
    sai = backend.SandboxAI()
    for key, bad in (("response_body_limit", 0), ("response_body_limit", 70000), ("response_body_limit", "big"),
                     ("response_body_limit", True), ("response_media", False), ("tls_debug", "yes")):
        with pytest.raises(ValueError):
            sai.save_sandbox_default(key, bad)
    sai.save_sandbox_default("response_body_limit", 1)
    sai.save_sandbox_default("response_body_limit", 65536)
    assert sai.tls_debug_here() is False
    sai.save_sandbox_default("tls_debug", True)
    assert sai.tls_debug_here() is True


def test_the_redaction_text_names_the_consequence(qapp, env):
    """The user, 2026-12-11: say clearly where the setting is that the logs then hold credentials in clear text."""
    from sandbox_ai_app.settings import SettingsDialog
    dialog = SettingsDialog(backend.SandboxAI())
    texts = " ".join(label.text() for label in dialog.findChildren(QtWidgets.QLabel))
    assert "credentials in clear text" in texts and "no sandbox can reach" in texts
    dialog.deleteLater()


def test_a_body_of_one_long_unbroken_line_does_not_freeze_the_pane(qapp, env):
    """Review 0.2.77: a text edit that wraps lays out an unbroken run of characters in time that grows with its square (a
    512 KiB minified JSON that the log cut, shown raw, took 15 s on the GUI thread once the Body tab was in view). A body
    with such a line is shown without wrapping (a horizontal scroll bar); one with line breaks wraps as before."""
    import time
    pane = response_panes.ResponsePane()
    pane.resize(500, 300)
    pane.show()
    pane.tabs.setCurrentIndex(1)
    qapp.processEvents()
    views = backend.SandboxAI().module("response_view")
    long = "{" + '"k":1,' * (48 << 10) + "}"  # (one line of ~300 KiB without a blank)
    started = time.monotonic()
    pane.show_record(answered({"size": len(long), "truncated": True, "limit": len(long), "text": long},
                              [("Content-Type", "application/json")]), views)
    qapp.processEvents()
    assert time.monotonic() - started < 3
    assert pane.text.lineWrapMode() == QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap
    pane.show_record(answered({"size": 9, "truncated": False, "text": "one\ntwo"}, [("Content-Type", "text/plain")]), views)
    assert pane.text.lineWrapMode() == QtWidgets.QPlainTextEdit.LineWrapMode.WidgetWidth
    pane.deleteLater()


def test_the_panes_ask_for_no_more_room_than_one_text_pane(qapp, env):
    """Review 0.2.77: the Response pane's tabs asked for 117 px more height than the one text pane did before, so that the
    page scrolled at the window's default size (1240x840). They take what the window has over, as before."""
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    assert page.response.sizeHint().height() > 192  # (the tabs themselves ask for more)
    assert page.panes.sizeHint().height() <= 192
    page.deleteLater()


def test_a_server_cannot_start_a_line_of_its_own_in_the_panes(qapp, env):
    """Review 0.2.77: only the ASCII controls were escaped; Qt breaks a line at a CR on its own and at U+2028 and U+2029, so a
    header value, the status line or a certificate's name could show a header (a verdict) the server never sent as one."""
    pane = response_panes.ResponsePane()
    views = backend.SandboxAI().module("response_view")
    record = answered({"size": 9, "truncated": False, "text": "a\r\nb\rc\u2028d\u202ee"},
                      [("X-A", "one\rSet-Cookie: s=1"), ("X-B", "two\u2028X-Evil: 1"), ("X-C", "\u202eevil")])
    record["response"]["status_line"] = "HTTP/1.1 200 OK\u2029X-Fake: 1"
    pane.show_record(record, views)
    assert pane.headers.document().blockCount() == 3 and "\\x0d" in pane.headers.toPlainText()
    assert "\\u2028" in pane.headers.toPlainText() and "\\u202e" in pane.headers.toPlainText()
    assert "\u2029" not in pane.status.text() and "\\u2029" in pane.status.text()
    assert pane.text.toPlainText() == "a\nb\\x0dc\\u2028d\\u202ee"  # (CR LF is a line break; the rest is escaped)
    proxy = response_panes.ProxyPane()
    debug = {"tls": {"upstream": {"sni": "x", "version": "TLSv1.3", "verify": "failed",
                                  "chain": [{"subject": "CN=a\nverification: ok", "issuer": "CA", "not_before": "a",
                                             "not_after": "b", "sha256": "cd"}]}}}
    proxy.show_record({"tls_proxy": debug}, views)
    assert "\nverification: ok" not in proxy.text.toPlainText() and "CN=a\\x0averification: ok" in proxy.text.toPlainText()
    pane.deleteLater()
    proxy.deleteLater()


def test_the_search_row_wraps_and_the_search_field_stays_usable_in_a_narrow_pane(qapp, env):
    """Review 0.2.77: six widgets in one row squeezed the search field to three characters at the window's usual size (the
    pane is about 400 px wide), and cut the German buttons at the least one. The row wraps; the field keeps 140 px."""
    pane = response_panes.ResponsePane()
    pane.resize(420, 400)
    pane.show()
    pane.tabs.setCurrentIndex(pane.body_tab)
    pane.search.setText("items")
    qapp.processEvents()
    assert pane.search.width() >= 140
    from PySide6.QtCore import QPoint
    assert pane.save.mapTo(pane, QPoint(0, 0)).y() > pane.search.mapTo(pane, QPoint(0, 0)).y()  # (a second line)
    assert pane.minimumSizeHint().width() < 330
    pane.deleteLater()


def test_a_request_body_of_one_long_line_is_not_wrapped_either(qapp, env):
    from sandbox_ai_app.ui import ConnectionsPage
    page = ConnectionsPage(backend.SandboxAI())
    record = answered()
    record["request"]["body"] = {"size": 300000, "text": "A" * 300000}
    choose(page, qapp, record)
    assert page.detail.lineWrapMode() == QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap
    choose(page, qapp, answered())
    assert page.detail.lineWrapMode() == QtWidgets.QPlainTextEdit.LineWrapMode.WidgetWidth
    page.deleteLater()


def test_a_body_larger_than_the_pane_shows_is_cut_with_a_note_and_saved_whole(qapp, env, monkeypatch):
    """Review E, 0.2.77: with response_body_limit at its 64 MiB most, setting the whole text froze the GUI thread. The
    pane shows at most SHOWN_MOST characters and a marker line "…" (the note says so with the setting explanations
    on); Save body as… keeps the whole body."""
    monkeypatch.setattr(response_panes, "SHOWN_MOST", 1000)
    pane = response_panes.ResponsePane()
    views = backend.SandboxAI().module("response_view")
    big = "line\n" * 2000
    pane.show_record(answered({"size": len(big), "truncated": False, "text": big}, [("Content-Type", "text/plain")]),
                     views)
    assert len(pane.text.toPlainText()) == 1000 + len("\n…")  # (the first SHOWN_MOST, then the marker line)
    assert pane.notes.isHidden() and "Shown: the first" in pane.notes.text()  # (with the setting explanations only)
    widgets.set_explanations_shown(True)
    assert not pane.notes.isHidden() and "Save body as" in pane.notes.text() and pane.save.isEnabled()
    pane.deleteLater()


def test_the_tls_pane_says_what_the_interception_hides_and_the_revocation_status():
    from sandbox_ai_app.response_panes import tls_lines
    text = "\n".join(tls_lines({"answered_by": "server", "tls": {"upstream": {
        "sni": "old.example", "version": "TLSv1.2", "cipher": {"name": "AES128-SHA", "bits": 128}, "verify": "ok: fine",
        "signature": "sha1WithRSAEncryption", "key": "RSA 1024 bit", "weak": ["SHA-1 signature", "RSA 1024-bit key"],
        "revocation": {"status": "revoked", "reason": "keyCompromise"}}}}))
    assert "signature: sha1WithRSAEncryption, key: RSA 1024 bit" in text
    assert "weak: SHA-1 signature, RSA 1024-bit key (the proxy hides this from the program)" in text
    assert "revocation: revoked keyCompromise" in text
    quiet = "\n".join(tls_lines({"answered_by": "server", "tls": {"upstream": {"sni": "x", "verify": "ok", "version": "TLSv1.3"}}}))
    assert "weak:" not in quiet and "revocation:" not in quiet
