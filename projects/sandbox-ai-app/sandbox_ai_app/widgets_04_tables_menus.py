"""A part of widgets.py (see WIDGETS_PARTS: the parts run in its namespace, in order, as if their text stood in it). Buttons, combo rows, context menus, Task, tables and their models, delegates and layouts."""
from __future__ import annotations


# -- several rows chosen at once (Ctrl+click, Shift+click): one question, then each in turn, the failures together --

LISTED = 12  # names a question about several names in full (the rest: "and N more")


# -- context menus: what the buttons beside a list offer, where the item is --

def button_text(button):
    """A button's text as a menu entry: its mnemonic marks (&) taken out, a doubled one kept as one &. An icon-only
    button: its label (button_icons.IconButton: the text it shows when texts are on), else (nav_button) its accessible
    name."""
    label = getattr(button, "menu_text", None)
    if not button.text() and isinstance(label, str) and label:
        return label
    if not button.text() and button.accessibleName():
        return button.accessibleName()
    return button.text().replace("&&", "\0").replace("&", "").replace("\0", "&").strip()


def shown_button(button, near=None):
    """Whether BUTTON is offered: not hidden itself or by what holds it below the nearest widget it shares with NEAR
    (the list whose menu offers it; else its window) - an action of another host, of a mode not chosen; whether the
    page itself is shown does not count."""
    if button.isHidden():
        return False
    from shiboken6 import getCppPointer

    def key(widget):
        return getCppPointer(widget)[0]  # (a wrapper made again for the same widget is the same one)
    ancestors, widget = set(), near
    while widget is not None:
        ancestors.add(key(widget))
        widget = widget.parentWidget()
    top = button.parentWidget()
    while top is not None and key(top) not in ancestors and top.parentWidget() is not None:
        top = top.parentWidget()
    return top is None or button.isVisibleTo(top)


# A combo box's entries, through its model's roles only. Never combo.model().item(i), takeRow or insertRow: those
# wrap a QStandardItem that C++ made, and when C++ deletes it (combo.clear(), removeRow, the combo deleted) a wrapper
# that was kept stays in Shiboken's map - the next object at that address (a QAction of the same size) is handed out
# as that QStandardItem: menu.addAction(text).setEnabled(...) ran QStandardItem::setEnabled on a QAction, a segfault
# in context_menu (the user's crash, 0.1.229). tests/test_standard_item_wrappers.py keeps them out of the app.
ITEM_FLAGS_ROLE = int(Qt.ItemDataRole.UserRole) - 1  # (where a QStandardItem keeps its flags: QStandardItem::setFlags)


def combo_index(combo, row):
    """The model index of COMBO's entry ROW (invalid: no such entry)."""
    model = combo.model()
    return model.index(row, combo.modelColumn()) if model is not None and row >= 0 else QModelIndex()


def row_flags(combo, row):
    """The Qt.ItemFlag of COMBO's entry ROW (no such entry: none)."""
    index = combo_index(combo, row)
    return combo.model().flags(index) if index.isValid() else Qt.ItemFlag.NoItemFlags


def set_row_flags(combo, row, flags):
    """COMBO's entry ROW with FLAGS (what QStandardItem.setFlags did, through the model's role; no such entry, or a
    model of the combo's own that keeps no flags: nothing)."""
    index = combo_index(combo, row)
    if index.isValid():
        combo.model().setData(index, int(getattr(flags, "value", flags)), ITEM_FLAGS_ROLE)


def row_enabled(combo, row):
    """Whether COMBO's entry ROW can be chosen (no such entry: False)."""
    return bool(row_flags(combo, row) & Qt.ItemFlag.ItemIsEnabled)


def set_row_enabled(combo, row, on, selectable=None):
    """COMBO's entry ROW enabled (ON) or greyed out, and selectable or not (SELECTABLE; None: as it is)."""
    if not combo_index(combo, row).isValid():
        return
    flags = row_flags(combo, row)
    flags = flags | Qt.ItemFlag.ItemIsEnabled if on else flags & ~Qt.ItemFlag.ItemIsEnabled
    if selectable is not None:
        flags = flags | Qt.ItemFlag.ItemIsSelectable if selectable else flags & ~Qt.ItemFlag.ItemIsSelectable
    set_row_flags(combo, row, flags)


def set_row_tip(combo, row, text):
    """COMBO's entry ROW with the tooltip TEXT (escaped and shortened: safe_tooltip)."""
    if combo_index(combo, row).isValid():
        combo.setItemData(row, safe_tooltip(text or ""), Qt.ItemDataRole.ToolTipRole)


def set_row_heading(combo, row):
    """COMBO's entry ROW a heading: bold, never chosen (no flags)."""
    if not combo_index(combo, row).isValid():
        return
    font = combo.itemData(row, Qt.ItemDataRole.FontRole)
    font = QFont(font) if isinstance(font, QFont) else QFont(combo.font())
    font.setBold(True)
    combo.setItemData(row, font, Qt.ItemDataRole.FontRole)
    set_row_flags(combo, row, Qt.ItemFlag.NoItemFlags)


class MenuGroup:
    """A submenu of a context menu (context_menu): TITLE, opened by pointing at it, with ENTRIES (context_menu's
    kinds). Left out when none of its entries is shown. LATER(fill): for entries still being read - called once the
    submenu is made, with fill(ENTRIES), which puts those entries in place of the ones there while the menu is open
    (and does nothing once it is gone): what is read in the background shows where the human looks (user 2026-11-29:
    the File manager's "Reading its folders…" never changed while it was open)."""

    def __init__(self, title, entries, later=None):
        self.title, self.entries, self.later = title, list(entries), later


def context_menu(parent, entries, owner=None, into=None):
    """The QMenu of ENTRIES, in their order: a button (a QPushButton or QToolButton: an entry with its text, enabled
    state and tooltip - the reason it is disabled -, chosen: clicked; a button with a menu: that menu's entries; a
    hidden button is left out), a QAction or a QMenu (as they are), a MenuGroup (a submenu of its entries, left out
    when it has none), (text, enabled, why, callback[, tip[, icon]]) (a TEXT entry, WHY its tooltip while disabled, TIP while
    enabled, ICON a QIcon left of the text), None (a
    separator; never two, never first or last). OWNER: the menu's parent (a submenu's: the menu it is in, so it goes
    with it); PARENT decides which buttons are shown.
    Its own actions and submenus are made here (QAction(text, menu), QMenu(title, menu)) and then added: no method
    runs on what addAction/addMenu hand back, which Shiboken could give as a stale wrapper of another type.
    PARENT.menu_subject() (optional): what the entries act on now (the question selected); an entry chosen when it is
    no longer what it was as the menu opened (the list changed under the open menu) does nothing but
    PARENT.menu_subject_changed() - a menu opened for one question never answers another. INTO: a menu made before
    that gets the entries (a MenuGroup's fill)."""
    menu = into if into is not None else QMenu(owner if owner is not None else parent)
    menu.setToolTipsVisible(True)
    pending = False
    subject_of = getattr(parent, "menu_subject", None)
    subject = subject_of() if callable(subject_of) else None

    def acted(callback):
        """CALLBACK as a human's action (again.run: what a fix met while it runs does again)."""
        from . import again
        return lambda *_: again.run(callback)

    def guarded(callback):
        if not callable(subject_of):
            return acted(callback)
        callback = acted(callback)

        def run(*_):
            if subject_of() != subject:
                changed = getattr(parent, "menu_subject_changed", None)
                if callable(changed):
                    changed()
                return
            callback()
        return run

    def submenu(title, enabled, actions):
        sub = QMenu(title, menu)
        sub.setToolTipsVisible(True)
        sub.setEnabled(enabled)
        for action in actions:
            fixed = fixed_action(parent, action, sub) if not action.isSeparator() and action.menu() is None else None
            if fixed is not None:
                sub.addAction(fixed)
            elif callable(subject_of) and not action.isSeparator() and action.menu() is None:
                # (its own action in place of the button's: the subject is checked before the button's runs)
                proxy = QAction(action.text(), sub)
                proxy.setEnabled(action.isEnabled())
                tip = action.toolTip()  # (the button's own, escaped where it was set: copied, never made here)
                proxy.setToolTip(tip)
                proxy.triggered.connect(guarded(lambda _=False, a=action: a.trigger()))
                sub.addAction(proxy)
            else:
                sub.addAction(action)
        menu.addMenu(sub)

    def own_action(text, enabled, tip, triggered, icon=None):
        action = QAction(text, menu)
        if icon is not None:
            action.setIcon(icon)
        action.setEnabled(enabled)
        if tip:
            action.setToolTip(tip)
        if triggered is not None:
            action.triggered.connect(guarded(triggered))
        menu.addAction(action)

    for entry in entries:
        if entry is None:
            pending = not menu.isEmpty()
            continue
        if isinstance(entry, QAbstractButton) and not shown_button(entry, parent):
            continue
        if isinstance(entry, MenuGroup):
            sub = context_menu(parent, entry.entries, owner=menu)
            if sub.isEmpty():
                sub.deleteLater()
                continue
            if pending:
                separator = QAction(menu)
                separator.setSeparator(True)
                menu.addAction(separator)
                pending = False
            sub.setTitle(entry.title)  # (a menu made here, never one handed back by addMenu)
            menu.addMenu(sub)
            if entry.later is not None:
                entry.later(lambda fresh, sub=sub: refill(parent, sub, fresh))
            continue
        if pending:
            separator = QAction(menu)
            separator.setSeparator(True)
            menu.addAction(separator)
            pending = False
        if isinstance(entry, QMenu):
            # A submenu of this menu's own with the same actions, never the page's menu itself: this menu is dropped
            # after use (exec_dropped), and with it went what it held as a submenu - the page's menu entries were
            # deleted under it ("Internal C++ object (QAction) already deleted": hotfix round 1).
            submenu(entry.title(), entry.isEnabled(), entry.actions())
        elif isinstance(entry, QAction):
            menu.addAction(fixed_action(parent, entry, menu) or entry)
        elif isinstance(entry, tuple):
            text, enabled, why, callback, tip, icon, fix = (tuple(entry) + (None,) * 6)[:7]
            if not enabled and why and callback is not None and fix is None:
                fix = entry_fix(parent, str(text), why, callback)
            if fix is not None and not enabled and why:  # (its fix from here: enabled, and it says so)
                own_action(str(text), True, fix_tip(why), lambda _=False, f=fix: f(), icon=icon)
                continue
            own_action(str(text), bool(enabled), safe_tooltip(why) if why and not enabled else
                       safe_tooltip(tip) if tip and enabled else "",
                       None if callback is None else (lambda _=False, f=callback: f()), icon=icon)
        elif isinstance(entry, QAbstractButton) and fix_of(entry) is not None:
            # (a button that offers its fix on a click: the same from its menu entry, also where it has a menu of
            # its own - audit r3 A2: the entry ran the action that cannot work)
            own_action(button_text(entry), True, entry.toolTip(), lambda _=False, b=entry: run_fix_of(b),
                       icon=None if entry.icon().isNull() else entry.icon())
        elif isinstance(entry, QAbstractButton) and entry.menu() is not None and not entry.menu().isEmpty():
            submenu(button_text(entry), entry.isEnabled(), entry.menu().actions())
        elif isinstance(entry, QAbstractButton):
            # (the tooltip as the button has it: escaped when it was set - set_enabled, safe_tooltip)
            own_action(button_text(entry), entry.isEnabled(), entry.toolTip(), lambda _=False, b=entry: b.click(),
                       icon=None if entry.icon().isNull() else entry.icon())
    return menu


def press(button):
    """BUTTON pressed for the human by the app (a menu entry, another window's button for the same action): the fix
    it offers now instead of its action (set_enabled's FIX) as a click of the mouse runs it, else its click - a
    plain click() would pass the gate and run what cannot work."""
    run_fix_of(button)


def run_fix_of(button):
    """BUTTON's fix (set_enabled) as its click runs it, or its click when it has none by now."""
    gate = getattr(button, "_click_fix", None)
    if gate is not None and gate.fix is not None:
        gate.run()
    else:
        button.click()


def entry_fix(parent, text, why, callback):
    """The fix of a menu entry TEXT that cannot run CALLBACK for WHY, known from WHY alone - one it carries
    (live_fixes.reason: a paused start's resume, a restart; then CALLBACK), a too-old sandbox-ai
    (update_offer.click_fix: asked, updated, then CALLBACK), a host's SSH failure with a fix from here
    (ssh_offer.click_fix) - or None (it is greyed with WHY)."""
    from . import live_fixes, ssh_offer, update_offer
    return live_fixes.fix_for(parent, why, callback) or update_offer.click_fix(parent, why, again=callback, title=text) or \
        ssh_offer.click_fix(parent, why, again=callback)


def fixed_action(parent, action, menu):
    """An entry in ACTION's place for MENU when ACTION is greyed with a reason that has a fix from here (its
    tooltip: a too-old sandbox-ai, a host's SSH failure - entry_fix): enabled, it says that a click offers the fix,
    runs it and then triggers ACTION when it can by then. None: ACTION as it is."""
    if action.isEnabled() or action.isSeparator() or not action.toolTip():
        return None
    why = plain_tip(action.toolTip())
    fix = entry_fix(parent, action.text().replace("&", ""), why,
                    lambda: action.trigger() if _action_alive(action) and action.isEnabled() else None)
    if fix is None:
        return None
    proxy = QAction(action.text(), menu)
    proxy.setToolTip(fix_tip(why))
    proxy.triggered.connect(lambda _=False: fix())
    return proxy


def _action_alive(action):
    from shiboken6 import isValid
    return isValid(action)


def plain_tip(tip):
    """A tooltip's words without safe_tooltip's wrapping (<p style=…>…</p>, escaped)."""
    text = str(tip or "")
    if text.startswith("<p") and text.endswith("</p>"):
        text = html.unescape(re.sub(r"^<p[^>]*>|</p>$", "", text))
    return text


def cell_fix_entry(view, point):
    """The menu entry (context_menu's tuple) that fixes what the cell of VIEW under POINT says - its text or its
    tooltip names a too-old sandbox-ai or a host's SSH failure with a fix from here - then reads the page again;
    None when it says nothing of the kind. A cell holds no button: its right click offers the fix (list_menu)."""
    from . import backend, ssh_offer, unlock_offer, update_offer
    index = view.indexAt(point)
    if not index.isValid():
        return None
    said = "\n".join(plain_tip(str(index.data(role) or "")) for role in (Qt.ItemDataRole.DisplayRole,
                                                                         Qt.ItemDataRole.ToolTipRole))
    if not said.strip():
        return None
    read = lambda: (page_read(view) or (lambda: None))()  # noqa: E731
    sai = unlock_offer.sai_of(view)
    old = backend.too_old_said(said)
    if old is not None and sai is not None:
        host = update_offer.host_for(old, view, said)
        return update_offer.label(host), True, None, lambda: update_offer.run(view, sai, host, read, old[1])
    found = ssh_offer.problem_of(said, ran_on=unlock_offer.host_of(view)) if sai is not None else None
    if found is not None:
        fix = ssh_offer.host_fix(view, found[0], found[1], read)
        return (ssh_offer.fix_label(*found), True, None, fix) if fix is not None else None
    return None


def refill(parent, menu, entries):
    """MENU (a MenuGroup's submenu, still open or not) with ENTRIES in place of its own; nothing once it is gone."""
    from shiboken6 import isValid
    if not isValid(menu):
        return
    for action in menu.actions():
        menu.removeAction(action)
        if action.parent() is menu:
            action.deleteLater()
    context_menu(parent, entries, into=menu)


def menu_entries(menu):
    """[(text, enabled)] of MENU's entries (separators left out; a submenu's own entries after it, indented): what
    a test reads."""
    found = []
    for action in menu.actions():
        if action.isSeparator():
            continue
        found.append((action.text(), action.isEnabled()))
        if action.menu() is not None:
            found += [("  " + text, enabled) for text, enabled in menu_entries(action.menu())]
    return found


def select_under(view, point):
    """A right click on VIEW at POINT: the row there becomes the selection unless it is part of it already (the
    selected rows stay, for an action on all of them: Ctrl and Shift select several). Its index (invalid: none)."""
    index = view.indexAt(point)
    model = view.selectionModel()
    if not index.isValid() or model is None:
        return index
    if not model.isSelected(index):
        flags = QItemSelectionModel.SelectionFlag.ClearAndSelect
        if view.selectionBehavior() == QAbstractItemView.SelectionBehavior.SelectRows:
            flags |= QItemSelectionModel.SelectionFlag.Rows
        model.setCurrentIndex(index, flags)
    return index


def list_menu(view, entries, copy=True):
    """A context menu on the list, table or tree VIEW: ENTRIES() (see context_menu: mostly the buttons beside the list,
    which stay the one place of each action and its rules) for the row under the pointer (selected first, unless
    it is one of several selected), then Copy and Copy cell (COPY). The menu key and Shift+F10 open it too. Kept
    on the view (VIEW.menu_entries) for the tests."""
    from . import copying
    view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    view.menu_entries = entries

    def show(point):
        select_under(view, point)
        fix = cell_fix_entry(view, point)  # (what the cell says can be fixed from here: that first)
        menu = context_menu(view, [*([fix, None] if fix is not None else []), *(entries() or [])])
        if copy:
            copying.copy_entries(menu, view, point)
        if menu.isEmpty():
            menu.deleteLater()
            return
        where = view.viewport() if hasattr(view, "viewport") else view
        exec_dropped(menu, where.mapToGlobal(point))
    view.customContextMenuRequested.connect(show)
    return view


def menu_of(view):
    """The context menu list_menu gives VIEW now (not shown): for the tests."""
    return context_menu(view, view.menu_entries())


def listing(names, limit=LISTED):
    """NAMES one per line for a question about several (only the first LIMIT, then how many more)."""
    names = [str(name) for name in names]
    lines = ["- " + name for name in names[:limit]]
    if len(names) > limit:
        lines.append(tr("… and {count} more", count=len(names) - limit))
    return "\n".join(lines)


def several(text, names):
    """A question's TEXT (it names how many) and below it the NAMES it is about."""
    return text + "\n\n" + listing(names)


def multi_select(view):
    """VIEW takes several rows: Ctrl+click adds or drops one, Shift+click a range from the last one (and Ctrl+A)."""
    view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    return view


def delete_key(view, slot, text=None):
    """The Delete key in VIEW does SLOT (what its Remove button does, to the selected rows)."""
    from PySide6.QtGui import QAction, QKeySequence
    action = QAction(text or tr("Remove…"), view)
    action.setObjectName("deleteAction")
    action.setShortcuts([key for key in QKeySequence.keyBindings(QKeySequence.StandardKey.Delete) if not key.isEmpty()]
                        or [QKeySequence("Del")])
    action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    action.triggered.connect(lambda _=False: slot())
    view.addAction(action)
    return action


def one_only(view, buttons, none=None):
    """BUTTONS act on one row of VIEW: greyed out (saying why) while several are selected - and, with NONE (the
    reason: "Select a server first."), while none is: never a box after the click (audit r4 P16)."""
    def update():
        count = len(selected_rows(view))
        for button in buttons:
            if button is not None and not held(button):
                set_enabled(button, count == 1 if none else count <= 1,
                            tr("Acts on one row: {count} are selected.", count=count) if count > 1 else
                            none if count == 0 else None)
    view.itemSelectionChanged.connect(update) if hasattr(view, "itemSelectionChanged") else \
        view.selectionModel().selectionChanged.connect(lambda *_: update())
    if none:
        update()
    return update


def some_only(view, buttons, none):
    """BUTTONS act on the rows of VIEW that are selected (one or several): greyed out, saying NONE, while none is."""
    def update():
        count = len(selected_rows(view))
        for button in buttons:
            if button is not None and not held(button):
                set_enabled(button, count >= 1, none if count == 0 else None)
    view.itemSelectionChanged.connect(update) if hasattr(view, "itemSelectionChanged") else \
        view.selectionModel().selectionChanged.connect(lambda *_: update())
    update()
    return update


def run_each(function, items, *, done, owner=None, source=None, timeout=None, work=True):
    """FUNCTION(ITEM) for each of ITEMS, one after the other in one background() thread (never at once: the same
    sandbox-ai, the same files); DONE([(item, result, error), ...]) on the GUI thread, in the order of ITEMS - an
    exception of one is its error, the others go on. TIMEOUT is for all of them together."""
    items = list(items)
    from . import again

    def handled(outcomes):
        # (a fix met while DONE runs does only the items that failed again, not the ones that are done)
        bad = [item for item, result, error in outcomes if error is not None and not isinstance(error, TimeoutError)
               or isinstance(result, tuple) and len(result) == 3 and result[0] != 0]
        retry = (lambda: run_each(function, bad, done=done, owner=owner, source=source, timeout=timeout,
                                  work=work)) if bad else again.current()
        with again.acting(retry):
            done(outcomes)

    def each():
        outcomes = []
        for item in items:
            try:
                outcomes.append((item, function(item), None))
            except Exception as exc:  # noqa: BLE001 - the next one still runs; said in DONE
                outcomes.append((item, None, exc))
        return outcomes
    return background(each, owner=owner, source=source, work=work, timeout=timeout,
                      what=f"{describe(function)} for each of {len(items)}: " + applog.argv_text(
                          [str(i) for i in items[:6]], 200) + (" …" if len(items) > 6 else ""),
                      done=lambda result, error: handled(
                          result if error is None else [(i, None, error) for i in items]))


PARALLEL = 4  # run_parallel: at most this many at once (each a sandbox-ai command, maybe over SSH)


def run_parallel(function, items, *, done, owner=None, limit=PARALLEL, timeout=None, work=True, started=None,
                 ended=None, runner=None):
    """FUNCTION(ITEM) for each of ITEMS side by side, at most LIMIT at once, each in a background() call of its own
    (TIMEOUT each) - for what acts on different things (the stops of several starts: 0.2.92, the user 2026-12-31: "why
    always wait?"); run_each for what must go one after the other. STARTED(item) when one begins, ENDED(item, result,
    error) when it ends (GUI thread); DONE([(item, result, error), ...]) once all ended, in the order of ITEMS - an
    exception of one is its error, the others go on. RUNNER: background() by default (a page's own: ui_hooks).
    Returns the number begun at once."""
    items = list(items)
    from . import again
    if not items:
        done([])
        return 0
    outcomes, waiting, left = [None] * len(items), list(range(len(items))), [len(items)]

    def handled():
        bad = [item for item, result, error in outcomes if error is not None and not isinstance(error, TimeoutError)
               or isinstance(result, tuple) and len(result) == 3 and result[0] != 0]
        retry = (lambda: run_parallel(function, bad, done=done, owner=owner, limit=limit, timeout=timeout, work=work,
                                      started=started, ended=ended, runner=runner)) if bad else again.current()
        with again.acting(retry):
            done(outcomes)

    def begin():
        index = waiting.pop(0)
        item = items[index]

        def finished(result, error):
            outcomes[index] = (item, result, error)
            left[0] -= 1
            try:
                if ended is not None:
                    ended(item, result, error)
            finally:  # (the next one begins, and DONE comes, whatever ENDED did)
                if waiting:
                    begin()
                elif not left[0]:
                    handled()
        if started is not None:
            started(item)
        (runner or background)(function, item, owner=owner, work=work, timeout=timeout, done=finished,
                   what=f"{describe(function)} for {applog.argv_text([str(item)], 120)} (one of {len(items)}, side "
                        "by side)")
    first = min(max(1, limit), len(items))
    for _ in range(first):
        begin()
    return first


def failed(outcomes):
    """(item, why) of each of run_each's OUTCOMES that failed: an exception, or a (status, out, err) result with a
    status other than 0, or a result of False."""
    found = []
    for item, result, error in outcomes:
        if error is not None:
            found.append((item, str(error)))
        elif isinstance(result, tuple) and len(result) == 3 and result[0] != 0:
            found.append((item, (str(result[2] or "") + str(result[1] or "")).strip() or
                          tr("exit status {status}", status=result[0])))
        elif result is False:
            found.append((item, tr("not done")))
    return found


def report_each(parent, title, outcomes, name_of=str, modal=False):
    """What run_each's OUTCOMES did, in one message: nothing when all went well, else which failed and why (each by
    NAME_OF(item), its last lines) and how many went well. Returns the items that failed."""
    failures = failed(outcomes)
    if not failures:
        return []
    lines = []
    for item, why in failures:
        last = [line for line in why.strip().splitlines() if line.strip()][-3:]
        lines.append(f"- {name_of(item)}: " + " / ".join(last))
    text = tr("{failed} of {count} failed:", failed=len(failures), count=len(outcomes)) + "\n" + "\n".join(lines)
    warn(parent, title, text, modal=modal)
    return [item for item, _ in failures]


def busy(owner):
    """True while background() calls of OWNER run (reads too), or its Task runs."""
    task = getattr(owner, "task", None)
    return getattr(owner, "_background", 0) > 0 or (isinstance(task, Task) and task.running)


def working(owner):
    """True while OWNER has work running that a human started (background(work=True), a Task's job that is work):
    what the window's busy bar shows and closing the window asks about. Reads and polls never count."""
    task = getattr(owner, "task", None)
    return getattr(owner, "_work", 0) > 0 or (isinstance(task, Task) and task.running and task.work)


class Activity(QObject):
    """changed: a page's background() call or Task began or ended (the window shows what runs, with a busy bar)."""
    changed = Signal()


_activity = []


def activity():
    if not _activity:
        _activity.append(Activity())
    return _activity[0]


ANSI = re.compile(r"\x1b(?:\[[0-9;?]*[ -/]*[@-~]|\][^\x07\x1b\n]*(?:\x07|\x1b\\)?|[@-Z\\-_])")


def output_text(text):
    """What a command wrote, for a plain-text output area: terminal escapes (colours, cursor moves) left out, a
    carriage return (a progress line drawn again) as a new line, other control characters dropped."""
    text = ANSI.sub("", str(text)).replace("\r\n", "\n").replace("\r", "\n")
    return "".join(c for c in text if c in "\n\t" or (ord(c) >= 32 and ord(c) != 127 and not 0x80 <= ord(c) < 0xa0))


DETAILS_LIMIT = 300000  # characters of a details window: the end of a longer output (what a command said last)
DETAILS_LINE = 4000  # characters of one line of it: a line of megabytes makes a text area crawl
# What sandbox/hosts.py printable() made of the output a host's command wrote (`hosts install|uninstall --json`): the
# escape character as the text \x1b, a carriage return as \x0d, the bell that ends a title as \x07.
ESCAPED = re.compile(r"\\x(1b|0d|07)")


def screen_text(text):
    """What a command wrote, as a terminal would show it at the end: escapes left out (also those the core made
    printable: the text \\x1b), a line drawn over itself (progress: "40%\\r80%") its last state, other control
    characters dropped; bounded (DETAILS_LIMIT, DETAILS_LINE) - details windows, copied output."""
    text = str(text)
    if len(text) > 4 * DETAILS_LIMIT:  # (the end only: nothing before it is looked at)
        text = text[-4 * DETAILS_LIMIT:]
    text = ESCAPED.sub(lambda found: {"1b": "\x1b", "0d": "\r", "07": "\x07"}[found.group(1)], text)
    lines = ANSI.sub("", text).replace("\r\n", "\n").split("\n")
    kept = [([part for part in line.split("\r") if part] or [""])[-1] for line in lines]
    kept = [line if len(line) <= DETAILS_LINE else line[:DETAILS_LINE] + "…" for line in kept]
    shown = output_text("\n".join(kept))
    return shown if len(shown) <= DETAILS_LIMIT else "…\n" + shown[-DETAILS_LIMIT:]


def outcome(result, error):
    """(exit status, stdout, stderr) of a background SandboxAI.call: an exception counts as a failure."""
    return result if error is None else (1, "", str(error))


class Task(QWidget):
    """Inline progress of a page's background job: a busy bar, what runs, Cancel, and (OUTPUT True: an output area of
    its own, kept after the end until the next job; or the page's own QPlainTextEdit) what the job's commands write as
    they come (feed(), call_watched()). While it runs, the buttons that started it are disabled and no second job
    starts (run/thread/call_watched return False); results go to DONE(status, out, err) or DONE(result, error), on
    the GUI thread."""
    changed = Signal(bool)
    _fed = Signal(str)  # from the worker thread: queued to the GUI thread
    OUTPUT_LINES = 2000  # lines the output area keeps (the oldest go)

    def __init__(self, parent=None, output=False):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.row = QWidget()
        layout = QHBoxLayout(self.row)
        layout.setContentsMargins(0, 0, 0, 0)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setMaximumWidth(140)
        self.bar.setMaximumHeight(12)
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName(tr("Running"))
        self.label = plain_label(role="secondary")
        self.cancel_button = button(tr("Cancel"), tr("Stop what runs now"), self.cancel)
        layout.addWidget(self.bar)
        layout.addWidget(self.label, 1)
        layout.addWidget(self.cancel_button)
        outer.addWidget(self.row)
        self.output, self.own_output = (output, False) if isinstance(output, QPlainTextEdit) else (None, True)
        if output is True:
            self.output = QPlainTextEdit()
            self.output.setReadOnly(True)
            self.output.setFont(MONO)
            self.output.setMaximumBlockCount(self.OUTPUT_LINES)
            self.output.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
            self.output.setMaximumHeight(160)
            self.output.setAccessibleName(tr("Output"))
            self.output.hide()
            outer.addWidget(self.output)
        self._fed.connect(self._append)
        self.command, self.call, self.source, self.done = None, None, [], None
        self.work = True  # the job that runs is work (an install, a copy), not a read: see working()
        self.cancel_event = threading.Event()
        self.cancelled = False
        self.hide()

    @property
    def running(self):
        return self.command is not None or self.call is not None

    def _begin(self, text, source, cancellable):
        self.began, self.job_text = time.monotonic(), str(text)
        applog.log("INFO" if getattr(self, "work", True) else "DEBUG", "task", f"started: {applog.redact(text)}")
        self.label.setText(text)
        self.cancel_button.setVisible(cancellable)
        self.cancel_button.setEnabled(True)
        self.cancelled = False
        self.source = [w for w in (source if isinstance(source, (list, tuple)) else [source]) if w is not None]
        for widget in self.source:
            widget.setEnabled(False)
        if self.output is not None and self.own_output:
            self.output.clear()
            self.output.hide()
        self.row.show()
        self.show()
        self.changed.emit(True)
        activity().changed.emit()

    def _end(self):
        self.command, self.call = None, None
        for widget in self.source:
            try:
                widget.setEnabled(True)
            except RuntimeError:
                pass
        self.source = []
        self.row.hide()
        if not self.own_output or self.output is None or not self.output.toPlainText():
            self.hide()  # (what it wrote in its own area stays readable until the next job)
        self.changed.emit(False)
        activity().changed.emit()

    def feed(self, text):
        """Output of the job (any thread): shown in the output area, the last line beside the busy bar."""
        try:
            self._fed.emit(str(text))
        except RuntimeError:  # the page is gone (the window closed)
            pass

    @Slot(str)
    def _append(self, text):
        text = output_text(text)
        if not text or self.output is None:
            return
        if self.own_output:
            self.output.show()
        cursor = self.output.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(text)
        self.output.setTextCursor(cursor)
        self.output.ensureCursorVisible()

    def run(self, argv, done, text, source=None, timeout=120, input=None, work=True):
        """ARGV as an AsyncCommand; WORK False: a read (a history, a check), which the window's busy bar and its
        question when it is closed leave out."""
        if self.running:
            return False
        self.work = work
        self.command = AsyncCommand(timeout, self)
        self.done = done
        # (a fix met while its result is handled - the unlock, the update - runs the job once more: audit r8 A8-6)
        self.command.again = lambda: self.run(argv, done, text, source, timeout, input, work)
        self.command.finished.connect(self._command_done)
        self._begin(text, source, True)
        self.command.start(argv, input=input)
        return True

    def _command_done(self, status, out, err):
        done, cancelled = self.done, self.command is not None and self.command.cancelled
        self._ended("cancelled" if cancelled else f"exit status {status}", status != 0 and not cancelled, err)
        self._end()
        if done:
            done(-2 if cancelled else status, out, err)

    def thread(self, function, done, text, source=None, cancellable=False, work=True):
        """FUNCTION(cancelled) in a thread; Cancel sets the event it gets (copies stop at the next chunk)."""
        if self.running:
            return False
        self.work = work
        self.cancel_event = threading.Event()
        self.call = ThreadCall(function, self.cancel_event.is_set, work=work)
        self.done = done
        # (a fix met while its result is handled runs the job once more - audit r8 A8-6)
        self.again = lambda: self.thread(function, done, text, source, cancellable, work)
        self.call.finished.connect(self._thread_done)
        self._begin(text, source, cancellable)
        self.call.start()
        return True

    def call_watched(self, sai, function, done, text, source=None, cancellable=True, errors_only=False):
        """FUNCTION() in a thread, its sandbox-ai commands watched (SandboxAI.watching): what they write (ERRORS_ONLY:
        stderr, beside a --json stdout) comes into the output area as it comes, and Cancel ends the command that runs
        (with everything it started), so FUNCTION gets status backend.CANCELLED from it. DONE(result, error);
        self.cancelled tells a cancelled job."""
        def work(cancelled):
            with sai.watching(output=self.feed, cancelled=cancelled, errors_only=errors_only):
                return function()
        return self.thread(work, done, text, source, cancellable)

    def _ended(self, outcome, failed, err=""):
        """The job's end in the log: what it was, how long it took, how it ended (the tail of its error output)."""
        took = applog.seconds(time.monotonic() - getattr(self, "began", time.monotonic()))
        text = applog.redact(getattr(self, "job_text", ""))
        level = "WARNING" if failed else "INFO" if getattr(self, "work", True) else "DEBUG"
        applog.log(level, "task", f"ended after {took} ({outcome}): {text}" +
                   (f"\n{applog.tail(err)}" if failed and str(err or "").strip() else ""))

    def _thread_done(self, result, error):
        done = self.done
        status = result[0] if isinstance(result, tuple) and result and isinstance(result[0], int) else None
        self._ended("cancelled" if self.cancelled else f"failed: {applog.error_text(error)}" if error is not None
                    else f"exit status {status}" if status is not None else "done",
                    error is not None or (status not in (None, 0) and not self.cancelled),
                    result[2] if status not in (None, 0) and len(result) > 2 else "")
        self._end()
        if done:
            from . import again
            rerun = getattr(self, "again", None)
            failed = rerun is not None and not self.cancelled and again.failed(result, error)
            with again.acting(rerun if failed else again.current(self)), again.handling(rerun if failed else None):
                done(result, error)

    def cancel(self):
        if self.running:
            applog.log("INFO", "task", f"Cancel asked: {applog.redact(getattr(self, 'job_text', ''))}")
        if self.command is not None:
            self.cancelled = True
            self.command.stop()
        elif self.call is not None:
            self.cancelled = True
            self.cancel_event.set()
            self.cancel_button.setEnabled(False)  # once: the job ends at its next look
            self.label.setText(tr("Cancelling…"))


# -- tables --

class _Row:
    """One row of a RowModel: the values as given (formatted only when Qt shows them) and what fill() gave with it."""
    __slots__ = ("values", "color", "tip", "icon", "sort", "index")

    def __init__(self, values, color, tip, icon, sort, index):
        self.values, self.color, self.tip, self.icon, self.sort, self.index = values, color, tip, icon, sort, index


ROW_FLAGS = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
LAYOUT_SIGNATURE = ("QList<QPersistentModelIndex>", "QAbstractItemModel::LayoutChangeHint")  # (a layout signal's hint)


class RowModel(QAbstractTableModel):
    """The rows of a ModelTable as Python lists: Qt asks only for the cells it paints, so 20,000 rows cost one model
    reset instead of 140,000 QTableWidgetItems made on the GUI thread (seconds). The same roles as fill() gives
    a QTableWidget's items: the text (cut at CELL_LIMIT), the tooltip, the colour, the dot, UserRole (the row's
    index in row_keys) and SORT_ROLE."""

    def __init__(self, headers, numeric=(), stretch=None, parent=None):
        super().__init__(parent)
        self.headers, self.numeric, self.stretch, self.rows = list(headers), set(numeric), stretch, []
        self.header_tips = {}  # section: the column title's tooltip (help_view.explain_columns sets them)
        self.sorted_by = (-1, Qt.SortOrder.AscendingOrder)

    def rowCount(self, parent=QModelIndex()):  # noqa: N802
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):  # noqa: N802
        return 0 if parent.isValid() else len(self.headers)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if orientation != Qt.Orientation.Horizontal or not 0 <= section < len(self.headers):
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return self.headers[section]
        if role == Qt.ItemDataRole.ToolTipRole:
            return self.header_tips.get(section)
        return None

    def setHeaderData(self, section, orientation, value, role=Qt.ItemDataRole.EditRole):  # noqa: N802
        """The column titles' tooltips (help_view.explain_columns: a term explains itself on hover)."""
        if orientation != Qt.Orientation.Horizontal or not 0 <= section < len(self.headers) or \
                role != Qt.ItemDataRole.ToolTipRole:
            return False
        self.header_tips[section] = value
        self.headerDataChanged.emit(orientation, section, section)
        return True

    def flags(self, index):
        return ROW_FLAGS  # (a constant: the enum's "|" costs microseconds, and Qt asks for every row it sorts or selects)

    def text(self, row, column):
        value = row.values[column] if column < len(row.values) else None
        if column in self.numeric and isinstance(value, (int, float)) and not isinstance(value, bool):
            return number(value)
        return "" if value is None else str(value)

    def sort_value(self, row, column):
        value = row.values[column] if column < len(row.values) else None
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
        if row.sort and column < len(row.sort) and row.sort[column] is not None:
            return row.sort[column]
        return self.text(row, column).lower()

    def display_text(self, row, column):
        """What row ROW shows in COLUMN (data's DisplayRole, without an index: tables.fit_columns measures with it)."""
        return elide(self.text(self.rows[row], column)) if 0 <= row < len(self.rows) else None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        row, column = self.rows[index.row()], index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return elide(self.text(row, column))
        if role == Qt.ItemDataRole.ToolTipRole:
            text = self.text(row, column)
            if len(text) > CELL_LIMIT or column == self.stretch or row.tip:
                return safe_tooltip(row.tip if row.tip and column == 0 else text)
            return None
        if role == Qt.ItemDataRole.ForegroundRole:
            return QColor(theme.color(row.color)) if row.color else None
        if role == Qt.ItemDataRole.DecorationRole:
            return theme.dot(row.icon) if column == 0 and row.icon else None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter) if column in self.numeric else None
        if role == Qt.ItemDataRole.UserRole:
            return row.index if column == 0 else None
        if role == SORT_ROLE:
            return self.sort_value(row, column)
        return None

    @staticmethod
    def make_rows(rows, colors=None, tooltips=None, icons=None, sort=None, first=0):
        return [_Row(values, colors[r] if colors else None, tooltips[r] if tooltips else None,
                     icons[r] if icons else None, sort[r] if sort else None, first + r) for r, values in enumerate(rows)]

    def set_rows(self, rows):
        """All rows new (one reset: the selection is gone, fill() selects again by keys), in the order sorted by."""
        self.beginResetModel()
        self.rows = self.ordered(rows, *self.sorted_by)
        self.endResetModel()

    def ordered(self, rows, column, order):
        if column < 0 or column >= len(self.headers):
            return sorted(rows, key=lambda row: row.index)  # the order given to fill()

        def key(row):
            value = self.sort_value(row, column)
            return (0, value, "") if isinstance(value, (int, float)) else (1, 0, text_order(value))
        return sorted(rows, key=key, reverse=order == Qt.SortOrder.DescendingOrder)

    def sort(self, column, order=Qt.SortOrder.AscendingOrder):
        """Sorted in Python (a header click, sortByColumn): the selection and the current row stay on their rows."""
        self.sorted_by = (column, order)
        # (VerticalSortHint: the selection is kept as one index a row, not one a cell - 20,000 rows selected took
        # seconds to sort, and the selection came back cut into a range a row, every later look at it slow)
        hint, signature = QAbstractItemModel.LayoutChangeHint.VerticalSortHint, LAYOUT_SIGNATURE
        self.layoutAboutToBeChanged[signature].emit([], hint)
        before = self.rows
        self.rows = self.ordered(before, column, order)
        self._move_persistent(before)
        self.layoutChanged[signature].emit([], hint)

    def _move_persistent(self, before):
        where = {id(row): position for position, row in enumerate(self.rows)}
        old = self.persistentIndexList()
        new = []
        for index in old:
            position = where.get(id(before[index.row()])) if 0 <= index.row() < len(before) else None
            # (createIndex: index() asks the Python rowCount and columnCount for every one of a selection's cells)
            new.append(self.createIndex(position, index.column()) if position is not None else QModelIndex())
        self.changePersistentIndexList(old, new)

    def remove_where(self, gone):
        """Remove the rows for which GONE(row) is true, block by block (the others keep selection and place)."""
        positions = [position for position, row in enumerate(self.rows) if gone(row)]
        while positions:
            last = positions.pop()
            first = last
            while positions and positions[-1] == first - 1:
                first = positions.pop()
            self.beginRemoveRows(QModelIndex(), first, last)
            del self.rows[first:last + 1]
            self.endRemoveRows()

    def append(self, rows):
        """ROWS at the end (then in the order sorted by, if a column was chosen)."""
        if not rows:
            return
        self.beginInsertRows(QModelIndex(), len(self.rows), len(self.rows) + len(rows) - 1)
        self.rows.extend(rows)
        self.endInsertRows()
        if self.sorted_by[0] >= 0:
            self.sort(*self.sorted_by)


class _Cell:
    """What QTableWidget.item() gives, for a ModelTable's cell: its text and roles (read-only)."""

    def __init__(self, model, row, column):
        self.model, self.index = model, model.index(row, column)

    def text(self):
        return self.model.data(self.index) or ""

    def data(self, role):
        return self.model.data(self.index, role)

    def toolTip(self):  # noqa: N802
        return self.model.data(self.index, Qt.ItemDataRole.ToolTipRole) or ""

    def foreground(self):
        color = self.model.data(self.index, Qt.ItemDataRole.ForegroundRole)
        return QBrush(color) if color is not None else QBrush()


class ModelTable(QTableView):
    """A read-only table for many rows (a folder's 20,000 entries, 5,000 log records): what table() makes, on a
    RowModel. fill(), append_rows(), row_key(), selected_rows(), select_keys() and find_row() work on it as on a
    QTableWidget, and the parts of QTableWidget's interface the pages use (rowCount, item, currentRow,
    setCurrentCell, cellDoubleClicked, itemSelectionChanged) are here too."""
    cellDoubleClicked = Signal(int, int)
    itemSelectionChanged = Signal()
    model_class = RowModel  # (a subclass may keep rows of its own in place: the Files page's "..")

    def __init__(self, headers, numeric=(), stretch=None):
        super().__init__()
        self.rows_model = self.model_class(headers, numeric, stretch, self)
        self.setModel(self.rows_model)
        self.doubleClicked.connect(lambda index: self.cellDoubleClicked.emit(index.row(), index.column()))
        self.selectionModel().selectionChanged.connect(lambda *_: self.itemSelectionChanged.emit())
        # Column widths from the first rows only (resizeColumnToContents asks the model for every row it samples).
        self.verticalHeader().setResizeContentsPrecision(SAMPLED_ROWS)
        self.horizontalHeader().setResizeContentsPrecision(SAMPLED_ROWS)

    def rowCount(self):  # noqa: N802
        return self.rows_model.rowCount()

    def columnCount(self):  # noqa: N802
        return self.rows_model.columnCount()

    def item(self, row, column):
        if 0 <= row < self.rowCount() and 0 <= column < self.columnCount():
            return _Cell(self.rows_model, row, column)
        return None

    def currentRow(self):  # noqa: N802
        index = self.currentIndex()
        return index.row() if index.isValid() else -1

    def setCurrentCell(self, row, column):  # noqa: N802
        self.setCurrentIndex(self.rows_model.index(row, column))

    def setSortingEnabled(self, enabled):  # noqa: N802
        """As QTableView's, which sorts again at every call with True: only when it is switched on."""
        if enabled != self.isSortingEnabled():
            super().setSortingEnabled(enabled)


_collators = {}


def collator():
    """A QCollator of the language the app is shown in (ICU on Linux, the system's on macOS), letter case ignored:
    the order of a table's text column when the human sorts it - Polish ą after a and ł after l (not after z, as
    their code points), Finnish å ä ö after z, German ä beside a. One per language, made once."""
    code = i18n.language()
    if code not in _collators:
        from PySide6.QtCore import QCollator, QLocale
        made = QCollator(QLocale({"en": "en_US", "de": "de_DE", "pl": "pl_PL", "fi": "fi_FI"}.get(code, "en_US")))
        made.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        _collators[code] = made
    return _collators[code]


def text_order(text):
    """The key TEXT sorts by in a table: the language's alphabet (collator)."""
    return collator().sortKey(str(text))


class SortItem(QTableWidgetItem):
    """A cell that sorts by its SORT_ROLE value (numbers as numbers, times as times, texts in the language's alphabet:
    collator)."""

    def __lt__(self, other):
        # Never super().__lt__(): PySide6 6.12 dispatches that back into this override - endless recursion while a
        # sorted table re-sorts (the user's log 2026-11-22, the Approvals page every second). Without comparable
        # sort values the texts are compared, as QTableWidgetItem's own operator< does.
        mine, theirs = self.data(SORT_ROLE), other.data(SORT_ROLE)
        if (mine is None) != (theirs is None) and isinstance(mine if theirs is None else theirs, (int, float)):
            # A number before a cell without a sort value ("?", "-"), as a ModelTable sorts (RowModel.ordered):
            # by their texts the language's alphabet put "?" before the digits - the unknown first, and a sorted
            # column's rows moved under a page that sets its cells row by row.
            return theirs is None
        if isinstance(mine, str) and isinstance(theirs, str):
            return collator().compare(mine, theirs) < 0
        if mine is not None and theirs is not None:
            try:
                return bool(mine < theirs)
            except TypeError:
                pass
        return collator().compare(self.text(), other.text()) < 0


def table(headers, multi=False, stretch=None, numeric=(), sortable=True, compact=(), many=False, view=None):
    """A read-only table; STRETCH is the column that takes the free width, NUMERIC columns are right-aligned;
    NUMERIC and COMPACT columns are as wide as their content (tables.py fits the columns at every fill()).
    A SORTABLE table keeps the order fill() was given until the user clicks a column header; rows may then
    be in any order, so pages find what a row stands for with row_key(), never from its position. MANY: for
    thousands of rows (a ModelTable: filled in one step, whatever the number; VIEW: a subclass of it to make)."""
    if many:
        widget = (view or ModelTable)(headers, numeric, stretch)
    else:
        widget = QTableWidget(0, len(headers))
        widget.setHorizontalHeaderLabels(headers)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection if multi
                            else QAbstractItemView.SelectionMode.SingleSelection)
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    widget.verticalHeader().setVisible(False)
    widget.setWordWrap(False)
    widget.setTextElideMode(Qt.TextElideMode.ElideMiddle)
    header = widget.horizontalHeader()
    tables.setup(widget, stretch, set(compact) | set(numeric))
    widget.numeric = set(numeric)
    widget.setSortingEnabled(False)
    header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)  # no column yet: the order given to fill()
    widget.sortable = sortable
    widget.row_keys = []
    widget.setAlternatingRowColors(True)
    widget.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
    return widget


ROW_HEIGHT = 28  # px: a row of one line (table())


def row_lines(view, lines):
    """Every row of VIEW (a table()) LINES lines high: 1, a long text cut in the middle (its whole text on hover);
    2 or more, wrapped over those lines and cut at the end of the last one. The rows keep one height, whatever their
    text: a list read while it fills never jumps (user 2026-12-20: the Approvals page's names and URLs on two lines,
    folded to one by a check box)."""
    lines = max(1, int(lines))
    view.setWordWrap(lines > 1)
    view.setTextElideMode(Qt.TextElideMode.ElideRight if lines > 1 else Qt.TextElideMode.ElideMiddle)
    spacing = view.fontMetrics().lineSpacing()
    height = max(ROW_HEIGHT, lines * spacing + ROW_HEIGHT - spacing)
    header = view.verticalHeader()
    header.setDefaultSectionSize(height)
    if not isinstance(view, ModelTable):  # (a ModelTable's rows take the default: thousands of them)
        for row in range(view.rowCount()):
            if view.rowHeight(row) != height:
                view.setRowHeight(row, height)
    view.row_lines = lines
    view.viewport().update()


def fill(widget, rows, colors=None, tooltips=None, icons=None, sort=None, keys=None):
    """Fill WIDGET with ROWS. COLORS per row: None or a theme colour name ("ok", "warn", "bad", "muted");
    ICONS per row: a theme status for a dot in the first column (stays visible when the row is selected);
    SORT per row: values to sort by, column by column (None: the cell). Long texts are cut, the full text is
    in the tooltip.

    KEYS per row: what the row stands for (any hashable value; default: the text of its first column). The
    row's index in ROWS is kept in Qt.UserRole of its first cell and row_key() gives its key, wherever
    sorting moved the row. The selection follows the keys: a row selected before is selected again, and a
    selected row whose key is gone leaves nothing selected (never the row that took its place)."""
    keys = list(keys) if keys is not None else ["" if not row or row[0] is None else str(row[0]) for row in rows]
    if len(keys) != len(rows):
        raise ValueError("fill: one key per row")
    if isinstance(widget, ModelTable):
        previous = selected_keys(widget)
        widget.row_keys = keys
        widget.rows_model.set_rows(RowModel.make_rows(rows, colors, tooltips, icons, sort))
        if getattr(widget, "sortable", False):
            widget.setSortingEnabled(True)
        if previous:
            select_keys(widget, previous)
        fit_columns(widget)
        return
    previous = selected_keys(widget)
    # The selection is cleared and made again below: whoever follows it (a page's details and buttons: hidden, then shown
    # again, at every refill of a list that changes) is told once, with the selection that is left - and not at all when
    # there was none and is none (measured: 24 Hide and 24 Show of the Approvals page's Details in 6 s).
    selection = widget.selectionModel()
    quiet = selection is not None and bool(previous)
    if quiet:
        selection.blockSignals(True)
    try:
        widget.clearSelection()
        sorting = widget.isSortingEnabled()
        widget.setSortingEnabled(False)
        widget.row_keys = keys
        widget.setRowCount(len(rows))
        for r, row in enumerate(rows):
            _set_row(widget, r, r, row, colors[r] if colors else None, tooltips[r] if tooltips else None,
                     icons[r] if icons else None, sort[r] if sort else None)
        if getattr(widget, "sortable", False) or sorting:
            widget.setSortingEnabled(True)
        if previous:
            select_keys(widget, previous)
    finally:
        if quiet:
            selection.blockSignals(False)
    if quiet:
        widget.viewport().update()  # (the selection model said nothing to the view: what is selected is drawn again)
        widget.itemSelectionChanged.emit()
    fit_columns(widget)


def _set_row(widget, r, index, row, color=None, tip=None, icon=None, sort=None):
    """The cells of the visual row R from ROW; INDEX: its index in widget.row_keys."""
    numeric = getattr(widget, "numeric", set())
    stretch = getattr(widget, "stretch", None)
    # (once for the row: the colour of the theme is looked up and made into a QColor per cell it was asked for, ~15 % of
    # filling a table of 450 rows)
    foreground = QColor(theme.color(color)) if color else None
    for c, value in enumerate(row):
        raw = value
        if c in numeric and isinstance(value, (int, float)) and not isinstance(value, bool):
            text = number(value)
        else:
            text = "" if value is None else str(value)
        item = SortItem(elide(text))
        item.setData(SORT_ROLE, raw if isinstance(raw, (int, float)) and not isinstance(raw, bool) else
                     (sort[c] if sort and c < len(sort) and sort[c] is not None else text.lower()))
        if c in numeric:
            item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if len(text) > CELL_LIMIT or c == stretch or tip:
            item.setToolTip(safe_tooltip(tip if tip and c == 0 else text))
        if foreground is not None:
            item.setForeground(foreground)
        if c == 0 and icon:
            item.setIcon(theme.dot(icon))
        if c == 0:
            item.setData(Qt.ItemDataRole.UserRole, index)
        widget.setItem(r, c, item)


def append_rows(widget, rows, colors=None, keys=(), drop=None):
    """Add ROWS (with their KEYS) to a table fill() filled, at its end, without touching the rows it has; the
    rows whose key DROP(key) says are gone are removed first. The selection stays on its rows. A table
    that has collected many more keys than rows (dropped ones) is better filled again: False then, and
    nothing is done."""
    keys = list(keys)
    if len(keys) != len(rows):
        raise ValueError("append_rows: one key per row")
    known = getattr(widget, "row_keys", None)
    if known is None or len(known) + len(keys) > 2 * (widget.rowCount() + len(keys)) + 1000:
        return False
    if isinstance(widget, ModelTable):
        model = widget.rows_model
        if drop is not None:
            model.remove_where(lambda row: drop(known[row.index]))
        model.append(RowModel.make_rows(rows, colors, first=len(known)))
        known.extend(keys)
        return True
    sorting = widget.isSortingEnabled()
    widget.setSortingEnabled(False)
    if drop is not None:
        gone = [row for row in range(widget.rowCount()) if drop(row_key(widget, row))]
        for row in reversed(gone):
            widget.removeRow(row)
    first = widget.rowCount()
    widget.setRowCount(first + len(rows))
    for offset, row in enumerate(rows):
        _set_row(widget, first + offset, len(known) + offset, row, colors[offset] if colors else None)
    known.extend(keys)
    if getattr(widget, "sortable", False) or sorting:
        widget.setSortingEnabled(True)
    return True


def fit_columns(widget, force=False):
    """Columns as wide as their titles and content, the stretch column takes the rest (tables.fit_columns): in full
    when the first rows arrive, later only wider. Columns the human sized (state.State.table) keep their widths."""
    return tables.fit_columns(widget, force=force)


def selected(widget, column=0):
    """The text of COLUMN in the selected row (read from the row itself, so sorting does not matter)."""
    rows = widget.selectionModel().selectedRows() if widget.selectionModel() else []
    if not rows:
        return None
    item = widget.item(rows[0].row(), column)
    return item.text() if item else None


def selected_rows(widget):
    """The visual rows selected, top to bottom: use row_key() to know what they stand for."""
    selection = widget.selectionModel()
    if selection is None:
        return []
    if not isinstance(widget, ModelTable):
        return sorted(index.row() for index in selection.selectedRows())
    # A ModelTable (whole rows selected, a row's cells alike): by the ranges - Qt's selectedRows() asked the model for
    # every cell's flags in Python, 140,000 calls for 20,000 rows (more than half a second at every Copy, F5, drag ...).
    model = widget.model()
    last, rows, partly = model.columnCount() - 1, set(), set()
    for part in selection.selection():
        if part.parent().isValid():
            continue
        (rows if part.left() <= 0 and part.right() >= last else partly).update(range(part.top(), part.bottom() + 1))
    rows.update(row for row in partly - rows if selection.isRowSelected(row))
    selectable = Qt.ItemFlag.ItemIsSelectable
    return sorted(row for row in rows if model.flags(model.index(row, 0)) & selectable)


def row_data(widget, row, column=0):
    item = widget.item(row, column)
    return item.data(Qt.ItemDataRole.UserRole) if item else None


def row_index(widget, row):
    """The index in the ROWS given to fill() of the visual ROW, or None."""
    if isinstance(widget, ModelTable):
        rows = widget.rows_model.rows
        index = rows[row].index if 0 <= row < len(rows) else None
    else:
        index = row_data(widget, row)
    return index if isinstance(index, int) and 0 <= index < len(getattr(widget, "row_keys", [])) else None


def row_key(widget, row):
    """The key fill() was given for the visual ROW (wherever sorting moved it), or None."""
    index = row_index(widget, row)
    return None if index is None else widget.row_keys[index]


def selected_keys(widget):
    """The keys of the selected rows, top to bottom."""
    keys = (row_key(widget, row) for row in selected_rows(widget))
    return [key for key in keys if key is not None]


def find_row(widget, key):
    """The visual row whose key is KEY, or -1."""
    if isinstance(widget, ModelTable):
        return next((row for row, entry in enumerate(widget.rows_model.rows) if widget.row_keys[entry.index] == key), -1)
    return next((row for row in range(widget.rowCount()) if row_key(widget, row) == key), -1)


def select_keys(widget, keys):
    """Select the rows whose key is in KEYS (only the first of them in a single-selection table)."""
    model, wanted = widget.selectionModel(), list(keys)
    if model is None:
        return
    multi = widget.selectionMode() != QAbstractItemView.SelectionMode.SingleSelection
    flags = QItemSelectionModel.SelectionFlag
    if isinstance(widget, ModelTable):  # one selection of row ranges (selecting 20,000 rows one by one takes long)
        wanted, keys_of, last = set(wanted), widget.row_keys, widget.columnCount() - 1
        rows = [row for row, entry in enumerate(widget.rows_model.rows) if keys_of[entry.index] in wanted]
        rows = rows[:1] if not multi else rows
        if not rows:
            return
        selection, start = QItemSelection(), None
        for position, row in enumerate(rows):
            start = row if start is None else start
            if position + 1 == len(rows) or rows[position + 1] != row + 1:
                selection.select(widget.model().index(start, 0), widget.model().index(row, last))
                start = None
        model.select(selection, flags.ClearAndSelect | flags.Rows)
        # (the keyboard goes on from the row chosen, not from the top of the table it was filled again)
        model.setCurrentIndex(widget.model().index(rows[0], 0), flags.NoUpdate)
        return
    first = True
    for row in range(widget.rowCount()):
        if row_key(widget, row) in wanted:
            model.select(widget.model().index(row, 0),
                         (flags.ClearAndSelect if first else flags.Select) | flags.Rows)
            if first:
                model.setCurrentIndex(widget.model().index(row, 0), flags.NoUpdate)
            first = False
            if not multi:
                break


class BarDelegate(QStyledItemDelegate):
    """A bar in a table cell, from the fraction (0..1) in BAR_ROLE: drawn by the view, so it scrolls and
    selects with its row."""

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        fraction = index.data(BAR_ROLE)
        if not isinstance(fraction, (int, float)):
            return
        rect = option.rect.adjusted(6, option.rect.height() // 2 - 4, -6, -(option.rect.height() // 2 - 4))
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        track = QColor(option.palette.color(QPalette.ColorRole.Mid))
        track.setAlpha(70)
        painter.setBrush(track)
        painter.drawRoundedRect(rect, 3, 3)
        filled = QRect(rect)
        filled.setWidth(max(2, int(rect.width() * max(0.0, min(1.0, fraction)))))
        painter.setBrush(option.palette.color(QPalette.ColorRole.Highlight))
        painter.drawRoundedRect(filled, 3, 3)
        painter.restore()

    def sizeHint(self, option, index):  # noqa: N802
        hint = super().sizeHint(option, index)
        return QSize(max(hint.width(), 120), hint.height())


def bars(widget, column, values):
    """Bars in COLUMN of WIDGET, relative to the largest value (painted by BarDelegate). VALUES are in the
    order of the rows given to fill(), which sorting may have changed on the screen."""
    if not isinstance(widget.itemDelegateForColumn(column), BarDelegate):
        widget.setItemDelegateForColumn(column, BarDelegate(widget))
    largest = max([v for v in values if isinstance(v, (int, float))] or [1]) or 1
    sorting = widget.isSortingEnabled()
    widget.setSortingEnabled(False)  # no row moves while the bars are set
    for row in range(widget.rowCount()):
        index = row_index(widget, row)
        value = values[index] if index is not None and index < len(values) else 0
        item = widget.item(row, column)
        if item is None:
            item = SortItem("")
            widget.setItem(row, column, item)
        item.setText("")
        item.setData(BAR_ROLE, (value or 0) / largest)
        item.setData(SORT_ROLE, value or 0)
    widget.setSortingEnabled(sorting)


class NavDelegate(QStyledItemDelegate):
    """Navigation entries: icon, text and a count as a pill that stays readable when selected."""

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        count = index.data(BADGE_ROLE)
        if not count:
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        text = str(count) if count < 100 else "99+"
        font = QFont(option.font)
        font.setBold(True)
        font.setPointSizeF(max(7.0, option.font.pointSizeF() - 1))
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(text) + 12
        height = painter.fontMetrics().height() + 2
        rect = QRect(option.rect.right() - width - 8, option.rect.center().y() - height // 2, width, height)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#d93025"))
        painter.drawRoundedRect(rect, height / 2, height / 2)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def sizeHint(self, option, index):  # noqa: N802
        hint = super().sizeHint(option, index)
        return QSize(hint.width() + 40, max(38, hint.height()))


# -- layout --

class FlowLayout(QLayout):
    """Lays out widgets in rows that wrap when the window is narrow (button rows, toolbars). An item that wraps itself
    (one of its own, StartControls) and is wider than the row gets the row's width and the height it needs there.
    LINE: its size hint is all in one row (the room it takes where there is enough) - for a flow that is an item of
    another, which places it at its hint; without, its hint is its least size (a page's rows ask no more than that).
    Likewise any item that can be narrower than its hint (a row of a field that shrinks) when the row is narrower.
    FILL: each item as high as its row, at its top (cards: a row of them one block, whatever each one's height)."""

    def __init__(self, parent=None, spacing=6, line=False, fill=False):
        self.items, self.heights, self.minimum, self.line, self.fill = [], {}, None, line, fill
        super().__init__(parent)
        self.gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def invalidate(self):
        """(Qt says so when an item changed - shown, hidden, another size hint: what was measured is measured again;
        Qt asks a page's layouts for their heights dozens of times when the page is shown.)"""
        self.heights, self.minimum = {}, None
        super().invalidate()

    def addItem(self, item):  # noqa: N802
        self.items.append(item)
        self.heights, self.minimum = {}, None

    def addWidget(self, widget):  # noqa: N802
        self.addChildWidget(widget)
        self.addItem(QWidgetItem(widget))

    def addStretch(self):  # noqa: N802 - rows wrap; a stretch has no meaning here
        pass

    def count(self):
        return len(self.items)

    def itemAt(self, index):  # noqa: N802
        return self.items[index] if 0 <= index < len(self.items) else None

    def takeAt(self, index):  # noqa: N802
        self.heights, self.minimum = {}, None
        return self.items.pop(index) if 0 <= index < len(self.items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self):  # noqa: N802
        return True

    def heightForWidth(self, width):  # noqa: N802
        height = self.heights.get(width)
        if height is None:
            if len(self.heights) > 16:
                self.heights.clear()
            height = self.heights[width] = self._layout(QRect(0, 0, width, 0), apply=False)
        return height

    def setGeometry(self, rect):  # noqa: N802
        super().setGeometry(rect)
        self._layout(rect, apply=True)

    def sizeHint(self):  # noqa: N802
        if self.line:
            hints = [item.sizeHint() for item in self.items
                     if item.widget() is None or not item.widget().isHidden()]
            if hints:
                return QSize(sum(h.width() for h in hints) + self.gap * (len(hints) - 1),
                             max(h.height() for h in hints)).expandedTo(self.minimumSize())
        return self.minimumSize()

    def minimumSize(self):  # noqa: N802
        if self.minimum is None:
            size = QSize()
            for item in self.items:
                if item.widget() is None or not item.widget().isHidden():
                    size = size.expandedTo(item.minimumSize())
            self.minimum = size + QSize(2, 2)
        return QSize(self.minimum)

    def _layout(self, rect, apply):
        """The rows' height; APPLY: the items placed, each in the middle of its row's height (a label beside a
        field beside a button share one middle line)."""
        x, y, line = rect.x(), rect.y(), 0
        row = []  # (item, x, size) of the row being filled
        for item in self.items:
            if item.widget() is not None and item.widget().isHidden():
                continue
            hint = item.sizeHint()
            if hint.width() > rect.width() and item.minimumSize().width() < hint.width():
                # Wider than the row, and it can be narrower (it wraps itself, a field shrinks): the row's width, and
                # the height it needs there.
                width = max(rect.width(), item.minimumSize().width())
                hint = QSize(width, item.heightForWidth(width) if item.hasHeightForWidth() else hint.height())
            if x + hint.width() > rect.right() + 1 and line > 0:
                self._place(row, y, line, apply)
                x, y, line, row = rect.x(), y + line + self.gap, 0, []
            row.append((item, x, hint))
            x += hint.width() + self.gap
            line = max(line, hint.height())
        self._place(row, y, line, apply)
        return y + line - rect.y()

    def _place(self, row, y, line, apply):
        if apply:
            for item, x, hint in row:
                if self.fill:
                    item.setGeometry(QRect(x, y, hint.width(), line))
                else:
                    item.setGeometry(QRect(x, y + (line - hint.height()) // 2, hint.width(), hint.height()))


class TwoLineToolButton(QToolButton):
    """A tool button whose text goes onto two lines when the room is narrower than its one line (in a flow row: the
    Board's "Security score: 100 of 100", wider than the rest of its row in a large font). Its size hint is the one
    line; its least width the two lines'; the text it shows follows the width it has (show_for)."""
    wraps = True  # tests/test_layout.py: measured by its height for its width

    def __init__(self, parent=None):
        super().__init__(parent)
        self.whole = ""
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)  # (a tool button's is Fixed)

    def setText(self, text):  # noqa: N802
        self.whole = str(text)
        self.show_for(self.width() if self.isVisible() else None)

    def text(self):
        return self.whole

    def broken(self):
        """The text on two lines: after its first ": ", else at the space nearest its middle (the same text if none)."""
        text = self.whole
        if ": " in text:
            return text.replace(": ", ":\n", 1)
        spaces = [i for i, c in enumerate(text) if c == " "]
        if not spaces:
            return text
        middle = min(spaces, key=lambda i: abs(i - len(text) // 2))
        return text[:middle] + "\n" + text[middle + 1:]

    def hint_for(self, text):
        """Its size hint with TEXT shown: Qt's for the text shown now, less that text's size, plus TEXT's (no setText
        here: Qt asks for hints while it lays out, and a change of text would ask for another layout)."""
        base, metrics = super().sizeHint(), self.fontMetrics()
        shown = metrics.size(Qt.TextFlag.TextShowMnemonic, super().text())
        other = metrics.size(Qt.TextFlag.TextShowMnemonic, text)
        return QSize(base.width() - shown.width() + other.width(), base.height() - shown.height() + other.height())

    def sizeHint(self):  # noqa: N802
        return self.hint_for(self.whole)

    def minimumSizeHint(self):  # noqa: N802
        return self.hint_for(self.broken())

    def hasHeightForWidth(self):  # noqa: N802
        return True

    def heightForWidth(self, width):  # noqa: N802
        return self.hint_for(self.whole if width >= self.sizeHint().width() - 2 else self.broken()).height()

    def show_for(self, width):
        text = self.whole if width is None or width >= self.sizeHint().width() - 2 else self.broken()
        if super().text() != text:
            QToolButton.setText(self, text)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self.show_for(event.size().width())


def compact_combo(combo, chars=24):
    """COMBO no wider than about CHARS characters, whatever its longest item (Qt sizes a combo to its longest item
    otherwise, and a long one makes the whole window wider than the screen): the popup still shows every item in
    full, and each item's full text is its tooltip."""
    from PySide6.QtWidgets import QComboBox
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(chars)
    for index in range(combo.count()):
        if not is_separator(combo, index) and not combo.itemData(index, Qt.ItemDataRole.ToolTipRole):
            combo.setItemData(index, safe_tooltip(combo.itemText(index)), Qt.ItemDataRole.ToolTipRole)
    return combo


def session_order(entries):
    """([running], [stopped], [others]) of ENTRIES, [(title, data, running[, name])]: RUNNING True (what runs now, also
    what is paused), False (what has stopped) or None (no session: a folder, which comes after the stopped ones); each
    group sorted case-insensitively by its NAME (default: the title) - of the same name the order given stays (a
    sandbox's workspace before its HOME)."""
    def key(entry):
        return str(entry[3] if len(entry) > 3 and entry[3] is not None else entry[0]).casefold()
    entries = list(entries)

    def group(wanted):
        return sorted((e for e in entries if (e[2] is None) == (wanted is None) and (wanted is None or bool(e[2]) is wanted)),
                      key=key)
    return group(True), group(False), group(None)


def is_separator(combo, index):
    """Whether item INDEX of COMBO is a separator line (insertSeparator): nothing to choose, nothing to read from."""
    return combo.itemData(index, Qt.ItemDataRole.AccessibleDescriptionRole) == "separator"


_OWN = object()


def fill_session_combo(combo, entries, first=(), last=(), current=_OWN):
    """THE way a combo box lists sessions, sandboxes or runs (and the folders of them): COMBO is emptied and filled
    with FIRST ([(title, data)]: "All sandboxes", the active tab's ...), then ENTRIES, [(title, data, running now[,
    name])] - those that run (or are paused) first, sorted by NAME (default: the title) without regard to case, a
    separator line (insertSeparator: it cannot be chosen, nor reached with the keys or the wheel), those that have
    stopped, sorted the same, then what is no session (a running of None: a folder) -, then LAST. No separator when one of the groups is empty. The choice stays by its DATA
    (CURRENT: the data to keep, default the combo's own now, None: none; never an index: the list changes under it); a choice no
    longer listed is the first item. Signals are not sent while it fills. Code that reads currentIndex() or walks the
    items skips a separator (is_separator; its data is None)."""
    keep = combo.currentData() if current is _OWN else current
    blocked = combo.blockSignals(True)
    try:
        combo.clear()
        for title, data in first:
            combo.addItem(title, data)
        running, stopped, others = session_order(entries)
        for entry in running:
            combo.addItem(entry[0], entry[1])
        if running and stopped:
            combo.insertSeparator(combo.count())
        for entry in [*stopped, *others]:
            combo.addItem(entry[0], entry[1])
        for title, data in last:
            combo.addItem(title, data)
        combo.setCurrentIndex(chosen_index(combo, keep))
    finally:
        combo.blockSignals(blocked)


def chosen_index(combo, wanted):
    """The index of the item of COMBO whose data is WANTED (compared as they are: a tuple stays one), or the first item
    that can be chosen: never a separator (an item without data matches a missing WANTED)."""
    if wanted:
        for index in range(combo.count()):
            if not is_separator(combo, index) and combo.itemData(index) == wanted:
                return index
    return next((i for i in range(combo.count()) if not is_separator(combo, i)), 0)


def tame_combos(root, chars=28):
    """Every combo box below ROOT whose longest item is longer than CHARS characters: compact_combo."""
    from PySide6.QtWidgets import QComboBox
    for combo in root.findChildren(QComboBox):
        if combo.sizeAdjustPolicy() == QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon:
            continue
        longest = max((len(combo.itemText(i)) for i in range(combo.count())), default=0)
        if longest > chars:
            compact_combo(combo, chars)


def name_views(root):
    """Every table, tree or list below ROOT without an accessible name gets the title of the group box it sits in
    (a screen reader says "Plugins, table" instead of only "table"); the pages name their own views, this is the
    fallback for a view added without one."""
    from PySide6.QtWidgets import QAbstractItemView, QComboBox, QGroupBox, QHeaderView
    for view in root.findChildren(QAbstractItemView):
        if view.accessibleName() or isinstance(view, QHeaderView):
            continue
        parent = view.parentWidget()
        while parent is not None and parent is not root and not isinstance(parent, (QGroupBox, QComboBox)):
            parent = parent.parentWidget()
        heading = QGroupBox.title(parent) if isinstance(parent, QGroupBox) else ""  # (a box may shadow title())
        if heading:
            view.setAccessibleName(heading.replace("&", ""))


def keep_room(widget):
    """WIDGET keeps its room while hidden (a line shown only sometimes): what is below it never moves when it comes
    and goes. Returns it."""
    policy = widget.sizePolicy()
    policy.setRetainSizeWhenHidden(True)
    widget.setSizePolicy(policy)
    return widget


class WrappedRows:
    """For a container of rows that wrap (FlowLayout rows, texts that wrap) that stands where only its least size is
    asked for - a splitter's part: its least height is what its rows need at the width it has now (a box layout of
    wrapping rows names one row each, whatever the width), so that the page scrolls up and down instead of laying the
    rows over each other. Mixed in before the widget's class (WrappedBox; hosts_page.WrappedColumn)."""

    def minimumSizeHint(self):  # noqa: N802
        hint = super().minimumSizeHint()
        layout = self.layout()
        if layout is not None and layout.hasHeightForWidth() and self.width() > 0:
            hint.setHeight(max(hint.height(), layout.totalMinimumHeightForWidth(self.width())))
        return hint

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.updateGeometry()  # (the rows wrap at the new width: the height they need is another)


class WrappedBox(WrappedRows, QGroupBox):
    """A group box of rows that wrap, as a part of a splitter (WrappedRows): the Images page's list with its two rows
    of buttons and its status line, which stood on the list in a window narrower than their one row."""


def flow(*widgets):
    holder = QWidget()
    layout = FlowLayout(holder)
    for widget in widgets:
        if widget is not None:
            layout.addWidget(widget)
    holder.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
    return holder


def together(*widgets, spacing=6):
    """WIDGETS side by side as one item of a flow row: when the row wraps they move to the next row together (Undo
    and Redo, zoom out and in) - never the first at the end of one row and the second at the start of the next."""
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    for widget in widgets:
        if widget is not None:
            layout.addWidget(widget)
    holder.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return holder


def card():
    frame = QFrame()
    frame.setProperty("role", "card")
    return frame
