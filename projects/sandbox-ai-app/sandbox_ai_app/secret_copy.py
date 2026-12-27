"""The question before a start on a host whose secret store lacks what the start names (user 2026-12-12: a session
started from the app on another host with --llm NAME ended with "no secret ...": the key was kept on this machine, the
start ran on that host; "wenn das Secret nicht auf dem Host ist, wenn z.B. in der App gestartet wird, dann fragen und
kopieren").

Secrets are per host by design and never move unasked. Before the app starts, resumes or restarts anything on a host -
the Start page, the Board, the Teams page, Sessions' resume and restart, Copy/Move to host - gate() reads, on that
host, which of the secrets the start names (sandbox-ai's credrefs.start_secrets: the --llm server's key and header
secrets, --secret-env, --api-key, --git-token-secret, --mcp-env, the --vpn profile's, --identity's, --publish and
--ssh-key's) the host keeps - names only, never a value - and, for the ones it lacks, which this machine keeps. One
question names them and the host:

  Copy         `sandbox-ai secrets send NAME HOST` for each (the value goes over SSH on standard input), then the start.
               A host whose private files have no primary password, or are locked, asks the secret question there
               (secret_ask: set one, keep it unencrypted, unlock) - the same one every place that keeps a secret asks.
  Start anyway nothing is copied; the host's launcher says what is missing, as before.
  Cancel       nothing is copied, nothing starts.

A secret this machine lacks too is said with where it is kept, and brought right there (direct-fix round 0.2.87; before:
"There, run: sandbox-ai secrets send ..."): Copy it from HOST (`secrets send NAME TARGET` run on the host that keeps it;
not for a start on this machine, which other hosts name by no name the app knows) or Enter it now... (a password field,
kept on the target) - what this machine keeps is copied with it - then the start goes on. A host that does not answer, or whose
sandbox-ai is too old to list what it names, is never a reason to hold the start up: its launcher has the last word."""
from __future__ import annotations

import re
import time

from . import applog, backend, unlock_offer, widgets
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
    """Where a secret NAME that this machine lacks is kept (words): on another host the app knows, or nowhere it knows
    of. The answers bring it (gate: Copy it from HOST, Enter it now...)."""
    others = [printable(other) for other in found.get("elsewhere", {}).get(name, [])]
    if others:
        return tr("{name}: kept on {hosts}.", name=printable(name), hosts=", ".join(others))
    return tr("{name}: kept on no host this machine knows.", name=printable(name))


def sources(host, others, found):
    """The hosts a start on HOST can have the secrets OTHERS (names this machine lacks) sent from, in their order: the
    ones that keep them - never for a start on this machine (another host names this machine by no name the app
    knows)."""
    if host in (None, "", LOCAL):
        return []
    elsewhere = found.get("elsewhere") or {}
    return list(dict.fromkeys(source for name in others for source in elsewhere.get(name, []) if source != host))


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


# The words of a send whose question about the lock was asked and not answered (backend.send_secret, set_secret:
# "... was not sent", "... was not kept (the primary password was not typed)"): not asked a second time.
NOT_TYPED = re.compile(r"was not sent|was not kept")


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


def gate(owner, host, options, then, still=None, runner=None, saved=None, saved_on=None):
    """Before a start of OPTIONS (words) on HOST goes on: what it names that HOST keeps no secret of is asked about
    (question()), copied on Copy, and THEN() runs - the start. SAVED: the name of a kept start on HOST that is resumed
    or restarted: what its saved options name counts too (read there, in the check's thread; OPTIONS are the ones given
    for this resume; SAVED_ON: where it is kept, when not on HOST - a copy or move of a session of this machine).
    True while that is under way (THEN runs later, or never: Cancel);
    False when there is nothing to ask now (the caller goes on itself). OWNER: the page (its sai, its dialogs; it keeps
    the answers for REMEMBER seconds, so the page's next check passes). STILL(): whether the page still shows this
    start (else it is not started). RUNNER: widgets.background, or what a test runs in its place."""
    sai = getattr(owner, "sai", None)
    if not callable(getattr(sai, "start_secret_check", None)):
        return False
    options = [str(word) for word in options]
    if saved is None and not names_something(options):
        return False
    key = (host, tuple(options)) if saved is None else (host, "saved", saved, saved_on, tuple(options))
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
        others = [name for name, _ in found["missing"] if name not in copyable]
        froms = sources(host, others, found)
        # The ones this machine lacks too are brought right there (before: "There, run: sandbox-ai secrets send ..."):
        # sent from the host that keeps them, or typed now - then the start goes on.
        choices = ([("copy", tr("Copy"))] if copyable and not others else []) + \
            [(f"from:{source}", tr("Copy it from {host}", host=printable(source))) for source in froms] + \
            ([("enter", tr("Enter it now…"))] if others else []) + [("anyway", tr("Start anyway"))]
        answer = widgets.choose(owner, title, text, choices)
        applog.log("INFO", "secret_copy", f"the question about the secrets on {host}: {answer or 'cancelled'}")
        if answer is None:
            reading.discard(key)  # (cancelled: nothing starts; the next Start asks again)
        if answer == "anyway":
            proceed("start anyway")
        elif answer in ("copy", "enter") or (answer or "").startswith("from:"):
            source = answer[5:] if answer.startswith("from:") else None
            relayed = [name for name in others if source in (found.get("elsewhere") or {}).get(name, [])]
            typed = {}
            for name in others if answer != "copy" else []:
                if name in relayed:
                    continue
                # (the host's own check said it keeps none of that name: nothing is replaced, so the app's one
                # policy asks nothing - secret-replace, exists False; it would ask if that were not known)
                value = typed_value(name) if widgets.ask_first(owner, "secret-replace", tr("Keep the key"), tr(
                    "A secret {name} is kept already: replace its value? Everything that names it gets the new one.",
                    name=printable(name)), tr("Replace"), detail={"exists": False}) else None
                if value is None:
                    reading.discard(key)  # (not typed: nothing is copied, nothing starts)
                    return
                typed[name] = value

            wanted = [None]  # (the names of this send: None for all, else the ones a locked store did not keep)

            def bring():
                """(its thread) [(name, why not)] of each key brought to HOST; of this send's names only (wanted:
                the ones a locked store did not keep, again after its unlock)."""
                only = wanted[0]
                mine = [name for name in copyable if only is None or name in only]
                outcome = list(sai.copy_secrets(mine, host)) if mine else []
                for name in relayed:
                    if only is None or name in only:
                        outcome.append((name, said_of(sai.relay_secret(source, name, host))))
                for name, value in list(typed.items()):
                    if only is None or name in only:
                        outcome.append((name, said_of(sai.set_secret(name, value, host))))
                return outcome

            def send(only=None):
                count = len(only) if only is not None else len(copyable) + len(relayed) + len(typed)
                wanted[0] = only
                background(bring, owner=owner, work=True, timeout=900,
                           done=lambda outcome, error: copied(outcome, error, send, typed),
                           what=f"bringing {count} secret(s) to {host}")
            send()

    def typed_value(name):
        """The value of NAME typed now (a password field), or None: cancelled, or not one usable line."""
        where = tr("on {host}", host=printable(host)) if host != LOCAL else ""
        while True:
            value = widgets.ask_secret_value(owner, tr("Keep the key"), tr(
                "The value of {name}{where}: it is kept as a secret of sandbox-ai (sandbox-ai secrets set {name}) and put "
                "into the request by the connection proxy; it is never shown or logged.", name=printable(name),
                where=(" " + where) if where else ""), tr("Keep"))
            if not value:
                return None
            if not callable(getattr(sai, "valid_secret", None)) or sai.valid_secret(name, value):
                return value
            widgets.warn(owner, tr("Keep the key"), tr("That is no usable value: one line of printable characters."))

    def copied(outcome, error, again=None, typed=None):
        if error is not None:
            outcome = [(None, printable_text(error))]
        failed = [(name, why) for name, why in outcome or [] if why]
        locked = next((why for name, why in failed if name and unlock_offer.locked(why)), None)
        if locked and again is not None and not NOT_TYPED.search(locked):
            # A store that is locked - the host's, or this machine's - and nobody was asked while the key was sent:
            # the primary password of THAT store, asked at once, then the keys it did not keep again (never "Not
            # copied ... sandbox-ai secrets unlock. Start anyway?": live audit 2026-12-25, R10).
            store = unlock_offer.store_host(locked, host)
            if not backend.SandboxAI.unlocked_recently(store):
                applog.log("INFO", "secret_copy", f"the secrets on {store} are locked: asked, then "
                           f"{len(failed)} key(s) are sent to {host} again")
                unlock_offer.offer(owner, sai, store, lambda: again([name for name, _ in failed if name]))
                reading.discard(key)  # (a question cancelled: the next Start asks again)
                return
        if typed:
            typed.clear()  # (the values typed: gone once they are kept or the copy is given up)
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

    def said_of(result):
        status, out, err = result
        if status == 0:
            return None
        lines = printable_text(f"{err or ''}{out or ''}".strip()).splitlines()
        return re.sub(r"^sandbox-ai secrets:\s*", "", lines[-1] if lines else f"exit status {status}")[:400]

    def read():
        if saved_on is not None:
            return sai.start_secret_check(host, options, saved=saved, saved_on=saved_on)
        return sai.start_secret_check(host, options, saved=saved)
    background(read, owner=owner, timeout=120, done=asked,
               what=f"which secrets the start names that {host} keeps none of")
    return True
