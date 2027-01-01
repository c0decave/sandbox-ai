"""The Sessions page: search, bulk actions, cutting the network, groups, the buttons and the right-click menus."""
from __future__ import annotations

import contextlib
import time

from PySide6.QtCore import Qt

from .start_tree import id_host, ID_ROLE, KEY_ROLE, KIND_ROLE, row_id
from .i18n import N_, tr
from .widgets import ago, report_each, safe_tooltip, set_enabled, several
from . import applog, backend, board_follow, canary_pause, l10n, row_work, stop_keep, widgets
from .files import printable, printable_text

from .ui_common import LOCAL
from .ui_sessions_data import (
    ACTION_TITLES, ACTIVE_STATES, ASKS_SUPERVISOR, BULK_ACTIONS, CUT_CHOICES, GROUPS_KEPT, NO_AGENT, ORPHANED_WHY,
    STATE_TITLES,
    STOP_WAIT, TERMINAL_ACTIONS, attach_why_of, terminal_of,
)
from .ui_hooks import ask_first, background, confirm, inform, short_notice



def has_artex(instance):
    """Whether the start INSTANCE runs ARTEX beside it (sandbox-ai list: "artex"): its delete asks about ARTEX's data."""
    record = getattr(instance, "record", None)
    return isinstance(record, dict) and record.get("artex") is True


def ask_artex_data(parent, names):
    """Whether ARTEX's data (its findings) of the sessions NAMES that are deleted goes too: the human's choice, kept
    by default (the safe answer is the default button) - sandbox-ai artex data lists what is kept. The words of the
    delete: ["--artex-data", "delete"] or [] (the host keeps it)."""
    text = several(tr("ARTEX's data (its findings) of these sessions is kept unless you delete it too. Kept, "
                      "sandbox-ai artex data lists it; back it up with: podman volume export VOLUME --output "
                      "artex-data.tar"), names)
    return ["--artex-data", "delete"] if ask_first(parent, "artex-data-delete", tr("ARTEX's data"), text,
                                                   tr("Delete ARTEX's data too"), reject=tr("Keep ARTEX's data")) else []

# An orphaned session (its supervisor gone, its pod on) is resumed only when it keeps its HOME: the resume ends its pod
# first, and one that keeps none would be ended and discarded by it (the web page's rule too: s.keep; 0.2.90 review).
NO_KEEP_ORPHAN = N_("It runs on without its supervisor and keeps no HOME (started with --no-keep): a resume cannot "
                    "continue it. Save your work in it, then Stop ends it.")


def orphan_resumable(instance):
    """Whether INSTANCE is an orphaned session whose resume continues it: its HOME kept (list's "keep")."""
    return bool(instance is not None and instance.state == "orphaned" and instance.kind == "session"
                and (getattr(instance, "record", None) or {}).get("keep"))


class SessionActionsMixin:
    """The Sessions page's search, bulk actions, network cut, groups, buttons and menus."""

    # -- the search above the tree --

    def focus_search(self):
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()

    def search_changed(self, _text=""):
        self.apply_search(reveal=True)
        self.selection_changed()  # (a row hidden is not selected any more: the buttons follow the rows shown)

    def search_words(self):
        """The words typed in the search, as a search compares them (l10n.fold: capitals and accents aside)."""
        return l10n.fold(self.search.text().strip()).split()

    def search_text(self, instance):
        """What the search reads of a start: its name, session, ids, project and workspace folders (the record's own,
        and the others a record lists), folded; nothing is read again for it."""
        record = instance.record if isinstance(instance.record, dict) else {}
        found = [instance.name, getattr(instance, "ident", None), instance.run, instance.session, instance.project]
        found += [record.get(key) for key in ("name", "id", "run", "start", "workspace", "project")]
        listed = record.get("workspaces")
        checks = record.get("workspace_checks")
        for entry in (listed if isinstance(listed, list) else [])[:50]:
            found.append(entry.get("host") if isinstance(entry, dict) else entry)
        for entry in (checks.get("workspaces") if isinstance(checks, dict) and isinstance(checks.get("workspaces"), list)
                      else [])[:50]:
            found.append(entry.get("host") if isinstance(entry, dict) else None)
        return l10n.fold("\n".join(text for text in found if isinstance(text, str) and text))

    def apply_search(self, reveal=False):
        """Hide the start rows that do not hold every word of the search (and the hosts and groups left without a
        start), say how many are shown, and take a hidden row out of the selection; with an empty search every row is
        shown again. REVEAL: after a change of the text, what holds a start that matches is opened."""
        words = self.search_words()
        rows = getattr(self, "rows", self.instances)
        texts = {}

        def matches(item):
            instance = rows.get(item.data(0, KEY_ROLE))
            if instance is None:
                return False
            if instance.key not in texts:
                texts[instance.key] = self.search_text(instance)
            return all(word in texts[instance.key] for word in words)
        shown, total = self.table.filter_rows(matches if words else None, reveal=bool(words) and reveal)
        self.searching = bool(words)
        if words and self.table.selected_item() is None and getattr(self, "wanted", ""):
            self.wanted = ""  # (what was selected is hidden: not selected again by the next read)
        self.search_count.setText(tr("{shown} of {total}", shown=shown, total=total) if words else "")
        self.search_count.setVisible(bool(words))

    def bridge_sessions(self):
        """The agent sessions of this machine that run: what a bridge may join (New bridge…)."""
        from .bridges_view import candidates
        return candidates(self.instances.values())

    def bridge_remote_sessions(self):
        """The agent sessions of the user's hosts that ran at their last look, as HOST:NAME (bridge add takes them)."""
        from .bridges_view import candidates
        return [entry for entry in candidates(self.instances.values(), remote=True) if entry["host"]]

    def bridge_selected(self):
        """The name of the selected start when a bridge may join it (New bridge… offers it as session A)."""
        instance = self.current()
        names = {entry["name"] for entry in self.bridge_sessions()}
        return instance.name if instance is not None and instance.name in names else None

    def current(self):
        """The start of the row selected, or None (none selected, several, or a host's row or a part of a start)."""
        if self.several():
            return None
        item = self.table.selected_item()
        if item is None or item.data(0, KIND_ROLE) != "start":
            return None
        return getattr(self, "rows", self.instances).get(item.data(0, KEY_ROLE))

    def no_start(self):
        """Why the buttons do not act now: no row selected, several, or one that is not a start."""
        if self.several():
            return tr("{count} rows are selected: Stop, Pause, Resume and Delete act on each of them; the other "
                      "buttons on one row.", count=len(self.table.selectedItems()))
        item = self.table.selected_item()
        kind = item.data(0, KIND_ROLE) if item is not None else None
        if kind == "host":
            return tr("A host's row: select one of its starts below it.")
        if kind == "part":
            return tr("What belongs to the start above it: select the start itself to act on it.")
        if kind == "group":
            return tr("MCP servers that belong to no start: select one of them below to act on it.")
        return tr("Select a row first.")

    def several(self):
        """True while more than one row is selected (Ctrl+click, Shift+click)."""
        return len(self.table.selectedItems()) > 1

    @staticmethod
    def log_asked(action, instance=None, detail=""):
        """What the human asked of a start on this page, into the log at INFO: the action, the start's kind, name,
        host and state (DETAIL: what else was chosen). The command it runs and how it ends follow (command,
        background); a refusal is said where it is shown."""
        if instance is None:
            applog.log("INFO", "sandboxes", f"{action}: asked" + (f" ({detail})" if detail else ""))
            return
        host = getattr(instance, "host", LOCAL)
        applog.log("INFO", "sandboxes", f"{action}: asked for {instance.kind} {printable(instance.name)} on "
                   f"{'this machine' if host == LOCAL else printable(host)} (state {instance.state})"
                   + (f", {detail}" if detail else ""))

    def selected_starts(self):
        """The starts of the rows selected, top to bottom (hosts' rows and what belongs to a start left out)."""
        kept = self.__dict__.get("selected_kept")
        if kept is None:
            return self.read_selected_starts()
        if kept[0] is None:
            kept[0] = self.read_selected_starts()
        return list(kept[0])

    def read_selected_starts(self):
        rows = getattr(self, "rows", self.instances)
        found = []
        chosen = getattr(self.table, "selected_in_order", None)
        for item in chosen() if callable(chosen) else (i for i in self.table.every_item() if i.isSelected()):
            if item.data(0, KIND_ROLE) == "start":
                instance = rows.get(item.data(0, KEY_ROLE))
                if instance is not None and instance not in found:
                    found.append(instance)
        return found

    def bulk_why(self, instance, action):
        """Why ACTION (BULK_ACTIONS) cannot act on INSTANCE as one of several (None: it can) - as the buttons say for
        one; a stopped session is resumed alone (its HOME is reviewed first)."""
        remote = getattr(instance, "host", LOCAL) != LOCAL
        kind, state = instance.kind, instance.state
        shown = tr(STATE_TITLES.get(state, state))
        held = row_work.why(self, instance)
        if held is not None:  # (a command acts on it already: left out, the others go on)
            return held
        if instance.key.startswith("ended:"):
            return tr("It ended: History… shows what happened to it.")
        if remote and self.stale(instance) is not None:
            return self.unanswered(instance.host, tr("{host} does not answer.", host=printable(instance.host)))
        if kind == "unregistered":
            return tr("It has not registered with sandbox-ai (yet).")
        if action == "stop":
            if kind == "run" and not remote and not (self.stoppable and instance.run):
                return tr("This sandbox-ai cannot stop it from outside: end it in its terminal.")
            ok = state in ("running", "paused", "orphaned") if remote or kind == "session" else state in ACTIVE_STATES
        elif kind == "mcp":
            return tr("An MCP server only stops.")
        elif action == "delete":
            if kind != "session":
                return tr("Only for sessions.")
            ok = state in ("stopped", "damaged")
        elif kind not in ("session", "run") or (kind == "run" and not remote and not backend.valid_run(instance.name)):
            return tr("Only for sessions.")
        elif action == "pause":
            ok = state == "running"
        else:
            if state in ("stopped", "orphaned") and kind == "session":
                return tr("Stopped: resume it alone (its HOME is reviewed first).")
            if canary_pause.by_canary(instance):
                return tr("A canary paused it: resume it alone (it asks about the canary first).")
            ok = state == "paused"
        return None if ok else tr("Not while its state is {state}.", state=shown)

    def update_bulk_buttons(self):
        """Several rows selected: Stop, Pause, Resume and Delete act on those of them they can act on; every other
        button acts on one row and waits."""
        starts, why = self.selected_starts(), self.no_start()
        for button in [*self.run_buttons, *self.transfer_buttons.values(), self.resume_with_button,
                       self.restart_button, self.manage_buttons["rename"], self.manage_buttons["history"]]:
            set_enabled(button, False, why)
        for action, button in [("stop", self.stop_button), *self.session_buttons.items()]:
            if action not in BULK_ACTIONS:
                set_enabled(button, False, why)
                continue
            # (a row a command holds is left out without its words: 300 selected, 250 held - 1000 sentences made and
            # dropped at each command that ended)
            able = [instance for instance in starts if not row_work.held(self, instance)
                    and self.bulk_why(instance, action) is None]
            reason = None if able else tr("None of the selected can: {why}", why=self.bulk_why(starts[0], action)) \
                if starts else why
            set_enabled(button, bool(able), reason,
                        tooltip=tr("{action}: {count} of the {total} selected", action=tr(ACTION_TITLES[action]),
                                   count=len(able), total=len(starts)))
        self.update_report_button()
        host = self.host_filter.currentData()
        for key in ("usage", "clean"):
            why = tr("Choose a host above (or select a start of the host to clean up on).") if host is None else \
                self.clean_wait(host) if key == "clean" else None
            set_enabled(self.manage_buttons[key], why is None, why)

    def bulk(self, action, found=None, starts=None, again=None, kept=None):
        """ACTION (BULK_ACTIONS) on every selected start it can act on: one question naming them (and those left
        out, with why), then side by side in the background (at most widgets.PARALLEL at once, each row held until its
        own command ended: row_work.each); what failed is said together at the end, in their order. A stop:
        what each got during its run that its project file lacks (FOUND, stop_keep.read_lists) read first, one list
        per start in the one question, saved before each stops. STARTS: the ones selected when Stop was chosen (the
        lists are theirs: a selection changed during the read is not what is asked about)."""
        starts = self.selected_starts() if starts is None else starts
        able = [instance for instance in starts if self.bulk_why(instance, action) is None]
        title = tr(ACTION_TITLES[action])
        if action == "resume" and able and again is None:
            # What a stopped session's last run released for the run: read first, asked in the one question below.
            stop_keep.with_again(self, self.sai, [(getattr(i, "host", LOCAL), i.name) for i in able
                                                  if i.kind == "session" and i.state == "stopped"],
                                 lambda lists: self.bulk(action, found, starts, lists),
                                 runner=row_work.runner(self, able, run=background))
            return
        if action == "resume" and able and kept is None:
            # What you kept 'always' that their next start does not read (a start with --no-config, another --config):
            # read next, asked in a question of its own after the one above.
            stop_keep.with_kept(self, self.sai, [(getattr(i, "host", LOCAL), i.name) for i in able
                                                 if i.kind == "session" and i.state == "stopped"],
                                lambda lists: self.bulk(action, found, starts, again, lists),
                                runner=row_work.runner(self, able, run=background))
            return
        if action == "stop" and able and found is None:
            stop_keep.with_lists(self, self.sai, [(getattr(i, "host", LOCAL), i.name) for i in able if i.kind != "mcp"],
                                 lambda lists: self.bulk(action, lists, starts),
                                 runner=row_work.runner(self, able, run=background))
            return
        if not able:
            applog.log("INFO", "sandboxes", f"{action} of {len(starts)} selected: none of them can")
            inform(self, title, tr("None of the selected can: {why}", why=self.bulk_why(starts[0], action))
                   if starts else self.no_start(), modal=False)
            return
        if action == "resume" and self.secrets_for_all(able, lambda: self.bulk(action, found, starts, again)):
            return  # (the secrets the stopped ones name that their hosts lack: asked about first, each in turn)
        names = [self.bulk_name(instance) for instance in able]
        self.log_asked(f"{action} of {len(able)} selected", detail="for " + ", ".join(names) + (
            "; left out: " + ", ".join(f"{self.bulk_name(i)} ({self.bulk_why(i, action)})" for i in starts
                                       if i not in able) if len(able) < len(starts) else ""))
        text = {"stop": tr("Stop these {count} starts? Their agents end; what they did not save is lost (a session's "
                           "HOME is kept).", count=len(able)),
                "pause": tr("Pause these {count} starts?", count=len(able)),
                "resume": tr("Resume these {count} starts?", count=len(able)),
                "delete": tr("Delete these {count} sessions and their HOME? This cannot be undone.",
                             count=len(able))}[action]
        text = several(text, names)
        left = [instance for instance in starts if instance not in able]
        if left:
            text += "\n\n" + tr("Left out:") + "\n" + "\n".join(
                f"- {self.bulk_name(instance)}: {self.bulk_why(instance, action)}" for instance in left)
        released = None
        if action == "delete":
            asked = ask_first(self, "start-delete", title, text, title)
        elif action == "resume" and again:  # the question names what is released again: it is the confirmation
            released = stop_keep.ask_again(self, again)
            asked = released is not None
        elif action == "stop":  # (MCP servers alone: asked as their stop is; with starts: as a start's, with lists)
            asked = ask_first(self, "mcp-stop", title, text, title) if all(i.kind == "mcp" for i in able) else \
                ask_first(self, "start-stop", title, text, title, keep=found)
        else:
            asked = confirm(self, title, text, title)
        if not asked:
            return
        artex_words = ask_artex_data(self, [self.bulk_name(i) for i in able if has_artex(i)]) \
            if action == "delete" and any(has_artex(i) for i in able) else []
        if action == "resume" and kept:
            taken = stop_keep.ask_kept(self, kept)
            if taken is None:
                return
            released = {**(released or {}), **taken}
        wait = self.stop_wait.value()
        if action == "resume":
            for host in sorted({getattr(instance, "host", LOCAL) for instance in able} - {LOCAL}):
                self.started_on.emit(host)

        def call(instance):
            host = getattr(instance, "host", LOCAL)
            if action == "stop" and instance.kind != "mcp":  # what to save first (stop_keep), then the stop
                stop_keep.save_first(self.sai, asked, found, (host, instance.name))
            words = stop_keep.again_words(released, (host, instance.name)) if action == "resume" else []
            artex = artex_words if action == "delete" and has_artex(instance) else []
            if action == "delete" and instance.state == "damaged":  # (its session.json cannot be read: R12)
                args = ["delete", instance.session or instance.name, "--damaged", "--yes"]
                return self.sai.host_run(host, *args, timeout=180) if host != LOCAL else \
                    self.sai.call(*args, timeout=150)
            if host != LOCAL:
                args = [action, *words, instance.name] + (["--yes", *artex] if action == "delete" else [])
                if action == "stop" and wait != STOP_WAIT:
                    args = backend.stop_args(instance.name, wait)
                return self.sai.host_run(host, *args, timeout=180 + wait)
            if action == "stop":
                if instance.kind == "session":
                    return self.sai.call(*backend.stop_args(instance.name, wait), timeout=wait + 60) \
                        if wait != STOP_WAIT else self.sai.call("session", "stop", instance.name, timeout=330)
                if instance.kind == "mcp":
                    return self.sai.stop_mcp(instance.mcp)
                return self.sai.stop_run(instance.run)
            if instance.kind == "run":
                return self.sai.call(action, instance.name, timeout=150)
            return self.sai.call("session", action, *words, instance.session or instance.name,
                                 *(["--yes", *artex] if action == "delete" else []), timeout=150)

        def done(outcomes):
            report_each(self, title, outcomes, self.bulk_name)
            self.refresh_soon(again=True)
            hosts = sorted({getattr(instance, "host", LOCAL) for instance in able} - {LOCAL})
            if hosts:
                self.refresh_remote(hosts)
            stop_keep.said(self)
        # (side by side, each row held until its own command ended: row_work.each; the others stay free)
        row_work.each(self, able, action, call, timeout=420 + wait, runner=background, done=done)

    def bulk_name(self, instance):
        host = getattr(instance, "host", LOCAL)
        name = printable(instance.name)
        return name if host == LOCAL else tr("{name} on {host}", name=name, host=printable(host))

    # -- the kill switch (sandbox-ai net cut) --

    @staticmethod
    def cut_run_of(instance):
        """The run INSTANCE's kill switch is set for: its run on this machine, the run its host's listing names."""
        if getattr(instance, "host", LOCAL) == LOCAL:
            return instance.run
        record = instance.record or {}
        return record.get("run") if isinstance(record.get("run"), str) else instance.name

    def cut_why(self, instance):
        """Why the kill switch cannot act on INSTANCE (None: it can): only a sandbox that runs has a network to cut."""
        if instance.key.startswith("ended:"):
            return tr("It ended: History… shows what happened to it.")
        if getattr(instance, "host", LOCAL) != LOCAL and self.stale(instance) is not None:
            return self.unanswered(instance.host, tr("{host} does not answer.", host=printable(instance.host)))
        if instance.kind == "unregistered":
            return tr("It has not registered with sandbox-ai (yet).")
        # An orphaned start runs too (its supervisor gone, its pod on): net cut reaches it - its control socket, else
        # its pod is stopped.
        if instance.state not in ("running", "paused", "orphaned") or \
                not backend.valid_run(self.cut_run_of(instance) or ""):
            return tr("It does not run.")
        return None

    def cut_targets(self):
        """The starts selected (one or several) whose network the kill switch can cut."""
        chosen = self.selected_starts() if self.several() else [i for i in [self.current()] if i is not None]
        return [instance for instance in chosen if self.cut_why(instance) is None]

    def update_cut_button(self):
        if widgets.held(self.cut_button):
            return  # its own cut runs: enabled again once it is done
        if getattr(self, "cuttable", None) is False:
            set_enabled(self.cut_button, False, tr("This sandbox-ai has no kill switch (sandbox-ai net cut came with "
                                                   "0.1.94): update it."))
            return
        chosen = self.selected_starts() if self.several() else [i for i in [self.current()] if i is not None]
        targets = [instance for instance in chosen if self.cut_why(instance) is None]
        why = None if targets else self.cut_why(chosen[0]) if chosen else self.no_start()
        set_enabled(self.cut_button, bool(targets), why,
                    tooltip=tr("Cut the network of the selected sandboxes at once, also of several, with their MCP "
                               "servers, helpers and team (sandbox-ai net cut); Lift the cut gives back what they "
                               "may reach"))

    def cut_now(self):
        """The cut that holds for the selected starts that run (CUT_CHOICES' modes, "remote+api" for several at
        once): the same for all of them, "" for none; None when they differ (or none is selected)."""
        found = {backend.cut_name((i.record or {}).get("cut")) or "" for i in self.cut_targets()}
        return found.pop() if len(found) == 1 else None

    def show_cut_now(self):
        """The kill switch's menu, opened again, says what holds (the State column says it too): the mode cut now
        ticked, each part of several; Lift the cut only when something is cut."""
        now = self.cut_now()
        parts = set(now.split("+")) if now else set()
        for mode, item in self.cut_actions.items():
            if mode == "off":
                item.setEnabled(now != "")
                item.setToolTip(tr(next(tip for key, _, tip in CUT_CHOICES if key == mode)) if now != "" else
                                tr("Nothing is cut now."))
                continue
            item.setChecked(mode in parts)
            tip = tr(next(tip for key, _, tip in CUT_CHOICES if key == mode))
            item.setToolTip(safe_tooltip(tip + (" " + tr("(holds now)") if mode in parts else "")))

    def cut(self, mode):
        """The kill switch MODE (CUT_CHOICES) for the selected starts that run, at once and without a question (it
        only takes away; Lift the cut gives back): `sandbox-ai net cut RUN MODE` on each one's host, all at the same
        time (a host that does not answer holds up none of the others). The button stays usable: another mode chosen
        meanwhile follows the one still on its way for that sandbox (the later choice wins). What failed is said
        together; what holds shows in the State column and in a notification."""
        targets = self.cut_targets()
        title = tr("Kill switch: {mode}", mode=tr(next(text for key, text, _ in CUT_CHOICES if key == mode)))
        if not targets:
            inform(self, title, self.no_start() if self.current() is None and not self.several() else
                   tr("None of the selected starts runs: only a running sandbox's network can be cut."), modal=False)
            return
        batch = {"title": title, "mode": mode, "left": len(targets), "outcomes": [], "targets": targets}
        for instance in targets:
            self.cut_start(instance, mode, batch)

    def cut_key(self, instance):
        return getattr(instance, "host", LOCAL), self.cut_run_of(instance)

    def cut_start(self, instance, mode, batch):
        """One sandbox's cut, in a thread of its own; one after the other for the same sandbox (only the latest choice
        waits: one chosen before it and not yet sent is dropped)."""
        key = self.cut_key(instance)
        if key in self.cut_flights:
            dropped = self.cut_waiting.get(key)
            if dropped is not None:
                self.cut_finished(dropped[2], dropped[0], None, None)  # replaced before it was sent
            self.cut_waiting[key] = (instance, mode, batch)
            return
        self.cut_flights[key] = instance

        def call():
            result = self.sai.cut_run(key[1], mode, key[0])
            report = backend.cut_report(result)
            if report is None:
                return result
            failures = [f"{entry['name']}: {entry['error']}" for entry in report if not entry["ok"]]
            done_ = [entry["name"] for entry in report if entry["ok"]]
            return (1 if failures else 0, ", ".join(done_), "\n".join(failures))

        def done(result, error):
            self.cut_flights.pop(key, None)
            self.cut_finished(batch, instance, result, error)
            waiting = self.cut_waiting.pop(key, None)
            if waiting is not None:
                self.cut_start(*waiting)
        # (no row held, nor the page: the kill switch never waits, and holds nothing back - row_work)
        row_work.start(self, [], "cut", call, timeout=backend.CUT_WAIT + 30, runner=background, done=done,
                       what=f"sandbox-ai net cut {mode} for {key[1]}" + (f" on {key[0]}" if key[0] != LOCAL else ""))

    def cut_finished(self, batch, instance, result, error):
        """One sandbox of BATCH (one choice in the menu) is done; once all are, what failed and what holds is said."""
        batch["outcomes"].append((instance, result, error))
        batch["left"] -= 1
        if batch["left"]:
            return
        mode, outcomes = batch["mode"], batch["outcomes"]
        failures = report_each(self, batch["title"], outcomes, self.bulk_name)
        if batch.get("emergency") and not failures:  # the emergency stop once more (emergency_follows): said already
            self.refresh_soon(again=True)
            return
        reached = []
        for instance_, result_, error_ in outcomes:
            if instance_ not in failures and error_ is None and isinstance(result_, tuple):
                reached.append(printable(result_[1]) if result_[1] else self.bulk_name(instance_))
        if reached:
            text = tr("{names}: {what}.", names=", ".join(reached),
                      what=tr(next(tip for key, _, tip in CUT_CHOICES if key == mode)))
            if mode != "off":
                text += " " + tr("Kill switch › Lift the cut gives it back.")
            self.notice.emit("success" if mode == "off" else "warning", batch["title"], text)
        self.refresh_soon(again=True)
        hosts = sorted({getattr(target, "host", LOCAL) for target in batch["targets"]} - {LOCAL})
        if hosts:
            self.refresh_remote(hosts)

    def emergency_follows(self, title):
        """The emergency stop was sent for every sandbox (`net cut --all-runs all`, each one's cut on its own behalf).
        A sandbox's own cut chosen here before it and still on its way, or waiting, lands after it and - asked on that
        sandbox's behalf too - replaced the stop's (another mode) or took it back (Lift the cut): a sandbox the stop
        had cut reached the network again. The stop is the latest choice for each of them: what waits is dropped, and
        the stop is sent once more for each sandbox whose own cut is on its way, after that one (a later choice here
        still follows it)."""
        if not self.cut_flights:
            return
        batch = {"title": title, "mode": "all", "left": len(self.cut_flights), "outcomes": [],
                 "targets": list(self.cut_flights.values()), "emergency": True}
        for key, instance in list(self.cut_flights.items()):
            dropped = self.cut_waiting.pop(key, None)
            if dropped is not None:
                self.cut_finished(dropped[2], dropped[0], None, None)  # replaced before it was sent
            self.cut_waiting[key] = (instance, "all", batch)

    def lift_follows(self):
        """Lift every cut, asked after the emergency stop: the stop's second send (emergency_follows) not sent yet
        is dropped - the later choice holds."""
        for key, (instance, _mode, batch) in list(self.cut_waiting.items()):
            if batch.get("emergency"):
                del self.cut_waiting[key]
                self.cut_finished(batch, instance, None, None)

    # -- the groups: open or closed, kept per host and start --

    def group_toggled(self, item, opened):
        """The human opened or closed ITEM's group (or a start was selected inside it): kept for the next start. A
        running start's: what runs for it is read once it is open (session_components)."""
        if item.childCount() == 0 and item.data(0, KIND_ROLE) != "start":
            return
        key = item.data(0, ID_ROLE)
        self.open_groups.pop(key, None)
        self.open_groups[key] = bool(opened)  # the newest last: the oldest go first when there are too many
        while len(self.open_groups) > GROUPS_KEPT:
            self.open_groups.pop(next(iter(self.open_groups)))
        self.keep_groups()
        if opened and item.data(0, KIND_ROLE) == "start":
            self.read_components()

    def all_folded(self, folded):
        """View › Fold all (FOLDED) or Unfold all: every group closes or opens, new ones too, kept."""
        self.open_groups.clear()
        self.hosts_open = self.starts_open = not folded
        self.keep_groups()

    def keep_groups(self):
        if getattr(self, "state", None) is None:
            return
        section = self.state.section("sandboxes-groups")
        section.update({"open": dict(self.open_groups), "hosts": self.hosts_open, "starts": self.starts_open})
        self.state.schedule()

    def load_groups(self, state):
        saved = state.get("sandboxes-groups", {})
        opened = saved.get("open") if isinstance(saved.get("open"), dict) else {}
        self.open_groups = {key: value for key, value in list(opened.items())[-GROUPS_KEPT:]
                            if isinstance(key, str) and len(key) < 500 and isinstance(value, bool)}
        self.hosts_open = saved.get("hosts") if isinstance(saved.get("hosts"), bool) else True
        self.starts_open = saved.get("starts") if isinstance(saved.get("starts"), bool) else False

    def open_part(self, item):
        """Double-click on what belongs to a start: the row of the start or MCP server it stands for, if listed; a
        part that runs for it: Show on the Board with it selected."""
        if self.open_component(item):
            return
        if item.data(0, KIND_ROLE) != "part" or not item.data(0, KEY_ROLE):
            return
        target = self.table.find_item(row_id(id_host(item.data(0, ID_ROLE)), item.data(0, KEY_ROLE)))
        if target is not None:
            self.table.select_item(target)

    # -- buttons --

    def selection_changed(self):
        instance = self.current()
        if not self.several() and self.has_folders(instance) and instance.key != getattr(self, "folders_for", None):
            self.folders_for = instance.key  # (another row chosen: never again at each refresh of the same row)
            known = self.folders_known.get(instance.key)
            if known is None or time.monotonic() - known[0] > self.FOLDERS_FRESH:
                self.read_folders(instance)  # (its right-click menu's folders ready when it opens)
        if instance is not None and getattr(self, "state", None) is not None:
            self.wanted = instance.key
            self.state.set("sandboxes-selected", instance.key)
        item = self.table.selected_item()
        if self.several():  # what acts on several, and what waits
            self.detail.setText(self.no_start())
        elif instance is None and item is not None:  # a host's row, or what belongs to a start: what it says
            self.detail.setText(" · ".join(text for text in (item.text(0), item.text(1), item.text(6)) if text))
        elif instance is None:
            self.detail.setText(tr("Select a row: the buttons below act on it."))
        elif getattr(instance, "host", "local") != "local":
            folder = self.folder_of(instance)
            self.detail.setText(" · ".join([tr("On {host}", host=printable(instance.host)), printable(instance.name),
                                            *([printable(instance.project)] if instance.project else []),
                                            *([tr("Session folder: {path}", path=printable(folder))] if folder else [])]))
        else:
            parts = [tr("Run {run}", run=printable(instance.run)) if instance.run else tr("not in the run registry")]
            if instance.pid:
                parts.append(f"PID {instance.pid}")
            if backend.mode_of_record(instance.record)[0] and instance.state in ACTIVE_STATES:
                from . import security_mode
                parts.append(tr("Security mode: {mode}", mode=security_mode.mode_text(instance.record, long=True)))
            if instance.project:
                parts.append(printable(instance.project))
            folder = self.folder_of(instance)
            if folder:
                parts.append(tr("Session folder: {path}", path=printable(folder)))
            self.detail.setText(" · ".join(parts))
        running = instance is not None and instance.state in ACTIVE_STATES
        self.llm_status.watch(getattr(instance, "host", "local"), (instance.record or {}).get("llm") if running else None)
        self.update_buttons()
        self.load_devices()

    def update_remote_buttons(self, instance):
        """A start on another host: attach, pause, resume, stop and delete it over SSH, and while it runs what it may
        reach, its workspaces, devices and limits (sandbox-ai there does it, with its own checks); its connection log
        is on that host."""
        host = printable(instance.host)
        from . import terminal
        # (an older sandbox-ai there says no "attachable": a running session is attached as ever - audit r5 S18)
        state, attachable = instance.state, terminal.attachable(
            {**(instance.record or {}), "kind": instance.kind, "state": instance.state})
        running = state in ("running", "paused")
        shown_state = tr(STATE_TITLES.get(state, state))
        stale = self.stale(instance)
        # A host that does not answer: what its rows say is what was seen then; nothing is sent to it from them.
        gone = None if stale is None else self.unanswered(instance.host, tr(
            "{host} does not answer (last seen {ago}): its state now is not known.", host=host, ago=ago(stale)))
        if gone is None and instance.key.startswith("ended:"):
            gone = tr("It ended: History… shows what happened to it.")
        mcp = instance.kind == "mcp"
        for key, button in self.run_named.items():
            why = gone or (tr("An MCP server's sandbox: it only stops (sandbox-ai stop there).") if mcp else
                           None if running or key == "log" else self.stopped_why(instance, tr(
                               "Not while its state on {host} is {state}.", state=shown_state, host=host)))
            # a paused sandbox's supervisor answers nothing (sandbox-ai there: "the sandbox is paused: resume it
            # first"): what asks it resumes it after one question, then does the button's own - as on this machine
            # (live audit r6 G4: Allow… opened its dialog for a paused start of a host)
            paused = why is None and state == "paused" and not mcp and key in ASKS_SUPERVISOR
            if paused:
                why = tr("It is paused: resume it first.")
            # (orphaned: its supervisor there is gone - only its restart gives it one; dead-end round R16)
            orphaned = gone is None and state == "orphaned" and not mcp and key in ASKS_SUPERVISOR
            if orphaned:
                why = tr(ORPHANED_WHY)
            set_enabled(button, why is None, why, fix=self.start_fix(instance, button, why, restart=orphaned)
                        if paused or orphaned else None)
        self.update_browser_button(instance)
        self.update_mcp_buttons(instance, gone)
        # As sandbox-ai there takes them (starts.act): an MCP server only stops; a run without a kept start pauses
        # and resumes but keeps nothing to attach to or delete.
        # (an orphaned session - its supervisor gone, its pod on - is attached, stopped and resumed there as here:
        # sandbox-ai there takes it; dead-end round R12, hotfix 0.2.90; one kept without HOME - --no-keep - is not
        # resumed: NO_KEEP_ORPHAN)
        live = state in ("running", "orphaned")
        rules = {"attach": live and attachable, "attach-app": live and attachable,
                 "shell": live and attachable, "pause": state == "running" and not mcp,
                 "resume": (state in ("paused", "stopped") or orphan_resumable(instance)) and not mcp,
                 "delete": state in ("stopped", "damaged") and instance.kind == "session"}
        for action, button in self.session_buttons.items():
            why = gone or (tr("An MCP server's sandbox: it only stops (sandbox-ai stop there).") if mcp else
                           None if rules.get(action) else
                           tr(NO_KEEP_ORPHAN) if action == "resume" and state == "orphaned" else
                           self.delete_running_why(instance, action, self.terminal_why(
                               instance, action, tr("Not while its state on {host} is {state}.", state=shown_state,
                                                    host=host))))
            set_enabled(button, why is None, why)
        stoppable = state in ("running", "paused", "orphaned")
        why = gone or (None if stoppable else tr("It does not run."))
        set_enabled(self.stop_button, why is None, why,
                    tooltip=tr("End the selected start on {host} (sandbox-ai stop there)", host=host))
        why = gone or (tr(NO_KEEP_ORPHAN) if state == "orphaned" and not orphan_resumable(instance) else
                       None if instance.kind == "session" and state in ("running", "paused", "stopped", "orphaned")
                       else tr("Only for kept starts (sessions)."))
        set_enabled(self.resume_with_button, why is None, why)
        set_enabled(self.restart_button, *self.restart_why(instance, instance.kind, state, gone))
        self.restart_titled(instance)
        self.update_transfer_buttons(instance)
        self.update_manage_buttons(instance, gone)

    def secrets_first(self, host, name, go, extra=()):
        """Before the kept start NAME on HOST starts again (a resume of a stopped one, a restart): the secrets its saved
        options (and EXTRA, typed for this resume) name that HOST keeps none of are asked about - copied from this
        machine on a yes (secret_copy) - and then GO runs. True while that is read or asked (GO runs later, or never:
        Cancel); False: nothing to ask, the caller goes on itself."""
        from . import secret_copy
        return secret_copy.gate(self, host, list(extra), go, runner=lambda *args, **kwargs: background(*args, **kwargs),
                                saved=name)

    def secrets_for_all(self, instances, retry):
        """secrets_first for each stopped kept start of INSTANCES, one after the other (RETRY runs again after each
        answer, the next one is asked then). True while one is read or asked."""
        for instance in instances:
            host = getattr(instance, "host", LOCAL)
            name = instance.session if host == LOCAL and instance.session else instance.name
            if instance.kind == "session" and instance.state == "stopped" and self.secrets_first(host, name, retry):
                return True
        return False

    def remote_action(self, instance, action, wait=None, keep=None, again=()):
        """ACTION (pause, resume, stop, delete) on the start INSTANCE of another host, as `sandbox-ai ACTION NAME`
        there (a stop with --wait WAIT when it is not sandbox-ai's own 30 s); the hosts' starts are read again after
        it. KEEP (a stop): (answer, found, key) of the Stop question - what to save there first (stop_keep). AGAIN (a
        resume): the answer about what its last run released for the run (stop_keep.again_words)."""
        if action == "resume" and instance.state in ("stopped", "orphaned") and instance.kind == "session" and \
                self.secrets_first(instance.host, instance.name,
                                   lambda: self.remote_action(instance, action, wait, keep, again)):
            return
        args = [action, *(again if action == "resume" else ()), instance.name] + (
            ["--damaged", "--yes"] if action == "delete" and instance.state == "damaged" else  # (its record unread)
            ["--yes", *(ask_artex_data(self, [instance.name]) if has_artex(instance) else [])]
            if action == "delete" else [])
        if action == "stop" and wait not in (None, STOP_WAIT):
            args = backend.stop_args(instance.name, wait)
        title = tr("{action} on {host}", action=tr(ACTION_TITLES.get(action, action)), host=printable(instance.host))

        def done(result, error):
            if self.canary_refused(instance, action, result, error):
                return
            self.command_done(title, result, error)
            self.refresh_remote([instance.host])  # a fresh read of that host, also when one runs already
            stop_keep.said(self)
        if action == "resume":
            self.started_on.emit(instance.host)
        seconds = 180 + (wait or 0)

        def run():  # (its thread) a stop: what to save there first
            if keep is not None:
                stop_keep.save_first(self.sai, *keep)
            return self.sai.host_run(instance.host, *args, timeout=seconds)
        # (its row held, not the page: another start's command runs beside it - row_work)
        row_work.start(self, [instance], action, run, timeout=seconds + 120, runner=background, done=done,
                       what=f"sandbox-ai {action} {instance.name} on {instance.host}")

    def update_credentials_button(self, instance):
        """Secrets and logins…: of the selected start's host, named ("… on HOST…" for another host)."""
        host = getattr(instance, "host", LOCAL) if instance is not None else None
        self.credentials_button.setText(tr("Secrets and logins on {host}…", host=printable(host))
                                        if host not in (None, LOCAL) else tr("Secrets and logins…"))
        self.credentials_button.setEnabled(host is not None)
        tip = safe_tooltip(self.no_start() if host is None else tr(
            "The secrets and Git logins of this machine, where the selected start runs: the Credentials page with "
            "this machine chosen (Give to a running sandbox… gives one to this start). For a start that runs: what it "
            "was given during its run, each taken back with Revoke…") if host == LOCAL else tr(
            "The secrets and Git logins of {host}, where the selected start runs: the Credentials page with that host "
            "chosen (Give to a running sandbox… gives one to this start). For a start that runs: what it was given "
            "during its run, each taken back with Revoke…", host=self.host_title(host)))
        if self.credentials_button.toolTip() != tip:  # (set again unchanged, Qt sent a ToolTipChange at every look)
            self.credentials_button.setToolTip(tip)

    def credentials_of(self, instance=None):
        """The Credentials page with the selected start's host chosen."""
        instance = instance or self.current()
        if instance is not None:
            host = getattr(instance, "host", LOCAL) or LOCAL
            self.open_credentials.emit(host)
            # A start that runs: what it was given during its run (Git logins, API keys), each taken back there.
            run = getattr(instance, "run", None) if host == LOCAL else getattr(instance, "name", None)
            if run and getattr(instance, "state", "") == "running" and getattr(instance, "kind", "") in ("run",
                                                                                                         "session"):
                self.open_given.emit(host, str(run))

    # The run actions that add something to a running start or take it out again, grouped in its menus (the user,
    # 2026-11-23: the right-click menu was too long): Add… and Remove…, each opening the kinds - MCP server,
    # skills/plugins, toolchain, workspace, device, service; and Restart with… (what only a restart adds).
    RUN_GROUPS = (("add", N_("Add…"), ("add-mcp", "add-kits", "add-toolchain", "add-workspace", "add-device",
                                       "add-service", "restart-with")),  # (the last: what only a restart adds)
                  ("remove", N_("Remove…"), ("allowances", "remove-mcp", "remove-kits", "remove-toolchain",
                                             "remove-workspace", "remove-device", "remove-service")),
                  # more agents while it runs (agents_live_view.py): one submenu, Agents ▸
                  ("agents", N_("Agents"), ("agents-add", "agents-team", "agents-member-add",
                                            "agents-member-remove", "agents-swap")))

    def table_menu_entries(self):
        """The right click on a start (widgets.context_menu): every command of the buttons around the list, grouped
        (the user 2026-11-24: one long list was overwhelming) - the most used first (to it: Show on the Board, into it;
        its run, the kill switch), then what it may reach and has (Network, Add…, Remove…, Limits…, its secrets), what is inside it,
        copy, move and export, and the rest under Manage; each group between separator lines."""
        part = self.part_menu(self.table.selected_item()) if not self.several() else None
        if part is not None:  # a part that runs for a start: what its kind has elsewhere (session_components)
            return part
        fix = self.host_fix_entry(self.menu_host())  # (a host that does not answer: what fixes that, first)
        fix = [fix, None] if fix is not None else []
        item = self.table.selected_item() if not self.several() else None
        if item is not None and item.data(0, KIND_ROLE) == "host":  # the host's own row: a shell there, first
            fix = [*fix, self.host_shell_entry(self.menu_host()), None]
        session, transfer, manage, run = (self.session_buttons, self.transfer_buttons, self.manage_buttons,
                                          self.run_named)
        raise_limit = self.raise_limit_entry() if not self.several() else None  # (at a limit: that step first)
        fix = [*fix, raise_limit, None] if raise_limit is not None else fix

        def pick(buttons, *keys):
            return [buttons[key] for key in keys if key in buttons]
        group = widgets.MenuGroup
        return [
            *fix,
            self.board_button,  # (the ways to it: first the Board with this session's tab and project)
            self.operator_button,
            *pick(session, "attach", "attach-app", "shell"), *pick(run, "browser"),
            *[entry for entry in [self.artex_entry(self.current())] if entry is not None], None,
            *pick(session, "resume"), self.resume_with_button, self.restart_button, *pick(session, "pause"),
            self.stop_button,
            self.cut_button, self.mode_menu(), self.pentest_entry(), None,
            group(tr("Network"), pick(run, "allow", "revoke", "allowed", "log", "rules", "test-actions", "certificates")),
            *[group(tr(title), pick(run, *keys)) for _, title, keys in self.RUN_GROUPS],
            group(tr("Limits and secrets"), [*pick(run, "limits"), self.credentials_button,  # (one entry: the top level
                  *[e for e in [self.login_entry(self.current())] if e is not None]]), None,  # within 24, Pentest Mode)
            group(tr("Look inside"), [*pick(transfer, "checkpoints", "memory", "files", "storage"),
                                      *pick(manage, "history", "why", "report"), self.logs_group(),
                                      self.folders_group(), self.notes_entry(), self.project_file_entry()]),
            group(tr("Copy, move, export"), pick(transfer, "copy", "move", "duplicate", "export", "export-state",
                                                 "import")),
            self.new_from_group(),
            group(tr("Manage"), [*pick(manage, "rename"), *pick(session, "delete"), self.stop_all_button, None,
                                 *pick(manage, "usage", "clean", "optimize")]),
            None, self.refresh_button]

    def raise_limit_entry(self):
        """"Raise limit…" for the selected start while it keeps working at a limit (list --json "load"): the Limits
        dialog with the suggested values filled in, on its host - the human chooses. None without such a start."""
        from . import load_marks as LM
        instance = self.current()
        load = LM.load_of(getattr(instance, "record", None)) if instance is not None and \
            instance.state in ("running", "paused") else []
        if not load:
            return None
        host = getattr(instance, "host", "local")
        run = instance.name if host != "local" else instance.run
        if not run:
            return None
        values = LM.suggested(load)
        return (tr("Raise limit…"), True, None, lambda: self.limits((host, run), suggested=values),
                tr("A higher limit for the rest of its run (sandbox-ai limits): you choose the value"))

    def host_shell_entry(self, host):
        """"Shell on HOST" (the right click on a host's row; the user, 2026-12-28): a shell of yours on that host - this
        machine's own, or one over SSH on a host of sandbox-ai hosts - as a tab of the Terminals page."""
        host = host or LOCAL
        if host == LOCAL:  # (this computer a whole text of its own in every language: test_host_texts)
            return (tr("Shell on this machine"), True, None, lambda: self.host_shell_wanted.emit(host),
                    tr("A shell of yours on this machine, outside every sandbox, in your home folder: a tab of the "
                       "Terminals page"))
        shown = printable(host)
        return (tr("Shell on {host}", host=shown), True, None, lambda: self.host_shell_wanted.emit(host),
                tr("A shell of yours on {host}, outside every sandbox, in your home folder there: a tab of the "
                   "Terminals page", host=shown))

    def menu_host(self):
        """The host of the row the menu is for: the selected row's (a host's own row, a start, a part of it)."""
        from .start_tree import ID_ROLE, id_host
        item = self.table.selected_item()
        return id_host(item.data(0, ID_ROLE)) if item is not None and item.data(0, ID_ROLE) else None

    def new_from_group(self, instance=None):
        """New from this sandbox ▸ (the right click on a session, and a terminal tab's): a new sandbox with its
        settings, with or without its workspaces; a new project on the Board seeded with its start; a preset of yours
        (session_new_dialogs). INSTANCE: the selected start by default."""
        from . import session_new_dialogs as SND
        if instance is None:
            instance = None if self.several() else self.current()
        return SND.group(self, instance)

    def logs_group(self, instance=None):
        """Logs ▸ (Look inside, and a terminal tab's right click): the start's own logs, each in a log viewer
        (run_logs), the connection log on the Connections page; what it has not greyed with why. INSTANCE: the
        selected start by default."""
        from . import run_logs
        selected = instance is None
        if selected:
            instance = None if self.several() else self.current()
        if instance is None:
            why = self.no_start()
            return widgets.MenuGroup(tr("Logs"), [(tr(title), False, why, None) for _, title, _ in run_logs.LOGS])
        entries = run_logs.menu_entries(instance, lambda which: self.open_run_log(instance, which),
                                        lambda: self.log(instance))
        if selected and "log" in self.run_named:  # (the selected start's: as Network › Connection log is, the same)
            keys = [key for key, _, _ in run_logs.LOGS]
            entries[keys.index("connections")] = self.run_named["log"]
        return widgets.MenuGroup(tr("Logs"), entries)

    # A start's folders (Look inside › Open in the file manager, a terminal tab's File manager; user 2026-11-25):
    # what sandbox-ai list --folders says of it on its host, and its run directory, read in the background and kept
    # FOLDERS_FRESH seconds; one it has not greyed with why.
    FOLDER_NAMES = {"workspace": N_("Workspace"), "home": N_("HOME"), "run-dir": N_("Run folder")}
    FOLDER_WHY = {"home-packed": N_("Its HOME is packed to save space: Resume unpacks it."),
                  "home-gone": N_("Its HOME is not there (any more)."),
                  "home-host": N_("Its HOME is not there on its host: packed (Resume unpacks it) or removed."),
                  "home-mcp": N_("An MCP server's sandbox keeps no HOME of its own."),
                  "home-run": N_("A run without a kept start keeps no HOME of its own."),
                  "run-dir-host": N_("On a host the Files page opens the folders it lists there: its workspaces and "
                                     "HOME."),
                  "run-dir-gone": N_("Its run folder is not there (any more).")}
    FOLDERS_FRESH = 30

    def folder_of(self, instance):
        """INSTANCE's session folder (backend.session_folder), None where it has none or sandbox-ai cannot say."""
        try:
            return self.sai.session_folder(instance)
        except (AttributeError, OSError, ValueError):
            return None

    def paused_why(self, instance, text):
        """TEXT (INSTANCE is paused: something waits for its resume) with the resume as its fix (live_fixes.reason:
        asked once, resumed on its host, then the action)."""
        from . import live_fixes
        return live_fixes.reason(text, getattr(instance, "host", LOCAL) or LOCAL, getattr(instance, "name", None))

    def runs_now(self, instance):
        """Whether the start INSTANCE stands for is listed as running now (after its resume)."""
        host = getattr(instance, "host", LOCAL) or LOCAL
        return any(found.name == instance.name and found.kind == instance.kind and found.state == "running"
                   and (getattr(found, "host", LOCAL) or LOCAL) == host for found in self.instances.values())

    def stopped_why(self, instance, text):
        """TEXT (something cannot act on INSTANCE because it does not run) with the resume as its fix where INSTANCE is
        a stopped kept start: asked once, resumed by this page's own Resume (its HOME's review, what its start
        lacks, on its host), and once it runs the action itself (live_fixes.stopped_reason). Audit r3 A5, R13: "It
        does not run." on every button of a stopped session."""
        if instance is None or instance.kind != "session" or instance.state != "stopped":
            return text
        from . import live_fixes

        def resume():
            self.session("resume", instance)
            self.refresh_soon(again=True)
        return live_fixes.stopped_reason(text, instance.name, getattr(instance, "host", LOCAL) or LOCAL, resume,
                                         lambda: self.runs_now(instance))

    def terminal_why(self, instance, action, text):
        """Why ACTION (Attach, Attach in the app, Shell: TERMINAL_ACTIONS) cannot act on the session INSTANCE now, with
        what fixes it from here - the reason TEXT for anything else. A paused session is resumed on its host after
        one question, a stopped one by this page's own Resume, a host's start that runs without its terminal is
        restarted (attach_why_of: its own reason, never "its state is running") - then the action itself. Audit r4
        P2: plainly greyed beside buttons that resume first."""
        if action not in TERMINAL_ACTIONS or instance is None or instance.kind != "session":
            return text
        if instance.state == "stopped":
            return self.stopped_why(instance, text)
        if instance.state in ("paused", "running"):
            return attach_why_of(instance) or text
        return text

    def delete_running_why(self, instance, action, text):
        """TEXT - why Delete cannot act on the session INSTANCE that runs (or is paused) - with its fix: one question,
        then it is stopped and deleted there (stop_and_delete). Dead-end round R26: Delete was greyed "Not while the
        session is running." where `sandbox-ai delete` on a terminal asks "stop it now, then delete it". TEXT itself
        for any other ACTION or start."""
        if action != "delete" or instance is None or instance.kind != "session" or \
                instance.state not in ("running", "paused", "orphaned") or not backend.valid_run(instance.name or ""):
            return text
        from . import live_fixes
        return live_fixes.with_fix(text, lambda widget, again=None: lambda: self.stop_and_delete(instance))

    def stop_and_delete(self, instance):
        """The session INSTANCE that runs, stopped and then deleted with its HOME on its host, after one question
        (ARTEX's data: asked as at every Delete). `sandbox-ai stop NAME`, then `sandbox-ai delete NAME --yes`."""
        host = getattr(instance, "host", LOCAL) or LOCAL
        name = instance.name if host != LOCAL else (instance.session or instance.name)
        text = tr("{name} runs: stop it now and delete it with its HOME? This cannot be undone.", name=printable(name))
        if host != LOCAL:
            text = tr("On {host}: {text}", host=printable(host), text=text)
        if widgets.choose(self, tr("Delete"), text, [("do", tr("Stop and delete"))]) != "do":
            return False
        artex = ask_artex_data(self, [printable(name)]) if has_artex(instance) else []
        self.log_asked("stop-delete", instance, "stop, then delete --yes")

        def work():  # (its thread) the stop, then - only once it stopped - the delete
            stopped = self.sai.host_run(host, "stop", name, timeout=240)
            if stopped[0] != 0:
                return stopped
            return self.sai.host_run(host, "delete", name, "--yes", *artex, timeout=240)

        def done(result, error):
            self.command_done(tr("Delete"), result, error)
            if host != LOCAL:
                self.refresh_remote([host])
        row_work.start(self, [instance], "stop-delete", work, timeout=600, runner=background, done=done,
                       what=f"stop and delete {name}" + (f" on {host}" if host != LOCAL else ""))
        return True

    def start_fix(self, instance, button, why, restart=False):
        """What a click on BUTTON does while INSTANCE cannot take its action for WHY: resume it (RESTART: restart
        it) on its host after one question, then the action (live_fixes.button_fix)."""
        from . import live_fixes
        return live_fixes.button_fix(self, self.sai, getattr(instance, "host", LOCAL) or LOCAL, instance.name, button,
                                     why, restart=restart)

    @staticmethod
    def has_folders(instance):
        """Whether INSTANCE may have folders to open: a start that is registered - a kept session also when it ended (its
        row of the Ended list: its folders are still there), not a run or an MCP server that ended (it keeps none)."""
        if instance is None or instance.kind == "unregistered":
            return False
        return instance.kind == "session" or not str(instance.key).startswith("ended:")

    def folders_group(self, instance=None, title=None):
        """Open in the file manager ▸ (Look inside; TITLE: a terminal tab's "File manager"): the start's workspaces, its
        HOME and its run directory, each opening the Files page there (on its host: over SSH); what it has not greyed
        with why. Read in the background (start_folders): until then one greyed entry says so."""
        title = title or tr("Open in the file manager")
        if instance is None:
            instance = None if self.several() else self.current()
        if not self.has_folders(instance):
            why = self.no_start() if instance is None else tr("It ended: History… shows what happened to it.") \
                if str(instance.key).startswith("ended:") else tr("It has not registered with sandbox-ai (yet).")
            return widgets.MenuGroup(title, [(tr("Its folders"), False, why, None)])
        known = self.folders_known.get(instance.key)
        if known is None or time.monotonic() - known[0] > self.FOLDERS_FRESH:
            self.read_folders(instance)
        if known is None:
            # (filled where it is open once they came - waiting: the fills of the menus open now, per start)
            return widgets.MenuGroup(title, [(tr("Reading its folders…"), False, tr(
                "Its folders are read in the background: they show here in a moment."), None)],
                later=lambda fill: self.folders_waiting.setdefault(instance.key, []).append(
                    lambda: fill(self.folders_group(instance, title).entries)))
        _when, found, error = known
        if error is not None:
            return widgets.MenuGroup(title, [(tr("Its folders"), False, tr("Not read: {error}",
                                                                          error=printable_text(error)), None)])
        entries = []
        kept = instance.kind == "session"  # (a kept start's run folder is its session folder: where it keeps its state)
        folder = self.folder_of(instance) if kept else None
        for item in found:
            kind = item.get("kind")
            name = tr("Session folder") if kept and kind == "run-dir" else tr(self.FOLDER_NAMES.get(kind, str(kind)))
            path = item.get("path")
            if path:
                shown = path if len(path) <= 70 else path[:30] + "…" + path[-39:]  # (its end says which)
                entries.append((f"{name}: {printable(shown)}", True, None,
                                lambda p=path: self.open_folder(instance, p)))
            else:
                why = self.FOLDER_WHY.get(item.get("why"))
                if kept and kind == "run-dir" and folder:
                    # (on a host: its path is known - opened there as a folder of the host, r3 A15)
                    name = tr("Session folder: {path}", path=printable(folder if len(folder) <= 70 else
                                                                       folder[:30] + "…" + folder[-39:]))
                    if item.get("why") == "run-dir-host":
                        entries.append((name, True, None, lambda p=folder: self.open_folder(instance, p, True)))
                        continue
                if kind == "home" and kept and item.get("why") in ("home-packed", "home-host"):
                    # (packed to save space: unpacked from here, asked once, then opened - dead-end round R16: "Resume
                    # unpacks it" was the only way, a whole start for a look at its files)
                    entries.append((name, False, tr(why), None, None, None, lambda: self.unpack_home(instance)))
                    continue
                entries.append((name, False, tr(why) if why else tr("Not there."), None))
        if folder:
            host = getattr(instance, "host", "local") or "local"
            entries.append((tr("Copy session folder path") if host == "local" else  # (on a host it is a path on THAT host)
                            tr("Copy session folder path (on {host})", host=printable(host)), True, None,
                            lambda: self.copy_session_folder(instance)))
        return widgets.MenuGroup(title, entries or [(tr("Its folders"), False, tr("No folders of it."), None)])

    def unpack_home(self, instance):
        """The packed HOME of the kept start INSTANCE unpacked on its host (`sandbox-ai gc --unpack NAME`), asked once,
        then opened on the Files page; what failed said."""
        from .host_choice import on_host
        host = getattr(instance, "host", LOCAL) or LOCAL
        title = tr("HOME")
        text = tr("The HOME of {name} is packed to save space: unpack it now and open it? It takes its full size on "
                  "the disk again.", name=printable(instance.name))
        if widgets.choose(self, title, on_host(host, text) if host != LOCAL else text,
                          [("do", tr("Unpack and open"))]) != "do":
            return False

        def opened():
            _when, found, _error = self.folders_known.get(instance.key) or (0, [], None)
            path = next((item.get("path") for item in found if item.get("kind") == "home" and item.get("path")), None)
            if path:
                self.open_folder(instance, path)

        def done(result, error):
            status, out, err = result if error is None and isinstance(result, tuple) else (1, "", str(error or ""))
            if status != 0:
                widgets.warn(self, title, on_host(host, tr("Not unpacked: {error}", error=printable_text(
                    (err or out or "").strip()[-600:]) or tr("exit status {status}", status=status))))
                return
            self.folders_known.pop(instance.key, None)
            self.folders_waiting.setdefault(instance.key, []).append(opened)
            self.read_folders(instance)
        row_work.start(self, [instance], "unpack",
                       lambda: self.sai.host_run(host, "gc", "--unpack", instance.name, timeout=600), timeout=660,
                       runner=background, done=done,
                       what=f"sandbox-ai gc --unpack {instance.name}" + (f" on {host}" if host != LOCAL else ""))
        return True

    def copy_session_folder(self, instance):
        """Copy session folder path: the session's folder (where it keeps its state; on its host's disk for a start
        there) onto the clipboard."""
        folder = self.folder_of(instance)
        if not folder:
            return None
        from .widgets import copy_to_clipboard, not_copied
        short_notice(self, tr("Session folder"), tr("Copied: {command}", command=printable(folder)[:300])
                     if copy_to_clipboard(folder) else not_copied())
        return folder

    def read_folders(self, instance):
        """The folders of INSTANCE read in the background (one read per start at a time), kept for folders_group."""
        key = instance.key
        if key in self.folders_flight:
            return
        self.folders_flight.add(key)

        def done(result, error):
            self.folders_flight.discard(key)
            self.folders_known[key] = (time.monotonic(), result if error is None else [],
                                       None if error is None else str(error))
            for fill in self.folders_waiting.pop(key, []):
                fill()
            if len(self.folders_known) > 200:  # (starts that went: the oldest reads dropped)
                for old in sorted(self.folders_known, key=lambda k: self.folders_known[k][0])[:100]:
                    self.folders_known.pop(old, None)
        # (no owner: a read of its own, never what holds the page's buttons as busy() - a command that runs)
        background(self.sai.start_folders, instance, self.folders_scan, what="sandbox-ai list --folders", done=done,
                   timeout=90)

    def open_folder(self, instance, path, anywhere=False):
        """The Files page on PATH, a folder of INSTANCE's host (this machine, or over SSH). ANYWHERE: a folder of
        that host that is no sandbox's workspace or HOME (a session's folder there)."""
        self.log_asked("file-manager", instance, detail=printable(path))
        if self.folder_request is not None:
            self.folder_request(path, getattr(instance, "host", LOCAL) or LOCAL, *([True] if anywhere else []))

    def open_run_log(self, instance, which):
        """The log WHICH of INSTANCE in its viewer (run_logs.open_viewer: one per start and log, raised if open)."""
        from . import run_logs
        why = run_logs.why_not(instance, which)
        if why is not None:
            inform(self, tr(run_logs.TITLES.get(which, which)), why)
            return None
        self.log_asked(f"log-{which}", instance)
        return run_logs.open_viewer(self.window(), self.sai, instance, which, folder_request=self.folder_request)

    def mode_menu(self, parent=None, instance=None):
        """The "Security mode" submenu of a start's right-click menu and of a terminal tab (security_mode.py): the
        five modes, the one that holds ticked, and each once more "and restart" - `sandbox-ai mode RUN MODE
        [--restart]` on the start's host, after a confirmation that lists what changes at once and what needs a
        restart. INSTANCE: the start (default: the row selected; none for several). Disabled with the reason for a
        start that does not run."""
        from . import security_mode
        if instance is None and not self.several():
            instance = self.current()
        previous, self._mode_menu = getattr(self, "_mode_menu", None), None
        if previous is not None:  # the one of the menu shown before
            with contextlib.suppress(RuntimeError):
                previous.deleteLater()
        self._mode_menu = security_mode.menu_for(
            parent or self, instance,
            lambda mode, restart, chosen=instance: security_mode.change(self, self.sai, chosen, mode, restart))
        return self._mode_menu

    def pentest_entry(self, instance=None):
        """The "Pentest Mode" entry of a start's right-click menu and of a terminal tab (security_mode.pentest_entry):
        every restriction lifted at once (`sandbox-ai pentest RUN` on its host), or off again. INSTANCE: the start
        (default: the row selected)."""
        from . import security_mode
        if instance is None and not self.several():
            instance = self.current()
        return security_mode.pentest_entry(self, self.sai, instance)

    def run_menu_entries(self):
        """The run buttons for a context menu (widgets.context_menu): the network's and the rest in their order, the
        add and remove actions as the submenus Add… and Remove… (RUN_GROUPS) where the first of them stood."""
        grouped = {key for _, _, keys in self.RUN_GROUPS for key in keys}
        entries, placed = [], False
        for button in self.run_buttons:
            key = next((k for k, b in self.run_named.items() if b is button), None)
            if key not in grouped:
                entries.append(button)
            elif not placed:
                placed = True
                entries += [widgets.MenuGroup(tr(title), [self.run_named[k] for k in keys if k in self.run_named])
                            for _, title, keys in self.RUN_GROUPS]
        return entries

    def show_on_board(self):
        """Show on the Board: the Board with the selected session's project (the window's board_request)."""
        instance = self.current()
        if self.board_request is not None and board_follow.why_not(instance) is None:
            self.log_asked("show-on-board", instance)
            return self.board_request(instance)
        return False

    def update_board_button(self):
        """Show on the Board: only with one session or sandbox selected (why not, in its tooltip)."""
        why = board_follow.why_not(self.current())
        set_enabled(self.board_button, why is None, why)
        from . import operator_window
        why = self.no_start() if self.current() is None else operator_window.why_not(self.current())
        set_enabled(self.operator_button, why is None and self.operator_request is not None, why)

    def notes_entry(self, instance=None):
        """Look inside › Notes… (user 2026-11-29): the session's notes in a window of their own (notes.py)."""
        if instance is None:
            instance = None if self.several() else self.current()
        why = self.no_start() if instance is None else None if self.notes_request is not None else \
            tr("Not a session the app knows (yet): see Sessions")
        return (tr("Notes…"), why is None, why, lambda: self.notes_request(instance),
                tr("The session's notes (Markdown), kept on this machine; each can be sent to one of its agents"))

    def project_file_entry(self, instance=None):
        """Look inside › Edit project file… (user 2026-12-12): the start's .sandbox-ai.json in the editor with the parser
        and the completion (project_editor.py), on its host too; with the restart offered after a save."""
        from . import project_editor
        if instance is None:
            instance = None if self.several() else self.current()
        why = self.no_start() if instance is None else project_editor.why_not(instance)
        if why is None and self.project_file_request is None:
            why = tr("Not a session the app knows (yet): see Sessions")
        return (tr("Edit project file (.sandbox-ai.json)…"), why is None, why,
                lambda: self.project_file_request(instance),
                tr("The project file of this start in an editor that shows errors as you type and suggests options "
                   "(Ctrl+Space); after a save: restart the session with it"))

    def open_operator(self, instance=None):
        """Operator mode: the selected start's window of its own (the window's operator_request)."""
        instance = instance or self.current()
        if self.operator_request is None or instance is None:
            return None
        self.log_asked("operator-mode", instance)
        return self.operator_request(instance)

    def update_buttons(self):
        """The buttons as the row (or rows) selected and what runs on them say. The rows selected are read once for
        all of them (300 selected: the kill switch's, the report's and the bulk buttons each read them; each command
        of the 300 that ended did - performance round 0.2.92, app pages p2)."""
        self.selected_kept = [None]
        try:
            self.buttons_now()
        finally:
            self.selected_kept = None

    def buttons_now(self):
        instance = self.current()
        self.update_cut_button()  # never held back by another command: the kill switch must act at once
        self.update_board_button()  # (it changes nothing: never held back either)
        self.update_credentials_button(None if self.several() else instance)
        if row_work.page_busy(self):
            # A command that is no row's runs (Clean up, a live change ...): its buttons stay greyed out until it is
            # done; a row of another host never keeps the buttons of the row chosen before (they would act on this
            # machine). Rename, History and Clean up follow the row chosen, so they wait too (they would act on a row
            # the running command may change). A row's own command (row_work) holds only that row: below.
            if instance is not None and getattr(instance, "host", "local") != "local":
                for button in [*self.run_buttons, *self.session_buttons.values(), self.stop_button,
                               self.resume_with_button, self.restart_button]:
                    set_enabled(button, False, tr("A command runs."))
            for button in [*self.manage_buttons.values(), *self.transfer_buttons.values()]:
                set_enabled(button, False, tr("A command runs."))
            return
        if self.several():
            self.update_bulk_buttons()
            return
        if row_work.doing(self, instance) is not None:
            # A command acts on this row (stopping…, starting…): its buttons wait for it, the other rows' do not.
            self.update_manage_buttons(instance)
            row_work.hold_row(self, instance, [
                *self.run_buttons, *self.session_buttons.values(), self.stop_button, self.resume_with_button,
                self.restart_button, *self.transfer_buttons.values(), self.manage_buttons["rename"],
                self.manage_buttons["history"]])
            return
        none = self.no_start()
        if instance is not None and getattr(instance, "host", "local") != "local":
            self.update_remote_buttons(instance)
            return
        if instance is not None and instance.key.startswith("ended:"):
            why = tr("It ended: History… shows what happened to it.")
            for button in [*self.run_buttons, *self.session_buttons.values(), self.stop_button,
                           self.resume_with_button, self.restart_button]:
                set_enabled(button, False, why)
            self.update_transfer_buttons(instance, why)
            self.update_manage_buttons(instance, why)
            return
        self.update_manage_buttons(instance)
        kind = instance.kind if instance else None
        state = instance.state if instance else None
        run_why = (none if instance is None else
                   tr("It has not registered with sandbox-ai (yet): starting, or started by an older sandbox-ai.")
                   if kind == "unregistered" else
                   self.stopped_why(instance, tr("It does not run.")) if not instance.run else None)
        for key, button in self.run_named.items():
            # a paused sandbox's supervisor answers nothing: what asks it waits for the resume (sandbox-ai refuses)
            paused = run_why is None and state == "paused" and key in ASKS_SUPERVISOR
            # an orphaned one's supervisor is gone: only its restart gives it one (dead-end round R16: enabled, and
            # sandbox-ai refused with "stop it, then resume it" to copy)
            orphaned = run_why is None and state == "orphaned" and key in ASKS_SUPERVISOR
            why = run_why or (tr("It is paused: resume it first.") if paused else tr(ORPHANED_WHY) if orphaned else
                              None)
            # (paused: a click resumes it after one question, then does the button's own - live_fixes.button_fix;
            # orphaned: the one restart question)
            set_enabled(button, why is None, why, fix=self.start_fix(instance, button, why, restart=orphaned)
                        if paused or orphaned else None)
        self.update_browser_button(instance)
        self.update_mcp_buttons(instance, run_why)
        # (orphaned: its supervisor gone, its pod on - sandbox-ai attach, shell, stop and resume take it; R12, hotfix
        # 0.2.90; one kept without HOME - --no-keep - is not resumed: NO_KEEP_ORPHAN)
        live = state in ("running", "orphaned")
        rules = {"attach": live, "attach-app": live, "shell": live, "pause": state == "running",
                 "resume": state in ("paused", "stopped") or orphan_resumable(instance),
                 "delete": state in ("stopped", "damaged")}
        no_terminal = instance is not None and terminal_of(instance) in ("missing", "ended")
        no_agent = no_terminal and terminal_of(instance) == "ended"
        foreground = bool(instance is not None and getattr(instance, "foreground", False))
        # A run without a kept start pauses and resumes too (sandbox-ai pause/resume NAME, as on another host); it
        # keeps nothing to attach to or delete.
        plain_run = kind == "run" and bool(instance is not None and instance.run)
        for action, button in self.session_buttons.items():
            if plain_run and action in ("pause", "resume"):
                allowed = state == "running" if action == "pause" else state == "paused"
                why = None if allowed else tr("Not while its state is {state}.", state=tr(STATE_TITLES.get(state, state)))
                set_enabled(button, why is None, why)
                continue
            why = (none if instance is None else tr("Only for sessions.") if kind != "session" else
                   tr("It runs in the foreground of its own terminal (started with --no-tmux or without a terminal): "
                      "there is nothing to attach to.") if foreground and action in TERMINAL_ACTIONS else
                   (tr(NO_AGENT) if no_agent else
                    tr("It runs without its terminal (its start did not make one): stop it and start it again. The "
                       "end of its log:")) + "\n" + printable_text((instance.record or {}).get("terminal_log") or "")
                   if no_terminal and action in TERMINAL_ACTIONS else
                   None if rules[action] else tr(NO_KEEP_ORPHAN) if action == "resume" and state == "orphaned" else
                   self.delete_running_why(instance, action, self.terminal_why(instance, action, tr(
                       "Not while the session is {state}.", state=tr(STATE_TITLES.get(state, state))))))
            # (no terminal, or its agent ended: a click restarts the session after the one restart question)
            set_enabled(button, why is None, why, fix=self.start_fix(instance, button, why, restart=True)
                        if why and kind == "session" and no_terminal and action in TERMINAL_ACTIONS else None)
        why = (none if instance is None else tr("Only for kept starts (sessions).") if kind != "session" else
               tr(NO_KEEP_ORPHAN) if state == "orphaned" and not orphan_resumable(instance) else
               None if state in ("running", "paused", "stopped", "orphaned") else
               tr("Not while the session is {state}.", state=tr(STATE_TITLES.get(state, state))))
        set_enabled(self.resume_with_button, why is None, why)
        # (no GONE here: it was given "Select a row first." - always a text - so a session of this machine never had
        # its Restart: greyed with that reason, 0.2.92)
        set_enabled(self.restart_button, *self.restart_why(instance, kind, state))
        self.restart_titled(instance)
        self.update_transfer_buttons(instance)
        if instance is None:
            why = none
        elif kind == "unregistered":
            # (no name `net stop` could take: Stop ends its launcher process - its own stop, as in its terminal)
            why = None if instance.pid else run_why
        elif kind == "session":
            why = None if state in ("running", "paused", "orphaned") else tr("The session does not run.")
        elif kind == "mcp":
            why = None
        elif not self.stoppable:
            why = tr("This sandbox-ai cannot stop a run from outside (sandbox-ai net stop is missing; update it).")
        else:
            why = None
        set_enabled(self.stop_button, why is None, why, tooltip=tr("End the selected sandbox: a session (its state is "
                                                                  "kept), an MCP server, or a run (sandbox-ai net stop)"))
