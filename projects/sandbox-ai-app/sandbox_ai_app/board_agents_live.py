"""The Board while its project runs: the agents of the running start shown on their parts, and the parts that stand
for agents acting on that start (docs/AGENTS_LIVE_API.md; the Sessions page's Agents ▸ does the same from a session).

- Which start runs the board's project is read as the Devices and Limits parts read it (the board's first project
  folder on the board's host: this machine's runs, another host's `sandbox-ai list --json`), then its agents
  (`sandbox-ai agents list START --json`), all in the background. Its companions, helpers and team members are marked
  "live" on their parts; one that runs and has no part is offered as one ("On the Board too": kept for the next start),
  never put there unasked.
- A companion part (--with) or a helper part (--helper) added while the project runs offers to add that agent to the
  running start now (`agents add`); removed, it offers to take it out (`agents remove`, asked first). A Team part's
  member checked or unchecked offers `team add-member` / `team remove-member` on the running team; a Team part added to
  the board of a plain running session offers `team from-session`. What cannot be done now says why in the listing's
  words, with the restart where that is the way.
- Every action runs through agents_live_view.Agents (the same calls and questions as the Sessions page) on the board's
  host. A live action never changes the board - what Apply writes - unless the human chose so ("Now and for the next
  start" keeps the part; "Only now" takes it off the board again; "On the Board too" puts one there).
"""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QPushButton

from . import applog, board as B
from .agents_live_view import Agents, refused_text, title
from .files import printable, printable_text
from .i18n import tr
from .widgets import background, choose, flow, plain_label, safe_tooltip, single_shot, warn

LOCAL = "local"
KINDS = ("agent", "companion", "helper", "team")  # the parts whose properties show the running start's agents


def wanted(board):
    """What BOARD asks of a start in the parts that stand for agents: (its companions, its helpers, the Team part's
    members or None without a connected Team part)."""
    team = B.team_node(board)
    return (tuple(dict.fromkeys(B.agent_parts(board, "companion"))),
            tuple(dict.fromkeys(B.agent_parts(board, "helper"))),
            tuple(B.team_members(team.props)) if team is not None else None)


def live_of(listed):
    """{"companions": {agent: how ("start" | "live")}, "helpers": [agent], "team": the listing's team or None,
    "members": [agent]} of `agents list --json`'s LISTED: what runs in that start now (a companion that ended is not)."""
    companions, helpers = {}, []
    for row in listed.get("agents") or []:
        if not isinstance(row, dict) or row.get("agent") not in B.AGENTS:
            continue
        if row.get("kind") == "companion" and row.get("state") != "ended":
            companions[row["agent"]] = "start" if row.get("how") == "start" else "live"
        elif row.get("kind") == "helper" and row["agent"] not in helpers:
            helpers.append(row["agent"])
    team = listed.get("team") if isinstance(listed.get("team"), dict) else None
    members = [m for m in (team.get("members") or []) if m in B.AGENTS] if team else []
    return {"companions": companions, "helpers": helpers, "team": team, "members": members}


def why_not(listed, start, agent, kind, host=None):
    """Why KIND ("companion" or "helper") AGENT cannot be added to START now, in the listing's words (None: it can,
    or a companion only with a restart: LISTED's can.companion_restart). HOST: where START runs - a paused start's
    reason then carries its resume (live_fixes.reason: asked once, resumed there, then the agent is added)."""
    state = listed.get("state")
    if state == "paused":
        from . import live_fixes
        # (without HOST no fix: the words alone)
        return live_fixes.reason(tr("{start} is paused: resume it first.", start=printable(start)), host,
                                 start if host else None)
    if state not in (None, "running"):
        return tr("{start} does not run.", start=printable(start))
    can = listed.get("can") or {}
    if kind == "helper":
        if agent in (can.get("helper") or []) or agent in (can.get("helper_restart") or []):
            return None  # (one that comes with a restart: its add asks the restart - dead-end round R07)
        why = (can.get("why_helper") or {}).get(agent) if isinstance(can.get("why_helper"), dict) else None
        return printable_text(str(why))[:600] if why else tr("{agent} is its helper already.", agent=title(agent))
    if agent in (can.get("companion_live") or []) or agent in (can.get("companion_restart") or []):
        return None
    why = (can.get("why") or {}).get(agent)
    return printable_text(str(why))[:600] if why else tr("{agent} is in {start} already.", agent=title(agent),
                                                         start=printable(start))


class BoardAgentsLive:
    """BoardPage's part of it (self: the page - sai, terminal, board, host(), change(), show_notice(), inspector)."""

    def live_agents_init(self):
        self.agents = Agents(self)
        # The running start of the board's project and its agents, as last read: {"host", "path", "start", "listed"}
        # ({"host", "path", "start", "error"} when its listing failed), or None when nothing runs it.
        self.agents_live, self.agents_live_token = None, 0

    def live_agents_path(self):
        workspaces = self.board.of_kind("workspace")
        return str(workspaces[0].props.get("path") or "").strip() if workspaces else ""

    def look_up_live_agents(self, then=None):
        """Which start runs the board's project now on the board's host, and its agents, read in the background; the
        parts are marked and THEN(state) runs on the GUI thread (state: self.agents_live, None when nothing runs)."""
        path, host = self.live_agents_path(), self.host()
        self.agents_live_token += 1
        token = self.agents_live_token
        if not path:
            return self.live_agents_known(token, host, path, None, None, then)
        sai = self.sai
        lead = (wanted(self.board)[2] or (None,))[0]

        def read():
            if host == LOCAL:
                start = sai.run_for(path)
            else:  # the start of that host whose workspace this is (sandbox-ai list --json there; a paused one too)
                folder = path.rstrip("/")
                start = next((i.name for i in sai.host_instances(host) or [] if i.state in ("running", "paused")
                              and i.kind in ("run", "session") and str(i.project or "").rstrip("/") == folder), None)
            if not start:
                return None
            try:
                listed = sai.agents_list(host, start)
            except ValueError as exc:  # (refused, or a host too old: said on the parts, never raised)
                return {"start": start, "error": exc}
            team = listed.get("team") if isinstance(listed.get("team"), dict) else None
            session = ((team or {}).get("sessions") or {}).get(lead) if lead else None
            if team and team.get("role") == "member" and session and session != start:
                # (a member of the board's team found first: the lead's start is the board's own)
                try:
                    start, listed = session, sai.agents_list(host, session)
                except ValueError as exc:
                    return {"start": session, "error": exc}
            return {"start": start, "listed": listed}
        background(read, owner=self, timeout=300, work=False, what=f"agents list (the board's start on {host})",
                   done=lambda found, error: self.live_agents_known(token, host, path, found, error, then))
        return None

    def live_agents_known(self, token, host, path, found, error, then):
        if token != self.agents_live_token:
            return None  # (an answer for a look before: the next one follows)
        if error is not None:
            applog.log("INFO", "board", f"the agents of the board's start not read: {applog.error_text(error)}")
            found = None
        self.agents_live = {"host": host, "path": path, **found} if found else None
        self.fill_findings()  # (the parts' marks)
        if then is not None:
            then(self.agents_live)
        return self.agents_live

    def live_agents_badge(self, node):
        """What a part shows of the running start now ("" when nothing): live on a companion, helper or Team part
        whose agent runs there; on the agent part, the agents that run and have no part."""
        state = self.__dict__.get("agents_live")
        if not state or "listed" not in state or node.kind not in KINDS:
            return ""
        live = live_of(state["listed"])
        agent = node.props.get("agent")
        if node.kind == "companion" and agent in live["companions"]:
            return tr("● live")
        if node.kind == "helper" and agent in live["helpers"]:
            return tr("● live")
        if node.kind == "team" and live["team"]:
            return tr("● live: {members}", members=", ".join(live["members"]))
        if node.kind == "agent":
            missing = self.live_not_on_board(live)
            return tr("● +{count} live, not on the Board", count=len(missing)) if missing else ""
        return ""

    def live_not_on_board(self, live):
        """[(kind, agent)] that run in the start now and have no part on the board (its Team part's members too)."""
        companions, helpers, members = wanted(self.board)
        found = [("companion", a) for a in live["companions"] if a not in companions]
        found += [("helper", a) for a in live["helpers"] if a not in helpers]
        if live["team"] and members is not None:
            found += [("member", a) for a in live["members"] if a not in members]
        return found

    # -- what a change of the board offers on the running start --

    def live_agents_changed(self, before, after):
        """BEFORE and AFTER (wanted()) of a change made on the board: when they differ, what runs the project now is
        read and each difference offered on it (later, on the GUI thread: the change is drawn first)."""
        if before == after:
            return
        single_shot(0, self, lambda: self.look_up_live_agents(lambda state: self.offer_live(before, after,
                                                                                                    state)))

    def offer_live(self, before, after, state):
        if not state:
            return
        if "error" in state:  # (a host too old, a start that refuses: said once, nothing done)
            text = tr("The board changed for the next start; {start} was not asked: {error}",
                      start=printable(state["start"]), error=refused_text(state["error"]))
            self.show_notice(text, "notice-warn")
            from . import backend
            if backend.too_old_said(text):
                # A host's sandbox-ai too old for `agents list`: the note is in the log only (nothing is shown above
                # the board), so its update is offered right here - the warning has "Update sandbox-ai on HOST"
                # beside OK (update_offer) - and the running start is asked again after it.
                warn(self, tr("Agents"), text, modal=False, unlock=lambda: self.look_up_live_agents(
                    lambda again: self.offer_live(before, after, again)))
            return
        live = live_of(state["listed"])
        for kind, index in (("companion", 0), ("helper", 1)):
            running = live["companions"] if kind == "companion" else live["helpers"]
            for agent in after[index]:
                if agent not in before[index] and agent not in running:
                    self.offer_join(kind, agent, state)
            for agent in before[index]:
                if agent not in after[index] and agent in running:
                    self.offer_leave(kind, agent, state)
        if after[2] is not None and before[2] is None and not live["team"]:
            self.offer_team(state)
        elif after[2] is not None and before[2] is not None and live["team"]:
            for agent in after[2]:
                if agent not in before[2] and agent not in live["members"]:
                    self.offer_member_join(agent, state)
            for agent in before[2]:
                if agent not in after[2] and agent in live["members"]:
                    self.offer_member_leave(agent, state)

    def live_done(self, _result=None):
        """After a live action (done or not): the running start's agents read again, the parts marked anew."""
        self.look_up_live_agents()
        self.inspect_timer.start()

    def offer_join(self, kind, agent, state, part=True, resumed=False):
        """KIND AGENT for the running start: offered (PART: its part was just put on the board, which keeps it for the
        next start - "Only now" takes it off again), then added through Agents.join."""
        host, start, listed = state["host"], state["start"], state["listed"]
        why = why_not(listed, start, agent, kind, host)
        if why:
            from . import live_fixes

            def go_on():  # (it runs now: what it can take is read again, then the agent is offered)
                self.look_up_live_agents(lambda fresh: self.offer_join(kind, agent, fresh, part, resumed=True)
                                         if fresh and "listed" in fresh else None)
            fix = None if resumed else live_fixes.fix_for(self, why, go_on)
            if fix is not None:  # (paused: resumed after one question, then the agent is added)
                fix()
                return None
            self.show_notice(tr("{agent} is on the Board for the next start. {start} cannot take it now: {why}",
                                agent=title(agent), start=printable(start), why=why), "notice-warn")
            return None
        restart = kind == "companion" and agent not in ((listed.get("can") or {}).get("companion_live") or [])
        if restart:
            text = tr("{start} runs this project now and can take {agent} only with a restart: {why}",
                      start=printable(start), agent=title(agent),
                      why=printable_text(str(((listed.get("can") or {}).get("why") or {}).get(agent) or ""))[:600])
            choices = [("now", tr("Restart with it…"))]
        else:
            text = tr("{start} runs this project now: add {agent} to it too?", start=printable(start),
                      agent=title(agent))
            choices = [("now", tr("Now and for the next start")), ("only", tr("Only now"))] if part else \
                [("now", tr("Add to {start} now", start=printable(start)))]
        answer = choose(self, tr("Add agent"), on_host(host, text), choices, cancel=tr("Only for the next start")
                        if part else tr("Cancel"))
        if answer is None:
            return None
        if answer == "only":
            self.take_part_off(kind, agent)
        return self.agents.join(host, start, agent, kind, listed, done=self.live_done)

    def offer_leave(self, kind, agent, state):
        """KIND AGENT that runs in the start and left the board: out of the running start too, asked first (one given
        at the start only with a restart, offered as such)."""
        host, start = state["host"], state["start"]
        intro = tr("{agent} is off the Board for the next start.", agent=title(agent))
        if kind == "companion" and live_of(state["listed"])["companions"].get(agent) == "start":
            return self.agents.restart_without(host, start, agent, done=self.live_done)
        return self.agents.leave(host, start, agent, kind == "helper", done=self.live_done,
                                 intro=on_host(host, intro))

    def offer_team(self, state, resumed=False):
        """A Team part put on the board of a plain running session: Make it a team now (team from-session). One that
        cannot lead a team now says why in the listing's words, with what gives it from here (dead-end round R26: the
        notice "paused, a member already, or started by an older sandbox-ai" had nothing to press) - a paused start
        resumed after one question and offered again, a run of an older sandbox-ai the one restart question."""
        host, start, listed = state["host"], state["start"], state["listed"]
        if not (listed.get("can") or {}).get("team"):
            why = team_why(listed, start, host)
            if not resumed:
                from . import live_fixes

                def go_on():  # (it runs now: read again, then offered as a team)
                    self.look_up_live_agents(lambda fresh: self.offer_team(fresh, resumed=True)
                                             if fresh and "listed" in fresh else None)
                fix = live_fixes.fix_for(self, why, go_on)
                if fix is not None:
                    fix()
                    return None
            if self.offer_team_restart(state, why):
                return None
            self.show_notice(tr("The Team part is for the next start: {start} cannot lead a team now: {why}",
                                start=printable(start), why=why), "notice-warn")
            return None
        answer = choose(self, tr("Make it a team"), on_host(host, tr(
            "{start} runs this project as a single session now. Make it a team without a restart?",
            start=printable(start))), [("now", tr("Make it a team now…"))], cancel=tr("Only for the next start"))
        if answer is None:
            return None
        return self.make_live_team(state)

    def offer_team_restart(self, state, why):
        """A run of an older sandbox-ai leads a team only after a restart (agents list's can.team_restart): the one
        restart question (restart_question); its Team part then offers Make it a team now. True when asked."""
        from . import restart_question
        words = (state["listed"].get("can") or {}).get("team_restart")
        if not words or restart_question.checked_words(state["start"], words) is None:
            return False
        restart_question.offer_restart(self, self.sai, state["host"], state["start"], words, why=str(why),
                                       title=tr("Make it a team"))
        return True

    def make_live_team(self, state):
        node = B.team_node(self.board)
        name = str(node.props.get("name") or "").strip() if node is not None else ""
        return self.agents.make_team_now(state["host"], state["start"], name if B.TEAM_NAME.fullmatch(name) else None,
                                         done=self.live_done)

    def member_options(self, agent):
        """(role, own options) of AGENT on the board's Team part, as team start would give them."""
        node = B.team_node(self.board)
        props = node.props if node is not None else {}
        role = (props.get("roles") or {}).get(agent) if isinstance(props.get("roles"), dict) else None
        own = {option: str(props[key][agent]).strip() for key, option in B.TEAM_MEMBER_OPTIONS
               if isinstance(props.get(key), dict) and str(props[key].get(agent) or "").strip()}
        return (str(role).strip() or None) if role else None, own

    def offer_member_join(self, agent, state, part=True):
        host, live = state["host"], live_of(state["listed"])
        team = live["team"]
        if not team.get("live_members"):
            self.show_notice(tr("{agent} is a member for the next start. The team {team} was started by an older "
                                "sandbox-ai: its members are fixed.", agent=title(agent),
                                team=printable(team.get("name") or "")), "notice-warn")
            return None
        text = tr("The team {team} runs now: add {agent} to it too?", team=printable(team.get("name") or ""),
                  agent=title(agent))
        choices = [("now", tr("Now and for the next start")), ("only", tr("Only now"))] if part else \
            [("now", tr("Add to the team now"))]
        answer = choose(self, tr("Add member"), on_host(host, text), choices,
                        cancel=tr("Only for the next start") if part else tr("Cancel"))
        if answer is None:
            return None
        if answer == "only":
            self.take_member_off(agent)
        role, own = self.member_options(agent)
        return self.agents.member_join(host, team, agent, role, own, done=self.live_done)

    def offer_member_leave(self, agent, state):
        host, start, live = state["host"], state["start"], live_of(state["listed"])
        team = live["team"]
        if (team.get("sessions") or {}).get(agent) == start and team.get("role") == "lead":
            self.show_notice(tr("{agent} leads the running team {team}: it stays until the team stops.",
                                agent=title(agent), team=printable(team.get("name") or "")), "notice-warn")
            return None
        intro = tr("{agent} is off the Board's team for the next start.", agent=title(agent))
        return self.agents.member_leave(host, team, agent, done=self.live_done, intro=on_host(host, intro))

    # -- the board itself, only where the human chose it --

    def take_part_off(self, kind, agent):
        """KIND AGENT's part off the board again ("Only now": the start gets it, the next start not), one step of
        Undo, offering nothing."""
        nodes = [n.id for n in self.board.of_kind(kind) if n.props.get("agent") == agent]

        def update():
            for node_id in nodes:
                self.board.remove(node_id)
        self.change(tr("Remove"), update, live=False)

    def take_member_off(self, agent):
        node = B.team_node(self.board)
        if node is None:
            return

        def update():
            node.props["members"] = [a for a in B.team_members(node.props) if a != agent]
        self.change(tr("Change {name}", name=tr("Members")), update, live=False)

    def put_on_board(self, kind, agent):
        """KIND AGENT, which runs in the start, on the board too (kept for the next start): its part made (a Team part's
        member checked), one step of Undo, offering nothing."""
        if kind == "member":
            node = B.team_node(self.board)
            if node is None:
                return

            def checked():
                node.props["members"] = [*B.team_members(node.props), agent]
            self.change(tr("Change {name}", name=tr("Members")), checked, live=False)
            return

        def update():
            part = self.board.add(kind, agent=agent)
            part.x, part.y = self.free_place(40.0 + B.KINDS[kind].column * 260.0, skip=part.id)
        self.change(tr("Add {name}", name=tr(B.KINDS[kind].title)), update, live=False)

    # -- the properties of the parts that stand for agents --

    def agent_part_choice(self, node):
        """A companion or helper part's agent: one of sandbox-ai's agents (another choice is a change like any)."""
        node_id = node.id
        combo = QComboBox()
        combo.setAccessibleName(tr("Agent"))
        for agent in B.AGENTS:
            combo.addItem(title(agent), agent)
        combo.setCurrentIndex(max(0, combo.findData(node.props.get("agent"))))
        combo.currentIndexChanged.connect(lambda _=0: self.set_prop(node_id, "agent", combo.currentData()))
        self.inspector.addRow(tr("Agent"), combo)

    def live_agent_rows(self, node):
        """Below a companion, helper, Team or agent part's properties: what the running start has of it now and what
        can be done there, once known (read in the background; nothing when nothing runs the project)."""
        self.live_token = getattr(self, "live_token", 0) + 1
        token, node_id = self.live_token, node.id
        self.look_up_live_agents(lambda state: token == self.live_token and self.inspected == node_id and
                                 self.live_agent_rows_found(node_id, state))

    def live_agent_rows_found(self, node_id, state):
        node = self.board.node(node_id)
        if node is None or not state:
            return
        host, start = state["host"], state["start"]
        head = tr("Live: {start} runs this project now.", start=printable(start)) if host == LOCAL else \
            tr("Live: {start} runs this project on {host} now.", start=printable(start), host=printable(host))
        self.inspector.addRow(plain_label(head, role="notice-warn"))
        if "error" in state:
            self.inspector.addRow(plain_label(refused_text(state["error"]), role="notice-warn", selectable=True))
            return
        live, agent = live_of(state["listed"]), node.props.get("agent")
        if node.kind in ("companion", "helper") and agent in B.AGENTS:
            self.agent_part_rows(node.kind, agent, state, live)
        elif node.kind == "team":
            self.team_part_rows(state, live)
        elif node.kind == "agent":
            for kind, name in self.live_not_on_board(live):
                said = {"agent": title(name), "start": printable(start)}
                text = tr("{agent} runs in {start} now and has no part on the Board.", **said) \
                    if kind == "companion" else \
                    tr("{agent} helps {start} now and has no part on the Board.", **said) if kind == "helper" else \
                    tr("{agent} is a member of the running team and not on the Team part.", agent=said["agent"])
                self.inspector.addRow(plain_label(text))
                self.live_button(tr("On the Board too"), tr("Kept for the next start: the part is put on the Board "
                                                            "(Undo takes it off)"),
                                 lambda k=kind, a=name: self.put_on_board(k, a))

    def agent_part_rows(self, kind, agent, state, live):
        start = state["start"]
        running = live["companions"].get(agent) if kind == "companion" else ("live" if agent in live["helpers"]
                                                                            else None)
        if running == "start":
            self.inspector.addRow(plain_label(tr("● {agent} is in {start}: given at its start.", agent=title(agent),
                                                 start=printable(start))))
            self.live_button(tr("Restart without it…"), tr("Only a restart takes it out (asked first)"),
                             lambda: self.agents.restart_without(state["host"], start, agent, done=self.live_done))
        elif running:
            self.inspector.addRow(plain_label(tr("● {agent} runs in {start} now.", agent=title(agent),
                                                 start=printable(start))))
            self.live_button(tr("Remove from {start} now…", start=printable(start)),
                             tr("It ends there now (asked first); the part stays for the next start"),
                             lambda: self.agents.leave(state["host"], start, agent, kind == "helper",
                                                       done=self.live_done))
        else:
            why = why_not(state["listed"], start, agent, kind, state["host"])
            if why:
                self.inspector.addRow(plain_label(tr("Not in {start} now: {why}", start=printable(start), why=why),
                                                  role="notice-warn", selectable=True))
                if getattr(why, "maker", None) is not None:  # (paused: its resume and the join, from here)
                    self.live_button(tr("Resume {start} and add it…", start=printable(start)),
                                     tr("It is resumed on its host (asked first), then the agent joins it"),
                                     lambda: self.offer_join(kind, agent, state, part=False))
                return
            restart = kind == "companion" and agent not in ((state["listed"].get("can") or {}).get(
                "companion_live") or [])
            self.live_button(tr("Restart with it…") if restart else tr("Add to {start} now…", start=printable(start)),
                             tr("Only a restart gives it (asked first)") if restart else
                             tr("It joins the running start now (what it opens is said first)"),
                             lambda: self.offer_join(kind, agent, state, part=False))

    def team_part_rows(self, state, live):
        start, team = state["start"], live["team"]
        if not team:
            if (state["listed"].get("can") or {}).get("team"):
                self.inspector.addRow(plain_label(tr("{start} runs as a single session now.", start=printable(start))))
                self.live_button(tr("Make it a team now…"), tr("Its task board is attached to it, without a restart "
                                                               "(asked first)"),
                                 lambda: self.make_live_team(state))
            else:
                why = team_why(state["listed"], start, state["host"])
                self.inspector.addRow(plain_label(tr("{start} cannot lead a team now: {why}", start=printable(start),
                                                     why=why), role="notice-warn", selectable=True))
                can = state["listed"].get("can") or {}
                if getattr(why, "maker", None) is not None:  # (paused: resumed after one question, then offered)
                    self.live_button(tr("Resume {start} and make it a team…", start=printable(start)),
                                     tr("It is resumed on its host (asked first), then made the lead of a team"),
                                     lambda: self.offer_team(state))
                elif can.get("team_restart"):
                    self.live_button(tr("Restart with it…"), tr("Only a restart lets it lead a team (asked first)"),
                                     lambda: self.offer_team_restart(state, why))
            return
        self.inspector.addRow(plain_label(tr("● Team {team} runs now: {members}.", team=printable(team.get("name") or ""),
                                             members=", ".join(live["members"]))))
        members = wanted(self.board)[2] or ()
        for agent in members:
            if agent not in live["members"]:
                self.live_button(tr("Add {agent} to the team now…", agent=title(agent)),
                                 tr("A sandbox of its own on the team's workspace (asked first)"),
                                 lambda a=agent: self.offer_member_join(a, state, part=False))
        for agent in live["members"]:
            if agent not in members:
                self.live_button(tr("{agent}: on the Board too", agent=title(agent)),
                                 tr("Kept for the next start: checked on the Team part (Undo takes it off)"),
                                 lambda a=agent: self.put_on_board("member", a))

    def live_button(self, text, tip, slot):
        button = QPushButton(text)
        button.setAutoDefault(False)
        button.setToolTip(safe_tooltip(tip))
        button.clicked.connect(lambda _=False: slot())
        self.inspector.addRow("", flow(button))
        return button


def team_why(listed, start, host=None):
    """Why START cannot lead a team now, in the listing's words (can.why_team), a paused one with its resume as the
    fix (live_fixes.reason); the general words where the listing says none (a member already, an older listing)."""
    if listed.get("state") == "paused":
        from . import live_fixes
        return live_fixes.reason(tr("{start} is paused: resume it first.", start=printable(start)), host,
                                 start if host else None)
    why = (listed.get("can") or {}).get("why_team")
    if why:
        return printable_text(str(why))[:600]
    return tr("a member of a team already, or started by an older sandbox-ai.")


def on_host(host, text):
    from .host_choice import on_host as said
    return text if host == LOCAL else said(host, text)
