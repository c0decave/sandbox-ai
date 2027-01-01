#!/usr/bin/env python3
"""A session with its state to another system: exported into an archive, imported from one, duplicated here, or
copied and moved to a host of `sandbox-ai hosts` in one command.

  sandbox-ai session export NAME OUT.tar.gz [--with-workspace] [--no-checkpoints] [--include-secrets [--yes]]
  sandbox-ai session import FILE|- [--as NAME] [--map LOCAL=REMOTE]... [--no-workspace] [--check] [--replace]
                            [--grant-approvals] [--yes] [--json]
  sandbox-ai session duplicate NAME NEW [--with-workspace] [--map LOCAL=REMOTE]... [--no-checkpoints]
                            [--include-secrets] [--grant-approvals] [--yes] [--json]
  sandbox-ai session copy|move NAME HOST [--as NAME] [--map LOCAL=REMOTE]... [--with-workspace] [--no-checkpoints]
                            [--include-secrets] [--grant-approvals] [--yes] [--check] [--replace] [--config-only]

The state of a session: its configuration (the options it starts with, its trusted project file's merged in, as
`session copy` always took it), its HOME with the agent's own session files - so that the agent continues its
conversation at the other end (`sandbox-ai resume NAME`) -, the project's agent memory (CLAUDE.md, AGENTS.md, ...,
Claude's auto memory: the live copy in the HOME while it runs, else the project's memory store), the checkpoints of
its workspaces (`sandbox-ai checkpoint`; --no-checkpoints leaves them out), and the network approvals it was given:
what you allowed with `sandbox-ai net allow` and the approvals answered for its run, and what was allowed "always" for
its project, and what its run released "for the run" and nothing saved (kept with the session; the next resume there asks
about it: release these again for this run?). Never in it unless asked each time: logins, keys and files with a placeholder of a secret
(--include-secrets, asked: whoever has the archive can log in as you). Never at all: the canaries planted in its HOME
(the sandbox at the other end gets its own), its supervisor's sockets and records of this machine.

The workspace (/work: a folder of this machine) is mapped by default: the import starts it on the folder of the same
path there, or where --map LOCAL=REMOTE says. --with-workspace takes its files along into the archive (links,
sockets and devices are left out and listed); the import puts them where the workspace is mapped to - a folder that
is not there yet or is empty (never mixed into one that has files).

A running session is paused (frozen: sandbox-ai pause) for the moment of the snapshot, so that its HOME, memory and
workspace are consistent; a copy or duplicate thaws it right after, a move keeps it paused until it runs at the other
end and then stops it here (a move that fails there thaws it again).

The archive is untrusted input to `session import`, wherever it came from: read as a stream, never extracted by tar
itself - only folders and regular files below its one top folder (no absolute path, no '..', no link, hard link,
device, FIFO or sparse file: the whole archive is refused), every file written by this process with O_EXCL and
O_NOFOLLOW into a private staging folder, its mode cut to the owner's read/write (and execute) bits (no setuid,
setgid, sticky bit), within the export's limits (one file, all files, their number, folders deep, tar headers),
keeping room on the disk; its manifest.json (schema, version) must list every file with its size and SHA-256, and
every file must match it. The checkpoints' content is hashed again into the store (an object whose content is not
its name refuses the archive). Its configuration is checked like a start's: the agent is one sandbox-ai has, the
options parse, options a session never saves (its HOME, sockets, pod, name) refuse it, the folders are mapped, and
the launcher's own dry run (session check_start: the administrator's policy, the security mode, private locations,
devices, the network) must pass before anything is kept. Options that give the sandbox secrets of this machine
(--api-key, --env, --git-token-*, --auth-file, ...) or folders of it other than its workspace are listed and asked
first (--yes where nothing can ask). Its network approvals are shown and granted again only when asked
(--grant-approvals, asked; --yes): as options of that session (--allow-host, --allow-tcp), never silently and never
for the project.

Over SSH (copy, move) the archive goes as the standard input of `sandbox-ai session import -` there: the host needs
only sshd and a sandbox-ai with `session import` (0.1.193 on), no rsync or scp; it checks what arrives as above, then
`session resume` starts it there. --config-only copies only the configuration, as before 0.1.193.

What a copy or move does, in order (0.2.73; user reports 2026-12-09):
  1. checking: the host is asked whether it takes a state (`session import --help`, 60 s), then a small archive of the
     configuration (no HOME is read, nothing is paused) goes to `session import - --check` there with the sizes that are
     coming (--expect-bytes, --expect-workspace-bytes): the host looks at the folders it needs - the one that stops it is
     named, not a bare "Permission denied: '/mnt/ext'" of a folder far above -, measures the room on its disks (what it
     needs, what is free), the name and the launcher's dry run. At most CHECK_SECONDS; --check ends here.
  2. transferring: the session is paused (a running one) and its state is packed and sent in one pass as the standard
     input of the import there - no archive is kept here, none needs room (--via-file: written to a file here first, after
     the room for it is measured). A transfer that moves no byte and hears no word for STREAM_IDLE seconds is ended.
     What the tools fetch again (state_classes.regenerable: download caches, build output; not models, not
     toolchains) is left out unless --include-caches; the size of it is said. A HOME that `gc --pack` packed is unpacked first.
  3. importing: the host checked it again and keeps it (phases unpacking, importing there).
  4. starting: `session resume` there. 5. cleaning: the pause taken away (a copy right after step 2's end), a move stops
     the session here.
One transfer of a session runs at a time (transfer_guard.transfer_lock: an flock, never stale). SIGTERM and SIGHUP (the
app's Cancel, a closed terminal) raise transfer_guard.Interrupted: the connection and what it started are ended, partial
files removed, the session thawed; what a killed (SIGKILL) process left - a staging folder, a pause - is taken away by
the next transfer or import (transfer_guard.reap: its owner's pid and start time are in the folder). --progress json
says the phases and counts on standard error (transfer_progress.py).

Standard library only.
"""
import contextlib
import errno
import gzip
import hashlib
import importlib.util
import json
import os
import platform
from pathlib import Path, PurePosixPath
import re
import secrets
import shlex
import shutil
import stat
import sys
import tarfile
import threading
import time
import zlib

HERE = Path(__file__).resolve().parent
ARCHIVE_SCHEMA = "sandbox-ai-session-archive"
ARCHIVE_VERSION = 2
CHUNK = 1 << 20
HEADER_LIMIT = 1 << 20      # bytes of one tar header record (a PAX header, a GNU long name) an import reads
MANIFEST_LIMIT = 256 << 20  # bytes of the manifest (500 000 files and their checksums)
MANIFEST_PARTS = 8 << 20    # ... of which what it says besides its files (the start plan, approvals, what was released)
MANIFEST_ENTRY = 160        # ... and of one file in it besides its name (its size, its SHA-256, the JSON around them)
RECORD_LIMIT = 4 << 20      # bytes of session.json read
NAME_LIMIT = 4096           # characters of a member's name
PART_LIMIT = 255            # bytes of one part of it
RESERVE = 512 << 20         # bytes an import leaves free on the disk of its staging folder
SPACE_STEP = 64 << 20       # bytes written between two looks at the free space
OPTIONS_LIMIT = 2000        # words of a configuration
def _hidden_options():
    """hidden_options.py (the launcher's own options of one start), loaded once in this process."""
    loaded = sys.modules.get("sandbox_ai_hidden_options")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_hidden_options", HERE / "hidden_options.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_hidden_options", loaded)
    return loaded


# Options a session's saved configuration never holds (the launcher adds them at every start: its HOME, sockets,
# pod, name; or they are commands, not configuration): an archive that names one is refused.
# The launcher's own options of one start (hidden_options, R1-3) among them - but --workspaces-as-given, which a session
# started from the app keeps (run_options).
NEVER_SAVED = ("--state-dir", "--session", "--name", "--project-name", "--keep", "--no-keep", "--dry-run", "--probe",
               "--version", "--help", "--config") + tuple(
    option for option in _hidden_options().INTERNAL_OPTIONS if option != "--workspaces-as-given")
# Options that give the sandbox (or its proxy) a secret or login of the machine that starts it: asked at an import.
SECRET_OPTIONS = ("--env", "--secret-env", "--api-key", "--git-token-env", "--git-token-file", "--git-token-secret",
                  "--git-credentials", "--auth-file", "--copy", "--copy-auth", "--auth-from-session",
                  "--import-codex-auth", "--publish", "--local-config")
APPROVAL_KINDS = ("dns", "connect")  # the run's decisions that become start options again (--allow-host, --allow-tcp)

_modules = {}


def module(name):
    """sandbox-ai's NAME.py, loaded once by path (session_inspect, kits, checkpoints, net, approvals, hosts ...)."""
    if name not in _modules:
        loaded = sys.modules.get(f"sandbox_ai_{name}")
        if loaded is None:
            shared = name in module_shared()
            spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}" if shared else f"sandbox_ai_{name}_for_state",
                                                          HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            if shared:  # (one object for every module that loads it: its exceptions are caught by the class)
                loaded = sys.modules.setdefault(f"sandbox_ai_{name}", loaded)
        _modules[name] = loaded
    return _modules[name]


def module_shared():
    return ("transfer_guard", "transfer_progress", "state_classes")


def si():
    return module("session_inspect")


def printable(text):
    return si().one_line(text)


def human(size):
    return si().human(size)


class ImportRefused(ValueError):
    """The archive is not one this import takes (damaged, made otherwise, or hostile): nothing of it was kept."""


# --- the state's parts in an export --------------------------------------------------------------------------------

def start_plan(s, key, send_rules=None):
    """{"agent", "options", "agent_args", "cwd", "problems"} the session KEY starts with elsewhere (sessions.py's
    transfer_plan: its saved options with its trusted project file's merged in; --no-config at the other end).
    SEND_RULES(rules): the path there of a ruleset sent to the host (receive_rules) - a copy or move; without it (an
    export) a ruleset of this machine is a problem or stays this machine's path."""
    agent, options, agent_args, problems = s.transfer_plan(key, send_rules=send_rules)
    data = s.load(key)
    plan = {"agent": agent, "options": options, "agent_args": agent_args, "cwd": data.get("cwd"),
            "workspace": data.get("workspace"), "project": data.get("project"), "problems": [str(p) for p in problems]}
    return plan if send_rules is not None else module("transfer_mcp").packed(s, key, plan)  # (its servers along)


def add_memory(exporter, prefix, found):
    """The project's agent memory into PREFIX/memory (its paths as in a HOME: kits.memory_paths): the HOME's live copy
    while the start runs or is paused, else the project's store. {"source", "files"} or None (none)."""
    if not found.get("memory") and found.get("home") is None:
        return None
    try:
        source, root = si().memory_source(found, "auto")
    except ValueError:
        return None
    files, notes, _ = module("kits").collect(root, found["agent"])
    exporter.where = "memory/"
    taken = 0
    for relative, data in sorted(files.items()):
        if not exporter.include_secrets:
            why = si().secret_name(relative) or si().secret_content(data[:si().SCAN_BYTES])
            if why:
                exporter.leave(relative, why, secret=True)
                continue
        exporter.add_bytes(f"{prefix}/memory/{relative}", data)
        taken += 1
    return {"source": source, "files": taken, "notes": [printable(n) for n in notes[:20]]}


def object_secret(store, digest, cache):
    """Why the checkpoint object DIGEST holds a login or key (its first bytes: a private key, a placeholder)."""
    if digest not in cache:
        why = None
        with contextlib.suppress(OSError):
            fd = store.open_object(digest)
            try:
                why = si().secret_content(os.read(fd, si().SCAN_BYTES))
            finally:
                os.close(fd)
        cache[digest] = why
    return cache[digest]


def add_checkpoints(exporter, prefix, found):
    """The checkpoints of the start (sandbox-ai checkpoint list NAME) into PREFIX/checkpoints, laid out as a store
    (meta/, manifests/, objects/AB/REST: each content once). A file that is a login or key - by its name, or by its
    content - is left out of the checkpoint unless secrets are taken in: listed as skipped there, so that a restore
    never touches it. {"ids", "bytes"} or None."""
    cp = module("checkpoints")
    try:
        metas = cp.listing(run=found["id"])
    except (ValueError, OSError):
        return None
    if not metas:
        return None
    exporter.where = "checkpoints/"
    objects, cache, ids = {}, {}, []
    for meta in sorted(metas, key=lambda m: (m.get("created_ts") or 0, m["id"])):
        store = cp.store_by_name(meta["store"])
        try:
            document = store.manifest(meta["id"])
        except ValueError as exc:
            exporter.leave(meta["id"], printable(exc))
            continue
        for root in document["roots"]:
            kept = []
            for entry in root["entries"]:
                if entry[0] == "f" and not exporter.include_secrets:
                    why = si().secret_path(entry[1]) or object_secret(store, entry[5], cache)
                    if why:
                        root.setdefault("skipped", []).append([entry[1], f"{why}: not exported (--include-secrets)"])
                        exporter.leave(f"{meta['id']}/{entry[1]}", why, secret=True)
                        continue
                if entry[0] == "f":
                    objects.setdefault(entry[5], store)
                kept.append(entry)
            root["entries"] = kept
        record = {k: v for k, v in meta.items() if k not in ("store", "pruned")}
        exporter.add_bytes(f"{prefix}/checkpoints/meta/{meta['id']}.json", json.dumps(record).encode())
        exporter.add_bytes(f"{prefix}/checkpoints/manifests/{meta['id']}.json.gz",
                           gzip.compress(json.dumps(document, separators=(",", ":")).encode(), mtime=0))
        ids.append(meta["id"])
    before = exporter.bytes
    for digest, store in sorted(objects.items()):
        try:
            folder = os.open(f"{store.base}/{digest[:2]}", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError:
            exporter.leave(f"objects/{digest}", "not in the store")
            continue
        try:
            exporter.add_file(folder, digest[2:], f"{prefix}/checkpoints/objects/{digest[:2]}/{digest[2:]}",
                              f"objects/{digest}", checks=False)
        finally:
            os.close(folder)
    return {"ids": ids, "objects": len(objects), "bytes": exporter.bytes - before}


def add_workspace(exporter, prefix, found):
    """The files of the main workspace into PREFIX/workspace (--with-workspace): what the export takes of a HOME
    (regular files and folders; links, sockets, devices left out and listed; logins and keys unless asked)."""
    workspace = found.get("workspace")
    if not isinstance(workspace, str) or not os.path.isabs(workspace):
        raise ValueError(f"{printable(found['name'])} names no workspace folder of this machine to take along")
    try:
        fd = os.open(workspace, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as exc:
        raise ValueError(f"its workspace {printable(workspace)} cannot be read: {exc.strerror or exc}") from None
    exporter.where = "workspace/"
    before, files = exporter.bytes, exporter.files
    try:
        exporter.root = workspace  # (a link that names a path below it is carried: transfer_links.py)
        exporter.add_tree(fd, f"{prefix}/workspace", "")
    finally:
        os.close(fd)
    return {"host": workspace, "files": exporter.files - files, "bytes": exporter.bytes - before}


HOME_RECORD = "home-record"  # in an archive: the record of the HOME's start files at its last start (home_review)


def add_home_record(s, exporter, prefix, key):
    """The record of the session KEY's HOME at its last start (home_review.carried: what its next resume compares the
    HOME with) into PREFIX/HOME_RECORD, which an import keeps (review 092 sessions r2, G1); a text that holds a key
    is left out without --include-secrets. {"recorded", "files", "texts_left_out"} or None."""
    data = s.load(key)
    if not s.keeps_home(data) or s.own_home(data):
        return None
    found = s.home_review().carried(s.session_dir(key), None if exporter.include_secrets else (
        lambda text: si().secret_content(text.encode("utf-8", "replace")[:si().SCAN_BYTES])))
    if found is None:
        return None
    manifest, left_out = found
    # (what the export leaves out of the HOME - its canaries, which the other end plants anew, a login without
    # --include-secrets - is not there at the other end: its first resume named each "removed" - review 092 r3)
    manifest = s.home_review().without(manifest, getattr(exporter, "home_left", ()))
    exporter.add_bytes(f"{prefix}/{HOME_RECORD}/{s.home_review().MANIFEST}", json.dumps(manifest).encode())
    return {"recorded": manifest.get("recorded"), "files": len(manifest["files"]), "texts_left_out": left_out}


def tcp_of(details):
    with contextlib.suppress(Exception):  # noqa: BLE001 - not an address: not carried
        return module("net").tcp_text(details["address"], int(details["port"]))
    return None


def collect_approvals(found):
    """{"always": {"hosts", "tcp"} of the project, "run": {"hosts", "tcp"} of its current run (sandbox-ai net allow:
    given.json; the approvals answered for the run: its supervisor's decisions), "not_carried": [what]}: shown and
    granted again at the other end only when asked. Never fails the export (what cannot be read is said)."""
    result = {"always": {"hosts": [], "tcp": []}, "run": {"hosts": [], "tcp": []}, "not_carried": []}
    approvals = module("approvals")
    workspace = found.get("workspace")
    if isinstance(workspace, str) and os.path.isabs(workspace):
        with contextlib.suppress(Exception):  # noqa: BLE001 - no approvals file: none
            result["always"] = approvals.approved_for(workspace)
    entry = None
    with contextlib.suppress(Exception):  # noqa: BLE001
        entry = module("starts").find(found["id"])
    run = entry.get("run") if isinstance(entry, dict) else None
    if found.get("state") not in ("running", "paused") or not run:
        return result
    net = module("net")
    try:
        record = net.running().get(run)
    except Exception:  # noqa: BLE001 - not running here: its run is not read
        record = None
    if not record:
        return result
    given = net.given(record)
    hosts, tcp = set(given["hosts"]), set(given["tcp"])
    try:
        if found.get("state") == "paused":  # (a frozen sandbox answers nothing: its timeout is not waited for)
            raise ValueError("the session is paused")
        decided = approvals.decided(record).get("decided") or []
    except Exception as exc:  # noqa: BLE001 - its supervisor gave no answer
        decided = []
        result["not_carried"].append(f"the run's answered approvals could not be read ({printable(exc)[:200]})")
    for item in decided if isinstance(decided, list) else []:
        if not isinstance(item, dict) or item.get("decision") != "allow" or item.get("scope") not in ("run", "always"):
            continue
        details = item.get("details") if isinstance(item.get("details"), dict) else {}
        if item.get("kind") == "dns" and isinstance(details.get("name"), str):
            hosts.add(details["name"])
        elif item.get("kind") == "connect" and tcp_of(details):
            tcp.add(tcp_of(details))
        else:
            what = " ".join(str(v) for v in details.values())[:200]
            result["not_carried"].append(f"{printable(item.get('kind'))}: {printable(what)} (asked again there)")
    result["run"] = {"hosts": sorted(h for h in hosts if approvals.HOST.fullmatch(h)),
                     "tcp": sorted(t for t in tcp if approvals.valid_tcp(t))}
    return result


def collect_released(key, found):
    """The items its runs released "for the run" and nothing saved (keep.RELEASED, in the session's own folder, which an
    export does not copy): what a stop would keep - for a session that runs or is paused (the snapshot pauses it) its
    run's, kept first as the stop does (keep.remember_running; a paused run's approvals are read from its run folder) -
    and what its earlier stops kept. They go into the manifest, and the new session's next resume asks about them.
    Never fails the export: what cannot be read is left out."""
    keep = module("keep")
    if found.get("state") in ("running", "paused"):
        with contextlib.suppress(Exception):  # noqa: BLE001 - a run that cannot be read keeps what was kept before
            keep.remember_running(found["id"])
    try:
        return keep.read_released(key)
    except Exception:  # noqa: BLE001 - what cannot be read is left out of the export
        return []


def released_from(parts):
    """The items of an archive's "released" part that a stop could have kept (keep.released_item: a network item given
    for the run, each value plain), [] for the rest: an archive is data of another machine, never an option to hand to
    a start unchecked."""
    items = parts.get("released") if isinstance(parts, dict) else None
    if not isinstance(items, list):
        return []
    keep = module("keep")
    return [kept for kept in (keep.released_item(item) for item in items) if kept]


def parts_for(s, key, with_workspace=False, checkpoints=True, memory=True, plan=None, asked=None):
    """EXTRA of session_inspect.export: the session's start plan (PLAN: the one a copy made already, its ruleset sent),
    memory, checkpoints, workspace, approvals and what its runs released for the run (MEMORY False, no checkpoints and
    no workspace: a check's light archive). ASKED: {"approvals", "released"} as the running sandbox said them before
    it was paused for the snapshot (a frozen one answers nothing: each question waited for its timeout)."""
    def extra(exporter, prefix, found):
        parts = {"start": plan if plan is not None else start_plan(s, key),
                 "approvals": asked["approvals"] if asked else collect_approvals(found),
                 "released": asked["released"] if asked else collect_released(key, found)}
        parts["memory"] = add_memory(exporter, prefix, found) if memory else None
        parts["checkpoints"] = add_checkpoints(exporter, prefix, found) if checkpoints else None
        parts["workspace"] = add_workspace(exporter, prefix, found) if with_workspace else None
        # (the record its next resume compares the HOME with: not in a check's light archive, which holds no HOME)
        parts["home_record"] = add_home_record(s, exporter, prefix, key) if memory else None
        # (which session this is, for a machine that gets it twice: transfer_places.py)
        parts["origin"] = module("transfer_places").origin_of(key, s.load(key))
        parts["home_machines"] = home_machines(s, key)
        return module("transfer_canary").marked(s, key, parts)
    return extra


MACHINE = re.compile(r"[a-z0-9_]{1,20}")


def machines_of(values):
    """The processors VALUES names (an archive's "home_machines", a record's): the ones that are a processor's name,
    each once, eight at most - data of another machine."""
    return list(dict.fromkeys(value for value in texts(values, 32) if MACHINE.fullmatch(value)))[:8]


def home_machines(s, key):
    """The processors the HOME of session KEY ran on: where an import brought it from (its record's), and this
    machine's when it was started here - a session that only passed through (imported, never started, sent on) holds
    no program of this processor."""
    data = s.load(key)
    before = machines_of((data.get("imported") or {}).get("machines") if isinstance(data.get("imported"), dict) else [])
    ran = bool(data.get("run") or data.get("pod"))
    if not ran and before:
        with contextlib.suppress(Exception):  # noqa: BLE001 - no record of its starts: it did not run
            entry = module("starts").find(key)
            ran = bool(isinstance(entry, dict) and entry.get("run"))
    here = si().processor()
    return machines_of([*before, *([here] if here and (ran or not before) else [])])


@contextlib.contextmanager
def snapshot(s, key, keep_paused=False, on_paused=None):
    """The session KEY held still for a snapshot: a running one paused (frozen) and thawed again at the end - unless
    KEEP_PAUSED (a move: it stays paused until it runs at the other end). Yields {"state", "paused"}. ON_PAUSED(): it
    was paused just now (the staging folder says so: a process that dies before the thaw leaves a marker that gives
    it back)."""
    data = s.load(key)
    state = s.status(key, data)
    if state == "orphaned" and keep_paused:  # (a move: it cannot be paused - stopped first, all of it goes along: C1)
        s.stop(key)
        state = s.status(key, s.load(key))
    held = {"state": state, "paused": False}
    if state == "running":
        held["paused"] = True  # (before the pause: a signal that arrives as it returns still finds it to give back)
        try:
            s.pause(key)
            if on_paused is not None:
                on_paused()
        except BaseException:
            thaw(s, key)  # (a marker that cannot be written, a cancel: never left frozen, a move's pause too)
            raise
    try:
        yield held
    finally:
        if held["paused"] and not keep_paused:
            thaw(s, key)


def thaw(s, key):
    with contextlib.suppress(ValueError, OSError):
        if s.status(key, s.load(key)) == "paused":
            s.resume(key)


@contextlib.contextmanager
def pause_marker(s, key, keep=False):
    """ON_PAUSED of a snapshot that is no copy or move (an export, a duplicate): a staging folder that says this
    process paused the session KEY, made when it is paused and removed at the end - what a killed process leaves of it
    gives the pause back at the next transfer or import (reap_stale), as a move's marker does. KEEP: the marker stays
    when the export ended well (export --hold: the session stays paused; a failure removes it - the snapshot thaws)."""
    made = []

    def paused():
        made.append(transfer_dir(s))
        module("transfer_guard").claim(made[-1], module("transfer_atomic").hold_marker(module("transfer_guard"), key,
                                                                                         keep))
    try:
        yield paused
    except BaseException:
        keep = False
        raise
    finally:
        if not keep:
            for folder in made:
                shutil.rmtree(folder, ignore_errors=True)


def unpack_packed_home(s, key, out=None):
    """The HOME of the session KEY that `sandbox-ai gc --pack` packed into an archive is unpacked first (under the
    session's lock, as a resume does): an export would find no HOME and carry only the configuration, the agent's
    conversation left behind without a word. True when it was unpacked (said by OUT)."""
    directory = s.session_dir(key)
    if not (directory / "session.json").is_file() or not s.homepack().packed(directory):
        return False
    with s.session_lock(key):
        s.unpack_home(key, s.load(key))
    if out is not None:
        out("its HOME was packed (gc --pack): unpacked first (it stays unpacked until the next gc --pack)")
    return True


@module("transfer_canary").copies
def export_state(s, name, out, include_secrets=False, with_workspace=False, checkpoints=True, keep_paused=False,
                 held=None, include_caches=False, progress=None, light=False, stream=None, on_paused=None, plan=None,
                 hold=False):
    """`sandbox-ai session export`: the archive of the start NAME with its state (session_inspect.export with
    parts_for), a running session paused for the moment (snapshot). HELD: a dict that gets the snapshot's state.
    INCLUDE_CACHES: what a tool fetches or builds again (state_classes: caches, downloads) goes along too (else it is
    left out, listed with its size). STREAM: the archive is written to that binary stream (a pipe to another machine)
    instead of the file OUT. LIGHT: a check's archive - the start plan, approvals and released items only, no HOME,
    memory, checkpoints or workspace (and no pause). PROGRESS: transfer_progress.Progress. PLAN: the start plan
    (start_plan) a copy or move made already, with its ruleset sent to the host. HOLD (with KEEP_PAUSED: `session
    export NAME - --hold`, a relayed move's): a running session stays paused when this returns, and the marker that
    says so stays too - whoever asked stops it (it runs elsewhere) or thaws it (session resume); if neither comes,
    the next transfer, export or import here gives it back (reap_stale: this process is gone). The result's "held"."""
    found = si().locate(name)
    key = found["id"]
    # (one a canary paused, or stopped with its mark: a copy is the human's answer - and arrives marked: canary_part)
    module("transfer_canary").gate(s, key, keep_paused)
    if not light and found["home"] is None and unpack_packed_home(s, key):
        found = si().locate(name)
    if with_workspace and isinstance(found.get("workspace"), str) and stream is None:
        target = Path(os.path.abspath(os.path.expanduser(out))).parent
        workspace = Path(os.path.realpath(found["workspace"]))
        real = Path(os.path.realpath(target))
        if real == workspace or workspace in real.parents:
            raise ValueError(f"{printable(out)} lies in the workspace that is taken along: write it elsewhere")
    in_sessions = (s.root() / str(key) / "session.json").is_file()
    if progress is not None and progress.name is None and not light:
        counted = si().estimate(found, include_caches, found.get("workspace") if with_workspace else None)
        progress.phase("packing", "writing the state into an archive",
                       bytes_total=counted["bytes"] + counted["workspace_bytes"],
                       files_total=counted["files"] + counted["workspace_files"])
    # (a copy or move has its own marker of the pause - ON_PAUSED -, an export and a duplicate get one here)
    marker = (pause_marker(s, key, keep=hold and keep_paused) if on_paused is None and in_sessions and not light
              else contextlib.nullcontext(on_paused))
    # What the running sandbox is asked (its run's answered approvals, what it released for the run): before the
    # pause - a frozen sandbox answers nothing, and each question waited for its timeout (live 2026-12-25: 1.5
    # minutes more for every copy of a running session, its approvals "could not be read").
    asked = None
    if in_sessions and not light and s.status(key, s.load(key)) == "running":
        asked = {"approvals": collect_approvals(found), "released": collect_released(key, found)}
    taken = {}
    # (one transfer of a session at a time: a move's, a duplicate's own export is theirs - R3-4; never one a relayed
    # move holds paused for its target - R3-3)
    locked = module("transfer_guard").transfer_lock(s.session_dir(key), "move to another host (session export "
                                                    "--hold)" if hold else "copy into an archive (session export)",
                                                    reentrant=True) if in_sessions and not light else \
        contextlib.nullcontext()
    try:
        with locked, marker as paused, (snapshot(s, key, keep_paused, paused) if in_sessions and not light and not
                                        module("transfer_atomic").not_held(s, key)
                                        else contextlib.nullcontext({"state": found["state"]})) as state:
            taken = state
            if held is not None:
                held.update(state)
            extra = (parts_for(s, key, with_workspace and not light, checkpoints and not light, memory=not light,
                               plan=plan, asked=asked) if in_sessions else None)
            if stream is not None:
                result = si().export_stream(name, stream, include_secrets, extra, include_caches, progress, light)
            else:
                result = si().export(name, out, include_secrets, extra, include_caches, progress, light)
    except BaseException:
        if hold and keep_paused and taken.get("paused"):
            thaw(s, key)  # (held for a move whose export failed: nobody would give it back)
        raise
    if progress is not None:
        progress.flush()
    result["snapshot"] = state.get("state")
    result["held"] = bool(hold and keep_paused and state.get("paused"))
    if in_sessions and not light:
        result["artex_data"] = s.artex_not_exported(key)  # (not in the archive: said, with how to take it)
    return result


def export_lines(result):
    lines = si().export_lines(result)
    parts = result.get("parts") or {}
    memory, checkpoints, workspace = parts.get("memory"), parts.get("checkpoints"), parts.get("workspace")
    lines.append("with: its configuration, its HOME and the agent's session files"
                 + (f", {memory['files']} memory files (from its {memory['source']})" if memory else "")
                 + (f", {len(checkpoints['ids'])} checkpoints ({human(checkpoints['bytes'])})" if checkpoints else "")
                 + (f", its workspace ({workspace['files']} files)" if workspace else ""))
    approvals = parts.get("approvals") or {}
    shown = approval_words(approvals)
    if shown:
        lines.append(f"network approvals (granted again at the import only when asked): {' '.join(shown)}")
    released = released_from(parts)
    if released:
        lines.append(f"released for the run (not saved; its next resume there asks): "
                     f"{', '.join(printable(item['id']) for item in released)}")
    for problem in (parts.get("start") or {}).get("problems") or []:
        lines.append(f"note: {printable(problem)}")
    lines += regenerable_lines(result.get("regenerable"), "left out")
    if result.get("snapshot") == "running":
        lines.append("it was paused for the snapshot and runs on")
    lines += [f"warning: {printable(line)}" for line in result.get("artex_data") or []]
    return lines


def regenerable_lines(found, verb):
    """What was left out as regenerable ({"folders", "files", "bytes"}: caches and downloads), said; [] when nothing."""
    if not isinstance(found, dict) or not found.get("bytes"):
        return []
    return [f"regenerable {verb}: {found.get('folders', 0)} folders and {found.get('files', 0)} files "
            f"({human(found['bytes'])}) of caches and build output that the tools make again (pip, uv, npm, cargo, "
            "node_modules, __pycache__ ...): --include-caches takes them along"]


def texts(value, limit=None):
    """The strings of the list VALUE of an archive's manifest (data of another machine: another shape is no list, and
    what is no string in it is left out), at most LIMIT of them."""
    found = [item for item in value if isinstance(item, str)] if isinstance(value, list) else []
    return found if limit is None else found[:limit]


def plan_approvals(name):
    """The network approvals of the session NAME as start options (approval_words), for `session plan --json`: what
    a relayed copy asks about with --grant-approvals. [] when they cannot be read."""
    try:
        return approval_words(collect_approvals(si().locate(name)))
    except Exception:  # noqa: BLE001 - never in the way of a plan
        return []


def approval_words(approvals):
    """The network approvals of an archive as start options ("--allow-host H", "--allow-tcp T"), each once: only a
    host name and an ADDRESS:PORT as an export writes them (approvals.HOST, valid_tcp) - an archive is data of
    another machine, and what it names is shown to the human, asked about and handed to a start."""
    words = []
    checks = module("approvals")
    for scope in ("run", "always"):
        part = approvals.get(scope) if isinstance(approvals, dict) else None
        part = part if isinstance(part, dict) else {}
        for host in texts(part.get("hosts")):
            if checks.HOST.fullmatch(host) and f"--allow-host {host}" not in words:
                words.append(f"--allow-host {host}")
        for target in texts(part.get("tcp")):
            if checks.valid_tcp(target) and f"--allow-tcp {target}" not in words:
                words.append(f"--allow-tcp {target}")
    return words


# --- reading an archive (untrusted) --------------------------------------------------------------------------------

class CheckedInfo(tarfile.TarInfo):
    """A tar header whose own records are bounded: a PAX header or a GNU long name larger than HEADER_LIMIT is never
    read into memory (tarfile reads them whole)."""

    def _proc_member(self, tar):
        if self.type in (tarfile.XHDTYPE, tarfile.XGLTYPE, tarfile.SOLARIS_XHDTYPE, tarfile.GNUTYPE_LONGNAME,
                         tarfile.GNUTYPE_LONGLINK) and self.size > HEADER_LIMIT:
            raise ImportRefused(f"a tar header of {human(self.size)}: not an archive of sandbox-ai session export")
        return super()._proc_member(tar)

    def _proc_sparse(self, tarfile):
        # (tarfile reads a GNU sparse header's extension blocks into a list without a limit - and fails with an
        # IndexError where the stream ends in one: an export holds no sparse file, so nothing of it is read)
        raise ImportRefused("a sparse file: an export holds only folders and regular files")


def member_parts(name):
    """The parts of the member NAME (relative, '/'-separated); ImportRefused for anything else."""
    if not isinstance(name, str) or not name or len(name) > NAME_LIMIT or "\\" in name or \
            any(not c.isprintable() for c in name):
        raise ImportRefused(f"a member's name is not one of an export: {printable(name)[:200]}")
    parts = name.rstrip("/").split("/")
    if name.startswith("/") or any(part in ("", ".", "..") or len(os.fsencode(part)) > PART_LIMIT for part in parts):
        raise ImportRefused(f"a member's path leads outside the archive's folder: {printable(name)[:200]}")
    return parts


class SameName(Exception):
    """A member's name is on this disk already in another spelling (a disk that does not tell names apart by their
    case or their Unicode form: APFS, HFS+): what this import staged under the first spelling stays; this member is
    left out and said."""


def open_dirs(root_fd, parts, created, staged=None):
    """The descriptor of ROOT_FD/PARTS, each folder made (0700) where missing: only folders this import made (CREATED:
    their paths) are entered, so nothing there is a link. STAGED: the files written so far - a folder whose name is
    there already though the archive named it once (not in CREATED, not in STAGED) is the one this import made in
    another spelling: entered (its files join it); a file in that place is SameName."""
    fd = os.dup(root_fd)
    path = ()
    try:
        for part in parts:
            path += (part,)
            if path not in created:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    if staged is None or path in staged:
                        raise ImportRefused(f"{printable('/'.join(path))} is in the archive twice") from None
                created.add(path)
            try:
                inner = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            except NotADirectoryError:
                if staged is None:
                    raise
                created.discard(path)
                raise SameName("/".join(path)) from None
            os.close(fd)
            fd = inner
        return fd
    except BaseException:
        os.close(fd)
        raise


def free_bytes(path):
    info = os.statvfs(path)
    return info.f_bavail * info.f_frsize


def read_archive(stream, staging, progress=None):
    """Read the archive STREAM into the empty private folder STAGING, checking every member (see the module's
    text), then its manifest: (manifest, staged folder of its top folder). ImportRefused, OSError otherwise (the
    caller removes STAGING). PROGRESS: the bytes and files written so far."""
    limits = si()
    done_files = 0
    staged, created, total, entries, prefix = {}, set(), 0, 0, None
    same = {}  # {parts: [size, sha256]} of the files left out for their name (SameName): read and hashed all the same
    root_fd = os.open(staging, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    checked_at = 0
    umask = os.umask(0o077)
    os.umask(umask)
    try:
        try:
            tar = tarfile.open(fileobj=stream, mode="r|gz", tarinfo=CheckedInfo)
        except Exception as exc:  # noqa: BLE001 - tarfile fails on a damaged gzip header with a TypeError, an
            # AttributeError, an IndexError ... (some Pythons): an untrusted stream that is no archive, whatever it raises
            raise ImportRefused(f"not a tar.gz archive ({printable(exc)[:200]})") from None
        with tar:
            while True:
                try:
                    member = tar.next()
                except Exception as exc:  # noqa: BLE001 - a header tarfile does not take (any error of it): damaged, no traceback
                    raise ImportRefused(f"the archive is damaged ({printable(exc)[:200]})") from None
                if member is None:
                    break
                parts = member_parts(member.name)
                if prefix is None:
                    prefix = parts[0]
                    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,48}", prefix):
                        raise ImportRefused(f"the archive's folder is not one of an export: {printable(prefix)}")
                elif parts[0] != prefix:
                    raise ImportRefused(f"a member outside the archive's folder {printable(prefix)}: "
                                        f"{printable(member.name)[:200]}")
                entries += 1
                if entries > limits.EXPORT_FILES + 2:
                    raise ImportRefused(f"more than {limits.EXPORT_FILES} files and folders")
                if len(parts) > limits.EXPORT_DEPTH + 8:
                    raise ImportRefused(f"{printable(member.name)[:200]}: nested too deep")
                # (a workspace's files and folders keep who may read and run them - never who may write, never
                # setuid -, within this user's umask; everything else of an archive is its owner's only)
                shared = len(parts) > 1 and parts[1] == "workspace"
                if member.isdir():
                    try:
                        made = open_dirs(root_fd, parts, created, staged)
                        try:
                            if shared:
                                os.fchmod(made, ((member.mode & 0o755) | 0o700) & ~umask)
                        finally:
                            os.close(made)
                    except SameName:
                        same[tuple(parts)] = None  # (a folder where a file of that name is: its files follow it)
                    continue
                if member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE) or member.issparse():
                    kind = ("a link" if member.issym() or member.islnk() else
                            "a device" if member.ischr() or member.isblk() else "a FIFO" if member.isfifo()
                            else "not a regular file")
                    raise ImportRefused(f"{printable(member.name)[:200]} is {kind}: an export holds only folders and "
                                        "regular files")
                if member.size > max(limits.EXPORT_FILE_LIMIT, MANIFEST_LIMIT):
                    raise ImportRefused(f"{printable(member.name)[:200]} is larger than {human(limits.EXPORT_FILE_LIMIT)}")
                total += member.size
                if total > limits.EXPORT_TOTAL:
                    raise ImportRefused(f"more than {human(limits.EXPORT_TOTAL)} in all: too large to import")
                if total - checked_at >= SPACE_STEP or member.size >= SPACE_STEP:
                    checked_at = total
                    free = free_bytes(staging)
                    if free < member.size + RESERVE:
                        raise ImportRefused(
                            f"the disk of {printable(Path(staging).parent)} is too full for "
                            f"{printable(member.name)[:200]} ({human(member.size)}): {human(max(free, 0))} is free, "
                            f"{human(RESERVE)} stays free - "
                            "free space there" + (", or leave its checkpoints out (--no-checkpoints)"
                                                  if "checkpoints" in parts[:2] else ""))
                key = tuple(parts)
                if key in staged or key in created or key in same:
                    raise ImportRefused(f"{printable(member.name)[:200]} is in the archive twice")
                fd = None
                try:
                    folder = open_dirs(root_fd, parts[:-1], created, staged)
                    try:
                        mode = 0o700 if member.mode & 0o100 else 0o600  # (only the owner's bits: no setuid, setgid)
                        if shared:
                            mode |= member.mode & 0o055
                        fd = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                                     mode, dir_fd=folder)
                    finally:
                        os.close(folder)
                except (SameName, FileExistsError, IsADirectoryError):
                    # The name is there in another spelling (README and readme on a disk of macOS): the first one
                    # stays, this one is read and checked against the manifest as every file, and left out - said.
                    fd = None
                digest, left, hole = hashlib.sha256(), member.size, False
                try:
                    source = tar.extractfile(member)
                    while left > 0:
                        chunk = source.read(min(CHUNK, left))
                        if not chunk:
                            raise ImportRefused(f"{printable(member.name)[:200]} ends early: the archive is damaged")
                        digest.update(chunk)
                        # (a stretch of nothing stays a hole: a disk image does not fill the disk here)
                        hole = fd is not None and len(chunk) >= 65536 and chunk.count(0) == len(chunk)
                        view = memoryview(chunk) if fd is not None and not hole else b""
                        if hole:
                            os.lseek(fd, len(chunk), os.SEEK_CUR)
                        while view:
                            view = view[os.write(fd, view):]
                        left -= len(chunk)
                        if progress is not None:
                            progress.advance(total - member.size + (member.size - left), done_files)
                    if hole:
                        os.ftruncate(fd, member.size)
                    if fd is not None and member.mtime and 0 < member.mtime < 2 ** 33:
                        os.utime(fd, (member.mtime, member.mtime))  # (the agent's newest conversation is the newest)
                except (tarfile.TarError, EOFError, zlib.error) as exc:
                    raise ImportRefused(f"the archive is damaged ({printable(exc)[:200]})") from None
                finally:
                    if fd is not None:
                        os.close(fd)
                if fd is None:
                    same[key] = [member.size, digest.hexdigest()]
                    continue
                staged[key] = [member.size, digest.hexdigest()]
                done_files += 1
                if progress is not None:
                    progress.advance(total, done_files)
    finally:
        os.close(root_fd)
        if progress is not None:
            progress.flush()
    if prefix is None:
        raise ImportRefused("the archive is empty")
    left = {key: value for key, value in same.items() if value is not None}
    manifest = check_manifest(staging, prefix, staged, left)
    # (set here, whatever the archive says under that name: the files this disk could not hold beside another one)
    manifest["same_name"] = sorted("/".join(key[1:]) for key in same)
    return manifest, Path(staging) / prefix


def check_manifest(staging, prefix, staged, left=None):
    """The manifest of the staged archive, checked against STAGED ({parts: [size, sha256]}): every file in it, of its
    size and checksum, and nothing else. LEFT: the files read and hashed but not kept (SameName): checked as the
    others."""
    path = Path(staging) / prefix / si().MANIFEST
    if (prefix, si().MANIFEST) not in staged:
        raise ImportRefused("the archive has no manifest.json: it was not made by `sandbox-ai session export` of "
                            "0.1.193 or later (export it again there)")
    if path.stat().st_size > MANIFEST_LIMIT:
        raise ImportRefused("its manifest.json is too large")
    # What lists the archive's files is as large as their names and checksums, and what the session starts with: a
    # manifest far beyond that is no export's - and is never parsed (a quarter of a megabyte of gzip is 256 MiB of
    # "{}," here, and gigabytes of memory once it is read).
    room = MANIFEST_PARTS + sum(len(json.dumps("/".join(key))) + MANIFEST_ENTRY for key in {**staged, **(left or {})})
    if path.stat().st_size > room:
        raise ImportRefused(f"its manifest.json is larger than a list of its files ({human(path.stat().st_size)} for "
                            f"{len(staged) - 1} files): not one of a session's archive")
    try:
        manifest = json.loads(path.read_bytes())
    except (ValueError, RecursionError, UnicodeError):
        raise ImportRefused("its manifest.json is no JSON") from None
    if not isinstance(manifest, dict) or manifest.get("schema") != ARCHIVE_SCHEMA:
        raise ImportRefused("its manifest.json is not one of a session's archive")
    version = manifest.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 2:
        raise ImportRefused("its manifest.json has no version this import knows")
    if version > module("transfer_mcp").ARCHIVE_VERSION:  # (ARCHIVE_VERSION, a marked one's, one with "along")
        raise ImportRefused(f"it was made by a newer sandbox-ai ({printable(manifest.get('sandbox_ai'))}, archive "
                            f"version {version}): update this one (sandbox-ai update)")
    if manifest.get("prefix") != prefix:
        raise ImportRefused("its manifest.json names another folder")
    if manifest.get("parts") is None:
        manifest["parts"] = {}
    if not isinstance(manifest["parts"], dict):
        raise ImportRefused("its manifest.json is damaged (its parts are no object)")
    members = manifest.get("members")
    if not isinstance(members, dict):
        raise ImportRefused("its manifest.json lists no files")
    listed = {}
    for name, value in members.items():
        if not (isinstance(value, list) and len(value) == 2 and isinstance(value[0], int) and isinstance(value[1], str)):
            raise ImportRefused("its manifest.json is damaged")
        listed[tuple(member_parts(name))] = value
    files = {key: value for key, value in {**staged, **(left or {})}.items() if key != (prefix, si().MANIFEST)}
    for key, value in files.items():
        if key not in listed:
            raise ImportRefused(f"{printable('/'.join(key))[:200]} is not in its manifest")
        if listed[key] != value:
            raise ImportRefused(f"{printable('/'.join(key))[:200]} does not match its manifest (size or SHA-256): "
                                "the archive is damaged or was changed")
    missing = [key for key in listed if key not in files]
    if missing:
        raise ImportRefused(f"{printable('/'.join(missing[0]))[:200]} is in its manifest but not in the archive "
                            f"({len(missing)} missing)")
    return manifest


# --- the configuration it brings, checked here ----------------------------------------------------------------------

def words(value, what):
    if not isinstance(value, list) or len(value) > OPTIONS_LIMIT or not all(
            isinstance(v, str) and "\0" not in v and len(v) <= 8192 for v in value):
        raise ImportRefused(f"its {what} are no list of words")
    return list(value)


def checked_start(s, manifest):
    """(agent, options, agent arguments, cwd, workspace) of the archive's start plan, checked: an agent sandbox-ai
    has, options that parse and that a saved configuration holds, every value a word."""
    plan = (manifest.get("parts") or {}).get("start")
    if not isinstance(plan, dict):
        raise ImportRefused("its manifest names no configuration to start with")
    agent = plan.get("agent")
    if not isinstance(agent, str) or agent not in s.CONTINUE_ARGS:
        raise ImportRefused(f"its agent {printable(agent)[:60]} is not one of this sandbox-ai's")
    options, agent_args = words(plan.get("options"), "options"), words(plan.get("agent_args") or [], "agent arguments")
    for value in options:
        name = value.split("=", 1)[0]
        if name in NEVER_SAVED or name.startswith("--internal"):
            raise ImportRefused(f"its options name {printable(name)}, which a session's configuration never holds")
    l = s.launcher()
    try:
        l.parse_args([agent, *options])
    except SystemExit:
        raise ImportRefused("its options are not ones this sandbox-ai takes (an older one? see what "
                            f"`sandbox-ai {agent} --dry-run {shlex.join(options)[:300]}` says)") from None
    except ValueError as exc:
        raise ImportRefused(f"its options are refused: {printable(exc)[:300]}") from None
    cwd, workspace = plan.get("cwd"), plan.get("workspace")
    for value, what in ((cwd, "folder it starts in"), (workspace, "workspace")):
        if value is not None and not (isinstance(value, str) and os.path.isabs(value) and "\0" not in value
                                      and "\n" not in value):
            raise ImportRefused(f"its {what} is no absolute path")
    # A folder named with ".." is judged by nothing here: the human is asked about it as it lies (normalized), a --map
    # moves it by its text - so "/work/../../etc" would be placed below the folder the human chose, or outside it.
    for value in (cwd, workspace, *s.option_paths(options)):
        if isinstance(value, str) and ".." in value.split("/"):
            raise ImportRefused(f"{printable(value)[:200]} holds '..': its configuration names its folders in full "
                                "(the archive was changed, or made by hand)")
    return agent, options, s.leading_options(agent, agent_args), cwd, workspace


def asked_options(s, options, maps, workspace=None, cwd=None, files=False):
    """What of the archive's configuration (OPTIONS and its WORKSPACE and CWD: as the archive names them, before
    MAPS) is asked before an import keeps it: options that give the sandbox a secret or login of this machine, and
    every folder or file of this machine it names that no --map of yours placed - the archive chose it, not you (the
    workspace too: the sandbox works in it; FILES: the archive's workspace files are written there). Each once."""
    found = []
    for index, value in enumerate(options):
        name = value.split("=", 1)[0]
        if name in SECRET_OPTIONS:
            given = value.split("=", 1)[1] if "=" in value else (
                options[index + 1] if index + 1 < len(options) and not options[index + 1].startswith("-") else "")
            found.append(f"{name} {given}".strip() + ": gives the sandbox a secret or login of this machine")
    # (the folder it starts in is not asked: the launcher starts there with --no-config and its workspace named, so
    # it reads nothing of it and gives the sandbox nothing of it)
    named = [path for path in (workspace,) if isinstance(path, str)] + list(s.option_paths(options))
    # (a ruleset this host keeps - the one a copy sent here first, rules receive - given as --rules: no folder of the
    # archive's; R2A-1)
    received = os.path.normpath(str(module("rules_cmd").received_dir()))
    rulesets = {os.path.normpath(value) for _, value in s.option_pairs(options, "--rules")}
    for path in dict.fromkeys(os.path.normpath(p) for p in named):
        if s.mapped(path, maps) != path:
            continue  # (you said where it lies here)
        if path in rulesets and os.path.dirname(path) == received:
            continue
        why = ("the workspace it works in" + (", its files from the archive written there" if files else "")
               if path == (os.path.normpath(workspace) if workspace else None) else
               "a folder or file it mounts, reads or writes")
        found.append(f"{path}: {why} - as the archive names it (--map {path}=FOLDER to choose another)")
    return found


# --- importing -------------------------------------------------------------------------------------------------------

def staging_root(s):
    folder = s.root()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder


def ask_yes(question, ask=None):
    """The human's yes to QUESTION at a terminal (ASK: the function that asks, for tests); None when nothing can ask."""
    if ask is None:
        if not (sys.stdin.isatty() and sys.stderr.isatty()):
            return None
        ask = lambda text: (sys.stderr.write(text), sys.stderr.flush(), sys.stdin.readline())[2]  # noqa: E731
    return str(ask(question) or "").strip().lower() in ("y", "yes")


def mapped_path(s, path, maps):
    return s.mapped(path, maps) if isinstance(path, str) else path


def here_path(path):
    """PATH (a folder of this machine, there or still to be made) by the name the launcher gives a workspace: its
    links resolved. A project's memory store, its checkpoints and its always-approvals are kept by that name - under
    a name with a link in it (a HOME that is a link to another disk) a start never found what an import kept."""
    if not isinstance(path, str) or not os.path.isabs(path):
        return path
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        return path


def import_memory(staged, workspace, agent, scope=None):
    """The archive's memory files into the project's memory store of WORKSPACE here (SCOPE: the new session's own
    store beside it, a duplicate in the same folder): added where the store has none of that path; one the store has
    differently stays (the store is the authority: each start puts it into the HOME) and is named. {"added",
    "kept_here"}."""
    kits = module("kits")
    if not staged.is_dir():
        return {"added": 0, "kept_here": []}
    files, _, _ = kits.collect(staged, agent)  # (only the memory's paths; links and others are not read)
    store = kits.memory_store(workspace, agent, scope)
    added, kept = 0, []
    with kits.locked(store.parent):
        if store.is_symlink():
            raise ValueError(f"{store} is a symlink; refusing to use it")
        existing = kits.collect(store, agent)[0] if store.is_dir() else {}
        store.mkdir(mode=0o700, exist_ok=True)
        for relative, data in sorted(files.items()):
            if relative not in existing:
                kits.write_at(store, relative, data)
                added += 1
            elif existing[relative] != data:
                kept.append(relative)
    return {"added": added, "kept_here": kept, "store": str(store)}


def within_limit(path, limit):
    """ImportRefused unless the gzip file PATH holds at most LIMIT bytes once decompressed (read in pieces, never whole:
    a few KiB of gzip are gigabytes of zeros, and the checkpoints' reader decompresses a manifest into memory)."""
    seen = 0
    try:
        with gzip.open(path, "rb") as stream:
            for chunk in iter(lambda: stream.read(CHUNK), b""):
                seen += len(chunk)
                if seen > limit:
                    raise ImportRefused(f"the checkpoint manifest {printable(Path(path).name)[:70]} holds more than "
                                        f"{human(limit)} once unpacked")
    except ImportRefused:
        raise
    except (OSError, EOFError, zlib.error, ValueError):
        pass  # (damaged: the checkpoints' own reader says so)


def verify_checkpoints(staged, tick=None):
    """Before anything is kept: every checkpoint's record and manifest of the archive readable (checkpoints.py's own
    checks: paths, types, digests), and every content object's SHA-256 its name. [(meta, document)]. TICK(): called
    after each object (a long check says that it lives: the sender's idle time is not run out by it)."""
    cp = module("checkpoints")
    if not (staged / "meta").is_dir():
        return []
    found = []
    for path in sorted((staged / "meta").iterdir()):
        if path.is_file() and path.stat().st_size > RECORD_LIMIT:
            raise ImportRefused(f"the checkpoint record {printable(path.name)[:70]} is larger than {human(RECORD_LIMIT)}")
        meta = cp.read_meta(path) if path.name.endswith(".json") and path.is_file() else None
        if meta is None or path.name != f"{meta['id']}.json" or not all(
                isinstance(r, dict) and isinstance(r.get("host"), str) for r in meta["roots"]):
            raise ImportRefused(f"the checkpoint record {printable(path.name)} is damaged")
        manifest = staged / "manifests" / f"{meta['id']}.json.gz"
        if not manifest.is_file():
            raise ImportRefused(f"the checkpoint {meta['id']} has no manifest in the archive")
        within_limit(manifest, MANIFEST_LIMIT)
        try:
            document = cp.read_manifest(manifest, meta["id"])
        except ValueError as exc:
            raise ImportRefused(str(exc)) from None
        found.append((meta, document))
    objects = staged / "objects"
    for folder in sorted(objects.iterdir()) if objects.is_dir() else []:
        if not folder.is_dir() or not re.fullmatch(r"[0-9a-f]{2}", folder.name):
            raise ImportRefused(f"the checkpoints' content holds {printable(folder.name)[:70]}, not a content folder")
        for path in sorted(folder.iterdir()):
            if not path.is_file() or path.is_symlink():
                raise ImportRefused(f"the checkpoints' content holds {printable(path.name)[:70]}, not a file")
            digest = hashlib.sha256()
            with open(path, "rb") as stream:
                for chunk in iter(lambda: stream.read(CHUNK), b""):
                    digest.update(chunk)
            if digest.hexdigest() != folder.name + path.name:
                raise ImportRefused(f"content of a checkpoint is not what its name says (SHA-256): "
                                    f"{printable(folder.name + path.name)[:70]} - the archive was changed")
            if tick is not None:
                tick()
    return found


def import_checkpoints(staged, project, maps_of, key, name, agent, folders=None, found=None, tick=None):
    """The archive's checkpoints (a store's layout below STAGED) into the store of PROJECT here, each a new id, its
    folders mapped (MAPS_OF(path)), of the start KEY (NAME); every object hashed again on its way into the store.
    FOUND: verify_checkpoints' result of these STAGED (not read twice). TICK(): see verify_checkpoints. {"ids",
    "new_bytes"}."""
    cp = module("checkpoints")
    if found is None:
        found = verify_checkpoints(staged, tick)
    if not found:
        return None
    store = cp.Store.of(project)
    ids, new_bytes, roots, newest = [], 0, [], None
    with store.locked():
        for meta, document in sorted(found, key=lambda item: (item[0].get("created_ts") or 0, item[0]["id"])):
            # Only folders of the imported configuration (its workspace, its mounts): a restore writes into a root,
            # and an archive never chooses another folder of this machine that way.
            for root in document["roots"]:
                root["host"] = os.path.normpath(maps_of(root["host"])) if os.path.isabs(root["host"]) else ""
            document["roots"] = [root for root in document["roots"] if folders is None or root["host"] in folders]
            if not document["roots"]:
                continue
            for root in document["roots"]:
                for entry in root["entries"]:
                    if entry[0] != "f" or store.has(entry[5]):
                        continue
                    source = staged / "objects" / entry[5][:2] / entry[5][2:]
                    try:
                        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
                    except OSError:
                        raise ImportRefused(f"the checkpoint {meta['id']} names content the archive does not hold"
                                            ) from None
                    try:
                        digest, added = store.put(fd, os.fstat(fd).st_size)
                    finally:
                        os.close(fd)
                    if digest != entry[5]:
                        raise ImportRefused(f"content of the checkpoint {meta['id']} is not what its name says "
                                            "(SHA-256): the archive was changed")
                    new_bytes += added
                    if tick is not None:
                        tick()
            created = meta.get("created_ts") if isinstance(meta.get("created_ts"), (int, float)) else None
            ident = cp.new_id(created)
            while store.meta_path(ident).exists():
                ident = cp.new_id(created)
            document["id"] = ident
            cp.write_json(store.manifest_path(ident), document, compress=True)
            kept = {root["host"] for root in document["roots"]}
            summaries = [{**summary, "host": os.path.normpath(maps_of(summary["host"]))} for summary in meta["roots"]
                         if isinstance(summary, dict) and isinstance(summary.get("host"), str)
                         and os.path.isabs(summary["host"]) and os.path.normpath(maps_of(summary["host"])) in kept]
            record = {**{k: v for k, v in meta.items() if k not in ("store", "pruned")}, "id": ident,
                      "project": project, "start": key, "name": name, "agent": agent, "run": None,
                      "roots": summaries, "imported": {"id": meta["id"], "at": si().iso(time.time())}}
            cp.write_json(store.meta_path(ident), record)
            ids.append(ident)
            roots, newest = [{k: r.get(k) for k in ("host", "sandbox", "kind")} for r in summaries], (ident, record)
        usage = store.usage()
        if usage is not None:
            store.set_usage(usage + new_bytes)
    if newest is not None:
        cp.record_run(key, {"run": None, "start": key, "name": name, "agent": agent, "project": project,
                            "roots": roots, "exclude": newest[1].get("exclude"), "checkpoint": newest[0], "every": 0})
    return {"ids": ids, "new_bytes": new_bytes}


def empty_or_missing(path):
    try:
        return not any(os.scandir(path))
    except FileNotFoundError:
        return True
    except NotADirectoryError:
        return False


class NotEmpty(OSError):
    """The folder the files were to be placed in has files of its own (they came after the look at it): nothing of it
    is touched - the clean-up of a failed import must not remove what this import did not make."""


def place_tree(source, target):
    """The staged tree SOURCE (folders and regular files this import wrote) moved to TARGET (missing, or an empty
    folder): renamed on the same file system (onto an empty folder too), else copied (no link followed: there is none
    in it) - also into an empty folder that cannot be replaced (a mount point: "Device or resource busy"). NotEmpty
    where TARGET has files (never mixed into a folder that has some)."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_dir() and not target.is_symlink() and not empty_or_missing(target):
        raise NotEmpty(errno.ENOTEMPTY, "the folder has files", str(target))
    try:
        os.rename(source, target)
    except OSError:
        folder = target.is_dir() and not target.is_symlink()
        if folder and not empty_or_missing(target):
            raise NotEmpty(errno.ENOTEMPTY, "the folder has files", str(target)) from None
        shutil.copytree(source, target, symlinks=True, dirs_exist_ok=folder)
        shutil.rmtree(source, ignore_errors=True)


def files_there(folder, workspace):
    """What an import says of the folder FOLDER that has files already, where the archive's workspace (named WORKSPACE
    there) was to be placed."""
    return (f"the archive holds its workspace, and {printable(folder)} here has files already: put it elsewhere (--map "
            f"{printable(workspace)}=/NEW/FOLDER), or start on the folder that is there (--no-workspace)")


def clear_made(folder, existed):
    """What a failed import made of its workspace's FOLDER removed: the folder, or - EXISTED, an empty folder of the
    human's before - only what is in it. A FOLDER that is a link by now is not the one the import made or filled:
    nothing of the folder it names is removed."""
    if os.path.islink(folder):
        return
    if not existed:
        shutil.rmtree(folder, ignore_errors=True)
        return
    with contextlib.suppress(OSError):
        for entry in os.scandir(folder):
            if entry.is_dir(follow_symlinks=False):
                shutil.rmtree(entry.path, ignore_errors=True)
            else:
                with contextlib.suppress(OSError):
                    os.unlink(entry.path)


def thaw_for(s):
    """ON_REAPED of transfer_guard.reap: a session that a dead transfer paused is thawed again."""
    def give_back(name, record):
        if isinstance(record.get("thaw"), str):
            thaw(s, record["thaw"])
    return give_back


def reap_stale(s):
    """The staging folders of transfers and imports whose process is gone (killed with the app that ran them) removed,
    what they held given back (transfer_guard.reap). The names removed."""
    return module("transfer_guard").reap(staging_root(s), on_reaped=thaw_for(s))


def session_lives(s):
    return lambda key: (s.root() / str(key) / "session.json").is_file()


def places_root(s):
    """Where the notes of the folders imports filled are kept (transfer_places.py): sandbox-ai's state folder."""
    return s.root().parent


def place_ours(s, again):
    """(OURS, MADE) of transfer_folders.place for the request's AGAIN ({"origin", "name", "replace"}): OURS(path) -
    whether a folder with files here is the place an earlier run of the same copy made, to be filled again by this
    one (transfer_places.reusable); MADE: those places (the one of the session this run replaces first, then the
    newest)."""
    places = module("transfer_places")
    again = again if isinstance(again, dict) else {}
    origin, name, replaced = again.get("origin"), again.get("name"), None
    if isinstance(name, str) and re.fullmatch(s.SESSION_NAME, name):
        with contextlib.suppress(ValueError):
            replaced = s.resolve(name)
    ours = lambda path: places.reusable(places.ours(places_root(s), path, origin),  # noqa: E731
                                        again.get("replace") is True, session_lives(s), replaced)
    notes = places.read(places_root(s)) if places.an_origin(origin) else {}
    made = sorted((path for path, record in notes.items() if record.get("origin") == origin and ours(path)),
                  key=lambda path: (notes[path].get("session") != replaced, -(notes[path].get("at") or 0)))
    return ours, made[:8]


def place_problem(path, workspace, create):
    """A ValueError for the folder PATH (the workspace or the folder it starts in, as the archive named it:
    WORKSPACE) that cannot be used here, naming the folder that stops it; None when it can."""
    why = module("transfer_guard").folder_problem(path, create)
    if why is None:
        return None
    shown = printable(workspace) if isinstance(workspace, str) else "THE-FOLDER"
    return ValueError(f"{printable(why)}: say where it lies here (--map {shown}=FOLDER)")


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def import_archive(s, source, new_name=None, maps=(), check=False, replace=False, grant=False, yes=False,
                   no_workspace=False, ask=None, out=print, quiet=False, progress=None, expect=None,
                   own_memory=False, checked=None):
    """`sandbox-ai session import`: the archive SOURCE (a path, or a binary stream) as a kept, stopped session of
    this machine that `sandbox-ai resume NAME` continues (see the module's text). CHECK: everything checked and the
    launcher's dry run, nothing kept. EXPECT: {"bytes", "workspace_bytes"} of the state the archive will hold (its
    sender counted them: a check sends only a small archive): the room for them is measured here first, before
    anything is read, and the workspace's place is checked as if its files were in the archive. OWN_MEMORY: the new
    session keeps its agent memory of its own (a duplicate in the folder of its original: record "memory_scope"), not
    in the memory every start of the folder shares. CHECKED: the "manifest_sha256" an earlier check of the archive
    said - the SHA-256 of its manifest, which lists every file's own and holds its configuration -: an archive that
    is another one now is refused (the app and the web interface ask the human about what the check said, then import
    with YES in a second command: never an archive that was rewritten in between). PROGRESS:
    transfer_progress.Progress ("unpacking", then "importing"). The result: {"name", "id", "agent", "options", "cwd",
    "workspace", "home", "memory", "checkpoints", "workspace_files", "approvals", "granted", "asked", "warnings",
    "checked", "imported"}."""
    guard = module("transfer_guard")
    # (where a folder lies here, by its own name: here_path)
    maps = [(local, here_path(remote)) for local, remote in s.parse_maps(maps)]
    expect = expect if isinstance(expect, dict) else {}
    reap_stale(s)
    staging = Path(staging_root(s)) / f".import-{secrets.token_hex(6)}"
    staging.mkdir(mode=0o700)
    guard.claim(staging)
    made_key = made_workspace = made_memory = None
    workspace_existed, servers = False, []
    places, again, aside, noted, note_before = module("transfer_places"), None, None, False, None
    stage = "reading the archive"
    try:
        if expect.get("bytes"):
            short = guard.room([(staging, int(expect["bytes"]))], RESERVE)
            if short:
                raise guard.NoSpace("; ".join(short) + ": it cannot hold the state that is coming - free space there, "
                                    "or leave out what is not needed (--no-checkpoints, no --with-workspace)")
        stream = open(source, "rb") if isinstance(source, (str, Path)) else source
        if progress is not None:
            progress.phase("unpacking", "reading the archive", bytes_total=expect.get("bytes") or None)
        try:
            manifest, top = read_archive(stream, staging, progress)
        finally:
            if isinstance(source, (str, Path)):
                stream.close()
        stage = "checking it"
        if progress is not None:
            progress.phase("importing", "checking the archive and keeping it")
        digest = file_sha256(top / si().MANIFEST)
        if checked is not None and digest != checked:
            raise ImportRefused("the archive is not the one that was checked (it changed since: its manifest's SHA-256 "
                                f"is {digest}, the check said {printable(checked)[:64]}): check it again")
        agent, options, agent_args, cwd, workspace = checked_start(s, manifest)
        beat = (lambda: progress.advance()) if progress is not None else None  # noqa: E731 - a sign of life
        verified = verify_checkpoints(top / "checkpoints", beat)
        name = new_name or manifest.get("name")
        if not isinstance(name, str) or not re.fullmatch(s.SESSION_NAME, name):
            raise ValueError(f"not a session name: {printable(name)} (choose one: --as NAME)")
        existing = None
        with contextlib.suppress(ValueError):
            existing = s.resolve(name)
        if existing is not None and not replace:
            raise module("transfer_parts").ImportAsk(f"there is a session {printable(name)} here already: choose another "
                                                     "name (--as NAME) or replace it (--replace: it is deleted first, "
                                                     "its HOME too)", "name", name)
        if existing is not None and s.status(existing, s.load(existing)) != "stopped" and not (
                s.launcher().FIXES.choice_asked(f"the session {printable(name)} here runs: stop it, then replace "
                                                "it") and s.stop(existing) == 0):
            # (asked on a terminal, No first: its agent ends - dead-end round 9, slice 2)
            raise ValueError(f"the session {printable(name)} here runs: stop it first (sandbox-ai stop "
                             f"{printable(name)}), or choose another name (--as NAME)")
        parts = manifest.get("parts") or {}
        origin = parts.get("origin") if places.an_origin(parts.get("origin")) else None
        workspace_here = here_path(mapped_path(s, workspace, maps))
        cwd_here = mapped_path(s, cwd, maps)
        options_here = ["--no-config", *[v for v in s.map_options(options, maps) if v != "--no-config"]]
        with_files = isinstance(parts.get("workspace"), dict) and (top / "workspace").is_dir() and not no_workspace
        if with_files and not isinstance(workspace_here, str):
            raise ImportRefused("the archive holds a workspace's files but names no workspace to put them in")
        will_have_files = bool(with_files or (expect.get("workspace_bytes") and not no_workspace))
        warnings = [f"cannot go along: {printable(p)}" for p in texts((parts.get("start") or {}).get("problems"), 50)]
        same = texts(manifest.get("same_name"))
        if same:
            warnings.append(f"left out ({len(same)}): names that differ only by case (or Unicode form) from one that "
                            "is kept - this disk does not tell them apart: "
                            + ", ".join(printable(name)[:120] for name in same[:8])
                            + (f" and {len(same) - 8} more" if len(same) > 8 else ""))
        # (the processors its HOME ran on - an archive of an older sandbox-ai names the one that wrote it)
        here = si().processor()
        ran_on = machines_of(parts.get("home_machines")) or machines_of([manifest.get("machine")])
        others = [machine for machine in ran_on if machine != here]
        if here and others:
            # (the agent's own installs - uv's Pythons, ~/.cargo/bin, node's binaries - are programs of that processor)
            warnings.append(f"its HOME was made on a machine of another processor ({', '.join(others)}, this "
                            f"one is {printable(here)[:20]}): the programs the agent installed in it (uv's Pythons, "
                            "~/.cargo/bin, ~/.local/bin, node's binaries) do not run here - install them again")
        # The folders it will use, looked at before anything is made: the one that stops it is named - not the bare
        # "[Errno 13] Permission denied: '/mnt/ext'" of a folder far above the one that was meant.
        stage = "looking at the folders it needs"
        if will_have_files and isinstance(workspace_here, str):
            problem = place_problem(workspace_here, workspace, create=True)
            if problem:
                raise problem
            if not empty_or_missing(workspace_here):
                # (the place an earlier run of the same copy made is filled again; any other folder with files never)
                again = places.ours(places_root(s), workspace_here, origin)
                if not places.reusable(again, replace, session_lives(s), existing):
                    raise ValueError(files_there(workspace_here, workspace))
            short = guard.room([(workspace_here, int(expect.get("workspace_bytes")
                                                     or (parts.get("workspace") or {}).get("bytes") or 0))],
                               RESERVE) if guard.device(workspace_here) != guard.device(staging) else []
            if short:
                raise guard.NoSpace("; ".join(short) + ": its workspace's files do not fit there - free space there, "
                                    f"or give it a folder on another disk (--map {printable(workspace)[:300]}=FOLDER)")
        for folder in dict.fromkeys(p for p in (cwd_here, workspace_here) if isinstance(p, str)):
            if not will_have_files or folder != workspace_here:
                problem = place_problem(folder, workspace, create=False) if os.path.lexists(folder) else None
                if problem:
                    raise problem
        approvals = parts.get("approvals") if isinstance(parts.get("approvals"), dict) else {}
        offered = approval_words(approvals)
        granted = []
        asked = module("transfer_mcp").asked(s, parts.get("start"), maps, asked_options(
            s, options, maps, workspace, cwd, will_have_files))
        result = {"name": name, "agent": agent, "options": options_here, "agent_args": agent_args, "cwd": cwd_here,
                  "workspace": workspace_here, "from": {"name": manifest.get("name"), "sandbox_ai":
                                                        manifest.get("sandbox_ai"), "created": manifest.get("created")},
                  "include_secrets": bool(manifest.get("include_secrets")), "approvals": offered,
                  "not_carried": [printable(t) for t in texts(approvals.get("not_carried"), 50)], "granted": [],
                  "asked": asked, "warnings": warnings, "same_name": same, "checked": False, "imported": False,
                  "workspace_files": bool(with_files), "replaces": existing is not None,
                  "workspace_again": bool(again),
                  "released": released_from(parts), "manifest_sha256": digest}
        if offered and grant and not check:
            if not yes:
                said = ask_yes("Grant these network approvals again, as options of this session? "
                               f"{printable(' '.join(offered))} [y/N] ", ask)
                if said is None:
                    raise ValueError("--grant-approvals: confirm the network approvals with --yes (nothing here can "
                                     f"ask): {' '.join(offered)}")
                grant = said
            if grant:
                granted = [token for word in offered for token in word.split(" ", 1)]
        result["granted"] = list(granted)
        if workspace_here and not any(v in ("--workspace", "-w") or v.startswith("--workspace=") for v in options_here):
            # (a start of the folder it was in: its workspace named, so that the folder it starts in decides nothing)
            options_here = ["--no-config", "--workspace", workspace_here, *options_here[1:]]
        options_here = [*options_here, *granted]
        result["options"] = options_here
        # What the archive chose of this machine is the human's to confirm before anything is written outside the
        # private staging folder (its workspace's files too).
        if asked and not check and not yes:
            # (each as one printable line: an escape sequence in a path or a value of the archive would take the line
            # above it - another folder of this machine - off the terminal the human reads the question on)
            listed = "\n  ".join(printable(item) for item in asked)
            said = ask_yes(f"Its configuration names this of this machine:\n  {listed}\nImport it with these "
                           "options? [y/N] ", ask)
            if said is None:
                raise ValueError("its configuration gives the sandbox secrets or folders of this machine (listed); "
                                 f"confirm with --yes, or check it first (--check):\n  {listed}")
            if not said:
                raise ValueError("not imported: its configuration was not confirmed")
        # (its project's MCP servers registered here and its ruleset kept - a check plans them only: transfer_mcp)
        options_here, result["carried"] = module("transfer_mcp").arrive(s, parts.get("start"), maps, options_here, check,
                                                                        made=servers)  # (taken back on failure: R3-8)
        result["options"] = options_here
        # Made here, checked, and only then kept: its folder (no session.json yet: no listing shows it), its HOME,
        # its workspace's files (not at a check); the launcher's dry run.
        stage = "making the session's folder"
        with s.names_lock():
            key = s.new_key(name)
            directory = s.session_dir(key)
            directory.mkdir(mode=0o700)
            made_key = key
        if (top / "home").is_dir():
            os.rename(top / "home", directory / "home")
        else:
            (directory / "home").mkdir(mode=0o700)
        os.chmod(directory / "home", 0o700)
        if not check:  # (what its first resume here compares the HOME with: G1)
            s.home_review().adopt(top / HOME_RECORD, directory)
        # Its links (links.json: transfer_links.py) are made last, into folders this import made: the HOME's now,
        # its workspace's once its files are placed. Never at a check.
        links, link_records = module("transfer_links"), []
        result["links"] = {"made": 0, "left": []}
        if not check:
            link_records = links.read(top)
            result["links"] = links.make(directory / "home", link_records, "home", printable)
        if with_files and not check:
            stage = "placing the workspace's files"
            note_before = places.record_of(places_root(s), workspace_here)
            staged = places.identity(top / "workspace")
            if again:
                # Filled again: what is there is put aside (beside it, the same disk), the session's files take its
                # place; it is removed once the session is kept, and put back when anything fails before that.
                places.settle_aside(workspace_here, again)
                aside = places.aside_of(workspace_here)
                places.note(places_root(s), workspace_here, origin, again.get("session"),
                            [*(again.get("ids") or []), staged], aside)
                noted = True
                os.rename(workspace_here, aside)
            else:
                if not os.path.lexists(workspace_here):
                    os.makedirs(workspace_here, mode=0o755)  # (made first: the folder that is noted is this one)
                    made_workspace = workspace_here
                if origin:
                    places.note(places_root(s), workspace_here, origin, None,
                                [places.identity(workspace_here), staged])
                    noted = True
            made_workspace, workspace_existed = workspace_here, made_workspace is None and not again
            try:
                place_tree(top / "workspace", workspace_here)
            except NotEmpty:
                made_workspace = None  # (files that are not this import's: never removed by its clean-up)
                raise ValueError(files_there(workspace_here, workspace)) from None
            except OSError as exc:
                if guard.no_space(exc, workspace_here, doing=stage) is not None:
                    raise guard.no_space(exc, workspace_here, doing=stage) from None
                raise ValueError(f"the workspace's files cannot be placed in {printable(workspace_here)}: "
                                 f"{printable(exc.strerror or exc)} ({printable(exc.filename)}) - say where they "
                                 f"belong here (--map {printable(workspace)}=FOLDER)") from None
            if noted:  # (the folder as it is now: a copy onto another disk made a new one)
                places.note(places_root(s), workspace_here, origin, (again or {}).get("session"), None, aside)
            result["links"] = links.merged(result["links"], links.make(workspace_here, link_records, "workspace",
                                                                       printable))
        if not cwd_here or not os.path.isdir(cwd_here):
            cwd_here = workspace_here
        if not cwd_here or not os.path.isdir(cwd_here):
            if not (check and will_have_files):
                raise module("transfer_parts").ImportAsk(
                    f"its workspace {printable(workspace_here)} is not on this machine: say where it lies here (--map "
                    f"{printable(workspace)}=FOLDER), or take its files along (export --with-workspace)", "workspace", workspace)
        result["cwd"] = cwd_here
        data = {"agent": agent, "options": options_here, "agent_args": agent_args, "backend": None,
                "podman_url": None, "cwd": cwd_here, "created": s.now(), "volume_id": s.volume_id(),
                "workspace": workspace_here,
                "ready": True, "name": name, "project": project_label(parts), "keep": True, "mode": "tmux",
                "imported": {"from": printable(manifest.get("name"))[:80], "at": s.now(),
                             "sandbox_ai": printable(manifest.get("sandbox_ai"))[:40], "machines": ran_on}}
        # (a check of an archive with its workspace's files: the folder is not made yet - the dry run starts in the
        # session's own folder, its workspace named by its options)
        stage = "asking the launcher whether it can start"
        s.check_start(key, data if os.path.isdir(str(cwd_here)) else {**data, "cwd": str(directory)})
        result["checked"] = True
        if check:
            return result
        stage = "keeping its memory and checkpoints"
        memory = None
        scope = key if own_memory and "--no-memory" not in options_here and workspace_here else None
        if "--no-memory" not in options_here and workspace_here:
            memory = import_memory(top / "memory", workspace_here, agent, scope)
            memory["own"] = bool(scope)
            if scope and memory.get("store"):
                made_memory = Path(memory["store"]).parent  # (its own: removed again with a session that fails)
        result["memory"] = memory
        folders = {here_path(os.path.normpath(p)) for p in [workspace_here, *s.option_paths(options_here)] if p}
        result["checkpoints"] = import_checkpoints(top / "checkpoints", workspace_here,
                                                   lambda p: here_path(s.mapped(p, maps)), key, name, agent, folders,
                                                   verified, beat) if workspace_here else None
        stage = "saving the session"
        with s.names_lock():
            again = None
            with contextlib.suppress(ValueError):
                again = s.resolve(name)
            if again is not None and again != existing:
                raise ValueError(f"the name {printable(name)} was taken meanwhile; choose another (--as NAME)")
            if existing is not None:
                module("transfer_canary").replaced(s, existing, result)  # (a marked one: said, its mark goes with it)
            if scope:
                data["memory_scope"] = scope

            def beside():
                # What its last run released for the run: kept with the session (its own folder), so that the next
                # resume here asks about it as it would have there. Never at a check (that returned above).
                keep = module("keep")
                with keep.released_lock(key):  # (r1 L2: every write of it under its lock)
                    keep.write_released(key, result["released"])
                module("transfer_canary").arrive(s, key, parts, result)  # (a canary's mark comes with it: gated here)
            # (one it replaces stays until all of the new one is written: R3-7)
            module("transfer_atomic").keep_new(s, key, data, existing, result, beside)
        made_key = servers = None  # kept
        if noted:
            places.note(places_root(s), workspace_here, origin, key)
        if aside is not None:
            shutil.rmtree(aside, ignore_errors=True)
        s.starts().record(name, "import", key, None, agent=agent, workspace=workspace_here)
        result.update(id=key, imported=True, home=str(directory / "home"))
        return result
    except OSError as exc:
        # Whatever the disk or the folders said, said with what was being done - never a bare "[Errno 13] ...: '/mnt/ext'".
        full = guard.no_space(exc, staging_root(s), getattr(progress, "bytes_done", None), stage)
        if full is not None:
            raise full from None
        raise ValueError(f"cannot be imported here: while {stage}: {printable(exc.strerror or exc)}"
                         + (f": {printable(exc.filename)!r}" if getattr(exc, "filename", None) else "")) from None
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        if servers:  # (registered for a session that was not kept: taken back - R3-8)
            module("transfer_mcp").withdraw(s, servers)
        if made_key is not None:
            shutil.rmtree(s.session_dir(made_key), ignore_errors=True)
            with contextlib.suppress(Exception):  # noqa: BLE001 - its checkpoints too (none of a session not kept)
                module("checkpoints").delete((locals().get("result") or {}).get("checkpoints", {})["ids"])
                (module("checkpoints").runs_dir() / f"{made_key}.json").unlink(missing_ok=True)
            if made_memory is not None:
                shutil.rmtree(made_memory, ignore_errors=True)
            if made_workspace is not None:
                clear_made(made_workspace, workspace_existed)
            if aside is not None and os.path.isdir(aside) and not os.path.lexists(workspace_here):
                with contextlib.suppress(OSError):
                    os.rename(aside, workspace_here)  # (the files that were there, back in their place)
            if noted:
                with contextlib.suppress(OSError):
                    places.put_back(places_root(s), workspace_here, note_before)




def project_label(parts):
    """The project's label of the archive's start plan (shown by list), when it is one: else None (the launcher's)."""
    label = (parts.get("start") or {}).get("project") if isinstance(parts.get("start"), dict) else None
    return label if isinstance(label, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", label) else None


def import_lines(result):
    shown = printable(result["name"])
    origin = result.get("from") or {}
    lines = [f"{'checked' if not result.get('imported') else 'imported'}: {shown} ({printable(result['agent'])}), "
             f"from {printable(origin.get('name'))} (sandbox-ai {printable(origin.get('sandbox_ai'))}, "
             f"{printable(origin.get('created'))})",
             f"  starts with: {printable(shlex.join(result['options']))}",
             f"  in: {printable(result['cwd'])}" + (f" (workspace {printable(result['workspace'])}"
                                                     + (", its files from the archive)" if result.get(
                                                         "workspace_files") else ")") if result.get("workspace")
                                                    else "")]
    if result.get("include_secrets"):
        lines.append("  warning: the archive holds logins and keys (exported with --include-secrets)")
    for item in result.get("asked") or []:
        lines.append(f"  warning: {printable(item)}")
    lines += [f"  note: {printable(item)}" for item in [*(result.get("warnings") or []), *texts(result.get("carried"))]]
    if result.get("approvals"):
        if result.get("granted"):
            lines.append(f"  network approvals granted again (options of this session): "
                         f"{printable(' '.join(result['approvals']))}")
        else:
            lines.append(f"  network approvals not granted (--grant-approvals grants them, asked): "
                         f"{printable(' '.join(result['approvals']))}")
    if result.get("released"):
        lines.append(f"  released for the run on the other machine (kept for its next resume, which asks): "
                     f"{', '.join(printable(item['id']) for item in result['released'])}")
    for item in result.get("not_carried") or []:
        lines.append(f"  not carried: {printable(item)}")
    memory = result.get("memory")
    if memory:
        lines.append(f"  memory: {memory['added']} files copied as the session's own memory (the project's memory, "
                     "which the other sessions of the folder share, stays as it is)" if memory.get("own") else
                     f"  memory: {memory['added']} files added to the project's memory here"
                     + (f"; kept as they are here (the project's own): {', '.join(map(printable, memory['kept_here']))}"
                        if memory["kept_here"] else ""))
    checkpoints = result.get("checkpoints")
    if checkpoints:
        lines.append(f"  checkpoints: {len(checkpoints['ids'])} (sandbox-ai checkpoint list {shown})")
    made_links = result.get("links") or {}
    if made_links.get("made"):
        lines.append(f"  links: {made_links['made']} links of its HOME and workspace made again (each stays inside "
                     "its folder)")
    for item in made_links.get("left") or []:
        lines.append(f"  note: link not made: {printable(item)}")
    if result.get("replaced_canary") is not None:
        lines.append(module("transfer_canary").replaced_line(shown, result["replaced_canary"]))
    if result.get("canary") is not None:
        lines.append(module("transfer_canary").line(shown, result["canary"], bool(result.get("imported"))))
    elif result.get("imported"):
        lines.append(f"continue it (the agent resumes its conversation): sandbox-ai resume {shown}")
    else:
        lines.append("it can start here (checked: nothing was kept)")
    return lines


# --- a duplicate here, a copy or move over SSH ----------------------------------------------------------------------

def transfer_dir(s):
    """A private staging folder for a transfer (its archive, or only its marker), claimed by this process: one that
    outlives it is removed by the next transfer or import (reap_stale)."""
    folder = Path(staging_root(s)) / f".transfer-{secrets.token_hex(6)}"
    folder.mkdir(mode=0o700)
    module("transfer_guard").claim(folder)
    return folder


def confirm_secrets(include_secrets, yes, ask=None):
    if not include_secrets or yes:
        return
    said = ask_yes("Take the logins, keys and secrets of its HOME along? Whoever has them can log in as you. [y/N] ",
                   ask)
    if said is None:
        raise ValueError("--include-secrets takes logins and keys along: confirm it with --yes (nothing here can ask)")
    if not said:
        raise ValueError("not done: --include-secrets was not confirmed")


def confirm_approvals(offered, grant, yes, ask=None):
    """Whether the network approvals OFFERED are granted at the other end: only with GRANT, confirmed here (YES, or
    a y at the terminal) after they were shown."""
    if not offered or not grant:
        return False
    if yes:
        return True
    said = ask_yes(f"Grant these network approvals again at the other end? {' '.join(offered)} [y/N] ", ask)
    if said is None:
        raise ValueError(f"--grant-approvals: confirm them with --yes (nothing here can ask): {' '.join(offered)}")
    return said


def default_workspace_map(s, key, new_name, maps, with_workspace):
    """MAPS, with the workspace mapped to WORKSPACE-NEW_NAME beside it when its files are taken along and no map
    names it (a duplicate's own copy)."""
    if not with_workspace:
        return list(maps)
    workspace = s.load(key).get("workspace")
    if not isinstance(workspace, str) or s.mapped(workspace, s.parse_maps(maps)) != workspace:
        return list(maps)
    return [*maps, f"{workspace.rstrip('/')}={workspace.rstrip('/')}-{new_name}"]


def workspace_choice(s, key, maps, with_workspace):
    """What a duplicate (or a copy) does with the working folder of KEY: "copy" (its files are copied, WITH_WORKSPACE:
    beside it, or where --map says), "other" (--map puts the new session on another folder, nothing copied), "shared"
    (the same folder: both agents change the same files), "none" (it names no folder)."""
    workspace = s.load(key).get("workspace")
    if not isinstance(workspace, str):
        return "none"
    if with_workspace:
        return "copy"
    # (the folder itself, not its spelling: the session's own folder named through a link is the shared one - its
    # memory the clone's own -, never "another folder" whose project memory the two would then share)
    return "other" if here_path(s.mapped(workspace, s.parse_maps(maps))) != here_path(workspace) else "shared"


def shared_words(name, workspace, command="duplicate"):
    """The one line a command says on standard error when the new session works in the same folder as the old one
    (WORKSPACE), and how to choose another."""
    return (f"sandbox-ai session {command}: {printable(name)} works in the same folder {printable(workspace)} as the "
            f"new session: both agents change the same files, and what belongs to the folder is shared too (its "
            f"project file .sandbox-ai.json, the project's always-approvals and allow-lists); the HOME, the "
            f"conversation, the agent memory, the saved options and the checkpoints are each one's own "
            f"(--with-workspace copies the folder, --map {printable(workspace)}=FOLDER chooses another folder)")


def make_folder(path):
    """The folder PATH made with the parents that are missing; the folders this made, the deepest first."""
    made, here = [], os.path.abspath(path)
    while not os.path.lexists(here):
        made.append(here)
        here = os.path.dirname(here)
    os.makedirs(path, exist_ok=True)
    return made


def unmake_folders(made):
    """What make_folder made, removed again where still empty (a failed duplicate leaves no folder of its own)."""
    for folder in made:
        with contextlib.suppress(OSError):
            os.rmdir(folder)


def precheck_duplicate(s, key, new_name, maps, with_workspace, choice=None):
    """What an import would refuse after the whole state was read - the name taken, the folder for the workspace's copy
    with files or one that cannot be made - said first, before the session is paused and a byte is copied (the import
    checks again). CHOICE "other": the folder the human chose that is not there is made now (empty: the new session
    works in it) - the folders made, for the undo (unmake_folders)."""
    taken = None
    with contextlib.suppress(ValueError):
        taken = s.resolve(new_name)
    if taken is not None:
        raise ValueError(f"there is a session {printable(new_name)} here already: choose another name")
    workspace = s.load(key).get("workspace")
    if with_workspace and isinstance(workspace, str):
        folder = mapped_path(s, workspace, s.parse_maps(maps))
        if here_path(folder) == here_path(workspace):
            # (its files would be placed onto themselves: an empty folder replaced under a session that works in it)
            raise ValueError(f"{printable(folder)} is the folder {printable(s.display(key, s.load(key)))} works in: "
                             f"choose another folder for the copy (--map {printable(workspace)}=FOLDER), or share "
                             "it (no --with-workspace)")
        problem = module("transfer_guard").folder_problem(folder, True) if isinstance(folder, str) else None
        if problem:
            raise ValueError(f"{printable(problem)}: choose another folder for the copy (--map "
                             f"{printable(workspace)}=FOLDER)")
        if isinstance(folder, str) and not empty_or_missing(folder):
            raise ValueError(files_there(folder, workspace))
    if choice == "other" and isinstance(workspace, str):
        folder = mapped_path(s, workspace, s.parse_maps(maps))
        problem = module("transfer_guard").folder_problem(folder, True)
        if problem:
            raise ValueError(f"{printable(problem)}: choose another folder (--map {printable(workspace)}=FOLDER)")
        if not os.path.lexists(folder):
            return make_folder(folder)
    return []


@module("transfer_canary").copies
def duplicate(s, name, new_name, maps=(), with_workspace=False, include_secrets=False, checkpoints=True, grant=False,
              yes=False, ask=None, out=print, include_caches=False, progress=None, folder=None):
    """`sandbox-ai session duplicate NAME NEW`: a second session of this machine from the state of NAME (a running one
    paused for the moment): its own HOME and name, its workspace shared - or, WITH_WORKSPACE, a copy of it
    (beside it, WORKSPACE-NEW, unless --map says where). Not started: sandbox-ai resume NEW. The import's result. The
    FOLDER: where the new session works (the workspace's place, as --map WORKSPACE=FOLDER says it; made when it is not
    there): with WITH_WORKSPACE the copy goes there, else the new session works in that folder as it is. The
    state goes from the export into the import through a pipe (no archive is kept here); the room for it is measured
    first; what the tools fetch again (caches, downloads) is not copied unless INCLUDE_CACHES."""
    guard = module("transfer_guard")
    key = s.resolve(name)
    if not re.fullmatch(s.SESSION_NAME, str(new_name)):
        raise ValueError(f"not a session name: {printable(new_name)}")
    module("transfer_canary").gate(s, key)  # (asked before anything is made; its export finds the answer)
    module("transfer_atomic").not_held(s, key)  # (a relayed move holds it for its target: R3-3)
    confirm_secrets(include_secrets, yes, ask)
    workspace = s.load(key).get("workspace")
    if folder:
        if not isinstance(workspace, str):
            raise ValueError(f"{printable(name)} names no workspace folder: --folder has nothing to put elsewhere")
        if not os.path.isabs(str(folder)) or "\0" in str(folder) or "\n" in str(folder):
            raise ValueError(f"--folder {printable(folder)}: an absolute path")
        maps = [*maps, f"{workspace.rstrip('/')}={str(folder).rstrip('/') or '/'}"]
    choice = workspace_choice(s, key, maps, with_workspace)
    maps = default_workspace_map(s, key, new_name, maps, with_workspace)
    made = precheck_duplicate(s, key, new_name, maps, with_workspace, choice)
    try:
        result = duplicate_state(s, key, new_name, maps, with_workspace, include_secrets, checkpoints, grant, yes, ask,
                                 out, include_caches, progress, choice)
    except BaseException:
        unmake_folders(made)
        raise
    if made:
        result["created_folder"] = made[0]
    try:  # (the new session is kept: what follows is said, never a failure of the duplicate - C8)
        went = module("artex_carry").here(s, key, result["id"]) if result.get("id") else None  # (its findings: R3-9)
        behind = [] if went else s.artex_left_behind(key, new_name)  # (not copied: said, with how)
        result.setdefault("notes", []).extend([f"ARTEX's data (its findings) went along: the Podman volume {went}"]
                                              if went else behind) if went or behind else None
        if choice in ("copy", "other"):
            own_project_file(s, workspace, s.load(result["id"]).get("workspace") if result.get("id") else None, result)
    except (OSError, ValueError) as exc:
        result.setdefault("warnings", []).append(f"after the copy: {printable(exc)[:300]}")
    return result


def own_project_file(s, workspace, folder, result):
    """A duplicate in another FOLDER than the original's WORKSPACE gets a project file of its own
    (transfer_project.own_project_file)."""
    return module("transfer_project").own_project_file(s, workspace, folder, result, printable)


def duplicate_state(s, key, new_name, maps, with_workspace, include_secrets, checkpoints, grant, yes, ask, out,
                    include_caches, progress, choice):
    """duplicate's work, after its checks: the state read here and kept as the new session."""
    guard = module("transfer_guard")
    with guard.terminable(), guard.transfer_lock(s.session_dir(key), f"duplicate to {printable(new_name)}"):
        reap_stale(s)
        unpack_packed_home(s, key, lambda line: out(f"sandbox-ai session duplicate: {line}"))  # (counted, then read)
        found = si().locate(key)
        counted = si().estimate(found, include_caches, found.get("workspace") if with_workspace else None)
        total = counted["bytes"] + counted["workspace_bytes"]
        short = guard.room([(staging_root(s), total)], RESERVE)
        if short:
            raise guard.NoSpace("; ".join(short) + ": a duplicate holds its own copy of the HOME here (the caches and "
                                "downloads are not copied already; --no-checkpoints, no --with-workspace take less)")
        offered = approval_words(collect_approvals(found))
        granted = confirm_approvals(offered, grant, yes, ask)
        reader, writer = os.pipe()
        failed = []

        def produce():
            try:
                with os.fdopen(writer, "wb") as sink:
                    export_state(s, key, None, include_secrets, with_workspace, checkpoints, include_caches=include_caches,
                                 stream=sink)
            except BaseException as exc:  # noqa: BLE001 - said by the caller, in place of the import's "damaged"
                failed.append(exc)
        thread = threading.Thread(target=produce, daemon=True)
        thread.start()
        try:
            with os.fdopen(reader, "rb") as source:
                result = import_archive(s, source, new_name, maps, grant=granted, yes=True, ask=ask, out=out,
                                        progress=progress, expect={"bytes": total, "workspace_bytes":
                                                                   counted["workspace_bytes"]},
                                        own_memory=choice == "shared")
        except BaseException:
            thread.join(timeout=30)
            if failed and not isinstance(failed[0], BrokenPipeError):
                raise failed[0] from None
            raise
        thread.join(timeout=30)
        if failed and not result.get("imported"):
            raise failed[0]
        if failed:  # (after the new session was kept, complete: what its export did after the archive - C8)
            result.setdefault("warnings", []).append(f"after the copy: {printable(failed[0])[:300]}")
        result["workspace_choice"] = choice
        if choice == "shared":  # (said once, by the choice: not again as "the archive names it")
            shared = os.path.normpath(str(s.load(key).get("workspace") or ""))
            result["asked"] = [item for item in result.get("asked") or [] if not str(item).startswith(shared + ":")]
        return result


def refused(out, command, shown, there, stdout, stderr, advice=True):
    """The host's refusal of a state, each command it names as this machine types it (transfer_parts.for_here: C4),
    then - ADVICE - what follows it (transfer_parts.advice: an MCP server's folder there, the --map hint)."""
    out(f"sandbox-ai session {command}: {shown} cannot be imported on {there}:")
    for line in remote_text(stdout, stderr):
        out(f"  {module('transfer_parts').for_here(line, there)}")
    for line in module("transfer_parts").advice(there, " ".join(remote_text(stdout, stderr, 40))) if advice else ():
        out(line)


def remote_text(stdout, stderr, limit=12):
    return [printable(line) for line in (stderr or stdout or "").strip().splitlines()[-limit:]]


def answered(stdout):
    """What a host's `session import --json` said that this machine says on: {"asked": [text], "warnings": [text],
    "same_name": [entries its disk left out: a name it does not tell from one it kept]}.
    A host's answer is data of another machine: JSON of another shape (a list, a number, lists of other things) says
    nothing - it never ends a copy that was kept there in a traceback."""
    try:
        found = json.loads(stdout)
    except (TypeError, ValueError, RecursionError):
        found = None
    found = found if isinstance(found, dict) else {}
    return {key: texts(found.get(key), 200) for key in ("asked", "warnings", "same_name", "not_carried", "carried")}


def links_unmade(exported, stdout, there, command):
    """The line for the links an archive carried (EXPORTED: the export's result, its parts' "links") that the import
    on THERE did not make: its answer STDOUT names no "links" - a sandbox-ai there that does not know them yet (before
    0.2.87) keeps the archive and ignores them."""
    parts = exported.get("parts") if isinstance(exported, dict) else None
    count = (parts.get("links") or {}).get("count") if isinstance(parts, dict) and isinstance(parts.get("links"),
                                                                                             dict) else None
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        return []
    try:
        found = json.loads(stdout)
    except (TypeError, ValueError, RecursionError):
        found = None
    if isinstance(found, dict) and isinstance(found.get("links"), dict):
        return []
    return [f"sandbox-ai session {command}: warning: {count} link{'' if count == 1 else 's'} in its folders were "
            f"not made on {there}: its sandbox-ai does not know them yet - update it (sandbox-ai hosts update "
            f"{there}), then {command} it again with --replace"]


def older(stdout, stderr, host, status=2):
    """HOST's answer (STATUS, STDOUT, STDERR) is that of a sandbox-ai older than this one that lacks the command or an
    option: hosts.too_old_there - its version, never the words alone (weekly review 2026-12-27, B2)."""
    return module("hosts").too_old_there(host, status, stdout, stderr)


def unreachable(out, command, there, status, stdout, stderr, sent=None, source=None):
    """What a copy or move says when HOST was not reached (STATUS 124, 127, 255) or has a sandbox-ai that takes no
    session's state; else what it said. SENT: the name it would have there - the state was on its way when the
    connection ended, and the host may have kept it (or be keeping it still): said, not "nothing was copied". SOURCE:
    the host the session is on (a relay), else this machine."""
    if status in (124, 127, 255) and sent:
        out(f"sandbox-ai session {command}: the connection to {there} ended (exit status {status}) while the state was "
            f"on its way: {there} may have kept it as {printable(sent)} (or still be working on it) - look: "
            f"sandbox-ai hosts run {there} -- list --all; before starting it there, check that it is complete")
        for line in remote_text(stdout, stderr, 6):
            out(f"  {line}")
        out(f"  a try again needs --replace if it is there; {f'on {source}' if source else 'here'} the session is as "
            "it was")
    elif status in (124, 127, 255):
        what, hint = module("transfer_parts").unreached(module("hosts"), there, status, stderr)
        out(f"sandbox-ai session {command}: {what}: nothing was copied")
        for line in remote_text(stdout, stderr, 6):
            out(f"  {line}")
        out(f"  {hint}")
    elif older(stdout, stderr, there, status):
        out(f"sandbox-ai session {command}: the sandbox-ai on {there} is older and cannot take a session's state: "
            f"update it (sandbox-ai hosts update {there}), or copy only its configuration (--config-only)")
    else:
        out(f"sandbox-ai session {command}: {there} gave no answer to `sandbox-ai session import --help` (exit "
            f"{status}): nothing was copied")
        for line in remote_text(stdout, stderr, 6):
            out(f"  {line}")


CHECK_SECONDS = 180      # the check on the host: a small archive and a dry run there
STREAM_SAID = 1 << 20      # bytes of what the sending host said that are kept
STREAM_IDLE = 600        # seconds the host may take no byte of the state and say nothing before the transfer is ended
TRANSFER_SECONDS = 7200  # the whole transfer, at most


def spelled_maps(maps, data):
    return module("transfer_folders").spelled_maps(maps, data)  # (every spelling of each folder of MAPS)


@module("transfer_canary").copies
def transfer(s, name, host, new_name=None, maps=(), move=False, check=False, replace=False, include_secrets=False,
             with_workspace=False, checkpoints=True, grant=False, yes=False, run=None, run_file=None, ask=None,
             out=print, run_stream=None, include_caches=False, via_file=False, progress=None, fix=False,
             place_ask=None, plan_folders=False, delete_source=False, source_ask=None, update_hooks=None):
    """`sandbox-ai session copy|move NAME HOST` with its state: the host asked first (does it take a session's state?),
    then where its folders go there (transfer_folders.py: a folder that cannot lie at its path there gets a place below
    that user's HOME - asked once on a terminal, PLACE_ASK(question) for tests; PLAN_FOLDERS: only that plan, as
    JSON), then a check there with a small archive of the configuration and the sizes (`session import --check`: the folders
    there, the room on its disks, a dry run - before the session is paused or a byte of its state is sent), then the
    state streamed as the standard input of `session import -` there (no archive is kept here; VIA_FILE: written
    into a file here first, after measuring the room for it), then `session resume` there; a copy thaws it here
    right after the snapshot, a move stops it here once it runs there (a failure there thaws it again). One transfer
    of a session runs at a time (a lock that a dead process never holds). A SIGTERM (the app's Cancel, a closed window)
    ends it through its clean-up: the connection, the partial files and the pause. A move leaves the session here,
    stopped, until it is deleted: DELETE_SOURCE deletes it once it runs there, a terminal is asked (SOURCE_ASK: for
    tests), No first. CHECK: only the check there.
    PROGRESS: transfer_progress.Progress (phases checking, transferring, importing, starting, cleaning). The exit
    status."""
    s.other_host(host)
    hosts = s.hosts()
    run = run or hosts.run_reached
    run_file = run_file or hosts.run_with_file
    run_stream = run_stream or hosts.run_with_stream
    guard, tp = module("transfer_guard"), module("transfer_progress")
    key = s.resolve(name)
    data = s.load(key)
    maps = spelled_maps(maps, data)  # (each folder in every spelling of it: the host cannot resolve our links)
    shown, there = printable(s.display(key, data)), printable(host)
    target = new_name or s.display(key, data)
    command = "move" if move else "copy"
    if not re.fullmatch(s.SESSION_NAME, str(target)):
        raise ValueError(f"not a session name: {printable(target)}")
    if not plan_folders:
        module("transfer_canary").gate(s, key, move)  # (before the host is asked anything; the export finds it)
        module("transfer_atomic").not_held(s, key)  # (a relayed move holds it for its target: R3-3)
    # (its ruleset files read and checked here; sent only once the host has answered: transfer_locked)
    plan_problems = s.transfer_plan(key, send_rules=lambda rules: "-")[3]
    for problem in plan_problems:
        out(f"sandbox-ai session {command}: {problem}")
    if plan_problems:
        return 1
    if not plan_folders:
        confirm_secrets(include_secrets, yes, ask)
    progress = progress or tp.Progress("none")
    progress.steps = [step for step in ("checking", "packing" if via_file and not check else None,
                                        "transferring", "importing", "starting", "cleaning") if step]
    if check:
        progress.steps = ["checking"]
    status, outcome = 1, {}
    with guard.terminable(), guard.transfer_lock(s.session_dir(key), f"{command} to {there}"):
        try:
            status = transfer_locked(s, key, data, shown, there, target, command, host, maps, move, check, replace,
                                     include_secrets, with_workspace, checkpoints, grant, yes, run, run_file,
                                     run_stream, ask, out, include_caches, via_file, progress, fix, place_ask,
                                     plan_folders, outcome, update_hooks)
        finally:
            progress.finish(status == 0)
    if status == 0 and outcome.get("moved"):
        # (after the transfer's lock is given back: a delete waits for no transfer of its own)
        module("transfer_parts").source_after_move(s, shown, there, delete_source, source_ask, out,
                                                   lambda: s.delete(key, yes=True), f"sandbox-ai session delete {shown}",
                                                   lacking=outcome.get("lacking", 0))
    if status == 0 and outcome.get("started"):
        module("transfer_parts").attach_offered(s, host, outcome["started"], there)
    return status


def relay(*args, **kwargs):
    """relay_run - and once more from its start when the target's sandbox-ai was updated for it."""
    outcome = {}
    status = relay_run(*args, **kwargs, outcome=outcome)
    if outcome.get("again"):
        status = relay_run(*args, **kwargs, updated=True)
    return status


def relay_run(s, source, name, target, new_name=None, maps=(), move=False, check=False, replace=False,
              include_secrets=False, with_workspace=False, checkpoints=True, grant=False, yes=False, ask=None,
              out=print, include_caches=False, progress=None, argv=None, run=None, popen=None, plan_folders=False,
              place_ask=None, fix=False, delete_source=False, source_ask=None, update_hooks=None, updated=False,
              outcome=None):
    """`sandbox-ai session copy|move SOURCE:NAME TARGET`: the session NAME of the host SOURCE to TARGET - another host
    of sandbox-ai hosts, or this machine ("local") - relayed by this machine: `session export NAME -` on SOURCE is the
    standard input of `session import -` on TARGET (two SSH connections of this machine; neither host needs to know
    the other, nothing is kept here), then `session resume` on TARGET; a move then stops it on SOURCE (its HOME stays
    there until it is deleted). The import checks the archive as untrusted input and by a dry run before anything is
    kept; CHECK: only that (nothing kept, nothing started). The exit status."""
    import subprocess
    hosts = s.hosts()
    argv, run, popen = argv or hosts.argv, run or hosts.run_reached, popen or subprocess.Popen
    guard, tp = module("transfer_guard"), module("transfer_progress")
    command = "move" if move else "copy"
    known = hosts.load()
    if source in (None, "", hosts.LOCAL) or source not in known:
        raise ValueError(f"no host {printable(source)} (sandbox-ai hosts list); a session of this machine is named "
                         "without a host")
    if target != hosts.LOCAL and target not in known:
        raise ValueError(f"no host {printable(target)} (sandbox-ai hosts list); this machine is: {hosts.LOCAL}")
    if target == source:
        if not (check or plan_folders or move):
            done = module("transfer_folders").duplicate_there(s, source, name, new_name, run, maps, with_workspace,
                                                              checkpoints, include_caches, include_secrets, grant, yes)
            if done is not None:
                return done
        raise ValueError(f"{printable(source)} is where the session is: a second session there is sandbox-ai hosts "
                         f"run {printable(source)} -- session duplicate NAME NEW")
    wanted = new_name or name
    for value in (name, wanted):
        if not re.fullmatch(s.SESSION_NAME, str(value)):
            raise ValueError(f"not a session name: {printable(value)}")
    here, there = printable(source), ("this machine" if target == hosts.LOCAL else printable(target))
    shown = printable(name)
    # The source's help is asked first, for a copy too: only this version's export writes the archive to its standard
    # output and says its result beside it (--hold, --json). 0.2.86 and older have no `export -`: they write a file
    # named "-" into the HOME there, and the target reads "not a tar.gz archive" (live 2026-12-25) - refused here,
    # with what updates it. A source that does not answer its help: asked as before, without the newer words.
    def source_help():
        with contextlib.suppress(OSError, TypeError, ValueError):
            status, said, _ = run(source, ["session", "export", "--help"], timeout=60)
            said = said if status == 0 and isinstance(said, str) else ""
            return "--hold" in said, said
        return False, ""
    knows, answered_help = source_help()
    if answered_help.strip() and not knows and not plan_folders:
        # Updated there and then (asked once on a terminal, --fix without asking), and the relay goes on - never
        # only the command to type (user rule 2026-12-25).
        refusal = (f"sandbox-ai session {command}: the sandbox-ai on {here} is older and cannot send a session's "
                   f"state to another host: update it (sandbox-ai hosts update {here}), then {command} it again - "
                   "nothing was sent")
        try:
            module("transfer_parts").update_there(s, source, refusal, command, fix, update_hooks)
        except ValueError as exc:
            for line in str(exc).splitlines():
                out(line)
            return 1
        knows, answered_help = source_help()
        if answered_help.strip() and not knows:
            out(f"sandbox-ai session {command}: the sandbox-ai on {here} is still too old after its update (it "
                f"knows no `session export - --hold`): nothing was sent - sandbox-ai hosts list says its version")
            return 1
    # Where its folders go at the target, before anything is exported: the source says which it names and its user's
    # HOME (session plan), the target where they can lie (transfer_folders.py). A host that answers neither (an
    # older sandbox-ai): as before.
    maps, tf = list(maps), module("transfer_folders")
    planned = relayed_plan(source, name, run)
    named = planned and planned["folders"]
    if not plan_folders:
        try:  # (a session of that name at the target: asked about before anything is exported)
            wanted, replace = tf.settle_name(s, target, wanted, replace, run, command, there, out, ask=place_ask)
        except ValueError as exc:
            out(f"sandbox-ai session {command}: {exc}")
            return 1
    if named is not None or plan_folders:
        try:
            add, with_workspace, found = (None, with_workspace, None) if named is None else tf.arrange(
                s, target, named, maps, with_workspace, run, command, there, out, ask=place_ask,
                source_homes=planned["homes"], plan_only=plan_folders,
                again={"origin": planned.get("origin"), "name": wanted, "replace": bool(replace),
                       "folder": next((item["path"] for item in named if item["role"] == "workspace"), None)})
        except ValueError as exc:
            for line in str(exc).splitlines():
                out(f"sandbox-ai session {command}: {line}" if not line.startswith(" ") else line)
            return 1
        if plan_folders:
            out(json.dumps({"host": target, "home": None, "folders": [], **(found or {}),
                            "known": found is not None}, indent=1))
            return 0
        maps = [*(add or []), *maps]
    if planned and planned["agent"]:
        # What its start lacks at the target - a secret it names, its image, a toolchain, an MCP server -: asked
        # about and made there before anything is exported, as the copy of this machine's session does (live
        # 2026-12-25: said only after the whole state was sent, as a command to type).
        # (a secret the source host keeps is sent from there: secrets send --from, a pipe of this machine)
        # (a locked store there is opened first - a secret brought there goes into it -, not found out by the start
        # after everything was sent)
        if not module("transfer_parts").store_open(s, target, planned["options"], run, out, command, move=move):
            return 1
        lacking = s.secrets_lacking(target, planned["options"], run, source=source)
        if lacking and not s.secrets_there(out, command, target, lacking, move, fix, source=source):
            return 1
        # (its kits, packed on the source host and given to the target: transfer_parts.py)
        module("transfer_parts").send_kits(source, target, planned["options"], run, out, command, printable,
                                           offer=s.hosts().update_offered, older=s.hosts().too_old_there)
        s.lacking_there(out, command, target, [planned["agent"], "--no-config", *s.map_options(
            [value for value in planned["options"] if value != "--no-config"],
            s.parse_maps([value for value in maps if "=" in str(value)]))], run, fix)
    if not module("transfer_mcp").relay_ready(s, source, target, name, run, out, command, move, fix, update_hooks):
        return 1  # (the project's MCP servers: what they lack at the target brought, an older source updated)
    confirm_secrets(include_secrets, yes, ask)
    # (its network approvals, named by the source's plan; one that names none - an older sandbox-ai - is asked as
    # before, without them)
    offered = planned.get("approvals") if planned else None
    if offered is None:
        granted = confirm_approvals(["those it had"], grant, yes, ask)
    else:
        granted = confirm_approvals(offered, grant, yes, ask)
        if grant and not offered:
            out(f"sandbox-ai session {command}: {shown} has no network approvals to grant again (--grant-approvals)")
    progress = progress or tp.Progress("none")
    progress.steps = ["checking"] if check else ["transferring", "importing", "starting", "cleaning"]
    # A move holds the session paused on its host from the snapshot on (export --hold), until it is stopped there
    # once it runs at the target - or thawed again when anything fails: what its agent did in between (the import and
    # the start at the target: minutes when an image is built) would be lost, and deleted with --delete-source. A
    # source whose sandbox-ai knows no --hold thaws it right after the snapshot, as before.
    hold = bool(knows and move and not check)
    export_words = ["session", "export", name, "-", *(["--include-secrets", "--yes"] if include_secrets else []),
                    *(["--with-workspace"] if with_workspace else []), *([] if checkpoints else ["--no-checkpoints"]),
                    *(["--include-caches"] if include_caches else []), *(["--hold"] if hold else []),
                    *(["--json"] if knows else [])]
    import_words = transfer_args(wanted, maps, replace, granted, check, [], None)
    status, started, held = 1, [], {"paused": hold, "stopped": False}
    before = (module("transfer_finish").session_there(s, target, wanted, run) or {}).get("id") if replace else None

    def end(process):
        if process.poll() is None:
            with contextlib.suppress(OSError):
                os.killpg(process.pid, 15)
            with contextlib.suppress(Exception):
                process.wait(timeout=10)

    try:
        with guard.terminable():
            progress.phase("checking" if check else "transferring",
                           f"the state of {shown} from {here} to {there}")
            sender = popen(argv(source, export_words), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, start_new_session=True)
            started.append(sender)
            receiver = popen(argv(target, import_words), stdin=sender.stdout, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, start_new_session=True)
            started.append(receiver)
            sender.stdout.close()  # (the receiver holds the pipe: a sender that ends closes its input)
            said = []
            reader = threading.Thread(target=lambda: said.append(sender.stderr.read(STREAM_SAID)), daemon=True)
            reader.start()
            try:
                stdout, stderr = receiver.communicate(timeout=TRANSFER_SECONDS)
            except subprocess.TimeoutExpired:
                out(f"sandbox-ai session {command}: no end within {TRANSFER_SECONDS} s: ended; {there} kept nothing "
                    f"unless it says so (sandbox-ai hosts run {there} -- list --all)")
                return 1
            sender.wait(timeout=60)
            reader.join(timeout=10)
            stdout, stderr = (value.decode("utf-8", "replace") for value in (stdout, stderr))
            sent = (said[0] if said else b"").decode("utf-8", "replace")
            exported = module("transfer_said").export_said(sent)
            if exported:  # (what the export did, known before anything can fail: held only when it paused it)
                held["paused"] = bool(exported.get("held"))
            # (both ended badly: a target that refused the state while it arrived closed the export's pipe - its
            # reason is the one to say; one that only read a stream that ended has none of its own)
            refused_there = receiver.returncode != 0 and stderr.strip() and "not a tar.gz archive" not in stderr
            if sender.returncode != 0 and not refused_there:
                out(f"sandbox-ai session {command}: {shown} could not be exported on {here}"
                    + (" (it was not reached)" if sender.returncode == 255 else "") + ":")
                for line in remote_text("", sent):
                    out(f"  {line}")
                if " paused by a canary " in sent:  # (fixes.canary_refusal there: its answer is given on that host)
                    out(f"  answer the canary there: sandbox-ai hosts run {here} -- canaries resume {shown}")
                return 1
            newer = module("transfer_parts").newer_refused(stderr)  # (what the archive carries is too new there: C2)
            if receiver.returncode != 0 and target != hosts.LOCAL and not updated and (older(
                    stdout, stderr, target, receiver.returncode) or newer):
                # (a target whose sandbox-ai takes no session's state: updated there and then, and the relay once
                # more from its start - nothing was kept there, the source is thawed by the clean-up below)
                said = [module("transfer_parts").newer_message(command, shown, there, module(
                    "transfer_canary").too_old(stderr))] if newer else []
                if not newer:
                    unreachable(said.append, command, there, receiver.returncode, stdout, stderr)
                try:
                    module("transfer_parts").update_there(s, target, "\n".join(said), command, fix, update_hooks)
                except ValueError as exc:
                    for line in str(exc).splitlines():
                        out(line)
                    return 1
                if outcome is not None:
                    outcome["again"] = True
                return 1
            code = receiver.returncode
            if code in (124, 255) and target != hosts.LOCAL:  # (the connection ended on the way: C3)
                if check or re.search(r"connect to host|resolve hostname|Permission denied \(|verification failed",
                                      stderr):
                    unreachable(out, command, there, code, stdout, stderr, source=here)
                    return 1
                # (the target asked whether it kept it - complete, or nothing - and on with its start when it did: C7)
                kept = module("transfer_finish").kept_after_drop(s, target, wanted, run, before)
                for line in module("transfer_finish").dropped_lines(s, command, there, wanted, kept, code, here):
                    out(line)
                if not kept:
                    return 1
                code, stdout = 0, '{"links": {}}'  # (its answer went with the connection: nothing said of it)
            if code != 0:
                refused(out, command, shown, there, stdout, stderr, advice=False)
                return 1
            result = answered(stdout)
            for item in result["asked"] + result["warnings"]:
                out(f"sandbox-ai session {command}: warning: {printable(item)}")
            for item in result["carried"]:
                out(f"sandbox-ai session {command}: {printable(item)} (on {there})")
            for item in result["not_carried"] if not check else []:
                out(f"sandbox-ai session {command}: not carried along: {printable(item)[:300]}")
            left = [item for item in exported.get("left_out") or [] if isinstance(item, dict)]
            for line in workspace_left_out([f"{item.get('path')}: {item.get('why')}" for item in left] if exported
                                           else [line.strip() for line in sent.splitlines()], command):
                out(line)
            for line in module("transfer_said").home_left_out(left, command):
                out(line)
            if target != hosts.LOCAL and not check:
                for line in links_unmade(exported, stdout, there, command):
                    out(line)
            if check:
                out(f"sandbox-ai session {command}: {shown} of {here} can start on {there} with its state (checked, "
                    "nothing kept)")
                status = 0
                return 0
            where = "" if target == hosts.LOCAL else f"hosts run {there} -- "
            marked_said = module("transfer_canary").said_of((exported or {}).get("parts"))
            if marked_said is not None and module("transfer_canary").not_started(
                    s, None, out, command, shown, there, printable(wanted), where, move, marked_said):
                status = 0
                return 0  # (a canary's mark came with it: never started by the copy - gated there)
            if planned and planned.get("artex"):  # (its source says it has ARTEX's data: R3-9)
                module("artex_carry").relayed(s, source, name, target, wanted, argv, popen, out, command, here, there)
            progress.phase("starting", f"starting it on {there}")
            finishing = module("transfer_finish")
            words = finishing.finish_words(s, name, target, wanted, move, source)
            for first in (True, False):  # (a start that failed: offered again right here, else how to finish it)
                try:
                    started_, stdout, stderr = module("transfer_parts").start_there(hosts, target, wanted, run, there,
                                                                                    printable)
                except guard.Interrupted:
                    # Ended while it started there: it is kept there, stopped or started - said, with where to look.
                    out(f"sandbox-ai session {command}: {shown} was imported on {there} as {printable(wanted)}; its "
                        f"start there was ended: look at it with sandbox-ai {where}list --all; start it there with: "
                        f"{s.launcher().FIXES.command_text(words)}"
                        + (f"; {shown} stays on {here} as it was" if move else ""))
                    raise
                if started_ == 0 or not finishing.start_failed(s, out, command, shown, there, wanted, words, [
                        module("transfer_parts").for_here(line, there) for line in remote_text(stdout, stderr)],
                        started_, first, move, f"on {here}"):
                    break
            if started_ != 0:
                return started_ or 1
            held["there"] = True  # (it runs there: never resumed on its source by the clean-up - R3-5)
            if move and module("transfer_atomic").resumed_meanwhile(s, source, name, wanted, target, held, run, out,
                                                                    here, there, words):
                return 1  # (its work since the snapshot is only there: never stopped or deleted unasked - R3-6)
            if move:
                progress.phase("cleaning", f"stopping it on {here}")
                stopped, stdout, stderr = run(source, ["session", "stop", name], timeout=300)
                held["stopped"] = stopped == 0
                if stopped != 0:
                    out(f"sandbox-ai session move: {shown} runs on {there} as {printable(wanted)}, but it could not "
                        f"be stopped on {here}: sandbox-ai hosts run {here} -- session stop {shown}")
                    for line in remote_text(stdout, stderr, 4):
                        out(f"  {line}")
                    if not module("transfer_parts").again_on_source(s, run, source, name, "stop", here, shown):
                        return 1  # (tried again right here when asked - dead-end round 9, slice 2)
                    held["stopped"] = True
                    out(f"sandbox-ai session move: {shown} stopped on {here}")
            out(f"sandbox-ai session {command}: {shown} of {here} runs on {there} as {printable(wanted)}")
            if planned and planned.get("schedules"):
                module("transfer_schedules").carry(
                    s, planned["schedules"], source, target, maps, move, run, out, command, f"on {here}", there, fix,
                    ask=place_ask, workspaces=[item["path"] for item in named or [] if item["role"] == "workspace"])
            if move:
                def delete_there():
                    gone, stdout, stderr = run(source, ["session", "delete", name, "--yes"], timeout=300)
                    return 0 if gone == 0 else (" ".join(remote_text(stdout, stderr, 2)) or f"exit {gone}")
                module("transfer_parts").source_after_move(
                    s, shown, there, delete_source, source_ask, out, delete_there,
                    f"sandbox-ai hosts run {here} -- session delete {shown}", where=f"on {here}",
                    lacking=module("transfer_said").lacking(left, result["same_name"]))
            status = 0
            module("transfer_parts").attach_offered(s, target, wanted, there)
            return 0
    finally:
        for process in started:
            end(process)
        if held["paused"] and not held["stopped"] and not held.get("there"):
            # (held for a move that did not get there: thawed again on its host - it runs on as it was. Only a
            # session its host says is paused: `session resume` of a stopped one would start it.)
            with contextlib.suppress(Exception):  # noqa: BLE001 - never in the way of what is said
                state = module("transfer_folders").session_there(source, name, run)
                done = run(source, ["session", "resume", name], timeout=120) if state == "paused" else None
                thawed = done[0] if done else (1 if state is None else 0)
                # (one a canary paused was paused before this move and stays so: its refusal said it - never a
                # hint at the resume the rule refuses; live round 7, low 2)
                if thawed != 0 and "paused by a canary" not in " ".join(str(part) for part in (done or ())[1:]):
                    out(f"sandbox-ai session {command}: {shown} may still be paused on {here}: sandbox-ai hosts run "
                        f"{here} -- session resume {shown}")
                    if module("transfer_parts").again_on_source(s, run, source, name, "resume", here, shown):
                        out(f"sandbox-ai session {command}: {shown} resumed on {here}")
        progress.finish(status == 0)


def folders_there(s, key, data, host, maps, with_workspace, run, command, there, out, place_ask=None,
                  plan_folders=False, known=True, can_send=True, target=None, replace=False):
    """Where the folders of session KEY go on HOST (transfer_folders.arrange), agreed: (the maps with what was agreed,
    whether its workspace's files go along) - or the exit status, when only the plan was asked for (PLAN_FOLDERS: it
    is printed as JSON), or when it was declined or is not sure without a terminal (said). KNOWN: the host answers
    where folders can lie (an older sandbox-ai does not: the maps as they are)."""
    tf = module("transfer_folders")
    found = None
    if known:
        try:
            # (its start's options as its plan has them - what its project file adds too; nothing is sent for it)
            options = s.transfer_plan(key, send_rules=lambda rules: "-")[1]
            add, with_workspace, found = tf.arrange(s, host, tf.named(s, data, options), maps, with_workspace, run,
                                                    command, there, out, ask=place_ask, plan_only=plan_folders,
                                                    can_send=can_send, again={
                                                        "origin": module("transfer_places").origin_of(key, data),
                                                        "folder": data.get("workspace"),
                                                        "name": str(target or s.display(key, data)),
                                                        "replace": bool(replace)})
        except ValueError as exc:
            for line in str(exc).splitlines():
                out(f"sandbox-ai session {command}: {line}" if not line.startswith(" ") else line)
            return 1
        if add:
            maps = spelled_maps([*add, *maps], data)
    if plan_folders:
        out(json.dumps({"host": host, "home": None, "folders": [], **(found or {}), "known": found is not None},
                       indent=1))
        return 0
    return list(maps), with_workspace


def workspace_left_out(items, command, limit=12):
    return module("transfer_said").workspace_left_out(items, command, limit)  # (transfer_said.py)


def relayed_plan(source, name, run):
    """What the host SOURCE says of its session NAME (`session plan NAME --json` there): {"agent", "options" (its
    start, as a copy starts it), "folders" (the folders it names - transfer_folders.named there; None: an older
    sandbox-ai says none), "homes" (that user's HOME in its spellings)}; None when it does not answer."""
    tf = module("transfer_folders")
    try:
        status, stdout, _ = run(source, ["session", "plan", name, "--json"], timeout=60)
        plan = json.loads(stdout) if status == 0 else None
    except (ValueError, RecursionError, OSError, TypeError):
        plan = None
    if not isinstance(plan, dict):
        return None
    options = plan.get("options")
    start = {"agent": plan["agent"] if isinstance(plan.get("agent"), str) and isinstance(options, list) and all(
        isinstance(value, str) for value in options) else None, "options": options, "folders": None, "homes": [],
        "origin": plan["origin"] if module("transfer_places").an_origin(plan.get("origin")) else None,
        "schedules": module("transfer_schedules").read_rows(plan.get("schedules")), "artex": plan.get("artex") is True,
        # (as an archive's: only a host name and an ADDRESS:PORT - approval_words; None: it names none)
        "approvals": approval_words({"run": {
            "hosts": [word[13:] for word in texts(plan["approvals"]) if word.startswith("--allow-host ")],
            "tcp": [word[12:] for word in texts(plan["approvals"]) if word.startswith("--allow-tcp ")]}})
        if isinstance(plan.get("approvals"), list) else None}
    if not isinstance(plan.get("folders"), list):
        return start
    folders = [{"path": os.path.normpath(item["path"]), "role": "workspace" if item.get("role") == "workspace" else
                "folder", "kind": item.get("kind") if item.get("kind") in ("folder", "file", "missing") else "missing",
                "empty": bool(item.get("empty"))} for item in plan["folders"][:tf.LIMIT]
               if isinstance(item, dict) and tf.a_path(item.get("path"))]
    homes = [path for path in plan.get("homes") or [] if tf.a_path(path)] if isinstance(plan.get("homes"), list) else []
    return {**start, "folders": folders, "homes": homes}


def transfer_args(target, maps, replace, granted, check, expect, progress_mode):
    """The words of `session import -` on the host: the check, or the state."""
    return ["session", "import", "-", "--as", target, "--json", "--yes", *[f"--map={value}" for value in maps],
            *(["--check"] if check else []), *(["--replace"] if replace else []),
            *(["--grant-approvals"] if granted else []), *expect, *(["--progress", progress_mode]
                                                                    if progress_mode else [])]


def transfer_locked(s, key, data, shown, there, target, command, host, maps, move, check, replace, include_secrets,
                    with_workspace, checkpoints, grant, yes, run, run_file, run_stream, ask, out, include_caches,
                    via_file, progress, fix=False, place_ask=None, plan_folders=False, outcome=None,
                    update_hooks=None):
    guard = module("transfer_guard")
    reap_stale(s)
    progress.phase("checking", f"asking {there}")
    # Asked first, before a snapshot is taken: whether the host answers, and takes a session's state - and which
    # options of the import it knows (an older sandbox-ai is called without what it does not know).
    status, stdout, stderr = run(host, ["session", "import", "--help"], timeout=60)
    if status not in (0, 124, 127, 255) and older(stdout, stderr, host, status) and not plan_folders:
        # An older sandbox-ai there: updated there and then (asked once on a terminal, --fix without asking), then
        # asked again - never only the command to type (user rule 2026-12-25).
        said = []
        unreachable(said.append, command, there, status, stdout, stderr)
        try:
            module("transfer_parts").update_there(s, host, "\n".join(said), command, fix, update_hooks)
        except ValueError as exc:
            for line in str(exc).splitlines():
                out(line)
            return 1
        status, stdout, stderr = run(host, ["session", "import", "--help"], timeout=60)
    if status in (124, 127, 255) or status != 0:
        unreachable(out, command, there, status, stdout, stderr)
        return 1
    if "--place" not in (stdout or "") and not plan_folders and not check:
        # A sandbox-ai there that takes a session's state but is older than this one (0.2.86 and before: no place
        # is proposed for a folder that cannot lie at its path, links are not made, a run again makes a second
        # copy): its update is offered first - a yes on a terminal; a no, or no terminal: as it is, and what it
        # leaves out is said. Never by --fix alone: the copy works without it, and an update of another machine's
        # sandbox-ai is not what "make what the start lacks" was said for (the web interface passes --fix).
        with contextlib.suppress(ValueError):
            if module("transfer_parts").update_there(
                    s, host, f"sandbox-ai session {command}: the sandbox-ai on {there} is older than this one: it "
                    "takes a session's state, but proposes no place for its folders and makes no links", command,
                    False, update_hooks):
                status, stdout, stderr = run(host, ["session", "import", "--help"], timeout=60)
                if status != 0:
                    unreachable(out, command, there, status, stdout, stderr)
                    return 1
    knows = lambda option: option in (stdout or "")  # noqa: E731
    if not plan_folders and knows("--place"):
        # A session of that name there already: asked about before anything is sent (replace it, or another name;
        # a sandbox-ai there that knows no --place refuses it itself, as before).
        try:
            target, replace = module("transfer_folders").settle_name(s, host, target, replace, run, command, there,
                                                                     out, ask=place_ask)
        except ValueError as exc:
            out(f"sandbox-ai session {command}: {exc}")
            return 1
    # Where its folders go there, before anything is checked, paused or sent: one that cannot lie at its path there
    # gets a place below that user's HOME (asked once; user report 2026-12-25: "cannot be made here ... --map").
    arranged = folders_there(s, key, data, host, maps, with_workspace, run, command, there, out, place_ask,
                             plan_folders, knows("--place"), target=target, replace=replace)
    if isinstance(arranged, int):
        return arranged
    maps, with_workspace = arranged
    # Its start plan as the host gets it: a --rules file of this machine (a Board start's) and the project's own
    # ruleset are sent there first (`rules receive`, kept there by their digest) - the archive names their path there,
    # as the config-only copy does (class review round 2, R2A-1). Its dry run there reads them: a check needs them too.
    sent_rules = []

    def send_rules(rules):
        sent_rules.append(s.receive_rules(host, rules, run, out))
        return sent_rules[-1]
    plan = start_plan(s, key, send_rules)
    for problem in plan["problems"]:
        out(f"sandbox-ai session {command}: {problem}")
    if plan["problems"]:
        return 1
    # The secrets its options name that the host keeps none of: said with what brings each one, before anything is
    # checked, paused or sent (R2A-3; the config-only copy's lines).
    # (a locked store there is opened first - a secret brought there goes into it -, not found out by the start
    # after everything was sent)
    if not module("transfer_parts").store_open(s, host, plan["options"], run, out, command, move=move):
        return 1
    lacking = s.secrets_lacking(host, plan["options"], run)
    if lacking and not s.secrets_there(out, command, host, lacking, move, fix):
        return 1
    # Its kits (--kit NAME) go along, before the check there looks for them (transfer_parts.py).
    module("transfer_parts").send_kits(s.hosts().LOCAL, host, plan["options"], run, out, command, printable,
                                       offer=s.hosts().update_offered, older=s.hosts().too_old_there)
    along = module("transfer_mcp").carry(s, key, host, maps, run, out, command, move, fix, check=check)  # (servers)
    if along is None:
        return 1
    plan["options"] = along.options(plan["options"])
    unpack_packed_home(s, key, lambda line: out(f"sandbox-ai session {command}: {line}"))
    found = si().locate(key)
    counted = si().estimate(found, include_caches, found.get("workspace") if with_workspace else None)
    total = counted["bytes"] + counted["workspace_bytes"]
    expect = (["--expect-bytes", str(total), "--expect-workspace-bytes", str(counted["workspace_bytes"])]
              if knows("--expect-bytes") else [])
    progress_mode = "json" if knows("--progress") else None
    # The check: a small archive of the configuration, sent as the real one will be - checked there with the sizes
    # that are coming (the room on its disks, the folders, the name, the launcher's dry run). Bounded, and it holds
    # nothing still: the session is not paused, no byte of its HOME is read.
    offered = []

    def light(stream):
        result = export_state(s, key, None, include_secrets, with_workspace, checkpoints, include_caches=include_caches,
                              light=True, stream=stream, plan=plan)
        offered[:] = approval_words((result.get("parts") or {}).get("approvals") or {})
        light_result.update(result)
    light_result = {}
    status, stdout, stderr = run_stream(host, transfer_args(target, maps, replace, False, True, expect, None), light,
                                        timeout=CHECK_SECONDS, idle=CHECK_SECONDS)
    if status in (124, 127, 255) or status != 0 and older(stdout, stderr, host, status):
        unreachable(out, command, there, status, stdout, stderr)
        return 1
    if status != 0 and s.lacking_there(out, command, host, [plan["agent"], "--no-config", *s.map_options(
            plan["options"], s.parse_maps([value for value in maps if "=" in value]))], run, fix):
        # (what its start lacked on the host was made there: the check once more, as it was)
        status, stdout, stderr = run_stream(host, transfer_args(target, maps, replace, False, True, expect, None),
                                            light, timeout=CHECK_SECONDS, idle=CHECK_SECONDS)
    if status != 0 and module("transfer_parts").newer_refused(" ".join(remote_text(stdout, stderr, 40))):
        # (a sandbox-ai there that does not know what the archive carries - a canary's mark, the project's MCP servers
        # or ruleset -: its update offered, then the check again; C2)
        try:
            module("transfer_parts").update_there(s, host, module("transfer_parts").newer_message(
                command, shown, there, module("transfer_canary").too_old(" ".join(remote_text(stdout, stderr, 40)))),
                command, fix, update_hooks)
        except ValueError as exc:
            for line in str(exc).splitlines():
                out(line)
            return 1
        status, stdout, stderr = run_stream(host, transfer_args(target, maps, replace, False, True, expect, None),
                                            light, timeout=CHECK_SECONDS, idle=CHECK_SECONDS)
    if status != 0:
        # (an MCP server's own definition there mounts a folder that is not there: that folder given there - asked
        # once, --fix without asking - then the check once more; r8 C8-11)
        try:
            given = module("transfer_parts").mcp_folder_given(s, host, there, command,
                                                               remote_text(stdout, stderr, 40), run, fix)
        except ValueError as exc:
            refused(out, command, shown, there, stdout, stderr, advice=False)
            for line in str(exc).splitlines():
                out(line)
            return 1
        if given:
            status, stdout, stderr = run_stream(host, transfer_args(target, maps, replace, False, True, expect, None),
                                                light, timeout=CHECK_SECONDS, idle=CHECK_SECONDS)
    if status != 0:
        refused(out, command, shown, there, stdout, stderr)
        return 1
    checked = answered(stdout)
    said = set()
    for item in checked["asked"] + checked["warnings"]:
        said.add(item)
        out(f"sandbox-ai session {command}: warning: {printable(item)}")
    granted = confirm_approvals(offered, grant, yes, ask) if not check else False
    leftover = regenerable_lines(counted["regenerable"], "not copied")
    out(f"sandbox-ai session {command}: the state of {shown}: about {counted['files'] + counted['workspace_files']} "
        f"files ({human(total)})" + (f"; logins and keys are left out unless --include-secrets"
                                     if not include_secrets else ""))
    for line in leftover:
        out(f"sandbox-ai session {command}: {line}")
    if counted["largest"]:
        out(f"sandbox-ai session {command}: most of it: "
            + ", ".join(f"~/{printable(name)} {human(size)}" for name, size in counted["largest"]))
    released = released_from(light_result.get("parts") or {})
    if released and not check:
        # (the resume below has no terminal to ask on: they stay kept there, and the next resume asks)
        out(f"sandbox-ai session {command}: {len(released)} item{'s' if len(released) != 1 else ''} its run released "
            f"for the run (not saved) go along: its next resume there asks (sandbox-ai hosts run {there} -- "
            f"resume {printable(target)}, --again releases them for that run)")
    if offered and not granted:
        out(f"sandbox-ai session {command}: network approvals not granted there (--grant-approvals, asked): "
            f"{' '.join(offered)}")
    schedules = module("transfer_schedules")
    timed = schedules.of_workspace(data.get("workspace"))
    if check:
        for line in schedules.planned_lines(timed, command, there):
            out(line)
        out(f"sandbox-ai session {command}: {shown} can start on {there} with its state (checked, nothing kept "
            + ("there but its ruleset)" if sent_rules else "there)"))
        return 0
    held, moved, ran_there, folder, sent_state, phases = {}, False, False, None, {}, (
        [] if progress_mode and not via_file else ["importing"])
    finishing = module("transfer_finish")
    before = (finishing.session_there(s, host, target, run) or {}).get("id") if replace else None  # (C7)
    try:
        if via_file:
            folder = transfer_dir(s)
            short = guard.room([(folder, total)], RESERVE)
            if short:
                raise guard.NoSpace("; ".join(short) + ": this machine has no room for the archive (up to the size of "
                                    "the state; gzip makes it smaller): without --via-file the state is streamed and "
                                    "kept nowhere here")
            progress.phase("packing", "writing the state into an archive", bytes_total=total,
                           files_total=counted["files"] + counted["workspace_files"])
            archive = folder / "state.tar.gz"
            sent_state.update(export_state(
                s, key, str(archive), include_secrets, with_workspace, checkpoints, keep_paused=move,
                held=held, include_caches=include_caches, progress=progress, plan=plan,
                on_paused=lambda: guard.claim(folder, {"thaw": key})) or {})
            progress.phase("transferring", "sending the archive", bytes_total=archive.stat().st_size)
            status, stdout, stderr = run_file(host, transfer_args(target, maps, replace, granted, False, expect,
                                                                  progress_mode), str(archive),
                                              timeout=TRANSFER_SECONDS)
        else:
            progress.phase("transferring", "packing the state and sending it", bytes_total=total,
                           files_total=counted["files"] + counted["workspace_files"])
            folder = transfer_dir(s)  # (holds only the marker that gives the pause back; no archive is written)

            def stream_state(stream):
                sent_state.update(export_state(
                    s, key, None, include_secrets, with_workspace, checkpoints, keep_paused=move, held=held,
                    include_caches=include_caches, progress=progress, stream=stream, plan=plan,
                    on_paused=lambda: guard.claim(folder, {"thaw": key})) or {})

            def heard(event):
                phases.append(event.get("phase"))  # (the host read all of it once it imports: C7)
                if event.get("phase") == "importing":
                    progress.forward(event)
            status, stdout, stderr = run_stream(host, transfer_args(target, maps, replace, granted, False, expect,
                                                                    progress_mode), stream_state,
                                                timeout=TRANSFER_SECONDS, idle=STREAM_IDLE, on_event=heard)
        # (the connection ended on the way: the host asked whether it kept it - complete, or nothing; C7)
        kept = finishing.kept_after_drop(s, host, target, run, before, "importing" in phases) if status in (
            124, 255) else None
        for line in finishing.dropped_lines(s, command, there, target, kept, status) if status in (124, 255) else ():
            out(line)
        status, stdout = (0, '{"links": {}}') if kept else (status, stdout)  # (its answer went with the connection)
        if status in (124, 127, 255) or status != 0 and older(stdout, stderr, host, status):
            if status == 127 or status not in (124, 255):
                unreachable(out, command, there, status, stdout, stderr)
            return 1
        if status != 0:
            refused(out, command, shown, there, stdout, stderr)
            return 1
        result = answered(stdout)
        for item in result["asked"] + result["warnings"]:
            if item not in said:
                out(f"sandbox-ai session {command}: warning: {printable(item)}")
        for item in result["not_carried"]:  # (answers of its run that are no network approval: asked again there)
            out(f"sandbox-ai session {command}: not carried along: {printable(item)[:300]}")
        for line in workspace_left_out([f"{item.get('path')}: {item.get('why')}" for item in
                                        sent_state.get("left_out") or [] if isinstance(item, dict)], command):
            out(line)
        for line in module("transfer_said").home_left_out(sent_state.get("left_out"), command):
            out(line)
        for line in links_unmade(sent_state, stdout, there, command):
            out(line)
        if outcome is not None:
            outcome["lacking"] = module("transfer_said").lacking(sent_state.get("left_out"), result["same_name"])
        if progress.name != "importing":
            progress.phase("importing", "checked and kept there")
        if module("transfer_canary").not_started(s, key, out, command, shown, there, printable(target),
                                                 f"hosts run {there} -- ", move):
            return 0  # (a canary's mark came with it: never started by the copy - gated there)
        # (ARTEX's data, its findings, into its own volume there before its first start: artex_carry.py, R3-9)
        artex_went = module("artex_carry").to_host(s, key, host, target, run_stream, out, command, fix, update_hooks)
        progress.phase("starting", f"starting it on {there}")
        finishing = module("transfer_finish")
        words = finishing.finish_words(s, s.display(key, data), host, target, move)
        for first in (True, False):  # (a start that failed: offered again right here, else how to finish it - C6)
            try:
                status, stdout, stderr = module("transfer_parts").start_there(s.hosts(), host, target, run, there,
                                                                              printable)
            except guard.Interrupted:
                # Ended while it started there: it is kept there, stopped or half started - said, with how to go on.
                out(f"sandbox-ai session {command}: {shown} was imported on {there} as {printable(target)}; its "
                    f"start there was ended: look at it with sandbox-ai hosts run {there} -- list --all; start it "
                    f"there with: {s.launcher().FIXES.command_text(words)}"
                    + (f"; {shown} stays here as it was" if move else ""))
                raise
            if status == 0 or not finishing.start_failed(s, out, command, shown, there, target, words, [
                    module("transfer_parts").for_here(line, there) for line in remote_text(stdout, stderr)],
                    status, first, move):
                break
        if status != 0:
            return status or 1
        ran_there = True  # (never thawed here by the clean-up once it runs there - R3-5)
        out(f"sandbox-ai session {command}: {shown} runs on {there} as {printable(target)}, its conversation "
            f"continued (attach: sandbox-ai hosts run {there} -- session attach {printable(target)})")
        if outcome is not None:
            outcome["started"] = target  # (its attach offered once the move is done: transfer)
        for line in s.artex_left_behind(key, target, host, move) if not artex_went else []:
            out(f"sandbox-ai session {command}: warning: {line}")
        # (the schedules of its workspace: added there, paused here by a move - transfer_schedules.py)
        schedules.carry(s, timed, s.hosts().LOCAL, host, maps, move, run, out, command, "here", there, fix,
                        ask=place_ask, workspaces=[data.get("workspace"), here_path(data.get("workspace"))])
        progress.phase("cleaning", "taking the pause away and removing what was made")
        if move:
            moved = True
            try:
                s.stop(key) if held.get("state") in ("running", "paused", "orphaned") else None
            except (ValueError, OSError) as exc:  # (it runs there: one command stops it here - R2)
                out(f"sandbox-ai session move: {shown} runs on {there} as {printable(target)}, but it could not be "
                    f"stopped here ({printable(exc)[:300]}): {s.launcher().FIXES.command_text(words)}")
                return 1
            if outcome is None:
                out(f"sandbox-ai session {command}: {shown} stopped here; its HOME stays until: sandbox-ai session "
                    f"delete {shown}")
            else:
                outcome["moved"] = True  # (said by the caller, which deletes it here or says how)
        return 0
    finally:
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)
        if move and held.get("paused") and not moved and not ran_there:
            thaw(s, key)




# --- the command line ----------------------------------------------------------------------------------------------

def add_progress_option(sub):
    sub.add_argument("--progress", choices=progress_modes(), default=None, metavar="MODE",
                     help="say the phase and the bytes and files done on standard error: none, text (a line now and "
                          "then; the default on a terminal) or json (one object a line: {\"event\": \"progress\", "
                          "\"phase\": ..., \"bytes_done\": ..., \"bytes_total\": ...}; for scripts and the app)")


def progress_modes():
    return module("transfer_progress").MODES


def progress_of(a, steps=None, stream=None):
    """The Progress of the command line A (--progress; none away from a terminal)."""
    tp = module("transfer_progress")
    mode = getattr(a, "progress", None) or tp.default_mode(stream)
    return tp.Progress(mode, stream, steps)


def add_state_options(sub, export=False):
    sub.add_argument("--with-workspace", action="store_true",
                     help="take the workspace's files along too (default: the workspace is mapped: the folder of that "
                          "path there, or where --map says)")
    sub.add_argument("--no-checkpoints", action="store_true", help="leave the workspace's checkpoints out")
    sub.add_argument("--include-caches", action="store_true",
                     help="take along what the tools fetch or build again - download caches of pip, uv, npm, cargo, Go "
                          "..., node_modules, __pycache__ (the bulk of a big HOME; left out by default, listed "
                          "with its size; models and toolchains go along anyway)")
    add_progress_option(sub)
    if not export:
        sub.add_argument("--include-secrets", action="store_true",
                         help="take logins, keys and files with a placeholder of a secret along (asked first; whoever "
                              "has them can log in as you)")
        sub.add_argument("--grant-approvals", action="store_true",
                         help="grant its network approvals again at the other end, as options of that session (shown "
                              "and asked first)")
        sub.add_argument("--yes", action="store_true", help="confirm what is asked without asking (for scripts)")


def add_parsers(commands):
    """The subcommands import and duplicate of `sandbox-ai session` (the state options of copy, move and export are
    added where those are defined)."""
    imported = commands.add_parser(
        "import", help="A session's archive (session export) as a kept session here, to resume",
        description="Take a session's archive (sandbox-ai session export) as a stopped session of this machine that "
                    "sandbox-ai resume continues - its configuration, HOME, the agent's session files, memory, "
                    "checkpoints (and its workspace's files, if it holds them). The archive is untrusted: every member "
                    "is checked (only folders and regular files below its folder, sizes, the manifest's checksums), "
                    "its configuration too (the launcher's dry run first). Options that give the sandbox secrets or "
                    "folders of this machine are asked first; its network approvals are granted again only with "
                    "--grant-approvals (asked).")
    imported.add_argument("file", metavar="FILE", help="the archive (a .tar.gz of session export), or - for the "
                                                       "standard input")
    imported.add_argument("--as", dest="new_name", metavar="NAME", help="its name here (default: its name there)")
    imported.add_argument("--map", action="append", default=[], metavar="LOCAL=REMOTE",
                          help="a folder of the machine it was exported on (LOCAL) and where it lies here (REMOTE); "
                               "repeatable")
    imported.add_argument("--no-workspace", action="store_true",
                          help="leave the workspace's files of the archive out: it starts on the folder that is here")
    imported.add_argument("--check", action="store_true", help="only check it (the launcher's dry run): nothing is "
                                                               "kept")
    imported.add_argument("--replace", action="store_true",
                          help="a stopped session of that name here is deleted first (its HOME too)")
    imported.add_argument("--grant-approvals", action="store_true",
                          help="grant its network approvals again, as options of this session (shown and asked first)")
    imported.add_argument("--yes", action="store_true", help="confirm what is asked without asking (for scripts)")
    imported.add_argument("--checked", metavar="SHA256",
                          help="import only the archive an earlier --check looked at: the manifest_sha256 its --json "
                               "said (an archive that changed since is refused; what goes with --yes after a check)")
    imported.add_argument("--json", action="store_true", help="what was checked and kept, as JSON")
    imported.add_argument("--place", action="store_true",
                          help="only answer where folders can lie here (what a copy or move from another machine asks "
                               "before it sends anything): FILE is -, the request is JSON on standard input "
                               "({\"folders\": [{\"path\": PATH}], \"homes\": [the other user's HOME]}), the answer "
                               "JSON - each folder as it is here, and a free place for it below your HOME; "
                               "\"make\": [FOLDER] makes the folders that were agreed. Nothing is imported")
    add_progress_option(imported)
    imported.add_argument("--expect-bytes", type=int, default=None, metavar="N",
                          help="the bytes of state the archive will hold (its sender counted them): the room for them "
                               "is measured first, before anything is read")
    imported.add_argument("--expect-workspace-bytes", type=int, default=None, metavar="N",
                          help="of them, the bytes of its workspace's files: their place is checked as if they were in "
                               "the archive (a check sends only a small archive)")
    duplicated = commands.add_parser(
        "duplicate", help="A second session here from a session's state (its own HOME and name)",
        description="Make a second session of this machine from the state of NAME: its configuration, a copy of its "
                    "HOME with the agent's session files (the copy continues the same conversation), its memory and "
                    "checkpoints. Both can run. The workspace is shared, or copied with --with-workspace (beside it "
                    "as WORKSPACE-NEW, unless --map says where), or another existing folder with --map "
                    "WORKSPACE=FOLDER alone (nothing is copied). A running session is paused for the moment of "
                    "the snapshot. Not started: sandbox-ai resume NEW.")
    duplicated.add_argument("name", help="a session (sandbox-ai list)")
    duplicated.add_argument("new", metavar="NEW", help="the new session's name")
    duplicated.add_argument("--folder", metavar="DIR",
                            help="where the new session works: with --with-workspace the folder the copy goes to "
                                 "(made if it is not there), without it another folder (made if it is not there; "
                                 "nothing is copied); the same as --map WORKSPACE=FOLDER")
    duplicated.add_argument("--map", action="append", default=[], metavar="LOCAL=REMOTE",
                            help="where the new session works: with --with-workspace the folder the copy goes to, without "
                                 "it another existing folder (nothing is copied): WORKSPACE=FOLDER")
    add_state_options(duplicated)
    duplicated.add_argument("--json", action="store_true", help="what was made, as JSON")


def run_import(s, a, out=print, ask=None, argv=None):
    if a.place:
        if a.file != "-":
            raise ValueError("--place takes its request on standard input: session import - --place")
        return module("transfer_folders").run_place(out, ours_for=lambda again: place_ours(s, again))
    source = sys.stdin.buffer if a.file == "-" else os.path.abspath(os.path.expanduser(a.file))
    if source is not sys.stdin.buffer and not os.path.isfile(source):
        raise ValueError(f"no archive {printable(a.file)}")
    expect = {"bytes": a.expect_bytes or 0, "workspace_bytes": a.expect_workspace_bytes or 0}
    if a.checked is not None and not re.fullmatch(r"[0-9a-f]{64}", a.checked):
        raise ValueError("--checked takes the manifest_sha256 of a check (64 hexadecimal digits)")
    progress = progress_of(a)
    try:
        # (ended by SIGTERM or SIGHUP - a timeout of the app, a closed terminal -: through its clean-up, as a copy is)
        with module("transfer_guard").terminable():
            result = module("transfer_parts").import_asked(a, s.SESSION_NAME, lambda name, maps, replace: import_archive(
                s, source, name, maps, check=a.check, replace=replace, grant=a.grant_approvals, yes=a.yes,
                no_workspace=a.no_workspace, ask=ask, out=out, progress=progress,
                expect=expect if a.expect_bytes or a.expect_workspace_bytes else None, checked=a.checked))
    except BaseException as exc:
        progress.finish(False)
        again = module("transfer_parts").newer_offered(s, exc, a, argv)  # (dead-end round 9, slice 2)
        if again is None:
            raise
        return again
    progress.finish(True)
    if a.json:
        out(json.dumps(result, indent=2))
    else:
        for line in import_lines(result):
            out(line)
        module("transfer_parts").continued(s, result)  # (asked: dead-end round 9, slice 2)
    return 0


def run_duplicate(s, a, out=print, ask=None):
    progress = progress_of(a)
    try:
        result = duplicate(s, a.name, a.new, a.map, a.with_workspace, a.include_secrets, not a.no_checkpoints,
                           a.grant_approvals, a.yes, ask=ask, out=out, include_caches=a.include_caches,
                           progress=progress, folder=a.folder)
    except BaseException:
        progress.finish(False)
        raise
    progress.finish(True)
    if result.get("workspace_choice") == "shared":
        print(shared_words(a.name, result.get("workspace"), "duplicate"), file=sys.stderr)
    if a.json:
        out(json.dumps(result, indent=2))
    else:
        for line in import_lines(result):
            out(line)
        for note in result.get("notes") or []:  # (the project file of a clone in another folder: own_project_file)
            out(f"sandbox-ai session duplicate: {note}")
        module("transfer_parts").continued(s, result)  # (asked: dead-end round 9, slice 2)
    return 0


def run_export(s, a, out=print, ask=None):
    """`session export` (session_inspect's parser): with the state's parts, a running session paused for it."""
    include = getattr(a, "include_secrets", False)
    if include:
        si().confirm_secrets(a, ask)
    if getattr(a, "hold", False) and (a.out != "-" or not si().local_host(a.host)):
        raise ValueError("--hold goes with OUT - (the archive on standard output, for a relayed move)")
    if si().local_host(a.host):
        reap_stale(s)  # (what an export that died left here: its staging folder, the session it had paused)
    if not si().local_host(a.host):
        if not a.out.startswith("/"):
            raise ValueError("with --host OUT is a path of that host: give it in full (/...)")
        result = si().remote(a.host, ["export", a.name, *(["--include-secrets", "--yes"] if include else []),
                                      *(["--with-workspace"] if a.with_workspace else []),
                                      *(["--no-checkpoints"] if a.no_checkpoints else []),
                                      *(["--include-caches"] if a.include_caches else []), "--", a.out], timeout=3600)
    elif a.out == "-":
        # The archive on standard output (a pipe to `session import -` elsewhere: session copy HOST:NAME relays it);
        # what it says of it goes to standard error, never into the archive.
        if sys.stdout.isatty():
            raise ValueError("OUT - writes the archive to standard output: pipe it (| sandbox-ai session import -)")
        hold = bool(getattr(a, "hold", False))
        with module("transfer_guard").terminable():
            result = export_state(s, a.name, None, include, a.with_workspace, not a.no_checkpoints,
                                  include_caches=a.include_caches, stream=sys.stdout.buffer, keep_paused=hold,
                                  hold=hold)
        try:
            sys.stdout.buffer.flush()
        except BaseException:
            if result.get("held"):
                thaw(s, si().locate(a.name)["id"])
            raise
        result.setdefault("path", "standard output")
        for line in ([json.dumps(result)] if a.json else si().answer_lines(a.host, "export", export_lines, result)):
            print(line, file=sys.stderr)
        return 0
    else:
        progress = progress_of(a)
        try:
            # (ended by SIGTERM or SIGHUP: the session it paused is thawed, the partial archive removed)
            with module("transfer_guard").terminable():
                result = export_state(s, a.name, a.out, include, a.with_workspace, not a.no_checkpoints,
                                      include_caches=a.include_caches, progress=progress)
        except BaseException:
            progress.finish(False)
            raise
        progress.finish(True)
    if a.json:
        out(json.dumps(result, indent=2))
    else:
        for line in si().answer_lines(a.host, "export", export_lines, result):
            out(line)
    return 0
