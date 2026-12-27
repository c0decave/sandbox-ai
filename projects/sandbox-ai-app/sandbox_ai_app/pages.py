"""The newer pages of the app: approvals, statistics and credentials (images: images_page.py, files: files_page.py)."""
from __future__ import annotations

import functools
import json
import os
import re
from pathlib import Path
import time

from PySide6.QtCore import QByteArray, QEvent, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QDesktopServices, QAction, QFont
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMenu, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QTabWidget, QToolButton, QToolTip, QVBoxLayout,
    QWidget,
)

from . import applog
from . import said_fix
from . import backend, host_context, theme, widgets
from .approvals_bulk import BulkMixin
from .approvals_sections import AllowedSection, BlockedSection, ContextHeader, kind_word, run_for_tab
from .files import printable, printable_text
from .state import choose_folder
from .i18n import N_, language as i18n_language, tr
from .widgets import (
    MONO, SORT_ROLE, AsyncCommand, ago, ask_first, background, bars, choose, compact_combo, confirm, disclosure,
    explanation,
    fill, find_row, fit_columns, flow, outcome,
    plain_label, row_key, safe_tooltip, selected, selected_rows, set_enabled, table, together, warn,
)

from .part_loader import run_part


# -- the rest of this module is in parts (PAGES_PARTS, beside it) --
# pages.py was one file of 3712 lines; since 0.2.83 its code is in pages_NN_*.py. Each part runs in
# THIS module's namespace, in order, as if its text stood here: every name is still pages.NAME, and a test's
# monkeypatch.setattr(pages, "NAME", ...) reaches the code that moved (a module of its own would read its own globals).

PAGES_PARTS = (
    "pages_01_helpers.py",
    "pages_02_approvals.py",
    "pages_03_statistics.py",
)

for _part in PAGES_PARTS:
    run_part(globals(), _part)
