"""A part of files_page.py (see FILES_PAGE_PARTS: the parts run in its namespace, in order, as if their text stood in it). The helpers of the page (places, folder identities, listings, entries, what is handed out), the models and Clip, DropPlan and Chosen."""
from __future__ import annotations


ROOT_KINDS = {
    "run": N_("Running sandbox {name}: workspace"), "run-home": N_("Running sandbox {name}: HOME"),
    "session": N_("Session {name}: workspace"), "session-home": N_("Session {name}: HOME"),
    "project": N_("Current project"), "started-in": N_("Folder the app was started in"),
    "other": N_("Chosen folder"),
}
KINDS = {"dir": N_("folder"), "file": N_("file"), "link": N_("symbolic link"), "other": N_("special file")}
COLUMNS = (N_("Name"), N_("Type"), N_("Size"), N_("Modified"), N_("Points to (not followed)"), N_("Owner"),
           N_("Mode"))
LINK_COLUMN = 4
PROGRESS_INTERVAL = 250  # ms
PROJECT_FILE = ".sandbox-ai.json"  # the project file Edit project file… opens (launcher.CONFIG_NAME)
PROJECT_FILE_KEY = "Ctrl+Shift+J"  # (J for JSON: the keyboard's way to the project file's editor)
ROOTS_TIMEOUT = 60  # s: the folders of the sandboxes are waited for no longer (refresh_roots: then said, and the folders chosen alone)
SANDBOX_PATHS_FRESH = 2.0  # s: the running sandboxes' paths read this lately are not read again for Copy path in the sandbox
BROWSER_TARGETS_FRESH = 5.0  # s: the running sessions' browsers (Open in the session's browser) are read again after this
# What a browser runs as a page (Open in the system browser says so in the status line: it runs outside the sandbox, in the
# human's own profile).
PAGE_SUFFIXES = (".html", ".htm", ".xhtml", ".xht", ".shtml", ".svg")
# THE set "Open in the system browser" hands to the system (QDesktopServices: the program the system has for the file):
# what a browser renders - pages, images, PDF, text and the web's text formats (JSON, XML, CSS, JS), sound and video
# a browser plays - and nothing a system program would run or install (.command and .terminal in Terminal, .jar, .pkg,
# .dmg, scripts, apps). Also only a plain file (files.is_plain_file: regular, no executable or set-ID bit).
BROWSER_FILE_SUFFIXES = PAGE_SUFFIXES + (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp", ".ico", ".apng",  # images
    ".pdf",
    ".txt", ".text", ".log", ".csv", ".json", ".xml", ".css", ".js", ".mjs",  # text, shown as text
    ".mp3", ".wav", ".ogg", ".oga", ".opus", ".flac", ".m4a", ".aac",  # sound
    ".mp4", ".m4v", ".webm", ".ogv")  # video
# A folder is listed in a thread (a slow or hung file system never holds up the window), its rows made there too; it
# shows when it comes (a fast folder at once). Still on its way after LIST_WAIT ms: the pane says so.
LIST_WAIT = 1500
LIST_TIMEOUT = 120  # s: a listing that never comes back is given up (the pane says so)
# A pane's listings still on their way after LIST_SLOW s (a file system that hangs: they may never end): past LIST_STUCK
# of them no other folder is listed until one has come (Pane.not_listed) - each folder of a hung mount typed or chosen
# left one more thread waiting for good. (This machine's only: a remote system's request without an answer ends its
# connection, and every listing with it.)
LIST_STUCK = 4
LIST_SLOW = 1.5
# A drop onto a chooser goes where a place or recent folder is chosen after it, once the pane shows that folder - not
# later than PENDING_DROP_WAIT s after it was chosen (a host that connects slowly: the drop is not made unasked later).
PENDING_DROP_WAIT = 60
# Files dropped onto an editor open each in an editor of its own: at most so many at once.
EDITOR_DROP_LIMIT = 10
DRAG_EVENTS = (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.DragLeave, QEvent.Type.Drop)
# The first two rows of every folder (never the name of an entry, never selected): the folder shown and the one above.
HERE, UP = ".", ".."
# What a drag between the panes and the page's clipboard carry besides the paths: a token of this app's own (what was
# dragged or copied is kept in the page, never read back from the data, which another program could forge).
MIME = "application/x-sandbox-ai-app-files"
# The widths the columns start with (fitted to rows of this kind before the first folder is shown): a folder with
# longer texts makes a column wider, never narrower again, so the columns do not jump from folder to folder.
SEED_ROW = ("a-file-name-of-some-length.txt", "", "1023.9 KiB", "2026-12-31 23:59", "→ ../a/link/target",
            "username:groupname", "drwxrwxrwx 0777")
RECENT = 15  # folders a pane's Recent menu offers
RECENT_KEY = "files-recent-host"  # the host pane's recent folders in the app's state (state.json)
# Seconds a host of sandbox-ai's has to list its sandboxes' folders (FilesPage.read_host_folders).
HOST_FOLDERS_WAIT = 20
# Where a pane lists besides a sandbox's folders (the data of its chooser's entries; never a path beginning with "/":
# that is a sandbox's folder of this machine): this machine, one of sandbox-ai's hosts by name (connected
# over SSH when chosen: FilesPage.connect_host), or a remote system connected with SSH… (its RemoteRoot.key, ssh://...).
LOCAL = "local:"
HOST_PREFIX = "host:"
# A folder of a sandbox or session on one of sandbox-ai's hosts (the left chooser, FilesPage.host_sections): on:NAME:/path,
# opened over that host's connection (connect_host) starting in that folder - read with one call per host
# (backend.host_file_roots: `sandbox-ai list --folders --json` there), never a path of this machine (folder_sources).
HOST_FOLDER = "on:"
LOCAL_HOST = "local"  # this machine as the page's host filter names it (host_choice.LOCAL: whose sandboxes are offered)
# The chooser's headings (This machine's sandboxes, Hosts, a host's sandboxes, Remote systems): items of their own,
# neither enabled nor selectable, marked with this role (the context menu shows them as its sections).
HEADING_ROLE = Qt.ItemDataRole.UserRole + 1


def is_place(data):
    """Whether the chooser's DATA is a place (this machine, a host, a remote system) rather than a sandbox's folder."""
    return isinstance(data, str) and (data == LOCAL or data.startswith(HOST_PREFIX) or data.startswith("ssh://"))


def host_folder(name, path):
    """The chooser's data of the folder PATH of a sandbox on sandbox-ai's host NAME."""
    return f"{HOST_FOLDER}{name}:{path}"


def host_folder_parts(data):
    """(host name, absolute path) of a chooser's DATA made by host_folder, else None."""
    if not isinstance(data, str) or not data.startswith(HOST_FOLDER):
        return None
    name, separator, path = data[len(HOST_FOLDER):].partition(":")
    return (name, path) if separator and name and path.startswith("/") else None


def host_of(data):
    """Whose the chooser's entry DATA is, as the page's host filter names hosts: LOCAL_HOST for this machine and its
    sandboxes' folders, a host's name for sandbox-ai's host and the folders of its sandboxes, None for another remote
    system (SSH…) or nothing."""
    if not isinstance(data, str):
        return None
    if data == LOCAL or data.startswith("/"):
        return LOCAL_HOST
    if data.startswith(HOST_PREFIX):
        return data[len(HOST_PREFIX):]
    folder = host_folder_parts(data)
    return folder[0] if folder is not None else None


# macOS's file systems ignore the case of names (APFS also their Unicode normalisation; HFS+ stores NFD): /users/me/ws
# is the folder /Users/me/ws there. Whether a folder lies in a sandbox's is decided with names folded so (in the safe
# direction: on a volume that tells cases apart, a folder of another case counts as the agent's too).
FOLDED_PATHS = sys.platform == "darwin"
# macOS: Cmd+Backspace deletes what is selected, as in the Finder (asked first, as F8 and Delete; it went up a folder,
# as Backspace) - Qt names the Cmd key Ctrl there.
MACOS = sys.platform == "darwin"


def root_title(kind, label, path):
    template = ROOT_KINDS.get(kind, "Chosen folder")
    return f"{tr(template, name=printable(label))}  ({printable(path)})"


def with_lines(roots, entry_of):
    """The chooser's entries of the sandboxes' folders, ENTRY_OF(kind, label, path) of each of ROOTS ([(kind, label,
    path)]), in three groups with a line (None) between them: the sandboxes that run now - A-Z by name, each with its
    workspaces and HOME -, those that are kept (sessions that do not run), A-Z, then the other folders (the current
    project, the folder the app was started in, one chosen) as they were. A session of the name of a running sandbox
    runs too."""
    from .widgets import session_order
    kinds = ("run", "run-home", "session", "session-home")
    running_names = {label for kind, label, _path in roots if kind in ("run", "run-home")}
    entries = [(entry_of(*root), entry_of(*root), root[1] in running_names, root[1]) for root in roots
               if root[0] in kinds]
    running, kept, _others = session_order(entries)
    found = []
    for group in ([entry[1] for entry in running], [entry[1] for entry in kept],
                  [entry_of(*root) for root in roots if root[0] not in kinds]):
        if group and found:
            found.append(None)
        found += group
    return found


def host_relative(path):
    """PATH (absolute, without links) relative to the host's Root("/")."""
    return os.path.normpath(path).lstrip("/")


def below(path, folder, folded=False):
    """Whether PATH is FOLDER or lies in it (FOLDED: compared as FOLDED_PATHS says the file system compares names)."""
    if folded and FOLDED_PATHS:
        path, folder = (unicodedata.normalize("NFC", text).casefold() for text in (path, folder))
    folder = folder.rstrip("/") or "/"
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def folder_identity(path):
    """(st_dev, st_ino) of the folder PATH itself (never through a link), or None."""
    try:
        info = os.stat(path, follow_symlinks=False)
    except (OSError, ValueError):
        return None
    return (info.st_dev, info.st_ino) if stat.S_ISDIR(info.st_mode) else None


def folder_identities(folders):
    """{(st_dev, st_ino): folder} of FOLDERS (the sandboxes' folders that are there) - in a thread; each read in one of
    its own and waited for RESOLVE_WAIT at most (looked_up: on a file system that hangs, the identity read last)."""
    found = {}
    for folder in folders:
        if not str(folder).startswith("/"):  # (a remote system's key in the chooser, ssh://...: no folder here)
            continue
        identity = looked_up(("identity", str(folder)), lambda folder=folder: folder_identity(folder), RESOLVE_WAIT)
        if identity is not None:
            found.setdefault(identity, folder)
    return found


# The identities of the sandboxes' folders seen (FilesPage.keep_identities) are kept in the app's state across restarts
# (a sandbox's folder moved or renamed on this machine stays the agent's): [st_dev, st_ino, folder, day last seen] each;
# one not seen for KEPT_DAYS (the folder is gone - its inode may be a folder of the human's one day - or was not visited
# since) is dropped, and at most KEPT_IDENTITIES are kept (those seen last).
IDENTITIES_KEY = "files-agent-folders"
KEPT_DAYS = 90
KEPT_IDENTITIES = 200


def today():
    """The day (since 1970) - what the kept identities' days count in."""
    return int(time.time() // 86400)


def kept_identities():
    """({(st_dev, st_ino): folder}, {(st_dev, st_ino): day seen}) kept in the app's state (IDENTITIES_KEY): those seen
    within KEPT_DAYS, at most KEPT_IDENTITIES, those seen last; anything else in it is dropped."""
    kept = app_state.current()
    values = kept.get(IDENTITIES_KEY, [], list) if kept is not None else []
    found, oldest = [], today() - KEPT_DAYS

    def number(value):
        return isinstance(value, int) and not isinstance(value, bool) and value >= 0
    for value in values:
        if isinstance(value, list) and len(value) == 4 and number(value[0]) and number(value[1]) and \
                isinstance(value[2], str) and number(value[3]) and value[3] >= oldest:
            found.append(((value[0], value[1]), value[2], value[3]))
    found.sort(key=lambda item: -item[2])  # (stable: the order kept for those of one day)
    identities, days = {}, {}
    for identity, folder, day in found:
        if identity not in identities and len(identities) < KEPT_IDENTITIES:
            identities[identity], days[identity] = folder, day
    return identities, days


RESOLVE_WAIT = 0.3  # s: a folder's real path or identity is waited for no longer (a mount that hangs)
AGAIN_WAIT = 0.05  # s: ... when another thread reads it already (it may hang: the value read last then)
_looked, _looking, _looking_lock = {}, {}, threading.Lock()  # looked_up's values read last, and those on their way


def looked_up(key, read, wait, again=AGAIN_WAIT):
    """READ()'s value for KEY (a folder's real path, its identity), read in a thread of its own and waited for WAIT s
    at most - AGAIN s when another one reads it already: on a file system that hangs (sshfs whose server went away,
    NFS) the value read last for KEY (None: none yet) until it answers, one thread for KEY at a time. Read where it was
    needed - on the GUI thread, then in the listings' and the jobs' threads - one such folder held up the whole window,
    then every listing of the host pane (never shown), every copy (never ended, Cancel could not end it) and the list
    of folders, also where they had nothing to do with it."""
    with _looking_lock:
        running = _looking.get(key)
        mine = running is None
        if mine:
            running = _looking[key] = threading.Event()
    if mine:
        def run():
            try:
                _looked[key] = read()
            except (OSError, ValueError):
                pass
            finally:
                with _looking_lock:
                    _looking.pop(key, None)
                running.set()
        threading.Thread(target=run, name="files-look-up", daemon=True).start()
    running.wait(wait if mine else again)
    return _looked.get(key)


def given_path(path):
    """PATH as given (~ expanded, made absolute, normalised) - no file system asked."""
    return os.path.normpath(os.path.abspath(os.path.expanduser(str(path))))


def read_real(path):
    """The real path of PATH (~ expanded): what looked_up reads in its thread."""
    return os.path.realpath(os.path.expanduser(str(path)))


def real_folder(path, wait=RESOLVE_WAIT):
    """os.path.realpath of the folder PATH (a project's, one chosen with Other folder…) for the GUI thread: as it was
    read last (resolve_folders, in a thread), else read in a thread and waited for WAIT s at most (looked_up). On a
    file system that hangs PATH as given (given_path) until it answers - later calls get that at once."""
    path = str(path)
    found = _looked.get(("real", path))
    if found is not None:
        return found
    return looked_up(("real", path), lambda: read_real(path), wait, again=0) or given_path(path)


def resolve_folders(listed, known):
    """(the sandboxes' folders, their identities): LISTED (the chooser's: real paths already) and KNOWN (projects and
    folders chosen, as given) read on the file system - in a thread (Pane.list, Pane.refresh_roots, the jobs), each
    waited for RESOLVE_WAIT at most (looked_up: one on a file system that hangs as read last, or as given)."""
    real = [looked_up(("real", str(path)), lambda path=path: read_real(path), RESOLVE_WAIT) or given_path(path)
            for path in known]
    folders = list(dict.fromkeys([*listed, *real]))
    return folders, folder_identities(folders)


def holding_folder(path, folders, identities=None):
    """Where PATH (absolute) lies in one of FOLDERS: the outermost of them that holds it by name (below(), folded), else
    the outermost folder on PATH's way that is one of them itself (IDENTITIES: folder_identities(FOLDERS)) - reached
    under another path: a bind mount of a sandbox's folder (mount --bind ~/ws /mnt/ws), macOS's firmlinks
    (/System/Volumes/Data/Users/...). By name alone, /mnt/ws was the host's own: the agent's files kept their
    executable bits when copied from there, and its links were followed. The path of that folder on PATH's way, or
    None."""
    by_name = [folder for folder in folders if below(path, folder, folded=True)]
    if by_name:
        return min(by_name, key=lambda folder: len([part for part in folder.split("/") if part]))
    if not identities:
        return None
    current = "/"
    for part in [part for part in path.split("/") if part]:
        current = posixpath.join(current, part)
        identity = folder_identity(current)
        if identity is None:
            return None  # (not there, or a link: nothing below it is reached through it here)
        if identity in identities:
            return current
    return None


def through_link(path, folders, identities, limit=40):
    """Whether the absolute host PATH (as typed or given: not resolved) is resolved through a symbolic link that lies
    in one of the sandboxes' FOLDERS (holding_folder, IDENTITIES: also one reached under another path) - whatever leads
    there (a link to the sandbox's folder itself, a link of the host's to a link of the agent's). LIMIT: links followed
    at most (a loop counts as through one). File-system calls: for a thread (FilesPage.through_sandbox_link)."""
    components, current, followed = [part for part in path.split("/") if part not in ("", ".")], "/", 0
    while components:
        part = components.pop(0)
        if part == "..":
            current = os.path.dirname(current) or "/"
            continue
        here = os.path.join(current, part)
        if not os.path.islink(here):
            current = here
            continue
        if holding_folder(here, folders, identities) is not None:
            return True
        followed += 1
        try:
            target = os.readlink(here)
        except OSError:
            return False
        if followed > limit:
            return True
        components = [p for p in target.split("/") if p not in ("", ".")] + components
        current = "/" if target.startswith("/") else current
    return False


UNKNOWN = object()  # (sandbox_holding: not known - what was looked at did not answer)


# s: file-system calls the GUI thread needs (where a typed path or a link leads, whether a host folder lies in a
# sandbox's) are made in a thread and waited for no longer - on a file system that hangs (sshfs whose server went away,
# a hard NFS mount) they held up the whole window, for good
ANSWER_WAIT = 0.5
_answering, _answering_lock = {}, threading.Lock()  # answered's looks on their way, by KEY


def answered(work, wait=None, key=None):
    """(True, WORK()) - WORK (file-system calls for the GUI thread) run in a thread and waited for WAIT s
    (ANSWER_WAIT) at most; (False, None) when it is not done by then: the caller takes what is safe (as an agent's,
    refused). WORK's OSError or ValueError is raised here. KEY (what WORK looks at, with everything it is given): while
    a look of that KEY is still on its way (it did not answer in time: a file system that hangs), it is waited for
    AGAIN_WAIT, never started anew - every F5, Properties or path typed again on a hard NFS mount left one more thread
    waiting for good, and held up the window for WAIT again."""
    with _answering_lock:
        running = _answering.get(key) if key is not None else None
        mine = running is None
        if mine:
            running = ({}, threading.Event())
            if key is not None:
                _answering[key] = running
    box, finished = running
    if mine:
        def run():
            try:
                box["result"] = work()
            except (OSError, ValueError) as exc:
                box["error"] = exc
            finally:
                with _answering_lock:
                    if key is not None and _answering.get(key) is running:
                        _answering.pop(key, None)
                finished.set()
        threading.Thread(target=run, name="files-answer", daemon=True).start()
    wait = ANSWER_WAIT if wait is None else wait
    if not finished.wait(wait if mine else min(wait, AGAIN_WAIT)):
        return False, None
    if "error" in box:
        raise box["error"]
    return True, box.get("result")


def answer_key(*given):
    """answered's KEY of a look at GIVEN (paths, the sandboxes' folders, their identities), lists and dicts as
    tuples."""
    def frozen(value):
        if isinstance(value, dict):
            return tuple(sorted((frozen(item), frozen(other)) for item, other in value.items()))
        if isinstance(value, (list, tuple)):
            return tuple(frozen(item) for item in value)
        return value
    return frozen(given)


def relative_to(path, folder):
    """PATH relative to the FOLDER that holds it (below(path, folder, folded=True)), by their components: on macOS the
    two may differ in letter case (/users/me/ws typed, /Users/me/ws known), and os.path.relpath made that
    "../../../users/me/ws/a"."""
    inner, outer = [part for part in path.split("/") if part], [part for part in folder.split("/") if part]
    return "/".join(inner[len(outer):]) or "."


def shell_quoted(path):
    """PATH quoted for a shell (Copy quoted for the shell): shlex.quote; a path with control characters (or bytes that
    are no UTF-8) as $'...' with those as \\x escapes - it names the file exactly, and no line break or escape
    sequence reaches the terminal it is pasted into (quoted as shown, escaped, it named another file)."""
    if path.isprintable():
        return shlex.quote(path)
    quoted = []
    for character in path:
        code = ord(character)
        if 0xDC80 <= code <= 0xDCFF:  # (a byte that is no UTF-8: os.fsdecode's surrogate)
            quoted.append(f"\\x{code - 0xDC00:02x}")
        elif not character.isprintable():
            quoted.extend(f"\\x{byte:02x}" for byte in character.encode("utf-8", "surrogatepass"))
        elif character in "\\'":
            quoted.append("\\" + character)
        else:
            quoted.append(character)
    return "$'" + "".join(quoted) + "'"


def browser_shows(name):
    """Whether the file NAME is of a kind a browser renders (BROWSER_FILE_SUFFIXES), by its name's end."""
    return isinstance(name, str) and name.lower().endswith(BROWSER_FILE_SUFFIXES)


def system_open(url):
    """URL handed to the system (its default program for it: the browser for a page); whether it was taken. Apart so that
    a test can stand in for it."""
    return QDesktopServices.openUrl(url)


def file_url(path):
    """The file URL of the local PATH with its bytes as they are (percent-encoded): QUrl.fromLocalFile takes a QString,
    which drops what is no UTF-8 (os.fsdecode's surrogates) - the URL of a\\xffb named ab, another file."""
    from urllib.parse import quote
    return QUrl.fromEncoded(b"file://" + quote(os.fsencode(path), safe="/").encode("ascii"))


def local_path(url):
    """The local path a file URL names, its bytes as they are (see file_url: url.toLocalFile() dropped what is no
    UTF-8), or None for another URL - and for one of another host (file://host/path: Qt's toLocalFile made it
    //host/path, which named the local /host/path). file://localhost/... is a local path."""
    from urllib.parse import unquote_to_bytes
    if not url.isLocalFile() or url.host() not in ("", "localhost"):
        return None
    return os.fsdecode(unquote_to_bytes(url.path(QUrl.ComponentFormattingOption.FullyEncoded)))


def same_root(one, other):
    """Whether the Roots ONE and OTHER are the same folder: a remote system's only itself (its "/" is not this
    machine's, nor another remote system's), this machine's by path and kind."""
    if getattr(one, "remote", False) or getattr(other, "remote", False):
        return one is other
    return (one.path, one.sandbox) == (other.path, other.sandbox)


def same_connection(one, other):
    """Whether ONE and OTHER are folders of one remote system's connection (a move there is a rename)."""
    return getattr(one, "remote", False) and getattr(other, "remote", False) and \
        getattr(one, "sftp", None) is getattr(other, "sftp", 0)


def item_text(root, relative):
    """The path of RELATIVE of ROOT as shown: user@host:/path for a remote system's, else this machine's path."""
    if getattr(root, "remote", False):
        return root.display(relative)
    return os.path.join(root.path, relative) if relative else root.path


def user_name(uid):
    try:
        return pwd.getpwuid(uid).pw_name
    except (KeyError, OverflowError):
        return str(uid)


def group_name(gid):
    try:
        return grp.getgrgid(gid).gr_name
    except (KeyError, OverflowError):
        return str(gid)


def owner_text(entry, ranges):
    """user:group; an ID a rootless Podman sandbox used (a subordinate ID of the user's) is marked."""
    if entry.uid < 0:
        return ""
    if any(first <= entry.uid < first + count for first, count in ranges):
        who = tr("{uid} (a sandbox's)", uid=entry.uid)
    else:
        who = user_name(entry.uid)
    return f"{printable(who)}:{printable(group_name(entry.gid))}"


def entry_rows(entries, ranges, untrusted, numeric=False):
    """(rows, colours) of the Files table for ENTRIES (in the listing's thread: a folder may have 20,000); UNTRUSTED:
    an agent may have written there (special mode bits are marked); NUMERIC: owners as numbers (a remote system's:
    this machine's names for them would mislead)."""
    rows, colors = [], []
    # The owner's text once per user:group of this listing: the user and group databases were asked twice per entry,
    # 70 % of the time of a folder's rows (most entries of a folder share one owner).
    owners = {}
    for entry in entries:
        owner = owners.get((entry.uid, entry.gid))
        if owner is None:
            owner = owners[(entry.uid, entry.gid)] = (f"{entry.uid}:{entry.gid}" if entry.uid >= 0 else "") if \
                numeric else owner_text(entry, ranges)
        rows.append([printable(entry.name), tr(KINDS[entry.kind]),
                     files.size_text(entry.size) if entry.kind == "file" else "",
                     files.time_text(entry.mtime),
                     "→ " + printable(entry.target) if entry.kind == "link" else "",
                     owner, mode_text(entry.mode)])
        colors.append("warn" if entry.kind == "link" or entry.mode & files.SPECIAL_BITS and untrusted
                      else "muted" if entry.kind == "other" else None)
    return rows, colors


def name_collator():
    """A collator of names as the human reads them (QCollator: ICU on Linux, the system's on macOS) - letter case
    ignored; of the system's locale, or of the app's language where the locale is C/POSIX."""
    from PySide6.QtCore import QCollator, QLocale
    locale = QLocale.system()
    if locale.language() == QLocale.Language.C:
        locale = QLocale({"de": "de_DE", "pl": "pl_PL", "fi": "fi_FI"}.get(language(), "en_US"))
    collator = QCollator(locale)
    collator.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    return collator


def name_order(entries, collator=None):
    """ENTRIES (a Listing) in the order of the Name column: folders first, then the names as the locale collates them,
    letter case ignored ("b.txt" between "A.txt" and "C.txt", "é" beside "e", not after "z"), one Unicode
    normalisation as good as another (macOS: a name of HFS+'s NFD among names typed NFC); names that collate alike by
    their own text. The lists were sorted by lower() and code points (accents after "z"), and a click on Name sorted by
    the shown text alone (folders among the files)."""
    collator = collator or name_collator()
    ordered = sorted(entries, key=lambda entry: entry.name)  # (ties: by their own text - the sort below is stable)
    keys = {id(entry): collator.sortKey(unicodedata.normalize("NFC", entry.name)) for entry in ordered}
    ordered.sort(key=lambda entry: (entry.kind != "dir", keys[id(entry)]))
    result = files.Listing(ordered)
    result.truncated = getattr(entries, "truncated", False)
    return result


def entry_sorts(entries):
    """What the rows of ENTRIES (in name_order) sort by, column by column (fill's SORT; None: the cell's text): the Name
    by (a file?, its place in name_order) - FileRows keeps folders first either way -, the Size by the bytes (a folder's
    before every file's), the Modified by the time - by their texts "1.5 KiB" came before "100 B", and a time past what
    the system can say ("... s after 1970") among the dates by its digits."""
    return [[(entry.kind != "dir", index), None, entry.size if entry.kind == "file" else -1, entry.mtime, None, None,
             None] for index, entry in enumerate(entries)]


def mode_text(mode):
    return f"{stat.filemode(mode)} {stat.S_IMODE(mode):04o}" if mode else ""


def copy_name(name, number=1, folder=False):
    """The name of a copy of NAME beside it: "a (copy).txt", "a (copy 2).txt" (a FOLDER's, the whole name: "src.d
    (copy)" - it was "src (copy).d", cut at the dot as a file's extension)."""
    stem, dot, extension = name.rpartition(".")
    if not stem or "/" in extension or folder:  # no extension (".bashrc": the whole name)
        stem, dot, extension = name, "", ""
    mark = tr("copy") if number == 1 else tr("copy {number}", number=number)
    # At most the 255 bytes of a name: the stem cut shorter where the mark would not fit (the names of copies beside
    # a long name were too long - "File name too long", and nothing was pasted).
    while stem and len(os.fsencode(f"{stem} ({mark}){dot}{extension}")) > 255:
        stem = stem[:-1]
    if not stem:  # (an extension longer than the room: the whole name is cut instead)
        stem, dot, extension = name, "", ""
        while stem and len(os.fsencode(f"{stem} ({mark})")) > 255:
            stem = stem[:-1]
    return f"{stem} ({mark}){dot}{extension}"


LOCAL_GRACE = 0.5  # s: a local root's step not done by then (a hung NFS or FUSE mount) goes on in a thread
# A file of an agent's handed to another program (a drag out, the clipboard) goes as a copy in a folder of the app's own
# (handed_out_folder), never by its path in the agent's folder - the agent could turn that name into a link to a file of
# the human's before the other program read it. At most EXPORT_LIMIT bytes at once, copied within EXPORT_WAIT s (the
# window waits for it); the copies of the last EXPORT_KEPT hand-overs stay (the other program may read them later), and
# those the system clipboard names (keep_handed_out); older ones and all of them at exit are removed.
EXPORT_LIMIT = 32 << 20
EXPORT_WAIT = 2.0
EXPORT_KEPT = 8
_handed_out = {"folder": None, "made": [], "kept": None}
_handed_out_lock = threading.Lock()


def handed_out_folder():
    """A new folder (0700) of its own for one hand-over, in the app's folder of copies handed to other programs (made
    once, in the system's temporary folder: TMPDIR; removed at exit); the oldest beyond EXPORT_KEPT are removed - never
    the one the system clipboard names (keep_handed_out: each drag made one more, also one between the panes, and after
    a few the copy of a file of an agent's copied with Ctrl+C was gone - a paste in another program found nothing)."""
    import atexit
    import shutil
    import tempfile
    with _handed_out_lock:
        if _handed_out["folder"] is None or not os.path.isdir(_handed_out["folder"]):
            _handed_out["folder"] = tempfile.mkdtemp(prefix="sandbox-ai-app-handed-out-")
            _handed_out["made"] = []
            atexit.register(shutil.rmtree, _handed_out["folder"], True)
        made = tempfile.mkdtemp(dir=_handed_out["folder"])
        _handed_out["made"].append(made)
        while len(_handed_out["made"]) > EXPORT_KEPT:
            oldest = next((folder for folder in _handed_out["made"] if folder != _handed_out["kept"]), None)
            if oldest is None:
                break
            _handed_out["made"].remove(oldest)
            shutil.rmtree(oldest, ignore_errors=True)
        return made


def keep_handed_out(paths=()):
    """The hand-over folder that holds PATHS (the copies the system clipboard names now) is kept while it does
    (handed_out_folder); none: the clipboard names none of them any more."""
    with _handed_out_lock:
        folders = {os.path.dirname(path) for path in paths}
        kept = folders.pop() if len(folders) == 1 else None
        _handed_out["kept"] = kept if kept in _handed_out["made"] else None


# At most EXPORT_STUCK of within's threads at once: on a file system that hangs (a hard NFS mount, sshfs whose server
# went away) a look never ends however it is given up - every drag or Ctrl+C there left one more thread waiting for
# good.
EXPORT_STUCK = 4
_within, _within_lock = {"running": 0, "by_key": {}}, threading.Lock()


def within(work, wait, name="files-export", key=None):
    """WORK(give_up) in a thread, waited for WAIT s (the GUI thread waits): its result, or None when it failed (OSError,
    ValueError) or was not done by then - GIVE_UP() is true from then on, and WORK stops at its next look. KEY (what
    WORK looks at, answer_key): while a WORK of that KEY is still on its way, it is waited for (WAIT at most -
    AGAIN_WAIT once the one who began it gave it up), never started again; and while EXPORT_STUCK of them run, none is
    started (None at once: what needs the look is not handed out)."""
    with _within_lock:
        running = _within["by_key"].get(key) if key is not None else None
        mine = running is None
        if mine:
            if _within["running"] >= EXPORT_STUCK:
                return None
            _within["running"] += 1
            running = (threading.Event(), {}, threading.Event())
            if key is not None:
                _within["by_key"][key] = running
    abandoned, box, finished = running
    if mine:
        def run():
            try:
                box["result"] = work(abandoned.is_set)
            except (OSError, ValueError):
                box["result"] = None
            finally:
                with _within_lock:
                    _within["running"] -= 1
                    if key is not None and _within["by_key"].get(key) is running:
                        _within["by_key"].pop(key, None)
                finished.set()
        threading.Thread(target=run, name=name, daemon=True).start()
    elif abandoned.is_set():
        # (given up by the one who began it: waited for a moment only - every drag held up the window for EXPORT_WAIT)
        wait = min(wait, AGAIN_WAIT)
    if not finished.wait(wait):
        if mine:
            abandoned.set()
        return None
    return box.get("result")


# A host folder handed to other programs is looked through for a sandbox's folder (holds_agents): at most EXPORT_FOLDERS
# folders (within EXPORT_WAIT) - one bigger is not handed out.
EXPORT_FOLDERS = 20000


def holds_agents(path, folders, identities, give_up=None, limit=None):
    """Whether the host folder PATH may hold an agent's files (in a thread: export_urls): it is one of the sandboxes'
    FOLDERS, lies in one or holds one by its path (below(), folded; holding_folder: also one reached under another
    path) - or a folder in it, however deep, is one of them by its identity (IDENTITIES: a sandbox's folder moved there,
    or mounted there - a bind mount of a workspace is that folder itself, the same device and inode; one mounted
    deep inside a folder dragged out went to the other program with it). Looked through without following a link, also
    into what is mounted there, at most LIMIT (EXPORT_FOLDERS) folders and until GIVE_UP() is true: a folder not looked
    through in full - or no folder any more - counts as one that holds one."""
    if any(below(folder, path, folded=True) for folder in folders):
        return True
    if holding_folder(path, folders, identities) is not None:
        return True
    own = folder_identity(path)
    if own is None or own in identities:
        return True
    limit = EXPORT_FOLDERS if limit is None else limit
    waiting, looked = [path], 0
    while waiting:
        looked += 1
        if looked > limit or (give_up is not None and give_up()):
            return True
        try:
            with os.scandir(waiting.pop()) as found:
                for entry in found:
                    try:
                        if not entry.is_dir(follow_symlinks=False):
                            continue
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if (info.st_dev, info.st_ino) in identities:
                        return True
                    waiting.append(entry.path)
        except OSError:
            continue  # (a folder the human may not read: no program of theirs reads it either)
    return False


# At most LOCAL_STUCK local steps wait past LOCAL_GRACE at once (a file system that hangs: they never end - every
# Properties, rename or new folder there, and every one cancelled and tried again, left one more thread waiting for
# good); past them a step is refused at once, saying why.
LOCAL_STUCK = 8
_stuck_steps, _stuck_lock = {"count": 0}, threading.Lock()


def local_step(work, done, owner=None, grace=None, slow=None):
    """WORK() of a local root, then DONE(result, error) on the GUI thread. In a thread, waited for LOCAL_GRACE: done by
    then - every step on a file system that answers - DONE's result is returned at once, as before; a file system that
    hangs (NFS, FUSE) holds up the window no longer than that, DONE comes when the step ends (True returned
    meanwhile). The local steps ran on the GUI thread, and a hung mount held up the whole window. SLOW(ended): the
    step goes on as a job of the page (its busy bar, its buttons greyed out, Cancel) - ENDED(cancelled) waits for it
    (files.Cancelled once CANCELLED() is true); SLOW returns False where it cannot (then as without it). While
    LOCAL_STUCK steps still wait so, none is started: DONE gets a files.Refused at once."""
    with _stuck_lock:
        stuck = _stuck_steps["count"]
    if stuck >= LOCAL_STUCK:
        return done(None, files.Refused(tr(
            "{count} steps still wait for a file system that does not answer (one that hangs?); nothing more is "
            "started until one of them has ended.", count=stuck)))
    box, finished, state = {}, threading.Event(), {"stuck": False, "ended": False}

    def run():
        try:
            box["result"] = work()
        except BaseException as exc:  # noqa: BLE001 - handed to DONE (OSError, ValueError) or raised (anything else)
            box["error"] = exc
        finally:
            with _stuck_lock:
                state["ended"] = True
                if state["stuck"]:
                    _stuck_steps["count"] -= 1
            finished.set()
    threading.Thread(target=run, name="files-local-step", daemon=True).start()
    if finished.wait(LOCAL_GRACE if grace is None else grace):
        error = box.get("error")
        if error is not None and not isinstance(error, (OSError, ValueError)):
            raise error
        return done(box.get("result"), error)
    with _stuck_lock:
        if not state["ended"]:
            state["stuck"] = True
            _stuck_steps["count"] += 1

    def ended(cancelled=None):
        while not finished.wait(None if cancelled is None else 0.1):
            if cancelled():
                raise files.Cancelled(tr("Cancelled: the step still waits for the file system; it may still take "
                                         "effect once that answers."))
        if "error" in box:
            raise box["error"]
        return box.get("result")
    if slow is not None and slow(ended):
        return True
    background(ended, owner=owner, timeout=24 * 3600, done=done)
    return True


def on_root(root, work, done, owner=None, timeout=120):
    """WORK() for ROOT, then DONE(result, error) on the GUI thread: for a local root at once (local_step: unless its
    file system hangs), in a thread for a remote one (remote.RemoteRoot: a server that stalls never holds up the
    window - the listings' model). Returns DONE's result for a local root, True for a remote one."""
    if getattr(root, "remote", False):
        background(work, owner=owner, timeout=timeout, done=done)
        return True
    return local_step(work, done, owner)


INTERRUPT_AFTER = 2000  # ms: a remote job that has not stopped this long after Cancel has its request interrupted


class FileRows(RowModel):
    """A pane's rows: "." and ".." stay the first two rows, whatever column the list is sorted by. Neither can be
    selected (so no copy, move, delete or rename ever acts on one, Ctrl+A and a Shift+click take only entries); ".."
    at the top of a pane (UP_ENABLED False) is greyed out."""
    up_enabled = True

    @staticmethod
    def pinned(row):
        return row.index < 2 and bool(row.values) and row.values[0] in (HERE, UP)

    def sort_value(self, row, column):
        value = row.sort[column] if column == 0 and row.sort else None
        if isinstance(value, tuple):  # ((a file?, its place in name_order): the place, a number for Qt's SORT_ROLE)
            return value[1]
        return super().sort_value(row, column)

    def ordered(self, rows, column, order):
        if column == 0:
            # The Name: folders first in either direction, the names as name_order collates them (the shown text's
            # lower() put folders among the files and accents after "z").
            descending = order == Qt.SortOrder.DescendingOrder

            def key(row):
                value = row.sort[0] if row.sort else None
                if not isinstance(value, tuple):
                    return (2, 0, str(self.sort_value(row, 0)))
                return (int(value[0]), -value[1] if descending else value[1], "")
            found = sorted(rows, key=key)
        else:
            found = super().ordered(rows, column, order)
        first = sorted((row for row in found if self.pinned(row)), key=lambda row: row.index)
        return first + [row for row in found if not self.pinned(row)] if first else found

    def flags(self, index):
        # (an invalid index has the row -1; Qt asks for the flags of every cell of a selection or a sort: ~6 a row)
        at, rows = index.row(), self.rows
        if 0 <= at < len(rows):
            row = rows[at]
            if row.index < 2 and row.values and row.values[0] in (HERE, UP):  # (pinned)
                if row.values[0] == UP and not self.up_enabled:
                    return Qt.ItemFlag.NoItemFlags
                return Qt.ItemFlag.ItemIsEnabled
        return ROW_FLAGS


class FileTable(ModelTable):
    """A pane's list. A row selected and dragged further than the drag distance drags the selection (to the other
    pane, onto a folder, to other programs: FilesPage.start_drag); files dropped on it go into the folder whose row they
    are dropped on (framed while dragged over), elsewhere into the folder shown (the list framed). A click on a row
    that is part of a selection keeps the selection until the button is released (Qt's own), so several are dragged."""
    model_class = FileRows
    # Every column's edge can be dragged (the Name's too: in Stretch mode, as the long column of other tables is, it
    # could not be); the Name column is given the room the others leave when the columns are fitted (tables.py); a
    # double click on an edge fits that column to its content. Widths the human set are kept per pane across restarts
    # (state.State.table: "files", "files-right-table").
    stretch_interactive = True
    fit_steady = True  # fitted to typical rows first (Pane.seed_columns): a change of folder moves no column

    def __init__(self, headers, numeric=(), stretch=None):
        super().__init__(headers, numeric, stretch)
        # (after QTableView's own handler, which fits the column to its content: the human sized it)
        self.horizontalHeader().sectionHandleDoubleClicked.connect(self.sized_by_hand)
        self.pane = None  # set by its Pane
        self.press = None  # where the left button went down on a selected row
        self.drop_row = None  # framed while something is dragged over: a row, -1 the whole list, None nothing
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)

    def sized_by_hand(self, column):
        """COLUMN was fitted by a double click on its edge: the human's width from now on (and kept)."""
        from .state import sized_by_hand
        sized_by_hand(self, column)
        remember = getattr(self, "remember_state", None)
        if remember is not None:
            remember(True)

    # -- dragging out --

    def mousePressEvent(self, event):  # noqa: N802
        self.press = None
        super().mousePressEvent(event)
        modifiers = event.modifiers() & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier)
        index = self.indexAt(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and not modifiers and index.isValid() and \
                self.selectionModel().isRowSelected(index.row()):
            self.press = event.position().toPoint()

    def mouseMoveEvent(self, event):  # noqa: N802
        if self.press is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if (event.position().toPoint() - self.press).manhattanLength() >= QApplication.startDragDistance():
                self.press = None
                self.setState(QAbstractItemView.State.NoState)  # (the drag takes the button's release)
                if self.pane is not None:
                    self.pane.page.start_drag(self.pane)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        self.press = None
        super().mouseReleaseEvent(event)

    # -- dropping in --

    def plan(self, event):
        if self.pane is None:
            return None
        return self.pane.page.drop_plan(self.pane, event.mimeData(), event.position().toPoint(), event.modifiers())

    def dragEnterEvent(self, event):  # noqa: N802
        mime = event.mimeData()
        if self.pane is None or not (mime.hasFormat(MIME) or mime.hasUrls()):
            event.ignore()
            return
        plan = self.plan(event)
        self.show_drop(plan)
        if plan is not None and not plan.refused:
            event.setDropAction(plan.action)
        event.accept()  # (also where it cannot be dropped yet: the moves over the list follow)

    def dragMoveEvent(self, event):  # noqa: N802
        plan = self.plan(event)
        self.show_drop(plan)
        if plan is None or plan.refused:
            event.ignore()  # (the "no" cursor; the status line says why: drop_hint)
            return
        event.setDropAction(plan.action)
        event.accept()

    def dragLeaveEvent(self, event):  # noqa: N802
        self.show_drop(None)
        event.accept()

    def dropEvent(self, event):  # noqa: N802
        plan = self.plan(event)
        self.show_drop(None)
        if plan is None or plan.refused:
            if plan is not None:
                self.pane.page.refuse_drop(plan)
            event.ignore()
            return
        self.pane.page.drop_taken = True
        event.setDropAction(plan.action)
        event.accept()
        # After the drop has ended (a question asked inside a drop handler would hold up the program it came from).
        widgets.single_shot(0, self, lambda: self.pane.page.run_drop(plan))

    def show_drop(self, plan):
        row = None if plan is None else plan.row
        if row != self.drop_row:
            self.drop_row = row
            self.viewport().update()
        if self.pane is not None:
            self.pane.page.drop_hint(plan)

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        if self.drop_row is None:
            return
        if self.drop_row >= 0:
            rect = self.visualRect(self.model().index(self.drop_row, 0))
            rect.setLeft(0)
            rect.setRight(self.viewport().width() - 1)
        else:
            rect = self.viewport().rect()
        painter = QPainter(self.viewport())
        pen = QPen(self.palette().color(QPalette.ColorRole.Highlight))
        pen.setWidth(2)
        painter.setPen(pen)
        painter.drawRect(rect.adjusted(1, 1, -1, -1))
        painter.end()


class Clip:
    """Items of one pane's folder that were copied, cut or dragged: ROOT and [(name, relative path, name in the target
    or None)]; UNTRUSTED when an agent may have written them; FOLDER_TEXT where they are (shown). TOKEN: what the
    clipboard or the drag carries to find them again."""

    def __init__(self, root, items, untrusted, folder_text, cut=False):
        self.token = secrets.token_hex(16)
        self.root, self.items, self.untrusted, self.folder_text, self.cut = root, items, untrusted, folder_text, cut
        self.problems = []  # what was refused before (host_items)
        self.folders = frozenset()  # the names among them that were folders (copy_items: a copy beside, copy_name)
        self.files = frozenset()  # the names among them that were plain files (a drag: what an editor opens)

    def owns(self, mime):
        return mime is not None and mime.hasFormat(MIME) and bytes(mime.data(MIME)).decode("ascii", "replace") == \
            self.token


class DropPlan:
    """What a drop at one place does: copy or move (ACTION) CLIP's items, or copy the host PATHS, into TARGET_DIR of
    PANE; ROW is framed (-1: the list, None: no row). REFUSED: why nothing can be dropped there (the drop is not taken,
    the "no" cursor shows, the status line says it). PLACE: where it was dragged over - None the list, "path" the path
    bar (into the folder shown), "chooser" the chooser (where it goes is chosen after the drop:
    FilesPage.chooser_drop)."""

    def __init__(self, pane, target_dir, row, action, clip=None, paths=(), refused=None, place=None):
        self.pane, self.target_dir, self.action, self.clip, self.paths = pane, target_dir, action, clip, list(paths)
        self.row, self.refused, self.place = None if refused else row, refused, place

    @property
    def move(self):
        return self.action == Qt.DropAction.MoveAction

    def text(self):
        if self.refused:
            return tr("Cannot drop here: {why}", why=self.refused)
        count = len(self.clip.items) if self.clip is not None else len(self.paths)
        if self.place == "chooser":
            if self.move:
                return tr("Drop: choose where to move {count} item(s) - this pane's places and recent folders.",
                          count=count)
            if self.clip is not None:
                return tr("Drop: choose where to copy {count} item(s) - this pane's places and recent folders (with "
                          "Shift: move).", count=count)
            return tr("Drop: choose where to copy {count} item(s) - this pane's places and recent folders.",
                      count=count)
        where = printable(self.pane.path_at(self.target_dir))
        if self.move:
            return tr("Drop: move {count} item(s) into {folder}.", count=count, folder=where)
        if self.clip is not None:
            return tr("Drop: copy {count} item(s) into {folder} (with Shift: move).", count=count, folder=where)
        return tr("Drop: copy {count} item(s) into {folder}.", count=count, folder=where)


DELETE_LISTED = 10  # full paths named in the delete question itself (all of them in its details)


def full_paths(chosen):
    """The full path of each item of CHOSEN as the pane shows its folder (its path bar's text, a host's prefix too)."""
    folder = str(chosen.folder_text or "").rstrip("/")
    return [f"{folder}/{name}" for name, _ in chosen.items]


def delete_question(chosen):
    """The delete question (user 2026-11-18): WHAT goes, by its full path - never "N items in FOLDER", which read as
    if the folder itself were deleted. One item: its path and its kind; several: each path, at most DELETE_LISTED."""
    paths = [printable(path) for path in full_paths(chosen)]
    kinds = chosen.kinds if len(chosen.kinds) == len(paths) else [None] * len(paths)
    if len(paths) == 1:
        kind = kinds[0]
        if kind == "dir":
            return tr("Delete this folder with everything in it?\n\n{path}\n\nThis cannot be undone.", path=paths[0])
        if kind == "link":
            return tr("Delete this link? It is removed, not what it points to.\n\n{path}\n\nThis cannot be undone.",
                      path=paths[0])
        return tr("Delete this file?\n\n{path}\n\nThis cannot be undone.", path=paths[0])
    shown = "\n".join(paths[:DELETE_LISTED])
    if len(paths) > DELETE_LISTED:
        shown += "\n" + tr("… and {count} more (all of them under Details)", count=len(paths) - DELETE_LISTED)
    return tr("Delete these {count} items? Folders are deleted with everything in them; links are removed, not what "
              "they point to.\n\n{paths}\n\nThis cannot be undone.", count=len(paths), paths=shown)


class Chosen:
    """What an action on entries of a pane is about, taken before it asks: a question or dialog blocks nothing, so by
    the answer the pane may show another folder or another sandbox - the answer acts on these. ROOT, ITEMS [(name,
    relative path)], RELATIVE (their folder) and FOLDER_TEXT (shown), UNTRUSTED (an agent may have written there),
    SANDBOX (the sandbox pane's), FOLDERS (one of them is a folder)."""

    def __init__(self, root, items, relative="", folder_text="", untrusted=True, sandbox=True, folders=False,
                 kinds=None):
        self.root, self.items, self.relative, self.folder_text = root, list(items), relative, folder_text
        self.untrusted, self.sandbox, self.folders = untrusted, sandbox, folders
        self.kinds = list(kinds) if kinds is not None else []  # (Entry.kind of each item, where known)

    @classmethod
    def of(cls, pane, entries):
        return cls(pane.root, [(entry.name, pane.path_of(entry)) for entry in entries], pane.relative,
                   pane.path_text(), pane.untrusted(), pane.mode() == "sandbox",
                   any(entry.kind == "dir" for entry in entries), [entry.kind for entry in entries])

    def shown_in(self, pane):
        """Whether PANE still shows the folder of these items."""
        return pane.root is self.root and pane.relative == self.relative
