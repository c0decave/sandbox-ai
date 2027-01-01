#!/usr/bin/env python3
"""The images in use kept current by themselves (images_refresh in defaults.json: daily, the default, or off).

What it rebuilds: the images update --all takes (update_all.image_plan: built here AND named by a start that runs or
is kept, never `build all`), and of those only the ones a rebuild is advised for - an agent's image or a variant
built from another Containerfile of sandbox-ai than this version's (build hash: its base, its pinned tools, its
guards, the reviewed agent release it pins), whose extension or base changed (sandbox-ai images), and ARTEX's built
from other files. The agents stay at the release sandbox-ai reviewed (never --newest). team, cairn, ssh, vpn, tor and
the browsers carry no mark of what they were built from: left to update --all.

When: the update timer's run (`sandbox-ai update --scheduled`; without a timer the day's check started by a command,
updates.cli_hint), at most once a day per image (one whose build failed is tried again the next day, or at once for
a new reason - another version of sandbox-ai), never while the same image is being built (a lock per image), each
step a line of the timer's log. A start of an outdated image goes on with the image there and starts its build in
the background (`sandbox-ai update --refresh-image IMAGE`, the same lock): the next restart takes it. A missing image
is the start's own (built first, as always).

Never with SANDBOX_AI_NO_AUTO_BUILD=1 (a test copy of sandbox-ai, the tests: nothing built, nothing removed), and a
start with an explicit --image or --offline begins none (opted_out; updates.cli_hint hands that on to the run it
begins). User report 2026-12-28: a test copy's run replaced the image the user's sessions ran on.

A build that fails leaves the image there as it is; it is said once (a desktop notification) and shown by
`sandbox-ai outdated` and the doctor until it went through. The image a build replaces keeps a name, IMAGE:previous
(`podman tag NAME:previous NAME:latest` puts it back), until a container of the new one is there; then it is removed as
soon as no container uses it (statedirs.dangling_images and remove_images: gc --images' own, never forced, never one a
container - running, or a pod's - uses) - a session that still runs on it keeps it until its restart.

Running sessions are never restarted by this: `sandbox-ai list` marks those on an older image (older_image), the app
and the web offer "Restart with it" (sandbox-ai resume NAME --restart).

Standard library only.
"""
import contextlib
import errno
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
LOADING = threading.RLock()
SETTING = "images_refresh"            # in defaults.json
VALUES = ("daily", "off")             # the default first (agent_sandbox.IMAGES_REFRESH: alike)
EVERY = 86400                         # seconds between two builds of one image
LOOK_EVERY = 3600                     # seconds between two looks at the images in use (the timer ticks every 15 min)
KINDS = ("agent", "variant", "artex")  # what of update --all's plan a rebuild can be advised for
STALE = ("rebuild", "base-changed", "outdated")
MARK_SECONDS = 30.0                   # how long a process keeps Podman's answer for the older_image marks
TARGET = re.compile(r"[a-z0-9][a-z0-9_.-]{0,29}(?:@[a-z0-9]{1,20})?")
IMAGE = re.compile(r"localhost/[a-z0-9][a-z0-9_.-]{0,80}:latest")
AUTO_BUILD_OFF = "SANDBOX_AI_NO_AUTO_BUILD"  # =1: nothing built or removed by itself (launcher's AUTO_BUILD_OFF)
_marks = {}


def opted_out(argv=()):
    """Whether no image is rebuilt by itself for this process: SANDBOX_AI_NO_AUTO_BUILD=1, or ARGV (a start's words)
    names its image itself (--image, -i) or starts offline (--offline, -o, --profile offline)."""
    return os.environ.get(AUTO_BUILD_OFF) == "1" or pins_its_image(argv)


def pins_its_image(argv):
    """Whether ARGV (a start's words) names its image itself (--image, -i) or starts offline (--offline, -o,
    --profile offline): such a start begins no rebuild of its image."""
    words = [str(word) for word in argv or ()]
    for index, word in enumerate(words):
        if word == "--":
            break
        if word in ("--image", "-i", "--offline", "-o") or word.startswith("--image=") or word == "--profile=offline" \
                or (word == "--profile" and words[index + 1:index + 2] == ["offline"]):
            return True
    return False


def previous_name(image):
    """IMAGE:previous - the name the image a rebuild replaced keeps (localhost/NAME:latest -> localhost/NAME:previous)."""
    return str(image).rsplit(":", 1)[0] + ":previous"


def load_module(name):
    alias = f"sandbox_ai_{name}_for_image_refresh"
    loaded = sys.modules.get(alias)
    if loaded is None:
        with LOADING:
            loaded = sys.modules.get(alias)
            if loaded is None:
                spec = importlib.util.spec_from_file_location(alias, HERE / f"{name}.py")
                loaded = importlib.util.module_from_spec(spec)
                sys.modules[alias] = loaded
                try:
                    spec.loader.exec_module(loaded)
                except BaseException:
                    sys.modules.pop(alias, None)
                    raise
    return loaded


def printable(text, limit=300):
    text = "".join(c if c.isprintable() else "?" for c in str(text))
    return text if len(text) <= limit else text[:limit] + "…"


def now():
    """Seconds since the epoch; SANDBOX_AI_UPDATE_NOW (epoch seconds or an ISO time) stands in, as for the update's
    own runs (tests)."""
    given = os.environ.get("SANDBOX_AI_UPDATE_NOW")
    if given:
        with contextlib.suppress(ValueError):
            return float(given)
        with contextlib.suppress(ValueError):
            from datetime import datetime
            return datetime.fromisoformat(given).timestamp()
    return time.time()


# -- the setting ------------------------------------------------------------------------------------------------------

def defaults_path():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "defaults.json"


def setting(path=None):
    """images_refresh of defaults.json: "daily" (the default) or "off"; a broken file: the default."""
    try:
        document = json.loads(Path(path or defaults_path()).read_text())
    except (OSError, ValueError, RecursionError):
        return VALUES[0]
    value = document.get(SETTING) if isinstance(document, dict) else None
    return value if value in VALUES else VALUES[0]


def check_setting(value, where=SETTING):
    """The launcher's check of the key (agent_sandbox.load_user_defaults): a ValueError for anything else."""
    if value not in VALUES:
        raise ValueError(f"{where} is one of {', '.join(VALUES)} (the images in use rebuilt by the update timer when "
                         "a rebuild is advised: daily, the default, or off)")
    return value


# -- the state --------------------------------------------------------------------------------------------------------

def state_root():
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "sandbox-ai"


def state_path():
    return state_root() / "image-refresh.json"


def load_state():
    """{"images": {image: {"time", "want", "ok", "error", "told"}}, "replaced": [ids], "looked": time,
    "version": the sandbox-ai that looked}; {} when there is none (or it cannot be read)."""
    try:
        document = json.loads(state_path().read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return document if isinstance(document, dict) else {}


@contextlib.contextmanager
def changing():
    """The state read, changed by the caller and written back - one process at a time (filelock.py)."""
    path = state_path()
    with load_module("filelock").locked(path):
        state = load_state()
        yield state
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{os.getpid()}-{os.urandom(4).hex()}")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump(state, stream, indent=1)
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(OSError):
                temporary.unlink()
            raise


def image_state(state, image):
    found = (state.get("images") or {}).get(image) if isinstance(state.get("images"), dict) else None
    return found if isinstance(found, dict) else {}


def due(state, image, want, at):
    """Whether IMAGE may be built now for WANT (what it is to become): not when it was built less than a day ago, nor
    when a build for the same WANT failed less than a day ago (a new WANT - another version of sandbox-ai - may)."""
    last = image_state(state, image)
    when = last.get("time")
    if not isinstance(when, (int, float)) or isinstance(when, bool) or not 0 <= at - when < EVERY:
        return True
    return not last.get("ok") and last.get("want") != want


def failures(state=None):
    """{image: {"time", "error"}} of the images whose last background build failed (the doctor, outdated)."""
    state = load_state() if state is None else state
    found = {}
    for image, last in (state.get("images") or {}).items() if isinstance(state.get("images"), dict) else ():
        if isinstance(last, dict) and last.get("ok") is False and isinstance(last.get("error"), str):
            found[image] = {"time": last.get("time"), "error": last["error"]}
    return found


def failure_text(image, state=None):
    """One clause about IMAGE's last background build when it failed (", its background build failed at TIME: WHY"),
    else ""."""
    last = failures(state).get(image)
    if not last:
        return ""
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(last["time"])) \
        if isinstance(last.get("time"), (int, float)) else "?"
    return f"; its background build failed at {when}: {printable(last['error'], 200)}"


# -- the lock of one image's build ------------------------------------------------------------------------------------

class Lock:
    """An flock of IMAGE's build (state_root()/image-refresh/NAME.lock), taken without waiting: GOT says whether it
    was got (another process builds that image now when not)."""

    def __init__(self, image):
        import fcntl
        folder = state_root() / "image-refresh"
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", str(image))[:120]
        self.fd = os.open(folder / f"{name}.lock", os.O_RDWR | os.O_CREAT | getattr(os, "O_CLOEXEC", 0)
                          | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.got = True
        except OSError as exc:
            if exc.errno not in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
                os.close(self.fd)
                raise
            self.got = False

    def release(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.release()


def building(image):
    """Whether IMAGE is being built now (its lock is held)."""
    with Lock(image) as lock:
        return not lock.got


# -- what is rebuilt --------------------------------------------------------------------------------------------------

def want_of(entry, row=None):
    """What ENTRY's image is to become, as one word: its status with this version's build hash and extension hash
    (an agent's image, a variant), or ARTEX's build hash."""
    if entry.get("kind") == "artex":
        with contextlib.suppress(Exception):  # (no ARTEX hash: the plain rebuild mark)
            return f"rebuild:{load_module('artex').build_hash()[:16]}"
        return "rebuild"
    row = row or {}
    return ":".join(str(part or "") for part in (row.get("status"), str(row.get("wanted_build_hash") or "")[:16],
                                                 str(row.get("extension_hash") or "")[:16], row.get("base_now")))


def candidates(machine):
    """[{"image", "target", "kind", "args" (of sandbox-ai build), "why", "want", "used_by", "running"}] of the images
    in use here that a rebuild is advised for (update --all's own plan, at the reviewed releases: never --newest)."""
    rows = machine.image_rows()
    by_image = {row.get("image"): row for row in rows or [] if isinstance(row, dict)}
    build, _left = load_module("update_all").image_plan(machine.used(), rows, machine.present, False,
                                                        machine.artex_stale, machine.variant_name)
    found = []
    for entry in build:
        if entry.get("kind") not in KINDS or "--newest" in entry.get("args", []):
            continue
        found.append({**entry, "want": want_of(entry, by_image.get(entry.get("image")))})
    return found


def one_candidate(image, machine):
    """The entry of candidates() for IMAGE alone (a start's, used or not), or None when it is current (or not one of
    sandbox-ai's agent images or variants)."""
    images = load_module("images")
    for row in machine.image_rows():
        if row.get("image") != image:
            continue
        if not row.get("present") or row.get("status") not in STALE:
            return None
        target = row["target"]
        args = ["--variant", machine.variant_name(images.bare(target), row["agent"])] if row.get("variant") \
            else [target]
        return {"image": image, "target": target, "kind": "variant" if row.get("variant") else "agent",
                "args": args, "why": load_module("update_all").STALE.get(row["status"], row["status"]),
                "want": want_of({"kind": "agent"}, row), "used_by": [], "running": []}
    return None


def image_ids(machine, image):
    """(id, base id) of IMAGE now (12 characters each; None when it is not there)."""
    try:
        done = machine.run(["podman", "image", "inspect", "--format", "json", image], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60)
        data = json.loads(done.stdout)[0] if done.returncode == 0 else None
    except (OSError, ValueError, IndexError, KeyError, TypeError, RecursionError, subprocess.SubprocessError):
        return None, None
    if not isinstance(data, dict):
        return None, None
    labels = (data.get("Config") or {}).get("Labels") or data.get("Labels") or {}
    ident = str(data.get("Id") or "")[:12] or None
    base = labels.get("sandbox-ai.base-id") if isinstance(labels, dict) else None
    return ident, (str(base)[:12] if isinstance(base, str) and base else None)


def build_one(entry, machine, out, tell, at):
    """ENTRY's image built now (`sandbox-ai build ARGS`, under its lock): "built", "failed", "busy" (another process
    builds it) or "unchanged". Its outcome goes into the state; the ids it replaced into "replaced"."""
    image = entry["image"]
    with Lock(image) as lock:
        if not lock.got:
            out(f"images: {printable(entry['target'], 60)} is being built already: left to that build")
            return "busy"
        old, old_base = image_ids(machine, image)
        before = (load_state().get("previous") or {}).get(image)  # (an earlier rebuild's, not started yet)
        kept = keep_previous(machine, image, old)
        out(f"images: building {printable(entry['target'], 60)} ({entry['why']}; used by "
            f"{', '.join(entry.get('used_by') or []) or 'a start'})")
        with changing() as state:
            state.setdefault("images", {})[image] = {**image_state(state, image), "time": at, "want": entry["want"],
                                                     "ok": None, "error": None}
        try:
            status = machine.build(entry["args"])
            why = f"exit status {status}"
        except (OSError, subprocess.SubprocessError) as exc:
            status, why = 1, printable(exc, 200)
        new, _ = image_ids(machine, image)
        with changing() as state:
            last = image_state(state, image)
            if status == 0:
                state.setdefault("images", {})[image] = {"time": at, "want": entry["want"], "ok": True}
                # (the old image itself keeps its name IMAGE:previous until the new one started: release_previous)
                replaced = [i for i in (old_base,) if i and i not in (new, old)] if kept else \
                    [i for i in (old, old_base) if i and i != new]
                if kept and old != new:
                    state.setdefault("previous", {})[image] = {"id": old, "new": new}
                if replaced and old != new:
                    state["replaced"] = list(dict.fromkeys([*(state.get("replaced") or []), *replaced]))
            else:
                told = last.get("told") == entry["want"]
                state.setdefault("images", {})[image] = {"time": at, "want": entry["want"], "ok": False,
                                                         "error": why, "told": entry["want"]}
        if kept and (status != 0 or old == new):
            untag(machine, old, previous_name(image))  # (nothing replaced: no name of the old one needed)
            restore_previous(machine, image, before)
        if status == 0:
            out(f"images: {printable(entry['target'], 60)} built" + (
                f" (the one before is {previous_name(image)} until the new one has started: podman tag "
                f"{previous_name(image)} {image} puts it back)" if kept and old != new else
                "" if old != new else " (unchanged)"))
            return "built" if old != new else "unchanged"
        out(f"images: the build of {printable(entry['target'], 60)} failed ({why}): the image there stays as it was")
        if not told:
            with contextlib.suppress(Exception):  # (a notice that cannot be shown changes nothing)
                tell(f"sandbox-ai: the image {entry['target']} was not rebuilt",
                     f"its build failed ({why}); the image there stays as it is - sandbox-ai outdated, "
                     f"sandbox-ai build {' '.join(entry['args'])}", "normal")
        return "failed"


def keep_previous(machine, image, old):
    """The image OLD (IMAGE now, about to be rebuilt) named IMAGE:previous, so it stays and can be put back: True once
    named. The one that had the name before (an earlier rebuild's) goes once unused (replaced)."""
    if not old:
        return False
    name = previous_name(image)
    before = (load_state().get("previous") or {}).get(image)
    try:
        done = machine.run(["podman", "tag", old, name], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    if done.returncode != 0:
        return False
    with changing() as state:
        if isinstance(before, dict) and isinstance(before.get("id"), str) and before["id"][:12] != old[:12]:
            state["replaced"] = list(dict.fromkeys([*(state.get("replaced") or []), before["id"][:12]]))
        state.setdefault("previous", {}).pop(image, None)
        if not state["previous"]:
            state.pop("previous")
    return True


def restore_previous(machine, image, before):
    """IMAGE:previous given back to BEFORE's image (state "previous" of an earlier rebuild whose new image has not
    started yet) after a rebuild that replaced nothing - failed or unchanged: keep_previous had moved the name to the
    image now and queued BEFORE's as replaced, so the image last known to run went without a name and was removed
    (review 0.2.92 hosts r2)."""
    if not isinstance(before, dict) or not isinstance(before.get("id"), str) or not before["id"]:
        return
    ident = before["id"][:12]
    try:
        done = machine.run(["podman", "tag", ident, previous_name(image)], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return
    if done.returncode != 0:
        return  # (gone already: nothing to give the name to)
    with changing() as state:
        state.setdefault("previous", {})[image] = before
        left = [i for i in state.get("replaced") or [] if not (isinstance(i, str) and i[:12] == ident)]
        if left:
            state["replaced"] = left
        else:
            state.pop("replaced", None)


def untag(machine, ident, name):
    """`podman untag IDENT NAME` (NAME only where it still names IDENT): whether it went through."""
    try:
        return machine.run(["podman", "untag", ident, name], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def container_images(machine):
    """{12-character id} of the images of every container there (running or not, a pod's too), or None when Podman
    does not answer."""
    try:
        done = machine.run(["podman", "ps", "--all", "--format", "json"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60)
        rows = json.loads(done.stdout or "[]") if done.returncode == 0 else None
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        return None
    if not isinstance(rows, list):
        return None
    return {str(row.get("ImageID") or row.get("Image") or "")[:12] for row in rows if isinstance(row, dict)} - {""}


def release_previous(machine, used, out):
    """IMAGE:previous untagged for each image whose new one has started (a container of it is there, USED): the old
    one then goes once unused (replaced)."""
    for image, entry in list((load_state().get("previous") or {}).items()):
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or \
                str(entry.get("new") or "")[:12] not in used:
            continue
        untag(machine, entry["id"], previous_name(image))
        with changing() as state:
            state.setdefault("previous", {}).pop(image, None)
            if not state["previous"]:
                state.pop("previous")
            state["replaced"] = list(dict.fromkeys([*(state.get("replaced") or []), entry["id"][:12]]))
        out(f"images: {printable(image, 80)} has started: the one before ({previous_name(image)}) goes once unused")


def clean(machine, out):
    """The images replaced by a build that went through removed once no container uses them (gc --images' own:
    those of sandbox-ai's without a name, `podman image rm` never forced, never one a container uses - running or
    not, a pod's): [ids removed]. The one a rebuild replaced keeps its name IMAGE:previous until the new one has
    started (release_previous)."""
    state = load_state()
    if not state.get("replaced") and not state.get("previous"):
        return []
    used = container_images(machine)
    if used is None:
        return []  # (Podman does not answer: tried again at the next run)
    release_previous(machine, used, out)
    state = load_state()
    waiting = [str(i)[:12] for i in state.get("replaced") or [] if isinstance(i, str)]
    if not waiting:
        return []
    statedirs = load_module("statedirs")
    unnamed = statedirs.dangling_images(run=machine.run)
    if unnamed is None:
        return []  # (Podman does not answer: tried again at the next run)
    present = {row["id"][:12] for row in unnamed}
    removable = [ident for ident in waiting if ident in present and ident not in used]
    removed, stayed = statedirs.remove_images(removable, run=machine.run) if removable else ([], {})
    with changing() as state:
        state["replaced"] = [ident for ident in state.get("replaced") or [] if isinstance(ident, str)
                             and (ident[:12] in stayed or ident[:12] in used)]
        if not state["replaced"]:
            state.pop("replaced")
    if removed:
        out(f"images: removed {len(removed)} image(s) a rebuild replaced ({', '.join(removed)})")
    return removed


def own_version():
    """This copy's version (agent_sandbox.py's __version__), or None."""
    try:
        with open(HERE / "agent_sandbox.py", encoding="utf-8", errors="replace") as stream:
            found = re.search(r'^__version__ = "([^"\n]{1,40})"', stream.read(65536), re.M)
    except OSError:
        return None
    return found[1] if found else None


def look_due(state, at, every=LOOK_EVERY):
    """Whether the images in use are looked at now: EVERY seconds (an hour) after the last look, or at once after an
    update of sandbox-ai (its Containerfiles may be others)."""
    looked = state.get("looked")
    return not isinstance(looked, (int, float)) or not 0 <= at - looked < every or \
        state.get("version") != own_version()


def refresh(out=print, machine=None, clock=now, tell=None, image=None, force=False):
    """One run: the images in use a rebuild is advised for, each built when it is due (IMAGE: that one alone, a
    start's), then the images they replaced removed where no container uses them. {"built", "failed", "busy",
    "skipped": [images], "removed": [ids]}. Nothing with images_refresh off (FORCE: a start's own, which asked)."""
    done = {"built": [], "failed": [], "busy": [], "skipped": [], "removed": []}
    if (setting() == "off" and not force) or opted_out():
        return done
    if os.geteuid() == 0:
        return done  # (root's own Podman store is no start's - a start refuses root: nothing of it is rebuilt)
    machine = machine or load_module("update_all").Machine()
    tell = tell or (lambda title, text, urgency="normal": load_module("updates").announce(title, text, urgency))
    if not machine.podman():
        return done
    at = clock()
    state = load_state()
    if image is None and not look_due(state, at):
        with contextlib.suppress(OSError, ValueError):
            done["removed"] = clean(machine, out)
        return done
    try:
        found = [one_candidate(image, machine)] if image else candidates(machine)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        out(f"images: what is in use could not be read: {printable(exc)}")
        return done
    found = [entry for entry in found if entry]
    if image is None:
        with changing() as state:
            state["looked"], state["version"] = at, own_version()
    for entry in found:
        if not due(load_state(), entry["image"], entry["want"], at):
            done["skipped"].append(entry["image"])
            continue
        outcome = build_one(entry, machine, out, tell, at)
        done[{"built": "built", "unchanged": "built", "failed": "failed", "busy": "busy"}[outcome]].append(
            entry["image"])
    with contextlib.suppress(OSError, ValueError):
        done["removed"] = clean(machine, out)
    return done


def wanted_now(at=None):
    """Whether a run is due without a timer (updates.cli_hint starts one in the background then): once a day, at once
    after an update of sandbox-ai, or while a replaced image waits to be removed. Never for root."""
    if setting() == "off" or os.geteuid() == 0 or opted_out():
        return False
    state = load_state()
    return look_due(state, now() if at is None else at, EVERY) or bool(state.get("replaced"))


# -- a start of an outdated image -------------------------------------------------------------------------------------

def spawn(image, popen=subprocess.Popen):
    """`sandbox-ai update --refresh-image IMAGE` in a process of its own that outlives the start (its output into the
    log of the background builds)."""
    log = state_root() / "image-refresh.log"
    log.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        popen([sys.executable, "-I", str(HERE / "main.py"), "update", "--refresh-image", image],
              stdin=subprocess.DEVNULL, stdout=fd, stderr=fd, start_new_session=True, close_fds=True)
    finally:
        os.close(fd)


def row_for(image, run=subprocess.run):
    """images.image_row of IMAGE when it is an agent's own image or a variant of one, else None."""
    images = load_module("images")
    for target, agent in images.targets():
        if images.image_name(target, agent) == image:
            return images.image_row(target, agent, run=run)
    return None


def look_ahead(image):
    """row_for(IMAGE) - Podman's inspect of the image and its hashes, nothing begun - asked now in a thread of its own,
    for start_check(IMAGE, row=...) later (the launcher begins it with its first question to Podman: the start's
    checks run meanwhile instead of waiting for it). The function returned waits for it and gives the row, or the row
    asked then where nothing was asked ahead (images_refresh off when it began). Never an error."""
    found = {}

    def look():
        with contextlib.suppress(Exception):  # (as start_check's: no row, no note)
            if setting() != "off" and os.geteuid() != 0 and not opted_out():
                found["asked"] = True
                found["row"] = row_for(image)
    thread = threading.Thread(target=look, daemon=True)
    thread.start()

    def row():
        thread.join(30)
        return found.get("row") if found.get("asked") else row_for(image)
    return row


def start_check(image, row=None):
    """What a start of IMAGE says of it (start_note), begun now in a thread of its own: the function returned waits
    for it (None: nothing to say). ROW: look_ahead(IMAGE)'s function, its row asked already. Never an error of the
    start."""
    found = {}

    def look():
        with contextlib.suppress(Exception):  # (a start note is a hint; the start goes on without it)
            if setting() != "off" and os.geteuid() != 0 and not opted_out():
                found["note"] = start_note(image, row() if row is not None else row_for(image))
    thread = threading.Thread(target=look, daemon=True)
    thread.start()

    def note():
        thread.join(30)
        return found.get("note")
    return note


def start_note(image, row, at=None, popen=subprocess.Popen):
    """What a start of IMAGE (its row of images.image_row) says when the image is outdated: one line - a newer image
    is being built, the next restart takes it - with that build begun in the background; None when the image is
    current, images_refresh is off, or its build failed today for the same reason (said once already: outdated and
    the doctor show it)."""
    if not isinstance(row, dict) or not row.get("present") or row.get("status") not in STALE or setting() == "off" \
            or os.geteuid() == 0 or opted_out():
        return None
    at = now() if at is None else at
    if building(image):
        return f"a newer image of {row.get('target')} is being built; the next restart takes it"
    if not due(load_state(), image, want_of({"kind": "agent"}, row), at):
        return None
    try:
        spawn(image, popen)
    except OSError:
        return None
    return f"a newer image of {row.get('target')} is being built; the next restart takes it"


# -- the starts on an older image -------------------------------------------------------------------------------------

def podman_json(run, *args):
    try:
        done = run(["podman", *args, "--format", "json"], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                   timeout=30)
        found = json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        return None
    return found if isinstance(found, list) else None


def older_pods(run=subprocess.run, clock=time.monotonic, fresh=False):
    """{pod: [image names]} of the pods whose containers run an image whose name now belongs to another (a rebuild
    since: update_all.old_containers), kept for MARK_SECONDS; {} when Podman does not answer."""
    hit = _marks.get("pods")
    if hit is not None and not fresh and 0 <= clock() - hit[0] < MARK_SECONDS:
        return hit[1]
    containers = podman_json(run, "ps")
    images = podman_json(run, "images") if containers else []
    found = load_module("update_all").old_containers(containers or [], images or []) if containers else {}
    _marks["pods"] = (clock(), found)
    return found


def marked(found, run=subprocess.run):
    """FOUND (starts.entries) with "older_image": True on each running or paused start whose container runs an older
    image than the one its name has now (a restart takes the new one); Podman is asked only when one runs."""
    live = [entry for entry in found if isinstance(entry, dict) and entry.get("kind") != "mcp"
            and entry.get("state") in ("running", "paused") and entry.get("pod") and entry.get("backend") != "bwrap"]
    if not live:
        return found
    import shutil
    if not shutil.which("podman"):
        return found
    try:
        old = older_pods(run)
    except Exception:  # noqa: BLE001 - a listing never fails for its marks
        return found
    marks = {id(entry) for entry in live if entry.get("pod") in old}
    return [{**entry, "older_image": True} if id(entry) in marks else entry for entry in found]
