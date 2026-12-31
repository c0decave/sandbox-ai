#!/usr/bin/env python3
"""sandbox-ai policy: the administrator's policy of this host, as its launcher applies it.

  sandbox-ai policy show [--json]     the effective policy (the file the launcher reads, checked as it checks it)

What a start on this host is held to (forbid, backends, allow_hosts, allow_within, require_vpn ...). The app asks it
of ANOTHER host over SSH, so a board for that host is judged by that host's policy and not by the one of the machine
the window runs on. Read only: nothing is changed. A policy the launcher refuses (not owned by root, not valid) is
said as it says it, with exit status 1: such a policy stops every start there.

Standard library only.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
_launcher = None


def launcher():
    """agent_sandbox.py, loaded once: it reads the policy as every start does."""
    global _launcher
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launcher_for_policy", HERE / "agent_sandbox.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _launcher = loaded
    return _launcher


def read():
    """(policy, error, path): the policy as the launcher loads it ({} without one), why it refuses it (None if it
    does not), the file's path."""
    l = launcher()
    path = str(getattr(l, "POLICY_FILE", "/etc/sandbox-ai/policy.json"))
    try:
        return l.load_policy(), None, path
    except ValueError as exc:
        return {}, str(exc), path


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def main(argv, out=print):
    parser = argparse.ArgumentParser(prog="sandbox-ai policy", description="The administrator's policy of this host, "
                                     "as its launcher applies it.", formatter_class=help_style,
                                     epilog="\n\n".join(__doc__.split("\n\n")[1:3]))
    commands = parser.add_subparsers(dest="command", required=True)
    showing = commands.add_parser("show", help="the effective policy of this host",
                                  description="Print the policy the launcher applies to a start on this host.")
    showing.add_argument("--json", action="store_true", help="as JSON: {version, path, policy, error}")
    a = parser.parse_args(argv)
    policy, error, path = read()
    if a.json:
        out(json.dumps({"version": 1, "path": path, "policy": policy, "error": error}, sort_keys=True))
        return 1 if error else 0
    if error:
        print(f"sandbox-ai policy: {error}", file=sys.stderr)
        return 1
    if not policy:
        textout().prose(f"no policy ({path} is not there): nothing is restricted by an administrator", out=out)
        return 0
    t = textout()
    out(f"policy {t.home_short(path)}:")
    t.fields([(key, said(policy[key])) for key in sorted(policy)], out=out)
    return 0


def said(value):
    """A policy's value in words: a list as "a, b", a dict as "key=value, ...", true/false as yes/no (no JSON)."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (list, tuple)):
        return ", ".join(said(item) for item in value) or "(none)"
    if isinstance(value, dict):
        return ", ".join(f"{key}={said(item)}" for key, item in sorted(value.items())) or "(none)"
    return "-" if value is None else str(value)


def textout():
    """textout.py beside this file (aligned fields; colour only for a terminal): the one copy of this process."""
    loaded = sys.modules.get("sandbox_ai_textout")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout", HERE / "textout.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_textout", made)
    return loaded


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
