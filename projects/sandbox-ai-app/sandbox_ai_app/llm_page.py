"""The LLM servers page (sandbox-ai llm): the endpoints kept on this machine or on a host of `sandbox-ai hosts`,
with Add, Edit, Check, Models and Remove, as the web interface's LLM page offers them.

Every command runs in the background (`sandbox-ai llm ...` here, `sandbox-ai hosts run HOST -- llm ...` for a
host), only while the page is shown or a button asks: no command at every start of the app.

An API key typed in is kept as a secret of sandbox-ai on the server's host (`sandbox-ai secrets set NAME`, over SSH for
another host, the value on standard input) after `llm add` accepted the server, and the endpoint only names that
secret (--api-key-secret NAME): the key is never on a command line, in a file of the app or in sandbox-ai's llm.json.

The dialog (new or Edit…, a double-click) checks the name as it is typed (the character that cannot be in it, a
name to use instead; OK only for a valid one) and stays open with everything typed whatever goes wrong: a field the
CLI would refuse, a question answered No, `llm add` refusing (its message shown in the dialog). Test connection
lists the models of a server not saved yet (`sandbox-ai wizard models --kind --url --json`: nothing is stored; a
secret named goes as --api-key-secret where that host knows it, and when sandbox-ai refuses to send it over plain http
to an address outside the local networks the dialog asks (llm-insecure, naming the host and the URL) and tests again
with --insecure-http, which the server is then saved with; an OpenAI-compatible server cannot be asked that way, so
`llm check` runs once it is saved; an edited server whose address and key are as saved: `llm models NAME`) and fills
the Default model choice. Edit prefills from
`llm show NAME --json` and saves with --replace, every setting kept - the CA it has stays by itself, and only a file
named in the dialog replaces it - after a yes naming what changes (llm-replace).

Models lists a server's models in a table (the columns the server has values for, loaded first, a filter) where one
becomes the server's default model (Use as default: `llm add --replace --model`, its other settings kept, asked
first: llm-replace) or is copied as NAME:MODEL for --llm.

What the CLI or a host answers is shown through printable(); names that go back as arguments are checked first
(never one that reads as an option). The dialog also offers the further options of `llm add`: headers the proxy adds
from secrets (--header-secret), a CA (--ca, a file of that host), plain http to a public address (--insecure-http,
asked first: llm-insecure) and replacing an endpoint of the same name (--replace); Show runs `llm show`.

Parameters… edits the sampling parameters of the selected server (llm_params.ParamsDialog): every model's, or the
model selected in the models table (another model of the server can be chosen in the dialog), each with Force, the
loop guard and whether the server may unload its other models; read with `llm show NAME --json` and `llm params --kind
KIND --json` (the names, types and ranges come from sandbox-ai there), checked before the dialog closes and saved with
`llm set NAME [--model MODEL] --reset ...` (a refusal shown in the dialog). A sandbox-ai without `llm params` (this
machine's, or a host's once asked) leaves the button disabled, its tooltip saying why.

Cloud provider: the dialog of a new server offers OpenRouter, Mistral and Melious (sandbox-ai 0.2.72: `llm providers
--json`, read on that host when one is chosen, `llm add NAME --provider P`): the choice fills the kind, URL, Anthropic
API and the key's secret name from the provider's preset, says where the requests go (its data note) and shows what
each agent can do there (ok, note, cannot: the note in the tooltip). The key goes through the secret flow above, as
for any server. A sandbox-ai without `llm providers` is told to update. The list has a Provider column, the models
table the provider's fields (tools, vision, reasoning, context, output, prices; a model that takes no chat greyed).

For all hosts (sandbox-ai llm share; llm_share_view.py): the column says whether a server is shared with every host of
that host's sandbox-ai hosts and how many hosts have it ready (each host's state in its tooltip), or that it is a copy
managed from another machine; For all hosts… (also on right-click) opens the server's sharing properties - the flag,
one key tick per host, each host's state - and the Edit dialog has the flag too (applied once the server is saved).
A key newly sent to a host, and unsharing, are asked first (llm-share-key, llm-unshare)."""
from __future__ import annotations

import functools
import json
import re

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QVBoxLayout, QWidget,
)

from .files import printable, printable_text
from .host_choice import follow_hosts, follow_note, on_host
from . import applog
from . import backend, theme, unlock_offer, widgets
from . import llm_params as LP
from . import wizard_llm as WL
from . import model_profile as MP
from . import model_profile_view as MPV
from .i18n import N_, tr
from .lazy import lazy, lazy_module
from .model_combo import searchable
from .name_fields import NameField
from .widgets import (
    ask_first, background, delete_key, explanation, fill, flow, multi_select, outcome, plain_label, report_each,
    row_key, run_each, safe_tooltip, selected_keys, set_enabled, several, show_text, shown_as_text, table,
    warn,
)

# The LLM page's windows: loaded when the page first opens one (the Sessions page imports this module for its status
# line alone, at the app's start).
lazy_module(globals(), "LLV", ".llm_loaded_view")
lazy_module(globals(), "LPV", ".llm_params_view")
lazy_module(globals(), "LSV", ".llm_share_view")

# As sandbox-ai llm checks them (llm.py: NAME, SECRET, MODEL_NAME, VPN_PROFILE, URL).
NAME = WL.NAME
SECRET = WL.SECRET
MODEL = WL.MODEL
VPN = NAME
HEADER = WL.HEADER
RESERVED_HEADERS = WL.RESERVED_HEADERS
SORTS = (("loaded", N_("loaded first")), ("name", N_("by name")), ("size", N_("by size")))
HEADER_EXAMPLE = "X-Gateway-Key=GATEWAY_KEY"
URL = WL.URL
LOCAL = "local"  # this machine, as sandbox-ai hosts names it
HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
KINDS = (("lmstudio", N_("LM Studio")), ("ollama", N_("Ollama")), ("llamacpp", N_("llama.cpp server")),
         ("vllm", N_("vLLM")), ("openai-compatible", N_("OpenAI-compatible server (a gateway, LiteLLM, …)")))
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode")
NAME_EXAMPLE = WL.NAME_EXAMPLE
URL_EXAMPLE = "http://192.168.1.20:1234"
MODEL_EXAMPLE = "qwen2.5-coder:7b"
SECRET_EXAMPLE = "LLM_KEY"
VPN_EXAMPLE = "home"
LIST_SECONDS, ADD_SECONDS, CHECK_SECONDS, MODELS_SECONDS, REMOVE_SECONDS = 60, 90, 150, 120, 60
PARAMS_SECONDS = 60
SHOW_SECONDS = 60
SHARE_SECONDS = 600  # llm share/unshare: SSH to every host of that host's list (a key: a few commands each)
CONNECTION = ("kind", "url", "secret", "headers", "ca")  # what decides how the server is reached


def valid_name(name):
    """NAME if it may go back to sandbox-ai as an endpoint's name (never one that reads as an option), else None."""
    return WL.valid_name(name)


def valid_host(name):
    return name if name == "local" or (isinstance(name, str) and not name.startswith("-") and HOST.fullmatch(name)) \
        else None


def endpoints_of(out):
    """([endpoint dict], [line]) of `sandbox-ai llm list --json`: an endpoint the CLI found unusable is reported in a
    line of its own before the JSON. ValueError: no list in the answer."""
    text, notes = out or "", []
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        lines = text.splitlines()
        start = next((i for i, line in enumerate(lines) if line.startswith("[")), None)
        if start is None:
            raise ValueError(text.strip()[-500:] or "no answer") from None
        notes = [line for line in lines[:start] if line.strip()]
        try:
            data = json.loads("\n".join(lines[start:]))
        except (ValueError, RecursionError):
            raise ValueError(text.strip()[-500:]) from None
    if not isinstance(data, list):
        raise ValueError("not a list of endpoints")
    return [e for e in data if isinstance(e, dict) and isinstance(e.get("name"), str)], notes


def text_of(value, limit=300):
    """A value of the CLI or a host as one line for the screen."""
    if value is None or value is False:
        return ""
    if isinstance(value, (list, tuple)):
        value = ", ".join(str(v) for v in value)
    return printable(str(value))[:limit]


def lines_of(text, limit=6000):
    """Output of the CLI or a host for a text view: each line printable, the end kept."""
    return "\n".join(printable(line) for line in str(text or "").strip()[-limit:].splitlines())


def failure(result, error):
    """The message of a failed command (its error output, else its output)."""
    status, out, err = outcome(result, error)
    return lines_of((err or out).strip()[-1500:]) or tr("exit status {status}", status=status)


def add_argv(fields):
    """The arguments of `sandbox-ai llm add` for FIELDS (see LlmDialog.request), each value checked as sandbox-ai
    llm checks it and none that reads as an option; ValueError says what is wrong. Keys are not among them."""
    return WL.server_argv(fields)


def colored(label, status):
    """LABEL's text in a status colour ("ok", "bad"; None: the usual one)."""
    widgets.set_sheet(label, f"color: {theme.color(status)};" if status else "")


class LlmDialog(QDialog):
    """A new LLM server, or EXISTING (its fields as wizard_llm.fields_of gives them) edited: its name, kind, URL,
    default model, VPN profile and key. REMOTE: the key is a secret of that host, named only (the value cannot reach
    it without a command line). RUN(*args, timeout=...) runs a sandbox-ai command on that host (blocking: in the
    background) for Test connection; TAKEN: the names registered there. REQUIRE(options) raises backend.HostTooOld
    when that host's `wizard models` does not know OPTIONS (backend.require_options; None: this machine's own).

    OK hands the fields to ON_SAVE(fields, value) - the page saves while the dialog stays open - and the dialog
    closes only once it saved (finish); failed(message) keeps it open with everything typed."""

    def __init__(self, parent=None, host_label="", remote=False, existing=None, run=None, taken=(), require=None,
                 sai=None, host=LOCAL, draft=None, shared=None):
        """DRAFT (a new server only): the key of what was typed and not saved (drafts.py), filled in again - never
        the key typed, nor plain http outside the local networks or Replace (chosen anew each time). SHARED: whether
        the server is for all hosts now (llm share; the box For all hosts), None where it cannot be (a copy another
        machine manages)."""
        super().__init__(parent)
        self.remote, self.existing, self.run, self.taken = remote, existing, run, set(taken or ())
        self.sai = sai  # this machine's sandbox-ai: the models' traffic light (model_profile.support_of)
        self.host = host or LOCAL  # where the server is kept: its CA file is chosen from that host's files
        self.host_label, self.require = host_label, require
        self.insecure_confirmed = None  # the URL plain http outside the local networks was allowed for (Test)
        self.on_save, self.saved, self.saving, self.check_after, self.tests = None, False, False, False, 0
        self.suggestion = None
        editing = existing is not None
        self.title_text = tr("Edit LLM server") if editing else tr("New LLM server")
        self.setWindowTitle(tr("Edit the LLM server {name} on {host}", name=printable(existing.get("name", "")),
                               host=host_label) if editing else tr("New LLM server on {host}", host=host_label))
        layout = QVBoxLayout(self)
        self.form = QFormLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText(NAME_EXAMPLE)
        self.name.setAccessibleName(tr("Name"))
        self.name.setToolTip(tr("1-32 letters A-Z or a-z, digits, '_' or '-'; a digit may come first, '-' and '_' "
                                "not. It is what --llm NAME names."))
        self.name_hint = plain_label()
        self.name_hint.setAccessibleName(tr("What is wrong with the name"))
        self.suggest_button = QPushButton()
        self.suggest_button.setToolTip(tr("Take this name instead (the characters a name cannot hold as '-')"))
        self.suggest_button.clicked.connect(lambda _=False: self.name.setText(self.suggestion or self.name.text()))
        self.hint_row = QWidget()
        hint = QHBoxLayout(self.hint_row)
        hint.setContentsMargins(0, 0, 0, 0)
        hint.addWidget(self.name_hint, 1)
        hint.addWidget(self.suggest_button)
        self.kind = QComboBox()
        for key, label in KINDS:
            self.kind.addItem(tr(label), key)
        self.provider = QComboBox()  # a cloud provider's preset (new servers only)
        self.provider.setAccessibleName(tr("Cloud provider"))
        self.provider.setToolTip(tr("OpenRouter, Mistral or Melious: the kind, URL, Anthropic API and key secret are "
                                    "filled in from sandbox-ai's preset (sandbox-ai llm add --provider)"))
        self.provider.addItem(tr("none: another server (kind and URL below)"), "")
        for key in WL.PROVIDER_NAMES:
            self.provider.addItem(WL.provider_label(key), key)
        self.providers, self.preset, self.providers_asked = None, None, 0  # (what `llm providers` said; the one chosen)
        self.provider_note = widgets.tight_label(plain_label(role="secondary", selectable=True))
        self.provider_note.setAccessibleName(tr("Where the provider's requests go"))
        self.provider_table = table([tr("Agent"), tr("API"), tr("Works")], stretch=0, compact=(1, 2))
        self.provider_table.setAccessibleName(tr("What each agent can do at this provider"))
        self.provider_table.setMinimumHeight(110)
        self.provider_table.setMaximumHeight(210)
        self.provider_box = QWidget()
        provider_layout = QVBoxLayout(self.provider_box)
        provider_layout.setContentsMargins(0, 0, 0, 0)
        provider_layout.addWidget(self.provider_note)
        provider_layout.addWidget(self.provider_table)
        self.url = QLineEdit()
        self.url.setPlaceholderText(URL_EXAMPLE)
        self.url.setToolTip(tr("The server's root, http(s)://HOST[:PORT][/PREFIX]; each agent gets the API path it "
                               "needs. Plain http only to this host, private or Tailscale addresses."))
        self.test_button = QPushButton(tr("Test connection"))
        self.test_button.setAccessibleName(tr("Test connection"))
        self.test_button.setToolTip(tr("Ask the server for its models now, without saving it (sandbox-ai wizard "
                                       "models), and offer them as the default model"))
        self.test_button.clicked.connect(lambda _=False: self.test())
        self.test_result = widgets.tight_label(plain_label(role="secondary", selectable=True, log="llm"))  # (logged)
        self.test_result.setAccessibleName(tr("Result of the test"))
        self.test_row = QWidget()
        test = QHBoxLayout(self.test_row)
        test.setContentsMargins(0, 0, 0, 0)
        test.addWidget(self.test_button)
        test.addWidget(self.test_result, 1)
        self.model_box = QComboBox()
        self.model_box.setEditable(True)
        self.model_box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.model_box.setAccessibleName(tr("Default model"))
        self.model = self.model_box.lineEdit()  # what is typed or chosen
        searchable(self.model_box)  # every model Test connection listed: a popup that scrolls, typing filters
        self.model.setPlaceholderText(MODEL_EXAMPLE)
        self.model_box.setToolTip(tr("The model a start uses when --llm names none (optional): type it, or choose one "
                                     "Test connection listed"))
        # That host's VPN profiles and secrets to choose from (names only), any other name typed
        self.vpn = NameField("vpn", sai, host, placeholder=VPN_EXAMPLE)
        self.vpn.setAccessibleName(tr("VPN profile"))
        self.vpn.setToolTip(tr("The VPN profile the server is reached through (optional)"))
        self.anthropic = QCheckBox(tr("It also offers the Anthropic Messages API (Claude Code)"))
        self.translate = QComboBox()
        self.translate.setAccessibleName(tr("API translation"))
        for key, words in WL.TRANSLATE:
            self.translate.addItem(tr(words), key)
        self.translate.setToolTip(tr(WL.TRANSLATE_HELP))
        self.secret = NameField("secret", sai, host, placeholder=SECRET_EXAMPLE)
        self.secret.setAccessibleName(tr("Secret for the API key (optional)"))
        self.value = QLineEdit()
        self.value.setPlaceholderText(tr("typed here: kept as that secret (or leave it empty if it is kept already)"))
        self.headers = QLineEdit()
        self.headers.setPlaceholderText(HEADER_EXAMPLE)
        self.headers.setToolTip(tr("Headers the proxy adds with the value of a secret (HEADER=SECRET, several "
                                   "separated by spaces), e.g. for a gateway"))
        self.ca = QLineEdit()
        self.ca.setPlaceholderText(tr("a PEM file on that host (optional)"))
        self.ca.setToolTip(tr("The CA that signed the server's certificate (copied)"))
        self.no_ca = QCheckBox(tr("Drop the CA it has"))
        self.no_ca.setToolTip(tr("sandbox-ai llm add --replace --no-ca: the server is reached with the system's CAs "
                                 "again"))
        if (existing or {}).get("has_ca"):
            self.ca.setPlaceholderText(tr("a CA is kept and stays; name a PEM file of that host to replace it"))
            self.ca.textChanged.connect(lambda text: self.no_ca.setEnabled(not text.strip()))
        self.insecure = QCheckBox(tr("Allow plain http to an address outside the local networks (unencrypted)"))
        self.replace = QCheckBox(tr("Replace an LLM server of that name"))
        self.shared_before = shared
        self.share_box = QCheckBox(tr("For all hosts")) if shared is not None else None
        if self.share_box is not None:
            self.share_box.setAccessibleName(tr("For all hosts"))
            self.share_box.setChecked(bool(shared))
            self.share_box.setToolTip(tr("Copy the entry to every host of sandbox-ai hosts and keep it in sync (sandbox-ai "
                                         "llm share) once it is saved; which hosts get its key: For all hosts… in "
                                         "the list"))
        self.form.addRow(tr("Name"), self.name)
        self.form.addRow("", self.hint_row)
        self.form.addRow(tr("Cloud provider"), self.provider)
        self.form.addRow("", self.provider_box)
        self.form.addRow(tr("Kind"), self.kind)
        self.form.addRow(tr("URL"), self.url)
        self.form.addRow("", self.test_row)
        self.form.addRow(tr("Default model"), self.model_box)
        self.form.addRow(tr("VPN profile"), self.vpn)
        self.form.addRow("", self.anthropic)
        self.form.addRow(tr("API translation"), self.translate)
        self.form.addRow("", explanation(tr(WL.TRANSLATE_HELP)))
        self.form.addRow(tr("Secret for the API key (optional)"), self.secret)
        self.value_row = widgets.secret_value(self.value)  # the field with its "Show value" toggle
        self.form.addRow(tr("Its value"), self.value_row)
        self.form.addRow(tr("Headers from secrets"), self.headers)
        # (… chooses the PEM file from that host's files: remote_chooser, over SSH for another host)
        ca_browse = QPushButton("…")
        ca_browse.setAccessibleName(tr("Choose…"))
        ca_browse.setToolTip(tr("Choose the PEM file on that host"))
        ca_browse.clicked.connect(lambda _=False: self.choose_ca())
        ca_row = QHBoxLayout()
        ca_row.addWidget(self.ca, 1)
        ca_row.addWidget(ca_browse)
        self.ca_browse = ca_browse
        self.form.addRow(tr("CA certificate"), ca_row)
        self.form.addRow("", self.no_ca)
        self.form.addRow("", self.insecure)
        self.form.addRow("", self.replace)
        if self.share_box is not None:
            self.form.addRow("", self.share_box)
        layout.addLayout(self.form)
        # (once the form is in the dialog: a row hidden before showed its field as a window of its own for a moment)
        self.form.setRowVisible(self.no_ca, bool((existing or {}).get("has_ca")))
        self.form.setRowVisible(self.provider, not editing)  # (an edited server keeps its kind and URL as they are)
        self.form.setRowVisible(self.provider_box, False)
        note = tr("A key typed here is kept as a secret of sandbox-ai on the server's host (standard input, over SSH "
                  "for another host, never a command line); the server's entry only names that secret, and the proxy "
                  "adds the key on the wire.")
        layout.addWidget(explanation(note))
        self.note = plain_label()
        self.note.setAccessibleName(tr("Status"))
        self.note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.note.hide()
        layout.addWidget(self.note)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.ok_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok_button.setText(tr("Save") if editing else tr("Add"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.kind.currentIndexChanged.connect(self.show_fields)
        self.provider.currentIndexChanged.connect(lambda *_: self.choose_provider())
        self.kind.currentIndexChanged.connect(lambda *_: self.forget_test())
        self.url.textChanged.connect(lambda *_: self.forget_test())
        self.name.textChanged.connect(lambda *_: self.check_name())
        self.replace.toggled.connect(lambda *_: self.check_name())
        if editing:
            self.prefill(existing)
            self.name.setReadOnly(True)
            self.name.setToolTip(tr("A server keeps its name: add one under another name, then remove this one"))
            self.form.setRowVisible(self.replace, False)
        self.show_fields()
        self.check_name()
        from . import drafts  # an edit shows the server as it is (prefill): no draft
        self.draft = None if draft is None or editing else drafts.Draft(self, draft, {
            "name": self.name, "kind": self.kind, "url": self.url, "model": self.model_box, "vpn": self.vpn,
            "anthropic": self.anthropic, "translate": self.translate, "secret": self.secret,
            "headers": self.headers, "ca": self.ca})

    def choose_ca(self):
        """…: the CA's PEM file, chosen from the files of the host the server is kept on."""
        from . import remote_chooser as RC
        path = RC.choose_file(self, self.host, tr("CA certificate"), "llm-ca", start=self.ca.text().strip(),
                              sai=self.sai)
        if path:
            self.ca.setText(path)
        return path

    def prefill(self, fields):
        """The dialog's fields as FIELDS (wizard_llm.fields_of) say."""
        self.name.setText(fields.get("name") or "")
        self.kind.setCurrentIndex(max(self.kind.findData(fields.get("kind")), 0))
        self.url.setText(fields.get("url") or "")
        self.model.setText(fields.get("model") or "")
        self.vpn.setText(fields.get("vpn") or "")
        self.anthropic.setChecked(bool(fields.get("anthropic")))
        self.translate.setCurrentIndex(max(self.translate.findData(fields.get("translate") or "auto"), 0))
        self.secret.setText(fields.get("secret") or "")
        self.headers.setText(fields.get("headers") or "")
        self.ca.setText(fields.get("ca") or "")
        self.insecure.setChecked(bool(fields.get("insecure")))
        self.replace.setChecked(True)

    def share_wanted(self):
        """True or False when the box For all hosts was changed from what the server is now, else None."""
        if self.share_box is None or self.share_box.isChecked() == bool(self.shared_before):
            return None
        return self.share_box.isChecked()

    def show_fields(self):
        # Ollama, LM Studio, llama.cpp and vLLM offer the Messages API themselves (sandbox-ai llm knows since when).
        self.form.setRowVisible(self.anthropic, self.kind.currentData() == "openai-compatible")

    # -- a cloud provider (OpenRouter, Mistral, Melious) --

    def choose_provider(self):
        """The provider chosen: its preset from `llm providers --json` of that host (read once, in the background; a
        sandbox-ai without the command is told to update), else the fields as they were typed."""
        key = self.provider.currentData() or ""
        self.providers_asked += 1
        ticket = self.providers_asked
        self.forget_test()
        if not key:
            self.preset = None
            self.kind.setEnabled(True)
            self.anthropic.setEnabled(True)
            self.form.setRowVisible(self.provider_box, False)
            self.problem("")
            return
        if not self.name.text().strip():
            self.name.setText(WL.free_name(key, self.taken))  # (the provider's id, or the next free one)
        known = next((p for p in self.providers or [] if p["id"] == key), None)
        if known is not None:
            self.apply_provider(known)
            return
        if self.run is None:
            return
        self.preset = None
        self.provider_note.setText(tr("Reading what {provider} offers…", provider=WL.provider_label(key)))
        colored(self.provider_note, None)
        self.provider_table.setRowCount(0)
        self.form.setRowVisible(self.provider_box, True)
        run = self.run

        def work():
            return WL.read_providers(run)
        background(work, owner=self, source=self.provider, timeout=WL.PROVIDERS_SECONDS + 30,
                   done=lambda result, error: self.providers_read(ticket, key, result, error))

    def providers_read(self, ticket, key, result, error):
        """RESULT: the providers `llm providers --json` listed (WL.parse_providers); an older sandbox-ai or another
        failure is said under the choice and the server cannot be added as that provider's."""
        if ticket != self.providers_asked:
            return  # another provider was chosen meanwhile
        if error is not None:
            self.preset = None
            old = isinstance(error, WL.ProvidersTooOld)
            self.provider_note.setText(printable_text(error) if old else tr(
                "Could not read the providers: {error}", error=printable_text(error)))
            colored(self.provider_note, "bad" if old else "warn")
            self.provider_table.setRowCount(0)
            return
        self.providers = result
        found = next((p for p in result if p["id"] == key), None)
        if found is None:
            self.provider_note.setText(tr("This sandbox-ai does not know the provider {name}.",
                                          name=WL.provider_label(key)))
            colored(self.provider_note, "bad")
            return
        self.apply_provider(found)

    def apply_provider(self, found):
        """The preset of FOUND (WL.parse_providers' entry) into the form: kind, URL, the Anthropic API, the key's
        secret name and the example model as the model's hint; its data note and what each agent can do there."""
        previous = self.preset or {}
        self.preset = {"id": found["id"], "url": found["url"], "secret": found["api_key_secret"]}
        self.kind.setCurrentIndex(max(self.kind.findData("openai-compatible"), 0))
        self.kind.setEnabled(False)
        self.anthropic.setChecked(bool(found["anthropic"]))
        self.anthropic.setEnabled(False)
        if not self.url.text().strip() or self.url.text().strip() == previous.get("url"):
            self.url.setText(found["url"])
        if found["api_key_secret"] and (not self.secret.text().strip() or
                                        self.secret.text().strip() == previous.get("secret")):
            self.secret.setText(found["api_key_secret"])
        if found["example_model"]:
            self.model.setPlaceholderText(found["example_model"])
        note = found["data"]
        if found["docs"]:
            note += ("\n" if note else "") + tr("Documentation: {url}", url=found["docs"])
        self.provider_note.setText(note)
        colored(self.provider_note, None)
        rows = WL.provider_rows(found)
        fill(self.provider_table, [[agent, api, words] for agent, api, _, words, _ in rows],
             colors=[{"ok": "ok", "note": "warn", "no": "bad"}[status] for _, _, status, _, _ in rows],
             keys=[agent for agent, *_ in rows])
        for row, (agent, _, status, _, text) in enumerate(rows):  # the note of each, in the tooltip of its row
            if text:
                for column in range(self.provider_table.columnCount()):
                    item = self.provider_table.item(row, column)
                    if item is not None:
                        item.setToolTip(safe_tooltip(text))
        self.form.setRowVisible(self.provider_box, True)
        self.forget_test()
        self.check_name()

    def request(self):
        """{name, kind, url, model, vpn, anthropic, translate, secret, headers, ca, insecure, replace} as typed, and the
        typed key (None: none)."""
        fields = {"name": self.name.text().strip(), "kind": self.kind.currentData(), "url": self.url.text().strip(),
                  "model": self.model.text().strip(), "vpn": self.vpn.text().strip(),
                  "anthropic": self.anthropic.isChecked() and self.kind.currentData() == "openai-compatible",
                  "translate": self.translate.currentData() or "auto",
                  "secret": self.secret.text().strip(), "headers": self.headers.text().strip(),
                  "ca": self.ca.text().strip(), "insecure": self.insecure.isChecked(),
                  "replace": self.replace.isChecked() or self.existing is not None,
                  "no_ca": bool((self.existing or {}).get("has_ca")) and self.no_ca.isChecked()
                  and not self.ca.text().strip()}
        if self.existing is None and self.provider.currentData():
            fields["provider"] = self.provider.currentData()  # (the preset's URL and secret: what argv leaves out)
            fields["preset_url"] = (self.preset or {}).get("url") or ""
            fields["preset_secret"] = (self.preset or {}).get("secret") or ""
            fields["kind"], fields["anthropic"] = "openai-compatible", False
        value = self.value.text() or None
        return fields, value

    # -- the name, as it is typed --

    def check_name(self):
        """The hint below the name: what cannot be in it (red) and a name to use instead, or that a server of that
        name is there already; OK only for a valid name."""
        name = self.name.text().strip()
        problem = WL.name_problem(name)
        self.suggestion = WL.suggest_name(name) if problem else None
        text, status = "", None
        if problem and name:
            text, status = problem, "bad"
        elif not problem and self.existing is None and name in self.taken and not self.replace.isChecked():
            text, status = tr("A server named {name} is registered on this host already: tick “Replace an LLM "
                              "server of that name” below, or cancel and use Edit… in the list.", name=name), "warn"
        self.name_hint.setText(text)
        colored(self.name_hint, status)
        self.suggest_button.setText(tr("Use {name}", name=self.suggestion) if self.suggestion else "")
        self.suggest_button.setVisible(bool(self.suggestion))
        self.form.setRowVisible(self.hint_row, bool(text))
        set_enabled(self.ok_button, problem is None and not self.saving, problem or tr("Saving…"))
        return problem

    # -- Test connection --

    def forget_test(self):
        """Another kind or URL: an earlier test says nothing about it."""
        self.tests += 1
        self.check_after = False
        self.test_result.setText("")
        colored(self.test_result, None)

    def test(self, insecure=False):
        """The models of the server as typed, without saving it: `sandbox-ai wizard models` for a server not saved
        yet (plain http, no prefix), `llm models NAME` for an edited one reached as it was saved. Neither: said so,
        and `llm check` runs once it is saved. A secret named (and no new key typed, which is not kept yet) goes with
        the request as on the web page, where that host's sandbox-ai knows it; plain http to a public address with it
        is refused there unless INSECURE (--insecure-http, sent only after the llm-insecure question: ask_insecure)."""
        fields, value = self.request()
        self.tests += 1
        ticket = self.tests
        same = self.existing is not None and all((self.existing.get(k) or "") == (fields.get(k) or "")
                                                 for k in CONNECTION)
        secret = fields["secret"] if fields.get("secret") and not value else None
        # its CA: the file typed, else (an edit that keeps it) the saved server's own, by its name (review 6 N3)
        ca = fields.get("ca") or None
        ca_of = (self.existing or {}).get("name") if not ca and (self.existing or {}).get("has_ca") and \
            not fields.get("no_ca") else None
        if same and valid_name(fields["name"]):
            args, probe, secret = ["llm", "models", fields["name"], "--sort", "loaded", "--json"], False, None
        else:
            try:
                args, probe = WL.probe_argv(fields["kind"], fields["url"], secret, insecure, ca=ca, ca_of=ca_of), True
            except ValueError as exc:
                self.check_after = True
                self.test_result.setText(tr("{reason} It is checked with sandbox-ai llm check (its key, TLS and CA) "
                                            "once it is saved.", reason=printable_text(exc)))
                colored(self.test_result, "warn")
                return
        if self.run is None:
            return
        self.check_after = False
        self.test_result.setText(tr("Asking the server…"))
        colored(self.test_result, None)
        run, require = self.run, self.require

        def work():
            sent = bool(probe and secret)
            status = True  # what it has loaded and uses now, too (wizard models --status), where the host knows it
            if probe and require is not None:
                require(["--url"])  # 0.1.77 and older: "update the host" instead of argparse's error there
                if sent:
                    try:  # a host that does not know them is asked without the key, as before
                        require(["--api-key-secret", "--insecure-http"])
                    except backend.HostTooOld:
                        sent = False
                try:
                    require(["--status"])
                except backend.HostTooOld:
                    status = False
            if probe:
                argv = WL.probe_argv(fields["kind"], fields["url"], secret if sent else None, insecure and sent,
                                     status=status, ca=ca, ca_of=ca_of)
                return run(*argv, timeout=WL.PROBE_SECONDS), sent, None
            answer = run(*args, timeout=WL.PROBE_SECONDS)
            # A saved server: its status from `llm status NAME` (a host without it: the models alone)
            now = run(*WL.status_argv(fields["name"]), timeout=WL.STATUS_SECONDS) if answer[0] == 0 else None
            return answer, sent, now

        background(work, owner=self, work=True, source=self.test_button, timeout=WL.PROBE_SECONDS + 75,
                   done=lambda result, error: self.tested(ticket, probe, fields, result, error, insecure))

    def tested(self, ticket, probe, fields, result, error, insecure=False):
        """RESULT: (the command's (status, out, err), whether the key went with it, `llm status NAME`'s answer for a
        saved server or None)."""
        if ticket != self.tests:
            return  # the kind or URL changed meanwhile: that answer is about another server
        result, sent, now = result if error is None else (None, False, None)
        if isinstance(error, backend.HostTooOld):
            self.test_result.setText(printable_text(error))
            colored(self.test_result, "warn")
            return
        status, out, err = outcome(result, error)
        if status != 0 and sent and not insecure and WL.plain_http_refused(err):
            self.ask_insecure(fields)  # only that refusal: asked, then tested again with --insecure-http
            return
        try:
            if status != 0:
                raise ValueError(failure(result, error))
            models, server = WL.models_and_status(out)
        except ValueError as exc:
            text = tr("Not reachable: {error}", error=printable_text(exc))
            if WL.tls_untrusted(exc):
                text += "\n" + (tr("Its certificate is not signed by the CA named in the field CA.") if fields.get("ca")
                                 else tr("Its certificate is signed by a CA this host does not know: name that CA "
                                         "(a PEM file) in the field CA."))
            if probe and ((fields.get("secret") and not sent) or fields.get("headers")):
                text += "\n" + tr("(Tested without its key: a server that needs one refuses this test; llm check "
                                  "uses the key once it is saved.)")
            self.test_result.setText(text)
            colored(self.test_result, "bad")
            return
        loaded = sum(1 for m in models if m.get("loaded") is True)
        self.fill_model_box(models)
        if not models:
            text = tr("Reachable, but the server lists no models: load or pull one first.")
        else:
            text = tr("Reachable: {count} models, {loaded} loaded. Choose the default model below (or leave it "
                      "empty).", count=len(models), loaded=loaded)
        if server is None and now is not None:
            try:
                server = WL.parse_statuses(now[1]).get(fields["name"])
            except ValueError:
                server = None
        if server is not None:
            # What it has loaded now (with sizes) and what it uses: VRAM/RAM, KV cache, requests - as its API says.
            text += "\n" + tr("Now: {status}", status=WL.status_text(server))
            self.test_result.setToolTip(safe_tooltip(WL.status_detail(server)))
        self.test_result.setText(text)
        colored(self.test_result, "ok")

    def fill_model_box(self, models):
        """The Default model's list: the MODELS Test connection listed, each with its traffic light; what was typed
        stays (the only one listed when nothing was)."""
        usable = [m["name"] for m in models]
        typed = self.model.text()
        self.model_box.clear()
        for name in usable:
            self.model_box.addItem(name, name)
        MPV.mark_combo(self.model_box, self.sai, self.model_box.itemData)
        self.model_box.setEditText(typed or (usable[0] if len(usable) == 1 else ""))

    def ask_insecure(self, fields):
        """sandbox-ai refused to send the key over plain http to an address outside the local networks: asked as the
        web page asks (llm-insecure, naming the host and the URL). Yes: tested again with --insecure-http, and the
        server is saved with it (the box ticked; Add asks no second time for that URL). No: not checked, said."""
        url = fields["url"]
        if not ask_first(self, "llm-insecure", self.title_text, tr(
                "Test {url} over plain http, unencrypted, from {host}, and save the server with plain http allowed? "
                "The test sends only the key; the starts send the prompts, the answers and the key that way too. "
                "Whoever is on the way can read them.", url=printable(url), host=self.host_label), tr("Allow")):
            self.test_result.setText(tr("Not checked: the key is not sent over plain http outside the local networks "
                                        "(use https, or allow it)."))
            colored(self.test_result, "warn")
            return
        self.insecure_confirmed = url
        self.insecure.setChecked(True)
        self.test(insecure=True)

    # -- OK: saved while the dialog stays open --

    def problem(self, text, status="bad", quiet=False):
        """TEXT below the fields (empty: none). A dialog that is not on screen (never shown) tells in a message
        unless QUIET (a question the human answered No: nothing to tell)."""
        self.note.setText(text)
        colored(self.note, status if text else None)
        self.note.setVisible(bool(text))
        if text and status == "bad" and not quiet and not self.isVisible():
            warn(self.parentWidget() or self, self.title_text, text, modal=False)

    def accept(self):
        if self.saving:
            return
        if self.check_name() is not None:
            self.problem(WL.name_problem(self.name.text().strip()))
            return
        fields, value = self.request()
        if fields.get("provider") and self.preset is None:
            self.problem(self.provider_note.text() or tr("Wait until what {provider} offers is read.",
                                                         provider=WL.provider_label(fields["provider"])))
            return
        try:
            add_argv(fields)  # checked as sandbox-ai llm checks it, before anything runs
            if value and not fields["secret"]:
                raise ValueError(tr("A typed key needs the name of the secret to keep it as."))
        except ValueError as exc:
            self.problem(printable_text(exc))
            return
        if self.on_save is None:
            self.finish()
            return
        self.problem("")
        self.on_save(fields, value)

    def busy(self, text):
        self.saving = True
        self.problem(text, status=None)
        self.check_name()

    def failed(self, text, quiet=False):
        """Not saved: TEXT (the CLI's message; QUIET: a question answered No) shown, everything typed kept."""
        self.saving = False
        self.check_name()
        self.problem(text, quiet=quiet)

    def finish(self):
        self.saving, self.saved = False, True
        self.problem("")
        super().accept()


class LlmPage(QWidget):
    """The endpoints of `sandbox-ai llm` on this machine or a host of `sandbox-ai hosts`."""

    def __init__(self, sai):
        super().__init__()
        self.sai, self.entries, self.asked, self.loaded_host = sai, [], 0, None
        self.dialog = None  # the dialog open now (what a save's answer goes to)
        self.kept_status = ""  # what a change said: the list asked again after it says it first
        self.models_of, self.model_list, self.models_default, self.models_provider = None, [], "", ""
        self.params_old = set()  # hosts whose sandbox-ai has no `llm params` (asked once)
        self.params_dialog = None
        layout = QVBoxLayout(self)
        layout.addWidget(explanation(tr("LLM servers (sandbox-ai llm) the agents can use: start one with --llm NAME. "
                                        "Keys stay secrets of sandbox-ai; the connection proxy adds them on the wire, "
                                        "so an agent only sees a placeholder.")))
        top = QHBoxLayout()
        top.addWidget(plain_label(tr("Host"), word_wrap=False))
        self.host_box = QComboBox()
        self.host_box.setAccessibleName(tr("Host"))
        self.host_box.setToolTip(tr("This machine, or a host of sandbox-ai hosts (over SSH)"))
        self.host_box.currentIndexChanged.connect(lambda *_: self.refresh() if self.isVisible() else None)
        top.addWidget(self.host_box, 1)
        self.follow_note = follow_note()  # whose servers, when the window's pages follow the Sessions page's host
        top.addWidget(self.follow_note)
        layout.addLayout(top)
        self.servers = table([tr("Name"), tr("Kind"), tr("Provider"), tr("URL"), tr("Model"), tr("Key"), tr("VPN"),
                              tr("Agents"), tr("For all hosts")], stretch=3, compact=(1, 2, 6, 7))
        self.servers.setAccessibleName(tr("LLM servers"))
        multi_select(self.servers)  # several at once (Ctrl, Shift): Remove… (and the Delete key) takes them all
        self.servers.itemSelectionChanged.connect(self.update_buttons)
        self.servers.cellDoubleClicked.connect(lambda *_: self.edit())
        layout.addWidget(self.servers, 2)
        # What each server has loaded and uses now (`llm status --json` on that host): read in the background after
        # the list, on Refresh and every STATUS_REFRESH seconds while the page is shown - never on the GUI thread.
        self.server_status = plain_label(role="secondary", selectable=True)
        self.server_status.setAccessibleName(tr("What the servers have loaded and use now"))
        self.server_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.server_status)
        # A server's key is kept in the locked secrets: the status says so (what the servers have loaded cannot be read
        # without it) and Unlock… is right here, then the status is read again.
        self.unlock_status = unlock_offer.UnlockButton(self, lambda: self.read_status(), host=lambda: self.host())
        layout.addWidget(self.unlock_status, 0, Qt.AlignmentFlag.AlignLeft)
        # What each server's account or key has left (the proxy read it out of the answers; an active poll you allowed):
        # one block per server, with the poll's result and its age (sandbox-ai llm limits)
        self.server_limits = plain_label(role="secondary", selectable=True)
        self.server_limits.setAccessibleName(tr("Limits"))
        self.server_limits.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.server_limits.hide()
        layout.addWidget(self.server_limits)
        self.statuses, self.status_host, self.status_reading, self.status_old = {}, None, None, set()
        self.status_timer = QTimer(self)
        self.status_timer.setInterval(WL.STATUS_REFRESH * 1000)
        self.status_timer.timeout.connect(lambda: widgets.on_screen(self) and self.read_status())  # (not minimised)
        self.add_button = QPushButton(tr("Add…"))
        self.edit_button = QPushButton(tr("Edit…"))
        self.check_button = QPushButton(tr("Check"))
        self.agent = QComboBox()
        self.agent.addItem(tr("every agent"), "")
        for agent in AGENTS:
            self.agent.addItem(agent, agent)
        self.agent.setAccessibleName(tr("Agent"))
        self.agent.setToolTip(tr("Check the API this agent needs (or every agent's)"))
        self.models_button = QPushButton(tr("Models"))
        self.sort = QComboBox()
        for key, label in SORTS:
            self.sort.addItem(tr(label), key)
        self.sort.setAccessibleName(tr("Sort the models"))
        self.sort.setToolTip(tr("How Models sorts the list (sandbox-ai llm models --sort)"))
        self.show_button = QPushButton(tr("Show"))
        self.show_button.setAccessibleName(tr("Show"))
        self.show_button.setToolTip(tr("Show the server's endpoint and what each agent gets, no key (sandbox-ai llm "
                                       "show)"))
        self.show_button.clicked.connect(lambda _=False: self.show_server())
        self.params_button = QPushButton(tr("Advanced settings…"))
        self.params_button.setAccessibleName(tr("Advanced settings"))
        self.params_button.setToolTip(tr("The server's defaults for every start (sandbox-ai llm set): sampling, "
                                         "output tokens, context length, keeping the model loaded, LM Studio's load "
                                         "settings, the loop guard - only what this kind of server takes - for every "
                                         "model or the one selected below"))
        self.params_button.clicked.connect(lambda _=False: self.parameters())
        self.loaded_button = QPushButton(tr("Models on the server…"))
        self.loaded_button.setAccessibleName(tr("Models on the server"))
        self.loaded_button.setToolTip(tr("What the server has loaded now (JIT or explicit, the running sandboxes "
                                         "using each model): load, unload and keep models loaded (sandbox-ai llm "
                                         "loaded, load, unload)"))
        self.loaded_button.clicked.connect(lambda _=False: self.server_models())
        self.loaded_dialog = None
        self.share_button = QPushButton(tr("For all hosts…"))
        self.share_button.setAccessibleName(tr("For all hosts"))
        self.share_button.setToolTip(tr("Make the server reachable for every host of sandbox-ai hosts (sandbox-ai llm "
                                        "share): its entry copied there and kept in sync, its key only to the hosts "
                                        "ticked; each host's state"))
        self.share_button.clicked.connect(lambda _=False: self.share())
        self.tunnels_button = QPushButton(tr("Tunnels…"))
        self.tunnels_button.setAccessibleName(tr("LLM tunnels"))
        self.tunnels_button.setToolTip(tr("The tunnels open now (sandbox-ai llm tunnels): one per start of a host that "
                                          "cannot reach a shared server, made after you said yes, closed with the "
                                          "start; each can be closed here"))
        self.tunnels_button.clicked.connect(lambda _=False: self.tunnels())
        self.clone_button = QPushButton(tr("Clone…"))
        self.clone_button.setAccessibleName(tr("Clone the server"))
        self.clone_button.setToolTip(tr("Copy the server under a new name (sandbox-ai llm clone): kind, URL, key "
                                        "secret, model and settings, its CA too; then its Edit… opens to change the "
                                        "copy's key or model"))
        self.clone_button.clicked.connect(lambda _=False: self.clone())
        self.clone_after = None  # (host, name) of a copy to select and edit once the list is read again
        self.remove_button = QPushButton(tr("Remove…"))
        self.refresh_button = QPushButton(tr("Refresh"))
        for button, name, tip in (
                (self.add_button, tr("Add a server"), tr("Add an LLM server on the chosen host")),
                (self.edit_button, tr("Edit the server"), tr("Change the server's settings, the others kept (sandbox-ai "
                                                             "llm add --replace); a double-click does it too")),
                (self.check_button, tr("Check"), tr("Reachability, TLS, the key, the models and the agents' APIs")),
                (self.models_button, tr("Models"), tr("The models the server offers now: choose its default model "
                                                      "there")),
                (self.remove_button, tr("Remove"), tr("Forget the server (its secrets stay in sandbox-ai secrets)")),
                (self.refresh_button, tr("Refresh"), tr("Ask the chosen host again"))):
            button.setAccessibleName(name)
            button.setToolTip(safe_tooltip(tip))
        self.add_button.clicked.connect(self.add)
        self.edit_button.clicked.connect(lambda _=False: self.edit())
        self.check_button.clicked.connect(self.check)
        self.models_button.clicked.connect(self.models)
        self.remove_button.clicked.connect(self.remove)
        delete_key(self.servers, self.remove)
        self.refresh_button.clicked.connect(self.refresh)
        # A row that wraps when the window is narrow (it made the window 1300 px wide in German before).
        layout.addWidget(flow(self.add_button, self.edit_button, self.clone_button, self.check_button, self.agent, self.models_button,
                              self.sort, self.show_button, self.params_button, self.loaded_button, self.share_button,
                              self.tunnels_button, self.remove_button, self.refresh_button))
        widgets.list_menu(self.servers, lambda: [
            self.edit_button, self.clone_button, self.check_button, self.models_button, self.show_button, self.params_button,
            self.loaded_button, self.share_button, self.tunnels_button, None, self.remove_button, None, self.add_button,
            self.refresh_button])
        layout.addWidget(self.build_models(), 3)
        self.status = plain_label(role="secondary", selectable=True, log="llm")
        self.status.setAccessibleName(tr("Status"))
        layout.addWidget(self.status)
        self.load_hosts()
        follow_hosts(self, self.load_hosts)  # a host added, renamed or removed on the Hosts page: here at once
        self.update_buttons()

    def build_models(self):
        """The models of one server (Models): a filter, the table, Use as default and Copy NAME:MODEL."""
        self.models_box = QWidget()
        box = QVBoxLayout(self.models_box)
        box.setContentsMargins(0, 0, 0, 0)
        head = QHBoxLayout()
        self.models_title = plain_label(role="section")
        head.addWidget(self.models_title, 1)
        self.model_filter = QLineEdit()
        self.model_filter.setPlaceholderText(tr("Filter the models"))
        self.model_filter.setAccessibleName(tr("Filter the models"))
        self.model_filter.setToolTip(tr("Show only the models whose name holds this text"))
        self.model_filter.setClearButtonEnabled(True)
        self.model_filter.textChanged.connect(lambda *_: self.apply_filter())
        head.addWidget(self.model_filter, 1)
        box.addLayout(head)
        self.model_table = table([tr(title) for _, title in WL.MODEL_COLUMNS], stretch=0,
                                 compact=range(1, len(WL.MODEL_COLUMNS)))
        self.model_table.setAccessibleName(tr("Models"))
        self.model_table.itemSelectionChanged.connect(self.update_model_buttons)
        self.model_table.horizontalHeader().sortIndicatorChanged.connect(lambda *_: self.apply_filter())
        box.addWidget(self.model_table, 1)
        # The selected model's traffic light in detail: per agent what worked and what failed, the settings, the speed
        self.support_panel = MPV.SupportPanel()
        self.support_area = MPV.scrolled(self.support_panel)
        box.addWidget(self.support_area)
        self.support_area.hide()
        self.model_table.itemSelectionChanged.connect(self.show_support)
        buttons = QHBoxLayout()
        self.default_button = QPushButton(tr("Use as default"))
        self.default_button.setAccessibleName(tr("Use as default"))
        self.default_button.setToolTip(tr("Make the selected model the one a start uses when --llm names none "
                                          "(sandbox-ai llm add --replace --model, the other settings kept)"))
        self.default_button.clicked.connect(lambda _=False: self.use_model())
        self.copy_button = QPushButton(tr("Copy NAME:MODEL"))
        self.copy_button.setAccessibleName(tr("Copy NAME:MODEL"))
        self.copy_button.setToolTip(tr("Copy the value for --llm that starts with the selected model"))
        self.copy_button.clicked.connect(lambda _=False: self.copy_model())
        buttons.addWidget(self.default_button)
        buttons.addWidget(self.copy_button)
        widgets.list_menu(self.model_table, lambda: [self.default_button, self.copy_button])
        buttons.addStretch(1)
        box.addLayout(buttons)
        self.models_box.hide()
        self.update_model_buttons()
        return self.models_box

    # -- hosts --

    def load_hosts(self):
        """This machine, and each host of sandbox-ai hosts (a small local file: no SSH here)."""
        current = self.host()
        entries = []
        if self.sai.hosts_supported():
            try:
                entries = [e for e in self.sai.host_entries() if isinstance(e, dict)]
            except (OSError, ValueError) as exc:
                self.status.setText(printable_text(exc))
        self.host_box.blockSignals(True)
        self.host_box.clear()
        self.host_box.addItem(tr("{name} (this machine)", name=LOCAL), LOCAL)
        for entry in entries:
            name = entry.get("name")
            if entry.get("kind") == "local" or name == "local" or valid_host(name) is None:
                continue
            self.host_box.addItem(printable(f"{name}  {entry.get('ssh', '')}".strip()), name)
        index = self.host_box.findData(current) if current else 0
        self.host_box.setCurrentIndex(max(index, 0))
        self.host_box.blockSignals(False)
        if current and index < 0 and self.isVisible():
            self.refresh()  # its host left the list: this machine's servers, never that host's rows

    def host(self):
        return self.host_box.currentData()

    def host_label(self, host=None):
        host = host or self.host()
        return tr("{name} (this machine)", name="local") if host == "local" else printable(host)

    def showEvent(self, event):  # noqa: N802 - Qt's name
        """Asked when shown, not when the window is built: no command (and no SSH) for a page nobody opened."""
        super().showEvent(event)
        if not event.spontaneous():
            self.load_hosts()
            self.refresh()
        self.status_timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt's name
        """A page nobody looks at reads no status (no command, no SSH every few seconds)."""
        super().hideEvent(event)
        self.status_timer.stop()

    # -- the list --

    def refresh(self):
        host = valid_host(self.host())
        if host is None:
            return
        self.asked += 1
        ticket = self.asked
        if host != self.loaded_host:
            self.entries = []
            fill(self.servers, [], keys=[])
            self.update_buttons()
        if self.models_of and self.models_of[0] != host:
            self.models_box.hide()
            self.models_of = None
        if host != self.status_host:
            self.statuses, self.status_host = {}, host
            self.server_status.setText("")
            self.unlock_status.hide()
            self.server_limits.hide()
        self.status_old.discard(host)  # Refresh asks a host that did not know llm status again (updated meanwhile?)
        self.status.setText(tr("Asking {host}…", host=self.host_label(host)))
        background(lambda: self.sai.host_run(host, "llm", "list", "--json", timeout=LIST_SECONDS), owner=self,
                   source=self.refresh_button, timeout=LIST_SECONDS + 15,
                   done=lambda result, error: self.listed(host, ticket, result, error))

    def listed(self, host, ticket, result, error):
        if ticket != self.asked or host != self.host():
            return  # another host was chosen meanwhile, or it was asked again: only the newest answer counts
        status, out, err = outcome(result, error)
        try:
            entries, notes = endpoints_of(out)
        except ValueError:
            self.status.setText(tr("Could not list the LLM servers on {host}: {error}", host=self.host_label(host),
                                   error=failure(result, error)))
            return
        self.entries, self.loaded_host = entries, host
        rows = [[text_of(e.get("name"), 64), text_of(e.get("kind"), 40),
                 WL.provider_label(e.get("provider")) if isinstance(e.get("provider"), str) else "",
                 text_of(e.get("url")), text_of(e.get("model")), text_of(e.get("api_key_secret"), 64),
                 text_of(e.get("vpn"), 64), text_of(e.get("agents")), LSV.share_cell(e)] for e in entries]
        fill(self.servers, rows, keys=[e["name"] for e in entries])
        by_name = {e["name"]: e for e in entries}
        for row in range(self.servers.rowCount()):  # each host's state of a shared server, in the column's tooltip
            entry, cell = by_name.get(row_key(self.servers, row)), self.servers.item(row, 8)
            if entry is not None and cell is not None:
                cell.setToolTip(safe_tooltip(LSV.share_tooltip(entry)))
                if LSV.share_color(entry):
                    cell.setForeground(QColor(theme.color(LSV.share_color(entry))))
        lines = [self.kept_status] if self.kept_status else []
        self.kept_status = ""
        lines += [tr("LLM servers on {host}: {count}", count=len(entries), host=self.host_label(host))
                  if entries else tr("No LLM server yet on {host}.", host=self.host_label(host))]
        lines += [lines_of(note) for note in notes]
        self.status.setText("\n".join(lines))
        self.update_buttons()
        self.show_statuses()
        if entries:
            self.read_status(host)
        if self.clone_after and self.clone_after[0] == host and self.clone_after[1] in by_name:
            widgets.select_keys(self.servers, [self.clone_after[1]])
            self.clone_after = None
            self.edit()  # (the copy's dialog: its key or model changed now)

    # -- what the servers have loaded and use now --

    def read_status(self, host=None):
        """`sandbox-ai llm status --json` on HOST (the chosen one), in the background: one read at a time, none for a
        page that is not shown or a host whose sandbox-ai does not know the command (until Refresh)."""
        host = valid_host(host or self.host())
        if host is None or host != self.host() or self.status_reading == host or host in self.status_old:
            return
        if host != self.loaded_host or not self.entries:
            return  # no servers there (yet): nothing to read
        self.status_reading = host
        background(lambda: self.sai.host_run(host, *WL.status_argv(), timeout=WL.STATUS_SECONDS), owner=self,
                   work=False, timeout=WL.STATUS_SECONDS + 15,
                   done=lambda result, error: self.status_read(host, result, error))

    def status_read(self, host, result, error):
        self.status_reading = None
        if host != self.host():
            return  # another host was chosen meanwhile
        status, out, err = outcome(result, error)
        try:
            found = WL.parse_statuses(out)
        except ValueError:
            if status == 2 and "invalid choice" in (err or ""):
                self.status_old.add(host)  # an older sandbox-ai there: not asked again every few seconds
            widgets.set_notice(self.server_status, tr("What the servers have loaded now could not be read: {error}",
                                                      error=WL.status_unknown(status, out, err)), "warn")
            self.server_status.setToolTip("")
            self.unlock_status.show_for(f"{err or ''}\n{out or ''}")
            return
        self.statuses, self.status_host = found, host
        self.show_statuses()

    def show_statuses(self):
        """One line per server of the list: what it has loaded (with sizes) and uses now; details in the tooltip."""
        if self.status_host != self.host() or not self.statuses:
            return
        names = [e["name"] for e in self.entries if e.get("name") in self.statuses]
        down = any(self.statuses[n] and not self.statuses[n].get("reachable") for n in names)
        shown = "\n".join(WL.status_text(self.statuses[n], n) for n in names)
        widgets.set_notice(self.server_status, shown, "warn" if down else None)
        self.unlock_status.show_for(shown)
        self.server_status.setToolTip(safe_tooltip("\n\n".join(
            f"{n}\n{WL.status_detail(self.statuses[n])}" for n in names)))
        blocks = [f"{n}\n" + "\n".join(WL.limits_lines(self.statuses[n].get("limits"))) for n in names
                  if self.statuses[n] and self.statuses[n].get("limits")]
        self.server_limits.setVisible(bool(blocks))
        self.server_limits.setText(printable_text("\n\n".join(blocks)))

    def chosen(self):
        """The selected server's name, checked; None (and the status says why) otherwise."""
        keys = selected_keys(self.servers)
        if not keys:
            self.status.setText(tr("Select a server first."))
            return None
        name = valid_name(keys[0])
        if name is None:
            self.status.setText(tr("Refused: {name} is not a server's name that can be passed on.",
                                   name=printable(keys[0])))
        return name

    def update_buttons(self):
        keys = selected_keys(self.servers)
        for button in (self.edit_button, self.clone_button, self.check_button, self.models_button, self.show_button,
                       self.remove_button, self.params_button, self.loaded_button, self.share_button):
            set_enabled(button, bool(keys), tr("Select a server first."))
        if len(keys) > 1:  # several: Remove… takes them all; what acts on one server waits
            for button in (self.edit_button, self.clone_button, self.check_button, self.models_button, self.show_button,
                           self.params_button, self.loaded_button, self.share_button):
                set_enabled(button, False, tr("Acts on one row: {count} are selected.", count=len(keys)))
        if keys and self.params_missing(self.host()):
            set_enabled(self.params_button, False, tr("The sandbox-ai of {host} has no model parameters yet.",
                                                      host=self.host_label()))
        if keys and self.models_of and self.models_of != (self.host(), keys[0]):
            self.models_box.hide()  # the models shown are another server's
            self.models_of = None
            self.update_model_buttons()

    # -- add and edit: the dialog stays open until the server is saved --

    def runner(self, host):
        """A command on HOST for the dialog's Test connection (blocking: the dialog runs it in the background)."""
        return functools.partial(self.sai.host_run, host)

    def requirement(self, host):
        """For the dialog's Test connection: HostTooOld when HOST's `wizard models` lacks the options named (the app's
        known-options check, backend.require_options; nothing to check on this machine)."""
        return None if host == "local" else functools.partial(self.sai.require_options, host, ("wizard", "models"))

    def add(self):
        host = valid_host(self.host())
        if host is None:
            return
        taken = [e["name"] for e in self.entries] if host == self.loaded_host else []
        self.open_dialog(LlmDialog(self, self.host_label(host), remote=host != "local", run=self.runner(host),
                                   taken=taken, require=self.requirement(host), sai=self.sai, host=host,
                                   draft=("llm", host), shared=False), host, None)

    def edit(self):
        """The dialog prefilled from `llm show NAME --json` (and the CA's path from `llm show NAME`)."""
        host, name = valid_host(self.host()), self.chosen()
        if host is None or name is None:
            return
        self.status.setText(tr("Reading {name}…", name=name))
        entry = self.entry_of(name) or {}
        shared = None if LSV.origin_of(entry) else LSV.shared_of(entry) is not None
        self.server_fields(host, name, self.edit_button, lambda old: self.open_dialog(
            LlmDialog(self, self.host_label(host), remote=host != "local", existing=old, run=self.runner(host),
                      require=self.requirement(host), sai=self.sai, host=host, shared=shared),
            host, old))

    def server_fields(self, host, name, source, then):
        """THEN(fields) with the settings of server NAME on HOST as the dialog has them (wizard_llm.fields_of), read
        in the background; the status says why when they cannot be read."""
        def work():
            status, out, err = self.sai.host_run(host, "llm", "show", name, "--json", timeout=SHOW_SECONDS)
            if status != 0:
                raise ValueError((err or out).strip()[-1500:] or tr("exit status {status}", status=status))
            return WL.fields_of(WL.parse_show(out))

        def done(fields, error):
            if error is not None:
                self.status.setText(tr("Could not read {name}: {error}", name=name, error=lines_of(str(error))))
                return
            self.status.setText("")
            then(fields)
        background(work, owner=self, source=source, timeout=SHOW_SECONDS + 15, done=done)

    def open_dialog(self, dialog, host, old):
        """DIALOG until it saved or was cancelled; the typed key is kept nowhere afterwards."""
        self.dialog = dialog
        dialog.on_save = lambda fields, value: self.save(dialog, host, fields, value, old)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted and not dialog.saved:
                dialog.accept()  # an exec() that stood in for the human (the tests): OK as they would press it
        finally:
            # The typed key is passed on and kept nowhere else (not in a hidden dialog of the page).
            dialog.value.clear()
            if dialog.saved and getattr(dialog, "draft", None) is not None:
                dialog.draft.sent()  # saved: what was typed is done with (cancelled: kept, drafts.py)
            self.dialog = None
            dialog.deleteLater()

    def save(self, dialog, host, fields, value, old=None):
        """`llm add` for the dialog's FIELDS (OLD: the server's settings when it is edited; --replace), after the
        questions it needs; whatever stops it is said in the dialog, which keeps what was typed."""
        name = fields["name"]
        try:
            args = add_argv(fields)
        except ValueError as exc:
            dialog.failed(printable_text(exc))
            return
        title = dialog.title_text
        changed = WL.changes(old, fields) if old is not None else []
        if old is not None and not changed and not value:
            wanted = dialog.share_wanted() if hasattr(dialog, "share_wanted") else None
            dialog.finish()
            if wanted is None:
                self.status.setText(tr("{name}: nothing changed.", name=name))
            else:  # only For all hosts changed
                self.share_after_save(host, name, fields, wanted)
            return
        # Plain http to a public address: prompts, answers and the key unencrypted on the way - asked first (an
        # edited server that had it already keeps it without a question; so does one whose Test connection asked
        # that question for this URL and was answered yes).
        if fields.get("insecure") and not (old or {}).get("insecure") and \
                getattr(dialog, "insecure_confirmed", None) != fields["url"] and not ask_first(
                dialog, "llm-insecure", title, on_host(host, tr(
                    "Allow plain http to {url} even outside your local networks? Prompts, answers, code and the key "
                    "cross the network unencrypted.", url=printable(fields["url"]))), tr("Allow")):
            self.status.setText(tr("Not added."))
            dialog.failed(tr("Not saved: plain http outside the local networks was not allowed."), quiet=True)
            return
        # --replace: a server of that name changes for every start that uses it - asked first (llm-replace), naming
        # what changes when it is an edit.
        if old is not None and changed:
            if not ask_first(dialog, "llm-replace", title, on_host(host, tr(
                    "Change the LLM server {name}? Every start that uses it gets the new settings:\n{changes}",
                    name=name, changes="\n".join(changed))), tr("Replace")):
                self.status.setText(tr("Not changed."))
                dialog.failed(tr("Not saved."), quiet=True)
                return
        elif old is None and fields.get("replace") and not ask_first(dialog, "llm-replace", title, on_host(host, tr(
                "Replace an LLM server named {name} if there is one? Every start that uses it sends its prompts to "
                "the new address.", name=printable(name))), tr("Replace")):
            self.status.setText(tr("Not added."))
            dialog.failed(tr("Not saved."), quiet=True)
            return
        check = dialog.check_after or bool(fields.get("provider"))  # (a provider's: the key, the listing, the notes)
        if not value:
            self.start_add(host, fields, args, None, dialog=dialog, check=check)
            return
        # A typed key replaces the value of a secret of that name: whether there is one is looked at first.
        secret = fields["secret"]
        dialog.busy(tr("Looking for the secret {name}…", name=secret))
        self.status.setText(tr("Looking for the secret {name}…", name=secret))
        background(lambda: self.sai.secret_exists(secret, host), owner=self, source=self.add_button, timeout=90,
                   done=lambda exists, error: self.start_add(host, fields, args, value,
                                                              exists if error is None else None, dialog, check))

    def start_add(self, host, fields, args, value, exists=False, dialog=None, check=False):
        """The typed key VALUE as its secret first (standard input; a store that is locked or has no primary password asks
        in the dialog), then `sandbox-ai llm add` (it checks the name, the URL and every field): a server never names a
        secret that was not kept - when the key is not kept nothing is added and the dialog says why (user 2026-12-11:
        a server was saved, its key not, the next start failed with "no secret ..."). A server refused removes the key
        again when that secret was not there before. A secret of that name that EXISTS (None: not known) is replaced
        only after a yes."""
        secret = fields["secret"]
        if value:
            text = tr("A secret {name} is kept already: the key typed replaces its value, for everything that names "
                      "it. Replace it?", name=secret) if exists else \
                tr("Whether a secret {name} is kept already could not be told: the key typed would replace its "
                   "value. Go on?", name=secret)
            if not ask_first(dialog if self.dialog is dialog and dialog is not None else self, "secret-replace",
                             tr("New LLM server"), text, tr("Replace"), detail={"exists": exists}):
                self.status.setText(tr("Not added: the secret {name} stays as it is.", name=secret))
                if dialog is not None and self.dialog is dialog:
                    dialog.failed(self.status.text(), quiet=True)
                return

        def work():
            if value:
                # (A store locked or without a primary password: set_secret asks, in the dialog, and repeats only this
                # store. The entry is added only after it was kept.)
                kept = self.sai.set_secret(secret, value, host=host)
                if kept[0] != 0:
                    return None, (kept[2] or kept[1]).strip() or "?", None
            status, out, err = unlock_offer.run_unlocking(self.sai, host, *args, timeout=ADD_SECONDS)
            note = None
            if status != 0 and value:
                if exists is False:
                    note = self.sai.remove_orphan_secret(secret, host)
                else:  # (kept before, or not known: its value is the typed one now, an earlier one cannot be put back)
                    note = tr("The secret {name} holds the key typed now.", name=printable(secret))
            return (status, out, err), None, note

        self.status.setText(tr("Adding {name} on {host}…", name=fields["name"], host=self.host_label(host)))
        sources = [self.add_button, self.edit_button]
        if dialog is not None and self.dialog is dialog:
            dialog.busy(self.status.text())
            sources.append(dialog.test_button)
        background(work, owner=self, work=True, source=sources, timeout=ADD_SECONDS + 90,
                   done=lambda result, error: self.added(host, fields["name"], result, error, secret, dialog, check))

    def added(self, host, name, result, error, secret="", dialog=None, check=False):
        """RESULT: (the outcome of llm add or None, why the key was not kept or None, a note on the key of a refused
        server or None). A key that was not kept: nothing was added, the dialog stays open with everything typed and
        says so. An open DIALOG closes once the server is saved and shows the CLI's message otherwise (everything
        typed kept); CHECK: `llm check` it then."""
        result, problem, note = result if error is None else (None, None, None)
        status, out, err = outcome(result, error) if problem is None else (1, "", "")
        open_ = dialog is not None and self.dialog is dialog
        if problem is not None:
            self.status.setText(tr("Not added: {name}'s key was not kept as the secret {secret}: {error}",
                                   name=name, secret=secret, error=printable_text(problem)[:300]))
            if open_:
                dialog.failed(self.status.text())
            else:
                warn(self, tr("New LLM server"), self.status.text(), modal=False)
            return
        if status != 0:
            self.status.setText(tr("Could not add {name} on {host}.", name=name, host=self.host_label(host)))
            if open_:
                dialog.failed(tr("sandbox-ai llm add refused it: {error}", error=failure(result, error)) +
                              (f"\n{printable_text(note)}" if note else ""))
            else:
                warn(self, tr("New LLM server"), failure(result, error) + (f"\n{printable_text(note)}" if note else ""),
                     modal=False)
        else:
            self.status.setText(lines_of(out.strip()[-1500:]) or tr("{name} added.", name=name))
            if open_:
                dialog.finish()
        wanted = dialog.share_wanted() if status == 0 and hasattr(dialog, "share_wanted") else None
        if wanted is not None:  # the box For all hosts changed: llm share or unshare once the server is saved
            self.share_after_save(host, name, {"secret": secret}, wanted)
        elif host == self.host():
            self.kept_status = self.status.text()
            self.refresh()
        if status == 0 and check:
            self.run_check(host, name, None)

    # -- the sampling parameters (llm set), the loop guard, the other models --

    def params_missing(self, host):
        """Whether HOST's sandbox-ai is known to have no `llm params` (this machine's: looked at; a host's: once
        asked)."""
        if host in self.params_old:
            return True
        if host == LOCAL:
            try:
                return not hasattr(self.sai.module("llm"), "params_catalogue")
            except Exception as _exc:  # noqa: BLE001 - a sandbox-ai that does not load: the command says so when asked
                applog.swallowed("llm_page", "LlmPage.params_missing: a sandbox-ai that does not load: the comm…", _exc)
                return False
        return False

    def parameters(self):
        """Parameters…: the server's parameters and the catalogue of its kind, read in the background, then the
        dialog (for the model selected in the models table, else every model)."""
        host, name = valid_host(self.host()), self.chosen()
        if host is None or name is None:
            return
        self.status.setText(tr("Reading {name}…", name=name))

        def work():
            status, out, err = self.sai.host_run(host, "llm", "show", name, "--json", timeout=SHOW_SECONDS)
            if status != 0:
                raise ValueError((err or out).strip()[-1500:] or tr("exit status {status}", status=status))
            view = WL.parse_show(out)
            kind = view.get("kind") if isinstance(view.get("kind"), str) and re.fullmatch(
                r"[a-z-]{1,30}", view.get("kind")) else None
            status, out, err = self.sai.host_run(host, "llm", "params", *(["--kind", kind] if kind else []),
                                                 "--json", timeout=PARAMS_SECONDS)
            if status != 0:
                return view, None, (status, out, err)
            view["server_only"] = LP.server_only(self.sai, kind)  # (this machine's knowledge of the kind)
            return view, LP.parse_catalogue(out), None

        background(work, owner=self, source=self.params_button, timeout=SHOW_SECONDS + PARAMS_SECONDS + 15,
                   done=lambda result, error: self.params_read(host, name, result, error))

    def params_read(self, host, name, result, error):
        if error is not None:
            self.status.setText(tr("Could not read {name}: {error}", name=name, error=lines_of(str(error))))
            return
        view, catalogue, failed = result
        if catalogue is None:
            status, out, err = failed
            if status == 2 and "invalid choice" in (err or ""):
                self.params_old.add(host)
                self.update_buttons()
                self.status.setText(backend.too_old(tr("The sandbox-ai of {host} has no model parameters yet.",
                                                       host=self.host_label(host)), host))
            else:
                self.status.setText(tr("Could not read the parameters: {error}", error=failure(failed, None)))
            return
        self.status.setText("")
        same = self.models_of == (host, name)
        scope = (self.chosen_model() if same else None) or LP.SCOPE_ALL
        models = [m["name"] for m in self.model_list] if same else list(view.get("models") or [])
        # Ollama: the window it serves each listed model with, in words (the models table's listing).
        served = {m["name"]: WL.served_text(m) for m in self.model_list if WL.served_text(m)} if same else {}
        # The loop guard's layers: this machine's sandbox-ai knows their ranges; a host's: the layers it shows.
        spec = LP.loop_spec(self.sai if host == LOCAL else None, view)
        dialog = LPV.ParamsDialog(view, catalogue, scope=scope, models=models, host_label=self.host_label(host),
                                  spec=spec, server_only=view.get("server_only"), served=served, parent=self)
        self.open_params(dialog, host, name)

    def open_params(self, dialog, host, name):
        """DIALOG until it saved or was cancelled."""
        self.params_dialog = dialog
        dialog.on_save = lambda argvs: self.save_params(dialog, host, name, argvs)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted and not dialog.saved:
                dialog.accept()  # an exec() that stood in for the human (the tests): OK as they would press it
        finally:
            self.params_dialog = None
            dialog.deleteLater()

    def save_params(self, dialog, host, name, argvs):
        """`llm set` once per scope changed, one after the other (the first refusal stops: its message shown in the
        dialog, which stays open with everything typed)."""
        self.status.setText(tr("Saving the parameters of {name}…", name=name))

        def work():
            result = (0, "", "")
            for argv in argvs:
                result = unlock_offer.run_unlocking(self.sai, host, *argv, timeout=ADD_SECONDS)
                if result[0] != 0:
                    break
            return result
        background(work, owner=self, work=True, source=self.params_button, timeout=(ADD_SECONDS + 15) * len(argvs),
                   done=lambda result, error: self.params_saved(dialog, host, name, result, error))

    def params_saved(self, dialog, host, name, result, error):
        status, out, err = outcome(result, error)
        open_ = self.params_dialog is dialog
        if status != 0:
            self.status.setText(tr("Could not change {name}: {error}", name=name, error=failure(result, error)))
            if open_:
                dialog.failed(tr("sandbox-ai llm set refused it: {error}", error=failure(result, error)))
            return
        self.status.setText(tr("The parameters of {name} are saved.", name=name))
        if open_:
            dialog.finish()

    # -- what the server has loaded: Models on the server… --

    def server_models(self):
        """Models on the server…: what the selected server has loaded, with Load…, Unload…, Keep loaded and Refresh
        (llm_loaded_view.LoadedDialog; its commands run on the chosen host, in the background)."""
        host, name = valid_host(self.host()), self.chosen()
        if host is None or name is None:
            return
        entry = next((e for e in self.entries if e.get("name") == name), {})
        kind = entry.get("kind") if entry.get("kind") in {k for k, _ in KINDS} else None
        dialog = LLV.LoadedDialog(self.runner(host), name, kind, self.host_label(host), host, self, sai=self.sai)
        self.loaded_dialog = dialog
        try:
            dialog.exec()
        finally:
            self.loaded_dialog = None
            dialog.deleteLater()

    # -- check, models, show, remove --

    def check(self):
        host, name = valid_host(self.host()), self.chosen()
        if host is None or name is None:
            return
        self.run_check(host, name, self.agent.currentData())

    def run_check(self, host, name, agent):
        args = ["llm", "check", name] + (["--agent", agent] if agent in AGENTS else [])
        self.status.setText(tr("Checking {name}…", name=name))
        background(lambda: unlock_offer.run_unlocking(self.sai, host, *args, timeout=CHECK_SECONDS), owner=self, work=True,
                   source=self.check_button, timeout=CHECK_SECONDS + 30,
                   done=lambda result, error: self.checked(host, name, result, error))

    def checked(self, host, name, result, error):
        status, out, err = outcome(result, error)
        verdict = tr("the server works for it") if status == 0 else tr("the check found problems")
        applog.log("INFO" if status == 0 else "WARNING", "llm", f"llm check {printable(name)} on {printable(host)}: "
                   f"exit status {status}" + (f"\n{applog.tail(out + err)}" if status != 0 else ""))
        self.status.setText(f"{name}: {verdict}")
        show_text(self, tr("Check of {name} on {host}", name=name, host=self.host_label(host)),
                  verdict + "\n\n" + lines_of((out + err).strip()), modal=False)

    def models(self):
        host, name = valid_host(self.host()), self.chosen()
        if host is None or name is None:
            return
        self.status.setText(tr("Asking {host}…", host=self.host_label(host)))
        sort = self.sort.currentData() if self.sort.currentData() in dict(SORTS) else "loaded"
        background(lambda: unlock_offer.run_unlocking(self.sai, host, "llm", "models", name, "--sort", sort, "--json",
                                                      timeout=MODELS_SECONDS),
                   owner=self, source=self.models_button, timeout=MODELS_SECONDS + 30,
                   done=lambda result, error: self.listed_models(host, name, result, error))

    def listed_models(self, host, name, result, error):
        status, out, err = outcome(result, error)
        try:
            if status != 0:
                raise ValueError("failed")
            models = WL.parse_models(out)
        except ValueError:
            self.status.setText(tr("Could not list the models of {name}: {error}", name=name,
                                   error=failure(result, error)))
            return
        for model in models:  # the traffic light: how far the research supports each model, per agent
            found = MP.support_of(self.sai, model["name"])
            if found is not None:
                model["support"] = found
        entry = next((e for e in self.entries if e.get("name") == name), {})
        self.models_of, self.model_list = (host, name), models
        self.models_provider = entry.get("provider") if isinstance(entry.get("provider"), str) else ""
        self.models_default = entry.get("model") if isinstance(entry.get("model"), str) else ""
        self.status.setText(tr("Models listed: {count}", count=len(models)))
        self.show_models()

    def show_models(self):
        """The models of self.models_of in the table: the columns with values, the default model marked."""
        host, name = self.models_of
        models = self.model_list
        loaded = sum(1 for m in models if m.get("loaded") is True)
        title = tr("Models of {server}", server=f"{name} ({self.host_label(host)})")
        self.models_title.setText(f"{title}: {len(models)}, {tr('{count} loaded', count=loaded)}" if models
                                  else f"{title}: {tr('The server lists no models.')}")
        if self.models_provider and models:  # (a cloud provider's: there is no "loaded")
            self.models_title.setText(f"{title}: {len(models)}")
            unusable = sum(1 for m in models if WL.not_chat(m))
            if unusable:
                self.models_title.setText(self.models_title.text() + " " + tr(
                    "Greyed (they take no chat, no agent can use them): {count}", count=unusable))
        columns = WL.model_columns(models)
        widget = self.model_table
        widget.setColumnCount(len(columns))
        widget.setHorizontalHeaderLabels([tr(t) for _, t in columns])
        rows, sorts, tips, icons, colors = [], [], [], [], []
        cloud = bool(self.models_provider)
        for model in models:
            cells = [WL.model_cell(model, key) for key, _ in columns]
            rows.append([text for text, _ in cells])
            sorts.append([value for _, value in cells])
            default = model["name"] == self.models_default
            no_chat, no_tools = WL.not_chat(model), WL.no_tools(model, cloud)
            tips.append("\n".join(part for part in (
                model["name"], model.get("details") or "", model.get("arch") or "", WL.served_text(model),
                tr("Not a chat model: it takes no chat completions, so no agent can use it.") if no_chat else "",
                tr("No tool calling: the agents work through tool calls, so this model does little in them.")
                if no_tools and not no_chat else "",
                tr("the default model of {name}", name=name) if default else "") if part))
            icons.append("ok" if default else None)
            colors.append("muted" if no_chat else "warn" if no_tools else None)
        fill(widget, rows, colors=colors, tooltips=tips, icons=icons, sort=sorts, keys=[m["name"] for m in models])
        self.mark_support(columns)
        self.models_box.show()
        self.apply_filter()
        self.update_model_buttons()
        self.show_support()

    def mark_support(self, columns):
        """The Support column's cells: the light's icon (a shape per colour), its words as tooltip and accessible
        text."""
        keys = [key for key, _ in columns]
        if "support" not in keys:
            return
        widget, column = self.model_table, keys.index("support")
        by_name = {m["name"]: m for m in self.model_list}
        for row in range(widget.rowCount()):
            model = by_name.get(row_key(widget, row))
            item = widget.item(row, column)
            found = model.get("support") if model else None
            if item is None or not found:
                continue
            item.setIcon(MPV.light_icon(found["light"]))
            item.setToolTip(safe_tooltip(MP.light_summary(found) + "\n" + tr("Select the model for the details.")))
            item.setData(Qt.ItemDataRole.AccessibleTextRole, MP.light_accessible(found, model["name"]))

    def show_support(self):
        """The detail panel of the selected model's light (hidden without a selection or a light)."""
        model = self.chosen_model()
        found = next((m.get("support") for m in self.model_list or [] if m.get("name") == model), None) \
            if model else None
        self.support_panel.set(found)
        self.support_area.setVisible(found is not None)

    def apply_filter(self):
        text = self.model_filter.text().strip().lower()
        widget = self.model_table
        for row in range(widget.rowCount()):
            hidden = bool(text) and text not in str(row_key(widget, row) or "").lower()
            widget.setRowHidden(row, hidden)
            if hidden and widget.item(row, 0) is not None and widget.item(row, 0).isSelected():
                widget.clearSelection()
        self.update_model_buttons()

    def chosen_model(self):
        widget = self.model_table
        rows = [index.row() for index in widget.selectionModel().selectedRows()] if widget.selectionModel() else []
        rows = [row for row in rows if not widget.isRowHidden(row)]
        model = row_key(widget, rows[0]) if rows else None
        return model if self.models_of and WL.valid_model(model) else None

    def update_model_buttons(self):
        model = self.chosen_model() if hasattr(self, "model_table") else None
        set_enabled(self.copy_button, model is not None, tr("Select a model first."))
        set_enabled(self.default_button, model is not None and model != self.models_default
                    and not self.takes_no_chat(model),
                    tr("It takes no chat completions: no agent can use it.") if model and self.takes_no_chat(model)
                    else tr("It is the default model already.") if model else tr("Select a model first."))

    def takes_no_chat(self, model):
        """Whether the provider lists MODEL as one that takes no chat completions."""
        return any(m.get("name") == model and WL.not_chat(m) for m in self.model_list or [])

    def copy_model(self):
        model = self.chosen_model()
        if model is None:
            return
        value = WL.llm_value(self.models_of[1], model)
        from .widgets import copy_to_clipboard, not_copied
        self.status.setText(tr("Copied {value}: start with --llm {value}", value=value) if copy_to_clipboard(value)
                            else not_copied())

    def use_model(self):
        """The selected model as the server's default: `llm add NAME ... --model MODEL --replace` with every other
        setting of `llm show NAME --json`, after a yes naming the change (llm-replace)."""
        model = self.chosen_model()
        if model is None or self.models_of is None:
            return
        host, name = self.models_of
        if valid_host(host) is None or valid_name(name) is None:
            return
        self.status.setText(tr("Reading {name}…", name=name))
        self.server_fields(host, name, self.default_button, lambda old: self.set_default(host, name, model, old))

    def set_default(self, host, name, model, old):
        new = dict(old, model=model)
        changed = WL.changes(old, new)
        if not changed:
            self.status.setText(tr("{model} is the default model of {name} already.", model=model, name=name))
            return
        try:
            args = add_argv(new)
        except ValueError as exc:
            self.status.setText(tr("Could not change {name}: {error}", name=name, error=printable_text(exc)))
            return
        if not ask_first(self, "llm-replace", tr("Use as default"), on_host(host, tr(
                "Change the LLM server {name}? Every start that uses it gets the new settings:\n{changes}",
                name=name, changes="\n".join(changed))), tr("Replace")):
            self.status.setText(tr("Not changed."))
            return
        self.status.setText(tr("Changing {name}…", name=name))
        background(lambda: unlock_offer.run_unlocking(self.sai, host, *args, timeout=ADD_SECONDS), owner=self, work=True,
                   source=[self.default_button, self.edit_button], timeout=ADD_SECONDS + 15,
                   done=lambda result, error: self.default_set(host, name, model, result, error))

    def default_set(self, host, name, model, result, error):
        status, out, err = outcome(result, error)
        if status != 0:
            self.status.setText(tr("Could not change {name}: {error}", name=name, error=failure(result, error)))
            return
        self.status.setText(tr("{model} is the default model of {name} now.", model=model, name=name))
        if self.models_of == (host, name):
            self.models_default = model
            self.show_models()
        if host == self.host():
            self.kept_status = self.status.text()
            self.refresh()

    def show_server(self):
        """`sandbox-ai llm show NAME` on the host chosen, as it says it."""
        host, name = valid_host(self.host()), self.chosen()
        if host is None or name is None:
            return
        background(lambda: self.sai.host_run(host, "llm", "show", name, timeout=SHOW_SECONDS), owner=self,
                   source=self.show_button, timeout=SHOW_SECONDS + 15,
                   done=lambda result, error: self.server_shown(host, name, result, error))

    def server_shown(self, host, name, result, error):
        status, out, err = outcome(result, error)
        if status != 0:
            self.status.setText(tr("Could not show {name}: {error}", name=name, error=failure(result, error)))
            return
        show_text(self, tr("LLM server {name} on {host}", name=name, host=self.host_label(host)), lines_of(out, 12000),
                  modal=False)

    def free_name(self, name):
        """NAME-2, NAME-3, … : the first that no server of the list has (cut to the 32 characters a name has)."""
        taken = {e.get("name") for e in self.entries}
        for number in range(2, 1000):
            suffix = f"-{number}"
            candidate = name[:32 - len(suffix)] + suffix
            if candidate not in taken:
                return candidate
        return ""

    def clone(self):
        """Clone…: a name asked (NAME-2 offered), `llm clone NAME NEW` on the host, then the copy selected and its
        Edit… opened (the key or the model of the copy is what usually differs)."""
        host, name = valid_host(self.host()), self.chosen()
        if host is None or name is None:
            return
        from PySide6.QtWidgets import QInputDialog
        new, ok = QInputDialog.getText(self, tr("Clone"), shown_as_text(tr(
            "Name of the copy of {name} (letters, digits, - and _, up to 32):", name=name)), text=self.free_name(name))
        new = (new or "").strip()
        if not ok or not new:
            return
        if valid_name(new) is None:
            self.status.setText(tr("{name}: a name is letters, digits, - and _ (up to 32, starting with a letter or "
                                   "digit).", name=printable(new)))
            return
        if self.entry_of(new) is not None:
            self.status.setText(tr("{name} is in use: choose another name.", name=printable(new)))
            return

        def done(result, error):
            status, out, err = outcome(result, error)
            if status != 0:
                # (a host without the command answers with its usage: said as the update to do)
                old = self.sai.too_old_text(host, result, ("llm", "clone")) if error is None else None
                self.status.setText(old or tr("Could not clone {name}: {error}", name=name,
                                              error=failure(result, error)))
                return
            self.kept_status = tr("{new}: a copy of {name}.", new=new, name=name)
            if host == self.host():
                self.clone_after = (host, new)
                self.refresh()
        background(lambda: self.sai.host_run(host, "llm", "clone", name, new, timeout=REMOVE_SECONDS), owner=self,
                   work=True, source=self.clone_button, timeout=REMOVE_SECONDS + 15, done=done)

    def remove(self):
        if len(selected_keys(self.servers)) > 1:
            self.remove_several()
            return
        host, name = valid_host(self.host()), self.chosen()
        if host is None or name is None:
            return
        if not ask_first(self, "llm-remove", tr("Remove"), tr(
                "Forget the LLM server {name} on {host}? Starts with {option} cannot start until it is added again.",
                name=name, host=self.host_label(host), option=f"--llm {name}"), tr("Remove")):
            return
        background(lambda: self.sai.host_run(host, "llm", "remove", name, timeout=REMOVE_SECONDS), owner=self,
                   work=True, source=self.remove_button, timeout=REMOVE_SECONDS + 15,
                   done=lambda result, error: self.removed(host, name, result, error))

    def remove_several(self):
        """Remove… with several servers selected: one question naming them, then each (llm remove NAME there)."""
        host = valid_host(self.host())
        keys = selected_keys(self.servers)
        names = [name for name in (valid_name(key) for key in keys) if name]
        if host is None or not names:
            return
        if not ask_first(self, "llm-remove", tr("Remove"), several(tr(
                "Forget these {count} LLM servers on {host}? Starts with --llm and one of them cannot start until it "
                "is added again.", count=len(names), host=self.host_label(host)), names), tr("Remove")):
            return

        def done(outcomes):
            failures = report_each(self, tr("Remove"), outcomes)
            self.status.setText(tr("Removed {count} of {total}.", count=len(names) - len(failures), total=len(names)))
            if self.models_of and self.models_of[0] == host and self.models_of[1] in set(names) - set(failures):
                self.models_box.hide()
                self.models_of = None
            if host == self.host():
                self.refresh()
        run_each(lambda name: self.sai.host_run(host, "llm", "remove", name, timeout=REMOVE_SECONDS), names, owner=self,
                 source=self.remove_button, timeout=(REMOVE_SECONDS + 15) * len(names), done=done)

    # -- for all hosts (sandbox-ai llm share) --

    def entry_of(self, name):
        return next((e for e in self.entries if e.get("name") == name), None)

    def share_hosts(self, host, entry):
        """The hosts a server of HOST is shared with: those `llm list --json` named for it, else (this machine) the
        app's own list of sandbox-ai hosts; a host's own list is not known here before it shares."""
        shared = LSV.shared_of(entry)
        if shared is not None and shared["hosts"]:
            return [h["host"] for h in shared["hosts"] if LSV.HOST.fullmatch(h["host"])]
        if host != LOCAL:
            return []
        try:
            entries = self.sai.host_entries() if self.sai.hosts_supported() else []
        except (OSError, ValueError):
            entries = []
        return sorted(e["name"] for e in entries if isinstance(e, dict) and e.get("kind") == "ssh"
                      and isinstance(e.get("name"), str) and LSV.HOST.fullmatch(e["name"]))

    def share(self):
        """For all hosts…: the server's sharing (the flag, the key per host, each host's state); OK runs `llm share
        NAME --key-to ...` or `llm unshare NAME` on the host chosen - a key newly sent to a host, and unsharing,
        asked first."""
        host, name = valid_host(self.host()), self.chosen()
        entry = self.entry_of(name) if name else None
        if host is None or entry is None:
            return
        origin = LSV.origin_of(entry)
        if origin:
            self.status.setText(tr("{name} is managed from {origin} (shared from there): share it there.", name=name,
                                   origin=printable(origin)[:64]))
            return
        # (a host of this machine's list whose store is locked is unlocked from the dialog - audit r2, A10)
        dialog = ShareDialog(self, entry, self.host_label(host), self.share_hosts(host, entry), unlock=(
            lambda there, then: unlock_offer.offer(dialog, self.sai, there, then)) if host == LOCAL else None)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            wanted, key_to = dialog.wanted()
        finally:
            dialog.deleteLater()
        self.apply_share(host, name, entry, wanted, key_to)

    def tunnels(self):
        """Tunnels…: the tunnels open now (made from this machine, one per start), each to be closed."""
        self.status.setText(tr("Reading the open tunnels…"))
        background(self.sai.llm_tunnels, owner=self, source=self.tunnels_button, timeout=60, done=self.tunnels_read)

    def tunnels_read(self, found, error):
        if error is not None:
            self.status.setText(tr("Could not read the tunnels: {error}", error=printable_text(error)))
            return
        self.status.setText("")
        dialog = TunnelsDialog(self, found, self.close_tunnel)
        self.tunnels_dialog = dialog
        try:
            dialog.exec()
        finally:
            self.tunnels_dialog = None
            dialog.deleteLater()

    def close_tunnel(self, ident):
        """`sandbox-ai llm tunnels --close ID` (the tunnel's own command ends it)."""
        background(lambda: self.sai.llm_tunnel_close(ident), owner=self, work=True, timeout=45,
                   done=lambda result, error: self.status.setText(
                       tr("Told the tunnel {id} to close.", id=printable(ident)) if error is None and outcome(
                           result, error)[0] == 0 else tr("Could not close the tunnel {id}: {error}", id=printable(ident),
                                                          error=failure(result, error))))

    def share_after_save(self, host, name, fields, wanted):
        """The box For all hosts of the dialog, applied once the server is saved: shared with the hosts its key went
        to before (none for a new one: For all hosts… ticks them), or unshared (asked first)."""
        entry = self.entry_of(name) or {"name": name, "api_key_secret": fields.get("secret") or None}
        key_to = (LSV.shared_of(entry) or {}).get("key_to", [])
        self.apply_share(host, name, entry, wanted, key_to if wanted else [])

    def apply_share(self, host, name, entry, wanted, key_to):
        before = LSV.shared_of(entry)
        try:
            if not wanted:
                if before is None:
                    self.status.setText(tr("{name}: nothing changed.", name=name))
                    return
                argv = LSV.unshare_argv(name)
                if not ask_first(self, "llm-unshare", tr("For all hosts"), on_host(host, tr(
                        "Take {name} away from every host it is shared with? Its copies there are removed, with the "
                        "keys sent; sessions there cannot start with it any more.", name=name)), tr("Unshare")):
                    return
            else:
                argv = LSV.share_argv(name, key_to)
                new = sorted(set(key_to) - set((before or {}).get("key_to", [])))
                if new and not ask_first(self, "llm-share-key", tr("For all hosts"), on_host(host, tr(
                        "Send the key of {name} ({names}) to {hosts}? It is kept in their secret stores from then on: "
                        "whoever controls those hosts can use it.", name=name,
                        names=", ".join(LSV.key_names(entry)), hosts=", ".join(new))), tr("Send the key")):
                    return
        except ValueError as exc:
            self.status.setText(printable_text(exc))
            return
        self.status.setText(tr("Sharing {name} with the hosts…", name=name) if wanted else
                            tr("Taking {name} away from the hosts…", name=name))
        background(lambda: unlock_offer.run_unlocking(self.sai, host, *argv, timeout=SHARE_SECONDS), owner=self, work=True,
                   source=self.share_button, timeout=SHARE_SECONDS + 15,
                   done=lambda result, error: self.shared(host, name, result, error))

    def shared(self, host, name, result, error):
        status, out, err = outcome(result, error)
        said = lines_of(((out or "") + "\n" + (err or "")).strip()[-3000:])
        if status != 0 and not out:
            self.status.setText(tr("Could not share {name}: {error}", name=name, error=failure(result, error)))
        else:
            self.status.setText(said or tr("{name}: done.", name=name))
        if host == self.host():
            self.kept_status = self.status.text()
            self.refresh()

    def removed(self, host, name, result, error):
        status, out, err = outcome(result, error)
        if status != 0:
            self.status.setText(tr("Could not forget {name} on {host}: {error}", name=name, host=self.host_label(host),
                                   error=failure(result, error)))
        else:
            self.status.setText(tr("{name} removed.", name=name))
            if self.models_of == (host, name):
                self.models_box.hide()
                self.models_of = None
        if host == self.host():
            self.refresh()


lazy(globals(), "ShareDialog", ".llm_share_view")
lazy(globals(), "TunnelsDialog", ".llm_share_view")  # (a name of this module: the tests stand in for its exec)


class ServerStatusLine(QLabel):
    """The status of the LLM server a start works with (--llm NAME[:MODEL]), for the Sessions page: what it has
    loaded (with sizes) and uses now, as `sandbox-ai llm status NAME --json` on the start's host says it. watch()
    names the server (None: none, the line hides); it is read then and every STATUS_REFRESH seconds while the line is
    shown, in the background (never on the GUI thread), one read at a time."""

    def __init__(self, sai, parent=None):
        super().__init__(parent)
        self.sai, self.target, self.reading, self.old = sai, None, False, set()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setProperty("role", "secondary")
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setAccessibleName(tr("The LLM server's status"))
        self.timer = QTimer(self)
        self.timer.setInterval(WL.STATUS_REFRESH * 1000)
        self.timer.timeout.connect(lambda: self.read() if widgets.on_screen(self) else None)  # (not minimised)
        self.hide()

    def watch(self, host, value):
        """The server of --llm VALUE (NAME[:MODEL]) on HOST; None or another value: what was shown goes."""
        name = WL.llm_name_of(value)
        target = (host, name, printable(value)[:240]) if name and valid_host(host) else None
        if target == self.target:
            return
        self.target = target
        if target is None:
            self.timer.stop()
            self.setText("")
            self.setToolTip("")
            self.hide()
            return
        self.setText(tr("LLM server {value}: reading its status…", value=target[2]))
        self.setToolTip("")
        self.show()
        self.timer.start()
        self.read()

    def read(self):
        if self.target is None or self.reading or self.target[0] in self.old:
            return
        host, name, _ = target = self.target
        self.reading = True
        background(lambda: self.sai.host_run(host, *WL.status_argv(name), timeout=WL.STATUS_SECONDS), owner=self,
                   work=False, timeout=WL.STATUS_SECONDS + 15, done=lambda result, error: self.done(target, result,
                                                                                                      error))

    def done(self, target, result, error):
        self.reading = False
        if target != self.target:
            self.read()  # another start was chosen meanwhile: its server's status
            return
        host, name, value = target
        status, out, err = outcome(result, error)
        try:
            found = WL.parse_statuses(out).get(name)
            if found is None:
                raise ValueError(tr("no status of {name}", name=name))
        except ValueError as exc:
            if status == 2 and "invalid choice" in (err or ""):
                self.old.add(host)
            text = WL.status_unknown(status, out, err) if status != 0 or not out.strip() else printable_text(exc)
            self.setText(tr("LLM server {value}: its status could not be read: {error}", value=value, error=text))
            return
        self.setText(tr("LLM server {value}: {status}", value=value, status=WL.status_text(found)))
        self.setToolTip(safe_tooltip(WL.status_detail(found)))
