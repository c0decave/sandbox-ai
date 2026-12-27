"""New from this sandbox ▸ (the right-click menu of a session on the Sessions page and of a terminal tab): a new sandbox
with the settings of a session - with its code workspaces or without them (`sandbox-ai session new-from NAME`) -, a
new project on the Board seeded with its start, and a preset of yours made from it (the app's Save as preset… dialog).

The dialog of the first shows the command line the new sandbox starts with (read from the session's host, nothing is
made), asks for a name, and starts it only on Start; every command runs in the background. A session of another host
is read, and the new sandbox started, there."""
from __future__ import annotations

import os
import shlex

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QPlainTextEdit, QPushButton

from . import applog, backend, widgets
from .files import printable, printable_text
from .i18n import tr
from .name_fields import alive
from .session_state_dialogs import StateDialog
from .short_notices import short_notice
from .widgets import background, explanation, output_text, plain_label, safe_tooltip, set_enabled

LOCAL = "local"


def session_name(instance):
    """The name the session INSTANCE is addressed by on its host: its id on this machine, else its name."""
    host = getattr(instance, "host", LOCAL) or LOCAL
    return instance.session if host == LOCAL and getattr(instance, "session", None) else instance.name


def why_not(sai, instance):
    """Why "New from this sandbox" cannot act on INSTANCE (None: it can): no session selected, not a session (a
    one-off sandbox keeps no settings to start again), one that ended unseen, an older sandbox-ai on its host."""
    if instance is None:
        return tr("Select one session first.")
    if getattr(instance, "kind", None) != "session":
        return tr("Only a session keeps the settings it started with.")
    if str(getattr(instance, "key", "")).startswith("ended:") or not session_name(instance):
        return tr("It ended: History… shows what happened to it.")
    host = getattr(instance, "host", LOCAL) or LOCAL
    try:
        supported = sai is not None and sai.session_new_supported(host)
    except Exception as exc:  # noqa: BLE001 - not known: not offered
        applog.swallowed("session new", "why_not: not known: not offered", exc)
        supported = False
    if not supported:
        return tr("The sandbox-ai on {host} is older and cannot do this: update it (sandbox-ai hosts update).",
                  host=printable(host)) if host != LOCAL else tr("This sandbox-ai cannot do this: update it.")
    return None


def command_line(plan, name, folder=""):
    """The command line the new sandbox starts with: PLAN's (session new-from's answer) under NAME, with FOLDER as its
    one workspace when there is one (a start without its workspaces)."""
    words = [plan["agent"], "--session", name, "--no-config", *(["--workspace", folder] if folder else []),
             *[str(option) for option in plan.get("options", [])],
             *(["--", *[str(argument) for argument in plan["agent_args"]]] if plan.get("agent_args") else [])]
    return "sandbox-ai " + shlex.join(words)


class NewFromDialog(StateDialog):
    """New sandbox with these settings…: the session INSTANCE's settings as a new session. WITH_WORKSPACES: its code
    workspaces go along; without, a folder is chosen for the new sandbox to work in."""

    def __init__(self, parent, sai, instance, with_workspaces=True, owner=None, succeeded=None):
        shown = printable(instance.name)
        super().__init__(parent, sai, tr("New sandbox from {name}", name=shown) if with_workspaces else
                         tr("New sandbox from {name}, without its workspaces", name=shown), owner, succeeded)
        self.instance, self.with_workspaces, self.plan = instance, with_workspaces, None
        self.host = getattr(instance, "host", LOCAL) or LOCAL
        self.layout_.addWidget(explanation(tr(
            "A new session with the same settings - agent, options, MCP servers, toolchains, kits, limits and what its "
            "project file adds - and a HOME and conversation of its own (Duplicate… takes those along). Nothing is made "
            "until Start.") + " " + (tr("It works on the same workspaces.") if with_workspaces else
                                     tr("Without its workspaces: choose the folder it works in."))))
        form = QFormLayout()
        self.new_name = QLineEdit()
        self.new_name.setMaxLength(40)
        self.new_name.setAccessibleName(tr("Name of the new session"))
        self.new_name.textChanged.connect(lambda _text: self.show_line())
        form.addRow(tr("Name of the new session"), self.new_name)
        self.folder = None
        if not with_workspaces:
            from .ui import PathField
            self.folder = PathField()
            self.folder.set_host(self.host)
            self.folder.edit.setAccessibleName(tr("Workspace folder of the new sandbox"))
            self.folder.edit.setPlaceholderText(tr("The folder it works in (/work)"))
            self.folder.changed.connect(self.show_line)
            form.addRow(tr("Workspace folder"), self.folder)
        self.layout_.addLayout(form)
        self.folder_note = explanation(
            tr("A folder that is not there is made when it starts.") if not with_workspaces else
            tr("It works in the same folders: their files and the project's .sandbox-ai.json are shared."))
        self.folder_status = plain_label("")
        self.layout_.addWidget(self.folder_note)
        self.layout_.addWidget(self.folder_status)
        self.line = QPlainTextEdit()
        self.line.setReadOnly(True)
        self.line.setAccessibleName(tr("The command line it starts with"))
        self.line.setMaximumHeight(130)
        self.layout_.addWidget(self.line)
        self.start_button = QPushButton(tr("Start"))
        self.start_button.setAccessibleName(tr("Start the new sandbox"))
        self.start_button.setToolTip(safe_tooltip(tr("Start the new session with this command line ({command})",
                                                     command="sandbox-ai session new-from --start")))
        self.start_button.clicked.connect(lambda _=False: self.run())
        self.buttons.addButton(self.start_button, QDialogButtonBox.ButtonRole.ActionRole)
        set_enabled(self.start_button, False, tr("Its settings are being read."))
        self.finish_layout()
        self.read_plan()

    def read_plan(self):
        """Its settings read on its host (the plan of the new start); again after a fix of what failed (offer_fix)."""
        instance = self.instance
        self.status.setText(tr("Reading the settings of {name}…", name=printable(instance.name)))
        source, without = session_name(instance), not self.with_workspaces
        background(lambda: self.sai.session_new_from(source, self.host, without_workspaces=without), owner=self.owner,
                   timeout=170, what=f"sandbox-ai session new-from {instance.name} (the plan)", done=self.planned)

    def planned(self, result, error):
        if not alive(self):
            return
        if error is not None:
            self.status.setText(tr("Its settings could not be read: see what sandbox-ai said below."))
            self.show_output(printable_text(error))
            self.offer_fix(printable_text(error), then=self.read_plan)
            return
        self.plan = result
        if result.get("problems"):
            self.status.setText(tr("A new sandbox cannot be made from it as it is:"))
            self.show_output("\n".join(printable_text(p) for p in result["problems"]))
            return
        self.new_name.setText(str(result.get("name") or ""))
        self.status.setText(tr("The new sandbox starts with this command line. Change the name if you like, then "
                               "Start."))
        notes = ([tr("Left out, as they belong to the run of {name}: {list}", name=printable(self.instance.name),
                     list=", ".join(printable(w) for w in result["dropped"]))] if result.get("dropped") else [])
        if notes:
            self.show_output("\n".join(notes))
        self.show_line()

    def folder_text(self):
        return self.folder.value().strip() if self.folder is not None else ""

    def show_line(self):
        if self.plan is None or self.plan.get("problems"):
            return
        name = self.new_name.text().strip()
        valid = bool(backend.SESSION_NAME.fullmatch(name))
        folder = self.folder_text()
        if self.folder is not None:
            missing = bool(folder) and self.host == LOCAL and folder.startswith("/") and not os.path.exists(folder)
            self.folder_status.setText(tr("This folder is not there: it is made first.") if missing else "")
        self.line.setPlainText(printable((tr("On {host}: ", host=self.host) if self.host != LOCAL else "")
                                         + command_line(self.plan, name or "NAME", folder)))
        why = None if valid else tr("A session's name is 1-40 letters, digits, '_', '.' or '-', beginning with a "
                                    "letter or digit.")
        if why is None and not self.with_workspaces and not folder:
            why = tr("Choose the folder the new sandbox works in.")
        if self.running:
            why = tr("A command runs.")
        set_enabled(self.start_button, why is None, why)

    def run(self):
        if self.running or self.plan is None:
            return
        name, folder = self.new_name.text().strip(), self.folder_text()
        if not backend.SESSION_NAME.fullmatch(name) or (not self.with_workspaces and not folder):
            self.show_line()
            return
        source, host, with_workspaces = session_name(self.instance), self.host, self.with_workspaces
        plan = self.plan
        argv = ["--no-config", *(["--workspace", folder] if folder and not with_workspaces else []),
                *[str(option) for option in plan.get("options", [])]]
        self.running = True
        set_enabled(self.start_button, False, tr("A command runs."))
        from . import fix_step

        def stopped():  # (cancelled, or not made: the dialog takes Start again)
            if alive(self) and self.running:
                self.running = False
                self.show_line()
        # What the new start lacks on its host (its image, an MCP server, a toolchain...): read there as that start
        # (`AGENT --no-config OPTIONS --fix-plan`), asked once and made there, then started - before, its refusal
        # came back as "Not started: see what sandbox-ai said below" with the copy-text of the fixes.
        fix_step.before(self, self.sai, [(host, lambda: self.sai.host_fix_plan(host, plan["agent"], argv))],
                        lambda: self.start_new(name, folder, source, host, with_workspaces),
                        tr("the new sandbox {name}", name=printable(name)),
                        runner=lambda *args, **kwargs: background(*args, **kwargs), cancelled=stopped)

    def start_new(self, name, folder, source, host, with_workspaces):
        """session new-from ... --start, once what it lacks is there (run)."""
        if not alive(self):
            return
        self.status.setText(tr("Starting {name}… (the first start of an image may take a while)", name=printable(name)))
        applog.log("INFO", "session new", f"new sandbox {printable(name)} from {printable(self.instance.name)}"
                   + (f" on {printable(self.host)}" if self.host != LOCAL else "")
                   + ("" if self.with_workspaces else f", workspace {printable(folder)}"))
        background(lambda: self.sai.session_new_from(source, host, new_name=name,
                                                     workspaces=[folder] if folder and not with_workspaces else (),
                                                     start=True),
                   owner=self.owner, work=True, timeout=backend.NEW_FROM_SECONDS + 60,
                   what=f"sandbox-ai session new-from {self.instance.name} --name {name} --start", done=self.ran)

    def ran(self, result, error):
        if error is None and self.succeeded is not None:
            self.succeeded()
        if not alive(self):
            return
        self.running = False
        if error is not None:
            self.show_line()
            # (a canary's mark on the session it is made from: its question at once, as Duplicate and Export ask it -
            # never its refusal with the commands to type; audit r8 A8-15)
            if self.canary_refused(error, tr("Not started: a canary had paused {name}.",
                                             name=printable(self.instance.name)), then=self.run):
                return
            self.status.setText(tr("Not started: see what sandbox-ai said below."))
            self.show_output(printable_text(error))
            self.offer_fix(printable_text(error), then=self.run)
            return
        name = printable(result.get("name"))
        self.status.setText(tr("Started: {name}. It is in the list of sessions.", name=name))
        self.show_output(output_text("\n".join(self.said(result))))
        set_enabled(self.start_button, False, tr("Done."))
        self.attach_button(result.get("name"))

    def attach_button(self, name):
        """Attach: the new session's terminal tab (its window's attach; audit r8 A8-22 - not "sandbox-ai attach NAME"
        in words), the dialog closed."""
        terminal = getattr(self.owner, "terminal", None)
        name = str(name or "")
        if not callable(terminal) or not backend.SESSION_NAME.fullmatch(name):
            return
        host = self.host

        def attach():
            try:
                argv = self.sai.command("session", "attach", name) if host == LOCAL else \
                    self.sai.host_terminal(host, "attach", name)
                terminal(argv, tr("session {name}", name=name) if host == LOCAL else f"{printable(host)}: {name}",
                         embedded=True)
            except Exception as exc:  # noqa: BLE001 - attaching that cannot be run is a message, the dialog stays
                widgets.warn(self, tr("Not attached"), printable_text(exc))
                return
            self.accept()
        button = QPushButton(tr("Attach in the app"))
        button.setObjectName("attach_new")
        button.clicked.connect(lambda _=False: attach())
        self.buttons.addButton(button, QDialogButtonBox.ButtonRole.ActionRole)

    @staticmethod
    def said(result):
        return [printable(result.get("line") or "")]


# --- the submenu ----------------------------------------------------------------------------------------------------

def group(page, instance):
    """The "New from this sandbox" submenu of INSTANCE (a MenuGroup: the Sessions page's right click, a terminal tab's):
    a new sandbox with its settings (with its workspaces, without them), a new project on the Board seeded with its
    start, a preset of yours made from it. What cannot be done says why."""
    why = why_not(page.sai, instance)

    def entry(text, action, tip=None):
        return (text, why is None, why, lambda: action(page, instance), tip) if tip else \
            (text, why is None, why, lambda: action(page, instance))
    return widgets.MenuGroup(tr("New from this sandbox"), [
        entry(tr("New sandbox with these settings (with its workspaces)…"), lambda p, i: open_new(p, i, True)),
        entry(tr("New sandbox with these settings (without workspaces)…"), lambda p, i: open_new(p, i, False)),
        None,
        entry(tr("New project on the Board from this sandbox…"), to_board),
        entry(tr("Save as preset…"), to_preset)])


def open_new(page, instance, with_workspaces):
    """New sandbox with these settings…: the dialog with its command line; Start starts it."""
    if why_not(page.sai, instance) is not None:
        return None
    applog.log("INFO", "session new", f"new sandbox from {printable(instance.name)} asked"
               + (" (with its workspaces)" if with_workspaces else " (without workspaces)"))

    def made():
        if alive(page):
            page.refresh_soon(again=True)
            if (getattr(instance, "host", LOCAL) or LOCAL) != LOCAL:
                page.refresh_remote([instance.host])
    dialog = NewFromDialog(page, page.sai, instance, with_workspaces, owner=page, succeeded=made)
    dialog.exec()
    widgets.drop_after_exec(dialog)
    return dialog


def read_start(page, instance, title, then, without_workspaces=False):
    """The settings of INSTANCE read in the background (session new-from's plan: its agent, options, agent
    arguments), then THEN(plan); a failure said. Nothing is made."""
    source, host = session_name(instance), getattr(instance, "host", LOCAL) or LOCAL

    def done(result, error):
        if not alive(page):
            return
        if error is not None:
            widgets.warn(page, title, printable_text(error))
        elif result.get("problems"):
            widgets.warn(page, title, tr("A new project cannot be made from it as it is:") + "\n"
                         + "\n".join(printable_text(p) for p in result["problems"]))
        else:
            then(result)
    background(lambda: page.sai.session_new_from(source, host, without_workspaces=without_workspaces), owner=page,
               timeout=170, what=f"sandbox-ai session new-from {instance.name} (the settings)", done=done)


def to_board(page, instance):
    """New project on the Board from this sandbox…: with its workspaces or without them (asked), the Board opens a
    board seeded with its start - on its host, nothing applied yet (the window's new_board_request)."""
    if why_not(page.sai, instance) is not None or getattr(page, "new_board_request", None) is None:
        return None
    title = tr("New project on the Board")
    answer = widgets.choose(page, title, tr(
        "A new board with the settings of {name}: its agent, options, MCP servers, toolchains and limits. Nothing is "
        "applied or started until you do it on the Board.", name=printable(instance.name)),
        [(True, tr("With its workspaces")), (False, tr("Without workspaces"))])
    if answer is None:
        return None
    applog.log("INFO", "session new", f"new Board project from {printable(instance.name)}"
               + (" (with its workspaces)" if answer else " (without workspaces)"))
    host = getattr(instance, "host", LOCAL) or LOCAL
    read_start(page, instance, title,
               lambda plan: page.new_board_request(host, plan["agent"], plan["options"], plan["agent_args"],
                                                   instance.name), without_workspaces=not answer)
    return answer


def to_preset(page, instance):
    """Save as preset…: the app's Save-as-preset dialog for the start of INSTANCE (its name as the title, a tick for
    its workspaces), kept with the presets of yours (My presets)."""
    if why_not(page.sai, instance) is not None:
        return None
    title = tr("Save as preset")
    host = getattr(instance, "host", LOCAL) or LOCAL

    def planned(plan):
        from . import board as B
        from .preset_gallery import SavePresetDialog, save_board_preset
        try:
            board = B.from_argv(page.sai, plan["agent"], list(plan["options"]), list(plan["agent_args"]))
        except Exception as exc:  # noqa: BLE001 - settings this app cannot show as a board
            widgets.warn(page, title, printable_text(exc))
            return
        dialog = SavePresetDialog(page, page.sai, None, session=(instance.name, plan["agent"],
                                                                 bool(plan.get("workspaces"))))
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        choices = dialog.choices() if accepted else None
        widgets.drop_after_exec(dialog)
        if not accepted:
            applog.log("INFO", "session new", "Save as preset: cancelled")
            return
        preset = save_board_preset(page, page.sai, board, choices, host=host)
        if preset is not None:
            applog.log("INFO", "session new", f"preset {printable(preset.id)} made from {printable(instance.name)}")
            short_notice(page, title, tr("Saved as your preset {name}: New from preset… on the Board lists it under "
                                         "My presets.", name=printable(preset.title)))
    read_start(page, instance, title, planned)
