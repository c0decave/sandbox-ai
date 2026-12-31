"""A shell OUTSIDE a sandbox: on the host where it runs, in the folder its process is in (user 2026-12-05: "start a
shell outside - on the host - as a window, but in the directory of the sandbox's process; docked and undocked").

From a terminal's right click (and its tab's menu): "Session HOST Shell". Where the sandbox's process is - the
current directory of the agent's tmux pane, read by `sandbox-ai shell -n NAME -- tmux display-message ...` (under the
agent's own rules, in the background) - is mapped to the folder of the host through the run's workspaces (`sandbox-ai
workspace list RUN --json`: /work is its first workspace's folder, /workspaces/NAME the others', and the sub folders
below them) and, on this machine, its --mount options. A directory that is no folder of a workspace (/root, /tmp) opens
the workspace's folder instead, and the window says so.

The shell is the user's own: $SHELL (or /bin/bash) in a pseudo-terminal here, `ssh -tt HOST` with a script that goes
to the folder and runs the login shell there for a start on another host. It is NOT sandboxed - it has all the rights
of the user - so its header says that in the theme's error colour, in the tab and in the window alike.

In the tab of its agent (user 2026-12-13: "Session Host Shell tab direkt IN dem tab oeffnen mit kleinem shell logo, man
klickt rauf und bekommt die shell, ansonsten normales agent window, es koennen mehrere shells aufgemacht werden, die
verbreitern dann irgendwann das tab, aber vorerst platzsparend arbeiten"): the tab of a session carries the small shell
logo (ShellStrip, in the holder of the tab's [x]: right of its name; user 2026-12-15: beside it a second one, in the
text colour, that opens `sandbox-ai shell` in the sandbox instead); a click on it opens the shell INSIDE that tab, in
place of the agent's window (the agent stays the default view: a click on the tab's title shows it again,
Ctrl+Shift+S goes round). Each further
shell adds one small numbered icon; a right click on one has its commands (close it, its own window, another shell).
Undocked it is a window of its own (the browser tabs' way: browser_tabs.py) and docking it again returns it into its
agent's tab; "Open as a tab of its own" makes it a tab of the Terminals page, as it was before. Its header's button, a
double click on the header or on its tab, and the right click undock it or dock it again; closing it ends the shell."""
from __future__ import annotations

import contextlib
import os
import posixpath
import re
import shlex
import sys
import types

from PySide6.QtCore import QEvent, QObject, QRectF, QSize, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QTabBar, QToolButton, QVBoxLayout, QWidget
from shiboken6 import isValid

from . import applog, browser_tabs, button_icons, shell_menu, terminal_panes, theme
from .files import printable, printable_text
from .i18n import tr
from .widgets import (TAB_CLOSE_SIZE, ask_first, background, context_menu, exec_dropped, plain_label, safe_tooltip,
                      set_tab_button, tab_close_button)

LOCAL = "local"  # this machine, as sandbox-ai hosts names it
PANE_SECONDS = 30  # the read of the sandbox process's folder: a paused sandbox answers later than that
PATH_LIMIT = 4096
PANE_LIMIT = 64 << 10  # bytes of what the read of the folder may print: the agent chooses them (its tmux may be any program)
CLOSE_MS = 2000  # after a shell that ended well: its tab or window goes (without a countdown: terminal.close_seconds)
DIRECTORY_FORMAT = "#{pane_current_path}"
# The tmux session of the agent's window, and of an agent beside it (agents_live.TMUX_SESSION).
AGENT_PANE = "sandbox:agent"
COMPANION_PANE = "=agent-{agent}:"
SWITCH_KEY = "Ctrl+Shift+S"  # the page's: the tab's agent and its host shells, one after the other
INSIDE_MAX = 9  # host shells open in one tab (the icon's digit)
BUTTON_WIDTH, BUTTON_ICON = 17, 14  # px of a small button on a tab, and of its drawing: the tab's height stays
AGENT = re.compile(r"[a-z][a-z0-9]{0,31}")
START_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


# -- where the sandbox's process is, on the host --

def pane_words(name, agent=None):
    """The words after `sandbox-ai` that print the folder the sandbox process of the start NAME is in: its agent's tmux
    window (AGENT: the tmux session of the agent beside it) asked by the shell relay, under the agent's own rules."""
    if not isinstance(name, str) or not START_NAME.fullmatch(name):
        raise ValueError("not a start's name")
    if agent is not None and not AGENT.fullmatch(str(agent)):
        raise ValueError("not an agent's name")
    target = COMPANION_PANE.format(agent=agent) if agent else AGENT_PANE
    return ["shell", "-n", name, "--", "tmux", "display-message", "-p", "-t", target, DIRECTORY_FORMAT]


def read_directory(out):
    """The folder in the answer OUT of the pane's command (its first line): an absolute path of the sandbox, cleaned
    up (no .. or //), else None - the sandbox's process chooses these bytes, so nothing with a control character."""
    line = str(out or "").strip().split("\n", 1)[0].strip()
    if not line.startswith("/") or len(line) > PATH_LIMIT or any(ord(char) < 32 or ord(char) == 127 for char in line):
        return None
    return "/" + posixpath.normpath(line).lstrip("/")


def mounts_of_options(options):
    """[(host folder, path in the sandbox)] of the --mount SOURCE:DESTINATION:MODE options in OPTIONS (a start's
    words), a folder only (a mount of a file maps no folder); [] where there is none."""
    options, found = [str(word) for word in options or []], []
    for index, word in enumerate(options):
        value = options[index + 1] if word in ("--mount", "-m") and index + 1 < len(options) else \
            word.partition("=")[2] if word.startswith("--mount=") else None
        if not value or value.startswith("sshfs://"):
            continue
        parts = value.rsplit(":", 2)
        if len(parts) == 3 and parts[1].startswith("/") and parts[0].startswith(("/", "~")):
            found.append((os.path.expanduser(parts[0]), posixpath.normpath(parts[1])))
    return found


class Where:
    """Where the host shell opens: HOST_DIR (None: the home folder), the SANDBOX_DIR it stands for (None: not read), the
    ROOT it is below (the workspace's folder: what a folder that cannot be used falls back to) and WHY it is not the
    sandbox's own folder: None (it is), "unread", "outside", "gone", "none" (no workspace known)."""

    def __init__(self, host_dir=None, sandbox_dir=None, root=None, why=None):
        self.host_dir, self.sandbox_dir, self.root, self.why = host_dir, sandbox_dir, root, why

    def __repr__(self):
        return f"Where({self.host_dir!r}, {self.sandbox_dir!r}, {self.root!r}, {self.why!r})"

    def shown(self):
        """The folder as the title says it."""
        return self.host_dir or "~"

    def note(self):
        """One sentence under the title when the folder is not the sandbox's own, else where it was in the sandbox."""
        inside = printable(self.sandbox_dir) if self.sandbox_dir else ""
        if self.why is None:
            return tr("In the sandbox: {path}", path=inside)
        if self.why == "outside":
            return tr("The sandbox's process is in {path}, which is no folder of its workspaces: this is the "
                      "workspace's folder instead.", path=inside)
        if self.why == "gone":
            return tr("The sandbox's process is in {path}, whose folder is not here (any more): this is the "
                      "workspace's folder instead.", path=inside)
        if self.why == "unread":
            return tr("The sandbox's folder could not be read: this is the workspace's folder instead.")
        if self.why == "host":
            return tr("Your home folder on the host, outside every sandbox.")
        return tr("No workspace folder is known: this is your home folder.")


def locate(sandbox_dir, workspaces, mounts=(), isdir=None, real=None):
    """The Where of the sandbox's folder SANDBOX_DIR (None: not read) from WORKSPACES ([{"host", "sandbox", "mode",
    ...}] of `workspace list`) and MOUNTS ([(host folder, path in the sandbox)]): the longest of their sandbox paths
    that SANDBOX_DIR lies in, its host folder with what is below it. ISDIR and REAL (os.path.isdir and realpath, for
    this machine): a folder that is not there, or whose links lead out of the workspace, falls back to the workspace's
    folder (over SSH the script on the host does the same)."""
    pairs = [(str(entry.get("host")), posixpath.normpath(str(entry.get("sandbox"))))
             for entry in workspaces or [] if isinstance(entry, dict) and entry.get("kind", "dir") == "dir"
             and str(entry.get("host") or "").startswith("/") and str(entry.get("sandbox") or "").startswith("/")]
    pairs += [(host, inside) for host, inside in mounts or [] if str(host).startswith("/")]
    primary = next((host for host, inside in pairs if inside == "/work"), pairs[0][0] if pairs else None)
    if not pairs:
        return Where(None, sandbox_dir, None, "none")
    if sandbox_dir is None:
        return Where(primary, None, primary, "unread")
    best = None
    for host, inside in pairs:
        if (sandbox_dir == inside or sandbox_dir.startswith(inside.rstrip("/") + "/")) and \
                (best is None or len(inside) > len(best[1])):
            best = (host, inside)
    if best is None:
        return Where(primary, sandbox_dir, primary, "outside")
    host, inside = best
    folder = host if sandbox_dir == inside else posixpath.join(host, sandbox_dir[len(inside.rstrip("/")) + 1:])
    if isdir is not None and not isdir(folder):
        return Where(primary if host == primary else host, sandbox_dir, host, "gone")
    if real is not None and not within(real(folder), real(host)):
        return Where(host, sandbox_dir, host, "outside")
    return Where(folder, sandbox_dir, host, None)


def within(path, root):
    """Whether PATH is ROOT or below it."""
    return path == root or path.startswith(root.rstrip("/") + "/")


# -- the command line of the shell --

def local_argv(environ=None, isfile=os.path.isfile, access=os.access):
    """The shell of this machine: the user's $SHELL when it is an executable file, else /bin/bash, else /bin/sh."""
    environ = os.environ if environ is None else environ
    for shell in (environ.get("SHELL"), "/bin/bash", "/bin/sh"):
        if shell and os.path.isabs(shell) and isfile(shell) and access(shell, os.X_OK):
            return [shell]
    return ["/bin/sh"]


def remote_script(directory, root=None):
    """The POSIX shell script that goes to DIRECTORY on the host (the home folder when it is not there, or when its
    links lead out of ROOT, the folder it must stay below; ROOT is then where it falls back to) and runs the user's
    login shell there. Every value quoted for sh. The folder reached is compared as the real path (pwd -P) with the
    real path of ROOT: below a link (/home on /data, macOS's /tmp) the sub folders are the folders they should be."""
    fall = f"cd {shlex.quote(root)} 2>/dev/null || cd" if root else "cd"
    if directory is None:
        go = fall
    elif root:
        go = (f'r=$(cd {shlex.quote(root)} 2>/dev/null && pwd -P); cd {shlex.quote(directory)} 2>/dev/null && '
              f'[ -n "$r" ] && case "$(pwd -P)" in "$r"|"${{r%/}}"/*) :;; *) false;; esac || {{ {fall}; }}')
    else:
        go = f"cd {shlex.quote(directory)} 2>/dev/null || {fall}"
    return f'{go}; exec "${{SHELL:-/bin/sh}}" -l'


def remote_argv(hosts, host, where):
    """The ssh command line of a shell on HOST (a host of `sandbox-ai hosts`; HOSTS: sandbox-ai's hosts module) in the
    folder of WHERE: its own settings (key, port, known hosts), a terminal, and the script neutral to the login shell
    of the user there (neutral_command; an older sandbox-ai: /bin/sh -c '...')."""
    entry = hosts.load().get(host)
    if entry is None:
        raise ValueError(f"no host {printable(host)}")
    script = remote_script(where.host_dir, where.root)
    line = hosts.neutral_command(script) if callable(getattr(hosts, "neutral_command", None)) else \
        f"/bin/sh -c {shlex.quote(script)}"
    return [*hosts.ssh_base(entry, tty=True), line]


def host_name(host):
    """The name a host shell's titles begin with, so that the machine it runs on is told at once (user 2026-12-10):
    a host of sandbox-ai hosts by its name, this machine by its own host name."""
    if host and host != LOCAL:
        return printable(host)
    import socket
    try:
        return printable(socket.gethostname() or "localhost")
    except OSError:
        return "localhost"


def title_of(where, host=LOCAL):
    """The title of the tab and the window: the machine first, then what this is."""
    return tr("{host}: Host shell (not sandboxed): {path}", host=host_name(host), path=printable(where.shown()))


def tab_title(where, host=LOCAL):
    """The tab's short title: the machine and the folder's name."""
    return tr("{host}: Host shell: {name}", host=host_name(host),
              name=printable(posixpath.basename((where.host_dir or "~").rstrip("/")) or "/"))


def too_old_message(sai, host):
    """The sentence that says the sandbox-ai on HOST (a host of sandbox-ai hosts) is too old for `sandbox-ai shell`
    (0.1.97 or later; its kept status only, no SSH), or None: this machine, a host that is new enough, not known."""
    if host == LOCAL:
        return None
    older = None
    with contextlib.suppress(Exception):
        older = sai.module("hosts").older_than(host, (0, 1, 97))
    if not older:
        return None
    # (else its terminal tab would only show that host's usage line: invalid choice 'shell')
    return tr("The sandbox-ai on {host} is {version}: sandbox-ai shell needs 0.1.97 or later. Update it first "
              "(Hosts › Update sandbox-ai, or sandbox-ai hosts update {host}).", host=printable(host),
              version=printable(older))


# -- what the shell is, as the tab and the window know it --

class HostShell:
    """A shell on the host: WHERE it opened and the HOST it runs on (LOCAL or a host of sandbox-ai hosts). SANDBOXED
    (user 2026-12-15: the second button of the tab): it is `sandbox-ai shell NAME` instead - a shell in the start's
    sandbox, under the agent's rules - which sits in the tab, in a window and in a tab of its own just as a host
    shell does, but is no host shell: no warning colour, no folder of the host."""

    def __init__(self, host, where, name="", sandboxed=False):
        self.host, self.where, self.name, self.sandboxed = host, where, name, sandboxed
        self.number = 0  # among the shells of its agent's tab (the digit of its icon), once it is in one

    def title(self):
        if self.sandboxed:
            return tr("{host}: Shell in the sandbox (under the agent's rules): {name}", host=host_name(self.host),
                      name=printable(self.name))
        return title_of(self.where, self.host)

    def tab_text(self):
        """The title of its tab of its own."""
        if self.sandboxed:
            text = tr("shell: {name}", name=printable(self.name))
            return text if self.host == LOCAL else f"{printable(self.host)}: {text}"
        return tab_title(self.where, self.host)

    def note(self):
        """The sentence under its title in its header."""
        if self.sandboxed:
            return tr("In the sandbox of {name}, under the agent's rules: what sandbox-ai shell opens.",
                      name=printable(self.name))
        return self.where.note()

    def place(self):
        """Where it is, for the log."""
        return f"sandbox of {printable(self.name)}" if self.sandboxed else printable(self.where.shown())


def of(view):
    """The HostShell the terminal VIEW is one of, or None."""
    return getattr(view, "host_shell", None)


class Header(QFrame):
    """The strip above a host shell's terminal, in its tab and in its window: what it is (not sandboxed, in the error
    colour), where it is, and the button that undocks it or docks it again; a double click on it does the same, and its
    right click has the commands."""

    def __init__(self, view, owner):
        super().__init__(view)
        self.view, self.owner = view, owner
        self.setObjectName("hostShellHeader")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        column = QVBoxLayout(self)
        column.setContentsMargins(6, 2, 4, 2)
        column.setSpacing(0)
        row = QHBoxLayout()
        row.setSpacing(4)
        shell = view.host_shell
        self.title = plain_label(shell.title(), word_wrap=False, role=None if shell.sandboxed else "notice-error")
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.title.elides = True  # (tests/test_layout.py: a narrow window cuts its title on purpose)
        self.title.setToolTip(safe_tooltip(
            tr("This shell runs in the sandbox, under the agent's rules.") if shell.sandboxed else
            tr("This shell runs on the host, outside the sandbox: it has all your rights, and nothing of the "
               "sandbox's rules holds in it.")))
        row.addWidget(self.title, 1)
        self.button = QToolButton()
        self.button.setAutoRaise(True)
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # (the terminal keeps the keyboard)
        self.button.clicked.connect(lambda _checked=False: owner.toggle(view))
        row.addWidget(self.button)
        column.addLayout(row)
        self.note = plain_label(shell.note(), word_wrap=False, role="secondary")
        self.note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.note.elides = True
        self.note.setToolTip(safe_tooltip(shell.note()))
        column.addWidget(self.note)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)
        self.show_state()

    def show_state(self):
        """The button as it is now: it undocks a docked shell and docks an undocked one."""
        text = tr("Back into the tabs") if self.owner.frame_of(self.view) is not None else tr("Open in its own window")
        self.button.setText(text)
        self.button.setToolTip(safe_tooltip(text))
        self.button.setAccessibleName(text)

    def mouseDoubleClickEvent(self, event):  # noqa: N802 - Qt's name
        self.owner.toggle(self.view)
        event.accept()

    def menu(self, position):
        exec_dropped(context_menu(self, self.owner.actions(self.view)), self.mapToGlobal(position))


class Frame(QWidget):
    """A host shell undocked: a window of its own with the terminal in it (the header says what it is). Closing the
    window ends the shell; Back into the tabs puts it back."""

    def __init__(self, owner, view):
        super().__init__(None, Qt.WindowType.Window)
        self.owner, self.view, self.returning = owner, view, False
        self.setObjectName("hostShellWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(view.host_shell.title())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(view)
        view.show()
        self.resize(960, 640)
        from .widgets import close_controls
        close_controls(self)  # an [x] at its top right, Esc closes it (the shell ends, as its own close does)
        # Ctrl+W (macOS: Cmd+W) closes it once its shell has ended (sync_close_key); while it runs the key is the
        # shell's.
        from PySide6.QtGui import QKeySequence, QShortcut
        self.close_key = QShortcut(QKeySequence("Ctrl+W"), self)
        self.close_key.activated.connect(self.close)
        self.sync_close_key()

    def sync_close_key(self):
        self.close_key.setEnabled(sys.platform == "darwin" or not getattr(self.view, "running", True))

    def closeEvent(self, event):  # noqa: N802 - Qt's name
        if not self.returning:
            self.owner.frame_closed(self)
        super().closeEvent(event)


def badge(number=0, size=BUTTON_ICON, sandboxed=False):
    """The icon of a shell on its agent's tab: the shell logo in the theme's error colour for a host shell (it is not
    sandboxed), in its text colour for a shell in the sandbox, with the digit NUMBER (0: none) at its corner; its
    checked state (the shell shown) is the same on a filled square of that colour. Drawn for ratios 1 and 2, in the
    colours of the theme now."""
    bad = QColor(theme.colors()["text"] if sandboxed else theme.color("bad"))
    ground = QColor(theme.colors()["window"])
    made = QIcon()
    for ratio in (1.0, 2.0):
        for state, filled in ((QIcon.State.Off, False), (QIcon.State.On, True)):
            side = int(round(size * ratio))
            canvas = QPixmap(side, side)
            canvas.setDevicePixelRatio(ratio)
            canvas.fill(Qt.GlobalColor.transparent)
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if filled:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(bad)
                painter.drawRoundedRect(QRectF(0, 0, size, size), 3, 3)
            painter.drawPixmap(0, 0, button_icons.pixmap("shell", size, ground if filled else bad, ratio))
            if number:
                font = QFont(painter.font())
                font.setPixelSize(max(7, size * 6 // 10))
                font.setBold(True)
                painter.setFont(font)
                painter.setPen(ground if filled else bad)
                painter.drawText(QRectF(size * 0.45, size * 0.38, size * 0.55, size * 0.62),
                                 Qt.AlignmentFlag.AlignCenter, str(number))
            painter.end()
            made.addPixmap(canvas, QIcon.Mode.Normal, state)
    return made


class ShellStrip(QWidget):
    """The small buttons on the tab of a session (user 2026-12-15: right of the tab's name, before its [x]): the shell
    logo in the theme's text colour that opens a shell IN THE SANDBOX in this tab (`sandbox-ai shell`), beside it the
    red one that opens a shell on the host (outside the sandbox, all your rights) - both stay, each click adds a
    shell - and, once there are some, one numbered icon for each shell (the one shown is filled; a host shell's red,
    a sandbox shell's text colour). They sit in the holder of the tab's [x] (TerminalsPage's InsetCloseTabBar), so the
    [x] is where it was on every style. Nothing else of the tab changes: a shell adds its icon's width, no text."""

    def __init__(self, owner, view):
        super().__init__()
        self.setObjectName("hostShellStrip")
        self.owner, self.view, self.buttons, self.last = owner, view, {}, None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 2, 0)
        row.setSpacing(1)
        self.wand = self.small(QToolButton())  # (one for both shells, the file managers and the splits: shell_menu.py)
        self.wand.setObjectName("shellWand")
        self.wand.clicked.connect(lambda _checked=False: owner.wand_menu(view))
        self.wand.customContextMenuRequested.connect(lambda _position: owner.wand_menu(view))
        row.addWidget(self.wand)
        self.setFixedHeight(TAB_CLOSE_SIZE)
        self.sync()

    @staticmethod
    def small(button):
        button.setAutoRaise(True)
        button.setFixedSize(QSize(BUTTON_WIDTH, TAB_CLOSE_SIZE))
        button.setIconSize(QSize(BUTTON_ICON, BUTTON_ICON))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # (the terminal keeps the keyboard)
        button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        return button

    def sync(self, force=False):
        """The buttons as the tab's shells are now (and in the colours of the theme now); nothing is touched - so
        nothing moves or flickers - while they are as they were (the page asks at every poll of Sessions)."""
        view = self.view
        shells, shown = list(view.inside), view.inside_shown
        _text, enabled, why, _act = self.owner.entry_for(view)
        _text, sandbox_enabled, sandbox_why, _act = self.owner.sandbox_entry_for(view)
        name = printable(getattr(self.owner.page.instance_of(view), "name", "") or view.tab_title)
        state = (tuple((id(shell), of(shell).number, of(shell).sandboxed, str(of(shell).where.shown()), of(shell).name)
                       for shell in shells),
                 id(shown), enabled, why, sandbox_enabled, sandbox_why, name, theme.color("bad"),
                 theme.colors()["text"], theme.colors()["window"])
        if state == self.last and not force:
            return
        self.last = state
        self.wand.setIcon(button_icons.icon("wand", theme.colors()["text"], BUTTON_ICON))
        tip = tr("Shells, file managers and panes of {name}: a shell in the sandbox (under the agent's rules) or on the "
                 "host (outside it, with all your rights), the file manager at /work or HOME ({keys}: this menu; "
                 "{switch}: the agent and its shells, one after the other)", name=name, keys=shell_menu.WAND_KEY,
                 switch=SWITCH_KEY)
        reason = sandbox_why if why is not None else None  # (no shell can open: the menu's other entries still work)
        self.wand.setToolTip(safe_tooltip(tip if reason is None else f"{tip}\n{reason}"))
        self.wand.setAccessibleName(tr("Shells, file managers and panes"))
        for gone in [shell for shell in self.buttons if shell not in shells]:
            button = self.buttons.pop(gone)
            self.layout().removeWidget(button)
            button.hide()
            button.deleteLater()
        many = len(shells) > 1
        for shell in shells:
            button = self.buttons.get(shell)
            if button is None:
                button = self.buttons[shell] = self.small(QToolButton())
                button.setCheckable(True)
                button.setObjectName("hostShellButton")
                button.clicked.connect(lambda _checked=False, v=shell: self.owner.show_inside(self.view, v,
                                                                                               select=True))
                button.customContextMenuRequested.connect(
                    lambda position, v=shell, b=button: self.owner.shell_menu(v, b.mapToGlobal(position)))
                self.layout().addWidget(button)
                button.show()
            kind = of(shell)
            button.setIcon(badge(kind.number if many or kind.number > 1 else 0, sandboxed=kind.sandboxed))
            button.setChecked(shell is shown)
            name = printable(kind.name or view.tab_title)
            if kind.sandboxed:
                button.setToolTip(safe_tooltip(
                    tr("Shell in the sandbox {number} of {name} - under the agent's rules", number=kind.number,
                       name=name) + "\n"
                    + tr("Click: show it. Right click: its commands. {keys}: the agent and its shells, one after the "
                         "other", keys=SWITCH_KEY)))
                button.setAccessibleName(tr("Shell in the sandbox {number} of {name}", number=kind.number, name=name))
                continue
            button.setToolTip(safe_tooltip(
                tr("Host shell {number} of {name} - not sandboxed: {path}", number=kind.number, name=name,
                   path=printable(kind.where.shown())) + "\n"
                + tr("Click: show it. Right click: its commands. {keys}: the agent and its shells, one after the "
                     "other", keys=SWITCH_KEY)))
            button.setAccessibleName(tr("Host shell {number} of {name} - not sandboxed", number=kind.number, name=name))
        self.adjustSize()
        self.owner.resized(view)


class TabDoubleClick(QObject):
    """A double click on the tab of a host shell undocks it (the tab bar's own events: a shell is the only tab that
    answers one); a click on the title of a tab that shows one of its host shells shows its agent again."""

    def __init__(self, owner):
        super().__init__(owner.page)
        self.owner = owner

    def eventFilter(self, _watched, event):  # noqa: N802 - Qt's name
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            tabs = self.owner.page.tabs
            view = tabs.widget(tabs.tabBar().tabAt(event.position().toPoint()))
            if getattr(view, "inside_shown", None) is not None:
                self.owner.show_inside(view, None)  # (the click goes on: it chooses the tab as always)
            return False
        if event.type() == QEvent.Type.MouseButtonDblClick and event.button() == Qt.MouseButton.LeftButton:
            tabs = self.owner.page.tabs
            view = tabs.widget(tabs.tabBar().tabAt(event.position().toPoint()))
            if of(view) is not None:
                QTimer.singleShot(0, lambda v=view: self.owner.to_window(v))
                return True
        return False


class HostShells:
    """The host shells of the Terminals page PAGE: opening one for a start, and moving each between the page's tabs
    and a window of its own."""

    def __init__(self, page):
        self.page, self.frames, self.finding = page, [], set()
        self.double = TabDoubleClick(self)
        page.tabs.tabBar().installEventFilter(self.double)

    # -- the menu entries --

    @staticmethod
    def why_not(page, instance):
        """Why a shell cannot open for INSTANCE (a Sessions start) now: a sentence, or None when it can."""
        if instance is None or getattr(instance, "kind", None) != "session":
            return tr("Not a session the app knows (yet): see Sessions")
        if getattr(page, "sai", None) is None:
            return tr("Not a session the app knows (yet): see Sessions")
        if instance.state != "running":
            # (paused or stopped: resumed first, asked - the Terminals page's while_runs; dead-end round R07)
            runs = getattr(page, "while_runs", None)
            return runs(instance, page.sai) if callable(runs) else \
                tr("Only while the session runs (a session the app knows: see Sessions)")
        return None

    def fresh(self, instance):
        """INSTANCE as its page lists it now (after a resume), else as it was."""
        fresh = getattr(self.page, "fresh", None)
        return fresh(instance) if callable(fresh) else instance

    def entry(self, instance, view=None, own=False):
        """(text, enabled, why, callback) of "Session HOST Shell" for the tab VIEW of INSTANCE (a Sessions
        start): it opens inside that tab (user 2026-12-13), or - OWN - as a tab of its own, as it did before."""
        text = tr("Session HOST Shell in a tab of its own") if own else \
            tr("Session HOST Shell")  # (user 2026-12-10: was "Shell on the host here")
        why = self.why_not(self.page, instance)
        into = None if own else self.agent_tab(view)
        return (text, why is None, why, lambda: self.open(self.fresh(instance), self.agent_of(view, instance), into))

    def entry_for(self, view):
        """The entry of the agent tab VIEW (what its host shell button does, and why it cannot)."""
        return self.entry(self.page.instance_of(view), view)

    def sandbox_entry(self, instance, view=None, own=False):
        """(text, enabled, why, callback) of "Shell in the sandbox" for the tab VIEW of INSTANCE: `sandbox-ai shell`
        for the start, inside that tab - or, OWN, as a tab of its own."""
        text = tr("Shell in the sandbox in a tab of its own") if own else tr("Shell in the sandbox")
        why = self.why_not(self.page, instance)
        into = None if own else self.agent_tab(view)
        return (text, why is None, why, lambda: self.open_sandbox(self.fresh(instance), into))

    def sandbox_entry_for(self, view):
        """The entry of the agent tab VIEW (what its sandbox shell button does, and why it cannot)."""
        return self.sandbox_entry(self.page.instance_of(view), view)

    def agent_tab(self, view):
        """The tab VIEW as the tab of an agent a host shell can open in (a terminal of the tabs that is no shell), or
        the agent's tab of the shell VIEW inside one; None otherwise."""
        if view is None:
            return None
        home = self.home_of(view)
        if home is not None:
            return home
        if of(view) is None and hasattr(view, "inside") and self.page.index_of(view) >= 0:
            return view
        return None

    def agent_of(self, view, instance):
        """The agent whose own terminal beside the start's VIEW is, or None for the start's own terminal."""
        agent = self.page.agent_of(view.argv) if view is not None else None
        return agent if agent and agent != getattr(instance, "agent", None) else None

    def actions(self, view):
        """The commands of a host shell's menu (its tab's, its header's, its terminal's): dock or undock, close."""
        if terminal_panes.is_pane(view):  # (a pane: split it again, close it)
            return [*terminal_panes.entries(self.page, view)]
        docked = self.frame_of(view) is None
        home = self.home_of(view)
        return [*terminal_panes.entries(self.page, view), None,
                (tr("Open in its own window") if docked else tr("Back into the tabs"), True, None,
                 lambda: self.toggle(view)),
                *([(tr("Open as a tab of its own"), True, None, lambda: self.own_tab(view)),
                   (tr("Show the agent"), home.inside_shown is view, None,
                    lambda: self.show_inside(home, None))] if home is not None else []),
                None,
                (tr("Close the shell"), True, None, lambda: self.close(view))]

    # -- opening --

    def open(self, instance, agent=None, into=None):
        """Read where the sandbox's process of INSTANCE is (in the background), then open the shell there: INSIDE the
        tab INTO (an agent's), else as a tab of its own."""
        if into is not None and len(into.inside) >= INSIDE_MAX:
            self.page.status_line(tr("Nine shells are open in this tab: close one first."))
            return
        key = (getattr(instance, "host", LOCAL), instance.name, agent, id(into))
        if isinstance(into, terminal_panes.Split):  # (a pane: one request per pane being made)
            key += (into.where, id(into.terminal))
        if key in self.finding:
            return
        self.finding.add(key)
        applog.log("INFO", "terminal", f"host shell for {printable(instance.name)}: reading the sandbox process's "
                                       "folder")

        def done(result, error):
            self.finding.discard(key)
            if error is not None or not isinstance(result, Where):
                applog.log("WARNING", "terminal", f"host shell for {printable(instance.name)}: not opened: {error}")
                self.page.status_line(tr("No shell opened: {error}", error=printable_text(str(error or "?"))[:200]))
                return
            self.make(instance, result, into)
        background(self.find, instance, agent, owner=self.page, timeout=PANE_SECONDS + 60, done=done,
                   what="the folder of a sandbox's process, for a host shell")

    def open_sandbox(self, instance, into=None):
        """`sandbox-ai shell NAME` for the running start INSTANCE (here, or on its host over SSH): a shell in its
        sandbox under the agent's rules, INSIDE the tab INTO (an agent's) - else as a tab of its own. It is the shell
        the Sessions page's Shell opens; only where it opens differs."""
        if into is not None and len(into.inside) >= INSIDE_MAX:
            self.page.status_line(tr("Nine shells are open in this tab: close one first."))
            return
        host = getattr(instance, "host", LOCAL) or LOCAL
        sai = self.page.sai
        message = too_old_message(sai, host)
        if message is not None:
            self.page.status_line(message)
            return
        try:
            argv = sai.command("shell", instance.name) if host == LOCAL else \
                sai.host_terminal(host, "shell", instance.name)
        except Exception as exc:  # noqa: BLE001 - shown, the page stays
            applog.log("WARNING", "terminal", f"sandbox shell for {printable(instance.name)}: not opened: {exc}")
            self.page.status_line(tr("No shell opened: {error}", error=printable_text(str(exc))[:200]))
            return
        shell = HostShell(host, Where(None, None, None, "sandbox"), instance.name, sandboxed=True)

        def opened(view):
            if view is None:  # Chromium's sandbox cannot start now: a terminal window of the desktop instead
                if not self.gone(into) and self.page.in_terminal is not None:
                    self.page.in_terminal(argv, shell.title(), embedded=False)
                return
            self.adopt(view, shell, into)
        self.page.open(argv, shell.tab_text(), None, done=opened, **({} if into is None else {"into": into}))

    def find(self, instance, agent=None):
        """The Where of INSTANCE's sandbox process (a thread: it runs sandbox-ai commands, over SSH for a host)."""
        sai = self.page.sai
        host = getattr(instance, "host", LOCAL) or LOCAL
        directory = None
        with contextlib.suppress(ValueError):
            status, out, _err = sai.host_run(host, *pane_words(instance.name, agent), timeout=PANE_SECONDS,
                                             limit=PANE_LIMIT)
            directory = read_directory(out) if status == 0 else None
        workspaces, mounts = [], []
        try:
            if host == LOCAL:
                workspaces = sai.workspaces(instance.run) if instance.run else []
                mounts = self.local_mounts(sai, instance)
            else:
                workspaces = sai.host_workspaces(host, instance.name)
        except (AttributeError, ImportError, ValueError, OSError, KeyError) as exc:
            applog.swallowed("terminal", "HostShells.find: the workspaces are not known", exc)
        if host == LOCAL:
            return locate(directory, workspaces, mounts, isdir=os.path.isdir, real=os.path.realpath)
        return locate(directory, workspaces, mounts)

    @staticmethod
    def local_mounts(sai, instance):
        """The --mount options of a session of this machine (its kept options), [(host folder, path in the sandbox)]."""
        try:
            data = sai.module("sessions").load(instance.ident or instance.name)
        except (AttributeError, ImportError, ValueError, OSError, KeyError):
            return []
        return mounts_of_options(data.get("options", []) if isinstance(data, dict) else [])

    def open_host(self, host):
        """A shell of the user's own on HOST - this machine, or a host of sandbox-ai hosts over SSH (its own key, port
        and known hosts) - in the home folder there, as a tab of the Terminals page: the Sessions page's right click
        on the host's row ("Shell on HOST"; the user, 2026-12-28). Not sandboxed: its header says so."""
        host = host or LOCAL
        home = os.path.expanduser("~") if host == LOCAL else None
        self.make(types.SimpleNamespace(host=host, name=host_name(host)), Where(home, why="host"))

    def make(self, instance, where, into=None):
        """The shell for WHERE, in the tab INTO or a tab of its own (a window of the desktop where the app cannot show
        a terminal)."""
        host = getattr(instance, "host", LOCAL) or LOCAL
        try:
            if host == LOCAL:
                argv, cwd = local_argv(), where.host_dir if where.host_dir and os.path.isdir(where.host_dir) else None
            else:
                argv, cwd = remote_argv(self.page.sai.module("hosts"), host, where), None
        except Exception as exc:  # noqa: BLE001 - shown, the page stays
            applog.log("WARNING", "terminal", f"host shell for {printable(instance.name)}: not opened: {exc}")
            self.page.status_line(tr("No shell opened: {error}", error=printable_text(str(exc))[:200]))
            return
        shell = HostShell(host, where, instance.name)

        def opened(view):
            if view is None:  # Chromium's sandbox cannot start now: a terminal window of the desktop instead
                if self.gone(into):
                    return  # (the tab it was for is gone)
                if self.page.in_terminal is not None:
                    words = argv if cwd is None else ["sh", "-c", 'cd "$1" 2>/dev/null; shift; exec "$@"', "sh", cwd,
                                                      *argv]
                    self.page.in_terminal(words, shell.title(), embedded=False)
                return
            self.adopt(view, shell, into)
        self.page.open(argv, tab_title(where, host), cwd, done=opened, plain=True, **({} if into is None else
                                                                                       {"into": into}))

    def gone(self, into):
        """Whether the tab INTO (or the pane's tree) a shell was being made for is gone meanwhile (None: no tab asked)."""
        if into is None:
            return False
        if isinstance(into, terminal_panes.Split):
            return not into.valid()
        return self.page.index_of(into) < 0

    def adopt(self, view, shell, into=None):
        """The terminal VIEW made for SHELL (a tab, or inside the tab INTO): marked as outside the sandbox, its header
        on top, its end watched."""
        view.host_shell = shell
        view.host_header = Header(view, self)
        view.layout().insertWidget(0, view.host_header)
        if isinstance(into, terminal_panes.Split):
            view.host_header.button.hide()  # (a pane cannot be undocked: Close pane, or Split)
            into.place(view)
        elif into is not None:
            self.put_inside(into, view)
        else:
            index = self.page.tabs.indexOf(view)
            if index >= 0:
                self.mark_tab(view, index)
        view.exited.connect(lambda status, v=view: self.ended(v, status))
        if shell.sandboxed:
            applog.log("INFO", "terminal", f"sandbox shell for {printable(shell.name)}: opened")
            return
        applog.log("INFO", "terminal", f"host shell for {printable(shell.name)}: opened in "
                                       f"{printable(shell.where.shown())}"
                   + ("" if shell.where.why is None else f" (not the sandbox's own folder: {shell.where.why})"))

    def ended(self, view, status):
        """The shell ended: after its end by the human (terminal.shell_ended_well: exit status 0, or that of the
        human's last command) its tab, window, pane or place in its agent's tab goes after a countdown in it (Keep
        it open keeps it); one that could not start or was lost stays with what it said."""
        from . import terminal
        view.ended_well = terminal.shell_ended_well(view, status)
        frame = self.frame_of(view)
        if frame is not None:
            frame.sync_close_key()
        if not view.ended_well:
            self.page.update_close_key()
            return
        applog.log("INFO", "terminal", f"shell {printable(of(view).name if of(view) else '?')}: ended (exit status "
                                       f"{status}) - it closes by itself in {terminal.close_seconds()} s unless kept "
                                       "open")
        if hasattr(view, "count_down"):
            view.count_down(terminal.close_seconds(), lambda: self.close(view, ask=False, own=True),
                            terminal.CLOSING_WORDS["shell"])
        else:
            QTimer.singleShot(CLOSE_MS, lambda: self.close(view, ask=False, own=True))
        self.page.update_close_key()

    # -- docking --

    def frame_of(self, view):
        return next((frame for frame in self.frames if frame.view is view), None)

    def toggle(self, view):
        if terminal_panes.is_pane(view):
            return
        if self.frame_of(view) is not None:
            self.to_tabs(view)
        else:
            self.to_window(view)

    def to_window(self, view):
        """The shell VIEW (a tab of the page, or inside its agent's tab) in a window of its own (on the app's screen,
        raised)."""
        tabs = self.page.tabs
        if of(view) is None:
            return None
        if self.home_of(view) is not None:
            self.take_out(view)
        else:
            index = tabs.indexOf(view)
            if index < 0:
                return None
            tabs.removeTab(index)
        frame = Frame(self, view)
        self.frames.append(frame)
        view.host_header.show_state()
        browser_tabs.raise_window(frame, self.page)
        view.view.setFocus()
        self.page.update_close_key()
        applog.log("INFO", "terminal", f"shell {of(view).place()}: opened in its own window")
        return frame

    def to_tabs(self, view):
        """The window of VIEW back: into the tab of its agent when that is still there, else as a tab of the Terminals
        page (at its end). Returns the index of the tab it is in."""
        frame = self.frame_of(view)
        if frame is None:
            return None
        frame.returning = True
        frame.layout().removeWidget(view)
        view.setParent(None)
        self.frames.remove(frame)
        frame.close()
        shell = of(view)
        tabs = self.page.tabs
        home = self.belongs_to(view)
        if home is not None:
            self.put_inside(home, view)
            self.page.update_close_key()
            applog.log("INFO", "terminal", f"shell {shell.place()}: back in its agent's tab")
            return tabs.indexOf(home)
        view.shell_home = None
        index = tabs.addTab(view, shell.tab_text())
        tabs.setCurrentIndex(index)
        view.host_header.show_state()
        self.mark_tab(view, index)
        view.view.setFocus()
        self.page.update_close_key()
        applog.log("INFO", "terminal", f"shell {shell.place()}: back in the tabs")
        return index

    # -- inside the tab of the agent --

    def home_of(self, view):
        """The tab VIEW is inside now (an agent's), or None (a tab of its own, a window)."""
        home = getattr(view, "shell_home", None)
        try:
            return home if home is not None and view in home.inside else None
        except RuntimeError:  # (its C++ side deleted already)
            return None

    def belongs_to(self, view):
        """The agent's tab the shell VIEW opened in, while that tab is still there (with room for it), else None."""
        home = getattr(view, "shell_home", None)
        try:
            return home if home is not None and self.page.index_of(home) >= 0 and len(home.inside) < INSIDE_MAX \
                else None
        except RuntimeError:
            return None

    def put_inside(self, agent, view, show=True):
        """The shell VIEW inside the tab AGENT (after its other shells), shown unless SHOW is off."""
        shell = of(view)
        if not shell.number or any(of(other).number == shell.number for other in agent.inside):
            agent.inside_serial += 1
            shell.number = agent.inside_serial
        view.hide()  # (before the layout takes it)
        agent.layout().addWidget(view, 1)
        agent.inside.append(view)
        view.shell_home = agent
        view.host_header.show_state()
        self.sync_strip(agent)
        if show:
            self.show_inside(agent, view, select=True)

    def take_out(self, view):
        """The shell VIEW out of the tab it is inside (it keeps running: a window or a tab of its own takes it)."""
        home = self.home_of(view)
        if home is None:
            return None
        home.inside.remove(view)
        home.layout().removeWidget(view)
        if home.inside_shown is view:
            self.show_inside(home, None)
        if not home.inside:
            home.inside_serial = 0
        self.sync_strip(home)
        return home

    def own_tab(self, view):
        """Open as a tab of its own: the shell VIEW out of its agent's tab into a tab of the Terminals page."""
        home = self.take_out(view)
        if home is None:
            return None
        shell, tabs = of(view), self.page.tabs
        view.shell_home = None
        index = tabs.addTab(view, shell.tab_text())
        tabs.setCurrentIndex(index)
        view.host_header.show_state()
        self.mark_tab(view, index)
        view.view.setFocus()
        self.page.update_close_key()
        return index

    def show_inside(self, agent, shell=None, select=False, focus=True):
        """The tab AGENT shows its host shell SHELL, or - None - the agent's own window; SELECT: the tab too."""
        try:
            if shell is not None and shell not in agent.inside:
                return
            agent.inside_shown = shell
            terminal_panes.body(agent).setVisible(shell is None)
            for other in agent.inside:
                other.setVisible(other is shell)
        except RuntimeError:  # (the tab went)
            return
        if select and self.page.tabs.currentWidget() is not agent:
            self.page.tabs.setCurrentWidget(agent)
        strip = agent.inside_strip
        if strip is not None:
            strip.sync()
        if focus:
            self.page.focus_current()

    def cycle(self, agent):
        """Ctrl+Shift+S: the tab AGENT shows its next view: the agent's window, its shells in turn, the agent again."""
        if agent is None or not getattr(agent, "inside", None):
            return
        order = [None, *agent.inside]
        at = order.index(agent.inside_shown) if agent.inside_shown in order else 0
        self.show_inside(agent, order[(at + 1) % len(order)])

    def eligible(self, view):
        """Whether the tab VIEW is a session's terminal a host shell can open beside (the agent's own window)."""
        if of(view) is not None or not hasattr(view, "inside") or self.page.index_of(view) < 0:
            return False
        instance = self.page.instance_of(view)
        return instance is not None and getattr(instance, "kind", None) == "session"

    def refresh_tabs(self):
        """The small shell button on every tab that has one to carry (a session's tab, or one with shells in it), none
        on the others."""
        tabs = self.page.tabs
        for index in range(tabs.count()):
            view = tabs.widget(index)
            if hasattr(view, "inside"):
                self.sync_strip(view)

    def sync_strip(self, agent):
        """AGENT's tab carries its ShellStrip while it is a session's tab or has shells; the strip as the shells are.
        It sits in the holder of the tab's [x] (right of the name, before the [x]); a tab given a new holder (it was
        put in again) gets its strip seated in it."""
        tabs = self.page.tabs
        index = self.page.index_of(agent)
        if index < 0:
            return
        bar, strip = tabs.tabBar(), agent.inside_strip
        if strip is not None and not isValid(strip):  # (its holder went with it)
            strip = agent.inside_strip = None
        if self.eligible(agent) or agent.inside:
            if strip is None:
                strip = agent.inside_strip = ShellStrip(self, agent)
                self.seat(bar, index, strip)
                self.resized(agent)
            else:
                if self.seat(bar, index, strip):
                    self.resized(agent)
                strip.sync()
        elif strip is not None:
            agent.inside_strip = None
            strip.hide()
            holder = strip.parentWidget()
            if holder is not None and holder.layout() is not None:
                holder.layout().removeWidget(strip)
                holder.layout().activate()
                holder.adjustSize()  # (the holder is as wide as the [x] alone before the tab measures it)
            strip.setParent(None)
            strip.deleteLater()
            self.resized(agent)

    @staticmethod
    def seat(bar, index, strip):
        """The STRIP in the holder of the [x] of tab INDEX of BAR, before the [x]: right of the tab's name on every
        style (Qt puts its own close button at the left on macOS; the page's holder is always at the right). A tab
        without a holder of the page's gets one. True when the strip was put there now."""
        side = QTabBar.ButtonPosition.RightSide
        holder = bar.tabButton(index, side)
        if holder is None or getattr(holder, "close_button", None) is None:
            holder, _close = tab_close_button(bar)
            set_tab_button(bar, index, side, holder)
        if strip.parentWidget() is holder:
            return False
        holder.layout().insertWidget(0, strip)
        strip.show()
        return True

    def restyle(self):
        """Another theme: the icons of the small buttons in its colours."""
        for index in range(self.page.tabs.count()):
            strip = getattr(self.page.tabs.widget(index), "inside_strip", None)
            if strip is not None:
                strip.sync(force=True)

    def resized(self, agent):
        """The strip of AGENT's tab has another width: the tab bar lays its tabs out again."""
        index = self.page.index_of(agent)
        if index < 0:
            return
        bar = self.page.tabs.tabBar()
        holder = bar.tabButton(index, QTabBar.ButtonPosition.RightSide)
        if holder is not None:  # (the tab measures the buttons' sizes as they are: the holder takes its new one first)
            holder.adjustSize()
        bar.setTabText(index, bar.tabText(index))  # (it asks every button for its size again)
        bar.updateGeometry()

    def wand_entries(self, agent):
        """The entries of the wand's menu for the tab AGENT (shell_menu.entries): also the tab's right click's."""
        return shell_menu.entries(self.page, agent)

    def wand_menu(self, agent, position=None):
        """The wand's menu of the tab AGENT, under its button (POSITION: a global point instead)."""
        strip = agent.inside_strip
        if position is None and strip is not None:
            position = strip.wand.mapToGlobal(strip.wand.rect().bottomLeft())
        exec_dropped(context_menu(strip or self.page, self.wand_entries(agent)), position)

    def shell_menu(self, view, position):
        """The right click on the small icon of the shell VIEW: show it, another shell, then its own commands."""
        home = self.home_of(view)
        if home is None:
            return
        instance = self.page.instance_of(home)
        entries = [(tr("Show this shell"), True, None, lambda: self.show_inside(home, view, select=True)),
                   self.entry(instance, home), self.sandbox_entry(instance, home), None, *self.actions(view)]
        exec_dropped(context_menu(home.inside_strip or self.page, entries), position)

    def end_inside(self, agent):
        """The tab AGENT closes: the shells inside it end (no tab to update: it goes)."""
        for view in list(getattr(agent, "inside", [])):
            view.close_terminal()  # (its panes end with it)

    def running_inside(self, agent):
        """The titles of the shells inside the tab AGENT whose command still runs."""
        return [of(view).title() for view in getattr(agent, "inside", []) if view.running] + \
            terminal_panes.running_titles(agent) + [title for view in getattr(agent, "inside", [])
                                                    for title in terminal_panes.running_titles(view)]

    def hand_over(self, old, new):
        """The shells inside the tab OLD go into the tab NEW (the same agent attached again), as they were."""
        terminal_panes.hand_over(old, new)  # (the panes of the agent's own terminal stay)
        if not getattr(old, "inside", None):
            return
        shown, inside = old.inside_shown, list(old.inside)
        old.inside, old.inside_shown = [], None
        new.inside_serial = old.inside_serial
        for view in inside:
            old.layout().removeWidget(view)
            view.hide()
            new.layout().addWidget(view, 1)
            new.inside.append(view)
            view.shell_home = new
        self.sync_strip(new)
        self.show_inside(new, shown, focus=False)
        self.sync_strip(old)

    def mark_tab(self, view, index):
        """The tab INDEX of the host shell VIEW marked as outside the sandbox: its icon, its colour, its tooltip."""
        shell, tabs = of(view), self.page.tabs
        # (its icon: ">_" in red, a server or a cloud behind it on another host; only if another)
        self.page.mark_where(view)
        title = printable(shell.title())
        if shell.sandboxed:  # (a shell in the sandbox: the tab's own colour, no warning)
            tabs.setTabToolTip(index, safe_tooltip(
                tr("{title}\nIt runs in the sandbox, under the agent's rules. Double click: its own window.",
                   title=title)))
            return
        tabs.tabBar().setTabTextColor(index, QColor(theme.color("bad")))
        # (safe_tooltip: the folder's name is the agent's to choose - markup in it is shown, never drawn)
        tabs.setTabToolTip(index, safe_tooltip(
            tr("{title}\nIt runs on {host}, outside the sandbox, with all your rights. Double click: its own window.",
               title=title, host=printable(shell.host)) if shell.host != LOCAL else
            tr("{title}\nIt runs on this computer, outside the sandbox, with all your rights. Double click: its own "
               "window.", title=title)))

    def frame_closed(self, frame):
        """The window was closed by its own button: the shell ends."""
        if frame in self.frames:
            self.frames.remove(frame)
        frame.view.close_terminal()
        frame.view.deleteLater()

    def close(self, view, ask=True, own=False):
        """VIEW's tab or window closed: the shell ends (asked first while it runs, the way a tab of a command is). A
        pane: it closes on its own; OWN (its command ended well): so does the shell of a tab that has panes."""
        if not isValid(view):  # (closed by hand meanwhile: after a good end its tab is closed once more)
            return
        if terminal_panes.is_pane(view) or (own and terminal_panes.has_panes(view)):
            terminal_panes.close_pane(self.page, view, ask=ask)
            return
        frame = self.frame_of(view)
        home = self.home_of(view)
        if frame is not None or home is not None:
            if ask and view.running and not ask_first(
                    self.page, "terminal-end", tr("Close terminal"), tr("The command in this tab still runs. End it?"),
                    tr("End it")):
                return
            if frame is not None:
                frame.close()
            else:
                self.close_inside(home, view)
            return
        index = self.page.tabs.indexOf(view)
        if index >= 0:
            self.page.close_tab(index, ask=ask)

    def close_inside(self, agent, view):
        """The shell VIEW inside the tab AGENT ends and its icon goes; the agent's window is shown when it was the one
        shown; a session that ended meanwhile closes its tab with its last shell."""
        shown = agent.inside_shown is view
        agent.inside.remove(view)
        view.shell_home = None
        view.close_terminal()
        agent.layout().removeWidget(view)
        view.hide()
        view.deleteLater()
        if shown:
            self.show_inside(agent, None)
        if not agent.inside:
            agent.inside_serial = 0
        self.sync_strip(agent)
        self.page.update_close_key()
        if not agent.inside and not agent.running and getattr(agent, "ended_well", False):
            self.page.close_ended(agent, "its last host shell ended after the session")

    def close_all(self):
        for frame in list(self.frames):
            frame.close()

    def running_titles(self):
        """The titles of the shells in windows or inside tabs whose command still runs (they end with the app)."""
        titles = [of(frame.view).title() for frame in self.frames if frame.view.running]
        for frame in self.frames:
            titles += terminal_panes.running_titles(frame.view)
        for view in self.page.views():
            titles += self.running_inside(view)
        return titles
