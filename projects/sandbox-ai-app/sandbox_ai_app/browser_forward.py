"""The browser of a start on ANOTHER host (sandbox-ai hosts), shown through an SSH forward of its display's Unix socket.

The display of a sandbox's browser is a socket on the machine the start runs on (vnc_view.py). For a start of another
host the app makes `ssh -N -L LOCAL:REMOTE host` - the host's own ssh settings (identity, port, known_hosts, keep-alives:
sandbox-ai's hosts.ssh_base, so never another trust decision), on a connection of its own, ExitOnForwardFailure - and the
view connects to LOCAL as to the socket of a local browser (the same VNC client, input handling and control rules).

- One forward per remote browser, in a folder of its own (0700, this user's alone, under sandbox-ai's private runtime
  folder - never a path a sandbox mounts), its socket's path short enough for macOS (104 bytes).
- It lives as long as the browser's tab or window: ended when it closes (Forward.stop), when the start ends, and when
  the app quits (stop_all); a forward an app that crashed left behind is ended at the next one's start (sweep).
- A forward that drops (the network, the host) is said in the tab, with its reason, and made again by itself a few
  times (vnc_view.FORWARD_AGAIN_MS, while the host answers); then Reconnect makes it again.
- What the remote's record names (its socket's path) is checked before it is used (hosts.forward_problem).
"""
from __future__ import annotations

import contextlib
import os
from pathlib import Path
import shutil
import signal
import stat

from PySide6.QtCore import QCoreApplication, QObject, QProcess, Signal

from . import applog
from .files import error_words, printable, printable_text
from .i18n import tr

LOCAL = "local"
PID_FILE = "pid"
STDERR_LIMIT = 4000  # what of ssh's own words is kept (the last of it says why it ended)

_forwards = {}  # {instance key: Forward}: one per remote browser
_hooked = False
_dying = set()  # QProcess of ended forwards, until their finish is seen


def host_of(instance):
    return getattr(instance, "host", LOCAL) or LOCAL


def is_remote(instance):
    return host_of(instance) != LOCAL


class Forward(QObject):
    """One `ssh -N -L` of a socket on HOST to a socket here. STATE: "idle" (not started), "starting" (ssh runs, its
    socket is not there yet), "up", "dropped" (it ended after it was up), "failed" (it ended before), "stopped"."""

    changed = Signal()

    def __init__(self, sai, host, remote, key=None, parent=None):
        super().__init__(parent)
        self.sai, self.host, self.remote, self.key = sai, host, str(remote), key
        self.folder, self.local, self.why = None, None, None
        self.state, self.error, self.was_up = "idle", "", False
        self.process = None
        self.stopping = False
        self.users = 0  # the views that show it (a tab and the Operator's pane of the same start share one forward)
        hook()

    # -- life cycle --

    def start(self):
        """ssh started (not waited for: the view looks for its socket). False (and WHY) when it cannot be started."""
        self.stop(final=False)
        self.why, self.error, self.was_up, self.stopping = None, "", False, False
        try:
            if self.folder is None:
                self.folder, self.local = self.sai.forward_folder()
                self.folder, self.local = Path(self.folder), Path(self.local)
                sweep(self.folder.parent, keep=self.folder)
            argv = self.sai.forward_argv(self.host, self.local, self.remote)
        except (ValueError, OSError) as exc:
            return self.fail(tr("The browser's display cannot be forwarded from {host}: {why}",
                                host=printable(self.host), why=error_words(exc)))
        process = QProcess(self)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
        process.setStandardInputFile(QProcess.nullDevice())
        process.readyReadStandardError.connect(self.read_error)
        process.errorOccurred.connect(self.process_error)
        process.finished.connect(self.process_finished)
        process.started.connect(self.process_started)
        self.process, self.state = process, "starting"
        applog.log("INFO", "browser", f"forwarding the browser's display of {printable(self.host)} "
                                      f"({applog.redact(self.remote)}) to {self.local}")
        process.start(argv[0], argv[1:])
        self.changed.emit()
        return True

    def process_started(self):
        with contextlib.suppress(OSError, AttributeError, TypeError):
            pid = int(self.process.processId())
            if pid > 0 and self.folder is not None:
                (self.folder / PID_FILE).write_text(f"{pid} {os.getpid()}\n")

    def read_error(self):
        if self.process is None:
            return
        data = bytes(self.process.readAllStandardError()).decode("utf-8", "replace")
        self.error = (self.error + data)[-STDERR_LIMIT:]

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart and self.state == "starting":
            self.error = tr("ssh could not be started")
            self.end("failed")

    def process_finished(self, _code=0, _status=None):
        if self.process is None or self.stopping:
            return
        self.read_error()
        self.end("dropped" if self.was_up or self.local_socket() else "failed")

    def end(self, state):
        if self.state in ("stopped", state) or self.state == "failed":
            return
        self.state = state
        line = last_line(self.error)
        applog.log("WARNING", "browser", f"the forward of the browser of {printable(self.host)} ended ({state}): "
                                         f"{applog.redact(line or '?')}")
        self.why = self.reason(line)
        self.drop_socket()
        self.changed.emit()

    def reason(self, line):
        if self.state == "dropped":
            text = tr("The connection to {host} that carries the browser's display ended", host=printable(self.host))
        else:
            text = tr("The connection to {host} for the browser's display could not be made", host=printable(self.host))
        return f"{text}: {printable(line)[:300]}" if line else text

    def fail(self, why):
        self.state, self.why = "failed", why
        applog.log("WARNING", "browser", f"the browser's display of {printable(self.host)} is not forwarded: "
                                         f"{applog.redact(why)}")
        self.changed.emit()
        return False

    def alive(self):
        return self.process is not None and self.process.state() != QProcess.ProcessState.NotRunning

    def local_socket(self):
        """Its socket is there (ssh made it: the forward is up)."""
        try:
            return self.local is not None and stat.S_ISSOCK(os.lstat(self.local).st_mode)
        except OSError:
            return False

    def check(self):
        """None when the socket is there and ssh runs; else (kind, text): "wait" - ssh connects -, or "lost" - it ended
        (its reason) - or "failed" - it could not be made."""
        if self.state in ("dropped", "failed", "idle", "stopped"):
            why = (self.why or tr("The connection to {host} for the browser's display is not there",
                                  host=printable(self.host))).rstrip()
            # (its reason is a sentence of its own: ssh's last words often end without a full stop, or there are none)
            return ("lost" if self.state == "dropped" else "failed",
                    why + ("" if why.endswith((".", "!", "?", "…")) else ".") + " " + tr("Reconnect makes it again."))
        if not self.alive():
            self.read_error()
            self.end("dropped" if self.was_up else "failed")
            return self.check()
        if self.local_socket():
            if not self.was_up:
                self.was_up, self.state = True, "up"
                applog.log("INFO", "browser", f"the forward of the browser's display of {printable(self.host)} is up")
            return None
        return "wait", tr("Connecting to {host}…", host=printable(self.host))

    def remake(self):
        """Reconnect: a forward that ended is made again (a running one stays). True when one runs now."""
        if self.alive() and self.state in ("starting", "up"):
            return True
        return self.start()

    def release(self):
        """A view that used it is done: the forward ends with the last one."""
        self.users -= 1
        if self.users <= 0:
            self.stop()

    def retarget(self, remote):
        """The start runs again with another run: its socket on the host moved - the forward is made for the new one."""
        if str(remote) == self.remote:
            return False
        self.remote = str(remote)
        self.start()
        return True

    def stop(self, final=True):
        """ssh ended, its socket removed; FINAL: the forward's folder too, and it is forgotten."""
        process, self.process = self.process, None
        self.stopping = True
        if process is not None:
            for signal_ in (process.readyReadStandardError, process.errorOccurred, process.finished, process.started):
                with contextlib.suppress(RuntimeError, TypeError):
                    signal_.disconnect()
            if process.state() != QProcess.ProcessState.NotRunning:
                # (ssh -N holds nothing to flush: SIGKILL, now - the app may be ending; the process is reaped when its
                # finish is seen, or by init)
                process.setParent(None)
                _dying.add(process)
                process.finished.connect(lambda *_a, p=process: reaped(p))
                process.kill()
            else:
                process.deleteLater()
        self.drop_socket()
        if final:
            self.state = "stopped"
            if self.folder is not None:
                shutil.rmtree(self.folder, ignore_errors=True)
            if _forwards.get(self.key) is self:
                del _forwards[self.key]
            applog.log("INFO", "browser", f"the forward of the browser's display of {printable(self.host)} ended")
        self.stopping = False

    def drop_socket(self):
        if self.local is not None:
            with contextlib.suppress(OSError):
                os.unlink(self.local)


def reaped(process):
    """An ended forward's ssh has finished: forgotten and its QProcess deleted - unless the app's end destroyed it
    already (its last finished signal comes from its destructor then: "already deleted" was an ERROR in app.log at
    each quit with a host's browser open, live check 2027-01-01)."""
    _dying.discard(process)
    with contextlib.suppress(RuntimeError):
        process.deleteLater()


def last_line(text):
    """The last line of ssh's own words that says something (the reason it ended), printable."""
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    return printable(lines[-1])[:300] if lines else ""


def of(sai, instance, browser=None):
    """The Forward of INSTANCE's browser when INSTANCE is a start of another host (made and started - once per start:
    the same one asked again, its socket moved when the start ran again), else None."""
    if not is_remote(instance):
        return None
    from . import vnc_view
    browser = browser or vnc_view.browser_record(instance)
    key = getattr(instance, "key", None) or f"{host_of(instance)}:{getattr(instance, 'name', '')}"
    found = _forwards.get(key)
    if found is not None:
        found.retarget(browser["vnc"])
        found.users += 1
        return found
    found = Forward(sai, host_of(instance), browser["vnc"], key)
    found.users = 1
    _forwards[key] = found
    found.start()
    return found


def rekey(forward, key):
    """FORWARD is found by KEY from now on (its start is listed by another key: its run first, then its session)."""
    if _forwards.get(forward.key) is forward:
        del _forwards[forward.key]
    forward.key = key
    _forwards.setdefault(key, forward)


def stop_all():
    """Every forward ends (the app quits)."""
    for forward in list(_forwards.values()):
        with contextlib.suppress(RuntimeError):
            forward.stop()


def hook():
    """The forwards end with the app (once)."""
    global _hooked
    if _hooked:
        return
    app = QCoreApplication.instance()
    if app is not None:
        app.aboutToQuit.connect(stop_all)
        _hooked = True


def sweep(base, keep=None):
    """The folders of forwards of an app that ended without ending them (a crash, a kill) in BASE: their ssh, if it
    still runs, is ended and the folder removed. A forward is another app's - left alone - while the app that made it
    (its pid is in the pid file beside ssh's) runs; the folder KEEP is this app's own new one."""
    try:
        entries = [entry for entry in Path(base).iterdir() if entry.is_dir() and not entry.is_symlink()
                   and entry != keep]
    except OSError:
        return
    own = {Path(forward.folder) for forward in _forwards.values() if forward.folder is not None}
    for folder in entries:
        if folder in own:
            continue
        try:
            ssh, app = (int(word) for word in (folder / PID_FILE).read_text().split()[:2])
        except (OSError, ValueError):
            ssh, app = 0, 0
        if app > 0 and app != os.getpid() and alive(app):
            continue  # (another app of this user is using it)
        if ssh > 0 and carries(ssh, folder):
            with contextlib.suppress(OSError):
                os.kill(ssh, signal.SIGTERM)
        shutil.rmtree(folder, ignore_errors=True)
        applog.log("INFO", "browser", f"a forward folder an app left behind is removed: {folder.name}")


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True  # (not ours to signal: it exists)
    return True


def carries(pid, folder):
    """PID is a live ssh whose command line names FOLDER (never another process whose pid was reused)."""
    if not alive(pid):
        return False
    try:
        line = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
    except OSError:
        return False  # (macOS: no /proc to read - the folder is removed, an ssh left over is not found)
    return "ssh" in line and str(folder) in line
