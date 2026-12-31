"""More agents for a running session, from the Sessions page and a terminal tab (the submenu Agents ▸): Add agent…
(in this sandbox - a companion - or as a helper in a sandbox of its own), Make it a team…, Add member…, Remove
member… - `sandbox-ai agents ...` and `team from-session | add-member | remove-member` on the start's host
(backend.py; docs/AGENTS_LIVE_API.md). Each widening is said before it is done (the hosts a companion opens, a
restart, a new member's sandbox); every answer of sandbox-ai is shown as it said it. The Board's parts that stand for
agents use the same steps for a known agent (join, leave, member_join, member_leave, make_team_now:
board_agents_live.py)."""
from __future__ import annotations

import re

from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                               QLineEdit, QRadioButton, QVBoxLayout)

from . import applog, backend, stop_keep, team_build
from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import ask_first, background, choose, exec_dropped, explanation, inform, warn

TITLES = {"claude": "Claude Code", "codex": "Codex", "opencode": "OpenCode", "opencode2": "OpenCode 2",
          "hermes": "Hermes Agent", "dsh": "DeepSeek Harness", "qwen": "Qwen Code", "goose": "Goose",
          "openhands": "OpenHands", "nanobot": "nanobot", "letta": "Letta Code", "pi": "Pi", "omp": "oh-my-pi", "vibe": "Mistral Vibe", "zcode": "ZCode"}
MODES = ("", "open", "lax", "low", "medium", "high", "paranoid")
# The submenu's entries (the Sessions page's run buttons of RUN_GROUPS "agents"): key, text, what it does.
ACTIONS = (("agents-add", N_("Add agent…"),
            N_("Another agent for the selected running session now: in its sandbox (a companion, its own terminal "
               "tab) or as a helper in a sandbox of its own (sandbox-ai agents add)")),
           ("agents-team", N_("Make it a team…"),
            N_("The selected running session leads a new team, without a restart: its task board is attached to it "
               "(sandbox-ai team from-session)")),
           ("agents-member-add", N_("Add member…"),
            N_("One more member for the team the selected session leads: a sandbox of its own on the same workspace "
               "(sandbox-ai team add-member)")),
           ("agents-member-remove", N_("Remove member…"),
            N_("Stop one member of the team the selected session leads and take it out of the team (sandbox-ai team "
               "remove-member)")),
           # The user 2026-11-29: "(haupt-) agenten austauschen ... wenn man mal claude durch codex ersetzen will"
           ("agents-swap", N_("Swap agent…"),
            N_("Another agent instead of the selected session's own: it is started again with it, everything else "
               "kept; the old agent's HOME and conversation are kept for a swap back (sandbox-ai agents swap)")))


def title(agent):
    return TITLES.get(agent, printable(agent))


def refused_text(error):
    """What a refusal of sandbox-ai says, as one text (HostTooOld: the update to do)."""
    return printable_text(str(error))


def member_notes(notes):
    """The notes of a member's dry run (team add-member --dry-run) that its question says: each but the launcher's
    "would start" and what it takes from its lead (said in the question's details, in the app's language), without
    sandbox-ai's own prefix."""
    found = []
    for note in notes:
        text = re.sub(r"^(sandbox-ai team: )?(note: )?", "", str(note)).strip()
        if text and not re.search(r"\bwould start\b", text) and not re.match(r"\S+ takes from its lead ", text):
            found.append(text)
    return found


def model_where(where):
    """Where a member's model runs (team add-member's "where": "its provider: HOSTS" or "local: SERVER[:MODEL]"), in
    the app's language."""
    where = printable(str(where or ""))
    if where.startswith("its provider: "):
        return tr("its own provider ({hosts})", hosts=where[len("its provider: "):])
    if where.startswith("local: "):
        return tr("the LLM server {server}", server=where[len("local: "):])
    return where


def member_question(agent, team, plan, provider=False):
    """The question before a new member starts (PLAN: its dry run's answer): (text, details). TEXT says in one short
    line what happens, then what needs you - your choice of its own provider, a login it lacks, what its dry run
    warns of; DETAILS (behind Show Details) what it takes from its lead and where its model runs."""
    text = tr("{agent} joins team {team} in a sandbox of its own on the team's workspace, as {session}.",
              agent=title(agent), team=printable(team), session=printable(str(plan.get("session") or "")))
    if provider:
        text += " " + tr("Your choice: it uses its own provider - what it reads of the workspace and what it is "
                         "told goes to that provider, although the team uses its local LLM server; behind Tor or a "
                         "VPN your account's login names you to that provider.")
    if plan.get("logins"):
        text += " " + tr("It has no login here: it asks for one in its own terminal.")
    listed = plan.get("notes") if isinstance(plan.get("notes"), list) else []
    said = member_notes([printable_text(str(note)) for note in listed][:20])
    if said:  # (a note of its dry run - the members' modes differ - is part of the question, not a detail)
        text += "\n\n" + "\n".join(said)
    details = []
    inherited = [printable(word) for word in plan.get("inherited") or [] if isinstance(word, str)]
    if inherited:  # (what decides that it reaches the lead's model server the same way: team.lead_inherited)
        details.append(tr("It takes from its lead: {options}.", options=" ".join(inherited)))
        if "--vpn-bypass-tcp" in inherited or "--vpn-bypass-host-ports" in inherited:
            details.append(tr("The same way past Tor to the same LLM server: no new destination, but one more "
                              "sandbox that can use it."))
    if plan.get("where"):
        details.append(tr("Its model: {where}.", where=model_where(plan["where"])))
    return text, "\n\n".join(details) or None


class AddAgentDialog(QDialog):
    """Which agent, and where: in this sandbox (a companion; each agent said as it would join: now, only with a
    restart, or why not) or as a helper in a sandbox of its own. LISTED: `agents list --json`'s answer."""

    def __init__(self, parent, start, listed):
        super().__init__(parent)
        self.setWindowTitle(tr("Add agent to {start}", start=printable(start)))
        can = listed.get("can") or {}
        self.live = list(can.get("companion_live") or [])
        self.restart = list(can.get("companion_restart") or [])
        self.helpers = list(can.get("helper") or [])
        self.why = dict(can.get("why") or {})
        # Why an agent cannot help now (sandbox-ai's own words: the mode, --offline, no kept start ...); a sandbox-ai
        # before 0.2.42 does not say it - every agent is offered then, and its add's dry run says it.
        self.why_helper = dict(can.get("why_helper") or {}) if isinstance(can.get("why_helper"), dict) else {}
        # One that helps only with a restart of the session (macOS: podman machine's VM takes no socket while it
        # runs): offered - its add's dry run says the restart, asked as every restart (dead-end round R07).
        self.helper_restart = [a for a in can.get("helper_restart") or [] if isinstance(a, str)] \
            if isinstance(can.get("helper_restart"), list) else []
        taken = {row.get("agent") for row in listed.get("agents") or [] if row.get("kind") in ("lead", "companion")}
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.agent = QComboBox()
        for agent in backend.AGENTS:
            if agent not in taken or agent in self.helpers:
                self.agent.addItem(title(agent), agent)
        form.addRow(tr("Agent"), self.agent)
        layout.addLayout(form)
        self.inside = QRadioButton(tr("In this sandbox (a companion: the same rules, network and workspace)"))
        self.helper = QRadioButton(tr("As a helper, in a sandbox of its own on the same /work"))
        self.group = QButtonGroup(self)
        for button in (self.inside, self.helper):
            self.group.addButton(button)
            layout.addWidget(button)
        self.inside.setChecked(True)
        # A run with its own LLM server (--llm): a helper on that server - with which of its models, the lead's first
        # - or, your choice, with its own provider (asked again before it is added).
        self.llm = can.get("llm") if isinstance(can.get("llm"), dict) else None
        self.model = QComboBox()
        self.on_server = QRadioButton(tr("On the run's LLM server"))
        self.own = QRadioButton(tr("With its own provider (your choice)"))
        if self.llm:
            for model in self.llm.get("models") or []:
                self.model.addItem(printable(model), model)
            self.where = QButtonGroup(self)
            llm_form = QFormLayout()
            llm_form.addRow(tr("Its model"), self.model)
            for button in (self.on_server, self.own):
                self.where.addButton(button)
                llm_form.addRow(button)
            self.on_server.setChecked(True)
            layout.addLayout(llm_form)
            self.where.buttonToggled.connect(lambda *_: self.explain())
            self.model.currentIndexChanged.connect(lambda _=0: self.explain())
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.add = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.add.setText(tr("Add"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.agent.currentIndexChanged.connect(lambda _=0: self.explain())
        self.group.buttonToggled.connect(lambda *_: self.explain())
        self.explain()

    def value(self):
        """(agent, "companion" | "restart" | "helper")."""
        agent = self.agent.currentData()
        if self.helper.isChecked():
            return agent, "helper"
        return agent, "companion" if agent in self.live else "restart"

    def model_choice(self):
        """(model or None, provider): where the helper's model runs in a run with an LLM server - None, False: the
        run's own model (nothing to name)."""
        if not self.llm:
            return None, False
        if self.own.isChecked():
            return None, True
        model = self.model.currentData()
        return (model if model and model != self.llm.get("model") else None), False

    def explain(self):
        agent, how = self.value()
        self.add.setEnabled(True)
        if how == "helper" and agent in self.helper_restart and agent not in self.helpers:
            self.show_note(tr("{agent} helps this session only with a restart (its conversation continues): asked "
                              "first.", agent=title(agent)))
            return
        if how == "helper" and agent in self.why_helper and agent not in self.helpers:
            # (greyed, with why: nothing is offered that sandbox-ai refuses after the yes)
            self.add.setEnabled(False)
            self.show_note(tr("{agent} cannot help this session now: {why}", agent=title(agent),
                              why=printable_text(str(self.why_helper[agent]))[:600]))
            return
        why = (self.llm or {}).get("why") or {}
        if self.llm:
            helper = how == "helper"
            self.model.setEnabled(helper and self.on_server.isChecked() and agent not in why)
            self.on_server.setEnabled(helper and agent not in why)
            self.own.setEnabled(helper)
            if helper and agent in why and self.on_server.isChecked():
                self.own.setChecked(True)
            elif helper and agent not in why and agent != getattr(self, "shown_agent", agent):
                self.on_server.setChecked(True)  # (another agent: the local way first again)
            self.shown_agent = agent
        if how == "helper" and self.llm and self.own.isChecked():
            text = tr("{agent} would use its own provider: what it reads of this workspace and what you tell it goes "
                      "to that provider, although this run uses the local LLM server {server}.", agent=title(agent),
                      server=printable(self.llm.get("server") or ""))
            if agent in why:
                text = printable_text(why[agent]) + " " + text
            if self.llm.get("vpn"):
                text += " " + tr("Behind {vpn} the provider is reached with your account's login: the account names "
                                 "you to that provider, whatever the exit (no longer anonymous towards it).",
                                 vpn=printable(self.llm["vpn"]))
        elif how == "helper" and self.llm:
            model = self.model.currentData() or self.llm.get("model") or ""
            text = tr("{agent} works in a sandbox of its own on the same /work, on the run's LLM server {server} "
                      "with {model}: no login, no provider's host.", agent=title(agent),
                      server=printable(self.llm.get("server") or ""), model=printable(model))
            if self.llm.get("one_model") and model != self.llm.get("model"):
                text += " " + tr("LM Studio unloads {lead} when {model} loads, and loads it again at the lead's next "
                                 "request.", lead=printable(self.llm.get("model") or ""), model=printable(model))
        elif how == "helper":
            text = tr("{agent} works in a sandbox of its own on the same /work; the session's agent hands it tasks "
                      "(its MCP server ask). Its tasks and answers show in its tab.", agent=title(agent))
        elif how == "companion":
            text = tr("{agent} joins this sandbox now, in a terminal tab of its own.", agent=title(agent))
        elif agent in self.restart:
            text = tr("{agent} cannot join while the sandbox runs - only with a restart of the session (its "
                      "conversation continues): {why}", agent=title(agent),
                      why=printable_text(self.why.get(agent, ""))[:600])
        else:
            text = tr("{agent} cannot join this sandbox: {why}", agent=title(agent),
                      why=printable_text(self.why.get(agent, ""))[:600])
        self.show_note(text)

    def show_note(self, text):
        """TEXT in the note, the dialog grown to read it whole (another agent's reason may be ten lines longer)."""
        self.note.setText(text)
        if not self.isVisible():
            return
        layout = self.layout()
        layout.activate()
        need = layout.totalHeightForWidth(self.width()) if layout.hasHeightForWidth() else \
            layout.totalSizeHint().height()
        if need > self.height():
            self.resize(self.width(), need)


class SwapDialog(QDialog):
    """The agent that takes the place of the session START's own (CURRENT): any other one."""

    def __init__(self, parent, start, current):
        super().__init__(parent)
        self.setWindowTitle(tr("Swap the agent of {start}", start=printable(start)))
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.agent = QComboBox()
        for agent in backend.AGENTS:
            if agent != current:
                self.agent.addItem(title(agent), agent)
        form.addRow(tr("New agent"), self.agent)
        layout.addLayout(form)
        layout.addWidget(explanation(tr(
            "Its agent now: {agent}. The session is started again with the new one; its workspaces, mounts, network "
            "rules, MCP servers, services, approvals and name stay. The new agent gets a HOME of its own; {agent}'s "
            "HOME and conversation are kept and come back when you swap back.",
            agent=title(current) if current else tr("unknown"))))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Next"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def value(self):
        return self.agent.currentData()


def swap_question(start, old, agent, plan):
    """The one question before a swap (PLAN: `agents swap --dry-run --json`'s answer): what it does, the restart
    first."""
    running = plan.get("state") in ("running", "paused", "orphaned")
    text = tr("{agent} takes the place of {old} in {start}: the session is stopped and started again with {agent} "
              "(a restart: what runs in it now ends).", agent=title(agent), old=title(old), start=printable(start)) \
        if running else tr("{agent} takes the place of {old} in {start}: the session starts with {agent}.",
                           agent=title(agent), old=title(old), start=printable(start))
    text += " " + tr("Its workspaces, mounts, network rules, MCP servers, services, approvals and name stay.")
    text += " " + (tr("{agent} gets back the HOME and conversation it had in this session.", agent=title(agent))
                   if plan.get("back") else
                   tr("{agent} gets a HOME of its own (its login copied in, as at any start).", agent=title(agent)))
    text += " " + tr("{old}'s HOME and conversation are kept: swapping back brings them back.", old=title(old))
    # Review 2026-12-02 r3-10: the companions' conversations are in that HOME: they go with it, not to the new agent
    text += " " + tr("The conversations of its companions are in that HOME and go with it.")
    parked = [printable(word) for word in plan.get("parked_options") or [] if isinstance(word, str)]
    if parked:
        text += " " + tr("Kept for {old}, not given to {agent}: {options}.", old=title(old), agent=title(agent),
                         options=" ".join(parked))
    return text


class MemberDialog(QDialog):
    """A new member of TEAM: its agent (not one of MEMBERS), its role and its own security mode."""

    def __init__(self, parent, team, members):
        super().__init__(parent)
        self.setWindowTitle(tr("Add member to team {team}", team=printable(team)))
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.agent = QComboBox()
        for agent in backend.AGENTS:
            if agent not in members:
                self.agent.addItem(title(agent), agent)
        self.role = QLineEdit()
        self.role.setMaxLength(1000)
        self.role.setPlaceholderText(tr("what it is there for, e.g. writes the tests (optional)"))
        self.mode = QComboBox()
        for mode in MODES:
            self.mode.addItem(mode or tr("the team's"), mode)
        # What team add-member takes besides (review multi-agent-2026-11-28, finding 13): its own model, LLM server
        # and VPN, or - in a team on an LLM server, your choice - its own provider.
        self.model = QLineEdit()
        self.model.setPlaceholderText(tr("the team's (optional)"))
        self.llm = QLineEdit()
        self.llm.setPlaceholderText(tr("SERVER[:MODEL] (optional; default: the lead's)"))
        self.vpn = QLineEdit()
        self.vpn.setPlaceholderText(tr("the team's (optional)"))
        self.provider = QCheckBox(tr("With its own provider instead of the team's LLM server (your choice)"))
        form.addRow(tr("Agent"), self.agent)
        form.addRow(tr("Role"), self.role)
        form.addRow(tr("Security mode"), self.mode)
        form.addRow(tr("Model"), self.model)
        form.addRow(tr("LLM server"), self.llm)
        form.addRow(tr("VPN profile"), self.vpn)
        form.addRow(self.provider)
        layout.addLayout(form)
        layout.addWidget(explanation(tr("It works in a sandbox of its own on the team's workspace and takes its "
                                        "tasks from the team's task board. A security mode laxer than the others' is "
                                        "flagged: they share the workspace.")))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Add"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def value(self):
        """(agent, role, own): OWN its own --mode, --model and --llm, and "--vpn" (a profile) and "--provider" (its
        own provider) where chosen - member_join hands those two on as such."""
        mode = self.mode.currentData()
        own = {"--mode": mode} if mode else {}
        for option, field in (("--model", self.model), ("--llm", self.llm), ("--vpn", self.vpn)):
            if field.text().strip():
                own[option] = field.text().strip()
        if self.provider.isChecked():
            own["--provider"] = "yes"
        return self.agent.currentData(), self.role.text().strip() or None, own


class Agents:
    """The four actions for PAGE (the Sessions page: sai, terminal, refresh_soon, start_host, run_buttons; the Board:
    sai and terminal). Each step that ends gives DONE(result) its answer (None: not done) when one is given."""

    def __init__(self, page):
        self.page = page

    def refresh(self):
        refresh = getattr(self.page, "refresh_soon", None)
        if refresh is not None:
            refresh(again=True)

    @property
    def sai(self):
        return self.page.sai

    def target(self, instance):
        """(host, start) of the running kept start INSTANCE; None, said, otherwise."""
        if instance is None or getattr(instance, "kind", "") != "session" or getattr(instance, "state", "") != "running":
            inform(self.page, tr("Agents"), tr("Select a running kept start (a session) first."))
            return None
        host, name = self.page.start_host(instance)
        if not backend.valid_run(name):
            warn(self.page, tr("Agents"), tr("Not a start's name: {ident}", ident=printable(name)[:60]))
            return None
        return host, name

    def held(self):
        """What background() gets for these actions: the page counts them, its run buttons wait."""
        return {"owner": self.page, "source": getattr(self.page, "run_buttons", None), "timeout": 900, "work": True}

    def refused(self, heading, error):
        applog.log("WARNING", "agents", f"{heading}: {applog.redact(str(error))[:300]}")
        warn(self.page, heading, refused_text(error))

    def open_terminal(self, host, words, label):
        try:
            argv = self.sai.agent_terminal_argv(host, words)
        except ValueError as exc:
            self.refused(tr("No terminal opened"), exc)
            return
        self.page.terminal(argv, label if host == "local" else f"{printable(host)}: {label}", embedded=True)

    # -- Add agent… --

    def add_agent(self, instance):
        target = self.target(instance)
        if target is None:
            return
        host, start = target
        background(self.sai.agents_list, host, start, **self.held(), what=f"agents list {start}",
                 done=lambda listed, error: self.choose_agent(host, start, listed, error))

    def choose_agent(self, host, start, listed, error):
        if error is not None:
            return self.refused(tr("Add agent"), error)
        dialog = AddAgentDialog(self.page, start, listed)
        if exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return None
        agent, how = dialog.value()
        model, provider = dialog.model_choice() if how == "helper" else (None, False)
        return self.join(host, start, agent, "helper" if how == "helper" else "companion", listed, model=model,
                         provider=provider, said=dialog.note.text())

    def join(self, host, start, agent, how, listed, done=None, model=None, provider=False, said=None):
        """AGENT for the running START on HOST: HOW "helper" (a sandbox of its own) or "companion" (in its sandbox: at
        once where LISTED's "can" says so, else only with a restart - asked as such - or not at all, said why). What
        it opens or does is said first; DONE(result) once it is done (None: not done). In a run with its own LLM
        server a helper uses it (MODEL: another of its models), or - PROVIDER, your choice - its own provider: SAID
        (the dialog's words) is what is asked then."""
        can = listed.get("can") or {}
        offer = can.get("llm") if isinstance(can.get("llm"), dict) else None
        if how == "helper":
            # (your yes answers what the launcher would ask: its own provider, a model that unloads the lead's)
            yes = bool(provider or (model and offer and offer.get("one_model")))
            # Its dry run first - every check of its add: what it would refuse is said before anything is asked.
            return background(self.sai.agents_helper_check, host, start, agent, model, provider, yes,
                              **self.held(), what=f"agents add {start} {agent} --helper --dry-run",
                              done=lambda plan, error: self.confirm_helper(host, start, agent, listed, plan, error,
                                                                           done, model, provider, yes, said))
        if agent not in (can.get("companion_live") or []):
            if agent not in (can.get("companion_restart") or []):
                self.refused(tr("Add agent"), (can.get("why") or {}).get(agent) or tr("It cannot join this sandbox."))
                return self.finish(done, None)
            if ask_first(self.page, "start-restart", tr("Add agent"), tr("{agent} joins {start} only with a restart: the session is "
                                                      "stopped and started again with {agent} beside its agent (its "
                                                      "conversation continues; the team image is built if it is not "
                                                      "there).", agent=title(agent), start=printable(start)),
                         tr("Restart with it")):
                def restart_with(again):
                    # The team image it needs is built first where the host lacks it (team_build: asked, one tab).
                    argv = self.sai.agents_restart_argv(host, start, agent, again)
                    team_build.restart(self.page, self.sai, host, start, [agent], argv, lambda argv: self.page.terminal(
                        argv, tr("restart: {name}", name=printable(start)), embedded=True),
                                       lead=listed.get("host_agent"), held=self.held())
                # Asked first, as every restart: what its run released for the run, what you kept 'always' (R2-2).
                stop_keep.again_before(self.page, self.sai, host, start, restart_with, runner=background, kept=True,
                                       command="agents")
            return self.finish(done, None)
        # A companion now: what it opens is said first (its dry run), then it joins.
        return background(self.sai.agents_check, host, start, agent, **self.held(),
                          what=f"agents add {start} {agent} --dry-run",
                        done=lambda plan, error: self.confirm_companion(host, start, agent, plan, error, done))

    def offered(self, host, start, agent, error, again):
        """What gives the refused add of AGENT to START on HOST - a restart (macOS: the helper comes with it), a
        paused start's resume, what it lacks - asked once here and done (live_fixes), then AGAIN(). True when it was
        dealt with so (dead-end round R07: the refusal was a warning with its command to type)."""
        from . import live_fixes
        return live_fixes.handled(self.page, self.sai, host, live_fixes.refusal(error=error), again,
                                  tr("Add agent"), start=start)

    def confirm_helper(self, host, start, agent, listed, plan, error, done, model, provider, yes, said):
        """The helper's dry run said: refused (its words, or what gives it offered), or asked first and added on the
        human's yes."""
        if error is not None:
            again = lambda: self.join(host, start, agent, "helper", listed, done, model, provider, said)  # noqa: E731
            if not self.offered(host, start, agent, error, again):
                self.refused(tr("Add agent"), error)
            return self.finish(done, None)
        offer = (listed.get("can") or {}).get("llm")
        text = said if isinstance(offer, dict) and said else tr(
            "{agent} starts in a sandbox of its own on the same /work as a helper of {start}: its own login and "
            "its provider's hosts there.", agent=title(agent), start=printable(start))
        if not ask_first(self.page, "agents-add", tr("Add agent"), text,
                         tr("Add with its own provider") if provider else tr("Add")):
            return self.finish(done, None)
        return background(self.sai.agents_add, host, start, agent, True, False, model, provider, yes,
                          **self.held(), what=f"agents add {start} {agent} --helper",
                          done=lambda result, error: self.added(host, start, agent, result, error, done))

    @staticmethod
    def finish(done, result):
        if done is not None:
            done(result)
        return result

    def confirm_companion(self, host, start, agent, plan, error, done=None):
        if error is not None:
            self.refused(tr("Add agent"), error)
            return self.finish(done, None)
        opened = [printable(h) for h in plan.get("opened") or []]
        text = tr("{agent} joins {start} in its sandbox: the same rules, network, approvals and workspace. It signs "
                  "in in its own terminal (only a restart with it gives it your login, which a start writes back "
                  "when refreshed).", agent=title(agent), start=printable(start))
        if opened:
            text += " " + tr("For it, this run may reach: {hosts}.", hosts=", ".join(opened))
        if not ask_first(self.page, "agents-add", tr("Add agent"), text, tr("Add")):
            return self.finish(done, None)
        return background(self.sai.agents_add, host, start, agent, **self.held(), what=f"agents add {start} {agent}",
                        done=lambda result, error: self.added(host, start, agent, result, error, done))

    def added(self, host, start, agent, result, error, done=None):
        if error is not None:
            if not self.offered(host, start, agent, error, lambda: self.refresh()):
                self.refused(tr("Add agent"), error)
            return self.finish(done, None)
        self.refresh()
        terminal = result.get("terminal")
        if terminal:
            label = tr("{agent} in {start}", agent=title(agent), start=printable(start))
            self.open_terminal(host, terminal, label)
        inform(self.page, tr("Add agent"), printable_text(result.get("message") or ""), modal=False)
        return self.finish(done, result)

    # -- an agent out of the running start (the Board's parts) --

    def leave(self, host, start, agent, helper=False, done=None, intro=""):
        """AGENT out of the running START on HOST now (a companion added while it runs, or a helper: HELPER), asked
        first (INTRO: what the asking page says before); DONE(result) once it is done (None: not done)."""
        text = tr("The helper {agent} of {start} stops now: its sandbox ends, and the agent can no longer hand it "
                  "tasks.", agent=title(agent), start=printable(start)) if helper else \
            tr("{agent} leaves {start} now: its terminal ends. The hosts opened for it stay open until the run ends.",
               agent=title(agent), start=printable(start))
        if not ask_first(self.page, "agents-remove", tr("Remove agent"), " ".join(filter(None, [intro, text])),
                         tr("Remove from {start}", start=printable(start)), reject=tr("Keep it running")):
            return self.finish(done, None)
        return background(self.sai.agents_remove, host, start, agent, helper, **self.held(),
                          what=f"agents remove {start} {agent}" + (" --helper" if helper else ""),
                          done=lambda result, error: self.left(result, error, done))

    def left(self, result, error, done=None):
        if error is not None:
            self.refused(tr("Remove agent"), error)
            return self.finish(done, None)
        self.refresh()
        inform(self.page, tr("Remove agent"), printable_text(result.get("message") or ""), modal=False)
        return self.finish(done, result)

    def restart_without(self, host, start, agent, done=None):
        """A companion given at the start (--with AGENT) out of START: only a restart does it, asked first; the
        restart runs in a terminal (`sandbox-ai resume START --restart --drop-option with=AGENT`)."""
        if ask_first(self.page, "start-restart", tr("Remove agent"), tr(
                "{agent} was given at the start of {start}: only a restart takes it out. The session is stopped and "
                "started again without it (its conversation continues).", agent=title(agent), start=printable(start)),
                tr("Restart without it")):
            argv = self.sai.agents_drop_restart_argv(host, start, agent)
            self.page.terminal(argv, tr("restart: {name}", name=printable(start)), embedded=True)
        return self.finish(done, None)

    # -- Swap agent… --

    def swap_target(self, instance):
        """(host, start, its agent) of the kept start INSTANCE (running or stopped); None, said, otherwise."""
        if instance is None or getattr(instance, "kind", "") != "session" or \
                getattr(instance, "state", "") in ("damaged", ""):
            inform(self.page, tr("Swap agent"), tr("Select a kept start (a session) first."))
            return None
        host, name = self.page.start_host(instance)
        if not backend.valid_run(name):
            warn(self.page, tr("Swap agent"), tr("Not a start's name: {ident}", ident=printable(name)[:60]))
            return None
        return host, name, getattr(instance, "agent", None)

    def swap_agent(self, instance):
        """Swap agent…: the agent chosen, the swap's dry run said as one question (the restart first), then
        `sandbox-ai agents swap START AGENT --yes` in a terminal tab - which becomes the session's terminal."""
        target = self.swap_target(instance)
        if target is None:
            return None
        host, start, current = target
        dialog = SwapDialog(self.page, start, current)
        if exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return None
        return self.swap_to(host, start, current, dialog.value())

    def swap_to(self, host, start, current, agent, done=None):
        if agent not in backend.AGENTS:
            return self.finish(done, None)
        return background(self.sai.agents_swap_check, host, start, agent, **self.held(),
                          what=f"agents swap {start} {agent} --dry-run",
                          done=lambda plan, error: self.confirm_swap(host, start, current, agent, plan, error, done))

    def confirm_swap(self, host, start, current, agent, plan, error, done=None):
        if error is not None:
            self.refused(tr("Swap agent"), error)
            return self.finish(done, None)
        old = plan.get("from") if plan.get("from") in backend.AGENTS else current
        if not ask_first(self.page, "start-restart", tr("Swap agent"), swap_question(start, old, agent, plan),
                         tr("Swap to {agent}", agent=title(agent)), reject=tr("Keep {agent}", agent=title(old))):
            return self.finish(done, None)
        def swap_with(again):
            argv = self.sai.agents_swap_argv(host, start, agent, again)
            label = tr("{agent} in {start}", agent=title(agent), start=printable(start))
            self.page.terminal(argv, label if host == "local" else f"{printable(host)}: {label}", embedded=True)
            self.refresh()
            self.finish(done, plan)
        # Asked first, as every restart: what its run released for the run, what you kept 'always' (R2-2).
        stop_keep.again_before(self.page, self.sai, host, start, swap_with, runner=background, kept=True,
                               command="agents")
        return plan

    # -- Make it a team… --

    def make_team(self, instance):
        target = self.target(instance)
        if target is None:
            return
        host, start = target
        self.make_team_now(host, start)

    def make_team_now(self, host, start, name=None, done=None):
        """The running START on HOST leads a new team (NAME, else the start's name), asked first; DONE(result)."""
        if not ask_first(self.page, "team-from-session", tr("Make it a team"),
                       tr("{start} leads a new team now, without a restart: its task board is attached to it. Add "
                          "members afterwards (Agents › Add member…).", start=printable(start)), tr("Make it a team")):
            return self.finish(done, None)

        def team_now(again=False):
            # `team from-session` of START on HOST (asked above). AGAIN: after what gave it (a resume) - a refusal
            # then is said, never offered once more (no loop).
            return background(self.sai.team_from_session, host, start, name, **self.held(),
                              what=f"team from-session {start}",
                              done=lambda result, error: self.made(start, result, error, done,
                                                                   None if again else host, name,
                                                                   lambda: team_now(again=True)))
        return team_now()

    def made(self, start, result, error, done=None, host=None, name=None, again=None):
        """What `team from-session` of START gave: RESULT, or ERROR - offered its way (HOST: a resume, an update),
        then AGAIN() - else said."""
        if error is not None:
            if host is not None and again is not None and self.team_way(host, start, error, again):
                return self.finish(done, None)
            self.refused(tr("Make it a team"), error)
            return self.finish(done, None)
        self.refresh()
        # (the words for the lead are the message: in its text, where they are read and copied - not in a details box)
        words = printable_text(result.get("prompt") or "")
        inform(self.page, tr("Make it a team"),
               tr("{start} leads the team {team} now. Tell it about its team (the task board's instructions say it too):",
                  start=printable(start), team=printable(result.get("team") or "")) + (f"\n\n{words}" if words else ""),
               modal=False)
        return self.finish(done, result)

    def team_way(self, host, start, error, again):
        """What gives the refused `team from-session` of START on HOST, offered in place (dead-end round R26: "resume
        it (sandbox-ai resume NAME), then: sandbox-ai team from-session NAME" was a warning to copy from): a paused
        start resumed after one question and the team made then (AGAIN), a canary's pause its own question, a run of
        an older sandbox-ai the one restart question. True when it was offered so."""
        from . import live_fixes, restart_question
        code = getattr(error, "code", None)
        if code in ("paused", "canary-paused"):
            refused = error if getattr(error, "resume", None) else None
            return live_fixes.handled(self.page, self.sai, host, refused, again, tr("Make it a team"), start=start)
        words = getattr(error, "restart", None)
        if code == "too-old" and words and restart_question.checked_words(start, words) is not None:
            return restart_question.offer_restart(self.page, self.sai, host, start, words, why=str(error),
                                                  title=tr("Make it a team")) or True
        return False

    # -- Add member… / Remove member… --

    def team_of(self, instance, then, heading, make=False):
        """THEN(host, start, team) with the team INSTANCE leads. MAKE (Add member…): a start that leads none is made
        a team here (Make it a team…, asked as there) and THEN goes on - no "Make it a team… first" (dead-end audit
        r2, A16)."""
        target = self.target(instance)
        if target is None:
            return
        host, start = target

        def listed(found, error):
            if error is not None:
                return self.refused(heading, error)
            team = found.get("team")
            if (not team or team.get("role") != "lead") and make:
                return self.make_team_now(host, start, done=lambda result: result is not None and self.team_of(
                    instance, then, heading))
            if not team or team.get("role") != "lead":
                return inform(self.page, heading, tr("{start} leads no team: there is no member to remove.",
                                                     start=printable(start)))
            if not team.get("live_members"):
                return inform(self.page, heading, tr("The team {team} was started by an older sandbox-ai: its "
                                                     "members are fixed.", team=printable(team.get("name") or "")))
            return then(host, start, team)
        background(self.sai.agents_list, host, start, **self.held(), what=f"agents list {start}", done=listed)

    def add_member(self, instance):
        self.team_of(instance, self.choose_member, tr("Add member"), make=True)

    def choose_member(self, host, start, team):
        dialog = MemberDialog(self.page, team["name"], team.get("members") or [])
        if exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return None
        agent, role, own = dialog.value()
        return self.member_join(host, team, agent, role, own)

    def member_join(self, host, team, agent, role=None, own=None, done=None):
        """AGENT a new member of the running TEAM ({"name", ...}) on HOST, with ROLE and OWN ({"--model"/"--llm"/
        "--mode": value}; "--vpn": its own profile, "--provider": its own provider): its dry run said first, asked;
        DONE(result)."""
        own = dict(own or {})
        vpn, provider = own.pop("--vpn", None), bool(own.pop("--provider", None))
        return background(self.sai.team_add_member_check, host, team["name"], agent, role, own, vpn, provider,
                        **self.held(), what=f"team add-member {team['name']} {agent} --dry-run",
                        done=lambda plan, error: self.confirm_member(host, team, agent, role, own, plan, error, done,
                                                                     vpn, provider))

    def confirm_member(self, host, team, agent, role, own, plan, error, done=None, vpn=None, provider=False):
        if error is not None:
            self.refused(tr("Add member"), error)
            return self.finish(done, None)
        text, details = member_question(agent, team["name"], plan, provider)
        if not ask_first(self.page, "team-member-add", tr("Add member"), text, tr("Add"), details=details):
            return self.finish(done, None)
        # (what its dry run said it asks - another model on the lead's LM Studio - is in the question just answered)
        yes = bool(plan.get("asks"))
        return background(self.sai.team_add_member, host, team["name"], agent, role, own, vpn, False, provider, yes,
                        **self.held(), what=f"team add-member {team['name']} {agent}",
                        done=lambda result, error: self.member_added(host, agent, result, error, done))

    def member_added(self, host, agent, result, error, done=None):
        if error is not None:
            self.refused(tr("Add member"), error)
            return self.finish(done, None)
        self.refresh()
        if result.get("terminal"):
            self.open_terminal(host, result["terminal"], printable(result.get("session") or agent))
        return self.finish(done, result)

    def remove_member(self, instance):
        self.team_of(instance, self.choose_removed, tr("Remove member"))

    def choose_removed(self, host, start, team):
        others = [m for m in team.get("members") or [] if (team.get("sessions") or {}).get(m) != start]
        if not others:
            return inform(self.page, tr("Remove member"), tr("The team {team} has no member but its lead.",
                                                             team=printable(team["name"])))
        member = choose(self.page, tr("Remove member"), tr("Which member of team {team} stops and leaves it? Its "
                                                          "tasks not done yet are closed on the task board; its "
                                                          "session is kept.", team=printable(team["name"])),
                        [(m, title(m)) for m in others], destructive=tuple(others))
        if member is None:
            return None
        return self.member_leave(host, team, member)

    def member_leave(self, host, team, member, done=None, intro="", found=None):
        """MEMBER (an agent of the running TEAM on HOST) stops and leaves it, asked first with what becomes of its
        session and HOME (INTRO: what the asking page says before) and with what it got during its run that the
        project file lacks (FOUND, stop_keep.read_lists, read first in the background; saved before it stops);
        DONE(result)."""
        session = (team.get("sessions") or {}).get(member) or f"{team['name']}-{member}"
        if found is None:
            return stop_keep.with_lists(self.page, self.sai, [(host, session)], lambda lists: self.member_leave(
                host, team, member, done, intro, lists), runner=background)
        text = tr("{agent} stops and leaves team {team}.", agent=title(member), team=printable(team["name"])) + " " + \
            tr("Its tasks not done yet are closed on the task board. Its session {session} and its HOME are "
               "kept, stopped: Delete… on the Sessions page deletes them.", session=printable(session))
        answer = ask_first(self.page, "team-member-remove", tr("Remove member"), " ".join(filter(None, [intro, text])),
                           tr("Remove"), **({"keep": found} if found else {}))
        if not answer:
            return self.finish(done, None)

        def leaving():  # (its thread) what it got, saved first
            stop_keep.save_first(self.sai, answer, found, (host, session))
            return self.sai.team_remove_member(host, team["name"], member,
                                             **({"no_keep": True} if (host, session) in found else {}))

        def removed(result, error):
            stop_keep.said(self.page)
            return self.member_removed(result, error, done)
        return background(leaving, **self.held(), what=f"team remove-member {team['name']} {member}", done=removed)

    def member_removed(self, result, error, done=None):
        if error is not None:
            self.refused(tr("Remove member"), error)
            return self.finish(done, None)
        self.refresh()
        inform(self.page, tr("Remove member"), printable_text(result.get("message") or ""), modal=False)
        return self.finish(done, result)
