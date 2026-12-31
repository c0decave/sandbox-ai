"""A part of widgets.py (see WIDGETS_PARTS: the parts run in its namespace, in order, as if their text stood in it). StartControls, tab bars, the close controls of windows and the wheel guard."""
from __future__ import annotations


class Busy:
    """Wait cursor around a short call (no subprocess, no network: those run in the background)."""

    def __enter__(self):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

    def __exit__(self, *exc):
        QApplication.restoreOverrideCursor()



START_WHERE = (("app", i18n.N_("in the app")), ("window", i18n.N_("in a terminal window")))


class StartControls(QWidget):
    """One Start for the Board and the Board page: where (a terminal tab of the app or a terminal window) and whether
    it starts as a session - kept running in tmux when its terminal or the app closes (or the app crashes), attached
    again from Sessions or Terminals - named by a codename unless a name of its own is typed. Before,
    three buttons (Start in the app, Start in a terminal window, Start as session) said the same less clearly.
    START(embedded, session) is called with True (the app) or False (a window) and the session's name or None."""

    def __init__(self, start, sai=None, settings=None, parent=None):
        super().__init__(parent)
        self.start_function, self.sai = start, sai
        # One row where there is room; when narrow they wrap (Board review 2, R2-19: as one row they set the Board's
        # least width, 1049 px with the properties docked - past a 1024 px screen), "as session" with its name.
        layout = FlowLayout(self, line=True)
        self.where = QComboBox()
        self.where.setAccessibleName(tr("Where it starts"))
        for key, title in START_WHERE:
            self.where.addItem(tr(title), key)
        chosen = (settings or {}).get("terminal", "app") if isinstance(settings, dict) else "app"
        self.where.setCurrentIndex(max(0, self.where.findData("window" if chosen == "window" else "app")))
        self.where.setToolTip(safe_tooltip(tr("A terminal tab of this window (Terminals), or your terminal program")))
        self.as_session = QCheckBox(tr("as session"))
        self.as_session.setChecked(True)
        self.as_session.setToolTip(safe_tooltip(tr(
            "Keeps running when its terminal or the app closes; attach it again from Sessions or "
            "Terminals. Off: it ends with its terminal.")))
        self.name = QLineEdit()
        self.name.setAccessibleName(tr("Session name"))
        self.name.setMaximumWidth(220)
        self.suggestion = ""
        self.as_session.toggled.connect(self.name.setEnabled)
        self.button = QPushButton(tr("Start"))
        self.button.setProperty("role", "primary")  # the main action of its page
        self.button.clicked.connect(lambda _=False: self.start())
        named = together(self.as_session, self.name)  # (its field shrinks when even that row is too narrow)
        named.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        for widget in (self.button, self.where, named):
            layout.addWidget(widget)
        self.new_name()

    def new_name(self):
        """A codename for the next session (as the launcher names starts), shown in the empty name field."""
        try:
            name = self.sai.module("codenames").codename() if self.sai is not None else ""
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai without codenames: a name must be typed
            applog.swallowed("widgets", "StartControls.new_name: an older sandbox-ai without codenames: a name …", _exc)
            name = ""
        self.suggestion = name
        self.name.setPlaceholderText(name or tr("session name"))
        self.name.setToolTip(safe_tooltip(tr("Empty: the session is called {name}", name=name) if name else
                                          tr("The name of the session")))

    def start(self):
        embedded = self.where.currentData() != "window"
        session = None
        if self.as_session.isChecked():
            session = self.name.text().strip() or self.suggestion
            if not session:
                inform(self, tr("Session"), tr("Give the session a name first."))
                return False
        started = self.start_function(embedded, session)
        if started and session and not self.name.text().strip() and session == self.suggestion:
            self.new_name()  # the next one gets another (unless the page said so already: used)
        return started

    def used(self, session):
        """A start under SESSION went to its terminal - at once, or after a check or a preparation it had waited for
        (start() saw only "not started yet" then, and the codename stayed for the next start: of another agent too,
        which met the session of this one). The codename is used up: the next start gets another. A typed name stays."""
        if session and session == self.suggestion and not self.name.text().strip():
            self.new_name()

    def take_name(self, name):
        """NAME is the session's name from now on (another name for one that is taken): in the field when a name was
        typed there, else as the codename offered."""
        if self.name.text().strip():
            self.name.setText(name)
            return
        self.suggestion = name
        self.name.setPlaceholderText(name)
        self.name.setToolTip(safe_tooltip(tr("Empty: the session is called {name}", name=name)))


# -- every extra window: an [x] at its top right and Esc to close it -------------------------------------------------

CLOSE_CORNER = 22  # pixels: the [x] button's side
CLOSE_MARGIN = 6  # pixels from the window's top and right edge


# -- a tab's close button, inside its tab --
# Qt puts a tab's close button flush with the tab's right edge (a style sheet's padding and margins do not move it):
# its [x] and its hover background reached onto the tab's border, beyond the tab as drawn. The button sits in a
# holder whose right margin keeps it TAB_CLOSE_GAP pixels inside, in every theme and at every font size.
TAB_CLOSE_GAP = 6
TAB_CLOSE_SIZE = 18  # px of the button (its glyph 12 px): it fits the lowest tab of every theme


def tab_close_button(bar, tooltip=None):
    """A close button for a tab of BAR (a QTabBar): (holder to set with setTabButton, the button). A click asks BAR to
    close the tab the holder is on (tabCloseRequested)."""
    holder = QWidget()
    holder.setObjectName("tabCloseHolder")
    row = QHBoxLayout(holder)
    row.setContentsMargins(0, 0, TAB_CLOSE_GAP, 0)
    row.setSpacing(0)
    close = QToolButton()
    close.setObjectName("tabClose")
    close.setAutoRaise(True)
    close.setFixedSize(QSize(TAB_CLOSE_SIZE, TAB_CLOSE_SIZE))
    close.setIconSize(QSize(12, 12))
    close.setIcon(theme.glyph("quit", theme.colors()["text"], 12))
    close.setToolTip(safe_tooltip(tooltip) if tooltip else tr("Close tab"))
    close.setAccessibleName(tooltip or tr("Close tab"))
    close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    row.addWidget(close)
    holder.close_button = close

    def clicked(_=False):
        for index in range(bar.count()):
            if bar.tabButton(index, bar.ButtonPosition.RightSide) is holder:
                bar.tabCloseRequested.emit(index)
                return
    close.clicked.connect(clicked)
    return holder, close


def set_tab_button(bar, index, side, widget):
    """WIDGET (or None) beside the name of tab INDEX of BAR, at SIDE; the widget there before goes. Qt's setTabButton
    only hides it: every tab a closable row ever had kept Qt's own close button, hidden, for as long as the row lived
    (a terminal tab opened and closed: one widget more for good; RAM round 0.2.91, app pages). It leaves the row (a
    deleteLater() alone left PySide's wrapper of a button Qt made in the row's list) and is deleted (a holder of ours
    that only left the row stayed, a window of its own: its close button's connection holds it)."""
    before = bar.tabButton(index, side)
    bar.setTabButton(index, side, widget)
    if before is not None and before is not widget:
        before.hide()
        before.setParent(None)
        before.deleteLater()


# -- a tab row's arrows --
# Every tab row of the app is an ArrowTabBar (arrow_tabs, inset_close_tabs, the window's ProjectTabs). When its tabs no
# longer fit, ← → and ▾ appear together at the row's right end: ← and → select the tab before or after the current one
# (held, they repeat; each is off at its end), ▾ lists every tab. Qt's own scroll buttons only scrolled without
# choosing, were drawn by the style (hardly visible in some themes) and came hardly ever: with a middle elide Qt shrank
# every title to a few letters first. Now a title keeps its width (one longer than TAB_TITLE_CHARS characters is
# shortened in the middle, whole on hover), Qt scrolls the row, and the arrows lie over the room Qt keeps at the right
# end for its own buttons (the bar's scroller is as wide as the arrows; Qt's buttons stay below them).
TAB_TITLE_CHARS = 32
TAB_ARROW_MIN = 20  # px: the smallest side of an arrow button


class TabArrows(QWidget):
    """The ← → ▾ of an ArrowTabBar, at its right end while its tabs do not fit."""

    def __init__(self, bar):
        super().__init__(bar)
        self.bar = bar
        self.side = TAB_ARROW_MIN
        self.setObjectName("tabArrows")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        row = QHBoxLayout(self)
        row.setContentsMargins(2, 0, 0, 0)
        row.setSpacing(1)
        self.left = self.button("tab-left", tr("Previous tab"), lambda: self.step(-1), repeat=True)
        self.right = self.button("tab-right", tr("Next tab"), lambda: self.step(1), repeat=True)
        self.listed = self.button("tab-list", tr("All tabs"), self.show_menu)
        for button in (self.left, self.right, self.listed):
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.hide()
        bar.currentChanged.connect(lambda _index: self.update_state())

    def button(self, glyph_name, tip, action, repeat=False):
        button = QToolButton(self)
        button.setObjectName("tabArrow")
        button.glyph_name = glyph_name
        button.setAutoRaise(True)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # (the keyboard has Ctrl+Tab and Ctrl+PgUp/PgDn)
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        if repeat:
            button.setAutoRepeat(True)
            button.setAutoRepeatDelay(400)
            button.setAutoRepeatInterval(150)
        button.clicked.connect(lambda _=False: action())
        return button

    def width_needed(self):
        """The arrows' width (even: Qt keeps half the scroller's width per button of its own)."""
        margins = self.layout().contentsMargins()
        width = 3 * self.side + 2 * self.layout().spacing() + margins.left() + margins.right()
        return width + width % 2

    def restyle(self):
        """Icons in the theme's text colour, sized to the bar's font; the bar keeps room for them at its right end."""
        height = self.bar.fontMetrics().height()
        self.side = max(TAB_ARROW_MIN, height + 6)
        icon = max(14, round(height * 0.9))
        color_ = theme.colors()["text"]
        for button in (self.left, self.right, self.listed):
            button.setIcon(theme.glyph(button.glyph_name, color_, icon * 2))  # (sharp on a HiDPI screen too)
            button.setIconSize(QSize(icon, icon))
            button.setFixedSize(self.side, self.side)
        sheet = f"QTabBar::scroller {{ width: {self.width_needed()}px; }}"
        if self.bar.styleSheet() != sheet:
            self.bar.setStyleSheet(sheet)
        self.place()

    def place(self):
        """Shown at the bar's right end while Qt scrolls the tabs (its own scroll buttons are shown), else hidden."""
        bar = self.bar
        overflow = bar.scrolls()
        if overflow:
            width = self.width_needed()
            side = min(self.side, max(TAB_ARROW_MIN, bar.height()))
            for button in (self.left, self.right, self.listed):
                if button.width() != side:
                    button.setFixedSize(side, side)
            self.setGeometry(bar.width() - width, 0, width, bar.height())
            self.raise_()  # (above Qt's buttons and the close buttons of tabs scrolled below it)
        self.setVisible(overflow)
        self.update_state()

    def neighbour(self, step, wrap=False):
        """The index of the next enabled tab STEP (-1 or 1) away from the current one (WRAP: past an end, from the
        other end), or -1."""
        count, current = self.bar.count(), self.bar.currentIndex()
        for distance in range(1, count):
            index = current + step * distance
            if wrap:
                index %= count
            elif not 0 <= index < count:
                return -1
            if self.bar.isTabEnabled(index):
                return index
        return -1

    def update_state(self):
        self.left.setEnabled(self.neighbour(-1) >= 0)
        self.right.setEnabled(self.neighbour(1) >= 0)

    def step(self, step, wrap=False):
        index = self.neighbour(step, wrap)
        if index >= 0:
            self.bar.setCurrentIndex(index)  # (Qt scrolls it into view)

    def menu(self):
        """A menu of every tab (the current one checked); choosing one makes it current."""
        menu = QMenu(self)
        current = self.bar.currentIndex()
        for index in range(self.bar.count()):
            action = menu.addAction(self.bar.tabIcon(index), self.bar.tabText(index))
            action.setCheckable(True)
            action.setChecked(index == current)
            action.setEnabled(self.bar.isTabEnabled(index))
            action.triggered.connect(lambda _=False, i=index: self.bar.setCurrentIndex(i))
        return menu

    def show_menu(self):
        menu = self.menu()
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(self.listed.mapToGlobal(QPoint(0, self.listed.height())))


class ArrowTabBar(QTabBar):
    """The app's tab row: whole titles that scroll, with TabArrows at the right end when they do not fit."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setUsesScrollButtons(True)
        self.setElideMode(Qt.TextElideMode.ElideMiddle)  # (a title longer than TAB_TITLE_CHARS only: tabSizeHint)
        self.qt_scroll = [button for button in self.findChildren(QToolButton)
                          if button.objectName() in ("ScrollLeftButton", "ScrollRightButton")]
        self.arrows = TabArrows(self)
        self.arrows.restyle()

    def scrolls(self):
        """Whether the tabs do not fit (Qt shows its scroll buttons, below the arrows)."""
        if self.qt_scroll:
            return any(not button.isHidden() for button in self.qt_scroll)
        return sum(self.tabSizeHint(i).width() for i in range(self.count())) > self.width()  # (another Qt)

    def title_overflow(self, index):
        """How many pixels the title of tab INDEX is wider than TAB_TITLE_CHARS characters (0: it is shown whole)."""
        text = self.tabText(index).replace("&&", "\0").replace("&", "").replace("\0", "&")
        metrics = self.fontMetrics()
        return max(0, metrics.horizontalAdvance(text) - metrics.averageCharWidth() * TAB_TITLE_CHARS)

    def full_title_tip(self, index):
        """The whole title of tab INDEX when it is shortened, else None."""
        if self.title_overflow(index) <= 0:
            return None
        return self.tabText(index).replace("&&", "\0").replace("&", "").replace("\0", "&")

    def tabSizeHint(self, index):  # noqa: N802
        hint = super().tabSizeHint(index)
        over = self.title_overflow(index)
        if over:
            hint.setWidth(hint.width() - over)
        return hint

    def minimumTabSizeHint(self, index):  # noqa: N802
        return self.tabSizeHint(index)  # (never shrunk further: the row scrolls instead)

    whole = False  # (whole_tabs: every tab shown - the bar is at least as wide as its tabs need)

    def minimumSizeHint(self):  # noqa: N802
        hint = super().minimumSizeHint()
        if self.whole and self.count():
            hint.setWidth(max(hint.width(), sum(self.tabSizeHint(i).width() for i in range(self.count()))))
        return hint

    def tabLayoutChange(self):  # noqa: N802
        super().tabLayoutChange()
        self.arrows.place()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self.arrows.place()

    def tabInserted(self, index):  # noqa: N802
        super().tabInserted(index)
        self.arrows.update_state()

    def tabRemoved(self, index):  # noqa: N802
        super().tabRemoved(index)
        self.arrows.update_state()

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange, QEvent.Type.PaletteChange):
            self.arrows.restyle()

    def page_key(self, event):
        """-1 or 1 for Ctrl+PgUp or Ctrl+PgDn (as in browsers and editors), else 0."""
        if event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier != Qt.KeyboardModifier.ControlModifier:
            return 0
        return {Qt.Key.Key_PageUp: -1, Qt.Key.Key_PageDown: 1}.get(event.key(), 0)

    def keyPressEvent(self, event):  # noqa: N802
        step = self.page_key(event)
        if step:
            self.arrows.step(step, wrap=True)
            event.accept()
            return
        super().keyPressEvent(event)

    def eventFilter(self, watched, event):  # noqa: N802
        """The tab widget's keys (arrow_tabs): a page's widget left Ctrl+PgUp/PgDn to it."""
        if event.type() == QEvent.Type.KeyPress and self.page_key(event):
            self.keyPressEvent(event)
            return True
        return False

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            index = self.tabAt(event.pos())
            tip = self.full_title_tip(index) if index >= 0 and not self.tabToolTip(index) else None
            if tip:
                from PySide6.QtWidgets import QToolTip
                QToolTip.showText(event.globalPos(), safe_tooltip(tip), self)
                return True
        return super().event(event)


def arrow_tabs(tabs):
    """TABS (a QTabWidget, before its first tab) gets the app's tab row (ArrowTabBar); Ctrl+PgUp and Ctrl+PgDn on its
    pages go through its tabs (Ctrl+Tab is Qt's own)."""
    bar = ArrowTabBar()
    tabs.setTabBar(bar)
    tabs.installEventFilter(bar)
    return bar


def whole_tabs(tabs):
    """TABS (a QTabWidget with an ArrowTabBar) never scrolls its few tabs: its least width is what their titles need
    in the language and font shown (a splitter or a row gives it that room, the page scrolls sideways before its tabs
    do). For a row of a few short tabs only: a long row scrolls with its arrows."""
    bar = tabs.tabBar()
    if isinstance(bar, ArrowTabBar):
        bar.whole = True
        bar.updateGeometry()
        tabs.updateGeometry()
    return tabs


def mnemonic(text):
    """The letter after the single & of TEXT (its Alt key: "&File" - F), lower case; None without one ("&&" is an &)."""
    match = re.search(r"(?<!&)&([^&\s])", str(text).replace("&&", "\0\0"))
    return match.group(1).casefold() if match else None


def unique_mnemonics(actions):
    """The Alt letters of ACTIONS (a menu bar's menus, a menu's entries) one each, in every language: an entry whose
    letter an earlier one has takes the first free letter of its text - a word's first letter before others (Finnish
    "&Asetukset" beside "&Asenna" and "&Siirry" becomes "As&etukset", Polish "&Przejdź" beside "&Plik" "P&rzejdź"), never a
    second entry with the same Alt key; a letter another entry has as its own is not taken from it. Returns
    [(old text, new text)] of the entries changed."""
    actions, firsts = list(actions), {}
    for action in actions:
        letter = mnemonic(action.text())
        if letter is not None:
            firsts.setdefault(letter, action)
    taken, changed = set(firsts), []
    for action in actions:
        text = action.text()
        letter = mnemonic(text)
        if letter is None or firsts.get(letter) is action:
            continue
        plain = text.replace("&&", "\0").replace("&", "").replace("\0", "&")
        starts = [i for i, c in enumerate(plain) if c.isalnum() and (i == 0 or not plain[i - 1].isalnum())]
        others = [i for i, c in enumerate(plain) if c.isalnum() and i not in starts]
        free = next((i for i in starts + others if plain[i].casefold() not in taken), None)
        escaped = plain.replace("&", "&&")
        if free is None:
            new = escaped  # (no letter left: no Alt key rather than a second one)
        else:
            at = free + plain[:free].count("&")  # (each & before it was doubled)
            new = escaped[:at] + "&" + escaped[at:]
            taken.add(plain[free].casefold())
        action.setText(new)
        changed.append((text, new))
    return changed


class InsetCloseTabBar(ArrowTabBar):
    """An ArrowTabBar whose closable tabs get tab_close_button (inside the tab) instead of Qt's own close button."""

    def tabInserted(self, index):  # noqa: N802
        super().tabInserted(index)
        if self.tabsClosable():
            holder, _close = tab_close_button(self)
            set_tab_button(self, index, QTabBar.ButtonPosition.RightSide, holder)
            # (a style that puts Qt's own [x] at the left, macOS': it is replaced by ours at the right - no second one,
            # and nothing left of the tab's name)
            if self.tabButton(index, QTabBar.ButtonPosition.LeftSide) is not None:
                set_tab_button(self, index, QTabBar.ButtonPosition.LeftSide, None)

    def mouseReleaseEvent(self, event):  # noqa: N802
        """A middle click on a closable tab closes it as its [x] does (tabCloseRequested: what runs in it is asked
        about first)."""
        index = self.tabAt(event.position().toPoint()) if event.button() == Qt.MouseButton.MiddleButton else -1
        if index >= 0 and self.tabsClosable():
            event.accept()
            self.tabCloseRequested.emit(index)
            return
        super().mouseReleaseEvent(event)

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() == event.Type.PaletteChange:  # a new theme
            self.restyle()

    def restyle(self):
        """The close buttons' glyph in the colors of the theme now."""
        for index in range(self.count()):
            holder = self.tabButton(index, QTabBar.ButtonPosition.RightSide)
            close = getattr(holder, "close_button", None)
            if close is not None:
                close.setIcon(theme.glyph("quit", theme.colors()["text"], 12))


def inset_close_tabs(tabs):
    """TABS (a QTabWidget, before its first tab): closable tabs whose close button lies inside the tab."""
    bar = InsetCloseTabBar()
    tabs.setTabBar(bar)
    return bar


class CloseCorner(QToolButton):
    """The [x] at the top right of an extra window (window_close_controls): it closes the window as its own Close
    or Cancel would - a dialog is rejected, any other window closed (its closeEvent asks about unsaved changes)."""

    def __init__(self, window):
        super().__init__(window)
        self.setObjectName("closeCorner")
        self.setText("✕")
        self.setAutoRaise(True)
        hint = self.sizeHint()  # (the theme's padding decides: never smaller than its text needs)
        side = max(CLOSE_CORNER, hint.width(), hint.height())
        self.setFixedSize(side, side)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # (Tab goes through the window's own controls)
        self.setToolTip(tr("Close (Esc)"))
        self.setAccessibleName(tr("Close"))
        self.clicked.connect(lambda: close_window(window))
        self.place()

    def place(self):
        window = self.parentWidget()
        if window is not None:
            self.move(window.width() - self.width() - CLOSE_MARGIN, CLOSE_MARGIN)
            self.raise_()
            if window.findChild(QToolButton, "minimizeCorner", Qt.FindChildOption.FindDirectChildrenOnly) is not None:
                from . import minimized
                minimized.windows().place(window)  # (a long-running window's [-] beside the [x])


def close_window(window):
    """Close WINDOW as its own Cancel/Close would: a dialog is rejected (the caller gets Rejected), any other window
    closed - its closeEvent may ask first (an editor with unsaved changes)."""
    if isinstance(window, QDialog):
        window.reject()
    else:
        window.close()


def takes_close_controls(widget, main=None):
    """WIDGET is an extra window of the app that gets an [x] and Esc: a window of its own (a dialog, a message box,
    the log window, an editor, the login browser...) - not the main window MAIN, nor popups, menus, tooltips,
    splash screens, toasts, floating panels (their own title bar closes them) or frameless overlays."""
    from PySide6.QtWidgets import QDockWidget, QMainWindow, QMenu
    if not widget.isWindow() or widget is main or isinstance(widget, (QMenu, QDockWidget)):
        return False
    if isinstance(widget, QMainWindow) and widget.objectName() == "mainWindow":
        return False
    kind = widget.windowType()
    if kind in (Qt.WindowType.Popup, Qt.WindowType.ToolTip, Qt.WindowType.SplashScreen, Qt.WindowType.Desktop,
                Qt.WindowType.SubWindow, Qt.WindowType.Drawer):
        return False
    if widget.windowFlags() & Qt.WindowType.FramelessWindowHint:
        return False
    return not widget.property("noCloseCorner")


class WindowCloseKeys(QObject):
    """The filter of ONE extra window (installed on it with its [x]): keeps the [x] at the top right as the window's
    size changes, and Esc that no control of the window took (a field, a find bar, a menu) closes it - a dialog
    rejects Esc itself."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        window.installEventFilter(self)

    def eventFilter(self, watched, event):  # noqa: N802
        if watched is not self.window:
            return False
        kind = event.type()
        if kind in (event.Type.Resize, event.Type.Show):
            if kind == event.Type.Show:
                make_room_for_corner(watched)  # (a window given its [x] before its layout was set)
                if not isinstance(watched, QDialog) and not event.spontaneous():
                    window_rule(watched)  # (a dialog follows dialog_rule as it is shown)
            corner = watched.findChild(CloseCorner, "closeCorner", Qt.FindChildOption.FindDirectChildrenOnly)
            if corner is not None:
                corner.place()
        elif kind == event.Type.KeyPress and event.key() == Qt.Key.Key_Escape \
                and event.modifiers() == Qt.KeyboardModifier.NoModifier and not isinstance(watched, QDialog):
            close_window(watched)
            return True
        return False


def close_controls(window):
    """Give WINDOW (an extra window of the app) its [x] at the top right and Esc to close it, once."""
    try:
        if window.property("closeControls") or not takes_close_controls(window, None):
            return
        window.setProperty("closeControls", True)
        CloseCorner(window).show()
        WindowCloseKeys(window)
        make_room_for_corner(window)
    except RuntimeError:  # (deleted meanwhile)
        pass


def minimize_controls(dialog):
    """A long-running DIALOG (minimized.takes_minimize) gets its [-] beside the [x]: it hides into the main window's
    indicator, the operation runs on (minimized.py)."""
    try:
        from . import minimized
        if dialog.property("closeControls") and minimized.takes_minimize(dialog):
            minimized.windows().attach(dialog)
    except RuntimeError:  # (deleted meanwhile)
        pass


def make_room_for_corner(window):
    """Room at the top of WINDOW for its [x], so that it covers none of the window's own controls: the window's top
    margin (a main-window-like one: its contents margins; else its layout's) grows to the [x]'s height."""
    from PySide6.QtWidgets import QMainWindow
    corner = window.findChild(CloseCorner, "closeCorner", Qt.FindChildOption.FindDirectChildrenOnly)
    need = (corner.height() if corner is not None else CLOSE_CORNER) + CLOSE_MARGIN
    if isinstance(window, QMainWindow):
        margins = window.contentsMargins()
        if margins.top() < need:
            window.setContentsMargins(margins.left(), need, margins.right(), margins.bottom())
        return
    layout = window.layout()
    if layout is not None:
        margins = layout.contentsMargins()
        if margins.top() < need:
            layout.setContentsMargins(margins.left(), need, margins.right(), margins.bottom())


def window_close_controls(app=None, main=None):
    """Every dialog and message box gets an [x] at its top right as it is first shown, and closes with Esc (Qt's own
    for a dialog); the app's other windows of their own (the log window, the login browser) call close_controls
    themselves. Some window managers (tiling ones) draw no title bar: the window's own [x] is then the only one. Once
    per process. (Not an application-wide event filter: one in Python crashed the app together with QtWebEngine.)"""
    from PySide6.QtWidgets import QMessageBox as Box
    for cls in (QDialog, Box):
        original = cls.showEvent
        if getattr(original, "closeControls", False):
            continue

        def show_event(dialog, event, original=original):
            if not event.spontaneous():
                close_controls(dialog)
                minimize_controls(dialog)
            return original(dialog, event)
        show_event.closeControls = True
        cls.showEvent = show_event



# -- the mouse wheel: a page scrolls, a combo box (spin box, slider) nobody clicked keeps its value --

class WheelGuard(QObject):
    """The user 2026-11-22: "if we come across a dropdown menu the scrolling will directly have affect on the dropdown
    ... a left mouseclick activates it and THEN the scrollwheel is ok to take effects". On each of the app's windows
    (their QWindow, where the platform's input arrives first - one filter per window, never one on the whole
    application: InputWatch says why): a wheel over a combo box, spin box or slider without the focus scrolls the
    scroll area it lies in (or does nothing outside one) unless the human clicked it and it still has the focus - the
    focus alone is not enough: a dialog gives its first field the focus by itself. An open combo box's list scrolls
    as always (it is a window of its own)."""
    def __init__(self, app=None):
        super().__init__()
        self.windows = []
        self.app = app
        self.clicked = None  # the control the human clicked last (a weak reference): only it takes the wheel
        if app is not None:
            app.focusWindowChanged.connect(self.focused)
            for widget in QApplication.topLevelWidgets():
                handle = widget.windowHandle() if widget.isVisible() else None
                if handle is not None:
                    self.watch(handle)

    @staticmethod
    def _controls():
        from PySide6.QtWidgets import QAbstractSlider, QAbstractSpinBox
        return QComboBox, QAbstractSpinBox, QAbstractSlider

    def watch(self, window):
        """Guard WINDOW (a QWindow of the app's; once). Forgotten when it goes."""
        try:
            if window is None or any(seen is window for seen in self.windows):
                return
            window.installEventFilter(self)
            self.windows.append(window)
            window.destroyed.connect(lambda _=None, w=window: self.forget(w))
        except RuntimeError:  # gone meanwhile
            return

    def forget(self, window):
        self.windows = [seen for seen in self.windows if seen is not window]

    def focused(self, window):
        """WINDOW got the focus: guarded if it is one of the app's own windows (a top-level widget's QWindow) - never
        a window of Chromium's (the terminal tabs): a Python filter there ended the process (InputWatch, the soak)."""
        if window is None:
            return
        own = [widget.windowHandle() for widget in QApplication.topLevelWidgets()
               if widget.windowHandle() is not None]
        if any(handle is window for handle in own):
            self.watch(window)

    def eventFilter(self, window, event):  # noqa: N802
        kind = event.type()
        if kind not in (QEvent.Type.Wheel, QEvent.Type.MouseButtonPress):
            return False
        try:
            if kind == QEvent.Type.MouseButtonPress:  # a click activates the control under it (and nothing else)
                control = self.control_at(window, event)
                self.clicked = weakref.ref(control) if control is not None else None
                return False
            return self.redirect(window, event)
        except RuntimeError:  # a widget gone between the lookup and now
            return False

    def control_at(self, window, event):
        """The combo box, spin box or slider at EVENT's position in WINDOW, or None."""
        control = QApplication.widgetAt(window.mapToGlobal(event.position().toPoint()))
        controls = self._controls()
        while control is not None and not isinstance(control, controls):
            if control.isWindow():
                return None
            control = control.parentWidget()
        return control

    def redirect(self, window, event):
        """True (taken here) when the wheel at EVENT's position is over a control without the focus: then the scroll
        area around it scrolls, as the wheel anywhere else on the page would."""
        control = self.control_at(window, event)
        if control is None:
            return False
        clicked = self.clicked() if self.clicked is not None else None
        if clicked is control and control.hasFocus():  # activated by a click, still the focus: its own wheel
            return False
        if isinstance(control, QComboBox) and control.view().isVisible():
            return False
        area = control.parentWidget()
        from PySide6.QtWidgets import QAbstractScrollArea
        while area is not None and not isinstance(area, QAbstractScrollArea):
            if area.isWindow():
                area = None
                break
            area = area.parentWidget()
        if area is not None:
            self.scroll(area, event)
        return True  # (outside any scroll area: not taken by the control either)

    @staticmethod
    def scroll(area, event):
        """AREA scrolled by EVENT's wheel as Qt scrolls it: pixels from a touchpad, else lines (wheelScrollLines a
        notch, a line being the bar's single step)."""
        pixels, angle = event.pixelDelta(), event.angleDelta()
        horizontal = (angle.x() and not angle.y()) or event.modifiers() & Qt.KeyboardModifier.AltModifier
        bar = area.horizontalScrollBar() if horizontal else area.verticalScrollBar()
        if bar is None:
            return
        if not pixels.isNull():
            delta = pixels.x() if horizontal else pixels.y()
        else:
            notches = (angle.x() if horizontal else angle.y()) / 120
            delta = notches * QApplication.wheelScrollLines() * bar.singleStep()
        bar.setValue(int(bar.value() - delta))


_wheel_guard = []


def wheel_guard(app):
    """The app's one WheelGuard (made at the first call; every window shown or focused later is guarded too)."""
    if not _wheel_guard and app is not None:
        _wheel_guard.append(WheelGuard(app))
    return _wheel_guard[0] if _wheel_guard else None


VIEW_MODES = (N_("As recorded"), N_("As the agent sent it"), N_("As forwarded upstream"))


def request_view_box(parent, changed):
    """The combo box of the Connections and LLM traffic pages: how a request is shown (request_view.MODES, in this
    order, as data): as recorded; only what the agent itself sent - none of sandbox-ai's own fields, none of what the
    proxy added or changed; as forwarded upstream, the proxy's changes named. The logins are masked only with redaction on."""
    box = QComboBox(parent)
    for text, mode in zip(VIEW_MODES, ("recorded", "sent", "upstream")):
        box.addItem(tr(text), mode)
    box.setAccessibleName(tr("Show the request"))
    box.setToolTip(tr("As recorded: the entry as the proxy wrote it. As the agent sent it: only the agent's own "
                      "request, without sandbox-ai's fields and what the proxy added or changed. As forwarded "
                      "upstream: the request as it went on, the proxy's changes named. Logins are masked only "
                      "with redaction on."))
    box.currentIndexChanged.connect(changed)
    return box
