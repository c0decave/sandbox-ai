"""The SSH sessions of the running sandboxes that have an SSH proxy (a key of mode proxy: `sandbox-ai ssh-keys`), on the Sessions
page: every shell, command, SFTP and scp transfer and forward the agent's ssh made, live and ended - with Watch (a terminal tab
of the app that shows the session from its start and then live: `sandbox-ai ssh-keys watch`), Watch and type (the same, what
you type goes into the session, marked as yours in the recording), Type… (one line into the session), End session…, and Replay
(a terminal tab that plays the recording: `sandbox-ai ssh-keys replay`). The terminal tabs are the app's own xterm.js ones: the
command line does the playing and the typing, in a terminal. The sandboxes of the hosts that have running starts are listed
with them (asked over SSH), named with their host: Watch and Replay run there in a terminal tab, Type… and End session… go there. Read in the background after each look of the Sessions page; the box is
shown only while a running sandbox has a proxy, and Replay a recording… plays a .cast file of an ended run."""
from __future__ import annotations

from PySide6.QtWidgets import QFileDialog, QGroupBox, QInputDialog, QLineEdit, QPushButton, QVBoxLayout

from . import applog, l10n, widgets
from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import ask_first, background, flow, inform, plain_label, safe_tooltip, set_enabled, warn

MAX_ROWS = 8  # rows the list shows before it scrolls
KIND_TITLES = {"shell": N_("shell"), "exec": N_("command"), "sftp": N_("SFTP"), "scp": N_("scp"), "forward": N_("forward")}


def clock(value):
    """The time of VALUE (seconds since the epoch) with its seconds, as the language writes it, or "-"."""
    return l10n.clock(value, seconds=True) or "-" if isinstance(value, (int, float)) else "-"


def kind_text(row):
    """The kind of a session in words (shell, command, SFTP, scp, forward)."""
    kind = row.get("kind")
    return tr(KIND_TITLES[kind]) if kind in KIND_TITLES else printable(kind or "")


def state_of(row):
    """What a session's State cell says: "live", or how it ended."""
    if row.get("live"):
        return tr("live")
    reason = row.get("reason")
    return tr("ended: {reason}", reason=printable(reason)) if isinstance(reason, str) and reason else tr("ended")


def recorded(row):
    """Whether the session has a recording to replay (a shell or a command)."""
    return isinstance(row.get("recording"), str) and bool(row["recording"])


def host_of(row):
    """The host a session's sandbox runs on ("local": this machine)."""
    host = row.get("host")
    return host if isinstance(host, str) and host else "local"


def key_of(row):
    return ("" if host_of(row) == "local" else f"{host_of(row)}:") + f"{row.get('run')}:{row.get('id')}"


def run_text(row):
    """The run of a session as the list names it: its name, with its host for a sandbox of another host."""
    name = printable(row.get("name") or row.get("run"))
    return name if host_of(row) == "local" else f"{name} ({printable(host_of(row))})"


def terminal_argv(sai, row, *words):
    """`sandbox-ai ssh-keys WORDS` in a terminal where the session's sandbox runs (over SSH for a host's)."""
    if host_of(row) == "local":
        return sai.command("ssh-keys", *words)
    return sai.host_terminal(host_of(row), "ssh-keys", *words)


def watch_argv(sai, row, type_into=False):
    """The command line of Watch: `sandbox-ai ssh-keys watch RUN SESSION [--type]`."""
    return terminal_argv(sai, row, "watch", str(row["run"]), str(row["id"]), *(["--type"] if type_into else []))


def replay_argv(sai, row):
    """The command line of Replay: `sandbox-ai ssh-keys replay RUN SESSION`."""
    return terminal_argv(sai, row, "replay", str(row["run"]), str(row["id"]))


class SshSessionsBox(QGroupBox):
    """The SSH sessions, read in the background; SHOWN says when the box should be visible (a proxy runs)."""

    def __init__(self, sai, in_terminal, hosts=lambda: []):
        super().__init__(tr("SSH sessions"))
        self.sai, self.in_terminal, self.hosts = sai, in_terminal, hosts   # HOSTS(): the hosts that have running starts
        self.rows, self.reading, self.read_again, self.error = [], None, False, None
        layout = QVBoxLayout(self)
        self.empty = plain_label(tr("No SSH session of a running sandbox."), role="secondary")
        self.empty.setToolTip(tr("No SSH session of a running sandbox. A start with an SSH key of mode proxy records "
                                 "every ssh, scp, sftp and git session of the agent here."))
        layout.addWidget(self.empty)
        self.table = widgets.table([tr("Run"), tr("Session"), tr("Kind"), tr("Target"), tr("What"), tr("Started"),
                                    tr("State"), tr("In"), tr("Out")], stretch=4, numeric=(7, 8), compact=(1, 2, 5, 6))
        self.table.setAccessibleName(tr("SSH sessions"))
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.itemDoubleClicked.connect(lambda _item: self.watch())
        layout.addWidget(self.table)
        self.buttons = {}
        for key, text, tip, slot in (
                ("watch", tr("Watch"), tr("The selected session in a terminal tab: what it shows from its start, then live "
                                          "(sandbox-ai ssh-keys watch)"), self.watch),
                ("type", tr("Watch and type"), tr("The same, and what you type goes into the session, marked as yours in the "
                                                  "recording (Ctrl-] leaves)"), lambda: self.watch(True)),
                ("line", tr("Type…"), tr("One line into the selected live session (sandbox-ai ssh-keys inject), marked as "
                                         "yours in the recording"), self.type_line),
                ("end", tr("End session…"), tr("End the selected live session at once: the agent's ssh connection closes "
                                               "(sandbox-ai ssh-keys kill)"), self.end),
                ("replay", tr("Replay"), tr("The recording of the selected shell or command in a terminal tab "
                                            "(sandbox-ai ssh-keys replay)"), self.replay),
                ("file", tr("Replay a recording…"), tr("Play a .cast file (asciicast v2) of an SSH session, also of an ended "
                                                       "run"), self.replay_file)):
            button = QPushButton(text)
            button.setToolTip(safe_tooltip(tip))
            button.setAccessibleName(text.rstrip("…"))
            button.clicked.connect(lambda _=False, s=slot, t=text.rstrip("…"): self.guarded(s, t))
            self.buttons[key] = button
        self.buttons["end"].setProperty("role", "danger")
        layout.addWidget(flow(*self.buttons.values()))
        self.status = plain_label(role="secondary")
        self.status.setAccessibleName(tr("What the SSH sessions do now"))
        self.status.setVisible(False)
        layout.addWidget(self.status)
        # A right click on a session: the buttons' commands, enabled as they are (a disabled one with its reason).
        widgets.list_menu(self.table, lambda: list(self.buttons.values()))
        self.show_rows()

    # -- reading --

    def refresh(self):
        """Read the sessions in a thread, one read at a time (another once it is done when asked meanwhile)."""
        if not getattr(self.sai, "ssh_proxy_supported", lambda: False)():
            return
        if self.reading is not None:
            self.read_again = True
            return
        self.read_again = False
        self.reading = background(self.read, list(self.hosts()), timeout=60, owner=self, done=self.read_done)

    def read(self, hosts):
        """This machine's sessions and those of HOSTS' sandboxes (each asked over SSH; one that does not answer is left
        out and logged: the others stay listed)."""
        rows = list(self.sai.ssh_sessions())
        for host in hosts:
            try:
                rows += self.sai.ssh_sessions(host)
            except Exception as exc:  # noqa: BLE001 - that host's sessions are not listed this time
                applog.swallowed("ssh-sessions", f"the SSH sessions of {host} could not be read", exc)
        return rows

    def read_done(self, rows, error):
        self.reading = None
        self.error = None if error is None else printable_text(str(error))[:300]
        self.rows = [] if error is not None else [row for row in rows if isinstance(row, dict) and row.get("id") and row.get("run")]
        self.show_rows()
        self.setVisible(bool(self.rows))   # (shown while a running sandbox has a proxy that has sessions)
        if self.read_again:
            self.refresh()

    def show_rows(self):
        cells, colors, keys = [], [], []
        for row in self.rows:
            cells.append([run_text(row), printable(row.get("id")),
                          kind_text(row), printable(f"{row.get('user') or ''}@{row.get('target') or ''}"),
                          printable(row.get("command") or ""), clock(row.get("started")), state_of(row),
                          row.get("bytes_in", 0) if isinstance(row.get("bytes_in"), int) else 0,
                          row.get("bytes_out", 0) if isinstance(row.get("bytes_out"), int) else 0])
            colors.append("ok" if row.get("live") else "muted")
            keys.append(key_of(row))
        shown = (cells, colors, keys, self.error)
        if shown == getattr(self, "shown", None):
            return  # (a poll that found nothing new changes nothing on the screen: no refill, no flicker)
        self.shown = shown
        widgets.fill(self.table, cells, colors=colors, keys=keys)
        self.table.setVisible(bool(self.rows))
        self.table.setMaximumHeight(self.table.horizontalHeader().height() + 4 +
                                    self.table.verticalHeader().defaultSectionSize() * max(1, min(len(self.rows), MAX_ROWS)))
        self.empty.setText(tr("The SSH sessions could not be read: {error}", error=self.error) if self.error else
                           tr("No SSH session of a running sandbox."))
        self.empty.setVisible(not self.rows)
        self.update_buttons()

    def selected(self):
        keys = widgets.selected_keys(self.table)
        return next((row for row in self.rows if keys and key_of(row) == keys[0]), None)

    def guarded(self, slot, title):
        """SLOT() of a button; an error in it is said in a message (it was only logged: the click did nothing)."""
        try:
            slot()
        except Exception as exc:  # noqa: BLE001 - shown, and logged with its traceback
            applog.write(applog.entry(type(exc), exc, exc.__traceback__, delivered=f"the SSH sessions box's {title}"))
            warn(self, title, tr("This did not work: {error}", error=printable_text(f"{type(exc).__name__}: {exc}")[:600]))

    def update_buttons(self):
        row = self.selected()
        none = tr("Select a session first.")
        live = row is not None and bool(row.get("live"))
        set_enabled(self.buttons["watch"], live or (row is not None and recorded(row)), none)
        set_enabled(self.buttons["type"], live and row.get("input") is not False, none if row is None else
                    tr("Only a live shell or command takes typing."))
        set_enabled(self.buttons["line"], live and row.get("input") is not False, none if row is None else
                    tr("Only a live shell or command takes typing."))
        set_enabled(self.buttons["end"], live, none if row is None else tr("Only a live session is ended."))
        set_enabled(self.buttons["replay"], row is not None and recorded(row), none if row is None else
                    tr("Only a shell or a command is recorded as text; SFTP, scp and forwards are listed."))
        set_enabled(self.buttons["file"], True)

    # -- actions --

    def title_of(self, row, word):
        return tr("{word} {id} ({run})", word=word, id=printable(row.get("id")), run=run_text(row))

    def watch(self, type_into=False):
        row = self.selected()
        if row is None:
            return
        if not row.get("live") and recorded(row):  # an ended session: what there is to watch is its recording
            return self.replay()
        self.in_terminal(watch_argv(self.sai, row, type_into), self.title_of(row, tr("SSH watch")))

    def replay(self):
        row = self.selected()
        if row is None:
            return
        self.in_terminal(replay_argv(self.sai, row), self.title_of(row, tr("SSH replay")))

    def replay_file(self):
        found, _ = QFileDialog.getOpenFileName(self, tr("Replay a recording"), "", tr("asciicast (*.cast);;All files (*)"))
        if not found:
            return
        from pathlib import Path
        path = Path(found)
        if path.suffix != ".cast":
            inform(self, tr("Replay a recording"), tr("A recording of an SSH session is a .cast file (sNNNN.cast in the "
                                                      "folder ssh-TIME-RUN of the run's log directory)."))
            return
        self.in_terminal(self.sai.command("ssh-keys", "replay", str(path.parent), path.stem), tr("SSH replay {file}", file=printable(path.name)))

    def type_line(self):
        row = self.selected()
        if row is None or not row.get("live"):
            return
        text, accepted = QInputDialog.getText(self, tr("Type into the session"), widgets.shown_as_text(
            tr("A line for {id} of {run}; Enter is added. It is marked as yours in the recording.",
               id=printable(row.get("id")), run=run_text(row))),
            QLineEdit.EchoMode.Normal, "")
        if not accepted or not text:
            return
        run, session = str(row["run"]), str(row["id"])
        background(self.sai.ssh_inject, run, session, text + "\n", *self.on(row), owner=self, source=self.buttons["line"], timeout=30,
                   work=True, done=lambda result, error: self.done(tr("Type into the session"), error))

    def end(self):
        row = self.selected()
        if row is None or not row.get("live"):
            return
        if not ask_first(self, "ssh-session-end", tr("End session"),
                         tr("End the SSH session {id} of {run} ({what})? The agent's ssh connection closes at once.",
                            id=printable(row.get("id")), run=run_text(row),
                            what=printable(row.get("command") or kind_text(row))),
                         tr("End session")):
            return
        run, session = str(row["run"]), str(row["id"])
        background(self.sai.ssh_kill, run, session, *self.on(row), owner=self, source=self.buttons["end"], timeout=30, work=True,
                   done=lambda result, error: self.done(tr("End session"), error))

    @staticmethod
    def on(row):
        """The host argument of a session's control: none for this machine's."""
        return () if host_of(row) == "local" else (host_of(row),)

    def done(self, title, error):
        self.refresh()
        if error is not None:
            warn(self, title, printable_text(error), modal=False)
