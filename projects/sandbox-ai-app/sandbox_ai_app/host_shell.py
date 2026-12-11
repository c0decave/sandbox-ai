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

Docked, it is a tab of the Terminals page; undocked, a window of its own (the browser tabs' way: browser_tabs.py). Its
header's button, a double click on the header or on its tab, and the right click undock it or dock it again; closing it
ends the shell."""
from __future__ import annotations

import contextlib
import os
import posixpath
import re
import shlex

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QToolButton, QVBoxLayout, QWidget
from shiboken6 import isValid

from . import applog, browser_tabs, button_icons, theme
from .files import printable, printable_text
from .i18n import tr
from .widgets import ask_first, background, context_menu, exec_dropped, plain_label, safe_tooltip

LOCAL = "local"  # this machine, as sandbox-ai hosts names it
PANE_SECONDS = 30  # the read of the sandbox process's folder: a paused sandbox answers later than that
PATH_LIMIT = 4096
PANE_LIMIT = 64 << 10  # bytes of what the read of the folder may print: the agent chooses them (its tmux may be any program)
CLOSE_MS = 2000  # after a shell that ended well: its tab or window goes
DIRECTORY_FORMAT = "#{pane_current_path}"
# The tmux session of the agent's window, and of an agent beside it (agents_live.TMUX_SESSION).
AGENT_PANE = "sandbox:agent"
COMPANION_PANE = "=agent-{agent}:"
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


# -- what the shell is, as the tab and the window know it --

class HostShell:
    """A shell on the host: WHERE it opened and the HOST it runs on (LOCAL or a host of sandbox-ai hosts)."""

    def __init__(self, host, where, name=""):
        self.host, self.where, self.name = host, where, name

    def title(self):
        return title_of(self.where, self.host)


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
        self.title = plain_label(shell.title(), word_wrap=False, role="notice-error")
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.title.elides = True  # (tests/test_layout.py: a narrow window cuts its title on purpose)
        self.title.setToolTip(safe_tooltip(tr("This shell runs on the host, outside the sandbox: it has all your "
                                              "rights, and nothing of the sandbox's rules holds in it.")))
        row.addWidget(self.title, 1)
        self.button = QToolButton()
        self.button.setAutoRaise(True)
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # (the terminal keeps the keyboard)
        self.button.clicked.connect(lambda _checked=False: owner.toggle(view))
        row.addWidget(self.button)
        column.addLayout(row)
        self.note = plain_label(shell.where.note(), word_wrap=False, role="secondary")
        self.note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.note.elides = True
        self.note.setToolTip(safe_tooltip(shell.where.note()))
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

    def closeEvent(self, event):  # noqa: N802 - Qt's name
        if not self.returning:
            self.owner.frame_closed(self)
        super().closeEvent(event)


class TabDoubleClick(QObject):
    """A double click on the tab of a host shell undocks it (the tab bar's own events: a shell is the only tab that
    answers one)."""

    def __init__(self, owner):
        super().__init__(owner.page)
        self.owner = owner

    def eventFilter(self, _watched, event):  # noqa: N802 - Qt's name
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

    def entry(self, instance, view=None):
        """(text, enabled, why, callback) of "Session HOST Shell" for the tab VIEW of INSTANCE (a Sessions
        start)."""
        text = tr("Session HOST Shell")  # (user 2026-12-10: was "Shell on the host here")
        why = None
        if instance is None or getattr(instance, "kind", None) != "session":
            why = tr("Not a session the app knows (yet): see Sessions")
        elif instance.state != "running":
            why = tr("Only while the session runs (a session the app knows: see Sessions)")
        elif getattr(self.page, "sai", None) is None:
            why = tr("Not a session the app knows (yet): see Sessions")
        return (text, why is None, why, lambda: self.open(instance, self.agent_of(view, instance)))

    def agent_of(self, view, instance):
        """The agent whose own terminal beside the start's VIEW is, or None for the start's own terminal."""
        agent = self.page.agent_of(view.argv) if view is not None else None
        return agent if agent and agent != getattr(instance, "agent", None) else None

    def actions(self, view):
        """The commands of a host shell's menu (its tab's, its header's, its terminal's): dock or undock, close."""
        docked = self.frame_of(view) is None
        return [(tr("Open in its own window") if docked else tr("Back into the tabs"), True, None,
                 lambda: self.toggle(view)),
                None,
                (tr("Close the shell"), True, None, lambda: self.close(view))]

    # -- opening --

    def open(self, instance, agent=None):
        """Read where the sandbox's process of INSTANCE is (in the background), then open the shell there."""
        key = (getattr(instance, "host", LOCAL), instance.name, agent)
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
            self.make(instance, result)
        background(self.find, instance, agent, owner=self.page, timeout=PANE_SECONDS + 60, done=done,
                   what="the folder of a sandbox's process, for a host shell")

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

    def make(self, instance, where):
        """The shell for WHERE, in a tab (a window of the desktop where the app cannot show a terminal)."""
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
                if self.page.in_terminal is not None:
                    words = argv if cwd is None else ["sh", "-c", 'cd "$1" 2>/dev/null; shift; exec "$@"', "sh", cwd,
                                                      *argv]
                    self.page.in_terminal(words, shell.title(), embedded=False)
                return
            self.adopt(view, shell)
        self.page.open(argv, tab_title(where, host), cwd, done=opened, plain=True)

    def adopt(self, view, shell):
        """The terminal tab VIEW made for SHELL: marked as outside the sandbox, its header on top, its end watched."""
        view.host_shell = shell
        view.host_header = Header(view, self)
        view.layout().insertWidget(0, view.host_header)
        index = self.page.tabs.indexOf(view)
        if index >= 0:
            self.mark_tab(view, index)
        view.exited.connect(lambda status, v=view: self.ended(v, status))
        applog.log("INFO", "terminal", f"host shell for {printable(shell.name)}: opened in "
                                       f"{printable(shell.where.shown())}"
                   + ("" if shell.where.why is None else f" (not the sandbox's own folder: {shell.where.why})"))

    def ended(self, view, status):
        """The shell ended: after a normal end its tab or window goes (a failed one stays with what it said)."""
        if status == 0:
            QTimer.singleShot(CLOSE_MS, lambda: self.close(view, ask=False))

    # -- docking --

    def frame_of(self, view):
        return next((frame for frame in self.frames if frame.view is view), None)

    def toggle(self, view):
        if self.frame_of(view) is not None:
            self.to_tabs(view)
        else:
            self.to_window(view)

    def to_window(self, view):
        """The tab of VIEW in a window of its own (on the app's screen, raised)."""
        tabs = self.page.tabs
        index = tabs.indexOf(view)
        if index < 0 or of(view) is None:
            return None
        tabs.removeTab(index)
        frame = Frame(self, view)
        self.frames.append(frame)
        view.host_header.show_state()
        browser_tabs.raise_window(frame, self.page)
        view.view.setFocus()
        self.page.update_close_key()
        applog.log("INFO", "terminal", f"host shell {printable(of(view).where.shown())}: opened in its own window")
        return frame

    def to_tabs(self, view):
        """The window of VIEW back as a tab of the Terminals page (at its end)."""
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
        index = tabs.addTab(view, tab_title(shell.where))
        tabs.setCurrentIndex(index)
        view.host_header.show_state()
        self.mark_tab(view, index)
        view.view.setFocus()
        self.page.update_close_key()
        applog.log("INFO", "terminal", f"host shell {printable(shell.where.shown())}: back in the tabs")
        return index

    def mark_tab(self, view, index):
        """The tab INDEX of the host shell VIEW marked as outside the sandbox: its icon, its colour, its tooltip."""
        shell, tabs = of(view), self.page.tabs
        tabs.setTabIcon(index, button_icons.icon("shell", theme.color("bad")))
        tabs.tabBar().setTabTextColor(index, QColor(theme.color("bad")))
        title = printable(shell.title())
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

    def close(self, view, ask=True):
        """VIEW's tab or window closed: the shell ends (asked first while it runs, the way a tab of a command is)."""
        if not isValid(view):  # (closed by hand meanwhile: after a good end its tab is closed once more)
            return
        frame = self.frame_of(view)
        if frame is not None:
            if ask and view.running and not ask_first(
                    self.page, "terminal-end", tr("Close terminal"), tr("The command in this tab still runs. End it?"),
                    tr("End it")):
                return
            frame.close()
            return
        index = self.page.tabs.indexOf(view)
        if index >= 0:
            self.page.close_tab(index, ask=ask)

    def close_all(self):
        for frame in list(self.frames):
            frame.close()

    def running_titles(self):
        """The titles of the shells in windows whose command still runs (they end with the app)."""
        return [of(frame.view).title() for frame in self.frames if frame.view.running]
