"""The HTTP/3 gateway's wheels on the host (0.2.84): sandbox/quic.lock names them (URL, SHA-256, PyPI upload date,
machine); this module fetches them, checks each against its hash before anything of it is unpacked, unpacks them with
the standard library alone (no pip: nothing is resolved, built or run) - never a path that leaves the folder, never a
symbolic link - and publishes the folder whole: ~/.local/share/sandbox-ai/extras/quic-LOCKHASH/ARCH, the wheels kept in
it (.wheels). Each start checks it against them before it is mounted (present: verified) - every file, its size and
SHA-256, nothing more -, since a run that has that folder mounted read-write could change it. The agent's
container gets it read-only at /sandbox/quic (launcher: quic_mount); the proxy's gateway (sandbox/quic_gateway.py) puts it
on its sys.path. Without it (offline, never fetched, Bubblewrap) the run has stage 1 alone: QUIC is refused at once and
the programs use TCP. Fetched by `sandbox-ai build` and `sandbox-ai doctor --fix`. Standard library only."""
import contextlib
import hashlib
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
LOCK = HERE / "quic.lock"
MOUNT = "/sandbox/quic"
COMPLETE = ".complete"  # the lock's hash, written last into the staging folder: a published folder without it is not used
WHEELS = ".wheels"      # the wheels themselves, kept beside what was unpacked of them: what present() checks it against
NO_FETCH_ENV = "SANDBOX_AI_NO_QUIC_FETCH"  # set: build and doctor --fix fetch nothing (tests/conftest.py)
MACHINES = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}
MISSING_NOTE = ("HTTP/3 interception is off (its parts are not fetched: `sandbox-ai doctor --fix` fetches them); "
                "QUIC is refused at once and programs use HTTPS over TCP")


def parse_lock(text):
    """{"recorded": date text, "python": "cp311", "entries": [{name, version, uploaded, arch, sha256, url}]}."""
    found = {"recorded": None, "python": None, "entries": []}
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if line.startswith("#"):
            key, _, value = line[1:].strip().partition(":")
            if key in ("recorded", "python") and value.strip() and " " not in value.strip():
                found[key] = value.strip()
            continue
        if not line:
            continue
        parts = line.split()
        if len(parts) != 6:
            raise ValueError(f"quic.lock line {number}: not NAME VERSION UPLOADED ARCH SHA256 URL")
        name, version, uploaded, arch, sha256, url = parts
        if len(sha256) != 64 or not url.startswith("https://") or arch not in ("x86_64", "aarch64", "any"):
            raise ValueError(f"quic.lock line {number}: not a pinned wheel")
        found["entries"].append({"name": name, "version": version, "uploaded": uploaded, "arch": arch,
                                 "sha256": sha256.lower(), "url": url})
    if not found["recorded"]:
        raise ValueError("quic.lock: no '# recorded: DATE' line")
    return found


def lock_text():
    return LOCK.read_text()


def lock_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def wheels(lock, arch):
    """The entries of LOCK for the machine ARCH (its own and the pure ones)."""
    return [entry for entry in lock["entries"] if entry["arch"] in (arch, "any")]


def machine_arch(machine=None):
    """The lock's name of MACHINE (os.uname().machine; podman machine's VM on a Mac has the Mac's), or None."""
    return MACHINES.get(machine or os.uname().machine)


def extras_root():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai" / "extras"


def folder(arch, lock_text=None, root=None):
    text = lock_text if lock_text is not None else globals()["lock_text"]()
    return Path(root or extras_root()) / f"quic-{lock_hash(text)}" / arch


def present(arch=None, lock_text=None, root=None):
    """The published folder of the lock's wheels for ARCH (this machine), or None - also where it is not exactly what
    those wheels unpack to (verified: the folder lies in ~/.local/share, which a run with it mounted read-write could
    have changed; review 0.2.84 L2)."""
    arch = arch or machine_arch()
    if arch is None:
        return None
    try:
        text = lock_text if lock_text is not None else globals()["lock_text"]()
        found = folder(arch, text, root)
        return found if verified(found, parse_lock(text), lock_hash(text), arch) else None
    except (OSError, ValueError, zipfile.BadZipFile):
        return None


def verified(found, lock, marker, arch):
    """FOUND holds what the lock's wheels for ARCH unpack to and nothing else: its COMPLETE is MARKER (the lock's
    hash); each wheel kept in WHEELS has the lock's SHA-256 (the code's own pin, not something of the folder); every
    file below FOUND is a member of one of them, of its size and SHA-256, every member is there, and nothing is a
    symbolic link or another kind of file. About 20 MB read and hashed: done at each start that mounts it."""
    found = Path(found)
    if (found / COMPLETE).read_text() != marker:
        return False
    expected = {}
    for entry in wheels(lock, arch):
        path = found / WHEELS / f"{entry['sha256']}.whl"
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return False
        blob = path.read_bytes()
        if hashlib.sha256(blob).hexdigest() != entry["sha256"]:
            return False
        import io
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            for info in archive.infolist():
                if not info.is_dir():
                    expected["/".join(member_path(info.filename))] = (
                        info.file_size, hashlib.sha256(archive.read(info)).hexdigest())
    seen = 0
    for top, dirs, files in os.walk(found):
        relative = os.path.relpath(top, found)
        if relative == ".":
            dirs[:] = [d for d in dirs if d != WHEELS]
            files = [f for f in files if f != COMPLETE]
        for name in [*dirs, *files]:
            mode = os.lstat(os.path.join(top, name)).st_mode
            if not (stat.S_ISDIR(mode) if name in dirs else stat.S_ISREG(mode)):
                return False
        for name in files:
            key = name if relative == "." else f"{relative}/{name}"
            path = os.path.join(top, name)
            if key not in expected or os.lstat(path).st_size != expected[key][0]:
                return False
            digest = hashlib.sha256()
            with open(path, "rb") as data:
                for piece in iter(lambda: data.read(1 << 20), b""):
                    digest.update(piece)
            if digest.hexdigest() != expected[key][1]:
                return False
            seen += 1
    return seen == len(expected)


def member_path(name):
    """The relative path of a zip member NAME, or ValueError: absolute, "..", a drive or a backslash."""
    if not name or "\\" in name or name.startswith("/") or (len(name) > 1 and name[1] == ":") or "\0" in name:
        raise ValueError(f"a wheel member outside its folder: {name!r}")
    parts = PurePosixPath(name).parts
    if any(part in ("..", "") for part in parts):
        raise ValueError(f"a wheel member outside its folder: {name!r}")
    return parts


def safe_unpack(source, target):
    """Unpack the zip SOURCE (a path or a file object) into TARGET: files and folders alone, read-only bits."""
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        infos = archive.infolist()
        for info in infos:  # (all judged before anything is written)
            member_path(info.filename)
            kind = stat.S_IFMT(info.external_attr >> 16)
            if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise ValueError(f"a wheel member that is no file: {info.filename!r}")
        for info in infos:
            path = target.joinpath(*member_path(info.filename))
            if info.is_dir():
                path.mkdir(parents=True, exist_ok=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as data, open(path, "xb") as out:
                shutil.copyfileobj(data, out)
            path.chmod(0o644)


def fetch(arch=None, lock_text=None, root=None, opener=None, timeout=60):
    """Fetch, check and unpack the lock's wheels for ARCH; the published folder. ValueError: a hash that differs
    (nothing is published), OSError: the download failed."""
    arch = arch or machine_arch()
    if arch is None:
        raise ValueError(f"no HTTP/3 parts for this machine ({os.uname().machine})")
    text = lock_text if lock_text is not None else globals()["lock_text"]()
    lock = parse_lock(text)
    final = folder(arch, text, root)
    if present(arch, text, root) is not None:
        return final
    if opener is None:  # (here: every start looks for the parts, and urllib.request brought http.client, email and ssl
        import urllib.request  # into the supervisor of each run, about 2.6 MiB of it)
        opener = urllib.request.urlopen
    final.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{arch}-", dir=final.parent))
    try:
        for entry in wheels(lock, arch):
            with opener(entry["url"], timeout=timeout) as answer:
                blob = answer.read(64 * 1024 * 1024 + 1)
            if len(blob) > 64 * 1024 * 1024:
                raise ValueError(f"{entry['name']}: a wheel larger than 64 MB")
            if hashlib.sha256(blob).hexdigest() != entry["sha256"]:
                raise ValueError(f"{entry['name']} {entry['version']}: its SHA-256 is not the one in quic.lock")
            import io
            safe_unpack(io.BytesIO(blob), staging)
            kept = staging / WHEELS / f"{entry['sha256']}.whl"
            kept.parent.mkdir(exist_ok=True)
            kept.write_bytes(blob)
            kept.chmod(0o644)
        (staging / COMPLETE).write_text(lock_hash(text))
        staging.chmod(0o755)
        if final.exists():  # (an incomplete one from before)
            shutil.rmtree(final)
        os.rename(staging, final)
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
    return final


def ensure(arch=None, lock_text=None, root=None, opener=None, say=None):
    """The folder of the wheels, fetched now if missing; None (and one line to SAY) where they cannot be had."""
    found = present(arch, lock_text, root)
    if found is not None:
        return found
    try:
        return fetch(arch, lock_text, root, opener)
    except (OSError, ValueError) as exc:
        if say is not None:
            say(f"HTTP/3 interception stays off: its parts could not be fetched ({' '.join(str(exc).split())})")
        return None


def remove_old(root=None, keep=None):
    """Remove the folders of other locks (an earlier sandbox-ai's); the names removed."""
    root = Path(root or extras_root())
    keep = keep or f"quic-{lock_hash(lock_text())}"
    removed = []
    with contextlib.suppress(OSError):
        for path in root.iterdir():
            if path.name.startswith("quic-") and path.name != keep and path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
                removed.append(path.name)
    return removed


def note_missing(say, root=None):
    """Say MISSING_NOTE once for this lock (a marker in the extras folder); True if said now."""
    root = Path(root or extras_root())
    marker = root / f".noted-{lock_hash(lock_text())}"
    if marker.exists():
        return False
    say(MISSING_NOTE)
    root.mkdir(parents=True, exist_ok=True)
    marker.write_text("")
    return True


def fetch_for_command(say, arch=None, lock_text=None, root=None, opener=None):
    """`sandbox-ai build` and `sandbox-ai doctor --fix`: the parts fetched where they are missing, said in one line
    (fetched, or why not); the folder or None."""
    if present(arch, lock_text, root) is not None:
        return present(arch, lock_text, root)
    if opener is None and os.environ.get(NO_FETCH_ENV):  # (the test suite: never the network on a build's way)
        return None
    found = ensure(arch, lock_text, root, opener, say)
    if found is not None:
        say(f"HTTP/3 interception: its parts are fetched and checked ({found})")
    return found
