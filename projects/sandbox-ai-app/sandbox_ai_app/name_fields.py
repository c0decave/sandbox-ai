"""Fields that take the NAME of something the chosen host has - a stored secret (sandbox-ai secrets), a VPN profile
(sandbox-ai vpn), one of your images (sandbox-ai images list: a service's image), an image variant (--image-variant),
an agent's image (--image) or a model server (sandbox-ai llm): an editable combo box that offers the names the chosen
host has, a name typed that it lacks still taken (the human decides; a secret named before it is kept can be added
afterwards). Opened, the list is read again (unless read a moment ago); with none there, its one greyed entry says
where to add one.

The names are read in the background, never on the GUI thread: a host's secrets with `sandbox-ai secrets list` there
(its table: names and where each is kept - a value is never read, asked for or shown), its VPN profiles with `vpn list
--json` (an older host without it: the field stays typed in, with why in its tooltip). One read per kind and host is
shared by every field that waits for it and kept for a short while; a page that listed them anyway (the Credentials
page's secrets, the VPN box) hands its list on (publish), and every field of that kind and host takes it at once. An
answer for a host a field no longer shows is dropped."""
from __future__ import annotations

import re
import time
import weakref

from PySide6.QtCore import QObject, QStringListModel, Qt, Signal
from PySide6.QtWidgets import QComboBox, QCompleter, QMenu, QToolButton

from .files import printable, printable_text
from .i18n import tr
from .widgets import background, row_enabled, safe_tooltip, set_row_enabled

LOCAL = "local"
KINDS = ("secret", "vpn", "image", "variant", "agent_image", "llm")
KEEP_SECONDS = 30.0  # a list read this recently is offered again without asking the host again
OPEN_SECONDS = 3.0  # a list opened: read again when it is older than this
# A read that failed (no Podman here, a host that does not answer) is not tried again for this long by a field that
# is merely made: the Board's inspector makes its fields anew at every change, and each new one asked at once - a
# process (or a connection to a host that does not answer) per change of a property.
FAILED_SECONDS = 20.0
READ_SECONDS = 120  # a host that does not answer within this: the field stays typed in


# What a name can be (secret_store.NAME; vpn.py's profile names, which llm and mcp take too): nothing else is offered.
# Your images and the variants: images.NAME / services.NAME (one list of names for both); an agent's image: a Podman
# image name (localhost/claude-sandbox:latest); a model server: llm.py's names (--llm NAME[:MODEL]).
NAMES = {"secret": re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}"), "vpn": re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}"),
         "image": re.compile(r"[a-z0-9][a-z0-9_.-]{0,29}"), "variant": re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"),
         "agent_image": re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:@-]{0,254}"),
         "llm": re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")}
# What a field takes at most (a model server's NAME:MODEL is longer than its name).
LENGTHS = {"secret": 64, "vpn": 64, "image": 30, "variant": 64, "agent_image": 255, "llm": 300}


# Where one of a KIND is added: (page, action, tab) for go_to.open - the entry "None yet: add one…" of an empty list
# opens it (audit r8 A8-25: the page in words, never a way there).
ADD_PLACES = {"image": ("images", None, None), "variant": ("images", None, None), "agent_image": ("images", None, None),
              "llm": ("llm", "add_button", None), "secret": ("credentials", None, "secrets"),
              "vpn": ("credentials", None, "vpn"), "mcp": ("mcp", None, None), "kit": ("kits", "new_button", None),
              "identity": ("credentials", None, "identities")}
ADD_ROLE = Qt.ItemDataRole.UserRole + 41  # (the entry that opens where one is added)


def none_yet(kind):
    """The entry of a list of KIND that has none yet: chosen, it opens where one is added (go_add)."""
    return tr("None yet: add one…") if kind in ADD_PLACES else tr("None yet")


def go_add(widget, kind, host=None):
    """The place where one of KIND is added, opened from WIDGET's window (HOST: the host its list is of)."""
    from . import go_to
    page, action, tab = ADD_PLACES[kind]
    return go_to.open(widget, page, action, host=host, tab=tab)


def valid(kind, names):
    return sorted({name for name in names if isinstance(name, str) and NAMES[kind].fullmatch(name)})


def read_names(sai, kind, host):
    """[name] of HOST's secrets (their names only: `secrets list` there) or VPN profiles (`vpn list --json`), sorted.
    ValueError (or another error): not answered."""
    if kind == "secret":
        return valid(kind, [name for name, _ in sai.host_secrets(host)[1]])
    if kind == "vpn":
        return valid(kind, [entry.get("profile") for entry in sai.host_vpn_profiles(host) if isinstance(entry, dict)])
    if kind == "image":  # your images (sandbox-ai images list; this machine: their record, no Podman call)
        return valid(kind, [row.get("name") for row in sai.user_images(host) if isinstance(row, dict)])
    if kind == "variant":
        return valid(kind, sai.host_image_variants(host))
    if kind == "agent_image":
        return valid(kind, sai.host_agent_images(host))
    if kind == "llm":
        return valid(kind, [entry.get("name") for entry in sai.host_llm_endpoints(host) if isinstance(entry, dict)])
    raise ValueError(f"unknown kind {kind}")


class Hub(QObject):
    """changed(kind, host): the names of that kind on that host changed (or were read again): the fields read them."""
    changed = Signal(str, str)


_hub = []
_kept = {}  # (id(sai), kind, host) -> (weak reference to sai, generation, time read, names or None, problem or None)
# (id(sai), kind, host, generation) -> [weak reference to sai, [done(names, problem)], its ThreadCall]: the read in
# flight. A read given up (ThreadCall.abandon_all: the window's end) never reports: its entry is dropped by the next
# names_of (with the callbacks it holds: a field's holds the field weakly, _Source.reload), and a new backend at the
# address of the one that went never joins it.
_waiting = {}
_generation = {}  # (kind, host) -> a number that grows with each change: a read begun before it is not kept


def hub():
    if not _hub:
        _hub.append(Hub())
    return _hub[0]


def forget(kind, host=LOCAL):
    """A secret or VPN profile was added or removed on HOST (and nobody listed them since): every field of KIND there
    reads them again."""
    _generation[(kind, host)] = _generation.get((kind, host), 0) + 1
    for key in [key for key in _kept if key[1:] == (kind, host)]:
        del _kept[key]
    hub().changed.emit(kind, host)


def publish(sai, kind, host, names):
    """NAMES are what HOST has of KIND now (a page listed them): every field of that kind there offers them."""
    _generation[(kind, host)] = _generation.get((kind, host), 0) + 1
    _kept[(id(sai), kind, host)] = (_weak(sai), _generation[(kind, host)], time.monotonic(),
                                    valid(kind, names), None)
    hub().changed.emit(kind, host)


def names_of(sai, kind, host, done, keep=KEEP_SECONDS):
    """DONE(names, problem) on the GUI thread: HOST's names of KIND (kept ones if read less than KEEP seconds ago), or
    None and why not (a failure is kept too, for at most FAILED_SECONDS)."""
    key = (id(sai), kind, host)
    generation = _generation.get((kind, host), 0)
    kept = _kept.get(key)
    if kept is not None and kept[0]() is sai and kept[1] == generation and \
            time.monotonic() - kept[2] < (keep if kept[4] is None else min(keep, FAILED_SECONDS)):
        done(kept[3], kept[4])
        return
    waiting = key + (generation,)
    for stale in [k for k, e in _waiting.items() if e[0]() is None or getattr(e[2], "abandoned", False)]:
        del _waiting[stale]  # (given up, or its backend went: it never reports)
    entry = _waiting.get(waiting)
    if entry is not None and entry[0]() is sai:  # read already: this one waits for the same answer
        entry[1].append(done)
        return
    entry = _waiting[waiting] = [_weak(sai), [done], None]

    def finished(result, error):
        names, problem = (result, None) if error is None else (None, printable_text(str(error))[-200:] or "?")
        if _generation.get((kind, host), 0) == generation:  # (a failure too, for a moment: FAILED_SECONDS)
            _kept[key] = (_weak(sai), generation, time.monotonic(), names, problem)
        if _waiting.get(waiting) is entry:  # (not a newer read's entry)
            del _waiting[waiting]
        for callback in entry[1]:
            callback(names, problem)
    entry[2] = background(read_names, sai, kind, host, timeout=READ_SECONDS, done=finished)


def _weak(sai):
    """A weak reference to SAI (the backend that went must not be kept alive by what it read; a stand-in of the tests
    that takes none: itself, as a callable that returns it)."""
    try:
        return weakref.ref(sai)
    except TypeError:
        return lambda: sai


def where(host):
    return printable(host)


def reading_text(host):
    return tr("Reading what this computer has…") if host == LOCAL else tr("Reading what {host} has…", host=where(host))


def count_text(host, count):
    return tr("{count} on this computer", count=count) if host == LOCAL else \
        tr("{count} on {host}", count=count, host=where(host))


def none_text(host):
    return tr("None on this computer") if host == LOCAL else tr("None on {host}", host=where(host))


def add_text(host):
    return tr("Add one that this computer has") if host == LOCAL else tr("Add one that {host} has", host=where(host))


def alive(widget):
    try:
        from shiboken6 import isValid
        return isValid(widget)
    except ImportError:  # pragma: no cover
        return True


class _Source:
    """What a field or button needs to follow HOST's names of KIND: set_source(sai, host) reads them (a token per
    read: a late answer for another host is dropped), and the hub's changed reads them again."""

    def init_source(self, kind):
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind}")
        self.kind, self.sai, self.host, self.token = kind, None, LOCAL, 0
        self.names, self.problem, self.reading, self.names_host = None, None, False, None
        hub().changed.connect(self._hub_changed)

    def set_source(self, sai, host=LOCAL, read=True):
        """Offer HOST's names (read in the background through SAI, the app's backend; READ False: the names given
        are that host's, read just now - read again only when they change)."""
        self.sai, self.host = sai, host or LOCAL
        if read or self.names_host != self.host:
            self.reload()

    def set_host(self, host):
        if self.sai is not None and (host or LOCAL) != self.host:
            self.set_source(self.sai, host)

    def reload(self, keep=KEEP_SECONDS):
        if self.sai is None:
            return
        self.token += 1
        token, host = self.token, self.host
        if self.names_host != host:  # another host's names are not offered for this one, not even meanwhile
            self.names_host = host
            self.show_names([], None)
            self.names = None
        self.reading = True
        self.show_names(None, None)
        me = weakref.ref(self)  # (held weakly: a read given up never answers, and its callback is kept - _waiting)

        def read(names, problem):
            field = me()
            if field is not None and alive(field):
                field._read(token, host, names, problem)
        names_of(self.sai, self.kind, host, read, keep)

    def _read(self, token, host, names, problem):
        if token != self.token or host != self.host:
            return  # an answer for another host, or one overtaken by a newer read
        self.reading = False
        self.show_names(names, problem)

    def _hub_changed(self, kind, host):
        if alive(self) and kind == self.kind and host == self.host and self.sai is not None:
            self.reload()

    def note(self):
        """What the tooltip says about the names offered."""
        if self.reading:
            return reading_text(self.host)
        if self.problem:
            return tr("Could not be read: {error}", error=self.problem)
        if self.names is None:
            return ""
        return count_text(self.host, len(self.names))


class NameField(_Source, QComboBox):
    """An editable combo box for the name of a secret (KIND "secret"), a VPN profile ("vpn"), one of your images
    ("image"), an image variant ("variant"), an agent's image ("agent_image") or a model server ("llm"): the chosen
    host's names in its list and as you type (a completer that finds a part anywhere in a name), any other name typed
    is kept; opened, the list is read again; none there: a greyed entry says where one is added. It reads like a
    QLineEdit (text, setText, textChanged, editingFinished, setPlaceholderText), so a form that had one keeps working.
    NAMES: a list known already (offered until set_source reads the host's)."""
    textChanged = Signal(str)
    editingFinished = Signal()

    def __init__(self, kind, sai=None, host=LOCAL, names=None, placeholder="", parent=None):
        super().__init__(parent)
        self.init_source(kind)
        self.tip = ""
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)  # a name typed is not added to the list
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(16)
        self.lineEdit().setMaxLength(LENGTHS.get(kind, 64))  # a secret's name: up to 64 characters; a profile's: 32
        # (the completer's own list: the names alone, never the greyed "None yet" entry)
        self.completions = QStringListModel(self)
        found = QCompleter(self.completions, self)
        found.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        found.setFilterMode(Qt.MatchFlag.MatchContains)
        found.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.setCompleter(found)
        self.addItem("")
        self.currentTextChanged.connect(self.textChanged)
        self.activated.connect(self.entry_activated)
        self.lineEdit().editingFinished.connect(self.editingFinished)
        if placeholder:
            self.setPlaceholderText(placeholder)
        if names is not None:  # HOST's, known already: offered at once, and again when read
            self.names_host = host or LOCAL
            self.show_names(list(names), None)
        if sai is not None:
            self.set_source(sai, host)

    def entry_activated(self, index):
        """"None yet: add one…" chosen: the text as it was, and the place where one is added opened."""
        kind = self.itemData(index, ADD_ROLE)
        if kind:
            self.blockSignals(True)
            try:
                self.setCurrentIndex(0)
                self.setEditText("")
            finally:
                self.blockSignals(False)
            go_add(self, kind, getattr(self, "host", None))

    # -- what a QLineEdit has --

    def text(self):
        return self.currentText()

    def setText(self, text):  # noqa: N802
        self.setEditText(str(text or ""))

    def setPlaceholderText(self, text):  # noqa: N802
        self.lineEdit().setPlaceholderText(text)

    def placeholderText(self):  # noqa: N802
        return self.lineEdit().placeholderText()

    def setReadOnly(self, on):  # noqa: N802
        self.lineEdit().setReadOnly(on)
        self.setEnabled(not on)

    def setMaxLength(self, length):  # noqa: N802
        self.lineEdit().setMaxLength(length)

    def setToolTip(self, text):  # noqa: N802
        self.tip = text or ""
        self.show_tip()

    def setAccessibleName(self, name):  # noqa: N802
        super().setAccessibleName(name)
        self.lineEdit().setAccessibleName(name)

    def showPopup(self):  # noqa: N802
        """Opened: what the host has now (read again unless read a moment ago; the list follows once read)."""
        self.reload(OPEN_SECONDS)
        super().showPopup()

    # -- the names --

    def show_names(self, names, problem):
        """Offer NAMES (None: being read, or PROBLEM: not read); what is typed or chosen stays, a name the host lacks
        too."""
        if names is not None or problem is not None:
            self.names, self.problem = names, problem
        current = self.currentText()
        if names is not None:
            self.blockSignals(True)
            try:
                self.clear()
                self.addItem("")
                for name in names:
                    self.addItem(name)
                    self.setItemData(self.count() - 1, safe_tooltip(name), Qt.ItemDataRole.ToolTipRole)
                if not names:  # none there: chosen, the entry opens where one is added (never taken as a name)
                    self.addItem(none_yet(self.kind))
                    if self.kind in ADD_PLACES:
                        self.setItemData(self.count() - 1, self.kind, ADD_ROLE)
                    else:
                        set_row_enabled(self, self.count() - 1, False)
                self.completions.setStringList(list(names))
                self.setEditText(current)
            finally:
                self.blockSignals(False)
        self.show_tip()

    def show_tip(self):
        note = self.note()
        super().setToolTip(safe_tooltip(f"{self.tip}\n{note}" if self.tip and note else self.tip or note))

    def offered(self):
        """The names in the list (what the host has, as read; not the greyed "None yet")."""
        return [self.itemText(index) for index in range(1, self.count())
                if row_enabled(self, index) and not self.itemData(index, ADD_ROLE)]


def add_line(text, name, option=None):
    """TEXT (one value per line) with NAME added: completing a last line that ends in "=" (HOST= of --api-key, URL= of
    --git-token-secret), else a line of its own - for those two HOST=NAME and https://HOST=NAME, HOST to be typed over."""
    lines = text.splitlines()
    if lines and lines[-1].rstrip().endswith("="):
        lines[-1] = lines[-1].rstrip() + name
    elif name in [line.strip() for line in lines]:
        return text
    else:
        lines.append({"--api-key": "HOST=", "--git-token-secret": "https://HOST="}.get(option, "") + name)
    return "\n".join(lines)


class NameButton(_Source, QToolButton):
    """A "+" button whose menu has the chosen host's names of KIND; picked(name) when one is chosen (for a field of one
    value per line, e.g. --secret-env)."""
    picked = Signal(str)

    def __init__(self, kind, sai=None, host=LOCAL, parent=None):
        super().__init__(parent)
        self.init_source(kind)
        self.setText("+")
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setMenu(QMenu(self))
        self.setAccessibleName(tr("Add one"))
        self.show_names(None, None)
        if sai is not None:
            self.set_source(sai, host)

    def show_names(self, names, problem):
        if names is not None or problem is not None:
            self.names, self.problem = names, problem
        menu = self.menu()
        menu.clear()
        for name in self.names or []:
            menu.addAction(name, lambda n=name: self.picked.emit(n))
        if not self.names:
            text = (tr("Could not be read: {error}", error=self.problem) if self.problem else
                    tr("Reading…") if self.names is None else none_text(self.host))
            menu.addAction(text).setEnabled(False)
        tip = add_text(self.host) if self.sai is not None else tr("Add one")
        note = self.note()
        self.setToolTip(safe_tooltip(f"{tip}\n{note}" if note else tip))
