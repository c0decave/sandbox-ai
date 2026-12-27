#!/usr/bin/env python3
"""Search and filters of the connection log: the Connections page of the app, the web interface's Requests and answers,
and `sandbox-ai logs --connections --grep PATTERN [--regex] [--case] --host --method --status --outcome`.

  Search(pattern, regex=False, case=False)  a full-text search over the whole wire message of a record's request and
                                            answer (wire_view: the request line, the headers as they went, the bodies as
                                            logged - a binary one as its bytes) and its URL; case-insensitive unless
                                            CASE; PATTERN a regular expression with REGEX. hits(record), count(text),
                                            spans(text)
  Filters(host=, method=, status=, outcome=, content_type=, min_size=, max_size=, since=, until=, protocol=, kind=,
          size=, time=, start=)
                                            matches(record); a wrong value is a ValueError that names the filter

  host          a part of the name (github: api.github.com), or a pattern with * (*.example.org: the name and every
                name below it); case does not matter; !NAME or -NAME: every host but those
  method        GET, POST ... (case does not matter), several with commas; a connection that was no HTTP: its protocol
                (as the app's Method column shows it)
  status        a status (404), a class (4xx), "none" (no answer: an error, a connection that ended) or "refused" (the
                proxy refused it); several with commas
  outcome       allowed, refused, asked (a human answered a question), pentest-all (passed by the pentest profile
                "everything": the record's "pentest_all"), error, problems (refused, an error, a destination that did
                not answer, credits used up: the app's red and amber rows)
  content_type  a part of the answer's media type (image, application/json)
  min_size, max_size   bytes in and out together (the Bytes column), 10k and 2M allowed; a record without a size passes
                neither
  size          the two as one range: 10k-2M, 10k-, -2M, >10k, <2M (one size alone: at least that)
  since, until  a time of day (10:15, 10:15:30) or the beginning of a time stamp (2026-12-19, 2026-12-19T10:15)
  time          the two as one range: 10:15-11:00, 10:15-, -11:00, 2026-12-19 (one alone: that minute, that day),
                also with " .. " between
  start         the log's first time stamp: a time of day is then the first such time from it on (a log that crosses
                midnight; a beginning less than 12 hours before it: that day's, 10:00 in a log from 10:15), an end the
                first one from the beginning on; without it each record's own day
  protocol      what the connection spoke (protocol_of): http, tls, postgres, mysql, mssql, redis, mongodb, ldap,
                smb, ftp, smtp, pop3, imap, ssh, tcp ...; several with commas
  kind          what the record is (kind_of): http (a request), connection (a TLS or TCP connection, a refusal of one),
                tcp (a connection that was no HTTP, its bytes captured), udp (a flow of the UDP relay, QUIC), dns;
                several with commas

The search also reads the bytes captured of a connection that was no HTTP (capture_view.py) once they are attached to
its record ("_capture": capture_view.attach - the reader of the log does that, the file is beside the log).

The search also reads a UDP flow's datagrams (the run's UDP relay, --allow-udp: datagram_view.py) and what the light
reading says of them (an SNMP community, an OID, a DNS name).

Pure functions on JSON values; the run or session is the log chosen (one log per run).
"""
import base64
import binascii
import datetime
import fnmatch
import importlib.util
from pathlib import Path
import re

OUTCOMES = ("allowed", "refused", "asked", "pentest-all", "error", "problems")
KINDS = ("http", "connection", "tcp", "udp", "dns")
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


def is_problem(record):
    """Refused, an error, a destination that did not answer (tls-upstream-failed, a failed connect: "error") or an
    --llm provider's credits used up (llm_credits): what the app shows red or amber."""
    if outcome_of(record) in ("refused", "error"):
        return True
    credits = record.get("llm_credits")
    return isinstance(credits, dict) and isinstance(credits.get("provider"), str) and bool(credits["provider"])


def kind_of(record):
    """http, connection, tcp, udp or dns (see the module's text)."""
    event = str(record.get("event") or "")
    protocol = str(record.get("protocol") or "").lower()
    if protocol == "dns" or event.startswith("dns"):
        return "dns"
    if event == "udp" or event.startswith("quic"):
        return "udp"
    if isinstance(record.get("capture"), dict) or event in ("tcp", "raw"):
        return "tcp"
    if event == "http" or isinstance(record.get("method"), str) or isinstance(record.get("url"), str):
        return "http"
    return "connection"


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


def parse_size_range(text):
    """(least, most) of a size range (10k-2M, 10k-, -2M, >10k, <2M, one size: at least it), either None."""
    text = str(text).strip()
    try:
        for sign in (">=", "<=", ">", "<"):
            if text.startswith(sign):
                value = parse_size(text[len(sign):])
                return (value, None) if sign[0] == ">" else (None, value)
        if "-" not in text:
            return parse_size(text), None
        low, _, high = text.partition("-")
        least = parse_size(low) if low.strip() else None
        most = parse_size(high) if high.strip() else None
    except ValueError:
        raise ValueError(f"size: {text!r} is no size range (10k-2M, 10k-, -2M, >10k, <2M)") from None
    if least is None and most is None:
        raise ValueError(f"size: {text!r} is no size range (10k-2M, 10k-, -2M, >10k, <2M)")
    if least is not None and most is not None and least > most:
        raise ValueError(f"size: {text!r} - its beginning is larger than its end")
    return least, most


def parse_time_range(text):
    """(since, until) of a time range (time_bound each, or None): 10:15-11:00, 10:15-, -11:00, A .. B; one time alone is
    both (that minute, that day). A date's own - are told from the one between by trying each."""
    text = str(text).strip()
    wrong = f"time: {text!r} is no time range (10:15-11:00, 10:15-, -11:00, 2026-12-19)"
    if ".." in text:
        cuts = [text.split("..", 1)]
    else:
        cuts = [(text[:at], text[at + 1:]) for at, char in enumerate(text) if char == "-"]
    for low, high in cuts:
        low, high = low.strip(), high.strip()
        try:
            since = time_bound(low, "from") if low else None
            until = time_bound(high, "to") if high else None
        except ValueError:
            continue
        if since is None and until is None:
            break
        return since, until
    try:
        bound = time_bound(text, "from")
    except ValueError:
        raise ValueError(wrong) from None
    return bound, bound


def seconds(clock):
    """Seconds since midnight of CLOCK (10:15, 10:15:30)."""
    parts = [int(part) for part in clock.split(":")[:3]]
    return sum(value * unit for value, unit in zip(parts, (3600, 60, 1)))


def anchored(bound, after, back=False):
    """A time-of-day BOUND as the first such time stamp from AFTER (a time stamp text) on; a stamp as it is. BACK (a
    range's beginning): a time less than 12 hours before AFTER is AFTER's day (10:00 in a log from 10:15: that
    morning, not the next one; 00:30 in a log from 22:00: the next day)."""
    kind, text = bound
    if kind != "day" or not after or len(after) < 16:
        return bound
    try:
        day = datetime.date.fromisoformat(after[:10])
    except ValueError:
        return bound
    found = f"{day.isoformat()}T{text}"
    if found < after[:len(found)]:
        try:
            gap = seconds(after[11:19]) - seconds(text)
        except ValueError:
            gap = None
        if not (back and gap is not None and 0 <= gap < 12 * 3600):
            found = f"{(day + datetime.timedelta(days=1)).isoformat()}T{text}"
    return "stamp", found


def possible(stamp):
    """STAMP (2026-12-19T10:15:30, or its beginning; or a time of day) names a time there is: month 1-12, a day of that
    month, hours 0-23, minutes and seconds 0-59."""
    date, _, clock = stamp.partition("T") if "-" in stamp or len(stamp) == 4 else ("", "", stamp)
    if len(date) >= 7 and not 1 <= int(date[5:7]) <= 12:
        return False
    if len(date) == 10:
        try:
            datetime.date.fromisoformat(date)
        except ValueError:
            return False
    parts = [int(part) for part in clock.split(":") if part]
    return all(value <= most for value, most in zip(parts, (23, 59, 59)))


def time_bound(text, name):
    text = str(text).strip()
    wrong = ValueError(f"time: {name} {text!r} is no time (10:15, 2026-12-19, 2026-12-19T10:15)")
    if TIME_OF_DAY.match(text):
        hours, _, rest = text.partition(":")
        if not possible(text):
            raise wrong
        return "day", f"{int(hours):02d}:{rest}"
    if TIME_STAMP.match(text):
        if not possible(text.replace(" ", "T")):
            raise wrong
        return "stamp", text.replace(" ", "T")
    raise wrong


class Filters:
    """The filters given (None or "" leave one out)."""

    def __init__(self, host=None, method=None, status=None, outcome=None, content_type=None, min_size=None,
                 max_size=None, since=None, until=None, protocol=None, kind=None, size=None, time=None, start=None):
        given = lambda value: value is not None and str(value).strip() != ""  # noqa: E731
        self.host = str(host).strip().lower() if given(host) else None
        self.host_not = False
        if self.host is not None and self.host[:1] in ("!", "-"):
            self.host, self.host_not = self.host[1:].strip(), True
            if not self.host:
                raise ValueError(f"host: {host!r} names no host")
        self.method = None
        if given(method):
            self.method = [word.strip().upper() for word in str(method).split(",") if word.strip()] or None
        self.kind = None
        if given(kind):
            words = [word.strip().lower() for word in str(kind).split(",") if word.strip()]
            bad = [word for word in words if word not in KINDS]
            if bad or not words:
                raise ValueError(f"kind: {', '.join(bad) or kind!r} is none of {', '.join(KINDS)}")
            self.kind = words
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
        if given(size):
            least, most = parse_size_range(size)
            self.min_size = least if least is not None else self.min_size
            self.max_size = most if most is not None else self.max_size
        self.since = time_bound(since, "from") if given(since) else None
        self.until = time_bound(until, "to") if given(until) else None
        if given(time):
            since, until = parse_time_range(time)
            self.since = since or self.since
            self.until = until or self.until
        # (the log's first time stamp: a time of day is the first such time from it on, an end from the beginning on)
        self.start = str(start)[:19] if given(start) and TIME_STAMP.match(str(start)[:10]) else None
        self.since_at = anchored(self.since, self.start, back=True) if self.since is not None else None
        self.until_at = anchored(self.until, self.since_at[1] if self.since_at and self.since_at[0] == "stamp"
                                 else self.start) if self.until is not None else None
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
                                                     self.until, self.protocol, self.kind))

    def host_matches(self, host):
        """HOST is the one asked for (a pattern with *: whole; else a part of it) - or with !NAME, is not."""
        if "*" in self.host or "?" in self.host:
            found = (self.host.startswith("*.") and host == self.host[2:]) or fnmatch.fnmatchcase(host, self.host)
        else:
            found = self.host in host
        return found != self.host_not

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
        if self.method is not None and str(record.get("method") or record.get("protocol") or "").upper() \
                not in self.method:
            return False
        if self.kind is not None and kind_of(record) not in self.kind:
            return False
        if self.status is not None and not self.status_matches(record):
            return False
        if self.outcome == "problems":
            if not is_problem(record):
                return False
        elif self.outcome is not None and outcome_of(record) != self.outcome:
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
        if self.since_at is not None and not self.time_matches(self.since_at, stamp, True):
            return False
        if self.until_at is not None and not self.time_matches(self.until_at, stamp, False):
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
