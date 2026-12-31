"""What a start lacks, asked once and made, before a start that is not the Board's or the Launch page's (direct-fix
round 0.2.87, group G2; the user: "Wir wollen immer direkt aus der App eine Lösung haben!").

Resume on the Sessions page (one, another host's, several), Copy/Move of a session to another host (the TARGET's
plan), New from this sandbox, the board import, the team start and the wizard ran the launcher in the background, and a
refusal ended in "What fixes it (copy these lines), then start again". Here each first reads what the start lacks on
its host, as the host's sandbox-ai says it (`AGENT ... --fix-plan`, `resume NAME --fix-plan`: backend.checked_fix_plan),
asks the one question the Board asks (Fix all / Choose… / Cancel, or one per fix: your fix_questions), runs what was
chosen on that host (an older host's update on this machine: prerequisites.host_update_fix), reads the plan again, and
then goes on with the start. What only a terminal can do - root's commands (sudo: a package, catatonit, `modprobe tun`),
a program's own (podman machine start), a fix that asks (a review) - is in the same question and runs in a terminal tab
of the app on that host, as the Board does it (root_fix), then the start goes on (dead-end audit r2 A2: never its
command with "Try anyway"). What nothing here can do (the security mode refuses it, no terminal) is said, and the
start can still be tried; a license is asked on its own, never by Fix all. A host that cannot say (an older
sandbox-ai, no answer): the start goes on as before and says what is wrong itself.

before(parent, sai, targets, then, what)   targets: [(host, read)] - READ() is that host's plan, in the background
ask(parent, place, rows, questions, text)   the one question (Prerequisites.ask_fix_plan asks it the same way)
"""
from __future__ import annotations

from . import applog, said_fix
from .files import printable, printable_text
from .i18n import tr

LOCAL = "local"
ROUNDS = 3  # plans read and fixed before the start goes on (a fix can bring the next need to light: a folder made)


def place_of(host):
    return tr("on this machine") if host in (None, "", LOCAL) else tr("on {host}", host=printable(host))


def ask(parent, place, rows, questions, text, lead="", confirm=None):
    """The keys of ROWS ([(key, what is missing and what is done, unsigned or security-relevant)]) the human wants
    done {PLACE}: QUESTIONS "all" - TEXT ({list}: the rows numbered) with Fix all, Choose… (each one asked then) or
    Cancel; "each" - one question per row (LEAD before the first). What is unsigned or security-relevant is asked on
    its own with No as its default. CONFIRM: widgets.confirm, or the caller's."""
    from .widgets import choose
    if confirm is None:
        from .widgets import confirm
    if questions != "each":
        listed = "\n".join(f"{number}. {printable(text_)}" for number, (_key, text_, _marked) in enumerate(rows, 1))
        answer = choose(parent, tr("What the start lacks"), text.replace("{list}", listed),
                        [("all", tr("Fix all")), ("choose", tr("Choose…"))])
        applog.log("INFO", "fix_step", f"what the start lacks {place} ({len(rows)} items): {answer or 'cancelled'}")
        if answer == "all":
            return {key for key, _text, _marked in rows}
        if answer != "choose":
            return set()
    chosen = set()
    for number, (key, text_, marked) in enumerate(rows, 1):
        title = tr("What the start lacks ({number} of {total})", number=number, total=len(rows))
        asked = (lead if number == 1 else "") + printable(text_) + "\n\n" + tr("Do it now {place}?", place=place)
        if (choose(parent, title, asked, [("do", tr("Do it"))], cancel=tr("Not this one")) == "do") if marked else \
                confirm(parent, title, asked, tr("Do it"), reject=tr("Not this one")):
            chosen.add(key)
    applog.log("INFO", "fix_step", f"what the start lacks {place}: chosen {len(chosen)} of {len(rows)}")
    return chosen


def needed(plan):
    """The fixes of PLAN (checked_fix_plan) the start cannot do without."""
    return [item for item in (plan or {}).get("fixes") or [] if isinstance(item, dict) and item.get("needed")]


def offered(item):
    """A fix the app does on the host: sandbox-ai's own command, no terminal, no change of the start's options."""
    return item.get("verdict") == "offered" and not item.get("terminal") and not item.get("options") and \
        bool(item.get("commands"))


def in_tab(item):
    """A fix only a terminal can do, run in a tab of the app on its host: root's or a program's own commands (manual,
    root_fix.runnable), or sandbox-ai's own that asks there (a review, a value)."""
    from . import root_fix
    if item.get("options") or not item.get("commands"):
        return False
    if item.get("verdict") == "offered":
        return bool(item.get("terminal"))
    return item.get("verdict") == "manual" and root_fix.runnable(item)


def terminal_of(parent):
    """The main window's in_terminal PARENT (a page, or a dialog of it) can run a tab with, or None (a stand-in)."""
    from .update_offer import window_of
    window = window_of(parent) if hasattr(parent, "window") else None
    return window.in_terminal if window is not None else None


def tab_steps(sai, host, item):
    """[argv] of ITEM in terminal tabs on HOST: root's commands in one (sudo asks there), each of sandbox-ai's own in
    its own."""
    if item.get("verdict") != "offered":
        return [sai.host_commands_terminal(host, item["commands"])]
    return [sai.command(*command[1:]) if host in (None, "", LOCAL) else sai.host_terminal(host, *command[1:])
            for command in item["commands"]]


def run_tabs(parent, sai, todo, done):
    """Each of TODO ([(host, item)]) in a terminal tab of the app on its host, one after the other; DONE(None) when
    every one ended well, DONE((item, why)) at the first that did not."""
    in_terminal = terminal_of(parent)
    steps = []
    try:
        for host, item in todo:
            steps += [(host, item, argv) for argv in tab_steps(sai, host, item)]
    except (OSError, ValueError) as exc:
        done((item, applog.error_text(exc)))
        return

    def step(index):
        if index >= len(steps):
            done(None)
            return
        host, item, argv = steps[index]
        told = []

        def ended(status):
            if told:
                return
            told.append(status)
            if status == 0:
                step(index + 1)
            else:
                done((item, tr("exit status {status}", status=status)))
        where = tr("this computer") if host in (None, "", LOCAL) else printable(host)
        applog.log("INFO", "fix_step", f"{printable(item.get('id') or '?')} in a terminal tab on {printable(host)}")
        if in_terminal is None or not in_terminal(
                argv, f"{where}: {printable(item.get('title') or item.get('missing') or '')[:60]}", embedded=True,
                ended=ended):
            if not told:
                told.append(-1)
                done((item, tr("No terminal could be opened here.")))
    step(0)


def not_done_line(item):
    """What is missing and why it is not done here, with its command (to read, never run)."""
    why = item.get("why") or (tr("it asks in a terminal") if item.get("terminal") else
                              tr("it changes the start's options") if item.get("options") else "")
    command = item.get("command") or ""
    return printable(item.get("missing") or item.get("id") or "?") + (f": {printable_text(why)}" if why else "") + \
        (f" ({printable(command)})" if command and item.get("verdict") != "refused" else "")


def fixes_of(sai, host, read):
    """(the plan's needed fixes, None) or ([], why not) - READ() of HOST, in the background; an older host gets the
    update of prerequisites.host_update_fix as its one fix."""
    from .backend import HostTooOld
    try:
        return needed(read()), None
    except HostTooOld as exc:
        if host in (None, "", LOCAL):  # (this machine's own sandbox-ai: the start says what it lacks)
            return [], applog.error_text(exc)
        from .prerequisites import host_update_fix
        return [host_update_fix(host, exc)], None
    except Exception as exc:  # noqa: BLE001 - the start goes on and says what is wrong itself
        applog.swallowed("fix_step", f"the fix plan on {host or LOCAL} could not be read (the start goes on without "
                                     "it)", exc, "INFO")
        return [], applog.error_text(exc)


def run_fixes(sai, chosen):
    """Each of CHOSEN ([(host, item)]) made on its host, its commands in turn (an older host's update on this machine);
    [(host, item, what it said)] of those that failed - a failed fix stops what comes after it on that host."""
    failed, broken = [], set()
    for host, item in chosen:
        if host in broken:
            failed.append((host, item, tr("not tried: an earlier step failed")))
            continue
        for command in item.get("commands") or []:
            where = LOCAL if item.get("here") else host
            status, out, err = sai.host_run(where, *command[1:], timeout=7200)
            applog.log("INFO" if status == 0 else "ERROR", "fix_step",
                       f"sandbox-ai {applog.argv_text(command[1:])} on {printable(where)}: exit {status}\n"
                       + applog.redact(((out or "") + (err or ""))[-4000:]))
            if status != 0:
                # (its own error - standard error, else the end of its output - with its fix block whole after it:
                # never the last 600 characters of both run together, which lost the error and the block behind a
                # long build log; dead-end round R11)
                text = (err or "").strip() or (out or "").strip()
                said = said_fix.inside(text, -600) + said_fix.block_after(text) if text else ""
                failed.append((host, item, said or f"exit status {status}"))
                broken.add(host)
                break
    return failed


def before(parent, sai, targets, then, what, title=None, attempted=None, rounds=ROUNDS, runner=None,
           cancelled=None):
    """THEN once the hosts of TARGETS ([(host, read)]: READ() that host's plan, backend.checked_fix_plan) lack nothing
    the start needs - asked once (ask), made there (run_fixes), the plans read again. WHAT: the start in words for the
    question ("the resume of web"). Declined, or a fix failed: THEN is not called, CANCELLED is (a dialog takes its
    button back). RUNNER: widgets.background, or the caller's (a dialog's tests run it at once)."""
    from .widgets import accept_license, choose, warn
    if runner is None:
        from .widgets import background as runner
    title = title or tr("What the start lacks")
    attempted = set() if attempted is None else attempted
    owner = parent if hasattr(parent, "window") else None

    def stop():
        if cancelled is not None:
            cancelled()

    def anyway(text):
        """TEXT said with "Try anyway" (the start is tried, it says what is wrong itself) and Cancel."""
        if choose(parent, title, text, [("go", tr("Try anyway"))]) == "go":
            then()
        else:
            stop()

    def read_all():
        found = []
        for host, read in targets:
            items, why = fixes_of(sai, host, read)
            if why:
                applog.log("INFO", "fix_step", f"{what}: the plan of {printable(host)} was not read ({why}): "
                                               "the start says what it lacks itself")
            found += [(host, item) for item in items]
        return found

    def answered(found, error):
        if error is not None:
            applog.log("INFO", "fix_step", f"{what}: the plans were not read ({applog.error_text(error)})")
            then()
            return
        seen, unique = set(), []
        for host, item in found or []:
            if (host, item.get("id")) not in seen:
                seen.add((host, item.get("id")))
                unique.append((host, item))
        if not unique:
            then()
            return
        again = [(host, item) for host, item in unique if (host, item.get("id")) in attempted]
        if again or rounds <= 0:  # (made, and still missing: said, never offered twice)
            anyway(tr("Still missing after it was made:") + "\n" + "\n".join(
                f"- {not_done_line(item)}" for _host, item in again or unique))
            return
        tabs = terminal_of(parent) is not None  # (root's and asking fixes: in a terminal tab on the host)

        def ours(item):
            return offered(item) or (tabs and in_tab(item))
        doable = [(host, item) for host, item in unique if ours(item) and not item.get("terms")]
        licensed = [(host, item) for host, item in unique if ours(item) and item.get("terms")]
        rest = [(host, item) for host, item in unique if not ours(item)]
        hosts = list(dict.fromkeys(host for host, _item in unique))
        place = place_of(hosts[0]) if len(hosts) == 1 else tr("on {host}", host=", ".join(map(printable, hosts)))
        lines = "\n".join(f"- {not_done_line(item)}" for _host, item in rest)
        if not doable and not licensed:  # (nothing the app can do: said, and the start can still be tried)
            anyway(tr("This is missing {place} for {what}:", place=place, what=what) + "\n" + lines)
            return
        chosen = set()
        if doable:
            rows = [((host, item["id"]), (f"{printable(host)}: " if len(hosts) > 1 else "") + _fix_text(item)
                     + _tab_mark(item), bool(item.get("unsigned") or item.get("security")))
                    for host, item in doable]
            text = tr("This is missing {place} for {what}:\n\n{list}\n\nDo it now? Then it goes on.",
                      place=place, what=what, list="{list}")  # (the rows: ask)
            if lines:
                text += "\n\n" + tr("Not done for you:") + "\n" + lines
            chosen = ask(parent, place, rows, sai.fix_questions() if hasattr(sai, "fix_questions") else "all", text)
            if not chosen and all(item.get("here") for _host, item in doable) and not licensed:
                then()  # (an older host kept as it is: the start goes on, the launcher there says what it lacks)
                return
            if not chosen:
                stop()
                return
        for host, item in licensed:  # (a license: asked on its own, No first - never by Fix all)
            if accept_license(parent, printable(item.get("missing") or item["id"]), None,
                              printable(item.get("security") or "")):
                chosen.add((host, item["id"]))
        todo = [(host, item) for host, item in doable + licensed if (host, item["id"]) in chosen]
        if not todo:
            stop()
            return
        attempted.update((host, item["id"]) for host, item in todo)
        names = ", ".join(printable(item.get("title") or item["id"]) for _host, item in todo)
        _said(parent, tr("Being made {place}: {names}", place=place, names=names))

        own = [(host, item) for host, item in todo if offered(item)]
        in_tabs = [(host, item) for host, item in todo if not offered(item)]

        def tabbed(failed):
            if failed is not None:
                warn(parent, title, tr("Not made: the start did not go on.") + "\n"
                     + f"- {printable(failed[0].get('missing') or failed[0].get('id') or '?')}: {printable(failed[1])}")
                stop()
                return
            before(parent, sai, targets, then, what, title, attempted, rounds - 1, runner, cancelled)

        def made(failed, error):
            if error is not None or failed:
                text = "\n".join(f"- {not_done_line(item)}: {printable_text(said)}" for _h, item, said in failed or []) \
                    or applog.error_text(error)
                warn(parent, title, tr("Not made: the start did not go on.") + "\n" + text)
                stop()
                return
            run_tabs(parent, sai, in_tabs, tabbed)  # (sandbox-ai's own first, then what a terminal does)
        if not own:
            made(None, None)
            return
        runner(run_fixes, sai, own, owner=owner, work=True, timeout=7200 * max(1, len(own)), done=made,
               what=f"making what {what} lacks: {names}")
    runner(read_all, owner=owner, timeout=300, done=answered, what=f"reading what {what} lacks (--fix-plan)")


def _fix_text(item):
    from .prerequisites import fix_text
    return fix_text(item)


def _tab_mark(item):
    """" - in a terminal there…" for a fix a terminal tab does (live_fixes.line_of's words)."""
    if offered(item):
        return ""
    return " - " + (tr("in a terminal there") if item.get("verdict") == "offered" else
                    tr("in a terminal there: sudo asks for the password"))


def _said(parent, text):
    """TEXT in the window's status line and as a notification (minutes may pass)."""
    applog.log("INFO", "fix_step", text)
    window = parent.window() if hasattr(parent, "window") else None
    for name, call in (("statusBar", lambda bar: bar().showMessage(text, 15000)),
                       ("notify", lambda notify: notify(tr("What the start lacks"), text, level="info"))):
        found = getattr(window, name, None)
        if callable(found):
            try:
                call(found)
            except Exception as _exc:  # noqa: BLE001 - the log has it
                applog.swallowed("fix_step", f"_said: no {name}", _exc)


def offer_images(parent, sai, host, title, text, missing, then, open_images=None, runner=None):
    """A start whose services name images that are none of yours (MISSING: their names, in order; TEXT: what is said):
    the first one added right here - from a registry (images_page.PullDialog, its name filled in), pulled on HOST -
    then THEN (the caller checks again and goes on; the next one is offered then). Or the Images page (OPEN_IMAGES).
    Before, the Launch page and the Board offered only "Open the Images page", and the start was dropped."""
    from .widgets import choose, exec_dropped, warn
    if runner is None:
        from .widgets import background as runner
    image = next((str(name) for name in missing if name), None)
    choices = ([("pull", tr("Add {image} from a registry…", image=printable(image)))] if image else []) + \
        ([("images", tr("Open the Images page"))] if open_images is not None else [])
    answer = choose(parent, title, text, choices, cancel=tr("Close"))
    applog.log("INFO", "fix_step", f"a service's image is none of yours ({printable(image or '?')}): "
                                   f"{answer or 'closed'}")
    if answer == "images":
        open_images()
    if answer != "pull":
        return
    from .images_page import IMAGE_NAME, PullDialog
    dialog = PullDialog(parent, ())
    if IMAGE_NAME.fullmatch(image):
        dialog.name.setText(image)
    dialog.reference.setFocus()
    if not exec_dropped(dialog):
        return
    argv, name = dialog.argv(), dialog.chosen_name()
    _said(parent, tr("Adding the image {name}…", name=printable(name)))

    def pulled(result, error):
        status, out, err = result if error is None else (1, "", applog.error_text(error))
        if status != 0:
            warn(parent, title, tr("sandbox-ai did not add the image {name}.", name=printable(name)),
                 details=printable_text(((err or "") + (out or "")).strip()[-3000:]))
            return
        _said(parent, tr("{name} is added, pinned. It is UNCHECKED: nobody reviewed it.", name=printable(name)))
        then()
    owner = parent if hasattr(parent, "window") else None
    runner(lambda: sai.host_run(host, *argv, timeout=3600), owner=owner, work=True, timeout=3700, done=pulled,
           what=f"adding the image {name} on {host} (sandbox-ai images pull)")
