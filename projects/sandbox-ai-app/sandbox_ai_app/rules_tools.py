"""Help beside a field of ruleset files (--rules FILE, on the Board and the Board page): what to enter (a
placeholder and an example in the tooltip), New from example… (a starter ruleset written to a file outside every
workspace, then added), Check (`sandbox-ai rules check`: their rules, or why each is refused; one inside a workspace
is refused here, as the start refuses it) and All rules… (`sandbox-ai rules show`: every ruleset the start would have,
in order, with where it comes from - the policy's, the mode's, yours, these files, the project's).

A ruleset allows, asks or denies each HTTP request and MCP tool call (docs/guide/approvals.md, "Rulesets"). The launcher refuses a
ruleset inside a workspace (the agent could change its own rules), so the starter is written outside them."""
from __future__ import annotations

import json
import os

from PySide6.QtWidgets import QHBoxLayout, QMenu, QPushButton, QVBoxLayout, QWidget

from .files import printable, printable_text
from .i18n import N_, tr
from .state import choose_save, current
from .widgets import background, plain_label, safe_tooltip, show_text, warn

# The guide's example: --allow-github opens every request to api.github.com, these keep out gists and issue writes
# and ask before a release; the MCP rules show the format for a server named "files" (they hold only when it runs).
EXAMPLE = {
    "version": 1,
    "description": "Starter ruleset of the sandbox-ai app: GitHub without gists and issue writes, releases asked; "
                   "a server named files may read, writes go to /work/src, deletes are asked. Change it to your needs.",
    "http": [
        {"id": "no-gists", "host": "api.github.com", "path": "/gists/**", "decision": "deny",
         "reason": "gists can publish workspace data"},
        {"id": "no-issue-writes", "host": "api.github.com", "methods": ["POST", "PATCH", "PUT", "DELETE"],
         "path": "/repos/*/*/issues/**", "decision": "deny", "reason": "no issues or comments in your name"},
        {"id": "releases", "host": "api.github.com", "methods": "POST", "path": "/repos/*/*/releases",
         "decision": "ask", "reason": "a release is asked first"},
    ],
    "mcp": [
        {"id": "files-reads", "server": "files", "tool": ["read_file", "list_directory"], "decision": "allow",
         "reason": "an example for an MCP server named files: reading is fine"},
        {"id": "files-writes", "server": "files", "tool": "write_file",
         "args": {"path": {"path_glob": "/work/src/**"}}, "decision": "allow", "reason": "writes only below /work/src"},
        {"id": "files-deletes", "server": "files", "tool": "delete_file", "decision": "ask"},
    ],
}
EXAMPLE_TIP = """{"version": 1, "http": [
  {"id": "no-gists", "host": "api.github.com", "path": "/gists/**", "decision": "deny"},
  {"id": "no-issue-writes", "host": "api.github.com", "methods": ["POST", "PATCH", "PUT", "DELETE"],
   "path": "/repos/*/*/issues/**", "decision": "deny"},
  {"id": "releases", "host": "api.github.com", "methods": "POST", "path": "/repos/*/*/releases",
   "decision": "ask"}]}"""
CONFIG_DIR = "~/.config/sandbox-ai"
# sandbox-ai's own rulesets (sandbox/rulesets, --rules builtin:NAME): opt-in, every rule asks.
BUILTIN = (
    ("github-persistence", N_("GitHub writes that outlive a revoked token: keys, webhooks, workflow files, Actions "
                              "secrets, collaborators")),
    ("destructive", N_("Destructive shell commands: rm -rf outside /tmp, force pushes, hard resets, DROP TABLE, "
                       "terraform destroy")),
    ("mcp-no-credentials", N_("A credential in any argument of an MCP tool call")),
    ("secret-files", N_("The agent reading .env files, keys and cloud credentials")),
)
# --hide: the globs offered (the launcher's hide.SUGGESTED).
HIDE_SUGGESTED = (".env", ".env.*", "*.pem", "*.key", "id_rsa", "id_ed25519", "id_ecdsa", "credentials*.json", ".npmrc",
                  ".pypirc", ".netrc", ".git-credentials")


def hide_placeholder():
    return tr(".env, *.pem — one glob per line: an empty read-only file is mounted over each workspace file it matches")


def placeholder():
    return tr("~/.config/sandbox-ai/github.json — JSON: allow, ask or deny per HTTP request and MCP tool call")


def tooltip():
    return safe_tooltip(tr("One ruleset file per line, outside every workspace. A ruleset allows, asks or denies each "
                           "HTTP request and MCP tool call; the strictest decision of all rulesets wins. For example, "
                           "GitHub without gists and issue writes, a release asked first:") + "\n\n" + EXAMPLE_TIP)


def inside(path, folders):
    """The folder of FOLDERS that PATH lies in (links resolved), or None."""
    real = os.path.realpath(os.path.expanduser(str(path)))
    for folder in folders or []:
        if not folder:
            continue
        top = os.path.realpath(os.path.expanduser(str(folder)))
        try:
            if os.path.commonpath([real, top]) == top:
                return folder
        except ValueError:
            continue
    return None


def write_example(path):
    """The starter ruleset written to PATH (its folder made, private); an existing file is replaced (the save
    dialog asked first); a link is not followed."""
    path = os.path.expanduser(str(path))
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(EXAMPLE, indent=2) + "\n")
    return path


def all_rules_text(result):
    """`sandbox-ai rules show --json` (RESULT) as text: each ruleset with where it comes from and its rules, in the
    order the start reads them. Everything escaped (a project file is the agent's to write)."""
    sources = [s for s in (result or {}).get("rulesets") or [] if isinstance(s, dict)]
    if not sources:
        return tr("This start has no rulesets: its options alone decide what it may do.")
    lines = [tr("Each ruleset decides on its own; the strictest decision of all of them wins.")]
    for source in sources:
        lines += ["", tr("{name} — from {source}", name=printable(source.get("name")),
                          source=printable(source.get("from") or "?"))]
        defaults = source.get("defaults") if isinstance(source.get("defaults"), dict) else {}
        strict = [f"{printable(key)}: {printable(value)}" for key, value in defaults.items() if value != "allow"]
        if strict:
            lines.append("  " + tr("defaults: {defaults}", defaults=", ".join(strict)))
        for section in ("http", "mcp", "devices", "tool"):
            for rule in source.get(section) or []:
                if isinstance(rule, dict):
                    lines.append(f"  {section:<8}{printable(rule.get('id'))}: {printable(rule.get('decision'))}")
    return "\n".join(lines)


class RulesetTools(QWidget):
    """New from example… and Check below a field of ruleset files. PATHS() gives the files listed, ADD(path) adds one,
    WORKSPACES() the start's workspaces (a ruleset must lie outside them); LOCAL() whether the start is on this
    machine (another host's files are its own: neither button works there)."""

    def __init__(self, sai, paths, add, workspaces, local=lambda: True, agent=lambda: "claude", host=None):
        super().__init__()
        self.sai, self.paths, self.add, self.workspaces, self.local, self.agent = sai, paths, add, workspaces, local, agent
        self.host = host or (lambda: "local")  # where the start is: Check reads the files there
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.new_button = QPushButton(tr("New from example…"))
        self.new_button.setToolTip(tr("Write a starter ruleset (GitHub without gists and issue writes) to a file "
                                      "outside every workspace and add it"))
        self.new_button.clicked.connect(lambda _=False: self.new_from_example())
        self.check_button = QPushButton(tr("Check"))
        self.check_button.setToolTip(tr("Check these ruleset files: their rules, or why one is refused "
                                        "(sandbox-ai rules check)"))
        self.check_button.clicked.connect(lambda _=False: self.check())
        self.show_button = QPushButton(tr("All rules…"))
        self.show_button.setToolTip(tr("Show every ruleset this start would have, in order, with where each comes "
                                       "from: the administrator's policy, the security mode, yours, these files, the "
                                       "project's (sandbox-ai rules show)"))
        self.show_button.clicked.connect(lambda _=False: self.show_all())
        self.builtin_button = QPushButton(tr("Ready-made…"))
        self.builtin_button.setToolTip(tr("Add one of sandbox-ai's own rulesets (--rules builtin:NAME): each of its "
                                          "rules asks, with its reason"))
        menu = QMenu(self.builtin_button)
        for name, what in BUILTIN:
            action = menu.addAction(f"builtin:{name} — {tr(what)}")
            action.triggered.connect(lambda _=False, n=name: self.add_builtin(n))
        self.builtin_button.setMenu(menu)
        row.addWidget(self.new_button)
        row.addWidget(self.builtin_button)
        row.addWidget(self.check_button)
        row.addWidget(self.show_button)
        row.addStretch(1)
        layout.addLayout(row)
        self.result = plain_label(role="secondary", selectable=True, log="rules")
        self.result.setWordWrap(True)
        self.result.hide()
        layout.addWidget(self.result)

    def add_builtin(self, name):
        """builtin:NAME added to the field (once)."""
        value = f"builtin:{name}"
        if value not in [str(path) for path in self.paths()]:
            self.add(value)
        self.show_result(tr("Added {value}: every rule of it asks, with its reason (All rules… shows them).",
                            value=value))
        return value

    def show_result(self, text, role="secondary"):
        self.result.setText(text)
        self.result.setProperty("role", role)
        self.result.style().unpolish(self.result)
        self.result.style().polish(self.result)
        self.result.show()

    def new_from_example(self, path=None):
        """Ask where (in ~/.config/sandbox-ai/ at first), refuse a place inside a workspace, write the starter there
        and add it. PATH: the place without asking (tests). The file written, or None."""
        if not self.local():
            return self.example_on_host()
        if path is None:
            state = current()
            if state is not None and not state.folder("rules"):
                folder = os.path.expanduser(CONFIG_DIR)
                os.makedirs(folder, mode=0o700, exist_ok=True)
                state.remember_folder("rules", os.path.join(folder, "rules.json"))
            path = choose_save(self, tr("New ruleset from the example"), "github.json", "JSON (*.json)", key="rules")
            if not path:
                return None
        workspace = inside(path, self.workspaces())
        if workspace is not None:
            warn(self, tr("New from example"),
                 tr("{path} lies inside the workspace {workspace}: the agent could change its own rules there, so the "
                    "launcher refuses it. Choose a place outside every workspace, such as ~/.config/sandbox-ai/.",
                    path=printable(path), workspace=printable(workspace)))
            return None
        try:
            written = write_example(path)
        except OSError as exc:
            warn(self, tr("New from example"), tr("Cannot write {path}: {error}", path=printable(path),
                                                  error=printable_text(exc.strerror or exc)))
            return None
        self.add(written)
        self.show_result(tr("Written: {path}. Change it to your needs; Check reads it.", path=printable(written)))
        return written

    def example_on_host(self):
        """The starter ruleset written on the start's host (backend.host_receive_rules: over its SSH connection, kept
        in its sandbox-ai's own folder there - outside every workspace) and added with its path there."""
        host = self.host() or "local"
        if host == "local":  # (a host nobody named: nowhere to write it)
            self.show_result(tr("Choose the start's host first."), "notice-warn")
            return None
        self.show_result(tr("Writing the example on {host}…", host=printable(host)))

        def written(path, error):
            if error is not None:
                self.show_result(tr("Not written on {host}: {error}", host=printable(host),
                                    error=printable_text(error)), "notice-error")
                return
            self.add(path)
            self.show_result(tr("Written on {host}: {path}. Change it to your needs; Check reads it.",
                                host=printable(host), path=printable(path)))
        return background(self.sai.host_receive_rules, host, EXAMPLE, owner=self, timeout=90, done=written)

    def check(self):
        paths = list(self.paths())
        if not paths:
            self.show_result(tr("Add a ruleset file first (or New from example…)."), "notice-warn")
            return None
        host = "local" if self.local() else (self.host() or "local")
        if host == "local" and not self.local():  # (a host nobody named: nothing to ask)
            self.show_result(tr("The start is on another host: its launcher checks the files at the start."),
                             "notice-warn")
            return None
        self.show_result(tr("The launcher reads the rulesets…"))
        return background(self.run_check, paths, list(self.workspaces() or []), self.agent() or "claude", host,
                          source=self.check_button, owner=self, timeout=150, done=self.checked)

    def run_check(self, paths, workspaces, agent="claude", host="local"):
        """(ok, text) of `sandbox-ai rules check` of the ruleset files PATHS; one inside one of WORKSPACES is refused
        here, as the start refuses it (the agent could change its own rules there). AGENT: unused (the files are the
        same for every agent)."""
        lines, ok = [], True
        for path in paths:
            workspace = None if str(path).startswith("builtin:") else inside(path, workspaces)
            if workspace is not None:
                ok = False
                lines.append(tr("{path}: inside the workspace {workspace}; the start refuses it (the agent could "
                                "change its own rules there)", path=printable(path), workspace=printable(workspace)))
        result = self.sai.rules_check(paths) if host == "local" else self.sai.rules_check(paths, host)
        for entry in result.get("rulesets") or []:
            if not isinstance(entry, dict):
                continue
            name = printable(entry.get("path") or entry.get("name") or "?")
            if entry.get("ok"):
                counts = entry.get("counts") if isinstance(entry.get("counts"), dict) else {}
                lines.append(tr("{name}: {http} HTTP and {mcp} MCP rules", name=name, http=counts.get("http", 0),
                                mcp=counts.get("mcp", 0)))
            else:
                ok = False
                lines.append(f"{name}: {printable(entry.get('error') or '?')}")
        head = tr("The launcher reads them:") if ok else tr("Not every file can be used:")
        return ok, "\n".join([head] + (lines or [tr("(no rules of their own)")]))

    def show_all(self):
        """Every ruleset of the start (`sandbox-ai rules show`), in a window of text."""
        paths, workspaces = list(self.paths()), list(self.workspaces() or [])
        host = "local" if self.local() else (self.host() or "local")
        if host == "local" and not self.local():  # (a host nobody named: nothing to ask)
            self.show_result(tr("Choose the start's host first."), "notice-warn")
            return None
        # (on a host: its paths as that host names them, read by its sandbox-ai)
        argv = [token for path in paths for token in (
            "--rules", str(path) if str(path).startswith("builtin:") or host != "local"
            else os.path.abspath(os.path.expanduser(str(path))))]
        argv += [token for folder in workspaces[:1] for token in ("--workspace", str(folder))]
        self.show_result(tr("The launcher reads the rulesets…"))
        if host != "local":
            return background(self.sai.rules_show, self.agent() or "claude", argv, None, host,
                              source=self.show_button, owner=self, timeout=120, done=self.shown_all)
        return background(self.sai.rules_show, self.agent() or "claude", argv, workspaces[0] if workspaces else None,
                          source=self.show_button, owner=self, timeout=90, done=self.shown_all)

    def shown_all(self, result, error):
        if error is not None:
            self.show_result(tr("Not read: {error}", error=printable_text(error)), "notice-error")
            return
        self.result.hide()
        show_text(self, tr("All rules of this start"), all_rules_text(result))

    def checked(self, result, error):
        """Check's answer below the buttons."""
        if error is not None:
            self.show_result(tr("Not checked: {error}", error=printable_text(error)), "notice-error")
            return
        ok, text = result
        self.show_result("✔ " + text if ok else "✘ " + printable(text), "notice-ok" if ok else "notice-error")
