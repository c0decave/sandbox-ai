#!/usr/bin/env python3
"""Where a session's folders go on another machine, planned before anything of a copy or move is sent
(session_state.py, sessions.py).

A session names folders of the machine it runs on: its workspace, the folders and files it mounts. Another machine
has another user, another HOME, other disks: /mnt/ext/home/alice/src/desk cannot be made where /mnt is root's
(user report 2026-12-25: every move ended with "cannot be made here ... --map ...=FOLDER", the same command to type
again). So the other machine is asked first, and a place is proposed for every folder that cannot lie at its path:

- the host's side: place(REQUEST) - `sandbox-ai session import - --place --json`, the request on standard input -
  looks at each folder as this machine has it (there, empty, a file, why it cannot be made: transfer_guard) and names
  the places it could have here: the same path below this user's HOME for a folder below the other user's HOME, else
  what follows home/NAME (Users/NAME), else its last two folders - and the first of them that is free (not there or
  empty, and makeable; NAME-2, NAME-3 beside one that has files: a folder with files is never written into). Nothing
  is made by looking; "make" makes the folders that were agreed.
- this machine's side: named() the session's folders, ask_host() the host, decide() for each one what is done -
  "same" (as it is), "map" (another place there), "send" (its workspace is nowhere there: its files go along, into its
  place), "make" (made there, empty), "none" (a file: not sent, its place is the human's to say) - and whether that
  is sure. settle() asks once on a terminal (every folder with its place: Enter takes them, N=FOLDER or a path names
  another one, which the host looks at again); without a terminal a plan that is sure is taken and said, one line a
  folder; only one that is not names the one option (--map PATH=FOLDER). --map stays for scripts: a folder you mapped
  is looked at where you said and never moved elsewhere.

What another machine says is data: a request or an answer of another shape is refused or says nothing. Standard
library only."""
import importlib.util
import json
import os
import re
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
LIMIT = 200          # folders a request names, at most
NUMBERED = 99        # NAME-2 ... NAME-99 beside a folder that has files
SECONDS = 60         # the host's answer
LISTED = 500         # folders of one place a listing names, at most


def guard():
    """transfer_guard.py (why a folder cannot be used), loaded once."""
    loaded = sys.modules.get("sandbox_ai_transfer_guard_for_folders")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_transfer_guard_for_folders",
                                                      HERE / "transfer_guard.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_transfer_guard_for_folders", loaded)
    return loaded


def printable(text):
    return "".join(ch if ch.isprintable() else "?" for ch in str(text))


def homes():
    """This user's HOME in the spellings a path below it can have: as it is named, and with its links resolved (a
    HOME that is a link to another disk: /home/NAME -> /mnt/ext/home/NAME)."""
    home = os.path.expanduser("~")
    found = [home.rstrip("/") or "/"]
    try:
        real = os.path.realpath(home)
    except (OSError, ValueError):
        real = home
    if real not in found:
        found.append(real)
    return [path for path in found if path.startswith("/") and path != "/"]


def a_path(value):
    return isinstance(value, str) and value.startswith("/") and len(value) < 4096 and not any(
        ch in value for ch in "\0\n\r")


# --- the host's side ---------------------------------------------------------------------------------------------------

def look(path, home=None):
    """What this machine has at PATH: {"path", "exists", "kind" (folder, file, missing), "empty", "problem"} - PROBLEM:
    why a folder cannot be made or written there (transfer_guard.folder_problem), None when it can. Nothing is touched."""
    exists = os.path.lexists(path)
    kind = "missing" if not exists else "folder" if os.path.isdir(path) else "file"
    empty = True
    if kind == "folder":
        try:
            with os.scandir(path) as entries:
                empty = not any(entries)
        except OSError:
            empty = False  # (not readable: never taken for free)
    return {"path": path, "exists": exists, "kind": kind, "empty": empty,
            "problem": None if kind == "file" else guard().folder_problem(path, create=True)}


def below(path, folder):
    folder = folder.rstrip("/") or "/"
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def tails(path, source_homes):
    """What of PATH says which folder it is, to put below a HOME here - the one that tells most: its path below the
    other user's HOME (SOURCE_HOMES); else what follows a home/NAME or Users/NAME in it; else its last two folders."""
    parts = [part for part in path.split("/") if part]
    found = "/".join(parts[-2:])
    for index, part in enumerate(parts[:-2]):
        if part in ("home", "Users"):
            found = "/".join(parts[index + 2:])
            break
    for home in sorted(source_homes, key=len, reverse=True):
        if below(path, home) and path != home:
            found = path[len(home.rstrip("/")):].strip("/")
            break
    return [found] if found and ".." not in found.split("/") else []


def usable(seen):
    """A folder can be filled there: not there or empty - or the place an earlier run of the same copy made
    ("ours": transfer_places.py) -, and makeable."""
    return seen["kind"] != "file" and (seen["empty"] or seen.get("ours") is True) and seen["problem"] is None


def free_place(candidates, first, home, look_at, taken=()):
    """The first of CANDIDATES (what look says of each) that is usable; else NAME-2, NAME-3 ... beside FIRST (the
    most telling place, which may be the one looked at itself). TAKEN: the places another folder of the same request
    got (compared without their case: a disk of macOS does not tell A/Proj from a/proj) - never given twice."""
    given = lambda path: path.casefold() in taken  # noqa: E731
    for seen in candidates:
        if usable(seen) and not given(seen["path"]):
            return seen["path"]
    if not first:
        return None
    for number in range(2, NUMBERED + 1):
        if not given(f"{first}-{number}") and usable(look_at(f"{first}-{number}", home)):
            return f"{first}-{number}"
    return None


def checked_request(request):
    if not isinstance(request, dict) or not isinstance(request.get("folders", []), list):
        raise ValueError("--place takes {\"folders\": [{\"path\": PATH}], \"homes\": [PATH]} as JSON on standard input")
    folders = request.get("folders", [])
    if len(folders) > LIMIT:
        raise ValueError(f"--place: more than {LIMIT} folders")
    for item in folders:
        if not isinstance(item, dict) or not a_path(item.get("path")) or not (
                item.get("there") is None or a_path(item.get("there"))):
            raise ValueError("--place: each folder is {\"path\": an absolute path, \"there\": one, or nothing}")
    for key in ("homes", "make"):
        value = request.get(key, [])
        if not isinstance(value, list) or len(value) > LIMIT or not all(a_path(path) for path in value):
            raise ValueError(f"--place: \"{key}\" is a list of absolute paths")
    again = request.get("again")
    if again is not None and not (isinstance(again, dict) and all(isinstance(again.get(key), kind) for key, kind in (
            ("origin", str), ("name", str))) and len(again["origin"]) <= 64 and len(again["name"]) <= 200
            and (again.get("folder") is None or a_path(again.get("folder")))):
        raise ValueError("--place: \"again\" is {\"origin\": the session's id for a transfer, \"name\": its name "
                         "here, \"replace\": true or false}")
    return folders, [path.rstrip("/") for path in request.get("homes", []) if path.rstrip("/")], request.get("make", [])


def a_name(value):
    """A folder's name a page can show and put into a path: one part, no line break or control character."""
    return isinstance(value, str) and 0 < len(value) < 256 and value not in (".", "..") and "/" not in value \
        and value.isprintable()


def listing(path, home):
    """The folders at PATH on this machine, for a page that lets a place be chosen (the request's "list"; "" is this
    user's HOME): {"path" (the nearest folder that exists - a place not made yet shows where it would be made),
    "parent" (None at /), "folders": [names, sorted, LISTED at most], "more", "problem" (why it cannot be read)}.
    Names only: nothing is opened, made or changed; a link is named when it leads to a folder."""
    if path == "":
        path = home
    if not a_path(path):
        raise ValueError("--place: \"list\" is an absolute path (or \"\" for this user's HOME)")
    path = os.path.normpath(path)
    path = "/" + path.lstrip("/")  # (normpath keeps a leading //)
    while path != "/" and not os.path.isdir(path):
        path = os.path.dirname(path)
    names, problem = [], None
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                try:
                    if a_name(entry.name) and entry.is_dir():
                        names.append(entry.name)
                except OSError:
                    continue
    except OSError as exc:
        names, problem = [], printable(exc.strerror or exc)
    names.sort(key=lambda name: (name.casefold(), name))
    return {"path": path, "parent": None if path == "/" else os.path.dirname(path), "folders": names[:LISTED],
            "more": len(names) > LISTED, "problem": problem}


def listing_of(answer):
    """The listing in a host's ANSWER, as this machine reads it (data: names that are no single printable part are
    dropped, texts are printable); None when it has none - a sandbox-ai there that does not list yet."""
    seen = answer.get("listing") if isinstance(answer, dict) else None
    if not isinstance(seen, dict) or not a_path(seen.get("path")) or not isinstance(seen.get("folders"), list):
        return None
    names = [name for name in seen["folders"] if a_name(name)]
    return {"path": seen["path"], "parent": seen["parent"] if a_path(seen.get("parent")) else None,
            "folders": names[:LISTED], "more": bool(seen.get("more")) or len(names) > LISTED,
            "problem": printable(seen["problem"])[:400] if isinstance(seen.get("problem"), str) else None}


def place(request, home=None, look=None, ours=None, places=()):
    """The answer to REQUEST ({"folders": [{"path", "there"}], "homes": [the other user's HOME], "make": [folders to
    make now]}): {"home": this user's HOME, "folders": [{"path", "there" (the place looked at: where the request
    says, else the same path), "exists", "kind", "empty", "problem", "candidates": [the places below this HOME, each
    as look says], "free": the first place that is free}], "made": [...], "not_made": {folder: why}}. OURS(path): a
    folder with files is the place an earlier run of the same copy made (the request's "again": transfer_places.py) -
    said as "ours": true, and free for it again; PLACES: the places such a run made, wherever they lie - the first
    candidates of the folder the request's "again" names ("folder": its workspace). HOME, LOOK: for tests."""
    folders, source_homes, make = checked_request(request)
    looked = look or globals()["look"]

    def look_at(path, home):
        seen = looked(path, home)
        if ours is not None and seen["kind"] == "folder" and not seen["empty"] and ours(seen["path"]):
            seen = {**seen, "ours": True}
        return seen
    home = (home or homes()[0]).rstrip("/") or "/"
    if "list" in request and not (request["list"] == "" or a_path(request["list"])):
        raise ValueError("--place: \"list\" is an absolute path (or \"\" for this user's HOME)")
    made, not_made = [], {}
    for path in make:
        try:
            os.makedirs(path, mode=0o755, exist_ok=True)
            made.append(path)
        except OSError as exc:
            not_made[path] = guard().folder_problem(path, create=True) or printable(exc.strerror or exc)
    answer, taken = [], set()
    workspace = (request.get("again") or {}).get("folder")
    workspace = os.path.normpath(workspace) if a_path(workspace) else None
    for item in folders:
        path = os.path.normpath(item["path"])
        there = os.path.normpath(item.get("there") or path)
        seen = dict(look_at(there, home), path=path, there=there)
        every = [look_at(os.path.join(home, tail), home) for tail in tails(path, source_homes)]
        own = [look_at(found, home) for found in places] if places and path == workspace else []
        own = [found for found in own if found.get("ours") is True and found["path"] not in {e["path"] for e in every}]
        seen["candidates"] = [found for found in [*own, *every] if found["path"] != there]
        seen["free"] = free_place(seen["candidates"], every[0]["path"] if every else None, home, look_at, taken)
        if seen["free"]:  # (two folders of one session never get the same place: …/x/a/proj and …/y/a/proj)
            taken.add(seen["free"].casefold())
        answer.append(seen)
    result = {"home": home, "folders": answer, "made": made, "not_made": not_made}
    if "list" in request:
        result["listing"] = listing(request["list"], home)
    return result


def run_place(out=print, stream=None, ours_for=None):
    """`sandbox-ai session import - --place --json`: the request on standard input, the answer on standard output.
    OURS_FOR(the request's "again") -> place()'s OURS."""
    text = (stream or sys.stdin).read(4 << 20)
    try:
        request = json.loads(text)
    except (ValueError, RecursionError):
        raise ValueError("--place takes JSON on standard input") from None
    again = request.get("again") if isinstance(request, dict) else None
    ours, made = ours_for(again) if ours_for and isinstance(again, dict) else (None, ())
    out(json.dumps(place(request, ours=ours, places=made), indent=1))
    return 0


# --- this machine's side -------------------------------------------------------------------------------------------------

def named(s, data, options):
    """The folders and files the session DATA names with its start OPTIONS (its plan's: what its project file adds
    too), as this machine has them: [{"path", "role" (workspace, folder), "kind" (folder, file, missing), "empty"}] -
    its workspace first; what lies below its workspace follows it and is not named; a ruleset file is sent, not
    placed."""
    workspace = data.get("workspace") if isinstance(data, dict) else None
    workspace = os.path.normpath(workspace) if isinstance(workspace, str) and workspace.startswith("/") else None
    paths = [workspace] if workspace else []
    for path in s.option_paths(s.drop_option(list(options), "--rules")):
        path = os.path.normpath(path)
        if a_path(path) and path not in paths and not (workspace and below(path, workspace)):
            paths.append(path)
    found = []
    for path in paths[:LIMIT]:
        seen = look(path)
        found.append({"path": path, "role": "workspace" if path == workspace else "folder", "kind": seen["kind"],
                      "empty": seen["empty"]})
    return found


def texts_of(seen):
    """What the host said of a folder, as this machine reads it: None when it is of another shape."""
    if not isinstance(seen, dict) or not a_path(seen.get("path")) or not a_path(seen.get("there")):
        return None
    candidates = [item for item in (seen.get("candidates") if isinstance(seen.get("candidates"), list) else [])
                  if isinstance(item, dict) and a_path(item.get("path"))]
    clean = lambda item: {"path": item["path"], "exists": bool(item.get("exists")),  # noqa: E731
                          "kind": item.get("kind") if item.get("kind") in ("folder", "file", "missing") else "missing",
                          "empty": bool(item.get("empty")), "ours": item.get("ours") is True,
                          "problem": printable(item["problem"])[:400] if isinstance(item.get("problem"), str) else None}
    return {**clean(seen), "there": seen["there"], "candidates": [clean(item) for item in candidates],
            "free": seen["free"] if a_path(seen.get("free")) else None}


def moved(path, maps):
    """PATH where MAPS [(local, remote)] put it (the first that names it or a folder above it)."""
    for local, remote in maps:
        if below(path, local):
            return (remote.rstrip("/") + path[len(local.rstrip("/")):]) if local != "/" else remote.rstrip("/") + path
    return path


def ask_host(host, folders, maps, run, source_homes=None, make=(), again=None):
    """The host's answer for FOLDERS (named()'s; MAPS: [(local, remote)] of your --map, each folder looked at where
    they put it): {"home", "folders": {path: what it said}, "made", "not_made"}; None when the host does not answer
    this (an older sandbox-ai, no connection: the copy goes on as before and says what the host says). AGAIN:
    {"origin", "name", "replace"} - which session this is and what it is called there: the host says which folder an
    earlier run of the same copy made (an older one ignores it)."""
    request = {"homes": list(homes() if source_homes is None else source_homes), "make": list(make), "folders": [],
               **({"again": again} if again and isinstance(again.get("origin"), str) else {})}
    for folder in folders:
        there = moved(folder["path"], maps)
        request["folders"].append({"path": folder["path"], **({"there": there} if there != folder["path"] else {})})
    try:
        status, stdout, _ = run(host, ["session", "import", "-", "--place", "--json"], input=json.dumps(request),
                                timeout=SECONDS)
        answer = json.loads(stdout) if status == 0 else None
    except (ValueError, RecursionError, OSError, TypeError):
        answer = None
    if not isinstance(answer, dict) or not isinstance(answer.get("folders"), list):
        return None
    seen = {}
    for item in answer["folders"]:
        item = texts_of(item)
        if item is not None:
            seen[item["path"]] = item
    return {"home": answer["home"] if a_path(answer.get("home")) else None, "folders": seen,
            "made": [path for path in answer.get("made") or [] if a_path(path)],
            "not_made": {path: printable(why)[:400] for path, why in (answer.get("not_made") or {}).items()
                         if a_path(path)} if isinstance(answer.get("not_made"), dict) else {}}


def short_why(seen):
    """Why the folder cannot lie where it was looked at, in a few words."""
    if seen["kind"] == "file":
        return "a file is in its place there"
    if seen["exists"] and not seen["empty"]:
        return "the folder there has files already"
    problem = seen["problem"] or ""
    if "the nearest folder that exists" in problem:
        nearest = problem.split(" cannot be made here: ", 1)[-1].split(", the nearest folder", 1)[0]
        return f"it cannot be made there: {nearest} is not writable"
    if problem:
        return problem.replace(" here", " there")
    return "it is not there"


AGAIN = "the place an earlier run of this made: its files there are replaced"


def decide(folder, seen, files, can_send=True):
    """What is done with FOLDER (named()'s) given what the host SEEN of it; FILES: its workspace's files go along;
    CAN_SEND: they can (not with --config-only: a workspace that is nowhere there is made, empty). {"path", "role",
    "there", "action" (same, map, send, make, none), "sure", "files" (its files go there), "why", "looked" (the place
    the host looked at: the same path, or where your --map put it), "mapped" (you said where), "again" (the place an
    earlier run of this copy made: its files there are replaced by the session's)}."""
    path, there = folder["path"], seen["there"]
    result = {"path": path, "role": folder["role"], "there": there, "action": "same", "sure": True, "files": False,
              "why": "", "looked": there, "mapped": there != path, "again": False}
    workspace = folder["role"] == "workspace"
    has_files = folder["kind"] == "folder" and not folder["empty"] and can_send
    files = bool(files and workspace and has_files)
    lying = next((item["path"] for item in seen["candidates"] if item["kind"] == folder["kind"] != "missing"), None)
    if files:
        result["files"] = True
        first = next((item["path"] for item in seen["candidates"] if item.get("ours") is True), None)
        if first and seen.get("ours") is not True and not result["mapped"]:
            # (the place an earlier run of this copy made, wherever it was put: that one, not a second copy)
            return {**result, "action": "map", "there": first, "again": True, "why": AGAIN}
        if usable(seen):
            ours = seen.get("ours") is True
            return {**result, "again": ours, "why": AGAIN if ours else ""}  # (made or filled there)
        own = any(item["path"] == seen["free"] and item.get("ours") is True for item in seen["candidates"])
        taken = [item["path"] for item in seen["candidates"] if item["exists"] and not item["empty"]
                 and item.get("ours") is not True]
        why = AGAIN if own else short_why(seen) + (
            f"; {printable(taken[0])} there has files, which are never mixed with its own" if taken else "")
        return {**result, "action": "map" if seen["free"] else "none", "there": seen["free"] or there, "again": own,
                "sure": bool(seen["free"]) and not result["mapped"] and (own or not seen["exists"] and not taken),
                "why": why}
    if seen["exists"] and (seen["kind"] == "file") == (folder["kind"] == "file"):
        return result  # (it is there: used as it is)
    result["why"] = short_why(seen)
    if result["mapped"]:
        # (where you said: a folder that is not there is made, your workspace's files go along)
        if folder["kind"] == "file" or seen["kind"] == "file" or seen["problem"]:
            return {**result, "action": "none", "sure": False}
        return {**result, "action": "send" if workspace and has_files else "make", "files": workspace and has_files}
    if lying:
        return {**result, "action": "map", "there": lying, "why": result["why"] + "; it lies below that HOME"}
    if folder["kind"] == "file" or not seen["free"]:
        return {**result, "action": "none", "sure": False}
    if workspace and has_files:
        return {**result, "action": "send", "there": seen["free"], "files": True}
    return {**result, "action": "make", "there": seen["free"]}


def plan(host, folders, maps, files, run, source_homes=None, can_send=True, extra=(), again=None):
    """The plan for FOLDERS on HOST: {"host", "home", "folders": [decide()'s]}; None when the host does not answer.
    MAPS: your --map pairs; EXTRA: the places typed at the question (looked at as yours, and added to the maps)."""
    answer = ask_host(host, folders, [*extra, *maps], run, source_homes, again=again)
    if answer is None:
        return None
    items = []
    for folder in folders:
        seen = answer["folders"].get(folder["path"])
        if seen is not None:
            items.append({**decide(folder, seen, files, can_send), "looked": moved(folder["path"], maps)})
    return {"host": host, "home": answer["home"], "folders": items}


def open_items(found):
    return [item for item in found["folders"] if item["action"] != "same"]


def what_happens(item):
    return {"map": "its files go along" if item["files"] else "the folder that is there",
            "send": "its files go along", "make": "made there, empty: its files are not sent",
            "none": "its place there is yours to say"}[item["action"]]


def question(found, command, there):
    lines = [f"sandbox-ai session {command}: where its folders go on {there}:"]
    for number, item in enumerate(open_items(found), 1):
        lines.append(f"  {number}  {printable(item['path'])} -> {printable(item['there']) if item['action'] != 'none' else '?'}"
                     f"  ({what_happens(item)}; {item['why']})")
    lines.append("Enter: as shown; another folder there: N=FOLDER (one folder: FOLDER); n: nothing is "
                 f"{'moved' if command == 'move' else 'copied'} ")
    return "\n".join(lines)


def typed(answer, items):
    """(the folder meant, the place typed) of what was typed at the question; None when it is neither."""
    number, equals, path = answer.partition("=")
    if equals and number.strip().isdigit() and 1 <= int(number) <= len(items):
        item = items[int(number) - 1]
    elif len(items) == 1 or not equals:
        item, path = items[0], answer
    else:
        return None
    path = path.strip()
    return (item, path) if a_path(path) or path == "~" or path.startswith("~/") else None


def settle(found, replan, command, there, out, ask=None, terminal=False):
    """The plan FOUND agreed: asked once on a terminal (ASK(question) -> what was typed; TERMINAL), else taken when
    every folder's place is sure and said in a line each; REPLAN(extra maps) -> the plan with them (the host looks at
    a place that was typed). The plan as agreed; ValueError: declined, or not sure without a terminal - with the one
    option that says it."""
    verb = "moved" if command == "move" else "copied"
    extra = []
    for _ in range(20):
        items = open_items(found)
        if not items:
            return found
        if ask is None or not terminal:
            unsure = [item for item in items if not item["sure"]]
            if unsure:
                lines = [f"nothing was {verb}: where these folders go on {there} is yours to say:"]
                for item in unsure:
                    lines.append(f"  {printable(item['path'])}: {item['why']}"
                                 + (f" - e.g. --map {printable(item['path'])}={printable(item['there'])}"
                                    if item["action"] != "none" else f" - --map {printable(item['path'])}=PATH"))
                raise ValueError("\n".join(lines))
            for item in items:
                out(f"sandbox-ai session {command}: {printable(item['path'])} goes to {printable(item['there'])} on "
                    f"{there} ({what_happens(item)}; {item['why']})")
            return found
        said = ask(question(found, command, there))
        said = "n" if said is None else str(said).strip()
        if said.lower() in ("", "y", "yes", "j", "ja"):
            if any(item["action"] == "none" for item in items):
                continue  # (a place is still to be said)
            return found
        if said.lower() in ("n", "no", "nein", "q"):
            raise ValueError(f"nothing was {verb} (declined)")
        chosen = typed(said, items)
        if chosen is None:
            continue
        item, path = chosen
        if path.startswith("~") and found.get("home"):
            path = found["home"].rstrip("/") + path[1:]
        extra = [(local, remote) for local, remote in extra if local != item["path"]] + [(item["path"], path)]
        again = replan(extra)
        if again is None:
            raise ValueError(f"nothing was {verb}: {there} did not answer where its folders can lie")
        found = again
    raise ValueError(f"nothing was {verb}: no answer that names a folder")


def agreed(found):
    """(the --map values, whether its workspace's files go along, the folders to make there) of the plan agreed."""
    maps = [f"{item['path']}={item['there']}" for item in found["folders"] if item["there"] != item["looked"]]
    send = any(item["files"] and item["role"] == "workspace" for item in found["folders"])
    make = [item["there"] for item in found["folders"] if item["action"] == "make"]
    return maps, send, make


def arrange(s, host, folders, maps, files, run, command, there, out, ask=None, terminal=None, source_homes=None,
            plan_only=False, can_send=True, again=None):
    """The whole of it for a copy or move of a session to HOST: planned (plan), agreed (settle), the folders that
    are only made made there. (the --map values to add, whether its workspace's files go along, the plan as JSON
    data); (None, FILES, None) when the host does not answer where folders can lie. PLAN_ONLY: nothing is asked or
    made - the plan for the app and the web interface. ValueError as settle's."""
    pairs = s.parse_maps([value for value in maps if "=" in str(value)])
    replan = lambda extra: plan(host, folders, pairs, files, run, source_homes, can_send, extra, again)  # noqa: E731
    found = replan([])
    if found is None:
        return None, files, None
    if plan_only:
        return [], files, found
    if terminal is None:
        terminal = ask is not None or s.launcher().FIXES.on_terminal()
    if ask is None and terminal:
        def ask(text):
            sys.stderr.write(text)
            sys.stderr.flush()
            return sys.stdin.readline() or None
    found = settle(found, replan, command, there, out, ask, terminal)
    for item in found["folders"]:
        if item.get("again") and item["action"] == "same":  # (nothing to ask: said, as every place that is taken)
            out(f"sandbox-ai session {command}: {printable(item['path'])} goes to {printable(item['there'])} on "
                f"{there} again ({AGAIN})")
    add, send, make = agreed(found)
    if make:
        answer = ask_host(host, [], [], run, source_homes, make=make)
        for path, why in ((answer or {}).get("not_made") or {}).items():
            raise ValueError(f"{printable(path)} could not be made on {there}: {why}")
    return add, bool(files or send), found


# --- a session of that name there -------------------------------------------------------------------------------------------

def session_there(host, name, run):
    """The state of the session NAME on HOST ("running", "stopped", "paused" ...; `session status NAME --json`
    there), "" when it has none of that name, None when it does not say (an older sandbox-ai, no connection)."""
    try:
        status, stdout, stderr = run(host, ["session", "status", name, "--json"], timeout=SECONDS)
    except (OSError, TypeError, ValueError):
        return None
    if status != 0:
        return "" if "No session named" in f"{stderr or ''}{stdout or ''}" else None
    try:
        found = json.loads(stdout)
    except (TypeError, ValueError, RecursionError):
        return None
    state = found.get("state") if isinstance(found, dict) else None
    return state if isinstance(state, str) and state else None


def duplicate_there(s, host, name, new_name, run, maps=(), with_workspace=False, checkpoints=True,
                    include_caches=False, include_secrets=False, grant=False, yes=False):
    """`session copy HOST:NAME HOST`: a second session on the host it is on is its duplicate there - on a terminal
    offered once (under NEW_NAME, else the first NAME-2, NAME-3 ... that host has no session of) and run right here
    (`sandbox-ai hosts run HOST -- session duplicate NAME NEW`, with the copy's state options); its exit status, None
    when nobody was asked or it was declined (the refusal stands) - dead-end round R12, as session copy NAME local."""
    new = new_name
    if not new:
        for number in range(2, 30):
            candidate = f"{name}-{number}"
            if re.fullmatch(s.SESSION_NAME, candidate) and session_there(host, candidate, run) in ("", None):
                new = candidate
                break
    if not new or not re.fullmatch(s.SESSION_NAME, new):
        return None
    command = ["sandbox-ai", "hosts", "run", host, "--", "session", "duplicate", name, new,
               *[word for value in maps for word in ("--map", value)],
               *(["--with-workspace"] if with_workspace else []), *([] if checkpoints else ["--no-checkpoints"]),
               *(["--include-caches"] if include_caches else []), *(["--include-secrets"] if include_secrets else []),
               *(["--grant-approvals"] if grant else []), *(["--yes"] if yes else [])]
    return s.launcher().FIXES.step_offered(f"{printable(host)} is where the session is: a second session there is a "
                                           f"duplicate - make it as {printable(new)}", command)


def settle_name(s, host, name, replace, run, command, there, out, ask=None, terminal=None):
    """A session NAME on HOST already, before anything is sent: (its name there, whether that one is replaced).
    Asked once on a terminal - r: replaced (deleted there first, its HOME there too), a name typed: this one's name
    there, c or Enter: nothing is done -; without a terminal it ends here, with both ways named. One that runs there
    and is replaced (your --replace, or the answer) is stopped there first. ValueError: declined, not sure, or it
    could not be stopped."""
    verb = "moved" if command == "move" else "copied"
    state = session_there(host, name, run)
    if not state:
        return name, replace  # (none of that name there, or it cannot be told: the import there has the last word)
    shown = printable(name)
    if not replace:
        if terminal is None:
            terminal = ask is not None or s.launcher().FIXES.on_terminal()
        if not terminal:
            raise ValueError(f"nothing was {verb}: {there} has a session {shown} already ({printable(state)}): choose "
                             "another name there (--as NAME), or replace it (--replace: it is deleted there first, "
                             "its HOME there too)")
        if ask is None:
            def ask(text):
                sys.stderr.write(text)
                sys.stderr.flush()
                return sys.stdin.readline() or None
        for _ in range(10):
            said = ask(f"sandbox-ai session {command}: {there} has a session {shown} already ({printable(state)}"
                       + ("; it runs: stopped first" if state != "stopped" else "") + "). [r]eplace it (deleted "
                       "there first, its HOME there too), another name for this one there (type it), or [c]ancel "
                       "(Enter): ")
            said = "" if said is None else str(said).strip()
            if said.lower() in ("", "c", "cancel", "n", "no"):
                raise ValueError(f"nothing was {verb} (declined)")
            if said.lower() in ("r", "replace"):
                replace = True
                break
            if re.fullmatch(s.SESSION_NAME, said) and session_there(host, said, run) == "":
                return said, False
            out(f"sandbox-ai session {command}: {printable(said)[:60]} is no session name, or is taken on {there} too")
        else:
            raise ValueError(f"nothing was {verb}: no answer")
    if state != "stopped":
        status, stdout, stderr = run(host, ["stop", name], timeout=300)
        if status != 0:
            last = printable((stderr or stdout or "").strip().splitlines()[-1:] or [""])[:300]
            raise ValueError(f"nothing was {verb}: the session {shown} on {there} runs and could not be stopped "
                             f"(exit {status}): {last}")
        out(f"sandbox-ai session {command}: {shown} stopped on {there} (it is replaced)")
    return name, True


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
