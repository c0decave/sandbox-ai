"""The security mode of a running sandbox, changed from the app (`sandbox-ai mode`, sandbox/mode_cmd.py): the
"Security mode" submenu of a start's right-click menu (Sessions) and of a terminal tab - the five modes, the one that
holds ticked, and each once more "and restart" -, the confirmation that lists what changes at once and what needs a
restart, and the mode in words for the lists ("high (was medium at the start)").

The API for other parts of the app (the operator window's left bar):
    backend.mode_of_record(record)             (mode, started, pending) of a start's list entry - no call
    sai.mode_show(run, host)                   the mode now, the start's, what it can change to (a call; background)
    sai.mode_plan(run, mode, host)             a change as it would be: live and restart parts, what opens and closes
    sai.mode_set(run, mode, restart, drop, host)   the change made (the human's yes first: plan_text, ask_first)
    change(page, sai, instance, mode, restart) the whole flow with its dialog, as the menus use it
    mode_text(record), plan_text(plan)         the words
    pentest_entry(page, sai, instance)         the menus' "Pentest Mode" entry (`sandbox-ai pentest RUN on|off`)

Stricter is applied at once by sandbox-ai; here every change is shown first (the dialog names both parts), and a laxer
one says what opens. On another host the same commands run through `sandbox-ai hosts run`; a host whose sandbox-ai has
no `sandbox-ai mode` yet says: update it."""
from __future__ import annotations

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu

from . import backend, stop_keep, widgets
from .ask_choice import ValueChoice
from .files import printable
from .i18n import N_, tr
from .short_notices import short_notice

LOCAL = "local"
MODES = backend.MODE_NAMES
# What each mode is, in a line (the menu's tooltips; sandbox/modes.py MODES has the full summaries).
MODE_TIPS = {
    "open": N_("Everything allowed: no questions, no request filtering, no privacy check; the local network, metadata "
               "services and this machine's loopback reachable; telemetry stays off"),
    "lax": N_("Every outbound destination, logged; no approval questions"),
    "low": N_("The development hosts (the provider, PyPI, npm, GitHub, the OpenAI and Anthropic APIs); approvals on"),
    "medium": N_("The agent's provider only; approvals on (the default)"),
    "high": N_("The provider only, nothing opened by options; answers at most for the run; writes to other hosts "
               "are asked"),
    "paranoid": N_("As high, and every HTTP request but the provider's refused; answers only once"),
}
# The words a mode is shown with where they differ from its name (the mode open: the user's "Alles erlaubt").
MODE_LABELS = {"open": N_("Everything allowed")}


def mode_label(mode):
    """The mode MODE as the menus and choosers show it: "Everything allowed" for open, else its name."""
    return tr(MODE_LABELS[mode]) if mode in MODE_LABELS else str(mode)


def mode_tip(mode):
    """The one line of the mode MODE (its entry's tooltip in the choosers), None for none ("": unset)."""
    return f"{mode_label(mode)}: {tr(MODE_TIPS[mode])}" if mode in MODE_TIPS else None


class ModeChoice(ValueChoice):
    """--mode's and --mode-at-least's drop-down (the Board's, the options'): each mode by its label ("Everything
    allowed" for open), its one line as the entry's tooltip; the value stays the mode's name (ask_choice.ValueChoice)."""

    def __init__(self, choices, default=None, parent=None):
        super().__init__(choices, default, parent, label=mode_label, tip=mode_tip)


# What changes at once, by the key `sandbox-ai mode --json` names ("live": [{"key"}]).
LIVE_TEXTS = {
    "network": N_("what it may reach by default"),
    "refuses": N_("what may be opened during the run (Allow…, sandbox-ai net allow)"),
    "approval_scope": N_("how long an answer may hold"),
    "rules": N_("the mode's HTTP rules"),
    "taint": N_("which hosts taint the run"),
    "packages": N_("the package guard's decisions"),
    "packages_base": N_("the package guard's decisions"),
    "secrets": N_("the secret guard's decisions"),
    "canaries": N_("what a read of a canary file and a canary token leaving do"),
    "pentest_all": N_("no request filtering (--pentest-all)"),
    "decide": N_("the decisions per kind of question"),
    "privacy_check": N_("the privacy check of pushes and writes"),
}
# What needs a restart ("restart": [{"key", "value"}]); {value} as sandbox-ai names it.
RESTART_TEXTS = {
    "ask": N_("whether questions are asked ({value}); until then as it started"),
    "privacy_check": N_("the privacy check of pushes ({value})"),
    "privacy_writes": N_("the writes the privacy check asks about ({value})"),
    "limits": N_("limits: {value} (at once by hand: Limits…)"),
    "other_workspaces_ro": N_("read-only workspaces ({value})"),
    "flags": N_("debug logs ({value})"),
    "telemetry": N_("the telemetry level ({value})"),
    "canaries": N_("the canary files planted ({value})"),
    "taint": N_("questions before MCP tool calls and the agent's own tools in a tainted run; the rule for devices "
                "handed over later"),
    "option": N_("{value} stays until the restart; the new mode refuses it at a start: the restart leaves it out"),
    "addresses": N_("this machine's loopback, and names that lead into the local network, link-local and metadata "
                    "addresses ({value})"),
}
WORKSPACES = {"all": N_("all"), "others": N_("those after the first"), "none": N_("none")}
# What opens or closes ("opens", "closes": [{"kind", "values"}]).
REACH_TEXTS = {
    "everything": N_("every outbound destination"),
    "hosts": N_("HTTPS to {values}"),
    "net": N_("every port of {values}"),
    "tcp": N_("TCP {values}"),
    "dns": N_("real DNS lookups"),
    "port": N_("this machine's ports {values}"),
    "run": N_("what was allowed during the run (Allow…, answers for the run): the mode asks again"),
}
SHOWN_VALUES = 8  # names of one line; the rest counted


def mode_text(record, long=False):
    """The security mode of a start's list entry RECORD in words: "high", or "high (was medium)" once it was changed
    while it runs (LONG: "at the start"); "" for a start without one (not running, an MCP server)."""
    mode, started, _ = backend.mode_of_record(record)
    if mode is None:
        return ""
    if started and started != mode:
        return tr("{mode} (was {started} at the start)", mode=mode, started=started) if long else \
            tr("{mode} (was {started})", mode=mode, started=started)
    return mode


def values_text(values):
    values = [printable(str(value)) for value in values or []]
    more = len(values) - SHOWN_VALUES
    return ", ".join(values[:SHOWN_VALUES]) + (" " + tr("and {count} more", count=more) if more > 0 else "")


def reach_line(item):
    """One entry of "opens" or "closes" in words (its own text for a kind this app does not know yet)."""
    kind = item.get("kind") if isinstance(item, dict) else None
    if kind in REACH_TEXTS:
        return tr(REACH_TEXTS[kind], values=values_text(item.get("values")))
    return printable(str((item or {}).get("text") or ""))


def restart_line(item):
    key, value = item.get("key"), item.get("value")
    if key == "other_workspaces_ro" and value in WORKSPACES:
        value = tr(WORKSPACES[value])
    if key in RESTART_TEXTS:
        return tr(RESTART_TEXTS[key], value=printable(str(value if value is not None else "")))
    return printable(str(item.get("text") or ""))


def live_lines(plan):
    seen, lines = set(), []
    for item in plan.get("live") or []:
        key = item.get("key") if isinstance(item, dict) else None
        text = tr(LIVE_TEXTS[key]) if key in LIVE_TEXTS else printable(str((item or {}).get("text") or ""))
        if text and text not in seen:
            seen.add(text)
            lines.append(text)
    return lines


def plan_text(plan, restart=False):
    """The change PLAN (sai.mode_plan) in words, for the confirmation: what changes at once (and what closes and
    opens), what needs a restart, and whether it can be restarted. RESTART: the human chose "… and restart"."""
    lines = []
    direction = {"stricter": tr("stricter"), "laxer": tr("laxer")}.get(plan.get("direction"), "")
    if direction:
        lines.append(tr("{mode} is {direction} than {was}.", mode=plan.get("mode"), direction=direction,
                        was=plan.get("was")))
    live = live_lines(plan) if plan.get("can_live") else []
    opens = [reach_line(item) for item in plan.get("opens") or []]
    closes = [reach_line(item) for item in plan.get("closes") or []]
    if plan.get("can_live") and (live or opens or closes):
        lines += ["", tr("At once, while it runs:")]
        lines += [f"  • {text}" for text in live]
        lines += [f"  • {tr('Closes: {what}', what=text)}" for text in closes]
        lines += [f"  • {tr('Opens: {what}', what=text)}" for text in opens]
    elif not plan.get("can_live"):
        lines += ["", tr("Not while it runs: {why}", why=printable(str(plan.get("live_why") or "")))]
    pending = [restart_line(item) for item in plan.get("restart") or [] if isinstance(item, dict)]
    if pending:
        lines += ["", tr("Only with a restart (until then as it started):")]
        lines += [f"  • {text}" for text in pending]
    if not plan.get("can_restart") and (pending or restart or not plan.get("can_live")):
        lines += ["", tr("It cannot be restarted with another mode: {why}",
                         why=printable(str(plan.get("restart_why") or "")))]
    elif plan.get("can_restart") and (pending or restart):
        lines += ["", tr("A restart ends its running processes; the agent continues its conversation.")]
    if plan.get("confirm"):
        lines += ["", tr("A laxer mode is your decision: nothing of it is applied without this confirmation.")]
    return "\n".join(lines).strip()


def choices(plan, restart=False):
    """[(key, text)] of what the confirmation offers for PLAN: "now" (the part that holds at once) and "restart"
    (kept in the start's options, started again); the one the human asked for first."""
    found = []
    if plan.get("can_live") and plan.get("was") != plan.get("mode"):
        found.append(("now", tr("Change now")))
    if plan.get("can_restart"):
        found.append(("restart", tr("Change and restart")))
    return sorted(found, key=lambda item: item[0] != ("restart" if restart else "now"))


def problem_text(error, host=LOCAL):
    """Why `sandbox-ai mode` gave no answer, in words (ERROR: the ValueError's text, or an exception)."""
    text = str(error)
    if text == backend.MODE_OLD:
        return tr("{host} runs a sandbox-ai that cannot change a running sandbox's security mode yet "
                  "(sandbox-ai mode): update it (Hosts › Update sandbox-ai), or restart the session with --mode there.",
                  host=tr("This machine") if host == LOCAL else printable(host))
    return printable(text)


def run_of(instance):
    """(run, host) `sandbox-ai mode` is called with for INSTANCE: its run on this machine, on another host the run
    its listing names (else its name)."""
    host = getattr(instance, "host", LOCAL) or LOCAL
    record = instance.record if isinstance(getattr(instance, "record", None), dict) else {}
    if host == LOCAL:
        return getattr(instance, "run", None) or record.get("run"), host
    return (record.get("run") if isinstance(record.get("run"), str) else getattr(instance, "name", None)), host


def why_not(instance):
    """Why INSTANCE's security mode cannot be changed (None: it can be asked for): only a sandbox that runs has one."""
    if instance is None:
        return tr("Select a running session first.")
    if getattr(instance, "kind", "") == "mcp":
        return tr("An MCP server's sandbox has the mode its definition starts it with.")
    if getattr(instance, "state", "") not in ("running", "paused"):
        return tr("It does not run.")
    run, _ = run_of(instance)
    if not backend.valid_run(run or ""):
        return tr("It does not run.")
    if getattr(instance, "state", "") == "paused":
        from . import live_fixes  # (its resume is the fix: asked once, resumed on its host, then the mode)
        return live_fixes.reason(tr("It is paused: resume it first."), getattr(instance, "host", None),
                                 getattr(instance, "name", None))
    return None


def menu_for(parent, instance, choose):
    """The "Security mode" submenu for INSTANCE (a start of the Sessions list, a terminal tab's session): the five
    modes, the one that holds ticked (its tooltip says what it was at the start), then each "and restart". CHOOSE(mode,
    restart) is called with the choice. Disabled, with the reason, for a start that does not run."""
    menu = QMenu(tr("Security mode"), parent)
    menu.setToolTipsVisible(True)
    record = instance.record if instance is not None and isinstance(getattr(instance, "record", None), dict) else {}
    now, started, pending = backend.mode_of_record(record)
    why = why_not(instance)
    for restart in (False, True):
        if restart:
            menu.addSeparator()
        for mode in MODES:
            action = QAction(tr("{mode} and restart", mode=mode_label(mode)) if restart else mode_label(mode), menu)
            action.setObjectName(f"mode-{mode}" + ("-restart" if restart else ""))
            tip = tr(MODE_TIPS[mode])
            if not restart:
                action.setCheckable(True)
                action.setChecked(mode == now)
                if mode == now:
                    tip += " " + tr("(holds now)")
                    if started and started != now:
                        tip += " " + tr("It started as {started}.", started=started)
                    if pending:
                        tip += " " + tr("A restart still sets: {what}", what="; ".join(printable(p) for p in pending))
            else:
                tip += " " + tr("Kept in the start's options and started again: everything of the mode holds then "
                                "(the agent continues its conversation).")
            # (paused: the entry stays enabled - change() resumes it after one question, then changes the mode)
            fixable = why is not None and getattr(why, "maker", None) is not None
            action.setEnabled((why is None or fixable) and (restart or mode != now or bool(pending)))
            action.setToolTip(widgets.fix_tip(why) if fixable else widgets.safe_tooltip(why if why is not None else tip))
            action.triggered.connect(lambda _=False, m=mode, r=restart: choose(m, r))
            menu.addAction(action)
    return menu


def change(page, sai, instance, mode, restart=False, done=None, resumed=False):
    """The whole change for INSTANCE to MODE, as the menus start it: the plan read in the background (`sandbox-ai
    mode RUN MODE --dry-run --json` on its host), the confirmation with both parts (plan_text; nothing happens
    without it), then the change (sai.mode_set) in the background, its outcome said (PAGE.notice where the page has
    one) and the lists read again. DONE(result or None) when it is over (also when nothing was done). A paused
    sandbox - as the list shows it, or as sandbox-ai there answers (code "paused") - is resumed after one question
    and the change goes on (RESUMED: that was done just now; never "resume it first")."""
    from . import live_fixes
    finish = done or (lambda result: None)
    why = why_not(instance)
    title = tr("Security mode: {mode}", mode=mode)
    go_on = lambda: change(page, sai, instance, mode, restart, done, resumed=True)  # noqa: E731
    if why is not None and resumed and getattr(why, "maker", None) is not None:
        why = None  # (resumed just now: the list still shows it paused)
    if why is not None:
        fix = live_fixes.fix_for(page, why, go_on)
        if fix is not None:
            fix()
            return None
        widgets.inform(page, title, why, modal=False)
        return finish(None)
    run, host = run_of(instance)
    name = printable(str(getattr(instance, "name", "") or run))

    def paused(error):
        """Whether ERROR is sandbox-ai's "it is paused" (code paused) and its resume was offered instead."""
        refused = live_fixes.refusal(error=error)
        return not resumed and refused is not None and refused.code == "paused" and \
            live_fixes.handled(page, sai, host, refused, go_on, title, start=run)

    def planned(plan, error):
        if error is not None and paused(error):
            return None
        if error is not None or not isinstance(plan, dict):
            widgets.warn(page, title, problem_text(error if error is not None else "no answer", host), modal=False)
            return finish(None)
        heading = tr("{name}: security mode {was} → {mode}", name=name, was=plan.get("was"), mode=mode)
        if plan.get("refused"):
            widgets.warn(page, heading, tr("Not changed: {why}", why=printable(str(plan["refused"]))), modal=False)
            return finish(None)
        offered = choices(plan, restart)
        text = plan_text(plan, restart)
        if not offered:
            if text:  # (what the plan says: read in a box)
                widgets.inform(page, heading, text, modal=False)
            else:
                short_notice(page, heading, tr("It is in this mode already."))
            return finish(None)
        # The change asked for (choices puts it first; the menu's "… and restart" is the other one), confirmed with
        # both parts shown: a restart and a laxer mode through the app's one confirmation policy (ask_first, the
        # actions mode-restart and mode-laxer of backend.NEEDS_CONFIRM, Cancel the default); a stricter mode, which
        # sandbox-ai applies at once, is shown first and changed with one click.
        chosen, label = offered[0]
        if chosen == "restart":
            agreed = widgets.ask_first(page, "mode-restart", heading, text, label)
        elif plan.get("confirm"):
            agreed = widgets.ask_first(page, "mode-laxer", heading, text, label)
        else:
            agreed = widgets.confirm(page, heading, text, label)
        if not agreed:
            return finish(None)
        again = chosen == "restart"

        def changed(result, problem):
            if problem is not None and paused(problem):
                return None
            if problem is not None or not isinstance(result, dict):
                widgets.warn(page, heading, problem_text(problem if problem is not None else "no answer", host),
                             modal=False)
                return over(None)
            if result.get("refused"):
                widgets.warn(page, heading, tr("Not changed: {why}", why=printable(str(result["refused"]))),
                             modal=False)
                return over(result)
            applied = result.get("applied") if isinstance(result.get("applied"), dict) else {}
            said = []
            if applied.get("live"):
                said.append(tr("{name} is in the mode {mode} now.", name=name, mode=mode))
            if applied.get("restart"):
                said.append(tr("{name} was started again in the mode {mode}.", name=name, mode=mode))
            if result.get("restart_error"):
                said.append(tr("Not restarted: {why}", why=printable(str(result["restart_error"]))))
            said += [printable(str(note)) for note in result.get("notes") or []]
            pending = [restart_line(item) for item in result.get("restart") or [] if isinstance(item, dict)]
            if pending and not applied.get("restart") and applied.get("live"):
                said.append(tr("A restart still sets: {what}", what="; ".join(pending)))
            bad = bool(result.get("restart_error")) or not (applied.get("live") or applied.get("restart"))
            notice = getattr(page, "notice", None)
            if bad or notice is None:
                (widgets.warn if bad else widgets.inform)(page, heading, "\n".join(said) or tr("Nothing was changed."),
                                                          modal=False)
            else:
                notice.emit("success", heading, " ".join(said))
            over(result)

        def over(result):
            refresh = getattr(page, "refresh_soon", None)
            if callable(refresh):
                refresh(again=True)
            if host != LOCAL and callable(getattr(page, "refresh_remote", None)):
                page.refresh_remote([host])
            finish(result)

        drop = [str(option) for option in plan.get("drop") or []] if again else []

        def apply(released=()):
            widgets.background(lambda: sai.mode_set(run, mode, restart=again, drop=drop, host=host,
                                                    **({"again": released} if released else {})),
                               owner=page, work=True,
                               timeout=(backend.MODE_RESTART_WAIT if again else backend.MODE_WAIT) + 30,
                               done=changed, what=f"security mode {mode} for {name}" + (" (restart)" if again else ""))
        if again:  # (a restart without a terminal to ask on: what the run released for the run is asked about first,
            # then what you kept 'always' that its start does not read - review 2026-12-21 R2-7)
            stop_keep.again_before(page, sai, host, run, apply, kept=True, command="mode")
        else:
            apply()

    widgets.background(lambda: sai.mode_plan(run, mode, host), owner=page, timeout=backend.MODE_WAIT + 30,
                       done=planned, what=f"what the security mode {mode} changes for {name}")


# -- Pentest Mode (`sandbox-ai pentest RUN on|off`, sandbox/pentest_mode.py): every restriction lifted in one step --------
PENTEST_TIP = N_("Every restriction lifted at once: every host, net and port, TLS with any certificate (logins too), no "
                 "questions, no request filtering. Only the administrator's policy holds something back; telemetry stays "
                 "off.")


def pentest_on(instance):
    """Whether INSTANCE (a start of the Sessions list) is in Pentest Mode (list --json "pentest")."""
    record = instance.record if instance is not None and isinstance(getattr(instance, "record", None), dict) else {}
    return record.get("pentest") is True


def pentest_entry(page, sai, instance):
    """The right-click entry "Pentest Mode" of a start (Sessions) and of a terminal tab: on asks once, naming it; off
    puts back what the run had. Disabled, with the reason, for a start that does not run."""
    on = pentest_on(instance)
    why = why_not(instance)
    fixable = why is not None and getattr(why, "maker", None) is not None
    return (tr("Pentest Mode off") if on else tr("Pentest Mode"), why is None or fixable,
            widgets.fix_tip(why) if fixable else why, lambda: pentest_change(page, sai, instance, not on),
            tr("Back to what it had before Pentest Mode.") if on else tr(PENTEST_TIP))


def pentest_change(page, sai, instance, on, done=None, resumed=False, restart=False):
    """Pentest Mode ON (or off) for INSTANCE: on is confirmed once (the app's confirmation policy, the action
    pentest-mode), then `sandbox-ai pentest RUN on --yes --json` in the background on its host. Quiet on success: the
    row's mark shows it (the list is read again). What the administrator's policy held back is said in one line each;
    what waits for a restart is offered as one question right there (the agent continues its conversation)."""
    from . import live_fixes
    finish = done or (lambda result: None)
    why = why_not(instance)
    title = tr("Pentest Mode")
    go_on = lambda: pentest_change(page, sai, instance, on, done, resumed=True, restart=restart)  # noqa: E731
    if why is not None and resumed and getattr(why, "maker", None) is not None:
        why = None
    if why is not None:
        fix = live_fixes.fix_for(page, why, go_on)
        if fix is not None:
            fix()
            return None
        widgets.inform(page, title, why, modal=False)
        return finish(None)
    run, host = run_of(instance)
    name = printable(str(getattr(instance, "name", "") or run))
    heading = tr("{name}: Pentest Mode", name=name)
    if on and not restart and not widgets.ask_first(
            page, "pentest-mode", heading, tr("Everything passes for {name}, at once: every host, net and port, TLS with "
                                              "any certificate (logins too), no questions, no request filtering. Only "
                                              "the administrator's policy holds something back.", name=name),
            tr("Switch on")):
        return finish(None)

    def changed(result, problem):
        if problem is not None:
            refused = live_fixes.refusal(error=problem)
            # (paused: its resume, asked; a canary's pause - its restart too - the canary's own question: on yes
            # `canaries resume` there, then Pentest Mode once more; never the raw refusal, never asked twice in a row)
            from . import canary_pause
            code = getattr(refused, "code", None)
            asked = any(canary_pause.answered(host, which) for which in (getattr(refused, "resume", None), run,
                                                                          getattr(instance, "name", None)) if which)
            if (code == "paused" and not resumed or code == "canary-paused" and not asked) and \
                    live_fixes.handled(page, sai, host, refused, go_on, title, start=run):
                return None
            widgets.warn(page, heading, problem_text(problem, host), modal=False)
            return over(None)
        if not isinstance(result, dict) or result.get("refused") or result.get("restart_error"):
            widgets.warn(page, heading, printable(str((result or {}).get("refused") or (result or {}).get(
                "restart_error") or tr("Nothing was changed."))), modal=False)
            return over(result)
        held = [f"{printable(str(item.get('what')))}: {printable(str(item.get('why')))}"
                for item in result.get("held") or [] if isinstance(item, dict)]
        if held:  # (errors first: what the administrator's policy holds back)
            widgets.warn(page, tr("{name}: held back", name=name), "\n".join(held), modal=False)
        waiting = [printable(str(item.get("text") or "")) for item in result.get("restart") or [] if isinstance(item, dict)]
        applied = result.get("applied") if isinstance(result.get("applied"), dict) else {}
        over(result)
        if not (on and waiting and not applied.get("restart")):
            return None
        from . import canary_pause  # (its restart never sent to a start a canary paused: the canary's question first)

        def restart_now():
            pentest_change(page, sai, instance, True, done, resumed=True, restart=True)
        if canary_pause.instead(page, sai, host, str(getattr(instance, "name", "") or run), restart_now):
            return None
        if widgets.ask_first(
                page, "mode-restart", heading, tr("The rest of Pentest Mode holds only after a restart: {what}. A restart "
                                                  "ends its running processes; the agent continues its conversation.",
                                                  what="; ".join(waiting)), tr("Restart")):
            restart_now()
        return None

    def over(result):
        refresh = getattr(page, "refresh_soon", None)
        if callable(refresh):
            refresh(again=True)
        if host != LOCAL and callable(getattr(page, "refresh_remote", None)):
            page.refresh_remote([host])
        finish(result)

    widgets.background(lambda: sai.pentest_set(run, on, host, restart=restart), owner=page, work=True,
                       timeout=(backend.MODE_RESTART_WAIT if restart else backend.MODE_WAIT) + 30, done=changed,
                       what=f"Pentest Mode {'on' if on else 'off'} for {name}" + (" (restart)" if restart else ""))
