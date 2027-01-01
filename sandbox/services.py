#!/usr/bin/env python3
"""Your own images - from a registry (Docker Hub, quay.io, ghcr.io, any registry) or built from your own
Containerfile - and services: containers of them that run beside the agent, in its sandbox.

Your images (sandbox-ai images pull|build-image|list|remove):

  Each is recorded in ~/.config/sandbox-ai/user-images.json, pinned when it is added: an image from a registry by
  its digest (repository@sha256:...), pulled once, then and only then (every start runs with --pull=never); an image
  of your own Containerfile by its image ID, with every FROM (and COPY --from) image pulled once and pinned by digest
  in the Containerfile that is built. sandbox-ai has not reviewed any of them: each is marked unchecked, wherever it
  is shown. Its age does not matter.

A service (--service NAME[:KEY=VALUE,...], repeatable; also in a project file's options and on the board):

  runs one of your images as a container in the sandbox's Podman pod, started before the agent and removed with the
  run. It shares the sandbox's network namespace: the agent reaches it at localhost:PORT, and whatever it sends meets
  the same firewall, connection proxy, allow-list, approvals, kill switch (sandbox-ai net cut) and VPN as the agent's
  own connections - it gets nothing on the network the agent does not get. It is started only once the sandbox's
  supervisor has set up the firewall and the proxy (it waits for them, see runtime.await_services), with no
  capabilities, no new privileges, a numeric user that is none of the IDs the firewall lets past the proxy or Tor, a
  read-only root, its data in a tmpfs (or a Podman volume kept with the start), the sandbox's resolver and hosts
  file, and limits of its own (memory, CPUs, processes). It is created and initialised first, and started only once
  it is proven to be in the pod's user namespace (and, with --vpn, in the VPN's network namespace with its kill
  switch). Like the agent's container it shares the pod's IPC namespace (System V and POSIX shared memory, message
  queues) and, with the network namespace, the abstract Unix sockets of the agent's sandbox: no more than the agent
  could reach itself, but use only an image you trust beside it. Keys of NAME[:KEY=VALUE,...] (no commas in values):

    image=IMAGE        your image (sandbox-ai images list); default: NAME
    port=PORT          a TCP port it listens on (repeatable); the agent reaches it at localhost:PORT
    ready=PORT|none    the agent starts once PORT accepts connections (default: the first port)
    ready-timeout=S    how long to wait for it, in seconds (default 60)
    env=KEY=VALUE      a variable (shown on the board and in the project file: nothing secret); env=KEY passes
                       the variable KEY of your environment (its value never shown)
    secret=KEY[=NAME]  KEY from the secret NAME of sandbox-ai secrets (default: KEY); the value never shown
    data=PATH          a writable folder (repeatable): a tmpfs that goes with the run, or with keep=yes a Podman
                       volume kept as long as the start is kept
    keep=yes|no        keep the data folders with the start (default no)
    user=UID[:GID]     the user it runs as (default: the image's own, read from it when it was added)
    read-only=yes|no   a read-only root file system (default yes)
    memory=SIZE cpus=N pids=N   its limits (default 512m, 1, 256)
    device=DEVICE      a device of this host for the service alone, never for the agent (repeatable): a path under
                       /dev or usb:VENDOR:PRODUCT[:SERIAL], checked as --device is; not in the modes high and paranoid
    cap=CAP[+CAP...]   Linux capabilities for its container alone (NET_RAW, NET_ADMIN, ... or ALL; the agent's gets
                       none of them): every one is taken, what each means is said at the start
    files=PATH         a folder of the run on this host at PATH (its log directory's service-files/): what it writes
                       there stays (sandbox-ai service files START, get START FILE)
    filter=EXPR        the pcap service's BPF filter (tcp port 443)
    cmd=COMMAND        the image's command replaced (words as a shell splits them; no shell runs them)
    entrypoint=COMMAND the image's entry point replaced (the same)

  sandbox-ai's own Containerfiles (sandbox-ai images templates; service-images/NAME) may bring the keys their
  service needs (service.json "spec": its ports, its device, its limits): --service NAME of such an image starts with
  them, and what you give yourself replaces them key by key. android-emulator (the Android emulator, headless, with
  /dev/kvm for itself: adb connect android-emulator:5555) and adb (an adb server for the USB device you give it) are
  such services, and pcap (tcpdump with NET_RAW alone: every packet of the sandbox's network into rotating pcap files
  of the run; the setting pcap_limit), and bench (a workbench: Debian with root where the agent installs anything,
  reached with `ssh bench`; its key pair made at every start, /work the agent's, its installs kept with the start:
  bench.py); an image that is built from Google's SDK downloads is built once you accepted their license
  (images build-image NAME --builtin NAME [--accept-android-sdk-license]).

Standard library only.
"""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import shlex
import subprocess
import sys
import tempfile
import threading
import time

LOADING = threading.RLock()  # the lazily loaded helper modules below
HERE = Path(__file__).resolve().parent

# -- your images --

NAME = r"[a-z0-9][a-z0-9_.-]{0,29}"  # as the variants' names: one list of names for both (images.valid_name)
REGISTRY_NAME = "user-images.json"
REGISTRY_LIMIT = 1 << 20
CONTAINERFILE_LIMIT = 1 << 20
IMAGE_TAG = "localhost/sandbox-ai-image-{name}:latest"  # an image of your own Containerfile
USER_IMAGE_LABEL = "sandbox-ai.user-image"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
IMAGE_ID = re.compile(r"(?:sha256:)?[0-9a-f]{64}")
DOMAIN = re.compile(r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}"
                    r"[A-Za-z0-9])?)*(?::[0-9]{1,5})?")
PATH_PART = re.compile(r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*")
TAG = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
UNCHECKED = ("unchecked: sandbox-ai has not reviewed this image; it is pinned to what was pulled or built when it "
             "was added, nothing more")
# The agent's layers (Containerfile.AGENT) are built for Debian 12 "bookworm", as the stock image's Node.js base:
# its package names (libasound2, libgtk-3-0 ... renamed in later releases) and Firejail's version.
BASE_DISTRIBUTION = {"ID": "debian", "VERSION_CODENAME": "bookworm"}


def config_dir():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai"


def registry_path():
    return config_dir() / REGISTRY_NAME


_images = None


def images_module():
    """images.py (its podman command line, location check, history and variants), loaded once."""
    global _images
    if _images is None:
        spec = importlib.util.spec_from_file_location("images_for_services", HERE / "images.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _images is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _images = loaded
    return _images


_fixes = None


def fixes_module():
    """fixes.py (the fix plan: what a start lacks and what makes each), loaded once."""
    global _fixes
    if _fixes is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_fixes_for_services", HERE / "fixes.py")
        with LOADING:
            if _fixes is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _fixes = loaded
    return _fixes


_launcher = None
# starts.py's launcher() when starts.py loaded this module (gc: the kept data volumes load no launcher; CI 13): one
# launcher for all of its modules, loaded only when one of them needs it.
_launcher_source = None


def launcher():
    global _launcher
    if _launcher is None and _launcher_source is not None:
        _launcher = _launcher_source()
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_services", HERE / "agent_sandbox.py")
        with LOADING:
            if _launcher is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _launcher = loaded
    return _launcher


def valid_name(name):
    return isinstance(name, str) and bool(re.fullmatch(NAME, name)) and name not in images_module().RESERVED


def parse_reference(ref):
    """{"domain", "path", "tag", "digest"} of an image reference as Podman and Docker read it: "redis" is
    docker.io/library/redis:latest, "ghcr.io/o/r@sha256:..." keeps its digest. ValueError for anything else."""
    if not isinstance(ref, str) or not ref or len(ref) > 512 or any(c.isspace() or ord(c) < 32 for c in ref):
        raise ValueError(f"not an image reference: {ref!r}")
    name, _, digest = ref.partition("@")
    if digest and not DIGEST.fullmatch(digest):
        raise ValueError(f"{ref}: a digest is sha256: and 64 hexadecimal digits")
    tag = None
    slash = name.rfind("/")
    if ":" in name[slash + 1:]:
        name, _, tag = name.rpartition(":")
        if not TAG.fullmatch(tag):
            raise ValueError(f"{ref}: not a valid tag {tag!r}")
    parts = name.split("/")
    if len(parts) > 1 and ("." in parts[0] or ":" in parts[0] or parts[0] == "localhost"):
        domain, parts = parts[0], parts[1:]
        if not DOMAIN.fullmatch(domain):
            raise ValueError(f"{ref}: not a valid registry {domain!r}")
    else:
        domain = "docker.io"
    if domain in ("docker.io", "index.docker.io", "registry-1.docker.io"):
        domain = "docker.io"
        if len(parts) == 1:
            parts = ["library", *parts]
    if not parts or not all(PATH_PART.fullmatch(part) for part in parts):
        raise ValueError(f"{ref}: a repository is lower-case letters, digits and . _ - between slashes")
    return {"domain": domain, "path": "/".join(parts), "tag": tag if tag or digest else "latest",
            "digest": digest or None}


def repository(parsed):
    return f"{parsed['domain']}/{parsed['path']}"


def pinned_reference(parsed, digest):
    return f"{repository(parsed)}@{digest}"


def default_name(parsed):
    """A name for an image of PARSED: the repository's last part, made a valid name."""
    base = re.sub(r"[^a-z0-9_.-]", "-", parsed["path"].rsplit("/", 1)[-1].lower())[:30].strip("._-") or "image"
    return base if valid_name(base) else f"{base[:26].rstrip('._-')}-img"


def read_registry(path=None):
    """{name: record} of your images; {} without a file. ValueError for a damaged one (it is never rewritten then)."""
    found, damaged = read_registry_parts(path)
    if damaged:
        name, problem = next(iter(damaged.items()))
        raise ValueError(f"{Path(path or registry_path())}: {name!r}: {problem}")
    return found


def read_registry_parts(path=None):
    """({name: record}, {name: why it is damaged}) of your images: a record sandbox-ai no longer takes (a name that
    became an agent's since, a hand edit) apart from the others, which stay usable - before, one such record made the
    whole file unreadable (images list failed, the Board's list was empty, every --service start was refused).
    ValueError for a file that cannot be read at all."""
    path = Path(path or registry_path())
    if not path.exists() and not path.is_symlink():
        return {}, {}
    data = images_module().read_limited(path, REGISTRY_LIMIT)
    try:
        document = json.loads(data)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{path}: {exc}") from None
    if not isinstance(document, dict) or document.get("version") != 1 or not isinstance(document.get("images"), dict):
        raise ValueError(f"{path}: expected version 1 with an object \"images\"")
    found, damaged = {}, {}
    for name, record in document["images"].items():
        problem = record_problem(name, record)
        if problem:
            damaged[name] = problem
        else:
            found[name] = record
    return found, damaged


def damaged_note(damaged):
    """What is said of the DAMAGED records ({name: why}) of your images: each left out, and where it is."""
    return [f"sandbox-ai images: the record of your image {name!r} in {registry_path()} is damaged ({problem}): left "
            "out; correct or delete it there, then add the image again" for name, problem in sorted(damaged.items())]


def record_problem(name, record):
    """Why NAME's RECORD cannot be used (a damaged or hand-edited file), else None."""
    if not valid_name(name):
        return "not a valid name"
    if not isinstance(record, dict) or record.get("kind") not in ("pulled", "built"):
        return "kind is pulled or built"
    if not isinstance(record.get("id"), str) or not IMAGE_ID.fullmatch(record["id"]):
        return "no image ID"
    if record["kind"] == "pulled":
        if not isinstance(record.get("image"), str) or not re.fullmatch(r".+@" + DIGEST.pattern, record["image"]):
            return "a pulled image is pinned by digest (repository@sha256:...)"
        try:
            parse_reference(record["image"])
        except ValueError as exc:
            return str(exc)
    elif record.get("image") != IMAGE_TAG.format(name=name):
        return f"a built image is {IMAGE_TAG.format(name=name)}"
    user = record.get("user")
    if user is not None and not (isinstance(user, str) and re.fullmatch(r"[0-9]{1,10}(?::[0-9]{1,10})?", user)):
        return "user is UID[:GID]"
    ports = record.get("ports", [])
    if not isinstance(ports, list) or not all(type(p) is int and 0 < p < 65536 for p in ports):
        return "ports is a list of TCP ports"
    if not isinstance(record.get("os", {}), dict):
        return "os is an object"
    return None


_filelock = None


def registry_lock():
    """The lock of a change of the record of your images (filelock.py, user-images.json.lock): `images pull` and
    `build-image` read it before their pull or build (minutes) and wrote it back whole after it, so of two run at the
    same time the first one's image was not recorded. A change reads the record anew under it."""
    global _filelock
    if _filelock is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_filelock_for_services", HERE / "filelock.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _filelock = loaded
    images_module().check_location(config_dir(), "Your images' records in")  # (before the lock file is made)
    return _filelock.locked(registry_path())


def record_entry(name, entry, replace):
    """ENTRY recorded as your image NAME in the record as it is now (another command may have changed it meanwhile);
    the record it was in before, or None."""
    with registry_lock():
        found = read_registry()
        name_taken(name, found, replace)  # (taken meanwhile by another pull or build of that name)
        previous = found.get(name)
        found[name] = entry
        write_registry(found)
    return previous


def write_registry(found):
    images = images_module()
    images.check_location(config_dir(), "Your images' records in")
    document = {"version": 1, "images": {name: found[name] for name in sorted(found)}}
    images.write_private(registry_path(), (json.dumps(document, indent=2) + "\n").encode())


def record(name, found=None):
    """The record of your image NAME, else ValueError naming what to do."""
    found = read_registry() if found is None else found
    if name not in found:
        raise ValueError(f"no image {name} of yours; add it with: sandbox-ai images pull REFERENCE --as {name} (or "
                         f"sandbox-ai images build-image {name} --file Containerfile); see sandbox-ai images list")
    return found[name]


def record_or_pulled(name, run=None, out=print, read=None):
    """The record of your image NAME; one that is not there pulled first after a question on a terminal - its
    registry reference is the human's to type (empty: nothing pulled) -, as `images pull REFERENCE --as NAME` does.
    Before, "add it with: sandbox-ai images pull REFERENCE --as NAME" ended it (dead-end round R19)."""
    found = read_registry()
    if name in found or not valid_name(name) or not fixes_module().on_terminal():
        return record(name, found)
    question = (f"agent-sandbox: no image {name} of yours: the registry image to pull as {name} (e.g. "
                "docker.io/library/alpine:3.21; empty: none) ")
    try:  # (as typed: a tag may have capitals - fixes.answer lower-cases)
        said = (read(question) if read is not None else (print(question, end="", file=sys.stderr, flush=True)
                                                         or input())).strip()
    except EOFError:
        said = ""
    if not said:
        return record(name, found)
    return pull(said, name, run=run, out=out)[1]


def run_podman(argv, run=None, capture=True, timeout=600, env=None):
    """ARGV (podman ...) run; its output captured, or with CAPTURE False shown as it goes - on standard error
    (podman_output): standard output is the command's answer, and with --json the JSON alone."""
    run = run or subprocess.run
    kwargs = {"capture_output": True, "text": True} if capture else {"stdout": podman_output()}
    return run(argv, stdin=subprocess.DEVNULL, timeout=timeout, **kwargs, **({"env": env} if env else {}))


def podman_output():
    """Where podman's own output goes when it is shown: standard error. `podman pull` prints the image's ID and
    `podman build` its steps on standard output, which came before the JSON of `images pull|build-image --json` (CI:
    "Expecting value: line 1 column 1"). None (inherited) only where standard error has no descriptor."""
    try:
        sys.stderr.fileno()
    except (AttributeError, OSError, ValueError):
        return None
    return sys.stderr


def inspect_image(image, podman, run=None):
    """The inspect document of IMAGE (a reference or an ID), or None."""
    result = run_podman([*podman, "image", "inspect", "--format", "json", image], run, timeout=60)
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout)[0]
    except (ValueError, IndexError, TypeError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


TAR_SLACK = 64 << 10  # what a tar stream of one file holds beyond the file: its headers, padding and end blocks
_THROUGH_RUN = object()


def copy_bounded(argv, cap):
    """The standard output of ARGV (podman cp CONTAINER:PATH -), read as a stream: None once it holds more than CAP
    bytes (the copy is killed then: nothing of an image decides how much this process reads), or when it fails."""
    process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    chunks, total = [], 0
    try:
        while True:
            chunk = process.stdout.read(min(1 << 16, cap + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total > cap:
                return None
        return b"".join(chunks) if process.wait(timeout=120) == 0 else None
    finally:
        if process.poll() is None:
            process.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(timeout=10)


def image_file(image, path, podman, run=None, limit=1 << 20, copy=_THROUGH_RUN):
    """The text of PATH in IMAGE, read without running anything of the image: a container is created (never
    started), the file copied out of it as a tar stream, the container removed. None when it cannot be read - and
    for anything but one regular file of at most LIMIT bytes (a directory, a device, a FIFO, a link to another file,
    more than one member; /etc/os-release may be a symbolic link to /usr/lib/os-release). The stream is read only up
    to LIMIT and a tar header's slack (copy_bounded). RUN: podman's runner (tests); the copy goes through it too
    unless COPY is None (then, as without RUN, it streams through copy_bounded)."""
    import tarfile
    cap = limit + TAR_SLACK
    try:
        created = run_podman([*podman, "create", "--pull=never", "--network=none", "--entrypoint=/nonexistent", image],
                             run, timeout=120)
        made = created.stdout.decode("utf-8", "replace") if isinstance(created.stdout, bytes) else \
            str(created.stdout or "")
        if created.returncode != 0 or not made.strip():
            return None
        container = made.strip().splitlines()[-1]
        argv = [*podman, "cp", f"{container}:{path}", "-"]
        try:
            if run is not None and copy is _THROUGH_RUN:
                copied = run(argv, capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
                data = copied.stdout if isinstance(copied.stdout, bytes) else str(copied.stdout or "").encode()
                data = data if copied.returncode == 0 and len(data) <= cap else None
            else:
                data = copy_bounded(argv, cap)
        finally:
            run_podman([*podman, "rm", "--force", container], run, timeout=120)
        if data is None:
            return None
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            members = archive.getmembers()
            if len(members) != 1:
                return None  # a directory (its entries follow), or more than the one file asked for
            member = members[0]
            if member.issym():  # /etc/os-release -> ../usr/lib/os-release
                return image_file(image, "/usr/lib/os-release", podman, run, limit, copy) \
                    if path == "/etc/os-release" else None
            if member.isreg() and 0 <= member.size <= limit:
                return archive.extractfile(member).read(limit + 1)[:limit].decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError, tarfile.TarError, IndexError, ValueError):
        return None
    return None


def os_release(text):
    """{KEY: value} of an os-release file."""
    found = {}
    for line in (text or "").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and re.fullmatch(r"[A-Z_][A-Z0-9_]{0,40}", key):
            try:
                words = shlex.split(value)
            except ValueError:
                continue
            found[key] = words[0][:200] if words else ""
    return {key: found[key] for key in ("ID", "ID_LIKE", "VERSION_ID", "VERSION_CODENAME", "PRETTY_NAME")
            if key in found}


def passwd_entry(text, user):
    """(uid, gid) of USER in the passwd TEXT (the first match, as the engine reads it), or None."""
    for line in (text or "").splitlines():
        fields = line.strip().split(":")
        if len(fields) >= 4 and fields[0].strip() == user:
            try:
                return int(fields[2].strip()), int(fields[3].strip())
            except ValueError:
                return None
    return None


def numeric_user(config_user, passwd):
    """The image's configured user as "UID:GID" (the engine would resolve a name in the image's /etc/passwd; a
    service runs with the number, so that the firewall's checks hold for what it really is), "0:0" for none or root,
    None when a name cannot be resolved."""
    user, _, group = str(config_user or "").strip().partition(":")
    if not user or user == "root":
        return "0:0" if not group or group in ("0", "root") else None
    if re.fullmatch(r"[0-9]{1,10}", user):
        uid, gid = int(user), None
    else:
        entry = passwd_entry(passwd, user)
        if entry is None:
            return None
        uid, gid = entry
    if group:
        if not re.fullmatch(r"[0-9]{1,10}", group):
            return None  # a group name: not resolved here
        gid = int(group)
    return f"{uid}:{gid if gid is not None else uid}"


def exposed_ports(data):
    ports = []
    for key in ((data.get("Config") or {}).get("ExposedPorts") or {}):
        number, _, proto = str(key).partition("/")
        if number.isdigit() and proto in ("", "tcp") and 0 < int(number) < 65536:
            ports.append(int(number))
    return sorted(set(ports))[:32]


def describe_image(data, podman, image, run=None):
    """What a record keeps of an image: its ID, user, ports, platform, operating system."""
    config = data.get("Config") or {}
    passwd = image_file(image, "/etc/passwd", podman, run)
    release = os_release(image_file(image, "/etc/os-release", podman, run))
    loader = sorted({entry.partition("=")[0] for entry in config.get("Env") or []
                     if entry.partition("=")[0] in images_module().LOADER_ENV})
    return {"id": str(data.get("Id") or ""), "created": str(data.get("Created") or "")[:19],
            "size": int(data.get("Size") or 0), "config_user": str(config.get("User") or ""),
            "user": numeric_user(config.get("User"), passwd), "ports": exposed_ports(data),
            "platform": f"{data.get('Os') or '?'}/{data.get('Architecture') or '?'}", "os": release,
            **({"loader_env": loader} if loader else {})}


def name_taken(name, found, replace):
    """NAME checked as the name of one of your images (FOUND: the record): REPLACE, or True when the image of that
    name is to be replaced (asked on a terminal); ValueError otherwise."""
    if not valid_name(name) or not images_module().taggable(name):
        raise ValueError(f"{name!r}: a name is {images_module().NAME_RULE}, and not one of "
                         f"{', '.join(sorted(images_module().RESERVED))}")
    if any(variant == name for variant, _ in images_module().variants()):
        raise ValueError(f"{name} is the name of an image variant (sandbox-ai images new); choose another one")
    if name in found and not replace:
        said = f"you have an image {name} already ({found[name].get('ref') or found[name]['image']})"
        # (replaced after a yes on a terminal - No first: what uses it gets the new one; dead-end round R19)
        if fixes_module().choice_asked(f"{said}: replace it"):
            return True
        raise ValueError(f"{said}; --replace pins it anew, or choose another name with --as NAME")
    return replace


def warning(name, entry):
    where = entry.get("ref") or entry.get("containerfile") or entry["image"]
    return (f"WARNING: {name} ({where}) is UNCHECKED - {UNCHECKED}. A service of it runs behind the sandbox's "
            "firewall and proxy like the agent; as a variant's base it runs the sandbox's own supervisor (firewall, "
            "proxy, approvals): use only an image you trust there")


def pull(ref, name=None, replace=False, podman=None, run=None, out=print):
    """Pull REF once (explicitly: never at a start) and record it, pinned by its digest. Returns (name, record)."""
    parsed = parse_reference(ref)
    if parsed["domain"] == "localhost":
        raise ValueError(f"{ref}: a local image is no registry's; build yours with sandbox-ai images build-image")
    found = read_registry()
    name = name or default_name(parsed)
    replace = name_taken(name, found, replace)
    podman = podman or images_module().podman()
    wanted = f"{repository(parsed)}@{parsed['digest']}" if parsed["digest"] else f"{repository(parsed)}:{parsed['tag']}"
    out(f"sandbox-ai images: pulling {wanted} (once: starts never pull)")
    pulled = run_podman([*podman, "pull", wanted], run, capture=False, timeout=3600)
    if pulled.returncode != 0:
        raise ValueError(f"podman pull {wanted} failed (exit status {pulled.returncode})")
    data = inspect_image(wanted, podman, run)
    if data is None:
        raise ValueError(f"{wanted} was pulled but cannot be inspected")
    digest = parsed["digest"] or repo_digest(data, repository(parsed))
    if digest is None:
        raise ValueError(f"{wanted}: Podman names no digest of {repository(parsed)} for it; pull it by digest: "
                         f"sandbox-ai images pull {repository(parsed)}@sha256:...")
    image = pinned_reference(parsed, digest)
    entry = {"kind": "pulled", "ref": ref, "image": image, "digest": digest, "reviewed": False,
             "added": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **describe_image(data, podman, image, run)}
    previous = record_entry(name, entry, replace)
    images_module().remember("pull", name, ref=ref, image=image, id=entry["id"][:19],
                             **({"replaced": previous.get("image")} if previous else {}))
    out(f"sandbox-ai images: {name} = {image}")
    out(f"sandbox-ai images: {warning(name, entry)}")
    return name, entry


def repo_digest(data, repo):
    """The digest under which REPO names the image of the inspect DATA: its own manifest's ("Digest") when the
    repository lists it, else the repository's first."""
    listed = []
    for value in data.get("RepoDigests") or []:
        try:
            parsed = parse_reference(str(value))
        except ValueError:
            continue
        if parsed["digest"] and repository(parsed) == repo:
            listed.append(parsed["digest"])
    own = str(data.get("Digest") or "")
    if own in listed:
        return own
    return listed[0] if listed else (own if DIGEST.fullmatch(own) else None)


# -- your own Containerfiles --

def external_images(text):
    """[(line, reference)] of the images TEXT (a Containerfile) takes from outside: every FROM that is no stage
    of its own (or scratch), every COPY --from=IMAGE. ValueError for what cannot be pinned (a variable in an image
    reference, RUN --mount=...,from=IMAGE, an escape character other than the backslash)."""
    # Parser directives (# NAME=VALUE before anything else): another escape character makes the engine join lines
    # otherwise than logical_lines does - a FROM after "RUN echo \" would be an instruction of its own, never pinned.
    for number, line in enumerate(text.split("\n"), 1):
        directive = re.fullmatch(r"\s*#\s*([A-Za-z]+)\s*=\s*(.*?)\s*", line)
        if not directive:
            break
        if directive[1].lower() == "escape" and directive[2] != "\\":
            raise ValueError(f"line {number}: # escape={directive[2]}: only the backslash escapes in a Containerfile "
                             "sandbox-ai pins (its lines are read as the engine reads them then)")
    lines = images_module().logical_lines(text)
    found, seen = [], set()  # seen: the stages named so far (FROM a later stage's name is an image)
    for first, _, keyword, arguments in lines:
        words = arguments.split()
        if keyword == "FROM":
            words = [w for w in words if not w.startswith("--platform")]
            if not words:
                raise ValueError(f"line {first}: FROM names no image")
            image = words[0]
            if image.lower() == "scratch" or image.lower() in seen:
                pass
            elif "$" in image:
                raise ValueError(f"line {first}: FROM {image}: a variable cannot be pinned; write the image itself")
            else:
                found.append((first, image))
            if len(words) >= 3 and words[-2].lower() == "as":
                seen.add(words[-1].lower())
        elif keyword in ("COPY", "ADD"):
            for word in words:
                if word.startswith("--from="):
                    source = word[len("--from="):]
                    if source.lower() in seen or source.isdigit():
                        continue
                    if "$" in source:
                        raise ValueError(f"line {first}: {word}: a variable cannot be pinned; write the image itself")
                    found.append((first, source))
        elif keyword == "RUN":
            for word in words:
                if word.startswith("--mount="):
                    for option in word[len("--mount="):].split(","):
                        key, _, value = option.partition("=")
                        if key == "from" and value.lower() not in seen and not value.isdigit():
                            raise ValueError(f"line {first}: RUN --mount from={value}: an image there cannot be "
                                             "pinned; COPY --from it in a stage instead")
    return found


def pin_containerfile(text, pins):
    """TEXT with every external image of external_images replaced by its pinned reference in PINS ({ref: pinned})."""
    lines = text.split("\n")
    for number, ref in external_images(text):
        index = number - 1
        pattern = re.compile(r"(?<![^\s=])" + re.escape(ref) + r"(?=\s|$)")
        # the logical instruction may continue over several lines: the reference is in the first that has it
        for at in range(index, len(lines)):
            if pattern.search(lines[at]):
                lines[at] = pattern.sub(pins[ref], lines[at], count=1)
                break
    return "\n".join(lines)


# Containerfiles that come with sandbox-ai, for the showcase presets' services: sandbox-ai images build-image NAME
# --builtin TEMPLATE builds service-images/TEMPLATE/Containerfile in its folder, pinned and recorded as one of yours.
BUILTIN_IMAGES = HERE / "service-images"


def builtin_images():
    """{template: what it is (the first comment line of its Containerfile)} of sandbox-ai's own Containerfiles."""
    found = {}
    if BUILTIN_IMAGES.is_dir():
        for folder in sorted(BUILTIN_IMAGES.iterdir()):
            path = folder / "Containerfile"
            if path.is_file():
                text = path.read_text(errors="replace")
                found[folder.name] = next((line.lstrip("#").strip() for line in text.splitlines()
                                           if line.startswith("#") and line.lstrip("#").strip()), folder.name)
    return found


TEMPLATE_KEYS = frozenset({"spec", "build_network", "terms", "arches", "context", "about", "root", "build_disk",
                           "version", "connect"})
TEMPLATE_LIMIT = 64 << 10


def template_info(template):
    """What sandbox-ai's own Containerfile TEMPLATE says of itself beside it (service-images/TEMPLATE/service.json; {}
    without one): "spec" - the keys of --service its service starts with (KEY=VALUE,...: its ports, its device, its
    limits) -, "build_network" (its RUN steps fetch: built with the network), "terms" (the license its downloads are
    under: toolchain_recipes.TERMS, accepted before it is built), "arches" (the machines it can be built on),
    "context" (files of sandbox/ its build takes besides its own folder's, found there as shared/NAME), "about",
    "root" (why its service runs as the container's root, when it does), "build_disk" (the space its build takes in
    Podman's storage, 20g: bytes here, 0 when it does not say; build_space looks at it first).
    ValueError for a file that is not that: it comes with sandbox-ai, but its spec becomes podman's arguments."""
    path = BUILTIN_IMAGES / str(template) / "service.json"
    if not re.fullmatch(NAME, str(template)) or not path.is_file():
        return {}
    try:
        info = json.loads(images_module().read_limited(path, TEMPLATE_LIMIT))
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{path}: {exc}") from None
    if not isinstance(info, dict) or set(info) - TEMPLATE_KEYS:
        raise ValueError(f"{path}: expected {{{', '.join(sorted(TEMPLATE_KEYS))}}}")
    spec = info.get("spec", "")
    if not isinstance(spec, str):
        raise ValueError(f"{path}: spec is KEY=VALUE,...")
    parse_spec(f"{template}:{spec}" if spec else str(template))
    if info.get("terms") is not None and info["terms"] not in recipes_module().TERMS:
        raise ValueError(f"{path}: the license {info['terms']!r} is none sandbox-ai knows")
    arches = info.get("arches", [])
    context = info.get("context", [])
    if not isinstance(arches, list) or not all(isinstance(arch, str) for arch in arches) or \
            not isinstance(context, list) or not all(
                isinstance(item, str) and re.fullmatch(r"[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+){0,5}", item)
                and ".." not in item.split("/") for item in context):
        raise ValueError(f"{path}: arches and context are lists of names")
    disk = re.fullmatch(r"([0-9]{1,4})g", str(info.get("build_disk", "0g")))
    if not disk:
        raise ValueError(f"{path}: build_disk is a size in GiB (20g)")
    connect = None
    if info.get("connect") is not None:  # a ready service (service_ready.py): how the agent connects to it
        try:
            connect = ready_module().check_connect(info["connect"], parse_spec(f"{template}:{spec}"))
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from None
    if not isinstance(info.get("version", ""), str):
        raise ValueError(f"{path}: version is a text")
    return {"build_disk": int(disk.group(1)) << 30, "spec": spec, "build_network": info.get("build_network") is True, "terms": info.get("terms"),
            "arches": list(arches), "context": list(context), "about": str(info.get("about") or ""),
            "root": str(info.get("root") or ""), "version": str(info.get("version") or ""),
            **({"connect": connect} if connect else {})}


_ready = None


class _Here:
    """This module's globals as attributes: service_ready.py's services(), bound to this copy of services.py."""
    def __getattr__(self, name):
        try:
            return globals()[name]
        except KeyError:
            raise AttributeError(name) from None


def ready_module():
    """service_ready.py (the ready services: postgres, redis ... - their ports, passwords, the agent's variables),
    loaded once for this copy of services.py."""
    global _ready
    if _ready is None:
        with LOADING:
            if _ready is None:
                spec = importlib.util.spec_from_file_location("sandbox_ai_service_ready", HERE / "service_ready.py")
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                loaded._services = _Here()
                _ready = loaded
    return _ready


_recipes = None


def recipes_module():
    """toolchain_recipes.py (the licenses a download may be under, and how one is accepted), loaded once."""
    global _recipes
    if _recipes is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_recipes_for_services", HERE / "toolchain_recipes.py")
        with LOADING:
            if _recipes is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _recipes = loaded
    return _recipes


def template_terms(template):
    """{"id", "title", "by", "url", "option", "says"} of the license sandbox-ai's own Containerfile TEMPLATE's
    downloads are under, or None."""
    ident = template_info(template).get("terms") if template else None
    return {"id": ident, **recipes_module().TERMS[ident]} if ident else None


def with_template(value, template):
    """The --service VALUE with the keys sandbox-ai's own Containerfile TEMPLATE brings for its service (template_info
    "spec"), each only where VALUE names no such key itself (a port of yours replaces its ports, a memory= its
    memory)."""
    spec = template_info(template).get("spec") if template else ""
    if not spec:
        return value
    name, _, rest = value.partition(":")
    mine = [item for item in rest.split(",") if item]
    given = {item.partition("=")[0].strip() for item in mine}
    if "port" in given:  # (ports of your own: the template's ready= names one of its ports)
        given |= {"ready", "ready-timeout"}
    # A variable (env=, secret=) replaces the template's of its name alone: env=POSTGRES_DB=app keeps its others.
    variables = {item.partition("=")[2].partition("=")[0] for item in mine if item.partition("=")[0].strip() in
                 ("env", "secret")}

    def theirs(item):
        key = item.partition("=")[0].strip()
        if key in ("env", "secret"):
            return item.partition("=")[2].partition("=")[0] not in variables
        return key not in given
    return name + ":" + ",".join([*mine, *(item for item in spec.split(",") if theirs(item))])


def builtin_containerfile(template):
    """The path of sandbox-ai's own Containerfile TEMPLATE; ValueError naming those there are."""
    found = builtin_images()
    if template not in found:
        raise ValueError(f"--builtin {template}: no Containerfile {template} of sandbox-ai; there are: "
                         f"{', '.join(found) or 'none'}")
    return BUILTIN_IMAGES / template / "Containerfile"


def templates(found=None):
    """[{template, description, image, built, spec, build_network, terms, arches, about}] of sandbox-ai's own
    Containerfiles (builtin_images, template_info): IMAGE is the name
    an image of it gets when a start needs it (the template's own), BUILT the names of your images built from it
    (FOUND: read_registry_parts; a record that cannot be read: none)."""
    if found is None:
        try:
            found = read_registry_parts()[0]
        except ValueError:
            found = {}
    rows = []
    for template, description in builtin_images().items():
        info = template_info(template)
        terms = template_terms(template)
        rows.append({"template": template, "description": description, "image": template,
                     "built": sorted(name for name, entry in found.items() if entry.get("builtin") == template),
                     # what its service starts with (--service NAME: these keys, unless you give them), whether its
                     # build fetches (the network), the license its downloads are under, where it can be built
                     "spec": info.get("spec", ""), "build_network": bool(info.get("build_network")),
                     "terms": {key: terms[key] for key in ("id", "title", "by", "url", "option")} if terms else None,
                     "arches": info.get("arches", []), "about": info.get("about", ""),
                     # a ready service (--service postgres: service_ready.py): its release and the agent's variables
                     "version": info.get("version", ""), "ready": bool(info.get("connect")),
                     "variables": list((info.get("connect") or {}).get("variables") or [])})
    return rows


BUILD_NETWORK_NOTE = ("its RUN steps reach the network from this host directly - outside the sandbox's firewall, VPN "
                      "and Tor, with your own address")


def machine_arch(value=None):
    """This machine's architecture as sandbox-ai names it (x86_64, aarch64)."""
    import platform
    value = (value or platform.machine()).lower()
    return {"amd64": "x86_64", "x64": "x86_64", "arm64": "aarch64"}.get(value, value)


def composed_context(folder, shared, scratch):
    """The build context of one of sandbox-ai's own Containerfiles that takes files of sandbox/ besides its folder's
    (template_info "context"): a copy of FOLDER in SCRATCH with each of SHARED as shared/NAME beside it."""
    import shutil
    target = Path(scratch) / "context"
    shutil.copytree(folder, target, symlinks=False)
    for item in shared:
        source = HERE / item
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"{source}: a file of sandbox-ai the build takes is not there")
        (target / "shared").mkdir(exist_ok=True)
        shutil.copyfile(source, target / "shared" / source.name)
    return target


def build_space(builtin, info, podman, run):
    """None, or why the service image BUILTIN (its template_info INFO: "build_disk") cannot be built here: less free
    in Podman's storage (podman info: GraphRoot) than its build takes - said before anything is pulled or fetched
    (user report 2026-12-03: unzip's "write error (disk full?)" after 2 GiB fetched). Nothing said when Podman does
    not name its storage."""
    wanted = info.get("build_disk") or 0
    if not wanted:
        return None
    try:
        found = run_podman([*podman, "info", "--format", "{{.Store.GraphRoot}}"], run, timeout=60)
    except (ValueError, OSError, subprocess.SubprocessError):  # (no Podman here: said where it is needed, as before)
        return None
    store = (found.stdout or "").strip() if found.returncode == 0 and isinstance(found.stdout, str) else ""
    if not store.startswith("/"):
        return None
    try:
        free = shutil.disk_usage(store).free
    except OSError:
        return None
    if free >= wanted:
        return None
    return (f"the service image {builtin} needs about {wanted >> 30} GiB free in Podman's storage while it is built "
            f"({store}); {free >> 30} GiB are free there: podman system df shows what takes it, podman image prune or "
            "podman system prune frees space - then build it again")


def build(name, file, context=None, replace=False, podman=None, run=None, out=print, trust_agent_written=False,
          network=False, builtin=None, derived=None, accepted=False, mode=None, terminal=None, read=None,
          machine=None):
    """Build your Containerfile FILE (in CONTEXT, default its folder) as your image NAME: each image it takes from
    outside pulled once and pinned by digest in the Containerfile that is built (podman build --pull=never), the
    result recorded by its image ID. A Containerfile or context where a sandbox can write (an agent could have
    changed it) is refused unless TRUST_AGENT_WRITTEN (--trust-agent-written: you reviewed it). Its RUN steps get no
    network (--network=none) unless NETWORK (--build-network: this host's own, outside the sandbox's firewall, VPN
    and Tor). BUILTIN: the name of one of sandbox-ai's own Containerfiles (service-images) instead of FILE; what it
    says of itself (template_info) holds: one that fetches is built with the network (said), one whose downloads are
    under a license only once you accepted it - ACCEPTED (--accept-android-sdk-license) or a yes on this terminal
    (TERMINAL, READ: tests), never asked in the modes high and paranoid (MODE) -, one for other machines (MACHINE:
    this one's architecture) is refused. Returns (name, record)."""
    images = images_module()
    found = read_registry()
    replace = name_taken(name, found, replace)
    info, agreed = {}, None
    if builtin:
        if context:
            raise ValueError("--builtin builds in its own folder: no --context with it")
        file = builtin_containerfile(builtin)
        info = template_info(builtin)
        arch = machine_arch(machine)
        if info.get("arches") and arch not in info["arches"]:
            raise ValueError(f"--builtin {builtin}: it is built for {', '.join(info['arches'])} only, this machine is "
                             f"{arch}" + (f" ({info['about']})" if info.get("about") else ""))
        try:  # (no Podman here: said where it is needed, as before)
            engine = podman or images.podman()
        except ValueError:
            engine = None
        refused = build_space(builtin, info, engine, run) if engine else None
        if refused:
            raise ValueError(refused)
        terms = template_terms(builtin)
        if terms:
            how = recipes_module().accept(
                terms, f"what the service image {builtin} is built from", f"sandbox-ai images build-image {name} "
                f"--builtin {builtin}", accepted, mode, terminal, read, lambda text: out(f"sandbox-ai images: {text}"))
            agreed = {"id": terms["id"], "how": how, "accepted": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        if info.get("build_network") and not network:
            network = True
            out(f"sandbox-ai images: {builtin} fetches what it is built from (sandbox-ai's own Containerfile names "
                "each download)")
    path = Path(os.path.abspath(os.path.expanduser(str(file))))
    folder = Path(os.path.abspath(os.path.expanduser(str(context)))) if context else path.parent
    if not folder.is_dir():
        raise ValueError(f"--context {folder}: not a folder")
    agent_written = False
    # (and each file of sandbox-ai one of its own Containerfiles takes besides its folder: composed_context)
    for where, what in ((path, "the Containerfile"), (folder, "the build context"),
                        *((HERE / item, "a file the build takes") for item in info.get("context", []))):
        try:
            images.check_location(where, what)
        except ValueError as exc:
            if not trust_agent_written:
                error = ValueError(f"{exc}: an agent could have changed it, and its build runs on this host. Review "
                                   "it (the Containerfile and every file it copies), then build with "
                                   "--trust-agent-written - or copy them to a folder of your own")
                error.agent_written = True  # (a terminal is asked: the human's yes alone - main; dead-end R10)
                raise error from None
            agent_written = True
            out(f"sandbox-ai images: {exc}: trusted as reviewed (--trust-agent-written)")
    if network:
        out(f"sandbox-ai images: --build-network: {BUILD_NETWORK_NOTE}")
    text = images.read_limited(path, CONTAINERFILE_LIMIT).decode("utf-8", "replace")
    podman = podman or images.podman()
    pins, sources = {}, []
    for _, ref in external_images(text):
        if ref in pins:
            continue
        parsed = parse_reference(ref)
        wanted = f"{repository(parsed)}@{parsed['digest']}" if parsed["digest"] else \
            f"{repository(parsed)}:{parsed['tag']}"
        if parsed["domain"] == "localhost":
            data = inspect_image(wanted, podman, run)
            if data is None:
                raise ValueError(f"{ref}: no such local image")
            pins[ref] = str(data.get("Id") or "").removeprefix("sha256:")
            sources.append({"ref": ref, "pinned": pins[ref], "local": True})
            continue
        out(f"sandbox-ai images: pulling {wanted} for {path.name} (once, pinned by digest)")
        pulled = run_podman([*podman, "pull", wanted], run, capture=False, timeout=3600)
        if pulled.returncode != 0:
            raise ValueError(f"podman pull {wanted} failed (exit status {pulled.returncode})")
        data = inspect_image(wanted, podman, run)
        digest = parsed["digest"] or (repo_digest(data, repository(parsed)) if data else None)
        if digest is None:
            raise ValueError(f"{wanted}: Podman names no digest for it")
        pins[ref] = pinned_reference(parsed, digest)
        sources.append({"ref": ref, "pinned": pins[ref]})
    pinned_text = pin_containerfile(text, pins)
    tag = IMAGE_TAG.format(name=name)
    with tempfile.TemporaryDirectory(prefix="sandbox-ai-user-image-") as scratch:
        generated = Path(scratch) / "Containerfile"
        generated.write_text(pinned_text)
        built_in = composed_context(folder, info["context"], scratch) if info.get("context") else folder
        argv = [*podman, "build", "--pull=never", *([] if network else ["--network=none"]), "--file", str(generated),
                "--tag", tag,
                "--label", f"{USER_IMAGE_LABEL}={name}", str(built_in)]
        built = run_podman(argv, run, capture=False, timeout=7200)
    if built.returncode != 0:
        images.remember("build-image-failed", name, containerfile=str(path))
        raise ValueError(f"podman build of {path} failed (exit status {built.returncode})" + (
            "; its RUN steps had no network: --build-network gives them this host's (outside the sandbox's firewall, "
            "VPN and Tor)" if not network else ""))
    data = inspect_image(tag, podman, run)
    if data is None:
        raise ValueError(f"{tag} was built but cannot be inspected")
    # derived (images derive): its Containerfile was generated in a folder of its own, gone after the build
    entry = {"kind": "built", "image": tag,
             "containerfile": f"{derived['from']} + {' '.join(derived['packages'])}" if derived else str(path),
             "context": None if derived else str(folder),
             "containerfile_sha256": hashlib.sha256(text.encode()).hexdigest(), "from": sources, "reviewed": False,
             "build_network": bool(network), "agent_written": agent_written,
             **({"builtin": builtin} if builtin else {}), **({"derived": derived} if derived else {}),
             **({"terms": agreed} if agreed else {}),  # (the license accepted for what it was built from)
             "added": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             **describe_image(data, podman, str(data.get("Id") or tag), run)}
    record_entry(name, entry, replace)
    images.remember("build-image", name, containerfile=str(path), id=entry["id"][:19],
                    pinned=[source["pinned"] for source in sources])
    out(f"sandbox-ai images: {name} = {tag} ({entry['id'][:19]})")
    out(f"sandbox-ai images: {warning(name, entry)}")
    return name, entry


def users_of(name):
    """The variants whose base is your image NAME."""
    images, found = images_module(), []
    for variant, _ in images.variants():
        try:
            if images.load(variant, strict=False)[0].get("base") == name:
                found.append(variant)
        except ValueError:
            continue
    return found


def remove(name, keep_image=False, podman=None, run=None):
    """Forget your image NAME (and remove its image unless KEEP_IMAGE). Refused while a variant is based on it - on a
    terminal asked first (No first) to put those variants back on their agent's own base (images extend VARIANT
    --no-base, each), then forgotten (dead-end round R19: "remove them first" to type, then the remove again)."""
    using = users_of(name)
    if using and fixes_module().choice_asked(f"{name} is the base of the variant(s) {', '.join(using)}: put them back "
                                             f"on their agent's own base and forget {name}"):
        for variant in using:
            command = ["sandbox-ai", "images", "extend", variant, "--no-base"]
            status = fixes_module().run_one(command, True)[0]
            if status != 0:
                raise ValueError(f"{fixes_module().command_text(command)} ended with status {status}: {name} stays")
    with registry_lock():
        found = read_registry()
        entry = record(name, found)
        using = users_of(name)
        if using:
            raise ValueError(f"{name} is the base of the variant(s) {', '.join(using)}; give them another base or "
                             "remove them first (sandbox-ai images extend VARIANT --no-base, or images remove VARIANT)")
        del found[name]
        try:
            write_registry(found)
            full = None
        except OSError as exc:
            # A full disk: the registry's new copy does not fit - the image goes first (what frees), then it is
            # written again; never "no space left" with nothing freed (disk-full audit 2027-01-01)
            if keep_image or exc.errno not in (28, 122):  # (ENOSPC, EDQUOT)
                raise
            full = exc
    notes = []
    if not keep_image:
        podman = podman or images_module().podman()
        result = run_podman([*podman, "image", "rm", entry["image"]], run, timeout=120)
        said = (result.stderr or "").strip()
        if result.returncode != 0 and "image not known" not in said:
            notes.append(f"the image {entry['image']} stays: " + (
                "the disk is full - Podman cannot even write its image list (sandbox-ai gc --check shows what can be "
                "freed)" if DISK_FULL.search(said) else said[-300:]))
    if full is not None:
        with registry_lock():
            found = read_registry()
            found.pop(name, None)
            write_registry(found)  # (still full: said as the disk that is full - main.full_said)
    with contextlib.suppress(OSError):  # (its history line: never the remove's failure)
        images_module().remember("forget", name, image=entry["image"])
    return notes


def present_ids(podman, run=None):
    """The full IDs of the images in Podman's store, or None when it cannot be asked."""
    try:
        result = run_podman([*podman, "images", "--no-trunc", "--format", "{{.ID}}"], run, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return {line.strip().removeprefix("sha256:") for line in (result.stdout or "").splitlines() if line.strip()}


def base_problem(entry):
    """Why your image ENTRY cannot be a variant's base, else None."""
    release = entry.get("os") or {}
    if entry.get("loader_env"):
        return (f"its configuration sets {', '.join(entry['loader_env'])}, which would load code into the sandbox's "
                "own supervisor")
    if not release:
        return "its operating system is unknown (no /etc/os-release): the agent's layers need Debian 12 (bookworm)"
    if release.get("ID") != BASE_DISTRIBUTION["ID"] or release.get("VERSION_CODENAME") != \
            BASE_DISTRIBUTION["VERSION_CODENAME"]:
        what = release.get("PRETTY_NAME") or f"{release.get('ID', '?')} {release.get('VERSION_ID', '')}".strip()
        return (f"it is {what}; the agent's layers (sandbox-ai's Containerfile: Firejail, nftables, the libraries of "
                "the display) are built for Debian 12 (bookworm), as the stock image: choose the image's bookworm "
                "variant (e.g. python:3.12-bookworm, node:22-bookworm, golang:1.23-bookworm, rust:1-bookworm)")
    if not str(entry.get("platform", "")).startswith("linux/"):
        return f"it is an image for {entry.get('platform')}"
    return None


def listing(podman=None, run=None, check=True, damaged=None):
    """[{name, ...record, present, unchecked, used_by, base_problem}] of your images; PRESENT is None when Podman
    could not be asked (or CHECK is false). A damaged record is left out (DAMAGED, a dict, gets {name: why})."""
    found, left_out = read_registry_parts()
    if damaged is not None:
        damaged.update(left_out)
    ids = present_ids(podman or images_module().podman(), run) if check and found else None
    rows = []
    for name in sorted(found):
        entry = dict(found[name])
        entry.update(name=name, unchecked=not entry.get("reviewed"), used_by=users_of(name),
                     present=None if ids is None else entry["id"].removeprefix("sha256:") in ids,
                     base_problem=base_problem(entry))
        rows.append(entry)
    return rows


def show_rows(rows, out):
    if not rows:
        images_module().textout().prose("no images of yours; add one: sandbox-ai images pull REFERENCE [--as NAME], "
                                        "or sandbox-ai images build-image NAME --file Containerfile (sandbox-ai's "
                                        "own: sandbox-ai images templates)", out)
        return
    t, table = images_module().textout(), []
    for row in rows:
        source = row.get("ref") or row.get("containerfile") or ""
        details = [t.style("MISSING from Podman: add it again (--replace)", "bad") if row["present"] is False else "",
                   f"from {source}" if source and source != row["image"] else "",
                   f"user {row['user']}" if row.get("user") else "user unknown (set user= for a service)",
                   f"ports {','.join(map(str, row['ports']))}" if row.get("ports") else "",
                   (row.get("os") or {}).get("PRETTY_NAME", ""), row.get("platform", ""),
                   f"base of {', '.join(row['used_by'])}" if row["used_by"] else ""]
        table.append([row["name"], t.style("UNCHECKED", "warn") if row["unchecked"] else t.state("reviewed"),
                      row["kind"], row["image"]])
        table.append(["", "", "", t.style("; ".join(part for part in details if part), "muted")])  # (its details)
    t.grid(["NAME", "REVIEW", "KIND", "IMAGE"], table, out=out, indent=0)


# -- services --

SERVICE_NAME = r"[a-z0-9][a-z0-9-]{0,23}"
SERVICE_LIMIT = 8
DEFAULTS = {"memory": "512m", "cpus": "1", "pids": 256, "ready_timeout": 60}
SPEC_KEYS = ("image", "port", "ready", "ready-timeout", "env", "secret", "data", "keep", "user", "read-only",
             "memory", "cpus", "pids", "device", "cap", "files", "filter", "cmd", "entrypoint")
# cap=: Linux capabilities for the service's container alone (podman --cap-add after its --cap-drop=ALL; the agent's
# container never gets one). Every one is taken - the human decides, none is refused for what it allows -, and what
# each means is said once at the start (notes). The kernel's list (linux/capability.h), by number; ALL: every one.
CAPABILITIES = ("CHOWN", "DAC_OVERRIDE", "DAC_READ_SEARCH", "FOWNER", "FSETID", "KILL", "SETGID", "SETUID", "SETPCAP",
                "LINUX_IMMUTABLE", "NET_BIND_SERVICE", "NET_BROADCAST", "NET_ADMIN", "NET_RAW", "IPC_LOCK",
                "IPC_OWNER", "SYS_MODULE", "SYS_RAWIO", "SYS_CHROOT", "SYS_PTRACE", "SYS_PACCT", "SYS_ADMIN",
                "SYS_BOOT", "SYS_NICE", "SYS_RESOURCE", "SYS_TIME", "SYS_TTY_CONFIG", "MKNOD", "LEASE", "AUDIT_WRITE",
                "AUDIT_CONTROL", "SETFCAP", "MAC_OVERRIDE", "MAC_ADMIN", "SYSLOG", "WAKE_ALARM", "BLOCK_SUSPEND",
                "AUDIT_READ", "PERFMON", "BPF", "CHECKPOINT_RESTORE")
# What each means for a service in the sandbox's pod (its network namespace and IPC are the agent's, its user
# namespace the pod's, its processes its own): one line each.
CAP_MEANINGS = {
    "ALL": "every capability: root of the pod's user namespace - it can undo the sandbox's firewall and kill switch",
    "NET_RAW": "reads every packet of the sandbox's network and can send raw packets past its firewall",
    "NET_ADMIN": "can change the sandbox's own network: its firewall and kill switch rules, routes, interfaces",
    "NET_BIND_SERVICE": "can listen on ports below 1024",
    "NET_BROADCAST": "can send broadcasts and listen to multicast",
    "SYS_ADMIN": "mounts, namespaces and much more: close to root of the pod's user namespace",
    "SYS_PTRACE": "can read and change the memory of the processes of its own container",
    "SETUID": "can become any user - also the connection proxy's, which the firewall lets past its checks",
    "SETGID": "can take any group - also Tor Browser's, which the firewall lets reach Tor",
    "SETPCAP": "can change the capabilities of its own processes",
    "SETFCAP": "can give files capabilities",
    "DAC_OVERRIDE": "reads and writes any file of its container, whoever owns it",
    "DAC_READ_SEARCH": "reads any file and folder of its container, whoever owns it",
    "FOWNER": "acts as the owner of any file of its container",
    "FSETID": "keeps setuid and setgid bits when it changes a file",
    "CHOWN": "can give files of its container to any user",
    "KILL": "can signal any process of its container",
    "IPC_OWNER": "reaches the shared memory and message queues of the agent's container (the pod shares IPC)",
    "IPC_LOCK": "can lock memory",
    "LINUX_IMMUTABLE": "can make files immutable or append-only",
    "MKNOD": "can make device files (none of them opens in a user namespace)",
    "SYS_MODULE": "kernel modules (the host's kernel: refused in a rootless user namespace)",
    "SYS_RAWIO": "raw I/O ports and memory of the host (refused in a rootless user namespace)",
    "SYS_BOOT": "reboot (refused in a user namespace)",
    "SYS_TIME": "the host's clock (refused in a user namespace)",
    "SYS_CHROOT": "can chroot",
    "SYS_NICE": "can raise the priority of its processes",
    "SYS_RESOURCE": "can pass its resource limits",
    "SYS_PACCT": "process accounting",
    "SYS_TTY_CONFIG": "can configure terminals",
    "LEASE": "can take leases on files",
    "AUDIT_WRITE": "writes to the kernel's audit log",
    "AUDIT_CONTROL": "can change the kernel's audit rules",
    "AUDIT_READ": "reads the kernel's audit log",
    "MAC_OVERRIDE": "can pass the host's AppArmor or SELinux rules",
    "MAC_ADMIN": "can change the host's AppArmor or SELinux rules",
    "SYSLOG": "reads and clears the kernel's log",
    "WAKE_ALARM": "can wake the host",
    "BLOCK_SUSPEND": "can keep the host from suspending",
    "PERFMON": "performance monitoring of the processes it sees",
    "BPF": "can load BPF programs",
    "CHECKPOINT_RESTORE": "can checkpoint and restore processes",
}
FILES_FOLDER = "service-files"  # (the log directory's folder of what services wrote there: files=)
PCAP_TEMPLATE = "pcap"  # sandbox-ai's own packet capture (service-images/pcap): filter= and the setting pcap_limit
PCAP_LIMIT_DEFAULT = 100  # MiB of one run's captures of a pcap service (the setting pcap_limit), in PCAP_FILES files
PCAP_LIMIT_RANGE = (1, 1 << 20)
PCAP_FILES = 10
# device=: a path (under /dev: the launcher's own check, as for --device, says so at the start - services.check), or
# a USB device by its IDs (devices.py finds its nodes); no comma, as in every value of a --service.
DEVICE_VALUE = re.compile(r"/[A-Za-z0-9._+@/-]{1,200}|usb:[0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}(?::[A-Za-z0-9._+-]{1,64})?")
DEVICE_LIMIT = 8
ENV_NAME = r"[A-Za-z_][A-Za-z0-9_]{0,63}"
ENV_VALUE = r"[^\x00-\x1f\x7f,]{0,1000}"
SECRET_NAME = r"[A-Za-z_][A-Za-z0-9_]{0,63}"
MASKED_DATA = ("/", "/proc", "/sys", "/dev", "/etc", "/etc/resolv.conf", "/etc/hosts", "/run", "/tmp", "/usr", "/bin",
               "/sbin", "/lib", "/lib64")
SERVICE_LABEL = "sandbox-ai.service"
VOLUME_LABEL = "sandbox-ai.service-volume"
# Whose sandbox-ai state a kept volume belongs to (state_id: its sessions' folder): `sandbox-ai gc` removes only the
# volumes of its own state whose start is gone - never those of another XDG_STATE_HOME (a test's, another setup's),
# whose starts it cannot see.
STATE_LABEL = "sandbox-ai.service-volume-state"
# Which session made a kept volume (its session.json "volume_id", new for every session): a start never takes over a
# volume of ARTEX's data an earlier session of the same key left (its findings: another engagement's).
OWNER_LABEL = "sandbox-ai.service-volume-owner"
RESERVED_SERVICES = ("artex",)  # (--artex's own: ARTEX_VOLUME)


def default_service(name):
    return {"name": name, "image": name, "ports": [], "ready": None, "ready_timeout": DEFAULTS["ready_timeout"],
            "env": [], "secrets": [], "data": [], "keep": False, "user": None, "read_only": True,
            "memory": DEFAULTS["memory"], "cpus": DEFAULTS["cpus"], "pids": DEFAULTS["pids"], "devices": [],
            "caps": [], "files": None, "filter": None, "cmd": None, "entrypoint": None}


def cap_meaning(cap):
    """What the capability CAP (a name of CAPABILITIES, or ALL) lets a service do, in one line."""
    return CAP_MEANINGS.get(cap, f"the kernel's CAP_{cap} (man 7 capabilities)")


def parse_caps(name, value):
    """[CAP] of cap=VALUE of the service NAME (CAP[+CAP...], any case, with or without CAP_): each a Linux capability
    (CAPABILITIES) or ALL alone; ValueError naming the near ones for a name that is none."""
    words = [word.strip().upper() for word in value.split("+")]
    if not value or not all(words):
        raise ValueError(f"--service {name}: cap= is CAP[+CAP...]: Linux capabilities such as NET_RAW (man 7 "
                         "capabilities), or ALL")
    found = []
    for word in words:
        cap = word.removeprefix("CAP_")
        if cap != "ALL" and cap not in CAPABILITIES:
            import difflib
            near = difflib.get_close_matches(cap, CAPABILITIES, n=3, cutoff=0.6)
            raise ValueError(f"--service {name}: cap={word} is no Linux capability"
                             + (f"; near: {', '.join(near)}" if near else "") + " (man 7 capabilities)")
        if cap not in found:
            found.append(cap)
    if "ALL" in found and len(found) > 1:
        raise ValueError(f"--service {name}: cap=ALL alone (it is every capability)")
    return found


def folder_value(name, key, value):
    """The absolute folder of the image of KEY=VALUE (data=, files=) of the service NAME, normalised; ValueError for
    a system folder or another path."""
    # One leading slash: normpath keeps two (POSIX), and //etc would be no system folder below.
    path = "/" + os.path.normpath(value).lstrip("/") if value.startswith("/") else ""
    if not path or not re.fullmatch(r"/[A-Za-z0-9._/@+-]{1,200}", path) or ".." in path.split("/") or \
            path in MASKED_DATA or any(path.startswith(p + "/") for p in ("/proc", "/sys", "/dev")):
        raise ValueError(f"--service {name}: {key}= is an absolute path of a folder in the image (letters, "
                         f"digits, . _ / @ + -), not a system folder: {value!r}")
    return path


def yes_no(key, value):
    if value in ("yes", "true", "1", "on"):
        return True
    if value in ("no", "false", "0", "off"):
        return False
    raise ValueError(f"{key}= is yes or no: {value!r}")


def port_number(value, what):
    if not re.fullmatch(r"[0-9]{1,5}", value) or not 0 < int(value) < 65536:
        raise ValueError(f"{what} is a TCP port 1-65535: {value!r}")
    return int(value)


def registry_reference(value):
    """parse_reference of VALUE when it is a registry's image reference (a name with a registry, a tag or a digest;
    never a local image), else None."""
    if not isinstance(value, str) or not ("/" in value or ":" in value or "@" in value):
        return None
    try:
        parsed = parse_reference(value)
    except ValueError:
        return None
    return parsed if parsed["domain"] != "localhost" else None


def referenced_record(service, found):
    """The service SERVICE given image=REFERENCE (parse_spec: "image_ref"): the record of your image pulled from that
    reference - its name the reference's (default_name), or NAME-2 ... where that name is another image's; SERVICE's
    "image" set to it. Not pulled yet: fixes.Missing with its pull (asked first, as every start's fix), then the
    start again."""
    reference, base = service["image_ref"], service["image"]
    wanted = registry_reference(reference)
    target = base
    for number in range(2, 100):
        entry = found.get(target)
        if entry is None or entry.get("kind") == "pulled" and registry_reference(str(entry.get("ref") or "")) == wanted:
            break
        target = f"{base[:26].rstrip('._-')}-{number}"
    service["image"] = target
    if target in found:
        return found[target]
    f = fixes_module()
    raise f.Missing(f"--service {service['name']}: image={reference} is not pulled on this host yet (sandbox-ai images "
                    f"pull {reference} --as {target}; a start never pulls)",
                    [f.fix("service", target, f"the image {reference} of the service {service['name']} is not pulled "
                           "on this host", f"pull it once as your image {target} (pinned by its digest)",
                           [["sandbox-ai", "images", "pull", reference, "--as", target]], duration="a download",
                           network=True, security="a third party's image, not reviewed by sandbox-ai: UNCHECKED, "
                                                  "like your images")])


def image_refusal(name, value):
    """Why image=VALUE of the service NAME is refused: a registry reference is pulled once and named (the command,
    as it is to be typed); anything else is not a name of one of your images (class review R2C-7)."""
    try:
        parsed = parse_reference(value) if ("/" in value or ":" in value or "@" in value) else None
    except ValueError:
        parsed = None
    if parsed is not None:
        own = default_name(parsed)
        return (f"--service {name}: image= takes the name of one of your images, not a registry reference; take it "
                f"once: sandbox-ai images pull {shlex.quote(value)} --as {own}, then image={own}")
    return f"--service {name}: image={value!r} is not the name of one of your images (sandbox-ai images list)"


def parse_spec(value, whole=True):
    """The service of --service NAME[:KEY=VALUE,...] (see the module's description), its syntax checked; what it
    names (the image, the secrets) is checked at the start (check). WHOLE False: what the keys of its template may
    complete (keep=yes without data=, ready= of its ports) is not refused yet."""
    if not isinstance(value, str) or not value or len(value) > 4000:
        raise ValueError("--service expects NAME[:KEY=VALUE,...]")
    name, _, rest = value.partition(":")
    if not re.fullmatch(SERVICE_NAME, name):
        raise ValueError(f"--service {value!r}: a service name is lower-case letters, digits and '-' (up to 24)")
    if name in RESERVED_SERVICES:
        # (its kept volume would be named as ARTEX's data - sandbox-ai-svc-KEY_artex-0 - and be taken for its findings)
        raise ValueError(f"--service {name}: that name is ARTEX's (--artex); name it otherwise")
    service = default_service(name)
    for index, item in enumerate(rest.split(",") if rest else []):
        key, sep, item_value = item.partition("=")
        key = key.strip()
        if not sep and index == 0 and key and key not in SPEC_KEYS:  # NAME:IMAGE[,...] - db2:postgres (a key alone:
            # refused below, never an image named port)
            key, sep, item_value = "image", "=", key
        if not sep or key not in SPEC_KEYS:
            raise ValueError(f"--service {name}: {item!r}: expected KEY=VALUE with KEY one of {', '.join(SPEC_KEYS)}")
        if key == "image":
            reference = None if valid_name(item_value) else registry_reference(item_value)
            if not valid_name(item_value) and reference is None:
                raise ValueError(image_refusal(name, item_value))
            # (a registry reference: your image of its name, pulled once after a question - service_record; before,
            # "take it once: sandbox-ai images pull REF --as NAME, then image=NAME" to type - dead-end round R29)
            service["image"] = default_name(reference) if reference else item_value
            if reference:
                service["image_ref"] = item_value
        elif key == "port":
            port = port_number(item_value, f"--service {name}: port=")
            if port in service["ports"]:
                raise ValueError(f"--service {name}: port {port} is named twice")
            service["ports"].append(port)
        elif key == "ready":
            service["ready"] = "none" if item_value == "none" else port_number(item_value, f"--service {name}: ready=")
        elif key == "ready-timeout":
            if not re.fullmatch(r"[0-9]{1,3}", item_value) or not 1 <= int(item_value) <= 600:
                raise ValueError(f"--service {name}: ready-timeout= is 1 to 600 seconds")
            service["ready_timeout"] = int(item_value)
        elif key == "env":
            variable, has_value, text = item_value.partition("=")
            if not re.fullmatch(ENV_NAME, variable) or (has_value and not re.fullmatch(ENV_VALUE, text)):
                raise ValueError(f"--service {name}: env= is KEY=VALUE (or KEY: your variable KEY), KEY letters, digits "
                                 "and _, VALUE without commas or control characters")
            if any(entry["name"] == variable for entry in service["env"] + service["secrets"]):
                raise ValueError(f"--service {name}: {variable} is set twice")
            service["env"].append({"name": variable, **({"value": text} if has_value else {"from_host": True})})
        elif key == "secret":
            variable, _, secret = item_value.partition("=")
            secret = secret or variable
            if not re.fullmatch(ENV_NAME, variable) or not re.fullmatch(SECRET_NAME, secret):
                raise ValueError(f"--service {name}: secret= is KEY or KEY=SECRET (letters, digits, _)")
            if any(entry["name"] == variable for entry in service["env"] + service["secrets"]):
                raise ValueError(f"--service {name}: {variable} is set twice")
            service["secrets"].append({"name": variable, "secret": secret})
        elif key == "data":
            path = folder_value(name, "data", item_value)
            if path in service["data"]:
                raise ValueError(f"--service {name}: data={path} is named twice")
            service["data"].append(path)
        elif key == "keep":
            service["keep"] = yes_no("keep", item_value)
        elif key == "user":
            if not re.fullmatch(r"[0-9]{1,10}(?::[0-9]{1,10})?", item_value):
                raise ValueError(f"--service {name}: user= is UID or UID:GID (numbers: the firewall's checks hold "
                                 "for a number, never for a name)")
            uid, _, gid = item_value.partition(":")
            service["user"] = f"{int(uid)}:{int(gid) if gid else int(uid)}"
        elif key == "read-only":
            service["read_only"] = yes_no("read-only", item_value)
        elif key == "memory":
            if not re.fullmatch(r"[1-9][0-9]{0,6}[kmg]", item_value.lower()):
                raise ValueError(f"--service {name}: memory= is a size such as 512m or 2g")
            service["memory"] = item_value.lower()
        elif key == "cpus":
            if not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,2})?", item_value) or not 0 < float(item_value) <= 512:
                raise ValueError(f"--service {name}: cpus= is a number such as 0.5 or 2")
            service["cpus"] = item_value
        elif key == "pids":
            if not re.fullmatch(r"[0-9]{2,6}", item_value) or int(item_value) < 16:
                raise ValueError(f"--service {name}: pids= is a number of at least 16")
            service["pids"] = int(item_value)
        elif key == "device":
            if not DEVICE_VALUE.fullmatch(item_value) or ".." in item_value.split("/"):
                raise ValueError(f"--service {name}: device= is a path under /dev or usb:VENDOR:PRODUCT[:SERIAL] "
                                 f"(sandbox-ai devices scan shows them): {item_value!r}")
            if item_value in service["devices"]:
                raise ValueError(f"--service {name}: device={item_value} is named twice")
            service["devices"].append(item_value)
        elif key == "cap":
            service["caps"] += [cap for cap in parse_caps(name, item_value) if cap not in service["caps"]]
            if "ALL" in service["caps"] and len(service["caps"]) > 1:
                raise ValueError(f"--service {name}: cap=ALL alone (it is every capability)")
        elif key == "files":
            if service["files"] is not None:
                raise ValueError(f"--service {name}: files= is given once (one folder of the run)")
            service["files"] = folder_value(name, "files", item_value)
        elif key in ("cmd", "entrypoint"):
            # The image's command (CMD) or entry point (ENTRYPOINT) replaced: words as a shell would split them,
            # handed to Podman one by one - no shell runs them.
            try:
                words = shlex.split(item_value) if re.fullmatch(ENV_VALUE, item_value) else []
            except ValueError:
                words = []
            if not words or len(words) > 64:
                raise ValueError(f"--service {name}: {key}= is a command line such as redis-server --port 7000 "
                                 "(quoted as in a shell, no commas or control characters)")
            service[key] = words
        elif key == "filter":
            if not item_value or not re.fullmatch(ENV_VALUE, item_value):
                raise ValueError(f"--service {name}: filter= is a BPF filter such as tcp port 443 (no commas or "
                                 "control characters)")
            service["filter"] = item_value
    if len(service["devices"]) > DEVICE_LIMIT:
        raise ValueError(f"--service {name}: at most {DEVICE_LIMIT} devices")
    if len(service["data"]) > 8 or len(service["ports"]) > 16 or len(service["env"]) + len(service["secrets"]) > 64:
        raise ValueError(f"--service {name}: at most 8 data folders, 16 ports and 64 variables")
    if isinstance(service["ready"], int) and service["ready"] not in service["ports"] and whole:
        raise ValueError(f"--service {name}: ready={service['ready']} is none of its ports (port=)")
    if service["keep"] and not service["data"] and whole:
        raise ValueError(f"--service {name}: keep=yes keeps its data folders: name them with data=PATH")
    if service["files"] is not None and service["files"] in service["data"]:
        raise ValueError(f"--service {name}: {service['files']} is named with files= and data= too")
    return service


def spec_text(service):
    """The --service value of SERVICE (parse_spec's result, or the same keys): its image always (without image= its
    name is its image, which surprised a user who never named one), then only what differs from the defaults, in a
    fixed order, so that parse_spec(spec_text(s)) == s."""
    items = [f"image={service.get('image') or service['name']}"]
    items += [f"port={port}" for port in service.get("ports", [])]
    ready = service.get("ready")
    if ready not in (None, "") and not (service.get("ports") and ready == service["ports"][0]):
        items.append(f"ready={ready}")
    if service.get("ready_timeout", DEFAULTS["ready_timeout"]) != DEFAULTS["ready_timeout"]:
        items.append(f"ready-timeout={service['ready_timeout']}")
    for entry in service.get("env", []):
        items.append(f"env={entry['name']}" + ("" if entry.get("from_host") else f"={entry.get('value', '')}"))
    for entry in service.get("secrets", []):
        items.append(f"secret={entry['name']}" + ("" if entry["secret"] == entry["name"] else f"={entry['secret']}"))
    items += [f"data={path}" for path in service.get("data", [])]
    if service.get("keep"):
        items.append("keep=yes")
    if service.get("user"):
        items.append(f"user={service['user']}")
    if service.get("read_only") is False:
        items.append("read-only=no")
    for key in ("memory", "cpus", "pids"):
        if str(service.get(key, DEFAULTS[key])) != str(DEFAULTS[key]):
            items.append(f"{key}={service[key]}")
    items += [f"device={device}" for device in service.get("devices", [])]
    if service.get("caps"):
        items.append("cap=" + "+".join(service["caps"]))
    if service.get("files"):
        items.append(f"files={service['files']}")
    if service.get("filter"):
        items.append(f"filter={service['filter']}")
    for key in ("entrypoint", "cmd"):
        if service.get(key):
            items.append(f"{key}={shlex.join(service[key])}")
    return service["name"] + (":" + ",".join(items) if items else "")


def ready_port(service):
    """The port the agent's start waits for, or None."""
    if service.get("ready") == "none":
        return None
    if isinstance(service.get("ready"), int):
        return service["ready"]
    return service["ports"][0] if service.get("ports") else None


def reserved_uids(l):
    """The users the sandbox's firewall treats apart (the connection proxy's, PulseAudio's, tor's let past its checks;
    the HTTP/3 gateway's, which reaches nothing): no service may run as one of them."""
    return {int(l.RUNTIME.PROXY_UID): "the connection proxy's", int(l.RUNTIME.AUDIO_UID): "the sound server's",
            int(l.RUNTIME.QUIC_UID): "the HTTP/3 gateway's",
            int(l.load_vpn_module().runtime().TOR_UID): "tor's",
            # (not the firewall's: the supervisor names its sockets "the session's browser" - runtime.Attribution)
            int(l.RUNTIME.BROWSER_UID): "the session browser's"}


def reserved_gids(l):
    """The groups the sandbox's firewall lets past its checks (Tor Browser's: vpn.tor_browser_rules): no service may
    run with one of them."""
    return {int(l.load_vpn_module().runtime().TOR_BROWSER_GID): "Tor Browser's"}


def reserved_ports(l, a):
    rt = l.load_vpn_module().runtime()
    found = {int(l.PROXY_PORT): "the connection proxy", 53: "the sandbox's DNS", int(rt.TOR_TRANS_PORT): "Tor",
             int(rt.TOR_SOCKS_PORT): "Tor's SOCKS port"}
    if (getattr(a, "vpn_profile", None) or {}).get("type") == "tor":  # (every Tor start has it: vpn.tor_browser_wanted)
        found[int(rt.TOR_BROWSER_SOCKS_PORT)] = "Tor Browser's SOCKS port"
    for port in l.host_ports(a):
        found[port] = "a port of the host (--allow-host-port)"
    return found


def service_record(value, service, found, damaged=None):
    """The record of the image of SERVICE (parse_spec of the --service VALUE) in FOUND (read_registry), else ValueError
    naming the service, the image it looked for (without image= its name is its image), how to add that image and
    which images there are to name instead. DAMAGED: {name: why} of the records left out (read_registry_parts); one
    of sandbox-ai's own templates (service-images) is named with its build."""
    if service.get("image_ref"):
        return referenced_record(service, found)
    if service["image"] in found:
        return found[service["image"]]
    image, name = service["image"], service["name"]
    if image in (damaged or {}):
        raise ValueError(f"--service {name}: the record of your image {image} in {registry_path()} is damaged "
                         f"({damaged[image]}); correct or delete it there, then add the image again")
    mine = ", ".join(sorted(found)[:20]) + (", ..." if len(found) > 20 else "") if found else "none yet"
    f = fixes_module()
    if image in builtin_images():
        # One of sandbox-ai's own Containerfiles: offered to be built (fixes.py) - its FROM is a third party's image,
        # pulled once and pinned by digest, UNCHECKED like your images (said in the question). Never offered where it
        # cannot be built (its "arches": the Android emulator is x86_64 only - an arm64 host was offered a build that
        # build-image then refused: integration review 2026-12-02).
        info, arch = {}, machine_arch(None)
        with contextlib.suppress(Exception):  # (a template that cannot be read: its build says why)
            info = template_info(image)
        if isinstance(info, dict) and info.get("arches") and arch not in info["arches"]:
            raise ValueError(f"--service {name}: the service image {image} is built for {', '.join(info['arches'])} "
                             f"only, this machine is {arch}" + (f" ({info['about']})" if info.get("about") else "")
                             + "; leave the service out")
        terms = template_terms(image)
        if terms:  # built from downloads under a license: yours to accept (never done by --fix: asked on its own)
            raise f.Missing(
                f"--service {name}: no image {image} of yours; it is one of sandbox-ai's own Containerfiles, built "
                f"once with: sandbox-ai images build-image {image} --builtin {image} (it asks you to accept the "
                f"{terms['title']}; {terms['option']} answers for a script), or give image=NAME of one of yours; "
                f"your images: {mine}; see sandbox-ai images list", [template_fix(image, name, terms)])
        raise f.Missing(
            f"--service {name}: no image {image} of yours; it is one of sandbox-ai's own Containerfiles, built once "
            f"with: sandbox-ai images build-image {image} --builtin {image} (the app's start builds it when needed, "
            f"after asking), or give image=NAME of one of yours; your images: {mine}; see sandbox-ai images list",
            [f.fix("service", image, f"the service image {image} (sandbox-ai's own Containerfile) is not built on "
                                     "this host", "build it from sandbox-ai's own Containerfile (its RUN steps get "
                                                  "no network)",
                   [["sandbox-ai", "images", "build-image", image, "--builtin", image]], duration="a minute or two",
                   security="its FROM is a third party's image (pulled once, pinned by digest), not reviewed by "
                            "sandbox-ai: UNCHECKED, like your images" + template_caps_note(image))])
    given = any(item.partition("=")[0].strip() == "image" for item in value.partition(":")[2].split(",") if item)
    lacks = (f"no image {image} of yours" if given else
             f"no image of yours named {image} (without image= a service's name is its image)")
    raise f.Missing(f"--service {name}: {lacks}; add it with: sandbox-ai images pull REFERENCE --as {image} (or "
                    f"sandbox-ai images build-image {image} --file Containerfile), or give image=NAME of one of "
                    f"yours; your images: {mine}; see sandbox-ai images list",
                    [f.fix("service", image, f"there is no image {image} of yours for the service {name}",
                           "add it: pull it from its registry, or build your Containerfile",
                           [["sandbox-ai", "images", "pull", "REFERENCE", "--as", image]],
                           manual="which image it is (its registry's reference, or your Containerfile: sandbox-ai "
                                  f"images build-image {image} --file Containerfile) is yours to say")])


def template_caps_note(template):
    """"; its service gets CAP (what it means), ..." for sandbox-ai's own Containerfile TEMPLATE whose service brings
    cap= (service.json), else ""."""
    try:
        caps = parse_spec(f"{template}:{template_info(template).get('spec')}").get("caps") \
            if template_info(template).get("spec") else []
    except ValueError:
        caps = []
    return ("; its service gets " + ", ".join(f"{cap} ({cap_meaning(cap)})" for cap in caps)) if caps else ""


def template_fix(image, service, terms, again=False):
    """The fix (fixes.py) that builds sandbox-ai's own Containerfile IMAGE whose downloads are under the license
    TERMS: a way only you choose (asked on its own, No first; never taken by --fix; refused in the modes high and
    paranoid) - its yes is your acceptance, so its command carries the option."""
    f = fixes_module()
    return f.fix("service", image, f"the service image {image} (sandbox-ai's own Containerfile) is not "
                 + ("in Podman's store" if again else "built on this host"),
                 f"accept the {terms['title']} and build it here from {terms['by']}'s downloads",
                 [["sandbox-ai", "images", "build-image", image, "--builtin", image, terms["option"],
                   *(["--replace"] if again else [])]],
                 duration="a download of some GB, then minutes",
                 security=f"by this you accept the {terms['title']} ({terms['url']}): {terms['says']}; its FROM is a "
                          "third party's image (pulled once, pinned by digest), UNCHECKED like your images",
                 choice=f"license:service:{image}", terms=terms["id"])


def service_devices(a, l, service):
    """[{"value", "path", "kind"}] of the devices of SERVICE (its device= values), each checked as --device is
    (devices.plan: a path under /dev that may be passed, a USB device's nodes): for the service alone - the agent's
    sandbox gets none of them. ValueError in the security modes high and paranoid (as --device), for what the
    administrator's policy forbids, and for a device a rule of the run's rulesets denies or asks about (a service
    starts before anyone could answer)."""
    if not service.get("devices"):
        return []
    name, mode = service["name"], getattr(a, "mode", None)
    if mode in ("high", "paranoid"):
        raise ValueError(f"--service {name}: device={service['devices'][0]} is not taken in the security mode {mode} "
                         "(the device's driver runs in your host's kernel); the mode medium takes it (--mode medium), "
                         "or start without the service (the presets android-debugging and android-development: "
                         "--preset-value kvm= leaves the emulator out)")
    forbidden = [str(entry) for entry in (getattr(a, "policy", None) or {}).get("forbid", [])]
    module = l.load_devices_module()
    rules = l.RUNTIME.Ruleset(l.load_rulesets(a))
    entries = []
    for value in service["devices"]:
        option = f"--service {name}: device={value}"
        if "--device" in forbidden or f"--device={value}" in forbidden:
            raise ValueError(f"{option}: --device is not allowed by the administrator's policy ({l.POLICY_FILE})")
        try:
            nodes, _, _ = module.plan(value, launcher=l.launcher_view(), option="its device")
        except ValueError as exc:  # ("its device /dev/kvm: No such file or directory", as --device says it)
            raise ValueError(f"--service {name}: {exc}") from None
        for node in nodes:
            verdict = rules.device(node["facts"]) if rules.devices_active else {"decision": "allow"}
            if verdict["decision"] != "allow":
                raise ValueError(f"{option}: " + (l.printable(str(verdict.get("reason") or "a device rule denies it"))
                                                  if verdict["decision"] == "deny" else
                                                  f"rule {verdict.get('rule')} ({verdict.get('ruleset')}) asks about "
                                                  "it, and a service starts before anyone could answer"))
            entries.append({"value": value, "path": node["path"], "kind": node["kind"]})
    return entries


def check(a, l=None, found=None):
    """The services of the start A (a.service: the --service values), checked; a.services gets them, each with its
    image's record ("record") and its user. ValueError for whatever the launcher refuses."""
    a.services = []
    values = list(getattr(a, "service", None) or [])
    if not values:
        return []
    l = l or launcher()

    def ways(message, other):
        # (a start's: the start without one of them, asked - the launcher's option_ways; a running start's own
        # options are not changed by service add: its refusal as it was - dead-end round R29)
        if getattr(a, "typed_tokens", None) is not None and hasattr(l, "option_ways"):
            return l.option_ways(a, message, "--service", [other])
        return ValueError(message)
    if a.backend != "podman":
        raise ways("--service needs the Podman backend: a service is a container in the sandbox's Podman pod, behind "
                   "its firewall; Bubblewrap has no pod and no container engine to run it there", "--backend")
    if a.podman_url:
        raise ways("--service with --podman-url: your images are recorded and pinned in this machine's Podman, not in "
                   "that one's; start it on that machine (sandbox-ai hosts run HOST -- ...)", "--podman-url")
    if getattr(a, "mcp_socket_dir", None) or getattr(a, "helper_of", None):
        raise ValueError("--service is for an agent's start; an MCP server's or helper's sandbox has none")
    if l.tor_run(a):
        raise ValueError(f"--service is refused behind Tor (--vpn {a.vpn}): a service is an image nobody reviewed, "
                         "with Podman's system call filter instead of Firejail's beside the agent; software that "
                         "names itself in what it sends (an update check with an ID) makes a Tor run linkable; start "
                         "without one of them")
    if len(values) > SERVICE_LIMIT:
        raise ValueError(f"--service: at most {SERVICE_LIMIT} services")
    damaged = {}
    if found is None:
        found, damaged = read_registry_parts()
    uids, ports, services, seen, lacking = reserved_uids(l), reserved_ports(l, a), [], {}, []
    for value in values:
        service = parse_spec(value, whole=False)  # (whole once its template's keys are there: below)
        if service["name"] in {s["name"] for s in services}:
            raise ValueError(f"--service {service['name']} is given twice")
        try:
            entry = service_record(value, service, found, damaged)
        except fixes_module().Missing as exc:
            lacking.append(exc)  # (every service's missing image is asked about at once, not one per start)
            continue
        if entry.get("builtin"):  # the keys sandbox-ai's own Containerfile brings for its service (service.json)
            own, service = service, parse_spec(with_template(value, entry["builtin"]))
            # a ready service (service_ready.py): its ports moved when an earlier one has them, set for its server
            taken = {**{port: f"{whose}'s" for port, whose in ports.items()},
                     **{port: f"the service {whose}'s" for port, whose in seen.items()},
                     **(getattr(a, "service_ports_taken", None) or {})}
            service = ready_module().adjust(service, entry["builtin"], own, taken)
        else:
            service = parse_spec(value)
        if service["filter"] is not None and entry.get("builtin") != PCAP_TEMPLATE:
            raise ValueError(f"--service {service['name']}: filter= is the pcap service's (an image of sandbox-ai's "
                             f"own Containerfile {PCAP_TEMPLATE}: --service {PCAP_TEMPLATE}:filter=...); give it there")
        user = service["user"] or entry.get("user")
        if user is None:
            raise ValueError(f"--service {service['name']}: the user its image runs as ({entry.get('config_user')!r}) "
                             "is a name its /etc/passwd does not resolve; set it as a number: user=UID[:GID]")
        uid = int(user.partition(":")[0])
        if uid in uids:
            raise ValueError(f"--service {service['name']}: user {uid} is {uids[uid]}, which " + (
                "the approvals' questions name as the session's browser" if uid == int(l.RUNTIME.BROWSER_UID) else
                "the sandbox's firewall lets past its checks") + "; choose another one (user=UID[:GID])")
        gid = user.partition(":")[2]
        if gid.isdigit() and int(gid) in reserved_gids(l):
            raise ValueError(f"--service {service['name']}: group {int(gid)} is {reserved_gids(l)[int(gid)]}, which "
                             "the sandbox's firewall lets reach Tor Browser's SocksPort past the connection proxy; "
                             "choose another one (user=UID:GID)")
        for port in service["ports"]:
            if port in ports:
                raise ValueError(f"--service {service['name']}: port {port} is {ports[port]}'s")
            if port in seen:
                raise ValueError(f"--service {service['name']}: port {port} is the service {seen[port]}'s too")
            seen[port] = service["name"]
        services.append({**service, "user": user, "record": entry,
                         "device_entries": service_devices(a, l, service)})
    if lacking:  # (the first one's words, the fixes of all)
        raise fixes_module().Missing(str(lacking[0]), [item for exc in lacking for item in exc.fixes])
    a.services = services
    return services


def notes(a):
    """What a start with services says about them before it runs."""
    found = []
    for service in getattr(a, "services", None) or []:
        entry = service["record"]
        where = ", ".join(f"localhost:{port}" for port in service["ports"]) or "no port named"
        found.append(f"service {service['name']}: your image {service['image']} ({entry['image']}), UNCHECKED (not "
                     f"reviewed by sandbox-ai); for the agent at {where}; behind the sandbox's firewall and proxy")
        if any(port < 1024 for port in service["ports"]):
            found.append(f"service {service['name']}: a port below 1024 needs a capability services never get; most "
                         "images can be set to a higher one")
        if service["read_only"] is False:
            found.append(f"service {service['name']}: its root file system is writable (read-only=no)")
        if service.get("caps"):  # (said once, here: never refused for what it allows - the human decides)
            found.append(f"service {service['name']}: capabilities for it alone (the agent gets none): "
                         + "; ".join(f"{cap} {cap_meaning(cap)}" for cap in service["caps"]))
        if service.get("files"):
            found.append(f"service {service['name']}: its files ({service['files']}) go to {files_dir(a, service)} "
                         "on this host (sandbox-ai service files)")
        paths = [item["path"] for item in service.get("device_entries") or []]
        if paths:
            found.append(f"service {service['name']}: it alone gets {', '.join(paths)} (the driver runs in your "
                         "host's kernel); the agent's sandbox does not")
            access = getattr(launcher(), "device_access", None)
            for path in paths:
                try:
                    usable = access is None or os.path.isdir(path) or access(path)
                except OSError:
                    usable = True
                if not usable:
                    found.append(f"warning: service {service['name']}: your user cannot open {path} directly "
                                 "(only through a supplementary group, which no container keeps), so the service "
                                 "cannot either; see docs/guide/environment.md (Hardware) for a udev rule")
    return found + bench_module().notes(a)


def container_name(pod, service):
    return f"{pod}-service-{service['name']}"


def volume_key(a):
    """Whose kept data volumes a service uses: the kept start's (its key, stable across renames), else None (its data
    goes with the run).
    A session's own run under its supervisor (tmux: --tmux-socket-dir, --start-id) has keep_home False - the
    supervisor holds its HOME -, yet it is kept when it is given its kept HOME (--state-dir): its key is the
    session's (--start-id), which sandbox-ai delete removes the volumes by. The plan of a kept start that has no key
    yet (a dry run, or a session handed to tmux) names them by its name (sessions.new_key's first choice) - that of
    an existing session (--session NAME again, renamed since it was made) by its key (sessions.resolve), so that the
    volume the start names is the one its run uses."""
    if getattr(a, "tmux_socket_dir", None) and not getattr(a, "mcp_socket_dir", None):
        key = getattr(a, "start_id", None) if getattr(a, "state_dir", None) else None
    elif not getattr(a, "keep_home", False):
        return None
    else:
        key = getattr(a, "start_key", None) or getattr(a, "start_id", None) or session_key(a)
    return re.sub(r"[^A-Za-z0-9_.-]", "-", str(key))[:64] if key else None


def session_key(a):
    """The key of the start being planned (no key yet): the session --session names - an existing one's
    (sessions.resolve) -, else the key a new session of its name (--session, or the start's name) gets
    (sessions.new_key: its name, unless that is taken or ARTEX's data of a deleted one kept it)."""
    name = getattr(a, "session", None) or getattr(a, "start_name", None)
    if not name:
        return None
    found = getattr(a, "session_key_found", None)  # (asked once per start: it reads every session's record)
    if isinstance(found, tuple) and found[0] == name:
        return found[1]
    key = name
    try:
        sessions = launcher().load_sessions_module()
        try:
            key = sessions.resolve(name) if getattr(a, "session", None) else sessions.new_key(name)
        except ValueError:
            key = sessions.new_key(name)
    except Exception:  # noqa: BLE001 - its folder unreadable: its name, as the start would take it
        key = name
    a.session_key_found = (name, key)
    return key


def volume_name(key, service, index):
    """The kept volume of SERVICE's data folder INDEX in the start KEY. The key and the service's name both may hold
    '-' (start brisk-otter's service lantern-db, start brisk-otter-lantern's service db): an '_', which no service's
    name has, ends the key, so that no two starts' services ever share one volume."""
    return f"sandbox-ai-svc-{key}_{service['name']}-{index}"


def data_mounts(a, service):
    """[(path, kind, volume or None)]: kept volumes for keep=yes in a kept start, else tmpfs (a workbench's:
    bench.data_mounts)."""
    key = volume_key(a) if service.get("keep") else None
    if bench_module().is_bench(service):
        return bench_module().data_mounts(a, service, key, volume_name)
    return [(path, "volume", volume_name(key, service, index)) if key else (path, "tmpfs", None)
            for index, path in enumerate(service.get("data", []))]


def enforceable(a, l):
    """{memory, cpus, pids} a service's limits can be enforced for here (as the agent's: enforced_limits)."""
    keys = {"memory", "cpus", "pids"}
    if l.local_engine(a) and not l.user_manager_running():
        return set()
    controllers = l.delegated_controllers() if l.local_engine(a) else None
    if controllers is not None:
        keys = {key for key in keys if l.CGROUP_CONTROLLERS.get(key) in controllers}
    return keys


def files_dir(a, service):
    """The folder of this host that SERVICE's files= folder is (made by make_files_dir when it starts):
    OWNER/SERVICE-TIME in the log directory's service-files/ (without a log directory: the state folder's), OWNER the
    session's key or the run's id (files_owner) - one for the service's whole run (kept in SERVICE), a new one at
    every start of it."""
    found = service.get("files_dir")
    if found:
        return Path(found)
    log_dir = getattr(a, "log_dir", None)
    base = Path(log_dir).expanduser() if log_dir else \
        Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"
    folder = base / FILES_FOLDER / files_owner(a) / f"{service['name']}-{time.strftime('%Y%m%d-%H%M%S')}"
    service["files_dir"] = str(folder)
    return folder


def files_owner(a):
    """Whose files a service's files= folder holds: a session's key (its runs, resumes too: --start-id), else the
    run's id (a.files_owner: `sandbox-ai service add` says it) - `sandbox-ai service files START` looks there."""
    owner = getattr(a, "files_owner", None) or (
        getattr(a, "start_id", None) if getattr(a, "tmux_socket_dir", None) and not getattr(a, "mcp_socket_dir", None)
        else None) or getattr(a, "run_id", None) or "run"
    return re.sub(r"[^A-Za-z0-9_.-]", "-", str(owner))[:128]


def make_files_dir(folder):
    """FOLDER (files_dir) made: the folders above it yours alone (0700), FOLDER itself writable for the service's own
    user (0777: rootless Podman maps it to another ID of yours) - nobody else reaches it through them."""
    folder = Path(folder)
    for above in reversed([folder.parent, folder.parent.parent]):
        above.mkdir(mode=0o700, parents=True, exist_ok=True)
        if above.stat().st_mode & 0o077:
            above.chmod(0o700)
    folder.mkdir(exist_ok=True)
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError(f"{folder} is not a folder")
    folder.chmod(0o777)


def pcap_limit():
    """MiB of one run's captures of a pcap service: the setting pcap_limit (your defaults), else PCAP_LIMIT_DEFAULT."""
    with contextlib.suppress(OSError, ValueError, RecursionError, AttributeError):
        value = json.loads(launcher().defaults_file().read_text()).get("pcap_limit")
        if type(value) is int and PCAP_LIMIT_RANGE[0] <= value <= PCAP_LIMIT_RANGE[1]:
            return value
    return PCAP_LIMIT_DEFAULT


def pcap_environment(service):
    """The variables of the pcap service (service-images/pcap/pcap-service) of SERVICE: its filter, the size of each
    file and how many it keeps (pcap_limit in PCAP_FILES files; tcpdump -C MB -W COUNT)."""
    if (service.get("record") or {}).get("builtin") != PCAP_TEMPLATE:
        return []
    limit = pcap_limit()
    count = min(PCAP_FILES, limit)
    found = [f"PCAP_FILE_MB={max(1, limit // count)}", f"PCAP_FILES={count}"]
    return found + ([f"PCAP_FILTER={service['filter']}"] if service.get("filter") else [])


def create_command(a, pod, service, session, l=None, limits=None):
    """(podman create command, the environment it needs) of SERVICE in POD: created only (launch proves its
    namespaces before it starts it); secrets and your variables come from the environment (--env NAME), never the
    command line."""
    l = l or launcher()
    limits = enforceable(a, l) if limits is None else limits
    entry = service["record"]
    argv = l.podman_command(a, "create", "--pull=never", "--pod", pod, "--name", container_name(pod, service),
                            "--label", f"{l.RUN_LABEL}={a.run_id}", "--label", f"{SERVICE_LABEL}={service['name']}",
                            "--user", service["user"], "--cap-drop=ALL",
                            # cap=: for this container alone (the agent's has none of them)
                            *(f"--cap-add={cap}" for cap in service.get("caps") or []),
                            "--security-opt=no-new-privileges",
                            # --init: the host's catatonit as its PID 1 - not where the host has none and the
                            # image's ENTRYPOINT is an init of its own (prepare: service["init"])
                            *(["--init"] if service.get("init", True) else []),
                            "--log-driver=k8s-file", "--log-opt", "max-size=10mb",
                            # The image's own VOLUMEs: a tmpfs each, gone with the run (never a volume left behind).
                            "--image-volume=tmpfs")
    if service.get("read_only", True):
        argv.append("--read-only")
    if "memory" in limits:
        argv += ["--memory", service["memory"]]
    if "cpus" in limits:
        argv += ["--cpus", str(service["cpus"])]
    if "pids" in limits:
        argv += ["--pids-limit", str(service["pids"])]
    # The sandbox's own resolver and pinned names: its lookups meet the same DNS (stub, allow-list) as the agent's.
    for name in ("resolv.conf", "hosts"):
        argv += l.mount_option(Path(session) / name, f"/etc/{name}", "ro")
    bench = bench_module().is_bench(service)
    for path, kind, volume in data_mounts(a, service):
        if kind == "volume":
            # (a workbench's /etc, /usr ...: filled from the image, its owners kept - U would make every file root's)
            argv += ["--volume", f"{volume}:{path}:rw,nosuid,nodev" + ("" if bench else ",U")]
        else:
            # The service's own: the runtime gives a tmpfs the mode of the image's folder but keeps it root's -
            # redis's /data (755, its user's in the image) was not writable for the service (CI 2026-11-14). Podman
            # refuses the kernel's uid=/gid= ("unknown mount option", CI 2026-11-15); U chowns it to --user.
            argv += ["--tmpfs", f"{path}:rw,noexec,nosuid,nodev,size={service['memory']},U"]
    if service.get("files"):  # files=: a folder of the run on this host (made by prepare_member)
        argv += l.mount_option(files_dir(a, service), service["files"], "rw")
    for item in service.get("device_entries") or []:  # device=: for this container alone (checked: service_devices)
        # A directory as a bind mount, not --device: Podman would copy only the devices present now.
        argv += ["--mount", f"type=bind,src={item['path']},dst={item['path']},rw,dev,nosuid"] \
            if item["kind"] == "dir" else ["--device", item["path"]]
    env = {}
    for item in service.get("env", []):
        if item.get("from_host"):
            argv += ["--env", item["name"]]
            env[item["name"]] = os.environ.get(item["name"], "")
        else:
            argv += ["--env", f"{item['name']}={item.get('value', '')}"]
    for item in service.get("secrets", []):
        argv += ["--env", item["name"]]
        env[item["name"]] = item.get("value", "")
    for name, value in ready_module().made_environment(a, service).items():  # (a ready service's made password)
        argv += ["--env", name]
        env[name] = value
    for item in pcap_environment(service):
        argv += ["--env", item]
    if bench:  # its port, its keys (from the environment), the run's CA, the agent's workspaces
        more, own = bench_module().create_extras(a, service, session, l)
        argv += more
        env.update(own)
    if service.get("entrypoint"):  # entrypoint=: the image's ENTRYPOINT replaced (a JSON list: no shell)
        argv += ["--entrypoint", json.dumps(service["entrypoint"])]
    return argv + [entry["id"].removeprefix("sha256:"), *(service.get("cmd") or [])], env


def plan(a, l=None):
    """The dry run's account of the services."""
    l = l or launcher()
    found, enforced = [], sorted(enforceable(a, l))
    for service in getattr(a, "services", None) or []:
        entry = service["record"]
        found.append({"name": service["name"], "image": service["image"], "reference": entry["image"],
                      "kind": entry["kind"], "id": entry["id"], "digest": entry.get("digest"),
                      "unchecked": not entry.get("reviewed"), "user": service["user"],
                      "reachable_at": [f"localhost:{port}" for port in service["ports"]],
                      "ready": ready_port(service), "ready_timeout": service["ready_timeout"],
                      "read_only": service["read_only"],
                      "limits": {"memory": service["memory"], "cpus": service["cpus"], "pids": service["pids"]},
                      "limits_enforced": enforced,
                      "data": [{"path": path, "kind": kind, **({"volume": volume} if volume else {})}
                               for path, kind, volume in data_mounts(a, service)],
                      "env": [item["name"] for item in service["env"]],
                      **({"kind": ready_module().kind_of(service),
                          "variables": list(ready_module().variables(a, service, False))}
                         if ready_module().kind_of(service) else {}),
                      "devices": [item["path"] for item in service.get("device_entries") or []],
                      "secrets": [item["secret"] for item in service["secrets"]],
                      # (none: --cap-drop=ALL, no-new-privileges; cap= adds these for it alone)
                      "capabilities": list(service.get("caps") or []),
                      "capabilities_mean": {cap: cap_meaning(cap) for cap in service.get("caps") or []},
                      **({"command": service["cmd"]} if service.get("cmd") else {}),
                      **({"entrypoint": service["entrypoint"]} if service.get("entrypoint") else {}),
                      **({"files": {"path": service["files"], "host": str(files_dir(a, service))}}
                         if service.get("files") else {}),
                      "network": "the sandbox's own: its firewall, connection proxy, allow-list, approvals, kill "
                                 "switch and VPN, as the agent's",
                      "started": "after the sandbox's firewall and proxy are up, before the agent"})
    return found


def add_again(name, entry):
    """The command that adds your image NAME (its record ENTRY) again, pinned anew."""
    if entry["kind"] == "pulled":
        return f"sandbox-ai images pull {entry.get('ref') or entry['image']} --as {name} --replace"
    if entry.get("builtin"):
        terms = template_terms(entry["builtin"]) if entry["builtin"] in builtin_images() else None
        return (f"sandbox-ai images build-image {name} --builtin {entry['builtin']} --replace"
                + (f" {terms['option']}" if terms else ""))
    return f"sandbox-ai images build-image {name} --file {entry.get('containerfile')} --replace"


def again_fix(service, entry):
    """The fix (fixes.py) for the image of SERVICE whose record ENTRY Podman's store no longer has: added again as it
    was - a pulled one by the digest it was added with (the same image), sandbox-ai's own Containerfile or yours
    built again. Offered: it is the image you added, UNCHECKED as before (said)."""
    f, name = fixes_module(), service["image"]
    if entry["kind"] == "pulled":
        command = ["sandbox-ai", "images", "pull", entry.get("image") or entry.get("ref"), "--as", name, "--replace"]
        title, security = ("pull it again by the digest it was added with (the same image)",
                           "your image, UNCHECKED as before (not reviewed by sandbox-ai)")
    elif entry.get("builtin") in builtin_images() and template_terms(entry["builtin"]) and name == entry["builtin"]:
        return template_fix(name, service["name"], template_terms(entry["builtin"]), again=True)
    elif entry.get("builtin"):
        command = ["sandbox-ai", "images", "build-image", name, "--builtin", entry["builtin"], "--replace"]
        title, security = ("build it again from sandbox-ai's own Containerfile",
                           "its FROM is a third party's image, UNCHECKED like your images")
    elif entry.get("containerfile"):
        command = ["sandbox-ai", "images", "build-image", name, "--file", entry["containerfile"], "--replace"]
        title, security = ("build it again from your Containerfile", "your Containerfile is built on this host again "
                                                                     "(its RUN steps get no network)")
    else:
        return f.fix("service", name, f"the image {name} of the service {service['name']} is not in Podman's store",
                     "add it again", manual="its record names neither a reference nor a Containerfile")
    return f.fix("service", name, f"the image {name} of the service {service['name']} is not in Podman's store "
                                  "(removed, or replaced since it was added)", title, [command],
                 duration="a minute or two", security=security)


# sandbox-ai's own Containerfiles for services whose program is a proper PID 1 itself: it reaps every child it gets
# (orphans too) and ends on the stop signals - so their containers need no init of the host (Podman's --init and its
# catatonit), as the browser's and Cairn's do not. A new Containerfile of service-images is named here or brings an
# init as its ENTRYPOINT (tini, dumb-init: hostinit.image_init) - tests/test_helpful_round2.py holds every one to it.
OWN_INIT = {
    "showcase-web": "nginx runs as PID 1 (the image's entry point execs it): its master process reaps every child "
                    "with waitpid(-1) and ends on SIGTERM/SIGQUIT, as nginx's official image runs it",
    "postgres": "the postmaster runs as PID 1 (the image's entry point execs it): it reaps every backend and helper "
                "process it forked and ends on SIGTERM/SIGINT/SIGQUIT, as PostgreSQL's official image runs it",
    "redis": "redis-server runs as PID 1 (the image's entry point execs it): it forks only its own persistence child, "
             "which it waits for itself, and ends on SIGTERM, as Redis's official image runs it",
    "valkey": "valkey-server runs as PID 1 (the image's entry point execs it): Redis's server, it forks only its own "
              "persistence child, which it waits for itself, and ends on SIGTERM",
    "mariadb": "mariadbd runs as PID 1 (the image's entry point execs it): one process with threads, no child to "
               "reap; it ends on SIGTERM, as MariaDB's official image runs it",
    "mysql": "mysqld runs as PID 1 (the image's entry point execs it): one process with threads, no child to reap; "
             "it ends on SIGTERM, as MySQL's official image runs it",
    "mongodb": "mongod runs as PID 1 (the image's entry point execs it): one process with threads, no child to reap; "
               "it ends on SIGTERM, as MongoDB's official image runs it",
    "clickhouse": "clickhouse-server runs as PID 1 (the entry point execs it; CLICKHOUSE_WATCHDOG_ENABLE=0: no "
                  "watchdog parent): one process with threads; it ends on SIGTERM, as ClickHouse's image runs it",
    "opensearch": "the JVM of OpenSearch runs as PID 1 (the entry point execs it): one process with threads, its "
                  "performance analyzer - which started a second - taken out at the build; it ends on SIGTERM",
}


def ready_fixes(a, l=None, run=None):
    """The fixes (fixes.py) of what prepare() would refuse for the services of the start A (services.check filled
    a.services), all at once and without raising: an image Podman's store no longer has (again_fix), a secret that is
    not kept (fixes.secret_fix). What the start lists with everything else it lacks - also for --fix-plan, whose dry
    run prepares nothing."""
    l = l or launcher()
    run = run or subprocess.run
    f, found, store = fixes_module(), [], None
    for service in getattr(a, "services", None) or []:
        entry = service.get("record") or {}
        if service.get("browser") or service.get("cairn") or not entry.get("id"):
            continue
        try:
            done = run(l.podman_command(a, "image", "exists", entry["id"].removeprefix("sha256:")),
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            if done.returncode != 0:
                found.append(again_fix(service, entry))
        except (OSError, subprocess.SubprocessError):
            pass  # (no Podman here: the start says so itself)
        for item in service.get("secrets") or []:
            store = store or l.load_secret_store_module()
            try:
                kept = store.get(item["secret"]) is not None
            except (OSError, ValueError):
                kept = True  # (a store that cannot be read: the start says why)
            if not kept:
                found.append(f.secret_fix(item["secret"], f"the service {service['name']} takes it"))
    return found


def prepare(a, l=None, run=None):
    """At a real start (not a dry run): every service's image present with its recorded ID, its secrets and your
    variables there. Fills in the secrets' values (never printed)."""
    l = l or launcher()
    run = run or subprocess.run
    store = None
    for service in getattr(a, "services", None) or []:
        entry = service["record"]
        image_id = entry["id"].removeprefix("sha256:")
        try:
            done = run(l.podman_command(a, "image", "exists", image_id), stdin=subprocess.DEVNULL, capture_output=True,
                       timeout=60)
        except FileNotFoundError:
            raise fixes_module().tools_missing(["podman"]) from None
        if done.returncode != 0:
            how = add_again(service["image"], entry)
            raise fixes_module().Missing(
                f"--service {service['name']}: the image {service['image']} ({entry['image']}, {image_id[:12]}) is "
                f"not in Podman's store (removed, or replaced since it was added); nothing is pulled at a start: "
                f"{how}", [again_fix(service, entry)])
        if not (service.get("browser") or service.get("cairn")):
            # Its PID 1: Podman's --init (the host's catatonit) where the host has it, the image's own init where its
            # ENTRYPOINT is one - else it is not started, said now with the package command (hostinit.wants_init).
            # (The browser's and Cairn's containers bring sandbox-ai's own init, pid1.py; sandbox-ai's own service
            # Containerfiles name theirs: OWN_INIT.)
            service["init"] = hostinit_module().wants_init(
                f"--service {service['name']}", image=image_id, own_pid1=entry.get("builtin") in OWN_INIT,
                local=l.local_engine(a), podman=l.podman_command(a), run=run)
        for item in service["env"]:
            if item.get("from_host") and item["name"] not in os.environ:
                f = fixes_module()
                raise f.Missing(f"--service {service['name']}: env={item['name']}: your environment has no "
                                f"{item['name']}", [f.fix(
                                    "service", f"{service['name']}:{item['name']}",
                                    f"the variable {item['name']} the service {service['name']} takes from your "
                                    "environment is not set", f"set it where you start: export {item['name']}=...",
                                    manual="its value is yours: set it in the environment that starts the sandbox, "
                                           f"or keep it as a secret (sandbox-ai secrets set {item['name']}) and give "
                                           f"secret={item['name']} instead")])
        for item in service["secrets"]:
            store = store or l.load_secret_store_module()
            value = store.get(item["secret"])
            if value is None:
                raise ValueError(f"--service {service['name']}: no secret {item['secret']}; keep one with: sandbox-ai "
                                 f"secrets set {item['secret']}")
            item["value"] = value


def members(a):
    """The containers started beside the agent: the services (--service), Cairn's board (--cairn: cairn.check),
    ARTEX (--artex: artex.check) and the sandbox's browser (--browser: browser.check), the last three services of
    sandbox-ai's own images, and the SSH proxies of the keys of mode proxy (--ssh-key: ssh_proxy.check; the same image as the SSH
    key container's). Cairn's before the browser, which starts on its board."""
    cairn, browser = getattr(a, "cairn_container", None), getattr(a, "browser_container", None)
    artex = getattr(a, "artex_container", None)
    return [*(getattr(a, "services", None) or []), *([cairn] if cairn else []), *([artex] if artex else []),
            *(getattr(a, "ssh_proxy_members", None) or []), *([browser] if browser else [])]


_browser = None
_cairn = None
_artex = None


_ssh_proxy = None
_bench = None


def bench_module():
    """bench.py (the workbench, --service bench: its keys, its kept folders, its container's extras), loaded once."""
    global _bench
    if _bench is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_bench_for_services", HERE / "bench.py")
        with LOADING:
            if _bench is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _bench = loaded
    return _bench


def ssh_proxy_module():
    """ssh_proxy.py (the SSH proxy's container: its podman create line), loaded once."""
    global _ssh_proxy
    if _ssh_proxy is None:
        spec = importlib.util.spec_from_file_location("ssh_proxy_for_services", HERE / "ssh_proxy.py")
        with LOADING:
            if _ssh_proxy is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _ssh_proxy = loaded
    return _ssh_proxy


_hostinit = None  # hostinit.py, loaded once


def hostinit_module():
    """hostinit.py: whether Podman's --init works on this host (its init binary catatonit), and what a container gets
    instead, loaded once."""
    global _hostinit
    if _hostinit is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_hostinit", HERE / "hostinit.py")
        with LOADING:
            if _hostinit is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _hostinit = loaded
    return _hostinit


def cairn_module():
    """cairn.py (Cairn's container: its podman create line), loaded once."""
    global _cairn
    if _cairn is None:
        spec = importlib.util.spec_from_file_location("cairn_for_services", HERE / "cairn.py")
        with LOADING:
            if _cairn is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _cairn = loaded
    return _cairn


def artex_module():
    """artex.py (ARTEX's container: its podman create line), loaded once."""
    global _artex
    if _artex is None:
        spec = importlib.util.spec_from_file_location("artex_for_services", HERE / "artex.py")
        loaded = importlib.util.module_from_spec(spec)
        with LOADING:
            if _artex is None:
                spec.loader.exec_module(loaded)
                _artex = loaded
    return _artex


def browser_module():
    """browser.py (the browser's container: its podman create line), loaded once."""
    global _browser
    if _browser is None:
        spec = importlib.util.spec_from_file_location("browser_for_services", HERE / "browser.py")
        with LOADING:
            if _browser is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _browser = loaded
    return _browser


def supervisor_config(a):
    """What the sandbox's supervisor waits for before the agent starts (runtime.await_services). The browser's and
    ARTEX's entries ask for the run's CA ("ca": the supervisor puts it into the run's directory before the go); Tor
    Browser's does not (it trusts no CA of the run)."""
    return [{"name": service["name"], "ready": ready_port(service), "timeout": service["ready_timeout"],
             **({"ca": True} if (service.get("browser") and not service.get("tor_browser")) or service.get("artex")
                or bench_module().is_bench(service) else {})}
            for service in members(a)]


def record_entries(a, pod):
    """The services in run.json: sandbox-ai list shows them."""
    return [{"name": service["name"], "image": service["image"], "reference": service["record"]["image"],
             "ports": service["ports"], "container": container_name(pod, service), "unchecked": True,
             "caps": list(service.get("caps") or []), "ready": ready_port(service),
             "ready_timeout": service.get("ready_timeout") or DEFAULTS["ready_timeout"],
             **({"bench": True} if bench_module().is_bench(service) else {}),
             **({"kind": ready_module().kind_of(service), "variables": [
                 name for item, own in ready_module().named(a, False) if item is service for name in own]}
                if ready_module().kind_of(service) else {}),
             **({"files": str(files_dir(a, service))} if service.get("files") else {})}
            for service in getattr(a, "services", None) or []]


def write_answer(directory, answer, l):
    path = Path(directory) / l.RUNTIME.SERVICES_STARTED
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(answer))
    os.replace(temporary, path)


def tailnet_only(a, vpn):
    """Whether the start's VPN profile is Tailscale without an exit node: it carries only the tailnet and loads no kill
    switch (vpn_runtime.up_tailscale), so the agent's other connections - and a service's, in its namespace - leave as
    without a VPN. False whenever that is not known (a profile that cannot be read): the kill switch is checked then."""
    profile = getattr(a, "vpn_profile", None)
    if not isinstance(profile, dict):
        try:
            profile = vpn.load_profile(a.vpn)
        except (OSError, ValueError):
            return False
    return isinstance(profile, dict) and profile.get("type") == "tailscale" and \
        not (profile.get("tailscale") or {}).get("exit_node")


def check_vpn(a, pod, service, l, run=None, started=True):
    """With a VPN (--vpn: vpn.agent_up made POD with the tunnel's container in it), SERVICE's container is proven to
    be in the VPN container's network namespace, with the kill switch in place (vpn.check_pod_vpn, as an MCP server's
    pod is; a Tailscale profile without an exit node has none: tailnet_only); ValueError otherwise - the run does not
    start (launch answers the supervisor so, and removes the container). STARTED false: before its start (created
    and initialised, not running yet). Nothing without one."""
    if not getattr(a, "vpn", None):
        return
    vpn = l.load_vpn_module()
    checked = (lambda command, **kwargs: run(command, stdin=subprocess.DEVNULL, **kwargs)) if run else None
    try:
        vpn.check_pod_vpn(l.podman_command(a), pod, a.vpn, checked, member=container_name(pod, service),
                          killswitch=not tailnet_only(a, vpn), member_running=started)
    except ValueError as exc:
        raise ValueError(f"it is not behind the VPN {a.vpn} as it must be ({exc})") from None


def remove_container(a, pod, service, l, run):
    """SERVICE's container goes at once (the pod goes with the run anyway)."""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        run(l.podman_command(a, "rm", "--force", "--time", "0", container_name(pod, service)), stdin=subprocess.DEVNULL,
            capture_output=True, timeout=120)


def check_userns(a, pod, service, l, run, readlink=os.readlink):
    """SERVICE's container is in the user namespace of POD's infra container, which owns the pod's network namespace:
    the firewall knows the proxy's (and tor's) packets by their uid as that namespace sees it (meta skuid), and a
    container in another one (containers.conf's userns = keep-id or auto) would be other uids there - its root the
    proxy's uid 1, past the redirect to the proxy. Podman takes no --userns with --pod, so it is proven once the
    container is initialised (podman init: its namespaces made, nothing of the image run yet), before its start: on
    this host's engine by the /proc/PID/ns/user of the infra container's process and of the service's (waiting to
    run), on podman machine's (macOS: its processes are in the VM) by the UsernsMode Podman gives the service and the
    agent's container, made alike in the pod. ValueError
    otherwise (and when it cannot be told)."""
    member = container_name(pod, service)

    def answer(*words):
        done = run(l.podman_command(a, *words), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        lines = (done.stdout or "").splitlines()  # one line each, an empty one too (UsernsMode "": the default)
        if done.returncode != 0:
            raise ValueError(f"podman cannot tell ({(done.stderr or '').strip()[-200:] or 'no answer'})")
        return [line.strip() for line in lines]
    if l.local_engine(a):
        infra = answer("pod", "inspect", "--format", "{{.InfraContainerID}}", pod)
        if len(infra) != 1 or not re.fullmatch(r"[0-9a-f]{64}", infra[0]):
            raise ValueError(f"the pod {pod} names no infra container")
        pids = answer("inspect", "--type", "container", "--format", "{{.State.Pid}}", infra[0], member)
        if len(pids) != 2 or not all(pid.isdigit() and int(pid) > 0 for pid in pids):
            raise ValueError(f"the processes of {member} and the pod's infra container are not there")
        own = [readlink(f"/proc/{pid}/ns/user") for pid in pids]
        if own[0] != own[1]:
            raise ValueError(f"its user namespace is not the pod's ({own[1]}, not {own[0]}): the firewall would not "
                             "know its users (a userns setting of containers.conf?)")
        return
    modes = answer("inspect", "--type", "container", "--format", "{{.HostConfig.UsernsMode}}", f"{pod}-agent", member)
    if len(modes) != 2:
        raise ValueError(f"podman's answer about the user namespaces of {member} is not understood")
    if modes[0] != modes[1]:
        raise ValueError(f"its user namespace is not the agent's ({modes[1] or 'the default'}, not "
                         f"{modes[0] or 'the default'}): the firewall would not know its users (a userns setting of "
                         "containers.conf?)")


def start_member(a, pod, service, session, l, run, limits, readlink=None):
    """SERVICE (one of members) in POD: its data volumes made, its container created, initialised (its namespaces
    made, nothing of the image run: podman init), proven to be in the pod's user namespace (and behind the VPN's
    kill switch), and only then started. `sandbox-ai browser start` (browser_live.py) does this for the browser added
    while the run goes on - the same steps, the same container; a start's launch does it for all its members with
    prepare_member (concurrently) and begin_member (in order). ValueError when one fails (a half-made container
    removed)."""
    prepare_member(a, pod, service, session, l, run, limits, readlink)
    begin_member(a, pod, service, l, run)


def prepare_member(a, pod, service, session, l, run, limits, readlink=None):
    """The first half of start_member: SERVICE's data volumes made, its container created, initialised and proven
    (user namespace, VPN) - nothing of it runs yet. Independent of every other member's (their own containers and
    volumes), so launch does them at once. ValueError when one fails (a half-made container removed)."""
    for path, kind, volume in data_mounts(a, service):
        if kind == "volume" and service.get("artex"):
            artex_volume(a, volume, l, run)  # (made, or proven to be this session's: never another's findings)
            continue
        if kind == "volume" and run(l.podman_command(a, "volume", "exists", volume), stdin=subprocess.DEVNULL,
                                    capture_output=True, timeout=60).returncode != 0:
            made = run(volume_create_command(a, volume, l), stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, timeout=60)
            if made.returncode != 0:
                raise ValueError(f"the volume {volume} for {path}: {(made.stderr or '').strip()[-300:]}")
    if service.get("files"):  # files=: its folder of the run on this host, there before its container is
        try:
            make_files_dir(files_dir(a, service))
        except OSError as exc:
            raise ValueError(f"its folder {files_dir(a, service)} (files=): {exc.strerror or exc}") from None
    # Created, initialised (its namespaces made, nothing of the image run: podman init), proven, and only then
    # started: nothing of it ever runs outside the pod's user namespace or the VPN's network namespace.
    argv, env = (browser_module().create_command if service.get("browser") else
                 cairn_module().create_command if service.get("cairn") else
                 artex_module().create_command if service.get("artex") else
                 ssh_proxy_module().create_command if service.get("ssh_proxy") else create_command)(
        a, pod, service, session, l, limits)
    done = run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300,
               env={**os.environ, **env})
    if done.returncode != 0:
        remove_container(a, pod, service, l, run)  # (a half-made one)
        raise ValueError(f"{(done.stderr or '').strip()[-400:] or 'podman create failed'}")
    try:
        step = "it could not be initialised"
        done = run(l.podman_command(a, "init", container_name(pod, service)), stdin=subprocess.DEVNULL,
                   capture_output=True, text=True, timeout=120)
        if done.returncode != 0:
            raise ValueError((done.stderr or "").strip()[-300:] or "podman init failed")
        step = "it is not in the pod's user namespace"
        check_userns(a, pod, service, l, run, readlink or os.readlink)
        step = "before its start"
        check_vpn(a, pod, service, l, run, started=False)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        remove_container(a, pod, service, l, run)
        raise ValueError(f"{step} ({exc}); it was removed" if step.startswith("it ") else
                         f"{exc} ({step}); it was removed") from None


def artex_volume(a, volume, l, run):
    """ARTEX's data volume VOLUME of the start A (its findings): made with its labels (key, state, owner) when it is
    not there; one that is there is used only when its labels say it is this session's - one an earlier session of
    the same key left (its delete kept it, or failed to remove it; another sandbox-ai state's) may hold another
    engagement's findings: a ValueError that says what to do. The session's folder notes that it has one
    (ARTEX_MARK: its delete in the app and the web page asks about it)."""
    exists = run(l.podman_command(a, "volume", "exists", volume), stdin=subprocess.DEVNULL, capture_output=True,
                 timeout=60).returncode
    sessions = l.load_sessions_module()
    if exists == 0:
        done = run(l.podman_command(a, "volume", "inspect", "--format", "json", volume), stdin=subprocess.DEVNULL,
                   capture_output=True, text=True, timeout=60)
        try:
            rows = json.loads(done.stdout or "") if done.returncode == 0 else None
            labels = rows[0].get("Labels") or {}
        except (ValueError, RecursionError, TypeError, IndexError, AttributeError):
            labels = None
        if not isinstance(labels, dict):
            raise ValueError(f"Podman did not answer about ARTEX's data volume {volume}: it is not used unchecked "
                             f"({(done.stderr or '').strip()[-200:] or 'no answer'}); try again once Podman answers")
        why = artex_volume_mismatch(labels, volume_key(a), state_id(sessions.root()), volume_owner(a, l))
        if why:
            raise ValueError(f"ARTEX's data volume {volume} is not this session's ({why}): it may hold another "
                             f"engagement's findings, so it is not used. See it: sandbox-ai artex data list; back it "
                             f"up: podman volume export {volume} --output artex-data.tar; remove it then: sandbox-ai "
                             f"artex data delete {volume}; or start under another session name")
    elif exists == 1:
        made = run(volume_create_command(a, volume, l), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                   timeout=60)
        if made.returncode != 0:
            raise ValueError(f"the volume {volume} for ARTEX's data: {(made.stderr or '').strip()[-300:]}")
    else:
        raise ValueError(f"Podman did not answer whether ARTEX's data volume {volume} is there; try again once it "
                         "answers")
    with contextlib.suppress(OSError, ValueError):
        (sessions.session_dir(volume_key(a)) / ARTEX_MARK).write_text(volume + "\n")


ARTEX_MARK = "artex-volume"  # (in the session's folder: it has ARTEX's data in that volume)


def artex_volume_mismatch(labels, key, state, owner):
    """Why the ARTEX data volume of LABELS is not the one of the session KEY (OWNER: its session.json "volume_id",
    None for a session made before it was) of the sandbox-ai state STATE; None when it is."""
    if labels.get(STATE_LABEL) != state:
        return "it was made by another sandbox-ai state (another XDG_STATE_HOME, or a version before 0.2.84)"
    if labels.get(VOLUME_LABEL) != key:
        return f"it was made for the session key {labels.get(VOLUME_LABEL)}"
    if labels.get(OWNER_LABEL) != owner:
        return "an earlier session of that name left it"
    return None


def volume_owner(a, l=None):
    """The "volume_id" of the session whose kept volumes the start A uses (OWNER_LABEL), None without one."""
    key = volume_key(a)
    if not key:
        return None
    try:
        data = json.loads(((l or launcher()).load_sessions_module().session_dir(key) / "session.json").read_text())
    except (OSError, ValueError, RecursionError):
        return None
    owner = data.get("volume_id") if isinstance(data, dict) else None
    return owner if isinstance(owner, str) and re.fullmatch(r"[0-9a-f]{16}", owner) else None


def begin_member(a, pod, service, l, run):
    """The second half of start_member: the prepared container of SERVICE started, and its VPN checked again. Run in
    the order of members (a service that needs another one up at its start finds it). ValueError when it fails (the
    container removed)."""
    try:
        step = "it could not be started"
        done = run(l.podman_command(a, "start", container_name(pod, service)), stdin=subprocess.DEVNULL,
                   capture_output=True, text=True, timeout=300)
        if done.returncode != 0:
            raise ValueError((done.stderr or "").strip()[-300:] or "podman start failed")
        step = "after its start"
        check_vpn(a, pod, service, l, run)  # its VPN container still the one checked, with its kill switch
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        remove_container(a, pod, service, l, run)
        raise ValueError(f"{step} ({exc}); it was removed" if step.startswith("it ") else
                         f"{exc} ({step}); it was removed") from None


def prepare_members(a, pod, every, session, l, run, limits, readlink=None):
    """[(service, None or the exception)] in the order of EVERY (members): each prepare_member, all at once in threads
    (one member: in place). A member prepared while another failed is removed again (never started). Never raises
    for a member's failure: that is its entry."""
    outcome = {}

    def one(service):
        try:
            prepare_member(a, pod, service, session, l, run, limits, readlink)
            outcome[service["name"]] = None
        except Exception as exc:  # noqa: BLE001 - handed back with its member
            outcome[service["name"]] = exc
    if len(every) == 1:
        one(every[0])
    else:
        threads = [threading.Thread(target=one, args=(service,), daemon=True) for service in every]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    result = [(service, outcome.get(service["name"])) for service in every]
    if any(problem is not None for _, problem in result):
        for service, problem in result:
            if problem is None:  # (made, never started)
                with contextlib.suppress(Exception):
                    remove_container(a, pod, service, l, run)
    return result


def launch(a, pod, session, alive, l=None, run=None, sleep=time.sleep, out=None, readlink=None):
    """The launcher's half of the services' start (the supervisor's: runtime.await_services). Waits for the
    supervisor's SERVICES_GO in the run's directory (its firewall and proxy are up), then starts each service in POD
    and answers in SERVICES_STARTED: {"ok": true} or {"ok": false, "error": ...}. ALIVE(): the run still starts.
    Returns the answer, or None when the run ended first."""
    l = l or launcher()
    run = run or subprocess.run
    out = out or (lambda text: print(f"agent-sandbox: {text}", file=sys.stderr))
    directory = Path(a.control_dir)
    # As long as the run starts: its supervisor writes SERVICES_GO before its agent runs, or ends.
    delays = l.RUNTIME.poll_delays(0.01, 0.1)
    while not (directory / l.RUNTIME.SERVICES_GO).exists():
        if not alive():
            return None
        sleep(next(delays))
    started, failing = [], []
    try:
        limits = enforceable(a, l)  # (in here: whatever fails, the supervisor gets its answer)
        every = members(a)
        # Each member's volumes, creation, init and checks are its own (nothing shared but the pod): all at once;
        # then their starts one after another, in order. The first member (in order) that failed is the one named.
        for service, problem in prepare_members(a, pod, every, session, l, run, limits, readlink):
            if problem is not None:
                failing.append(service["name"])
                raise problem
        for service in every:
            failing[:] = [service["name"]]
            begin_member(a, pod, service, l, run)
            started.append(service["name"])
            out(f"service {service['name']} started ({container_name(pod, service)}; logs: podman logs "
                f"{container_name(pod, service)})")
        answer = {"ok": True, "services": started}
        ready_module().write_env_file(a, session)  # (/sandbox/session/services.env: the ready services' variables)
    except Exception as exc:  # noqa: BLE001 - whatever went wrong, the supervisor gets an answer (never waits on)
        name = failing[0] if failing else next((s["name"] for s in members(a) if s["name"] not in started), "?")
        answer = {"ok": False, "error": l.printable(f"the service {name} did not start: {exc}")[:600]}
    try:
        write_answer(directory, answer, l)
    except OSError as exc:
        out(f"the services' answer could not be written ({exc}); the sandbox does not start")
    return answer


def live_members(a):
    """The containers added to the run while it runs (run.json, "live": the browser of `sandbox-ai browser start`, the
    services of `sandbox-ai service add`), as members() names them: [{"name"}]."""
    directory = getattr(a, "control_dir", None)
    if not directory:
        return []
    try:
        record = json.loads((Path(directory) / "run.json").read_text())
    except (OSError, ValueError, RecursionError):
        return []
    found = []
    browser = record.get("browser") if isinstance(record, dict) else None
    if isinstance(browser, dict) and browser.get("live") is True and not getattr(a, "browser_container", None):
        found.append({"name": "browser"})
    own = {service["name"] for service in getattr(a, "services", None) or []}
    for service in record.get("services") or [] if isinstance(record, dict) else []:  # (sandbox-ai service add)
        if isinstance(service, dict) and service.get("live") is True and isinstance(service.get("name"), str) and \
                re.fullmatch(SERVICE_NAME, service["name"]) and service["name"] not in own:
            found.append({"name": service["name"]})
    return found


def collect_logs(a, pod, l=None, run=None):
    """Before the pod goes: each service's output into the log directory (services-NAME.log), when there is one -
    those added while it ran (live_members) too."""
    l = l or launcher()
    run = run or subprocess.run
    every = members(a) + live_members(a)
    if not every or not a.log_dir:
        return []
    folder = Path(a.log_dir).expanduser()
    written = []
    for service in every:
        try:
            done = run(l.podman_command(a, "logs", "--tail", "5000", container_name(pod, service)),
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            continue
        if done.returncode != 0:
            continue
        data = (done.stdout or b"") + (done.stderr or b"")
        data = data if isinstance(data, bytes) else str(data).encode()
        target = folder / f"service-{service['name']}-{a.run_id}.log"
        with contextlib.suppress(OSError):
            images_module().write_private(target, data[-(4 << 20):])
            written.append(target)
    return written


ARTEX_VOLUME = re.compile(r"sandbox-ai-svc-(?P<key>[A-Za-z0-9_.-]{1,64})_artex-[0-9]+")  # (artex.NAME's data)


class VolumesUnknown(ValueError):
    """Podman did not answer which volumes there are (a timeout, a locked store, an error)."""


def artex_volumes(key=None, podman=None, run=None, state=None, strict=False):
    """[{"volume", "key", "state", "owner"}] of the kept volumes of ARTEX's data (volume_name of the service artex) -
    of the start KEY, or of every start; of the sandbox-ai state STATE only (STATE_LABEL: never another
    installation's), or of every state - as Podman lists them. When Podman does not answer: [] - or, STRICT,
    VolumesUnknown (a delete must not take an empty answer for "none": it would remove them). A delete asks before it
    removes one (its findings), and `sandbox-ai artex data` lists and removes those kept after their session went."""
    podman = podman or images_module().podman()
    label = VOLUME_LABEL if key is None else f"{VOLUME_LABEL}={re.sub(r'[^A-Za-z0-9_.-]', '-', str(key))[:64]}"
    try:
        listed = run_podman([*podman, "volume", "ls", "--format", "json", "--filter", f"label={label}"], run,
                            timeout=60)
        if listed.returncode != 0:
            raise VolumesUnknown((listed.stderr or "").strip()[-200:] or f"exit status {listed.returncode}")
        rows = json.loads(listed.stdout or "[]")
        if not isinstance(rows, list):
            raise VolumesUnknown("its answer is not understood")
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError) as exc:
        if strict:
            raise VolumesUnknown(str(exc) or type(exc).__name__) from None
        return []
    found = []
    for row in rows:
        name = row.get("Name") if isinstance(row, dict) else None
        labels = row.get("Labels") if isinstance(row, dict) and isinstance(row.get("Labels"), dict) else {}
        if isinstance(name, str) and ARTEX_VOLUME.fullmatch(name) and isinstance(labels.get(VOLUME_LABEL), str) and \
                (state is None or labels.get(STATE_LABEL) == state):
            found.append({"volume": name, "key": labels[VOLUME_LABEL], "state": labels.get(STATE_LABEL),
                          "owner": labels.get(OWNER_LABEL)})
    return found


def artex_volume_names(podman=None, run=None):
    """The names of every volume named as ARTEX's data (ARTEX_VOLUME), whatever its labels or state - a new session's
    key never names one of them (sessions.new_key) -; None when Podman does not answer."""
    podman = podman or images_module().podman()
    try:
        listed = run_podman([*podman, "volume", "ls", "--quiet"], run, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if listed.returncode != 0:
        return None
    return {line.strip() for line in (listed.stdout or "").splitlines() if ARTEX_VOLUME.fullmatch(line.strip())}


def volume_sizes(names, podman=None, run=None):
    """{name: bytes, or None where it cannot be told} of the volumes NAMES: their files under the mount point Podman
    names (podman volume inspect), counted here - and, where a folder of them is not readable here (rootless Podman:
    the container's users), by `podman unshare du`. None for each on a machine whose volumes are elsewhere (macOS:
    Podman's VM)."""
    names = list(names)
    if not names:
        return {}
    podman = podman or images_module().podman()
    sizes = {name: None for name in names}
    try:
        done = run_podman([*podman, "volume", "inspect", "--format", "json", *names], run, timeout=60)
        rows = json.loads(done.stdout or "[]") if done.returncode == 0 else []
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError):
        rows = []
    for row in rows if isinstance(rows, list) else []:
        name = row.get("Name") if isinstance(row, dict) else None
        point = row.get("Mountpoint") if isinstance(row, dict) else None
        if name not in sizes or not isinstance(point, str) or not os.path.isabs(point) or not os.path.isdir(point):
            continue
        total, unreadable = folder_bytes(point)
        if unreadable:
            total = None
            with contextlib.suppress(OSError, subprocess.SubprocessError, ValueError, IndexError):
                counted = run_podman([*podman, "unshare", "du", "-s", "-B1", "--", point], run, timeout=120)
                if counted.returncode == 0:
                    total = int((counted.stdout or "").split()[0])
        sizes[name] = total
    return sizes


def folder_bytes(folder):
    """(bytes of the files under FOLDER, whether a part of it could not be read)."""
    total, unreadable = 0, False

    def failed(_error):
        nonlocal unreadable
        unreadable = True
    for top, _, files in os.walk(folder, onerror=failed):
        for name in files:
            try:
                total += os.lstat(os.path.join(top, name)).st_size
            except OSError:
                unreadable = True
    return total, unreadable


def remove_volume(name, podman=None, run=None):
    """podman volume rm NAME (never --force: one a container uses stays): (removed, Podman's words)."""
    podman = podman or images_module().podman()
    try:
        done = run_podman([*podman, "volume", "rm", name], run, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    return done.returncode == 0, (done.stderr or done.stdout or "").strip()[-300:]


def forget_volumes(key, podman=None, run=None, keep=(), delete=(), state=None, failed=None, room=None):
    """Remove the kept data volumes of the start KEY (sandbox-ai delete) but those named in KEEP - of the sandbox-ai
    state STATE (STATE_LABEL; one without it, made before 0.2.84, too), never one of another state's. Never a volume
    of ARTEX's data (ARTEX_VOLUME: its findings) unless DELETE names it: those named there are removed by their name
    (the human said so), whatever a listing says. The names of those removed; FAILED (a list) gets (name, Podman's
    words) of each that was not. A full disk (Podman cannot write its state): the rest is not tried (each would fail
    the same way) - ROOM (statedirs.PodmanRoom) makes room once first where given."""
    podman = podman or images_module().podman()
    key = re.sub(r"[^A-Za-z0-9_.-]", "-", str(key))[:64]
    failed = [] if failed is None else failed
    room = room or OnceFull()
    removed = []
    try:
        listed = run_podman([*podman, "volume", "ls", "--format", "json", "--filter", f"label={VOLUME_LABEL}={key}"],
                            run, timeout=60)
        rows = json.loads(listed.stdout or "[]") if listed.returncode == 0 else []
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError):
        rows = []  # (left for gc: leftover_volumes)
    for row in rows if isinstance(rows, list) else []:
        name = row.get("Name") if isinstance(row, dict) else None
        labels = row.get("Labels") if isinstance(row, dict) and isinstance(row.get("Labels"), dict) else {}
        if not isinstance(name, str) or name in keep or name in delete or ARTEX_VOLUME.fullmatch(name) or \
                labels.get(VOLUME_LABEL) != key or (state and labels.get(STATE_LABEL) not in (None, state)):
            continue
        said = attempt(room, lambda name=name: remove_volume(name, podman, run))
        (removed.append(name) if said is None else failed.append((name, said)))
    for name in delete:
        if name in keep:
            continue
        said = attempt(room, lambda name=name: remove_volume(name, podman, run))
        (removed.append(name) if said is None else failed.append((name, said)))
    return removed


DISK_FULL = re.compile(r"database or disk is full|no space left on device|disk quota exceeded", re.I)  # (statedirs)
NOT_TRIED = "not tried: the disk is full (no space left on device)"  # (statedirs.NOT_TRIED)


class OnceFull:
    """A room (statedirs.PodmanRoom's attempt) that makes none: after the first full disk the rest is not tried."""

    full = False

    def attempt(self, call):
        if self.full:
            return NOT_TRIED
        why = call()
        self.full = bool(why and DISK_FULL.search(why))
        return why


def state_id(folder):
    """STATE_LABEL's value: a short hash of the sessions' folder (sessions.root()) the volume's start lives in."""
    return hashlib.sha256(str(Path(folder)).encode()).hexdigest()[:16]


def volume_create_command(a, volume, l):
    """podman volume create of the kept volume VOLUME of the start A: labelled with its key (VOLUME_LABEL: what
    sandbox-ai delete removes it by), its sandbox-ai state (STATE_LABEL: what gc judges it by) and its session
    (OWNER_LABEL: a later session of the same key never takes it over)."""
    owner = volume_owner(a, l)
    return l.podman_command(a, "volume", "create", "--label", f"{VOLUME_LABEL}={volume_key(a)}", "--label",
                            f"{STATE_LABEL}={state_id(l.load_sessions_module().root())}",
                            *(["--label", f"{OWNER_LABEL}={owner}"] if owner else []), volume)


def leftover_volumes(keys, podman=None, run=None, remove=True, state=None, room=None, stayed=None):
    """`sandbox-ai gc`: the kept data volumes (VOLUME_LABEL: a --service's keep=yes; never ARTEX's, whose findings
    the human keeps or removes: artex_volumes, sandbox-ai artex data) whose start is gone - its key, as volume_key
    makes it, is none of KEYS (the starts there are) - removed unless REMOVE is False, never with --force (one a container uses stays for a later gc). A delete
    removes a start's volumes (forget_volumes); these are what one could not (Podman did not answer then) and what a
    session whose first start failed left before 0.2.84. Only those of the sandbox-ai state STATE (state_id of the
    sessions' folder KEYS were read from: STATE_LABEL), never one of another state's, nor one without that label
    (made before 0.2.84: its state is not known). Their names. KEYS or STATE None (which starts there are is not
    known), or Podman that does not answer: nothing."""
    if keys is None or not state:
        return []
    podman = podman or images_module().podman()
    known = {re.sub(r"[^A-Za-z0-9_.-]", "-", str(key))[:64] for key in keys}
    try:
        listed = run_podman([*podman, "volume", "ls", "--format", "json", "--filter", f"label={VOLUME_LABEL}"], run,
                            timeout=60)
        rows = json.loads(listed.stdout or "[]") if listed.returncode == 0 else []
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError):
        return []
    found = []
    for row in rows if isinstance(rows, list) else []:
        labels = row.get("Labels") if isinstance(row, dict) else None
        name = row.get("Name") if isinstance(row, dict) else None
        key = labels.get(VOLUME_LABEL) if isinstance(labels, dict) else None
        if not isinstance(name, str) or not isinstance(key, str) or not key or key in known or \
                not name.startswith("sandbox-ai-svc-") or labels.get(STATE_LABEL) != state or \
                ARTEX_VOLUME.fullmatch(name):
            continue  # (ARTEX's data - its findings - goes only when the human says so: sandbox-ai artex data)
        if remove:
            # (ROOM: statedirs.PodmanRoom - a full disk made room for once, then not tried further; STAYED gets
            # {"volume NAME": what Podman said}: gc says a full disk once)
            why = attempt(room, lambda name=name: remove_volume(name, podman, run))
            if why is not None:
                if stayed is not None:
                    stayed[f"volume {name}"] = why
                continue  # (a container uses it: a later gc)
        found.append(name)
    return found


def attempt(room, remove):
    """REMOVE() -> (done, what Podman said) run through ROOM (statedirs.PodmanRoom) when there is one: None when
    done, else what Podman said (NOT_TRIED once the disk is known full)."""
    def call():
        done, said = remove()
        return None if done else (said or "Podman refused it")
    return call() if room is None else room.attempt(call)


# -- the command (sandbox-ai images pull|build-image|list; remove: images.py) --

def build_mode():
    """The security mode `images build-image` runs under (your defaults' mode, the administrator's floor): in high
    and paranoid no question about a license is asked (toolchains.default_mode)."""
    try:
        return launcher().load_toolchains_module().default_mode(launcher())
    except Exception:  # noqa: BLE001 - not told: asked as in medium (the option is needed without a terminal anyway)
        return None


def main(argv, out=print, run=None):
    parser = argparse.ArgumentParser(prog="sandbox-ai images", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    pulling = sub.add_parser("pull")
    pulling.add_argument("reference")
    pulling.add_argument("--as", dest="name", help="its name (default: the repository's last part)")
    pulling.add_argument("--replace", action="store_true", help="replace an image of that name")
    pulling.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    building = sub.add_parser("build-image")
    building.add_argument("name")
    source = building.add_mutually_exclusive_group(required=True)
    source.add_argument("-f", "--file", help="the Containerfile to build")
    source.add_argument("--builtin", metavar="TEMPLATE", help="one of sandbox-ai's own Containerfiles instead")
    building.add_argument("--context", help="the build context (default: the Containerfile's folder)")
    building.add_argument("--replace", action="store_true", help="replace an image of that name")
    building.add_argument("--trust-agent-written", action="store_true",
                          help="build a Containerfile or context that lies where a sandbox can write (you reviewed it)")
    building.add_argument("--build-network", action="store_true",
                          help="give its RUN steps the network: this host's own, outside the sandbox's firewall, VPN "
                               "and Tor (default: none)")
    building.add_argument("--accept-android-sdk-license", action="store_true",
                          help="for one of sandbox-ai's own Containerfiles that is built from Google's SDK downloads "
                               "(--builtin android-emulator): you accept the Android Software Development Kit "
                               "License Agreement (https://developer.android.com/studio/terms) - without it the "
                               "question is asked on a terminal, never in the modes high and paranoid")
    building.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    listed = sub.add_parser("list")
    listed.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    own = sub.add_parser("templates")
    own.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    args = parser.parse_args(argv)
    if args.command == "templates":
        rows = templates()
        if args.json:
            out(json.dumps(rows, indent=2))
        if not args.json:  # (one row a template: what it is, what it brings as a service, a license it asks about)
            t = images_module().textout()
            t.grid(["TEMPLATE", "WHAT IT IS"],
                    [[row["template"] + ("" if row["image"] == row["template"] else f" (as {row['image']})"),
                      row["description"] + (f"; as --service {row['image']} it brings: "
                                            f"{row['spec'].replace(',', ', ')}" if row["spec"] else "")
                      + (f"; asks you to accept the {row['terms']['title']}, {row['terms']['url']} "
                         f"({row['terms']['option']} for a script)" if row["terms"] else "")
                      + (f"; built as: {', '.join(row['built'])}" if row["built"] else "")] for row in rows],
                    out=out, indent=0)
            t.prose("build one: sandbox-ai images build-image NAME --builtin TEMPLATE", out, "muted")
        return 0
    if args.command == "pull":
        name, entry = pull(args.reference, args.name, args.replace, run=run,
                           out=(lambda text: print(text, file=sys.stderr)) if args.json else out)
        if args.json:
            out(json.dumps({"name": name, **entry}, indent=2))
        return 0
    if args.command == "build-image":
        def built(trusted):
            return build(args.name, args.file, args.context, args.replace, run=run,
                         out=(lambda text: print(text, file=sys.stderr)) if args.json else out,
                         trust_agent_written=trusted, network=args.build_network,
                         builtin=args.builtin, accepted=args.accept_android_sdk_license,
                         mode=build_mode() if args.builtin else None)
        try:
            name, entry = built(args.trust_agent_written)
        except ValueError as exc:
            # A Containerfile an agent could have written: on a terminal the human's own yes - No first, never by
            # --fix - that it was reviewed, then built (dead-end round R10: the option was to type again).
            if not getattr(exc, "agent_written", False) or args.json:
                raise
            print(f"sandbox-ai images: {exc}", file=sys.stderr)
            if not fixes_module().choice_asked("you reviewed it and every file it copies: build it all the same"):
                return 1
            name, entry = built(True)
        if args.json:
            out(json.dumps({"name": name, **entry}, indent=2))
        return 0
    damaged = {}
    rows = listing(run=run, damaged=damaged)
    for line in damaged_note(damaged):  # (standard error: --json's standard output is the JSON alone)
        print(line, file=sys.stderr)
    if args.json:
        out(json.dumps(rows, indent=2))
    else:
        show_rows(rows, out)
    return 0
