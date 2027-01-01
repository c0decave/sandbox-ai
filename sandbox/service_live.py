#!/usr/bin/env python3
"""sandbox-ai service: a service (--service) for a start while it runs.

  sandbox-ai service list [START] [--json]   (alias catalog: the ready services - postgres, redis ...)
  sandbox-ai service add START NAME[:KEY=VALUE,...] [--keep] [--json]
  sandbox-ai service remove START NAME [--json]
  sandbox-ai service restart START NAME [--json]
  sandbox-ai service files START [--json]
  sandbox-ai service get START FILE [--to PATH|-] [--json [--offset BYTES]]

`add` gives the running start START the container a start with --service NAME[:...] gives: services.check on the
start's own options with it (the image recorded and pinned, its user, ports, devices, secrets and variables; not
with Bubblewrap, another machine's Podman or Tor; the administrator's policy, the start's security mode and the run's
now), services.prepare (the image there by its ID, its init, its secrets' values), services.create_command and
services.start_member - created, initialised, proven to be in the pod's user namespace and behind the run's VPN kill
switch, only then started - in the run's pod, on the agent's network: its firewall, proxy, approvals, kill switch.
The supervisor (control op "component") refuses what its policy and mode refuse and a port a program of the agent
listens on already (at a start nothing does yet), and says when the ready port answers. The service's name is put
into the sandbox's /etc/hosts (the run's session folder: changed in place, as the containers mount it), so the agent
reaches it at NAME:PORT as at localhost:PORT. It is in the start's history, the run's activity, report and run.json
(`sandbox-ai list`), in keep's list (--service for the project file; --keep: the start's own options at once), and goes
with the run (its output kept). `restart` starts one of the run's services again (its own or one added; podman
restart: the same container) and waits for its ready port. `files` names what the start's services wrote into
their files= folder (a folder of the run on this host: the pcap service's captures), a stopped session's too; `get`
copies one out (--json: base64 pieces, how the app takes one from another host). A service's output: `sandbox-ai
logs START --service NAME [--follow]`.

The agent was started without it: `$SANDBOX_AI_SERVICES` (a start's) does not name it; the agent's intro
(/sandbox/session/INTRO.md, when the run has one) does - tell it. `remove` ends one added while it runs.

--json prints one object: {"ok": true, ...} or {"ok": false, "error", "code", "restart"} (code: refused, restart -
only a new start gives it -, paused, not-running, failed).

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
import shutil
import stat
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent


def textout():
    """textout.py beside this file (tables, sizes, times; colour only for a terminal): the one copy of this process."""
    loaded = sys.modules.get("sandbox_ai_textout")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout", HERE / "textout.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_textout", made)
    return loaded
COMPONENT = "service"
_live = None


def live():
    """browser_live.py: the running start's checks, its supervisor's op, the run's records - shared."""
    global _live
    if _live is None:
        spec = importlib.util.spec_from_file_location("sandbox_browser_live_for_services", HERE / "browser_live.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _live = loaded
    return _live


def services():
    return live().services()


def launcher():
    return live().launcher()


def printable(text):
    return live().printable(text)


def refused(*args, **kwargs):
    return live().Refused(*args, **kwargs)


def lacking(error):
    """The services' own refusal ERROR as this command's: with what makes the thing it lacks (fixes.py: an image of
    sandbox-ai's own that is not built yet) its code is "fixes" - asked and done on a terminal, a fix item for a
    program (launcher.live_refusal) -, else "refused"."""
    fixes = getattr(error, "fixes", None)
    return refused(str(error), "fixes" if fixes else "refused", fixes=fixes)


def name_of(spec):
    return str(spec).partition(":")[0]


def wait_ready(service, ask, sleep=time.sleep, clock=time.monotonic, ended=None):
    """Until the service's ready port answers in the sandbox (the supervisor looks, as await_services does at a
    start); None when it does or it waits for none, else why not: (True, its exit status) when ENDED() says its
    container ended meanwhile (looked at each round: never the whole timeout for a container that is gone, class
    review R2C-4), else (False, what did not come up)."""
    port = services().ready_port(service)
    if port is None:
        return None
    deadline = clock() + max(1, min(int(service.get("ready_timeout") or 60), 600))
    while not ask({"op": "component", "action": "ready", "component": COMPONENT, "port": port}).get("ready"):
        status = ended() if ended is not None else None
        if status is not None:
            return True, status
        if clock() > deadline:
            return False, f"it did not accept connections on port {port} within {service.get('ready_timeout')} s"
        sleep(0.25)
    return None


def container_ended(a, container, run):
    """The exit status of CONTAINER when it has ended ("?" when Podman does not say it), else None (running, or
    Podman cannot say: then the wait goes on as before)."""
    try:
        done = run(launcher().podman_command(a, "inspect", "--format", "{{.State.Status}} {{.State.ExitCode}}",
                                             container), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                   timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    out = done.stdout.decode(errors="replace") if isinstance(done.stdout, bytes) else str(done.stdout or "")
    words = out.split()
    if done.returncode != 0 or len(words) < 1 or words[0] not in ("exited", "stopped", "dead"):
        return None
    return words[1] if len(words) > 1 and re.fullmatch(r"-?\d{1,4}", words[1]) else "?"


def last_lines(path, count=3):
    """The last COUNT lines of the kept output PATH that say something, as one line ("" when none)."""
    try:
        with open(path, "rb") as stream:
            stream.seek(0, os.SEEK_END)
            stream.seek(max(0, stream.tell() - 8192))
            text = stream.read().decode(errors="replace")
    except (OSError, TypeError):
        return ""
    lines = [printable(line.strip()) for line in text.splitlines() if line.strip()]
    return " / ".join(line[:300] for line in lines[-count:])


def hosts_names(path, name, add=True):
    """NAME on the loopback lines of the sandbox's hosts file PATH (or off them), changed in place. Where the agent
    reads it: the launcher binds the run's session/hosts over /etc/hosts of the agent's container (and the browser's
    and each service's); Firejail inside runs --noprofile without --private-etc, so its mount namespace has that same
    bind - one file (one inode) for every reader. A file put in its place (rename) would not reach them; written in
    place it does, as `sandbox-ai net allow` writes the names it pins (net.update_hosts, under the same lock)."""
    with open(path, "r+", encoding="utf-8") as stream:
        lines = stream.read().split("\n")
        changed = []
        for line in lines:
            words = line.split()
            if words and words[0] in ("127.0.0.1", "::1"):
                words = [w for w in words if w != name] + ([name] if add else [])
                line = " ".join(words)
            changed.append(line)
        stream.seek(0)
        stream.write("\n".join(changed))
        stream.truncate()


def loopback_names(path):
    """The names on the loopback lines of the sandbox's hosts file PATH (set(): none, or it cannot be read)."""
    try:
        lines = Path(path).read_text(encoding="utf-8").split("\n")
    except (OSError, UnicodeError):
        return set()
    return {name for line in lines for name in line.split()[1:] if line.split()[:1] in (["127.0.0.1"], ["::1"])}


def without(options, name):
    """(OPTIONS without their --service NAME[:...], the spec they had for NAME or None)."""
    kept, own, index = [], None, 0
    while index < len(options):
        token = options[index]
        head, _, value = token.partition("=")
        if head == "--service":
            spec = value or (options[index + 1] if index + 1 < len(options) else "")
            if name_of(spec) == name:
                own = spec
                index += 1 if value else 2
                continue
        kept.append(token)
        index += 1
    return kept, own


def keep_options(entry, option):
    """OPTION (--service SPEC) into the saved options of the start ENTRY, in place of a --service of that name."""
    sessions = live().mcp().starts_module().module("sessions")
    with sessions.session_lock(entry["id"]):
        data = sessions.load(entry["id"])
        kept, _ = without(list(data["options"]), name_of(option[1]))
        if kept + option == data["options"]:
            return False
        data["options"] = kept + list(option)
        sessions.save(entry["id"], data)
    return True


def add(start, spec, keep=False, out=print, run=None, sleep=time.sleep):
    """`sandbox-ai service add START NAME[:KEY=VALUE,...]`: see the module's text. NAME alone: the start's own
    --service NAME:... (the Board added it after the run began). {"ok", "start", "run", "name", "container", "ports",
    "kept", "agent_told", "message"}."""
    run = run or subprocess.run
    bl, l = live(), launcher()
    entry, record, data = bl.target(start, ["--service", str(spec)], component=COMPONENT, what="a service")
    # The start's own --service of that name (its options may have it, its run not): this one takes its place.
    options, own = without([str(word) for word in data.get("options") or []], name_of(spec))
    spec = own if own and ":" not in str(spec) else str(spec)
    data, option = {**data, "options": options}, ["--service", spec]
    shown, name = printable(entry["name"]), name_of(spec)
    running = {item.get("name"): item for item in record.get("services") or [] if isinstance(item, dict)}
    if name == "browser" and record.get("browser") and name not in running:
        # (the sandbox's own browser has that name: "service remove NAME browser first" was a command that fails -
        # service remove knows no browser; dead-end round R29)
        raise refused(f"{shown}'s own browser is named browser (sandbox-ai browser): give the service another name")
    if name in running:
        taken = refused(f"{shown} runs a service named {printable(name)} already: sandbox-ai service remove {shown} "
                        f"{printable(name)} first")
        taken.replace = ["service", "remove", entry["name"], name]  # (main asks - No first - removes it, adds it anew)
        raise taken
    a = bl.arguments(entry, record, data, option)
    # files=: its folder in the run's log directory, under the session's key (or the run's id) as at a start
    a.log_dir = record.get("log_dir") if isinstance(record.get("log_dir"), str) else getattr(a, "log_dir", None)
    a.files_owner = entry["id"] if entry.get("kind") == "session" else record.get("run")
    # (a ready service's ports move past those of the run's services: a second postgres gets 5433 - not past those
    # of the start's own --service values, which check() makes again here with the ports they have: final review
    # 0.2.91 - a mongodb of the start met its own 27017 and refused every add, a postgres of it was told the agent at
    # 5433)
    rechecked = {name_of(value) for value in getattr(a, "service", None) or []}
    a.service_ports_taken = {port: f"the service {printable(item.get('name'))}'s"
                             for item in record.get("services") or [] if isinstance(item, dict)
                             and item.get("name") not in rechecked for port in item.get("ports") or []
                             if isinstance(port, int)}
    try:
        found = services().check(a, l.launcher_namespace())
    except ValueError as exc:
        raise lacking(exc) from None
    service = next((item for item in reversed(found) if item["name"] == name), None)
    if service is None:
        raise refused(f"--service {printable(spec)}: not a service of this start")
    taken = {port for item in running.values() for port in item.get("ports") or []}
    clash = sorted(set(service["ports"]) & taken)
    if clash:
        raise refused(f"--service {printable(name)}: port {clash[0]} is a port of the service "
                      f"{printable(next(n for n, item in running.items() if clash[0] in (item.get('ports') or [])))} "
                      "of this run")
    a.services = [service]  # (the run's others run already: only this one is prepared and started)
    try:
        services().prepare(a, l.launcher_namespace(), run)
    except ValueError as exc:
        raise lacking(exc) from None
    pod = record.get("pod") or l.pod_name(a, record["run"])
    session = Path(record.get("session_dir") or "")
    if not record.get("session_dir") or not (session / "hosts").is_file():
        restart = bl.restart_words(entry["name"], option)
        raise refused(f"{shown}: its session folder is not there; restart it with the service: sandbox-ai "
                      f"{shlex.join(restart)}", "restart", restart)

    if name in loopback_names(session / "hosts") | {"localhost", "agent-sandbox", pod}:
        # (its name goes onto the loopback lines and off them again at remove: never one the sandbox has already)
        raise refused(f"--service {printable(name)}: that name is the sandbox's own (its /etc/hosts has it on the "
                      "loopback): give the service another name")

    bench = services().bench_module()
    if bench.is_bench(service):
        # A workbench: this start's keys into the agent's HOME (~/.ssh), the run's CA from its directory.
        home = record.get("agent_home")
        if not isinstance(home, str) or not Path(home).is_dir():
            restart = bl.restart_words(entry["name"], option)
            raise refused(f"{shown}: the agent's HOME is not known for its run, where the workbench's key goes; "
                          f"restart it with the service: sandbox-ai {shlex.join(restart)}", "restart", restart)
        if not getattr(a, "control_dir", None) and isinstance(record.get("directory"), str):
            a.control_dir = record["directory"]
        try:
            bench.prepare_home(a, home, [service])
        except (OSError, ValueError) as exc:
            raise refused(f"the workbench {printable(name)}: {printable(exc)}", "failed") from None

    def ask(request):
        try:
            return bl.mcp().net_module().ask(record["directory"], request)
        except ValueError as exc:
            raise refused(f"its supervisor: {printable(exc)}") from None
    container = services().container_name(pod, service)
    with bl.mcp().run_lock(record):
        current = bl.mcp().starts_module().read_json(bl.run_json(record)) or {}
        if any(isinstance(item, dict) and item.get("name") == name for item in current.get("services") or []):
            raise refused(f"{shown} got a service named {printable(name)} meanwhile")
        ask({"op": "component", "action": "add", "component": COMPONENT, "ports": list(service["ports"]),
             "ca": bench.is_bench(service)})  # (a workbench trusts the run's CA: apt, pip, npm through the proxy)
        try:
            services().start_member(a, pod, service, session, l.launcher_namespace(), run,
                                    services().enforceable(a, l.launcher_namespace()))
        except ValueError as exc:
            raise refused(f"the service {printable(name)} did not start: {printable(exc)}", "failed") from None
        try:  # (started: whatever fails from here, the container goes - never one without its record)
            why = wait_ready(service, ask, sleep, ended=lambda: container_ended(a, container, run))
        except BaseException:
            bl.remove(a, record, container, run, name)
            raise
        if why:
            kept_log = bl.remove(a, record, container, run, name)
            ended, said = why
            if ended:
                words = last_lines(kept_log) if kept_log else ""
                raise refused(f"the service {printable(name)} ended (exit {said}) before it accepted connections"
                              + (f": {words}" if words else "") + "; it was removed"
                              + (f" - its output: {kept_log}" if kept_log else ""), "failed")
            raise refused(f"the service {printable(name)} did not come up ({said}); it was removed"
                          + (f" - its output: {kept_log}" if kept_log else ""), "failed")
        try:
            with bl.mcp().net_module().hosts_lock(record):  # (net allow writes the same file under this lock)
                hosts_names(session / "hosts", name)
        except OSError as exc:
            bl.remove(a, record, container, run, name)
            raise refused(f"the service {printable(name)}: the sandbox's hosts file could not be changed "
                          f"({printable(exc)}); it was removed", "failed") from None
        ready = services().ready_module()
        if ready.kind_of(service):  # its variables (DATABASE_URL ...) for the agent: /sandbox/session/services.env
            a.services = [item for item in found if item["name"] != name] + [service]
            # (the services added live before, which no option makes again: their lines kept, their names taken)
            added_live = [item.get("name") for item in current.get("services") or [] if isinstance(item, dict)
                          and item.get("live") and item.get("name") not in {s["name"] for s in a.services}]
            used = ready.block_names(ready.kept_blocks(session, added_live))
            variables = next((list(own) for item, own in ready.named(a, False, used=used) if item is service), [])
            ready.write_env_file(a, session, keep=added_live)
            a.services = [service]
        entry_record = {**services().record_entries(a, pod)[0], "live": True,
                        "added": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        if ready.kind_of(service):
            entry_record["variables"] = variables
        others = [item for item in current.get("services") or [] if isinstance(item, dict)]
        added = [item for item in current.get("components_added") or [] if isinstance(item, dict)
                 and not (item.get("component") == COMPONENT and item.get("name") == name)]
        bl.mcp().starts_module().rewrite_json(bl.run_json(record), {
            "services": others + [entry_record],
            "components_added": added + [{"component": COMPONENT, "name": name, "option": option,
                                          "time": entry_record["added"]}]})
    ports = ", ".join(f"localhost:{port}" for port in service["ports"]) or "no port"
    bl.note_event(entry, record, "component-add", f"{name} ({ports})", COMPONENT)
    told = module_intro().refresh(record)
    kept = False
    if keep:
        try:
            kept = keep_options(entry, option) or True
        except (OSError, ValueError) as exc:
            out(f"  not kept for its later starts: {printable(exc)}")
    l.LOG.info("services", f"service add {entry['name']}: {shlex.join(option)}" + (" (kept)" if kept else ""))
    message = (f"{shown} has the service {printable(name)} now ({ports}; also {printable(name)}:PORT; its output: "
               f"podman logs {container})" + (", kept for its later starts" if kept else "")
               + (f"; its variables ({', '.join(entry_record['variables'])}) are in "
                  f"/sandbox/session/{services().ready_module().ENV_FILE}" if entry_record.get("variables") else "")
               + ". The agent was "
               "started without it: $SANDBOX_AI_SERVICES does not name it, " + (
                   f"its intro ({module_intro().PATH}) does" if told else "its intro does not (none in this run)")
               + " - tell it.")
    out(message)
    out("  " + services().UNCHECKED)
    for note in services().notes(a):  # (its capabilities and its folder: said once, as at a start)
        if note.startswith(f"service {name}: capabilities") or note.startswith(f"service {name}: its files"):
            out(f"  warning: {printable(note)}" if "capabilities" in note[:len(name) + 30] else f"  {printable(note)}")
    return bl.mcp().project_note(a, {"ok": True, "start": entry["name"], "run": record.get("run"), "name": name,
                                     "container": container, "ports": service["ports"], "kept": bool(kept),
                                     "agent_told": told, "message": message}, out)


def module_intro():
    return live().module("intro")


def saved_service(data, name):
    """The value of the --service of the kept start DATA (session.json: its saved options) that makes the service
    NAME, or None."""
    options = list((data or {}).get("options") or []) if isinstance(data, dict) else []
    for index, word in enumerate(options):
        word = str(word)
        value = word.partition("=")[2] if word.startswith("--service=") else \
            str(options[index + 1]) if word == "--service" and index + 1 < len(options) else None
        if value and value.split(":", 1)[0] == name:
            return value
    return None


def remove(start, name, out=print, run=None):
    """`sandbox-ai service remove START NAME`: a service added while it runs ended now (its output kept), its name
    out of the sandbox's hosts file and run.json. A service of the start's own is ended with the start."""
    run = run or subprocess.run
    bl = live()
    entry, record, data = bl.target(start, ["--service", name], need_live=False, component=COMPONENT,
                                    what="a service")
    shown = printable(entry["name"])
    found = next((item for item in record.get("services") or [] if isinstance(item, dict)
                  and item.get("name") == name), None)
    if found is None:
        raise refused(f"{shown} runs no service named {printable(name)}")
    if not found.get("live"):
        value = saved_service(data, name)
        if value is None:  # (no kept session that names it: nothing to start again without it)
            raise refused(f"the service {printable(name)} is one of {shown}'s start: it ends with the start")
        # (dead-end round R08: its restart without it, as words a program and a terminal offer - never "VALUE")
        restart = ["resume", entry["name"], "--restart", "--drop-option", f"service={value}"]
        raise refused(f"the service {printable(name)} is one of {shown}'s start: it ends with the start, or with a "
                      f"restart without it: sandbox-ai {shlex.join(restart)}", "restart", restart)
    container = found.get("container")
    if not isinstance(container, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,200}-service-[a-z0-9_.-]+",
                                                          container):
        raise refused(f"{shown}: the container of the service {printable(name)} is not known")
    from types import SimpleNamespace
    a = SimpleNamespace(podman_url=None, backend="podman", control_dir=Path(record["directory"]), run_id=record["run"])
    with bl.mcp().run_lock(record):
        failed = []
        kept = bl.remove(a, record, container, run, name, failed=failed)
        if failed:  # (still there: run.json keeps it, so the same stop removes it once Podman can)
            raise bl.not_removed(shown, f"the service {printable(name)}", failed)
        with contextlib.suppress(OSError), bl.mcp().net_module().hosts_lock(record):
            hosts_names(Path(record.get("session_dir") or "") / "hosts", name, add=False)
        current = bl.mcp().starts_module().read_json(bl.run_json(record)) or {}
        bl.mcp().starts_module().rewrite_json(bl.run_json(record), {
            "services": [item for item in current.get("services") or [] if isinstance(item, dict)
                         and item.get("name") != name],
            "components_added": [item for item in current.get("components_added") or [] if isinstance(item, dict)
                                 and not (item.get("component") == COMPONENT and item.get("name") == name)]})
        if record.get("session_dir"):  # (its variables out of /sandbox/session/services.env: nothing runs there)
            services().ready_module().drop_env_block(record["session_dir"], name)
    with contextlib.suppress(ValueError):
        bl.mcp().net_module().ask(record["directory"], {"op": "component", "action": "remove", "component": COMPONENT})
    bl.note_event(entry, record, "component-remove", name, COMPONENT)
    module_intro().refresh(record)
    message = f"{shown}: the service {printable(name)} was stopped" + (f" (its output: {kept})" if kept else "")
    out(message)
    return {"ok": True, "start": entry["name"], "run": record.get("run"), "name": name, "removed": True,
            "message": message}


# --- what a start's services wrote: files (files=, the pcap service's captures), output, a restart -----------------

FILES_FOLDER = "service-files"  # (services.FILES_FOLDER)
CHUNK = 4 << 20                 # bytes of a file one `service get --json` answer carries (base64), at most
FILES_MOST = 2000               # files a listing names at most


def start_entry(start):
    """(entry, its running record or None) of the agent start START (sandbox-ai list; a stopped session too)."""
    bl = live()
    try:
        entry = bl.mcp().starts_module().find(str(start))
    except ValueError as exc:
        raise refused(str(exc)) from None
    if entry.get("kind") == "mcp":
        raise refused(f"{printable(entry['name'])} is an MCP server's sandbox: it has no services")
    record = bl.mcp().net_module().running().get(entry.get("run") or "") if entry.get("run") else None
    return entry, record if isinstance(record, dict) else None


def files_bases(entry, record):
    """The folders that hold the files= folders of the start ENTRY's services (services.files_dir): those its running
    record names, and OWNER in service-files/ of its log directory and of the state folder (OWNER: a session's key,
    a run's id)."""
    found = []
    for item in (record or {}).get("services") or []:
        if isinstance(item, dict) and isinstance(item.get("files"), str) and item["files"].startswith("/"):
            found.append(Path(item["files"]).parent)
    owner = entry["id"] if entry.get("kind") == "session" else entry.get("run") or entry.get("id")
    log_dir = (record or {}).get("log_dir")
    if not isinstance(log_dir, str):
        with contextlib.suppress(Exception):  # (no logs module or entry: the state folder below)
            log_dir = str(live().module("logs").entry_log_dir(entry) or "") or None
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"
    for base in ([Path(log_dir)] if isinstance(log_dir, str) and log_dir else []) + [state]:
        if owner and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", str(owner)):
            found.append(base / FILES_FOLDER / str(owner))
    return list(dict.fromkeys(found))


def file_rows(start):
    """(entry, [{"service", "folder", "name", "size", "modified", "path"}]): every file the services of START wrote
    into their files= folders, newest first. NAME is FOLDER/FILE (FOLDER: SERVICE-TIME, one start of the service);
    no link is followed, only regular files are named."""
    entry, record = start_entry(start)
    rows = []
    for base in files_bases(entry, record):
        try:
            folders = sorted(p for p in base.iterdir() if p.is_dir() and not p.is_symlink()
                             and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,23}-\d{8}-\d{6}", p.name))
        except OSError:
            continue
        for folder in folders:
            try:
                names = sorted(folder.iterdir())
            except OSError:
                continue
            for path in names:
                try:
                    info = path.lstat()
                except OSError:
                    continue
                if not stat.S_ISREG(info.st_mode):
                    continue
                rows.append({"service": folder.name[:-16], "folder": folder.name, "name": f"{folder.name}/{path.name}",
                             "size": info.st_size, "modified": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                                             time.gmtime(info.st_mtime)),
                             "path": str(path)})
    rows.sort(key=lambda row: (row["modified"], row["name"]), reverse=True)
    return entry, rows[:FILES_MOST]


def files(start, out=print):
    """`sandbox-ai service files START`: the files of START's services (file_rows)."""
    entry, rows = file_rows(start)
    shown = printable(entry["name"])
    if rows:
        t = textout()
        t.grid(["MODIFIED", "SIZE", "FILE"], [[t.local_time(row["modified"]), t.size_text(row["size"]),
                                                printable(row["name"])] for row in rows], right=(1,), out=out, indent=0)
    else:
        out(f"{shown}: its services wrote no files (a service with files=, such as --service pcap, writes them)")
    return {"ok": True, "start": entry["name"], "files": rows, "folders": sorted({str(Path(row["path"]).parent)
                                                                                  for row in rows})}


def open_file(start, name):
    """(row, an open binary file) of the file NAME (FOLDER/FILE, as `service files` names it) of START; Refused for
    any other name. Opened without following a link."""
    entry, rows = file_rows(start)
    row = next((item for item in rows if item["name"] == name), None)
    if row is None:
        raise refused(f"{printable(entry['name'])} has no file {printable(name)} of a service (sandbox-ai service "
                      f"files {printable(entry['name'])})")
    try:
        fd = os.open(row["path"], os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        raise refused(f"{printable(name)}: {exc.strerror or exc}") from None
    stream = os.fdopen(fd, "rb")
    if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
        stream.close()
        raise refused(f"{printable(name)} is no regular file")
    return row, stream


def get(start, name, to=None, offset=0, as_json=False, out=print, stdout=None):
    """`sandbox-ai service get START NAME [--to PATH|-]`: the file NAME copied to PATH (default: its own name here,
    never over a file that is there), or to standard output (-). --json: {"ok", "name", "size", "offset", "data"
    (base64, at most CHUNK bytes from OFFSET), "more"} - how the app fetches one from another host, piece by piece."""
    import base64
    row, stream = open_file(start, name)
    with stream:
        if as_json:
            stream.seek(max(0, int(offset)))
            data = stream.read(CHUNK)
            at = max(0, int(offset))
            return {"ok": True, "name": row["name"], "size": row["size"], "offset": at,
                    "data": base64.b64encode(data).decode(), "more": at + len(data) < os.fstat(stream.fileno()).st_size}
        if to == "-":
            target = stdout or sys.stdout.buffer
            shutil.copyfileobj(stream, target, 1 << 20)
            target.flush()
            return {"ok": True, "name": row["name"], "to": "-"}
        path = Path(to or Path(name).name).expanduser()
        if path.is_dir():
            path = path / Path(name).name
        try:
            with open(path, "xb") as target:
                shutil.copyfileobj(stream, target, 1 << 20)
        except FileExistsError:
            # (a terminal asks - No first - and replaces it; else another --to: dead-end round R10)
            if path.is_symlink() or not path.is_file() or not launcher().FIXES.choice_asked(
                    f"{printable(path)} is there already: replace it"):
                raise refused(f"{printable(path)} is there already: give another --to") from None
            try:
                with open(path, "wb") as target:
                    shutil.copyfileobj(stream, target, 1 << 20)
            except OSError as exc:
                raise refused(f"{printable(path)}: {exc.strerror or exc}") from None
        except OSError as exc:
            raise refused(f"{printable(path)}: {exc.strerror or exc}") from None
    out(f"{printable(row['name'])} -> {printable(path)}")
    return {"ok": True, "name": row["name"], "to": str(path)}


def get_on_host(host, argv, run=None, out=print, stdout=None):
    """`sandbox-ai service get HOST:START FILE [--to PATH|-]` (ARGV: get START FILE ..., START that host's name of it):
    the file of a start of HOST (sandbox-ai hosts) fetched from there piece by piece - `service get START FILE --json
    --offset N` there, as the app fetches one - and written HERE, as get() writes one (PATH: a file that is not there,
    or a folder; -: standard output). Before, the whole command ran there: the file landed on that host and "FILE ->
    PATH" named that host's path (review 0.2.92 mcp r2). Its exit status; a failure said, nothing half written left."""
    import base64
    args = parser().parse_args(argv)
    if run is None:
        spec = importlib.util.spec_from_file_location("sandbox_hosts_for_service_get", HERE / "hosts.py")
        hosts = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hosts)
        run = hosts.run

    def pieces():
        offset = 0
        while True:
            status, text, err = run(host, ["service", "get", args.start, args.name, "--json", "--offset", str(offset)],
                                    timeout=300)
            try:
                answer = json.loads(text)
            except (TypeError, ValueError, RecursionError):
                answer = None
            if not isinstance(answer, dict) or answer.get("ok") is not True or not isinstance(answer.get("data"), str):
                said = answer.get("error") if isinstance(answer, dict) and isinstance(answer.get("error"), str) else \
                    " ".join((str(err or text or "").strip().splitlines() or [f"exit status {status}"])[-2:])
                raise refused(f"{host}: {printable(said)[:600]}")
            data = base64.b64decode(answer["data"], validate=True)
            yield data
            offset += len(data)
            if not answer.get("more") or not data:
                return
    path = None
    try:
        if args.to == "-":
            target = stdout or sys.stdout.buffer
            for data in pieces():
                target.write(data)
            target.flush()
            return 0
        path = Path(args.to or Path(args.name).name).expanduser()
        if path.is_dir():
            path = path / Path(args.name).name
        try:
            target = open(path, "xb")
        except FileExistsError:
            if path.is_symlink() or not path.is_file() or not launcher().FIXES.choice_asked(
                    f"{printable(path)} is there already: replace it"):
                path = None
                raise refused(f"{printable(args.to or Path(args.name).name)} is there already: give another --to") \
                    from None
            temporary = path.with_name(f".{path.name}.part-{os.getpid()}")
            with open(temporary, "xb") as target:
                try:
                    for data in pieces():
                        target.write(data)
                except BaseException:
                    target.close()
                    temporary.unlink()
                    path = None
                    raise
            os.replace(temporary, path)
        else:
            with target:
                for data in pieces():
                    target.write(data)
    except (OSError, ValueError) as exc:
        if path is not None:
            with contextlib.suppress(OSError):
                path.unlink()
        print(f"sandbox-ai service: {printable(getattr(exc, 'strerror', None) or exc)}", file=sys.stderr)
        return 1
    out(f"{printable(args.name)} -> {printable(path)}")
    return 0


def service_entry(start, name):
    """(entry, record, the run.json entry of its service NAME) of the running start START; Refused otherwise."""
    entry, record = start_entry(start)
    shown = printable(entry["name"])
    if record is None:
        raise refused(f"{shown} does not run: its services run only with it", "not-running")
    found = next((item for item in record.get("services") or [] if isinstance(item, dict)
                  and item.get("name") == name), None)
    container = found.get("container") if found else None
    if found is None or not isinstance(container, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_.-]{0,200}-service-[a-z0-9_.-]+", container):
        raise refused(f"{shown} runs no service named {printable(name)}")
    return entry, record, found


def engine(record):
    from types import SimpleNamespace
    return SimpleNamespace(podman_url=None, backend="podman", control_dir=Path(record["directory"]),
                           run_id=record.get("run"))


def session_runs(entry):
    """The runs a session ENTRY's folder names (session.json, exit.json: its last run) - a stopped one has none in
    sandbox-ai list."""
    found = set()
    directory = entry.get("directory") if entry.get("kind") == "session" else None
    for file in ("session.json", "exit.json") if isinstance(directory, str) else ():
        with contextlib.suppress(OSError, ValueError, AttributeError):
            run = json.loads((Path(directory) / file).read_text(encoding="utf-8")).get("run")
            if isinstance(run, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", run):
                found.add(run)
    return found


def kept_output(entry, record, name):
    """The newest output of the service NAME of ENTRY kept in its log directory (service-NAME-RUN.log), or None."""
    log_dir = (record or {}).get("log_dir")
    if not isinstance(log_dir, str):
        with contextlib.suppress(Exception):  # (no logs module or entry: the run ids below)
            log_dir = str(live().module("logs").entry_log_dir(entry) or "") or None
    runs = {str(entry.get(key)) for key in ("run", "id") if entry.get(key)} | {f"session-{entry.get('id')}"}
    runs |= session_runs(entry)  # (a stopped session: its last run, as its folder recorded it)
    if not log_dir:
        return None
    found = [path for run in runs for path in Path(log_dir).glob(f"service-{name}-{run}.log")
             if path.is_file() and not path.is_symlink()]
    return max(found, key=lambda path: path.stat().st_mtime) if found else None


def logs_command(start, name, lines=None, follow=False, as_json=False, run=None, out=print):
    """`sandbox-ai logs START --service NAME [--follow] [--lines N] [--json]`: what the service's container wrote
    (podman logs, on this host); once it is gone, its output kept in the log directory. --json: {"ok", "start",
    "service", "state", "exit", "source", "lines"}."""
    run = run or subprocess.run
    count = 200 if lines is None else lines
    try:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,23}", str(name)):
            raise refused(f"--service {printable(name)}: no service's name")
        entry, record = start_entry(start)
        found = next((item for item in (record or {}).get("services") or [] if isinstance(item, dict)
                      and item.get("name") == name), None)
        container = found.get("container") if found else None
        if record is not None and isinstance(container, str):
            argv = launcher().podman_command(engine(record), "logs", *(["--tail", str(count)] if count else []),
                                             *(["--follow"] if follow and not as_json else []), container)
            if follow and not as_json:
                return subprocess.call(argv, stdin=subprocess.DEVNULL)
            done = run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            if done.returncode == 0:
                data = b"".join(part if isinstance(part, bytes) else str(part).encode()
                                for part in (done.stdout, done.stderr) if part)
                return said_lines(entry, name, data, "podman", record, found, as_json, out, run)
        path = kept_output(entry, record, name)
        if path is None:
            raise refused(f"{printable(entry['name'])}: no output of a service {printable(name)} (sandbox-ai list "
                          "names its services)")
        data = path.read_bytes()[-(8 << 20):]
        if count:
            data = b"\n".join(data.splitlines()[-count:])
        return said_lines(entry, name, data, str(path), None, None, as_json, out, run)
    except (OSError, ValueError) as exc:
        if as_json:
            out(json.dumps(launcher().live_refusal(exc), indent=2))
        else:
            print(f"sandbox-ai logs: {printable(exc)}", file=sys.stderr)
        return 1


def said_lines(entry, name, data, source, record, found, as_json, out, run):
    text = [printable(line) for line in data.decode(errors="replace").splitlines()]
    if not as_json:
        for line in text:
            out(line)
        return 0
    state = {"state": None, "exit": None}
    if record is not None and found is not None:
        with contextlib.suppress(Exception):  # (a state that cannot be read: the row as it is)
            rows = [{"name": name, "container": found["container"]}]
            live().module("service_state").annotate([(rows, record)], run=run)
            state = {"state": rows[0].get("state"), "exit": rows[0].get("exit")}
    out(json.dumps({"ok": True, "start": entry["name"], "service": name, **state, "source": source, "lines": text},
                   indent=2))
    return 0


def restart(start, name, out=print, run=None, sleep=time.sleep):
    """`sandbox-ai service restart START NAME`: the service's container started again (podman restart: the same
    container, its namespaces and checks as made at its start), waited for until its ready port answers; run.json
    says "restarting" meanwhile (sandbox-ai list: its state)."""
    run = run or subprocess.run
    bl = live()
    entry, record, found = service_entry(start, name)
    shown, container, a = printable(entry["name"]), found["container"], engine(record)

    def mark(value):
        with bl.mcp().run_lock(record):
            current = bl.mcp().starts_module().read_json(bl.run_json(record)) or {}
            bl.mcp().starts_module().rewrite_json(bl.run_json(record), {"services": [
                {**item, "restarting": value} if isinstance(item, dict) and item.get("name") == name else item
                for item in current.get("services") or [] if isinstance(item, dict)]})
    mark(True)
    try:
        done = run(launcher().podman_command(a, "restart", "--time", "10", container), stdin=subprocess.DEVNULL,
                   capture_output=True, text=True, timeout=180)
        if done.returncode != 0:
            raise refused(f"the service {printable(name)} of {shown} did not restart: "
                          f"{printable((done.stderr or '').strip()[-300:]) or 'podman restart failed'}", "failed")
        port = found.get("ready")
        if isinstance(port, int) and not isinstance(port, bool):
            def ask(request):
                try:
                    return bl.mcp().net_module().ask(record["directory"], request)
                except ValueError as exc:
                    raise refused(f"its supervisor: {printable(exc)}") from None
            why = wait_ready({"ready": port, "ports": [port], "ready_timeout": found.get("ready_timeout") or 60},
                             ask, sleep, ended=lambda: container_ended(a, container, run))
            if why:
                ended, said = why
                words = services_state().last_lines(container, run)
                raise refused(f"the service {printable(name)} of {shown} " + (
                    f"ended (exit {said}) after its restart" if ended else f"did not come up again ({said})")
                    + (f": {words}" if words else ""), "failed")
    finally:
        mark(False)
    bl.note_event(entry, record, "component-change", f"{name} restarted", COMPONENT)
    message = f"{shown}: the service {printable(name)} was restarted"
    out(message)
    return {"ok": True, "start": entry["name"], "name": name, "restarted": True, "message": message}


def start_services(start):
    """(entry, rows) of the services of START: its run's (running), else the --service of its kept options
    (stopped). Each row {name, kind, ports, variables, state, live}."""
    entry, record = start_entry(start)
    ready = services().ready_module()
    rows = []
    if record is not None:
        for item in record.get("services") or []:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                rows.append({"name": item["name"], "kind": item.get("kind") if isinstance(item.get("kind"), str)
                             else "", "ports": [p for p in item.get("ports") or [] if isinstance(p, int)],
                             "variables": [v for v in item.get("variables") or [] if isinstance(v, str)],
                             "state": "running", "live": item.get("live") is True})
        return entry, rows
    options = []
    with contextlib.suppress(OSError, ValueError, AttributeError, TypeError):
        options = json.loads((Path(entry["directory"]) / "session.json").read_text(encoding="utf-8"))["options"]
    values = [options[i + 1] for i, word in enumerate(options[:-1]) if word == "--service"] + [
        word.partition("=")[2] for word in options if isinstance(word, str) and word.startswith("--service=")]
    for value in values:
        with contextlib.suppress(ValueError, TypeError):
            service = services().parse_spec(str(value))
            kind = service["image"] if service["image"] in ready.kinds() else ""
            if kind:
                service = services().parse_spec(services().with_template(str(value), kind))
            rows.append({"name": service["name"], "kind": kind, "ports": service["ports"],
                         "variables": list(ready.variables(None, {**service, "ready_kind": kind}, False))
                         if kind else [], "state": "stopped", "live": False})
    return entry, rows


def list_command(start=None, out=print):
    """`sandbox-ai service list [START]` (alias catalog): the ready services (name, what, version, ports, built here,
    the agent's variables), or the services of START."""
    ready = services().ready_module()
    if start is None:
        rows = ready.catalog()
        ready.show_catalog(rows, out)
        return {"ok": True, "services": rows}
    entry, rows = start_services(start)
    ready.show_running(entry["name"], rows, out, printable)
    return {"ok": True, "start": entry["name"], "services": rows}


def services_state():
    return live().module("service_state")


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai service", formatter_class=live().module("agents_live").help_style,
                                description="A service (--service) for a start while it runs: the same container "
                                            "beside the agent, on its network, as a start gives it.")
    commands = p.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", aliases=["catalog"], help="the ready services (postgres, redis ...); START: "
                                                                     "that start's services")
    listing.add_argument("start", metavar="START", nargs="?", help="a start (sandbox-ai list): its services")
    listing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    adding = commands.add_parser("add", help="start a service beside a running start now")
    adding.add_argument("start", metavar="START", help="the running start (sandbox-ai list)")
    adding.add_argument("spec", metavar="NAME[:KEY=VALUE,...]", help="as --service takes it (image=, port=, ...)")
    adding.add_argument("--keep", action="store_true", help="also put --service into the start's options (its later "
                                                            "starts)")
    adding.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    removing = commands.add_parser("remove", help="end a service added while the start runs")
    removing.add_argument("start", metavar="START")
    removing.add_argument("name", metavar="NAME")
    removing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    again = commands.add_parser("restart", help="start a service of a running start again (its output: logs START "
                                                "--service NAME)")
    again.add_argument("start", metavar="START")
    again.add_argument("name", metavar="NAME")
    again.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    listing = commands.add_parser("files", help="the files a start's services wrote (files=: the pcap service's "
                                                "captures)")
    listing.add_argument("start", metavar="START", help="a start (sandbox-ai list; a stopped session too)")
    listing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    getting = commands.add_parser("get", help="copy one of those files out")
    getting.add_argument("start", metavar="START")
    getting.add_argument("name", metavar="FILE", help="as sandbox-ai service files names it (FOLDER/FILE)")
    getting.add_argument("--to", metavar="PATH", help="where to (a file that is not there, or a folder; - : standard "
                                                      "output); default: its name here")
    getting.add_argument("--json", action="store_true", help="the file as base64 in JSON, 4 MiB from --offset (for "
                                                             "programs)")
    getting.add_argument("--offset", type=int, default=0, metavar="BYTES", help="with --json: from this byte on")
    return p


def main(argv, out=print):
    args = parser().parse_args(argv)
    talk = (lambda line: print(line, file=sys.stderr)) if args.json else out
    def work():
        if args.command in ("list", "catalog"):
            return list_command(args.start, out=(lambda line: None) if args.json else out)
        if args.command == "files":
            return files(args.start, out=talk)
        if args.command == "get":
            if args.offset < 0:
                raise refused("--offset is 0 or more")
            return get(args.start, args.name, args.to, args.offset, args.json, out=talk)
        if args.command == "restart":
            return restart(args.start, args.name, out=talk)
        return add(args.start, args.spec, args.keep, out=talk) if args.command == "add" else \
            remove(args.start, args.name, out=talk)
    try:
        try:
            result = work()
        except ValueError as exc:
            replace = getattr(exc, "replace", None)
            if replace and not args.json and launcher().FIXES.on_terminal():
                print(f"sandbox-ai service: {printable(exc)}", file=sys.stderr)
                if not launcher().FIXES.choice_asked(f"remove the running service {printable(replace[3])} and add "
                                                     "it anew (what it holds ends with it)") or \
                        launcher().FIXES.run_one(["sandbox-ai", *replace], True)[0] != 0:
                    raise ValueError("not added (the service that runs stays)") from None
                result = work()
            elif not getattr(exc, "fixes", None) or args.json:
                raise
            else:
                # (its image is not built: asked on a terminal, built there, and the service added - as a start does)
                launcher().offer_fixes(exc, about="this command", again="run it again")
                result = work()
    except (OSError, ValueError, RuntimeError) as exc:
        if args.json:
            out(json.dumps(launcher().live_refusal(exc), indent=2))
        else:
            print(f"sandbox-ai service: {printable(exc)}", file=sys.stderr)
            offered = launcher().FIXES.restart_offered(exc)  # (asked on a terminal, done here - as the browser's)
            if offered is not None:
                return offered
        return 1
    if args.json:
        out(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
