"""What a live action on a running sandbox lacks, fixed from here (direct-fix round 0.2.87, audit G1).

A live action - an MCP server, toolchain, workspace, device, kit or plugin given to a running sandbox - that is refused
says why in a structure (sandbox-ai's --json: backend.live_refused): what fixes it (the plan's items: a server or
toolchain to add, another version to detach, a plugin's hooks to review), a paused start to resume first, or the
restart that gives it. Here it is asked once - error first, then what is done where - and done on the session's host:
sandbox-ai's own fixes in the background, one that talks to you (a review, a value) or needs root (sudo asks for the
password) in a terminal tab there; then the action again. A restart is the one restart question (restart_question).
Never only the lines to copy.
"""
from __future__ import annotations

import re

from . import applog, backend
from .files import printable, printable_text
from .i18n import tr
from .widgets import background, choose, warn

LOCAL = "local"


def refusal(result=None, error=None):
    """The structured refusal of a live action - ERROR when it is one (backend.AgentsRefused of live_refused), else
    the one RESULT's (status, out, err) carries - or None (done, or an older sandbox-ai's text: said as before)."""
    if error is not None:
        return error if isinstance(error, backend.AgentsRefused) and getattr(error, "code", None) in \
            backend.LIVE_CODES else None
    if isinstance(result, tuple) and len(result) == 3:
        return backend.live_refused(*result)
    return None


def place(host):
    return tr("on this machine") if host == LOCAL else tr("on {host}", host=printable(host))


def handled(page, sai, host, refused, again, title, start=None):
    """Offer what fixes the live action's REFUSED (refusal()) on HOST, asked once in PAGE; on yes done there and
    AGAIN() called (the action once more). START: the session's name where the refusal names none. True when it
    was dealt with here (asked: done, or declined - nothing more to say), False when nothing here fixes it (the
    caller says the refusal as before)."""
    if refused is None:
        return False
    code = getattr(refused, "code", None)
    if code == "canary-paused":  # a canary paused it: its own question, then `canaries resume` there and AGAIN
        from . import canary_pause
        found = canary_pause.said(str(refused))
        name = getattr(refused, "resume", None) or (found[0] if found else None) or start
        if name and canary_pause.stopped(host, name, str(refused)):
            canary_pause.STOPPED.add((host or LOCAL, name))
        return bool(name) and canary_pause.answer(page, sai, host, name, again,
                                                  getattr(refused, "canary", "") or (found[1] if found else ""))
    if code == "paused" and (refused.resume or start):
        return resume_then(page, sai, host, refused.resume or start, again, title, str(refused))
    if code == "restart" and refused.restart:
        from . import restart_question
        words = refused.restart
        name = restart_question.name_of(words, start)
        if restart_question.checked_words(name, words) is None:
            return False
        restart_question.offer_restart(page, sai, host, name, words, why=str(refused), title=title)
        return True
    if code == "fixes":
        return offer(page, sai, host, str(refused), list(refused.fixes), again, title)
    return False


def runnable(item):
    """ITEM (checked_fix_plan's) as what is done from here: "own" (sandbox-ai's, in the background), "terminal"
    (sandbox-ai's that talks to you, in a terminal tab), "root" (root's commands, in a terminal tab where sudo asks),
    or None (yours to do: said)."""
    if item.get("options"):
        return None
    if item["verdict"] == "offered":
        return "terminal" if item.get("terminal") else "own"
    if item["verdict"] == "manual" and backend.root_fix_commands(item):
        return "root"
    return None


def line_of(item):
    """One fix in a line: what is missing, what is done, and its marks (unsigned, security, in a terminal)."""
    text = f"{printable(item['missing'])} → {printable(item['title'])}"
    if item.get("command"):
        text += f" ({printable(item['command'])})"
    if item.get("unsigned"):
        text += " - " + tr("UNSIGNED")
    if item.get("security"):
        text += " - " + tr("security: {text}", text=printable(item["security"]))
    if item.get("terms"):
        text += " - " + tr("accepts the license: {terms}", terms=printable(item["terms"]))
    if runnable(item) == "root":
        text += " - " + tr("in a terminal there: sudo asks for the password")
    elif runnable(item) == "terminal":
        text += " - " + tr("in a terminal there")
    return text


def offer(page, sai, host, said, fixes, again, title):
    """FIXES of the refusal SAID on HOST: the answers of one question chosen (an MCP server in two catalogs: which
    one), then everything asked once (error first) and done; AGAIN() at the end. True when asked (False: none of
    them can be done from here)."""
    doable = [item for item in fixes if runnable(item) and (item.get("needed") is not False
                                                            or runnable(item) == "root")]
    if not doable:
        return False
    chosen, seen = [], set()
    for item in doable:
        choice = item.get("choice") if item["verdict"] == "offered" else ""
        if not choice:
            chosen.append(item)
            continue
        if choice in seen:
            continue
        seen.add(choice)
        answers = [other for other in doable if other.get("choice") == choice and other["verdict"] == "offered"]
        if len(answers) == 1:
            chosen.append(answers[0])
            continue
        answer = choose(page, title, printable_text(said) + "\n\n" + tr("{missing}: which one?",
                                                                     missing=printable(answers[0]["missing"])),
                        [(other["id"], printable(other["title"])[:90]) for other in answers])
        if answer is None:
            return True
        chosen.append(next(other for other in answers if other["id"] == answer))
    others = [item for item in fixes if item not in doable and item["verdict"] != "offered"]
    listed = "\n".join(f"{number}. {line_of(item)}" for number, item in enumerate(chosen, 1))
    text = printable_text(said) + "\n\n" + tr("What fixes it {place}:", place=place(host)) + "\n" + listed
    if others:
        text += "\n" + "\n".join(tr("not done from here: {what}", what=f"{printable(item['missing'])} - "
                                                                      f"{printable(item.get('why') or '')}")
                                 for item in others)
    text += "\n\n" + tr("Do it now, then go on?")
    # (one question; Cancel its default - what is unsigned or security-relevant is named in its line)
    if choose(page, title, text, [("do", tr("Fix it and go on"))]) != "do":
        applog.log("INFO", "live", f"{printable(title)}: what fixes it on {printable(host)} was declined")
        return True
    for item in chosen:  # (a license accepted for you: asked on its own, never in the one question - fixes.py terms)
        if item.get("terms") and choose(page, title, tr("{what} accepts the license {terms} for you. Accept it?",
                                                        what=printable(item["title"]), terms=printable(item["terms"])),
                                        [("do", tr("Accept and go on"))]) != "do":
            return True
    run(page, sai, host, chosen, again, title)
    return True


def run(page, sai, host, items, again, title):
    """ITEMS done on HOST in their order - sandbox-ai's own in the background, then each that needs a terminal in a
    tab there - and AGAIN() when every one ended well; a failure is said first, with what it printed."""
    own = [item for item in items if runnable(item) == "own"]
    rest = [item for item in items if runnable(item) in ("terminal", "root")]

    def work():
        for item in own:
            for command in item["commands"]:
                status, out, err = sai.host_run(host, *command[1:], timeout=3600)
                applog.log("INFO" if status == 0 else "ERROR", "live", f"{printable(title)}: {printable(item['id'])} "
                           f"on {printable(host)}: exit {status}")
                if status != 0:
                    return item, status, "\n".join(part.strip() for part in (err, out) if part.strip())
        return None

    def done(failed, error):
        if error is not None or failed is not None:
            item, status, said = failed if failed is not None else ({"missing": title}, 1, printable_text(error))
            warn(page, title, tr("Not fixed: {what}", what=printable(item["missing"])) + "\n"
                 + printable_text(said)[-1500:])
            return
        in_terminals(page, sai, host, rest, again, title)
    if own:
        background(work, owner=page, work=True, timeout=3700, done=done)
    else:
        done(None, None)


def terminal_argv(sai, host, item):
    """The command line of ITEM in a terminal on HOST: sandbox-ai's (there over ssh -tt), or root's (root_terminal)."""
    if runnable(item) == "root":
        return sai.root_terminal(host, backend.root_fix_commands(item))
    words = [word for command in item["commands"][:1] for word in command[1:]]
    return sai.command(*words) if host == LOCAL else sai.host_terminal(host, *words)


def in_terminals(page, sai, host, items, again, title):
    """ITEMS one after the other in terminal tabs on HOST, then AGAIN(); one that ended with an error stops it
    (said)."""
    if not items:
        again()
        return
    item, rest = items[0], items[1:]
    window = page.window() if hasattr(page, "window") else None
    in_terminal = getattr(window, "in_terminal", None)
    try:
        argv = terminal_argv(sai, host, item)
    except (OSError, ValueError) as exc:
        warn(page, title, tr("Not fixed: {what}", what=printable(item["missing"])) + "\n" + printable_text(exc))
        return
    if not callable(in_terminal):
        warn(page, title, tr("Not fixed: {what}", what=printable(item["missing"])) + "\n"
             + tr("No terminal could be opened here."))
        return
    from .session_start import StartTab

    def ended(status, _view):
        if status == 0:
            in_terminals(page, sai, host, rest, again, title)
        else:
            warn(page, title, tr("Not fixed: {what}", what=printable(item["missing"])) + "\n"
                 + tr("exit status {status}", status=status))
    applog.log("INFO", "live", f"{printable(title)}: {printable(item['id'])} in a terminal on {printable(host)}")
    if not in_terminal(argv, f"{title}: {printable(item['title'])[:60]}", embedded=True, ended=StartTab(ended)):
        warn(page, title, tr("Not fixed: {what}", what=printable(item["missing"])) + "\n"
             + tr("No terminal could be opened here."))


# sandbox-ai's refusal of a change to a paused sandbox, in words: fixes.paused_refusal's one text, "NAME is paused:
# resume it first (sandbox-ai resume NAME), then WHAT" (bridges, devices, attach, kits, Tor, secrets, mode: dead-end
# round R08 - only net's "the sandbox is paused: ..." was read before), and net_02 ask's "the sandbox is paused: resume
# it first (sandbox-ai resume NAME), then change it"; the web interface's code start-paused
PAUSED_SAID = re.compile(r"(?:the sandbox|[A-Za-z0-9][A-Za-z0-9_.-]{0,127}) is paused: resume it first \(sandbox-ai "
                         r"resume ([A-Za-z0-9][A-Za-z0-9_.-]{0,127})\)(?:, then [^\n().]{1,80})?")


def paused_at_once(parent, text, then=None, ran_on=None):
    """A warning whose TEXT is sandbox-ai's "the sandbox is paused: resume it first (sandbox-ai resume NAME)" - a
    `net allow`, `net show`, `net revoke` of a paused sandbox - is the resume's question in its place
    (widgets.inform): "Resume NAME on HOST and go on?", resumed on the host the command ran on, then THEN (what
    failed, once more). True when it is asked; False: no such refusal, no sandbox-ai, or nothing to go on with."""
    found = PAUSED_SAID.search(str(text or ""))
    if found is None or then is None:
        return False
    from PySide6.QtCore import QTimer
    from . import unlock_offer
    sai = unlock_offer.sai_of(parent)
    name = found.group(1)
    if sai is None or not backend.valid_run(name):
        return False
    host = ran_on or unlock_offer.host_of(parent, text) or LOCAL
    said = PAUSED_SAID.sub(tr("The sandbox is paused."), str(text)).strip()
    said = "\n".join(line[len("sandbox-ai "):].split(": ", 1)[-1] if line.startswith("sandbox-ai ") else line
                     for line in said.splitlines())
    QTimer.singleShot(0, lambda: resume_then(parent, sai, host, name, then, tr("Resume"), said))
    return True


def continued_failed(page, after, result, error, rerun):
    """What went on after the resume of a start (AFTER: (name, host)) failed - RESULT, ERROR of its background call -
    and nothing showed it: its words first, then that the start was resumed, with Try again (RERUN: the same call
    once more, with its own handler). Words that carry a fix of their own (a locked store, a too-old sandbox-ai, a
    host's SSH failure, the launcher's lines) are the warning with that fix, RERUN after it. Returns at once."""
    from PySide6.QtCore import QTimer
    from . import widgets
    name, host = after
    status, out, err = result if error is None and isinstance(result, tuple) and len(result) == 3 else \
        (1, "", printable_text(error if error is not None else (result or {}).get("error") if isinstance(
            result, dict) else ""))
    words = "\n".join(part.strip() for part in (str(err or ""), str(out or "")) if part.strip())[-1200:] or \
        tr("exit status {status}", status=status)
    words = "\n".join(line[len("sandbox-ai: "):] if line.startswith("sandbox-ai: ") else line
                      for line in words.splitlines())
    title = tr("After the resume of {start}", start=printable(name))
    applog.log("WARNING", "live", f"what went on after the resume of {printable(name)} on {printable(host)} "
                                  f"failed: {applog.redact(words)[:300]}")

    def show():
        if page is not None and not _alive(page):
            return
        if widgets.refusal_said(words):
            widgets.warn(page, title, words, unlock=rerun, unlock_host=host)
            return
        text = printable_text(words) + "\n\n" + tr("{start} was resumed {place}; what was asked for then did not "
                                                    "work.", start=printable(name), place=place(host))
        if widgets.choose(page, title, text, [("again", tr("Try again"))]) == "again" and rerun is not None:
            with again_module().continuing(name, host):
                rerun()
    QTimer.singleShot(0, show)


def again_module():
    from . import again
    return again


def resume_then(page, sai, host, name, again, title, said):
    """The start NAME on HOST is paused (or stopped): asked once, resumed there, then AGAIN() - as what goes on
    after that resume: a call it starts that fails is shown with Try again (continued_failed), never dropped."""
    if not backend.valid_run(name):
        return False
    from . import canary_pause
    again = again_module().after_resume(name, host, again)

    def done(result, error, plain=True):
        status, out, err = result if error is None else (1, "", printable_text(error))
        if plain and canary_pause.refused(result, error):  # (a canary's pause the list did not say: its question)
            canary_pause.resume(page, sai, host, name, canary_pause.run_in(result, error, name),
                                lambda result, error: done(result, error, False))
            return
        if status != 0:
            warn(page, title, tr("{start} was not resumed.", start=printable(name)) + "\n"
                 + "\n".join(part.strip() for part in (err, out) if part.strip())[-1500:])
            return
        again()
    if canary_pause.known(host, name):  # a canary paused it: its own question, never the plain resume
        return canary_pause.resume(page, sai, host, name, canary_pause.known(host, name),
                                   lambda result, error: done(result, error, False))
    text = printable_text(said) + "\n\n" + tr("Resume {start} {place} and go on?", start=printable(name),
                                              place=place(host))
    if choose(page, title, text, [("do", tr("Resume and go on"))]) != "do":
        return True
    background(lambda: sai.host_run(host, "resume", name, timeout=180), owner=page, work=True, timeout=300,
               done=done)
    return True


def button_fix(page, sai, host, name, button, why, restart=False):
    """widgets.set_enabled's FIX for BUTTON, which cannot act on the start NAME on HOST for WHY (dead-end audit r2 S9,
    S10: "resume it first", "stop it and start it again" on a greyed button): a click asks once and does it - a
    paused start is resumed there (resume_then), RESTART: the session is restarted as it is (the one restart
    question) - then BUTTON's own action runs. None: NAME is no start to resume."""
    if not backend.valid_run(name or ""):
        return None
    title = str(button.text()).replace("&", "").rstrip("…. ") or tr("Resume")

    def again():
        from .widgets import set_enabled
        try:
            set_enabled(button, True)
            button.click()
        except RuntimeError:  # (the button went with its page meanwhile)
            return
        refresh = getattr(page, "refresh_soon", None)
        if callable(refresh):
            refresh()

    def fix():
        if restart:
            from . import restart_question
            restart_question.restart_now(page, sai, host, name)
        else:
            resume_then(page, sai, host, name, again, title, why)
    return fix


# -- a reason that carries its fix (audit r3 A4, A5: "It is paused: resume it first." with nothing to press) --

class FixText(str):
    """Why something cannot act now, with what fixes it: MAKER(widget, again) gives the callable a click runs
    (widgets.set_enabled takes it as its FIX by itself, a context menu's tuple entry too - fix_for). A plain str
    everywhere else; words put together from it anew lose the fix and are plainly greyed."""
    maker = None


def with_fix(text, maker):
    """TEXT as a FixText with MAKER; TEXT itself when MAKER is None."""
    if maker is None:
        return text
    found = FixText(text)
    found.maker = maker
    return found


def fix_for(widget, why, again=None):
    """The fix WHY carries (with_fix) for WIDGET - a button whose click it replaces, or the page of a menu entry
    whose own action AGAIN is - or None."""
    maker = getattr(why, "maker", None)
    return maker(widget, again) if callable(maker) else None


def _alive(widget):
    try:
        widget.objectName()
    except (AttributeError, RuntimeError):
        return False
    return True


def _title_of(widget):
    from PySide6.QtWidgets import QAbstractButton
    text = str(widget.text()).replace("&", "").rstrip("…. ") if isinstance(widget, QAbstractButton) else ""
    return text or tr("Resume")


def _go_on(widget, again):
    """After the fix: AGAIN(), else WIDGET's own click (a button: enabled for it, its page read again)."""
    from PySide6.QtWidgets import QAbstractButton
    from . import widgets
    if again is not None:
        again()
        return
    if not _alive(widget) or not isinstance(widget, QAbstractButton):
        return
    widgets.set_enabled(widget, True)
    widget.click()
    read = widgets.page_read(widget)
    if read is not None:
        with again_module().beside():  # (the page's own read: not what was asked for - again.beside)
            read()


def reason(text, host, name, restart=False):
    """TEXT - why something cannot act on the start NAME on HOST now: it is paused, or (RESTART) it runs without its
    terminal or its agent ended - with its fix: asked once, resumed there (resume_then) or restarted as it is (the one
    restart question), then the action itself. TEXT alone when NAME is no start."""
    if not backend.valid_run(name or ""):
        return text
    host = host or LOCAL

    def maker(widget, again=None):
        def fix():
            from . import unlock_offer
            sai = unlock_offer.sai_of(widget)
            if sai is None or not _alive(widget):
                return
            if restart:
                from . import restart_question
                restart_question.restart_now(widget, sai, host, name)
            else:
                resume_then(widget, sai, host, name, lambda: _go_on(widget, again), _title_of(widget), str(text))
        return fix
    return with_fix(text, maker)


WAIT_STEP, WAIT_SECONDS = 500, 180  # ms between two looks, seconds at most, for a start to run after its resume


def wait_then(widget, ready, then, seconds=None, late=None):
    """THEN() once READY() says so, looked at every WAIT_STEP ms for SECONDS at most (a start that was resumed: it
    runs a moment later); nothing once WIDGET is gone; LATE() when the time is over."""
    from PySide6.QtCore import QTimer
    left = [int((WAIT_SECONDS if seconds is None else seconds) * 1000 / WAIT_STEP)]

    def look():
        if not _alive(widget):
            return
        try:
            done = bool(ready())
        except Exception as _exc:  # noqa: BLE001 - not known yet: looked at again
            applog.swallowed("live", "wait_then: not known yet", _exc)
            done = False
        if done:
            then()
        elif left[0] > 0:
            left[0] -= 1
            QTimer.singleShot(WAIT_STEP, look)
        elif late is not None:
            late()
    look()


def stopped_reason(text, name, host, resume, ready):
    """TEXT - why something cannot act on the kept start NAME on HOST: it does not run - with its fix: asked once,
    RESUME() (the page's own resume: its HOME's review, what its start lacks, its terminal), and once READY() says it
    runs (wait_then) the action itself. TEXT alone when NAME is no start."""
    if not backend.valid_run(name or ""):
        return text

    def maker(widget, again=None):
        def fix():
            from . import widgets
            words = printable_text(str(text)) + "\n\n" + tr("Resume {start} {place} and go on?",
                                                            start=printable(name), place=place(host or LOCAL))
            if widgets.choose(widget, _title_of(widget), words, [("do", tr("Resume and go on"))]) != "do":
                return
            resume()
            wait_then(widget, ready, again_module().after_resume(name, host or LOCAL,
                                                                 lambda: _go_on(widget, again)))
        return fix
    return with_fix(text, maker)
