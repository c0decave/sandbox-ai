"""A part of board_view.py (see BOARD_VIEW_PARTS: the parts run in its namespace, in order). A mixin of BoardPage: service images, kits, ways to sign in, what is live, the language model rows."""
from __future__ import annotations


class BoardImagesMixin:
    """Service images, kits, ways to sign in, what is live, the language model rows (BoardPage)."""

    # -- services and your own images --

    def set_user_images(self, rows, bases, host=LOCAL, templates=None, error=None):
        """Your images and the variants' bases of the host the board starts on (backend.user_images, variant_bases),
        read in the background: the service nodes choose from them, the checks and the score use them. TEMPLATES:
        sandbox-ai's own Containerfiles there (backend.service_templates: offered, built when a start needs one);
        ERROR: why ROWS is None (the host did not answer, an older sandbox-ai) - said in the list, never "none"."""
        if host != self.host():  # (an answer of a host before: the board's own host is read now)
            if getattr(self, "user_images_loading", False) in (host, True):
                self.user_images_loading = False
            self.load_user_images()
            return
        self.user_images_loading = False
        before = (getattr(self, "user_images", None), getattr(self, "user_images_failed", False),
                  getattr(self, "image_bases", None), getattr(self, "image_templates", None))
        self.user_images_failed = rows is None  # not answered: the services' images are not checked then
        self.user_images_error = (str(error or "") or None) if rows is None else None
        self.user_images = rows if isinstance(rows, list) else []
        self.user_images_read_at = time.monotonic()
        self.image_bases = bases if isinstance(bases, dict) else {}
        self.image_templates = {str(row["image"]): row for row in templates or []
                                if isinstance(row, dict) and isinstance(row.get("image"), str)}
        opened = []
        for combo in getattr(self, "image_combos", []):  # (the guide's question, open meanwhile: its list now)
            if alive(combo):
                typed = combo.currentData() if combo.currentText() == combo.itemText(combo.currentIndex()) else \
                    combo.currentText()
                self.fill_image_combo(combo, typed if typed not in (OTHER_IMAGE, ADD_IMAGE) else "")
                if isinstance(combo, OpeningCombo) and combo.popup_open():
                    opened.append(combo)
        self.image_combos = []
        self.refresh()
        changed = before != (self.user_images, self.user_images_failed, self.image_bases, self.image_templates)
        if changed and self.inspected in self.items and self.board.node(self.inspected) is not None and \
                self.board.node(self.inspected).kind in ("service", "engine"):
            # The inspector anew - never under an image list the user holds open (its read was what came back):
            # once that one closes. Unchanged, the lists were filled in place and nothing else depends on them.
            if opened:
                def again(combo=opened[0]):
                    if alive(self) and alive(combo):
                        combo.closed.disconnect(again)
                    if alive(self):
                        self.inspect_timer.start()
                opened[0].closed.connect(again)
            else:
                self.inspect_timer.start()
        then, self.after_images = getattr(self, "after_images", None), None
        if then is not None:  # a start waited for them (read just now: a failed read is not tried again by it)
            self.images_just_read = True
            try:
                then()
            finally:
                self.images_just_read = False

    def images_changed(self, host):
        """image_changes: images changed on HOST (None: a host nobody named) - the board's own host: your images, the
        variants' bases and the templates are read again (a service's image built by the fix plan was "none of
        yours" until the board was opened anew)."""
        if (host is None or host == self.host()) and hasattr(self, "user_images"):
            self.load_user_images()

    def load_user_images(self):
        """Your images, the variants' bases and sandbox-ai's own templates of the board's host, read in the background
        (set_user_images). A read of another host still under way does not hold this one up (a slow host kept the
        next one's list at "Reading…" until it answered): its late answer is dropped."""
        host = self.host()
        if getattr(self, "user_images_loading", False) == host:
            return
        self.user_images_loading = host
        self.user_images_token = token = getattr(self, "user_images_token", 0) + 1

        def read():
            rows, bases, templates, why = [], {}, [], None
            try:
                rows = self.sai.user_images(host)
            except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai or a host that does not answer: said
                applog.swallowed("board_view", "load_user_images.read: an older sandbox-ai or a host that does …", _exc)
                rows, why = None, str(_exc) or type(_exc).__name__
            try:
                bases = self.sai.variant_bases(host)
            except Exception as _exc:  # noqa: BLE001
                applog.swallowed("board_view", "load_user_images.read failed (went on without it)", _exc)
                bases = {}
            if hasattr(self.sai, "service_templates"):
                try:
                    templates = self.sai.service_templates(host)
                except Exception as _exc:  # noqa: BLE001 - none offered then
                    applog.swallowed("board_view", "load_user_images.read: sandbox-ai's own templates", _exc)
                    templates = []
            return rows, bases, templates, why

        def done(result, error):
            if token != getattr(self, "user_images_token", token):
                return  # (a read of the board's host now is under way: this answer is another one's)
            if error is None and isinstance(result, tuple) and len(result) == 4:
                rows, bases, templates, why = result
            else:
                rows, bases, templates, why = None, {}, [], str(error or "") or None
            self.set_user_images(rows, bases, host, templates=templates, error=why)
        background(read, owner=self, done=done, timeout=180,
                   what=f"reading the images for services on {host} (sandbox-ai images list, templates)")

    def image_combo(self, current):
        """A drop-down to choose a service's image from: your images (sandbox-ai images list: those pulled and built,
        each with its kind and what it is pinned as), sandbox-ai's own Containerfiles (images templates: built when a
        start needs one), why agent images are none of them, the Images page to add one, then "Other…" for a name
        typed in - CURRENT chosen, or typed in when it lists no such image. Read in the background where not known
        yet: the list follows once read. The inspector and the guide's question use it; its items' data are the
        names."""
        combo = OpeningCombo()
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        combo.lineEdit().setPlaceholderText(tr("Choose one of your images, or type a name…"))
        combo.setAccessibleName(tr("Image"))
        combo.setToolTip(tr("One of your images (sandbox-ai images list; the Images page adds them) or one of "
                            "sandbox-ai's own (built when a start needs it), or Other… for a name typed in"))
        self.fill_image_combo(combo, current)
        combo.chosen_value = str(current or "")
        if getattr(self, "user_images", None) is None:
            self.load_user_images()
            waiting = getattr(self, "image_combos", [])
            self.image_combos = [c for c in waiting if alive(c)] + [combo]

        def other(_index):
            data = combo.itemData(_index)
            if data == OTHER_IMAGE:
                combo.setCurrentIndex(-1)
                combo.setEditText("")
                combo.lineEdit().setFocus()
            elif data == ADD_IMAGE:  # the Images page (Your images: Add from a registry, from a Containerfile)
                combo.adding = True  # (the inspector's own handler, after this one, leaves the image as it is)
                self.fill_image_combo(combo, combo.chosen_value)
                self.images_wanted.emit()
            elif isinstance(data, str):
                combo.chosen_value = data
        combo.activated.connect(other)
        combo.lineEdit().editingFinished.connect(
            lambda: setattr(combo, "chosen_value", combo.currentText().strip())
            if combo.currentText() != combo.itemText(combo.currentIndex()) else None)
        combo.opening.connect(lambda: self.reread_user_images(combo))
        return combo

    def names_changed(self, kind, host):
        if kind == "image" and alive(self) and host == self.host():
            self.user_images_read_at = 0.0

    def reread_user_images(self, combo=None):
        """Your images read again (an image combo opened: one added meanwhile, in a terminal or on the Images page, is
        offered); COMBO is filled once they are. Not again while a read runs or one ended a moment ago."""
        if combo is not None:
            waiting = getattr(self, "image_combos", [])
            self.image_combos = [c for c in waiting if alive(c) and c is not combo] + [combo]
        if getattr(self, "user_images_loading", False) or \
                time.monotonic() - getattr(self, "user_images_read_at", 0.0) < 3.0:
            return
        self.load_user_images()

    def host_words(self):
        """The board's host by name (this computer's texts are whole texts of their own)."""
        return printable(self.host())

    def images_failed_text(self):
        """Why your images of the board's host are not known (their read failed), in words: an older sandbox-ai
        there (no images list) names its update."""
        error = printable_text(str(getattr(self, "user_images_error", None) or ""))
        here = self.host() == LOCAL
        if "invalid choice" in error:
            return tr("Your images on this computer could not be read: its sandbox-ai has no images list - update it "
                      "(sandbox-ai update)") if here else \
                tr("Your images on {host} could not be read: its sandbox-ai has no images list - update it "
                   "(Hosts page, or sandbox-ai update there)", host=self.host_words())
        error = " ".join(error.split())[-200:] or tr("no answer")
        return tr("Your images on this computer could not be read: {error} (opening the list reads them again)",
                  error=error) if here else \
            tr("Your images on {host} could not be read: {error} (opening the list reads them again)",
               host=self.host_words(), error=error)

    def offered_templates(self):
        """{image: template row} of sandbox-ai's own Containerfiles the board's host has that are not one of your
        images by that name (one that is - built already, or another image of yours of that name - is yours)."""
        mine = {str(row.get("name")) for row in getattr(self, "user_images", None) or [] if isinstance(row, dict)}
        return {name: entry for name, entry in (getattr(self, "image_templates", None) or {}).items()
                if name not in mine}

    def fill_image_combo(self, combo, current):
        """COMBO (image_combo) with your images as known now, sandbox-ai's own templates, why agent images are none,
        the Images page, "Other…" last, CURRENT chosen or typed in."""
        text = str(current or "")
        combo.blockSignals(True)
        combo.clear()

        def note(words, tooltip=None):
            combo.addItem(words, None)
            widgets.set_row_enabled(combo, combo.count() - 1, False)
            if tooltip:
                combo.setItemData(combo.count() - 1, safe_tooltip(tooltip), Qt.ItemDataRole.ToolTipRole)
        rows = getattr(self, "user_images", None)
        for entry in rows or []:
            if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                kind = {"pulled": tr("pulled"), "built": tr("built")}.get(entry.get("kind"), "")
                own = entry.get("builtin")
                combo.addItem(f"{entry['name']} · " + (f"{kind} · " if kind else "")
                              + (tr("from sandbox-ai's {template}", template=printable(own)) if isinstance(own, str)
                                 else printable(entry.get("ref") or entry.get("image") or "")), entry["name"])
                combo.setItemData(combo.count() - 1, safe_tooltip(printable(entry.get("image") or "")),
                                  Qt.ItemDataRole.ToolTipRole)
        if rows is None:
            note(tr("Reading your images (sandbox-ai images list)…"))
        elif getattr(self, "user_images_failed", False):
            note(self.images_failed_text())
        elif not rows:
            note(tr("No images of yours yet on this computer (the Images page adds one)") if self.host() == LOCAL else
                 tr("No images of yours yet on {host} (the Images page adds one)", host=self.host_words()))
        for name, entry in sorted(self.offered_templates().items(), key=lambda item: (not item[1].get("ready"), item[0])):
            if entry.get("ready") is True:  # a ready service (postgres, redis …): its release and what it is
                from .ready_services import label
                combo.addItem(tr("{service} · ready, built when needed", service=label({**entry, "template": name})),
                              name)
            else:
                combo.addItem(tr("{name} · sandbox-ai's own, built when needed", name=printable(name)), name)
            description = printable(str(entry.get("description") or "")).rstrip(".")
            template = printable(str(entry.get("template") or name))
            combo.setItemData(combo.count() - 1, safe_tooltip(tr(
                "{description}. sandbox-ai's own Containerfile ({template}): built on this computer when a start "
                "needs it (you are asked first; the output is in the tab Preparing the start), its FROM pinned by "
                "digest. UNCHECKED like your images.", description=description, template=template)
                if self.host() == LOCAL else tr(
                "{description}. sandbox-ai's own Containerfile ({template}): built on {host} when a start needs it "
                "(you are asked first; the output is in the tab Preparing the start), its FROM pinned by digest. "
                "UNCHECKED like your images.", description=description, template=template, host=self.host_words())),
                Qt.ItemDataRole.ToolTipRole)
        note(tr("Agent images and their variants are not service images: they run an agent under the sandbox's "
                "supervisor, not a program beside it"),
             tr("A service is a container of an image of yours, pinned when it was added (sandbox-ai images pull or "
                "build-image) with the user it runs as and its ports. An agent's image or a variant (Images page, "
                "sandbox-ai build) starts the sandbox's own supervisor - its firewall and proxy need the capabilities "
                "a service never gets - so it cannot run as one; a variant is chosen in the Engine part. The images "
                "of MCP servers are their own (MCP page)."))
        combo.addItem(tr("Add a service image (Images page)…"), ADD_IMAGE)
        combo.addItem(tr("Other…"), OTHER_IMAGE)
        index = combo.findData(text) if text else -1
        combo.setCurrentIndex(index)
        if index < 0:
            combo.setEditText(text)
        combo.blockSignals(False)

    def user_image_names(self):
        """The names of your images, or None while they are not known (the check of the services leaves it then)."""
        rows = getattr(self, "user_images", None)
        if rows is None or getattr(self, "user_images_failed", False):
            return None
        return {str(row.get("name")) for row in rows if isinstance(row, dict)}

    def template_names(self):
        """The images of sandbox-ai's own Containerfiles on the board's host (built when a start needs one)."""
        return set(getattr(self, "image_templates", None) or {})

    def service_rows(self, node):
        """The service node's properties: its name, one of your images (or add one), ports, readiness, variables,
        secrets (names only), data folders, user, read-only root and limits; edited as the spec sandbox-ai reads."""
        node_id = node.id
        if getattr(self, "user_images", None) is None:
            self.load_user_images()
        props = dict(node.props)
        warning = plain_label(tr("UNCHECKED: the image of a service has been reviewed by nobody. The service runs "
                                 "beside the agent, in the sandbox's pod, behind the same firewall and connection proxy; "
                                 "the agent reaches it at localhost:PORT. Treat what it returns as untrusted."),
                              role="notice-error", selectable=True)
        self.inspector.addRow(warning)
        if props.get("raw"):
            self.inspector.addRow(tr("As given"), plain_label(printable(props["raw"]), selectable=True))
            if props.get("error"):
                self.inspector.addRow(plain_label(printable(props["error"]), role="notice-error", selectable=True))
            return

        def update(**changes):
            current = self.board.node(node_id)
            if current is None:
                return
            merged = {**current.props, **changes}
            if merged == current.props:
                return

            def apply():
                current.props = merged
            self.change(tr("Change {name}", name=tr("Service (container)")), apply)

        name = QLineEdit(str(props.get("name", "")))
        name.setPlaceholderText(tr("e.g. db or cache"))
        name.editingFinished.connect(lambda: update(name=name.text().strip()))
        self.inspector.addRow(tr("Name"), name)
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        image = self.image_combo(props.get("image"))

        def image_chosen(_index=None):
            if getattr(image, "adding", False):
                image.adding = False
                return  # the Images page: nothing chosen, the image stays
            if image.currentData() == OTHER_IMAGE:
                return  # "Other…": the field is emptied for a name typed in
            data = image.currentData()
            text = data if isinstance(data, str) and image.currentText() == image.itemText(image.currentIndex()) \
                else image.currentText()
            update(image=str(text or "").strip())
            entry = next((e for e in getattr(self, "user_images", None) or [] if e.get("name") == text), None)
            current = self.board.node(node_id)
            if entry is not None and current is not None and not current.props.get("ports") and entry.get("ports"):
                update(ports=[p for p in entry["ports"] if isinstance(p, int)][:16])  # the ports the image names
            # One of sandbox-ai's own Containerfiles that brings what its service starts with (android-emulator: its
            # ports, /dev/kvm, its limits): shown in the fields, where none of it was set here yet.
            own = self.offered_templates().get(str(text or "").strip()) or (getattr(self, "image_templates", None)
                                                                             or {}).get(str((entry or {}).get(
                                                                                 "builtin") or ""))
            current = self.board.node(node_id)
            if own and current is not None and not current.props.get("ports") and not current.props.get("devices"):
                brought = B.template_props(self.sai, current.props.get("name"), str(text or "").strip(), own)
                if brought:
                    update(**{key: value for key, value in brought.items() if key not in ("name", "image")})
        image.activated.connect(image_chosen)
        image.lineEdit().editingFinished.connect(image_chosen)
        row.addWidget(image, 1)
        add = QPushButton(tr("Add…"))
        add.setToolTip(tr("Add one of your images: from a registry (pulled once, pinned by digest) or your own "
                          "Containerfile"))
        menu = QMenu(add)
        menu.addAction(tr("Add from a registry…"), lambda: self.add_user_image(node_id, "pull"))
        menu.addAction(tr("Add from a Containerfile…"), lambda: self.add_user_image(node_id, "build"))
        add.setMenu(menu)
        row.addWidget(add)
        self.inspector.addRow(tr("Image"), holder)
        if getattr(self, "user_images", None) is None:
            self.inspector.addRow(plain_label(tr("Reading your images (sandbox-ai images list)…"), role="secondary"))
        elif getattr(self, "user_images_failed", False):
            self.inspector.addRow(plain_label(self.images_failed_text(), role="notice-error", selectable=True))
        entry = next((e for e in getattr(self, "user_images", None) or [] if e.get("name") == props.get("image")), None)
        if entry is not None:
            self.inspector.addRow(tr("Pinned as"), plain_label(printable(entry.get("image") or ""), selectable=True))
        template = self.offered_templates().get(props.get("image")) if entry is None else None
        if template is not None:
            here = self.host() == LOCAL
            self.inspector.addRow(explanation(tr(
                "{name} is sandbox-ai's own Containerfile ({description}): it is built on this computer when a start "
                "needs it - you are asked first, the output is in the tab Preparing the start - and pinned like your "
                "images (UNCHECKED).", name=printable(props.get("image")),
                description=printable(str(template.get("description") or "")).rstrip(".")) if here else tr(
                "{name} is sandbox-ai's own Containerfile ({description}): it is built on {host} when a start needs "
                "it - you are asked first, the output is in the tab Preparing the start - and pinned like your images "
                "(UNCHECKED).", name=printable(props.get("image")),
                description=printable(str(template.get("description") or "")).rstrip("."), host=self.host_words()),
                selectable=True))
            terms = backend.license_terms(template)
            if terms:
                self.inspector.addRow(explanation(tr(
                    "It is built from {by}'s downloads, published under the {title} ({url}), which forbids passing "
                    "them on: sandbox-ai ships nothing of them, the build fetches and checks each file on this "
                    "computer. You are asked to accept that licence before it is built.", by=printable(terms["by"]),
                    title=printable(terms["title"]), url=printable(terms["url"])) if here else tr(
                    "It is built from {by}'s downloads, published under the {title} ({url}), which forbids passing "
                    "them on: sandbox-ai ships nothing of them, the build fetches and checks each file on {host}. "
                    "You are asked to accept that licence before it is built.", by=printable(terms["by"]),
                    title=printable(terms["title"]), url=printable(terms["url"]), host=self.host_words()),
                    selectable=True))
        own = template or (getattr(self, "image_templates", None) or {}).get(str((entry or {}).get("builtin") or ""))
        if own and own.get("spec"):
            self.inspector.addRow(explanation(tr(
                "Its service starts with what its Containerfile brings ({spec}); what you set here replaces it key "
                "by key.", spec=printable(str(own["spec"]))), selectable=True))

        def number_list(text):
            return [int(part) for part in re.split(r"[\s,]+", text.strip()) if part.isdecimal()]  # (not isdigit: "²" is no number)
        ports = QLineEdit(", ".join(str(p) for p in props.get("ports") or []))
        ports.setPlaceholderText(tr("e.g. 5432 (the agent reaches it at localhost:5432)"))
        ports.editingFinished.connect(lambda: update(ports=number_list(ports.text())))
        self.inspector.addRow(tr("Ports"), ports)
        ready = QLineEdit("" if props.get("ready") is None else str(props["ready"]))
        ready.setPlaceholderText(tr("the first port; none: do not wait"))
        ready.setToolTip(tr("The agent starts once this port accepts connections"))

        def ready_value():
            text = ready.text().strip()
            return int(text) if text.isdecimal() else "none" if text == "none" else None
        ready.editingFinished.connect(lambda: update(ready=ready_value()))
        self.inspector.addRow(tr("Ready when"), ready)
        timeout = QLineEdit(str(props.get("ready_timeout", B.SERVICE_DEFAULTS["ready_timeout"])))
        timeout.editingFinished.connect(lambda: update(ready_timeout=int(timeout.text()) if timeout.text().strip()
                                                       .isdecimal() else B.SERVICE_DEFAULTS["ready_timeout"]))
        self.inspector.addRow(tr("Wait at most (s)"), timeout)
        # Its variables, secrets and data folders: one field of kinds (list_fields; each value a line of before).
        def env_values(lines):
            found = []
            for line in lines:
                key, has_value, value = line.partition("=")
                found.append({"name": key.strip(), "value": value} if has_value else
                             {"name": key.strip(), "from_host": True})
            return found

        def secret_values(lines):
            found = []
            for line in lines:
                key, _, secret = line.partition("=")
                found.append({"name": key.strip(), "secret": secret.strip() or key.strip()})
            return found

        def lists_changed(key, values):
            if key == "env":
                update(env=env_values(values))
            elif key == "secrets":
                update(secrets=secret_values(values))
            elif key == "devices":
                update(devices=list(dict.fromkeys(v.strip() for v in values if v.strip())))
            else:
                update(data=[v.strip() for v in values if v.strip()],
                       keep=bool(values) and bool(self.board.node(node_id).props.get("keep")))
        lists = LF.ListFields([
            LF.ListKind("env", tr("Variables"), placeholder="KEY=VALUE", tip=tr(
                "KEY=VALUE per line (nothing secret: it is in the project file); KEY alone passes your variable")),
            LF.ListKind("secrets", tr("Secrets"), placeholder="KEY=SECRET", tip=tr(
                "KEY=SECRET per line: KEY gets the secret SECRET of sandbox-ai secrets (only its name is kept)")),
            LF.ListKind("data", tr("Data folders"), placeholder="/data", tip=tr(
                "a writable folder per line, e.g. /data")),
            LF.ListKind("devices", tr("Devices"), placeholder="/dev/kvm", tip=tr(
                "a device of this computer per line, for the service alone - never for the agent: a path under /dev "
                "or usb:VENDOR:PRODUCT (not in the security modes high and paranoid)"))], {
            "env": [(f"{e['name']}" if e.get("from_host") else f"{e['name']}={e.get('value', '')}")
                    for e in props.get("env") or []],
            "secrets": [e["name"] if (e.get("secret") or e["name"]) == e["name"] else f"{e['name']}={e['secret']}"
                        for e in props.get("secrets") or []],
            "data": list(props.get("data") or []), "devices": list(props.get("devices") or [])},
            name=tr("Variables, secrets, data folders, devices"))
        if self.list_kinds.get("service"):
            lists.choose_kind(self.list_kinds["service"])
        lists.kind_chosen.connect(lambda key: self.list_kinds.__setitem__("service", key))
        lists.changed.connect(lists_changed)
        lists.set_provider("secrets", functools.partial(self.secret_suggestions, "--secret-env"))
        self.inspector.addRow(tr("Variables, secrets, data folders, devices"), lists)
        for key in ("env", "secrets", "data", "devices"):
            self.option_fields[f"service:{key}"] = lists  # (where the keyboard was, when the rows are made anew)
        keep = QCheckBox(tr("keep the data with the start (a Podman volume; else a tmpfs that goes with the run)"))
        keep.setChecked(bool(props.get("keep")))
        keep.setEnabled(bool(props.get("data")))
        keep.toggled.connect(lambda on: update(keep=bool(on)))
        self.inspector.addRow("", keep)
        user = QLineEdit(str(props.get("user") or ""))
        user.setPlaceholderText(tr("the image's own user; UID or UID:GID"))
        user.editingFinished.connect(lambda: update(user=user.text().strip() or None))
        self.inspector.addRow(tr("User"), user)
        read_only = QCheckBox(tr("read-only root file system"))
        read_only.setChecked(props.get("read_only", True) is not False)
        read_only.toggled.connect(lambda on: update(read_only=bool(on)))
        self.inspector.addRow("", read_only)
        for key, label, hint in (("memory", tr("Memory"), "512m"), ("cpus", tr("CPUs"), "1"),
                                 ("pids", tr("Processes"), "256")):
            edit = QLineEdit(str(props.get(key, B.SERVICE_DEFAULTS[key])))
            edit.setPlaceholderText(hint)

            def changed(edit=edit, key=key):
                text = edit.text().strip() or str(B.SERVICE_DEFAULTS[key])
                update(**{key: int(text) if key == "pids" and text.isdecimal() else text})
            edit.editingFinished.connect(changed)
            self.inspector.addRow(label, edit)
        self.service_command_rows(node_id, props, own, update)
        self.inspector.addRow(tr("Option"), plain_label("--service " + B.service_spec(self.board.node(node_id).props),
                                                        selectable=True))

    def service_command_rows(self, node_id, props, own, update):
        """The service's capabilities (cap=: for it alone, what each allows said under the field), its files folder
        (files=), the pcap service's filter (filter=), its entrypoint and command (words as a shell splits them; no
        shell runs them)."""
        import shlex
        from . import service_tools
        caps = QLineEdit("+".join(str(cap) for cap in props.get("caps") or []))
        caps.setPlaceholderText(tr("none; e.g. NET_RAW"))
        caps.setToolTip(tr("Capabilities for the service alone, never for the agent: NAME+NAME (sandbox-ai checks the "
                           "names)"))
        caps.editingFinished.connect(lambda: update(caps=[part.strip().upper() for part in
                                                          re.split(r"[+\s,]+", caps.text()) if part.strip()]))
        self.inspector.addRow(tr("Capabilities"), caps)
        meanings = service_tools.cap_meanings(self.sai, props.get("caps") or [])
        if meanings:
            self.inspector.addRow(plain_label(meanings, role="notice-error", selectable=True))
        files = QLineEdit(str(props.get("files") or ""))
        files.setPlaceholderText(tr("none; e.g. /pcap"))
        files.setToolTip(tr("A folder of the service whose files go to a folder of the run on its host (sandbox-ai "
                            "service files)"))
        files.editingFinished.connect(lambda: update(files=files.text().strip() or None))
        self.inspector.addRow(tr("Files folder"), files)
        pcap = (getattr(self, "image_templates", None) or {}).get("pcap")
        if props.get("filter") or (own is not None and own is pcap) or props.get("image") == "pcap":
            capture = QLineEdit(str(props.get("filter") or ""))
            capture.setPlaceholderText(tr("every packet; e.g. tcp port 443"))
            capture.setToolTip(tr("What tcpdump keeps (a BPF filter)"))
            capture.editingFinished.connect(lambda: update(filter=capture.text().strip() or None))
            self.inspector.addRow(tr("Filter"), capture)
        for key, label, hint in (("entrypoint", tr("Entrypoint"), tr("the image's own")),
                                 ("cmd", tr("Command"), tr("the image's own; e.g. redis-server --port 7000"))):
            edit = QLineEdit(shlex.join(str(word) for word in props.get(key) or []))
            edit.setPlaceholderText(hint)
            edit.setToolTip(tr("Words as a shell splits them; no shell runs them (no commas)"))

            def command_changed(edit=edit, key=key):
                try:
                    words = shlex.split(edit.text())
                except ValueError:
                    words = None  # (an open quote: kept as it was; the field says it)
                if words is None:
                    edit.setToolTip(tr("An open quote: not taken"))
                    return
                update(**{key: words or None})
            edit.editingFinished.connect(command_changed)
            self.inspector.addRow(label, edit)

    def add_user_image(self, node_id, how):
        """Add one of your images from the service's properties (the Images page's dialogs, its command in the
        background); the service then uses it."""
        from .images_page import BuildImageDialog, PullDialog
        host = self.host()
        taken = sorted(self.user_image_names() or ())
        dialog = PullDialog(self, taken) if how == "pull" else \
            BuildImageDialog(self, taken, local=host == LOCAL, host=host)
        if not widgets.exec_dropped(dialog):
            return
        name = dialog.chosen_name() if how == "pull" else dialog.name.text().strip()
        command = AsyncCommand(timeout=7200 if how == "build" else 3600, parent=self)
        self.image_commands = [c for c in getattr(self, "image_commands", []) if c is not command] + [command]

        def done(status, out, err):
            self.image_commands = [c for c in self.image_commands if c is not command]
            if status != 0:
                warn(self, tr("Board"), tr("sandbox-ai did not add the image {name}.", name=name),
                     details=printable_text((err or out).strip()[-3000:]), modal=False)
                return
            self.user_images = None
            self.load_user_images()
            current = self.board.node(node_id)
            if current is not None and host == self.host():
                self.set_prop(node_id, "image", name)
            self.show_notice(tr("{name} is added, pinned. It is UNCHECKED: nobody reviewed it.", name=name))
        command.finished.connect(done)
        command.start(self.sai.host_command(host, *dialog.argv()))
        self.show_notice(tr("Adding the image {name}…", name=name))

    def engine_rows(self, node):
        """Beside the engine's options: the chosen variant's base, when it is one of your images (UNCHECKED)."""
        variant = node.props.get("--image-variant")
        if getattr(self, "image_bases", None) is None:
            self.load_user_images()
        base = (getattr(self, "image_bases", None) or {}).get(variant) if variant else None
        if base:
            self.inspector.addRow(plain_label(tr(
                "The variant {name} is built on your image {base}, UNCHECKED: the sandbox's own supervisor (its "
                "firewall, connection proxy and approvals) runs from that image's programs. The security modes high "
                "and paranoid refuse it.", name=printable(variant), base=printable(base)), role="notice-error",
                selectable=True))

    # -- kits --

    def set_kit_inventory(self, inventory, host=LOCAL):
        """What `sandbox-ai kits list --json` said on HOST (from the Kits page or read here): the kits node offers
        them when HOST is the board's own - the kits of another host are not the ones its start finds."""
        if host != self.host():
            if self.kit_loading == host:  # (the board's own read of a host it left: this host's is read now)
                self.kit_loading = False
                self.load_kit_inventory()
            return
        self.kit_inventory, self.kit_loading = inventory or {}, False
        if self.inspected in self.items and self.board.node(self.inspected).kind == "kits":
            self.inspect_timer.start()

    def load_kit_inventory(self):
        host = self.host()
        if self.kit_loading == host:
            return
        self.kit_loading = host
        if host == LOCAL and not self.sai.has_kits_command():
            self.set_kit_inventory({}, host)
            return
        background(lambda: self.sai.host_kits_inventory(host), timeout=90,
                   done=self.while_alive(lambda result, error: self.set_kit_inventory(
                       result if error is None else {}, host)))

    def kit_rows(self, node):
        """The kits for the board's agent, by name with what they are (sandbox-ai's built-in ones such as egm
        marked); kits named in the project that this agent does not have are listed too, as problems."""
        if self.kit_inventory is None:
            self.load_kit_inventory()
            self.inspector.addRow(plain_label(tr("Reading the kits (sandbox-ai kits list)…"), role="secondary"))
            return
        if not self.kit_inventory:
            self.inspector.addRow(plain_label(tr("This sandbox-ai cannot list its kits (sandbox-ai kits is missing): "
                                                 "type their names below."), role="secondary"))
            return
        agent = B.values(self.board)[0]
        chosen = list(node.props.get("--kit", []))
        holder = QWidget()
        holder.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)  # no gaps between the kits
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        boxes = {}
        offered = [kit for kit in self.kit_inventory.get("kits", []) if isinstance(kit, dict)
                   and kit.get("kind") in ("user", "builtin") and isinstance(kit.get("name"), str)]
        names = set()
        for kit in offered:
            name, agents = kit["name"], kit.get("agents") if isinstance(kit.get("agents"), dict) else {}
            if name in names:
                continue
            names.add(name)
            usable = agent in agents and not (kit.get("kind") == "builtin" and agent in (kit.get("replaced") or []))
            if kit.get("kind") == "builtin" and agent in (kit.get("replaced") or []):
                continue  # your kit of that name is listed instead
            label = name + (" " + tr("(built-in)") if kit.get("kind") == "builtin" else "")
            box = QCheckBox(label)
            box.setChecked(name in chosen)
            tip = printable(kit.get("description") or "")
            if not usable:
                box.setEnabled(name in chosen)
                tip = tr("Not for {agent}: only for {agents}", agent=agent, agents=", ".join(sorted(agents)) or "-")
            box.setToolTip(safe_tooltip(tip))
            column.addWidget(box)
            boxes[name] = box
        for name in chosen:
            if name not in boxes:
                box = QCheckBox(tr("{name} (not found)", name=printable(name)))
                box.setChecked(True)
                box.setToolTip(safe_tooltip(tr("No kit of this name: the launcher refuses to start")))
                column.addWidget(box)
                boxes[name] = box
        if not boxes:
            # (the Kits & plugins page's New kit…, one click - audit r8 A8-25)
            from . import go_to
            column.addWidget(plain_label(tr("No kits yet."), role="secondary"))
            column.addWidget(go_to.button(tr("New kit…"), self, "kits", action="new_button"))
        node_id = node.id

        def toggled(_=False):
            kept = [name for name in chosen if name in boxes and boxes[name].isChecked()]
            kept += [name for name, box in boxes.items() if box.isChecked() and name not in kept]
            self.set_prop(node_id, "--kit", kept)
        for box in boxes.values():
            box.toggled.connect(toggled)
        self.disable_if_forbidden(holder, "--kit")
        self.inspector.addRow(OL.shown(tr("Kits (--kit)")), holder)

    def show_ways(self, ways):
        """The buttons of the launcher refusal's ways out (WAYS: B.refusal_ways), for the board as it was checked."""
        self.ways, self.ways_state = list(ways)[:WAY_BUTTONS], getattr(self, "checking_state", None)
        for index, button in enumerate(self.way_buttons):
            way = self.ways[index] if index < len(self.ways) else None
            if way is not None:
                button.setText(way_label(way))
                button.setToolTip(safe_tooltip(way_tip(way)))
            button.setVisible(way is not None)
        if self.ways:
            applog.log("INFO", "board", "the launcher's refusal names ways out: "
                       + ", ".join(way["id"] for way in self.ways))

    def ways_about(self, ways):
        """"\n\nAbout: the Network part (--allow-domain), the Connection proxy part (--address-by-name)": the parts of
        the board that hold the options the ways WAYS change ("" for none)."""
        parts = B.parts_of_options(self.board, [o for way in ways for o in B.way_options(way)])
        return ("\n\n" + tr("About: {parts}", parts=", ".join(parts))) if parts else ""

    def take_way(self, index):
        """A way out of the launcher's refusal, chosen: the board's options changed as it says (the launcher's own
        fix; asked first when it is security-relevant), or for a way that is yours to take (the hosts one by one) the
        part and field where you do it shown. The board is checked again by the change."""
        if self.ways_state != self.board.state() or index >= len(self.ways):
            return  # (the board changed since that verdict: the next one says anew)
        way = self.ways[index]
        applog.log("INFO", "board", f"a way out of the launcher's refusal: {way['id']}")
        if not way.get("options"):
            self.show_option_field(B.way_options(way)[:1] or ["--allow-host"])
            return
        if way.get("security") and not confirm(self, way_label(way), way_tip(way), tr("Change the board")):
            return
        from .prerequisites import apply_way
        if not apply_way(self, way["options"]):
            warn(self, way_label(way), tr("The board could not be changed so; change it yourself: {how}",
                                         how=printable(way.get("start") or way.get("text") or way["title"])))

    def show_option_field(self, options):
        """The part that holds the first of OPTIONS selected, its properties shown and the keyboard in that option's
        field (a list of several kinds: that kind chosen to be added to)."""
        node = next((n for n in self.board.nodes if n in self.board.included()
                     and any(o in B.KINDS[n.kind].options for o in options)), None)
        if node is None or node.id not in self.items:
            return
        self.scene.clearSelection()
        self.items[node.id].setSelected(True)
        self.view.centerOn(self.items[node.id])
        self.show_inspector()
        widget = self.option_fields.get(options[0])
        if isinstance(widget, LF.ListFields):
            widget.choose_kind(options[0])
        if widget is not None and alive(widget):
            widget.setFocus()

    def allow_past_tor(self):
        """The launcher refused a model server of the local network behind Tor and named the --vpn-bypass-tcp it
        needs: after one question, exactly that address and port go into the VPN part."""
        target = self.bypass_target
        # The board changed since the verdict that offered it (an edit meanwhile): the next verdict says anew.
        if not target or self.bypass_state != self.board.state():
            return
        if not confirm(self, tr("Past Tor"), tr(
                "Reach {target} directly, past Tor? Only this address and port of your network: the rest of your "
                "network stays closed, everything else still goes through Tor, and the connection proxy still checks "
                "and logs it. Whatever listens there (an LLM server, your machine) could reach the internet from your own address.", target=target), tr("Allow")):
            return

        def update():
            vpn = self.board.first("vpn")
            if vpn is None:  # Tor from a preset or the project file: the option still goes with the VPN part
                vpn = self.board.add("vpn")
                vpn.x, vpn.y = B.snap(40.0, self.grid()), B.snap(40.0 + 110.0 * len(self.board.nodes) % 700,
                                                                self.grid())
            values = list(vpn.props.get("--vpn-bypass-tcp") or [])
            if target not in values:
                vpn.props["--vpn-bypass-tcp"] = values + [target]
        self.change(tr("Reach {target} past Tor", target=target), update)

    def keep_secret(self):
        """The launcher refused a start for a secret that is not kept (--api-key host=NAME ...): the value is asked for
        in a password field and kept with the launcher's own `secrets set NAME` (on this board's host; the value goes
        on its standard input, never on a command line), then the board is checked again."""
        # The board changed since the verdict that offered it (an edit meanwhile): the next verdict says anew.
        if not self.offered_keys or self.secret_state != self.board.state():
            return
        name, host = self.offered_keys[0], self.host()
        if not self.sai.valid_secret(name):
            return
        if host == LOCAL:
            self.type_key(name, host)
            return
        # The start runs on another host: this machine may keep the key already (the server was set up here) - then the
        # key can be sent there, after a question, instead of typed again. Nothing is sent without a yes.
        state = self.board.state()
        background(lambda: self.sai.secret_exists(name), owner=self, source=self.secret_button, timeout=60,
                   done=lambda exists, error: alive(self) and self.secret_state == state and
                   self.offer_send(name, host, exists is True and error is None))

    def offer_send(self, name, host, here):
        """HERE: this machine keeps the secret NAME: asked whether to send it to HOST (`sandbox-ai secrets send NAME
        HOST --yes`: its value goes from this machine's store over SSH on standard input, never through the app), else
        - or when not - the value is typed (type_key)."""
        if here and widgets.confirm(self, tr("Keep the key"), tr(
                "The start runs on {host}. This machine keeps the secret {name}, {host} does not.\n\nSend it to "
                "{host}? Its value goes over the SSH connection into that host's secret store and is kept there from "
                "then on: whoever controls {host} can use it. It is never in a command line, a log or a file on the "
                "way.", host=printable(host), name=printable(name)), tr("Send it"), reject=tr("Type it instead")):
            def send():
                self.secret_button.setEnabled(False)
                background(lambda: unlock_offer.send_unlocking(self.sai, name, host), owner=self,
                           work=True, timeout=240, done=sent)

            def sent(result, error):
                if alive(self):
                    self.secret_button.setEnabled(True)
                    status, out, err = result if error is None else (1, "", str(error))
                    applog.log("INFO" if status == 0 else "WARNING", "board",
                               f"send the secret {name} to {host}: " + ("sent" if status == 0 else "not sent"))
                    if status == 0:
                        self.show_notice(tr("Sent the secret {name} to {host}.", name=printable(name),
                                            host=printable(host)))
                        self.check()
                    else:
                        # (a command of this machine: a locked store it names is this machine's or HOST's - never
                        # the board's host by default; Unlock… then sends it again)
                        warn(self, tr("Keep the key"), tr("Not sent: {error}", error=printable_text(
                            (err or out).strip())[-500:] or tr("exit status {status}", status=status)),
                            unlock=lambda: alive(self) and send(), unlock_host=LOCAL)
            send()
            return
        self.type_key(name, host)

    def type_key(self, name, host):
        """The value of the secret NAME asked for in a password field and kept on HOST (`secrets set NAME`, the value on
        its standard input)."""
        import functools
        where = tr("on {host}", host=printable(host)) if host != LOCAL else ""
        value = widgets.ask_secret_value(
            self, tr("Keep the key"), tr("The value of {name}{where}: it is kept as a secret of sandbox-ai "
                                         "(sandbox-ai secrets set {name}) and put into the request by the connection "
                                         "proxy; it is never shown or logged.", name=printable(name),
                                         where=(" " + where) if where else ""), tr("Keep"))
        if not value:
            return
        if not self.sai.valid_secret(name, value):
            warn(self, tr("Keep the key"), tr("That is no usable value: one line of printable characters."))
            return
        # The app's one policy for keeping a secret (widgets.ask_first): the launcher's verdict of this board's state
        # said it is not kept, so nothing is replaced and nothing is asked; were it kept, Replace would be asked.
        if not ask_first(self, "secret-replace", tr("Keep the key"), tr(
                "A secret {name} is kept already: replace its value? Everything that names it gets the new one.",
                name=printable(name)), tr("Replace"), detail={"exists": False}):
            return
        self.secret_button.setEnabled(False)

        def kept(result, error):
            if alive(self):
                self.secret_button.setEnabled(True)
                status, out, err = result if error is None else (1, "", str(error))
                applog.log("INFO" if status == 0 else "WARNING", "board",
                           f"keep the secret {name}: " + ("kept" if status == 0 else "not kept"))
                if status == 0:
                    self.show_notice(tr("Kept the secret {name}.", name=printable(name)))
                    self.check()
                else:
                    warn(self, tr("Keep the key"), tr("Not kept: {error}", error=printable_text(
                        (err or out).strip())[-500:] or tr("exit status {status}", status=status)))
        # (Handed over, not referred to by a closure: nothing else holds the value once it has reported.)
        background(functools.partial(self.sai.set_secret, name, value, host=host), owner=self, work=True,
                   timeout=120, done=kept)
        value = None  # noqa: F841

    def clone_to_project(self, directory=None):
        """The board shown now as the board of another project folder DIRECTORY (asked for): the same parts and
        options, its workspace that folder instead of this one; not applied yet (Apply writes its .sandbox-ai.json
        after showing it). A folder that has a project file already is opened, never overwritten."""
        host = self.host()
        remote = host != LOCAL  # a folder of that host: its path as it is there, never resolved or looked at here
        if directory is None:
            directory = RC.choose_folder(self, host, tr("Folder of the new project"), "project", sai=self.sai)
        if not directory:
            return False
        if remote:
            return self.clone_on_host(host, str(directory).strip())
        directory = os.path.abspath(os.path.expanduser(str(directory)))
        if self.key_of(directory) == self.key_of(self.directory):
            inform(self, tr("Clone"), tr("Choose another folder than this project's."))
            return False
        if os.path.exists(os.path.join(directory, ".sandbox-ai.json")):
            # (opened from here after one question - dead-end round R26: "open it instead (Open project folder…)")
            from .widgets import choose
            if choose(self, tr("Clone"), tr("{path} has a project file already: it is never overwritten.",
                                            path=printable(directory)),
                      [("open", tr("Open that project"))]) == "open":
                (self.project_request or self.open_project)(directory)
            return False
        # That folder's board kept with changes not applied (its tab, another project's board) is replaced: asked.
        if self.dirty_for(directory) and not ask_first(
                self, "board-discard", tr("Changes not applied"),
                tr("The board of {path} has changes that are not applied. Drop them?", path=printable(directory)),
                tr("Drop the changes"), reject=tr("Keep them")):
            return False
        old_directory = self.directory
        board = B.Board.from_state(self.board.state())
        # Apply writes into the first workspace: that one becomes the folder (also when it was not this project's
        # folder, or the board had none - the clone's Apply wrote into the old workspace then), and every workspace
        # that was the same folder with it.
        main = next((n for n in board.included() if n.kind == "workspace" and str(n.props.get("path", "")).strip()),
                    None)
        before = main.props.get("path") if main is not None else old_directory
        for node in board.of_kind("workspace"):
            if node is main or (before and self.key_of(node.props.get("path")) == self.key_of(before)):
                node.props["path"] = directory
        key = self.key_of(directory)
        self.restored.add(key)  # a draft once kept for that folder does not replace the clone
        # A clone of a board from a project file nobody trusted is not trusted either: it carries that file's keys no
        # part of the board shows (its security mode, canaries, ...), and Start ran them unasked. Apply (it shows
        # everything it trusts) lifts it, as for the original.
        # (a board of no folder too - one read from another host's file, this machine chosen since: its mark is
        # kept under the key of no folder)
        untrusted = self.untrusted.get(self.key_of(old_directory))
        self.sources[key] = {"digest": None, "trusted": not untrusted}
        if untrusted:
            self.untrusted[key] = untrusted
        else:
            self.untrusted.pop(key, None)
        self.load(board, directory, positioned=True)
        self.undo.resetClean()  # not applied: Apply writes the project file
        self.show_notice(tr("A clone of {old}: Apply writes .sandbox-ai.json into {new}.", old=printable(old_directory),
                            new=printable(directory)) if old_directory else
                         tr("A clone of this board: Apply writes .sandbox-ai.json into {new}.", new=printable(directory)),
                         "notice-ok")
        return True

    def clone_to_session(self):
        """The next Start starts this setup as a new session: as a session, under a new codename (or the name
        typed)."""
        controls = self.start_controls
        controls.as_session.setChecked(True)
        controls.name.clear()
        controls.new_name()
        controls.name.setFocus()
        self.show_notice(tr("Press Start: this setup starts as the new session {name} (or under the name you type).",
                            name=controls.suggestion or "…"), "notice-ok")
        return True

    def enable_kit(self, directory, name):
        """Use kit NAME in the project DIRECTORY: the board of that project gets it in its kits node, and Apply
        writes .sandbox-ai.json after showing the change and trusts exactly that."""
        self.activate(directory)  # the board shown until now is kept for its project
        node = self.board.first("kits")
        if node is not None and name in (node.props.get("--kit") or []):
            short_notice(self, tr("Board"), tr("{path} uses the kit {name} already.", path=printable(directory),
                                               name=printable(name)))
            return False

        def update():
            target = self.board.first("kits")
            if target is None:
                target = self.board.add("kits")
                target.x, target.y = self.free_place(40.0, skip=target.id)
            target.props["--kit"] = list(target.props.get("--kit") or []) + [name]
        self.change(tr("Use the kit {name}", name=name), update)
        return self.apply()

    def live_rows(self, node):
        """A running sandbox of this project can get the devices and limits now (sandbox-ai devices add /
        limits): clearly marked as live, until that sandbox ends; the project file is not changed by it. Which
        sandbox runs it is read in the background (sandbox-ai's registry may ask Podman); the rows come when it is
        known, if the inspector still shows this node."""
        workspaces = self.board.of_kind("workspace")
        self.live_token = getattr(self, "live_token", 0) + 1
        if not workspaces:
            return
        token = self.live_token
        path, host = workspaces[0].props.get("path"), self.host()
        if host != LOCAL:  # the start of that host whose workspace this is (sandbox-ai list --json there)
            def remote_mode(found, run):  # its list entry: the security mode now, the one of its start
                return next((i.record for i in found or [] if i.name == run and isinstance(i.record, dict)), None)
            background(self.sai.host_instances, host, owner=self, timeout=90, work=False,
                       done=lambda found, error: token == self.live_token and error is None and self.live_rows_found(
                           node, remote_run_for(found, path), host,
                           remote_mode(found, remote_run_for(found, path))))
            return

        def local_run():
            run = self.sai.run_for(path)
            record = None
            if run:
                with contextlib.suppress(Exception):
                    record = backend.mode_entry(self.sai.runs().get(run))
            return run, record
        background(local_run, owner=self, timeout=60, work=False,
                   done=lambda found, error: token == self.live_token and error is None and self.live_rows_found(
                       node, found[0], LOCAL, found[1]))

    def live_rows_found(self, node, run, host=LOCAL, mode=None):
        """RUN runs this project now (on HOST): said, with its security mode as it is now - MODE: its list entry's
        mode fields (backend.mode_of_record), "high (was medium at the start)" once `sandbox-ai mode` changed it."""
        if not run:
            return
        text = tr("Live, until the sandbox ends: {run} runs this project now.", run=printable(run)) \
            if host == LOCAL else tr("Live, until the sandbox ends: {run} runs this project on {host} now.",
                                     run=printable(run), host=printable(host))
        if backend.mode_of_record(mode)[0]:
            from . import security_mode
            text += " " + tr("Security mode: {mode}", mode=security_mode.mode_text(mode, long=True))
        label = plain_label(text, role="notice-warn")
        self.inspector.addRow(label)
        if node.kind == "devices":
            button = QPushButton(tr("Add these devices to {run} now", run=printable(run)))
            button.clicked.connect(lambda: self.live_devices(run, list(node.props.get("--device", [])), button, host))
        elif node.kind == "mcp":
            button = QPushButton(tr("Apply this board's limits to {run} now", run=printable(run)))
            button.setToolTip(safe_tooltip(tr("Only {run}'s instance of the server restarts with them (sandbox-ai mcp "
                                              "change): the agent keeps running, a call it has open ends with an "
                                              "error that says so", run=printable(run))))
            button.clicked.connect(lambda: self.live_mcp(run, node.props, button, host))
        else:
            button = QPushButton(tr("Apply these limits to {run} now", run=printable(run)))
            button.clicked.connect(lambda: self.live_limits(run, node.props, button, host))
        self.inspector.addRow(button)
        if node.kind == "mcp" and node.props.get("name"):  # (its exchange folder in this run: where, how big, empty it)
            self.exchange_part = MF.ExchangeFolder(self.sai, host, run, str(node.props["name"]))
            self.inspector.addRow(tr("Folder /work now"), self.exchange_part)
        if node.kind == "devices":  # (below the part's whole list: what the run has now, one device more or less)
            from .live_devices import LiveDevices
            live = self.live_devices_part = LiveDevices(self.sai, run, host)
            live.added.connect(lambda value, node_id=node.id: self.live_device_added(node_id, value))
            self.inspector.addRow(live)

    def live_device_added(self, node_id, value):
        """VALUE was given to the running sandbox: the board's later starts get it too only when the human says so."""
        node = self.board.node(node_id)
        if node is None or value in (node.props.get("--device") or []):
            return
        if not confirm(self, tr("Board"), tr("Also give {value} to the later starts of this board (its Devices part)?",
                                             value=printable(value)),
                       tr("Also for later starts"), reject=tr("Only this run")):
            return

        def update():
            node.props["--device"] = list(node.props.get("--device") or []) + [value]
        self.change(tr("Change {name}", name="--device"), update)

    def live_devices(self, run, devices, button, host=LOCAL):
        if not devices:
            inform(self, tr("Board"), tr("Add devices to the node first."))
            return
        text = tr("Give {list} to {run} until it ends? Devices weaken the isolation.",
                  list=", ".join(map(printable, devices)), run=printable(run))
        if not ask_first(self, "device-add", tr("Add device") if host == LOCAL else
                         tr("Add device on {host}", host=printable(host)),
                         text if host == LOCAL else on_host(host, text), tr("Add")):
            return
        # (this machine's as before; another host's with host=)
        add = self.sai.add_device if host == LOCAL else functools.partial(self.sai.add_device, host=host)
        background(lambda: [add(run, d) for d in devices], owner=self, source=button,
                   timeout=300, work=True, done=lambda results, error: self.live_done(tr("Add device"), results, error))

    def live_mcp(self, run, props, button, host=LOCAL):
        """The MCP part's limits for the running RUN now (sandbox-ai mcp change), asked first; a refusal that names a
        restart offers it (restart_question)."""
        name = str(props.get("name") or "")
        limits = {key: str(value) for key, value in (props.get("limits") or {}).items() if str(value or "").strip()}
        folder = str(props.get("folder") or "").strip()
        if not limits and not folder:
            inform(self, tr("Board"), tr("Set a limit on the part first."))
            return
        shown = ", ".join([*(f"{key}={printable(value)}" for key, value in limits.items()),
                           *([f"/work={printable(folder)}"] if folder else [])])
        if not confirm(self, tr("MCP server"), tr("Restart {run}'s instance of {name} with {limits} now? The agent "
                                                  "keeps running; a call it has open ends with an error that says so. "
                                                  "Other starts keep theirs.", run=printable(run),
                                                  name=printable(name), limits=shown), tr("Apply now")):
            return
        mounts = [f"/work={folder}"] if folder else []
        background(lambda: self.sai.mcp_change(host, run, name, limits, mounts), owner=self, source=button, timeout=900,
                   work=True, done=lambda result, error: self.live_mcp_done(host, run, result, error))

    def live_mcp_done(self, host, run, result, error):
        if error is None:
            inform(self, tr("MCP server"), printable_text(str((result or {}).get("message") or "")))
            return
        restart = getattr(error, "restart", None)
        if restart:
            from .restart_question import offer_restart
            offer_restart(self, self.sai, host, run, restart, why=printable_text(str(error)), title=tr("MCP server"))
            return
        warn(self, tr("MCP server"), printable_text(str(error)))

    def live_limits(self, run, props, button, host=LOCAL):
        values = [props.get(o) for o in ("--memory", "--cpus", "--pids", "--swap")]
        if not any(values):
            inform(self, tr("Board"), tr("Set a limit on the node first."))
            return
        # More than it has now is asked first (the limits now read in the background; not known: asked too).
        background(self.sai.limits_shown, run, *([] if host == LOCAL else [host]), owner=self, source=button,
                   timeout=90,
                   done=lambda current, error: self.live_limits_known(run, values, button,
                                                                      current if error is None else None, host))

    def live_limits_known(self, run, values, button, current, host=LOCAL):
        memory, cpus, pids, swap = ("" if value in (None, "") else str(value) for value in [*values, ""][:4])
        wanted = {"memory": memory, "cpus": cpus, "pids": pids, **({"swap": swap} if swap else {})}
        labels = {"memory": tr("memory"), "swap": tr("swap"), "cpus": tr("CPUs"), "pids": tr("processes")}
        changes = ", ".join(tr("{limit}: no limit", limit=labels[key]) if wanted[key].lower() == "none" else
                            tr("{limit}: {value}", limit=labels[key], value=printable(wanted[key]))
                            for key in backend.raised_limits(current, wanted))
        text = tr("Let {run} use more of its host until it ends: {changes}?", run=printable(run), changes=changes)
        if current is None:
            text += " " + tr("The limits it has now are not known: this may be more than now.")
        if not ask_first(self, "limits-raise", tr("Limits") if host == LOCAL else
                         tr("Limits of {run} on {host}", run=printable(run), host=printable(host)),
                         text if host == LOCAL else on_host(host, text), tr("Raise"),
                         detail={"current": current, "values": wanted}):
            return
        limit = self.sai.set_limits if host == LOCAL else functools.partial(self.sai.set_limits, host=host)
        # (--swap only when the part has one: a host's sandbox-ai before 0.2.91 takes none - set_limits says so)
        given = (memory, cpus, pids)
        background(lambda: [limit(run, *given, **({"swap": swap} if swap else {}))], owner=self, work=True,
                   source=button, timeout=150, done=lambda results, error: self.live_done(tr("Limits"), results, error))

    def live_done(self, title, results, error):
        if error is not None:
            warn(self, title, printable_text(error))
            return
        failed = [(out + err).strip() for status, out, err in results if status != 0]
        text = "\n".join(printable_text((out + err).strip()) for _, out, err in results)
        (warn if failed else inform)(self, title, text)

    # -- the agent's model server: its own provider or one of yours (sandbox-ai llm) --

    def set_llm_servers(self, servers, host=LOCAL, asking=False):
        """SERVERS of HOST for the Model choice: the list (ASKING: their models are being asked for now) or the list
        with the models they answered."""
        self.llm_loading = bool(asking)
        if host != self.host():  # another host was chosen meanwhile: its servers, never these
            self.llm_loading = False
            self.load_llm_servers()
            return
        self.llm_servers = servers if isinstance(servers, list) else []
        self.llm_asking = bool(asking)
        if self.inspected in self.items and self.board.node(self.inspected).kind in ("agent", "llm"):
            self.inspect_timer.start()  # (the LLM part: its use case's choice among the servers' models)

    def load_llm_servers(self):
        """The model servers of the host it starts on, in the background and in two steps: every one registered there
        (sandbox-ai llm list), shown at once; then each asked for its models (llm models NAME, all at once with a
        short timeout: backend.host_llm_servers), shown when they answered. A server that did not answer stays listed,
        with why."""
        if self.llm_loading:
            return
        host = self.host()
        self.llm_loading = True

        def listed(result, error):
            # Not read (a host that does not answer): said under the choice and asked again after HOST_RETRY seconds
            # when the part is looked at - it read as "no model servers" until another host was chosen.
            if host != self.host():  # (the host chosen now is read: this one's error is not its)
                self.set_llm_servers([], host)
                return
            self.llm_problem = None if error is None else (printable_text(str(error))[-200:] or "?")
            self.llm_failed = time.monotonic()
            if error is not None or not isinstance(result, list) or not result:
                self.set_llm_servers(result if error is None else [], host)
                return
            self.set_llm_servers(result, host, asking=True)
            if host != self.host():
                return
            background(lambda: self.sai.host_llm_servers(host, result), timeout=150,
                       done=self.while_alive(lambda found, failed: self.set_llm_servers(
                           found if failed is None else result, host)))
        background(lambda: self.sai.host_llm_endpoints(host), timeout=90, done=self.while_alive(listed))

    def llm_server_row(self, node):
        """Beside the agent: the model server it works with, its own provider (cloud) or a registered one as NAME or
        NAME:MODEL (wizard_llm). A server puts the LLM server node on the board with --llm and takes the agent's own
        model away (the launcher refuses --model with --llm); "only this server" is --no-provider-defaults."""
        from . import wizard_llm as WL
        from .wizard import fill_model_combo
        problem = getattr(self, "llm_problem", None)
        if self.llm_servers is None or (problem and time.monotonic() - getattr(self, "llm_failed", 0) >= HOST_RETRY):
            self.load_llm_servers()
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        combo = QComboBox()
        combo.setToolTip(tr("The agent's own provider (cloud), or an LLM server of yours (sandbox-ai llm): --llm "
                            "NAME[:MODEL], without --model"))
        only = QCheckBox(tr("only this server"))
        only.setToolTip(tr("--no-provider-defaults: the agent reaches the LLM server and nothing else"))
        current = WL.from_board(self.board)
        llm = self.board.first("llm")
        value = WL.llm_value(current["name"], current["model"]) if current else \
            str(llm.props.get("--llm") or "") if llm is not None and self.board.connected(llm) else ""
        network = self.board.first("network")
        fill_model_combo(combo, only, self.llm_servers or [], node.props.get("agent", "claude"), self.sai, value,
                         bool(network and network.props.get("--no-provider-defaults")))

        def chosen():
            self.choose_llm_server(WL.choice_of(combo.currentData() or "", only.isChecked()))
        combo.activated.connect(lambda _index: chosen())
        only.toggled.connect(lambda _on: chosen())
        # The picker: every model with search, sorts by name, parameters and size, and its tags (model_picker.py)
        from .model_picker import picker_button
        picker = picker_button(combo, lambda: WL.picker_rows(self.llm_servers or [], node.props.get("agent", "claude"),
                                                             self.sai), lambda _value: chosen())
        row.addWidget(combo, 1)
        row.addWidget(picker)
        row.addWidget(only)
        self.llm_picker = picker
        self.inspector.addRow(tr("LLM server"), holder)
        if self.llm_servers is None:
            self.inspector.addRow(plain_label(tr("Reading the LLM servers (sandbox-ai llm list)…"), role="secondary"))
        elif problem:
            self.inspector.addRow(plain_label(tr(
                "The LLM servers of this computer could not be read: {error}", error=problem) if self.host() == LOCAL
                else tr("The LLM servers of {host} could not be read: {error}", host=printable(self.host()),
                        error=problem), role="notice-warn", selectable=True))
        elif getattr(self, "llm_asking", False):
            self.inspector.addRow(plain_label(tr("Asking the LLM servers for their models (sandbox-ai llm models)…"),
                                              role="secondary"))
        self.llm_combo = combo
        return combo

    def choose_llm_server(self, choice):
        """CHOICE ({name, model, only}, or None: the agent's own provider) on the board, as one undo step; a node
        it adds goes into its column."""
        from . import wizard_llm as WL

        def update():
            before = {n.id for n in self.board.nodes}
            if choice:
                WL.apply(self.board, choice)
            else:
                WL.clear(self.board)
            for node in self.board.nodes:
                if node.id not in before:
                    node.x, node.y = self.free_place(40.0 + B.KINDS[node.kind].column * 260.0, skip=node.id)
        self.change(tr("LLM server"), update)

    def model_row(self, node):
        """The agent's model: its models with their versions to choose from, grouped by provider, typing filters them
        (models.py: sandbox-ai's table of cloud models), any other typed (the checks say it is not in the known
        list)."""
        from . import models
        combo = QComboBox()
        combo.setEditable(True)
        combo.setAccessibleName(tr("Model"))
        combo.setToolTip(tr("passed as --model to the agent"))
        models.fill_combo(combo, node.props.get("agent", "claude"), str(node.props.get("model", "") or ""), self.sai)
        combo.activated.connect(lambda _i: self.set_model(node.id, models.combo_value(combo)))
        combo.lineEdit().editingFinished.connect(lambda: self.set_model(node.id, models.combo_value(combo)))
        from . import wizard_llm as WL
        used = WL.used_model(self.board, self.llm_servers)
        if used is not None:  # the launcher refuses --model with --llm: the model is the server's, shown as such
            model, source = used
            name, _ = WL.parse_value(self.board.first("llm").props.get("--llm"))
            shown = {"named": tr("{model} (named with the server)", model=model),
                     "default": tr("{model} (the default model of {name})", model=model, name=name),
                     "only": tr("{model} (the only model of {name})", model=model, name=name)}.get(
                source, tr("the default model of {name} (the server decides; choose NAME:MODEL to name one)", name=name))
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(printable(shown), "")
            combo.blockSignals(False)
            combo.setEnabled(False)
            combo.setToolTip(tr("With an LLM server the model is the server's: choose NAME:MODEL as the LLM server"))
        self.inspector.addRow(tr("Model"), combo)
        self.model_combo = combo
        return combo

    def set_model(self, node_id, model):
        """The agent part's model is MODEL: one step of Undo, which also takes an effort the new model does not take
        (said below the Effort choice and in the log; Undo brings both back)."""
        node = self.board.node(node_id)
        model = str(model or "").strip()
        if node is None or str(node.props.get("model") or "") == model:
            return
        dropped = []
        self.change(tr("Change {name}", name=tr("Model")),
                    lambda: dropped.append(B.set_model(node.props, model, self.sai)))
        if dropped and dropped[0]:
            self.dropped_effort = (node_id, model, dropped[0])
            self.show_notice(self.dropped_effort_text(), "notice-warn")
        else:
            self.dropped_effort = None

    def dropped_effort_text(self):
        _, model, level = self.dropped_effort
        return tr("The effort {level} was reset: {model} does not take it (Undo brings it back).", level=level,
                  model=model or tr("the agent's default model"))

    def effort_row(self, node):
        """How hard the agent thinks (--effort): the levels the chosen model takes (models.efforts: the table of cloud
        models; a model it does not list: the agent's levels), the agent's default first. Greyed out, with where it is
        set instead, for an agent without --effort."""
        from . import guide, models
        agent = node.props.get("agent", "claude")
        model = str(node.props.get("model") or "").strip()
        current = str(node.props.get("effort") or "")
        combo = QComboBox()
        combo.setAccessibleName(tr("Effort"))
        default = models.default_effort(agent, model, self.sai)
        combo.addItem(tr("the agent's default ({level} for this model)", level=default) if default
                      else tr("the agent's default"), "")
        levels = models.efforts(agent, model, self.sai)
        for level in levels:
            combo.addItem(level, level)
        if current and current not in levels:  # (a command line or project file set it: kept, the checks say why)
            combo.addItem(tr("{level} (not taken by this model)", level=current), current)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        if guide.AGENT_EFFORTS.get(agent):
            combo.setToolTip(safe_tooltip(tr("passed as --effort; the levels {model} takes", model=model) if model and
                             models.entry(agent, model, self.sai) else tr("passed as --effort; the agent's levels")))
        else:
            note = models.effort_note(agent, self.sai)
            combo.setToolTip(safe_tooltip(tr("{agent} sets its effort per model in its own configuration",
                                             agent=agent) + (f": {note}" if note else "")))
        combo.setEnabled(bool(guide.AGENT_EFFORTS.get(agent)) or bool(current))
        combo.currentIndexChanged.connect(
            lambda _i, node_id=node.id: self.set_prop(node_id, "effort", combo.currentData() or ""))
        self.inspector.addRow(tr("Effort"), combo)
        dropped = getattr(self, "dropped_effort", None)
        if dropped and dropped[0] == node.id and dropped[1] == model and not current:
            self.inspector.addRow("", plain_label(self.dropped_effort_text(), role="secondary"))
        self.effort_combo = combo
        return combo

    def thinking_row(self, node):
        """Whether the agent shows its model's thinking in its terminal (--show-thinking on|off, the agent's own
        switch; empty: the agent's default, said with it); greyed out with the reason for an agent without a switch
        (Qwen Code) or a launcher without the option."""
        from . import thinking
        agent = node.props.get("agent", "claude")
        combo = QComboBox()
        combo.setAccessibleName(tr("Show thinking"))
        for value, label in thinking.choices(agent):
            combo.addItem(label, value)
        combo.setCurrentIndex(max(0, combo.findData(str(node.props.get("thinking") or ""))))
        why = thinking.reason(agent)
        if why is None and not B.launcher_knows(self.sai, thinking.OPTION):
            why = tr("This sandbox-ai has no --show-thinking yet: update it")
        combo.setToolTip(safe_tooltip(why or thinking.tooltip(agent)))
        # (a value a command line or project file set for an agent without the switch stays choosable: to remove it)
        combo.setEnabled(why is None or (not thinking.available(agent) and bool(node.props.get("thinking"))))
        combo.currentIndexChanged.connect(
            lambda _i, node_id=node.id: self.set_prop(node_id, "thinking", combo.currentData() or ""))
        self.inspector.addRow(tr("Show thinking"), combo)
        if why is not None:
            self.inspector.addRow("", plain_label(why, role="secondary"))
        self.thinking_combo = combo
        return combo

    def llm_kind(self, llm):
        """The kind (ollama, lmstudio ...) of the server the LLM part LLM names, as the model servers list says (None:
        not read yet, or not registered here)."""
        from . import wizard_llm as WL
        name, _ = WL.parse_value(llm.props.get("--llm")) if llm is not None else ("", "")
        for endpoint in self.llm_servers or []:
            if isinstance(endpoint, dict) and endpoint.get("name") == name and isinstance(endpoint.get("kind"), str):
                return endpoint["kind"]
        return None

    def agent_llm_rows(self):
        """Beside the agent, with a model server of yours: the model's advanced settings for this board's start (the
        LLM part's --llm-param values: sampling, context, keeping it loaded, LM Studio's load settings ... - what the
        server's kind takes), folded under a button; what only the server's own start sets, shown."""
        llm = self.board.first("llm")
        if llm is None or not self.board.connected(llm) or not str(llm.props.get("--llm") or "").strip():
            return
        holder = QWidget()
        form = QFormLayout(holder)
        form.setContentsMargins(0, 0, 0, 0)
        self.llm_profile_rows(llm)  # the model profile of the model in this agent, its switch and values
        button = QPushButton(tr("Advanced settings of the model…"))
        button.setCheckable(True)
        button.setAccessibleName(tr("Advanced settings of the model"))
        button.setToolTip(tr("This board's model settings (temperature, context length, output tokens, keeping the "
                             "model loaded ...) overriding the server's defaults (Advanced settings… on the LLM "
                             "servers page); only what this server takes is offered"))
        opened = bool(getattr(self, "agent_llm_open", False) or (llm.props.get("params") or {}))
        button.setChecked(opened)

        def toggled(on):
            self.agent_llm_open = on
            holder.setVisible(on)
        button.toggled.connect(toggled)
        self.inspector.addRow("", button)
        self.llm_param_rows(llm, form=form)
        self.inspector.addRow(holder)
        holder.setVisible(opened)  # only once in its place (tests/test_no_flash.py)
        self.agent_llm_button, self.agent_llm_box = button, holder

    def use_case_row(self, form=None):
        """The use case of the board's start (--use-case on the LLM part): the use cases of sandbox-ai's local-model
        research, each with its status (measured, from other tasks, not tested yet); choosing one puts its best tested
        pair (model x harness) among the board's server's models on the board - the server and model, the agent - as
        one undo step, and shows the choice with why, its evidence and the "What we know" box of the use case. Below
        it every model of that server as a pair, ranked by the use case's table (use_case_view.PairList; not measured
        and unsafe ones too, with why): Use this pair sets the agent and the model. Overridable: another model or
        agent chosen afterwards stays. Greyed out with why for a sandbox-ai without use cases."""
        from . import use_case as UC
        from . import use_case_view as UCV
        from . import wizard_llm as WL
        from .model_profile_view import KnowledgeBox
        form = form if form is not None else self.inspector
        if self.llm_servers is None:
            self.load_llm_servers()  # (shown again when they answered: set_llm_servers)
        llm = self.board.first("llm")
        current = str((llm.props.get(UC.OPTION) if llm is not None else "") or "")
        agent = self.board.first("agent")
        agent_name = agent.props.get("agent", "claude") if agent is not None else None
        # The board's server (its LLM part's --llm SERVER[:MODEL]): the pairs of its models; none yet: every server's.
        server, model = WL.parse_value(str((llm.props.get("--llm") if llm is not None else "") or ""))
        endpoints = self.llm_servers or []
        own = [e for e in endpoints if isinstance(e, dict) and e.get("name") == server]
        found = UC.recommendations(self.sai, own or endpoints, self.host() == LOCAL, note_agent=agent_name)
        combo = UCV.fill_use_cases(QComboBox(), found, current)
        combo.setAccessibleName(tr("Use case"))
        knows = found is not None and B.launcher_knows(self.sai, UC.OPTION)
        # (too old for it: greyed, and a click on the field offers the update - widgets.set_enabled, DisabledFix)
        old = not B.launcher_knows(self.sai, UC.OPTION)
        from . import go_to  # (no server read yet: a click opens the LLM servers page of the board's host)
        host = self.host()
        set_enabled(combo, knows, tr("This sandbox-ai has no use cases yet (sandbox-ai llm recommend): update it")
                    if old else
                    tr("No LLM server of yours read yet (LLM servers page), or this sandbox-ai has no use cases "
                       "(sandbox-ai llm recommend)"), fix=None if old else (lambda: go_to.open(combo, "llm",
                                                                                               host=host)),
                    tooltip=safe_tooltip(
            tr("Picks the model and agent sandbox-ai's local-model research found best for this kind of work among "
               "this host's servers (what is loaded, what fits), and its settings for them: --use-case")))
        chosen = next((entry for entry in found or [] if entry["use_case"] == current), None)
        holder = QWidget()
        rows = QVBoxLayout(holder)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.addWidget(combo)
        text = plain_label(UC.choice_text(chosen) if chosen else "", role="secondary", selectable=True)
        rows.addWidget(text)
        text.setVisible(bool(chosen))  # (in its place first: never a window of its own)
        pairs = UCV.PairList(holder)
        rows.addWidget(pairs)
        pairs.set(chosen, server=server if own else None, current=(server, model) if model else None)
        pairs.picked.connect(lambda pair: self.choose_pair(current, pair))
        box = KnowledgeBox(holder)
        rows.addWidget(box)
        box.set(UC.knowledge(chosen))
        combo.activated.connect(lambda _index: self.choose_use_case(combo.currentData() or "", found or []))
        form.addRow(tr("Use case"), holder)
        self.use_case_combo, self.use_case_text, self.use_case_box, self.use_case_pairs = combo, text, box, pairs
        choice = (chosen or {}).get("choice")
        if agent is not None and choice and choice["harness"] != agent_name:
            # Said as the pairs say it: where it was measured best, and what is known of the model in this agent.
            pair = next((p for p in UC.pairs_of(chosen) if (p["server"], p["model"]) ==
                         (choice["server"], choice["model"])), None)
            note = UC.agent_note(pair) if pair else ""
            text.setText(text.text() + "\n" + (note or tr(
                "The agent chosen is not the one measured: the use case's settings apply where its table has this "
                "model in this agent.")))
        return combo

    def put_pair(self, name, server, model, harness):
        """The pair SERVER:MODEL in HARNESS (None: the board's agent stays) for the use case NAME on the board: the
        LLM part's --llm SERVER:MODEL ("only this server" as it was, else on), the agent, --use-case NAME. Part of
        the caller's undo step."""
        from . import wizard_llm as WL
        from . import use_case as UC
        before = {n.id for n in self.board.nodes}
        current = WL.from_board(self.board)
        WL.apply(self.board, {"name": server, "model": model, "only": current["only"] if current else True})
        agent = self.board.first("agent")
        if agent is not None and harness and agent.props.get("agent", "claude") != harness:
            if harness not in getattr(self.sai, "agents", (harness,)):
                raise ValueError(tr("{agent} is not an agent of this sandbox-ai: choose the agent yourself.",
                                    agent=printable(str(harness))))
            B.switch_agent(agent.props, harness)
        llm = self.board.first("llm")
        llm.props[UC.OPTION] = name
        for node in self.board.nodes:
            if node.id not in before:
                node.x, node.y = B.snap(40.0 + B.KINDS[node.kind].column * 260.0, self.grid()), \
                    B.snap(40.0 + 110.0 * len(self.board.nodes) % 700, self.grid())

    def choose_pair(self, name, pair):
        """The pair PAIR (use_case_view.PairList: a model of the server with its best harness) on the board for the
        use case NAME, as one undo step: the agent and the model (put_pair); the profile follows."""
        if not name or not isinstance(pair, dict):
            return
        self.change(tr("Use this pair"), lambda: self.put_pair(name, pair["server"], pair["model"],
                                                               pair.get("harness")))

    def choose_use_case(self, name, found):
        """The use case NAME (its id; "" none) on the board as one undo step: --use-case on the LLM part and, when the
        use case has a choice (FOUND: use_case.recommendations), its pair: server and model (--llm SERVER:MODEL,
        "only this server" as it was, else on) and its agent. A use case without a choice keeps the server the board
        has (none: refused, said)."""
        from . import use_case as UC

        def update():
            llm = self.board.first("llm")
            if not name:
                if llm is not None:
                    llm.props.pop(UC.OPTION, None)
                return
            entry = next((e for e in found if e["use_case"] == name), None)
            choice = (entry or {}).get("choice")
            if choice:
                self.put_pair(name, choice["server"], choice["model"], choice["harness"])
                return
            llm = self.board.first("llm")
            if llm is None or not str(llm.props.get("--llm") or "").strip():
                raise ValueError(tr("A use case chooses among the models of a server of yours: choose an LLM "
                                    "server first."))
            llm.props[UC.OPTION] = name
        entry = next((e for e in found if e["use_case"] == name), None) if name else None
        llm = self.board.first("llm")
        if name and not (entry or {}).get("choice") and (llm is None or not str(llm.props.get("--llm") or "").strip()):
            # (no server to choose among: the LLM servers page's Add…, one click - audit r8 A8-25)
            from . import go_to
            go_to.said(self, tr("Use case"), tr("A use case chooses among the models of a server of yours: choose an "
                                                "LLM server first, or add one."), tr("Add an LLM server…"), "llm",
                       action="add_button")
            return
        self.change(tr("Use case"), update)

    def remote_note_row(self, value, read_only):
        """Under a workspace's or mount's field holding a folder of another machine (sshfs://...): what it means (its
        host mounts it with sshfs; writable, the agent changes files on that machine), or why sandbox-ai refuses it."""
        from . import remote_source
        if not remote_source.is_remote(value):
            return None
        try:
            remote_source.parse(value)
            text, role = remote_source.warning(value, read_only), "notice-warn" if not read_only else "secondary"
        except ValueError as exc:
            text, role = str(exc), "notice-warn"
        note = plain_label(text, role=role, selectable=True)
        self.inspector.addRow("", note)
        return note

    def other_rows(self, node):
        """The part Other options: its options in one field, as a shell reads them (quotes around a value with
        spaces). Taken when the field is left or Enter is pressed - whole, or not at all with the reason below it; an
        option another part owns moves to that part (the board's start is put together again from its command line)."""
        import shlex
        edit = QLineEdit(shlex.join(str(token) for token in node.props.get("tokens") or []))
        edit.setFont(MONO)
        edit.setAccessibleName(tr("Other options"))
        edit.setPlaceholderText(tr("e.g. --mode high --name night"))
        edit.setToolTip(safe_tooltip(tr("Options of the start that no other part shows, as on the command line. An "
                                        "option another part owns moves to that part.")))
        said = plain_label(role="notice-error", selectable=True)
        said.setAccessibleName(tr("Why the options are not taken"))
        said.hide()
        self.other_edit, self.other_said = edit, said
        self.inspector.addRow(tr("Options"), edit)
        self.inspector.addRow("", said)

        def take():
            problem = self.set_other(edit.text())
            said.setText(problem or "")
            said.setVisible(bool(problem))
        edit.editingFinished.connect(take)
        self.inspector.addRow("", explanation(tr(
            "The Expert view of this page has a field for every option, and the whole command line.")))

    def set_other(self, text):
        """The options TEXT (one line, as a shell reads it) as the board's other options: the whole start is read
        again with them, so each lands where it belongs. None when taken (or nothing changed), else why not - nothing
        is taken then."""
        import shlex
        try:
            tokens = shlex.split(text)
        except ValueError:
            return tr("The options cannot be read: a quotation mark is not closed")
        if tokens == [str(token) for token in self.board.extra]:
            return None
        if "--" in tokens:
            return tr("-- ends the options: the agent's own arguments belong to the part Agent")
        agent, argv, agent_args = B.start_argv(self.sai, self.board)
        kept = argv[:len(argv) - len(backend.without_retired(self.board.extra))] if self.board.extra else argv
        try:
            B.parse_command(self.sai, shlex.join([agent, *kept, *tokens]), known=self.board.extra)
        except ValueError as exc:
            return printable_text(exc)
        self.take_start(agent, kept + tokens, agent_args)
        return None
