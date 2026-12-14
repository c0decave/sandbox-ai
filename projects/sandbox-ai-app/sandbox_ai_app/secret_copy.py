"""The question before a start on a host whose secret store lacks what the start names (user 2026-12-12: a session
started from the app on another host with --llm NAME ended with "no secret ...": the key was kept on this machine, the
start ran on that host; "wenn das Secret nicht auf dem Host ist, wenn z.B. in der App gestartet wird, dann fragen und
kopieren").

Secrets are per host by design and never move unasked. Before the app starts, resumes or restarts anything on a host -
the Start page, the Board, the Teams page, Sessions' resume and restart - gate() reads, on that host, which of the secrets
the start names (sandbox-ai's credrefs.start_secrets: the --llm server's key and header secrets, --secret-env, --api-key,
--git-token-secret, --mcp-env, the --vpn profile's, --identity's, --publish and --ssh-key's) the host keeps - names only,
never a value - and, for the ones it lacks, which this machine keeps. One question names them and the host:

  Copy         `sandbox-ai secrets send NAME HOST` for each (the value goes over SSH on standard input), then the start.
               A host whose private files have no primary password, or are locked, asks the secret question there
               (secret_ask: set one, keep it unencrypted, unlock) - the same one every place that keeps a secret asks.
  Start anyway nothing is copied; the host's launcher says what is missing, as before.
  Cancel       nothing is copied, nothing starts.

A secret this machine lacks too is said with where it is kept (another host the app knows) and how to bring it (sandbox-ai
secrets send there; there is no way to fetch one from a host to this machine): the answers are Start anyway and Cancel.
A start on this machine that names a secret only a host keeps gets the same words. A host that does not answer, or whose
sandbox-ai is too old to list what it names, is never a reason to hold the start up: its launcher has the last word."""
from __future__ import annotations

import time

from . import applog, widgets
from .files import printable, printable_text
from .i18n import tr

LOCAL = "local"
REMEMBER = 120.0  # seconds an answer holds for the same start (the page runs its checks again after it)
# The options of a start that name a secret, or something that names one (credrefs.SECRET_OPTIONS, LOOKUP_OPTIONS and
# their short forms: a test keeps them the launcher's).
NAMING = frozenset({"--secret-env", "-se", "--api-key", "-ky", "--git-token-secret", "-gk", "--mcp-env", "-mv",
                    "--llm", "-lm", "--vpn", "-vp", "--identity", "-id", "--publish", "-pl", "--ssh-key", "-sy"})


def names_something(options):
    """Whether a start with OPTIONS (words) has an option that names a secret or something that names one."""
    for word in options:
        if word == "--":
            return False
        if isinstance(word, str) and word.partition("=")[0] in NAMING:
            return True
    return False


def place(host):
    return tr("this machine") if host in (None, "", LOCAL) else printable(host)


def listed(rows):
    return "\n".join(f"- {printable(name)}" + (f" ({printable(what)})" if what else "") for name, what in rows)


def advice(host, name, found):
    """How a secret NAME that this machine lacks comes to HOST (words): kept on another host (there: `secrets send`), or
    nowhere this machine knows of."""
    others = [printable(other) for other in found.get("elsewhere", {}).get(name, [])]
    if host == LOCAL:
        if others:
            return tr("{name}: kept on {hosts}. Send it here from there: sandbox-ai secrets send {name} THIS_MACHINE "
                      "(this machine as that host names it), or keep it on the Credentials page.", name=printable(name),
                      hosts=", ".join(others))
        return tr("{name}: kept on no host this machine knows. Keep it on the Credentials page.", name=printable(name))
    if others:
        return tr("{name}: kept on {hosts}. There, run: sandbox-ai secrets send {name} {target} (when that host knows "
                  "{target}), or keep it on this machine first (the Credentials page).", name=printable(name),
                  hosts=", ".join(others), target=printable(host))
    return tr("{name}: kept on no host this machine knows. Keep it on the Credentials page of {target}.",
              name=printable(name), target=printable(host))


def question(found):
    """(title, text, can copy: [names]) of the question FOUND (backend.start_secret_check) asks: the secrets this
    machine can copy, and the ones it cannot (with how to bring them)."""
    host, missing = found.get("host") or LOCAL, found.get("missing") or []
    here = set(found.get("here") or []) if host != LOCAL else set()
    copyable = [(name, what) for name, what in missing if name in here]
    others = [(name, what) for name, what in missing if name not in here]
    parts = []
    if copyable:
        parts.append(tr("{host} keeps none of these secrets that the start uses, and this machine does:\n\n{list}\n\nCopy "
                        "them from this machine to {host}? Each value goes over SSH into {host}'s secret store and stays "
                        "there: whoever controls {host} can use it. A value is never shown or logged.",
                        host=printable(host), list=listed(copyable)))
    if others:
        parts.append((tr("This machine keeps none of these secrets that the start uses:\n\n{list}", list=listed(others))
                      if host == LOCAL else
                      tr("{host} keeps none of these secrets that the start uses, and this machine keeps none either:"
                         "\n\n{list}", host=printable(host), list=listed(others))) + "\n\n" +
                     "\n".join(advice(host, name, found) for name, _ in others))
    title = tr("Copy these keys to {host}?", host=printable(host)) if copyable else \
        tr("Secrets missing on {host}", host=place(host))
    return title, "\n\n".join(parts), [name for name, _ in copyable]


def team_words(options, vpn=None, member_vpn=None, member_options=None):
    """The options of a team start that name a secret or what names one, as words for gate(): its options, the team's
    --vpn profile and each member's, and each member's own --llm server."""
    words = [str(word) for word in options or []]
    for profile in [vpn, *(member_vpn or {}).values()]:
        if isinstance(profile, str) and profile:
            words += ["--vpn", profile]
    for own in (member_options or {}).values():
        if isinstance(own, dict) and isinstance(own.get("--llm"), str) and own["--llm"].strip():
            words += ["--llm", own["--llm"].strip()]
    return words


def gate(owner, host, options, then, still=None, runner=None, saved=None):
    """Before a start of OPTIONS (words) on HOST goes on: what it names that HOST keeps no secret of is asked about
    (question()), copied on Copy, and THEN() runs - the start. SAVED: the name of a kept start on HOST that is resumed
    or restarted: what its saved options name counts too (read there, in the check's thread; OPTIONS are the ones given
    for this resume). True while that is under way (THEN runs later, or never: Cancel);
    False when there is nothing to ask now (the caller goes on itself). OWNER: the page (its sai, its dialogs; it keeps
    the answers for REMEMBER seconds, so the page's next check passes). STILL(): whether the page still shows this
    start (else it is not started). RUNNER: widgets.background, or what a test runs in its place."""
    sai = getattr(owner, "sai", None)
    if not callable(getattr(sai, "start_secret_check", None)):
        return False
    options = [str(word) for word in options]
    if saved is None and not names_something(options):
        return False
    key = (host, tuple(options)) if saved is None else (host, "saved", saved, tuple(options))
    answered = owner.__dict__.setdefault("secrets_answered", {})
    if time.monotonic() - answered.get(key, -REMEMBER) < REMEMBER:
        return False
    reading = owner.__dict__.setdefault("secrets_reading", set())
    if key in reading:
        return True  # (a Start pressed again while it is read: one answer for both)
    reading.add(key)
    background = runner or widgets.background

    def proceed(why):
        reading.discard(key)
        answered[key] = time.monotonic()
        if still is not None and not still():
            applog.log("INFO", "secret_copy", f"{why}: the page shows another start now - this one is not started")
            return
        then()

    def asked(found, error):
        if error is not None:
            applog.log("INFO", "secret_copy", f"what {host} keeps of the secrets the start names could not be read "
                       f"({applog.error_text(error)}): the launcher there checks it at the start")
            proceed("not read")
            return
        if found.get("unlock") in ("cancelled", "failed"):
            reading.discard(key)  # (its secrets stay locked: the start would be refused - it is not made; asked again)
            applog.log("INFO", "secret_copy", f"the secrets on {host} stay locked ({found['unlock']}): the start is not made"
                       + (f": {found.get('unlock_words')}" if found.get("unlock_words") else ""))
            return
        if found.get("unlock") == "unlocked":
            applog.log("INFO", "secret_copy", f"the secrets on {host} are unlocked for the start")
        if not found.get("missing"):
            applog.log("DEBUG", "secret_copy", f"{host}: every secret the start names is there ({len(found.get('names') or [])})")
            proceed("nothing missing")
            return
        title, text, copyable = question(found)
        if not copyable and not found.get("elsewhere"):
            # (kept nowhere that is known: nothing to copy or to say - the launcher's own refusal and its fix, which
            # keeps the key where the human types it, are the way, as before)
            applog.log("INFO", "secret_copy", f"{host} lacks " + ", ".join(printable(n) for n, _ in found["missing"])
                       + ", which no host this machine knows keeps: the launcher says it at the start")
            proceed("kept nowhere")
            return
        applog.log("INFO", "secret_copy", f"{host} lacks {len(found['missing'])} of the {len(found['names'])} secrets the "
                   f"start names ({len(copyable)} can be copied from this machine): " +
                   ", ".join(printable(name) for name, _ in found["missing"]))
        choices = ([("copy", tr("Copy"))] if copyable else []) + [("anyway", tr("Start anyway"))]
        answer = widgets.choose(owner, title, text, choices)
        applog.log("INFO", "secret_copy", f"the question about the secrets on {host}: {answer or 'cancelled'}")
        if answer is None:
            reading.discard(key)  # (cancelled: nothing starts; the next Start asks again)
        if answer == "anyway":
            proceed("start anyway")
        elif answer == "copy":
            background(lambda: sai.copy_secrets(copyable, host), owner=owner, work=True, timeout=900, done=copied,
                       what=f"copying {len(copyable)} secret(s) of this machine to {host}")

    def copied(outcome, error):
        if error is not None:
            outcome = [(None, printable_text(error))]
        failed = [(name, why) for name, why in outcome or [] if why]
        if not failed:
            applog.log("INFO", "secret_copy", f"copied to {host}: {', '.join(printable(n) for n, _ in outcome)}")
            proceed("copied")
            return
        applog.log("WARNING", "secret_copy", f"not copied to {host}: " + "; ".join(
            f"{printable(name)}: {printable_text(why)}" for name, why in failed))
        text = tr("These keys were not copied to {host}:\n\n{list}\n\nStart anyway? The start then says what is missing.",
                  host=printable(host), list="\n".join(f"- {printable(name) if name else ''}: {printable_text(why)}"
                                                      for name, why in failed))
        if widgets.choose(owner, tr("Not copied"), text, [("anyway", tr("Start anyway"))]) == "anyway":
            proceed("start anyway after a failure")
        else:
            reading.discard(key)

    def read():
        return sai.start_secret_check(host, options, saved=saved)
    background(read, owner=owner, timeout=120, done=asked,
               what=f"which secrets the start names that {host} keeps none of")
    return True
