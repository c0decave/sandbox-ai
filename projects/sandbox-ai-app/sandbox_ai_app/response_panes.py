"""The panes beside a request on the Connections page: the server's answer (Response, shown by default) and the TLS proxy's
debug record (TLS proxy, offered only while the default tls_debug is on).

What they show is sandbox-ai's own view of a record (response_view.py: JSON indented, server-sent events assembled, a hex
dump of binary bytes, media only by type, size and SHA-256 unless the default response_media stored it); the words around
it are this module's, so that they are translated. Everything in an answer is the server's: control characters are
shown escaped, never interpreted."""
from __future__ import annotations

import json
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QTabWidget, QTextEdit, QVBoxLayout,
    QWidget,
)

from .files import printable, printable_text
from .i18n import tr
from .state import choose_save
from .widgets import MONO, arrow_tabs, explanation, flow, plain_label, set_enabled, together, warn

MATCHES_MOST = 2000  # matches of a search marked in a body at once
SAVE_TYPES = {"json": "json", "events": "txt", "text": "txt", "binary": "bin"}  # the file name's end by the body's kind


def shown(text):
    """TEXT of an answer, on one line, for the screen: whatever is not printable is shown escaped - control characters, a
    CR on its own, U+2028 and U+2029 (each would start a line of the server's choosing in a list of headers or of a
    certificate), bidi controls - and a line break too."""
    return printable(text)


def shown_text(text):
    """TEXT of several lines (a body): as shown(), its line breaks and tabs kept (CR LF is one line break)."""
    return printable_text(str(text).replace("\r\n", "\n"))


SHOWN_MOST = 4 << 20  # characters of a body the pane shows (a 64 MiB response_body_limit froze the window): Save has all
LONG_LINE = 20000  # characters of a line from which a text edit does not wrap it (see wrapped)


def wrapped(edit, text):
    """Sets EDIT's (a QPlainTextEdit) line wrapping for TEXT: a wrapping edit lays out a run of characters without a
    place to break in time that grows with its square (a minified JSON of 512 KiB: 15 s on the GUI thread), so text
    with a line of LONG_LINE characters or more is shown without wrapping (a horizontal scroll bar)."""
    long = len(text) >= LONG_LINE and any(len(line) >= LONG_LINE for line in text.split("\n"))
    edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap if long else QPlainTextEdit.LineWrapMode.WidgetWidth)


# The notes of a record (response_view.notes_of, wire_view, capture_view, datagram_view) that say what happened - an
# ICMP error on a flow, why it ended, what could not be kept or read, where its bytes are: shown always (plain_label).
# Every other note says how sandbox-ai shows what it shows (cut, decoded, rebuilt, masked, framing, HTTP/3 ...): an
# explanation, shown only with the setting explanations on (the user, 2026-12-21: "weg damit - an allen Stellen").
FACT_NOTES = ("udp-icmp", "udp-ended", "capture-lost", "capture-unreadable", "capture-elsewhere")
CUT_NOTES = ("truncated", "capture-cut", "udp-cut")  # a body cut: the text shown ends in one line CUT_MARK
CUT_MARK = "…"


def split_notes(notes):
    """([fact line], [explanation line]) of NOTES (dictionaries with a "kind") in the app's words."""
    facts, explained = [], []
    for note in notes or []:
        if isinstance(note, dict):
            (facts if note.get("kind") in FACT_NOTES else explained).append(note_text(note))
    return facts, explained


def cut_of(notes):
    """NOTES say the body is cut (a log's limit, a capture's)."""
    return any(isinstance(note, dict) and note.get("kind") in CUT_NOTES for note in notes or [])


def show_notes(explained_label, facts_label, notes, more=()):
    """NOTES (and MORE explanation lines) in their labels: the facts in FACTS_LABEL (None: an answer's notes, which hold
    none), the rest in EXPLAINED_LABEL (an Explanation: hidden while the setting is off)."""
    facts, explained = split_notes(notes)
    explained += list(more)
    if facts_label is not None:
        facts_label.setText("\n".join(facts))
        facts_label.setVisible(bool(facts))
    else:
        explained = facts + explained
    explained_label.setText("\n".join(explained))
    explained_label.setVisible(bool(explained))


# -- Format JSON (the Connections page's box): a body that is JSON, JSON Lines or server-sent events with JSON data,
# indented. Only the white space changes: every token stays as it came - numbers as written, keys in their order (a key
# twice too), strings with their escapes - so it is no json.loads/dumps round trip, which would change 2.50 and drop a
# key given twice. A text that is not JSON (or a cut one) is none of them: shown as it is.

FORMAT_MOST = 4 << 20  # characters of a body Format JSON indents (as response_view.PRETTY_LIMIT): a larger one stays
JSON_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[{}\[\],:]|[^\s{}\[\],:"]+')
SSE_START = re.compile(r"\s*(?:(?:event|data|id|retry):|:)[^\n]*\n")
_formatted = [None, None]  # (text, kind) and its result: the last one (the request pane renders again per tab)


def is_json(text):
    try:
        json.loads(text, object_pairs_hook=lambda pairs: None)
    except (ValueError, RecursionError):
        return False
    return True


def indented(text, step="  "):
    """TEXT (valid JSON) with its tokens one per line where JSON.dumps(indent=2) puts them."""
    out, depth, opened = [], 0, False
    for found in JSON_TOKEN.finditer(text):
        token = found.group()
        first = token[0]
        if first in "}]":
            depth -= 1
            out.append(token if opened else "\n" + step * depth + token)
            opened = False
            continue
        if opened:
            out.append("\n" + step * depth)
            opened = False
        if first in "{[":
            out.append(token)
            depth += 1
            opened = True
        elif first == ",":
            out.append(",\n" + step * depth)
        elif first == ":":
            out.append(": ")
        else:
            out.append(token)
    return "".join(out)


def json_value(text):
    """TEXT indented when it is one JSON object or array (white space around it), else None."""
    stripped = text.strip()
    if stripped[:1] not in ("{", "[") or not is_json(stripped):
        return None
    return indented(stripped)


def json_lines(text):
    """TEXT of JSON Lines (one value per line, at least one object or array) with each value indented, else None."""
    lines = text.replace("\r\n", "\n").split("\n")
    values = [line for line in lines if line.strip()]
    if not values or not any(line.lstrip()[:1] in ("{", "[") for line in values) or \
            not all(is_json(line) for line in values):
        return None
    return "\n".join(indented(line.strip()) if line.strip() else line for line in lines)


def event_data(text):
    """TEXT of server-sent events with each data: line that is a JSON object or array indented, else None (no such
    line)."""
    lines, changed = text.replace("\r\n", "\n").split("\n"), False
    for index, line in enumerate(lines):
        if line.startswith("data:"):
            value = line[5:][1:] if line[5:6] == " " else line[5:]
            shaped = json_value(value)
            if shaped is not None:
                lines[index], changed = "data: " + shaped, True
    return "\n".join(lines) if changed else None


def formatted_json(text, content_type=""):
    """TEXT (a body) indented when it is JSON, JSON Lines or server-sent events with JSON data - by its CONTENT_TYPE
    (a media type, lower case) first, else by what it holds -; None when it is none of them or longer than
    FORMAT_MOST."""
    if not isinstance(text, str) or not text.strip() or len(text) > FORMAT_MOST:
        return None
    key = (text, content_type)
    if _formatted[0] is not None and _formatted[0][1] == content_type and _formatted[0][0] == text:
        return _formatted[1]
    kind = str(content_type or "").split(";")[0].strip().lower()
    if kind == "text/event-stream":
        ways = (event_data, json_value, json_lines)
    elif kind.endswith(("ndjson", "jsonl", "json-seq")) or kind == "application/jsonlines":
        ways = (json_lines, json_value, event_data)
    elif SSE_START.match(text):
        ways = (event_data, json_value, json_lines)
    else:
        ways = (json_value, json_lines, event_data)
    result = next((shaped for shaped in (way(text) for way in ways) if shaped is not None), None)
    _formatted[0], _formatted[1] = key, result
    return result


def head_type(head):
    """The media type the last head of HEAD (a wire head's text, its lines) names in its Content-Type, or ""."""
    last = str(head or "").replace("\r\n", "\n").rsplit("\n\n", 1)[-1]
    for line in reversed(last.split("\n")[1:]):
        name, sep, value = line.partition(":")
        if sep and name.strip().lower() == "content-type":
            return value.split(";")[0].strip().lower()
    return ""


def payload_text(record, side, views):
    """The body of SIDE ("request", "response") of RECORD as the log keeps it, as text (no chunk framing; decoded where
    the log keeps it decoded) - None when it is no UTF-8 text or not stored."""
    part = record.get(side) if isinstance(record, dict) and isinstance(record.get(side), dict) else {}
    body = part.get("body")
    if isinstance(body, dict) and isinstance(body.get("text"), str):
        return body["text"]
    data = views.body_bytes(body) if views is not None and isinstance(body, dict) else None
    if not data or b"\x00" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def note_text(note):
    """A note of response_view.notes_of in the app's words."""
    kind = note.get("kind")
    if kind == "truncated":
        limit = note.get("limit")
        if note.get("memory"):
            return tr("Cut: the proxy held too many answers at once ({size} bytes in all).", size=note.get("size"))
        if isinstance(limit, int):
            return tr("Cut at {limit} KiB of {size} bytes (Settings > Privacy: the size of an answer's body).",
                      limit=limit >> 10, size=note.get("size"))
        return tr("Cut ({size} bytes in all).", size=note.get("size"))
    if kind == "decoded":
        return tr("Decoded from {encoding}; {size} bytes came over the wire.", encoding=shown(note.get("encoding")),
                  size=note.get("size"))
    if kind == "encoded":
        return tr("{encoding}: not decoded here, shown as received.", encoding=shown(note.get("encoding")))
    if kind == "lossy":
        return tr("Text with a few bytes that are no UTF-8.")
    if kind == "reference":
        return tr("The same body as connection {connection}, logged once in this part of the log.",
                  connection=note.get("connection"))
    # (the wire view's: wire_view.py)
    if kind == "rebuilt":
        return tr("Rebuilt from the parsed record, not byte for byte: header order and spelling as parsed, HTTP/1.1 "
                  "assumed (a record of a sandbox-ai before 0.2.84).")
    if kind == "not-sent":
        return tr("Not sent to the target: the proxy refused it. Shown as the agent sent it, rebuilt from the parsed "
                  "record.")
    if kind == "masked":
        return tr("The credentials the proxy put in are stars of the same length: {headers}.",
                  headers=shown(", ".join(str(name) for name in note.get("headers") or [])))
    if kind == "rewritten":
        return tr("The body is as the proxy passed it on to the agent (the model relay rewrote or replaced the server's).")
    if kind == "framing":
        return tr("The chunk framing is not shown: the body as logged is not the bytes it framed.")
    if kind == "binary":
        return tr("Binary, {size} bytes: shown as a hex dump.", size=note.get("size"))
    if kind == "h3":
        where = {"connection": shown(str(note.get("quic_conn", "?"))), "stream": shown(str(note.get("stream", "?")))}
        text = tr("HTTP/3 (QUIC connection {connection}, stream {stream}): first the frames as the proxy's gateway "
                  "received them, then the HTTP/1.1 it sent on to the server.", **where) if note.get("sent_on") else \
            tr("HTTP/3 (QUIC connection {connection}, stream {stream}): the frames as the proxy's gateway received "
               "them.", **where)
        reset = note["reset"] if "reset" in note else None  # (no .get("reset"): that reads as the web user reset)
        return text + (" " + tr("The stream was reset ({code}).", code=f"0x{reset:x}") if isinstance(reset, int) else "")
    # (a connection that was no HTTP: capture_view.notes)
    if kind == "capture-cut":
        limit = note.get("limit")
        why = {"memory": tr("the proxy held too much at once"), "turns": tr("too many turns")}.get(note.get("why")) or \
            tr("at {limit} KiB: the setting tcp_capture_limit", limit=limit >> 10 if isinstance(limit, int) else "?")
        return tr("The client's bytes are cut ({why}).", why=why) if note.get("way") == "out" else \
            tr("The server's bytes are cut ({why}).", why=why)
    if kind == "capture-masked":
        return tr("{count} credential(s) sandbox-ai put in are stars of the same length.", count=note.get("count"))
    if kind == "capture-redacted":
        return tr("redact_activity masked something: not byte for byte.")
    if kind == "capture-port":
        return tr("{protocol}: told by the port alone.", protocol=shown(note.get("protocol")))
    if kind == "capture-lost":
        return tr("Not kept: {why}", why=shown(note.get("why")))
    if kind == "capture-unreadable":
        return tr("Not readable: {why}", why=shown(note.get("why")))
    # (a UDP flow of the UDP relay, --allow-udp: datagram_view.notes)
    if kind == "udp-cut":
        limit = note.get("limit")
        return tr("The capture keeps {limit} bytes each way per flow: {cut} datagram(s) kept in part, {more} more only "
                  "counted.", limit=limit if isinstance(limit, int) else "?", cut=note.get("cut") or 0,
                  more=note.get("not_kept") or 0)
    if kind == "udp-icmp":
        return tr("+{ms} ms: ICMP {error}", ms=note.get("ms", "?"), error=shown(note.get("error") or ""))
    if kind == "udp-port":
        return tr("{protocol}: told by the port alone.", protocol=shown(note.get("protocol")))
    if kind == "udp-ended":
        return tr("The flow ended: {why}.", why=shown(note.get("why")))
    return shown(note.get("text") or "")


def body_text(body):
    """What the Body tab shows for BODY (response_view.body_view): the document, or the words for what was not stored."""
    kind = body.get("kind")
    if kind == "none":
        return tr("No body.")
    if kind == "media":
        media = body.get("media") or {}
        return tr("{kind} ({type}), {size} bytes.\nSHA-256: {sha}\nNot stored: images, video and audio are kept in the "
                  "connection log only with Store images, video and audio on.",
                  kind=shown(media.get("kind")), type=shown(media.get("type") or "?"), size=body.get("size"),
                  sha=shown(media.get("sha256") or "?"))
    if kind == "binary" and body.get("text") is None:
        digest = body.get("binary") or {}
        return tr("Binary, {size} bytes; the log kept only the SHA-256 of what it held ({sha}) and its first bytes "
                  "(connection_bodies is text).", size=body.get("size"), sha=shown(digest.get("sha256") or "?"))
    if kind == "reference":
        return tr("The body is the same as an earlier record's, logged once; it is not in what was read.")
    return shown_text(body.get("text") or "")


def privacy_button(pane):
    """"Privacy settings…": the Settings dialog at its Privacy tab, for the host whose records PANE shows - what the
    pane's words name (a body not stored, no TLS debug record) is set there (audit r8 A8-14). Hidden until shown."""
    from . import go_to, unlock_offer
    made = QPushButton(tr("Privacy settings…"))
    made.setObjectName("privacy_settings")
    made.setToolTip(tr("Store images, video and audio, and the TLS proxy's debug record, are set there"))
    made.clicked.connect(lambda *_: go_to.open(pane, go_to.SETTINGS, tab=tr("Privacy"),
                                               host=unlock_offer.host_of(pane)))
    made.hide()
    return made


class ResponsePane(QWidget):
    """Headers and Body of the server's answer to the chosen request, a search in the body, Copy and Save body as…."""

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(tr("Response"))
        self.title.setObjectName("pane-title")
        self.title.setAccessibleName(tr("Response"))
        self.status = plain_label(role="secondary", selectable=True)
        layout.addWidget(self.title)
        layout.addWidget(self.status)
        self.tabs = QTabWidget()
        arrow_tabs(self.tabs)
        # All: the whole answer - its head and its body - as it came over the wire (the default; with Parsed on, the
        # parsed headers and the body readable).
        self.all = QPlainTextEdit()
        self.all.setReadOnly(True)
        self.all.setFont(MONO)
        self.all.setAccessibleName(tr("Whole response"))
        self.tabs.addTab(self.all, tr("message|All"))
        self.headers = QPlainTextEdit()
        self.headers.setReadOnly(True)
        self.headers.setFont(MONO)
        self.headers.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.headers.setAccessibleName(tr("Response headers"))
        self.tabs.addTab(self.headers, tr("Headers"))
        body = QWidget()
        inner = QVBoxLayout(body)
        inner.setContentsMargins(0, 0, 0, 0)
        self.notes = explanation(selectable=True)  # (how the body is shown: with the setting explanations on only)
        self.notes.hide()
        self.pretty = False  # Format JSON (the Connections page's box): a JSON body indented
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("search in the body"))
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(tr("Search in the body"))
        self.search.textChanged.connect(lambda _="": self.mark(True))
        self.search.returnPressed.connect(lambda: self.step(True))
        self.found = QLabel("")
        # (its width does not change with the count: the row would shift under the cursor at every key)
        self.found.setMinimumWidth(self.found.fontMetrics().horizontalAdvance(tr("{count} found", count="2000+")) + 4)
        self.previous = QPushButton(tr("Previous"))
        self.previous.clicked.connect(lambda _=False: self.step(False))
        self.next = QPushButton(tr("Next"))
        self.next.clicked.connect(lambda _=False: self.step(True))
        self.copy = QPushButton(tr("Copy"))
        self.copy.setToolTip(tr("Copy the body as it is shown"))
        self.copy.clicked.connect(lambda _=False: QApplication.clipboard().setText(self.text.toPlainText()))
        self.save = QPushButton(tr("Save body as…"))
        self.save.clicked.connect(lambda _=False: self.save_body())
        self.search.setMinimumWidth(140)
        # A row that wraps when the pane is narrow: the search field stays usable (a row of the six squeezed it to three
        # characters at the window's usual size, and the German buttons were cut at the least one).
        self.privacy = privacy_button(self)
        row = flow(self.search, self.found, together(self.previous, self.next), together(self.copy, self.save),
                   self.privacy)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setFont(MONO)
        self.text.setAccessibleName(tr("Response body"))
        inner.addWidget(row)
        inner.addWidget(self.text, 1)
        self.body_tab = self.tabs.addTab(body, tr("Body"))
        layout.addWidget(self.notes)  # (above the tabs: of All and Body alike)
        layout.addWidget(self.tabs, 1)
        self.view, self.record = None, None
        self.clear()

    def clear(self, why=None):
        """No request chosen, or one without an answer (WHY says so)."""
        self.view, self.record = None, None
        self.status.setText(why or tr("Choose a request to see the server's answer."))
        self.headers.setPlainText("")
        self.text.setPlainText("")
        self.all.setPlainText("")
        self.notes.hide()
        self.privacy.hide()
        self.found.setText("")
        set_enabled(self.save, False, tr("Choose a request first."))
        self.copy.setEnabled(False)

    def show_record(self, record, views, wire=None):
        """The answer of RECORD (a connection log record, its bodies in); VIEWS: sandbox-ai's response_view module. WIRE:
        sandbox-ai's wire_view module - the answer as it came over the wire -, None: as parsed (Parsed on)."""
        if wire is not None:
            self.show_wire(record, views, wire)
            return
        view = views.response_view(record) if isinstance(record, dict) else None
        if view is None:
            self.clear(tr("No answer: the proxy refused this request, or the connection did not get one."))
            return
        self.view, self.record, self.views = view, record, views
        line = view.get("status_line") or (tr("Status {status}", status=view.get("status")) if view.get("status") else "")
        self.status.setText(shown(line))
        head = "\n".join(f"{shown(name)}: {shown(value)}" for name, value in view["headers"])
        self.headers.setPlainText(head)
        body = view["body"]
        text = body_text(body)
        if self.pretty and body.get("kind") in ("json", "text"):
            pretty = formatted_json(payload_text(record, "response", views), views.content_type(view["headers"]))
            text = shown_text(pretty) if pretty is not None else text
        self.fill_body(record, views, body, text, [line, head] if line else [head],
                       body.get("kind") in ("json", "text", "events") and cut_of(body.get("notes")))

    def show_wire(self, record, views, wire):
        """The answer of RECORD as it came over the wire (wire_view.message): its head as it came, its body with the
        chunk framing, what could not be shown byte for byte said in the notes."""
        view = wire.message(record, "response") if isinstance(record, dict) else None
        if view is None or view["source"] == "none":
            self.clear(tr("No answer: the proxy refused this request, or the connection did not get one."))
            return
        self.view, self.record, self.views = view, record, views
        head = shown_text(view["head"])
        self.status.setText(shown(view["head"].rsplit("\n\n", 1)[-1].split("\n")[0]))  # (the final head's status line)
        self.headers.setPlainText(head)
        body = view["body"]
        if body["kind"] == "digest":
            text = body_text({"kind": "binary", "text": None, "binary": body.get("binary"), "size": body.get("size")})
        elif body["kind"] in ("media", "reference"):
            text = body_text(body)
        else:
            pretty = formatted_json(payload_text(record, "response", views), head_type(view["head"])) \
                if self.pretty and body["kind"] == "text" else None
            text = shown_text(pretty if pretty is not None else body.get("text") or "")
        self.fill_body(record, views, {**body, "notes": view["notes"]}, text, [head],
                       body["kind"] == "text" and cut_of(view["notes"]))

    def fill_body(self, record, views, body, shown_body, head, marked=False):
        """The Body and All tabs: SHOWN_BODY (BODY's notes above the tabs, with the setting explanations), All with
        HEAD (its lines) above it. A body cut - here at SHOWN_MOST, or in the log (MARKED) - ends in a line CUT_MARK."""
        cut = len(shown_body) > SHOWN_MOST
        if cut:
            shown_body = shown_body[:SHOWN_MOST]
        if cut or marked:
            shown_body += "\n" + CUT_MARK
        wrapped(self.text, shown_body)
        self.text.setPlainText(shown_body)
        whole = "\n".join(part for part in head if part) + "\n\n" + shown_body
        wrapped(self.all, whole)
        self.all.setPlainText(whole)
        show_notes(self.notes, None, body.get("notes", []), [tr(
            "Shown: the first {size} MiB of the body; Save body as… keeps all of it.", size=SHOWN_MOST >> 20)]
            if cut else [])
        self.copy.setEnabled(True)
        media = body.get("kind") == "media"
        self.privacy.setVisible(media)  # (not stored: what stores it, a click away)
        kept = views.body_bytes((record.get("response") or {}).get("body")) is not None
        set_enabled(self.save, kept, None if kept else tr(
            "Nothing of the body is stored in the log (an image, video or audio answer not stored, or a download kept "
            "by its digest only)."), fix=self.privacy.click if media and not kept else None)
        self.mark(True)

    # -- the search --

    def mark(self, first=False):
        """Every match of the search text marked in the body; the first one in view when FIRST."""
        needle = self.search.text()
        selections = []
        if needle:
            document = self.text.document()
            cursor = document.find(needle)
            colour = QColor(255, 213, 0, 110)
            while not cursor.isNull() and len(selections) < MATCHES_MOST:
                selection = QTextEdit.ExtraSelection()
                selection.cursor = cursor
                selection.format = QTextCharFormat()
                selection.format.setBackground(colour)
                selections.append(selection)
                cursor = document.find(needle, cursor)
        self.text.setExtraSelections(selections)
        self.found.setText(("" if not needle else tr("{count} found", count=len(selections)) if selections
                            else tr("none found")) + ("+" if len(selections) >= MATCHES_MOST else ""))
        if first and selections:
            self.text.setTextCursor(selections[0].cursor)
            self.tabs.setCurrentIndex(self.body_tab)

    def step(self, forward):
        """The next (or previous) match after the cursor, from the other end when there is none."""
        needle = self.search.text()
        if not needle:
            return
        flags = QTextCursor.MoveOperation  # (find's flags: backward is its own enum)
        options = QTextDocument.FindFlag(0) if forward else QTextDocument.FindFlag.FindBackward
        document = self.text.document()
        cursor = document.find(needle, self.text.textCursor(), options)
        if cursor.isNull():
            start = QTextCursor(document)
            start.movePosition(flags.Start if forward else flags.End)
            cursor = document.find(needle, start, options)
        if not cursor.isNull():
            self.text.setTextCursor(cursor)
            self.text.ensureCursorVisible()

    # -- save --

    def save_body(self):
        """Write the body the log holds to a file the human names (the bytes as stored: decoded, not pretty-printed)."""
        data = self.views.body_bytes((self.record.get("response") or {}).get("body")) if self.record else None
        if data is None:
            return
        kind = self.view["body"].get("kind")
        path = choose_save(self, tr("Save body as…"), f"body.{SAVE_TYPES.get(kind, 'bin')}", key="response-body")
        if not path:
            return
        try:
            with open(path, "wb") as handle:
                handle.write(data)
        except OSError as exc:
            warn(self, tr("Save body as…"), str(exc.strerror or exc))


def tls_lines(debug):
    """The lines of the TLS proxy pane for DEBUG (a record's tls_proxy), in the app's words."""
    who = tr("the proxy (sandbox-ai)") if debug.get("answered_by") == "proxy" else tr("the server")
    lines = [tr("Answered by: {who}", who=who)]
    own = debug.get("answer")
    if isinstance(own, dict):
        lines.append(tr("The proxy's own answer to the agent (status {status}):", status=own.get("status") or "-"))
        if own.get("text"):
            lines.append(shown_text(str(own["text"]).replace("%0D%0A", "\n").replace("%0A", "\n").replace("%0D", "")))
        if own.get("note"):
            lines.append(shown(own["note"]))
    if debug.get("note"):
        lines.append(shown(debug["note"]))
    tls = debug.get("tls") if isinstance(debug.get("tls"), dict) else {}
    server = tls.get("upstream") if isinstance(tls.get("upstream"), dict) else None
    if server:
        cipher = server.get("cipher") or {}
        lines += ["", tr("TLS to the server"),
                  "  " + tr("name (SNI): {sni}", sni=shown(server.get("sni"))),
                  "  " + tr("version: {version}, cipher {cipher} ({bits} bits)", version=shown(server.get("version")),
                     cipher=shown(cipher.get("name")), bits=cipher.get("bits")),
                  "  " + tr("protocol (ALPN): {alpn}, session resumed: {resumed}", alpn=shown(server.get("alpn") or "-"),
                     resumed=tr("yes") if server.get("resumed") else tr("no")),
                  "  " + tr("verification: {result}", result=shown(server.get("verify")))]
        if server.get("signature") or server.get("key"):
            lines.append("  " + tr("signature: {signature}, key: {keyinfo}", signature=shown(server.get("signature") or "-"),
                                   keyinfo=shown(server.get("key") or "-")))
        if server.get("weak"):
            lines.append("  " + tr("weak: {weak} (the proxy hides this from the program)",
                                   weak=shown(", ".join(str(item) for item in server["weak"]))))
        if isinstance(server.get("revocation"), dict):
            found = server["revocation"]
            lines.append("  " + tr("revocation: {status}", status=shown(" ".join(str(found[name]) for name in (
                "status", "reason", "why") if found.get(name)))))
        for number, certificate in enumerate(server.get("chain") or [], 1):
            lines += ["  " + tr("certificate {number}: {subject}", number=number, subject=shown(certificate.get("subject"))),
                      "    " + tr("issued by {issuer}", issuer=shown(certificate.get("issuer"))),
                      "    " + tr("valid {first} to {last}", first=shown(certificate.get("not_before")),
                         last=shown(certificate.get("not_after"))),
                      "    " + tr("SHA-256 {sha}", sha=shown(certificate.get("sha256")))]
    agent = tls.get("agent") if isinstance(tls.get("agent"), dict) else None
    if agent:
        cipher = agent.get("cipher") or {}
        lines += ["", tr("TLS to the agent (the session CA's certificate)"),
                  "  " + tr("version: {version}, cipher {cipher}", version=shown(agent.get("version")),
                     cipher=shown(cipher.get("name"))),
                  "  " + tr("name (SNI): {sni}", sni=shown(agent.get("sni") or "-"))]
    decisions = debug.get("decisions") or []
    if decisions:
        lines += ["", tr("What the proxy decided")]
        for item in decisions:
            lines.append(f"  {shown(item.get('step'))}: " + ", ".join(
                f"{shown(key)} {shown(value)}" for key, value in (item.get("detail") or {}).items()))
    changes = (debug.get("request_changes") or {}).get("headers") or []
    if changes:
        lines += ["", tr("What the proxy changed in the request")]
        lines += [f"  {shown(change.get('change'))} {shown(change.get('header'))}" for change in changes]
    times = debug.get("timings") or {}
    if times:
        words = {"dns_ms": tr("name lookup"), "connect_ms": tr("connect"), "tls_ms": tr("TLS handshake"),
                 "first_byte_ms": tr("first byte"), "total_ms": tr("in all")}
        lines += ["", tr("Timings (milliseconds)")]
        for key in ("dns_ms", "connect_ms", "tls_ms", "first_byte_ms", "total_ms"):
            if key in times:
                lines.append(f"  {words[key]}: " + (str(times[key]) if times[key] is not None else "-"))
    return lines


class ProxyPane(QWidget):
    """The TLS proxy's debug record of the chosen request (what it negotiated, decided, changed, how long it took, and the
    answer it gave the agent itself)."""

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(tr("TLS proxy"))
        self.title.setObjectName("pane-title")
        row = QHBoxLayout()
        row.addWidget(self.title, 1)
        self.copy = QPushButton(tr("Copy"))
        self.copy.setToolTip(tr("Copy the debug record as it is shown"))
        self.copy.clicked.connect(lambda _=False: QApplication.clipboard().setText(self.text.toPlainText()))
        row.addWidget(self.copy)
        layout.addLayout(row)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setFont(MONO)
        self.text.setAccessibleName(tr("TLS proxy debug record"))
        layout.addWidget(self.text, 1)
        self.privacy = privacy_button(self)
        row.insertWidget(1, self.privacy)
        self.clear()

    def clear(self, why=None, privacy=False):
        """WHY in the pane (none: nothing chosen); PRIVACY: Privacy settings… beside the title (what WHY names)."""
        self.text.setPlainText(why or tr("Choose a request to see what the TLS proxy did."))
        self.privacy.setVisible(privacy)
        self.copy.setEnabled(False)

    def show_record(self, record, views):
        debug = views.proxy_view(record) if isinstance(record, dict) else None
        if debug is None:
            self.clear(tr("This record has no debug record: Debug the TLS proxy was off when it was logged, or it is "
                          "not a request the proxy answered."), privacy=True)
            return
        self.privacy.hide()
        self.text.setPlainText("\n".join(tls_lines(debug)))
        self.copy.setEnabled(True)

