#!/usr/bin/env python3
"""Terms a catalog server's license makes you accept: CodeQL, which GitHub does not let anyone distribute.

A catalog entry may carry "terms":

  {"build_only": true,            no image of it is published (the license forbids distributing the software): it is
                                  built on your machine (sandbox-ai mcp add NAME --build) or not at all
   "name": "GitHub CodeQL Terms and Conditions", "url": "https://...",   the license and where its full text is
   "file": "servers/codeql/LICENSES/...",                                 the same text in the server's source
   "summary": "the key sentences",
   "accept_env": "CODEQL_TERMS_ACCEPTED", "accept_value": "1"}            the variable the server wants to see

Nothing of such a server is built or added before you accepted - once, per user, not per start:

  --accept-terms              (sandbox-ai mcp add NAME --build) you have read them
  --env NAME=1                the server's own variable, given by you: the same acceptance
  on a terminal               the terms are shown and asked (No is the default)
  the app                     the Board, the MCP page, a preset and Fix all show them with Accept / Cancel

Your acceptance is kept in ~/.config/sandbox-ai/mcp-terms.json (XDG_CONFIG_HOME): the license's address, its name, the
servers it was accepted for, when, how, and the SHA-256 of the summary you saw - a catalog that changes the summary
asks again. Delete the entry (or the file) to take it back. A server added after it is given the variable the entry
names (CODEQL_TERMS_ACCEPTED=1), as if you had passed --env.

Standard library only.
"""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

FILE = "mcp-terms.json"
FIELD_LIMITS = {"name": 120, "url": 300, "file": 300, "summary": 1500}
ENV_VARIABLE = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
ACCEPT_VALUE = re.compile(r"[A-Za-z0-9._-]{1,32}")
HOW = ("--accept-terms", "--env", "asked", "the app")


def one_line(text, limit):
    """TEXT as one printable line of at most LIMIT characters (a catalog may be unsigned: no control character)."""
    return "".join(ch if ch.isprintable() else " " for ch in " ".join(str(text).split()))[:limit]


def checked(entry):
    """The terms of the catalog ENTRY - {"build_only", "name", "url", "file", "summary", "accept_env",
    "accept_value", "summary_sha256"} - or None for an entry without terms. ValueError for terms that are none (a
    catalog's mistake: the entry is then not used - never taken for "no terms")."""
    terms = entry.get("terms") if isinstance(entry, dict) else None
    if terms is None:
        return None
    where = f"{one_line((entry or {}).get('name') or '?', 40)}: its catalog entry's terms"
    if not isinstance(terms, dict):
        raise ValueError(f"{where} are not an object")
    found = {}
    for key, limit in FIELD_LIMITS.items():
        value = terms.get(key)
        if key == "file" and value is None:
            found[key] = ""
            continue
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{where} have no {key}")
        found[key] = one_line(value, limit)
    if not found["url"].startswith("https://") or " " in found["url"]:
        raise ValueError(f"{where}: the address of the license is an https:// address")
    accept_env, accept_value = terms.get("accept_env"), str(terms.get("accept_value", "1"))
    if not isinstance(accept_env, str) or not ENV_VARIABLE.fullmatch(accept_env) or \
            not ACCEPT_VALUE.fullmatch(accept_value):
        raise ValueError(f"{where}: accept_env is a variable's name (CODEQL_TERMS_ACCEPTED), accept_value a plain value")
    found.update(accept_env=accept_env, accept_value=accept_value, build_only=terms.get("build_only") is True,
                 summary_sha256=hashlib.sha256(found["summary"].encode()).hexdigest())
    return found


def terms_file():
    """Where your acceptance is kept (XDG_CONFIG_HOME/sandbox-ai/mcp-terms.json)."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / FILE


def read():
    """{license address: record} you accepted ({} when none or the file is not readable)."""
    try:
        document = json.loads(terms_file().read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    accepted = document.get("accepted") if isinstance(document, dict) else None
    return {key: value for key, value in (accepted or {}).items() if isinstance(key, str) and isinstance(value, dict)} \
        if isinstance(accepted, dict) else {}


def accepted(terms):
    """The record of your acceptance of TERMS (checked) - for these very words of the summary - or None."""
    record = read().get(terms["url"])
    if isinstance(record, dict) and record.get("summary_sha256") == terms["summary_sha256"]:
        return record
    return None


def record(terms, server, how, now=None):
    """Keep that you accepted TERMS for SERVER (HOW: HOW's words): written in one step, 0600, under a lock. Returns the
    record; ValueError when it cannot be kept (said: then it is asked again next time - never silently lost)."""
    path = terms_file()
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(path.with_name(f".{FILE}.lock"), "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            everything = read()
            earlier = everything.get(terms["url"]) if isinstance(everything.get(terms["url"]), dict) else {}
            servers = sorted({*[s for s in earlier.get("servers", []) if isinstance(s, str)], str(server)}) \
                if earlier.get("summary_sha256") == terms["summary_sha256"] else [str(server)]
            made = {"name": terms["name"], "url": terms["url"], "servers": servers, "how": how,
                    "summary_sha256": terms["summary_sha256"],
                    "accepted_at": now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            everything[terms["url"]] = made
            descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{FILE}.")
            try:
                with os.fdopen(descriptor, "w") as handle:
                    json.dump({"version": 1, "accepted": everything}, handle, indent=1, sort_keys=True)
                    handle.write("\n")
                os.chmod(temporary, 0o600)
                os.replace(temporary, path)
            except BaseException:
                with contextlib.suppress(OSError):
                    os.unlink(temporary)
                raise
        return made
    except OSError as exc:
        raise ValueError(f"your acceptance could not be kept in {path}: {exc.strerror or exc}") from None


def given_in(env, terms):
    """True when the --env words ENV (NAME, NAME=VALUE, NAME@SECRET) say the terms' variable and its value."""
    wanted = f"{terms['accept_env']}={terms['accept_value']}"
    return any(str(word) == wanted for word in env or ())


def with_accept(env, terms):
    """ENV (a list of --env words) with the terms' variable at its accepting value: the server refuses to run without
    it, and you accepted. Any other word of that name is replaced."""
    name = terms["accept_env"]
    kept = [word for word in env or () if str(word).partition("=")[0].partition("@")[0] != name]
    return [*kept, f"{name}={terms['accept_value']}"]


def public(terms, server=None):
    """What the listings, `mcp catalog --json` and the build plan say of TERMS (checked): the words, whether you
    accepted them (for these words), when, and where that is kept."""
    if terms is None:
        return None
    done = accepted(terms)
    return {"build_only": terms["build_only"], "name": terms["name"], "url": terms["url"], "file": terms["file"],
            "summary": terms["summary"], "accept_env": terms["accept_env"], "accept_value": terms["accept_value"],
            "accepted": done is not None, "accepted_at": done.get("accepted_at") if done else None,
            "kept_in": str(terms_file())}


def text(terms, server):
    """The terms as they are shown before you accept: the key sentences, where the full text is, how it is accepted."""
    return (f"{server}: {terms['name']}\n{terms['summary']}\n\nThe full text: {terms['url']}"
            + (f" (and {terms['file']} in the server's source)" if terms["file"] else "")
            + f"\nYour acceptance is kept once for your user in {terms_file()}.")


def refusal(terms, server):
    """Why SERVER is not added and what accepts: the flag, the variable, the terminal."""
    return (f"{server} is not added: its license terms are not accepted. {text(terms, server)}\n"
            f"Accept them with --accept-terms (or --env {terms['accept_env']}={terms['accept_value']}), or run the "
            "command on a terminal, where they are shown and asked.")


def gate(terms, server, env=(), accept=False, confirm=None, out=lambda line: None, now=None):
    """How the human accepted TERMS (checked) for SERVER: "earlier" (kept from before), "--env" (the terms' variable
    was given), "--accept-terms" (ACCEPT), or "asked" (CONFIRM(text) said yes: a terminal's question; None: none
    can be asked). ValueError (refusal) when nothing accepted them. A new acceptance is kept (record); one that cannot
    be kept holds for this call and is said."""
    if accepted(terms):
        return "earlier"
    how = "--env" if given_in(env, terms) else "--accept-terms" if accept else \
        "asked" if confirm is not None and confirm(text(terms, server)) else None
    if how is None:
        raise ValueError(refusal(terms, server))
    try:
        record(terms, server, how, now)
        out(f"sandbox-ai mcp: your acceptance of the {terms['name']} is kept in {terms_file()} (once for your user)")
    except ValueError as exc:
        out(f"sandbox-ai mcp: {exc}; it holds for this command and is asked again next time")
    return how


def terminal_question(prompt_text):
    """CONFIRM for a terminal: the terms shown on stderr, "accept them? [y/N]"; False without a terminal."""
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        return False
    print(f"sandbox-ai mcp: {prompt_text}", file=sys.stderr)
    try:
        return input("sandbox-ai mcp: do you accept these terms? [y/N] ").strip().lower() in ("y", "yes", "j", "ja")
    except EOFError:
        return False
