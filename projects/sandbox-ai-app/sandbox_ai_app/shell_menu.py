"""The wand menu of an agent's tab (user 2026-12-17: the two ">_" buttons right of the tab's name became one magic wand
with a drop-down): a shell in the sandbox, a shell on the host (its ">_" in the warning red, as the red button was), the
app's file manager at the session's /work and at its HOME - and, from terminal_panes.py, the splits of the terminal.

The entries are built here once for every place that offers them: the wand's menu (host_shell.ShellStrip), the tab's
right-click menu and the terminal's. Each is (text, enabled, why, callback, tip, icon) for widgets.context_menu: a
greyed-out entry says why in its tooltip (a session that does not run, a host whose sandbox-ai is too old, no folder).
No Qt widgets here except the icons."""
from __future__ import annotations

from . import button_icons, terminal_panes, theme
from .i18n import tr

WAND_KEY = "Ctrl+Shift+T"  # the page's: the wand's menu of the current tab (no other key of the app or the terminal)
ICON = 16  # px of a menu entry's icon


def shell_icon(host):
    """The ">_" of an entry: in the theme's warning red for a shell on the host, else in the text colour."""
    return button_icons.icon("shell", theme.color("bad") if host else theme.colors()["text"], ICON)


def sessions_of(page):
    """The Sessions page of the window (None: an app of terminals only)."""
    found = getattr(page, "sessions_page", None)
    return found() if callable(found) else None


def folder_why(page, instance):
    """Why the file manager cannot open a folder of INSTANCE's session now, or None."""
    sessions = sessions_of(page)
    if instance is None or sessions is None:
        return tr("Not a session the app knows (yet): see Sessions")
    if not hasattr(sessions, "read_folders") or getattr(sessions, "folder_request", None) is None:
        return tr("Not available here")
    if not sessions.has_folders(instance):
        return tr("It ended: History… shows what happened to it.") if str(instance.key).startswith("ended:") else \
            tr("It has not registered with sandbox-ai (yet).")
    return None


def open_folder(page, instance, kind):
    """The file manager on the folder of KIND ("workspace": the session's /work, "home": its HOME) of INSTANCE: read
    in the background first when it is not known yet (the Sessions page's own list, folders_group). Not there: the
    status line says why - the reason first."""
    sessions = sessions_of(page)
    if folder_why(page, instance) is not None:
        return

    def go():
        known = sessions.folders_known.get(instance.key)
        found = known[1] if known else []
        item = next((one for one in found if one.get("kind") == kind), None)
        if known is None or known[2] is not None or item is None or not item.get("path"):
            why = sessions.FOLDER_WHY.get(item.get("why")) if item else None
            page.status_line(tr("No file manager: {why}", why=tr(why) if why else tr("Not there.")))
            return
        sessions.open_folder(instance, item["path"])
    if sessions.folders_known.get(instance.key) is None:
        sessions.read_folders(instance)
        sessions.folders_waiting.setdefault(instance.key, []).append(go)
        page.status_line(tr("Reading its folders…"))
        return
    go()


def entries(page, view):
    """The wand's entries for the agent tab VIEW: the two shells, a separator, the two file managers - then, when
    terminal_panes is there, a separator and the splits."""
    instance = page.instance_of(view)
    shells = page.host_shells
    sandbox_text, sandbox_on, sandbox_why, sandbox_act = shells.sandbox_entry(instance, view)
    host_text, host_on, host_why, host_act = shells.entry(instance, view)
    why = folder_why(page, instance)
    found = [
        (tr("Shell in the sandbox"), sandbox_on, sandbox_why, sandbox_act,
         tr("Opens `sandbox-ai shell` for this session inside this tab: in the sandbox, under the agent's rules"),
         shell_icon(False)),
        (tr("Shell on the host"), host_on, host_why, host_act,
         tr("Opens a shell on the host inside this tab: outside the sandbox, with all your rights"),
         shell_icon(True)),
        None,
        (tr("File manager: /work"), why is None, why, lambda: open_folder(page, instance, "workspace"),
         tr("The file manager at the session's /work (its first workspace)"), button_icons.icon(
             "files", theme.colors()["text"], ICON)),
        (tr("File manager: ~/"), why is None, why, lambda: open_folder(page, instance, "home"),
         tr("The file manager at the session's HOME"), button_icons.icon("files", theme.colors()["text"], ICON)),
    ]
    panes = terminal_panes.entries(page, view)
    return found + ([None, *panes] if panes else [])
