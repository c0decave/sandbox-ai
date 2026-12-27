"""The fix of an SSH failure on a host, right where it is met (direct-fix audit 5 F8-F10; user 2026-12-25: "Wir wollen
immer direkt aus der App eine Lösung haben!"): never ssh's raw text with a command to copy.

- A changed host key: one question with the key known for the host and the one it shows now, and that this can be an
  attack - "Trust the new key" (for that host only, in sandbox-ai's own known_hosts; yours is never written) or Cancel
  (the default). The key trusted is exactly the one shown (backend.host_key_trust refuses another).
- A key the host refuses: a key with a passphrase the ssh-agent does not hold is unlocked with its passphrase (ssh-add);
  else the key is set up there with the user's password on that host (as ssh-copy-id does). Each asked hidden, used
  once, never kept or logged.
- No sandbox-ai on the host: "Install sandbox-ai on HOST" from this machine's copy (hosts install --from-here; sudo
  that wants a password: in a terminal tab of the app).

Then what failed runs again (THEN). at_once(parent, text, then, ran_on) is the hook of widgets.inform: a warning whose
text is such a failure (backend.ssh_said: what host_run and host_test said; or ssh's or sandbox-ai's own words for it)
is the fix's question in its place, as a locked store is the password's question (widgets.unlock_at_once)."""
from __future__ import annotations

import functools
import re
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QPushButton

from . import applog, backend
from .files import printable, printable_text
from .i18n import tr

LOCAL = "local"
# A fix that was done just now and failed the same way again is not asked again (a loop of questions): the warning is
# shown instead.
AGAIN_WITHIN = 30
FIXED_AT = {}
# sandbox-ai's own words for these failures (hosts.ssh_failure, in the CLI's JSON: hosts test, hosts list) - the host
# named in them - and ssh's own (the host the command ran on).
SAID = ((re.compile(r"the SSH host key of ([A-Za-z0-9][A-Za-z0-9_.-]{0,63}) changed"), "host-key-changed"),
        (re.compile(r"(?:^|[\s:(])([A-Za-z0-9][A-Za-z0-9_.-]{0,63}) refused the SSH key \(Permission denied"),
         "key-refused"),
        (re.compile(r"sandbox-ai is not installed on ([A-Za-z0-9][A-Za-z0-9_.-]{0,63})"), "not-installed"),
        (re.compile(r"no sandbox-ai there \(install it: sandbox-ai hosts install ([A-Za-z0-9][A-Za-z0-9_.-]{0,63})\)"),
         "not-installed"))
RAW = ((re.compile(r"REMOTE HOST IDENTIFICATION HAS CHANGED|Host key for \S+ has changed"), "host-key-changed"),
       (re.compile(r"Permission denied \((?:publickey|password|keyboard-interactive)[a-z,@.-]*\)"), "key-refused"),
       # A host that does not answer at all (audit r4 P13: "… and the host reachable?" with nothing to press): ssh's
       # own words for it, or sandbox-ai's hint after any other SSH failure (hosts.SSH_HINT) - the two above first.
       (re.compile(r"ssh: connect to host \S+ port \d+: |ssh: Could not resolve hostname |"
                   r"\(SSH: is the key in ~/\.ssh/authorized_keys there, and the host reachable\?\)"), "unreachable"))
PROBLEMS = ("host-key-changed", "key-refused", "not-installed", "unreachable")


def alive(widget):
    if widget is None:
        return False
    try:
        widget.objectName()
    except RuntimeError:
        return False
    return True


def problem_of(text, ran_on=None):
    """(host, problem) when TEXT says a host's SSH failure that has a fix from here, else None. RAN_ON: the host the
    command ran on (ssh's own words name none)."""
    said = str(text or "")
    found = backend.ssh_said(said)
    if found:
        return found
    for pattern, problem in SAID:
        match = pattern.search(said)
        if match and match[1] != LOCAL:
            return match[1], problem
    if ran_on not in (None, "", LOCAL):
        for pattern, problem in RAW:
            if pattern.search(said):
                return ran_on, problem
    return None


def host_of_argv(sai, argv):
    """The host of sandbox-ai's list whose ssh command line ARGV is (hosts.ssh_base: ssh ... -p PORT ... -- USER@HOST
    LINE), or None."""
    argv = [str(word) for word in argv or ()]
    if argv[:1] != ["ssh"] or "--" not in argv[:-1]:
        return None
    at = argv.index("--")
    target = argv[at + 1]
    port = next((argv[i + 1] for i in range(1, at - 1) if argv[i] == "-p"), "22")
    try:
        entries = sai.host_entries()
    except Exception as _exc:  # noqa: BLE001 - the list is not read: no host known
        applog.swallowed("ssh_offer", "host_of_argv: the hosts are not read", _exc)
        return None
    for entry in entries:
        if isinstance(entry, dict) and entry.get("kind") != LOCAL and entry.get("name") not in (None, LOCAL) and \
                entry.get("ssh") == target and str(entry.get("port") or 22) == port:
            return entry["name"]
    return None


def tab_problem(sai, host, status, tail):
    """(host, problem) when a terminal tab's command on HOST ended with STATUS as ssh itself or the remote shell
    ends (255; 126, 127) and its last words (TAIL) are an SSH failure with a fix from here (hosts.ssh_failure, as
    for every other command: SandboxAI.ssh_clean), else None. Another status is the command's own: an agent's ssh
    inside a sandbox that was refused is no problem of the host."""
    if host in (None, "", LOCAL) or status not in (126, 127, 255):
        return None
    clean = getattr(sai, "ssh_clean", None)
    if callable(clean):
        try:
            found = backend.ssh_said(clean(host, (status, "", str(tail or "")))[2])
        except Exception as _exc:  # noqa: BLE001 - read by its own words then
            applog.swallowed("ssh_offer", "tab_problem: ssh_clean", _exc)
            found = None
        if found:
            return found
    return problem_of(tail, ran_on=host) if status == 255 else None


def tab_ended(parent, sai, argv, status, tail, again, host=None):
    """A terminal tab that ran ARGV ended with STATUS, its last words TAIL: when that is a host's SSH failure with a
    fix (tab_problem; HOST, else the host ARGV's ssh goes to), the fix is offered and AGAIN (the tab's command once
    more) runs after it - True. False: nothing to fix here (or fixed just now and failing again)."""
    if not status or sai is None or not callable(getattr(sai, "host_key_review", None)):
        return False
    host = host or host_of_argv(sai, argv)
    found = tab_problem(sai, host, status, tail)
    if found is None or fixed_recently(*found):
        return False
    applog.log("INFO", "ssh_offer", f"{found[0]}: {found[1]} met in a terminal tab: its fix is offered")
    offer(parent if alive(parent) else None, sai, found[0], found[1], again)
    return True


def named(sai, host):
    """The name in sandbox-ai's list of HOST - such a name, or where one of them is reached (user@host[:port]: what
    the app's own ssh names, remote.diagnose) - or None: no host of the list."""
    host = str(host or "")
    if callable(getattr(sai, "remote_hosts", None)) and host in sai.remote_hosts():
        return host
    for entry in sai.host_entries() if callable(getattr(sai, "host_entries", None)) else ():
        if isinstance(entry, dict) and entry.get("kind") == "ssh" and entry.get("ssh") and host in (
                entry.get("name"), entry["ssh"], f"{entry['ssh']}:{entry.get('port') or 22}"):
            return entry.get("name")
    return None


def said_in(widget, text):
    """problem_of(TEXT) for a label of the page WIDGET is on: ssh's own words (which name no host) are about the
    host that page works on."""
    found = problem_of(text)
    if found is None and any(pattern.search(str(text or "")) for pattern, _problem in RAW):
        from . import unlock_offer
        found = problem_of(text, unlock_offer.host_of(widget))
    return found


def fix_label(host, problem):
    """The fix of PROBLEM on HOST as a button's words."""
    return {"host-key-changed": tr("Trust the new key") + "…",
            "key-refused": tr("Fix the SSH login to {host}…", host=printable(host)),
            "not-installed": tr("Install sandbox-ai on {host}", host=printable(host)),
            "unreachable": tr("Reach {host} again…", host=printable(host))}[problem]


class FixButton(QPushButton):
    """The fix of a host's SSH failure beside a page's notice that says it (widgets.NoticeLabel): show_for(HOST,
    PROBLEM) shows it (None hides it); pressed, the fix's question comes up (offer) and THEN runs after it (the page's
    read again)."""

    def __init__(self, page, then=None, parent=None):
        super().__init__(parent)
        self.page, self.then, self.target, self.problem = page, then, None, None
        self.setObjectName("ssh_fix_button")
        self.hide()
        self.clicked.connect(lambda *_: self.fix_now())

    def show_for(self, host, problem=None):
        self.target, self.problem = host, problem
        if host and problem:
            self.setText(fix_label(host, problem))
        self.setVisible(bool(host and problem))
        return bool(host and problem)

    def fix_now(self):
        from . import unlock_offer
        sai = unlock_offer.sai_of(self.page)
        if sai is None or not self.target or not callable(getattr(sai, "host_key_review", None)):
            return
        try:
            name = named(sai, self.target)
        except Exception as _exc:  # noqa: BLE001 - the list is not read: nothing to fix with
            applog.swallowed("ssh_offer", "FixButton: the hosts are not read", _exc)
            name = None
        if name is not None:
            offer(self.page, sai, name, self.problem, self.then)


def host_fix(widget, host, problem, again=None):
    """What a click does on a control that cannot act because HOST's SSH login fails with PROBLEM (a changed host
    key, a refused key, no sandbox-ai there): the fix's own question (offer), then AGAIN() - default: the control's
    own click once it can (update_offer.click_again). widgets.set_enabled's FIX; a menu entry's."""
    if not host or host == LOCAL or problem not in PROBLEMS:
        return None

    def then():
        if again is not None:
            again()
        else:
            from . import update_offer
            update_offer.click_again(widget)

    def fix():
        from . import unlock_offer
        sai = unlock_offer.sai_of(widget)
        if sai is None or not callable(getattr(sai, "host_key_review", None)):
            return
        try:
            name = named(sai, host)
        except Exception as _exc:  # noqa: BLE001 - the list is not read: nothing to fix with
            applog.swallowed("ssh_offer", "host_fix: the hosts are not read", _exc)
            name = None
        if name is not None:
            offer(widget if alive(widget) else None, sai, name, problem, then)
    return fix


def click_fix(widget, why, again=None):
    """host_fix for the failure WHY names (problem_of: the app's own words for it, which name the host), or None."""
    found = problem_of(why)
    return host_fix(widget, found[0], found[1], again) if found else None


def fixed_recently(host, problem):
    return time.monotonic() - FIXED_AT.get((host, problem), -AGAIN_WITHIN - 1) < AGAIN_WITHIN


def at_once(parent, text, then=None, ran_on=None):
    """A warning whose TEXT is an SSH failure with a fix (problem_of) is that fix's question instead: asked right
    after (offer), THEN once it is fixed. True when it is; False: the warning is shown (no such failure, no SandboxAI
    to fix it with, or fixed just now and failing again)."""
    from . import unlock_offer
    found = problem_of(text, ran_on or unlock_offer.host_of(parent))
    if found is None or fixed_recently(*found):
        return False
    sai = unlock_offer.sai_of(parent)
    if sai is None or not callable(getattr(sai, "host_key_review", None)):
        return False
    try:
        name = named(sai, found[0])
    except Exception as _exc:  # noqa: BLE001 - the list is not read: the warning is shown
        applog.swallowed("ssh_offer", "at_once: the hosts are not read", _exc)
        return False
    if name is None or fixed_recently(name, found[1]):  # (words that name no host of the list: nothing to fix there)
        return False
    found = (name, found[1])
    applog.log("INFO", "ssh_offer", f"{found[0]}: {found[1]}: its fix is offered")
    QTimer.singleShot(0, lambda: offer(parent if alive(parent) else None, sai, *found, then))
    return True


def box_button(box, parent, text, then=None, ran_on=None):
    """When TEXT (a warning's, shown as a box: its fix was not asked in its place - done a moment ago and failing
    again, or a box that waits) is a host's SSH failure with a fix from here: that fix's button in BOX (fix_label),
    then THEN (what failed). The button, or None. (Audit r6 F10: such a box had OK only.)"""
    from PySide6.QtWidgets import QMessageBox
    from . import unlock_offer
    found, sai = problem_of(text, ran_on or unlock_offer.host_of(parent)), unlock_offer.sai_of(parent)
    if found is None or sai is None or not callable(getattr(sai, "host_key_review", None)):
        return None
    try:
        name = named(sai, found[0])
    except Exception as _exc:  # noqa: BLE001 - the list is not read: the box as it is
        applog.swallowed("ssh_offer", "box_button: the hosts are not read", _exc)
        return None
    if name is None:
        return None
    button = box.addButton(fix_label(name, found[1]), QMessageBox.ButtonRole.AcceptRole)
    button.setObjectName("ssh_fix_button")
    button.clicked.connect(lambda *_: offer(parent if alive(parent) else None, sai, name, found[1], then))
    return button


def finished(parent, host, problem, then, words):
    """The fix of PROBLEM on HOST is done: THEN (what failed, once), else WORDS said."""
    from .short_notices import short_notice
    FIXED_AT[(host, problem)] = time.monotonic()
    if then is not None and (parent is None or alive(parent)):
        then()
    else:
        short_notice(parent if alive(parent) else None, title(host, problem), words)


def failed(parent, host, problem, error):
    from . import widgets
    widgets.warn(parent if alive(parent) else None, title(host, problem), printable_text(str(error))[:600],
                 modal=False)


def title(host, problem):
    return {"host-key-changed": tr("Host key of {host} changed", host=printable(host)),
            "key-refused": tr("SSH key for {host}", host=printable(host)),
            "not-installed": tr("Install sandbox-ai on {host}", host=printable(host)),
            "unreachable": tr("{host} does not answer", host=printable(host))}.get(problem, printable(host))


def offer(parent, sai, host, problem, then=None):
    """Offer the fix of PROBLEM (hosts.ssh_failure's) on HOST and run THEN once it is done. Returns at once."""
    {"host-key-changed": review_key, "key-refused": key_login, "not-installed": install,
     "unreachable": reach}[problem](parent, sai, host, then)


# -- a host that does not answer --

def show_host(parent, host):
    """The Hosts page with HOST selected (its page's own show_host_on_page, else the app's window)."""
    widget = parent
    while widget is not None and alive(widget):
        shown = getattr(widget, "show_host_on_page", None)
        if callable(shown):
            shown(host)
            return True
        widget = widget.parentWidget()
    from .update_offer import window_of
    window = window_of(parent)
    if not callable(getattr(window, "show_page", None)):
        return False
    window.show_page("hosts")
    page = getattr(window, "hosts", None)
    if callable(getattr(page, "select_host", None)):
        page.select_host(host)
    return True


def reach(parent, sai, host, then=None):
    """HOST did not answer over SSH (connection refused, timed out, its name not found): it is tested again now
    (hosts test, in the background) - answers it, THEN runs at once; else one question with what ssh said and where
    it is reached: Try again (after the host, the network or a VPN is back), or the Hosts page with the host selected
    (its address, port and key change there: Remove, Add host…)."""
    from . import widgets

    def tested(result, error):
        said = str(error) if error is not None else str((result or {}).get("error") or "") \
            if isinstance(result, dict) else "?"
        found = problem_of(said, ran_on=host)
        if error is None and isinstance(result, dict) and not result.get("error"):
            finished(parent, host, "unreachable", then, tr("{host} answers again.", host=printable(host)))
            return
        if found is not None and found[1] != "unreachable":  # (it answers, with another failure: that one's fix)
            offer(parent, sai, host, found[1], then)
            return
        try:
            entry = next((e for e in sai.host_entries() if isinstance(e, dict) and e.get("name") == host), {})
        except Exception as _exc:  # noqa: BLE001 - said without its address
            applog.swallowed("ssh_offer", "reach: the hosts are not read", _exc)
            entry = {}
        where = f"{entry.get('ssh')}" + (f", port {entry.get('port')}" if entry.get("port") not in (None, 22) else "") \
            if entry.get("ssh") else ""
        text = tr("{host} does not answer over SSH: {said}", host=printable(host),
                  said=printable_text(said)[:600]) + ("\n\n" + tr("It is reached at {address}.",
                                                                   address=printable(where)) if where else "")
        answer = widgets.choose(parent if alive(parent) else None, title(host, "unreachable"), text,
                                [("again", tr("Try again")), ("hosts", tr("Open the Hosts page"))], cancel=tr("Cancel"))
        if answer == "again":
            reach(parent, sai, host, then)
        elif answer == "hosts":
            show_host(parent if alive(parent) else None, host)
    widgets.background(sai.host_test, host, timeout=180, done=tested)


# -- a changed host key --

def key_lines(keys):
    return "\n".join(f"  {printable(key.get('type') or '?')} {printable(key.get('fingerprint') or '?')}"
                     for key in keys) or "  " + tr("none")


def review_key(parent, sai, host, then=None):
    """Read what HOST shows now (in the background), then ask with both keys; trust it on a yes."""
    from . import widgets

    def read(review, error):
        if error is not None:
            failed(parent, host, "host-key-changed", error)
            return
        if review.get("known"):  # (trusted meanwhile: nothing to decide)
            finished(parent, host, "host-key-changed", then, tr("The host key of {host} is trusted.",
                                                                 host=printable(host)))
            return
        text = tr("The host key of {host} changed. This can be an attack: someone between this machine and {host}. "
                  "Trust the new key only if you know why it changed (the host was set up anew, a new machine).",
                  host=printable(host)) + "\n\n" + tr("Known until now:") + "\n" + key_lines(review.get("old") or []) \
            + "\n" + tr("Shown now:") + "\n" + key_lines(review.get("new") or [])
        answer = widgets.choose(parent if alive(parent) else None, title(host, "host-key-changed"), text,
                                [("trust", tr("Trust the new key"))], cancel=tr("Cancel"), destructive=("trust",))
        if answer != "trust":
            applog.log("INFO", "ssh_offer", f"{host}: the changed host key was not trusted")
            return
        seen = [key.get("fingerprint") for key in review.get("new") or []]
        widgets.background(sai.host_key_trust, host, seen, work=True, timeout=120,
                           done=lambda result, failure: failed(parent, host, "host-key-changed", failure)
                           if failure is not None else finished(parent, host, "host-key-changed", then, tr(
                               "The new host key of {host} is trusted.", host=printable(host))))
    widgets.background(sai.host_key_review, host, timeout=120, done=read)


# -- a key the host refuses --

def key_login(parent, sai, host, then=None):
    """How this machine's key stands (in the background): a key with a passphrase the agent lacks is unlocked, else
    the key is set up on HOST with the password there."""
    from . import widgets

    def state(found, error):
        if error is not None:
            failed(parent, host, "key-refused", error)
            return
        key = found.get("identity")
        if found.get("locked"):
            unlock_key(parent, sai, host, key, then)
        elif key and found.get("public"):
            install_key(parent, sai, host, key, then)
        elif key is None:  # (no key at all: one is made, then set up there - the same one question)
            install_key(parent, sai, host, None, then)
        else:
            failed(parent, host, "key-refused", tr("The public part of the SSH key {file} cannot be read (no {file}.pub, "
                                                   "and the key has a passphrase).", file=printable(str(key))))
    widgets.background(sai.host_key_state, host, timeout=60, done=state)


def unlock_key(parent, sai, host, key, then=None, note=""):
    from . import widgets
    over = parent if alive(parent) else None
    text = tr("{host} needs the SSH key {file}, which is locked with a passphrase. Passphrase of {file}:",
              host=printable(host), file=printable(str(key)))
    passphrase = widgets.ask_password(over, tr("Unlock the SSH key"), widgets.error_first(note, text), tr("Unlock"))
    if not passphrase:
        return

    def done(result, error):
        if error is None:
            finished(parent, host, "key-refused", then, tr("The SSH key is unlocked."))
        elif "passphrase" in str(error):
            unlock_key(parent, sai, host, key, then, tr("Wrong passphrase."))
        else:
            failed(parent, host, "key-refused", error)
    # (the passphrase is held by the partial alone until the call has reported; what= keeps it out of the log)
    widgets.background(functools.partial(sai.host_key_unlock, key, passphrase), done=done, work=True, timeout=90,
                       what=f"ssh-add {key} (its passphrase)")


def install_key(parent, sai, host, key, then=None, note=""):
    from . import widgets
    over = parent if alive(parent) else None
    text = tr("{host} does not take this machine's SSH key {file}. To set it up there, type your password on {host} "
              "once (used for this login only, never kept):", host=printable(host), file=printable(str(key))) \
        if key else tr("{host} refused the SSH login, and this machine has no SSH key yet. To make one "
                       "(~/.ssh/id_ed25519) and set it up there, type your password on {host} once (used for this "
                       "login only, never kept):", host=printable(host))
    password = widgets.ask_password(over, tr("Set up the key on {host}", host=printable(host)),
                                    f"{note}\n\n{text}" if note else text, tr("Set up the key"))
    if not password:
        return

    def done(result, error):
        if error is None:
            finished(parent, host, "key-refused", then, tr("The key is set up on {host}.",
                                                           host=printable(host)))
        elif "wrong password" in str(error):
            install_key(parent, sai, host, key, then, tr("Wrong password."))
        else:
            failed(parent, host, "key-refused", error)
    install = functools.partial(sai.host_key_install, host, password, **({} if key else {"create": True}))
    widgets.background(install, done=done, work=True, timeout=120,
                       what=f"{host}: the SSH key set up there (one login with the password)")


# -- no sandbox-ai on the host --

def install(parent, sai, host, then=None):
    """Ask once, then install sandbox-ai on HOST from this machine's copy (in the background; sudo that wants a
    password: in a terminal tab) and run THEN."""
    from . import widgets
    if not widgets.ask_first(parent if alive(parent) else None, "host-install", title(host, "not-installed"), tr(
            "sandbox-ai is not installed on {host}. Install it there from this machine's copy?", host=printable(host)),
            tr("Install")):
        return

    def done(result, error):
        if error is None and isinstance(result, dict) and result.get("needs_password"):
            window = parent.window() if alive(parent) else None
            in_terminal = getattr(window, "in_terminal", None)
            if callable(in_terminal):
                # (sudo there asks for its password in the tab; ended well, what failed runs again - R13)
                def ended(status):
                    if status == 0:
                        finished(parent, host, "not-installed", then, tr("sandbox-ai is installed on {host}.",
                                                                         host=printable(host)))
                    else:
                        failed(parent, host, "not-installed", tr("{host}: install", host=printable(host)) + ": "
                               + tr("exit status {status}", status=status))
                in_terminal(sai.host_install_terminal(host), tr("{host}: install", host=printable(host)),
                            embedded=True, ended=ended)
                return
        problem = error if error is not None else (result or {}).get("error") if isinstance(result, dict) else None
        if problem:
            failed(parent, host, "not-installed", problem)
            return
        finished(parent, host, "not-installed", then, tr("sandbox-ai is installed on {host}.",
                                                         host=printable(host)))
    widgets.background(sai.host_install, host, work=True, timeout=1000, done=done,
                       what=f"sandbox-ai installed on {host} from this machine's copy")
