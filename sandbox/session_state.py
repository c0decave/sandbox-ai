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
# Options a session's saved configuration never holds (the launcher adds them at every start: its HOME, sockets,
# pod, name; or they are commands, not configuration): an archive that names one is refused.
NEVER_SAVED = ("--state-dir", "--start-id", "--tmux-socket-dir", "--pod-name", "--mcp-socket-dir", "--helper-of",
               "--mcp-approvals-dir", "--session", "--name", "--project-name", "--keep", "--no-keep", "--dry-run",
               "--probe", "--version", "--help", "--config")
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

def start_plan(s, key):
    """{"agent", "options", "agent_args", "cwd", "problems"} the session KEY starts with elsewhere (sessions.py's
    transfer_plan: its saved options with its trusted project file's merged in; --no-config at the other end)."""
    agent, options, agent_args, problems = s.transfer_plan(key)
    data = s.load(key)
    return {"agent": agent, "options": options, "agent_args": agent_args, "cwd": data.get("cwd"),
            "workspace": data.get("workspace"), "project": data.get("project"),
            "problems": [str(p) for p in problems]}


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
        exporter.add_tree(fd, f"{prefix}/workspace", "")
    finally:
        os.close(fd)
    return {"host": workspace, "files": exporter.files - files, "bytes": exporter.bytes - before}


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
    except Exception:  # noqa: BLE001
        record = None
    if not record:
        return result
    given = net.given(record)
    hosts, tcp = set(given["hosts"]), set(given["tcp"])
    try:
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
    except Exception:  # noqa: BLE001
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


def parts_for(s, key, with_workspace=False, checkpoints=True, memory=True):
    """EXTRA of session_inspect.export: the session's start plan, memory, checkpoints, workspace, approvals and what
    its runs released for the run (MEMORY False, no checkpoints and no workspace: a check's light archive)."""
    def extra(exporter, prefix, found):
        parts = {"start": start_plan(s, key), "approvals": collect_approvals(found),
                 "released": collect_released(key, found)}
        parts["memory"] = add_memory(exporter, prefix, found) if memory else None
        parts["checkpoints"] = add_checkpoints(exporter, prefix, found) if checkpoints else None
        parts["workspace"] = add_workspace(exporter, prefix, found) if with_workspace else None
        return parts
    return extra


@contextlib.contextmanager
def snapshot(s, key, keep_paused=False, on_paused=None):
    """The session KEY held still for a snapshot: a running one paused (frozen) and thawed again at the end - unless
    KEEP_PAUSED (a move: it stays paused until it runs at the other end). Yields {"state", "paused"}. ON_PAUSED(): it
    was paused just now (the staging folder says so: a process that dies before the thaw leaves a marker that gives
    it back)."""
    data = s.load(key)
    state = s.status(key, data)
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
def pause_marker(s, key):
    """ON_PAUSED of a snapshot that is no copy or move (an export, a duplicate): a staging folder that says this
    process paused the session KEY, made when it is paused and removed at the end - what a killed process leaves of it
    gives the pause back at the next transfer or import (reap_stale), as a move's marker does."""
    made = []

    def paused():
        made.append(transfer_dir(s))
        module("transfer_guard").claim(made[-1], {"thaw": key})
    try:
        yield paused
    finally:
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


def export_state(s, name, out, include_secrets=False, with_workspace=False, checkpoints=True, keep_paused=False,
                 held=None, include_caches=False, progress=None, light=False, stream=None, on_paused=None):
    """`sandbox-ai session export`: the archive of the start NAME with its state (session_inspect.export with
    parts_for), a running session paused for the moment (snapshot). HELD: a dict that gets the snapshot's state.
    INCLUDE_CACHES: what a tool fetches or builds again (state_classes: caches, downloads) goes along too (else it is
    left out, listed with its size). STREAM: the archive is written to that binary stream (a pipe to another machine)
    instead of the file OUT. LIGHT: a check's archive - the start plan, approvals and released items only, no HOME,
    memory, checkpoints or workspace (and no pause). PROGRESS: transfer_progress.Progress."""
    found = si().locate(name)
    key = found["id"]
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
    marker = (pause_marker(s, key) if on_paused is None and in_sessions and not light
              else contextlib.nullcontext(on_paused))
    with marker as paused, (snapshot(s, key, keep_paused, paused) if in_sessions and not light
                            else contextlib.nullcontext({"state": found["state"]})) as state:
        if held is not None:
            held.update(state)
        extra = (parts_for(s, key, with_workspace and not light, checkpoints and not light, memory=not light)
                 if in_sessions else None)
        if stream is not None:
            result = si().export_stream(name, stream, include_secrets, extra, include_caches, progress, light)
        else:
            result = si().export(name, out, include_secrets, extra, include_caches, progress, light)
    if progress is not None:
        progress.flush()
    result["snapshot"] = state.get("state")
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


def open_dirs(root_fd, parts, created):
    """The descriptor of ROOT_FD/PARTS, each folder made (0700) where missing: only folders this import made (CREATED:
    their paths) are entered, so nothing there is a link."""
    fd = os.dup(root_fd)
    path = ()
    try:
        for part in parts:
            path += (part,)
            if path not in created:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    raise ImportRefused(f"{printable('/'.join(path))} is in the archive twice") from None
                created.add(path)
            inner = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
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
    root_fd = os.open(staging, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    checked_at = 0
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
                if member.isdir():
                    os.close(open_dirs(root_fd, parts, created))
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
                    if free_bytes(staging) < member.size + RESERVE:
                        raise ImportRefused(f"the disk of {printable(staging)} is too full to take it (keeps "
                                            f"{human(RESERVE)} free)")
                key = tuple(parts)
                if key in staged or key in created:
                    raise ImportRefused(f"{printable(member.name)[:200]} is in the archive twice")
                folder = open_dirs(root_fd, parts[:-1], created)
                try:
                    mode = 0o700 if member.mode & 0o100 else 0o600  # (only the owner's bits: no setuid, setgid)
                    fd = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, mode,
                                 dir_fd=folder)
                finally:
                    os.close(folder)
                digest, left = hashlib.sha256(), member.size
                try:
                    source = tar.extractfile(member)
                    while left > 0:
                        chunk = source.read(min(CHUNK, left))
                        if not chunk:
                            raise ImportRefused(f"{printable(member.name)[:200]} ends early: the archive is damaged")
                        digest.update(chunk)
                        view = memoryview(chunk)
                        while view:
                            view = view[os.write(fd, view):]
                        left -= len(chunk)
                        if progress is not None:
                            progress.advance(total - member.size + (member.size - left), done_files)
                    if member.mtime and 0 < member.mtime < 2 ** 33:
                        os.utime(fd, (member.mtime, member.mtime))  # (the agent's newest conversation is the newest)
                except (tarfile.TarError, EOFError, zlib.error) as exc:
                    raise ImportRefused(f"the archive is damaged ({printable(exc)[:200]})") from None
                finally:
                    os.close(fd)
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
    return check_manifest(staging, prefix, staged), Path(staging) / prefix


def check_manifest(staging, prefix, staged):
    """The manifest of the staged archive, checked against STAGED ({parts: [size, sha256]}): every file in it, of its
    size and checksum, and nothing else."""
    path = Path(staging) / prefix / si().MANIFEST
    if (prefix, si().MANIFEST) not in staged:
        raise ImportRefused("the archive has no manifest.json: it was not made by `sandbox-ai session export` of "
                            "0.1.193 or later (export it again there)")
    if path.stat().st_size > MANIFEST_LIMIT:
        raise ImportRefused("its manifest.json is too large")
    # What lists the archive's files is as large as their names and checksums, and what the session starts with: a
    # manifest far beyond that is no export's - and is never parsed (a quarter of a megabyte of gzip is 256 MiB of
    # "{}," here, and gigabytes of memory once it is read).
    room = MANIFEST_PARTS + sum(len(json.dumps("/".join(key))) + MANIFEST_ENTRY for key in staged)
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
    if version > ARCHIVE_VERSION:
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
    files = {key: value for key, value in staged.items() if key != (prefix, si().MANIFEST)}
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
    for path in dict.fromkeys(os.path.normpath(p) for p in named):
        if s.mapped(path, maps) != path:
            continue  # (you said where it lies here)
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
    workspace_existed = False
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
            raise ValueError(f"there is a session {printable(name)} here already: choose another name (--as NAME) or "
                             "replace it (--replace: it is deleted first, its HOME too)")
        if existing is not None and s.status(existing, s.load(existing)) != "stopped":
            raise ValueError(f"the session {printable(name)} here runs: stop it first (sandbox-ai stop "
                             f"{printable(name)}), or choose another name (--as NAME)")
        parts = manifest.get("parts") or {}
        workspace_here = here_path(mapped_path(s, workspace, maps))
        cwd_here = mapped_path(s, cwd, maps)
        options_here = ["--no-config", *[v for v in s.map_options(options, maps) if v != "--no-config"]]
        with_files = isinstance(parts.get("workspace"), dict) and (top / "workspace").is_dir() and not no_workspace
        if with_files and not isinstance(workspace_here, str):
            raise ImportRefused("the archive holds a workspace's files but names no workspace to put them in")
        will_have_files = bool(with_files or (expect.get("workspace_bytes") and not no_workspace))
        warnings = [f"cannot go along: {printable(p)}" for p in texts((parts.get("start") or {}).get("problems"), 50)]
        made_for, here = manifest.get("machine"), si().processor()
        if isinstance(made_for, str) and made_for and here and made_for != here:
            # (the agent's own installs - uv's Pythons, ~/.cargo/bin, node's binaries - are programs of that processor)
            warnings.append(f"its HOME was made on a machine of another processor ({printable(made_for)[:20]}, this "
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
                raise ValueError(files_there(workspace_here, workspace))
            short = guard.room([(workspace_here, int(expect.get("workspace_bytes")
                                                     or (parts.get("workspace") or {}).get("bytes") or 0))],
                               RESERVE) if guard.device(workspace_here) != guard.device(staging) else []
            if short:
                raise guard.NoSpace("; ".join(short) + ": its workspace's files do not fit there")
        for folder in dict.fromkeys(p for p in (cwd_here, workspace_here) if isinstance(p, str)):
            if not will_have_files or folder != workspace_here:
                problem = place_problem(folder, workspace, create=False) if os.path.lexists(folder) else None
                if problem:
                    raise problem
        approvals = parts.get("approvals") if isinstance(parts.get("approvals"), dict) else {}
        offered = approval_words(approvals)
        granted = []
        asked = asked_options(s, options, maps, workspace, cwd, will_have_files)
        result = {"name": name, "agent": agent, "options": options_here, "agent_args": agent_args, "cwd": cwd_here,
                  "workspace": workspace_here, "from": {"name": manifest.get("name"), "sandbox_ai":
                                                        manifest.get("sandbox_ai"), "created": manifest.get("created")},
                  "include_secrets": bool(manifest.get("include_secrets")), "approvals": offered,
                  "not_carried": [printable(t) for t in texts(approvals.get("not_carried"), 50)], "granted": [],
                  "asked": asked, "warnings": warnings, "checked": False, "imported": False,
                  "workspace_files": bool(with_files), "replaces": existing is not None,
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
        if with_files and not check:
            stage = "placing the workspace's files"
            made_workspace, workspace_existed = workspace_here, os.path.lexists(workspace_here)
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
        if not cwd_here or not os.path.isdir(cwd_here):
            cwd_here = workspace_here
        if not cwd_here or not os.path.isdir(cwd_here):
            if not (check and will_have_files):
                raise ValueError(f"its workspace {printable(workspace_here)} is not on this machine: say where it lies "
                                 "here (--map LOCAL=REMOTE), or take its files along (export --with-workspace)")
        result["cwd"] = cwd_here
        data = {"agent": agent, "options": options_here, "agent_args": agent_args, "backend": None,
                "podman_url": None, "cwd": cwd_here, "created": s.now(), "volume_id": s.volume_id(),
                "workspace": workspace_here,
                "ready": True, "name": name, "project": project_label(parts), "keep": True, "mode": "tmux",
                "imported": {"from": printable(manifest.get("name"))[:80], "at": s.now(),
                             "sandbox_ai": printable(manifest.get("sandbox_ai"))[:40]}}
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
                s.delete(existing, yes=True)
            if scope:
                data["memory_scope"] = scope
            s.save(key, data)
            # What its last run released for the run: kept with the session (its own folder), so that the next resume
            # here asks about it as it would have there. Never at a check (that returned above).
            module("keep").write_released(key, result["released"])
        made_key = None  # kept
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
        if made_key is not None:
            shutil.rmtree(s.session_dir(made_key), ignore_errors=True)
            if made_memory is not None:
                shutil.rmtree(made_memory, ignore_errors=True)
            if made_workspace is not None:
                clear_made(made_workspace, workspace_existed)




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
    for item in result.get("warnings") or []:
        lines.append(f"  note: {printable(item)}")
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
    if result.get("imported"):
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
    behind = s.artex_left_behind(key, new_name)  # (ARTEX's data, its findings: not copied, said)
    if behind:
        result.setdefault("notes", []).extend(behind)
    if choice in ("copy", "other"):
        own_project_file(s, workspace, s.load(result["id"]).get("workspace") if result.get("id") else None, result)
    return result


PROJECT_FILE = ".sandbox-ai.json"


def project_bytes(l, path):
    """(bytes, None) of the project file PATH, read once as a start reads it (a regular file, no link, no larger than
    a start takes: read_config_bytes); (None, None) when there is none, (None, why) for anything else by that name
    (a link, a folder, a pipe: an agent works in that folder, and a look and then a read were two questions)."""
    try:
        return l.read_config_bytes(path), None
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError) as exc:
        return None, str(exc)


def own_project_file(s, workspace, folder, result):
    """A duplicate in another FOLDER than the original's WORKSPACE gets a project file of its own (user 2026-12-14: the
    same .sandbox-ai.json only for the same folder): the original's, copied there (the copy of the folder brought it
    already) and trusted where the original's is trusted with exactly these bytes - its own from now on, a change of
    the one never the other's. An untrusted one is copied with the folder's files but never trusted; a project file
    the folder has of its own is never overwritten, and neither is one it is trusted with (a start refuses a trusted
    file that is missing or changed: the agent there took its limits away) - said in RESULT's notes. Never an error:
    the session is made already (review 2026-12-14 c: a folder, a pipe, a file made in between by that name, a
    folder that is not written ended the duplicate in one, or held it)."""
    if not isinstance(workspace, str) or not isinstance(folder, str) or here_path(folder) == here_path(workspace):
        return
    l = s.launcher()
    source, target = Path(workspace) / PROJECT_FILE, Path(folder) / PROJECT_FILE
    data, _ = project_bytes(l, source)
    if data is None:
        return
    digest = hashlib.sha256(data).hexdigest()
    known = l.trusted_configs(note=lambda line: None)
    trusted = known.get(str(l.config_key(source))) == digest
    notes = result.setdefault("notes", [])
    own = f"{printable(folder)} has a project file of its own: it is kept as it is (the new session starts with the " \
        "original's settings all the same)"
    there, other = project_bytes(l, target)
    if other or there not in (None, data):
        notes.append(own)
        return
    if not trusted:  # (nobody trusted it: never written into a folder of the human's choice)
        return
    if known.get(str(l.config_key(target)), digest) != digest:
        notes.append(f"{printable(folder)} has a trusted project file of its own (not the one that is there now): the "
                     "original's is not put in its place")
        return
    try:
        if there is None:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
        l.trust_config(target, digest)
    except FileExistsError:  # (made there between the look and the making: the folder's own)
        notes.append(own)
    except OSError as exc:
        notes.append(f"{printable(str(target))}: the original's project file is not the new session's own "
                     f"({printable(exc.strerror or exc)}): put one there and trust it (sandbox-ai wizard trust FILE)")
    else:
        notes.append(f"{printable(str(target))}: the original's project file, its own from now on (trusted as the "
                     "original's)")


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
        if failed:
            raise failed[0]
        result["workspace_choice"] = choice
        if choice == "shared":  # (said once, by the choice: not again as "the archive names it")
            shared = os.path.normpath(str(s.load(key).get("workspace") or ""))
            result["asked"] = [item for item in result.get("asked") or [] if not str(item).startswith(shared + ":")]
        return result


def remote_advice(out, there, stdout, stderr):
    """What follows the host's refusal of a state: where an MCP server's own definition there stopped it (its folder
    is not on that host: nothing of the session's --map changes that), how to give it a folder that every start there
    has; else the --map hint for the session's own folders."""
    said = " ".join(remote_text(stdout, stderr, 40))
    found = re.search(r"MCP server ([A-Za-z0-9_-]{1,32}): --mount (/[^=\s]*)=", said)
    if not found:
        out("  (folders of this machine that lie elsewhere there: --map LOCAL=REMOTE)")
        return
    server, target = found.groups()
    out(f"  {server} is an MCP server with its own definition on {there}, which mounts a folder that is not on "
        f"{there}: give it a folder that is there: sandbox-ai hosts run {there} -- mcp set {server} --mount "
        f"{target}=workspace (the project of the start that uses it; exchange: a folder of the session), or add it "
        f"there again (a sandbox-ai there that does not know workspace or exchange as a folder is older: "
        f"sandbox-ai hosts update {there})")


def remote_text(stdout, stderr, limit=12):
    return [printable(line) for line in (stderr or stdout or "").strip().splitlines()[-limit:]]


def answered(stdout):
    """What a host's `session import --json` said that this machine says on: {"asked": [text], "warnings": [text]}.
    A host's answer is data of another machine: JSON of another shape (a list, a number, lists of other things) says
    nothing - it never ends a copy that was kept there in a traceback."""
    try:
        found = json.loads(stdout)
    except (TypeError, ValueError, RecursionError):
        found = None
    found = found if isinstance(found, dict) else {}
    return {key: texts(found.get(key), 200) for key in ("asked", "warnings")}


def older(stdout, stderr):
    said = " ".join(remote_text(stdout, stderr, 40))
    return "invalid choice: 'import'" in said or "unrecognized arguments" in said


def unreachable(out, command, there, status, stdout, stderr, sent=None):
    """What a copy or move says when HOST was not reached (STATUS 124, 127, 255) or has a sandbox-ai that takes no
    session's state; else what it said. SENT: the name it would have there - the state was on its way when the
    connection ended, and the host may have kept it (or be keeping it still): said, not "nothing was copied"."""
    if status in (124, 127, 255) and sent:
        out(f"sandbox-ai session {command}: the connection to {there} ended (exit status {status}) while the state was "
            f"on its way: {there} may have kept it as {printable(sent)} (or still be working on it) - look: "
            f"sandbox-ai hosts run {there} -- list --all; before starting it there, check that it is complete")
        for line in remote_text(stdout, stderr, 6):
            out(f"  {line}")
        out(f"  a try again needs --replace if it is there; here the session is as it was")
    elif status in (124, 127, 255):
        out(f"sandbox-ai session {command}: {there} " + ("did not answer in time" if status == 124 else
                                                          f"was not reached over SSH (exit status {status})")
            + ": nothing was copied")
        for line in remote_text(stdout, stderr, 6):
            out(f"  {line}")
        out(f"  check the connection: sandbox-ai hosts test {there}")
    elif older(stdout, stderr):
        out(f"sandbox-ai session {command}: the sandbox-ai on {there} is older and cannot take a session's state: "
            f"update it (sandbox-ai hosts update {there}), or copy only its configuration (--config-only)")
    else:
        out(f"sandbox-ai session {command}: {there} gave no answer to `sandbox-ai session import --help` (exit "
            f"{status}): nothing was copied")
        for line in remote_text(stdout, stderr, 6):
            out(f"  {line}")


CHECK_SECONDS = 180      # the check on the host: a small archive and a dry run there
STREAM_IDLE = 600        # seconds the host may take no byte of the state and say nothing before the transfer is ended
TRANSFER_SECONDS = 7200  # the whole transfer, at most


def spelled_maps(maps, data):
    """MAPS (--map LOCAL=REMOTE values, as given) with each one's other spellings of the same folder of this machine:
    its resolved path, and the spellings the session DATA itself uses (its workspace, its cwd, the folders its options
    name) for that folder or one below it. The host compares a map with the paths the archive names as they are, and
    cannot resolve a link of this machine: a folder reached through one (HOME a link to another disk) was mapped in
    one spelling and looked for in the other (user 2026-12-13: the move made the old path there). A value that is no
    LOCAL=REMOTE stays as it is (the host refuses it)."""
    result = [str(value) for value in maps]
    if not maps:
        return result
    named = [data.get("workspace"), data.get("cwd")] if isinstance(data, dict) else []
    options = data.get("options") if isinstance(data, dict) else None
    named += [word for word in (options if isinstance(options, list) else []) if isinstance(word, str)
              and word.startswith("/")]
    named = [path.rstrip("/") or "/" for path in named if isinstance(path, str) and path.startswith("/")]

    def real(path):
        try:
            return os.path.realpath(path)
        except (OSError, ValueError):
            return path
    for value in list(result):
        local, equals, remote = value.partition("=")
        if not equals or not local.startswith("/") or not remote.startswith("/"):
            continue
        local, remote = local.rstrip("/") or "/", remote.rstrip("/") or "/"
        resolved = real(local)
        spellings = {resolved} if resolved != local else set()
        for path in named:
            path_real = real(path)
            if path_real == resolved:
                spellings.add(path)
            elif path_real.startswith(resolved.rstrip("/") + "/"):
                # (a folder below LOCAL in another spelling: mapped as such, with the same tail there)
                tail = path_real[len(resolved.rstrip("/")):]
                if not path.startswith(local.rstrip("/") + "/"):
                    spellings.add((path, remote.rstrip("/") + tail))
        for spelling in spellings:
            pair = f"{spelling[0]}={spelling[1]}" if isinstance(spelling, tuple) else f"{spelling}={remote}"
            if pair not in result:
                result.append(pair)
    return result


def transfer(s, name, host, new_name=None, maps=(), move=False, check=False, replace=False, include_secrets=False,
             with_workspace=False, checkpoints=True, grant=False, yes=False, run=None, run_file=None, ask=None,
             out=print, run_stream=None, include_caches=False, via_file=False, progress=None):
    """`sandbox-ai session copy|move NAME HOST` with its state: the host asked first (does it take a session's state?),
    then a check there with a small archive of the configuration and the sizes (`session import --check`: the folders
    there, the room on its disks, a dry run - before the session is paused or a byte of its state is sent), then the
    state streamed as the standard input of `session import -` there (no archive is kept here; VIA_FILE: written
    into a file here first, after measuring the room for it), then `session resume` there; a copy thaws it here
    right after the snapshot, a move stops it here once it runs there (a failure there thaws it again). One transfer
    of a session runs at a time (a lock that a dead process never holds). A SIGTERM (the app's Cancel, a closed window)
    ends it through its clean-up: the connection, the partial files and the pause. CHECK: only the check there.
    PROGRESS: transfer_progress.Progress (phases checking, transferring, importing, starting, cleaning). The exit
    status."""
    s.other_host(host)
    hosts = s.hosts()
    run = run or hosts.run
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
    plan_problems = s.transfer_plan(key)[3]
    for problem in plan_problems:
        out(f"sandbox-ai session {command}: {problem}")
    if plan_problems:
        return 1
    confirm_secrets(include_secrets, yes, ask)
    progress = progress or tp.Progress("none")
    progress.steps = [step for step in ("checking", "packing" if via_file and not check else None,
                                        "transferring", "importing", "starting", "cleaning") if step]
    if check:
        progress.steps = ["checking"]
    status = 1
    with guard.terminable(), guard.transfer_lock(s.session_dir(key), f"{command} to {there}"):
        try:
            status = transfer_locked(s, key, data, shown, there, target, command, host, maps, move, check, replace,
                                     include_secrets, with_workspace, checkpoints, grant, yes, run, run_file,
                                     run_stream, ask, out, include_caches, via_file, progress)
        finally:
            progress.finish(status == 0)
    return status


def transfer_args(target, maps, replace, granted, check, expect, progress_mode):
    """The words of `session import -` on the host: the check, or the state."""
    return ["session", "import", "-", "--as", target, "--json", "--yes", *[f"--map={value}" for value in maps],
            *(["--check"] if check else []), *(["--replace"] if replace else []),
            *(["--grant-approvals"] if granted else []), *expect, *(["--progress", progress_mode]
                                                                    if progress_mode else [])]


def transfer_locked(s, key, data, shown, there, target, command, host, maps, move, check, replace, include_secrets,
                    with_workspace, checkpoints, grant, yes, run, run_file, run_stream, ask, out, include_caches,
                    via_file, progress):
    guard = module("transfer_guard")
    reap_stale(s)
    progress.phase("checking", f"asking {there}")
    # Asked first, before a snapshot is taken: whether the host answers, and takes a session's state - and which
    # options of the import it knows (an older sandbox-ai is called without what it does not know).
    status, stdout, stderr = run(host, ["session", "import", "--help"], timeout=60)
    if status in (124, 127, 255) or status != 0:
        unreachable(out, command, there, status, stdout, stderr)
        return 1
    knows = lambda option: option in (stdout or "")  # noqa: E731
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
                              light=True, stream=stream)
        offered[:] = approval_words((result.get("parts") or {}).get("approvals") or {})
        light_result.update(result)
    light_result = {}
    status, stdout, stderr = run_stream(host, transfer_args(target, maps, replace, False, True, expect, None), light,
                                        timeout=CHECK_SECONDS, idle=CHECK_SECONDS)
    if status in (124, 127, 255) or status != 0 and older(stdout, stderr):
        unreachable(out, command, there, status, stdout, stderr)
        return 1
    if status != 0:
        out(f"sandbox-ai session {command}: {shown} cannot be imported on {there}:")
        for line in remote_text(stdout, stderr):
            out(f"  {line}")
        remote_advice(out, there, stdout, stderr)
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
    if check:
        out(f"sandbox-ai session {command}: {shown} can start on {there} with its state (checked, nothing kept "
            "there)")
        return 0
    held, moved, folder = {}, False, None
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
            export_state(s, key, str(archive), include_secrets, with_workspace, checkpoints, keep_paused=move,
                         held=held, include_caches=include_caches, progress=progress,
                         on_paused=lambda: guard.claim(folder, {"thaw": key}))
            progress.phase("transferring", "sending the archive", bytes_total=archive.stat().st_size)
            status, stdout, stderr = run_file(host, transfer_args(target, maps, replace, granted, False, expect,
                                                                  progress_mode), str(archive),
                                              timeout=TRANSFER_SECONDS)
        else:
            progress.phase("transferring", "packing the state and sending it", bytes_total=total,
                           files_total=counted["files"] + counted["workspace_files"])
            folder = transfer_dir(s)  # (holds only the marker that gives the pause back; no archive is written)

            def stream_state(stream):
                export_state(s, key, None, include_secrets, with_workspace, checkpoints, keep_paused=move, held=held,
                             include_caches=include_caches, progress=progress, stream=stream,
                             on_paused=lambda: guard.claim(folder, {"thaw": key}))

            def heard(event):
                if event.get("phase") == "importing":
                    progress.forward(event)
            status, stdout, stderr = run_stream(host, transfer_args(target, maps, replace, granted, False, expect,
                                                                    progress_mode), stream_state,
                                                timeout=TRANSFER_SECONDS, idle=STREAM_IDLE, on_event=heard)
        if status in (124, 127, 255) or status != 0 and older(stdout, stderr):
            unreachable(out, command, there, status, stdout, stderr, sent=target if status == 255 or status == 124
                        else None)
            return 1
        if status != 0:
            out(f"sandbox-ai session {command}: {shown} cannot be imported on {there}:")
            for line in remote_text(stdout, stderr):
                out(f"  {line}")
            remote_advice(out, there, stdout, stderr)
            return 1
        result = answered(stdout)
        for item in result["asked"] + result["warnings"]:
            if item not in said:
                out(f"sandbox-ai session {command}: warning: {printable(item)}")
        if progress.name != "importing":
            progress.phase("importing", "checked and kept there")
        progress.phase("starting", f"starting it on {there}")
        try:
            status, stdout, stderr = run(host, ["session", "resume", target], timeout=900)
        except guard.Interrupted:
            # Ended while it started there: it is kept there, stopped or half started - said, with how to go on.
            out(f"sandbox-ai session {command}: {shown} was imported on {there} as {printable(target)}; its start "
                f"there was ended: look at it with sandbox-ai hosts run {there} -- list --all, start it with "
                f"sandbox-ai hosts run {there} -- resume {printable(target)}"
                + (f"; {shown} stays here as it was" if move else ""))
            raise
        if status != 0:
            out(f"sandbox-ai session {command}: {shown} was imported on {there} as {printable(target)}, but its start "
                f"there failed (exit {status}):")
            for line in remote_text(stdout, stderr):
                out(f"  {line}")
            out(f"  start it there: sandbox-ai hosts run {there} -- resume {printable(target)}"
                + (f"; {shown} stays here as it was" if move else ""))
            return status or 1
        out(f"sandbox-ai session {command}: {shown} runs on {there} as {printable(target)}, its conversation "
            f"continued (attach: sandbox-ai hosts run {there} -- session attach {printable(target)})")
        for line in s.artex_left_behind(key, target, host, move):
            out(f"sandbox-ai session {command}: warning: {line}")
        progress.phase("cleaning", "taking the pause away and removing what was made")
        if move:
            moved = True
            if held.get("state") in ("running", "paused", "orphaned"):
                s.stop(key)
            out(f"sandbox-ai session {command}: {shown} stopped here; its HOME stays until: sandbox-ai session delete "
                f"{shown}")
        return 0
    finally:
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)
        if move and held.get("paused") and not moved:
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


def run_import(s, a, out=print, ask=None):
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
            result = import_archive(s, source, a.new_name, a.map, check=a.check, replace=a.replace,
                                    grant=a.grant_approvals, yes=a.yes, no_workspace=a.no_workspace, ask=ask, out=out,
                                    progress=progress, expect=expect if a.expect_bytes or a.expect_workspace_bytes
                                    else None, checked=a.checked)
    except BaseException:
        progress.finish(False)
        raise
    progress.finish(True)
    if a.json:
        out(json.dumps(result, indent=2))
    else:
        for line in import_lines(result):
            out(line)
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
    return 0


def run_export(s, a, out=print, ask=None):
    """`session export` (session_inspect's parser): with the state's parts, a running session paused for it."""
    include = getattr(a, "include_secrets", False)
    if include:
        si().confirm_secrets(a, ask)
    if not si().local_host(a.host):
        if not a.out.startswith("/"):
            raise ValueError("with --host OUT is a path of that host: give it in full (/...)")
        result = si().remote(a.host, ["export", a.name, *(["--include-secrets", "--yes"] if include else []),
                                      *(["--with-workspace"] if a.with_workspace else []),
                                      *(["--no-checkpoints"] if a.no_checkpoints else []),
                                      *(["--include-caches"] if a.include_caches else []), "--", a.out], timeout=3600)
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
