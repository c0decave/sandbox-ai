"""Add a service… and Remove a service… for a running session (`sandbox-ai service add|remove` on its host,
service_live.py) - from the Sessions page (Add… and Remove…, a terminal tab's menu with them) and the Operator. The
session's own --service values that its run lacks come first (the Board may have added them after the run began),
then a free NAME[:KEY=VALUE,...] - checked by sandbox-ai as a start checks --service; its answer is shown as it said
it, a refusal that names a restart offers it (asked first)."""
from __future__ import annotations

import json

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


class AddDialog(QDialog):
    """Which service: one of the session's own, or NAME[:image=IMAGE,port=PORT,...] typed."""

    def __init__(self, parent, start, specs):
        super().__init__(parent)
        self.setWindowTitle(tr("Add a service to {start}", start=printable(start)))
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.spec = QComboBox()
        self.spec.setEditable(True)
        for spec in specs:
            self.spec.addItem(printable(spec), spec)
        self.spec.setCurrentText(specs[0] if specs else "")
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

    def value(self):
        return self.spec.currentText().strip()


class Services:
    """The questions and calls for PAGE (the Sessions page: its sai, terminal, log)."""

    def __init__(self, page):
        self.page, self.sai = page, page.sai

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
            dialog = AddDialog(self.page, instance.name, offered)
            if not exec_dropped(dialog):
                return None
            spec = dialog.value()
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
        names = added_services(instance)
        if name is None:
            if not names:
                inform(self.page, tr("Services"), tr("No service was added to {name} while it runs (a service of its "
                                                     "start ends with it).", name=printable(instance.name)))
                return None
            name = choose(self.page, tr("Services"), tr("Which service of {name} ends now?",
                                                        name=printable(instance.name)),
                          [(item, printable(item)) for item in names])
            if name is None:
                return None
        return background(self.sai.service_remove, host, start, name, owner=self.page, work=True,
                          what=f"service remove {start} {name}", done=lambda result, error: self.answered(
                              instance, result, error, done,
                              lambda why: tr("The service was not removed: {why}", why=why)))
