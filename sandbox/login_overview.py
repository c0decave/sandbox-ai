#!/usr/bin/env python3
"""Every login of every agent sandbox-ai knows, in one table (`sandbox-ai login --status [AGENT]`, plain
`sandbox-ai login`): where it lives, its account as its file says, its kind, how long it lasts, its fingerprint and
which one a new sandbox of that agent gets.

  sandbox-ai login [--status] [AGENT] [--json] [--host HOST | --all-hosts]

The places: sandbox-ai's central login store (`sandbox-ai login AGENT`), this computer's own login (the agent's
files on the host), Claude Code's setup token (`login claude --setup-token`), secrets of sandbox-ai secrets that hold
an agent's key or token, the variables of this environment a start passes with --env, and the HOME of each running
or kept session (what it got at its start, from `login give`, or what its agent wrote). On another host (sandbox-ai
hosts) the same, read there (`login --status --json`); --all-hosts asks every host at once.

Which one wins for a new start without login options: the central login, else this computer's (the other one is
"shadowed"). A setup token, a secret or a variable is used only when a start names it, and then wins over the login
file (Claude Code's order: an API key, then CLAUDE_CODE_OAUTH_TOKEN, then ~/.claude/.credentials.json). A Claude
session that got a token or a key has its login file shadowed by it.

Never a token: a login is named by its fingerprint (the first 8 hex characters of a SHA-256), as session_login does.
"""
import concurrent.futures
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
AGENTS = ("claude", "codex", "opencode", "hermes", "qwen", "pi")
# The variables of this environment that hold an agent's login (a start passes one with --env NAME).
ENV_LOGINS = {"claude": ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"),
              "codex": ("OPENAI_API_KEY", "CODEX_API_KEY")}
# A secret's name that may hold an agent's login (only these are read, never asked for: ask=False).
SECRET_NAME = re.compile(r"ANTHROPIC|CLAUDE|OPENAI|CODEX|API_?KEY|AUTH_?TOKEN|OAUTH|SETUP_?TOKEN", re.IGNORECASE)
SECRET_AGENT = (("claude", re.compile(r"ANTHROPIC|CLAUDE", re.IGNORECASE)),
                ("codex", re.compile(r"OPENAI|CODEX", re.IGNORECASE)))
SECRETS_READ = 32          # secrets whose value is looked at, at most
HOST_WAIT = 90             # seconds a host may take to answer
LOCAL = "local"
KIND_TEXT = {"subscription": "subscription", "api-key": "API key", "subscription+api-key": "subscription+key",
             "setup-token": "setup token", "token": "OAuth token", "cloud": "cloud provider"}
WHERE_TEXT = {"central": "central", "host": "this computer", "setup-token": "setup token", "none": "-"}
HEADERS = ("AGENT", "WHERE", "ACCOUNT", "KIND", "VALID", "FINGERPRINT", "USE")
HINT = "log in: sandbox-ai login AGENT"
EXPOSED = "a real token, readable by the agent"   # (a shadow in an agent-readable file of its HOME)
USE_ROOM = 20              # characters the USE column keeps at least before the others are shortened
_modules = {}
_LOADING = threading.RLock()


def module(name):
    """sandbox-ai's NAME.py, loaded once by path ("launcher": agent_sandbox.py, unless the caller gave itself)."""
    with _LOADING:
        if name not in _modules:
            file = "agent_sandbox" if name == "launcher" else name
            spec = importlib.util.spec_from_file_location(f"sandbox_ai_{file}_for_login_overview", HERE / f"{file}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


def launcher():
    return module("launcher")


def logins():
    """session_login.py (describe, central, sessions), sharing this module's launcher."""
    with _LOADING:
        if "session_login" not in _modules:
            spec = importlib.util.spec_from_file_location("sandbox_ai_session_login_for_overview",
                                                          HERE / "session_login.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            loaded._modules["launcher"] = launcher()
            _modules["session_login"] = loaded
        return _modules["session_login"]


def textout():
    return module("textout")


def one_line(text):
    return launcher().printable(str(text)).replace("\n", "\\n").replace("\t", " ")


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()[:8]


def row(agent, where, **fields):
    """One login (never a token): AGENT, WHERE (central, host, setup-token, secret, env, session, none) and what
    is known of it."""
    entry = {"agent": agent, "where": where, "login": "default", "name": None, "path": None, "account": None,
             "kind": None,
             "problem": None, "expires": None, "refresh_expires": None, "ends_about": None, "fingerprint": None,
             "use": None, "by": None, "how": None, "state": None, "source": None, "shares_central": False,
             "shadows": [], "exposed": False}
    entry.update(fields)
    return entry


def account_of(info):
    """What tells the account of INFO (session_login.describe) apart, as its file says: its email, else its
    organization, else its providers; None."""
    account = (info or {}).get("account") or {}
    for key in ("email", "organization", "account_id"):
        if account.get(key):
            return str(account[key])
    providers = account.get("providers") or []
    return ", ".join(map(str, providers)) or None


def from_info(info):
    """The fields of a row of INFO (session_login.describe)."""
    return {"account": account_of(info), "kind": info.get("kind"), "expires": info.get("expires"),
            "refresh_expires": info.get("refresh_expires"), "ends_about": info.get("ends_about"),
            "fingerprint": info.get("fingerprint")}


def host_files(agent):
    """{relative: bytes} of this computer's own login of AGENT (the agent's own files: a link there is the
    human's own setup and followed), or None when there is none."""
    l = launcher()
    files = {}
    for source, target in l.host_auth_sources(agent):
        limit = logins().STATE_LIMIT if target == ".claude.json" else logins().LOGIN_LIMIT
        with contextlib.suppress(OSError, ValueError):
            files[target] = l.read_config_bytes(os.path.realpath(source), limit)
    return files if l.AUTH_TARGETS[agent] in files else None


def file_rows(agent):
    """The central login's row and this computer's of AGENT (the central one first: it wins)."""
    l, sl = launcher(), logins()
    found = []
    central = sl.central(agent)
    if central is not None:
        where, problem = l.login_state(agent)
        found.append(row(agent, "central", path=str(l.auth_store(agent) / l.AUTH_TARGETS[agent]),
                         problem=problem if where == "store" else None, use="in use", by="new starts",
                         **from_info(central)))
    source = l.host_auth_sources(agent)[0][0]
    files = host_files(agent)
    info = None
    if files is not None:
        with contextlib.suppress(ValueError):
            info = sl.describe(agent, sl.stored_form(agent, files))
    if info is not None:
        problem = None
        if agent == "claude" and info.get("refresh_expires") and info["refresh_expires"] <= now_iso():
            problem = "expired"
        found.append(row(agent, "host", path=str(source), problem=problem,
                         use="shadowed" if central is not None else "in use",
                         by="the central login wins" if central is not None else "new starts", **from_info(info)))
    elif central is None and agent == "claude" and l.claude_keychain_login():
        # (a Mac: Claude Code keeps its own login in the Keychain, which a sandbox cannot be given - the way that works
        # named, never a bare "no login": auth review R5)
        found.append(row(agent, "host", path="macOS Keychain", problem="keychain", use="-",
                         how="sandbox-ai login claude", by="sandboxes cannot use it"))
    elif central is None:
        found.append(row(agent, "host", path=str(source), problem="missing", use="-"))
    for name in l.named_logins(agent):  # (sandbox-ai login AGENT --name NAME: a start's --login NAME)
        info = sl.central(agent, name)
        problem = "missing" if info is None else "expired" if agent == "claude" and info.get("refresh_expires") \
            and info["refresh_expires"] <= now_iso() else None
        found.append(row(agent, "central", login=name, path=str(l.auth_store(agent, name) / l.AUTH_TARGETS[agent]),
                         problem=problem, use="on request", how=f"--login {name}", **(from_info(info) if info else {})))
    return found


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def token_row(name=None):
    """The central setup token's row (Claude; NAME: that named login's), or None."""
    info = logins().tokens().central(name)
    if not info:
        return None
    return row("claude", "setup-token", login=name or "default", use="on request",
               how="--auth-setup-token" + (f" --login {name}" if name else ""), by="wins over the login file",
               problem="expired" if info.get("ends_about") and info["ends_about"] <= now_iso() else None,
               **from_info(info))


def token_rows():
    """The rows of the setup tokens kept (Claude): the unnamed one's, then each named login's (sandbox-ai login claude
    --setup-token --name NAME - auth review R3: in no row before)."""
    l = launcher()
    found = [token_row()] + [token_row(name) for name in l.named_logins(logins().tokens().STORE)]
    return [entry for entry in found if entry]


def secret_rows(agent=None):
    """The secrets that hold an agent's key or token: their name says so, or their value does (an Anthropic key or
    OAuth token); read without asking (a locked store: by their name, "locked")."""
    try:
        store = launcher().load_secret_store_module()
        names = sorted(name for name in store.kept_names() if SECRET_NAME.search(name))[:SECRETS_READ]
    except Exception:  # noqa: BLE001 - no store here, or not readable: no rows of it
        return []
    found = []
    for name in names:
        value, problem = None, None
        try:
            value = store.get(name, ask=False)
        except Exception:  # noqa: BLE001 - locked (its key not held), or a keyring that does not answer
            problem = "locked"
        value = value.strip() if isinstance(value, str) else None
        who = "claude" if value and value.startswith("sk-ant-") else next(
            (agent_ for agent_, pattern in SECRET_AGENT if pattern.search(name)), None)
        if who is None or (agent and who != agent):
            continue
        if who == "claude":
            token = (value or "").startswith("sk-ant-oat") or (not value and re.search("OAUTH|SETUP", name, re.I))
            kind = "setup-token" if token else "api-key"
            how = (f"--secret-env CLAUDE_CODE_OAUTH_TOKEN={name}" if token else
                   f"--api-key api.anthropic.com=ANTHROPIC_API_KEY={name}")
            by = "wins over the login file" if token else "wins over every login"
        else:
            kind, how, by = "api-key", f"--api-key api.openai.com=OPENAI_API_KEY={name}", None
        found.append(row(who, "secret", name=name, kind=kind, problem=problem or (None if value else "missing"),
                         fingerprint=fingerprint(value) if value else None, use="on request", how=how, by=by))
    return found


def env_rows(agent=None, environ=None):
    """The variables of this environment that hold an agent's login (a start passes one with --env NAME)."""
    environ = os.environ if environ is None else environ
    found = []
    for who, names in ENV_LOGINS.items():
        if agent and who != agent:
            continue
        for name in names:
            value = (environ.get(name) or "").strip()
            if not value:
                continue
            token = name == "CLAUDE_CODE_OAUTH_TOKEN"
            found.append(row(who, "env", name=name, kind="setup-token" if token else "api-key",
                             fingerprint=fingerprint(value), use="on request", how=f"--env {name}",
                             by=("wins over the login file" if token else "wins over every login")
                             if who == "claude" else None))
    return found


def session_rows(agent=None):
    """A row for each running or kept session (session_login.sessions): what its HOME holds and what it uses."""
    try:
        result = logins().sessions()
    except Exception as exc:  # noqa: BLE001 - the sessions not read: one row says why, the rest is listed
        return [row(agent or "-", "session", problem="unreadable", use="-", by=one_line(exc)[:200])]
    found = []
    for entry in result.get("sessions") or []:
        who = entry.get("agent")
        if agent and who != agent:
            continue
        info = entry.get("info") if isinstance(entry.get("info"), dict) else None
        token = entry.get("token") if isinstance(entry.get("token"), dict) else None
        fields = from_info(info) if info else {}
        use, by = "in use", "the same login as the central one" if entry.get("shares_central") else "this session"
        if entry.get("uses") in ("token", "api-key"):
            winner = ("the model server of --llm" if token and token.get("kind") == "llm"
                      else "API key " + str(token.get("variable") or "ANTHROPIC_API_KEY") if entry["uses"] == "api-key"
                      else f"secret {token.get('secret')}" if token and token.get("kind") == "secret"
                      else "setup token")
            shown = f"{winner} {token.get('fingerprint')}" if token and token.get("fingerprint") else winner
            if info:
                use, by = "shadowed", f"{shown} wins"
            else:
                fields = {"kind": "api-key" if entry["uses"] == "api-key" else "setup-token",
                          "fingerprint": (token or {}).get("fingerprint")}
                by = f"this session: {shown}"
        problem = None
        shadows = [s for s in entry.get("shadows") or [] if isinstance(s, dict) and s.get("variable")]
        if not info and entry.get("uses") not in ("token", "api-key") and not shadows:
            problem, use, by = "missing", "-", one_line(entry.get("problem") or "no login")[:200]
        elif shadows and (entry.get("uses") in (None, "file") or logins().beats_token(shadows[0]["variable"])):
            # (in its HOME's settings or an rc file, not sandbox-ai's: it wins over the login file - session l4mp3)
            winner = logins().shadow_text(shadows[0])
            if info:
                use, by = "shadowed", f"{winner} wins"
            else:
                first = shadows[0]["variable"]
                fields = {"kind": "cloud" if first in logins().CLOUD_VARIABLES else "api-key"
                          if first in ("ANTHROPIC_API_KEY", logins().HELPER) else "token"}
                use, by = "in use", f"this session: {winner}"
        named = entry.get("login_name") if isinstance(entry.get("login_name"), str) else "default"
        found.append(row(who, "session", login=named, name=entry.get("name"), state=entry.get("state"),
                         problem=problem,
                         use=use, by=by, source=entry.get("source"), shares_central=bool(entry.get("shares_central")),
                         shadows=shadows, exposed=any(s.get("real") for s in shadows), **fields))
    return found


def local_rows(agent=None):
    """Every login of AGENT (or of every agent) on this computer, the one a new start gets first for each agent."""
    found = []
    for who in AGENTS:
        if agent and who != agent:
            continue
        found += file_rows(who)
        if who == "claude":
            found += token_rows()
    found += secret_rows(agent) + env_rows(agent) + session_rows(agent)
    order = {who: index for index, who in enumerate(AGENTS)}
    places = ("central", "host", "setup-token", "secret", "env", "session")
    return sorted(found, key=lambda r: (order.get(r["agent"], 99), places.index(r["where"])
                                        if r["where"] in places else 99))


# --- rows of an older host (its --status --json without "logins") -----------------------------------------------------

def rows_of_older(data):
    """The rows an older sandbox-ai's `login --status --json` tells (its agents' login, its setup token)."""
    found = []
    for who, entry in sorted((data.get("agents") or {}).items(), key=lambda item: AGENTS.index(item[0])
                             if item[0] in AGENTS else 99):
        if not isinstance(entry, dict):
            continue
        problem = entry.get("problem") if entry.get("problem") in ("missing", "expired") else None
        found.append(row(who, "central" if entry.get("where") == "store" else "host",
                         path=one_line(entry.get("source") or "")[:300] or None, problem=problem,
                         use="-" if problem == "missing" else "in use", by="new starts"))
    token = data.get("claude_setup_token")
    if isinstance(token, dict) and token.get("fingerprint"):
        found.append(row("claude", "setup-token", kind="setup-token", fingerprint=one_line(token["fingerprint"])[:8],
                         ends_about=token.get("ends_about"), use="on request", how="--auth-setup-token",
                         by="wins over the login file"))
    return found


def checked_rows(found):
    """The rows of another host's answer, each value one escaped line (they come from that host)."""
    rows = []
    for entry in found if isinstance(found, list) else []:
        if not isinstance(entry, dict) or entry.get("agent") not in (*AGENTS, "-"):
            continue
        clean = row(entry["agent"], one_line(entry.get("where") or "-")[:20])
        for key in clean:
            value = entry.get(key)
            if key in ("shares_central", "exposed"):
                clean[key] = value is True
            elif key == "shadows":
                clean[key] = [{"variable": one_line(s.get("variable"))[:64], "file": one_line(s.get("file"))[:200],
                               "line": s.get("line") if isinstance(s.get("line"), int) else None,
                               "real": s.get("real") is True,
                               **{flag: True for flag in ("live", "project") if s.get(flag) is True}}
                              for s in (value if isinstance(value, list) else [])[:16] if isinstance(s, dict)]
            elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
                clean[key] = one_line(value)[:300]
        rows.append(clean)
    return rows


# --- other hosts ------------------------------------------------------------------------------------------------------

def hosts():
    return module("hosts")


def host_answer(name, run=None):
    """{"host", "logins", "older", "error", "code"} of host NAME (`sandbox-ai login --status --json` there): its rows,
    or why there are none (unreachable: its reason)."""
    if name == LOCAL:
        return {"host": LOCAL, "logins": local_rows(), "older": False, "error": None, "code": None}
    status, out, err = (run or hosts().run)(name, ["login", "--status", "--json"], timeout=HOST_WAIT)[:3]
    if status != 0:
        reason = one_line(((err or out) or "").strip().splitlines()[-1] if (err or out or "").strip()
                          else f"exit status {status}")[:300]
        code = "unreachable" if status in (124, 126, 127, 255) else "failed"
        return {"host": name, "logins": [], "older": False, "error": reason.removeprefix("sandbox-ai login: "),
                "code": code, "status": status}
    try:
        data = json.loads(out)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        return {"host": name, "logins": [], "older": False, "error": "sandbox-ai login printed no JSON there",
                "code": "failed"}
    kept = {key: data[key] for key in ("agents", "claude_setup_token") if key in data}
    if isinstance(data.get("logins"), list):
        return {"host": name, "logins": checked_rows(data["logins"]), "older": False, "error": None, "code": None,
                "data": kept}
    return {"host": name, "logins": checked_rows(rows_of_older(data)), "older": True, "error": None, "code": None,
            "data": kept}


def asked_again(answer, fix=None):
    """ANSWER of a host (host_answer) once more after its fix was offered here (asked once on a terminal): an older
    sandbox-ai there gets its update, a host that does not answer what keeps it from answering (hosts.run_reached).
    The answer as it is when nothing was done."""
    name = answer["host"]
    h = hosts()
    if answer.get("older"):
        if (fix or h.update_offered)(name, f"{one_line(name)}: its sandbox-ai does not list every login yet",
                                     again="ask it again"):
            return host_answer(name)
    elif answer.get("code") == "unreachable" and answer.get("status") in (255, 126, 127):
        return host_answer(name, run=fix or h.run_reached)
    return answer


def all_hosts(names=None, run=None, fix=True):
    """[host_answer] of this computer and every host of sandbox-ai hosts, asked in parallel (asking about none of
    them); then, on a terminal, each one that is older or does not answer gets its fix offered, one after the
    other (FIX false: never)."""
    if names is None:
        names = [entry["name"] for entry in hosts().entries()]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(8, len(names)))) as pool:
        futures = [(name, pool.submit(host_answer, name, run)) for name in names]
    answers = []
    for name, future in futures:
        try:
            answers.append(future.result())
        except Exception as exc:  # noqa: BLE001 - one host that does not answer: its row says why
            answers.append({"host": name, "logins": [], "older": False, "error": one_line(exc)[:300],
                            "code": "failed"})
    if fix and launcher().FIXES.on_terminal():
        answers = [asked_again(answer) if answer.get("older") or answer.get("code") == "unreachable" else answer
                   for answer in answers]
    return answers


def one_host(name, run=None):
    """host_answer of NAME, its fix offered as for --all-hosts (asked once on a terminal)."""
    answer = host_answer(name, run or hosts().run_reached)
    if answer.get("older") and launcher().FIXES.on_terminal():
        answer = asked_again(answer)
    return answer


# --- the table --------------------------------------------------------------------------------------------------------

def left(value, now=None):
    """How long from now to the ISO time VALUE: "5.5 h", "27 d", "12 min"; None when it is past or none."""
    seconds = textout().utc_seconds(value) if value else None
    if seconds is None:
        return None
    rest = seconds - (time.time() if now is None else now)
    if rest <= 0:
        return None
    if rest < 3600:
        return f"{max(1, int(rest // 60))} min"
    if rest < 2 * 86400:
        return f"{rest / 3600:.1f} h"
    return f"{rest / 86400:.0f} d"


def valid_text(entry, colour):
    """The VALID cell: its problem as a state word, else how long its access token and its renewal last."""
    state = textout().state
    problem = entry.get("problem")
    if problem:
        return state({"missing": "no login", "keychain": "in the Keychain"}.get(problem, problem), colour)
    if entry.get("ends_about"):
        rest = left(entry["ends_about"])
        return f"about {rest}" if rest else state("expired", colour)
    parts = []
    if entry.get("expires"):
        parts.append(left(entry["expires"]) or "refreshes on use")
    if entry.get("refresh_expires"):
        rest = left(entry["refresh_expires"])
        parts.append(f"renew {rest}" if rest else state("expired", colour))
    return ", ".join(parts) or "-"


def where_text(entry):
    where = entry.get("where")
    if where in ("secret", "env", "session"):
        return f"{where} {one_line(entry.get('name') or '?')}"
    return WHERE_TEXT.get(where, one_line(where or "-"))


def use_text(entry, colour):
    """The USE cell: in use (and for what), shadowed (by what), on request (with which option), or -."""
    use = entry.get("use") or "-"
    if entry.get("problem") == "keychain" and entry.get("how"):  # ("sandboxes cannot use it: sandbox-ai login claude")
        return f"{one_line(entry.get('by') or '')}: {one_line(entry['how'])}"
    detail = [one_line(part) for part in (entry.get("how"), entry.get("by")) if part]
    word = textout().state(use, colour)
    if use == "on request" and entry.get("how"):
        return f"{word}: {detail[0]}" + (f" ({detail[1]})" if len(detail) > 1 else "")
    exposed = "; " + textout().style(EXPOSED, "warn", colour) if entry.get("exposed") else ""
    if use == "-" and detail:  # (not used, and why: "no login in its HOME" - it said "-: no login in its HOME")
        return textout().style("; ".join(detail), "muted", colour) + exposed
    return word + (f": {'; '.join(detail)}" if detail else "") + exposed


def cells(entry, colour, named=False):
    kind = entry.get("kind")
    return [one_line(entry.get("agent") or "-"), *([one_line(entry.get("login") or "default")] if named else []),
            where_text(entry), one_line(entry.get("account") or "-"),
            KIND_TEXT.get(kind, one_line(kind)) if kind else "-", valid_text(entry, colour),
            one_line(entry.get("fingerprint") or "-"), use_text(entry, colour)]


def fitted(rows, room, column, least):
    """ROWS with the cells of COLUMN shortened so the row takes at most ROOM characters before its last column."""
    t = textout()
    widths = [max(t.visible_len(r[i]) for r in rows) for i in range(len(rows[0]))]
    over = sum(widths[:-1]) + 2 * (len(widths) - 1) - room
    if over <= 0:
        return rows
    keep = max(least, widths[column] - over)
    for r in rows[1:]:
        if "\033" not in r[column]:
            r[column] = t.shortened(r[column], keep)
    return rows


def lines(answers, host_column=False, colour=None, out=print, hint=False):
    """The table of the logins of ANSWERS ([host_answer]); a host without an answer is one red row with its
    reason, an older one's rows are marked."""
    t = textout()
    colour = t.colour_enabled() if colour is None else colour
    named = any((entry.get("login") or "default") != "default" for answer in answers for entry in
                answer.get("logins") or [])  # (a LOGIN column once a named login is kept: sandbox-ai login --name)
    headers = (("HOST",) if host_column else ()) + HEADERS[:1] + (("LOGIN",) if named else ()) + HEADERS[1:]
    table = []
    for answer in answers:
        lead = [one_line(answer.get("host") or LOCAL)] if host_column else []
        if answer.get("error"):
            what = "unreachable" if answer.get("code") == "unreachable" else "failed"
            table.append(lead + ["-"] * (len(headers) - len(lead) - 1)
                         + [t.style(f"{what}: {one_line(answer['error'])}", "bad", colour)])
            continue
        for entry in answer.get("logins") or []:
            table.append(lead + cells(entry, colour, named))
        if answer.get("older"):
            table.append(lead + ["-"] * (len(headers) - len(lead) - 1)
                         + [t.state("outdated", colour) + ": its sandbox-ai lists only its agents' login and setup "
                            "token (sandbox-ai hosts update " + one_line(answer.get("host")) + ")"])
    if table:
        whole = [list(cells) for cells in table]   # (a stacked table has room for them: shortened there on its own)
        for column, least in (("ACCOUNT", 14), ("WHERE", 22)):  # (USE keeps USE_ROOM; its wrapped lines start 2 further in)
            table = fitted([list(headers)] + table, t.width() - 4 - USE_ROOM, headers.index(column), least)[1:]
        lead = sum(max(t.visible_len(r[i]) for r in [list(headers)] + table) for i in range(len(headers) - 1))
        if 2 + lead + 2 * (len(headers) - 1) + USE_ROOM > t.width() and width_known():
            stacked(list(headers), whole, colour, out)   # (a narrow terminal: auth review R5 - was 123 of 80 columns)
            table = None
    if table is not None:
        t.table(list(headers), table, out=out, colour=colour, empty="(no logins)")
    if hint:
        out("  " + t.style(HINT, "muted", colour))


def width_known():
    """Whether the terminal's width is known (standard output is one, or COLUMNS says it): piped output keeps one line
    per login, whatever its width."""
    with contextlib.suppress(Exception):  # noqa: BLE001 - a closed or odd standard output: not a terminal
        if sys.stdout.isatty():
            return True
    return bool(os.environ.get("COLUMNS", "").strip().isdigit())


def stacked(headers, table, colour, out=print):
    """The table on a terminal too narrow for its columns side by side: each login on lines of its own - who and
    where; its account, kind, validity and fingerprint (aligned as columns); what it is used for (wrapped) - under a
    header of the same three lines."""
    t = textout()
    room = t.width()
    split = headers.index("ACCOUNT")
    rows = [[list(cells[:split]), list(cells[split:-1]), cells[-1]] for cells in [headers] + table]
    middle = [cells[1] for cells in rows]
    widths = [max(t.visible_len(cells[i]) for cells in middle) for i in range(len(headers) - split - 1)]
    over = 4 + sum(widths) + 2 * (len(widths) - 1) - room
    if over > 0:  # (the account is cut first, as on a wide terminal)
        widths[0] = max(10, widths[0] - over)
        for cells in middle[1:]:
            if "\033" not in cells[0]:
                cells[0] = t.shortened(cells[0], widths[0])
    firsts = [max(t.visible_len(cells[0][i]) for cells in rows) for i in range(split)]
    if 2 + sum(firsts) + 2 * (split - 1) > room:  # (WHERE: a long session name is cut at its end)
        keep = max(12, firsts[-1] - (2 + sum(firsts) + 2 * (split - 1) - room))
        for cells in rows[1:]:
            if "\033" not in cells[0][-1]:
                cells[0][-1] = t.shortened(cells[0][-1], keep)
        firsts[-1] = keep

    def joined(cells, sizes):
        return "  ".join(cell + " " * (size - t.visible_len(cell)) for cell, size in zip(cells, sizes)).rstrip()

    for index, (first, fields, use) in enumerate(rows):
        kind = "bold" if index == 0 else None
        out("  " + (t.style(joined(first, firsts), kind, colour) if kind else joined(first, firsts)))
        if index == 0 or any(cell != "-" for cell in fields):
            line = joined(fields, widths)
            out("    " + (t.style(line, kind, colour) if kind else line))
        # (a USE of "-" says nothing: no line of its own - coloured too, where it is "-" in grey; cli review R5)
        for number, part in enumerate(t.wrap(use, room - 6) if t.CODE.sub("", use) != "-" else []):
            out(("    " if number == 0 else "      ") + (t.style(part, kind, colour) if kind else part))


def filtered(answers, agent):
    if not agent:
        return answers
    return [{**answer, "logins": [r for r in answer.get("logins") or [] if r.get("agent") == agent]}
            for answer in answers]


def show(agent=None, host=None, every=False, as_json=False, out=print, hint=False, data=None):
    """`sandbox-ai login [--status] [AGENT] [--host HOST | --all-hosts] [--json]`: the table (or its JSON); exit
    status 0, 1 when a host named alone did not answer."""
    if every:
        answers = all_hosts()
    elif host not in (None, "", LOCAL):
        answers = [one_host(host)]
    else:
        answers = [{"host": LOCAL, "logins": local_rows(agent), "older": False, "error": None, "code": None}]
    answers = filtered(answers, agent)
    if as_json:
        if every:
            out(json.dumps({"hosts": [{key: answer.get(key) for key in ("host", "older", "error", "code")}
                                      for answer in answers],
                            "logins": [{**r, "host": answer["host"]} for answer in answers
                                       for r in answer.get("logins") or []]}, indent=2))
        else:
            if answers[0].get("error"):
                raise ValueError(f"{one_line(host)}: {answers[0]['error']}")
            out(json.dumps({**(answers[0].get("data") or data or {}), "logins": answers[0]["logins"],
                            **({"host": host, "older": answers[0]["older"]} if host not in (None, "", LOCAL)
                               else {})}, indent=2))
        return 0
    lines(answers, host_column=every, out=out, hint=hint)
    shadows_offered(answers)
    return 1 if not every and answers[0].get("error") else 0


def shadows_offered(answers, terminal=None, give=None):
    """On a terminal: for each session whose HOME sets a variable that wins over its login file (a token in its
    ~/.claude/settings.json "env", an rc file's export), its removal asked once ([y/N]) and done in place - `login
    give NAME claude --unshadow` (there, for another host's), which then asks for its agent's restart. The names of
    the sessions done."""
    fixes = launcher().FIXES
    if not (fixes.on_terminal() if terminal is None else terminal):
        return []
    done = []
    for answer in answers:
        for entry in answer.get("logins") or []:
            shadows = entry.get("shadows") or []
            if entry.get("where") != "session" or not shadows or not isinstance(entry.get("name"), str) \
                    or not logins().NAME.fullmatch(entry["name"]):
                continue  # (a name another host says that is no start's - "--yes", "-x": never a word of the give, R4)
            name, host = entry["name"], answer.get("host") or LOCAL
            words = [name, "claude", "--unshadow", *([f"--host={host}"] if host != LOCAL else [])]
            try:  # (it names what wins, asks [y/N], takes it out, asks for the agent's restart)
                if (give or logins().cli_give)(words) == 0:
                    done.append(name)
            except (OSError, ValueError) as exc:
                print(f"sandbox-ai login: {one_line(exc)}", file=sys.stderr)
    return done
