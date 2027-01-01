"""The main window: the questions and their notifications, the safeguards, the storage checks and the updates."""
from __future__ import annotations

import contextlib
import os
import shlex
import time

from PySide6.QtWidgets import QApplication, QHBoxLayout, QPushButton, QWidget
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtCore import QProcess, Qt

from .i18n import N_, tr
from . import applog, backend, storage_hosts, theme
from .widgets import plain_label, safe_tooltip
from .updates_view import update_question, what_text
from .files import printable, printable_text

from .ui_common import LOCAL
from .ui_sessions_data import (
    OUTDATED_ASKED, OUTDATED_READ_EVERY, STORAGE_EVERY_SECONDS, storage_notice, UPDATE_ANNOUNCED,
)
from .ui_shell import NOTIFY_AT_ONCE
from .ui_hooks import ask_first, background, warn


class WindowNoticesMixin:
    """The main window's questions, safeguards, storage checks and updates."""

    # -- approvals --

    def show_question_count(self):
        """The open questions of every host on the Approvals entry (its text, or in the strip of icons its tooltip
        and accessible name) and on the tray icon."""
        if not getattr(self, "nav_rows", None):
            return
        count = getattr(self, "pending_count", 0)
        item = self.nav_item("approvals")
        item.setText("" if self.compact_nav else tr("Approvals") + (f"  ({count})" if count else ""))
        # In the strip of icons the count is a badge on the icon (it has no text to put it in).
        size = 24 if self.compact_nav else 20
        item.setIcon(theme.counted_glyph("approvals", count, size) if count and self.compact_nav else
                     theme.glyph("approvals", size=size))
        said = tr("{count} open questions, on this machine and every host", count=count) if count else ""
        item.setToolTip(self.nav_tooltip("approvals") + (f"\n{said}" if said else ""))
        item.setData(Qt.ItemDataRole.AccessibleTextRole, tr("Approvals") + (f": {said}" if said else ""))
        font = QFont(item.font())
        font.setBold(bool(count))
        item.setFont(font)
        if count:
            item.setForeground(QBrush(QColor(theme.color("bad"))))
        else:
            item.setData(Qt.ItemDataRole.ForegroundRole, None)  # the theme's navigation colour
        tooltip = getattr(getattr(self, "tray", None), "setToolTip", None)  # the tray icon, if there is one
        if tooltip is not None:
            tooltip("sandbox-ai" + (f"\n{said}" if said else ""))
        set_icon = getattr(getattr(self, "tray", None), "setIcon", None)
        if set_icon is not None and getattr(self, "tray_attention", None) != bool(count):
            self.tray_attention = bool(count)
            set_icon(theme.app_icon(attention=bool(count)))  # the logo, with an orange dot while questions wait

    def questions_changed(self, count, new):
        # Said every second (each scan of the questions): the entry and the tray only when the count changed - setting
        # an item's icon again (a new QIcon each time) re-laid out and repainted the navigation every second.
        self.close_settled_toasts()
        changed = count != getattr(self, "pending_count", None)
        self.pending_count = count
        if changed:
            self.show_question_count()
        self.show_asking()
        if new and backend.setting("notify"):
            from . import rich_notice
            from .pages import describe_rich, why_asked
            entries = [(entry[0], entry[1], entry[2] if len(entry) > 2 else None) for entry in new]
            # One notification per new question, each leading to its own question; a canary that went off first (an
            # alarm: an error toast stays until it is closed), anything else waits for an answer (a warning). A flood
            # of questions at once: the first NOTIFY_AT_ONCE apart, the rest counted in one more.
            entries.sort(key=lambda e: not (isinstance(e[1], dict) and e[1].get("kind") == "canary"))
            for run, question, key in entries[:NOTIFY_AT_ONCE]:
                canary = isinstance(question, dict) and question.get("kind") == "canary"
                # A tool call whose arguments the notification cannot show whole is allowed only where they are
                # seen whole (the Approvals page, the Questions window), as sandbox-ai's own notification does.
                whole = not isinstance(question, dict) or backend.question_details(question)[1]
                # At a glance: the start in bold, what it asks for (the address in the accent colour), why.
                asks = rich_notice.lines(describe_rich(question), rich_notice.recognise(why_asked(question), "why"))
                toast = self.notify(rich_notice.fmt(tr("sandbox-ai asks: {sandbox}"), sandbox=rich_notice.session(run)),
                                    asks,
                                    level="error" if canary else "warning",
                                    action=self.question_actions(key, canary, whole=whole))
                if toast is not None and key is not None:
                    self.question_toasts[key] = toast
                    toast.closed.connect(lambda _toast=None, k=key: self.question_toasts.pop(k, None))
            rest = entries[NOTIFY_AT_ONCE:]
            if rest:
                self.notify(tr("sandbox-ai asks: {count} more questions", count=len(rest)),
                            tr("They wait on the Approvals page."), level="warning",
                            action=(tr("Open approvals"), self.show_approvals_questions))

    def show_asking(self):
        """Which starts ask (marked on the Sessions page), and how many questions wait on each host (Hosts page): only
        the questions that still wait - the Approvals page also keeps those that timed out or were answered."""
        approvals = self.built("approvals")
        questions = getattr(approvals, "questions", {}) or {}
        keys = [key for key, entry in questions.items()
                if isinstance(entry[1], dict) and backend.question_state(entry[1]) == "open"]
        sandboxes, hosts = self.built("sandboxes"), self.built("hosts")
        if sandboxes is not None:
            sandboxes.set_asking({(host, run) for host, run, _ in keys})
        if hosts is not None:
            counts = {}
            for host, _, _ in keys:
                counts[host] = counts.get(host, 0) + 1
            hosts.set_questions(counts)

    @property
    def question_toasts(self):
        """{question key: its notification (a toast)} while the toast is shown."""
        if "_question_toasts" not in self.__dict__:
            self._question_toasts = {}
        return self._question_toasts

    def close_settled_toasts(self):
        """One answer anywhere settles a question everywhere: the toast of a question answered (here, on the
        Approvals page, in the Questions window, on the command line or the web) or ended closes."""
        approvals = self.built("approvals")
        if approvals is None or not self.question_toasts:
            return
        settled = getattr(approvals, "settled", lambda key: key not in approvals.questions)
        for key, toast in list(self.question_toasts.items()):
            if settled(key):
                self.question_toasts.pop(key, None)
                with contextlib.suppress(RuntimeError):  # deleted meanwhile
                    toast.close()

    def question_actions(self, key, canary=False, whole=True):
        """The buttons of a question's notification: answered right there, at once - the click is the answer: Allow
        once, Allow for this run (every same request until this sandbox stops), Allow always (remembered for the
        project), Deny for this run, Block always (remembered for the project; user 2026-11-17: no second window
        after a click - the Approvals page offers Undo), as on the Approvals page - and the way to its page. A scope
        the question cannot get there (its caps: the policy, the run's security mode, the kind) is left out here (a
        notification says no why; the page's button does). A canary's alarm only leads to its page. Not WHOLE (a
        tool call whose arguments the notification shows shortened): no Allow, which is given where they are seen
        in full."""
        from .pages import ALLOW_SCOPES
        open_page = (tr("Open approvals"), lambda k=key: self.open_question(k))
        if canary:
            return open_page
        approvals = getattr(self, "approvals", None)
        entry = approvals.questions.get(key) if approvals is not None and key is not None else None
        # (the main answer first: Allow for this run on a connection or a lookup, else Allow once - pages.main_scope;
        # a notification has no default action: a click on its text answers nothing)
        from .pages import main_scope
        first = main_scope(approvals, entry) if entry is not None else "once"
        scopes = sorted(ALLOW_SCOPES, key=lambda item: item[1] != ("run" if first == "name" else first))
        allow = [(tr(label), lambda k=key, s=scope: self.answer_question(k, "allow", s))
                 for _, scope, label in scopes
                 if entry is None or approvals.scope_refused(entry, scope) is None] if whole else []
        # A connection whose NAME can be proven: allowed as a name for the run, or always (every address of it).
        from .pages import NAME_SCOPES, name_refused
        named = [(tr(label), lambda k=key, s=scope: self.answer_question(k, "allow", s, name=True))
                 for scope, label in NAME_SCOPES if scope != "once" and entry is not None
                 and name_refused(approvals, entry, scope) is None] if whole else []
        # A question of a kind (a young package version, a new package, a push with warnings): the whole kind at once.
        from .pages import kind_host_label, kind_host_refused, kind_refused
        kinds = [(tr(label), lambda k=key, d=decision: self.answer_question(k, d, "run", all_of_kind=True))
                 for decision, label in (("allow", N_("Allow all of this kind")), ("deny", N_("Deny all of this kind")))
                 if entry is not None and kind_refused(approvals, entry, decision) is None] if whole else []
        # ... and for a push's host only, kept in the project (pushes@HOST: its later starts never ask)
        where = approvals.sai.kind_host(entry[1]) if whole and entry is not None and \
            entry[1].get("category") == "pushes" else None
        if where and kind_host_refused(approvals, entry) is None:
            kinds.append((kind_host_label(where), lambda k=key: self.answer_question(k, "allow", "run",
                                                                                      all_of_kind=True, keep_host=True)))
        if first == "name":  # (from the second question for its name: Allow the name for this run first)
            allow, named = named, allow
        return [*allow, *named,
                (tr("Deny for this run"), lambda k=key: self.answer_question(k, "deny", "run")),
                *kinds,
                *([(tr("Block always"), lambda k=key: self.answer_question(k, "deny", "always"))]
                  if entry is not None and approvals.answer_rules(entry)["block"] is None else []),
                open_page]

    def answer_question(self, key, decision, scope, name=False, all_of_kind=False, keep_host=False):
        """A notification's answer: the Approvals page sends it (the same checks as its own buttons) without asking
        again - the button clicked on the notification was the answer, "always" too. A question answered
        or ended meanwhile is left alone, and why an answer cannot be given is said (the page may not be shown)."""
        approvals = self.approvals
        entry = approvals.questions.get(key)
        if entry is None or approvals.settled(key):
            self.notify(tr("Not answered"), tr("The question is not open any more."), level="info")
            return
        rules = approvals.answer_rules(entry)
        refused = rules["allow"] if decision == "allow" else rules["block"] if scope == "always" else rules["deny"]
        if refused is None and decision == "allow" and not all_of_kind:
            refused = approvals.scope_refused(entry, scope)
        if refused is None and all_of_kind:
            from .pages import kind_host_refused, kind_refused
            refused = kind_host_refused(approvals, entry) if keep_host else kind_refused(approvals, entry, decision)
        if refused:
            self.notify(tr("Not answered"), refused, level="info", action=(tr("Open approvals"),
                                                                             lambda k=key: self.open_question(k)))
            return
        if name:
            from .pages import name_refused
            refused = name_refused(approvals, entry, scope)
            if refused:  # (its question on the Approvals page, as the other refusals' - dead-end round R16)
                self.notify(tr("Not answered"), refused, level="info", action=(tr("Open approvals"),
                                                                                 lambda k=key: self.open_question(k)))
                return
        approvals.answer(decision, scope, entry=entry, parent=self, asked=True, name=name, all_of_kind=all_of_kind,
                         keep_host=keep_host)
        self.close_settled_toasts()

    def watcher_heartbeat(self):
        """Refresh the app's heartbeat while it runs: the questions wait on its Approvals page (and it notifies of
        them when its settings say so), so no launcher shows a notification of its own meanwhile - not for a
        question, nor a safeguard or a limit (approvals.desktop_notification), only a canary's alarm."""
        self.heartbeat_written(self.sai.watcher_heartbeat(True))

    def beat(self):
        """The heartbeat timer's way: the file is written in a thread (a state folder on a disk that hangs must not hang
        the window), one write at a time; watcher_heartbeat is the same on the calling thread."""
        if getattr(self, "beating", False):
            return
        self.beating = True

        def done(result, error):
            self.beating = False
            if self.heartbeat_timer.isActive():  # (not once the app is quitting: shutdown took the heartbeat away)
                self.heartbeat_written(result is True and error is None)
        background(self.sai.watcher_heartbeat, True, owner=self, timeout=30, what="the app's heartbeat", done=done)

    def heartbeat_written(self, written):
        self.heartbeat_on = written
        if not self.heartbeat_on and not getattr(self, "heartbeat_warned", False):
            # Said once: then every question comes twice - the app's notification and the launcher's own.
            self.heartbeat_warned = True
            applog.log("WARNING", "approvals", tr(
                "The sandbox-ai in {path} cannot be told that this app shows the questions (it is older than "
                "0.1.86, or its state folder cannot be written): each question also comes as the launcher's own "
                "desktop notification. Update sandbox-ai; runs started before stay so until they are restarted.",
                path=printable(self.sai.directory)))

    def open_question(self, key):
        """A notification's action: the Approvals page's Questions with its question selected (when it is still
        open)."""
        self.show_approvals_questions()
        if key is not None:
            self.approvals.select_question(key)

    def show_approvals_questions(self):
        """The Approvals page at its Questions tab (a question's notification; the page keeps its tab otherwise)."""
        self.show_page("approvals")
        if hasattr(self.approvals, "show_questions"):
            self.approvals.show_questions()

    def safeguard_popup(self, level, title, text, entry=None):
        """A safeguard refused or ended something in a running sandbox: a warning (an error for a canary, an
        out-of-memory kill, a failed check), with the way to the Safeguards tab - or, for a single record ENTRY whose
        fix the app can do, that fix (Allow… / Restart with it, safeguards_view.apply_fix, asked first)."""
        from . import safeguards_view
        label = safeguards_view.fix_button_text(entry) if entry else ""
        if label:
            self.notify(title, text, level=level, action=(label, lambda: safeguards_view.apply_fix(
                self, self.sai, entry.get("host") or "local", entry)))
            return
        self.notify(title, text, level=level, action=(tr("Show safeguards"), self.show_safeguards))

    def safeguard_hosts(self):
        """The hosts of sandbox-ai hosts with a running start, as the Sessions page read them last: their safeguard
        records are announced too (SafeguardAlerts)."""
        page = self.built("sandboxes")
        return [] if page is None else sorted(name for name, found in getattr(page, "remote", {}).items()
                                              if any(i.state in ("running", "paused") for i in found))

    def safeguards_arrived(self, records):
        """New safeguard records: into the Safeguards tab when the Activity page was made (else it reads them
        all when it is first shown)."""
        page = self.built("activity")
        if page is not None:
            page.safeguards.add_live(records)
            page.dns_lists.add_live(records)

    def show_safeguards(self):
        self.show_page("activity")
        self.activity.show_safeguards()

    def orphan_told(self, page, title, text, target):
        """Starts seen orphaned (their supervisor gone, their pod on): the error notice - shown whatever the
        notification setting says - with Stop, Resume and its supervisor log for one start, the Sessions page for
        several; their terminal tabs marked. TARGET (the page's: "host", "name" - None for several -, "keys",
        "names") keeps the notice shown and how its tabs lose the mark: the page takes both away once none of them
        is orphaned any more (orphans_now)."""
        host, name = target["host"], target.get("name")
        if name is not None:
            key = target["keys"][0]
            action = [(tr("Stop"), lambda: page.orphan_action("stop", key)),
                      (tr("Resume"), lambda: page.orphan_action("resume", key)),
                      (tr("Show log"), lambda: page.orphan_action("log", key))]
        else:
            action = (tr("Show"), lambda: (self.show_page("sandboxes"), page.show_host(host)))
        target["toast"] = self.notify(title, text, level="error", always=True, action=action)
        terminals = self.built("terminals")
        if terminals is not None and hasattr(terminals, "mark_orphaned"):
            for one in target.get("names") or [name]:
                terminals.mark_orphaned(host, one, (target.get("texts") or {}).get(one) or f"{title}\n{text}")
            target["unmark"] = terminals.unmark_orphaned

    def open_host_shell(self, host):
        """A shell of yours on HOST (the Sessions page's host row): a tab of the Terminals page, shown."""
        self.show_page("terminals")
        self.terminals.host_shells.open_host(host)

    def notify(self, title, text, level="warning", action=None, always=False):
        """A notification of LEVEL (info, success, warning, error): a popup in the app's theme at the corner of
        the screen, or the desktop's own (setting notify_style; also where a window cannot place itself, e.g.
        on Wayland). Title and text are plain text: control characters are shown escaped, and for the desktop's
        notification, whose body may hold markup, what the agent chose is HTML-escaped (notifications.py).
        ACTION: (label, callback) for a button on the popup. Warnings and errors also ask for attention in the
        task bar.
        With the setting notifications off (the default) nothing pops up: the notification goes into the log only
        (the log window, its level kept), and None is returned. Questions wait on the Approvals page all the same,
        and the app still tells the launchers that it shows them (watcher_heartbeat), so no launcher pops up its own.
        ALWAYS: shown with the setting off too - a sandbox that died or lost its supervisor (an error the human must
        see at once)."""
        shown = backend.setting("notifications") or always
        applog.log({"error": "ERROR", "warning": "WARNING"}.get(level, "INFO"), "notifications",
                   f"{title}: {text}" if text else title)
        from . import operator_window
        operator_window.forward(title, text, level)  # (an operator window of the sandbox it names says it too)
        if not shown:
            return None
        style = backend.setting("notify_style")
        toast = self.notifier.show(level, title, text, seconds=backend.setting("notify_seconds"),
                                   style=style if style in ("themed", "system") else "themed", action=action)
        if level in ("warning", "error"):
            QApplication.alert(self)
        return toast

    # -- the storage check --

    def storage_due(self, now=None):
        """Whether the storage check is due on this machine: Settings › Storage (storage_check: off, weekly, daily)
        and when it ran last there (by this app, the command line or another app: storage.json)."""
        defaults, problem = self.sai.sandbox_defaults()
        every = {"daily": 86400, "weekly": 7 * 86400, "off": None}.get(defaults.get("storage_check", "weekly"),
                                                                      7 * 86400)
        if problem or every is None:
            return False
        last = self.sai.storage_last_check()
        return last is None or (time.time() if now is None else now) - last >= every

    def storage_timed(self):
        """The storage timer: the first look after STORAGE_FIRST_SECONDS, then every STORAGE_EVERY_SECONDS."""
        self.storage_timer.setInterval(STORAGE_EVERY_SECONDS * 1000)
        self.storage_tick()

    def storage_tick(self, force=False):
        """The storage check in the background when it is due (FORCE: now); its answer: storage_checked. Then the
        configured hosts' (storage_hosts_tick)."""
        self.storage_hosts_tick(force)
        if self.storage_running or not (force or self.storage_due()):
            return False
        self.storage_running = True
        background(lambda: self.sai.storage_check(LOCAL), owner=self, timeout=1800, what="sandbox-ai gc --check",
                   done=self.storage_checked)
        return True

    storage_full_said = False  # (the storage check failed on a full disk: said once, until a check answers)

    def storage_checked(self, result, error):
        self.storage_running = False
        if error is not None or not isinstance(result, dict):
            applog.log("INFO", "storage", f"the storage check did not answer: {printable_text(error)}")
            from . import widgets
            if error is not None and widgets.no_room(printable_text(error)) and not self.storage_full_said:
                # (the one moment the notice matters most was silent: a full disk - said, with the way out)
                self.storage_full_said = True
                self.notify(tr("Storage"), printable_text(error), level="error",
                            action=(tr("Free space…"), lambda: (self.show_page("sandboxes"),
                                                                 self.sandboxes.optimize(LOCAL))))
            return
        self.storage_full_said = False
        self.sandboxes.refresh_soon(again=True)  # (the Size column: the sizes of this check)
        text = storage_notice(result)
        if text:
            self.notify(tr("Storage"), text, level="warning" if result.get("above") is True else "info",
                        action=(tr("Optimize…"), lambda: (self.show_page("sandboxes"), self.sandboxes.optimize(LOCAL))))

    # -- the storage check of the configured hosts (storage_hosts.py) --

    def storage_hosts_on(self):
        """The hosts of `sandbox-ai hosts` (not this machine) whose storage the app checks."""
        try:
            entries = self.sai.host_entries() if self.sai.hosts_supported() else []
        except (OSError, ValueError) as exc:
            applog.swallowed("ui", "MainWindow.storage_hosts_on: the hosts list", exc)
            return []
        used, settings = self.state.get(storage_hosts.USED, [], list), backend.app_settings()
        return [e["name"] for e in entries if isinstance(e, dict) and isinstance(e.get("name"), str)
                and e.get("kind") != "local" and e["name"] != LOCAL and storage_hosts.is_on(e["name"], used, settings)]

    def storage_hosts_checked(self):
        """{host: what its last check said} (storage_hosts.kept), as the app keeps it."""
        found = self.state.get(storage_hosts.CHECKED, {}, dict)
        return {host: entry for host, entry in found.items() if isinstance(entry, dict)}

    def storage_hosts_due(self, now=None):
        """The hosts whose storage check is due now, in the list's order."""
        defaults, problem = self.sai.sandbox_defaults()
        local = "weekly" if problem else defaults.get("storage_check", "weekly")
        checked = self.storage_hosts_checked()
        return [host for host in self.storage_hosts_on() if storage_hosts.due(checked.get(host), local, now)]

    def storage_hosts_tick(self, force=False):
        """The next host whose storage check is due (FORCE: every host that is on), in the background - one host at a
        time; its answer: storage_host_checked, which asks for the next."""
        if getattr(self, "storage_host_running", None):
            return None
        hosts = self.storage_hosts_on() if force else self.storage_hosts_due()
        if force:
            self.storage_hosts_forced = list(hosts[1:])
        if not hosts:
            return None
        applog.log("INFO", "storage", f"the storage check of {printable(hosts[0])} runs (sandbox-ai gc --check there)")
        self.storage_host_now(hosts[0])
        return hosts[0]

    def storage_host_checked(self, host, result, error):
        self.storage_host_running = None
        if error is not None or not isinstance(result, dict):
            applog.log("INFO", "storage", f"the storage check of {printable(host)} did not answer: "
                                          f"{printable_text(error)}")
        checked = self.storage_hosts_checked()
        checked[host] = storage_hosts.kept(result, error)
        self.state.set(storage_hosts.CHECKED, checked)
        hosts = self.built("hosts")
        if hosts is not None:
            hosts.set_storage(checked)
        if error is None and isinstance(result, dict):
            self.sandboxes.refresh_soon(again=True)  # (the Size column of that host's starts)
            text = storage_notice(result, host)
            if text:
                self.notify(tr("Storage of {host}", host=printable(host)), text,
                            level="warning" if result.get("above") is True else "info",
                            action=(tr("Optimize…"), lambda: (self.show_page("sandboxes"),
                                                             self.sandboxes.optimize(host))))
        forced = getattr(self, "storage_hosts_forced", None) or []
        if forced:
            self.storage_host_now(forced.pop(0))
            return
        self.storage_hosts_tick()

    def storage_host_now(self, host):
        """The storage check of HOST now (the Hosts page's Check storage now), unless one of a host runs."""
        if getattr(self, "storage_host_running", None):
            return False
        self.storage_host_running = host
        background(lambda: self.sai.storage_check(host), owner=self, timeout=1800,
                   what=f"sandbox-ai gc --check on {host}",
                   done=lambda result, error: self.storage_host_checked(host, result, error))
        return True

    def storage_hosts_used(self, fleet):
        """The hosts the app uses - those on which the Sessions page found starts - remembered (storage_hosts)."""
        found = {name for name, instances in getattr(self.sandboxes, "remote", {}).items() if instances}
        found |= {name for name, info in (fleet or {}).items() if name != LOCAL and (info or {}).get("running")}
        used = self.state.get(storage_hosts.USED, [], list)
        if not found <= set(used):
            self.state.set(storage_hosts.USED, sorted(set(used) | found))

    # -- updates --

    def start_update_check(self):
        """At the start, as the update mode says (`sandbox-ai update mode --json`, read in the background): off -
        nothing is checked; a newer signed release the last check found - the status line offers it at once; a
        check due (none for a day) - checked now. A sandbox-ai without the update mode: checked as before."""
        if not self.sai.has_update_mode():
            self.check_updates()
            return
        if self.update_clock() < getattr(self, "update_known_until", 0):
            return  # (the last read said no check is due before then: no Python start every hour to hear it again)
        background(self.sai.update_status, owner=self, timeout=90, what="update mode --json",
                   done=lambda data, error: self.update_mode_read(data, error))

    def refresh_malicious_packages(self):
        """The package guard's copy of the known malicious packages, as the update timer refreshes it once a day
        (`sandbox-ai packages update --if-due`: nothing when it is not due or packages_sync is off; never an error): for
        an app used without a terminal and without that timer (the AppImage, the macOS app). Asked at most once an hour."""
        now = self.update_clock()
        call = getattr(self.sai, "call", None)
        if call is None or now < getattr(self, "packages_asked_until", 0):
            return
        self.packages_asked_until = now + 3600
        background(call, "packages", "update", "--if-due", timeout=1800, owner=self,
                   what="packages update --if-due", done=lambda data, error: None)

    def update_mode_read(self, data, error):
        if error is not None or not isinstance(data, dict):
            return  # (unreadable: nothing unasked; Help > Check for updates still asks)
        self.refresh_malicious_packages()  # (as often as the update mode is read: at the start, then about once a day)
        if data.get("mode") == "off":
            self.show_update_text(tr("Update checks are off."), offer=(tr("Update settings…"),
                                                                        lambda: self.open_settings(updates=True)))
            return
        result = data.get("result") if isinstance(data.get("result"), dict) else {}
        if result.get("newer") and isinstance(result.get("available"), str):
            # ("newer": signed by a trusted key - updates.py's verdict, as --check says it)
            self.update_checked(0, f"installed: {data.get('installed')}\navailable: {result['available']}\n"
                                   f"signature: good, by the trusted key {result.get('signer') or ''}\n", "")
        last = data.get("last_check")
        if not isinstance(last, (int, float)) or not 0 <= self.update_clock() - last < 86400:
            self.check_updates()
        else:
            self.update_known_until = last + 86400  # (not due before: start_update_check does not ask until then)

    def check_updates(self):
        """A check the human asked for (Help > Check for updates, the System page's button): it answers in the
        window's status bar wherever they are - that it runs, what it found (update_checked), or that one still runs
        (the user 2026-11-22: "wenn ich auf updates pruefen klicke passiert nichts")."""
        if self.update_check.start(self.sai.command("update", "--check")):
            self.update_asked = True
            self.show_update_text(tr("Checking for a newer sandbox-ai…"))
            self.statusBar().showMessage(tr("Checking for a newer sandbox-ai…"))
        else:
            self.statusBar().showMessage(tr("A check for updates is still running; its result follows here."), 10000)

    def update_checked(self, status, out, err):
        """What `sandbox-ai update --check` found: a newer release signed by a trusted key - the status line offers
        it (Update now… where this copy replaces itself) and a notification tells it once per version; a newer one
        that is not signed so - the status line says why it is not offered; why a check failed (offline, GitHub's
        rate limit) - on the System page, quietly."""
        asked, self.update_asked = getattr(self, "update_asked", False), False
        versions = backend.parse_update_check(status, out)
        if versions is None:
            self.show_update_text(tr("No update information: {why}", why=printable_text(
                backend.update_check_error(status, out, err) or "")[:300]))
            if asked:
                self.statusBar().showMessage(self.update_said, 20000)
            return
        installed, available = versions
        signature = backend.update_check_signature(out)
        if backend.newer(available, installed) and signature != "good":
            why = {"bad": tr("its signature is BAD"), "none": tr("it is not signed")}.get(
                signature, tr("it is not signed by a trusted key"))
            text = tr("sandbox-ai {available} is there, but {why}: not offered", available=available, why=why)
            if not self.update_running:
                self.offer_update()
            self.update_label.setText(text)
            self.update_label.setToolTip(safe_tooltip(tr("Each update must be signed by a release key this copy "
                                                         "trusts; update --check shows the details.")))
            self.show_update_notice(True)
        elif backend.newer(available, installed):
            text = tr("sandbox-ai {available} is available (installed: {installed}); update with: sandbox-ai update",
                      available=available, installed=installed)
            route, where = backend.update_route(self.sai.directory)
            self.offer_update(installed, available, route, where, hint=text)
            self.announce_update(installed, available)
        else:
            # (a copy newer than the newest release - installed from a checkout, another source or a release not
            # published there yet: said so, not just "up to date")
            text = tr("sandbox-ai {installed} is newer than the newest release {available}: nothing to update",
                      installed=installed, available=available) if backend.newer(installed, available) else \
                tr("sandbox-ai {installed} is up to date.", installed=installed)
            if not self.update_running:
                self.offer_update()
        self.show_update_text(text)
        if asked:  # (a check nobody clicked keeps to the System page and the status line's notice)
            self.statusBar().showMessage(text, 20000)

    def announce_update(self, installed, available):
        """The notification of a newer signed release, once per version (state.json remembers it across starts):
        with "Update now…" where this copy replaces itself, else the way it is updated."""
        if self.state.get(UPDATE_ANNOUNCED, "", str) == available:
            return
        self.state.set(UPDATE_ANNOUNCED, available)
        if self.update_offer is not None and self.update_offer[2] in ("user", "root", "self"):
            self.notify(tr("sandbox-ai {available} is available", available=available),
                        tr("installed: {installed}; Update now… in the status line installs it, signed and checked",
                           installed=installed),
                        level="info", action=(tr("Update now…"), self.update_now))
            return
        if self.update_offer is not None:  # (a checkout, a pip installation, a package: its own way, one click)
            self.notify(tr("sandbox-ai {available} is available", available=available),
                        tr("installed: {installed}", installed=installed), level="info",
                        action=(self.update_now_button.text(), self.update_now))
            return
        way = getattr(self, "update_why", "")
        self.notify(tr("sandbox-ai {available} is available", available=available),
                    tr("installed: {installed}; {way}", installed=installed, way=way) if way else
                    tr("installed: {installed}", installed=installed), level="info",
                    action=(tr("Update settings…"), lambda: self.open_settings(updates=True)))

    # -- what runs here and has an update (sandbox-ai outdated) --

    def make_outdated_notice(self):
        """In the status line, while something that runs here has an update: its count; a click opens Settings ›
        Updates, where it is listed and taken."""
        self.outdated_running = False
        self.outdated_button = QPushButton()
        self.outdated_button.setObjectName("outdated_notice")
        self.outdated_button.setFlat(True)
        self.outdated_button.setAccessibleName(tr("New updates"))
        self.outdated_button.clicked.connect(lambda _=False: self.open_settings(updates=True))
        self.outdated_button.hide()
        self.statusBar().addPermanentWidget(self.outdated_button)

    def images_changed(self, _host=None):
        """A build or an update of the app ended (image_changes): what is outdated is read anew, not at its next hour."""
        self.outdated_known_until = 0
        self.start_outdated_check()

    def start_outdated_check(self):
        if self.outdated_running or not getattr(self.sai, "has_outdated", lambda: False)():
            return
        if self.update_clock() < getattr(self, "outdated_known_until", 0):
            return  # (catalogs read lately and no mode auto to take an update in its window: nothing a run would do)
        self.outdated_running = True
        background(lambda: self.sai.outdated(check=True), owner=self, timeout=960, what="outdated --check",
                   done=lambda data, error: self.outdated_checked(data, error))

    def outdated_checked(self, data, error):
        """What `sandbox-ai outdated --check` found: the count in the status line; what is new told once (the command
        keeps what it told); what mode auto took told; in mode ask the question, once per update (state.json)."""
        self.outdated_running = False
        if error is not None or not isinstance(data, dict):
            applog.log("INFO", "outdated", f"not checked: {printable_text(str(error))[:300]}")
            return
        self.outdated_found(data)
        read = data.get("read")
        self.outdated_known_until = read + OUTDATED_READ_EVERY if isinstance(read, (int, float)) and \
            "auto" not in data["modes"].values() and not data["waiting"] else 0
        if data["told"]:  # (the count is the list's and the status line's - never another number; the new ones named)
            self.notify(tr("New updates: {count}", count=len(data["items"]) or len(data["told"])),
                        "; ".join(f"{item['name']}: {what_text(item)}" for item in data["told"][:6]), level="info",
                        action=(tr("Show…"), lambda: self.open_settings(updates=True)))
        if data["taken"]:
            self.notify(tr("Updated what runs here"), ", ".join(data["taken"][:12]), level="success")
        asked = set(self.state.get(OUTDATED_ASKED, [], list))
        modes = data["modes"]  # (an image follows no mode of its own: asked where either mode asks)
        askable = [item for item in data["items"] if item["key"] not in asked and
                   (modes.get(item["category"]) == "ask" or item["kind"] == "image" and "ask" in modes.values())]
        if not askable:
            return
        self.state.set(OUTDATED_ASKED, sorted(asked | {item["key"] for item in askable})[-500:])
        if ask_first(self, "outdated-update", tr("New updates"), update_question(data["items"]), tr("Update")):
            self.open_settings(updates=True, take=True)  # taken where the progress and each result are seen

    def outdated_found(self, data):
        """The status line's count of what runs here and has an update (DATA: backend.outdated_data)."""
        count = len(data.get("items") or [])
        self.outdated_button.setText(tr("New updates: {count}", count=count))
        self.outdated_button.setToolTip(safe_tooltip("\n".join(f"{item['name']}: {what_text(item)}"
                                                               for item in (data.get("items") or [])[:20])))
        self.outdated_button.setVisible(count > 0)

    def make_update_notice(self):
        """In the status line, while a newer sandbox-ai is there: what the check found, and "Update now…" where this
        copy can update itself (install.sh's installation; a system one with sudo) - else the hint stays, and its
        tooltip says why there is no button. After a good update: "Restart the app"."""
        self.update_offer, self.update_running, self.updated_to, self.restart_argv = None, False, None, None
        self.update_notice = QWidget()
        self.update_notice.setObjectName("update_notice")
        row = QHBoxLayout(self.update_notice)
        row.setContentsMargins(0, 0, 0, 0)
        self.update_label = plain_label(word_wrap=False)
        self.update_label.setAccessibleName(tr("Update of sandbox-ai"))
        self.update_now_button = QPushButton(tr("Update now…"))
        self.update_now_button.setAccessibleName(tr("Update sandbox-ai now"))
        self.update_now_button.clicked.connect(lambda _=False: self.update_now())
        self.restart_button = QPushButton(tr("Restart the app"))
        self.restart_button.setAccessibleName(tr("Restart the app"))
        self.restart_button.setToolTip(safe_tooltip(tr("Quit the app the usual way and start it again, with the new "
                                                       "version")))
        self.restart_button.clicked.connect(lambda _=False: self.restart_app())
        row.addWidget(self.update_label)
        row.addWidget(self.update_now_button)
        row.addWidget(self.restart_button)
        self.update_now_button.hide()
        self.restart_button.hide()
        self.update_notice.hide()
        self.update_notice_wanted = False
        self.statusBar().addWidget(self.update_notice)
        self.statusBar().messageChanged.connect(self.follow_message)

    def show_update_notice(self, shown):
        """The status line's update notice wanted (SHOWN) or not. QStatusBar paints its message where this notice
        is (a widget of its left part): shown over a message, the two texts overlapped (the user 2026-11-24). So a
        notice that comes up ends the message there (it is the newer news), and a message that comes later hides it
        for its time (follow_message) - explicitly: QStatusBar's own hiding is undone by the next layout of the bar,
        which shows the notice again over the message."""
        self.update_notice_wanted = shown
        bar = self.statusBar()
        if shown and bar.currentMessage():
            bar.clearMessage()
        self.follow_message()

    def follow_message(self, _message=None):
        """The update notice shown while it is wanted and the status line has no message (show_update_notice)."""
        self.update_notice.setVisible(self.update_notice_wanted and not self.statusBar().currentMessage())

    def offer_update(self, installed=None, available=None, route=None, where=None, hint=""):
        """The status line's notice: "Update now…" beside what the check found when ROUTE (backend.update_route; WHERE:
        the installation's folder) is one that `sandbox-ai update` takes; else HINT, its tooltip saying why there is
        no button. Nothing given: no notice (but "Restart the app" after an update). The menu's entry follows."""
        # (every route has its button: a checkout git pull, a pip installation pip install -U - in a terminal tab -,
        # a package that cannot replace itself its release page; user 2026-12-23: "immer direkt aus der App")
        offered = available is not None and route in ("user", "root", "self", "checkout", "other", "package")
        self.update_offer = (installed, available, route, where) if offered else None
        why = ""
        if offered:
            text = tr("sandbox-ai {available} is available (installed: {installed})", available=available,
                      installed=installed)
            blocker = backend.update_blocker(self.sai.directory) if route in ("package", "other") else None
            self.update_now_button.setText(tr("Open the release page") if route == "package" else tr("Update now…"))
            self.update_now_button.setToolTip(safe_tooltip(
                tr("Installed for every user in {path}: sudo sandbox-ai update runs in a terminal, where sudo asks "
                   "for your password (the app never sees it)", path=printable(where)) if route == "root" else
                tr("Update in a terminal (sandbox-ai update): the release's file for this copy, "
                   "checked against SHA256SUMS and its signature, replaces {path}; the version "
                   "before is kept", path=printable(where))
                if route == "self" else
                tr("This sandbox-ai is a git checkout ({path}): git pull runs in a terminal.", path=printable(where))
                if route == "checkout" else
                tr("A pip installation: pip install -U sandbox-ai-app runs in a terminal.") +
                (" " + printable_text(blocker) if blocker else "") if route == "other" else
                tr("This sandbox-ai runs from a package that does not replace itself: download the new one from the "
                   "release page.") + (" " + printable_text(blocker) if blocker else "") if route == "package" else
                tr("Update to the newest signed release in a terminal (sandbox-ai update); the version before is "
                   "kept")))
        else:
            text = hint if available is not None else ""
        if not text and self.updated_to is not None:
            text = tr("sandbox-ai updated to {version}: restart the app to use it", version=self.updated_to)
        self.update_label.setText(text)
        self.update_why = why  # (plain: the notification says it too)
        self.update_label.setToolTip(safe_tooltip(why) if why else "")
        self.update_now_button.setVisible(offered)
        self.update_now_button.setEnabled(offered and not self.update_running)
        self.restart_button.setVisible(self.updated_to is not None and not offered)
        self.show_update_notice(bool(text))
        self.actions["self-update"].setEnabled(offered and not self.update_running)

    def update_now(self):
        """"Update now…": asked first (from which version to which), then `sandbox-ai update` - or, for a system
        installation, `sudo sandbox-ai update` - in a terminal tab of the app (or a terminal window, as the setting
        says), where the human answers a password prompt; no password ever passes through the app. Its end:
        update_ended."""
        offer = self.update_offer
        if offer is None or self.update_running:
            return
        installed, available, route, where = offer
        if route == "package":  # (the AppImage, the macOS app, the .pyz that cannot replace itself: the new file)
            self.open_release_page()
            return
        try:
            argv = backend.self_update_command(self.sai, route, where=where)
        except backend.NoSudo as exc:
            warn(self, tr("Update sandbox-ai"), tr(
                "sandbox-ai is installed for every user ({path}): only root can update it, and there is no sudo "
                "here. Run as root (e.g. after su -):\n\n{command}", path=printable(where), command=printable_text(exc)))
            return
        except ValueError as exc:
            warn(self, tr("Update sandbox-ai"), printable_text(exc))
            return
        text = " ".join((
            tr("Update sandbox-ai from {installed} to {available}?", installed=installed, available=available),
            tr("It is installed for every user: the update runs as root, sudo asks for your password in the "
               "terminal.") if route == "root" else tr("It runs in a terminal."),
            tr("The app keeps running; restart it afterwards to use the new version.")))
        if not ask_first(self, "self-update", tr("Update sandbox-ai"), text, tr("Update"), details=shlex.join(argv)):
            return
        self.update_running = True
        self.offer_update(*offer)
        title = tr("Update sandbox-ai to {version}", version=available)
        if not self.in_terminal(argv, title, ended=lambda status: self.update_ended(available, status)):
            self.update_running = False
            self.offer_update(*offer)

    def open_release_page(self):
        """The release page of sandbox-ai (SANDBOX_AI_SOURCE or GitHub) in the browser: a package's new file."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from . import videos
        try:
            url = videos.repository_base(videos.source()) + "/releases/latest"
        except Exception as exc:  # noqa: BLE001 - (a SANDBOX_AI_SOURCE that is no repository address)
            warn(self, tr("Update sandbox-ai"), printable_text(exc))
            return
        if not QDesktopServices.openUrl(QUrl(url)):
            warn(self, tr("Update sandbox-ai"), tr("No browser opened it: {url}", url=url))

    def update_ended(self, available, status):
        """The update's command has ended: 0 - a notification with "Restart the app" (the status line keeps that
        button); else the status line says it failed (its terminal shows why) and "Update now…" may try again."""
        self.update_running = False
        if status == 0:
            self.updated_to = available
            self.offer_update()
            text = self.update_label.text()
            self.show_update_text(text)
            self.notify(tr("sandbox-ai updated"), text, level="success",
                        action=(tr("Restart the app"), self.restart_app))
            return
        if self.update_offer is not None:
            self.offer_update(*self.update_offer)
        self.update_label.setText(tr("The update to {version} failed (exit status {status}): its terminal shows why.",
                                     version=available, status=status))
        self.show_update_notice(True)
        self.show_update_text(self.update_label.text())

    def restart_app(self):
        """Quit the usual way (with its questions) and start the app again: the new process waits for this one to end
        (main.py --wait-for-pid), as the single-instance guard is free only then; started once the window has really
        closed (finish)."""
        self.restart_argv = backend.restart_command(os.getpid(), self.sai.directory)
        if not self.quit_app() and not getattr(self, "stopping", False):
            self.restart_argv = None  # the quit was refused: no restart later

    def start_again(self):
        """The new app, detached (finish: the window has closed for good)."""
        argv, self.restart_argv = getattr(self, "restart_argv", None), None
        if not argv:
            return
        started = QProcess.startDetached(argv[0], argv[1:])
        ok = started[0] if isinstance(started, tuple) else started
        applog.write(f"{applog.header('INFO' if ok else 'ERROR', 'restart')}\n  "
                     f"{'started' if ok else 'could not start'}: {shlex.join(argv)}\n")

    def show_update_text(self, text, offer=None):
        """What the update check says, on the System page (one made later shows it then); OFFER: (words, what does
        it) beside it - the way on as a button, never "Settings › …" in words (audit r8 A8-25)."""
        self.update_said, self.update_said_offer = text, offer
        system = self.built("system")
        if system is not None:
            system.update_text.setText(text)
            if offer is not None:
                system.update_text.offer(*offer)
