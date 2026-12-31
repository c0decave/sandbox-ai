"""The Board page: one sandbox as a node graph (Qt view of sandbox_ai_app/board.py).

Nodes are dragged, connected from an output port (right) to an input port (left), added from the palette and
removed with Delete; the inspector edits the selected node with fields built from the launcher's own options
(their kinds, choices and help texts; what the administrator's policy forbids is greyed out). Every change is
one step of undo/redo (whole snapshots of the model). Below the graph: the command line, the problems, the
security badges and the launcher's own verdict (a dry run in the background after each change). Apply
writes .sandbox-ai.json through the same review-and-trust step as the Board page; the layout is saved next
to it. Pure Python and Qt: nothing here needs Node.js or a browser engine.
"""
from __future__ import annotations

import contextlib
import functools
import html
import json
import os
import posixpath
import re
import time
import weakref

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QShortcut, QColor, QContextMenuEvent, QCursor, QDrag, QFont, QFontMetrics, QFontMetricsF, QKeySequence, QPainter, QPainterPath,
    QPainterPathStroker, QPen, QPixmap, QPolygonF, QTextLayout, QTextOption, QTransform, QUndoCommand, QUndoGroup,
    QUndoStack, QAction,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGraphicsEllipseItem,
    QGroupBox,
    QGraphicsItem, QGraphicsPathItem, QGraphicsRectItem, QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsView,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QPushButton,
    QScrollArea, QSizePolicy, QSplitter, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTableWidget, QTableWidgetItem,
    QToolButton, QToolTip, QVBoxLayout, QWidget,
)

from . import l10n
from . import said_fix
from .part_loader import run_part
from . import applog, backend, board as B, board_icons, remote_chooser as RC, remote_folders as RF, widgets
from .prerequisites import Prerequisites, busy_now, llm_of_start
from .session_start import SessionStart, TeamStart, TunnelEnd
from .board_agents_live import BoardAgentsLive, wanted as agents_wanted
from .board_live_parts import BoardLiveParts
from .board_active import BoardActive
from .board_problems import BoardProblems
from .board_policy import BoardPolicy
from . import help_view, labels as OL, project_trust as PT, rules_tools, tables, theme, unlock_offer
from .files import error_words, printable, printable_text
from .host_choice import on_host
from .name_fields import NameButton, NameField, add_line
from .copying import copy_entries
from .i18n import N_, tr
from .short_notices import short_notice
from . import mcp_fields as MF
from . import list_fields as LF
from . import device_picker as DP
from .widgets import (
    MONO, AsyncCommand, ElidedLabel, MoreHeader, StartControls, ask_first, background, choose, confirm, disclosure,
    explanation, fill, flow, inform, plain_label, safe_tooltip, set_enabled, table as tables_table, warn,
)

NF_OPTIONS = ("--secret-env", "--api-key", "--git-token-secret")  # their lines name a secret (name_fields)
# Options whose value names something the host has (name_fields' kinds): an editable list of those, any other typed.
VALUE_NAMES = {"--vpn": "vpn", "--image-variant": "variant", "--image": "agent_image", "--llm": "llm"}
# Parts whose properties end in options that seldom need to be set: the options after this one are folded under "More
# options" (open or folded per kind while the app runs: BoardPage.more_open). The agent: after its questions option
# (--dangerously-skip-permissions, "Agent without approval prompts"); the network: its Podman network and fixed
# addresses; the engine: Podman's address, the agent's executable and the OCI runtime. (The Bridge part folds its
# limits after "Ask you about": bridge_rows.)
MORE_AFTER = {"agent": "--dangerously-skip-permissions", "network": "--egress-all-allow",
              "engine": "--nested-containers"}
# Parts whose list options are ONE field (list_fields.ListFields, user 2026-11-19): a drop-down of the kinds of value,
# Add, what was added as chips grouped by kind - a kind without values takes no room (they were as many boxes of
# their own, mostly empty). Each option keeps its key and its launcher option: a board saves and starts as before.
# (Title of the row, the options in it.) The agents' "features turned on again" (--hermes-enable ...): only the
# board's agent's is offered; another agent's values are shown, to be removed.
LIST_GROUPS = {
    "network": (N_("Hosts, addresses, name servers"), ("--allow-host", "--allow-domain", "--allow-shared-wildcard",
                                                    "--allow", "--allow-tcp", "--allow-udp", "--allow-host-port",
                                                    "--nameserver")),
    "agent": (N_("Variables, keys, features"), ("--env", "--secret-env", "--api-key", "--hermes-enable", "--qwen-enable",
                                             "--goose-enable", "--openhands-enable", "--nanobot-enable",
                                             "--letta-enable", "--opencode2-enable", "--pi-enable",
                                             "--omp-enable", "--vibe-enable", "--zcode-enable")),
    "git": (N_("Push tokens"), ("--git-token-env", "--git-token-file", "--git-token-secret")),
    "proxy": ("", ("--no-inspect",)),  # (one kind: its own label names the row)
    "vpn": ("", ("--vpn-bypass-tcp",)),
    "devices": ("", ("--device",)),
    "toolchains": ("", ("--toolchain",)),
}
# What a suggestion of a secret's name becomes in each of these (name_fields.add_line): HOST to be typed over.
SECRET_SUGGESTIONS = {"--secret-env": "{name}", "--api-key": "HOST={name}", "--git-token-secret": "https://HOST={name}"}
FLAG_MENTION = re.compile(r"--[a-z0-9][a-z0-9-]*")


def can_step(button, why, tip, can):
    """Undo or Redo BUTTON as it CAN step: greyed with WHY, else TIP (dead-end audit r5 S14: never greyed mute)."""
    button.setEnabled(bool(can))
    button.setToolTip(safe_tooltip(tip if can else why))


def hidden_by_itself(widget):
    """WIDGET was hidden on purpose (setVisible(False)), not merely not shown yet (a row just added)."""
    return widget.isHidden() and widget.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide)


def alive(widget):
    """Whether WIDGET's C++ object still exists (a late result must not touch a deleted one)."""
    try:
        from shiboken6 import isValid
        return isValid(widget)
    except ImportError:  # pragma: no cover - PySide6 always has it
        return True

LOCAL = "local"  # this machine, as `sandbox-ai hosts` names it


def remote_run_for(found, path):
    """The name of the running start of another host (FOUND: its host_instances) whose workspace is PATH, or None."""
    wanted = str(path or "").rstrip("/")
    return next((i.name for i in found or [] if wanted and i.state == "running" and i.kind in ("run", "session")
                 and str(i.project or "").rstrip("/") == wanted), None)
OTHER_IMAGE = "\x00other"  # the image drop-down's "Other…" (no image's name: a name is typed in then)
ADD_IMAGE = "\x00add"  # the image drop-down's "Add a service image (Images page)…"
REMOTE_CHECK_DELAY = 2000  # ms after an edit before another host's launcher checks the board (a dry run over SSH)
MORE_FOCUS_KEPT = 1.5  # s a finding's jump into More options keeps the keyboard there across the inspector being made anew
HOST_RETRY = 60  # seconds before another host's launcher options are asked for again after a failed read
MCP_KEEP = 30  # seconds another host's MCP servers (and catalog entries) are offered before they are read again


class OpeningCombo(QComboBox):
    """A combo box that says when its list is opened (opening): its entries are read again then; and when it is
    closed again (closed) - however it closes: a choice, Escape, a click elsewhere."""
    opening = Signal()
    closed = Signal()

    def showPopup(self):  # noqa: N802
        self.opening.emit()
        super().showPopup()
        popup = self.view().window()
        if popup is not self.window() and not getattr(self, "watching_popup", False):
            popup.installEventFilter(self)
            self.watching_popup = True

    def popup_open(self):
        return self.view().isVisible()

    def eventFilter(self, watched, event):  # noqa: N802
        if event.type() == QEvent.Type.Hide and watched is self.view().window():
            self.closed.emit()
        return super().eventFilter(watched, event)


HISTORY_STEPS = 20  # steps of Undo kept per project in the state file (with its draft)
# Steps of Undo per project in this run (each holds the board before and after it, some KB): without a limit a day of
# work on a board grew the app by megabytes, for good.
UNDO_LIMIT = 500
BOARDS_BUDGET = 1 << 20  # characters of the state file for the boards of every project (within_budget)


def history_of(stack):
    """{"steps": [{"text", "before", "after"}], "index"}: the last HISTORY_STEPS steps of Undo of STACK (those that
    can be redone too) and where it stands among them; None when there are none. The states are copies, scrubbed
    like a draft."""
    # Only the last steps are copied: this runs at every write of the state (each change of the board), and copying
    # every step of the stack made each write take longer with every change (a third of a second after 10000).
    # A Change folder is a step too (R2-18: it was not, and a draft whose last 20 steps held one came back without
    # its Undo): with both folders and the trust bookkeeping of each (folder_trust) - after a restart Undo onto a
    # folder whose project file nobody trusted, or one changed meanwhile, leaves the board not trusted there.
    first = max(0, stack.count() - HISTORY_STEPS)
    kept = []
    for index in range(first, stack.count()):
        command = stack.command(index)
        if not isinstance(command, (Snapshot, FolderChange, HostFolderChange)):
            return None
        step = {"text": command.text(), "before": scrub_board(json.loads(json.dumps(command.before_state()))),
                "after": scrub_board(json.loads(json.dumps(command.after_state())))}
        if isinstance(command, FolderChange):
            step.update({"kind": "folder", "before_dir": None if command.before is None else str(command.before),
                         "after_dir": None if command.after is None else str(command.after),
                         "trust": {key: record for key, record in ((key, folder_trust(command, key)) for key in
                                                                   {command.page.key_of(command.before),
                                                                    command.page.key_of(command.after)} if key)}})
        elif isinstance(command, HostFolderChange):
            step.update({"kind": "host-folder",
                         "before_remote": [str(v) for v in command.before] if command.before else None,
                         "after_remote": [str(v) for v in command.after] if command.after else None})
        kept.append(step)
    if not kept:
        return None
    return {"steps": kept, "index": max(0, stack.index() - first)}


def folder_trust(command, key):
    """{"untrusted", "source"}: what the board's page knows of the project file of the folder KEY (a step of Change
    folder's) - the path of one nobody trusted, and the version the board was read from (BoardPage.sources); what
    the step itself brought from the state file while the page has not looked at that folder in this run."""
    page = command.page
    if key in page.sources or key in page.untrusted:
        untrusted, source = page.untrusted.get(key), page.sources.get(key)
        return {"untrusted": str(untrusted) if untrusted else None, "source": dict(source) if source else None}
    record = (command.trust or {}).get(key)
    return dict(record) if isinstance(record, dict) else {"untrusted": None, "source": None}


def within_budget(boards, shown=None, budget=None):
    """BOARDS (keep_boards' entries, changed in place) within BOARDS_BUDGET characters of the state file: the steps of
    Undo kept with the drafts go first - the largest first, the board SHOWN last; the drafts themselves (what was not
    applied) and the views stay. Kept without a bound, the drafts of a few dozen projects (those not opened for months
    too) made the state file larger than state.LIMIT: the next start read none of it, and every draft was lost."""
    budget = BOARDS_BUDGET if budget is None else budget
    sizes = {key: len(json.dumps(entry, separators=(",", ":"))) for key, entry in boards.items()}
    total = sum(sizes.values())
    if total <= budget:
        return boards
    histories = sorted((key for key, entry in boards.items() if isinstance(entry, dict) and "history" in entry),
                       key=lambda key: (key == shown, -sizes[key]))
    for key in histories:
        history = boards[key].pop("history")
        total -= len(json.dumps(history, separators=(",", ":")))
        if total <= budget:
            break
    return boards


def scrub_board(state):
    """A board's state to keep in the state file: agent arguments that may be secrets left out."""
    import shlex
    from .state import scrub_arguments
    for node in state.get("nodes", []):
        props = node.get("props", {})
        if isinstance(props.get("arguments"), str):
            try:
                props["arguments"] = shlex.join(scrub_arguments(shlex.split(props["arguments"])))
            except ValueError:
                props["arguments"] = ""
    return state


def scrub_values(props):
    """A part's settings without the values that look like a credential themselves (state.looks_secret): for the
    clipboard, which other programs read."""
    from .state import looks_secret
    if isinstance(props, dict):
        return {key: scrub_values(value) for key, value in props.items() if not (isinstance(value, str)
                                                                                  and looks_secret(value))}
    if isinstance(props, list):
        return [scrub_values(value) for value in props if not (isinstance(value, str) and looks_secret(value))]
    return props


def same_folder(a, b):
    if not a or not b:
        return False
    return os.path.realpath(os.path.expanduser(str(a))) == os.path.realpath(os.path.expanduser(str(b)))


def without_llm_via(options):
    """OPTIONS without --llm-via PORT (--llm-via=PORT): the port of a tunnel that is closed."""
    kept, skip = [], False
    for word in options:
        if skip:
            skip = False
        elif word == "--llm-via":
            skip = True
        elif not word.startswith("--llm-via="):
            kept.append(word)
    return kept


NODE_W, NODE_H, PORT_R = 210.0, 66.0, 6.0  # NODE_H: the least height; a node with more text grows (NodeItem)
HEADER_H = 26.0  # the title band of a node (a title of two lines makes it taller)
CLOSE_SIZE = 16.0  # the [x] of a node that may be removed
NODE_PAD = 10.0  # the text's margin inside a node
ICON_ROOM = board_icons.SIZE + board_icons.GAP  # the kind's icon before the title (board_icons)
TEXT_LINES, TITLE_LINES = 3, 2  # a node shows at most 3 lines of text, at most 2 of them for its title


def wrapped(text, font, width, lines):
    """TEXT broken into at most LINES lines no wider than WIDTH in FONT (anywhere in a word too long for a line, a
    path); the last one ends in "…" when more is left. [] for no text."""
    text = " ".join(str(text).split())
    if not text or lines < 1:
        return []
    layout = QTextLayout(text, font)
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    layout.setTextOption(option)
    layout.beginLayout()
    starts = []
    while True:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width)
        starts.append((line.textStart(), line.textLength()))
    layout.endLayout()
    metrics = QFontMetricsF(font)
    shown = [metrics.elidedText(text[start:start + length].strip(), Qt.TextElideMode.ElideRight, width)
             for start, length in starts[:lines]]
    if len(starts) > lines:  # the rest does not fit: the last line shown ends in "…"
        rest = text[starts[lines - 1][0]:].strip()
        shown[-1] = metrics.elidedText(rest, Qt.TextElideMode.ElideRight, width)
        if not shown[-1].endswith("…"):
            shown[-1] = metrics.elidedText(rest + " …", Qt.TextElideMode.ElideRight, width)
    return shown
def wrapped_title(text, font, width, lines):
    """A node's title in at most LINES lines (wrapped()); a title naming a path ("Project folder: /a/b/c") that does
    not fit keeps the path's end - the folder's own name - and is cut in the middle: "Project folder:" over
    "/a/…/b/c" (design review 0.1.95: the end was cut, and the folder's name was never shown) - in a theme's large
    font too, whose "Project folder:" does not fit its line: "Project fol…" over "/a/…/c"."""
    shown = wrapped(text, font, width, lines)
    head, colon, path = str(text).partition(": ")
    if not colon or not path.startswith(("/", "~")) or lines < 2 or not shown or not shown[-1].endswith("…"):
        return shown
    first = wrapped(head + ":", font, width, 1)
    if not first:
        return shown
    # (a label too long for its line in a large font, fallout's: cut itself - the folder's name matters more)
    return [first[0], elided_path(" ".join(path.split()), font, width)]


def elided_path(path, font, width):
    """PATH cut in the middle to WIDTH in FONT, its last part - the folder's own name with its "/" - kept whole when
    it fits: "/tmp/py…/project", not "/tmp/py…project" (Qt's middle cut halves the room, and in a wide font, a
    monospace theme's, the half was too short for the name)."""
    metrics = QFontMetricsF(font)
    middle = metrics.elidedText(path, Qt.TextElideMode.ElideMiddle, width)
    cut = path.rstrip("/").rfind("/")
    name = path[cut:] if cut > 0 else ""
    if not name or middle == path or middle.endswith(name):
        return middle
    room = width - metrics.horizontalAdvance(name)
    while room > metrics.horizontalAdvance("…"):
        start = metrics.elidedText(path[:cut], Qt.TextElideMode.ElideRight, room)
        if start.endswith("…") and metrics.horizontalAdvance(start + name) <= width:
            return start + name
        room -= 1  # (kerning: the two parts together a pixel wider than each alone)
    return middle


MIME_PART = "application/x-sandbox-ai-part"  # a part dragged from the palette: its kind
MIME_PARTS = "application/x-sandbox-ai-parts"  # parts copied (Copy, Cut): their kinds, settings and connections
PARTS_FORMAT = "sandbox-ai-board-parts"  # the same as JSON text, for a clipboard that keeps only text
CLIP_LIMIT = 256 * 1024  # bytes of copied parts read back at most (the clipboard may hold anything)



# The launcher's refusal of a model server in the local network behind Tor names the option that lets it in.
BYPASS_OFFER = re.compile(r"--vpn-bypass-tcp ((?:\d{1,3}\.){3}\d{1,3}:\d{1,5})")
# The ways out of a launcher's refusal (its fixes, backend.Refusal) shown as buttons under the board, at most these.
WAY_BUTTONS = 3
# The app's own words for the ways it knows (the launcher's fix ids); any other way keeps the launcher's title.
WAY_LABELS = {
    "option:without-real-dns": N_("Start without real DNS"),
    "option:address-by-name-verified": N_("Open names their connection proves"),
    "option:hosts-by-name": N_("Release the hosts one by one…"),
}
WAY_TIPS = {
    "option:without-real-dns": N_("Takes --dns and --nameserver off the Network part: names below the domain are then "
                                  "opened as the sandbox's own resolver answers them"),
    "option:address-by-name-verified": N_("Sets address by name to verified (Connection proxy part): an address "
                                          "nobody released opens for a name below the domain when the connection "
                                          "proves that name - its certificate, or this host's own lookup"),
    "option:hosts-by-name": N_("Shows the Network part's host field: name each host you need (api.example.com) "
                               "instead of the whole domain"),
}


def way_label(way):
    """The button's text of the way out WAY (a fix of backend.Refusal)."""
    known = WAY_LABELS.get(way.get("id"))
    return tr(known) if known else printable(way.get("title") or way.get("id") or "")[:60]


def way_tip(way):
    """What the way out WAY does, in the app's words where it knows it, else the launcher's (with its security)."""
    known = WAY_TIPS.get(way.get("id"))
    if known:
        return tr(known)
    return printable(" - ".join(part for part in (way.get("text") or way.get("title"), way.get("security")) if part))


class Snapshot(QUndoCommand):
    """One change of the board: the state before and after it (redo restores after, undo before). GESTURE (a number,
    BoardPage.take_start): the steps of one gesture - a value typed letter by letter into a field or the command line
    of the Expert view - are one step of Undo (Qt merges a step into the one before it with the same id)."""

    def __init__(self, page, text, before, after, gesture=-1):
        super().__init__(text)
        self.page, self.before, self.after, self.gesture = page, before, after, gesture

    def id(self):
        return self.gesture

    def mergeWith(self, other):  # noqa: N802
        if not isinstance(other, Snapshot) or other.gesture != self.gesture or self.gesture == -1:
            return False
        self.after = other.after
        return True

    def before_state(self):
        return self.before

    def after_state(self):
        return self.after

    def redo(self):
        self.page.restore(self.after)

    def undo(self):
        self.page.restore(self.before)


class FolderChange(QUndoCommand):
    """Change folder…: the board's project folder from BEFORE to AFTER (its main workspace part with it: the states
    BOARD_BEFORE and BOARD_AFTER) as one undo step. TRUST ({folder key: folder_trust's record}): the trust
    bookkeeping of a step that came back from the state file - looked at again when the board moves onto that folder
    (BoardPage.take_trust). While the page puts its steps back (history_restoring) only the board changes."""

    def __init__(self, page, text, before, after, board_before, board_after, trust=None):
        super().__init__(text)
        self.page, self.before, self.after = page, before, after
        self.board_before, self.board_after = board_before, board_after
        self.trust = trust

    def before_state(self):
        return self.board_before

    def after_state(self):
        return self.board_after

    def redo(self):
        if self.page.history_restoring:
            self.page.restore(self.board_after)
            return
        self.page.move_to_folder(self.after, self.board_after, self)

    def undo(self):
        if self.page.history_restoring:
            self.page.restore(self.board_before)
            return
        self.page.move_to_folder(self.before, self.board_before, self)


class HostFolderChange(QUndoCommand):
    """Change folder… with another host chosen: the board's folder there from BEFORE to AFTER ((host, folder) each:
    BoardPage.remote_project) and its main workspace part with it (the states BOARD_BEFORE and BOARD_AFTER), as one
    undo step. Nothing of this machine changes."""

    def __init__(self, page, text, before, after, board_before, board_after):
        super().__init__(text)
        self.page, self.before, self.after = page, before, after
        self.board_before, self.board_after = board_before, board_after

    def before_state(self):
        return self.board_before

    def after_state(self):
        return self.board_after

    def redo(self):
        if self.page.history_restoring:
            self.page.restore(self.board_after)
            return
        self.page.move_to_host_folder(self.after, self.board_after)

    def undo(self):
        if self.page.history_restoring:
            self.page.restore(self.board_before)
            return
        self.page.move_to_host_folder(self.before, self.board_before)


class PortItem(QGraphicsEllipseItem):
    def __init__(self, parent, side):
        super().__init__(-PORT_R, -PORT_R, 2 * PORT_R, 2 * PORT_R, parent)
        self.side = side
        self.setPos(0.0 if side == "in" else NODE_W, NODE_H / 2)
        self.setBrush(QBrush(QColor(theme.colors()["accent"])))
        self.setPen(QPen(Qt.PenStyle.NoPen))
        self.setToolTip(safe_tooltip(tr("Drag from here to an input port to connect") if side == "out" else ""))
        self.setZValue(2)

    @property
    def node_id(self):
        return self.parentItem().node_id


class NodeHelpMark(QGraphicsItem):
    """The (?) in a node's title band: a click explains the part's kind."""

    def __init__(self, parent, kind):
        super().__init__(parent)
        self.kind, self.hovered = kind, False
        self.setPos(NODE_W - help_view.SIZE - 6, (HEADER_H - help_view.SIZE) / 2)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tr("What is this? {title}", title=tr(B.KINDS[kind].title)))
        self.setZValue(3)
        self.setVisible(help_view.buttons_shown())  # the setting help_buttons

    def boundingRect(self):  # noqa: N802
        return QRectF(0, 0, help_view.SIZE, help_view.SIZE)

    def paint(self, painter, option, widget=None):
        painter.drawPixmap(0, 0, help_view.mark_pixmap(help_view.SIZE, self.hovered))  # (drawn once, kept)

    def hoverEnterEvent(self, event):  # noqa: N802
        self.hovered = True
        self.update()

    def hoverLeaveEvent(self, event):  # noqa: N802
        self.hovered = False
        self.update()

    def mousePressEvent(self, event):  # noqa: N802
        event.accept()  # not a move of the node

    def mouseReleaseEvent(self, event):  # noqa: N802
        event.accept()
        self.explain(event.screenPos())

    def explain(self, point=None):
        views = self.scene().views() if self.scene() is not None else []
        owner = views[0] if views else None
        if point is None and owner is not None:
            point = owner.viewport().mapToGlobal(owner.mapFromScene(self.sceneBoundingRect().bottomLeft()))
        return help_view.show_tip(f"kind.{self.kind}", owner, point or QPoint(0, 0))


class NodeCloseMark(QGraphicsItem):
    """The [x] at a node's top right corner (parts that may be removed): a click asks first (unless the setting
    board_confirm_remove is off), then removes the part (one step of Undo)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.hovered = False
        self.setPos(NODE_W - CLOSE_SIZE - 5, (HEADER_H - CLOSE_SIZE) / 2)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tr("Remove this part"))
        self.setZValue(3)

    def boundingRect(self):  # noqa: N802
        return QRectF(0, 0, CLOSE_SIZE, CLOSE_SIZE)

    def paint(self, painter, option, widget=None):
        colors = theme.colors()
        rect = self.boundingRect()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bad = QColor(theme.color("bad"))
        painter.setPen(QPen(bad if self.hovered else QColor(colors["secondary"]), 1.3))
        painter.setBrush(bad if self.hovered else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect.adjusted(1.0, 1.0, -1.0, -1.0), 3.0, 3.0)
        cross = QPen(QColor(colors.get("accent_text", "#ffffff")) if self.hovered else QColor(colors["secondary"]), 1.6)
        cross.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(cross)
        inset = 5.0
        painter.drawLine(QPointF(inset, inset), QPointF(CLOSE_SIZE - inset, CLOSE_SIZE - inset))
        painter.drawLine(QPointF(CLOSE_SIZE - inset, inset), QPointF(inset, CLOSE_SIZE - inset))
        painter.restore()

    def hoverEnterEvent(self, event):  # noqa: N802
        self.hovered = True
        self.update()

    def hoverLeaveEvent(self, event):  # noqa: N802
        self.hovered = False
        self.update()

    def mousePressEvent(self, event):  # noqa: N802
        event.accept()  # not a move or a selection of the node

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        event.accept()  # not the node's properties

    def mouseReleaseEvent(self, event):  # noqa: N802
        event.accept()
        node = self.parentItem()
        if node is not None and self.boundingRect().contains(event.pos()):
            widgets.single_shot(0, node.page, lambda node_id=node.node_id, page=node.page: page.ask_remove(node_id))


class NodeItem(QGraphicsRectItem):
    """A part on the board: its kind's icon and its title in the title band and what it sets below, wrapped to the
    node's width in at most TEXT_LINES lines (the node grows for them, the last one shown ends in "…" when more is
    left); the whole text is in its tooltip and in the inspector. The text is painted as plain text (paths and names
    may be the agent's), never outside the node."""

    def __init__(self, page, node):
        super().__init__(0.0, 0.0, NODE_W, NODE_H)
        self.page, self.node_id, self.kind = page, node.id, node.kind
        self.hint = None  # while a connection is dragged: "target" (it can take it) or "hover" (it would)
        self.titles, self.details, self.header_h = [], [], HEADER_H  # the lines shown, the title band's height
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
                      | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setBrush(QBrush(QColor(theme.colors()["node"])))
        self.title_font = QFont()
        self.title_font.setBold(True)
        self.detail_font = QFont()
        has_in, has_out = B.ports(node.kind)
        self.inport = PortItem(self, "in") if has_in else None
        self.outport = PortItem(self, "out") if has_out else None
        self.help_mark = NodeHelpMark(self, node.kind)
        removable = not B.KINDS[node.kind].required
        self.close_mark = NodeCloseMark(self) if removable else None
        if removable:  # the (?) moves left of the [x]
            self.help_mark.setPos(NODE_W - CLOSE_SIZE - help_view.SIZE - 9, (HEADER_H - help_view.SIZE) / 2)
        self.setPos(node.x, node.y)
        self.update_from(node, None, True)

    def update_from(self, node, level, included, why=(), agent=None, access=None):
        """The node's texts, the colour of its worst problem and whether it counts; nothing is done again when none
        of them changed (every step of the board updates every node). WHY: its problems' texts - a part outlined in
        red says why on it (its first error) and in its tooltip (all of them)."""
        color = {"error": theme.color("bad"), "warning": theme.color("warn")}.get(level, theme.colors()["border"])
        detail = summary(node, agent, access)
        if node.kind == "llm" and hasattr(self.page, "profile_badge"):
            badge = self.page.profile_badge()  # the model profile of its model in the board's agent
            detail = " · ".join(filter(None, [detail, badge]))
        if hasattr(self.page, "live_agents_badge"):  # what of it runs in the start of the project now
            detail = " · ".join(filter(None, [self.page.live_agents_badge(node), detail]))
        if why:
            detail = ("✘ " if level == "error" else "! ") + why[0]
        help_text = "\n".join([*(f"- {text}" for text in why), *([""] if why else []), tr(B.KINDS[node.kind].help)])
        shown = (node.title(), detail, help_text, color, bool(level), bool(included))
        if shown == getattr(self, "shown", None):
            return
        self.shown = shown
        self.set_text(*shown[:3])
        self.setPen(QPen(QColor(color), 2.5 if level else 1.2))
        self.setOpacity(1.0 if included else 0.45)

    def set_text(self, title, detail, help_text=""):
        """The lines of TITLE (beside the (?)) and DETAIL in the node, its height for them, the ports at its middle
        and the edges after them; the whole text in the tooltip."""
        title_lines = QFontMetricsF(self.title_font).lineSpacing()
        detail_lines = QFontMetricsF(self.detail_font).lineSpacing()
        room = NODE_W - 2 * NODE_PAD - ICON_ROOM - help_view.SIZE - 6 - \
            (CLOSE_SIZE + 4 if getattr(self, "close_mark", None) else 0)
        self.titles = wrapped_title(title, self.title_font, room, TITLE_LINES)
        self.details = wrapped(detail, self.detail_font, NODE_W - 2 * NODE_PAD, TEXT_LINES - max(1, len(self.titles)))
        self.header_h = max(HEADER_H, 10.0 + len(self.titles) * title_lines)
        height = max(NODE_H, self.header_h + 9.0 + len(self.details) * detail_lines + 9.0)
        if height != self.rect().height():
            self.setRect(0.0, 0.0, NODE_W, height)
            for port in (self.inport, self.outport):
                if port is not None:
                    port.setPos(port.pos().x(), height / 2)
            for edge in getattr(self.page, "edges", []):
                if self in (edge.source, edge.target):
                    edge.update_path()
        whole = "\n".join(" ".join(str(text).split()) for text in (title, detail) if str(text).strip())
        self.setToolTip(safe_tooltip("\n\n".join(text for text in (whole, help_text) if text)))
        self.update()

    def set_hint(self, hint):
        if hint != self.hint:
            self.hint = hint
            self.update()

    def itemChange(self, change, value):  # noqa: N802
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.page.node_moved(self)
        return super().itemChange(change, value)

    def paint(self, painter, option, widget=None):
        """A card: rounded as the theme's controls (square in the retro themes), a soft shadow in the modern
        ones, a title band, the outline in the colour of its worst problem, the accent when selected; while a
        connection is dragged, a dashed accent frame around each node that can take it (solid under the
        pointer)."""
        data = theme.data()
        colors, radius = data["colors"], float(min(data["radius"], 12))
        rect = self.rect()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if radius and not data.get("bevel"):
            shadow = QColor("#000000")
            shadow.setAlpha(70 if data["dark"] else 28)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(shadow)
            painter.drawRoundedRect(rect.translated(0, 3), radius, radius)
        body = QPainterPath()
        body.addRoundedRect(rect, radius, radius)
        painter.fillPath(body, self.brush())
        header = QPainterPath()
        header.addRect(QRectF(rect.left(), rect.top(), rect.width(), self.header_h))
        painter.fillPath(header.intersected(body), QColor(colors["node_header"]))
        pen = QPen(self.pen())
        if self.isSelected():
            pen = QPen(QColor(colors["accent"]), max(2.5, pen.widthF()))
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(body)
        self.paint_text(painter, body, colors)
        if data.get("bevel"):  # Windows 3.11: a raised frame inside the black outline
            painter.setPen(QPen(QColor(colors.get("light_edge", "#ffffff")), 1.0))
            painter.drawLine(QPointF(rect.left() + 2, rect.bottom() - 2), QPointF(rect.left() + 2,
                                                                                  rect.top() + self.header_h))
            painter.setPen(QPen(QColor(colors.get("dark_edge", "#808080")), 1.0))
            painter.drawLine(QPointF(rect.left() + 2, rect.bottom() - 2), QPointF(rect.right() - 2, rect.bottom() - 2))
        if self.hint:
            frame = QPainterPath()
            frame.addRoundedRect(rect.adjusted(-5, -5, 5, 5), radius + 4, radius + 4)
            painter.setPen(QPen(QColor(colors["accent"]), 3.0 if self.hint == "hover" else 1.6,
                                Qt.PenStyle.SolidLine if self.hint == "hover" else Qt.PenStyle.DashLine))
            painter.drawPath(frame)

    def paint_text(self, painter, body, colors):
        """The kind's icon (beside the title's first line, in the title's colour, from board_icons' cache), the
        title's lines after it and the detail's lines below (wrapped by set_text), clipped to the node's shape."""
        painter.save()
        painter.setClipPath(body)
        rect = self.rect()
        title_color = colors.get("node_title", colors["text"])
        title_metrics = QFontMetricsF(self.title_font)
        board_icons.paint(painter, self.kind, QPointF(rect.left() + NODE_PAD, rect.top() + 5.0 + max(
            0.0, (title_metrics.lineSpacing() - board_icons.SIZE) / 2)), board_icons.SIZE, title_color)
        for font, color, lines, x, y in (
                (self.title_font, title_color, self.titles, NODE_PAD + ICON_ROOM, rect.top() + 5.0),
                (self.detail_font, colors["secondary"], self.details, NODE_PAD, rect.top() + self.header_h + 9.0)):
            metrics = QFontMetricsF(font)
            painter.setFont(font)
            painter.setPen(QColor(color))
            for line in lines:
                painter.drawText(QPointF(rect.left() + x, y + metrics.ascent()), line)
                y += metrics.lineSpacing()
        painter.restore()


class EdgeItem(QGraphicsPathItem):
    def __init__(self, source, target, removable):
        super().__init__()
        self.source, self.target = source, target
        self.setZValue(-1)
        self.setPen(QPen(QColor(theme.colors()["secondary"]), 2.0))
        if removable:  # the edges that decide whether a workspace, mount or MCP server counts
            self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
            self.setToolTip(tr("Select and press Delete to disconnect"))
        self.update_path()

    def near(self, point):
        """Whether the scene point POINT is on the line (its shape is the area under the curve too)."""
        stroker = QPainterPathStroker()
        stroker.setWidth(10.0)
        return stroker.createStroke(self.path()).contains(self.mapFromScene(point))

    def update_path(self):
        start = self.source.outport.scenePos() if self.source.outport else self.source.sceneBoundingRect().center()
        end = self.target.inport.scenePos() if self.target.inport else self.target.sceneBoundingRect().center()
        self.setPath(curve(start, end))


def curve(start, end):
    """The bent line of an edge from START (an output port) to END (an input port)."""
    path = QPainterPath(start)
    bend = max(60.0, abs(end.x() - start.x()) / 2)
    path.cubicTo(QPointF(start.x() + bend, start.y()), QPointF(end.x() - bend, end.y()), end)
    return path


class KindIcon(QGraphicsItem):
    """A kind's icon on the canvas (board_icons: drawn from its cache, sharp at any zoom); decoration only."""

    def __init__(self, kind, color, parent=None):
        super().__init__(parent)
        self.kind, self.color = kind, color
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def boundingRect(self):  # noqa: N802
        return QRectF(0, 0, board_icons.SIZE, board_icons.SIZE)

    def paint(self, painter, option, widget=None):
        board_icons.paint(painter, self.kind, QPointF(0, 0), board_icons.SIZE, self.color)


class DropGhost(QGraphicsPathItem):
    """Where a dragged part or folder will land: a dashed card in the accent colour (the danger colour when the
    board cannot take it), snapped to the grid, with what a drop does - for a part, after its kind's icon."""

    def __init__(self, label, refused=False, kind=None):
        super().__init__()
        colors = theme.colors()
        color = QColor(colors["danger"] if refused else colors["accent"])
        radius = float(min(theme.data()["radius"], 12))
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, NODE_W, NODE_H), radius, radius)
        self.setPath(path)
        self.setPen(QPen(color, 2.0, Qt.PenStyle.DashLine))
        fill = QColor(color)
        fill.setAlpha(40)
        self.setBrush(QBrush(fill))
        self.setZValue(10)
        self.refused = refused
        self.label = QGraphicsSimpleTextItem(elide(label, 30 if kind is None else 27), self)
        self.label.setBrush(QBrush(QColor(colors["text"])))
        font = QFont()
        font.setBold(True)
        self.label.setFont(font)
        self.icon = KindIcon(kind, colors["text"], self) if kind is not None else None
        if self.icon is not None:
            self.icon.setPos(10.0, (NODE_H - board_icons.SIZE) / 2)
        self.label.setPos(10.0 + (ICON_ROOM if self.icon is not None else 0.0),
                          (NODE_H - self.label.boundingRect().height()) / 2)

    def move_to(self, point, grid):
        self.setPos(B.snap(point.x() - NODE_W / 2, grid), B.snap(point.y() - NODE_H / 2, grid))


class BoardScene(QGraphicsScene):
    """Connecting by dragging from an output port onto a node that can take it (its input port or anywhere on it;
    the nodes that can are framed while dragging, Esc cancels); one undo step per move (snapshot at the left
    button's press: only the left button selects and moves nodes, BoardView keeps the others for itself)."""

    def __init__(self, page):
        super().__init__()
        self.page, self.dragging, self.line, self.pressed = page, None, None, None

    def node_items(self):
        return [i for i in self.items() if isinstance(i, NodeItem)]

    def target_at(self, point):
        """The node a connection dragged from self.dragging would go to at POINT (or None)."""
        for item in self.items(point):
            node = item.parentItem() if isinstance(item, (PortItem, NodeHelpMark, NodeCloseMark)) else item
            if isinstance(node, NodeItem) and node.node_id != self.dragging.node_id \
                    and self.page.board.can_connect(self.dragging.node_id, node.node_id):
                return node
        return None

    def mousePressEvent(self, event):  # noqa: N802
        port = next((i for i in self.items(event.scenePos()) if isinstance(i, PortItem) and i.side == "out"), None)
        if port is not None and event.button() == Qt.MouseButton.LeftButton:
            self.dragging = port
            self.line = self.addPath(QPainterPath(), QPen(QColor(theme.colors()["accent"]), 2.0, Qt.PenStyle.DashLine))
            self.line.setZValue(5)
            for node in self.node_items():
                node.set_hint("target" if self.page.board.can_connect(port.node_id, node.node_id) else None)
            event.accept()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            event.accept()
            return
        self.pressed = self.page.board.state()
        super().mousePressEvent(event)  # a click selects; held down, the part moves with the pointer

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        """A double click on a part opens its properties (a single click only selects it, and moves it while held)."""
        if event.button() == Qt.MouseButton.LeftButton:
            for item in self.items(event.scenePos()):
                if isinstance(item, (NodeCloseMark, NodeHelpMark)):
                    event.accept()
                    return
                node = item.parentItem() if isinstance(item, PortItem) else item
                if isinstance(node, NodeItem):
                    event.accept()
                    self.page.show_properties(node.node_id)
                    return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        if self.dragging is not None:
            target = self.target_at(event.scenePos())
            for node in self.node_items():
                if node.hint:
                    node.set_hint("hover" if node is target else "target")
            end = target.inport.scenePos() if target is not None and target.inport is not None else event.scenePos()
            self.line.setPath(curve(self.dragging.scenePos(), end))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self.dragging is not None:
            target = self.target_at(event.scenePos())
            source = self.dragging
            self.cancel_connect()
            if target is not None:
                self.page.connect_nodes(source.node_id, target.node_id)
            event.accept()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mouseReleaseEvent(event)
        before, self.pressed = self.pressed, None
        if before is not None:
            self.page.moved(before)

    def cancel_connect(self):
        """End a connection being dragged without connecting (Esc, or after the release)."""
        if self.dragging is None:
            return False
        self.dragging = None
        if self.line is not None:
            self.removeItem(self.line)
            self.line = None
        for node in self.node_items():
            node.set_hint(None)
        return True


class BoardView(QGraphicsView):
    """The canvas. The left button selects, moves and connects nodes and draws the rubber band on the empty canvas;
    the right or the middle button drags the view (pans; nothing on the board moves, nothing is selected, no step
    of Undo); a right click without moving opens the context menu of the node or of the canvas there."""

    def __init__(self, scene, page):
        super().__init__(scene)
        self.page = page
        self.pan = None  # while the right or middle button is down: {"button", "start", "last", "panning"}
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        # The grid of dots is drawn once into a cache and again only when the view scrolls, zooms or changes size
        # (every repaint drew it anew: a few ms each, under every move of a part).
        self.setCacheMode(QGraphicsView.CacheModeFlag.CacheBackground)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setAcceptDrops(True)

    def drawBackground(self, painter, rect):  # noqa: N802
        """The canvas: the theme's colour with a dot at every grid point (the grid nodes snap to)."""
        colors = theme.colors()
        painter.fillRect(rect, QColor(colors["canvas"]))
        step = float(self.page.grid()) if hasattr(self.page, "grid") else 20.0
        if step < 4 or self.transform().m11() * step < 8:  # too dense to help
            return
        pen = QPen(QColor(colors["grid"]), 2.0 / max(self.transform().m11(), 0.01))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        left, top = int(rect.left() // step) * step, int(rect.top() // step) * step
        columns, rows = int((rect.right() - left) // step) + 1, int((rect.bottom() - top) // step) + 1
        if columns * rows > 40000:  # counted before anything is built: an exposed area may be huge
            return
        painter.drawPoints(QPolygonF([QPointF(left + c * step, top + r * step)
                                      for r in range(rows) for c in range(columns)]))

    def viewportEvent(self, event):  # noqa: N802
        # A trackpad's pinch (macOS, Wayland): zooms as Ctrl+wheel does, within the same limits (zoom).
        if event.type() == QEvent.Type.NativeGesture and \
                event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
            self.zoom(max(0.5, min(2.0, 1.0 + event.value())))
            event.accept()
            return True
        return super().viewportEvent(event)

    def wheelEvent(self, event):  # noqa: N802
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)
            event.accept()
            return
        super().wheelEvent(event)

    ZOOM_MAX = 4.0  # 400 %
    ZOOM_MIN = 0.2  # 20 %, or less where the whole board needs less to be seen (zoom_floor)

    def zoom_floor(self):
        """The smallest zoom: 20 %, or half of what shows the whole board when that is less (a board of 45 MCP
        servers fits at about 10 %) - never so small that nothing is left to see."""
        rect = self.scene().itemsBoundingRect() if self.scene() is not None else None
        viewport = self.viewport().rect()
        if rect is None or rect.isEmpty() or viewport.isEmpty():
            return self.ZOOM_MIN
        whole = min(viewport.width() / (rect.width() + 80), viewport.height() / (rect.height() + 80))
        return max(min(self.ZOOM_MIN, whole / 2), 0.01)

    def zoom(self, factor):
        """Zoom by FACTOR, kept between zoom_floor() and ZOOM_MAX: a step that would pass a limit stops at it, and
        one from outside them (a fit below 20 %) goes towards them - never refused as a whole (user 2026-12-21: on a
        board of many MCP servers zoom in did nothing after fit). True if the zoom changed."""
        current = self.transform().m11()
        if current <= 0:
            return False
        low, high = self.zoom_floor(), self.ZOOM_MAX
        target = current * factor
        if factor > 1:
            target = min(target, max(high, current))
        else:
            target = max(target, min(low, current))
        if abs(target - current) < 1e-9:
            return False
        self.scale(target / current, target / current)
        return True

    def zoom_reset(self):
        """Zoom 100 %, the centre of the view staying where it is."""
        center = self.mapToScene(self.viewport().rect().center())
        self.setTransform(QTransform())
        self.centerOn(center)

    # -- the mouse: the left button for the nodes, the right and the middle one to pan, a right click for the menu --

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            if self.pan is None:
                point = event.position().toPoint()
                self.pan = {"button": event.button(), "start": point, "last": point,
                            "panning": event.button() == Qt.MouseButton.MiddleButton}
                if self.pan["panning"]:
                    self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if self.pan is not None:  # another button while panning: ignored
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        if self.pan is None:
            super().mouseMoveEvent(event)
            return
        point = event.position().toPoint()
        if not self.pan["panning"] and \
                (point - self.pan["start"]).manhattanLength() >= QApplication.startDragDistance():
            self.pan["panning"] = True  # a drag, not a click: no menu at the release
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
        if self.pan["panning"]:
            delta = point - self.pan["last"]
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            self.pan["last"] = point
        event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self.pan is None:
            super().mouseReleaseEvent(event)
            return
        event.accept()
        if event.button() != self.pan["button"]:
            return
        pan, self.pan = self.pan, None
        self.viewport().unsetCursor()
        if pan["button"] == Qt.MouseButton.RightButton and not pan["panning"]:
            self.show_menu(event.position().toPoint())

    def contextMenuEvent(self, event):  # noqa: N802
        """The menu key (a right click opens the menu at its release, see mouseReleaseEvent: a press may start a
        pan): at the selected node, else in the middle of the view."""
        event.accept()
        if event.reason() == QContextMenuEvent.Reason.Mouse:
            return
        nodes = [i for i in self.scene().selectedItems() if isinstance(i, NodeItem)]
        point = self.mapFromScene(nodes[0].sceneBoundingRect().center()) if nodes else self.viewport().rect().center()
        self.show_menu(point)

    def show_menu(self, point):
        """The context menu at POINT of the viewport: the node's or the edge's there, else the canvas's."""
        menu = self.page.canvas_menu(self.mapToScene(point))
        if menu is not None:
            self.open_menu(menu, self.viewport().mapToGlobal(point))

    def open_menu(self, menu, global_point):
        menu.exec(global_point)
        menu.deleteLater()

    def keyPressEvent(self, event):  # noqa: N802
        # Ctrl and +, - or 0: zoom in, out, 100 % (as the buttons and Ctrl+wheel)
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier and \
                event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus, Qt.Key.Key_0):
            if event.key() == Qt.Key.Key_0:
                self.zoom_reset()
            else:
                self.zoom(1.2 if event.key() != Qt.Key.Key_Minus else 1 / 1.2)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape and self.scene().cancel_connect():
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape and self.page.fold_inspector():  # its docked panel folds
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.page.delete_selected()
            event.accept()
            return
        # The keyboard alone (there was no way to choose a part without the mouse - none to its properties, its menu,
        # its place): the arrow keys choose the next part that way, with Alt they move the parts chosen by one step
        # of the grid, Enter opens the chosen part's properties with the keyboard in them, Ctrl+A chooses all.
        arrows = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if event.key() in arrows and modifiers == Qt.KeyboardModifier.NoModifier:
            self.page.select_towards(*arrows[event.key()])
            event.accept()
            return
        if event.key() in arrows and modifiers == Qt.KeyboardModifier.AltModifier:
            self.page.nudge_selected(*arrows[event.key()])
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and modifiers == Qt.KeyboardModifier.NoModifier \
                and self.page.properties_by_keyboard():
            event.accept()
            return
        if event.matches(QKeySequence.StandardKey.SelectAll):
            self.page.select_all()
            event.accept()
            return
        if event.matches(QKeySequence.StandardKey.Copy):
            self.page.copy_selected()
        elif event.matches(QKeySequence.StandardKey.Cut):
            self.page.cut_selected()
        elif event.matches(QKeySequence.StandardKey.Paste):
            point = self.viewport().mapFromGlobal(QCursor.pos())  # under the pointer when it is on the canvas
            self.page.paste(self.mapToScene(point) if self.viewport().rect().contains(point) else None)
        else:
            super().keyPressEvent(event)
            return
        event.accept()
        return
        super().keyPressEvent(event)

    # -- drops: parts from the palette, folders and files from a file manager --

    def drag_point(self, event):
        return self.mapToScene(event.position().toPoint())

    def dragEnterEvent(self, event):  # noqa: N802
        what = self.page.drop_what(event.mimeData())
        if what is None:
            event.ignore()
            return
        self.page.show_ghost(what, self.drag_point(event))
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def dragMoveEvent(self, event):  # noqa: N802
        if self.page.ghost is None:
            event.ignore()
            return
        self.page.ghost.move_to(self.drag_point(event), self.page.grid())
        if self.page.ghost.refused:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def dragLeaveEvent(self, event):  # noqa: N802
        self.page.hide_ghost()
        event.accept()

    def dropEvent(self, event):  # noqa: N802
        what = self.page.drop_what(event.mimeData())
        refused = self.page.ghost is not None and self.page.ghost.refused
        self.page.hide_ghost()
        if what is None or refused:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        point = event.position().toPoint()
        # The drop's own event has to return before a menu or a dialog opens (the drag would hang otherwise).
        widgets.single_shot(0, self, lambda: self.page.drop(what, self.mapToScene(point),
                                                          self.viewport().mapToGlobal(point)))


class PartsDelegate(QStyledItemDelegate):
    """A row of the parts: its kind's icon (board_icons, in the theme now: greyed with the row, in the selection's
    colour when selected), its title, and a (?) at the right that explains the part."""

    def __init__(self, parts):
        super().__init__(parts)
        self.parts = parts

    def mark(self, rect):
        """Where the (?) of the row in RECT is: at its right end, inside the visible part of the list; an empty
        rectangle while the (?)s are switched off (the setting help_buttons)."""
        if not help_view.buttons_shown():
            return QRect()
        size = help_view.SIZE
        right = min(rect.right(), self.parts.viewport().width() - 1)
        return QRect(right - size - 4, rect.center().y() - size // 2 + 1, size, size)

    def initStyleOption(self, option, index):  # noqa: N802
        super().initStyleOption(option, index)
        kind = index.data(Qt.ItemDataRole.UserRole)
        if isinstance(kind, str):
            option.icon = board_icons.icon(kind)
            option.decorationSize = QSize(board_icons.SIZE, board_icons.SIZE)
            option.features |= QStyleOptionViewItem.ViewItemFeature.HasDecoration

    def paint(self, painter, option, index):
        mark = self.mark(option.rect)
        if mark.isNull():  # no (?): the title has the whole row
            super().paint(painter, option, index)
            return
        text_option = QStyleOptionViewItem(option)
        text_option.rect = QRect(option.rect.left(), option.rect.top(), max(0, mark.left() - 4 - option.rect.left()),
                                 option.rect.height())
        super().paint(painter, text_option, index)
        hovered = self.parts.hovered == (index.row(), True)
        painter.drawPixmap(mark.topLeft(), help_view.mark_pixmap(mark.width(), hovered, option.font,
                                                                painter.device().devicePixelRatioF()))

    def title_room(self, option, index):
        """How wide the title of INDEX may be in a row as wide as the list's view: what the style draws its text in -
        its text rectangle less the text margins it keeps at both ends (a title that just fitted the rectangle broke at
        its hyphen into a second line the row had no room for: "SSH-…") - and less the (?) at the row's end."""
        row = QStyleOptionViewItem(option)
        row.rect = QRect(0, 0, self.parts.viewport().width(), max(option.rect.height(), help_view.SIZE + 6))
        self.initStyleOption(row, index)
        style = self.parts.style()
        room = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, row, self.parts).width()
        room -= 2 * (style.pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin, row, self.parts) + 1)
        mark = self.mark(row.rect)
        return room - (row.rect.width() - (mark.left() - 4) if not mark.isNull() else 0)  # (paint(): as wide as that)

    @staticmethod
    def wrapped(title, room, font):
        """(lines, widest) of TITLE laid out in ROOM px as the style does (QTextLayout, word wrap: a hyphen is a place
        to break, a word wider than ROOM stays whole on a line of its own and is elided there)."""
        layout = QTextLayout(title, font)
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WordWrap)
        layout.setTextOption(option)
        layout.beginLayout()
        lines, widest = 0, 0.0
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(max(1, room))
            lines += 1
            widest = max(widest, line.naturalTextWidth())
        layout.endLayout()
        return max(1, lines), widest

    def sizeHint(self, option, index):  # noqa: N802
        """One line, or as many as the title needs at the list's width: a part's title longer than the room wraps
        (Finnish "Työkalupakit, muisti, laajennukset" in a palette of 170 px), never cut."""
        hint = super().sizeHint(option, index)
        title = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        room = self.title_room(option, index)
        if title and room > 0:
            lines, _widest = self.wrapped(title, room, option.font)
            hint.setHeight(hint.height() + (lines - 1) * QFontMetrics(option.font).lineSpacing())
        hint.setHeight(max(hint.height(), help_view.SIZE + 6))
        return hint

    def cut(self, option, index):
        """Whether the title of INDEX has a word wider than the row (it cannot wrap: it is elided)."""
        title = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        room = self.title_room(option, index)
        return bool(title) and room > 0 and self.wrapped(title, room, option.font)[1] > room + 0.5

    def tooltip_of(self, option, index):
        """The row's tooltip; its whole title first when the row elides it."""
        tip = str(index.data(Qt.ItemDataRole.ToolTipRole) or "")
        if self.cut(option, index):
            title = html.escape(str(index.data(Qt.ItemDataRole.DisplayRole) or ""), quote=False)
            return f"<b>{title}</b>" + tip
        return tip

    def helpEvent(self, event, view, option, index):  # noqa: N802
        if event.type() == QEvent.Type.ToolTip and index.isValid() and self.cut(option, index):
            QToolTip.showText(event.globalPos(), self.tooltip_of(option, index), view, option.rect)
            return True
        return super().helpEvent(event, view, option, index)

    def editorEvent(self, event, model, option, index):  # noqa: N802
        kinds = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick)
        if event.type() in kinds and self.mark(option.rect).contains(event.position().toPoint()):
            if event.type() == QEvent.Type.MouseButtonRelease:
                self.parts.explain(index.row(), self.parts.viewport().mapToGlobal(option.rect.bottomRight()))
            return True  # a click on the (?) neither selects, drags nor adds the part
        return super().editorEvent(event, model, option, index)


def part_pixmap(kind, ratio=1.0):
    """The card shown under the pointer while a part is dragged: its kind's icon and title in the title band."""
    colors, radius = theme.colors(), float(min(theme.data()["radius"], 12))
    width, height = 170, 44
    pixmap = QPixmap(int(width * ratio), int(height * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    body = QPainterPath()
    body.addRoundedRect(QRectF(1, 1, width - 2, height - 2), radius, radius)
    painter.fillPath(body, QColor(colors["node"]))
    band = QPainterPath()
    band.addRect(QRectF(1, 1, width - 2, 18))
    painter.fillPath(band.intersected(body), QColor(colors["node_header"]))
    painter.setPen(QPen(QColor(colors["accent"]), 2.0))
    painter.drawPath(body)
    font = QFont()
    font.setBold(True)
    painter.setFont(font)
    title_color = colors.get("node_title", colors["text"])
    board_icons.paint(painter, kind, QPointF(6, 2), board_icons.SIZE, title_color)
    painter.setPen(QColor(title_color))
    painter.drawText(QRectF(6 + ICON_ROOM, 1, width - 12 - ICON_ROOM, 18), int(Qt.AlignmentFlag.AlignVCenter),
                     elide(tr(B.KINDS[kind].title), 20))
    painter.end()
    return pixmap


class PartsList(QListWidget):
    """The palette: parts to drag onto the board (or add with a double-click or Enter); a (?) per row explains
    one ("?" or the context menu do too)."""
    chosen = Signal(str)  # Enter on a part: add it

    def __init__(self):
        super().__init__()
        self.hovered = None  # (row, on the (?)) under the pointer
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setMouseTracking(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # long titles wrap (PartsDelegate)
        self.setWordWrap(True)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setIconSize(QSize(board_icons.SIZE, board_icons.SIZE))
        self.setItemDelegate(PartsDelegate(self))
        help_view.on_shown_changed(self.help_shown)

    def help_shown(self, _shown):
        """The (?) of each row follows the setting help_buttons: painted again with or without it (and its rows laid
        out again: a title wraps where the (?) takes its room)."""
        self.hovered = None
        self.scheduleDelayedItemsLayout()
        self.viewport().update()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.scheduleDelayedItemsLayout()  # (a title wraps at the new width: now, not after QListView's 100 ms)

    def kind_of(self, row):
        item = self.item(row)
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def mimeTypes(self):  # noqa: N802
        return [MIME_PART]

    def mimeData(self, items):  # noqa: N802
        data = QMimeData()
        if items:
            data.setData(MIME_PART, str(items[0].data(Qt.ItemDataRole.UserRole)).encode())
        return data

    def startDrag(self, actions):  # noqa: N802
        item = self.currentItem()
        if item is None or not item.flags() & Qt.ItemFlag.ItemIsEnabled:
            return
        drag = QDrag(self)
        drag.setMimeData(self.mimeData([item]))
        pixmap = part_pixmap(item.data(Qt.ItemDataRole.UserRole), self.devicePixelRatioF())
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(int(pixmap.width() / pixmap.devicePixelRatio() / 2), 10))
        drag.exec(Qt.DropAction.CopyAction)

    def explain(self, row, point=None):
        kind = self.kind_of(row)
        if kind is None:
            return None
        if point is None:
            point = self.viewport().mapToGlobal(self.visualItemRect(self.item(row)).bottomLeft())
        return help_view.show_tip(f"kind.{kind}", self, point)

    def mouseMoveEvent(self, event):  # noqa: N802
        index = self.indexAt(event.position().toPoint())
        hovered = (index.row(), self.itemDelegate().mark(self.visualRect(index)).contains(event.position().toPoint())) \
            if index.isValid() else None
        if hovered != self.hovered:
            self.hovered = hovered
            self.viewport().update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self.hovered = None
        self.viewport().update()
        super().leaveEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        item = self.currentItem()
        if item is not None and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if item.flags() & Qt.ItemFlag.ItemIsEnabled:
                self.chosen.emit(item.data(Qt.ItemDataRole.UserRole))
            event.accept()
            return
        if item is not None and event.text() == "?":
            self.explain(self.row(item))
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event):  # noqa: N802
        item = self.itemAt(event.pos())
        if item is None:
            return
        menu = QMenu(self)
        add = menu.addAction(tr("Add to the board"), lambda: self.chosen.emit(item.data(Qt.ItemDataRole.UserRole)))
        add.setEnabled(bool(item.flags() & Qt.ItemFlag.ItemIsEnabled))
        menu.addAction(tr("What is this?"), lambda: self.explain(self.row(item)))
        copy_entries(menu, self, event.pos())
        widgets.exec_dropped(menu, event.globalPos())


def elide(text, limit):
    text = str(text)
    return text if len(text) <= limit else text[:limit - 1] + "…"


def elide_middle(text, limit):
    text = str(text)
    return text if len(text) <= limit else text[:limit // 2 - 1] + "…" + text[-(limit // 2):]


def summary(node, agent=None, access=None):
    """One line of what a node sets (shown under its title); AGENT: the board's agent (what its LLM part offers);
    ACCESS: what a folder part shows of its access (the start's, B.workspace_summary: one switch holds for all)."""
    props = node.props
    if node.kind == "agent":
        # Which model and effort it works with, at a glance (the agent's default when none is chosen; the effort
        # only for an agent that has levels), then -D.
        from . import guide
        parts = [str(props.get("model") or tr("default model"))]
        if guide.AGENT_EFFORTS.get(props.get("agent", "claude")):
            parts.append(tr("effort {level}", level=props["effort"]) if props.get("effort") else tr("default effort"))
        if props.get("thinking") in ("on", "off"):
            parts.append(tr("thinking shown") if props["thinking"] == "on" else tr("thinking hidden"))
        if props.get("--dangerously-skip-permissions"):
            parts.append("-D")
        return printable(" · ".join(parts))
    if node.kind == "workspace":
        return access or (tr("read-only") if props.get("readonly") else tr("writable"))
    if node.kind == "companion":
        return tr("in the same sandbox")
    if node.kind == "helper":
        return tr("a sandbox of its own, the agent's tool ask")
    if node.kind == "ssh":
        return tr("tools only: the key stays out of the sandbox")
    if node.kind == "mount":
        return f"→ {props.get('dest', '')} ({props.get('mode', 'ro')})"
    if node.kind == "proxy":
        if props.get("enabled", True) is False:
            return tr("off")
        rules = len(props.get("--allow-http", []))
        return tr("on, {count} request rules", count=rules) if rules else tr("on, TLS inspected")
    if node.kind == "approvals":
        from . import ask_choice as AC
        parts = [AC.label("allow") if props.get("--ask") == "allow" else f"--ask {props['--ask']}"] \
            if props.get("--ask") else []
        if isinstance(props.get("rules"), dict):
            rules = props["rules"]
            count = len(rules.get("http", []) or []) + len(rules.get("mcp", []) or [])
            parts.append(tr("{count} project rules", count=count))
        if props.get("--rules"):
            parts.append(tr("{count} ruleset files", count=len(props["--rules"])))
        return printable(", ".join(parts)) if parts else tr("ask (default)")
    if node.kind == "mcp":
        definition = props.get("definition")
        if B.PLACEHOLDER.search(str(props.get("name", ""))):
            return tr("to fill in")
        # Its link to one port of a service of the start (--mcp-service), at a glance.
        target = B.link_target(props.get("service_link"))
        linked = f" · {tr('linked to {target}', target=':'.join(target))}" if target else ""
        if not isinstance(definition, dict):
            return printable(tr("registered server") + linked)
        reaches, hosts, vpn = B.server_network(definition)
        network = (", ".join(hosts) or tr("every destination")) if reaches else tr("no network")
        return printable((tr("VPN {vpn} · {network}", vpn=vpn, network=network) if vpn else network) + linked)
    if node.kind == "service":  # its image and where the agent reaches it, unchecked
        if props.get("raw"):
            return tr("cannot be read")
        where = ", ".join(f"localhost:{port}" for port in props.get("ports") or [])
        return printable(" · ".join(filter(None, [str(props.get("image") or ""), where, tr("UNCHECKED")])))
    if node.kind == "llm":  # which server (and model, when named) the agent works with, on the board at a glance
        value = str(props.get("--llm") or "")
        # Which of the server's models the agent offers besides (--llm-models; all by default).
        offered = str(props.get("--llm-models") or "").strip()
        # (An agent given only the start's model - Pi, Letta Code, nanobot, OpenHands - offers no other.)
        models = tr("the start's model only") if value and agent in B.ONE_MODEL_AGENTS else \
            tr("models: {models}", models=elide(offered, 30)) if offered and offered != "all" else \
            tr("all its models") if value and "," not in value else ""
        # The use case (--use-case) whose choice and settings the start takes.
        case = tr("use case {name}", name=elide(str(props.get("--use-case")), 24)) if props.get("--use-case") else ""
        return printable(" · ".join(filter(None, [elide(value, 40), models, case, tr("its address and port only")]))) \
            if value else tr("its address and port only")
    if node.kind == "home":  # where the login comes from, at a glance (and a kept HOME)
        choice = B.login_choice(props)
        login = tr("login from session {name}", name=elide(str(props.get("--auth-from-session") or "?"), 24)) \
            if choice == "session" else tr("no login") if choice == "none" else \
            tr("the Claude setup token") if choice == "token" else \
            tr("login file {path}", path=elide(str(props.get("--auth-file") or "?"), 30)) if choice == "file" else \
            tr("the automatic login")
        return printable(" · ".join(filter(None, [login, tr("HOME in {path}", path=elide(str(props["--state-dir"]), 30))
                                                  if props.get("--state-dir") else ""])))
    if node.kind == "kits" and props.get("--kit"):
        return printable(", ".join(props["--kit"]))
    if node.kind == "network":
        if props.get("--offline"):
            return tr("offline")
        parts = [tr("every destination")] if props.get("--egress-all-allow") else []
        parts += list(props.get("--profile", [])) + [o[len("--allow-"):] for o in B.PRESET_OPTIONS if props.get(o)]
        parts += list(props.get("--allow-host", []))
        # --allow-domain as what it stands for, as `sandbox-ai net show` shows it: the name and *.DOMAIN.
        parts += [part for value in list(props.get("--allow-domain", []))
                  for part in (B._domain(value), "*." + B._domain(value))]
        # what else lets the agent reach something (a network of addresses, a TCP address, a port of this machine, a
        # wildcard, real DNS, the name servers ...): none of it is "the provider only"
        parts += [str(v) for option in ("--allow", "--allow-tcp") for v in props.get(option, [])]
        parts += [f"{option} {v}" for option in ("--allow-shared-wildcard", "--nameserver")
                  for v in props.get(option, [])]
        parts += [f"{option} {props[option]}" for option in ("--network", "--ip", "--ip6", "--subnet", "--subnet6")
                  if props.get(option)]
        parts += [f"localhost:{v}" for v in props.get("--allow-host-port", [])]
        parts += [option for option in ("--dns", "--frontier", "--no-provider-defaults") if props.get(option)]
        return ", ".join(parts) or tr("the agent's provider only")
    if node.kind == "toolchains":  # which, and whether their registries are opened with them
        names = [str(value) for value in props.get("--toolchain") or []]
        if not names:
            return tr("none chosen yet")
        return printable(" · ".join([elide(", ".join(names), 60), tr("registries kept closed")
                                     if props.get("--toolchain-offline") else tr("registries opened")]))
    if node.kind == "other":  # the options themselves, as the command line has them
        import shlex
        tokens = [str(token) for token in props.get("tokens") or []]
        return printable(elide(shlex.join(tokens), 120)) if tokens else tr("none")
    shown = [f"{option} {value if not isinstance(value, (list, bool)) else ''}".strip()
             for option, value in props.items() if option.startswith("--") and value not in (None, "", [], False)]
    return printable(", ".join(shown)) if shown else tr("defaults")


class PathEdit(QWidget):
    """A line edit with a folder (or file) chooser: this machine's, or for a path of another HOST that host's folders
    (remote_chooser: listed over SSH, the path kept as it is there). OTHER_MACHINE: a second button builds a folder of
    another machine (sshfs://..., remote_source.RemoteSourceDialog) - the start's host mounts it with sshfs."""
    changed = Signal(str)

    def __init__(self, value="", directory=True, host=LOCAL, other_machine=False):
        super().__init__()
        self.host = host or LOCAL
        # What takes a path chosen after this field went (the inspector is rebuilt while a host is being listed): the
        # same as its changed signal, set by the inspector
        self.fallback = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit(str(value or ""))
        self.edit.editingFinished.connect(lambda: self.changed.emit(self.edit.text()))
        browse = self.browse_button = QToolButton()
        browse.setText("…")
        browse.setAccessibleName(tr("Choose…"))
        browse.clicked.connect(lambda: self.browse(directory))
        layout.addWidget(self.edit, 1)
        layout.addWidget(browse)
        self.remote_button = None
        if other_machine:
            remote = self.remote_button = QToolButton()
            remote.setText(tr("sshfs…"))
            remote.setAccessibleName(tr("Folder of another machine…"))
            remote.setToolTip(safe_tooltip(tr("A folder of another machine (sshfs://user@machine/path): the start's "
                                              "host mounts it with sshfs, the agent gets only the files")))
            remote.clicked.connect(self.choose_remote)
            layout.addWidget(remote)
        if self.host != LOCAL:  # a path of that host: chosen from its folders, never from this computer's
            self.edit.setToolTip(safe_tooltip(tr("A path on {host}: … lists {host}'s folders", host=printable(host))))

    def choose_remote(self):
        from . import remote_source
        dialog = remote_source.RemoteSourceDialog(self, self.edit.text().strip())
        if widgets.exec_dropped(dialog) == QDialog.DialogCode.Accepted and alive(self):
            self.edit.setText(dialog.source())
            self.changed.emit(dialog.source())

    def browse(self, directory):
        path = (RC.choose_folder(self, self.host, tr("Choose a folder"), "folder", start=self.edit.text().strip())
                if directory else
                RC.choose_file(self, self.host, tr("Choose a file"), "file", start=self.edit.text().strip()))
        if path and alive(self):
            self.edit.setText(path)
            self.changed.emit(path)
        elif path and self.fallback is not None:  # (the inspector was rebuilt meanwhile)
            self.fallback(path)


class LinesEdit(QPlainTextEdit):
    """One value per line, committed shortly after typing stops (one undo step per pause). ITEMS (a list option of
    the launcher's, backend.LIST_OPTIONS): a line may list several, separated by commas or spaces, each passed on its
    own (once)."""
    changed = Signal(list)

    def __init__(self, values, items=False):
        super().__init__("\n".join(map(str, values or [])))
        self.items = items
        if items:
            self.setToolTip(safe_tooltip(tr("One or more per line, separated by commas or spaces")))
        self.setMaximumHeight(80)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.changed.emit(self.values()))
        self.textChanged.connect(lambda: self.timer.start(600))

    def values(self):
        if self.items:
            return backend.list_items(self.toPlainText())
        return [line.strip() for line in self.toPlainText().splitlines() if line.strip()]


class RulesEdit(QWidget):
    """--allow-http rules as a table: host (or *.domain), methods, path."""
    changed = Signal(list)

    def __init__(self, rules):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("Host"), tr("Methods"), tr("Path")])
        tables.keep(tables.setup(self.table, 2, (1,)), "board-rules")
        self.table.verticalHeader().setVisible(False)
        self.table.setMaximumHeight(150)
        for rule in rules or []:
            self.add_row(*self.cells(rule))
        self.table.itemChanged.connect(lambda _: self.changed.emit(self.rules()))
        row = QHBoxLayout()
        add = QPushButton(tr("Add rule"))
        add.clicked.connect(lambda: self.add_row("api.example.org", "GET,HEAD", "/**", emit=True))
        remove = QPushButton(tr("Remove rule"))
        remove.clicked.connect(self.remove_row)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch()
        widgets.list_menu(self.table, lambda: [remove, None, add])
        layout.addWidget(self.table)
        layout.addLayout(row)

    @staticmethod
    def cells(rule):
        """(host, methods, path) of the stored RULE ("host METHODS /path"; the methods may be cleared: "host  /path")."""
        parts = str(rule).split(None, 2)
        if len(parts) == 2 and parts[1].startswith("/"):
            parts.insert(1, "")  # (host and path, the methods cleared: a method never begins with a /)
        return tuple((parts + ["", "", ""])[:3])

    def add_row(self, host, methods, path, emit=False):
        self.table.blockSignals(True)
        row = self.table.rowCount()
        self.table.insertRow(row)
        for column, value in enumerate((host, methods, path)):
            self.table.setItem(row, column, QTableWidgetItem(str(value)))
        self.table.blockSignals(False)
        tables.fit_columns(self.table)
        if emit:
            self.changed.emit(self.rules())

    def remove_row(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for row in rows:
            self.table.removeRow(row)
        if rows:
            self.changed.emit(self.rules())

    def rules(self):
        found = []
        for row in range(self.table.rowCount()):
            cells = [(self.table.item(row, c).text().strip() if self.table.item(row, c) else "") for c in range(3)]
            if any(cells):
                found.append(" ".join(cells))
        return found


def fill_agent_combo(combo, sai, current="claude"):
    """COMBO with sandbox-ai's agents, each with its name as data; CURRENT chosen (choose_agent); read the choice
    with combo_agent."""
    combo.blockSignals(True)
    try:
        combo.clear()
        for agent in sai.agents:
            combo.addItem(agent, agent)
        if current not in sai.agents:
            # An agent that is none (empty: a project file, a saved board or a start record without one; or one this
            # sandbox-ai has not): said as that, never shown as the first agent - the board would start "" while its
            # part showed claude (user report 2026-11-29: "der agent wird durch etwas ersetzt was es nicht gibt ''").
            combo.insertItem(0, tr("(no agent chosen)") if not str(current or "").strip()
                             else tr("{agent} (not an agent of this sandbox-ai)", agent=printable(str(current))), "")
            combo.setCurrentIndex(0)
    finally:
        combo.blockSignals(False)
    choose_agent(combo, current)


def choose_agent(combo, agent):
    """Choose AGENT in an agent COMBO (fill_agent_combo); False if it is not there."""
    index = combo.findData(agent)
    if index >= 0:
        combo.setCurrentIndex(index)
    return index >= 0


def combo_agent(combo):
    """The agent chosen in COMBO (fill_agent_combo: its data)."""
    data = combo.currentData()
    return data if isinstance(data, str) else combo.currentText()  # ("" for "(no agent chosen)")


class HostCombo(QComboBox):
    """Where a start runs: this machine, or a host of `sandbox-ai hosts` (over SSH). The list is read from the hosts
    file (no SSH) and again by reload() (a page shown: a host may have been added meanwhile); hidden while there is
    no other host. The host chosen stays while it is in the list; one that left it falls back to this machine."""
    chosen = Signal(str)

    def __init__(self, sai, parent=None):
        super().__init__(parent)
        self.sai = sai
        self.setAccessibleName(tr("Host"))
        self.setToolTip(tr("Where it runs: this machine, or a host of sandbox-ai hosts (over SSH)"))
        self.currentIndexChanged.connect(lambda _index: self.chosen.emit(self.current()))
        self.reload()
        from .host_choice import follow_hosts
        follow_hosts(self, self.reload)  # a host added, renamed or removed: here at once

    def reload(self):
        current = self.current() if self.count() else LOCAL
        try:
            others = [e for e in self.sai.host_entries() if e.get("kind") != LOCAL and e.get("name") != LOCAL] \
                if self.sai.hosts_supported() else []
        except Exception as _exc:  # noqa: BLE001 - a damaged hosts file: this machine still counts
            applog.swallowed("board_view", "HostCombo.reload: a damaged hosts file: this machine still counts", _exc)
            others = []
        self.blockSignals(True)
        self.clear()
        self.addItem(tr("This machine"), LOCAL)
        for entry in others:
            if isinstance(entry.get("name"), str):
                self.addItem(printable(f"{entry['name']}  {entry.get('ssh', '')}".strip()), entry["name"])
        index = self.findData(current)
        self.setCurrentIndex(max(0, index))
        self.blockSignals(False)
        self.setVisible(self.count() > 1)
        if index < 0 and current != LOCAL:
            self.chosen.emit(LOCAL)  # the host chosen left the list: this machine instead

    def current(self):
        return self.currentData() or LOCAL

    def choose(self, host):
        """Choose HOST if it is in the list; False otherwise (the choice stays)."""
        index = self.findData(host or LOCAL)
        if index < 0:
            return False
        self.setCurrentIndex(index)
        return True

# -- the page's methods are in parts (BOARD_VIEW_PARTS, beside this file) --
# board_view.py was one file of 9684 lines, BoardPage one class of 8000: since 0.2.83 the methods are in five mixins in
# board_view_NN_*.py. Each part runs in THIS module's namespace, in order, as if its text stood here: every name is
# still board_view.NAME, and a test's monkeypatch.setattr(board_view, "NAME", ...) reaches the code that moved.

BOARD_VIEW_PARTS = (
    "board_view_01_frame.py",
    "board_view_02_findings.py",
    "board_view_03_images.py",
    "board_view_04_options.py",
    "board_view_05_projects.py",
)

for _part in BOARD_VIEW_PARTS:
    run_part(globals(), _part)


class BoardPage(BoardFrameMixin, BoardFindingsMixin, BoardImagesMixin, BoardOptionsMixin, BoardProjectsMixin, BoardPolicy, BoardProblems,
                Prerequisites, SessionStart, TeamStart, BoardAgentsLive, BoardLiveParts, BoardActive, QWidget):
    """The board of one sandbox, its checks, and Apply / Dry run / Start."""

    PREREQUISITE_LOG = "board"
    opened = Signal(str)  # a project folder was opened
    opened_remote = Signal(str, str)  # HOST, FOLDER: a folder of another host was opened (its path as it is there)
    server_properties = Signal(str, str)  # an MCP server's Properties (its defaults for every start): name, host
    operator_wanted = Signal(str, str)  # the agent part's "Operator mode": (host, the board's project folder)
    # The same with a board's values filled in ({limits, variables}), for OK to make them the server's defaults
    server_defaults = Signal(str, str, object)
    images_wanted = Signal()  # a start refused for a service's image: the Images page, Your images
    team_wanted = Signal(str, str)  # a Team part's "Open on the Teams page": the team's name and the board's host
    # The board shown changed (a part, a setting, Undo, another project's board, another host): the Expert view of the
    # Start page shows the same start (start_link.py); and what is wrong with it was worked out again (the board's own
    # findings, then the launcher's verdict).
    board_changed = Signal()
    findings_changed = Signal()
    noticed = Signal(str, str)  # a note about the board (show_notice): its text and role, "" when it is taken back
def preset_kind(path):
    """"app" for a preset file of this app, "sandbox-ai" for one of sandbox-ai itself, else None (read: at most the
    size a preset may have, not through a link)."""
    from . import presets
    text = read_small(path, presets.LIMIT + 1)
    try:
        document = json.loads(text) if text and len(text) <= presets.LIMIT else None
    except (ValueError, RecursionError):
        return None
    if not isinstance(document, dict):
        return None
    return {presets.FORMAT: "app", "sandbox-ai preset": "sandbox-ai"}.get(document.get("format"))


def read_small(path, limit=1 << 20):
    """The text of a small regular file (not through a link), or ""."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        return ""
    try:
        import stat
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return ""
        return os.read(fd, limit).decode("utf-8", "replace")
    finally:
        os.close(fd)
