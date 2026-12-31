"""DNS blocklists in the app: the DNS blocklists tab of the Activity page (`sandbox-ai dns-lists`), and the line of a
running start's names a ticked list refused (the Sessions page).

A DNS blocklist is a list of names (ads, trackers, malware, phishing, telemetry, DNS bypass ...) that someone else
keeps; every start refuses a name on a list you ticked, at the connection proxy and the DNS stub, and records it as a
safeguard of the kind "dns-list" (the popups and the Safeguards tab show it as they show the others).

The tab shows, for this machine or the host the Activity page has chosen:

- the catalog by category, a box per list (Recommended ticks the recommended ones in one click). The lists that exclude
  each other (HaGeZi's main variants, OISD's Small and Big) are radio buttons in their group, with "None of these" to
  untick the whole group; every change is `dns-lists enable|disable` there and the answer is what is shown;
- per ticked list when it was synced, how many names it holds and whether it is not synced yet, old or damaged; Sync now
  downloads the ticked lists one after the other in the background (progress, Cancel), where they are used - never at
  a start and never from inside a sandbox;
- the Hits: which names a run asked for that a ticked list refused (who asked, how often, when), and Allow this name…
  (which opens the exceptions below with the name filled in) and Mute announcements of this list (`dns-lists mute`:
  recorded, never announced);
- your exceptions (`dns-lists allow|forget`: a name that passes whatever a list says, in every project or in one),
  added after a question (dns-lists-allow).

A right click on a list offers what the buttons do. Everything from sandbox-ai - names, lists, sources, notes - is plain
text, control characters escaped; tooltips are escaped."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QPushButton, QRadioButton,
    QSplitter, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import backend, i18n, tables, theme, widgets
from .files import printable, printable_text
from .host_choice import on_host
from .i18n import N_, tr
from .widgets import ask_first, background, explanation, list_menu, plain_label, safe_tooltip, set_enabled

LOCAL = "local"
COLUMNS = (N_("List"), N_("Source"), N_("Names"), N_("Last synced"), N_("State"))
HIT_COLUMNS = (N_("Name"), N_("List"), N_("Category"), N_("Asked by"), N_("Times"), N_("Last"))
EXCEPTION_COLUMNS = (N_("Name"), N_("Where"))
ROW_ROLE = Qt.ItemDataRole.UserRole + 41
EVERYWHERE, ONE_PROJECT = 0, 1  # the exceptions' scope choice
LIVE_PAUSE = 2000  # ms after a new hit before the hits are read again (a run asks for one name many times)


# -- what the documents say, as text --

def title_of(entry):
    """The title of a catalog category (or its note) in the app's language: German where the catalog has it."""
    german = i18n.language() == "de"
    return printable(entry.get("title_de") if german and entry.get("title_de") else entry.get("title") or entry.get("id"))


def note_of(entry):
    german = i18n.language() == "de"
    return printable_text(entry.get("note_de") if german and entry.get("note_de") else entry.get("note") or "")


def list_state(row):
    """(text, colour role) of what a status ROW of a ticked list says of its copy; ("", None) for a list that is not
    ticked (no row)."""
    if not isinstance(row, dict) or not row.get("enabled", True):
        return "", None
    if not row.get("synced"):
        return tr("not synced"), "warn"
    if row.get("problem") and not row.get("stale"):
        return tr("damaged: sync it again"), "bad"
    age = row.get("age_days")
    if row.get("stale"):
        return (tr("old: synced {ago}", ago=widgets.ago(age * 86400)) if isinstance(age, int) else tr("old")), "warn"
    return tr("up to date"), None


def synced_text(row):
    """When a list was synced, in the user's time zone and language; empty when it never was."""
    if not isinstance(row, dict) or not row.get("synced") or not row.get("fetched"):
        return ""
    return widgets.local_time(row["fetched"])


def names_text(row, kind=None):
    if not isinstance(row, dict) or not row.get("synced"):
        return ""
    count = row.get("entries") if isinstance(row.get("entries"), int) else 0
    text = widgets.number(count)
    return tr("{count} addresses", count=text) if (kind or row.get("kind")) == "ip" else text


def list_tip(entry, row=None):
    """The hover text of a list: what it is, its note, its licence, where it comes from. Plain text (the caller escapes)."""
    german = i18n.language() == "de"
    lines = [printable(entry.get("name") or entry.get("id"))]
    note = entry.get("note_de") if german and entry.get("note_de") else entry.get("note")
    if note:
        lines.append(printable_text(note))
    lines.append(tr("From {source} · licence {license}", source=printable(entry.get("source") or "?"),
                    license=printable(entry.get("license") or "?")))
    if entry.get("homepage"):
        lines.append(printable(entry["homepage"]))
    if entry.get("recommended"):
        lines.append(tr("Recommended"))
    if entry.get("kind") == "ip":
        lines.append(tr("A list of addresses: a connection to one of them is refused."))
    if entry.get("exclusive"):
        lines.append(tr("Excludes the other lists of its group: one at a time."))
    if isinstance(row, dict) and row.get("problem"):
        lines.append(printable_text(row["problem"]))
    lines.append(f"id {printable(entry.get('id'))}")
    return "\n".join(lines)


def hit_rows(document):
    """[(name, list name, category, asked by, times, last, hit)] of `dns-lists hits --json`, as given (most asked first)."""
    rows = []
    for hit in (document or {}).get("hits") or []:
        if not isinstance(hit, dict) or not hit.get("host"):
            continue
        count = hit.get("count") if isinstance(hit.get("count"), int) else 1
        rows.append((printable(hit["host"]), printable(hit.get("name") or hit.get("list") or "?"),
                     printable(hit.get("category") or ""), printable(hit.get("asker") or "?"), count,
                     widgets.local_time(hit["last"]) if hit.get("last") else "", hit))
    return rows


def summary_line(document):
    """One sentence about a run's hits (`summary` of the document); the lists, most refused first."""
    summary = (document or {}).get("summary") or {}
    total = summary.get("total") if isinstance(summary.get("total"), int) else 0
    if not total:
        return tr("No name was refused by a DNS blocklist in this run.")
    lists = ", ".join(f"{printable(row.get('name') or row.get('list'))} ×{row.get('count')}"
                      for row in (summary.get("lists") or [])[:4] if isinstance(row, dict))
    return tr("{total} refusals of {names} names: {lists}", total=widgets.number(total),
              names=widgets.number(summary.get("names") or 0), lists=lists)


def sessions_line(summary):
    """(fact, tip) for the row below a running start on the Sessions page: how many names a ticked list refused in this
    run, which lists and the names asked for most; None when there is none (nothing is shown then)."""
    if not isinstance(summary, dict) or not isinstance(summary.get("total"), int) or summary["total"] <= 0:
        return None
    lists = ", ".join(f"{printable(row.get('name') or row.get('list'))} ×{row.get('count')}"
                      for row in (summary.get("lists") or [])[:3] if isinstance(row, dict))
    top = ", ".join(f"{printable(row.get('host'))} ×{row.get('count')}"
                    for row in (summary.get("top") or [])[:5] if isinstance(row, dict))
    fact = tr("{total} refusals of {names} names ({lists})", total=widgets.number(summary["total"]),
              names=widgets.number(summary.get("names") or 0), lists=lists)
    tip = "\n".join([fact, tr("Asked for most: {names}", names=top)] if top else [fact])
    return fact, tip


def radio_groups(catalog):
    """{id: group} of the catalog's lists that exclude each other (its "exclusive" map)."""
    return {ident: group for group, ids in (catalog.get("exclusive") or {}).items() for ident in ids}


def plan_rows(catalog):
    """[(category entry, [("list", entry) | ("none", group, [ids])])]: each category's lists in the catalog's order, the
    members of an exclusive group together at the place of its first one and followed by its None of these."""
    plan, groups = [], radio_groups(catalog)
    for category in catalog.get("categories") or []:
        if not isinstance(category, dict):
            continue
        lists = [{**entry, "exclusive": entry.get("exclusive") or groups.get(entry["id"])}
                 for entry in category.get("lists") or [] if isinstance(entry, dict) and entry.get("id")]
        done, rows = set(), []
        for entry in lists:
            group = entry.get("exclusive")
            if entry["id"] in done:
                continue
            if not group:
                rows.append(("list", entry))
                continue
            members = [other for other in lists if other.get("exclusive") == group]
            rows += [("list", other) for other in members]
            rows.append(("none", group, [other["id"] for other in members]))
            done |= {other["id"] for other in members}
        plan.append((category, rows))
    return plan


class DnsListsView(QWidget):
    """The DNS blocklists tab: the lists to tick, their sync, the hits of a run, the exceptions."""
    progress = Signal(str)  # from the sync's thread: what is being synced now (queued to the GUI thread)

    def __init__(self, sai):
        super().__init__()
        self.sai, self.host, self.loaded_once = sai, LOCAL, False
        self.token = self.hit_token = self.exception_token = self.run_token = 0
        self.catalog, self.status_doc, self.entries, self.rows_by_id = {}, {}, {}, {}
        self.boxes, self.items, self.none_boxes, self.groups = {}, {}, {}, []
        self.enabled, self.muted, self.hit_document, self.exception_note = [], set(), None, ""
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.refresh_button = QPushButton(tr("Refresh"))
        self.refresh_button.setToolTip(tr("Read the lists, their copies, the hits and your exceptions again"))
        self.refresh_button.clicked.connect(lambda _=False: self.refresh())
        self.recommended_button = QPushButton(tr("Recommended"))
        self.recommended_button.setToolTip(tr("Tick the recommended lists in one click (sandbox-ai dns-lists enable "
                                              "--recommended); they are downloaded with Sync now"))
        self.recommended_button.clicked.connect(lambda _=False: self.recommended())
        self.sync_button = QPushButton(tr("Sync now"))
        self.sync_button.setToolTip(tr("Download the ticked lists, one after the other, where they are used (sandbox-ai "
                                       "dns-lists sync); a big list takes minutes"))
        self.sync_button.clicked.connect(lambda _=False: self.sync())
        self.sync_one_button = QPushButton(tr("Sync this list"))
        self.sync_one_button.setToolTip(tr("Download only the list chosen below"))
        self.sync_one_button.clicked.connect(lambda _=False: self.sync_chosen())
        self.mute_button = QPushButton(tr("Mute announcements of this list"))
        self.mute_button.setToolTip(tr("A name on the chosen list is recorded as before, but no popup tells it "
                                       "(sandbox-ai dns-lists mute)"))
        self.mute_button.clicked.connect(lambda _=False: self.mute_chosen())
        self.status = plain_label(role="secondary", selectable=True, log="dns-lists")
        self.status.setAccessibleName(tr("Status"))
        self.counts = plain_label(role="secondary", selectable=True)
        self.counts.setAccessibleName(tr("What is ticked"))
        top.addWidget(widgets.flow(self.recommended_button, self.sync_button, self.sync_one_button, self.mute_button,
                                   self.refresh_button), 1)
        layout.addLayout(top)
        layout.addWidget(self.counts)
        layout.addWidget(self.status)
        self.task = widgets.Task()
        self.progress.connect(self.task.label.setText)
        layout.addWidget(self.task)
        self.note = explanation(tr("Tick the lists you want: every start then refuses a name on them (and the names "
                                   "below it) and says so. Sync now downloads them here, on this machine. A name you "
                                   "trust can be allowed below."))
        layout.addWidget(self.note)
        split = QSplitter(Qt.Orientation.Vertical)
        self.tree = QTreeWidget()
        self.tree.setAccessibleName(tr("DNS blocklists"))
        self.tree.setHeaderLabels([tr(title) for title in COLUMNS])
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(False)
        self.tree.setRootIsDecorated(True)
        tables.setup(self.tree, 0, (1, 2, 3, 4))
        self.tree.currentItemChanged.connect(lambda *_: self.update_buttons())
        list_menu(self.tree, self.menu_entries)
        split.addWidget(self.tree)
        self.lower = QTabWidget()
        widgets.arrow_tabs(self.lower)
        self.lower.addTab(self.make_hits(), tr("Hits"))
        self.lower.addTab(self.make_exceptions(), tr("Exceptions"))
        split.addWidget(self.lower)
        split.setSizes([420, 220])
        layout.addWidget(split, 1)
        self.live_timer = QTimer(self)
        self.live_timer.setSingleShot(True)
        self.live_timer.setInterval(LIVE_PAUSE)
        self.live_timer.timeout.connect(self.read_hit_runs)
        self.update_buttons()

    # -- the Hits tab --

    def make_hits(self):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        self.run_box = QComboBox()
        self.run_box.setAccessibleName(tr("Run"))
        self.run_box.setToolTip(tr("A run with a name that a ticked list refused (sandbox-ai dns-lists hits RUN)"))
        widgets.compact_combo(self.run_box, 40)
        self.run_box.currentIndexChanged.connect(lambda _=0: self.read_hits())
        self.allow_button = QPushButton(tr("Allow this name…"))
        self.allow_button.setToolTip(tr("Let the chosen name pass whatever a list says: opens the exceptions with it"))
        self.allow_button.clicked.connect(lambda _=False: self.allow_chosen())
        self.copy_name_button = QPushButton(tr("Copy the name"))
        self.copy_name_button.setToolTip(tr("Copy the chosen name"))
        self.copy_name_button.clicked.connect(lambda _=False: self.copy_chosen())
        self.hit_mute_button = QPushButton(tr("Mute announcements of its list"))
        self.hit_mute_button.setToolTip(tr("The list of the chosen name no longer pops up; its hits are still recorded "
                                           "(sandbox-ai dns-lists mute)"))
        self.hit_mute_button.clicked.connect(lambda _=False: self.mute_hit_list())
        run_label = plain_label(tr("Run"), word_wrap=False)
        run_label.setBuddy(self.run_box)
        layout.addWidget(widgets.flow(run_label, self.run_box, self.allow_button, self.copy_name_button,
                                      self.hit_mute_button))
        self.hit_summary = plain_label(role="secondary", selectable=True, log="dns-lists")
        self.hit_summary.setAccessibleName(tr("Hits of the run"))
        layout.addWidget(self.hit_summary)
        self.hit_tree = QTreeWidget()
        self.hit_tree.setAccessibleName(tr("Names refused by a DNS blocklist"))
        self.hit_tree.setHeaderLabels([tr(title) for title in HIT_COLUMNS])
        self.hit_tree.setRootIsDecorated(False)
        self.hit_tree.setAlternatingRowColors(True)
        self.hit_tree.setUniformRowHeights(True)
        self.hit_tree.setSortingEnabled(False)
        tables.setup(self.hit_tree, 0, (1, 2, 3, 4, 5))
        self.hit_tree.currentItemChanged.connect(lambda *_: self.update_buttons())
        list_menu(self.hit_tree, lambda: [self.allow_button, self.copy_name_button, self.hit_mute_button, None,
                                          self.refresh_button])
        layout.addWidget(self.hit_tree, 1)
        return box

    # -- the Exceptions tab --

    def make_exceptions(self):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        self.name_edit = QLineEdit()
        self.name_edit.setAccessibleName(tr("Name to allow"))
        self.name_edit.setPlaceholderText(tr("a name, e.g. ads.example.org"))
        self.name_edit.setMinimumWidth(220)
        self.name_edit.textChanged.connect(lambda _="": self.update_buttons())
        self.name_edit.returnPressed.connect(self.allow)
        self.scope_box = QComboBox()
        self.scope_box.setAccessibleName(tr("Where it passes"))
        self.scope_box.addItem(tr("in every project"), EVERYWHERE)
        self.scope_box.addItem(tr("in one project:"), ONE_PROJECT)
        self.scope_box.currentIndexChanged.connect(lambda _=0: self.update_buttons())
        self.project_edit = QLineEdit()
        self.project_edit.setAccessibleName(tr("Project folder"))
        self.project_edit.setPlaceholderText(tr("the project's folder, e.g. /home/me/project"))
        self.project_edit.setMinimumWidth(220)
        self.project_edit.textChanged.connect(lambda _="": self.update_buttons())
        # (… chooses the project's folder from the folders of the host shown: remote_chooser, over SSH for a host)
        self.project_browse = QPushButton("…")
        self.project_browse.setAccessibleName(tr("Choose…"))
        self.project_browse.setToolTip(tr("Choose the project's folder on the host shown"))
        self.project_browse.clicked.connect(lambda _=False: self.choose_project())
        self.add_button = QPushButton(tr("Allow…"))
        self.add_button.setToolTip(tr("The name, and the names below it, pass in every run of the project(s), whatever a "
                                      "list says (sandbox-ai dns-lists allow); asked first"))
        self.add_button.clicked.connect(lambda _=False: self.allow())
        self.forget_button = QPushButton(tr("Forget"))
        self.forget_button.setToolTip(tr("Take the chosen exceptions back: the lists refuse the names again "
                                         "(sandbox-ai dns-lists forget)"))
        self.forget_button.clicked.connect(lambda _=False: self.forget())
        name_label = plain_label(tr("Allow"), word_wrap=False)
        name_label.setBuddy(self.name_edit)
        layout.addWidget(widgets.flow(name_label, self.name_edit, self.scope_box, self.project_edit,
                                      self.project_browse, self.add_button,
                                      self.forget_button))
        self.exception_status = plain_label(role="secondary", selectable=True, log="dns-lists")
        self.exception_status.setAccessibleName(tr("Exceptions status"))
        layout.addWidget(self.exception_status)
        self.exception_tree = QTreeWidget()
        self.exception_tree.setAccessibleName(tr("Your exceptions"))
        self.exception_tree.setHeaderLabels([tr(title) for title in EXCEPTION_COLUMNS])
        self.exception_tree.setRootIsDecorated(False)
        self.exception_tree.setAlternatingRowColors(True)
        self.exception_tree.setUniformRowHeights(True)
        self.exception_tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        tables.setup(self.exception_tree, 1, (0,))
        self.exception_tree.itemSelectionChanged.connect(self.update_buttons)
        widgets.delete_key(self.exception_tree, lambda: self.forget(), tr("Forget"))
        list_menu(self.exception_tree, lambda: [self.forget_button, None, self.refresh_button])
        layout.addWidget(self.exception_tree, 1)
        return box

    # -- host, loading --

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if not self.loaded_once:
            self.refresh()

    def set_host(self, host):
        """The lists of HOST from now on (the Activity page's host chooser): nothing of the host before stays."""
        host = host or LOCAL
        if host == self.host:
            return
        self.host = host
        for name in ("token", "hit_token", "exception_token", "run_token"):
            setattr(self, name, getattr(self, name) + 1)
        self.clear_all()
        if self.loaded_once:
            self.refresh()

    def clear_all(self):
        self.catalog, self.status_doc, self.enabled, self.muted, self.hit_document = {}, {}, [], set(), None
        self.tree.clear()
        self.hit_tree.clear()
        self.exception_tree.clear()
        self.run_box.blockSignals(True)
        self.run_box.clear()
        self.run_box.blockSignals(False)
        self.boxes, self.items, self.none_boxes, self.groups = {}, {}, {}, []
        self.status.setText("")
        self.counts.setText("")
        self.hit_summary.setText("")
        self.exception_status.setText("")
        self.update_buttons()

    def where(self):
        return self.host if self.host != LOCAL else None

    def refresh(self):
        """The catalog and what is ticked and synced, the runs with hits and the exceptions, in the background."""
        self.loaded_once = True
        host = self.host
        if host == LOCAL and not getattr(self.sai, "has_dns_lists", lambda: True)():
            self.status.setText(tr("This sandbox-ai has no DNS blocklists yet; update it with: sandbox-ai update"))
            return
        self.token += 1
        token = self.token
        self.reading = tr("Reading the DNS blocklists…") if host == LOCAL else \
            tr("Reading the DNS blocklists of {host}…", host=printable(host))
        self.status.setText(self.reading)

        def read():
            return self.sai.dns_catalog(host), self.sai.dns_status(host)
        background(read, owner=self, source=self.refresh_button, timeout=150,
                   done=lambda result, error: self.loaded(token, result, error))
        self.read_hit_runs()
        self.read_exceptions()

    def loaded(self, token, result, error):
        if token != self.token:
            return
        if error is not None:
            self.status.setText(tr("Cannot read the DNS blocklists: {error}", error=printable_text(error)[:500]))
            return
        self.catalog, self.status_doc = result
        if self.status.text() == getattr(self, "reading", None):
            self.status.setText("")
        self.build()

    def refresh_status(self):
        """What is ticked and synced, again (after a tick, a sync, a mute)."""
        self.token += 1
        token, host = self.token, self.host

        def read():
            return self.sai.dns_catalog(host), self.sai.dns_status(host)
        background(read, owner=self, timeout=150, done=lambda result, error: self.loaded(token, result, error))

    # -- the lists --

    def build(self):
        """The tree from the catalog and the status read last: categories, a box or radio per list, the facts of the
        ticked ones; the human's place (the chosen list) and the scroll position kept."""
        catalog, status = self.catalog, self.status_doc
        chosen = self.chosen_id()
        scroll = self.tree.verticalScrollBar().value()
        self.enabled = [ident for ident in (status.get("enabled") or catalog.get("enabled") or []) if isinstance(ident, str)]
        self.muted = {ident for ident in status.get("muted") or [] if isinstance(ident, str)}
        self.rows_by_id = {row.get("id"): row for row in status.get("lists") or [] if isinstance(row, dict)}
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()
        self.boxes, self.items, self.none_boxes, self.entries = {}, {}, {}, {}
        bold, warn, bad = QFont(), QBrush(theme.color("warn")), QBrush(theme.color("bad"))
        bold.setBold(True)
        for category, rows in plan_rows(catalog):
            head = QTreeWidgetItem([title_of(category)])
            head.setFont(0, bold)
            head.setFirstColumnSpanned(True)
            if note_of(category):
                head.setToolTip(0, safe_tooltip(note_of(category)))
            self.tree.addTopLevelItem(head)
            groups = {}
            for row in rows:
                if row[0] == "list":
                    entry = row[1]
                    self.entries[entry["id"]] = entry
                    state = self.rows_by_id.get(entry["id"])
                    text, colour = list_state(state)
                    item = QTreeWidgetItem([
                        "", printable(entry.get("source") or ""), names_text(state, entry.get("kind")),
                        synced_text(state), text])
                    item.setData(0, ROW_ROLE, entry["id"])
                    tip = safe_tooltip(list_tip(entry, state))
                    for column in range(len(COLUMNS)):
                        item.setToolTip(column, tip)
                    if colour:
                        item.setForeground(4, warn if colour == "warn" else bad)
                    head.addChild(item)
                    self.items[entry["id"]] = item
                    group = entry.get("exclusive")
                    box = QRadioButton() if group else QCheckBox()
                    box.setText(self.label_of(entry))
                    box.setToolTip(tip)
                    box.setAccessibleName(printable(entry.get("name") or entry["id"]))
                    if group:
                        groups.setdefault(group, QButtonGroup(self.tree)).addButton(box)
                        box.clicked.connect(lambda _=False, i=entry["id"]: self.tick(i, True))
                    else:
                        box.clicked.connect(lambda checked=False, i=entry["id"]: self.tick(i, bool(checked)))
                    self.boxes[entry["id"]] = box
                    self.tree.setItemWidget(item, 0, box)
                else:
                    _, group, ids = row
                    item = QTreeWidgetItem([""])
                    head.addChild(item)
                    box = QRadioButton(tr("None of these"))
                    box.setToolTip(safe_tooltip(tr("Untick every list of this group")))
                    box.setAccessibleName(tr("None of these"))
                    groups.setdefault(group, QButtonGroup(self.tree)).addButton(box)
                    box.clicked.connect(lambda _=False, g=ids: self.untick_group(g))
                    self.none_boxes[(category.get("id"), group)] = box
                    self.tree.setItemWidget(item, 0, box)
                    item.setData(0, ROW_ROLE, None)
            head.setExpanded(True)
        for ident, box in self.boxes.items():
            self.mark(box, ident in self.enabled)
        self.mark_nones()
        self.tree.setUpdatesEnabled(True)
        tables.fit_columns(self.tree)
        self.tree.verticalScrollBar().setValue(scroll)
        if chosen in self.items:
            self.tree.setCurrentItem(self.items[chosen])
        self.show_status_line()
        self.update_buttons()

    @staticmethod
    def label_of(entry):
        """The text beside a list's box: its name, and what marks it - recommended, an address list."""
        text = printable(entry.get("name") or entry["id"])
        if entry.get("recommended"):
            text += "  ★ " + tr("Recommended")
        return text

    @staticmethod
    def mark(box, on):
        """Tick BOX as the answer says, without a click of anybody's (a radio of a group the group lets go: below)."""
        group = box.group() if isinstance(box, QRadioButton) else None
        if group is not None:
            group.setExclusive(False)
        box.blockSignals(True)
        box.setChecked(bool(on))
        box.blockSignals(False)
        if group is not None:
            group.setExclusive(True)

    def mark_nones(self):
        """None of these is ticked in a group none of whose lists is."""
        by_group = {}
        for ident, entry in self.entries.items():
            if entry.get("exclusive"):
                by_group.setdefault(entry["exclusive"], []).append(ident)
        for (_category, group), box in self.none_boxes.items():
            members = by_group.get(group, [])
            self.mark(box, not any(ident in self.enabled for ident in members))

    def show_status_line(self):
        rows = [row for row in self.status_doc.get("lists") or [] if isinstance(row, dict)]
        if not self.enabled:
            self.counts.setText(tr("No list is ticked: no name is refused. Recommended ticks a good start."))
            return
        missing = [row for row in rows if not row.get("synced")]
        old = [row for row in rows if row.get("stale")]
        text = tr("{lists} lists ticked, {names} names in the copies here",
                  lists=len(self.enabled), names=widgets.number(self.status_doc.get("entries") or 0))
        if missing:
            text += " · " + tr("{count} not synced yet: press Sync now; until then nothing is refused by them",
                               count=len(missing))
        elif old:
            text += " · " + tr("{count} copies are old: Sync now", count=len(old))
        self.counts.setText(text)

    def chosen_id(self):
        item = self.tree.currentItem()
        ident = item.data(0, ROW_ROLE) if item is not None else None
        return ident if isinstance(ident, str) and ident in self.entries else None


    def choose_project(self):
        """…: the project's folder, chosen from the folders of the host shown (this machine's file dialog here)."""
        from . import remote_chooser as RC
        path = RC.choose_folder(self, self.host, tr("Project folder"), "project",
                                start=self.project_edit.text().strip(), sai=self.sai)
        if path:
            self.project_edit.setText(path)
        return path
    def update_buttons(self):
        ident, working = self.chosen_id(), self.task.running
        set_enabled(self.sync_button, bool(self.enabled) and not working,
                    tr("Tick a list first.") if not self.enabled else None)
        set_enabled(self.sync_one_button, ident is not None and not working,
                    tr("Choose a list first.") if ident is None else None)
        set_enabled(self.recommended_button, bool(self.catalog) and not working,
                    tr("The lists are not read yet.") if not self.catalog else None)
        muted = ident in self.muted
        self.mute_button.setText(tr("Announce this list again") if muted else tr("Mute announcements of this list"))
        set_enabled(self.mute_button, ident is not None,
                    tr("Choose a list first.") if ident is None else None)
        hit = self.chosen_hit()
        set_enabled(self.allow_button, hit is not None, tr("Choose a name first.") if hit is None else None)
        set_enabled(self.copy_name_button, hit is not None, tr("Choose a name first.") if hit is None else None)
        listed = hit is not None and hit.get("list") in self.entries
        listed_muted = listed and hit.get("list") in self.muted
        self.hit_mute_button.setText(tr("Announce its list again") if listed_muted else
                                     tr("Mute announcements of its list"))
        set_enabled(self.hit_mute_button, hit is not None and bool(hit.get("list")),
                    tr("Choose a name first.") if hit is None else None)
        name = self.name_edit.text().strip()
        project = self.scope_box.currentData() == ONE_PROJECT
        self.project_edit.setEnabled(project)
        self.project_browse.setEnabled(project)
        set_enabled(self.add_button, bool(name) and (not project or bool(self.project_edit.text().strip())),
                    tr("Type the name to allow first.") if not name else tr("Type the project's folder first.")
                    if project and not self.project_edit.text().strip() else None)
        set_enabled(self.forget_button, bool(self.chosen_exceptions()),
                    tr("Choose an exception first."))

    # -- ticking --

    def tick(self, ident, on):
        """The human ticked (or unticked) IDENT: `enable` or `disable` on the host chosen; what it answers is shown
        (a second variant of a group replaces the first there)."""
        host = self.host
        if self.task.running:
            self.build()  # (the box shows what is true again: nothing changes while a sync runs)
            return
        self.status.setText(tr("Ticking…") if on else tr("Unticking…"))

        def change():
            return self.sai.dns_enable(host, [ident]) if on else self.sai.dns_disable(host, [ident])
        background(change, owner=self, source=self.tree, work=True, timeout=90,
                   done=lambda result, error: self.ticked(host, ident, on, result, error))

    def untick_group(self, ids):
        """None of these: every list of an exclusive group unticked."""
        host = self.host
        ids = [ident for ident in ids if ident in self.enabled]
        if not ids:
            return
        self.status.setText(tr("Unticking…"))
        background(lambda: self.sai.dns_disable(host, ids), owner=self, source=self.tree, work=True, timeout=90,
                   done=lambda result, error: self.ticked(host, None, False, result, error))

    def recommended(self):
        """Recommended: the catalog's recommended lists ticked (`enable --recommended`)."""
        host = self.host
        self.status.setText(tr("Ticking the recommended lists…"))
        background(lambda: self.sai.dns_enable(host, recommended=True), owner=self,
                   source=[self.tree, self.recommended_button], work=True, timeout=90,
                   done=lambda result, error: self.ticked(host, None, True, result, error, recommended=True))

    def ticked(self, host, ident, on, result, error, recommended=False):
        if host != self.host:
            return
        if error is not None:
            self.status.setText(tr("Not changed: {error}", error=printable_text(error)[:500]))
            self.refresh_status()  # (the boxes show what is true there again)
            return
        enabled = result.get("enabled") if isinstance(result, dict) else None
        if isinstance(enabled, list):
            self.enabled = [i for i in enabled if isinstance(i, str)]
            for name, box in self.boxes.items():
                self.mark(box, name in self.enabled)
            self.mark_nones()
        replaced = [row for row in (result.get("replaced") if isinstance(result, dict) else None) or []
                    if isinstance(row, (list, tuple)) and len(row) >= 2]
        said = []
        for old, new, *_ in replaced:
            said.append(tr("{new} replaces {old}: only one of its group at a time",
                           new=printable((self.entries.get(new) or {}).get("name") or new),
                           old=printable((self.entries.get(old) or {}).get("name") or old)))
        if recommended:
            said.append(tr("The recommended lists are ticked. Sync now downloads them."))
        elif on and ident is not None and not (self.rows_by_id.get(ident) or {}).get("synced"):
            said.append(tr("Ticked. Sync now downloads it: until then nothing is refused by it."))
        self.status.setText(" · ".join(said) or tr("Saved."))
        self.refresh_status()

    # -- sync --

    def sync(self, ids=None):
        """Sync now: the ticked lists (or IDS), one after the other in a thread of their own - a sync run on the host
        chosen, where the lists are used - with progress and Cancel."""
        host = self.host
        targets = list(ids) if ids else list(self.enabled)
        if not targets or self.task.running:
            return
        names = {ident: (self.entries.get(ident) or {}).get("name") or ident for ident in targets}

        def work():
            cancelled = self.task.cancel_event.is_set
            done, failed, stopped = [], [], False
            for number, ident in enumerate(targets, 1):
                if cancelled():
                    stopped = True
                    break
                self.progress.emit(tr("Syncing {name} ({number} of {total})…", name=printable(names[ident]),
                                      number=number, total=len(targets)))
                try:
                    document = self.sai.dns_sync(host, [ident])
                except Exception as exc:  # noqa: BLE001 - this list failed: the next one still goes
                    if cancelled():  # (Cancel ended the command that ran: no failure of the list's)
                        stopped = True
                        break
                    failed.append({"id": ident, "error": str(exc)})
                    continue
                done += [row for row in document.get("synced") or [] if isinstance(row, dict)]
                failed += [row for row in document.get("failed") or [] if isinstance(row, dict)]
            return done, failed, stopped or cancelled()
        self.update_buttons()
        started = self.task.call_watched(
            self.sai, work, lambda result, error: self.synced(host, targets, result, error),
            tr("Syncing the DNS blocklists…"),
            source=[self.sync_button, self.sync_one_button, self.recommended_button, self.tree], cancellable=True,
            errors_only=True)
        if not started:
            self.status.setText(tr("A sync is running already."))

    def sync_chosen(self):
        ident = self.chosen_id()
        if ident is not None:
            self.sync([ident])

    def synced(self, host, targets, result, error):
        self.update_buttons()
        if host != self.host:
            return
        if error is not None:
            self.status.setText(tr("Not synced: {error}", error=printable_text(error)[:500]))
            return
        done, failed, cancelled = result
        lines = [tr("Synced {count} lists, {names} names.", count=len(done),
                    names=widgets.number(sum(row.get("entries", 0) for row in done
                                             if isinstance(row.get("entries"), int))))]
        if cancelled:
            lines[0] += " " + tr("Cancelled.")
        for row in failed[:3]:
            lines.append(tr("{name}: not synced: {error}", name=printable((self.entries.get(row.get("id")) or {}).get(
                "name") or row.get("id") or "?"), error=printable_text(row.get("error") or "")[:300]))
        if len(failed) > 3:
            lines.append(tr("… and {count} more", count=len(failed) - 3))
        self.status.setText("\n".join(lines))
        self.refresh_status()

    # -- mute --

    def mute_chosen(self):
        ident = self.chosen_id()
        if ident is not None:
            self.mute(ident, ident not in self.muted)

    def mute(self, ident, muted):
        """`dns-lists mute|unmute`: the hits of a list are recorded, never announced (kept in the choices file of the host
        where it is used: the launcher reads it there)."""
        host = self.host
        name = printable((self.entries.get(ident) or {}).get("name") or ident)
        background(lambda: self.sai.dns_mute(host, [ident], muted), owner=self, work=True, timeout=60,
                   source=[self.mute_button, self.hit_mute_button],
                   done=lambda result, error: self.muted_done(host, name, muted, result, error))

    def muted_done(self, host, name, muted, result, error):
        status, out, err = widgets.outcome(result, error)
        if host != self.host:
            return
        if status != 0:
            self.status.setText(tr("Not changed: {error}", error=printable_text((err or out).strip())[-500:]
                                   or tr("exit status {status}", status=status)))
            return
        self.status.setText(tr("{name}: its hits are recorded, but no popup tells them.", name=name) if muted else
                            tr("{name}: its hits are announced again.", name=name))
        self.refresh_status()

    # -- hits --

    def read_hit_runs(self):
        """The runs with a name a ticked list refused (the newest first), then the hits of the chosen one."""
        self.run_token += 1
        token, host = self.run_token, self.host
        background(lambda: self.sai.dns_hit_runs(host), owner=self, timeout=120,
                   done=lambda result, error: self.runs_listed(token, result, error))

    def runs_listed(self, token, result, error):
        if token != self.run_token:
            return
        current = self.run_box.currentData()
        runs = [row for row in (result if error is None and isinstance(result, list) else [])
                if isinstance(row, dict) and backend.valid_run(row.get("run"))]
        # (the runs with hits, A-Z; one that runs now above the line, one that has ended below it)
        widgets.fill_session_combo(self.run_box, [
            (tr("{run}: {names} names, last {last}", run=printable(row["run"]), names=row.get("names", 0),
                last=widgets.local_time(row.get("last"))), row["run"], bool(row.get("running")), printable(row["run"]))
            for row in runs], current=current if current in {row["run"] for row in runs} else
            (runs[0]["run"] if runs else None))  # (the choice kept, else the newest run: its hits are read first)
        widgets.compact_combo(self.run_box, 40)
        if error is not None:
            self.hit_summary.setText(tr("Cannot read the runs with hits: {error}", error=printable_text(error)[:300]))
        if not runs:
            self.hit_tree.clear()
            self.hit_document = None
            if error is None:
                self.hit_summary.setText(tr("No run asked for a name on a ticked list yet."))
            self.update_buttons()
            return
        self.read_hits()

    def chosen_run(self):
        run = self.run_box.currentData()
        return run if backend.valid_run(run) else None

    def read_hits(self):
        run, host = self.chosen_run(), self.host
        if run is None:
            return
        self.hit_token += 1
        token = self.hit_token
        background(lambda: self.sai.dns_hits(host, run), owner=self, timeout=150,
                   done=lambda result, error: self.hits_read(token, run, result, error))

    def hits_read(self, token, run, result, error):
        if token != self.hit_token:
            return
        if error is not None:
            self.hit_summary.setText(tr("Cannot read the hits of {run}: {error}", run=printable(run),
                                        error=printable_text(error)[:300]))
            return
        self.show_hits(result)

    def show_hits(self, document):
        self.hit_document = document
        chosen = self.chosen_hit()
        keep = (chosen.get("host"), chosen.get("list"), chosen.get("asker")) if chosen else None
        self.hit_tree.clear()
        warn = QBrush(theme.color("warn"))
        for name, list_name, category, asker, count, last, hit in hit_rows(document):
            item = QTreeWidgetItem([name, list_name, category, asker, widgets.number(count), last])
            item.setData(0, ROW_ROLE, hit)
            item.setTextAlignment(4, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            tip = safe_tooltip("\n".join([
                tr("{name} is on the list {list} ({category}); {asker} asked for it {count} times.",
                   name=name, list=list_name, category=category or "?", asker=asker, count=count),
                tr("First {first}, last {last}", first=widgets.local_time(hit.get("first")) if hit.get("first") else "?",
                   last=last or "?")] + ([tr("Through: {via}", via=", ".join(printable(v) for v in hit["via"]))]
                                         if hit.get("via") else [])))
            for column in range(len(HIT_COLUMNS)):
                item.setToolTip(column, tip)
            item.setForeground(0, warn)
            self.hit_tree.addTopLevelItem(item)
            if keep and (hit.get("host"), hit.get("list"), hit.get("asker")) == keep:
                self.hit_tree.setCurrentItem(item)
        tables.fit_columns(self.hit_tree)
        self.hit_summary.setText(summary_line(document))
        self.update_buttons()

    def chosen_hit(self):
        item = self.hit_tree.currentItem()
        hit = item.data(0, ROW_ROLE) if item is not None else None
        return hit if isinstance(hit, dict) else None

    def allow_chosen(self):
        """Allow this name…: the name goes into the exceptions' form (its scope is chosen there, then Allow… asks)."""
        hit = self.chosen_hit()
        if hit is None:
            return
        self.name_edit.setText(printable(hit.get("host")))
        self.lower.setCurrentIndex(1)
        self.name_edit.setFocus()
        self.exception_status.setText(tr("Choose where {name} passes, then press Allow….", name=printable(hit.get("host"))))

    def copy_chosen(self):
        hit = self.chosen_hit()
        if hit is not None:
            QGuiApplication.clipboard().setText(printable(hit.get("host")))

    def mute_hit_list(self):
        hit = self.chosen_hit()
        if hit is not None and hit.get("list"):
            self.mute(hit["list"], hit["list"] not in self.muted)

    def add_live(self, records):
        """New safeguard records of this machine's running sandboxes (the popups' feed): a name on a list among them
        reads the hits again soon (not while a host's lists are shown)."""
        if self.host != LOCAL or not self.loaded_once:
            return
        if any(isinstance(r, dict) and r.get("kind") == "dns-list" for r in records or []):
            self.live_timer.start()

    # -- exceptions --

    def read_exceptions(self):
        self.exception_token += 1
        token, host = self.exception_token, self.host
        background(lambda: self.sai.dns_exceptions(host), owner=self, timeout=90,
                   done=lambda result, error: self.exceptions_read(token, result, error))

    def exceptions_read(self, token, result, error):
        if token != self.exception_token:
            return
        if error is not None:
            self.exception_status.setText(tr("Cannot read your exceptions: {error}", error=printable_text(error)[:300]))
            return
        self.exception_tree.clear()
        everywhere = tr("every project")
        for row in result or []:
            where = printable(row.get("project")) if row.get("project") else everywhere
            item = QTreeWidgetItem([printable(row["domain"]), where])
            item.setData(0, ROW_ROLE, row)
            item.setToolTip(1, safe_tooltip(where))
            self.exception_tree.addTopLevelItem(item)
        tables.fit_columns(self.exception_tree)
        text = tr("Exceptions: {count}", count=len(result)) if result else \
            tr("No exception: every ticked list refuses its names.")
        note, self.exception_note = self.exception_note, ""
        self.exception_status.setText(f"{text} · {note}" if note else text)
        self.update_buttons()

    def chosen_exceptions(self):
        return [item.data(0, ROW_ROLE) for item in self.exception_tree.selectedItems()
                if isinstance(item.data(0, ROW_ROLE), dict)]

    def allow(self):
        """Allow…: the name(s) typed pass whatever a list says, in every project or in one - after a question."""
        names = self.name_edit.text().replace(",", " ").split()
        if not names:
            return
        project = self.project_edit.text().strip() if self.scope_box.currentData() == ONE_PROJECT else None
        host = self.host
        where = tr("in every run of the project {project}", project=printable(project)) if project else \
            tr("in every run of every project")
        if not ask_first(self, "dns-lists-allow", tr("Allow…").rstrip("…"), on_host(host, tr(
                "Allow {names} {where}, whatever a DNS blocklist says? The name and the names below it then reach "
                "their servers; a name on a list is on it for a reason you may not know.",
                names=", ".join(printable(n) for n in names), where=where)), tr("Allow")):
            return
        background(lambda: self.sai.dns_allow(host, names, project), owner=self, work=True,
                   source=[self.add_button], timeout=90,
                   done=lambda result, error: self.allowed(host, names, result, error))

    def allowed(self, host, names, result, error):
        status, out, err = widgets.outcome(result, error)
        if host != self.host:
            return
        if status != 0:
            self.exception_status.setText(tr("Not allowed: {error}", error=printable_text((err or out).strip())[-500:]
                                             or tr("exit status {status}", status=status)))
            return
        self.name_edit.clear()
        self.exception_note = tr("Allowed: {names}. It applies from the next start on.",
                                 names=", ".join(printable(n) for n in names))
        self.exception_status.setText(self.exception_note)
        self.read_exceptions()

    def forget(self):
        rows = self.chosen_exceptions()
        if not rows:
            return
        host = self.host
        by_scope = {}
        for row in rows:
            by_scope.setdefault(row.get("project"), []).append(row["domain"])

        def work():
            outcomes = []
            for project, names in by_scope.items():
                outcomes.append(self.sai.dns_forget(host, names, project))
            return outcomes
        background(work, owner=self, work=True, source=[self.forget_button], timeout=120,
                   done=lambda result, error: self.forgotten(host, result, error))

    def forgotten(self, host, result, error):
        if host != self.host:
            return
        if error is not None:
            self.exception_status.setText(tr("Not taken back: {error}", error=printable_text(error)[:500]))
        else:
            bad = [r for r in result or [] if isinstance(r, tuple) and r[0] != 0]
            if bad:
                self.exception_status.setText(tr("Not taken back: {error}", error=printable_text(
                    (bad[0][2] or bad[0][1]).strip())[-500:]))
        self.read_exceptions()

    # -- right click --

    def menu_entries(self):
        """The right click on a list: what the buttons do, for the list chosen."""
        ident = self.chosen_id()
        on = ident in self.enabled
        entries = []
        if ident is not None:
            entries.append((tr("Untick this list") if on else tr("Tick this list"), not self.task.running, None,
                            lambda i=ident, o=on: self.tick(i, not o)))
        entries += [self.sync_one_button, self.mute_button, None, self.recommended_button, self.sync_button]
        if ident is not None:
            entries += [None, (tr("Copy the id"), True, None, lambda i=ident: QGuiApplication.clipboard().setText(i))]
        entries += [None, self.refresh_button]
        return entries

    def recolor(self):
        if self.catalog:
            self.build()
        if self.hit_document is not None:
            self.show_hits(self.hit_document)
