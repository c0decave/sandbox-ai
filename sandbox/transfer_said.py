#!/usr/bin/env python3
"""What a copy or move says of what did not go along (session_state.py: its export's "left_out", its import's
"same_name") and what an export said of itself on its standard error. Standard library only."""
import json
import sys


def _st():
    return sys.modules["sandbox_ai_session_state"]


def printable(text):
    return _st().printable(text)


def workspace_left_out(items, command, limit=12):
    """What a copy or move says of the workspace's entries that did not go along (ITEMS: "workspace/PATH: why" - a
    link, a file that could not be read; an export lists them, live 2026-12-25: a move said nothing of them)."""
    found = [printable(item) for item in items if isinstance(item, str) and item.startswith("workspace/")]
    if not found:
        return []
    return [f"sandbox-ai session {command}: warning: not taken along from its workspace ({len(found)}): "
            + "; ".join(found[:limit]) + (f"; and {len(found) - limit} more" if len(found) > limit else "")]


def home_lacking(items):
    """The entries of a HOME among an export's "left_out" ITEMS that nothing makes again, each as "path: why"
    (home_left_out says them; a move does not delete a HOME that still holds the only copy of one)."""
    canary = _st().si().CANARY
    return [f"{printable(item.get('path'))}: {printable(item.get('why'))}" for item in items or []
            if isinstance(item, dict) and isinstance(item.get("path"), str) and isinstance(item.get("why"), str)
            and not item.get("secret") and not item.get("regenerable") and item["why"] != canary
            and not item["why"].startswith("not a regular file") and item["path"] not in ("home", "…")
            and not item["path"].startswith(("workspace/", "checkpoints/", "memory/", "objects/"))]


def home_same(names):
    """Of the NAMES an import left out on its disk (same_name), those of the HOME."""
    return [name for name in names or [] if isinstance(name, str) and name.startswith("home/")]


def home_left_out(items, command, limit=8):
    """What a copy or move says of the entries of its HOME that did not go along and that nothing makes again (ITEMS:
    an export's "left_out" - a file that could not be read, a link that points outside, a name an import refuses, one
    too large). Not said: logins and keys (said on their own), caches (said with their size), this machine's canaries,
    sockets and FIFOs (the agent's own, made again by its start)."""
    found = home_lacking(items)
    if not found:
        return []
    return [f"sandbox-ai session {command}: warning: not taken along from its HOME ({len(found)}): "
            + "; ".join(found[:limit]) + (f"; and {len(found) - limit} more (sandbox-ai session export lists them)"
                                          if len(found) > limit else "")]


def export_said(text):
    """What `session export NAME - --json` said on its standard error (TEXT) - its result, {} when it is none (an
    error's words, an older sandbox-ai's lines)."""
    for line in reversed(str(text or "").strip().splitlines()[-5:]):
        if line.startswith("{"):
            try:
                found = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(found, dict):
                return found
    return {}


def lacking(items, same_name):
    """How many entries of a HOME a move leaves only where it was: what its export left out that nothing makes again
    (ITEMS), what its import left out on its disk (SAME_NAME)."""
    return len(home_lacking(items)) + len(home_same(same_name))
