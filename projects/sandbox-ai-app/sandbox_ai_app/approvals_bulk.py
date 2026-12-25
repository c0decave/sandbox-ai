"""The Approvals page's Sandbox chooser and its answers for a whole sandbox (user 2026-12-12: "bei Freigaben sollte man
nicht nur nach Host, sondern auch nach Sandbox auswaehlen koennen, z.B. wenn man alles freigeben oder alles blockieren
will").

The chooser lists the sandboxes of the host chosen - those that run first, then a line, then those that ended and left
answers - and filters the table of the questions (every tab of it, the refused-without-a-question rows too) and, through
the Inspection header, Allowed now. Its choice is kept per host. The buttons below the answers act on what is chosen (a
sandbox, else every sandbox of the host chosen):

  Allow all open questions…   sandbox-ai approvals allow --all [--run RUN] --scope SCOPE   (asked first)
  Deny all open questions     sandbox-ai approvals deny --all [--run RUN] --scope SCOPE
  Block everything new        sandbox-ai approvals kinds RUN young-packages=deny new-packages=deny pushes=deny
  Ask again about everything new   the same with =ask

Nothing here decides anything itself: each button is a command a person could type, on the host (over SSH) the sandbox
runs on; an older sandbox-ai there is told to update. A mixin of ApprovalsPage (pages.py)."""
from __future__ import annotations

import time

from PySide6.QtWidgets import QComboBox, QLabel, QMenu, QPushButton

from . import applog, backend, widgets
from .files import printable
from .i18n import N_, tr
from .widgets import ask_first, background, compact_combo, flow, listing, outcome, safe_tooltip, set_enabled, together

LOCAL = "local"
ALLOW_ALL = (("once", N_("Allow all once…")), ("run", N_("Allow all for this run…")),
             ("always", N_("Allow all always…")))
DENY_ALL = (("run", N_("Deny all for this run")), ("once", N_("Deny all once")), ("always", N_("Block all always")))
BULK_WAIT = 330  # seconds a bulk answer may take (sandbox-ai answers each question in turn; over SSH on top)


def pages():
    from . import pages as module
    return module


def scope_words(scope):
    return {"once": tr("once"), "run": tr("for this run"), "always": tr("always")}.get(scope, printable(str(scope)))


class BulkMixin:
    """The Sandbox chooser, the filter it makes of the page's rows and the four answers for a whole sandbox."""

    bulk_busy = False  # (answers on their way)
    sandbox_for = None  # (host, entries) the chooser was filled for

    # -- the chooser --

    def make_sandbox_filter(self):
        """The "Sandbox:" combo box (self.sandbox_filter) and its label, as one item of the filter row."""
        self.sandbox_memory = {}  # {host chosen (None: every host): (host, run) chosen there}
        self.sandbox_for = None  # (host, entries) the combo was filled for
        self.sandbox_filter = QComboBox()
        self.sandbox_filter.setAccessibleName(tr("Sandbox:"))
        self.sandbox_filter.setToolTip(tr("Whose questions are listed: every sandbox's of the host chosen, or one's. "
                                          "Those that run come first, then those that ended and left answers. The "
                                          "buttons below the answers act on the sandbox chosen"))
        self.sandbox_filter.addItem(tr("All sandboxes"), None)
        compact_combo(self.sandbox_filter, 28)
        self.sandbox_filter.activated.connect(lambda _=0: self.sandbox_chosen())
        label = QLabel(tr("Sandbox:"))
        label.setBuddy(self.sandbox_filter)
        return together(label, self.sandbox_filter)

    def sandbox_list(self, rows, host_wanted):
        """((title, (host, run), running), ...) of the sandboxes of HOST_WANTED (None: every host's) that ROWS (the page's
        rows) and what runs now know: those that run first. A row of a run that ended (an answer kept for 30 days) lists
        its sandbox below the line; the Inspection header's starts of another host are listed too."""
        P = pages()
        found = {}

        def add(host, run, title, running):
            if not run or host_wanted not in (None, host):
                return
            if host_wanted is None and host != LOCAL:
                title = tr("{sandbox} on {host}", sandbox=title, host=printable(host))
            old = found.get((host, run))
            found[(host, run)] = (old[0] if old else title, bool(old and old[1]) or running)
        for run, record in dict(getattr(self, "last_runs", {}) or {}).items():
            add(LOCAL, run, P.asker(run, record), True)
        for host, run, record, question in rows:
            running = not P.ended(question)
            if host == LOCAL and running:
                title = P.asker(run, record)
            else:
                title = printable(question.get("sandbox") or run)
            add(host, str(run or ""), title, running)
        for record in self.header.remote.values():  # (a start of another host that has asked nothing yet)
            host, name = record.get("host"), str(record.get("name") or "")
            if not any(h == host and (r == name or t.startswith(name)) for (h, r), (t, _) in found.items()):
                add(host, name, printable(name), True)
        listed = [(title, key, running) for key, (title, running) in found.items()]
        return tuple(sorted(listed, key=lambda item: (not item[2], item[0].casefold(), item[1])))

    def sandboxes_changed(self):
        """True when the sandboxes that run here are not the ones the chooser was filled for."""
        return tuple(sorted(getattr(self, "last_runs", {}) or {})) != getattr(self, "runs_listed", ())

    def refresh_sandboxes(self, rows):
        """The chooser's items for the host chosen, filled again only when they changed (an open list must not close
        under the mouse every few seconds); the choice kept for the host stays while its sandbox is listed, else it is
        All sandboxes."""
        host = self.host_filter.currentData()
        entries = self.sandbox_list(rows, host)
        self.runs_listed = tuple(sorted(getattr(self, "last_runs", {}) or {}))
        if self.sandbox_for == (host, entries):
            return
        self.sandbox_for = (host, entries)
        wanted = self.sandbox_memory.get(host)
        combo = self.sandbox_filter
        widgets.fill_session_combo(combo, entries, first=[(tr("All sandboxes"), None)], current=wanted)
        if wanted is not None and combo.currentData() != wanted:
            self.sandbox_memory.pop(host, None)  # (it ended and has no rows any more: found under All sandboxes)

    def chosen_sandbox(self):
        """(host, run) of the sandbox chosen, or None (All sandboxes)."""
        data = self.sandbox_filter.currentData()
        return tuple(data) if data else None

    def in_sandbox(self, row):
        """True when ROW ((host, run, record, question)) is of the sandbox chosen (or none is chosen)."""
        chosen = self.chosen_sandbox()
        if chosen is None:
            return True
        host, run = chosen
        return row[0] == host and (str(row[1]) == run or (host != LOCAL and row[3].get("sandbox") == run))

    def sandbox_chosen(self):
        """The human chose a sandbox: kept for the host, and Inspection (Allowed now, what was refused) shows it too."""
        host, key = self.host_filter.currentData(), self.chosen_sandbox()
        if key is None:
            self.sandbox_memory.pop(host, None)
        else:
            self.sandbox_memory[host] = key
        self.follow_in_header(key)
        self.show_all()

    def follow_in_header(self, key):
        """The Inspection header shows KEY's sandbox (a run of this machine, a start of another host that runs), or all
        running ones for None; a sandbox that ended has nothing to inspect: the header stays."""
        from .approvals_sections import ALL
        header = self.header
        if key is None:
            index = header.choice.findData(ALL)
        else:
            host, run = key
            name = run if host == LOCAL else f"{host}:{run}"
            index = header.choice.findData(name)
        if index < 0 or index == header.choice.currentIndex():
            return
        header.choice.setCurrentIndex(index)
        self.context_changed()

    def mirror_header(self):
        """The human chose a sandbox in the Inspection header: the chooser follows it (not the active tab's, which is
        no choice of a sandbox: it changes with the tabs)."""
        from .approvals_sections import ALL, FOLLOW
        data = self.header.choice.currentData()
        if data == FOLLOW:
            return
        if data == ALL:
            wanted = None
        elif data in self.header.remote:
            record = self.header.remote[data]
            wanted = (record.get("host"), str(record.get("name")))
        else:
            wanted = (LOCAL, data)
        combo = self.sandbox_filter
        index = 0 if wanted is None else next((i for i in range(combo.count()) if combo.itemData(i) == wanted), -1)
        if index < 0 or index == combo.currentIndex():
            return
        combo.blockSignals(True)
        combo.setCurrentIndex(index)
        combo.blockSignals(False)
        host = self.host_filter.currentData()
        if wanted is None:
            self.sandbox_memory.pop(host, None)
        else:
            self.sandbox_memory[host] = wanted
        self.show_all()

    # -- what the buttons act on --

    def bulk_target(self):
        """(host, run) the bulk buttons act on: the sandbox chosen, else every sandbox (run None) of the host chosen;
        None while neither is (every host's sandboxes at once is not offered)."""
        chosen = self.chosen_sandbox()
        if chosen is not None:
            return chosen
        host = self.host_filter.currentData()
        return (host, None) if host is not None else None

    def bulk_what(self, target):
        host, run = target
        if run is not None:
            title = next((t for t, key, _ in (self.sandbox_for[1] if self.sandbox_for else ()) if key == (host, run)),
                         run)
            return printable(title)
        return tr("every sandbox on this machine") if host == LOCAL else \
            tr("every sandbox on {host}", host=printable(host))

    def bulk_entries(self, decision, target=None):
        """[(run, question, host)] of the open questions of the target that an allow or a deny (DECISION) of every open
        question answers: each that its own button may answer, except - for an allow - a canary's alarm, a page to open
        and a known malicious package, which are left to the human."""
        P = pages()
        target = target or self.bulk_target()
        if target is None:
            return []
        host, run = target
        found = []
        for key, (qrun, question, qhost) in self.questions.items():
            if qhost != host or isinstance(question, P.BlockedRow) or P.ended(question) or \
                    P.entry_state(question) != "open" or not backend.answerable(question):
                continue
            if run is not None and str(qrun) != run and not (host != LOCAL and question.get("sandbox") == run):
                continue
            if key in self.answers or key in self.answered_there or key in self.gone:
                continue
            entry = (qrun, question, qhost)
            if self.answer_rules(entry)[decision]:
                continue
            if decision == "allow" and (question.get("kind") in backend.LEFT_KINDS or P.malicious_package(question)):
                continue
            found.append(entry)
        return found

    def bulk_cap(self, entries):
        """The widest scope any of ENTRIES may be allowed with (each gets at most its own: sandbox-ai caps it)."""
        return max((backend.SCOPES.index(self.widest(entry)) for entry in entries if self.widest(entry) in
                    backend.SCOPES), default=-1)

    def running_targets(self, target):
        """[(host, run)] of the sandboxes that run among the target (the sandbox chosen, else every one of the host)."""
        host, run = target
        listed = self.sandbox_for[1] if self.sandbox_for else ()
        if run is not None:
            return [key for _, key, running in listed if key == (host, run) and running]
        return [key for _, key, running in listed if key[0] == host and running]

    # -- the buttons --

    def make_bulk_buttons(self):
        """The four buttons of the answers for a whole sandbox, in a row that wraps (self.bulk_allow_button,
        bulk_deny_button, block_new_button, ask_new_button) and the actions of the two menus (self.bulk_actions)."""
        self.bulk_busy = False
        self.bulk_actions = {}
        self.bulk_allow_button = QPushButton(tr("Allow all open questions…"))
        self.bulk_allow_button.setAccessibleName(tr("Allow all open questions"))
        self.bulk_deny_button = QPushButton(tr("Deny all open questions"))
        self.bulk_deny_button.setAccessibleName(tr("Deny all open questions"))
        for button, decision, scopes in ((self.bulk_allow_button, "allow", ALLOW_ALL),
                                         (self.bulk_deny_button, "deny", DENY_ALL)):
            menu = QMenu(button)
            menu.setToolTipsVisible(True)
            for scope, label in scopes:
                action = menu.addAction(tr(label))
                action.triggered.connect(lambda _=False, d=decision, s=scope: self.bulk_answer(d, s))
                self.bulk_actions[(decision, scope)] = action
            button.setMenu(menu)
        self.bulk_deny_button.setProperty("role", "danger")
        self.block_new_button = QPushButton(tr("Block everything new"))
        self.block_new_button.setAccessibleName(tr("Block everything new"))
        self.block_new_button.setProperty("role", "danger")
        self.block_new_button.clicked.connect(lambda _=False: self.bulk_block(True))
        self.ask_new_button = QPushButton(tr("Ask again about everything new"))
        self.ask_new_button.setAccessibleName(tr("Ask again about everything new"))
        self.ask_new_button.clicked.connect(lambda _=False: self.bulk_block(False))
        self.bulk_buttons = (self.bulk_allow_button, self.bulk_deny_button, self.block_new_button, self.ask_new_button)
        return flow(*self.bulk_buttons)

    def update_bulk(self):
        """Each of the four buttons enabled where it can act on the target, else its tooltip says why; the tooltips
        say what each maps to (the command) and how many it touches now."""
        if not hasattr(self, "bulk_buttons"):
            return  # (the page is still being made)
        target = self.bulk_target()
        busy = self.bulk_busy
        none = tr("Choose a host or a sandbox above first: these buttons act on the open questions of what is chosen.")
        working = tr("The answers are on their way.")
        what = self.bulk_what(target) if target is not None else ""
        allow_entries = self.bulk_entries("allow", target) if target is not None else []
        deny_entries = self.bulk_entries("deny", target) if target is not None else []
        reason = none if target is None else working if busy else None
        # Allow all: each scope up to the widest any question may get (the policy, the run's mode, its kind)
        cap = self.bulk_cap(allow_entries)
        nothing = tr("Nothing there can be allowed all at once: no question is open, or each is a canary's alarm, a "
                     "page to open or a known malicious package, which are answered one by one.")
        tips = {"once": tr("Each is allowed this one time only ({count} now): the next same request is asked again.",
                           count=len(allow_entries)),
                "run": tr("Each is allowed until its sandbox stops ({count} now); a name stays pinned.",
                          count=len(allow_entries)),
                "always": tr("Each is allowed, and kept for the project where sandbox-ai can keep it (a connection's "
                             "address, a name); a push, a request or a tool call at most for the run ({count} now).",
                             count=len(allow_entries))}
        for scope, _ in ALLOW_ALL:
            why = reason or (nothing if not allow_entries else None) or (
                tr("More than the administrator's policy, the run's security mode or the kinds of these questions "
                   "allow.") if backend.SCOPES.index(scope) > cap else None)
            self.set_action(self.bulk_actions[("allow", scope)], why, tips[scope])
        possible = reason is None and bool(allow_entries)
        self.set_bulk_button(self.bulk_allow_button, possible, reason or nothing, tr(
            "Allows every open question of {what} that can be allowed all at once ({count} now), each as its own "
            "Allow would, with the scope chosen: sandbox-ai approvals allow --all [--run RUN] --scope SCOPE. A "
            "canary's alarm, a page to open and a known malicious package stay open for you. Asked first.",
            what=what, count=len(allow_entries)) if target is not None else none)
        # Deny all: never capped
        none_open = tr("No question is open there.")
        deny_tips = {"run": tr("Each is refused, and not asked again in this run ({count} now).",
                               count=len(deny_entries)),
                     "once": tr("Each is refused this time only ({count} now): the sandbox may ask again.",
                                count=len(deny_entries)),
                     "always": tr("A name or an address is blocked for the project, at every later start; any other "
                                  "question is refused for this run ({count} now).", count=len(deny_entries))}
        for scope, _ in DENY_ALL:
            self.set_action(self.bulk_actions[("deny", scope)], reason or (none_open if not deny_entries else None),
                            deny_tips[scope])
        possible = reason is None and bool(deny_entries)
        self.set_bulk_button(self.bulk_deny_button, possible, reason or none_open, tr(
            "Refuses every open question of {what} ({count} now), with the scope chosen: sandbox-ai approvals deny "
            "--all [--run RUN] --scope SCOPE. At once, without a question: Undo takes it back for a few seconds.",
            what=what, count=len(deny_entries)) if target is not None else none)
        # Block everything new / ask again: the kinds a decision covers whole, of the sandboxes that run
        running = self.running_targets(target) if target is not None else []
        ended = tr("A sandbox that ended has nothing to decide.") if target is not None and target[1] is not None \
            else tr("No sandbox runs there.")
        why = reason or (ended if not running else None)
        self.set_bulk_button(self.block_new_button, why is None, why, tr(
            "Refuses without a question, from now on, what a decision covers whole: young packages, brand-new packages "
            "and pushes with warnings (sandbox-ai approvals kinds RUN young-packages=deny new-packages=deny "
            "pushes=deny). Connections and name lookups have no such decision and are still asked about one by one: "
            "Deny all open questions refuses what waits now, the kill switch (Sessions) stops the network at once.")
            if target is not None else none)
        self.set_bulk_button(self.ask_new_button, why is None, why, tr(
            "Takes it back: young packages, brand-new packages and pushes with warnings are asked about again "
            "(sandbox-ai approvals kinds RUN young-packages=ask new-packages=ask pushes=ask).")
            if target is not None else none)

    @staticmethod
    def set_action(action, why, tip):
        action.setEnabled(why is None)
        if action.toolTip() != safe_tooltip(why or tip):
            action.setToolTip(safe_tooltip(why or tip))

    @staticmethod
    def set_bulk_button(button, possible, why, tip):
        button._tooltip = safe_tooltip(tip)
        set_enabled(button, possible, why)
        if possible and button.toolTip() != button._tooltip:
            button.setToolTip(safe_tooltip(tip))

    # -- Allow all / Deny all --

    def bulk_answer(self, decision, scope):
        """Allow all… (asked first: many questions at once) or Deny all (at once) with SCOPE for the target."""
        target = self.bulk_target()
        if target is None or self.bulk_busy:
            self.message.setText(tr("Choose a host or a sandbox above first: these buttons act on the open questions "
                                    "of what is chosen.") if target is None else tr("The answers are on their way."))
            return
        entries = self.bulk_entries(decision, target)
        if not entries:
            self.message.setText(tr("No question is open there."))
            return
        P = pages()
        what = self.bulk_what(target)
        if decision == "allow":
            if backend.SCOPES.index(scope) > self.bulk_cap(entries):
                self.message.setText(tr("More than the administrator's policy, the run's security mode or the kinds of "
                                        "these questions allow."))
                return
            title = tr("Allow all open questions: {what}", what=what)
            # What a connection's answer opens, as its own Allow button says (pages.scope_tips): once and for the run
            # its address; always also the name its certificate proves on the approved connection (approvals.answer:
            # remembered and released for the run, release_remembered).
            connection = tr("a connection's address is opened and remembered - where it names a host on HTTPS (port "
                            "443), the name instead if its certificate proves it on that connection: remembered and "
                            "released for the run, every address that proves to be it") if scope == "always" else \
                tr("a connection's address is opened (that address only, not the name it claims: Allow the name on "
                   "its question opens HTTPS (port 443) of every address of the name)")
            text = tr("Allow the {count} open questions of {what} - {scope}?\n\nEach is answered as its own Allow "
                      "would answer it: {connection}; a looked-up name is opened, a request, a tool call or a push "
                      "goes through (at most for the run). A canary's alarm, a page to open and a known malicious "
                      "package stay open for you.\n\n{list}",
                      count=len(entries), what=what, connection=connection,
                      scope=scope_words(scope), list=listing([P.describe(question) for _, question, _ in entries]))
            if not ask_first(self, "approvals-allow-all", title, text, tr("Allow all")):
                return
        host, run = target
        self.undoable, self.undo_batch = [], getattr(self, "undo_batch", 0) + 1
        self.undo_button.hide()
        batch = self.undo_batch
        self.bulk_busy = True
        self.message.setText(tr("Sending the answers…"))
        applog.log("INFO", "approvals", f"{decision} all open questions (scope {scope}) of "
                   f"{text_of(run) if run else 'every sandbox'} on {text_of(host)}: {len(entries)} listed")
        # An allow answers the questions the human was shown and confirmed - never one that came in after (the agent makes
        # them at will): their ids go with it (--only). A deny refuses whatever is open, as it always did.
        shown = [question.get("id") for _, question, _ in entries] if decision == "allow" else None
        background(lambda: self.sai.answer_all(decision, scope, run=run, host=host,
                                               **({"ids": shown} if shown is not None else {})), timeout=BULK_WAIT + 30,
                   work=True, what=f"approvals {decision} --all on {host}",
                   done=lambda result, error: self.bulk_done(result, error, decision, scope, host, what, batch))
        self.update_buttons()

    def bulk_done(self, result, error, decision, scope, host, what, batch):
        P = pages()
        self.bulk_busy = False
        status, out, err = outcome(result, error)
        report = backend.answer_report((status, out, err)) if status in (0, 1) else None
        applog.log("INFO" if status == 0 else "WARNING", "approvals", f"{decision} all (scope {scope}) on {text_of(host)}:"
                   f" exit status {status}" + (f"\n{applog.tail(out + err)}" if status != 0 else ""))
        if report is None:
            why = P.printable_text((err or out).strip()) or tr("sandbox-ai refused the answers.")
            self.message.setText(tr("Not answered: {why}", why=why))
            from .short_notices import short_notice
            short_notice(self, tr("Not answered"), why, error=True)
            self.bulk_refresh(host)
            return
        said = []
        if report["answered"] or not (report["skipped"] or report["failed"]):
            said.append(tr("Open questions allowed {scope}: {count}, {what}.", scope=scope_words(scope),
                           count=report["answered"], what=what) if decision == "allow" else
                        tr("Open questions refused {scope}: {count}, {what}.", scope=scope_words(scope),
                           count=report["answered"], what=what))
        if report["skipped"]:
            said.append(tr("Left to you: {count} (a canary's alarm, a page to open or a known malicious package: "
                           "answer each yourself).", count=len(report["skipped"])))
        if report["failed"]:
            said.append(tr("Not answered: {count} ({why}).", count=len(report["failed"]),
                           why=report["failed"][0].get("error", "")))
        self.message.setText(" ".join(said))
        if batch == getattr(self, "undo_batch", 0) and report["questions"]:
            ids = {item["id"]: item["scope"] for item in report["questions"]}
            for key, entry in list(self.questions.items()):
                if key[0] == host and key[2] in ids:
                    self.undoable.append((entry, decision, ids[key[2]] or scope, True))
                    if host != LOCAL:
                        self.answered_there[key] = time.monotonic()
            if self.undoable:
                self.undo_button.show()
                self.undo_timer.start(P.UNDO_MS)
        self.bulk_refresh(host)
        if report["failed"]:
            from .short_notices import short_notice
            short_notice(self, tr("Not answered"), " ".join(said), error=True)

    def bulk_refresh(self, host):
        """Read the questions again now (this machine's, or HOST's), and the buttons for what they say."""
        if host == LOCAL:
            self.poll()
        else:
            self.poll_remote([host])
        self.update_buttons()

    # -- Block everything new / Ask again --

    def bulk_block(self, on):
        """Block everything new (ON) or Ask again about it: the decisions per kind of the sandboxes that run among the
        target, by sandbox-ai approvals kinds (the run's own decision, there is no other enforcement path)."""
        target = self.bulk_target()
        if target is None or self.bulk_busy:
            return
        targets = self.running_targets(target)
        if not targets:
            self.message.setText(tr("A sandbox that ended has nothing to decide.") if target[1] is not None
                                 else tr("No sandbox runs there."))
            return
        what = self.bulk_what(target)
        self.bulk_busy = True
        self.message.setText(tr("Sending the answers…"))
        applog.log("INFO", "approvals", f"{'block' if on else 'ask again about'} everything new: "
                   f"{', '.join(text_of(run) for _, run in targets)} on {text_of(target[0])}")

        def work():
            return [(host, run, self.sai.block_new(run, on, host)) for host, run in targets]
        background(work, timeout=BULK_WAIT, work=True, what="approvals kinds on " + str(target[0]),
                   done=lambda result, error: self.block_done(result, error, on, what, target[0]))
        self.update_buttons()

    def block_done(self, result, error, on, what, host):
        import json
        P = pages()
        self.bulk_busy = False
        if error is not None:
            why = P.printable_text(str(error))
            results = []
        else:
            why, results = None, result
        answered, failed = 0, []
        for _host, run, (status, out, err) in results or []:
            if status != 0:
                failed.append(P.printable_text((err or out).strip())[:300] or tr("sandbox-ai refused it."))
                continue
            try:
                answered += int(json.loads(out).get("answered") or 0)
            except (ValueError, TypeError, AttributeError, RecursionError):
                pass
        if failed or why:
            text = tr("Not changed: {why}", why=why or failed[0])
            self.message.setText(text)
            from .short_notices import short_notice
            short_notice(self, tr("Not changed"), text, error=True)
        elif on:
            self.message.setText(tr("Everything new is refused for {what}: young packages, brand-new packages and "
                                    "pushes with warnings are refused without a question; open questions of those "
                                    "kinds refused now: {count}.", what=what, count=answered))
        else:
            self.message.setText(tr("Asked again for {what}: young packages, brand-new packages and pushes with "
                                    "warnings wait for your answer again.", what=what))
        self.bulk_refresh(host)


def text_of(value):
    return printable(str(value))
