"""The read of `sandbox-ai llm limits [--poll] --json` for usage_view.py: it asks the host (a process, over SSH for
another host), so it runs in a background thread only (tests/test_references.py: a helper module, its slow function
declared in BLOCKING_HELPERS, as tor_read.py). The parsing of what it answers is here too; the words and the bars are
usage_view's."""
from __future__ import annotations

import json
import subprocess

from . import applog
from .files import printable_text
from .i18n import tr

READ_SECONDS = 60       # one read may take that long (SSH)
POLL_SECONDS = 150      # a poll asks the providers over the network (each up to 20 s) and may go through SSH
LIST_SECONDS = 90       # the listing of the host's LLM servers (host_llm_endpoints) may take that long (SSH)
ACCOUNTS = 100          # accounts shown at most (the store keeps no more)


def parse(out):
    """The accounts, the warn share and what is shown of `llm limits --json`'s OUT: {"accounts", "warn", "show" (left
    or used: usage_limits "show", left from a sandbox-ai before 0.2.83) ...}; ValueError when it is no
    such JSON (its text is the reason)."""
    try:
        document = json.loads(out)
    except (ValueError, RecursionError):
        raise ValueError(printable_text(str(out).strip()[-300:]) or tr("no answer")) from None
    if not isinstance(document, dict) or not isinstance(document.get("accounts"), list):
        raise ValueError(tr("not a list of limits"))
    old = not isinstance(document.get("settings"), dict)  # (no settings: a sandbox-ai from before 0.2.82's poll)
    settings = {} if old else document["settings"]
    warn = settings.get("warn")
    poll = [str(n) for n in settings.get("poll") or [] if isinstance(n, str)][:100]
    return {"show": "used" if settings.get("show") == "used" else "left","accounts": [a for a in document["accounts"] if isinstance(a, dict)][:ACCOUNTS],
            "warn": warn if isinstance(warn, int) and not isinstance(warn, bool) and 1 <= warn <= 100 else 80,
            "poll": poll, "allowed": allowed_providers(settings, poll), "old": old}


def allowed_providers(settings, poll=None):
    """What the user allowed to be asked (Settings > Usage limits): the LLM servers in "poll", a plan login with its own
    switch (Claude, Codex) and an admin key (Anthropic, OpenAI) - their names, as the tooltip lists them."""
    names = [printable_text(n) for n in (poll if poll is not None else settings.get("poll") or []) if isinstance(n, str)]
    for group, labels in (("subscription", {"claude": "Claude plan", "codex": "Codex plan"}),
                          ("admin", {"anthropic": "Anthropic admin key", "openai": "OpenAI admin key"})):
        switches = settings.get(group) if isinstance(settings.get(group), dict) else {}
        names += [label for key, label in labels.items() if switches.get(key) is True]
    return names[:100]


def poll_report(err):
    """The lines `llm limits --poll` says on standard error: "openrouter/orr: asked", "anthropic/login: not asked: ..."
    (what the poll did, one per account asked), as text without control characters."""
    return [printable_text(line.strip())[:300] for line in str(err or "").splitlines() if line.strip()][:20]


def read_timeout(servers=False, poll=False):
    """How long one read() may take as a whole: the command (a poll asks the providers) and, with SERVERS, the listing of
    the LLM servers after it - each with its own limit (host_run's, the listing's), the background call's covers both."""
    return (POLL_SECONDS if poll else READ_SECONDS) + (LIST_SECONDS if servers else 0) + 15


def here(sai):
    """(status, out, err) of `sandbox-ai llm limits --json` on this machine, run in this process: sandbox-ai's own
    limits module with the arguments the command takes (limits.show: what `llm limits` does without --poll,
    llm.show_limits) - the same answer without a Python start every minute for the header's indicator (0.07 s of a
    core and 23 MiB each time, also with no account: perf app-start p2). None - the command itself then - with a
    runner of the tests, or a sandbox-ai whose module cannot do it (an older one)."""
    if getattr(sai, "run", None) is not subprocess.run:
        return None
    said = []
    try:
        limits = sai.module("limits")
        status = limits.show(limits.parser().parse_args(["--json"]), out=said.append)
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - the command itself then (and it says what is wrong)
        applog.swallowed("usage_read", "here: the command itself then", exc)
        return None
    if not said or not isinstance(status, int) or isinstance(status, bool):
        return None
    return status, "".join(f"{line}\n" for line in said), ""


def read(sai, host, servers=False, poll=False):
    """(runs in a thread) `sandbox-ai llm limits --json` on HOST, and with SERVERS the LLM servers registered there
    (those that have no limits yet are told how to get some). POLL: `--poll --json`: the providers the user allowed are
    asked first (it takes seconds: the network), "report" is what the poll said of each."""
    result = (here(sai) if host == "local" and not poll else None) or sai.host_run(
        host, "llm", "limits", *(("--poll",) if poll else ()), "--json", timeout=POLL_SECONDS if poll else READ_SECONDS)
    status, out, err = result
    too_old = sai.too_old_text(host, result, ("llm", "limits"))
    if too_old:  # (a host from before the limits: its usage text is not for the human)
        raise ValueError(too_old)
    try:
        found = parse(out)
    except ValueError as exc:
        raise ValueError(str(exc) if not (err or "").strip() else printable_text(err.strip()[-300:])) from None
    if poll:
        found["report"] = poll_report(err)
    if servers:
        try:
            found["servers"] = [e for e in sai.host_llm_endpoints(host) if isinstance(e, dict)][:200]
        except Exception:  # noqa: BLE001 - an older host or a failed listing: the bars do not depend on it
            found["servers"] = []
    return found
