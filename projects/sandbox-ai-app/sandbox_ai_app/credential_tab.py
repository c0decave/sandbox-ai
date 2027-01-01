"""One layout for every tab of the Credentials page (agent logins, secrets, Git logins, publish logins, identities,
VPN, and the overview), so that switching tabs moves nothing:

    the header     its title and what it is for - as high as the highest header of the page (even_out: the table
                   of every tab starts at the same height, whatever the length of its text or the language)
    the list       takes the free room
    below it       what a tab adds (the Secrets tab's form: the list is lower there, nothing else moves)
    the buttons    a row of one height, always at the same place
    the message    a message area of a fixed height (MESSAGE_LINES lines; a longer message scrolls), so a message
                   moves nothing either

The same margins and spacing in every tab; no size of a tab depends on its content."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from . import backend
from .i18n import N_
from .unlock_offer import UnlockButton
from .widgets import explanation, plain_label

# The kinds of credential a running sandbox gets only with a restart (its Give to a running sandbox… asks which
# session, then the one restart question: restart_question.restart_option), each with why in one clause.
NOT_WHILE_RUNNING = {
    "publish": N_("Only a restart gives a running sandbox a publish login (its tools' variables and the questions "
                  "before every upload are set when it starts): Give to a running sandbox… asks which session, then "
                  "restarts it with --publish KIND - its state is kept, the agent continues."),
    "identities": N_("Only a restart gives a running sandbox an identity (commits before and after would carry "
                     "different names): Give to a running sandbox… asks which session, then restarts it with "
                     "--identity NAME - its state is kept, the agent continues."),
    "vpn": N_("Only a restart gives a running sandbox a VPN or Tor (connections made before the tunnel would have left "
              "outside it): Give to a running sandbox… asks which session, then restarts it with --vpn PROFILE - its "
              "state is kept, the agent continues."),
}
# The start option each of them is given with.
RESTART_OPTION = {"publish": "--publish", "identities": "--identity", "vpn": "--vpn"}

MARGINS = (10, 10, 10, 10)
SPACING = 8
MESSAGE_LINES = 2


class MessageArea(QScrollArea):
    """A selectable, wrapping message of a fixed height (MESSAGE_LINES lines): a longer one scrolls instead of
    pushing the buttons above it; text(), setText() and clear() as a label's."""

    shown = Signal(str)  # (the text just set: the tab's Unlock… button looks at it)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.label = plain_label(selectable=True)
        self.label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.label.setAutoFillBackground(False)
        self.viewport().setAutoFillBackground(False)
        self.setWidget(self.label)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.fit()

    def fit(self):
        self.setFixedHeight(self.label.fontMetrics().lineSpacing() * MESSAGE_LINES + 4)

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.fit()

    def text(self):
        return self.label.text()

    notice_once = False  # (as a NoticeLabel's: a colour set_notice gave goes with its text)

    def setText(self, text):  # noqa: N802
        from .widgets import NOTICE_ROLES
        if self.notice_once and not getattr(self, "_noticed", False) and self.property("role") in NOTICE_ROLES.values():
            self.setProperty("role", self.property("plain_role") or None)
        self.label.setText(str(text))
        self.verticalScrollBar().setValue(0)
        self.shown.emit(str(text))

    def clear(self):
        self.label.clear()

    def offer(self, words, run):
        """A button WORDS with the message that runs RUN (its label's: gone with the next text)."""
        return self.label.offer(words, run)

    def setWordWrap(self, on):  # noqa: N802 - (it always wraps)
        self.label.setWordWrap(True)

    def setProperty(self, name, value):  # noqa: N802 - a role ("notice-error" ...) is the label's
        self.label.setProperty(name, value)
        self.label.style().unpolish(self.label)
        self.label.style().polish(self.label)
        return super().setProperty(name, value)


class CredentialTab(QWidget):
    """A tab of the Credentials page: header (title, about, more labels), list, what goes below it, button row,
    message area - always in that order, with the same margins (see the module)."""
    resized = None  # the page's even_out (CredentialsPage.add_tab), told when the tab got another width
    # What is not in the button row (it must fit a small window) but on the list's right click: functions that give
    # a menu entry (text, enabled, why not, callback) as it is now (widgets.context_menu).
    menu_only = ()
    measured = None  # (width, height) the header needed when header_height measured it last

    def __init__(self, title="", parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(*MARGINS)
        outer.setSpacing(SPACING)
        self.header = QWidget()
        self.header.setObjectName("credentialHeader")
        self.header_layout = QVBoxLayout(self.header)
        self.header_layout.setContentsMargins(0, 0, 0, 0)
        self.header_layout.setSpacing(4)
        self.title_label = plain_label(title, role="section")
        self.header_layout.addWidget(self.title_label)
        self.header_layout.addStretch(1)  # a header made higher by even_out keeps its labels at the top
        self.header.installEventFilter(self)  # a header text that changed (a state read late): evened out again
        outer.addWidget(self.header)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(SPACING)
        outer.addLayout(self.body, 1)
        self.button_bar = QWidget()
        self.button_bar.setObjectName("credentialButtons")
        self.button_row = QHBoxLayout(self.button_bar)
        self.button_row.setContentsMargins(0, 0, 0, 0)
        self.button_row.addStretch(1)
        self.button_bar.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        outer.addWidget(self.button_bar)
        self.message = MessageArea()
        # What a command of this tab said can be that the secrets are locked (the primary password was not typed): the
        # message then has Unlock… beside it (unlock_offer), whatever the tab was doing; the human does it again.
        self.unlock_button = UnlockButton(self, None)
        self.message.shown.connect(self.unlock_button.show_for)
        # (a host whose sandbox-ai is too old for what the tab asked: its update beside the message - update_offer)
        from .update_offer import UpdateButton
        self.update_button = UpdateButton(self)
        self.message.shown.connect(lambda text: self.update_button.show_found(backend.too_old_said(text)))
        # (a host's SSH failure with a fix from here - a changed host key, a refused key: its fix beside the message)
        from . import ssh_offer
        self.ssh_fix_button = ssh_offer.FixButton(self, lambda: (getattr(self, "refresh", None) or (lambda: None))())
        self.message.shown.connect(lambda text: self.ssh_fix_button.show_for(
            *(ssh_offer.said_in(self, text) or (None, None))))
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(SPACING)
        bottom.addWidget(self.message, 1)
        bottom.addWidget(self.unlock_button, 0, Qt.AlignmentFlag.AlignTop)
        bottom.addWidget(self.update_button, 0, Qt.AlignmentFlag.AlignTop)
        bottom.addWidget(self.ssh_fix_button, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(bottom)

    def title(self):
        return self.title_label.text()

    def setTitle(self, text):  # noqa: N802 - (it was a group box's title)
        self.title_label.setText(text)

    def add_header(self, widget):
        """A label (an about text, a state line) under the title, before the stretch."""
        self.header_layout.insertWidget(self.header_layout.count() - 1, widget)
        return widget

    def add_about(self, text):
        return self.add_header(explanation(text))

    def set_list(self, widget):
        if not widget.accessibleName():  # (a group box's title named it before)
            widget.setAccessibleName(self.title_label.text())
        self.body.insertWidget(0, widget, 1)
        # A right click on a row: the tab's buttons, as they are enabled for the row(s) selected.
        from .widgets import list_menu
        list_menu(widget, self.button_entries)
        return widget

    def button_entries(self):
        """The tab's buttons in their row's order (what its list's context menu offers)."""
        found = []
        for index in range(self.button_row.count()):
            widget = self.button_row.itemAt(index).widget()
            if widget is not None:
                found.append(widget)
        return found + [entry() for entry in self.menu_only]

    def add_below(self, item):
        """A widget or layout under the list (the list gives it the room)."""
        if isinstance(item, QWidget):
            self.body.addWidget(item)
        else:
            self.body.addLayout(item)
        return item

    def add_buttons(self, *buttons):
        for button in buttons:
            self.button_row.insertWidget(self.button_row.count() - 1, button)

    def header_height(self, width):
        """The height the header needs at WIDTH (its labels wrapped there)."""
        self.ensurePolished()  # (a tab never shown yet: its labels' fonts of the style sheet first)
        # (A hidden tab's label that changed does not tell the layout: measured afresh. That asks the shown header
        # for a layout once more - eventFilter tells it from a change by this measure.)
        self.header_layout.invalidate()
        self.measured = (width, self.laid_out_height(width))
        return self.measured[1]

    def laid_out_height(self, width):
        """The header's height at WIDTH as its layout has it (what changed in a shown header has told it)."""
        layout = self.header_layout
        return layout.totalHeightForWidth(width) if layout.hasHeightForWidth() else layout.totalSizeHint().height()

    def header_width(self):
        left, _top, right, _bottom = MARGINS
        return max(1, self.width() - left - right)

    def eventFilter(self, watched, event):  # noqa: N802
        if watched is self.header and event.type() == QEvent.Type.LayoutRequest and self.resized is not None:
            # Only for a header that needs another height now: the layout asked for by header_height's own measure
            # evened out again measured again, for ever (~40 % of a core while the page was shown).
            width = self.header_width()
            if self.measured != (width, self.laid_out_height(width)):
                QTimer.singleShot(0, self.resized)
        return False

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if self.resized is not None and event.oldSize().width() != event.size().width():
            self.resized()

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if self.resized is not None and event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange,
                                                         QEvent.Type.LanguageChange):
            self.resized()


def even_out(tabs):
    """Every tab's header as high as the highest needs at the current tab's width: their lists start at the same
    height (TABS: the CredentialTabs of one QTabWidget, the current one first)."""
    tabs = [tab for tab in tabs if isinstance(tab, CredentialTab)]
    if not tabs:
        return
    width = tabs[0].header_width()
    height = max(tab.header_height(width) for tab in tabs)
    for tab in tabs:
        if tab.header.minimumHeight() != height or tab.header.maximumHeight() != height:
            tab.header.setFixedHeight(height)


def menu_entry(button):
    """A function that gives BUTTON (one kept out of a button row: hidden) as a context menu's entry - its text, whether
    it is enabled, the reason when it is not (its tooltip), and its click."""
    return lambda: (button.text(), button.isEnabled(), button.toolTip(), button.click)

