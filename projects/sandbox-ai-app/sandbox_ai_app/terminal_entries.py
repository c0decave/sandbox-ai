"""The entries of a terminal tab's right-click menu that act on its session (TerminalsPage.tab_actions): Show on the
Board, Operator mode, Browser, ARTEX console, File manager, Notes, Edit project file, New from this sandbox, Logs, Open shell, Session
HOST Shell, Add folder, While it runs, Security mode. Each is (text, enabled, why, callback) - greyed out with its reason
where the session or the window cannot do it. A mixin of TerminalsPage, moved out of terminal.py to keep it under
the size limit; no behaviour of its own."""
from __future__ import annotations

from .i18n import tr


class TabEntries:
    def board_entry(self, instance):
        """The tab menu's "Show on the Board" (user 2026-11-24): the Board with this tab's session - its project's tab
        and board, its Agent part selected (the window: board_request; board_follow.show)."""
        from . import board_follow
        why = tr("Not a session the app knows (yet): see Sessions") \
            if getattr(self, "board_request", None) is None or instance is None else board_follow.why_not(instance)
        return (tr("Show on the Board"), why is None, why, lambda: self.board_request(instance))

    def operator_entry(self, instance):
        """The tab menu's "Operator mode" (user 2026-11-24): this tab's sandbox in a window of its own (the window:
        operator_request; operator_window.py)."""
        from . import operator_window
        why = tr("Not a session the app knows (yet): see Sessions") \
            if getattr(self, "operator_request", None) is None or instance is None else operator_window.why_not(instance)
        return (tr("Operator mode"), why is None, why, lambda: self.operator_request(instance))

    def browser_entry(self, instance):
        """The tab menu's "Browser ▸" (user 2026-11-29: "you cannot choose the browser in Terminals yet"): this tab's
        sandbox's browser - Open (or Start: which browser opens now is asked), Reconnect, Other browser…, Stop - the
        Sessions page's own (SandboxesPage.browser_group); None when the app does not know the start."""
        page = self.sessions_page() if self.sessions_page is not None else None
        if instance is None or page is None or not hasattr(page, "browser_group"):
            return None
        return page.browser_group(instance)

    def artex_entry(self, instance):
        """The tab menu's "ARTEX console…" (review round 4 of 0.2.84): the Sessions page's own (artex_entry), for a
        session with ARTEX; None otherwise, or when the app does not know the start."""
        page = self.sessions_page() if self.sessions_page is not None else None
        if instance is None or page is None or not hasattr(page, "artex_entry"):
            return None
        return page.artex_entry(instance)

    def files_entry(self, instance):
        """The tab menu's "File manager": the session's folders (its workspaces, HOME, run directory), each opening the
        Files page there - the Sessions page's Look inside › Open in the file manager (folders_menu_request, user
        2026-11-25); without it, the Files page on the session's folder (its workspace; on a host, over SSH)."""
        request = getattr(self, "folders_menu_request", None)
        if request is not None and instance is not None:
            return request(instance)
        record = instance.record if instance is not None and isinstance(instance.record, dict) else {}
        folder = record.get("workspace") or (instance.project if instance is not None else "")
        why = None if folder and getattr(self, "files_request", None) is not None else \
            tr("Not a session the app knows (yet), or no folder of it: see Sessions")
        return (tr("File manager"), why is None, why, lambda: self.files_request(instance))

    def notes_entry(self, instance):
        """The tab menu's "Notes…" (user 2026-11-29): the session's notes, Markdown, each sendable to its agents
        (the window: notes_request; notes.py)."""
        request = getattr(self, "notes_request", None)
        why = None if request is not None and instance is not None else \
            tr("Not a session the app knows (yet): see Sessions")
        return (tr("Notes…"), why is None, why, lambda: request(instance))

    def project_file_entry(self, instance):
        """The tab menu's "Edit project file…" (user 2026-12-12): the session's .sandbox-ai.json in the editor with the
        parser and the completion, restart offered after a save (the window: project_file_request; project_editor.py)."""
        from . import project_editor
        request = getattr(self, "project_file_request", None)
        why = tr("Not a session the app knows (yet): see Sessions") if request is None or instance is None else \
            project_editor.why_not(instance)
        return (tr("Edit project file (.sandbox-ai.json)…"), why is None, why,
                (lambda: request(instance)) if request is not None else None)

    def new_from_entry(self, instance):
        """The tab menu's "New from this sandbox" submenu: a new sandbox with this session's settings, a new project on
        the Board from it, a preset of yours - the Sessions page's own (the window builds it: new_from_menu_request)."""
        request = getattr(self, "new_from_menu_request", None)
        if request is None or instance is None:
            return (tr("New from this sandbox"), False, tr("Not a session the app knows (yet): see Sessions"), None)
        return request(instance)

    def logs_entry(self, instance):
        """The tab menu's "Logs" submenu (user 2026-11-25): the session's own logs, each in a log viewer - the
        Sessions page's Look inside › Logs for it (the window builds it: logs_menu_request)."""
        request = getattr(self, "logs_menu_request", None)
        if request is None or instance is None:
            return (tr("Logs"), False, tr("Not a session the app knows (yet): see Sessions"), None)
        return request(instance)

    def shell_entry(self, instance):
        """The tab menu's "Open shell" (user 2026-11-19): a shell in the session's sandbox under the agent's rules
        (`sandbox-ai shell NAME`; on a host over SSH) in a tab of its own - the Sessions page's Shell; while it runs."""
        running = instance is not None and instance.state == "running"
        why = None if running and getattr(self, "shell_request", None) is not None else \
            tr("Only while the session runs (a session the app knows: see Sessions)")
        return (tr("Open shell"), why is None, why, lambda: self.shell_request(instance))

    def host_shell_entry(self, instance, view=None, own=False):
        """The menus' "Session HOST Shell" (user 2026-12-05): a shell OUTSIDE the sandbox, on the host where it runs,
        in the folder its process is in (host_shell.py) - a tab that can be undocked into a window; while it runs."""
        return self.host_shells.entry(instance, view, own)

    def run_menu(self, instance):
        """The tab menu's "While it runs" submenu (user 2026-11-19): the Sessions page's actions for a running start -
        Allow…, Revoke…, What it may reach…, the connection log, devices, workspaces, MCP servers, skills and
        plugins, limits, rules, the browser - for this tab's session (the window builds it: run_menu_request), or
        None (no window, a start the app does not know)."""
        request = getattr(self, "run_menu_request", None)
        return request(self, instance) if request is not None and instance is not None else None

    def mode_menu(self, instance):
        """The tab menu's "Security mode" submenu (user 2026-11-24): the session's security mode set anew while it
        runs, or with a restart - the five modes, the one that holds ticked, each once more "and restart" (the window
        builds it: mode_menu_request, the Sessions page's own), or None (no window, a start the app does not know)."""
        request = getattr(self, "mode_menu_request", None)
        return request(self, instance) if request is not None and instance is not None else None

    def workspace_entry(self, instance):
        """The tab menu's "Add folder…" (user 2026-11-19): a folder of this machine, of the session's host or of another
        machine (sshfs) mounted into the running session - the Sessions page's Add workspace… for it."""
        running = instance is not None and instance.state == "running"
        why = None if running and getattr(self, "workspace_request", None) is not None else \
            tr("Only while the session runs (a session the app knows: see Sessions)")
        return (tr("Add folder…"), why is None, why, lambda: self.workspace_request(instance))
