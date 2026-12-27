#!/usr/bin/env python3
"""sandbox-ai mcp change: an attached MCP server's limits and folders for a start while it runs.

  sandbox-ai mcp change NAME START [--limits KEY=VALUE,...] [--mount TARGET=HOST[:ro|rw]]... [--keep] [--json]

What a start with --mcp-limits NAME:KEY=VALUE,... and --mcp-mount NAME:TARGET=HOST[:ro|rw] gives, for the server NAME
that the running start START reaches now (attached at its start or with `mcp attach --live`): the start's own options
with these, prepared and checked as its next start checks them (mcp.start_arguments: preset, project file, the
administrator's policy, its security mode; and the security mode the run has now), the folders checked as a start
checks them (mcp.check_start_mounts: there, a writable one made; a folder in a workspace said), and the instance a
start with them reaches (mcp.start_definition: NAME.HASH of the limits and folders, NAME where they are the
definition's) started as a start starts it (mcp.ensure_running: its checks, behind the run's VPN where it reaches the
network). Then the run's supervisor switches the server's relay to it (control op mcp-switch, runtime.McpRelay.switch):
the relay keeps its socket in the sandbox, the agent keeps running, a call open on the old instance ends with an error
that says why, and the agent's next connection reaches the new instance. Only this start's instance changes: the one it
reached before is stopped only when no other running start reaches it (a server's NAME itself, which every start
without limits of its own shares, is never stopped).

Refused, with the reason: a server the start does not reach now (attach it first), a helper's or a team's server (no
limits or folders of their own), a server linked to a service (--mcp-service: its instance is the run's, made at its
start), a run started by an older sandbox-ai (code "restart": `sandbox-ai resume START --restart --mcp-limits ...`).

It is in the start's history, the run's activity, report and run.json (components_added; mcp_instances), and in
`sandbox-ai keep`'s list; --keep puts the options into the start's own at once (its later starts).

--json prints one object: {"ok": true, ...} or {"ok": false, "error", "code", "restart"}.

Standard library only.
"""
import argparse
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import sys
import time

HERE = Path(__file__).resolve().parent
COMPONENT = "mcp-change"
OPTIONS = ("--mcp-limits", "--mcp-mount")
_modules = {}


def module(name):
    if name not in _modules:
        spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_mcp_change", HERE / f"{name}.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _modules[name] = loaded
    return _modules[name]


def mcp():
    return module("mcp")


def printable(text):
    return mcp().launcher().printable(str(text))


class Refused(ValueError):
    """Nothing was changed: CODE refused, restart (RESTART: the words after sandbox-ai of the new start that gives
    it), paused, not-running, starting (its run is not registered yet: try again), failed."""

    def __init__(self, text, code="refused", restart=None):
        super().__init__(text)
        self.code, self.restart = code, restart


def words(name, limits=None, mounts=()):
    """The start options of the change: --mcp-limits NAME:LIMITS, --mcp-mount NAME:MOUNT for each of MOUNTS."""
    found = ["--mcp-limits", f"{name}:{limits}"] if limits else []
    for mount in mounts or ():
        found += ["--mcp-mount", f"{name}:{mount}"]
    return found


def restart_words(start, option):
    return ["resume", start, "--restart", *option]


def effective_words(a, name):
    """The options that give server NAME the limits and folders the start A has for it (its later values over its
    earlier ones, as start_limits and start_mounts take them): one --mcp-limits, one --mcp-mount per target."""
    m = mcp()
    limits, mounts = m.start_change(a, name)
    found = ["--mcp-limits", f"{name}:" + ",".join(f"{key}={limits[key]}" for key in m.LIMIT_KEYS if key in limits)] \
        if limits else []
    for target, given in sorted((mounts or {}).items()):
        found += ["--mcp-mount", f"{name}:{target}={given['host']}" + (f":{given['mode']}" if given.get("mode") else "")]
    return found


def recorded_words(a, name):
    """effective_words plus what the change gave back to the definition (KEY=default, TARGET=default) for as long as
    the start's own options (which the run's later changes build on) still name it: without them a later change
    would bring the start's own value back."""
    m = mcp()
    found = effective_words(a, name)
    limits, mounts = m.start_change(a, name)
    back_limits, back_mounts = {}, set()
    for value in getattr(a, "mcp_limits", None) or []:
        server, given = m.parse_start_limits(value)
        if server == name:
            for key, number in given.items():
                back_limits[key] = number is None
    for value in getattr(a, "mcp_mount", None) or []:
        server, target, host, _mode = m.parse_start_mount(value)
        if server == name:
            (back_mounts.add if host is None else back_mounts.discard)(target)
    gone = [key for key in m.LIMIT_KEYS if back_limits.get(key) and key not in (limits or {})]
    if gone:
        found += ["--mcp-limits", f"{name}:" + ",".join(f"{key}=default" for key in gone)]
    for target in sorted(back_mounts - set(mounts or {})):
        found += ["--mcp-mount", f"{name}:{target}=default"]
    return found


def own_value(token, value, name):
    return isinstance(value, str) and value.partition(":")[0] == name and token in OPTIONS


def without_own(options, name):
    """OPTIONS without their --mcp-limits NAME:... and --mcp-mount NAME:... (short forms and OPTION=VALUE too)."""
    short = {mcp().launcher().SHORT_OPTIONS.get(option): option for option in OPTIONS}
    kept, index = [], 0
    while index < len(options):
        token = options[index]
        head, equals, value = token.partition("=")
        head = short.get(head, head)
        if equals and own_value(head, value, name):
            index += 1
            continue
        if not equals and head in OPTIONS and index + 1 < len(options) and own_value(head, options[index + 1], name):
            index += 2
            continue
        kept.append(token)
        index += 1
    return kept


def keep_options(entry, option, name):
    """The start's saved options with OPTION (effective_words) in place of their --mcp-limits/--mcp-mount of NAME;
    True when they changed."""
    sessions = mcp().starts_module().module("sessions")
    with sessions.session_lock(entry["id"]):
        data = sessions.load(entry["id"])
        changed = without_own(list(data["options"]), name) + list(option)
        if changed == data["options"]:
            return False
        data["options"] = changed
        sessions.save(entry["id"], data)
    return True


def arguments(entry, record, data, name, option):
    """The start's arguments with --mcp NAME and OPTION, checked as its next start checks them and against the
    security mode the run has now (mcp.live_arguments' checks); Refused for what a start would refuse."""
    m, l = mcp(), mcp().launcher()
    try:
        a = m.start_arguments(data, ["--mcp", name, *option], run=record)
    except ValueError as exc:
        raise Refused(str(exc)) from None
    mode = (record.get("mode") or {}).get("name") if isinstance(record.get("mode"), dict) else None
    if mode in l.MODES.NAMES and mode != a.mode:
        found = [item for item in l.MODES.widening(l.launcher_namespace(), a, mode)
                 if str(item[0]).startswith(OPTIONS)]
        if found:
            raise Refused(f"{found[0][0]} widens the security mode {mode} of this run: {found[0][1]}")
    return a


def plan(a, name):
    """(instance, definition) of server NAME as the start A runs it (mcp.start_definition, what a start with A's
    options reaches); Refused for a helper's or a team's server, a linked one, or what its definition does not take."""
    m = mcp()
    servers = m.start_servers(a)
    if name not in servers:
        raise Refused(f"Unknown MCP server: {printable(name)}; defined: {', '.join(sorted(servers))}")
    if not m.separable(name, servers[name]):
        raise Refused(f"MCP server {printable(name)} is " + ("a helper's" if "helper" in servers[name] else
                                                              "a team's board") +
                      ": it takes no limits or folders of its own (--mcp-limits, --mcp-mount); it runs with its "
                      "lead's start")
    try:
        instance, definition, _ = m.start_definition(name, a, servers)
    except ValueError as exc:
        raise Refused(str(exc)) from None
    return instance, definition


def target(name, start, option):
    """(entry, record, data) of the running start START that reaches server NAME and can take a change of it now."""
    m = mcp()
    try:
        entry, record, data = m.live_target(start)
    except ValueError as exc:
        text = str(exc)
        code = "starting" if getattr(exc, "reason", None) == "starting" else "paused" if " is paused" in text else \
            "not-running" if "does not run" in text or "not found" in text else "restart" if "restart it" in text \
            else "refused"
        if code == "restart":
            found = m.starts_module().find(start)
            restart = restart_words(found["name"], option)
            raise Refused(f"{printable(found['name'])} was started by a sandbox-ai that cannot change an MCP server "
                          f"while it runs: restart it with the change (its conversation continues): sandbox-ai "
                          f"{shlex.join(restart)}", "restart", restart) from None
        raise Refused(text, code) from None
    shown = printable(entry["name"])
    restart = restart_words(entry["name"], option)
    if m.launcher().machine_record(record):
        # (the relay is switched by handing the new instance's socket folder over: a descriptor does not cross podman
        # machine's VM - net.ask_machine - so a running start on a Mac takes the change at its restart)
        raise Refused(f"on macOS a running start cannot be switched to another instance of an MCP server (podman "
                      f"machine's VM takes no socket handed over): restart {shown} with the change (its conversation "
                      f"continues): sandbox-ai {shlex.join(restart)}", "restart", restart)
    if not record.get("mcp_switch"):
        raise Refused(f"{shown} was started by a sandbox-ai that cannot change an MCP server while it runs: restart "
                      f"it with the change (its conversation continues): sandbox-ai {shlex.join(restart)}", "restart",
                      restart)
    return entry, record, data


def change(name, start, limits=None, mounts=(), keep=False, out=print, ask=False):
    """`sandbox-ai mcp change NAME START`: see the module's text. {"ok", "server", "start", "run", "instance",
    "before", "changed", "stopped_before", "kept", "option", "message"}. ASK (the command on a terminal, not --json):
    a change not kept is offered for its later starts right there (fixes.step_asked - dead-end r9)."""
    m = mcp()
    option = words(name, limits, mounts)
    if not option:
        raise Refused("give what changes: --limits KEY=VALUE,... and/or --mount TARGET=HOST[:ro|rw]")
    entry, record, data = target(name, start, option)
    shown, net = printable(entry["name"]), m.net_module()
    # A change made before in this run and not kept: this one goes on from it (what is not given stays as it is).
    earlier = next((item.get("option") for item in record.get("components_added") or [] if isinstance(item, dict)
                    and item.get("component") == COMPONENT and item.get("name") == name), None)
    if isinstance(earlier, list) and all(isinstance(word, str) for word in earlier) and \
            set(earlier[0::2]) <= set(OPTIONS) and len(earlier) % 2 == 0:
        option = [*earlier, *option]
    try:
        listed = net.ask(record["directory"], {"op": "mcp-list"})
    except ValueError as exc:
        raise Refused(f"its supervisor: {printable(exc)}") from None
    if name not in listed.get("servers", []):
        refused = Refused(f"{shown} does not reach the MCP server {printable(name)} now: attach it first (sandbox-ai "
                          f"mcp attach {printable(name)} {shown} --live), then change it", "not-attached")
        refused.attach = ["mcp", "attach", name, entry["name"], "--live"]  # (main offers it, then changes again)
        raise refused
    a = arguments(entry, record, data, name, option)
    if name in m.start_links(a):
        restart = restart_words(entry["name"], option)
        raise Refused(f"MCP server {printable(name)} is linked to a service of {shown} (--mcp-service): its instance "
                      f"is the run's, made at its start - restart it with the change: sandbox-ai "
                      f"{shlex.join(restart)}", "restart", restart)
    instance, _definition = plan(a, name)
    servers = m.start_servers(a)
    try:
        m.check_start_mounts(a, {name: servers[name]}, create=True, out=out)
    except ValueError as exc:
        raise Refused(str(exc)) from None
    l = m.launcher()
    with contextlib.suppress(AttributeError, OSError, ValueError, RuntimeError):
        for host in m.start_mount_hosts(a):  # (as a start says it: check_host_sources)
            for tree in l.exposed_trees(a):
                if tree in host.parents:
                    out(f"  --mcp-mount: {host} lies in {tree}, which the agent can write: it can change what the MCP "
                        "server keeps there behind its back, or replace the folder with a link")
    before = (record.get("mcp_instances") or {}).get(name) if isinstance(record.get("mcp_instances"), dict) else None
    before = before if isinstance(before, str) else name
    effective = effective_words(a, name)
    result = {"ok": True, "server": name, "start": entry["name"], "run": record.get("run"), "before": before,
              "changed": False, "stopped_before": False, "kept": False, "option": effective}
    recorded = recorded_words(a, name)
    a.started_for = {"start": entry.get("id"), "run": record.get("run")}
    if record.get("vpn_profile"):
        a.vpn, a.vpn_profile = record["vpn_profile"], None  # (as attach_live: the run's VPN, whatever its options say)
        if isinstance(record.get("run"), str):
            a.run_id = record["run"]
    m.ensure_running(name, a, m.server_vpn(a, name))  # its checks, as a start's; the instance start_instance chose
    m.mount_exchange_live(record, a, name, out)  # (a change to the exchange folder: its mount point, live)
    instance = m.instance_of(a, name)
    result["instance"] = instance
    if instance != before:
        switched = False
        try:
            with m.run_lock(record):
                switched = switch(m, net, record, name, instance, option, shown)
                m.record_server(record, name, instance=instance)
                stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                current = m.starts_module().read_json(Path(record["directory"]) / "run.json") or {}
                added = [item for item in current.get("components_added") or [] if isinstance(item, dict)
                         and not (item.get("component") == COMPONENT and item.get("name") == name)]
                m.starts_module().rewrite_json(Path(record["directory"]) / "run.json", {
                    "components_added": added + [{"component": COMPONENT, "name": name, "option": recorded,
                                                  "instance": instance, "time": stamp}]})
        finally:
            if not switched:  # (started for this change, then refused: it serves nobody - unless another start)
                with contextlib.suppress(Exception):
                    stop_unused(instance, name, record)
        result["changed"] = True
        # The run's kill switch holds for the instance it reaches now as well (as attach_live sets it).
        runs = net.running()
        for run, error in net.propagate_cut(runs.get(record.get("run"), record), runs):
            out(f"  {printable(run)}: " + (f"the kill switch of {shown} could not be set there: {printable(error)}"
                                           if error else f"cut as {shown} is (sandbox-ai net cut)"))
        result["stopped_before"] = stop_unused(before, name, record)
        note = f"MCP server {name}: {' '.join(effective[1::2]) or 'its own limits and folders'} (instance {instance})"
        with contextlib.suppress(Exception):
            m.starts_module().record(entry["name"], "component-change", entry["id"], record.get("run"),
                                     component="mcp", note=note, by="human")
        with contextlib.suppress(Exception):
            module("activity").component_event(record, "component-change", note)
    if keep:
        try:
            result["kept"] = keep_options(entry, effective, name) or True
        except (OSError, ValueError) as exc:
            out(f"  not kept for its later starts: {printable(exc)}")
    m.LOG.info("mcp", f"change {name} for {entry['name']}: {shlex.join(option)} -> {instance}"
                      + (" (kept)" if result["kept"] else ""))
    if not result["changed"]:
        result["message"] = (f"{shown} reaches the MCP server {printable(name)} with these limits and folders already "
                             f"({printable(instance)})" + (", kept for its later starts" if result["kept"] else ""))
    else:
        result["message"] = (
            f"{shown} reaches the MCP server {printable(name)} in the instance {printable(instance)} now ("
            + (shlex.join(effective) if effective else "the server's own limits and folders") + ")"
            + (", kept for its later starts" if result["kept"] else "") + ". The agent runs on; a call it had open "
            "ended with an error that says so, and its next connection reaches the new instance."
            + (f" The instance it reached before, {printable(before)}, was stopped (no other start reached it)."
               if result["stopped_before"] else f" The instance it reached before, {printable(before)}, serves its "
               "other starts on." if before != name else ""))
    out(result["message"])
    if not keep and result["changed"] and ask and module("fixes").step_asked(
            "keep it for its later starts", ["sandbox-ai", "mcp", "change", name, entry["name"], *option, "--keep"]):
        try:  # (the --keep it was not given, asked and done right here - dead-end r9)
            result["kept"] = keep_options(entry, effective, name) or True
            out("  kept for its later starts")
        except (OSError, ValueError) as exc:
            out(f"  not kept for its later starts: {printable(exc)}")
    elif not keep and result["changed"]:
        out(f"  its later starts get it with --keep or at its stop (sandbox-ai keep {shown})")
    return mcp().project_note(a, result, out)


def switch(m, net, record, name, instance, option, shown):
    """The run's supervisor switches its relay of server NAME to INSTANCE (control op mcp-switch, the instance's
    socket folder handed over; under the run's lock); True, or Refused when it refuses, does not answer or relays NAME
    no more."""
    directory = m.launcher().mcp_socket_dir(instance)
    fd = m.launcher().procinfo().open_path(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
    tree = None
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid():
            raise Refused(f"{directory} is not yours: not handed to the sandbox")
        tree = m.socket_dir_handle(record, directory, (info.st_dev, info.st_ino))
        try:
            answer = net.ask(record["directory"], {"op": "mcp-switch", "name": name,
                                                   "options": [w for w in option if w in OPTIONS]}, fds=[tree])
        except ValueError as exc:
            raise Refused(f"its supervisor: {printable(exc)}") from None
    finally:
        os.close(fd)
        if tree is not None:
            os.close(tree)
    if not answer.get("switched"):
        raise Refused(f"{shown} does not relay the MCP server {printable(name)} any more (detached meanwhile)")
    return True


def stop_unused(instance, name, record):
    """INSTANCE (the one the run RECORD reached before) stopped when it is an instance of a start's own (NAME.HASH)
    that no other running start reaches; NAME itself, which every start without limits of its own shares, never.
    True when it was stopped."""
    m = mcp()
    if instance == name:
        return False
    for run, other in m.serving_runs(name).items():
        if run == record.get("run"):
            continue
        chosen = other.get("mcp_instances") if isinstance(other.get("mcp_instances"), dict) else {}
        if chosen.get(name, name) == instance:
            return False
    if m.status(instance) != "running":
        return False
    try:
        with m.server_lock(instance):
            m.stop_locked(instance, quiet=True)
    except (OSError, ValueError) as exc:
        m.LOG.warning("mcp", f"{instance}: not stopped after the change of {record.get('run')}", exc)
        return False
    return True


def add_arguments(p):
    """The arguments of `sandbox-ai mcp change` (mcp.parser's subcommand and this module's parser)."""
    p.add_argument("name", metavar="NAME", help="the MCP server (sandbox-ai mcp list) the start reaches now")
    p.add_argument("start", metavar="START", help="the running start (sandbox-ai list)")
    p.add_argument("-l", "--limits", metavar="KEY=VALUE,...",
                   help="its limits for this start, as --mcp-limits NAME:... takes them (memory=SIZE, cpus=N, "
                        "pids=N, tmp=SIZE; KEY=default: the definition's again); those not given stay as they are")
    p.add_argument("-m", "--mount", action="append", default=[], metavar="TARGET=HOST[:ro|rw]",
                   help="a folder of its definition from another host folder for this start, as --mcp-mount "
                        "NAME:TARGET=HOST takes it (HOST default: the definition's folder again; for /work also "
                        "exchange - a folder of the session, the agent's /mcp/NAME -, empty - only the server sees "
                        "it - or workspace, the start's project); repeatable")
    p.add_argument("-k", "--keep", action="store_true", help="also put them into the start's options (its later "
                                                             "starts)")
    p.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    return p


DESCRIPTION = ("An attached MCP server's limits and folders for a running start, now: only that start's instance "
               "restarts (the agent keeps running; a call open on it ends with an error that says so).")


def parser():
    return add_arguments(argparse.ArgumentParser(prog="sandbox-ai mcp change", description=DESCRIPTION))


def main(argv, out=print):
    args = parser().parse_args(argv)
    talk = (lambda line: print(line, file=sys.stderr)) if args.json else out
    try:
        try:
            result = change(args.name, args.start, args.limits, args.mount, args.keep, out=talk, ask=not args.json)
        except Refused as exc:
            # (not attached: the attach asked once on a terminal and done here, then the change again - dead-end r9)
            if args.json or not getattr(exc, "attach", None) or module("fixes").next_offered(
                    "attach it now", ["sandbox-ai", *exc.attach]) != 0:
                raise
            result = change(args.name, args.start, args.limits, args.mount, args.keep, out=talk, ask=True)
    except (OSError, ValueError, RuntimeError) as exc:
        if args.json:
            out(json.dumps({"ok": False, "error": printable(exc), "code": getattr(exc, "code", "refused"),
                            "restart": getattr(exc, "restart", None)}, indent=2))
        else:
            print(f"sandbox-ai mcp: {printable(exc)}", file=sys.stderr)
            status = module("fixes").restart_offered(exc)  # (asked on a terminal, done here - audit r2, C14)
            if status is not None:
                return status
        return 1
    if args.json:
        out(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
