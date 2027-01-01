"""The Sessions page's tree: the hosts at the top (this machine, each host of `sandbox-ai hosts`), under each host its
starts, under each start the starts that belong to it (owners(): the MCP servers and helpers started for it or that
only it uses, the members of a team it leads) and what else belongs to it (the MCP servers it reaches, its helpers,
its pod with Podman; the starts an MCP server serves). MCP servers that belong to no start stand together below
their host, said so (orphans()). Only the starts are rows to act on; the hosts and what hangs below a start only show.

StartTree offers what the page and its tests know of a table: rowCount(), item(row, column), selectRow(row) and
row_keys count the start rows only (in the order shown, wherever they hang), so widgets.find_row() and row_key()
work on it as on a table filled by widgets.fill()."""
from __future__ import annotations

import calendar
import functools
import time

from PySide6.QtCore import QItemSelectionModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QAbstractItemView, QLineEdit, QTreeWidget, QTreeWidgetItem

from . import tables, theme
from .widgets import CELL_LIMIT, SORT_ROLE, elide, safe_tooltip

ID_ROLE = Qt.ItemDataRole.UserRole + 20  # row_id(host, id) of a row: what its selection and its fold are kept by
KIND_ROLE = Qt.ItemDataRole.UserRole + 21  # "host", "start" or "part" (what hangs below a start)
KEY_ROLE = Qt.ItemDataRole.UserRole + 22  # a start row's Instance.key; a part's: the key of the row it stands for
HELPER_PREFIX = "helper-"  # agent_sandbox.HELPER_PREFIX: an MCP server that is another agent, a helper of the start
TEAM_PREFIX = "team-"  # team.server_name: the board of a team (sandbox-ai team), an MCP server


def server_name(instance):
    """The name of the MCP server definition the MCP server sandbox INSTANCE runs (what a start's --mcp names), or
    None for another kind. This machine's own carry it (Instance.mcp); `sandbox-ai list` gives "mcp-NAME"."""
    if instance.kind != "mcp":
        return None
    if instance.host == "local" and not instance.key.startswith("ended:") and instance.mcp:
        return instance.mcp
    ident = str(getattr(instance, "ident", None) or instance.name)
    return ident[4:] if ident.startswith("mcp-") else ident


def names(value):
    """The names in a list (of strings) of a registry entry: other values give none."""
    if isinstance(value, str):
        value = [value]
    return [name for name in dict.fromkeys(value) if isinstance(name, str) and name] if isinstance(value, list) else []


def reached(instance):
    """[(server name, now)] of the MCP servers the start INSTANCE reaches: NOW when it reaches it while it runs
    (run.json's "mcp_servers", `sandbox-ai list`'s "mcp_running"), else at its next start (its options' --mcp)."""
    if instance.kind == "mcp":
        return []
    record = instance.record if isinstance(instance.record, dict) else {}
    now = names(record.get("mcp_servers")) + names(record.get("mcp_running"))
    later = [name for name in names(record.get("mcp")) if name not in now]
    return [(name, True) for name in dict.fromkeys(now)] + [(name, False) for name in later]


def related(instances):
    """{Instance.key: [part]} of what belongs to each start of INSTANCES (one host's): a part is a dict {"kind":
    "mcp", "helper", "pod", "companion", "team" or "serves", "name", "now" (reached now, not only at its next start),
    "key": the key of the start or MCP server it stands for, if listed, else None}."""
    servers = {server_name(i): i for i in instances if i.kind == "mcp"}
    starts = [i for i in instances if i.kind != "mcp"]
    by_name = {}
    for i in starts:
        by_name.setdefault(i.name, i)
    found, serves = {}, {}
    for i in starts:
        record = i.record if isinstance(i.record, dict) else {}
        parts = []
        for name, now in reached(i):
            server = servers.get(name)
            parts.append({"kind": "helper" if name.startswith(HELPER_PREFIX) else "mcp", "name": name, "now": now,
                          "key": server.key if server is not None else None})
            serves.setdefault(name, {})[i.name] = i.key
        pod = record.get("pod")
        if isinstance(pod, str) and pod:
            parts.append({"kind": "pod", "name": pod, "now": True, "key": None})
        # The agents beside its own: those of its start (--with), then those added while it runs (list --json
        # "agent_tabs" names every one with a terminal of its own)
        parts += [{"kind": "companion", "name": name, "now": True, "key": None}
                  for name in dict.fromkeys(names(record.get("companions")) + names(record.get("agent_tabs")))]
        parts += [{"kind": "team", "name": name, "now": True, "key": None}
                  for name in dict.fromkeys(names(record.get("team")) + names(record.get("teams")))]
        found[i.key] = parts
    for name, server in servers.items():
        record = server.record if isinstance(server.record, dict) else {}
        served = dict(serves.get(name, {}))
        for start in names(record.get("serves")):
            served.setdefault(start, by_name[start].key if start in by_name else None)
        found[server.key] = [{"kind": "serves", "name": start, "now": True, "key": key}
                             for start, key in served.items()]
    return found


GUESS_SECONDS = 120  # an MCP server of an older sandbox-ai belongs to the start of its host started this close to it
ORPHANS = "\norphans"  # the row id (below a host) of the MCP servers that belong to no start


def _moment(value):
    """A time as sandbox-ai writes it (UTC, "YYYY-MM-DDTHH:MM:SSZ") in seconds, or None."""
    if not isinstance(value, str) or len(value) < 19:
        return None
    return _seconds(value[:19])


@functools.lru_cache(maxsize=4096)
def _seconds(value):
    """_moment of the first 19 characters, kept (the same start times at every look at a host)."""
    try:
        return calendar.timegm(time.strptime(value, "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, OverflowError):
        return None


def refs(instance):
    """The names a start goes by in records of others (its name, its id, its run's id, its start's id)."""
    record = instance.record if isinstance(instance.record, dict) else {}
    found = [instance.name, getattr(instance, "ident", None), instance.run] + \
        [record.get(key) for key in ("run", "id", "start")]
    return {ref for ref in found if isinstance(ref, str) and ref}


def started_for(record, by_ref):
    """The start of BY_REF ({ref: Instance}: refs()) an MCP server's RECORD says it was started for: "started_for"
    as backend.instances gives it ({"start", "run"}) or as sandbox-ai list --json does (the start's name); else None."""
    link = record.get("started_for") if isinstance(record, dict) else None
    wanted = [link] if isinstance(link, str) else [link.get("start"), link.get("run")] if isinstance(link, dict) else []
    return next((by_ref[ref] for ref in wanted if isinstance(ref, str) and ref in by_ref), None)


def is_server(instance):
    """True for an MCP server's sandbox, also one whose launcher has not registered yet (backend.instances)."""
    record = instance.record if isinstance(instance.record, dict) else {}
    return instance.kind == "mcp" or instance.kind == "unregistered" and bool(record.get("mcp_server"))


def owners(instances):
    """{Instance.key: (owner's key, how)} of the starts of INSTANCES (one host's) that belong to another one: what is
    shown below that start, and gets no tab of its own when it starts. HOW says why:

      "started"  an MCP server (or helper) started for that start (its mcp.json's "started_for", since 0.1.78);
      "uses"     an MCP server that start reaches (now first, then at its next start), when none is recorded;
      "listed"   as sandbox-ai list says ("listed_under"), when the fields above say nothing;
      "helper"   a start that is a helper of that start ("helper_of");
      "team"     a member of a team below its lead ("lead": list --json, backend.instances), else below the start
                 its team's board server (team-NAME) was started for;
      "time"     an MCP server of an older sandbox-ai, which did not record whom it was started for, that no start
                 uses: the start of its host started closest to it, within GUESS_SECONDS (a guess, said so).

    Each goes below the top of its chain (a lead's helper's MCP server below the lead); starts that name each other
    round in a circle stay at the top. An MCP server none of this links to belongs to no start: orphans()."""
    starts = [i for i in instances if not is_server(i)]
    by_ref = {}
    for i in starts:
        for ref in refs(i):
            by_ref.setdefault(ref, i)
    servers = {}
    for i in instances:
        if i.kind == "mcp":
            servers.setdefault(server_name(i), i)
    # What each start reaches, worked out once (not once per MCP server: a host with 150 starts and 300 servers spent
    # 60 ms of every look at it here), and the starts that reach each server name, in the order of STARTS.
    reach = {id(s): reached(s) for s in starts}
    users_of = {}
    for s in starts:
        for name in dict.fromkeys(n for n, _ in reach[id(s)]):
            users_of.setdefault(name, []).append(s)
    moments = {id(s): _moment(s.started) for s in starts}
    direct = {}
    for i in instances:
        record = i.record if isinstance(i.record, dict) else {}
        found = None
        if is_server(i):
            owner = started_for(record, by_ref)
            if owner is not None:
                found = (owner, "started")
            name = server_name(i) if i.kind == "mcp" else None
            users = list(users_of.get(name, ())) if name is not None else []
            if found is None and users:
                users.sort(key=lambda s: (not any(n == name and now for n, now in reach[id(s)]), str(s.started)))
                found = (users[0], "uses")
            listed = record.get("listed_under")
            if found is None and isinstance(listed, str) and listed in by_ref:
                found = (by_ref[listed], "listed")
            if found is None and not record.get("owner_recorded"):
                moment = _moment(i.started)
                near = [(abs(moments[id(s)] - moment), str(s.started), s) for s in starts
                        if moment is not None and moments[id(s)] is not None
                        and abs(moments[id(s)] - moment) <= GUESS_SECONDS]
                if near:
                    found = (min(near, key=lambda n: n[:2])[2], "time")
        else:
            helper = record.get("helper_of")
            lead = record.get("lead")
            if isinstance(helper, str) and helper in by_ref:
                found = (by_ref[helper], "helper")
            elif isinstance(lead, str) and lead in by_ref:
                found = (by_ref[lead], "team")
            else:
                for name, _ in reach[id(i)]:
                    board = servers.get(name) if name.startswith(TEAM_PREFIX) else None
                    owner = started_for(board.record, by_ref) if board is not None else None
                    if owner is not None:
                        found = (owner, "team")
                        break
        if found is not None and found[0] is not i:
            direct[i.key] = (found[0].key, found[1])
    top = {}
    for key, (owner, how) in direct.items():
        seen, at = {key}, owner
        while at in direct and at not in seen:
            seen.add(at)
            at = direct[at][0]
        if at not in seen:
            top[key] = (at, how)
    return top


def orphans(instances, owned=None):
    """The keys of the MCP servers of INSTANCES (one host's) that belong to no start (owners()): started on their
    own (sandbox-ai mcp start), or the start they were started for ended and none uses them."""
    owned = owners(instances) if owned is None else owned
    return [i.key for i in instances if is_server(i) and i.key not in owned]


def row_id(host, ident=""):
    """The id of a row: its HOST and IDENT (a start's Instance.key, "" for the host's own row, more for a part), as one
    string (Qt keeps a string as it is, a tuple as a list)."""
    return f"{host}\n{ident}"


def id_host(row):
    """The host of a row_id()."""
    return str(row).partition("\n")[0]


class TreeItem(QTreeWidgetItem):
    """A row of the tree that sorts by its SORT_ROLE values (numbers as numbers), like widgets.SortItem."""

    def __lt__(self, other):
        tree = self.treeWidget()
        column = tree.sortColumn() if tree is not None else 0
        mine, theirs = self.data(column, SORT_ROLE), other.data(column, SORT_ROLE)
        if mine is not None and theirs is not None:
            try:
                return mine < theirs
            except TypeError:
                pass
        return self.text(column).lower() < other.text(column).lower()


class Cell:
    """One cell of a start row as a QTableWidgetItem offers it: what the table's helpers and the tests read."""

    def __init__(self, item, column, row):
        self.tree_item, self.column, self.row = item, column, row

    def text(self):
        return self.tree_item.text(self.column)

    def font(self):
        return self.tree_item.font(self.column)

    def setFont(self, font):  # noqa: N802
        self.tree_item.setFont(self.column, font)

    def foreground(self):
        return self.tree_item.foreground(self.column)

    def toolTip(self):  # noqa: N802
        return self.tree_item.toolTip(self.column)

    def data(self, role):
        if role == Qt.ItemDataRole.UserRole and self.column == 0:
            return self.row  # widgets.row_index(): its place among the start rows, whose keys are in row_keys
        return self.tree_item.data(self.column, role)


class SearchEdit(QLineEdit):
    """The search field above the tree: Escape empties it (as the Files page's quick filter does)."""

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key.Key_Escape and not event.modifiers() and self.text():
            self.clear()
            event.accept()
            return
        super().keyPressEvent(event)


class StartTree(QTreeWidget):
    """The tree of the Sessions page; see the module. FOLDED(bool) after View › Fold all / Unfold all."""
    folded = Signal(bool)
    row_chosen = Signal()  # selectRow: a row chosen from elsewhere (show_instance, a test), not the page's own
    hidden_chosen = Signal()  # a row the search hides is chosen from elsewhere: the page empties the search (it is shown)

    def __init__(self, headers, stretch=None, compact=()):
        super().__init__()
        self.setColumnCount(len(headers))
        self.setHeaderLabels(headers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        # several at once (Ctrl+click, Shift+click): Stop, Pause, Resume and Delete act on each (SandboxesPage.bulk)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setUniformRowHeights(True)
        self.setAlternatingRowColors(True)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setAllColumnsShowFocus(True)
        header = self.header()
        tables.setup(self, stretch, compact)  # widgets.fit_columns fits it
        # Every column's edge can be dragged, the long one's (Project) too: it takes the room the others leave until
        # the human sizes it, then it is theirs (user 2026-11-29: the widths went back at the next read).
        self.stretch_interactive = True
        header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)  # the order given, until a header is clicked
        self.setSortingEnabled(True)
        self.plan = self.items_by_id = self.structure = self.look = None  # what fill() shows

    # -- what a table offers (widgets.find_row, row_key, fit_columns, state.State.table) --

    def horizontalHeader(self):  # noqa: N802
        return self.header()

    def every_item(self):
        """Every row of the tree, top to bottom as shown (folded ones too)."""
        found = []

        def walk(item):
            found.append(item)
            for index in range(item.childCount()):
                walk(item.child(index))
        for index in range(self.topLevelItemCount()):
            walk(self.topLevelItem(index))
        return found

    def selected_in_order(self):
        """The rows selected, top to bottom as every_item() lists them (folded and hidden ones too): from the
        selection's ranges, not a walk over every row - 300 rows selected, each command that ended asked for them
        three times (the buttons), 5100 rows walked each time (performance round 0.2.92, app pages p2)."""
        model, found = self.model(), {}
        for part in self.selectionModel().selection():
            parent = part.parent()
            for row in range(part.top(), part.bottom() + 1):
                index = model.index(row, 0, parent)
                path, at = [], index
                while at.isValid():
                    path.append(at.row())
                    at = at.parent()
                key = tuple(reversed(path))
                if key not in found:
                    item = self.itemFromIndex(index)
                    if item is not None:
                        found[key] = item
        return [found[key] for key in sorted(found)]

    def start_items(self):
        return [item for item in self.every_item() if item.data(0, KIND_ROLE) == "start"]

    @property
    def row_keys(self):
        return [item.data(0, KEY_ROLE) for item in self.start_items()]

    def rowCount(self):  # noqa: N802
        return len(self.start_items())

    def item(self, row, column):
        items = self.start_items()
        if not (0 <= row < len(items) and 0 <= column < self.columnCount()):
            return None
        return Cell(items[row], column, row)

    def selectRow(self, row):  # noqa: N802
        """Select the ROW-th start row; the groups it is in open. Said by row_chosen (the page: its tab in front) -
        the page itself selects again with select_item."""
        items = self.start_items()
        if 0 <= row < len(items):
            self.select_item(items[row])
            self.row_chosen.emit()

    def select_item(self, item, open_groups=True):
        """Select ITEM; OPEN_GROUPS: the groups it is in open (shown)."""
        if open_groups and item.isHidden():
            self.hidden_chosen.emit()
        parent = item.parent()
        while open_groups and parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()
        flags = QItemSelectionModel.SelectionFlag
        scrolls = self.hasAutoScroll()
        self.setAutoScroll(open_groups)  # scrolling to it would open its groups too (QTreeView.scrollTo)
        try:
            self.setCurrentItem(item, 0, flags.ClearAndSelect | flags.Rows)
        finally:
            self.setAutoScroll(scrolls)

    def filter_rows(self, matches, reveal=False):
        """Show the start rows that MATCHES(item) accepts and hide the others (None: every row shown). A start stays
        when it matches or a start below it does (the way to that one), the parts below a start follow it, a host or
        group row stays while a start below it does. Nothing is read, only rows hidden or shown. REVEAL: what holds a
        matching start below it is opened (not remembered as opened by the human). The rows hidden now are not
        selected any more (signals blocked: the page says its selection changed). Returns (starts that match,
        starts)."""
        found, opened = [0, 0], []

        def walk(item, follows):
            kind = item.data(0, KIND_ROLE)
            kids = [item.child(index) for index in range(item.childCount())]
            if kind == "start":
                own = matches is None or bool(matches(item))
                found[0] += bool(own)
                found[1] += 1
                seen = [(kid, walk(kid, own)) for kid in kids]
                shown = own or any(value for _, value in seen)
                if reveal and any(value and kid.data(0, KIND_ROLE) == "start" for kid, value in seen):
                    opened.append(item)
            elif kind in ("host", "group"):
                inside = [walk(kid, False) for kid in kids]
                shown = matches is None or any(inside)
                if reveal and shown and kids and matches is not None:
                    opened.append(item)
            else:  # what belongs to a start follows it
                for kid in kids:
                    walk(kid, follows)
                shown = follows or matches is None
            if item.isHidden() == shown:
                item.setHidden(not shown)
            return shown
        self.setUpdatesEnabled(False)
        try:
            for index in range(self.topLevelItemCount()):
                walk(self.topLevelItem(index), True)
            self.blockSignals(True)
            try:
                for item in opened:
                    item.setExpanded(True)
                for item in self.selectedItems():
                    if item.isHidden():
                        item.setSelected(False)
                current = self.currentItem()
                if current is not None and current.isHidden():
                    self.setCurrentItem(None)
            finally:
                self.blockSignals(False)
        finally:
            self.setUpdatesEnabled(True)
        return found[0], found[1]

    def find_item(self, row_id):
        """The row of ROW_ID, or None: by fill()'s index of the rows it made (the page keeps a selection of 300 rows
        after a rebuild: each was a walk over every row - performance round 0.2.92, app pages p2), else by a walk."""
        if self.plan is not None and isinstance(self.items_by_id, dict):
            return self.items_by_id.get(row_id)
        return next((item for item in self.every_item() if item.data(0, ID_ROLE) == row_id), None)

    def selected_item(self):
        items = self.selectedItems()
        return items[0] if items else None

    # -- View › Fold all / Unfold all (MainWindow.fold_all) --

    def collapseAll(self):  # noqa: N802
        super().collapseAll()
        self.folded.emit(True)

    def expandAll(self):  # noqa: N802
        super().expandAll()
        self.folded.emit(False)

    # -- filling --

    def add_row(self, parent, row_id, kind, cells, key=None, color=None, tip=None, sort=None, bold=False, icon=None,
                expandable=False):
        """A row of CELLS below PARENT (None: at the top): ROW_ID (row_id()) keeps its selection and fold, KIND says
        what it is, KEY the start it is (or stands for). COLOR: a theme colour name; TIP: the first cell's tooltip;
        SORT: values to sort by, column by column (None: the text); ICON: a Board part kind whose icon the first cell
        shows; EXPANDABLE: it can be opened before it has rows below it (what runs for a start, read once opened)."""
        item = self.new_item(row_id, kind, cells, key, color, tip, sort, bold, icon, expandable)
        if parent is None:
            self.addTopLevelItem(item)
        else:
            parent.addChild(item)
        return item

    def new_item(self, row_id, kind, cells, key=None, color=None, tip=None, sort=None, bold=False, icon=None,
                 expandable=False):
        """add_row's row, in no tree yet."""
        item = TreeItem()
        self.set_cells(item, cells, color, tip, sort, bold, icon, expandable)
        item.setData(0, ID_ROLE, row_id)
        item.setData(0, KIND_ROLE, kind)
        item.setData(0, KEY_ROLE, key)
        return item

    def set_cells(self, item, cells, color=None, tip=None, sort=None, bold=False, icon=None, expandable=False,
                  columns=None):
        """The cells of ITEM (add_row's CELLS, COLOR, TIP, SORT, BOLD, ICON, EXPANDABLE); what an earlier call set and
        this one does not (a tooltip, a colour, bold) goes. COLUMNS: only those cells (update_cells: the others, the
        icon and the fold's indicator are as these fields say already)."""
        if columns is None:
            if icon:
                from .board_icons import icon as kind_icon
                item.setIcon(0, kind_icon(icon))
            policy = QTreeWidgetItem.ChildIndicatorPolicy
            item.setChildIndicatorPolicy(policy.ShowIndicator if expandable else
                                         policy.DontShowIndicatorWhenChildless)
        brush = QBrush(QColor(theme.color(color))) if color else None
        for column, value in enumerate(cells):
            if columns is not None and column not in columns:
                continue
            text = "" if value is None else str(value)
            item.setText(column, elide(text))
            item.setData(column, SORT_ROLE, sort[column] if sort and column < len(sort) and sort[column] is not None
                         else text.lower())
            if len(text) > CELL_LIMIT or column == self.stretch or (tip and column == 0):
                item.setToolTip(column, safe_tooltip(tip if tip and column == 0 else text))
            elif item.data(column, Qt.ItemDataRole.ToolTipRole):
                item.setData(column, Qt.ItemDataRole.ToolTipRole, None)
            if brush is not None:
                item.setForeground(column, brush)
            elif item.data(column, Qt.ItemDataRole.ForegroundRole) is not None:
                item.setData(column, Qt.ItemDataRole.ForegroundRole, None)
            if bold or item.data(column, Qt.ItemDataRole.FontRole) is not None:
                font = item.font(column)
                if font.bold() != bool(bold):
                    font.setBold(bool(bold))
                    item.setFont(column, font)

    def fill(self, plan, expanded):
        """The tree as PLAN says: [(parent row id or None, row id, kind, key, {cells, color, tip, sort, bold})], parents
        before their rows. When the tree holds these very rows already (the same ids under the same parents - what
        the polls mostly find), only the cells that changed are set, in place: no rows taken down and built again (a
        relayout and repaint of the whole tree every few seconds), selection, folds and scroll stay as they are.
        Returns the new items' groups [(item, its row id)] to open or close (EXPANDED(row id) says), or None when the
        rows were updated in place."""
        structure = [(parent, ident, kind, key) for parent, ident, kind, key, _ in plan]
        shown, items = self.plan, self.items_by_id
        if self.same_rows(plan):
            for _, ident, _, _, fields in plan:
                before = shown.get(ident)
                if before != fields:
                    self.update_cells(items[ident], before, fields)
            self.plan = {ident: fields for _, ident, _, _, fields in plan}
            return None
        groups = self.fill_tops(plan, structure, expanded)
        if groups is not None:
            return groups
        self.clear()
        items = {}
        for parent, ident, kind, key, fields in plan:
            items[ident] = self.add_row(items.get(parent), ident, kind, key=key, **fields)
        groups = [(items[ident], ident) for parent, ident, kind, _, _ in plan
                  if kind == "host" or items[ident].childCount()]
        for item, ident in groups:
            item.setExpanded(expanded(ident, item))
        self.structure, self.items_by_id, self.look = structure, items, _look()
        self.plan = {ident: fields for _, ident, _, _, fields in plan}
        return groups

    def fill_tops(self, plan, structure, expanded):
        """fill() when the tree holds PLAN's top rows (the hosts) in their order, in the order given (no column sorts
        it), and only some of them have other rows below (a host's answer with a new start there, a start of this
        machine that came): those are built again in their place, the others' cells set in place - each host's
        answer built every row of every host again (1500 starts here: 260 ms for a new start on a host; performance
        round 0.2.92, app pages p2). Every group is opened or closed as EXPANDED says and no row is current, as after
        a whole build. Returns fill()'s groups, or None when the whole tree is to be built."""
        if self.plan is None or self.look != _look() or self.header().sortIndicatorSection() >= 0:
            return None
        new, old = _tops(structure), _tops(self.structure)
        if new is None or old is None or [top for top, _, _ in new] != [top for top, _, _ in old]:
            return None
        shown, known, items, groups, built = self.plan, self.items_by_id, {}, [], []
        for (top, start, end), (_, was_start, was_end) in zip(new, old):
            if structure[start:end] == self.structure[was_start:was_end]:
                for _, ident, _, _, fields in plan[start:end]:
                    item = items[ident] = known[ident]
                    if shown.get(ident) != fields:
                        self.update_cells(item, shown.get(ident), fields)
                continue
            index = self.indexOfTopLevelItem(known[top])
            self.takeTopLevelItem(index)
            for parent, ident, kind, key, fields in plan[start:end]:  # (made outside the tree, then put in at once)
                item = items[ident] = self.new_item(ident, kind, key=key, **fields)
                if parent is not None:
                    items[parent].addChild(item)
            self.insertTopLevelItem(index, items[top])
            built.extend(ident for _, ident, _, _, _ in plan[start:end])
        for parent, ident, kind, _, _ in plan:
            if kind == "host" or items[ident].childCount():
                items[ident].setExpanded(expanded(ident, items[ident]))
        fresh = set(built)
        groups = [(items[ident], ident) for _, ident, kind, _, _ in plan
                  if ident in fresh and (kind == "host" or items[ident].childCount())]
        self.selectionModel().setCurrentIndex(QModelIndex(), QItemSelectionModel.SelectionFlag.NoUpdate)
        self.structure, self.items_by_id = structure, items
        self.plan = {ident: fields for _, ident, _, _, fields in plan}
        return groups

    def update_cells(self, item, before, fields):
        """ITEM, shown as BEFORE (fill's fields), as FIELDS say: when only some cells changed (a start's memory share,
        its state, "seen 12 s ago" - what the polls mostly find), those cells alone; else the whole row (set_cells):
        a row's twelve cells were set again for one that changed (performance round 0.2.92, app pages)."""
        cells, old = fields.get("cells") or [], (before or {}).get("cells") or []
        if not isinstance(before, dict) or len(cells) != len(old) or \
                any(before.get(name) != value for name, value in fields.items() if name not in ("cells", "sort")) or \
                any(name not in fields for name in before):
            self.set_cells(item, **fields)
            return
        sort, was = fields.get("sort") or [], before.get("sort") or []
        changed = {column for column in range(len(cells)) if cells[column] != old[column] or
                   (sort[column] if column < len(sort) else None) != (was[column] if column < len(was) else None)}
        if changed:
            self.set_cells(item, **fields, columns=changed)

    def same_rows(self, plan):
        """True when the tree shows PLAN's rows (ids, parents, order) in the colours of the theme in use."""
        return self.plan is not None and self.look == _look() and len(self.plan) == len(plan) and \
            self.structure == [(parent, ident, kind, key) for parent, ident, kind, key, _ in plan]

    def shows(self, plan):
        """True when the tree shows PLAN as it is: nothing to do."""
        return self.same_rows(plan) and self.plan == {ident: fields for _, ident, _, _, fields in plan}

    def clear(self):
        """(Every row goes: fill() builds them again.)"""
        self.plan = self.items_by_id = None
        super().clear()


def _tops(structure):
    """[(top row id, first, end)] of STRUCTURE (fill's [(parent, id, kind, key)], parents first): each top row with the
    rows below it, which follow it there; None when they do not (or an id is there twice). A row whose parent is not
    there before it is a top row, as fill() makes it."""
    found, top_of = [], {}
    for number, (parent, ident, _, _) in enumerate(structure):
        if ident in top_of:
            return None
        top = top_of[ident] = top_of[parent] if parent in top_of else ident
        if top == ident:
            if found:
                found[-1][2] = number
            found.append([ident, number, len(structure)])
        elif top != found[-1][0]:
            return None
    return [tuple(entry) for entry in found]


def _look():
    """The theme whose colours the cells were given."""
    return theme.current(), theme.is_dark()
