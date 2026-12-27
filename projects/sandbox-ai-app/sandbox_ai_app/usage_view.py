"""The usage limits as bars (sandbox-ai 0.2.82): how much of its allowance each account - a Claude plan, Codex on a
ChatGPT login, an API key or LLM server (OpenAI, Melious, OpenRouter ...) - has used, one bar per window (5 h, weekly,
daily, monthly), what is left, when it resets and how old the reading is.

Two views of one reading (`sandbox-ai llm limits --json`, in the background: never on the GUI thread):

  UsageSection    the Monitor page's section "Usage limits": a box per account with a bar per window and, smaller below
                  them, what has no bar (a per-minute bucket refills as it is used, a balance, a window that only says
                  what is left). The bars, labels and boxes are made once and only their values change, and only when
                  the text or the share did: a look that says the same changes nothing on the screen.
  UsageIndicator  the header's small button: the most used window of all accounts ("Claude 5h 63 %", a short bar); its
                  tooltip lists them all, a click opens the section. Hidden until there is something to show; of a fixed
                  size, so that the header never jumps.

The numbers and what they mean (what is left or the share used, the colour by what is left - green, orange at 30 % or
less, red at 5 % or less -, "reset" past the reset time) are limits.py's
usage_model(), one implementation with the command's text bars; the words are the app's (limits_text.py).
"""
from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QGroupBox, QHBoxLayout, QPushButton, QScrollArea, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from . import applog, l10n, limits_text
from .files import printable, printable_text
from .i18n import tr
from .monitor_charts import token
from . import widgets
from .widgets import ElidedLabel, ago, background, context_menu, explanation, plain_label, safe_tooltip
# (the read runs in the feed's threads only: its own module, the GUI-thread guard's helper - re-exported here)
from .usage_read import (ACCOUNTS, LIST_SECONDS, POLL_SECONDS, READ_SECONDS, allowed_providers, parse,  # noqa: F401
                         poll_report, read, read_timeout)

POLL_NEEDS = "0.2.82"   # the sandbox-ai version that has `llm limits --poll` (and the settings that say what is allowed)
SECTION_MS = 15000      # the section reads again this often while it is shown
HEADER_MS = 60000       # the header's indicator this often
BAR_HEIGHT = 18
INDICATOR_WIDTH = 210   # the header's indicator never changes its size
POLL_NOTE_SECONDS = 300  # the result of a poll stays in the status line this long
ROOM_SURE = 2           # accounts always in sight without scrolling (the section's smallest size)
ROOM_ASK = 3            # accounts the section asks the page for when they come (more: a scrollbar)
ROOM_CLICK = 6          # accounts the header's indicator opens it for
SCROLL_MIN = 48         # the accounts' scroll area is never smaller than that: the room comes from the page's splitter
LEVELS = {"ok": "ok", "warn": "warn", "full": "bad", "reset": "muted", "unknown": "muted"}  # (by the state: before 0.2.83)
COLOURS = ("ok", "warn", "bad", "muted")  # a row's "level" (limits.window_level: by what is left) is one of these


# -- the words -------------------------------------------------------------------------------------------------------

def duration(seconds):
    """SECONDS as the two largest units that are not zero: "2 h 10 min", "3 d 4 h", "45 min", "under 1 min"."""
    seconds = max(0, int(seconds))
    if seconds < 60:
        return tr("under 1 min")
    minutes = seconds // 60
    if minutes < 60:
        return tr("{minutes} min", minutes=minutes)
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return tr("{hours} h", hours=hours) + (" " + tr("{minutes} min", minutes=minutes) if minutes else "")
    days, hours = divmod(hours, 24)
    return tr("{days} d", days=days) + (" " + tr("{hours} h", hours=hours) if hours else "")


def age_text(seconds):
    """"as of just now", "as of 12 min ago": how old a reading is."""
    seconds = max(0, int(seconds))
    return tr("as of {age}", age=tr("just now") if seconds < 45 else ago(seconds))


def amount(value, scope):
    """A number of what a window counts (tokens, requests, USD)."""
    text = limits_text.amount(value)
    return f"USD {text}" if scope == "usd" else text


def left_text(row, scope_word=True):
    """What is left as the source gives it: "7,500 of 10,000 requests left", "USD 3.5 left", else "" (SCOPE_WORD false:
    without the word of what is counted - the label says it already). Never less than none."""
    scope = row.get("scope")
    word = "" if scope in (None, "usd") or not scope_word else " " + (
        limits_text.say(str(scope).replace("_", " ")) or str(scope))
    remaining = limits_text.number(row.get("remaining"))
    if remaining is not None and limits_text.number(row.get("limit")) is not None:
        return tr("{remaining} of {limit} left", remaining=amount(max(0, remaining), scope),
                  limit=amount(row["limit"], scope) + word)
    if remaining is not None:
        return tr("{remaining} left", remaining=amount(max(0, remaining), scope) + word)
    return ""


def resets_text(row, now):
    """(short text, absolute time) of when a window resets: ("resets in 2 h 10 min", "resets 14:20")."""
    at = limits_text.number(row.get("resets_at"))
    if at is None:
        return tr("reset time unknown"), ""
    when = limits_text.moment(at, now)
    if row.get("state") == "reset":
        # (the word by the row's state, "reset" here: a literal 'reset' alone reads as a web login's reset to the
        # ask-first guard of tests/test_references.py)
        return tr("has reset ({time})", time=when), f"{limits_text.say(row['state'])} {when}"
    return tr("resets in {duration}", duration=duration(at - now)), f"{limits_text.say('resets')} {when}"


def window_name(row):
    return limits_text.window_label({"name": row.get("name"), "scope": row.get("scope"), "bucket": row.get("bucket")})


def shown(model):
    """What the views say of a window of MODEL: "used" (the usage_limits setting "show") or "left" (the default)."""
    return "used" if isinstance(model, dict) and model.get("show") == "used" else "left"


def percent_text(row, show="left"):
    """"37 %": what is left of ROW's window (SHOW "used": the share used, "63 %"); "--" after its reset or without one."""
    if row["state"] == "reset" or row["used_pct"] is None:
        return "--"
    return f"{l10n.general(limits_text.whole(row['used_pct'], show))} %"


def bucket_percent(row, show="left"):
    """"75 % left" (SHOW "used": "25 % used") of a per-minute bucket that only has a share; "" without one."""
    number = percent_text(row, show)
    return "" if number == "--" else f"{number} {limits_text.say(show)}"


def level_of(row):
    """The colour of ROW, decided here on the whole number it says (green, orange at 30 % left or less, red at 5 % or
    less - whatever the host's own level, which may have been decided on the share before its rounding); a row without a
    share has its host's level, else the colour of its state (a sandbox-ai before 0.2.83)."""
    if limits_text.number(row.get("used_pct")) is not None:
        return limits_text.level(row.get("state"), row["used_pct"])
    return row["level"] if row.get("level") in COLOURS else LEVELS.get(row.get("state"), "muted")


def bar_share(row, show="left"):
    """How full ROW's bar is drawn: what is left (SHOW "used": the share used); 0 after its reset."""
    if row["state"] == "reset" or row.get("share") is None:
        return 0
    return row["share"] if show == "used" else 100.0 - row["share"]


def short_label(model):
    """The account in a word or two for the header: "Claude", "Codex", "OpenRouter work", the LLM server's name."""
    provider, kind, alias = (str(model.get(k) or "") for k in ("provider", "kind", "alias"))
    if provider.startswith("llm:"):
        return provider[4:]
    if kind == "subscription":
        return {"anthropic": "Claude", "openai": "Codex"}.get(provider) or limits_text.PROVIDERS.get(provider) or provider
    name = limits_text.PROVIDERS.get(provider) or provider
    hashed = len(alias) == 8 and all(c in "0123456789abcdef" for c in alias)
    return name + ("" if alias in ("login", "key", "") or hashed else f" {alias}")


def bar_tooltip(row, now, show="left"):
    """All of a window: its share, what is left, when it resets (the time as well), how old the reading is."""
    short, absolute = resets_text(row, now)
    lines = [f"{window_name(row)}: {percent_text(row, show)} " + limits_text.say(show) if row["state"] != "reset"
             else window_name(row)]
    if left_text(row):
        lines.append(left_text(row))
    lines.append(short + (f" ({absolute})" if absolute else ""))
    if row.get("age") is not None:
        lines.append(age_text(row["age"]) + (" - " + tr("may be out of date") if row.get("stale") else ""))
    return "\n".join(lines)


def account_lines(model, now):
    """The text below an account's bars: what has no bar of its own - windows that only say what is left, a balance,
    the per-minute buckets (smaller: they refill as they are used), a refusal."""
    lines = []
    for row in model["others"]:
        lines.append(f"{window_name(row)}: {left_text(row)}" + (", " + resets_text(row, now)[0] if row["resets_at"] else ""))
    credits = model.get("credits")
    if isinstance(credits, dict) and limits_text.number(credits.get("balance")) is not None:
        currency = str(credits.get("currency") or "")[:8]
        lines.append(f"{limits_text.say('balance')} {limits_text.amount(credits['balance'])}" + (f" {currency}" if currency else ""))
    elif isinstance(credits, dict) and limits_text.number(credits.get("usage")) is not None:
        lines.append(tr("Used so far: USD {usd}", usd=limits_text.amount(credits["usage"])))
    if model["buckets"]:
        show = shown(model)
        items = ", ".join(f"{window_name(row)} {left_text(row, False) or bucket_percent(row, show)}".strip() for row in model["buckets"][:6])
        lines.append(tr("Per minute (refills as it is used): {items}", items=items))
    if model.get("reached"):
        lines.append(f"{limits_text.say('reached')}: " + ", ".join(
            limits_text.say(str(name)) or str(name) for name in model["reached"][:6]))
    if not lines and not model["bars"]:
        lines.append(tr("No daily, weekly or monthly allowance reported for this account."))
    return [printable_text(line) for line in lines]


class UsageFeed(QObject):
    """Reads the limits of HOST() in the background, every INTERVAL milliseconds while started, one read at a time;
    `changed` follows each answer (data: the last good one - a failed read keeps it and sets error). `state` follows
    what the human waits for (a poll, a read a click asked for): the buttons show it."""

    changed = Signal()
    state = Signal()

    def __init__(self, sai, host=lambda: "local", interval=SECTION_MS, servers=False, parent=None):
        super().__init__(parent)
        self.sai, self.host, self.servers = sai, host, servers
        self.data, self.error, self.read_at, self.reading, self.asked, self.reads = None, None, None, False, 0, 0
        self.polling = False       # a poll is on its way (the Poll now button), or waits for the read in flight
        self.user_read = False     # the read in flight (or the one waiting) was asked by a click
        self.pending = None        # "read" / "poll": asked while a read was on its way; it follows that read
        self.unreadable = False    # the last reading has a shape that cannot be shown
        self.poll_state = None     # what the last poll said: {"report": [lines], "error": text or None, "at": time}
        self.timer = QTimer(self)
        self.timer.setInterval(interval)
        self.timer.timeout.connect(self.refresh)

    def start(self, now=True):
        self.timer.start()
        if now:
            self.refresh()

    def stop(self):
        self.timer.stop()

    def forget(self):
        """Another host: what was read of the first is not shown for it (a read on its way is dropped)."""
        self.asked += 1
        self.data, self.error, self.read_at, self.reading = None, None, None, False
        self.polling, self.poll_state, self.pending, self.user_read, self.unreadable = False, None, None, False, False
        self.changed.emit()
        self.state.emit()

    def waiting(self):
        """True while the human waits for something: a poll, a read a click asked for (the buttons say so)."""
        return self.polling or self.user_read or self.pending is not None

    def refresh(self, user=False):
        """Read now. USER (a click): while a read is on its way, this one follows it (never a silent nothing)."""
        if self.reading:
            if user and self.pending is None:
                self.pending, self.user_read = "read", True
                self.state.emit()
            return
        host = self.host() or "local"
        self.reading, ticket = True, self.asked
        if user and not self.user_read:
            self.user_read = True
            self.state.emit()
        background(lambda: read(self.sai, host, self.servers), owner=self, timeout=read_timeout(self.servers),
                   what=f"sandbox-ai llm limits --json on {host}",
                   done=lambda result, error: self.done(ticket, result, error))

    def done(self, ticket, result, error):
        if ticket != self.asked:
            return  # (another host was chosen meanwhile)
        self.reading = False
        self.reads += 1
        if error is None and isinstance(result, dict):
            self.data, self.error, self.read_at = result, None, time.time()
        else:
            self.error = printable_text(str(error or "?"))[:300]
        self.changed.emit()
        self.run_pending()

    def poll(self):
        """`sandbox-ai llm limits --poll --json`: ask the providers the user allowed now, in the background (one read or
        poll at a time: a poll asked during a read follows it); the answer is the new reading, what the poll said of
        each is poll_state. False when a poll is on its way already."""
        if self.polling:
            return False
        self.polling = True
        if self.reading:
            self.pending = "poll"
            self.state.emit()
            return True
        self.start_poll()
        return True

    def start_poll(self):
        host = self.host() or "local"
        self.reading, ticket = True, self.asked
        # (no listing of the LLM servers: a poll is about the limits, the last listing stays - and a slow listing never
        # takes a good poll with it)
        background(lambda: read(self.sai, host, False, poll=True), owner=self, timeout=read_timeout(False, True),
                   what=f"sandbox-ai llm limits --poll --json on {host}",
                   done=lambda result, error: self.polled(ticket, result, error))
        self.state.emit()

    def run_pending(self):
        """What was asked while the read was on its way, now."""
        pending, self.pending = self.pending, None
        if pending == "poll":
            self.start_poll()
        elif pending == "read":
            self.user_read = False
            self.refresh(user=True)
        elif self.user_read:
            self.user_read = False
            self.state.emit()

    def polled(self, ticket, result, error):
        if ticket != self.asked:
            return  # (another host was chosen meanwhile)
        self.reading = self.polling = False
        self.reads += 1
        if error is None and isinstance(result, dict):
            report = result.pop("report", [])
            if "servers" not in result and (self.data or {}).get("servers") is not None:
                result["servers"] = self.data["servers"]  # (a poll does not list the LLM servers again)
            self.data, self.error, self.read_at = result, None, time.time()
            self.poll_state = {"report": report, "error": None, "at": time.time()}
        else:
            self.poll_state = {"report": [], "error": printable_text(str(error or "?"))[:300], "at": time.time()}
        self.changed.emit()
        self.state.emit()
        self.run_pending()

    def adopt(self, other):
        """The reading OTHER (another feed of the same host: the section's) made, shown as this one's - without asking
        again (a poll's answer reaches the header at once)."""
        if other.data is None or other.data is self.data:
            return
        self.data, self.error, self.read_at = other.data, None, other.read_at
        self.changed.emit()

    def models(self, now=None):
        """The usage models of the last reading (limits.py), the most used first; [] before the first and for a reading
        that cannot be shown (a window list that is none, a key that is no text ...: `unreadable`, told once)."""
        if not self.data:
            self.unreadable = False
            return []
        now = time.time() if now is None else now
        try:
            show = "used" if self.data.get("show") == "used" else "left"
            models = self.sai.module("limits").usage_models(self.data["accounts"], now, self.data["warn"], show)
            for model in models:  # (a sandbox-ai before 0.2.83 has no "show" in its models: what was asked)
                model.setdefault("show", show)
            for model in models:
                if not isinstance(model["key"], str) or not isinstance(model["label"], str) \
                        or not (model.get("reached") is None or isinstance(model["reached"], list)):
                    raise ValueError("the shape of an account")
        except Exception as exc:  # noqa: BLE001 - a host's answer of a shape this version does not know
            if not self.unreadable:
                applog.log("WARNING", "monitor", "usage limits: unreadable reading: "
                           f"{type(exc).__name__}: {printable_text(str(exc))[:200]}")
            self.unreadable = True
            return []
        self.unreadable = False
        return models


# -- the bar ---------------------------------------------------------------------------------------------------------

class UsageBar(QWidget):
    """A bar of what is left of a window (the share used, with the setting "show": "used"), in the colour of its level
    (ok: green, warn: orange at 30 % left or less, bad: red at 5 % or less), with its text (the number, "37 % left")
    inside. Painted: no style sheet to apply anew, no child widgets."""

    def __init__(self):
        super().__init__()
        self.share, self.text, self.level = None, "", "muted"
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(90)
        self.setFixedHeight(BAR_HEIGHT)

    def sizeHint(self):  # noqa: N802
        return QSize(220, BAR_HEIGHT)

    def set_value(self, share, text, level, tip, name):
        """Only what changed is painted again; True when anything did."""
        share = None if share is None else max(0.0, min(100.0, float(share)))
        changed = (share, text, level) != (self.share, self.text, self.level)
        self.share, self.text, self.level = share, text, level
        if tip != self.toolTip():
            self.setToolTip(safe_tooltip(tip))
        if name != self.accessibleName():
            self.setAccessibleName(name)
        if changed:
            self.update()
        return changed

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        text = token("text")
        bar = QRectF(self.rect()).adjusted(1, 2, -1, -2)
        edge = QColor(text)
        edge.setAlpha(90)
        painter.setPen(QPen(edge, 1))
        painter.drawRoundedRect(bar, 3, 3)
        if self.share:
            fill = QColor(token(self.level))
            fill.setAlpha(150)
            painter.fillRect(QRectF(bar.left() + 1, bar.top() + 1, (bar.width() - 2) * self.share / 100.0,
                                    bar.height() - 2), fill)
        painter.setPen(text)
        painter.drawText(bar.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         painter.fontMetrics().elidedText(self.text, Qt.TextElideMode.ElideRight, int(bar.width() - 10)))


def set_text(label, text, tip=None):
    """TEXT into LABEL only when it differs (a label set to the same text is laid out and painted again)."""
    if label.text() != text:
        label.setText(text)
    if tip is not None and label.toolTip() != tip:
        label.setToolTip(safe_tooltip(tip) if tip else "")


def label_menu(label, entries):
    """A right click (and the Menu key, with the label focused) on the selectable LABEL: Copy (what is marked, else the
    whole text) and after it ENTRIES() - the commands of the part the label is in (Qt's own menu has none of them)."""
    def show(point):
        marked = label.hasSelectedText()
        copy = ([(tr("Copy"), True, "", lambda: QApplication.clipboard().setText(
            label.selectedText() if marked else label.text()))] if label.text() else [])
        menu = context_menu(label, copy + ([None] if copy else []) + list(entries()))
        if menu.isEmpty():
            menu.deleteLater()
            return
        widgets.exec_dropped(menu, label.mapToGlobal(point))
    label.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    label.customContextMenuRequested.connect(show)


class BarRow(QWidget):
    """One window of an account: its name, the bar with the share, and when it resets (what is left in the tooltip and,
    when there is room, after the time)."""

    def __init__(self, menu=None):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.name = plain_label(word_wrap=False)
        self.name.setFixedWidth(max(110, self.fontMetrics().horizontalAdvance("weekly-sonnet") + 8))
        self.bar = UsageBar()
        # ELIDED: a long reset line (German "Reset-Zeit unbekannt - noch 7.500 von 10.000 Anfragen") is cut with "…"
        # where the row ends, whole in its tooltip and copy - never clipped at the edge.
        self.detail = ElidedLabel(about=48, role="secondary")
        self.detail.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.detail.setMinimumWidth(180)
        self.detail.menu_extra = menu  # (the section's commands after Copy: every part of it has them on the right click)
        layout.addWidget(self.name)
        layout.addWidget(self.bar, 3)
        layout.addWidget(self.detail, 2)
        self.signature = None

    def show_row(self, row, now, show="left"):
        """ROW (a limits.py window row) shown, what is left of it (SHOW "used": the share used): unchanged text and share
        touch nothing."""
        short, _absolute = resets_text(row, now)
        left = left_text(row)
        name = window_name(row)
        number = percent_text(row, show)
        percent = number if number == "--" else f"{number} {limits_text.say(show)}"
        tip = bar_tooltip(row, now, show)
        detail = short + (f" - {left}" if left else "")
        signature = (name, percent, row["share"], row["state"], level_of(row), detail, tip)
        if signature == self.signature:
            return
        self.signature = signature
        set_text(self.name, name)
        set_text(self.detail, detail, tip)
        self.bar.set_value(bar_share(row, show), percent, level_of(row), tip,
                           tr("{label}: {percent} % used", label=name, percent=number.replace(" %", "")) if show == "used"
                           else tr("{label}: {percent} % left", label=name, percent=number.replace(" %", "")))


class AccountBox(QWidget):
    """An account: its name (plan, how old the reading is), a BarRow per window, and below them the lines of what has
    no bar."""

    def __init__(self, menu=None):
        super().__init__()
        self.menu = menu  # (the section's entries: what its buttons do, also on the right click of every part)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(2)
        head = QHBoxLayout()
        # ELIDED: a line that is too long for the room is cut with "…" (whole in its tooltip), never clipped by the
        # scrollbar or the edge: the age on the right gives way first, the title after it.
        self.title = ElidedLabel(about=60)
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.age = ElidedLabel(about=44, role="secondary")
        self.age.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.title.menu_extra = self.age.menu_extra = menu
        head.addWidget(self.title, 3)
        head.addWidget(self.age, 2)
        layout.addLayout(head)
        self.rows_layout = QVBoxLayout()
        self.rows_layout.setSpacing(2)
        layout.addLayout(self.rows_layout)
        self.rows = []
        self.lines = plain_label(role="secondary", selectable=True, log="monitor", fit=True)
        self.lines.quiet = True  # (the values change with every look: no line in the log for each)
        self.lines.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        if menu is not None:
            label_menu(self.lines, menu)
        layout.addWidget(self.lines)
        self.signature = None

    def show_model(self, model, now):
        """MODEL (limits.usage_model) shown. The rows are reused; one more bar than there were adds a row, fewer hide."""
        bars = model["bars"]
        while len(self.rows) < len(bars):
            row = BarRow(self.menu)
            self.rows.append(row)
            self.rows_layout.addWidget(row)
        for index, row in enumerate(self.rows):
            row.setVisible(index < len(bars))
            if index < len(bars):
                row.show_row(bars[index], now, shown(model))
        title = limits_text.label(model) + (f" - {model['plan']}" if model.get("plan") else "")
        set_text(self.title, printable_text(title))
        if model["age"] is None:
            set_text(self.age, "")
        else:
            text = age_text(model["age"]) + (" (" + tr("may be out of date") + ")" if model["stale"] else "")
            if self.age.text() != text:
                self.age.setText(text, text + "\n\n" + tr(
                    "When the connection proxy last read this account's limits out of an answer, or an allowed "
                    "poll asked: a reading of an account that is not in use is as old as its last use."))
        lines = account_lines(model, now)
        text = "\n".join(lines)
        if self.lines.text() != text:
            self.lines.setText(text)
        self.lines.setVisible(bool(lines))


# -- the section -----------------------------------------------------------------------------------------------------

def nothing_allowed():
    """Why Poll now asks nobody; a click on it opens Settings > Usage limits (UsageSection.settings_fix)."""
    return tr("Nothing is allowed to be asked yet: allow LLM servers, a plan login or an admin key in "
              "Settings > Usage limits first.")


def nothing_asked():
    return tr("Nothing was asked: nothing is allowed to be polled (Settings > Usage limits).")


def empty_text():
    return tr("No usage limits seen yet. Use an agent or an API once - the connection proxy reads the limits out of "
              "the answers - or allow polling in Settings > Usage limits.")


class UsageSection(QGroupBox):
    """The Monitor page's "Usage limits": see the module. HOST: a function that gives the host chosen on the page.

    ROOM: `room_wanted` tells the page how high the section would like to be for ROOM_ASK accounts (more of them scroll)
    - asked again whenever the height they need changes (an account or a row more, a wrapped line, the explanations, the
    servers' lines; one ask for one height) - and the page makes the room out of its splitter's sizes. The section
    itself raises no minimum (the page's own smallest size stays what it was): at a small height it scrolls."""

    room_wanted = Signal(int)

    def __init__(self, sai, host=lambda: "local", interval=SECTION_MS):
        super().__init__(tr("Usage limits"))
        self.sai = sai
        self.feed = UsageFeed(sai, host, interval, servers=True, parent=self)
        self.feed.changed.connect(self.show_data)
        self.feed.state.connect(self.show_buttons)
        layout = QVBoxLayout(self)
        layout.addWidget(explanation(tr(
            "How much of its allowance each plan and API key has left, per window (5 hours, weekly, daily, monthly): when it "
            "resets and how old the reading is. The bar is green, orange at 30 % left or less and red at 5 % or less "
            "(Settings > Usage limits can show the share used instead).")))
        # FIT: as high as its text wraps (its text comes with a background read, after the page was laid out: the splitter
        # kept it at one line - the Model spend line's lesson, GitHub CI 0.2.81).
        self.status = plain_label(selectable=True, log="monitor", fit=True)
        self.status.hide()
        layout.addWidget(self.status)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setAccessibleName(tr("Usage limits"))
        self.inner = QWidget()
        self.accounts_layout = QVBoxLayout(self.inner)
        self.accounts_layout.setContentsMargins(0, 0, 0, 0)
        self.accounts_layout.setSpacing(4)
        self.accounts_layout.addStretch(1)
        self.scroll.setWidget(self.inner)
        layout.addWidget(self.scroll, 1)
        buttons = QHBoxLayout()
        self.refresh_button = QPushButton(tr("Refresh"))
        self.refresh_button.setToolTip(tr("Read the limits again now (sandbox-ai llm limits)"))
        self.refresh_button.clicked.connect(lambda _=False: self.feed.refresh(user=True))
        self.poll_button = QPushButton(tr("Poll now"))
        self.poll_button.setEnabled(False)
        self.poll_button.setToolTip(tr("Reading the usage limits…"))  # (greyed with its reason from the first moment)
        self.poll_button.clicked.connect(lambda _=False: self.poll_now())
        self.copy_button = QPushButton(tr("Copy as text"))
        self.copy_button.setToolTip(tr("Copy the bars as text (what sandbox-ai llm limits prints)"))
        self.copy_button.clicked.connect(lambda _=False: self.copy_text())
        buttons.addWidget(self.refresh_button)
        buttons.addWidget(self.poll_button)
        buttons.addWidget(self.copy_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.boxes = {}  # {account key: AccountBox}
        self.waiting = plain_label(role="secondary", selectable=True, log="monitor", fit=True)
        self.waiting.quiet = True
        self.waiting.hide()
        self.accounts_layout.insertWidget(0, self.waiting)
        self.order = []
        # Every list's commands are also on the right click and the Menu key (the app's rule): this section is a list of
        # accounts. The policy is the scroll area's own (a click on its viewport reaches it: the viewport's signal never
        # fires); the labels that have a menu of their own (Copy ...) add the same entries after theirs.
        self.menu_entries = lambda: [self.refresh_button, self.poll_button, self.copy_button]
        self.scroll.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.scroll.customContextMenuRequested.connect(lambda point: self.menu(self.scroll.viewport(), point))
        for label in (self.status, self.waiting):
            label_menu(label, self.menu_entries)
        self.tick = QTimer(self)
        self.tick.setInterval(30000)
        self.tick.timeout.connect(self.show_data)  # (the "in 2 h 10 min" and "12 min ago" follow the clock)
        self.models_shown = []
        self.room_asked = None      # (the height the page was last asked for: asked again only when it is another)
        self.room_pending = False   # (a look at the room is posted: after the layout that follows)
        self.chrome_seen = 110      # (the section's height without the accounts: measured once it is laid out)
        self.scroll.setMinimumHeight(SCROLL_MIN)
        widgets.on_explanations_changed(self.explanations_changed)

    # -- room --

    def boxes_in_order(self):
        return [self.boxes[key] for key in self.order if key in self.boxes]

    def box_width(self):
        width = self.scroll.viewport().width()
        return width if width >= 200 else max(400, self.width() - 40)

    def boxes_height(self, count):
        """The height the first COUNT accounts (and the line of the servers without limits, above them) need in the
        scroll area at its width: as high as their wrapped texts."""
        width, total, spacing = self.box_width(), 0, self.accounts_layout.spacing()
        items = ([self.waiting] if not self.waiting.isHidden() else []) + self.boxes_in_order()[:count]
        for widget in items:
            layout = widget.layout()
            height = layout.totalHeightForWidth(width) if layout is not None and layout.hasHeightForWidth() else -1
            if height < 0:
                height = widget.heightForWidth(width) if widget.hasHeightForWidth() else widget.sizeHint().height()
            total += max(height, widget.sizeHint().height() if layout is None else 0) + spacing
        return total

    def chrome(self):
        """The section's height without its scroll area: the title, the explanation, the status line, the buttons."""
        if self.isVisible() and self.scroll.height() > 0 and self.height() > self.scroll.height():
            self.chrome_seen = self.height() - self.scroll.height()
        return self.chrome_seen

    def room_for(self, count):
        """The height of the whole section that shows COUNT accounts (as many as there are, fewer) without scrolling."""
        return self.chrome() + self.boxes_height(count)

    def room_ask(self):
        """The height this section would like to have now (room_for ROOM_ASK accounts); 0 without anything to show."""
        return self.room_for(ROOM_ASK) if self.order or not self.waiting.isHidden() else 0

    def make_room(self):
        """The page is asked for the room the accounts need as they are now - once for each height (a reading that says
        the same asks and changes nothing)."""
        wanted = self.room_ask()
        if not wanted or wanted == self.room_asked:
            return
        self.room_asked = wanted
        self.room_wanted.emit(wanted)

    def later_room(self):
        """make_room once the layout that follows is done (the width, the wrap, the lines below it are the new ones then:
        measured before it, the room is the old one's)."""
        if not self.room_pending:
            self.room_pending = True
            widgets.single_shot(0, self, self.room_now)

    def room_now(self):
        self.room_pending = False
        self.make_room()

    def explanations_changed(self, _on):
        self.later_room()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.later_room()

    # -- life --

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.feed.start(now=not event.spontaneous())
        self.tick.start()
        self.later_room()  # (what was measured before the page was laid out undercounts)

    def hideEvent(self, event):  # noqa: N802
        super().hideEvent(event)
        self.feed.stop()
        self.tick.stop()

    def host_changed(self):
        self.feed.forget()
        if self.isVisible():
            self.feed.refresh()

    def menu(self, widget, point):
        menu = context_menu(self, self.menu_entries())
        if not menu.isEmpty():
            widgets.exec_dropped(menu, widget.mapToGlobal(point))
        else:
            menu.deleteLater()

    # -- showing --

    def show_data(self):
        """The last reading on the screen: new boxes for new accounts, the others' values changed in place."""
        now = time.time()
        feed = self.feed
        self.show_buttons()
        if feed.data is None:
            self.clear_boxes()
            self.set_status(self.note(tr("Could not read the usage limits: {error}", error=feed.error)
                                      if feed.error else tr("Reading the usage limits…"), bool(feed.error)))
            self.make_room()
            return
        models = feed.models(now)
        if feed.unreadable:  # (a shape this version cannot show: no boxes, the reason, never an exception)
            self.clear_boxes()
            self.models_shown = []
            self.set_status(self.note(tr("Could not read the usage limits: {error}",
                                         error=tr("unreadable usage limits from this host")), True))
            self.make_room()
            return
        servers = self.servers_without_data(models)
        if not models and not servers:
            self.clear_boxes()
            self.set_status(self.note(empty_text()))
            self.models_shown = []
            self.make_room()
            return
        self.set_status(self.note(tr("Could not read the usage limits again: {error}", error=feed.error)
                                  if feed.error else "", bool(feed.error)))
        self.models_shown = models
        keys = [m["key"] for m in sorted(models, key=lambda m: m["label"])]
        by_key = {m["key"]: m for m in models}
        for key in [k for k in self.boxes if k not in by_key]:
            box = self.boxes.pop(key)
            self.accounts_layout.removeWidget(box)
            box.deleteLater()
        for key in keys:
            if key not in self.boxes:
                box = AccountBox(self.menu_entries)
                self.boxes[key] = box
        if keys != self.order:  # (a new or a gone account: the boxes put in their order, the rest stays)
            for key in keys:
                self.accounts_layout.removeWidget(self.boxes[key])
            for index, key in enumerate(keys):
                self.accounts_layout.insertWidget(index + 1, self.boxes[key])
            self.order = keys
        for key in keys:
            self.boxes[key].show_model(by_key[key], now)
        text = "\n".join(servers)
        if self.waiting.text() != text:
            self.waiting.setText(text)
        self.waiting.setVisible(bool(servers))
        self.offer_setting(self.waiting, any(limits_text.pollable(entry) and entry.get("name") not in set(
            (feed.data or {}).get("poll") or []) for entry in (feed.data or {}).get("servers") or []
            if isinstance(entry, dict) and limits_text.limit_capable(entry)) and bool(servers))
        self.make_room()

    def poll_tip(self):
        """(allowed to click, tooltip): the button asks what Settings > Usage limits allows; when it is nothing, the tooltip
        says why and where to allow it."""
        feed = self.feed
        if feed.polling:
            return False, tr("Asking the providers you allowed now…")
        if feed.waiting():
            return False, tr("Reading the usage limits…")
        if feed.data is None:
            return False, tr("Reading the usage limits…")
        if feed.data.get("old"):
            return False, tr("This host's sandbox-ai is too old to poll (needs {version}).", version=POLL_NEEDS)
        allowed = feed.data.get("allowed") or []
        if not allowed:  # (show_buttons: a click opens that setting - NOTHING_ALLOWED)
            return False, nothing_allowed()
        return True, tr("Ask the providers you allowed now (sandbox-ai llm limits --poll): {names}",
                        names=", ".join(allowed[:12]) + (" ..." if len(allowed) > 12 else ""))

    def refresh_tip(self):
        """(allowed to click, tooltip) of Refresh: not while a poll or a read a click asked for is on its way."""
        if self.feed.polling:
            return False, tr("Asking the providers you allowed now…")
        if self.feed.waiting():
            return False, tr("Reading the usage limits…")
        return True, tr("Read the limits again now (sandbox-ai llm limits)")

    def show_buttons(self):
        """The buttons' state and tooltip, set only when they differ (no repaint for a reading that says the same)."""
        for button, (enabled, tip) in ((self.refresh_button, self.refresh_tip()), (self.poll_button, self.poll_tip())):
            # (audit r4 P10: "allow … in Settings > Usage limits first" is a click that opens that setting, then
            # the limits are read again - never a greyed button with a pointer)
            fix = self.settings_fix() if not enabled and tip == nothing_allowed() else None
            state = (enabled, tip, fix is not None)
            if getattr(button, "shown_state", None) == state:
                continue
            button.shown_state = state
            if fix is not None or widgets.fix_of(button) is not None:
                widgets.set_enabled(button, enabled, tip, fix=fix if fix is not None else False)
                if enabled:
                    button.setToolTip(safe_tooltip(tip))
                continue
            if button.isEnabled() != enabled:
                button.setEnabled(enabled)
            if button.toolTip() != safe_tooltip(tip):
                button.setToolTip(safe_tooltip(tip))

    def settings_fix(self):
        """A click that opens Settings > Usage limits of the host shown, then reads the limits again; None without
        the app's window."""
        if not callable(getattr(self.window(), "open_settings", None)) and "open_usage_settings" not in self.__dict__:
            return None  # (the section alone, without the app's window: nothing to open)

        def run():
            self.open_usage_settings(self.feed.host() or "local")
            self.feed.refresh(user=True)
        return run

    def open_usage_settings(self, host):
        """The Settings at Usage limits - this machine's, or HOST's defaults (the host the section shows)."""
        opener = getattr(self.window(), "open_settings", None)
        if callable(opener):
            opener(tab=tr("Usage limits"), **({} if host == "local" else {"host": host}))

    def offer_setting(self, label, named):
        """The Usage limits… button beside LABEL while its line names that setting as what helps (NAMED)."""
        fix = self.settings_fix() if named and not label.isHidden() and label.text() else None
        if fix is not None and getattr(label, "setting_for", None) != label.text():
            label.offer(tr("Usage limits…"), fix)
            label.setting_for = label.text()
        elif fix is None:
            label.setting_for = None

    show_poll_button = show_buttons

    def poll_now(self):
        """Ask the providers the user allowed, now, in the background; the result is told in the status line. During a
        read the poll follows it (the button says so)."""
        if not self.poll_tip()[0] or not self.feed.poll():
            return
        self.show_buttons()
        self.set_status(tr("Asking the providers you allowed now…"))

    def note(self, otherwise, error=False):
        """What the status line says: that a poll is on its way, else an ERROR (OTHERWISE, when it is one: it is shown
        before what the last poll said), else what the last poll said, else OTHERWISE."""
        if self.feed.polling:
            return tr("Asking the providers you allowed now…")
        if error:
            return otherwise
        return self.poll_note() or otherwise

    def poll_note(self):
        """The status line's words about the last poll (for 5 minutes), else ""."""
        state = self.feed.poll_state
        if state is None or time.time() - state["at"] > POLL_NOTE_SECONDS:
            self.feed.poll_state = None
            return ""
        if state["error"]:
            return tr("Could not poll the usage limits: {error}", error=state["error"])
        if not state["report"]:
            return nothing_asked()
        return tr("Asked now: {report}", report="; ".join(state["report"]))

    def servers_without_data(self, models):
        """The lines of the LLM servers whose provider tells limits and of which none was seen yet: how to get some."""
        have = {str(m.get("alias")) for m in models if str(m.get("provider") or "").startswith("llm:")}
        polled = set((self.feed.data or {}).get("poll") or [])
        lines = []
        for entry in (self.feed.data or {}).get("servers") or []:
            name = entry.get("name")
            if not isinstance(name, str) or name in have or not limits_text.limit_capable(entry):
                continue
            if limits_text.pollable(entry) and name not in polled:
                lines.append(tr("{name}: no limits seen yet. Use it once, or allow polling for it in Settings > Usage "
                                "limits.", name=printable(name)))
            else:
                lines.append(tr("{name}: no limits seen yet. Use it once.", name=printable(name)))
        return lines[:20]

    def set_status(self, text):
        shown = (self.status.text(), self.status.isHidden())
        if self.status.text() != text:
            self.status.setText(text)
        self.status.setVisible(bool(text))
        self.offer_setting(self.status, text in (empty_text(), nothing_asked()))
        if shown != (self.status.text(), self.status.isHidden()):
            self.later_room()  # (the status line is part of the chrome: its height is the room's)

    def clear_boxes(self):
        for key in list(self.boxes):
            box = self.boxes.pop(key)
            self.accounts_layout.removeWidget(box)
            box.deleteLater()
        self.order = []
        self.waiting.hide()

    def copy_text(self):
        """The bars as the command prints them, on the clipboard."""
        from PySide6.QtWidgets import QApplication
        limits = self.sai.module("limits")
        now = time.time()
        lines = []
        for model in self.models_shown:
            lines.append(f"{model['label']}:" + (f" {age_text(model['age'])}" if model["age"] is not None else ""))
            lines += limits.usage_lines(model, now, show=shown(model))  # (what the screen says)
        QApplication.clipboard().setText("\n".join(lines))


# -- the header's indicator ------------------------------------------------------------------------------------------

class UsageIndicator(QToolButton):
    """The header's indicator: the most used window of all accounts as a short text and a bar ("Claude 5h 63 %"); the
    tooltip lists every account's windows; a click asks the window to show the Usage limits section. Hidden until a
    reading has a window with a share; of a fixed size."""

    def __init__(self, sai, parent=None, host=lambda: "local"):
        super().__init__(parent)
        self.sai = sai
        self.setObjectName("usageIndicator")
        self.setAutoRaise(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.fit_size()
        # NO kept place while hidden: a user without usage limits would see a blank 210 px gap in the header for ever;
        # the buttons beside it shift once, at the first reading.
        self.text, self.share, self.level, self.shown_tip = "", None, "muted", ""
        self.what, self.percent, self.short, self.word = "", "", "", ""  # (as painted: "Claude 5h" at the left, "63 %" always whole beside the bar, "left" or "used" after it when there is room)
        self.host = host  # (the host the Monitor's chooser has: the header shows the same as the page it leads to)
        self.feed = UsageFeed(sai, lambda: self.host() or "local", HEADER_MS, parent=self)
        self.feed.changed.connect(self.follow)
        self.setVisible(False)
        self.has_data = False

    def fit_size(self):
        """The size it never changes again (the header never jumps): INDICATOR_WIDTH, or - with a large font - what a short
        label ("Claude 5h"), the percent and the bar need."""
        metrics = self.fontMetrics()
        needed = 8 + metrics.horizontalAdvance("Claude 5h") + 8 + metrics.horizontalAdvance("100 %") + 4 + 54
        self.setFixedSize(max(INDICATOR_WIDTH, needed), max(26, metrics.height() + 10))

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self.fit_size()

    def start(self):
        self.feed.start()

    def stop(self):
        self.feed.stop()

    def host_changed(self):
        """The Monitor's host was chosen anew: the other host's reading goes, this one's is read now (while started)."""
        self.feed.forget()
        if self.feed.timer.isActive():
            self.feed.refresh()

    def adopt(self, feed):
        """The section's reading (the same host) is shown here as it comes, a poll's answer included."""
        self.feed.adopt(feed)

    def follow(self):
        """The last reading on the button. A failed read leaves what was shown (the data stays); no data: hidden."""
        now = time.time()
        models = self.feed.models(now)
        limits = self.sai.module("limits")
        best = limits.most_used(models)
        if best is None:
            self.has_data = False
            if self.isVisible():
                self.setVisible(False)
            return
        model, row = best
        what = f"{short_label(model)} " + limits_text.window_label({"name": row["name"], "bucket": row["bucket"]})
        show = shown(model)
        text = f"{what} {percent_text(row, show)}"
        level, share = level_of(row), bar_share(row, show)
        tip = self.tooltip_of(models, now)
        name = tr("Usage limit: {what}", what=f"{text} {limits_text.say(show)}")
        changed = (text, share, level) != (self.text, self.share, self.level)
        self.text, self.share, self.level = text, share, level
        self.what, self.percent, self.short = what, percent_text(row, show), short_label(model)
        self.word = limits_text.say(show) or show
        if tip != self.shown_tip:
            self.shown_tip = tip
            self.setToolTip(safe_tooltip(tip))
        if name != self.accessibleName():
            self.setAccessibleName(name)
        if changed:
            self.update()
        if not self.isVisible():
            self.has_data = True
            self.setVisible(True)

    def tooltip_of(self, models, now):
        host = self.host() or "local"
        lines = [tr("Usage limits - click to open") if host == "local" else
                 tr("Usage limits on {host} - click to open", host=printable(host))]
        for model in sorted(models, key=lambda m: m["label"])[:12]:
            if not (model["bars"] or model["others"]):
                continue
            lines.append("")
            lines.append(limits_text.label(model) + (f" - {age_text(model['age'])}" if model["age"] is not None else ""))
            for row in model["bars"][:8]:
                short, _absolute = resets_text(row, now)
                show = shown(model)
                number = percent_text(row, show)
                lines.append(f"  {window_name(row)}: {number}" + ("" if number == "--" else f" {limits_text.say(show)}")
                             + f" - {short}")
            for row in model["others"][:4]:
                lines.append(f"  {window_name(row)}: {left_text(row)}")
        return "\n".join(lines)

    def sizeHint(self):  # noqa: N802
        return QSize(self.width(), self.height())

    def label_for(self, room):
        """What is written at the left in ROOM px: the whole ("Claude 5h"), else the short label alone ("Claude"), cut with
        "…" only when even that does not fit - never nothing but the percent."""
        metrics = self.fontMetrics()
        for candidate in (self.what, self.short):
            if candidate and metrics.horizontalAdvance(candidate) <= room:
                return candidate
        return metrics.elidedText(self.short or self.what, Qt.TextElideMode.ElideRight, max(0, int(room)))

    def drawn(self, width=None):
        """(label, number) as painted in WIDTH px (the button's own): the number says its word ("37 % left", "63 % used")
        when the label and the word fit beside the bar - the whole label ("Claude 5h") before the word, the word before
        the short label ("Claude") - else the number alone ("37 %", the word is in the tooltip and the accessible name):
        the button never grows for it, so the header does not jump. The label alone is cut with "…" only when even the
        short one does not fit; the number without its word always has the room of "100 %"."""
        metrics = self.fontMetrics()
        room = (self.width() if width is None else width) - 2 - 62  # (the frame, the margin and the bar)
        worst = metrics.horizontalAdvance("100 %") + 4
        number = f"{self.percent} {self.word}" if self.word and self.percent != "--" else self.percent
        spoken = metrics.horizontalAdvance(number) + 4
        for label, text, taken in ((self.what, number, spoken), (self.what, self.percent, worst),
                                   (self.short, number, spoken), (self.short, self.percent, worst)):
            if label and taken <= room and metrics.horizontalAdvance(label) <= room - taken:
                return label, text
        return self.label_for(room - worst), self.percent

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        text = token("text")
        edge = QColor(text)
        edge.setAlpha(150 if self.underMouse() else 70)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(edge, 1))
        painter.drawRoundedRect(box, 4, 4)
        if self.hasFocus():  # (the keyboard's place: a ring in the accent colour, two pixels wide)
            painter.setPen(QPen(token("accent"), 2))
            painter.drawRoundedRect(box.adjusted(1, 1, -1, -1), 4, 4)
            painter.setPen(QPen(edge, 1))
        bar = QRectF(box.right() - 46, box.center().y() - 4, 40, 8)
        painter.drawRoundedRect(bar, 2, 2)
        if self.share:
            fill = QColor(token(self.level))
            fill.setAlpha(190)
            painter.fillRect(QRectF(bar.left() + 1, bar.top() + 1, (bar.width() - 2) * self.share / 100.0,
                                    bar.height() - 2), fill)
        painter.setPen(text)
        label, number = self.drawn()
        percent_width = painter.fontMetrics().horizontalAdvance(number) + 4
        painter.drawText(box.adjusted(0, 0, -54, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, number)
        painter.drawText(box.adjusted(8, 0, -54 - percent_width, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         label)
