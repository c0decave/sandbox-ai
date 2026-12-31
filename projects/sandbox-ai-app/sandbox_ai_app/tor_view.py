"""Whether the Tor of a start works right now (user 2026-11-29: "It is unclear, when you use the browser behind Tor for
example, whether Tor really works right now - how do we solve that?" - "a Tor check, but WITHOUT revealing that it comes
from sandbox-ai - e.g. show Tor in the Board's tools or logs, or the currently connected circuits").

What it shows comes from tor ITSELF (`sandbox-ai tor status START --json` on the start's host: its control socket,
over podman exec in its Tor container): the bootstrap phase, the circuits with the relay of each hop and its country,
the streams, tor's version and its own warnings - and tor's own log lines in the log viewer. No request goes to an
outside service (no check.torproject.org from the app or from sandbox-ai): nothing marks any traffic as this program's.

- TorIndicator: a small round icon (green: tor works - bootstrapped, a circuit built; amber: it is starting or has no
  circuit; red: it does not answer; grey: not known yet) with a tooltip (bootstrapped N %, circuits N). It reads again
  every POLL_MS while it is shown, in the background. A click opens the TorWindow. It is a widget of its own that any
  place of the app can put where it shows a start: the browser view's title strip (vnc_view.BrowserPanel), the Board's
  VPN part on an active board, the Sessions page's Tor part.
- TorWindow: the circuits (relays per hop, with the country), tor's warnings and its status, "New circuits" (tor's
  SIGNAL NEWNYM: connections opened from now on use new circuits; a page that is open keeps its own until it is
  loaded again - Tor Browser's own "New identity", which also restarts the browser, is the browser view's button) and
  Tor log (the log viewer on tor's own lines).

Nothing here reaches tor itself: the app asks sandbox-ai, on this machine or over SSH on the host that runs the start;
tor's control port stays closed to the agent, which shares the pod's loopback (tor's control socket is a Unix socket
in the Tor container's own folder)."""
from __future__ import annotations

import time
from types import SimpleNamespace

from PySide6.QtCore import QLocale, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QHeaderView, QPlainTextEdit, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import applog, theme
from .files import printable, printable_text
from .i18n import N_, tr
from .name_fields import alive
from .tor_read import read  # noqa: F401  (in the background only; tor_read.py)
from .widgets import (MONO, background, button, close_controls, explanation, plain_label, safe_tooltip, set_enabled,
                      show_modeless)

LOCAL = "local"
POLL_MS = 15_000          # how often a shown indicator reads tor again
NOT_SHOWN = object()      # (what the window shows of tor's circuits: nothing yet)
WINDOW_MS = 10_000        # how often an open window does
KNOWN_FOR = 120.0         # seconds a read is shown again by another place without asking anew (the Sessions row)
STATES = {"ready": N_("Tor works"), "bootstrapping": N_("Tor is starting"), "no-circuits": N_("Tor has no circuit"),
          "down": N_("Tor does not answer"), "unknown": N_("Tor: not known yet")}
COLOUR = {"ready": "ok", "bootstrapping": "warn", "no-circuits": "warn", "down": "bad", "unknown": "muted"}
# What a refusal of `sandbox-ai tor status` (its "code") means for the indicator: grey, with the words of the refusal.
GREY_CODES = ("not-running", "starting", "paused", "not-tor", "old-container", "too-old", "failed", "refused")
LAST = {}                 # {(host, start): (monotonic time, status or None, error text or None)}: what was read last


def start_key(host, start):
    return (host or LOCAL, str(start))


def remember(host, start, status, error):
    LAST[start_key(host, start)] = (time.monotonic(), status, error)


def known(host, start):
    """(status, error) of the last read of START, or (None, None) when there is none or it is old."""
    found = LAST.get(start_key(host, start))
    if not found or time.monotonic() - found[0] > KNOWN_FOR:
        return None, None
    return found[1], found[2]


def state_of(status):
    state = status.get("state") if isinstance(status, dict) else None
    return state if state in COLOUR else "unknown"


def circuits_text(status):
    return tr("circuits {circuits}, streams {streams}", circuits=status.get("circuits_built", 0),
              streams=status.get("streams", 0))


def summary(status, error=None):
    """One line of what tor says (the indicator's tooltip, the window's head, the Sessions row)."""
    if not isinstance(status, dict):
        return tr("Tor: not known - {why}", why=printable_text(error)) if error else tr(STATES["unknown"])
    state = state_of(status)
    problem = status.get("problem") if isinstance(status.get("problem"), dict) else None
    if state == "down":
        return tr("Tor does not answer: {why}", why=printable_text((problem or {}).get("error") or "?"))
    boot = status.get("bootstrap") if isinstance(status.get("bootstrap"), dict) else {}
    text = tr(STATES[state]) + " - " + tr("bootstrapped {percent} %", percent=boot.get("percent", 0)) + ", " + \
        circuits_text(status)
    if status.get("version"):
        text += ", " + tr("tor {version}", version=printable(status["version"]))
    if state == "bootstrapping" and boot.get("summary"):
        text += " (" + printable_text(boot["summary"]) + ")"
    return text


def icon_of(state, size=14):
    """The status colour as a small round icon (theme.dot: also visible in a selected row)."""
    icon = theme.dot(COLOUR.get(state, "muted"), size)
    return icon


def country_text(code):
    """The country's name in the app's language with its code (DE: Germany (DE)), the code alone for a country Qt does
    not know; "?" for none (tor has no GeoIP entry: a bridge, an unlisted address)."""
    if not code:
        return "?"
    shown = code.upper()
    try:
        territory = QLocale.codeToTerritory(shown) if hasattr(QLocale, "codeToTerritory") else \
            QLocale.codeToCountry(shown)
        if territory in (getattr(QLocale, "Territory", QLocale).AnyTerritory if hasattr(
                getattr(QLocale, "Territory", None), "AnyTerritory") else QLocale.AnyCountry,):
            return shown  # (not a country Qt knows)
        locale = QLocale()
        name = locale.territoryToString(territory) if hasattr(locale, "territoryToString") else \
            locale.countryToString(territory)
        return f"{name} ({shown})" if name else shown
    except (AttributeError, TypeError, RuntimeError):
        return shown


def role_text(index, count, purpose):
    """The role of hop INDEX (0 ...) of a circuit of COUNT hops: its entry (a guard, or a bridge), its middle relay, its
    exit (of a general circuit; the last hop of another purpose is its end)."""
    if index == 0:
        return tr("entry")
    if index == count - 1:
        return tr("exit") if purpose.upper() == "GENERAL" else tr("last hop")
    return tr("middle")


class TorIndicator(QToolButton):
    """The small Tor icon of one start (see the module's text). Hidden until bound to a start (bind): the place that has
    it (the browser view's strip) makes it appear only where the start is behind Tor. SAI: the backend."""

    changed = Signal()  # what it shows was read anew

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("torIndicator")
        self.setAutoRaise(True)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.setIconSize(QSize(14, 14))
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.sai = self.host = self.start = self.instance = None
        self.name, self.status, self.error, self.reading = "", None, None, False
        self.window_ = None
        self.painted = None  # (state, text) as painted
        self.timer = QTimer(self)
        self.timer.setInterval(POLL_MS)
        self.timer.timeout.connect(self.refresh)
        self.clicked.connect(lambda _=False: self.open_window())
        self.paint()
        self.hide()

    # -- what it shows --

    def bind(self, sai, host, start, name="", instance=None):
        """Show the Tor of START (as `sandbox-ai tor status` on HOST takes it); NAME: as the app names it. It reads at
        once and then every POLL_MS while shown."""
        self.sai, self.host, self.start, self.name, self.instance = sai, host or LOCAL, str(start), name, instance
        self.setVisible(True)
        found, error = known(self.host, self.start)
        if found is not None or error:
            self.status, self.error = found, error
            self.paint()
        self.refresh()
        return self

    def paint(self):
        state = state_of(self.status)
        text = summary(self.status, self.error)
        if self.painted == (state, text):
            return  # (the same again: a new icon asks the layout around the button for a layout, at every read)
        self.painted = (state, text)
        self.setIcon(icon_of(state))
        self.setToolTip(safe_tooltip(text + "\n" + tr("Click: its circuits, warnings and log. Read from tor itself, "
                                                      "nothing is asked of a service on the internet.")))
        self.setAccessibleName(tr("Tor status"))
        self.setAccessibleDescription(text)
        self.setProperty("torState", state)

    def refresh(self):
        """Read tor again, in the background (not while a read runs)."""
        if self.reading or self.sai is None or not alive(self):
            return
        self.reading = True
        sai, host, start = self.sai, self.host, self.start
        background(lambda: read(sai, host, start), owner=self, timeout=120, work=False,
                   what="sandbox-ai tor status", done=lambda result, error: self.read_done(host, start, result, error))

    def read_done(self, host, start, result, error):
        if not alive(self):
            return
        self.reading = False
        if (host, start) != (self.host, self.start):
            return
        status, why = result if error is None and isinstance(result, tuple) else (None, printable_text(error))
        remember(host, start, status, why)
        if status is None:
            applog.log("DEBUG", "tor", f"the Tor of {printable(self.name or start)} not read: {applog.redact(why or '')}")
        self.status, self.error = status, why
        self.paint()
        self.changed.emit()
        if self.window_ is not None and alive(self.window_):
            self.window_.show_status(status, why)

    # -- while shown --

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if self.sai is not None:
            self.timer.start()

    def hideEvent(self, event):  # noqa: N802
        super().hideEvent(event)
        self.timer.stop()

    def open_window(self):
        if self.sai is None:
            return None
        self.window_ = open_window(self, self.sai, self.host, self.start, self.name, self.instance)
        return self.window_


def log_instance(host, start, name):
    """What run_logs takes as the start whose log is opened, for a place that has the start's name only."""
    return SimpleNamespace(host=host or LOCAL, name=start, kind="run", run=start, ident=None, session=None, mcp=None,
                           key=f"tor:{start}", state="running", project=None, title=name or start)


WINDOWS = {}  # {(host, start): its open TorWindow}


def open_window(parent, sai, host, start, name="", instance=None):
    """The window of START's Tor: the one open raised, else a new one shown (not modal)."""
    key = start_key(host, start)
    window = WINDOWS.get(key)
    if window is not None and alive(window):
        if window.isMinimized():
            window.showNormal()
        window.raise_()
        window.activateWindow()
        return window
    window = TorWindow(parent.window() if isinstance(parent, QWidget) else None, sai, host or LOCAL, start, name, instance)
    WINDOWS[key] = window
    window.destroyed.connect(lambda _=None, k=key: WINDOWS.pop(k, None))
    show_modeless(window)
    return window


class TorWindow(QDialog):
    """The Tor of one start, from tor itself (see the module's text): a head with the status, the circuits as a tree
    (a circuit's row, below it the relay of each hop with its country and address), tor's warnings, and the buttons
    Refresh, New circuits, Tor log and Close."""

    def __init__(self, parent, sai, host, start, name="", instance=None):
        super().__init__(parent)
        self.sai, self.host, self.start, self.name = sai, host or LOCAL, str(start), name or str(start)
        self.instance = instance or log_instance(self.host, self.start, self.name)
        self.reading = self.renewing = self.answered = False
        self.shown_state, self.shown_circuits = None, NOT_SHOWN  # (what the tree and the icon show: not made again for the same)
        self.notice = ""  # what the last New circuits said: kept beside the status until Refresh
        self.setObjectName("torWindow")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        where = "" if self.host == LOCAL else " " + tr("on {host}", host=printable(self.host))
        self.setWindowTitle(tr("Tor of {name}", name=printable(self.name)) + where)
        layout = QVBoxLayout(self)
        head = QHBoxLayout()
        self.dot = QToolButton()
        self.dot.setAutoRaise(True)
        self.dot.setEnabled(False)
        self.dot.setIconSize(QSize(18, 18))
        self.dot.setAccessibleName(tr("Tor status"))
        self.head = plain_label("", selectable=True)
        self.head.setObjectName("torHead")
        head.addWidget(self.dot)
        head.addWidget(self.head, 1)
        layout.addLayout(head)
        self.note = explanation(tr("Read from tor itself (its control socket in the Tor container): nothing is asked of "
                                   "a service on the internet, nothing marks a request as this program's."))
        layout.addWidget(self.note)
        self.tree = QTreeWidget()
        self.tree.setObjectName("torCircuits")
        self.tree.setHeaderLabels([tr("Circuit / hop"), tr("Relay"), tr("Country"), tr("Address"), tr("State")])
        self.tree.setRootIsDecorated(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setAccessibleName(tr("Circuits of tor"))
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.tree, 3)
        layout.addWidget(plain_label(tr("tor's warnings and errors (newest last)"), role="secondary"))
        self.warnings = QPlainTextEdit()
        self.warnings.setReadOnly(True)  # plain text: what tor logged is never read as markup
        self.warnings.setFont(MONO)
        self.warnings.setMaximumBlockCount(200)
        self.warnings.setAccessibleName(tr("Warnings of tor"))
        layout.addWidget(self.warnings, 1)
        self.status_line = plain_label("", role="secondary", selectable=True)
        layout.addWidget(self.status_line)
        row = QHBoxLayout()
        self.refresh_button = button(tr("Refresh"), tr("Read tor again"), lambda: self.refresh())
        self.renew_button = button(tr("New circuits"), tr(
            "Tor's own signal for new circuits (NEWNYM): connections opened from now on use new circuits; a page that "
            "is open keeps its own until it is loaded again. Tor Browser's New identity, which also restarts it, is in "
            "its view"), lambda: self.renew())
        self.log_button = button(tr("Tor log"), tr("Tor's own log lines in the log viewer"), lambda: self.open_log())
        close = button(tr("Close"), tr("Close this window"), lambda: self.close())
        for widget in (self.refresh_button, self.renew_button, self.log_button):
            row.addWidget(widget)
        row.addStretch(1)
        row.addWidget(close)
        layout.addLayout(row)
        self.timer = QTimer(self)
        self.timer.setInterval(WINDOW_MS)
        self.timer.timeout.connect(self.load)
        self.resize(900, 620)
        close_controls(self)
        found, error = known(self.host, self.start)
        self.show_status(found, error)
        self.load()
        self.timer.start()

    # -- reading --

    def refresh(self):
        """Read tor again (the button): the status line says "Reading…" meanwhile, as at the first read."""
        self.notice = ""
        self.answered = False
        self.load()

    def load(self):
        """Read tor with its circuits, in the background."""
        if self.reading or not alive(self):
            return
        self.reading = True
        if not self.answered:  # (what is shown stays until the answer: "Reading…" and back laid the window out
            self.status_line.setText(tr("Reading…"))  # twice at every read, every ten seconds)
        sai, host, start = self.sai, self.host, self.start
        background(lambda: read(sai, host, start, True), owner=self, timeout=150, work=False,
                   what="sandbox-ai tor status --circuits", done=self.loaded)

    def loaded(self, result, error):
        if not alive(self):
            return
        self.reading = False
        self.answered = True
        status, why = result if error is None and isinstance(result, tuple) else (None, printable_text(error))
        remember(self.host, self.start, status, why)
        self.show_status(status, why)

    def show_status(self, status, error=None):
        """Show STATUS (tor's document, or None with ERROR: why there is none)."""
        if not alive(self):
            return
        state = state_of(status)
        if self.shown_state != state:  # (a new icon asks its button for a new layout)
            self.shown_state = state
            self.dot.setIcon(icon_of(state, 18))
        self.head.setText(summary(status, error))
        self.offer_fix(status, error)
        circuits = (status or {}).get("circuits")
        if self.shown_circuits is NOT_SHOWN or circuits != self.shown_circuits:
            self.shown_circuits = circuits  # (the same circuits: the tree, its folds, selection and scroll stay)
            self.fill_circuits(status)
        lines = [printable_text(line) for line in (status or {}).get("warnings") or [] if isinstance(line, str)]
        text = "\n".join(lines) if lines else tr("none")
        if text != self.warnings.toPlainText():  # (set again, the text marked in it and its scroll position are gone)
            self.warnings.setPlainText(text)
        boot = (status or {}).get("bootstrap") or {}
        notes = []
        if boot.get("warning"):
            notes.append(tr("Bootstrap warning: {warning}", warning=printable_text(boot["warning"])))
        traffic = (status or {}).get("traffic") or {}
        if traffic:
            from . import files
            notes.append(tr("Since tor started: read {read}, written {written}.", read=files.size_text(traffic.get("read", 0)),
                            written=files.size_text(traffic.get("written", 0))))
        self.status_line.setText(" ".join([*([self.notice] if self.notice else []), *notes]) if status is not None
                                 else " ".join(filter(None, [self.notice, printable_text(error or "")])))
        set_enabled(self.renew_button, status is not None and state != "down" and not self.renewing,
                    tr("Tor does not answer: there is nobody to ask for new circuits."))

    def offer_fix(self, status, error):
        """What fixes what the head says, as a button beside it (dead-end round R08: words only before): a tor that
        does not answer - its container gone or hung, one of an older sandbox-ai - the start's restart (the Sessions
        page's: asked first, in a terminal tab on its host), a paused start its resume (asked once), then tor read
        again."""
        code = getattr(error, "code", None)
        name = self.start
        if code == "paused":
            from . import live_fixes
            self.head.offer(tr("Resume {name}…", name=printable(self.name)), lambda: live_fixes.resume_then(
                self, self.sai, self.host, name, self.refresh, tr("Tor of {name}", name=printable(self.name)),
                str(error)))
        elif state_of(status) == "down" or code in ("old-container", "failed"):
            from . import restart_question
            self.head.offer(tr("Restart {name}…", name=printable(self.name)),
                            lambda: restart_question.restart_now(self, self.sai, self.host, name))

    def fill_circuits(self, status):
        self.tree.clear()
        circuits = (status or {}).get("circuits")
        if not isinstance(circuits, list):
            return
        for circuit in circuits:
            if not isinstance(circuit, dict):
                continue
            hops = [hop for hop in circuit.get("hops") or [] if isinstance(hop, dict)]
            streams = circuit.get("streams") or 0
            state = printable(circuit.get("status") or "").lower()
            top = QTreeWidgetItem([
                tr("#{id}: {purpose}", id=printable(circuit.get("id")), purpose=printable(circuit.get("purpose") or "?").lower()),
                "", "", "", state + (" - " + tr("streams {count}", count=streams) if streams else "")])
            self.tree.addTopLevelItem(top)
            for index, hop in enumerate(hops):
                relay = printable(hop.get("nickname") or "") or printable(str(hop.get("fingerprint") or "")[:8])
                flags = [printable(flag) for flag in hop.get("flags") or [] if isinstance(flag, str)]
                item = QTreeWidgetItem(top, [role_text(index, len(hops), str(circuit.get("purpose") or "")),
                                             relay, country_text(hop.get("country")), printable(hop.get("address") or ""),
                                             " ".join(flag for flag in flags if flag in ("Guard", "Exit", "Stable", "Fast"))])
                item.setToolTip(1, safe_tooltip(printable(hop.get("fingerprint") or "")))
            top.setExpanded(state == "built")

    # -- the buttons --

    def renew(self):
        """tor's SIGNAL NEWNYM (sandbox-ai tor new-identity), then read again."""
        if self.renewing:
            return
        self.renewing = True
        set_enabled(self.renew_button, False, tr("Asking tor for new circuits…"))
        sai, host, start = self.sai, self.host, self.start

        def done(result, error):
            if not alive(self):
                return
            self.renewing = False
            if error is not None:
                self.notice = tr("Not done: {error}", error=printable_text(error))
                applog.log("INFO", "tor", f"new circuits for {printable(start)} not asked for: "
                                          f"{applog.error_text(error)}")
            else:
                wait = (result or {}).get("wait") or 0
                self.notice = tr("Tor was asked for new circuits: connections opened from now on use them; "
                                 "a page that is open keeps its own until it is loaded again.") + (
                    " " + tr("It delays them by {seconds} s (tor limits the signal).", seconds=wait) if wait else "")
                applog.log("INFO", "tor", f"new circuits asked for the Tor of {printable(start)}")
            self.load()
        background(lambda: sai.tor_new_identity(host, start), owner=self, timeout=120, work=True,
                   what="sandbox-ai tor new-identity", done=done)

    def open_log(self):
        from . import run_logs
        run_logs.open_viewer(self, self.sai, self.instance, "tor")

    def closeEvent(self, event):  # noqa: N802
        self.timer.stop()
        super().closeEvent(event)


# -- where it is put --

def start_of(instance):
    """(host, start) of the start INSTANCE as `sandbox-ai tor ...` there takes it (as the Sessions page names it to
    every command: a local session by its session name)."""
    host = getattr(instance, "host", LOCAL) or LOCAL
    return host, (instance.session if host == LOCAL and getattr(instance, "session", None) else instance.name)


def behind_tor(instance):
    """Whether the start INSTANCE runs behind a Tor profile (its run's record: sandbox-ai list --json "vpn_type")."""
    record = getattr(instance, "record", None)
    return isinstance(record, dict) and record.get("vpn_type") == "tor"


def bind_panel(panel, sai, instance):
    """The Tor indicator of the browser view PANEL (its strip's slot) shows the Tor of INSTANCE, when that start runs
    behind Tor. Anything that is no browser view, or a start without Tor, is left as it is."""
    indicator = getattr(panel, "tor_indicator", None)
    if indicator is None or instance is None or sai is None or not behind_tor(instance):
        return False
    host, start = start_of(instance)
    if (indicator.host, indicator.start) != (host, start) or indicator.sai is not sai:
        indicator.bind(sai, host, start, str(getattr(instance, "name", "") or start), instance)
    return True


class TorRow(QWidget):
    """A row for a place that lists what a start has (the Board's VPN part on an active board): the indicator and what
    tor says in words, one line; a click on either opens the TorWindow."""

    def __init__(self, sai, host, start, name="", instance=None, parent=None):
        super().__init__(parent)
        self.setObjectName("torRow")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.indicator = TorIndicator(self)
        self.label = plain_label("", role="secondary", selectable=True)
        self.details = button(tr("Tor status…"), tr("Its circuits (the relays per hop with their countries), tor's "
                                                    "warnings and log, New circuits"), lambda: self.indicator.open_window())
        row.addWidget(self.indicator)
        row.addWidget(self.label, 1)
        row.addWidget(self.details)
        self.indicator.changed.connect(self.refresh_label)
        self.indicator.bind(sai, host, start, name, instance)
        self.refresh_label()

    def refresh_label(self):
        if alive(self):
            self.label.setText(summary(self.indicator.status, self.indicator.error))
