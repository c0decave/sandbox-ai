"""A part of board_view.py (see BOARD_VIEW_PARTS: the parts run in its namespace, in order). A mixin of BoardPage: the inspector's option rows: prompts, devices, MCP servers, profiles, SSH keys."""
from __future__ import annotations


class BoardOptionsMixin:
    """The inspector's option rows: prompts, devices, MCP servers, profiles, SSH keys (BoardPage)."""

    def text_row(self, node, key, label, placeholder):
        edit = QLineEdit(str(node.props.get(key, "") or ""))
        edit.setPlaceholderText(placeholder)
        edit.editingFinished.connect(lambda: self.set_prop(node.id, key, edit.text().strip()))
        self.inspector.addRow(label, edit)
        return edit

    def option_row(self, node, option):
        """A field for a launcher option, from its kind (flag, choice, several choices, list, value)."""
        node_id, long = node.id, option.long
        value = node.props.get(long)
        if option.kind == "flag":
            # (its label in the app's language where there is one; sandbox-ai's help is English)
            widget = QCheckBox(OL.label(long) if long in OL.OPTION_LABELS or not option.help
                               else elide(option.help.split(";")[0], 70))
            widget.setChecked(bool(value))
            widget.toggled.connect(lambda on: self.set_prop(node_id, long, bool(on)))
        elif option.kind == "choice":
            items = ([""] if option.default is None else []) + [str(c) for c in option.choices]
            if long == "--ask":  # its values in words, "allow" marked and explained below it (ask_note)
                from . import ask_choice as AC
                widget = self.ask_box = AC.AskChoice(items)
            elif long in ("--mode", "--mode-at-least"):  # each mode by its label (open: "Everything allowed")
                from .security_mode import ModeChoice
                widget = ModeChoice(items)
            else:
                widget = QComboBox()
                widget.addItems(items)
            state, plan = getattr(self, "plan_found", (None, None))
            default = B.choice_default(self.sai, self.board, long, plan if state == self.board.state() else None) \
                if long in B.MODE_CHOICES else \
                ("" if option.default is None else str(option.default))  # (a security mode's own: what an unset one is)
            widget.setCurrentText(str(value) if value not in (None, "") else default)
            for index, item in enumerate(items):
                if item and item in self.forbidden.get(long, set()):
                    widgets.set_row_enabled(widget, index, False)
            if long == "--browser" and "torbrowser" in items:
                # Tor Browser only with a VPN profile chosen (a Tor profile: problems() and the launcher say so)
                from .ui import TOR_BROWSER_TIP, TOR_BROWSER_WHY
                vpn_node = self.board.first("vpn")
                chosen = vpn_node is not None and bool(str(vpn_node.props.get("--vpn") or "").strip())
                index = items.index("torbrowser")
                widgets.set_row_enabled(widget, index, chosen or str(value) == "torbrowser")
                widgets.set_row_tip(widget, index, tr(TOR_BROWSER_TIP if chosen else TOR_BROWSER_WHY))
            if long in ("--ask", "--mode", "--mode-at-least"):  # the value, not the words shown
                widget.currentIndexChanged.connect(lambda _i, box=widget: self.set_prop(
                    node_id, long, "" if box.currentText() == default else box.currentText()))
            else:
                widget.currentTextChanged.connect(lambda text: self.set_prop(
                    node_id, long, "" if text == (default if long in B.MODE_CHOICES else str(option.default)) else text))
        elif option.kind == "multi":
            widget = QWidget()
            row = QHBoxLayout(widget)
            row.setContentsMargins(0, 0, 0, 0)
            boxes = {}
            for choice in option.choices:
                box = QCheckBox(str(choice))
                box.setChecked(str(choice) in (value or []))
                if str(choice) in self.forbidden.get(long, set()) or (long == "--profile" and choice == "egress-all"
                                                                       and "--egress-all-allow" in self.forbidden):
                    box.setEnabled(False)
                    box.setToolTip(tr("The administrator's policy forbids this"))
                row.addWidget(box)
                boxes[str(choice)] = box
            for box in boxes.values():
                box.toggled.connect(lambda _=False: self.set_prop(node_id, long, [c for c, b in boxes.items()
                                                                                  if b.isChecked()]))
        elif option.kind == "list" and long in NF_OPTIONS:
            # a secret's name per line: that host's secrets to add from a "+" menu (names only), any other typed
            lines = LinesEdit(value or [])
            lines.changed.connect(lambda values: self.set_prop(node_id, long, values))
            pick = NameButton("secret", self.sai, self.host())
            pick.picked.connect(lambda name, e=lines: e.setPlainText(add_line(e.toPlainText(), name, long)))
            widget = QWidget()
            row = QHBoxLayout(widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(lines, 1)
            row.addWidget(pick, alignment=Qt.AlignmentFlag.AlignTop)
            lines.setToolTip(safe_tooltip(option.help))
        elif long == "--rules":  # ruleset files: what to enter, a starter from the example, the launcher's check
            lines = LinesEdit(value or [])
            lines.setPlaceholderText(rules_tools.placeholder())
            lines.changed.connect(lambda values: self.set_prop(node_id, long, values))
            widget = QWidget()
            column = QVBoxLayout(widget)
            column.setContentsMargins(0, 0, 0, 0)
            column.addWidget(lines)
            agent = self.board.first("agent")
            self.rules_tools = rules_tools.RulesetTools(
                self.sai, lines.values, lambda path, e=lines: e.appendPlainText(path),
                lambda: [n.props.get("path") for n in self.board.of_kind("workspace") if n.props.get("path")],
                local=lambda: self.host() == LOCAL, agent=lambda: agent.props.get("agent") if agent else "claude",
                host=lambda: self.host())
            column.addWidget(self.rules_tools)
        elif long == "--decide":  # one drop-down per kind of question (Ask, Allow, Deny)
            from .decide_field import DecideField
            widget = DecideField()
            widget.set_value(value or [])
            widget.changed.connect(lambda: self.set_prop(node_id, long, widget.value()))
        elif long == "--hide":  # globs: the suggested ones a click away
            lines = LinesEdit(value or [])
            lines.setPlaceholderText(rules_tools.hide_placeholder())
            lines.changed.connect(lambda values: self.set_prop(node_id, long, values))
            suggest = QPushButton(tr("Suggested"))
            suggest.setToolTip(safe_tooltip(tr("Add the usual secret files: {globs}",
                                               globs=", ".join(rules_tools.HIDE_SUGGESTED))))
            suggest.clicked.connect(lambda _=False, e=lines: (e.setPlainText("\n".join(dict.fromkeys(
                [*e.values(), *rules_tools.HIDE_SUGGESTED]))), self.set_prop(node_id, long, e.values())))
            widget = QWidget()
            column = QVBoxLayout(widget)
            column.setContentsMargins(0, 0, 0, 0)
            column.addWidget(lines)
            column.addWidget(suggest, alignment=Qt.AlignmentFlag.AlignLeft)
        elif option.kind == "list":
            widget = LinesEdit(value or [], items=long in backend.LIST_OPTIONS)
            if long in backend.LIST_OPTIONS:  # (the option's own help, with how several are given)
                widget.setToolTip(safe_tooltip(f"{option.help}\n{tr('One or more per line, separated by commas or spaces')}"))
            widget.changed.connect(lambda values: self.set_prop(node_id, long, values))
        elif long == "--cairn-workers":  # each harness with its traffic light as Cairn's worker (cairn_workers.py)
            from .cairn_workers_view import CairnWorkersField
            widget = CairnWorkersField(self.sai, "" if value is None else str(value), placeholder=option.metavar or "")
            widget.changed.connect(lambda text: self.set_prop(node_id, long, text.strip()))
        elif long in VALUE_NAMES:  # what that host has to choose from (its VPN profiles, variants ...), any other typed
            widget = NameField(VALUE_NAMES[long], self.sai, self.host(), placeholder=option.metavar or "")
            widget.setText("" if value is None else str(value))
            widget.setAccessibleName(long)
            widget.editingFinished.connect(lambda: self.set_prop(node_id, long, widget.text().strip()))
            widget.activated.connect(lambda _i: self.set_prop(node_id, long, widget.text().strip()))
        else:
            widget = QLineEdit("" if value is None else str(value))
            widget.setPlaceholderText(option.metavar or (str(option.default) if option.default else ""))
            widget.editingFinished.connect(lambda: self.set_prop(node_id, long, widget.text().strip()))
        # The option's name in the language chosen; the option itself (--…) only while the setting show_flags is on.
        flag = long + (f"  ({option.short})" if option.short else "")
        widget.setToolTip(safe_tooltip(OL.tip(flag, option.help)))
        # (a check box carries its own name: the row's label names it again only as its option, --…, when those are
        # shown - "Toolchains without their registries" stood twice side by side, user 2026-11-24)
        named = isinstance(widget, QCheckBox) and not OL.flags_shown()
        label = QLabel("" if named else flag if OL.flags_shown() else OL.label(long))
        label.setToolTip(safe_tooltip(OL.tip(flag, option.help)))
        if long == "--rules":  # an example in the tooltip of its lines
            lines.setToolTip(rules_tools.tooltip())
        if None in self.forbidden.get(long, set()):
            self.disable_if_forbidden(widget, long)
        self.inspector.addRow(label, widget)
        self.option_fields[long] = widget  # (a finding about it puts the keyboard there: focus_more)

    def list_fields_row(self, node, title, keys, options):
        """The list options KEYS of NODE as one field (LIST_GROUPS): the kinds in a drop-down (each with its label and
        the launcher's help), the values as chips; each change one step of Undo, under the option's own key. The kind
        chosen is kept for this kind of part while the app runs (the inspector is made anew after every change)."""
        node_id = node.id
        agent = node.props.get("agent") if node.kind == "agent" else None
        kinds = []
        for long in keys:
            option = options[long]
            flag = long + (f"  ({option.short})" if option.short else "")
            own = not long.endswith("-enable") or long == f"--{agent}-enable"  # (another agent's: shown, not offered)
            kind = LF.option_kind(option, flag if OL.flags_shown() else OL.label(long), tip=OL.tip(flag, option.help),
                                  offered=own)
            if None in self.forbidden.get(long, set()):
                kind.enabled, kind.why = False, tr("The administrator's policy forbids {option}", option=long)
            if long == "--device":  # (a path, usb:VENDOR:PRODUCT[:SERIAL], or a GPU kind the picker offers)
                kind.check = DP.check_board_value
            kinds.append(kind)
        single = len(keys) == 1
        name = OL.label(keys[0]) if single else tr(title)
        field = LF.ListFields(kinds, {key: node.props.get(key) or [] for key in keys}, name=name)
        chosen = self.list_kinds.get(node.kind)
        if chosen:
            field.choose_kind(chosen)
        field.kind_chosen.connect(lambda key, k=node.kind: self.list_kinds.__setitem__(k, key))
        field.changed.connect(lambda key, values: self.list_changed(node_id, key, values))
        for key in keys:
            provider = self.value_provider(key)
            if provider is not None:
                field.set_provider(key, provider)
        if single:
            option = options[keys[0]]
            flag = keys[0] + (f"  ({option.short})" if option.short else "")
            label = QLabel(flag if OL.flags_shown() else name)
            label.setToolTip(safe_tooltip(OL.tip(flag, option.help)))
        else:
            label = QLabel(name)
            label.setToolTip(safe_tooltip(tr("Choose the kind, type the value, Enter or Add: {kinds}",
                                             kinds=", ".join(kind.label for kind in kinds if kind.offered))))
        self.inspector.addRow(label, field)
        for key in keys:
            self.option_fields[key] = field  # (a finding about one of them puts the keyboard there: focus_more)
        return field

    def value_provider(self, option):
        """What OPTION's values may be chosen from in its list field (list_fields: provider(fill)), or None: the
        board's host's secrets for the options that name one; the board's host's devices for --device."""
        if option in SECRET_SUGGESTIONS:
            return functools.partial(self.secret_suggestions, option)
        if option == "--device":
            return self.device_suggestions
        if option == "--toolchain":
            return self.toolchain_suggestions
        return None

    def too_old(self, host, message):
        """The update to do when HOST (another machine) refused the start's options as an older sandbox-ai does
        (argparse: "unrecognized arguments: --toolchain rust"), naming the options it does not know; else None."""
        if host in (None, "local"):
            return None
        match = re.search(r"unrecognized arguments: (.*)", str(message or ""))
        if not match:
            return None
        options = [word for word in match.group(1).split() if word.startswith("-")]
        agent = B.values(self.board)[0] if self.board is not None else "AGENT"
        return str(backend.HostTooOld(host, (agent,), options or [match.group(1).strip()[:80]]))

    def toolchain_suggestions(self, fill):
        """FILL with the toolchains of the board's host, every version: those in its store (sandbox-ai toolchain list
        there), then the signed catalog's others (a start needs them added first: said with each). The value is what
        --toolchain takes for it (jdk, jdk@17)."""
        host = self.host()

        def read():
            return self.sai.host_toolchains(host)

        def found(result, error):
            if host != self.host():
                return
            if error is not None:
                fill([], tr("Could not be read: {error}", error=printable_text(str(error))[-200:]))
                return
            self.toolchains_found[host] = result  # (what each needs of the network: show_toolchain_needs)
            self.show_toolchain_needs()
            # every version: those in the store, then the catalog's others (jdk 17.0.21+9 as jdk@17)
            # (one built on the host from its publisher's downloads, under a license - android-sdk: the start
            # offers it and asks for the license on its own)
            items = [(tr("{name} {version} (in the store)", name=choice["name"], version=choice["version"])
                      if choice["stored"] else
                      tr("{name} {version} (built on the host first, from its publisher's downloads: the start "
                         "offers it and asks for its licence)", name=choice["name"], version=choice["version"])
                      if backend.license_terms(choice["row"]) else
                      tr("{name} {version} (not in the store: the start adds it, asked first)", name=choice["name"],
                         version=choice["version"]), choice["value"])
                     for choice in backend.toolchain_choices(result)]
            fill(items, None if items else tr("No toolchain in the store or the catalog ({problem})",
                                              problem=result.get("problem") or tr("the catalog is empty")))
        background(read, owner=self, timeout=90, done=found)

    # -- what the board's toolchains need of the network, and what the start does about it --

    def toolchain_needs_text(self, board=None):
        """One line per toolchain of BOARD (the board shown): the registries it needs and whether the start opens
        them (by default), keeps them closed (the part's check box) or is refused them (the security mode, the
        administrator's policy) - B.toolchain_needs, with the launcher's plan of this very board where it is there.
        "" while the host's toolchains are not read yet."""
        board = board or self.board
        found = self.toolchains_found.get(self.host())
        if found is None:
            return ""
        state, plan = getattr(self, "plan_found", (None, None))
        rows = B.toolchain_needs(board, found, plan if state == board.state() else None)
        return "\n".join(B.toolchain_needs_lines(rows))

    def toolchain_needs_row(self):
        """The Toolchains part's row "Registries": what each toolchain needs opened and what the start does (set
        automatically; the check box above keeps them closed; a strict mode refuses them)."""
        self.needs_label = plain_label("", role="secondary", selectable=True)
        self.needs_label.setAccessibleName(tr("Registries of the toolchains"))
        self.inspector.addRow(tr("Registries"), self.needs_label)
        self.show_toolchain_needs()

    def show_toolchain_needs(self):
        label = getattr(self, "needs_label", None)
        if label is None or not alive(label):
            return
        part = self.board.first("toolchains")
        if part is None or not part.props.get("--toolchain"):
            label.setText(tr("No toolchain chosen yet."))
        else:
            label.setText(self.toolchain_needs_text() or tr("Reading what the toolchains need…"))

    # -- the Network part: what the other parts open (the launcher's own account: the plan's "reach") --

    def reach_text(self):
        """(the lines of the Network part's list, whether the toolchains' registries can be closed or opened from
        there): what the board's other parts open - a toolchain's registries, a Git login's server, an API key's
        host, the model server, an agent feature - each with its source, and what the toolchains need that stays
        closed with the reason. From the launcher's dry run of this very board (B.opened_by_parts: its "reach"),
        worded as Approvals > Allowed now words a start's allowances (approvals_sections.started_rows)."""
        from . import approvals_sections as AS
        state, plan = getattr(self, "plan_found", (None, None))
        if plan is None or state != self.board.state():
            refusal = getattr(self, "launcher_refusal", None)
            if state == self.board.state() and refusal and refusal[0]:
                return [tr("Not known: the launcher refuses this board (below the board: why).")], False
            return [tr("The launcher's check of the board says it in a moment…")], False
        found = B.opened_by_parts(self.board, plan)
        if found is None:
            return [tr("Not known: the sandbox-ai that checks this board does not say what a start may reach "
                       "(0.1.245 and newer do).")], False
        lines, groups = [], {}
        for row in AS.started_rows({"started": found["opened"]}):
            # (a row of several names - a preset, a registry's list - names its entry as destination, the count
            # as names: the entry is what this line says)
            entry = row["destination"] if row.get("children") else row["names"]
            what = B.registry_shown(entry) if entry else row["destination"]
            groups.setdefault(row["why"], []).append(what)
        for source, what in groups.items():  # (a source is a name - "toolchain go" -, one line: printable)
            lines.append(tr("{what} - opened by {why}", what=printable(", ".join(dict.fromkeys(what))),
                            why=printable(source)))
        if found["closed"]:
            needs = printable(", ".join(B.registry_shown(item) for item in found["closed"]))
            lines.append(tr("{needs} - the toolchains need them; kept closed (the Toolchains part says so, or the "
                            "board is offline)", needs=needs) if found["why"] == "offline" else
                         tr("{needs} - the toolchains need them; refused by the administrator's policy", needs=needs)
                         if found["why"] == "policy" else
                         tr("{needs} - the toolchains need them; refused by {why}", needs=needs,
                            why=printable(found["why"])))
        toolchains = self.board.first("toolchains")
        from_toolchains = any(entry.get("source") == "toolchain" for entry in found["opened"])
        removable = toolchains is not None and (from_toolchains or (found["closed"] and found["why"] == "offline"
                                                                    and toolchains.props.get("--toolchain-offline")))
        return lines or [tr("Nothing: no other part opens a destination.")], bool(removable)

    def reach_row(self):
        """The Network part's row "Opened by other parts": read-only, what the start will reach because of another
        part, each with its source (reach_text); the toolchains' registries can be closed and opened again from here
        (the Toolchains part's check box, --toolchain-offline: one step of Undo)."""
        self.reach_label = plain_label("", role="secondary", selectable=True)
        self.reach_label.setAccessibleName(tr("Opened by other parts"))
        self.reach_button = QPushButton()
        self.reach_button.setAutoDefault(False)
        self.reach_button.clicked.connect(lambda _=False: self.toggle_toolchain_registries())
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.reach_label)
        column.addWidget(self.reach_button, 0, Qt.AlignmentFlag.AlignLeft)
        label = QLabel(tr("Opened by other parts"))
        label.setToolTip(safe_tooltip(tr(
            "What this start reaches because another part of the board opens it (a toolchain's registry, a Git "
            "login's server, an API key's host, the LLM server, an agent feature), as the launcher's check says. "
            "Change it on that part.")))
        self.inspector.addRow(label, holder)
        self.show_reach()

    def show_reach(self):
        label, button = getattr(self, "reach_label", None), getattr(self, "reach_button", None)
        if label is None or not alive(label) or button is None or not alive(button):
            return
        lines, removable = self.reach_text()
        label.setText("\n".join(lines))
        toolchains = self.board.first("toolchains")
        closed = bool(toolchains is not None and toolchains.props.get("--toolchain-offline"))
        button.setVisible(removable)
        button.setText(tr("Open the toolchains' registries") if closed else
                       tr("Keep the toolchains' registries closed"))
        button.setToolTip(safe_tooltip(
            tr("The start opens the registries the toolchains need again (the Toolchains part's check box cleared)")
            if closed else
            tr("The start mounts the toolchains and opens none of their registries (the Toolchains part's check box: "
               "--toolchain-offline)")))

    def toggle_toolchain_registries(self):
        """The Network part's button: the Toolchains part's "Keep the package registries closed" set or cleared."""
        toolchains = self.board.first("toolchains")
        if toolchains is not None:
            self.set_prop(toolchains.id, "--toolchain-offline", not toolchains.props.get("--toolchain-offline"))

    # -- the agent's intro: /sandbox/session/INTRO.md and the line that names it --

    def intro_default(self):
        """Whether a start tells its agent what its sandbox has when no option says otherwise: the default agent_intro
        of the host it starts on (this machine's Settings > New projects; another host's `defaults show`, read in the
        background), true without it."""
        host = self.host()
        if host != LOCAL:
            known = self.__dict__.setdefault("host_defaults", {})
            if host not in known:
                self.read_host_defaults(host)
            return (known.get(host) or {}).get("agent_intro") is not False
        try:
            defaults, _problem = self.sai.sandbox_defaults()
        except Exception as _exc:  # noqa: BLE001 - a defaults file that cannot be read: sandbox-ai's own default
            applog.swallowed("board_view", "BoardPage.intro_default: sandbox-ai's own default then", _exc)
            defaults = {}
        return defaults.get("agent_intro") is not False

    def read_host_defaults(self, host):
        """HOST's defaults (backend.host_default_values) read in the background, once: the Agent part's intro box is
        made again with them (until then sandbox-ai's own default); a host that does not answer: its own default too."""
        reading = self.__dict__.setdefault("host_defaults_reading", set())
        if host in reading:
            return
        reading.add(host)

        def done(result, error):
            reading.discard(host)
            self.__dict__.setdefault("host_defaults", {})[host] = result if error is None else {}
            if host == self.host() and self.inspected in self.items and \
                    self.board.node(self.inspected).kind == "agent":
                self.inspect_timer.start()
        background(lambda: self.sai.host_default_values(host), timeout=90, done=self.while_alive(done),
                   what=f"reading the defaults of {host} (sandbox-ai defaults show)")

    def prompt_names(self):
        """{"instructions": [names], "task": [names]} of the prompt library of the board's host (`prompts list -j`: the
        built-in templates and yours), read once for the board (None until it answered; {} where the host has no library)."""
        found = getattr(self, "prompt_library", None)
        if found is not None and found[0] == self.host():
            return found[1]
        host = self.host()
        self.prompt_library = (host, {})

        def read():
            return self.sai.call("prompts", "list", "-j", timeout=60) if host == LOCAL else \
                self.sai.host_run(host, "prompts", "list", "-j", timeout=90)

        def done(result, error):
            names = {}
            if error is None and result and result[0] == 0:
                try:
                    for entry in json.loads(result[1]):
                        names.setdefault(entry["kind"], []).append(entry["name"])
                except (ValueError, KeyError, TypeError, RecursionError):
                    names = {}
            self.prompt_library = (host, names)
            if names and self.board.first("agent") is not None and self.inspector_node_kind() == "agent":
                self.prompt_fill(names)
        background(read, owner=self, timeout=120, done=done)
        return {}

    def inspector_node_kind(self):
        node = self.board.node(self.inspected) if self.inspected else None
        return getattr(node, "kind", None)

    def prompt_fill(self, names):
        """The library's names into the Agent part's two choosers (they were made before the host answered)."""
        for combo, kind in ((getattr(self, "instructions_combo", None), "instructions"),
                            (getattr(self, "first_prompt_combo", None), "task")):
            if combo is None:
                continue
            try:
                current = combo.currentText() if combo.isEditable() else combo.currentData()
                known = {combo.itemText(index) for index in range(combo.count())}
                for name in names.get(kind, []):
                    if name not in known:
                        combo.addItem(name, name)
                if combo.isEditable():
                    combo.setCurrentText(current)
                else:
                    combo.setCurrentIndex(max(0, combo.findData(current)))
            except RuntimeError:  # (the inspector closed meanwhile)
                continue

    def prompt_rows(self, node):
        """The Agent part's Instructions and First prompt, beside the use case (the prompt library, sandbox-ai prompts): a
        prompt of the library - the instructions the agent is told for every turn (--instructions NAME; appended to its
        built-in prompt, or replacing it where the prompt says so and the agent can), the first prompt (--prompt NAME or any
        text). One step of Undo each; greyed out with why for a sandbox-ai without the library."""
        node_id = node.id
        knows = B.launcher_knows(self.sai, "--instructions")
        names = self.prompt_names() if knows else {}
        instructions = self.instructions_combo = QComboBox()
        instructions.setAccessibleName(tr("Instructions"))
        instructions.addItem(tr("(none)"), "")
        for name in names.get("instructions", []):
            instructions.addItem(name, name)
        current = str(node.props.get("--instructions") or "")
        if current and instructions.findData(current) < 0:
            instructions.addItem(current, current)  # (a file, or a name the library does not have now: kept as it is)
        instructions.setCurrentIndex(max(0, instructions.findData(current)))
        # (too old for it: greyed, and a click on the field offers the update - widgets.set_enabled, DisabledFix)
        set_enabled(instructions, knows, tr("This sandbox-ai has no prompt library yet: update it"), tooltip=safe_tooltip(
            tr("What the agent is told for every turn: a prompt of your library (the Prompts page), appended to its "
               "built-in prompt beside sandbox-ai's own note - or replacing it, where the prompt says so and the agent has a "
               "way. --instructions")))
        instructions.activated.connect(lambda _index: self.set_prop(node_id, "--instructions", instructions.currentData() or ""))
        self.inspector.addRow(tr("Instructions"), instructions)
        self.option_fields["--instructions"] = instructions
        first = self.first_prompt_combo = QComboBox()
        first.setEditable(True)
        first.setAccessibleName(tr("First prompt"))
        first.lineEdit().setPlaceholderText(tr("a task of your library, or your own text"))
        first.addItem("")
        for name in names.get("task", []):
            first.addItem(name, name)
        first.setCurrentText(str(node.props.get("--prompt") or ""))
        set_enabled(first, knows, tr("This sandbox-ai has no prompt library yet: update it"), tooltip=safe_tooltip(
            tr("The first prompt of the start, in the agent's own form: a task of your library (the Prompts page), or any "
               "text you type. A resume of a stopped session does not give it again. --prompt")))
        first.activated.connect(lambda _index: self.set_prop(node_id, "--prompt", first.currentText().strip()))
        first.lineEdit().editingFinished.connect(lambda: self.set_prop(node_id, "--prompt", first.currentText().strip()))
        self.inspector.addRow(tr("First prompt"), first)
        self.option_fields["--prompt"] = first

    def intro_row(self, node):
        """The Agent part's check box "Tell the agent what its sandbox has": on by default (--no-intro when it is
        cleared; --intro when it is ticked over a default of off). One step of Undo."""
        node_id, default = node.id, self.intro_default()
        box = self.intro_box = QCheckBox(tr("Tell the agent what its sandbox has"))
        box.setChecked(bool(node.props.get("--intro")) or (default and not node.props.get("--no-intro")))
        box.setToolTip(safe_tooltip(tr(
            "The start writes /sandbox/session/INTRO.md - each folder, toolchain, MCP server, service and device, "
            "where it is and how to use it; no secret, no host path - and tells the agent to read it. It is "
            "rewritten when something is added while the sandbox runs. Off: --no-intro.")))

        def changed(on):
            def update():
                target = self.board.node(node_id)
                if target is None:
                    return
                target.props.pop("--no-intro", None)
                target.props.pop("--intro", None)
                if on and not default:
                    target.props["--intro"] = True
                elif not on and default:
                    target.props["--no-intro"] = True
            self.change(tr("Change {name}", name=tr("Agent intro")), update)
        box.toggled.connect(changed)
        self.disable_if_forbidden(box, "--no-intro")
        self.inspector.addRow("", box)
        self.option_fields["--no-intro"] = box

    def list_changed(self, node_id, key, values):
        """A list field's KEY now holds VALUES. A GPU kind chosen in the device field (device_picker.gpu_value) is the
        part's --gpu, not a --device: one step of Undo for both."""
        gpus = [DP.gpu_of(value) for value in values if DP.gpu_of(value)] if key == "--device" else []
        node = self.board.node(node_id)
        if not gpus or node is None:
            self.set_prop(node_id, key, values)
            return
        rest = [value for value in values if not DP.gpu_of(value)]

        def update():
            if rest:
                node.props["--device"] = rest
            else:
                node.props.pop("--device", None)
            node.props["--gpu"] = gpus[-1]
        self.change(tr("Change {name}", name="--gpu"), update)
        self.inspect_timer.start()  # (the field still shows it as a device: made anew without it)

    def device_suggestions(self, fill, refresh=False):
        """FILL with the devices the board's host has (sandbox-ai devices scan there, device_picker), grouped by kind;
        what the launcher refuses left out, nothing found or the host not answering said in one line."""
        host = self.host()

        def found(entries, error):
            if host != self.host():  # another host was chosen meanwhile: its field asks for its own
                return
            items = DP.board_items(entries or []) if error is None else []
            if None in self.forbidden.get("--gpu", set()):  # (the administrator's policy: no GPU kind offered)
                items = [item for item in items if not DP.gpu_of(item[1])]
            fill(items, DP.note(host, entries or [], error))
        DP.read(self.sai, host, found, owner=self, refresh=refresh)

    def refresh_devices(self):
        """Detect again: the board's host's devices read anew, into the device field and the live part."""
        DP.forget(self.host())
        field = self.option_fields.get("--device")
        if isinstance(field, LF.ListFields):
            field.ask_provider("--device")
        live = getattr(self, "live_devices_part", None)
        if live is not None and alive(live):
            live.reload(refresh=True)

    def secret_suggestions(self, option, fill):
        """FILL with the board's host's secrets (their names only), as OPTION takes them (SECRET_SUGGESTIONS)."""
        from . import name_fields
        host = self.host()

        def read(names, problem):
            if problem:
                fill([], tr("Could not be read: {error}", error=problem))
            elif not names:
                fill([], name_fields.none_yet("secret"))
            else:
                fill([(name, SECRET_SUGGESTIONS[option].format(name=name)) for name in names])
        name_fields.names_of(self.sai, "secret", host, read)

    def ask_note(self):
        """Below --ask: what "Always allow everything" (--ask allow) means, shown while it is chosen."""
        from . import ask_choice as AC
        box = getattr(self, "ask_box", None)
        if box is None:
            return
        note = plain_label(f"{AC.WARN} {tr(AC.ALLOW_HELP)}", role="notice-warn")
        box.currentIndexChanged.connect(lambda _i, b=box, n=note: n.setVisible(AC.warned("--ask", b.currentText())))
        self.inspector.addRow("", note)
        note.setVisible(AC.warned("--ask", box.currentText()))  # (in the inspector first: no window of its own)

    def disable_if_forbidden(self, widget, option):
        if None in self.forbidden.get(option, set()):
            widget.setEnabled(False)
            widget.setToolTip(safe_tooltip(tr("The administrator's policy forbids {option}", option=option)))

    def set_readonly(self, on):
        def update():
            for node in self.board.of_kind("workspace"):
                node.props["readonly"] = bool(on)
        self.change(tr("Change {name}", name="--workspace-ro"), update)

    def mcp_limit_rows(self, node, definition):
        """The MCP part's own limits and variables for this board's starts (--mcp-limits, --mcp-env): empty fields and
        "the server's own" show the server's (its defaults for every start) as such; a value typed in is checked at
        once by sandbox-ai's rules and kept only when valid. Two buttons of their own size, each saying what it does:
        "Use the server's limits" discards this board's limits (the server's defaults hold); "Save as the server's
        defaults…" opens the server's Properties (MCP page) with this board's values filled in, for OK to store them as
        its defaults for every start. A line says the difference."""
        node_id = node.id
        mcp = MF.mcp_module(self.sai)
        defaults = B.mcp_defaults(self.sai, definition) if self.host() == LOCAL else None
        name = str(node.props.get("name") or "")
        fields = MF.LimitsFields(MF.limit_checks(mcp), defaults, node.props.get("limits") or {},
                                 default_text=tr("the server's own"), reset_text=tr("Use the server's limits"),
                                 reset_tip=tr("Discards this board's limits for {name}: its starts take the server's "
                                              "own limits (its defaults for every start) again", name=name or "?"))
        fields.setToolTip(tr("This board's limits for the server (--mcp-limits); empty: the server's own. Other "
                             "limits give this board's starts an instance of the server of their own."))

        def commit():
            values = {key: str(value) for key, value in fields.values().items()}
            self.set_prop(node_id, "limits", values or None)
        fields.committed.connect(commit)
        self.inspector.addRow(tr("Limits for this board"), fields)
        # (review 0.2.92 app2 r1: a server reached at its endpoint runs no container here - --mcp-limits made its start
        # an instance of its own with limits nothing holds; "Save as the server's defaults…" led to a refused mcp set)
        endpoint = isinstance(definition, dict) and bool(definition.get("endpoint"))
        if isinstance(definition, dict) and any(isinstance(m, dict) and m.get("target") == "/work"
                                                for m in definition.get("mounts") or []) and not \
                node.props.get("project") and not endpoint:
            # The server's /work for this board's starts: its own (the exchange folder), the exchange folder, an empty
            # one, the project or a folder of yours (--mcp-mount NAME:/work=...; user 2026-12-13)
            folder = MF.WorkFolderRow(node.props.get("folder") or "", folders=False)
            folder.setToolTip(safe_tooltip(tr("What the server has as /work in this board's starts (--mcp-mount): the "
                                              "exchange folder (empty, made for the session; you have it as "
                                              "/mcp/NAME), an empty folder only it sees, or the project. A folder of "
                                              "yours: --mcp-mount among the Other options.")))
            folder.committed.connect(lambda: self.set_prop(node_id, "folder", folder.value() or None))
            self.inspector.addRow(tr("Folder /work for this board"), folder)
        if endpoint:
            widgets.set_enabled(fields, False, tr("Reached at its endpoint: no container of it runs here, so limits, "
                                                  "folders, variables and a VPN do not apply."))
        elif not B.launcher_knows(self.sai, "--mcp-limits"):
            why = tr("This sandbox-ai has no --mcp-limits: the server runs with its own limits.")
            widgets.set_enabled(fields, False, why)  # (a click offers the update: too_old_texts)
            self.inspector.addRow("", plain_label(why, role="notice-warn"))
        variables = None
        if isinstance(definition, dict) and ("image" in definition or "rootfs" in definition) and not \
                node.props.get("project") and not endpoint:
            rows = MF.board_rows(MF.variable_rows(self.mcp_entry(name, definition), definition),
                                 node.props.get("variables"))
            variables = MF.VariablesFields(rows, mcp, self.secret_names(), board=True)
            variables.setToolTip(tr("This board's variables for the server (--mcp-env): a value that is no secret, or "
                                    "a secret, in place of the server's own; other values give this board's starts an "
                                    "instance of the server of their own."))

            def commit_variables():
                self.set_prop(node_id, "variables", variables.specs() or None)
            variables.committed.connect(commit_variables)
            self.inspector.addRow(tr("Variables for this board"), variables)
            if not B.launcher_knows(self.sai, "--mcp-env"):
                why = tr("This sandbox-ai has no --mcp-env: the server runs with its own variables.")
                widgets.set_enabled(variables, False, why)
                self.inspector.addRow("", plain_label(why, role="notice-warn"))
        if node.props.get("project") or not name or endpoint:
            return
        self.inspector.addRow("", explanation(tr("These values hold for this board's starts only. \"Use the server's "
                                                 "limits\" discards this board's limits; \"Save as the server's "
                                                 "defaults…\" stores the values shown as the server's own, for every "
                                                 "start.")))
        server = QPushButton(tr("Save as the server's defaults…"))
        server.setToolTip(safe_tooltip(tr("Opens the server's Properties (MCP page) with this board's limits and "
                                          "variables filled in: OK stores them as {name}'s defaults for every start "
                                          "that uses it (every board and project); Cancel changes nothing",
                                          name=name)))

        def save_defaults(_=False):
            values = {"limits": {key: str(value) for key, value in fields.values().items()},
                      "variables": variables.specs() if variables is not None else []}
            self.server_defaults.emit(name, self.host(), values)
        server.clicked.connect(save_defaults)
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(server)
        row.addStretch(1)  # its own size, not the inspector's whole width
        self.inspector.addRow("", holder)
        self.server_defaults_button = server

    def mcp_entry(self, name, definition):
        """The catalog entry server NAME (DEFINITION) was added from, once the catalogs are read (load_mcp_catalog):
        the variables it takes, with their descriptions; None before."""
        entries = getattr(self, "mcp_catalog_entries", None)
        if entries is None or getattr(self, "mcp_catalog_host", LOCAL) != self.host():
            self.load_mcp_catalog()
            return None
        source = str((definition or {}).get("source") or "")
        return entries.get(source) or entries.get(source.rpartition(":")[2]) or entries.get(name)

    def secret_names(self):
        """The names of the secrets of the host it starts on (sandbox-ai secrets list), read in the background once
        per host; [] until then."""
        host = self.host()
        known = getattr(self, "secrets_known", {})
        self.secrets_known = known
        if host not in known:
            known[host] = []

            def done(result, error):
                known[host] = [name for name, _where in result[1]] if error is None and result else []
                if known[host] and self.inspected in self.items and self.board.node(self.inspected).kind == "mcp":
                    self.inspect_timer.start()
            background(lambda: self.sai.host_secrets(host), owner=self, done=done, timeout=60)
        return list(known[host])

    def board_profile(self):
        """(profile, enabled, your keys) of the board's model in its agent (model_profile.py), or None."""
        from . import model_profile as MP
        return MP.board_profile(self.sai, self.board, self.llm_servers)

    def profile_badge(self):
        """The LLM part's line of the model profile ("Model profile: qwen3-coder-next × opencode (verified)"), "!"
        first for a pair known not to work; "" without one."""
        from . import model_profile as MP
        try:
            found = self.board_profile()
        except Exception as _exc:  # noqa: BLE001 - a card is never broken by it
            applog.swallowed("board_view", "profile_badge failed (the card shows none)", _exc)
            return ""
        if found is None:
            return ""
        profile, enabled, _ = found
        bad = enabled and profile.get("status") in MP.WARNING_STATUSES
        return ("! " if bad else "") + MP.badge(profile, enabled)

    def llm_profile_rows(self, node, form=None):
        """The model profile of the board's model in its agent (sandbox-ai applies it under your own values): its
        badge, a switch (off: --no-llm-profile), its values with "your value wins" beside the board's and the
        server's own, and its warnings (a pair known not to work: said, never refused)."""
        from . import model_profile as MP
        form = form if form is not None else self.inspector
        found = self.board_profile()
        llm = self.board.first("llm")
        if llm is None:
            return None
        if found is None:  # a model of no family: the box says nothing is known about it
            self.knowledge_row(form)
            return None
        profile, enabled, mine = found
        holder = QWidget()
        rows = QVBoxLayout(holder)
        rows.setContentsMargins(0, 0, 0, 0)
        headline = plain_label(MP.badge(profile, enabled), selectable=True)
        headline.setAccessibleName(tr("Model profile"))
        whole = "\n".join(MP.details(profile, mine, enabled))
        headline.setToolTip(safe_tooltip(whole))
        rows.addWidget(headline)
        switch = QCheckBox(tr("Apply the model profile (its settings under yours)"))
        switch.setChecked(enabled)
        knows = B.launcher_knows(self.sai, MP.OPTION)
        set_enabled(switch, knows, tr("This sandbox-ai has no --no-llm-profile yet: update it"), tooltip=safe_tooltip(
            tr("sandbox-ai sets the settings measured for this model in this agent - sampling, context length, "
               "turn limit, the agent's own switches - wherever you set nothing yourself; off: --no-llm-profile")))
        node_id = llm.id
        switch.toggled.connect(lambda on: self.set_prop(node_id, MP.OPTION, not on))
        rows.addWidget(switch)
        values = plain_label("\n".join(MP.value_lines(profile, mine, enabled)), role="secondary", selectable=True)
        values.setToolTip(safe_tooltip(whole))
        rows.addWidget(values)
        for warning in MP.warnings(profile):
            rows.addWidget(plain_label(warning, role="notice-warn", selectable=True))
        form.addRow(tr("Model profile"), holder)
        self.profile_label, self.profile_switch, self.profile_values = headline, switch, values
        self.knowledge_row(form)
        return holder

    def knowledge_row(self, form):
        """The "What we know" box of the board's model in its agent (model_profile_view.KnowledgeBox): the pair's
        status in words, then what works, what does not, what is not known yet; none without a model of yours."""
        from . import model_profile as MP
        from .model_profile_view import KnowledgeBox
        try:
            found = MP.board_knowledge(self.sai, self.board, self.llm_servers)
        except Exception as _exc:  # noqa: BLE001 - the properties are never broken by it
            applog.swallowed("board_view", "knowledge_row failed (no box shown)", _exc)
            found = None
        if found is None:
            return None
        box = KnowledgeBox()
        box.set(found)
        form.addRow(tr("What we know"), box)
        self.knowledge_box = box
        return box

    def llm_param_rows(self, node, form=None):
        """The LLM node's own parameters for this board's starts (--llm-param KEY=VALUE, forced for them): empty fields
        leave the server's own (sandbox-ai llm set, the LLM servers page's Parameters…); a value typed in is checked at
        once against sandbox-ai's catalogue (names, types, ranges) and kept only when valid; Reset to defaults empties
        them."""
        from . import llm_params as LP
        from . import llm_params_view as LPV
        node_id = node.id
        form = form if form is not None else self.inspector
        kind = self.llm_kind(node)  # only what this kind of server takes (every parameter while not known)
        catalogue = LP.local_catalogue(self.sai, kind)
        if catalogue is None:
            form.addRow("", plain_label(tr("This sandbox-ai has no model parameters (sandbox-ai llm "
                                           "params): the server's own hold."), role="notice-warn"))
            return
        params = node.props.get("params") if isinstance(node.props.get("params"), dict) else {}
        fields = LPV.ParamsFields(catalogue, {k: v for k, v in params.items() if not k.startswith("loop_guard.")},
                                  force=False, default_text=tr("the server's own"))
        fields.setToolTip(tr("This board's model parameters (--llm-param): in place of the agent's and the server's "
                             "own for these starts; empty: the server's (its Advanced settings… on the LLM servers page)."))
        spec = LP.loop_spec(self.sai)
        layers = LPV.LoopFields(spec, {k[11:]: v for k, v in params.items() if k.startswith("loop_guard.")}) \
            if spec is not None else None

        def commit():
            if not fields.valid() or layers is not None and not layers.valid():
                return
            values = dict(fields.texts())
            values.update({f"loop_guard.{k}": v for k, v in (layers.texts() if layers is not None else {}).items()})
            self.set_prop(node_id, "params", values or None)
        fields.committed.connect(commit)
        form.addRow(tr("Model parameters for this board"), fields)
        self.llm_fields = fields
        info = LPV.server_only_box(LP.server_only(self.sai, kind))
        if info is not None:
            form.addRow("", info)
        if layers is not None:
            layers.committed.connect(commit)
            layers.setToolTip(tr("This board's loop guard (--llm-param loop_guard.LAYER=VALUE); empty: the server's"))
            form.addRow(tr("Loop guard for this board"), layers)
        if not B.launcher_knows(self.sai, "--llm-param"):
            why = tr("This sandbox-ai has no --llm-param: the server's own parameters hold.")
            widgets.set_enabled(fields, False, why)
            if layers is not None:
                widgets.set_enabled(layers, False, why)
            form.addRow("", plain_label(why, role="notice-warn"))

    def mcp_names_known(self):
        """mcp_names() as far as it is known now, without asking another host (a chooser filled again when an answer
        came: asking from there would ask again and again while the host does not answer)."""
        host = self.host()
        if host != LOCAL:
            return list(self.__dict__.get("mcp_known", {}).get(host) or [])
        return self.mcp_names()

    def mcp_names(self):
        """The MCP servers defined on the host the board starts on: this machine's mcp.json, another host's `sandbox-ai
        mcp list --json` (read in the background; [] until then, the inspector shown again after; read again when
        older than MCP_KEEP, after the start's preparation made something there, and when that host is chosen
        again)."""
        host = self.host()
        if host != LOCAL:
            known = self.__dict__.setdefault("mcp_known", {})
            failed = self.__dict__.setdefault("mcp_failed", {})  # {host: when its read failed}: asked again later
            read_at = self.__dict__.setdefault("mcp_read_at", {})  # {host: when it was read}
            if host in failed and known.get(host) is not None and time.monotonic() - failed[host] >= HOST_RETRY:
                del known[host], failed[host]
            stale = known.get(host) is not None and host not in failed and \
                time.monotonic() - read_at.get(host, 0) >= MCP_KEEP
            if host not in known or stale:
                # (once per host, it was: a server added or removed there since - the MCP page, a start's preparation,
                # a terminal - was never seen while the app ran; now read again when older than MCP_KEEP, the list
                # read before offered meanwhile)
                known[host] = known.get(host) if stale else None
                read_at[host] = time.monotonic()

                def done(rows, error):
                    known[host] = sorted(str(row[0]) for row in rows or []) if error is None else []
                    read_at[host] = time.monotonic()
                    if error is not None:
                        failed[host] = time.monotonic()
                    if known[host] and self.inspected in self.items and \
                            self.board.node(self.inspected).kind == "mcp":
                        self.inspect_timer.start()
                    self.refill_mcp_combos()  # (a chooser made meanwhile - the part's guide - was empty)
                background(self.sai.host_mcp_servers, host, owner=self, done=done, timeout=90)
            return list(known[host] or [])
        try:
            return sorted(self.sai.mcp_definitions())
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("board_view", "BoardPage.mcp_names failed (went on without it)", _exc)
            return []

    SSH_KEYS_KEEP = 30  # seconds the SSH keys of a host are offered before they are read again

    def ssh_keys(self):
        """The SSH keys of the host the board starts on, as `sandbox-ai ssh-keys list` has them (records: names, targets, mode -
        never a key): this machine's at once, another host's read in the background ([] until then, the inspector shown
        again when they came), read again when older than SSH_KEYS_KEEP."""
        host = self.host()
        if host == LOCAL:
            try:
                return [dict(entry) for entry in self.sai.module("ssh_keys").load()]
            except Exception as _exc:  # noqa: BLE001 - a record that does not load: said in the row
                applog.swallowed("board_view", "BoardPage.ssh_keys: the SSH keys do not load", _exc)
                return []
        known = self.__dict__.setdefault("ssh_known", {})
        read_at = self.__dict__.setdefault("ssh_read_at", {})
        if host not in known or time.monotonic() - read_at.get(host, 0) >= self.SSH_KEYS_KEEP:
            read_at[host] = time.monotonic()
            known.setdefault(host, [])

            def done(rows, error):
                problems = self.__dict__.setdefault("ssh_problems", {})
                if error is None and isinstance(rows, list):
                    known[host] = rows
                    problems.pop(host, None)
                else:  # (kept, per host: the part says why there are no keys - a host before 0.2.76 has no SSH keys)
                    problems[host] = printable_text(str(error or "no answer"))[-300:]
                if self.inspected in self.items and self.board.node(self.inspected).kind == "ssh":
                    self.inspect_timer.start()
            background(self.sai.host_ssh_keys, host, owner=self, done=done, timeout=90)
        return list(known.get(host) or [])

    def add_ssh_key(self, node_id, host, name="", run=None):
        """Keep a new SSH key on HOST (ssh_key_add: a file or a new one), then the part NODE_ID names it and the keys
        of HOST are read again."""
        from . import ssh_key_add

        def kept(key):
            self.__dict__.setdefault("ssh_read_at", {}).pop(host, None)
            if node_id in self.items:
                self.set_prop(node_id, "name", key)
            if self.inspected in self.items and self.board.node(self.inspected).kind == "ssh":
                self.inspect_timer.start()
        return ssh_key_add.offer(self, self.sai, host, done=kept, name=name if ssh_key_add.NAME.fullmatch(name or "")
                                 else "", run=run)

    def ssh_key_rows(self, node):
        """An SSH key part: which key (one of sandbox-ai ssh-keys list, or a name typed for a key of another host), what it
        reaches and how it is used - the key itself is never here."""
        node_id = node.id
        rows = self.ssh_keys()
        combo = QComboBox()
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        combo.setAccessibleName(tr("SSH key"))
        combo.lineEdit().setPlaceholderText(tr("Choose a key…"))
        for row in rows:
            combo.addItem(printable(row["name"]), row["name"])
        current = str(node.props.get("name") or "")
        index = combo.findData(current)
        if index >= 0:
            combo.setCurrentIndex(index)
        else:
            combo.setEditText(current)

        def chosen(_index=None):
            data = combo.currentData()
            text = data if isinstance(data, str) and combo.currentText() == combo.itemText(combo.currentIndex()) \
                else combo.currentText()
            self.set_prop(node_id, "name", str(text or "").strip())
        combo.activated.connect(chosen)
        combo.lineEdit().editingFinished.connect(chosen)
        self.inspector.addRow(tr("Key"), combo)
        self.disable_if_forbidden(combo, "--ssh-key")
        found = next((row for row in rows if row.get("name") == current), None)
        host = self.host()
        problem = self.__dict__.get("ssh_problems", {}).get(host) if host != LOCAL else None
        if found is None and problem:
            text = str(problem)
            old = re.search(r"invalid choice|unrecognized arguments|unknown command", text)
            if old:  # (the row's own button updates it: update_offer)
                text = tr("its sandbox-ai is older than 0.2.76 and has no SSH keys")
            said = tr("The SSH keys of {host} could not be read: {error}", host=printable(host), error=text)
            self.inspector.addRow(plain_label(said, role="notice-warn", selectable=True))
            if old:  # (updated, its keys are read again)
                from . import update_offer
                update = update_offer.UpdateButton(self, then=lambda: (
                    self.__dict__.setdefault("ssh_read_at", {}).pop(host, None),
                    self.__dict__.setdefault("ssh_problems", {}).pop(host, None), self.inspect_timer.start()))
                update.show_for(host)
                self.inspector.addRow("", update)
            return
        if found is None:  # (no key of that name there: kept from here - a file or a new one - and named at once)
            keep = QPushButton(tr("Keep a new key…"))
            keep.setObjectName("ssh_key_add_button")
            keep.setToolTip(safe_tooltip(
                tr("A key file of this computer or a new key, kept as a secret on this computer, where the start "
                   "runs") if host == LOCAL else
                tr("A key file of this computer or a new key, kept as a secret on {host}, where the start runs",
                   host=printable(host))))
            keep.clicked.connect(lambda _=False, name=current: self.add_ssh_key(node_id, host, name))
            self.inspector.addRow(tr("No key yet"), keep)
            return
        self.inspector.addRow(tr("Reaches"), plain_label(printable(", ".join(found.get("targets") or []))))
        if found.get("mode") == "agent":  # a key container with an agent socket: no MCP server, no commands or transfers of its own
            self.inspector.addRow(plain_label(tr("This key is of the mode agent: a key container whose socket the agent's "
                                                 "sandbox gets (SSH_AUTH_SOCK). The session is encrypted: only the mode mcp "
                                                 "lets sandbox-ai see or limit what the agent does on the target."),
                                              role="notice-warn"))
            return
        self.inspector.addRow(tr("Commands"), plain_label(printable({
            "read-free": tr("what only reads runs at once, the rest is asked"), "ask-all": tr("every command is asked"),
            "allowlist": tr("the commands of its allow list run at once, the rest is asked"),
            "free": tr("none is asked")}.get(found.get("commands"), str(found.get("commands")))))
        )
        self.inspector.addRow(tr("Transfers"), plain_label(printable({
            "no-secrets": tr("no keys, no secrets, a size limit"), "off": tr("none"),
            "free": tr("without these checks")}.get(found.get("transfers"), str(found.get("transfers"))))))
        self.inspector.addRow(explanation(tr("Its image is built when a start first needs it (asked first).")))

    def mcp_chooser(self, node):
        """Every MCP server there is to choose from: those defined here (sandbox-ai mcp list, the built-in ones),
        the project's own (.sandbox-ai.json) and, once read, the catalogs' entries not added yet (marked: they are
        added on the MCP page first). A name may still be typed (a server of another host)."""
        node_id = node.id
        combo = self.mcp_combo(node.props.get("name", ""))

        def chosen(_index=None):
            data = combo.currentData()
            text = data if isinstance(data, str) and combo.currentText() == combo.itemText(combo.currentIndex()) \
                else combo.currentText()
            self.set_prop(node_id, "name", str(text or "").strip())
        combo.activated.connect(chosen)
        combo.lineEdit().editingFinished.connect(chosen)
        return combo

    def mcp_combo(self, current):
        """An editable combo box of every MCP server there is to choose from (see mcp_chooser), CURRENT chosen (or
        typed in when it lists no such server); its items' data are the names. The inspector and the guide use it."""
        combo = QComboBox()
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        combo.lineEdit().setPlaceholderText(tr("Choose a server…"))
        self.fill_mcp_combo(combo, current)
        # Another host's servers and catalog come later (SSH, in the background): the chooser is filled again then.
        self.__dict__.setdefault("mcp_combos", []).append(weakref.ref(combo))
        return combo

    def mcp_state(self):
        """Where the list of the board's host stands: "reading" (asked, not here yet), "failed" (it did not answer)
        or "listed" - this machine's always. After mcp_names(), which asks."""
        host = self.host()
        if host == LOCAL:
            return "listed"
        if self.__dict__.get("mcp_known", {}).get(host) is None:
            return "reading"
        return "failed" if host in self.__dict__.get("mcp_failed", {}) else "listed"

    def refill_mcp_combos(self):
        """Every MCP chooser still shown, filled again with what is known now; what it shows (chosen or typed) stays."""
        kept = []
        for ref in self.__dict__.get("mcp_combos", []):
            combo = ref()
            if combo is None or not alive(combo):
                continue
            kept.append(ref)
            index = combo.currentIndex()
            data = combo.itemData(index) if index >= 0 else None
            text = data if isinstance(data, str) and combo.currentText() == combo.itemText(index) \
                else combo.currentText()
            blocked = combo.blockSignals(True)
            self.fill_mcp_combo(combo, str(text or ""), read=False)
            combo.blockSignals(blocked)
        self.mcp_combos = kept

    def fill_mcp_combo(self, combo, current, read=True):
        """COMBO's rows (see mcp_chooser), CURRENT chosen or typed in. A list that is still on its way, did not come or
        is empty says so in one row that cannot be chosen: an empty list does not open, and nothing said why (user
        report 2026-11-26, a Board on another host)."""
        combo.clear()
        names = self.mcp_names() if read else self.mcp_names_known()
        state = self.mcp_state()
        own = sorted(name for name in B.project_servers(self.board) if name not in names)
        for name in names:
            combo.addItem(name, name)
        for name in own:
            combo.addItem(tr("{name} (the project's own)", name=name), name)
        catalog = getattr(self, "mcp_catalog_names", None)
        if catalog is None or getattr(self, "mcp_catalog_host", LOCAL) != self.host():
            # (read for the host chosen: another host's catalog, not this machine's - what a start adds there)
            catalog = catalog if getattr(self, "mcp_catalog_host", LOCAL) == self.host() else None
            if read:
                self.load_mcp_catalog()
                if getattr(self, "mcp_catalog_host", LOCAL) == self.host():  # (it answered at once)
                    catalog = getattr(self, "mcp_catalog_names", None)
        for name in sorted(set(catalog or ()) - set(names) - set(own)):
            index = combo.count()
            combo.addItem(tr("{name} (catalog: added at the start, asked first)", name=name), name)
            combo.setItemData(index, tr("Not added on this host yet: Start adds it from its catalog after asking (or the "
                                        "MCP page now)"), Qt.ItemDataRole.ToolTipRole)
        note = None
        if state == "reading":
            note = tr("Reading the MCP servers of {host}…", host=printable(self.host()))
        elif state == "failed" and not names:
            note = tr("The MCP servers of {host} could not be read: type a name, or open this again in a minute",
                      host=printable(self.host()))
        elif combo.count() == 0 and catalog is not None:
            note = tr("No MCP server yet: the MCP servers page adds one")
        elif combo.count() == 0:
            note = tr("Reading the catalogs…")
        if note:
            combo.addItem(note)
            widgets.set_row_enabled(combo, combo.count() - 1, False, selectable=False)  # (said, not chosen)
        index = combo.findData(current) if current else -1
        if index >= 0:
            combo.setCurrentIndex(index)
        else:
            combo.setCurrentIndex(-1)
            combo.setEditText(current)

    def load_mcp_catalog(self):
        """The catalogs' entries of the board's host (sandbox-ai mcp catalog: a command, so in the background), once per
        host chosen - another host's own (`mcp catalog --json` there: what a start adds there), not this machine's."""
        host = self.host()
        if getattr(self, "mcp_catalog_loading", None) == host:
            return
        self.mcp_catalog_loading = host

        def read():
            if host == LOCAL:
                return self.sai.mcp_catalog()
            data = self.sai.host_json(host, "mcp", "catalog", "--json", timeout=150)
            listed = data.get("entries", []) if isinstance(data, dict) else []
            return [(str(e.get("prefix") or ""), e) for e in listed if isinstance(e, dict)], []

        def done(result, error):
            self.mcp_catalog_loading = None
            if host != self.host():  # (another host chosen meanwhile: its own is read)
                return
            self.mcp_catalog_host = host
            entries = result[0] if isinstance(result, tuple) and result else []
            self.mcp_catalog_names = sorted({str(entry.get("name")) for _prefix, entry in entries
                                             if isinstance(entry, dict) and entry.get("name")}) if not error else []
            # By id and name: an MCP part's variables (their descriptions, required or secret) from its entry.
            self.mcp_catalog_entries = {} if error else {
                key: entry for _prefix, entry in entries if isinstance(entry, dict)
                for key in (entry.get("id"), entry.get("name")) if isinstance(key, str)}
            if self.inspected in self.items and self.board.node(self.inspected).kind == "mcp":
                self.inspect_timer.start()
            self.refill_mcp_combos()
        background(read, owner=self, done=done, timeout=180)
