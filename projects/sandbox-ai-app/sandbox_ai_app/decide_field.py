"""--decide in the forms: the decisions per kind of question as three drop-downs, one per kind - young packages (a
package version younger than the minimum age), new packages (a package whose first release is new) and pushes (a push
or a publishing write the privacy check has warnings about) - each Ask (the default: you are asked), Allow (passes
without a question) or Deny (refused without one); every pass and refusal is recorded. The field speaks in the
launcher's values (young-packages=allow, ...): value() lists only what is not "ask", as --decide takes it. Used by the
Start page's form and the Board's Approvals and rules part."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QGridLayout, QLabel, QWidget

from .i18n import N_, tr
from .files import printable
from .widgets import plain_label, safe_tooltip

OPTION = "--decide"
# (category, label, what it decides) - sandbox-ai's runtime.DECIDE_CATEGORIES, in its order (a test keeps them alike)
KINDS = (("young-packages", N_("Young packages"),
          N_("A package version younger than the minimum age (14 days unless set otherwise)")),
         ("new-packages", N_("New packages"),
          N_("A package whose first release is new, where new names are asked about")),
         ("pushes", N_("Pushes"), N_("A push or a publishing write the privacy check has warnings about")))
VALUES = (("ask", N_("Ask")), ("allow", N_("Allow")), ("deny", N_("Deny")))
VALUE_TIPS = {"ask": N_("You are asked, as without this setting."),
              "allow": N_("Passes without a question; each one is recorded."),
              "deny": N_("Refused without a question; each one is recorded.")}
ALWAYS_ASKED = N_("A known malicious package is never covered: its own question, as always.")


HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
IPV4 = re.compile(r"(?:(?:25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])\.){3}(?:25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])")


def hosted_key(category):
    """CATEGORY is pushes@HOST - a decision for the pushes (and publishing writes) to one host and the names below
    it, which this field has no drop-down for and keeps as it is. HOST: a DNS name in lower case (its last label no
    number) or an IPv4 address, as the launcher's decide_host takes it; a start refuses anything else."""
    kind, at, host = category.partition("@")
    if kind != "pushes" or not at or not 0 < len(host) <= 253:
        return False
    labels = host.split(".")
    return all(HOST_LABEL.fullmatch(label) for label in labels) and (
        not labels[-1].isdigit() or IPV4.fullmatch(host) is not None)


def read(word):
    """(category, value) of one --decide WORD as the launcher reads it (decide_option: stripped, lowercase), or None;
    the category is also pushes@HOST (hosted_key)."""
    category, equals, value = str(word).partition("=")
    category, value = category.strip().lower(), value.strip().lower()
    if equals and (category in dict.fromkeys(kind[0] for kind in KINDS) or hosted_key(category)) and \
            value in dict(VALUES):
        return category, value
    return None


def parse(values):
    """{category: value} of the --decide VALUES ("category=value" words) the launcher takes for the three kinds; any
    other word is left out (a host's: hosted), the later of one category wins."""
    found = {}
    for word in values or []:
        one = read(word)
        if one is not None and "@" not in one[0]:
            found[one[0]] = one[1]
    return found


def hosted(values):
    """The --decide words of VALUES that are for one host (pushes@HOST=VALUE), in their normal form, the later of one
    host winning, in the order first given: kept by the field as they are."""
    found = {}
    for word in values or []:
        one = read(word)
        if one is not None and "@" in one[0]:
            found[one[0]] = one[1]
    return [f"{key}={value}" for key, value in found.items()]


def unreadable(values):
    """The words of VALUES the launcher cannot read (it refuses a start with one): not shown by the field."""
    return [str(word) for word in values or [] if read(word) is None]


class DecideField(QWidget):
    """Three drop-downs (boxes, by category), each with the launcher's values as data."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.boxes, self.hosted = {}, []  # (hosted: the decisions for one host, kept as they are)
        for row, (category, label, what) in enumerate(KINDS):
            box = QComboBox()
            for value, words in VALUES:
                box.addItem(tr(words), value)
            box.setAccessibleName(tr(label))
            box.setToolTip(safe_tooltip(f"{tr(what)}\n{tr(ALWAYS_ASKED)}"))
            for index, (value, _) in enumerate(VALUES):
                box.setItemData(index, safe_tooltip(tr(VALUE_TIPS[value])), Qt.ItemDataRole.ToolTipRole)
            box.currentIndexChanged.connect(lambda _=0: self.changed.emit())
            text = QLabel(tr(label))
            text.setBuddy(box)
            layout.addWidget(text, row, 0)
            layout.addWidget(box, row, 1)
            self.boxes[category] = box
        layout.setColumnStretch(2, 1)
        # A word the launcher cannot read stays in the setting it came from (a hand-edited file or line) and is not
        # one of the three choices: said here, not shown as Ask.
        self.note = plain_label("", role="danger")
        self.note.setHidden(True)
        layout.addWidget(self.note, len(KINDS), 0, 1, 3)

    def value(self):
        """The --decide values: "category=value" for each kind that is not left at Ask, then the decisions for one
        host (pushes@HOST=value) it was given."""
        return [f"{category}={box.currentData()}" for category, box in self.boxes.items()
                if box.currentData() != "ask"] + list(self.hosted)

    def set_value(self, values):
        """Show VALUES (--decide words); a kind not named is Ask. One change is said when something changed."""
        wanted = parse(values)
        before = self.value()
        self.hosted = hosted(values)
        left = unreadable(values)
        self.note.setText(tr("Not a decision the launcher reads: {words}. Changing a drop-down removes them.",
                             words=", ".join(printable(word) for word in left)) if left else "")
        self.note.setHidden(not left)
        for box in self.boxes.values():
            box.blockSignals(True)
        try:
            for category, box in self.boxes.items():
                box.setCurrentIndex(max(0, box.findData(wanted.get(category, "ask"))))
        finally:
            for box in self.boxes.values():
                box.blockSignals(False)
        if self.value() != before:
            self.changed.emit()
