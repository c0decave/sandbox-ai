"""A part of board_view.py (see BOARD_VIEW_PARTS: the parts run in its namespace, in order). A mixin of BoardPage: what is wrong with the board (checks, findings, More options), the inspector, logins, bridges and teams."""
from __future__ import annotations


class BoardFindingsMixin:
    """What is wrong with the board (checks, findings, More options), the inspector, logins, bridges and teams (BoardPage)."""

    # -- checks --

    def refresh(self):
        engine = self.board.first("engine")
        if self.user_images is None and (self.board.of_kind("service") or (engine is not None and
                                                                           engine.props.get("--image-variant"))):
            self.load_user_images()
        problems = B.problems(self.sai, self.board, self.policy(), self.user_image_names(),
                              session_logins=self.session_logins_known(), templates=self.template_names())
        missing = self.missing_folders()
        problems += B.missing_problems(missing)
        if getattr(self, "create_button", None) is not None:
            self.create_button.setVisible(bool(missing))
        # (a board that starts on another host: its folders are that host's, judged by their text - R1-8)
        score, badges = B.badges(self.board, self.policy(), bases=self.image_bases, host=self.host())
        self.board_findings = (problems, badges)
        if getattr(self, "launcher_state", None) != self.board.state():
            self.launcher_found = []  # (the launcher's problems of another board: its check of this one comes)
        if getattr(self, "tools_state", None) != self.board.state():
            self.tools_found = []  # (the MCP tools another board's model would see: this one's check comes)
        # (the buttons of a verdict about another board did nothing when pressed: gone until this board's verdict)
        if self.secret_state != self.board.state():
            self.secret_button.hide()
        if self.unlock_state != self.board.state():
            self.unlock_button.hide()
        if self.bypass_state != self.board.state():
            self.bypass_button.hide()
        if self.ways_state != self.board.state():
            for button in self.way_buttons:
                button.hide()
        self.fill_findings()
        self.score.setText(tr("Security score: {score} of 100", score=score))
        self.score_button.setText(self.score.text())
        self.refresh_palette()
        command = B.command_line(self.sai, self.board)
        if command != self.preview.toPlainText():  # (the same text set again was laid out again, scrolled to the top)
            self.preview.setPlainText(command)
        self.problems = problems
        self.verdict.setText(tr("The launcher checks the options…"))
        self.check_timer.start(self.check_delay())
        self.look_at_agent_image()  # (its agent's image, in the background: Start only reads the answer)
        self.board_changed.emit()
        self.findings_changed.emit()

    def fill_findings(self):
        """The board's findings (B.problems, the badges) and what the launcher's last check of this very board refused
        about its MCP servers (B.launcher_problems: each problem on its own, on its part, before Start): the parts
        marked, the list filled."""
        problems, badges = getattr(self, "board_findings", ([], []))
        problems = [*problems, *getattr(self, "launcher_found", []), *getattr(self, "tools_found", []),
                    *self.team_findings()]
        levels, why = {}, {}
        for problem in problems:
            if problem.node is not None and levels.get(problem.node) != "error":
                levels[problem.node] = problem.level
        for problem in sorted(problems, key=lambda p: p.level != "error"):  # errors first
            if problem.node is not None:
                why.setdefault(problem.node, []).append(problem.text)
        lead = self.board.first("agent")
        agent = lead.props.get("agent", "claude") if lead is not None else None
        for node in self.board.nodes:
            if node.id in self.items:
                self.items[node.id].update_from(node, levels.get(node.id), self.board.connected(node, lead),
                                                tuple(why.get(node.id, ())), agent=agent,
                                                access=B.workspace_summary(self.board, node)
                                                if node.kind == "workspace" else None)
        # The findings (text, colour, part) as they would be listed: the list is filled again only when they differ -
        # every step of the board (a move, a property) filled it anew, the list laid out and drawn again each time.
        findings = [(("✘ " if problem.level == "error" else "! ") + problem.text,
                     theme.color("bad" if problem.level == "error" else "warn"), problem.node) for problem in problems]
        findings += [({"bad": "▼ ", "warn": "▽ ", "ok": "✔ ", "info": "· "}[badge.level] + badge.text,
                      theme.color(badge.level) if badge.level in ("bad", "warn", "ok") else None, badge.node)
                     for badge in badges]
        if findings != getattr(self, "findings_shown", None):
            self.findings_shown = findings
            self.findings.clear()
            for text, color, node_id in findings:
                # One line each (cut with "…" where the list ends): a finding of several lines as one, its whole
                # text in the tooltip and in its window (a double click).
                item = QListWidgetItem(" ".join(text.split()))
                if color is not None:
                    item.setForeground(QBrush(QColor(color)))
                item.setData(Qt.ItemDataRole.UserRole, node_id)
                item.setData(Qt.ItemDataRole.UserRole + 1, text)
                item.setToolTip(safe_tooltip(text))
                self.findings.addItem(item)

    def check(self):
        """The launcher's own verdict: a dry run of the board (no side effects), in the background. One runs at a time,
        here too (a Python process each; on another host a dry run over SSH, seconds each): an edit meanwhile asks for
        one more after it, with the board as it is then; an answer for an older board or another host is dropped
        (the token)."""
        agent, _, _ = B.values(self.board)
        if not str(agent).strip():  # (a project file without "agent" shown for a running session: that session's)
            agent = self.agent_of_running() or agent
        host = self.host()
        if host != LOCAL and str(agent).strip():  # (no agent: nothing to ask; the check says so: backend.NoAgent)
            self.read_host_options(host, agent)
        self.load_host_policy()  # (with the host's other reads: read again when older than POLICY_TTL)
        self.check_team()  # (a board with a Team part: team start's own verdict too)
        if self.rules_wait(host):  # (the project's ruleset goes to that host first; the check comes after it)
            self.check_token += 1  # (an answer of a check before is about the board without it there)
            return
        if self.check_running:
            self.check_pending = True
            return
        self.check_token += 1
        token = self.check_token
        self.check_running, self.check_pending = True, False
        self.checking_state = self.board.state()  # (one check at a time: the board its verdict is about)
        background(self.sai.host_dry_run, host, agent, B.check_argv(self.sai, self.board, local=host == LOCAL,
                                                                    rules_there=self.rules_there(host)),
                   timeout=120, what=f"the launcher's check of the board (a dry run of {agent} on {host})",
                   done=self.while_alive(lambda result, error: self.checked(token, result, error, host)))

    def while_alive(self, function):
        """FUNCTION as the DONE of a background() call that has no owner (a read must not grey out the page): its late
        result is dropped once this page is deleted (a closed project tab), never delivered to its gone widgets."""
        def done(*arguments):
            if alive(self):
                function(*arguments)
        return done

    def check_delay(self):
        """Milliseconds after an edit before the launcher's verdict is asked for: longer for another host (SSH)."""
        delay = self.settings().get("board_check_delay", 700)  # (a hand-edited settings file: a damaged value is 700)
        delay = delay if isinstance(delay, int) and not isinstance(delay, bool) and 0 <= delay <= 60_000 else 700
        return delay if self.host() == LOCAL else max(delay, REMOTE_CHECK_DELAY)

    def read_host_options(self, host, agent, now=False):
        """The options the launcher of HOST takes for AGENT, read in the background unless known or being read; a
        failed read is tried again after HOST_RETRY seconds (NOW: at once)."""
        key = (host, agent)
        if host == LOCAL or key in self.host_reading or self.host_known.get(key) is not None:
            return
        failed = self.host_failed.get(key)
        if failed is not None and not now and time.monotonic() - failed < HOST_RETRY:
            return
        self.host_known.setdefault(key, None)
        self.host_reading.add(key)
        background(self.sai.host_launch_options, host, agent, timeout=90,
                   what=f"reading which options the sandbox-ai on {host} takes for {agent}",
                   done=self.while_alive(lambda found, error: self.host_options_read(host, agent, found, error)))

    def checked(self, token, result, error, host=None):
        self.check_running = False
        if self.check_pending:  # edited meanwhile: the verdict of the board as it is now
            self.check_pending = False
            self.check_timer.start(0)
            return
        if token != self.check_token or (host is not None and host != self.host()):
            applog.log("DEBUG", "board", "the launcher's verdict is dropped: it is about an older board or another "
                                         "host")
            return
        plan, message = result if error is None else (None, str(error))
        elsewhere = B.folder_of_this_machine(message, host if host is not None else self.host()) \
            if plan is None and error is None else ""
        if elsewhere:  # (its workspace is a folder of this machine, the start is on another host: said so)
            message = f"{(message or '').rstrip()} {elsewhere}"  # (on its last line: the refusal Start says)
        # The dry run's plan of this very board (None when refused): what the start really does for what the board
        # adds - the registries it opens or keeps closed for the toolchains (show_toolchain_needs).
        self.plan_found = (getattr(self, "checking_state", None), plan if isinstance(plan, dict) else None)
        self.show_toolchain_needs()
        self.show_reach()
        # A host that does not answer (ssh's own failure, nothing in time) is no launcher that refuses the options.
        silent = isinstance(error, backend.HostUnreachable)
        applog.changed(("board verdict", id(self)), "INFO", "board", "the launcher accepts the board's options"
                       if plan is not None else (f"{printable(host)} does not answer (the board is not checked): "
                                                 if silent else "the launcher refuses the board's options: ")
                       + applog.tail(message, lines=4, limit=600), quiet="DEBUG")
        # What it refused about the MCP servers, each problem in the findings (on its part) - all of them, before Start.
        found = B.launcher_problems(self.board, message) if plan is None and error is None else []
        # Any other refusal of this very board (a missing secret, an option the mode refuses...): Start would open a
        # terminal that only says it again. Kept to hold Start back once what the start needs is there
        # (start_refused), after one more check.
        refusal = None
        if plan is None and error is None and not found and (message or "").strip():
            last = [line.strip() for line in str(message).splitlines() if line.strip()][-1]
            refusal = printable(re.sub(r"^(?:agent-sandbox|sandbox-ai): ", "", last))[:800]
        # Another host whose sandbox-ai does not know an option yet (the user 2026-11-23: "unrecognized arguments:
        # --toolchain rust" from an older host): said as the update to do, never argparse's usage.
        too_old = self.too_old(host if host is not None else self.host(), message) if plan is None and error is None \
            else None
        if too_old:
            refusal = too_old
        if silent:  # (Start says it, after one more try - not a terminal tab that only shows ssh failing)
            refusal = tr("{host} does not answer: {message}", host=printable(host),
                         message=printable_text(" ".join((message or "").split()))[-600:])
        self.launcher_refusal = (refusal, getattr(self, "checking_state", None), host if host is not None
                                 else self.host())
        # (a host that did not answer said nothing of the start: no plan of what it lacks is asked of it either)
        self.launcher_unanswered = bool(silent)
        if found or getattr(self, "launcher_found", None):
            self.launcher_found, self.launcher_state = found, getattr(self, "checking_state", None)
            self.fill_findings()
        # More MCP tools than the model's class copes with (the dry run's "mcp_tools"): a finding with the servers to
        # leave out, on the LLM part - a warning, the start goes on.
        tools = B.tool_budget_problems(self.board, plan) if plan is not None else []
        if tools or getattr(self, "tools_found", None):
            self.tools_found, self.tools_state = tools, getattr(self, "checking_state", None)
            self.fill_findings()
        # You decide what a sandbox gets: a risky folder is given - accepted, no problem: what the launcher says it
        # means is a note, shown in debug mode only (applog.notes_shown; user 2026-12-28).
        warned = B.path_warnings(B.launcher_warnings(message)) if plan is not None and applog.notes_shown() else ""
        if plan is not None and warned:
            self.verdict.setText(tr("The launcher accepts these options, with a warning: {message}",
                                    message=" ".join(warned.split())[:400]),
                                 whole=tr("The launcher accepts these options, with a warning: {message}",
                                          message=warned[-20000:]))
            self.verdict.setProperty("role", "notice-warn")
        elif plan is not None:
            there = self.rules_there(host) if host not in (None, LOCAL) else None
            self.verdict.setText(tr("The launcher accepts these options.") + (" " + tr(
                "The project's ruleset holds there too: it was copied to {host} ({path}).", host=printable(host),
                path=printable(there)) if there else ""))
            self.verdict.setProperty("role", "notice-ok")
        elif silent:
            whole = printable_text((message or "").strip())
            self.verdict.setText(tr("{host} does not answer: {message}", host=printable(host),
                                    message=" ".join(whole[-400:].split())),
                                 whole=tr("{host} does not answer: {message}", host=printable(host),
                                          message=whole[-20000:]))
            self.verdict.setProperty("role", "notice-error")
        elif too_old:
            self.verdict.setText(too_old, whole=too_old + "\n\n" + printable_text((message or "").strip())[-20000:])
            self.verdict.setProperty("role", "notice-error")
        elif isinstance(error, backend.NoAgent):  # (never sent: no launcher was asked)
            self.verdict.setText(str(error))
            self.verdict.setProperty("role", "notice-error")
        elif error is not None:  # (the check itself did not finish - in time, or it broke: no refusal of the options)
            said = tr("The launcher's check did not finish: {message}", message=" ".join(printable_text(
                str(error)).split())[-400:])
            self.verdict.setText(said, whole=said)
            self.verdict.setProperty("role", "notice-warn")
        elif self.offered_lacking(message, found):
            # What the launcher refused is what a start offers to make (a --mount's folder, a service's image of
            # sandbox-ai's own, an MCP server of a catalog): said as that - not as a refusal to read and solve
            # alone (user 2026-11-29: "the launcher refused instead of the plan offering it") -, the refusal whole
            # in its window, with Fix….
            whole = printable_text((message or "").strip())
            said = tr("Not there yet: {list}. Start asks and makes it (a double click: details and Fix…).",
                      list=" ".join(self.offered_lacking(message, found).split())[:400])
            self.verdict.setText(said, whole=said + "\n\n" + tr("The launcher refuses: {message}",
                                                                message=whole[-20000:]))
            self.verdict.setProperty("role", "notice-warn")
        else:
            # One line here (cut to the room it has); its lines whole in the tooltip and the window of the whole text.
            whole = printable_text((message or "").strip())
            said = " ".join(whole[-400:].split())
            self.verdict.setText(tr("The launcher refuses: {message}", message=said),
                                 whole=tr("The launcher refuses: {message}", message=whole[-20000:]))
            self.verdict.setProperty("role", "notice-error")
        self.offered_keys = B.secret_offers(message) if plan is None else []
        self.secret_state = getattr(self, "checking_state", None) if self.offered_keys else None
        if self.offered_keys:
            self.secret_button.setText(tr("Keep the key {name}…", name=self.offered_keys[0]))
            self.secret_button.setToolTip(safe_tooltip(tr(
                "The start needs the secret {name}, which is not kept yet: type its value into a password field and "
                "keep it (sandbox-ai secrets set {name}; the value goes on the command's standard input, is never "
                "shown or logged), then the board is checked again", name=self.offered_keys[0])))
        self.secret_button.setVisible(bool(self.offered_keys))
        self.unlock_state = getattr(self, "checking_state", None)
        self.unlock_button.show_for(message if plan is None and error is None else "")
        self.show_ways(B.refusal_ways(getattr(message, "fixes", ())) if plan is None and error is None else [])
        self.build_commands = B.build_offers(message) if plan is None else []
        self.build_button.setVisible(bool(self.build_commands))
        offered = BYPASS_OFFER.search(message or "") if plan is None else None
        self.bypass_target = offered.group(1) if offered else None
        self.bypass_state = getattr(self, "checking_state", None) if offered else None
        if offered:
            self.bypass_button.setText(tr("Reach {target} past Tor…", target=self.bypass_target))
        self.bypass_button.setVisible(bool(offered))
        self.verdict.style().unpolish(self.verdict)
        self.verdict.style().polish(self.verdict)
        self.launcher_ok = plan is not None
        self.findings_changed.emit()
        then, self.after_check = getattr(self, "after_check", None), None
        if then is not None:  # a Start that waited for this verdict (start: checked again first)
            then()

    def finding_clicked(self, item):
        node_id = item.data(Qt.ItemDataRole.UserRole)
        if node_id in self.items:
            # A finding about an option folded under "More options": the section opens and the keyboard goes to the
            # option's field once the part's properties are shown (focus_more).
            node = self.board.node(node_id)
            pointed = self.more_mentioned(node, item.text()) if node is not None else []
            if pointed:
                self.more_open[node.kind] = True
                self.more_focus = (node_id, pointed[0])
            self.scene.clearSelection()
            self.items[node_id].setSelected(True)
            self.view.centerOn(self.items[node_id])
            if pointed:
                self.inspect_timer.start()  # (also when the part was selected already)
                self.show_inspector()

    # -- the properties' "More options": the rows that seldom need to be set, folded --

    @staticmethod
    def more_options(kind, shown):
        """The options of a part of KIND (SHOWN: those with a row, in order) folded under "More options": those after
        MORE_AFTER's option of the kind; none when nothing follows it."""
        anchor = MORE_AFTER.get(kind)
        if anchor not in shown:
            return []
        return shown[shown.index(anchor) + 1:]

    def more_mentioned(self, node, text):
        """What under NODE's "More options" TEXT (a finding, the launcher's refusal) is about: its options named as
        such (--env) or by their labels; the Bridge's limits by their names."""
        text = str(text)
        if node.kind == "bridge":
            from . import bridges as BR
            return ["limits"] if any(tr(title) in text for _key, title, _default, _tip in BR.LIMITS) else []
        options = B._options(self.sai)
        keys = self.more_options(node.kind, [o for o in B.KINDS[node.kind].options if o in options])
        named = set(FLAG_MENTION.findall(text))
        return [key for key in keys if key in named or OL.label(key) in text]

    def begin_more(self, node, count):
        """The header of NODE's "More options" (the rows added until end_more fold under it): a disclosure that
        says how many of them are set (COUNT); open or folded as last chosen for the kind (folded at first), or
        open when an error is about one of them (once: folded again by the user, it stays so)."""
        kind = node.kind
        for problem in self.more_problems(node):
            if (kind, problem) not in self.more_auto and self.more_mentioned(node, problem):
                self.more_auto.add((kind, problem))
                self.more_open[kind] = True
        header = disclosure(MoreHeader())
        text = tr("More options") + (f" ({tr('{count} set', count=count)})" if count else "")
        header.setText(text)
        header.setAccessibleName(text)
        header.setAccessibleDescription(tr("Options that seldom need to be set; Enter or Space shows or folds them"))
        header.setToolTip(safe_tooltip(tr("Options that seldom need to be set: shown or folded away (kept for this "
                                          "kind of part while the app runs)")))
        header.setChecked(bool(self.more_open.get(kind)))
        header.toggled.connect(lambda on, k=kind: self.show_more(k, on))
        self.inspector.addRow(header)
        self.more_header = header
        self.more_section = {"start": self.inspector.rowCount(), "end": None, "own": set()}

    def more_problems(self, node):
        """The errors about NODE now: the board's, the launcher's problems and its refusal of this very board."""
        problems, _badges = getattr(self, "board_findings", ([], []))
        texts = [p.text for p in (*problems, *getattr(self, "launcher_found", []))
                 if p.node == node.id and p.level == "error"]
        refusal = getattr(self, "launcher_refusal", None)
        if refusal and refusal[0] and refusal[1] == self.board.state():
            texts.append(refusal[0])
        return texts

    def more_widgets(self):
        """The labels and fields of the rows under "More options"."""
        section, found = self.more_section, []
        end = section["end"] if section["end"] is not None else self.inspector.rowCount()
        for row in range(section["start"], end):
            for role in (QFormLayout.ItemRole.LabelRole, QFormLayout.ItemRole.FieldRole,
                         QFormLayout.ItemRole.SpanningRole):
                item = self.inspector.itemAt(row, role)
                if item is not None and item.widget() is not None:
                    found.append(item.widget())
        return found

    def end_more(self):
        """The rows under "More options" end here: shown or folded as its header says. (A row hidden by its own
        logic - a note shown only for some values - stays hidden when the section opens.)"""
        section = self.more_section
        if section is None or section["end"] is not None:
            return
        section["end"] = self.inspector.rowCount()
        section["own"] = {id(w) for w in self.more_widgets() if hidden_by_itself(w)}
        self.apply_more(self.more_header.isChecked())

    def apply_more(self, opened):
        section = self.more_section
        if section is None or section["end"] is None:
            return
        found = self.more_widgets()
        if not opened:  # (what is hidden while it is open is hidden by its own logic)
            section["own"] = {id(w) for w in found if hidden_by_itself(w)}
        for widget in found:
            if id(widget) not in section["own"]:
                widget.setVisible(bool(opened))

    def show_more(self, kind, opened):
        """The header was clicked (or Enter, Space): the rows shown or folded, kept for KIND."""
        self.more_open[kind] = bool(opened)
        self.apply_more(opened)

    def focus_more(self, node):
        """After a finding pointed into "More options" (finding_clicked): the keyboard in that option's field (the
        Bridge: its first limit), scrolled into view."""
        # (kept until the field has the keyboard: the inspector may be made anew once more meanwhile - the checks'
        # answer arriving - and the field asked for is then the new one's)
        target = self.more_focus
        if target is not None and (node is None or target[0] != node.id
                                   or time.monotonic() > getattr(self, "more_focus_until", float("inf"))):
            self.more_focus, self.more_focus_until = None, float("inf")  # another part shown, or long done: over
            return
        if target is None or self.more_section is None:
            return
        widget = self.option_fields.get(target[1])
        if isinstance(widget, LF.ListFields):
            widget.choose_kind(target[1])  # (the option the finding is about, chosen to be added to)
        if widget is None:
            fields = [w for w in self.more_widgets() if not isinstance(w, QLabel)]
            widget = fields[0] if fields else None
        if widget is None:
            return
        focusable = widget if widget.focusPolicy() != Qt.FocusPolicy.NoFocus else next(
            (w for w in widget.findChildren(QWidget) if w.focusPolicy() != Qt.FocusPolicy.NoFocus), widget)

        def focus(left=20):  # (once the rows just made are shown: a hidden field takes no focus)
            if self.more_focus != target:
                return  # another finding, or done
            if alive(widget) and alive(focusable) and widget.isVisible():
                self.inspector_scroll.ensureWidgetVisible(widget)
                focusable.setFocus(Qt.FocusReason.OtherFocusReason)
                # (kept a moment: an inspector made anew right after - the checks' answer - takes the keyboard there
                # again instead of where it was before the jump)
                if getattr(self, "more_focus_until", float("inf")) == float("inf"):
                    self.more_focus_until = time.monotonic() + MORE_FOCUS_KEPT
            elif left > 0 and alive(widget):
                widgets.single_shot(50, self, lambda: focus(left - 1))
            elif not alive(widget):
                return  # the inspector was made anew: its focus_more takes the target
            else:
                self.more_focus, self.more_focus_until = None, float("inf")
        widgets.single_shot(0, self, focus)

    # -- the inspector --

    def selection_changed(self):
        if self.restoring:
            return
        try:
            selected = self.scene.selectedItems()
        except RuntimeError:  # the scene is being destroyed: the app quits
            return
        nodes = [i for i in selected if isinstance(i, NodeItem)]
        inspected = nodes[0].node_id if len(nodes) == 1 else None
        if inspected != self.inspected:
            self.commit_lists()  # a list typed into a moment ago belongs to the part shown until now
            self.commit_list_fields()  # and so does a value typed into a list field and not added yet
            self.commit_field()  # and so does a field the keyboard is still in
        self.inspected = inspected
        self.inspect_timer.start()  # an open inspector follows the selection; a double click opens it
        if not selected:  # a click on the empty canvas: its docked panel folds
            self.fold_inspector()

    def show_inspector(self):
        """A part was selected or clicked: the inspector's panel is shown (closed), unfolded (folded) or raised
        (floating, where it was) - the keyboard stays on the canvas."""
        if self.inspector_request is not None:
            self.inspector_request()

    def veil_also(self):
        """What a dialog of the Board veils besides the page: its panels (in docks of the window), and the Expert view
        of the same start (other_view: the Board page's other view, start_link.StartLink)."""
        other = self.__dict__.get("other_view")
        return [self.parts_panel, self.side, self.findings_panel, *([other] if other is not None else [])]

    def fold_inspector(self):
        """Esc or a click on the empty canvas: the inspector's panel folds to its strip if it is docked and unfolded
        (a floating one stays as it is). True if it folded."""
        return bool(self.fold_request is not None and self.fold_request())

    def show_findings(self, shown):
        """The score's button: the score and the findings shown (SHOWN) or hidden; in the window, its panel."""
        if self.score_request is not None:
            self.score_request(shown)
        else:
            self.findings_panel.setVisible(shown)
            self.score_button.setChecked(shown)

    def clear_inspector(self):
        for field in self.inspector_holder.findChildren(LF.ListFields):
            field.release()  # (its going takes nothing typed: the rows made anew keep it, restore_focus)
        while self.inspector.rowCount():
            self.inspector.removeRow(0)

    def focus_memo(self):
        """Where the keyboard is in the inspector, to bring it back after the inspector is made again (a list field
        takes what was typed after a pause, and the change makes the rows anew): (row, role, index of the widget of
        its kind in that row's widget, the text as typed, the cursor, the field's option, whether the text was typed
        and not taken yet), or None when the keyboard is elsewhere."""
        focused = QApplication.focusWidget()
        if focused is None or not self.inspector_holder.isAncestorOf(focused):
            return None
        for row in range(self.inspector.rowCount()):
            for role in (QFormLayout.ItemRole.FieldRole, QFormLayout.ItemRole.SpanningRole,
                         QFormLayout.ItemRole.LabelRole):
                item = self.inspector.itemAt(row, role)
                holder = item.widget() if item is not None else None
                if holder is None or not (holder is focused or holder.isAncestorOf(focused)):
                    continue
                kind = type(focused)
                index = -1 if holder is focused else holder.findChildren(kind).index(focused)
                typed = False  # typed by the human and not taken yet (a line is taken when the field is left)
                if isinstance(focused, QPlainTextEdit):
                    text, cursor = focused.toPlainText(), focused.textCursor().position()
                elif isinstance(focused, QLineEdit):
                    text, cursor, typed = focused.text(), focused.cursorPosition(), self.typed_in(focused)
                elif isinstance(focused, QComboBox) and focused.isEditable() and focused.lineEdit() is not None:
                    # (a name field - a VPN profile, an image, a variant: the keyboard is the box's)
                    text, cursor = focused.currentText(), focused.lineEdit().cursorPosition()
                    typed = self.typed_in(focused.lineEdit())
                else:
                    text, cursor = None, None
                # (an option's field also by its option: a row that comes later, e.g. once the model servers are read,
                # moves the rows below it)
                option = next((key for key, field in self.option_fields.items()
                               if alive(field) and (field is focused or field.isAncestorOf(focused))), None)
                return row, role, kind, index, text, cursor, option, typed
        return None

    @staticmethod
    def typed_in(edit):
        """Whether the line EDIT of the inspector holds text the human typed that is not taken yet: edited, and not
        what the field showed when it was made (note_shown). A text taken with Enter is the model's again - the
        inspector is made anew with it -, and one typed and deleted again is no text typed: both follow the model
        (an Undo of that very value must show in the field the keyboard is in)."""
        shown = edit.property("inspected_text")
        return edit.isModified() and (not isinstance(shown, str) or edit.text() != shown)

    def note_shown(self):
        """Each line of the inspector remembers the text it was made with (typed_in compares with it)."""
        for edit in self.inspector_holder.findChildren(QLineEdit):
            edit.setProperty("inspected_text", edit.text())

    def restore_focus(self, memo):
        """The keyboard back in the field it was in (focus_memo), with the cursor where it was and the text as typed:
        when only the committed form differs (a list's last empty line, spaces at the ends), and when it was typed
        into a line and not taken yet. The inspector is made anew by every late answer too (a host's model servers,
        images, sessions and logins, a team's verdict - seconds after the part was opened on another host): what
        was being typed then was dropped, the cursor left in a field showing the old value."""
        if memo is None:
            return
        row, role, kind, index, text, cursor, option, typed = memo
        field = self.option_fields.get(option) if option else None
        if field is not None:  # the option's field wherever its row is now
            found = [] if isinstance(field, kind) else field.findChildren(kind)
            # (the index of its kind there: a list field's chip - after one was removed, the one in its place)
            widget = field if isinstance(field, kind) else (found[min(index, len(found) - 1)] if found and index > 0
                                                             else next(iter(found), None))
        else:
            if row >= self.inspector.rowCount():
                return
            item = self.inspector.itemAt(row, role)
            holder = item.widget() if item is not None else None
            if holder is None:
                return
            if index < 0:
                widget = holder if isinstance(holder, kind) else None
            else:
                found = holder.findChildren(kind)
                widget = found[index] if index < len(found) else None
        if widget is None or not widget.isEnabled():
            return
        if text is not None and isinstance(widget, QPlainTextEdit):
            if widget.toPlainText() != text and widget.toPlainText().split() == text.split():
                widget.blockSignals(True)
                widget.setPlainText(text)
                widget.blockSignals(False)
            moved = widget.textCursor()
            moved.setPosition(min(cursor, len(widget.toPlainText())))
            widget.setTextCursor(moved)
        elif text is not None and isinstance(widget, QLineEdit):
            if widget.text() != text and (typed or widget.text().strip() == text.strip()):
                widget.blockSignals(True)
                widget.setText(text)
                widget.blockSignals(False)
                widget.setModified(typed)  # (still typed, not taken: leaving the field takes it)
            widget.setCursorPosition(min(cursor, len(widget.text())))
        elif text is not None and isinstance(widget, QComboBox) and widget.isEditable() and \
                widget.lineEdit() is not None:
            if widget.currentText() != text and typed:
                widget.blockSignals(True)
                widget.setEditText(text)
                widget.blockSignals(False)
                widget.lineEdit().setModified(True)
            widget.lineEdit().setCursorPosition(min(cursor, len(widget.currentText())))

        def focus(left=20):
            # (a row just made is shown with the next round of events, and a hidden widget takes no keyboard: under
            # load the inspector made anew right after a finding's jump left the keyboard nowhere)
            elsewhere = QApplication.focusWidget()
            # (a field of the inspector just replaced may still hold the keyboard until it is deleted: hidden, it
            # is no "somewhere else")
            if not alive(widget) or (elsewhere is not None and elsewhere is not widget and elsewhere.isVisible()
                                     and not self.inspector_holder.isAncestorOf(elsewhere)):
                return  # (gone, or the keyboard went somewhere else meanwhile: left there)
            widget.setFocus(Qt.FocusReason.OtherFocusReason)  # (a widget not shown yet takes it once it is)
            if not widget.isVisible() and left > 0:
                widgets.single_shot(50, self, lambda: focus(left - 1))
        focus()

    def inspect(self, node):
        if node is not None and node.id == self.edit_node and not self.restoring:
            # The same part's properties made anew: a list typed a moment ago is taken first (it is taken 600 ms after
            # the typing stops; its field goes with the rows now). The change makes the inspector anew once more.
            self.commit_lists()
            node = self.board.node(node.id) or node
        memo = self.focus_memo() if node is not None and node.id == self.edit_node else None
        self.clear_inspector()
        self.more_header, self.more_section, self.option_fields = None, None, {}
        self.live_token = getattr(self, "live_token", 0) + 1  # a live row still being looked up is for another look
        if node is None:
            self.edit_node = None
            self.inspector_title.setText(tr("Double-click a part to change it"))
            self.inspector_icon.hide()
            self.inspector_help.set_tip("board.inspector")
            return
        if node.id != self.edit_node or self.undo is not getattr(self, "edit_stack", None):
            # another part's properties (or another project's board): what Cancel goes back to starts now
            self.edit_node, self.edit_index, self.edit_stack = node.id, self.undo.index(), self.undo
        try:
            self.inspect_rows(node)
            self.end_more()
        except Exception as exc:  # noqa: BLE001 - said in its place, with Remove: never an exception in the slot
            # A part whose settings the inspector cannot show (a draft or a file of another version, edited by hand):
            # the rows made so far were left standing under the part's title, and every later look raised again.
            import traceback
            applog.log("ERROR", "board", f"the properties of {printable(node.kind)} cannot be shown: "
                       f"{applog.error_text(exc)}\n" + applog.redact("".join(traceback.format_exception(exc))[-3000:]))
            self.clear_inspector()
            self.more_header, self.more_section, self.option_fields = None, None, {}
            self.inspector.addRow(plain_label(tr(
                "These properties cannot be shown: the part holds settings this app does not keep there ({error}). "
                "Remove the part (Undo brings it back) and add it anew; the log window has the details.",
                error=printable_text(f"{type(exc).__name__}: {exc}")[:200]), role="notice-error", selectable=True))
        self.edit_buttons(node)
        self.note_shown()
        self.restore_focus(memo)
        self.focus_more(node)
        widgets.fit_labels(self.inspector_holder)  # (a form gives a wrapped note its one line: as high as its text)
        if self.fit_request is not None:  # the window: the properties big enough for these rows (centred when opened)
            widgets.single_shot(0, self, lambda: self.fit_request is not None and self.fit_request())

    def edit_buttons(self, node):
        """OK (keep the changes made here), Cancel (back to the part as it was when its properties opened: those
        steps undone) and Remove (the part, at once: Undo brings it back)."""
        changed = self.undo.index() != self.edit_index
        box = QDialogButtonBox()
        ok = box.addButton(tr("OK"), QDialogButtonBox.ButtonRole.AcceptRole)
        cancel = box.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        ok.setToolTip(tr("Keep the changes and close the properties"))
        cancel.setToolTip(tr("Undo the changes made since the properties were opened"))
        cancel.setEnabled(changed)
        ok.clicked.connect(lambda _=False: self.edit_done(True))
        cancel.clicked.connect(lambda _=False: self.edit_done(False))
        row = QHBoxLayout()
        from . import guide
        if guide.questions(node.kind):  # bottom left, named as everyone knows it: the guide for this part
            helper = QPushButton(tr("Wizard"))
            helper.setToolTip(tr("The guide asks what matters for this part, one question at a time"))
            helper.clicked.connect(lambda _=False, node_id=node.id: self.guide_node(node_id))
            row.addWidget(helper)
        if not B.KINDS[node.kind].required:
            remove = QPushButton(tr("Remove"))
            remove.setToolTip(tr("Remove this part from the board (Undo brings it back)"))
            remove.clicked.connect(lambda _=False, node_id=node.id: self.remove_node(node_id))
            row.addWidget(remove)
        row.addStretch(1)
        row.addWidget(box)
        holder = QWidget()
        holder.setLayout(row)
        self.inspector.addRow(holder)
        self.edit_box = box

    def edit_done(self, keep):
        """OK (KEEP) or Cancel of the inspector: Cancel undoes what was changed since the part's properties opened;
        both close (fold) the properties."""
        if not keep and self.undo is getattr(self, "edit_stack", None) and self.undo.index() != self.edit_index:
            self.undo.setIndex(self.edit_index)
        self.edit_index = self.undo.index()
        focused = QApplication.focusWidget()
        if focused is not None and self.inspector_holder.isAncestorOf(focused):
            if focused.window() is not self.view.window():  # (the properties float: back to the app's window)
                self.view.window().activateWindow()
            self.view.setFocus(Qt.FocusReason.OtherFocusReason)  # (not left in a panel that folds or closes)
        if self.close_request is not None:
            self.close_request()
        else:
            self.fold_inspector()
        self.inspect_timer.start()

    def inspect_rows(self, node):
        self.inspector_title.setText(node.title())
        self.inspector_icon.setPixmap(board_icons.pixmap(node.kind, board_icons.SIZE, theme.colors()["title"],
                                                         self.inspector_icon.devicePixelRatioF()))
        self.inspector_icon.show()
        self.inspector_help.set_tip(f"kind.{node.kind}")
        node_id = node.id
        kind = node.kind
        if kind == "agent":
            agent = QComboBox()
            agent.setAccessibleName(tr("Agent"))
            fill_agent_combo(agent, self.sai, node.props.get("agent", "claude"))

            def agent_chosen(_index, combo=agent):
                chosen = combo_agent(combo)
                node_ = self.board.node(node_id)
                if chosen and node_ is not None and node_.props.get("agent") != chosen:
                    # (what only the agent before took goes along: one step of Undo)
                    self.change(tr("Change {name}", name=tr("Agent")), lambda: B.switch_agent(node_.props, chosen))
            agent.currentIndexChanged.connect(agent_chosen)
            self.inspector.addRow(tr("Agent"), agent)
            self.llm_server_row(node)
            self.use_case_row()
            self.prompt_rows(node)
            self.model_row(node)
            self.effort_row(node)
            self.thinking_row(node)
            self.agent_llm_rows()
            self.text_row(node, "arguments", tr("Agent arguments"), tr("e.g. --verbose"))
            self.intro_row(node)
        elif kind == "workspace":
            path = PathEdit(node.props.get("path", ""), host=self.host(), other_machine=True)
            path.fallback = lambda text: self.set_prop(node_id, "path", text.strip())
            path.changed.connect(path.fallback)
            self.inspector.addRow(tr("Folder"), path)
            started_ro = B.workspaces_read_only(self.board) or bool(node.props.get("readonly"))
            self.remote_note_row(node.props.get("path", ""), started_ro)
            readonly = QCheckBox(OL.shown(tr("every workspace read-only (--workspace-ro)")))
            readonly.setChecked(started_ro)
            readonly.toggled.connect(lambda on: self.set_readonly(on))
            self.disable_if_forbidden(readonly, "--workspace-ro")
            self.inspector.addRow("", readonly)
        elif kind == "mount":
            source = PathEdit(node.props.get("source", ""), host=self.host(), other_machine=True)
            source.fallback = lambda text: self.set_prop(node_id, "source", text.strip())
            source.changed.connect(source.fallback)
            self.inspector.addRow(tr("Host folder or file"), source)
            self.remote_note_row(node.props.get("source", ""), node.props.get("mode", "ro") != "rw")
            self.text_row(node, "dest", tr("In the sandbox"), "/mnt/data")
            mode = QComboBox()
            for text, key in ((tr("read-only"), "ro"), (tr("writable"), "rw")):
                mode.addItem(text, key)
            mode.setCurrentIndex(max(0, mode.findData(node.props.get("mode", "ro"))))
            mode.currentIndexChanged.connect(lambda _: self.set_prop(node_id, "mode", mode.currentData()))
            self.inspector.addRow(tr("Mode"), mode)
        elif kind == "mcp":
            name = self.mcp_chooser(node)
            self.inspector.addRow(tr("Server"), name)
            self.disable_if_forbidden(name, "--mcp")
            definition = node.props.get("definition")  # the project's own server
            if not isinstance(definition, dict) and self.host() != LOCAL:
                definition = None  # (another host's server: defined there, not in this machine's mcp.json)
            elif not isinstance(definition, dict):
                try:
                    definition = self.sai.mcp_definitions().get(node.props.get("name", ""))
                except Exception as _exc:  # noqa: BLE001 - an MCP file that does not load: said in the row
                    applog.swallowed("board_view", "BoardPage.inspect_rows: an MCP file that does not load: sai…", _exc)
                    definition = None
            for label, value in B.mcp_summary(definition):
                self.inspector.addRow(label, plain_label(value))
            self.mcp_limit_rows(node, definition)
            if node.props.get("name") and not node.props.get("project"):
                self.live_rows(node)  # (a run of this project: its instance of the server with these limits now)
        elif kind == "proxy":
            enabled = QCheckBox(OL.shown(tr("on (every connection passes it; off: --no-proxy)")))
            enabled.setChecked(node.props.get("enabled", True) is not False)
            enabled.toggled.connect(lambda on: self.set_prop(node_id, "enabled", bool(on)))
            if None in self.forbidden.get("--no-proxy", set()):
                enabled.setChecked(True)
                enabled.setEnabled(False)
                enabled.setToolTip(tr("The administrator's policy forbids --no-proxy"))
            self.inspector.addRow(tr("Connection proxy"), enabled)
            rules = RulesEdit(node.props.get("--allow-http", []))
            rules.changed.connect(lambda values: self.set_prop(node_id, "--allow-http", values))
            self.inspector.addRow(OL.shown(tr("Requests per host (--allow-http)")), rules)
        elif kind == "service":
            self.service_rows(node)
        elif kind == "bridge":
            self.bridge_rows(node)
        elif kind == "team":
            self.team_rows(node)
        elif kind in ("companion", "helper"):
            self.agent_part_choice(node)
        elif kind == "ssh":
            self.ssh_key_rows(node)
        elif kind == "kits":
            self.kit_rows(node)
        elif kind == "home":
            self.login_rows(node)
        elif kind == "other":
            self.other_rows(node)
        elif kind == "approvals" and isinstance(node.props.get("rules"), dict):
            rules = QPlainTextEdit(json.dumps(node.props["rules"], indent=1))
            rules.setReadOnly(True)
            rules.setFont(MONO)
            rules.setMaximumHeight(180)
            rules.setToolTip(tr("The project's ruleset, written into .sandbox-ai.json (key rules)"))
            self.inspector.addRow(tr("Project rules"), rules)
        options = B._options(self.sai)
        shown = [option for option in B.KINDS[kind].options
                 # (--no-intro, --intro: the Agent part's check box "Tell the agent what its sandbox has", intro_row)
                 if option not in ("--allow-http", "--no-llm-profile", "--use-case", "--no-intro", "--intro",
                                   "--instructions", "--prompt")
                 and option in options
                 # (the part HOME and login: its "Login from" sets these, login_rows)
                 and not (kind == "home" and option in ("--no-auth", "--auth-file", "--auth-from-session"))
                 # (--no-llm-profile: the model profile's own switch, llm_profile_rows; --use-case: its choice)
                 and not (option == "--kit" and kind == "kits" and self.kit_inventory)]  # (kits: by name above)
        tail = self.more_options(kind, shown)
        title, grouped = LIST_GROUPS.get(kind, ("", ()))
        grouped = [option for option in shown if option in grouped]
        for option in shown:
            if tail and option == tail[0]:  # what follows seldom needs to be set: folded under "More options"
                self.begin_more(node, sum(B.prop_set(node.props.get(o)) for o in tail))
            if option in grouped:  # the part's list options: one field where the first of them was
                if option == grouped[0]:
                    self.list_fields_row(node, title, grouped, options)
                continue
            self.option_row(node, options[option])
            if option == "--ask":
                self.ask_note()
        self.end_more()
        if kind == "devices" and isinstance(self.option_fields.get("--device"), LF.ListFields):
            again = QPushButton(tr("Detect devices again"))
            again.setAutoDefault(False)
            again.setToolTip(safe_tooltip(tr("Read the devices of this computer again (a device plugged in since)")
                                          if DP.here(self.host()) else
                                          tr("Read the devices of {host} again (a device plugged in since)",
                                             host=DP.host_name(self.host()))))
            again.clicked.connect(lambda _=False: self.refresh_devices())
            self.inspector.addRow("", again)
        if kind == "toolchains":
            self.toolchain_needs_row()
        if kind == "network":
            self.reach_row()
        if kind in ("devices", "limits"):
            self.live_rows(node)
        if kind in ("agent", "companion", "helper", "team"):
            self.live_agent_rows(node)  # (what the start that runs the project has of it now)
        if kind == "engine":
            self.engine_rows(node)
        if kind == "artex":  # (its console: opened by the app - on another host through a tunnel the app holds)
            console = QPushButton(tr("Open the console"))
            console.setObjectName("artex_console_button")
            console.setToolTip(tr("ARTEX's console of the board's running start in your browser, with its user and "
                                  "password"))
            console.clicked.connect(lambda _=False: self.open_artex_console())
            self.inspector.addRow("", console)
        if kind == "llm":
            self.use_case_row()
            self.llm_profile_rows(node)
            self.llm_param_rows(node)
        self.live_parts_rows(node)  # (the running start of the project: what of this part its sandbox has now)

    def open_artex_console(self, opener=None):
        """ARTEX's console of the board's running start (its workspace's, on the board's host) in the browser, its
        user and password shown (artex_open); a board whose start does not run is said so."""
        from . import artex_open
        from .board_view import remote_run_for
        from .widgets import background, warn
        path, host, sai = self.live_parts_path(), self.host(), self.sai

        def find():
            if not path:
                return None
            return sai.run_for(path) if host == LOCAL else remote_run_for(sai.host_instances(host), path)

        def found(start, error):
            if error is None and start:
                artex_open.open_console(self, sai, host, start, opener)
                return
            warn(self, tr("ARTEX's console"), printable_text(error) if error is not None else
                 tr("The board's start does not run: its console is there only while it runs."))
        background(find, owner=self, timeout=60, what="the board's running start (ARTEX's console)", done=found)

    # -- the part HOME and login: where the start's login comes from --

    SESSION_LOGINS_EVERY = 30  # seconds between two reads of a host's sessions' logins

    def session_logins_known(self):
        """The logins of the board's host's sessions as last read, or None (not read yet); reads them when the board
        takes a login from a session."""
        host = self.host()
        home = self.board.first("home")
        if home is not None and B.login_choice(home.props) == "session":
            self.load_session_logins(host)
        return self.session_login_data.get(host)

    def load_session_logins(self, host, now=False):
        """HOST's sessions' logins (`sandbox-ai login --status --sessions --json` there), in the background; not again
        while a read runs or one ended less than SESSION_LOGINS_EVERY seconds ago (unless NOW)."""
        last = self.session_login_when.get(host)
        if host in self.session_login_asking or (not now and last is not None and
                                                 time.monotonic() - last < self.SESSION_LOGINS_EVERY):
            return
        self.session_login_asking.add(host)
        self.session_login_when[host] = time.monotonic()
        background(lambda: self.sai.session_logins(host), owner=self, timeout=150,
                   done=lambda result, error: self.session_logins_read(host, result, error))

    def session_logins_read(self, host, result, error):
        self.session_login_asking.discard(host)
        if not alive(self):
            return
        if error is not None:
            applog.log("INFO", "board_view", f"the logins of the sessions of {printable(host)} were not read: "
                                             f"{printable_text(str(error))[:300]}")
            return
        before = self.session_login_data.get(host)
        self.session_login_data[host] = result
        if host != self.host() or before == result:
            return
        if self.inspected in self.items and self.board.node(self.inspected).kind == "home":
            self.inspect_timer.start()  # "Login from" offers them now
        home = self.board.first("home")
        if home is not None and B.login_choice(home.props) == "session":
            self.refresh()  # its checks know them now

    def central_login(self, agent):
        """True: a central login of AGENT is stored on the board's host; False: none; None: not known yet."""
        data = self.session_login_data.get(self.host())
        if not isinstance(data, dict) or not isinstance(data.get("central"), dict):
            return None
        return isinstance(data["central"].get(agent), dict)

    def login_sessions(self, agent):
        """[row] of the board's host's sessions with a usable login of AGENT (login --status --sessions)."""
        data = self.session_login_data.get(self.host())
        rows = data.get("sessions") if isinstance(data, dict) else None
        return [row for row in rows or [] if isinstance(row, dict) and row.get("agent") == agent and row.get("login")]

    def login_rows(self, node):
        """"Login from" of the part HOME and login: the central login (the default when one is stored), this
        computer's, a session's (with the session to choose, the rotating-token warning and Import as central login
        instead), a login file, none."""
        from .session_logins_view import account_text
        node_id = node.id
        self.load_session_logins(self.host())
        agent = self.board.first("agent").props.get("agent", "claude") if self.board.first("agent") else "claude"
        central = self.central_login(agent)
        choice = B.login_choice(node.props, central)
        combo = QComboBox()
        combo.setAccessibleName(tr("Login from"))
        for key, title in B.LOGIN_CHOICES:
            combo.addItem(tr(title), key)
        # (nothing stored: the automatic choice is this computer's own; choosing the central one offers Log in…
        # on the Credentials page, on the board's host - an agent without a login of its own has none to keep)
        offer_central = central is False and agent not in self.sai.no_login_agents()
        if central is False and not offer_central:
            widgets.set_row_enabled(combo, combo.findData("central"), False)
        if offer_central:
            widgets.set_row_tip(combo, combo.findData("central"), tr(
                "No central {agent} login is stored on this host yet: choosing it offers Log in…", agent=agent))
        elif central is True:  # a stored one is what the automatic choice takes: chosen, forgetting it is offered
            widgets.set_row_tip(combo, combo.findData("host"), tr(
                "A central {agent} login is stored: sandboxes get it instead of this computer's own; choosing this "
                "offers to forget it", agent=agent))
        takes = tuple(self.sai.login_agents())
        if agent not in takes:  # (the launcher refuses a login from a session for it: not offered)
            widgets.set_row_enabled(combo, combo.findData("session"), False)
            widgets.set_row_tip(combo, combo.findData("session"), tr(
                "{agent} has no login sandbox-ai takes from a session (only {takes})", agent=agent,
                takes=", ".join(takes)))
        if agent != "claude":  # (the setup token is Claude Code's: claude setup-token)
            widgets.set_row_enabled(combo, combo.findData("token"), False)
            widgets.set_row_tip(combo, combo.findData("token"), tr(
                "The setup token is Claude Code's (claude setup-token), not {agent}'s", agent=agent))
        combo.setCurrentIndex(max(0, combo.findData(choice)))

        def chosen(_index):
            key = combo.currentData()
            node_ = self.board.node(node_id)
            if node_ is None or key == B.login_choice(node_.props, central):
                return
            if key == "central" and offer_central:
                from . import go_to
                combo.blockSignals(True)
                combo.setCurrentIndex(max(0, combo.findData(B.login_choice(node_.props, central))))
                combo.blockSignals(False)
                host = self.host()
                text = tr("No central {agent} login is stored on this computer yet: Log in… keeps one for every "
                          "sandbox here.", agent=agent) if host == LOCAL else \
                    tr("No central {agent} login is stored on {host} yet: Log in… keeps one for every sandbox there.",
                       agent=agent, host=printable(host))
                go_to.said(self, tr("Login from"), text,
                           tr("Log in…"), "credentials", "login", host=host, tab="logins", args=(False, agent),
                           warning=False)
                return
            if key == "host" and central is True:  # (dead-end round R16: greyed, the command to type its tip)
                combo.blockSignals(True)
                combo.setCurrentIndex(max(0, combo.findData(B.login_choice(node_.props, central))))
                combo.blockSignals(False)
                self.forget_central_login(node_id, agent)
                return
            if key == "token":  # (none kept on the board's host: asked for and kept first - session_login_switch)
                combo.blockSignals(True)
                combo.setCurrentIndex(max(0, combo.findData(B.login_choice(node_.props, central))))
                combo.blockSignals(False)
                self.choose_setup_token(node_id)
                return
            value = None
            if key == "session":
                offered = self.login_sessions(agent)
                value = offered[0].get("name") if offered else None
            self.change(tr("Change {name}", name=tr("Login from")), lambda: B.set_login_choice(node_.props, key, value))
            self.inspect_timer.start()
        combo.currentIndexChanged.connect(chosen)
        self.inspector.addRow(tr("Login from"), combo)
        self.login_combo = combo
        if agent in self.sai.no_login_agents():  # (nothing to take in: its model comes from a server or a key)
            self.inspector.addRow(plain_label(tr(
                "{agent} has no login of its own: give it a model with an LLM server (Model beside the agent) or an "
                "API key (--api-key HOST=NAME on the agent part).", agent=agent), role="secondary"))
        if choice == "file":
            path = PathEdit(node.props.get("--auth-file", ""), host=self.host(), other_machine=True)
            path.fallback = lambda text: self.change(tr("Change {name}", name=tr("Login file")), lambda: B.set_login_choice(
                self.board.node(node_id).props, "file", text.strip()))
            path.changed.connect(path.fallback)
            self.inspector.addRow(tr("Login file"), path)
        if choice != "session":
            return
        sessions = QComboBox()
        sessions.setAccessibleName(tr("Session"))
        current = str(node.props.get("--auth-from-session") or "")
        offered = self.login_sessions(agent)
        for row in offered:
            account = account_text(row.get("info") or {})
            sessions.addItem(printable(f"{row.get('name')} - {account or row.get('info', {}).get('fingerprint', '')} "
                                       f"({row.get('state')})"), row.get("name"))
        if current and sessions.findData(current) < 0:
            sessions.addItem(printable(current), current)  # (named on the board; the checks say what is wrong with it)
        sessions.setCurrentIndex(max(0, sessions.findData(current)))
        if not offered and not current:
            sessions.addItem(tr("No session of {agent} with a login on this host", agent=agent), "")
            sessions.setEnabled(False)

        def session_chosen(_index):
            name = sessions.currentData()
            node_ = self.board.node(node_id)
            if node_ is not None and name and node_.props.get("--auth-from-session") != name:
                self.change(tr("Change {name}", name=tr("Session")),
                            lambda: B.set_login_choice(node_.props, "session", name))
        sessions.currentIndexChanged.connect(session_chosen)
        self.inspector.addRow(tr("Session"), sessions)
        warning = plain_label(tr(B.ROTATING_WARNING, name=printable(current or "?")), role="notice-warn")
        self.inspector.addRow("", warning)
        instead = QPushButton(tr("Import as central login instead"))
        instead.setToolTip(safe_tooltip(tr("Make the session's login the central login of {agent} (asked first), and "
                                           "take the central login for this start", agent=agent)))
        row = next((r for r in offered if r.get("name") == current), None)
        set_enabled(instead, row is not None, None if row is not None else tr("Choose a session with a login first."))
        instead.clicked.connect(lambda _=False: self.import_instead(node_id, row))
        self.inspector.addRow("", instead)
        self.import_instead_button = instead

    def forget_central_login(self, node_id, agent):
        """Login from › This computer's login while a central AGENT login is stored on the board's host (it would win):
        asked once, forgotten there (`sandbox-ai login AGENT --logout`, as the Credentials page's Log out), the logins
        read again - then the start takes that computer's own."""
        host = self.host()
        text = tr("A central {agent} login is stored on {host}: sandboxes get it instead of that computer's own. "
                  "Forget it? Every {agent} sandbox started there from now on uses the computer's own login.",
                  agent=agent, host=printable(host)) if host != LOCAL else \
            tr("A central {agent} login is stored on this computer: sandboxes get it instead of its own. Forget it? "
               "Every {agent} sandbox started here from now on uses this computer's own login.", agent=agent)
        if not ask_first(self, "login-logout", tr("Log out"), text, tr("Log out")):
            return False

        def done(result, error):
            if not alive(self):
                return
            status, out, err = result if error is None and isinstance(result, tuple) else (1, "", str(error or ""))
            if status != 0:
                warn(self, tr("Log out"), on_host(host, tr("Not forgotten: {error}", error=printable_text(
                    (err or out or "").strip()[-500:]) or tr("exit status {status}", status=status))))
                return
            node_ = self.board.node(node_id)
            if node_ is not None and B.login_choice(node_.props, False) != "host":
                self.change(tr("Change {name}", name=tr("Login from")), lambda: B.set_login_choice(node_.props, "host"))
            self.load_session_logins(host, now=True)
            self.inspect_timer.start()
        background(lambda: self.sai.host_run(host, "login", agent, "--logout", timeout=90), owner=self, work=True,
                   timeout=120, done=done)
        return True

    def choose_setup_token(self, node_id):
        """Login from › Claude setup token: the start takes the central setup token of the board's host
        (--auth-setup-token) - kept there first when none is (asked for; the token on standard input)."""
        from . import session_login_switch as S
        host = self.host()
        data = (getattr(self, "session_login_data", None) or {}).get(host)
        kept = data.get("claude_setup_token") if isinstance(data, dict) else S.UNKNOWN

        def use(_fingerprint=None):
            node_ = self.board.node(node_id)
            if node_ is None or not alive(self):
                return
            self.change(tr("Change {name}", name=tr("Login from")), lambda: B.set_login_choice(node_.props, "token"))
            self.load_session_logins(host, now=True)
            self.inspect_timer.start()
        if isinstance(kept, dict) and kept.get("fingerprint"):
            use()
        else:
            S.ensure_token(self, self.sai, host, use, known=kept is not S.UNKNOWN)

    def import_instead(self, node_id, row):
        """Import as central login instead: ROW's login (a session's, login --status --sessions) imported as the
        central login on the board's host - asked first, naming the account and what it replaces - then this start
        takes the central login."""
        from .session_logins_view import account_text
        if not isinstance(row, dict):
            return False
        host, agent, name = self.host(), row.get("agent"), row.get("name")
        info = row.get("info") if isinstance(row.get("info"), dict) else {}
        data = self.session_login_data.get(host) or {}
        stored = (data.get("central") or {}).get(agent) if isinstance(data.get("central"), dict) else None
        account = account_text(info) or printable(str(info.get("fingerprint") or ""))
        where = "" if host == LOCAL else " " + tr("on {host}", host=printable(host))
        text = tr("Make the {agent} login of {name} ({account}) the central login{where}? It replaces the central login "
                  "({old}) for every {agent} sandbox started from now on.", agent=agent, name=printable(str(name)),
                  account=account, where=where, old=account_text(stored) or printable(str(stored.get("fingerprint"))))            if isinstance(stored, dict) and stored.get("fingerprint") != info.get("fingerprint") else \
            tr("Make the {agent} login of {name} ({account}) the central login{where}? Every {agent} sandbox started "
               "from now on uses it.", agent=agent, name=printable(str(name)), account=account, where=where)
        if not ask_first(self, "login-import", tr("Import as central login"), text, tr("Import")):
            return False
        fingerprint = info.get("fingerprint")
        replace = isinstance(stored, dict) and stored.get("fingerprint") != fingerprint
        background(lambda: self.sai.import_session_login(host, agent, name, fingerprint, replace), owner=self,
                   work=True, timeout=240, done=lambda result, error: self.imported_instead(node_id, host, result, error))
        return True

    def imported_instead(self, node_id, host, result, error):
        if not alive(self):
            return
        if error is not None:
            warn(self, tr("Import as central login"), tr("Not imported: {error}", error=printable_text(error)[:500]))
            return
        node = self.board.node(node_id)
        if node is not None:
            self.change(tr("Change {name}", name=tr("Login from")), lambda: B.set_login_choice(node.props, "central"))
        self.load_session_logins(host, now=True)
        self.inspect_timer.start()

    def use_session_login(self, host, agent, name):
        """The Credentials page's Use for a new start…: this board on HOST, its agent AGENT, its part HOME and login
        taking the login of the session NAME (one step of Undo); that part's properties shown. False when HOST is not
        one of the board's hosts."""
        if not self.choose_host_by_hand(host or LOCAL):
            inform(self, tr("Use for a new start"), tr("{host} is not among the Board's hosts.", host=printable(host)))
            return False

        def update():
            agent_node = self.board.first("agent")
            if agent_node is not None and agent_node.props.get("agent") != agent:
                B.switch_agent(agent_node.props, agent)
            home = self.board.first("home") or self.board.add("home")
            B.set_login_choice(home.props, "session", name)
        self.change(tr("Login from a session"), update)
        self.load_session_logins(host or LOCAL, now=True)
        home = self.board.first("home")
        if home is not None:
            self.show_properties(home.id)
        return True

    # -- the Bridge part: a session bridge made once the board's start runs --

    def set_running(self, instances):
        """The Sessions page's look ({key: Instance} of this machine): the sessions a Bridge part may join."""
        from .bridges_view import candidates
        self.running_sessions = candidates(instances.values() if isinstance(instances, dict) else instances)
        self.active_seen(instances)  # (an active board whose session ended says so)

    HOST_SESSIONS_EVERY = 30  # seconds between two reads of the hosts' running sessions for the Bridge part

    def load_host_sessions(self, now=False):
        """The sessions that run on the user's hosts, in the background (`sandbox-ai hosts`, then each host apart:
        one that does not answer holds up none of the others); the Bridge part offers them once they answer."""
        if self.host_sessions_asking or not hasattr(self.sai, "host_instances") or (
                not now and self.host_sessions_read is not None and
                time.monotonic() - self.host_sessions_read < self.HOST_SESSIONS_EVERY):
            return
        self.host_sessions_read = time.monotonic()
        self.host_sessions_asking.add("")  # (the hosts' names are read first)
        background(self.sai.remote_hosts, timeout=30, owner=self,
                   done=lambda hosts, error: self.hosts_for_bridge(hosts, error))

    def hosts_for_bridge(self, hosts, error):
        from .bridges_view import REMOTE_WAIT
        from . import bridges as BR
        self.host_sessions_asking.discard("")
        if error is not None:
            self.host_session_problems = {"sandbox-ai hosts": printable_text(error)[:200]}
            return
        names = [h for h in hosts or () if isinstance(h, str) and BR.HOST.fullmatch(h) and h != LOCAL]
        self.host_sessions = {host: entries for host, entries in self.host_sessions.items() if host in names}
        for host in names:
            self.host_sessions_asking.add(host)
            background(self.sai.host_instances, host, REMOTE_WAIT, owner=self, timeout=REMOTE_WAIT + 15,
                       done=lambda found, failed, h=host: self.host_sessions_listed(h, found, failed))

    def host_sessions_listed(self, host, found, error):
        """HOST's running sessions (or why it did not answer): the Bridge part shown again, unless its field for the
        other session is being typed in."""
        from .bridges_view import candidates
        self.host_sessions_asking.discard(host)
        if error is not None:
            self.host_session_problems[host] = printable_text(error)[:200]
        else:
            self.host_session_problems.pop(host, None)
            self.host_sessions[host] = candidates([i for i in found or () if getattr(i, "host", None) == host],
                                                  remote=True)
        field = self.peer_field
        typing = field is not None and alive(field) and field.hasFocus()
        if not typing and self.inspected in self.items and self.board.node(self.inspected).kind == "bridge":
            self.inspect_timer.start()

    def bridge_rows(self, node):
        """The Bridge part's properties: the other session (one that runs here or on one of your hosts, grouped by
        host and named as the board's host sees it; or a name typed for one to come), which way, what A may do to B
        (paths relative to B's workspace), the observer's actions, both directions, until, the ask mode and the
        limits."""
        from . import bridges as BR
        node_id, props = node.id, node.props
        self.load_host_sessions()
        peer = QComboBox()
        peer.setEditable(True)
        peer.setAccessibleName(tr("Other session"))
        board_host = self.host()
        for host, entries in BR.peer_groups(self.running_sessions, self.host_sessions, board_host):
            title = tr("This machine") if host is None else printable(host)
            if host == (None if board_host == LOCAL else board_host):
                title += " " + tr("(the board's host)")
            peer.addItem(title)
            widgets.set_row_enabled(peer, peer.count() - 1, False)  # (a heading, not a choice)
            running, _stopped, _others = widgets.session_order(  # (the sessions that run, A-Z within their host)
                [(f"  {printable(value)} ({printable(entry.get('agent') or '?')})", value, True, value)
                 for value, entry in entries])
            for title, value, *_ in running:
                peer.addItem(title, value)
        asking = sorted(h for h in self.host_sessions_asking if h)
        problems = sorted(self.host_session_problems.items())
        peer.setEditText(str(props.get("peer") or ""))
        peer.setToolTip(tr("A running agent session: NAME on the board's host, local:NAME of this machine, HOST:NAME of "
                           "another of your hosts (or the name of one you will start before this board's start runs)"))
        peer.lineEdit().editingFinished.connect(lambda: self.set_prop(node_id, "peer", peer.currentText().strip()))
        peer.activated.connect(lambda index: self.set_prop(node_id, "peer", str(
            peer.itemData(index) if peer.itemData(index) else peer.currentText()).strip()))
        self.peer_field = peer.lineEdit()
        self.inspector.addRow(tr("Other session"), peer)
        if asking or problems:
            lines = ([tr("Asking your hosts for their running sessions: {hosts}…", hosts=", ".join(
                printable(h) for h in asking))] if asking else []) + [
                tr("{host}: no answer", host=printable(host)) + said_fix.bracketed(problem) for host, problem in problems]
            self.inspector.addRow(plain_label("\n".join(lines), role="secondary"))
        start = "board-start" if board_host == LOCAL else f"{board_host}:board-start"
        other = BR.on_host(str(props.get("peer") or ""), board_host)
        where = BR.placement_note(start, other) if other else None
        if where:
            self.inspector.addRow(plain_label(where, role="secondary"))
        direction = QComboBox()
        direction.setAccessibleName(tr("Direction"))
        for key, text in B.BRIDGE_DIRECTIONS:
            direction.addItem(tr(text), key)
        direction.setCurrentIndex(max(0, direction.findData(props.get("direction", "out"))))
        direction.currentIndexChanged.connect(lambda _=0: self.set_prop(node_id, "direction", direction.currentData()))
        self.inspector.addRow(tr("Direction"), direction)
        for key, text in (("message", tr("Send messages (message)")),
                          ("ask", tr("Ask questions and wait for the answer (ask)")),
                          ("watch", tr("Observe B (watch)")),
                          ("both", tr("Both directions (B may do the same to A)"))):
            box = QCheckBox(text)
            box.setChecked(bool(props.get(key)))
            box.toggled.connect(lambda on, k=key: self.set_prop(node_id, k, bool(on)))
            self.inspector.addRow("", box)
        # The files it may read and write: one field of the two kinds (list_fields), a path each.
        where = tr("one path per line, relative to its workspace (. for all of it)")
        files = LF.ListFields([LF.ListKind(key, label, tip=where, placeholder="src")
                               for key, label in (("read", tr("Read files (files:ro)")),
                                                  ("write", tr("Write files (files:rw)")))],
                              {key: props.get(key) if isinstance(props.get(key), list) else []
                               for key in ("read", "write")}, name=tr("Files"))
        if self.list_kinds.get("bridge"):
            files.choose_kind(self.list_kinds["bridge"])
        files.kind_chosen.connect(lambda key: self.list_kinds.__setitem__("bridge", key))
        files.changed.connect(lambda key, values: self.set_prop(node_id, key, values))
        self.inspector.addRow(tr("Files"), files)
        self.option_fields["bridge:files"] = files  # (where the keyboard was, when the rows are made anew)
        chosen = props.get("actions") if isinstance(props.get("actions"), list) else list(BR.DEFAULT_ACTIONS)
        actions = []
        for key, text in (("alert", tr("Alert you")), ("hint", tr("Give B a hint")), ("net-cut", tr("Cut B's network")),
                          ("pause", tr("Pause B"))):
            box = QCheckBox(text)
            box.setChecked(key in chosen)
            box.setEnabled(bool(props.get("watch")))
            actions.append((key, box))
        for key, box in actions:
            box.toggled.connect(lambda _on: self.set_prop(node_id, "actions", [k for k, b in actions if b.isChecked()]))
        self.inspector.addRow(tr("The observer may"), flow(*(box for _, box in actions)))
        self.text_row(node, "until", tr("Until"), tr("30m, 2h, 1d, HH:MM or an ISO time; empty: until either session "
                                                     "ends"))
        ask = QComboBox()
        ask.setAccessibleName(tr("Ask you about"))
        for key, text in BR.ASK_MODES:
            ask.addItem(tr(text), key)
        ask.setCurrentIndex(max(0, ask.findData(props.get("ask_mode", "first"))))
        ask.currentIndexChanged.connect(lambda _=0: self.set_prop(node_id, "ask_mode", ask.currentData()))
        self.inspector.addRow(tr("Ask you about"), ask)
        limits = dict(props.get("limits")) if isinstance(props.get("limits"), dict) else {}
        # The limits seldom need to be set (each has its default): folded under "More options".
        self.begin_more(node, sum(bool(str(limits.get(key, "") or "").strip()) for key, *_ in BR.LIMITS))
        for key, title, default, tip in BR.LIMITS:
            edit = QLineEdit(str(limits.get(key, "") or ""))
            edit.setPlaceholderText(tr("default: {value}", value=default))
            edit.setToolTip(tr(tip))

            def commit(_=None, k=key, e=edit):
                current = dict(node.props.get("limits")) if isinstance(node.props.get("limits"), dict) else {}
                if e.text().strip():
                    current[k] = e.text().strip()
                else:
                    current.pop(k, None)
                self.set_prop(node_id, "limits", current)
            edit.editingFinished.connect(commit)
            self.inspector.addRow(tr(title), edit)
        self.end_more()
        self.inspector.addRow(explanation(tr("Made once the board's start and the other session run (here or on "
                                             "their hosts), after you confirm what the launcher warns about; not "
                                             "written into the project file.")))

    # -- the Team part: the board's sandbox once per agent (sandbox-ai team) --

    def team_rows(self, node):
        """The Team part's properties: its name, lead and members (sandbox-ai's team agents), the shared project
        folder (the board's), each member's role and its own model, LLM server and security mode, the OpenVPN
        confirmation; then team start's verdict on the board's host and the team's board as it is there (read-only:
        members, tasks and answers) with Refresh and the way to the Teams page."""
        node_id, props = node.id, node.props
        members = B.team_members(props)
        from .team_page import NAME_EXAMPLE
        name = QLineEdit(str(props.get("name") or ""))
        name.setPlaceholderText(NAME_EXAMPLE)
        name.setAccessibleName(tr("Team name"))
        name.setToolTip(tr("1-20 of a-z, 0-9, '_' and '-'; its members are the sessions NAME-AGENT"))
        name.editingFinished.connect(lambda: self.set_prop(node_id, "name", name.text().strip()))
        self.inspector.addRow(tr("Name"), name)
        lead = QComboBox()
        lead.setAccessibleName(tr("Lead"))
        for agent in backend.TEAM_AGENTS:
            lead.addItem(agent, agent)
        lead.setCurrentIndex(max(0, lead.findData(members[0] if members else "claude")))
        lead.setToolTip(tr("The lead talks to you and hands the others tasks on the team's task board"))
        lead.currentIndexChanged.connect(lambda _=0: self.set_team_lead(node_id, lead.currentData()))
        self.inspector.addRow(tr("Lead"), lead)
        boxes = []
        for agent in backend.TEAM_AGENTS:
            box = QCheckBox(agent)
            box.setChecked(agent in members)
            box.setEnabled(agent != (members[0] if members else None))
            boxes.append((agent, box))
        for _agent, box in boxes:
            box.toggled.connect(lambda _on=False: self.set_prop(node_id, "members",
                                                                [a for a, b in boxes if b.isChecked()]))
        self.inspector.addRow(tr("Members"), flow(*(box for _, box in boxes)))
        values = B.team_values(self.sai, self.board, local=self.host() == LOCAL,
                               rules_there=self.rules_there()) or {}
        where = values.get("workspace") or tr("(none yet: connect a project folder to the agent)")
        self.inspector.addRow(tr("Shared workspace"), plain_label(printable(where), selectable=True))
        modes = getattr(B._options(self.sai).get("--mode"), "choices", None) or ()
        for agent in members:
            heading = plain_label(tr("{agent} (leads)", agent=agent) if agent == members[0] else agent,
                                  role="secondary", word_wrap=False)
            self.inspector.addRow(heading)
            for key, label, placeholder in (
                    ("roles", tr("Role"), tr("e.g. reviews every change; writes the tests first")),
                    ("models", tr("Model"), tr("the team's (the board's)")),
                    ("llms", tr("LLM server"), tr("the team's: SERVER[:MODEL] of sandbox-ai llm"))):
                edit = QLineEdit(str((props.get(key) or {}).get(agent) or "")
                                 if isinstance(props.get(key), dict) else "")
                edit.setPlaceholderText(placeholder)
                edit.setAccessibleName(tr("{what} of {agent}", what=label, agent=agent))
                edit.editingFinished.connect(lambda k=key, a=agent, e=edit: self.set_member_value(
                    node_id, k, a, e.text().strip()))
                self.inspector.addRow(label, edit)
            mode = QComboBox()
            mode.setAccessibleName(tr("{what} of {agent}", what=tr("Mode"), agent=agent))
            mode.addItem(tr("(the team's)"), "")
            from .security_mode import mode_label, mode_tip  # (each mode by its label: open "Everything allowed")
            for choice in modes:
                mode.addItem(mode_label(str(choice)), str(choice))
                if mode_tip(str(choice)):
                    mode.setItemData(mode.count() - 1, mode_tip(str(choice)), Qt.ItemDataRole.ToolTipRole)
            own = props.get("modes") if isinstance(props.get("modes"), dict) else {}
            mode.setCurrentIndex(max(0, mode.findData(own.get(agent) or "")))
            mode.currentIndexChanged.connect(lambda _=0, a=agent, m=mode: self.set_member_value(
                node_id, "modes", a, m.currentData() or ""))
            self.inspector.addRow(tr("Mode"), mode)
        shared = QCheckBox(tr("Allow one OpenVPN profile in several members (your server must allow it: "
                              "duplicate-cn)"))
        shared.setChecked(bool(props.get("shared_openvpn")))
        shared.toggled.connect(lambda on: self.set_prop(node_id, "shared_openvpn", bool(on)))
        self.inspector.addRow("", shared)
        self.inspector.addRow(explanation(tr("Every member gets this board's settings; with the Team part the "
                                             "board's Start runs sandbox-ai team start on the board's host. Not "
                                             "written into the project file.")))
        verdict = plain_label(self.team_verdict_text(), role="secondary", selectable=True)
        verdict.setAccessibleName(tr("team start's verdict"))
        self.inspector.addRow(tr("column|Check"), verdict)
        self.team_board_rows(node)

    def set_team_lead(self, node_id, agent):
        """AGENT leads the Team part NODE_ID (and is one of its members): one step of Undo."""
        node = self.board.node(node_id)
        if node is None or agent not in backend.TEAM_AGENTS or node.props.get("lead") == agent:
            return

        def update():
            node.props["lead"] = agent
            members = node.props.get("members") if isinstance(node.props.get("members"), list) else []
            node.props["members"] = [agent, *[a for a in members if a != agent]]
        self.change(tr("Change {name}", name=tr("Lead")), update)
        self.inspect_timer.start()  # (the lead's box greyed, its rows first)

    def set_member_value(self, node_id, key, agent, value):
        """The Team part's KEY (roles, models, llms, modes) of member AGENT: VALUE, or none when empty."""
        node = self.board.node(node_id)
        if node is None:
            return
        current = dict(node.props.get(key)) if isinstance(node.props.get(key), dict) else {}
        if value:
            current[agent] = value
        else:
            current.pop(agent, None)
        self.set_prop(node_id, key, current)

    def team_verdict_text(self):
        """What team start on the board's host said about the board as it is now (or that it is being asked)."""
        verdict = self.team_verdict
        if any(p.level == "error" for p in B.team_problems(self.board)):
            return tr("team start checks the team once the part's problems are solved.")
        if verdict is None or verdict[0] != self.board.state() or verdict[1] != self.host():
            return tr("team start checks the team on {host}…", host=printable(self.host()))
        result, error = verdict[2], verdict[3]
        if error is not None:
            return tr("team start could not be asked on {host}: {error}", host=printable(self.host()),
                      error=printable_text(error)[:300])
        if result.get("ok") and result.get("continues"):
            return tr("team start continues the team that is there: {members} (with the options they were made "
                      "with)", members=", ".join(printable(f"{result.get('name')}-{agent}")
                                                for agent in result.get("continues") or []))
        if result.get("ok"):
            return tr("team start accepts the team: {members}", members=", ".join(
                printable(m.get("session")) for m in result.get("plan") or [] if isinstance(m, dict)))
        return tr("team start refuses: {error}", error=printable_text(result.get("error") or "?")[:600])

    def check_team(self):
        """team start's own verdict on the board's Team part: `team start --dry-run --json` on the board's host (every
        check of a team start there, each member's start as the launcher's dry run), in the background, one at a
        time (an edit meanwhile asks once more after it); its answer for an older board or another host is
        dropped."""
        host, state = self.host(), self.board.state()
        values = B.team_values(self.sai, self.board, local=host == LOCAL, rules_there=self.rules_there(host))
        if values is None or any(p.level == "error" for p in B.team_problems(self.board)):
            if self.team_verdict is not None and values is None:
                self.team_verdict = None
            return
        if self.team_running:
            self.team_pending = True
            return
        self.team_token += 1
        token = self.team_token
        self.team_running, self.team_pending = True, False
        background(lambda: self.sai.team_check(host, **values), timeout=300, owner=self,
                   what=f"team start's check of the board's team on {host}",
                   done=lambda result, error: self.team_checked(token, state, host, result, error))

    def team_checked(self, token, state, host, result, error):
        self.team_running = False
        if self.team_pending:
            self.team_pending = False
            self.check_team()
            return
        if token != self.team_token:
            return
        self.team_verdict = (state, host, result if isinstance(result, dict) else None,
                             error if error is not None or isinstance(result, dict) else ValueError("no answer"))
        result, error = self.team_verdict[2], self.team_verdict[3]  # (as kept: an answer that is no object is an error)
        applog.changed(("board team verdict", id(self)), "INFO", "board", "team start accepts the board's team"
                       if error is None and result.get("ok") else "team start refuses the board's team: "
                       + applog.redact(str(error if error is not None else result.get("error")))[:400], quiet="DEBUG")
        self.fill_findings()
        if self.inspected in self.items and self.board.node(self.inspected) is not None and \
                self.board.node(self.inspected).kind == "team":
            self.inspect_timer.start()  # (its verdict row shown anew)
        then, self.after_team_check = getattr(self, "after_team_check", None), None
        if then is not None:
            then()

    def team_findings(self):
        """[Problem] of team start's verdict on the board as it is now: its refusal on the Team part (a team of that
        name that exists there already as a warning: its board is shown in the part)."""
        node, verdict = B.team_node(self.board), self.team_verdict
        if node is None or verdict is None or verdict[0] != self.board.state() or verdict[1] != self.host():
            return []
        result, error = verdict[2], verdict[3]
        if error is not None:
            return [B.Problem("warning", tr("Team: team start could not be asked on {host}: {error}",
                                            host=printable(self.host()), error=printable_text(error)[:300]), node.id)]
        if result.get("ok"):
            return []
        # (a team or a member's session of that name there: a warning - Start asks what to do about it)
        level = "warning" if result.get("code") in ("exists", "taken") else "error"
        return [B.Problem(level, tr("Team: {error}", error=printable_text(result.get("error") or "?")[:600]), node.id)]

    def team_board_rows(self, node):
        """The team's board as it is on the board's host (team show --json): its members and their state, and its
        tasks with their answers - read-only; Refresh asks again, Open on the Teams page shows the team there."""
        name = str(node.props.get("name") or "").strip()
        box = QGroupBox(tr("The team's task board"))
        layout = QVBoxLayout(box)
        status = plain_label(role="secondary", selectable=True)
        members = tables_table([tr("Member"), tr("Role"), tr("State")], stretch=0, compact=(1, 2))
        members.setAccessibleName(tr("Members"))
        members.setMaximumHeight(130)
        tasks = tables_table([tr("Task"), tr("task|From"), tr("For"), tr("State"), tr("What"), tr("Answer")], stretch=4,
                             compact=(0, 1, 2, 3))
        tasks.setAccessibleName(tr("The team's task board"))
        tasks.setMinimumHeight(140)
        refresh = QPushButton(tr("Refresh"))
        refresh.setToolTip(tr("sandbox-ai team show on the board's host"))
        teams = QPushButton(tr("Open on the Teams page"))
        teams.setToolTip(tr("The Teams page with this team selected: post a task, talk to the lead, stop or delete"))
        layout.addWidget(status)
        layout.addWidget(members)
        layout.addWidget(tasks, 1)
        layout.addWidget(flow(refresh, teams))
        self.inspector.addRow(box)
        self.team_view = (name, self.host(), status, members, tasks, refresh, teams)
        refresh.clicked.connect(lambda _=False: self.load_team_board(now=True))
        teams.clicked.connect(lambda _=False: self.open_team_page())
        self.load_team_board()

    def open_team_page(self):
        """The Teams page, the board's host chosen and this team selected."""
        node = B.team_node(self.board) or self.board.first("team")
        name = str(node.props.get("name") or "").strip() if node is not None else ""
        if B.TEAM_NAME.fullmatch(name):
            self.team_wanted.emit(name, self.host())

    def load_team_board(self, now=False):
        """team show --json NAME on the board's host, in the background, into the part's board (team_view); an answer
        for another team, host or view is dropped. Read again when shown unless NOW or the last answer is for
        another team."""
        view = self.team_view
        if view is None or not alive(view[2]):
            return
        name, host, status = view[0], view[1], view[2]
        if not B.TEAM_NAME.fullmatch(name):
            status.setText(tr("Give the team a name: its task board is shown here once it runs."))
            set_enabled(view[6], False, tr("Give the team a name first."))
            return
        shown = self.team_shown
        if shown is not None and shown[:2] == (name, host) and not now:
            self.show_team_board(*shown)
            return
        self.team_board_token += 1
        token = self.team_board_token
        status.setText(tr("Asking {host}…", host=printable(host)))
        background(lambda: self.sai.team_show(host, name), owner=self, timeout=75, source=view[5],
                   what=f"the board of team {name} on {host}",
                   done=lambda result, error: self.team_board_read(token, name, host, result, error))

    def team_board_read(self, token, name, host, result, error):
        if token != self.team_board_token:
            return
        self.team_shown = (name, host, result if error is None else None, error)
        view = self.team_view
        if view is not None and alive(view[2]) and view[:2] == (name, host):
            self.show_team_board(name, host, result if error is None else None, error)

    def show_team_board(self, name, host, result, error):
        """Fill the part's board (team_view) with team NAME on HOST as team show --json said (RESULT), or why not."""
        from .team_page import ROLES, STATES, STATE_COLORS
        _name, _host, status, members, tasks, _refresh, teams = self.team_view
        if error is not None or not isinstance(result, dict):
            fill(members, [])
            fill(tasks, [])
            text = printable_text(error)[:300] if error is not None else "?"
            status.setText(tr("No team {name} on {host} yet: it is made by the board's Start.", name=name,
                              host=printable(host)) if "no team" in text else
                           tr("Could not read team {name} on {host}: {error}", name=name, host=printable(host),
                              error=text))
            set_enabled(teams, "no team" not in text, tr("No such team on the board's host yet."))
            return
        set_enabled(teams, True)
        agents = [a for a in result.get("members") or [] if a in backend.TEAM_AGENTS]
        states = result.get("states") if isinstance(result.get("states"), dict) else {}
        lead = result.get("lead")
        fill(members, [[B.team_label(f"{name}-{agent}", host), tr(ROLES["lead" if agent == lead else "member"]),
                        printable(states.get(agent) or "?")] for agent in agents],
             [STATE_COLORS.get(states.get(agent)) for agent in agents])
        board = result.get("board") if isinstance(result.get("board"), dict) else {}
        listed = [t for t in board.get("tasks") or [] if isinstance(t, dict)][-200:]
        # What a board holds comes from the members: text through printable(), never markup.
        def line(value):
            return printable(" ".join(str(value or "").split()))[:300]
        fill(tasks, [[f"#{printable(t.get('id'))}", printable(t.get("from") or "?")[:64],
                      printable(t.get("to") or "?")[:20], tr(STATES[t["state"]]) if t.get("state") in STATES
                      else printable(t.get("state") or "?"), line(t.get("task")), line(t.get("answer"))]
                     for t in listed],
             ["ok" if t.get("state") == "done" else "warn" if t.get("state") == "working" else None for t in listed])
        text = tr("Team {name}: {count} tasks on its task board", name=B.team_label(name, host),
                  count=len(board.get("tasks") or []))
        if board.get("error"):
            text += " · " + tr("task board: {error}", error=printable(board["error"])[:300])
        status.setText(text)

    def run_team_start(self, embedded, continued=False):
        """Start the board's team: `sandbox-ai team start` on the board's host in a terminal, as the Teams page starts
        one (each member starts there, one after the other, and says so), once team start's own check of this very
        board accepted it - asked again first when its last verdict is for another board. A team of that name that is
        paused there is asked about first (Continue it: CONTINUED), as a single start's paused session is."""
        host, state = self.host(), self.board.state()
        verdict = self.team_verdict
        if verdict is None or verdict[0] != state or verdict[1] != host:
            self.after_team_check = lambda: self.run_team_start(embedded) \
                if self.board.state() == state and self.host() == host else None
            self.show_notice(tr("team start checks the team on {host}…", host=printable(host)))
            self.check_team()
            return False
        values = B.team_values(self.sai, self.board, local=host == LOCAL, rules_there=self.rules_there(host))
        paused = verdict[3] is None and verdict[2].get("ok") and verdict[2].get("continues") and "paused" in (
            ((verdict[2].get("team") or {}).get("states") or {}).values())
        if (paused and not continued) or (
                verdict[3] is None and not verdict[2].get("ok") and verdict[2].get("code") in ("exists", "taken")):
            # A team of that name there (it runs, has other members, a member is gone) or a member's session name in
            # use: said before anything runs, with what can be done - as a single start's session check.
            node = B.team_node(self.board)
            self.team_ask(host, values["name"], verdict[2], embedded,
                          lambda: (setattr(self, "team_verdict", None), self.run_team_start(embedded))
                          if self.host() == host else None,
                          lambda name: node is not None and self.set_prop(node.id, "name", name),
                          go_on_continued=lambda: self.run_team_start(embedded, continued=True)
                          if self.host() == host and self.board.state() == state else None)
            return False
        if verdict[3] is not None or not verdict[2].get("ok"):
            warn(self, tr("Not started"), self.team_verdict_text())
            return False
        try:
            # (the members' logins were asked for before - prerequisite_login_agents -: a team start there that
            # says which logins it lacks takes --no-login-question, so that its terminal does not ask again)
            argv = self.sai.team_start_argv(host, **values, login_question="logins" not in verdict[2])
        except ValueError as exc:
            warn(self, tr("Not started"), printable_text(exc))
            return False
        title = f"sandbox-ai team start {values['name']}" + ("" if host == LOCAL else f" ({printable(host)})")

        def launch():
            applog.log("INFO", "board", f"the board's team {values['name']} starts on {printable(host)} in a terminal "
                                        f"({', '.join(values['agents'])}), options: "
                                        f"{applog.argv_text(values['options'], 2000)}")
            self.terminal(argv, title, embedded=embedded, cwd=None)
            self.start_continued(title)  # (a start promised to go on: it did)
            self.team_shown = None  # (its board is read anew: the team is made now)
            self.show_notice(tr("Team {name} starts in the terminal on {host}; the Team part shows its task board.",
                                name=B.team_label(values["name"], host), host=printable(host)))
        from . import secret_copy  # (the secrets its members' servers and profiles name, that the host lacks: asked first)
        if not secret_copy.gate(self, host, secret_copy.team_words(values["options"], member_options=values.get(
                "member_options")), launch, runner=lambda *args, **kwargs: background(*args, **kwargs)):
            launch()
        return True

    def bridge_entries(self, name, host=LOCAL):
        """[(values, args)] of the Bridge parts for the start NAME on HOST; ValueError of the first that cannot be
        made."""
        entries = []
        for node in B.bridge_nodes(self.board):
            if not str(node.props.get("peer") or "").strip():
                continue  # (a warning on the board: none is made)
            values = B.bridge_values(node.props, name, host)
            entries.append((values, self.sai.bridge_add_args(**values)))
        return entries

    def start_bridges(self, name, host=LOCAL):
        """Wait for the start NAME (on HOST) and the other sessions, then make the Bridge parts' bridges (each
        confirmed)."""
        from .bridges_view import BridgeWaiter
        try:
            entries = self.bridge_entries(name, host)
        except ValueError as exc:
            warn(self, tr("Not bridged"), printable_text(exc), modal=False)
            return None
        if not entries:
            return None
        waiter = self.keep_waiter(BridgeWaiter(self, self.sai, entries))
        self.show_notice(tr("The board's bridges are made once {name} and the other sessions run; you confirm each.",
                            name=printable(name)))
        return waiter

    def keep_waiter(self, waiter):
        """WAITER among the board's: what it still waits for is kept in the app's state at once (a crash, a quit:
        the next start waits on - resume_bridge_waits), and again whenever a bridge of it is done."""
        self.bridge_waiters.append(waiter)
        waiter.finished.connect(lambda w=waiter: self.bridge_waiters.remove(w) if w in self.bridge_waiters else None)
        if self.state is not None:
            waiter.changed.connect(self.state.schedule)
            waiter.finished.connect(self.state.schedule)
            self.state.schedule()
        return waiter

    def bridge_waits_kept(self):
        """What the board's bridges still wait for (BridgeWaiter.kept), for the app's state."""
        return [row for waiter in self.bridge_waiters for row in waiter.kept()]

    def resume_bridge_waits(self, rows):
        """The waits the app's state kept (ROWS: bridge_waits_kept's when the app was last left): those whose time is
        not over wait on, until then (said above the board); those whose time ran out while the app was closed, and
        those that cannot be used, are said - make them on the Sessions page. Nothing is made without the usual
        question of each bridge."""
        from .bridges_view import BridgeWaiter, kept_waits
        entries, problems = kept_waits(self.sai, rows)
        now = time.time()
        waiting = [(until, values, args) for until, values, args in entries if until > now]
        over = [values for until, values, _args in entries if until <= now]
        names = lambda chosen: ", ".join(f"{printable(v['a'])} → {printable(v['b'])}" for v in chosen)  # noqa: E731
        for until in sorted({until for until, _v, _a in waiting}):
            group = [(values, args) for end, values, args in waiting if end == until]
            self.keep_waiter(BridgeWaiter(self, self.sai, group, seconds=until - now))
        if waiting:
            text = tr("The app was closed while the board's bridges waited for their sessions: they wait again, until "
                      "{time} ({list}); you confirm each.", time=l10n.clock(max(
                          until for until, _v, _a in waiting)), list=names([v for _u, v, _a in waiting]))
            applog.log("INFO", "board", text)
            inform(self, tr("Bridges wait"), text, modal=False)  # (at the app's start: a line above the board is
            # replaced by the project's own as soon as it is read)
        if over or problems:
            lines = []
            if over:
                lines.append(tr("The app was closed while the board's bridges waited for their sessions, and their wait "
                                "is over: {list} not made.", list=names(over)))
            if problems:
                lines.append(tr("Bridge waits kept from the app's last start could not be used and were dropped: {list}",
                                list="; ".join(problems)))
            applog.log("WARNING", "board", " ".join(lines))
            if over:
                # (New bridge… of the Sessions page, one click - never "make them on the Sessions page" in words:
                # audit r8 A8-25)
                from . import go_to
                go_to.said(self, tr("Not bridged"), "\n\n".join(lines), tr("New bridge…"), "sandboxes",
                           action=lambda page: page.bridges_box.buttons["new"].click() if getattr(page, "bridges_box", None)
                           is not None else None)
            else:
                warn(self, tr("Not bridged"), "\n\n".join(lines), modal=False)
        if self.state is not None and rows:
            self.state.schedule()  # (said once: what is over is not kept)

    def end_bridge_waits(self):
        """The app quits: what the board's bridges still wait for is kept (the state is written before this) and
        said in the log; the waits end here and go on at the next start (resume_bridge_waits)."""
        rows = self.bridge_waits_kept()
        if rows:
            applog.log("INFO", "board", "the app quits while the board's bridges wait for their sessions: "
                       + ", ".join(f"{printable(r['values']['a'])} → {printable(r['values']['b'])}" for r in rows)
                       + "; the next start of the app waits on until "
                       + l10n.clock(max(r["until"] for r in rows)))
        self.bridges_ended = True
        for waiter in list(self.bridge_waiters):
            waiter.timer.stop()
            waiter.pending = []
        self.bridge_waiters = []
