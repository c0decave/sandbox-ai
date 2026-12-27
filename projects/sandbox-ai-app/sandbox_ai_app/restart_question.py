"""The one restart question of the app: a component that a running session can only get with a restart.

sandbox-ai's refusal names the exact new start (`sandbox-ai resume NAME --restart OPTION...`: checked as a new start
first, a start that would fail leaves the session running; its HOME and conversation are kept). Wherever the app
refuses a component for a running session, it asks this one question - "NAME needs a restart for X: restart it now
with X? Its state is kept; the agent continues." - and runs that command in a terminal tab when the human says yes
(asked first: ask_first's "start-restart"). Security-critical options get the same question, never a live shortcut.
"""
from __future__ import annotations

import re

from . import backend, team_build
from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import ask_first

LOCAL = "local"
ASK = object()  # a value the human gives when it is asked for (a VPN profile, an identity, a size, a GPU's kind)
# Why a start option is a restart for a running sandbox, in one clause (docs/design/runtime-components.md; sandbox-ai's
# session_parts.RESTART says the same in English: tests/test_restart_everywhere.py compares them).
WHY = {
    "--gui": N_("the agent's display is fixed at its start"),
    "--gui-screen": N_("the agent's display is fixed at its start"),
    "--gui-vnc": N_("the agent's display is fixed at its start"),
    "--gui-wayland": N_("it opens your desktop's compositor to the sandbox (security)"),
    "--audio": N_("sound needs another image"),
    "--gpu": N_("a GPU's driver libraries are set when the container is made"),
    "--vpn": N_("connections made before the tunnel would have left outside it (security)"),
    "--vpn-check": N_("connections made before the tunnel would have left outside it (security)"),
    "--vpn-bypass-host-ports": N_("it is a way past the tunnel (security)"),
    "--vpn-bypass-tcp": N_("it is a way past the tunnel (security)"),
    "--cairn": N_("Cairn's workers get their setup at their start"),
    "--artex": N_("ARTEX's console is forwarded by the start's launcher"),
    "--artex-data": N_("ARTEX's console is forwarded by the start's launcher"),
    "--artex-port": N_("ARTEX's console is forwarded by the start's launcher"),
    "--tmp-size": N_("a larger /tmp is not certain in every mount namespace the agent sees"),
    "--nested-containers": N_("user namespaces and a seccomp filter are set before the agent (security)"),
    "--identity": N_("commits before and after would carry different names"),
    "--git-identity": N_("commits before and after would carry different names"),
    "--env": N_("the agent's environment is fixed at its start"),
    "--publish": N_("the proxy's registry logins are set at its start"),
    "--no-inspect": N_("it takes a host out of the proxy's rules and checks (security)"),
    "--no-proxy": N_("it takes every connection out of the proxy's rules and checks (security)"),
    "--mount": N_("a folder at a path of your choice needs the agent's mounts at its start (workspace add: "
                  "/workspaces)"),
    "--mcp-service": N_("the link to a service is made when the run starts"),
}
# What Restart with… offers for a running session (the Sessions page, its right click, a terminal tab's menu, the
# Operator): (key, what in words, option, value - None for a flag, ASK when the human gives it).
COMPONENTS = (
    ("display", N_("A display for GUI programs (--gui)"), "--gui", None),
    ("sound", N_("Sound inside the sandbox (--audio virtual)"), "--audio", "virtual"),
    ("gpu", N_("A GPU (--gpu nvidia or rocm)…"), "--gpu", ASK),
    ("vpn", N_("A VPN or Tor profile in front (--vpn)…"), "--vpn", ASK),
    ("cairn", N_("Cairn's board (--cairn)"), "--cairn", None),
    ("artex", N_("ARTEX (--artex)"), "--artex", None),
    ("tmp", N_("A larger /tmp (--tmp-size)…"), "--tmp-size", ASK),
    ("nested", N_("Containers inside the sandbox (--nested-containers)"), "--nested-containers", None),
    ("identity", N_("An identity (--identity)…"), "--identity", ASK),
    ("publish", N_("Publish logins (--publish)…"), "--publish", ASK),
)
ASKED = {"--gpu": (N_("Which GPU?"), ("nvidia", "rocm")), "--vpn": (N_("Which VPN or Tor profile (sandbox-ai vpn list)?"),
                                                                     None),
         "--tmp-size": (N_("How large (e.g. 8g)?"), None), "--identity": (N_("Which identity (sandbox-ai identities)?"),
                                                                         None),
         "--publish": (N_("Which kinds (e.g. npm,pypi)?"), None)}
VALUE = r"[A-Za-z0-9][A-Za-z0-9_.,@+-]{0,127}"


def checked_words(name, words):
    """WORDS (after sandbox-ai) when they are a restart of a session (resume START --restart ...: START as sandbox-ai
    named the session NAME, which may be its key on a host), else None."""
    words = [str(word) for word in words or []]
    if any("\n" in word or "\0" in word for word in words):
        return None
    if len(words) == 5 and words[:2] == ["mcp", "attach"] and words[4] == "--restart" and \
            backend.valid_run(words[3]) and re.fullmatch(VALUE, words[2]):
        # (mcp attach SERVER START --restart: a running start on macOS takes an MCP server only with a restart -
        # audit r3 R3; the server is saved for it and it starts again)
        return words
    if len(words) < 3 or words[0] != "resume" or words[2] != "--restart" or not backend.valid_run(words[1]):
        return None
    return words


def name_of(words, default=None):
    """The session a restart's WORDS name (resume START --restart ...; mcp attach SERVER START --restart)."""
    words = [str(word) for word in words or []]
    if words[:2] == ["mcp", "attach"]:
        return words[3] if len(words) > 3 else default
    return words[1] if len(words) > 1 else default


def options_of(words):
    """The options a restart's WORDS add to the start (none for mcp attach: the server is saved, not an option)."""
    return [] if list(words[:2]) == ["mcp", "attach"] else list(words[3:])


def what_of(words):
    """The options a restart adds (and drops), in words: "--browser chromium", "--vpn work"."""
    if list(words[:2]) == ["mcp", "attach"]:
        return tr("the MCP server {name}", name=printable(words[2]))
    return " ".join(words[3:]) or tr("its options as they are now")


def question(name, what):
    return tr("{name} needs a restart for {what}: restart it now with {what}? Its state is kept; the agent continues.",
              name=printable(name), what=printable(what))


def restart_in_tab(page, sai, host, name, words):
    """The restart WORDS of the session NAME on HOST in a terminal tab of PAGE - after what the start names (its saved
    options, and the options WORDS add) that HOST keeps no secret of was asked about (secret_copy: copied from this
    machine on a yes). The tab opens at once when there is nothing to ask."""
    def run():
        argv = sai.command(*words) if host == LOCAL else sai.host_terminal(host, *words)
        # Other agents beside its lead (added now, or saved with --with): their team image is built first where the
        # host lacks it (team_build: read in the background, asked, one tab).
        return team_build.restart(page, sai, host, name, team_build.with_values(options_of(words)), argv,
                                  lambda argv: page.terminal(argv, tr("restart: {name}", name=printable(name)),
                                                             embedded=True))
    from . import secret_copy, widgets
    if not secret_copy.gate(page, host, options_of(words), run, runner=lambda *args, **kwargs: widgets.background(
            *args, **kwargs), saved=name):
        run()


def offer_restart(page, sai, host, name, words, why=None, title=None, what=None, ask=None):
    """Ask the one restart question for the session NAME on HOST (WORDS: sandbox-ai's restart, after sandbox-ai; WHY:
    its refusal, shown below the question; WHAT: the component in words, else the options WORDS add) and, on yes, run
    the restart in a terminal tab of PAGE. ASK: the confirmation (widgets.ask_first, as the caller has it). True when
    it was started."""
    words = checked_words(name, words)
    if words is None:
        return False
    from . import canary_pause
    if canary_pause.instead(page, sai, host, name, lambda: restart_in_tab(page, sai, host, name, words)):
        return True  # (a canary paused it: its own question, never this one)
    text = question(name, what or what_of(words))
    if why:
        text += "\n\n" + printable_text(str(why))
    if not (ask or ask_first)(page, "start-restart", title or tr("Restart with it"), text, tr("Restart with it")):
        return False
    restart_in_tab(page, sai, host, name, words)
    return True


def newer_image(instance):
    """Whether INSTANCE (a running or paused start) runs on an older image than its name has now (sandbox-ai list
    --json "older_image": built anew since it started): a restart takes the newer one."""
    record = getattr(instance, "record", None)
    return isinstance(record, dict) and record.get("older_image") is True and \
        getattr(instance, "state", None) in ("running", "paused")


def restart_now(page, sai, host, name, ask=None):
    """Restart (the Sessions page, user 2026-11-30): the session NAME on HOST started again as it is - `sandbox-ai
    resume NAME --restart` in a terminal tab of PAGE, asked first (start-restart). True when it was started."""
    words = checked_words(name, ["resume", str(name), "--restart"])
    if words is None:
        return False
    from . import canary_pause
    if canary_pause.instead(page, sai, host, name, lambda: restart_in_tab(page, sai, host, name, words)):
        return True  # (a canary paused it: its own question, never this one)
    text = tr("Restart {name} now? Its sandbox starts again and everything in it is set up anew - network, proxy, "
              "privacy check, MCP servers, services; what runs in it ends. Its state is kept and the agent continues "
              "its conversation.", name=printable(name))
    if not (ask or ask_first)(page, "start-restart", tr("Restart {name}", name=printable(name)), text, tr("Restart")):
        return False
    restart_in_tab(page, sai, host, name, words)
    return True


def why_of(option):
    """OPTION's reason in one clause (translated), or ""."""
    return tr(WHY[option]) if option in WHY else ""


def restart_option(page, sai, host, name, option, value=None, title=None, ask=None):
    """The one restart question for OPTION [VALUE] of the running session NAME on HOST, with its reason (WHY):
    `sandbox-ai resume NAME --restart OPTION [VALUE]`. True when the restart was started."""
    import re
    if value is not None and not re.fullmatch(VALUE, str(value)):
        return False
    words = ["resume", str(name), "--restart", option, *([str(value)] if value is not None else [])]
    return offer_restart(page, sai, host, name, words, why=why_of(option), title=title, ask=ask)


def restart_with(page, sai, host, name, key=None, ask=None, value=None):
    """Restart with…: one of COMPONENTS (KEY, else chosen) for the running session NAME on HOST, its value asked
    where it has one (VALUE: given already), then the one restart question. True when the restart was started."""
    from PySide6.QtWidgets import QInputDialog
    from .widgets import choose
    if key is None:
        key = choose(page, tr("Restart with…"), tr("{name} gets these only with a restart (its state is kept; the agent "
                                                   "continues). Which one?", name=printable(name)),
                     [(k, tr(text)) for k, text, _, _ in COMPONENTS])
    found = next((c for c in COMPONENTS if c[0] == key), None)
    if found is None:
        return False
    _, text, option, wanted = found
    if wanted is ASK and value is None:
        question, choices = ASKED[option]
        if choices:
            value, ok = QInputDialog.getItem(page, tr(text), tr(question), list(choices), 0, False)
        else:
            value, ok = QInputDialog.getText(page, tr(text), tr(question))
        value = str(value or "").strip()
        if not ok or not value:
            return False
    elif wanted is not ASK:
        value = wanted
    return restart_option(page, sai, host, name, option, value, title=tr("Restart with…"), ask=ask)
