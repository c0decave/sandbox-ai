"""The Sessions page's commands on single rows (0.2.92, the user 2026-12-31: "why can't one start, stop and restart
several sessions in parallel - why always wait?"). A stop, resume, restart, pause, delete or rename of a start holds
its own row only: while it runs that row's buttons are greyed with what runs, its State cell says it ("stopping…"),
and every other row's buttons stay usable - another start's command runs beside it, of this machine or of a host
(each its own command there). Several rows selected: their commands run side by side, at most widgets.PARALLEL at
once (run_parallel), each reported (report_each). The kill switch is never held; closing the window still asks while
such a command runs (they are work: widgets.working). Clean up waits while a command acts on a start of its host.

What is not a row's (Clean up, Stop all's question, a live change of what a start may reach) still holds the page as
before: page_busy."""
from __future__ import annotations

from . import widgets
from .i18n import N_, tr
from .ui_common import alive, LOCAL
from .ui_hooks import background
from .widgets import set_enabled

# What runs on a row, as its State cell says it (the reason its buttons wait, too).
DOING = {"stop": N_("stopping…"), "resume": N_("starting…"), "restart": N_("restarting…"), "pause": N_("pausing…"),
         "delete": N_("deleting…"), "stop-delete": N_("stopping and deleting…"), "rename": N_("renaming…"),
         "restore": N_("restoring its HOME…"), "unpack": N_("unpacking its HOME…"), "read": N_("reading…")}


def marks(page):
    """{key: [action, host, count]} of the rows a command acts on now."""
    return page.__dict__.setdefault("row_doing", {})


def doing(page, instance):
    """What runs on the row of INSTANCE now, in words ("stopping…"), or None."""
    entry = marks(page).get(getattr(instance, "key", None)) if instance is not None else None
    return tr(DOING.get(entry[0], entry[0])) if entry else None


def held(page, instance):
    """True while a command acts on the row of INSTANCE (doing() says what; why() its words)."""
    return instance is not None and bool(marks(page).get(getattr(instance, "key", None)))


def why(page, instance):
    """Why the buttons of INSTANCE's row wait (a command acts on it), or None."""
    shown = doing(page, instance)
    return None if shown is None else tr("{doing} - its buttons work again once that is done.", doing=shown)


def on_host(page, host):
    """What runs on a row of HOST now (the first one, in words), or None."""
    for action, where, _count in marks(page).values():
        if where == host:
            return tr(DOING.get(action, action))
    return None


def page_busy(page):
    """True while the page runs a command that is no row's (Clean up, a live change ...): what holds every button as
    before. A row's commands (run, each) and the reads of the page never do: only work counts (background's WORK) - a
    read of what runs for a start (session parts, up to 240 s from a slow host) held every row's buttons ("A command
    runs.") while no command ran (review 092 app1 r1); a read the human started holds its own button (its SOURCE)."""
    task = getattr(page, "task", None)
    if isinstance(task, widgets.Task) and task.running:
        return True
    return getattr(page, "_work", 0) - getattr(page, "_row_calls", 0) > 0


def mark(page, instances, action):
    found = marks(page)
    for instance in instances:
        entry = found.get(instance.key)
        if entry is None:
            found[instance.key] = [action, getattr(instance, "host", LOCAL) or LOCAL, 1]
        else:  # (the newest says what runs)
            entry[0], entry[2] = action, entry[2] + 1
    shown(page, instances)


def unmark(page, instances):
    found = marks(page)
    for instance in instances:
        entry = found.get(instance.key)
        if entry is not None:
            entry[2] -= 1
            if entry[2] <= 0:
                del found[instance.key]
    shown(page, instances)


STATE = 6  # the tree's State column


def shown(page, instances=()):
    """The State cells of the rows of INSTANCES and the buttons after a change of what runs - those cells only, not
    the whole tree (that would read each selected row's folders and devices again). Never raises: the command goes
    on whatever the page shows."""
    if not alive(page):
        return
    try:
        table, rows = getattr(page, "table", None), getattr(page, "rows", None) or {}
        if table is not None and hasattr(page, "start_row"):
            from .start_tree import row_id
            from .widgets import elide, SORT_ROLE
            for instance in instances:
                ident = row_id(getattr(instance, "host", LOCAL) or LOCAL, instance.key)
                # (by the tree's own index of its rows: find_item walks every row - 1500 rows selected, Stop: 1500
                # walks of 4500 rows before the first command ran)
                known = getattr(table, "items_by_id", None)
                item = known.get(ident) if isinstance(known, dict) else table.find_item(ident)
                if item is None:
                    continue
                value = page.start_row(rows.get(instance.key, instance))["cells"][STATE]
                text = str(value or "")
                item.setText(STATE, elide(text))
                item.setData(STATE, SORT_ROLE, text.lower())
                # (what the tree holds as shown says it too: its next fill compares each cell with it - start_tree)
                plan = getattr(table, "plan", None)
                fields = plan.get(ident) if isinstance(plan, dict) else None
                if isinstance(fields, dict) and isinstance(fields.get("cells"), list) and len(fields["cells"]) > STATE:
                    cells = list(fields["cells"])
                    cells[STATE] = value
                    sort = list(fields.get("sort") or [])
                    if len(sort) > STATE:
                        sort[STATE] = None
                    plan[ident] = {**fields, "cells": cells, **({"sort": sort} if fields.get("sort") else {})}
        if hasattr(page, "update_buttons"):
            page.update_buttons()
    except Exception as exc:  # noqa: BLE001 - shown at the next look; the command is not held up
        from . import applog
        applog.swallowed("row_work", "the rows' State and buttons were not shown anew", exc)


def runner(page, instances, action="read", run=None):
    """background() for a read before a row's question (stop_keep's lists, the HOME's review): the rows of INSTANCES
    held while it runs, not the page's buttons (SOURCE is dropped). RUN: the caller's background (start)."""
    def call(function, *args, done, source=None, owner=None, **kwargs):  # noqa: ARG001 - the row is held instead
        return start(page, instances, action, function, *args, done=done, runner=run, **kwargs)
    return call


def start(page, instances, action, function, *args, done, timeout=None, what=None, hold=(), work=True, runner=None):
    """FUNCTION(*args) in the background for the starts INSTANCES: their rows held (ACTION: what runs, DOING) until
    DONE(result, error) - the other rows stay free. HOLD: buttons held as background()'s SOURCE (Stop all's own).
    RUNNER: the caller's background (its module's name: what a test replaces), ui.background by default. Returns the
    background() call."""
    instances = [i for i in instances if i is not None]
    mark(page, instances, action)
    counted = 1 if work else 0  # (page_busy counts work: a row's read is no work either)
    page._row_calls = getattr(page, "_row_calls", 0) + counted
    over = [False]

    def ended(result, error):
        if not over[0]:
            over[0] = True
            page._row_calls = max(0, getattr(page, "_row_calls", counted) - counted)
            unmark(page, instances)
        done(result, error)
    try:
        return (runner or background)(function, *args, owner=page, work=work, source=list(hold) or None,
                                      timeout=timeout, done=ended, **({"what": what} if what else {}))
    except Exception:
        if not over[0]:
            over[0] = True
            page._row_calls = max(0, getattr(page, "_row_calls", counted) - counted)
            unmark(page, instances)
        raise


def each(page, instances, action, function, *, done, timeout=None, runner=None):
    """FUNCTION(instance) for each of INSTANCES side by side (at most widgets.PARALLEL at once), each row held until
    its own command ended; DONE(outcomes) once all did, in the order of INSTANCES (run_parallel)."""
    instances = list(instances)
    mark(page, instances, action)  # (those that wait for a free place too: they are about to run)
    left, running = set(range(len(instances))), set()
    index = {id(instance): number for number, instance in enumerate(instances)}

    def started(instance):  # (counted as a row's call while its background() call runs: page_busy)
        number = index.get(id(instance))
        if number in left and number not in running:  # (a retry of the failed ones later: the page's, as before)
            running.add(number)
            page._row_calls = getattr(page, "_row_calls", 0) + 1

    def ended(instance, _result, _error):
        number = index.get(id(instance))
        if number in left:
            left.discard(number)
            if number in running:
                running.discard(number)
                page._row_calls = max(0, getattr(page, "_row_calls", 1) - 1)
            unmark(page, [instance])

    def finished(outcomes):
        for number in sorted(left):  # (none: each ended above; a late page change never leaves a row held)
            ended(instances[number], None, None)
        done(outcomes)
    return widgets.run_parallel(function, instances, owner=page, timeout=timeout, done=finished, started=started,
                                ended=ended, runner=runner or background)


def hold_row(page, instance, buttons):
    """BUTTONS greyed, saying what runs on INSTANCE's row."""
    reason = why(page, instance)
    for button in buttons:
        if button is not None:
            set_enabled(button, False, reason)
    return reason
