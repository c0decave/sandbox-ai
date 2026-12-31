"""Add a service… and Remove a service… for a running session (`sandbox-ai service add|remove` on its host,
service_live.py) - from the Sessions page (Add… and Remove…, a terminal tab's menu with them) and the Operator. The
session's own --service values that its run lacks come first (the Board may have added them after the run began),
then a free NAME[:KEY=VALUE,...] - checked by sandbox-ai as a start checks --service; its answer is shown as it said
it, a refusal that names a restart offers it (asked first)."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QVBoxLayout

from . import applog
from .files import printable, printable_text
from .i18n import tr
from .widgets import ask_first, background, choose, exec_dropped, explanation, inform

LOCAL = "local"


def specs_of(sai, instance):
    """The session's own --service values whose service its run does not have."""
    start = sai.session_start(getattr(instance, "ident", instance.name)) if hasattr(sai, "session_start") else None
    words = list(start[1]) if start else []
    running = {str(item.get("name")) for item in (getattr(instance, "record", None) or {}).get("services") or []
               if isinstance(item, dict)}
    found = []
    for index, word in enumerate(words):
        head, _, value = word.partition("=")
        if head == "--service":
            spec = value or (words[index + 1] if index + 1 < len(words) else "")
            if spec and spec.partition(":")[0] not in running and spec not in found:
                found.append(spec)
    return found


def added_services(instance):
    """The names of the services added while it runs (run.json services, "live")."""
    return [str(item["name"]) for item in (getattr(instance, "record", None) or {}).get("services") or []
            if isinstance(item, dict) and item.get("live") and isinstance(item.get("name"), str)]


def start_services(instance):
    """The names of the services of its start (run.json services, not added while it runs)."""
    return [str(item["name"]) for item in (getattr(instance, "record", None) or {}).get("services") or []
            if isinstance(item, dict) and not item.get("live") and isinstance(item.get("name"), str)]


OTHER = "\x00other"  # (the chooser's Other…: a NAME[:KEY=VALUE,...] typed in)


class AddDialog(QDialog):
    """Which service: one of the session's own, a ready service (postgres 17.11 · relational SQL database …: READY,
    their --service values and rows), or Other… - NAME[:image=IMAGE,port=PORT,...] typed."""

    def __init__(self, parent, start, specs, ready=()):
        super().__init__(parent)
        self.setWindowTitle(tr("Add a service to {start}", start=printable(start)))
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.spec = QComboBox()
        self.spec.setEditable(True)
        for spec in specs:
            self.spec.addItem(printable(spec), spec)
        if ready:
            from .ready_services import label, tooltip
            for spec, row in ready:
                self.spec.addItem(label(row), spec)
                self.spec.setItemData(self.spec.count() - 1, tooltip(row), Qt.ItemDataRole.ToolTipRole)
        self.spec.addItem(tr("Other…"), OTHER)
        self.spec.activated.connect(self.other)
        self.spec.setCurrentText(specs[0] if specs else ready[0][0] if ready else "")
        if not specs and ready:
            self.spec.setCurrentIndex(0)
        self.spec.lineEdit().setPlaceholderText(tr("NAME:image=IMAGE,port=PORT"))
        form.addRow(tr("Service"), self.spec)
        layout.addLayout(form)
        layout.addWidget(explanation(tr("Started beside the agent now, as a start with --service starts it; the "
                                        "agent learns of it from its intro.")))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Add"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def other(self, index):
        if self.spec.itemData(index) == OTHER:
            self.spec.setCurrentIndex(-1)
            self.spec.setEditText("")
            self.spec.lineEdit().setFocus()

    def value(self):
        """The --service value: a chosen entry's own (a ready service's label stands for its value), else the text."""
        index, text = self.spec.currentIndex(), self.spec.currentText().strip()
        data = self.spec.itemData(index) if index >= 0 else None
        if isinstance(data, str) and data != OTHER and text == self.spec.itemText(index).strip():
            return data
        return "" if data == OTHER and text == self.spec.itemText(index).strip() else text


class Services:
    """The questions and calls for PAGE (the Sessions page: its sai, terminal, log)."""

    def __init__(self, page):
        self.page, self.sai = page, page.sai

    def ready_offered(self, host, taken):
        """[(--service value, row)] of the ready services of HOST (postgres, redis …), a second of a kind named apart
        from the names TAKEN (postgres2:postgres). None where the host's list cannot be read (an older host: none)."""
        from .ready_services import ready_line, ready_rows
        try:
            rows = ready_rows(self.sai.service_templates(host)) if hasattr(self.sai, "service_templates") else []
        except Exception as _exc:  # noqa: BLE001 - not offered then; the free spec still is
            applog.swallowed("service_live_view", "ready_offered: the host's ready services", _exc)
            rows = []
        return [(ready_line(row["template"], taken), row) for row in rows]

    def start_of(self, instance):
        host = getattr(instance, "host", LOCAL)
        return host, instance.session if host == LOCAL and instance.session else instance.name

    def add(self, instance, spec=None, done=None, again=False):
        """AGAIN: the add once more after what it lacked was made (live_fixes): nobody is asked a second time."""
        host, start = self.start_of(instance)
        asked = spec is None  # (its dialog's Add was the question)
        if spec is None:
            specs = specs_of(self.sai, instance)
            running = {str(item.get("name")) for item in (getattr(instance, "record", None) or {}).get("services")
                       or [] if isinstance(item, dict)}
            # sandbox-ai's own packet capture (tcpdump, NET_RAW for it alone): built on first use, asked first
            # and its workbench (Debian, ssh bench: the agent installs anything there), built on first use too
            offered = [*specs, *[builtin for builtin in ("pcap", "bench") if builtin not in running and not any(
                spec.partition(":")[0] == builtin for spec in specs)]]
            # (the host's ready services - `images templates` there, over SSH on a host - read in the background,
            # then the dialog: never on the GUI thread)
            return background(self.ready_offered, host, running | {spec.partition(":")[0] for spec in specs},
                              owner=self.page, what="the ready services of a host",
                              done=lambda ready, _error: self.add_chosen(instance, offered, ready or [], done))
        return self.add_spec(instance, spec, done, again, asked)

    def add_chosen(self, instance, offered, ready, done=None):
        """Add a service…'s dialog with OFFERED and the host's READY services (ready_offered), then its add."""
        dialog = AddDialog(self.page, instance.name, offered, ready)
        if not exec_dropped(dialog):
            return None
        return self.add_spec(instance, dialog.value(), done, False, True)

    def add_spec(self, instance, spec, done=None, again=False, asked=False):
        host, start = self.start_of(instance)
        if not spec:
            return None
        from . import service_tools
        caps = service_tools.cap_meanings(self.sai, service_tools.spec_caps(spec))
        question = tr("Add the service {service} beside {name} now? Its container runs on the agent's network, and the "
                      "agent reaches it by its name.", service=printable(str(spec).split(":", 1)[0]),
                      name=printable(instance.name))
        # (capabilities: asked whatever "asked" says - what each allows is told once, here)
        if not again and not ask_first(self.page, "service-add", tr("Services"), question + ("\n\n" + caps if caps
                                                                                            else ""),
                                       tr("Add"), detail={"asked": asked and not caps}):
            return None
        applog.log("INFO", "services", f"service add {printable(start)} {applog.redact(spec)[:300]} on {host}")
        return background(self.sai.service_add, host, start, spec, owner=self.page, work=True,
                          what=f"service add {start}", done=lambda result, error: self.answered(
                              instance, result, service_tools.too_old_refusal(host, error, spec), done,
                              lambda why: tr("The service did not start: {why}", why=why),
                              again=lambda: self.add(instance, spec, done, again=True)))

    def answered(self, instance, result, error, done=None, failed=None, again=None):
        """AGAIN: the action once more - what its refusal lacks (an image not built, a paused session) is offered
        there, done on that host, and AGAIN() called (live_fixes)."""
        if error is not None and again is not None and self.fixed(instance, error, again):
            return None
        if error is None and (result or {}).get("removed") is True:
            # (it only says that it is done: a short notice, no box with OK - weekly review R2-C)
            from .short_notices import short_notice
            short_notice(self.page, tr("Services"), printable_text(str(result.get("message") or "")) or tr(
                "The service was removed."))
        elif error is None:
            inform(self.page, tr("Services"), printable_text(str(result.get("message") or "")), modal=False)
        elif getattr(error, "code", None) == "restart" and getattr(error, "restart", None):
            self.restart(instance, error)
        else:
            # A failure is a warning (it was an information box: no Unlock, SSH fix, Update or Resume offered in its
            # place, logged as a message - weekly review R2-C); its fix does the action again where AGAIN says it.
            why = printable_text(str(error))
            inform(self.page, tr("Services"), failed(why) if failed else why, warning=True, unlock=again,
                   unlock_host=self.start_of(instance)[0])
        if done is not None:
            done(result if error is None else None)
        return result if error is None else None

    def fixed(self, instance, error, again):
        """Whether ERROR - sandbox-ai's refusal with what fixes it (code "fixes", "paused") - was dealt with by the
        offer of that (asked once; done on the session's host, then AGAIN())."""
        data = getattr(error, "data", None)
        if getattr(error, "code", None) not in ("fixes", "paused") or not isinstance(data, dict):
            return False
        from . import backend, live_fixes
        host, start = self.start_of(instance)
        refused = backend.live_refused(1, json.dumps({**data, "refused": data.get("refused") or data.get("error")
                                                      or ""}))
        return live_fixes.handled(self.page, self.sai, host, refused, again, tr("Services"), start=start)

    def restart(self, instance, error):
        host, _ = self.start_of(instance)
        from . import restart_question
        restart_question.offer_restart(self.page, self.sai, host, instance.name, error.restart,
                                       why=printable_text(str(error)), title=tr("Services"), ask=ask_first)

    def remove(self, instance, name=None, done=None):
        host, start = self.start_of(instance)
        names, own = added_services(instance), start_services(instance)
        if name is None:
            if not names and not own:
                inform(self.page, tr("Services"), tr("{name} runs no service.", name=printable(instance.name)))
                return None
            # (a service of its start too - dead-end round R08: it could not be chosen; sandbox-ai there answers with
            # the restart without it, and that is the one restart question - answered())
            name = choose(self.page, tr("Services"), tr("Which service of {name} ends now?",
                                                        name=printable(instance.name)),
                          [(item, printable(item)) for item in names] +
                          [(item, tr("{service} (of its start: with a restart)", service=printable(item)))
                           for item in own])
            if name is None:
                return None
        return background(self.sai.service_remove, host, start, name, owner=self.page, work=True,
                          what=f"service remove {start} {name}", done=lambda result, error: self.answered(
                              instance, result, error, done,
                              lambda why: tr("The service was not removed: {why}", why=why)))
