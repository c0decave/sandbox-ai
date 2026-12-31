"""The Board page's option fields and the options form (OptionsForm: the launcher's options as tabs)."""
from __future__ import annotations

import re

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QCompleter, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit,
    QPushButton, QScrollArea, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)
from PySide6.QtCore import QStringListModel, Qt, Signal

from .decide_field import DecideField as DecideFieldType
from .i18n import N_, tr
from . import backend, labels, remote_chooser as RC, widgets
from .widgets import plain_label, safe_tooltip
from .files import printable, printable_text

from .ui_common import LOCAL, set_accessible


GROUP_TITLES = {  # the launcher's option groups (backend.GROUPS), translated
    "Workspace": N_("Workspace"), "Network": N_("Network"), "Proxy & privacy": N_("Proxy & privacy"), "Git": N_("Git"),
    "Agent": N_("Agent"), "Login": N_("Login"), "Display & terminal": N_("Display & terminal"),
    "Cairn": N_("Cairn"), "ARTEX": N_("ARTEX"), "Hardware": N_("Hardware"), "Limits": N_("Limits"), "Engine": N_("Engine"), "More": N_("More"),
}


class PathField(QWidget):
    """A path with a chooser: this machine's folders, or another host's (set_host: remote_chooser, over SSH)."""
    changed = Signal()

    def __init__(self, directory=True):
        super().__init__()
        self.directory, self.host = directory, LOCAL
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.textChanged.connect(self.changed)
        browse = self.browse_button = QToolButton()
        browse.setText("…")
        browse.setAccessibleName(tr("Choose…"))
        browse.clicked.connect(self.browse)
        layout.addWidget(self.edit)
        layout.addWidget(browse)

    def set_host(self, host):
        """The host whose path it is: … lists that host's folders (this machine's for LOCAL)."""
        self.host = host or LOCAL

    def browse(self):
        path = RC.choose(self, self.host, tr("Choose a folder") if self.directory else tr("Choose a file"),
                         "folder" if self.directory else "file", "folder" if self.directory else "file",
                         start=self.edit.text().strip())
        if path:
            self.edit.setText(path)

    def value(self):
        return self.edit.text()

    def set_value(self, value):
        self.edit.setText("" if value is None else str(value))


class DeviceField(QWidget):
    """--device: one device per line, typed, or picked from the devices this computer has (path, what it is, its
    name from sysfs)."""
    changed = Signal()

    def __init__(self, found):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.edit = QPlainTextEdit()
        self.edit.setFixedHeight(52)
        self.edit.setPlaceholderText(tr("/dev/ttyUSB0, /dev/kvm, usb:VENDOR:PRODUCT … one per line"))
        self.edit.textChanged.connect(self.changed)
        layout.addWidget(self.edit)
        self.pick = QToolButton()
        self.pick.setText("+")
        self.pick.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.found, self.host, self.token = list(found), LOCAL, 0
        self.pick.setMenu(QMenu(self.pick))
        self.fill([(path, tr(kind), label) for path, kind, label in self.found])
        self.pick.setToolTip(tr("Add a device this computer has"))
        layout.addWidget(self.pick, alignment=Qt.AlignmentFlag.AlignTop)

    def fill(self, rows, none=None):
        """The + menu: ROWS [(value, what it is, its name)], or the one line NONE."""
        menu = self.pick.menu()
        menu.clear()
        for path, kind, label in rows:
            menu.addAction(f"{path}  ·  {kind}" + (f"  ·  {label}" if label else ""), lambda p=path: self.add(p))
        if not rows:
            menu.addAction(none or tr("No devices found on this computer")).setEnabled(False)

    def set_host(self, host, sai=None):
        """The devices of HOST in the + menu: this computer's as found at the start, another host's as its sandbox-ai
        lists them (`devices scan --json` there, read in the background; until then, and without an answer, typed)."""
        self.host = host or LOCAL
        self.token += 1
        if self.host == LOCAL:
            self.fill([(path, tr(kind), label) for path, kind, label in self.found])
            return
        from . import device_picker as DP
        from .name_fields import alive
        token, sai = self.token, sai or backend.SandboxAI()
        self.fill([], tr("Reading…"))

        def read(entries, error):
            if token != self.token or not alive(self):
                return
            if error is not None:
                self.fill([], " ".join(printable_text(str(error)).split())[:200])  # (one line of the + menu)
                return
            self.fill([(entry["value"], printable(str(entry.get("kind") or "")), printable(str(entry.get("label") or "")))
                       for entry in entries if entry.get("option") != "--gpu" and not entry.get("refused")],
                      tr("No devices found"))
        widgets.background(lambda: DP.scan(sai, self.host), owner=self, timeout=90, done=read)

    def add(self, path):
        if path not in self.value():
            self.edit.appendPlainText(path)

    def value(self):
        return [line.strip() for line in self.edit.toPlainText().splitlines() if line.strip()]

    def set_value(self, values):
        self.edit.setPlainText("\n".join(values or []))


class RulesField(QWidget):
    """The Board page's ruleset files (--rules): one per line (a ListField, read like one: value, set_value), with
    New from example… and Check below (rules_tools)."""
    changed = Signal()

    def __init__(self, form):
        super().__init__()
        from . import rules_tools
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        self.field = ListField(path=False)
        self.field.edit.setPlaceholderText(rules_tools.placeholder())
        self.field.edit.setToolTip(rules_tools.tooltip())
        self.field.changed.connect(self.changed)
        column.addWidget(self.field)
        values = lambda: form.values() if len(form.widgets) >= len(form.options) else {}  # noqa: E731
        self.tools = rules_tools.RulesetTools(
            backend.SandboxAI(), self.field.value, lambda path: self.field.add(path),
            lambda: values().get("--workspace") or [],
            local=lambda: getattr(form, "host", LOCAL) in (None, "", LOCAL),
            host=lambda: getattr(form, "host", LOCAL) or LOCAL)
        column.addWidget(self.tools)

    def value(self):
        return self.field.value()

    def set_value(self, values):
        self.field.set_value(values)


class ListField(QWidget):
    """One value per line; for path options with a button that adds a folder; with CHOICES a button that adds one of
    the names the chosen host has (set_choices: its MCP servers for --mcp, its kits for --kit, your images for
    --service: a service of that image); its menu opened asks for them again (opening)."""
    changed = Signal()
    opening = Signal()

    def __init__(self, path=False, choices=False, option=None):
        super().__init__()
        self.option, self.host = option, LOCAL
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.edit = QPlainTextEdit()
        self.edit.setFixedHeight(52)
        self.edit.textChanged.connect(self.changed)
        layout.addWidget(self.edit)
        self.add_button = self.pick = None
        if path:
            add = self.add_button = QToolButton()
            add.setText("+")
            add.setToolTip(tr("Add a folder"))
            add.clicked.connect(self.add_folder)
            layout.addWidget(add, alignment=Qt.AlignmentFlag.AlignTop)
        if choices:
            self.pick = QToolButton()
            self.pick.setText("+")
            self.pick.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self.pick.setMenu(QMenu(self.pick))
            self.pick.menu().aboutToShow.connect(self.opening)
            layout.addWidget(self.pick, alignment=Qt.AlignmentFlag.AlignTop)
            self.set_choices(None)

    def set_choices(self, names, host=None, problem=None):
        """The names the pick button offers (None: not read yet), those of HOST ("local": this computer)."""
        from .name_fields import add_text, none_text
        if self.pick is None:
            return
        menu = self.pick.menu()
        menu.clear()
        for name in names or []:
            menu.addAction(name, lambda n=name: self.add(n))
        ready = getattr(self, "ready", None) or []
        if self.option == "--service" and ready:  # the ready services: postgres, redis ... (built on first use)
            from .ready_services import label, ready_line, tooltip
            menu.addSection(tr("Ready services"))
            for row in ready:
                action = menu.addAction(label(row), lambda kind=row["template"]: self.edit.appendPlainText(
                    ready_line(kind, self.value())))
                action.setToolTip(safe_tooltip(tooltip(row)))
            menu.setToolTipsVisible(True)
            if not names:
                menu.addSection(tr("Your images"))
        if not names:
            from .name_fields import go_add
            kind = OptionsForm.NONE_YET.get(self.option)
            text = (tr("Could not be read: {error}", error=problem) if problem else
                    tr("Reading…") if names is None else
                    f"{none_text(host)}: {tr('add one…')}" if kind else none_text(host))
            if kind and not problem and names is not None:
                menu.addAction(text, lambda: go_add(self, kind, host))
            else:
                menu.addAction(text).setEnabled(False)
        self.pick.setToolTip(safe_tooltip(
            (tr("Add a service of one of your images on this computer") if host == LOCAL else
             tr("Add a service of one of your images on {host}", host=printable(host)))
            if self.option == "--service" and host else add_text(host) if host else tr("Add one")))

    def add(self, value):
        if self.option in OptionsForm.SECRET_CHOICES:  # a secret's name: HOST=NAME, URL=NAME or NAME (name_fields)
            from .name_fields import add_line
            self.edit.setPlainText(add_line(self.edit.toPlainText(), value, self.option))
        elif self.option == "--service":  # a service of your image VALUE: named after it, its image given
            self.edit.appendPlainText(service_line(value, self.value()))
        elif value not in self.value():
            self.edit.appendPlainText(value)

    def set_host(self, host):
        """The host whose paths these are: + lists that host's folders (this machine's for LOCAL)."""
        self.host = host or LOCAL

    def add_folder(self):
        path = RC.choose_folder(self, self.host, tr("Choose a folder"), "folder")
        if path:
            self.edit.appendPlainText(path)

    def value(self):
        return [line.strip() for line in self.edit.toPlainText().splitlines() if line.strip()]

    def set_value(self, values):
        self.edit.setPlainText("\n".join(values or []))


class MountRow(QWidget):
    """One folder of MountRows: the folder (PathField: the host's folders, or a folder of another machine typed,
    sshfs://...), where the sandbox sees it, and whether the agent may change it; a button that removes the row."""

    def __init__(self, host, remove):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.source = PathField()
        self.source.set_host(host)
        self.source.edit.setPlaceholderText(tr("Folder"))
        self.source.edit.setAccessibleName(tr("Folder"))
        self.source.changed.connect(self.offer_destination)
        self.destination = QLineEdit()
        self.destination.setPlaceholderText(tr("In the sandbox at") + " /mnt/…")
        self.destination.setAccessibleName(tr("In the sandbox at"))
        self.destination.textEdited.connect(lambda _text: setattr(self, "destination_typed", True))
        self.destination_typed = False
        self.writable = QCheckBox(tr("The agent may change it"))
        self.remove_button = QToolButton()
        self.remove_button.setText("×")
        self.remove_button.setToolTip(tr("Remove this folder"))
        self.remove_button.setAccessibleName(tr("Remove this folder"))
        self.remove_button.clicked.connect(lambda: remove(self))
        layout.addWidget(self.source, 3)
        layout.addWidget(self.destination, 2)
        layout.addWidget(self.writable)
        layout.addWidget(self.remove_button)

    def offer_destination(self):
        """/mnt/NAME (NAME: the folder's last part) where the sandbox sees it, until one is typed."""
        if self.destination_typed:
            return
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", self.source.value().rstrip("/").rpartition("/")[2]).strip("-.")
        self.destination.setText(f"/mnt/{name}" if name else "")


class MountRows(QWidget):
    """Folders for --mount, one row each (MountRow), and Add a folder…: never a line of SOURCE:DESTINATION:MODE to
    type. value(): [(folder, where the sandbox sees it, "ro" | "rw")]; ValueError names a row that is half filled."""

    def __init__(self, host="local"):
        super().__init__()
        self.host = host or "local"
        self.rows = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.list = QVBoxLayout()
        layout.addLayout(self.list)
        self.add_button = QPushButton(tr("Add a folder…"))
        self.add_button.clicked.connect(lambda _=False: self.add_row())
        layout.addWidget(self.add_button, alignment=Qt.AlignmentFlag.AlignLeft)

    def add_row(self, source="", destination="", mode="ro"):
        row = MountRow(self.host, self.remove_row)
        if source:
            row.source.set_value(source)
        if destination:
            row.destination.setText(destination)
            row.destination_typed = True
        row.writable.setChecked(mode == "rw")
        self.rows.append(row)
        self.list.addWidget(row)
        return row

    def remove_row(self, row):
        if row in self.rows:
            self.rows.remove(row)
            self.list.removeWidget(row)
            row.deleteLater()

    def value(self):
        found = []
        for number, row in enumerate(self.rows, 1):
            source, destination = row.source.value().strip(), row.destination.text().strip()
            if not source and not destination:
                continue
            if not source:
                raise ValueError(tr("Folder {number}: which folder (choose it with …)", number=number))
            if not destination.startswith("/"):
                raise ValueError(tr("Folder {number}: where the sandbox sees it (an absolute path such as /mnt/data)",
                                    number=number))
            found.append((source, destination, "rw" if row.writable.isChecked() else "ro"))
        return found

    def set_value(self, mounts):
        for row in list(self.rows):
            self.remove_row(row)
        for source, destination, mode in mounts or []:
            self.add_row(source, destination, mode)

    def draft_value(self):
        """Every row as typed, a half filled one too ([[folder, where, "ro" | "rw"]]): a dialog's draft (drafts.py)."""
        return [[row.source.value(), row.destination.text(), "rw" if row.writable.isChecked() else "ro"]
                for row in self.rows if row.source.value().strip() or row.destination.text().strip()]

    def set_draft_value(self, rows):
        if isinstance(rows, list):
            self.set_value([tuple(row) for row in rows if isinstance(row, list) and len(row) == 3])


def service_line(image, lines=()):
    """The --service value of a service of your image IMAGE: named after it (a service's name: lower-case letters,
    digits and '-', up to 24; a name LINES use already gets a number), image= given (never left to the name)."""
    base = re.sub(r"[^a-z0-9-]+", "-", str(image).lower()).strip("-")[:20].strip("-") or "service"
    taken = {str(line).partition(":")[0].strip() for line in lines}
    name = next(candidate for candidate in (base if i == 0 else f"{base}-{i}" for i in range(100))
                if candidate not in taken)
    return f"{name}:image={image}"


class MultiChoice(QWidget):
    """Several of a fixed set of values (e.g. --profile): one check box each."""
    changed = Signal()

    def __init__(self, choices):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.boxes = {}
        for choice in choices:
            box = QCheckBox(str(choice))
            box.toggled.connect(self.changed)
            layout.addWidget(box)
            self.boxes[str(choice)] = box
        layout.addStretch()

    def value(self):
        return [name for name, box in self.boxes.items() if box.isChecked()]

    def set_value(self, values):
        for name, box in self.boxes.items():
            box.setChecked(name in (values or []))


class OptionLabel(QWidget):
    """A row label of the options form: the option's name in the language chosen, and the command-line option in
    small text below it while the setting show_flags is on; in the warning colour while an option that weakens the
    sandbox is set."""

    def __init__(self, text, flag):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.title = plain_label(text, word_wrap=False)
        self.flag = plain_label(flag, word_wrap=False, role="secondary")
        small = self.flag.font()
        small.setPointSizeF(max(7.0, small.pointSizeF() - 1))
        self.flag.setFont(small)
        layout.addWidget(self.title)
        layout.addWidget(self.flag)
        self.flag.setVisible(labels.flags_shown())

    def text(self):
        return self.title.text()

    def set_warning(self, on):
        role = "notice-warn" if on else None
        if self.title.property("role") != role:
            self.title.setProperty("role", role)
            self.title.style().unpolish(self.title)
            self.title.style().polish(self.title)


# --browser's Tor Browser in a chooser: why it is greyed out without a VPN profile, and what it is once there is one.
TOR_BROWSER_WHY = N_("Only with a Tor profile as the VPN: Tor Browser starts no tor of its own, it reaches the "
                     "internet only through the Tor container's SocksPort")
TOR_BROWSER_TIP = N_("Tor Browser (sandbox-ai build torbrowser): for you alone, with a Tor profile as the VPN; past "
                     "the connection proxy - not inspected")


class OptionsForm(QTabWidget):
    """Every launcher option, grouped; built from the launcher's own parser (its help texts are sandbox-ai's)."""
    changed = Signal()
    choices_wanted = Signal()  # a chooser of what the host has was opened: its lists are read again

    def __init__(self, options):
        super().__init__()
        widgets.arrow_tabs(self)  # (the app's tab row: arrows at its end when the tabs do not fit)
        self.options, self.widgets, self.labels = options, {}, {}
        self.changed.connect(self.mark_dangerous)
        self.changed.connect(self.sync_tor_browser)
        groups = {}
        for option in options:
            groups.setdefault(option.group, []).append(option)
        order = list(backend.GROUPS) + ["More"]
        for title in sorted(groups, key=lambda g: order.index(g) if g in order else len(order)):
            page = QWidget()
            outer = QVBoxLayout(page)
            form = QFormLayout()
            outer.addLayout(form)
            outer.addStretch()  # rows keep their height; the space goes below them
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            for option in groups[title]:
                widget = self.widget_for(option)
                # The option's name in the language chosen (labels.py), the command-line option below it in small
                # text, sandbox-ai's own help (English) as the tooltip of both.
                flag = option.long + (f" ({option.short})" if option.short else "")
                label = OptionLabel(labels.label(option.long), flag)
                tip = safe_tooltip(labels.tip(flag, option.help))
                label.setToolTip(tip)
                widget.setToolTip(tip)
                set_accessible(widget, labels.label(option.long))
                form.addRow(label, widget)
                self.widgets[option.long] = widget
                self.labels[option.long] = label
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            self.addTab(scroll, tr(GROUP_TITLES.get(title, title)).replace("&", "&&"))  # & would mark a shortcut
        self.sync_tor_browser()

    def show_flags(self):
        """The setting show_flags changed: each row's option (--…) below its name and in its tooltip, or not."""
        for option in self.options:
            label, widget = self.labels.get(option.long), self.widgets.get(option.long)
            if label is None or widget is None:
                continue
            label.flag.setVisible(labels.flags_shown())
            tip = safe_tooltip(labels.tip(label.flag.text(), option.help))
            label.setToolTip(tip)
            widget.setToolTip(tip)

    def sync_tor_browser(self):
        """--browser's Tor Browser offered only with a VPN profile chosen (its type, Tor, the launcher checks): greyed
        out with why otherwise - kept when chosen already, so that the start says what is missing."""
        box, vpn = self.widgets.get("--browser"), self.widgets.get("--vpn")
        if not isinstance(box, QComboBox) or vpn is None or len(self.widgets) < len(self.options):
            return
        index = box.findText("torbrowser")
        if index < 0:
            return
        text = vpn.currentText() if hasattr(vpn, "currentText") else vpn.text() if hasattr(vpn, "text") else ""
        chosen = bool(str(text).strip())
        widgets.set_row_enabled(box, index, chosen or box.currentText() == "torbrowser")
        widgets.set_row_tip(box, index, tr(TOR_BROWSER_TIP if chosen else TOR_BROWSER_WHY))

    def mark_dangerous(self):
        """The options that weaken the sandbox (labels.DANGEROUS) in the warning colour while they are set."""
        if len(self.widgets) < len(self.options):
            return  # still being built
        from . import ask_choice as AC
        values = self.values()
        for long, label in self.labels.items():
            label.set_warning((long in labels.DANGEROUS and bool(values.get(long))) or AC.warned(long, values.get(long)))

    # The options whose values the chosen host lists (backend.host_start_choices): a chooser filled from its lists,
    # the value still typed in where it has none (or the list could not be read).
    HOST_CHOICES = ("--vpn", "--kit", "--identity", "--mcp", "--image-variant", "--image", "--service", "--secret-env",
                    "--api-key", "--git-token-secret")
    # Where one is added, for a chooser whose host has none yet.
    # (the kind of name_fields.ADD_PLACES: its entry "None yet: add one…" opens where one is added - audit r8 A8-25)
    NONE_YET = {"--service": "image", "--image-variant": "variant", "--image": "agent_image", "--vpn": "vpn",
                "--mcp": "mcp", "--kit": "kit", "--identity": "identity"}
    SECRET_CHOICES = ("--secret-env", "--api-key", "--git-token-secret")  # their values name a secret of that host

    def add_entry(self, widget, index):
        """"None yet: add one…" of WIDGET chosen: the text as it was, the place where one is added opened."""
        from .name_fields import ADD_ROLE, go_add
        kind = widget.itemData(index, ADD_ROLE)
        if kind:
            widget.blockSignals(True)
            try:
                widget.setCurrentIndex(0)
                widget.setEditText("")
            finally:
                widget.blockSignals(False)
            go_add(self, kind, widget.property("choices_host"))

    def widget_for(self, option):
        from . import hardware
        if option.long == "--gpu" and option.kind == "choice":
            # This computer: only the kinds it has (a kind it lacks would be refused at the start); another host:
            # every kind (set_host), its launcher checks it there.
            widget = QComboBox()
            widget.currentTextChanged.connect(self.changed)
            self.fill_gpu(widget, option, "local")
            return widget
        if option.long == "--device" and option.kind == "list":
            widget = DeviceField(hardware.devices())
            widget.changed.connect(self.changed)
            return widget
        if option.long in ("--memory", "--cpus") and option.kind not in ("flag", "choice", "multi", "list"):
            widget = QLineEdit()
            widget.textChanged.connect(self.changed)
            self.limit_hint(widget, option, "local")
            return widget
        if option.long in self.HOST_CHOICES and option.kind == "list":
            widget = ListField(choices=True, option=option.long)
            widget.changed.connect(self.changed)
            widget.opening.connect(self.choices_wanted)
            if option.long == "--service":  # a service of your image: the "+" names it and gives its image
                widget.edit.setPlaceholderText(tr("NAME:image=IMAGE,port=PORT per line - \"+\" adds a ready service "
                                                  "(postgres, redis …) or one of your images"))
            return widget
        if option.long in self.HOST_CHOICES and option.kind == "value":
            from .board_view import OpeningCombo
            widget = OpeningCombo()
            widget.setEditable(True)
            widget.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            widget.addItem("")
            widget.lineEdit().setPlaceholderText(option.metavar or "")
            # what is typed completes to the host's names alone (never to the greyed "None on ..." entry)
            widget.completions = QStringListModel(widget)
            found = QCompleter(widget.completions, widget)
            found.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            found.setFilterMode(Qt.MatchFlag.MatchContains)
            found.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
            widget.setCompleter(found)
            widget.currentTextChanged.connect(self.changed)
            widget.opening.connect(self.choices_wanted)
            return widget
        if option.kind == "flag":
            # What the box does in the language chosen (its row is labelled with the same words; the help's first
            # words, in English, only for an option labels.py does not know yet).
            known = option.long in labels.OPTION_LABELS
            widget = QCheckBox(labels.label(option.long) if known else
                               (option.help.split(";")[0][:90] if option.help else labels.label(option.long)))
            widget.toggled.connect(self.changed)
        elif option.kind == "choice" and option.long == "--ask":
            from . import ask_choice as AC  # its values in words, "allow" marked (sandbox-ai 0.1.80)
            widget = AC.AskChoice(option.choices, option.default)
            widget.currentTextChanged.connect(self.changed)
        elif option.kind == "choice" and option.long in ("--mode", "--mode-at-least"):
            from .security_mode import ModeChoice  # each mode by its label (open: "Everything allowed"), its line a tip
            widget = ModeChoice(([""] if option.default is None else []) + [str(c) for c in option.choices],
                                option.default)
            widget.currentIndexChanged.connect(self.changed)
        elif option.kind == "choice":
            widget = QComboBox()
            widget.addItems(([""] if option.default is None else []) + [str(c) for c in option.choices])
            if option.default is not None:
                widget.setCurrentText(str(option.default))
            widget.currentTextChanged.connect(self.changed)
        elif option.kind == "multi":
            widget = MultiChoice(option.choices)
            widget.changed.connect(self.changed)
        elif option.kind == "list" and option.long == "--rules":  # what to enter, a starter, the launcher's check
            widget = RulesField(self)
            widget.changed.connect(self.changed)
        elif option.kind == "list" and option.long == "--decide":  # a drop-down per kind (Ask, Allow, Deny)
            widget = DecideFieldType()
            widget.changed.connect(self.changed)
        elif option.kind == "list" and option.long == "--hide":  # globs, the usual secret files suggested
            from . import rules_tools
            widget = ListField(path=False)
            widget.edit.setPlaceholderText(rules_tools.hide_placeholder())
            widget.changed.connect(self.changed)
        elif option.kind == "list":
            widget = ListField(path=option.is_path)
            widget.changed.connect(self.changed)
        elif option.is_path:
            widget = PathField(directory=option.long not in ("--git-credentials", "--local-config", "--auth-file",
                                                             "--import-codex-auth", "--config"))
            widget.changed.connect(self.changed)
        else:
            widget = QLineEdit()
            # A start without a name gets a codename from the launcher (sandbox-ai list shows it).
            widget.setPlaceholderText(tr("empty: a codename like brisk-otter-lantern") if option.long == "--name"
                                      else option.metavar or "")
            widget.textChanged.connect(self.changed)
        return widget

    def fill_gpu(self, widget, option, host):
        """--gpu's kinds: those this computer has (none: greyed out), every kind for another HOST."""
        from . import hardware
        current = widget.currentText()
        found = [kind for kind in option.choices if kind in hardware.gpu_kinds()] if host == "local" else \
            [str(kind) for kind in option.choices]
        widget.blockSignals(True)
        try:
            widget.clear()
            widget.addItems([""] + found)
            if current and widget.findText(current) < 0:  # kept, not dropped (set_values does the same)
                widget.addItem(current)
            widget.setCurrentText(current)
        finally:
            widget.blockSignals(False)
        widget.setEnabled(bool(found) or bool(current))
        widget.setProperty("detected", (", ".join(found) or tr("none")) if host == "local" else "")
        widget.setProperty("host", host)
        widget.setToolTip(safe_tooltip(option.help if host == "local" else
                          tr("Every kind: whether {host} has that GPU is checked by its launcher at the start.",
                             host=printable(host)) + "\n" + option.help))

    def limit_hint(self, widget, option, host):
        """--memory and --cpus: what this computer has, or for another HOST only where it starts."""
        from . import hardware
        if host == "local":
            memory, cpus = hardware.limits_hint()
            have = memory if option.long == "--memory" else tr("{count} CPUs", count=cpus)
            widget.setPlaceholderText(tr("{example} (this computer: {have})", example=option.metavar or "",
                                         have=have) if have else option.metavar or "")
        else:
            have = ""
            widget.setPlaceholderText(tr("{example} (on {host})", example=option.metavar or "", host=printable(host)))
        widget.setProperty("detected", have)

    def set_host(self, host):
        """The fields that depend on where it starts: --gpu's kinds, the limits' hints, the choosers (emptied until
        set_choices gives that host's lists)."""
        self.host = host
        for option in self.options:
            widget = self.widgets.get(option.long)
            if option.long == "--gpu" and isinstance(widget, QComboBox):
                self.fill_gpu(widget, option, host)
            elif option.long in ("--memory", "--cpus") and isinstance(widget, QLineEdit):
                self.limit_hint(widget, option, host)
        self.set_choices(host, None, {})

    def set_choices(self, host, found, problems):
        """The choosers' entries: FOUND ({option: [name]} of host_start_choices; None: being read), PROBLEMS ({option:
        why a list could not be read})."""
        from .name_fields import count_text, none_text, reading_text
        for long in self.HOST_CHOICES:
            widget = self.widgets.get(long)
            names = None if found is None else found.get(long, [] if long not in problems else None)
            if isinstance(widget, ListField):
                if long == "--service":  # (the ready services of HOST: host_start_choices, an older host none)
                    widget.ready = (found or {}).get("ready services") or []  # (ready_services.READY)
                widget.set_choices(names if names is not None or long not in problems else [], host,
                                   problems.get(long))
            elif isinstance(widget, QComboBox) and widget.isEditable():
                greyed = f"{none_text(host)}: {tr('add one…')}" if names == [] and long in self.NONE_YET \
                    else None  # none there: chosen, it opens where one is added (add_entry)
                wanted = ["", *(names or []), *([greyed] if greyed else [])]
                if names is None and long not in problems and widget.property("choices_host") == host:
                    wanted = [widget.itemText(i) for i in range(widget.count())]  # (the same host read again: what
                widget.setProperty("choices_host", host)                         # it offers stays until the answer)
                if [widget.itemText(i) for i in range(widget.count())] != wanted:  # (a poll with the same lists: no
                    current = widget.currentText()                                  # clear and refill, no flicker)
                    widget.blockSignals(True)
                    try:
                        widget.clear()
                        widget.addItems(wanted)
                        if hasattr(widget, "completions"):
                            widget.completions.setStringList(list(names or []))
                        if greyed:
                            from .name_fields import ADD_ROLE
                            widget.setItemData(widget.count() - 1, self.NONE_YET[long], ADD_ROLE)
                            if not widget.property("add_wired"):
                                widget.setProperty("add_wired", True)
                                widget.activated.connect(lambda index, w=widget: self.add_entry(w, index))
                        widget.setCurrentText(current)  # what was typed or chosen stays, also a name it lacks
                    finally:
                        widget.blockSignals(False)
                option = next(o for o in self.options if o.long == long)
                note = (reading_text(host) if names is None and long not in problems else
                        tr("Could not be read: {error}", error=problems[long]) if long in problems else
                        count_text(host, len(names)))
                widget.setToolTip(safe_tooltip(f"{option.help}\n{note}" if option.help else note))

    def values(self):
        result = {}
        for option in self.options:
            widget = self.widgets[option.long]
            if isinstance(widget, QCheckBox):
                result[option.long] = widget.isChecked()
            elif isinstance(widget, QComboBox):
                result[option.long] = widget.currentText()
            elif isinstance(widget, (ListField, RulesField, DeviceField, PathField, MultiChoice, DecideFieldType)):
                result[option.long] = widget.value()
            else:
                result[option.long] = widget.text()
        return result

    def apply_policy(self, forbidden):
        """Grey out what the administrator's policy forbids: whole options, or single values of a choice."""
        for long, values in forbidden.items():
            widget = self.widgets.get(long)
            if widget is None:
                continue
            why = tr("The administrator's policy forbids {option}", option=long)
            if None in values:
                widget.setEnabled(False)
                widget.setToolTip(safe_tooltip(why))
            elif isinstance(widget, QComboBox):
                for index in range(widget.count()):
                    if widget.itemText(index) in values:
                        widgets.set_row_enabled(widget, index, False)
            elif isinstance(widget, MultiChoice):
                for value in values:
                    if value in widget.boxes:
                        widget.boxes[value].setEnabled(False)
                        widget.boxes[value].setToolTip(safe_tooltip(why))
        if "--egress-all-allow" in forbidden and isinstance(self.widgets.get("--profile"), MultiChoice):
            box = self.widgets["--profile"].boxes.get("egress-all")
            if box is not None:
                box.setEnabled(False)

    def set_values(self, values):
        """The fields as VALUES says, then one change said: each field set said one (the preview, the warnings and the
        state kept worked out again for every field - each looking at all of them: 25 times on a switch of tabs)."""
        self.blockSignals(True)
        try:
            self._set_values(values)
        finally:
            self.blockSignals(False)
        self.changed.emit()  # (mark_dangerous too)

    def _set_values(self, values):
        for option in self.options:
            widget, value = self.widgets[option.long], values.get(option.long)
            if backend.retired(option.long, value):  # an old --telemetry on: shown as off (not given)
                value = None
            if isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
            elif isinstance(widget, QComboBox):
                text = "" if value is None and option.default is None else str(value or option.default)
                if text and widget.findText(text) < 0 and not widget.isEditable():
                    # e.g. a GPU kind this computer lacks: kept, not dropped
                    widget.addItem(text)
                    if option.long == "--gpu" and widget.property("host") in (None, "local"):
                        widget.setItemData(widget.count() - 1, tr("not found on this computer"),
                                           Qt.ItemDataRole.ToolTipRole)
                    widget.setEnabled(True)
                widget.setCurrentText(text)
            elif isinstance(widget, (ListField, RulesField, DeviceField, MultiChoice, DecideFieldType)):
                widget.set_value(value or [])
            elif isinstance(widget, PathField):
                widget.set_value(value)
            else:
                widget.setText("" if value is None else str(value))


PROJECTS_KEPT = 40  # the projects whose Board page form is kept (the ones shown last)


def without_file_values(options, values, file_values):
    """VALUES (OptionsForm.values) without what FILE_VALUES (a trusted .sandbox-ai.json's, values_from_argv) sets
    the same: a flag set there, a value equal to the file's, the items of a list the file has."""
    by_name = {option.long: option for option in options}
    result = dict(values)
    for name, given in file_values.items():
        option = by_name.get(name)
        if option is None or name not in result:
            continue
        if option.kind in ("list", "multi"):
            rest = list(result[name] or [])
            for item in given if isinstance(given, list) else [given]:
                if item in rest:
                    rest.remove(item)
            result[name] = rest
        elif option.kind == "flag":
            result[name] = bool(result[name]) and not given
        elif str(result[name] or "").strip() == str(given or "").strip():
            result[name] = ""
    return result


class NoteLabel(QLabel):
    """A line of notes (plain text, wrapped) that takes no room while it says nothing: an empty line above a page's
    first row is height lost (user 2026-12-12: the pages should fit better)."""

    def __init__(self):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setProperty("role", "secondary")
        self.hide()

    def setText(self, text):  # noqa: N802 - Qt's name
        super().setText(text)
        self.setVisible(bool(text))
