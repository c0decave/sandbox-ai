"""Images changed: one notification for every command of the app that builds, pulls, removes or updates images.

The user, 2026-12-25 (LIVE-2): "Images and variants" showed the images' old content and build state two hours after
they had been rebuilt - the page read its list once, and nothing told it that Update all…, a start's fix plan, a
terminal tab or the Board had built anything. Each build path would have had to remember the page; instead the three
places a command of the app ends (a terminal tab: terminal.Terminals._ended; a command without a terminal:
widgets.AsyncCommand._done; the backend's call: backend.COMMAND_ENDED) hand it to ended(), which says changed(host)
when the command is one that changes images - whether it succeeded or not (a build that failed half way built some).
What shows images follows (follow): the Images page, the Board's image lists, the outdated list.

A change made outside the app (the CLI in another terminal) says nothing: the Images page reads again when it is
shown and on its tick."""
from __future__ import annotations

import json
import shlex
import weakref

from PySide6.QtCore import QCoreApplication, QObject, Signal

from . import applog, backend

LOCAL = "local"
# `sandbox-ai images WORD`: the ones that only read (everything else of `images` changes something).
READS = ("list", "check", "containers", "credentials", "history", "images", "kits", "mcp", "packages", "search",
         "templates", "show", "describe", "outdated")
DRY = ("--check", "--dry-run", "--help", "-h")


def words_of(argv):
    """The sandbox-ai words of ARGV (the command after its program; a host's after `hosts run HOST --`; an ssh
    command line's script taken apart), and the host it runs on (None: not known from the command line)."""
    words = []
    for word in argv or ():
        word = str(word)
        if " " in word and any(part in word for part in ("sandbox-ai", "main.py")):  # (ssh's script: one word)
            try:
                words += shlex.split(word)
                continue
            except ValueError:
                pass
        words.append(word)
    ssh = bool(words) and words[0].rsplit("/", 1)[-1] in ("ssh", "sh", "bash")
    for index, word in enumerate(words):  # (after the program, where the command line names one)
        if word.rsplit("/", 1)[-1] in ("main.py", "sandbox-ai", "sandbox-ai.pyz"):
            words = words[index + 1:]
            break
    host = None if ssh else LOCAL
    if words[:2] == ["hosts", "run"] and len(words) > 3:
        host = words[2]
        words = words[3:]
        words = words[1:] if words[:1] == ["--"] else words
    return words, host


def chain_steps(argv):
    """The commands ([argv]) of a start's preparation chain ARGV is (prerequisites.CHAIN: [python, -I, -c, CHAIN, ...,
    STEPS as JSON] - the Board's Build now, a fix plan's builds), else None (weekly review R1-B: its end said nothing)."""
    words = [str(word) for word in argv or ()]
    if len(words) < 5 or words[1:3] != ["-I", "-c"] or not words[-1].startswith("["):
        return None
    try:
        steps = json.loads(words[-1])
    except (ValueError, RecursionError):
        return None
    found = [step[1] for step in steps if isinstance(step, list) and len(step) == 2 and isinstance(step[1], list)] \
        if isinstance(steps, list) else []
    return found or None


def changes(argv):
    """ARGV (a command line of the app, or the words of a backend call) is a command that changes images: a build,
    `images` with anything but a read, an update that is applied - also as a step of a preparation chain."""
    steps = chain_steps(argv)
    if steps is not None:
        return any(changes(step) for step in steps)
    words, _host = words_of(argv)
    if not words or any(word in DRY for word in words):
        return False
    if words[0] == "build":
        return True
    if words[0] == "update":  # (`update mode`, the update check's read at the start and every hour: no image changes -
        # every follower read its images again, and the Board asked the launcher once more for its verdict)
        return words[1:2] != ["mode"]
    if words[0] == "images":
        return len(words) > 1 and not words[1].startswith("-") and words[1] not in READS
    return False


def host_of(argv):
    steps = chain_steps(argv)
    if steps is not None:  # (the host of its first step that changes images)
        return next((words_of(step)[1] for step in steps if changes(step)), LOCAL)
    return words_of(argv)[1]


class Hub(QObject):
    """changed(host): images of HOST ("local"; "": a host the command line did not name) changed. Emitted from any
    thread (the backend's calls run in workers); the followers are called in the window's thread. A follower is held
    weakly - its owner and the owner's method -: the hub lives as long as the app, and a page it held went with
    nothing (a closed window, its backend and all its pages stayed in memory until the next change of an image)."""
    changed = Signal(str)

    def __init__(self):
        super().__init__()
        self.followers = []  # [(weak reference to the owner, weak reference to its method)]
        self.changed.connect(self.deliver)

    def living(self):
        """[(owner, callback)] of the followers whose owner is still there; the others are dropped."""
        from .widgets import _alive
        found, kept = [], []
        for entry in self.followers:
            owner, callback = entry[0](), entry[1]()
            if owner is not None and callback is not None and _alive(owner):
                found.append((owner, callback))
                kept.append(entry)
        self.followers = kept
        return found

    def deliver(self, host):
        for _owner, callback in self.living():
            try:
                callback(host or None)
            except Exception as exc:  # noqa: BLE001 - one page's read never keeps the others from theirs
                applog.swallowed("image_changes", "a follower of the images' change failed", exc)


_hub = None


def hub():
    global _hub
    if _hub is None:
        _hub = Hub()
        app = QCoreApplication.instance()
        if app is not None:
            _hub.moveToThread(app.thread())
    return _hub


def follow(owner, callback):
    """CALLBACK(host) - a method of the widget OWNER - whenever images changed (host None: every host's may have),
    while OWNER lives. Neither is kept alive by it (Hub); TypeError: CALLBACK is no bound method (a lambda or a
    function would be gone at once, or would have to be kept - and with it what it names)."""
    hub().followers.append((weakref.ref(owner), weakref.WeakMethod(callback)))


def notify(host=LOCAL):
    if QCoreApplication.instance() is None:
        return
    hub().changed.emit(str(host or ""))


def ended(argv, status=0):
    """A command of the app ended (any status): said when it is one that changes images. True when it was."""
    try:
        if not changes(argv):
            return False
        host = host_of(argv)
    except Exception as exc:  # noqa: BLE001 - a command line nobody reads never breaks the command's own end
        applog.swallowed("image_changes", "ended: the command line was not read", exc)
        return False
    applog.log("DEBUG", "images", f"a command that changes images ended (exit status {status}) on "
                                  f"{host or 'a host'}: the pages that show images read again")
    notify(host)
    return True


def backend_ended(args, status):
    return ended(list(args), status)


if not any(getattr(hook, "__name__", "") == "backend_ended" for hook in backend.COMMAND_ENDED):
    backend.COMMAND_ENDED.append(backend_ended)
