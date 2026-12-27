"""The preset gallery of the Board page: cards by category, each with a small picture of its graph, its
security score and what is left to fill in; a search box; Enter or a double-click creates the board. The
placeholders of a preset (a VPN profile, an LLM server, an MCP server, a folder) are asked for in a short form
that offers what `sandbox-ai vpn list`, `sandbox-ai llm list` and the MCP servers page know, or are left to be
filled in on the board. The user's own presets (the current board saved under a name) are listed under
"My presets", and can be exported and imported as JSON files (checked: never a secret).
"""
from __future__ import annotations

import json
import os
import re

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGraphicsScene, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea, QSplitter, QVBoxLayout,
    QWidget,
)

from . import applog
from . import board as B
from . import board_icons
from . import presets as PR
from . import theme, widgets
from . import wizard_llm as WL
from . import model_profile_view as MPV
from .board_view import NODE_H, NODE_W, PathEdit, elide
from .files import printable, printable_text
from .model_combo import searchable
from .i18n import language as i18n_language, tr
from .short_notices import short_notice
from .state import choose_file
from .widgets import MONO, FlowLayout, ask_first, background, confirm, explanation, plain_label, safe_tooltip, warn

THUMB = QSize(248, 124)
# A placeholder's hint that is a command line ("sandbox-ai vpn add ts --tailscale"): never shown in the form - its field's
# button does it (New VPN profile…, Add a server…), or the start provides it (a catalog's MCP server, an image variant).
COMMAND_HINT = re.compile(r"\bsandbox-ai [a-z]")
CATALOG_ENTRY = re.compile(r"\bmcp add ([A-Za-z0-9][A-Za-z0-9_.:-]{0,80})")


def needs_demo_device(preset):
    """Whether PRESET practises on sandbox-ai's emulated device (its notes or placeholders name demo-device start):
    hardware-analysis does."""
    words = [*(preset.text(note) for note in preset.notes), *(str(p.hint) for p in preset.placeholders)]
    return any("demo-device start" in str(word) for word in words)


def fill_preset_combo(combo, catalogue, current=None):
    """COMBO with the presets of CATALOGUE by category (the headings cannot be chosen), sandbox-ai's of its host and
    yours among them, each with its key (source:id) as data; CURRENT (a key or id) chosen again if it is there.
    True if it was."""
    combo.blockSignals(True)
    try:
        combo.clear()
        for _key, title, presets in catalogue.groups():
            if not presets:
                continue
            combo.addItem(tr(title))
            widgets.set_row_enabled(combo, combo.count() - 1, False)
            for preset in presets:
                live = PR.live_text(preset)  # its last live check (nothing without one)
                combo.addItem("   " + preset.text(preset.title) + (f"  {live.split(' ', 1)[0]}" if live else ""),
                              preset.key)
                combo.setItemData(combo.count() - 1, safe_tooltip("\n".join(filter(None, [
                    preset.text(preset.description), live]))), Qt.ItemDataRole.ToolTipRole)
        found = select_preset(combo, catalogue, current) if current else False
    finally:
        combo.blockSignals(False)
    return found


def select_preset(combo, catalogue, wanted):
    """Choose WANTED (a key or an id of CATALOGUE) in COMBO; False if it is not there."""
    try:
        key = catalogue.find(wanted).key
    except ValueError:
        return False
    index = combo.findData(key)
    if index >= 0:
        combo.setCurrentIndex(index)
    return index >= 0


# The gallery's cards: the first FIRST_CARDS made with it (about what its view shows), the others BATCH_CARDS per turn
# of the event loop while it is shown (a card takes 1-2 ms here: a batch stays far below what a human notices).
FIRST_CARDS, BATCH_CARDS = 12, 8
THUMBS_KEPT = 300  # pictures of boards kept (about 120 KB each at a ratio of 2): the gallery's, in two themes and more
_thumbs = {}  # {(the look, the board): QPixmap} - see thumbnail()


def thumbnail(board, size=THUMB, ratio=1.0):
    """A small picture of BOARD in the current theme's colours: the canvas, the nodes as cards with their
    title band and their kind's icon (a part with a placeholder outlined in the warning colour), the edges. Drawn
    once for each look (the theme's colours, the language, size and ratio) and board (its state): every opening of
    the gallery drew every preset's anew (48 scenes, a third of the time it takes to open)."""
    key = (json.dumps([theme.colors(), theme.data().get("radius"), i18n_language(), size.width(), size.height(),
                       ratio], sort_keys=True, default=str), json.dumps(board.state(), sort_keys=True, default=str))
    pixmap = _thumbs.get(key)
    if pixmap is None:
        if len(_thumbs) >= THUMBS_KEPT:
            _thumbs.clear()
        pixmap = _thumbs[key] = draw_thumbnail(board, size, ratio)
    return pixmap


def draw_thumbnail(board, size, ratio):
    colors, data = theme.colors(), theme.data()
    radius = float(min(data["radius"], 12)) * 1.6
    scene = QGraphicsScene()
    marked = {node_id for _, node_id in B.placeholders(board)}
    nodes = {n.id: n for n in board.nodes}
    edge_pen = QPen(QColor(colors["secondary"]), 7.0)
    for source, target in sorted(board.edges):
        a, b = nodes.get(source), nodes.get(target)
        if a is None or b is None:
            continue
        start, end = QPointF(a.x + NODE_W, a.y + NODE_H / 2), QPointF(b.x, b.y + NODE_H / 2)
        bend = max(60.0, abs(end.x() - start.x()) / 2)
        path = QPainterPath(start)
        path.cubicTo(QPointF(start.x() + bend, start.y()), QPointF(end.x() - bend, end.y()), end)
        scene.addPath(path, edge_pen)
    font = QFont()
    font.setBold(True)
    font.setPixelSize(30)
    for node in board.nodes:
        rect = QRectF(node.x, node.y, NODE_W, NODE_H)
        body = QPainterPath()
        body.addRoundedRect(rect, radius, radius)
        outline = theme.color("warn") if node.id in marked else colors["border"]
        item = scene.addPath(body, QPen(QColor(outline), 7.0 if node.id in marked else 3.0),
                             QBrush(QColor(colors["node"])))
        item.setZValue(1)
        header = QPainterPath()
        header.addRect(QRectF(rect.left(), rect.top(), rect.width(), 40.0))
        band = QColor(colors["accent"] if node.kind == "agent" else colors["node_header"])
        scene.addPath(header.intersected(body), QPen(Qt.PenStyle.NoPen), QBrush(band)).setZValue(2)
        title_color = colors["accent_text"] if node.kind == "agent" else colors.get("node_title", colors["text"])
        mark = scene.addPixmap(board_icons.pixmap(node.kind, 30, title_color))  # its kind's icon, then the title
        mark.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        mark.setPos(rect.left() + 8, rect.top() + 5)
        mark.setZValue(3)
        text = scene.addSimpleText(elide(tr(B.KINDS[node.kind].title), 12), font)
        text.setBrush(QBrush(QColor(title_color)))
        text.setPos(rect.left() + 46, rect.top() + 3)
        text.setZValue(3)
        bar = QPainterPath()  # the detail line, as a bar
        bar.addRoundedRect(QRectF(rect.left() + 12, rect.top() + 48, rect.width() * 0.6, 8), 4, 4)
        scene.addPath(bar, QPen(Qt.PenStyle.NoPen), QBrush(QColor(colors["secondary"]))).setZValue(2)
    pixmap = QPixmap(int(size.width() * ratio), int(size.height() * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(QColor(colors["canvas"]))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    source = scene.itemsBoundingRect().adjusted(-30, -30, 30, 30)
    width, height = size.width() - 8.0, size.height() - 8.0
    scale = min(width / max(source.width(), 1.0), height / max(source.height(), 1.0))
    target = QRectF(4 + (width - source.width() * scale) / 2, 4 + (height - source.height() * scale) / 2,
                    source.width() * scale, source.height() * scale)  # centred
    scene.render(painter, target, source, Qt.AspectRatioMode.KeepAspectRatio)
    painter.end()
    return pixmap


class PresetCard(QFrame):
    """One preset: its picture, title, description, difficulty, score and what is left to fill in."""
    chosen = Signal(object)  # selected by the keyboard (Tab): shown whole
    clicked = Signal(object)  # selected by the mouse: where it is
    opened = Signal(object)  # double-clicked: created
    menu_requested = Signal(object, object)  # right click: selected, then the gallery's menu at (card, global point)

    def __init__(self, preset, board, score):
        super().__init__()
        self.preset = preset
        self.setProperty("role", "card")
        self.setFixedWidth(THUMB.width() + 22)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(4)
        self.picture = QLabel()
        self.picture.setPixmap(thumbnail(board, ratio=self.devicePixelRatioF() or 1.0))
        self.picture.setFixedSize(THUMB)
        layout.addWidget(self.picture)
        layout.addWidget(plain_label(preset.text(preset.title), role="section"))
        description = plain_label(preset.text(preset.description), role="secondary")
        description.setMinimumHeight(description.fontMetrics().lineSpacing() * 3)
        description.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(description)
        to_fill = len(preset.placeholders)
        meta = [tr(PR.DIFFICULTIES.get(preset.difficulty, preset.difficulty)),
                tr("score {score}", score=score)]
        if to_fill:
            meta.append(tr("{count} to fill in", count=to_fill))
        if PR.live_text(preset):  # its last live check: ✓/✗ (nothing without one)
            meta.append(PR.live_text(preset).split(" ", 1)[0] + " " + tr("live check"))
        self.meta = plain_label(" · ".join(meta), role="secondary")
        layout.addStretch()  # (a card as high as its row: its facts at the bottom, in line with the row's others)
        layout.addWidget(self.meta)
        # Where it comes from (its hosts, the app's own, yours): one list over every host shows it on each card.
        self.where = plain_label(PR.where_short(preset), role="secondary")
        layout.addWidget(self.where)
        self.setToolTip(safe_tooltip("\n".join(preset.text(n) for n in preset.notes)))
        self.setAccessibleName(preset.text(preset.title))
        self.select(False)

    measured = None  # its size hint, until something in it changes (event)
    measured_before = None  # the size hint measured before it was forgotten (event), until check_hint looked

    def sizeHint(self):  # noqa: N802
        """As high as its wrapped description needs at the card's fixed width: the gallery's flow layout places each
        card at its size hint, which measured the description at a wrapping label's own width (about 80 characters)
        and cut its last lines. Measured once until something in the card changes: the gallery's flow layouts ask
        every card seven times while the gallery is made (a quarter of the time "New from preset…" held the window:
        with a hundred presets close to the half second a click may take)."""
        if self.measured is None:
            hint = super().sizeHint()
            layout = self.layout()
            if layout is not None and layout.hasHeightForWidth():
                hint.setHeight(max(hint.height(), layout.totalHeightForWidth(self.minimumWidth())))
            self.measured = hint
        return QSize(self.measured)

    def event(self, event):  # noqa: N802
        # (a text, a font or the style of something in it changed - Qt asks for a new layout -, or its own)
        if event.type() in (QEvent.Type.LayoutRequest, QEvent.Type.FontChange, QEvent.Type.StyleChange,
                            QEvent.Type.Polish, QEvent.Type.LanguageChange):
            if self.measured is not None and self.measured_before is None:
                self.measured_before = self.measured
                widgets.single_shot(0, self, self.check_hint)
            self.measured = None
        return super().event(event)

    def check_hint(self):
        """The hint measured anew is another than the layout was given: its row is told (updateGeometry). Qt tells
        it for a change of text, font or style, not for a polish of the card: its section's flow layout kept the
        height it had worked out from the first hint (a cache per width) and was corrected - everything below it
        moving up by 28 px - by whatever asked it next, a click's focus (GitHub CI 0.2.81, "nothing moved")."""
        old, self.measured_before = self.measured_before, None
        if old is not None and self.sizeHint() != old:
            self.updateGeometry()

    def select(self, on):
        """Drawn over the card (paintEvent), never a style of its own: a selection border changed the card's size in
        a theme whose cards have a thinner one - its description wrapped anew, its row grew, and the cards moved
        while one clicked along a row (todos 2026-11-24)."""
        self.selected = on
        self.update()

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        if getattr(self, "selected", False):
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor(theme.colors()["accent"]), 3.0)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            radius = float(min(theme.data().get("radius", 6), 12))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5), radius, radius)
            painter.end()

    def mousePressEvent(self, event):  # noqa: N802
        self.clicked.emit(self)  # (what is clicked is seen: never scrolled to)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        self.clicked.emit(self)
        self.opened.emit(self)

    def contextMenuEvent(self, event):  # noqa: N802
        self.clicked.emit(self)
        self.menu_requested.emit(self, event.globalPos())
        event.accept()

    def focusInEvent(self, event):  # noqa: N802
        # (a click's focus: the click chose it already - never scrolled; Tab: shown whole)
        (self.clicked if event.reason() in (Qt.FocusReason.MouseFocusReason, Qt.FocusReason.PopupFocusReason,
                                            Qt.FocusReason.ActiveWindowFocusReason) else self.chosen).emit(self)
        super().focusInEvent(event)


class PresetGallery(QDialog):
    """Choose a preset; created() gives (preset, values or None: fill in later on the board)."""

    def __init__(self, sai, directory=None, agent=None, policy=None, board=None, parent=None, backend_name=None,
                 host="local"):
        super().__init__(parent)
        self.sai, self.directory, self.agent, self.policy = sai, directory, agent, policy or {}
        # Where the board starts (the Board's host): its servers and profiles are offered, the demo device starts there,
        # and a preset that comes from another host is checked against it (prepare).
        self.host = host or "local"
        # One list over every host (todos 2026-11-24: "presets sollten im grunde zusammengefasst angezeigt werden ...
        # per default alle zusammen"): this machine's presets at once, each other host's as it said them last, then
        # read anew in the background (read_host_presets). {host: (documents or None - not read yet -, problems)}
        self.hosts = PR.known_hosts(sai, self.host)
        self.read = {name: PR.remembered(name) for name in self.hosts if name != "local"}
        self.reading = {name for name in self.hosts if name != "local"}
        self.catalogue, self.preparing = None, None
        self.current_board, self.backend_name = board, backend_name
        self.result_ = None  # (preset, values) once created
        self.setWindowTitle(tr("New from preset"))
        self.resize(1180, 760)
        widgets.as_large_as_window(self)  # (todos 2026-11-24: "fast so groß wie das hauptfenster und zentriert")
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Search: vpn, mcp, offline, llm, gpu…"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.host_filter = QComboBox()
        self.host_filter.setAccessibleName(tr("Host"))
        self.host_filter.setToolTip(tr("Show the presets of one host only (the app's own and yours belong to this "
                                       "computer). Every preset starts on the board's host."))
        self.host_filter.addItem(tr("All hosts"), "")
        for name in self.hosts:
            self.host_filter.addItem(tr("This machine") if name == "local" else name, name)
        self.host_filter.currentIndexChanged.connect(lambda _index: self.filter(self.search.text()))
        from . import help_view
        search_row = QHBoxLayout()
        search_row.addWidget(self.search, 1)
        search_row.addWidget(plain_label(tr("Host:"), word_wrap=False))
        search_row.addWidget(self.host_filter)
        search_row.addWidget(help_view.HelpButton("gallery.cards"))
        layout.addLayout(search_row)
        # On the left: the categories (a click shows that section of the cards: no scrolling down to find it), then
        # the chosen preset's description; on the right the cards.
        split = QSplitter(Qt.Orientation.Horizontal)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        details = QWidget()
        side = QVBoxLayout(details)
        side.setContentsMargins(0, 0, 8, 0)
        side.addWidget(plain_label(tr("Categories"), role="section"))
        self.categories = QListWidget()
        self.categories.setAccessibleName(tr("Categories"))
        self.categories.itemClicked.connect(self.show_category)
        self.categories.itemActivated.connect(self.show_category)
        side.addWidget(self.categories)
        self.title = plain_label(role="title")
        self.description = plain_label()
        self.meta = plain_label(role="secondary")
        self.where = plain_label(role="secondary")  # where it comes from, and what a start on the board's host does
        self.notes = plain_label(role="secondary")
        self.fill_in = plain_label()
        self.command = QPlainTextEdit()
        self.command.setReadOnly(True)
        self.command.setFont(MONO)
        self.command.setMaximumHeight(110)
        for widget in (self.title, self.description, self.meta, self.where, self.fill_in, self.notes):
            side.addWidget(widget)
        # A preset that practises on the emulated serial device (hardware-analysis): it starts here, on the host the
        # board starts on (sandbox-ai demo-device start there).
        self.demo_button = QPushButton(tr("Start the emulated device"))
        self.demo_button.setToolTip(tr("sandbox-ai demo-device start: the emulated serial device this preset "
                                       "practises on (port 4000), on the host the board starts on"))
        self.demo_button.clicked.connect(lambda _=False: self.start_demo_device())
        self.demo_button.hide()
        self.demo_status = plain_label(role="secondary", selectable=True)
        self.demo_status.hide()
        side.addWidget(self.demo_button)
        side.addWidget(self.demo_status)
        side.addWidget(plain_label(tr("Command line"), role="section"))
        side.addWidget(self.command)
        side.addStretch()
        # The details scroll where the dialog is lower than they need (a large font on a laptop: at most 90% of the
        # screen) - a wrapped note was squeezed and cut instead.
        side_scroll = self.details = QScrollArea()
        side_scroll.setObjectName("presetDetails")
        side_scroll.setWidgetResizable(True)
        side_scroll.setFrameShape(QFrame.Shape.NoFrame)
        side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        side_scroll.setWidget(details)
        split.addWidget(side_scroll)
        split.addWidget(self.scroll)
        split.setSizes([360, 820])
        layout.addWidget(split, 1)
        self.problem = plain_label(role="notice-warn", selectable=True)
        self.problem.hide()
        layout.addWidget(self.problem)
        self.status = plain_label(role="secondary", selectable=True)  # a host asked before the board is made
        self.status.hide()
        layout.addWidget(self.status)
        row = QHBoxLayout()
        save = QPushButton(tr("Save the board as a preset…"))
        save.setToolTip(tr("Keep the board shown now as a preset of your own, with its values and folders if you "
                           "like (never a secret)"))
        save.clicked.connect(lambda: self.save_board())
        save.setEnabled(board is not None)
        load = QPushButton(tr("Import…"))
        load.setToolTip(tr("Add a preset from a JSON file (checked: options, servers, rules; never a secret)"))
        load.clicked.connect(lambda: self.import_preset())
        self.export_button = QPushButton(tr("Export…"))
        self.export_button.setToolTip(tr("Write the selected preset to a JSON file to pass on"))
        self.export_button.clicked.connect(lambda: self.export_preset())
        self.rename_button = QPushButton(tr("Rename…"))
        self.rename_button.setToolTip(tr("Change the name, description, category and notes of your preset"))
        self.rename_button.clicked.connect(lambda: self.rename_preset())
        self.delete_button = QPushButton(tr("Delete"))
        self.delete_button.setProperty("role", "danger")
        self.delete_button.clicked.connect(lambda: self.delete_preset())
        for widget in (save, load, self.export_button, self.rename_button, self.delete_button):
            row.addWidget(widget)
        row.addWidget(help_view.HelpButton("gallery.mine"))
        row.addStretch()
        buttons = QDialogButtonBox()
        self.create_button = buttons.addButton(tr("Create"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.create_button.setProperty("role", "primary")
        self.create_button.setDefault(True)
        buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(lambda: self.create())
        buttons.rejected.connect(self.reject)
        row.addWidget(buttons)
        layout.addLayout(row)
        self.made, self.section_list, self.selected, self.queue = [], [], None, []
        self.populate()
        for name in sorted(self.reading):
            self.read_host_presets(name)

    # -- the cards --

    def read_host_presets(self, host):
        """The sandbox-ai presets of HOST (`sandbox-ai presets list --json` there), read in the background; meanwhile
        the ones it said last (or none) are shown."""
        self.reading.add(host)
        background(PR.host_documents, self.sai, host, owner=self, timeout=90,
                   done=lambda result, error: self.host_presets_read(host, result, error))

    def host_presets_read(self, host, result, error):
        self.reading.discard(host)
        if error is not None:
            kept = PR.remembered(host)
            self.read[host] = ((kept[0] if kept else []),
                               [tr("The presets of {host} could not be read: {error}", host=printable(host),
                                   error=printable_text(error)[-300:])])
        else:
            found = (list(result[0]), list(result[1]))
            if self.read.get(host) == found:
                return  # (as it said last, shown already: the cards are not made anew)
            self.read[host] = found
        # (the one chosen stays chosen, and the cards stay where they were scrolled to)
        self.populate(select=self.selected.preset.key if self.selected is not None else None,
                      keep=self.scroll.verticalScrollBar().value())

    def presets(self):
        """One catalogue over every host (PR.combined): sandbox-ai's presets of each, the app's own and yours, by
        category."""
        self.catalogue = PR.combined(self.sai, self.host, {name: found for name, found in self.read.items()
                                                           if found is not None})
        self.mine = self.catalogue.mine()
        problems, notes = list(self.catalogue.problems), []
        if problems:
            notes.append(tr("Some of your presets were left out: {problems}", problems="; ".join(problems)))
        waiting = sorted(name for name in self.reading if self.read.get(name) is None)
        if waiting:
            notes.append(tr("Reading the presets of {host}…", host=", ".join(map(printable, waiting))))
        self.problem.setText(" ".join(notes))
        self.problem.setVisible(bool(notes))
        return self.catalogue.groups()

    def shows(self, preset, text):
        """Whether PRESET is shown: it matches the search TEXT and comes from the host chosen (all: any)."""
        wanted = self.host_filter.currentData()
        return PR.matches(preset, text, self.catalogue) and (not wanted or wanted in PR.from_hosts(preset))

    def populate(self, select=None, keep=None):
        """The gallery's sections and cards made anew: every section at once, with its count; the cards of the first
        FIRST_CARDS presets (and of the one to SELECT) now, the others BATCH_CARDS at a time while the gallery is shown
        (make_next) - made in one go, a card per preset (106 and more), they held the GUI thread (R2-23). The search,
        the counts and the keys see every preset meanwhile (cards: all of them, made now)."""
        holder = QWidget()
        column = QVBoxLayout(holder)
        self.made, self.section_list, self.selected = [], [], None  # the cards shown until now go
        self.section_notes = {}  # {section key: the label under its heading (sandbox-ai's category's description)}
        self.section_presets = {}  # {section key: its presets, cards made or not}
        self.queue = []  # [(the section's cards, its flow layout, preset)] of the cards still to make
        self.generation = getattr(self, "generation", 0) + 1  # (batches of an older populate stop)
        for key, title, presets in self.presets():
            if key == PR.SAI_CATEGORY and not presets:
                continue  # a sandbox-ai without presets of its own: no empty section
            heading = section_heading(tr(title))
            described = self.catalogue.description(key)
            if described:
                heading.setToolTip(safe_tooltip(described))
                self.section_notes[key] = explanation(described)
            box = QWidget()
            flow = FlowLayout(box, spacing=10, fill=True)  # (a row of cards: one block, each as high as the row)
            cards = []
            self.queue += [(cards, flow, preset) for preset in presets]
            if key == "mine" and not presets:
                empty = plain_label(tr("None yet: “Save the board as a preset…” keeps the board shown now."),
                                    role="secondary")
                flow.addWidget(empty)
            column.addWidget(heading)
            if key in self.section_notes:
                column.addWidget(self.section_notes[key])
            column.addWidget(box)
            self.section_list.append((heading, box, cards, key))
            self.section_presets[key] = list(presets)
        column.addStretch()
        self.scroll.setWidget(holder)
        self.categories.clear()
        for heading, _box, _cards, key in self.section_list:
            item = QListWidgetItem(f"{heading.text()} ({len(self.section_presets[key])})")
            item.setData(Qt.ItemDataRole.UserRole, key)
            if key in self.section_notes:
                item.setToolTip(safe_tooltip(self.section_notes[key].text()))
            self.categories.addItem(item)
        self.fit_categories()
        self.make_cards(FIRST_CARDS)
        if select is not None:  # the card to select made now, with those before it
            while self.queue and not any(select in (c.preset.key, c.preset.id) for c in self.made):
                self.make_cards(BATCH_CARDS)
        wanted = next((c for c in self.made if select in (c.preset.key, c.preset.id)), None) or \
            (self.made[0] if self.made else None)
        if wanted is not None:
            self.choose(wanted)
        self.filter(self.search.text())
        if keep is not None:
            self.scroll.widget().layout().activate()
            self.scroll.verticalScrollBar().setValue(keep)
        elif select is None:
            self.scroll.verticalScrollBar().setValue(0)
        self.next_batch()

    def make_cards(self, count):
        """The next COUNT cards of the queue made, each shown as the search says."""
        text = self.search.text()
        for cards, flow, preset in self.queue[:count]:
            board = self.build(preset)
            card_ = PresetCard(preset, board, B.badges(board, self.policy, host=self.host)[0])
            card_.chosen.connect(self.choose)
            card_.clicked.connect(lambda chosen: self.choose(chosen, reveal=False))
            card_.opened.connect(lambda _card: self.create())
            card_.menu_requested.connect(self.card_menu)
            if not self.shows(preset, text):
                card_.setVisible(False)
            flow.addWidget(card_)
            cards.append(card_)
            self.made.append(card_)
        del self.queue[:count]

    def next_batch(self):
        if self.queue:
            generation = self.generation
            widgets.single_shot(0, self, lambda: self.generation == generation and self.make_next())

    def make_next(self):
        """One batch of the cards still to make (the event loop runs between two: the gallery answers)."""
        if not self.queue:
            return
        self.make_cards(BATCH_CARDS)
        if self.selected is None:
            visible = [c for c in self.made if not c.isHidden()]
            if visible:
                self.choose(visible[0])
        self.next_batch()

    def finish_cards(self):
        """Every card made now (what needs them all: the keys' order, a category's place)."""
        while self.queue:
            self.make_cards(len(self.queue))
        if self.selected is None:
            visible = [c for c in self.made if not c.isHidden()]
            if visible:
                self.choose(visible[0])

    @property
    def cards(self):
        """Every card of the gallery (those not made yet are made now)."""
        self.finish_cards()
        return self.made

    @property
    def sections(self):
        """[(heading, box, cards, key)] of every section, each with all its cards (made now)."""
        self.finish_cards()
        return self.section_list

    def build(self, preset, values=None):
        return PR.build(self.sai, preset, self.directory, agent=self.agent, values=values,
                        backend=self.backend_name, host=self.host)

    def visible_cards(self):
        return [c for c in self.cards if not c.isHidden()]

    def filter(self, text):
        for heading, box, cards, key in self.section_list:
            for card_ in cards:
                card_.setVisible(self.shows(card_.preset, text))
            shown = sum(self.shows(preset, text) for preset in self.section_presets[key])
            visible = bool(shown) or (key == "mine" and not text.strip()
                                      and self.host_filter.currentData() in ("", "local", None))
            heading.setVisible(visible)
            box.setVisible(visible)
            if key in self.section_notes:
                self.section_notes[key].setVisible(visible)
            for row in range(self.categories.count()):
                item = self.categories.item(row)
                if item.data(Qt.ItemDataRole.UserRole) == key:
                    item.setHidden(not visible)
                    item.setText(f"{heading.text()} ({shown})")
        self.fit_categories()
        if self.selected is None or self.selected.isHidden():
            visible = [c for c in self.made if not c.isHidden()]
            if not visible and self.queue and (text.strip() or self.host_filter.currentData()):
                # (matches among the cards not made yet: made now)
                self.finish_cards()
                visible = [c for c in self.made if not c.isHidden()]
            self.choose(visible[0] if visible else None)

    def fit_categories(self):
        """The category list as tall as its rows (at most ten): the description stays right below it."""
        rows = sum(not self.categories.item(row).isHidden() for row in range(self.categories.count()))
        height = self.categories.sizeHintForRow(0) if self.categories.count() else 20
        self.categories.setFixedHeight(max(1, min(rows, 10)) * max(height, 18) + 2 * self.categories.frameWidth() + 4)

    def show_category(self, item):
        """Scroll the cards to the section of the category clicked."""
        key = item.data(Qt.ItemDataRole.UserRole)
        if self.queue:  # (the sections above it at their full height first)
            self.finish_cards()
            self.scroll.widget().layout().activate()
        for heading, _box, _cards, section in self.section_list:
            if section == key and not heading.isHidden():
                self.scroll.verticalScrollBar().setValue(heading.y())
                return

    def menu_entries(self):
        """What a right click on a card offers: the buttons for the chosen preset, as they are enabled for it."""
        return [self.create_button, None, self.export_button, self.rename_button, self.delete_button]

    def card_menu(self, card_, point):
        from .widgets import context_menu, exec_dropped
        exec_dropped(context_menu(self, self.menu_entries()), point)

    def choose(self, card_, reveal=True):
        """CARD_ selected and shown on the left; REVEAL (the keyboard, a selection made by the gallery): its row
        scrolled into view where it is not whole - a click never scrolls (todos 2026-11-24: clicking along a row, the
        right side sometimes moved)."""
        if card_ is not None and card_ is self.selected:
            if reveal:
                self.reveal(card_)
            return
        if self.selected is not None and self.selected is not card_:
            self.selected.select(False)
        self.selected = card_
        self.create_button.setEnabled(card_ is not None)
        self.export_button.setEnabled(card_ is not None)
        self.delete_button.setEnabled(card_ is not None and card_.preset.source == "mine")
        self.rename_button.setEnabled(card_ is not None and card_.preset.source == "mine")
        if card_ is None:
            self.title.setText(tr("No preset matches"))
            for widget in (self.description, self.meta, self.where, self.notes, self.fill_in):
                widget.setText("")
            self.command.setPlainText("")
            return
        card_.select(True)
        preset = card_.preset
        board = self.build(preset)
        score = B.badges(board, self.policy, host=self.host)[0]
        category = self.catalogue.category_label(preset) if self.catalogue is not None else \
            tr(dict(PR.CATEGORIES).get(preset.category, preset.category))
        self.title.setText(preset.text(preset.title))
        self.description.setText(preset.text(preset.description))
        self.meta.setText(" · ".join([category, tr(PR.DIFFICULTIES.get(preset.difficulty, preset.difficulty)),
                                      tr("Security score: {score} of 100", score=score),
                                      *filter(None, [PR.live_text(preset)])]))
        lines = [f"{p.marker}: {preset.text(p.label)}" + (" " + tr("(optional)") if p.optional else "")
                 for p in preset.placeholders]
        self.fill_in.setText(tr("To fill in:") + "\n" + "\n".join(lines) if lines else tr("Nothing to fill in."))
        self.where.setText(PR.where_text(preset, self.host))
        self.notes.setText("\n\n".join(preset.text(n) for n in preset.notes))
        self.demo_button.setVisible(needs_demo_device(preset))
        self.demo_status.setVisible(False)
        self.command.setPlainText(B.command_line(self.sai, board))
        self.details.verticalScrollBar().setValue(0)  # another preset: its details from the top
        if reveal:
            self.reveal(card_)

    def reveal(self, card_):
        """Scroll the cards just so far that CARD_'s row is whole in view (nothing when it is: Qt's
        ensureWidgetVisible kept a 50 px margin and scrolled by each card's own height - along a row of cards of
        different heights the cards moved)."""
        box = card_.parentWidget()
        holder = self.scroll.widget()
        if box is None or holder is None or not card_.isVisibleTo(holder):
            return
        row = [c for c in box.findChildren(PresetCard) if c.isVisibleTo(holder) and c.y() == card_.y()] or [card_]
        top = card_.mapTo(holder, card_.rect().topLeft()).y()
        bottom = top + max(c.height() for c in row)
        bar, seen = self.scroll.verticalScrollBar(), self.scroll.viewport().height()
        if top < bar.value():
            bar.setValue(top)
        elif bottom > bar.value() + seen:
            bar.setValue(min(top, bottom - seen))

    def keyPressEvent(self, event):  # noqa: N802
        """Arrows move between the cards shown (also from the search box); Enter creates."""
        keys = {Qt.Key.Key_Right: 1, Qt.Key.Key_Down: 1, Qt.Key.Key_Left: -1, Qt.Key.Key_Up: -1}
        visible = self.visible_cards()
        if event.key() in keys and visible:
            index = visible.index(self.selected) if self.selected in visible else -1
            self.choose(visible[max(0, min(len(visible) - 1, index + keys[event.key()]))])
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.selected is not None:
            self.create()
            event.accept()
            return
        super().keyPressEvent(event)

    # -- the emulated device a preset practises on --

    def start_demo_device(self):
        """`sandbox-ai demo-device start` on the board's host, in the background; what it says is shown below."""
        host = self.host
        self.demo_status.setText(tr("Starting the emulated device on {host}…", host=printable(host)) if host != "local"
                                 else tr("Starting the emulated device…"))
        self.demo_status.show()
        background(self.sai.demo_device, host, "start", owner=self, work=True, source=self.demo_button, timeout=90,
                   done=lambda result, error: self.demo_started(host, result, error))

    def demo_started(self, host, result, error):
        status, out, err = widgets.outcome(result, error)
        said = printable_text((out + err).strip())[-400:]
        if host != "local":
            text = tr("The emulated device runs on {host}: {said}", host=printable(host), said=said) if status == 0 \
                else tr("The emulated device did not start on {host}: {said}", host=printable(host), said=said)
        else:
            text = tr("The emulated device runs: {said}", said=said) if status == 0 else \
                tr("The emulated device did not start: {said}", said=said)
        self.demo_status.setText(text)
        self.demo_status.setProperty("role", "notice-ok" if status == 0 else "notice-error")
        self.demo_status.style().unpolish(self.demo_status)
        self.demo_status.style().polish(self.demo_status)

    # -- creating --

    def create(self, fill_later=False):
        """The selected preset: made ready for the board's host (prepare: its ruleset from its host, what the board's
        host cannot do refused with why - in the background), its placeholders asked for (unless FILL_LATER), then
        the dialog closes. True when created now; None while a host is asked."""
        if self.selected is None or self.preparing is not None:
            return False
        preset = self.selected.preset
        if PR.needs_preparing(preset, self.host):
            self.preparing = preset.key
            self.create_button.setEnabled(False)
            self.status.setText(tr("Asking {hosts} about {name}…", name=preset.text(preset.title), hosts=", ".join(
                map(printable, dict.fromkeys([*([preset.host] if preset.rules_file else []), self.host])))))
            self.status.show()
            outcome = []
            background(PR.prepare, self.sai, preset, self.host, self.agent, owner=self, timeout=120,
                       done=lambda result, error: outcome.append(self.prepared(preset, fill_later, result, error)))
            return outcome[0] if outcome else None
        return self.made_ready(preset, fill_later)

    def prepared(self, preset, fill_later, result, error):
        self.preparing = None
        self.create_button.setEnabled(self.selected is not None)
        self.status.hide()
        if error is not None:
            warn(self, tr("Not created"), printable_text(error))
            return False
        return self.made_ready(result, fill_later)

    def made_ready(self, preset, fill_later=False):
        values = {}
        if preset.placeholders and not fill_later:
            form = PlaceholderForm(self.sai, preset, self, agent=self.agent, host=self.host, folder=self.directory)
            if widgets.AUTO_ANSWER is None and widgets.exec_dropped(form) != QDialog.DialogCode.Accepted:
                return False
            values = form.values()
        self.result_ = (preset, None if fill_later or values is None else values)
        self.accept()
        return True

    # -- the user's own --

    def save_board(self, title=None, description="", category="simple", notes=(), keep=False):
        """The board shown now as a preset of yours: TITLE and the rest given, else asked for (SavePresetDialog, which
        keeps the folders and values by default)."""
        if self.current_board is None:
            return None
        if title is None:
            dialog = SavePresetDialog(self, self.sai)
            if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
                return None
            choices = dialog.choices()
        else:
            choices = {"title": title.strip(), "description": description.strip(), "category": category,
                       "notes": list(notes), "keep": keep}
        preset = save_board_preset(self, self.sai, self.current_board, choices)
        if preset is not None:
            self.populate(select=preset.key)
        return preset

    def rename_preset(self, choices=None):
        """Change the name, description, category and notes of the selected preset of yours (asked for unless
        CHOICES); its id, options and positions stay."""
        if self.selected is None or self.selected.preset.source != "mine":
            return None
        preset = self.selected.preset
        if choices is None:
            dialog = SavePresetDialog(self, self.sai, preset, edit=True)
            if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
                return None
            choices = dialog.choices()
        try:
            changed = changed_preset(self.sai, preset, choices)
            PR.add_mine(self.sai, changed)
        except (OSError, ValueError) as exc:
            warn(self, tr("Not saved"), printable_text(exc))
            return None
        self.populate(select=changed.key)
        return changed

    def import_preset(self, path=None):
        path = path or choose_file(self, tr("Import a preset"), "preset")
        if not path:
            return None
        try:
            preset = PR.import_file(self.sai, path)
        except (OSError, ValueError) as exc:
            warn(self, tr("Not imported"), printable_text(exc))
            return None
        # A preset from elsewhere: each of its own MCP servers that reaches the network comes in only after a yes
        # for it (the user: "beim Import einzeln fragen"); the default is no, and what is left out is said.
        left = [name for name, facts in PR.networked_servers(self.sai, preset)
                if not self.include_server(preset, name, facts)]
        preset = PR.without_servers(preset, left)
        try:
            PR.add_mine(self.sai, preset)
        except (OSError, ValueError) as exc:
            warn(self, tr("Not imported"), printable_text(exc))
            return None
        self.populate(select=preset.key)
        if left:
            short_notice(self, tr("Import a preset"), tr("Imported without the MCP servers {names}: they reach the "
                                                         "network and were not confirmed.", names=", ".join(left)))
        return preset

    def include_server(self, preset, name, facts):
        """True when the human includes the imported PRESET's MCP server NAME (FACTS: networked_servers') - asked
        with what it runs, what network it has and its VPN; Leave it out is the default (Enter, Esc)."""
        text = tr("The imported preset {preset} brings its own MCP server {name}, which reaches the network.\n\n"
                  "Runs: {what}\nNetwork access: {network}\nVPN: {vpn}\n\nInclude it? Left out, the preset is "
                  "imported without it.", preset=printable(preset.title), name=printable(name), what=facts["what"],
                  network=facts["network"], vpn=facts["vpn"] or tr("none of its own (the start's, if it has one)"))
        # (never ask_first: a setting that skips questions must not include a server; Leave it out is the default)
        return widgets.choose(self, tr("MCP server {name} with network", name=printable(name)), text,
                              [("include", tr("Include it"))], cancel=tr("Leave it out")) == "include"

    def export_preset(self, path=None):
        if self.selected is None:
            return None
        preset = self.selected.preset
        if path is None:
            from .state import choose_save
            path = choose_save(self, tr("Export the preset"), f"{preset.id}.json", tr("Presets (*.json)"), "preset")
        if not path:
            return None
        try:
            PR.export(self.sai, preset, path)
        except (OSError, ValueError) as exc:
            warn(self, tr("Not exported"), printable_text(exc))
            return None
        short_notice(self, tr("Export the preset"), tr("Written: {path}", path=printable(path)))
        return path

    def delete_preset(self):
        if self.selected is None or self.selected.preset.source != "mine":
            return False
        preset = self.selected.preset
        if not ask_first(self, "preset-delete", tr("Delete"), tr("Delete your preset {name}?",
                                                                 name=printable(preset.title)), tr("Delete")):
            return False
        try:
            PR.remove_mine(self.sai, preset.id)
        except (OSError, ValueError) as exc:
            warn(self, tr("Delete"), printable_text(exc))
            return False
        self.selected = None
        self.populate()
        return True


def sandbox_place(path):
    """True for PATH that is where a sandbox sees its folders (/work, /workspaces/NAME): the agent's view of a folder,
    no folder of a machine (prerequisites.SANDBOX_PLACES)."""
    path = str(path).rstrip("/") or "/"
    return any(path == place or path.startswith(place + "/") for place in ("/work", "/workspaces"))


class PlaceholderForm(QDialog):
    """What a preset leaves to the user, one row each, with what sandbox-ai on HOST knows offered: VPN profiles
    (sandbox-ai vpn list --json there), LLM servers (sandbox-ai llm list --json there), MCP servers (this machine: the
    MCP servers page's definitions; another host: sandbox-ai mcp list --json there). Empty rows stay placeholders on
    the board ("Fill in later" leaves them all). An LLM server is offered as NAME and as NAME:MODEL for the models it
    listed; "Add a server…" registers and checks one on this machine (for AGENT: the preset's own, else the one given)
    without leaving the preset, as "New VPN profile…" does (on HOST)."""

    def __init__(self, sai, preset, parent=None, agent=None, host="local", folder=None):
        super().__init__(parent)
        self.sai, self.preset, self.fields, self.later = sai, preset, {}, False
        # The project's folder on HOST: the preset's workspace value by default (PR.workspace_markers).
        self.folder = str(folder) if folder else ""
        self.host = host or "local"
        self.agent = preset.agent or agent
        self.endpoints = {}
        self.setWindowTitle(tr("Fill in: {name}", name=preset.text(preset.title)) if self.host == "local" else
                            tr("Fill in: {name} (on {host})", name=preset.text(preset.title), host=printable(self.host)))
        self.resize(620, 120 + 70 * len(preset.placeholders))
        layout = QVBoxLayout(self)
        layout.addWidget(explanation(tr("What only you know. Left empty, a value stays a placeholder on the board "
                                        "(shown as a problem until it is filled in); an optional part is left "
                                        "out.")))
        form = QFormLayout()
        layout.addLayout(form)
        kinds = {p.kind for p in preset.placeholders}
        for placeholder in preset.placeholders:
            widget = self.field(placeholder)
            label = preset.text(placeholder.label) + (" " + tr("(optional)") if placeholder.optional else "")
            box = QWidget()
            column = QVBoxLayout(box)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(2)
            column.addWidget(widget)
            if placeholder.kind == "vpn":
                # No profile yet, or another one: made here, without leaving the preset (sandbox-ai vpn add).
                new = QPushButton(tr("New VPN profile…"))
                new.clicked.connect(lambda _=False, marker=placeholder.marker: self.new_vpn(marker))
                column.addWidget(new)
            if placeholder.kind == "llm" and self.host == "local":
                # No server yet, or another one: registered and checked here (sandbox-ai llm add, llm check); one of
                # another host is added on the Model servers page with that host chosen.
                new = QPushButton(tr("Add a server…"))
                new.setToolTip(tr("Register an LLM server of your own (sandbox-ai llm add), then check it for "
                                  "the agent (sandbox-ai llm check)"))
                new.clicked.connect(lambda _=False, marker=placeholder.marker: self.new_llm(marker))
                column.addWidget(new)
            if placeholder.hint and not COMMAND_HINT.search(str(placeholder.hint)):
                column.addWidget(plain_label(preset.text(placeholder.hint), role="secondary"))
            elif placeholder.kind == "mcp" and CATALOG_ENTRY.search(str(placeholder.hint)):
                # (the catalog entry it names is what to type: the start adds it from its catalog, asked first)
                widget.lineEdit().setPlaceholderText(CATALOG_ENTRY.search(str(placeholder.hint))[1])
            form.addRow(plain_label(label), box)
            self.fields[placeholder.marker] = widget
        buttons = QDialogButtonBox()
        create = buttons.addButton(tr("Create"), QDialogButtonBox.ButtonRole.AcceptRole)
        create.setProperty("role", "primary")
        create.setDefault(True)
        later = buttons.addButton(tr("Fill in later"), QDialogButtonBox.ButtonRole.ActionRole)
        later.setToolTip(tr("Create the board with every placeholder; fill them in on the board"))
        later.clicked.connect(self.fill_later)
        buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        host = self.host
        if "vpn" in kinds:
            background(lambda: sai.host_vpn_profiles(host), owner=self, timeout=90,
                       done=lambda result, error: self.offer("vpn", result if error is None else []))
        if "llm" in kinds:
            background(lambda: sai.host_llm_endpoints(host), owner=self, timeout=90,
                       done=lambda result, error: self.offer("llm", result if error is None else []))
        if "mcp" in kinds and host == "local":
            try:
                names = sorted(sai.mcp_definitions())
            except Exception as _exc:  # noqa: BLE001 - an mcp.json that does not load: typed in by hand
                applog.swallowed("preset_gallery", "PlaceholderForm.__init__: an mcp.json that does not load: t…", _exc)
                names = []
            self.offer("mcp", [{"name": n} for n in names])
        elif "mcp" in kinds:
            background(lambda: [{"name": row[0]} for row in sai.host_mcp_servers(host)], owner=self, timeout=90,
                       done=lambda result, error: self.offer("mcp", result if error is None else []))

    def field(self, placeholder):
        default = getattr(placeholder, "default", "")  # sandbox-ai's presets: the value's default (a port, a name)
        if getattr(placeholder, "choices", ()):  # a value of kind choice: one of a few, never typed
            combo = QComboBox()
            combo.setAccessibleName(self.preset.text(placeholder.label))
            for label, value in placeholder.choices:
                combo.addItem(self.preset.text(label), value)
            combo.setCurrentIndex(max(0, combo.findData(default)))
            return combo
        if placeholder.kind == "folder":
            if not default and self.folder and placeholder.marker in PR.workspace_markers(self.preset):
                default = self.folder  # (the workspace: the project's folder, unless another is chosen)
            return PathEdit(default, host=self.host)  # a folder of the host it starts on: its folders listed
        if getattr(placeholder, "names", "") == "secret":  # the host's secrets to choose from (names only)
            from .name_fields import NameField
            field = NameField("secret", self.sai, self.host, placeholder=tr("empty: fill in later"))
            field.setText(default)
            return field
        if getattr(placeholder, "names", "") == "image" or \
                placeholder.marker in B.image_markers(getattr(self.preset, "options", ()) or ()):
            # a service's image: your images there to choose from (none yet: where one is added), any other typed
            from .name_fields import NameField
            field = NameField("image", self.sai, self.host, placeholder=tr("empty: fill in later"))
            field.setAccessibleName(placeholder.label)
            field.setText(default)
            return field
        combo = QComboBox()
        combo.setEditable(placeholder.kind != "gpu")
        combo.addItem("")
        if placeholder.kind == "gpu":
            combo.addItems(["nvidia", "dri", "rocm"])
        if combo.isEditable():
            combo.lineEdit().setPlaceholderText(tr("empty: fill in later"))
        if placeholder.kind == "llm":
            searchable(combo)  # every NAME:MODEL of every server: a popup that scrolls, typing filters
            combo.currentTextChanged.connect(lambda text, marker=placeholder.marker: self.llm_chosen(marker, text))
        if default and (combo.isEditable() or combo.findText(default) >= 0):
            combo.setCurrentText(default)
        return combo

    def offer(self, kind, entries):
        """Fill the rows of KIND with ENTRIES (from sandbox-ai's listings); a likely one is chosen."""
        for placeholder in self.preset.placeholders:
            if placeholder.kind != kind:
                continue
            combo = self.fields[placeholder.marker]
            for entry in entries if kind == "llm" else []:
                choices = WL.placeholder_choices(entry)
                if not choices:
                    continue
                self.endpoints[entry["name"]] = entry  # by its name (NAME alone may not be offered)
                detail = WL.endpoint_detail(entry)
                agents = entry.get("agents")
                if isinstance(agents, list):
                    detail += "\n" + tr("Agents: {agents}", agents=", ".join(a for a in agents if isinstance(a, str)))
                hint = WL.agent_hint(entry, self.agent, self.sai) if self.agent else ""
                for value in choices:
                    if combo.findText(value) < 0:
                        combo.addItem(value)
                        combo.setItemData(combo.count() - 1, safe_tooltip(hint or detail),
                                          Qt.ItemDataRole.ToolTipRole)
                        if hint:  # e.g. Claude Code with a server without the Anthropic API: shown, not offered
                            widgets.set_row_enabled(combo, combo.count() - 1, False)
            if kind == "llm":  # each NAME:MODEL's traffic light: how far the research supports the model
                MPV.mark_combo(combo, self.sai, lambda index, c=combo:
                               WL.parse_value(c.itemText(index))[1].split(",")[0] or None, agent=self.agent)
            for entry in entries if kind != "llm" else []:
                name = entry.get("profile") or entry.get("name")
                if not isinstance(name, str) or combo.findText(name) >= 0:
                    continue
                detail = " · ".join(str(entry.get(k)) for k in ("type", "provider") if entry.get(k)) \
                    if kind == "vpn" else ""
                combo.addItem(name)
                combo.setItemData(combo.count() - 1, safe_tooltip(printable(detail)), Qt.ItemDataRole.ToolTipRole)
            if kind == "mcp" and not combo.currentText() and placeholder.marker == "<mcp:browser>":
                browser = next((e["name"] for e in entries if str(e.get("name", "")).lower() in PR.BROWSER_SERVERS),
                               "")
                combo.setCurrentText(browser)
            usable = [i for i in range(1, combo.count()) if widgets.row_enabled(combo, i)]
            distinct = len([e for e in self.endpoints.values() if not self.agent or WL.usable_by(e, self.agent)]) \
                if kind == "llm" else len(usable)
            if kind == "llm":  # the only server: by its name when that alone starts, else its only NAME:MODEL
                usable = [i for i in usable if ":" not in combo.itemText(i)] or (usable if len(usable) == 1 else [])
            if not combo.currentText() and distinct == 1 and usable and not placeholder.optional:
                combo.setCurrentIndex(usable[0])  # the only one there is (a server: by its name)

    def new_vpn(self, marker):
        from .vpn_page import add_profile

        host = self.host

        def added(name):
            if name:
                background(lambda: self.sai.host_vpn_profiles(host), owner=self, timeout=90,
                           done=lambda result, error: (self.offer("vpn", result if error is None else []),
                                                       self.fields[marker].setCurrentText(name)))
        add_profile(self, self.sai, added, host=host, host_label="" if host == "local" else printable(host))

    def new_llm(self, marker):
        """A model server of your own, added and checked for the agent (wizard.add_server), then chosen here."""
        from .wizard import add_server

        def added(name, _checked=None):
            if name:
                background(self.sai.llm_endpoints, owner=self, timeout=90,
                           done=lambda result, error: (self.offer("llm", result if error is None else []),
                                                       self.fields[marker].setCurrentText(name)))
        add_server(self, self.sai, self.agent, list(self.endpoints), added)

    def llm_chosen(self, marker, text):
        """An LLM server registered with a VPN brings it along: the VPN row that follows it takes it."""
        vpn = (self.endpoints.get(text.split(":", 1)[0]) or {}).get("vpn")
        for placeholder in self.preset.placeholders:
            if placeholder.follows == marker and vpn:
                self.fields[placeholder.marker].setCurrentText(str(vpn))

    def set_value(self, marker, value):
        widget = self.fields[marker]
        if isinstance(widget, PathEdit):
            widget.edit.setText(value)
        else:
            widget.setCurrentText(value)

    def accept(self):
        """Create: a folder that is the sandbox's own path (/work, /workspaces/...) is said - the launcher refused it
        ("Workspace /work does not exist"). On this machine, where it is not there, the form stays; on another host,
        which this machine cannot look at, the human decides (Use it: taken; user rule 2026-11-16)."""
        for marker, widget in self.fields.items() if not self.later else ():
            if not isinstance(widget, PathEdit):
                continue
            path = widget.edit.text().strip()
            if not path or not sandbox_place(path) or (self.host == "local" and os.path.isdir(path)):
                continue
            text = tr("{path}: this is where the sandbox sees its folder, not a folder on this computer. Choose the "
                      "project's folder here.", path=printable(path)) if self.host == "local" else \
                tr("{path}: this is where the sandbox sees its folder, not a folder on {machine}. Choose the "
                   "project's folder there.", path=printable(path), machine=printable(self.host))
            if self.host == "local":
                warn(self, tr("Fill in"), text)
            elif confirm(self, tr("Fill in"), text, tr("Use this folder"), reject=tr("Choose another")):
                continue
            widget.edit.setFocus()
            return
        super().accept()

    def values(self):
        """{placeholder: value} of the rows filled in, or None for "Fill in later"."""
        if self.later:
            return None
        found = {}
        for marker, widget in self.fields.items():
            if isinstance(widget, QComboBox) and not widget.isEditable() and isinstance(widget.currentData(), str):
                found[marker] = widget.currentData()  # (a choice: what the chosen one stands for, "" for none)
                continue
            value = widget.edit.text() if isinstance(widget, PathEdit) else widget.currentText()
            if value.strip():
                # (~ is this machine's HOME only for this machine: another host's path stays as it is there)
                found[marker] = os.path.expanduser(value.strip()) if isinstance(widget, PathEdit) and \
                    self.host == "local" else value.strip()
        return found

    def fill_later(self):
        self.later = True
        self.accept()


def section_heading(text):
    """A section's heading over the cards: underlined, with room above it (todos 2026-11-24:
    "kategorienueberschriften auf der rechten seite unterstreichen")."""
    heading = plain_label(text, role="section")
    heading.setObjectName("presetSection")
    font = heading.font()
    font.setUnderline(True)
    heading.setFont(font)
    heading.setStyleSheet("QLabel#presetSection { text-decoration: underline; padding-top: 10px; }")
    return heading


def preset_categories(sai):
    """[(key, title)] a preset of yours can be filed under: sandbox-ai's categories (development, research, llm ...) in
    the app's language where this sandbox-ai has them, else the app's own."""
    found = [(key, PR.category_text(info, "title") or key) for key, info in PR.sai_categories(sai)] if sai else []
    return found or [(key, tr(title)) for key, title in PR.CATEGORIES if key != PR.SAI_CATEGORY]


class SavePresetDialog(QDialog):
    """Save the board as a preset of yours (or, with EDIT, change the name, description, category and notes of one):
    a name, a description of several lines, its category, notes (one per line), whether the folders and the values
    filled in are kept (offered as defaults at the next use), and - for a board made from a preset of yours (PRESET) -
    whether it replaces that one."""

    def __init__(self, parent=None, sai=None, preset=None, edit=False, session=None):
        super().__init__(parent)
        self.edit = edit
        self.setWindowTitle(tr("Change the preset") if edit else tr("Save the board as a preset") if session is None
                            else tr("Save a preset from the session {name}", name=printable(session[0])))
        self.resize(560, 420)
        form = QFormLayout(self)
        self.name = QLineEdit()
        self.name.setMaxLength(80)
        self.description = QPlainTextEdit()
        self.description.setPlaceholderText(tr("What it is for, what it opens and what it needs (several lines)"))
        self.description.setMaximumHeight(110)
        self.category = QComboBox()
        for key, title in preset_categories(sai):
            self.category.addItem(title, key)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText(tr("Notes, one per line (shown with the preset)"))
        self.notes.setMaximumHeight(90)
        self.keep = QCheckBox(tr("Keep the folders (workspaces, mounts) and the values filled in"))
        self.keep.setChecked(True)
        self.keep.setToolTip(tr("Kept: at the next use each folder is offered with its path of now, to change. Not "
                                "kept: no workspaces, every folder asked for anew. Secrets are never kept."))
        self.from_session = session is not None  # (made from a session: a tick for its workspaces)
        self.workspaces = QCheckBox(tr("With its workspaces"))
        self.workspaces.setChecked(True)
        self.workspaces.setToolTip(tr("Kept: the session's workspaces are part of the preset (each as a folder to "
                                      "fill in, offered with its path of now when the folders are kept). Not kept: a "
                                      "preset for any project."))
        self.replace = QCheckBox()
        self.replacing = False  # a preset of yours the board came from: it is replaced unless unticked
        if session is not None:
            self.name.setText(str(session[0])[:80])
            self.description.setPlainText(tr("The settings of the session {name} ({agent}).", name=session[0],
                                             agent=session[1]))
        if preset is not None:
            self.name.setText(preset.text(preset.title))
            self.description.setPlainText(preset.text(preset.description))
            index = self.category.findData(preset.category)
            if index >= 0:
                self.category.setCurrentIndex(index)
            self.notes.setPlainText("\n".join(preset.text(n) for n in preset.notes))
            if not edit:  # the board came from this preset of yours: it is replaced unless unticked
                self.replace.setText(tr("Replace my preset “{name}” (the board came from it)",
                                        name=printable(preset.text(preset.title))))
                self.replace.setChecked(True)
                self.replacing = True
        form.addRow(tr("Name"), self.name)
        form.addRow(tr("Description"), self.description)
        form.addRow(tr("Category"), self.category)
        form.addRow(tr("Notes"), self.notes)
        if not edit:
            form.addRow("", self.keep)
            if session is not None:
                form.addRow("", self.workspaces)
                self.workspaces.setEnabled(bool(session[2]))
            form.addRow("", self.replace)
            self.replace.setVisible(self.replacing)
            form.addRow(explanation(tr("Secrets are never kept: a board with one is not saved. Paths of this "
                                       "computer are named in a note of the preset.")))
        buttons = QDialogButtonBox()
        buttons.addButton(tr("Save"), QDialogButtonBox.ButtonRole.AcceptRole).setDefault(True)
        buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(lambda: self.accept() if self.name.text().strip() else self.name.setFocus())
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def choices(self):
        """{title, description, category, notes, keep, replace} as filled in."""
        return {"title": self.name.text().strip(), "description": self.description.toPlainText().strip(),
                "category": self.category.currentData(),
                "notes": [line.strip() for line in self.notes.toPlainText().splitlines() if line.strip()],
                "keep": self.keep.isChecked(), "replace": self.replacing and self.replace.isChecked(),
                "workspaces": self.workspaces.isChecked() if self.from_session else None}

    def values(self):
        return self.name.text(), self.description.toPlainText(), self.category.currentData()


def save_board_preset(parent, sai, board, choices, replacing=None, host=None):
    """Keep BOARD as a preset of yours with CHOICES (SavePresetDialog.choices: title, description, category, notes,
    keep); REPLACING (a preset of yours) is replaced after asking, keeping its id. HOST: the host the board starts on
    (its paths are that host's). The preset, or None (said: refused, or not replaced)."""
    ident = None
    if replacing is not None and choices.get("replace"):
        if not ask_first(parent, "preset-replace", tr("Replace the preset"),
                         tr("Replace your preset {name} with the board shown now?",
                            name=printable(replacing.text(replacing.title))), tr("Replace")):
            return None
        ident = replacing.id
    try:
        preset = PR.from_board(sai, board, choices["title"], choices.get("description", ""),
                               choices.get("category") or "simple", ident=ident, keep=choices.get("keep", True),
                               notes=choices.get("notes", ()), host=host, workspaces=choices.get("workspaces"),
                               like=replacing if ident else None)
        PR.add_mine(sai, preset)
    except (OSError, ValueError) as exc:
        warn(parent, tr("Not saved"), printable_text(exc))
        return None
    return preset


def changed_preset(sai, preset, choices):
    """PRESET (one of yours) with the name, description, category and notes of CHOICES, checked as a stored one."""
    document = {**PR.to_document(preset), "title": choices["title"], "description": choices.get("description", ""),
                "category": choices.get("category") or preset.category,
                "notes": [str(n)[:1000] for n in choices.get("notes", [])]}
    return PR.from_document(sai, document)
