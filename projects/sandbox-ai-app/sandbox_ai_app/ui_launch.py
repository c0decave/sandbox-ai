"""The Expert view of the Board page: LaunchPage (the options, the start line, the project)."""
from __future__ import annotations

import json
import os
import shlex
import time

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QHBoxLayout, QInputDialog, QLineEdit, QPushButton, QToolButton,
    QVBoxLayout, QWidget,
)
from PySide6.QtCore import Qt, Signal

from .start_link import CommandEdit
from .board_view import HostCombo
from .widgets import flow, MONO, plain_label, safe_tooltip, set_enabled, show_text, StartControls
from . import (
    applog, backend, presets as PR, project_trust as PT, remote_chooser as RC, start_link, widgets,
    wizard_llm as WL,
)
from .prerequisites import Prerequisites
from .session_start import SessionStart
from .state import choose_folder, scrub_arguments
from .host_choice import on_host
from .files import printable, printable_text
from .i18n import tr

from .ui_common import alive, buddy, LOCAL, same_folder, STATE_WAIT
from .ui_options import (
    DeviceField, ListField, MultiChoice, NoteLabel, OptionsForm, PathField, PROJECTS_KEPT, without_file_values,
)
from .ui_hooks import ask_first, background, confirm, short_notice, warn


class LaunchPage(Prerequisites, SessionStart, QWidget):
    """Choose the agent and every option, see the command line and edit it, start. In the window this is the Expert
    view of the Board page: the same start as the Board view's board (self.link: start_link.StartLink, which keeps the
    two the same) - what is set here is put onto the board, and Start, Dry run, the project's file and the presets
    are the board's. On its own (no link) it is a form with its own start, as before."""
    opened = Signal(str)  # a project folder was reviewed and trusted here
    images_wanted = Signal()  # a start refused for a service's image: the Images page, Your images
    view_wanted = Signal(str)  # the window: show this view of the Board page ("board": what the Board alone shows)
    link = None  # the Board view's board is this view's start (the window: start_link.StartLink); None: on its own

    def __init__(self, sai, terminal):
        super().__init__()
        self.sai, self.terminal = sai, terminal
        self.options = sai.options()
        self.project, self.state = None, None
        # {project: values of its trusted .sandbox-ai.json} (argv: the launcher takes those from the file); the
        # project whose form waits for that file to fill it (show_project_form), with the form as it was then.
        self.file_values, self.seeding, self.switching = {}, None, False
        layout = QVBoxLayout(self)
        note = QHBoxLayout()
        self.project_note = NoteLabel()
        self.review_button = QPushButton(tr("Review and trust…"))
        self.review_button.setToolTip(tr("Show the project's .sandbox-ai.json and trust exactly that content"))
        self.review_button.clicked.connect(lambda _=False: self.load_project(self.project))
        self.review_button.hide()
        note.addWidget(self.project_note, 1)
        note.addWidget(self.review_button)
        layout.addLayout(note)
        self.agent = QComboBox()
        self.agent.addItems(list(sai.agents))
        self.profile = QComboBox()
        self.profile.setMinimumWidth(180)
        load = QPushButton(tr("Load"))
        load.clicked.connect(self.load_profile)
        save = QPushButton(tr("Save as profile…"))
        save.clicked.connect(self.save_profile)
        project = self.open_button = QPushButton(tr("Open project folder…"))
        project.setToolTip(tr("Review a folder's .sandbox-ai.json, trust it if you agree, and start in that folder"))
        project.clicked.connect(lambda _=False: self.load_project())
        # Right beside the agent: the model it works with, its own provider or a server of yours (--llm).
        self.model_choice = QComboBox()
        self.model_choice.setMinimumWidth(200)
        self.model_choice.setToolTip(tr("The agent's own provider (cloud), or an LLM server of yours (sandbox-ai "
                                        "llm): --llm NAME[:MODEL], without --model"))
        self.model_only = QCheckBox(tr("only this server"))
        self.model_only.setToolTip(tr("--no-provider-defaults: the agent reaches the LLM server and nothing else"))
        # The picker beside it: every model with search, sorts and its tags (text, code, vision ...): model_picker.py
        from .model_picker import picker_button
        self.model_picker = picker_button(
            self.model_choice, lambda: WL.picker_rows(self.llm_servers, self.agent.currentText(), self.sai),
            lambda _value: self.model_chosen())
        self.llm_servers, self.llm_loading, self.llm_read_at, self.model_seen = [], False, 0.0, None
        self.llm_again, self.llm_host = False, LOCAL  # the host whose servers llm_servers are
        # Where it starts: this machine, or a host of sandbox-ai hosts (its launcher there checks and starts it).
        self.host_choice = HostCombo(sai)
        self.host_known = {}  # {(host, agent): that host's launcher options, or None: could not be read}
        # What it is for (--use-case): sandbox-ai's local-model research's use cases; choosing one sets the pair
        # measured best for it among the chosen server's models (the agent and the model) - the pairs below.
        self.use_case_choice = QComboBox()
        # (as wide as a short name, not as its longest entry: the page's minimum width stays what it was)
        self.use_case_choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.use_case_choice.setMinimumContentsLength(14)
        self.use_case_choice.setAccessibleName(tr("Use case"))
        self.use_case_tip = tr("What the start is for: picks the model and agent sandbox-ai's local-model research "
                               "found best for it among your server's models (--use-case); the pairs below list the "
                               "others, unsafe ones with why")
        self.use_case_choice.setToolTip(safe_tooltip(self.use_case_tip))
        self.use_case_choice.activated.connect(lambda _index: self.use_case_chosen())
        self.use_cases = None  # use_case.recommendations of the servers read (None: none, or no use cases)
        layout.addWidget(flow(self.host_choice, buddy(tr("Agent"), self.agent), self.agent,
                              buddy(tr("Model"), self.model_choice), self.model_choice, self.model_picker,
                              self.model_only, buddy(tr("Use case"), self.use_case_choice), self.use_case_choice,
                              buddy(tr("Profile"), self.profile), self.profile, load, save, project))
        self.host_note = plain_label(role="secondary")
        self.host_note.hide()
        layout.addWidget(self.host_note)
        # The model profile sandbox-ai applies for the model in this agent (model_profile.py): its line, the whole of
        # it in the tooltip, its warnings; --no-llm-profile in the options switches it off.
        self.model_profile_note = plain_label(role="secondary", selectable=True)
        self.model_profile_note.setAccessibleName(tr("Model profile"))
        self.model_profile_note.hide()
        layout.addWidget(self.model_profile_note)
        # More MCP tools than the model's class copes with (sandbox-ai's mcp_budget.py, this machine's count): said
        # below the model with the servers to leave out - a warning, the start goes on.
        self.tool_budget_note = plain_label(role="notice-warn", selectable=True)
        self.tool_budget_note.setAccessibleName(tr("MCP tools for this model"))
        self.tool_budget_note.hide()
        self.tool_budget_token = 0
        layout.addWidget(self.tool_budget_note)
        # What we know of the model in this agent (model_profile_view.KnowledgeBox): works, does not, not known yet.
        from .model_profile_view import KnowledgeBox
        self.knowledge_box = KnowledgeBox()
        layout.addWidget(self.knowledge_box)
        # The use case's pairs for the chosen server: model x harness, best first (use_case_view.PairList).
        from .use_case_view import PairList
        self.use_case_text = plain_label(role="secondary", selectable=True)
        self.use_case_text.hide()
        layout.addWidget(self.use_case_text)
        self.pair_list = PairList()
        self.pair_list.picked.connect(lambda pair: self.use_pair(str(self.use_case_choice.currentData() or ""),
                                                                 pair["server"], pair["model"], pair.get("harness")))
        layout.addWidget(self.pair_list)
        # A preset of the chosen host's catalogue (its sandbox-ai presets, the app's own, yours): sandbox-ai's becomes
        # --preset NAME (with --preset-value for what it asks), the launcher there applies it; the app's own and
        # yours fill in the form's options.
        self.preset_choice = QComboBox()
        self.preset_choice.setMinimumWidth(260)
        self.preset_choice.setToolTip(tr("A preset of the chosen host: sandbox-ai's own there (sandbox-ai presets list), "
                                         "the app's own and yours. What it leaves to you is asked for."))
        self.preset_choice.activated.connect(lambda _index: self.preset_picked())
        self.preset_gallery_button = QPushButton(tr("Gallery…"))
        self.preset_gallery_button.setToolTip(tr("Show the presets of the chosen host, each with a picture of its "
                                                 "board, its score and what it needs"))
        self.preset_gallery_button.clicked.connect(lambda _=False: self.open_preset_gallery())
        self.preset_note = plain_label(role="secondary")
        self.preset_note.hide()
        layout.addWidget(flow(buddy(tr("Preset"), self.preset_choice), self.preset_choice, self.preset_gallery_button))
        layout.addWidget(self.preset_note)
        self.preset_catalogue, self.presets_host, self.presets_reading = PR.Catalogue(), None, None
        self.choices_host, self.choices_read_at, self.choices_token = None, 0.0, 0
        # A secret or VPN profile added or removed (Credentials page): the choosers are read again when shown next.
        from .name_fields import hub
        hub().changed.connect(self.names_changed)
        self.form = OptionsForm(self.options)
        self.form.choices_wanted.connect(self.choices_opened)
        try:
            self.form.apply_policy(sai.forbidden())
        except Exception as _exc:  # noqa: BLE001 - a broken policy is shown on the System page
            applog.swallowed("ui", "LaunchPage.__init__: a broken policy is shown on the System page", _exc)
        # {option: (enabled, tooltip) before} of the options greyed out because the chosen host does not know them:
        # given back as they were (the policy's greying, a GPU this computer lacks) when a host knows them again.
        self.host_greyed = {}
        default = backend.setting("default_agent")
        if default in sai.agents:
            self.agent.setCurrentText(default)
        layout.addWidget(self.form, 1)
        arguments = QHBoxLayout()
        self.agent_args = QLineEdit()
        self.agent_args.setPlaceholderText(tr("arguments for the agent itself, e.g. --model sonnet"))
        arguments.addWidget(buddy(tr("Agent arguments"), self.agent_args))
        arguments.addWidget(self.agent_args)
        layout.addLayout(arguments)
        # The whole start as its command line, to read, edit or paste: taken once it can be read (the fields - and in
        # the window the board - follow at once); a text that cannot be read changes nothing, the reason below it.
        self.preview = self.command = CommandEdit()
        self.preview.setFont(MONO)
        self.preview.setFixedHeight(70)
        self.preview.setAccessibleName(tr("Command line"))
        self.preview.setToolTip(safe_tooltip(tr(
            "The start as its command line: sandbox-ai AGENT [options] [-- the agent's arguments]. Edit or paste a "
            "line here: once it can be read, the fields above (and the Board) show it; a line that cannot be read "
            "changes nothing and says why below.")))
        self.preview.edited.connect(self.line_edited)
        self.preview.entered.connect(self.line_left)
        self.preview.left.connect(self.line_left)
        self.copy_button = QPushButton(tr("Copy command"))
        self.copy_button.setToolTip(tr("Copy the command line of this start (to run it in a terminal)"))
        self.copy_button.clicked.connect(lambda _=False: self.copy_command())
        line = QHBoxLayout()
        line.addWidget(self.preview, 1)
        line.addWidget(self.copy_button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(line)
        # Below the line: why a line as typed is not taken; in the window also what is wrong with the start (the
        # board's errors, the launcher's verdict of its last check) - with the way to the Board view, which lists all.
        self.line_note = plain_label(role="secondary", selectable=True)
        self.line_note.setAccessibleName(tr("What is wrong with the command line or the start"))
        self.line_note.hide()
        # (after the fix of what it says - the Board's verdict - the Board's check again: audit r6 F3)
        self.line_note.update_then = lambda: self.link is not None and self.link.board_page.read_again()
        self.line_text = ""  # the line as typed while it cannot be read (update_preview leaves it to the human)
        self.board_button = QPushButton(tr("Show on the Board"))
        self.board_button.setToolTip(tr("Switch to the Board view of this start: its parts, every finding, and what a "
                                        "start that waits is preparing"))
        self.board_button.clicked.connect(lambda _=False: self.view_wanted.emit("board"))
        self.board_button.hide()
        note_row = QHBoxLayout()
        note_row.addWidget(self.line_note, 1)
        note_row.addWidget(self.board_button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(note_row)
        # Undo and Redo: the board's own (one history for both views), shown in the window only (linked).
        self.undo_button, self.redo_button = QToolButton(), QToolButton()
        self.undo_button.setText(tr("Undo"))
        self.redo_button.setText(tr("Redo"))
        self.undo_button.setToolTip(tr("Undo the last change of this start, wherever it was made (Board or Expert)"))
        self.redo_button.setToolTip(tr("Redo the change undone last"))
        self.undo_redo = widgets.together(self.undo_button, self.redo_button)
        self.undo_redo.hide()
        dry = QPushButton(tr("Dry run"))
        dry.setToolTip(tr("Check the options and show the plan; nothing is started"))
        dry.clicked.connect(self.dry_run)
        self.dry_button = dry
        # One Start: where, and whether as a session (a codename unless one is typed) - widgets.StartControls.
        self.start_controls = StartControls(lambda embedded, session: self.start(session=session, embedded=embedded),
                                            sai, sai.settings() if hasattr(sai, "settings") else None)
        self.session = self.start_controls.name
        write = self.write_button = QPushButton(tr("Save as project configuration…"))
        write.setToolTip(tr("Write .sandbox-ai.json into the first workspace and trust it"))
        write.clicked.connect(self.write_project)
        layout.addWidget(flow(self.undo_redo, dry, self.start_controls, write))
        self.host_choice.chosen.connect(lambda _host: self.host_changed())
        self.agent.currentTextChanged.connect(lambda _agent: self.read_host_options())
        self.form.changed.connect(self.update_preview)
        self.agent.currentTextChanged.connect(self.update_preview)
        self.agent_args.textChanged.connect(self.update_preview)
        self.form.changed.connect(self.show_model)
        self.form.changed.connect(lambda *_: self.show_model_profile())  # its switch, your --llm-param values
        self.form.changed.connect(lambda *_: self.show_use_case())  # --use-case typed in the options
        self.agent.currentTextChanged.connect(lambda _text: self.show_model(force=True))
        self.agent.currentTextChanged.connect(lambda _text: self.apply_agent_options())
        # (the agent's own image looked at in the background as soon as it is shown: Start only reads the answer)
        self.agent.currentTextChanged.connect(lambda _agent: self.look_at_agent_image())
        self.model_choice.activated.connect(lambda _index: self.model_chosen())
        self.model_only.toggled.connect(lambda _on: self.model_chosen())
        self.apply_agent_options()
        self.refresh_profiles()
        self.update_preview()
        self.show_model(force=True)
        self.read_llm_servers()

    # -- the Expert view of the Start page: one start with the Board view (start_link.StartLink) --

    def linked(self):
        """The window linked this view with the Board (self.link): Undo and Redo are the board's, the project's file
        is written by the board's Apply, and what this page kept per agent and project is the board's to keep."""
        board = self.link.board_page
        self.undo_redo.show()
        self.undo_button.clicked.connect(lambda _=False: self.undo_redo_step(False))
        self.redo_button.clicked.connect(lambda _=False: self.undo_redo_step(True))
        board.undo_group.canUndoChanged.connect(self.undo_button.setEnabled)
        board.undo_group.canRedoChanged.connect(self.redo_button.setEnabled)
        self.undo_button.setEnabled(board.undo_group.canUndo())
        self.redo_button.setEnabled(board.undo_group.canRedo())
        self.write_button.setToolTip(tr("Write .sandbox-ai.json into the first workspace and trust it, after showing "
                                        "it and what changes (the Board's Apply)"))
        self.review_button.setToolTip(tr("Show the project's .sandbox-ai.json as this start has it and what changes, "
                                         "then write and trust exactly that (the Board's Apply)"))

    def undo_redo_step(self, redo):
        """Undo or Redo of the one history both views share; what was typed a moment ago is a step of it first."""
        self.link.flush()
        group = self.link.board_page.undo_group
        (group.redo if redo else group.undo)()

    def veil_also(self):
        """What a dialog of this view veils besides it: the Board view and its panels (the same start)."""
        if self.link is None:
            return []
        board = self.link.board_page
        return [board, *board.veil_also()]

    def copy_command(self):
        """Copy command: the command line of the start (as the field shows it) onto the clipboard."""
        if self.link is not None:
            self.link.flush()
            text = self.link.command()
        else:
            text = self.preview.toPlainText()
        from .widgets import copy_to_clipboard, not_copied
        short_notice(self, tr("Command line"), tr("Copied: {command}", command=printable(text)[:300])
                     if copy_to_clipboard(text) else not_copied())
        return text

    def show_line_note(self, text, role="secondary", whole=None, board=False):
        """TEXT below the command line (ROLE: its colour; WHOLE: all of it, in the tooltip), or nothing; BOARD: with
        the way to the Board view, which shows more about it (its findings, what a start waits for)."""
        self.line_note.setText(text)
        self.line_note.setToolTip(safe_tooltip(whole or text) if text else "")
        if self.line_note.property("role") != role:
            self.line_note.setProperty("role", role)
            self.line_note.style().unpolish(self.line_note)
            self.line_note.style().polish(self.line_note)
        self.line_note.setVisible(bool(text))
        self.board_button.setVisible(bool(text) and bool(board) and self.link is not None)

    def line_edited(self, text):
        """The command line was typed into (this page on its own; in the window the link takes it): read whole and
        shown in the fields, or - a text that cannot be read - nothing changes and the reason is shown below it."""
        if self.link is not None:
            return
        from . import board as B
        try:
            host, agent, argv, agent_args = B.parse_command(self.sai, text)
            if host and host != self.host() and self.host_choice.findData(host) < 0:
                raise ValueError(tr("{host} is not a host of sandbox-ai hosts", host=printable(host)))
        except ValueError as exc:
            self.line_text = text
            self.show_line_note(printable_text(exc), "notice-error")
            return
        self.line_text = text
        self.show_line_note("")
        if (host or LOCAL) != self.host():
            self.host_choice.choose(host or LOCAL)
        values, _ = backend.values_from_argv(self.options, argv, backend.canonical_of(self.sai))
        self.agent.setCurrentText(agent)
        self.form.set_values(values)
        self.agent_args.setText(shlex.join(agent_args))

    def line_left(self):
        """Enter in the command line, or the keyboard left it (this page on its own): a line that was read is shown
        as the fields have it now; one that cannot be read stays, with its reason."""
        if self.link is None and not self.line_note.isVisible():
            self.line_text = ""
            self.update_preview()

    # -- the model: the agent's provider or a server of yours (sandbox-ai llm) --

    def read_llm_servers(self):
        """The model servers registered on the host it starts on (sandbox-ai llm list there, and for a host's servers
        their models: llm models NAME), read in the background; again when the page is shown after a while (a server
        added on the Model servers page meanwhile) and when another host is chosen."""
        if "--llm" not in self.form.widgets:
            return
        host = self.host()
        if self.llm_loading:
            self.llm_again = self.llm_loading != host  # the host it is read for is no longer the one chosen
            return
        self.llm_loading, self.llm_again = host, False
        # A read, not work: no owner, so it neither greys out the page's buttons (busy()) nor holds up quitting. Two
        # steps: every registered server at once (llm list), then their models (all asked at once, each briefly).
        background(lambda: self.sai.host_llm_endpoints(host), timeout=90,
                   done=lambda result, error: alive(self) and self.llm_servers_read(host, result, error, asking=True))

    def llm_servers_read(self, host, result, error, asking=False):
        """The servers of HOST read (ASKING: only listed so far - shown, and now asked for their models)."""
        if host != self.host() or self.llm_again:
            self.llm_loading = False
            self.read_llm_servers()  # another host was chosen meanwhile: its servers, never these
            return
        self.llm_read_at, self.llm_host = time.monotonic(), host
        self.llm_servers = result if error is None and isinstance(result, list) else []
        self.show_model(force=True)
        if asking and self.llm_servers:
            listed = list(self.llm_servers)
            background(lambda: self.sai.host_llm_servers(host, listed), timeout=150,
                       done=lambda found, failed: alive(self) and self.llm_servers_read(
                           host, found if failed is None else listed, None))
            return
        self.llm_loading = False

    def showEvent(self, event):  # noqa: N802
        self.host_choice.reload()  # a host added on the Hosts page meanwhile
        super().showEvent(event)
        self.look_at_agent_image()
        if time.monotonic() - self.llm_read_at > 30:
            self.read_llm_servers()
        if self.presets_host != self.host():
            self.refresh_presets()
        if self.choices_host != self.host() or time.monotonic() - self.choices_read_at > 60:
            self.read_host_choices()

    # -- presets of the chosen host --

    def refresh_presets(self):
        """The preset chooser: the chosen host's catalogue (presets.catalogue), the same as the gallery's and the
        wizard's, made in the background (each of sandbox-ai's presets is checked against its options: tenths of a
        second, at the first show of the page too). Another host's sandbox-ai presets are read in the background as
        well (meanwhile what it said last)."""
        host = self.host()
        self.presets_host = host
        self.presets_token = token = getattr(self, "presets_token", 0) + 1

        def make():
            try:
                return PR.catalogue(self.sai, host)
            except Exception as exc:  # noqa: BLE001 - a broken store of yours: the app's own still offered
                return PR.catalogue(self.sai, host, mine=[], problems=[str(exc)])
        background(make, timeout=90, done=lambda catalogue, error: alive(self) and token == self.presets_token
                   and error is None and self.show_presets(host, catalogue))

    def show_presets(self, host, catalogue):
        from .preset_gallery import fill_preset_combo
        self.preset_catalogue = catalogue
        current = self.preset_choice.currentData()
        fill_preset_combo(self.preset_choice, self.preset_catalogue, current)
        self.preset_choice.insertItem(0, tr("(none)"), "")
        if not current or self.preset_choice.findData(current) < 0:
            self.preset_choice.setCurrentIndex(0)
        if host != LOCAL and not self.preset_catalogue.complete and self.presets_reading != host:
            self.presets_reading = host
            background(PR.host_documents, self.sai, host, timeout=90,
                       done=lambda _result, error: alive(self) and self.host_presets_read(host, error))

    def host_presets_read(self, host, error):
        self.presets_reading = None
        if host != self.host():
            return
        if error is not None:
            self.show_preset_note(tr("The presets of {host} could not be read: {error}", host=printable(host),
                                     error=printable_text(error)[-300:]), "notice-warn")
            return
        self.refresh_presets()

    def show_preset_note(self, text, role="secondary"):
        self.preset_note.setText(text)
        self.preset_note.setProperty("role", role)
        self.preset_note.style().unpolish(self.preset_note)
        self.preset_note.style().polish(self.preset_note)
        self.preset_note.setVisible(bool(text))

    def open_preset_gallery(self):
        """The gallery of the chosen host's presets; the one chosen there (and what was filled in) comes here."""
        from .preset_gallery import PresetGallery
        gallery = PresetGallery(self.sai, None, self.agent.currentText(), self.policy_or_empty(), None, self,
                                backend.setting("default_backend"), host=self.host())
        chosen = gallery.result_ if gallery.exec() == gallery.DialogCode.Accepted else None
        widgets.drop_after_exec(gallery)  # (made anew each time)
        if chosen is None:
            return None
        preset, values = chosen
        self.refresh_presets()
        return self.apply_preset(preset, values or {}, start=True)  # (Create: prepared and started, as on the Board)

    def policy_or_empty(self):
        try:
            return self.sai.policy()[0] or {}
        except Exception as _exc:  # noqa: BLE001 - a broken policy is shown on the System page
            applog.swallowed("ui", "LaunchPage.policy_or_empty: a broken policy is shown on the System page", _exc)
            return {}

    def preset_picked(self):
        """A preset chosen in the chooser: sandbox-ai's of another host as it is there now (`presets show NAME
        --json`), then what it leaves to you asked for and applied (apply_preset)."""
        key = self.preset_choice.currentData()
        if not key:
            self.set_option("--preset", "")
            self.set_option("--preset-value", [])
            self.show_preset_note("")
            return None
        try:
            preset = self.preset_catalogue.find(key)
        except ValueError:
            return None
        host = self.host()
        if preset.source == "sandbox-ai" and host != LOCAL:
            self.show_preset_note(tr("Reading {name} on {host}…", name=printable(preset.name), host=printable(host)))
            background(self.sai.host_preset, host, preset.name, owner=self, timeout=60,
                       done=lambda document, error: alive(self) and self.preset_shown(host, preset, document, error))
            return None
        return self.apply_preset(preset)

    def preset_shown(self, host, preset, document, error):
        if host != self.host():
            return None  # another host was chosen meanwhile: never this one's preset there
        if error is None:
            try:
                preset = PR.from_sandbox_ai(self.sai, document, host=host)
            except ValueError as exc:
                self.show_preset_note(printable_text(exc), "notice-warn")
                return None
        return self.apply_preset(preset)

    def set_option(self, long, value):
        widget = self.form.widgets.get(long)
        if widget is None:
            return
        if isinstance(widget, QCheckBox):
            widget.setChecked(bool(value))
        elif isinstance(widget, QComboBox):
            widget.setCurrentText(str(value or ""))
        elif isinstance(widget, (ListField, DeviceField, MultiChoice)):
            widget.set_value(value or [])
        elif isinstance(widget, PathField):
            widget.set_value(value)
        else:
            widget.setText(str(value or ""))

    def apply_preset(self, preset, values=None, start=False):
        """PRESET into the form, its placeholders asked for first (the fill-in form, with what the chosen host has).
        sandbox-ai's: --preset NAME and --preset-value NAME=VALUE (the launcher there applies the preset itself, its
        ruleset and MCP servers too). The app's own and yours: their options replace the form's (the workspace stays);
        MCP servers they define and a ruleset of the project need its file (the Board). START (the gallery's Create):
        in the window it is prepared and started at once; picked in the chooser, Start starts it. True if applied."""
        from .preset_gallery import PlaceholderForm
        from . import board as B
        from . import widgets
        host = self.host()
        if values is None and preset.placeholders:
            form = PlaceholderForm(self.sai, preset, self, agent=self.agent.currentText(), host=host,
                                   folder=self.project if host == LOCAL and self.project else None)
            if widgets.AUTO_ANSWER is None and widgets.exec_dropped(form) != QDialog.DialogCode.Accepted:
                return False
            values = form.values() or {}
        values = values or {}
        if self.link is not None:
            # In the window: the preset becomes the start of both views, as the Board's New from preset makes it (its
            # parts, its own MCP servers and ruleset, what is left to fill in asked by name at the start).
            self.link.flush()
            board = self.link.board_page.new_from_preset(preset, values, start=start)
            if board is None:
                return False
            left = [marker for marker, _ in B.placeholders(board)]
            self.show_preset_note(tr("Still to fill in: {list}", list=", ".join(printable(m) for m in left))
                                  if left else "", "notice-warn" if left else "secondary")
            index = self.preset_choice.findData(preset.key)
            if index >= 0:
                self.preset_choice.setCurrentIndex(index)
            return True
        notes = []
        if preset.agents and self.agent.currentText() not in preset.agents:
            self.agent.setCurrentText(preset.agents[0])
            notes.append(tr("It is for {agents}: {agent} chosen.", agents=", ".join(preset.agents),
                            agent=preset.agents[0]))
        elif preset.agent and preset.agent in self.sai.agents:
            self.agent.setCurrentText(preset.agent)
        # (sandbox-ai's preset of another host only - the presets window lists every host's -: its options taken
        # over, as the app's own; `--preset` there would not find it)
        if preset.source == "sandbox-ai" and host in PR.from_hosts(preset):
            pairs = [f"{name}={values[marker]}" for marker, name in preset.value_names if values.get(marker)]
            self.set_option("--preset", preset.name)
            self.set_option("--preset-value", pairs)
            left = [name for marker, name in preset.value_names if not values.get(marker)
                    and not next((p.optional for p in preset.placeholders if p.marker == marker), False)]
            notes.insert(0, tr("--preset {name}: the sandbox-ai on this computer applies it at the start (its options, "
                               "MCP servers and ruleset); the options here come on top.", name=printable(preset.name))
                         if host == LOCAL else
                         tr("--preset {name}: the sandbox-ai on {host} applies it at the start (its options, MCP "
                            "servers and ruleset); the options here come on top.", name=printable(preset.name),
                            host=printable(host)))
        else:
            board = PR.build(self.sai, preset, None, agent=self.agent.currentText(), values=values)
            kept = self.form.values().get("--workspace") or []
            parsed, _ = backend.values_from_argv(self.options, B.to_argv(self.sai, board, workspaces=False),
                                                 backend.canonical_of(self.sai))
            parsed["--workspace"] = kept
            self.form.set_values(parsed)
            left = [marker for marker, _ in B.placeholders(board)]
            if preset.servers or preset.rules is not None:
                notes.append(tr("Its own MCP servers and ruleset belong in the project's file: create it on the Board "
                                "(New from preset…) to have them; only its options are here."))
        if left:
            notes.append(tr("Still to fill in: {list}", list=", ".join(printable(m) for m in left)))
        self.show_preset_note(" ".join(notes), "notice-warn" if left else "secondary")
        index = self.preset_choice.findData(preset.key)
        if index >= 0:
            self.preset_choice.setCurrentIndex(index)
        self.form.changed.emit()
        return True

    # -- what the chosen host has, for the choosers (--vpn, --kit, --identity, --mcp, --image-variant) --

    def read_host_choices(self, keep=False):
        """The chosen host's VPN profiles, kits, identities, MCP servers, image variants, agents' images and your images
        (backend.host_start_choices), read in the background; a late answer for another host is dropped (a token per
        read). KEEP (a chooser opened): what it offers stays until the answer."""
        host = self.host()
        self.choices_token += 1
        token = self.choices_token
        keep = keep and self.choices_host == host
        self.choices_host = host
        if not keep:
            self.form.set_choices(host, None, {})
        background(self.sai.host_start_choices, host, timeout=180,
                   done=lambda result, error: alive(self) and self.host_choices_read(token, host, result, error))

    def names_changed(self, _kind, host):
        if host == self.choices_host:
            self.choices_read_at = 0.0

    def choices_opened(self):
        """A chooser opened: what the host has, read again unless read a moment ago (or being read)."""
        now = time.monotonic()
        if self.choices_host == self.host() and (now - self.choices_read_at < 3.0
                                                 or now - getattr(self, "choices_asked_at", 0.0) < 3.0):
            return
        self.choices_asked_at = now
        self.read_host_choices(keep=True)

    def host_choices_read(self, token, host, result, error):
        if token != self.choices_token or host != self.host():
            return
        self.choices_read_at = time.monotonic()
        if error is not None:
            found, problems = {}, {long: printable_text(error)[-200:] for long in OptionsForm.HOST_CHOICES}
        else:
            found, problems = result
        self.form.set_choices(host, found, problems)

    # -- the host it starts on --

    def host(self):
        return self.host_choice.current()

    def known_options(self):
        """The options the chosen host's launcher takes (None: this machine, or not known: every option)."""
        host = self.host()
        return None if host == LOCAL else self.host_known.get((host, self.agent.currentText()))

    def host_changed(self):
        """Another host: its launcher's options (read in the background) decide what is offered; paths are that
        host's, typed in; the project's file of this machine is not that host's."""
        host = self.host()
        remote = host != LOCAL
        self.look_at_agent_image()  # (this machine again: its agent's image, in the background)
        workspace = self.form.widgets.get("--workspace")
        if workspace is not None and self.project and self.link is None:  # (linked: the board's folders, as they are)
            if remote and workspace.value() == [self.project]:
                workspace.set_value([])  # this machine's folder is not a folder there
            elif not remote and not workspace.value():
                workspace.set_value([self.project])
        for widget in self.form.widgets.values():
            if hasattr(widget, "set_host"):  # a path's chooser: that host's folders
                widget.set_host(host)
            elif hasattr(widget, "set_local"):  # this computer's devices: offered only here
                widget.set_local(not remote)
        self.form.set_host(host)  # --gpu's kinds and the limits' hints: that host's, not this computer's
        if self.presets_host is not None and self.presets_host != host:
            self.refresh_presets()
        if self.choices_host is not None and self.choices_host != host:
            self.read_host_choices()
        self.host_note.setVisible(remote)
        self.show_host_note()
        if self.llm_host != host:  # the Model choice: that host's model servers, not this machine's
            self.llm_servers = []
            self.show_model(force=True)
            self.read_llm_servers()
        self.read_host_options()
        self.apply_host_options()
        self.show_project_note()
        self.update_preview()

    def show_host_note(self, problem=None):
        host = self.host()
        text = tr("Starts on {host} (over SSH): workspace and mount paths are {host}'s - type them in, nothing of this "
                  "computer is chosen. What its sandbox-ai does not know is greyed out and left out.",
                  host=printable(host))
        if problem:
            text += " " + tr("Its options could not be read: {error}", error=printable_text(problem)[-200:])
        self.host_note.setText(text)

    def read_host_options(self):
        host, agent = self.host(), self.agent.currentText()
        if host == LOCAL or (host, agent) in self.host_known:
            self.apply_host_options()
            return
        self.host_known[(host, agent)] = None  # asked once; until it answers every option is offered
        background(self.sai.host_launch_options, host, agent, timeout=90,
                   done=lambda found, error: alive(self) and self.host_options_read(host, agent, found, error))

    def host_options_read(self, host, agent, found, error):
        self.host_known[(host, agent)] = set(found) if error is None and found else None
        if (host, agent) == (self.host(), self.agent.currentText()):
            if error is not None:
                self.show_host_note(str(error))
            self.apply_host_options()
            self.update_preview()

    def apply_agent_options(self):
        """The options that depend on the agent: Show thinking (--show-thinking) is greyed out, with the reason and
        nothing chosen, for an agent without such a switch (Qwen Code); for the others its tooltip names the agent's
        own switch and default."""
        from . import thinking
        widget = self.form.widgets.get(thinking.OPTION)
        if widget is None:
            return
        agent = self.agent.currentText()
        if not thinking.available(agent):
            if isinstance(widget, QComboBox) and widget.currentText():
                widget.setCurrentText("")
            widget.setEnabled(False)
        elif thinking.OPTION not in self.host_greyed:
            widget.setEnabled(True)
        widget.setToolTip(safe_tooltip(thinking.tooltip(agent) + (
            "" if not thinking.available(agent) else "\n" + tr("Empty: the agent's default ({value})",
                                                              value=thinking.AGENT_DEFAULTS[agent]))))

    def apply_host_options(self):
        """Grey out the options the chosen host's launcher does not know; the others are as they were (what the
        policy greyed out stays so)."""
        known, host = self.known_options(), self.host()
        for long, widget in self.form.widgets.items():
            missing = known is not None and long not in known
            if missing:
                self.host_greyed.setdefault(long, (widget.isEnabled(), widget.toolTip()))
                # (a too-old host: greyed, and a click on it offers that host's update - widgets.set_enabled)
                widgets.set_enabled(widget, False, tr("The sandbox-ai on {host} does not know {option}",
                                                      host=printable(host), option=long))
            elif long in self.host_greyed:
                enabled, tip = self.host_greyed.pop(long)
                widgets.set_enabled(widget, True)  # (its click fix goes)
                widget.setEnabled(enabled)
                widget.setToolTip(tip)  # as it was (escaped when it was set)

    def show_model(self, force=False):
        """The Model choice as the options say (--llm, --no-provider-defaults): after a change of the options, the
        agent (which servers it can use) or the servers."""
        from .wizard import fill_model_combo
        values = self.form.values()
        seen = (str(values.get("--llm") or "").strip(), bool(values.get("--no-provider-defaults")))
        if not force and seen == self.model_seen:
            return
        self.model_seen = seen
        self.model_choice.setEnabled("--llm" in self.form.widgets)
        self.model_picker.setEnabled("--llm" in self.form.widgets)
        fill_model_combo(self.model_choice, self.model_only, self.llm_servers, self.agent.currentText(), self.sai,
                         seen[0], seen[1])
        self.show_model_profile(values)
        self.show_use_case(values, force=True)

    # -- the use case: the pair (model x harness) measured best for it among the server's models --

    def show_use_case(self, values=None, force=False):
        """The Use case choice as --use-case says, and below the model its choice and the pairs of the chosen
        server's models (every server's without one), with the notes for the agent chosen (use_case.py). Greyed out
        with why where there is no --use-case or no use cases (an older sandbox-ai)."""
        from . import use_case as UC
        from .use_case_view import fill_use_cases
        values = self.form.values() if values is None else values
        current = str(values.get(UC.OPTION) or "").strip()
        if not force and current == getattr(self, "use_case_seen", None):
            return  # (another option changed: nothing of the use case's)
        self.use_case_seen = current
        name, model = WL.parse_value(values.get("--llm"))
        endpoints = [e for e in self.llm_servers or [] if isinstance(e, dict)]
        own = [e for e in endpoints if e.get("name") == name]
        found = UC.recommendations(self.sai, own or endpoints, self.host() == LOCAL,
                                   note_agent=self.agent.currentText()) if endpoints else None
        self.use_cases = found
        fill_use_cases(self.use_case_choice, found or [], current)
        knows = UC.OPTION in self.form.widgets and found is not None
        # (too old for it: greyed, and a click on the field offers the update - widgets.set_enabled)
        from . import go_to  # (no server read yet: a click opens the LLM servers page of the start's host)
        host = self.host()
        widgets.set_enabled(self.use_case_choice, knows,
                            tr("No LLM server of yours read yet (LLM servers page), or this sandbox-ai has no use cases "
                               "(sandbox-ai llm recommend)") if UC.OPTION in self.form.widgets else
                            tr("This sandbox-ai has no use cases yet (sandbox-ai llm recommend): update it"),
                            fix=(lambda: go_to.open(self.use_case_choice, "llm", host=host))
                            if UC.OPTION in self.form.widgets else None, tooltip=safe_tooltip(self.use_case_tip))
        chosen = next((entry for entry in found or [] if entry["use_case"] == current), None)
        text = UC.choice_text(chosen) if chosen else ""
        choice = (chosen or {}).get("choice")
        if choice and choice.get("harness") != self.agent.currentText():
            pair = next((p for p in UC.pairs_of(chosen) if (p["server"], p["model"]) ==
                         (choice["server"], choice["model"])), None)
            note = UC.agent_note(pair) if pair else ""
            text = "\n".join(filter(None, [text, note]))
        self.use_case_text.setText(text)
        self.use_case_text.setVisible(bool(text))
        self.pair_list.set(chosen, server=name if own else None, current=(name, model) if model else None)

    def use_case_chosen(self):
        """A use case chosen: --use-case, and its choice - the pair measured best for it among the chosen server's
        models - as the agent and the model (none: only --use-case, the model stays yours)."""
        from . import use_case as UC
        name = str(self.use_case_choice.currentData() or "")
        entry = next((e for e in self.use_cases or [] if e["use_case"] == name), None)
        choice = (entry or {}).get("choice")
        if choice:
            self.use_pair(name, choice["server"], choice["model"], choice.get("harness"))
            return
        widget = self.form.widgets.get(UC.OPTION)
        if widget is not None:
            values = self.form.values()
            values[UC.OPTION] = name
            self.form.set_values(values)
        self.show_use_case()

    def use_pair(self, name, server, model, harness):
        """The pair SERVER:MODEL in HARNESS for the use case NAME on the page: the agent (its form, as a switch of the
        agent brings it), --llm SERVER:MODEL ("only this server" as it was, else on), --use-case NAME."""
        from . import use_case as UC
        if harness and harness in self.sai.agents and harness != self.agent.currentText():
            self.agent.setCurrentText(harness)
        values = self.form.values()
        only = bool(values.get("--no-provider-defaults")) or not str(values.get("--llm") or "").strip()
        try:
            values = WL.form_values(values, WL.choice_of(WL.llm_value(server, model), only))
        except ValueError as exc:
            warn(self, tr("Use case"), printable_text(exc))
            return
        if UC.OPTION in self.form.widgets:
            values[UC.OPTION] = name
        self.form.set_values(values)
        self.show_model(force=True)

    def show_model_profile(self, values=None):
        """The model profile of --llm's model in the chosen agent, below the model (hidden without one): its badge,
        its values (yours marked) in the tooltip, its warnings; off with --no-llm-profile."""
        from . import model_profile as MP
        from . import llm_params as LP
        values = self.form.values() if values is None else values
        name, model = WL.parse_value(values.get("--llm"))
        server = next((e for e in self.llm_servers or [] if isinstance(e, dict) and e.get("name") == name), None)
        model = model.split(",")[0] if model else str((server or {}).get("model") or "")
        profile = MP.lookup(self.sai, model, self.agent.currentText()) if name and model else None
        self.show_tool_budget(model if name else "", values)
        try:  # the box below: what we know of the model in this agent (also: nothing, for a model of no family)
            self.knowledge_box.set(MP.knowledge_of(self.sai, model, self.agent.currentText()) if name else None)
        except Exception as _exc:  # noqa: BLE001 - the page is never broken by it
            applog.swallowed("ui", "the What we know box failed (hidden)", _exc)
            self.knowledge_box.set(None)
        if profile is None:
            self.model_profile_note.hide()
            self.model_profile_note.setText("")
            return
        enabled = not values.get(MP.OPTION)
        params = LP.parse_start(values.get("--llm-param") or [])[0]
        mine = MP.own_keys(params, server, model)
        bad = enabled and profile.get("status") in MP.WARNING_STATUSES
        text = ("! " if bad else "") + MP.badge(profile, enabled)
        shown = MP.warnings(profile)
        self.model_profile_note.setText("\n".join([text, *shown]))
        self.model_profile_note.setToolTip(safe_tooltip("\n".join(MP.details(profile, mine, enabled))))
        self.model_profile_note.setProperty("role", "notice-warn" if bad or shown else "secondary")
        self.model_profile_note.show()

    def show_tool_budget(self, model, values):
        """The MCP tools MODEL would see with the form's --mcp servers against its class's budget, counted by this
        machine's sandbox-ai in the background (its pins for the first workspace, else the catalog's lists): a note
        below the model when they are more (hidden otherwise, and for another host: its launcher says it at the
        start, its Board check too)."""
        self.tool_budget_token += 1
        token = self.tool_budget_token
        servers = [str(s).strip() for s in values.get("--mcp") or [] if str(s).strip()] \
            if isinstance(values.get("--mcp"), (list, tuple)) else []
        if not model or not servers or self.host() != LOCAL:
            self.tool_budget_shown(token, None, None)
            return
        project = self.workspace()
        background(lambda: self.sai.mcp_tool_budget(model, servers, project), owner=self, timeout=60,
                   what="counting the MCP tools of the start's model", done=lambda found, error:
                   self.tool_budget_shown(token, found, error))

    def tool_budget_shown(self, token, found, error):
        from . import model_profile as MP
        if token != self.tool_budget_token:
            return  # (an answer for the form as it was before)
        if error is not None:
            applog.log("DEBUG", "ui", f"the MCP tools of the start are not counted: {printable_text(str(error))[:300]}")
        lines = MP.tool_budget_lines(found) if error is None else []
        self.tool_budget_note.setText("\n".join([*lines, tr(MP.TOOL_TEXTS[5])]) if lines else "")
        self.tool_budget_note.setToolTip(safe_tooltip(MP.tool_budget_details(found)) if lines else "")
        self.tool_budget_note.setVisible(bool(lines))

    def model_chosen(self):
        """A model chosen beside the agent: a server sets --llm NAME[:MODEL] (and --no-provider-defaults with "only
        this server") and empties --model (the launcher refuses it with --llm); the agent's provider takes both away."""
        value = self.model_choice.currentData() or ""
        choice = WL.choice_of(value, self.model_only.isChecked())
        values = WL.form_values(self.form.values(), choice)
        for option in ("--llm", "--no-provider-defaults", "--model"):
            widget = self.form.widgets.get(option)
            if widget is None or option not in values:
                continue
            widget.blockSignals(True)
            try:
                if isinstance(widget, QCheckBox):
                    widget.setChecked(bool(values[option]))
                elif isinstance(widget, QComboBox):
                    widget.setCurrentText(str(values[option] or ""))
                elif isinstance(widget, QLineEdit):
                    widget.setText(str(values[option] or ""))
            finally:
                widget.blockSignals(False)
        self.form.changed.emit()  # the preview, the state kept, and this choice once more

    # -- kept for the next start --

    def attach_state(self, state):
        """The agent and profile chosen, and per project and agent its last options and agent arguments, come back
        at the next start (the workspace follows the project; agent arguments that may be secrets are left out)."""
        self.state = state
        saved = state.section("launch")
        if self.link is not None:
            # The Expert view of the Start page: the start is the board's, kept with the board (its drafts, its host)
            # - only the profile chosen last is this view's own.
            if isinstance(saved.get("profile"), str) and self.profile.findText(saved["profile"]) >= 0:
                self.profile.setCurrentText(saved["profile"])
            self.profile.currentTextChanged.connect(state.schedule)
            state.collect(self.keep_form)
            return
        if saved.get("agent") in self.sai.agents:
            self.agent.setCurrentText(saved["agent"])
        if isinstance(saved.get("profile"), str) and self.profile.findText(saved["profile"]) >= 0:
            self.profile.setCurrentText(saved["profile"])
        if isinstance(saved.get("host"), str):
            self.host_choice.choose(saved["host"])
        self.current_agent = self.agent.currentText()
        self.load_agent_form(self.current_agent)
        self.agent.currentTextChanged.connect(self.agent_switched)
        self.form.changed.connect(state.schedule)
        self.agent_args.textChanged.connect(state.schedule)
        self.profile.currentTextChanged.connect(state.schedule)
        self.host_choice.chosen.connect(lambda _host: state.schedule())
        state.collect(self.keep_form)

    def forms(self):
        """{agent: its last options and agent arguments}: the current project's (what was entered there last), else
        those of no project."""
        if self.project:
            return self.project_entry(self.project)["forms"]
        return self.agent_forms()

    def agent_forms(self):
        """{agent: the options and agent arguments last entered for it}, whatever the project (the form at the
        start, before a project is shown)."""
        saved = self.state.section("launch")
        if not isinstance(saved.get("forms"), dict):
            saved["forms"] = {}
        return saved["forms"]

    def project_forms(self):
        """{project: {"agent": the agent chosen there last, "forms": {agent: options and agent arguments}}}, the
        PROJECTS_KEPT projects shown last; with the window's state (else for this run of the page only)."""
        if self.state is None:
            return self.__dict__.setdefault("unkept_projects", {})
        saved = self.state.section("launch")
        if not isinstance(saved.get("projects"), dict):
            saved["projects"] = {}
        return saved["projects"]

    def project_entry(self, path):
        projects = self.project_forms()
        entry = projects.get(path)
        if not isinstance(entry, dict) or not isinstance(entry.get("forms"), dict):
            entry = projects[path] = {"agent": self.agent.currentText(), "forms": {}}
        return entry

    def kept_form(self, path):
        """(agent, its options and agent arguments) entered last for project PATH, or None (not shown before)."""
        entry = self.project_forms().get(path)
        if not isinstance(entry, dict) or not isinstance(entry.get("forms"), dict):
            return None
        agent = entry.get("agent")
        saved = entry["forms"].get(agent)
        return (agent, saved) if agent in self.sai.agents and isinstance(saved, dict) else None

    def keep_project(self, path):
        """What the form holds now, as project PATH's (its tab is left): shown again when it comes back."""
        entry = self.project_entry(path)
        entry["agent"] = self.agent.currentText()
        entry["forms"][entry["agent"]] = self.form_state()
        projects = self.project_forms()
        projects[path] = projects.pop(path)  # the one left last, last
        while len(projects) > PROJECTS_KEPT:
            projects.pop(next(iter(projects)))
        if self.state is not None:
            self.state.schedule()

    def form_state(self):
        values = self.form.values()
        values.pop("--workspace", None)  # the project's
        return {"options": backend.argv_from_values(self.options, values),
                "arguments": scrub_arguments(self.agent_arguments())}

    def keep_form(self):
        saved = self.state.section("launch")
        if self.link is not None:
            # (the start itself is the board's, kept with it - what was typed here a moment ago first: this runs
            # before the board's drafts are collected)
            self.link.flush()
            saved["profile"] = self.profile.currentText()
            return
        agent = self.agent.currentText()
        saved["agent"], saved["profile"] = agent, self.profile.currentText()
        saved["host"] = self.host()
        self.agent_forms()[agent] = self.forms()[agent] = self.form_state()
        if self.project:
            self.project_entry(self.project)["agent"] = agent

    def agent_switched(self, agent):
        """Another agent: the form keeps this agent's options and shows the other's last ones (if any)."""
        if self.switching:  # the project's own agent shown (show_form): its form follows
            return
        self.forms()[self.current_agent] = self.form_state()
        self.current_agent = agent
        self.load_agent_form(agent)

    def load_agent_form(self, agent):
        saved = self.forms().get(agent)
        if not isinstance(saved, dict):  # not used in this project yet: the agent's last options elsewhere
            saved = self.agent_forms().get(agent)
        if isinstance(saved, dict):
            self.apply_form(saved)

    def apply_form(self, saved):
        """The form as SAVED says ({"options": launcher options, "arguments": agent arguments}); the workspace stays."""
        options = [str(o) for o in saved.get("options", []) if isinstance(o, str)] if isinstance(
            saved.get("options"), list) else []
        arguments = [str(a) for a in saved.get("arguments", []) if isinstance(a, str)] if isinstance(
            saved.get("arguments"), list) else []
        values, _ = backend.values_from_argv(self.options, options, backend.canonical_of(self.sai))
        values["--workspace"] = self.form.values().get("--workspace") or []
        self.form.set_values(values)
        self.agent_args.setText(shlex.join(scrub_arguments(arguments)))

    def show_form(self, agent, saved):
        """AGENT chosen and the form as SAVED says (apply_form): a project's own, not the agent's last elsewhere."""
        if agent in self.sai.agents and agent != self.agent.currentText():
            self.switching = True
            try:
                self.agent.setCurrentText(agent)
            finally:
                self.switching = False
        self.current_agent = self.agent.currentText()
        self.apply_form(saved)

    def set_project(self, path, running=None):
        """Start in the project PATH: its folder becomes the first (and only) workspace, and the form shows that
        project's values - as the tabs switch, each project keeps what was entered for it last. A project shown the
        first time shows what RUNNING ((agent, launcher options, agent arguments) of its session that runs) was
        started with, else, once read, its trusted .sandbox-ai.json's; else the form stays as it is."""
        previous, self.project = self.project, path
        if self.link is not None:
            # The Expert view: the project's board is its start (the window shows that one first). A project with
            # nothing of its own - no file, no change - shows what its session that runs was started with (RUNNING).
            if path and running:
                self.link.board_page.seed_start(path, *running)
            self.show_project_note()
            return
        waiting = self.seeding is not None and self.seeding[0] == previous and \
            self.seeding[1:] == (self.agent.currentText(), self.form_state())
        if previous and previous != path and not waiting:  # (left before its file was read: read again next time)
            self.keep_project(previous)
        if path and previous != path:
            self.show_project_form(path, running, reset=bool(previous))
        widget = self.form.widgets.get("--workspace")
        if widget is not None and self.host() == LOCAL:  # on another host the workspace is a folder there
            widget.set_value([path])
        self.show_project_note()

    def show_project_form(self, path, running=None, reset=False):
        """The form of project PATH (see set_project). RESET (another project was shown before): a project with
        nothing of its own starts from the defaults, never with the last project's mounts, devices or limits."""
        self.seeding = None
        kept = self.kept_form(path)
        if kept is not None:
            self.show_form(*kept)
        elif running:
            agent, options, arguments = running
            self.show_form(agent, {"options": list(options), "arguments": list(arguments)})
        else:  # its trusted file fills the form once read (project_file_read), unless it was changed meanwhile
            if reset:
                self.apply_form({})
            self.seeding = (path, self.agent.currentText(), self.form_state())

    def applied_file(self):
        """The values of the project's trusted .sandbox-ai.json when the launcher applies that file to this start (on
        this machine, the project the first workspace), else {}."""
        if self.host() != LOCAL or not self.project:
            return {}
        workspaces = self.form.values().get("--workspace") or []
        if not workspaces or not same_folder(workspaces[0], self.project):
            return {}
        return self.file_values.get(self.project) or {}

    def show_project_note(self):
        """The note on the project's .sandbox-ai.json; its state is read in a thread (a slow disk)."""
        self.note_token = getattr(self, "note_token", 0) + 1
        if not self.project:
            self.project_note.setText("")
            self.review_button.hide()
            return
        if self.host() != LOCAL:  # this machine's project file does not apply there
            self.project_note.setText("")
            self.review_button.hide()
            return
        token, project = self.note_token, self.project
        background(self.sai.project_state, project, timeout=STATE_WAIT,
                   done=lambda result, error: self.project_note_read(token, project, result, error))

    def project_note_read(self, token, project, result, error):
        if token != self.note_token or project != self.project:
            return
        state = result[0] if error is None else "unreadable"
        if state == "trusted":  # its options: shown in the form of a project shown first, left out of argv()
            background(self.sai.review_project, project, timeout=STATE_WAIT,
                       done=lambda review, error: alive(self) and self.project_file_read(project, review, error))
        else:
            self.file_values.pop(project, None)
        texts = {"none": tr("No .sandbox-ai.json in this project: the options below are all there is."),
                 "trusted": tr("The launcher applies the project's trusted .sandbox-ai.json: the form shows its "
                               "options, the command line carries only what you add or change. To drop one of its "
                               "options, save the form as the project configuration."),
                 "changed": tr("The project's .sandbox-ai.json changed since you trusted it: the launcher refuses "
                               "to start until you review it."),
                 "untrusted": tr("The project's .sandbox-ai.json is not trusted yet: the launcher refuses to start "
                                 "until you review it."),
                 "unreadable": tr("The project's .sandbox-ai.json cannot be read.")}
        self.project_note.setText(tr("Project {path}", path=printable(self.project)) + " · " + texts[state])
        self.project_note.setProperty("role", "notice-warn" if state in ("changed", "untrusted", "unreadable")
                                      else "secondary")
        self.project_note.style().unpolish(self.project_note)
        self.project_note.style().polish(self.project_note)
        self.review_button.setVisible(state in ("changed", "untrusted"))

    def project_file_read(self, project, review, error):
        """The trusted .sandbox-ai.json of PROJECT, read: its values are known (argv), and a project shown the first
        time whose form nobody changed since shows them."""
        if error is not None or review is None or not review.trusted or not review.usable:
            self.file_values.pop(project, None)
            return
        if self.link is not None:  # (the board was read from the file, and its start names every option itself)
            return
        self.file_values[project] = backend.values_from_argv(self.options, review.options,
                                                             backend.canonical_of(self.sai))[0]
        seeding, self.seeding = self.seeding, None
        if seeding is not None and seeding[0] == project == self.project and \
                seeding[1:] == (self.agent.currentText(), self.form_state()):
            self.show_form(review.agent, {"options": review.options, "arguments": review.agent_args})
        self.update_preview()

    def argv(self):
        """The launcher's options of the form; for another host without the ones its launcher does not know (a start
        or dry run refuses those by name first: refused_options). What the project's trusted .sandbox-ai.json sets
        the same is left out: the launcher applies the file itself, and some options given twice are refused (a
        folder mounted twice). In the window (linked): the options of the board's start, which both views show."""
        if self.link is not None:
            from . import board as B
            self.link.flush()
            return B.start_argv(self.sai, self.link.board)[1]
        values = without_file_values(self.options, self.form.values(), self.applied_file())
        return backend.argv_for_host(self.options, values, self.known_options())

    def refused_options(self, title, again=None):
        """True (and said) when options set in the form are unknown to the chosen host's launcher: they would be left
        out, and leaving out a restrictive one (--workspace-ro, --no-provider-defaults) starts a weaker sandbox. The
        warning has "Update sandbox-ai on HOST" beside OK (as the Board's start has it: update_offer); once updated,
        the host's options are read again and AGAIN (the start or dry run) runs."""
        dropped = backend.dropped_options(self.options, self.form.values(), self.known_options())
        if not dropped:
            return False
        host, agent = self.host(), self.agent.currentText()

        def updated():  # (the options the updated host takes, then the start again)
            self.host_known.pop((host, agent), None)
            getattr(self.sai, "forget_host_options", lambda name: None)(host)

            def read(found, error):
                if alive(self):
                    self.host_options_read(host, agent, found, error)
                    if again is not None:
                        again()
            background(self.sai.host_launch_options, host, agent, timeout=90, done=read,
                       what=f"reading which options the sandbox-ai on {host} takes after its update")
        warn(self, title, backend.too_old(tr("The sandbox-ai on {host} does not know these options: {list}. Clear "
                                             "them, or update sandbox-ai there; none is left out without a word.",
                                             host=printable(host), list=", ".join(dropped)), host),
             unlock=updated)
        # (what was read may be from before an update there: read again, for the next try)
        self.host_known.pop((host, agent), None)
        getattr(self.sai, "forget_host_options", lambda name: None)(host)
        self.read_host_options()
        return True

    def preset_images(self):
        """[(label, image)] of the sandbox-ai preset the start names (--preset): its values that stand as a service's
        image (presets: names "image"), as --preset-value gives them, else their defaults."""
        name = str(self.form.values().get("--preset") or "").strip()
        key = self.preset_choice.currentData() if hasattr(self, "preset_choice") else None
        try:
            preset = self.preset_catalogue.find(key) if key else None
        except ValueError:
            preset = None
        if not name or preset is None or preset.source != "sandbox-ai" or preset.name != name:
            return []
        given = dict(str(pair).partition("=")[::2] for pair in self.form.values().get("--preset-value") or [])
        names = dict(preset.value_names)
        found = []
        for placeholder in preset.placeholders:
            if getattr(placeholder, "names", "") != "image":
                continue
            value = str(given.get(names.get(placeholder.marker, ""), "") or placeholder.default or "").strip()
            if value:
                found.append((preset.text(placeholder.label), value))
        return found

    def services_unchecked(self, title, then):
        """True when the start must not go on now: its services (--service, the images a sandbox-ai preset's values
        name) are checked against your images on the chosen host first - read in the background, then THEN runs - or
        one names an image that is none of yours (said, naming the service, with the Images page offered)."""
        from . import board as B
        form = getattr(self, "form", None)  # (a page made without its form, as tests do: nothing to check)
        specs = list(form.values().get("--service") or []) if form is not None else []
        images_named = self.preset_images() if form is not None else []
        if not specs and not images_named:
            return False
        host, wanted = self.host(), (self.host(), tuple(specs), tuple(images_named))
        if getattr(self, "services_checked", None) == wanted:
            self.services_checked = None  # (once: the next start reads them again)
            return False

        def images():
            """Your images on HOST and the images of sandbox-ai's own Containerfiles there (built when the start
            needs one: prerequisites)."""
            rows = self.sai.user_images(host)
            try:
                templates = {str(row.get("image")) for row in self.sai.service_templates(host)}
            except Exception as _exc:  # noqa: BLE001 - none of its own known: checked as yours
                applog.swallowed("ui", "LaunchPage.services_unchecked: sandbox-ai's own templates", _exc)
                templates = set()
            return rows, templates

        def read(result, error):
            if not alive(self) or host != self.host():
                return
            rows, templates = result if error is None and isinstance(result, tuple) else (None, set())
            if error is not None or not isinstance(rows, list):
                error = printable_text(error)[-300:] if error is not None else "?"
                warn(self, title, tr("Your images on this computer could not be read (sandbox-ai images list), so "
                                     "the services' images are not checked: {error}", error=error) if host == LOCAL
                     else tr("Your images on {host} could not be read (sandbox-ai images list), so the services' "
                             "images are not checked: {error}", host=printable(host), error=error))
                return
            mine = {str(row.get("name")) for row in rows if isinstance(row, dict)}
            problems = B.service_image_problems(self.sai, specs, mine, templates)
            problems += [tr("The preset's value \u201c{label}\u201d is {image}, none of your images (your images: "
                            "{mine}): choose one of yours, or add it (Images page, Your images).", label=label,
                            image=printable(image), mine=B.your_images_text(mine))
                         for label, image in images_named if image not in mine and image not in templates]
            if problems:
                applog.log("INFO", "start", "not started yet: a service's image is none of yours: "
                           + "; ".join(applog.redact(text)[:200] for text in problems))
                from . import fix_step
                missing = [image for image in B.service_images(self.sai, specs) if image not in mine
                           and image not in templates] + \
                    [image for _label, image in images_named if image not in mine and image not in templates]

                def again():  # (added: read once more - the next one is offered then - and the start goes on)
                    if alive(self) and not self.services_unchecked(title, then):
                        then()
                fix_step.offer_images(self, self.sai, host, title, "\n".join(problems), missing, again,
                                      open_images=self.images_wanted.emit,
                                      runner=lambda *args, **kwargs: background(*args, **kwargs))
                return
            self.services_checked = wanted
            then()
        background(images, owner=self, timeout=120, done=read,
                   what=f"reading the images for services on {host} (sandbox-ai images list, templates)")
        return True

    def require_workspace(self, title):
        """True when the start names its workspace. An empty field would make the launcher take the directory the
        app (or, on another host, the SSH login) runs in - often HOME - as the writable /work: on this machine the
        project folder chosen above fills it in (said), otherwise it is chosen right here (the chooser of the start's
        host) - cancelled, nothing starts."""
        if self.workspace():
            return True
        widget = self.form.widgets.get("--workspace")
        if self.host() == LOCAL and self.project and widget is not None and os.path.isdir(self.project):
            widget.set_value([self.project])
            self.update_preview()
            self.project_note.setText(tr("The workspace was empty: the project folder {path} is the workspace.",
                                         path=printable(self.project)))
            return True
        # The folder chosen right here, on the start's host (this computer's file dialog, another host's folders) - and
        # the start goes on with it: no box that only names the tab Workspace (dead-end round R02). Cancelled: nothing.
        folder = str(RC.choose_folder(self, self.host(), tr("{title}: which folder does the agent work on (/work)?",
                                                            title=title), "project", sai=self.sai) or "").strip()
        if not folder or widget is None:
            applog.log("INFO", "start", f"{title}: no workspace chosen, nothing started")
            return False
        widget.set_value([folder])
        self.update_preview()
        return True

    def workspace(self):
        """The first workspace of the form, or None."""
        values = self.form.values().get("--workspace") or []
        first = next((w.strip() for value in values for w in str(value).split(",") if w.strip()), None)
        return first

    def agent_arguments(self):
        try:
            return shlex.split(self.agent_args.text())
        except ValueError:
            return []

    def update_preview(self):
        """The command line of the start in its field. In the window (linked) it is the board's, shown by the link;
        a line being typed that cannot be read yet, or that means this very start, is left to the human."""
        if self.link is not None:
            return  # (the link shows the board's line when the board changed: show_board)
        args = self.agent_arguments()
        # (the same start from this machine's shell: on another host with `hosts run HOST --`)
        text = start_link.command_text(self.agent.currentText(), self.argv(), args, self.host())
        typed = self.line_text
        if typed and self.preview.hasFocus():
            from . import board as B
            try:
                host, agent, argv, agent_args = B.parse_command(self.sai, typed)
                same = (host or LOCAL, agent, backend.argv_from_values(self.options, backend.values_from_argv(
                    self.options, argv, backend.canonical_of(self.sai))[0]), agent_args) == \
                    (self.host(), self.agent.currentText(), backend.argv_from_values(self.options, self.form.values()),
                     args)
            except ValueError:
                same = True  # (not read yet: the human mends it)
            if same:
                return
        self.preview.show_text(text)

    def refresh_profiles(self):
        self.profile.clear()
        self.profile.addItems(sorted(self.sai.profiles()))

    def set_from_argv(self, agent, argv, agent_args=()):
        values, unknown = backend.values_from_argv(self.options, argv, backend.canonical_of(self.sai))
        if self.link is not None:
            # In the window: the whole start onto the board (one step of Undo); what this version does not know is
            # kept there on the part Other options, not left out.
            self.link.flush()
            self.link.board_page.take_start(agent, list(argv), list(agent_args))
            return
        self.agent.setCurrentText(agent)
        self.form.set_values(values)
        self.agent_args.setText(shlex.join(agent_args))
        if unknown:
            warn(self, tr("Options not shown"), tr(  # (no one waits for its OK: called from callbacks too)
                "These are not options of this sandbox-ai version and were left out:") + "\n" + " ".join(unknown))

    def load_profile(self):
        name = self.profile.currentText()
        profile = self.sai.profiles().get(name)
        if profile:
            host = profile.get("host") if isinstance(profile.get("host"), str) else LOCAL
            if not self.host_choice.choose(host):
                warn(self, tr("Profile"), tr("The profile {name} starts on {host}, which is not a host of sandbox-ai "
                                             "hosts (any more): the host stays as chosen.", name=printable(name),
                                             host=printable(host)))
            # A profile without a workspace keeps the project's: else the start would run in whatever folder the
            # terminal opens in (the launcher's default workspace is the current directory).
            kept = self.form.values().get("--workspace") or []
            options = [str(option) for option in profile.get("options", [])]
            if self.link is not None and kept and "--workspace" not in backend.values_from_argv(
                    self.options, options, backend.canonical_of(self.sai))[0]:
                options += [token for folder in kept for token in ("--workspace", folder)]
            self.set_from_argv(profile.get("agent", "claude"), options, profile.get("agent_args", []))
            if self.link is None and kept and not self.form.values().get("--workspace"):
                self.form.widgets["--workspace"].set_value(kept)

    def save_profile(self):
        name, ok = QInputDialog.getText(self, tr("Save profile"), tr("Name of the profile:"),
                                        text=self.profile.currentText())
        if ok and name.strip():
            self.sai.save_profile(name.strip(), self.agent.currentText(), self.argv(), self.agent_arguments(),
                                  host=self.host())
            self.refresh_profiles()
            self.profile.setCurrentText(name.strip())

    def load_project(self, directory=None):
        """Review a folder's .sandbox-ai.json (written there by whoever could write the folder, the agent
        too) and trust exactly the bytes shown if the human agrees. The file's options are never copied into
        the form: the launcher applies a trusted file itself when the folder is the first workspace, and
        refuses it if it changes afterwards. With another host chosen: a folder there, reviewed and trusted by that
        host's sandbox-ai (load_project_on_host). In the window (linked): the Board's own - a folder opened is opened
        as the project's board (Open project folder…), the project's own file is shown and trusted by Apply."""
        if self.link is not None:
            board = self.link.board_page
            self.link.flush()
            if directory and same_folder(directory, board.directory):
                return board.apply()
            if board.open_request is not None and self.host() == LOCAL and not directory:
                return board.open_request()
            return board.open_project(directory)
        if self.host() != LOCAL:
            self.load_project_on_host(directory)
            return None
        directory = directory or choose_folder(self, tr("Project folder with .sandbox-ai.json"), "project")
        if not directory:
            return False
        try:
            review = self.sai.review_project(directory)
        except FileNotFoundError:
            warn(self, tr("No project configuration"), tr("{path} has no .sandbox-ai.json.", path=printable(directory)))
            return False
        except (OSError, ValueError) as exc:
            warn(self, tr("No project configuration"), printable_text(exc))
            return False
        lines = [tr("Agent: {agent}", agent=printable(review.agent or "?"))]
        if review.widening:
            lines.append(tr("It widens what the sandbox may do or see:"))
            lines += [f"  {name} {value}".rstrip() for name, value in review.widening]
        if review.workspaces:
            lines.append(tr("Further workspaces: {list}", list=", ".join(printable(w) for w in review.workspaces)))
        if review.agent_args:
            lines.append(tr("Agent arguments: {list}", list=" ".join(printable(a) for a in review.agent_args)))
        if not review.usable:
            warn(self, tr("This project configuration cannot be used"),
                 "\n".join([*(printable_text(problem) for problem in review.problems), "", *lines]), details=review.text())
            return False
        if not review.trusted:
            state = (tr("{path} changed since you trusted it.", path=printable(review.path)) if review.changed else
                     tr("{path} is not trusted yet.", path=printable(review.path)))
            intro = state + "\n\n" + tr("Trust exactly this content (see the details: the changes against the version "
                                         "you trusted last, and the whole file)? The launcher refuses the file if it "
                                         "changes afterwards.")
            # Every key is named and what weakens marked; the details diff against the version trusted LAST.
            question, details = PT.question(self.sai, directory, review.document, intro,
                                            new_text=review.data.decode("utf-8", "replace"))
            # Trusting outlives this start (every later start of the project gets the file's options): asked first.
            if not ask_first(self, "project-trust", tr("Review the project configuration"), question, tr("Trust"),
                             details=details):
                return False
            try:
                self.sai.trust_project(review)
            except (OSError, ValueError) as exc:
                warn(self, tr("Not trusted"), printable_text(exc))
                return False
        # Its tab first (the project left keeps what was entered there), then the form shows the file's values.
        self.opened.emit(str(directory))
        project = self.project if same_folder(self.project, directory) else str(directory)
        self.file_values[project] = backend.values_from_argv(self.options, review.options,
                                                             backend.canonical_of(self.sai))[0]
        self.seeding = None
        self.show_form(review.agent, {"options": review.options, "arguments": review.agent_args})
        self.form.widgets["--workspace"].set_value([project])
        short_notice(self, tr("Project configuration"), tr("Trusted: {path}. The form starts in that folder; the "
                                                           "launcher applies the file's options itself.",
                                                           path=printable(review.path)))
        self.show_project_note()
        return True

    def load_project_on_host(self, directory=None):
        """A project folder on the chosen host (chosen from its folders, from the form's first workspace): its
        .sandbox-ai.json reviewed through that host's sandbox-ai as a file of this machine is (every key, what weakens,
        the changes against the version trusted last; host_trust) and trusted exactly as shown after a yes; then the
        form starts in that folder there."""
        host = self.host()
        if not directory:  # chosen from that host's folders (remote_chooser), starting at the first workspace
            workspaces = self.form.values().get("--workspace") or []
            directory = RC.choose_folder(self, host, tr("Project folder with .sandbox-ai.json"), "project",
                                         start=str(workspaces[0]) if workspaces else "", sai=self.sai)
            if not directory:
                return
        directory = (directory or "").strip()
        path = PT.config_path(directory)
        if path is None:
            warn(self, tr("No project configuration"), tr("Give the absolute path of a folder on {host}.",
                                                          host=printable(host)))
            return
        folder = path[:-len("/.sandbox-ai.json")] or "/"
        from .host_trust import review_and_trust

        def done(trusted, document):
            if not trusted or host != self.host():
                return
            agent = (document or {}).get("agent")
            self.set_from_argv(agent if agent in self.sai.agents else self.agent.currentText(),
                               ["--workspace", folder])
            short_notice(self, tr("Project configuration"), on_host(host, tr(
                "Trusted: {path}. The form starts in that folder; the launcher applies the file's options itself.",
                path=printable(path))))
        review_and_trust(self, self.sai, host, path, done=done, source=self.open_button)

    def dry_run(self):
        """The launcher's plan, nothing started: on the chosen host by its own launcher. In the window (linked): the
        board's dry run - the same start, the same check."""
        if self.link is not None:
            self.link.flush()
            return self.link.board_page.dry_run(also=self.dry_button)
        if self.refused_options(tr("Dry run"), self.dry_run) or not self.require_workspace(tr("Dry run")):
            return
        asked = self.dry_run_asked()
        background(self.sai.host_dry_run, self.host(), self.agent.currentText(), self.argv(), owner=self,
                   source=self.dry_button, timeout=120,
                   done=lambda result, error: self.dry_run_done(result, error, asked))

    def dry_run_asked(self):
        """What a dry run is asked for (widgets.dry_run_answer): the agent and options, the host, the time."""
        return "form", (self.agent.currentText(), self.argv()), self.host(), time.strftime("%H:%M:%S")

    def dry_run_done(self, result, error, asked=None):
        """The launcher's plan (or refusal); one for a form changed meanwhile, or another host chosen, is said to be
        out of date, with the host and time it is from (R2-20)."""
        suffix, note = widgets.dry_run_answer(asked, self.dry_run_asked()) if asked is not None else ("", "")
        lead = note + "\n\n" if note else ""
        plan, message = result if error is None else (None, str(error))
        if isinstance(error, backend.HostUnreachable):  # no answer of that host: no refusal of its launcher
            warn(self, tr("{host} does not answer", host=printable(error.host)), lead + printable_text(message))
            return
        if plan is None:
            warn(self, tr("The launcher refused these options") + suffix, lead + printable_text(message),
                 unlock=self.dry_run)
            return
        show_text(self, tr("Plan (dry run)") + suffix,
                  lead + (printable_text(message) + "\n\n" if message else "") + json.dumps(plan, indent=2))

    def prerequisite_argv(self):
        return self.argv()

    def prerequisite_agent(self):
        return self.agent.currentText()

    def prerequisite_own_servers(self):
        """The MCP servers the workspace's project file defines (the launcher reads it at the start): nothing to add."""
        folder = self.workspace() if self.host() == LOCAL else None
        try:
            with open(os.path.join(folder, ".sandbox-ai.json"), "rb") as stream:
                document = json.loads(stream.read(1 << 20))
        except (OSError, TypeError, ValueError, RecursionError):
            return set()
        servers = document.get("mcp_servers") if isinstance(document, dict) else None
        return {name for name in servers if isinstance(name, str)} if isinstance(servers, dict) else set()

    def prerequisite_context(self):
        return (self.host(), self.agent.currentText(), str(self.workspace() or ""))

    def folder_made(self, then):
        """True when the workspace is there (or is another host's); else, after a short question, it is made (with
        the folders above it, checked as a start checks a workspace) and THEN runs - False meanwhile. A start used to
        end in "[Errno 2] No such file or directory" for a folder not made yet."""
        folder = self.workspace() if self.host() == LOCAL else None
        folder = os.path.expanduser(folder) if folder else None
        if not folder or os.path.isdir(folder) or os.path.lexists(folder):
            return True  # (a file or a link there: the launcher says why it is refused)
        if not confirm(self, tr("Create the folder"), tr(
                "This folder does not exist yet: {list}\n\nCreate it (with the folders above it) and go on?",
                list=printable(folder)), tr("Create")):
            return False

        said = []  # the launcher's warnings of a risky folder you chose (made all the same: you decide)

        def made(result, error):
            if error is not None:
                from . import root_fix  # (below a folder of root's: made with sudo after one question, then on)
                if not root_fix.offered_for(self, self.sai, LOCAL, error, tr("Create the folder"), then):
                    warn(self, tr("Not created"), printable_text(error))
                return
            from . import applog
            if said and applog.notes_shown():  # (what a risky folder means: a note of what worked, debug mode only)
                from . import board as B
                warn(self, tr("Created, with a warning"), B.path_warnings(said), modal=False)
            then()
        background(self.sai.create_folders, [folder], said, owner=self, work=True, timeout=60, done=made)
        return False

    def log_start(self, session, embedded):
        """What Start was asked: the agent, host, session, workspace, where and the options (secrets masked)."""
        workspace = self.workspace()
        try:
            argv = self.argv()
            options = applog.argv_text(argv, 1500) or "-"
            if not workspace and "--workspace" in argv[:-1]:  # (the project chosen fills an empty field)
                workspace = argv[argv.index("--workspace") + 1]
        except Exception as exc:  # noqa: BLE001 - the start itself says what is wrong with them
            options = f"(not read: {applog.error_text(exc)})"
        applog.log("INFO", "start", f"Start: {self.agent.currentText()} on {printable(self.host())}"
                   + (f" as session {printable(session)}" if session else "") + f", workspace "
                   f"{printable(workspace or '-')}, " + ("in a tab of the app" if embedded else "where the "
                                                         "settings say") + f", options {options}")

    def start(self, session=None, embedded=False):
        if self.link is not None:
            # The Expert view of the Start page: the board's start - one start, whichever view it is started from
            # (what was typed a moment ago is on the board first). What it waits for is shown on the Board.
            return self.link.start(embedded=embedded, session=session)
        self.log_start(session, embedded)
        self.starting_session = session or None  # (the login check asks whether that session has a login of its own)
        if self.refused_options(tr("Not started"), lambda: self.start(session, embedded)) or \
                not self.require_workspace(tr("Not started")):
            applog.log("INFO", "start", "not started: the options or the workspace are refused (the message says why)")
            return False
        if self.services_unchecked(tr("Not started"), lambda: self.start(session, embedded)):
            applog.log("INFO", "start", "the start waits: its services' images are checked against your images first "
                                        "(or one is none of yours: said)")
            return False
        if not self.folder_made(lambda: self.start(session, embedded)):
            applog.log("INFO", "start", "the start waits: its workspace is made first (or was not)")
            return False
        # What the options need on the host (an identity, an image variant, a VPN profile, MCP servers) made first;
        # then the start goes on by itself.
        if self.check_prerequisites(then=lambda: self.start(session, embedded)):
            applog.log("INFO", "start", "the start does not go on now: what it needs on the host is read, made or "
                                        "missing (the prerequisites' lines say which: it goes on by itself once "
                                        "made, not when something is missing)")
            return False
        # Last: is a session of that name there already (here or on the chosen host)? The same agent's that runs: its
        # terminal; anything else in the way is said first, with what can be done (session_start.py).
        context = self.prerequisite_context()

        def unchanged():
            return self.prerequisite_context() == context
        if session and self.session_in_the_way(session, embedded, lambda name: unchanged() and self.start_now(
                name, embedded), same=unchanged):
            applog.log("INFO", "start", f"the start waits: what is there under the session name {printable(session)} "
                                        "is looked up first (or was said)")
            return False
        return self.start_now(session, embedded)

    def start_now(self, session, embedded):
        """The start itself, once every check passed: its command in a terminal (a tab of the app or a window)."""
        try:
            host, agent = self.host(), self.agent.currentText()
            if session and not backend.session_of_start(self.argv(), session):
                applog.log("INFO", "start", "the start is a probe (--probe) or a dry run: it starts no session, so it "
                                            f"goes without the session name {printable(session)}")
                session = None
            ended = self.start_watch(host, agent, session, embedded,
                                     lambda name: self.start(name, embedded)) if embedded else None
            if host != LOCAL:  # ssh -tt there: its tmux keeps an interactive start when the tab closes
                argv = self.sai.host_launch_argv(host, agent, self.argv(), self.agent_arguments(), session)
                title = f"{printable(host)}: {agent}" + (f" ({session})" if session else "")
                self.start_terminal(argv, title, embedded, None, ended=ended)
                self.session_started(session)
                return True
            argv = self.sai.launch_argv(agent, self.argv(), self.agent_arguments(), session)
            title = f"{agent}" + (f" ({session})" if session else "")
            self.start_terminal(argv, title, embedded, self.workspace(), ended=ended)
            self.session_started(session)
        except Exception as exc:  # noqa: BLE001 - a start that cannot be run is a message, the window stays
            applog.log("WARNING", "start", f"the start failed: {applog.error_text(exc)}")
            warn(self, tr("Not started"), printable_text(exc))
            return False
        return True

    def start_in_app(self):
        """In a terminal tab, not as a session (kept for callers)."""
        return self.start(embedded=True)

    def start_session(self):
        """As a session, where the Start controls say (kept for callers)."""
        self.start_controls.as_session.setChecked(True)
        return self.start_controls.start()

    def write_project(self):
        if self.link is not None:  # the board's Apply: the same file, shown with what changes, written and trusted
            self.link.flush()
            return self.link.board_page.apply()
        document, main = self.sai.project_document(self.agent.currentText(), self.options, self.form.values(),
                                                   self.agent_arguments())
        if not main and not self.workspace() and self.require_workspace(tr("Project configuration")):
            # (the folder the file is written into: chosen right here, then on - dead-end round R02)
            document, main = self.sai.project_document(self.agent.currentText(), self.options, self.form.values(),
                                                       self.agent_arguments())
        if not main:
            return
        if self.host() == LOCAL and not self.folder_made(self.write_project):
            return
        intro = tr("Write {path} with this content and trust exactly it? The details show the changes against the "
                   "version you trusted last, and the whole file.", path=f"{main}/.sandbox-ai.json")
        if self.host() != LOCAL:  # written and trusted on that host (its SFTP, its `wizard trust`)
            from . import host_project
            host_project.ask_and_write(self, self.sai, self.host(), main, document, intro, source=self.write_button)
            return
        question, details = PT.question(self.sai, main, document, intro)
        # Trusted, the file's options apply at every start there without a question: asked first (the policy of
        # project-trust), Cancel the default.
        if ask_first(self, "project-trust", tr("Write and trust"), question, tr("Write and trust"),
                     details=details):  # the folder may be slow (a network file system): in a thread
            background(self.sai.write_project, main, document, owner=self, work=True, timeout=60,
                       done=self.project_written)

    def project_written(self, path, error):
        if error is not None:
            warn(self, tr("Not written"), printable_text(error))
            return
        short_notice(self, tr("Project configuration"), tr("Written and trusted: {path}", path=printable(path)))
        self.show_project_note()  # trusted now: its values are read again
