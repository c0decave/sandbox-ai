"""A part of pages.py (see PAGES_PARTS: the parts run in its namespace, in order, as if their text stood in it). What an answer says and the Statistics page."""
from __future__ import annotations


# How sandbox-ai refuses an answer to a question it has no open question of (approvals.NO_OPEN_QUESTION, the same on
# every host's sandbox-ai: a test keeps them equal): answered elsewhere, withdrawn, or its sandbox ended.
NO_OPEN_QUESTION = "no open question "


def question_gone(output):
    """True when sandbox-ai's OUTPUT of an answer says it has no open question of that ID (NO_OPEN_QUESTION)."""
    return NO_OPEN_QUESTION in str(output or "")


def GONE_TEXT():  # noqa: N802 - a text, translated when it is said
    return tr("No longer open: it was answered elsewhere, withdrawn or its sandbox ended. Nothing to answer.")


# How sandbox-ai's answer begins the line that says it closed a question instead of allowing it (the name does not
# exist): approvals.CLOSED_NOTE, the same on every host's sandbox-ai (a test keeps them equal).
CLOSED_NOTE = "denied for the run: "


def closed_note(output):
    """What sandbox-ai's OUTPUT of an allow says after CLOSED_NOTE (approvals.closed_note), or None."""
    for line in str(output or "").splitlines():
        if line.strip().startswith(CLOSED_NOTE):
            return line.strip()[len(CLOSED_NOTE):]
    return None


def kind_note(decision):
    """The note line after an answer for a whole kind: what the run does with the rest of its kind from now on."""
    return tr("Allowed: every question of this kind in this run, the open ones and the rest of it, passes without a "
              "question.") if decision == "allow" else \
        tr("Refused: every question of this kind in this run, the open ones and the rest of it, is refused without a "
           "question.")


def kind_host_note(host, out=""):
    """The note line after the host answer: what the run and the project do with the pushes to HOST from now on; OUT is
    what sandbox-ai said (it says when the project file could not be written)."""
    failed = [line for line in str(out).splitlines() if "not kept for the project" in line]
    if failed:
        return tr("Allowed for this run: every push to {host} passes without a question. Not kept for the project: "
                  "{why}", host=printable(host), why=printable_text(failed[0])[:300])
    return tr("Allowed: every push to {host} passes without a question, in this run and in every later start of this "
              "project (kept in its project file).", host=printable(host))


def answered_note(decision, scope, kind=None):
    """The note line after an answer, naming its scope: "Allowed once." / "Allowed for this run (until this sandbox
    stops)." / "Allowed always (this project, later starts too)." / "Blocked always." - the question itself is in
    the table. A name allowed (KIND dns) says what it opened: HTTPS (port 443) of its addresses."""
    if decision == "allow" and kind == "dns":
        return answered_note(decision, "run" if scope == "once" else scope) + " " + HTTPS_ONLY_NOTE()
    if decision == "allow":
        return {"once": tr("Allowed once."), "run": tr("Allowed for this run (until this sandbox stops)."),
                "always": tr("Allowed always (this project, later starts too).")}.get(
            scope, tr("Allowed ({scope}).", scope=printable(str(scope or ""))))
    if decision == "deny":
        return {"once": tr("Refused once."), "run": tr("Refused for this run."), "always": tr("Blocked always.")}.get(
            scope, tr("Refused ({scope}).", scope=printable(str(scope or ""))))
    return tr("Done.")


class StatisticsPage(QWidget):
    """What the logs of a project say: model calls and tokens, hosts, credentials, pushes, refusals,
    processes, MCP tool calls. On a host of `sandbox-ai hosts`: `sandbox-ai logs DIR --json` (or --project PATH)
    there, over SSH, for a folder of that host typed in."""

    def __init__(self, sai):
        super().__init__()
        self.sai = sai
        layout = QVBoxLayout(self)
        from .host_choice import HostChooser
        self.hosts = HostChooser(sai, tr("The logs of this machine, or of a host (over SSH)"))
        self.hosts.changed.connect(lambda _host: self.host_changed())
        layout.addWidget(self.hosts)
        top = QHBoxLayout()
        self.directory = QComboBox()
        self.directory.setAccessibleName(tr("Logs"))
        compact_combo(self.directory, 30)  # long log folders: elided here, whole in the list
        self.directory.currentIndexChanged.connect(self.load)
        self.directory.activated.connect(self.listed_chosen)
        browse = QPushButton(tr("Other folder…"))
        browse.clicked.connect(self.browse)
        refresh = QPushButton(tr("Refresh"))
        refresh.clicked.connect(lambda: self.refresh_directories())
        # A report of every run of the log folder shown: statistics, network and the security report (sandbox-ai
        # report --log-dir DIR), as PDF, HTML or Markdown.
        self.report_button = QPushButton(tr("Report…"))
        self.report_button.setAccessibleName(tr("Report"))
        self.report_button.setToolTip(tr("One report of every run of this log folder: statistics, every destination "
                                         "and why it was allowed or refused, and a security report of what was not "
                                         "allowed - as PDF, HTML or Markdown (sandbox-ai report --log-dir)"))
        self.report_button.clicked.connect(lambda _=False: self.report())
        from PySide6.QtWidgets import QCheckBox
        self.project_folder = QCheckBox(tr("a project folder (its default log folder)"))
        self.project_folder.setToolTip(tr("The folder chosen is a project: its log folder, as the wizard gave it, is "
                                          "read (sandbox-ai logs --project PATH)"))
        self.project_folder.setVisible(False)
        self.project_folder.toggled.connect(lambda _=False: self.load())
        for widget in (QLabel(tr("Logs")), self.directory, browse, refresh, self.report_button, self.project_folder):
            top.addWidget(widget)
        top.addStretch()
        layout.addLayout(top)
        self.summary = plain_label()
        layout.addWidget(self.summary)
        grid = QGridLayout()
        holder = QWidget()
        holder.setLayout(grid)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(holder)
        layout.addWidget(scroll, 1)
        self.tables = {}
        sections = (
            ("models", tr("Model calls"), [tr("Model"), tr("Calls"), ""], (1,)),
            ("tokens", tr("Tokens"), [tr("Kind"), tr("Tokens"), ""], (1,)),
            ("hosts", tr("HTTP requests per host"), [tr("Host"), tr("Requests"), ""], (1,)),
            ("credentials", tr("Credentials sent (header names only)"), [tr("Header"), tr("Host"), tr("Count")], (2,)),
            ("refused", tr("Refused connections"), [tr("What"), tr("Count")], (1,)),
            ("programs", tr("Programs started"), [tr("Program"), tr("Count"), ""], (1,)),
            ("tools", tr("MCP tool calls (all servers)"), [tr("Server"), tr("Tool"), tr("Calls"), tr("Refused")], (2, 3)),
            ("spend", tr("Model spend (sandbox-ai spend)"), [tr("Model"), tr("Cost"), tr("Requests"), tr("Tokens"), ""],
             (2, 3)),
        )
        # (the counts with their thousands separated - 12.345.678 tokens -, right-aligned and sorted as numbers)
        for index, (key, title, headers, numeric) in enumerate(sections):
            box = QGroupBox(title)
            box_layout = QVBoxLayout(box)
            # The bars take the rest of the width; a table without bars: its first text column.
            stretch = len(headers) - 1 if not headers[-1] else 1 if len(headers) > 2 else 0
            widget = table(headers, stretch=stretch, compact=[c for c in range(1, len(headers)) if c != stretch],
                           multi=True, numeric=numeric)  # several rows (Ctrl, Shift): to copy them
            widget.setAccessibleName(title)
            widget.setMinimumHeight(160)
            box_layout.addWidget(widget)
            grid.addWidget(box, index // 2, index % 2)
            self.tables[key] = widget
        self.data, self.generation = None, 0
        self.refresh_directories()

    def host(self):
        return self.hosts.host() or LOCAL

    def host_changed(self):
        """This machine: its log folders listed; another host: a folder of that host typed in (Enter reads it)."""
        remote = self.host() != LOCAL
        self.directory.blockSignals(True)
        self.directory.clear()
        self.directory.setEditable(remote)
        if remote:
            self.directory.lineEdit().setPlaceholderText(tr("a log folder or project folder on {host}",
                                                            host=self.hosts.label()))
            edit = self.directory.lineEdit()
            if edit is not getattr(self, "typed_folder", None):  # a new line edit each time it becomes editable
                edit.returnPressed.connect(self.load)
                self.typed_folder = edit
        self.directory.blockSignals(False)
        self.project_folder.setVisible(remote)
        if remote:
            self.generation += 1
            self.data = None
            self.summary.setText(tr("Type a folder on {host} and press Enter.", host=self.hosts.label()))
            for widget in self.tables.values():
                fill(widget, [])
            self.update_report_button()
            # The project folders of that host's starts, listed as this machine's log folders are (r3 A15).
            host, token = self.host(), self.generation
            background(self.sai.host_instances, host, owner=self, timeout=90,
                       done=lambda found, error: self.host_folders(host, token, found, error))
        else:
            self.refresh_directories()

    def host_folders(self, host, token, found, error):
        """The project folders of HOST's starts (FOUND: its Instances) into the list, each once; with nothing typed
        or read meanwhile the first is read at once, as a project folder. A host that did not answer: typing stays."""
        if error is not None or host != self.host() or not self.directory.isEditable():
            return
        folders = list(dict.fromkeys(i.project for i in found or [] if backend.valid_directory(i.project)))
        if not folders:
            return
        typed = self.directory.currentText().strip()
        first = not typed and token == self.generation
        self.directory.blockSignals(True)
        self.project_folder.blockSignals(True)
        for folder in folders:
            self.directory.addItem(folder)
        if first:
            self.directory.setCurrentIndex(0)
            self.project_folder.setChecked(True)
        else:
            self.directory.setCurrentIndex(-1)
            self.directory.setEditText(typed)
        self.project_folder.blockSignals(False)
        self.directory.blockSignals(False)
        if first:
            self.load()

    def listed_chosen(self, index):
        """A folder chosen from a host's list is a project folder of one of its starts: read as one."""
        if self.host() != LOCAL and index >= 0:
            if not self.project_folder.isChecked():
                self.project_folder.blockSignals(True)
                self.project_folder.setChecked(True)
                self.project_folder.blockSignals(False)
                self.load()

    def refresh_directories(self, select=None):
        if self.host() != LOCAL:
            if select:
                self.directory.setEditText(str(select))
            self.load()
            return
        current = select or self.directory.currentData()
        self.directory.blockSignals(True)
        self.directory.clear()
        for path in self.sai.log_directories():
            self.directory.addItem(path.name, str(path))
        if current and self.directory.findData(str(current)) < 0:
            self.directory.addItem(Path(current).name, str(current))
        if current:
            self.directory.setCurrentIndex(self.directory.findData(str(current)))
        self.directory.blockSignals(False)
        self.load()

    def browse(self):
        if self.host() != LOCAL:  # a folder of that host, chosen from its folders (remote_chooser)
            from . import remote_chooser as RC
            path = RC.choose_folder(self, self.host(), tr("Log folder"), "logs", sai=self.sai)
            if path:
                self.refresh_directories(select=path)
            return
        path = choose_folder(self, tr("Log folder"), "logs")
        if path:
            self.refresh_directories(select=path)

    def set_project(self, path):
        """The logs of the project PATH (its default log folder, as the launcher names it)."""
        try:
            folder = self.sai.launcher.default_log_dir(Path(path))
        except Exception as _exc:  # noqa: BLE001 - an older launcher: the choice stays
            applog.swallowed("pages", "StatisticsPage.set_project: an older launcher: the choice stays", _exc)
            return
        self.refresh_directories(select=str(folder))

    def report_folder(self):
        """(log folder, why none): the folder of this machine whose runs Report… covers."""
        if self.host() != LOCAL:  # a folder of that host, typed or chosen: its report is made there
            folder = self.directory.currentText().strip()
            return (folder, None) if backend.valid_directory(folder) else \
                (None, tr("Not an absolute path: {path}", path=printable(folder or "-")))
        directory = self.directory.currentData()
        if not directory or not os.path.isdir(directory):
            return None, tr("No logs yet: they appear once a sandbox has run with its connection proxy.")
        return directory, None

    def update_report_button(self):
        directory, why = self.report_folder()
        set_enabled(self.report_button, directory is not None, why)

    def report(self):
        directory, why = self.report_folder()
        if directory is None:
            warn(self, tr("Report"), why, modal=False)
            return None
        from .reports import make_report
        if self.host() != LOCAL:
            project = self.project_folder.isChecked()
            return make_report(self, self.sai, Path(directory).name,
                               tr("A report of every run that logged into {path}.", path=printable(directory)),
                               log_dir=None if project else directory, project=directory if project else None,
                               parts=False, owner=self, source=[self.report_button], host=self.host())
        return make_report(self, self.sai, Path(directory).name,
                           tr("A report of every run that logged into {path}.", path=printable(directory)),
                           log_dir=directory, parts=False, owner=self, source=[self.report_button])

    def load(self):
        self.update_report_button()
        if self.host() != LOCAL:
            self.load_remote()
            return
        directory = self.directory.currentData()
        if not directory or not os.path.isdir(directory):
            self.generation += 1
            self.data = None
            self.summary.setText(tr("No logs yet: they appear once a sandbox has run with its connection proxy."))
            for widget in self.tables.values():
                fill(widget, [])
            return
        # Reading big logs takes a while: in a thread; only the newest request's result is shown.
        self.generation += 1
        token = self.generation
        self.summary.setText(tr("Reading the logs…"))
        background(self.sai.statistics, directory, owner=self, timeout=300,
                   done=lambda data, error: self.loaded(token, data, error))

    def load_remote(self):
        """`sandbox-ai logs DIR --json` (or --project DIR) on the host chosen, in the background."""
        host, folder = self.host(), self.directory.currentText().strip()
        self.generation += 1
        token = self.generation
        if not backend.valid_directory(folder):
            if folder:
                self.summary.setText(tr("Not an absolute path: {path}", path=printable(folder)))
            return
        project = self.project_folder.isChecked()
        self.summary.setText(tr("Asking {host}…", host=self.hosts.label(host)))
        background(lambda: self.sai.host_statistics(host, None if project else folder, folder if project else None),
                   owner=self, timeout=330, done=lambda data, error: self.loaded(token, data, error))

    def loaded(self, token, data, error):
        if token != self.generation:
            return
        if error is not None:
            self.summary.setText(tr("Cannot read the logs: {error}", error=printable_text(error)))
            return
        self.show_data(data)

    def show_data(self, data):
        self.data = data
        pushes = data.get("pushes", {})
        def counts(value):
            return widgets.number(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else value
        text = tr("{requests} HTTP requests, {processes} processes; pushes: {ok} checked, {refused} refused",
                  requests=counts(data.get("requests", 0)), processes=counts(data.get("processes", 0)),
                  ok=counts(pushes.get("ok", 0)), refused=counts(pushes.get("refused", 0)))
        if data.get("older_lines_skipped"):
            text += " " + tr("(only the newest entries: about {count} older lines not read)",
                             count=counts(data["older_lines_skipped"]))
        self.summary.setText(text)

        def counted(key, pairs):
            rows = [[printable(name), count, ""] for name, count in pairs]
            fill(self.tables[key], rows)
            bars(self.tables[key], 2, [count for _, count in pairs])
        counted("models", sorted(data.get("model_calls", {}).items(), key=lambda p: -p[1]))
        counted("tokens", token_rows(data.get("tokens")))
        counted("hosts", data.get("hosts", []))
        counted("programs", data.get("programs", []))
        fill(self.tables["credentials"], [[*backend.split_credential(entry), count]
                                          for entry, count in data.get("credentials", [])])
        fill(self.tables["refused"], [[printable(entry), count] for entry, count in data.get("refused", [])],
             ["bad"] * len(data.get("refused", [])))
        tools, colours = [], []
        for server, calls in sorted((data.get("tool_calls") or {}).items()):
            counts, refused = {}, {}
            for call in calls:  # (time, tool) from older sandbox-ai, (time, tool, decision) since the MCP gateway
                tool = str(call[1]) if len(call) > 1 else "?"
                counts[tool] = counts.get(tool, 0) + 1
                if len(call) > 2 and call[2] not in (None, "allow"):
                    refused[tool] = refused.get(tool, 0) + 1
            for tool, count in sorted(counts.items(), key=lambda p: (-p[1], p[0])):
                tools.append([printable(server), printable(tool), count, refused.get(tool, 0)])
                colours.append("bad" if refused.get(tool) else None)
        fill(self.tables["tools"], tools, colours)
        from .monitor_page import spend_cost  # (the cost in the app's words: "USD 0.04 + subscription")
        spend = data.get("spend") if isinstance(data.get("spend"), dict) else {}
        models = [row for row in spend.get("models") or [] if isinstance(row, dict)]
        # A plan login's requests have no price per token: their tokens are counted, their cost says "subscription".
        fill(self.tables["spend"], [[printable(row.get("key") or "?"), spend_cost(row), row.get("requests") or 0,
                                     spend_tokens(row), ""] for row in models])
        bars(self.tables["spend"], 4, [float(row.get("usd") or 0) for row in models])
        if spend.get("total"):
            self.summary.setText(self.summary.text() + " " + tr("Model spend: {cost}.", cost=spend_cost(spend["total"])))


# The kinds of tokens of `sandbox-ai logs --json` (its "tokens": logs.TOKEN_KINDS, in this order), in words. A host
# before 0.2.89 sent the API's counters by name (input_tokens, cache_read_input_tokens ...): shown as they came.
TOKEN_KINDS = {"in": N_("Input (not from the cache)"), "cached": N_("Input read from the cache"),
               "write": N_("Input written to the cache"), "write_1h": N_("of it kept for 1 hour"),
               "out": N_("Output"), "reasoning": N_("of it reasoning")}


def token_rows(tokens):
    """[(kind in words, count)] of the "tokens" of `sandbox-ai logs --json`: the kinds in their order, then any other
    counter as it is named."""
    tokens = {str(k): v for k, v in (tokens or {}).items() if isinstance(v, int) and not isinstance(v, bool)} \
        if isinstance(tokens, dict) else {}
    return [(tr(TOKEN_KINDS[key]), tokens[key]) for key in TOKEN_KINDS if key in tokens] + \
        sorted((key, value) for key, value in tokens.items() if key not in TOKEN_KINDS)


def spend_tokens(row):
    """The tokens of a row of the Model spend: input (from the cache and written to it too) and output."""
    return sum(row.get(key) or 0 for key in ("in", "cached", "write", "out")
               if isinstance(row.get(key) or 0, int) and not isinstance(row.get(key), bool))


# The Credentials and Images pages live in their own modules, imported when first used (lazy.py: the app's start
# does not wait for them).
from .lazy import lazy  # noqa: E402

lazy(globals(), "CredentialsPage", ".credentials_page")
lazy(globals(), "ImagesPage", ".images_page")
