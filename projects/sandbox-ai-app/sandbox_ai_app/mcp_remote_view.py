"""MCP › Add a remote server…: a remote MCP server hosted on the internet (`sandbox-ai mcp add NAME --url URL`, or a
preset of the host such as elevenlabs) added on the host shown - its relay reaches it from that host, nothing is
pulled - and its OAuth login right after, in a terminal tab (`sandbox-ai mcp login NAME [--host HOST]`). Dead-end
round R20: the app had Log in… for such a server, but no way to add one."""
from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLineEdit

from . import applog, backend, widgets
from .files import printable, printable_text
from .i18n import tr
from .ui_common import alive, LOCAL
from .ui_hooks import background, warn


class RemoteServerDialog(QDialog):
    """Its name, its URL (empty: a preset), whether it needs no login, the older HTTP+SSE transport, an OAuth client
    id of yours and the scopes to ask for."""

    def __init__(self, parent, host=LOCAL):
        super().__init__(parent)
        self.setWindowTitle(tr("Add a remote server") if host == LOCAL else
                            tr("Add a remote server on {host}", host=printable(host)))
        form = QFormLayout(self)
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("its name here (a preset: elevenlabs)"))
        form.addRow(tr("Name for --mcp"), self.name)
        self.url = QLineEdit()
        self.url.setPlaceholderText(tr("https://… (empty: a preset such as elevenlabs)"))
        form.addRow(tr("Its URL"), self.url)
        self.no_login = QCheckBox(tr("It needs no login"))
        form.addRow(self.no_login)
        self.sse = QCheckBox(tr("The older HTTP+SSE transport"))
        form.addRow(self.sse)
        self.client_id = QLineEdit()
        self.client_id.setPlaceholderText(tr("only where the provider needs one of yours"))
        form.addRow(tr("OAuth client id"), self.client_id)
        self.scope = QLineEdit()
        self.scope.setPlaceholderText(tr("default: what the server names"))
        form.addRow(tr("OAuth scopes"), self.scope)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        """The keywords of backend.mcp_remote_args."""
        return {"name": self.name.text().strip(), "url": self.url.text().strip(),
                "no_login": self.no_login.isChecked(), "sse": self.sse.isChecked(),
                "client_id": self.client_id.text().strip(), "scope": self.scope.text().strip()}


def add_remote(page, values=None):
    """Add a remote server… of the MCP page PAGE: the dialog (VALUES: its answers, for tests), the add on the host
    shown in the background, then its login in a terminal tab where it needs one, then the list read again."""
    host = page.host()
    if values is None:
        dialog = RemoteServerDialog(page, host)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        values = dialog.values() if accepted else None
        widgets.drop_after_exec(dialog)  # (made anew each time)
        if not accepted:
            return
    title = tr("Add a remote server")
    try:
        backend.mcp_remote_args(**values)  # (its form, before anything runs)
    except ValueError as exc:
        warn(page, title, printable_text(str(exc)))
        return
    applog.log("INFO", "mcp", f"mcp add {printable(values['name'])} (remote) on {printable(host)}")

    def added(result, error):
        if not alive(page):
            return
        if error is not None:
            warn(page, title, tr("Not added: {reason}", reason=printable_text(str(error))[:1500]), modal=False)
            return
        page.catalog_status.setText(tr("{name} added on {host}.", name=printable(values["name"]),
                                       host=printable(host)))
        if result.get("login"):
            login(page, host, values["name"])
        else:
            page.refresh()
    def work():
        # `sandbox-ai mcp add NAME [--url URL] [--sse] [--no-login] [--oauth-client-id ID] [--oauth-scope SCOPE]` on
        # HOST (backend.mcp_remote_args): {"output", "login"} - "login" True when its OAuth login follows.
        status, out, err = page.sai.host_run(host, *backend.mcp_remote_args(**values), timeout=120)
        if status != 0:
            raise ValueError(printable_text((err or out).strip()[-1500:] or f"exit status {status}"))
        return {"output": printable_text(out.strip())[-1500:],
                "login": not values.get("no_login") and "sandbox-ai mcp login" in out}
    background(work, owner=page, work=True, timeout=150, done=added)


def login(page, host, name):
    """`sandbox-ai mcp login NAME [--host HOST]` in a terminal tab of the window: the browser opens where the app
    runs, the tokens are kept on HOST; the list is read again when it ends."""
    argv = page.sai.command("mcp", "login", name, *(["--host", host] if host != LOCAL else []))
    in_terminal = getattr(page.window(), "in_terminal", None)
    if callable(in_terminal):
        in_terminal(argv, tr("log in to {name}", name=printable(name)),
                    ended=lambda *_rest: alive(page) and page.refresh())
    else:
        page.refresh()
