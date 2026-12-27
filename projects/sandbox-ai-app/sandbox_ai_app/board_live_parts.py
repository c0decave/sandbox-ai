"""The Board while its project runs: each part says, per value, whether it is in the sandbox now, only in the options
(Add now), or waiting for a restart (the one restart question names all of them) - so "on the Board" and "in the
sandbox" are told apart (live_parts.py; `sandbox-ai session parts START --json` on the board's host).

- Which start runs the board's project is read as the Devices and Limits parts read it (the board's first project
  folder on the board's host: this machine's runs, another host's `sandbox-ai list --json`), then what its sandbox
  has, in the background; the rows come when it is known, if the properties still show that part.
- Add now and Remove now run the Sessions page's own call for that kind, with its question (workspace add, toolchain
  attach, devices add, mcp attach --live, service add, browser start, net allow, ...), the agents through the Board's
  agents (board_agents_live: the Sessions page's Agents), a kit through kits_live_view.give, an API key and a Git login
  through the Credentials page's give - on the board's host, as the Sessions page does for a start there.
- What needs a restart: one button, "Restart … with them…", asks the one restart question (restart_question) naming
  every value of the Board that waits for it.
- Nothing here changes the board (what Apply writes).
"""
from __future__ import annotations

import re
import time

from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from . import applog, backend, board as B, live_parts as LP
from .agents_live_view import refused_text
from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import background, plain_label, safe_tooltip

LOCAL = "local"
LISTED_SECONDS = 20  # how long Add now waits for the Sessions page to list the start it read again
FRESH = 4.0  # seconds a read of the sandbox's parts is shown again without asking anew
STATE_TEXT = {LP.LIVE: N_("● {what}: in {start} now"), LP.OPTIONS: N_("○ {what}: only in the options, not in {start}"),
              LP.RESTART: N_("◌ {what}: waits for a restart of {start} ({why})")}


def why_of(row):
    """Why ROW waits for a restart, in one clause: the app's words for its option (restart_question.WHY), else what
    sandbox-ai there said."""
    from .restart_question import why_of as known
    return known(row["option"]) or printable_text(row.get("why") or "")


def state_text(row, start):
    return tr(STATE_TEXT[row["state"]], what=printable(LP.shown(row)), start=printable(start),
              why=why_of(row) if row["state"] == LP.RESTART else "")


def node_keys(node, local=True):
    """The values of NODE (a part of a kind with one part per value: a folder, a server, a service, an agent) by
    which its rows are told from the other parts' of its kind; None: every value of its kind is its."""
    kind = node.kind
    if kind == "workspace":
        return {LP.key_of("--workspace", node.props.get("path"), local)}
    if kind in ("mcp", "ssh"):
        return {str(node.props.get("name") or "")}
    if kind == "service":
        return {str(node.props.get("name") or "")}
    if kind in ("companion", "helper"):
        return {str(node.props.get("agent") or "")}
    return None


class BoardLiveParts:
    """BoardPage's part of it (self: the page - sai, board, host(), inspector, inspected, show_notice, agents)."""

    def live_parts_init(self):
        # The running start of the board's project and what its sandbox has, as last read: {"host", "path", "start",
        # "run", "data", "when"}, or None.
        self.live_parts, self.live_parts_token, self.sessions_page = None, 0, getattr(self, "sessions_page", None)

    def live_parts_path(self):
        workspaces = self.board.of_kind("workspace")
        return str(workspaces[0].props.get("path") or "").strip() if workspaces else ""

    def live_parts_rows(self, node):
        """A holder for NODE's rows (in the properties now), filled once the running start's parts are known."""
        path, host = self.live_parts_path(), self.host()
        if not path:
            return None
        holder = QWidget()
        holder.setObjectName("liveParts")
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        self.inspector.addRow(holder)
        known = self.live_parts
        if known and known.get("host") == host and known.get("path") == path and \
                time.monotonic() - known.get("when", 0) < FRESH:
            self.fill_live_parts(holder, node, known)
            return holder
        self.live_parts_token += 1
        token, sai = self.live_parts_token, self.sai

        def read():
            if host == LOCAL:
                run = sai.run_for(path)
                start = run
            else:
                from .board_view import remote_run_for
                start = run = remote_run_for(sai.host_instances(host), path)
            if not start:
                return None
            return {"start": start, "run": run, "data": sai.session_parts(host, start)}

        def done(found, error):
            if token != self.live_parts_token:
                return
            if error is not None:
                applog.log("INFO", "board", f"the parts of the board's start not read: {applog.error_text(error)}")
                if isinstance(error, backend.HostTooOld) or "invalid choice" in str(error):
                    return  # (a sandbox-ai there without session parts: nothing said on the parts)
            self.live_parts = {"host": host, "path": path, "when": time.monotonic(), **found} if found and \
                error is None else None
            if self.live_parts and self.alive_holder(holder):
                self.fill_live_parts(holder, node, self.live_parts)
        background(read, owner=self, timeout=180, work=False, what="session parts (the board's start)", done=done)
        return holder

    @staticmethod
    def alive_holder(holder):
        try:
            from shiboken6 import isValid
            return isValid(holder)
        except ImportError:  # pragma: no cover
            return True

    def board_values(self):
        return B.values(self.board, self.sai)[1]

    def live_part_rows(self, node, known):
        """(rows of NODE, every row of the board, what the sandbox got that no part holds)."""
        local = known["host"] == LOCAL
        found = self.board_values()
        every = LP.rows(known["data"], found, local)
        keys = node_keys(node, local)
        mine = [row for row in every if row["kind"] == node.kind and
                (keys is None or LP.key_of(row["option"], row["value"], local) in keys)]
        return mine, every, LP.not_on_board(known["data"], found, local)

    def fill_live_parts(self, holder, node, known):
        layout, start = holder.layout(), known["data"].get("start") or known["start"]
        mine, every, extra = self.live_part_rows(node, known)
        pending = [row for row in every if row["state"] == LP.RESTART]
        if node.kind == "agent":  # (the whole board: what waits for a restart, what no part holds)
            shown = [row for row in every if row["kind"] == "agent"]
            counts = {state: sum(row["state"] == state for row in every) for state in (LP.LIVE, LP.OPTIONS, LP.RESTART)}
            layout.addWidget(plain_label(tr("{start} runs this project now: {live} of the Board's values are in its "
                                            "sandbox, {options} only in the options, {restart} wait for a restart.",
                                            start=printable(start), live=counts[LP.LIVE], options=counts[LP.OPTIONS],
                                            restart=counts[LP.RESTART]), role="notice-warn"))
        else:
            shown, extra = mine, [item for item in extra if item["kind"] == node.kind and
                                  (node_keys(node, known["host"] == LOCAL) is None)]
            if shown or extra:
                layout.addWidget(plain_label(tr("{start} runs this project now:", start=printable(start)),
                                             role="notice-warn"))
        if node.kind == "vpn" and any(isinstance(item, dict) and item.get("kind") == "tor"
                                      for item in known["data"].get("components") or []):
            self.tor_row(layout, known, start)
        for row in shown:
            layout.addWidget(plain_label(state_text(row, start), role="secondary" if row["state"] == LP.LIVE else
                                         "notice-warn", selectable=True))
            if row["add"]:
                button = QPushButton(tr("Add now: {what}", what=printable(LP.shown(row))))
                button.setObjectName("liveAddNow")
                button.setToolTip(safe_tooltip(tr("Give it to {start} now, asked first as the Sessions page asks; the "
                                                  "Board stays as it is", start=printable(start))))
                button.clicked.connect(lambda _=False, r=row: self.add_now(r))
                layout.addWidget(button)
            elif row["state"] == LP.OPTIONS and row.get("why"):
                layout.addWidget(plain_label(tr("Now: sandbox-ai {command} {start}", command=printable(row["why"]),
                                                start=printable(start)), role="secondary", selectable=True))
        for item in extra:
            layout.addWidget(plain_label(tr("● {what}: in {start} now, not on the Board", what=printable(
                LP.shown(item)), start=printable(start)), role="secondary", selectable=True))
            button = QPushButton(tr("Remove now: {what}", what=printable(LP.shown(item))))
            button.setObjectName("liveRemoveNow")
            button.clicked.connect(lambda _=False, i=item: self.remove_now(i))
            layout.addWidget(button)
        if node.kind == "browser" and any(row["state"] == LP.LIVE for row in shown):
            for index, (text, enabled, why, callback) in enumerate(self.browser_actions()):  # (as its right click)
                button = QPushButton(text)
                button.setObjectName(f"liveBrowser{index}")
                button.setEnabled(enabled)
                button.setToolTip(safe_tooltip(why or tr("The running browser of {start}", start=printable(start))))
                button.clicked.connect(lambda _=False, c=callback: c())
                layout.addWidget(button)
        if node.kind == "service":
            self.service_live_row(layout, known, node, start)
        if pending and (node.kind == "agent" or any(row["state"] == LP.RESTART for row in mine)):
            button = QPushButton(tr("Restart {start} with them…", start=printable(start)))
            button.setObjectName("liveRestart")
            button.setToolTip(safe_tooltip(tr("One restart gives it everything that waits for one: {what}",
                                              what=printable(", ".join(LP.shown(row) for row in pending)))))
            button.clicked.connect(lambda _=False: self.restart_with_pending())
            layout.addWidget(button)

    def service_live_row(self, layout, known, node, start):
        """The service part of a running start: its state as sandbox-ai list says it (ready, starting, ended with its
        code and last lines), then Logs…, Restart service and Captures… - the Sessions page's own (service_tools)."""
        from . import service_tools
        name = str(node.props.get("name") or "")
        part = next((item for item in known["data"].get("components") or [] if isinstance(item, dict)
                     and item.get("kind") == "service" and item.get("name") == name), None)
        if part is None:
            return
        detail = part.get("detail") if isinstance(part.get("detail"), dict) else {}
        said = service_tools.state_text({"state": detail.get("service_state"), "exit": detail.get("exit")})
        if detail.get("service_state") == "exited" and part.get("why"):
            said = printable_text(str(part["why"]))
        if said:
            layout.addWidget(plain_label(said, role="notice-error" if detail.get("service_state") == "exited" else
                                         "secondary", selectable=True))
        target = self.live_target()
        instance, page = (target[3], target[4]) if target else (None, None)
        if instance is None or page is None:
            return
        for index, (text, enabled, why, callback) in enumerate(service_tools.entries(page, self.sai, instance, name,
                                                                                     detail)):
            button = QPushButton(text)
            button.setObjectName(f"liveService{index}")
            button.setEnabled(enabled)
            if why:
                button.setToolTip(safe_tooltip(why))
            button.clicked.connect(lambda _=False, c=callback: c())
            layout.addWidget(button)

    def tor_row(self, layout, known, start):
        """The VPN part of a board whose start runs behind Tor: the Tor indicator and what tor itself says - read from tor
        (sandbox-ai tor status on the start's host), nothing asked of a service on the internet. Its click opens the Tor
        window (circuits, warnings, log, New circuits)."""
        from . import tor_view
        target = self.live_target()
        instance = target[3] if target else None
        layout.addWidget(tor_view.TorRow(self.sai, known["host"], start, printable(start), instance))

    # -- what the buttons do --

    def live_target(self):
        """(host, run as the Sessions page's run actions take it, start name, its instance or None) of the running
        start the parts were read for; None when none is known."""
        known = self.live_parts
        if not known:
            return None
        host, start = known["host"], known["data"].get("start") or known["start"]
        page = self.sessions_page() if callable(self.sessions_page) else None
        instance = None
        for candidate in (getattr(page, "instances", None) or {}).values() if page is not None else ():
            if getattr(candidate, "host", LOCAL) == host and start in (
                    getattr(candidate, "name", None), getattr(candidate, "session", None)) or \
                    (host == LOCAL and known.get("run") and getattr(candidate, "run", None) == known["run"]):
                instance = candidate
                break
        run = known.get("data", {}).get("run") if host == LOCAL else start
        return host, run or known.get("run") or start, start, instance, page

    def browser_actions(self):
        """[(text, enabled, why, callback)] of the browser the board's start runs now - Open it, Reconnect, Other
        browser…, Stop it: the Sessions page's own (browser_entries), for the start the parts were read for. Empty when
        that start is not listed there (yet)."""
        target = self.live_target()
        if target is None:
            return []
        _host, _run, _start, instance, page = target
        if instance is None or page is None or not hasattr(page, "browser_entries"):
            return []
        return [(text, enabled, why, lambda c=callback: (c(), self.after_live_part()))
                for text, enabled, why, callback in page.browser_entries(instance) if callback is not None]

    def after_live_part(self):
        self.live_parts = None  # (read anew at the next look)
        if hasattr(self, "active_changed"):
            self.active_changed()  # (the active board's banner: its count of changes)
        page = self.sessions_page() if callable(self.sessions_page) else None
        if page is not None and hasattr(page, "refresh_soon"):
            page.refresh_soon(again=True)

    def add_now(self, row, listed=False):
        """ROW's value given to the running start now (see the module's text)."""
        target = self.live_target()
        if target is None:
            return False
        host, run, start, instance, page = target
        option, value = row["option"], row["value"]
        applog.log("INFO", "board", f"Add now: {option} {applog.redact(str(value))[:200]} for {printable(start)} "
                                    f"on {printable(host)}")
        if option in ("--with", "--helper"):
            kind = "companion" if option == "--with" else "helper"
            return self.look_up_live_agents(lambda state: self.live_agents_ready(
                state, lambda: self.offer_join(kind, value, state, part=False)))
        if option == "--kit":
            from .kits_live_view import give
            return give(self, self.sai, host, start, "kit", value, False, after=self.after_live_part)
        if option == "--api-key":
            return self.give_key(host, run, start, value)
        if option == "--secret-env":  # NAME[=SECRET]: the Credentials page's give of a variable (secrets give --env)
            from .credentials_page import give_variable
            variable, _, secret = str(value).partition("=")
            return give_variable(self, self.sai, host, run, secret or variable, variable, False, printable(start),
                                 self.notice_message(), None)
        if option in ("--git-token-secret", "--git-token-env", "--git-token-file"):
            return self.give_git_login(host, run, start, option, value)
        if option == "--ssh-key":
            return self.give_ssh_key(host, start, value)
        if page is None:
            self.show_notice(tr("The Sessions page is not there."), "notice-warn")
            return False
        if option in ("--service", "--browser") and instance is None:
            return self.once_listed(start, page, lambda: self.add_now(row, listed=True), listed)
        if option == "--workspace":
            return page.add_workspace_for(host, run, value)
        if option == "--toolchain":
            return page.toolchain_for(host, run, value)
        if option == "--device":
            return page.device_for(host, run, value)
        if option == "--mcp":  # (the part's /work for this board: --mcp-mount NAME:/work=..., given with it)
            node = next((n for n in self.board.of_kind("mcp") if n.props.get("name") == value), None)
            return page.mcp_for(host, start, "server", value, str(node.props.get("folder") or "") if node else "")
        if option == "--service":
            return page.add_service(instance, value)
        if option == "--browser":
            control = self.board_values().get("--browser-control")
            return page.start_browser(instance, value if value in ("chromium", "firefox", "torbrowser") else None,
                                      control if control in ("human", "agent", "both") else None)
        if option in LP.NET:
            return page.allow_for(host, run, [option, value])
        return False

    def once_listed(self, start, page, then, listed=False):
        """THEN() once the Sessions page lists START: the page reads again by itself and the action goes on (audit r3
        A7: "… is not listed on the Sessions page (yet): read it again there, then Add now."). LISTED: it was read
        again already - said then, nothing more to wait for."""
        if listed or not hasattr(page, "refresh_soon"):
            self.show_notice(tr("{start} is not listed on the Sessions page: it does not run any more.",
                                start=printable(start)), "notice-warn")
            return False
        from . import live_fixes
        self.show_notice(tr("Reading the sessions again…"), "notice")
        page.refresh_soon(again=True)

        def found():
            target = self.live_target()
            return target is not None and target[3] is not None
        live_fixes.wait_then(self, found, then, seconds=LISTED_SECONDS, late=then)
        return None

    def live_agents_ready(self, state, then):
        """THEN once the running start's agents are read (STATE: board_agents_live); else said why not - a read that
        failed or a start that does not run any more is no silent button."""
        if state and "listed" in state:
            return then()
        self.show_notice(tr("{start} could not be asked which agents it runs: {error}",
                            start=printable(state["start"]), error=refused_text(state["error"])), "notice-warn") \
            if state else self.show_notice(tr("Nothing runs this project any more: read the Board again."),
                                           "notice-warn")
        return None

    def remove_now(self, item, listed=False):
        target = self.live_target()
        if target is None:
            return False
        host, run, start, instance, page = target
        option, value = item["option"], item["value"]
        if option in ("--with", "--helper"):
            kind = "companion" if option == "--with" else "helper"
            return self.look_up_live_agents(lambda state: self.live_agents_ready(
                state, lambda: self.offer_leave(kind, value, state)))
        if option == "--kit":
            from .kits_live_view import take_out
            return take_out(self, self.sai, host, start, value, after=self.after_live_part)
        if option == "--secret-env":  # (from new shells: secrets revoke RUN NAME, asked first)
            return self.revoke_variable(host, run, start, str(value).partition("=")[0])
        if page is None:
            self.show_notice(tr("The Sessions page is not there."), "notice-warn")
            return False
        if option == "--workspace":
            return page.detach_workspace(host, run, value, tr("Remove workspace"))
        if option == "--toolchain":
            return page.detach_toolchain(host, run, value, tr("Remove toolchain from {run}", run=printable(run)))
        if option == "--device":
            return page.device_remove_for(host, run, value)
        if option == "--mcp":
            return page.detach_chosen(host, start, value)
        if option == "--service":
            if instance is None:
                return self.once_listed(start, page, lambda: self.remove_now(item, listed=True), listed)
            return page.remove_service(instance, value.partition(":")[0])
        if option in LP.NET:
            return page.allow_for(host, run, [option, value], op="revoke")
        return False

    def restart_with_pending(self):
        """The one restart question for every value of the Board that waits for a restart of the running start."""
        known = self.live_parts
        if not known:
            return False
        local = known["host"] == LOCAL
        pending = [row for row in LP.rows(known["data"], self.board_values(), local) if row["state"] == LP.RESTART]
        if not pending:
            return False
        start = known["data"].get("start") or known["start"]
        why = "\n".join(f"{LP.shown(row)}: {why_of(row)}" for row in pending if why_of(row))
        from .restart_question import offer_restart
        return offer_restart(self, self.sai, known["host"], start, LP.restart_words(start, pending), why=why,
                             title=tr("Board"), what=", ".join(LP.shown(row) for row in pending))

    def give_key(self, host, run, start, value):
        """--api-key HOST=NAME[=SECRET]: the Credentials page's give (the secret SECRET, default NAME)."""
        from .credentials_page import give_api_key
        key_host, _, rest = str(value).partition("=")
        name, _, secret = rest.partition("=")
        if not key_host or not name:
            return False
        return give_api_key(self, self.sai, host, run, secret or name, key_host, name, False, printable(start),
                            self.notice_message(), None)

    def give_ssh_key(self, host, start, value):
        """--ssh-key NAME given to the running START now (`sandbox-ai ssh-keys attach START NAME` on HOST: its MCP
        server joins the sandbox; the start keeps it for its later starts), asked first as an MCP attach is - a button
        where a line to copy was (audit G1 A7)."""
        from .widgets import ask_first, warn
        from .short_notices import short_notice
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", str(value or "")) or not backend.valid_run(start):
            return False
        title = tr("Give the SSH key")
        text = tr("Give {start} the SSH key {name} now, while it runs (its MCP server joins the sandbox), and at its "
                  "later starts?", start=printable(start), name=printable(value))
        if host != LOCAL:
            text = tr("On {host}: {text}", host=printable(host), text=text)
        if not ask_first(self, "mcp-attach", title, text, tr("Give")):
            return False

        def done(result, error):
            status, out, err = result if error is None else (1, "", printable_text(error))
            said = "\n".join(part.strip() for part in (err, out) if part.strip())
            if status == 0:
                short_notice(self, title, printable_text(said)[-1500:] or tr("Given."))
                self.after_live_part()
            else:
                warn(self, title, printable_text(said)[-1500:] or tr("exit status {status}", status=status))
        background(lambda: self.sai.host_run(host, "ssh-keys", "attach", start, str(value), timeout=630), owner=self,
                   work=True, timeout=700, done=done)
        return True

    def give_git_login(self, host, run, start, option, value):
        """--git-token-secret|env|file URL=VALUE: the Credentials page's give of a Git login, asked as it asks."""
        from .credentials_page import give_login, give_login_question, token_place, where_given
        from .widgets import ask_first
        url, _, source = str(value).partition("=")
        if not url or not source:
            return False
        entry = {"url": url, {"--git-token-secret": "secret", "--git-token-env": "env",
                              "--git-token-file": "file"}[option]: source}
        if not ask_first(self, "net-allow", tr("Give the login"), where_given(host, give_login_question(
                url, token_place(entry), printable(start), False)), tr("Give")):
            return False
        give_login(self, self.sai, host, run, entry, False, printable(start), self.notice_message(), None)
        return True

    def revoke_variable(self, host, run, start, variable):
        """The variable VARIABLE given while it runs taken from START's new shells (`sandbox-ai secrets revoke`), asked
        first."""
        from .credentials_page import where_given
        from .widgets import ask_first
        if not ask_first(self, "net-revoke", tr("Revoke"), where_given(host, tr(
                "Take {name} from the new shells of {start}? A shell that has it keeps it until it ends.",
                name=printable(variable), start=printable(start))), tr("Revoke")):
            return False
        background(self.sai.host_run, host, "secrets", "revoke", run, variable, owner=self, work=True, timeout=150,
                   done=lambda result, error: (self.show_notice(printable_text(
                       str(error) if error is not None else (result[1] or result[2]).strip())[:600],
                       "notice-ok" if error is None and result[0] == 0 else "notice-warn"), self.after_live_part()))
        return True

    def notice_message(self):
        """A message line for the Credentials page's give: its text goes to the board's notice."""
        page = self

        class Message:
            def setText(self, text):  # noqa: N802 - QLabel's
                self.say(text)

            def say(self, text, failed=False):
                """A refusal is a warning (credentials_page.say), not the success style."""
                page.show_notice(text, "notice-warn" if failed else "notice-ok")
                page.after_live_part()
        return Message()
