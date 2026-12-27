"""The team image a restart with another agent needs, built first when its host lacks it (user 2026-12-21: "agents add
NAME opencode" ended in "localhost/team-sandbox:latest: image not known" and nothing was restarted - "soll Team gebaut
werden -> bauen").

Before the app restarts a session with agents beside its lead (Agents › Add agent… with a restart, the Operator's
restart offer, a restart with --with), it asks the session's host - its own launcher, `LEAD --with AGENTS --fix-plan` -
whether the team image of the lead and all its agents (its saved --with and the new ones) is there. Missing: one short
question, and on yes the build and then the restart in one terminal tab - the restart only after a build that ended
well (a host whose sandbox-ai does not build it itself, 0.2.85, gets it too); a failed build leaves the session running
as it was and says so. There, or not to be told (an older host, no answer): the restart as it was, nothing asked.
"""
from __future__ import annotations

import shlex

from . import applog
from .files import printable
from .i18n import tr
from .widgets import ask_first, background

LOCAL = "local"


def with_values(options):
    """The agents the --with options of OPTIONS (long forms, "--with X,Y" or "--with=X,Y") name, in order."""
    found, words = [], [str(word) for word in options or []]
    for index, word in enumerate(words):
        value = word.partition("=")[2] if word.startswith("--with=") else (
            words[index + 1] if word == "--with" and index + 1 < len(words) else None)
        if value:
            found += [agent for agent in value.split(",") if agent]
    return found


def team_of(lead, saved, adding):
    """[LEAD, its other agents] of a restart: the agents its SAVED options (session options' answer) start beside
    LEAD and the ones ADDING brings, each once; None without a lead or without another agent."""
    if not lead:
        return None
    options = (saved or {}).get("options") if isinstance(saved, dict) else None
    team = list(dict.fromkeys([str(lead), *with_values(options or []), *[str(agent) for agent in adding]]))
    return team if len(team) > 1 else None


def image_in(team_image, plan):
    """(image, build words after sandbox-ai) of the team image PLAN (a host's fix plan) says is missing, else None."""
    for item in (plan or {}).get("fixes") or []:
        image = str(item.get("name") or "")
        if item.get("kind") != "image" or team_image.agents_of(image) is None:
            continue
        for command in item.get("commands") or []:
            if list(command[:3]) == ["sandbox-ai", "build", "team"]:
                return image, [str(word) for word in command[1:]]
        return image, team_image.build_command(team_image.agents_of(image)).split()[1:]
    return None


def chained(build, restart, name):
    """argv of one terminal tab that runs BUILD (argv) and, only when it ended well, RESTART (argv); a failed build
    says the session NAME was not restarted and runs on, with the build's exit status."""
    said = tr("The team image was not built: {name} was not restarted and runs on as it was.", name=printable(name))
    script = (f"{shlex.join(build)} || {{ status=$?; echo; echo {shlex.quote(said)} \"(exit status $status)\"; "
              f"exit $status; }}\nexec {shlex.join(restart)}")
    return ["sh", "-c", script]


def host_name(host):
    return tr("this computer") if host in (None, "", LOCAL) else printable(host)


def restart(parent, sai, host, name, adding, restart_argv, open_tab, lead=None, ask=None, held=None):
    """The restart RESTART_ARGV (a terminal's argv) of the session NAME on HOST with the agents ADDING (none: a
    restart as it is, whose saved --with counts), opened by OPEN_TAB(argv) - after HOST was asked, in the background
    (HELD: background's own keywords, the caller's), for the team image it needs: missing, the build first in the same
    tab on the human's yes (ASK: ask_first as the caller has it); no, nothing is done. LEAD: the session's agent, else
    asked there (agents list). A backend that cannot tell: the restart as it was."""
    adding = [str(agent) for agent in adding]
    if not callable(getattr(sai, "host_fix_plan", None)):
        return open_tab(restart_argv)

    def read():
        # (everything over SSH here, in the background: the lead, the saved agents, the host's plan for the team)
        known = lead
        if not known:
            try:
                known = str((sai.agents_list(host, name) or {}).get("host_agent") or "") or None
            except Exception as exc:  # noqa: BLE001 - not answered: the restart says what is wrong itself
                applog.swallowed("team_build", "the lead was not read", exc)
                return None
        try:
            saved = sai.session_saved_options(host, name)
        except Exception as exc:  # noqa: BLE001 - not answered: only the new agents are looked at
            applog.swallowed("team_build", "the saved options were not read", exc)
            saved = None
        team = team_of(known, saved, adding)
        if team is None:
            return None
        try:
            plan = sai.host_fix_plan(host, team[0], ["--with", ",".join(team[1:])])
        except Exception as exc:  # noqa: BLE001 - an older host or no answer: the restart as it was
            applog.swallowed("team_build", "no fix plan", exc)
            return None
        return image_in(sai.module("team_image"), plan)

    def checked(found, error):
        if error is not None or not found:
            return open_tab(restart_argv)
        image, words = found
        if not (ask or ask_first)(parent, "start-restart", tr("Team image"),
                                  tr("The team image {image} is missing on {host}: build it once (some minutes), "
                                     "then restart?", image=printable(image), host=host_name(host)),
                                  tr("Build and restart")):
            return None
        build = sai.command(*words) if host == LOCAL else sai.host_terminal(host, *words)
        return open_tab(chained(build, restart_argv, name))
    return background(read, **(held or {}), what=f"team image of {name} on {host} (--fix-plan)", done=checked)
