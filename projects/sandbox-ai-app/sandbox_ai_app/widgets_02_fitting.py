"""A part of widgets.py (see WIDGETS_PARTS: the parts run in its namespace, in order, as if their text stood in it). Where a dialog is placed and how it is fitted to its screen: sizes, readable labels, refits."""
from __future__ import annotations


TITLE_BAR = 32  # what a window manager's frame adds above a window, about (unknown before the window is shown)
SCREEN_MARGIN = 8
# What a window manager's title bar takes beside the title: its buttons (close, maximise, minimise), the window's icon
# and the margins, about. Qt's message box counts 50 px and the title font of its own MDI windows: under GNOME, KDE
# or Xfce a short message's box was narrower than its title, which the title bar cut ("Rename auburn-kak…").
TITLE_ROOM = 150


# The window an action was asked in while it runs (placed_over): a dialog it opens of another window - an operator
# window's action done by a button of the Sessions page - is placed over this one and on its screen (that window may
# be on another monitor than the main window, or the main window in the tray).
_placed_over = []


def grow_to_fit(widget):
    """WIDGET at least as large as its size hint now - never smaller than it is: a part put into an open dialog (the
    secret question) must not snap a dialog the human widened back to its hint (adjustSize did, class review R5-12)."""
    hint = widget.sizeHint()
    if hint.width() > widget.width() or hint.height() > widget.height():
        widget.resize(max(widget.width(), hint.width()), max(widget.height(), hint.height()))


def fit_placeholder(field, least=0):
    """A line edit of a fixed width as wide as its placeholder in the language shown (frame, margins and the clear
    button counted), at least LEAST: a fixed 150 px cut "X.Y.Z (leer: die neueste)" (class review R5-12)."""
    margins = field.textMargins()
    room = field.fontMetrics().horizontalAdvance(field.placeholderText()) + margins.left() + margins.right() + 24
    if field.isClearButtonEnabled():
        room += 20
    field.setFixedWidth(max(int(least), room))


@contextlib.contextmanager
def placed_over(window):
    """While the block runs, the dialogs opened (of whichever window) are placed over WINDOW, on its screen."""
    _placed_over.append(weakref.ref(window))
    try:
        yield window
    finally:
        _placed_over.pop()


def placing_over(widget):
    """The window of placed_over that WIDGET is placed over now, or None."""
    if not _placed_over:
        return None
    over = _placed_over[-1]()
    try:
        if over is None or not over.isVisible() or widget is over or over.isAncestorOf(widget):
            return None
    except RuntimeError:  # (deleted meanwhile)
        return None
    return over


def screen_area(widget):
    """The free area of the screen WIDGET is shown on (the screen of the window it belongs to), less a margin and
    the window manager's title bar; None without a screen."""
    parent = widget.parentWidget()
    over = placing_over(widget)
    screen = (over.screen() if over is not None else None) or \
        (parent.window().screen() if parent is not None else None) or widget.screen() or QApplication.primaryScreen()
    if screen is None:
        return None
    return screen.availableGeometry().adjusted(SCREEN_MARGIN, SCREEN_MARGIN + TITLE_BAR, -SCREEN_MARGIN,
                                                -SCREEN_MARGIN)


def title_width(widget):
    """The width a window needs for its title WIDGET.windowTitle() to be read whole in a window manager's title bar:
    the title in a bold font a little larger than the window's own, and TITLE_ROOM beside it."""
    title = widget.windowTitle()
    if not title:
        return 0
    font = QFont(widget.font())
    font.setBold(True)
    if font.pointSizeF() > 0:
        font.setPointSizeF(font.pointSizeF() * 1.1)
    elif font.pixelSize() > 0:
        font.setPixelSize(round(font.pixelSize() * 1.1))
    return QFontMetrics(font).horizontalAdvance(title) + TITLE_ROOM


def make_readable(dialog):
    """DIALOG (about to be shown) as wide as its window title needs (title_width), within its screen and its own
    maximum: a short message's box, an input dialog, were as narrow as their text, and the title bar cut the title.
    An input dialog's question wraps where it would be wider than the screen (a phone's): it was cut off instead; a
    row of buttons too wide stands one below the other. A message box is widened through a spacer across its grid (it
    sizes itself from its layout when it is shown), its text never wider than the screen."""
    area = screen_area(dialog)
    room = area.width() if area is not None and area.width() >= 200 else None
    want = max(title_width(dialog), least_width(dialog))
    if room is not None:
        want = min(want, room - 4)  # (a layout that wraps a label may add a pixel to the minimum it is given)
    from PySide6.QtWidgets import QInputDialog
    if room is not None:
        if isinstance(dialog, QInputDialog):
            for label in dialog.findChildren(QLabel):
                if not label.wordWrap() and label.sizeHint().width() > room - 40:
                    label.setWordWrap(True)
                    label.setMaximumWidth(room - 40)  # (a wrapped label's own width would still be its longest)
        # A row of buttons wider than the screen (three long German ones on a phone): one below the other.
        for row in dialog.findChildren(QDialogButtonBox):
            if row.orientation() == Qt.Orientation.Horizontal and row.sizeHint().width() > room - 40:
                row.setOrientation(Qt.Orientation.Vertical)
    if isinstance(dialog, QMessageBox):
        label = dialog.findChild(QLabel, "qt_msgbox_label")
        if label is None:
            return
        # The text never wider than the screen leaves it beside the icon and the margins (Qt sizes a box by the
        # whole screen: on a phone it reached past the edge). The box at least as wide as its title needs: a spacer
        # across its grid (a minimum on the text instead would replace what its lines need, and Qt then neither
        # wraps nor shows them whole).
        beside = max(0, dialog.sizeHint().width() - label.sizeHint().width())
        if room is not None:
            label.setMaximumWidth(max(80, room - beside))
        layout = dialog.layout()
        spacer = getattr(dialog, "_title_room", None)
        if spacer is None and isinstance(layout, QGridLayout):
            spacer = dialog._title_room = QSpacerItem(0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Minimum)
            layout.addItem(spacer, layout.rowCount(), 0, 1, max(1, layout.columnCount()))
        if spacer is not None:
            spacer.changeSize(max(0, want - layout.contentsMargins().left() - layout.contentsMargins().right()), 0,
                              QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Minimum)
            layout.invalidate()
        return
    want = min(want, dialog.maximumWidth())
    if dialog.minimumWidth() < want:
        dialog.setMinimumWidth(want)
    if dialog.width() < want:
        dialog.resize(want, dialog.height())


def fit_height(dialog):
    """DIALOG (shown) as high as its layout needs at its width, within its screen: a dialog sized before its
    wrapping texts (a note, a warning) were laid out at its final width cut their last lines."""
    try:
        layout = dialog.layout()
        if layout is None or not dialog.isVisible() or not layout.hasHeightForWidth():
            return
        need = layout.totalHeightForWidth(dialog.width())
    except RuntimeError:  # (deleted meanwhile)
        return
    area = screen_area(dialog)
    if area is not None:
        need = min(need, area.height())
    if need > dialog.height():
        dialog.resize(dialog.width(), need)


def fit_on_screen(widget):
    """WIDGET (a dialog about to be shown) no larger than the free area of its screen (the screen of the window it
    belongs to) and inside it: a dialog sized for its content reached past the screen's edge, its buttons out of
    reach. Its minimum size gives way where it must."""
    area = screen_area(widget)
    if area is None or area.width() < 200 or area.height() < 150:
        return
    width, height = min(widget.width(), area.width()), min(widget.height(), area.height())
    if widget.minimumWidth() > width:
        widget.setMinimumWidth(width)
    if widget.minimumHeight() > height:
        widget.setMinimumHeight(height)
    if (width, height) != (widget.width(), widget.height()):
        widget.resize(width, height)
    x = min(max(widget.x(), area.left()), area.right() - width + 1)
    y = min(max(widget.y(), area.top()), area.bottom() - height + 1)
    if (x, y) != (widget.x(), widget.y()):
        widget.move(x, y)


# -- the size and place of every dialog and extra window (one rule: dialog_rule) --

DIALOG_LEAST = 420  # px: the least width of a dialog, a question (more with a larger font: LEAST_CHARS)
LEAST_CHARS = 52  # characters of the dialog's font: the least width with a larger font
NAME_CHARS = 40  # a text field alone in its row (a name, a path) shows about this many characters
SHARED_CHARS = 16  # a text field that shares its row with others (a host and its port)
READABLE_CHARS = 80  # a long text wraps at about this many characters (Qt's own measure for a wrapping label)
BREAK_WORD = 40  # a word longer than this (a path, a URL) may break after its separators
BREAK_AFTER = "/\\._-?=:,@+"
ZERO_WIDTH_SPACE = "\u200b"
SCREEN_SHARE = 0.9  # the most of its screen's free area a dialog takes; beyond that its content scrolls
SMALL_SCREEN = 800  # px: on a smaller screen (a phone) a dialog may take all of the free area
LARGE_SHARE = 0.7  # a dialog wider or higher than this share of the screen: at its window's top left, not centred
LARGE_INSET = 24  # px: a large dialog's place inside its window's top left corner
ANSWER_WITHIN = 1.0  # s: the window manager answers a resize refit asked for within this (ContentFollower)
REFUSALS_MOST = 12  # the sizes of one showing of a dialog the window manager may refuse before refit asks no more
MOVED = 24  # px: a dialog this far from where it was placed (or sized this much otherwise) was moved by the human
PLACES = {}  # the dialog's key (place_key) -> QRect: where the human moved or sized it, for this app session
UNLIMITED = (1 << 24) - 1  # QWIDGETSIZE_MAX
WINDOW_SHARE = 0.92  # a dialog one works in beside the window (the preset gallery): this share of that window's size


def as_large_as_window(dialog, share=WINDOW_SHARE):
    """DIALOG opens almost as large as the window it is opened from (SHARE of its size; at least what it needs, at most
    SCREEN_SHARE of its screen) and centred over it, also when it is large (todos 2026-11-24: the presets window "fast
    so groß wie das hauptfenster und zentriert")."""
    dialog.setProperty("windowShare", float(share))


def window_share_size(dialog):
    """The size as_large_as_window gives DIALOG (None: not asked for, or no window it is opened from)."""
    share = dialog.property("windowShare")
    anchor = anchor_of(dialog) if share else None
    if anchor is None:
        return None
    size = QWidget.size(anchor)
    return QSize(int(size.width() * float(share)), int(size.height() * float(share)))


def own_rule(dialog):
    """Whether DIALOG takes the whole rule (its texts, fields, size and place): a window of its own, not Qt's file,
    colour or font dialog (a native one is no widget at all) and no popup."""
    from PySide6.QtWidgets import QColorDialog, QFileDialog, QFontDialog
    if isinstance(dialog, (QFileDialog, QColorDialog, QFontDialog)) or not dialog.isWindow():
        return False
    return dialog.windowType() not in (Qt.WindowType.Popup, Qt.WindowType.ToolTip, Qt.WindowType.SplashScreen)


def least_width(dialog):
    """The least width of DIALOG: DIALOG_LEAST, more with a larger font (LEAST_CHARS of it)."""
    return max(DIALOG_LEAST, LEAST_CHARS * max(1, dialog.fontMetrics().averageCharWidth()))


def screen_limit(dialog):
    """The most a dialog may take of its screen: (width, height), SCREEN_SHARE of its free area (all of it on a
    small screen, a phone's); None without a screen."""
    area = screen_area(dialog)
    if area is None or area.width() < 200 or area.height() < 150:
        return None
    if area.width() < SMALL_SCREEN:
        return area.width(), area.height()
    return int(area.width() * SCREEN_SHARE), int(area.height() * SCREEN_SHARE)


def breakable(text, rich=False):
    """TEXT with a zero-width space after the separators (BREAK_AFTER) of each word longer than BREAK_WORD - a path,
    a URL - so that a wrapping label breaks it there instead of growing as wide as the word; RICH: TEXT is markup,
    whose tags and entities are left as they are."""
    def words(part):
        return re.sub(r"\S{%d,}" % (BREAK_WORD + 1),
                      lambda m: "".join(c + ZERO_WIDTH_SPACE if c in BREAK_AFTER else c for c in m.group(0)).rstrip(
                          ZERO_WIDTH_SPACE), part)
    if ZERO_WIDTH_SPACE in text:
        return text
    if not rich:
        return words(text)
    return "".join(part if part.startswith("<") else re.sub(r"[^&]+|&\w+;|&#\d+;|&", lambda m: m.group(0) if
                                                            m.group(0).startswith("&") else words(m.group(0)), part)
                   for part in re.split(r"(<[^>]*>)", text))


def readable_labels(dialog):
    """The labels of DIALOG wrap at a readable width: a text longer than READABLE_CHARS wraps (at about that width:
    Qt's own measure for a wrapping label), and a long word in it (a path, a URL) breaks after its separators instead
    of making the dialog as wide as the word. A label whose text can be selected keeps its words (a copied path must
    stay the path); a message box's text is the box's own."""
    for label in dialog.findChildren(QLabel):
        if label.objectName().startswith("qt_msgbox") or getattr(label, "elides", False) or \
                isinstance(label, ElidedLabel) or label.pixmap() is not None and not label.pixmap().isNull():
            continue
        text = label.text()
        if not text:
            continue
        rich = label.textFormat() == Qt.TextFormat.RichText or \
            label.textFormat() == Qt.TextFormat.AutoText and QtGui.Qt.mightBeRichText(text)
        metrics = label.fontMetrics()
        readable = READABLE_CHARS * max(1, metrics.averageCharWidth())
        if not label.wordWrap() and label.sizeHint().width() > readable:
            label.setWordWrap(True)
        if label.wordWrap() and not label.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse \
                and re.search(r"\S{%d,}" % (BREAK_WORD + 1), text):
            shown = breakable(text, rich)
            if shown != text:
                label.setText(shown)


def wrapped_lines(text, metrics, width):
    """TEXT broken at its spaces into lines of at most WIDTH pixels in METRICS (a word longer stays whole)."""
    lines = []
    for paragraph in str(text).split("\n"):
        line = ""
        for word in paragraph.split(" "):
            joined = f"{line} {word}" if line else word
            if line and metrics.horizontalAdvance(joined) > width:
                lines.append(line)
                line = word
            else:
                line = joined
        lines.append(line)
    return "\n".join(lines)


def readable_buttons(dialog):
    """The check boxes and radio buttons of DIALOG with a text longer than READABLE_CHARS: on lines of about that
    width (a QCheckBox keeps its text on one line and made a dialog wider than the screen with a large font). Its
    one-line text stays its accessible name and its property "wholeText"."""
    from PySide6.QtWidgets import QRadioButton
    for box in dialog.findChildren(QAbstractButton):
        if not isinstance(box, (QCheckBox, QRadioButton)) or getattr(box, "wraps", False) or "\n" in box.text():
            continue
        metrics = box.fontMetrics()
        readable = READABLE_CHARS * max(1, metrics.averageCharWidth())
        if metrics.horizontalAdvance(box.text()) > readable:
            button_lines(box, readable)


def narrow(dialog, room):
    """DIALOG's content made narrower where it needs more width than ROOM (pixels: the most its screen gives it) - a
    form's long labels above their fields instead of beside them (QFormLayout.WrapLongRows), then a check box's long
    text on lines that fit beside its form's labels. It was cut at the dialog's right edge instead (the VPN profile's
    Tailscale options with the largest reading font). True if anything changed."""
    from PySide6.QtWidgets import QFormLayout
    layout = dialog.layout()
    if layout is None:
        return False
    layout.activate()
    if dialog.sizeHint().width() <= room:
        return False
    changed = False
    for form in dialog.findChildren(QFormLayout):
        if form.rowWrapPolicy() == QFormLayout.RowWrapPolicy.DontWrapRows:
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            changed = True
    layout.activate()
    if dialog.sizeHint().width() > room:
        changed = flow_rows(dialog, room) or changed
        layout.activate()
    over = dialog.sizeHint().width() - room
    if over > 0:
        for box in dialog.findChildren(QAbstractButton):
            if isinstance(box, QCheckBox) and box.isVisibleTo(dialog) and box.sizeHint().width() > over + 120:
                before = box.text()
                button_lines(box, box.sizeHint().width() - over - 40)
                changed = changed or box.text() != before
        layout.activate()
    return changed


def flow_rows(dialog, room):
    """The rows of DIALOG (a QHBoxLayout of buttons and fields, in a box layout) wider than ROOM: their widgets in a
    row that wraps instead (FlowLayout) - a row of seven German buttons with the largest reading font was wider than
    the screen, and the dialog, held at the screen's width, cut them. True if any was."""
    from PySide6.QtWidgets import QBoxLayout
    changed = False
    margins = dialog.layout().contentsMargins()
    for row in dialog.findChildren(QHBoxLayout):
        holder = row.parent()
        if not isinstance(holder, QBoxLayout) or holder.indexOf(row) < 0 or \
                row.sizeHint().width() <= room - margins.left() - margins.right():
            continue
        items = [row.itemAt(i) for i in range(row.count())]
        if any(item.layout() is not None for item in items):
            continue  # (a row of rows: left as it is)
        index = holder.indexOf(row)
        box = QWidget()
        box.setObjectName("flowedRow")
        flow = FlowLayout(box)
        for item in items:
            if item.widget() is not None:
                flow.addWidget(item.widget())  # (taken from the row, shown or hidden as it was)
        while row.count():
            row.takeAt(0)
        holder.removeItem(row)
        row.deleteLater()
        holder.insertWidget(index, box)
        changed = True
    if changed:
        wide_fields(dialog)  # (a field that shared its row stands alone on a line of its own now: 40 characters)
    return changed


def button_lines(box, width):
    """BOX (a check box or radio button) with its text on lines of at most about WIDTH pixels; its one-line text stays
    its accessible name and its property "wholeText"."""
    whole = box.property("wholeText") or box.text()
    if getattr(box, "wraps", False) or "\n" in whole:
        return
    box.setProperty("wholeText", whole)
    if not box.accessibleName():
        box.setAccessibleName(whole.replace("&&", "\0").replace("&", "").replace("\0", "&"))
    metrics = box.fontMetrics()
    box.setText(wrapped_lines(whole, metrics, max(width, 12 * max(1, metrics.averageCharWidth()))))


def shares_row(field):
    """Whether FIELD stands in a row with other fields (a host and its port), not alone in it (a name)."""
    from PySide6.QtWidgets import QAbstractSpinBox, QBoxLayout, QFormLayout
    widget, holder = field, None
    while holder is None and widget.parentWidget() is not None and not widget.isWindow():
        parent = widget.parentWidget()
        holder = owning_layout(parent.layout(), widget) if parent.layout() is not None else None
        if holder is None:
            widget = parent  # (FIELD in a widget of its own: a path field with its button)
    if holder is None or isinstance(holder, QFormLayout):
        return False
    inputs = (QLineEdit, QAbstractSpinBox, QComboBox)
    if isinstance(holder, QBoxLayout):
        if holder.direction() not in (QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.RightToLeft):
            return False
        others = [holder.itemAt(i).widget() for i in range(holder.count())]
    elif isinstance(holder, QGridLayout):
        row = holder.getItemPosition(holder.indexOf(widget))[0]
        others = [item.widget() for item in (holder.itemAtPosition(row, column)
                                             for column in range(holder.columnCount())) if item is not None]
    else:
        return False
    return any(isinstance(other, inputs) and other is not widget and not other.isHidden() for other in others)


def owning_layout(layout, widget):
    """The layout (LAYOUT or one inside it) that holds WIDGET itself; None."""
    if layout.indexOf(widget) >= 0:
        return layout
    for index in range(layout.count()):
        inner = layout.itemAt(index).layout()
        if inner is not None:
            found = owning_layout(inner, widget)
            if found is not None:
                return found
    return None


def field_least(field):
    """The least width of the text field FIELD: NAME_CHARS of its font alone in its row, SHARED_CHARS beside other
    fields; 0 for one that is no field of its own (a spin box's, a combo box's), one given a width of its own (a
    maximum, a fixed size policy) or one in a list."""
    from PySide6.QtWidgets import QAbstractSpinBox
    parent = field.parentWidget()
    if isinstance(parent, (QAbstractSpinBox, QComboBox)) or field.maximumWidth() < UNLIMITED or \
            field.sizePolicy().horizontalPolicy() in (QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Maximum):
        return 0
    while parent is not None and not parent.isWindow():
        if isinstance(parent, QAbstractItemView):
            return 0
        parent = parent.parentWidget()
    metrics = field.fontMetrics()
    frame = max(0, QLineEdit.sizeHint(field).width() - 17 * metrics.horizontalAdvance("x"))
    return (SHARED_CHARS if shares_row(field) else NAME_CHARS) * max(1, metrics.averageCharWidth()) + frame


def wide_fields(dialog):
    """The text fields of DIALOG at least field_least wide (within its screen): a name field shows about 40
    characters - the file manager's New folder showed 17."""
    limit = screen_limit(dialog)
    for field in dialog.findChildren(QLineEdit):
        least = field_least(field)
        if limit is not None:
            least = min(least, limit[0] - 160)
        if least > 0 and field.minimumWidth() < least:
            field.setMinimumWidth(least)


def scroll_contents(dialog):
    """DIALOG's contents (all but the row of buttons at its bottom) in a scroll area of their own: they need more
    height than its screen has, and the buttons stay in reach below. Once."""
    layout = dialog.layout()
    if layout is None or dialog.property("scrolledContents") or isinstance(dialog, QMessageBox):
        return False
    count = layout.count()
    last = layout.itemAt(count - 1) if count else None
    if last is None:
        return False
    holder = last.widget() or last.layout()
    rows = [holder] if isinstance(holder, QDialogButtonBox) else \
        (holder.findChildren(QDialogButtonBox) if isinstance(holder, QWidget) else [])
    in_layout = last.layout() is not None and any(isinstance(last.layout().itemAt(i).widget(),
                                                             (QDialogButtonBox, QAbstractButton))
                                                  for i in range(last.layout().count()))
    if not rows and not in_layout:
        return False
    margins = layout.contentsMargins()
    inner = QWidget()
    inner.setObjectName("scrolledContents")
    inner.setLayout(layout)  # (takes the layout and its widgets from the dialog)
    item = layout.takeAt(layout.count() - 1)
    layout.setContentsMargins(0, 0, 0, 0)
    area = QScrollArea()
    area.setObjectName("dialogScroll")
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    area.setWidget(inner)
    outer = QVBoxLayout(dialog)
    outer.setContentsMargins(margins)
    outer.addWidget(area, 1)
    if item.widget() is not None:
        outer.addWidget(item.widget())
    elif item.layout() is not None:
        row = item.layout()
        row.setParent(None)
        outer.addLayout(row)
    dialog.setProperty("scrolledContents", True)
    return True


def needed_height(dialog, width):
    """The height DIALOG's layout needs at WIDTH (its wrapping texts laid out there); without a layout its size hint,
    or - nothing in it, no hint - the height it has (never 0 px: Qt shows no window of no size, so such a dialog was
    never on the screen and blocked no window while it counted as shown)."""
    layout = dialog.layout()
    if layout is None:
        hint = dialog.sizeHint().height()
        return hint if hint > 0 else max(dialog.height(), 1)
    layout.activate()
    if layout.hasHeightForWidth():
        return max(layout.totalHeightForWidth(width), layout.totalMinimumSize().height())
    return max(layout.totalSizeHint().height(), layout.totalMinimumSize().height())


def fit_size(dialog):
    """DIALOG (about to be shown) as large as its content needs - its size hint, its least width (least_width), its
    title (title_width), its wrapping texts at that width - and at most SCREEN_SHARE of its screen; contents that
    need more height than that scroll (scroll_contents), its buttons stay below. A message box sizes itself (Qt):
    make_readable gives it its least width."""
    if isinstance(dialog, QMessageBox):
        return
    limit = screen_limit(dialog)
    layout = dialog.layout()
    if layout is not None:
        layout.activate()
    if limit is not None:
        narrow(dialog, limit[0])
    hint = dialog.sizeHint().expandedTo(dialog.minimumSizeHint())
    # The size its code gave it is kept (it may be larger than its hint: a list's room); the one Qt gave it before
    # the texts above were wrapped is not (a long line made an input dialog as wide as the screen).
    given = QWidget.size(dialog) if dialog.testAttribute(Qt.WidgetAttribute.WA_Resized) else QSize(0, 0)
    given = window_share_size(dialog) or given  # (as large as the window it is opened from: as_large_as_window)
    if not isinstance(dialog.property("ruleGiven"), QSize):  # (refit sizes it from the same base later)
        dialog.setProperty("ruleGiven", QSize(given))
    # (its title too: an input dialog's layout sets its minimum size from its contents when it is activated, so the
    # minimum make_readable gave it for its title was gone - "Hardware-Limits von NAME" was cut in its title bar)
    width = max(given.width(), hint.width(), min(max(least_width(dialog), title_width(dialog)), dialog.maximumWidth()))
    if limit is not None:
        width = min(width, limit[0])
    height = max(given.height(), needed_height(dialog, width))
    if limit is not None and height > limit[1]:
        least = layout.totalMinimumSize().height() if layout is not None else 0
        if layout is not None and layout.hasHeightForWidth():
            least = max(least, layout.totalHeightForWidth(width))
        if least > limit[1] and scroll_contents(dialog):
            dialog.layout().activate()
        height = limit[1]
    if limit is not None:
        if dialog.minimumWidth() > limit[0]:
            dialog.setMinimumWidth(limit[0])
        if dialog.minimumHeight() > limit[1]:
            dialog.setMinimumHeight(limit[1])
    width, height = min(width, dialog.maximumWidth()), min(height, dialog.maximumHeight())
    if (width, height) != (dialog.width(), dialog.height()):
        dialog.resize(width, height)


def place_key(window):
    """What a dialog is remembered by (PLACES): its class; a plain dialog, message box or input dialog also by its
    title (each question is another)."""
    from PySide6.QtWidgets import QInputDialog
    kind = type(window)
    key = f"{kind.__module__}.{kind.__qualname__}"
    if kind in (QDialog, QMessageBox, QInputDialog, MessageDialog, QWidget):
        key += "|" + window.windowTitle()
    return key + "|" + window.objectName()


def anchor_of(window):
    """The window WINDOW is placed over: the window of its parent, else the app's active window (the one it was
    opened from); None."""
    parent = window.parentWidget()
    anchor = placing_over(window) or (parent.window() if parent is not None else QApplication.activeWindow())
    if anchor is window or anchor is None or not anchor.isVisible():
        return None
    return anchor


def placement(window, size=None):
    """Where WINDOW (of SIZE, default its own) goes by the rule: a small or medium one centred over the window that
    opened it (anchor_of), a large one (wider or higher than LARGE_SHARE of the screen) at that window's top left,
    LARGE_INSET inside; without such a window, the same on the screen; always inside the screen's free area. Returns
    a QPoint (None without a screen)."""
    area = screen_area(window)
    if area is None:
        return None
    size = size or QWidget.size(window)
    anchor = anchor_of(window)
    over = anchor.frameGeometry() if anchor is not None else area
    if anchor is not None and not over.intersects(area):
        over = area
    large = size.width() > area.width() * LARGE_SHARE or size.height() > area.height() * LARGE_SHARE
    if large and not window.property("windowShare"):  # (as_large_as_window: centred over its window all the same)
        x, y = over.left() + LARGE_INSET, over.top() + LARGE_INSET
    else:
        x, y = over.center().x() - size.width() // 2, over.center().y() - size.height() // 2
    return inside(area, QPoint(x, y), size)


def inside(area, point, size):
    """POINT moved so that a window of SIZE there lies inside AREA (its top left corner first)."""
    x = max(area.left(), min(point.x(), area.right() - size.width() + 1))
    y = max(area.top(), min(point.y(), area.bottom() - size.height() + 1))
    return QPoint(x, y)


def place(window):
    """WINDOW (being shown) where the rule puts it (placement) - or, when the human moved or sized it earlier in this
    app session, where they left it (PLACES), its size never below what it needs nor beyond its screen."""
    try:
        area = screen_area(window)
        if area is None:
            return
        kept = PLACES.get(place_key(window))
        if kept is not None:
            limit = screen_limit(window) or (area.width(), area.height())
            size = kept.size().expandedTo(window.minimumSizeHint()).expandedTo(window.minimumSize())
            size = QSize(min(size.width(), limit[0], window.maximumWidth()),
                         min(size.height(), limit[1], window.maximumHeight()))
            own = QWidget.size(window)
            if abs(size.width() - own.width()) > MOVED or abs(size.height() - own.height()) > MOVED:
                window.setProperty("humanSize", QSize(size))  # (refit keeps it where it is larger than needed)
            if not isinstance(window, QMessageBox) and size != own:
                window.resize(size)
            point = inside(area, kept.topLeft(), QWidget.size(window))
        else:
            point = placement(window)
        if point is None:
            return
        if point != window.pos():
            window.move(point)
        window.setProperty("placedAt", QRect(window.pos(), QWidget.size(window)))
    except RuntimeError:  # (deleted meanwhile)
        pass


def keep_place(window):
    """WINDOW (being hidden) moved or sized by the human from where the rule placed it: remembered for this app
    session (PLACES), so that it opens there again."""
    try:
        placed = window.property("placedAt")
        if not isinstance(placed, QRect):
            return
        now = QRect(window.pos(), QWidget.size(window))
        moved = (now.topLeft() - placed.topLeft()).manhattanLength() > MOVED
        sized = abs(now.width() - placed.width()) > MOVED or abs(now.height() - placed.height()) > MOVED
        if moved or sized:
            PLACES[place_key(window)] = now
    except RuntimeError:  # (deleted meanwhile)
        pass


def dialog_rule(dialog):
    """The one rule for every dialog, message box and input dialog (DIALOG, about to be shown; fitting_dialogs
    applies it to each, so a new one follows it too): its texts wrap at a readable width (readable_labels), a long
    check box's text is on lines (readable_buttons), a text field shows about 40 characters (wide_fields), it is at
    least DIALOG_LEAST and its title wide (make_readable), as large as its content needs and at most SCREEN_SHARE of
    its screen, scrolling beyond (fit_size). place() then puts it where it belongs once its size is known."""
    if not own_rule(dialog):
        fit_on_screen(dialog)
        return
    dialog.ensurePolished()  # (its theme's fonts and paddings: what it needs is measured with them)
    readable_labels(dialog)
    readable_buttons(dialog)
    wide_fields(dialog)
    make_readable(dialog)
    fit_size(dialog)


def window_rule(window):
    """The rule for an extra window that is no dialog (the log window, a video, a browser): at most SCREEN_SHARE of
    its screen, placed by the rule (place) when it is first shown - afterwards it stays where the human leaves it."""
    try:
        if window.property("placedAt") is not None:
            return
        limit = screen_limit(window)
        if limit is not None:
            width, height = min(window.width(), limit[0]), min(window.height(), limit[1])
            if window.minimumWidth() > width:
                window.setMinimumWidth(width)
            if window.minimumHeight() > height:
                window.setMinimumHeight(height)
            if (width, height) != (window.width(), window.height()):
                window.resize(width, height)
        place(window)
    except RuntimeError:  # (deleted meanwhile)
        pass


def within_limit(dialog):
    """DIALOG (shown) still at most SCREEN_SHARE of its screen: what it got after it was sized (its [x]'s room at the
    top, a row shown, a text read in the background) made it higher than that - its content scrolls then, its
    buttons stay below."""
    limit = screen_limit(dialog)
    layout = dialog.layout()
    if limit is None or layout is None or isinstance(dialog, QMessageBox):
        return
    size = QWidget.size(dialog)
    if size.width() <= limit[0] and size.height() <= limit[1]:
        return
    need = layout.totalMinimumSize().height()
    if layout.hasHeightForWidth():
        need = max(need, layout.totalHeightForWidth(min(size.width(), limit[0])))
    if need > limit[1] and scroll_contents(dialog):
        dialog.layout().activate()
        follow_content(dialog)
    if dialog.minimumWidth() > limit[0]:
        dialog.setMinimumWidth(limit[0])
    if dialog.minimumHeight() > limit[1]:
        dialog.setMinimumHeight(limit[1])
    dialog.resize(min(size.width(), limit[0]), min(size.height(), limit[1]))


def after_shown(dialog):
    """DIALOG, shown: as high as its wrapping texts need at its final width (fit_height), and placed again when its
    size changed since it was placed (its own code, a text laid out) while it stays where it was put."""
    try:
        if dialog.layout() is not None:
            dialog.layout().activate()  # (a layout request still waiting: the minimum size it sets, now)
        fit_height(dialog)
        within_limit(dialog)
        placed = dialog.property("placedAt")
        if isinstance(placed, QRect) and placed.topLeft() == dialog.pos() and placed.size() != QWidget.size(dialog):
            place(dialog)
        # (and as it is laid out now, at its final width and in its theme: what fit_size measured before it was
        # shown can be more than it needs - the team's start opened as high as the screen, scrolling, for 560 px)
        refit(dialog)
    except RuntimeError:  # (deleted meanwhile)
        pass


# (not its paint: a label measured as it is first drawn - scrolled into view - moved what lies below it then; a text
# set later is measured by its dialog's refit, or the panel's fit_labels)
LABEL_EVENTS = (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.FontChange)


class LabelFollower(QObject):
    """Keeps the word-wrapped labels it watches (an event filter on each of them alone) as high as their text needs
    at their width (form_label_height) - where no dialog holds them: the Board's properties."""

    def eventFilter(self, watched, event):  # noqa: N802
        if event.type() in LABEL_EVENTS and isinstance(watched, QLabel):
            form_label_height(watched)
        return False


_SHOT = QEvent.Type(QEvent.registerEventType())  # the event of a 0 ms single_shot (_Shot)
_LET_GO = QEvent.Type(QEvent.registerEventType())  # the event that lets go of the callables of single shots that ran
_RAN = []  # the callables of single shots that ran, let go of in a later turn (_Shot.fire)
_RELEASER = []  # the QObject that lets go of them (made with the first)


class _Releaser(QObject):
    def event(self, event):
        if event.type() != _LET_GO:
            return super().event(event)
        ran = _RAN[:]
        _RAN.clear()
        del ran  # (what they held goes now: a page, a command - outside any shot of theirs)
        return True


class _Shot(QObject):
    """One single_shot: a child of its context (gone with it, and its callable with it), with no connection that holds
    the callable (a Qt connection lets go of it as the shot is deleted: when that was the last reference to the context,
    the context was deleted from inside its own child's destructor - a crash, test_ui_background's stopped command). A
    0 ms one is posted an event of its own (_SHOT), delivered where QTimer.singleShot(0, context, function)'s queued
    call is, in the order of the posted events (sendPostedEvents runs it too); a later one takes a timer of its own.
    The callable that ran is let go of in a later turn, by _Releaser, never inside the shot."""

    def __init__(self, context, function, ms):
        super().__init__(context)
        self.function = function
        if ms <= 0:
            QApplication.postEvent(self, QEvent(_SHOT))
        else:
            self.startTimer(int(ms))

    def event(self, event):
        if event.type() != _SHOT:
            return super().event(event)
        self.fire()
        return True

    def timerEvent(self, event):  # noqa: N802 - Qt's name
        self.killTimer(event.timerId())
        self.fire()

    def fire(self):
        function, self.function = self.function, None
        if function is None:
            return
        self.deleteLater()
        try:
            function()
        finally:
            _RAN.append(function)
            if len(_RAN) == 1:
                if not _RELEASER:
                    _RELEASER.append(_Releaser())
                QApplication.postEvent(_RELEASER[0], QEvent(_LET_GO))


def single_shot(ms, context, function):
    """FUNCTION() once, MS milliseconds from now, unless CONTEXT (a QObject) went meanwhile: QTimer.singleShot(ms,
    context, function) as it is meant - PySide6 (6.12) keeps that single shot's callable for good when its context goes
    before it ran, and with it all the callable holds (a page, its window: the app tests' theme changes kept every
    test's window, ~30 MB each, and the tests after them ran 3 to 5 times slower; CI of 0.2.83). Measured with 6.12.0:
    a 0 ms one leaks (Qt posts it to CONTEXT as a queued call: dropped with CONTEXT, its callable not released), longer
    ones did not. Here an object of CONTEXT's own (_Shot) runs it - a 0 ms one where Qt's queued call would run, in the
    order of the posted events - and goes with CONTEXT, the callable with it. The app uses this for every delay:
    tests/test_single_shot_guard.py."""
    _Shot(context, function, ms)


class LayoutWatch(QObject):
    """Calls back once (in the next turn of the event loop) whenever the layout of the widget it watches asks to be
    laid out again - an event filter on that widget alone."""

    def __init__(self, widget, callback):
        super().__init__(widget)
        self.callback, self.pending = callback, False
        widget.installEventFilter(self)

    def eventFilter(self, watched, event):  # noqa: N802
        if event.type() == QEvent.Type.LayoutRequest and not self.pending:
            self.pending = True
            single_shot(0, self, self.run)  # (gone with the widget: its callback too)
        return False

    def run(self):
        self.pending = False
        self.callback()


def on_layout_change(widget, callback):
    """CALLBACK() after each change of what WIDGET shows that asks for a new layout (rows made, shown or hidden, a text
    read in the background): a panel sized to its content follows it (the Board's properties)."""
    return LayoutWatch(widget, callback)


def fit_labels(holder):
    """The word-wrapped labels of HOLDER (the contents of a panel's scrolled area, not a dialog: a dialog does this
    itself, follow_content) kept as high as their text needs. Again after new rows or texts: each measured anew."""
    follower = holder.findChild(LabelFollower, None, Qt.FindChildOption.FindDirectChildrenOnly)
    if follower is None:
        follower = LabelFollower(holder)
    for label in holder.findChildren(QLabel):  # (HOLDER is the contents of a scrolled area: all of them)
        if label.wordWrap() and not label.property("followed"):
            label.setProperty("followed", True)
            label.installEventFilter(follower)
        if label.wordWrap():
            form_label_height(label)  # (a text set since: measured again)


def from_window_system(event):
    """Whether EVENT came from the window system (the window manager's answer, the human's drag) and not from the app's
    own call (the tests' stand-in for a window manager replaces this: offscreen sends no spontaneous event)."""
    return event.spontaneous()


class ContentFollower(QObject):
    """Watches its dialog (an event filter on that dialog alone, never the app's): when what it shows changes after it
    was shown - Advanced options opened or folded, another entry of a drop-down that shows other fields, a row or a
    text shown - refit sizes and places it again (todos 2026-11-26: "wenn man erweiterte optionen angibt, oder was per
    dropdown, stimmt oft die größe und dann die darstellung vom text nicht")."""

    def __init__(self, dialog):
        super().__init__(dialog)
        self.pending = False
        self.asked, self.asking = [], False  # (the sizes refit asked for lately, with the time: [(QSize, seconds)])
        self.refused = set()  # (the sizes refit asked for that the window manager answered with another)

    def ask(self, size):
        """The dialog resized to SIZE (QSize) by refit: noted, so that an answer of the window manager that is another
        size is told from the human's (answered_otherwise)."""
        now = time.monotonic()
        self.asked = [(s, t) for s, t in self.asked if now - t <= ANSWER_WITHIN] + [(QSize(size), now)]
        self.asking = True
        try:
            self.parent().resize(size)
        finally:
            self.asking = False

    def answered_otherwise(self, event):
        """Whether the Resize EVENT is the window manager's answer to what refit asked for a moment ago: sent by the
        window system (from_window_system), another size than any asked for lately (a tiling window manager gives a
        dialog the room its tile has) - noted as refused: the last size asked for."""
        now = time.monotonic()
        size = event.size()
        recent = [s for s, t in self.asked if now - t <= ANSWER_WITHIN]
        if self.asking or not recent or size in recent or not from_window_system(event):
            return False
        self.refused.add((recent[-1].width(), recent[-1].height()))
        self.asked = []  # (one answer to one question)
        return True

    def wont_help(self, size):
        """Whether asking for SIZE (QSize) is no use: the window manager answered it with another size already, or
        refused so many sizes that it is not going to give what is asked (refit asked again at every change of what
        its own answer changed - a scroll bar, a wrapped label - sixty times a second: the window flickered)."""
        return (size.width(), size.height()) in self.refused or len(self.refused) >= REFUSALS_MOST

    def forget(self):
        """The dialog is shown anew: what the window manager refused before is asked again, and where it put the dialog
        is no more taken for its choice."""
        self.refused.clear()
        self.asked = []
        self.parent().setProperty("windowManagerPlaced", False)

    def eventFilter(self, watched, event):  # noqa: N802
        kind = event.type()
        dialog = self.parent()
        if kind == QEvent.Type.LayoutRequest and not self.pending and dialog.isVisible() and \
                dialog.property("placedAt") is not None:
            self.pending = True
            single_shot(0, self, self.run)
        elif watched is not dialog and isinstance(watched, QLabel):
            if kind in LABEL_EVENTS:
                form_label_height(watched)
        elif kind == QEvent.Type.Resize and watched is dialog and self.answered_otherwise(event):
            pass  # (the window manager's size, not the human's: refit does not fight it)
        elif kind == QEvent.Type.Move and watched is dialog and event.pos() != event.oldPos() and \
                from_window_system(event) and dialog.property("placedAt") is not None:
            # (the window manager put the dialog somewhere else than where refit placed it - a tiling one centres every
            # dialog it floats on the screen again at each size it gets: its place is kept, not moved back at each
            # refit, a few pixels off from the centre over the window: that was a jump at every change of size)
            dialog.setProperty("windowManagerPlaced", True)
        elif kind == QEvent.Type.Resize and event.spontaneous() and watched is dialog:  # (the human sized it)
            placed = watched.property("placedAt")
            if isinstance(placed, QRect) and (abs(event.size().width() - placed.width()) > MOVED or
                                              abs(event.size().height() - placed.height()) > MOVED):
                watched.setProperty("humanSize", QSize(event.size()))
        return False

    def run(self):
        self.pending = False
        follow_content(self.parent())  # (what was made since: a scrolled area's new rows, their labels)
        refit(self.parent())


def follow_content(dialog):
    """DIALOG (being shown) sized and placed again whenever its content changes (ContentFollower) - also the contents
    of its scrolled areas (a change there reaches the dialog's layout no more), and its wrapped labels in forms and
    scrolled areas kept as high as their text needs (form_label_height). Once for each."""
    follower = dialog.findChild(ContentFollower, None, Qt.FindChildOption.FindDirectChildrenOnly)
    if follower is None:
        follower = ContentFollower(dialog)
        dialog.installEventFilter(follower)
    for area in dialog.findChildren(QScrollArea):  # (scroll_contents' area, a list of cards, a tab that scrolls)
        inner = area.widget()
        if inner is not None and not inner.property("followed"):
            inner.setProperty("followed", True)
            inner.installEventFilter(follower)
    for label in form_labels(dialog):
        if not label.property("followed"):
            label.setProperty("followed", True)
            label.installEventFilter(follower)
        form_label_height(label)  # (a text set since - its layout asked again, refit runs this: measured again)
    return follower


def form_labels(dialog):
    """The word-wrapped labels in the forms (QFormLayout) of DIALOG - a row's label, or a label alone in its row - and
    in its scrolled areas (a scroll area gives its contents the room it has, not what wrapped lines need)."""
    from PySide6.QtWidgets import QFormLayout
    found = []
    for area in dialog.findChildren(QScrollArea):
        inner = area.widget()
        if inner is not None and not isinstance(area, QAbstractItemView):
            found += [label for label in inner.findChildren(QLabel) if label.wordWrap() and label not in found]
    for label in dialog.findChildren(QLabel):  # (a text in a row of its own widget, which asked for tight_label)
        if label.wordWrap() and label.property("tight") and label not in found:
            found.append(label)
    for form in dialog.findChildren(QFormLayout):
        for row in range(form.rowCount()):
            for role in (QFormLayout.ItemRole.LabelRole, QFormLayout.ItemRole.FieldRole,
                         QFormLayout.ItemRole.SpanningRole):
                item = form.itemAt(row, role)
                widget = item.widget() if item is not None else None
                if isinstance(widget, QLabel) and widget.wordWrap() and widget not in found:
                    found.append(widget)
    return found


def tight_label(label):
    """LABEL (word-wrapped, in a form's row or a widget of one) is as high as its text needs at its width, no higher
    (form_label_height keeps it so): its size hint is taller than that (QLabel guesses a width), and a form row gave
    a note or a test's answer that much room - the text in the middle of empty space above and below. Returns it."""
    label.setProperty("tight", True)
    return label


def form_label_height(label):
    """LABEL (word-wrapped, in a form or a scrolled area) at least as high as its text needs at its width: QFormLayout
    gives a label of its own row, or a row's long label above its field, the height of its size hint, and its last
    lines were cut (Settings: a font's note under its drop-down, a long label in the larger fonts; the preset
    gallery's description)."""
    try:
        if not label.isVisible() or label.width() < 50:
            return  # (laid out yet: a hidden label's width is not its row's)
        key = (label.text(), label.width(), label.font().key())
        if label.property("heightFor") == repr(key):
            return  # (measured for this text at this width: a paint, a resize to the same width)
        label.setProperty("heightFor", repr(key))
        old = label.minimumHeight()
        if old:
            label.setMinimumHeight(0)  # (QLabel's heightForWidth is never below its minimum height)
        need = label.heightForWidth(label.width()) if label.text() else 0
        label.setMinimumHeight(max(0, need))
        if label.property("tight"):  # (no taller: a layout gives a text more than it needs its size hint's room, and
            label.setMaximumHeight(max(0, need))  # the text sat in the middle of empty space)
    except RuntimeError:  # (deleted meanwhile)
        pass


def scrolled_need(dialog, width=None):
    """(width, height) DIALOG needs (at WIDTH) to show whole the contents that scroll_contents put in a scroll area
    when they once needed more than its screen has - the scroll area's own size hint is far less than its contents
    (refit shrank a dialog to it and its contents scrolled on a screen with room); (0, 0) without that area."""
    area = dialog.findChild(QScrollArea, "dialogScroll")
    inner = area.widget() if area is not None else None
    if inner is None or inner.layout() is None or dialog.layout() is None:
        return 0, 0
    outer = dialog.layout().contentsMargins()
    frame = 2 * area.frameWidth()
    content = inner.layout()
    content.activate()
    hint = content.totalSizeHint().expandedTo(content.totalMinimumSize())
    rows = dialog.layout()
    others = [rows.itemAt(i) for i in range(rows.count()) if rows.itemAt(i).widget() is not area]
    wide = max([hint.width() + frame] + [item.sizeHint().width() for item in others if not item.isEmpty()]) + \
        outer.left() + outer.right()
    if width is None:
        return wide, 0
    inner_width = max(1, width - outer.left() - outer.right() - frame)
    high = content.totalHeightForWidth(inner_width) if content.hasHeightForWidth() else hint.height()
    high = max(high, content.totalMinimumSize().height())
    rest = needed_height(dialog, width) - area.sizeHint().height()  # (the buttons below it, the margins)
    return wide, rest + high + frame


def refit(dialog):
    """DIALOG (shown) after its content changed: as large as it needs now by the rule of fit_size (its title, its least
    width, its wrapping texts at its width, at most SCREEN_SHARE of its screen; beyond that its content scrolls) - so it
    grows when more is shown and shrinks back when that is folded again. A size the human gave it (humanSize) is kept
    where it is larger than the content needs, and a wizard only grows (its window does not jump at every page).
    Placed again by the rule (centred over its window) unless the human moved it; inside the screen either way."""
    from PySide6.QtWidgets import QWizard
    try:
        layout = dialog.layout()
        placed = dialog.property("placedAt")
        if isinstance(dialog, QMessageBox) or not dialog.isVisible() or not isinstance(placed, QRect):
            return
        readable_labels(dialog)  # (a text set since it was shown - a note for the kind chosen - wraps as the first)
        if layout is not None:
            layout.activate()
        limit = screen_limit(dialog)
        if limit is not None:
            narrow(dialog, limit[0])
        size = QWidget.size(dialog)
        given = dialog.property("ruleGiven")
        given = window_share_size(dialog) or (given if isinstance(given, QSize) else QSize(0, 0))
        hint = dialog.sizeHint().expandedTo(dialog.minimumSizeHint())
        least = min(max(least_width(dialog), title_width(dialog)), dialog.maximumWidth())
        # (contents that scroll: what they need, not their scroll area's hint - which counts a scroll bar)
        width = max(given.width(), scrolled_need(dialog)[0] or hint.width(), least)
        if limit is not None:
            width = min(width, limit[0])
        own = size if isinstance(dialog, QWizard) else dialog.property("humanSize")
        if isinstance(own, QSize):
            width = max(width, own.width())
        height = max(given.height(), scrolled_need(dialog, width)[1] or needed_height(dialog, width))
        if isinstance(own, QSize):
            height = max(height, own.height())
        if limit is not None and height > limit[1]:
            if layout is not None:
                need = max(layout.totalMinimumSize().height(),
                           layout.totalHeightForWidth(width) if layout.hasHeightForWidth() else 0)
                if need > limit[1] and scroll_contents(dialog):
                    dialog.layout().activate()
                    follow_content(dialog)
                wide = scrolled_need(dialog)[0]
                if wide:  # (its contents scroll: room for the scroll bar beside them)
                    bar = dialog.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent, None, dialog)
                    width = max(width, min(limit[0], wide + bar))
            height = limit[1]
        if limit is not None:
            width = min(width, limit[0])
            if dialog.minimumWidth() > limit[0]:
                dialog.setMinimumWidth(limit[0])
            if dialog.minimumHeight() > limit[1]:
                dialog.setMinimumHeight(limit[1])
        width, height = min(width, dialog.maximumWidth()), min(height, dialog.maximumHeight())
        if (width, height) != (size.width(), size.height()):
            follower = dialog.findChild(ContentFollower, None, Qt.FindChildOption.FindDirectChildrenOnly)
            if follower is None:
                dialog.resize(width, height)
            elif not follower.wont_help(QSize(width, height)):  # (not what the window manager answered with another)
                follower.ask(QSize(width, height))
        # (moved by the human now, or opened where they left one of its kind (PLACES): it stays there)
        moved = (dialog.pos() - placed.topLeft()).manhattanLength() > MOVED or place_key(dialog) in PLACES or \
            bool(dialog.property("windowManagerPlaced"))
        if not moved:
            place(dialog)
        else:
            area = screen_area(dialog)
            point = inside(area, dialog.pos(), QWidget.size(dialog)) if area is not None else dialog.pos()
            if point != dialog.pos():
                dialog.move(point)
            dialog.setProperty("placedAt", QRect(placed.topLeft(), QWidget.size(dialog)))  # (still moved: kept so)
    except RuntimeError:  # (deleted meanwhile)
        pass


# The roles of a button box's buttons in the order one becomes the dialog's default when none is (Enter presses it):
# what accepts first, then what closes - a dialog with Close alone closes on Enter as on Esc.
DEFAULT_ROLES = ("AcceptRole", "YesRole", "ApplyRole", "RejectRole", "NoRole")


def ensure_default_button(dialog):
    """DIALOG (shown) has a default button: Qt makes a button box's first accepting button one, but not a Close
    alone, and a dialog of its own may have none - Enter did nothing there (round 2, 2026-11-22: every dialog has a
    default button). A wizard and a message box choose theirs themselves; a disabled button is never made one."""
    from PySide6.QtWidgets import QDialogButtonBox, QMessageBox, QPushButton, QWizard
    if isinstance(dialog, (QWizard, QMessageBox)):
        return None
    shown = [button for button in dialog.findChildren(QPushButton) if button.isVisibleTo(dialog)]
    if not shown or any(button.isDefault() for button in shown):
        return None
    for role in DEFAULT_ROLES:
        wanted = getattr(QDialogButtonBox.ButtonRole, role)
        for box in dialog.findChildren(QDialogButtonBox):
            if not box.isVisibleTo(dialog):
                continue
            for button in box.buttons():
                if isinstance(button, QPushButton) and box.buttonRole(button) == wanted and \
                        button.isVisibleTo(dialog) and button.isEnabled():
                    button.setDefault(True)
                    return button
    return None


@contextlib.contextmanager
def held_minimum_size(window):
    """WINDOW (a top-level window whose layout sets its minimum size) keeps the minimum size it has while the block runs:
    pages shown and hidden in it for a picture (the Help's screenshots) would set it to what each needs, and the window
    system is told at every change at once (WM_NORMAL_HINTS) - a tiling window manager resized the window to the minimum
    of a page, a tile too wide for it, and kept it. (The layout's size constraint is lifted meanwhile: a minimum set by
    hand is overwritten by the layout all the same.) The layout sets the minimum again when the block ends."""
    from PySide6.QtWidgets import QLayout
    layout = window.layout()
    if layout is None:
        yield window.minimumSize()
        return
    constraint = layout.sizeConstraint()
    layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
    try:
        yield window.minimumSize()
    finally:
        layout.setSizeConstraint(constraint)
        layout.invalidate()
        layout.activate()


def fitting_dialogs():
    """Every dialog and message box follows the one rule when it is shown (dialog_rule, then place), and a dialog
    the human moved or sized opens there again (keep_place). Once per process."""
    from PySide6.QtWidgets import QMessageBox as Box
    for cls in (QDialog, Box):
        original = cls.showEvent
        if getattr(original, "fits", False):
            continue

        def show_event(dialog, event, original=original):
            if event.spontaneous():
                return original(dialog, event)
            try:
                dialog_rule(dialog)
            except RuntimeError:  # (deleted meanwhile)
                pass
            result = original(dialog, event)  # (a message box sizes itself here; Qt centres a dialog here)
            # (after the button boxes chose theirs, as they are shown, and once Qt chose its own after the show: the
            # first button of the focus chain that takes one, a hidden one too)
            single_shot(0, dialog, lambda d=dialog: ensure_default_button(d))  # (a dialog gone first: not kept)
            if own_rule(dialog):
                place(dialog)
                if not isinstance(dialog, Box):  # (a message box sizes itself)
                    QTimer.singleShot(0, lambda d=dialog: after_shown(d))
                    follow_content(dialog).forget()  # (and again whenever what it shows changes)
            return result
        show_event.fits = True
        cls.showEvent = show_event
    hidden = QDialog.hideEvent
    if not getattr(hidden, "fits", False):
        def hide_event(dialog, event, original=hidden):
            if not event.spontaneous():
                keep_place(dialog)
            return original(dialog, event)
        hide_event.fits = True
        QDialog.hideEvent = hide_event


def log_window_shortcut(dialog):
    """Ctrl+Shift+L in DIALOG opens the log window of its own (once per dialog; nothing before the window set
    LOG_WINDOW_OPENER)."""
    if LOG_WINDOW_OPENER is None or dialog.property("logWindowKeys"):
        return
    from PySide6.QtGui import QKeySequence, QShortcut
    shortcut = QShortcut(QKeySequence(LOG_WINDOW_KEYS), dialog)
    shortcut.activated.connect(lambda: LOG_WINDOW_OPENER is not None and LOG_WINDOW_OPENER())
    dialog.setProperty("logWindowKeys", True)


def emergency_shortcut(dialog):
    """Ctrl+Shift+X in DIALOG is the emergency stop too: the window's own action (EMERGENCY_ACTION) is added to it
    (nothing before the window set it). That action is an application shortcut, and Qt takes none in a window a modal
    dialog blocks: in a file dialog (window-modal) and in the Questions window (application-modal) the key did
    nothing. The same action, never a second shortcut: two of one key where both count are ambiguous - neither acts
    (a dialog that blocks only a window of its own, the log window's, leaves the main window's counting)."""
    action = EMERGENCY_ACTION
    if action is None:
        return
    try:
        # (QWidget's own: a dialog may have an attribute of that name - the bridge dialog's observer actions hid it,
        # and New bridge… opened nothing)
        if action not in QWidget.actions(dialog):
            QWidget.addAction(dialog, action)
    except RuntimeError:  # the window and its action are gone
        pass


def show_modeless(dialog):
    """Show DIALOG without blocking any window; it is deleted when it is closed."""
    dialog.setWindowModality(Qt.WindowModality.NonModal)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.show()
    return dialog


def enter_goes_nowhere(event):
    """True for an Enter or Return that reached a window's keyPressEvent: a button takes its own Enter (when it has the
    focus), so one that gets here was pressed in a field, a list or a tick box. A window with no accept button (a
    non-modal one) would press its first auto-default button with it - the Pentest preset, which overwrote the choices."""
    return event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)


def confirm(parent, title_text, text, accept, destructive=False, details=None, reject=None):
    """True if the human chose ACCEPT (a verb, e.g. "Delete"); the safe choice is the default."""
    if AUTO_ANSWER is not None:
        SHOWN.append((title_text, text, details))
        log_answer(parent, title_text, text, accept if AUTO_ANSWER else reject or "Cancel")
        return bool(AUTO_ANSWER)
    box = _box(parent, QMessageBox.Icon.Warning if destructive else QMessageBox.Icon.Question, title_text, text,
               details)
    yes = box.addButton(accept, QMessageBox.ButtonRole.AcceptRole)
    no = box.addButton(reject or tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
    if destructive:
        yes.setProperty("role", "danger")
    box.setDefaultButton(no if destructive else yes)
    box.setEscapeButton(no)
    # The answer as it is clicked: the box is gone afterwards when its parent went while it was open (an editor
    # closed meanwhile) - not chosen then.
    chosen = []
    yes.clicked.connect(lambda *_: chosen.append(True))
    exec_dropped(box)  # (made anew for each question)
    log_answer(parent, title_text, text, accept if chosen else reject or tr("Cancel"))
    return bool(chosen)


# -- a list or a long text in a dialog, a panel or a message box: a bounded room that scrolls (bounded) --

BOUNDED_ROWS = 6  # a list (folders, hosts, servers, findings) shows this many rows; the rest scrolls
BOUNDED_LINES = 8  # a long text (warnings, a plan, problems) shows this many lines; the rest scrolls


def explicitly_hidden(widget):
    """Whether WIDGET was hidden by its code (hide(), setVisible(False)) - not only not shown yet."""
    return widget.isHidden() and widget.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide)


def row_count(layout):
    """The rows of LAYOUT: a form's or a grid's rows, a box layout's items (its stretch not counted)."""
    if layout is None:
        return 0
    if isinstance(layout, (QFormLayout, QGridLayout)):
        return layout.rowCount()
    return sum(1 for i in range(layout.count()) if layout.itemAt(i).widget() is not None or
               layout.itemAt(i).layout() is not None)


class Bounded(QScrollArea):
    """WIDGET in a room of its own as high as WIDGET up to ROWS of its rows (a list: one tick box, folder or host per
    row) or LINES lines of its font (a long text), beyond that it scrolls: a dialog, a panel or a message box never
    grows with the length of the list or the text it shows (user 2026-12-28: "das muellt sonst immer komplett die
    Fenster zu"). Shown and hidden with WIDGET (its code hides a label while it has nothing to say)."""

    def __init__(self, widget, rows=None, lines=None, name=None):
        super().__init__()
        self.setObjectName("bounded")
        self.rows_shown = rows if rows is not None or lines is not None else BOUNDED_ROWS
        self.lines_shown = lines
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        hidden = explicitly_hidden(widget)
        self.followed = widget
        if isinstance(widget, QLabel):
            # (a label in a holder of its own: the fix its words name - Unlock…, Update… - is put right after it, in
            # the holder's layout, as beside any label of the app's own: NoticeLabel)
            holder = QWidget()
            column = QVBoxLayout(holder)
            column.setContentsMargins(0, 0, 0, 0)
            column.addWidget(widget)
            column.addStretch(1)
            widget = holder
        self.setWidget(widget)  # (shows it: hidden by its code before, it stays hidden - and this room with it)
        # (the dialog's own background behind it; never a style sheet on the viewport - it reaches the tick boxes in it,
        # whose boxes were not drawn)
        for part in (self, self.viewport(), widget):
            part.setAutoFillBackground(False)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        if name:
            self.setAccessibleName(str(name))
        self.followed.installEventFilter(self)
        if widget is not self.followed:
            widget.installEventFilter(self)
        if hidden:
            self.followed.hide()
            self.hide()

    def bound(self, width=None):
        """The most this room is high at WIDTH (px; None: the whole list, it has no more than ROWS rows)."""
        widget = self.widget()
        if widget is None:
            return None
        frame = 2 * self.frameWidth()
        if self.lines_shown is not None:
            margins = widget.contentsMargins()
            return self.lines_shown * self.followed.fontMetrics().lineSpacing() + margins.top() + margins.bottom() + \
                frame + 4
        count = row_count(widget.layout())
        if count <= self.rows_shown:
            return None
        # (its rows as high as they are at that width: a row's text wraps in a narrow dialog)
        whole = self.needed(width) - frame if width else widget.sizeHint().height()
        return int(whole * self.rows_shown / count) + frame

    def needed(self, width):
        """The height WIDGET needs whole at WIDTH (this room's width)."""
        widget = self.widget()
        if widget is None or explicitly_hidden(self.followed):
            return 0
        inner = max(1, width - 2 * self.frameWidth())
        height = widget.heightForWidth(inner) if widget.hasHeightForWidth() else -1
        if height < 0:
            height = widget.sizeHint().height()
        return max(height, widget.minimumSizeHint().height()) + 2 * self.frameWidth()

    def shown_height(self, width):
        need, most = self.needed(width), self.bound(width)
        if most is not None and need > most:
            return most
        widget = self.widget()
        if widget is not None and widget.minimumSizeHint().width() + 2 * self.frameWidth() > width > 0:
            need += self.horizontalScrollBar().sizeHint().height()  # (it scrolls sideways: room for that bar)
        return need

    def bar_width(self):
        return self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent, None, self)

    def sizeHint(self):  # noqa: N802
        widget = self.widget()
        if widget is None:
            return super().sizeHint()
        width = widget.sizeHint().width() + 2 * self.frameWidth()
        most = self.bound(width)
        if most is not None and self.needed(width) > most:
            width += self.bar_width()
        return QSize(width, self.shown_height(width))

    def minimumSizeHint(self):  # noqa: N802
        widget = self.widget()
        if widget is None:
            return super().minimumSizeHint()
        width = min(widget.minimumSizeHint().width() + 2 * self.frameWidth() + self.bar_width(), 240)
        return QSize(width, self.shown_height(self.sizeHint().width()))

    def hasHeightForWidth(self):  # noqa: N802
        return self.widget() is not None

    def heightForWidth(self, width):  # noqa: N802
        return self.shown_height(width)

    def eventFilter(self, watched, event):  # noqa: N802
        if watched is self.widget() or watched is self.followed:
            kind = event.type()
            if watched is self.followed and kind in (QEvent.Type.ShowToParent, QEvent.Type.HideToParent):
                if self.parentWidget() is None and not explicitly_hidden(watched):
                    # (not in its dialog's layout yet: shown now it would be a window of its own, mapped for a moment -
                    # the flicker of test_flicker_toplevel; no longer hidden, it is shown with the parent it gets)
                    self.setAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide, False)
                else:
                    self.setVisible(not explicitly_hidden(watched))
                self.updateGeometry()
            elif kind == QEvent.Type.LayoutRequest:
                self.updateGeometry()
        return super().eventFilter(watched, event)


def bounded(widget, rows=None, lines=None, name=None):
    """WIDGET (a holder of rows, a label of a long text) in a Bounded room: ROWS of its rows shown (BOUNDED_ROWS by
    default) or LINES lines, the rest scrolls. NAME: the room's accessible name. The one way a dialog, a panel or a
    message box shows a list or a text whose length it does not know."""
    return Bounded(widget, rows=rows, lines=lines, name=name)


def bounded_rows(kind="box", rows=None, name=None):
    """An empty Bounded list to add rows to: its .rows is the layout (KIND: "box" a QVBoxLayout, "form" a QFormLayout,
    "grid" a QGridLayout), without margins."""
    holder = QWidget()
    layout = {"form": QFormLayout, "grid": QGridLayout}.get(kind, QVBoxLayout)(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    area = Bounded(holder, rows=rows, name=name)
    area.rows = layout
    return area


def bounded_text(text="", lines=None, role=None, name=None):
    """A long text (warnings, a plan, problems) in a selectable label in a Bounded room of LINES lines
    (BOUNDED_LINES); the label is .label (setText on it: the room follows; hidden while TEXT is empty, show it with
    its text)."""
    label = plain_label(str(text or ""), role=role, selectable=True)
    label.setVisible(bool(str(text or "").strip()))
    area = Bounded(label, lines=lines if lines is not None else BOUNDED_LINES, name=name)
    area.label = label
    return area


def room_of(widget):
    """The Bounded room WIDGET is shown in (bounded), or WIDGET itself: where it stands in its dialog's layout."""
    parent = widget.parentWidget()
    for _ in range(3):  # (the room's viewport, the holder of a label)
        if parent is None:
            break
        if isinstance(parent, Bounded):
            return parent
        parent = parent.parentWidget()
    return widget
