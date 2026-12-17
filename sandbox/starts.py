#!/usr/bin/env python3
"""sandbox-ai list|rename|attach|shell|pause|resume|stop|delete: every start of an agent in one registry, by name.

  sandbox-ai list [--stopped] [--mcp] [--all] [--flat] [--no-color] [--json]
                                         what runs, grouped by start (also: sandbox-ai ps); --stopped, --mcp,
                                         --all: what is kept and the MCP servers too
  sandbox-ai list --history NAME         what happened to NAME: start, exit, pause, resume, rebirth, rename
  sandbox-ai list --folders [--json]     the host folders of the starts: workspaces and HOME of each running
                                         and each kept start (the desktop app's Files page reads it per host)
  sandbox-ai list --all-users | --user USER [--stopped] [--mcp] [--all] [--json]
                                         root: every user's starts (a USER column); stop|logs|report USER:NAME
                                         acts on one as that user (allusers.py)
  sandbox-ai rename OLD NEW              another name for a start
  sandbox-ai rename OLD [--codename]     a fresh codename for it, such as brisk-otter-lantern
  sandbox-ai attach NAME                 this terminal into a running start (detach: Ctrl-b d)
  sandbox-ai shell NAME [-n] [-- COMMAND ...]
                                         a shell of yours in a running start, under the agent's rules (or one
                                         COMMAND, its exit status passed on; -n: without a terminal, for scripts)
  sandbox-ai pause|resume NAME           freeze every process of a start, and thaw it again
  sandbox-ai resume NAME                 a stopped kept start: reborn with its HOME and options, the agent
                                         continues its last conversation (running processes are not kept);
                                         what its start lacks is asked about on this terminal first and made
  sandbox-ai resume NAME [--restart] [OPTIONS] [--drop-option OPTION[=VALUE]]
                                         reborn with options changed (--gui, --cpus 4, --allow-host H ...), kept
  sandbox-ai resume NAME --review-home   what changed in its HOME's start files since its last start
  sandbox-ai resume NAME --restore-home [--path PATH] [--yes]
                                         put back what those files held at its last start (small text files)
  sandbox-ai stop NAME [--wait SECONDS]  end a start (or an MCP server sandbox); what it keeps stays
  sandbox-ai delete NAME --yes           remove a stopped start with its kept HOME
  sandbox-ai gc [--older-than DAYS] [--logs-older-than DAYS] [--caches [--models]] [--images[=unnamed|old|prune]]
                [--keep-per-project N [--min-age DAYS]] [--no-compact] [--dry-run] [--json]
                                         remove leftovers, compress the logs of ended runs; with DAYS the kept
                                         starts unused for that long; --logs-older-than: the log folders not
                                         written for that long; --caches: the download caches in their HOMEs
                                         (plain gc empties them too, prune_caches); --models: and the downloaded
                                         models; --keep-per-project: of each project's kept starts only the newest
                                         N stay (older ones, unused for --min-age days, go with their HOME)
  sandbox-ai gc --build-output | --toolchains | --transcripts DAYS [--home NAME] [--yes]
                                         also remove that of the stopped kept HOMEs (shown first, asked)
  sandbox-ai gc --pack [--older-than DAYS] [--home NAME] [--yes] | --unpack NAME
                                         pack stopped kept HOMEs into an archive each (unpacked on resume)
  sandbox-ai gc --compact-transcripts DAYS [--home NAME] [--yes]
                                         compress the agents' transcripts older than DAYS in place (storage.py)
  sandbox-ai gc --only [--caches] [--build-output] [--compact-transcripts DAYS] ... [--home NAME]
                                         that and nothing else (no leftovers, expiry, log compression, rules)
  sandbox-ai gc --check [--home NAME] [--dry-run] [--json]
                                         the storage check: the rules applied, a plan of what could be freed
                                         (how much, the command, safe while starts run), each start's growth
  sandbox-ai gc --usage [--no-color] [--json]
                                         how big each part of what sandbox-ai keeps here is, and what gc frees:
                                         a summary table first, then a table per part
  sandbox-ai gc --usage --detail [NAME]  what in the kept HOMEs is big, by kind (caches, toolchains, agent
                                         state, build output, the agent's work); NAME: one HOME in depth
  sandbox-ai gc --report [--json]        where the space of the kept starts is, per project and per start: precious
                                         (conversations, memory, settings), the agent's work, and what the tools
                                         make again (caches, models, toolchains, build output); what gc could free

Every interactive start (a terminal, the agent's own interface) runs as a detachable session in tmux: closing
the terminal or Ctrl-b d detaches, the agent works on, and attach brings it back. Starts that only run a task
(-p, codex exec, no terminal, --no-tmux, --probe) stay in the foreground; they are listed while they run, can
be paused and stopped, and have a history.

A start keeps its HOME, options and logs by default (--no-keep or the project file's "keep": false discard
the HOME at the end; the administrator's policy forbid_keep discards every HOME). Without "keep_days" in
~/.config/sandbox-ai/defaults.json the stopped kept starts unused for 90 days are removed by gc and its daily pass
- 14 days after that was first said (gc, gc --usage and the starts say it, and how to keep them) and never one that
runs, is paused or orphaned; "keep_days": N removes them after N days, also at every new start; 0: never.

One table for what runs and what is kept: the starts of agents (detachable sessions included), and the MCP
server sandboxes. By default: what runs, is paused or orphaned (as docker ps); --stopped adds the starts whose HOME
is kept, --mcp the running MCP servers, --all everything (also the MCP servers that do not run). Each start is followed by what belongs to it (its MCP servers and helpers); --flat lists every row on
its own. Colour on a terminal only (--no-color, NO_COLOR). --json writes the same as a list of objects, for
scripts and the desktop app; "attachable" says whether attach can bring a start's terminal here, and "attach_why"
why not (mcp, damaged, stopped, foreground, paused; null when it can); "listed_under" the start a row is shown
below, an MCP server's "serves" the starts that use it (the one it was started for first, "started_for";
"owner_recorded": its mcp.json says whom it was started for), a team member's "lead" its lead's name, a running
session's "app_tab" the desktop app's terminal tab it was started in (SANDBOX_AI_APP_TAB: the app attaches a tab
for it again after a restart).

Every start has a name: --name NAME, or a codename of three words such as brisk-otter-lantern (codenames.py),
or with --name-style project or "name_style": "project" in defaults.json AGENT-PROJECT-xxxx (PROJECT:
--project-name, the project file's "name", else the main workspace's folder name). A name is 1-40 letters,
digits, '_', '.' or '-' and unique among what runs and what is kept. rename changes the name only: the run's id
(its sockets, logs and approvals) stays, and every command takes the name or the id. The history of each name is
a small JSON lines file in $XDG_STATE_HOME/sandbox-ai/history/.

Sources: the run registry (run.json of every running launcher, see net.py), the start directories
($XDG_STATE_HOME/sandbox-ai/sessions/ID/session.json) and the MCP server state
($XDG_STATE_HOME/sandbox-ai/mcp/NAME/mcp.json). Names, workspaces and everything else read from them are
passed through printable() before they are shown.

A start whose launcher (its supervisor on the host) was killed without its cleanup while its Podman pod runs on is
"orphaned": its terminal can still be attached to (a session), but approvals, net allow and workspace add do not
reach it. stop ends its pod and records the end; a kept start is then resumed as any stopped one (liveness.py).

What a start started besides its pod ends with it, an MCP server (a helper, a team's board, a --mcp server) with the
last start that reaches it (mcp.stop_unused: at a run's end, after an orphaned run was stopped, by delete, gc and the
daily pass); one that outlived its start is a "leftover" in list (--json: "leftover", the reason), gc ends it (--dry-run
lists first). Never one started on its own (mcp start NAME), one kept for a start that does not run, or a recent one.

Standard library only.
"""
import argparse
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import signal
import stat
import subprocess
import sys
import time
from types import SimpleNamespace


STARTS_PARTS = (
    "starts_01_names_history_gc.py",
    "starts_02_packs_list_commands.py",
)


class StartsParts:
    """This file's code is in parts (STARTS_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (this file is run
        by many commands, so no part is compiled anew)."""
        from importlib.machinery import SourceFileLoader
        path = str(Path(__file__).resolve().with_name(file))
        exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())

    @classmethod
    def run_all(cls):
        for file in STARTS_PARTS:
            cls.run_part(file)


StartsParts.run_all()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
