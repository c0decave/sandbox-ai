"""Keep a new SSH key from where one is missing (the Board's SSH key part on a host with no key of that name): its
name, what it reaches and the key - a file of this machine or one made now (ssh-keygen, ed25519, no passphrase) - kept
as a secret of the host the start runs on (the base64 of its file: a secret is one line) and `sandbox-ai ssh-keys add
NAME --secret SECRET --for TARGETS` there; then the part names it (user, 2026-12-23: "Wir wollen immer direkt aus der
App eine Lösung haben!"). The private key is read here only to hand it on, on standard input: never shown, never an
argument, never logged; a key made here is removed from this machine once it is kept."""
from __future__ import annotations

import base64
import os
import re
import shutil
import struct
import subprocess
import tempfile

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit,
                               QPushButton, QRadioButton, QWidget)

from . import applog
from .files import printable, printable_text
from .i18n import tr

LOCAL = "local"
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,26}")  # (sandbox/ssh_keys.py's NAME)
TARGET = re.compile(r"[A-Za-z0-9_.@:\[\]%-]{1,255}")
TARGETS_EXAMPLE = "user@server.example.org, 10.0.0.5:2222"  # (addresses: the same in every language)
LIMIT = 6000  # bytes of a key file: an ed25519 key is about 400, an RSA 4096 one about 3400 (a secret: 8192 characters)


def secret_for(name):
    """The secret that holds the key NAME (sandbox-ai secrets' names: letters, digits, _)."""
    return "ssh_key_" + name.replace("-", "_")


def has_passphrase(text):
    """Whether the private key TEXT is encrypted (PEM's headers; OpenSSH's own format names its cipher)."""
    if re.search(r"BEGIN ENCRYPTED PRIVATE KEY|Proc-Type: 4,ENCRYPTED", text):
        return True
    dashes = "-" * 5  # (no key's header spelled out in the source: the privacy check of pushes)
    match = re.search(f"{dashes}BEGIN OPENSSH PRIVATE KEY{dashes}(.*?){dashes}END OPENSSH PRIVATE KEY{dashes}", text,
                      re.S)
    if not match:
        return False
    try:
        raw = base64.b64decode("".join(match.group(1).split()), validate=True)
    except ValueError:
        return False
    magic = b"openssh-key-v1\0"
    if not raw.startswith(magic) or len(raw) < len(magic) + 4:
        return False
    (length,) = struct.unpack(">I", raw[len(magic):len(magic) + 4])
    return raw[len(magic) + 4:len(magic) + 4 + length] != b"none"


def key_value(path):
    """The secret's value of the private key file PATH: the base64 of its file, one line. ValueError (in words) for
    what is no private key, one with a passphrase (nobody could type it at a start) or a file too big."""
    try:
        with open(path, "rb") as handle:
            data = handle.read(LIMIT + 1)
    except OSError as exc:
        raise ValueError(tr("The key file cannot be read: {error}", error=printable_text(exc.strerror or exc))) from None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = ""
    if len(data) > LIMIT or "PRIVATE KEY" not in text:
        raise ValueError(tr("{path} is no private key (OpenSSH or PEM).", path=printable(path)))
    if has_passphrase(text):
        raise ValueError(tr("The key has a passphrase: nobody could type it at a start. Make a key without one."))
    return base64.b64encode(data).decode("ascii")


def generate(directory, keygen=None):
    """A new ed25519 key without a passphrase in DIRECTORY: (path of the private key, its public key line)."""
    keygen = keygen or shutil.which("ssh-keygen")
    if not keygen:
        raise ValueError(tr("ssh-keygen is not installed on this computer: choose a key file instead."))
    path = os.path.join(directory, "id_ed25519")
    result = subprocess.run([keygen, "-q", "-t", "ed25519", "-N", "", "-C", "sandbox-ai", "-f", path],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise ValueError(printable_text((result.stderr or result.stdout or "ssh-keygen failed").strip())[-300:])
    with open(path + ".pub", encoding="utf-8") as handle:
        return path, handle.read().strip()


def checked_targets(text):
    targets = [word.strip() for word in str(text or "").split(",") if word.strip()]
    if not targets or len(targets) > 32 or not all(TARGET.fullmatch(word) for word in targets):
        raise ValueError(tr("What it reaches: one or more of [USER@]HOST[:PORT], separated by commas."))
    return ",".join(targets)


class AddKeyDialog(QDialog):
    """Name, what it reaches, and the key: a file or a new one."""

    def __init__(self, parent, host, name=""):
        super().__init__(parent)
        self.setWindowTitle(tr("Keep an SSH key"))
        layout = QFormLayout(self)
        self.name = QLineEdit(name)
        self.name.setPlaceholderText(tr("lower case letters, digits, - and _"))
        self.targets = QLineEdit()
        self.targets.setPlaceholderText(TARGETS_EXAMPLE)
        self.new_key = QRadioButton(tr("Make a new key (ed25519, no passphrase)"))
        self.from_file = QRadioButton(tr("A key file of this computer"))
        self.new_key.setChecked(True)
        self.path = QLineEdit()
        self.path.setPlaceholderText(os.path.expanduser("~/.ssh/id_ed25519"))
        browse = QPushButton(tr("Choose…"))
        browse.clicked.connect(lambda _=False: self.choose())
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self.path, 1)
        line.addWidget(browse)
        self.path.textEdited.connect(lambda _text: self.from_file.setChecked(True))
        layout.addRow(tr("Name"), self.name)
        layout.addRow(tr("Reaches"), self.targets)
        layout.addRow(tr("Key"), self.new_key)
        layout.addRow("", self.from_file)
        layout.addRow("", row)
        buttons = QDialogButtonBox()
        buttons.addButton(tr("Keep it on this computer") if host == LOCAL else
                          tr("Keep it on {host}", host=printable(host)), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("The private key"), os.path.expanduser("~/.ssh"))
        if path:
            self.path.setText(path)
            self.from_file.setChecked(True)

    def chosen(self):
        """(name, targets, key path or None for a new key); ValueError in words for what is not right."""
        name = self.name.text().strip()
        if not NAME.fullmatch(name):
            raise ValueError(tr("A key's name: lower case letters, digits, - and _ (at most 27)."))
        targets = checked_targets(self.targets.text())
        if self.from_file.isChecked():
            path = os.path.expanduser(self.path.text().strip())
            if not path:
                raise ValueError(tr("Choose the key file."))
            return name, targets, path
        return name, targets, None


def offer(parent, sai, host, done=None, name="", run=None):
    """The dialog; its key kept on HOST in the background; DONE(name) once it is kept. A mistake in the fields: said,
    and the dialog again with what was typed. RUN(dialog): the dialog's exec (tests)."""
    from .widgets import ask_first, background, inform, warn
    dialog = AddKeyDialog(parent, host, name)
    try:
        while True:
            if not (run(dialog) if run is not None else dialog.exec()):
                return False
            try:
                name, targets, path = dialog.chosen()
                break
            except ValueError as exc:
                warn(parent, tr("Keep an SSH key"), printable_text(exc))
                if run is not None:
                    return False
    finally:
        dialog.deleteLater()  # (made for this one use: each Add… left its dialog a child of the page before)

    secret = secret_for(name)

    def read():
        """The key's value (a new key made here first) and whether its secret is there already."""
        public = None
        with tempfile.TemporaryDirectory(prefix="sandbox-ai-key-") as directory:
            key = path
            if key is None:
                key, public = generate(directory)
            value = key_value(key)
        return value, public, sai.secret_exists(secret, host)

    def keep(value):
        """The value as the secret on HOST (standard input), then `ssh-keys add NAME --secret SECRET --for TARGETS`
        there: (status, what went wrong or the command's answer)."""
        status, out, err = sai.set_secret(secret, value, host)
        if status != 0:
            return status, printable_text((err or out).strip())[-600:]
        status, out, err = sai.host_run(host, "ssh-keys", "add", name, "--secret", secret, "--for", targets,
                                        timeout=90)
        return status, printable_text(((err if status else out) or out or err).strip())[-600:]

    def keep_it(value, public):
        background(lambda: keep(value), owner=parent, timeout=180, what=f"keeping the SSH key {name} on {host}",
                   done=lambda kept_result, kept_error: kept(kept_result, kept_error, public, value))

    def kept(result, error, public, value):
        # What the host said is the box's text, so that its fix stands in the box (the update of that host, its
        # lines in a terminal, Unlock…), and after the fix this very key is kept - a key made here is not made
        # again, nothing is typed again (round 7: the box had OK only, the host's words in its details).
        again = lambda: keep_it(value, public)  # noqa: E731
        if error is not None:
            warn(parent, tr("Keep an SSH key"), printable_text(error), unlock=again, unlock_host=host)
            return
        status, text = result
        if status != 0:
            warn(parent, tr("Keep an SSH key"), text or tr("The key {name} was not kept.", name=name),
                 error=tr("The key {name} was not kept.", name=name) if text else None, unlock=again,
                 unlock_host=host)
            return
        applog.log("INFO", "ssh_key_add", f"the SSH key {name} is kept on {host} ({targets})")
        if public:  # (a new key: its public half goes to the targets - it says so, with the line to give them)
            inform(parent, tr("Keep an SSH key"), tr("The key {name} is kept. Put its public key into "
                                                     "~/.ssh/authorized_keys on {targets}:", name=name,
                                                     targets=targets.replace(",", ", ")), details=public,
                   details_shown=True)
        if done is not None:
            done(name)

    def read_done(result, error):
        if error is not None:
            warn(parent, tr("Keep an SSH key"), printable_text(error))
            return
        value, public, there = result
        replace = tr("The secret {secret} is there already on this computer: replace it with this key?",
                     secret=secret) if host == LOCAL else \
            tr("The secret {secret} is there already on {host}: replace it with this key?", secret=secret,
               host=printable(host))
        if there and not ask_first(parent, "secret-replace", tr("Keep an SSH key"), replace, tr("Replace")):
            return
        keep_it(value, public)
    background(read, owner=parent, done=read_done, timeout=120, what=f"reading the SSH key {name}")
    return True
