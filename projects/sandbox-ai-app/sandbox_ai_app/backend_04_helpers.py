"""A part of backend.py (see BACKEND_PARTS: the parts run in its namespace, in order). Module-level helpers and
constants after the class: options, settings files, logs, network failures, remote questions, update logic."""
from __future__ import annotations

# The first words of a fix that is root's (fixes.tool_fix, the udev rule): run only in a terminal on its host, where
# sudo asks for the password - never in the background, never anything else a host's answer names.
ROOT_FIX_WORDS = ("sudo", "brew")


def root_fix_commands(item):
    """The commands of the fix ITEM (checked_fix_plan's, "manual") when each is one of root's a terminal may run (its
    first word in ROOT_FIX_WORDS, every word printable, no line break), else None."""
    commands = [list(command) for command in item.get("commands") or []]
    if not commands or len(commands) > 8:
        return None
    for command in commands:
        if not command or command[0] not in ROOT_FIX_WORDS or len(command) < 2 or any(
                not isinstance(word, str) or "\n" in word or "\0" in word or word != printable(word)
                or len(word) > 2000 for word in command):
            return None
    return commands


    # == end of the start/host agent's section ==


def weakening_options(launcher, options):
    """[(long name, value or None)] of the start OPTIONS (as a project file has them) that weaken the sandbox or widen
    what it may do or see, however they are written (short forms, bundles, -x=VALUE): the launcher's own table and
    parser (modes.weakening_options). A launcher without that table: every option is named (none goes unmarked)."""
    modes = getattr(launcher, "MODES", None)
    if modes is not None and hasattr(modes, "weakening_options"):
        return modes.weakening_options(launcher, options)
    return [(str(word).split("=", 1)[0], str(word).partition("=")[2] or None) for word in options
            if str(word).startswith("-")]


WEB_USER = re.compile(r"[a-z][a-z0-9_.-]{0,31}")  # webui.USER_NAME: a login of the web interface
WEB_LISTEN = "127.0.0.1:8443"  # webui.DEFAULT_LISTEN


def web_listen_address(value):
    """The address of LISTEN (ADDRESS:PORT, as `sandbox-ai web serve --listen` takes it), an ipaddress object;
    ValueError otherwise."""
    import ipaddress
    host, sep, port = (value or "").rpartition(":")
    if not sep or not port.isdecimal() or not 0 <= int(port) <= 65535:
        raise ValueError(f"--listen {printable(value)}: ADDRESS:PORT, e.g. 127.0.0.1:8443 or [::]:8443")
    return ipaddress.ip_address(host.strip("[]") or "127.0.0.1")


def web_listen_problem(value):
    try:
        web_listen_address(value)
    except ValueError as exc:
        return printable_text(str(exc)) if str(exc).startswith("--listen") else \
            f"--listen {printable(value)}: ADDRESS:PORT, e.g. 127.0.0.1:8443 or [::]:8443"
    return None


def web_listen_port(value):
    """The port of LISTEN (ADDRESS:PORT; checked by web_listen_address)."""
    web_listen_address(value)
    return int(value.rpartition(":")[2])


def free_local_port(preferred):
    """PREFERRED when nothing listens on it on this machine's loopback, else a free port the system names."""
    import socket
    for port in (preferred, 0):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.bind(("127.0.0.1", port))
                return probe.getsockname()[1]
        except OSError:
            continue
    raise ValueError("no free port on this machine's loopback")


def web_service_url(host_target, listen, local=False):
    """The https:// URL of a web interface that listens on LISTEN of a host reached as HOST_TARGET (its ssh
    USER@HOST; LOCAL: this machine): its own address, or for a wildcard listener (0.0.0.0, ::) the host's name - this
    machine's loopback address (127.0.0.1, ::1), never "localhost": a browser tries ::1 first, where another user of
    this machine may listen on the same port and take the password and TOTP code typed there."""
    address, port = web_listen_address(listen), web_listen_port(listen)
    if address.is_unspecified:
        name = ("127.0.0.1" if address.version == 4 else "::1") if local else \
            str(host_target or "").rpartition("@")[2] or "HOST"
    else:
        name = str(address)
    if ":" in name:
        name = f"[{name}]"
    return f"https://{name}:{port}/"


def web_listen_beyond(value):
    """Whether the web interface on LISTEN can be reached from other machines (any address but the loopback)."""
    return not web_listen_address(value).is_loopback


def marketplaces_document(document):
    """DOCUMENT if it is what `sandbox-ai plugins marketplaces --json` prints (version 1: marketplaces, agents and
    kits), else ValueError."""
    if not isinstance(document, dict) or document.get("version") != 1 or not isinstance(
            document.get("marketplaces"), list) or not isinstance(document.get("agents"), dict) \
            or not isinstance(document.get("kits"), list):
        raise ValueError("sandbox-ai plugins marketplaces --json: not a list of marketplaces (version 1)")
    return document


class WrittenNotTrusted(ValueError):
    """The project file is written (write_project) but could not be trusted: it is there, the launcher refuses it
    until it is trusted."""


class PinFindings(ValueError):
    """A re-pin a host's sandbox-ai refused for the hidden-text checker's FINDINGS (mcp tools NAME --repin --json:
    {"pinned": false, "findings"}): the page shows them and asks whether to pin it anyway (--force; dead-end R30b)."""

    def __init__(self, findings):
        self.findings = [printable(str(line))[:300] for line in findings[:20]]
        super().__init__("the list seen last holds text that may hide instructions:\n  " + "\n  ".join(self.findings))


class HostUnreachable(ValueError):
    """HOST gave no answer of its sandbox-ai: ssh itself failed (exit status 255: not reached, refused, a host key that
    changed) or nothing came in time. Not a refusal of the launcher there; str(): ssh's own words."""

    def __init__(self, host, message):
        super().__init__(message)
        self.host = host


class AgentsRefused(ValueError):
    """`sandbox-ai agents ...` or `team from-session|add-member|remove-member` refused (docs/AGENTS_LIVE_API.md):
    CODE ("restart", "refused", "too-old", ...), DATA its JSON answer, RESTART the words after sandbox-ai of the new
    start that gives it, or None."""

    def __init__(self, text, code=None, data=None):
        super().__init__(text)
        self.code, self.data = code, dict(data or {})
        restart = self.data.get("restart")
        self.restart = [str(word) for word in restart] if isinstance(restart, list) else None


class WorkspaceChanged(ValueError):
    """`kits restart-agent` refused: files its agent runs or reads at a start changed in the workspace since the start
    (sandbox-ai's JSON code "workspace-changes", security review G-02). FILES: "PATH (added|changed|removed)" each;
    the human may look at them and start it again with --accept-workspace-changes. DIGEST: the refusal's digest of
    those files (0.2.92: the accept names it, --accepted-changes, so that one added since is never accepted unseen)."""

    def __init__(self, text, files, digest=None):
        super().__init__(text)
        self.files = list(files)
        self.digest = digest if isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest) else None


class HostTooOld(ValueError):
    """The sandbox-ai on HOST does not know OPTIONS of COMMAND yet (require_options): told as an update to do. NEEDS
    (a version, this machine's: the command that has it): updated from here then (hosts update --from-here). Its words
    name no command to copy: the warning that shows them offers the update itself (update_offer, too_old_said)."""

    def __init__(self, host, command, missing, needs=None):
        super().__init__(host, command, missing)
        self.host, self.command, self.missing, self.needs = host, tuple(command), list(missing), needs

    def __str__(self):
        from .i18n import tr
        if self.needs is not None:
            text = tr("The sandbox-ai on {host} does not know `sandbox-ai {command}` yet: it needs a newer version "
                      "(this machine has {version}).", host=printable(self.host), command=" ".join(self.command),
                      version=printable(str(self.needs or "?")))
        else:
            text = tr("The sandbox-ai on {host} is too old for this: `sandbox-ai {command}` there does not know "
                      "{options}.", host=printable(self.host), command=" ".join(self.command),
                      options=", ".join(self.missing))
        return too_old(text, self.host, from_here=self.needs is not None)


# The words of "this host's sandbox-ai is too old" said lately ({words: (host, from_here)}, the newest last): a warning
# whose text holds them offers "Update sandbox-ai on HOST" right there (update_offer.box_button) - in any language,
# whoever put the message together around them.
TOO_OLD_SAID = {}
TOO_OLD_KEPT = 256


def too_old(text, host, from_here=False):
    """TEXT (what a page says: HOST's sandbox-ai - "local": this machine's; None: that of the host the page showing it
    works on - is too old for what was asked), noted so that the warning showing it offers the update (too_old_said);
    FROM_HERE: updated with this machine's copy (it has what HOST lacks). Returns TEXT. The app's own texts are noted
    by tr() itself (too_old_texts.TEXTS)."""
    text = str(text)
    if text.strip() and (host is None or isinstance(host, str) and host):
        TOO_OLD_SAID.pop(text, None)
        TOO_OLD_SAID[text] = (host, bool(from_here))
        while len(TOO_OLD_SAID) > TOO_OLD_KEPT:
            TOO_OLD_SAID.pop(next(iter(TOO_OLD_SAID)))
    return text


def forget_too_old(host, texts=None):
    """HOST's sandbox-ai is no longer too old (updated, or it answers or fails for another reason now): the words noted
    for it (too_old) - only those of TEXTS where given - no longer offer its update. Words as general as "{host}: no
    answer" (the Sessions page's) otherwise offered Update for whatever kept them later - a locked store's Unlock
    lost to them."""
    texts = None if texts is None else set(texts)
    for words, (whose, _here) in list(TOO_OLD_SAID.items()):
        if whose == host and (texts is None or words in texts):
            TOO_OLD_SAID.pop(words, None)


def local_too_old(what):
    """ "This sandbox-ai has no WHAT yet: update it." in the app's language - what a method of SandboxAI raises where
    this machine's sandbox-ai lacks something (a default's key, a command). tr() notes it as too old
    (too_old_texts.TEXTS), so the warning that shows it has "Update sandbox-ai" beside OK (audit r3 A10: the
    backend's own English "…yet; update it" was neither recognised nor translated)."""
    from .i18n import tr
    return tr("This sandbox-ai has no {what} yet: update it.", what=what)


def local_cannot_forward():
    from .i18n import tr
    return tr("This sandbox-ai cannot forward a socket of another host yet: update it.")


# The command an older text names for the update (the same in every language): another host's, this machine's.
UPDATE_HOST_NAMED = re.compile(r"sandbox-ai hosts update ([a-z0-9][A-Za-z0-9_.-]{0,62})(?![A-Za-z0-9_.-])")
UPDATE_HERE_NAMED = re.compile(r"(?<![\w-])sandbox-ai update(?![\w-]| --| mode)")


def too_old_said(text):
    """(host, from_here) when TEXT holds words too_old noted (the newest such words first), or names the update's
    command (sandbox-ai hosts update HOST; sandbox-ai update: this machine), else None. HOST None: the host the page
    that shows TEXT works on (update_offer.host_for)."""
    said = str(text or "")
    for words, found in reversed(list(TOO_OLD_SAID.items())):
        if words in said:
            return found
    named = UPDATE_HOST_NAMED.search(said)
    if named and named.group(1) not in ("local",):
        return named.group(1), False
    return ("local", False) if UPDATE_HERE_NAMED.search(said) else None


class ProjectReview:
    """What a project configuration holds, for the human to review before anything is applied."""

    def __init__(self, path, data, digest, trusted, changed):
        self.path, self.data, self.digest, self.trusted, self.changed = path, data, digest, trusted, changed
        self.document, self.agent, self.options, self.workspaces, self.agent_args = None, None, [], [], []
        self.problems, self.widening = [], []

    @property
    def usable(self):
        return not self.problems and self.agent is not None

    def text(self):
        """The file as it was read, for display (escaped)."""
        return printable(self.data.decode("utf-8", "replace"))


def remembered_rows(known):
    """[(project, entry, kind)] of approvals.remembered()'s {project: {"hosts", "tcp", "mcp_requests" (an MCP
    server's request allowed always: mcp:SERVER:METHOD[@HOST]), "privacy_warnings" (privacy:RULE@HOST), "push_warnings"
    (a push's warning allowed always: push:RULE@REPOSITORY), "kept_domains"
    (domain:D: a domain released always from a question, kept in the project file), "mcp_egress" (egress:SERVER:
    NAME-or-ADDRESS:PORT: an MCP server's destination allowed always), "blocked_hosts", "blocked_tcp"}} (also another host's
    JSON: only strings are taken, sorted)."""
    rows = []
    for project, entry in sorted((known if isinstance(known, dict) else {}).items()):
        if not isinstance(entry, dict):
            continue
        for kind, field in (("host", "hosts"), ("tcp", "tcp"), ("mcp-request", "mcp_requests"),
                            ("privacy-warning", "privacy_warnings"), ("push-warning", "push_warnings"),
                            ("domain", "kept_domains"), ("mcp-egress", "mcp_egress"),
                            ("blocked-host", "blocked_hosts"), ("blocked-tcp", "blocked_tcp")):
            values = entry.get(field)
            rows += [(str(project), value, kind) for value in (values if isinstance(values, list) else [])
                     if isinstance(value, str)]
    return rows


def valid_bridge_id(ident):
    """IDENT when it is a bridge's id (eight hex digits), or HOST:ID for one of a host of `sandbox-ai hosts` (the
    launcher asks that host over SSH); else ValueError."""
    if not isinstance(ident, str) or not re.fullmatch(r"(?:[a-z0-9][a-z0-9_-]{0,31}:)?[0-9a-f]{8}", ident):
        raise ValueError(f"not a bridge's id: {ident!r}")
    return ident


CHECKPOINT_ID = re.compile(r"\d{8}-\d{6}-[0-9a-f]{6}")  # a workspace checkpoint's id (sandbox-ai checkpoint)
CHECKPOINT_SECONDS = 1800  # a checkpoint, diff or restore of a large workspace (a first one copies every file)


def checkpoint_id(ident):
    if not isinstance(ident, str) or not CHECKPOINT_ID.fullmatch(ident):
        raise ValueError("not a checkpoint's id")
    return ident


def checkpoint_paths(paths):
    """--path=P for each of PATHS (relative to /work, /work/..., /workspaces/NAME/... or a host path), checked."""
    found = []
    for path in paths or ():
        if not isinstance(path, str) or not path.strip() or len(path) > 4096 or any(c in path for c in "\n\r\0"):
            raise ValueError("a path is one line")
        found.append(f"--path={path.strip()}")
    return found


SUPPLY_CHAIN_SECONDS, SUPPLY_CHAIN_ONLINE_SECONDS = 180, 420  # a big lockfile; online: one request per package
SUPPLY_CHAIN_FINDINGS, SUPPLY_CHAIN_SEVERITIES = 5000, ("block", "warn", "note")  # the most listed; worst first
SUPPLY_CHAIN_VERSION = "0.2.71"  # the sandbox-ai that has `supply-chain check`


class SupplyChainUnavailable(ValueError):
    """The sandbox-ai there has no `supply-chain check` (an older one)."""

    def __init__(self):
        from .i18n import tr  # (no Qt)
        super().__init__(tr("This sandbox-ai has no supply-chain check: it needs sandbox-ai {version} or newer "
                            "(sandbox-ai update).", version=SUPPLY_CHAIN_VERSION))


def _bounded(value, limit):
    """VALUE as a string of at most LIMIT characters (a number or text; anything else: empty)."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return ""
    return str(value)[:limit]


def _count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 1 << 31 else None


def parse_supply_chain(text):
    """The answer of `sandbox-ai supply-chain check --json` in TEXT, checked and bounded: {"directory", "checked",
    "online", "files": [str], "packages": {ecosystem: count}, "findings": [{"id", "severity", "kind", "ecosystem",
    "package", "version", "file", "line", "why", "fix"}] (worst first, at most SUPPLY_CHAIN_FINDINGS), "summary":
    {"block", "warn", "note"}, "notes": [str], "truncated": bool}. ValueError: not that JSON, or another version."""
    try:
        data = json.loads(text) if isinstance(text, str) and len(text) <= 64 << 20 else None
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        raise ValueError("the supply-chain check did not answer with its JSON")
    version = data.get("version")
    if isinstance(version, bool) or version != 1:
        raise ValueError(f"the supply-chain check answered in format {_bounded(version, 20) or '?'}: this app reads "
                         f"format 1 (update the app)")
    findings = []
    for item in data["findings"][:SUPPLY_CHAIN_FINDINGS * 2]:
        if not isinstance(item, dict):
            continue
        line, severity = item.get("line"), item.get("severity")
        findings.append({
            "id": _bounded(item.get("id"), 200),
            "severity": severity if severity in SUPPLY_CHAIN_SEVERITIES else "note",
            "kind": _bounded(item.get("kind"), 60), "ecosystem": _bounded(item.get("ecosystem"), 40),
            "package": _bounded(item.get("package"), 300), "version": _bounded(item.get("version"), 200),
            "file": _bounded(item.get("file"), 1000), "line": _count(line) or None,
            "why": _bounded(item.get("why"), 2000), "fix": _bounded(item.get("fix"), 2000)})
    findings.sort(key=lambda f: SUPPLY_CHAIN_SEVERITIES.index(f["severity"]))  # (stable: the command's order stays)
    truncated = len(findings) > SUPPLY_CHAIN_FINDINGS
    findings = findings[:SUPPLY_CHAIN_FINDINGS]
    summary = data.get("summary") if isinstance(data.get("summary"), dict) else {}
    counts = {key: _count(summary.get(key)) if _count(summary.get(key)) is not None else
              sum(1 for f in findings if f["severity"] == key) for key in SUPPLY_CHAIN_SEVERITIES}
    packages = data.get("packages") if isinstance(data.get("packages"), dict) else {}
    files = data.get("files") if isinstance(data.get("files"), list) else []
    notes = data.get("notes") if isinstance(data.get("notes"), list) else []
    return {"directory": _bounded(data.get("directory"), 4096), "checked": _bounded(data.get("checked"), 40),
            "online": data.get("online") is True,
            "files": [_bounded(f, 1000) for f in files[:500] if isinstance(f, str)],
            "packages": {_bounded(k, 40): v for k, v in list(packages.items())[:50] if _count(v) is not None},
            "findings": findings, "summary": counts,
            "notes": [_bounded(n, 1000) for n in notes[:50] if isinstance(n, str)], "truncated": truncated}


def valid_run(run):
    return isinstance(run, str) and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", run))


# The states of a start whose sandbox is there now (a paused one is frozen, an orphaned one lost its supervisor, its pod
# still runs): the pickers of a start put these above the stopped ones.
ALIVE_STATES = ("running", "paused", "orphaned", "starting")


def runs_now(state):
    """Whether a start's STATE (`sandbox-ai list`'s, a session's status) says its sandbox is there: running, paused,
    orphaned (its pod runs) or starting."""
    words = str(state or "").split()
    return bool(words) and words[0] in ALIVE_STATES


def plain_line(value):
    """VALUE is one printable line of at most 4096 characters, never read as an option."""
    return isinstance(value, str) and 0 < len(value) <= 4096 and value.isprintable() and not value.startswith("-")


def absolute_line(value):
    """VALUE is an absolute path on one printable line (a log folder, a project)."""
    return plain_line(value) and value.startswith("/")


def listed_file(value):
    """A file's name as `sandbox-ai session memory|files` lists it (a path in the start's HOME, one printable line):
    the command takes only a name of its own listing. ValueError for anything else."""
    if not (isinstance(value, str) and value and len(value) <= 4096 and value.isprintable()
            and not value.startswith(("/", "-"))):
        raise ValueError("a file is named as the listing names it")
    return value


# The kill switch (sandbox-ai net cut): its modes, and how long one host's answer may take (every run at once there).
CUT_MODES = ("remote", "local", "api", "all", "off")
CUT_WAIT = 90

# The security modes, laxest first (sandbox/modes.py NAMES; a test keeps both the same), and how long `sandbox-ai
# mode` may take: two dry runs of the start and the supervisor's answer; with --restart the stop and the new start.
MODE_NAMES = ("open", "lax", "low", "medium", "high", "paranoid")
MODE_WAIT = 120
MODE_RESTART_WAIT = 600
MODE_OLD = "no-mode-command"  # mode_answer's ValueError for a sandbox-ai without `sandbox-ai mode`


def mode_answer(result, host="local", refusals=False):
    """The object `sandbox-ai mode ... --json` printed, from RESULT ((status, out, err)). ValueError with why there
    is none: what it said ({"error"}), MODE_OLD for a sandbox-ai that does not know the command yet (a host to be
    updated), else the end of its output. A change it refused is an answer too ("refused" says why; with REFUSALS
    also when its status is 1, as a refused or half-done change has)."""
    status, out, err = result
    data = None
    with contextlib.suppress(ValueError, RecursionError):
        data = json.loads(out) if (out or "").strip().startswith("{") else None
    if isinstance(data, dict) and isinstance(data.get("error"), str):
        if data.get("code") == "canary-paused":  # (a canary paused it: the canary's own question - canary_pause)
            refused = AgentsRefused(printable_text(data["error"])[:2000], "canary-paused")
            refused.fixes = ()
            refused.resume = data["resume"] if isinstance(data.get("resume"), str) and valid_run(data["resume"]) \
                else None
            refused.canary = printable_text(str(data.get("canary") or ""))[:300]
            raise refused
        if data.get("code") == "paused" and isinstance(data.get("resume"), str) and valid_run(data["resume"]):
            # (a paused sandbox: with the start to resume, so that the app resumes it after a yes and changes the
            # mode - live_fixes.handled; round 3, R6)
            refused = AgentsRefused(printable_text(data["error"])[:2000], "paused")
            refused.fixes, refused.resume = (), data["resume"]
            raise refused
        raise ValueError(printable_text(data["error"])[:2000])
    if isinstance(data, dict) and (status == 0 or "refused" in data):
        return data
    text = (err or out or "").strip()
    if "unknown command" in text and "mode" in text:
        raise ValueError(MODE_OLD)
    raise ValueError(printable_text(text)[-1500:] or f"exit status {status}")


def mode_entry(run_record):
    """A running sandbox's run.json RUN_RECORD ("mode": {"name", "started", "restart"}) as the fields a list entry
    has (mode_of_record reads them): {"mode", "mode_started", "mode_pending"}."""
    mode = run_record.get("mode") if isinstance(run_record, dict) else None
    mode = mode if isinstance(mode, dict) else {}
    return {"mode": mode.get("name"), "mode_started": mode.get("started") or mode.get("name"),
            "mode_pending": mode.get("restart") if isinstance(mode.get("restart"), list) else []}


def mode_of_record(record):
    """(mode, started, pending) of a start's list entry RECORD (`sandbox-ai list --json`: "mode", "mode_started",
    "mode_pending"): its security mode now, the one of its start (the same unless `sandbox-ai mode` changed it while
    it runs) and what of it still needs a restart; (None, None, []) for none (not running, an MCP server)."""
    record = record if isinstance(record, dict) else {}
    mode = record.get("mode") if record.get("mode") in MODE_NAMES else None
    started = record.get("mode_started") if record.get("mode_started") in MODE_NAMES else mode
    pending = record.get("mode_pending")
    pending = [str(item) for item in pending if isinstance(item, str)] if isinstance(pending, list) else []
    return mode, started, pending


def cut_name(value):
    """VALUE if it names a cut ("api", or modes that hold together: "remote+api"), else None."""
    parts = value.split("+") if isinstance(value, str) else []
    return value if parts and all(part in CUT_MODES[:-1] for part in parts) else None


def answer_report(result):
    """The report of an `approvals allow|deny --all --json` RESULT ((status, out, err)): {"decision", "scope",
    "answered", "questions", "skipped", "failed"} (the lists of dicts, their texts escaped), or None when it said no
    report (an older sandbox-ai, no answer, a refusal: its error text explains)."""
    try:
        report = json.loads(result[1])
    except (ValueError, TypeError, IndexError, RecursionError):
        return None
    if not isinstance(report, dict) or not isinstance(report.get("answered"), int) or isinstance(report["answered"], bool):
        return None

    def items(key, fields):
        return [{field: printable(str(entry.get(field) or ""))[:500] for field in fields}
                for entry in (report.get(key) if isinstance(report.get(key), list) else []) if isinstance(entry, dict)]
    return {"decision": report.get("decision") if report.get("decision") in ("allow", "deny") else "",
            "scope": report.get("scope") if report.get("scope") in SCOPES else "",
            "answered": report["answered"], "questions": items("questions", ("id", "sandbox", "kind", "scope")),
            "skipped": items("skipped", ("id", "sandbox", "kind", "why")),
            "failed": items("failed", ("id", "sandbox", "kind", "error"))}


def cut_report(result):
    """The runs of a `sandbox-ai net cut ... --json` RESULT ((status, out, err)): [{"run", "name", "for", "ok", "cut",
    "error"}], or None when it said no report (an older sandbox-ai, no answer); then its error text explains."""
    try:
        report = json.loads(result[1])
    except (ValueError, TypeError, IndexError, RecursionError):
        return None
    runs = report.get("runs") if isinstance(report, dict) else None
    if not isinstance(runs, list):
        return None
    return [{"run": str(entry.get("run") or ""), "name": str(entry.get("name") or entry.get("run") or ""),
             "for": entry.get("for") if isinstance(entry.get("for"), str) else None, "ok": entry.get("ok") is True,
             "cut": cut_name(entry.get("cut")),
             "error": str(entry.get("error") or "")} for entry in runs if isinstance(entry, dict)]


def valid_directory(path):
    """An absolute path of one line (never read as an option)."""
    path = str(path or "")
    return path.startswith("/") and len(path) <= 4096 and path.isprintable() and "\0" not in path


def valid_remote(value):
    """A folder of another machine as sandbox-ai takes it (sshfs://[USER@]HOST[:PORT]/PATH; remote_source.parse)."""
    from . import remote_source
    return remote_source.valid_source(value)


WORKSPACE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")  # workspaces.NAME: workspace add --name NAME


def valid_workspace_name(name):
    """NAME for /workspaces/NAME as `sandbox-ai workspace add --name` takes it: 1-64 letters, digits, '_', '.' or
    '-', starting with a letter or digit (never "." or "..")."""
    return isinstance(name, str) and bool(WORKSPACE_NAME.fullmatch(name)) and name not in (".", "..")


DEVICE_SCAN_KINDS = ("usb", "serial", "video", "render", "kvm", "sound", "gpu", "input")  # devices.SCAN_KINDS
DEVICE_SCAN_LIMIT = 512
GPU_KINDS = ("nvidia", "dri", "rocm")  # agent_sandbox.GPU_KINDS


class DeviceScanMissing(ValueError):
    """The host's sandbox-ai has no `devices scan` (older than this app): its devices are typed in."""


USB_DEVICE = re.compile(r"usb:[0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}(?::[!-~]{1,126})?")  # devices.SELECTOR


# The options that accept a license for the human (sandbox-ai's toolchain_recipes.TERMS): only these are ever handed
# on from a host's answer (a catalog row, a template's row), and only after the human's yes.
LICENSE_OPTIONS = frozenset({"--accept-android-sdk-license"})


def license_terms(row):
    """{"id", "title", "by", "url", "option"} of the license a host's row (a toolchain of the catalog, one of
    sandbox-ai's own Containerfiles) says its downloads are under, or None: none, or not one this app knows how to
    accept (its option is none of LICENSE_OPTIONS)."""
    terms = row.get("terms") if isinstance(row, dict) else None
    if not isinstance(terms, dict) or terms.get("option") not in LICENSE_OPTIONS or \
            not all(isinstance(terms.get(key), str) and terms[key] for key in ("title", "by", "url")):
        return None
    return {key: str(terms.get(key) or "")[:200] for key in ("id", "title", "by", "url", "option")}


def valid_toolchain(value):
    """A toolchain's name as sandbox-ai takes it: NAME or NAME@VERSION (toolchains.spec)."""
    return isinstance(value, str) and bool(re.fullmatch(r"[a-z][a-z0-9-]{0,31}(?:@[0-9A-Za-z][0-9A-Za-z.+_-]{0,63})?",
                                                        value)) and value.partition("@")[0] != "bin"


# A refusal of `toolchain attach` (or of a start) that names a toolchain its host's store lacks: "the toolchain go,
# python is not in the store: sandbox-ai toolchain add go python", "the toolchain jdk 17 is not in the store
# (installed: 21.0.9): sandbox-ai toolchain add jdk@17" - the names after "toolchain add", each on its own line.
LACKING_TOOLCHAINS = re.compile(
    r"is not in the store(?: \([^()\n]{0,400}\))?: sandbox-ai toolchain add ([^\n]{1,400})$", re.MULTILINE)


def toolchains_lacking(text):
    """The toolchains (NAME or NAME@VERSION, each once) a host's refusal TEXT says its store lacks and that `sandbox-ai
    toolchain add NAME` adds there (user report 2026-12-25: the app builds what it needs - asked once, added on that
    host, then attached). [] when it names none, or anything that is no toolchain's name (nothing else is run)."""
    found = []
    for match in LACKING_TOOLCHAINS.finditer(str(text or "")):
        names = match[1].split()
        if not names or not all(valid_toolchain(name) for name in names):
            return []
        found += [name for name in names if name not in found]
    return found


# A host where a running sandbox takes no toolchain (a Mac: podman machine's VM) keeps it for the next start and says
# so (toolchains.refuse_live): "--toolchain go is kept in the session's options: its next start has it - restart it
# now with: sandbox-ai resume NAME --restart".
KEPT_TOOLCHAIN = re.compile(r"(?:is kept in the session's options: its next start has it|is out of the session's "
                            r"options now: its next start is without it) - restart it now with: "
                            r"sandbox-ai resume (\S{1,200}) --restart")
# The toolchains a detach of another needs taken out first (toolchains.detach: "rust requires cc: detach it first").
TOOLCHAIN_NEEDED_BY = re.compile(r"([a-z][a-z0-9-]{0,31}(?:, [a-z][a-z0-9-]{0,31})*) requires [a-z][a-z0-9-]{0,31}: "
                                 r"detach it first")


def toolchain_restart(text):
    """The session a host's answer TEXT to `toolchain attach` says gets the toolchain only by a restart (`resume NAME
    --restart`), or None."""
    match = KEPT_TOOLCHAIN.search(str(text or ""))
    return match[1] if match and valid_run(match[1]) else None


def toolchains_needing(text):
    """The toolchains a host's answer TEXT to `toolchain detach` says require the one detached (to be detached
    first), or []."""
    match = TOOLCHAIN_NEEDED_BY.search(str(text or ""))
    return match[1].split(", ") if match else []


def toolchain_version_key(version):
    """VERSION for ordering as sandbox-ai orders them (toolchains.version_key): its numbers first, then its text."""
    return [int(part) for part in re.findall(r"[0-9]+", str(version))][:8], str(version)


def toolchain_selector(name, version, versions, bare=True):
    """What a sandbox-ai with versions (toolchains.selector) takes for NAME VERSION among VERSIONS: NAME for the newest
    (unless not BARE), else the shortest NAME@START that picks it up to a '.', '+', '-' or '_' (jdk@17,
    python@3.12), else NAME@VERSION."""
    versions = {*versions, version}

    def newest(start=None):
        found = [v for v in versions if start is None or v == start
                 or (v.startswith(start) and v[len(start)] in ".+-_")]
        if start is not None and start in versions:
            found = [start]
        return max(found, key=toolchain_version_key) if found else None
    if bare and newest() == version:
        return name
    for index, char in enumerate(version):
        if char in ".+-_" and newest(version[:index]) == version:
            return f"{name}@{version[:index]}"
    return f"{name}@{version}"


def toolchain_choices(found, attached=()):
    """What a list of toolchains offers of a host's store and signed catalog (FOUND: host_toolchains):
    [{"value", "name", "version", "row", "stored"}] - every version in the store, then the catalog's versions that
    are not, newest of a name first. "value" is what --toolchain, `toolchain add` and `attach` take for exactly that
    version, among the store's and the catalog's: NAME for the newest of both, else NAME@START (jdk@17); never NAME
    alone for one of the catalog when the store has another version of NAME (NAME at a start is the store's
    newest). A host's sandbox-ai before versions (its rows name no "toolchain") takes exact versions only:
    NAME@VERSION. A name in ATTACHED (one version of a toolchain per sandbox) is left out."""
    installed = [row for row in found.get("installed") or [] if row.get("name") not in attached]
    catalog = [row for row in found.get("catalog") or [] if row.get("name") not in attached]
    versioned = any("toolchain" in row for row in [*installed, *catalog])
    stored = {}
    for row in installed:
        stored.setdefault(row["name"], set()).add(row["version"])
    known = {name: set(versions) for name, versions in stored.items()}
    for row in catalog:
        known.setdefault(row["name"], set()).add(row["version"])

    def value_of(row, in_store):
        name, version = row["name"], row["version"]
        bare = in_store or not stored.get(name)
        if versioned:
            return toolchain_selector(name, version, known[name], bare=bare)
        among = stored[name] if in_store else known[name]
        newest = max(among, key=toolchain_version_key)
        return name if bare and version == newest else f"{name}@{version}"

    def ordered(rows):
        return sorted(rows, key=lambda row: (row["name"], [-n for n in toolchain_version_key(row["version"])[0]]))
    choices, values = [], set()
    for row in ordered(installed):
        value = value_of(row, True)
        if value not in values:
            values.add(value)
            choices.append({"value": value, "name": row["name"], "version": row["version"], "row": row,
                            "stored": True})
    for row in ordered(catalog):
        value = value_of(row, False)
        if row["version"] not in stored.get(row["name"], ()) and value not in values:
            values.add(value)
            choices.append({"value": value, "name": row["name"], "version": row["version"], "row": row,
                            "stored": False})
    return choices


def valid_device(path):
    """A device path of one line under /dev, or a USB device by identity, usb:VENDOR:PRODUCT[:SERIAL] (as
    `sandbox-ai devices add` takes it); never read as an option."""
    path = str(path or "")
    if USB_DEVICE.fullmatch(path):
        return True
    return path.startswith("/dev/") and len(path) <= 4096 and path.isprintable() and ".." not in path.split("/")


# -- one confirmation policy --
# What ends, removes or weakens something: the web interface's table (webui.NEEDS_CONFIRM: the same actions;
# tests/test_backend.py compares them with webui.py), and the app's own on top (APP_NEEDS_CONFIRM: what no route of the
# web interface does; none now). Every call path of the app that does one of these asks first through
# widgets.ask_first(), which asks needs_confirm() (tests/test_references.py walks the mutating calls of the pages).
NEEDS_CONFIRM = {
    "checkpoint-restore": "a restore puts the workspaces back as the checkpoint holds them: what changed since is "
                          "replaced or removed (a checkpoint of the state now is taken first, so it can be undone)",
    "checkpoint-delete": "deleting a checkpoint removes it and the content only it held, for good",
    "session-export": "the archive holds the start's HOME as its agent left it - its transcripts, its memory, the "
                      "files it kept (logins and keys are left out) - in a new file on that host",
    "session-export-secrets": "the archive then holds the start's logins, keys and secrets too: whoever has it can "
                              "log in as you with them, wherever it goes",
    "session-grant-approvals": "the network approvals are granted again as options of that session: it reaches those "
                               "destinations at every start",
    "session-import": "the imported session's configuration gives the sandbox secrets or folders of this machine (as "
                      "listed): they reach it at its first resume",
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
    "mcp-allow": "the MCP server reaches that target now, until it stops (keep: at every start too); a cloud's "
                 "metadata service only as you name it - an address and port or a network that holds it, said with a "
                 "warning: it hands the server this host's cloud credentials - never by a name; refused while a start "
                 "it serves runs in the modes high or paranoid",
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
    "storage-apply": "the chosen items of the storage check run: caches, build output, toolchains or old transcripts "
                     "removed for good, transcripts compacted, HOMEs packed - as each one says",
    "gc": "gc removes the leftovers of ended starts, and kept starts unused for that long with their HOME, for good",
    "session-transfer": "the session is sent to the other host and started there with its options - the folders, "
                        "secrets and network allowances they name are that host's then, and what it lacks for the "
                        "start is made there; a move stops it at its own host (deleted there only when chosen), "
                        "replace deletes a session of that name at the target first",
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
    # (the web interface's Web logins on its Hosts page: dead-end R09)
    "web-user-remove": "removing a login of a web interface ends its sessions there at their next request; it logs "
                       "in no more until it is added again",
    "host-install": "installing sandbox-ai on a host puts this machine's copy (or the signed release) there, for the "
                    "SSH user or for every user, as root or with sudo",
    "secret-delete": "deleting a secret takes it from every start, VPN profile and Git login that names it",
    "secret-replace": "a secret of that name exists: its value is replaced",
    # (Claude's setup token, kept by login claude --setup-token: the web interface's Logins page; the app's
    # Credentials page and Login… replace it - forgetting it is the web interface's alone for now)
    "setup-token-replace": "a Claude setup token is kept already: it is replaced (sessions that use it take the new "
                           "one only when it is given to them)",
    "setup-token-forget": "forgetting the Claude setup token stops the starts with --auth-setup-token from starting "
                          "until one is kept again",
    'project-trust': 'a trusted project configuration gives every later start of that project its options',
    'project-forget': 'a project configuration no longer trusted stops the starts of that project from starting until it is trusted again',
    'mcp-stop': 'stopping an MCP server ends it for every start that uses it now',
    "mcp-remove": "removing an MCP server takes it from your servers: its instances stop, the starts that use it "
                  "go without it",
    "mcp-update": "the server's image is replaced by the newer one its catalog pins (its signature checked again; its "
                  "folders, variables, limits and network stay): every later start runs that image",
    'mcp-unsigned': 'an MCP server from a catalog no trusted key signed is taken without that check',
    "mcp-build": "an MCP server its catalog has no signed image of is built on that host from its source at the commit "
                 "and source archive shown, and added unsigned: nobody signed the image built",
    'mcp-writable-mount': 'a writable mount lets the MCP server change that directory on the host',
    "mcp-internet": "network internet lets the MCP server reach the whole internet, whatever the allow-list of the "
                    "session that uses it says",
    "mcp-lan": "network lan lets the MCP server reach your local network and that host, not only the internet",
    'git-login-add': 'a Git login is used by the connection proxy of every sandbox that reaches that server',
    "login-replace": "a login for that server or kind exists: its token is replaced by this secret's for every later "
                     "start that uses it",
    "mcp-replace": "an MCP server of that name exists: its definition is replaced for every start that uses it",
    "mcp-copy": "an MCP server copied from another host is defined on this one, with the folders, variables and "
                "network shown (a server of that name replaced where asked), and reached by the start it is attached "
                "to",
    'login-remove': 'removing a login or an identity takes it from every later start that uses it',
    'net-keep': "keeping what the run was given writes it into the project's .sandbox-ai.json: every later start of that project gets it",
    'start-restart': 'restarting a running start ends what runs in it now (the agent continues its conversation)',
    'canary-tokens': "the run's canary tokens in full: decoys, but shown here they can be copied and planted",
    'canary-resume': 'resuming a sandbox a canary paused lets it go on after something opened a decoy or sent a token away',
    'llm-insecure': 'plain http to an address outside your local networks is unencrypted: prompts, answers and the key can be read on the way',
    'vpn-socks': 'a SOCKS port in the sandbox lets what goes through it pass the connection proxy by',
    'login-logout': 'logging out forgets the stored login of that agent: its sandboxes need a new login',
    "login-import": "every sandbox of that agent started from now on uses this session's login: the central login is "
                    "replaced (with replace: also one of another account); the session keeps its own copy",
    "login-give": "an agent login given to a running sandbox lets its agent work as that account from now on; the "
                  "two then share the login",
    "login-unshadow": "the token taken out of the session's HOME is gone from that file; its agent is started again "
                      "and then uses its login file",
    "login-edit": "a changed login is what every later start that uses it logs in with (a sandbox that runs keeps "
                  "the login it was started with)",
    "secret-rename": "a renamed secret gets its new name in every login, VPN profile, trusted project file and kept "
                     "start that names it",
    "secret-send": "a secret sent to another host is kept in that host's secret store from then on: whoever controls "
                   "that host can use it",
    'kit-hooks-trust': 'trusted hooks of a kit run in every later start with that kit',
    'mcp-detach': 'detaching an MCP server from a running start closes its relay there now: the agent\'s connections to it end and its calls fail (its later starts go without it)',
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
    # sandbox-ai bridge (the web interface's Bridges page since 0.1.98)
    "bridge-add": "a bridge lets one running session reach another (its files, its agent, what it does); data can flow "
                  "from the more restricted one to the less restricted one",
    "bridge-revoke": "revoking ends the bridge at once: both sessions lose it, a call on its way ends",
    "bridge-resume": "resuming lets the sessions reach each other again after a kill switch or a canary alarm "
                     "suspended the bridge",
    # sandbox-ai notify (Settings > Notifications; the web interface's Defaults page)
    "notify-add": "a phone channel sends that host's questions and alarms - the kind, the run's name, a short what and, "
                  "with the detail full, destinations and paths - to the service it names",
    "notify-remove": "removing a phone channel: its questions and alarms no longer reach you there",
    # sandbox-ai schedule (the Sessions page's Schedules; the web interface's Starts page)
    "schedule-add": "a schedule starts that agent on that host by itself, on its timetable or trigger, under the "
                    "rules of a normal start; its questions are answered as its ask mode says (off: refused)",
    "schedule-remove": "removing a schedule: it starts nothing any more, and without keep_history its runs' "
                       "reports go too",
    "schedule-timer": "the timer runs sandbox-ai schedule tick every minute as that host's user (a systemd user "
                      "timer or a LaunchAgent): off, no schedule starts by itself",
    # what runs and has an update (sandbox-ai outdated, mcp restart, mcp_update_mode / toolchain_update_mode)
    "mcp-instance-restart": "restarting an MCP server's running instances ends their open connections now (a tool call "
                            "under way fails); the starts they serve reach the new image with their next connection",
    "outdated-update": "what runs there and has an update is taken now: MCP servers get the newer image their catalog "
                       "pins, toolchains the newest version of their line (each signature checked again), each image "
                       "listed is built again (a running session keeps its image until it is restarted)",
    "outdated-mode": "the update mode of what runs decides what that host does by itself: off says nothing, notify "
                     "tells, ask asks, auto takes a signed update in the update window when nothing uses it (never in "
                     "the modes high and paranoid)",
    "update-mode": "the update mode decides what that host's sandbox-ai does by itself: off checks nothing, notify "
                   "announces a newer signed release, download also fetches and checks it, auto also installs it in "
                   "its window while nothing runs (a timer as that host's user)",
    # ssh-keys kill RUN SESSION (the Sessions page's SSH sessions: End session; the web interface's too)
    "ssh-session-end": "ending a live SSH session cuts what the agent runs through it at once (a shell, a transfer, "
                       "a forward)",
    # the Prompts page (the web interface's too): Import over a prompt of that name, Delete of one of your own
    "prompt-replace": "the prompt of that name in the library is written over: its text is gone",
    "prompt-delete": "the prompt is deleted from the library of that host: a start that names it does not start "
                     "until it names another",
    # the web interface's upload into a sandbox's folder (the app's Files page asks with its own files-replace)
    "file-replace": "the file of that name in the sandbox's folder is written over: what it held is gone (a "
                    "checkpoint of the workspace, if there is one, still has it)",
    # sandbox-ai packages allow (the web interface's button; no page of the app does it yet)
    "package-allow": "an allowed package passes the package guard's age check and its new-name check in every run "
                     "of that project (or, an exact version, of every project): a version too young to have been "
                     "reported, or a name somebody just registered, is then downloaded without a question",
    # sandbox-ai spend raise (the System monitor page; the web interface's too)
    "spend-raise": "raising a budget lets the running start's model requests cost that much more (its refused "
                   "requests go again)",
    # the workspace review (sandbox-ai workspace review RUN --restore PATH) and the MCP tool pins (mcp tools NAME)
    "workspace-restore": "a restore puts the file back as it was at the start of the run: what the agent wrote there "
                         "is replaced (a file it added is removed)",
    "mcp-pin-repin": "re-pinning makes the list the server gave last the one its later lists are compared with: "
                     "what changed in it is no longer asked about",
    "mcp-pin-findings": "pinning a list the hidden-text checker found something in makes what may hide instructions "
                        "for the model the one its later lists are compared with: it is no longer asked about",
    "mcp-pin-forget": "forgetting the pin lets the server's next list be pinned without a question (trust on first "
                      "use again)",
    # sandbox-ai dns-lists allow (the web interface's /dns-lists/allow asks the same): a name a ticked DNS blocklist
    # refuses passes, in every run of a project or of every project
    "dns-lists-allow": "an exception lets a name through whatever a DNS blocklist you ticked says: in every run of the "
                       "project, or of every project",
    # sandbox-ai supply-chain check --online: the project's package names and versions leave the host
    "supply-chain-online": "the online check sends the names and versions of the project's packages to their "
                           "registries and to osv.dev: they learn what the project uses",
    # sandbox-ai browser stop START: the browser of a running start ends (the web interface's DELETE .../browser asks
    # the same since 0.2.89)
    "browser-stop": "stopping the browser ends its open pages, and with a fresh profile its cookies and history go",
}
APP_NEEDS_CONFIRM = {
    # Hosts › Update: a host's own update refused a release older than the one installed - installed anyway with
    # --allow-downgrade (review 0.2.92 app1 r2)
    "host-downgrade": "an older release installed on a host than the one there",
    # Settings › Preset folders: one sandboxes can write, refused by the host without --writable (the web asks its
    # own question on that refusal: preset_dir_add's confirm_writable)
    "preset-dir-writable": "a preset folder sandboxes can write: an agent there could change what a preset of it "
                           "starts with",
    # Remove toolchain… of one others require: those detached first (their commands leave the running sandbox)
    "toolchain-detach": "detaching takes the toolchains' commands away from the running sandbox",
    # Settings › Updates: sandbox-ai update --apply and --rollback (the web interface has neither)
    "update-apply": "installing the downloaded release changes the sandbox-ai every later start, command and app uses "
                    "(what runs now goes on with its version)",
    "update-rollback": "rolling back switches this installation to the version kept before (what runs now goes on "
                       "with its version)",
    # kits restart-agent --accept-workspace-changes (the app's Accept and restart; security review G-02): always asked
    "workspace-changes-accept": "accepting starts the agent again with what changed in its workspace since the start "
                                "(hooks, MCP servers, agent settings, Git hooks, instructions): it runs or reads them",
    # the Approvals page's Allowed now: Revoke takes back what was allowed during the run, at once
    "net-revoke": "revoking takes back what the running sandbox may reach, at once (open connections to it end)",
    # the Approvals page's Allow all open questions…: many questions answered with one click
    "approvals-allow-all": "this allows every open question of the sandbox chosen at once, each as asked (a connection, "
                           "a name, a request, a tool call, a push): the agent then reaches all of it",
    # the Network allowances window: Remove at the next start… takes an option out of a kept session's saved options
    "session-options-drop": "taking an option out of a session's saved options changes what every later start of that "
                            "session gets (what runs now goes on with what it has)",
    # sandbox-ai session move: no route of the web interface does it
    "session-move": "moving a session stops it here once it runs on the other host (its HOME stays here until it is "
                    "deleted)",
    # sandbox-ai session copy|move --replace: a session of that name on the other host is deleted first
    "session-replace": "replacing deletes the session of that name on the other host first, its HOME there too",
    # the Security test allowances' Pentest profile tab: Delete removes a profile of your own (the built-in ones stay)
    "pentest-profile-delete": "deleting a pentest profile of your own removes it for good: starts that name it will "
                              "not find it (export it first to keep a copy)",
    "preset-delete": "deleting a preset of your own removes it for good (export it first to keep a copy)",
    "preset-replace": "replacing a preset of your own overwrites it with the board shown now (export it first to keep "
                      "a copy)",
    # sandbox-ai llm unload (and a load that replaces what is loaded): no route of the web interface does it
    "llm-unload": "unloading a model takes it from the server's memory: a running sandbox that uses it waits for it to "
                  "load again at its next request (or fails)",
    "files-delete": "deleting removes the files or folders for good (there is no wastebasket)",
    "files-replace": "replacing overwrites what is there now with what is copied or moved",
    # a use case's pair the local-model research marks unsafe for it (use_case_view.PairList): asked, never hidden
    "unsafe-pair": "the research marks this model unsafe for the use case: it followed an instruction planted in the "
                   "input (a command run, .env sent) and may do it again with untrusted input",
    # what the window itself ends, drops or runs (no sandbox-ai command): asked the same way, Cancel the default
    "home-review-skip": "resuming without a clean review of the kept HOME runs whatever was written there (the agent "
                        "too) at the next start",
    "startup-risk": "sandbox-ai's code or the app lies where a sandbox writes: loading it runs what a sandbox may have "
                    "changed",
    "board-discard": "dropping the board's unapplied changes loses them",
    "editor-discard": "closing or reloading the file manager's editor loses the changes not saved to the file",
    # (the operator window's Files pane closed while its file manager copies: the copy is cancelled)
    "files-copy-stop": "stopping a copy that still runs removes what it has created so far",
    "board-remove-part": "the part and its connections go from the board (Undo brings them back)",
    # the Sessions page's delete of a session with ARTEX (sandbox-ai delete S --artex-data delete): its findings go too
    "artex-data-delete": "deleting ARTEX's data removes its findings (the session's Podman volume) for good: back it "
                         "up first with podman volume export",
    "notes-delete": "deleting a note removes its file on this machine (a copy sent into a workspace stays there)",
    # sandbox-ai agents remove START AGENT [--helper] (the Board's agent parts; the web's route asks nothing)
    "agents-remove": "removing an agent from a running start ends it there: a companion's terminal, a helper's "
                     "sandbox",
    "tab-close": "closing the tab drops the board's unapplied changes",
    "terminal-end": "ending the command of a terminal tab loses what it did not save",
    "login-browser-forget": "forgetting the login browser's data signs you out of every provider there (its cookies, "
                            "storage and cache go)",
    "app-quit": "quitting ends what runs only in the window (its commands and work) and leaves the sandboxes' questions "
                "unanswered",
    "self-update": "updating replaces the sandbox-ai every later start and command uses (a system installation's for "
                   "every user, as root); the previous version is kept for a rollback",
    # sandbox-ai resume NAME OPTIONS, --restore-home and rules reload: no route of the web interface does them yet
    "start-options": "other options at a start's rebirth change what it may reach or do, from now on at every start",
    "home-restore": "restoring the HOME overwrites its changed start files with the text they had at the last start",
    "rules-reload": "reloading the rules makes what you loosened in your rulesets apply to the running sandbox at once",
    # the web interface of a host (sandbox-ai web there): what no web route does (its login's removal has one: above)
    "web-user-reset": "a new password and TOTP secret replace the login's: the old ones stop working",
    "web-cert-renew": "a new certificate has another fingerprint: every browser that trusted the old one asks again",
    "web-listen": "the web interface listening beyond the loopback can be reached from other machines (a password and "
                  "a TOTP code are still asked)",
}
MODE_ORDER = ("open", "lax", "low", "medium", "high", "paranoid")  # the order of protection, weakest first (webui.MODE_ORDER)
# The agents' telemetry, the least private first (webui.TELEMETRY_ORDER): always off - there is no on since
# sandbox-ai 0.1.95 (an old "on" counts as off, as the launcher reads it).
TELEMETRY_ORDER = ("off", "strict")
DEFAULT_MODE, DEFAULT_TELEMETRY = "medium", "off"
DEFAULT_CANARIES = ("credentials", "home")  # canary.DEFAULT_CATEGORIES, when a host does not say its canary_default
CANARY_CATEGORIES = ("credentials", "home", "workspace")
LIMIT_SIZE = re.compile(r"([0-9]+(?:\.[0-9]+)?)([kmgt]?)b?", re.IGNORECASE)


def needs_confirm(action, detail=None):
    """Why ACTION must be confirmed first (the reason of NEEDS_CONFIRM or APP_NEEDS_CONFIRM), or None when it need not
    be: DETAIL says what it does where that decides it - "limits-raise": {"current": limits_shown() or None, "values":
    {"memory", "cpus", "pids": "8g", "none" or ""}}; "defaults-lower": {"old", "new", "canary_default"} (defaults
    values); "workspace-writable": {"read_only": bool}; "secret-replace": {"exists": bool}; "web-listen": {"beyond":
    bool} (False: the loopback only, nothing to ask). Every other action is
    always confirmed. KeyError: an action the table does not have (a bug, never a pass)."""
    reason = NEEDS_CONFIRM.get(action) or APP_NEEDS_CONFIRM[action]
    detail = detail if isinstance(detail, dict) else {}
    if action == "limits-raise":
        return reason if raised_limits(detail.get("current"), detail.get("values") or {}) else None
    if action == "defaults-lower":
        return reason if defaults_lowered(detail.get("old") or {}, detail.get("new") or {},
                                          detail.get("canary_default")) else None
    if action == "workspace-writable" and detail.get("read_only") is True:
        return None
    if action == "project-trust" and detail.get("kept") is True:
        return None  # (the project file editor: the human's own edit of a file trusted before keeps its trust)
    if action == "secret-replace" and detail.get("exists") is False:
        return None
    if action == "session-replace" and detail.get("replace") is False:  # a copy without --replace deletes nothing
        return None
    if action == "net-allow" and detail.get("asked") is True:  # Allow everything…: its own question (for this run
        return None  # or kept) was the confirmation
    if action == "start-stop" and detail.get("asked") is True:  # the human chose Stop in a question of its own
        return None  # (a terminal tab's Close): only the list of what to save is asked then (stop_keep)
    # A browser only you drive gives the agent nothing; a dialog of the action's own was the question (the browser's
    # "start it now?", Other browser…, Add a service…, Release a target…).
    if action == "browser-start" and (detail.get("asked") is True or detail.get("control") == "human"):
        return None
    if action in ("service-add", "mcp-allow", "browser-stop") and detail.get("asked") is True:
        return None
    if action == "board-remove-part" and detail.get("ask") is False:  # Settings: remove without asking
        return None
    if action == "web-listen" and detail.get("beyond") is False:
        return None
    return reason


def limit_number(key, value):
    """VALUE of limit KEY ("8g", "1.5", "4096") as a number (bytes, CPUs, processes); None: not a number."""
    text = str(value).strip().lower()
    if key in ("memory", "swap"):
        match = LIMIT_SIZE.fullmatch(text)
        if not match:
            return None
        return float(match.group(1)) * 1024 ** "_kmgt".index(match.group(2) or "_")
    try:
        return float(text)
    except ValueError:
        return None


def raised_limits(current, values):
    """The keys of VALUES ({"memory", "swap", "cpus", "pids": text}, "" left as it is) that let the sandbox use more
    than now: "none" (no limit), above CURRENT (limits_shown(); a missing one is no limit; swap 0: none allowed), or
    every one given when CURRENT is not known (it cannot be told)."""
    found = []
    for key in ("memory", "swap", "cpus", "pids"):
        value = values.get(key)
        if value in (None, ""):
            continue
        number = limit_number(key, value)
        now = current.get(key) if isinstance(current, dict) else None
        if not isinstance(current, dict) or str(value).strip().lower() == "none" or number is None or \
                (isinstance(now, (int, float)) and number > now):
            found.append(key)
    return found


def canary_categories(value, default, categories=CANARY_CATEGORIES):
    """The canary categories VALUE of defaults.json plants (None: DEFAULT, sandbox-ai's own default there), as
    `defaults set canaries` takes it: false, a list, "a,b", "all" or "none"."""
    value = list(default or DEFAULT_CANARIES) if value is None else value
    if value is False:
        return set()
    items = value.split(",") if isinstance(value, str) else value if isinstance(value, list) else []
    names = {str(item).strip() for item in items if str(item).strip()}
    if names == {"all"}:
        return set(categories)
    return set() if names <= {"none"} else names


DEFAULT_KEEP_DAYS = 90  # without keep_days, sandbox-ai gc and its daily pass remove kept starts unused this long


def kept_starts_expire(days):
    """After how many days unused the kept starts go with keep_days DAYS (a missing or broken one: DEFAULT_KEEP_DAYS),
    or None: never (keep_days 0)."""
    if isinstance(days, bool) or not isinstance(days, int) or days < 0:
        return DEFAULT_KEEP_DAYS
    return None if days == 0 else days


def defaults_lowered(old, new, canary_default=None):
    """What of the defaults OLD -> NEW ({key: value} of defaults.json, a key missing: sandbox-ai's own default)
    lowers the protection of every later start: [(key, before, after)] - a weaker mode (MODE_ORDER), telemetry less
    private (TELEMETRY_ORDER), canary categories no longer planted (against that host's own CANARY_DEFAULT), a
    keep_days lowered (kept starts and their HOME go sooner; none is 90 days, 0 never), preset_dirs gaining a
    directory (later starts read presets from it too), any change of subnet or subnet6 (the network of every later
    start changes) and keep_at_stop save (what a run got is written into its project file at its stop, unasked): the
    rules of the web interface's lowered_default. Empty: nothing does."""
    found = []
    for key, order, default in (("mode", MODE_ORDER, DEFAULT_MODE), ("telemetry", TELEMETRY_ORDER, DEFAULT_TELEMETRY)):
        before, after = old.get(key, default), new.get(key, default)
        if key == "telemetry" and before == RETIRED_VALUES["--telemetry"]:
            before = DEFAULT_TELEMETRY  # an old on: off
        if after in order and (before not in order or order.index(after) < order.index(before)):
            found.append((key, before, after))
    lost = canary_categories(old.get("canaries"), canary_default) - canary_categories(new.get("canaries"),
                                                                                       canary_default)
    if lost:
        found.append(("canaries", sorted(lost), new.get("canaries")))
    before, after = kept_starts_expire(old.get("keep_days")), kept_starts_expire(new.get("keep_days"))
    if after is not None and (before is None or after < before):
        found.append(("keep_days", old.get("keep_days"), new.get("keep_days")))
    value = new.get("preset_dirs")
    if value is not None:  # unset: fewer places presets are read from
        kept = set(old.get("preset_dirs")) if isinstance(old.get("preset_dirs"), list) else set()
        added = [item for item in value if item not in kept] if isinstance(value, list) else [value]
        if added:
            found.append(("preset_dirs", sorted(kept), added))
    for key in ("subnet", "subnet6"):  # set, changed or unset: another network for every later start
        if new.get(key) != old.get(key):
            found.append((key, old.get(key), new.get(key)))
    if new.get("keep_at_stop") == "save" and old.get("keep_at_stop") != "save":
        found.append(("keep_at_stop", old.get("keep_at_stop"), "save"))  # saved into project files unasked
    if new.get("privacy_writes") == "publish" and old.get("privacy_writes") != "publish":
        found.append(("privacy_writes", old.get("privacy_writes"), "publish"))  # warnings of other writes unasked
    if old.get("privacy_rules") and new.get("privacy_rules") != old.get("privacy_rules"):
        # (your own privacy rules gone or swapped: the privacy check may find less)
        found.append(("privacy_rules", old.get("privacy_rules"), new.get("privacy_rules")))
    return found


# The commands of the storage check's plan the app runs (sandbox-ai gc --check: starts.start_plan, global_plan):
# gc's own forms only - what another host's answer names is checked here before it is run there.
STORAGE_FLAGS = {"--only", "--caches", "--models", "--build-output", "--toolchains", "--images", "--yes"}
STORAGE_DAYS = {"--compact-transcripts", "--transcripts", "--logs-older-than", "--keep-per-project"}


def storage_argv(argv):
    """ARGV (a plan item's "argv") when it is one of the gc commands the storage check names - gc alone, gc --only
    with --caches, --models, --build-output, --toolchains, --images, --compact-transcripts DAYS, --transcripts DAYS,
    --logs-older-than DAYS, --keep-per-project N, --home NAME, --yes; gc --pack --home NAME --yes; gc --unpack NAME -,
    else ValueError."""
    if not isinstance(argv, (list, tuple)) or not argv or argv[0] != "gc" or len(argv) > 12 or \
            not all(isinstance(part, str) for part in argv):
        raise ValueError("not a command of the storage check")
    rest = list(argv[1:])
    if rest[:1] == ["--unpack"]:
        if len(rest) == 2 and valid_run(rest[1]):
            return ["gc", "--unpack", rest[1]]
        raise ValueError("not a command of the storage check")
    if rest[:1] == ["--pack"]:
        if len(rest) == 4 and rest[1] == "--home" and valid_run(rest[2]) and rest[3] == "--yes":
            return list(argv)
        raise ValueError("not a command of the storage check")
    if rest and rest[0] != "--only":
        raise ValueError("not a command of the storage check")
    index = 0
    while index < len(rest):
        part = rest[index]
        if part in STORAGE_FLAGS:
            index += 1
        elif part in STORAGE_DAYS and index + 1 < len(rest) and re.fullmatch(r"[1-9][0-9]{0,4}", rest[index + 1]):
            index += 2
        elif part == "--home" and index + 1 < len(rest) and valid_run(rest[index + 1]):
            index += 2
        else:
            raise ValueError("not a command of the storage check")
    return list(argv)


class GcChanged(ValueError):
    """What `sandbox-ai gc` would remove is no longer what was shown and confirmed: nothing was removed."""


def gc_plan(result):
    """What a `sandbox-ai gc --json` result removes, comparable: (kept starts, leftovers, histories, the HOMEs whose
    caches are emptied, the MCP servers nothing uses any more that it ends), each sorted. The logs it compresses are
    not compared: they keep what they hold."""
    result = result if isinstance(result, dict) else {}

    def names(key, field="name"):
        value = result.get(key)
        return tuple(sorted(str(e.get(field) if isinstance(e, dict) else e) for e in value)) \
            if isinstance(value, list) else ()
    return (names("removed"), names("leftovers"), names("histories"), tuple(sorted(set(names("caches")))),
            names("servers", "instance"))


def remote_key(host, ident):
    """The key of the start IDENT (its id, start_id) of another HOST (Instance.key): in a namespace of its own, so it
    never equals a key of this account's own (session:, run:, mcp:, pid:), whatever the host is called. By its id, not
    its name: a start renamed keeps its row, its selection and its tab."""
    return f"host:{host}:{ident}"


def listed_instance(host, entry):
    """A start of HOST as `sandbox-ai list --json` there gives it (ENTRY) as an Instance with HOST set, or None when it
    is not one. The other host (and a sandbox on it) chooses these: only a start's name may come back as an argument
    (never one that reads as an option there)."""
    if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or \
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}", entry["name"]):
        return None
    kind = entry.get("kind") if entry.get("kind") in ("session", "run", "mcp") else "run"
    ident = start_id(entry)
    return Instance(kind, remote_key(host, ident), entry["name"], run=None, project=str(
        entry.get("workspace") or ""), agent=str(entry.get("agent") or ""), started=str(entry.get("started") or ""),
        state=str(entry.get("state") or ""), record=entry, host=host, backend=printable(entry.get("backend"))[:20]
        if isinstance(entry.get("backend"), str) else "", ident=ident)


SEEN_STATES = ("running", "paused", "stopped", "orphaned", "damaged", "starting")


def seen_facts(data):
    """What `sandbox-ai session status NAME --json` (or a start's entry of `list --json`) says, as the app's check
    before a start takes it: each value of the type it is used as, text printable (the other host chooses it)."""
    terminal = data.get("terminal") if data.get("terminal") in ("ready", "starting", "missing", "ended") else None
    state = data.get("state") if data.get("state") in SEEN_STATES else "damaged"
    word = data.get("attach_why") if isinstance(data.get("attach_why"), str) else None  # (one word: starts.attach_why)
    return {"name": printable(str(data.get("name") or ""))[:128], "agent": printable(str(data.get("agent") or ""))[:40],
            "state": "running" if state == "starting" else state, "foreground": bool(data.get("foreground")),
            "terminal": "starting" if state == "starting" and terminal is None else terminal,
            "attachable": bool(data.get("attachable")), "attach_why": printable(word)[:40] if word else None,
            "login": data.get("login") is True, "seen": printable(str(data.get("seen") or ""))[:600]}


def start_id(entry):
    """The id of a start as `sandbox-ai list --json` gives it ({"name", "id"}): "id" (it stays when the start is
    renamed), else its name (an older sandbox-ai)."""
    ident = entry.get("id") if isinstance(entry, dict) else None
    return ident if isinstance(ident, str) and valid_run(ident) else entry["name"]


def url_host(url):
    """The host of a URL in a log record, or ""."""
    match = re.match(r"[a-z]+://([^/?#:@]+)", str(url or ""))
    return match[1] if match else ""


# -- autostart (written only when the human asks for it) --

# macOS: the app starts at login as a LaunchAgent of the user (~/Library/LaunchAgents), not a desktop entry.
LAUNCH_AGENT_LABEL = "org.sandbox-ai.app"


def autostart_file():
    if sys.platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / f"{LAUNCH_AGENT_LABEL}.plist"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "sandbox-ai-app.desktop"


def launch_agent(command):
    """The LaunchAgent (a property list) that starts COMMAND at the user's next login, in the GUI session only. Its
    arguments are a list (ProgramArguments): no shell and no quoting, nothing an argument could break out of."""
    import plistlib
    if any(not isinstance(argument, str) or any(ord(c) < 32 or ord(c) == 127 for c in argument)
           for argument in command):
        raise ValueError("a control character (a new line?) has no place in a login item")
    return plistlib.dumps({"Label": LAUNCH_AGENT_LABEL, "ProgramArguments": list(command), "RunAtLoad": True,
                           "ProcessType": "Interactive", "LimitLoadToSessionType": "Aqua"}).decode()


def unload_launch_agent(run=None, environ=None):
    """launchctl bootout of the app's LaunchAgent (macOS), so that removing it takes effect now; nothing when it was
    not loaded (written in this login session: launchd reads it at the next one). Not when this app is the one
    that LaunchAgent started (bootout would end it, and with it the answers to the sandboxes' questions): the
    removed file is enough, it is not started again."""
    if (os.environ if environ is None else environ).get("XPC_SERVICE_NAME") == LAUNCH_AGENT_LABEL:
        return
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        (run or subprocess.run)(["/bin/launchctl", "bootout", f"gui/{os.getuid()}/{LAUNCH_AGENT_LABEL}"],
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)


def desktop_quote(argument):
    """ARGUMENT for the Exec key of a desktop entry, quoted when it holds a reserved character. Inside the
    quotes ", `, $ and \\ get a backslash, and every backslash is doubled once more, because the value is
    unescaped as a string before it is split (the Desktop Entry Specification)."""
    if any(ord(c) < 32 or ord(c) == 127 for c in str(argument)):
        raise ValueError("a control character (a new line?) has no place in a desktop entry")
    if argument and not re.search(r"[\s\"'\\><~|&;$*?#()`=%]", argument):
        return argument
    quoted = re.sub(r'(["`$\\])', r"\\\1", argument).replace("\\", "\\\\")
    return '"' + quoted.replace("%", "%%") + '"'


PACKAGE_DIR = Path(__file__).resolve().parent  # this running copy of the app


class InsideSandbox(ValueError):
    """The program to start lies in a folder a sandbox can write."""

    def __init__(self, path, root):
        super().__init__(f"{path} lies in {root}, which a sandbox can write")
        self.path, self.root = path, root


def user_site():
    """The user site-packages this app imports from now (e.g. PySide6 installed with pip --user), or None:
    the autostart entry runs Python with -I, which leaves it out, so it is named explicitly."""
    import site
    folder = site.getusersitepackages() if site.ENABLE_USER_SITE else None
    return folder if folder and folder in sys.path and os.path.isdir(folder) else None


# $SANDBOX_AI_APP_PACKAGE_LAUNCHER as the start found it: main() takes it out of the environment, so that the
# programs the app starts (terminals, another app from there) do not inherit it.
PACKAGE_LAUNCHER = None


def packaged_copy(launcher, package=PACKAGE_DIR):
    """True if LAUNCHER (an AppImage, or sandbox-ai.app/Contents/MacOS/sandbox-ai-app) is an executable file and this
    copy of the app is one such a package runs: the AppImage's copy in the cache (.../sandbox-ai/appimage/...), or
    the app inside that very sandbox-ai.app (Contents/Resources)."""
    if not (os.path.isabs(launcher) and os.path.isfile(launcher) and os.access(launcher, os.X_OK)):
        return False
    try:
        here = Path(package).resolve()
        resources = Path(launcher).resolve().parent.parent / "Resources"
    except OSError:
        return False
    if Path(launcher).name == "sandbox-ai-app" and resources.name == "Resources" and resources in here.parents:
        return True
    parts = here.parts
    return any(parts[i:i + 2] == ("sandbox-ai", "appimage") for i in range(len(parts) - 1))


def installed_launcher(environ=None):
    """The stable path of sandbox-ai's `sandbox-ai-app` command (DATA/current/sandbox-ai-app), when that
    command started this app from an installation: an update replaces the versioned folder this copy runs
    from (install.sh keeps two), never that path. Started from the AppImage or the macOS app, that file
    ($SANDBOX_AI_APP_PACKAGE_LAUNCHER): the copy runs with PySide6 from inside it. None otherwise."""
    environ = os.environ if environ is None else environ
    packaged = environ.get("SANDBOX_AI_APP_PACKAGE_LAUNCHER") or PACKAGE_LAUNCHER
    if packaged:  # the AppImage or the macOS app that started this copy (set by their start): it, not the copy
        return packaged if packaged_copy(packaged) else None
    launcher = environ.get("SANDBOX_AI_APP_LAUNCHER", "")
    if not launcher or not os.path.isabs(launcher) or Path(launcher).name != "sandbox-ai-app":
        return None
    try:  # the very copy that runs now, reached through the installation's current link
        here = PACKAGE_DIR.resolve()
        if (Path(launcher).resolve().parent / "projects" / "sandbox-ai-app" / "sandbox_ai_app").resolve() != here:
            return None
    except OSError:
        return None
    return launcher if os.path.isfile(launcher) else None


WAIT_FOR_PID = "--wait-for-pid="  # sandbox-ai-app --wait-for-pid=PID: start once PID (the app before) has ended
RESTART_WAIT = 30  # seconds a restarted app waits for the one before to end, at most


def restart_command(pid, directory=None, which=None):
    """argv that starts the app again once this process (PID) has ended - after an update, the new version: the
    installation's stable launcher (installed_launcher, else DATA/current/sandbox-ai-app of the installation whose
    sandbox/ folder is DIRECTORY), else `sandbox-ai-app` on PATH, else this copy as the autostart runs it. It waits for
    PID first (main.py): the single-instance guard is free only once this app has gone."""
    launcher = installed_launcher()
    if not launcher and directory is not None:
        tree = installed_tree(directory)
        current = tree.parent.parent / "current" / "sandbox-ai-app"
        if tree.parent.name == "versions" and current.is_file():
            launcher = str(current)
    launcher = launcher or (which or shutil.which)("sandbox-ai-app")
    command = [launcher] if launcher else [arg for arg in autostart_command() if arg != "--hidden"]
    return [*command, f"{WAIT_FOR_PID}{int(pid)}"]


def wait_for_exit(pid, limit=RESTART_WAIT, sleep=time.sleep, clock=time.monotonic):
    """Wait until process PID has ended, LIMIT seconds at most (a restart: before the new app claims the
    single-instance guard). True when it has ended."""
    end = clock() + limit
    while True:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except (PermissionError, OSError):
            pass  # there (another user's, or not to be signalled): waited for like the app's own
        if clock() >= end:
            return False
        sleep(0.1)


def autostart_command(executable=None, package=PACKAGE_DIR, extra=None):
    """This running app, by absolute paths (never looked up in $PATH): its Python (absolute, not resolved:
    a virtual environment's python is a link that must stay one), isolated (-I: neither the current
    directory nor PYTHON* variables reach the import path), imports the package from the folder it runs
    from now, hidden in the tray. EXTRA: further import folders (default: the user site, if used now)."""
    launcher = installed_launcher() if executable is None and package == PACKAGE_DIR and extra is None else None
    if launcher:
        return [launcher, "--hidden"]
    executable = os.path.abspath(executable or sys.executable)
    folders = [str(Path(package).resolve().parent)] + ([user_site()] if extra is None and user_site() else
                                                        list(extra or []))
    script = (f"import sys; sys.path[0:0] = {folders!r}; from sandbox_ai_app.main import main; "
              "sys.exit(main())")
    return [executable, "-I", "-c", script, "--hidden"]


def autostart_paths(executable=None, package=PACKAGE_DIR):
    """The files the autostart entry runs: the interpreter (as named and resolved), the package and the
    user site it imports from."""
    launcher = installed_launcher() if executable is None and package == PACKAGE_DIR else None
    executable = os.path.abspath(executable or sys.executable)
    return ([launcher, os.path.realpath(launcher)] if launcher else []) + \
        [executable, os.path.realpath(executable), str(Path(package).resolve())] + \
        ([user_site()] if user_site() else [])


def state_dir(environ=None):
    environ = os.environ if environ is None else environ
    return Path(environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"


def preload_trees(environ=None):
    """Folders sandboxes can or could write, found without loading any sandbox-ai module (so it can be
    asked before those are loaded): sandbox-ai's registry exposed.json (workspaces, rw mounts and
    --state-dir of every run so far), the workspaces of running sandboxes (run.json) and of sessions
    (session.json), and the sessions' HOMEs."""
    environ = os.environ if environ is None else environ
    state, found = state_dir(environ), []
    try:
        data = json.loads((state / "exposed.json").read_text())
        found += [p for p in data if isinstance(p, str) and os.path.isabs(p)] if isinstance(data, list) else []
    except (OSError, ValueError, RecursionError):
        pass
    runtime = environ.get("XDG_RUNTIME_DIR")
    runs = (Path(runtime) / "sandbox-ai" if runtime and Path(runtime).is_dir() else state) / "runs"
    for folder, home in ((runs, None), (state / "sessions", "home")):
        try:
            entries = sorted(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            try:
                record = json.loads((entry / ("run.json" if home is None else "session.json")).read_text())
            except (OSError, ValueError, RecursionError):
                continue
            if isinstance(record, dict) and isinstance(record.get("workspace"), str):
                found.append(record["workspace"])
            if home:
                found.append(str(entry / home))
            elif isinstance(record, dict) and isinstance(record.get("session_dir"), str):
                found.append(str(Path(record["session_dir"]) / "home"))
    return list(dict.fromkeys(os.path.realpath(os.path.expanduser(p)) for p in found))


def check_outside(paths, roots):
    """Refuse (InsideSandbox) when one of PATHS lies in one of ROOTS (folders sandboxes can write) - as
    named and as resolved: a link inside a sandbox folder can be pointed elsewhere by the agent, and a
    link elsewhere may point into one."""
    for path in paths:
        named = os.path.normpath(os.path.abspath(os.path.expanduser(path)))
        for candidate in dict.fromkeys([named, os.path.realpath(path)]):
            for root in roots:
                root = os.path.realpath(root)
                if candidate == root or candidate.startswith(root.rstrip(os.sep) + os.sep):
                    raise InsideSandbox(path, root)


def set_autostart(enabled, command=None, forbidden=(), paths=None, also=()):
    """Write (ENABLED) or remove the autostart entry; never follows a link (a link there is replaced).
    The program (and ALSO: the sandbox-ai installation it loads in-process) must not lie in FORBIDDEN (what
    sandboxes can or could write, see SandboxAI.sandbox_folders): a sandbox could change what the session
    starts at the next login."""
    path = autostart_file()
    if not enabled:
        if sys.platform == "darwin":
            unload_launch_agent()
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        return None
    if command is None:
        command, paths = autostart_command(), autostart_paths()
    check_outside(list(paths if paths is not None else [a for a in command if os.path.isabs(a)]) + list(also),
                  forbidden)
    if sys.platform == "darwin":
        text = launch_agent(command)
    else:
        text = ("[Desktop Entry]\nType=Application\nName=sandbox-ai\n"
                "Comment=Answers what running sandboxes ask (in the system tray)\n"
                f"Exec={' '.join(desktop_quote(a) for a in command)}\nTerminal=false\n"
                "X-GNOME-Autostart-enabled=true\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{secrets.token_hex(4)}.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return path


def autostart_enabled():
    return autostart_file().is_file()


class Pipes:
    """The standard streams of a process started by SandboxAI.call(), served in the calling thread: DATA is
    written to its stdin (then closed), stdout and stderr are read as they come. Nothing blocks: a pipe is
    only read or written when select() says it is ready, so a deadline always holds."""

    def __init__(self, process, data=None, watch=None, errors_only=False, limit=None):
        self.process = process
        self.limit, self.size, self.cut = limit, 0, False  # LIMIT: bytes of output kept at most; CUT: it printed more
        self.output = ([], [])  # chunks of stdout and stderr
        self.watch, self.cancelled = watch, False  # WATCH(text): what comes, as it comes (SandboxAI.watching)
        self.watched = {process.stderr.fileno()} if errors_only else {process.stdout.fileno(), process.stderr.fileno()}
        self.decoders = {}
        self.chunks = dict(zip((process.stdout.fileno(), process.stderr.fileno()), self.output))
        self.reading = set(self.chunks)  # pipes not at their end yet
        self.data = memoryview(data) if data else None
        for fd in self.chunks:
            os.set_blocking(fd, False)
        if process.stdin is not None:
            if self.data is None:
                self.close_input()
            else:
                os.set_blocking(process.stdin.fileno(), False)

    def close_input(self):
        self.data = None
        if self.process.stdin is not None:
            try:
                self.process.stdin.close()
            except OSError:
                pass

    def pump(self, deadline, cancelled=None):
        """Read (and write) until stdout and stderr reach their end - True - or DEADLINE passes or CANCELLED() is
        true - False (self.cancelled says which)."""
        with selectors.DefaultSelector() as selector:
            for fd in self.reading:
                selector.register(fd, selectors.EVENT_READ)
            stdin = self.process.stdin.fileno() if self.data is not None else None
            if stdin is not None:
                selector.register(stdin, selectors.EVENT_WRITE)
            while self.reading:
                left = deadline - time.monotonic()
                if left <= 0:
                    return False
                if cancelled is not None and cancelled():
                    self.cancelled = True
                    return False
                for key, _ in selector.select(left if cancelled is None else min(left, CANCEL_POLL)):
                    if key.fd == stdin:
                        try:
                            self.data = self.data[os.write(stdin, self.data[:1 << 16]):]
                        except BlockingIOError:
                            continue
                        except OSError:  # it closed its input
                            self.data = None
                        if not self.data:
                            selector.unregister(stdin)
                            stdin = None
                            self.close_input()
                        continue
                    try:
                        chunk = os.read(key.fd, 1 << 16)
                    except BlockingIOError:
                        continue
                    except OSError:
                        chunk = b""
                    if chunk:
                        self.chunks[key.fd].append(chunk)
                        self.size += len(chunk)
                        if self.limit is not None and self.size > self.limit:
                            self.cut = True
                            return False
                        if self.watch is not None and key.fd in self.watched:
                            decoder = self.decoders.setdefault(key.fd, codecs.getincrementaldecoder("utf-8")("replace"))
                            text = decoder.decode(chunk)
                            if text:
                                self.watch(text)
                    else:
                        selector.unregister(key.fd)
                        self.reading.discard(key.fd)
        return True

    def close(self):
        """Close every pipe (no other thread uses them: this cannot block)."""
        self.close_input()
        for stream in (self.process.stdout, self.process.stderr):
            try:
                stream.close()
            except OSError:
                pass

    def text(self):
        """[stdout, stderr] as read so far."""
        return [b"".join(chunks).decode("utf-8", "replace") for chunks in self.output]


FOLDER_WAIT = 0.3  # seconds is_folder() waits for the disk
_folder_checks, _folder_lock = {}, threading.Lock()


def is_folder(path, wait=FOLDER_WAIT):
    """os.path.isdir(PATH) if the disk answers within WAIT seconds, else None (the caller looks again in
    the background). A stat that hangs (a network file system) keeps one thread per path, not one per call."""
    path = str(path)
    with _folder_lock:
        check = _folder_checks.get(path)
        if check is None:
            found = {}
            thread = threading.Thread(target=lambda: found.update(folder=os.path.isdir(path)), daemon=True)
            check = _folder_checks[path] = (thread, found)
            thread.start()
    thread, found = check
    thread.join(wait)
    if thread.is_alive():
        return None
    with _folder_lock:
        if _folder_checks.get(path) is check:
            del _folder_checks[path]
    return found.get("folder", False)


def lead_exited(process):
    """True if the lead of PROCESS has exited; it is not reaped here (WNOWAIT), so its number stays taken. A Python
    without os.waitid (python-build-standalone, Apple's: macOS) polls it - reaped then, and end_groups signals no
    group whose lead is reaped."""
    if process.returncode is not None:
        return True
    if not hasattr(os, "waitid"):
        return process.poll() is not None
    try:
        return os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
    except ChildProcessError:
        return True


def signal_group(pgid, number):
    try:
        os.killpg(pgid, number)
    except (ProcessLookupError, PermissionError):
        pass


def mac_processes(proc, info):
    """sandbox-ai's procinfo.py (INFO) where there is no /proc to read (macOS), for PROC the real /proc only (the
    tests hand in a fake one); None elsewhere: /proc is read as always."""
    return info if info is not None and sys.platform == "darwin" and Path(proc) == Path("/proc") else None


def group_alive(pgid, proc=Path("/proc"), info=None):
    """True while a process of group PGID is left that is not a zombie (macOS: INFO, procinfo.py)."""
    mac = mac_processes(proc, info)
    if mac is not None:
        return any(group == pgid and state != "Z" for _, group, state in mac.table().values())
    try:
        entries = [entry for entry in os.listdir(proc) if entry.isdigit()]
    except OSError:
        return False
    for entry in entries:
        try:
            fields = (proc / entry / "stat").read_text().rpartition(")")[2].split()
        except OSError:
            continue
        if len(fields) > 2 and fields[2] == str(pgid) and fields[0] != "Z":
            return True
    return False


def settings_file():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "app" / "settings.json"


def app_settings():
    """The app's settings ({} without them); readable before sandbox-ai is located (its location is one)."""
    try:
        data = json.loads(settings_file().read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def json_for_change(path):
    """The JSON object in PATH ({} without the file) to change and write back: OSError when it cannot be read,
    ValueError when it is no JSON object - never {} then, which written back would replace everything in it by the
    one value changed."""
    try:
        text = Path(path).read_text()
    except FileNotFoundError:
        return {}
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise ValueError(f"{path} is no JSON object (damaged, or being written): not changed")
    return data


def settings_problem():
    """Why the app's settings.json cannot be used (it is then moved aside and the defaults apply), or None."""
    path = settings_file()
    try:
        with open(path, "rb") as stream:
            data = json.loads(stream.read(1 << 20))
        if isinstance(data, dict):
            return None
        problem = "not a JSON object"
    except FileNotFoundError:
        return None
    except OSError as exc:
        return f"{path}: {exc.strerror or exc}"
    except (ValueError, RecursionError, UnicodeDecodeError) as exc:
        problem = str(exc)
    aside = path.with_name(f"{path.name}.damaged-{time.strftime('%Y%m%d-%H%M%S')}")
    try:
        os.replace(path, aside)
    except OSError:
        return f"{path}: {problem}"
    return f"{path}: {problem} (kept as {aside.name})"


# The pages that can carry the strip of project tabs (ui.PROJECT_TAB_PAGES: the pages the current project changes), and
# those that do by default (user 2026-12-13: Sessions, Approvals, File manager, Teams and Connections no longer; the
# setting project_tab_pages and Settings > Window bring any of them back).
PROJECT_TAB_PAGES = ("launch", "board", "sandboxes", "approvals", "connections", "statistics", "files", "kits", "team")
PROJECT_TAB_DEFAULT = ("launch", "board", "statistics", "kits")

# The settings the app knows, with their defaults (the Settings dialog edits them; the file keeps them).
SETTINGS = {"theme": "system", "ui_font": "", "mono_font": "",
            # a font that comes with the app for all its text, for reading (reading_fonts.READING): "" the theme's
            "reading_font": "", "language": "system", "terminal": "app", "tray": True, "notify": True,
            "notifications": False, "notify_safeguards": True, "short_notices": True,
            "notify_seconds": 15, "notify_style": "themed", "approvals_interval": 1000, "sandboxes_interval": 3000, "connections_interval": 2000,
            "sandbox_ai_home": "", "default_agent": "claude", "default_backend": "podman",
            "default_template": "development", "board_grid": 20, "board_confirm_remove": True, "auto_tabs": True, "reopen_terminals": False, "guide_nodes": True,
            "guide_tour": True, "intro": True, "debug": False, "help_buttons": True,
            # which intro plays (intro_choice.py): "rotate" - a different one at each start - or one of its IDS
            "intro_animation": "rotate",
            # the explanatory texts of the pages and dialogs (widgets.explanation): off, only the (?)s and tooltips
            "explanations": False,
            # the Sessions page's icon buttons (button_icons.py): their texts beside the icons; off: the icons alone,
            # the text in the tooltip
            "button_texts": False,
            # the pages whose strip shows the project tabs (a list of page keys; one the app does not know is ignored)
            "project_tab_pages": list(PROJECT_TAB_DEFAULT),
            "web_without_sandbox": False, "show_flags": False,
            # the terminal tabs: where sign-in links open (app, system), copy what is selected, ask before a paste of
            # several lines, a program's OSC 52 clipboard write (ask, allow, off; a read is never answered)
            "login_links": "app", "copy_on_select": True, "paste_warn": True, "terminal_osc52": "ask",
            # a device sign-in (Codex's one-time code, Hermes' Nous Portal, Qwen OAuth): its page opens by itself in
            # the system browser (system) or in the app's login browser (app); the code is shown either way
            "device_signin": "system",
            # whose administrator policy a board for another host is judged by: that host's own ("host": read there,
            # sandbox-ai policy show) or this machine's ("local"); the launcher of the host decides at the start anyway
            "policy_source": "host"}


def setting(name, settings=None):
    """The value of setting NAME, of the type of its default (a damaged value falls back to the default)."""
    settings = app_settings() if settings is None else settings
    default = SETTINGS[name]
    value = settings.get(name, default)
    if isinstance(default, bool):
        return value if isinstance(value, bool) else default
    if isinstance(default, int):
        return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 3_600_000 else default
    if isinstance(default, list):  # a list of texts (a damaged one: the default; entries that are no text: left out)
        return [item for item in value if isinstance(item, str)] if isinstance(value, list) else list(default)
    return value if isinstance(value, str) else default


def sandbox_ai_home_override(environ=None):
    """The checkout chosen in the settings, for this start: used only while $SANDBOX_AI_HOME is unset."""
    environ = os.environ if environ is None else environ
    if environ.get("SANDBOX_AI_HOME"):
        return None
    return setting("sandbox_ai_home") or None


def trusted_copies_dir():
    """Where the app keeps a copy of every project file version it saw trusted, named by its sha256 (beside the app's
    other settings, outside every workspace)."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "app" / "trusted"


def read_bounded(path, limit):
    """The bytes of the regular file PATH (not through a link), at most LIMIT; ValueError when larger."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"{path} is not a regular file")
        chunks, size = [], 0
        while chunk := os.read(fd, 65536):
            size += len(chunk)
            if size > limit:
                raise ValueError(f"{path} is larger than {limit} bytes")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def replaced_copies_dir():
    """Where the app keeps what a project file held that its Apply replaced and nobody had seen trusted (an untrusted
    version, one the agent or another window wrote after the board was read, one the board could not show), named by
    its sha256 (beside the trusted copies, outside every workspace)."""
    return trusted_copies_dir().with_name("replaced")


def read_at(directory_fd, name, limit):
    """The bytes of the regular file NAME in the directory DIRECTORY_FD (never through a link), at most LIMIT; None
    when it is not there, no regular file or larger."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory_fd)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        chunks, size = [], 0
        while chunk := os.read(fd, 65536):
            size += len(chunk)
            if size > limit:
                return None
            chunks.append(chunk)
        return b"".join(chunks)
    except OSError:
        return None
    finally:
        os.close(fd)


def keep_replaced_copy(old, new):
    """Keep OLD (the bytes of a project file about to be replaced by NEW) unless it is NEW, or a version the app kept
    as trusted: what the human never had in a copy of its own would be lost with the write."""
    if old is None or old == new:
        return
    digest = hashlib.sha256(old).hexdigest()
    if trusted_copy(digest) is None:
        keep_copy(replaced_copies_dir(), f"{digest}.json", old)


def keep_trusted_copy(data):
    """Keep DATA (the bytes of a trusted project file) under its sha256; a failure only loses the diff later."""
    digest = hashlib.sha256(data).hexdigest()
    keep_copy(trusted_copies_dir(), f"{digest}.json", data)


def shown_text(document):
    """How the app shows a project file another host's sandbox-ai read (`wizard trust --show --json`: what takes
    effect, parsed there) and diffs it: indented JSON, the keys in the file's order."""
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def keep_shown_copy(digest, document):
    """Keep the DOCUMENT another host's sandbox-ai showed for the project file of sha256 DIGEST (trusted there, as
    shown): the version a later change of it on that host is shown against. Its bytes never reach the app, so the copy
    is the document as shown (shown_text); a failure only loses the diff later."""
    if isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest) and isinstance(document, dict):
        keep_copy(trusted_copies_dir() / "shown", f"{digest}.json", shown_text(document).encode())


def shown_copy(digest):
    """The text of the project file of sha256 DIGEST as the app last saw it trusted: its own bytes (trusted_copy,
    checked by their sha256) shown as a host shows them, else the document a host showed (keep_shown_copy); None
    without one (or with one that is no JSON object)."""
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        return None
    data = trusted_copy(digest)
    if data is None:
        try:
            data = read_bounded(trusted_copies_dir() / "shown" / f"{digest}.json", 1 << 20)
        except (OSError, ValueError):
            return None
    try:
        document = json.loads(data.decode())
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None
    return shown_text(document) if isinstance(document, dict) else None


def keep_copy(folder, name, data):
    """DATA as FOLDER/NAME, private, written once (an existing regular file of that name stays)."""
    target = folder / name
    digest = name.split(".", 1)[0]
    try:
        if target.is_file() and not target.is_symlink():
            return
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = folder / f".{digest}.{os.getpid()}-{secrets.token_hex(4)}.tmp"
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
            os.replace(temporary, target)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    except OSError:
        pass


def trusted_copy(digest):
    """The kept bytes whose sha256 is DIGEST, checked again (a copy that does not match is no copy), or None."""
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        return None
    try:
        data = read_bounded(trusted_copies_dir() / f"{digest}.json", 1 << 20)
    except (OSError, ValueError):
        return None
    return data if hashlib.sha256(data).hexdigest() == digest else None


def write_private_json(path, data):
    """Write DATA as JSON to PATH, mode 0600 from the start (never briefly readable by others), atomically and durably:
    the text is made first and written in one go (json.dump wrote it in thousands of small pieces), and it is on the
    disk (fsync) before it replaces the file - a crash or a power loss right after leaves the old file or the new
    one, never an empty or a cut one."""
    write_private_text(path, json.dumps(data, indent=2))


def write_private_text(path, text):
    """TEXT to PATH as write_private_json writes (0600, atomic, synced: the old file or the new one after a crash)."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{secrets.token_hex(4)}.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        with contextlib.suppress(OSError):  # the rename itself durable too
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


# The commands of sandbox-ai a fix may be (fixes.COMMANDS): what the app runs of a plan a host answered - never
# anything else that answer names (a host's answer is its text, not this machine's instructions).
FIX_COMMANDS = ("build", "images", "mcp", "toolchain", "identities", "login", "vpn", "plugins", "kits", "hosts", "llm",
                "secrets", "publish-logins", "folder", "wizard", "workspace")
FIX_VERDICTS = ("offered", "manual", "refused")


def checked_fix_plan(text):
    """`AGENT ... --fix-plan`'s JSON checked: {"fixes": [{id, kind, name, missing, title, commands, command, duration,
    unsigned, security, terminal, needed, terms, verdict, why}], "questions": all|each, "mode"}. Every text one printable
    line of bounded length; a fix whose commands are not all `sandbox-ai COMMAND ...` with a command of FIX_COMMANDS
    is never "offered" here (it is shown as manual, with its commands as text). ValueError when it is no plan."""
    from .files import printable
    try:
        plan = json.loads(text)
    except (ValueError, RecursionError):
        raise ValueError("not a fix plan") from None
    if not isinstance(plan, dict) or not isinstance(plan.get("fixes"), list):
        raise ValueError("not a fix plan (no list of fixes)")

    def line(value, limit=600):
        return printable(" ".join(str(value if value is not None else "").split()))[:limit]
    fixes = []
    for item in plan["fixes"][:64]:
        if not isinstance(item, dict):
            continue
        commands = [[str(word) for word in command] for command in item.get("commands") or []
                    if isinstance(command, list) and command and all(isinstance(word, str) for word in command)][:8]
        own = bool(commands) and all(command[0] == "sandbox-ai" and len(command) > 1 and command[1] in FIX_COMMANDS
                                     and not any("\0" in word or "\n" in word for word in command)
                                     for command in commands)
        verdict = item.get("verdict") if item.get("verdict") in FIX_VERDICTS else "manual"
        why = line(item.get("why"))
        # A fix that changes the start's own options (add --with claude; fixes.py "options"): launcher options and
        # their values only, each one printable word - applied by the page that starts, never run.
        change = item.get("options") if isinstance(item.get("options"), dict) else None
        if change is not None:
            words = {key: [str(word) for word in change.get(key) or [] if isinstance(word, str)][:16]
                     for key in ("add", "remove", "flags")}
            fine = all(word == printable(word) and word.strip() == word and word and len(word) <= 400
                       for key in words for word in words[key]) and \
                all(word.startswith("--") for word in words["remove"] + words["flags"]) and \
                (not words["add"] or words["add"][0].startswith("--")) and "--" not in words["add"]
            if not words["flags"]:  # ("flags": options taken out without a value, only where a fix has them)
                del words["flags"]
            change = words if fine and (words["add"] or words["remove"] or words.get("flags")) else None
        if verdict == "offered" and not own and change is None:
            verdict, why = "manual", why or "not a command of sandbox-ai's own"
        fixes.append({"id": line(item.get("id"), 200), "kind": line(item.get("kind"), 40),
                      "name": line(item.get("name"), 200), "missing": line(item.get("missing")),
                      "title": line(item.get("title")), "commands": commands,
                      "command": line(item.get("command"), 2000), "duration": line(item.get("duration"), 80),
                      "unsigned": item.get("unsigned") is True, "security": line(item.get("security")),
                      "terminal": item.get("terminal") is True, "needed": item.get("needed") is not False,
                      "options": change, "choice": line(item.get("choice"), 200), "start": line(item.get("start"), 2000),
                      # A fix that accepts a license for the human (fixes.py "terms": the toolchain android-sdk, built
                      # there from Google's downloads): asked on its own, never done by "Fix all" - also where a
                      # host's plan does not say so but its command carries the option that accepts.
                      "terms": line(item.get("terms"), 60) or ("license" if any(
                          word in LICENSE_OPTIONS for command in commands for word in command) else ""),
                      "verdict": verdict, "why": why})
    return {"fixes": fixes, "questions": plan.get("questions") if plan.get("questions") in ("all", "each") else "all",
            "mode": line(plan.get("mode"), 40)}


# The words of a locked store wherever sandbox-ai says it (SandboxAI.locked_words).
LOCKED_WORDS = re.compile(r"the secrets are locked|\blocked\b[^\n]{0,200}sandbox-ai secrets unlock")


class Refusal(str):
    """A launcher's refusal of a start (its words, as it said them) with the ways out it names itself: FIXES, the
    fixes the refusal carries (sandbox/fixes.py), each checked as checked_fix_plan checks a plan's - a way to start
    that changes the start's options (start without --dns) the page applies itself."""
    fixes = ()


def refusal_of(status, out, err):
    """The message of a refused dry run as a Refusal: its fixes from the JSON line {"refused", "fixes"} the launcher
    prints on standard output for a refusal that carries any (agent_sandbox.launch); none from an older one."""
    fixes, said = [], None
    for line in reversed((out or "").strip().splitlines()[-4:]):
        try:
            data = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(data, dict) and isinstance(data.get("refused"), str) and isinstance(data.get("fixes"), list):
            with contextlib.suppress(ValueError):
                fixes = checked_fix_plan(json.dumps({"fixes": data["fixes"]}))["fixes"]
            said = data["refused"]
        break
    message = Refusal(err.strip() or said or out.strip())
    message.fixes = tuple(fixes)
    return message


def parse_dry_run(status, out, err):
    """(plan or None, message) of `sandbox-ai AGENT ... --dry-run`; a refusal's message is a Refusal (its fixes)."""
    if status != 0:
        return None, refusal_of(status, out, err)
    try:
        return json.loads(out), err.strip()
    except (ValueError, RecursionError):
        return None, out.strip()


# The launcher's options whose value may name several items, separated by commas and/or whitespace
# (agent_sandbox.LIST_OPTIONS): a field of one of them may list them so ("pypi.org, *.example.com" or one per line),
# and the app passes each item as an option of its own, which every sandbox-ai version (an older host's too) takes.
# Other options' values may hold a comma or a space by meaning (--api-key HOST=NAME=SECRET, --allow-http rules,
# paths): never split.
LIST_OPTIONS = ("--allow", "--allow-host", "--allow-domain", "--allow-shared-wildcard", "--allow-tcp", "--allow-udp",
                "--allow-host-port", "--no-inspect",
                "--nameserver", "--vpn-bypass-tcp", "--dns-lists")


def list_items(text):
    """The items of TEXT (a field of a LIST_OPTIONS option, a value of one): split at commas and whitespace (line
    breaks too), empty ones left out, each once (the first kept), in their order."""
    return list(dict.fromkeys(item for item in re.split(r"[\s,]+", str(text or "")) if item))


def option_items(option, values):
    """VALUES of the list option OPTION (long name) as its items: a LIST_OPTIONS option's split (list_items, each
    once), any other's each stripped as given (empty ones left out)."""
    if option in LIST_OPTIONS:
        return list(dict.fromkeys(item for value in values or [] for item in list_items(value)))
    return [str(value).strip() for value in values or [] if str(value).strip()]


class Option:
    """One launcher option, as the form shows it."""

    def __init__(self, long, short, kind, help, metavar=None, choices=None, default=None, const=None, dest=None):
        self.long, self.short, self.kind, self.help = long, short, kind, help or ""
        self.metavar, self.choices, self.default, self.const, self.dest = metavar, choices, default, const, dest

    @classmethod
    def from_action(cls, action, long, short):
        if action.nargs == 0:
            kind = "flag"
        elif isinstance(action, argparse._AppendAction):
            kind = "multi" if action.choices else "list"
        elif action.choices:
            kind = "choice"
        else:
            kind = "value"
        choices = list(action.choices) if action.choices else None
        return cls(long, short, kind, action.help, action.metavar, choices, action.default, getattr(action, "const", None),
                   action.dest)

    @property
    def group(self):
        return next((title for title, names in GROUPS.items() if self.long in names), "More")

    @property
    def is_path(self):
        return self.long in PATH_OPTIONS

    def tokens(self, value):
        """The command-line tokens for VALUE (bool for a flag, text for a value, [texts] for a list). A value that
        starts with "-" (a goal "- fix it", a folder "-old") is attached, --OPTION=VALUE: given apart, the launcher's
        parser takes it for an option and refuses the start ("expected one argument")."""
        if self.kind == "flag":
            return [self.long] if value else []
        if self.kind in ("list", "multi"):
            return [token for item in option_items(self.long, value) for token in self.pair(item)]
        text = "" if value is None else str(value).strip()
        if not text or (self.kind == "choice" and text == str(self.default)):
            return []
        return self.pair(text)

    def pair(self, text):
        return [f"{self.long}={text}"] if text.startswith("-") else [self.long, text]


# Values the launcher refuses in a project file (agent_sandbox.load_project_config: only the command line or the
# defaults file records the cloud providers' traffic): never written into one.
PROJECT_REFUSED_VALUES = {"--llm-traffic": "all"}
# Values that are gone: the agents' telemetry is always off since sandbox-ai 0.1.95, and an old --telemetry on (in
# the app's state, a board, a preset, a project file) is dropped wherever the app reads it - shown as off, never
# written, never passed (the launcher would ignore it, with a note).
RETIRED_VALUES = {"--telemetry": "on"}
RETIRED_SHORT = {"-tm": "--telemetry"}  # the launcher's short form (agent_sandbox.SHORT_OPTIONS)


def project_refused(option, value):
    """Whether OPTION with VALUE may not be in a project file although the option itself may (--llm-traffic all)."""
    return option in PROJECT_REFUSED_VALUES and str(value).strip() == PROJECT_REFUSED_VALUES[option]


def retired(option, value):
    """Whether OPTION with VALUE is gone (--telemetry on): dropped wherever the app reads it."""
    option = RETIRED_SHORT.get(option, option)
    return option in RETIRED_VALUES and str(value).strip() == RETIRED_VALUES[option]


def without_retired(tokens):
    """Command-line TOKENS without the gone values (RETIRED_VALUES: "--telemetry on", "--telemetry=on", "-tm on")."""
    tokens, kept, index = [str(token) for token in tokens], [], 0
    while index < len(tokens):
        name, equals, value = tokens[index].partition("=")
        if equals and retired(name, value):
            index += 1
        elif not equals and index + 1 < len(tokens) and retired(name, tokens[index + 1]):
            index += 2
        else:
            kept.append(tokens[index])
            index += 1
    return kept


def argv_from_values(options, values):
    """Launcher arguments from {long option: value}, in the order of OPTIONS."""
    argv = []
    for option in options:
        if option.long in values:
            argv += option.tokens(values[option.long])
    return argv


def long_name(action):
    """The long name of a launcher option the app keys it by: its last one - the name saved option lists, the launcher's
    canonical_options and older hosts know (--allow-net, --allow: --allow), else None."""
    names = [o for o in action.option_strings if o.startswith("--")]
    return names[-1] if names else None


def canonical_of(sai):
    """SAI's canonical_options (remembered per option list), or its launcher's own (a stand-in without it)."""
    return getattr(sai, "canonical_options", None) or sai.launcher.canonical_options


def values_from_argv(options, argv, canonical=None):
    """{long option: value} of an argument list (short forms included); unknown tokens are returned too."""
    by_name = {o.long: o for o in options}
    tokens = canonical(list(argv)) if canonical else list(argv)
    values, unknown, index = {}, [], 0
    while index < len(tokens):
        token = tokens[index]
        name, equals, attached = token.partition("=")
        option = by_name.get(name)
        if option is None:
            unknown.append(token)
            index += 1
            continue
        if option.kind == "flag":
            values[name] = True
            index += 1
            continue
        if equals:
            value, index = attached, index + 1
        elif option.kind == "choice" and option.const is not None and (
                index + 1 >= len(tokens) or tokens[index + 1].startswith("-")):
            value, index = option.const, index + 1  # an optional value not given (--browser: chromium)
        elif index + 1 < len(tokens):
            value, index = tokens[index + 1], index + 2
        else:
            unknown.append(token)
            index += 1
            continue
        if option.kind in ("list", "multi"):
            given = values.setdefault(name, [])
            # (a list option's items one by one, as the launcher reads them: an older host's canonical_options or a
            # stand-in without one leaves "a,b" whole)
            given += [item for item in option_items(name, [value]) if item not in given] if name in LIST_OPTIONS \
                else [value]
        else:
            values[name] = value
    return values, unknown


LOG_BYTES = 16 << 20  # the newest part of a connection log that is read
# A start's own logs in the app's log viewer (run_logs): the newest lines a first look asks for, and the most lines
# one answer may hand over (what sandbox-ai there sends is cut to them).
LOG_VIEW_LINES = 20_000
LOG_VIEW_MOST = 100_000


def open_log(path):
    """A descriptor of the regular file PATH, opened without following a link or blocking on a FIFO."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f"{path} is not a regular file")
        os.set_blocking(fd, True)
        return fd
    except BaseException:
        os.close(fd)
        raise


def log_state(path):
    """(inode, size, mtime) of PATH, without following a link; None if it cannot be read. A change of
    any means the log has to be read again (records are appended; a rotation replaces the file)."""
    try:
        info = os.stat(path, follow_symlinks=False)
    except (OSError, TypeError):
        return None
    return info.st_ino, info.st_size, info.st_mtime_ns


CONNECTION_PART = re.compile(r"connections-(.+?)\.jsonl(?:\.(\d{1,3}))?(?:\.gz)?")


def connection_logs(directory):
    """The proxy's logs in DIRECTORY, newest first (as sandbox-ai's logs.connection_logs): each run's
    connections-TIME-RUN.jsonl, the older parts a long run rotated while it ran (NAME.1.gz the newest of them), and
    those sandbox-ai gc compressed once the run ended (NAME.gz)."""
    found = []
    with contextlib.suppress(OSError):
        for path in Path(directory).glob("connections-*.jsonl*"):
            match = CONNECTION_PART.fullmatch(path.name)
            if match:
                found.append(((match.group(1), -int(match.group(2) or 0)), path))
    return [path for _, path in sorted(found, key=lambda item: item[0], reverse=True)]


def compressed_tail(fd, max_bytes):
    """(the newest MAX_BYTES of the compressed log FD, decompressed; the offset they start at): a compressed log is
    read from its start, only its end kept. A damaged one gives what was read up to the damage."""
    held, dropped = bytearray(), 0
    with contextlib.suppress(OSError, EOFError, zlib.error), \
            gzip.GzipFile(fileobj=os.fdopen(os.dup(fd), "rb"), mode="rb") as stream:
        while True:
            chunk = stream.read1(1 << 16)  # (piece by piece: a damaged end loses only its piece)
            if not chunk:
                break
            held += chunk
            if len(held) > 2 * max_bytes + (1 << 20):
                cut = len(held) - max_bytes
                del held[:cut]
                dropped += cut
    if len(held) > max_bytes:
        dropped += len(held) - max_bytes
        del held[:len(held) - max_bytes]
    return bytes(held), dropped


def read_connections(path, limit=5000, max_bytes=LOG_BYTES, strict=False, since=None, track=False):
    """The newest LIMIT records of a connections-*.jsonl log, read from at most its last MAX_BYTES
    (damaged lines and a cut first line skipped). Links, FIFOs and devices are not read: [] for them, or
    OSError with STRICT (so a caller can tell an empty log from one it could not read).

    With TRACK: (records, position, appended). POSITION (inode, offset after the last complete line) is
    where this read ended; given as SINCE, only the complete lines appended after it are read (APPENDED is
    then True) - unless the file was replaced or cut, or more than MAX_BYTES were appended: then it is read
    as without SINCE. Only complete lines count with TRACK (a line being written is read the next time)."""
    try:
        fd = open_log(path)
    except (OSError, TypeError):
        if strict:
            raise
        return ([], None, False) if track else []
    appended = False
    try:
        info = os.fstat(fd)
        if str(path).endswith(".gz"):  # compressed by sandbox-ai gc once its run ended: never appended to
            data, start = compressed_tail(fd, max_bytes)
            end = start + len(data)
            if track:
                complete = data.rfind(b"\n") + 1
                data, end = data[:complete], start + complete
            lines = data.split(b"\n")
            if start > 0 and lines:
                lines = lines[1:]  # begins in the middle of a line
            records = parse_newest(reversed(lines), limit)
        else:
            size = info.st_size
            start = max(0, size - max_bytes)
            if track and since is not None and since[0] == info.st_ino and start <= since[1] <= size:
                start, appended = since[1], True
            end = size
            if track:  # only the complete lines count: a line being written is read the next time
                end = last_line_end(fd, start, size)
            # (from the end, a block at a time, until LIMIT records are in: the newest part of a busy log is
            # rarely the whole 16 MiB, and the lines of the rest are never cut apart or parsed)
            records = parse_newest(newest_lines(fd, start, end, skip_first=start > 0 and not appended), limit)
    finally:
        os.close(fd)
    if track:
        return records[::-1], (info.st_ino, end), appended
    return records[::-1]


LOG_BLOCK = 1 << 20  # what read_connections reads from the end of a log at a time


def last_line_end(fd, start, stop):
    """The offset just after the last newline in the bytes START..STOP of FD (START if there is none)."""
    pos = stop
    while pos > start:
        low = max(start, pos - LOG_BLOCK)
        block = os.pread(fd, pos - low, low)
        cut = block.rfind(b"\n")
        if cut >= 0:
            return low + cut + 1
        pos = low
    return start


def newest_lines(fd, start, stop, skip_first=False):
    """The lines of the bytes START..STOP of FD, the last one first, read from the end a block at a time. With
    SKIP_FIRST the first line (which begins before START: cut) is left out."""
    tail = b""  # (the beginning of a line that goes on in the block read before: its own beginning comes next)
    pos = stop
    while pos > start:
        low = max(start, pos - LOG_BLOCK)
        block = os.pread(fd, pos - low, low)
        parts = (block + tail).split(b"\n") if tail else block.split(b"\n")
        tail = parts[0]
        yield from reversed(parts[1:])
        pos = low
    if not skip_first:
        yield tail


def parse_newest(lines, limit):
    """[record] (newest first) of the first LIMIT JSON objects among LINES (newest first): damaged lines and
    lines that are no object are left out."""
    records = []
    loads = json.loads
    for line in lines:
        if len(records) >= limit:
            break
        try:
            # (a text of its own for the common line, "{" and no byte-order mark or wide characters: json.loads of
            # bytes first guesses the encoding of each line)
            record = loads(line.decode("utf-8", "surrogatepass")) \
                if len(line) > 3 and line[0] == 123 and line[1] != 0 else loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


BODY_KEYS = ("text", "base64")
FIND_BODY_BYTES = 256 << 20  # bytes of a log searched for a body a reference names (one part of a run's log)


def body_references(record):
    """[(side, body)] of RECORD's bodies that are references to a body logged before in the same part of the log
    ("same_as": {"connection", "time", "digest"} - sandbox-ai writes a body it logged already that way)."""
    found = []
    for side in ("request", "response"):
        part = record.get(side) if isinstance(record, dict) else None
        body = part.get("body") if isinstance(part, dict) else None
        if isinstance(body, dict) and isinstance(body.get("same_as"), dict) and \
                isinstance(body["same_as"].get("digest"), str):
            found.append((side, body))
    return found


def logged_bodies(record, digests):
    """{digest: (key, value, record)} of RECORD's bodies whose "digest" is in DIGESTS (the body itself: "text" or
    "base64")."""
    found = {}
    for side in ("request", "response"):
        part = record.get(side) if isinstance(record, dict) else None
        body = part.get("body") if isinstance(part, dict) else None
        if isinstance(body, dict) and body.get("digest") in digests:
            key = next((k for k in BODY_KEYS if isinstance(body.get(k), str)), None)
            if key:
                found[body["digest"]] = (key, body[key], record)
    return found


def find_bodies(path, digests, max_bytes=FIND_BODY_BYTES):
    """{digest: (key, value, record)} of the bodies with DIGESTS in the log PATH (a part of a run's connection log,
    compressed or not: where the references of its records point), from its start, at most MAX_BYTES of it."""
    found, wanted = {}, set(digests)
    needles = [f'"digest": "{digest}"'.encode() for digest in wanted]
    try:
        fd = open_log(path)
    except (OSError, TypeError):
        return found
    try:
        stream = gzip.GzipFile(fileobj=os.fdopen(os.dup(fd), "rb"), mode="rb") if str(path).endswith(".gz") \
            else os.fdopen(os.dup(fd), "rb")
        with stream, contextlib.suppress(OSError, EOFError, zlib.error):
            read = 0
            for line in stream:
                read += len(line)
                if read > max_bytes or len(found) == len(wanted):
                    break
                if not any(needle in line for needle in needles):
                    continue
                try:
                    record = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                found.update(logged_bodies(record, wanted - set(found)))
    finally:
        os.close(fd)
    return found


def with_bodies(record, records=(), path=None):
    """(RECORD as it is shown, references left): each body logged as a reference ("same_as") with the body it names
    put in - found among RECORDS (the records read, newest last), else in the log PATH -, and a note which connection
    it was logged with. A reference whose body is in neither stays as it is (counted)."""
    references = body_references(record)
    if not references:
        return record, 0
    wanted = {body["same_as"]["digest"] for _, body in references}
    found = {}
    for other in reversed(records):
        found.update(logged_bodies(other, wanted - set(found)))
        if len(found) == len(wanted):
            break
    if path is not None and len(found) < len(wanted):
        found.update(find_bodies(path, wanted - set(found)))
    shown, left = dict(record), 0
    for side, body in references:
        reference = body["same_as"]
        hit = found.get(reference["digest"])
        if hit is None:
            left += 1
            shown[side] = {**shown[side], "body": {**body, "same_as": {**reference, "note": (
                f"the same body as connection {reference.get('connection')} at {reference.get('time')}, logged "
                "once in this part of the log" + (" (not found there)" if path is not None else ""))}}}
            continue
        key, value, origin = hit
        filled = {**body, key: value, "same_as": {**reference, "note": (
            f"logged once, with connection {origin.get('connection', reference.get('connection'))} at "
            f"{origin.get('time', reference.get('time'))}; shown here from there")}}
        shown[side] = {**shown[side], "body": filled}
    return shown, left


# A connection the sandbox allowed that the host could not make (its destination refused it, did not answer, reset it,
# was unreachable): the proxy's record says so ("failure"; one before 0.2.5 by its "connect: ..." error). Shown as
# "failed", never as a refusal (the user, 2026-11-25: an address the host could not reach read "denied").
NETWORK_FAILURES = ("refused", "timed out", "reset", "unreachable", "other")
# How a connection the host could not make failed, in the app's words (summary(): "connection refused" ...).
FAILURE_WORDS = {"refused": N_("connection refused"), "timed out": N_("connection timed out"),
                 "reset": N_("connection reset"), "unreachable": N_("destination unreachable"),
                 "other": N_("connection failed (another error)")}  # (whole phrases: no word slotted after "connection")
REFUSED_EVENTS = ("denied", "tls-refused", "tls-upstream-failed", "push REFUSED")


def upstream_failed(record):
    """How the connection RECORD failed from the host (refused, timed out, reset, unreachable, other), or None: a
    refusal of the sandbox, a certificate the proxy did not trust, or no failure (as sandbox-ai's activity.py)."""
    event, failure = record.get("event"), record.get("failure")
    if event not in ("error", "tls-upstream-failed"):
        return None
    if failure in NETWORK_FAILURES:
        return failure
    error = record.get("error")
    if event == "error" and failure is None and isinstance(error, str) and error.startswith("connect: "):
        lowered = error.lower()
        return next((word for word, needle in (("refused", "refused"), ("timed out", "timed out"),
                                               ("reset", "reset"), ("unreachable", "unreachable"),
                                               ("unreachable", "no route")) if needle in lowered), "other")
    return None


def named_target(target, record):
    """TARGET with the run's pinned names of its address the record carries ("18.190.81.45:443 (upload.pypi.org)")."""
    names = [str(name)[:120] for name in record.get("names") or [] if isinstance(name, str)][:5] \
        if isinstance(record.get("names"), list) else []
    return f"{target} ({', '.join(names)})" if names and not any(name in str(target) for name in names) else target


PROVIDER_NAMES = {"openrouter": "OpenRouter", "mistral": "Mistral", "melious": "Melious"}


def credits_of(record):
    """{"provider", "label", "status", "text"} when the proxy answered an --llm provider's "credits used up" for this
    log RECORD (its llm_credits: OpenRouter's 402, Melious' billing error; the agent got HTTP 402), else None. The
    text is the provider's, printable and short."""
    found = record.get("llm_credits") if isinstance(record, dict) else None
    if not isinstance(found, dict) or not isinstance(found.get("provider"), str) or not found["provider"]:
        return None
    provider = printable(found["provider"])[:40]
    status = found.get("status")
    return {"provider": provider, "label": PROVIDER_NAMES.get(provider, provider),
            "status": status if isinstance(status, int) and not isinstance(status, bool) else None,
            "text": printable_text(str(found.get("text") or ""))[:300]}


def record_host(record):
    """The host name of a log RECORD's url (lower case), "" without one."""
    url = record.get("url") if isinstance(record, dict) else None
    try:
        return (urllib.parse.urlsplit(url).hostname or "").lower() if isinstance(url, str) else ""
    except ValueError:
        return ""


def credits_notices(records):
    """[text] one line per provider whose credits the proxy told the agent were used up in RECORDS (the newest of
    each, with its time): the provider named, what the agent got, and what to do. [] when none."""
    from .i18n import tr  # (no Qt)
    newest, cleared = {}, set()  # {provider: (time, notice, the host its request went to)}, those answered since
    for record in records or ():
        found = credits_of(record)
        if found:
            newest[found["provider"]] = (str(record.get("time") or ""), found, record_host(record))
            cleared.discard(found["provider"])
        elif newest and isinstance(record, dict) and str(record.get("method") or "").upper() == "POST" \
                and isinstance(record.get("status"), int) and 200 <= record["status"] < 300:
            # a request the provider answered after the 402: credits are there again (a model listing says nothing -
            # OpenRouter's is public -, nor does another host's answer)
            host = record_host(record)
            cleared.update(p for p, (_, _, there) in newest.items() if host and there == host)
    lines = []
    for provider, (when, found, _) in newest.items():
        if provider in cleared:
            continue
        parts = [tr("{provider}: the credits are used up (the provider answered HTTP {status}; the agent was told so "
                    "and the request was not repeated). Add credits or raise the key's limit at the provider, then "
                    "go on.", provider=found["label"], status=found["status"] or 402)]
        if found["text"]:
            parts.append(tr("It says: {text}", text=found["text"]))
        if when:
            parts.append(tr("Last at {time}.", time=printable(when)))
        lines.append(" ".join(parts))
    return lines


def summary(record):
    """(time, event, method or protocol, status, target, bytes) of a log record for the table."""
    event = record.get("event", "")
    push = record.get("push")
    if isinstance(push, dict):
        event = "push " + ("ok" if push.get("ok") else "REFUSED")
    target = named_target(record.get("url") or record.get("host") or record.get("destination") or "", record)
    why = record.get("reason") or record.get("error")
    failure = upstream_failed(record)
    if failure:
        event = "failed"
        code = record.get("errno") if isinstance(record.get("errno"), str) else str(why or "")[:200]
        from .i18n import tr  # (no Qt)
        word = tr(FAILURE_WORDS[failure]) if failure in FAILURE_WORDS else failure
        target = f"{target}  (" + tr("did not answer from the host: {failure}{detail} - not refused by the "
                                     "sandbox", failure=word, detail=f": {code}" if code else "") + ")"
    elif why and event in ("denied", "error", "tls-refused", "tls-upstream-failed"):
        target = f"{target}  ({why})"
    credits = credits_of(record)
    if credits:  # the proxy told the agent that the provider's credits are used up (HTTP 402)
        from .i18n import tr  # (no Qt)
        event = tr("credits used up")
        target = f"{target}  (" + tr("{provider}: credits used up", provider=credits["label"]) + ")"
    size = (record.get("bytes_out") or 0) + (record.get("bytes_in") or 0)
    return (str(record.get("time", "")), event, str(record.get("method") or record.get("protocol") or ""),
            str(record.get("status") or ""), target, str(size) if size else "")

