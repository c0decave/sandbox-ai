"""Login… of a Claude start - on the right click of its terminal tab and of its row on the Sessions page (the user,
2026-12-29: a new `claude setup-token`, a restart, and the session still took its old login): which login it uses
now (`sandbox-ai login --status --sessions --json`: its "uses" and "token" - a fingerprint, never a token), the login
it gets chosen - the central login, the central setup token, another session's - shown (`sandbox-ai login give NAME
claude ... --dry-run --json`), asked (login-give), then given with the fingerprint that was shown (`--yes --expect`),
its agent started again inside the sandbox where the login needs it and that was chosen (`--restart`).

No dead end: no setup token kept yet - it is asked for and kept first (`sandbox-ai login claude --setup-token`, the
token on standard input, never an argument); a running start that cannot take the token while it runs - the one
restart question (`resume NAME --restart --auth-setup-token`); a login given that the agent takes only when it starts
- its agent started again, asked. A stopped kept session takes the login at its next start. On this machine and on a
host of sandbox-ai hosts alike (sai.host_run there).

The Credentials page's "Claude setup token…" (keep_token) adds or replaces the central setup token the same way."""
from __future__ import annotations

import json
import re

from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QDialogButtonBox, QLineEdit, QVBoxLayout

from .files import printable, printable_text
from .i18n import tr
from .widgets import ask_first, background, exec_dropped, explanation, plain_label, secret_value, warn

LOCAL = "local"
AGENT = "claude"
FINGERPRINT = re.compile(r"[0-9a-f]{8}")
TOKEN = re.compile(r"[!-~]{16,4096}")  # (one word of printable characters: what `claude setup-token` prints)
KEPT = re.compile(r"fingerprint ([0-9a-f]{8})")
# An API key of the Claude Console given where the setup token is asked for: the refusal names the secret's name free
# there (sandbox-ai login claude --setup-token, dead-end round R25) - offered with one button, the key kept under it.
API_KEY_SAID = re.compile(r"this is an API key of the Claude Console, not a setup token: keep it as a secret "
                          r"\(sandbox-ai secrets set (ANTHROPIC_KEY(?:_[0-9]{1,2})?)\)")
NONE_KEPT = "no Claude setup token is kept"  # (sandbox-ai's refusal of --setup-token while none is)
UNKNOWN = object()  # whether a setup token is kept there is not known yet: it is read first


def where(host, text):
    """TEXT, "On HOST: …" for another host."""
    if host in (None, LOCAL):
        return text
    from .host_choice import on_host
    return on_host(host, text)


def outcome(result, error):
    """(status, out, err) of a `sandbox-ai ...` run in the background (an exception: a failure saying so)."""
    return result if error is None and isinstance(result, tuple) and len(result) == 3 else (1, "", str(error or ""))


def said(out, err):
    """What a command that failed said, its last lines."""
    lines = [line.strip() for line in (err or out or "").splitlines() if line.strip()][-4:]
    return "\n".join(printable(line) for line in lines) or tr("the command said nothing")


# -- what a start uses now --

def applies(instance):
    """Whether INSTANCE is a start of Claude Code whose login sandbox-ai gives (a run or a session, not an MCP
    server's sandbox)."""
    return getattr(instance, "agent", "") == AGENT and getattr(instance, "kind", "") in ("run", "session")


def why_not(instance, page=None):
    """Why Login… cannot act on INSTANCE now, or None: it runs, or it is a kept session that is stopped. A paused one
    carries its resume as the fix (live_fixes.reason: asked once, resumed on its host, then Login…), an orphaned one
    the Sessions page's own Resume (PAGE: its HOME's review, its terminal; live_fixes.stopped_reason) - dead-end round
    R16: both were greyed with nothing to press."""
    state = getattr(instance, "state", "")
    if state == "running" or (state == "stopped" and getattr(instance, "kind", "") == "session"):
        return None
    from . import live_fixes
    host, name = getattr(instance, "host", LOCAL) or LOCAL, getattr(instance, "name", None)
    if state == "paused":
        return live_fixes.reason(tr("It is paused: resume it first."), host, name)
    if state == "orphaned" and callable(getattr(page, "session", None)) and callable(getattr(page, "runs_now", None)):
        def resume():
            page.session("resume", instance)
            refresh = getattr(page, "refresh_soon", None)
            if callable(refresh):
                refresh(again=True)
        return live_fixes.stopped_reason(tr("Its supervisor is gone: resume it first."), name, host, resume,
                                         lambda: page.runs_now(instance))
    return tr("Only while the session runs, or for a stopped session that is kept.")


def uses_text(row, central_token=None):
    """Which login the session ROW (of `login --status --sessions --json`) uses now, in words: a token Claude Code
    takes before its login file (a setup token, a secret's token, an API key), else its login file."""
    from .session_logins_view import shadow_text, shadows_of
    if shadows_of(row):  # (a variable of its HOME's, or one given while it runs, wins over all of it - l4mp3)
        return shadow_text(row)
    token = row.get("token") if isinstance(row.get("token"), dict) else {}
    newest = (central_token or {}).get("fingerprint") if isinstance(central_token, dict) else None
    if row.get("uses") == "api-key":
        return tr("an API key ({name}): Claude Code takes it before any login",
                  name=printable(str(token.get("variable") or "?")))
    if row.get("uses") == "token":
        fingerprint = printable(str(token.get("fingerprint") or "?"))
        if token.get("kind") == "secret":
            return tr("the token of the secret {name} ({fingerprint})", name=printable(str(token.get("secret") or "?")),
                      fingerprint=fingerprint)
        if token.get("central"):
            return tr("the central setup token ({fingerprint})", fingerprint=fingerprint)
        if newest:
            return tr("an older setup token ({fingerprint}; the central one is {newest})", fingerprint=fingerprint,
                      newest=printable(str(newest)))
        return tr("a setup token ({fingerprint})", fingerprint=fingerprint)
    info = row.get("info") if isinstance(row.get("info"), dict) else {}
    account = info.get("account") if isinstance(info.get("account"), dict) else {}
    text = tr("its login file ({fingerprint})", fingerprint=printable(str(info.get("fingerprint") or "?")))
    return text + (f", {printable(str(account['email']))}" if account.get("email") else "")


NAMED = re.compile(r"[a-z0-9][a-z0-9_.-]{0,31}")  # a named login (sandbox-ai login claude --name NAME)


def choices(rows, name, central, token, named=()):
    """[(key, text)] of the logins the session NAME may get: the central login (when one is kept), each named login
    (NAMED: sandbox-ai login claude --name NAME), the central setup token (kept, or kept first), the login of each
    other Claude session that has one."""
    found = []
    stored = central.get(AGENT) if isinstance(central, dict) and isinstance(central.get(AGENT), dict) else None
    if stored:
        account = stored.get("account") if isinstance(stored.get("account"), dict) else {}
        shown = account.get("email") or stored.get("fingerprint") or "?"
        found.append(("central", tr("the central login") + f" ({printable(str(shown))})"))
    for login in named if isinstance(named, (list, tuple)) else ():
        if isinstance(login, str) and NAMED.fullmatch(login) and ".." not in login and login != "default":
            found.append((f"login:{login}", tr("the login {name}", name=printable(login))))
    if isinstance(token, dict) and token.get("fingerprint"):
        found.append(("token", tr("the central setup token ({fingerprint})",
                                  fingerprint=printable(str(token["fingerprint"])))))
    else:
        found.append(("token", tr("a setup token (none is kept yet: it is asked for first)")))
    for row in rows:
        info = row.get("info") if isinstance(row.get("info"), dict) else {}
        other = row.get("name")
        if row.get("agent") == AGENT and other != name and row.get("login") and isinstance(other, str) and \
                FINGERPRINT.fullmatch(str(info.get("fingerprint") or "")):
            found.append((f"session:{other}", tr("the login of session {name}", name=printable(other)) +
                          f" ({printable(str(info['fingerprint']))})"))
    return found


def words_of(key):
    """The words of `login give NAME claude` that choose the login KEY."""
    if key == "token":
        return ["--setup-token"]
    if key.startswith("session:"):
        return [f"--from-session={key.split(':', 1)[1]}"]
    if key.startswith("login:"):
        return [f"--name={key.split(':', 1)[1]}"]
    return []


class LoginSwitchDialog(QDialog):
    """Which login the session gets: what it uses now, the choices, and - for one that runs - whether its agent is
    started again inside the sandbox where the login needs it (its conversation continues)."""

    def __init__(self, parent, name, host, current, offered, running):
        super().__init__(parent)
        self.setWindowTitle(where(host, tr("Login of {name}", name=printable(name))))
        layout = QVBoxLayout(self)
        self.current = plain_label(tr("Now it uses: {what}", what=current), selectable=True)
        layout.addWidget(self.current)
        layout.addWidget(plain_label(tr("The login it gets:")))
        self.choice = QComboBox()
        self.choice.setAccessibleName(tr("The login it gets"))
        for key, text in offered:
            self.choice.addItem(text, key)
        layout.addWidget(self.choice)
        self.restart = QCheckBox(tr("Start its agent again inside the sandbox when the login needs it (its "
                                    "conversation continues)"))
        self.restart.setChecked(True)
        layout.addWidget(self.restart)
        self.restart.setVisible(running)
        if not running:
            layout.addWidget(explanation(tr("{name} is stopped: it takes it at its next start.", name=printable(name))))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def chosen(self):
        return self.choice.currentData()


class TokenDialog(QDialog):
    """The setup token `claude setup-token` printed, typed or pasted: one word of 16-4096 printable characters."""

    def __init__(self, parent, host):
        super().__init__(parent)
        self.setWindowTitle(where(host, tr("Claude setup token")))
        layout = QVBoxLayout(self)
        layout.addWidget(explanation(tr("The long-lived token claude setup-token prints: kept on that host, the "
                                        "sandboxes get only a placeholder (its connection proxy puts the token in).")))
        self.value = QLineEdit()
        self.value.setAccessibleName(tr("Setup token"))
        layout.addWidget(secret_value(self.value))
        self.problem = plain_label("", role="error")
        layout.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.check)
        buttons.rejected.connect(self.reject)
        # (none at hand: made right here - claude setup-token in a sandbox, in a terminal tab; before, it had to be
        # made on a machine with Claude Code and pasted - dead-end round R17)
        self.made = False
        self.make_button = buttons.addButton(tr("Make one now…"), QDialogButtonBox.ButtonRole.ActionRole)
        self.make_button.setToolTip(tr("claude setup-token runs in a sandbox in a terminal tab: sign in with the link "
                                       "it shows; the token it prints is kept, never shown again"))
        self.make_button.clicked.connect(self.make)
        layout.addWidget(buttons)

    def make(self):
        self.made = True
        self.accept()

    def token(self):
        return self.value.text().strip()

    def check(self):
        if not TOKEN.fullmatch(self.token()):
            self.problem.setText(tr("A setup token is one word of 16-4096 printable characters (claude setup-token "
                                    "prints it)."))
            return
        self.accept()


# -- the setup token kept --

def keep_token(parent, sai, host, then=None, kept=UNKNOWN, message=None):
    """Keep a Claude setup token on HOST (`sandbox-ai login claude --setup-token`, on standard input): asked for, a
    kept one replaced only after a yes (KEPT: its describe, None for none, UNKNOWN: read first), then THEN(fingerprint)
    - else said in MESSAGE (a label) or briefly. True when it was asked for."""
    if kept is UNKNOWN:
        def read(result, error):
            status, out, _err = outcome(result, error)
            try:
                found = json.loads(out).get("claude_setup_token") if status == 0 else None
            except (ValueError, RecursionError, AttributeError):
                found = None  # (not read: that host's sandbox-ai replaces what it keeps; the token is asked for anyway)
            keep_token(parent, sai, host, then, found if isinstance(found, dict) else None, message)
        background(sai.host_run, host, "login", "--status", "--json", owner=parent, timeout=90, done=read)
        return True
    if kept and not ask_first(parent, "setup-token-replace", tr("Claude setup token"), replace_text(host, kept),
                              tr("Replace")):
        return False
    dialog = TokenDialog(parent, host)
    if exec_dropped(dialog) != QDialog.DialogCode.Accepted:
        return False
    if dialog.made:
        return make_token(parent, sai, host, then, message, kept=kept, asked=True)
    token = dialog.token()
    dialog.value.clear()

    def stored(result, error):
        status, out, err = outcome(result, error)
        found = KEPT.search(out or "") if status == 0 else None
        api_key = API_KEY_SAID.search(f"{err}\n{out}") if status != 0 else None
        if api_key is not None:
            keep_api_key(parent, sai, host, token, api_key.group(1), message)
            return
        if found is None:
            text = sai.too_old_text(host, result, "login claude --setup-token") or tr(
                "The setup token was not kept: {error}", error=said(out, err))
            if message is not None:
                message.setText(where(host, text))
            else:
                warn(parent, tr("Claude setup token"), where(host, text))
            return
        if then is not None:
            then(found.group(1))
        elif message is not None:
            message.setText(where(host, tr("Claude setup token kept: {fingerprint}. A session uses it with Login… on "
                                           "its row or its terminal tab.", fingerprint=found.group(1))))
    background(lambda: sai.host_run(host, "login", "claude", "--setup-token", timeout=90, input=token + "\n"),
               owner=parent, timeout=120, work=True, done=stored)
    return True


def keep_api_key(parent, sai, host, value, name, message=None):
    """An API key VALUE typed where the setup token is asked for: kept as the secret NAME on HOST after one question
    (`sandbox-ai secrets set NAME`, on standard input), then how a start uses it - said in MESSAGE or briefly. Before
    (dead-end round R25), the refusal named the commands to type and the key had to be pasted again."""
    from .widgets import confirm
    if not confirm(parent, tr("Claude setup token"), where(host, tr(
            "This is an API key of the Claude Console, not a setup token. Keep it as the secret {name} instead? A "
            "start then uses it with --api-key api.anthropic.com=ANTHROPIC_API_KEY={name}.", name=name)),
            tr("Keep it as {name}", name=name)):
        return False

    def kept(result, error):
        status, out, err = outcome(result, error)
        text = tr("{name} kept: a start uses it with --api-key api.anthropic.com=ANTHROPIC_API_KEY={name}.",
                  name=name) if status == 0 else tr("The API key was not kept: {error}", error=said(out, err))
        if message is not None:
            message.setText(where(host, text))
        elif status != 0:
            warn(parent, tr("Claude setup token"), where(host, text))
    background(lambda: sai.host_run(host, "secrets", "set", name, timeout=90, input=value + "\n"),
               owner=parent, timeout=120, work=True, done=kept)
    return True


def replace_text(host, kept):
    """The question before a setup token KEPT on HOST (its describe) is replaced."""
    return where(host, tr("A setup token is kept on {host} already ({fingerprint}): replace it? Sessions that use it "
                          "take the new one only when it is given to them.", host=printable(host),
                          fingerprint=printable(str(kept.get("fingerprint") or "?"))))


def make_token(parent, sai, host, then=None, message=None, kept=None, asked=False):
    """`sandbox-ai login claude --setup-token --make` on HOST in a terminal tab of the app (its sign-in is there; the
    token claude setup-token prints is kept by it), then THEN(fingerprint) once one is kept - else said. True when
    the tab runs. KEPT (the describe of one kept there): it replaces that one - asked first, unless ASKED already
    (keep_token's question before its dialog)."""
    if kept and not asked and not ask_first(parent, "setup-token-replace", tr("Claude setup token"),
                                            replace_text(host, kept), tr("Replace")):
        return False
    from . import update_offer
    argv = sai.command("login", "claude", "--setup-token", "--make") if host in (None, LOCAL) else \
        sai.host_terminal(host, "login", "claude", "--setup-token", "--make")
    window = update_offer.window_of(parent)

    def ended(_status):
        def read(result, error):
            status, out, _err = outcome(result, error)
            try:
                found = json.loads(out).get("claude_setup_token") if status == 0 else None
            except (ValueError, RecursionError, AttributeError):
                found = None
            fingerprint = str(found.get("fingerprint") or "") if isinstance(found, dict) else ""
            if not FINGERPRINT.fullmatch(fingerprint):
                text = where(host, tr("No setup token was kept: the terminal tab \"Claude setup token\" says why."))
                message.setText(text) if message is not None else warn(parent, tr("Claude setup token"), text)
                return
            if then is not None:
                then(fingerprint)
            elif message is not None:
                message.setText(where(host, tr("Claude setup token kept: {fingerprint}. A session uses it with Login… "
                                               "on its row or its terminal tab.", fingerprint=fingerprint)))
        background(sai.host_run, host, "login", "--status", "--json", owner=parent, timeout=90, done=read)
    if window is None or not window.in_terminal(argv, tr("Claude setup token"), ended=ended):
        warn(parent, tr("Claude setup token"), tr("No terminal tab could be opened for claude setup-token."))
        return False
    return True


def ensure_token(parent, sai, host, then, known=False):
    """THEN(fingerprint) once a Claude setup token is kept on HOST: at once when one is, else asked for and kept first
    (KNOWN: none is kept there, said by what was read; else `login --status --json` is read first)."""
    if known:
        return keep_token(parent, sai, host, then=then, kept=None)

    def read(result, error):
        status, out, _err = outcome(result, error)
        try:
            found = json.loads(out).get("claude_setup_token") if status == 0 else None
        except (ValueError, RecursionError, AttributeError):
            found = None
        if isinstance(found, dict) and FINGERPRINT.fullmatch(str(found.get("fingerprint") or "")):
            then(found["fingerprint"])
        else:
            keep_token(parent, sai, host, then=then, kept=None)
    background(sai.host_run, host, "login", "--status", "--json", owner=parent, timeout=90, done=read)
    return True


# -- Login…: chosen, shown, asked, given --

def entry(page, instance):
    """The right-click entry "Login…" of a Claude start (its row, its terminal tab), greyed with why while it can
    take none; None for any other start."""
    if not applies(instance):
        return None
    why = why_not(instance, page)
    return (tr("Login…"), why is None, why, lambda: switch(page, page.sai, instance))


def switch(page, sai, instance):
    """Login… of INSTANCE: its sessions' logins read on its host first (what it uses now, what it may get)."""
    host, name = getattr(instance, "host", LOCAL) or LOCAL, str(instance.name)
    running = getattr(instance, "state", "") == "running"
    background(lambda: sai.session_logins(host), owner=page, timeout=150,
               done=lambda result, error: chosen(page, sai, host, name, running, result, error))


def chosen(page, sai, host, name, running, result, error):
    data = result if error is None and isinstance(result, dict) else {}
    rows = [row for row in data.get("sessions") or [] if isinstance(row, dict)]
    token = data.get("claude_setup_token") if isinstance(data.get("claude_setup_token"), dict) else None
    row = next((row for row in rows if row.get("name") == name and row.get("agent") == AGENT), None)
    if row is not None and row.get("state") in ("running", "stopped"):
        running = row["state"] == "running"  # (as it is now: resumed by Login…'s own fix since the row was read)
    current = uses_text(row, token) if row is not None else tr("Which login it uses now could not be read.")
    dialog = LoginSwitchDialog(page, name, host, current, choices(rows, name, data.get("central") or {}, token,
                                                                     (data.get("named") if isinstance(data.get("named"), dict)
                                                                      else {}).get(AGENT) or ()),
                               running)
    if exec_dropped(dialog) != QDialog.DialogCode.Accepted:
        return
    key, restart = dialog.chosen(), running and dialog.restart.isChecked()
    if key == "token" and token is None and error is None:  # (none kept there: asked for and kept first)
        keep_token(page, sai, host, then=lambda _fp: preview(page, sai, host, name, key, restart, True), kept=None)
        return
    preview(page, sai, host, name, key, restart, False)


def preview(page, sai, host, name, key, restart, kept_now):
    words = ["login", "give", name, AGENT, *words_of(key)]
    background(sai.host_run, host, *words, "--dry-run", "--json", owner=page, timeout=120,
               done=lambda result, error: shown(page, sai, host, name, key, restart, kept_now, result, error))


def shown(page, sai, host, name, key, restart, kept_now, result, error):
    title = tr("Login of {name}", name=printable(name))
    status, out, err = outcome(result, error)
    try:
        found = json.loads(out) if status == 0 else None
    except (ValueError, RecursionError):
        found = None
    if not isinstance(found, dict):
        if key == "token" and NONE_KEPT in (err or out or "") and not kept_now:
            keep_token(page, sai, host, then=lambda _fp: preview(page, sai, host, name, key, restart, True), kept=None)
            return
        warn(page, title, where(host, sai.too_old_text(host, result, "login give") or tr(
            "Not given to {run}: {error}", run=printable(name), error=said(out, err))))
        return
    if found.get("same"):
        from .short_notices import short_notice
        short_notice(page, title, where(host, tr("{run} has this login already: nothing to give.",
                                                 run=printable(name))))
        return
    login = found.get("login") if isinstance(found.get("login"), dict) else {}
    from .credentials_page import login_lines
    lines = [tr("Give {source} ({agent}) to {run}? Its agent works as that account from now on.",
                source=printable(str(found.get("source") or "")), agent=AGENT, run=printable(name)), "",
             *login_lines(login), ""]
    current = found.get("current") if isinstance(found.get("current"), dict) else {}
    if current.get("fingerprint"):
        lines.append(tr("It replaces what it uses now ({fingerprint}).",
                        fingerprint=printable(str(current["fingerprint"]))))
    from .session_logins_view import shadow_text, shadows_of
    if shadows_of(found):  # (what wins over its login file: named before it is given)
        lines.append(shadow_text(found))
    if found.get("stopped"):
        lines.append(tr("{name} is stopped: it takes it at its next start.", name=printable(name)))
    elif restart and found.get("restart") and not found.get("reads_again"):
        lines.append(tr("Its agent is started again inside the sandbox: what it does right now ends, its "
                        "conversation continues."))
    if not ask_first(page, "login-give", title, where(host, "\n".join(lines)), tr("Give")):
        return
    fingerprint = str(login.get("fingerprint") or "")
    if not FINGERPRINT.fullmatch(fingerprint):
        warn(page, title, where(host, tr("Not given to {run}: {error}", run=printable(name),
                                         error=tr("the login shown has no fingerprint"))))
        return
    send(page, sai, host, name, key, fingerprint, restart)


def send(page, sai, host, name, key, fingerprint, restart, asked=False):
    """The give with the fingerprint shown (`--yes --expect`), its agent started again where chosen (`--restart`).
    That restart never goes out to a start a canary paused without the canary's own question: one last listed so is
    asked first (canary_pause.instead), then given; sandbox-ai's refusal for a canary's pause is the canary's question
    in the warning's place (widgets.warn: canary_pause.at_once) - on yes resumed there, then given once more."""
    from . import canary_pause
    if restart and not asked and canary_pause.instead(
            page, sai, host, name, lambda: send(page, sai, host, name, key, fingerprint, restart, asked=True)):
        return

    def again():
        send(page, sai, host, name, key, fingerprint, restart, asked=True)
    background(sai.host_run, host, "login", "give", name, AGENT, *words_of(key), "--yes", f"--expect={fingerprint}",
               *(["--restart"] if restart else []), "--json", owner=page, work=True, timeout=300,
               done=lambda result_, error_: given(page, sai, host, name, result_, error_, again))


def not_given(page, sai, host, name, answer, title, agent=AGENT):
    """A give that gave nothing (ANSWER: `login give --json`): when what wins over the session's login file is why (its
    login file has the login already), that taken out right here after a question (`login give NAME --unshadow`, its
    agent started again); else what it said."""
    from .session_logins_view import shadow_names, shadow_text, shadows_of
    from .short_notices import short_notice
    notes = " ".join(printable(str(note)) for note in answer.get("notes") or [] if isinstance(note, str))
    if not shadows_of(answer):
        short_notice(page, title, where(host, " ".join([tr("{run}: nothing was given.", run=printable(name)), notes])))
        return
    shown = "" if host == LOCAL else " " + tr("on {host}", host=printable(host))
    if not ask_first(page, "login-unshadow", tr("Remove the token"), where(host, "\n".join([
            shadow_text(answer), "", tr("Take {what} out of the HOME of {name}{where} and start its agent again? The "
                                        "rest of the file stays; it then uses its login file.",
                                        what=shadow_names(answer), name=printable(name), where=shown)])),
            tr("Remove")):
        return

    def done(result, error):
        if error is not None:
            warn(page, title, where(host, tr("Not taken out: {error}", error=printable_text(str(error))[:300])))
            return
        short_notice(page, title, where(host, tr("Taken out of the HOME of {name}.", name=printable(name))))
    background(lambda: sai.unshadow_session_login(host, name, agent), owner=page, work=True, timeout=240, done=done)


RESTART_WORDS = re.compile(r"sandbox-ai resume \S+ --restart --auth-setup-token")


def given(page, sai, host, name, result, error, again=None):
    title = tr("Login of {name}", name=printable(name))
    status, out, err = outcome(result, error)
    try:
        answer = json.loads(out) if status == 0 else None
    except (ValueError, RecursionError):
        answer = None
    if not isinstance(answer, dict):
        if RESTART_WORDS.search(err or out or ""):  # (it cannot take the token while it runs: the restart question)
            from . import restart_question
            restart_question.offer_restart(page, sai, host, name, ["resume", name, "--restart", "--auth-setup-token"],
                                           why=said(out, err), title=title)
            return
        warn(page, title, where(host, sai.too_old_text(host, result, "login give") or tr(
            "Not given to {run}: {error}", run=printable(name), error=said(out, err))), unlock=again,
             unlock_host=host)  # (a canary's pause, a locked store: its fix, then the give once more)
        return
    if answer.get("given") is False:  # (never "has the login now" when nothing was given - session l4mp3)
        not_given(page, sai, host, name, answer, title)
        return
    if answer.get("restart_needed") and not answer.get("restarted"):
        # (Claude Code takes this login only when it starts: its agent started again inside the sandbox, asked)
        if ask_first(page, "agent-restart", title, where(host, tr(
                "{name} takes the new login when its agent starts: start it again inside the sandbox now? What it "
                "does right now ends, its conversation continues.", name=printable(name))), tr("Restart the agent")):
            def restart_agent():
                background(lambda: sai.host_agent_restart(host, name), owner=page, work=True, timeout=300,
                           done=restarted)

            def restarted(_result, failure):
                if failure is not None:  # (a canary's pause since: its question, on yes the agent's restart again)
                    warn(page, title, where(host, printable_text(str(failure))[:500]), unlock=restart_agent,
                         unlock_host=host)
            restart_agent()
        return
    from .short_notices import short_notice  # (it goes by itself: nothing to close when it worked)
    text = tr("{name} is stopped: it takes it at its next start.", name=printable(name)) if answer.get("saved") else \
        tr("{run} has the {agent} login now.", run=printable(name), agent=AGENT) + (
            " " + tr("Its agent was started again.") if answer.get("restarted") else "")
    short_notice(page, title, where(host, text))
