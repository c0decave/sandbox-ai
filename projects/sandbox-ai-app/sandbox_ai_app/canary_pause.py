"""A start a canary paused: known, said, and resumed only after a question of its own (0.2.87).

A canary that fires pauses its sandbox. The lists say whose pause it is - `paused_by` "canary", or `canary` true;
the field is new, so it is read tolerantly (by_canary) - and sandbox-ai refuses the plain resume of such a start
(`canary-paused`: refused). Here: the row's state says it (title), and every Resume - the Sessions page's, several
at once, a tab's menu, a greyed button's "resume it first", a live action's - goes through resume(): one
confirmation that names the canary (canary-resume, as the Activity page's Canaries tab asks), then `sandbox-ai
canaries resume -- RUN` on the start's host. Never the plain resume: a start whose entry said nothing and whose
plain resume the launcher refuses for a canary is asked about the same way.
"""
from __future__ import annotations

import contextlib
import json
import re
import time

from . import backend
from .files import printable, printable_text
from .i18n import tr

LOCAL = "local"
CODE = "canary-paused"
MET = {}  # {(host, name): what the canary met, as the list said it}
SEEN = {}  # {(host, name): run} of the starts last listed as paused by a canary (note: every entry read)
NAMED = re.compile(r"canaries resume (?:-- )?([A-Za-z0-9][A-Za-z0-9._-]*)")
# sandbox-ai's refusal in words (fixes.canary_refusal): "NAME is paused by a canary (a planted credential was read or
# sent: WHAT): to resume it is your answer alone ..."
# - or, of a start that was stopped (or ended, or was copied) with the canary unanswered - only its mark is left
# (fixes.canary_state): "NAME was paused by a canary (...): to start it again | copy it (...) | move it (...) is your
# answer alone ...; or answer the canary first with: sandbox-ai canaries resume NAME (remove it instead: ...)".
SAID = re.compile(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9][A-Za-z0-9_.-]{0,127}) (?:is|was) paused by a canary"
                  r"(?: \((?:a planted credential was read or sent)?(?:: )?([^\n]{0,300}?)\)(?=: |\.|$|\n))?")
WAS = re.compile(r" was paused by a canary")
# a copy or move relayed from a host (session_state): "answer the canary there: sandbox-ai hosts run HOST -- canaries
# resume NAME" - the host whose answer it is
THERE = re.compile(r"sandbox-ai hosts run ([A-Za-z0-9][A-Za-z0-9_.-]{0,63}) -- canaries resume ")
# an import, a copy or a move that kept a marked session and did not start it (transfer_canary.line, not_started)
KEPT_MARKED = re.compile(r"a canary had paused it(?: \([^\n]*?\))?: it is kept stopped and starts only after your "
                         r"answer(?:: sandbox-ai [^\n;]*)?")
STOPPED = set()  # {(host, name)} of the starts last listed as stopped (or orphaned) with a canary's mark
ANSWERED = {}  # {(host, name): time.monotonic()} of a yes just given: a refusal right after it is shown, not asked again


def background(*args, **kwargs):
    from .widgets import background as run
    return run(*args, **kwargs)


def _canary(value):
    """Whether VALUE (a `paused_by`, in whatever shape) names a canary."""
    if isinstance(value, str):
        return value.strip().lower() == "canary"
    if isinstance(value, dict):
        return any(_canary(value.get(key)) for key in ("kind", "by", "type", "reason"))
    if isinstance(value, (list, tuple)):
        return any(_canary(item) for item in value)
    return False


def record_of(thing):
    record = thing if isinstance(thing, dict) else getattr(thing, "record", None)
    return record if isinstance(record, dict) else {}


def state_of(thing):
    return record_of(thing).get("state") if isinstance(thing, dict) else getattr(thing, "state", None)


def marked(thing):
    """Whether THING is a start that does not run - stopped, or orphaned - and carries a canary's mark: a canary had
    paused it and the human has not answered yet (`sandbox-ai list --json`: state "stopped", paused_by "canary"; the
    durable mark canary-mark in its directory). Starting it again, or copying it, is the canary's question first."""
    return state_of(thing) in ("stopped", "orphaned") and by_canary(thing, ("stopped", "orphaned"))


def by_canary(thing, states=(None, "paused")):
    """Whether THING (a backend.Instance, or an entry of a list) is paused by a canary."""
    record = record_of(thing)
    state = state_of(thing)
    if not record or state not in states:
        return False
    pause = record.get("pause")
    if _canary(record.get("paused_by")) or (isinstance(pause, dict) and _canary(pause)):
        return True
    canary = record.get("canary")
    return canary is True or record.get("canary_paused") is True or \
        (isinstance(canary, (str, dict)) and bool(canary))


def what(thing):
    """The canary the entry names (its path, else its id) for the question, or ""."""
    record = record_of(thing)
    for value in (record.get("canary"), record.get("paused_by"), record.get("pause")):
        if isinstance(value, dict):
            for key in ("sandbox_path", "path", "id", "name", "canary"):
                if isinstance(value.get(key), str) and value[key].strip():
                    return printable(value[key].strip())[:160]
        if value is record.get("canary") and isinstance(value, str) and value.strip():
            return printable(value.strip())[:160]
    return ""


def title(thing, shown):
    """SHOWN (the state's word) for THING's row: whose pause it is."""
    if marked(thing):
        return tr("stopped; a canary had paused it")
    return tr("paused by a canary") if by_canary(thing) else shown


def note(instance):
    """An entry was read (backend.Instance): what it says about its pause is what holds now."""
    key = (getattr(instance, "host", LOCAL) or LOCAL, getattr(instance, "name", None))
    if getattr(instance, "kind", None) not in ("session", "run") or str(getattr(instance, "key", "")).startswith(
            "ended:"):
        return
    STOPPED.discard(key)
    if by_canary(instance):
        SEEN[key], MET[key] = getattr(instance, "run", None) or key[1], what(instance)
    elif marked(instance):  # (it does not run: the answer is given for the start by its name)
        SEEN[key], MET[key] = key[1], what(instance)
        STOPPED.add(key)
    else:
        SEEN.pop(key, None)
        MET.pop(key, None)


def known(host, name):
    """The run to resume of the start NAME on HOST when it was last listed as paused by a canary, else None."""
    return SEEN.get((host or LOCAL, name))


def refused(result=None, error=None):
    """Whether RESULT ((status, out, err)) or ERROR is sandbox-ai's refusal of a plain resume: a canary paused it."""
    if error is not None:
        return getattr(error, "code", None) == CODE or CODE in str(error)
    if not (isinstance(result, tuple) and len(result) == 3) or result[0] == 0:
        return False
    out, err = str(result[1] or ""), str(result[2] or "")
    with contextlib.suppress(ValueError, RecursionError):
        data = json.loads(out) if out.strip().startswith("{") else None
        if isinstance(data, dict) and data.get("code") == CODE:
            return True
    return CODE in out or CODE in err or said(out + "\n" + err) is not None


def said(text):
    """(start, what the canary met) of sandbox-ai's refusal in TEXT - its words, or its --json line - else None."""
    text = str(text or "")
    for line in text.splitlines():
        if line.strip().startswith("{") and CODE in line:
            with contextlib.suppress(ValueError, RecursionError):
                data = json.loads(line)
                name = data.get("resume") or data.get("name") or data.get("start")
                found = SAID.search(str(data.get("refused") or data.get("error") or ""))
                name = name if isinstance(name, str) and backend.valid_run(name) else found.group(1) if found else None
                if data.get("code") == CODE and name:
                    return name, printable_text(str(data.get("canary") or (found.group(2) if found else "") or ""))[:300]
    found = SAID.search(text)
    if found and backend.valid_run(found.group(1)):
        return found.group(1), printable_text(found.group(2) or "")[:300]
    # (a caller that kept only the end of what sandbox-ai said: the refusal's last words still name the start)
    found = NAMED.search(text) if "your answer alone" in text or "by a canary" in text else None
    if found and backend.valid_run(found.group(1)):
        return found.group(1), ""
    return None


TAIL = re.compile(r":? ?to [a-z][^\n]{0,200}? is your answer alone[^\n]*?"
                  r"(?:\((?:end|remove) it instead: sandbox-ai (?:stop|delete) [^)\n]*\)|$)"
                  r"|[;,:]? ?(?:or )?(?:continue it|answer the canary) first with: sandbox-ai canaries resume "
                  r"(?:-- )?[^\s()]+(?: \((?:end|remove) it instead: sandbox-ai (?:stop|delete) [^)\n]*\))?"
                  r"|\n? *answer the canary there: sandbox-ai hosts run [^\n]*"
                  r"|(?<=only after your answer): sandbox-ai [^\n;]*", re.M)


def shown(text):
    """TEXT without what sandbox-ai's refusal says to type - "to resume it is your answer alone … sandbox-ai
    canaries resume NAME (end it instead: sandbox-ai stop NAME)": a status line says whose pause it is and has the
    canary's question on its button (widgets.NoticeLabel), never a command with nothing to press (audit r6 F16)."""
    text = str(text or "")
    if said(text) is None and KEPT_MARKED.search(text) is None:
        return text
    return TAIL.sub("", text).rstrip()


def stopped(host, name, text=""):
    """Whether the start NAME on HOST does not run (it was stopped, it ended, it is a copy) and only carries the
    canary's mark - as last listed, or as the refusal TEXT says it ("was paused by a canary"): the answer then
    starts nothing by itself, it takes the mark off."""
    return (host or LOCAL, name) in STOPPED or WAS.search(str(text or "")) is not None


def host_said(text):
    """The host a relayed refusal names as the one whose answer it is ("answer the canary there: sandbox-ai hosts
    run HOST -- canaries resume NAME"), or None."""
    found = THERE.search(str(text or ""))
    return found.group(1) if found else None


def kept_marked(text):
    """Whether TEXT (what an import, a copy or a move said) says the session it kept carries a canary's mark and
    was not started (transfer_canary.line)."""
    return KEPT_MARKED.search(str(text or "")) is not None


def answered(host, name):
    """Whether the canary's question for NAME on HOST was answered with yes just now (30 s): not asked again."""
    return time.monotonic() - ANSWERED.get((host or LOCAL, name), -1e9) < 30


def question(parent, text, then=None, ran_on=None, sai=None):
    """What asks the canary's question for the refusal TEXT (said(TEXT)): a callable without arguments - on yes
    `sandbox-ai canaries resume NAME` on the host whose answer it is (the one a relayed refusal names, else RAN_ON,
    else PARENT's), then THEN() - or None (no such refusal, or no sandbox-ai to ask). A start that does not run
    ("was paused"): the question says so, and its yes only takes the mark off before THEN."""
    found = said(text)
    if found is None:
        return None
    from . import unlock_offer
    sai = sai or unlock_offer.sai_of(parent)
    if sai is None:
        return None
    host = host_said(text) or ran_on or unlock_offer.host_of(parent, text) or LOCAL

    def ask():
        if stopped(host, found[0], text):
            STOPPED.add((host, found[0]))
        return answer(parent, sai, host, found[0], then, found[1],
                      run=found[0] if (host, found[0]) in STOPPED else None)
    ask.host, ask.name = host, found[0]
    return ask


def at_once(parent, text, then=None, ran_on=None):
    """A warning whose TEXT is sandbox-ai's refusal for a canary's pause - whatever was asked for: a resume, a
    restart, an attach, a live change, a copy, a move, a duplicate, an export - is the canary's question in its
    place (widgets.inform): default No; on yes `sandbox-ai canaries resume NAME` on the host the command ran on,
    then THEN (what failed, once more). A no leaves it paused. True when it is asked; False: no such refusal, or it
    was answered with yes just now and is refused again (shown then - never a loop of questions)."""
    ask = question(parent, text, then, ran_on)
    if ask is None or answered(ask.host, ask.name):
        return False
    from PySide6.QtCore import QTimer
    QTimer.singleShot(0, ask)
    return True


def answer(page, sai, host, name, then=None, what="", run=None, declined=None):
    """The canary's question for the start NAME on HOST; on yes it is resumed there (canaries resume) and THEN()
    runs; not resumed: said. DECLINED(): the answer was No, or it could not be resumed. True when asked."""
    from . import widgets

    def done(result, error):
        status, out, err = result if error is None else (1, "", printable_text(error))
        if status != 0:
            widgets.warn(page, tr("Resume"), tr("{start} was not resumed.", start=printable(name)) + "\n"
                         + "\n".join(part.strip() for part in (err, out) if part.strip())[-1500:], modal=False)
            if declined is not None:
                declined()
            return
        SEEN.pop((host or LOCAL, name), None)  # (resumed: no pause of a canary's until a list says otherwise)
        STOPPED.discard((host or LOCAL, name))
        if then is not None:
            then()
    return resume(page, sai, host, name, run or known(host, name) or name, done, canary=what, declined=declined)


def first(page, sai, entries, go, refused=False):
    """ENTRIES ([{"name", "host"}]: starts about to be restarted where they run - after an update): each one last
    listed as paused by a canary (REFUSED: each one - sandbox-ai just refused them for a canary) is asked about
    first, one after the other, with the canary's own question; Yes: resumed on its host (`canaries resume`), No: it
    is left out and stays paused. Then GO(the entries to restart, the entries left paused). Never a restart sent to
    a start known as paused by a canary (audit r6 F6: `resume --restart` went out and the raw refusal came back)."""
    todo = [entry for entry in entries if entry.get("kind") != "mcp" and (
        refused or known(entry.get("host") or LOCAL, entry["name"]))]
    going, left = [entry for entry in entries if not any(entry is one for one in todo)], []

    def step():
        if not todo:
            go(going, left)
            return
        entry = todo.pop(0)

        def no():
            left.append(entry)
            step()
        if not answer(page, sai, entry.get("host") or LOCAL, entry["name"], lambda: (going.append(entry), step()),
                      what=(said(str(entry.get("said") or "")) or ("", ""))[1], declined=no):
            no()  # (no valid run to resume: nothing asked - it stays as it is)
    step()


def instead(page, sai, host, name, go):
    """What stands in for a restart's or a resume's usual question when NAME on HOST was last listed as paused by
    a canary: the canary's own question, then GO(). False: no canary paused it (the usual question is asked)."""
    if not known(host or LOCAL, name):
        return False
    return answer(page, sai, host or LOCAL, name, go)


def run_in(result, error, fallback):
    """The run the refusal names for `canaries resume`, else FALLBACK."""
    said = str(error) if error is not None else "\n".join(str(part or "") for part in (result or ())[1:3])
    with contextlib.suppress(ValueError, RecursionError, AttributeError):
        data = json.loads(said.strip().splitlines()[0]) if said.strip().startswith("{") else None
        if isinstance(data, dict) and isinstance(data.get("run"), str) and backend.valid_run(data["run"]):
            return data["run"]
    found = NAMED.search(said)
    return found.group(1) if found and backend.valid_run(found.group(1)) else fallback


def resume(page, sai, host, name, run, done, canary="", source=None, declined=None):
    """The start NAME on HOST, paused by a canary: asked once - the question names the canary - then `sandbox-ai
    canaries resume -- RUN` there in the background and DONE(result, error). True when asked (also: declined)."""
    from . import widgets
    host, run = host or LOCAL, run or name
    if not backend.valid_run(run or ""):
        return False
    place = tr("on this machine") if host == LOCAL else tr("on {host}", host=printable(host))
    was = (host, name) in STOPPED
    text = tr("A canary had paused {start} {place} before it stopped: something there opened a decoy or sent a "
              "token away. Look at the canary log first; after a yes it starts, or is copied, with what it holds.",
              start=printable(name), place=place) if was else \
        tr("A canary paused {start} {place}: something there opened a decoy or sent a token away. Look at the "
           "canary log first; resumed, the sandbox goes on with what it holds.", start=printable(name), place=place)
    canary = canary or MET.get((host, name), "")
    if canary:
        text += "\n" + tr("Canary: {canary}", canary=printable_text(canary))
    if not widgets.ask_first(page, "canary-resume", tr("A canary's pause") if was else tr("Resume"), text,
                             tr("Yes, go on") if was else tr("Resume"), reject=tr("No")):
        if declined is not None:
            declined()
        return True  # (No, the default: it stays paused)
    ANSWERED[(host, name)] = time.monotonic()
    background(lambda: sai.canary_resume(host, run), owner=page, work=True, source=source, timeout=300, done=done)
    return True
