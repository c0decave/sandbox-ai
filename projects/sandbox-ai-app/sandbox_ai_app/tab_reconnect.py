"""The reconnect icon on a terminal tab (user 2026-12-25): a tab whose attach dropped - the SSH connection to a session on
another host broke - while its session runs on carries a small turning arrow right of its name, before its [x]. A click
reconnects the tab (TerminalsPage.reattach: the tab's own attach again, in its place); the icon goes once the tab is
connected again (the new terminal has none) and with the tab (Qt deletes a tab's buttons with it). No text: its tooltip
and accessible name say Reconnect; the tab's right click has the same command."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QTabBar, QToolButton
from shiboken6 import isValid

from . import button_icons, theme
from .host_shell import BUTTON_ICON, BUTTON_WIDTH
from .i18n import tr
from .widgets import TAB_CLOSE_SIZE, safe_tooltip, set_tab_button, tab_close_button

NAME = "tabReconnect"  # the button's object name
ICON = "reconnect"  # its drawing (button_icons.SVGS)
SIDE = QTabBar.ButtonPosition.RightSide  # the holder of the tab's [x] (InsetCloseTabBar) holds it too


def button_of(bar, index):
    """The reconnect button of tab INDEX of BAR, or None."""
    holder = bar.tabButton(index, SIDE) if 0 <= index < bar.count() else None
    if holder is None or not isValid(holder):
        return None
    found = holder.findChild(QToolButton, NAME, Qt.FindChildOption.FindDirectChildrenOnly)
    return found if found is not None and isValid(found) else None


def paint(button):
    """BUTTON's turning arrow in the theme's text colour now (light and dark alike)."""
    button.setIcon(button_icons.icon(ICON, theme.colors()["text"], BUTTON_ICON))


def show(bar, index, act):
    """Tab INDEX of BAR carries the reconnect button (made once: nothing moves while it is there); a click calls ACT.
    Returns the button."""
    found = button_of(bar, index)
    if found is not None:
        return found
    holder = bar.tabButton(index, SIDE)
    if holder is None or getattr(holder, "close_button", None) is None:
        holder, _close = tab_close_button(bar)
        set_tab_button(bar, index, SIDE, holder)
    button = QToolButton(holder)
    button.setObjectName(NAME)
    button.setAutoRaise(True)
    button.setFixedSize(QSize(BUTTON_WIDTH, TAB_CLOSE_SIZE))
    button.setIconSize(QSize(BUTTON_ICON, BUTTON_ICON))
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # (the terminal keeps the keyboard; the right click has it too)
    button.setToolTip(safe_tooltip(tr("Reconnect")))
    button.setAccessibleName(tr("Reconnect"))
    paint(button)
    button.clicked.connect(lambda _checked=False: act())
    holder.layout().insertWidget(0, button)  # (right of the tab's name, before its other small buttons and the [x])
    button.show()
    relayout(bar, index, holder)
    return button


def hide(bar, index):
    """Tab INDEX of BAR without its reconnect button (none: nothing changes)."""
    button = button_of(bar, index)
    if button is None:
        return
    holder = button.parentWidget()
    holder.layout().removeWidget(button)
    button.hide()
    button.setParent(None)
    button.deleteLater()
    relayout(bar, index, holder)


def relayout(bar, index, holder):
    """The holder has another width: the tab bar measures tab INDEX again."""
    holder.layout().activate()
    holder.adjustSize()
    bar.setTabText(index, bar.tabText(index))  # (it asks every button for its size again)
    bar.updateGeometry()


def restyle(bar):
    """Another theme: every reconnect button of BAR in its colours."""
    for index in range(bar.count()):
        button = button_of(bar, index)
        if button is not None:
            paint(button)
