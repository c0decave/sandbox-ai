"""The Board's parts beside what a running start's sandbox has now (`sandbox-ai session parts START --json` on its host,
session_parts.py): for every value a part holds, one of three states -

- "live": the sandbox has it now (its start had it, or it was given while it runs);
- "options": only on the Board (or in the session's options), not in the sandbox - "Add now" gives it, through the
  Sessions page's own call and question for that kind (ADD), or sandbox-ai's command named where the app has none;
- "restart": not in the sandbox, and only a new start gives it (sandbox-ai's verdict, with why): every one of them is
  named in ONE restart question (restart_question: `sandbox-ai resume START --restart OPTION...`).

And what the sandbox got while it runs that no part holds ("added", not on the Board): "Remove now" where a removal
exists (REMOVE). No Qt here: board_live_parts.py shows it.
"""
from __future__ import annotations

import os

from . import board as B

LIVE, OPTIONS, RESTART = "live", "options", "restart"
# The options whose Add now the app gives (the Sessions page's calls; board_live_parts.add_now).
ADD = ("--workspace", "--toolchain", "--device", "--mcp", "--helper", "--with", "--service", "--browser", "--kit",
       "--ssh-key", "--api-key", "--secret-env", "--git-token-secret", "--git-token-env", "--git-token-file",
       "--allow-host", "--allow-domain", "--allow", "--allow-tcp", "--allow-udp", "--allow-host-port", "--dns",
       "--nameserver")
# What can be taken out again while it runs (what was added during the run).
REMOVE = ("--workspace", "--toolchain", "--device", "--mcp", "--helper", "--with", "--service", "--kit", "--secret-env",
          "--allow-host", "--allow-domain", "--allow", "--allow-tcp", "--allow-udp", "--allow-host-port", "--dns",
          "--nameserver")
NET = ("--allow-host", "--allow-domain", "--allow", "--allow-tcp", "--allow-udp", "--allow-host-port", "--dns",
       "--nameserver")
# Shown and acted on by the part's own rows (the Limits part's "Apply these limits now", the MCP part's "Apply this
# board's limits now"), or a detail of another value (the browser's control and profile, a toolchain offline, the
# workspaces read-only): not listed here a second time.
OWN_ROWS = ("--memory", "--swap", "--cpus", "--pids", "--mcp-limits", "--mcp-mount", "--mcp-env", "--browser-control",
            "--browser-profile", "--browser-tor-security", "--toolchain-offline", "--workspace-ro", "--rules")
# The part of each option that is not a part kind's own (B.KINDS[kind].options).
PART_OF = {"--workspace": "workspace", "--mount": "mount", "--mcp": "mcp", "--mcp-service": "mcp",
           "--service": "service", "--with": "companion", "--helper": "helper", "--ssh-key": "ssh"}


def kind_of(option):
    """The Board part kind that holds OPTION (None: no part does)."""
    if option in PART_OF:
        return PART_OF[option]
    return next((key for key, kind in B.KINDS.items() if option in kind.options), None)


def board_pairs(found):
    """[[option] | [option, value]] of the Board's values FOUND ({long option: value}, board.values): a list one pair
    per value, a flag alone, a comma list of agents one pair per agent."""
    pairs = []
    for option, value in found.items():
        if value is True:
            pairs.append([option])
        elif isinstance(value, list):
            for item in value:
                for part in (str(item).split(",") if option == "--with" else [str(item)]):
                    if part.strip():
                        pairs.append([option, part.strip()])
        elif value not in (None, "", False):
            pairs.append([option, str(value)])
    return pairs


def key_of(option, value, local=True):
    """What makes two values of OPTION the same part: a folder by its path (this machine's resolved), a service by its
    name, a toolchain by its name, the browser by being one."""
    value = str(value or "")
    if option in ("--workspace", "--workspace-ro"):
        path = value.rstrip("/") or value
        return os.path.realpath(os.path.expanduser(path)) if local else path
    if option == "--service":
        return value.partition(":")[0]
    if option == "--toolchain":
        return value.partition("@")[0]
    if option == "--browser":
        return "browser"
    if option == "--secret-env":  # (the variable: NAME of NAME[=SECRET])
        return value.partition("=")[0]
    return value


def family(option):
    return "--workspace" if option in ("--workspace", "--workspace-ro") else option


def has(parts, option, value, local=True):
    """Whether PARTS (session parts' "parts") hold OPTION with VALUE (or the flag OPTION)."""
    key = key_of(option, value, local) if value is not None else None
    for part in parts:
        words = part.get("option") or []
        if not words or family(words[0]) != family(option):
            continue
        if value is None or (len(words) == 2 and key_of(words[0], words[1], local) == key):
            return True
    return False


def state_of(data, option, value, local=True):
    """(state, why or command) of the Board's OPTION VALUE beside DATA (session parts)."""
    if has(data.get("parts") or [], option, value, local):
        return LIVE, ""
    verdict = (data.get("verdicts") or {}).get(option) or {}
    if verdict.get("verdict") == "restart":
        return RESTART, verdict.get("why") or ""
    return OPTIONS, verdict.get("command") or ""


def rows(data, found, local=True):
    """[{"option", "value", "kind", "state", "why", "add"}] of every Board value FOUND ({long option: value}) that
    a running sandbox is asked for (sandbox-ai's verdicts name it), beside DATA. "add": the app gives it now."""
    verdicts = data.get("verdicts") or {}
    result = []
    for pair in board_pairs(found):
        option = pair[0]
        if option not in verdicts or option in OWN_ROWS:
            continue
        value = pair[1] if len(pair) == 2 else None
        state, why = state_of(data, option, value, local)
        result.append({"option": option, "value": value, "kind": kind_of(option), "state": state, "why": why,
                       "add": state == OPTIONS and option in ADD})
    return result


def not_on_board(data, found, local=True):
    """[{"option", "value", "kind"}]: what the sandbox got while it runs (how "added") that no Board value is, and
    that can be taken out again (REMOVE)."""
    board = board_pairs(found)
    result = []
    for part in data.get("parts") or []:
        words = part.get("option") or []
        if part.get("how") != "added" or len(words) != 2 or family(words[0]) not in REMOVE:
            continue
        if has([{"option": pair} for pair in board if len(pair) == 2], words[0], words[1], local):
            continue
        result.append({"option": family(words[0]), "value": words[1], "kind": kind_of(family(words[0]))})
    return result


def restart_words(start, pending):
    """The words after sandbox-ai of the one restart that gives START every one of PENDING (rows in the state
    "restart"): `resume START --restart OPTION [VALUE]...`."""
    words = ["resume", str(start), "--restart"]
    for row in pending:
        words += [row["option"], *([row["value"]] if row.get("value") is not None else [])]
    return words


def shown(row):
    """A row's option and value as the command line has it: "--toolchain go", "--gui"."""
    return " ".join([row["option"], *([str(row["value"])] if row.get("value") is not None else [])])
