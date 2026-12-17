"""Small things the pages and dialogs of the app's windows share (split out of ui.py, which re-exports them)."""
from __future__ import annotations

import os

from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QPlainTextEdit

from .widgets import outcome

from .ui_hooks import short_notice, warn


STATE_WAIT = 30  # seconds a look at a project folder (its state, whether it exists) may take


def report(parent, title, result, error):
    """The outcome of a background sandbox-ai command, as plain text (its output may quote the agent)."""
    status, out, err = outcome(result, error)
    # Neither blocks the window: a question may wait meanwhile, and it must stay answerable.
    if status == 0:
        short_notice(parent, title, (out + err).strip())
    else:
        warn(parent, title, (out + err).strip(), modal=False)
    return status


def buddy(text, widget):
    """A label for WIDGET: its buddy (a screen reader names the field by it), and WIDGET's accessible name."""
    label = QLabel(text)
    label.setBuddy(widget)
    if not widget.accessibleName():
        widget.setAccessibleName(text.replace("&", ""))
    return label


def set_accessible(widget, name):
    """NAME as WIDGET's accessible name, and of the field inside a compound one (a path or list field)."""
    widget.setAccessibleName(name)
    for kind in (QLineEdit, QComboBox, QPlainTextEdit):
        for child in widget.findChildren(kind):
            if not child.accessibleName():
                child.setAccessibleName(name)
LOCAL = "local"  # Instance.host of this machine's own sandboxes


def same_folder(a, b):
    """True if the folders A and B are the same (as resolved paths); False when either is empty."""
    if not a or not b:
        return False
    return os.path.realpath(os.path.expanduser(str(a))) == os.path.realpath(os.path.expanduser(str(b)))


def alive(widget):
    """Whether WIDGET's C++ object still exists (a late result of a background call must not touch a deleted one)."""
    try:
        from shiboken6 import isValid
        return isValid(widget)
    except ImportError:  # pragma: no cover - PySide6 always has it
        return True
