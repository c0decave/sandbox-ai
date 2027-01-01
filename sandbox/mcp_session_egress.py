#!/usr/bin/env python3
"""An MCP server's way out when it is the session's: what the agent may reach, and a question for the rest.

A catalog MCP server with the network "full" (ffuf, playwright, fetch ...) reaches only what the session of the agent
that uses it may reach - its allow-list, what was released for it or answered while it runs - and anything else is
ASKED, as the agent's own connections are (pentest 0.2.77, M2/M8/M10: a server of the whole internet let an agent that
may reach one host send anything anywhere). The server's namespace holds the egress table of kind "session"
(vpn_runtime.egress_rules: everything refused, what is open is pinned addresses) and a DNS stub (vpn_runtime.DnsStub)
that is its only resolver. This module is the launcher's side of both, in the watch of each connection (mcp_egress.Watch):

  a lookup (Gate.query)    the stub asks for an address of NAME. When the session may reach NAME (Policy: the names
                           it pins, its wildcards, what you answered) this host's resolver answers, public addresses
                           only (a private one is never given: rebinding), each remembered as NAME's and pinned in
                           the table (HTTPS, port 443, and the ports you allowed) before the server sees them. Any
                           other name is NOT looked up - the lookup itself would carry what the server says out
                           through this host's resolver and its answer back, a tunnel without one question, and a
                           name on a CDN's address that is open for another name would be handed that address: the
                           stub says it does not exist and you are asked "MCP server NAME of session X wants
                           example.com:443", as for the agent's own lookups; once you allow it the same lookup works.
  a refusal (Gate.refused) the table says what it refused (the watch reads it). The refused address is a name by the
                           lookups above (another port of a name the server may look up; an address never looked up
                           has no name and is asked as ADDRESS:PORT). The session's own allowance for that address
                           (Policy) opens it; otherwise a question of kind "mcp-egress" is put to you, in the
                           session's approvals queue (a server without a session: its own, mcp-NAME) - the same
                           buttons, `sandbox-ai approvals`, the app. The server's connection failed meanwhile (as
                           the agent's does when nobody answers in time); the answer opens the destination for the
                           running server at once (Gate.poll), also one that came after the time ran out. The
                           questions of a connection that ended are closed (Gate.close): nothing would apply them.
  your answer              once: this connection of the server (its namespace ends with it); run: until the session's
                           run ends (egress-decisions.json in the server's state directory, with the run it is of:
                           another run - the next session of the server's name - does not read it); always: also
                           the project's later starts (approved.json, approvals.py); deny: refused, not asked again
                           for the run.

What the session takes back is taken from its servers (Gate.stale, looked at by the watch every few seconds): a pin
is open for the names it was opened for or for its address, and once none of those is the session's any more - net
revoke, a wildcard taken back, a stricter mode (what it leaves of the start: the supervisor's show, "mode_base"), an
answer for the agent changed - the watch empties the released chain of the table, which ends the connections that pin
carried, and the gate pins again what still holds. What you answered or released for the server itself (its own
questions, mcp allow) is not the session's to take back; a session that cannot be read (paused, its supervisor busy)
takes nothing back.

The human's kill switch (sandbox-ai net cut, cut.json of the session's run) holds here (cut_effect): while it cuts the
internet (remote, api, all) the gate pins nothing, asks nothing and every lookup fails, the watch empties the released
chain of the table (which ends the connections its pins carried) and puts a rule at its head that rejects what is cut
(vpn_runtime.egress_flush_rules; "local" rejects your local network and this host, the public addresses stay, as for the
agent); lifted, the gate pins again what the policy, your answers and your releases (mcp allow) allow. The questions are
limited as the agent's broker is (OPEN_QUESTIONS, RUN_QUESTIONS, over every connection of the run); what a killed guard
left open is closed by the next connection (sweep_questions).

What stays open, said: a CDN's address that serves other names too is open for the name pinned there to a server that
connects to the address itself (addresses are pinned, not names, as for kind allowlist); a name the session may reach
is looked up by this host's resolver, not through the session's own. UDP (HTTP/3, QUIC) is refused and recorded, never
asked: it fails closed.

Standard library only.
"""
import collections
import contextlib
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time

KIND = "mcp-egress"  # the question's kind (approvals.py)
DECISIONS_FILE = "egress-decisions.json"  # the server's state directory: what you answered "for the run" (allow, deny)
DEFAULT_PORT = 443
# As the supervisor's broker (runtime.OPEN_QUESTIONS, RUN_QUESTIONS): at most OPEN_QUESTIONS open at a time and
# RUN_QUESTIONS in all for one run, over every connection of every server of it (a reconnecting server gets no fresh
# budget). Counted apart from the agent's own questions and the browser's.
OPEN_QUESTIONS = 20
RUN_QUESTIONS = 500
PENDING_LIMIT = OPEN_QUESTIONS  # open questions of one connection (never more than the run's)
COUNT_FILE = "mcp-egress-asked.json"  # the run's directory: {"asked": N, "open": [ID], "said": bool}
CUT_FILE = "cut.json"  # net.CUT_FILE: the kill switch of a run, as its supervisor confirmed it
CUT_BLOCKS = ("all", "public", "local")
NAMES_LIMIT = 4096  # addresses a connection's lookups are remembered for, and names (the oldest are forgotten)
ADDRESSES_PER_NAME = 32
NAMES_PER_PIN = 64  # names a pin is remembered as opened for (the newest: Gate.reasons)
ASK_SECONDS = 60
NAME = re.compile(r"(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+")
RESERVED_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa", ".invalid", ".test", ".example", ".onion")
# Of those, the names of a local network: looked up for a session in the security mode open (Pentest Mode), whose agent
# reaches its LAN by any name (Policy.open).
LAN_SUFFIXES = (".local", ".internal", ".lan", ".home.arpa")
SERVFAIL, NXDOMAIN = 2, 3


def clean_name(value, lan=False):
    """The lookup NAME in lower case, or None for what is no public host name (no dot, a reserved suffix, an address).
    LAN: a name of a local network (LAN_SUFFIXES) is one too (a session in the mode open)."""
    name = str(value).lower().rstrip(".")
    if not NAME.fullmatch(name) or name.endswith(RESERVED_SUFFIXES) and not (lan and name.endswith(LAN_SUFFIXES)):
        return None
    with contextlib.suppress(ValueError):
        ipaddress.ip_address(name)
        return None
    return name


def endpoint(address, port):
    return f"[{address}]:{port}" if ":" in str(address) else f"{address}:{port}"


def cut_effect(mode):
    """What the kill switch MODE (sandbox-ai net cut: one of remote, local, api, all, or several joined with "+" as the
    supervisor names the cuts that hold together) means for an MCP server of a session: None (nothing), "public" (the
    internet is cut, your local network is not: remote), "local" (your local network and this host are cut, the
    internet is not: local) or "all" (api - only the agent's model API stays, which no server is -, all, or the two
    together). A server that is given the internet only gets what the agent gets in a mode: a cut of the local network
    leaves it its public addresses, and takes what you opened for it in your own (--allow-private, --allow-tcp)."""
    parts = set(str(mode).split("+")) if isinstance(mode, str) else set()
    parts &= {"remote", "local", "api", "all"}
    if parts & {"api", "all"} or {"remote", "local"} <= parts:
        return "all"
    return "public" if parts == {"remote"} else "local" if parts == {"local"} else None


def cut_reader(directories):
    """READ() -> the effect (cut_effect) of the kill switches of the runs in DIRECTORIES() (their cut.json, which their
    supervisors write as they confirm a cut): the strongest of them. A file that cannot be opened says nothing; one
    whose words cannot be read - a full disk let it be made but not written whole - is the strongest cut (net.cut_record:
    a kill switch never reads as off because its record was cut short)."""
    def read():
        modes = set()
        for directory in directories():
            try:
                data = json.loads((Path(str(directory)) / CUT_FILE).read_bytes()[:65536])
            except (ValueError, RecursionError):
                modes.add("all")
                continue
            except OSError:
                continue
            modes.update(str(data.get("mode") or "").split("+") if isinstance(data, dict) else ["all"])
        return cut_effect("+".join(sorted(modes)))
    return read


class Policy:
    """What the session may reach, read anew at each look (the session's allow-list changes while it runs): READ() ->
    {"names": [NAME], "wildcards": [SUFFIX or *.SUFFIX], "nets": [CIDR], "https": [CIDR], "tcp": [[ADDRESS, PORT]]}.
    PORTS: {name: {ports}} you allowed for the run or always (decisions); a server without session: READ gives {}."""

    def __init__(self, read=None, kept=None, ttl=0.0, clock=time.monotonic):
        self.read, self.kept, self.ttl, self.clock = read or (lambda: {}), kept or (lambda: {}), ttl, clock
        self.seen = None  # (when, state): what the last look found, for TTL seconds
        self.reading = threading.Lock()  # one look at a time: lookups that come together wait for it, not each its own

    def now(self):
        with self.reading:
            if self.seen is not None and self.clock() - self.seen[0] < self.ttl:
                return self.seen[1]
            try:
                found = self.read()
            except Exception:  # noqa: BLE001 - a session that cannot be read allows nothing (more questions, no more
                found = {"unknown": True}  # reach) - and takes nothing back (known)
            found = found if isinstance(found, dict) else {"unknown": True}
            self.seen = (self.clock(), found)
            return found

    def open(self):
        """Whether the session is in the security mode open (started so, switched to it, Pentest Mode: READ's "open",
        session_reader): its agent reaches every name and address, so does the server - every name is looked up
        (Gate.query: its private and link-local answers too), every network opened (Gate.open_session)."""
        return self.now().get("open") is True

    def known(self):
        """Whether the last look found the session's allow-list (READ says "unknown" where its supervisor did not
        answer: paused, busy). What is not known takes nothing back (Gate.stale)."""
        return self.now().get("unknown") is not True

    def ports(self, name):
        """The ports the session may reach NAME on: 443 where it releases the name or a wildcard over it; plus what
        was answered for it."""
        found = set(self.kept().get(name, ()))
        state = self.now()
        names = {str(n).lower() for n in state.get("names") or [] if isinstance(n, str)}
        if name in names or any(self.under(name, suffix) for suffix in state.get("wildcards") or []):
            found.add(DEFAULT_PORT)
        return found

    @staticmethod
    def under(name, wildcard):
        # (the names below it, not the domain itself: as the agent's own, runtime.under_wildcard)
        suffix = str(wildcard).lower().lstrip("*").lstrip(".")
        return bool(suffix) and name.endswith("." + suffix)

    def allows_name(self, name, port):
        return int(port) in self.ports(name)

    def allows_address(self, address, port, https=True):
        """Whether the session's own allow-list holds ADDRESS:PORT (a network of its --allow, HTTPS of an address, a
        released ADDRESS:PORT) - the agent may reach it, so the server may. HTTPS=False: as an address of its own
        only - its "https" addresses are what its released NAMES resolved to, open for those names (the TLS name check
        reads what such a connection says; the agent's own proxy holds them the same way: runtime.named_only)."""
        state = self.now()
        try:
            ip = ipaddress.ip_address(str(address))
            if str(ip) in (state.get("hidden") or ()):  # (this host itself: a pair named, nothing wider)
                return any(ip == ipaddress.ip_address(str(a)) and int(port) == int(p) for a, p in state.get("tcp") or [])
            if any(ip in ipaddress.ip_network(str(net), strict=False) for net in state.get("nets") or []):
                return True
            if https and int(port) == DEFAULT_PORT and any(ip in ipaddress.ip_network(str(net), strict=False)
                                                           for net in state.get("https") or []):
                return True
            return any(ip == ipaddress.ip_address(str(a)) and int(port) == int(p) for a, p in state.get("tcp") or [])
        except (ValueError, TypeError):
            return False


def session_reader(session):
    """READ for a Policy of the session SESSION ({"directory": the run's directory on the host, "session_dir": the
    folder of its /etc/hosts, "run"}): the names pinned in its hosts file (the start's --allow-host names and what was
    released since: net.update_hosts), its wildcards (run.json "allow_wildcards" and wildcards.json) and what the
    supervisor says the run allows (nets, https, tcp: net show, where the supervisor answers - what was allowed while it
    runs and, from 0.2.86, the start's own as the mode leaves them, "start_allow"). A stricter
    security mode narrows what the start opened and leaves the names in the hosts file: the supervisor names what it
    leaves ("mode_base": {"all", "nets", "https", "tcp"}), and a name counts only while one of its addresses there is
    held - by that, or by what was allowed during the run (as the supervisor's own NameRelease.names_for judges a
    pinned name). "unknown": the supervisor did not answer (paused, busy), or a file of the session was not read
    whole (its hosts file rewritten just now: names_lock; a damaged or missing one) - what it allows is not known now."""
    directory = Path(str(session.get("directory") or ""))

    def read():
        found = {"names": [], "wildcards": [], "nets": [], "https": [], "tcp": []}
        pinned = {}  # {name: [addresses]} of the hosts file
        # (no folder known: no file - never "hosts" or "run.json" of the directory this process happens to work in)
        folder, known = session.get("session_dir"), bool(session.get("directory"))
        unread = False  # a file of the session was not read whole: what it allows is not known now (Policy.known)
        if folder:
            lines = []
            try:
                with names_lock(directory if known else None) as steady:
                    lines = (Path(str(folder)) / "hosts").read_text().splitlines()
                unread = not steady
            except (OSError, ValueError):
                unread = True
            for line in lines:
                words = line.split()
                if len(words) >= 2 and not line.lstrip().startswith("#"):
                    with contextlib.suppress(ValueError):
                        if not ipaddress.ip_address(words[0]).is_loopback:
                            for name in filter(None, map(clean_name, words[1:])):
                                pinned.setdefault(name, []).append(words[0])
        found["names"] = sorted(pinned)
        wildcards = []
        if known:
            try:
                record = json.loads((directory / "run.json").read_text())
                wildcards += [w for w in record.get("allow_wildcards") or [] if isinstance(w, str)] \
                    if isinstance(record, dict) else []
                found["open"] = open_record(record)
            except (OSError, ValueError, RecursionError):
                unread = True
            try:
                added = json.loads((directory / "wildcards.json").read_text())
                wildcards += [w for w in added if isinstance(w, str)] if isinstance(added, list) else []
            except FileNotFoundError:
                pass  # (written when the first wildcard is added)
            except (OSError, ValueError, RecursionError):
                unread = True
        found["wildcards"] = sorted(set(wildcards))
        if unread:
            found["unknown"] = True
        shown = session.get("show")
        if callable(shown):
            try:
                state = shown() or {}
                for key in ("nets", "https", "tcp"):
                    found[key] = list(state.get(key) or [])
                # The start's own (--allow-net, --allow-tcp, a released name's addresses), as the mode leaves them now:
                # the agent's rules, which the session's servers follow (user 2026-12-21; a supervisor before 0.2.86
                # names none of them: what was allowed during the run alone, as before).
                started = state.get("start_allow") if isinstance(state.get("start_allow"), dict) else {}
                for key in ("nets", "https", "tcp"):
                    more = started.get(key) if isinstance(started.get(key), list) else []
                    found[key] += [value for value in more if value not in found[key]]
                if started.get("all") is True:  # (everything outbound for the agent: --egress-all-allow)
                    found["nets"] += [net for net in ("0.0.0.0/0", "::/0") if net not in found["nets"]]
                # This host itself (podman machine's Mac, a gateway to the host): only a pair named reaches it, as the
                # agent's firewall holds it - never everything, never a range (0.2.91).
                found["hidden"] = [str(h) for h in started.get("hidden") or [] if isinstance(h, str)]
                found["names"] = sorted(held_names(pinned, state.get("mode_base"), found))
            except Exception:  # noqa: BLE001 - no answer (paused, busy, a damaged one): nothing is known of it now
                found.update(nets=[], https=[], tcp=[], unknown=True)
        return found
    return read


def open_record(record):
    """The run RECORD (its run.json) is in the security mode open: started so or switched to it (its "mode"), or in
    Pentest Mode ("pentest" on) - as approvals.open_run reads it."""
    if not isinstance(record, dict):
        return False
    mode, pentest = record.get("mode"), record.get("pentest")
    return (isinstance(mode, dict) and mode.get("name") == "open") or \
        (isinstance(pentest, dict) and pentest.get("on") is True)


@contextlib.contextmanager
def names_lock(directory):
    """While the hosts file of the run in DIRECTORY is read: its names.lock (net.hosts_lock) held, shared - the file is
    rewritten in place under that lock, and a look in the middle of it reads a part. Gives whether the file stands
    still: False where it is being rewritten now (never waited for) or the lock cannot be had. No DIRECTORY: True."""
    fd, steady = None, directory is None
    if directory is not None:
        with contextlib.suppress(OSError):
            fd = os.open(Path(directory) / "names.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            steady = True
    try:
        yield steady
    finally:
        if fd is not None:
            os.close(fd)


def held_names(pinned, base, state):
    """The names of PINNED ({name: [addresses]}: the session's hosts file) the session holds while a stricter mode
    narrowed its start to BASE (the supervisor's "mode_base": {"all", "nets", "https", "tcp"}; anything else: not
    narrowed, every name): those with an address that BASE or STATE (what was allowed during the run: {"nets",
    "https", "tcp"}) holds for HTTPS."""
    if not isinstance(base, dict) or base.get("all") is True:
        return list(pinned)
    nets = []
    for source in (base, state):
        for key in ("nets", "https"):
            for value in source.get(key) or [] if isinstance(source.get(key), list) else []:
                with contextlib.suppress(ValueError, TypeError):
                    nets.append(ipaddress.ip_network(str(value), strict=False))
        for entry in source.get("tcp") or [] if isinstance(source.get("tcp"), list) else []:
            with contextlib.suppress(ValueError, TypeError):
                address, port = entry
                if int(port) == DEFAULT_PORT:
                    nets.append(ipaddress.ip_network(str(address), strict=False))

    def held(address):
        with contextlib.suppress(ValueError):
            ip = ipaddress.ip_address(address)
            return any(ip.version == net.version and ip in net for net in nets)
        return False
    return [name for name, addresses in pinned.items() if any(held(address) for address in addresses)]


def alive(pid):
    """Whether the process PID exists (it may be another user's)."""
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OverflowError, ValueError, TypeError):
        return True
    return True


def sweep_questions(directory, instance, alive=alive, clock=time.time):
    """The questions of kind KIND of the instance INSTANCE in DIRECTORY/approvals whose guard is gone (killed with
    SIGKILL: nothing closed them) closed with a refusal: nothing could apply an answer any more. The number closed."""
    closed = 0
    folder = Path(directory) / "approvals"
    with contextlib.suppress(OSError):
        for path in sorted(folder.glob("*.json")):
            with contextlib.suppress(OSError, ValueError, RecursionError):
                question = json.loads(path.read_text())
                pid = question.get("pid") if isinstance(question, dict) else None
                if not isinstance(question, dict) or question.get("kind") != KIND or \
                        question.get("instance") != instance or not isinstance(pid, int) or alive(pid) or \
                        path.with_suffix(".done").exists():
                    continue
                done = {"decision": "deny", "scope": "once", "reason": "the server's connection ended without closing "
                                                                      "its questions (its guard was killed)"}
                temporary = folder / f".{path.stem}.done.{os.getpid()}.{secrets.token_hex(4)}"
                fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
                with os.fdopen(fd, "w") as stream:
                    stream.write(json.dumps(done))
                os.replace(temporary, path.with_suffix(".done"))
                closed += 1
    return closed


class Questions:
    """The questions of one server's connections to the human: files {ID}.json (and .state) in DIRECTORY/approvals, the
    answer {ID}.answer read back (approvals.py writes it), {ID}.done written when it was applied - the protocol of the
    supervisor's broker (runtime.ApprovalBroker), for a server that has no supervisor of its own. Limited as the
    broker is (OPEN_QUESTIONS, RUN_QUESTIONS), over all of the run's connections: ask gives None then, LIMITED says
    which limit ("open" or "total")."""

    def __init__(self, directory, details, timeout=ASK_SECONDS, clock=time.time):
        self.root = Path(directory)
        self.directory, self.details, self.timeout, self.clock = self.root / "approvals", details, timeout, clock
        self.token = str(secrets.randbelow(10 ** 9))  # (approvals.ID: digits)
        self.serial = 0
        self.limited = None
        self.joined = False  # ask(): the id given is another connection's open question for the same destination

    def write(self, name, value):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        # (a random part: O_EXCL on a fixed name is a name another process may hold)
        temporary = self.directory / f".{name}.{os.getpid()}.{secrets.token_hex(4)}"
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps(value))
        os.replace(temporary, self.directory / name)

    @contextlib.contextmanager
    def counted(self):
        """The run's count ({"asked", "open", "said"}) held exclusively by every guard of the run; written back."""
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.root / COUNT_FILE, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            try:
                data = json.loads(os.read(fd, 1 << 20) or b"{}")
            except (ValueError, RecursionError):
                data = {}
            data = data if isinstance(data, dict) else {}
            count = {"asked": data["asked"] if isinstance(data.get("asked"), int) else 0,
                     "open": [i for i in data.get("open") or [] if isinstance(i, str)] if isinstance(
                         data.get("open"), list) else [], "said": data.get("said") is True}
            yield count
            os.lseek(fd, 0, os.SEEK_SET)
            os.ftruncate(fd, 0)
            os.write(fd, json.dumps(count).encode())
        finally:
            os.close(fd)

    def ask(self, fields):
        """File a question with FIELDS (name, address, port ...); its ID, or None past a limit (LIMITED)."""
        self.limited, self.joined = None, False
        with self.counted() as count:
            count["open"] = [i for i in count["open"] if not (self.directory / f"{i}.done").exists()]
            twin = self.twin(count["open"], fields)
            if twin is not None:  # (another connection of this server asks the same: one question, one answer)
                self.joined = True
                return twin
            if count["asked"] >= RUN_QUESTIONS:
                self.limited = "total"
                return None
            if len(count["open"]) >= OPEN_QUESTIONS:
                self.limited = "open"
                return None
            self.serial += 1
            ident = f"{int(self.clock())}-{self.token}-{self.serial}"
            count["asked"] += 1
            count["open"].append(ident)
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.clock()))
        self.write(f"{ident}.json", {"id": ident, "kind": KIND, "time": stamp, "timeout": self.timeout,
                                     **self.details, "pid": os.getpid(), **fields})
        self.write(f"{ident}.state", {"state": "open", "time": stamp, "timeout": self.timeout, "tries": 1})
        return ident

    def twin(self, open_ids, fields):
        """The open, unanswered question among OPEN_IDS (the run's) that asks what FIELDS would ask - the same server,
        instance and session (details), the same destination and port -, or None: another connection of the server
        filed it, and this one joins it instead of asking the human twice (two identical rows: user 2026-12-25)."""
        for ident in open_ids:
            if (self.directory / f"{ident}.answer").exists():
                continue
            try:
                question = json.loads((self.directory / f"{ident}.json").read_text())
            except (OSError, ValueError, RecursionError):
                continue
            if isinstance(question, dict) and question.get("kind") == KIND and all(
                    question.get(key) == self.details.get(key) for key in ("server", "instance", "session", "run")) \
                    and question.get("destination") == fields.get("destination") and \
                    question.get("port") == fields.get("port"):
                return ident
        return None

    def closed(self, ident):
        """Question IDENT was closed without an answer left to read (its asker ended, or it was swept)."""
        return (self.directory / f"{ident}.done").exists() and self.answer(ident) is None

    def said_total(self):
        """True the first time it is asked for the run (the limit of its questions is said once, not at each one)."""
        with self.counted() as count:
            first = not count["said"]
            count["said"] = True
        return first

    def sweep(self):
        """sweep_questions of this server's instance."""
        return sweep_questions(self.root, self.details.get("instance"))

    def answer(self, ident):
        """The answer {"decision", "scope"} to question IDENT, or None."""
        try:
            data = json.loads((self.directory / f"{ident}.answer").read_text())
        except (OSError, ValueError, RecursionError):
            return None
        if isinstance(data, dict) and data.get("decision") in ("allow", "deny"):
            return data
        return None

    def done(self, ident, reply, reason):
        self.write(f"{ident}.done", {"decision": reply.get("decision"), "scope": reply.get("scope", "once"),
                                     "reason": reason})

    def timed_out(self, ident):
        self.write(f"{ident}.state", {"state": "timeout", "time": time.strftime(
            "%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.clock())), "timeout": self.timeout, "tries": 1})


class Gate:
    """One connection's gate: the lookups of its server (query), what its table refused (refused), the answers to the
    questions put (poll). PIN(addresses, port) opens addresses in the table (mcp_egress.Watch.pin: only public ones, never
    a metadata service); every other piece is injected, as the watch's tests do."""

    def __init__(self, policy, questions, pin, lookup, decisions=None, save=None, say=print, clock=time.monotonic,
                 server="?", public=None, record=None):
        self.policy, self.questions, self.pin, self.lookup = policy, questions, pin, lookup
        self.decisions = decisions if decisions is not None else {"allow": {}, "deny": {}}  # {"NAME" or ADDRESS: [ports]}
        self.save, self.say, self.clock, self.server = save, say, clock, server
        self.public = public or self.is_public
        self.record = record  # RECORD(fields): a refusal the log of the server's refused connections keeps
        self.cutting = False  # the human's kill switch cuts the internet (set_cut): nothing is pinned, nothing asked
        self.generation = 0  # (a pin that began before a change of the cut is not remembered as open)
        self.granted = set()  # (address, port) an answer opened (not a name's): opened again after a cut
        self.said_open = False
        self.names = collections.OrderedDict()  # {address: [names]} the server's lookups gave
        self.addresses = collections.OrderedDict()  # {name: [addresses]}, the NAMES_LIMIT names looked up last
        self.opened = set()  # (address, port) pinned
        # Why each pin is open, for what the session takes back (stale): {(address, port): {name: None}} - the names
        # it was opened for (the NAMES_PER_PIN newest); none: for the address itself (the session's allow-list, an
        # answer of yours). UNSURE: pins the table did not confirm (no answer in time): it may hold them all the same,
        # so they are judged too.
        self.reasons, self.unsure = {}, set()
        # One change of the table at a time: a pin is sent and remembered as one step, a flush and the forgetting
        # (Watch.flush_table) as another - never a pin remembered that a flush took, nor one in the table forgotten.
        self.table = threading.RLock()
        self.pending = {}  # {(subject, port): {"id", "since", "address" (None: a lookup's), "name", "timed_out"}}
        self.once = {}  # {name: {ports}} allowed once: this connection's lookups of it are answered
        self.closed = False  # (close: the connection ended, nothing more is asked)
        self.once_addresses = set()  # (address, port) allowed once for a connection without a name (check)
        self.released = None  # RELEASED(address, port): what you opened by address for the server (mcp_egress.Watch)
        # The session's networks open in the table (open_session; OPEN_NETS(nets) -> True: mcp_egress.Watch.open_nets)
        self.nets, self.open_nets = set(), None
        self.lock = threading.Lock()

    @staticmethod
    def is_public(address):
        try:
            ip = ipaddress.ip_address(str(address))
            if ip.version == 6 and ip.ipv4_mapped is not None:
                ip = ip.ipv4_mapped
            return ip.is_global and not ip.is_multicast
        except ValueError:
            return False

    # -- lookups ---------------------------------------------------------------------------------------------------

    def query(self, name, qtype):
        """(rcode, [addresses]) for the server's lookup of NAME (type 1: A, 28: AAAA). In a session in the mode open
        (Policy.open: Pentest Mode) every name is the server's - a LAN's too - and so are its private and link-local
        answers that the session's networks open in the table already (open_session); a name of no public host there
        is (None, []): forwarded as it came (forwards)."""
        opened = self.policy.open()
        host = clean_name(name, lan=opened)
        if host is None:
            # (the mode open: a name of no public host - one label, an address, .arpa - goes on as it came, None: the
            # stub forwards its query to this host's nameservers, mcp_egress.Watch.raw_answer)
            return (None, []) if self.forwards() else (NXDOMAIN, [])
        if self.cutting:
            return SERVFAIL, []  # (the kill switch: nothing is looked up, pinned or asked until it is lifted)
        ports = self.ports(host) or ({DEFAULT_PORT} if opened else set())
        if not ports:
            # Not the session's, not answered: never handed to this host's resolver (the name is a channel out, its
            # answer one back in) - asked, and for the server it does not exist until you allow it.
            if DEFAULT_PORT not in self.decisions["deny"].get(host, []):
                self.ask(host, DEFAULT_PORT, host, [host], None)
            return NXDOMAIN, []
        try:
            found = [a for a in self.lookup(host) or [] if self.public(a) or opened and self.in_nets(a)]
        except Exception:  # noqa: BLE001 - this host's resolver failed: the server's lookup fails the same way
            return SERVFAIL, []
        if not found:
            return NXDOMAIN, []
        with self.lock:
            known = self.addresses.setdefault(host, [])
            self.addresses.move_to_end(host)
            while len(self.addresses) > NAMES_LIMIT:  # (a server looks up as many names below a wildcard as it likes)
                self.addresses.popitem(last=False)
            for address in found:
                if address not in known and len(known) < ADDRESSES_PER_NAME:
                    known.append(address)
                names = self.names.setdefault(address, [])
                if host not in names:
                    names.append(host)
                self.names.move_to_end(address)
            while len(self.names) > NAMES_LIMIT:
                self.names.popitem(last=False)
        pinned = [a for a in found if not (opened and self.in_nets(a))]  # (open in the table already: no pin)
        for port in sorted(ports) if pinned else ():
            if not self.pin_all(pinned, port, host):
                return SERVFAIL, []  # (a pin that was not opened: the lookup fails, fail closed)
        return 0, [a for a in found if ipaddress.ip_address(a).version == (4 if qtype == 1 else 6)]

    def forwards(self):
        """Whether the server's other queries (another type, class or opcode, several questions, a transfer) go to this
        host's nameservers as they came (mcp_egress.Watch.raw_answer): in a session in the mode open (Pentest Mode,
        P3-E1) while the kill switch does not cut and the connection runs; else the stub answers them as before."""
        return not self.cutting and not self.closed and self.policy.open()

    def in_nets(self, address):
        """ADDRESS lies in a network the session's open in the table (open_session)."""
        try:
            ip = ipaddress.ip_address(str(address))
        except ValueError:
            return False
        with self.lock:
            nets = list(self.nets)
        return any(ip.version == net.version and ip in net for net in map(ipaddress.ip_network, nets))

    def ports(self, name):
        """The ports NAME is the server's on: the session's and what you answered (Policy.ports), and what you allowed
        once for this connection. None: the name is not looked up."""
        with self.lock:
            once = set(self.once.get(name, ()))
        return self.policy.ports(name) | once

    def grant(self, name, port):
        """NAME is the server's on PORT for this connection (allowed once; released for it with mcp allow)."""
        with self.lock:
            self.once.setdefault(str(name).lower(), set()).add(int(port))

    def pin_all(self, addresses, port, name=None):
        """ADDRESSES opened for PORT in the table, those not open yet; True when all are. NAME: the name they are
        opened for ({address: [names]} for several; none: for the addresses themselves) - remembered with each pin
        (reasons), also one open already: it is that name's too."""
        with self.table:
            fresh = []
            with self.lock:
                if self.cutting:
                    return False
                generation = self.generation
                for address in addresses:
                    held = self.reasons.setdefault((address, port), {})
                    for one in name.get(address, ()) if isinstance(name, dict) else (name,) if name else ():
                        held.pop(one, None)
                        held[one] = None
                    for one in list(held)[:-NAMES_PER_PIN]:  # (the newest are kept)
                        del held[one]
                    if (address, port) not in self.opened:
                        fresh.append(address)
            if not fresh:
                return True
            opened = self.pin(fresh, port)
            with self.lock:
                if generation == self.generation:  # (not across a cut: the table was emptied meanwhile)
                    (self.opened if opened else self.unsure).update((address, port) for address in fresh)
                    if opened:
                        self.unsure.difference_update((address, port) for address in fresh)
            return bool(opened)

    # -- the kill switch -------------------------------------------------------------------------------------------

    def set_cut(self, cutting):
        """The human's kill switch (sandbox-ai net cut) cuts the internet (CUTTING) or no longer does. While it does
        the gate pins nothing, asks nothing and answers every lookup with a failure; what was pinned is forgotten (the
        table was emptied, Watch.apply_cut). When it is lifted, everything the server may reach is pinned again from
        the session's policy and what was released and answered - the cut is temporary, it forgets nothing."""
        with self.lock:
            if self.cutting == bool(cutting):
                return
            self.cutting = bool(cutting)
            self.forget_locked()
        if not cutting:
            self.repin()

    def forget(self):
        """The table's released chain was emptied (Watch.flush_table, under TABLE): nothing is pinned any more."""
        with self.lock:
            self.forget_locked()

    def reopen(self):
        """After a flush that leaves the internet open (the kill switch lifted, or cutting your local network only;
        something the session took back): the gate pins and asks again, and what holds is pinned anew (repin)."""
        with self.lock:
            self.cutting = False
        self.repin()

    def forget_locked(self):
        self.generation += 1
        self.opened.clear()
        self.nets.clear()
        self.reasons.clear()
        self.unsure.clear()

    def repin(self):
        """What the server may reach pinned again (after a flush: a cut lifted, something the session took back), a
        request for each port: its names' addresses the server looked up before, what an answer opened for an
        address."""
        by_port = {}  # {port: {address: [names]}}
        with self.lock:
            known = {name: list(addresses) for name, addresses in self.addresses.items()}
            granted = set(self.granted)
        for name, addresses in known.items():
            for port in self.ports(name):
                for address in addresses:
                    by_port.setdefault(port, {}).setdefault(address, []).append(name)
        for address, port in granted:
            by_port.setdefault(port, {}).setdefault(address, [])
        for subject, ports in list(self.decisions["allow"].items()):
            with contextlib.suppress(ValueError):
                ipaddress.ip_address(subject)
                for port in ports:
                    by_port.setdefault(port, {}).setdefault(subject, [])
        for port, addresses in sorted(by_port.items()):
            self.pin_all(list(addresses), port, addresses)
        self.open_session()

    def open_session(self):
        """The session's networks (--allow-net, at its start or since: Policy) opened in the table before the server
        dials them: they are the agent's without a question, and a first try refused there failed for good - a port
        scan's one probe of each port said "closed" (live 2026-12-24). Every address, one with this host's own address
        or a metadata service in it are not opened whole (Watch.open_nets): asked and pinned one ADDRESS:PORT at a time,
        as before. True when it opened some."""
        if self.open_nets is None:
            return False
        try:
            nets = {str(ipaddress.ip_network(str(net), strict=False)) for net in self.policy.now().get("nets") or []}
        except (ValueError, TypeError):
            return False
        with self.table:
            with self.lock:
                if self.cutting or self.closed:
                    return False
                fresh, generation = sorted(nets - self.nets), self.generation
            # (the mode open: every address, the clouds' metadata services too - Watch.open_nets EVERYTHING)
            opened = (self.open_nets(fresh, everything=True) if self.policy.open() else self.open_nets(fresh)) \
                if fresh else []
            with self.lock:
                if generation == self.generation:  # (not across a cut or a flush)
                    self.nets.update(opened)
        return bool(opened)

    def stale(self):
        """{(address, port)} pinned in the table (or perhaps: UNSURE) that nothing holds open any more: none of the
        names it was opened for is the server's on that port (the session's names and wildcards, what you answered
        or released for the server: ports), the session's allow-list does not hold the address (Policy.
        allows_address), and you did not answer for the address itself (granted, decisions). The session took it
        back - sandbox-ai net revoke, a wildcard, a stricter mode: the watch empties the table and what holds is
        pinned again (Watch.look_at_revoked). Empty while the kill switch cuts (nothing is pinned) and while the
        session cannot be read (Policy.known: a look that fails takes nothing back)."""
        with self.lock:
            if self.cutting or self.closed or not (self.opened or self.unsure or self.nets):
                return set()
            pins = {pin: set(self.reasons.get(pin, ())) for pin in self.opened | self.unsure}
            granted, nets = set(self.granted), set(self.nets)
        if not self.policy.known():
            return set()
        ports, found = {}, set()
        with contextlib.suppress(ValueError, TypeError):  # (a network of the session's taken back: as (NETWORK, 0))
            held = {str(ipaddress.ip_network(str(net), strict=False)) for net in self.policy.now().get("nets") or []}
            found = {(net, 0) for net in nets - held}
        for (address, port), names in sorted(pins.items()):
            if (address, port) in granted or port in self.decisions["allow"].get(address, []) or \
                    self.policy.allows_address(address, port):
                continue
            for name in names:
                if name not in ports:
                    ports[name] = self.ports(name)
            if not any(port in ports[name] for name in names):
                found.add((address, port))
        # (the session read anew meanwhile, and not answered: what that look did not find was not taken back)
        return found if found and self.policy.known() else set()

    # -- refusals --------------------------------------------------------------------------------------------------

    def refused(self, address, protocol, port):
        """The table refused ADDRESS:PORT: opened where the session allows it or you allowed it, else asked. The question's
        ID, or None."""
        if protocol != "tcp" or (address, port) in self.opened or self.cutting:
            return None  # (while the kill switch cuts: recorded by the watch, neither opened nor asked)
        if self.policy.allows_address(address, port):
            self.pin_all([address], port)
            return None
        with self.lock:
            names = list(self.names.get(address, []))
        name = names[-1] if names else None
        subject = name or address
        if name is not None and self.policy.allows_name(name, port):
            self.pin_all(self.addresses_of(name, address), port, name)  # (an address of it that came after the lookup)
            return None
        if port in self.decisions["allow"].get(subject, []):
            self.pin_all(self.addresses_of(name, address), port, name)
            return None
        if port in self.decisions["deny"].get(subject, []):
            return None
        return self.ask(subject, port, name, names[-4:], address)

    def ask(self, subject, port, name, names, address, check=False):
        """The question for SUBJECT:PORT (a name the server looked up: ADDRESS None; a connection the table refused:
        its ADDRESS; CHECK: a connection the TLS name check closed - the name it said, or none - at its ADDRESS), filed
        once while it waits; its ID, or None (asked already, too many, the connection ended)."""
        with self.lock:
            if self.closed or self.cutting or (subject, port) in self.pending or len(self.pending) >= PENDING_LIMIT:
                return None
            fields = {"name": name, "names": names, "address": address, "port": port, "protocol": "tcp",
                      "destination": f"{name}:{port}" if name else endpoint(address, port),
                      **({"at_address": endpoint(address, port)} if address is not None else {"lookup": True})}
            if check and name:
                fields["destination"] = f"{name}:{port}"
            ident = self.questions.ask(fields)
            if ident is None:
                self.limit_reached(fields)
                return None
            joined = getattr(self.questions, "joined", False) is True
            self.pending[(subject, port)] = {"id": ident, "since": self.clock(), "address": address, "name": name,
                                             "timed_out": False, "check": check, "joined": joined}
        if joined:  # (asked by another connection of this server already: its answer is this one's too)
            return ident
        self.say(f"sandbox-ai mcp: egress: {self.server} wants {fields['destination']}: asked (question {ident}; "
                 f"sandbox-ai approvals allow {ident})")
        return ident

    # -- the TLS name check ----------------------------------------------------------------------------------------

    def check(self, address, port, kind, name=None):
        """The verdict of the TLS name check (vpn_runtime.TlsRelay) for a connection of the server to ADDRESS:PORT that
        says KIND ("address": nothing yet, asked first - is the address itself the server's; "tls" and "http": a name,
        its SNI or Host header; "other": no name): True lets it through. A name the session may reach on that port
        (Policy: its names, wildcards, what you answered) passes; any other name, and no name, is refused AND asked,
        like a new host (a question of the lookup's kind, the same buttons and answers). An address the session's
        allow-list holds as an address (address_allowed), you answered for, or released by address (mcp allow
        --allow-tcp) passes unread."""
        port = int(port)
        if self.cutting or self.closed:
            return False
        if self.address_allowed(address, port):
            return True
        if kind == "address":
            return False
        host = clean_name(name) if name else None
        if host is not None:
            if port in self.ports(host):
                return True
            if port not in self.decisions["deny"].get(host, []):
                self.ask(host, port, host, [host], address, check=True)
            return False
        if port not in self.decisions["deny"].get(address, []):
            with self.lock:
                names = list(self.names.get(address, []))
            self.ask(address, port, None, names[-4:], address, check=True)
        return False

    def address_allowed(self, address, port):
        """Whether the server may reach ADDRESS:PORT whatever name it says: the session's own allow-list holds the
        address as an address (a network, an ADDRESS:PORT - not what it holds for a released name, which is open for
        that name), you answered for it (allowed for the run or always, or once for a connection without a name), or
        you released it for the server by address."""
        if self.policy.allows_address(address, port, https=False) or port in self.decisions["allow"].get(address, []):
            return True
        with self.lock:
            if (address, port) in self.once_addresses:
                return True
        return bool(self.released is not None and self.released(address, port))

    def limit_reached(self, fields):
        """No question is filed (the run's limits, Questions.ask): the refusal is recorded, and said once - for the run
        past its total, for this connection at the open limit."""
        limited = getattr(self.questions, "limited", None)
        target = fields["destination"]
        if self.record is not None:
            with contextlib.suppress(Exception):
                self.record({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "server": self.server,
                             "kind": "session", "address": fields["address"] or fields["name"] or target,
                             "protocol": "tcp", "port": fields["port"], "release": None,
                             "why": (f"not asked: {RUN_QUESTIONS} questions of this run were asked already" if
                                     limited == "total" else f"not asked: {OPEN_QUESTIONS} questions are open"),
                             "name": fields["name"]})
        with contextlib.suppress(Exception):
            if limited == "total":
                said = self.questions.said_total()
            else:
                said, self.said_open = not self.said_open, True
            if said:
                self.say(f"sandbox-ai mcp: egress: {self.server}: " + (
                    f"{RUN_QUESTIONS} questions of this run were asked: nothing more is asked, what the server wants "
                    "is refused (release it: sandbox-ai mcp allow NAME --allow-host NAME:PORT)" if limited == "total"
                    else f"{OPEN_QUESTIONS} questions are open: nothing more is asked until you answer some "
                         f"(first refused: {target})"))

    def addresses_of(self, name, address):
        with self.lock:
            return list(dict.fromkeys([*(self.addresses.get(name, []) if name else []), address]))

    # -- answers ---------------------------------------------------------------------------------------------------

    def poll(self):
        """The answers that came (also after the time ran out): allowed, opened; denied, remembered. The number applied."""
        with self.lock:
            if self.cutting:
                return 0  # (an answer is applied once the kill switch is lifted: it opens nothing meanwhile)
            waiting = list(self.pending.items())
        applied = 0
        for (subject, port), item in waiting:
            reply = self.questions.answer(item["id"])
            if reply is None and item.get("joined"):
                # (another connection's question: its time and its end are that one's; closed without an answer,
                # this connection asks for itself at its next try)
                if self.questions.closed(item["id"]):
                    with self.lock:
                        self.pending.pop((subject, port), None)
                continue
            if reply is None:
                if not item["timed_out"] and self.clock() - item["since"] >= self.questions.timeout:
                    item["timed_out"] = True
                    with contextlib.suppress(OSError):
                        self.questions.timed_out(item["id"])
                continue
            with self.lock:
                self.pending.pop((subject, port), None)
            scope = reply.get("scope", "once")
            if reply["decision"] == "allow":
                if item.get("check"):
                    # The TLS name check's: the name is the server's now (its connections that say it pass); a
                    # connection that said none: that address, on that port, for this connection
                    if item["name"]:
                        self.grant(subject, port)
                    else:
                        with self.lock:
                            self.once_addresses.add((item["address"], port))
                    opened = True
                elif item["address"] is None:  # a lookup's: the name is the server's now, pinned at its next lookup
                    self.grant(subject, port)
                    opened = True
                else:
                    opened = self.pin_all(self.addresses_of(item["name"], item["address"]), port, item["name"])
                    if opened:
                        with self.lock:
                            self.granted.add((item["address"], port))
                            if not item["name"]:  # (the TLS name check: an address you allowed passes unread ...)
                                self.once_addresses.add((item["address"], port))
                        if item["name"]:  # (... and one that has a name passes when it says that name)
                            self.grant(item["name"], port)
                reason = "opened" if opened else "could not be applied: the server's table did not open it"
                if opened and scope in ("run", "always"):
                    self.keep("allow", subject, port)
                if opened:
                    self.say(f"sandbox-ai mcp: egress: {self.server} reaches {subject}:{port} now (allowed, {scope})")
                else:
                    # (as the supervisor says an allow it could not apply: nothing was opened, nothing is remembered)
                    reply = {**reply, "decision": "deny"}
                    self.say(f"sandbox-ai mcp: egress: {self.server}: {subject}:{port} was allowed and could not be "
                             "opened (an address of this host, a metadata service, or its table did not answer)")
            else:
                reason = "refused"
                if scope in ("run", "always"):
                    self.keep("deny", subject, port)
            if not item.get("joined") or not (self.questions.directory / f"{item['id']}.done").exists():
                # (a joined question's result is its asker's to write; written here only where that one is gone)
                with contextlib.suppress(OSError):
                    self.questions.done(item["id"], reply, reason)
            applied += 1
        return applied

    def close(self):
        """The connection ended: the answers that came are applied (what was allowed for the run is kept), the questions
        nobody answered are closed - no answer could open anything for it now - and nothing more is asked."""
        with self.lock:
            self.closed = True
        with contextlib.suppress(Exception):
            self.poll()
        with self.lock:
            waiting, self.pending = list(self.pending.values()), {}
        for item in waiting:
            if item.get("joined"):  # (another connection's question: it stays that one's)
                continue
            with contextlib.suppress(OSError):
                self.questions.done(item["id"], {"decision": "deny", "scope": "once"},
                                    "no answer before the server's connection ended")
        # (questions of an earlier connection of this instance whose guard was killed: nothing else closes them)
        with contextlib.suppress(Exception):
            sweep = getattr(self.questions, "sweep", None)
            if sweep is not None:
                sweep()

    def keep(self, decision, subject, port):
        ports = self.decisions[decision].setdefault(subject, [])
        if port not in ports:
            ports.append(port)
        other = self.decisions["deny" if decision == "allow" else "allow"].get(subject, [])
        if port in other:
            other.remove(port)
        if self.save is not None:
            with contextlib.suppress(OSError):
                self.save(self.decisions)


def load_decisions(state, run=None):
    """{"allow": {subject: [ports]}, "deny": {...}} of the server's state directory: what you answered for the run RUN
    (the session's run; None: a server started on its own). What another run was answered is not this one's (the
    instance NAME is one session's and then the next one's: the same directory)."""
    found = {"allow": {}, "deny": {}}
    with contextlib.suppress(OSError, ValueError, RecursionError):
        data = json.loads((Path(state) / DECISIONS_FILE).read_text())
        if not isinstance(data, dict) or data.get("run") != run:
            return found
        for key in found:
            for subject, ports in (data.get(key) or {}).items() if isinstance(data, dict) else []:
                if isinstance(subject, str) and isinstance(ports, list):
                    found[key][subject] = [p for p in ports if isinstance(p, int) and 0 < p < 65536]
    return found


def forget_decisions(state):
    """A server started on its own starts or stops: what it was answered "for the run" ended with that run of it. A
    session's answers stay (they are its run's, load_decisions). Never raises."""
    with contextlib.suppress(OSError, ValueError, RecursionError):
        path = Path(state) / DECISIONS_FILE
        data = json.loads(path.read_text())
        if not isinstance(data, dict) or data.get("run") is None:
            path.unlink()


def save_decisions(state, decisions, run=None):
    path = Path(state)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path / f".{DECISIONS_FILE}.{os.getpid()}.{secrets.token_hex(4)}"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(json.dumps({"run": run, "allow": decisions.get("allow") or {},
                                 "deny": decisions.get("deny") or {}}))
    os.replace(temporary, path / DECISIONS_FILE)
