#!/usr/bin/env python3
"""Search and filters of the connection log: the Connections page of the app, the web interface's Requests and answers,
and `sandbox-ai logs --connections --grep PATTERN [--regex] [--case] --host --method --status --outcome`.

  Search(pattern, regex=False, case=False)  a full-text search over the whole wire message of a record's request and
                                            answer (wire_view: the request line, the headers as they went, the bodies as
                                            logged - a binary one as its bytes) and its URL; case-insensitive unless
                                            CASE; PATTERN a regular expression with REGEX. hits(record), count(text),
                                            spans(text)
  Filters(host=, method=, status=, outcome=, content_type=, min_size=, max_size=, since=, until=, protocol=)
                                            matches(record); a wrong value is a ValueError that names the filter

  host          a name, or a pattern with * (*.example.org: the name and every name below it); case does not matter
  method        GET, POST ... (case does not matter)
  status        a status (404), a class (4xx), "none" (no answer: an error, a connection that ended) or "refused" (the
                proxy refused it); several with commas
  outcome       allowed, refused, asked (a human answered a question), pentest-all (passed by the pentest profile
                "everything": the record's "pentest_all"), error
  content_type  a part of the answer's media type (image, application/json)
  min_size, max_size   bytes in and out together (the Bytes column), 10k and 2M allowed; a record without a size passes
                neither
  since, until  a time of day (10:15, 10:15:30) or the beginning of a time stamp (2026-12-19, 2026-12-19T10:15)
  protocol      what the connection spoke (protocol_of): http, tls, postgres, mysql, mssql, redis, mongodb, ldap,
                smb, ftp, smtp, pop3, imap, ssh, tcp ...; several with commas

The search also reads the bytes captured of a connection that was no HTTP (capture_view.py) once they are attached to
its record ("_capture": capture_view.attach - the reader of the log does that, the file is beside the log).

The search also reads a UDP flow's datagrams (the run's UDP relay, --allow-udp: datagram_view.py) and what the light
reading says of them (an SNMP community, an OID, a DNS name).

Pure functions on JSON values; the run or session is the log chosen (one log per run).
"""
import base64
import binascii
import fnmatch
import importlib.util
from pathlib import Path
import re

OUTCOMES = ("allowed", "refused", "asked", "pentest-all", "error")
REFUSED_EVENTS = ("denied", "tls-refused", "tls-upstream-failed")
STATUS_WORD = re.compile(r"^(?:[1-5][0-9]{2}|[1-5]xx|none|refused)$")
TIME_OF_DAY = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?$")
TIME_STAMP = re.compile(r"^\d{4}(?:-\d{2}(?:-\d{2}(?:[T ]\d{2}(?::\d{2}(?::\d{2})?)?)?)?)?$")
SIZE = re.compile(r"^(\d+(?:\.\d+)?)\s*([kmg]?)i?b?$", re.I)
_wire = []


def wire_view():
    """wire_view.py beside this file, loaded once."""
    if not _wire:
        spec = importlib.util.spec_from_file_location("sandbox_conn_filter_wire_view",
                                                      Path(__file__).resolve().with_name("wire_view.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _wire.append(module)
    return _wire[0]


def host_of(record):
    """The host a record is of: its URL's, else its "host", else its destination's address (lower case)."""
    url = record.get("url")
    if isinstance(url, str):
        found = re.match(r"^[a-z][a-z0-9+.-]*://(?:[^@/?#]*@)?(\[[^\]]*\]|[^:/?#]*)", url, re.I)
        if found and found.group(1):
            return found.group(1).strip("[]").lower()
    if isinstance(record.get("host"), str):
        return record["host"].lower()
    destination = record.get("destination")
    return str(destination).rpartition(":")[0].strip("[]").lower() if isinstance(destination, str) else ""


PROTOCOL_WORD = re.compile(r"^[a-z0-9][a-z0-9._+-]{0,31}$")
# What the proxy labels a connection with (runtime.wire_protocol), and "http" for a request: the usual values of the
# protocol filter (any other word is taken - a later sandbox-ai may label more, UDP flows their own).
PROTOCOLS = ("http", "tls", "postgres", "mysql", "mssql", "redis", "mongodb", "ldap", "smb", "ftp", "smtp", "pop3",
             "imap", "ssh", "tcp")


def protocol_of(record):
    """What a record's connection spoke: its "protocol" (the proxy's label), else "http" for a request, else "" (a
    refusal before anything was said, a record of an older sandbox-ai)."""
    if isinstance(record.get("protocol"), str) and record["protocol"]:
        return record["protocol"].lower()
    if record.get("event") == "http" or isinstance(record.get("method"), str):
        return "http"
    return ""


def outcome_of(record):
    """allowed, refused, asked, pentest-all or error (see the module's text)."""
    event = record.get("event")
    if event in REFUSED_EVENTS or (isinstance(record.get("push"), dict) and not record["push"].get("ok")):
        return "refused"
    if record.get("pentest_all") or (isinstance(record.get("approval"), dict) and record["approval"].get("pentest_all")):
        return "pentest-all"
    if event == "error" or record.get("error"):
        return "error"
    if isinstance(record.get("approval"), dict):
        return "asked"
    return "allowed"


def content_type_of(record):
    """The answer's media type, lower case ("" without one)."""
    answer = record.get("response") if isinstance(record.get("response"), dict) else {}
    for name, value in reversed([item for item in answer.get("headers") or []
                                 if isinstance(item, (list, tuple)) and len(item) == 2]):
        if str(name).lower() == "content-type":
            return str(value).split(";")[0].strip().lower()
    return ""


def size_of(record):
    """Bytes out and in together, None without either."""
    values = [record.get(key) for key in ("bytes_out", "bytes_in")
              if isinstance(record.get(key), int) and not isinstance(record.get(key), bool)]
    return sum(values) if values else None


def parse_size(text):
    found = SIZE.match(str(text).strip())
    if not found:
        raise ValueError(f"size: {text!r} is no size (a number of bytes, 10k, 2M)")
    return int(float(found.group(1)) * {"": 1, "k": 1 << 10, "m": 1 << 20, "g": 1 << 30}[found.group(2).lower()])


def time_bound(text, name):
    text = str(text).strip()
    if TIME_OF_DAY.match(text):
        hours, _, rest = text.partition(":")
        return "day", f"{int(hours):02d}:{rest}"
    if TIME_STAMP.match(text):
        return "stamp", text.replace(" ", "T")
    raise ValueError(f"time: {name} {text!r} is no time (10:15, 2026-12-19, 2026-12-19T10:15)")


class Filters:
    """The filters given (None or "" leave one out)."""

    def __init__(self, host=None, method=None, status=None, outcome=None, content_type=None, min_size=None,
                 max_size=None, since=None, until=None, protocol=None):
        given = lambda value: value is not None and str(value).strip() != ""  # noqa: E731
        self.host = str(host).strip().lower() if given(host) else None
        self.method = str(method).strip().upper() if given(method) else None
        self.status = None
        if given(status):
            words = [word.strip().lower() for word in str(status).split(",") if word.strip()]
            bad = [word for word in words if not STATUS_WORD.match(word)]
            if bad or not words:
                raise ValueError(f"status: {', '.join(bad) or status!r} is none of 404, 4xx, none, refused")
            self.status = words
        self.outcome = None
        if given(outcome):
            self.outcome = str(outcome).strip().lower()
            if self.outcome not in OUTCOMES:
                raise ValueError(f"outcome: {outcome!r} is none of {', '.join(OUTCOMES)}")
        self.content_type = str(content_type).strip().lower() if given(content_type) else None
        self.min_size = parse_size(min_size) if given(min_size) else None
        self.max_size = parse_size(max_size) if given(max_size) else None
        self.since = time_bound(since, "from") if given(since) else None
        self.until = time_bound(until, "to") if given(until) else None
        self.protocol = None
        if given(protocol):
            words = [word.strip().lower() for word in str(protocol).split(",") if word.strip()]
            bad = [word for word in words if not PROTOCOL_WORD.match(word)]
            if bad or not words:
                raise ValueError(f"protocol: {', '.join(bad) or protocol!r} is no protocol (http, tls, postgres, "
                                 "redis, tcp ...)")
            self.protocol = words
        self.empty = all(value is None for value in (self.host, self.method, self.status, self.outcome,
                                                     self.content_type, self.min_size, self.max_size, self.since,
                                                     self.until, self.protocol))

    def host_matches(self, host):
        if "*" in self.host or "?" in self.host:
            if self.host.startswith("*.") and host == self.host[2:]:
                return True
            return fnmatch.fnmatchcase(host, self.host)
        return host == self.host

    def status_matches(self, record):
        status = record.get("status")
        refused = outcome_of(record) == "refused"
        for word in self.status:
            if word == "refused" and refused:
                return True
            if word == "none" and not refused and not isinstance(status, int):
                return True
            if isinstance(status, int) and (str(status) == word or (word.endswith("xx") and str(status)[0] == word[0])):
                return True
        return False

    @staticmethod
    def time_matches(bound, stamp, later):
        kind, text = bound
        value = stamp[11:11 + len(text)] if kind == "day" else stamp[:len(text)]
        if not value:
            return False
        return value >= text if later else value <= text

    def matches(self, record):
        if not isinstance(record, dict):
            return False
        if self.host is not None and not self.host_matches(host_of(record)):
            return False
        if self.method is not None and str(record.get("method") or "").upper() != self.method:
            return False
        if self.status is not None and not self.status_matches(record):
            return False
        if self.outcome is not None and outcome_of(record) != self.outcome:
            return False
        if self.content_type is not None and self.content_type not in content_type_of(record):
            return False
        if self.protocol is not None and protocol_of(record) not in self.protocol:
            return False
        if self.min_size is not None or self.max_size is not None:
            size = size_of(record)
            if size is None or (self.min_size is not None and size < self.min_size) or \
                    (self.max_size is not None and size > self.max_size):
                return False
        stamp = record.get("time") if isinstance(record.get("time"), str) else ""
        if self.since is not None and not self.time_matches(self.since, stamp, True):
            return False
        if self.until is not None and not self.time_matches(self.until, stamp, False):
            return False
        return True


def body_text(body):
    """A recorded body as searched: its text, or its bytes (base64) one character each."""
    if not isinstance(body, dict):
        return ""
    if isinstance(body.get("text"), str):
        return body["text"]
    if isinstance(body.get("base64"), str):
        try:
            return base64.b64decode(body["base64"], validate=True).decode("latin-1")
        except (ValueError, binascii.Error):
            return ""
    return ""


def haystack(record):
    """[text] a search looks through: the URL, then each side's head (as on the wire, or rebuilt) and body."""
    views = wire_view()
    found = [record["url"]] if isinstance(record.get("url"), str) else []
    for side in views.SIDES:
        part = record.get(side) if isinstance(record.get(side), dict) else {}
        wire = part.get("wire") if isinstance(part.get("wire"), dict) else {}
        if isinstance(wire.get("head"), str):
            found.append(wire["head"])
            found += [item for item in wire.get("interim") or [] if isinstance(item, str)]
        else:
            lines = views.rebuilt_head(record, side)
            if lines:
                found.append("\r\n".join(lines))
        text = body_text(part.get("body"))
        if text:
            found.append(text)
    if record.get("event") == "udp":  # (a UDP flow: its datagrams, and what the light reading says of them)
        found += views.datagram_view().haystack(record)
    turns = record.get("_capture")  # (a connection that was no HTTP: its bytes, each turn as latin-1 text)
    if isinstance(turns, list):
        found += [bytes(turn[2]).decode("latin-1") for turn in turns if isinstance(turn, (list, tuple))
                  and len(turn) == 3 and isinstance(turn[2], (bytes, bytearray))]
    return found


class Search:
    """A search: PATTERN as it is (or a regular expression: REGEX), case-insensitive unless CASE."""

    def __init__(self, pattern, regex=False, case=False):
        self.pattern = str(pattern)
        try:
            self.compiled = re.compile(self.pattern if regex else re.escape(self.pattern),
                                       (0 if case else re.IGNORECASE) | re.MULTILINE)
        except re.error as exc:
            raise ValueError(f"search: not a regular expression: {exc}") from None
        self.empty = not self.pattern

    def hits(self, record):
        if self.empty:
            return True
        return isinstance(record, dict) and any(self.compiled.search(text) for text in haystack(record))

    def spans(self, text, most=10000):
        """[(start, end)] of the matches in TEXT (at most MOST; an empty match is skipped)."""
        found = []
        if self.empty:
            return found
        for match in self.compiled.finditer(text):
            if match.end() > match.start():
                found.append(match.span())
                if len(found) >= most:
                    break
        return found

    def count(self, text):
        return len(self.spans(text))
