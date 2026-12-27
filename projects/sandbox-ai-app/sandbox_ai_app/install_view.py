"""The menu Install (todos 2026-11-24: "ein eigenes install menu oben in der menueleiste ... alles oder nichts oder
nur teile zu bauen"; 2026-12-13: a complete installation, choosable, the size shown first): a checklist of what starts
need on this machine or a host - the agents' images, the MCP servers of the signed catalogs, the toolchains of the
signed catalog, what each preset needs - with what is installed, what each costs (its size where known, an estimate
marked "~" where not), All and None, and below the list what the ticked items download and take on disk beside the
free room where they go (a warning where it does not fit, never a refusal). Install… runs `sandbox-ai install ITEM...
--progress json` there in the background: a bar of the steps, what each says, Cancel (the step running is ended with
what it started; what is installed stays, a second Install… does the rest) and a summary. "In a terminal…" runs the
same in a terminal tab of the app: its questions are asked there - a pending MCP server's build (mcp add --build asks
itself), a license - and so it is the only way for those; the background run never asks anything, and a license is
accepted only by a question of the app's own (naming it) that the human answers yes to. A sandbox-ai that does not
know --progress (older hosts: its list has no "space") is run in a terminal as before. Signed things only: sandbox-ai
offers nothing else (install.py, install_plan.py)."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QPushButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout)

from . import applog, backend, l10n
from .files import printable, printable_text
from .host_choice import LOCAL, HostChooser, host_label
from .i18n import N_, tr
from .name_fields import alive
from .widgets import Task, background, confirm, explanation, outcome, plain_label, safe_tooltip, set_notice

KINDS = (("images", N_("Agent images")), ("mcp", N_("MCP servers")), ("toolchains", N_("Toolchains")),
         ("presets", N_("What presets need")))
# The menu's entries: (key, text, kind or None for every kind, whether everything --all takes is ticked at once).
MENU = (("all", N_("Install…"), None, False),
        ("images", N_("Agent images…"), "images", False), ("mcp", N_("MCP servers…"), "mcp", False),
        ("toolchains", N_("Toolchains…"), "toolchains", False),
        ("presets", N_("What presets need…"), "presets", False),
        ("everything", N_("Install everything…"), None, True))
MENU_TIPS = {"all": N_("A checklist of what starts need: tick all, nothing or a part, then Install… (sandbox-ai "
                       "install)"),
             "everything": N_("The checklist with everything ticked that is signed and not installed yet (sandbox-ai "
                              "install --all): what it downloads and takes on disk is shown below; look, untick, "
                              "then Install…")}
LIST_SECONDS = 300  # the catalogs are read over the network (on a host: over SSH too)
RUN_SECONDS = 8 * 3600  # an installation of everything builds images for an hour or more
OUTPUT_LINES = 400
ID_ROLE = Qt.ItemDataRole.UserRole


def size_text(size):
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1000 or unit == "GB":
            return f"{size} {unit}" if unit == "B" else f"{l10n.decimal(size, 1)} {unit}"
        size /= 1000
    return ""


def state_text(row):
    if row.get("pending") and not row.get("installed"):
        return tr("pending (built after a question)")
    return {True: tr("installed"), False: tr("not installed"), None: tr("not known")}.get(row.get("installed"), "")


def row_size_text(row):
    """The Size column: what an installed item takes, else what installing it costs on disk (~: an estimate)."""
    if row.get("installed") or not isinstance(row.get("disk"), int) or isinstance(row.get("disk"), bool):
        return size_text(row.get("size"))
    return ("~" if row.get("estimate") else "") + size_text(row.get("disk"))


def open_license(row):
    """The license of ROW that its human has not accepted yet ({"name", "url", ...}), or None."""
    terms = row.get("license")
    return terms if isinstance(terms, dict) and not terms.get("accepted") else None


def wanted_by_all(row):
    """Whether `sandbox-ai install --all` takes ROW: signed, not pending, no secret, the newest line of a toolchain,
    nothing under a license nobody accepted, never a preset as such."""
    return bool(row.get("all")) and row.get("kind") != "presets" and row.get("latest", True) is not False \
        and open_license(row) is None


def install_argv(sai, host, items):
    """argv of `sandbox-ai install ITEMS` on HOST in a terminal (ssh -tt for a host: its questions are asked there)."""
    return sai.command("install", *items) if host in (None, LOCAL) else sai.host_terminal(host, "install", *items)


def background_args(items, accept=()):
    """The words after `sandbox-ai` of an installation in the background: the items (each checked by sandbox-ai
    again), the licenses the human accepted by name, the events as JSON lines."""
    return ["install", *items, *(["--accept-license", ",".join(accept)] if accept else []), "--progress", "json"]


class InstallDialog(QDialog):
    """The checklist: HOST chosen at the top, the items by kind (KIND: that kind unfolded, the others folded; EVERY:
    what --all takes ticked at once), All / None, what the ticked items cost beside the free room, and Install…: in
    the background with progress and Cancel (a sandbox-ai that says "space" in its list), or - for a pending server,
    on request, or with an older sandbox-ai - handing the ticked ids to RUN(argv, title, ended), the window's
    in_terminal; the list is read again when it ends."""
    _fed = Signal(str)  # what the command says, from the worker thread: queued to the GUI thread

    def __init__(self, parent, sai, run, kind=None, every=False, host=LOCAL):
        super().__init__(parent)
        self.sai, self.run, self.kind, self.every = sai, run, kind, every
        self.rows, self.reading, self.generation = [], None, 0
        self.space, self.can_background, self.close_when_done = {}, False, False
        self.said, self.final, self.steps = "", None, 0
        self._fed.connect(self.fed)
        self.setWindowTitle(tr("Install"))
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.hosts = HostChooser(sai, tooltip=tr("Where to install: this machine, or a host of sandbox-ai hosts"))
        self.hosts.set_host(host)
        self.hosts.changed.connect(lambda _host: self.refresh())
        self.refresh_button = QPushButton(tr("Refresh"))
        self.refresh_button.setAccessibleName(tr("Read the list again"))
        self.refresh_button.clicked.connect(lambda _=False: self.refresh())
        top.addWidget(self.hosts, 1)
        top.addWidget(self.refresh_button)
        layout.addLayout(top)
        layout.addWidget(explanation(tr("Tick what to install. Each item runs its own command (build, mcp add, "
                                        "toolchain add) with its checks, in the background or in a terminal tab; "
                                        "only signed entries are offered. What is installed stays when you cancel: "
                                        "Install… again does the rest.")))
        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels([tr("Name"), tr("State"), tr("Size"), tr("Note")])
        self.tree.setAccessibleName(tr("What can be installed"))
        self.tree.itemChanged.connect(lambda _item, column: self.update_state() if column == 0 else None)
        layout.addWidget(self.tree, 1)
        self.status = plain_label(role="secondary", selectable=True)
        layout.addWidget(self.status)
        self.result = plain_label(role="secondary", selectable=True)  # how the last run in the background ended
        self.result.setAccessibleName(tr("How the installation ended"))
        layout.addWidget(self.result)
        self.plan_label = plain_label(role="secondary", selectable=True)
        self.plan_label.setAccessibleName(tr("What the ticked items cost, and the free room"))
        layout.addWidget(self.plan_label)
        # (too little room: the host's storage clean-up from here, then the plan is read again - audit r2, A8)
        self.room_button = QPushButton()
        self.room_button.clicked.connect(self.free_room)
        self.room_button.hide()
        room_row = QHBoxLayout()
        room_row.addWidget(self.room_button)
        room_row.addStretch()
        layout.addLayout(room_row)
        self.task = Task(self, output=True)  # the run in the background: the steps' bar, what they say, Cancel
        self.task.output.setMaximumBlockCount(OUTPUT_LINES)
        self.task.output.setMaximumHeight(180)
        layout.addWidget(self.task)
        row = QHBoxLayout()
        self.all_button = QPushButton(tr("All"))
        self.all_button.setToolTip(safe_tooltip(tr("Tick everything signed that is not installed yet (as sandbox-ai "
                                                   "install --all: not a pending MCP server, nor one that needs a "
                                                   "secret, nor one under a license, only the newest toolchains)")))
        self.all_button.clicked.connect(lambda _=False: self.tick(every=True))
        self.none_button = QPushButton(tr("None"))
        self.none_button.clicked.connect(lambda _=False: self.tick(every=False))
        self.install_button = QPushButton(tr("Install…"))
        self.install_button.clicked.connect(lambda _=False: self.install())
        self.terminal_button = QPushButton(tr("In a terminal…"))
        self.terminal_button.setToolTip(safe_tooltip(tr("The same in a terminal tab of the app: what asks a question "
                                                        "(a pending MCP server's build, a license) is asked there")))
        self.terminal_button.clicked.connect(lambda _=False: self.install(terminal=True))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        row.addWidget(self.all_button)
        row.addWidget(self.none_button)
        row.addStretch()
        row.addWidget(self.terminal_button)
        row.addWidget(self.install_button)
        row.addWidget(buttons)
        layout.addLayout(row)
        self.resize(900, 680)
        self.update_state()
        self.refresh()

    def host(self):
        return self.hosts.host() or LOCAL

    def refresh(self):
        """`sandbox-ai install --list --json` on the host chosen, in the background."""
        self.generation += 1
        token, host = self.generation, self.host()
        set_notice(self.status, tr("Reading what {host} has and what the catalogs offer…", host=host_label(host)))
        self.reading = background(lambda: self.sai.host_run(host, "install", "--list", "--json",
                                                            timeout=LIST_SECONDS),
                                  source=self.refresh_button, owner=self, timeout=LIST_SECONDS + 30,
                                  what=f"sandbox-ai install --list on {host}",
                                  done=lambda result, error: self.listed(token, host, result, error))

    def listed(self, token, host, result, error):
        if token != self.generation:
            return
        self.reading = None
        status, out, err = result if error is None else (1, "", str(error))
        try:
            found = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            found = None
        if not isinstance(found, dict):
            said = printable_text((err or out or "").strip())[-600:]
            if "invalid choice" in said or "install" in said and "unknown" in said.lower():
                said = tr("sandbox-ai on {host} has no install command yet: update it (Hosts page)",
                          host=host_label(host))
            self.show_rows([])
            self.space, self.can_background = {}, False
            set_notice(self.status, tr("Not read: {error}", error=said), "error")
            return
        # ("space" is said by the sandbox-ai that also knows --progress json and --accept-license: the others are run
        # in a terminal as before)
        self.space = found.get("space") if isinstance(found.get("space"), dict) else {}
        self.can_background = isinstance(found.get("space"), dict)
        self.show_rows([r for r in found.get("items") or [] if isinstance(r, dict) and isinstance(r.get("id"), str)])
        problems = [printable_text(str(p)) for p in found.get("problems") or []]
        if self.every:
            self.tick(every=True)
            self.every = False  # (once: a refresh keeps what was ticked since)
        set_notice(self.status, "\n".join(problems), "warn" if problems else None)
        self.update_state()

    def show_rows(self, rows):
        ticked = set(self.chosen())
        self.rows = rows
        self.tree.blockSignals(True)
        self.tree.clear()
        for kind, title in KINDS:
            mine = [r for r in rows if r.get("kind") == kind]
            if not mine:
                continue
            known = all(r.get("installed") is not None for r in mine)
            missing = sum(r["disk"] for r in mine if not r.get("installed") and isinstance(r.get("disk"), int)
                          and not isinstance(r["disk"], bool)) if kind != "presets" else 0
            group = QTreeWidgetItem([tr(title), tr("{count} installed of {total}", count=sum(
                1 for r in mine if r.get("installed")), total=len(mine)) if known else tr("{total}, state not known",
                                                                                        total=len(mine)),
                                     ("~" + size_text(missing)) if missing else "", ""])
            group.setFlags(group.flags() | Qt.ItemFlag.ItemIsAutoTristate | Qt.ItemFlag.ItemIsUserCheckable)
            group.setCheckState(0, Qt.CheckState.Unchecked)
            self.tree.addTopLevelItem(group)
            for row in mine:
                note = row.get("note") or ""
                if kind == "presets":
                    note = tr("needs {list}", list=", ".join(row.get("needs") or []))
                terms = open_license(row)
                if terms:
                    note = tr("license: {name} ({url}); you accept it when you install it", name=printable(terms.get(
                        "name") or ""), url=printable(terms.get("url") or "")) + (f"; {note}" if note else "")
                if row.get("latest") is False and kind == "toolchains":
                    note = tr("an older line (All takes the newest)") + (f"; {note}" if note else "")
                item = QTreeWidgetItem([printable(row["id"]), state_text(row), row_size_text(row), printable(note)])
                item.setData(0, ID_ROLE, row["id"])
                item.setToolTip(0, safe_tooltip(printable(str(row.get("title") or row["id"]))))
                item.setToolTip(3, safe_tooltip(printable(note)))
                if row.get("installed"):
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable & ~Qt.ItemFlag.ItemIsEnabled)
                else:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(0, Qt.CheckState.Checked if row["id"] in ticked else Qt.CheckState.Unchecked)
                group.addChild(item)
            group.setExpanded(self.kind in (None, kind) and (self.kind is not None or kind != "presets"))
        self.tree.blockSignals(False)
        for column in range(3):
            self.tree.resizeColumnToContents(column)
        self.update_state()

    def items(self):
        """The rows' tree items: [(item, row)]."""
        rows = {r["id"]: r for r in self.rows}
        found = []
        for index in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(index)
            for child in range(group.childCount()):
                item = group.child(child)
                if item.data(0, ID_ROLE) in rows:
                    found.append((item, rows[item.data(0, ID_ROLE)]))
        return found

    def chosen(self):
        """The ids ticked, in the list's order."""
        return [row["id"] for item, row in self.items() if not row.get("installed")
                and item.checkState(0) == Qt.CheckState.Checked]

    def tick(self, every):
        """EVERY: what --all takes ticked (everything signed not installed yet, of the kind shown if one was chosen);
        else nothing."""
        self.tree.blockSignals(True)
        for item, row in self.items():
            if not row.get("installed"):
                wanted = every and wanted_by_all(row) and self.kind in (None, row["kind"])
                item.setCheckState(0, Qt.CheckState.Checked if wanted else Qt.CheckState.Unchecked)
        self.tree.blockSignals(False)
        for index in range(self.tree.topLevelItemCount()):  # (the groups' tristate follows their children)
            group = self.tree.topLevelItem(index)
            if group.childCount():
                group.child(0).emitDataChanged()
        self.update_state()

    def needed(self, chosen):
        """The rows the ticked ids stand for: a preset is what it needs (its items not installed yet), each once."""
        rows = {r["id"]: r for r in self.rows}
        ids = []
        for name in chosen:
            ids += rows[name].get("needs") or [] if rows[name].get("kind") == "presets" else [name]
        return [rows[i] for i in dict.fromkeys(ids) if i in rows and not rows[i].get("installed")]

    def plan_text(self, chosen):
        """(text, warn): what the ticked items download and take on disk and the room where they go, from the list's
        sizes and the free space it carries (install_plan.fit: places on one disk are counted together)."""
        rows = self.needed(chosen)
        if not rows:
            return "", False
        download = sum(r["download"] for r in rows if isinstance(r.get("download"), int))
        disk = sum(r["disk"] for r in rows if isinstance(r.get("disk"), int))
        unknown = [r for r in rows if not isinstance(r.get("disk"), int)]
        text = (tr("{count} to install: about {download} to download, about {disk} on disk", count=len(rows),
                   download=size_text(download) or "0 B", disk=size_text(disk) or "0 B")
                if any(r.get("estimate") for r in rows) else
                tr("{count} to install: {download} to download, {disk} on disk", count=len(rows),
                   download=size_text(download) or "0 B", disk=size_text(disk) or "0 B"))
        if unknown:
            text += tr(" (and {count} of unknown size)", count=len(unknown))
        warn = False
        try:
            fitted = self.sai.module("install_plan").fit(self.space, rows) if self.space else {}
        except Exception as _exc:  # noqa: BLE001 - the advice is left out: the list is what counts
            applog.swallowed("install_view", "plan_text: install_plan.py cannot be loaded", _exc)
            fitted = {}
        names = {"podman": tr("Podman's image store"), "toolchains": tr("the toolchain store")}
        for place, entry in fitted.items():
            if not entry.get("need"):
                continue
            if entry.get("fits") is False:
                warn = True
                text += "\n" + tr("Not enough room in {place} ({path}): {free} free, about {need} needed. It goes on "
                                  "all the same; a step that runs out of room fails and is listed.",
                                  place=names.get(place, place), path=printable(entry.get("path") or ""),
                                  free=size_text(entry.get("free")) or "0 B",
                                  need=size_text(entry.get("need_together")) or "0 B")
            elif entry.get("free") is None:
                text += "\n" + tr("The free room in {place} is not known.", place=names.get(place, place))
            else:
                text += "\n" + tr("Free in {place}: {free}", place=names.get(place, place),
                                  free=size_text(entry["free"]))
        return text, warn

    def update_state(self):
        chosen = self.chosen()
        running = self.task.running
        self.install_button.setText(tr("Install {count}…", count=len(chosen)) if chosen else tr("Install…"))
        self.install_button.setEnabled(bool(chosen) and not running)
        self.terminal_button.setEnabled(bool(chosen) and not running)
        self.install_button.setToolTip(safe_tooltip(tr("Tick something first") if not chosen else tr(
            "{count} chosen; installed in the background, with progress and Cancel", count=len(chosen))
            if self.can_background else tr("{count} chosen; installed in a terminal tab", count=len(chosen))))
        text, warn = self.plan_text(chosen)
        set_notice(self.plan_label, text, "warn" if warn else None)
        self.room_button.setText(tr("Optimize on {host}…", host=host_label(self.host())))
        self.room_button.setVisible(bool(warn) and not running)

    def free_room(self):
        """Optimize on HOST…: the storage clean-up of the host chosen; closed, what it has and the room are read
        again (the ticks are kept by show_rows)."""
        from . import storage_view
        shown = storage_view.open_dialog(self, self.sai, self.host())
        finished = getattr(shown, "finished", None)
        if finished is not None:
            finished.connect(lambda *_: alive(self) and self.refresh())

    # -- the run --

    def licenses(self, chosen):
        """The rows among the needed ones that sit under a license nobody accepted yet."""
        return [r for r in self.needed(chosen) if open_license(r)]

    def install(self, terminal=False):
        chosen = self.chosen()
        if not chosen or self.task.running:
            return
        host = self.host()
        rows = {r["id"]: r for r in self.rows}
        pending = [i for i in chosen if rows[i].get("pending")]
        in_terminal = terminal or not self.can_background or bool(pending)
        cost, _warn = self.plan_text(chosen)
        listing = "\n".join(f"• {printable(i)}" for i in chosen[:40]) + ("\n…" if len(chosen) > 40 else "")
        text = (tr("Install these on {host}, one after the other, in a terminal tab?\n\n{list}", host=host_label(host),
                   list=listing) if in_terminal else
                tr("Install these on {host}, one after the other, in the background? The progress is shown here; "
                   "Cancel ends it, and what is installed stays.\n\n{list}", host=host_label(host), list=listing))
        if cost:
            text += "\n\n" + cost
        if pending:
            text += "\n\n" + tr("Pending MCP servers ({list}) have no signed image yet: each is built there from its "
                                "reviewed source, unsigned, only after its own question in the terminal.",
                                list=", ".join(printable(p) for p in pending))
        if not confirm(self, tr("Install"), text, tr("Install")):
            return
        accept = []
        if not in_terminal:
            sitting = self.licenses(chosen)
            if sitting and not confirm(self, tr("License"), tr(
                    "These are under a license you have not accepted yet. Installing them says that you accept it - "
                    "read it first (the address is given):\n\n{list}", list="\n".join(
                        f"• {printable(r['id'])}: {printable(r['license'].get('name') or '')} "
                        f"({printable(r['license'].get('url') or '')})" for r in sitting)), tr("I accept")):
                left = [i for i in chosen if i not in {r["id"] for r in sitting}]
                if not left:
                    return
                chosen = [i for i in chosen if i in left]
            else:
                accept = [r["id"] for r in sitting]
        if in_terminal:
            argv = install_argv(self.sai, host, chosen)
            self.run(argv, tr("Install on {host}", host=host_label(host)), lambda _status: self.refresh_if_open())
            return
        self.run_background(host, chosen, accept)

    def run_background(self, host, chosen, accept):
        """`sandbox-ai install ITEM... --progress json` on HOST in a thread, its commands watched (what it says comes
        into the dialog as it comes; Cancel ends it with what it started)."""
        args = background_args(chosen, accept)
        applog.log("INFO", "install", f"install on {printable(host)}: {len(chosen)} items in the background"
                   + (f", licenses accepted: {', '.join(printable(a) for a in accept)}" if accept else ""))
        self.said, self.final, self.steps = "", None, 0
        set_notice(self.result, "")

        def work(cancelled):
            with self.sai.watching(output=self.feed, cancelled=cancelled):
                return self.sai.host_run(host, *args, timeout=RUN_SECONDS)
        sources = [self.tree, self.hosts, self.refresh_button, self.all_button, self.none_button, self.install_button,
                   self.terminal_button]
        self.task.thread(work, lambda result, error: self.ran(host, result, error),
                         tr("Installing on {host}…", host=host_label(host)), source=sources, cancellable=True)
        self.task.bar.setMaximumWidth(260)
        self.task.bar.setTextVisible(False)

    def feed(self, text):
        """What the command says (any thread): queued to the GUI thread."""
        try:
            self._fed.emit(str(text))
        except RuntimeError:  # the dialog is gone
            pass

    @Slot(str)
    def fed(self, text):
        self.said += text
        *lines, self.said = self.said.split("\n")
        shown = []
        for line in lines:
            event = self.sai.progress_event(line)
            if event is None:
                shown.append(line)
            else:
                self.apply_event(event)
        if shown:
            self.task.feed("\n".join(shown) + "\n")

    def apply_event(self, event):
        """One line of `--progress json` (install.say_event): a step begins (the bar moves, the label says which and what
        it costs), a step says something (its output), a step ends, the end."""
        name = event.get("id") if isinstance(event.get("id"), str) else ""
        if event.get("event") == "done":
            self.final = event
            return
        if event.get("event") == "phase" and isinstance(event.get("step"), int) and isinstance(event.get("steps"), int):
            self.steps = event["steps"]
            self.task.bar.setRange(0, self.steps)
            self.task.bar.setValue(event["step"] - 1)
            self.task.label.setText(tr("Step {step} of {steps}: {name}", step=event["step"], steps=event["steps"],
                                       name=printable(name)))
            self.task.output.show()
        elif event.get("state") in ("done", "failed") and isinstance(event.get("step"), int):
            self.task.bar.setValue(event["step"])
            self.task.feed(("✓ " if event["state"] == "done" else "✗ ") + printable(name) + (
                "" if event["state"] == "done" else f": {printable(str(event.get('text') or ''))}") + "\n")
        elif event.get("event") == "progress" and isinstance(event.get("text"), str) and event["text"].strip():
            self.task.feed(printable(event["text"]) + "\n")

    def summary(self, status, cancelled):
        """(text, level) of the end: from the closing event when the command said one, else from its status."""
        final = self.final if isinstance(self.final, dict) else {}
        done, failed = final.get("done") or [], final.get("failed") or []
        not_run = final.get("not_run") or []
        if cancelled:
            return (tr("Cancelled: {done} installed, {left} not started. What is installed stays; Install… again does "
                       "the rest.", done=len(done), left=len(not_run)), "warn")
        if status == 0:
            return tr("Done: {done} installed, {skipped} skipped.", done=len(done),
                      skipped=len(final.get("skipped") or [])), "ok"
        if failed:
            why = "; ".join(f"{printable(str(f.get('id')))}: {printable(str(f.get('why')))}" for f in failed[:6]
                            if isinstance(f, dict))
            return (tr("{done} installed, {failed} failed: {why}. Install… again does what is left.", done=len(done),
                       failed=len(failed), why=why), "error")
        return tr("It failed (exit {status}): see what sandbox-ai said above.", status=status), "error"

    def ran(self, host, result, error):
        status, out, err = outcome(result, error)
        cancelled = status == backend.CANCELLED
        applog.log("INFO" if status == 0 else "WARNING", "install", f"install on {printable(host)}: "
                   + ("cancelled" if cancelled else f"exit status {status}")
                   + (f"\n{applog.tail(err or out)}" if status != 0 and not cancelled else ""))
        if not alive(self):
            return
        leftover = [line for line in (out + err).splitlines() if line.strip()
                    and self.sai.progress_event(line) is None and not line.startswith("sandbox-ai install:")]
        if status not in (0, backend.CANCELLED) and not (self.final or {}).get("failed") and leftover:
            self.task.feed("\n".join(leftover[-12:]) + "\n")  # (what a refused command said)
        text, level = self.summary(status, cancelled)
        self.task.bar.setRange(0, max(1, self.steps))
        self.task.bar.setValue(self.steps if status == 0 else self.task.bar.value())
        set_notice(self.result, text, level)
        if status not in (0, backend.CANCELLED):
            # (what the command said can be fixed from here - a too-old sandbox-ai, the host's SSH login, a locked
            # store, a full disk: its button beside the line, then Install again - audit r3 A6)
            from . import widgets
            widgets.notice_about(self.result, "\n".join(leftover) or (out + err), then=lambda: self.install(),
                                 host=host)
        self.refresh()
        if self.close_when_done:
            self.close_when_done = False
            super().reject()

    def reject(self):
        """Close: while it runs, asked - it is ended (never left running unseen in the background) - or the dialog stays."""
        if self.task.running:
            if not confirm(self, tr("An installation is still running"),
                           tr("The installation is still running. Cancel it and close? The step that runs is ended "
                              "with what it started; what is installed stays, and Install… does the rest later."),
                           tr("Cancel it and close"), reject=tr("Keep it running")):
                return
            self.close_when_done = True
            self.task.cancel()
            return
        super().reject()

    def refresh_if_open(self):
        try:
            if self.isVisible():
                self.refresh()
        except RuntimeError:  # (closed and deleted meanwhile)
            pass


def open_dialog(window, kind=None, every=False):
    """The Install menu's entries: the checklist for KIND (None: every kind), EVERY: what --all takes ticked."""
    from . import widgets
    dialog = InstallDialog(window, window.sai, lambda argv, title, ended: window.in_terminal(argv, title,
                                                                                            ended=ended),
                           kind=kind, every=every)
    window.install_dialog = dialog
    widgets.show_modeless(dialog)
    return dialog
