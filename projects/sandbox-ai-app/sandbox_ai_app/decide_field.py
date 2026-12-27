"""--decide in the forms: the decisions per kind of question as three drop-downs, one per kind - young packages (a
package version younger than the minimum age), new packages (a package whose first release is new) and pushes (a push
or a publishing write the privacy check has warnings about) - each Ask (the default: you are asked), Allow (passes
without a question) or Deny (refused without one); every pass and refusal is recorded. The field speaks in the
launcher's values (young-packages=allow, ...): value() lists only what is not "ask", as --decide takes it. Used by the
Start page's form and the Board's Approvals and rules part."""
from __future__ import annotations

import ipaddress
import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QGridLayout, QLabel, QPlainTextEdit, QWidget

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


# The URL guard's kinds (proxy requests, URLs in requests, relay services, exfiltration services) and test-actions: no
# drop-down here (the window Security test allowances… sets them; a project file or a preset may hold them): the field keeps
# their words as they are, like a decision for one host. KIND -> its values (runtime.GUARD_VALUES; a test keeps them alike).
# The attack patterns (security test patterns: runtime.ATTACK_*; a test keeps them alike) take a base and, after a +,
# `except=SUBRULE[:ask],...` or `allow=LABEL,...`.
ATTACK_CATEGORIES = ("xss", "sqli", "path-traversal", "command-injection", "destructive-http", "destructive-sql")
ATTACK_BASES = ("report", "ask", "block", "allow")
ATTACK_EXCEPTIONS = {"sqli": ("destructive-sql",), "command-injection": ("destructive-commands",)}
ATTACK_LABELS = {
    "xss": ("script-tag", "event-handler", "svg-onload", "javascript-url", "html-injection", "js-call", "polyglot"),
    "sqli": ("tautology", "comment-terminator", "union-select", "time-based", "error-based", "schema-probe",
             "boolean-blind", "order-by-probe"),
    "path-traversal": ("dot-dot", "sensitive-file", "wrapper", "null-byte"),
    "command-injection": ("separator-command", "command-substitution", "reverse-shell", "shell-evasion",
                          "destructive-commands"),
    "destructive-http": ("delete", "put", "patch", "webdav", "post-paths"),
    "destructive-sql": ("drop", "truncate", "delete", "alter", "user", "grant", "update", "update-with-where", "insert",
                        "admin", "file", "shutdown")}
GUARD_VALUES = {"proxy-requests": ("deny", "ask", "allow-inner", "allow"),
                "embedded-urls": ("report", "ask", "block", "allow"),
                "relays": ("deny", "ask", "allow"), "exfil": ("deny", "ask", "allow", "allow-oob"),
                "untrusted-certs": ("deny", "ask", "allow", "allow-logins"), "revocation": ("soft", "hard", "off"),
                "address-names": ("ask", "allow"), "parse-safety": ("on", "off"), "canaries": ("block", "report"),
                **{kind: ATTACK_BASES for kind in ATTACK_CATEGORIES}}
GUARD_LAX = {"proxy-requests": ("ask", "allow-inner", "allow"), "embedded-urls": ("allow", "report"),
             "relays": ("ask", "allow"), "exfil": ("ask", "allow", "allow-oob"),
             "untrusted-certs": ("ask", "allow", "allow-logins"), "revocation": ("off",), "address-names": ("allow",), "parse-safety": ("off",),
             "canaries": ("report",),
             **{kind: ("allow", "report", "ask") for kind in ATTACK_CATEGORIES}}
TEST_ACTIONS = ("ssrf", "proxy-requests", "relays", "oob-callback", "exfil", "xss", "sqli", "path-traversal",
                "command-injection", "destructive-http", "destructive-sql")
HOST_LABEL = re.compile(r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?")  # (a compose service has an underscore)
IPV4 = re.compile(r"(?:(?:25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])\.){3}(?:25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])")


def hosted_key(category):
    """CATEGORY is pushes@HOST - a decision for the pushes (and publishing writes) to one host and the names below
    it, which this field has no drop-down for and keeps as it is. HOST: a DNS name in lower case (its last label no
    number) or an IPv4 address, as the launcher's decide_host takes it; a start refuses anything else."""
    kind, at, host = category.partition("@")
    if kind not in ("pushes", *GUARD_VALUES, "test-actions") or not at or not 0 < len(host) <= 253:
        return False
    if ":" in host:  # (an IPv6 address in its short form: the launcher's decide_host)
        try:
            return str(ipaddress.IPv6Address(host)) == host
        except ValueError:
            return False
    labels = host.split(".")
    return all(HOST_LABEL.fullmatch(label) for label in labels) and (
        not labels[-1].isdigit() or IPV4.fullmatch(host) is not None)


def attack_value(kind, value):
    """(base, allows) of the attack KIND's VALUE (a base, then `+except=...` and `+allow=...` as the launcher takes them),
    or None where it takes none: allows says whether labels pass."""
    base, *modifiers = value.split("+")
    if base not in ATTACK_BASES:
        return None
    seen, allows = set(), False
    for modifier in modifiers:
        word, _, items = modifier.partition("=")
        names = [item for item in items.split(",") if item]
        if not names or word in seen:
            return None
        seen.add(word)
        if word == "except":
            if any(name.partition(":")[0] not in ATTACK_EXCEPTIONS.get(kind, ()) or name.partition(":")[2] not in (
                    "", "ask", "block") for name in names):
                return None
        elif word == "allow" and base != "allow":
            if any(name not in ATTACK_LABELS[kind] for name in names):
                return None
            allows = True
        else:
            return None
    return base, allows


def read(word):
    """(category, value) of one --decide WORD as the launcher reads it (decide_option: stripped, lowercase), or None;
    the category is also pushes@HOST (hosted_key)."""
    category, equals, value = str(word).partition("=")
    category, value = category.strip().lower(), value.strip().lower()
    kind = category.partition("@")[0]
    if equals and kind in ATTACK_CATEGORIES and (category == kind or hosted_key(category)) and \
            attack_value(kind, value) is not None:
        return category, value
    if equals and kind in GUARD_VALUES and (category == kind or hosted_key(category)) and value in GUARD_VALUES[kind]:
        return category, value
    if equals and kind == "test-actions" and (category == kind or hosted_key(category)) and (
            value in ("all", "none") or (value.split(",") and all(item in TEST_ACTIONS for item in value.split(",")))):
        return category, value
    if equals and (category in dict.fromkeys(kind[0] for kind in KINDS) or hosted_key(category)) and \
            value in dict(VALUES):
        return category, value
    return None


def loosens(category, value):
    """(CATEGORY, VALUE) - a decision as read() gives it - opens what a start would refuse or ask about: an allow, and
    for the URL guard's kinds also ask or report where the default refuses; test-actions for any action but none."""
    kind = category.partition("@")[0]
    if kind == "test-actions":
        return value != "none"
    if kind in ATTACK_CATEGORIES:  # (allow, report and ask let pass what a block held; +allow= lets labels pass)
        found = attack_value(kind, value)
        return found is not None and (found[0] in GUARD_LAX[kind] or found[1])
    if kind in GUARD_LAX:
        return value in GUARD_LAX[kind]
    return value == "allow"


def parse(values):
    """{category: value} of the --decide VALUES ("category=value" words) the launcher takes for the three kinds; any
    other word is left out (a host's: hosted; the URL guard's: hosted), the later of one category wins."""
    found = {}
    for word in values or []:
        one = read(word)
        if one is not None and "@" not in one[0] and one[0] in dict.fromkeys(kind[0] for kind in KINDS):
            found[one[0]] = one[1]
    return found


def hosted(values):
    """The --decide words of VALUES that are for one host (pushes@HOST=VALUE), or of the URL guard's kinds and
    test-actions (no drop-down here), in their normal form, the later of one key winning, in the order first given:
    kept by the field as they are."""
    found = {}
    for word in values or []:
        one = read(word)
        if one is not None and ("@" in one[0] or one[0] not in dict.fromkeys(kind[0] for kind in KINDS)):
            found[one[0]] = one[1]
    return [f"{key}={value}" for key, value in found.items()]


EXAMPLE_CA = "=/home/me/ca.pem"
EXAMPLE_HOST = "lab.example.test"  # (a host as the field shows one: no word of a language)
CERT_WORD = re.compile(r"untrusted-certs@([^=]+)=allow")
CERT_TIP = N_("Hosts whose certificate the system does not trust (self-signed, expired, a private CA), one per line: "
              "their programs get a certificate of the session CA and work without -k (--decide "
              "untrusted-certs@HOST=allow). Otherwise a program that checks fails as on the server itself, curl -k "
              "works.")


def cert_hosts(values):
    """The hosts of the --decide untrusted-certs@HOST=allow words of VALUES, in the order first given, each once."""
    return list(dict.fromkeys(match[1] for match in (CERT_WORD.fullmatch(word) for word in hosted(values)) if match))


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
        # The hosts whose untrusted certificate is allowed (untrusted-certs@HOST=allow): one per line.
        self.certs = QPlainTextEdit()
        self.certs.setPlaceholderText(EXAMPLE_HOST)
        self.certs.setMaximumHeight(64)
        self.certs.setAccessibleName(tr("Untrusted certificates allowed for"))
        self.certs.setToolTip(safe_tooltip(tr(CERT_TIP)))
        self.certs.textChanged.connect(lambda: (self.check_certs(), self.changed.emit()))
        self.certs_note = plain_label("", role="danger")
        self.certs_note.setHidden(True)
        certs_label = QLabel(tr("Untrusted certificates allowed for"))
        certs_label.setBuddy(self.certs)
        layout.addWidget(certs_label, len(KINDS), 0)
        layout.addWidget(self.certs, len(KINDS), 1, 1, 2)
        layout.addWidget(self.certs_note, len(KINDS) + 2, 0, 1, 3)
        # A word the launcher cannot read stays in the setting it came from (a hand-edited file or line) and is not
        # one of the three choices: said here, not shown as Ask.
        self.note = plain_label("", role="danger")
        self.note.setHidden(True)
        layout.addWidget(self.note, len(KINDS) + 1, 0, 1, 3)

    def check_certs(self):
        """Say which lines of the untrusted certificates' hosts are no host the launcher takes (they are left out)."""
        wrong = [line.strip() for line in self.certs.toPlainText().splitlines()
                 if line.strip() and not hosted_key(f"untrusted-certs@{line.strip().lower()}")]
        self.certs_note.setText(tr("Not a host name (a DNS name in lower case, no scheme, port or wildcard): {hosts}",
                                   hosts=", ".join(printable(line) for line in wrong)) if wrong else "")
        self.certs_note.setHidden(not wrong)

    def value(self):
        """The --decide values: "category=value" for each kind that is not left at Ask, then the decisions for one
        host (pushes@HOST=value) it was given."""
        words = [f"untrusted-certs@{host}=allow" for host in dict.fromkeys(
            line.strip().lower() for line in self.certs.toPlainText().splitlines()) if hosted_key(f"untrusted-certs@{host}")]
        return [f"{category}={box.currentData()}" for category, box in self.boxes.items()
                if box.currentData() != "ask"] + list(self.hosted) + words

    def set_value(self, values):
        """Show VALUES (--decide words); a kind not named is Ask. One change is said when something changed."""
        wanted = parse(values)
        before = self.value()
        found = cert_hosts(values)
        self.hosted = [word for word in hosted(values) if not CERT_WORD.fullmatch(word)]
        self.certs.blockSignals(True)
        self.certs.setPlainText("\n".join(found))
        self.certs.blockSignals(False)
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
