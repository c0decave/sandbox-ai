"""The icons of the terminal tabs (user 2026-12-15): what a tab is, and where it runs.

KIND - the drawing: an agent (a start, a session's or an agent's terminal): a robot face; a shell in a sandbox: ">_";
a host shell (outside the sandbox, with all your rights): ">_" in the theme's warning red (theme.color("bad")); a
browser: a globe; a login or logout helper (`sandbox-ai login AGENT [--logout]`): a key; "Preparing the start": a
cog; any other command (a build, an update, an operator's window ...): a window. PLACE - behind it: nothing on this
machine; on another host a SERVER (a machine of the local network) or a CLOUD (host_places: by the host's address,
or as its choice on the Hosts page says). The drawings are button_icons' (SVGS "tab-KIND[-server|-cloud]"), in the
theme's text colour; the agent's state stays in the tab's text and its question mark, never in the icon's colour.
TerminalsPage.mark_where sets the icon, and only when it is another one; a terminal tab's tooltip begins with the kind (a browser
tab and a host shell keep their own words), and its accessible description says kind and place. No Qt widgets here."""
from __future__ import annotations

import os

from . import button_icons, terminal_text, theme
from .i18n import N_, tr

KINDS = ("agent", "shell", "host_shell", "browser", "login", "prepare", "window")
HERE = "here"
PLACES = (HERE, "server", "cloud")
SIZE = 16  # px: the tab bar's icon size
KIND_WORDS = {"agent": N_("Agent"), "shell": N_("Shell in the sandbox"), "host_shell": N_("Host shell"),
              "browser": N_("Browser"), "login": N_("Sign-in"), "prepare": N_("Preparing the start"),
              "window": N_("Command")}
LAUNCHERS = ("main.py", "sandbox-ai")


def key(kind, place=HERE):
    """The key of button_icons.SVGS: tab-KIND, tab-KIND-server, tab-KIND-cloud."""
    return "tab-" + kind.replace("_", "-") + ("" if place == HERE else "-" + place)


def kind_of(words, prepare=False):
    """The kind of a tab whose command is WORDS (`sandbox-ai ...`'s words: a command here, or what an SSH terminal runs
    on a host - terminal.remote_words; empty for any other command). PREPARE: it is the tab Preparing the start."""
    if prepare:
        return "prepare"
    words = [str(word) for word in words or ()]
    at = next((i + 1 for i, word in enumerate(words) if os.path.basename(word) in LAUNCHERS), None)
    sub = words[at] if at is not None and at < len(words) else None
    if sub == "login":
        return "login"
    if sub == "shell":
        return "shell"
    if sub == "attach" or (sub == "session" and at + 1 < len(words) and words[at + 1] == "attach"):
        return "agent"
    if terminal_text.start_agent(words) is not None:
        return "agent"
    return "window"


def tint(kind):
    """The colour of the drawing: the theme's text colour; a host shell's the warning red."""
    return theme.color("bad") if kind == "host_shell" else theme.colors()["text"]


def icon(kind, place=HERE):
    """The QIcon of KIND at PLACE in its colour now (kept by button_icons: the same object while nothing changes)."""
    return button_icons.icon(key(kind, place), tint(kind), SIZE)


def label(kind):
    return tr(KIND_WORDS.get(kind, KIND_WORDS["window"]))


def head(kind):
    """The words a tab's tooltip begins with: the kind."""
    return tr("{kind}: ", kind=label(kind))


def description(kind, host=None, place=HERE):
    """What a screen reader says of the tab (its accessible description): kind and place."""
    if host is None or place == HERE:
        return tr("{kind}, on this computer", kind=label(kind))
    if place == "cloud":
        return tr("{kind}, on {host} (a cloud)", kind=label(kind), host=host)
    return tr("{kind}, on {host} (a server)", kind=label(kind), host=host)
