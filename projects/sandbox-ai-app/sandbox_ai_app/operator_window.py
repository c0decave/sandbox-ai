"""Operator mode: one window for ONE sandbox (user 2026-11-24). A top-level window of its own per sandbox - several
at once, one per monitor -, the main window going on beside it. Opened from Sessions (the button, a start's right
click "Operator mode"), a terminal tab's menu, the Board's agent part, the tray, and `sandbox-ai-app --operator
NAME[@HOST]`. Closing it never stops the sandbox.

- Its title: the sandbox's name, its host, agent and security mode now. The header strip under it, always shown:
  the security mode (live or with a restart: security_mode.py), the kill switch of this sandbox and the emergency
  stop (every sandbox: the app's own Ctrl+Shift+X), the questions waiting.
- Its left bar: folding sections - Agents, Files, Network, Approvals, Browser, Security, Resources, Monitoring, Session
  & evidence. Each opens the matching pane or acts at once, and nothing in it is of another sandbox. The whole bar
  folds away (Menu in the header, bar_keys(), Layout › Left bar) and the panes take its room; kept per sandbox.
- Its work area: panes (QDockWidget) that can be dragged, split, tabbed and floated: an agent's terminal (each agent
  of the sandbox in a pane of its own - the lead, its companions, helpers, team members - with a task field), a shell
  in the sandbox, its browser, the file manager on its folders, what it may reach, its open questions, its
  connection log, its monitor charts. The layout is kept per sandbox in the app's state; four ready layouts.
- Its keys (the place to be is used by keyboard too): at first the lead's terminal takes them; Ctrl+Tab and
  Ctrl+Shift+Tab go from pane to pane; question_keys() (Alt+Q) to its questions - and back once none waits; F1 its
  Help. A new question opens its pane below the others, never as a tab over one, never taking the keyboard.
- A dialog that a Sessions page's button opens for it is placed over this window (widgets.placed_over).

Nothing here is a second copy of a page's logic: the run actions are the Sessions page's own buttons, acted on for
this sandbox's row (MainWindow.select_quietly, as a terminal tab's "While it runs" does); the questions are answered
through the Approvals page; what it may reach is the Approvals page's AllowedSection; the file manager is a FilesPage
shown on this sandbox's folders only (FilesPage.set_scope); the agents come from operator_agents (the one adapter
over the live-agents API of sandbox-ai)."""
from __future__ import annotations

import contextlib
import copy
import dataclasses
import re
import time

from PySide6.QtCore import QByteArray, QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QDockWidget, QFormLayout,
                               QHBoxLayout, QLineEdit, QMainWindow, QMenu, QPlainTextEdit, QPushButton, QRadioButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from . import l10n
from . import said_fix
from . import applog, backend, browser_forward, operator_agents as OA, stop_keep, theme, tor_view, widgets
from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import background, flow, plain_label, set_enabled

LOCAL = "local"
STATE_KEY = "operator"  # the app's state: {sandbox key: {"panes": [...], "state": base64, "geometry": base64}}
STATE_LIMIT = 65536  # characters of a kept dock state, at most
WAITING_KEPT = 32  # panes of agents not known yet (added live) a kept layout may name and wait for, at most
STATE_KEPT = 50  # sandboxes whose layout is kept, the ones saved last (~2 KB each; a start's key is new at each start)
AGENTS_EVERY = 15000  # ms: the agents read again while the window is shown
MONITOR_EVERY = 10000  # ms: its monitor charts read again while their pane is shown
MONITOR_WAIT = 60  # s: a monitor read given up (its command's own limit is shorter: never two on a host that hangs)
ALARMS_KEPT = 500  # lines of safeguards and canary alarms the Security section keeps (the oldest go)
ANSWER_LINES = 2000  # lines an agent pane's answers keep (the oldest go)
ANSWER_LIMIT = 20000  # characters of one answer shown (its end: where an agent's answer ends)
ANSWER_WAIT = 900  # seconds a one-shot task may run
# The ready layouts: (key, title).
LAYOUTS = (("agent-shell", N_("Agent + Shell")), ("agent-browser", N_("Agent + Browser")),
           ("analysis", N_("Analysis: Agent + Files + Network")), ("team", N_("Team: all agents")))
PANE_TITLES = {"shell": N_("Shell"), "browser": N_("Browser"), "files": N_("Files"), "network": N_("Network"),
               "blocked": N_("Refused"), "approvals": N_("Approvals"), "connections": N_("Connection log"),
               "monitor": N_("Monitor")}
# The panes of the Layout menu besides the agents', in its order.
PANE_ORDER = ("shell", "files", "network", "blocked", "approvals", "browser", "connections", "monitor")
KIND_TITLES = {"lead": N_("lead"), "companion": N_("companion"), "helper": N_("helper"), "member": N_("member")}
# The states of a sandbox its Resume starts again (the Sessions page's Resume).
RESUMABLE = ("paused", "stopped")


def question_keys(platform=None):
    """The key that gives the list of its questions the keyboard (from its terminal too): Alt+Q - on macOS Control+Q
    (Option+Q types a character there), as the Terminals page's Alt+1 ... (terminal.tab_key)."""
    import sys
    platform = sys.platform if platform is None else platform
    return f"{'Meta' if platform == 'darwin' else 'Alt'}+Q"


def bar_keys(platform=None):
    """The key that folds the left bar away and brings it back: Alt+B - on macOS Control+B (Option+B types a character
    there). Not Ctrl+B: a terminal pane's tmux takes that."""
    import sys
    platform = sys.platform if platform is None else platform
    return f"{'Meta' if platform == 'darwin' else 'Alt'}+B"


# {sandbox key: OperatorWindow}: one window per sandbox, held here while it is open (a top-level window without a
# parent lives as long as Python holds it: closing it takes it out - closeEvent)
_windows = {}


def windows():
    """The operator windows open now."""
    for key, window in list(_windows.items()):
        if not alive(window):
            _windows.pop(key, None)
    return list(_windows.values())


def save_all():
    """Every open operator window's layout put into the app's state (before the state is written for good: a logout,
    SIGTERM, the quit)."""
    for window in windows():
        with contextlib.suppress(RuntimeError):
            window.save_layout()


def may_quit_all():
    """Whether the app may quit as far as the operator windows are concerned: a pane that holds its window (its file
    manager's editor with changes not saved, a copy running) asks, as closing that window does. False: it stays."""
    for window in windows():
        for dock in list(window.panes.values()):
            may = getattr(dock.widget(), "may_close", None)
            if callable(may) and not may():
                window.show_now()
                return False
    return True


def shutdown_all():
    """The app quits (everything was asked): every operator window's layout kept, its terminals and views closed, the
    window closed - none asks again, none reads on after the main window has gone. Before the state is written."""
    for window in windows():
        with contextlib.suppress(RuntimeError):
            window.quitting = True
            window.close()
    _windows.clear()


def forward(title, text, level="warning"):
    """A notification of the app (MainWindow.notify) said in the operator window of each sandbox it names (its name
    in the title or text, as a whole name - "web" is not named by "webapp" or "my-web-2"): that window may be on
    another monitor than the main window's corner."""
    said = f"{title}\n{text}"
    for window in windows():
        # (reviewers 1 and 3: a whole name only; every name of its run - its name, session and run id)
        if any(names_in(name, said) for name in run_names(window.instance)):
            window.notice(level, title, text)


def names_in(name, text):
    """Whether TEXT names NAME as a word of its own: "web" is not in "web2", "website" or "my-web" (a name's
    characters around it), but in "web." and "(web)"."""
    return re.search(r"(?<![\w.-])" + re.escape(name) + r"(?![\w-]|\.\w)", text) is not None


def alive(widget):
    try:
        from shiboken6 import isValid
        return widget is not None and isValid(widget)
    except ImportError:  # pragma: no cover - Shiboken comes with PySide6
        return widget is not None


def run_names(instance):
    """The names a question, a safeguard record or a monitor row may give INSTANCE's run by."""
    record = OA.record_of(instance)
    return {n for n in (instance.run, record.get("run"), instance.name, instance.session) if isinstance(n, str) and n}


def mode_of(instance):
    from . import security_mode
    record = OA.record_of(instance)
    return security_mode.mode_text(record) if backend.mode_of_record(record)[0] else ""


def heading_cause(instance):
    """What the heading adds for a start that ended: why, in a few words (list --json "ended_by"), or None."""
    from . import why_view
    if instance is None or instance.state not in ("stopped", "ended"):
        return None
    words = why_view.cause_words(OA.record_of(instance))
    return tr("ended: {why}", why=words) if words else None


def title_text(instance):
    """The window's title: the sandbox's name, its host, agent and security mode now."""
    host = tr("this machine") if getattr(instance, "host", LOCAL) == LOCAL else printable(instance.host)
    parts = [printable(instance.name), host, printable(instance.agent or "?")]
    mode = mode_of(instance)
    if mode:
        parts.append(tr("mode {mode}", mode=mode))
    if instance.state not in ("running",):
        from . import canary_pause
        parts.append(canary_pause.title(instance, state_text(instance.state)))
    return tr("Operator: {what}", what=" · ".join(parts))


def state_text(state):
    """The sandbox's state in words (the Sessions page's)."""
    from .ui import STATE_TITLES
    titles = {**STATE_TITLES, "ended": N_("ended")}
    return tr(titles[state]) if state in titles else printable(state or "?")


def open_for(main, instance):
    """The operator window of INSTANCE's sandbox (a start of the Sessions page): the one open already, raised, or a
    new one. Returns it."""
    window = _windows.get(instance.key)
    if window is not None and alive(window):
        window.show_now()
        return window
    window = OperatorWindow(main, instance)
    _windows[instance.key] = window
    applog.log("INFO", "operator", f"operator window of {printable(instance.name)} on "
                                   f"{'this machine' if instance.host == LOCAL else printable(instance.host)} opened")
    window.show_now()
    return window


def why_not(instance):
    """Why INSTANCE has no operator window (None: it can have one): only an agent's start or session."""
    if instance is None:
        return tr("Select a start first.")
    if instance.kind not in ("session", "run"):
        return tr("Only an agent's sandbox has an operator window.")
    if str(getattr(instance, "key", "")).startswith("ended:"):
        return tr("It ended: History… shows what happened to it.")
    return None


# -- a terminal in a pane --

class TerminalPane(QWidget):
    """ARGV in a terminal of the app (terminal.TerminalView) once Chromium's sandbox can start now (chromium.check in a
    thread, as before every terminal tab); else why, and the same command in a terminal window of the desktop. Its
    command ended (an agent detached, the sandbox paused or stopped): said, with Attach again."""

    @staticmethod
    def make_view(argv, parent):  # (the tests' stand-in replaces it)
        from . import terminal
        return terminal.TerminalView(argv, parent=parent)

    def __init__(self, owner, argv, title):
        super().__init__()
        self.owner, self.argv, self.title, self.view = owner, list(argv), title, None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.note = plain_label(role="secondary", selectable=True)
        self.window_button = QPushButton(tr("Open in a terminal window"))
        self.window_button.setToolTip(tr("Run the same command in a terminal window of the desktop"))
        self.window_button.clicked.connect(lambda _=False: self.owner.main.terminal_window(self.argv, self.title))
        self.window_button.hide()
        self.again_button = QPushButton(tr("Attach again"))
        self.again_button.setToolTip(widgets.safe_tooltip(tr("Run the same command in this pane again: {title}",
                                                             title=title)))
        self.again_button.clicked.connect(lambda _=False: self.again())
        self.again_button.hide()
        layout.addWidget(self.note)
        layout.addWidget(flow(self.again_button, self.window_button), 0)
        self.start()

    def start(self):
        from . import chromium, terminal
        ok, why = terminal.available()
        if not ok:
            self.refuse(tr("No terminal in the app: {why}", why=why))
            return
        self.note.setText(tr("Opening its terminal…"))
        background(chromium.check, owner=self, timeout=30, done=self.checked)

    def refuse(self, text):
        self.note.setText(text)
        self.note.show()
        self.window_button.show()

    def checked(self, result, error):
        from . import chromium
        if not alive(self):
            return
        if error is not None or not getattr(result, "ok", False):
            problem = chromium.unavailable_text(result) if error is None else str(error)
            self.refuse(tr("No terminal in the app now: {why}", why=printable_text(problem)[:600]))
            return
        try:
            self.view = self.make_view(self.argv, self)
        except Exception as exc:  # noqa: BLE001 - said in the pane, the window stays
            applog.swallowed("operator", "the pane's terminal could not be made", exc)
            self.refuse(tr("No terminal in the app: {why}", why=printable_text(str(exc))[:300]))
            return
        self.note.hide()
        self.again_button.hide()
        self.layout().addWidget(self.view, 1)
        exited = getattr(self.view, "exited", None)
        if exited is not None:
            exited.connect(lambda status, view=self.view: self.ended(view, status))
        self.owner.terminal_made(self)

    def ended(self, view, status):
        """The command in VIEW has ended (EXIT status): said above it - the terminal stays, to be read - with Attach
        again."""
        if not alive(self) or view is not self.view:
            return
        self.note.setText(tr("Its command has ended (exit status {status}): Attach again opens it anew - after a pause "
                             "or a stop, once it runs again.", status=status))
        self.note.show()
        self.again_button.show()

    def again(self):
        """The same command once more in this pane (the ended terminal closed)."""
        view, self.view = self.view, None
        if view is not None:
            with contextlib.suppress(RuntimeError):
                if hasattr(view, "close_terminal"):
                    view.close_terminal()
                view.hide()
                view.deleteLater()
        self.again_button.hide()
        self.start()

    def focus_terminal(self):
        """The keyboard in its terminal; False when it has none (yet)."""
        if self.view is None:
            return False
        (getattr(self.view, "focus_terminal", None) or self.view.setFocus)()
        return True

    def paste_line(self, text):
        """TEXT typed into the terminal, then Enter; False when it has none (yet)."""
        if self.view is None or not hasattr(self.view, "paste_line"):
            return False
        self.view.paste_line(text)
        return True

    def close_terminal(self):
        view, self.view = self.view, None
        if view is not None and hasattr(view, "close_terminal"):
            with contextlib.suppress(RuntimeError):
                view.close_terminal()


# -- the panes --

class AgentPane(QWidget):
    """One agent of the sandbox: its terminal (the lead's session, an API's attach, a helper's or member's own
    sandbox), its answers (a one-shot task's, a board's acknowledgement) and a task field. ENTRY: an
    operator_agents.Agent."""

    def __init__(self, owner, entry):
        super().__init__()
        self.owner, self.entry, self.terminal = owner, entry, None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.header = plain_label(role="secondary", selectable=True)
        layout.addWidget(self.header)
        argv, why = owner.attach_argv(entry)
        if argv:
            self.terminal = TerminalPane(owner, argv, self.title())
            layout.addWidget(self.terminal, 1)
        self.no_terminal = plain_label(why or "", role="secondary", selectable=True)
        layout.addWidget(self.no_terminal)
        self.no_terminal.setVisible(not argv and bool(why))
        self.answers = QPlainTextEdit()
        self.answers.setReadOnly(True)
        self.answers.setMaximumBlockCount(ANSWER_LINES)
        self.answers.setAccessibleName(tr("Answers of {agent}", agent=entry.agent))
        self.answers.setPlaceholderText(tr("A task's answer comes here."))
        layout.addWidget(self.answers, 0 if argv else 1)
        self.answers.setVisible(entry.task in ("oneshot", "board"))  # (in its place first: no window of its own)
        self.task = QLineEdit()
        self.task.setAccessibleName(tr("Task for {agent}", agent=entry.agent))
        self.task.setPlaceholderText(tr("A task for {agent}; Enter sends it", agent=entry.agent))
        self.task.returnPressed.connect(self.send)
        self.send_button = QPushButton(tr("Send"))
        self.send_button.clicked.connect(lambda _=False: self.send())
        row = QHBoxLayout()
        row.addWidget(self.task, 1)
        row.addWidget(self.send_button)
        layout.addLayout(row)
        self.show_entry(entry)

    def title(self):
        kind = self.entry.kind
        return tr("{agent} ({kind})", agent=self.entry.agent, kind=tr(KIND_TITLES.get(kind, kind)))

    def show_entry(self, entry):
        self.entry = entry
        text = tr("{agent}, {kind} in {name}: {state}", agent=entry.agent,
                  kind=tr(KIND_TITLES.get(entry.kind, entry.kind)), name=printable(entry.name),
                  state=printable(entry.state or "?"))
        if entry.team:
            text += " · " + tr("team {team}", team=entry.team)
        # (who it is and that it runs is in the pane's title and its place: a line only for what is not the usual -
        # another state than running, a team -, the whole of it on hover)
        usual = str(entry.state or "") == "running"
        notable = " · ".join(part for part in ((printable(entry.state or "?") if not usual else ""),
                                               tr("team {team}", team=entry.team) if entry.team else "") if part)
        self.header.setText(notable)
        self.header.setVisible(bool(notable))
        self.setToolTip(widgets.safe_tooltip(text))
        why = self.task_why()
        for widget in (self.task, self.send_button):
            set_enabled(widget, why is None, why)

    def task_why(self):
        entry = self.entry
        if entry.state not in ("running", "starting"):
            return tr("It does not run.")
        if entry.task == "terminal":
            return None if self.terminal is not None else tr("It has no terminal here to type the task into.")
        return None if entry.task in ("oneshot", "board") else (entry.why or tr("This agent takes no task from here."))

    def send(self, text=None):
        """The task in the field (or TEXT): typed into the agent's terminal, run as its one-shot task in the sandbox,
        or posted on its team's board; True when it went."""
        text = self.task.text() if text is None else text
        if not text.strip() or self.task_why() is not None:
            return False
        if text is None or text == self.task.text():
            self.task.clear()
        if self.entry.task == "terminal":
            if not self.terminal.paste_line(text):
                # (never "try again in a moment": typed in once its terminal is open, a minute at most)
                from . import live_fixes
                self.say(tr("Its terminal is not open yet: the task is typed in once it is."))
                live_fixes.wait_then(self, lambda: self.terminal is not None and self.terminal.paste_line(text),
                                     lambda: self.say(""), seconds=60)
                return True
            applog.log("INFO", "operator", f"a task typed into the terminal of {printable(self.entry.name)}")
            return True
        return self.owner.run_task(self, text)

    def say(self, text):
        text = str(text)
        if len(text) > ANSWER_LIMIT:
            text = tr("(the first {count} characters left out)", count=len(text) - ANSWER_LIMIT) + "\n" + \
                text[-ANSWER_LIMIT:]
        self.answers.show()
        self.answers.appendPlainText(text)

    def focus_target(self):
        """What takes the keyboard when the pane is gone to: its terminal, else its task field."""
        view = self.terminal.view if self.terminal is not None else None
        return view if view is not None else self.task

    def close_pane(self):
        if self.terminal is not None:
            self.terminal.close_terminal()


class OneRun(QObject):
    """The header AllowedSection and BlockedSection ask which run they show (approvals_sections.ContextHeader's part
    they use): always this sandbox's - this machine's run, or a start of another host by its name there. RUNS(): the
    running records of this machine as the Approvals page read them last ({run: run.json}; its helpers, MCP servers
    and team members are found among them, as there)."""
    changed = Signal()

    def __init__(self, instance, runs=None):
        super().__init__()
        self.instance, self.remote, self.runs_of = instance, {}, runs or (lambda: {})
        self.follow(instance)

    @property
    def runs(self):
        found = self.runs_of()
        return dict(found) if isinstance(found, dict) else {}

    def records(self):
        """[(run, its record)] of this sandbox: this machine's run as the Approvals page read it, another host's start
        by its name there; [] while it does not run (or was not read yet)."""
        run = self.run()
        if run is None:
            return []
        if run in self.remote:
            return [(run, self.remote[run])]
        record = self.runs.get(run)
        return [(run, record)] if isinstance(record, dict) else []

    def follow(self, instance):
        self.instance = instance
        host = getattr(instance, "host", LOCAL)
        self.remote = {} if host == LOCAL else {f"{host}:{instance.name}": {"host": host, "name": instance.name}}

    def run(self):
        instance = self.instance
        if instance.state not in ("running", "paused"):
            return None
        if getattr(instance, "host", LOCAL) != LOCAL:
            return f"{instance.host}:{instance.name}"
        return instance.run or None

    def remote_target(self):
        record = self.remote.get(self.run())
        return (record["host"], record["name"]) if record else None


class NetworkPane(QWidget):
    """What this sandbox may reach now and why (the Approvals page's AllowedSection: Revoke…, Untaint…, Keep for
    later starts…), with Allow… and Reload rules of the Sessions page for it."""

    def __init__(self, owner):
        super().__init__()
        from .approvals_sections import AllowedSection
        self.owner = owner
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.header = OneRun(owner.instance)
        allow = QPushButton(tr("Allow…"))
        allow.setToolTip(tr("Allow more destinations until the sandbox ends (sandbox-ai net allow)"))
        allow.clicked.connect(lambda _=False: owner.act("run", "allow") and QTimer.singleShot(0, self.refresh))
        rules = QPushButton(tr("Reload rules"))
        rules.setToolTip(tr("The sandbox reads its HTTP rules anew (sandbox-ai rules reload)"))
        rules.clicked.connect(lambda _=False: owner.act("run", "rules"))
        self.allow_button, self.rules_button = allow, rules
        layout.addWidget(flow(allow, rules))
        self.allowed = AllowedSection(owner.sai, self.header)
        layout.addWidget(self.allowed, 1)
        # (its read in the background answers a section that is gone: dropped, as a read made stale)
        self.allowed.destroyed.connect(lambda *_, a=self.allowed: setattr(a, "generation", a.generation + 1))
        self.refresh()

    def close_pane(self):
        self.allowed.generation += 1  # (a read still on its way is dropped when it comes)

    def follow(self, instance):
        self.header.follow(instance)

    def refresh(self):
        if alive(self):
            self.allowed.refresh()


class BlockedPane(QWidget):
    """What this sandbox refused and why - its MCP servers', helpers' and team's too - with Allow for this run, Always,
    Ask again and Deny (the Approvals page's BlockedSection, on this sandbox alone)."""

    def __init__(self, owner):
        super().__init__()
        from .approvals_sections import BlockedSection
        self.owner = owner
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        approvals = vars(owner.main).get("approvals")
        self.header = OneRun(owner.instance, lambda: getattr(approvals, "last_runs", None) or {})
        self.section = BlockedSection(owner.sai, self.header)
        layout.addWidget(self.section, 1)
        self.section.refresh(force=True)

    def follow(self, instance):
        self.header.follow(instance)

    def focus_target(self):
        return self.section.table

    def close_pane(self):
        self.section.timer.stop()
        self.section.generation += 1  # (a read still on its way is dropped when it comes)


class ApprovalsPane(QWidget):
    """The open questions of this sandbox alone, answered through the Approvals page (the same path, checks and
    answers as there) - with its keys while the focus is in this pane: Ctrl+Return allows once, Ctrl+Shift+Return
    for this run, Ctrl+Shift+A always, Return in the list as the main (emphasised) button, Ctrl+Shift+D (Delete in
    the list) denies for the run, Ctrl+Shift+K blocks always. The keys are taken by a filter on this pane's own widgets
    (never one on the whole application). Its buttons are the page's: Allow the name too, the main answer from the
    second question for a name (Return gives it - never an answer no button here shows)."""

    def __init__(self, owner):
        super().__init__()
        from .pages import ArgumentsBox, allow_buttons, name_button
        self.owner, self.keys = owner, None
        self.back_to = None  # (what had the keyboard before its key gave it to this list: given back when none waits)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.summary = plain_label(role="secondary")
        layout.addWidget(self.summary)
        self.table = widgets.table([tr("Question"), tr("Asked")], stretch=0)
        self.table.setAccessibleName(tr("Open questions"))  # (pages.in_question_list: Return and Delete answer here)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        layout.addWidget(self.table, 1)
        self.arguments = ArgumentsBox(height=140)
        layout.addWidget(self.arguments)
        allow_buttons(self, {"once": tr("Ctrl+Enter"), "run": tr("Ctrl+Shift+Enter"), "always": tr("Ctrl+Shift+A")})
        self.deny_button = QPushButton(tr("Deny for this run"))
        self.deny_button.setAccessibleName(tr("Deny for this run"))
        self.deny_button.setToolTip(tr("Refused; not asked again in this run (Ctrl+Shift+D, Delete in the list)"))
        self.deny_button.clicked.connect(lambda _=False: self.answer("deny"))
        # Deny once and All of this kind, as on the Approvals page (r3 L8: a push or package flood answered by kind)
        self.deny_once_button = QPushButton(tr("Deny once"))
        self.deny_once_button.setAccessibleName(tr("Deny once"))
        self.deny_once_button.setToolTip(tr("Refused this time only: the sandbox may ask again"))
        self.deny_once_button.clicked.connect(lambda _=False: self.answer("deny-once"))
        from .pages import kind_button
        kind_button(self)  # (self.act: its two answers and a push's host answer)
        self.block_button = QPushButton(tr("Block always"))
        self.block_button.setAccessibleName(tr("Block always"))
        self.block_button.setProperty("role", "danger")
        self.block_button.setToolTip(tr("Refused now and at every later start of this project, without a question "
                                        "(Ctrl+Shift+K)"))
        self.block_button.clicked.connect(lambda _=False: self.answer("block"))
        name_button(self)  # (Allow the name: its menu of scopes, as on the Approvals page)
        layout.addWidget(flow(self.allow_button, self.allow_run_button, self.allow_always_button,
                              self.allow_name_button, self.deny_button, self.deny_once_button, self.block_button,
                              self.kind_button))
        from .pages import PressClock, answers_of, guard_menu
        PressClock(self, answers_of(self))  # (a click pressed as its question appeared answers nothing)
        guard_menu(self, self.table)  # (its menu: the question it was opened for, or nothing)
        from .pages import release_group
        widgets.list_menu(self.table, lambda: [self.allow_button, self.allow_run_button, self.allow_always_button,
                                               release_group(self, self.page(), self.current()), self.deny_button,
                                               self.deny_once_button, None, self.kind_button, None, self.block_button])
        for widget in (self, *self.findChildren(QWidget)):
            widget.installEventFilter(self)
        self.show_questions()

    def page(self):
        return self.owner.main.approvals

    def mine(self):
        """The keys of the open questions of this sandbox, in the page's order."""
        page, instance = self.page(), self.owner.instance
        names, host = run_names(instance), getattr(instance, "host", LOCAL)
        return [key for key in page.open_keys() if key[0] == host and key[1] in names]

    def show_questions(self, force=False):
        from .pages import describe
        page = self.page()
        keys = self.mine()
        if keys == self.keys and not force and self.table.rowCount() == len(keys):
            self.update_buttons()  # (the same questions: the list stays as it is, its selection and focus too)
            return len(keys)
        kept = widgets.selected_keys(self.table)
        self.keys = keys
        widgets.fill(self.table, [[describe(page.questions[key][1]),
                                   widgets.local_time(page.questions[key][1].get("time"))] for key in keys], keys=keys)
        if kept:
            widgets.select_keys(self.table, kept)
        elif len(keys) == 1:
            # The one question (nothing was highlighted) is ready to answer, as on the Approvals page; a selection
            # that just lost its question never moves to another one - the keys answer only what the human chose.
            self.table.selectRow(0)
        self.summary.setText(tr("{count} questions of this sandbox wait.", count=len(keys)) if len(keys) > 1 else
                             tr("1 question of this sandbox waits.") if keys else
                             tr("No question of this sandbox waits."))
        self.update_buttons()
        if not keys:
            self.give_back()
        return len(keys)

    def focus_target(self):
        return self.table

    def give_back(self):
        """No question waits any more: the keyboard back where it was before the questions' key (or the strip's
        button) gave it to this list - only while it is still in this pane."""
        back, self.back_to = self.back_to, None
        focus = QApplication.focusWidget()
        if back is None or not alive(back) or not back.isVisible() or focus is None or \
                (focus is not self and not self.isAncestorOf(focus)):
            return
        back.setFocus(Qt.FocusReason.OtherFocusReason)

    def current(self):
        rows = widgets.selected_rows(self.table)
        key = widgets.row_key(self.table, rows[0]) if rows else None
        return self.page().questions.get(key) if key is not None else None

    def update_buttons(self):
        from .pages import remote_browser
        page, entry = self.page(), self.current()
        rules = page.answer_rules(entry)
        self.arguments.show_for(entry[1] if entry else None)
        self.allow_button.setText(tr("Open here and allow") if remote_browser(entry) else tr("Allow once"))
        for button, scope in ((self.allow_button, "once"), (self.allow_run_button, "run"),
                              (self.allow_always_button, "always")):
            why = rules["allow"] or (page.scope_refused(entry, scope) if entry is not None else None)
            set_enabled(button, why is None, why)
        set_enabled(self.deny_button, rules["deny"] is None, rules["deny"])
        set_enabled(self.deny_once_button, rules["deny"] is None, rules["deny"])
        set_enabled(self.block_button, rules["block"] is None, rules["block"])
        from .pages import answers_for, arrange_answers, update_kind_button, update_name_button
        update_name_button(page, self, entry)
        update_kind_button(page, self, entry)
        arrange_answers(self, page, entry, self.table)
        answers_for(self, page.key_of(entry) if entry is not None else None)

    def act(self, action):
        """An Allow button (pages.allow_buttons): the question highlighted allowed with its scope; All of this kind's
        answers (pages.kind_button): its whole kind for this run, a push's host without asking (this project)."""
        from .pages import KIND_HOST_ACTION, KIND_OF_ACTION, SCOPE_OF, fresh_click, remote_browser
        entry = self.current()
        if entry is None or fresh_click(self):
            return
        if action in KIND_OF_ACTION or action == KIND_HOST_ACTION:
            self.page().answer(KIND_OF_ACTION.get(action, "allow"), "run", entry=entry, parent=self, all_of_kind=True,
                               keep_host=action == KIND_HOST_ACTION)
            QTimer.singleShot(0, lambda: alive(self) and self.show_questions(force=True))
            return
        scope = SCOPE_OF[action]
        self.page().answer("allow", scope, entry=entry, parent=self,
                           open_here=scope == "once" and remote_browser(entry))
        QTimer.singleShot(0, lambda: alive(self) and self.show_questions(force=True))

    def act_name(self, scope, entry=None):
        """Allow the name (its menu, Return where it is the main answer, the right-click menu's All addresses of NAME:
        pages.release_group): as the Approvals page's Allow the name."""
        from .pages import fresh_click, name_refused
        entry = entry or self.current()
        if entry is not None and not fresh_click(self) and name_refused(self.page(), entry, scope) is None:
            self.page().release_name(entry, scope, parent=self)
            QTimer.singleShot(0, lambda: alive(self) and self.show_questions(force=True))

    def answer(self, decision):
        from .pages import fresh_click, remote_browser
        entry = self.current()
        if entry is None or fresh_click(self):
            return
        if decision == "block":
            self.page().answer("deny", "always", entry=entry, parent=self)
        elif decision == "deny-once":
            self.page().answer("deny", "once", entry=entry, parent=self)
        else:
            self.page().answer(decision, "once" if decision == "allow" else "run", entry=entry, parent=self,
                               open_here=decision == "allow" and remote_browser(entry))
        QTimer.singleShot(0, lambda: alive(self) and self.show_questions(force=True))

    def shortcut(self, action):
        if action == "allow-run" and getattr(self, "main_scope", "once") == "name":
            self.act_name("run")  # (the main answer: Allow the name for this run, as on the Approvals page)
            return
        main = self.allow_run_button if getattr(self, "main_scope", "once") == "run" else self.allow_button
        button = {"allow": self.allow_button, "allow-run": main, "always": self.allow_run_button,
                  "always-later": self.allow_always_button, "deny": self.deny_button, "deny-key": self.deny_button,
                  "block": self.block_button}[action]
        if button.isEnabled():
            button.click()

    def eventFilter(self, watched, event):  # noqa: N802
        from .pages import PLAIN_KEYS, arm_keys, in_question_list, plain_keys_armed, shortcut_of
        kind = event.type()
        if kind == QEvent.Type.ChildPolished and isinstance(event.child(), QWidget):
            event.child().installEventFilter(self)  # (a widget put in later: its keys too)
            return False
        if isinstance(watched, QWidget):
            arm_keys(watched, event)
        if kind in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress) and isinstance(watched, QWidget):
            action = shortcut_of(event)
            if action in PLAIN_KEYS and not in_question_list(watched):
                action = None  # Return and Delete answer only in the list of questions
            elif action in PLAIN_KEYS and not plain_keys_armed(watched):
                event.accept()  # a list the human did not choose (a window that came up): the key answers nothing
                return True
            if action is not None:
                event.accept()
                if kind == QEvent.Type.KeyPress:
                    self.shortcut(action)
                return True
        return False


class BrowserPane(QWidget):
    """The sandbox's own browser (--browser): its live view (vnc_view.BrowserPanel), or why there is none now. A run
    started without it offers Start its browser now (the browser the session predefines; none: the dialog asks which
    opens now; Other browser… asks), its progress here, then the live view; a run of an older sandbox-ai offers
    Restart with it."""

    def __init__(self, owner):
        super().__init__()
        self.owner, self.panel = owner, None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.note = plain_label(role="secondary", selectable=True)
        self.again = QPushButton(tr("Try again"))
        self.again.clicked.connect(lambda _=False: self.connect())
        self.start_now = QPushButton(tr("Start its browser now"))
        self.start_now.clicked.connect(lambda _=False: self.start(False))
        self.other = QPushButton(tr("Other browser…"))
        self.other.clicked.connect(lambda _=False: self.start(True))
        self.restart = QPushButton(tr("Restart with it"))
        self.restart.clicked.connect(lambda _=False: self.restart_with())
        layout.addWidget(self.note)
        row = QHBoxLayout()
        for button in (self.start_now, self.other, self.restart, self.again):
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        self.connect()

    def offers(self, start=False, restart=False):
        for button, shown in ((self.start_now, start), (self.other, start), (self.restart, restart),
                              (self.again, not start)):
            button.setVisible(shown)

    def start(self, other):
        from . import browser_start
        page, instance = self.owner.main.sandboxes, self.owner.instance
        for button in (self.start_now, self.other):
            button.setEnabled(False)

        def done(result):
            for button in (self.start_now, self.other):
                button.setEnabled(True)
            if result is not None:
                self.connect()
        starter = browser_start.Starter(page, instance, done=done, progress=self.note.setText)
        return starter.other() if other else starter.begin()

    def restart_with(self):
        from . import browser_start
        return browser_start.restart_offer(self.owner.main.sandboxes, self.owner.instance)

    def connect(self):
        from . import browser_start, vnc_view
        if self.panel is not None:
            return
        instance = self.owner.instance
        if browser_start.can_start(instance):
            self.note.setText(tr("This run has no browser yet. Start it now: it runs beside the agent, on its "
                                 "network, and goes with the run."))
            self.note.show()
            self.offers(start=True)
            return
        why = self.owner.main.sandboxes.browser_why(instance)
        if why is not None:
            self.note.setText(why)
            self.note.show()
            self.offers(restart=vnc_view.browser_record(instance) is None and browser_start.restartable(instance))
            return
        browser = vnc_view.browser_record(instance)
        self.panel = vnc_view.BrowserPanel(tr("Browser: {name}", name=printable(instance.name)), browser["vnc"],
                                           browser.get("control") or "human", tor=vnc_view.tor_of(browser),
                                           kind=browser["kind"], name=printable(instance.name),
                                           where=browser.get("where"),
                                           forward=browser_forward.of(self.owner.sai, instance, browser))
        self.panel.instance_key = getattr(instance, "key", None)
        tor_view.bind_panel(self.panel, self.owner.sai, instance)
        self.note.hide()
        self.offers()
        self.again.hide()
        self.layout().addWidget(self.panel, 1)

    def close_pane(self):
        panel, self.panel = self.panel, None
        if panel is not None:
            # (its own shutdown: the display's connection, its retries and the clipboard's connection end - the names
            # tried before began with "disconnect", QObject's, which raises TypeError without arguments)
            with contextlib.suppress(RuntimeError):
                panel.shutdown()
            panel.deleteLater()


class FilesPane(QWidget):
    """The file manager (FilesPage) on this sandbox's folders only: its sandbox side lists nothing of another
    sandbox (set_scope); the other side is this machine as on the page."""

    def __init__(self, owner):
        super().__init__()
        from .files_page import FilesPage
        self.owner = owner
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.page = FilesPage(owner.sai, lambda: [])
        folders = owner.folders()
        host = getattr(owner.instance, "host", LOCAL)
        self.page.set_scope(host, folders)
        layout.addWidget(self.page, 1)
        if folders:
            self.page.show_start(host, folders[0])

    def focus_target(self):
        """What takes the keyboard when the pane is gone to: the list of its file manager's active pane (not the first
        field that takes focus - the panes' tab row, hidden while there is one tab, takes none)."""
        return getattr(self.page.active, "table", None)

    def may_close(self):
        """Whether the pane may close (its file manager goes with it, and its editors - children of it - too): an
        editor with changes not saved asks (its own question: "Keep editing" keeps the pane), a copy still running is
        stopped after a yes (close_pane: it removes what it created). True when nothing holds it."""
        page = self.page
        if not page.may_quit():
            return False
        return not widgets.working(page) or widgets.ask_first(
            self, "files-copy-stop", tr("Files"), tr("Its file manager still copies: stop the copy and close it?"),
            tr("Stop and close"))

    def close_pane(self):
        page = self.page
        page.drop_changes()  # (asked before - may_close -, or the app quits: nobody asked again)
        if widgets.working(page):
            page.task.cancel()  # (asked: the copy stops and removes what it created, as the Files page's)
        page.close_connections()  # (its SFTP connections' ssh: they lived on until the app ended)


class ConnectionsPane(QWidget):
    """The connection proxy's log of this sandbox (the Connections page, following on), without its choice of
    other folders and hosts."""

    def __init__(self, owner):
        super().__init__()
        from .ui import ConnectionsPage
        self.owner = owner
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.page = ConnectionsPage(owner.sai)
        instance = owner.instance
        host = getattr(instance, "host", LOCAL)
        # (its project's folder holds the logs of every run of that project - another sandbox's on the same
        # workspace too: this run's alone are offered; the summary, of the whole folder there, is not)
        self.page.summary_button.hide()
        if host == LOCAL:
            self.page.only_run = instance.run or OA.record_of(instance).get("run") or "\0"
            self.page.open_for_workspace(owner.folders()[0] if owner.folders() else instance.project)
        else:
            self.page.open_remote(host, ["--session", instance.name] if instance.kind == "session" else
                                  [instance.name])
        for widget in (self.page.hosts, self.page.directory):
            widget.hide()
        for button in self.page.findChildren(QPushButton):
            if button.text() == tr("Other folder…"):
                button.hide()
        layout.addWidget(self.page, 1)


class MonitorPane(QWidget):
    """This sandbox's CPU, memory, disk and network over the last samples (`sandbox-ai top --json` on its host, its
    row's spark), read every MONITOR_EVERY ms while shown."""

    def __init__(self, owner):
        super().__init__()
        from .monitor_charts import TimeChart
        self.owner, self.reading = owner, False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.status = plain_label(role="secondary", selectable=True)
        layout.addWidget(self.status)
        self.charts = {key: TimeChart(tr(title)) for key, title in (("cpu", N_("CPU (cores)")),
                                                                    ("mem", N_("Memory")),
                                                                    ("io", N_("Disk read and write")),
                                                                    ("net", N_("Network: received and sent")))}
        for chart in self.charts.values():
            layout.addWidget(chart, 1)
        self.timer = QTimer(self)
        self.timer.setInterval(MONITOR_EVERY)
        self.timer.timeout.connect(self.refresh)
        self.say(tr("Reading…"))

    def say(self, text):
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.timer.start()
        self.refresh()

    def hideEvent(self, event):  # noqa: N802
        super().hideEvent(event)
        self.timer.stop()

    def refresh(self):
        if self.reading:
            return
        self.reading = True
        host = getattr(self.owner.instance, "host", LOCAL)
        if host != LOCAL and self.status.text() == tr("Reading…"):
            self.say(tr("Asking {host}…", host=printable(host)))
        sai = self.owner.sai
        # (the command's own limit below the call's: given up, it has ended too - the next read is the only one)
        background(lambda: sai.host_run(host, "top", "--json", "--no-measure", timeout=MONITOR_WAIT - 10),
                   timeout=MONITOR_WAIT, owner=self, done=self.read_done)

    def read_done(self, result, error):
        import json
        self.reading = False
        if not alive(self):
            return
        status, out, err = widgets.outcome(result, error)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
            words = (err or out or "").strip()
            self.say((tr("This sandbox-ai does not have the system monitor yet: update it.")
                      if getattr(self.owner.instance, "host", LOCAL) == LOCAL else
                      tr("The sandbox-ai there does not have the system monitor yet: update it."))
                     if OA.too_old(status, out, err) else
                                tr("Could not read what runs: {error}", error=printable(words[-300:])))
            return
        self.show_row(next((row for row in data["runs"] if isinstance(row, dict) and
                            row.get("run") in run_names(self.owner.instance)), None))

    def show_row(self, row):
        from .monitor_charts import Line, from_series, num
        from .monitor_page import gib_text, rate_text
        if row is None:
            self.say(tr("It is not among what runs there now."))
            return
        # (a host's answer is data: only points whose time is a number, only values that are numbers - a time that
        # was a word raised in every paint of the charts)
        points = from_series(row.get("spark"))
        sample = row.get("sample") if isinstance(row.get("sample"), dict) else {}
        limit = num(sample.get("mem_lim"))
        self.charts["cpu"].set_data(tr("CPU (cores)"), points, [Line(tr("CPU"), "cpu", "accent")],
                                    unit=lambda v: l10n.decimal(v, 2))
        lines = [Line(tr("Memory"), "mem", "accent", "area")]
        if limit is not None and limit > 0:
            for point in points:
                point["limit"] = limit
            lines.append(Line(tr("Limit"), "limit", "bad", "limit"))
        self.charts["mem"].set_data(tr("Memory"), points, lines, unit=gib_text)
        self.charts["io"].set_data(tr("Disk read and write"), points, [Line(tr("Disk"), "io", "accent")],
                                   unit=rate_text)
        self.charts["net"].set_data(tr("Network: received and sent"), points, [Line(tr("Network"), "net", "accent")],
                                    unit=rate_text)
        warnings = [printable(w.get("title") or w.get("kind") or "") for w in row.get("warnings") or []
                    if isinstance(w, dict)]
        # (how many samples is no news: on hover; a line only for what the sandbox-ai there warns of)
        self.say(tr("Warnings: {list}", list=", ".join(warnings)) if warnings else "")
        self.setToolTip(widgets.safe_tooltip(tr("{count} samples", count=len(points))))


# -- the left bar --

class Section(QWidget):
    """A folding section of the left bar: its header (a disclosure: an arrow, Space or Return opens and folds it) and
    its body."""

    def __init__(self, title, opened=True):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.header = widgets.disclosure(widgets.MoreHeader())
        self.header.setText(title)
        self.header.setAccessibleName(title)
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(14, 0, 0, 6)
        self.body_layout.setSpacing(3)
        layout.addWidget(self.header)
        layout.addWidget(self.body)
        self.header.toggled.connect(self.body.setVisible)  # (after both are in their place: no window of its own)
        self.header.setChecked(opened)
        self.body.setVisible(opened)

    def add(self, widget):
        self.body_layout.addWidget(widget)
        return widget


def bar_button(text, tip, slot):
    button = QPushButton(text)
    button.setToolTip(widgets.safe_tooltip(tip))
    button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    button.clicked.connect(lambda _=False: slot())
    return button


class PaneDock(QDockWidget):
    """A pane of the work area: dragged, split, tabbed and floated; closing it closes its terminal or view (the
    sandbox goes on)."""
    closed = Signal(str)

    def __init__(self, ident, title, widget, parent):
        super().__init__(title, parent)
        self.ident = ident
        self.setObjectName(f"pane-{ident}")
        self.setWidget(widget)
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable
                         | QDockWidget.DockWidgetFeature.DockWidgetMovable
                         | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

    def closeEvent(self, event):  # noqa: N802
        widget = self.widget()
        may = getattr(widget, "may_close", None)
        if callable(may) and not getattr(getattr(widget, "owner", None), "quitting", False) and not may():
            event.ignore()  # (its file manager's editor kept, or its copy goes on)
            return
        close = getattr(widget, "close_pane", None) or getattr(widget, "close_terminal", None)
        if callable(close):
            close()
        super().closeEvent(event)
        # (gone from the layout at once: a pane of the same kind opened before it is deleted is saved alone)
        self.setObjectName("")
        work = self.parentWidget()
        if isinstance(work, QMainWindow):
            work.removeDockWidget(self)
        self.closed.emit(self.ident)


# -- the window --

class OperatorWindow(QMainWindow):
    """The operator window of one sandbox (see the module): MAIN is the app's main window, INSTANCE the start of its
    Sessions page."""

    def __init__(self, main, instance):
        super().__init__(None)
        self.main, self.sai, self.instance = main, main.sai, instance
        self.key, self.host = instance.key, getattr(instance, "host", LOCAL)
        # (its agents as the Sessions page lists them, until `agents list` answers: a kept layout finds their panes)
        listed = list((getattr(getattr(main, "sandboxes", None), "instances", None) or {}).values())
        self.panes, self.agents, self.agents_source, self.agents_note = {}, OA.stand_in(instance, listed), None, None
        self.agents_reading, self.closing, self.placed, self.first_follow = False, False, False, True
        self.first_keys = True  # (the lead's terminal takes the keyboard once it is there: terminal_made)
        self.waiting_panes, self.kept_state = [], None  # (kept panes of agents not known yet: agents_read opens them)
        self.shown_questions = None  # (the count the header shows: restyled only when it changes)
        self.quitting = False  # (the app quits: everything was asked - no pane asks again)
        self.agents_shown = None  # (what the agent list shows: made again only when it changed)
        self.setObjectName("operatorWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowIcon(theme.app_icon())
        self.resize(1360, 860)  # (at first: as large as the rule lets it on its screen - showEvent)
        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.make_header())
        # What runs for it (its proxy, VPN, browser, Cairn, services, ...): the Sessions page's read (session_components).
        self.parts_label = plain_label(role="secondary", selectable=True)
        self.parts_label.setObjectName("operatorParts")
        self.parts_label.setContentsMargins(12, 0, 12, 4)
        self.parts_label.hide()
        outer.addWidget(self.parts_label)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        outer.addLayout(body, 1)
        self.bar = self.make_bar()
        body.addWidget(self.bar)
        # The work area: panes docked, split, tabbed, floated (as the main window's panels).
        self.work = QMainWindow()
        self.work.setObjectName("operatorWork")
        self.work.setWindowFlags(Qt.WindowType.Widget)
        self.work.setDockOptions(QMainWindow.DockOption.AnimatedDocks | QMainWindow.DockOption.AllowTabbedDocks
                                 | QMainWindow.DockOption.AllowNestedDocks)
        self.work.setDockNestingEnabled(True)
        filler = QWidget()
        filler.setMaximumSize(0, 0)
        self.work.setCentralWidget(filler)  # (the panes take the whole area)
        body.addWidget(self.work, 1)
        self.setCentralWidget(central)
        widgets.emergency_shortcut(self)  # (the app's Ctrl+Shift+X, also while a dialog of this window is open)
        self.make_keys()
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(800)
        self.save_timer.timeout.connect(self.save_layout)
        self.agents_timer = QTimer(self)
        self.agents_timer.setInterval(AGENTS_EVERY)
        self.agents_timer.timeout.connect(self.tick_agents)
        page = getattr(main, "sandboxes", None)
        if page is not None:
            page.updated.connect(self.follow)  # (this machine's starts, after each read)
            page.fleet_changed.connect(self.follow_host)  # (another host's, after each look there)
        approvals = vars(main).get("approvals")
        if approvals is not None:
            approvals.pending_changed.connect(self.questions_changed)
        alerts = getattr(main, "safeguard_alerts", None)
        if alerts is not None:
            alerts.arrived.connect(self.safeguards_arrived)
        self.show_instance()
        self.show_agents()
        self.restore_layout()
        self.read_agents()

    # -- the header strip --

    def make_header(self):
        strip = QWidget()
        strip.setObjectName("operatorHeader")
        strip.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row = QHBoxLayout(strip)
        row.setContentsMargins(12, 6, 12, 6)
        self.bar_button = QPushButton(tr("Menu"))
        self.bar_button.setCheckable(True)
        self.bar_button.setChecked(True)
        self.bar_button.setAccessibleName(tr("Left bar"))
        self.bar_button.setToolTip(widgets.safe_tooltip(tr(
            "Fold the left bar away, or bring it back ({keys}): the panes take its room - kept for this sandbox",
            keys=key_text(bar_keys()))))
        self.bar_button.clicked.connect(lambda on=False: self.show_bar(bool(on)))
        row.addWidget(self.bar_button)
        self.heading = plain_label(role="section", word_wrap=False, selectable=True)
        self.heading.setAccessibleName(tr("The sandbox of this window"))
        from .pages import SteadyButton
        # (as wide as its widest count: "No question" -> "1 question" moved the strip's buttons beside it)
        self.questions_label = SteadyButton("", (lambda: tr("No question"), lambda: tr("1 question"),
                                                 lambda: tr("{count} questions", count=88)))
        self.questions_label.setFlat(True)
        self.questions_label.setToolTip(widgets.safe_tooltip(tr(
            "Show this sandbox's questions: its Approvals pane ({keys})", keys=key_text(question_keys()))))
        self.questions_label.clicked.connect(lambda _=False: self.go_to_questions())
        self.resume_button = QPushButton(tr("Resume"))
        self.resume_button.setProperty("role", "primary")
        self.resume_button.setToolTip(tr("Start it again: what was paused goes on, a stopped session continues its "
                                         "conversation (sandbox-ai session resume)"))
        self.resume_button.clicked.connect(lambda _=False: self.act("session", "resume"))
        self.resume_button.hide()
        # Why it ended: the full text of `sandbox-ai why NAME` from its host (why_view.show_why).
        self.why_button = QPushButton(tr("Why…"))
        self.why_button.setToolTip(tr("Why it ended: by what, its last lines, what to do (sandbox-ai why)"))
        self.why_button.clicked.connect(lambda _=False: self.show_why())
        self.why_button.hide()
        self.mode_button = QPushButton(tr("Security mode"))
        self.mode_button.setToolTip(tr("Set its security mode while it runs, or with a restart (sandbox-ai mode)"))
        self.mode_button.clicked.connect(lambda _=False: self.show_mode_menu())
        self.cut_button = QPushButton(tr("Kill switch"))
        self.cut_button.setAccessibleName(tr("Kill switch"))
        self.cut_button.setProperty("role", "danger")
        self.cut_button.setToolTip(tr("Cut this sandbox's network at once, with its MCP servers, helpers and team "
                                      "(sandbox-ai net cut); Lift the cut gives back what it may reach"))
        self.cut_menu = QMenu(self.cut_button)
        self.cut_menu.setToolTipsVisible(True)
        self.cut_menu.aboutToShow.connect(self.fill_cut_menu)
        self.cut_button.setMenu(self.cut_menu)
        self.stop_button = QPushButton(tr("Emergency stop"))
        self.stop_button.setAccessibleName(tr("Emergency stop"))
        self.stop_button.setProperty("role", "danger")
        self.stop_button.setToolTip(tr("Every sandbox's network cut at once, the model API too, here and on every "
                                       "host (Ctrl+Shift+X; File › Lift every cut… gives it back)"))
        self.stop_button.clicked.connect(lambda _=False: self.main.emergency_cut())
        self.layout_button = QPushButton(tr("Layout"))
        self.layout_button.setToolTip(tr("A ready layout of the panes, or one pane opened or closed; the panes can "
                                         "also be dragged, split, tabbed and floated - kept for this sandbox"))
        menu = QMenu(self.layout_button)
        menu.setToolTipsVisible(True)
        menu.aboutToShow.connect(self.fill_layout_menu)
        self.layout_button.setMenu(menu)
        self.layout_menu = menu
        self.fill_layout_menu()
        row.addWidget(self.heading, 1)
        for widget in (self.why_button, self.resume_button, self.questions_label, self.layout_button, self.mode_button,
                       self.cut_button, self.stop_button):
            row.addWidget(widget)
        return strip

    def fill_layout_menu(self):
        """Layout: the four ready layouts, then every pane this window can show - ticked while it is open, chosen to
        open it (and go to it) or to close it; a pane's key beside it."""
        menu = self.layout_menu
        menu.clear()
        for key, title in LAYOUTS:
            action = QAction(tr(title), menu)
            action.setObjectName(f"layout-{key}")
            action.triggered.connect(lambda _=False, k=key: self.apply_layout(k))
            menu.addAction(action)
        menu.addSection(tr("Panes"))
        panes = [(f"agent:{a.key}", tr("{agent} ({kind})", agent=a.agent, kind=tr(KIND_TITLES.get(a.kind, a.kind))))
                 for a in self.agents] + [(ident, tr(PANE_TITLES[ident])) for ident in PANE_ORDER]
        for ident, title in panes:
            text = title.replace("&", "&&")
            if ident == "approvals":
                text += "\t" + key_text(question_keys())
            action = QAction(text, menu)
            action.setObjectName(f"pane-{ident}")
            action.setCheckable(True)
            action.setChecked(ident in self.panes)
            action.triggered.connect(lambda on, i=ident: self.focus_pane(i) if on else self.close_pane(i))
            menu.addAction(action)
        menu.addSeparator()
        bar = QAction(tr("Left bar") + "\t" + key_text(bar_keys()), menu)
        bar.setObjectName("bar-shown")
        bar.setCheckable(True)
        bar.setChecked(self.bar_shown())
        bar.triggered.connect(lambda on=False: self.show_bar(bool(on)))
        menu.addAction(bar)
        keys = QAction(tr("Next pane\t{keys}", keys=key_text("Ctrl+Tab")), menu)
        keys.setObjectName("next-pane")
        keys.triggered.connect(lambda _=False: self.cycle(1))
        menu.addAction(keys)

    def mode_menu(self):
        """The "Security mode" menu of this sandbox (security_mode.menu_for: the five modes, the one that holds
        ticked, each once more "and restart"; the change asked first, as everywhere)."""
        from . import security_mode
        return security_mode.menu_for(self, self.instance, lambda mode, restart: security_mode.change(
            self.main.sandboxes, self.sai, self.instance, mode, restart))

    def show_mode_menu(self):
        menu = self.mode_menu()
        with widgets.placed_over(self):  # (the change's confirmation over this window)
            widgets.exec_dropped(menu, self.mode_button.mapToGlobal(self.mode_button.rect().bottomLeft()))

    def fill_cut_menu(self):
        """This sandbox's kill switch: the Sessions page's choices, acted on for its row (what holds ticked)."""
        from . import ui
        self.cut_menu.clear()
        page = self.main.sandboxes
        listed = self.main.select_quietly(self.key)
        why = page.cut_why(self.instance) if listed else tr("It is not listed in Sessions (yet).")
        now = backend.cut_name(OA.record_of(self.instance).get("cut")) or ""
        for mode, text, tip in ui.CUT_CHOICES:
            if mode == "off":
                self.cut_menu.addSeparator()
            action = QAction(tr(text), self.cut_menu)
            action.setObjectName(f"cut-{mode}")
            action.setCheckable(mode != "off")
            action.setChecked(mode != "off" and mode in now.split("+"))
            action.setEnabled(why is None and (mode != "off" or now != ""))
            action.setToolTip(widgets.safe_tooltip(why or tr(tip)))
            action.triggered.connect(lambda _=False, m=mode: self.cut(m))
            self.cut_menu.addAction(action)

    def cut(self, mode):
        if self.main.select_quietly(self.key):
            with widgets.placed_over(self):
                self.main.sandboxes.cut(mode)

    # -- the left bar --

    def bar_shown(self):
        bar = getattr(self, "bar", None)  # (the header's Layout menu is filled before the bar is made)
        return bar is None or not bar.isHidden()

    def show_bar(self, on):
        """The whole left bar shown or folded away (its button in the header stays: it brings it back); the panes take
        its room. Kept with the layout."""
        self.bar.setVisible(bool(on))
        self.bar_button.setChecked(bool(on))
        self.save_soon()

    def toggle_bar(self):
        self.show_bar(not self.bar_shown())

    def make_bar(self):
        holder = QWidget()
        holder.setObjectName("operatorBar")
        column = QVBoxLayout(holder)
        column.setContentsMargins(8, 8, 8, 8)
        column.setSpacing(4)
        self.sections = {}

        def section(key, title, opened=True):
            found = self.sections[key] = Section(tr(title), opened)
            found.header.toggled.connect(lambda _on: self.save_soon())  # (kept with the layout)
            column.addWidget(found)
            return found
        agents = section("agents", N_("Agents"))
        self.agent_list = QVBoxLayout()
        self.agent_list.setSpacing(2)
        holder_list = QWidget()
        holder_list.setLayout(self.agent_list)
        agents.add(holder_list)
        self.agents_note_label = agents.add(plain_label(role="secondary", selectable=True))
        self.agents_note_label.hide()
        self.add_agent_button = agents.add(bar_button(tr("Add agent…"), tr(
            "Another agent for this sandbox now: in this sandbox (a companion, live: the same rules, workspace and "
            "proxy; the agent must be in its image) or as a helper in a sandbox of its own"), self.add_agent))
        self.remove_agent_button = agents.add(bar_button(tr("Remove agent…"), tr(
            "A companion added while it runs, or a helper, taken out again; the lead goes on (sandbox-ai agents "
            "remove)"), self.remove_agent))
        self.team_button = agents.add(bar_button(tr("Make it a team…"), tr(
            "This session becomes a team's lead without a restart: the task board attached, then members added "
            "(sandbox-ai team from-session)"), self.make_team))
        self.member_button = agents.add(bar_button(tr("Add member…"), tr(
            "A member of this session's team, in a sandbox of its own on the same workspace (sandbox-ai team "
            "add-member)"), self.add_member))
        self.remove_member_button = agents.add(bar_button(tr("Remove member…"), tr(
            "Stop one member of the team; the others go on (sandbox-ai team remove-member)"), self.remove_member))
        self.broadcast = QLineEdit()
        self.broadcast.setAccessibleName(tr("A task for every agent of this sandbox"))
        self.broadcast.setPlaceholderText(tr("A task for every agent"))
        self.broadcast.returnPressed.connect(self.send_to_all)
        agents.add(self.broadcast)
        self.broadcast_button = agents.add(bar_button(tr("Send to all"), tr(
            "The task to each agent that takes one: typed into the lead's terminal, a companion's one-shot run, a "
            "member's task on the team's task board"), self.send_to_all))
        services = section("services", N_("Services"), opened=False)
        services.add(bar_button(tr("Add a service…"), tr(
            "A service (--service) beside this sandbox now: one of its own options, or one you name (sandbox-ai "
            "service add)"), lambda: self.main.sandboxes.add_service(self.instance)))
        services.add(bar_button(tr("Remove a service…"), tr(
            "End a service added while it runs (sandbox-ai service remove)"),
            lambda: self.main.sandboxes.remove_service(self.instance)))
        files = section("files", N_("Files"))
        files.add(bar_button(tr("File manager"), tr("This sandbox's folders in a pane: copy in and out, edit, search"),
                             lambda: self.open_pane("files")))
        files.add(bar_button(tr("Shell"), tr("A shell of yours in the sandbox under exactly the agent's rules "
                                             "(sandbox-ai shell)"), lambda: self.open_pane("shell")))
        files.add(bar_button(tr("Notes…"), tr("The session's notes (Markdown), kept on this machine; each can be sent "
                                              "to one of its agents"), lambda: self.main.open_notes(self.instance)))
        network = section("network", N_("Network"))
        network.add(bar_button(tr("What it may reach"), tr(
            "What it may reach now and why, with Revoke… and Untaint… (sandbox-ai net show)"),
            lambda: self.open_pane("network")))
        network.add(bar_button(tr("What it refused"), tr(
            "What it was refused and why, its MCP servers' and helpers' too: allow it for this run or always, ask "
            "again or deny it for this run (sandbox-ai approvals blocked)"), lambda: self.open_pane("blocked")))
        for key, text, tip in (("allow", N_("Allow…"), N_("Allow more destinations until the sandbox ends "
                                                           "(sandbox-ai net allow)")),
                               ("revoke", N_("Revoke…"), N_("Take back what was allowed during the run (sandbox-ai "
                                                             "net revoke)"))):
            network.add(bar_button(tr(text), tr(tip), lambda k=key: self.act("run", k)))
        approvals = section("approvals", N_("Approvals"))
        self.approvals_button = approvals.add(bar_button(tr("Open questions"), tr(
            "This sandbox's open questions; Ctrl+Enter, Ctrl+Shift+Enter, Ctrl+Shift+A and Delete answer in "
            "their pane"), lambda: self.open_pane("approvals")))
        browser = section("browser", N_("Browser"))
        browser.add(bar_button(tr("Its browser"), tr("The sandbox's own browser (--browser) in a pane"),
                               lambda: self.open_pane("browser")))
        security = section("security", N_("Security"))
        self.security_label = security.add(plain_label(role="secondary", selectable=True))
        security.add(bar_button(tr("Security mode…"), tr("Its security mode now, changed while it runs or with a "
                                                         "restart"), lambda: self.show_mode_menu()))
        security.add(bar_button(tr("Kill switch…"), tr("Cut this sandbox's network at once"),
                                lambda: self.cut_button.showMenu()))
        self.alarms = security.add(QPlainTextEdit())
        self.alarms.setReadOnly(True)
        self.alarms.setMaximumBlockCount(ALARMS_KEPT)
        self.alarms.setAccessibleName(tr("Safeguards and canary alarms of this sandbox"))
        self.alarms.setPlaceholderText(tr("Safeguards and canary alarms of this sandbox come here."))
        self.alarms.setMaximumHeight(110)
        resources = section("resources", N_("Resources"), opened=False)
        self.add_button = resources.add(bar_button(tr("Add…"), tr(
            "A device, a workspace, an MCP server, a toolchain, skills or plugins for it now"),
            lambda: self.run_group_menu(0)))
        self.remove_button = resources.add(bar_button(tr("Remove…"), tr("Take out what was added during the run"),
                                                      lambda: self.run_group_menu(1)))
        for kind, key, text in (("run", "limits", N_("Limits…")), ("credentials", "", N_("Secrets and logins…"))):
            resources.add(bar_button(tr(text), tr(text), lambda k=kind, b=key: self.act(k, b)))
        resources.add(bar_button(tr("Restart with…"), tr(
            "What only a restart gives it - a display, sound, a GPU, a VPN or Tor, Cairn, ARTEX, a larger /tmp, nested "
            "containers, an identity, publish logins: asked once, with why; its state is kept"),
            lambda: self.act("run", "restart-with")))
        monitoring = section("monitoring", N_("Monitoring"), opened=False)
        monitoring.add(bar_button(tr("Connection log"), tr("The connection proxy's log of this sandbox, following "
                                                          "on"), lambda: self.open_pane("connections")))
        monitoring.add(bar_button(tr("Charts"), tr("Its CPU, memory, disk and network over the last minutes "
                                                   "(sandbox-ai top)"), lambda: self.open_pane("monitor")))
        self.logs_button = monitoring.add(bar_button(tr("Logs"), tr(
            "Its supervisor log, the launcher's log, its MCP calls, what it was refused, its approvals' history and "
            "the connection log (sandbox-ai logs)"), lambda: self.show_logs_menu()))
        evidence = section("evidence", N_("Session & evidence"), opened=False)
        for kind, key, text, tip in (
                ("session", "pause", N_("Pause"), N_("Freeze everything in it; Resume goes on where it was")),
                ("session", "resume", N_("Resume"), N_("Start it again: what was paused goes on, a stopped session "
                                                       "continues its conversation")),
                ("stop", "", N_("Stop…"), N_("End it (asked first); its HOME is kept and Resume starts it again"))):
            button = evidence.add(bar_button(tr(text), tr(tip), lambda k=kind, b=key: self.act(k, b)))
            if kind == "stop":
                button.setProperty("role", "danger")
        for kind, key, text in (("transfer", "checkpoints", N_("Checkpoints…")),
                                ("manage", "report", N_("Report…")), ("transfer", "memory", N_("Memory…")),
                                ("transfer", "files", N_("Session files…")), ("manage", "history", N_("History…")),
                                ("transfer", "export", N_("Export…"))):
            evidence.add(bar_button(tr(text), tr(text), lambda k=kind, b=key: self.act(k, b)))
        column.addStretch(1)
        scroll = QScrollArea()
        scroll.setObjectName("operatorBarScroll")
        scroll.setWidgetResizable(True)
        scroll.setWidget(holder)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(230)
        scroll.setMaximumWidth(300)
        return scroll

    def run_group_menu(self, index):
        """The Sessions page's Add… (INDEX 0) or Remove… (1) for this sandbox, as in a terminal tab's "While it
        runs"."""
        menu = self.main.run_menu_for(self, self.instance)
        if menu is None:
            widgets.inform(self, tr("Resources"), tr("It is not listed in Sessions (yet)."), modal=False)
            return
        subs = [a.menu() for a in menu.actions() if a.menu() is not None]
        chosen = subs[index] if len(subs) > index else menu
        chosen.setParent(self, chosen.windowFlags())
        button = (self.add_button, self.remove_button)[min(index, 1)]
        with widgets.placed_over(self):  # (its dialogs over this window)
            widgets.exec_dropped(chosen, button.mapToGlobal(button.rect().bottomLeft()))  # (at its button: keys too)
        menu.deleteLater()

    def logs_menu(self):
        """Logs: this sandbox's own logs (run_logs: the Sessions page's Logs ▸), each in its viewer over this window,
        greyed with why it has none; the connection log as its pane here."""
        from . import run_logs
        instance = self.instance
        menu = QMenu(tr("Logs"), self)
        menu.setToolTipsVisible(True)

        def show_log(which):
            why = run_logs.why_not(self.instance, which)
            if why is not None:
                widgets.inform(self, tr(run_logs.TITLES.get(which, which)), why, modal=False)
                return
            run_logs.open_viewer(self, self.sai, self.instance, which, folder_request=self.main.show_local_folder)
        for text, enabled, why, call in run_logs.menu_entries(instance, show_log,
                                                             lambda: self.open_pane("connections")):
            action = QAction(text.replace("&", "&&"), menu)
            action.setEnabled(bool(enabled))
            if why:
                action.setToolTip(widgets.safe_tooltip(why))
            if call is not None:
                action.triggered.connect(lambda _=False, c=call: c())
            menu.addAction(action)
        return menu

    def show_logs_menu(self):
        menu = self.logs_menu()
        button = self.logs_button
        widgets.exec_dropped(menu, button.mapToGlobal(button.rect().bottomLeft()))

    def act(self, kind, key):
        """The Sessions page's button KEY (of its KIND of buttons) clicked for this sandbox's row; when it is greyed
        out, its reason said. True when it was clicked."""
        page = self.main.sandboxes
        if not self.main.select_quietly(self.key):
            widgets.inform(self, tr("Operator mode"), tr("It is not listed in Sessions (yet)."), modal=False)
            return False
        button = {"run": page.run_named, "session": page.session_buttons, "transfer": page.transfer_buttons,
                  "manage": page.manage_buttons}.get(kind, {}).get(key) if kind not in ("credentials", "stop") else \
            {"credentials": page.credentials_button, "stop": page.stop_button}[kind]
        if button is None:
            widgets.warn(self, tr("Operator mode"), tr("This sandbox-ai has no such action."), modal=False)
            return False
        if not button.isEnabled():
            widgets.inform(self, widgets.button_text(button) or tr("Operator mode"),
                           button.toolTip() or tr("Not now."), modal=False)
            return False
        with widgets.placed_over(self):  # (its questions and dialogs over this window, on its screen)
            widgets.press(button)  # (one that offers its fix first - paused, no terminal: the fix, as a click there)
        return True

    # -- what the sandbox is now --

    def follow(self, instances):
        """The Sessions page read again: this sandbox's start as it is now (its state, mode, record)."""
        found = instances.get(self.key) if isinstance(instances, dict) else None
        if found is None:
            if getattr(self.main.sandboxes, "read_failed", False):
                return  # (not read this time: nothing known of it)
            if self.host == LOCAL and isinstance(instances, dict):
                self.ended()  # (this machine's list no longer has it)
            return
        if found is self.instance and not self.first_follow:
            self.show_parts()  # (what runs for it may have been read meanwhile)
            return
        self.first_follow = False
        before = (self.instance.state, OA.record_of(self.instance).get("companions"))
        self.instance = found
        for pane in self.panes.values():
            widget = pane.widget()
            if hasattr(widget, "follow"):
                widget.follow(found)
        self.show_instance()
        if before != (found.state, OA.record_of(found).get("companions")):
            self.read_agents()

    def follow_host(self, _fleet=None):
        """Its host was looked at (a sandbox of another host): its start as that host lists it now; a host that
        answered without it - it ended; one that did not answer says nothing of it."""
        page = self.main.sandboxes
        if self.host == LOCAL or self.closing or self.host in (getattr(page, "remote_problems", None) or {}):
            return
        found = (getattr(page, "instances", None) or {}).get(self.key)
        if found is not None:
            self.follow({self.key: found})
        elif self.host in (getattr(page, "remote", None) or {}):
            self.ended()

    def ended(self):
        """Its host no longer lists it: it ended - said, and what needs it running greyed with why (the window stays
        until it is closed, as it was then: nothing asked of it any more; listed again - a session resumed - it
        follows that start). (Reviewers 1 and 2 both: one way, for this machine and another host.)"""
        if self.instance.state not in ("running", "paused", "starting"):
            return
        gone = copy.copy(self.instance)  # (a copy: the Sessions page's own start is not changed)
        gone.state = "ended"
        self.instance = gone
        for pane in self.panes.values():
            widget = pane.widget()
            if hasattr(widget, "follow"):
                widget.follow(gone)
        self.show_instance()
        self.agents = [dataclasses.replace(a, state="ended") for a in self.agents]
        self.show_agents()
        self.heading.setText(title_text(gone) + " · " + tr("it no longer runs"))

    def show_why(self):
        """`sandbox-ai why NAME` of this window's start, from its host, in a window of its own."""
        from . import why_view
        name = self.instance.session if self.host == LOCAL and self.instance.session else self.instance.name
        why_view.show_why(self, self.sai, self.host, name, owner=self)

    def show_instance(self):
        instance = self.instance
        self.setWindowTitle(title_text(instance))
        mode = mode_of(instance) or tr("not known")
        from . import canary_pause
        state = canary_pause.title(instance, state_text(instance.state))
        cause = heading_cause(instance)
        self.heading.setText(title_text(instance) + (" · " + cause if cause else ""))
        self.why_button.setVisible(instance.state not in ("running", "paused", "starting"))
        cut = backend.cut_name(OA.record_of(instance).get("cut"))
        self.security_label.setText(tr("Mode: {mode} · {state}", mode=mode, state=state) +
                                    (" · " + tr("cut: {mode}", mode=cut) if cut else ""))
        running = instance.state in ("running", "paused")
        for widget in (self.cut_button,):
            set_enabled(widget, running, tr("It does not run."))
        resumable = instance.state in RESUMABLE and (instance.kind == "session" or instance.state == "paused")
        self.resume_button.setVisible(resumable)
        self.show_parts()
        self.questions_changed()

    def show_parts(self):
        """The line under the header: what runs for it, as the Sessions page read it (asked for when not read yet)."""
        from . import session_components as SC
        instance, page = self.instance, getattr(self.main, "sandboxes", None)
        label = getattr(self, "parts_label", None)
        if label is None:
            return
        if page is None or not hasattr(page, "components") or not SC.SessionComponents.has_components(instance):
            label.hide()
            return
        key = (self.host, instance.key)
        known = page.components.get(key)
        if known is None and key not in page.components_reading:
            page.read_components_of(self.host, instance)
        line = SC.summary((known or {}).get("data")) if known else None
        if line is None:
            label.hide()
            return
        text, warn = line
        label.setText(text)
        label.setProperty("role", "notice-warn" if warn else "secondary")
        label.style().polish(label)
        label.show()

    def folders(self):
        """This sandbox's folders: its workspace(s), else its project."""
        record = OA.record_of(self.instance)
        found = []
        listed = record.get("workspaces") if isinstance(record.get("workspaces"), list) else []
        for value in [record.get("workspace"), *listed]:
            path = value.get("path") or value.get("source") if isinstance(value, dict) else value
            if isinstance(path, str) and path.startswith("/") and path not in found:
                found.append(path)
        if not found and isinstance(self.instance.project, str) and self.instance.project.startswith("/"):
            found.append(self.instance.project)
        return found

    def attach_argv(self, entry):
        """(argv, why) of the terminal of ENTRY (an Agent): the lead's session attached, a start of the API's attach
        words, a helper's or member's own start attached; argv None and why there is none."""
        from .ui import attach_why_of
        host = entry.host
        try:
            if entry.attach:
                return (self.sai.command(*entry.attach) if host == LOCAL else
                        self.sai.host_terminal(host, *entry.attach)), None
            if entry.kind == "companion":
                return None, tr("It has no terminal of its own: give it a task below (its one-shot run in this "
                                "sandbox), or type it in the Shell pane.")
            start = self.instance if entry.kind == "lead" else \
                OA.find_start(getattr(self.main.sandboxes, "instances", {}) or {}, entry.name, host)
            if start is None:
                return None, tr("{name} is not listed in Sessions (yet).", name=printable(entry.name))
            why = attach_why_of(start)
            if why:
                return None, why
            if host != LOCAL:
                return self.sai.host_terminal(host, "attach", start.name), None
            if start.kind == "session":
                return self.sai.command("session", "attach", start.session), None
            return self.sai.command("attach", start.name), None
        except Exception as exc:  # noqa: BLE001 - no terminal then, and why
            return None, printable_text(str(exc))[:300]

    # -- the agents --

    def tick_agents(self):
        """The timer's read of the agents: not while the window is minimised or hidden, not of a start that does not
        run, and not of a sandbox-ai that has no `agents` yet (asked again after OA.TOO_OLD_AGAIN: its listing's
        stand-in is made anew meanwhile, without a command)."""
        if self.isMinimized() or not self.isVisible() or self.instance.state not in ("running", "paused",
                                                                                     "starting"):
            return
        if isinstance(self.agents_note, OA.OldNote) and time.monotonic() - self.agents_note.at < OA.TOO_OLD_AGAIN:
            if not self.agents_reading:
                instances = list((getattr(self.main.sandboxes, "instances", None) or {}).values())
                self.agents = OA.stand_in(self.instance, instances)
                self.show_agents()
            return
        self.read_agents()

    def read_agents(self):
        if self.agents_reading or self.closing or self.instance.state == "ended":
            return
        self.agents_reading = True
        instances = list((getattr(self.main.sandboxes, "instances", None) or {}).values())
        background(OA.read, self.sai, self.instance, instances, owner=self, timeout=90,
                   done=self.agents_read)

    def agents_read(self, result, error):
        self.agents_reading = False
        if not alive(self) or self.closing:
            return
        if error is not None:
            self.agents_note = tr("Its agents could not be read ({why}); shown: the agents sandbox-ai list names.",
                                  why=said_fix.inside(error, 200)) + said_fix.block_after(error)
            result = (OA.stand_in(self.instance, list(self.main.sandboxes.instances.values())), "stand-in",
                      self.agents_note)
        self.agents, self.agents_source, self.agents_note = result
        if self.instance.state == "ended":  # (it ended while they were read)
            self.agents = [dataclasses.replace(a, state="ended") for a in self.agents]
        self.show_agents()
        self.open_waiting()

    def open_waiting(self):
        """The kept layout's panes of agents that were not known when it was restored (an agent added live): opened
        now that they are, and put where the layout had them."""
        waiting, self.waiting_panes = self.waiting_panes, []
        made = [ident for ident in waiting if self.agent_entry(ident[len("agent:"):]) is not None]
        self.waiting_panes = [ident for ident in waiting if ident not in made]
        if not made:
            return
        self.restoring = True
        try:
            for ident in made:
                self.open_pane(ident, raise_it=False)
            if self.kept_state is not None:
                self.work.restoreState(self.kept_state)
            for ident in made:
                dock = self.panes.get(ident)
                if dock is not None and not dock.isVisible():
                    dock.show()
        finally:
            self.restoring = False

    def show_agents(self):
        shown = [(a.key, a.agent, a.kind, a.name, a.state) for a in self.agents]
        if shown != self.agents_shown:  # (made again only when it changed: a button with the focus keeps it)
            self.agents_shown = shown
            self.make_agent_buttons()
        for entry in self.agents:
            pane = self.panes.get(f"agent:{entry.key}")
            if pane is not None and isinstance(pane.widget(), AgentPane):
                pane.widget().show_entry(entry)
        self.show_agent_actions()

    def make_agent_buttons(self):
        while self.agent_list.count():
            item = self.agent_list.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for entry in self.agents:
            button = QPushButton(tr("{agent} ({kind})", agent=entry.agent,
                                    kind=tr(KIND_TITLES.get(entry.kind, entry.kind))))
            button.setObjectName(f"agent-{entry.key}")
            button.setToolTip(widgets.safe_tooltip(tr("Open its pane: its terminal and a task field ({name}, {state})",
                                                      name=printable(entry.name), state=printable(entry.state))))
            button.clicked.connect(lambda _=False, k=entry.key: self.open_pane(f"agent:{k}"))
            self.agent_list.addWidget(button)

    def show_agent_actions(self):
        self.agents_note_label.setText(self.agents_note or "")
        self.agents_note_label.setVisible(bool(self.agents_note))
        teams = self.teams()
        lead_session = self.instance.kind == "session" and self.instance.state == "running"
        set_enabled(self.team_button, lead_session and not teams,
                    tr("It leads a team already.") if teams else
                    self.not_running(tr("Only a running session can become a team.")))
        # (no team yet: a click makes it one - its own question - and then adds the member)
        set_enabled(self.member_button, bool(teams), tr("Make it a team first."),
                    fix=self.team_first if lead_session and not teams else None)
        members = [a for a in self.agents if a.kind == "member"]
        set_enabled(self.remove_member_button, bool(members), tr("Its team has no member besides the lead."))
        running = self.instance.state == "running"
        set_enabled(self.add_agent_button, running, self.not_running(tr("It does not run.")))
        removable = [a for a in self.agents if a.kind in ("companion", "helper")]
        set_enabled(self.remove_agent_button, running and bool(removable),
                    self.not_running(tr("It does not run.")) if not running else
                    tr("No companion or helper to take out."))
        takers = [a for a in self.agents if a.task in ("oneshot", "board") or a.kind == "lead"]
        set_enabled(self.broadcast_button, running and bool(takers), self.not_running(tr("It does not run.")))

    def not_running(self, text):
        """TEXT (this sandbox does not run, so something cannot act) with its fix where it is a kept start that is
        paused or stopped: asked once, resumed (a stopped one by the Sessions page's own Resume - its HOME's review,
        what its start lacks), and once it runs the action (live_fixes). Audit r3 A5: "It does not run." alone."""
        from . import live_fixes
        instance = self.instance
        if instance.kind != "session" and instance.state != "paused":
            return text
        if instance.state == "paused":
            return live_fixes.reason(text, self.host, instance.name)
        if instance.state != "stopped":
            return text
        return live_fixes.stopped_reason(text, instance.name, self.host, lambda: self.act("session", "resume"),
                                         lambda: self.instance.state == "running")

    def team_first(self):
        """Add member… without a team: the session is made a team (make_team: its name and its one question), and
        once it leads one the member is added - never "Make it a team first."."""
        from . import live_fixes
        self.make_team()
        live_fixes.wait_then(self, lambda: bool(self.teams()), self.member_button.click, seconds=60)

    def teams(self):
        record = OA.record_of(self.instance)
        return [t for t in record.get("teams") or [] if isinstance(t, str) and OA.TEAM.fullmatch(t)] \
            if isinstance(record.get("teams"), list) else []

    def agent_entry(self, key):
        return next((a for a in self.agents if a.key == key), None)

    def run_task(self, pane, text):
        """TEXT for the agent of PANE through sandbox-ai (operator_agents.task_words) in the background; its answer
        into the pane."""
        entry = pane.entry
        try:
            words, stdin = OA.task_words(entry, text)
        except ValueError as exc:
            pane.say(str(exc))
            return False
        pane.say("> " + text)
        applog.log("INFO", "operator", f"a task for {entry.agent} ({entry.kind}) in {printable(entry.name)}: "
                                       f"sandbox-ai {words[0]} {words[1] if len(words) > 1 else ''}")

        def done(result, error):
            if not alive(pane):
                return
            status, out, err = widgets.outcome(result, error)
            if entry.task == "board":
                pane.say(tr("Posted on the task board of team {team}.", team=entry.team) if status == 0 else
                         tr("Not posted: {why}", why=printable_text(err or out)[-600:]))
                return
            answer = OA.answer_text(entry.agent, out)
            pane.say(answer if status == 0 and answer else tr("No answer (exit status {status}): {why}",
                                                                status=status,
                                                                why=printable_text(err or out)[-600:]))
        background(lambda: self.sai.host_run(entry.host, *words, input=stdin, timeout=ANSWER_WAIT), owner=self,
                   timeout=ANSWER_WAIT + 30, done=done)
        return True

    def send_to_all(self):
        """The broadcast field's task to every agent that takes one (each its own way); their panes opened."""
        text = self.broadcast.text()
        if not text.strip():
            return 0
        takers = [entry for entry in self.agents if entry.task in ("terminal", "oneshot", "board")
                  and entry.state in ("running", "starting")]
        if not takers:
            return 0
        # The recipients said first (a task typed into a terminal runs there at once): nothing goes without a yes.
        if not widgets.confirm(self, tr("Send to all"), tr(
                "The task goes to these {count} agents: {list}", count=len(takers), list=", ".join(
                    tr("{agent} ({kind})", agent=e.agent, kind=tr(KIND_TITLES.get(e.kind, e.kind))) for e in takers))
                + "\n\n" + printable_text(text)[:600], tr("Send")):
            return 0
        sent = 0
        for entry in takers:
            dock = self.open_pane(f"agent:{entry.key}", raise_it=False)
            if dock is not None and dock.widget().send(text):
                sent += 1
        self.broadcast.clear()
        self.statusBar().showMessage(tr("The task went to {count} agents.", count=sent), 8000)
        return sent

    def add_agent(self):
        """Add agent…: with the live-agents API's answer (what each agent can now: join, only with a restart, or why
        not), the Sessions page's own dialog (agents_live_view.AddAgentDialog); a sandbox-ai without it, the window's
        (nothing says there what each agent can). Either way the choice goes through agent_chosen: the dry run and
        the question first, as on the Sessions page."""
        lead = next((a for a in self.agents if a.kind == "lead"), None)
        if self.agents_source == "api" and lead is not None and lead.can:
            from .agents_live_view import AddAgentDialog as LiveDialog
            dialog = LiveDialog(self, self.instance.name, {"can": lead.can, "agents": [
                {"agent": a.agent, "kind": a.kind} for a in self.agents]})
            dialog.accepted.connect(lambda: self.live_agent_chosen(dialog))
        else:
            dialog = AddAgentDialog(self, self.instance, [a.agent for a in self.agents
                                                          if a.kind in ("lead", "companion")])
            dialog.accepted.connect(lambda: self.agent_chosen(dialog.agent(), dialog.where()))
        widgets.show_modeless(dialog)
        return dialog

    def live_agent_chosen(self, dialog):
        """The Sessions page's dialog answered: a companion (now or only with a restart: agent_chosen's checks, its
        dry run, the restart offered) or a helper; an agent that can join neither way is said, nothing asked."""
        agent, how = dialog.value()
        if how == "restart" and agent not in dialog.restart:
            widgets.inform(self, tr("Add agent"), printable_text(dialog.why.get(agent) or "")[:600] or
                           tr("It cannot join this sandbox."), modal=False)
            return
        self.agent_chosen(agent, "helper" if how == "helper" else "here")

    def agent_chosen(self, agent, where):
        """Add AGENT: "here" (a companion live in this sandbox, after the image check: read in the background) or
        "helper"."""
        if where != "here":
            self.add_agent_now(agent, where, None)
            return
        instance = self.instance
        lead = next((a for a in self.agents if a.kind == "lead"), None)
        can = lead.can if lead is not None else None
        background(lambda: OA.companion_refusal(self.sai, instance, agent, can=can), owner=self, timeout=60,
                   done=lambda refusal, error: alive(self) and not self.closing and self.add_agent_now(
                       agent, where, refusal if error is None else None))

    def add_agent_now(self, agent, where, refusal):
        """AGENT added (REFUSAL: companion_refusal's answer for "here"), or why not, or the restart offered."""
        instance, title = self.instance, tr("Add agent")
        if where == "here":
            if refusal is not None and refusal[0] in ("image", "restart"):
                self.offer_restart(agent, refusal[1])
                return
            if refusal is not None:
                widgets.inform(self, title, refusal[1], modal=False)
                return

        def refused(error):  # (only a restart gives it: offered, as above)
            if where == "here" and getattr(error, "code", None) == "restart":
                self.offer_restart(agent, str(error))
                return True
            return False
        sai, host, name = self.sai, self.host, instance.name
        if where == "here":
            # Its dry run first: what it opens is said, then it joins on the human's yes (as on the Sessions page).
            # (The lambdas are handed to backend_call directly, so test_references sees they run in its thread.)
            self.backend_call(title, lambda: OA.add_companion(sai, host, name, agent, dry_run=True),
                              lambda plan: self.confirm_companion(agent, plan, refused), refused=refused)
            return
        from .agents_live_view import title as agent_title
        record = instance.record if isinstance(getattr(instance, "record", None), dict) else {}
        server = record.get("llm") if isinstance(record.get("llm"), str) else None
        # (a run with its own LLM server: the helper uses it - sandbox-ai agents add --helper, item 1 of 2026-11-28)
        text = tr("{agent} starts in a sandbox of its own on the same /work as a helper of {start}, on its LLM server "
                  "{server}: no login, no provider's host.", agent=agent_title(agent), start=printable(instance.name),
                  server=printable(server)) if server else tr(
                "{agent} starts in a sandbox of its own on the same /work as a helper of {start}: its own login "
                "and its provider's hosts there.", agent=agent_title(agent), start=printable(instance.name))
        if not widgets.ask_first(self, "agents-add", title, text, tr("Add")):
            return
        self.backend_call(title, lambda: OA.add_helper(sai, host, name, agent),
                          lambda answer: self.agent_added(agent, where, answer), refused=refused)

    def confirm_companion(self, agent, plan, refused):
        """The dry run of AGENT's live add said (the hosts it opens for the run): added only on the human's yes
        (ask_first "agents-add"); a dry run that says only a restart gives it offers that restart."""
        from .agents_live_view import title as agent_title
        instance, title = self.instance, tr("Add agent")
        if plan.get("would") == "restart":
            self.offer_restart(agent, printable_text(str(plan.get("error") or plan.get("message") or ""))[:600] or
                               tr("Only a restart gives it: the session started again with {agent} (the agent "
                                  "continues its conversation).", agent=agent))
            return
        opened = [printable(h) for h in plan.get("opened") or [] if isinstance(h, str)][:40] \
            if isinstance(plan.get("opened"), list) else []
        text = tr("{agent} joins {start} in its sandbox: the same rules, network, approvals and workspace. It signs "
                  "in in its own terminal (only a restart with it gives it your login, which a start writes back "
                  "when refreshed).", agent=agent_title(agent), start=printable(instance.name))
        if opened:
            text += " " + tr("For it, this run may reach: {hosts}.", hosts=", ".join(opened))
        if not widgets.ask_first(self, "agents-add", title, text, tr("Add")):
            return
        sai, host, name = self.sai, self.host, instance.name
        self.backend_call(title, lambda: OA.add_companion(sai, host, name, agent),
                          lambda answer: self.agent_added(agent, "here", answer), refused=refused)

    def offer_restart(self, agent, text):
        """Only a restart gives AGENT to this sandbox (its image lacks it, or it needs what a running sandbox cannot
        get): the session started again with it - `agents add NAME AGENT --restart` (or, a sandbox-ai without it,
        `resume NAME --restart --with AGENT`, the team image) in a terminal. A restart ends what runs in it: asked
        first, nothing done without the human's yes."""
        words = OA.restart_words(self.instance, agent, api=self.agents_source == "api")
        title = tr("Add agent")
        if words is None:
            widgets.inform(self, title, text + "\n\n" + tr("Only a kept start (a session) can be started again with "
                                                          "it."), modal=False)
            return False
        # The question follows the reason: the team image only where the image lacks the agent (not for Bubblewrap,
        # rule hooks or a read-only configuration, which a restart gives without another image).
        image = "image" in str(text)
        question = tr("Restart it now with the team image?") if image else tr(
            "Restart it now with {agent}? The agent continues its conversation.", agent=agent)
        if not widgets.ask_first(self, "start-restart", title, text + "\n\n" + question,
                                 tr("Restart with the team image") if image else tr("Restart with it")):
            return False
        argv = self.sai.command(*words) if self.host == LOCAL else self.sai.host_terminal(self.host, *words)
        applog.log("INFO", "operator", f"{printable(self.instance.name)}: restarted for {agent} (sandbox-ai "
                                       f"{words[0]} ... --restart)")
        # The team image it needs is built first where the host lacks it (team_build: asked, the same tab).
        from . import team_build
        team_build.restart(self, self.sai, self.host, self.instance.name, [OA.agent_of(agent)], argv,
                           lambda argv: self.main.in_terminal(argv, tr("{name}: restart with {agent}", name=printable(
                               self.instance.name), agent=agent)), lead=self.instance.agent or None)
        return True

    def remove_agent(self):
        """Remove agent…: a companion added while it runs, or a helper, taken out again (`agents remove`)."""
        removable = [a for a in self.agents if a.kind in ("companion", "helper")]
        if not removable:
            return
        names = [f"{a.agent} ({tr(KIND_TITLES[a.kind])})" for a in removable]
        chosen = widgets.choose(self, tr("Remove agent"), tr("Which agent goes? The lead and the others go on."),
                                [(name, name) for name in names], destructive=tuple(names))
        if chosen not in names:
            return
        entry = removable[names.index(chosen)]
        sai, host, name = self.sai, self.host, self.instance.name
        self.backend_call(tr("Remove agent"), lambda: OA.remove_helper(sai, host, name, entry.agent)
                          if entry.kind == "helper" else OA.remove_companion(sai, host, name, entry.agent),
                          lambda answer: (self.close_pane(f"agent:{entry.key}"), self.read_agents(),
                                          self.main.sandboxes.refresh_soon(again=True)))

    def agent_added(self, agent, where, answer):
        message = answer.get("message") if isinstance(answer.get("message"), str) else None
        self.statusBar().showMessage(" ".join(printable_text(message).split()) if message else (  # (one line)
            tr("{agent} works in this sandbox now.", agent=agent) if where == "here" else
            tr("{agent} helps as a helper now (its own sandbox).", agent=agent)), 10000)
        self.read_agents()
        self.main.sandboxes.refresh_soon(again=True)

    def backend_call(self, title, call, then, refused=None):
        """CALL (an operator_agents call) in the background; a refusal or "update it" said (unless REFUSED(error)
        took it), else THEN(answer)."""
        def done(answer, error):
            if not alive(self):
                return
            if isinstance(error, OA.Refused) and refused is not None and refused(error):
                return
            if error is not None:
                text = str(error) if isinstance(error, (OA.TooOld, OA.Refused, ValueError)) else \
                    printable_text(str(error))[:600]
                applog.log("WARNING", "operator", f"{title}: {applog.redact(text)}")
                widgets.inform(self, title, text, warning=True, modal=False)
                return
            then(answer if isinstance(answer, dict) else {})
        background(call, owner=self, work=True, timeout=650, done=done)

    def make_team(self):
        name, ok = widgets_ask_name(self, tr("Make it a team"), tr(
            "The team's name (empty: the session's own): 1-20 of a-z, 0-9, '_' and '-'. The session leads it; the "
            "task board is attached to it now."), default="")
        if not ok:
            return
        if not widgets.ask_first(self, "team-from-session", tr("Make it a team"), tr(
                "{start} leads a new team now, without a restart: its task board is attached to it. Add members "
                "afterwards (Agents › Add member…).", start=printable(self.instance.name)), tr("Make it a team")):
            return
        self.backend_call(tr("Make it a team"), lambda: OA.make_team(self.sai, self.host, self.instance.name,
                                                                     name or None), self.team_made)

    def team_made(self, answer):
        """The session leads a team now: what to tell its lead (the answer's "prompt") is put into the lead's task
        field - sent only when the human presses Return (nothing is typed into its terminal by itself)."""
        self.statusBar().showMessage(tr("It leads a team now."), 10000)
        prompt = answer.get("prompt") if isinstance(answer.get("prompt"), str) else ""
        dock = self.open_pane("agent:lead") if prompt.strip() else None
        if dock is not None and isinstance(dock.widget(), AgentPane):
            dock.widget().task.setText(printable(" ".join(prompt.split()))[:2000])
            self.statusBar().showMessage(tr("It leads a team now. What to tell its lead is in its task field: Enter "
                                            "sends it."), 15000)
        self.main.sandboxes.refresh_soon(again=True)
        self.read_agents()

    def add_member(self):
        teams = self.teams()
        if not teams:
            return
        dialog = AddAgentDialog(self, self.instance, [], member=True)
        # (its dry run first: the member's session and notes said, then it is started on the human's yes)
        dialog.accepted.connect(lambda: self.member_chosen(teams[0], dialog.agent()))
        widgets.show_modeless(dialog)
        return dialog

    def member_chosen(self, team, agent):
        title = tr("Add member")
        self.backend_call(title, lambda: OA.add_member(self.sai, self.host, team, agent, dry_run=True),
                          lambda plan: self.confirm_member(team, agent, plan))

    def confirm_member(self, team, agent, plan):
        """The dry run of a member said (its session, its notes, a login missing): started only on the human's yes
        (ask_first "team-member-add"), as on the Sessions page."""
        from .agents_live_view import member_question
        title = tr("Add member")
        text, details = member_question(agent, team, plan)
        if not widgets.ask_first(self, "team-member-add", title, text, tr("Add"), details=details):
            return
        self.backend_call(title, lambda: OA.add_member(self.sai, self.host, team, agent),
                          lambda answer: (self.statusBar().showMessage(tr("{agent} is a member of team {team} now.",
                                                                          agent=agent, team=team), 10000),
                                          self.main.sandboxes.refresh_soon(again=True), self.read_agents()))

    def remove_member(self, entry=None, found=None):
        """Remove member…: the member chosen stops and leaves its team, asked first with what it got during its run
        that the project file lacks (FOUND, stop_keep.read_lists, read first in the background; saved before it
        stops)."""
        if entry is None:
            members = [a for a in self.agents if a.kind == "member" and a.team]
            if not members:
                return
            names = [f"{a.agent}: {a.name}" for a in members]
            chosen = widgets.choose(self, tr("Remove member"), tr("Which member stops? The others go on."),
                                    [(name, name) for name in names], destructive=tuple(names))
            if chosen not in names:
                return
            entry = members[names.index(chosen)]
        if found is None:
            stop_keep.with_lists(self, self.sai, [(self.host, entry.name)],
                                 lambda lists: self.remove_member(entry, lists), runner=background)
            return
        from .agents_live_view import title as agent_title
        answer = widgets.ask_first(self, "team-member-remove", tr("Remove member"), tr(
            "{agent} stops and leaves team {team}.", agent=agent_title(entry.agent), team=printable(entry.team)),
            tr("Remove"), keep=found)
        if not answer:
            return
        key = (self.host, entry.name)

        def leaving():  # (its thread) what it got, saved first
            stop_keep.save_first(self.sai, answer, found, key)
            return OA.remove_member(self.sai, self.host, entry.team, entry.name, no_keep=key in found)
        self.backend_call(tr("Remove member"), leaving,
                          lambda answer_: (stop_keep.said(self), self.close_pane(f"agent:{entry.key}"),
                                           self.main.sandboxes.refresh_soon(again=True), self.read_agents()))

    # -- the questions, safeguards and notices of this sandbox --

    def questions_changed(self, _count=None, new=None):
        page = vars(self.main).get("approvals")
        if page is None:
            return
        names, host = run_names(self.instance), self.host
        mine = [key for key in page.open_keys() if key[0] == host and key[1] in names]
        if self.shown_questions != len(mine):  # (said every second: restyled only when the count changed)
            if isinstance(self.shown_questions, int) and len(mine) < self.shown_questions:
                # one was answered - here or anywhere else -: what the sandbox may reach follows it (r3 L3)
                network = self.panes.get("network")
                if network is not None and alive(network.widget()):
                    network.widget().refresh()
            self.shown_questions = len(mine)
            self.questions_label.setText(tr("{count} questions", count=len(mine)) if len(mine) > 1 else
                                         tr("1 question") if mine else tr("No question"))
            self.questions_label.setProperty("role", "danger" if mine else None)
            self.questions_label.style().unpolish(self.questions_label)
            self.questions_label.style().polish(self.questions_label)
            self.approvals_button.setText(tr("Open questions ({count})", count=len(mine)) if mine else
                                          tr("Open questions"))
        pane = self.panes.get("approvals")
        if pane is not None:
            pane.widget().show_questions()
        # (NEW names a run only, not its host: one of this sandbox's questions, as MINE has them)
        fresh = [entry for entry in new or [] if entry and any(key[1] == entry[0] for key in mine)]
        if fresh:
            self.statusBar().showMessage(
                (tr("This sandbox asks: {count} new questions", count=len(fresh)) if len(fresh) > 1 else
                 tr("This sandbox asks: a new question")) + "  " +
                tr("({keys} goes to them)", keys=key_text(question_keys())), 15000)
            if pane is None and self.isVisible() and not getattr(self, "approvals_closed", False):
                # (in sight at once, below the others - never a tab over a pane, never taking the keyboard) - once:
                # it stays while none waits, and closed by the human it is not pushed in again (it moved the panes
                # at every question; user 2026-11-28) - the strip's count, this line and its key say it
                self.open_pane("approvals", raise_it=False, area=Qt.DockWidgetArea.BottomDockWidgetArea, beside=False)

    def safeguards_arrived(self, records):
        from .safeguards_view import kind_title
        if self.host != LOCAL:
            return  # (the app reads this machine's safeguard records only: none is of a sandbox of another host)
        names = run_names(self.instance)
        for record in records or []:
            if not isinstance(record, dict) or record.get("run") not in names:
                continue
            line = f"{str(record.get('time') or '')[11:19]} {kind_title(record.get('kind'))}: " \
                   f"{printable(record.get('what') or '')}"
            self.alarms.appendPlainText(line[:300])
            self.statusBar().showMessage(line[:200], 15000)

    def notice(self, level, title, text):
        """A notification of the app about this sandbox, said in this window too (its status line)."""
        self.statusBar().showMessage(f"{printable(title)}: {printable(text)}"[:300], 15000)

    # -- the panes --

    def make_pane(self, ident):
        """(title, widget) of the pane IDENT, or None (an agent no longer there)."""
        if ident.startswith("agent:"):
            entry = self.agent_entry(ident[len("agent:"):])
            if entry is None:
                return None
            pane = AgentPane(self, entry)
            return pane.title(), pane
        if ident == "shell":
            title = tr("Shell")
            if self.instance.state != "running":
                return title, plain_label(tr("Only while it runs."), role="secondary")
            older = None
            if self.host != LOCAL:
                with contextlib.suppress(Exception):  # (its kept status only, no SSH; not known: tried)
                    older = self.sai.module("hosts").older_than(self.host, (0, 1, 97))
            if older:
                return title, plain_label(tr("The sandbox-ai on {host} is {version}: sandbox-ai shell needs 0.1.97 or "
                                             "later. Update it first (Hosts › Update sandbox-ai, or sandbox-ai "
                                             "hosts update {host}).", host=printable(self.host), version=printable(older)),
                                          role="secondary")
            try:
                argv = (self.sai.command("shell", self.instance.name) if self.host == LOCAL else
                        self.sai.host_terminal(self.host, "shell", self.instance.name))
            except Exception as exc:  # noqa: BLE001 - said in the pane
                return title, plain_label(printable_text(str(exc))[:300], role="secondary")
            return title, TerminalPane(self, argv, tr("shell: {name}", name=printable(self.instance.name)))
        makers = {"browser": BrowserPane, "files": FilesPane, "network": NetworkPane, "blocked": BlockedPane,
                  "approvals": ApprovalsPane, "connections": ConnectionsPane, "monitor": MonitorPane}
        if ident not in makers:
            return None
        return tr(PANE_TITLES[ident]), makers[ident](self)

    def open_pane(self, ident, raise_it=True, area=Qt.DockWidgetArea.RightDockWidgetArea, beside=True):
        """The pane IDENT shown (made when it is not there): returned, or None. RAISE_IT: in front, with the keyboard.
        A new one goes beside the last one as a tab (BESIDE), else into AREA of its own."""
        dock = self.panes.get(ident)
        if dock is None:
            made = self.make_pane(ident)
            if made is None:
                return None
            dock = PaneDock(ident, made[0], made[1], self.work)
            dock.closed.connect(self.pane_closed)
            dock.dockLocationChanged.connect(lambda *_: self.save_soon())
            dock.topLevelChanged.connect(lambda floating, d=dock: floating and self.main.settle_floating(d))
            self.panes[ident] = dock
            others = [d for d in self.panes.values() if d is not dock and not d.isFloating() and d.isVisible()]
            self.work.addDockWidget(area, dock)
            if others and beside:  # (beside the last one, as a tab: dragged out to split)
                self.work.tabifyDockWidget(others[-1], dock)
        dock.show()
        if raise_it:
            dock.raise_()
            self.give_focus(dock)
        self.save_soon()
        return dock

    # -- the keyboard: from pane to pane, to the questions, the agent's terminal at first --

    def give_focus(self, dock):
        """The keyboard in pane DOCK: its terminal, its list, its task field - what its focus_target says, else its
        first field that takes it."""
        widget = dock.widget()
        target = widget.focus_target() if hasattr(widget, "focus_target") else None
        if target is None and isinstance(widget, TerminalPane):
            if widget.focus_terminal():
                return
        if target is None:
            target = next((w for w in widget.findChildren(QWidget) if w.isVisible() and w.isEnabled() and
                           w.focusPolicy() & Qt.FocusPolicy.TabFocus), widget)
        if hasattr(target, "focus_terminal"):
            target.focus_terminal()
        else:
            target.setFocus(Qt.FocusReason.OtherFocusReason)

    def focus_pane(self, ident):
        """Pane IDENT opened (or shown), in front, with the keyboard."""
        dock = self.open_pane(ident, raise_it=False)
        if dock is None:
            return None
        window = dock.window()  # (this window, or the pane floated as a window of its own)
        if QApplication.activeWindow() is not window:  # (from a floated pane, or to one: that window has the keys)
            window.raise_()
            window.activateWindow()
        dock.raise_()
        self.give_focus(dock)
        return dock

    def pane_of(self, widget):
        """The pane (its ident) WIDGET is in, or None."""
        while widget is not None:
            if isinstance(widget, PaneDock) and self.panes.get(widget.ident) is widget:
                return widget.ident
            widget = widget.parentWidget()
        return None

    def cycle(self, step):
        """Ctrl+Tab (STEP 1) and Ctrl+Shift+Tab (-1): the keyboard in the next (previous) pane, raised when it is a
        tab behind another; from outside the panes the first (last) one."""
        idents = [i for i, d in self.panes.items() if alive(d)]
        if not idents:
            return None
        now = self.pane_of(QApplication.focusWidget())
        index = (idents.index(now) + step) % len(idents) if now in idents else (0 if step > 0 else -1)
        return self.focus_pane(idents[index])

    def go_to_questions(self):
        """Its questions' key (and the strip's button): the Approvals pane in sight, its list with the keyboard -
        Return allows once, Delete denies, Ctrl+Shift+... the rest; when none waits any more, the keyboard goes back
        to where it was."""
        before = QApplication.focusWidget()
        dock = self.focus_pane("approvals")
        if dock is None:
            return None
        pane = dock.widget()
        if before is not None and alive(before) and self.pane_of(before) != "approvals" and \
                (before is self or self.isAncestorOf(before)) and before is not self.questions_label:
            pane.back_to = before
        elif pane.back_to is None:
            lead = self.panes.get("agent:lead")
            pane.back_to = lead.widget().focus_target() if lead is not None else None
        return dock

    def show_help(self):
        return self.main.show_help("app-operator")

    def terminal_made(self, pane):
        """A pane's terminal is there: the lead's takes the keyboard at once the first time (the window just opened,
        nothing else chosen yet)."""
        if not self.first_keys:
            return
        lead = self.panes.get("agent:lead")
        if lead is None or not isinstance(lead.widget(), AgentPane) or lead.widget().terminal is not pane:
            return
        self.first_keys = False

        def give():  # (once it is shown: a widget just put in a layout is shown by the next pass of the loop)
            if not alive(self) or not alive(pane):
                return
            focus = QApplication.focusWidget()
            if focus is None or focus is self or (self.isAncestorOf(focus) and self.pane_of(focus) is None and
                                                  not isinstance(focus, (QLineEdit, QPlainTextEdit))):
                pane.focus_terminal()
        QTimer.singleShot(0, give)

    def make_keys(self):
        """The window's own keys (window-wide; Qt lets them work in its floated panes too - tool windows of it):
        Ctrl+Tab and Ctrl+Shift+Tab from pane to
        pane, the questions' key to its questions, F1 (and Shift+F1, the main window's Help key) its Help section -
        its tour starts there."""
        self.question_key = question_keys()
        keys = (
            ("Ctrl+Tab", lambda: self.cycle(1)), ("Ctrl+Shift+Tab", lambda: self.cycle(-1)),
            ("Ctrl+Backtab", lambda: self.cycle(-1)), (self.question_key, self.go_to_questions),
            (bar_keys(), self.toggle_bar), ("F1", self.show_help), ("Shift+F1", self.show_help))
        self.keys = []
        for sequence, slot in keys:
            key = QShortcut(QKeySequence(sequence), self)
            key.activated.connect(slot)
            self.keys.append(key)

    def close_pane(self, ident):
        dock = self.panes.get(ident)
        if dock is not None:
            dock.close()

    def pane_closed(self, ident):
        self.panes.pop(ident, None)
        if ident == "approvals":
            self.approvals_closed = True  # (a new question does not push it in again: questions_changed)
        self.save_soon()

    def apply_layout(self, key):
        """A ready layout (LAYOUTS): its panes made, the others closed, arranged."""
        self.waiting_panes, self.kept_state = [], None  # (chosen now: what was kept is not put back later)
        lead = "agent:lead"
        agents = [f"agent:{a.key}" for a in self.agents]
        wanted = {"agent-shell": [lead, "shell"], "agent-browser": [lead, "browser"],
                  "analysis": [lead, "files", "network"], "team": agents or [lead]}[key]
        for ident in [i for i in self.panes if i not in wanted]:
            self.close_pane(ident)
        docks = [d for d in (self.open_pane(ident, raise_it=False) for ident in wanted) if d is not None]
        if not docks:
            return []
        first = docks[0]
        for dock in docks:
            dock.setFloating(False)
            self.work.removeDockWidget(dock)
        self.work.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, first)
        first.show()
        if key == "analysis" and len(docks) == 3:
            self.work.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, docks[1])
            self.work.splitDockWidget(docks[1], docks[2], Qt.Orientation.Vertical)
        elif key == "team" and len(docks) > 2:
            columns = (len(docks) + 1) // 2
            tops = [first, *docks[1:columns]]
            for before, dock in zip(tops, tops[1:]):
                self.work.splitDockWidget(before, dock, Qt.Orientation.Horizontal)
            for top, dock in zip(tops, docks[columns:]):
                self.work.splitDockWidget(top, dock, Qt.Orientation.Vertical)
        else:
            for before, dock in zip(docks, docks[1:]):
                self.work.splitDockWidget(before, dock, Qt.Orientation.Horizontal)
        for dock in docks:
            dock.show()
        self.save_soon()
        applog.log("INFO", "operator", f"{printable(self.instance.name)}: layout {key}")
        return docks

    # -- the layout kept per sandbox --

    def save_soon(self):
        if not self.closing and not getattr(self, "restoring", False):
            self.save_timer.start()

    def save_layout(self):
        state = getattr(self.main, "state", None)
        if state is None:
            return
        kept = state.section(STATE_KEY)
        kept.pop(self.key, None)  # (put back last: the newest)
        kept[self.key] = {"panes": [ident for ident, dock in self.panes.items() if alive(dock)] + [
                              ident for ident in self.waiting_panes if ident not in self.panes],
                          "state": bytes(self.work.saveState().toBase64()).decode(),
                          "geometry": bytes(self.saveGeometry().toBase64()).decode(),
                          "open": {key: section.header.isChecked() for key, section in self.sections.items()},
                          "bar": self.bar_shown()}
        for old in list(kept)[:-STATE_KEPT]:
            kept.pop(old, None)
        state.schedule()  # (the section changed in place: set() would find it the same and write nothing)

    def restore_layout(self):
        """The panes and their places as this sandbox's window left them; else Agent + Shell."""
        state = getattr(self.main, "state", None)
        saved = (state.section(STATE_KEY).get(self.key) if state is not None else None) or {}
        saved = saved if isinstance(saved, dict) else {}
        panes = list(dict.fromkeys(p for p in saved.get("panes") if isinstance(p, str))) \
            if isinstance(saved.get("panes"), list) else []
        opened = saved.get("open") if isinstance(saved.get("open"), dict) else {}
        self.restoring = True
        try:
            for key, section in self.sections.items():  # (the left bar's sections folded as they were left)
                if isinstance(opened.get(key), bool):
                    section.header.setChecked(opened[key])
            if saved.get("bar") is False:  # (the whole left bar folded away, as it was left)
                self.bar.hide()
                self.bar_button.setChecked(False)
            for ident in panes:
                if self.open_pane(ident, raise_it=False) is None and ident.startswith("agent:") and \
                        len(self.waiting_panes) < WAITING_KEPT:
                    self.waiting_panes.append(ident)  # (an agent not known yet: opened once it is - open_waiting)
            if not self.panes:  # (none kept, or none of them is there yet or any more: an agent gone or not read
                # yet, a kind of another version) - the first layout; an agent's pane still waits for it (reviewer
                # 1: an agent added live comes back), put next to the others then, as the layout no longer has it
                waiting = self.waiting_panes
                self.apply_layout("agent-shell")
                self.waiting_panes = waiting
                return
            text = saved.get("state")
            if isinstance(text, str) and len(text) < STATE_LIMIT:
                self.kept_state = QByteArray.fromBase64(text.encode())
                self.work.restoreState(self.kept_state)
            for ident in panes:  # (a state that hid one of them: it was kept open, it is shown)
                dock = self.panes.get(ident) or self.open_pane(ident, raise_it=False)
                if dock is not None and not dock.isVisible():
                    dock.show()
            geometry = saved.get("geometry")
            if isinstance(geometry, str) and len(geometry) < STATE_LIMIT and \
                    self.restoreGeometry(QByteArray.fromBase64(geometry.encode())):
                self.placed = True
        finally:
            self.restoring = False

    # -- showing and closing --

    def show_now(self):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        self.agents_timer.start()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if not event.spontaneous() and not self.placed:
            self.placed = True
            # The place to be for this sandbox: as large as the rule of every extra window lets it (most of its
            # screen, on a laptop's all of it), centred.
            limit = widgets.screen_limit(self)
            if limit is not None:
                self.resize(max(self.width(), limit[0]), max(self.height(), limit[1]))
            widgets.window_rule(self)

    def closeEvent(self, event):  # noqa: N802
        """Closing the window never stops the sandbox: its terminals are detached, its layout kept. A pane that holds
        it (its file manager's editor with changes not saved, a copy running) asks first."""
        if not self.quitting and not self.closing:
            for dock in list(self.panes.values()):
                may = getattr(dock.widget(), "may_close", None)
                if callable(may) and not may():
                    event.ignore()
                    return
        self.save_layout()
        self.closing = True
        self.agents_timer.stop()
        for dock in list(self.panes.values()):
            widget = dock.widget()
            close = getattr(widget, "close_pane", None) or getattr(widget, "close_terminal", None)
            if callable(close):
                close()
        _windows.pop(self.key, None)
        applog.log("INFO", "operator", f"operator window of {printable(self.instance.name)} closed (the sandbox goes "
                                       "on)")
        super().closeEvent(event)


def key_text(keys):
    """KEYS ("Alt+Q") as this platform writes them (macOS: its symbols)."""
    return QKeySequence(keys).toString(QKeySequence.SequenceFormat.NativeText)


def widgets_ask_name(parent, title, text, default=""):
    """(name, ok) of a short name asked for (Qt's input dialog: the app's rule sizes it)."""
    from PySide6.QtWidgets import QInputDialog
    name, ok = QInputDialog.getText(parent, title, widgets.shown_as_text(text), QLineEdit.EchoMode.Normal, default)
    return name.strip(), ok


class AddAgentDialog(QDialog):
    """Add agent…: which agent, and where - in this sandbox (a companion, live: the same container, workspace, rules,
    proxy and approvals; the agent must be in the image, else the restart with the team image is offered) or as a
    helper in a sandbox of its own. MEMBER: a team member (its own sandbox on the team's workspace) instead."""

    def __init__(self, parent, instance, present, member=False):
        super().__init__(parent)
        self.setWindowTitle(tr("Add member to the team") if member else tr("Add agent to {name}",
                                                                           name=printable(instance.name)))
        self.member = member
        layout = QVBoxLayout(self)
        layout.addWidget(widgets.explanation(tr("A member works in a sandbox of its own on the team's workspace and "
                                                "takes its tasks from the team's task board.") if member else
                                             tr("The agent gets its own login as --with gives it, telemetry off, and "
                                                "the sandbox's rules.")))
        form = QFormLayout()
        self.agents = QComboBox()
        for agent in OA.AGENTS:
            if agent not in present:
                self.agents.addItem(agent, agent)
        form.addRow(tr("Agent"), self.agents)
        layout.addLayout(form)
        self.here = QRadioButton(tr("In this sandbox (live): the same container, workspace, network rules, proxy and "
                                    "approvals"))
        self.helper = QRadioButton(tr("As a helper in a sandbox of its own: the lead asks it (its MCP tool ask)"))
        self.here.setChecked(True)
        for button in (self.here, self.helper):
            layout.addWidget(button)
            button.setVisible(not member)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Add member") if member else tr("Add agent"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def agent(self):
        return self.agents.currentData()

    def where(self):
        return "member" if self.member else "here" if self.here.isChecked() else "helper"


def open_target(main, target, wait_ms=30000):
    """`sandbox-ai-app --operator NAME[@HOST]`: the operator window of that start - once the Sessions page has read it
    (it reads in the background; another host once it was asked), within WAIT_MS; else said why. True when found
    at once."""
    try:
        name, host = OA.parse_target(target)
    except ValueError as exc:
        widgets.inform(main, tr("Operator mode"), str(exc), warning=True, modal=False)
        return False
    page = main.sandboxes
    # (through the main window's open_operator when it has one: why_not's checks - an ended start has no window)
    opener = getattr(main, "open_operator", None) or (lambda start: open_for(main, start))
    found = OA.find_start(page.instances, name, host)
    if found is not None:
        opener(found)
        return True
    if host != LOCAL and hasattr(page, "refresh_remote"):
        page.refresh_remote([host])
    waited = {"done": False}

    def look(instances=None):
        if waited["done"]:
            return
        start = OA.find_start(page.instances, name, host)
        if start is not None:
            waited["done"] = True
            with contextlib.suppress(RuntimeError, TypeError):
                page.updated.disconnect(look)
            opener(start)

    def give_up():
        if waited["done"]:
            return
        waited["done"] = True
        with contextlib.suppress(RuntimeError, TypeError):
            page.updated.disconnect(look)
        widgets.inform(main, tr("Operator mode"), tr("{target} is not among the starts of Sessions.",
                                                     target=printable(target)), warning=True, modal=False)
    page.updated.connect(look)
    QTimer.singleShot(wait_ms, give_up)
    return False
