"""A part of widgets.py (see WIDGETS_PARTS: the parts run in its namespace, in order, as if their text stood in it). Text and labels, the explanations, notices, message boxes, the page veil and the dialogs that do not block."""
from __future__ import annotations


MONO = QFont("monospace")
MONO.setStyleHint(QFont.StyleHint.Monospace)
CELL_LIMIT = 300  # characters shown in a table cell; the rest is in its tooltip
TOOLTIP_LIMIT = 2000
SORT_ROLE = Qt.ItemDataRole.UserRole + 7
BAR_ROLE = Qt.ItemDataRole.UserRole + 8
BADGE_ROLE = Qt.ItemDataRole.UserRole + 9
SAMPLED_ROWS = 300  # rows a ModelTable's column widths are measured on
# Tests set this to True or False: confirm() then answers at once, and messages are collected in SHOWN.
AUTO_ANSWER = None
SHOWN = []
# Tests set this to True beside AUTO_ANSWER: a warning is collected in SHOWN and then goes on as without AUTO_ANSWER -
# the fix that takes its place (the unlock, a host's SSH fix) or its box with the fix's button (tests give _box).
AUTO_FIX = None
# (when, title, text) of the last warning a page showed (inform with warning, warn): a start promised to go on that did
# not says it in the tab that promised it (prerequisites.promise_tick). QUESTIONS_OPEN: questions waiting for an answer
# (exec_nonblocking's loops): what a start waits for meanwhile is not taken as stopped.
LAST_WARNING = None
QUESTIONS_OPEN = 0


# -- text --

def safe_tooltip(text, limit=TOOLTIP_LIMIT):
    """TEXT for setToolTip: escaped and marked as rich text, so markup in it is shown, never interpreted."""
    if not text:
        return ""
    text = str(text)
    if len(text) > limit:
        text = text[:limit] + "…"
    return "<p style='white-space:pre-wrap'>" + html.escape(text, quote=False) + "</p>"


def set_sheet(widget, sheet):
    """WIDGET's style sheet is SHEET - set only when it is another: setStyleSheet styles the widget and everything in it
    anew (and asks for their layout) also for the very same text, so a status line coloured at every poll was a layout
    at every poll (flicker review 3; tests/test_no_flash.py: a style sheet is set through this, or guarded by a
    comparison, or where a widget is made)."""
    if widget.styleSheet() != sheet:
        widget.setStyleSheet(sheet)


def shown_as_text(text):
    """TEXT for a place Qt reads as rich text when it looks like markup (Qt.AutoText: the labels of QInputDialog and of
    the static QMessageBox calls): escaped and marked as rich text, so a name an agent or a host chose (a file
    "<b>Allow</b>", a URL) is shown as it is, never interpreted."""
    return "<p style='white-space:pre-wrap'>" + html.escape(str(text), quote=False) + "</p>"


def elide(text, limit=CELL_LIMIT):
    text = str(text)
    return text if len(text) <= limit else text[:limit - 1] + "…"


def number(value):
    """12,345 or 12.345 (German) or 12 345 (Polish, Finnish: a no-break space): thousands separated (l10n.number)."""
    return l10n.number(value)


def ago(seconds):
    """How long ago SECONDS were, in the largest unit that fits: "55 s ago", "3 min ago", "2 h ago", "4 days ago"
    (German "vor 55 Sek.", "vor 3 Min.", "vor 2 Std.", "vor 4 Tagen"): every relative time of the app."""
    try:
        seconds = max(0, int(seconds))
    except (TypeError, ValueError, OverflowError):
        return "?"
    if seconds < 60:
        return tr("{seconds} s ago", seconds=seconds)
    if seconds < 3600:
        return tr("{minutes} min ago", minutes=seconds // 60)
    if seconds < 86400:
        return tr("{hours} h ago", hours=seconds // 3600)
    days = seconds // 86400
    return tr("1 day ago") if days == 1 else tr("{days} days ago", days=days)


LOCAL_TIME_LIMIT = 64  # characters of a "time" that is none (local_time)
# local_time's answers, kept: the Sessions page turns the same start and end times into its rows at every look (3000
# a look with 1500 starts: 20 ms of the GUI thread each time). Keyed by everything the words depend on - the text,
# the seconds, the language, the time zone (as time.tzset() last set it: what localtime() uses) -; at most
# LOCAL_TIMES_KEPT (then begun anew). Performance round 0.2.92.
_local_times, LOCAL_TIMES_KEPT = {}, 4096


def local_time(text, seconds=False):
    """A time as sandbox-ai writes it (UTC, 2026-11-03T10:00:00Z) in local time, or the text itself - for the screen
    (printable) and cut (LOCAL_TIME_LIMIT): review 2026-12-02 r3-10, a value no time that a session's record - which
    its agent can write - made as long as it liked, with control characters."""
    if type(text) is not str or len(text) > LOCAL_TIME_LIMIT:
        return _local_time(text, seconds)
    key = (text, bool(seconds), i18n.language(), time.tzname, time.timezone, time.altzone, time.daylight)
    found = _local_times.get(key)
    if found is None:
        found = _local_time(text, seconds)
        if len(_local_times) >= LOCAL_TIMES_KEPT:
            _local_times.clear()
        _local_times[key] = found
    return found


def _local_time(text, seconds):
    from .backend import parse_time
    moment = parse_time(text)
    if moment is None:
        from .files import printable
        return printable(str(text or "")[:LOCAL_TIME_LIMIT])[:LOCAL_TIME_LIMIT]
    return l10n.date_time(moment, seconds=seconds)


def own_refresh(widget):
    """WIDGET's own read again (`refresh` of the app's code: a method of its class or one set on it), or None - never
    a Qt class's method of that name (QSplitter.refresh, a C++ method that reads nothing: audit r8 A8-7, 40 status
    lines on 10 pages read "again" with it, silently)."""
    found = getattr(widget, "refresh", None)
    if not callable(found):
        return None
    if "refresh" in getattr(widget, "__dict__", {}):
        return found
    for klass in type(widget).__mro__:
        if "refresh" in vars(klass):
            return None if klass.__module__.startswith(("PySide6", "shiboken")) else found
    return found


def page_read(widget):
    """The read again (refresh) of the page WIDGET is on, or None: what a status line's fix runs when it is done."""
    seen = widget.parentWidget() if widget is not None else None
    while seen is not None:
        found = own_refresh(seen)
        if found is not None:
            return found
        if seen.isWindow():  # (a dialog's line is the dialog's: never the read of the page behind it - audit r6 F3)
            return None
        seen = seen.parentWidget()
    return None


def layout_holding(layout, widget, depth=0):
    """(layout, index) of the layout that holds WIDGET itself - LAYOUT or one nested in it, however deep - or None."""
    if layout is None or depth > 12:
        return None
    index = layout.indexOf(widget)
    if index >= 0:
        return layout, index
    for at in range(layout.count()):
        inner = layout.itemAt(at).layout()
        found = layout_holding(inner, widget, depth + 1) if inner is not None else None
        if found is not None:
            return found
    return None


class CornerWatch(QObject):
    """A fix button in a label's own corner was shown or hidden: the label's words take the room that is left."""

    def eventFilter(self, watched, event):  # noqa: N802 - Qt's name
        if event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
            label = self.parent()
            if label is not None and _alive(label):
                label.place_corner()
        return False


class NoticeLabel(QLabel):
    """A label of the app's own (plain_label) that offers the fix of what it says, right beside it (the user
    2026-12-25: "Wir wollen immer direkt aus der App eine Lösung haben!"): while its text says a host's sandbox-ai is
    too old (backend.too_old_said: HostTooOld, a text of too_old_texts, or the update's command named), "Update
    sandbox-ai on HOST" (update_offer.UpdateButton); while it is a host's SSH failure with a fix from here - a changed
    host key, a refused or locked key, no sandbox-ai there (ssh_offer.said_in) - that fix's button
    (ssh_offer.FixButton: the question in place). The button is put after the label in its layout; where it has none
    it can take, a click on the label does it. UPDATE_THEN: what runs after the fix (None: the page's read again -
    page_read -, else it is said as done)."""
    update_then = None
    # NOTICE_ONCE: a colour set_notice gave holds for that text only - the next plain setText is in the label's own
    # colour again (a status line many actions write to: the file manager's, the sessions' logins)
    notice_once = False

    def plain_again(self):
        if self.notice_once and not getattr(self, "_noticed", False) and \
                self.property("role") in NOTICE_ROLES.values():
            self.setProperty("role", self.property("plain_role") or None)
            self.style().unpolish(self)
            self.style().polish(self)

    def setText(self, text):  # noqa: N802
        self.plain_again()
        self.note_host(str(text))
        text = self.without_canary(self.without_block(str(text)))
        super().setText(text)
        self.__dict__["text_then"] = None  # (fix_runs: what the fix of the text before ran after it)
        hook = self.__dict__.get("on_text")  # (a page that follows what its line says: files_denied)
        if hook is not None:
            hook(text)
        own = self.__dict__.get("own_fix")
        self.__dict__["own_entry"] = None
        if own is not None:  # (another text: what the fix was for is not said any more)
            own.hide()
        self.follow_too_old(text)
        self.offer_block()
        self.offer_own_words(text)
        self.follow_cursor()

    own_words_fix = True  # (False: the page has its own Unlock… for what this label says)

    def note_host(self, text):
        """The host the command whose words TEXT holds ran on, kept while the label says them (ran.py: known while
        its result is handled - ran_on - or as what was said lately - ran_lately): its fix runs there, also on a
        page that has no host of its own (unlock_offer.host_of)."""
        from . import ran
        kept = getattr(self, "noted_for", None)
        if kept is not None and kept == text:
            return  # (the same words set again by a poll: whose they are is known since they were first said)
        self.noted_for = text
        self.ran_on, self.ran_lately = (ran.handled(text), ran.lately(text)) if text.strip() else (None, None)
        # (the call whose failure these words say, to run once more after their fix where no page reads again: S7)
        from . import again
        self.said_again = again.failed_call() if text.strip() else None

    def offer_own_words(self, text):
        """What the label's own words name and neither an update nor an SSH fix nor a block of commands reaches
        (audit r4 P15: 13 status lines said the secrets are locked, none had Unlock…): Unlock… for a locked store
        (the store the words name, else the page's host), Free space… for a disk that is full - then the page's
        read again (fix_then). Shown once the label is laid out (showEvent)."""
        self.own_words = None
        if text and getattr(self, "said_canary", None) is not None:
            self.offer_canary()
            return
        if not text or not self.own_words_fix or getattr(self, "too_old", None) or \
                getattr(self, "ssh_problem", None) or getattr(self, "said_block", None) is not None:
            return
        from . import live_fixes, unlock_offer
        paused = live_fixes.PAUSED_SAID.search(text)
        if unlock_offer.locked(text):
            # (a page with its own Unlock… beside its notice - the Board, LLM, a credential tab - shows that one)
            self.own_words = None if unlock_offer.page_unlocks(self) else "locked"
        elif no_room(text):
            self.own_words = "room"
        elif paused is not None and backend_valid_run(paused.group(1)):
            self.own_words = "paused"  # (sandbox-ai's "NAME is paused: resume it first (...)": dead-end round R08)
        if self.own_words is None or unlock_offer.sai_of(self) is None:
            self.own_words = None
            return
        host = unlock_offer.host_of(self)
        go = lambda: self.fix_then()  # noqa: E731 - read when it runs
        if self.own_words == "paused":
            name = paused.group(1)
            self.offer(tr("Resume {name}…", name=name), lambda: live_fixes.resume_then(
                self, unlock_offer.sai_of(self), unlock_offer.host_of(self, text) or host, name, go, tr("Resume"),
                live_fixes.PAUSED_SAID.sub(tr("The sandbox is paused."), text)))
        elif self.own_words == "locked":
            store = unlock_offer.store_host(text, host)
            self.offer(tr("Unlock…"), lambda: unlock_offer.offer(self, unlock_offer.sai_of(self), store, go))
        else:
            self.offer(tr("Free space…") if host == "local" else tr("Free space on {host}…", host=host),
                       lambda: free_space(self, host, go))

    def without_canary(self, text):
        """TEXT as it is shown when it holds sandbox-ai's refusal for a start a canary paused: whose pause it is,
        without the command to type - the canary's own question is the button beside it (offer_own_words; audit r6
        F16: a line showed "sandbox-ai canaries resume NAME" with nothing to press)."""
        self.said_canary = None
        if "canar" not in text:
            return text
        from . import canary_pause
        self.said_canary = canary_pause.said(text)
        self.said_canary_text = text if self.said_canary is not None else None
        return canary_pause.shown(text) if self.said_canary is not None else text

    def offer_canary(self):
        """Resume… beside a line that says a canary paused a start: the canary's question (No first), on yes
        `canaries resume` on the host that said it, then what the line's fix runs."""
        from . import canary_pause, unlock_offer
        sai, text = unlock_offer.sai_of(self), str(self.__dict__.get("said_canary_text") or "")
        if sai is None:
            return
        # (a start that does not run - "was paused": nothing is resumed by the answer, the mark is taken off; and a
        # refusal relayed from a host names whose answer it is)
        ask = canary_pause.question(self, text, lambda: self.fix_then(), unlock_offer.host_of(self), sai)
        if ask is not None:
            self.offer(tr("Answer the canary…") if canary_pause.WAS.search(text) or canary_pause.host_said(text)
                       else tr("Resume…"), ask)

    def without_block(self, text):
        """TEXT as it is shown: the launcher's "What fixes it (copy these lines)" never as it is - its commands are
        the button beside this label (offer_block; said_fix.py), then what was refused again (again.current: the
        action that led to it; none: the page's read)."""
        self.said_block = None
        if "(copy these lines)" not in text:
            return text
        from . import again, said_fix
        fix = said_fix.found(text)
        if fix is not None:
            self.said_block = (fix, text, again.current(self))
        return said_fix.shown(text)

    def block_entry(self):
        """(words, what does it) of the button for the block this label's text carried, or None."""
        block = getattr(self, "said_block", None)
        if block is None:
            return None
        from . import said_fix, unlock_offer
        fix, said, then = block
        sai = unlock_offer.sai_of(self)
        if sai is None:
            return None
        return said_fix.label(said_fix.host_for(fix, self)), lambda: said_fix.run(
            self, sai, said_fix.host_for(fix, self), fix, then or self.fix_then, ask=True, said=said)

    def offer_block(self):
        entry = self.block_entry()
        if entry is not None:
            self.offer(*entry)

    def offer(self, words, run):
        """A button WORDS beside this label that runs RUN - the fix of what the label says now, where the label's
        own words do not carry it (notice_about: a locked store, a full disk); gone with the label's next text."""
        self.__dict__["own_entry"] = (str(words), run)  # (also what a click on the words does: fix_entry)
        self.follow_cursor()
        own = self.beside("own_fix", lambda: QPushButton(parent=self.parentWidget()))
        if own is None:
            return None
        own.setObjectName("own_fix_button")
        own.setText(str(words))
        with contextlib.suppress(RuntimeError, TypeError):
            if own.property("wired"):
                own.clicked.disconnect()
            own.setProperty("wired", True)
        own.clicked.connect(lambda _=False: run())
        own.show()
        return own

    def fix_then(self):
        """What runs after the fix of what the label says: what its page gave (update_then), the page's read again
        (page_read), else the very call whose failure the label says, once more (note_host: a dialog has no refresh
        of its own - audit r5 S7: Update everything… kept "the secrets are locked" after the unlock)."""
        then = self.again_target()
        if then is not None:
            then()

    def fix_runs(self, then):
        """THEN() is what the fix of the text this label says NOW runs (a status line many actions write to: the
        action that just failed, once more) - until its next text."""
        self.__dict__["text_then"] = then
        return self

    def again_target(self):
        """What fix_then runs, or None (nothing reads again: a dead end - the tests' scan allows none): what the
        page gave (update_then); else the very call whose failure the label says, with its own handler (audit r6 F3:
        the page's read did not ask the usage limits, a host's defaults or a tab's store again), and the read of the
        page the label is on (a handler may not take an answer that comes this late: the page's read shows it)."""
        if self.__dict__.get("text_then") is not None:
            return self.__dict__["text_then"]
        if self.update_then is not None:
            return self.update_then
        call, read = self.__dict__.get("said_again"), page_read(self)
        if call is None or read is None:
            return call or read
        return lambda: (call(), read())

    def beside(self, name, make):
        """The button NAME with this label (made by MAKE when it is first needed), wherever the label stands (audit
        r5 S2: a line inside a row, a form or a grid had none): after it in the box layout that holds it - the
        parent's own or one nested in it, however deep - else, in a form row, a grid cell or no layout at all, in the
        label's own corner (its words keep the room beside it: place_corner). None only while the label is not
        placed yet (no parent, or not laid out: looked at again when it is shown)."""
        offer = self.__dict__.get(name)
        if offer is None:
            parent = self.parentWidget()
            if parent is None:
                return None
            held = layout_holding(parent.layout(), self)
            others = sum(1 for other in ("update_offer", "ssh_fix", "own_fix")
                         if other != name and self.__dict__.get(other) is not None)
            if held is not None and hasattr(held[0], "insertWidget") and not self.__dict__.get("cornered"):
                offer = self.__dict__[name] = make()
                held[0].insertWidget(held[1] + 1 + others, offer)
            elif self.isVisible() or self.__dict__.get("shown_once"):
                offer = self.__dict__[name] = make()
                offer.setParent(self)
                offer.setCursor(Qt.CursorShape.ArrowCursor)
                watch = self.__dict__.get("corner_watch")
                if watch is None:
                    watch = self.__dict__["corner_watch"] = CornerWatch(self)
                offer.installEventFilter(watch)
                self.__dict__.setdefault("cornered", []).append(offer)
        return offer

    def place_corner(self):
        """The fix buttons that stand in the label's own corner (beside): at its right edge, the words beside them
        and the label at least as high as they are."""
        inside = [button for button in self.__dict__.get("cornered") or () if _alive(button)]
        shown = [button for button in inside if not button.isHidden()]
        right = self.width()
        for button in reversed(shown):
            size = button.sizeHint()
            right -= size.width()
            button.setGeometry(max(0, right), 0, min(size.width(), self.width()), size.height())
            right -= 6
        room = self.width() - right if shown else 0
        if self.contentsMargins().right() != room:
            self.setContentsMargins(0, 0, room, 0)
        high = max((button.sizeHint().height() for button in shown), default=0)
        if inside and self.__dict__.get("corner_high", 0) != high:
            self.__dict__["corner_high"] = high
            self.setMinimumHeight(max(high, self.__dict__.get("fit_high", 0)))
            self.updateGeometry()

    def resizeEvent(self, event):  # noqa: N802 - Qt's name
        super().resizeEvent(event)
        if self.__dict__.get("cornered"):
            self.place_corner()

    too_old_fix = True  # (False: the label's dialog has its own "Update sandbox-ai on HOST" for what it says)

    def follow_too_old(self, text):
        found = ssh = None
        if text:
            from . import backend
            found = backend.too_old_said(text) if self.too_old_fix else None
            if found is None:
                from . import ssh_offer
                ssh = ssh_offer.said_in(self, text)
        if found is None and ssh is None and getattr(self, "too_old", None) is None \
                and getattr(self, "ssh_problem", None) is None:
            return
        from . import ssh_offer, update_offer
        self.too_old, self.ssh_problem = found, ssh  # (too_old's host None: the page's, read when it is used)
        then = lambda: self.fix_then()  # noqa: E731 - read when it runs: update_then may be set later
        offer = self.beside("update_offer", lambda: update_offer.UpdateButton(self, then, parent=self.parentWidget())) \
            if found else self.__dict__.get("update_offer")
        if offer is not None:
            # (a label's words are the app's own: this machine when they name it - unless a command of another host
            # said them: "… (sandbox-ai update)" of host h1 is h1's update, ran.py)
            offer.show_found(found, text if self.__dict__.get("ran_on") else None)
        fix = self.beside("ssh_fix", lambda: ssh_offer.FixButton(self, then, parent=self.parentWidget())) \
            if ssh else self.__dict__.get("ssh_fix")
        if fix is not None:
            fix.show_for(*(ssh or (None, None)))
        self.follow_cursor()

    def follow_cursor(self):
        """A hand over words whose click does their fix (words_fix)."""
        if not (self.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse):
            self.setCursor(Qt.CursorShape.PointingHandCursor if self.words_fix() else Qt.CursorShape.ArrowCursor)

    def showEvent(self, event):  # noqa: N802 - laid out by now: the button a text set before could not get
        super().showEvent(event)
        self.__dict__["shown_once"] = True
        if getattr(self, "too_old", None) and self.__dict__.get("update_offer") is None or \
                getattr(self, "ssh_problem", None) and self.__dict__.get("ssh_fix") is None:
            self.follow_too_old(getattr(self, "whole", None) or self.text())
        if getattr(self, "said_block", None) is not None and (
                self.__dict__.get("own_fix") is None or self.__dict__["own_fix"].isHidden()):
            self.offer_block()
        elif self.own_words_fix and self.text() and (
                self.__dict__.get("own_fix") is None or self.__dict__["own_fix"].isHidden()):
            self.offer_own_words(getattr(self, "whole", None) or self.text())  # (set before it had a layout or a host)

    def fix_entry(self):
        """(words, what does it) of the fix of what this label says now - the update of a too-old sandbox-ai, a
        host's SSH fix - or None: its entry in the label's context menu, and what a click on the words does where no
        button is beside it."""
        from . import unlock_offer
        if getattr(self, "said_block", None) is not None:
            return self.block_entry()
        if self.__dict__.get("own_entry") is not None:
            return self.__dict__["own_entry"]
        found, ssh = getattr(self, "too_old", None), getattr(self, "ssh_problem", None)
        sai = unlock_offer.sai_of(self) if found or ssh else None
        if sai is not None and found:
            from . import update_offer
            host = update_offer.host_for(found, self, self.text() if self.__dict__.get("ran_on") else None)
            return update_offer.label(host), lambda: update_offer.run(self, sai, host, self.fix_then, found[1])
        if sai is not None and ssh:
            from . import ssh_offer
            return ssh_offer.fix_label(*ssh), lambda: ssh_offer.offer(self, sai, ssh[0], ssh[1], self.fix_then)
        return None

    def words_fix(self):
        """Whether a click on the words does the fix of what they say (fix_entry): always where no button could be
        put with them; else for words that cannot be marked with the mouse (there a click marks)."""
        found, ssh = getattr(self, "too_old", None), getattr(self, "ssh_problem", None)
        if found and self.__dict__.get("update_offer") is None or ssh and self.__dict__.get("ssh_fix") is None \
                or getattr(self, "said_block", None) is not None and self.__dict__.get("own_fix") is None:
            return True
        if not (found or ssh or getattr(self, "said_block", None) is not None
                or self.__dict__.get("own_entry") is not None):
            return False
        return not (self.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse)

    def mousePressEvent(self, event):  # noqa: N802 - a click on the words does the fix, as the button with them
        if event.button() == Qt.MouseButton.LeftButton and self.words_fix():
            entry = self.fix_entry()
            if entry is not None:
                entry[1]()
                return
        super().mousePressEvent(event)


class LoggedLabel(NoticeLabel):
    """A page's status line whose every new text goes into the log (once per change): at INFO - DEBUG for progress
    (a text ending in "…") or a QUIET one, WARNING while it is coloured as an error - from LOG_WHERE (the page).
    What the human read there ("Select files first.", "Cannot open …: Permission denied") can be followed in the
    log.
    FITS: as high as its text wraps to at its width, also at the window's smallest size (a word-wrapped label's own
    minimum is one line: the LLM traffic page's two-line "No LLM traffic recorded yet: ..." was cut to one, CI's
    fonts 2026-11-14)."""
    log_where, quiet, fits = "app", False, False

    def setText(self, text):  # noqa: N802
        text = str(text)
        self.plain_again()
        if text and text != self.text() and not getattr(self, "_noticed", False):
            role = self.property("role") or ""
            # ("Reading…", "Asking box…": progress at DEBUG - it alternates with the outcome at every refresh)
            level = "WARNING" if role == "notice-error" else "DEBUG" if self.quiet or \
                text.rstrip().endswith(("…", "...")) else "INFO"
            applog.log(level, self.log_where, f"status: {said(text)}")
        super().setText(text)
        self.fit()

    def fit(self):
        if not self.fits or not self.isVisible() or self.width() < 50:
            return  # (laid out yet: a hidden label's width is not its page's, its height for it far too high)
        need = self.heightForWidth(self.width()) if self.text() and self.wordWrap() else 0
        if need >= 0:  # (never lower than a fix button in its own corner: NoticeLabel.place_corner)
            self.__dict__["fit_high"] = need
            need = max(need, self.__dict__.get("corner_high", 0))
        if need >= 0 and need != self.minimumHeight():
            self.setMinimumHeight(need)

    def resizeEvent(self, event):  # noqa: N802 - Qt's name
        super().resizeEvent(event)
        self.fit()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.fit()


def key_text(key):
    """KEY (a standard key or "Ctrl+H") as this system writes it (macOS: ⌘F)."""
    from PySide6.QtGui import QKeySequence
    return QKeySequence(key).toString(QKeySequence.SequenceFormat.NativeText)


def plain_label(text="", word_wrap=True, role=None, selectable=False, log=None, fit=False):
    """A label that never interprets its text as HTML (texts from logs and questions come from the agent).
    SELECTABLE: a message, a status or a refusal - its text can be marked and copied (Ctrl+C, its context menu).
    LOG: the page's name in the log - each new text is logged (LoggedLabel). FIT (with LOG): always as high as its
    wrapped text (LoggedLabel.fits) - a status line below a page's part that takes all the room."""
    label = LoggedLabel() if log else NoticeLabel()
    if log:
        label.log_where = str(log)
        label.fits = bool(fit)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(word_wrap)
    label.setText(str(text))
    if role:
        label.setProperty("role", role)
    if selectable:
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                      | Qt.TextInteractionFlag.TextSelectableByKeyboard)
    return label


# The setting explanations ("Show explanations", off by default): the purely explanatory texts of the pages and
# dialogs - a page's intro line, a hint below a form or a table, a "how this works" paragraph - are shown only while
# it is on (user 2026-11-18: "such info texts we don't need in the app"). Never one of them: a warning, an error, a
# refusal, a status or result line, an empty list's line, a note that a choice is dangerous. The (?) buttons and the
# tooltips stay: they are the way to the explanations while the setting is off.
_EXPLAINED = [False]
_EXPLANATIONS = weakref.WeakSet()  # every Explanation made, shown or hidden when the setting changes
_EXPLANATION_LISTENERS = []  # weakref.WeakMethod of callbacks (an explanation that is no label: a wizard's subtitle)


def explanations_shown():
    return _EXPLAINED[0]


def set_explanations_shown(on):
    """Show or hide every explanation of the app at once, live: on every page and in every dialog open now (and in
    those made later, as they are made). A hidden one takes no room: its layout closes the space."""
    on = bool(on)
    if on == _EXPLAINED[0]:
        return
    _EXPLAINED[0] = on
    for label in list(_EXPLANATIONS):
        try:
            label.apply_shown()
        except RuntimeError:  # its C++ side is gone
            _EXPLANATIONS.discard(label)
    for ref in list(_EXPLANATION_LISTENERS):
        method = ref()
        try:
            if method is None:
                raise RuntimeError
            method(on)
        except RuntimeError:
            _EXPLANATION_LISTENERS.remove(ref)


def on_explanations_changed(method):
    """Call the bound METHOD(shown) whenever the setting explanations changes (kept weakly: a page that is gone is
    dropped) - for an explanation that is no label (a wizard page's subtitle). Those gone are dropped here too: they
    went only when the setting changed - every wizard opened left its pages' for good (RAM round 0.2.91)."""
    _EXPLANATION_LISTENERS[:] = [ref for ref in _EXPLANATION_LISTENERS if ref() is not None]
    _EXPLANATION_LISTENERS.append(weakref.WeakMethod(method))


class Explanation(QLabel):
    """A purely explanatory text (widgets.explanation): shown only while the setting explanations is on. What the
    page asks of it (setVisible, show, hide) is kept and applied with the setting: a hint the page hides for a while
    stays hidden when the setting is switched on, and comes back when the page shows it again."""

    def __init__(self, text="", word_wrap=True, selectable=False):
        super().__init__()
        self.wanted = None  # what setVisible asked for (None: as Qt decides, with its parent)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(word_wrap)
        self.setText(str(text))
        self.setProperty("role", "secondary")
        self.setProperty("explanation", True)
        if selectable:
            self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                         | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        _EXPLANATIONS.add(self)
        if not _EXPLAINED[0]:
            QLabel.setVisible(self, False)

    def setVisible(self, visible):  # noqa: N802 - Qt's name; the setting explanations wins
        self.wanted = bool(visible)
        QLabel.setVisible(self, self.wanted and _EXPLAINED[0])
        self.follow_row()

    def apply_shown(self):
        if not _EXPLAINED[0]:
            QLabel.setVisible(self, False)
        elif self.wanted is not False:
            if self.parentWidget() is None:  # not placed yet: shown with its parent later, never as a window
                self.setAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide, False)
            else:
                QLabel.setVisible(self, True)
        self.follow_row()

    def follow_row(self):
        """In a form, the empty label of its row (form.addRow("", explanation)) goes and comes with it: no gap."""
        parent = self.parentWidget()
        form = parent.layout() if parent is not None else None
        if not isinstance(form, QFormLayout):
            return
        buddy = form.labelForField(self)
        if isinstance(buddy, QLabel) and not buddy.text():
            buddy.setVisible(not self.isHidden())


def explanation(text="", word_wrap=True, selectable=False):
    """A purely explanatory text of a page or dialog: a page's intro line, a hint below a form or a table, a "how this
    works" paragraph. Shown only while the setting explanations ("Show explanations") is on; never for a warning, an
    error, a status line or an empty list's line (those are plain_label's, always shown). Plain text, never HTML."""
    return Explanation(text, word_wrap=word_wrap, selectable=selectable)


NOTICE_ROLES = {"ok": "notice-ok", "warn": "notice-warn", "error": "notice-error"}


NOTICE_LEVELS = {"error": "WARNING", "warn": "INFO", "ok": "INFO"}  # a status line's level in the log (else DEBUG)


def log_notice(widget, text, level=None, details=None):
    """A page's status line or notice, as it changes, into the log: an error at WARNING, a warning or a success at
    INFO, any other note at DEBUG."""
    try:
        where = where_of(widget)
    except Exception:  # noqa: BLE001 - a log line must never fail
        where = "app"
    applog.log(NOTICE_LEVELS.get(level, "DEBUG"), where, f"{level or 'note'}: {said(text)}" +
               (f"\n{applog.tail(details)}" if details else ""))


def set_notice(label, text, level=None):
    """TEXT in LABEL, a page's status line, in the colour of LEVEL ("ok", "warn", "error"; None: the label's own,
    e.g. secondary): what went wrong does not look like any other note (design review 0.1.95)."""
    if label.property("plain_role") is None:
        label.setProperty("plain_role", label.property("role") or "")
    role = NOTICE_ROLES.get(level) or label.property("plain_role") or None
    if text and text != label.text():  # (once per change: a page that sets the same line at every poll says it once)
        log_notice(label, text, level)
    label._noticed = True  # (a LoggedLabel: said here already, with its level)
    try:
        label.setText(text)
    finally:
        label._noticed = False
    if label.property("role") != role:
        label.setProperty("role", role)
        label.style().unpolish(label)
        label.style().polish(label)
    return label


NO_ROOM_SAID = re.compile(r"cannot hold the state that is coming|No space left on (?:the )?device|not enough (?:free )?"
                          r"(?:disk )?space|too little room|disk quota exceeded|database or disk is full|"
                          # (sandbox-ai's own words of a full disk: gc, a stop Podman could not do, the launcher's
                          # full_text, uninstall - disk-full audit 2027-01-01: none offered Free space…)
                          r"\bthe disk is full\b|a file system (?:sandbox-ai|Podman) writes is full", re.IGNORECASE)


def backend_valid_run(name):
    from . import backend
    return backend.valid_run(name)


def no_room(text):
    """Whether TEXT says a disk is full: sandbox-ai's words (NO_ROOM_SAID), or the app's own for ENOSPC in any of its
    languages it spoke in this run (files.error_words: "[Errno 28] No space left on device" is said so - weekly review
    R2-C; a language never shown is not read for it: Polish and Finnish took 8.6 MiB at every start)."""
    text = str(text or "")
    if NO_ROOM_SAID.search(text):
        return True
    from .files import OS_ERRORS
    import errno as _errno
    return any(i18n.text_in(code, OS_ERRORS[number]) in text for code in i18n.LANGUAGES if i18n.spoken(code)
               for number in (_errno.ENOSPC, _errno.EDQUOT))


def room_button(box, parent, text, then=None, host=None):
    """When TEXT (a warning's) says a disk is full (no_room): "Free space…" ("Free space on HOST…") in BOX - the
    storage check of HOST (the host the command ran on; None: this machine), then THEN (what failed) once it is
    closed - beside OK, never a line to copy (disk-full audit 2027-01-01: Settings' "Not saved", the Board's "Not
    written", a bulk action's failures offered only OK). The button, or None."""
    if not no_room(text):
        return None
    from . import storage_view, unlock_offer
    sai = unlock_offer.sai_of(parent if _alive(parent) else None)
    if sai is None:
        return None
    host = host or "local"
    button = box.addButton(tr("Free space…") if host == "local" else tr("Free space on {host}…", host=host),
                           QMessageBox.ButtonRole.AcceptRole)
    button.setObjectName("room_offer_button")

    def open_check(*_):
        shown = storage_view.open_dialog(parent.window() if _alive(parent) else None, sai, host)
        finished = getattr(shown, "finished", None)
        if finished is not None and callable(then):
            finished.connect(lambda *_: then())
    button.clicked.connect(open_check)
    return button


def free_space(label, host, then):
    """The storage clean-up of HOST opened for what LABEL says (a disk that is full), then THEN."""
    from . import storage_view, unlock_offer
    shown = storage_view.open_dialog(label.window(), unlock_offer.sai_of(label), host)
    finished = getattr(shown, "finished", None)
    if finished is not None:
        finished.connect(lambda *_: then())


def notice_about(label, said, then=None, host=None, quiet=False):
    """LABEL (a NoticeLabel: a dialog's status line) offers the fix of what SAID says - the words of a failure
    shown below it in a text field, which no fix reaches (audit r3 A6: "… see what sandbox-ai said below."): a
    too-old sandbox-ai's update and a host's SSH fix as beside any notice (follow_too_old), the primary password for
    a locked store, the storage clean-up for a disk that is full - each a button beside LABEL; THEN runs after the
    fix (the command again; None: the page's read). HOST: where the command ran. QUIET: LABEL has no words of its
    own (a text window: it is shown only for its button). True when a fix is offered."""
    from . import backend, said_fix, ssh_offer, unlock_offer
    said, host = str(said or ""), host or unlock_offer.host_of(label, str(said or ""))
    if then is not None:
        label.update_then = then
    go = lambda: label.fix_then()  # noqa: E731
    offered = False
    from . import canary_pause
    if canary_pause.said(said) is not None:
        # (a canary's refusal - of a resume, a copy, a duplicate, an export: its own question, on the right host)
        ask = canary_pause.question(label, said, go, host)
        offered = ask is not None and label.offer(tr("Answer the canary…"), ask) is not None
    elif backend.too_old_said(said) is not None or ssh_offer.problem_of(said, ran_on=host) is not None:
        found = ssh_offer.problem_of(said, ran_on=host)
        if backend.too_old_said(said) is None and found is not None:
            backend.ssh_noted(said, *found)  # (ssh's own words name no host: the command's)
        label.follow_too_old(f"{label.text()}\n{said}")
        offered = bool(getattr(label, "too_old", None) or getattr(label, "ssh_problem", None))
    elif unlock_offer.locked(said):
        store = unlock_offer.store_host(said, host)
        offered = label.offer(tr("Unlock…"), lambda: unlock_offer.offer(
            label, unlock_offer.sai_of(label), store, go)) is not None
    elif said_fix.found(said, host) is not None:
        fix = said_fix.found(said, host)
        where = said_fix.host_for(fix, label, host)
        offered = label.offer(said_fix.label(where), lambda: said_fix.run(
            label, unlock_offer.sai_of(label), where, fix, go, ask=True, said=said)) is not None
    elif no_room(said):
        offered = label.offer(tr("Free space…") if host == "local" else
                              tr("Free space on {host}…", host=host), lambda: free_space(label, host, go)) is not None
    if quiet:
        label.setVisible(False)
    return offered


def text_fix(pane, said, then=None, host=None):
    """The fix of what SAID says - a refusal shown in PANE, a text field (a QPlainTextEdit, MessageText), which no
    fix reaches by itself (audit r8 A8-3, A8-4) - as a button right below PANE (a hidden NoticeLabel's: notice_about):
    Unlock…, Update…, a host's SSH fix, the canary's question, Run in a terminal…, Free space…; then THEN (None: the
    call whose failure it is, once more - again.py - and the page's read). HOST: where it ran (None: found from the
    words, else the page's). Gone with the pane's next text. True when a fix is offered."""
    fix = pane.__dict__.get("fix_line")
    if fix is None:
        # (a row of its own right after PANE - in its layout, or in the splitter it is in: the button stands there)
        parent = pane.parentWidget()
        held = layout_holding(parent.layout(), pane) if parent is not None else None
        if held is not None and not hasattr(held[0], "insertWidget"):
            held = None
        from PySide6.QtWidgets import QSplitter
        if held is None and not isinstance(parent, QSplitter):
            return False
        row = QWidget()
        row.setObjectName("text_fix_row")
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        fix = pane.__dict__["fix_line"] = plain_label("", role="secondary")
        fix.setObjectName("text_fix_line")
        fix.hide()
        line.addWidget(fix)
        line.addStretch(1)
        row.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        row.hide()
        if held is not None:
            held[0].insertWidget(held[1] + 1, row)
        else:
            parent.insertWidget(parent.indexOf(pane) + 1, row)
            parent.setCollapsible(parent.indexOf(row), False)
        pane.__dict__["fix_row"] = row
        changed = getattr(pane, "textChanged", None)
        if changed is not None:  # (another text in the pane: what the fix was for is not said any more)
            changed.connect(lambda: pane.__dict__.get("fix_for") not in (None, pane.toPlainText()) and drop_fix(pane))
    drop_fix(pane)
    said = str(said or "")
    if not said.strip():
        return False
    if then is None:
        from . import again
        call, read = again.failed_call() or again.current(pane), page_read(pane)
        then = (lambda: (call(), read())) if call is not None and read is not None else call or read
    pane.__dict__["fix_for"] = pane.toPlainText() if hasattr(pane, "toPlainText") else None
    row = pane.__dict__["fix_row"]
    row.show()  # (laid out first: the fix's button is put beside the line in it)
    offered = notice_about(fix, said, then=then or (lambda: None), host=host, quiet=True)
    row.setVisible(bool(offered))
    return offered


def drop_fix(pane):
    """The fix text_fix offered below PANE, gone."""
    fix = pane.__dict__.get("fix_line")
    pane.__dict__["fix_for"] = None
    if fix is not None and _alive(fix):
        fix.update_then = None
        fix.setText("")
        fix.hide()
        pane.__dict__["fix_row"].hide()


def refused_in(pane, text, said=None, then=None, host=None):
    """TEXT in PANE (a text field): what could not be done and why - with the fix of what SAID (default TEXT) says
    right below it (text_fix), never only words to read."""
    pane.setPlainText(str(text))
    return text_fix(pane, text if said is None else said, then=then, host=host)


class TextWindow(QDialog):
    """A text whole in a window of its own, to read, mark and copy - the one class of every such window (show_text:
    what a command said; show_text_window: a line cut short). What the text says can be fixed from here - a locked
    store, a too-old sandbox-ai, a host's SSH failure, a full disk, the launcher's lines to copy: the fix's button
    stands in a row of its own below the text (notice_about; a text field alone offers nothing - audit r6 F8:
    "Plugins on HOST: … sandbox-ai secrets unlock" with Close only), on the host the command ran on; then the window
    closes and THEN runs (what led to it, again). ERROR (one line, bold) and WARNINGS stand above the text."""

    def __init__(self, parent, title_text, text, error=None, warnings=(), then=None, mono=False, copy=False):
        from PySide6.QtWidgets import QDialogButtonBox, QPlainTextEdit, QVBoxLayout
        from . import said_fix
        super().__init__(parent)
        self.setWindowTitle(str(title_text))
        self.setObjectName("text_window")
        self.then = then
        layout = QVBoxLayout(self)
        warnings = [str(line) for line in warnings or () if line]
        said = "\n".join(str(line) for line in (error, text, *warnings) if line)
        # (the lines to copy: the button below, never the text)
        error, text = (said_fix.shown(str(error)) or None) if error else None, str(said_fix.shown(str(text)))
        warnings = [line for line in (said_fix.shown(line) for line in warnings) if line]
        self.error_label = self.warning_label = None
        if error:
            self.error_label = notice_label(str(error), "notice-error", bold=True)
            self.error_label.own_words_fix = False  # (the fix row below offers it once)
            layout.addWidget(self.error_label)
        if warnings:
            self.warning_label = notice_label("\n".join(warnings), "notice-warn")
            self.warning_label.own_words_fix = False
            layout.addWidget(bounded(self.warning_label, lines=BOUNDED_LINES))  # (many: they scroll)
        view = self.view = QPlainTextEdit(text)
        view.setReadOnly(True)
        if mono:
            view.setFont(MONO)
        else:
            view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        layout.addWidget(view)
        fix = self.fix_line = plain_label("", role="secondary")
        fix.hide()
        layout.addWidget(fix)
        self.offers = notice_about(fix, said, then=self.fixed, quiet=True)
        buttons = QDialogButtonBox()
        buttons.addButton(tr("Close"), QDialogButtonBox.ButtonRole.RejectRole)
        if copy:
            copied = buttons.addButton(tr("Copy all"), QDialogButtonBox.ButtonRole.ActionRole)
            copied.clicked.connect(lambda: QApplication.clipboard().setText(text))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def fixed(self):
        """The fix of what the text says is done: the window goes, and what led to it runs again."""
        then, self.then = self.then, None
        self.close()
        if then is not None:
            then()


def show_text_window(parent, title_text, text):
    """TEXT whole in a window of its own, to mark and copy (a refusal cut short in a status line)."""
    dialog = TextWindow(parent, title_text, text, copy=True)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.resize(640, 260)
    dialog.show()
    return dialog


class ElidedLabel(NoticeLabel):
    """A one-line label that never asks for more room than ABOUT characters: a longer text is cut with "…" where the
    room ends, whole in its tooltip (a status line under a canvas that does not scroll). As every label of the app's
    own (NoticeLabel) it offers the fix of what its whole text says - a too-old sandbox-ai's update, a host's SSH
    fix - beside it and in its context menu (audit r3 A3: the Sessions page's "HOST: no answer", the Board's
    verdict)."""

    def __init__(self, about=40, role=None):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.about = about
        self.elides = True  # cut on purpose (tests/test_layout.py: not a clipped text)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # Ctrl+C after a click copies the whole text
        if role:
            self.setProperty("role", role)

    def sizeHint(self):  # noqa: N802
        hint = super().sizeHint()
        return QSize(min(hint.width(), self.fontMetrics().averageCharWidth() * self.about), hint.height())

    def minimumSizeHint(self):  # noqa: N802
        return QSize(0, super().minimumSizeHint().height())

    def setText(self, text, whole=None):  # noqa: N802
        """TEXT on the one line; WHOLE (default TEXT: a message of several lines, its line breaks kept) in the
        tooltip, the copy and the window of the whole text."""
        self.note_host(str(whole) if whole else str(text))  # (ran.py: the host whose command said it)
        whole = self.without_block(str(whole) if whole else str(text))  # (said_fix: never the lines to copy)
        whole = self.without_canary(whole)  # (nor a canary refusal's command: its question is the button)
        text = str(text) if "(copy these lines)" not in str(text) and self.said_canary is None \
            else " ".join(whole.split())
        QLabel.setText(self, text)
        self.whole = whole
        self.setToolTip(safe_tooltip(self.whole) if text else "")
        own = self.__dict__.get("own_fix")
        self.__dict__["own_entry"] = None
        if own is not None:
            own.hide()
        self.follow_too_old(self.whole if text else "")
        self.offer_block()
        self.offer_own_words(self.whole if text else "")  # (a locked store, a full disk: r5 S2 - it never looked)

    def whole_text(self):
        return getattr(self, "whole", None) or self.text() if self.text() else ""

    def copy_text(self):
        QApplication.clipboard().setText(self.whole_text())

    def show_whole(self):
        if self.text():
            show_text_window(self, tr("Whole text"), self.whole_text())

    def contextMenuEvent(self, event):  # noqa: N802
        """Copy the whole text (also Ctrl+C after a click), or show it whole in a window to mark a part."""
        extra = getattr(self, "menu_extra", None)  # (the entries of the part this label is in: its buttons' commands)
        if not self.text() and not callable(extra):
            event.ignore()  # (nothing to copy: the part this label is in answers)
            return
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        if self.text():
            if callable(getattr(self, "details", None)):  # (what a double click opens: the same by the menu)
                menu.addAction(tr("Details…"), self.details)
            menu.addAction(tr("Copy"), self.copy_text)
            menu.addAction(tr("Show the whole text…"), self.show_whole)
            fix = self.fix_entry()
            if fix is not None:  # (what fixes what it says: first, as the button beside it)
                first = menu.actions()[0]
                action = QAction(fix[0], menu)
                action.triggered.connect(lambda _=False, run=fix[1]: run())
                menu.insertAction(first, action)
                menu.insertSeparator(first)
        if callable(extra):  # (every list's commands are on the right click: after the label's own)
            if not menu.isEmpty():
                menu.addSeparator()
            context_menu(self, extra(), into=menu)
        if menu.isEmpty():
            menu.deleteLater()
            return
        exec_dropped(menu, event.globalPos())

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        """The whole text in a window; where the page gave DETAILS (a function), its window of the problem instead
        (the Board's verdict: the description, and what fixes it)."""
        if callable(getattr(self, "details", None)) and self.text():
            self.details()
            return
        self.show_whole()

    def keyPressEvent(self, event):  # noqa: N802
        from PySide6.QtGui import QKeySequence
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_text()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):  # noqa: N802
        from PySide6.QtGui import QPainter
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        rect = self.contentsRect()
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, rect.width())
        painter.drawText(rect, int(self.alignment()) | int(Qt.AlignmentFlag.AlignVCenter), text)


def title(text, subtitle=None):
    """The heading of a page: a title and an optional line of explanation (an explanation: shown only while the
    setting explanations is on)."""
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 4)
    layout.setSpacing(2)
    heading = plain_label(text, word_wrap=False, role="title")
    heading.setAccessibleName(text)
    layout.addWidget(heading)
    if subtitle:
        layout.addWidget(explanation(subtitle))
    return box


def section(text):
    return plain_label(text, word_wrap=False, role="section")


def disclosure(widget):
    """WIDGET (a checkable QToolButton that shows or hides something) drawn as a disclosure: an arrow beside its
    text (right: folded, down: open), flat, so its checked state never looks like a button stuck pressed. The
    property "disclosure" marks it (tests/test_buttons.py: the only checkable buttons besides check boxes)."""
    widget.setCheckable(True)
    widget.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    widget.setAutoRaise(True)
    widget.setProperty("disclosure", True)

    def arrow(on):
        widget.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
    widget.toggled.connect(arrow)
    arrow(widget.isChecked())
    return widget


class MoreHeader(QToolButton):
    """The header line of rows folded away (with disclosure(): an arrow, right folded, down open): Space and also
    Enter or Return show or fold them, as on a link; reached with Tab."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)  # its own width, not the row's

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.isAutoRepeat():
            self.click()
            event.accept()
            return
        super().keyPressEvent(event)


def button(text, tooltip, slot=None, role=None, shortcut=None):
    """A push button with a tooltip (every button explains itself) and an optional role (primary, danger)."""
    widget = QPushButton(text)
    widget.setToolTip(safe_tooltip(tooltip))
    if role:
        widget.setProperty("role", role)
    if shortcut:
        widget.setShortcut(shortcut)
    if slot:
        from . import again
        # (again.run: the slot is what a fix met while it runs does again - no "do it again")
        widget.clicked.connect(lambda _=False: again.run(slot))
    return widget


def nav_button(text, tooltip, slot, glyph=None):
    """A button that goes somewhere or does one small thing beside a list (Home, Up, Refresh, New folder): an action,
    never a toggle, and it takes no focus from a click (a focused button looks pressed in some themes, as if Home
    stayed on); Tab still reaches it. GLYPH (a key of theme.GLYPHS): an icon instead of TEXT, which stays its
    accessible name (screen readers, the list's context menu: button_text) - TOOLTIP says what it does; paint_glyph
    draws it in the look's text colour, repaint_glyphs again after a change of theme. The Files page's panes and the
    remote folder chooser use it."""
    widget = button("" if glyph else text, tooltip, slot)
    widget.setCheckable(False)
    widget.setAutoDefault(False)
    widget.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    widget.setAccessibleName(text)
    if glyph:
        widget.glyph = glyph
        paint_glyph(widget)
    return widget


GLYPH_SIZE = 16


def paint_glyph(widget):
    """WIDGET's glyph in the text colour of the look now (again after a change of theme: readable in the dark and
    high-contrast looks), drawn sharp at twice the size too (a HiDPI screen takes that one)."""
    tint = theme.colors()["text"]
    icon = theme.glyph(widget.glyph, tint, GLYPH_SIZE)
    icon.addPixmap(theme.glyph(widget.glyph, tint, 2 * GLYPH_SIZE).pixmap(2 * GLYPH_SIZE, 2 * GLYPH_SIZE))
    widget.setIcon(icon)
    widget.setIconSize(QSize(GLYPH_SIZE, GLYPH_SIZE))


def repaint_glyphs(holder, event):
    """In HOLDER's changeEvent: after another look (EVENT a palette or style change), every nav_button's glyph in
    HOLDER drawn again in its text colour."""
    if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.StyleChange):
        for widget in holder.findChildren(QAbstractButton):
            if getattr(widget, "glyph", None):
                paint_glyph(widget)


class ClickFix(QObject):
    """What a click on a control does while it cannot do its own (set_enabled's FIX): the control stays enabled, its
    tooltip says why, and a click (the mouse, Space or Enter, its shortcut) runs the fix instead of its action."""
    KEYS = (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Select)

    def __init__(self, widget):
        super().__init__(widget)
        self.fix = None
        widget.installEventFilter(self)

    def run(self):
        fix = self.fix
        if fix is not None:
            QTimer.singleShot(0, fix)  # (after the click's own event: a question's loop never runs inside it)

    def eventFilter(self, watched, event):  # noqa: N802 - Qt's name
        if self.fix is None:
            return False
        kind = event.type()
        if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseButtonRelease):
            if event.button() != Qt.MouseButton.LeftButton:
                return False
            if kind == QEvent.Type.MouseButtonRelease and watched.rect().contains(event.position().toPoint()):
                self.run()
            return True
        if kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease) and event.key() in self.KEYS:
            if kind == QEvent.Type.KeyPress and not event.isAutoRepeat():
                self.run()
            return True
        if kind == QEvent.Type.Shortcut:
            self.run()
            return True
        return False


class DisabledFix(QObject):
    """What a click on a greyed field (a combo box, a check box, an input: no button) does while what greys it has a
    fix from here (set_enabled): the field stays disabled - it has nothing to choose yet -, is marked (mark_fix) and
    says so in its tooltip, and a click on it runs the fix. A disabled widget gets no mouse event: its parent does,
    so the filter sits there - also where the field was greyed before it had a parent (a form's row made, then
    added: its ParentChange moves the filter; weekly review R1-B - the Board's greyed fields did nothing on a click).
    (A button stays enabled instead and takes the keyboard too: ClickFix.)"""

    def __init__(self, widget):
        super().__init__(widget)
        self.fix, self.widget, self.holder = None, widget, None
        widget.installEventFilter(self)  # (its ParentChange)
        self.hold(widget.parentWidget())

    def hold(self, holder):
        if holder is self.holder:
            return
        if self.holder is not None:
            try:
                self.holder.removeEventFilter(self)
            except RuntimeError:
                pass
        self.holder = holder
        if holder is not None:
            holder.installEventFilter(self)

    def run(self):
        fix = self.fix
        if fix is not None:
            QTimer.singleShot(0, fix)

    def eventFilter(self, watched, event):  # noqa: N802 - Qt's name
        if watched is self.widget:
            if event.type() == QEvent.Type.ParentChange:
                self.hold(self.widget.parentWidget())
            return False
        if self.fix is None or event.type() != QEvent.Type.MouseButtonRelease or \
                event.button() != Qt.MouseButton.LeftButton:
            return False
        try:
            if self.widget.isEnabled() or self.widget.isHidden():
                return False
            hit = watched.childAt(event.position().toPoint())
        except RuntimeError:  # (the field went with its form)
            return False
        if hit is self.widget or hit is not None and self.widget.isAncestorOf(hit):
            self.run()
            return True
        return False


def fix_of(widget):
    """The fix a click on WIDGET runs now instead of its own action (set_enabled), or None."""
    gate = getattr(widget, "_click_fix", None)
    return gate.fix if gate is not None else None


def FIX_HINT():  # noqa: N802 - a text read when it is shown (the language may change)
    """What a control that offers a fix says below its reason (tooltip, accessible description)."""
    return tr("A click offers the fix here, then goes on.")


def fix_tip(why):
    """WHY with what a click does instead, as the tooltip of a control (or menu entry) that offers its fix."""
    return safe_tooltip(f"{why}\n{FIX_HINT()}")


def mark_fix(widget, on):
    """WIDGET drawn as a control whose click offers a fix first (the property fix="true": theme.fix_mark, a dashed
    border in the status colour "warn" in every theme), or as any other again. Audit r3 A16: such a button looked
    exactly like a normal one, and a click brought a question about something else than its label."""
    if bool(widget.property("fix")) == bool(on):
        return
    widget.setProperty("fix", "true" if on else None)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)


def set_enabled(widget, enabled, why=None, tooltip=None, fix=None):
    """Enable WIDGET; when disabled, its tooltip says why. FIX: what fixes WHY, done from here - the button then
    stays enabled and a click runs FIX instead of its action (ClickFix; never a dead "do X first"); it is marked
    (mark_fix) and its tooltip says that a click offers the fix. A WHY that says a sandbox-ai is too old has its
    update as FIX by itself (update_offer.click_fix: asked once, updated, then the action), one that names a host's
    SSH failure with a fix from here that fix (ssh_offer.click_fix), one that carries its fix (live_fixes.reason: a
    paused start's resume, a restart) that one; FIX False: none, whatever WHY says."""
    button = isinstance(widget, QAbstractButton)
    if fix is False:  # (WHY names an update that is no fix of this button: plainly greyed)
        fix = None
    elif not enabled and why and not button:
        # A field, not a button: it stays greyed, and a click on it offers what WHY names (DisabledFix) - then the
        # page is read again (the field can then be used; there is no action of its own to go on with).
        if fix is None:
            from . import ssh_offer, update_offer
            read = lambda: (page_read(widget) or (lambda: None))()  # noqa: E731
            fix = update_offer.click_fix(widget, why, again=read) or ssh_offer.click_fix(widget, why, again=read)
    elif not enabled and why:
        if fix is None:
            from . import live_fixes
            fix = live_fixes.fix_for(widget, why)  # (a reason that carries its fix: live_fixes.reason)
        if fix is None:
            from . import update_offer
            fix = update_offer.click_fix(widget, why)
        if fix is None:
            from . import ssh_offer
            fix = ssh_offer.click_fix(widget, why)
    else:
        fix = None
    gate = getattr(widget, "_click_fix", None)
    if fix is not None and gate is None:
        gate = widget._click_fix = (ClickFix if button else DisabledFix)(widget)
    if gate is not None:
        gate.fix = fix
        mark_fix(widget, fix is not None)
    widget.setEnabled(bool(enabled) or (fix is not None and button))
    if not hasattr(widget, "_tooltip"):
        widget._tooltip = tooltip if tooltip is not None else widget.toolTip()
    tip = widget._tooltip if enabled or not why else fix_tip(why) if fix is not None else safe_tooltip(why)
    if widget.toolTip() != tip:  # (set again unchanged, Qt sent the widget a ToolTipChange - every look at the list)
        widget.setToolTip(tip)
    described = tip if fix is not None else ""
    if gate is not None and widget.accessibleDescription() != described:
        widget.setAccessibleDescription(described)


# -- dialogs (plain text only) --

# lines, characters in a line: a message beyond either goes to a MessageDialog, whose text scrolls (a QMessageBox grows
# with a list it shows: 24 lines of folders made a box half a screen high)
LONG_MESSAGE = (12, 160)
LONG_WORD = 60  # characters without a space (a URL, a path): a message with one goes to a MessageDialog too
MESSAGE_SIZE = (640, 360)  # the most a MessageDialog's text takes before it scrolls (less on a smaller screen)


def long_message(text):
    """Whether TEXT is too long for a plain message box: a line of more than LONG_MESSAGE characters, more lines
    than it, or a word a line cannot hold (a URL). Such a message is shown in a MessageDialog: wrapped (inside the
    word too), selectable, scrolling beyond a screenful, never cut and never wider than the screen."""
    lines = str(text).split("\n")
    return len(lines) > LONG_MESSAGE[0] or any(len(line) > LONG_MESSAGE[1] for line in lines) or \
        any(len(word) > LONG_WORD for word in str(text).split())


class WrapText(QPlainTextEdit):
    """wrapping_text's field: its size hint is the one given (HINT), not QPlainTextEdit's fixed 256x192."""
    hint = None

    def sizeHint(self):  # noqa: N802
        return self.hint if self.hint is not None else super().sizeHint()


def wrapping_text(text="", role=None):
    """A read-only plain-text field for a message (a refusal of sandbox-ai, a URL in it): it wraps at word
    boundaries and inside a word longer than a line, so it never asks for more width than it gets; it is
    selectable, and Qt never reads its text as rich text. MessageDialog's text; MessageText is the one that
    grows with its text in a page."""
    field = WrapText()
    field.setReadOnly(True)
    field.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse |
                                  Qt.TextInteractionFlag.TextSelectableByKeyboard)
    field.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
    field.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    field.setFrameShape(QFrame.Shape.NoFrame)
    field.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # it wraps: never wider than it is
    field.setStyleSheet("QPlainTextEdit { background: transparent; border: none; }")
    field.document().setDocumentMargin(0)
    if role:
        field.setProperty("role", role)
    field.setPlainText(str(text))
    return field


def text_height(text, font, width):
    """The height TEXT takes in FONT at WIDTH pixels, wrapped as wrapping_text wraps it."""
    document = QTextDocument()
    document.setDefaultFont(font)
    option = document.defaultTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    document.setDefaultTextOption(option)
    document.setDocumentMargin(0)
    document.setPlainText(str(text))
    document.setTextWidth(max(1, width))
    return int(document.size().height()) + 2


class MessageText(QPlainTextEdit):
    """A page's message area for what sandbox-ai said (its refusals, a catalog's problems): wrapping_text that is
    as high as its text at the width it gets, without a scroll bar, so a long one-line refusal with a URL wraps in
    the page instead of widening the window; empty, it takes no room."""

    def __init__(self, text="", role=None, lines=None):
        """LINES: the most lines it is high (a list in a dialog: BOUNDED_LINES); beyond, it scrolls (None: all)."""
        super().__init__()
        self.lines_shown = lines
        field = wrapping_text("", role)  # its settings, taken over
        self.setReadOnly(True)
        self.setTextInteractionFlags(field.textInteractionFlags())
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(field.styleSheet())
        self.document().setDocumentMargin(0)
        field.deleteLater()
        if role:
            self.setProperty("role", role)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff if lines is None else
                                        Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setText(text)

    def setText(self, text):  # noqa: N802 - QLabel's name: the pages set it as they set a label
        text, block = str(text or ""), None
        if "(copy these lines)" in text:  # (the launcher's lines to copy: the button below it - said_fix.py)
            from . import again, said_fix
            fix = said_fix.found(text)
            block = None if fix is None else (fix, text, again.current(self))
            text = str(said_fix.shown(text))
        self.setPlainText(text)
        self.setHidden(not text.strip())
        self.fit()
        self.offer_block(block)
        if block is None and self.parentWidget() is not None:
            # (a locked store, a too-old sandbox-ai, a host's SSH fix, a canary's pause: the same fixes as beside any
            # notice, below the text - audit r8 A8-4: the Kits page and MCP's Check all had text only)
            text_fix(self, text)
        elif self.__dict__.get("fix_line") is not None:
            drop_fix(self)

    def offer_block(self, block):
        """"Run in a terminal…" below this text while its words carried the launcher's fix block (BLOCK: said_fix's
        Fix, the words, what runs again), on the host its page works on; hidden with the next text."""
        self.said_block = block
        button = self.__dict__.get("block_button")
        if block is None:
            if button is not None:
                button.hide()
            return
        from . import said_fix, unlock_offer
        if button is None:
            layout = self.parentWidget().layout() if self.parentWidget() is not None else None
            index = layout.indexOf(self) if layout is not None and hasattr(layout, "insertWidget") else -1
            if index < 0:
                return
            button = self.__dict__["block_button"] = QPushButton(parent=self.parentWidget())
            button.setObjectName("own_fix_button")
            button.clicked.connect(lambda _=False: self.run_block())
            layout.insertWidget(index + 1, button, 0, Qt.AlignmentFlag.AlignLeft)
        button.setText(said_fix.label(said_fix.host_for(block[0], self)))
        button.setVisible(unlock_offer.sai_of(self) is not None)

    def run_block(self):
        block = getattr(self, "said_block", None)
        if block is not None:
            from . import said_fix, unlock_offer
            fix, said, then = block
            said_fix.run(self, unlock_offer.sai_of(self), said_fix.host_for(fix, self), fix,
                         then or page_read(self), ask=True, said=said)

    def text(self):
        return self.toPlainText()

    def needed_height(self, width=None):
        width = self.viewport().width() if width is None else width
        margins = self.contentsMargins()
        return text_height(self.toPlainText(), self.font(), width) + margins.top() + margins.bottom()

    def fit(self):
        """As high as its text needs at its width; while it has no real width yet (not laid out), one line: a height
        for a width of a few pixels would make the window as high as the text is long."""
        if not self.toPlainText():
            height = 0
        elif self.viewport().width() < 8 * max(1, self.fontMetrics().averageCharWidth()):
            height = self.fontMetrics().lineSpacing() + self.contentsMargins().top() + self.contentsMargins().bottom()
        else:
            height = self.needed_height()
        if self.lines_shown is not None:  # (a long one scrolls)
            margins = self.contentsMargins()
            height = min(height, self.lines_shown * self.fontMetrics().lineSpacing() + margins.top() +
                         margins.bottom() + 4)
        if height != self.height() or self.minimumHeight() != height:
            self.setFixedHeight(height)

    def minimumSizeHint(self):  # noqa: N802
        return QSize(0, self.height())

    def sizeHint(self):  # noqa: N802
        return QSize(0, self.height())

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self.fit()


def fit_text(field, text, owner, room_beside=160):
    """FIELD (wrapping_text) showing TEXT given its room in a dialog: as wide as its longest line (at most MESSAGE_SIZE
    and the screen of OWNER less a margin), as high as it needs there (at most MESSAGE_SIZE); beyond that it
    scrolls. Its minimum too: a dialog sized down (by the human, a window manager, a size kept from before) still
    shows the whole text. ROOM_BESIDE: what the dialog takes beside the text (an icon, its margins)."""
    area = screen_area(owner)
    room = area.size() if area is not None else QSize(*MESSAGE_SIZE) * 2
    metrics = field.fontMetrics()
    widest = max((metrics.horizontalAdvance(line) for line in str(text).split("\n")), default=0) + 8
    # (the icon and the margins beside the text: about 80 px; a phone's screen leaves the text the rest)
    width = max(min(widest, MESSAGE_SIZE[0], room.width() - room_beside), min(320, room.width() - 100), 120)
    # (measured a scroll bar narrower, with a line to spare: QPlainTextEdit lays out a little differently)
    height = min(text_height(text, field.font(), width - 24) + metrics.lineSpacing(), MESSAGE_SIZE[1],
                 max(120, room.height() // 2))
    field.setMinimumSize(width, max(height, metrics.lineSpacing()))
    field.hint = QSize(width, max(height, metrics.lineSpacing()))


def notice_label(text, role, bold=False):
    """A wrapped, selectable label in the theme's colour of ROLE (notice-error, notice-warn: theme.py's stylesheet, light
    and dark), BOLD for the reason of a failure."""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setProperty("role", role)
    label.setObjectName(role.replace("-", "_"))
    if bold:
        font = label.font()
        font.setBold(True)
        label.setFont(font)
    return label


class MessageDialog(QDialog):
    """A message box for a long message (long_message): its icon, the text in wrapping_text (wrapped inside a URL
    too, selectable, scrolling beyond MESSAGE_SIZE), the details behind a button, the buttons below. It offers
    what inform() and confirm() use of QMessageBox (addButton, setDefaultButton, setEscapeButton, clickedButton,
    setDetailedText), so a QMessageBox, whose own sizing would cut such a message or shift it out of its place,
    is never asked to show one."""

    def __init__(self, parent, icon, title_text, text, details=None, error=None, warnings=()):
        super().__init__(parent)
        self.setWindowTitle(str(title_text))
        self.setObjectName("message_dialog")
        self.setSizeGripEnabled(True)  # (a long text or its details: the human can make it larger)
        self._clicked, self._escape = None, None
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        pixmap = QLabel()
        standard = {QMessageBox.Icon.Warning: QStyle.StandardPixmap.SP_MessageBoxWarning,
                    QMessageBox.Icon.Question: QStyle.StandardPixmap.SP_MessageBoxQuestion,
                    QMessageBox.Icon.Critical: QStyle.StandardPixmap.SP_MessageBoxCritical}.get(
            icon, QStyle.StandardPixmap.SP_MessageBoxInformation)
        pixmap.setPixmap(self.style().standardIcon(standard).pixmap(32, 32))
        row.addWidget(pixmap, 0, Qt.AlignmentFlag.AlignTop)
        self.text = wrapping_text(text)
        self.text.setObjectName("message_text")
        self.text.setAccessibleName(tr("Message"))
        # The structure of a message (design: the problem is seen at once): ERROR - the reason, first, in the theme's
        # error colour and bold -, the TEXT that goes with it, the WARNINGS below it in the warning colour, the DETAILS
        # behind their button. A message without ERROR and WARNINGS is the text alone, as before.
        column = QVBoxLayout()
        column.setSpacing(8)
        self.error_label = self.warning_label = None
        if error:
            self.error_label = notice_label(str(error), "notice-error", bold=True)
            column.addWidget(self.error_label)
        column.addWidget(self.text, 1)
        if not str(text).strip() and (error or warnings):
            self.text.setVisible(False)
        if warnings:
            self.warning_label = notice_label("\n".join(str(line) for line in warnings), "notice-warn")
            column.addWidget(bounded(self.warning_label, lines=BOUNDED_LINES))  # (many: they scroll)
        row.addLayout(column, 1)
        layout.addLayout(row, 1)
        self.message_row = row
        self.details = None
        self.details_button = QPushButton(tr("Show details…"))
        self.details_button.setAutoDefault(False)  # (Qt made it, hidden, the default: Enter then pressed nothing)
        self.details_button.setVisible(False)
        self.details_button.clicked.connect(self._toggle_details)
        self.buttons = QDialogButtonBox()
        bottom = self.bottom = QHBoxLayout()
        bottom.addWidget(self.details_button)
        bottom.addWidget(self.buttons, 1)
        layout.addLayout(bottom)
        self._fit(str(text))
        if details:
            self.setDetailedText(details)

    def _fit(self, text):
        fit_text(self.text, text, self.parentWidget() or self)

    def addButton(self, text, role):  # noqa: N802
        accepting = role == QMessageBox.ButtonRole.AcceptRole
        found = self.buttons.addButton(str(text), QDialogButtonBox.ButtonRole.AcceptRole if accepting else
                                       QDialogButtonBox.ButtonRole.RejectRole)
        found.clicked.connect(lambda _=False, b=found, a=accepting: self._chosen(b, a))
        return found

    def _chosen(self, chosen, accepting):
        self._clicked = chosen
        (self.accept if accepting else super().reject)()

    def setDefaultButton(self, chosen):  # noqa: N802
        chosen.setDefault(True)
        chosen.setFocus()

    def setEscapeButton(self, chosen):  # noqa: N802
        self._escape = chosen

    def reject(self):
        """Escape or the window closed: the escape button counts as chosen (as in a QMessageBox)."""
        self._clicked = self._escape
        super().reject()

    def clickedButton(self):  # noqa: N802
        return self._clicked

    def setDetailedText(self, details):  # noqa: N802
        details = screen_text(details)
        if self.details is None:
            self.details = WrapText()
            self.details.setReadOnly(True)
            self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse |
                                                 Qt.TextInteractionFlag.TextSelectableByKeyboard)
            self.details.setObjectName("message_details")
            self.details.setAccessibleName(tr("Details"))
            self.details.setFont(MONO)
            # (room for ten lines at least; with the dialog's size it takes what is left)
            self.details.setMinimumHeight(max(120, 10 * self.details.fontMetrics().lineSpacing() + 12))
            self.details.setVisible(False)
            self.layout().insertWidget(1, self.details, 1)
            self.copy_button = QPushButton(tr("Copy all"))
            self.copy_button.setAutoDefault(False)
            self.copy_button.setToolTip(safe_tooltip(tr("Copy the whole output")))
            self.copy_button.setVisible(False)
            self.copy_button.clicked.connect(lambda _=False: QApplication.clipboard().setText(
                self.details.toPlainText()))
            self.bottom.insertWidget(1, self.copy_button)
        # (several lines: output, a table - kept as it is, a scroll bar where it is wider than the window; one line,
        # a command: wrapped, so that it is read whole)
        self.details.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap if "\n" in details.strip("\n") else
                                     QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.details.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.details.setPlainText(details)
        self.details_button.setVisible(True)

    def show_details(self):
        """The details open (a message whose details are what is to be read): as Show details… opens them."""
        if self.details is not None and not self.details.isVisible():
            self._toggle_details()

    def _toggle_details(self):
        """Show or hide the details: the dialog grows by their room (within the screen) and shrinks back, so the
        message, the details and the buttons never lie over each other and the button stays where it can be hit."""
        shown = not self.details.isVisible()
        if shown:
            self._closed_size = self.size()
        self.details.setVisible(shown)
        self.details_button.setText(tr("Hide details…") if shown else tr("Show details…"))
        self.copy_button.setVisible(shown)
        self.layout().setStretch(0, 0 if shown else 1)  # (the room goes to the details: the message keeps its own)
        self.layout().activate()
        if shown:
            area = screen_area(self.parentWidget() or self)
            room = area.size() if area is not None else QSize(*MESSAGE_SIZE) * 2
            wanted = self.sizeHint().expandedTo(self.minimumSizeHint())
            view = self.details
            metrics = view.fontMetrics()
            frame = 2 * view.frameWidth() + 12
            lines = view.toPlainText().split("\n")
            # (the output whole where the screen has room: all its lines and, unwrapped, its widest line; beyond
            # that it scrolls)
            need_height = len(lines) * metrics.lineSpacing() + frame + view.horizontalScrollBar().sizeHint().height()
            more = max(view.minimumHeight(), need_height) - view.height()
            width = max(self.width(), wanted.width())
            if view.lineWrapMode() == QPlainTextEdit.LineWrapMode.NoWrap:
                need_width = max((metrics.horizontalAdvance(line) for line in lines), default=0) + frame + \
                    view.verticalScrollBar().sizeHint().width()
                width = max(width, self.width() - view.width() + need_width)
            self.resize(min(width, room.width()), min(max(self.height() + max(more, 0), wanted.height()),
                                                       room.height()))
            fit_on_screen(self)  # (grown where it stands: its lower edge or its right one may be past the screen's)
        else:
            self.resize(getattr(self, "_closed_size", self.sizeHint()))


def _box(parent, icon, title_text, text, details=None, error=None, warnings=()):
    # (details too: QMessageBox shows them in a small box of a fixed size - the app's own dialog gives them room)
    if long_message(text) or details or error or warnings:
        return MessageDialog(parent, icon, title_text, text, details, error, warnings)
    box = QMessageBox(icon, str(title_text), str(text), QMessageBox.StandardButton.NoButton, parent)
    box.setTextFormat(Qt.TextFormat.PlainText)
    label = box.findChild(QLabel, "qt_msgbox_label")
    if label is not None:
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setOpenExternalLinks(False)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return box


def where_of(parent):
    """The page (or window) a message is shown on, for its log line: its class name - the page's own (SandboxesPage),
    never the scroll area the window keeps it in (every message of a page said "PageScroll")."""
    try:
        page = page_of(parent) if parent is not None else None
        shown = page or parent
        if shown is None:
            return "app"
        inner = shown.widget() if type(shown).__name__ == "PageScroll" and hasattr(shown, "widget") else None
        if inner is None and type(shown).__name__ == "PageScroll":  # (a widget of the page: the page it is on)
            inner = next((w for w in _parents(parent) if type(w).__name__.endswith(("Page", "Dialog"))), None)
        return type(inner or shown).__name__
    except Exception:  # noqa: BLE001 - a log line must never fail
        return "app"


def _parents(widget):
    while widget is not None:
        yield widget
        widget = widget.parentWidget()


def said(text, limit=1200):
    """A message's text for the log (redacted, at most LIMIT characters)."""
    text = applog.redact(text)
    return text if len(text) <= limit else text[:limit - 1] + "…"


def log_message(parent, title_text, text, details=None, warning=False):
    """What a message told the human, into the log: a warning at WARNING (a refusal, a failure: "Not started"), else
    INFO; with the tail of its details."""
    applog.log("WARNING" if warning else "INFO", where_of(parent), f"{'warning' if warning else 'message'} shown: "
               f"{said(title_text, 200)}: {said(text)}" + (f"\n{applog.tail(details)}" if details else ""))


def log_answer(parent, title_text, text, answer):
    """A question and the human's answer, into the log."""
    applog.log("INFO", where_of(parent), f"asked: {said(title_text, 200)}: {said(text, 600)} -> answer: "
               f"{said(answer, 200)}")


def refusal_said(text):
    """Whether TEXT holds a refusal of sandbox-ai's that has a fix from here: a canary's pause, a locked store, the
    lines to copy, a too-old sandbox-ai."""
    from . import backend, canary_pause, said_fix, unlock_offer
    return bool(text) and (canary_pause.said(text) is not None or unlock_offer.locked(text) or said_fix.carries(text)
                           or backend.too_old_said(text) is not None)


def inform(parent, title_text, text, details=None, warning=False, modal=True, details_shown=False, wait=False,
           unlock=None, unlock_host=None, error=None, warnings=()):
    """A message with OK; inform() returns at once - no one waits for an OK (an event loop waiting for it would hold
    back every answer given meanwhile: nested loops return last-in, first-out). MODAL: the page PARENT is on waits
    behind a veil until OK (show_veiled); not MODAL (the outcome of a finished background job): nothing is veiled,
    the Approvals page stays usable while it is open. DETAILS_SHOWN: the details are what the human has to read or
    pass on (the words for a team's lead, a command line), open when the dialog comes up - not behind Show details….
    WAIT: it returns once OK is pressed - only where nothing else runs yet (the app's start, before its window: it
    would end at once otherwise). UNLOCK: what to run once the secrets are unlocked (the failure was a locked store: a
    warning that says so is the primary password's question in its place, whatever UNLOCK is - unlock_at_once).
    UNLOCK_HOST: the host the command that failed ran on, where that is not the page's (a command of this machine on a
    page of another host). A host's SSH failure with a fix (a changed host key, a refused key, no sandbox-ai there) is
    that fix's question in its place too, UNLOCK run after it (ssh_at_once). A warning that says a host's sandbox-ai is
    too old has "Update sandbox-ai on HOST" beside OK (update_offer.box_button): UNLOCK runs again after that update
    too. A warning without UNLOCK: what led to it is found by itself (again.current: the background call that failed,
    the button's slot, the click being delivered to PARENT)."""
    from .files import printable_text
    if warning:
        from . import again as _again
        _again.said()  # (a failure shown here is not shown a second time by what follows a resume: again.SAID)
    if not warning and refusal_said("\n".join(str(part) for part in (error, text, details, *(warnings or ())) if part)):
        warning = True  # (a refusal said through an information box is a warning with its fix: audit r6 F11)
    if warning and unlock is None:
        # What led to this warning, known without the caller saying so (again.py): a fix that takes the warning's
        # place runs it once it is done.
        from . import again
        unlock = again.current(parent)
    # (what sandbox-ai, an agent or a host wrote is in many messages: its control characters shown escaped, whoever
    # put the text together - its line breaks and tabs kept)
    text = printable_text(str(text if text is not None else "").replace("\r\n", "\n").replace("\r", "\n"))
    # (Python's "[Errno 13] Permission denied: '/x'" - the app's own calls, or what sandbox-ai said -: "/x: permission
    # denied" in the app's language; the details keep what was said - weekly review R2-C, B7)
    from .files import errno_said
    text = errno_said(text)
    if warning and error is None:
        # The output of a start that failed (sandbox-ai's "Session failed to start: CAUSE", the warnings below it): its
        # reason first and bold, the warnings in their colour, everything it said behind Details… - never a wall.
        from . import failure
        parts = failure.split(text)
        if parts is not None:
            error, warnings = parts["error"], [*parts["warnings"], *(
                [tr("More warnings in the log: {count}", count=parts["skipped"])] if parts["skipped"] else [])]
            details = details or text
            text = "\n".join(part for part in (parts["lead"], parts["body"]) if part)  # (a caller's lead line on top)
    error = errno_said(printable_text(str(error))) if error else None
    warnings = [errno_said(printable_text(str(line))) for line in warnings or ()]
    if warning and unlock_host is None:
        # Where its fix runs, known without the caller saying so (ran.py): the host the command whose words it shows
        # ran on, else the one PARENT's page, dialog or window works on (audit r5 S1: 68 warnings of the Sessions
        # page named none, and a host's locked store was this machine's question).
        from . import unlock_offer
        unlock_host = unlock_offer.host_of(parent if _alive(parent) else None, "\n".join(
            str(part) for part in (error, text, *warnings, details) if part))
    # The launcher's "What fixes it (copy these lines)" in what is said: never shown as it is - its commands are the
    # button "Run in a terminal…" beside OK (on the host the command ran on), then what failed again (said_fix.py).
    from . import said_fix
    said_block = next((part for part in ("\n".join(line for line in (error, text, *warnings) if line), details)
                       if part and said_fix.carries(part)), None)
    block_fix = None
    if said_block is not None:
        if unlock is None:
            from . import again
            unlock = again.current(parent)
        block_fix = said_fix.found(said_block, unlock_host)
        error, text = (said_fix.shown(error) or None) if error else None, said_fix.shown(text)
        warnings = [line for line in (said_fix.shown(line) for line in warnings) if line]
        details = (said_fix.shown(details) or None) if details else details
        if block_fix is not None:
            text = "\n\n".join(part for part in (text, said_fix.listed(
                block_fix, said_fix.host_for(block_fix, parent, unlock_host))) if part)
        said_fix.SEEN.append((str(title_text), block_fix))
        del said_fix.SEEN[:-64]
    log_message(parent, title_text, "\n".join([line for line in (error, text, *warnings) if line]), details, warning)
    if warning:
        global LAST_WARNING
        LAST_WARNING = (time.monotonic(), str(title_text), "\n".join([line for line in (error, text) if line]))
    if AUTO_ANSWER is not None:
        SHOWN.append((title_text, "\n".join([line for line in (error, text, *warnings) if line]), details))
        if not (warning and AUTO_FIX):
            return
    # sandbox-ai's refusal for a start a canary paused, whatever was asked of it: the canary's own question in its
    # place (canary_pause.at_once: No first; on yes `canaries resume` there, then what failed again)
    if warning:
        from . import canary_pause
        if canary_pause.at_once(parent if _alive(parent) else None,
                                "\n".join(str(part) for part in (error, text, *warnings, details) if part),
                                unlock, unlock_host):
            return
        # (a change to a paused sandbox - "the sandbox is paused: resume it first (sandbox-ai resume NAME)": the
        # resume's question in its place, on the host the command ran on, then what failed again - live audit r6 G4)
        from . import live_fixes
        if live_fixes.paused_at_once(parent if _alive(parent) else None,
                                     "\n".join(str(part) for part in (error, text, *warnings) if part),
                                     unlock, unlock_host):
            return
    # (the whole message: the reason of a failed start, its body and its warnings - the locked store may be any -
    # and its details where only they carry the refusal: audit r8 A8-5, "Remove your image" refused as locked gave
    # [Show details…][OK])
    fixable = offer_text(error, text, warnings, details, unlock_host) if warning else ""
    if warning and unlock_at_once(parent, fixable, unlock, unlock_host, wait):
        return
    # (a host's SSH failure with a fix from here - a changed host key, a refused key, no sandbox-ai there: ssh_offer)
    if warning and not wait and ssh_at_once(parent, fixable, unlock, unlock_host):
        return
    box = _box(parent, QMessageBox.Icon.Warning if warning else QMessageBox.Icon.Information, title_text, text, details,
               error, warnings)
    if warning:  # (a host's sandbox-ai too old: its update right here, then what failed again - update_offer)
        from . import update_offer
        update_offer.box_button(box, parent, fixable, unlock, ran_on=unlock_host)
        with contextlib.suppress(Exception):  # (a host's SSH failure whose fix was not asked in the box's place)
            from . import ssh_offer
            ssh_offer.box_button(box, parent, fixable, unlock, ran_on=unlock_host)
        room_button(box, parent, fixable, unlock, unlock_host)
    if block_fix is not None:
        said_fix.box_button(box, parent, block_fix, unlock, ran_on=unlock_host)
    ok = box.addButton(tr("OK"), QMessageBox.ButtonRole.AcceptRole)
    # (Escape and the window's close are OK, whatever stands beside it: a QMessageBox with two buttons and none of
    # them its escape button ignores both - the warning with "Update sandbox-ai on HOST" could not be closed)
    box.setEscapeButton(ok)
    if wait:
        if details and details_shown and isinstance(box, MessageDialog):
            box.show_details()
        exec_dropped(box)
        return
    (show_veiled if modal else show_modeless)(box)
    if details and details_shown and isinstance(box, MessageDialog):
        box.show_details()


def offer_text(error, text, warnings, details, host=None):
    """What the fixes of a warning read (the unlock, the update, a host's SSH fix): its error, text and warnings -
    and its DETAILS too where only they carry the refusal (a caller that put sandbox-ai's words behind Show details…:
    audit r8 A8-5)."""
    said = "\n".join(str(line) for line in (error, text, *(warnings or ())) if line)
    if not details or refusal_said(said):
        return said
    more = str(details)
    try:
        from . import ssh_offer
        ssh = ssh_offer.problem_of(more, ran_on=host) is not None and ssh_offer.problem_of(said, ran_on=host) is None
    except Exception:  # noqa: BLE001 - no SSH fix read from it then
        ssh = False
    return f"{said}\n{more}" if refusal_said(more) or ssh else said


def warn(parent, title_text, text, details=None, modal=True, details_shown=False, wait=False, unlock=None,
         unlock_host=None, error=None, warnings=()):
    """A warning box. ERROR (the reason, one line), TEXT (what goes with it), WARNINGS (a list of lines) and DETAILS
    are its structure (MessageDialog); the output of a failed start is split into it by itself (failure.split)."""
    inform(parent, title_text, text, details, warning=True, modal=modal, details_shown=details_shown, wait=wait,
           unlock=unlock, unlock_host=unlock_host, error=error, warnings=warnings)


def unlock_at_once(parent, text, then=None, ran_on=None, wait=False):
    """A warning whose TEXT says the secrets are locked (any warning, wherever it comes from) is the primary password's
    question instead (user 2026-12-25: no message with OK and Unlock… first): asked at once (unlock_offer.offer: the
    system it unlocks named in it, a wrong password said in the next question, Cancel ends it), the secrets unlocked
    on the host whose store TEXT is about - the one its command ran on (RAN_ON; None: the host PARENT's page works on)
    unless it names another (unlock_offer.store_host) -, and THEN runs (what failed, once; None: said as
    done). True when it is asked; False (not locked, no SandboxAI to unlock with, or that store was unlocked
    just now and is locked again - a key nothing holds: never a loop of questions): the warning is shown."""
    from . import backend, unlock_offer
    if not unlock_offer.locked(text):
        return False
    sai = unlock_offer.sai_of(parent)
    if sai is None:
        return False
    host = unlock_offer.store_host(text, ran_on or unlock_offer.host_of(parent))
    if backend.SandboxAI.unlocked_recently(host):
        return False
    applog.log("INFO", where_of(parent), f"the secrets on {host} are locked: the primary password is asked")
    if wait:  # (the app's start, nothing else runs yet: asked now)
        unlock_offer.offer(parent, sai, host, then)
    else:  # (inform() returns at once: the question comes up right after)
        QTimer.singleShot(0, lambda: unlock_offer.offer(parent, sai, host, then))
    return True


def ssh_at_once(parent, text, then=None, ran_on=None):
    """A warning whose TEXT is a host's SSH failure with a fix from here is that fix's question instead
    (ssh_offer.at_once: THEN runs once it is fixed). True when it is."""
    try:
        from . import ssh_offer
        return ssh_offer.at_once(parent, text, then, ran_on)
    except Exception as _exc:  # noqa: BLE001 - the warning is shown as it is
        applog.swallowed("widgets", "ssh_at_once: the warning is shown as it is", _exc)
        return False


def question_box(parent, title_text, text, accept, destructive=False, reject=None):
    """(box, accept button) of a question for a caller that does not wait for its answer (it acts on ACCEPT's clicked
    signal; the emergency stop's Lift every cut): the app's message box as confirm() makes it - its text wrapped and
    selectable, a long one in a MessageDialog - REJECT (default Cancel) its default and Escape. Shown by the caller
    (show_modeless)."""
    box = _box(parent, QMessageBox.Icon.Warning if destructive else QMessageBox.Icon.Question, title_text, text)
    yes = box.addButton(accept, QMessageBox.ButtonRole.AcceptRole)
    no = box.addButton(reject or tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
    if destructive:
        yes.setProperty("role", "danger")
    box.setDefaultButton(no)
    box.setEscapeButton(no)
    return box, yes


# The log in a window of its own (set by the main window): Ctrl+Shift+L opens it from any dialog too.
LOG_WINDOW_OPENER = None
LOG_WINDOW_KEYS = "Ctrl+Shift+L"
# The window's emergency stop, its QAction (set by the main window): Ctrl+Shift+X also in a dialog that blocks the
# window (emergency_shortcut).
EMERGENCY_ACTION = None
EMERGENCY_KEYS = "Ctrl+Shift+X"


def on_screen(widget):
    """True while WIDGET is shown and its window is not minimised (in the tray the window is hidden: not shown either).
    What a page only shows (a list, a log, a timeline) is read again meanwhile, every few seconds, for nobody: a
    minimised window's pages count as shown (isVisible); their timers ask this, and read again at their next tick once
    the window is back. The questions are read whatever this says."""
    return widget.isVisible() and not widget.window().isMinimized()


def page_of(widget):
    """The page WIDGET is on, else WIDGET itself when it is no window; None for a window (a dialog of the main window
    veils nothing). The page: the widget directly in a QStackedWidget (a page of the window, of a wizard...) - not in
    a QTabWidget's own: a tab's dialog veils the page the tabs are on (the other tabs would change what it asks
    about), or the tabs as a whole where they lie in a window directly. A widget kept elsewhere for its page (the
    Board's panels in docks of the window) names that page: its attribute veil_page."""
    from PySide6.QtWidgets import QStackedWidget, QTabWidget
    current, tabs, seen = widget, None, set()
    while current is not None and not current.isWindow():
        owner = getattr(current, "veil_page", None)
        if owner is not None and id(owner) not in seen:
            seen.add(id(owner))
            current = owner
            continue
        parent = current.parentWidget()
        if isinstance(parent, QTabWidget):
            tabs = parent  # (the outermost counts)
        elif isinstance(parent, QStackedWidget) and not isinstance(parent.parentWidget(), QTabWidget):
            return current
        current = parent
    if tabs is not None:
        return tabs
    return widget if widget is not None and not widget.isWindow() else None


def veiled_parts(widget):
    """What a dialog of WIDGET veils: its page (page_of) and what the page names besides with veil_also() (the
    Board: its panels in docks of the window), none twice and none inside another. Empty for a window."""
    page = page_of(widget)
    if page is None:
        return []
    also, current, seen = [], widget, set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        named = getattr(current, "veil_also", None)
        if callable(named):
            also = list(named())
            break
        if current is page:
            break
        current = getattr(current, "veil_page", None) or current.parentWidget()
    parts = [page]
    for part in also:
        try:
            if part is not None and not any(p is part or p.isAncestorOf(part) for p in parts):
                parts.append(part)
        except RuntimeError:  # (deleted)
            continue
    return parts


def _alive(widget):
    try:
        from shiboken6 import isValid
    except ImportError:  # pragma: no cover
        return widget is not None
    return widget is not None and isValid(widget)


class PageVeil(QWidget):
    """A translucent cover over the page a dialog came from, while the dialog is open: clicks on the page bring
    the dialog up instead (the page's folder, host or board stay as the question saw them). Disabling the page
    would disable the dialog too (Qt disables child windows with their parent). Nested dialogs of one page share
    one veil. The keyboard does not reach the page either: the focus moves from the page to the veil (and back when
    it goes), Tab stays there, and the page's own shortcuts do nothing meanwhile (the window's own still work)."""

    @classmethod
    def over(cls, page, dialog):
        if page is None:
            return None
        veil = page.findChild(PageVeil, "pageVeil", Qt.FindChildOption.FindDirectChildrenOnly)
        if veil is None:
            veil = cls(page)
        veil.dialogs.append(dialog)
        veil.setGeometry(page.rect())
        veil.show()
        veil.raise_()
        veil.guard_shortcuts()
        veil.take_focus()
        return veil

    def __init__(self, page):
        super().__init__(page)
        self.setObjectName("pageVeil")
        self.dialogs = []
        self.previous = None  # where the focus was in the page: it goes back there
        self.guarded = []  # the page's QActions and QShortcuts held back meanwhile
        self.setCursor(Qt.CursorShape.ForbiddenCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip(tr("A dialog of this page is open: answer it first"))
        page.installEventFilter(self)  # (its own page only: follows its size)
        QApplication.instance().focusChanged.connect(self.focus_moved)

    def guard_shortcuts(self):
        """The page's shortcuts (its QActions and QShortcuts with a key, whatever their context) do nothing while it
        is veiled: their shortcut events are held back here (a filter on each of them, never on the application)."""
        from PySide6.QtGui import QAction, QShortcut
        page = self.parentWidget()
        for found in [*page.findChildren(QAction), *page.findChildren(QShortcut)]:
            keyed = bool(found.shortcuts()) if isinstance(found, QAction) else not found.key().isEmpty()
            if keyed and not any(found is g for g in self.guarded):
                found.installEventFilter(self)
                self.guarded.append(found)

    def take_focus(self):
        """The focus of the page's window, if it is in the page, to the veil (the window gives it back to the veil
        when it is active again)."""
        page = self.parentWidget()
        focus = page.window().focusWidget()
        if focus is not None and focus is not self and page.isAncestorOf(focus):
            if self.previous is None:
                self.previous = focus
            self.setFocus(Qt.FocusReason.OtherFocusReason)

    def focus_moved(self, _old, now):
        """The focus went into the veiled page some other way (Tab from outside it, a widget's setFocus): to the
        veil instead."""
        try:
            page = self.parentWidget()
            if now is not None and now is not self and self.isVisible() and page is not None and \
                    page.isAncestorOf(now):
                self.setFocus(Qt.FocusReason.OtherFocusReason)
        except RuntimeError:  # (deleted meanwhile)
            pass

    def focusNextPrevChild(self, _next):  # noqa: N802
        return True  # Tab stays on the veil

    def eventFilter(self, watched, event):  # noqa: N802
        from PySide6.QtCore import QEvent
        if event.type() == QEvent.Type.Shortcut and watched is not self.parentWidget():
            self.bring_up()  # one of the page's shortcuts: held back
            return True
        if event.type() == QEvent.Type.Resize and watched is self.parentWidget():
            self.setGeometry(watched.rect())
        return False

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        color = QColor(self.palette().color(QPalette.ColorRole.Window))
        color.setAlpha(150)
        painter.fillRect(self.rect(), color)

    def mousePressEvent(self, event):  # noqa: N802
        self.bring_up()
        event.accept()

    def keyPressEvent(self, event):  # noqa: N802
        self.bring_up()
        event.accept()

    def bring_up(self):
        for dialog in reversed(self.dialogs):
            try:
                if dialog.isVisible():
                    dialog.raise_()
                    dialog.activateWindow()
                    return
            except RuntimeError:
                continue

    def release(self, dialog):
        """DIALOG ended; the veil goes with the page's last one (the focus back where it was in the page)."""
        self.dialogs = [d for d in self.dialogs if d is not dialog]
        if self.dialogs:
            return
        try:
            QApplication.instance().focusChanged.disconnect(self.focus_moved)
        except (RuntimeError, TypeError):
            pass
        for guarded in self.guarded:
            if _alive(guarded):
                guarded.removeEventFilter(self)
        self.guarded = []
        try:
            self.setObjectName("")  # (deleted later: a dialog asked meanwhile gets a veil of its own)
            page = self.parentWidget()
            if page is not None:
                page.removeEventFilter(self)
                previous = self.previous
                if page.window().focusWidget() is self and _alive(previous) and previous.isVisible() and \
                        page.isAncestorOf(previous):
                    previous.setFocus(Qt.FocusReason.OtherFocusReason)
            self.previous = None
            self.hide()
            self.deleteLater()
        except RuntimeError:  # the page went first
            pass


def veil(parent, dialog):
    """Veil what a dialog of PARENT veils (veiled_parts) while DIALOG is open; returns the veils."""
    return [PageVeil.over(part, dialog) for part in veiled_parts(parent)] if parent is not None else []


RUNNING_DIALOGS = {}  # (class name, the window it belongs to) -> the dialog of nonblocking_dialogs() waiting for it


def open_veiled(dialog, key=None):
    """DIALOG (about to be shown) veils its page (veil) until it ends - when it is finished or deleted, at once (not
    when the event loop its caller waits in returns: nested loops return last-in, first-out, and an answer given while
    another dialog waits would keep its page veiled until that one is answered); its entry KEY of RUNNING_DIALOGS goes
    then too. Returns the function that ends it (once; the caller calls it as well when it stops waiting)."""
    veils = veil(dialog.parentWidget(), dialog)
    done = []

    def end(*_):
        if done:
            return
        done.append(True)
        if key is not None and RUNNING_DIALOGS.get(key) is dialog:
            del RUNNING_DIALOGS[key]
        for each in veils:
            each.release(dialog)
        for signal_ in (dialog.finished, dialog.destroyed):
            try:
                signal_.disconnect(end)
            except (RuntimeError, TypeError):
                pass
    dialog.finished.connect(end)
    dialog.destroyed.connect(end)
    return end


def show_veiled(dialog):
    """Show DIALOG (a message with OK only, a text to read) without anyone waiting for it: it blocks nothing, its page
    waits behind a veil until it is closed; deleted when it is closed. Returns DIALOG."""
    log_window_shortcut(dialog)
    dialog.setWindowModality(Qt.WindowModality.NonModal)
    dialog.setModal(False)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    open_veiled(dialog)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    return dialog


def drop_after_exec(dialog):
    """Delete DIALOG (run with exec(), its answer read) once the caller is back in the event loop, unless it is still
    shown: a dialog made anew for each use is a child of its window and otherwise stayed, closed, for as long as the
    window lived (Settings… about 4 MB each time). Anything not a widget (a test's stand-in) is left alone."""
    try:
        if isinstance(dialog, QWidget) and not dialog.isVisible():
            dialog.deleteLater()
    except RuntimeError:  # deleted already
        pass


def exec_dropped(dialog, *args):
    """DIALOG.exec(*ARGS) for a dialog, message box or menu made for this one use (a child of its window), dropped
    once the caller is back in the event loop (drop_after_exec): its answer and fields can be read until then, also
    across another question asked meanwhile (a deferred delete waits for the loop it was posted in)."""
    try:
        return dialog.exec(*args)
    finally:
        drop_after_exec(dialog)


def nonblocking_dialogs(platform=sys.platform):
    """Every dialog run with exec() is a window of its own that blocks nothing: the main window, the log window and
    the other dialogs stay usable while it is open (Qt's exec() made it application modal: one dialog left open
    blocked the whole app). The caller still waits for the answer - in an event loop of its own, while the app goes
    on. A second exec() of a dialog of the same kind for the same window brings the open one to the front and is
    cancelled (no two of the same stacked on each other). File dialogs block their window only (a native one
    needs it), a dialog given a modality of its own keeps it, and on macOS a file dialog is a sheet as before.
    Ctrl+Shift+L opens the log window from any of them. Once per process."""
    if getattr(QDialog.exec, "nonblocking", False):
        return
    original = QDialog.exec
    from PySide6.QtCore import QEventLoop
    from PySide6.QtWidgets import QFileDialog, QInputDialog

    def exec_nonblocking(dialog, *args):
        global QUESTIONS_OPEN
        log_window_shortcut(dialog)
        if isinstance(dialog, QMessageBox):  # (Qt makes every message box application modal itself)
            dialog.setWindowModality(Qt.WindowModality.NonModal)
        emergency_shortcut(dialog)
        if dialog.windowModality() != Qt.WindowModality.NonModal:  # a modality chosen for it (the open questions
            return original(dialog, *args)  # above a dialog)
        if isinstance(dialog, QFileDialog):
            if platform != "darwin" and dialog.parentWidget() is not None:
                dialog.setWindowModality(Qt.WindowModality.WindowModal)
            return original(dialog, *args)
        parent = dialog.parentWidget()
        # Only a dialog class of the app's own is kept to one per parent (Settings, the wizard...): a message box,
        # a plain QDialog and a second question of another part are all shown - none answered for the human.
        own = type(dialog) not in (QDialog, QMessageBox, MessageDialog, QInputDialog)
        key = (type(dialog).__name__, id(parent)) if own and parent is not None else None
        running = RUNNING_DIALOGS.get(key) if key is not None else None
        hidden = None
        if running is None and key is not None:  # (one minimized while its operation runs is open still)
            from . import minimized
            running = hidden = minimized.running_of(key[0], parent)
        if running is not None and running is not dialog:
            try:
                if hidden is not None:
                    minimized.windows().restore(hidden)
                if running.isVisible():
                    running.raise_()
                    running.activateWindow()
                    dialog.setResult(QDialog.DialogCode.Rejected)
                    return QDialog.DialogCode.Rejected
            except RuntimeError:  # deleted meanwhile
                pass
        if key is not None:
            RUNNING_DIALOGS[key] = dialog
        dialog.setModal(False)  # (a message box makes itself modal)
        # The part of the window that asked waits behind a veil: what the answer acts on (its folder, its host,
        # its board) cannot change under the question. The rest of the app stays usable. The veil goes as soon as
        # the dialog ends, even while the caller still waits for another dialog's loop to return (open_veiled).
        close = open_veiled(dialog, key)
        loop = QEventLoop()
        ended = []

        def end(*_):
            ended.append(True)
            loop.quit()

        def finished(code):
            results.append(code)  # (a dialog deleted on close cannot be asked afterwards)
            end()
        results = []
        dialog.finished.connect(finished)
        dialog.destroyed.connect(end)  # (deleted with its parent: the caller is not left waiting for ever)
        try:
            dialog.setResult(QDialog.DialogCode.Rejected)
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()
            if not ended:
                QUESTIONS_OPEN += 1
                try:
                    loop.exec()
                finally:
                    QUESTIONS_OPEN -= 1
        finally:
            close()
            for signal, slot in ((dialog.finished, finished), (dialog.destroyed, end)):
                try:
                    signal.disconnect(slot)
                except (RuntimeError, TypeError):
                    pass
        try:
            ending = QApplication.closingDown() or bool(getattr(QWidget.window(parent), "shut_down", False)) \
                if parent is not None else QApplication.closingDown()
        except RuntimeError:  # its window is gone
            ending = True
        if ending:  # the window ended while it was open: what the answer would start does not run any more
            return QDialog.DialogCode.Rejected
        if results:
            return results[-1]
        try:
            return dialog.result()
        except RuntimeError:  # deleted: cancelled
            return QDialog.DialogCode.Rejected
    exec_nonblocking.nonblocking = True
    exec_nonblocking.__doc__ = original.__doc__
    QDialog.exec = exec_nonblocking
    # Qt's own QMessageBox.information/warning/critical/question run their box in C++ (application modal): the same
    # box, made here and run with the exec() above. The app calls inform/warn/confirm/choose instead
    # (test_message_dialog's guard); a long text that reaches one of them all the same gets a MessageDialog's room.
    icons = {"information": QMessageBox.Icon.Information, "warning": QMessageBox.Icon.Warning,
             "critical": QMessageBox.Icon.Critical, "question": QMessageBox.Icon.Question}
    for name, icon in icons.items():
        def static(parent, title, text, buttons=None, defaultButton=QMessageBox.StandardButton.NoButton,  # noqa: N803
                   icon=icon, name=name):
            if buttons is None:
                buttons = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No if name == "question" \
                    else QMessageBox.StandardButton.Ok
            if long_message(text):
                return long_static(parent, icon, title, text, buttons, defaultButton)
            box = QMessageBox(icon, title, text, buttons, parent)
            if defaultButton != QMessageBox.StandardButton.NoButton:
                box.setDefaultButton(defaultButton)
            box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            answer = box.exec()
            try:
                return QMessageBox.StandardButton(answer)
            except ValueError:
                return QMessageBox.StandardButton.NoButton
        setattr(QMessageBox, name, staticmethod(static))
    input_statics()


def long_static(parent, icon, title, text, buttons, default):
    """QMessageBox.information/warning/critical/question with a long TEXT (long_message): a MessageDialog with those
    BUTTONS (QMessageBox.StandardButton flags), run as a message box is - the StandardButton chosen, NoButton when
    the window was closed."""
    box = MessageDialog(parent, icon, title, text)
    chosen, mapping = [], {}
    flags, standard = QMessageBox.StandardButton, QDialogButtonBox.StandardButton
    for flag, button, accepting in ((flags.Ok, standard.Ok, True), (flags.Yes, standard.Yes, True),
                                    (flags.No, standard.No, False), (flags.Cancel, standard.Cancel, False),
                                    (flags.Close, standard.Close, False)):
        if buttons & flag:
            found = box.buttons.addButton(button)  # (Qt's own word for it, in the app's language: qtbase_LL.qm)
            found.clicked.connect(lambda *_, f=flag, b=found, a=accepting: (chosen.append(f), box._chosen(b, a)))
            mapping[flag] = found
            if not accepting:
                box.setEscapeButton(found)
    if default in mapping:
        box.setDefaultButton(mapping[default])
    # (QMessageBox.exec is QDialog.exec - nonblocking_dialogs' own, which runs a MessageDialog as it runs a box)
    QMessageBox.exec(box)
    drop_after_exec(box)
    return chosen[0] if chosen else QMessageBox.StandardButton.NoButton


INT_LIMIT = 2147483647  # Qt's own defaults of QInputDialog.getInt/getDouble


def input_statics():
    """Qt's QInputDialog.getText/getMultiLineText/getItem/getInt/getDouble run their dialog in C++ (application
    modal, the whole app blocked): the same dialog, with the same arguments and defaults, made here and run with the
    exec() of nonblocking_dialogs (its page veiled, nothing blocked). Each returns what Qt's does: (value, ok), the
    value when cancelled as Qt's (getText: "", getItem: the current item, getInt/getDouble: the value given)."""
    from PySide6.QtWidgets import QInputDialog

    def run(dialog, read, cancelled):
        try:
            code = dialog.exec()
            ok = int(getattr(code, "value", code)) != 0
            value = read() if ok else cancelled
        except RuntimeError:  # deleted with its parent meanwhile: cancelled
            return cancelled, False
        try:
            dialog.deleteLater()
        except RuntimeError:
            pass
        return value, ok

    def made(parent, title, label, flags):
        dialog = QInputDialog(parent) if flags is None else QInputDialog(parent, flags)
        dialog.setWindowTitle(title)
        dialog.setLabelText(label)
        return dialog

    def get_text(parent, title, label, echo=QLineEdit.EchoMode.Normal, text="", flags=None,
                 inputMethodHints=Qt.InputMethodHint.ImhNone):  # noqa: N803
        dialog = made(parent, title, label, flags)
        dialog.setTextEchoMode(echo)
        dialog.setTextValue(text)
        dialog.setInputMethodHints(inputMethodHints)
        return run(dialog, dialog.textValue, "")

    def get_multi_line_text(parent, title, label, text="", flags=None,
                            inputMethodHints=Qt.InputMethodHint.ImhNone):  # noqa: N803
        dialog = made(parent, title, label, flags)
        dialog.setOption(QInputDialog.InputDialogOption.UsePlainTextEditForTextInput, True)
        dialog.setTextValue(text)
        dialog.setInputMethodHints(inputMethodHints)
        return run(dialog, dialog.textValue, "")

    def get_item(parent, title, label, items, current=0, editable=True, flags=None,
                 inputMethodHints=Qt.InputMethodHint.ImhNone):  # noqa: N803
        items = [str(item) for item in items]
        text = items[current] if 0 <= current < len(items) else ""
        dialog = made(parent, title, label, flags)
        dialog.setComboBoxItems(items)
        dialog.setTextValue(text)
        dialog.setComboBoxEditable(editable)
        dialog.setInputMethodHints(inputMethodHints)
        return run(dialog, dialog.textValue, text)

    def get_int(parent, title, label, value=0, minValue=-INT_LIMIT, maxValue=INT_LIMIT, step=1,  # noqa: N803
                flags=None):
        dialog = made(parent, title, label, flags)
        dialog.setIntRange(minValue, maxValue)
        dialog.setIntValue(value)
        dialog.setIntStep(step)
        return run(dialog, dialog.intValue, value)

    def get_double(parent, title, label, value=0.0, minValue=-INT_LIMIT, maxValue=INT_LIMIT, decimals=1,  # noqa: N803
                   flags=None, step=1.0):
        dialog = made(parent, title, label, flags)
        dialog.setDoubleDecimals(decimals)
        dialog.setDoubleRange(minValue, maxValue)
        dialog.setDoubleStep(step)
        dialog.setDoubleValue(value)
        return run(dialog, dialog.doubleValue, value)
    for name, function in (("getText", get_text), ("getMultiLineText", get_multi_line_text), ("getItem", get_item),
                           ("getInt", get_int), ("getDouble", get_double)):
        setattr(QInputDialog, name, staticmethod(function))
