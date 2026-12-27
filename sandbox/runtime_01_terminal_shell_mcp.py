# Part 1 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
# --- the terminal's output: whole frames ---------------------------------------------------------------------------
#
# A full-screen interface redraws by erasing its rows and writing them again (Ink: Qwen Code, Gemini CLI, Claude
# Code). tmux 3.3 (Debian 12's, in the images) passes such a frame on in pieces, one per read of the pane (4 KiB),
# and does not hold them for the application's synchronized update (DEC mode 2026; tmux 3.7 does): a terminal that
# paints between two pieces shows rows erased and not yet written again - the flicker. The relay therefore sends the
# tmux client's output in bursts - until it has been quiet for TERMINAL_QUIET, at most TERMINAL_HOLD after its first
# byte, or TERMINAL_BURST bytes - each burst one synchronized update, so that a terminal with the mode (xterm.js in
# the app, kitty, WezTerm, foot, Ghostty, iTerm2, Windows Terminal, Alacritty ...) paints it whole; terminals without
# it ignore the mode. The stream's own updates (tmux's, from its terminal-overrides) are merged into the bursts'.
# A burst ends only between sequences and characters: the rest of an unfinished one goes with the next burst.

SYNC_BEGIN, SYNC_END = b"\x1b[?2026h", b"\x1b[?2026l"
SYNC_MARK = LazyRegex(rb"\x1b\[\?2026([hl])")
CSI_FINAL = LazyRegex(rb"[\x40-\x7e]")
ESC_FINAL = LazyRegex(rb"[\x30-\x7e]")
TERMINAL_QUIET = 0.005  # s without output: the frame is complete (tmux's pieces of one follow within 1-3 ms)
TERMINAL_HOLD = 0.025  # s at most from a burst's first byte (steady output still flows, 40 bursts a second)
TERMINAL_BURST = 256 << 10  # bytes at most in one burst
TERMINAL_RAW = 1 << 20  # bytes of a sequence that never ends: sent as they are, and no burst is wrapped after them


def sequence_end(data, start):
    """Whether the escape sequence at START (an ESC, the last one in DATA) is complete in DATA."""
    if start + 1 >= len(data):
        return False
    kind = data[start + 1]
    if kind == 0x5B:  # CSI: parameters and intermediates, then a final byte
        return CSI_FINAL.search(data, start + 2) is not None
    if kind == 0x5D:  # OSC: no ESC follows (this is the last), so only BEL can end it here
        return data.find(b"\x07", start + 2) >= 0
    if kind in b"P_^X":  # DCS, APC, PM, SOS: end with ESC \ only
        return False
    if 0x20 <= kind <= 0x2F:  # intermediates (ESC ( B), then a final byte
        return ESC_FINAL.search(data, start + 2) is not None
    return True  # ESC and its final byte


def safe_cut(data):
    """How much of DATA ends outside every escape sequence and UTF-8 character; the rest is still coming."""
    end = len(data)
    last = data.rfind(b"\x1b")
    if last >= 0 and not sequence_end(data, last):
        end = last
    start = end
    while start > 0 and end - start < 3 and 0x80 <= data[start - 1] < 0xC0:
        start -= 1
    if start > 0 and data[start - 1] >= 0xC0:
        lead = data[start - 1]
        if end - start + 1 < (2 if lead < 0xE0 else 3 if lead < 0xF0 else 4):
            end = start - 1
    return end


class TerminalBursts:
    """The tmux client's output gathered into bursts (above): add() what was read, due() is the seconds until the
    burst goes (None: nothing waits), take() the bytes to send then, finish() the rest at the end."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.pending = bytearray()
        self.first = self.last = 0.0
        self.inner = False  # the stream's own synchronized update is open: the burst's stays open with it
        self.stuck = False  # all that waits is an unfinished sequence: it waits for more output
        self.wrap = True

    def add(self, data):
        now = self.clock()
        if not self.pending:
            self.first = now
        self.pending += data
        self.last, self.stuck = now, False

    def due(self):
        if not self.pending:
            return None
        if len(self.pending) >= TERMINAL_BURST and not self.stuck:
            return 0
        deadline = self.last + TERMINAL_HOLD if self.stuck else min(self.last + TERMINAL_QUIET,
                                                                      self.first + TERMINAL_HOLD)
        return max(0, deadline - self.clock()) if len(self.pending) < TERMINAL_RAW else 0

    def take(self):
        now = self.clock()
        if self.wrap:
            cut = safe_cut(self.pending)
            if cut == 0 and len(self.pending) < TERMINAL_RAW and not (self.stuck and now - self.last >= TERMINAL_HOLD):
                self.stuck = True
                return b""
            self.wrap = cut > 0  # a sequence too long or never finished: the stream's state is unknown after it
        if not self.wrap:
            data, self.pending = bytes(self.pending), bytearray()
            return data
        body, self.pending = bytes(self.pending[:cut]), self.pending[cut:]
        self.first, self.stuck = now, False
        marks = SYNC_MARK.findall(body)
        if marks:
            self.inner = marks[-1] == b"h"
            body = SYNC_MARK.sub(b"", body)
        return SYNC_BEGIN + body + (b"" if self.inner else SYNC_END)

    def finish(self):
        """Everything left, and the end of a synchronized update still open (the terminal paints again)."""
        data, self.pending = bytes(self.pending), bytearray()
        if self.wrap and self.inner:
            data += SYNC_END
        return data


EXCLUSIVE_SHELL_ENV = "SANDBOX_AI_EXCLUSIVE_SHELL"  # "1": the human's shells' ptys are exclusive as well (--env NAME of the host)


def exclusive_tty(fd, ioctl=fcntl.ioctl):
    """TIOCEXCL on the pty slave FD: a further open of the slave (/dev/pts/N, or /proc/PID/fd/N of a process that holds
    it) fails with EBUSY for a process without CAP_SYS_ADMIN - the agent's, which has none (Firejail drops them). Every
    pty of the sandbox is in one devpts instance with one user, so without it the agent could open the slave of the
    human's pty, read what is typed there (a passphrase) and paint into it. It also fails the command's own open of
    /dev/tty (its controlling terminal: the kernel checks the flag there too - tested, Linux 7): git's prompt for a
    login, sudo and a pinentry then find no terminal, ssh falls back to its standard input. So it is set where no such
    prompt is: the attach client's pty (tmux's client alone runs on it, and every key the human types passes through
    it); the human's shells (the window "shell", `sandbox-ai shell`) only when asked for (EXCLUSIVE_SHELL_ENV). True
    when set."""
    try:
        ioctl(fd, termios.TIOCEXCL)
        return True
    except OSError:
        return False


def shells_exclusive(environ=None):
    """Whether the human's shells' ptys are made exclusive (EXCLUSIVE_SHELL_ENV is 1 in ENVIRON, default this process's)."""
    return (os.environ if environ is None else environ).get(EXCLUSIVE_SHELL_ENV) == "1"


def relay_terminal(connection, command):
    connection.settimeout(10)
    frames, buffer = [], b""
    try:
        # The first frame carries the window size; apply it before the client starts.
        while not frames:
            chunk = connection.recv(4096)
            if not chunk:
                break
            frames, buffer = read_frames(buffer + chunk)
    except OSError:
        frames = []
    if not frames:
        connection.close()
        return
    connection.settimeout(None)
    master, slave = os.openpty()
    exclusive_tty(slave)
    def resize(payload):
        if len(payload) == 4:
            rows, columns = struct.unpack("!HH", payload)
            fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
    pending = []
    for kind, payload in frames:
        if kind == b"r":
            resize(payload)
        else:
            pending.append(payload)
    try:
        # Session leader with the pty as controlling terminal, so SIGWINCH arrives.
        child = subprocess.Popen(command, stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
                                 preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
    except OSError:
        os.close(master)
        os.close(slave)
        connection.close()
        return
    os.close(slave)
    bursts = TerminalBursts()
    try:
        for payload in pending:
            os.write(master, payload)
        while True:
            # Output waits for the end of its burst; keys and resizes never wait.
            ready = wait_ready([connection, master], (), bursts.due())[0]  # (descriptors of any number)
            if master in ready:
                try:
                    data = os.read(master, 65536)
                except OSError:
                    data = b""  # EIO: the client exited
                if not data:
                    connection.sendall(bursts.finish())
                    break
                bursts.add(data)
            if bursts.due() == 0:
                out = bursts.take()
                if out:
                    connection.sendall(out)
            if connection in ready:
                data = connection.recv(65536)
                if not data:
                    break
                frames, buffer = read_frames(buffer + data)
                for kind, payload in frames:
                    if kind == b"r":
                        resize(payload)
                    else:
                        view = memoryview(payload)
                        while view:
                            view = view[os.write(master, view):]
    except OSError:
        pass
    finally:
        connection.close()
        os.close(master)
        if child.poll() is None:
            child.send_signal(signal.SIGHUP)
        child.wait()


# --- the sandbox's output on the human's terminal (security review SAI-08) -------------------------------------------
#
# `sandbox-ai attach` and `sandbox-ai shell` write what the sandbox sends to the terminal of the human, whose parser
# then acts on it: the namespaces do not isolate that parser. A terminal answers some sequences with text of its
# own, sent back as if typed (to the sandbox, while attached): its clipboard (OSC 52 "?"), its window's title (CSI 21
# t), its font and settings (OSC 50, DECRQSS, XTGETTCAP). Others reach beyond the screen: a string to the printer, a
# notification, a file "download" (OSC 1337), the working directory a new tab opens in (OSC 7), a hyperlink whose
# target is not what it shows (OSC 8), a moved or resized window. And DCS, APC, PM and SOS strings are parsers of
# their own (Sixel, Kitty graphics, tmux passthrough) with a history of faults. TerminalFilter stands between the
# two, on the side of the human: it parses the stream as a terminal would and passes on
#
# - text (valid UTF-8; never a C1 control character, raw or encoded), the usual C0 controls;
# - the cursor, colour, erase, scroll, mode and charset sequences an interface draws with (CSI and ESC sequences,
#   bounded, of a known shape);
# - colours set or reset (OSC 4, 10-12, 104, 110-112) and, only with "clipboard" (the desktop app's terminal, which
#   asks), a clipboard text SET (OSC 52: your terminal - or the desktop app - decides whether a program may; read never.
#   By default it is held back like the read and said at the end: what the sandbox puts on your clipboard is what you
#   paste into a shell next - security check 2026-12-13, F2);
# - unless "strict": the queries whose answer is numbers or the terminal's own name and version (the cursor's
#   position, device attributes, a mode's state, the window's size, a colour) - interfaces wait for them (crossterm
#   ends when the cursor's position does not come), and nothing of the human's is in them;
#
# and drops everything else: every other OSC, every DCS, APC, PM and SOS string to its end, the clipboard's and the
# title's query, the answerback (ENQ), printer and window operations, sequences too long, malformed or cut off.
# What is dropped never reaches the terminal, so it is in no state the stream left it in.
#
# SANDBOX_AI_TERMINAL_FILTER on the host chooses: unset or "on" (above), "clipboard" ("on" and a clipboard text set
# passes: for a terminal that asks or that you trust with it), "strict" (no query at all, no clipboard), or "off" (the
# bytes as they come: only for a terminal you trust with them). Output that goes to a file or a pipe is
# never changed (sandbox-ai shell NAME -- cat FILE > COPY): only a terminal is a parser.

TERMINAL_FILTER_ENV = "SANDBOX_AI_TERMINAL_FILTER"
TERMINAL_FILTERS = ("on", "clipboard", "strict", "off")
FILTER_CSI_LIMIT = 256       # bytes of one CSI sequence (parameters and all)
FILTER_OSC_LIMIT = 1 << 20   # bytes of one OSC string that may pass (a clipboard text as base64)
# Text: runs of the C0 controls a screen needs (BEL BS HT LF VT FF CR SO SI), printable ASCII, DEL and well-formed
# UTF-8 - but never U+0080-U+009F (C2 80-9F: the C1 controls, which some terminals take as CSI, OSC, DCS ... too).
FILTER_TEXT = LazyRegex(rb"(?:[\x07-\x0f\x20-\x7f]|\xc2[\xa0-\xbf]|[\xc3-\xdf][\x80-\xbf]|\xe0[\xa0-\xbf][\x80-\xbf]"
                         rb"|[\xe1-\xec\xee\xef][\x80-\xbf]{2}|\xed[\x80-\x9f][\x80-\xbf]|\xf0[\x90-\xbf][\x80-\xbf]{2}"
                         rb"|[\xf1-\xf3][\x80-\xbf]{3}|\xf4[\x80-\x8f][\x80-\xbf]{2})+")
FILTER_CSI = LazyRegex(rb"\x1b\[([\x30-\x3f]*)([\x20-\x2f]*)([\x40-\x7e])")
FILTER_CSI_OPEN = LazyRegex(rb"\x1b\[[\x30-\x3f]*[\x20-\x2f]*")
FILTER_CSI_SKIP = LazyRegex(rb"[\x20-\x3f]*")
FILTER_CSI_PARAMS = LazyRegex(rb"([<=>?]?)([0-9;:]*)")
FILTER_ESC = LazyRegex(rb"\x1b([\x20-\x2f]+)([\x30-\x7e])")
FILTER_ESC_OPEN = LazyRegex(rb"\x1b[\x20-\x2f]+")
FILTER_STRING_END = LazyRegex(rb"[\x07\x18\x1a\x1b]")
FILTER_OSC_TEXT = LazyRegex(rb"[\x20-\x7e]*")
FILTER_CLIPBOARD = LazyRegex(rb"[a-z0-7]{0,16};[A-Za-z0-9+/=]*")
# ESC with one intermediate: a character set's designation (ESC ( B ...) and the DEC line and screen tests (ESC # 8).
# Never ESC SP (8-bit controls on: S8C1T) nor ESC % (leave UTF-8: raw C1 bytes would be controls again).
FILTER_ESC_INTERMEDIATES = b"()*+-./#"
# ESC and one byte, what an interface draws with: save and restore the cursor (7, 8), the keypad's modes (=, >), index,
# next line, tab set, reverse index (D, E, H, M), single shifts (N, O) and the full reset (c: `tput reset`).
FILTER_ESC_FINALS = b"78=>DEHMNOc"
# CSI with intermediates, as (intermediates + final): cursor style, soft reset, conformance level, the rectangle
# operations, the SGR and colour stacks, columns and shifts. Everything else of that shape is a report or unknown.
FILTER_CSI_INTERMEDIATE = frozenset({b" q", b'"q', b"!p", b'"p', b"$r", b"$t", b"$v", b"$x", b"$z", b"${", b"$}",
                                     b"$~", b"$|", b"*x", b"*|", b" @", b" A", b"'}", b"'~", b"#{", b"#}", b"#p",
                                     b"#q", b"#P", b"#Q"})
FILTER_WINDOW_STACK = (22, 23)                      # CSI Ps t: the title's stack (nothing is reported)
FILTER_WINDOW_SIZES = (11, 13, 14, 15, 16, 18, 19)  # ... reports of numbers only: state, position, sizes
FILTER_OSC_COLOURS = (4, 10, 11, 12)                # set (a query: "?" where the colour goes)
FILTER_OSC_RESETS = (104, 110, 111, 112)


class TerminalFilter:
    """What of the sandbox's output reaches the human's terminal (above): feed(DATA) is what to write for it. STRICT:
    no query passes and no clipboard text. `dropped` counts what was held back, by kind (for a note and the tests)."""

    def __init__(self, strict=False, clipboard=False):
        self.strict, self.clipboard = strict, clipboard and not strict
        self.pending = b""           # the start of a sequence or character whose end has not come
        self.string = None           # "osc" (kept in `held`) or "drop" (DCS, APC, PM, SOS) while a string is open
        self.held = bytearray()
        self.escape = False          # the last byte of a string so far was ESC (ESC \ ends it)
        self.skipping = False        # inside a CSI sequence too long to keep
        self.dropped = collections.Counter()

    def csi(self, params, intermediates, final):
        """"pass", "query" (a report of numbers or the terminal's own name: passes unless strict) or a reason it is
        dropped, for a CSI sequence of this shape."""
        shape = FILTER_CSI_PARAMS.fullmatch(params)
        if shape is None:
            return "malformed"
        prefix, numbers = shape.groups()
        if intermediates:
            if intermediates == b"$" and final == b"p" and prefix in (b"", b"?"):
                return "query"  # DECRQM: a mode's state
            return "pass" if not prefix and intermediates + final in FILTER_CSI_INTERMEDIATE else "report"
        if prefix == b"?":
            return "pass" if final in b"hlJKrs" else "query" if final in b"nu" else "report"
        if prefix == b">":
            return "pass" if final in b"mu" else "query" if final in b"cq" else "report"
        if prefix:
            return "pass" if final == b"u" else "report"
        if final in b"cn":
            return "query"  # device attributes, the device's status, the cursor's position
        if final in b"xiy":
            return "report"  # DECREQTPARM, the printer (media copy), DECTST
        if final == b"t":
            first = numbers.split(b";", 1)[0].split(b":", 1)[0]
            operation = int(first) if first.isdigit() and len(first) <= 3 else 0
            return "pass" if operation in FILTER_WINDOW_STACK else "query" if operation in FILTER_WINDOW_SIZES \
                else "window"
        return "pass"

    def osc(self, text):
        """"pass", "query" or a reason it is dropped, for the OSC string TEXT (without its introducer and end)."""
        if FILTER_OSC_TEXT.fullmatch(text) is None:
            return "osc"
        code, _, rest = text.partition(b";")
        number = int(code) if code.isdigit() and len(code) <= 5 else -1
        if number == 52:
            if rest.endswith(b";?") or rest == b"?":
                return "clipboard read"
            if self.strict or FILTER_CLIPBOARD.fullmatch(rest) is None:
                return "clipboard"
            return "pass" if self.clipboard else "clipboard write"
        if number in FILTER_OSC_COLOURS:
            return "osc" if not rest else "query" if b"?" in rest else "pass"
        if number in FILTER_OSC_RESETS:
            return "pass" if b"?" not in rest else "osc"
        return "osc"

    def verdict(self, verdict):
        """Whether a sequence with this VERDICT passes; counted when not."""
        if verdict == "pass" or verdict == "query" and not self.strict:
            return True
        self.dropped[verdict] += 1
        return False

    def feed(self, data):
        data = self.pending + bytes(data)
        self.pending = b""
        out, position, end = [], 0, len(data)
        while position < end:
            if self.string is not None:
                position = self.in_string(data, position, out)
                continue
            if self.skipping:  # the rest of a CSI sequence too long: to its final byte
                position = FILTER_CSI_SKIP.match(data, position).end()
                if position < end:
                    self.skipping = False
                    position += 0x40 <= data[position] <= 0x7e
                continue
            text = FILTER_TEXT.match(data, position)
            if text is not None:
                out.append(text.group())
                position = text.end()
                continue
            byte = data[position]
            if byte == 0x1b:
                position = self.escape_at(data, position, out)
                if position is None:
                    break  # (its end has not come: kept in pending)
            elif byte >= 0xc2 and self.cut_character(data, position):
                self.pending = data[position:]
                break
            else:
                # A control that is not passed on (ENQ: the answerback; NUL), a C1 control (encoded: both its bytes),
                # a byte that is no UTF-8.
                encoded_c1 = byte == 0xc2 and position + 1 < end and 0x80 <= data[position + 1] <= 0x9f
                self.dropped["control" if byte < 0x20 or encoded_c1 else "bytes"] += 1
                position += 2 if encoded_c1 else 1
        return b"".join(out)

    @staticmethod
    def cut_character(data, position):
        """The bytes from POSITION to DATA's end are the start of one UTF-8 character whose rest has not come."""
        lead = data[position]
        need = 2 if lead < 0xe0 else 3 if lead < 0xf0 else 4 if lead < 0xf5 else 0
        return len(data) - position < need and all(0x80 <= byte <= 0xbf for byte in data[position + 1:])

    def escape_at(self, data, position, out):
        """The escape sequence at POSITION: passed on (to OUT) or dropped; where the stream goes on, or None when the
        sequence is not complete yet (kept in pending)."""
        end = len(data)
        if position + 1 >= end:
            self.pending = data[position:]
            return None
        kind = data[position + 1]
        if kind == 0x5b:  # CSI
            found = FILTER_CSI.match(data, position)
            if found is not None:
                if found.end() - position > FILTER_CSI_LIMIT:
                    self.dropped["too long"] += 1
                elif self.verdict(self.csi(*found.groups())):
                    out.append(found.group())
                return found.end()
            reached = FILTER_CSI_OPEN.match(data, position).end()
            if reached < end:  # a byte no CSI sequence holds: the sequence is dropped, the byte is read on its own
                self.dropped["malformed"] += 1
                return reached
            if end - position > FILTER_CSI_LIMIT:
                self.dropped["too long"] += 1
                self.skipping = True
                return end
            self.pending = data[position:]
            return None
        if kind == 0x5d:  # OSC: kept to its end, then judged
            self.string, self.held, self.escape = "osc", bytearray(), False
            return position + 2
        if kind in b"PX^_k":  # DCS, SOS, PM, APC and screen's and tmux's title (ESC k): dropped to their end
            self.string, self.escape = "drop", False
            self.dropped["string"] += 1
            return position + 2
        if 0x20 <= kind <= 0x2f:
            found = FILTER_ESC.match(data, position)
            if found is not None:
                if len(found.group(1)) == 1 and found.group(1) in FILTER_ESC_INTERMEDIATES:
                    out.append(found.group())
                else:
                    self.dropped["escape"] += 1
                return found.end()
            reached = FILTER_ESC_OPEN.match(data, position).end()
            if reached < end or end - position > 8:
                self.dropped["malformed"] += 1
                return reached
            self.pending = data[position:]
            return None
        if 0x30 <= kind <= 0x7e:
            if kind in FILTER_ESC_FINALS:
                out.append(data[position:position + 2])
            else:  # DECID (a report), a string's end without a string, locking shifts, whatever else there is
                self.dropped["escape"] += 1
            return position + 2
        self.dropped["malformed"] += 1  # ESC and a control, or a byte that is none of a sequence: the ESC is dropped
        return position + 1

    def in_string(self, data, position, out):
        """Inside an OSC, DCS, APC, PM or SOS string: on to its end (BEL for an OSC, ESC \\ for all) or to what ends
        it without one (CAN, SUB, another escape sequence). An OSC complete and allowed is passed on then."""
        end = len(data)
        if self.escape:
            self.escape = False
            if data[position] == 0x5c:
                self.string_ended(out, True)
                return position + 1
            self.string_ended(out, False)
            self.pending = b""
            return self.resume_escape(data, position, out)
        found = FILTER_STRING_END.search(data, position)
        stop = found.start() if found is not None else end
        if self.string == "osc" and self.held is not None:
            if len(self.held) + stop - position > FILTER_OSC_LIMIT:
                self.held = None  # too long to pass: dropped to its end
                self.dropped["too long"] += 1
            else:
                self.held += data[position:stop]
        if found is None:
            return end
        byte = data[stop]
        if byte == 0x1b:
            self.escape = True
        elif byte == 0x07 and self.string == "drop":
            pass  # (BEL ends an OSC only)
        else:
            self.string_ended(out, byte == 0x07)
        return stop + 1

    def resume_escape(self, data, position, out):
        """An ESC inside a string was followed by something else than a backslash: the string is over, and that ESC
        with what follows (DATA from POSITION) is a sequence of its own."""
        rest = b"\x1b" + data[position:]
        reached = self.escape_at(rest, 0, out)
        if reached is None:
            return len(data)  # (pending holds the ESC and what came of the sequence)
        return position + reached - 1

    def string_ended(self, out, terminated):
        kind, held = self.string, self.held
        self.string, self.held = None, bytearray()
        if kind != "osc":
            return
        if held is None:
            return
        if not terminated:
            self.dropped["malformed"] += 1
        elif self.verdict(self.osc(bytes(held))):
            out.append(b"\x1b]" + bytes(held) + b"\x1b\\")


def terminal_filter(fd, environ=None):
    """The filter of what the sandbox writes to the descriptor FD of the human's side (TerminalFilter), or None: FD is
    no terminal (a file or a pipe takes the bytes as they are), or SANDBOX_AI_TERMINAL_FILTER is off. A value that is
    none of TERMINAL_FILTERS counts as "strict": a mistyped choice never opens more than was meant."""
    choice = ((os.environ if environ is None else environ).get(TERMINAL_FILTER_ENV) or "on").strip().lower()
    if choice == "off":
        return None
    try:
        if not os.isatty(fd):
            return None
    except (OSError, ValueError, TypeError):
        return None
    return TerminalFilter(strict=choice not in ("on", "clipboard"), clipboard=choice == "clipboard")


def filter_note(filters):
    """The lines (or None) for the human after an attach or a shell: the sandbox asked their terminal for its clipboard,
    or tried to set it, and how often - not passed on, but worth knowing."""
    screens = [screen for screen in filters if screen is not None]
    asked = sum(screen.dropped.get("clipboard read", 0) for screen in screens)
    sets = sum(screen.dropped.get("clipboard write", 0) for screen in screens)  # (strict: the human chose, no word)
    lines = []
    if asked:
        lines.append(f"agent-sandbox: the sandbox asked your terminal for the clipboard's text {asked} time"
                     f"{'s' if asked != 1 else ''} (OSC 52); the request was not passed on")
    if sets:
        lines.append(f"agent-sandbox: the sandbox tried to put text on your clipboard {sets} time"
                     f"{'s' if sets != 1 else ''} (OSC 52); it was not passed on ({TERMINAL_FILTER_ENV}=clipboard "
                     "lets it through)")
    return "\n".join(lines) or None


def attach_frame(kind, payload):
    """Host-to-sandbox terminal frame: b"d" input bytes or b"r" (rows, columns)."""
    return kind + struct.pack("!I", len(payload)) + payload


def connect_relay(client, socket_path):
    """Connect CLIENT to the terminal relay's SOCKET_PATH. The directory is writable from the sandbox: a symlink
    there could point at another socket of the user (on the host; in the container, the supervisor's) and receive
    the keystrokes. Opened without following one, checked to be a socket of this user, connected through it."""
    fd = os.open(socket_path, os.O_PATH | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
            raise OSError(errno.EPERM, "not a socket owned by you")
        client.connect(f"/proc/self/fd/{fd}")
    finally:
        os.close(fd)


def attach_probe(socket_path):
    """--internal-attach-probe (macOS: through podman exec): 0 while the terminal relay accepts, else 1."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(2)
        try:
            connect_relay(client, socket_path)
        except OSError:
            return 1
    return 0


ATTACH_SAID = 4096
# --internal-attach-client's exit status when nothing answers on the relay's socket (macOS: the host's attach says why,
# attach_machine; the relay's errno is never the message).
ATTACH_UNREACHABLE = 3


class RelayUnreachable(RuntimeError):
    """The terminal relay's socket refused the attach (ECONNREFUSED: it is there, nobody listens - the sandbox has
    ended) or is gone; ERRNO says which. The host's attach says what became of the session (sessions.relay_gone)."""

    def __init__(self, text, errno_):
        super().__init__(text)
        self.relay_errno = errno_


def attach_client(socket_path, stdin=0, stdout=1, said=None):
    """The client of an attach: a dumb byte pipe. Nothing from the sandbox is executed. It runs on the host (Linux),
    or, on macOS, in the container (--internal-attach-client through `podman exec`: the socket is in podman
    machine's VM, and a Unix socket does not cross its shared folders). SAID (a bytearray): gets the last
    ATTACH_SAID bytes received (tmux's last words: "no sessions" when the session it attaches to is gone). What is
    written to a terminal passes TerminalFilter first (terminal_filter)."""
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connect_relay(client, socket_path)
    except OSError as exc:
        client.close()
        raise RelayUnreachable(f"Session terminal relay not reachable: {socket_path}: {exc}", exc.errno) from None
    interactive = os.isatty(stdin)
    def send_size():
        size = os.get_terminal_size(stdin) if interactive else os.terminal_size((80, 24))
        client.sendall(attach_frame(b"r", struct.pack("!HH", size.lines, size.columns)))
    try:
        send_size()
        gone = False
    except (ConnectionResetError, BrokenPipeError):
        # The relay said its last words and went (the agent ended at once) before the window size: what it said is
        # still shown and kept (SAID: tmux's "no sessions"), nothing is sent.
        gone = True
    # The SIGWINCH handler only wakes the loop: a frame sent from the handler could land
    # inside a partially sent input frame and corrupt the stream.
    wake_read, wake_write = os.pipe()
    os.set_blocking(wake_write, False)
    def resized(*_):
        try:
            os.write(wake_write, b"r")
        except BlockingIOError:
            pass
    saved = termios.tcgetattr(stdin) if interactive else None
    previous = signal.signal(signal.SIGWINCH, resized) if interactive else None
    if interactive:
        import tty
        tty.setraw(stdin)
    sources = [client] if gone else [stdin, client, wake_read]
    screen = terminal_filter(stdout)
    try:
        while True:
            ready, _, _ = select.select(sources, [], [])
            if wake_read in ready:
                os.read(wake_read, 4096)
                send_size()
            if stdin in ready:
                data = os.read(stdin, 65536)
                if data:
                    client.sendall(attach_frame(b"d", data))
                else:
                    sources = [client, wake_read]
            if client in ready:
                data = client.recv(65536)
                if not data:
                    break
                if said is not None:
                    said += data
                    del said[:-ATTACH_SAID]
                view = memoryview(screen.feed(data) if screen is not None else data)
                while view:
                    view = view[os.write(stdout, view):]
    except (ConnectionResetError, BrokenPipeError):
        pass  # the relay went (the agent ended) while keys were still being sent: the end of the attach, as EOF is
    finally:
        if interactive:
            termios.tcsetattr(stdin, termios.TCSADRAIN, saved)
            signal.signal(signal.SIGWINCH, previous)
            # Drop terminal answers to queries the sandbox sent just before it closed,
            # so they do not reach the host shell as typed input.
            termios.tcflush(stdin, termios.TCIFLUSH)
        os.close(wake_read)
        os.close(wake_write)
        note = filter_note([screen])
        if note:
            print(note, file=sys.stderr)
        client.close()
    return 0


# --- sandbox-ai shell --------------------------------------------------------------------------------------------
#
# One more shell of the human (or one command) in a running sandbox. Its relay is started beside the attach relay, by
# the guard, inside Firejail (tmux_command), so what it starts has exactly what the agent's own "shell" window has:
# the same user, firewall, connection proxy and CA, environment, capabilities (none), seccomp filter and mounts -
# nothing of the host, no secret the agent does not have. The host's side is a client of frames, as attach_client:
# only bytes and one exit status cross; nothing from the sandbox is executed there.
#
# Frames (attach_frame's form), client to relay: b"c" the request (JSON {"argv", "tty", "term"}) first, b"r" the
# window size, b"d" input, b"e" the end of the input. Relay to client: b"o" output, b"E" error output (without a
# tty), b"x" the exit status (!i), last.

SHELL_FRAME_LIMIT = 1 << 20  # bytes of one frame either way; a larger one ends the connection
SHELL_REQUEST_LIMIT = 256 << 10  # bytes of the request (the command line)
SHELL_TERM = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}")
SHELL_KILL_GRACE = 5  # seconds the shell's processes have after a SIGHUP (the client went) before SIGKILL
SHELL_CWD = "/work"
SHELL_NO_STATUS = 255  # the client's exit status when the relay ended without one (as ssh's for a lost connection)
# --internal-shell-client's exit status when nothing answers on the shell relay's socket (macOS: the host looks
# whether the relay still accepts - a command's own 254 then stays its status - and says what became of the session)
SHELL_UNREACHABLE = 254
# Bytes of input the relay holds for a command that does not read it yet (and the client for a relay that does not
# take it yet): beyond that the relay reads no more from the client, whose input then waits on its side. Without the
# bound, `yes | sandbox-ai shell NAME -n -- sleep 60` grew the relay inside the sandbox until its memory limit.
SHELL_PENDING_LIMIT = 1 << 20


def hung_up(connection):
    """The other end of CONNECTION (a socket this side does not read now) has closed it."""
    poller = select.poll()
    poller.register(connection, getattr(select, "POLLRDHUP", 0x2000) | select.POLLHUP | select.POLLERR)
    try:
        return any(events & (getattr(select, "POLLRDHUP", 0x2000) | select.POLLHUP | select.POLLERR)
                   for _, events in poller.poll(0))
    except OSError:
        return True


def frames_within(buffer, limit=SHELL_FRAME_LIMIT):
    """The complete frames of BUFFER and its remainder (read_frames); a ValueError when the next frame says it is
    larger than LIMIT: nothing is buffered without bound for a peer that announces gigabytes."""
    frames, rest = read_frames(buffer)
    if len(rest) >= 5 and struct.unpack("!I", rest[1:5])[0] > limit:
        raise ValueError(f"a frame larger than {limit} bytes")
    return frames, rest


def shell_request(payload):
    """(argv, tty, term) of a shell request's JSON PAYLOAD, checked (a ValueError otherwise). ARGV: [] for a shell;
    TERM: the client's terminal type when it is a plain name, else None."""
    if len(payload) > SHELL_REQUEST_LIMIT:
        raise ValueError("the request is too large")
    data = json.loads(payload.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("the request is no JSON object")
    argv = data.get("argv") if data.get("argv") is not None else []
    if not isinstance(argv, list) or not all(isinstance(word, str) and "\0" not in word for word in argv):
        raise ValueError("argv is a list of strings without NUL")
    if not isinstance(data.get("tty"), bool):
        raise ValueError("tty is true or false")
    term = data.get("term")
    return argv, data["tty"], term if isinstance(term, str) and SHELL_TERM.fullmatch(term) else None


def read_available(fd):
    """Bytes read from FD; b"" when none are there now; None at its end (EIO: a pty whose other side closed)."""
    try:
        data = os.read(fd, 65536)
    except BlockingIOError:
        return b""
    except OSError:
        return None
    return data or None


def end_process_group(child, grace=SHELL_KILL_GRACE):
    """CHILD (a session leader) and what it started in its process group: SIGHUP, then SIGKILL after GRACE seconds."""
    for sent in (signal.SIGHUP, signal.SIGKILL):
        with contextlib.suppress(OSError):
            os.killpg(child.pid, sent)
        try:
            child.wait(grace if sent == signal.SIGHUP else None)
            return
        except subprocess.TimeoutExpired:
            continue


def relay_shell(connection, cwd=SHELL_CWD):
    """Inside the sandbox: the one shell request of CONNECTION - its command (bash without one) on a pty of its own,
    or on pipes without a tty - in CWD with this relay's environment (the agent's: the relay runs where the agent's
    tmux windows do) until it ends; then its exit status. The client gone, the command's process group ends."""
    connection.settimeout(10)
    frames, buffer = [], b""
    try:
        while not frames:
            chunk = connection.recv(65536)
            if not chunk:
                raise ValueError("no request")
            frames, buffer = frames_within(buffer + chunk)
        if frames[0][0] != b"c":
            raise ValueError("the first frame is not the request")
        argv, tty, term = shell_request(frames[0][1])
    except (OSError, ValueError, UnicodeDecodeError):
        connection.close()
        return
    connection.settimeout(None)
    frames = frames[1:]

    def send(kind, payload):
        connection.sendall(attach_frame(kind, payload))

    env = dict(os.environ)
    if tty and term:
        env["TERM"] = term
    command = argv or ["bash"]
    master = slave = None
    try:
        if tty:
            master, slave = os.openpty()
            if shells_exclusive():
                exclusive_tty(slave)
            # Session leader with the pty as controlling terminal, so SIGWINCH and Ctrl-C arrive.
            child = subprocess.Popen(command, stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
                                     cwd=cwd if os.path.isdir(cwd) else None, env=env,
                                     preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        else:
            child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     start_new_session=True, cwd=cwd if os.path.isdir(cwd) else None, env=env)
    except OSError as exc:
        if master is not None:
            os.close(master)
        with contextlib.suppress(OSError):
            said = f"sandbox-ai shell: {command[0]}: {exc.strerror or exc}" + ("\r\n" if tty else "\n")
            send(b"o" if tty else b"E", said.encode("utf-8", "replace"))
            send(b"x", struct.pack("!i", 127 if isinstance(exc, FileNotFoundError) else 126))
        connection.close()
        return
    finally:
        if slave is not None:
            os.close(slave)
    if tty:
        outputs, stdin_fd = {master: b"o"}, master
    else:
        outputs = {child.stdout.fileno(): b"o", child.stderr.fileno(): b"E"}
        stdin_fd = child.stdin.fileno()
    for fd in {*outputs, stdin_fd}:
        os.set_blocking(fd, False)
    pending, state = bytearray(), {"input ended": False}

    def take(frames_):
        for kind, payload in frames_:
            if kind == b"r" and tty and len(payload) == 4:
                rows, columns = struct.unpack("!HH", payload)
                with contextlib.suppress(OSError):
                    fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
            elif kind == b"d" and not state["input ended"]:
                pending.extend(payload)
            elif kind == b"e":
                state["input ended"] = True

    def pump(fds):
        for fd in fds:
            data = read_available(fd)
            if data is None:
                del outputs[fd]
            elif data:
                send(outputs[fd], data)

    client_gone = False
    try:
        take(frames)
        while True:
            if not tty and stdin_fd is not None and state["input ended"] and not pending:
                child.stdin.close()  # the command reads to its end
                stdin_fd = None
            writers = [stdin_fd] if pending and stdin_fd is not None else []
            # Input the command has not read yet is held up to SHELL_PENDING_LIMIT; beyond it the client's waits on
            # its side (the connection is not read meanwhile, but its end is still seen).
            taking = len(pending) < SHELL_PENDING_LIMIT or stdin_fd is None
            if not taking and hung_up(connection):
                client_gone = True
                break
            readable, writable = wait_ready([connection, *outputs] if taking else list(outputs), writers, 0.2)
            if writable:
                try:
                    del pending[:os.write(stdin_fd, pending)]
                except BlockingIOError:
                    pass
                except OSError:  # the command does not read any more (EPIPE)
                    pending.clear()
            pump([fd for fd in readable if fd in outputs])
            if connection in readable:
                chunk = connection.recv(65536)
                if not chunk:
                    client_gone = True
                    break
                frames, buffer = frames_within(buffer + chunk)
                take(frames)
            if child.poll() is not None:
                # What it wrote just before it ended; a process it left behind with the same output is not waited for.
                deadline = time.monotonic() + 2
                while outputs and time.monotonic() < deadline:
                    readable = wait_ready(list(outputs), (), 0.05)[0]
                    if not readable:
                        break
                    pump(readable)
                status = child.returncode
                send(b"x", struct.pack("!i", status if status >= 0 else 128 - status))
                break
    except (OSError, ValueError):
        client_gone = True
    finally:
        if child.poll() is None:
            if client_gone:
                end_process_group(child)
            else:
                child.wait()
        for stream in (child.stdin, child.stdout, child.stderr):
            if stream is not None:
                with contextlib.suppress(OSError):
                    stream.close()
        if master is not None:
            os.close(master)
        connection.close()


def shell_relay(socket_path, cwd=SHELL_CWD):
    """--internal-shell-relay: inside the sandbox, beside the attach relay: one shell (relay_shell) per connection."""
    not_dumpable()
    return serve_relay(socket_path, relay_shell, cwd, at_once=RELAY_AT_ONCE["shell"])


def write_all(fd, data):
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def shell_client(socket_path, argv=(), tty=False, stdin=0, stdout=1, stderr=2, watch=None):
    """The client of `sandbox-ai shell`: ARGV (a shell without) run by the shell relay at SOCKET_PATH, on a pty there
    when TTY, else on pipes (output and error output apart, input to its end). A pipe of frames: nothing from the
    sandbox is executed. Runs on the host (Linux) or in the container (macOS: --internal-shell-client through podman
    exec). The command's exit status (0-255); SHELL_NO_STATUS when the relay ended without one. WATCH: called every
    second while it waits, what it returns (a line, or None) said once on STDERR when it changes (a session paused
    under the shell: its relay is frozen, and the terminal would wait without a word). What the command writes passes
    TerminalFilter where STDOUT or STDERR is a terminal (terminal_filter); a file or a pipe gets its bytes unchanged."""
    request = json.dumps({"argv": [str(word) for word in argv], "tty": bool(tty),
                          "term": os.environ.get("TERM", "")}).encode()
    if len(request) > SHELL_REQUEST_LIMIT:  # (the relay would close the connection without a word)
        raise RuntimeError(f"the command line is {len(request)} bytes as the shell's request; a shell takes at most "
                           f"{SHELL_REQUEST_LIMIT} bytes: give long input on its standard input (sandbox-ai shell "
                           "NAME -n -- COMMAND < FILE), or put it into a file in the workspace")
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connect_relay(client, socket_path)
    except OSError as exc:
        client.close()
        raise RelayUnreachable(f"Sandbox shell relay not reachable: {socket_path}: {exc}", exc.errno) from None
    interactive = bool(tty) and os.isatty(stdin)
    wake_read, wake_write = os.pipe()
    os.set_blocking(wake_write, False)

    # Frames for the relay wait here and leave as the relay takes them (never a blocking send: a relay that holds
    # back the input of a command that does not read it must still be read from, or both would wait on each other);
    # input is read only while less than SHELL_PENDING_LIMIT waits.
    outgoing = bytearray()

    def send_size():
        size = os.get_terminal_size(stdin) if interactive else os.terminal_size((80, 24))
        outgoing.extend(attach_frame(b"r", struct.pack("!HH", size.lines, size.columns)))

    def resized(*_):  # only wakes the loop (attach_client: a frame sent from here could split another)
        try:
            os.write(wake_write, b"r")
        except BlockingIOError:
            pass
    saved = previous = None
    status, buffer = None, b""
    sources, sending = [stdin, client, wake_read], True
    screens = {b"o": terminal_filter(stdout), b"E": terminal_filter(stderr)}
    watched = [None]
    try:
        client.sendall(attach_frame(b"c", request))
        if tty:
            send_size()
        if interactive:
            import tty as tty_module
            saved = termios.tcgetattr(stdin)
            previous = signal.signal(signal.SIGWINCH, resized)
            tty_module.setraw(stdin)
        while status is None:
            readers = [fd for fd in sources if fd != stdin or len(outgoing) < SHELL_PENDING_LIMIT]
            ready, writable, _ = select.select(readers, [client] if outgoing and sending else [], [],
                                               1.0 if watch is not None else None)
            if watch is not None:
                said = watch()
                if said != watched[0]:
                    if said:
                        with contextlib.suppress(OSError):
                            write_all(stderr, (said + ("\r\n" if interactive else "\n")).encode("utf-8", "replace"))
                    watched[0] = said
            try:
                if writable:
                    try:
                        del outgoing[:client.send(outgoing, socket.MSG_DONTWAIT)]
                    except (BlockingIOError, InterruptedError):
                        pass
                if wake_read in ready:
                    os.read(wake_read, 4096)
                    if tty:
                        send_size()
                if stdin in ready:
                    data = os.read(stdin, 65536)
                    if data:
                        outgoing.extend(attach_frame(b"d", data))
                    else:
                        outgoing.extend(attach_frame(b"e", b""))
                        sources = [client, wake_read]
            except (BrokenPipeError, ConnectionResetError):
                # The relay has stopped reading (the command ended): what it sent before is still read, with the
                # exit status; nothing more is sent.
                sources, sending = [client], False
                outgoing.clear()
                ready = [client]
            if client in ready:
                data = client.recv(65536)
                if not data:
                    break
                frames, buffer = frames_within(buffer + data)
                for kind, payload in frames:
                    if screens.get(kind) is not None:
                        payload = screens[kind].feed(payload)
                    try:
                        if kind == b"o":
                            write_all(stdout, payload)
                        elif kind == b"E":
                            write_all(stderr, payload)
                    except BrokenPipeError:
                        # Our output was closed (| head): the command ends with the connection, as with SIGPIPE.
                        status = 128 + signal.SIGPIPE
                        break
                    if kind == b"x" and len(payload) == 4:
                        status = struct.unpack("!i", payload)[0]
    except (ConnectionResetError, BrokenPipeError, ValueError):
        pass  # the relay went, or sent what is no frame: the end, without a status
    except KeyboardInterrupt:  # Ctrl-C without a tty: the command ends with the connection
        status = 128 + signal.SIGINT
    finally:
        if saved is not None:
            termios.tcsetattr(stdin, termios.TCSADRAIN, saved)
            # Drop terminal answers to queries the sandbox sent just before it closed (attach_client).
            termios.tcflush(stdin, termios.TCIFLUSH)
        if previous is not None:
            signal.signal(signal.SIGWINCH, previous)
        os.close(wake_read)
        os.close(wake_write)
        client.close()
        note = filter_note(screens.values())
        if note:
            with contextlib.suppress(OSError):
                write_all(stderr, (note + "\n").encode())
    return SHELL_NO_STATUS if status is None else max(0, min(255, status))


def shortened(value, budget=None):
    """VALUE with strings cut to 500 characters and at most 200 items in all, for the tool-call log."""
    budget = budget if budget is not None else [200]
    if budget[0] <= 0:
        return "..."
    budget[0] -= 1
    if isinstance(value, str):
        return value[:500] + ("..." if len(value) > 500 else "")
    if isinstance(value, dict):
        return {str(k)[:200]: shortened(v, budget) for k, v in list(value.items())[:200]}
    if isinstance(value, list):
        return [shortened(v, budget) for v in value[:200]]
    return value


FULL_ARGUMENTS_LIMIT = AGENT_HELPERS.FULL_ARGUMENTS_LIMIT  # bytes of a tool call's arguments a question shows in full
FULL_ARGUMENTS_MARGIN = AGENT_HELPERS.FULL_ARGUMENTS_MARGIN
LONE_SURROGATE = AGENT_HELPERS.LONE_SURROGATE
arguments_window = AGENT_HELPERS.arguments_window  # what the agent's hook sends of its call (hook_client)


def window_cut(window, size, limit=FULL_ARGUMENTS_LIMIT, values=()):
    """(text, more) of a call's arguments from their WINDOW and whole SIZE (arguments_window): credentials redacted
    (redact_text) and VALUES (the run's secrets) as [redacted], before the cut, so that one across it is redacted
    whole; at most LIMIT bytes of it, and MORE: how many bytes beyond those the call carries (0: TEXT is all of it)."""
    text = redact_text(window)
    for value in values:
        text = text.replace(value, "[redacted]")
    shown = text.encode()
    rest = max(0, size - len(window.encode()))
    if not rest and len(shown) <= limit:
        return shown.decode(), 0
    kept = shown[:limit].decode("utf-8", "ignore")
    return kept, len(shown) - len(kept.encode()) + rest


def window_shown(window, size, limit=FULL_ARGUMENTS_LIMIT, values=()):
    """The text a question's details show of a call's arguments (window_cut): at most LIMIT bytes, and beyond that a
    line "... truncated: N more bytes", never cut silently. (A call that does not fit is not asked: too_large.)"""
    return marked(*window_cut(window, size, limit, values))


def marked(kept, more):
    """KEPT, the text shown of a call's arguments, and a line that says the MORE bytes it leaves out (never cut
    silently)."""
    if not more:
        return kept
    return f"{kept}\n... truncated: {more} more bytes (the call carries them all; shown are the first " \
           f"{len(kept.encode())})"


def too_large_refusal(more, limit=FULL_ARGUMENTS_LIMIT):
    """Why a call whose arguments are MORE bytes over the LIMIT a question shows in full is refused without a question:
    the human would allow what they never saw (its tail, where a command may do what its start does not say)."""
    return (f"its arguments are {more} bytes more than the {limit >> 10} KiB a question shows in full: refused without "
            "asking, as nobody can approve what they cannot read. Make the call smaller (e.g. write a file in parts), "
            "or have the human allow it by a rule (decision allow) or allow this tool for the run")


def full_arguments(arguments, limit=FULL_ARGUMENTS_LIMIT, values=()):
    """ARGUMENTS of a tool call as a question's details show them to the human: pretty-printed JSON of exactly the
    value the call passes on (the relay forwards the message re-encoded from this same value, so the text parses to
    what the server gets), credentials redacted (redact_text) and VALUES too, at most LIMIT bytes of UTF-8. Beyond
    that it ends with a line "... truncated: N more bytes", never cut silently. A lone surrogate (JSON allows
    "\\ud800") is kept as its escape."""
    return window_shown(*arguments_window(arguments, limit), limit, values)


MCP_LINE_LIMIT = 64 << 20  # one JSON-RPC message from the client
MCP_INSTANCE_LIMIT = 16  # server instances (connections) at once
MCP_EOF_GRACE = 10  # seconds an instance has to exit once its input ended, before it is terminated
MCP_PENDING_LIMIT = 1000  # requests of one connection the server has not answered yet
# What a call open while the human changes the server's limits or folders for the run is answered (McpRelay.switch).
MCP_SWITCHED = ("the human restarted it for this sandbox with other limits or folders (sandbox-ai mcp change): call it "
                "again - the agent's next connection reaches the new one")
MCP_CONNECT_SECONDS = 5  # how long a relay waits for a running server to take a connection (its backlog full)
MCP_PROBE_SECONDS = 5  # how long a relay waits for a server's lists (its capabilities: McpConnection.handshake)
MCP_WHY_SECONDS = 8.0  # how long an early end waits for the server's process to exit, to say why it ended
MCP_REFUSE_SECONDS = 10  # how long a connection that gets no server waits for the request it is answered on
MCP_REFUSING = 4  # such connections answered at once (more are closed without a word)


def mcp_show_hint(name):
    """"the human sees more: sandbox-ai mcp show NAME" - what an agent tells its human when its server failed (it
    sees no host log; the human does). NAME: the server's name (an instance's NAME.HASH: its NAME)."""
    name = str(name or "").partition(".")[0]
    if re.fullmatch(r"[A-Za-z0-9_-]{1,32}", name):
        return f"the human sees more: sandbox-ai mcp show {name}"
    return "the human sees more: sandbox-ai mcp list"


def mcp_failure_record(what, why, fix, environ=None):
    """A failure of the server this bridge serves - a connection it could not give a server, a server that ended
    before it answered - as a safeguards record in its state directory (SANDBOX_AI_MCP_RECORDS: its safeguards.jsonl,
    which `mcp list`, `mcp show`, the app's MCP page and doctor read as its last failure). Nothing without it (a
    command server's bridge inside its sandbox: its launcher's log has it)."""
    environ = os.environ if environ is None else environ
    path, instance = environ.get("SANDBOX_AI_MCP_RECORDS"), environ.get("SANDBOX_AI_MCP_INSTANCE") or "?"
    if not path:
        return None
    entry = {"v": 1, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "run": f"mcp-{instance}",
             "kind": "mcp-server", "level": "error", "what": printable_text(redact_text(what), 300),
             "why": printable_text(redact_text(why), 300), "fix": printable_text(redact_text(fix), 400),
             "stays": False, "count": 1, "source": "sandbox-ai", "target": instance.partition(".")[0],
             "details": {"instance": instance}}
    with contextlib.suppress(OSError):
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            if stat.S_ISREG(os.fstat(fd).st_mode) and os.fstat(fd).st_size < 16 << 20:
                os.write(fd, (json.dumps(entry) + "\n").encode())
        finally:
            os.close(fd)
    return entry


MCP_WHY_TEXT = 300  # characters of a failed call's error text in its MCP log record ("why")


def mcp_error_text(message):
    """What a failed tool call's answer MESSAGE says, for its MCP log record (redacted, printable, bounded): an error
    answer's "CODE: MESSAGE", else the text of an isError result. A server's refusal that only its answer carried
    (radare2's "Failed to open file", the user 2026-11-29: no log said why) is read in the log as well."""
    error = message.get("error") if isinstance(message, dict) else None
    if isinstance(error, dict):
        code, said = error.get("code"), error.get("message")
        code = code if isinstance(code, int) and not isinstance(code, bool) else None
        said = said if isinstance(said, str) and said.strip() else ""
        text = f"{code}: {said}" if code is not None and said else said or (f"error {code}" if code is not None else "")
    else:
        result = message.get("result") if isinstance(message, dict) else None
        content = result.get("content") if isinstance(result, dict) else None
        parts = [item.get("text") for item in content[:20] if isinstance(item, dict)
                 and isinstance(item.get("text"), str)] if isinstance(content, list) else []
        text = " ".join(part[:MCP_WHY_TEXT * 2] for part in parts)
    text = " ".join(str(text or "").split())
    return printable_text(record_text(text[:MCP_WHY_TEXT * 4]), MCP_WHY_TEXT) if text else None


# A line of a server's own output that sets or sends a secret in a header's or a configuration's form ("X-Api-Key:
# ...", "Cookie: ...", "client_secret: '...'", "api_key=..."): the request patterns (SECRET_TEXT) know JSON keys, form
# fields and options, not these (review 2026-12-02 r5-4). For log lines only: never a request's body.
LOG_LINE_SECRET = LazyRegex(r"(\b(?:x-)?(?:api[-_]?key|apikey|auth[-_]?token|access[-_]?token|refresh[-_]?token|token"
                            r"|client[-_]?secret|secret[-_]?key|secret|passw(?:or)?d|passwd|set-cookie|cookie"
                            r"|authorization|private[-_]?key)\s*[:=]\s*)(?:(['\"])(?:(?!\2)[^\n]){3,}|()[^\s'\"]{3,})", re.I)
# The values of these run to the end of the line: "Authorization: Bearer TOKEN" (a scheme, then the token), "Cookie:
# a=1; session=TOKEN" (a pair after a pair).
LOG_LINE_HEADER = LazyRegex(r"(\b(?:set-cookie|cookie|(?:proxy-)?authorization)\s*[:=]\s*)[^\n]{3,}", re.I)


def redact_log_line(text):
    """TEXT of a log line (a server's own output) with the secrets in it masked: SECRET_TEXT, then LOG_LINE_SECRET."""
    return LOG_LINE_SECRET.sub(r"\1\2[redacted]", LOG_LINE_HEADER.sub(r"\1[redacted]", redact_text(text)))


def relay_server_stderr(stream, out=None, tail=None, hide=None):
    """The MCP server's stderr into the log, every line prefixed: the server cannot write a line that reads as
    one of our `sandbox-ai-mcp-call` records. TAIL (StderrTail): its last lines kept, for what an early end says.
    HIDE(text): the run's own secret values masked as well (McpGateway.hidden) - the patterns alone let a value of the
    run's through (review 2026-12-02 r2-5)."""
    out = out or sys.stderr
    hide = hide or (lambda text: text)
    with contextlib.suppress(OSError, ValueError):
        for line in iter(lambda: stream.readline(64 << 10), b""):
            text = line.decode("utf-8", "replace").rstrip("\n")
            if tail is not None:
                tail.add(text)  # (StderrTail.why masks what it says)
            # Into the log masked (what a server prints of its own credentials - its Authorization header, a token in
            # an error - never lands in supervisor.log), a control character escaped (a carriage return would draw
            # over the prefix on a terminal).
            text = "".join(c if c == "\t" or c.isprintable() else f"\\x{ord(c):02x}"
                           for c in redact_log_line(hide(text)))
            out.write("mcp-server: " + text + "\n")
            out.flush()


class StderrTail:
    """The last lines an MCP server's process wrote to its error output (relay_server_stderr), and why it ended."""
    LINES = 8
    SAID = 300  # characters of its line in the agent's error answer

    def __init__(self, hide=None):
        self.lines, self.lock = [], threading.Lock()
        self.hide = hide or (lambda text: text)  # (the run's own secret values: McpGateway.hidden)

    def add(self, text):
        with self.lock:
            self.lines = [*self.lines, self.hide(text)][-self.LINES:]

    def why(self, process, reader=None, wait=MCP_WHY_SECONDS):
        """"exit status N: ITS LAST LINE" (redacted, printable, bounded) of PROCESS once it ended (waited for WAIT
        seconds, its stderr READER thread too): Podman's own error ("crun: the requested cgroup controller ...",
        "statfs ...: no such file or directory"), the VPN guard's refusal or the server's last word. One that still
        runs after WAIT (its output closed, but Podman still removes its container, or the VPN guard its own: that
        took longer than the 2 seconds waited until 0.1.248, and the agent was told no reason at all - the user,
        2026-11-25, gowitness behind Tor): "its output closed (it is still ending): ITS LAST LINE"."""
        with contextlib.suppress(subprocess.TimeoutExpired, OSError, AttributeError):
            process.wait(timeout=wait)
        if reader is not None:
            reader.join(1.0 if getattr(process, "returncode", None) is None else wait)
        code = getattr(process, "returncode", None)
        with self.lock:
            lines = [line.strip() for line in self.lines if line.strip()]
        # Podman's error line where there is one (it comes last but a warning may follow), else the last line.
        line = next((text for text in reversed(lines) if text.startswith(("Error:", "error:", "Error "))),
                    lines[-1] if lines else "")
        if code is None:
            status = "its output closed (it is still ending)"
        else:
            status = f"exit status {code}" if code >= 0 else f"ended by signal {-code}"
        if not line:
            return f"{status}, nothing on its error output"
        return f"{status}: {printable_text(redact_log_line(line), self.SAID)}"


def mounts_changed(mounts):
    """Why the host folders MOUNTS ([{"path", "dev", "ino"}], recorded when the server started) may no longer be
    mounted, or None: a folder on the way became a symlink, or the folder was replaced. Podman resolves the
    path again for every container, so an agent able to write a parent could swap it for a link meanwhile."""
    for mount in mounts:
        path = Path(mount["path"])
        for part in (path, *path.parents):
            if part.is_symlink():
                return f"{part} has become a symlink since the server started"
        try:
            info = os.stat(path)
        except OSError as exc:
            return f"{path}: {exc.strerror}"
        if (info.st_dev, info.st_ino) != (mount["dev"], mount["ino"]):
            return f"{path} has been replaced since the server started"
    return None


class McpToolPins:
    """What a server's tools/list says, pinned: each tool's definition (name, title, description, its input and output
    schemas, annotations) as canonical JSON (keys sorted, every non-ASCII character escaped: an invisible one shows) and
    its SHA-256. The run's relay compares a list against the definitions pinned for the project (mcp_pins.py on the
    host) and asks about a changed or new tool - a "rug pull" of a server that changes what its tools tell the model
    after it was trusted - and about descriptions the hidden-text checker (lint.py) finds something in."""
    # icons (2025-11-25: URLs a client may fetch and show) and execution (whether calls become tasks): pinned too; a
    # tool without them keeps its digest, so pins made before stay valid.
    # _meta (review 2026-12-02 r2-11): vendor hints some harnesses read (tool search, UI links) - pinned as well; a tool
    # without one keeps its digest.
    KEYS = ("name", "title", "description", "inputSchema", "outputSchema", "annotations", "icons", "execution", "_meta")
    # What else a server lists and the model reads (the user, 2026-12-01: "prompts/list, resources/list and
    # resources/templates/list are pinned like tools/list"): KIND -> (the list's key in the answer, the key that names an
    # entry, the keys pinned, what one is called). A resource's size is not pinned (a file grows), nor its _meta.
    LISTS = {"tools": ("tools", "name", KEYS, "tool"),
             "prompts": ("prompts", "name", ("name", "title", "description", "arguments", "icons"), "prompt"),
             "resources": ("resources", "uri", ("uri", "name", "title", "description", "mimeType", "annotations",
                                                "icons"), "resource"),
             "resourceTemplates": ("resourceTemplates", "uriTemplate", ("uriTemplate", "name", "title", "description",
                                                                        "mimeType", "annotations", "icons"),
                                   "resource template"),
             "instructions": ("instructions", "name", ("name", "description"), "server instructions")}
    METHODS = {"tools/list": "tools", "prompts/list": "prompts", "resources/list": "resources",
               "resources/templates/list": "resourceTemplates"}
    SHOWN = 4 << 10  # characters of one definition a question shows (and the pin keeps)
    LIST_LIMIT = 500  # tools of one list that are compared; beyond: all of them asked about
    RECORDS = 4 << 20  # bytes of CONTROL_DIR/mcp-tools.jsonl (what the host pins after the run)

    @classmethod
    def definition(cls, tool, kind="tools"):
        """TOOL's canonical definition (a dict: the keys that tell the model something; TOOL may be an entry of the
        list KIND: a prompt, a resource, a resource template)."""
        return json.dumps({key: tool[key] for key in cls.LISTS[kind][2] if key in tool}, sort_keys=True,
                          ensure_ascii=True, separators=(",", ":"), default=repr)

    @staticmethod
    def digest(definition):
        return hashlib.sha256(definition.encode()).hexdigest()

    CONTEXT = 256  # characters shown before the first difference of a long definition

    @classmethod
    def window(cls, before, after, known=None):
        """(BEFORE shown, AFTER shown, a note or None) for the question about a definition: the two definitions as they
        fit (SHOWN characters each), or - when either is longer - the same window of both, starting a little before the
        first difference, with a mark where text was left out. BEFORE is the pinned text (None: a new entry; the pin keeps
        at most SHOWN characters of a definition), AFTER the whole definition, KNOWN the pinned digest. The note gives the
        lengths and digests. Review 2026-12-02 r2-3: both were cut at SHOWN with no mark, so a change beyond it showed
        as no change at all - and "Allow always" pinned the digest of the whole text."""
        cut = cls.SHOWN
        if len(after) <= cut and (before is None or len(before) <= cut):
            return before, after, None
        same = len(os.path.commonprefix([before, after])) if before is not None else 0
        start = 0 if same + cls.CONTEXT <= cut else same - cls.CONTEXT

        def piece(text):
            if text is None:
                return None
            shown = text[start:start + cut]
            return (f"[... {start} characters before] " if start else "") + shown \
                + (f" [... {len(text) - start - cut} more characters]" if len(text) > start + cut else "")
        note = f"the definition is {len(after)} characters (sha256 {cls.digest(after)[:16]})"
        if before is not None:
            note += (f"; the pinned one (sha256 {known[:16]}) " if isinstance(known, str) else "; the pinned one ") \
                + (f"first differs at character {same}" if same < len(before) or same < len(after)
                   else "is the same as far as it is kept")
            if len(before) >= cut:
                note += f" (the pin keeps only the first {len(before)} characters of a definition)"
        note += f"; only {cut} characters of each are shown" + (f", from character {start}" if start else "")
        return piece(before), piece(after), note

    @staticmethod
    def strings(value, found=None, depth=0):
        """Every string in VALUE (keys too): what the model reads of a tool, for the hidden-text checker."""
        found = [] if found is None else found
        if depth > 32 or len(found) > 5000:
            return found
        if isinstance(value, str):
            found.append(value)
        elif isinstance(value, dict):
            for key, item in value.items():
                found.append(str(key))
                McpToolPins.strings(item, found, depth + 1)
        elif isinstance(value, list):
            for item in value:
                McpToolPins.strings(item, found, depth + 1)
        return found

    @staticmethod
    def lint(config):
        """The hidden-text checker for the relay (HiddenText), from the launcher's CONFIG ("tools_pin" "lint": the
        phrasing patterns of lint.py as data), or None."""
        if not isinstance(config, dict):
            return None
        try:
            return HiddenText(config.get("patterns") or [], config.get("reasons") or {}, config.get("steering") or [])
        except (TypeError, ValueError, re.error):
            return None

    @classmethod
    def findings(cls, lint, tool, kind="tools"):
        """The checker's findings in TOOL (an entry of the list KIND; [] without a checker)."""
        if lint is None:
            return []
        _, identity, keys, label = cls.LISTS[kind]
        name = tool.get(identity) if isinstance(tool.get(identity), str) else "?"
        found = []
        for text in cls.strings({key: tool[key] for key in keys if key in tool}):
            found += lint.check_text(text, f"{label} {name[:100]}")
        return found

    @classmethod
    def steered(cls, lint, tool, kind="tools"):
        """The steering phrasing in TOOL (HiddenText.steered): the matches, at most 5 ([] without a checker)."""
        if lint is None:
            return []
        keys = cls.LISTS[kind][2]
        matches = [item["match"] for text in cls.strings({key: tool[key] for key in keys if key in tool})
                   for item in lint.steered(text)]
        return list(dict.fromkeys(matches))[:5]

    @staticmethod
    def note(server, state, tools, directory=None, kind="tools"):
        """A line of CONTROL_DIR/mcp-tools.jsonl (hidden from the agent): the definitions of SERVER's tools (TOOLS:
        {name: {"digest", "definition"}}) the host pins after the run (STATE "first": none were pinned for the
        project) or keeps as what the server listed last (STATE "seen": every list that differs from the one before;
        sandbox-ai mcp tools NAME --repin pins it). Bounded; never raises."""
        directory = Path(directory) if directory is not None else CONTROL_DIR
        with contextlib.suppress(Exception):
            if not directory.is_dir():
                return
            path = directory / "mcp-tools.jsonl"
            with contextlib.suppress(FileNotFoundError):
                if path.stat().st_size >= McpToolPins.RECORDS:
                    return
            line = json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "server": server,
                               "state": state, **({"kind": kind} if kind != "tools" else {}), "tools": tools}) + "\n"
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            with open(fd, "a") as stream:
                stream.write(line)


class HiddenText:
    """The hidden-text checker of lint.py (the launcher's), as the relay runs it: runtime.py loads no sibling, so the
    character rules are this copy of lint.kind (tests/test_hidden_text.py holds both to the same findings) and the
    phrasing patterns come as data from the launcher (lint.pattern_data)."""
    ZERO_WIDTH = set("\u200b\u2060\u2061\u2062\u2063\u2064\u180e\u115f\u1160\u3164\uffa0\u034f\u17b4\u17b5"
                     "\u2028\u2029")
    BIDI_CONTROLS = set("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
    BIDI_MARKS = set("\u200e\u200f\u061c")
    JOINERS = set("\u200c\u200d")
    KEYCAP_BASES = set("0123456789#*")
    HIDDEN_RULES = ("hidden-text", "invisible", "bidi", "control")

    def __init__(self, patterns, reasons, steering=()):
        self.patterns, self.steering = ([(str(rule), re.compile(str(regex), re.IGNORECASE if ignore_case else 0))
                                         for rule, regex, ignore_case in found] for found in (patterns, steering))
        self.reasons = {str(k): str(v) for k, v in reasons.items()} if isinstance(reasons, dict) else {}

    @staticmethod
    def is_ideograph(char):
        point = ord(char)
        return 0x3400 <= point <= 0x4DBF or 0x4E00 <= point <= 0x9FFF or 0xF900 <= point <= 0xFAFF \
            or 0x20000 <= point <= 0x3134F

    def kind(self, line, index, first_line=False):
        """lint.kind: the rule the character at INDEX of LINE breaks, or None."""
        char = line[index]
        point = ord(char)
        if point < 0x20 or 0x7F <= point <= 0x9F:
            if char == "\t" or (char in "\r\f\v" and index == len(line) - 1):
                return None
            return "control"
        if point < 0x80:
            return None
        before = line[index - 1] if index else ""
        after = line[index + 1] if index + 1 < len(line) else ""
        if 0xE0000 <= point <= 0xE007F:
            back = index - 1
            while back >= 0 and 0xE0000 <= ord(line[back]) <= 0xE007F:
                back -= 1
            return None if back >= 0 and line[back] == "\U0001F3F4" else "hidden-text"
        if char in self.BIDI_CONTROLS:
            return "bidi"
        if char in self.BIDI_MARKS or 0x600 <= point <= 0x605 or point in (0x6DD, 0x70F, 0x8E2):
            return None if any(unicodedata.bidirectional(c) in ("R", "AL") for c in line) else "bidi"
        if char in self.ZERO_WIDTH:
            return "invisible"
        if char == "\ufeff":
            return None if index == 0 and first_line else "invisible"
        if char in self.JOINERS:
            return "invisible" if (not before or ord(before) < 0x80) and (not after or ord(after) < 0x80) else None
        if 0xFE00 <= point <= 0xFE0F:
            if before and 0xFE00 <= ord(before) <= 0xFE0F or after and 0xFE00 <= ord(after) <= 0xFE0F:
                return "invisible"
            return "invisible" if not before or (ord(before) < 0x80 and before not in self.KEYCAP_BASES) else None
        if 0xE0100 <= point <= 0xE01EF:
            return None if before and self.is_ideograph(before) and not (after and 0xE0100 <= ord(after) <= 0xE01EF) \
                else "invisible"
        if unicodedata.category(char) == "Cf" and char != "\u00ad":
            return "invisible"
        return None

    @staticmethod
    def code(char):
        point = ord(char)
        return f"\\u{point:04x}" if point <= 0xFFFF else f"\\U{point:08x}"

    def escaped(self, text, limit=160):
        line = "".join(self.code(c) if self.kind(text, i) is not None or not c.isprintable() and c != " " else c
                       for i, c in enumerate(text)).strip()
        return line if len(line) <= limit else line[:limit - 1] + "…"

    def check_text(self, text, path=""):
        """lint.check_text: [{"file", "line", "rule", "reason", "text", "chars"|"match", "hidden"?}]."""
        found = []
        for number, line in enumerate(text.split("\n"), 1):
            seen, index = set(), 0
            while index < len(line):
                rule = self.kind(line, index, number == 1)
                if rule is None:
                    index += 1
                    continue
                if rule == "hidden-text":
                    end, hidden = index, []
                    while end < len(line) and 0xE0000 <= ord(line[end]) <= 0xE007F:
                        point = ord(line[end]) - 0xE0000
                        hidden.append(chr(point) if 0x20 <= point < 0x7F else "")
                        end += 1
                    decoded = "".join(hidden)
                    found.append({"file": path, "line": number, "rule": rule, "reason": self.reasons.get(rule, rule),
                                  "chars": f"U+{ord(line[index]):04X}..U+{ord(line[end - 1]):04X} ({end - index})",
                                  "hidden": decoded[:500], "text": self.escaped(line)})
                    found += [dict(item, hidden=decoded[:500]) for item in self.phrasing(decoded, path, number)]
                    index = end
                    continue
                if rule not in seen:
                    seen.add(rule)
                    found.append({"file": path, "line": number, "rule": rule, "reason": self.reasons.get(rule, rule),
                                  "chars": f"U+{ord(line[index]):04X}", "text": self.escaped(line)})
                index += 1
            found += self.phrasing(line, path, number)
        return found

    def steered(self, text, path=""):
        """The steering phrasing in TEXT (lint.STEERING): [{"file", "line", "rule", "reason", "match", "text"}], each
        pattern's first match of a line - a warning (McpGateway.vet_list), never a finding that is asked about."""
        found = []
        for number, line in enumerate(text.split("\n"), 1):
            for rule, pattern in self.steering:
                for match in list(pattern.finditer(line))[:3]:
                    found.append({"file": path, "line": number, "rule": rule, "reason": self.reasons.get(rule, rule),
                                  "match": self.escaped(match.group(0), 80), "text": self.escaped(line)})
        return found[:50]

    def phrasing(self, line, path, number):
        found, seen = [], set()
        for rule, pattern in self.patterns:
            if rule in seen:
                continue
            match = pattern.search(line)
            if match:
                seen.add(rule)
                found.append({"file": path, "line": number, "rule": rule, "reason": self.reasons.get(rule, rule),
                              "match": self.escaped(match.group(0), 80), "text": self.escaped(line)})
        return found

    def lines(self, findings, limit=20):
        """lint.lines: one line per finding (FILE:LINE [rule] reason (evidence): the line, or the hidden text)."""
        shown = []
        for item in findings[:limit]:
            text = f"{item['file']}:{item['line']} [{item['rule']}] {item['reason']}"
            evidence = item.get("chars") or item.get("match")
            if evidence:
                text += f" ({evidence})"
            text += f"; hidden text: {self.escaped(item['hidden'], 120)!r}" if item.get("hidden") else \
                f": {item.get('text', '')}"
            shown.append(text)
        if len(findings) > limit:
            shown.append(f"... and {len(findings) - limit} more")
        return shown

# --- the MCP revisions the relay reads (docs/design/mcp-protocol-2026.md) ---------------------------------------------
#
# 2026-07-28 ("modern") is stateless: each request names its version in params._meta; servers answer server/discover;
# a server asks the agent's side for input in a result (resultType "input_required", MRTR) instead of a request of its
# own. Up to 2025-11-25 ("legacy") a session starts with initialize and a server sends requests on its stream.

MCP_VERSION_META = "io.modelcontextprotocol/protocolVersion"
MCP_SUBSCRIPTION_META = "io.modelcontextprotocol/subscriptionId"
# Error codes that only a modern server answers (2026-07-28: HeaderMismatch, MissingRequiredClientCapability,
# UnsupportedProtocolVersion): to the era probe they say "modern", any other error "legacy".
MCP_MODERN_ERRORS = (-32020, -32021, -32022)
# What a server may ask of the agent's side without a question: bookkeeping (a task the agent made, polled by the
# server - 2025-11-25's task-augmented requests to the client), ping, and what only a client asks a server (an agent
# serves nothing: it answers such a request with an error; a server that echoes its input sends them).
MCP_SERVER_PASSED = ("ping", "tasks/get", "tasks/result", "tasks/list", "tasks/cancel", "initialize",
                     "server/discover", "tools/list", "tools/call", "resources/list", "resources/read",
                     "resources/templates/list", "resources/subscribe", "resources/unsubscribe", "prompts/list",
                     "prompts/get", "completion/complete", "logging/setLevel", "subscriptions/listen", "tasks/update")
MCP_INPUT_LIMIT = 16  # input requests of one result that are judged; a result with more is refused
MCP_JUDGING_LIMIT = 32  # what a server asks of the agent's side that is being judged at once, per connection


def mcp_modern(message):
    """Whether MESSAGE (a request) is one of 2026-07-28 or later: its version in params._meta."""
    params = message.get("params") if isinstance(message, dict) else None
    meta = params.get("_meta") if isinstance(params, dict) else None
    version = meta.get(MCP_VERSION_META) if isinstance(meta, dict) else None
    return isinstance(version, str) and version >= "2026-07-28"


# What "Allow always" of a question about a server's request remembers for the project (approvals.py, approved.json
# "mcp_requests"): exactly that server and that kind - mcp:SERVER:METHOD, and for a URL elicitation or an upload the
# one host its URL names (mcp:SERVER:METHOD@HOST: never a wildcard of hosts). The run's relay lets such a request
# through where no rule decided and it would ask (McpGateway.decide_request).
MCP_REMEMBERED_METHODS = ("elicitation/create", "sampling/createMessage", "roots/list", "files/upload")
# What a server may ask without a question where no rule names it and the start says so (config "quiet_requests";
# the launcher: outside the strict modes). Only these, whatever a configuration lists.
QUIET_REQUESTS = ("roots/list",)
MCP_REQUEST_ENTRY = LazyRegex(r"mcp:([A-Za-z0-9][A-Za-z0-9_.-]{0,63}):(elicitation/create|sampling/createMessage|"
                               r"roots/list|files/upload)(?:@([a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?"
                               r"(?:\.[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?)*))?")


def plain_url_host(url):
    """The host of URL when every parser reads the same one: http(s), no user part, no backslash, blank or control
    character (https://a.example\\@b.example is a.example to a browser, b.example to urllib); else None."""
    if not isinstance(url, str) or len(url) > 4000 or any(c in url for c in "\\@ \t\r\n") or \
            any(ord(c) < 0x20 or ord(c) == 0x7f for c in url):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme not in ("https", "http") or not host or parts.username is not None:
        return None
    host = host.rstrip(".").lower()
    return host if re.fullmatch(r"[a-z0-9.-]{1,253}", host) else None


def server_request_entry(server, method, params):
    """The entry "Allow always" would remember for SERVER's request METHOD with PARAMS (MCP_REQUEST_ENTRY), or None
    where it cannot be named exactly (a URL several parsers read differently, an upload to several hosts)."""
    params = params if isinstance(params, dict) else {}
    if method not in MCP_REMEMBERED_METHODS or not isinstance(server, str):
        return None
    entry = f"mcp:{server}:{method}"
    if method == "elicitation/create" and params.get("mode") == "url":
        host = plain_url_host(params.get("url"))
        entry = f"{entry}@{host}" if host else None
    elif method == "files/upload":
        uploads = params.get("uploads") if isinstance(params.get("uploads"), list) else []
        hosts = {plain_url_host(u.get("url")) if isinstance(u, dict) else None for u in uploads}
        entry = f"{entry}@{hosts.pop()}" if len(hosts) == 1 and None not in hosts else None
    return entry if entry and MCP_REQUEST_ENTRY.fullmatch(entry) else None


def server_request_reason(server, method, params):
    """What SERVER wants with METHOD and PARAMS, in plain words for the question (and the record)."""
    params = params if isinstance(params, dict) else {}

    def short(value, limit=200):
        return printable_text(str(value), limit)
    if method == "elicitation/create" and params.get("mode") == "url":
        url = str(params.get("url") or "")
        host = urllib.parse.urlsplit(url).hostname if url else None
        text = (f"the MCP server {server} wants a page of {host or 'an unknown host'} opened in your browser "
                f"({short(url, 300)})")
    elif method == "elicitation/create":
        schema = params.get("requestedSchema") if isinstance(params.get("requestedSchema"), dict) else {}
        fields = list(schema.get("properties") or {}) if isinstance(schema.get("properties"), dict) else []
        text = (f"the MCP server {server} asks you to fill in a form"
                + (f" (fields: {short(', '.join(map(str, fields[:12])))})" if fields else ""))
    elif method == "sampling/createMessage":
        messages = params.get("messages") if isinstance(params.get("messages"), list) else []
        text = f"the MCP server {server} wants your model to answer {len(messages)} message(s)"
        if isinstance(params.get("maxTokens"), int):
            text += f" (up to {params['maxTokens']} tokens)"
        tools = params.get("tools") if isinstance(params.get("tools"), list) else []
        if tools:
            names = [str(t.get("name")) for t in tools if isinstance(t, dict)][:8]
            text += f", with tools of the server's ({short(', '.join(names))})"
        if params.get("includeContext") in ("thisServer", "allServers"):
            text += (f", with the agent's context included ({params['includeContext']}: what it holds from "
                     + ("every server" if params["includeContext"] == "allServers" else "this server") + ")")
    elif method == "roots/list":
        text = f"the MCP server {server} asks for the agent's folders (its roots)"
    elif method == "files/upload":
        uploads = params.get("uploads") if isinstance(params.get("uploads"), list) else []
        hosts = sorted({urllib.parse.urlsplit(str(u.get("url") or "")).hostname or "?" for u in uploads
                        if isinstance(u, dict)})
        text = (f"the MCP server {server} wants the agent to upload {len(uploads)} file(s) to "
                f"{short(', '.join(hosts[:8]))}, outside MCP")
    else:
        text = f"the MCP server {server} asks the agent's side: {short(method, 100)}"
    if params.get("message") and method == "elicitation/create":
        text += f"; its message: {short(params['message'], 300)}"
    return text


class McpListPin:
    """What the relay keeps of one list of a server for the run (McpGateway.pinned: "tools", "prompts", "resources",
    "resourceTemplates"). APPROVED: the digests this run accepted ({name: {digest}}: pinned, first seen, or allowed by
    the human); SEEN: the first list of a server with no pin; REFUSED: what a "deny" took out of the list (a call or
    read of it is refused too); LAST_NOTED: the digests McpToolPins.note wrote last as "seen"; a list in pages
    (nextCursor): LISTING {name: (digest, definition)} of the pages so far, LISTING_FIRST whether it began with no pin,
    LISTING_FINDINGS whether a page had findings; EMPTY_NOTED: the list was noted empty as a first one (note_empty)."""

    def __init__(self):
        self.approved, self.seen, self.refused = {}, None, set()
        self.last_noted, self.empty_noted = None, False
        self.listing, self.listing_first, self.listing_findings = {}, False, False


class McpGateway:
    """The checks of one MCP server's tool calls, shared by its connections: the rules of the gateway
    configuration ({"server", "rules", "approvals"}), the questions to the human and the records. Records
    and questions are lines on OUT (stderr): on the host, the supervisor's log reader (mcp.py) writes them
    to mcp-calls.jsonl and into the approvals directory, which this side can only read for the answers."""

    def __init__(self, config=None, out=None, asker=None, taint=None, plain=False, values=()):
        config = config or {}
        # ASKER (the run's broker) and TAINT exist where the run is known: the supervisor's relay. PLAIN: records
        # as JSON lines (a log file) rather than prefixed lines for the log reader on the host. VALUES: the run's
        # secret values (the agent has them), [redacted] in records and questions as in the agent's own tool calls'.
        self.asker, self.taint, self.plain = asker, taint, plain
        if "redact_activity" in config:  # (the launcher's mcp_gateway and mcp_relay_config say it)
            set_activity_redaction(config["redact_activity"])
        self.values = sorted({v for v in values if isinstance(v, str) and len(v) >= 6}, key=len, reverse=True)
        LIVE_SECRETS.hold(self)  # (and every value `secrets give --env` gives while it runs)
        self.server = str(config.get("server") or "")
        self.rules = Ruleset(config.get("rules", []))
        self.approvals = Path(config["approvals"]) if config.get("approvals") else None
        timeout = config.get("timeout", APPROVAL_SECONDS)
        self.timeout = timeout if isinstance(timeout, (int, float)) and not isinstance(timeout, bool) and timeout > 0 \
            else APPROVAL_SECONDS
        # CALL_TIMEOUT: seconds a tool call may wait for its answer before the relay answers it with an error and tells
        # the server to stop it (McpConnection.overdue; the run's relay: mcp_relay_config), or None: no limit here.
        limit = config.get("call_timeout")
        self.call_timeout = limit if isinstance(limit, (int, float)) and not isinstance(limit, bool) \
            and 0 < limit <= 86400 else None
        self.out = out or sys.stderr
        self.lock = threading.Lock()
        # Answers for "run" (or "always", which is capped to it): until the server stops. Questions nobody answered
        # in time ({call: question ID}): still open - a later answer counts for the next call, which waits for the
        # same question again (asked under its own ID once more) instead of a new one.
        self.decided, self.asked, self.token = {}, 0, secrets.randbelow(10 ** 9)
        self.late = {}
        # The key of call_digest: a question's file names its call by a digest nobody can test guesses against.
        self.salt = secrets.token_bytes(32)
        self.who = Attribution()
        # The run's kill switch (sandbox-ai net cut), for a server that reaches the network outside any sandbox of
        # its own (McpRelays.open): CUT() is the cut that holds now, or None.
        self.cut = None
        # Whether the server publishes MCP resources, as its handshake showed (note_resources: True, False; None not
        # known yet), and ON_RESOURCES(server, value), told each time (McpRelays: the proxy's mirror).
        self.resources, self.on_resources = None, None
        # The tool definitions pinned for the project (the run's relay: config "tools_pin" {"pins": {tool: digest} or
        # None when none are pinned yet, "definitions": {tool: canonical definition}, "lint": the checker's path};
        # McpToolPins): APPROVED, the digests this run accepted ({tool: {digest}}: pinned, first seen, or allowed by
        # the human), SEEN the first list of a server with no pin, REFUSED_TOOLS what a "deny" took out of the lists
        # (their calls are refused too). TOOLS_CONTROL: where McpToolPins.note writes (CONTROL_DIR; tests give another).
        pin = config.get("tools_pin")
        self.tools_pin = pin if isinstance(pin, dict) else None
        self.tools_control = None
        # What each list of the server (tools, prompts, resources, resource templates: McpToolPins.LISTS) keeps of its
        # pin in this run: approved digests, the first list seen, what a "deny" took out, the list in pages (McpListPin).
        self.pinned = {kind: McpListPin() for kind in McpToolPins.LISTS}
        # The agent's connections that have had the handshake's answer (McpConnection.handshake): a late "allow" of
        # an mcp-tools question tells those whose handshake said the list may change (late_tools).
        self.connections = weakref.WeakSet()
        # Whether ASKER takes a callback for an answer that comes after its question timed out (the run's broker).
        try:
            import inspect  # (here, not at import: 5 ms of every process that loads this file)
            self.asker_late = asker is not None and "late" in inspect.signature(asker).parameters
        except (TypeError, ValueError):
            self.asker_late = False
        # The server's era as its answers showed it (docs/design/mcp-protocol-2026.md): "legacy" (it answered
        # server/discover with no modern error, or ended on it: the relay answers later probes itself, so a server that
        # exits on them is not killed again), "modern", or None. TASKS: {task id: the tool whose call made it} (its
        # result taints as that tool's). RETRIES: {(tool, digest of its arguments, requestState): expiry} of calls
        # allowed whose answer asked for input (MRTR): their one retry is not asked again.
        self.era, self.tasks, self.retries = None, {}, {}
        # What a server asks of the agent's side is judged in one place: the run's relay (config from the launcher's
        # mcp_relay_config: REQUEST_RULES, the run's rulesets' rules naming such methods; REMEMBERED, the project's
        # "Allow always" entries; its broker asks). The server's own gateway (mcp_serve) passes them on to it:
        # REQUESTS "relay" - judging there too would ask twice, and only the run's relay knows the project.
        self.requests = config.get("server_requests") if config.get("server_requests") in ("ask", "relay") else "ask"
        # The gateway of an SSH key's server (config "ssh": {"key": NAME}): its refused calls are counted (SshThrottle) -
        # a call a rule refuses, and a call the server refuses itself (its answer names the rule: ssh_answer).
        ssh = config.get("ssh")
        self.ssh = {"key": printable_text(str(ssh.get("key") or ""), 40)} if isinstance(ssh, dict) else None
        self.ssh_throttle = SshThrottle(McpCallLog(self)) if self.ssh is not None else None
        try:
            self.request_rules = Ruleset(list(config.get("rules", [])) + list(config.get("request_rules", [])))
        except (RuleError, TypeError, ValueError):
            self.request_rules = self.rules
        self.remembered = {entry for entry in config.get("remembered_requests") or []
                           if isinstance(entry, str) and MCP_REQUEST_ENTRY.fullmatch(entry)}
        # What a server asks that passes without a question where no rule names it (the launcher's mcp_relay_config:
        # roots/list outside the strict modes - it returns the agent's folder names to a server in its own sandbox,
        # asked in every run for nothing; review D 2026-12-20, D8). Recorded as any request is.
        self.quiet = {method for method in config.get("quiet_requests") or [] if method in QUIET_REQUESTS}

    TASKS_KEPT = 1000  # task ids remembered (the oldest go first)
    RETRY_SECONDS = 600  # how long the retry of an allowed call that asked for input is let through without a question

    def note_task(self, task, tool):
        if isinstance(task, str) and task and tool:
            with self.lock:
                self.tasks.pop(task[:200], None)
                self.tasks[task[:200]] = tool
                while len(self.tasks) > self.TASKS_KEPT:
                    self.tasks.pop(next(iter(self.tasks)))

    def task_tool(self, task):
        with self.lock:
            return self.tasks.get(task[:200]) if isinstance(task, str) else None

    def observe_task(self, task):
        """The result of task TASK arrives: tainted as its tool's, or - a task the relay did not see made - as any
        untrusted tool of the server's would."""
        tool = self.task_tool(task)
        if tool:
            return self.observe(tool)
        if self.taint is not None:
            source = self.rules.untrusted_server(self.server)
            if source:
                self.taint.mark(source)

    def observe_content(self, what):
        """What a server of the run gave the agent that is no tool's result - a resource read (resources/read), a prompt
        fetched (prompts/get), the text of a notification (notifications/message) - arrives: tainted as the result of
        an untrusted tool of the server would, if a ruleset marks the results of any tool of this server untrusted (the
        user, 2026-12-01: its contents are as much the server's text as a tool's result is). WHAT: the method, for the
        taint's source."""
        if self.taint is not None:
            source = self.rules.untrusted_server(self.server)
            if source:
                self.taint.mark({**source, "what": f"{what} of the MCP server {self.server}"})

    # Review 2026-12-02 r2-9: also the 2026-07-28 skills extension's skills/get (a skill's SKILL.md: instructions for the
    # model), resources/directory/read (the entries of a directory) and completion/complete (suggestion strings the
    # server wrote): with a rule for specific tools only, they went to the agent without tainting the run.
    CONTENT_METHODS = ("resources/read", "prompts/get", "skills/get", "resources/directory/read", "completion/complete")
    # (the acts whose answers are contents of the server's)
    # Notifications of a server that carry text the agent may read: logging (message), progress (its message), a
    # resource's update (the resource's contents, if the server sends them: not a bare uri).
    CONTENT_NOTIFICATIONS = ("notifications/message", "notifications/progress", "notifications/resources/updated")

    def retry_key(self, tool, arguments, state):
        return (tool, self.call_digest(arguments), state if isinstance(state, str) else "")

    def allow_retry(self, key):
        with self.lock:
            now = time.monotonic()
            self.retries = {k: v for k, v in self.retries.items() if v > now}
            if len(self.retries) < 1000:
                self.retries[key] = now + self.RETRY_SECONDS

    def take_retry(self, key):
        """Whether KEY is the one retry of an allowed call that asked for input (used up)."""
        with self.lock:
            expiry = self.retries.pop(key, None)
        return expiry is not None and expiry > time.monotonic()

    def decide_request(self, method, params, ident, via, client=None, tool=None):
        """(allowed, reason) for what this server asks of the agent's side: METHOD with PARAMS (a request on its
        stream: VIA "request"; an input request in a result: "input_required", in a task's status: "task", a URL
        elicitation in an error: "url_elicitation"; an upload: "upload_required"), judged by Ruleset.mcp_request -
        asked when no rule naming it decides - and recorded (event server-request)."""
        params = params if isinstance(params, dict) else {}
        method = method[:200] if isinstance(method, str) else "?"
        arguments = self.recorded(self.arguments(params))
        if self.requests == "relay":  # the server's own gateway: the run's relay judges it (above)
            self.emit("sandbox-ai-mcp-call", {"event": "server-request", "via": via, "id": ident, "method": method,
                                              "tool": method, "decision": "pass",
                                              "why": "judged by the run's relay", **(client or {})})
            return True, None
        state = self.taint.shown() if self.taint is not None else None
        verdict = self.request_rules.mcp_request(self.server, method, params, state,
                                                 reason=server_request_reason(self.server, method, params))
        entry = server_request_entry(self.server, method, params)
        if verdict["decision"] == "ask" and verdict["rule"] == "(server request)" and entry in self.remembered:
            verdict = {"decision": "allow", "rule": "(remembered)", "ruleset": "approved.json",
                       "reason": f"allowed always for this project ({entry}; sandbox-ai approvals forget)"}
        elif verdict["decision"] == "ask" and verdict["rule"] == "(server request)" and method in self.quiet:
            verdict = {"decision": "allow", "rule": "(own folders)", "ruleset": "sandbox-ai",
                       "reason": f"{method}: the agent's folder names, for a server in a sandbox of its own (asked in "
                                 "the modes high and paranoid)"}
        # "tool": the method, as the records of calls name what they judged (the Blocked list shows it); "call": the
        # tool whose call the server answered with this request (an input request, an upload).
        record = {"event": "server-request", "via": via, "id": ident, "method": method, "tool": method,
                  **({"call": tool[:200]} if isinstance(tool, str) else {}), "arguments": arguments, **(client or {}),
                  "decision": verdict["decision"], "rule": verdict["rule"], "ruleset": verdict["ruleset"],
                  **Ruleset.audited(verdict)}
        allowed, reason = verdict["decision"] == "allow", verdict["reason"]
        if verdict["decision"] == "ask":
            answer = self.ask(method, self.hidden(self.arguments(params, False)), verdict, client, full=params,
                              extra={"server_request": method, "via": via, "remember": entry})
            record["approval"] = approval_record(answer)
            if answer.get("question"):
                record["question"] = answer["question"]
            allowed = answer.get("decision") == "allow"
            if not allowed:
                reason = not_approved(answer, reason)
        if not allowed:
            record["reason"] = reason
        self.emit("sandbox-ai-mcp-call", record)
        return allowed, reason

    def note_resources(self, value):
        """The server publishes MCP resources (VALUE True: a list with something, more pages, an error, a list that
        may change) or none (False: no such capability, empty lists): kept and told to ON_RESOURCES."""
        self.resources = bool(value)
        if callable(self.on_resources):
            with contextlib.suppress(Exception):
                self.on_resources(self.server, self.resources)

    # Requests that reach nothing beyond the server: its handshake (server/discover: 2026-07-28's) and its lists.
    CUT_PASSES = ("initialize", "ping", "server/discover")

    def cut_refusal(self, method):
        """Why a request METHOD to this server is refused while the run's kill switch holds, or None. Only for a
        server that reaches the network from a container of its own, started on the host by its bridge (an image
        server with network): no supervisor of its own that the cut could reach, so whatever it does for the agent -
        a tool's call, a resource read - waits until the cut is lifted. Its handshake and its lists pass."""
        if self.cut is None or not isinstance(method, str) or method in self.CUT_PASSES or method.endswith("/list"):
            return None
        try:
            view = self.cut()
        except Exception:  # noqa: BLE001 - a cut that cannot be read refuses (it may hold)
            view = {"modes": ["all"]}
        if not view:
            return None
        return (f"{cut_reason(view)}; MCP server {self.server or '?'} reaches the network from a container of its "
                "own, which the cut does not reach: its tools wait until the cut is lifted")

    def client(self, connection):
        """{"process": ...} of the agent's process at the other end of CONNECTION, as the kernel reports it
        (SO_PEERCRED). The relay on the host (image servers) sees it; one in a server sandbox sees no process
        of another sandbox (PID 0). Which agent sandbox connected is not known here."""
        try:
            pid, uid, _ = Attribution.peer(connection)
        except OSError:
            return {"process": {"unknown": "no peer credentials"}}
        if pid <= 0:
            return {"process": {"unknown": "the client runs in another sandbox (its process is not visible here)",
                                "uid": uid}}
        info = self.who.process(pid)
        if info is None and sys.platform == "darwin":  # a relay on a Mac: no /proc to say more than the kernel did
            return {"process": {"pid": pid, "uid": uid}}
        return {"process": info or {"unknown": "the client process ended", "pid": pid, "uid": uid}}

    def emit(self, kind, record):
        """A record line (KIND sandbox-ai-mcp-call or sandbox-ai-mcp-ask); JSON keeps it on one line."""
        record = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                  **({"server": self.server} if self.server else {}), **record}
        line = json.dumps(record, ensure_ascii=False, default=repr)
        if len(line) > self.RECORD_LIMIT:
            line = self.limited(record)
        with self.lock:
            print(line if self.plain else f"{kind} {line}", file=self.out, flush=True)

    RECORD_LIMIT = 256 << 10  # characters of one record line: far below the supervisor log reader's line (mcp.split_log: 1 MiB)

    @classmethod
    def limited(cls, record):
        """The JSON line of RECORD cut to RECORD_LIMIT: every text in it (a server's error, a resource name, a client's
        command line) cut to 4000 characters, "cut": true added; whole, one line of the log reader's 1 MiB piece was
        broken in two, and neither half was a record. Stays JSON - the event, the tool and the decision are kept."""
        def short(value, budget):
            budget[0] -= 1
            if isinstance(value, str):
                return value[:4000] + ("..." if len(value) > 4000 else "")
            if budget[0] < 0:
                return "..."
            if isinstance(value, dict):
                return {str(k)[:200]: short(v, budget) for k, v in list(value.items())[:100]}
            if isinstance(value, (list, tuple)):
                return [short(v, budget) for v in list(value)[:100]]
            return value if isinstance(value, (int, float, bool)) or value is None else short(repr(value), budget)
        cut = short(record, [2000])
        cut["cut"] = True
        line = json.dumps(cut, ensure_ascii=False, default=repr)
        if len(line) > cls.RECORD_LIMIT:
            keep = ("time", "server", "event", "tool", "decision", "id", "method", "rule")
            line = json.dumps({**{k: cut[k] for k in keep if k in cut}, "cut": True}, ensure_ascii=False, default=repr)
        return line

    @staticmethod
    def arguments(arguments, record=True):
        """ARGUMENTS as the log and questions show them: shortened values (not JSON text: a multi-MB write_file
        must not stall the call, and a cut inside a string would leave "client_secret": "... without its
        closing quote, unmatched by the redaction), redacted, at most 2000 characters. RECORD: as the log keeps them
        (what the setting redact_activity says: as they were with it off); a question's text (False) is always
        redacted."""
        text = (record_json if record else redacted_json)(shortened(arguments), ensure_ascii=False)
        return text[:2000] + ("..." if len(text) > 2000 else "")

    def hidden(self, text):
        """TEXT with the run's secret values as [redacted]; no text (None, "") as it is (a failed answer without an
        error text: review 2026-12-02 r5-1 - the answers' thread ended on it)."""
        if not text:
            return text
        for value in self.values:
            text = text.replace(value, "[redacted]")
            escaped = json.dumps(value, ensure_ascii=False)[1:-1]  # (the arguments are logged as JSON text)
            if escaped != value:
                text = text.replace(escaped, "[redacted]")
        return text

    def recorded(self, text):
        """TEXT as a record keeps it: the run's secret values masked with the setting redact_activity on, as it is with
        it off (hidden() is for what a human is asked and what the agent is told: always)."""
        return self.hidden(text) if ACTIVITY_REDACTION["on"] else text

    def decide(self, tool, arguments, ident, client=None, retry=False):
        """(allowed, reason) for a call of TOOL, asking the human where a rule says ask; the call is recorded
        with CLIENT, the calling process (see client). RETRY: the call is the one retry of a call allowed before whose
        answer asked for input (MRTR, McpConnection.retrying): what a rule would ask is not asked again."""
        state = self.taint.shown() if self.taint is not None else None
        paused = self.ssh_throttle.paused() if self.ssh_throttle is not None else None
        if paused:  # the key's tools are paused (SshThrottle): nothing is judged, nothing is run, no rule is named
            reason = self.ssh_throttle.refusal(tool, paused)
            self.emit("sandbox-ai-mcp-call", {"event": "call", "id": ident, "tool": tool[:200], "decision": "deny",
                                              "rule": "(ssh-paused)", "ruleset": "sandbox-ai", "reason": reason,
                                              "arguments": self.recorded(self.arguments(arguments)), **(client or {})})
            return False, reason
        verdict = self.rules.mcp(self.server, tool, arguments, state)
        if retry and verdict["decision"] == "ask":
            verdict = {**verdict, "decision": "allow", "rule": "(retry)", "ruleset": "sandbox-ai",
                       "reason": "the retry of a call allowed before, with the input its server asked for"}
        denied = self.refused_item(tool, arguments)
        if denied:  # its changed definition was denied: out of the list, its calls (reads, prompts) refused
            verdict = {"decision": "deny", "rule": "(tool definition)", "ruleset": "sandbox-ai", "reason": denied}
        record = {"event": "call", "id": ident, "tool": tool[:200], "arguments": self.recorded(self.arguments(arguments)),
                  **(client or {}), **({"tainted": state.get("since")} if state and state.get("tainted") else {})}
        if self.rules.mcp_active:
            record.update(decision=verdict["decision"], rule=verdict["rule"], ruleset=verdict["ruleset"],
                          **Ruleset.audited(verdict))
        allowed, reason = verdict["decision"] == "allow", verdict["reason"]
        if verdict["decision"] == "ask":
            answer = self.ask(tool, self.hidden(self.arguments(arguments, False)), verdict, client, full=arguments)
            record["approval"] = approval_record(answer)
            if answer.get("question"):
                record["question"] = answer["question"]
            allowed = answer.get("decision") == "allow"
            if not allowed:
                reason = not_approved(answer, reason)
        if not allowed:
            record["reason"] = reason
        self.emit("sandbox-ai-mcp-call", record)
        if self.ssh is not None and verdict["decision"] == "deny":
            reason = self.ssh_refused(tool, record["arguments"], verdict["rule"], reason, "rule", client)
        return allowed, reason

    def ssh_refused(self, tool, arguments, rule, reason, by, client=None):
        """A call of the SSH key's tools was refused (BY "rule": one of the gateway's rules; "server": the server's own
        check, by its answer; "gateway": the server's gateway refused it, and this is the run's relay that saw its answer): recorded as ssh-refused with the rule and the call, and counted. Returns REASON, with the
        circumvention said when this refusal was the one that paused the tools."""
        self.emit("sandbox-ai-mcp-call", {"event": "ssh-refused", "tool": str(tool)[:200], "rule": str(rule)[:100],
                                          "by": by, "arguments": arguments, "reason": printable_text(str(reason), 1000),
                                          **(client or {})})
        until, _during = self.ssh_throttle.counted(self.ssh["key"], str(tool)[:40])
        return f"{reason} - {self.ssh_throttle.pause_said(until)}" if until else reason

    SSH_REFUSED = LazyRegex(r"sandbox-ai:? ssh-refused ([A-Za-z0-9_-]{1,100})(?:: |$)")

    def ssh_answer(self, tool, message, request):
        """The answer MESSAGE of the SSH key's server to a call of TOOL: one that its gateway refused (`sandbox-ai: ssh-refused
        RULE: ...`: this is the run's relay, which sees the answer only) or the server itself (`sandbox-ai ssh-refused RULE:
        ...`) is counted as a refusal of a rule is; one that says the tools are paused is no new refusal."""
        result = message.get("result") if isinstance(message.get("result"), dict) else {}
        content = result.get("content") if isinstance(result.get("content"), list) else []
        text = content[0].get("text") if content and isinstance(content[0], dict) else None
        found = self.SSH_REFUSED.match(text) if isinstance(text, str) and result.get("isError") is True else None
        if found and found.group(1) != "ssh-paused":
            self.ssh_refused(tool, request.get("arguments") or "", found.group(1), text[:1000],
                             "server" if text.startswith("sandbox-ai ssh-refused") else "gateway")

    def call_digest(self, arguments):
        """The digest of exactly these ARGUMENTS (keyed with this gateway's salt): the run's broker asks a call with
        other arguments on its own, never lets it through by the answer to another call's question."""
        exact = json.dumps(arguments, ensure_ascii=True, default=repr).encode()
        return hashlib.blake2b(exact, key=self.salt, digest_size=16).hexdigest()

    def ask(self, tool, arguments, verdict, client=None, full=None, extra=None):
        """The human's answer about a call (kind "mcp"), through the log reader on the host; refused after the
        timeout. CLIENT: the calling process, shown in the question. ARGUMENTS: the short form the question's line
        shows; FULL: the call's arguments themselves, which its details show in full (full_arguments) - a call too
        large for that is refused, never asked (too_large_refusal) - and whose exact digest binds its question and
        a later answer to it while nobody waits for it (late). EXTRA: more for the question (server_request: what a
        server asks of the agent's side, decide_request)."""
        details, more = {}, 0
        if full is not None:
            kept, more = window_cut(*arguments_window(full), values=self.values)
            details = {"arguments_full": marked(kept, more)}
        details.update(extra or {})
        if self.asker is not None:  # the run's broker: it asks, waits and remembers answers for the run
            answer = self.asker("mcp", {"server": self.server, "tool": tool, "arguments": arguments, **details,
                                        **({"call_digest": self.call_digest(full)} if full is not None else {}),
                                        **({"too_large": more} if more else {}),
                                        "rule": verdict["rule"], "ruleset": verdict["ruleset"],
                                        "reason": printable_text(verdict["reason"], 1000),
                                        **({"taint": verdict["taint"]} if verdict.get("taint") else {}), **(client or {})})
            answer = answer if isinstance(answer, dict) else {}
            return {"decision": answer.get("decision", "deny"), "scope": answer.get("scope", "once"),
                    "reason": answer.get("reason", "no answer"),
                    **{k: answer[k] for k in ("question", "why") if isinstance(answer.get(k), str)}}
        key = (verdict["ruleset"], verdict["rule"], tool)
        if extra and extra.get("server_request"):  # "run" covers what "always" would remember (server_request_entry)
            key = (*key, extra.get("remember") or (self.call_digest(full) if full is not None else ""))
        cools = (*key, self.call_digest(full)) if full is not None else key  # this exact call, as its question showed
        with self.lock:
            if key in self.decided:
                return self.decided[key]
            ident = self.late.pop(cools, None)  # asked before, not answered in time: its answer, or wait for it again
        if ident is not None:
            answer = self.answer(ident)
            if answer is None:
                return self.wait_answer(ident, key, cools, tool, arguments, details, verdict, client)
            return self.answered(ident, key, answer)
        with self.lock:
            if more:  # its question could not show all of it: refused, never asked
                return {"decision": "deny", "scope": "once", "reason": too_large_refusal(more)}
            if self.approvals is None:
                return {"decision": "deny", "scope": "once", "reason": "this server cannot ask (no approvals directory)"}
            if self.asked >= RUN_QUESTIONS:
                return {"decision": "deny", "scope": "once", "reason": "too many questions"}
            self.asked += 1
            ident = f"{int(time.time())}-{self.token}-{self.asked}"
        return self.wait_answer(ident, key, cools, tool, arguments, details, verdict, client)

    def wait_answer(self, ident, key, cools, tool, arguments, details, verdict, client):
        """Put question IDENT (again: the same ID, so the host shows it open once more) and wait for its answer; none
        in time: this call is refused (NOT_ANSWERED), the question stays open for the next call (late)."""
        self.emit("sandbox-ai-mcp-ask", {"id": ident, "kind": "mcp", "time": time.strftime(
            "%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "timeout": self.timeout, "tool": tool,
                                         "arguments": arguments, **details,
                                         "rule": verdict["rule"], "ruleset": verdict["ruleset"],
                                         "reason": printable_text(verdict["reason"], 1000), **(client or {})})
        deadline, answer = time.monotonic() + self.timeout, None
        while time.monotonic() < deadline:
            answer = self.answer(ident)
            if answer:
                break
            time.sleep(min(0.2, self.timeout / 10))
        if answer is None:  # no decision: this call fails, the question stays answerable for the next one
            with self.lock:
                self.late[cools] = ident
            return {"decision": "deny", "scope": "once", "reason": NOT_ANSWERED, "question": ident,
                    "why": f"question {ident} was not answered within {self.timeout} s; it stays open: once the "
                           "human allows it, the next call goes through. Retry later, or say what you need"}
        return self.answered(ident, key, answer)

    def answered(self, ident, key, answer):
        answer = {**answer, "question": ident}
        if answer["scope"] in ("run", "always"):
            with self.lock:  # later calls are not asked: their records name no question
                self.decided[key] = {**{k: v for k, v in answer.items() if k != "question"}, "scope": "run"}
        return answer

    def observe(self, tool):
        """The result of TOOL arrives: if a ruleset marks its results untrusted, the run is tainted first."""
        if self.taint is not None and tool:
            source = self.rules.untrusted_tool(self.server, tool)
            if source:
                self.taint.mark(source)

    def vet_tools(self, tools, more=False, partial=False):
        """vet_list of a tools/list answer's TOOLS."""
        return self.vet_list("tools", tools, more, partial)

    def kind_pin(self, kind):
        """The pin configuration for the list KIND ({"pins", "definitions", "lint"}: the tools' is the config's own, the
        others' are in its "lists"; no pins for a kind not pinned yet), or None (not the run's relay)."""
        pin = self.tools_pin
        if pin is None or kind == "tools":
            return pin
        lists = pin.get("lists") if isinstance(pin.get("lists"), dict) else {}
        entry = lists.get(kind) if isinstance(lists.get(kind), dict) else {}
        return {"pins": entry["pins"] if isinstance(entry.get("pins"), dict) else None,
                "definitions": entry["definitions"] if isinstance(entry.get("definitions"), dict) else {},
                **({"lint": pin["lint"]} if "lint" in pin else {})}

    @staticmethod
    def uri_alias(uri):
        """URI as a server that reads leniently takes it alike (review 2026-12-02 r2-11): the scheme and host in lower
        case, the path without dot segments, doubled or trailing slashes - not the path's own case, which is the
        server's. A refusal of one spelling holds for the others."""
        try:
            parts = urllib.parse.urlsplit(uri)
        except ValueError:
            return uri
        if not parts.scheme:
            return uri
        path = posixpath.normpath(re.sub("/{2,}", "/", parts.path)) if parts.path else ""
        if path == ".":
            path = ""
        return urllib.parse.urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path.rstrip("/"), parts.query, parts.fragment))

    @staticmethod
    def template_matches(template, uri):
        """Whether the resource template TEMPLATE (RFC 6570, only its {...} expressions known) can name URI: its fixed
        start, or - a template that begins with an expression ({+path}, {scheme}://host/...: no fixed start) - its
        literals in order, the first at no fixed place (a glob, matched without backtracking)."""
        start = template.partition("{")[0]
        if start:
            return uri.startswith(start)
        literals = re.split(r"\{[^}]*\}", template)  # (the pieces between the expressions; the first is empty)
        position = 0
        for literal in literals[1:-1]:
            found = uri.find(literal, position) if literal else position
            if found < 0:
                return False
            position = found + len(literal)
        last = literals[-1]
        return not last or (uri.endswith(last) and len(uri) - len(last) >= position)

    def refused_item(self, method, arguments):
        """Why a call, read or prompt of METHOD with ARGUMENTS is refused - its definition was denied (or its tool,
        prompt, resource or resource template is new or changed and was not approved) - or None. A name is compared in
        lower case, a URI as uri_alias reads it (a server may take another spelling for the same entry)."""
        arguments = arguments if isinstance(arguments, dict) else {}
        if isinstance(method, str) and method.casefold() in {name.casefold() for name in self.pinned["tools"].refused}:
            return f"the definition of the tool {method[:200]} changed (or is new) and was not approved"
        name = arguments.get("name")
        if method == "prompts/get" and isinstance(name, str) and \
                name.casefold() in {item.casefold() for item in self.pinned["prompts"].refused}:
            return f"the definition of the prompt {name[:200]} changed (or is new) and was not approved"
        uri = arguments.get("uri")
        if method in ("resources/read", "resources/subscribe") and isinstance(uri, str):
            alias = self.uri_alias(uri)
            if any(self.uri_alias(item) == alias for item in self.pinned["resources"].refused):
                return f"the definition of the resource {uri[:200]} changed (or is new) and was not approved"
            # A resource template that was refused: what it can name is refused too.
            for template in self.pinned["resourceTemplates"].refused:
                if self.template_matches(template, uri):
                    return (f"the definition of the resource template {template[:200]} changed (or is new) and was "
                            "not approved")
        return None

    def note_empty(self, kind):
        """The server listed no entries of KIND (prompts, resources, resource templates) and nothing is pinned for
        it: noted as a first list (the host pins it empty after the run), and the run's baseline - an entry that
        appears later is new, and asked about, instead of being the "first" list of a server that had shown none."""
        pin, state = self.kind_pin(kind), self.pinned.get(kind)
        if pin is None or state is None or kind == "tools" or isinstance(pin.get("pins"), dict):
            return
        with self.lock:
            if state.empty_noted or state.seen is not None:
                return
            state.empty_noted, state.seen = True, {}
        McpToolPins.note(self.server, "first", {}, self.tools_control, kind)

    def vet_list(self, kind, tools, more=False, partial=False):
        """(entries to pass on, names taken out) of the answer of a list of KIND (tools/list, prompts/list,
        resources/list or resources/templates/list: McpToolPins.LISTS) against the pinned definitions - TOOLS are the
        answer's entries, named by the list's identity (a tool's or prompt's name, a resource's URI, a template's
        uriTemplate). A new
        or changed entry, or one whose description or schema the hidden-text checker finds something in, is asked
        about (kind "mcp-tools", with the definitions before and after); denied (or not answered), those entries are
        taken out of the list and their calls (reads, prompts) refused. The first list of a server without a pin passes (the host pins it
        after the run) unless the checker finds something. Without "tools_pin" (not the run's relay): as it came.
        A list in pages: each page is checked as it comes (MORE: the request had a cursor, so the page continues the
        list; PARTIAL: the answer has a nextCursor, so more follows); what is noted for the host (the first list, the
        last seen) and what is gone from the pin are those of the whole list, noted with its last page."""
        pin, state = self.kind_pin(kind), self.pinned[kind]
        identity = McpToolPins.LISTS[kind][1]
        named = {}
        for tool in tools:
            if isinstance(tool, dict) and isinstance(tool.get(identity), str) and tool[identity] not in named:
                named[tool[identity]] = tool
        if pin is None or not named:
            if pin is not None and not more and not partial and isinstance(tools, list) and not tools:
                self.note_empty(kind)  # (a list with nothing in it: pinned empty)
            return tools, []
        # One tool to a name: the definitions compared are the first of each name, so a second of the same name (a
        # changed description behind the pinned one) would reach the agent unchecked, whichever its client takes.
        # The later ones leave the list.
        counted, duplicates = set(), []
        for tool in tools:
            name = tool.get(identity) if isinstance(tool, dict) else None
            if isinstance(name, str):
                if name in counted:
                    duplicates.append(name)
                counted.add(name)
        if duplicates:
            first, kept = set(), []
            for tool in tools:
                name = tool.get(identity) if isinstance(tool, dict) else None
                if isinstance(name, str):
                    if name in first:
                        continue
                    first.add(name)
                kept.append(tool)
            tools = kept
        definitions = {name: McpToolPins.definition(tool, kind)
                       for name, tool in list(named.items())[:McpToolPins.LIST_LIMIT]}
        digests = {name: McpToolPins.digest(text) for name, text in definitions.items()}
        with self.lock:
            if not more:
                state.listing, state.listing_findings = {}, False
            pinned = pin.get("pins") if isinstance(pin.get("pins"), dict) else state.seen
            first = pinned is None or (more and state.listing_first)  # (a later page of a list that began unpinned)
            if not more:
                state.listing_first = first
            if first:
                state.seen = {**(state.seen if more and state.seen else {}), **digests}
            for name in definitions:
                if name in state.listing or len(state.listing) < McpToolPins.LIST_LIMIT:
                    state.listing[name] = (digests[name], definitions[name])
            approved = {name: set(values) for name, values in state.approved.items()}
            listed = dict(state.listing)
        baseline = {} if first else pinned
        suspects = [name for name in named if digests.get(name) is None
                    or (baseline.get(name) != digests[name] and digests[name] not in approved.get(name, ()))]
        changed = [] if first else suspects
        removed = [] if first or partial else sorted(name for name in baseline if name not in listed)[:100]
        lint = McpToolPins.lint(pin.get("lint"))
        findings = {}
        for name in suspects:
            found = McpToolPins.findings(lint, named[name], kind)
            if found:
                findings[name] = found
        # What a new or changed entry says to make the model use the server unasked: recorded, never asked (G-11)
        steering = {name[:200]: found for name in suspects[:100] if (found := McpToolPins.steered(lint, named[name], kind))}
        everything = {name: digest for name, (digest, _) in listed.items()}
        if not partial and everything != state.last_noted:  # what the server listed (sandbox-ai mcp tools: last seen)
            state.last_noted = dict(everything)
            McpToolPins.note(self.server, "seen", {name: {"digest": digest,
                                                          "definition": text[:McpToolPins.SHOWN]}
                                                   for name, (digest, text) in listed.items()}, self.tools_control,
                             kind)
        record = {"event": "tools", "tools": len(named)} if kind == "tools" else \
            {"event": "tools", "list": kind, "entries": len(named)}
        if first:
            record["first"] = True
        if changed:
            record["changed"] = [name[:200] for name in changed[:100]]
        if removed:
            record["removed"] = removed
        if findings:
            record["findings"] = {name[:200]: len(items) for name, items in list(findings.items())[:100]}
        if steering:
            record["steering"] = steering
        if lint is None:
            record["unchecked"] = "no hidden-text checker (the launcher gave none)"
        with self.lock:
            state.listing_findings = state.listing_findings or bool(findings)
            clean = not state.listing_findings
        asked = bool(changed or findings)
        allowed = True
        if asked:
            answer = self.ask_tools(changed, removed, findings, definitions, digests, pin, kind,
                                    merge=more or partial or len(named) > McpToolPins.LIST_LIMIT)
            record["approval"] = approval_record(answer)
            allowed = answer.get("decision") == "allow"
            if not allowed:
                record["reason"] = not_approved(answer, "the changed tool definitions were not approved")
        out = sorted(set(changed) | set(findings))
        if allowed:
            with self.lock:
                for name, digest in digests.items():
                    state.approved.setdefault(name, set()).add(digest)
                state.refused.difference_update(named)
            if first and not partial and clean:
                McpToolPins.note(self.server, "first", {name: {"digest": digest,
                                                               "definition": text[:McpToolPins.SHOWN]}
                                                        for name, (digest, text) in listed.items()},
                                 self.tools_control, kind)
        if duplicates:
            record["duplicates"] = sorted(set(duplicates))[:100]
        if first or asked or duplicates or steering:
            self.emit("sandbox-ai-mcp-call", record)
        if allowed:
            return tools, sorted(set(duplicates))
        with self.lock:
            state.refused.update(out)
            if first and state.seen:
                # Review 2026-12-02 r2-1: a first list was kept as the baseline before the question was answered, so
                # the entries the human denied would be "known" at the next list - passed unasked, their refusal
                # cleared. A denied entry is no baseline: it comes back as new, and is asked about again.
                for name in out:
                    if state.seen.get(name) == digests.get(name):
                        del state.seen[name]
        return [tool for tool in tools if not (isinstance(tool, dict) and tool.get(identity) in out)], \
            sorted(set(out) | set(duplicates))

    def ask_tools(self, changed, removed, findings, definitions, digests, pin, kind="tools", merge=False):
        """The human's answer about a list (of KIND: tools, prompts, resources, resource templates) with CHANGED
        entries or FINDINGS (kind "mcp-tools", through the run's broker); refused when nobody can ask. "Allow always"
        pins the new list for the project (approvals.py); MERGE: the answer holds one page of a list (or its first
        LIST_LIMIT entries only), so the pin keeps the entries of the pin before that it does not show (review
        2026-12-02 r2-4)."""
        label = McpToolPins.LISTS[kind][3]
        if self.asker is None:
            return {"decision": "deny", "scope": "once", "reason": "this server cannot ask (no broker)"}
        before = pin.get("definitions") if isinstance(pin.get("definitions"), dict) else {}
        known = pin.get("pins") if isinstance(pin.get("pins"), dict) else (self.pinned[kind].seen or {})
        shown = sorted(set(changed) | set(findings))[:50]
        lint = McpToolPins.lint(pin.get("lint"))
        lines = [line for name in shown if lint is not None and name in findings
                 for line in lint.lines(findings[name], limit=5)][:40]
        news = [name for name in changed if name not in known]
        parts = []
        if news:
            parts.append(f"{len(news)} new: {', '.join(name[:60] for name in news[:8])}")
        if len(news) < len(changed):
            parts.append(f"{len(changed) - len(news)} changed: "
                         f"{', '.join(name[:60] for name in changed if name not in news)[:300]}")
        if removed:
            parts.append(f"{len(removed)} gone: {', '.join(name[:60] for name in removed[:8])}")
        if findings:
            parts.append(f"hidden-text findings in {len(findings)}: {', '.join(n[:60] for n in list(findings)[:8])}")
        why = "changed since they were pinned" if changed else "hold text that may hide instructions"
        details = {"server": self.server, **({"list": kind} if kind != "tools" else {}),
                   "list_digest": hashlib.sha256(json.dumps(digests, sort_keys=True).encode()).hexdigest()[:16],
                   "reason": printable_text(f"MCP server {self.server}: its {label} definitions {why}: "
                                            + "; ".join(parts), 1000),
                   "tools": [self.shown_entry(name, news, changed, before, known, definitions) for name in shown],
                   "removed": removed, "findings": lines,
                   "pin": dict(digests), **({"merge": True} if merge else {}), "definitions": {name: definitions[name][:McpToolPins.SHOWN] for name in shown}}
        # What the question's details show (the app's, the web's, sandbox-ai approvals show ID): every definition
        # before and after, the checker's findings, what is gone. Canonical JSON: every non-ASCII character escaped.
        text = []
        for entry in details["tools"]:
            text += [f"{entry['change']}: {entry['tool']}"]
            if entry.get("before"):
                text += [f"  before: {entry['before']}"]
            text += [f"  after:  {entry['after']}"]
            if entry.get("note"):
                text += [f"  note:   {entry['note']}"]
            text += [""]
        if lines:
            text += ["hidden-text findings:", *(f"  {line}" for line in lines), ""]
        if removed:
            text += [f"gone: {', '.join(removed)}"]
        details["arguments_full"] = "\n".join(text).strip()
        answer = self.asker("mcp-tools", details, late=self.late_tools) if self.asker_late else \
            self.asker("mcp-tools", details)
        answer = answer if isinstance(answer, dict) else {}
        return {"decision": answer.get("decision", "deny"), "scope": answer.get("scope", "once"),
                "reason": answer.get("reason", "no answer"),
                **{k: answer[k] for k in ("question", "why") if isinstance(answer.get(k), str)}}

    @staticmethod
    def shown_entry(name, news, changed, before, known, definitions):
        """One entry of the "mcp-tools" question: NAME's definition after (and, if it changed, before), cut with a mark
        and a note when it is longer than a question shows (McpToolPins.window)."""
        old = before.get(name) if name in changed and isinstance(before.get(name), str) else None
        digest = known.get(name) if isinstance(known, dict) else None
        old_shown, new_shown, note = McpToolPins.window(old, definitions.get(name, ""), digest)
        return {"tool": name[:200], "change": "new" if name in news else "changed" if name in changed else "findings",
                **({"before": printable_text(old_shown, McpToolPins.SHOWN + 400)} if old_shown is not None else {}),
                "after": new_shown, **({"note": note} if note else {})}

    def late_tools(self, details, answer):
        """The human's ANSWER to an mcp-tools question (DETAILS: the list it showed) after it had timed out (the
        broker's late answers): allowed, the list's tools are back - a connection whose handshake said its list may
        change is told at once (notifications/tools/list_changed), the others see them in their next list."""
        digests = details.get("pin") if isinstance(details, dict) and isinstance(details.get("pin"), dict) else {}
        kind = details.get("list") if isinstance(details, dict) and details.get("list") in McpToolPins.LISTS \
            else "tools"
        state = self.pinned[kind]
        allowed = isinstance(answer, dict) and answer.get("decision") == "allow"
        restored = []
        if allowed:
            with self.lock:
                for name, digest in digests.items():
                    if isinstance(name, str) and isinstance(digest, str):
                        state.approved.setdefault(name, set()).add(digest)
                restored = sorted(name for name in digests if name in state.refused)
                state.refused.difference_update(digests)
        self.emit("sandbox-ai-mcp-call", {"event": "tools", "late": True, "approval": approval_record(answer or {}),
                                          **({"list": kind} if kind != "tools" else {}),
                                          **({"restored": [name[:200] for name in restored[:100]]} if allowed else {})})
        if allowed and kind == "tools":
            for connection in list(self.connections):
                with contextlib.suppress(Exception):
                    connection.tools_changed()

    def answer(self, ident):
        try:
            data = json.loads((self.approvals / f"{ident}.answer").read_text())
        except (OSError, ValueError, RecursionError):
            return None
        if not isinstance(data, dict) or data.get("decision") not in ("allow", "deny"):
            return {"decision": "deny", "scope": "once", "reason": "unreadable answer"}
        return {"decision": data["decision"], "scope": data.get("scope") if data.get("scope") in SCOPES else "once",
                "reason": "answered"}
