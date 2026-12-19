# Part 16 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it, so that the names are the ones of runtime.py.
# --- the capture of connections that are no HTTP (databases, mail, LDAP, SMB, raw TCP) --------------------------------
#
# A connection the proxy relays without reading it as HTTP - plain ("tcp"), inside TLS the proxy opened with the session
# CA ("tls"), or unread where parse safety is off ("raw") - is recorded as it went: each direction's bytes in the order
# they came, up to the setting tcp_capture_limit (KiB per direction and connection; 0: none). The bytes go to the run's
# capture file beside its connection log (capture-TIME-RUN.bin, opened by the supervisor: the proxy's user writes no
# log directory), one block per connection written when it ends; the record's "capture" says where. What sandbox-ai put
# in itself (own_secrets) is stars of the same length there, always - also base64 (AUTH PLAIN, Basic), URL-encoded,
# UTF-16LE, across turns (capture_forms); with redact_activity on also what the log masks, its patterns over each
# direction as a whole. One connection holds at most 1/CAPTURE_SHARE of the memory all captures share ("cut" "memory").
#
# A block:  CAPTURE_MAGIC, the connection's number (uint32, big endian), the number of turns (uint32), then each turn:
#           its direction (b">": the client's, to the server; b"<": the server's), the milliseconds since the connection
#           began (uint32), its length (uint32), its bytes. A turn is what one side sent before the other spoke again.
# Record:   "protocol" (wire_protocol: postgres, mysql, mssql, redis, mongodb, ldap, smb, ftp, smtp, pop3, imap, ssh,
#           tls, http, tcp), "protocol_by": "port" when only the port said it, and "capture": {"file", "offset",
#           "length", "turns", "out", "in" (bytes kept each way), "limit", "cut": {direction: "limit" | "memory" |
#           "turns"}, "masked": how many values are stars, "redacted": true (redact_activity changed bytes: not byte
#           for byte)} - "lost": why, in place of file, offset and length, when the block could not be written.
#           capture_view.py reads it (sandbox-ai logs, the app, the web interface).

CAPTURE_ENV = "SANDBOX_AI_CAPTURE_FD"  # the descriptor of the run's capture file the proxy appends to
CAPTURE_LIMIT = 256 << 10              # bytes of each direction of a connection kept (the setting tcp_capture_limit)
CAPTURE_LIMIT_RANGE = (0, 65536)       # KiB the setting takes (0: nothing is captured)
CAPTURE_FILE_LIMIT = 1 << 30           # bytes of one run's capture file: beyond, a connection's record says "lost"
CAPTURE_TURNS_MOST = 20000             # turns one connection keeps (a chatty one beyond: cut)
CAPTURE_MAGIC = b"SAICAP1\n"
CAPTURE_HEAD = struct.Struct(">II")    # connection, turns
CAPTURE_TURN = struct.Struct(">cII")   # direction, ms, length
CAPTURE_BUDGET = CaptureBudget(64 << 20)  # bytes all connections' captures hold at once
CAPTURE_SHARE = 4                      # one connection holds at most 1/CAPTURE_SHARE of its budget (review 2026-12-19)
CAPTURE_DIRECTIONS = (b">", b"<")      # [0]: the client's (out), [1]: the server's (in)

# Ports and the protocol their servers speak: the label of a connection whose first bytes say nothing clear.
PROTOCOL_PORTS = {21: "ftp", 22: "ssh", 25: "smtp", 110: "pop3", 139: "smb", 143: "imap", 389: "ldap", 445: "smb",
                  465: "smtp", 587: "smtp", 636: "ldap", 993: "imap", 995: "pop3", 1433: "mssql", 2525: "smtp",
                  3268: "ldap", 3306: "mysql", 5432: "postgres", 6379: "redis", 27017: "mongodb"}
POSTGRES_CODES = (80877103, 80877104, 80877102, 196608)  # SSLRequest, GSSENCRequest, CancelRequest, protocol 3.0
MONGODB_OPS = (2013, 2012, 2004, 1)  # OP_MSG, OP_COMPRESSED, OP_QUERY, OP_REPLY
TDS_TYPES = (0x12, 0x10, 0x01, 0x03, 0x0e, 0x04)  # prelogin, login7, SQL batch, RPC, transaction, a reply
RESP_START = re.compile(rb"^[*$][0-9]{1,9}\r\n")
REDIS_INLINE = re.compile(rb"^(?:PING|AUTH|HELLO|SELECT|INFO|GET|SET|KEYS|CONFIG|CLIENT|QUIT)(?:\s|\r?\n)", re.I)
HTTP_REQUEST = re.compile(rb"^[A-Z]{3,10} \S+ HTTP/[0-9.]+\r?\n")
SMTP_COMMAND = re.compile(rb"^(?:EHLO|HELO|MAIL FROM|STARTTLS)\b", re.I)
FTP_COMMAND = re.compile(rb"^(?:USER|PASS|AUTH TLS|AUTH SSL|SYST|FEAT)\b", re.I)


def capture_name(log_name):
    """The run's capture file beside its connection log LOG_NAME (connections-TIME-RUN.jsonl -> capture-TIME-RUN.bin);
    None for any other name."""
    found = re.fullmatch(r"connections-([A-Za-z0-9._-]{1,200})\.jsonl", str(log_name or ""))
    return f"capture-{found.group(1)}.bin" if found else None


def capture_limit_of(config):
    """The bytes of each direction a connection's capture keeps: proxy.json's "capture_limit" (bytes, from the setting
    tcp_capture_limit in KiB; 0: none), CAPTURE_LIMIT without a valid one."""
    value = config.get("capture_limit", CAPTURE_LIMIT) if isinstance(config, dict) else CAPTURE_LIMIT
    if isinstance(value, bool) or not isinstance(value, int) or not \
            CAPTURE_LIMIT_RANGE[0] <= value <= CAPTURE_LIMIT_RANGE[1] << 10:
        return CAPTURE_LIMIT
    return value


def wire_protocol(port, sent=b"", received=b""):
    """(label, how) of a connection to PORT whose client sent SENT first and whose server RECEIVED first (either may be
    empty): its first bytes decide (how "bytes"), else its port (how "port"); ("tcp", None) when neither says. Labels:
    tls, ssh, http, postgres, mysql, mssql, redis, mongodb, ldap, smb, ftp, smtp, pop3, imap, tcp."""
    sent, received = bytes(sent or b"")[:512], bytes(received or b"")[:512]
    if sent.startswith(b"SSH-") or received.startswith(b"SSH-"):
        return "ssh", "bytes"
    if sent[:1] == b"\x16" and sent[1:2] == b"\x03":
        return "tls", "bytes"
    if HTTP_REQUEST.match(sent):
        return "http", "bytes"
    found = protocol_of_server(port, received, sent) or protocol_of_client(sent)
    if found:
        return found, "bytes"
    if isinstance(port, int) and port in PROTOCOL_PORTS:
        return PROTOCOL_PORTS[port], "port"
    return "tcp", None


def protocol_of_server(port, received, sent=b""):
    """The protocol a server's first bytes RECEIVED are of (a greeting: mysql, the mail and FTP banners), else None."""
    if len(received) >= 6 and int.from_bytes(received[:3], "little") == len(received) - 4 and received[3] == 0 \
            and received[4] == 10 and b"\x00" in received[5:64]:
        return "mysql"  # (a handshake v10: length, sequence 0, protocol 10, the server's version)
    if len(received) >= 5 and received[3] == 0 and received[4] == 10 and \
            int.from_bytes(received[:3], "little") > len(received) - 4 and b"\x00" in received[5:64]:
        return "mysql"  # (the greeting in more than one piece)
    if received.startswith((b"* OK", b"* PREAUTH", b"* BYE")):
        return "imap"
    if received.startswith(b"+OK") and not RESP_START.match(sent) and not REDIS_INLINE.match(sent):
        return "pop3"
    if received[:4] in (b"220 ", b"220-"):
        banner = received.upper()
        if b"SMTP" in banner or SMTP_COMMAND.match(sent) or port in (25, 465, 587, 2525):
            return "smtp"
        if b"FTP" in banner or FTP_COMMAND.match(sent) or port in (21, 990):
            return "ftp"
    return None


def protocol_of_client(sent):
    """The protocol a client's first bytes SENT are of (postgres, mssql, redis, mongodb, ldap, smb), else None."""
    if len(sent) >= 8 and int.from_bytes(sent[4:8], "big") in POSTGRES_CODES and \
            8 <= int.from_bytes(sent[:4], "big") <= 10000:
        return "postgres"
    if len(sent) >= 8 and sent[4:8] in (b"\xfeSMB", b"\xffSMB", b"\xfdSMB") and sent[0] == 0:
        return "smb"
    if len(sent) >= 16 and int.from_bytes(sent[12:16], "little") in MONGODB_OPS and \
            16 <= int.from_bytes(sent[:4], "little") <= 48 << 20:
        return "mongodb"
    if RESP_START.match(sent) or REDIS_INLINE.match(sent):
        return "redis"
    if len(sent) >= 8 and sent[0] in TDS_TYPES and sent[1] in (0, 1) and \
            8 <= int.from_bytes(sent[2:4], "big") <= 32768 and sent[0] != 0x04:
        return "mssql"
    if ldap_message(sent):
        return "ldap"
    return None


def ldap_message(data):
    """True when DATA begins with an LDAP message (BER): a SEQUENCE, its length, the message id (INTEGER) and an
    operation of the APPLICATION class."""
    if len(data) < 7 or data[0] != 0x30:
        return False
    at = 2
    if data[1] & 0x80:
        width = data[1] & 0x7f
        if not 1 <= width <= 4:
            return False
        at += width
    if len(data) < at + 3 or data[at] != 0x02 or not 1 <= data[at + 1] <= 4:
        return False
    at += 2 + data[at + 1]
    return len(data) > at and data[at] & 0xc0 == 0x40


class TcpCapture:
    """The bytes of one connection, both ways, as they came: turns (direction, ms, bytes), each direction up to LIMIT
    bytes (beyond: "cut" says so), at most CAPTURE_TURNS_MOST turns, within CAPTURE_BUDGET (all connections together;
    one connection at most 1/CAPTURE_SHARE of it: "cut" "memory" beyond). A direction once cut keeps nothing more and
    takes nothing more of the budget (no gap in what is kept); beyond the turns nothing more is kept either way (the
    order would be wrong). add() is called for each piece the relay passes on: a piece within the limit is kept as it
    is (no copy), the rest is not looked at."""

    def __init__(self, limit, clock=time.monotonic, budget=CAPTURE_BUDGET):
        self.limit, self.clock, self.budget = limit, clock, budget
        self.started = clock()
        self.turns, self.sizes, self.cut, self.held, self.masked = [], [0, 0], {}, 0, 0
        self.share = budget.total // CAPTURE_SHARE if budget is not None else None
        self.full = False  # (the turns are used up: nothing more either way)

    def add(self, way, data):
        """Keep DATA (bytes) of direction WAY (0: the client's, 1: the server's) - what of it fits."""
        if not data or self.limit <= 0:
            return
        name = ("out", "in")[way]
        if self.full:
            self.cut.setdefault(name, "turns")
            return
        if name in self.cut:
            return
        room = self.limit - self.sizes[way]
        if room <= 0:
            self.cut[name] = "limit"
            return
        last = self.turns[-1] if self.turns else None
        if (last is None or last[0] != way) and len(self.turns) >= CAPTURE_TURNS_MOST:
            self.full, self.cut[name] = True, "turns"
            return
        take = data if len(data) <= room else data[:room]
        if len(take) < len(data):
            self.cut[name] = "limit"
        if self.budget is not None:
            wanted = min(len(take), max(0, self.share - self.held))
            allowed = self.budget.take(wanted)
            if allowed < len(take):
                take = take[:allowed]
                self.cut[name] = "memory"
            self.held += allowed
        if not take:
            return
        if last is not None and last[0] == way:
            if not isinstance(last[2], bytearray):
                last[2] = bytearray(last[2])
            last[2] += take
        else:
            self.turns.append([way, int((self.clock() - self.started) * 1000), bytes(take)])
        self.sizes[way] += len(take)

    def outbound(self, data):
        self.add(0, data)

    def inbound(self, data):
        self.add(1, data)
        return False  # (relay's watch: a true answer would end the relay)

    def first(self, way):
        """The first bytes of direction WAY (its first turn), b"" without one."""
        return bytes(next((data for turn_way, _, data in self.turns if turn_way == way), b""))[:512]

    def block(self, connection, secrets=()):
        """The block of the capture file (see the top of this part), each of SECRETS (str or bytes, at least 4
        characters) as stars of the same length - across the turns of a direction too."""
        streams = [bytearray(), bytearray()]
        for way, _, data in self.turns:
            streams[way] += data
        self.masked = mask_values(streams, secrets)
        out = [CAPTURE_MAGIC, CAPTURE_HEAD.pack(int(connection or 0) & 0xffffffff, len(self.turns))]
        at = [0, 0]
        for way, ms, data in self.turns:
            piece = bytes(streams[way][at[way]:at[way] + len(data)])
            at[way] += len(data)
            out += [CAPTURE_TURN.pack(CAPTURE_DIRECTIONS[way], min(ms, 0xffffffff), len(piece)), piece]
        return b"".join(out)

    def release(self):
        """Give the bytes held back to the budget (the turns are dropped)."""
        if self.budget is not None and self.held:
            self.budget.give(self.held)
        self.held, self.turns = 0, []

    def __del__(self):
        with contextlib.suppress(Exception):
            self.release()


def mask_values(streams, values):
    """STREAMS (bytearrays) with each of VALUES (str or bytes, 4 characters or more; longest first) as stars of the same
    length, in place; how many were replaced."""
    found = sorted({value.encode("utf-8") if isinstance(value, str) else bytes(value) for value in values or ()
                    if isinstance(value, (str, bytes)) and len(value) >= 4}, key=len, reverse=True)
    count = 0
    for stream in streams:
        for value in found:
            if value in stream:
                count += stream.count(value)
                stream[:] = stream.replace(value, b"*" * len(value))
    return count


def capture_forms(values):
    """VALUES (what sandbox-ai put in itself: own_secrets) with the forms a connection that is no HTTP carries them in,
    longest first: each as it is and as secret_forms() makes it - URL-encoded, JSON-escaped, hex, base64 at each of the
    three offsets (an SMTP AUTH PLAIN's base64 of \\0user\\0password, HTTP Basic in raw TCP) - and as UTF-16LE (bytes:
    MSSQL's login and batches). mask_values() masks them across the turns of a direction (review 2026-12-19)."""
    found = set()
    for value in values or ():
        if isinstance(value, str) and len(value) >= 4:
            found.update(secret_forms(value))
            found.add(value.encode("utf-16-le"))
    return sorted(found, key=len, reverse=True)


def redacted_spans(text, cuts):
    """(TEXT with redact_activity's patterns, CUTS moved along): redact_text's matches over the whole of one direction
    (a secret the client sent in two turns is found), the positions CUTS (where its turns end, ascending) moved with the
    changes - a match is in the turn it began in, its rest gone from the turns after."""
    if not ACTIVITY_REDACTION["on"]:
        return text, cuts
    anchored = len(text) > REDACT_ANCHORED
    for index, ((pattern, replacement), needs) in enumerate(zip(SECRET_TEXT, SECRET_TEXT_NEEDS)):
        if not needs(text):
            continue
        starts = SECRET_TEXT_STARTS[index](text) if anchored and SECRET_TEXT_STARTS[index] else None
        matches, done = [], 0
        if starts is None:
            matches = list(pattern.finditer(text))
        else:
            for start in starts:  # (anchored_sub's search: the same matches as sub's)
                if start >= done:
                    match = pattern.match(text, start)
                    if match:
                        matches.append(match)
                        done = match.end()
        if not matches:
            continue
        pieces, moved, done, delta, at = [], [], 0, 0, 0
        for match in matches:
            new = match.expand(replacement)
            while at < len(cuts) and cuts[at] <= match.start():
                moved.append(cuts[at] + delta)
                at += 1
            while at < len(cuts) and cuts[at] < match.end():
                moved.append(match.start() + delta + len(new))
                at += 1
            pieces += (text[done:match.start()], new)
            delta += len(new) - (match.end() - match.start())
            done = match.end()
        moved += [cut + delta for cut in cuts[at:]]
        text, cuts = "".join(pieces) + text[done:], moved
    return text, cuts


def redacted_block(block):
    """BLOCK (a capture block) with redact_activity's patterns over each direction as latin-1 text (redacted_spans:
    across its turns): a turn whose text changed is written changed (its length too). (BLOCK, True) when something
    changed, else (BLOCK, False)."""
    head = len(CAPTURE_MAGIC) + CAPTURE_HEAD.size
    found, at = [], head
    while at + CAPTURE_TURN.size <= len(block):
        way, ms, length = CAPTURE_TURN.unpack_from(block, at)
        found.append((way, ms, block[at + CAPTURE_TURN.size:at + CAPTURE_TURN.size + length]))
        at += CAPTURE_TURN.size + length
    pieces = {}
    for direction in CAPTURE_DIRECTIONS:
        mine = [data for way, _, data in found if way == direction]
        cuts = list(itertools.accumulate(len(data) for data in mine))
        text = b"".join(mine).decode("latin-1")
        shown, moved = redacted_spans(text, cuts)
        if shown != text:
            redacted = shown.encode("latin-1", "replace")
            pieces[direction] = iter([redacted[start:end] for start, end in zip([0, *moved], moved)])
    if not pieces:
        return block, False
    out = [block[:head]]
    for way, ms, data in found:
        data = next(pieces[way]) if way in pieces else data
        out += [CAPTURE_TURN.pack(way, ms, len(data)), data]
    return b"".join(out), True


class CaptureFile:
    """The run's capture file (FD: opened by the supervisor for appending, NAME: its name in the log directory): one block
    per connection, at most LIMIT bytes in all. write(block) -> the offset it went to, None when it did not (full, or the
    disk refused)."""

    def __init__(self, fd, name, limit=CAPTURE_FILE_LIMIT):
        self.fd, self.name, self.limit, self.lock = fd, name, limit, threading.Lock()
        try:
            self.size = os.fstat(fd).st_size
        except OSError:
            self.size = limit
        self.failed = None

    def write(self, block):
        with self.lock:
            if self.size + len(block) > self.limit:
                self.failed = "the run's capture file is full"
                return None
            offset, view = self.size, memoryview(block)
            try:
                while view:
                    written = os.write(self.fd, view)
                    view = view[written:]
            except OSError as exc:
                self.failed = f"the capture file cannot be written ({exc.strerror or exc})"
                with contextlib.suppress(OSError):
                    self.size = os.fstat(self.fd).st_size
                return None
            self.size += len(block)
            return offset


def open_capture_file(cfg, directory=None):
    """The run's capture file (CFG["capture"]: capture-TIME-RUN.bin in the log directory), opened for the proxy to
    append to (a descriptor; None: no capture this run, or no log directory). Never fails the start."""
    name = cfg.get("capture") if isinstance(cfg, dict) else None
    directory = Path(directory) if directory is not None else LOG_DIR
    if not isinstance(name, str) or not re.fullmatch(r"capture-[A-Za-z0-9._-]{1,200}\.bin", name) or \
            not directory.is_dir():
        return None
    try:
        fd = os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except OSError as exc:
        print(f"agent-sandbox: no capture of other protocols this run: {exc.strerror or exc}", file=sys.stderr)
        return None
    os.set_inheritable(fd, False)
    return fd


def proxy_capture_file(config, environ=None):
    """The proxy's CaptureFile: the descriptor in CAPTURE_ENV (start_proxy) and proxy.json's "capture_file"; None
    without either, or with the setting tcp_capture_limit 0."""
    environ = os.environ if environ is None else environ
    fd, name = str(environ.get(CAPTURE_ENV, "")), config.get("capture_file") if isinstance(config, dict) else None
    if not fd.isdigit() or not isinstance(name, str) or not capture_limit_of(config):
        return None
    return CaptureFile(int(fd), name)


class CapturedRelay:
    """What the proxy keeps of a relayed connection that is no HTTP (ProxyServer.captured): the capture, the hooks for
    relay(), and the record's fields once it ended."""

    def __init__(self, server, port, limit):
        self.server, self.port = server, port
        self.capture = TcpCapture(limit) if limit > 0 and getattr(server, "capture_file", None) is not None else None

    def seen(self, sent=b"", greeting=b""):
        """What was read before the relay began: SENT (the client's), GREETING (the server's) - in the order the server
        heard them (a greeting came first when there is one)."""
        if self.capture is None:
            return
        if greeting:
            self.capture.inbound(greeting)
        if sent:
            self.capture.outbound(sent)

    def hooks(self, outbound=None, watch=None):
        """relay()'s OUTBOUND and WATCH with the capture's own in front of the given ones."""
        if self.capture is None:
            return {"outbound": outbound, "watch": watch}

        def out(data):
            self.capture.outbound(data)
            if outbound is not None:
                outbound(data)

        def back(data):
            self.capture.inbound(data)
            return watch(data) if watch is not None else False
        return {"outbound": out, "watch": back}

    def drop(self):
        """Nothing of this connection is kept (the relay ended it for a reason of its own)."""
        if self.capture is not None:
            self.capture.release()

    def fields(self, record, sent=b"", received=b""):
        """The record's "protocol" (and "protocol_by") and "capture" for this connection; its block written. SENT and
        RECEIVED: the first bytes each way where nothing is captured (the label goes by them then)."""
        capture = self.capture
        first_out = capture.first(0) if capture is not None else b""
        first_in = capture.first(1) if capture is not None else b""
        port = self.port
        if port is None:  # (the record's destination: ADDRESS:PORT, [ADDRESS]:PORT)
            text = str(record.get("destination") or "").rpartition(":")[2]
            port = int(text) if text.isdigit() else None
        label, how = wire_protocol(port, first_out or bytes(sent or b""), first_in or bytes(received or b""))
        found = {"protocol": label, **({"protocol_by": how} if how == "port" else {})}
        if capture is None:
            return found
        try:
            if not capture.turns:
                return found
            server = self.server
            block = capture.block(record.get("connection"),
                                  capture_forms(server.own_secrets()) + server.logged_secrets())
            block, redacted = redacted_block(block) if ACTIVITY_REDACTION["on"] else (block, False)
            entry = {"limit": capture.limit, "turns": len(capture.turns), "out": capture.sizes[0],
                     "in": capture.sizes[1], **({"cut": dict(capture.cut)} if capture.cut else {}),
                     **({"masked": capture.masked} if capture.masked else {}),
                     **({"redacted": True} if redacted else {})}
            files = server.capture_file
            offset = files.write(block)
            if offset is None:
                found["capture"] = {**entry, "lost": files.failed or "not written"}
            else:
                found["capture"] = {"file": files.name, "offset": offset, "length": len(block), **entry}
            return found
        finally:
            capture.release()
