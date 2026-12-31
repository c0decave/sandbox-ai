"""The Board's problems, readable and fixable (the user 2026-11-29: "wenn es im board probleme gibt gibt es den text
in rot, oft geht er über den screen und man kann den rest nicht lesen -> am besten dann ... machen und bei doppelklick
window öffnen das fehler beschreibt und anbietet ihn zu fixen"; "wenn was fehlt oder verkehrt ist wird oft nur z.b.
ein mcp angezeigt, bis das problem behoben ist, dann der zweite...").

- A finding in the list and the launcher's verdict under the board are one line each: a longer text ends in "…", its
  whole text is the tooltip.
- A double click (or Details… of its context menu) opens the problem's window: the whole description, the part it is
  about (Show the part), and - where the launcher refused the start - everything the start lacks on its host as
  sandbox-ai's own fix plan lists it (`AGENT ... --fix-plan`, read in the background: all of it at once, not only
  the refusal that came first), each with what would be done.
- Fix… there (and Start, when the launcher's check refused the board) asks about all of it in the one question of
  the start's preparation - Fix all, Choose…, Cancel - makes what was chosen on the board's host, and checks the
  board again. Nothing starts by Fix….

problem_fixes and lacking_text are plain functions (no Qt); BoardProblems is BoardPage's part of it."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QDialog, QDialogButtonBox, QPlainTextEdit, QVBoxLayout,
)

from . import applog, board as B, widgets
from .files import printable, printable_text
from .again import alive
from .i18n import tr
from .widgets import background, plain_label, safe_tooltip

LOCAL = "local"


def problem_fixes(plan):
    """(offered, others) of the fix plan PLAN (backend.checked_fix_plan; None: none read): the fixes sandbox-ai does
    after a yes - what the start needs first -, and those it only shows (they need root or a value of yours, or the
    security mode does not take them)."""
    fixes = [item for item in (plan or {}).get("fixes") or [] if isinstance(item, dict)]
    offered = [item for item in fixes if item.get("verdict") == "offered"]
    offered.sort(key=lambda item: not item.get("needed"))
    return offered, [item for item in fixes if item.get("verdict") != "offered" and item.get("needed")]


def lacking_text(fixes, limit=3):
    """What FIXES (a refusal's own, or a plan's) say is missing, in one line: the first LIMIT, then how many more."""
    said = list(dict.fromkeys(str(item.get("missing") or item.get("id") or "?") for item in fixes))
    more = len(said) - limit
    return "; ".join(said[:limit]) + (tr(" and {count} more", count=more) if more > 0 else "")


def one_line(widget):
    """The list WIDGET shows each row on one line: a longer text ends in "…" where the room ends (no horizontal
    scrolling, no text running out of the window); row_text gives each row its whole text as its tooltip."""
    widget.setTextElideMode(Qt.TextElideMode.ElideRight)
    widget.setWordWrap(False)
    widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    widget.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    widget.elides = True  # (cut on purpose, as widgets.ElidedLabel: not a clipped text)
    return widget


class ProblemDetails(QDialog):
    """One problem of the Board in a window of its own: its whole TEXT to read, mark and copy; Show the part (NODE:
    the part it is about, None for none); with LAUNCHER (the launcher's check refused the start) what the start
    lacks on its host and what would be done for each, read in the background, and Fix… when sandbox-ai can do any
    of it."""

    def __init__(self, page, text, node=None, launcher=False):
        super().__init__(page)
        self.page, self.node, self.plan = page, node, None
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(tr("Problem"))
        layout = QVBoxLayout(self)
        self.view = QPlainTextEdit(str(text))
        self.view.setReadOnly(True)
        self.view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.view.setAccessibleName(tr("The whole description"))
        layout.addWidget(self.view, 1)
        self.lacking = plain_label(role="secondary", selectable=True)
        self.lacking.setAccessibleName(tr("What fixes it"))
        self.lacking.hide()
        layout.addWidget(widgets.bounded(self.lacking, lines=10))  # (a long list of lines scrolls)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.fix_button = buttons.addButton(tr("Fix…"), QDialogButtonBox.ButtonRole.ActionRole)
        self.fix_button.setToolTip(safe_tooltip(tr(
            "Everything the start lacks on its host is listed in one question - Fix all, Choose…, Cancel -, what "
            "you choose is made there, and the board is checked again. Nothing is started.")))
        self.fix_button.clicked.connect(lambda: self.fix())
        self.fix_button.hide()
        # (what needs root: its commands in a terminal tab on the board's host, then the plan read again - audit r3
        # A8: "Not done for you: · … (command)" with the command only to copy)
        self.root_button = buttons.addButton(tr("Run in a terminal…"), QDialogButtonBox.ButtonRole.ActionRole)
        self.root_button.clicked.connect(lambda: self.run_others())
        self.root_button.hide()
        self.part_button = buttons.addButton(tr("Show the part"), QDialogButtonBox.ButtonRole.ActionRole)
        self.part_button.clicked.connect(lambda: self.show_part())
        self.part_button.setVisible(node is not None and node in page.items)
        copy = buttons.addButton(tr("Copy all"), QDialogButtonBox.ButtonRole.ActionRole)
        copy.clicked.connect(lambda: QApplication.clipboard().setText(self.view.toPlainText()))
        buttons.rejected.connect(self.close)
        layout.addWidget(buttons)
        self.resize(680, 360)
        if launcher:
            self.read_plan()

    def read_plan(self):
        """What the start lacks on the board's host (its sandbox-ai's own plan), read in the background."""
        page = self.page
        host = page.host()
        if not callable(getattr(page.sai, "host_fix_plan", None)) or any(
                B.PLACEHOLDER.search(str(token)) for token in page.prerequisite_plan_argv()):
            return
        self.lacking.setText(tr("Looking on this computer for what fixes it…") if host == LOCAL else
                             tr("Looking on {host} for what fixes it…", host=printable(host)))
        self.lacking.show()
        state = page.board.state()

        def read(plan, error):
            if error is not None:
                # (no plan: a refusal no fix lifts - the board itself must change -, or a host too old for one)
                applog.log("INFO", "board", "the problem's window: no fix plan for this board ("
                           + applog.error_text(error)[:300] + ")")
                plan = None
            if page.board.state() != state or page.host() != host:  # (no plan for this board: not "no fix")
                self.lacking.setText(tr("The board changed while this was read: open the problem again."))
                return
            self.show_plan(plan)
        background(page.sai.host_fix_plan, host, page.prerequisite_agent(), list(page.prerequisite_plan_argv()),
                   owner=self, timeout=180, done=read,
                   what=f"what the board's start lacks on {host} (its fix plan), for the problem's window")

    def show_plan(self, plan):
        """PLAN's fixes below the description: what sandbox-ai would do (Fix… then), what it only shows."""
        from .prerequisites import fix_text
        self.plan = plan
        offered, others = problem_fixes(plan)
        lines = []
        if offered:
            lines.append(tr("What the start lacks, and what Fix… does after your yes:"))
            lines += [f"{number}. {printable(fix_text(item))}" for number, item in enumerate(offered, 1)]
        if others:
            lines.append(tr("Not done for you:"))
            lines += ["· " + tr("{missing}: {why}", missing=printable(item.get("missing") or "?"),
                                why=printable(item.get("why") or "")) + (f" ({printable(item['command'])})"
                                                                         if item.get("command") and
                                                                         item.get("verdict") != "refused" else "")
                      for item in others]
        if not lines:
            lines.append(tr("sandbox-ai has no fix of its own for this: change the board as the description says."))
        self.lacking.setText("\n".join(lines))
        self.lacking.show()
        self.fix_button.setVisible(bool(offered) or bool(self.page.fixable_itself()))
        from . import root_fix
        runs = [item for item in others if root_fix.runnable(item)]
        self.root_button.setVisible(bool(runs))
        self.root_button.setToolTip(safe_tooltip(tr(
            "Runs what is not done for you in a terminal tab on the board's host (sudo asks there), then looks "
            "again: {what}", what="; ".join(printable(item.get("missing") or "?") for item in runs))))

    def run_others(self):
        """The fixes sandbox-ai only shows (root's), all in one terminal tab on the board's host after one question;
        once they ended well the plan is read again."""
        from . import root_fix
        _offered, others = problem_fixes(self.plan)
        runs = [item for item in others if root_fix.runnable(item)]
        if not runs:
            return False
        commands = [command for item in runs for command in item["commands"]]
        return root_fix.run(self, self.page.sai, self.page.host(), commands, tr("Fix"),
                            what="\n".join("· " + printable(item.get("missing") or "?") for item in runs),
                            ended=lambda status: status == 0 and alive(self) and self.read_plan())

    def fix(self):
        page = self.page
        self.close()
        page.fix_missing()

    def show_part(self):
        self.page.show_node(self.node)


class BoardProblems:
    """BoardPage's part: its problems on one line each, their window, and Fix…."""

    def problems_init(self):
        """The findings list and the verdict: one line each, the whole text in the tooltip, the window on a double
        click and as Details… of the context menu."""
        one_line(self.findings)
        self.verdict.details = self.verdict_details

    def finding_entries(self):
        """The findings list's context menu: what a double click does, and the part it is about."""
        item = self.findings.currentItem()
        about_part = item is not None and item.data(Qt.ItemDataRole.UserRole) in self.items
        return [(tr("Details…"), item is not None, tr("No finding is chosen"), lambda: self.finding_details(item)),
                (tr("Show the part"), about_part, tr("Not about a part"), lambda: self.finding_clicked(item))]

    def finding_text(self, item):
        """The whole text of a finding's row (its tooltip: the row itself is cut to the list's width)."""
        return str(item.data(Qt.ItemDataRole.UserRole + 1) or item.text())

    def finding_details(self, item):
        """The window of the finding ITEM (a double click): its whole text, its part, and what fixes it where the
        launcher's check refused it."""
        if item is None:
            return None
        text = self.finding_text(item)
        launcher = text[2:] in {problem.text for problem in getattr(self, "launcher_found", [])}
        return self.problem_window(text[2:] if text[:2] in ("✘ ", "! ", "▼ ", "▽ ", "✔ ", "· ") else text,
                                   item.data(Qt.ItemDataRole.UserRole), launcher)

    def verdict_details(self):
        """The window of the launcher's verdict (a double click on the line under the board): its whole text, and
        what fixes it when it refused."""
        if not self.verdict.text():
            return None
        refusal, state, host = getattr(self, "launcher_refusal", (None, None, None))
        refused = bool(refusal) and state == self.board.state() and host == self.host()
        return self.problem_window(self.verdict.whole_text(), None, refused or bool(self.prerequisite_refused()))

    def problem_window(self, text, node=None, launcher=False):
        """ProblemDetails for TEXT, shown; kept as self.problem_details (the last one opened)."""
        window = ProblemDetails(self, printable_text(text), node, launcher)
        self.problem_details = window
        applog.log("INFO", "board", "the window of a problem: " + applog.redact(" ".join(str(text).split()))[:300])
        window.show()
        return window

    def show_node(self, node_id):
        """The part NODE_ID selected and in view (a finding's part)."""
        if node_id in self.items:
            self.scene.clearSelection()
            self.items[node_id].setSelected(True)
            self.view.centerOn(self.items[node_id])

    def prerequisite_refused(self):
        """The launcher's last check refused this very board on this host: its refusal (a --mount whose folder is
        not there, a service's image not built, ...) or what it found about the MCP servers."""
        if B.team_node(self.board) is not None or getattr(self, "launcher_unanswered", False):
            # (a team: each member's own verdict holds it back, in team start's; a host that does not answer: no
            # refusal of its launcher - Start says so after one more try)
            return False
        state, host = self.board.state(), self.host()
        refusal, refused_state, refused_host = getattr(self, "launcher_refusal", (None, None, None))
        if refusal and refused_state == state and refused_host == host:
            return True
        return bool(getattr(self, "launcher_found", None)) and getattr(self, "launcher_state", None) == state

    def prerequisite_plan_argv(self):
        """The options the launcher's fix plan is asked for: the board's start without the MCP servers the project
        itself defines (B.check_argv: they come from its project file, which a board start with them reads)."""
        return B.check_argv(self.sai, self.board, local=self.host() == LOCAL)

    def offered_lacking(self, message, found):
        """What the launcher's refusal MESSAGE (backend.Refusal: its fixes) says is not there that a start offers to
        make - a --mount's folder, a service's image of sandbox-ai's own, ... -, or the MCP servers its host has not
        (FOUND: B.launcher_problems) that are added from their catalogs; "" when it refused for anything else. A
        secret (asked in a field of its own: Keep the key…) and a choice between ways to start are not this."""
        fixes = [fix for fix in getattr(message, "fixes", ()) or () if fix.get("verdict") == "offered"
                 and fix.get("needed") and not fix.get("options") and not fix.get("choice")
                 and not fix.get("terminal")]
        if fixes:
            return lacking_text(fixes)
        errors = [problem for problem in found or [] if problem.level == "error"]
        if errors and self.unknown_servers_only(errors):
            names = B.unknown_servers(problem.text for problem in errors)
            return tr("the MCP servers {names} are not added on this computer", names=printable(", ".join(names))) \
                if self.host() == LOCAL else tr("the MCP servers {names} are not added on {host}",
                                                names=printable(", ".join(names)), host=printable(self.host()))
        return ""

    def adopt_refused_servers(self):
        """The MCP parts the launcher's last check of this board refused as unknown that the project file of the
        board's folder defines (this machine's, trusted): marked as the project's own, so that Start takes them
        from that file (start_from_project_file) instead of naming them to a start that reads no project file. The
        board is checked again. [names] marked."""
        if self.host() != LOCAL or not self.directory or getattr(self, "launcher_state", None) != self.board.state():
            return []
        refused = B.unknown_servers(problem.text for problem in getattr(self, "launcher_found", []))
        marked = B.adopt_project_servers(self.sai, self.board, self.directory, refused) if refused else []
        if marked:
            applog.log("INFO", "board", f"the MCP servers {printable(', '.join(marked))} the launcher did not know "
                                        f"are defined by the project file of {printable(self.directory)}: taken as "
                                        "the project's own")
            self.show_notice(tr("The MCP servers {names} are defined by this project's file: the start reads them "
                                "from it.", names=printable(", ".join(marked))))
            self.refresh()
            self.check_timer.start(0)
        return marked

    def fixable_itself(self):
        """What this page's own check provides of what the launcher's last check refused: the MCP servers its host
        has not (added from their catalogs, asked first), in words; "" for nothing."""
        found = [problem for problem in getattr(self, "launcher_found", []) if problem.level == "error"]
        return tr("MCP servers") if found and self.unknown_servers_only(found) else ""

    def fix_missing(self):
        """Fix…: everything the board's start lacks on its host - read there at once (the launcher's plan with what
        this page looks for itself) - asked about in the one question, made, and the board checked again. Nothing
        starts. True while that is under way."""
        applog.log("INFO", "board", f"Fix…: what the board's start lacks on {printable(self.host())} is read, asked "
                                    "about and made; the board is checked again then")
        if B.placeholders(self.board) and not self.fill_in():
            self.say_left_to_fill()
            return False
        if self.check_prerequisites(why="fix"):  # (what it made is checked again: prerequisites_made)
            return True
        self.show_notice(tr("Nothing sandbox-ai can make is missing for this board: see the launcher's verdict."))
        self.check()
        return False
