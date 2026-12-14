#!/usr/bin/env python3
"""--hide GLOB: files of the workspaces the agent never sees, such as .env (docs/guide/workspace.md "Hiding files from the agent").

At the start every workspace is searched for what the globs match; each match gets a mount over it in the sandbox:
an empty read-only file over a file, an empty read-only folder over a folder (Podman: a bind of an empty file or
folder of the run's session folder; Bubblewrap the same, --ro-bind). The agent reads an empty file where the secret
was, cannot write it, and the host's file is untouched.

What was hidden is remembered per workspace by (device, inode) in the host's state folder (never in a workspace): the
agent can move a hidden file's folder (into node_modules, under another name), so the next start looks for each
remembered inode no longer at its place in every folder and hides it where it lies - as long as its first path still
matches the globs. One that cannot be hidden there (a comma or line break in the new path, the search's limits hit
before it was found) refuses the start, with the way out (rename it back, or drop the --hide).

A directory added during the run (`sandbox-ai workspace add`) gets the same: the run records its globs (run.json
"hide") and the add hides what they match there before the sandbox sees it (workspaces.py).

A GLOB without "/" matches a name anywhere (.env, *.pem, id_*); one with "/" a path from the workspace's top
(config/secrets/*.json, **/.aws), "**" across folders. Limits, said at the start: a file made after the start is not
hidden; a link is never followed, so a matching symlink is not hidden (named); a hidden file Git tracks is still in
the repository's objects (git show HEAD:.env) - named too; the agent's tests see the empty file.

SUGGESTED: the globs the wizard and the Board offer. Standard library only.
"""
import fnmatch
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tempfile
import time

SUGGESTED = (".env", ".env.*", "*.pem", "*.key", "id_rsa", "id_ed25519", "id_ecdsa", "credentials*.json", ".npmrc",
             ".pypirc", ".netrc", ".git-credentials")
ENTRIES_LIMIT = 200000   # entries of one workspace looked at
HIDDEN_LIMIT = 500       # matches hidden per start (each is a mount)
SKIPPED = {".git", "node_modules"}  # folders not searched (a glob that names them still hides them)
LOOKUP_LIMIT = 2000000   # entries looked at to find a hidden file the agent moved (every folder, SKIPPED ones too)
LOOKUP_SECONDS = 120     # and the time that look may take
MEMORY_LIMIT = 2000      # hidden files remembered per workspace
GLOB = re.compile(r"[^\x00-\x1f\x7f]{1,200}")


def check_glob(value):
    """VALUE as a --hide glob, or ValueError."""
    if not isinstance(value, str) or not GLOB.fullmatch(value) or value.startswith("/") or value.strip() != value:
        raise ValueError(f"--hide {value!r}: a glob of 1-200 printable characters, relative to a workspace (.env, "
                         "*.pem, config/*.json)")
    parts = PurePosixPath(value).parts
    if any(part in ("..", ".") for part in parts) or value.endswith("/"):
        raise ValueError(f"--hide {value!r}: no '.', '..' or trailing '/' in it")
    if value in ("*", "**"):
        raise ValueError(f"--hide {value!r} would hide everything: name the files")
    return value


def translate(glob):
    """GLOB with "/" as a regex over a relative path: "**" across folders, "*" and "?" within one."""
    out, index = [], 0
    while index < len(glob):
        if glob.startswith("**/", index):
            out.append("(?:.*/)?")
            index += 3
        elif glob.startswith("**", index):
            out.append(".*")
            index += 2
        elif glob[index] == "*":
            out.append("[^/]*")
            index += 1
        elif glob[index] == "?":
            out.append("[^/]")
            index += 1
        else:
            out.append(re.escape(glob[index]))
            index += 1
    return re.compile("".join(out) + r"\Z")


def matcher(globs):
    """MATCHES(relative path) for GLOBS."""
    names = [glob for glob in globs if "/" not in glob]
    paths = [translate(glob) for glob in globs if "/" in glob]

    def matches(relative):
        name = relative.rsplit("/", 1)[-1]
        return any(fnmatch.fnmatchcase(name, glob) for glob in names) or any(p.match(relative) for p in paths)
    return matches


def find(workspace, globs):
    """([(relative, "file"|"dir")], notes) of what GLOBS match in WORKSPACE: regular files and real folders (a matching
    folder is hidden whole and not searched); a matching symlink is named, never hidden or followed."""
    workspace = Path(workspace)
    matches = matcher(globs)
    hidden, notes, entries = [], [], 0
    for directory, dirs, files in os.walk(workspace, followlinks=False):
        base = Path(directory)
        keep = []
        for name in sorted(dirs):
            relative = (base / name).relative_to(workspace).as_posix()
            entries += 1
            if (base / name).is_symlink():
                if matches(relative):
                    notes.append(f"{relative} is a symlink: not hidden (a link is never followed)")
                continue
            if matches(relative):
                hidden.append((relative, "dir"))
            elif name not in SKIPPED:
                keep.append(name)
        dirs[:] = keep
        for name in sorted(files):
            entries += 1
            relative = (base / name).relative_to(workspace).as_posix()
            if not matches(relative):
                continue
            try:
                info = os.lstat(base / name)
            except OSError:
                continue
            if stat.S_ISLNK(info.st_mode):
                notes.append(f"{relative} is a symlink: not hidden (a link is never followed)")
            elif stat.S_ISREG(info.st_mode):
                hidden.append((relative, "file"))
        if entries > ENTRIES_LIMIT:
            notes.append(f"only the first {ENTRIES_LIMIT} entries were searched: hide deeper files by their path "
                         "(--hide sub/dir/.env)")
            break
        if len(hidden) > HIDDEN_LIMIT:
            notes.append(f"more than {HIDDEN_LIMIT} matches: only the first are hidden; name fewer files")
            hidden = hidden[:HIDDEN_LIMIT]
            break
    return hidden, notes


def tracked(workspace, relatives):
    """The RELATIVES Git tracks in WORKSPACE (a repository): still readable from its objects (git show HEAD:PATH).
    Plumbing only, nothing the repository's configuration names is run."""
    if not relatives or not os.path.lexists(Path(workspace) / ".git"):
        return []
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", LC_ALL="C")
    try:
        done = subprocess.run(["git", "--no-pager", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
                               "-C", str(workspace), "ls-files", "-z", "--", *relatives], capture_output=True,
                              env=env, timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if done.returncode != 0:
        return []
    found = {item for item in done.stdout.decode(errors="replace").split("\0") if item}
    return [relative for relative in relatives if relative in found or any(f.startswith(relative + "/") for f in found)]




def first_glob(globs, relative):
    """The first of GLOBS that matches RELATIVE, or None."""
    return next((glob for glob in globs if matcher([glob])(relative)), None)


def memory_root():
    """The folder of the memories (host side, outside every workspace)."""
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "hide"


def memory_file(workspace, root=None):
    """The memory of WORKSPACE (a host path) in ROOT."""
    digest = hashlib.sha256(os.fsencode(str(Path(workspace).resolve()))).hexdigest()[:32]
    return Path(root or memory_root()) / f"{digest}.json"


def load_memory(workspace, root=None):
    """[{"path", "kind", "id": [device, inode], "glob", "first"}] remembered for WORKSPACE; what cannot be read is
    ignored. "first": the path the globs matched it at (its own "path" for one that was never moved)."""
    try:
        entries = json.loads(memory_file(workspace, root).read_text())["hidden"]
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return []
    found = []
    for entry in entries if isinstance(entries, list) else []:
        try:
            device, inode = entry["id"]
            if isinstance(entry["path"], str) and entry["kind"] in ("file", "dir") and type(device) is int \
                    and type(inode) is int and isinstance(entry.get("glob"), str):
                first = entry.get("first")
                found.append({"path": entry["path"], "kind": entry["kind"], "id": [device, inode],
                              "glob": entry["glob"], "first": first if isinstance(first, str) and first
                              else entry["path"]})
        except (KeyError, TypeError, ValueError):
            continue
    return found[:MEMORY_LIMIT]


def remember(root, workspaces, hidden, add=False):
    """Keep HIDDEN (plan's items) as the memory of each of WORKSPACES (host paths), theirs alone: what is no longer
    hidden is forgotten (with ADD, what was remembered stays and HIDDEN comes on top). Private (0600), replaced whole;
    none is kept for a workspace with nothing hidden."""
    root = Path(root or memory_root())
    for workspace in workspaces:
        # ("first": where the globs matched it - a moved one is kept by that, its new path matches no glob)
        entries = [{"path": item["path"], "kind": item["kind"], "id": item["id"], "glob": item["glob"],
                    "first": item.get("first") or item["path"]}
                   for item in hidden if item["workspace"] == str(workspace) and item.get("id")]
        if add:
            known = {tuple(entry["id"]) for entry in entries}
            entries += [entry for entry in load_memory(workspace, root) if tuple(entry["id"]) not in known]
        entries = entries[:MEMORY_LIMIT]
        target = memory_file(workspace, root)
        try:
            if not entries:
                if target.exists():
                    target.unlink()
                continue
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            handle, name = tempfile.mkstemp(prefix=".hide-", dir=root)
            with os.fdopen(handle, "w") as out:
                json.dump({"workspace": str(workspace), "hidden": entries}, out)
            os.replace(name, target)
        except OSError:
            continue  # a memory that cannot be kept is no reason to stop the start


def stat_at(workspace, relative):
    """The lstat of RELATIVE below WORKSPACE when no part of the path is a symlink (the place itself), else None."""
    current, info = Path(workspace), None
    for part in relative.split("/"):
        current = current / part
        try:
            info = os.lstat(current)
        except OSError:
            return None
        if stat.S_ISLNK(info.st_mode):
            return None
    return info


def lookup(workspaces, wanted):
    """({(device, inode): (workspace, relative, "file"|"dir")}, complete) for the (device, inode) pairs WANTED, in every
    folder of WORKSPACES (host paths): a link is never followed, the SKIPPED folders are searched. complete: the
    search ended by itself, not at LOOKUP_LIMIT entries or after LOOKUP_SECONDS."""
    wanted = set(wanted)
    inodes = {inode for _, inode in wanted}
    found, entries, deadline = {}, 0, time.monotonic() + LOOKUP_SECONDS
    for workspace in workspaces:
        stack = [(str(workspace), "")]
        while stack and len(found) < len(wanted):
            directory, relative = stack.pop()
            try:
                with os.scandir(directory) as listing:
                    children = sorted(listing, key=lambda entry: entry.name, reverse=True)
            except OSError:
                continue
            for child in children:
                entries += 1
                if entries > LOOKUP_LIMIT or time.monotonic() > deadline:
                    return found, False
                try:
                    if child.is_symlink():
                        continue
                    if child.inode() in inodes:
                        info = child.stat(follow_symlinks=False)
                        key = (info.st_dev, info.st_ino)
                        if key in wanted and key not in found:
                            found[key] = (str(workspace), f"{relative}{child.name}",
                                          "dir" if stat.S_ISDIR(info.st_mode) else "file")
                    if child.is_dir(follow_symlinks=False):
                        stack.append((child.path, f"{relative}{child.name}/"))
                except OSError:
                    continue
    return found, True


def identify(workspace, relative):
    """[device, inode] of RELATIVE below WORKSPACE (lstat), or None."""
    try:
        info = os.lstat(Path(workspace) / relative)
    except OSError:
        return None
    return [info.st_dev, info.st_ino]


def plan(workspaces, globs, root=None):
    """For a start: {"hidden": [{"workspace", "sandbox", "path", "kind", "id", "glob"}], "notes": [...], "rehidden":
    [lines], "refuse": [texts]} of WORKSPACES ([(host path, sandbox path)]). With ROOT (the folder of the memories:
    memory_root() for a start) what an earlier start hid is looked for again as long as its first path matches the
    globs: at its place it is hidden even where find stopped at its limits; a moved one is searched for in every
    folder and hidden where it lies (item "moved_from"), or the start is refused (REFUSE: not found in the bounds)."""
    hidden, notes, rehidden, refuse = [], [], [], []
    if not globs:
        return {"hidden": hidden, "notes": notes, "rehidden": rehidden, "refuse": refuse}
    matches = matcher(globs)
    missing, per_workspace = [], {}
    for host, sandbox in workspaces:
        found, more = find(host, globs)
        items = [{"workspace": str(host), "sandbox": f"{sandbox}/{relative}", "path": relative, "kind": kind,
                  "id": identify(host, relative), "glob": first_glob(globs, relative)} for relative, kind in found]
        per_workspace[str(host)] = (sandbox, items)
        notes += [f"{sandbox}: {note}" for note in more]
        for relative in tracked(host, [relative for relative, _ in found]):
            notes.append(f"{sandbox}/{relative} is hidden but Git tracks it: the agent can still read it from the "
                         f"repository (git show HEAD:{relative}); take it out of the repository's history")
        for entry in load_memory(host, root) if root is not None else []:
            if not matches(entry["first"]):
                continue  # the human dropped that --hide or changed it: not enforced
            info = stat_at(host, entry["path"])
            if info is None or [info.st_dev, info.st_ino] != entry["id"]:
                missing.append((host, sandbox, entry))
            elif not any(item["path"] == entry["path"] for item in items):  # at its place; find's limits cut it off
                items.append({"workspace": str(host), "sandbox": f"{sandbox}/{entry['path']}", "path": entry["path"],
                              "kind": entry["kind"], "id": entry["id"], "glob": entry["glob"], "remembered": True,
                              "first": entry["first"]})
    if missing:
        located, complete = lookup([host for host, _ in workspaces], {tuple(entry["id"]) for _, _, entry in missing})
        for host, sandbox, entry in missing:
            was = f"{sandbox}/{entry['path']}"
            if tuple(entry["id"]) in located:
                where, relative, kind = located[tuple(entry["id"])]
                now = f"{per_workspace[where][0]}/{relative}"
                items = per_workspace[where][1]
                item = next((item for item in items if item["path"] == relative), None)  # find saw it as well
                if item is None:
                    # ("first": the path the glob matched - kept in the memory, so that the start after this one
                    # still knows it; by its new path alone it was a --hide the human dropped: review 0.2.80 f)
                    item = {"workspace": where, "sandbox": now, "path": relative, "kind": kind, "id": entry["id"],
                            "glob": entry["glob"], "first": entry["first"]}
                    items.append(item)
                item.update(remembered=True, moved_from=was, host_from=str(Path(host) / entry["path"]),
                            host_to=str(Path(where) / relative))
                rehidden.append(f"{now} was hidden as {was} (--hide {entry['glob']}) and has been moved since: "
                                "hidden where it lies now")
            elif not complete:
                refuse.append(f"--hide {entry['glob']}: {was} was hidden at an earlier start and is not there any "
                              f"more; it was not found in the {LOOKUP_LIMIT} entries / {LOOKUP_SECONDS} seconds "
                              "searched, so it may still lie in a workspace, readable. Rename it back to "
                              f"{Path(host) / entry['path']} if you know where it is, or drop --hide {entry['glob']}")
            else:
                notes.append(f"{was} was hidden at an earlier start and is no longer in the workspaces: forgotten")
    for sandbox, items in per_workspace.values():
        folders = [item["path"] + "/" for item in items if item["kind"] == "dir"]
        seen = set()
        for item in items:  # one mount per path, none below a hidden folder
            if item["path"] not in seen and not any(item["path"].startswith(folder) for folder in folders):
                seen.add(item["path"])
                hidden.append(item)
    return {"hidden": hidden, "notes": notes, "rehidden": rehidden, "refuse": refuse}
