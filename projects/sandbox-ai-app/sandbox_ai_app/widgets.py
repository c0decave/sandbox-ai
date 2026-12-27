"""Small widgets and helpers shared by the pages.

Everything that shows text from sandbox-ai or from a sandbox (host names, URLs, file names, command output)
shows it as plain text: message boxes, labels and form rows force Qt.PlainText, tooltips are escaped. Long
work never runs on the GUI thread: AsyncCommand runs a command (in its own process group, so Cancel ends it
and its children), ThreadCall runs a function, Task shows either inline with a Cancel button."""
from __future__ import annotations

import contextlib
import html
import os
import re
import signal
import sys
import threading
import time
import weakref

from PySide6.QtCore import (
    QAbstractItemModel, QAbstractTableModel, QEvent, QItemSelection, QItemSelectionModel, QModelIndex, QObject, QPoint,
    QProcess, QRect, QSize, Qt, QTimer, Signal, Slot,
)
from PySide6 import QtGui
from PySide6.QtGui import (
    QAction, QBrush, QColor, QFont, QFontMetrics, QPainter, QPalette, QTextDocument, QTextOption,
)
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLayout, QLineEdit, QMenu, QMessageBox, QPlainTextEdit,
    QProgressBar,
    QPushButton, QScrollArea, QSizePolicy, QSpacerItem, QStyle, QStyledItemDelegate, QTabBar,
    QTableView, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget, QWidgetItem,
)

from . import i18n, l10n, tables, theme
from . import applog
from .i18n import N_, tr

from .part_loader import run_part


# -- the rest of this module is in parts (WIDGETS_PARTS, beside it) --
# widgets.py was one file of 6134 lines; since 0.2.83 its code is in widgets_NN_*.py. Each part runs in
# THIS module's namespace, in order, as if its text stood here: every name is still widgets.NAME, and a test's
# monkeypatch.setattr(widgets, "NAME", ...) reaches the code that moved (a module of its own would read its own globals).

WIDGETS_PARTS = (
    "widgets_01_text_messages.py",
    "widgets_02_fitting.py",
    "widgets_03_asking_background.py",
    "widgets_04_tables_menus.py",
    "widgets_05_tabs_controls.py",
)

for _part in WIDGETS_PARTS:
    run_part(globals(), _part)


def copy_to_clipboard(text, selection=False):
    """TEXT onto the clipboard (SELECTION: the primary selection, where there is one); True when it holds TEXT
    afterwards - read back, which Qt answers at once for its own data. False: it did not take it (Wayland without
    the focus, an owner lost or refusing): say NOT_COPIED then, never "Copied" (class review R2-10)."""
    board = QApplication.clipboard()
    mode = QtGui.QClipboard.Mode.Selection if selection else QtGui.QClipboard.Mode.Clipboard
    if selection and not board.supportsSelection():
        return False
    board.setText(text, mode)
    return board.text(mode) == text


def not_copied():
    return tr("Not copied: the clipboard did not take it.")
