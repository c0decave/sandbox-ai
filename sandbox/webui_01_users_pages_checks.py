# Part 1 of 5 of sandbox/webui.py: not a module. webui.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of webui.py.
def ready_fds(read, write=(), timeout=None):
    """(readable, writable) of the descriptors READ and WRITE within TIMEOUT seconds, as select.select's first two -
    for descriptors of any number: select() refuses those of 1024 and above (ValueError), which a web interface
    that has served many terminals and downloads reaches. A hang-up or an error counts as readable (the next read
    says which), as with select()."""
    poller, wanted = select.poll(), {}
    for items, mask in ((read, select.POLLIN | select.POLLPRI), (write, select.POLLOUT)):
        for item in items:
            fd = item if isinstance(item, int) else item.fileno()
            wanted.setdefault(fd, []).append((item, mask))
    for fd, entries in wanted.items():
        poller.register(fd, functools.reduce(lambda total, entry: total | entry[1], entries, 0))
    readable, writable = [], []
    for fd, events in poller.poll(None if timeout is None else max(0, int(timeout * 1000))):
        broken = events & (select.POLLHUP | select.POLLERR | select.POLLNVAL)
        for item, mask in wanted.get(fd, ()):
            if mask & select.POLLOUT:
                if events & select.POLLOUT or broken:
                    writable.append(item)
            elif events & (select.POLLIN | select.POLLPRI) or broken:
                readable.append(item)
    return readable, writable

def launch_log():
    """launchlog.py, the one copy of this process (launcher.log; DEBUG lines with SANDBOX_AI_DEBUG=1)."""
    loaded = sys.modules.get("sandbox_ai_launchlog")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launchlog", HERE / "launchlog.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        loaded = sys.modules.setdefault("sandbox_ai_launchlog", module)
    return loaded


LOG = launch_log()
# The client address of the request this thread answers (Service.respond sets it): an answer to a browser question
# relays its login's callback only for a browser on this machine (API.answer, oauth_relay.py).
REQUEST = threading.local()
STATIC = HERE / "web"
STATIC_FILES = {"index.html": "text/html; charset=utf-8", "app.js": "text/javascript; charset=utf-8",
                "i18n.js": "text/javascript; charset=utf-8",
                "app.css": "text/css; charset=utf-8", "themes.json": "application/json",
                "help.json": "application/json", "icon.svg": "image/svg+xml"}
# The texts of the languages added to English and German (web/lang/pl.js ...: i18n.js loads one when it is chosen).
LANGUAGE_FILES = {"pl.js": "text/javascript; charset=utf-8", "fi.js": "text/javascript; charset=utf-8"}
# The fonts of the help and the reading fonts (web/fonts, the same families as the desktop app's, fonts.json says
# where from); served from here only, never from another host.
FONT_FILES = {name: ("font/woff2" if name.endswith(".woff2") else "text/plain; charset=utf-8")
              for name in ("AtkinsonHyperlegibleNext-Regular.woff2", "AtkinsonHyperlegibleNext-Bold.woff2",
                           "AtkinsonHyperlegibleMono-Regular.woff2", "OpenDyslexic-Regular.woff2",
                           "OpenDyslexic-Bold.woff2", "Lexend-Regular.woff2", "Lexend-Bold.woff2",
                           "OFL-AtkinsonHyperlegibleNext.txt", "OFL-AtkinsonHyperlegibleMono.txt",
                           "OFL-OpenDyslexic.txt", "OFL-Lexend.txt")}
VENDOR_FILES = {"xterm.js": "text/javascript; charset=utf-8", "xterm.css": "text/css; charset=utf-8",
                "addon-fit.js": "text/javascript; charset=utf-8"}
DEFAULT_LISTEN = "127.0.0.1:8443"
USER_NAME = re.compile(r"[a-z][a-z0-9_.-]{0,31}")
START_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}")  # a start's name or id (START_ID)
NEW_START_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}")  # a name given to a start (SESSION_NAME)
MCP_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")
TOOLCHAIN_LINE = re.compile(r"[a-z0-9][a-z0-9_.+-]{0,63}(?:@[A-Za-z0-9][A-Za-z0-9._+-]{0,31})?")  # toolchain update's
# The words for an MCP server's /work (sandbox-ai's mcp_exchange.WORDS): exchange (the default), empty (only the server's),
# workspace (the project); the first two are always writable and take no mode.
MCP_WORK_WORDS = ("exchange", "empty", "workspace")
MCP_SESSION_WORDS = ("exchange", "empty")


def mcp_mount_word(target, source, mode):
    """TARGET=SOURCE[:MODE] of a --mount: no mode for the folders that are always writable (exchange, empty, and the
    default of /work, which is the exchange folder)."""
    if source in MCP_SESSION_WORDS or (source == "default" and target == "/work"):
        return f"{target}={source}"
    return f"{target}={source}:{mode}"
APPROVAL_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}")  # never a leading "-": read as an option there
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode")
# The agents of the commands that take fewer: sandbox-ai login (login.AGENTS) and plugins (plugins.py); a terminal
# for another one is refused here, not opened to fail there. A team's members are team.AGENTS (team_agents()).
LOGIN_AGENTS = ("claude", "codex", "opencode", "hermes", "qwen", "pi")
PLUGIN_AGENTS = ("claude", "codex", "opencode", "opencode2", "all")


def agent_words(agents=AGENTS):
    """"agent is claude, codex or opencode": the refusal naming AGENTS."""
    return f"agent is {', '.join(agents[:-1])} or {agents[-1]}"
MIN_PASSWORD = 12
SCRYPT = {"n": 1 << 15, "r": 8, "p": 1}
TOTP_PERIOD, TOTP_DIGITS = 30, 6
IDLE, LIFETIME = 30 * 60, 12 * 3600
TOTP_ADD_FOR = 10 * 60  # seconds the page's new TOTP secret is kept for its code (POST /api/me/totp)
BODY_LIMIT = 1 << 20
# In a command's words: the file that came with the request (Api.sent_file names it; no value of a request has a NUL).
SENT_FILE = "\0sent"
# (host, question) -> the state of a login allowed from a browser on another machine (Api.login_callback_paste), 64 kept
PASTED_STATES = {}
FRAME_LIMIT = 1 << 20
TERMINALS_PER_SESSION = 8
# A terminal's WebSocket: pinged every WS_PING seconds; a browser that sends nothing (not even the pong) for
# WS_DEADLINE seconds is gone, and one that takes nothing of the output for that long is dropped.
WS_PING, WS_DEADLINE = 30, 90
# Connections served at once, each a thread of its own (open terminals among them): one more is closed at once.
# One address holds at most MAX_PER_ADDRESS of them, so that a few slow clients cannot take every place.
MAX_CONNECTIONS = 64
MAX_PER_ADDRESS = 16
# Seconds between two lines of the log about connections refused for want of a place (the count of those between).
REFUSED_EVERY = 60
# Seconds a request may take from its first byte to the end of its headers (the TLS handshake too), and its body to
# arrive: a client that sends one byte every few seconds (under the per-read timeout) is cut off, not served for
# minutes. Each is a deadline for the whole of it (Reaper), not for one read.
HEAD_DEADLINE, BODY_DEADLINE = 10, 30
# Seconds an idle HTTP connection is kept: KEEPALIVE once it carried a session, GUEST_KEEPALIVE before (one that
# never logs in holds its thread a few seconds, not two minutes).
KEEPALIVE, GUEST_KEEPALIVE = 120, 10
SESSION_ENDED = "the session ended (logged out, idle too long, or its user changed): log in again"
COOKIE = "__Host-sandbox-ai"
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")


def config_dir():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "web"


def state_dir():
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "web"


def users_file():
    return config_dir() / "users.json"


def listen_file(pid=None):
    """Where the running service PID (default: this process) says which port it has - a record of its own, as two
    may run at once (loopback and the LAN): the launcher refuses --allow-host-port for each such port
    (agent_sandbox.web_service_ports). Before 0.1.98 every service wrote listen.json, and the second wrote over
    the first's port."""
    return config_dir() / f"listen-{pid or os.getpid()}.json"


_modules, _modules_lock = {}, threading.RLock()


def module(name):
    """sandbox-ai's module NAME, loaded once, under a lock: the handlers' threads ask for it at the same time, and
    each loaded a copy of its own (with its own locks and caches; the last one won)."""
    if name not in _modules:
        with _modules_lock:
            if name not in _modules:
                spec = importlib.util.spec_from_file_location(f"{name}_for_web", HERE / f"{name}.py")
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _modules[name] = loaded
    return _modules[name]


def printable(text):
    return module("hosts").printable(text)


def team_agents():
    """The agents a team may have as members: team.py's own list (team.AGENTS), never a copy of it."""
    return module("team").AGENTS


@functools.lru_cache(maxsize=1)
def team_line():
    """A line of team list: NAME  MEMBERS  WORKSPACE (the members of team_agents())."""
    agent = "(?:" + "|".join(map(re.escape, team_agents())) + ")"
    return re.compile(rf"(?P<name>[a-z0-9][a-z0-9_-]{{0,19}})\s+(?P<members>{agent}(?:, {agent})*)"
                      r"\s+(?P<workspace>/.*)")


def write_private(path, data):
    """DATA (bytes) to PATH, mode 0600 from the start, atomically; the directory 0700."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{secrets.token_hex(4)}.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


# --- passwords and TOTP -------------------------------------------------------------------------------------

def hash_password(password, salt=None, n=SCRYPT["n"], r=SCRYPT["r"], p=SCRYPT["p"]):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=128 << 20, dklen=32)
    return {"kdf": "scrypt", "n": n, "r": r, "p": p, "salt": base64.b64encode(salt).decode(),
            "hash": base64.b64encode(digest).decode()}


DUMMY = None  # a hash to check unknown users against, so that they take as long as known ones


def check_password(password, record):
    global DUMMY
    if record is None:
        DUMMY = DUMMY or hash_password("x" * MIN_PASSWORD)
        record, known = DUMMY, False
    else:
        known = True
    try:
        salt = base64.b64decode(record["salt"], validate=True)
        expected = base64.b64decode(record["hash"], validate=True)
        computed = hash_password(password, salt, record["n"], record["r"], record["p"])["hash"]
    except (KeyError, TypeError, ValueError):
        return False
    return hmac.compare_digest(base64.b64decode(computed), expected) and known


def new_totp_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def totp(secret, counter, digits=TOTP_DIGITS):
    """RFC 6238 (HMAC-SHA1) for COUNTER (time // period)."""
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    mac = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    value = (struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(value).zfill(digits)


def check_totp(secret, code, last_counter, now=None):
    """The counter CODE belongs to (the current period or one next to it), if it is newer than LAST_COUNTER (a
    code is accepted once), else None."""
    if not isinstance(code, str) or not re.fullmatch(r"\d{6}", code):
        return None
    current = int((time.time() if now is None else now) // TOTP_PERIOD)
    found = None
    for counter in (current - 1, current, current + 1):
        if hmac.compare_digest(totp(secret, counter), code) and counter > (last_counter or -1):
            found = counter
    return found


def otpauth_uri(user, secret):
    label = urllib.parse.quote(f"sandbox-ai:{user}")
    return (f"otpauth://totp/{label}?secret={secret}&issuer=sandbox-ai&algorithm=SHA1&digits={TOTP_DIGITS}"
            f"&period={TOTP_PERIOD}")


# --- users ------------------------------------------------------------------------------------------------

_users_lock = threading.Lock()


def load_users():
    path = users_file()
    try:
        document = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except RecursionError:  # (nested deeper than Python reads: damaged)
        raise ValueError(f"{path}: not valid JSON (nested too deeply)") from None
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from None
    if not isinstance(document, dict) or document.get("version") != 1 or not isinstance(document.get("users"), dict):
        raise ValueError(f"{path}: expected {{\"version\": 1, \"users\": {{...}}}}")
    if path.stat().st_mode & 0o077:
        raise ValueError(f"{path}: readable by others; chmod 600 it")
    return document["users"]


def save_users(users):
    write_private(users_file(), (json.dumps({"version": 1, "users": users}, indent=2) + "\n").encode())


@contextlib.contextmanager
def users_locked():
    """The users, read and written under a lock (this process's and the file's)."""
    lock = config_dir() / ".users.lock"
    lock.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with _users_lock, open(lock, "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        users = load_users()
        before = json.dumps(users, sort_keys=True)
        yield users
        if json.dumps(users, sort_keys=True) != before:
            save_users(users)


def users_unreadable(exc):
    """The answer when load_users() fails (users.json readable by others, or broken): a clear error for the browser,
    the details in the audit log only (the browser of anyone gets this answer, the file's path is none of its
    business)."""
    with contextlib.suppress(OSError):
        audit("users-unreadable", why=printable(exc)[:500])
    # (nobody can log in to fix it here: `web serve` and `web user ...` on the server ask to make it private - r9)
    return Refused(503, "the service cannot read its logins (users.json is readable by others or broken)",
                   code="users-unreadable")


# --- the audit log ----------------------------------------------------------------------------------------

AUDIT_PART = 16 << 20       # audit.jsonl is rotated at this size (statedirs.rotate: renamed and compressed beside it)
AUDIT_ARCHIVE = 256 << 20   # its compressed older parts kept; beyond, the oldest go


def rotation_time():
    """The time a rotated log's older part is named by (tests: their own)."""
    return time.time()


AUDIT_UNWRITTEN = []  # (the first failure of this process's audit log, said once)
TOTP_USED = {}  # {(user, its TOTP secret): the newest TOTP counter accepted by this process}: a code is accepted once even where
#                 users.json could not be written (a full disk) - login goes on, never a second use of that code


def audit(event, **fields):
    """EVENT (and FIELDS) appended to the audit log; True if written. A log that cannot be written - a full disk, a
    quota - is said once in the service's log and costs only its line: never the login, the action or its refusal
    (the storage check that frees the disk is behind them; disk-full audit 2027-01-01)."""
    try:
        audit_write(event, fields)
    except OSError as exc:
        if not AUDIT_UNWRITTEN:
            AUDIT_UNWRITTEN.append(str(exc))
            with contextlib.suppress(Exception):  # (the log itself on the full disk: the request goes on)
                LOG.error("webui", "the audit log cannot be written (its lines are lost until it can)", exc)
        return False
    if AUDIT_UNWRITTEN:
        AUDIT_UNWRITTEN.clear()
        with contextlib.suppress(Exception):  # (a note only: the request goes on)
            LOG.info("webui", "the audit log is written again")
    return True


def audit_write(event, fields):
    record = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event, **fields}
    path = state_dir() / "audit.jsonl"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=True) + "\n"
    for attempt in range(4):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, "a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            # Another process rotated the log while this one waited for the lock: the record goes into the new one.
            with contextlib.suppress(OSError):
                if os.stat(path, follow_symlinks=False).st_ino != os.fstat(fd).st_ino and attempt < 3:
                    continue
            if os.fstat(fd).st_size >= AUDIT_PART and attempt < 3:
                with contextlib.suppress(Exception):  # a log that cannot be rotated is written on
                    if module("statedirs").rotate(path, AUDIT_ARCHIVE, rotation_time()):
                        continue
            stream.write(line)
            return


# --- logins: rate limits and sessions ---------------------------------------------------------------------

class Limiter:
    """Failed logins per key (an address, an address with a user, a user): after FREE failures each further try
    waits, doubling up to MAXIMUM seconds; a success clears the key."""

    def __init__(self, free=5, first=30, maximum=900, clock=time.monotonic):
        self.free, self.first, self.maximum, self.clock = free, first, maximum, clock
        self.failures, self.lock = {}, threading.Lock()

    def wait(self, *keys):
        """Seconds until KEYS may try again (0: now)."""
        now = self.clock()
        with self.lock:
            return max([0] + [max(0, until - now) for key in keys for _, until in [self.failures.get(key, (0, 0))]])

    def failed(self, *keys, at_least=0):
        """One more failure for each of KEYS; AT_LEAST: the count it has at least now (FREE: it waits at once)."""
        now = self.clock()
        with self.lock:
            for key in keys:
                count, _ = self.failures.get(key, (0, 0))
                count = max(count + 1, at_least)
                delay = 0 if count < self.free else min(self.maximum, self.first * 2 ** (count - self.free))
                self.failures[key] = (count, now + delay)
            if len(self.failures) > 10000:  # an address flood must not grow it without bound
                for key in sorted(self.failures, key=lambda k: self.failures[k][1])[:5000]:
                    del self.failures[key]

    def succeeded(self, *keys):
        with self.lock:
            for key in keys:
                self.failures.pop(key, None)


def user_fingerprint(record):
    """What a session remembers of its user's record (the password hash and the TOTP secret, hashed): a removed or
    reset user (sandbox-ai web user remove|reset) ends the sessions made with the old record at their next request."""
    if not isinstance(record, dict):
        return None
    return hashlib.sha256(json.dumps([record.get("password"), record.get("totp")], sort_keys=True).encode()).hexdigest()


class Sessions:
    def __init__(self, idle=IDLE, lifetime=LIFETIME, clock=time.monotonic):
        self.idle, self.lifetime, self.clock = idle, lifetime, clock
        self.items, self.lock = {}, threading.Lock()

    @staticmethod
    def key(token):
        return hashlib.sha256(token.encode()).hexdigest()  # what an attacker with this memory could not reuse

    def new(self, user, address, fingerprint=None):
        token, now = secrets.token_urlsafe(32), self.clock()
        with self.lock:
            # Sessions past their limits are dropped here too: one that is never used again would stay for good.
            for key in [k for k, s in self.items.items()
                        if now - s["seen"] > self.idle or now - s["created"] > self.lifetime]:
                del self.items[key]
            self.items[self.key(token)] = {"user": user, "csrf": secrets.token_urlsafe(32), "created": now,
                                           "seen": now, "address": address, "terminals": 0, "user_record": fingerprint}
        return token

    def get(self, token, touch=True):
        """The session of TOKEN, or None (and gone) past its idle time or lifetime. TOUCH: this counts as the
        user's activity (a request); a terminal's check that its session still lives does not."""
        if not token:
            return None
        now = self.clock()
        with self.lock:
            session = self.items.get(self.key(token))
            if session is None:
                return None
            if now - session["seen"] > self.idle or now - session["created"] > self.lifetime:
                del self.items[self.key(token)]
                return None
            if touch:
                session["seen"] = now
            return session

    def drop(self, token):
        with self.lock:
            self.items.pop(self.key(token or ""), None)

    def left(self, session):
        """(seconds until SESSION ends without use, seconds until its lifetime ends)."""
        now = self.clock()
        return (max(0, int(self.idle - (now - session["seen"]))),
                max(0, int(self.lifetime - (now - session["created"]))))

    def current(self, token, users, touch=True):
        """The session of TOKEN while its user is still the one it was made for (USERS: load_users()), else None
        (and gone). TOUCH: as for get()."""
        session = self.get(token, touch)
        if session is not None and user_fingerprint(users.get(session["user"])) != session.get("user_record"):
            self.drop(token)
            return None
        return session


# --- what the browser may ask for ---------------------------------------------------------------------------

# The codes of the common refusals (Refused's CODE, the answer's "code" with its "params"): the page shows its own
# text for a code it knows (German too), with the service's English message below it; any other refusal is shown as
# its message. A code is never a reason to pass anything: it only says which of these it is.
ERROR_CODES = ("no-host", "confirm-needed", "bad-path", "bad-name", "host-unreachable", "timeout", "command-failed",
               "unknown-preset-value", "no-preset", "login-needed", "page-outdated", "too-many-logins", "busy",
               "changed-meanwhile", "nothing-checked", "host-too-old", "mcp-unsigned-catalog",
               "shared-wildcard", "mcp-unpublished", "mcp-build-asked", "mcp-unpublished-start", "secrets-locked",
               "secrets-missing", "vendor-failed", "doctor-again", "doctor-no-fix",
               # (0.2.87: the refusals a page meets most, in the page's words)
               "no-server", "which-logs", "nothing-to-change", "no-action", "question-gone", "project-unknown",
               "bad-url", "bad-version", "bad-plugin", "bad-prefix", "bad-secret-name", "users-unreadable",
               "answer-unreadable", "hosts-unreadable", "too-many-passwords", "wrong-password", "no-console",
               "console-service-only", "console-failed", "bundle-too-large", "not-this-page", "login-wrong",
               "too-many-terminals",
               # (0.2.87 dead-end round 2: what the page fixes right where it is refused)
               "host-key-changed", "key-refused", "not-installed", "ssh-secret-wrong", "no-primary-password",
               "image-missing", "no-vpn-profile",
               # (dead-end round 3: what a host lacks for a command, fixed in a terminal there from the refusal)
               "fix-there",
               # (review 3 of the session copy/move: a session of that name at the target - Replace it, right there)
               "session-taken",
               # (copy review 2026-12-29 R2: imported at the target, not started there - Start it there)
               "imported-not-started",
               # (dead-end round 4: a kept folder that overlaps - Resume without it; a stopped start - Resume it and
               # go on; an import whose folder is not on that host - its place typed right there)
               "folders-overlap", "start-stopped", "folder-not-there",
               # (dead-end round R25: an API key typed where the Claude setup token is asked for - Keep it as a secret)
               "api-key-not-setup-token",
               # (dead-end round 5: a start a canary paused - a dialog of its own that names the canary, then the
               # one explicit answer, POST .../canaries/NAME/resume {"canary": true}; a paused start - Resume it and
               # go on)
               "canary-paused", "start-paused", "restart-needed",
               # (weekly review 2026-12-27 R3-A, B22: a start whose supervisor is not up yet after the command's own
               # wait - Try again)
               "start-starting",
               # (weekly review 2026-12-27 R4, B11: a preset of that id there already - Replace it, right there)
               "preset-there",
               # (the package guard's page: a spec that is none, a package on the list of known malicious ones)
               "bad-package", "package-malicious",
               # (files through the service: an upload larger than allowed or than the disk's room, one that is not
               # kept any more, a file that is there already - Replace it)
               "upload-too-large", "no-space", "upload-gone", "file-there", "prompt-there",
               # (a connections filter the log cannot read: that field marked, never a Try again - r8 L8-3)
               "bad-filter",
               # (a TOTP app added from the page: the login has one already - the card goes; the secret shown is
               # not kept any more - Show its secret again, right there)
               "totp-there", "totp-secret-gone",
               # (dead-end R09: a start the page showed that is not on that host any more - the list read again)
               "no-start",
               # (dead-end R18: a login to give that is not kept there - made right there, then the give again; a
               # schedule whose run runs now - its start stopped after a question, then removed; a hook of that name
               # in the kit - Replace it)
               "login-missing", "schedule-running", "hook-there",
               # (dead-end R28: a delete of a session that runs - stopped and deleted after the row's one question)
               "start-running",
               # (disk-full audit 2027-01-01: a host's disk that is full - its storage check offered, run there)
               "disk-full")

# What a failed command said that the page has a fix for (Api.failed -> failure_code): no primary password yet (the
# page sets one and keeps the secret), an image not built (Build it), a server's token not kept (its value field).
NO_PASSWORD_SAID = re.compile(r"no primary password is set")
NO_PASSWORD_THERE = re.compile(r"sandbox-ai hosts run ([a-z0-9][a-z0-9_-]{0,31}) -- secrets password set")
IMAGE_MISSING_SAID = re.compile(r"not built (?:yet|here)[^\n]{0,120}?sandbox-ai build ((?:--[a-z-]+ )*[a-z0-9][a-z0-9_.-]{0,63})")
TOKEN_MISSING_SAID = re.compile(r"its token is not set: sandbox-ai secrets set ([A-Za-z_][A-Za-z0-9_]{0,63})")
# (audit r4, V5: launcher validate - the first is the earlier folder of the start, the second one added to it; V7:
# net.not_running's "NAME is stopped: ... sandbox-ai resume NAME" of a command for a running sandbox)
OVERLAP_SAID = re.compile(r"Workspaces must not overlap: (/[^\n]{0,1000}?) and (/[^\n\"]{0,1000})")
# (audit r5, U4: "NAME is stopped, and a workspace kept ...: start it first (sandbox-ai resume NAME)" of a read-only
# workspace add; "NAME does not run (stopped): ..." of a live kit or MCP attach)
STOPPED_SAID = re.compile(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9][A-Za-z0-9_.-]{0,39}) is stopped[:,] [^\n]{0,400}?"
                          r"sandbox-ai resume \1(?![A-Za-z0-9_.-])")
NOT_RUNNING_SAID = re.compile(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9][A-Za-z0-9_.-]{0,39}) does not run \(stopped\): ")


# (audit r5, U1/U2: fixes.canary_refusal's words - a start a canary paused, which nothing but the human's explicit
# answer lets run on; U4: the "NAME is paused" refusal of mode, net, workspace, ...)
# (round 6, G2: "was paused" - one stopped or ended with the canary unanswered, or a copy of it: fixes.CANARY_MARK)
CANARY_SAID = re.compile(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9][A-Za-z0-9_.-]{0,39}) (?:is|was) paused by a canary "
                         r"\(a planted credential was read or sent(?:: ([^\n]{0,300}?))?\): (?:to |it stays )")
PAUSED_SAID = re.compile(r"(?<![A-Za-z0-9_.-])(?:([A-Za-z0-9][A-Za-z0-9_.-]{0,39})|the sandbox) is paused: "
                         r"[^\n]{0,400}?sandbox-ai resume (?(1)\1|([A-Za-z0-9][A-Za-z0-9_.-]{0,39}))(?![A-Za-z0-9_.-])")


# (net_02.supervisor_up: "NAME is still starting: its supervisor does not answer yet (waited N s); see sandbox-ai list")
STARTING_SAID = re.compile(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9][A-Za-z0-9_.-]{0,39}) is still starting: its supervisor "
                           r"does not answer yet")


# (net.not_running's "no start named NAME; nothing runs (see sandbox-ai list)", logs and checkpoints alike: a start
# the page still showed that is not on that host any more - the page reads its list again; dead-end R09: Try again)
NO_START_SAID = re.compile(r"(?<![A-Za-z0-9_.-])no start named ([A-Za-z0-9][A-Za-z0-9_.-]{0,39})(?=[;( ]|$)")


# (sessions.delete's "Stop session NAME before deleting it": the page's Delete of a session that runs now - stopped
# first after one question, {"stop": true}; dead-end R28)
RUNNING_DELETE_SAID = re.compile(r"Stop session \S{1,200} before deleting it")
# (starts.act's refusal of a plain delete of a damaged start - its session.json cannot be read: "remove that directory
# with: sandbox-ai delete NAME --damaged --yes"; the page's Delete... of it asked first, so it goes with --damaged)
DAMAGED_DELETE_SAID = re.compile(r"\bis damaged \(see .{1,4200}sandbox-ai delete \S{1,200} --damaged --yes")


class DamagedStart(Exception):
    """A plain delete of the start NAME refused: it is damaged (DAMAGED_DELETE_SAID) - start_action deletes it so."""


HOST_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}")

# (disk-full audit 2027-01-01: what a command says of a full disk - Podman's, SQLite's and the OS's words, gc's and the
# launcher's own - before its fix block: the page offers that host's storage check, not a `sandbox-ai gc` to type)
DISK_FULL_SAID = re.compile(r"no space left on (?:the )?device|disk quota exceeded|database or disk is full|"
                            r"\bthe disk is full\b|a file system (?:sandbox-ai|Podman) writes is full", re.I)


def failure_code(args, status, said, host=None):
    """(code, params) of a failed sandbox-ai command (its words SAID) that the page can fix in place, else None."""
    said = str(said or "")
    found = CANARY_SAID.search(said)  # (first: whatever else the command said, nothing here answers for the human)
    if found:
        # (round 6, G7: a copy or move of HOST:NAME runs on this machine, the session is on HOST - the answer goes
        # there, POST /api/hosts/HOST/canaries/NAME/resume, never to "local")
        there = next((word[:-len(found[1]) - 1] for word in args if isinstance(word, str)
                      and word.endswith(":" + found[1]) and HOST_WORD.fullmatch(word[:-len(found[1]) - 1])), None)
        return "canary-paused", {"name": found[1], "what": (found[2] or "").replace('\\"', '"'),
                                 "said": f"{found[1]} is paused by a canary", "http": 409,
                                 **({"host": there} if there else {})}
    found = DISK_FULL_SAID.search(said)
    if found:  # (said once, its line first: never a line per item of it)
        start = said.rfind("\n", 0, found.start()) + 1
        line = said[start:].split("\n", 1)[0].strip()
        return "disk-full", {"said": line[:600] or said[:600], "http": 507, **({"host": host} if host else {})}
    if NO_PASSWORD_SAID.search(said):
        there = NO_PASSWORD_THERE.search(said)
        return "no-primary-password", ({"host": there[1]} if there else {})
    found = IMAGE_MISSING_SAID.search(said)
    if found:
        return "image-missing", {"target": found[1].split()[-1]}
    found = OVERLAP_SAID.search(said) if args[:1] == ["resume"] else None
    if found:
        words = [word for word in args if word != "--fix-plan"]
        return "folders-overlap", {"name": words[-1], "first": found[1], "second": found[2].rstrip(),
                                   "said": f"its folders {found[1]} and {found[2].rstrip()} overlap"}
    found = STOPPED_SAID.search(said) or NOT_RUNNING_SAID.search(said)
    if found:
        return "start-stopped", {"name": found[1], "said": f"{found[1]} is stopped", "http": 409}
    found = PAUSED_SAID.search(said)
    if found:
        name = found[1] or found[2]
        return "start-paused", {"name": name, "said": f"{name} is paused", "http": 409}
    found = STARTING_SAID.search(said)
    if found:
        return "start-starting", {"name": found[1], "said": f"{found[1]} is still starting", "http": 409}
    found = NO_START_SAID.search(said)
    if found:
        return "no-start", {"name": found[1], "said": f"no start named {found[1]}", "http": 404}
    found = TOKEN_MISSING_SAID.search(said)
    if found:
        return "secrets-missing", {"names": found[1], "here": ""}
    # (a secret the command names and that host does not keep - a VPN profile's account number, a login: audit r3,
    # W3 - by the launcher's own reading of its words, fixes.recognised)
    names = [item["name"] for item in module("fixes").recognised(said) if NET_REF.fullmatch(str(item.get("name")))]
    if names:
        return "secrets-missing", {"names": ",".join(names[:8]), "here": ""}
    fix = said_fix(said)
    if fix:
        ident, commands = fix
        if host is not None:
            remember_said(host, ident, commands)
        return "fix-there", {"fix": ident, "steps": plan_fix_steps({"commands": commands}),
                             "commands": " && ".join(shlex.join(c) for c in commands),
                             "said": said[:FIX_BLOCK.search(said).start()].strip()}
    return None


# What a refused command names as its fix (fixes.refusal: "What fixes it (copy these lines), then ...:" and the
# commands below it, two spaces in; a `hosts run` of another machine marks root's lines "on NAME: "): where every line
# is root's (sudo, podman, brew: a host package, the user's systemd session) or every line is sandbox-ai's own, the
# page runs them in a terminal of that host - kind fix-root or plan-fix - and does the refused thing again (audit r3,
# W1, W2). The commands stay here (SAID_FIXES, by an id of their words), never what the browser sends.
FIX_BLOCK = re.compile(r"^What fixes it \(copy these lines\)[^\n]*:\n((?:  \S[^\n]*(?:\n|$))+)", re.M)
FIX_LINE_THERE = re.compile(r"on [A-Za-z0-9][A-Za-z0-9_.-]{0,63}: ")
SAID_FIXES = {}  # {host: {fix id: (when, its commands)}}
SAID_FIXES_KEPT = 16  # per host


def said_fix(said):
    """(id, commands) of the fix block in what a refused command SAID, or None: no block, more than 8 lines, a line
    that is no words, or lines that are neither all root's nor all sandbox-ai's own."""
    found = FIX_BLOCK.search(str(said or ""))
    if not found:
        return None
    commands = []
    for line in found[1].splitlines():
        try:
            commands.append(shlex.split(FIX_LINE_THERE.sub("", line.strip(), count=1)))
        except ValueError:
            return None
    if not commands or len(commands) > 8 or not all(
            command and all(word and word.isprintable() for word in command) for command in commands):
        return None
    root = all(command[0] in DOCTOR_FIX_WORDS and len(command) > 1 for command in commands)
    if not root and not plan_fix_steps({"commands": commands}):
        return None
    words = "\0".join(" ".join(command) for command in commands)
    return "said:" + hashlib.sha256(words.encode("utf-8", "replace")).hexdigest()[:16], commands


def live_fix(found):
    """(id, commands, steps) of what a live refusal FOUND (launcher.live_refusal's JSON, code "fixes") names as its
    fix that a terminal of the page can do: the offered fixes' commands of sandbox-ai's own (STEPS: how many), else
    the needed ones that are all root's (a host package: STEPS 0, the fix-root terminal); None for another."""
    items = [item for item in found.get("fixes") or [] if isinstance(item, dict)] if isinstance(found, dict) else []
    for commands in ([command for item in items if item.get("verdict") == "offered"
                      for command in item.get("commands") or []],
                     [command for item in items if item.get("needed") for command in item.get("commands") or []]):
        if not commands or len(commands) > 8 or not all(
                isinstance(command, list) and command and all(isinstance(word, str) and word and word.isprintable()
                                                              for word in command) for command in commands):
            continue
        steps = plan_fix_steps({"commands": commands})
        if steps or all(command[0] in DOCTOR_FIX_WORDS and len(command) > 1 for command in commands):
            ident = "said:" + hashlib.sha256("\0".join(" ".join(c) for c in commands).encode()).hexdigest()[:16]
            return ident, commands, steps
    return None


def remember_said(host, ident, commands):
    """The fix IDENT (its COMMANDS) HOST's refused command named, kept for a terminal of the page."""
    now = time.monotonic()
    kept = {key: value for key, value in SAID_FIXES.get(host, {}).items() if now - value[0] <= DOCTOR_SEEN_FOR}
    kept.pop(ident, None)
    while len(kept) >= SAID_FIXES_KEPT:
        kept.pop(next(iter(kept)))
    SAID_FIXES[host] = {**kept, ident: (now, commands)}


def seen_fix(host, ident):
    """The commands of the fix IDENT of HOST as this service got them - from its last fix plan (FIXES_SEEN) or from
    what a refused command of that host said (SAID_FIXES) -, None when neither names it; Refused (doctor-again) when
    nothing recent enough is kept."""
    seen = FIXES_SEEN.get(host)
    plan = seen[1] if seen is not None and time.monotonic() - seen[0] <= DOCTOR_SEEN_FOR else None
    said = SAID_FIXES.get(host, {}).get(ident) if isinstance(ident, str) else None
    if said is not None and time.monotonic() - said[0] > DOCTOR_SEEN_FOR:
        said = None
    if not isinstance(ident, str) or (plan is None and said is None):
        raise Refused(409, "check what the start lacks again first", code="doctor-again")
    return said[1] if said is not None else plan.get(ident)

# What a command says when the encrypted secrets are locked (secret_store.locked_text, the LLM endpoint's and the SSH
# key's words): a refusal that carries it gets the code secrets-locked, and the page offers Unlock… right there.
LOCKED_WORDS = re.compile(r"the secrets are locked|\blocked\b[^\n]{0,200}sandbox-ai secrets unlock")

# What the page sends that only newer sandbox-ai versions know: (since, what, test of the argv). A host whose last
# status (hosts list, kept; never asked for this) names an older version is told so before anything runs there
# (newer_needed); an older one whose version is not known yet says so itself (argparse's "unrecognized arguments",
# "invalid choice"), which is told the same way (too_old_said).
def asks_allow(args):
    """ARGS start a sandbox with --ask allow, however written: an agent's start (its options up to "--") or a team's
    (`team start ... -- OPTIONS`)."""
    words = [str(word) for word in args]
    if words[:2] == ["team", "start"]:
        words = words[words.index("--") + 1:] if "--" in words else []
    elif words[:1] and words[0] in AGENTS:
        words = words[1:words.index("--")] if "--" in words else words[1:]
    else:
        return False
    return any(word in ("--ask=allow", "-Q=allow") or (word in ("--ask", "-Q") and following == "allow")
               for word, following in zip(words, words[1:] + [""]))


def team_start_words(args):
    """The words of a `team start` ARGS before its "--" (its own options and NAME), else []."""
    return args[2:args.index("--") if "--" in args else len(args)] if args[:2] == ["team", "start"] else []


def with_beyond_the_trio(args):
    """A start (or a team's options) with --with another agent than Claude Code, Codex and OpenCode, or with --with
    behind one of the others: the team image's layers (0.1.98)."""
    trio = {"claude", "codex", "opencode"}
    values = [name.strip() for value in [args[i + 1] for i, x in enumerate(args[:-1]) if x in ("--with", "-wa")] +
              [x[len("--with="):] for x in args if x.startswith("--with=")] for name in value.split(",")
              if name.strip()]
    return bool(values) and (bool(set(values) - trio) or bool(args[:1]) and args[0] in AGENTS and args[0] not in trio)


# The release `sandbox-ai browser start` and `service add` ship in (browser_live.py, service_live.py).
LIVE_COMPONENTS_SINCE = (0, 2, 26)  # (the release browser start and service add came with)
ADDRESS_BY_NAME_SINCE = (0, 2, 29)  # (the release address_by_name came with)
MCP_NET_SETTINGS_SINCE = (0, 2, 81)  # (the release mcp_egress_default, mcp_tls_check, --network session, --tls-check came with)
REDACT_ACTIVITY_SINCE = (0, 2, 76)  # (the release the default redact_activity and the start option came with)
USAGE_LIMITS_SINCE = (0, 2, 77)  # (the release the default usage_limits and sandbox-ai llm limits came with)
USAGE_SHOW_SINCE = (0, 2, 83)  # (the release usage_limits "show" came with: what is left, or the share used)
PENTEST_PROFILES_SINCE = (0, 2, 77)  # (the release the pentest profiles and the default pentest_profile came with)
WIRE_VIEW_SINCE = (0, 2, 84)  # (logs --connections --wire: the requests and answers as they went over the wire)
# (logs --connections --kind, --content-type, --size, --time, --outcome=problems: the app's filters, 0.2.89)
CONN_FILTERS_SINCE = (0, 2, 89)
RESPONSE_PANE_SINCE = (0, 2, 77)  # (the release the defaults response_body_limit, response_media and tls_debug came with)
PACKAGES_SYNC_SINCE = (0, 2, 76)  # (the release packages update and the default packages_sync came with)
# The release the update timer rebuilds the outdated images in use (the default images_refresh) - set by the lead at
# the merge
IMAGES_REFRESH_SINCE = (0, 2, 89)
# The release outdated --update runs one at a time and in the background (--background, --follow, --stop) - set by
# the lead at the merge
OUTDATED_RUN_SINCE = (0, 2, 91)
# The release a resume offers what the last run released for the run with (keep --last-run, resume --again ...,
# again_at_resume) - set by the lead at the merge
AGAIN_AT_RESUME_SINCE = (0, 2, 33)  # (the release again_at_resume and resume --again came with)
# The release mcp attach|start --restart and mode --restart take the same answer (--again, --again-only, --no-again) in,
# and keep NAME --last-run lists what the restart of a running session offers - set by the lead at the merge
RESTART_AGAIN_SINCE = (0, 2, 55)
# The release a start that reads no project file lacks what you kept 'always' in it, and says so (keep --kept-always,
# resume --take-kept, --no-take-kept) - set by the lead at the merge
KEPT_ALWAYS_SINCE = (0, 2, 78)
# The release mode --restart and mcp attach|start --restart take --take-kept, --no-take-kept in, and agents add --restart
# and agents swap every answer of a restart (review 2026-12-21 R2-2, R2-7) - set by the lead at the merge
RESTART_ANSWERS_SINCE = (0, 2, 89)
WHY_SINCE = (0, 2, 34)  # (the release sandbox-ai why came with: main.py's "why" is in Release 0.2.34)
# A question's domain, and a name it only claims, released from it (approvals allow ID --domain) - set by the lead at
# the merge
RELEASE_FROM_QUESTION_SINCE = (0, 2, 47)
# Every port of a question's address released from it (approvals allow ID --address, as net allow --allow-net) - set
# by the lead at the merge
ADDRESS_FROM_QUESTION_SINCE = (0, 2, 86)
# Whose HTTPS and HTTP the proxy reads the name of first, switched while it runs (net peek: ARTEX's off) - set by
# the lead at the merge
PEEK_SINCE = (0, 2, 86)
# The release session parts lists what runs for a start (its "components": proxy, VPN, browser, Cairn, services, ...)
# - set by the lead at the merge
RUNNING_PARTS_SINCE = (0, 2, 49)
# The release Tor Browser as the sandbox's browser ships in (--browser torbrowser, browser start NAME torbrowser) -
# set by the lead at the merge
TORBROWSER_SINCE = (0, 2, 50)
# The release the decisions per kind of question ship in (--decide, approvals allow|deny --all-of-kind, approvals kinds,
# the default "decide") - set by the lead at the merge
DECIDE_KINDS_SINCE = (0, 2, 54)
# The release the DNS blocklists (sandbox-ai dns-lists) ship in - set by the lead at the merge
DNS_LISTS_SINCE = (0, 2, 54)
# The release a decision for one host (--decide pushes@HOST, approvals kinds RUN pushes@HOST=allow --keep, approvals allow
# ID --all-of-kind --host --keep) ships in - set by the lead at the merge
PUSH_HOST_SINCE = (0, 2, 70)
# The release the supply-chain check (sandbox-ai supply-chain check) ships in - set by the lead at the merge
SUPPLY_CHAIN_SINCE = (0, 2, 71)
# The release the cloud providers (sandbox-ai llm providers, llm add --provider openrouter|mistral|melious) ship in -
# set by the lead at the merge
CLOUD_PROVIDERS_SINCE = (0, 2, 72)
# The release the storage clean-up in depth (gc --report, --keep-per-project, --models, the default prune_caches) ships
# in - set by the lead at the merge
STORAGE_REPORT_SINCE = (0, 2, 73)
# The release the URL guard's decisions (--decide proxy-requests, embedded-urls, relays, exfil, the attack patterns xss,
# sqli, path-traversal, command-injection, destructive-http, destructive-sql, test-actions; approvals
# kinds RUN KIND@HOST=VALUE) ship in - set by the lead at the merge
URL_GUARD_SINCE = (0, 2, 76)
# The release a server's untrusted certificate is mirrored and lifted by (--decide untrusted-certs@HOST, --upstream-ca,
# net allow --upstream-ca / --no-inspect during the run) - set by the lead at the merge
UNTRUSTED_CERTS_SINCE = (0, 2, 78)
# The release untrusted-certs takes allow-logins in (logins and keys to an unverified server; the model provider only where
# its very host is named) - set by the lead at the merge
UNTRUSTED_LOGINS_SINCE = (0, 2, 89)
URL_GUARD_KINDS = ("proxy-requests", "embedded-urls", "relays", "exfil", "test-actions", "xss", "sqli", "path-traversal",
                   "command-injection", "destructive-http", "destructive-sql")  # (untrusted-certs: UNTRUSTED_CERTS_SINCE)


def decide_names_url_guard(text):
    """The JSON TEXT of a default decide ({KEY: VALUE}) names a decision of the URL guard (a kind of URL_GUARD_KINDS, with
    or without @HOST): what a host older than URL_GUARD_SINCE would refuse as no decision."""
    try:
        found = json.loads(text)
    except (TypeError, ValueError, RecursionError):
        return False
    return isinstance(found, dict) and any(isinstance(key, str) and key.partition("@")[0] in URL_GUARD_KINDS
                                           for key in found)


SERVICES_SINCE = (0, 2, 89)  # cap= files= filter= cmd= entrypoint=, pcap, bench, logs --service, service restart|files|get
SWAP_SINCE = (0, 2, 91)  # --swap at a start, limits --swap
LIMITS_KEEP_SINCE = (0, 2, 92)  # limits --keep (its later starts too) and --tmp-size


def swap_given(args):
    """True when ARGS (a start's, or limits') set the swap: --swap SIZE (0.2.91)."""
    return any(x == "--swap" or str(x).startswith("--swap=") for x in args)


def services_newer(args):
    """True when ARGS (a start's, or service add's) hold a --service value with what 0.2.89 brought."""
    values = [x[len("--service="):] for x in args if x.startswith("--service=")]
    values += [args[i + 1] for i, x in enumerate(args[:-1]) if x == "--service"]
    if args[:2] == ["service", "add"] and args[-1:]:
        values.append(args[-1])
    return any(re.search(r"(?:^[a-z0-9-]+:|,)(?:cap|files|filter|cmd|entrypoint)=", str(value))
               or str(value).partition(":")[0] in ("pcap", "bench") for value in values)


MODE_OPEN_SINCE = (0, 2, 91)  # the security mode open (everything allowed) - set by the lead at the merge


def mode_open_named(args):
    """ARGS choose the security mode open (a start's --mode, mode RUN open, defaults set mode open, --member-mode)."""
    words = [str(word) for word in args]
    return (words[:1] == ["mode"] and "open" in words[1:]) or words[:4] == ["defaults", "set", "mode", "open"] or any(
        (word in ("--mode", "--mode-at-least", "-mo") and words[index + 1:index + 2] == ["open"])
        or word in ("--mode=open", "--mode-at-least=open")
        or (word.startswith("--member-mode=") and word.endswith("=open")) for index, word in enumerate(words))


PENTEST_MODE_SINCE = (0, 2, 91)  # Pentest Mode of a running sandbox (sandbox-ai pentest RUN) - set by the lead at the merge
FOLDER_BROWSE_SINCE = (0, 2, 91)  # folder browse: any folder of a host for a chooser (older: folders of a place)
STOP_REPLACE_SINCE = (0, 2, 91)  # schedule remove --stop, kits add-hook --replace (dead-end R18)
NEWER = (
    (FOLDER_BROWSE_SINCE, "listing any of its folders with files and links (folder browse)",
     lambda a: a[:2] == ["folder", "browse"]),
    (STOP_REPLACE_SINCE, "a schedule removed while a run of it runs (schedule remove --stop)",
     lambda a: a[:2] == ["schedule", "remove"] and "--stop" in a),
    (STOP_REPLACE_SINCE, "a hook of the kit replaced (kits add-hook --replace)",
     lambda a: a[:2] == ["kits", "add-hook"] and "--replace" in a),
    (MODE_OPEN_SINCE, "the security mode open (everything allowed: --mode open, mode RUN open, the default mode open)",
     mode_open_named),
    (PENTEST_MODE_SINCE, "Pentest Mode of a running sandbox (sandbox-ai pentest RUN)", lambda a: a[:1] == ["pentest"]),
    (UNTRUSTED_LOGINS_SINCE, "logins and keys to a server whose certificate nobody verified (untrusted-certs=allow-logins)",
     lambda a: any("untrusted-certs" in x and x.endswith("=allow-logins") for x in a)
     or (a[:3] == ["defaults", "set", "decide"] and len(a) > 3 and '"allow-logins"' in a[3])),
    (SWAP_SINCE, "a swap limit of its own (--swap at a start, limits --swap)", swap_given),
    (LIMITS_KEEP_SINCE, "new limits kept for the later starts (limits --keep)",
     lambda a: a[:1] == ["limits"] and "--keep" in a),
    (UNTRUSTED_CERTS_SINCE, "a server's untrusted or revoked certificate (--upstream-ca, untrusted-certs and revocation "
                            "decisions, net allow --no-inspect during the run)",
     lambda a: any(x.startswith("--upstream-ca") or x.partition("@")[0].partition("=")[0] in ("untrusted-certs", "revocation")
                   for x in a) or (a[:2] in (["net", "allow"], ["net", "revoke"]) and any(
                       x == "--no-inspect" or x.startswith("--no-inspect=") for x in a))),
    (URL_GUARD_SINCE, "the URL guard's decisions (proxy requests, URLs in requests, relays, exfiltration services, "
                      "test actions: approvals kinds RUN KIND@HOST=VALUE, the default decide)",
     lambda a: (a[:2] == ["approvals", "kinds"] and any(x.partition("@")[0].partition("=")[0] in URL_GUARD_KINDS
                                                         for x in a[2:]))
     or (a[:3] == ["defaults", "set", "decide"] and len(a) > 3 and decide_names_url_guard(a[3]))),
    (STORAGE_REPORT_SINCE, "the storage report and the clean-up of old starts and caches (gc --report, "
                           "--keep-per-project, --models, the default prune_caches)",
     lambda a: (a[:1] == ["gc"] and any(x in ("--report", "--models") or x.startswith("--keep-per-project")
                                        for x in a))
     or (a[:1] == ["defaults"] and a[1:3] in (["set", "prune_caches"], ["unset", "prune_caches"]))),
    (CLOUD_PROVIDERS_SINCE, "the cloud providers OpenRouter, Mistral and Melious (llm providers, llm add --provider)",
     lambda a: a[:2] == ["llm", "providers"] or (a[:2] == ["llm", "add"] and any(
         x == "--provider" or x.startswith("--provider=") for x in a))),
    (SUPPLY_CHAIN_SINCE, "the supply-chain check (sandbox-ai supply-chain check)",
     lambda a: a[:1] == ["supply-chain"]),
    (PUSH_HOST_SINCE, "the decision for the pushes to one host (--decide pushes@HOST, approvals allow --all-of-kind "
                      "--host --keep)",
     lambda a: (a[:2] in (["approvals", "allow"], ["approvals", "deny"]) and "--host" in a)
     or (a[:2] == ["approvals", "kinds"] and ("--keep" in a or any(x.startswith("pushes@") for x in a)))),
    (DECIDE_KINDS_SINCE, "the decisions per kind of question (approvals allow|deny --all-of-kind, approvals kinds, "
                         "--decide, the default decide)",
     lambda a: (a[:1] == ["approvals"] and ("--all-of-kind" in a or a[1:2] == ["kinds"]))
     or (a[:1] == ["defaults"] and a[1:3] in (["set", "decide"], ["unset", "decide"]))),
    (DNS_LISTS_SINCE, "the DNS blocklists (sandbox-ai dns-lists, --dns-lists)",
     lambda a: a[:1] == ["dns-lists"] or any(x == "--dns-lists" or x.startswith("--dns-lists=") for x in a)),
    (TORBROWSER_SINCE, "Tor Browser as the sandbox's browser (--browser torbrowser, sandbox-ai browser start NAME "
                       "torbrowser, sandbox-ai build torbrowser)",
     lambda a: "torbrowser" in a and (a[:1] in (["browser"], ["build"]) or any(
         x in ("--browser", "-bw") for x in a) or "--browser=torbrowser" in a)),
    (RUNNING_PARTS_SINCE, "what runs for a start (sandbox-ai session parts)", lambda a: a[:2] == ["session", "parts"]),
    (RELEASE_FROM_QUESTION_SINCE, "a question's domain released from it (approvals allow --domain)",
     lambda a: a[:2] == ["approvals", "allow"] and "--domain" in a),
    (PEEK_SINCE, "whose HTTPS and HTTP the proxy reads the name of first (net peek)", lambda a: a[:2] == ["net", "peek"]),
    (ADDRESS_FROM_QUESTION_SINCE, "every port of a question's address (approvals allow --address)",
     lambda a: a[:2] == ["approvals", "allow"] and "--address" in a),
    (WHY_SINCE, "why a start ended (sandbox-ai why)", lambda a: a[:1] == ["why"]),
    (AGAIN_AT_RESUME_SINCE, "what a session's last run released for the run, offered again at its resume (keep "
                            "--last-run, resume --again, --again-only, --no-again, the default again_at_resume)",
     lambda a: (a[:1] == ["keep"] and "--last-run" in a)
     or (a[:1] == ["resume"] and any(x in ("--again", "--no-again") or x.startswith("--again-only") for x in a))
     or (a[:1] == ["defaults"] and a[1:3] in (["set", "again_at_resume"], ["unset", "again_at_resume"]))),
    (KEPT_ALWAYS_SINCE, "what you kept 'always' that a start does not read (keep --kept-always, resume --take-kept, "
                        "--no-take-kept)",
     lambda a: (a[:1] == ["keep"] and "--kept-always" in a)
     or (a[:1] == ["resume"] and any(x in ("--take-kept", "--no-take-kept") for x in a))),
    (RESTART_AGAIN_SINCE, "what a restart releases again for the run (mcp attach, mcp start and mode --restart with "
                          "--again, --again-only, --no-again)",
     lambda a: a[:1] in (["mcp"], ["mode"]) and any(x in ("--again", "--no-again") or x.startswith("--again-only")
                                                    for x in a)),
    (RESTART_ANSWERS_SINCE, "the answers of a restart (mode, mcp attach|start --restart with --take-kept, "
                            "--no-take-kept; agents add --restart and agents swap with --again, --again-only, "
                            "--no-again, --take-kept, --no-take-kept)",
     lambda a: (a[:1] in (["mcp"], ["mode"]) and any(x in ("--take-kept", "--no-take-kept") for x in a))
     or (a[:1] == ["agents"] and a[1:2] in (["add"], ["swap"]) and any(answer_kind(x) for x in a))),
    (PACKAGES_SYNC_SINCE, "the copy of the known malicious packages built and refreshed daily (packages update, the "
                          "default packages_sync)",
     lambda a: a[:2] == ["packages", "update"]
     or (a[:1] == ["defaults"] and a[1:3] in (["set", "packages_sync"], ["unset", "packages_sync"]))),
    (IMAGES_REFRESH_SINCE, "the images in use rebuilt by the update timer when outdated (the default images_refresh)",
     lambda a: a[:1] == ["defaults"] and a[1:3] in (["set", "images_refresh"], ["unset", "images_refresh"])),
    (IMAGES_REFRESH_SINCE, "what runs and has an update taken by kind (outdated --only)",
     lambda a: a[:1] == ["outdated"] and any(x.startswith("--only") for x in a)),
    (OUTDATED_RUN_SINCE, "an update of what runs followed again (outdated --follow, --stop)",
     lambda a: a[:1] == ["outdated"] and any(x in ("--follow", "--stop") for x in a)),
    (MCP_NET_SETTINGS_SINCE, "the way out of egress-all MCP servers (the defaults mcp_egress_default and mcp_tls_check, "
                             "mcp add|set --network session, --tls-check)",
     lambda a: (a[:1] == ["defaults"] and a[1:3] in (["set", "mcp_egress_default"], ["unset", "mcp_egress_default"],
                                                    ["set", "mcp_tls_check"], ["unset", "mcp_tls_check"]))
     or (a[:2] == ["mcp", "add"] and ("--network=session" in a or any(x.startswith("--tls-check") for x in a)))),
    (ADDRESS_BY_NAME_SINCE, "an address released because its name is (approvals allow --name, the default "
                            "address_by_name)",
     lambda a: (a[:1] == ["approvals"] and a[1:2] == ["allow"] and "--name" in a)
     or (a[:1] == ["defaults"] and a[1:3] in (["set", "address_by_name"], ["unset", "address_by_name"]))),
    (LIVE_COMPONENTS_SINCE, "the sandbox's own browser and a service for a running start (sandbox-ai browser "
                              "start, service add)", lambda a: a[:1] in (["browser"], ["service"])),
    ((0, 2, 25), "an MCP server kept to the targets you released (mcp allow, --network targets, --allow-host, "
                 "--allow-given)",
     lambda a: a[:1] == ["mcp"] and (a[1:2] == ["allow"] or (a[1:2] and a[1] in ("add", "set") and (
         any(x in ("--allow-host", "--allow-given", "--no-allow-given") or x.startswith("--allow-host=") for x in a)
         or any(x in ("--network", "-n") and a[i + 1:i + 2] == ["targets"] for i, x in enumerate(a))
         or "--network=targets" in a)))),
    ((0, 2, 24), "the default privacy_writes (which writes the privacy check asks about) and net resume-writes",
     lambda a: (a[:1] == ["defaults"] and a[1:3] in (["set", "privacy_writes"], ["unset", "privacy_writes"]))
     or a[:2] == ["net", "resume-writes"]),
    # (0.2.21: the release this ships in is not known yet; the first after 0.2.20)
    ((0, 2, 21), "the default privacy_rules (the folder of your own privacy rules) and privacy-check --text",
     lambda a: (a[:1] == ["defaults"] and a[1:3] in (["set", "privacy_rules"], ["unset", "privacy_rules"]))
     or (a[:1] == ["privacy-check"] and any(x in ("--text", "-t") or x.startswith("--text=") for x in a))),
    # (0.2.18: the release this ships in is not known yet; the first after 0.2.16)
    ((0, 2, 18), "what a run got, saved into its project file at its stop (sandbox-ai keep, stop --keep, "
                 "--no-keep, the default keep_at_stop)",
     lambda a: a[:1] == ["keep"] or (a[:1] in (["stop"], ["team"]) and any(x in ("--keep", "--no-keep") for x in a))
     or (a[:1] == ["defaults"] and a[1:3] in (["set", "keep_at_stop"], ["unset", "keep_at_stop"]))),
    ((0, 2, 8), "agents added while a session runs (sandbox-ai agents)", lambda a: a[:1] == ["agents"]),
    ((0, 2, 8), "a team made of a running start and its members added or removed while it runs (team from-session, "
                "add-member, remove-member)",
     lambda a: a[:1] == ["team"] and a[1:2] and a[1] in ("from-session", "add-member", "remove-member")),
    ((0, 2, 5), "a start's own logs (logs NAME --supervisor, --launcher, --mcp-calls)",
     lambda a: a[:1] == ["logs"] and any(x in ("--supervisor", "--launcher", "--mcp-calls", "--list") for x in a)),
    # (0.2.2: the release the agent intro came with)
    ((0, 2, 2), "the default agent_intro (whether a start tells its agent what its sandbox has)",
     lambda a: a[:1] == ["defaults"] and a[1:3] in (["set", "agent_intro"], ["unset", "agent_intro"])),
    ((0, 1, 213), "llm share, unshare and sync (an LLM server for all hosts)",
     lambda a: a[:2] in (["llm", "share"], ["llm", "unshare"], ["llm", "sync"])),
    ((0, 1, 196), "mcp add --build (an MCP server its catalog has no signed image of, built from its source)",
     lambda a: a[:2] == ["mcp", "add"] and any(x in ("--build", "--build-plan") for x in a)),
    ((0, 1, 168), "net allow --allow-shared-wildcard (a wildcard below a shared service, after its confirmation)",
     lambda a: a[:2] == ["net", "allow"] and any(x.startswith("--allow-shared-wildcard=") for x in a)),
    ((0, 1, 98), "--with an agent beyond Claude Code, Codex and OpenCode", with_beyond_the_trio),
    ((0, 1, 98), "team members openhands, nanobot, letta, opencode2, pi and omp", lambda a: any(
        x.startswith("--agents=") and set(x[len("--agents="):].split(",")) & {"openhands", "nanobot", "letta",
                                                                              "opencode2", "pi", "omp", "vibe", "zcode"}
        for x in team_start_words(a))),
    ((0, 1, 98), "team start --role, --member-model, --member-llm, --member-mode, --dry-run and --no-config for every "
                 "member", lambda a: any(
        x.startswith(("--role=", "--member-model=", "--member-llm=", "--member-mode=")) or x == "--dry-run"
        for x in team_start_words(a)) or (a[:2] == ["team", "start"] and "--no-config" in a[a.index("--"):]
                                          if "--" in a else False)),
    (SERVICES_SINCE, "a service's capabilities, files, filter and command (--service ...,cap= files= filter= cmd= "
                     "entrypoint=, the templates pcap and bench)", services_newer),
    (SERVICES_SINCE, "a service's logs, restart and files (logs --service, service restart|files|get)",
     lambda a: (a[:1] == ["logs"] and "--service" in a) or a[:2] in (["service", "restart"], ["service", "files"],
                                                                     ["service", "get"])),
    ((0, 2, 89), "the fix plan of a resume (resume NAME --fix-plan: what it lacks, asked about in the page)",
     lambda a: a[:1] == ["resume"] and "--fix-plan" in a),
    ((0, 1, 217), "the fix plan of a start (--fix-plan, --fix-only: what it lacks, asked about in the page)",
     lambda a: any(x in ("--fix-plan", "--fix-only") for x in a[:a.index("--") if "--" in a else len(a)])),
    ((0, 1, 99), "sandbox-ai board export and import", lambda a: a[:1] == ["board"]),
    ((0, 1, 99), "sandbox-ai checkpoint", lambda a: a[:1] == ["checkpoint"]),
    ((0, 1, 99), "sandbox-ai session memory, files and export", lambda a: a[:1] == ["session"] and
     a[1:2] in (["memory"], ["files"], ["export"])),
    ((0, 2, 76), "a session's saved options taken out without a start (session options --drop-option)",
     lambda a: a[:2] == ["session", "options"] and any(x.startswith("--drop-option") for x in a)),
    # (weekly review 2026-12-27 R3-A, B13: the web's New from... - the app's New from this sandbox)
    ((0, 2, 73), "a new sandbox or a preset of yours from a session's settings (session new-from, session preset)",
     lambda a: a[:2] in (["session", "new-from"], ["session", "preset"])),
    ((0, 1, 193), "a session's state (session import, duplicate, export --with-workspace)",
     lambda a: a[:2] in (["session", "import"], ["session", "duplicate"]) or (
         a[:2] == ["session", "export"] and "--with-workspace" in a)),
    ((0, 1, 97), "sandbox-ai shell", lambda a: a[:1] == ["shell"]),
    ((0, 1, 96), "team start --vpn, --member-vpn and --allow-shared-openvpn", lambda a: any(
        x.startswith(("--vpn=", "--member-vpn=")) or x == "--allow-shared-openvpn" for x in team_start_words(a))),
    ((0, 1, 96), "team members hermes, dsh, qwen and goose", lambda a: any(
        x.startswith("--agents=") and set(x[len("--agents="):].split(",")) - {"claude", "codex", "opencode"}
        for x in team_start_words(a))),
    ((0, 1, 95), "mcp catalog --json", lambda a: a[:2] == ["mcp", "catalog"] and "--json" in a),
    ((0, 1, 95), "mcp add --env NAME=VALUE and NAME@SECRET", lambda a: a[:2] == ["mcp", "add"] and any(
        x.startswith("--env=") and re.search(r"[=@]", x[len("--env="):]) for x in a)),
    ((0, 1, 80), "--ask allow", asks_allow),
    ((0, 1, 78), "approvals allow --no-open", lambda a: a[:2] == ["approvals", "allow"] and "--no-open" in a),
    ((0, 1, 98), "approvals list --state", lambda a: a[:2] == ["approvals", "list"] and "--state" in a),
    ((0, 1, 78), "wizard trust --list, --show and --digest", lambda a: a[:2] == ["wizard", "trust"] and any(
        x in ("--list", "--show") or x.startswith("--digest") for x in a)),
    ((0, 1, 78), "wizard models --url", lambda a: a[:2] == ["wizard", "models"] and any(x.startswith("--url") for x in a)),
    ((0, 1, 79), "llm status", lambda a: a[:2] == ["llm", "status"]),
    ((0, 1, 79), "wizard models --status", lambda a: a[:2] == ["wizard", "models"] and "--status" in a),
    ((0, 1, 78), "workspace add --name", lambda a: a[:2] == ["workspace", "add"] and any(x.startswith("--name") for x in a)),
    ((0, 1, 78), "limits --show", lambda a: a[:1] == ["limits"] and "--show" in a),
    ((0, 1, 78), "the default name_style", lambda a: a[:1] == ["defaults"] and a[1:3] in (["set", "name_style"],
                                                                                         ["unset", "name_style"])),
    ((0, 1, 78), "net show --keep-all", lambda a: a[:2] == ["net", "show"] and "--keep-all" in a),
    ((0, 1, 78), "mcp attach --live and --helper", lambda a: a[:2] == ["mcp", "attach"] and (
        "--live" in a or any(x.startswith("--helper") for x in a))),
    ((0, 1, 78), "mcp detach", lambda a: a[:2] == ["mcp", "detach"]),
    ((0, 1, 98), "the primary password of the secrets (secrets status, unlock, lock, password)",
     lambda a: a[:1] == ["secrets"] and a[1:2] and a[1] in ("status", "unlock", "lock", "password")),
    ((0, 1, 98), "kits host-list, host-show and host-import (what the agents there have of their own)",
     lambda a: a[:1] == ["kits"] and a[1:2] and a[1].startswith("host-")),
    ((0, 1, 78), "plugins marketplaces", lambda a: a[:2] == ["plugins", "marketplaces"]),
    ((0, 1, 117), "the update mode (sandbox-ai update mode)", lambda a: a[:2] == ["update", "mode"]),
    ((0, 1, 159), "a search in the session files (session files --search, --text)",
     lambda a: a[:2] == ["session", "files"] and any(x.startswith(("--search", "--text")) for x in a)),
    ((0, 1, 146), "a file marked as a login or key (session files|memory --show-secret)",
     lambda a: a[:1] == ["session"] and "--show-secret" in a),
    ((0, 1, 146), "an export with its logins and keys (session export --include-secrets)",
     lambda a: a[:2] == ["session", "export"] and "--include-secrets" in a),
    ((0, 1, 151), "the storage check (gc --check, --only, --compact-transcripts)", lambda a: a[:1] == ["gc"] and any(
        x in ("--check", "--only", "--compact-transcripts") for x in a)),
    ((0, 1, 151), "the storage check's defaults (storage_...)", lambda a: a[:1] == ["defaults"] and a[1:2] in (
        ["set"], ["unset"]) and a[2:3] and a[2].startswith("storage_")),
    (REDACT_ACTIVITY_SINCE, "the default redact_activity", lambda a: a[:1] == ["defaults"] and a[1:3] in (
        ["set", "redact_activity"], ["unset", "redact_activity"])),
    (USAGE_SHOW_SINCE, "usage_limits \"show\" (the share used instead of what is left)",
     lambda a: a[:3] == ["defaults", "set", "usage_limits"] and len(a) > 3 and '"show"' in a[3]),
    (USAGE_LIMITS_SINCE, "the default usage_limits", lambda a: a[:1] == ["defaults"] and a[1:3] in (
        ["set", "usage_limits"], ["unset", "usage_limits"])),
    (WIRE_VIEW_SINCE, "the requests and answers as they went over the wire (logs --connections --wire)",
     lambda a: a[:1] == ["logs"] and "--connections" in a and "--wire" in a),
    (CONN_FILTERS_SINCE, "the filters kind, content type, size, time, the outcome problems, every host but one and "
                         "several methods of the connection log (logs --connections --kind, --content-type, --size, "
                         "--time, --outcome=problems, --host=!HOST, --method=A,B)",
     lambda a: a[:1] == ["logs"] and "--connections" in a and any(
         x.startswith(("--kind=", "--content-type=", "--size=", "--time=", "--host=!", "--host=-")) or
         x == "--outcome=problems" or (x.startswith("--method=") and "," in x) for x in a)),
    (WIRE_VIEW_SINCE, "the search and filters of the connection log (logs --connections --grep, --host, --method, "
                      "--status, --outcome, --protocol)",
     lambda a: a[:1] == ["logs"] and "--connections" in a and any(
         x.startswith(("--grep", "--host=", "--method=", "--status=", "--outcome=", "--protocol=")) for x in a)),
    (WIRE_VIEW_SINCE, "a request as a curl command, a Python or Ruby script, a hex dump (logs --connections --as)",
     lambda a: a[:1] == ["logs"] and "--connections" in a and any(x.startswith("--as=") for x in a)),
    (WIRE_VIEW_SINCE, "the default tcp_capture_limit (the capture of connections that are no HTTP)",
     lambda a: a[:1] == ["defaults"] and a[1:3] in (["set", "tcp_capture_limit"], ["unset", "tcp_capture_limit"])),
    (RESPONSE_PANE_SINCE, "the answers of the connection log (logs --connections --response, --proxy)",
     lambda a: a[:1] == ["logs"] and "--connections" in a and ("--response" in a or "--proxy" in a)),
    (RESPONSE_PANE_SINCE, "the defaults response_body_limit, response_media and tls_debug",
     lambda a: a[:1] == ["defaults"] and a[1:2] and a[1] in ("set", "unset") and a[2:3] and a[2] in (
         "response_body_limit", "response_media", "tls_debug")),
    (PENTEST_PROFILES_SINCE, "the default pentest_profile", lambda a: a[:1] == ["defaults"] and a[1:3] in (
        ["set", "pentest_profile"], ["unset", "pentest_profile"])),
    ((0, 1, 146), "the default hide_secrets", lambda a: a[:1] == ["defaults"] and a[1:3] in (["set", "hide_secrets"],
                                                                                            ["unset", "hide_secrets"])),
    ((0, 1, 78), "plugins --marketplaces-only", lambda a: a[:1] == ["plugins"] and "--marketplaces-only" in a),
    ((0, 1, 78), "kits enable-plugin, disable-plugin, remove-marketplace and import-marketplace",
     lambda a: a[:1] == ["kits"] and a[1:2] and a[1] in KIT_NEW_ACTIONS),
    ((0, 1, 78), "plugins and marketplaces of the default kit changed by sandbox-ai kits",
     lambda a: a[:1] == ["kits"] and a[1:2] and a[1] in KIT_DEFAULT_ACTIONS and "--" in a
     and a[a.index("--") + 1:a.index("--") + 2] == ["default"]),
)


UPDATE_MODES = ("off", "notify", "download", "auto")  # updates.py MODES
OUTDATED_MODES = ("off", "notify", "ask", "auto")  # outdated.py MODES
OUTDATED_KEYS = {"mcp": "mcp_update_mode", "toolchain": "toolchain_update_mode"}  # outdated.py KEYS
UPDATE_WINDOW = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9](-([01][0-9]|2[0-3]):[0-5][0-9])?")


def version_text(key):
    return ".".join(str(part) for part in key)


# What a restart may start with besides (a live browser's or service's restart words: browser_live, service_live).
# The doctor's last list of checks per host, as this service got it (GET .../doctor: the page's): a check's fix that
# needs root runs in a terminal with the commands that host's own doctor gave (doctor_fix_argv), never the browser's.
DOCTOR_SEEN = {}
DOCTOR_SEEN_FOR = 1800  # seconds
DOCTOR_FIX_WORDS = ("sudo", "podman", "brew")
# The doctor's "podman machine" check (macOS) names its commands in the hint only: they are its fix here, run in the
# doctor-fix terminal of that host as its other Podman fixes are (dead-end round 2, W2). A machine that was stopped
# for a change is started again.
MACHINE_COMMAND = re.compile(r"podman machine (?:init|start|stop|set)(?: (?:--?[A-Za-z][A-Za-z-]*(?:=[A-Za-z0-9_.:/-]+)?|"
                             r"[A-Za-z0-9_.:/-]+))*")


def machine_fix(check):
    """CHECK (one of the doctor's results) with a "fix" of its own where it is the Podman machine's and its hint
    names the commands (podman machine init/start/stop/set ...), else CHECK as it is."""
    if not (isinstance(check, dict) and check.get("check") == "podman machine" and check.get("status") in ("fail", "warn")
            and not isinstance(check.get("fix"), dict) and isinstance(check.get("hint"), str)):
        return check
    hint = re.sub(r"\([^)]*\)", "", check["hint"])
    commands = [found.group().split() for found in MACHINE_COMMAND.finditer(hint)]
    if not commands:
        return check
    if commands[0][2] == "stop" and commands[-1][2] != "start":
        commands.append(["podman", "machine", "start", *commands[0][3:4]])
    return {**check, "fix": {"kind": "host", "name": "podman-machine", "commands": commands, "verdict": "offered",
                             "missing": f"podman machine: {printable(str(check.get('detail') or ''))[:200]}"}}
FIXES_SEEN = {}  # the same of a start's fix plan (POST .../fix-plan): {host: (when, {fix id: its commands})}  # (a host package, the user's ID ranges and systemd session, Podman's)

# What the package guard's and the secret guard's questions name for "every run of the project" (their "allow"): only
# these commands, with the package's spec or the values' WHAT@HOST, run with --project the folder of the run that asked.
GUARD_ALLOW = (re.compile(r"sandbox-ai (packages) allow ((?:npm|pypi|crates|go):[A-Za-z0-9@][A-Za-z0-9@/._+~-]{0,213}"
                          r"(?:@[A-Za-z0-9][A-Za-z0-9.+_!-]{0,63})?)"),
               re.compile(r"sandbox-ai (secret-guard) allow ((?:[a-z0-9][a-z0-9_.-]{0,63}@[A-Za-z0-9*][A-Za-z0-9.*-]{0,252}"
                          r" ?){1,8})"))


def guard_allow_argv(text):
    """The argv of a guard question's "allow" TEXT ("sandbox-ai packages allow pypi:requests", "sandbox-ai
    secret-guard allow github-token@example.org ..."), else Refused (400)."""
    for pattern in GUARD_ALLOW:
        found = pattern.fullmatch(text.strip()) if isinstance(text, str) else None
        if found:
            return [found[1], "allow", *found[2].split()]
    raise Refused(400, "the question names nothing to allow in every run of the project")


NET_RESTART = ("--address-by-name", "--ask", "--allow-host", "--allow-domain", "--allow-shared-wildcard", "--allow-tcp",
               "--allow-udp", "--allow", "--nameserver", "--allow-host-port", "--api-key", "--git-token-env",
               "--git-token-file", "--git-token-secret", "--no-inspect", "--upstream-ca")
# The options of a restart that take no value (a pair [OPTION, true]): Claude's central setup token, which a running
# start whose proxy cannot give it takes at its restart (login give --setup-token: session_login's restart words).
RESTART_FLAGS = ("--auth-setup-token",)
RESTART_WITH = ("--browser", "--browser-control", "--browser-profile", "--browser-tor-security", "--service",
                "--backend", "--vpn", "--artex-port",  # (--artex-port: ARTEX's console on a free port, from its card)
                # (what is set up only when a sandbox starts, given to a running one by its restart: audit r3, W5)
                "--identity", "--publish", "--gpu",
                # (every option the launcher's own restart words name - live_refusal's "restart", which the page
                # sends back as they came: a folder, an MCP server, an agent, a kit, a variable; live round 7, H1.
                # tests/test_web_restart_words.py reads the launcher for them: one it names and this lacks fails)
                "--workspace", "--mcp", "--helper", "--with", "--kit", "--secret-env", "--mcp-limits", "--mcp-mount",
                "--drop-option",
                # (that folder read-only: `workspace add --ro`'s restart - r8 W8-1, it came back writable)
                "--workspace-read-only",
                # (what `net allow` cannot give a running sandbox - a wildcard with real DNS or --ask off, a host port
                # or an API key in a run of an older sandbox-ai: its restart with them, dead-end round R06)
                *NET_RESTART, *RESTART_FLAGS)
# what such an option widens, asked first as its own route asks it (NEEDS_CONFIRM's action)
RESTART_WIDENS = {"--workspace": "workspace-writable", "--mcp": "mcp-attach", "--helper": "agents-add",
                  "--with": "agents-add", "--kit": "kits-attach",
                  **{option: "net-allow" for option in NET_RESTART if option != "--ask"}}


def restart_value(option, value):
    """VALUE of a restart's OPTION as the option's own route checks it (a folder: path_or_remote; a server's, an
    agent's, a kit's name), else one printable word; Refused (400) for another."""
    if option in RESTART_FLAGS:
        if value is not True:
            raise Refused(400, f"restart_with takes {option} as [{option}, true]")
        return None
    if option in ("--workspace", "--workspace-read-only"):
        return path_or_remote(value, "a workspace")
    if option == "--ask" and value != "on":  # (a restart asks again; one that answers for you is a start's own)
        raise Refused(400, "restart_with takes --ask on only")
    wanted = {"--mcp": MCP_NAME.fullmatch, "--kit": KIT_NAME.fullmatch,
              "--helper": AGENTS.__contains__, "--with": AGENTS.__contains__}.get(option)
    if not (isinstance(value, str) and re.fullmatch(r"[!-~]{1,3900}", value) and not value.startswith("-")
            and (wanted is None or wanted(value))):
        raise Refused(400, f"restart_with takes {', '.join(RESTART_WITH)}, each with one value")
    return value


def restart_with(pairs, body=None, name=""):
    """[--OPTION=VALUE] of PAIRS ([[option, value]], at most 8): options of RESTART_WITH, each value one printable word
    (restart_value); a flag of RESTART_FLAGS as [option, true], the word alone. BODY: the request - what an option widens (RESTART_WIDENS) is asked first, as its own route."""
    if not (isinstance(pairs, list) and len(pairs) <= 8):
        raise Refused(400, "restart_with is a list of [option, value]")
    words = []
    for pair in pairs:
        if not (isinstance(pair, list) and len(pair) == 2 and isinstance(pair[0], str) and pair[0] in RESTART_WITH):
            raise Refused(400, f"restart_with takes {', '.join(RESTART_WITH)}, each with one value")
    read_only = {restart_value(option, value) for option, value in pairs if option == "--workspace-read-only"}
    for pair in pairs:
        value = restart_value(pair[0], pair[1])
        if pair[0] == "--workspace" and value in read_only:
            pass  # (a folder that comes read-only widens nothing a writable one would: not asked as one)
        elif body is not None and pair[0] in RESTART_WIDENS:
            confirmed(body, RESTART_WIDENS[pair[0]], f"{value} to {name}" if name else value)
        words.append(pair[0] if value is None else f"{pair[0]}={value}")
    return words


def too_old(host, version, what, since=None):
    """The refusal of a command HOST's sandbox-ai (VERSION, or None: not known) does not know."""
    needed = f" (it came with {version_text(since)})" if since else ""
    return Refused(409, f"sandbox-ai {version or ''}{' ' if version else ''}on {host} does not know {what}{needed}",
                   code="host-too-old",
                   params={"host": host, "version": version or "", "what": what})


def takes_open_only(host):
    """True when the sandbox-ai on HOST knows `approvals allow|deny --open-only` (r3 M6): this machine's copy, or a host
    whose kept version is as new as RESTART_ANSWERS_SINCE; not known or older: False (sent without it, as before)."""
    hosts = module("hosts")
    if host == hosts.LOCAL:
        return True
    _, key = hosts.known_version(host)
    return bool(key) and key >= RESTART_ANSWERS_SINCE


def follows_updates(host):
    """True when the sandbox-ai on HOST runs outdated --update in the background (OUTDATED_RUN_SINCE): this machine's
    copy, or a host whose kept version is as new; not known or older: False (sent without it, as before)."""
    hosts = module("hosts")
    if host == hosts.LOCAL:
        return True
    _, key = hosts.known_version(host)
    return bool(key) and key >= OUTDATED_RUN_SINCE


def checked_version(host, since, runner=None):
    """(version, key) of HOST's sandbox-ai for a gate at SINCE: its kept status's; one that says older and was read
    longer than STATUS_TTL ago is asked again first, through RUNNER (Api.runner's form) - a host updates itself
    (update mode auto, its own update, pip) without this machine's status knowing (hosts.verified_version, R2B-2)."""
    hosts = module("hosts")
    version, key = hosts.known_version(host)
    if key and key < since and hasattr(hosts, "verified_version"):
        age = hosts.status_age(host)
        if age is not None and not 0 <= age < hosts.STATUS_TTL:
            command = (lambda name, args, timeout: runner(name, args, timeout=timeout)) if runner else None
            version, key = hosts.verified_version(host, since, command=command)
    return version, key


def newer_needed(host, args, runner=None):
    """A refusal when HOST's sandbox-ai is known to be older than what ARGS need (NEWER), else None. A stale kept
    status is asked again (through RUNNER) before it refuses (checked_version)."""
    hosts = module("hosts")
    if host == hosts.LOCAL:
        return None
    for since, what, test in NEWER:
        if test(list(args)):
            version = hosts.older_than(host, since)
            if version:
                version, key = checked_version(host, since, runner) if hasattr(hosts, "status_age") and \
                    hosts.status_age(host) is not None else (version, hosts.version_key(version))
                if key and key < since:
                    return too_old(host, version, what, since)
    return None


def too_old_said(host, args, status, err):
    """A refusal when HOST's sandbox-ai refused ARGS, which hold what only newer versions know (NEWER), as argparse
    refuses what it does not know (status 2: "unrecognized arguments", "invalid choice", or "the following arguments
    are required" where an older parser reads a newer form's words otherwise, as 0.1.77's `wizard trust --list` and
    `mcp attach --helper`): the page then says to update it, not just the usage line."""
    if host == module("hosts").LOCAL or status != 2 or not re.search(
            r"unrecognized arguments|invalid choice|the following arguments are required", err or ""):
        return None
    found = next(((since, what) for since, what, test in NEWER if test(list(args))), None)  # other callers read
    if not found:  # such a refusal themselves (doctor)
        return None
    version, key = module("hosts").known_version(host)
    if key and key >= found[0]:
        # (a host known to have it refused the words for another reason: its own refusal, never an update to offer -
        # weekly review 2026-12-27 R3-A, B2: "sandbox-ai 0.2.89 on HOST does not know ...", Update, the same again)
        return None
    return too_old(host, version, found[1])


class Refused(Exception):
    """STATUS and MESSAGE for the browser; CONFIRM: the NEEDS_CONFIRM action the request lacks the confirmation of
    (the answer names it, so a page whose view was out of date asks for exactly that); CODE (one of ERROR_CODES) and
    PARAMS ({name: text}): which common refusal it is, for the page's own words."""

    def __init__(self, status, message, confirm=None, code=None, params=None):
        super().__init__(message)
        if code is not None and code not in ERROR_CODES:
            raise KeyError(code)  # a refusal naming a code the page cannot know: a bug, never a pass
        if code in (None, "command-failed") and LOCKED_WORDS.search(str(message)):
            code = "secrets-locked"
        self.status, self.confirm, self.code = status, confirm, code
        self.params = {key: printable(str(value))[:300] for key, value in (params or {}).items()}


# Session bridges: a session as `bridge add` takes it (NAME, or HOST:NAME of a host of that machine's), a bridge's id
# (ID or HOST:ID), a capability, --until and a --limit value.
BRIDGE_SESSION = re.compile(r"(?:[a-z0-9][a-z0-9_-]{0,31}:)?[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
SSH_RUN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
SSH_SESSION = re.compile(r"s[0-9]{4,8}")
BRIDGE_ID = re.compile(r"(?:[a-z0-9][a-z0-9_-]{0,31}:)?[0-9a-f]{8}")
BRIDGE_CAP = re.compile(r"message|ask|watch|files:(?:ro|rw):[^,\x00-\x1f\x7f]{1,4096}")
BRIDGE_UNTIL = re.compile(r"[0-9]{1,6}[smhd]|(?:[01]?[0-9]|2[0-3]):[0-5][0-9]|"
                          r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9:.+Z-]{4,25}")
BRIDGE_LIMIT = re.compile(r"[0-9]{1,12}[kKmMgG]?")


def bridge_session(value, what):
    if not (isinstance(value, str) and BRIDGE_SESSION.fullmatch(value)):
        raise Refused(400, f"{what}: a session's name, or HOST:NAME of one on a host of yours")
    return value


def bridge_id(value):
    if not (isinstance(value, str) and BRIDGE_ID.fullmatch(value)):
        raise Refused(400, "a bridge is its id (eight hex digits), or HOST:ID")
    return value


# What `toolchain detach` says of one given at the start (toolchains.detach): only the restart without it is left.
TOOLCHAIN_RESTART = re.compile(r"its next start is without it - restart it now with: sandbox-ai resume "
                               r"([A-Za-z0-9][A-Za-z0-9_.@+-]{0,127}) --restart")


def host_name(value):
    hosts = module("hosts")
    if value != hosts.LOCAL and not (isinstance(value, str) and hosts.NAME.fullmatch(value)):
        raise Refused(400, "no such host name", code="no-host",
                      params={"host": value if isinstance(value, str) else ""})
    return value


# A host name: labels of letters, digits and "-", and "_" as DNS names have it in practice (_sip._tcp.example.org,
# SRV-like and service names); never a leading "-" (read as an option).
NET_HOST = re.compile(r"[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,62})(?:\.[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,62}))*")
# A host wildcard as `sandbox-ai net allow` takes it: *.DOMAIN.TLD, at least two labels below the star (*.org would
# open a whole top-level domain). The command refuses public suffixes itself (runtime.wildcard_suffix); one below a
# shared service is asked about first (NEEDS_CONFIRM "shared-wildcard"), then passed as --allow-shared-wildcard.
NET_WILDCARD = re.compile(r"\*\.(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z][A-Za-z0-9-]{0,62}")
NET_TCP = re.compile(r"(?:[0-9]{1,3}(?:\.[0-9]{1,3}){3}|\[[0-9A-Fa-f:.]+\]):[0-9]{1,5}")
# A UDP target as `sandbox-ai net allow --allow-udp` takes it: IP:PORT, [IPv6]:PORT, or a short range IP:FIRST-LAST.
NET_UDP = re.compile(r"(?:[0-9]{1,3}(?:\.[0-9]{1,3}){3}|\[[0-9A-Fa-f:.]+\]):[0-9]{1,5}(?:-[0-9]{1,5})?")
NET_GIT_URL = re.compile(r"https?://(?:[A-Za-z0-9._-]{1,64}@)?(?:[A-Za-z0-9.-]{1,253}|\[::1\])(?::[0-9]{1,5})?/?")
NET_REF = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")


# What a running sandbox is given while it runs (sandbox-ai workspace, devices, limits): never a leading "-".
DEVICE_PATH = re.compile(r"/dev/[A-Za-z0-9_+:.@-][A-Za-z0-9_+:.@/-]{0,250}")
USB_SELECTOR = re.compile(r"usb:[0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}(?::[!-~]{1,126})?")  # usb:VENDOR:PRODUCT[:SERIAL]
DEVICE_ID = re.compile(r"[0-9]{1,9}")  # a grant's id, as devices list shows it
# sandbox-ai install's items (install.ITEM): KIND:NAME, never an option.
INSTALL_ITEM = re.compile(r"(image|mcp|toolchain|preset|data):[A-Za-z0-9][A-Za-z0-9_.@+:-]{0,127}")
INSTALL_ITEMS_LIMIT = 200
TOOLCHAIN = re.compile(r"(?!bin(?:@|$))[a-z][a-z0-9-]{0,31}(?:@[0-9A-Za-z][0-9A-Za-z.+_-]{0,63})?")  # toolchains.spec
WORKSPACE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.+@ -]{0,254}")  # the NAME of /workspaces/NAME
WORKSPACE_AS = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")  # workspace add --name NAME (workspaces.NAME)
# devices add waits up to devices.APPROVAL_SECONDS (60) for the answer to an "ask" rule; over SSH, with room to spare
DEVICE_ADD_TIMEOUT = 180
LIMIT_VALUE = re.compile(r"none|[0-9]{1,12}(?:\.[0-9]{1,6})?[kmgtKMGT]?")
SIZE_UNITS = {"k": 1 << 10, "m": 1 << 20, "g": 1 << 30, "t": 1 << 40}  # as limits takes them (devices.bytes_of)


# `sandbox-ai hosts install` (on the machine of the service: the local sandbox-ai copies itself, or install.sh with the
# release keys, to the host over SSH). Each of its steps may take up to hosts.INSTALL_TIMEOUT (900 s): the copy and
# install.sh; the route waits for all of them, with room to spare. The page stays usable meanwhile.
INSTALL_PREFIX = re.compile(r"/[A-Za-z0-9._/-]{0,200}")
INSTALL_KEYS = ("mode", "prefix", "sudo", "source", "version")


def install_route_timeout():
    return 2 * getattr(module("hosts"), "INSTALL_TIMEOUT", 900) + 120


def uninstall_argv(name, which, flags, dry_run=False):
    """`sandbox-ai hosts uninstall NAME --json ...` of a checked choice (Api.uninstall_choice)."""
    return ["hosts", "uninstall", name, "--json", *(["--installation", which] if which else []),
            *(["--purge"] if flags.get("purge") else []), *(["--secrets"] if flags.get("secrets") else []),
            *(["--mcp-data"] if flags.get("mcp_data") else []),
            *(["--stop-running"] if flags.get("stop_running") and not dry_run else []),
            *(["--remove-from-list"] if flags.get("remove") and not dry_run else []),
            "--dry-run" if dry_run else "--yes"]


def install_choice(body):
    """{"mode", "prefix", "sudo", "source", "version"} of BODY checked as `sandbox-ai hosts install` takes them (mode
    user or system, or null: the host decides (system when the SSH user is root); prefix only for system, an
    absolute path of letters, digits, . _ - and / without . or .. parts; sudo true, false or null (with sudo when a
    system installation as no root needs it; null for mode user, which never uses it); source here (this machine's copy) or download (the signed release),
    version X.Y.Z only with download)."""
    hosts = module("hosts")
    if set(body) - {*INSTALL_KEYS, "confirm"}:
        raise Refused(400, "an install has mode, prefix, sudo, source and version")
    mode, prefix, sudo = body.get("mode"), body.get("prefix") or None, body.get("sudo")
    source, version = body.get("source") or "here", body.get("version") or None
    if mode not in (None, "user", "system"):
        raise Refused(400, "mode is user, system or null (the host decides)")
    if prefix is not None:
        if mode != "system":
            raise Refused(400, "a prefix is for an installation for every user (mode system)")
        if not (isinstance(prefix, str) and INSTALL_PREFIX.fullmatch(prefix)):
            raise Refused(400, "the prefix is an absolute path of letters, digits, . _ - and /", code="bad-prefix")
        no_dots(prefix, "the prefix")
        if "//" in prefix or (len(prefix) > 1 and prefix.endswith("/")):
            raise Refused(400, "the prefix is an absolute path without empty parts", code="bad-prefix")
    if sudo not in (None, True, False):
        raise Refused(400, "sudo is true, false or null (when needed)")
    if sudo is True and mode == "user":  # a user's own installation never uses sudo (hosts.install): a retry that
        sudo = None                      # names it anyway (from here, with the host's update setting) is not refused
    if source not in ("here", "download"):
        raise Refused(400, "source is here (this machine's sandbox-ai) or download (the signed release)")
    if version is not None:
        if source != "download":
            raise Refused(400, "a version is for download (this machine's copy is its own version)")
        if not (isinstance(version, str) and hosts.VERSION.fullmatch(version)):
            raise Refused(400, "version is X.Y.Z", code="bad-version")
    return {"mode": mode, "prefix": prefix, "sudo": sudo, "source": source, "version": version}


def install_argv(name, choice, as_json=True):
    """The arguments of the local sandbox-ai that install it on host NAME as CHOICE (install_choice) says."""
    args = ["hosts", "install", name]
    args += {"user": ["--user"], "system": ["--system"], None: []}[choice["mode"]]
    args += [f"--prefix={choice['prefix']}"] if choice["prefix"] else []
    args += {True: ["--sudo"], False: ["--no-sudo"], None: []}[choice["sudo"]]
    args += ["--download"] if choice["source"] == "download" else ["--from-here"]
    args += [f"--version={choice['version']}"] if choice["version"] else []
    return args + (["--json"] if as_json else [])


def install_words(choice, entry):
    """How CHOICE installs, in words for its confirmation (for whom, where, with sudo or not, from where). Whether
    the SSH user is root is the host's to say (an ssh_config "User root" has no root@ in the entry): never guessed
    here, so a question never says "as root" for what may need sudo, or the other way round."""
    mode = choice["mode"]
    who = f"for every user in {choice['prefix'] or '/usr/local'}" if mode == "system" else "for the SSH user" \
        if mode == "user" else "for every user when the SSH user is root, else for the SSH user (the host decides)"
    how = "without sudo" if mode == "user" or choice["sudo"] is False else "with sudo" if choice["sudo"] is True \
        else "with sudo unless the SSH user is root"
    where = (f"the signed release {choice['version']}" if choice["version"] else "the signed release") \
        if choice["source"] == "download" else "this machine's copy"
    return f"{who}, {how}, from {where}"


def limit_number(key, value):
    """A limit as limits --show gives it (bytes, CPUs, processes) from VALUE as limits takes it; none: infinite."""
    if value == "none":
        return float("inf")
    if key in ("memory", "swap") and value[-1:].lower() in SIZE_UNITS:
        return float(value[:-1]) * SIZE_UNITS[value[-1].lower()]
    return float(value)
# The open questions of every host, asked at once: each host gets APPROVALS_HOST_SECONDS (an unreachable one is
# named in "errors", the others are shown all the same).
APPROVALS_HOST_SECONDS = 15
STARTS_HOST_SECONDS = 20  # the same for the starts of every host (GET /api/starts)


CANARY_RUN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,80}")
DNS_LIST_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
DNS_NAME = re.compile(r"(?=.{3,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z][a-z0-9-]{0,62}")
REVIEW_RUN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")  # workspace_review.RUN_ID
SAFEGUARDS_TAIL = 500  # safeguard records a page asks a host for at most (the newest)
# What `approvals remembered` lists for a project: a host name (or *.wildcard), IP:PORT, [IPv6]:PORT, an MCP server's
# request allowed always (mcp:SERVER:METHOD[@HOST], runtime.MCP_REQUEST_ENTRY), a privacy warning allowed always
# (privacy:RULE@HOST, runtime.PRIVACY_ENTRY), a push's warning allowed always (push:RULE@REPOSITORY,
# runtime.PUSH_ENTRY); never "-...".
REMEMBERED_ENTRY = re.compile(r"(?:\*\.)?[A-Za-z0-9_][A-Za-z0-9_.-]{0,252}(?::[0-9]{1,5})?|\[[0-9A-Fa-f:.]{2,45}\]:[0-9]{1,5}"
                              r"|mcp:[A-Za-z0-9][A-Za-z0-9_.-]{0,63}:(?:elicitation/create|sampling/createMessage|"
                              r"roots/list|files/upload)(?:@[a-z0-9.-]{1,253})?"
                              r"|privacy:[A-Za-z0-9][A-Za-z0-9_.:/+-]{0,119}@[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?"
                              r"|push:[A-Za-z0-9][A-Za-z0-9_.:/+-]{0,119}@(?:https?|ssh|git)://(?:[a-z0-9](?:[a-z0-9.-]{0,251}"
                              r"[a-z0-9])?|\[[0-9a-f:.]{2,45}\])(?::[0-9]{1,5})?(?:/(?!\.{1,2}(?:/|\Z))[A-Za-z0-9._~%+-]{1,200}){1,16}"
                              r"|domain:[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?")  # (kept from a question)
VPN_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")
VPN_LOCATION = re.compile(r"[a-z]{2}(?:-[a-z0-9-]{1,20})?")
VPN_LOGIN_SERVER = re.compile(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?/?")


def vpn_name(value):
    if not (isinstance(value, str) and VPN_NAME.fullmatch(value)):
        raise Refused(400, "a profile name is 1-32 lower-case letters, digits, '_' or '-'")
    return value


LLM_KINDS = ("lmstudio", "ollama", "llamacpp", "vllm", "openai-compatible")  # llm.KINDS
# http(s)://HOST[:PORT][/PREFIX] of a server not registered yet, as `wizard models --url` takes it (llm.URL): never
# a leading "-", no user, no query; the command checks it again.
LLM_URL = re.compile(r"https?://(?:\[[0-9A-Fa-f:.]{2,45}\]|[A-Za-z0-9][A-Za-z0-9.-]{0,252})(?::[0-9]{1,5})?"
                     r"(?:/[A-Za-z0-9._~/-]{0,200})?")


LLM_PROVIDER = re.compile(r"[a-z][a-z0-9-]{0,31}")  # llm add --provider's ids (the command knows which exist)


def llm_provider(value):
    if not (isinstance(value, str) and LLM_PROVIDER.fullmatch(value)):
        raise Refused(400, "provider is a cloud provider's id (sandbox-ai llm providers lists them)")
    return value


def llm_kind(value):
    if value not in LLM_KINDS:
        raise Refused(400, f"kind is one of {', '.join(LLM_KINDS)}")
    return value


def secret_name(value):
    if not (isinstance(value, str) and NET_REF.fullmatch(value)):
        # (why, and the nearest valid name - the page offers it with one click, for this machine and every host)
        store = module("secret_store")
        nearest = store.nearest_name(value) if isinstance(value, str) else None
        raise Refused(400, f"{printable(value)[:80]!r} is not a valid secret name: {store.NAME_RULE}" if
                      isinstance(value, str) else store.NAME_RULE, code="bad-secret-name",
                      params={"name": nearest or "", "given": printable(value)[:80] if isinstance(value, str) else ""})
    return value


LAUNCHER_WARNING = re.compile(r"^(?:agent-sandbox|sandbox-ai(?: [a-z-]+)?): warning: (.+)$")


def launcher_warnings(text):
    """[warning] of the launcher's own in TEXT (a command's standard error and output), each once, printable and at
    most 20 of 2000 characters: you decide what a sandbox gets - a host path with a risk (HOME, sandbox-ai's own
    folders, a kernel tree...) is given, and such a line says what it means."""
    found = []
    for line in str(text or "").splitlines():
        match = LAUNCHER_WARNING.match(line.strip())
        if match and printable(match.group(1))[:2000] not in found:
            found.append(printable(match.group(1))[:2000])
    return found[:20]


CHECKPOINT_ID = re.compile(r"\d{8}-\d{6}-[0-9a-f]{6}")  # checkpoints.ID


def checkpoint_id(value):
    if not (isinstance(value, str) and CHECKPOINT_ID.fullmatch(value)):
        raise Refused(400, "a checkpoint's id is DATE-TIME-HEX (sandbox-ai checkpoint list)")
    return value


SESSION_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}")  # the launcher's SESSION_NAME (--session, --as)
PRESET_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")  # presets.ID (session preset --as)
# (session_new.write_private: "PATH is there already: another id (--as), or --replace")
PRESET_THERE = re.compile(r"is there already: another id \(--as\), or --replace")
NEW_FROM_SECONDS = 1600  # session new-from --start: its start (session_new.START_SECONDS) and the plan


START_LOG_LINES = 5000  # the newest lines of a start's log the web interface's Logs card asks for


def printable_lines(text):
    """TEXT of several lines, each printable (its line breaks kept)."""
    return "\n".join(printable(line) for line in str(text).split("\n"))


# The security modes, laxest first (modes.NAMES; a test keeps both the same), and a saved option a restart with
# another mode leaves out, by name (sandbox-ai mode --drop-option NAME[=VALUE]).
MODE_NAMES = ("open", "lax", "low", "medium", "high", "paranoid")
MODE_DROP = re.compile(r"[a-z0-9][a-z0-9-]{0,60}(=[ -~]{1,500})?")


def start_name(value):
    if not (isinstance(value, str) and START_NAME.fullmatch(value)):
        raise Refused(400, "a start's name is 1-48 letters, digits, '_', '.' or '-'", code="bad-name",
                      params={"what": "start"})
    return value


# The commands of the storage check's plan (starts.start_plan, global_plan) the page may run: gc's own forms only.
STORAGE_FLAGS = {"--only", "--caches", "--models", "--build-output", "--toolchains", "--images", "--yes"}
STORAGE_DAYS = {"--compact-transcripts", "--transcripts", "--logs-older-than", "--keep-per-project"}


def storage_argv(argv):
    """ARGV when it is one of the gc commands the storage check names (gc; gc --only with --caches, --models,
    --build-output, --toolchains, --images, --compact-transcripts DAYS, --transcripts DAYS, --logs-older-than DAYS,
    --keep-per-project N, --home NAME, --yes; gc --pack --home NAME --yes; gc --unpack NAME), else Refused (400)."""
    refused = Refused(400, "argv is a command of the storage check's plan (sandbox-ai gc --check)")
    if not isinstance(argv, list) or not argv or argv[0] != "gc" or len(argv) > 12 or \
            not all(isinstance(part, str) for part in argv):
        raise refused
    rest = argv[1:]
    if rest[:1] == ["--unpack"]:
        if len(rest) == 2 and START_NAME.fullmatch(rest[1]):
            return list(argv)
        raise refused
    if rest[:1] == ["--pack"]:
        if len(rest) == 4 and rest[1] == "--home" and START_NAME.fullmatch(rest[2]) and rest[3] == "--yes":
            return list(argv)
        raise refused
    if rest and rest[0] != "--only":
        raise refused
    index = 0
    while index < len(rest):
        part = rest[index]
        if part in STORAGE_FLAGS:
            index += 1
        elif part in STORAGE_DAYS and index + 1 < len(rest) and re.fullmatch(r"[1-9][0-9]{0,4}", rest[index + 1]):
            index += 2
        elif part == "--home" and index + 1 < len(rest) and START_NAME.fullmatch(rest[index + 1]):
            index += 2
        else:
            raise refused
    return list(argv)


def listed_file(value):
    """A file's name as `sandbox-ai session memory|files` lists it (a path inside the start's HOME): one printable
    line; the command takes only a name of its own listing."""
    if not (isinstance(value, str) and value and len(value) <= 4096 and value.isprintable()
            and not value.startswith(("/", "-"))):
        raise Refused(400, "a file is named as the listing names it")
    return value


def new_start_name(value):
    """The name a start is given (--name, rename NEW): 1-40 characters as the launcher's SESSION_NAME takes them (a
    start is named by its id too, up to 48: start_name)."""
    if not (isinstance(value, str) and NEW_START_NAME.fullmatch(value)):
        raise Refused(400, "a start's new name is 1-40 letters, digits, '_', '.' or '-', starting with a letter or "
                           "digit", code="bad-name", params={"what": "start"})
    return value


# Kits (sandbox-ai kits): the names as kits.py has them; every value is checked here and again by the command.
KIT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
PLUGIN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}@[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")  # kits.PLUGIN_NAME twice
LIVE_ENTRY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.@+-]{0,127}")  # kits_live.ENTRY_NAME, or a kit's name
KIT_SKILL = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")  # a new skill's name (Claude's rule)
KIT_PLUGIN = re.compile(r"[A-Za-z0-9@][A-Za-z0-9@/._^~<>=*+-]{0,200}")  # NAME@MARKETPLACE or an npm package
KIT_ACTIONS = ("add-skill", "new-skill", "add-plugin", "add-marketplace", "remove-skill", "remove-plugin",
               "add-hook", "remove-hook", "enable-plugin", "disable-plugin", "remove-marketplace", "import-marketplace")
KIT_NEW_ACTIONS = ("enable-plugin", "disable-plugin", "remove-marketplace", "import-marketplace")  # since 0.1.78
# What sandbox-ai kits changes of the default kit (part of every sandbox): its plugins and marketplaces, nothing else
KIT_DEFAULT_ACTIONS = ("add-plugin", "remove-plugin", "enable-plugin", "disable-plugin", "add-marketplace",
                       "remove-marketplace", "import-marketplace")
# What a kit change does to every later start with that kit: widens it (asked first: kit-add) or narrows it
# (kit-remove)
KIT_HOOK_THERE = re.compile(r"already has the hook ([A-Za-z0-9_.-]{1,128}) for ([a-z0-9, -]{1,200}); give --replace")
KIT_WIDENS = ("add-skill", "add-plugin", "add-marketplace", "add-hook", "enable-plugin", "import-marketplace")
KIT_NARROWS = ("remove-skill", "remove-plugin", "remove-hook", "disable-plugin", "remove-marketplace")


AGENT_PART = re.compile(r"[a-z0-9]{2,12}:[a-z-]{3,16}:[^\x00-\x1f\x7f]{1,500}")


def agent_part_id(value):
    """A part's id of sandbox-ai kits host-list (AGENT:KIND:NAME); the command checks it again."""
    if not (isinstance(value, str) and AGENT_PART.fullmatch(value) and value.isprintable()):
        raise Refused(400, "a part is AGENT:KIND:NAME as sandbox-ai kits host-list shows it")
    return value


def kit_name(value, what="a kit's name"):
    if not (isinstance(value, str) and KIT_NAME.fullmatch(value)) or value in ("default", "built-in"):
        raise Refused(400, f"{what} is 1-64 letters, digits, '_', '.' or '-' (not default or built-in)")
    return value


def kit_agents(body, many=True):
    """--agent=AGENT options of BODY's "agents" (a list) or "agent" (one)."""
    values = strings(body.get("agents", []), "agents", 3) if many else (
        [body["agent"]] if body.get("agent") is not None else [])
    if not all(value in AGENTS for value in values):
        raise Refused(400, "an " + agent_words())
    return [f"--agent={value}" for value in dict.fromkeys(values)]


def host_path(value, what):
    if not (isinstance(value, str) and value.startswith("/") and "\0" not in value and len(value) < 4096):
        raise Refused(400, f"{what} is an absolute path on that host", code="bad-path", params={"what": what})
    return value


def no_dots(value, what):
    """VALUE (an absolute path) without a "." or ".." part, printable."""
    if not value.isprintable() or any(part in (".", "..") for part in value.split("/")):
        raise Refused(400, f"{what}: a printable absolute path without . or .. parts", code="bad-path",
                      params={"what": what})
    return value


def toolchain_value(value):
    """A toolchain as `sandbox-ai toolchain attach` takes it: NAME or NAME@VERSION."""
    if not (isinstance(value, str) and TOOLCHAIN.fullmatch(value)):
        raise Refused(400, "a toolchain is NAME or NAME@VERSION (lower-case letters, digits and '-')")
    return value


def device_value(value):
    """A device as `sandbox-ai devices add` takes it: a path under /dev or usb:VENDOR:PRODUCT[:SERIAL]."""
    if isinstance(value, str) and USB_SELECTOR.fullmatch(value):
        return value
    if not (isinstance(value, str) and DEVICE_PATH.fullmatch(value)):
        raise Refused(400, "a device is a path under /dev or usb:VENDOR:PRODUCT[:SERIAL] (four hex digits each)")
    return no_dots(value, "a device")


# The parity actions (Projects, MCP servers, logins and identities, images, activity, ...): every value is checked here
# as the command takes it, and passed as --flag=VALUE or after its options, never starting with "-".
SHA256 = re.compile(r"[0-9a-f]{64}")
IDENTITY_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")  # identities.NAME
LOGIN_USER = re.compile(r"[A-Za-z0-9._][A-Za-z0-9._-]{0,63}")  # git_logins.USER, never a leading "-"
EMAIL = re.compile(r"[^\s<>@,;\"'-][^\s<>@,;\"']{0,63}@[A-Za-z0-9.-]{1,253}")  # identities.EMAIL
PUBLISH_KINDS = ("crates", "github", "gitlab", "npm", "pypi", "testpypi")
PUBLISH_URL = re.compile(r"https://[A-Za-z0-9](?:[A-Za-z0-9.-]{0,252})/?")  # publish_logins: https://HOST, no path
# A remote MCP server's https URL (its host's sandbox-ai checks it fully: a public name, a plain path), its OAuth
# client id (visible ASCII) and its scopes (RFC 6749 scope-tokens, single blanks), as mcp_remote.py takes them.
MCP_REMOTE_URL = re.compile(r"https://[A-Za-z0-9.-]{1,253}(?::[0-9]{1,5})?(?:/[\x21-\x7e]{0,400})?")
MCP_CLIENT_ID = re.compile(r"[\x21-\x7e]{1,500}")
MCP_SCOPE = re.compile(r"[\x21\x23-\x5b\x5d-\x7e]+(?: [\x21\x23-\x5b\x5d-\x7e]+){0,99}")
MCP_ENTRY = re.compile(r"(?:[a-z0-9][a-z0-9-]{0,31}:)?[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")  # duckduckgo, hub:binwalk
# An MCP server's network in the agents' words (mcp.NETWORK_WORDS), and back to what every sandbox-ai takes.
MCP_NETWORK_WORDS = {"none": "offline", "full": "egress-all", "internet": "internet"}
# A target of `mcp allow` (its form; sandbox-ai checks the rest): IP:PORT, [IPV6]:PORT, NAME:PORT or a network.
MCP_TARGET = re.compile(r"[0-9.]{7,15}:[0-9]{1,5}|\[[0-9A-Fa-f:.]{2,45}\]:[0-9]{1,5}|[A-Za-z0-9.-]{1,253}:[0-9]{1,5}|"
                        r"[0-9.]{7,15}/[0-9]{1,2}|[0-9A-Fa-f:.]{2,45}/[0-9]{1,3}")
MCP_NETWORK_ALIASES = {word: stored for stored, word in MCP_NETWORK_WORDS.items()}


def mcp_targets_of(item):
    """{"targets": {"from": [...]}} of a catalog entry as `mcp catalog --json` printed it (sandbox-ai 0.2.25: a
    server whose target is yours, and the variables that name it - the add form proposes what is typed there), each
    spec checked for its form; {} for another entry or an older host."""
    targets = item.get("targets") if isinstance(item.get("targets"), dict) else None
    if targets is None:
        return {}
    specs = []
    for spec in targets.get("from") if isinstance(targets.get("from"), list) else []:
        if isinstance(spec, dict) and spec.get("form") in ("url", "host-port", "host") and \
                isinstance(spec.get("variable"), str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", spec["variable"]):
            kept = {"variable": spec["variable"], "form": spec["form"]}
            if spec["form"] == "host" and isinstance(spec.get("port"), int) and 0 < spec["port"] < 65536:
                kept["port"] = spec["port"]
                for key in ("port_variable",):
                    if isinstance(spec.get(key), str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", spec[key]):
                        kept[key] = spec[key]
                by = spec.get("port_by")
                if isinstance(by, dict) and isinstance(by.get("variable"), str) and isinstance(by.get("ports"), dict):
                    kept["port_by"] = {"variable": by["variable"][:64], "ports": {
                        str(k)[:40]: v for k, v in by["ports"].items() if isinstance(v, int) and 0 < v < 65536}}
            specs.append(kept)
    return {"targets": {"from": specs[:8]}}


def mcp_network_words(text):
    """A catalog line's network ("full duckduckgo.com"), its first word in the agents' words (egress-all ...)."""
    word, space, rest = str(text).partition(" ")
    return MCP_NETWORK_WORDS.get(word, word) + space + rest


MCP_CATALOG_LINE = re.compile(r"(?P<prefix>[^:\s]+):(?P<name>\S+)  \[(?P<network>[^\]]*)\]  (?P<title>.*?)"
                              r"(?P<unpublished>  \(not published yet\))?  (?P<signature>signed|SIGNATURE BAD|unsigned)")
# What `sandbox-ai mcp add` says when it refuses an entry only because its catalog no trusted key signed
# (mcp.check_signature; the app's backend.MCP_UNSIGNED_HINT the same): `mcp add` has no --json, its words are the
# signal. The page then offers to add it anyway (--unsigned, asked: mcp-unsigned); a signature that does not verify
# is a different refusal, never offered.
MCP_UNSIGNED_HINT = "--unsigned adds it anyway"
MCP_UNSIGNED_SOURCE = re.compile(r"\((?P<catalog>(?:https://|/)\S+?)\.sig cannot be read\)")
SIZE_VALUE = re.compile(r"[0-9]{1,12}(?:\.[0-9]{1,6})?[kmgtKMGT]?")
NET_PRESETS = ("pypi", "github", "gitlab", "kernel-org", "duckduckgo", "npm")  # agent_sandbox.PRESETS (a test agrees)
NETWORK = re.compile(r"[0-9A-Fa-f:.]{2,45}(?:/[0-9]{1,3})?")
BUILD_TARGET = re.compile(r"[a-z0-9][a-z0-9_.-]{0,29}(?:@[a-z]{1,20})?")  # (NAME@AGENT: that agent's variant NAME)  # codex, claude, opencode, opencode2, hermes, dsh, qwen, goose, openhands, nanobot, letta, pi, omp, all, team, cairn, artex, vpn, tor, browser or a variant
HOOK_FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
HOOK_EVENT = re.compile(r"[A-Z][A-Za-z]{1,40}")
HEADER_NAME = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,63}")
PRESET_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,31}")
ACTIVITY_KINDS = ("prompt", "reply", "tool", "command", "file", "network", "approval", "mcp", "session", "tokens",
                  "limits")
ACTIVITY_SINCE = re.compile(r"[0-9]{1,5}[smhd]|[0-9]{1,2}:[0-9]{2}|[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[T ][0-9:.]{1,15}(?:Z|[+-][0-9:]{1,5})?)?")
TOR_COUNTRIES = re.compile(r"[a-z]{2}(?:,[a-z]{2}){0,15}")
TS_HOSTNAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
PROVIDER = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")
DOCTOR_BACKENDS = ("podman", "bwrap", "both")
TEAM_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,19}")  # team.TEAM_NAME
# a team whose record is damaged: NAME  (damaged)  remove it with: sandbox-ai team delete NAME --yes
TEAM_DAMAGED_LINE = re.compile(r"(?P<name>[a-z0-9][a-z0-9_-]{0,19})\s+\(damaged\)(?:\s.*)?")
IMAGE_KINDS = ("apt", "npm", "pip")  # images extend --add-KIND / --remove-KIND
IMAGE_PACKAGE = re.compile(r"[A-Za-z0-9@][A-Za-z0-9@/._+~=<>!*^:\[\],-]{0,200}")  # images.py checks each kind's own
IMAGE_MODE = re.compile(r"0?[0-7]{3}")
IMAGE_RECIPES = ("media", "android", "android-dev")  # images.RECIPES the web UI offers (the recipe tor is gone:
# its container carries Tor; android-dev: the preset android-development's image)
FRAGMENT_LIMIT = 64 << 10  # images.FRAGMENT_LIMIT


def identity_name(value):
    if not (isinstance(value, str) and IDENTITY_NAME.fullmatch(value)):
        raise Refused(400, "an identity's name is 1-32 lower-case letters, digits, '_' or '-'")
    return value


def git_url(value, what="url"):
    if not (isinstance(value, str) and NET_GIT_URL.fullmatch(value)):
        raise Refused(400, f"{what} is http(s)://[USER@]HOST[:PORT]")
    return value


def publish_kind(value):
    if value not in PUBLISH_KINDS:
        raise Refused(400, f"kind is one of {', '.join(PUBLISH_KINDS)}")
    return value


def flag(body, key):
    """BODY[KEY] as a bool (absent: False); anything else is refused."""
    value = body.get(key, False)
    if not isinstance(value, bool):
        raise Refused(400, f"{key} is true or false")
    return value


def whole(value, what, low, high):
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 9:
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise Refused(400, f"{what} is a whole number from {low} to {high}")
    return value


def ip_value(value, what, network=False):
    """An IP address (or with NETWORK an IP or CIDR network) as text, checked by ipaddress."""
    import ipaddress
    if not (isinstance(value, str) and NETWORK.fullmatch(value)) or "/" in value and not network:
        raise Refused(400, f"{what}: an IP address{' or network (CIDR)' if network else ''}")
    try:
        ipaddress.ip_network(value, strict=False) if network else ipaddress.ip_address(value)
    except ValueError:
        raise Refused(400, f"{what}: not an IP address{' or network' if network else ''}: {printable(value)[:64]}") \
            from None
    return value


def clean_path(value, what):
    """An absolute path on the host, printable, without . or .. parts (never read as an option)."""
    return no_dots(host_path(value, what), what)


def folder_name(value):
    """A file or folder below a sandbox's folder as `sandbox-ai folder` takes it: a relative path, printable, without
    empty, "." or ".." parts (never read as an option: it follows "--")."""
    if not isinstance(value, str) or not value or len(value) > 4096 or not value.isprintable() or value.startswith("/") \
            or any(part in ("", ".", "..") for part in value.split("/")):
        raise Refused(400, "name: a path below the folder, without empty, . or .. parts", code="bad-path",
                      params={"what": "the name"})
    return value


SUPPLY_SEVERITIES = ("block", "warn", "note")
SUPPLY_FINDINGS = 5000  # the most findings a page is given (the worst first)


def supply_text(value, limit):
    """VALUE as a printable string of at most LIMIT characters (numbers as text; anything else: empty)."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return ""
    return printable(str(value))[:limit]


def supply_count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 1 << 31 else None


def clean_supply_chain(data):
    """The answer of `sandbox-ai supply-chain check --json` as the page is given it: every field checked and bounded
    (the findings quote lockfiles and registries), the findings worst first, at most SUPPLY_FINDINGS. 502 when it is
    not that format (version 1)."""
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list) or data.get("version") != 1 \
            or isinstance(data.get("version"), bool):
        raise Refused(502, "the supply-chain check did not answer in its format (version 1): update this web "
                           "interface or the command", code="answer-unreadable",
                      params={"command": "sandbox-ai supply-chain check", "host": ""})
    findings = []
    for item in data["findings"][:SUPPLY_FINDINGS * 2]:
        if not isinstance(item, dict):
            continue
        severity = item.get("severity")
        findings.append({"id": supply_text(item.get("id"), 200),
                         "severity": severity if severity in SUPPLY_SEVERITIES else "note",
                         "kind": supply_text(item.get("kind"), 60), "ecosystem": supply_text(item.get("ecosystem"), 40),
                         "package": supply_text(item.get("package"), 300),
                         "version": supply_text(item.get("version"), 200), "file": supply_text(item.get("file"), 1000),
                         "line": supply_count(item.get("line")) or None, "why": supply_text(item.get("why"), 2000),
                         "fix": supply_text(item.get("fix"), 2000)})
    findings.sort(key=lambda f: SUPPLY_SEVERITIES.index(f["severity"]))
    truncated = len(findings) > SUPPLY_FINDINGS
    findings = findings[:SUPPLY_FINDINGS]
    summary = data.get("summary") if isinstance(data.get("summary"), dict) else {}
    packages = data.get("packages") if isinstance(data.get("packages"), dict) else {}
    files = data.get("files") if isinstance(data.get("files"), list) else []
    notes = data.get("notes") if isinstance(data.get("notes"), list) else []
    return {"directory": supply_text(data.get("directory"), 4096), "checked": supply_text(data.get("checked"), 40),
            "online": data.get("online") is True,
            "files": [supply_text(f, 1000) for f in files[:500] if isinstance(f, str)],
            "packages": {supply_text(k, 40): v for k, v in list(packages.items())[:50] if supply_count(v) is not None},
            "findings": findings,
            "summary": {key: supply_count(summary.get(key)) if supply_count(summary.get(key)) is not None else
                        sum(1 for f in findings if f["severity"] == key) for key in SUPPLY_SEVERITIES},
            "notes": [supply_text(n, 1000) for n in notes[:50] if isinstance(n, str)], "truncated": truncated}


def remote_source(value, what):
    """VALUE when it is a remote folder (sshfs://[USER@]HOST[:PORT]/PATH): its canonical spelling, as the launcher
    takes it (remotefs.parse; that host mounts it with sshfs); None for anything else. 400 with what is wrong."""
    remote = module("remotefs")
    if not remote.is_remote(value):
        return None
    try:
        return remote.parse(value)["source"]
    except ValueError as exc:
        raise Refused(400, f"{what}: {exc}") from None


def path_or_remote(value, what):
    """An absolute path on the host (clean_path) or a remote folder (remote_source)."""
    return remote_source(value, what) or clean_path(value, what)


def catalog_name(prefix, given=()):
    """The catalog behind PREFIX of `mcp catalog`'s lines, for people: sandbox-ai-mcp (mcp:) or axross-mcp-hub
    (hub:) of the default ones, the Nth catalog GIVEN for cN: (mcp.catalog_label)."""
    mcp = module("mcp")
    numbered = re.fullmatch(r"c([0-9]{1,2})", str(prefix))
    if numbered and int(numbered[1]) < len(given) and isinstance(given[int(numbered[1])], str):
        return printable(mcp.catalog_label(given[int(numbered[1])]))[:300]
    source = dict(mcp.CATALOGS).get(prefix)
    return printable(mcp.catalog_label(source))[:300] if source else printable(str(prefix))[:300]


def mcp_env_spec(value):
    """One variable of `mcp add --env` checked as the command checks it (mcp.parse_env_spec): NAME (that host's
    environment's, else its secret NAME), NAME=VALUE (a value that is no secret: one line, at most 1024 characters,
    nothing of a secret's name or shape) or NAME@SECRET (that host's secret SECRET). 400 with its words otherwise."""
    try:
        module("mcp").parse_env_spec(value, "a variable")
    except ValueError as exc:
        raise Refused(400, printable(str(exc))[:600]) from None
    return value


def catalog_sources(body):
    """--catalog=FILE_OR_URL options of BODY's "catalogs": absolute paths on the host or https:// URLs."""
    found = []
    for value in strings(body.get("catalogs", []), "catalogs", 8):
        if isinstance(value, str) and value.startswith("https://") and value.isprintable() and " " not in value:
            found.append(f"--catalog={one_line(value, 'a catalog', 2048)}")
        else:
            found.append(f"--catalog={clean_path(value, 'a catalog')}")
    return found


# What ends, removes or weakens something: ONE table, consulted by every route (needs(), confirmed()), each route
# naming the actions it may need (Api.routes' fourth element; tests/test_web.py checks every destructive or weakening
# route against it). GET /api/policy serves it, so the page asks for exactly these, before it sends {"confirm": true}.
NEEDS_CONFIRM = {
    "checkpoint-restore": "a restore puts the workspaces back as the checkpoint holds them: what changed since is "
                          "replaced or removed (a checkpoint of the state now is taken first, so it can be undone)",
    "checkpoint-delete": "deleting a checkpoint removes it and the content only it held, for good",
    "login-import": "every sandbox of that agent started from now on uses this session's login: the central login is "
                    "replaced (with replace: also one of another account); the session keeps its own copy",
    "login-give": "an agent login given to a running sandbox lets its agent work as that account from now on; the "
                  "two then share the login",
    "login-unshadow": "the variable is taken out of that file in the session's HOME (the rest of the file stays) and "
                      "its agent is started again: it then uses its login file",
    "login-edit": "a changed login is what every later start that uses it logs in with (a sandbox that runs keeps "
                  "the login it was started with)",
    "secret-rename": "a renamed secret gets its new name in every login, VPN profile, trusted project file and kept "
                     "start that names it",
    "secret-send": "a secret sent to another host is kept in that host's secret store from then on: whoever controls "
                   "that host can use it",
    "session-export": "the archive holds the start's HOME as its agent left it - its transcripts, its memory, the "
                      "files it kept (logins and keys are left out) - in a new file on that host",
    "session-export-secrets": "the archive then holds the start's logins, keys and secrets too: whoever has it can "
                              "log in as you with them, wherever it goes",
    "session-grant-approvals": "the network approvals are granted again as options of that session: it reaches those "
                               "destinations at every start",
    "session-import": "the imported session's configuration gives the sandbox secrets or folders of this machine (as "
                      "listed): they reach it at its first resume",
    "session-transfer": "the session is sent to the other host and started there with its options - the folders, "
                        "secrets and network allowances they name are that host's then, and what it lacks for the "
                        "start is made there; a move stops it at its own host (deleted there only when chosen), "
                        "replace deletes a session of that name at the target first",
    "show-secret-file": "the file is marked as a login or key: its text is shown on this screen, where anyone who "
                        "sees it can read it",
    "board-import": "importing a bundle from elsewhere writes its parts here (MCP and LLM servers, kits, presets, "
                    "rulesets, image recipes; replaced ones when chosen) and keeps its board",
    "start-stop": "stopping a start ends what runs in it (and its HOME, unless it is kept)",
    "agents-add": "another agent in a running start: a companion in its sandbox gets its login and opens its "
                  "provider's hosts for the run; a helper gets a sandbox of its own on the same workspace",
    "browser-start": "a browser beside a running start: a container of its own on the agent's network (its firewall "
                     "and proxy); where the agent drives it (control agent or both), the agent gets a browser",
    "service-add": "a service beside a running start: a container of its own on the agent's network, which the agent "
                   "reaches by its name",
    "team-from-session": "the running start leads a team: its task board is attached to it now and kept for its "
                         "later starts",
    "team-member-add": "a new member gets a sandbox of its own on the team's workspace, its login and the board",
    "team-member-remove": "removing a member stops it; its tasks not done yet are closed on the board",
    "kits-attach": "skills, subagents, commands or a plugin given to a running start reach its agent at once "
                   "(read-only; a plugin's code runs as the agent; kept: also its later starts)",
    "kits-detach": "taking a skill, subagent, command or plugin out of a running start takes it from its agent (and "
                   "from its later starts where it was kept)",
    "agent-restart": "restarting the agent inside the running sandbox ends what it does now (its conversation "
                     "continues; the sandbox, network and MCP servers stay)",
    "start-delete": "deleting a start removes its kept HOME",
    "gc": "gc removes the leftovers of ended starts, and kept starts unused for that long with their HOME, for good",
    "storage-apply": "the chosen items of the storage check run: caches, build output, toolchains or old transcripts "
                     "removed for good, transcripts compacted, HOMEs packed - as each one says",
    "approval-keep": "a package or a kind of value to a host allowed in every run of the project that asked (its "
                     "allow-list: packages allow, secret-guard allow), not asked about again",
    "approval-forget": "forgetting a remembered answer changes what every later start of that project gets (a "
                       "forgotten block is asked again)",
    "defaults-lower": "this lowers the protection of every later start on that host",
    "shared-wildcard": "a host wildcard below a shared service opens every name anyone rents there: the agent could "
                       "open any such server, and send data there",
    "net-allow": "net allow widens what the running sandbox reaches, at once (real DNS, ports on the host, host "
                 "wildcards, Git logins included)",
    "net-untaint": "untaint takes back the rules for tainted runs: the sandbox is treated as if no untrusted content "
                   "had entered it",
    "net-resume-writes": "the run's writes are checked again at once, before the pause that repeated refusals set has "
                         "ended",
    "mode-laxer": "a laxer security mode widens what the running sandbox may reach and do, at once",
    "pentest-mode": "Pentest Mode lifts every restriction of the running sandbox at once: every host, net and port, TLS "
                    "with any certificate (logins too), no questions, no request filtering",
    "mode-restart": "the restart ends what runs in the sandbox (the agent continues its conversation) and starts it "
                    "again with that security mode kept in its options",
    "workspace-writable": "a writable workspace lets the agent change the directory on that host",
    "workspace-force": "a forced removal leaves what a process there still holds usable, also for writing, until it "
                       "is closed; a copy the agent took stays usable until the sandbox restarts",
    "device-add": "a device gives the agent that hardware of the host",
    "toolchain-add": "a toolchain gives the agent that compiler or interpreter, read-only, and opens the package "
                     "registries it names for the run",
    "toolchain-force": "a forced detach leaves what a process there still runs or holds of the toolchain usable "
                       "until it is closed",
    "limits-raise": "a limit above the current one (or none) lets the agent use more of that host",
    "host-remove": "removing a host ends this service's management of it",
    "vpn-remove": "removing a VPN profile stops the starts that use it from starting",
    "llm-remove": "removing an LLM server stops the starts that use it from starting",
    "kit-delete": "deleting a kit removes its folder",
    "browser-stop": "stopping a start's browser ends what is open in it",
    "kit-remove": "removing a skill or plugin from a kit takes it from every later start with that kit",
    "kit-add": "a skill, plugin or marketplace added to a kit is given to every later start with that kit",
    "memory-add": "memory added to a project's memory is given to every later start of that project (it may hold "
                  "private notes)",
    "mcp-attach": "an attached MCP server is reached by that start from its next start on (kept for its later "
                  "starts)",
    "mcp-restart": "restarting a running start ends what runs in it now, so that it reaches the MCP server (the agent "
                   "continues its conversation)",
    "host-edit": "changing a host's SSH target, port, key, command or sudo setting changes where and how this "
                 "service's commands run",
    "host-uninstall": "uninstalling sandbox-ai on a host removes that installation there (with --purge also the "
                      "SSH user's data, with --secrets its secrets and logins, which cannot be recovered)",
    "web-user-remove": "removing a login of a web interface ends its sessions there at their next request; it logs "
                       "in no more until it is added again",
    "host-install": "installing sandbox-ai on a host puts this machine's copy (or the signed release) there, for the "
                    "SSH user or for every user, as root or with sudo",
    "secret-delete": "deleting a secret takes it from every start, VPN profile and Git login that names it",
    "secret-replace": "a secret of that name exists: its value is replaced",
    "setup-token-replace": "a Claude setup token is kept already: it is replaced (sessions that use it take the new "
                           "one only when it is given to them)",
    "setup-token-forget": "forgetting the Claude setup token stops the starts with --auth-setup-token from starting "
                          "until one is kept again",
    "project-trust": "a trusted project configuration gives every later start of that project its options",
    "project-forget": "a project configuration no longer trusted stops the starts of that project from starting "
                      "until it is trusted again",
    "mcp-stop": "stopping an MCP server ends it for every start that uses it now",
    "mcp-remove": "removing an MCP server takes it from your servers: its instances stop, the starts that use it "
                  "go without it",
    "mcp-update": "the server's image is replaced by the newer one its catalog pins (its signature checked again; its "
                  "folders, variables, limits and network stay): every later start runs that image",
    "mcp-detach": "detaching an MCP server from a running start closes its relay there now: the agent's "
                  "connections to it end and its calls fail (its later starts go without it)",
    "mcp-unsigned": "an MCP server from a catalog no trusted key signed is taken without that check",
    "mcp-build": "an MCP server its catalog has no signed image of is built on that host from its source at the commit "
                 "and source archive shown, and added unsigned: nobody signed the image built",
    "mcp-writable-mount": "a writable mount lets the MCP server change that directory on the host",
    "mcp-lan": "network lan lets the MCP server reach your local network and that host, not only the internet",
    "mcp-internet": "network internet lets the MCP server reach the whole internet, whatever the allow-list of the "
                    "session that uses it says",
    "git-login-add": "a Git login is used by the connection proxy of every sandbox that reaches that server",
    "login-replace": "a login for that server or kind exists: its token is replaced by this secret's for every later "
                     "start that uses it",
    "mcp-replace": "an MCP server of that name exists: its definition is replaced for every start that uses it",
    "mcp-copy": "an MCP server copied from another host is defined on this one, with the folders, variables and "
                "network shown (a server of that name replaced where asked), and reached by the start it is attached "
                "to",
    "login-remove": "removing a login or an identity takes it from every later start that uses it",
    "net-keep": "keeping what the run was given writes it into the project's .sandbox-ai.json: every later start of "
                "that project gets it",
    "start-restart": "restarting a running start ends what runs in it now (the agent continues its conversation)",
    "canary-tokens": "the run's canary tokens in full: decoys, but shown here they can be copied and planted",
    "canary-resume": "resuming a sandbox a canary paused lets it go on after something opened a decoy or sent a "
                     "token away",
    "llm-insecure": "plain http to an address outside your local networks is unencrypted: prompts, answers and the "
                    "key can be read on the way",
    "vpn-socks": "a SOCKS port in the sandbox lets what goes through it pass the connection proxy by",
    "vpn-replace": "replacing a VPN profile of that name changes the tunnel of every start that uses it",
    "llm-replace": "replacing an LLM server of that name changes where every start that uses it sends its prompts "
                   "and its key",
    "llm-share-key": "the key of a server shared with all hosts is kept in the secret store of each host it is sent "
                     "to from then on: whoever controls that host can use it",
    "llm-unshare": "unsharing removes the server's copies (and the keys sent) from every host it was shared with: "
                   "sessions there cannot start with it any more",
    "team-stop": "stopping a team ends what runs in every member and its board",
    "team-delete": "deleting a team removes its members with their HOMEs and its board",
    "image-file": "a host file added to an image's extension is built into the image: every later start of it can "
                  "read it",
    "image-remove": "removing an extension drops what it adds from the next build (a variant's image goes with it, "
                    "unless kept)",
    "login-logout": "logging out forgets the stored login of that agent: its sandboxes need a new login",
    "kit-hooks-trust": "trusted hooks of a kit run in every later start with that kit",
    "bridge-add": "a bridge lets one running session reach another as it allows (messages, questions, files, "
                  "observing) until either session ends or it is revoked",
    "bridge-revoke": "revoking a bridge ends it now: both sessions lose it at once",
    "bridge-resume": "resuming a bridge lifts its suspension: the sessions reach each other again as it allows",
    "notify-add": "a phone channel sends that host's questions and alarms - the kind, the run's name, a short what and, "
                  "with the detail full, destinations and paths - to the service it names",
    "notify-remove": "removing a phone channel: its questions and alarms no longer reach you there",
    "schedule-add": "a schedule starts that agent on that host by itself, on its timetable or trigger, under the "
                    "rules of a normal start; its questions are answered as its ask mode says (off: refused)",
    "schedule-remove": "removing a schedule: it starts nothing any more, and without keep_history its runs' "
                       "reports go too",
    "schedule-timer": "the timer runs sandbox-ai schedule tick every minute as that host's user (a systemd user "
                      "timer or a LaunchAgent): off, no schedule starts by itself",
    # what runs and has an update (sandbox-ai outdated, mcp restart, mcp_update_mode / toolchain_update_mode)
    "mcp-allow": "the MCP server reaches that target now, until it stops (keep: at every start too); a cloud's "
                 "metadata service only as you name it - an address and port or a network that holds it, said with a "
                 "warning: it hands the server this host's cloud credentials - never by a name; refused while a start "
                 "it serves runs in the modes high or paranoid",
    "mcp-instance-restart": "restarting an MCP server's running instances ends their open connections now (a tool call "
                            "under way fails); the starts they serve reach the new image with their next connection",
    "outdated-update": "what runs there and has an update is taken now: MCP servers get the newer image their catalog "
                       "pins, toolchains the newest version of their line (each signature checked again), each image "
                       "named is built again (a running session keeps its image until it is restarted)",
    "outdated-mode": "the update mode of what runs decides what that host does by itself: off says nothing, notify "
                     "tells, ask asks, auto takes a signed update in the update window when nothing uses it (never in "
                     "the modes high and paranoid)",
    "update-mode": "the update mode decides what that host's sandbox-ai does by itself: off checks nothing, notify "
                   "announces a newer signed release, download also fetches and checks it, auto also installs it in "
                   "its window while nothing runs (a timer as that host's user)",
    # ssh-keys kill RUN SESSION: a live SSH session of the agent's ends at once
    "ssh-session-end": "ending a live SSH session cuts what the agent runs through it at once (a shell, a transfer, "
                       "a forward)",
    # sandbox-ai spend raise: a running start's model requests may cost that much more than its budgets
    "spend-raise": "raising a budget lets the running start's model requests cost that much more (its refused "
                   "requests go again)",
    # the workspace review (sandbox-ai workspace review RUN --restore PATH) and the MCP tool pins (mcp tools NAME)
    "workspace-restore": "a restore puts the file back as it was at the start of the run: what the agent wrote there "
                         "is replaced (a file it added is removed)",
    "mcp-pin-repin": "re-pinning makes the list the server gave last the one its later lists are compared with: "
                     "what changed in it is no longer asked about",
    "mcp-pin-findings": "pinning a list the hidden-text checker found something in makes what may hide instructions "
                        "for the model the one its later lists are compared with: it is no longer asked about",
    "prompt-replace": "the prompt of that name in the library is written over: its text is gone",
    "prompt-delete": "the prompt is deleted from the library of that host: a start that names it does not start "
                     "until it names another",
    "file-replace": "the file of that name in the sandbox's folder is written over: what it held is gone (a "
                    "checkpoint of the workspace, if there is one, still has it)",
    "package-allow": "an allowed package passes the package guard's age check and its new-name check in every run "
                     "of that project (or, an exact version, of every project): a version too young to have been "
                     "reported, or a name somebody just registered, is then downloaded without a question",
    "dns-lists-allow": "an exception lets a name through whatever a DNS blocklist you ticked says: in every run of the "
                       "project, or of every project",
    "mcp-pin-forget": "forgetting the pin lets the server's next list be pinned without a question (trust on first "
                      "use again)",
    # sandbox-ai supply-chain check --online: the project's package names and versions leave the host
    "supply-chain-online": "the online check sends the names and versions of the project's packages to their "
                           "registries and to osv.dev: they learn what the project uses",
}
# The actions only a terminal asks for (its query carries confirm=1): no route names them.
TERMINAL_CONFIRM = ("login-logout", "kit-hooks-trust")
# The order of protection (weakest first) that decides whether a default is lowered: any step down needs a confirm.
MODE_ORDER = ("open", "lax", "low", "medium", "high", "paranoid")
TELEMETRY_ORDER = ("off", "strict")  # telemetry is always off: no on (an old one on a host counts as off)
DEFAULT_MODE, DEFAULT_TELEMETRY = "medium", "off"
# The keys of defaults.json (agent_sandbox.DEFAULTS_KEYS but "version"; tests/test_web.py checks they agree): any
# other key is refused before anything reaches a host.
DEFAULT_KEYS = ("ask_timeout", "budget", "login", "canaries", "checkpoint_count", "checkpoint_days", "checkpoint_every",
                "checkpoint_exclude", "checkpoint_gb", "checkpoint_mounts", "checkpoint_start", "connection_bodies",
                "desktop_notifications", "file_reads", "keep_days", "llm_traffic", "llm_traffic_limit", "log_days", "pcap_limit",
                "loop_guard", "mode", "monitor_interval", "name_style", "preset_dirs", "safeguard_mute", "subnet",
                "dns_lists",
                "subnet6", "telemetry", "hide_secrets", "redact_activity",
                # the way out of egress-all MCP servers (session or internet) and the TLS name check of their connections
                "mcp_egress_default", "mcp_tls_check",
                # the limits an account or key has left: what is read, the threshold, the polls (limits.py checks it)
                "usage_limits",
                # the connection log's answers: the KiB of a body kept, media stored or not, the TLS proxy's debug record
                "response_body_limit", "response_media", "tls_debug",
                # the KiB of each direction of a connection that is no HTTP the proxy captures (0: none)
                "tcp_capture_limit",
                # the pentest profile every start without --pentest-profile applies (its name; approvals profiles list)
                "pentest_profile",
                # the instructions every start without --instructions is told (a prompt of the library, or a file)
                "instructions",
                # the storage check and its automatic rules (storage.py checks each value)
                "storage_check", "storage_threshold_gb", "storage_growth_gb", "storage_caches_days",
                "storage_compact_days", "storage_pack_days", "storage_logs_days", "package_min_age_days",
                # the download caches of a kept HOME dropped at a start's end, by plain gc and the daily pass
                "prune_caches",
                # one decision per kind of question (--decide): an allow is asked first
                "decide",
                # the CA files of servers with a private CA (--upstream-ca): {HOST: FILE}
                "upstream_ca",
                # mirrors and registries of your own for the package guard: {HOST[/PREFIX]: ECOSYSTEM}
                "package_registries",
                "fix_questions",
                # what a stop does with what the run got that its project file lacks (keep.py)
                "keep_at_stop",
                # what a resume does with what the last run released for the run (keep.py)
                "again_at_resume",
                # whether a start tells its agent what its sandbox has (/sandbox/session/INTRO.md; intro.py)
                "agent_intro",
                # the update modes of what runs (outdated.py; /outdated-mode sets them, asked first)
                "mcp_update_mode", "toolchain_update_mode",
                # MCP servers take the newer image their signed catalog pins at the start (mcp.auto_update)
                "mcp_auto_update",
                # the folder of your own privacy rules (privacy.py; that host checks it, a removal is asked first)
                "privacy_rules",
                # which writes the privacy check's warnings are asked about (every, publish: asked first)
                "privacy_writes",
                # an address released because its name is (verified, ask; back to verified: asked first)
                "address_by_name",
                # the copy of the known malicious packages: daily (built at the installation, refreshed once a day
                # by the update timer) or off (asked first; it makes or removes the timer too)
                "packages_sync",
                # the images in use rebuilt by the update timer when outdated: daily (the default) or off
                "images_refresh")
# (and the update mode's, changed by /update-mode: it makes the timer too)
# fixes.COMMANDS: the commands of sandbox-ai a fix may be - what a terminal runs of a plan a host answered (fix_argv)
FIX_COMMANDS = ("build", "images", "mcp", "toolchain", "identities", "login", "vpn", "plugins", "kits", "hosts", "llm",
                "secrets", "publish-logins", "folder", "wizard", "workspace")


def own_fix_commands(commands):
    """COMMANDS (a fix's, as a host's plan names them) are all `sandbox-ai COMMAND ...` with a command of
    FIX_COMMANDS, each word one printable string: what a terminal on that host may run for the page."""
    return bool(commands) and isinstance(commands, list) and len(commands) <= 8 and all(
        isinstance(c, list) and len(c) > 1 and c[0] == "sandbox-ai" and c[1] in FIX_COMMANDS
        and all(isinstance(word, str) and word and word.isprintable() for word in c) for c in commands)


FIX_QUESTIONS = ("all", "each")  # fixes.QUESTIONS: fix_questions' values
PRIVACY_WRITES = ("every", "publish")  # agent_sandbox.PRIVACY_WRITES: privacy_writes' values, the default first
ADDRESS_BY_NAME = ("follow", "verified", "ask")  # agent_sandbox.ADDRESS_BY_NAME: address_by_name's values, the default first
MCP_EGRESS_DEFAULTS = ("session", "internet")  # agent_sandbox.MCP_EGRESS_DEFAULTS: mcp_egress_default's values
# packages.py's SPEC (runtime.package_spec checks it for good on that host): never an option's first character
PACKAGE_ECOSYSTEMS = ("npm", "pypi", "crates", "go", "rubygems", "nuget", "maven", "packagist")
PACKAGE_SPEC = re.compile(rf"(?:{'|'.join(PACKAGE_ECOSYSTEMS)}):[A-Za-z0-9@][A-Za-z0-9@._/:+~-]{{0,255}}")
# prompts.py's NAME, KINDS and TEXT_LIMIT (that host's own check is the one that counts)
PROMPT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._:()+-]{0,59}")
PROMPT_KINDS = ("instructions", "task")
PROMPT_TEXT_LIMIT = 32 << 10
PACKAGES_SYNC = ("daily", "off")  # agent_sandbox.PACKAGES_SYNC: packages_sync's values, the default first
IMAGES_REFRESH = ("daily", "off")  # agent_sandbox.IMAGES_REFRESH: images_refresh's values, the default first
KEEP_AT_STOP = ("ask", "save", "off")  # agent_sandbox.KEEP_AT_STOP: keep_at_stop's values, the default first
AGAIN_AT_RESUME = ("ask", "yes", "off")  # agent_sandbox.AGAIN_AT_RESUME: again_at_resume's values, the default first
KEEP_KINDS = ("host", "wildcard", "address", "network", "dns", "host-port", "device", "workspace", "mount", "mcp",
              "helper", "companion", "kit", "plugin", "toolchain", "limit", "mode", "browser",
              "service", "login")  # keep.KINDS
FILE_READS = ("folders", "files", "off")  # runtime.FILE_READS: file_reads' values
CONNECTION_BODIES = ("text", "all")  # runtime.CONNECTION_BODIES
LLM_TRAFFIC_MODES = ("off", "llm", "all")  # runtime.LLM_TRAFFIC_MODES: llm_traffic's values
DESKTOP_NOTIFICATIONS = ("all", "alarms", "none")  # agent_sandbox.DESKTOP_NOTIFICATIONS
NAME_STYLES = ("codename", "project")  # agent_sandbox.NAME_STYLES: name_style's values


def shared_risk(value):
    """(the risk in words, the shared suffix) of the host wildcard VALUE below a shared service, or None (an own
    domain's, or one the command refuses always: it says why)."""
    runtime = module("runtime")
    try:
        shared = runtime.shared_wildcard(value)
    except ValueError:
        return None
    return (runtime.shared_wildcard_risk(value), shared) if shared else None


# An action asked by a question of its own beside another one of the same request (CONFIRM_KEYS: the key its yes is
# sent as, else "confirm"): a wildcard below a shared service in a net allow, which the net-allow yes is not.
# (canary-resume: the answer to a canary's pause is a flag of its own - the usual {"confirm": true} of a restart or
# a resume never lets a sandbox a canary paused run on)
CONFIRM_KEYS = {"shared-wildcard": "confirm_shared_wildcard", "mcp-build": "confirm_build", "canary-resume": "canary",
                "mcp-pin-findings": "confirm_findings"}


MCP_BUILD_HINT = re.compile(r"`sandbox-ai mcp add (?P<name>[A-Za-z0-9_-]{1,32}) --build(?P<unsigned> --unsigned)?"
                            r"(?P<mounts>(?: --mount [^`\s]+)*)` builds it here")


def mcp_build_hints(text):
    """[{"name", "unsigned", "mounts": [{target, host, mode}]}] of the servers a start's refusal TEXT names as built
    with `mcp add NAME --build` (agent_sandbox.mcp_build_offers): the page offers each one's build."""
    found = []
    for match in MCP_BUILD_HINT.finditer(str(text)):
        mounts = []
        for value in match["mounts"].split(" --mount ")[1:]:
            target, _, rest = value.partition("=")
            host, _, mode = rest.partition(":")
            mounts.append({"target": target, "host": host, "mode": mode or "ro"})
        found.append({"name": match["name"], "unsigned": bool(match["unsigned"]), "mounts": mounts})
    return found[:8]


def private_address(status, out, err):
    """An allow sandbox-ai refused because the name points only at non-public addresses (approvals.PRIVATE_SAID):
    a confirmation the page asks for (net-allow, params private) and sends again with "private" - never the
    option to type (dead-end round R06). None: any other failure, said as usual."""
    text = printable_lines(f"{err}\n{out}")
    if module("approvals").PRIVATE_SAID not in text:
        return None
    line = next(each for each in text.splitlines() if module("approvals").PRIVATE_SAID in each)
    why = line.removeprefix("sandbox-ai approvals: ").split("; open them anyway")[0].strip()[:600]
    return Refused(400, f"{why}: open it for the sandbox all the same?: send {{\"confirm\": true}}", confirm="net-allow",
                   code="confirm-needed", params={"action": "net-allow", "detail": why, "private": "yes"})


def pin_findings(status, out, err):
    """A re-pin sandbox-ai refused for the hidden-text checker's findings (mcp tools NAME --repin --json: {"pinned":
    false, "findings"}): a confirmation the page asks for with the findings shown (mcp-pin-findings) and sends again
    with "force" - the human decides (dead-end R30b). None: any other failure, said as usual."""
    try:
        found = json.loads(out)
    except (ValueError, RecursionError):
        return None
    if not isinstance(found, dict) or found.get("pinned") is not False or not isinstance(found.get("findings"), list):
        return None
    lines = [printable(str(line))[:300] for line in found["findings"][:20]]
    why = "the list seen last holds text that may hide instructions: " + "; ".join(lines)
    return Refused(400, f"{why[:1500]}: pin it anyway?: send {{\"confirm_findings\": true}}", confirm="mcp-pin-findings",
                   code="confirm-needed", params={"action": "mcp-pin-findings", "detail": "; ".join(lines)})


def confirmed(body, action, detail=None, code="confirm-needed", params=None):
    """Refused unless BODY carries {"confirm": true} (the key of CONFIRM_KEYS for ACTION): ACTION is a key of
    NEEDS_CONFIRM (its reason in the error, DETAIL first when given). CODE and PARAMS: the refusal's, for the page's
    own words (default: confirm-needed with the action and DETAIL)."""
    if action not in NEEDS_CONFIRM:
        raise KeyError(action)  # a route asking for an action the table does not have: a bug, never a pass
    key = CONFIRM_KEYS.get(action, "confirm")
    if body.get(key) is not True:
        why = f"{detail}: {NEEDS_CONFIRM[action]}" if detail else NEEDS_CONFIRM[action]
        raise Refused(400, f"{why}: send {{\"{key}\": true}}", confirm=action, code=code,
                      params=params if params is not None else {"action": action, "detail": detail or ""})


CONNECTION_OUTCOMES = ("allowed", "refused", "asked", "pentest-all", "error", "problems")


def connection_filters(body):
    """The search and filters of POST .../connections as sandbox-ai logs --connections takes them (conn_filter.py there):
    grep (with regex, case), host, method, status, outcome, protocol, kind, content_type, size and time (ranges); each
    one line, passed as --NAME=VALUE (never an option of its own); what they say is checked there (a wrong one: its
    usage line, status 2)."""
    found = []
    for key, limit in (("grep", 500), ("host", 254), ("method", 100), ("status", 100), ("outcome", 20),
                       ("protocol", 100), ("kind", 100), ("content_type", 100), ("size", 100), ("time", 100)):
        if body.get(key) not in (None, ""):
            value = one_line(body[key], key, limit)
            if key == "outcome" and value not in CONNECTION_OUTCOMES:
                raise Refused(400, f"outcome is one of {', '.join(CONNECTION_OUTCOMES)}")
            found.append(f"--{key.replace('_', '-')}={value}")
    for key in ("regex", "case"):
        if flag(body, key):
            if not any(item.startswith("--grep=") for item in found):
                raise Refused(400, f"{key} goes with grep")
            found.append(f"--{key}")
    # What a filter says is checked here first, as the host's conn_filter reads it: a wrong one is that field's error
    # (bad-filter, its field), never the command's usage text with a Try again (r8 L8-3).
    given = {item[2:].partition("=")[0].replace("-", "_"): item.partition("=")[2] for item in found if "=" in item}
    try:
        module("conn_filter").Filters(**{key: given.get(key) for key in ("host", "method", "status", "outcome",
                                                                          "content_type", "protocol", "kind", "size",
                                                                          "time")})
        if "--regex" in found:
            re.compile(given["grep"])
    except (ValueError, re.error) as exc:
        field = str(exc).partition(":")[0] if isinstance(exc, ValueError) else "grep"
        field = {"from": "time", "to": "time", "search": "grep"}.get(field, field)
        raise Refused(400, printable(str(exc))[:300], code="bad-filter",
                      params={"field": field if field in CONN_FILTER_FIELDS else "grep"}) from None
    return found


CONN_FILTER_FIELDS = ("grep", "host", "method", "status", "outcome", "protocol", "kind", "content_type", "size", "time")


def one_line(value, what, limit=1024):
    if not (isinstance(value, str) and value.strip() and len(value) <= limit and value.isprintable()):
        raise Refused(400, f"{what}: one line of at most {limit} characters")
    return value.strip()


def keep_ids(value, limit=200):
    """The ids of the items to save (sandbox-ai keep NAME --json lists them: KIND:VALUE), each passed as --only=ID."""
    if not isinstance(value, list) or len(value) > limit:
        raise Refused(400, f"keep is a list of at most {limit} item ids")
    for item in value:
        if not (isinstance(item, str) and 0 < len(item) <= 600 and item.isprintable() and
                item.partition(":")[0] in KEEP_KINDS and item.partition(":")[2]):
            raise Refused(400, "keep: an item id is KIND:VALUE, as sandbox-ai keep NAME --json lists it")
    return list(dict.fromkeys(value))


def again_words(body, restart=True):
    """The answer of BODY["again"] to what a restart or resume offers again - {"again": true | false | [ids]}: the page
    asked with the start's list (GET .../again: of a stopped session what its last run released for the run, of a
    running one what its restart would offer) - as the words of resume, mode and mcp attach|start: --again (every
    item offered: it widens what the sandbox reaches, asked first: net-allow), --no-again (none, forgotten) or
    --again-only=ID ... (exactly these). None given: no words (the host's again_at_resume decides, and without a terminal
    nothing is released again, said in a line). RESTART false: an answer to the question of a restart goes with one."""
    again = body.get("again")
    if again is None:
        return []
    if not restart:
        raise Refused(400, "again answers the question of a restart: it goes with restart")
    if again is True:
        confirmed(body, "net-allow")
        return ["--again"]
    if again is False:
        return ["--no-again"]
    ids = keep_ids(again)
    if ids:
        confirmed(body, "net-allow")
    return [f"--again-only={i}" for i in ids] if ids else ["--no-again"]


def kept_words(body):
    """The answer of BODY["take_kept"] to what you kept 'always' that a start does not read (the page asked with GET
    .../kept): true - --take-kept (the allowances join this start, widening what the sandbox reaches: asked first,
    net-allow), false - --no-take-kept; none given: no words (a terminal is asked, a script told)."""
    value = body.get("take_kept")
    if value is None:
        return []
    if not isinstance(value, bool):
        raise Refused(400, "take_kept is true or false")
    if value:
        confirmed(body, "net-allow")
        return ["--take-kept"]
    return ["--no-take-kept"]


def restart_words(body, restart):
    """The answers of BODY to both questions of a restart (again_words, kept_words) as the command's words; RESTART
    false: none may be given (an answer to a restart's question goes with one). Review 2026-12-21 R2-2, R2-7: every
    restart the page sends (resume, mode, mcp attach|start, agents add) takes both."""
    if not restart and body.get("take_kept") is not None:
        raise Refused(400, "take_kept answers the question of a restart: it goes with restart")
    return again_words(body, restart) + (kept_words(body) if restart else [])


def answer_kind(word):
    """"again" (--again, --again-only=ID, --no-again), "kept" (--take-kept, --no-take-kept) or None: which question of
    a restart WORD answers."""
    word = str(word)
    if word in ("--again", "--no-again") or word.startswith("--again-only"):
        return "again"
    return "kept" if word in ("--take-kept", "--no-take-kept") else None


def answers_since(args):
    """{kind: the release that takes it} for the command ARGS: which answers of a restart which sandbox-ai takes."""
    if args[:1] == ["resume"]:
        return {"again": AGAIN_AT_RESUME_SINCE, "kept": KEPT_ALWAYS_SINCE}
    if args[:1] in (["mode"], ["mcp"]):
        return {"again": RESTART_AGAIN_SINCE, "kept": RESTART_ANSWERS_SINCE}
    return {"again": RESTART_ANSWERS_SINCE, "kept": RESTART_ANSWERS_SINCE}


def answers_left_out(host, args, runner=None):
    """The answer words of ARGS (answer_kind) that HOST's sandbox-ai is known not to take - its kept version is older
    than the release that brought them (bug class B2: a restart on an older host must still run); a status kept
    longer than STATUS_TTL asked again first, through RUNNER (checked_version) -; [] for this machine, a host that
    takes them and one whose version is not known (its refusal says it: Api.answered)."""
    hosts = module("hosts")
    if host == hosts.LOCAL:
        return []
    since = answers_since(list(args))
    _, key = checked_version(host, max(since.values()), runner)
    if not key:
        return []
    return [word for word in args if answer_kind(word) and key < since[answer_kind(word)]]


RESTART_COMMANDS = ("resume", "mode", "mcp", "agents")


def answers_taken(host, runner=None):
    """{command: {"again": bool, "kept": bool}}: which questions of a restart HOST's sandbox-ai takes the answers of
    (answers_left_out), so that the page asks only those - an answer it would drop is never asked (review 2026-12-21
    r5 L3, as the app's restart_answers). This machine and a host whose version is not known: all of them. A stale
    kept status is asked again through RUNNER (checked_version)."""
    hosts = module("hosts")
    newest = max(since for command in RESTART_COMMANDS for since in answers_since([command]).values())
    key = None if host == hosts.LOCAL else checked_version(host, newest, runner)[1]
    return {command: {kind: not key or key >= since for kind, since in answers_since([command]).items()}
            for command in RESTART_COMMANDS}


def older_note(host, left):
    """What the answer of a restart on an older HOST says: its sandbox-ai did not take LEFT (its words)."""
    version = module("hosts").known_version(host)[0]
    return (f"sandbox-ai {version + ' ' if version else ''}on {host} is older: the restart ran without "
            f"{' '.join(dict.fromkeys(left))} (it asked nothing)")


def net_items(body, key, limit=32):
    """The items of BODY[KEY] (a list of strings) for `sandbox-ai net allow|revoke`: each string may list several,
    separated by commas or spaces (as the launcher's list options take them: "pypi.org, *.example.com"), empty ones
    left out, each once; at most LIMIT in all. Each is then checked on its own and passed as --flag=ITEM."""
    items = list(dict.fromkeys(item for value in strings(body.get(key, []), key, limit)
                               for item in re.split(r"[\s,]+", value) if item))
    if len(items) > limit:
        raise Refused(400, f"{key}: at most {limit} items")
    return items


def strings(value, what, limit=64):
    if not (isinstance(value, list) and len(value) <= limit and all(isinstance(v, str) and len(v) <= 4096
                                                                       and "\0" not in v for v in value)):
        raise Refused(400, f"{what} is a list of strings")
    return value


class FanOut:
    """One question to many hosts at once (their open questions, their starts), with at most one request in flight
    per host: a host that has not answered yet (an unreachable one takes its whole timeout) is not asked again on
    top of it. A second question meanwhile (the page drawn and its poll at once, two tabs) gets that host's last
    result (if it is at most KEEP seconds old) with its age, or else waits for the request in flight, up to its
    limit: never an error only because another one asked first. ASK(name) gives a host's result or raises
    (Refused: the message for the page)."""

    KEEP = 60

    def __init__(self, ask, clock=time.monotonic, wall=time.time):
        self.ask, self.clock, self.wall = ask, clock, wall
        self.lock = threading.Lock()
        self.flight = {}  # host -> (Future, monotonic time asked)
        self.last = {}    # host -> {"result" or "error", "at": monotonic, "seen": wall time}

    def run(self, name, future):
        try:
            found = {"result": self.ask(name)}
        except Refused as exc:
            # (its code too: the page offers that refusal's fix - a changed key looked at, a key set up - G6)
            found = {"error": str(exc), **({"code": exc.code} if exc.code else {})}
        except Exception as exc:  # noqa: BLE001 - one host's failure is that host's error, not the page's
            found = {"error": printable(f"{type(exc).__name__}: {exc}")[:600]}
        LOG.changed(("webui host", name), "error" in found, "webui",
                    f"{name}: " + (f"asking it failed: {found['error']}" if "error" in found else "answers"),
                    "WARNING" if "error" in found else "DEBUG")
        found.update(at=self.clock(), seen=self.wall())
        with self.lock:
            # A host forgotten meanwhile (its entry changed: forget()) keeps nothing of what the old one answered.
            if self.flight.get(name, (None,))[0] is future:
                del self.flight[name]
                self.last[name] = found
        future.set_result(found)

    def forget(self, name):
        """What is kept of NAME (its last result, the request in flight): its entry changed or went."""
        with self.lock:
            self.last.pop(name, None)
            self.flight.pop(name, None)

    def cached(self, name):
        """NAME's last result with its age ({"result" | "error", "age", "seen", "asking"}), or None: nothing asked."""
        with self.lock:
            last, flight = self.last.get(name), self.flight.get(name)
            if last is None:
                return None
            return {**last, "age": max(0.0, self.clock() - last["at"]), "asking": flight is not None}

    def usable(self, last, now):
        return last is not None and "result" in last and now - last["at"] <= self.KEEP

    def gather(self, names, seconds):
        """{host: {"result" | "error", "age": seconds since it was fetched, "seen": wall time, "asking": bool}}:
        each of NAMES asked unless a request to it still runs; waits up to SECONDS (+5) for the ones asked now, and
        for one already in flight without a recent result up to what is left of its own SECONDS (+5)."""
        waits = []  # (future, monotonic deadline)
        with self.lock:
            now = self.clock()
            for name in names:
                if name not in self.flight:
                    future = concurrent.futures.Future()
                    self.flight[name] = (future, now)
                    waits.append((future, now + seconds + 5))
                    threading.Thread(target=self.run, args=(name, future), daemon=True).start()
                elif not self.usable(self.last.get(name), now):
                    future, since = self.flight[name]
                    waits.append((future, since + seconds + 5))
        for future, deadline in waits:
            left = deadline - self.clock()
            if left > 0:
                concurrent.futures.wait([future], timeout=left)
        now, found = self.clock(), {}
        with self.lock:
            for name in names:
                flight, last = self.flight.get(name), self.last.get(name)
                if flight is None and last is not None:
                    found[name] = {**last, "age": max(0.0, now - last["at"]), "asking": False}
                elif self.usable(last, now):
                    found[name] = {**last, "age": max(0.0, now - last["at"]), "asking": True}
                else:
                    found[name] = {"error": f"no answer within {seconds} seconds", "age": 0.0, "asking": True,
                                   "seen": None}
        return found


def host_names():
    """(this machine and each host of `sandbox-ai hosts`, errors): a damaged hosts.json is named in the errors (as
    "hosts.json", which is no host's name) and this machine is asked all the same."""
    hosts = module("hosts")
    try:
        return [hosts.LOCAL, *sorted(hosts.load())], {}
    except (OSError, ValueError) as exc:
        return [hosts.LOCAL], {"hosts.json": printable(exc)[:600]}


def hosts_unreadable(exc):
    return Refused(500, f"the list of hosts (hosts.json) cannot be read: {printable(exc)[:600]}",
                   code="hosts-unreadable", params={"error": printable(exc)[:300]})


def hosts_file():
    """{name: entry} of hosts.json; a damaged one is Refused (500) with why, never a dropped connection."""
    try:
        return module("hosts").load()
    except (OSError, ValueError) as exc:
        raise hosts_unreadable(exc) from None


@contextlib.contextmanager
def hosts_locked():
    """hosts.json read, changed and written under its lock (hosts.hosts_file_lock: an flock on hosts.json.lock beside
    it, which `sandbox-ai hosts` and the app take as well), so that two changes at once do not lose one of them;
    one that waits too long for another writer is refused (409)."""
    with contextlib.ExitStack() as stack:
        try:
            stack.enter_context(module("hosts").hosts_file_lock())
        except ValueError as exc:
            raise Refused(409, printable(exc)[:600]) from None
        yield


def identity_file(value):
    """A host's key as the web takes it, beyond hosts.check (an absolute path below your HOME, links resolved): a
    regular file that is there, never a link, a folder or a device (add and test make it private)."""
    if value in (None, ""):
        return value
    try:
        mode = os.lstat(os.path.expanduser(value)).st_mode
    except (OSError, ValueError, TypeError):
        raise Refused(400, f"no key file {printable(value)[:300]}") from None
    if not stat.S_ISREG(mode):
        raise Refused(400, f"{printable(value)[:300]} is not a regular file: give the key file itself")
    return value
