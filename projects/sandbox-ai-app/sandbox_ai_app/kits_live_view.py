"""Skills, subagents, commands and plugins for a RUNNING sandbox (sandbox-ai kits|plugins attach|detach, kits
restart-agent): the Kits page's "Give to a running sandbox…" (a kit, a skill or a plugin chosen there, the start chosen
here among the running ones of this machine and the hosts) and the Sessions page's "Add skills/plugins…" (its start
given, what to give chosen here). Each is asked first (kits-attach, kits-detach); afterwards what the agent needs to
see it is said - nothing, a command to type in it, or a restart of the agent inside the sandbox, offered then and asked
first too (agent-restart: the sandbox, network and MCP servers stay, the conversation continues)."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QPushButton,
    QWidget,
)

from . import applog, backend, live_fixes
from . import said_fix
from .files import printable, printable_text
from .host_choice import LOCAL, HostChooser, on_host
from .i18n import N_, tr
from .short_notices import short_notice
from .widgets import ask_first, background, choose, explanation, fill_session_combo, plain_label, warn

KINDS = (("kit", N_("A kit")), ("skill", N_("A skill folder")), ("command", N_("A command file")),
         ("agent_file", N_("A subagent file")), ("plugin", N_("A plugin (NAME@MARKETPLACE)")))


class GiveDialog(QDialog):
    """What to give (KIND, VALUE) to which running start: with START given (the Sessions page) only what; else (the
    Kits page, what given) the host and one of its running starts, read in the background (host_running_starts)."""

    def __init__(self, parent, sai, host=LOCAL, start=None, kind="kit", value=""):
        super().__init__(parent)
        self.sai, self.fixed_start, self.token, self.wants_start = sai, start, 0, False
        self.setWindowTitle(tr("Give to a running sandbox"))
        form = QFormLayout(self)
        self.hosts = None
        self.starts = QComboBox()
        self.starts.setAccessibleName(tr("Running start"))
        if start is None:
            self.hosts = HostChooser(sai, tr("The running starts of this machine, or of a host (over SSH)"))
            self.hosts.set_host(host)
            self.hosts.changed.connect(lambda _host: self.load_starts())
            form.addRow(self.hosts)
            form.addRow(tr("Running start"), self.starts)
            self.starts_note = plain_label(role="secondary")
            # (dead-end R27: "No kept start runs there now." and OK greyed - a start offered right here: the dialog
            # closes, the Board starts on that host - a kit with --kit KIT - and the dialog comes back once it runs)
            self.start_button = QPushButton(tr("Start a session…"))
            self.start_button.setObjectName("kits_give_start")
            self.start_button.setToolTip(tr("The Board's start on that host; this dialog comes back once it runs (a kit "
                                            "is put onto the start)"))
            self.start_button.clicked.connect(lambda _=False: self.start_wanted())
            self.start_button.hide()
            note = QWidget()
            note_line = QHBoxLayout(note)
            note_line.setContentsMargins(0, 0, 0, 0)
            note_line.addWidget(self.starts_note, 1)
            note_line.addWidget(self.start_button)
            form.addRow(note)
        else:
            self.fixed_host = host
            form.addRow(tr("row|Start"), plain_label(on_host(host, printable(start)), selectable=True))
        self.kind = QComboBox()
        self.kind.setAccessibleName(tr("What"))
        for key, text in KINDS:
            self.kind.addItem(tr(text), key)
        self.kind.setCurrentIndex(max(self.kind.findData(kind), 0))
        form.addRow(tr("What"), self.kind)
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        # Which (user report 2026-12-01: nothing could be chosen): what the host's kits bring, of the kind chosen
        # (kits list --json there, read in the background), each with the name or path `kits attach` takes; or typed.
        self.inventory, self.inventory_token = None, 0
        self.which = QComboBox()
        self.which.setEditable(True)
        self.which.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.which.setAccessibleName(tr("Which"))
        self.value = self.which.lineEdit()
        self.value.setText(value)
        self.value.setPlaceholderText(tr("a kit's name, a path on that host, or NAME@MARKETPLACE"))
        self.which.activated.connect(lambda index: self.chosen(index))
        self.which.currentIndexChanged.connect(lambda index: self.chosen(index))
        line.addWidget(self.which, 1)
        self.browse = QPushButton(tr("Choose…"))
        self.browse.setToolTip(tr("A folder or file of this machine"))
        self.browse.clicked.connect(lambda _=False: self.choose())
        line.addWidget(self.browse)
        form.addRow(tr("Which"), row)
        self.which_note = plain_label(role="secondary")
        form.addRow(self.which_note)
        self.keep = QCheckBox(tr("Also for its later starts"))
        self.keep.setToolTip(tr("A kit: --kit KIT in the start's options; a skill, command, subagent or plugin: into "
                                "the kit start-NAME of yours, which the start then names (--keep)"))
        form.addRow(self.keep)
        form.addRow(explanation(tr("Given to its agent now, read-only, with the checks of a start (a kit's hooks are "
                                   "not given while it runs). The answer says whether the agent sees it by itself, "
                                   "after a command or after a restart.")))
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        form.addRow(self.buttons)
        self.kind.currentIndexChanged.connect(lambda _=0: self.kind_changed())
        self.kind_changed()
        self.resize(560, 0)
        if start is None:
            self.load_starts()
        else:
            self.load_inventory()

    def load_inventory(self):
        """What the host's kits bring (sandbox-ai kits list --json there), in the background; the choices follow."""
        self.inventory_token += 1
        token, host = self.inventory_token, self.host() or LOCAL
        self.inventory = None
        self.which_note.setText(tr("Reading the kits of that host…"))
        self.fill_choices()
        background(lambda: self.sai.host_kits_inventory(host), owner=self, timeout=90,
                   done=lambda document, error: self.inventory_loaded(token, document, error))

    def inventory_loaded(self, token, document, error):
        if token != self.inventory_token:
            return
        if error is not None:
            self.which_note.setText(tr("The kits there could not be read ({error}): type the name or path.",
                                       error=said_fix.inside(error, 300)) + said_fix.block_after(error))
            return
        self.inventory = document if isinstance(document, dict) else {}
        self.which_note.setText("")
        self.fill_choices()

    def fill_choices(self):
        """The choices of Which for the kind chosen (offered_parts), the text typed or given kept."""
        typed = self.value.text()
        self.which.blockSignals(True)
        self.which.clear()
        for text, value in offered_parts(self.inventory, self.kind.currentData()):
            self.which.addItem(printable(text), value)
        self.which.setCurrentIndex(-1)
        self.value.setText(typed)
        self.which.blockSignals(False)

    def chosen(self, index):
        """A choice of Which: its value (the kit's name, the entry's path, the plugin) into the field."""
        value = self.which.itemData(index) if index >= 0 else None
        if isinstance(value, str):
            self.value.setText(value)

    def host(self):
        return self.hosts.host() if self.hosts is not None else self.fixed_host

    def kind_changed(self):
        self.browse.setEnabled(self.kind.currentData() in ("skill", "command", "agent_file"))
        if hasattr(self, "which"):
            self.fill_choices()

    def choose(self):
        kind = self.kind.currentData()
        if self.host() not in (None, LOCAL):  # the start is on a host: a folder or file there (its SFTP)
            from . import remote_chooser as RC
            path = RC.choose_folder(self, self.host(), tr("Skill folder"), "skills", sai=self.sai) if kind == "skill" \
                else RC.choose_file(self, self.host(), tr("File"), "skills", sai=self.sai)
        else:
            path = QFileDialog.getExistingDirectory(self, tr("Skill folder")) if kind == "skill" else \
                QFileDialog.getOpenFileName(self, tr("File"))[0]
        if path:
            self.value.setText(path)

    def load_starts(self):
        """The running starts of the host chosen, in the background (over SSH for a host)."""
        self.token += 1
        token, host = self.token, self.host()
        self.starts.clear()
        self.starts_note.setText(tr("Reading the running starts…"))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.kind_changed()
        background(lambda: self.sai.host_running_starts(host), owner=self, timeout=90,
                   done=lambda rows, error: self.starts_loaded(token, rows, error))

    def starts_loaded(self, token, rows, error):
        if token != self.token:
            return
        if error is not None:
            self.starts_note.setText(tr("The running starts could not be read: {error}",
                                        error=printable_text(error)[:300]))
            return
        fill_session_combo(self.starts, [
            (printable(f"{name} ({row.get('agent') or '?'})"), name, True, name)  # (running starts: A-Z)
            for row, name in ((row, str(row.get("name") or "")) for row in rows or []) if backend.valid_run(name)])
        self.starts_note.setText("" if self.starts.count() else tr("No kept start runs there now."))
        self.start_button.setVisible(not self.starts.count())
        self.load_inventory()
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(self.starts.count()))

    def start_wanted(self):
        self.wants_start = True
        self.reject()

    def values(self):
        """(host, start, kind, value, keep)."""
        start = self.fixed_start if self.fixed_start is not None else self.starts.currentData()
        return self.host(), start, self.kind.currentData(), self.value.text().strip(), self.keep.isChecked()


# What each kind of Which takes from a kit's agent entry (kits list --json): the list's key, the folder it is in
KIND_KEYS = {"skill": ("skills",), "command": ("commands", "prompts"), "agent_file": ("agents",)}


def offered_parts(inventory, kind):
    """[(text, value)] Which offers for KIND from INVENTORY (`kits list --json`; None: nothing yet): a kit - every kit
    but sandbox-ai's own by its name ("default" for the default kit); a skill, command or subagent - each entry of
    every kit's agents with the path `kits attach` takes (a built-in kit's shared skill folder as kitctl names it,
    else AGENT_PATH/KEY/NAME), each path once, named with its kit; a plugin - each plugin a kit names."""
    kits = [kit for kit in ((inventory or {}).get("kits") or []) if isinstance(kit, dict)]
    found, seen = [], set()

    def add(text, value):
        if isinstance(value, str) and value and value not in seen:
            seen.add(value)
            found.append((text, value))
    for kit in kits:
        name = str(kit.get("name") or "")
        if kit.get("kind") == "always":  # (sandbox-ai's own: part of every sandbox already)
            continue
        if kind == "kit":
            if name:
                described = str(kit.get("description") or "").split("\n")[0][:80]
                add(f"{name} - {described}" if described else name, "default" if kit.get("kind") == "default" else name)
            continue
        agents = kit.get("agents") if isinstance(kit.get("agents"), dict) else {}
        for agent, info in sorted(agents.items()):
            if not isinstance(info, dict):
                continue
            if kind == "plugin":
                for plugin in info.get("plugins") or []:
                    add(f"{plugin}  ({name})", str(plugin))
                continue
            for key in KIND_KEYS.get(kind, ()):
                shared = info.get("shared_skills") if key == "skills" and isinstance(info.get("shared_skills"),
                                                                                     dict) else {}
                for entry in info.get(key) or []:
                    where = shared.get(entry) if isinstance(shared.get(entry), str) else f"{info.get('path')}/{key}/{entry}"
                    add(f"{entry}  ({name}, {agent})", where)
    return sorted(found, key=lambda pair: pair[1]) if kind == "kit" else found


def give(parent, sai, host, start, kind, value, keep, source=None, after=None, allow_findings=False):
    """Asked first (kits-attach), then given in the background; what came of it said (offer_restart). Refused for
    hidden text (the hidden-text checker's findings), the findings are shown and giving it anyway is asked
    (ALLOW_FINDINGS: --allow-findings)."""
    title = tr("Give to a running sandbox")
    try:
        args = backend.kits_live_args(start, kind, value, keep=keep, allow_findings=allow_findings)
    except ValueError as exc:
        warn(parent, title, printable_text(exc))
        return
    text = tr("Give the plugin {what} to {start} now, while it runs? It is installed into the plugin store if needed; "
              "its code runs as the agent, its hooks only once approved.", what=printable(value), start=printable(start)) \
        if kind == "plugin" else tr("Give {what} to {start} now, while it runs? Its agent gets it read-only at once; a "
                                    "kit's hooks are not given.", what=printable(value), start=printable(start))
    if not allow_findings and not ask_first(parent, "kits-attach", title, on_host(host, text), tr("Give it now")):
        return
    applog.log("INFO", "kits", f"give {kind} {printable(value)} to {printable(start)} on {printable(host)}")
    retry = None if allow_findings else (
        lambda: give(parent, sai, host, start, kind, value, keep, source, after, allow_findings=True))

    def now():  # (asked already; again after what it lacked was done there - live_fixes)
        background(lambda: sai.host_kits_attach(host, args), owner=parent, work=True, source=source, timeout=990,
                   done=lambda result, error: given(parent, sai, host, start, title, result, error, source, after,
                                                    retry=retry, again=now))
    now()


def take_out(parent, sai, host, start, value, source=None, after=None, scope=None):
    """What was given (its name, a kit's name, or a plugin) out of START again, asked first (kits-detach). One part of a
    kit that is kept for the later starts is asked about next (the user, 2026-12-01): sandbox-ai refuses it naming
    --this-run and --whole-kit, the human chooses (only in this run, or the whole kit also out of the later starts) and
    it is done again with SCOPE (backend.DETACH_SCOPES)."""
    title = tr("Take out of a running sandbox")
    try:
        args = backend.kits_detach_args(start, value, scope=scope)
    except ValueError as exc:
        warn(parent, title, printable_text(exc))
        return
    if scope is None and not ask_first(parent, "kits-detach", title, on_host(host, tr(
            "Take {what} out of {start} now? A part of a kit that is kept for its later starts asks you next "
            "whether that is for this run only.", what=printable(value), start=printable(start))), tr("Take it out")):
        return
    background(lambda: sai.host_kits_detach(host, args), owner=parent, work=True, source=source, timeout=150,
               done=lambda result, error: taken_out(parent, sai, host, start, value, title, result, error, source, after))


def taken_out(parent, sai, host, start, value, title, result, error, source=None, after=None):
    """The answer of `kits detach`: where it refused one part of a kept kit (its text names --this-run and --whole-kit),
    the human's choice and it again; else what sandbox-ai said (given)."""
    if error is not None and "--this-run" in str(error) and "--whole-kit" in str(error):
        if after is not None:
            after()
        answer = choose(parent, title, tr(
            "{what} is one part of a kit that is kept for the later starts of {start}: taken out of this run only, it "
            "comes back at the next start.\n\nTake it out only in this run, or remove the whole kit also from the later "
            "starts?", what=printable(value), start=printable(start)),
            [("this-run", tr("Only in this run")), ("whole-kit", tr("Remove the whole kit also from later starts"))],
            destructive=("whole-kit",))
        if answer in backend.DETACH_SCOPES:
            take_out(parent, sai, host, start, value, source, after, scope=answer)
        return
    given(parent, sai, host, start, title, result, error, source, after)


def given(parent, sai, host, start, title, result, error, source=None, after=None, retry=None, again=None):
    """What sandbox-ai said; where the agent reads it only when it starts, the offer to start it again inside the
    sandbox (asked first: agent-restart). Refused for hidden text: the findings shown, and RETRY (giving it with
    --allow-findings) offered. Refused with what fixes it (paused: resumed first; a plugin's hooks: reviewed in a
    terminal there; only a restart gives it: the restart question), that is offered, then AGAIN() (live_fixes)."""
    if after is not None:
        after()
    if error is not None and again is not None and live_fixes.handled(
            parent, sai, host, live_fixes.refusal(error=error), again, title, start=start):
        return
    applog.log("INFO" if error is None else "WARNING", "kits", f"{title} {printable(start)} on {printable(host)}: "
               + ("done" if error is None else f"not done: {applog.error_text(error)}"))
    if error is not None and retry is not None and "--allow-findings" in str(error):
        if ask_first(parent, "kits-attach", title, tr(
                "It holds text its agent would read that may hide instructions from you:\n\n{findings}\n\nGive it "
                "anyway?", findings=printable_text(error)[:1500]), tr("Give it anyway")):
            retry()
        return
    if error is not None:
        warn(parent, title, tr("Not done: {reason}", reason=printable_text(error)[:1500]), modal=False)
        return
    text = "\n\n".join([result.get("message") or "", *result.get("notes", [])]).strip()
    reloads = result.get("reload") or []
    if any(item.get("reload") == "restart" for item in reloads) and not result.get("restarted"):
        if ask_first(parent, "agent-restart", title, text + "\n\n" + tr(
                "Start the agent again inside its sandbox now? What it does now ends; its conversation continues, the "
                "sandbox, its network and MCP servers stay."), tr("Start the agent again")):
            restart(parent, title, lambda accept: sai.host_agent_restart(host, start, accept=accept), source=source)
        return
    short_notice(parent, title, text)


def restart(parent, title, call, source=None, accept=False, after=None):
    """CALL(accept) - `sandbox-ai kits restart-agent START` on its host (accept: --accept-workspace-changes), asked
    for first by the caller -, then what it said (restarted); refused for files its agent runs or reads at a start that
    changed in the workspace, they are shown and "Accept and restart" offered. AFTER: run once it ended, either way."""
    def done(result, error):
        # (accepted: exactly the files shown - the refusal's digest; a host before 0.2.92 names none)
        restarted(parent, title, result, error, retry=None if accept else
                  lambda: restart(parent, title, call, source=source,
                                  accept=getattr(error, "digest", None) or True, after=after))
        if after is not None:
            after()
    background(lambda: call(accept), owner=parent, work=True, source=source, timeout=150, done=done)


def restarted(parent, title, result, error, retry=None):
    if isinstance(error, backend.WorkspaceChanged) and retry is not None:
        # (always asked, whatever the confirmation settings say: the human's word on what changed, security review G-02;
        # backend.needs_confirm has no setting that lets "workspace-changes-accept" go ahead unasked)
        if ask_first(parent, "workspace-changes-accept", title, tr(
                "Changed in its workspace since the start (its agent runs or reads them when it starts):\n\n{files}\n\n"
                "Look at them first.", files="\n".join(error.files[:20]) + ("\n…" if len(error.files) > 20 else "")),
                tr("Accept and restart")):
            retry()
        return
    if error is not None:
        warn(parent, title, tr("The agent was not started again: {reason}", reason=printable_text(error)[:1500]),
             modal=False)
        return
    short_notice(parent, title, (result or {}).get("message") or tr("The agent was started again."))
