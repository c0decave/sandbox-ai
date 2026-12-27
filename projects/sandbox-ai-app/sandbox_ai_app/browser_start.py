"""Start its browser now: the sandbox's own browser for a running start that has none (`sandbox-ai browser start` on
its host, browser_live.py) - from the Operator's "Its browser" pane, the Sessions page's Browser button, a terminal
tab's menu and the Board's live Browser part. A session that predefines a browser (its --browser KIND, the Board's
Browser part, the kind chosen at an earlier start: sandbox-ai list's "browser_preset") is asked the short question
(Start its browser now / Other browser… / Cancel); one that predefines none gets one dialog at once: which browser
opens now (each kind with the line that tells it apart) and who drives it. Its answer is shown as sandbox-ai gave it:
a missing image offers its build (in a terminal tab, as the Images page builds), a run that can take no browser while
it runs offers Restart with it (asked first: the session is stopped and started again with --browser, its
conversation continues)."""
from __future__ import annotations

from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QRadioButton,
                               QVBoxLayout)

from . import applog, backend
from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import ask_first, background, choose, inform, set_row_enabled

LOCAL = "local"
KINDS = (("chromium", N_("Chromium")), ("firefox", N_("Firefox ESR")), ("torbrowser", N_("Tor Browser")))
CONTROLS = (("human", N_("You only (the agent cannot reach it)")),
            ("agent", N_("The agent (through its control port in the sandbox)")),
            ("both", N_("You and the agent")))
WHO = {"human": N_("you only"), "agent": N_("the agent"), "both": N_("you and the agent")}
# What tells the kinds apart in the question "which browser opens now?" (browser.KIND_LINES: the CLI and the web say
# the same): who can drive it, what sites see; behind Tor what that means.
TOR_BROWSER_LINE = N_("You, or the agent too, only behind Tor. Every user looks alike to sites (less so while the "
                      "agent drives it); the proxy does not inspect it.")
KIND_LINES = {"chromium": N_("You, or the agent too (DevTools). Sites see an ordinary Chromium."),
              "firefox": N_("You, or the agent too (WebDriver BiDi). Sites see an ordinary Firefox."),
              "torbrowser": TOR_BROWSER_LINE}
KIND_LINES_TOR = {"chromium": N_("You, or the agent too. Behind Tor sites see a Tor exit, but can fingerprint it."),
                  "firefox": N_("You, or the agent too. Behind Tor sites see a Tor exit, but can fingerprint it."),
                  "torbrowser": TOR_BROWSER_LINE}
TOR_BROWSER_ONLY = N_("Only in a Tor start (a Tor profile as its VPN): Tor Browser starts no tor of its own.")
# Tor Browser driven by the agent: the user's choice (2026-11-29: a note, no gate), said in the dialog.
TOR_BROWSER_AGENT = N_("The agent drives Tor Browser: it is not inspected by the connection proxy at all - the "
                       "allow-list, the DNS blocklists, the secret guard, canaries, the privacy check and approvals do "
                       "not apply - it can change its settings, and sites can tell it is driven - keep its security "
                       "level.")


def preset_of(sai, instance):
    """(kind, control) the session predefines - sandbox-ai list's "browser_preset" (its --browser, the Board's Browser
    part, the kind chosen at an earlier start), else its options as the app read them - or (None, None): nothing, so
    the question which browser opens now comes first."""
    record = getattr(instance, "record", None) or {}
    preset = record.get("browser_preset") if isinstance(record, dict) else None
    if isinstance(preset, dict) and preset.get("kind") in dict(KINDS):
        control = preset.get("control")
        return preset["kind"], control if control in dict(CONTROLS) else "human"
    kind, control = options_of(sai, instance)
    if kind is None and any(word in ("--browser", "-bw") for word in session_words(sai, instance)):
        kind = "chromium"  # (--browser alone: its documented default)
    return kind, control


def session_words(sai, instance):
    start = sai.session_start(getattr(instance, "ident", instance.name)) if hasattr(sai, "session_start") else None
    return list(start[1]) if start else []


def behind_tor(instance):
    record = getattr(instance, "record", None) or {}
    return isinstance(record, dict) and record.get("vpn_type") == "tor"


def options_of(sai, instance):
    """(kind, control) of the start's own --browser options (the Board may have added them after the run began), or
    (None, None): sandbox-ai takes them, else Chromium for you."""
    start = sai.session_start(getattr(instance, "ident", instance.name)) if hasattr(sai, "session_start") else None
    words = list(start[1]) if start else []
    kind = control = None
    for index, word in enumerate(words):
        head, _, value = word.partition("=")
        value = value or (words[index + 1] if index + 1 < len(words) else "")
        if head in ("--browser", "-bw") and value in dict(KINDS):
            kind = value
        if head in ("--browser-control", "-bc") and value in dict(CONTROLS):
            control = value
    return kind, control


def browser_of(instance):
    """The browser the listed start INSTANCE has ({"kind", "control", ...}, vnc_view.browser_record), else None."""
    from . import vnc_view
    return vnc_view.browser_record(instance)


def running(instance):
    """Whether INSTANCE is a running start that has a browser now (its record says so)."""
    return instance is not None and getattr(instance, "state", None) == "running" and browser_of(instance) is not None


def can_start(instance):
    """Whether INSTANCE is a running kept start without a browser whose sandbox-ai takes one while it runs (run.json
    components_live, sandbox-ai list's "components_live")."""
    if instance is None or instance.kind != "session" or str(getattr(instance, "key", "")).startswith("ended:"):
        return False
    record = getattr(instance, "record", None) or {}
    return instance.state == "running" and not record.get("browser") and \
        "browser" in (record.get("components_live") or [])


def restartable(instance):
    """Whether INSTANCE is a running kept start (here or on a host) without a browser that cannot take one while
    it runs: Restart with it gives it (restart_offer) - never a plainly greyed button (audit r5 S12)."""
    if instance is None or instance.kind != "session" or str(getattr(instance, "key", "")).startswith("ended:"):
        return False
    record = getattr(instance, "record", None) or {}
    return instance.state == "running" and not record.get("browser") and not can_start(instance) and \
        backend.valid_run(getattr(instance, "name", "") or "")


def why_not_now(instance):
    """Why INSTANCE (a running kept start without a browser) cannot get one while it runs, said with what helps; None
    when it can (can_start)."""
    if can_start(instance):
        return None
    if instance is not None and instance.state == "paused":
        from . import live_fixes  # (its resume is the fix: asked once, resumed on its host, then the browser)
        return live_fixes.reason(tr("It is paused: resume it first, then start its browser."),
                                 getattr(instance, "host", None), getattr(instance, "name", None))
    return tr("This run was started without it, by a sandbox-ai that cannot add one while it runs: Restart with it "
              "starts the session again with its browser (its conversation continues).")


class OptionsDialog(QDialog):
    """Which browser opens now, and who drives it: one dialog. Each kind with the line that tells it apart (KIND_LINES;
    behind Tor its Tor line); Firefox: you only - the agent drives Chromium. ASKING: no kind is predefined (the title
    asks which opens now); else Other browser… of the short question."""

    def __init__(self, parent, start, kind=None, control=None, tor=False, asking=False, replacing=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Another browser for {start}", start=printable(start)) if replacing else
                            tr("Which browser opens now?") if asking else
                            tr("Start the browser of {start}", start=printable(start)))
        layout = QVBoxLayout(self)
        heading = QLabel(tr("Which browser replaces the {kind} of {start}? That one ends (its open pages, and with a "
                            "fresh profile its cookies and history, go); the new one runs beside the agent, on its "
                            "network, and goes with the run.", kind=tr(dict(KINDS).get(replacing, "browser")),
                            start=printable(start)) if replacing else
                         tr("Which browser opens now in {start}? It runs beside the agent, on its network, and goes "
                            "with the run.", start=printable(start)))
        heading.setWordWrap(True)
        layout.addWidget(heading)
        self.group, self.radio, self.lines = QButtonGroup(self), {}, {}
        lines = KIND_LINES_TOR if tor else KIND_LINES
        # In a Tor start Tor Browser first, the one that fits it; elsewhere greyed with why.
        for key, text in sorted(KINDS, key=lambda kind: kind[0] != "torbrowser") if tor else KINDS:
            radio = QRadioButton(tr(text))
            radio.setObjectName(f"browserKind-{key}")
            unusable = key == "torbrowser" and not tor
            radio.setEnabled(not unusable)
            line = QLabel(tr(TOR_BROWSER_ONLY) if unusable else tr(lines[key]))
            line.setWordWrap(True)
            line.setIndent(24)
            line.setEnabled(False)  # (secondary: the palette's dimmed text)
            self.group.addButton(radio)
            self.radio[key], self.lines[key] = radio, line
            layout.addWidget(radio)
            layout.addWidget(line)
            radio.toggled.connect(lambda on, _k=key: on and self.explain())
        form = QFormLayout()
        self.control = QComboBox()
        for key, text in CONTROLS:
            self.control.addItem(tr(text), key)
        self.control.setCurrentIndex(max(0, self.control.findData(control or "human")))
        form.addRow(tr("Who drives it"), self.control)
        layout.addLayout(form)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        first = "torbrowser" if tor else "chromium"
        chosen = kind if kind in self.radio and self.radio[kind].isEnabled() else first
        self.radio[chosen].setChecked(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Replace it") if replacing else tr("Start"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.control.currentIndexChanged.connect(lambda _=0: self.explain())
        self.explain()

    def chosen_kind(self):
        return next((key for key, radio in self.radio.items() if radio.isChecked()), "chromium")

    def choose_kind(self, kind):
        self.radio[kind].setChecked(True)

    def value(self):
        return self.chosen_kind(), self.control.currentData()

    def explain(self):
        kind, control = self.value()
        # (every kind: Chromium through its DevTools, Firefox and Tor Browser through their WebDriver BiDi)
        for index in range(self.control.count()):
            set_row_enabled(self.control, index, True)
        text = {"human": tr("Only you see and use it; the agent reaches nothing of it."),
                "agent": tr("The agent drives it; you do not see it."),
                "both": tr("You and the agent: whatever you sign in to there, the agent can use.")}[control]
        if kind == "torbrowser" and control != "human":
            text += " " + tr(TOR_BROWSER_AGENT)
        self.note.setText(text)


class Starter:
    """Starts the browser of INSTANCE on its host through PAGE (the Sessions page: its sai, terminal and log), then
    calls DONE(result or None)."""

    def __init__(self, page, instance, done=None, progress=None):
        self.page, self.instance, self.done, self.progress = page, instance, done, progress or (lambda text: None)
        self.sai, self.host = page.sai, getattr(instance, "host", LOCAL)
        self.start = instance.session if self.host == LOCAL and instance.session else instance.name

    def offer(self, kind=None, control=None):
        """The question of the Browser button, the tab's menu and the Board's live part. A predefined browser (KIND,
        CONTROL: the Board's Browser part's; else the session's own, preset_of): Start its browser now, Other
        browser…, Cancel. None predefined: the one dialog, which browser opens now."""
        if kind is None and control is None:
            kind, control = preset_of(self.sai, self.instance)
        if kind is None:
            return self.other(None, control, asking=True)
        shown = tr("{kind}, for {who}", kind=tr(dict(KINDS)[kind or "chromium"]),
                   who=tr(WHO[control or "human"]))
        answer = choose(self.page, tr("Browser"), tr("{start} has no browser yet: start it now ({shown})? It runs "
                                                    "beside the agent, on its network, and goes with the run.",
                                                    start=printable(self.instance.name), shown=shown),
                        [("start", tr("Start its browser now")), ("other", tr("Other browser…"))])
        if answer == "start":
            return self.run(kind, control, asked=True)
        if answer == "other":
            return self.other(kind, control)
        return self.finish(None)

    def choose(self):
        """Browser… (a terminal tab's menu, the Board's part): the one dialog at once - which browser opens now, and who
        drives it - even for a session that predefines one (it is preselected); a browser that runs is replaced
        (switch)."""
        if running(self.instance):
            return self.switch()
        kind, control = preset_of(self.sai, self.instance)
        return self.other(kind, control, asking=kind is None)

    def switch(self):
        """Another browser for a run that has one: the one dialog (the browser it has preselected), then that one
        ends and the chosen one starts."""
        have = browser_of(self.instance)
        dialog = OptionsDialog(self.page, self.instance.name, have["kind"], have["control"],
                               tor=behind_tor(self.instance), replacing=have["kind"])
        from .widgets import exec_dropped
        if not exec_dropped(dialog):
            return self.finish(None)
        kind, control = dialog.value()
        return self.stop(asked=True, then=lambda: self.run(kind, control, asked=True))

    def stop(self, asked=False, then=None):
        """End the browser of the run (`sandbox-ai browser stop`; ASKED: a question of this action's own was answered),
        then THEN(); its tab closes, the run's record is without it."""
        if not ask_first(self.page, "browser-stop", tr("Browser"), tr(
                "Stop the browser of {name}? Its open pages go, and with a fresh profile its cookies and history.",
                name=printable(self.instance.name)), tr("Stop its browser"), detail={"asked": asked}):
            return self.finish(None)
        applog.log("INFO", "browser", f"stop the browser of {printable(self.instance.name)} on {self.host}")
        self.progress(tr("Stopping its browser…"))
        return background(self.sai.browser_stop, self.host, self.start, owner=self.page, work=True,
                          what=f"browser stop {self.start}", done=lambda result, error: self.stopped(result, error, then))

    def stopped(self, result, error, then=None):
        if error is not None:
            applog.log("WARNING", "browser", f"the browser of {printable(self.instance.name)} did not stop: "
                                             f"{applog.redact(str(error))[:600]}")
            self.progress(printable_text(str(error))[:600])
            # (a warning, not information: a failure, with the box's own fixes - Unlock, the SSH offer, Update, Resume
            # - that stop it again; weekly review R2-C)
            inform(self.page, tr("Browser"), tr("Its browser did not stop: {why}", why=printable_text(str(error))),
                   warning=True, unlock=lambda: self.stop(asked=True, then=then), unlock_host=self.host)
            return self.finish(None)
        record = dict(getattr(self.instance, "record", None) or {})
        record["browser"] = None
        self.instance.record = record
        closer = getattr(self.page, "browser_closer", None)
        if closer is not None:
            closer(self.instance)
        self.progress(printable_text(str(result.get("message") or tr("Its browser was stopped.")))[:600])
        if then is not None:
            return then()
        return self.finish(result)

    def begin(self):
        """The Operator's Start its browser now: the predefined browser at once (the click is the question), else the
        one dialog, which browser opens now."""
        kind, control = preset_of(self.sai, self.instance)
        if kind is None:
            return self.other(None, control, asking=True)
        return self.run(kind, control)

    def other(self, kind=None, control=None, asking=False):
        """The dialog: which browser opens now, and who drives it (ASKING: none is predefined)."""
        if kind is None and control is None:
            kind, control = preset_of(self.sai, self.instance)
        dialog = OptionsDialog(self.page, self.instance.name, kind, control, tor=behind_tor(self.instance),
                               asking=asking)
        from .widgets import exec_dropped
        if not exec_dropped(dialog):
            return self.finish(None)
        return self.run(*dialog.value(), asked=True)

    def run(self, kind=None, control=None, asked=False):
        """Start it. ASKED: a question of this action's own was answered (offer, Other browser…, the build offer);
        else one that the agent drives is asked first (browser-start)."""
        self.wanted = (kind, control)  # (what the build offer starts once the image is built)
        if not ask_first(self.page, "browser-start", tr("Browser"), tr(
                "Start the browser of {name} with the agent driving it? Whatever you sign in to there, the agent can "
                "use.", name=printable(self.instance.name)), tr("Start its browser now"),
                detail={"control": control or "human", "asked": asked}):
            return self.finish(None)
        applog.log("INFO", "browser", f"start the browser of {printable(self.instance.name)} on {self.host}: "
                                      f"{kind or 'its own'}, {control or 'its own'}")
        self.progress(tr("Starting its browser… (a minute at most)"))
        return background(self.sai.browser_start, self.host, self.start, kind, control, owner=self.page, work=True,
                          what=f"browser start {self.start}", done=lambda result, error: self.answered(
                              kind, control, result, error))

    def answered(self, kind, control, result, error):
        if error is None:
            applog.log("INFO", "browser", f"the browser of {printable(self.instance.name)} runs: "
                                          f"{applog.redact(str(result.get('message') or ''))[:400]}")
            record = dict(getattr(self.instance, "record", None) or {})
            record["browser"] = {key: result.get(key) for key in ("kind", "control", "vnc", "tor", "cdp",
                                                                  "container")}
            if not isinstance(record.get("browser_preset"), dict) and result.get("kind") in dict(KINDS):
                # (sandbox-ai keeps the kind chosen for the session: its next start is not asked again)
                record["browser_preset"] = {"kind": result["kind"], "control": result.get("control") or "human",
                                            "from": "chosen"}
            self.instance.record = record
            self.progress(printable_text(str(result.get("message") or ""))[:600])
            return self.finish(result)
        code = getattr(error, "code", None)
        applog.log("WARNING", "browser", f"the browser of {printable(self.instance.name)} did not start: "
                                         f"{applog.redact(str(error))[:600]}")
        self.progress(printable_text(str(error))[:600])
        build = (getattr(error, "data", None) or {}).get("build")
        if code == "image-missing" and build in (["build", "browser"], ["build", "torbrowser"]):
            self.offer_build(build[1])
        elif code == "restart" and getattr(error, "restart", None):
            self.offer_restart(error)
        else:
            # (a warning: the box's own fixes - Unlock, the SSH offer, Update - come with it and start it again;
            # as information they were skipped: dead-end audit r2, A22)
            inform(self.page, tr("Browser"), tr("Its browser did not start: {why}", why=printable_text(str(error))),
                   warning=True, unlock=lambda: self.run(*self.wanted, asked=True), unlock_host=self.host)
        return self.finish(None)

    def offer_build(self, target="browser"):
        """The image is missing: built in a terminal tab (sandbox-ai build browser, or torbrowser, on the start's
        host), then started."""
        text = tr("The browser's image is not built on this machine yet. Build it now (some minutes, in a terminal "
                  "tab), then start the browser?") if self.host == LOCAL else tr(
            "The browser's image is not built on {host} yet. Build it now (some minutes, in a terminal tab), then "
            "start the browser?", host=printable(self.host))
        if choose(self.page, tr("Browser"), text, [("build", tr("Build it"))]) != "build":
            return
        argv = self.sai.command("build", target) if self.host == LOCAL else \
            self.sai.host_terminal(self.host, "build", target)

        def built(status):
            if status == 0:
                self.run(*self.wanted, asked=True)
        self.page.terminal(argv, f"sandbox-ai build {target}" + ("" if self.host == LOCAL else f" ({self.host})"),
                           embedded=True, ended=built)

    def offer_restart(self, error):
        """Only a new start gives it: Restart with it (the words sandbox-ai named), asked first."""
        from . import restart_question
        restart_question.offer_restart(self.page, self.sai, self.host, self.instance.name, error.restart,
                                       why=printable_text(str(error)), title=tr("Browser"), ask=ask_first)

    def finish(self, result):
        if self.done is not None:
            self.done(result)
        return result


def restart_offer(page, instance):
    """Restart with it for a run that cannot take its browser while it runs (an older sandbox-ai)."""
    kind, control = preset_of(page.sai, instance)
    words = ["resume", instance.name, "--restart", "--browser", kind or "chromium",
             *(["--browser-control", control] if control and control != "human" else [])]
    if not backend.valid_run(instance.name):
        return None
    error = backend.AgentsRefused(why_not_now(instance), "restart", {"restart": words})
    Starter(page, instance).offer_restart(error)
    return None
