#!/usr/bin/env python3
"""sandbox-ai devices / limits: change the hardware and resource limits of a running sandbox.

  sandbox-ai devices list [RUN] [--json]        the run's devices: identity, rule, state
  sandbox-ai devices add [RUN] DEVICE           hand a host device to the running sandbox (as --device)
  sandbox-ai devices remove [RUN] DEVICE|ID     take it away again
  sandbox-ai devices scan [--json]              this machine's devices a sandbox could be given (read-only)
  sandbox-ai limits [RUN] [--memory SIZE] [--cpus N] [--pids N] [--keep]   change the running sandbox's limits
                                                (--keep: its later starts too - its kept start's saved options)
  sandbox-ai limits [RUN] --show [--json]       the limits it runs with now, which of them are kept (nothing changed)

DEVICE: a path under /dev, or usb:VENDOR:PRODUCT[:SERIAL] (the USB device's nodes, found through sysfs).
RUN as for `sandbox-ai net` ($SANDBOX_AI_RUN; may be left out when only one sandbox runs). A device gets
the same checks as --device at the start (refused devices, the udev rule your user needs, Bluetooth
adapters, the administrator's policy, the device rules of the run's rulesets: deny refuses it, ask puts a
question to `sandbox-ai approvals`) and lasts until the sandbox ends or `remove`. A USB device given by
identity is attached again when it is replugged under another node (within 5 minutes; logged to
devices.jsonl).

How: nothing runs in the sandbox. A helper of your own user enters the sandbox's user namespace (you own it),
clones the device node there (open_tree) and mounts it into each of the sandbox's mount namespaces, the
agent's under Firejail included (move_mount; Linux 5.2 or later). Limits go to the cgroup the start put them on
(Podman: the agent container's own libpod-<id>.scope, not the pod's; Bubblewrap: its systemd scope):
`systemctl --user set-property --runtime` for a systemd scope, else the cgroup files where delegated - and to each
cgroup below it down to the sandbox's own process that has limits of its own (crun's .../container leaf), which is
what binds and what the agent sees; --show reads from there up.

Standard library only.
"""
import argparse
import contextlib
import ctypes
import errno
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import struct
import subprocess
import sys
import time


def _lazy_regex():
    """LazyRegex (lazyre.py: a pattern compiled at its first use, not at import), the one copy of this process."""
    import sys
    loaded = sys.modules.get("sandbox_ai_lazyre")
    if loaded is None:
        import importlib.util
        import os
        spec = importlib.util.spec_from_file_location(
            "sandbox_ai_lazyre", os.path.join(os.path.dirname(os.path.realpath(__file__)), "lazyre.py"))
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_lazyre", loaded)
    return loaded.LazyRegex


LazyRegex = _lazy_regex()

HERE = Path(__file__).resolve().parent
PROC = Path("/proc")
CGROUP_ROOT = Path("/sys/fs/cgroup")
SYS_OPEN_TREE, SYS_MOVE_MOUNT = 428, 429  # the same number on every architecture
OPEN_TREE_CLONE, OPEN_TREE_CLOEXEC, AT_RECURSIVE = 1, 0o2000000, 0x8000
MOVE_MOUNT_F_EMPTY_PATH = 0x4
AT_FDCWD = -100
CLONE_NEWNS, CLONE_NEWUSER = 0x00020000, 0x10000000
MNT_DETACH = 2
_modules = {}


def noted(out=print):
    """OUT for a note of what worked (launchlog.note: always in launcher.log, said by OUT only in debug mode -
    --debug, SANDBOX_AI_DEBUG; a front end's debug setting: SANDBOX_AI_NOTES)."""
    return module("launchlog").load().noter(out)


def module(name):
    if name not in _modules:
        spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_devices", HERE / f"{name}.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _modules[name] = loaded
    return _modules[name]


# --- which processes are the sandbox ----------------------------------------------------------------


def read(path, limit=1 << 16):
    try:
        with open(path, "rb") as stream:
            return stream.read(limit)
    except OSError:
        return None


def namespace(proc, pid, kind):
    try:
        return os.readlink(proc / str(pid) / "ns" / kind)
    except OSError:
        return None


def started(proc, pid):
    """The start time of PID (/proc/PID/stat field 22, clock ticks since boot); a process without one (gone, or a
    test's stand-in) sorts last."""
    data = read(proc / str(pid) / "stat")
    fields = (data or b"").decode("utf-8", "replace").rpartition(")")[2].split()
    return int(fields[19]) if len(fields) > 19 and fields[19].isdigit() else float("inf")


def cgroup_path(proc, pid):
    """The cgroup v2 path of PID ("/user.slice/..."), or None."""
    data = read(proc / str(pid) / "cgroup")
    for line in (data or b"").decode("utf-8", "replace").splitlines():
        if line.startswith("0::"):
            return line[3:]
    return None


NS_GET_PARENT = 0xB702  # _IO(0xb7, 0x2): the parent of a user namespace


def owner_is_us(proc, pid):
    """The user namespace of PID is a child of this process's own: the one rootless Podman or Bubblewrap made, never
    one the agent made inside it (its parent would be the sandbox's, not ours). False when it cannot be told."""
    try:
        fd = os.open(Path(proc) / str(pid) / "ns" / "user", os.O_RDONLY | os.O_CLOEXEC)
    except OSError:
        return False
    try:
        parent = fcntl.ioctl(fd, NS_GET_PARENT)
    except OSError:
        return False
    finally:
        os.close(fd)
    try:
        return os.fstat(parent).st_ino == os.stat("/proc/self/ns/user").st_ino
    finally:
        os.close(parent)


def podman_groups(own):
    """(the container's own cgroup, the pod's) of a Podman container's process in the cgroup OWN: the container's is
    its libpod-<id>.scope (libpod-<id> without systemd), also when crun put the process into a cgroup below it
    (.../libpod-<id>.scope/container); the pod's is the one above it. (OWN, OWN) when there is none."""
    parts = own.split("/")
    for index in range(len(parts) - 1, 0, -1):
        if parts[index].startswith("libpod-") and not parts[index].startswith("libpod-conmon-"):
            return "/".join(parts[:index + 1]), "/".join(parts[:index]) or "/"
    return own, own


def sandbox_processes(record, proc=PROC, owned=None):
    """{"pids", "mntns": {ns: pid}, "user": pid, "cgroup", "limits"} of the running sandbox RECORD (run.json): the
    processes whose /sandbox/session/config.json is this run's (the session directory is the run's own), and every
    process of the same pod (Podman: the pod's cgroup) or user namespace (Bubblewrap). "cgroup" holds them all (the
    pod's), "limits" is the cgroup the start put --memory, --cpus and --pids on (the agent container's own: Podman
    sets them there, not on the pod). None if it is not found."""
    want = read(Path(record.get("session_dir", "")) / "config.json")
    if not want:
        return None
    pids = sorted(int(entry.name) for entry in proc.iterdir() if entry.name.isdigit()) if proc.is_dir() else []
    anchors = [pid for pid in pids if read(proc / str(pid) / "root" / "sandbox" / "session" / "config.json") == want]
    # A process the agent put into a user namespace of its own sees the same file: never the anchor (the helper
    # would enter that namespace, where the agent holds every right and could undo read-only). Checked on the real
    # /proc only; tests hand in OWNED.
    owned = owned or ((lambda pid: owner_is_us(proc, pid)) if Path(proc) == PROC else (lambda pid: True))
    anchors = [pid for pid in anchors if owned(pid)]
    if not anchors:
        return None
    # The anchor is the sandbox's oldest process (its init, the supervisor's first): one the agent ran a moment ago
    # sees the same file, and a short-lived one as the anchor was gone before the helper could use it ("process N of
    # the sandbox is gone"). The lowest PID is not the oldest once PIDs wrapped around.
    anchors.sort(key=lambda pid: (started(proc, pid), pid))
    anchor = anchors[0]
    if record.get("backend") == "podman":
        # All rootless containers share Podman's user namespace; the pod's cgroup is this sandbox's alone.
        container, prefix = podman_groups(cgroup_path(proc, anchor) or "")
        members = [pid for pid in pids if prefix and (cgroup_path(proc, pid) or "").startswith(prefix + "/")
                   or pid in anchors]
        group, limits = prefix, container
    else:
        user = namespace(proc, anchor, "user")
        members = [pid for pid in pids if namespace(proc, pid, "user") == user]
        group = limits = cgroup_path(proc, anchor)
    mounts, own_user = {}, namespace(proc, anchor, "user")
    for pid in members:
        ns = namespace(proc, pid, "mnt")
        # Only the sandbox's own mount namespaces (the pod's infra container has no /sandbox), of its own user
        # namespace: never one the agent made itself.
        if ns and ns not in mounts and (proc / str(pid) / "root" / "sandbox").is_dir() and \
                namespace(proc, pid, "user") == own_user:
            mounts[ns] = pid
    # "leaf": the anchor's own cgroup - with crun below the container's scope (.../libpod-<id>.scope/container), where
    # crun puts --memory, --cpus and --pids-limit as well: what binds the agent and what it sees as /sys/fs/cgroup
    return {"pids": members, "mntns": mounts, "user": anchor, "cgroup": group, "limits": limits or group,
            "leaf": cgroup_path(proc, anchor) or limits or group}


# --- the namespace helper (runs in a process of its own: setns needs a single thread) --------------


def libc():
    library = ctypes.CDLL(None, use_errno=True)
    library.syscall.restype = ctypes.c_long
    return library


def check(result, what):
    if result < 0:
        code = ctypes.get_errno()
        if code == errno.ENOSYS:
            raise OSError(code, f"{what}: this kernel has no new mount API (Linux 5.2 or later is needed)")
        raise OSError(code, f"{what}: {os.strerror(code)}")
    return result


def helper(op, user_pid, device, targets, proc=PROC, c=None):
    """In this (fresh, single-threaded) process: enter the user namespace of USER_PID, then add (or remove)
    DEVICE in the mount namespace of every pid in TARGETS."""
    c = c or libc()
    user = os.open(proc / str(user_pid) / "ns" / "user", os.O_RDONLY)
    mounts = [os.open(proc / str(pid) / "ns" / "mnt", os.O_RDONLY) for pid in targets]
    check(c.setns(user, CLONE_NEWUSER), "enter the sandbox's user namespace")
    trees = []
    if op == "add":
        # A mount namespace of our own, owned by the sandbox's user namespace, may clone the host's node.
        check(c.unshare(CLONE_NEWNS), "a private mount namespace")
        flags = OPEN_TREE_CLONE | OPEN_TREE_CLOEXEC | (AT_RECURSIVE if os.path.isdir(device) else 0)
        trees = [check(c.syscall(SYS_OPEN_TREE, AT_FDCWD, device.encode(), flags), f"clone {device}")
                 for _ in mounts]
    for index, fd in enumerate(mounts):
        check(c.setns(fd, CLONE_NEWNS), "enter a mount namespace of the sandbox")
        if op == "add":
            if not os.path.lexists(device):
                # the folders above it too: a sandbox has no /dev/dri, /dev/snd or /dev/bus/usb/BBB of its own
                os.makedirs(os.path.dirname(device), mode=0o755, exist_ok=True)
                if os.path.isdir(f"/proc/self/fd/{trees[index]}"):
                    os.makedirs(device, exist_ok=True)
                else:
                    os.close(os.open(device, os.O_CREAT | os.O_WRONLY, 0o600))
            check(c.syscall(SYS_MOVE_MOUNT, trees[index], b"", AT_FDCWD, device.encode(), MOVE_MOUNT_F_EMPTY_PATH),
                  f"mount {device}")
        elif c.umount2(device.encode(), MNT_DETACH) < 0 and ctypes.get_errno() != errno.ENOENT:
            check(-1, f"unmount {device}")  # (ENOENT: not there in this namespace, nothing to unmount)
    if op != "add":
        # The mount point add made, removed only once every namespace is unmounted: the sandbox's mount
        # namespaces (the container's, Firejail's) may share one /dev, where it would be gone for the next one.
        for fd in mounts:
            check(c.setns(fd, CLONE_NEWNS), "enter a mount namespace of the sandbox")
            if os.path.lexists(device) and not os.path.isdir(device):
                with contextlib.suppress(OSError):
                    os.unlink(device)
    return 0


def run_helper(op, found, device):
    """Run helper() in a process of its own; (status, error text)."""
    targets = list(found["mntns"].values())
    if not targets:
        return 1, "no mount namespace of the sandbox found"
    result = subprocess.run([sys.executable, "-I", str(Path(__file__)), "--internal-helper", op,
                             str(found["user"]), device, *map(str, targets)],
                            capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    return result.returncode, result.stderr.strip()[-500:]


# --- what a device node is: its identity in sysfs and udev ----------------------------------------------------
#
# USB IDs, serial numbers, product names and the udev links made from them (/dev/serial/by-id/...) are what a
# device reports about itself, so another device can claim them: they identify, they do not authenticate. What
# the kernel decides (the node's device number, the sysfs tree it belongs to, the bus and device number of a USB
# device, which change at every plug) is what tells one plugged device from the next.

SYS = Path("/sys")
UDEV_DATA = Path("/run/udev/data")
SELECTOR = LazyRegex(r"usb:([0-9A-Fa-f]{4}):([0-9A-Fa-f]{4})(?::([!-~]{1,126}))?")
DEVNAME = LazyRegex(r"[A-Za-z0-9._+-]+(?:/[A-Za-z0-9._+-]+)*")
ATTRIBUTE_LIMIT = 4096
NODE_LIMIT = 64          # device nodes of one USB device
USB_SCAN_LIMIT = 512     # USB devices looked at in one search
# The raw node (/dev/bus/usb/BBB/DDD) of such a device is withheld: through it the agent could detach the
# kernel's driver and read keystrokes, a disk, a smart card or a radio directly.
RAW_WITHHELD = {"03": "an input device or security key (HID)", "08": "a disk (USB mass storage)",
                "0b": "a smart-card reader", "e0": "a Bluetooth or wireless adapter"}


def parse_selector(value):
    """{"usb": "vvvv:pppp", "serial": SERIAL or None} of usb:VENDOR:PRODUCT[:SERIAL]; None for anything else."""
    if not isinstance(value, str) or not value.startswith("usb:"):
        return None
    match = SELECTOR.fullmatch(value)
    if not match:
        raise ValueError(f"--device {shown(value)}: usb:VENDOR:PRODUCT[:SERIAL] with four hex digits each (lsusb "
                         "shows them), e.g. usb:2e8a:000a or usb:2e8a:000a:E6609CB2D3A7; the serial is printable "
                         "ASCII without spaces")
    return {"usb": f"{match[1].lower()}:{match[2].lower()}", "serial": match[3]}


def shown(value, limit=200):
    """VALUE as it may be printed: everything outside printable ASCII escaped (device-reported text included)."""
    text = str(value)[:limit]
    return "".join(c if " " <= c <= "~" else c.encode("unicode_escape").decode("ascii") for c in text)


def serial_shown(serial, debug=False):
    """A serial number as logs and questions show it: a short hash (it can identify a person's device), in full
    with --log-debug."""
    if not isinstance(serial, str):
        return serial
    if debug:
        return serial
    digest = hashlib.sha256(b"sandbox-ai device serial\0" + serial.encode("utf-8", "replace")).hexdigest()
    return "sha256:" + digest[:12]


def attribute(directory, name):
    """The sysfs attribute NAME of DIRECTORY as text, or None: missing, unreadable, not a regular file (a symlink
    planted where an attribute should be is not followed)."""
    try:
        fd = os.open(Path(directory) / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        data = os.read(fd, ATTRIBUTE_LIMIT + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    if len(data) > ATTRIBUTE_LIMIT:
        return None
    return data.decode("utf-8", "replace").strip()


def inside(path, root):
    try:
        Path(path).relative_to(root)
        return True
    except ValueError:
        return False


def node_numbers(path):
    """"MAJOR:MINOR" of the character device PATH (symlinks followed), or None."""
    try:
        info = os.stat(path)
    except OSError:
        return None
    if not stat.S_ISCHR(info.st_mode):
        return None
    return f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"


def sysfs_device(numbers, sys_root=None):
    """The sysfs directory of the character device NUMBERS ("M:m"), or None; only inside SYS/devices (a link
    that leads elsewhere is not followed there)."""
    sys_root = Path(sys_root or SYS)
    if not isinstance(numbers, str) or not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}", numbers):
        return None
    try:
        found = (sys_root / "dev" / "char" / numbers).resolve(strict=True)
        top = (sys_root / "devices").resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    return found if found != top and inside(found, top) else None


def usb_ancestor(directory, sys_root=None):
    """The USB device (the directory with idVendor and idProduct) DIRECTORY belongs to, or None."""
    sys_root = Path(sys_root or SYS)
    try:
        top = (sys_root / "devices").resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    for candidate in (Path(directory), *Path(directory).parents):
        if candidate == top or not inside(candidate, top):
            return None
        if attribute(candidate, "idVendor") is not None and attribute(candidate, "idProduct") is not None:
            return candidate
    return None


def usb_facts(device_dir):
    """What the USB device in DEVICE_DIR says about itself ("usb", "serial", "product", "classes") and where it is
    ("port", "bus": BBB/DDD, new at every plug); "unknown" lists what could not be read."""
    vendor, product = (attribute(device_dir, name) or "" for name in ("idVendor", "idProduct"))
    facts, unknown = {"port": device_dir.name}, []
    if re.fullmatch(r"[0-9a-fA-F]{4}", vendor) and re.fullmatch(r"[0-9a-fA-F]{4}", product):
        facts["usb"] = f"{vendor.lower()}:{product.lower()}"
    else:
        facts["usb"] = None
        unknown.append("usb")
    serial = attribute(device_dir, "serial")
    if serial is None and (device_dir / "serial").exists():
        unknown.append("serial")  # there, but not readable as an attribute
    elif serial is not None and not (0 < len(serial) <= 126 and all(" " <= c <= "~" for c in serial)):
        serial, unknown = None, unknown + ["serial"]
    facts["serial"] = serial
    for key in ("product", "manufacturer"):
        text = attribute(device_dir, key)
        if text:
            facts[key] = shown(text, 100)
    try:
        bus, number = int(attribute(device_dir, "busnum") or ""), int(attribute(device_dir, "devnum") or "")
        facts["bus"] = f"{bus:03d}/{number:03d}"
    except ValueError:
        facts["bus"] = None
        unknown.append("bus")
    classes = [attribute(device_dir, "bDeviceClass")]
    try:
        interfaces = sorted(device_dir.glob(f"{glob_escape(device_dir.name)}:*"))[:64]
    except OSError:
        interfaces = []
    classes += [attribute(interface, "bInterfaceClass") for interface in interfaces]
    facts["classes"] = sorted({c.lower() for c in classes if c and re.fullmatch(r"[0-9a-fA-F]{2}", c)})
    if not facts["classes"]:
        unknown.append("class")
    facts["unknown"] = unknown
    return facts


def glob_escape(name):
    return re.sub(r"([*?\[])", r"[\1]", name)


def subsystem_of(directory):
    try:
        name = os.path.basename(os.readlink(Path(directory) / "subsystem"))
    except OSError:
        return None
    return name if re.fullmatch(r"[a-z0-9_-]{1,32}", name) else None


def udev_links(numbers, udev_root=None, dev_root=None):
    """The links udev made to the device NUMBERS (/dev/serial/by-id/...), from its database."""
    data = attribute(Path(udev_root or UDEV_DATA), f"c{numbers}") if numbers else None
    dev_root = Path(dev_root or "/dev")
    links = []
    for line in (data or "").splitlines():
        link = line[2:]
        if line.startswith("S:") and DEVNAME.fullmatch(link) and ".." not in link.split("/"):
            links.append(str(dev_root / link))
    return links[:32]


def dev_names(names, dev_root=None):
    """NAMES as rules see them: below /dev (a /dev elsewhere, as in tests, is read as /dev)."""
    root = Path(dev_root or "/dev")
    result = []
    for name in names:
        if root != Path("/dev") and isinstance(name, str) and inside(name, root):
            name = "/dev/" + Path(name).relative_to(root).as_posix()
        result.append(name)
    return list(dict.fromkeys(result))


def identity(path, given=None, sys_root=None, udev_root=None, dev_root=None):
    """FACTS of the character device PATH (resolved) for the rules and the log: "node", "names" (the node, the
    path GIVEN and udev's links to it), "numbers", "subsystem", "usb", "serial", "classes", "port", "bus",
    "product" and "unknown" (what could not be read; see runtime.Ruleset.device)."""
    node = str(path)
    names = list(dict.fromkeys([node] + ([str(given)] if given and str(given) != node else [])))
    numbers = node_numbers(node)
    directory = sysfs_device(numbers, sys_root) if numbers else None
    if directory is None:
        # Not a device sysfs knows (or none at all): nothing about it can be told.
        return {"node": node, "names": dev_names(names, dev_root), "numbers": numbers, "subsystem": None, "usb": None,
                "serial": None, "classes": [], "unknown": ["subsystem", "usb", "serial", "class"]}
    names += [link for link in udev_links(numbers, udev_root, dev_root) if link not in names]
    facts = {"node": node, "names": dev_names(names, dev_root), "numbers": numbers,
             "subsystem": subsystem_of(directory)}
    unknown = [] if facts["subsystem"] else ["subsystem"]
    usb = usb_ancestor(directory, sys_root)
    if usb is None:
        facts.update(usb=None, serial=None, classes=[])
    else:
        found = usb_facts(usb)
        unknown += found.pop("unknown")
        facts.update(found)
    facts["unknown"] = unknown
    return facts


def other_facts(path, kind, given=None, dev_root=None):
    """FACTS of a directory passed whole (/dev/bus/usb, /dev/dri) or a CDI device (nvidia.com/gpu=all)."""
    node = f"cdi:{path}" if kind == "cdi" else str(path)
    names = dev_names([node] + ([str(given)] if given and kind != "cdi" else []), dev_root)
    return {"node": node, "names": names, "numbers": None, "subsystem": None, "usb": None, "serial": None,
            "classes": [], "unknown": []}


def usb_devices(sys_root=None):
    """[directory] of the USB devices present (not their interfaces), from SYS/bus/usb/devices."""
    sys_root = Path(sys_root or SYS)
    try:
        top = (sys_root / "devices").resolve(strict=True)
        entries = sorted((sys_root / "bus" / "usb" / "devices").iterdir())[:USB_SCAN_LIMIT]
    except (OSError, RuntimeError):
        return []
    found = []
    for entry in entries:
        if ":" in entry.name:
            continue  # an interface
        try:
            directory = entry.resolve(strict=True)
        except (OSError, RuntimeError):
            continue
        if directory != top and inside(directory, top) and directory not in found \
                and attribute(directory, "idVendor") is not None:
            found.append(directory)
    return found


def matching(selector, sys_root=None):
    """[(directory, usb facts)] of the USB devices present that SELECTOR names."""
    found = []
    for directory in usb_devices(sys_root):
        facts = usb_facts(directory)
        if facts["usb"] == selector["usb"] and selector.get("serial") in (None, facts["serial"]):
            found.append((directory, facts))
    return found


def usb_nodes(device_dir, sys_root=None, dev_root=None):
    """([(node, numbers)], notes) of the character devices of the USB device in DEVICE_DIR: its own raw node and its
    interfaces' (tty, video, sound ...), not those of devices behind it (a hub's). The node in /dev must have the
    device number sysfs names, or it is not taken."""
    dev_root = Path(dev_root or "/dev")
    facts = usb_facts(device_dir)
    withheld = sorted(set(facts["classes"]) & set(RAW_WITHHELD))
    nodes, notes = [], []
    for root, directories, files in os.walk(device_dir):  # symlinks (driver, subsystem, port) are not followed
        here = Path(root)
        if here != device_dir and "idVendor" in files:
            directories[:] = []  # another USB device, behind this one
            continue
        directories.sort()
        if "dev" not in files:
            continue
        numbers = attribute(here, "dev")
        event = dict(line.split("=", 1) for line in (attribute(here, "uevent") or "").splitlines() if "=" in line)
        name = event.get("DEVNAME", "")
        if not numbers or not DEVNAME.fullmatch(name) or ".." in name.split("/"):
            continue
        node = str(dev_root / name)
        if subsystem_of(here) == "block":
            notes.append(f"{node} left out: block devices (disks) are never passed to an agent")
            continue
        if node_numbers(node) != numbers:
            notes.append(f"{node} left out: it is not the device {numbers} sysfs names")
            continue
        if here == device_dir and withheld:
            notes.append(f"{node} (raw USB) left out: the device is " + " and ".join(RAW_WITHHELD[c] for c in withheld)
                         + "; through raw USB the agent could take it from its kernel driver")
            continue
        nodes.append((node, numbers))
        if len(nodes) >= NODE_LIMIT:
            notes.append(f"more than {NODE_LIMIT} device nodes: the rest is left out")
            break
    return nodes, notes


def plan(value, launcher=None, option="--device"):
    """What VALUE (--device or `devices add`) gives the agent: ([{"path", "kind", "facts"}], notes, device), DEVICE
    the USB device's facts for usb:VENDOR:PRODUCT[:SERIAL] (one device: several that match are refused, as a
    serial can be claimed by any device), else None. LAUNCHER: agent_sandbox (its checks of device paths)."""
    launcher = launcher or module("agent_sandbox")
    dev_root = launcher.DEV
    selector = parse_selector(value)
    if selector is None:
        path, kind = launcher.parse_device(value, option)
        facts = identity(path, value, dev_root=dev_root) if kind == "node" else \
            other_facts(path, kind, value, dev_root)
        return [{"path": path, "kind": kind, "facts": facts}], [], None
    found = matching(selector)
    if not found:
        raise ValueError(f"{option} {shown(value)}: no such USB device is plugged in (lsusb lists them)")
    if len(found) > 1:
        what = "devices claim this serial number" if selector["serial"] else "devices have these IDs"
        serials = sorted({serial_shown(f["serial"]) for _, f in found if f.get("serial")})
        raise ValueError(f"{option} {shown(value)}: {len(found)} {what} (ports "
                         + ", ".join(shown(f["port"], 40) for _, f in found) + "); "
                         + ("name one by its serial, usb:VENDOR:PRODUCT:SERIAL, or by its path"
                            if not selector["serial"] else
                            "a serial number is what a device claims: pass the one you mean by its path")
                         + (f" (serials {', '.join(serials)})" if serials and not selector["serial"] else ""))
    directory, device = found[0]
    nodes, notes = usb_nodes(directory, dev_root=dev_root)
    entries = []
    for node, _ in nodes:
        try:
            path, kind = launcher.parse_device(node, f"{option} {shown(value)}")
        except ValueError as exc:
            notes.append(f"{node} left out: {exc}")
            continue
        entries.append({"path": path, "kind": kind, "facts": identity(path, dev_root=dev_root)})
    if not entries:
        raise ValueError(f"{option} {shown(value)}: no device node of it can be passed"
                         + (f" ({'; '.join(notes)})" if notes else " (it has none)"))
    return entries, notes, device


# --- what this machine has: devices scan (the Board's device picker, "Add device" of a running sandbox) ----------

SCAN_LIMIT = 256  # entries of one kind
SCAN_KINDS = ("usb", "serial", "video", "render", "kvm", "sound", "gpu", "input")
SCAN_TITLES = {"usb": "USB devices", "serial": "Serial ports", "video": "Cameras and video", "render": "Render nodes",
               "kvm": "Virtual machines", "sound": "Sound", "gpu": "GPU (--gpu)", "input": "Input devices"}
SERIAL_NODES = LazyRegex(r"tty(USB|ACM|AMA)[0-9]{1,4}")
GPU_VENDORS = {"0x8086": "Intel", "0x1002": "AMD", "0x10de": "NVIDIA", "0x1af4": "virtio", "0x15ad": "VMware",
               "0x1234": "QEMU", "0x5143": "Qualcomm", "0x13b5": "ARM"}


def usb_name(facts):
    """What a USB device is called: its manufacturer (unless the product says it) and product, as it reports them."""
    product, maker = facts.get("product") or "", facts.get("manufacturer") or ""
    if maker and maker.lower() not in product.lower():
        product = f"{maker} {product}".strip()
    return product or "USB device"


def scan_entry(kind, value, label, nodes=(), option="--device", **more):
    return {"kind": kind, "value": value, "label": shown(label, 300), "nodes": list(nodes), "option": option,
            "usb": more.get("usb"), "product": more.get("product"), "manufacturer": more.get("manufacturer"),
            "links": list(more.get("links") or []), "refused": more.get("refused"), "note": more.get("note")}


def scan(sys_root=None, launcher=None, udev_root=None):
    """{"devices": [entry], "notes": [...]} of the devices of this machine a sandbox could be given (`devices scan`):
    each entry {"kind" (SCAN_KINDS), "value" (what --device or --gpu takes), "option", "label" (readable: "FTDI
    FT232R USB UART (usb:0403:6001) - /dev/ttyUSB0"), "nodes", "usb", "product", "manufacturer", "links" (udev's
    /dev/serial/by-id/...), "refused" (the launcher's reason, or None: not to be offered), "note" (its warning)}.
    Read-only, no root: sysfs, udev's database and the names in /dev. LAUNCHER: agent_sandbox (its /dev and its
    checks)."""
    launcher = launcher or module("agent_sandbox")
    sys_root = Path(sys_root or SYS)
    dev_root = Path(launcher.DEV)
    found, notes = [], []

    def name(path):
        return dev_names([str(path)], dev_root)[0]

    def below(path):
        return Path(name(path)).relative_to("/dev").as_posix()

    def refusal(path):
        for pattern, reason in launcher.DEVICE_REFUSED:
            if re.fullmatch(pattern, below(path)):
                return reason
        try:
            launcher.parse_device(str(path))
        except ValueError as exc:
            return shown(str(exc).replace(str(dev_root), "/dev"), 500)
        return None

    def warning(path):
        return next((reason for pattern, reason in getattr(launcher, "DEVICE_WARN", [])
                     if re.fullmatch(pattern, below(path))), None)

    def listed(directory, pattern):
        try:
            return sorted(entry for entry in os.listdir(dev_root / directory) if re.fullmatch(pattern, entry))[
                :SCAN_LIMIT]
        except OSError:
            return []

    def owner(path):
        """(sysfs directory, USB facts or None) of the node PATH."""
        numbers = node_numbers(str(path))
        directory = sysfs_device(numbers, sys_root) if numbers else None
        usb = usb_ancestor(directory, sys_root) if directory else None
        return directory, (usb_facts(usb) if usb else None)

    def tail(facts):
        return f" (usb:{facts['usb']})" if facts and facts.get("usb") else ""

    # USB devices by identity (their nodes found as --device usb:... finds them); hubs are no device to hand over.
    devices = []
    for directory in usb_devices(sys_root):
        facts = usb_facts(directory)
        if facts["usb"] is None or attribute(directory, "bDeviceClass") == "09" or facts["usb"].startswith("1d6b:"):
            continue
        devices.append(facts)
    for facts in devices[:SCAN_LIMIT]:
        same = [f for f in devices if f["usb"] == facts["usb"]]
        value = f"usb:{facts['usb']}"
        if len(same) > 1 and facts.get("serial") and [f.get("serial") for f in same].count(facts["serial"]) == 1:
            value += f":{facts['serial']}"
        refused, nodes = None, []
        try:
            entries, _notes, _device = plan(value, launcher)
            nodes = [name(entry["path"]) for entry in entries]
        except ValueError as exc:
            refused = shown(str(exc).removeprefix(f"--device {shown(value)}: "), 500)
        shown_nodes = [n for n in nodes if not n.startswith("/dev/bus/usb/")] or nodes
        label = f"{usb_name(facts)} ({value})" + (f" - {', '.join(shown_nodes)}" if shown_nodes else "")
        found.append(scan_entry("usb", value, label, nodes, usb=facts["usb"], product=facts.get("product"),
                                manufacturer=facts.get("manufacturer"), refused=refused))
    if (dev_root / "bus" / "usb").is_dir():
        found.append(scan_entry("usb", "/dev/bus/usb", "All USB devices, also those plugged in later - /dev/bus/usb",
                                ["/dev/bus/usb"], note=warning(dev_root / "bus" / "usb")))
    # Serial ports, cameras, input devices: the node, what it belongs to.
    for node in listed(".", SERIAL_NODES.pattern):
        path = dev_root / node
        _directory, facts = owner(path)
        numbers = node_numbers(str(path))
        links = dev_names(udev_links(numbers, udev_root, dev_root), dev_root) if numbers else []
        what = f"{usb_name(facts)} serial port" if facts else "Serial port"
        found.append(scan_entry("serial", name(path), f"{what}{tail(facts)} - {name(path)}", [name(path)],
                                usb=facts and facts.get("usb"), product=facts and facts.get("product"),
                                links=links, refused=refusal(path), note=warning(path)))
    for node in listed(".", r"video[0-9]{1,4}"):
        path = dev_root / node
        directory, facts = owner(path)
        what = (attribute(directory, "name") if directory else None) or (usb_name(facts) if facts else "Video device")
        found.append(scan_entry("video", name(path), f"{shown(what, 100)}{tail(facts)} - {name(path)}", [name(path)],
                                usb=facts and facts.get("usb"), product=facts and facts.get("product"),
                                refused=refusal(path), note=warning(path)))
    # Render nodes (the GPU's compute and video engines without the screen), /dev/kvm.
    for node in listed("dri", r"renderD[0-9]{1,4}"):
        path = dev_root / "dri" / node
        directory, _facts = owner(path)
        pci = directory.parent.parent if directory else None
        maker = GPU_VENDORS.get(attribute(pci, "vendor") or "") if pci else None
        try:
            driver = os.path.basename(os.readlink(pci / "driver")) if pci else None
        except OSError:
            driver = None
        what = " ".join(filter(None, [maker and f"{maker} graphics", driver and f"({shown(driver, 40)})"]))
        found.append(scan_entry("render", name(path), f"{what or 'GPU'} render node - {name(path)}", [name(path)],
                                refused=refusal(path), note=warning(path)))
    if (dev_root / "kvm").exists():
        found.append(scan_entry("kvm", "/dev/kvm", "KVM (virtual machines) - /dev/kvm", ["/dev/kvm"],
                                refused=refusal(dev_root / "kvm"), note=warning(dev_root / "kvm")))
    # Sound: the whole /dev/snd, as the launcher passes it.
    if (dev_root / "snd").is_dir():
        try:
            cards = sorted(filter(None, (attribute(card, "id") for card in (sys_root / "class" / "sound").glob(
                "card[0-9]*"))))[:16]
        except OSError:
            cards = []
        label = "Sound" + (f" ({', '.join(shown(c, 40) for c in cards)})" if cards else "") + " - /dev/snd"
        found.append(scan_entry("sound", "/dev/snd", label, ["/dev/snd"], note=warning(dev_root / "snd")))
    # The GPU kinds of --gpu this machine has.
    nvidia = listed(".", launcher.NVIDIA_NODES)
    if any(re.fullmatch(r"nvidia[0-9]+", n) for n in nvidia):
        note = None
        try:
            if not launcher.nvidia_cdi_available():
                note = ("with Podman, once: sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml (the NVIDIA "
                        "Container Toolkit); Bubblewrap takes /dev/nvidia* as they are")
        except OSError:
            pass
        nodes = [f"/dev/{n}" for n in nvidia]
        found.append(scan_entry("gpu", "nvidia", f"NVIDIA GPU (--gpu nvidia) - {', '.join(nodes)}", nodes, "--gpu",
                                note=note))
    if (dev_root / "dri").is_dir():
        found.append(scan_entry("gpu", "dri", "Intel/AMD graphics, render nodes (--gpu dri) - /dev/dri", ["/dev/dri"],
                                "--gpu"))
        if (dev_root / "kfd").exists():
            found.append(scan_entry("gpu", "rocm", "AMD ROCm (--gpu rocm) - /dev/dri, /dev/kfd",
                                    ["/dev/dri", "/dev/kfd"], "--gpu"))
    for node in listed("input", r"event[0-9]{1,4}"):
        path = dev_root / "input" / node
        directory, facts = owner(path)
        what = (attribute(directory.parent, "name") if directory else None) or \
            (usb_name(facts) if facts else "Input device")
        found.append(scan_entry("input", name(path), f"{shown(what, 100)}{tail(facts)} - {name(path)}", [name(path)],
                                usb=facts and facts.get("usb"), refused=refusal(path) or "an input device"))
    found.sort(key=lambda entry: SCAN_KINDS.index(entry["kind"]))
    return {"devices": found, "notes": notes}


def scan_lines(found):
    """`devices scan` as text: the devices grouped by kind, each group a table - the value to give first."""
    t, lines = module("textout"), []
    for kind in SCAN_KINDS:
        entries = [entry for entry in found["devices"] if entry["kind"] == kind]
        if not entries:
            continue
        if lines:
            lines.append("")
        t.section(SCAN_TITLES[kind], lines.append)
        refused = any(entry["refused"] or entry["note"] for entry in entries)
        t.grid(["GIVE AS", "DEVICE", *(["NOTE"] if refused else [])],
                [[entry["value"], entry["label"], *([t.style(f"refused: {entry['refused']}", "bad") if entry["refused"]
                                                     else entry["note"] or ""] if refused else [])]
                 for entry in entries], out=lines.append)
    if found["notes"]:
        lines += ([""] if lines else []) + [t.style(note, "muted") for note in found["notes"]]
    return lines or ["no devices found that a sandbox could be given"]


def judge(rules, entries):
    """[(entry, verdict)] of ENTRIES under RULES (a runtime Ruleset)."""
    return [(entry, rules.device(entry["facts"])) for entry in entries]


# --- the run's devices: devices.json, devices.jsonl, questions ---------------------------------------------------
#
# devices.json in the run's directory (hidden from the agent) holds every grant of the run: what was given
# (a path or usb:...), what it is, which nodes are attached, its state and the rule that decided. The launcher
# writes the grants of the start; `devices add` and `remove` change it; the watcher follows the devices while
# the sandbox runs. All of them hold devices.lock while they change it.

STATES = ("attached", "held", "gone", "dropped", "refused", "removed")
APPROVAL_SECONDS = 60
POLL_SECONDS = 1.0       # how often the watcher looks at sysfs
REPLUG_SECONDS = 300     # how long a device may be gone before its grant is dropped
OPEN_RECORD_SECONDS = 10  # opens of a node are counted, one record per node at most this often


def registry(record):
    return Path(record["directory"]) / "devices.json"


@contextlib.contextmanager
def locked(record):
    """devices.lock of the run, held (the registry is changed by the CLI and the watcher)."""
    fd = os.open(Path(record["directory"]) / "devices.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def load(record):
    """[grant] of the run (an older run's list of paths read as grants added by path)."""
    try:
        data = json.loads(registry(record).read_text())
    except (OSError, ValueError, RecursionError):
        return []
    if isinstance(data, list):
        return [{"id": str(index), "value": path, "by": "path", "source": "added", "kind": "node", "path": path,
                 "nodes": {path: None}, "state": "attached", "track": False}
                for index, path in enumerate((p for p in data if isinstance(p, str)), 1)]
    grants = data.get("grants") if isinstance(data, dict) else None
    return [g for g in grants if isinstance(g, dict) and g.get("state") in STATES] if isinstance(grants, list) else []


def save(record, grants):
    path = registry(record)
    temporary = path.with_name(".devices.json")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as stream:
        json.dump({"version": 2, "grants": grants}, stream)
    os.replace(temporary, path)


def added(record):
    """The values of the devices added during the run and not removed."""
    return [g["value"] for g in load(record) if g.get("source") == "added" and g.get("state") != "removed"]


def next_id(grants):
    return str(max([int(g["id"]) for g in grants if str(g.get("id", "")).isdigit()] + [0]) + 1)


def debug(record):
    return bool(record.get("log_debug"))


def value_shown(value, debug_on=False):
    """A --device value for logs: the serial of usb:VENDOR:PRODUCT:SERIAL hashed (see serial_shown)."""
    selector = parse_selector(value) if isinstance(value, str) and value.startswith("usb:") and \
        SELECTOR.fullmatch(value) else None
    if selector and selector["serial"]:
        return f"usb:{selector['usb']}:{serial_shown(selector['serial'], debug_on)}"
    return shown(value, 300)


def device_shown(facts, debug_on=False):
    """The identity fields of FACTS for logs, questions and lists (the serial hashed)."""
    if not isinstance(facts, dict):
        return {}
    result = {key: facts[key] for key in ("usb", "product", "manufacturer", "port", "bus", "subsystem", "classes")
              if facts.get(key) not in (None, [], "")}
    if facts.get("serial"):
        result["serial"] = serial_shown(facts["serial"], debug_on)
    return result


def log(record, event, grant=None, **fields):
    """One line of devices.jsonl in the run's log directory (none without one): EVENT about GRANT."""
    directory = record.get("log_dir")
    if not directory:
        return
    entry = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event, "run": record.get("run")}
    if grant:
        entry.update(grant=grant.get("id"), value=value_shown(grant.get("value"), debug(record)), by=grant.get("by"),
                     source=grant.get("source"))
        for key in ("rule", "ruleset", "decision"):
            if grant.get(key) is not None:
                entry[key] = grant[key]
        if grant.get("device"):
            entry["device"] = device_shown(grant["device"], debug(record))
    entry.update({key: value for key, value in fields.items() if value is not None})
    try:
        fd = os.open(Path(directory) / "devices.jsonl", os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW
                     | os.O_CLOEXEC, 0o600)
        with open(fd, "a") as stream:
            stream.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def run_rules(record):
    """The rulesets that judge this run's devices: the ones its start had (device-rules.json, written by the
    launcher) and the administrator's policy as it is now, so a policy changed during the run holds too."""
    runtime = module("runtime")
    sources = []
    try:
        saved = json.loads((Path(record["directory"]) / "device-rules.json").read_text())
    except (OSError, ValueError, RecursionError):
        saved = []
    sources += [s for s in saved if isinstance(s, dict)] if isinstance(saved, list) else []
    policy = module("agent_sandbox").load_policy().get("rules")
    if policy is not None:
        sources.insert(0, {"name": "policy", **runtime.Ruleset.validated(policy, "the administrator's policy: rules")})
    try:
        return runtime.Ruleset(sources)
    except runtime.RuleError as exc:
        raise ValueError(str(exc)) from None


def question_id():
    return f"{int(time.time())}-{secrets.randbelow(10 ** 9)}-{secrets.randbelow(10 ** 6) + 1}"


def file_question(record, grant, entries, verdict):
    """Put a device question (kind "device") to the human, as the sandbox's own questions: in the run's approvals
    directory, where `sandbox-ai approvals`, the app and the desktop notifications find it. Its ID."""
    directory = Path(record["directory"]) / "approvals"
    directory.mkdir(mode=0o700, exist_ok=True)
    ident = question_id()
    question = {"id": ident, "kind": "device", "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "timeout": APPROVAL_SECONDS, "value": value_shown(grant.get("value"), debug(record)),
                "nodes": [entry["path"] for entry in entries], "rule": verdict.get("rule"),
                "ruleset": verdict.get("ruleset"), "reason": shown(verdict.get("reason") or "", 500),
                "replug": bool(grant.get("after_replug")), "sandbox": {"run": record.get("run")},
                **device_shown(grant.get("device") or (entries[0]["facts"] if entries else {}), debug(record))}
    with open(os.open(directory / f"{ident}.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600),
              "w") as stream:
        json.dump(question, stream)
    log(record, "ask", grant, question=ident, nodes=question["nodes"], reason=question["reason"])
    return ident


def read_answer(record, ident):
    """{"decision", "scope"} of the answer to question IDENT, or None while there is none."""
    try:
        answer = json.loads((Path(record["directory"]) / "approvals" / f"{ident}.answer").read_text())
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(answer, dict) or answer.get("decision") not in ("allow", "deny"):
        return {"decision": "deny", "scope": "once", "reason": "unreadable answer"}
    scope = answer.get("scope") if answer.get("scope") in ("once", "run") else "run" if \
        answer.get("scope") == "always" else "once"  # a device is approved for the run at most
    # --ask allow: the launcher answered it by itself (approvals.AUTO_BY), recorded so.
    by_launcher = answer.get("by") == "ask-allow"
    return {"decision": answer["decision"], "scope": scope,
            "reason": ("allowed automatically (--ask allow)" if answer["decision"] == "allow" else
                       "refused automatically: --ask allow could not allow it") if by_launcher else "answered"}


def close_question(record, ident, answer):
    with contextlib.suppress(OSError):
        path = Path(record["directory"]) / "approvals" / f"{ident}.done"
        path.write_text(json.dumps({**answer, "id": ident}))


def wait_answer(record, ident, seconds=APPROVAL_SECONDS, poll=0.2, clock=time.monotonic):
    deadline = clock() + seconds
    while clock() < deadline:
        answer = read_answer(record, ident)
        if answer:
            return answer
        time.sleep(poll)
    return {"decision": "deny", "scope": "once", "reason": f"no answer within {seconds} s"}


# --- attaching and detaching ------------------------------------------------------------------------------------


def attach_nodes(record, paths, found, runner):
    """Mount PATHS into the sandbox FOUND; the paths attached and the errors."""
    done, errors = [], []
    for path in paths:
        status, error = runner("add", found, path)
        (errors.append(f"{path}: {error or 'the helper failed'}") if status else done.append(path))
    return done, errors


def detach_nodes(record, paths, found, runner):
    errors = []
    for path in paths:
        status, error = runner("remove", found, path)
        if status:
            errors.append(f"{path}: {error or 'the helper failed'}")
    return errors


def grant_from(value, entries, verdicts, device, source, approved=None):
    """A new grant of VALUE: ENTRIES (the nodes to attach) with their VERDICTS."""
    strictest = max(verdicts, key=lambda v: ("allow", "ask", "deny").index(v["decision"])) if verdicts else \
        {"decision": "allow", "rule": None, "ruleset": None}
    first = entries[0]["facts"] if entries else {}
    selector = parse_selector(value)
    usb_backed = bool(device) or isinstance(first.get("usb"), str)
    return {"value": value, "by": "identity" if selector else "path", "source": source,
            "selector": selector, "kind": entries[0]["kind"] if entries else "node",
            "path": entries[0]["path"] if entries and not selector else None,
            "device": {key: (device or first).get(key) for key in ("usb", "serial", "product", "manufacturer", "port",
                                                                  "bus", "classes")} if usb_backed else None,
            "nodes": {entry["path"]: entry["facts"].get("numbers") for entry in entries},
            "track": usb_backed and all(entry["kind"] == "node" for entry in entries),
            "decision": strictest["decision"], "rule": strictest.get("rule"), "ruleset": strictest.get("ruleset"),
            "approved": approved, "since": time.time(), "replugs": 0}


def present(grant, sys_root=None):
    """Whether the device GRANT attached is still there: every node with its device number, on the same plugged
    USB device (vendor, product, serial, bus and device number). Else the reason it is not."""
    for node, numbers in (grant.get("nodes") or {}).items():
        now = node_numbers(node)
        if now is None:
            return "unplugged"
        if numbers and now != numbers:
            return "another device has the node now"
        device = grant.get("device")
        if device and numbers:
            directory = sysfs_device(numbers, sys_root)
            usb = usb_ancestor(directory, sys_root) if directory else None
            if usb is None:
                return "unplugged"
            facts = usb_facts(usb)
            if any(facts.get(key) != device.get(key) for key in ("usb", "serial", "bus")):
                return "another device has the node now"
    return None


# --- inotify: who opens the nodes ------------------------------------------------------------------------------


class Opens:
    """Opens of the attached nodes, through inotify on the host: a watch is on the device node's inode, which the
    sandbox's bind mount shares, so it sees opens in the sandbox's mount namespaces and also the host's own (they
    cannot be told apart here). Counted per node, one record at most every OPEN_RECORD_SECONDS."""
    IN_CLOSE_WRITE, IN_CLOSE_NOWRITE, IN_OPEN, IN_IGNORED = 0x8, 0x10, 0x20, 0x8000

    def __init__(self, c=None):
        self.c = c or ctypes.CDLL(None, use_errno=True)
        self.fd = self.c.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        self.watches, self.counts = {}, {}

    def watch(self, node):
        if self.fd < 0 or node in self.watches.values():
            return
        wd = self.c.inotify_add_watch(self.fd, os.fsencode(node), self.IN_OPEN | self.IN_CLOSE_WRITE
                                      | self.IN_CLOSE_NOWRITE)
        if wd >= 0:
            self.watches[wd] = node

    def forget(self, node):
        for wd, watched in list(self.watches.items()):
            if watched == node:
                self.c.inotify_rm_watch(self.fd, wd)
                del self.watches[wd]

    def read(self, now):
        if self.fd < 0:
            return
        while True:
            try:
                data = os.read(self.fd, 65536)
            except (BlockingIOError, InterruptedError):
                return
            except OSError:
                return
            offset = 0
            while offset + 16 <= len(data):
                wd, mask, _, length = struct.unpack_from("iIII", data, offset)
                offset += 16 + length
                node = self.watches.get(wd)
                if mask & self.IN_IGNORED:
                    self.watches.pop(wd, None)
                if node is None:
                    continue
                count = self.counts.setdefault(node, {"opens": 0, "closed_after_write": 0, "first": now})
                count["opens"] += bool(mask & self.IN_OPEN)
                count["closed_after_write"] += bool(mask & self.IN_CLOSE_WRITE)

    def records(self, now, final=False):
        """[(node, counts)] due now (all with FINAL)."""
        due = [(node, count) for node, count in self.counts.items()
               if final or now - count["first"] >= OPEN_RECORD_SECONDS]
        for node, _ in due:
            del self.counts[node]
        return [(node, {k: v for k, v in count.items() if k != "first"}) for node, count in due
                if count["opens"] or count["closed_after_write"]]

    def close(self):
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1


# --- the watcher: unplug, replug, questions -----------------------------------------------------------------------


class Watcher:
    """Follows the run's grants while it runs (one step every POLL_SECONDS):

    - attached and tracked (on USB): when the device is unplugged, or another device has its node now, its nodes
      are taken from the sandbox (the stale node would open whatever gets that device number next) - "detach";
    - gone: a grant by identity is attached again when a device with its vendor, product (and serial) appears,
      under whatever node, and the rules still allow it - "replug"; a grant by path only when the same device
      comes back at the same path. After REPLUG_SECONDS gone the grant is dropped - "drop";
    - held: its question is filed, and the nodes attached once it is allowed - "answer", "attach"."""

    def __init__(self, record, runner=None, finder=None, rules=None, clock=time.time, opens=None, launcher=None):
        self.record, self.clock = record, clock
        self.runner, self.finder = runner or run_helper, finder or sandbox_processes
        self.rules = rules
        self.launcher = launcher
        self.opens = opens
        self.found, self.found_time = None, 0.0

    def sandbox(self):
        """The sandbox's processes (looked up at most every 5 s)."""
        now = self.clock()
        if self.found is None or now - self.found_time > 5:
            self.found, self.found_time = self.finder(self.record), now
        return self.found

    def ruleset(self):
        if self.rules is None:
            self.rules = run_rules(self.record)
        return self.rules

    def step(self):
        with locked(self.record):
            grants = load(self.record)
            before = json.dumps(grants, sort_keys=True)
            for grant in grants:
                try:
                    if grant.get("state") == "attached" and grant.get("track"):
                        self.check(grant, grants)
                    elif grant.get("state") == "gone":
                        self.replug(grant, grants)
                    elif grant.get("state") == "held":
                        self.pursue(grant)
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    log(self.record, "error", grant, reason=shown(exc, 500))
                if self.opens is not None:
                    for node in grant.get("nodes") or {}:
                        (self.opens.watch if grant.get("state") == "attached" else self.opens.forget)(node)
            if json.dumps(grants, sort_keys=True) != before:
                save(self.record, grants)
        if self.opens is not None:
            self.opens.read(self.clock())
            for node, counts in self.opens.records(self.clock()):
                log(self.record, "open", None, node=node, **counts, seen="every process that opened it, the host's "
                    "own included")
        return grants

    def check(self, grant, grants):
        reason = present(grant)
        if reason is None:
            return
        found = self.sandbox()
        errors = detach_nodes(self.record, list(grant["nodes"]), found, self.runner) if found else []
        grant.update(state="gone", since=self.clock())
        log(self.record, "detach", grant, nodes=list(grant["nodes"]), reason=reason,
            errors=errors or None)

    def candidates(self, grant, grants):
        """(entries, notes, device) of the device that may take GRANT's place now, or None."""
        launcher = self.launcher or module("agent_sandbox")
        taken = {g["device"].get("bus") for g in grants if g is not grant and g.get("state") == "attached"
                 and g.get("device")}
        if grant.get("by") == "identity":
            found = [(d, f) for d, f in matching(grant["selector"]) if f.get("bus") not in taken]
            if len(found) > 1:
                port = (grant.get("device") or {}).get("port")
                found = [(d, f) for d, f in found if f.get("port") == port] or found
            if len(found) != 1:
                if len(found) > 1 and grant.get("noted") != "several":
                    grant["noted"] = "several"
                    log(self.record, "replug", grant, outcome="waiting", reason=f"{len(found)} devices match; "
                        "none is attached")
                return None
            directory, device = found[0]
            nodes, notes = usb_nodes(directory, dev_root=launcher.DEV)
            entries = []
            for node, _ in nodes:
                try:
                    path, kind = launcher.parse_device(node, f"--device {value_shown(grant['value'])}")
                except ValueError as exc:
                    notes.append(f"{node} left out: {exc}")
                    continue
                entries.append({"path": path, "kind": kind, "facts": identity(path, dev_root=launcher.DEV)})
            return (entries, notes, device) if entries else None
        path = grant.get("path")
        if not path or node_numbers(path) is None:
            return None
        facts = identity(path, grant.get("value"), dev_root=launcher.DEV)
        old = grant.get("device") or {}
        if facts.get("bus") in taken or any(facts.get(key) != old.get(key) for key in ("usb", "serial")):
            if grant.get("noted") != facts.get("bus"):
                grant["noted"] = facts.get("bus")
                log(self.record, "refuse", grant, node=path, reason="another device has the path now",
                    other=device_shown(facts, debug(self.record)))
            return None
        return [{"path": path, "kind": "node", "facts": facts}], [], facts

    def replug(self, grant, grants):
        if self.clock() - grant.get("since", 0) > REPLUG_SECONDS:
            grant.update(state="dropped", since=self.clock())
            log(self.record, "drop", grant, reason=f"gone for more than {REPLUG_SECONDS} s")
            return
        candidate = self.candidates(grant, grants)
        if candidate is None:
            return
        entries, notes, device = candidate
        verdicts = judge(self.ruleset(), entries)
        allowed = [(e, v) for e, v in verdicts if v["decision"] != "deny"]
        if not allowed:
            if grant.get("noted") != device.get("bus"):
                grant["noted"] = device.get("bus")
                log(self.record, "refuse", grant, nodes=[e["path"] for e in entries],
                    reason=shown(verdicts[0][1]["reason"], 500), rule=verdicts[0][1]["rule"],
                    ruleset=verdicts[0][1]["ruleset"], replug=True)
            return
        grant["device"] = {key: device.get(key) for key in ("usb", "serial", "product", "manufacturer", "port",
                                                            "bus", "classes")}
        grant["pending"] = [e["path"] for e, _ in allowed]
        grant["pending_numbers"] = {e["path"]: e["facts"].get("numbers") for e, _ in allowed}
        asking = [v for _, v in allowed if v["decision"] == "ask"]
        if asking and grant.get("approved") != "run":
            grant["after_replug"] = True
            grant.update(state="held", question=file_question(self.record, grant, [e for e, _ in allowed], asking[0]),
                         asked=self.clock(), rule=asking[0]["rule"], ruleset=asking[0]["ruleset"])
            return
        self.attach(grant, "replug")

    def attach(self, grant, event):
        found = self.sandbox()
        if not found:
            return False
        done, errors = attach_nodes(self.record, grant.get("pending") or [], found, self.runner)
        numbers = grant.pop("pending_numbers", {}) or {}
        grant.pop("pending", None)
        if not done:
            grant.update(state="refused", since=self.clock())
            log(self.record, "refuse", grant, reason="could not attach: " + "; ".join(errors))
            return False
        grant.update(state="attached", since=self.clock(), nodes={path: numbers.get(path) for path in done})
        if event == "replug":
            grant["replugs"] = grant.get("replugs", 0) + 1
        grant.pop("noted", None)
        log(self.record, event, grant, nodes=done, errors=errors or None)
        return True

    def pursue(self, grant):
        if not grant.get("question"):
            entries = [{"path": p, "facts": {}} for p in grant.get("pending") or []]
            verdict = {"rule": grant.get("rule"), "ruleset": grant.get("ruleset"),
                       "reason": f"rule {grant.get('rule')} ({grant.get('ruleset')}) asks about this device"}
            grant.update(question=file_question(self.record, grant, entries, verdict), asked=self.clock())
            return
        answer = grant.get("answer") or read_answer(self.record, grant["question"])
        if answer is None:
            if self.clock() - grant.get("asked", 0) <= APPROVAL_SECONDS:
                return
            answer = {"decision": "deny", "scope": "once", "reason": f"no answer within {APPROVAL_SECONDS} s"}
        if not grant.get("answer"):
            close_question(self.record, grant["question"], answer)
            log(self.record, "answer", grant, question=grant["question"], answer=answer["decision"],
                scope=answer["scope"], reason=answer["reason"])
            grant["answer"] = answer
        if answer["decision"] != "allow":
            grant.update(state="refused", since=self.clock())
            grant.pop("answer", None)
            return
        grant["approved"] = answer["scope"]
        if self.attach(grant, "replug" if grant.get("after_replug") else "attach"):
            grant.pop("answer", None)
            grant.pop("after_replug", None)

    def close(self):
        if self.opens is not None:
            for node, counts in self.opens.records(self.clock(), final=True):
                log(self.record, "open", None, node=node, **counts, seen="every process that opened it, the host's "
                    "own included")
            self.opens.close()


def run_alive(record):
    """The run's directory is there and its launcher runs."""
    if not Path(record["directory"], "run.json").exists():
        return False
    try:
        os.kill(int(record.get("pid")), 0)
    except (OSError, TypeError, ValueError):
        return False
    return True


def watch_devices(record, stop, interval=POLL_SECONDS, watcher=None):
    """The watcher's loop until STOP is set or the run ends (a thread of the launcher, or `--internal-watch`, which
    `devices add` starts when no watcher runs). Only one runs per run: it holds device-watch.lock."""
    try:
        fd = os.open(Path(record["directory"]) / "device-watch.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW
                     | os.O_CLOEXEC, 0o600)
    except OSError:
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return  # another one watches
    if watcher is None:
        try:
            opens = Opens()
        except OSError:
            opens = None
        watcher = Watcher(record, opens=opens)
    try:
        while not stop.is_set() and run_alive(record):
            try:
                watcher.step()
            except (OSError, ValueError) as exc:
                log(record, "error", None, reason=shown(exc, 500))
            stop.wait(interval)
    finally:
        watcher.close()
        os.close(fd)


def ensure_watcher(record):
    """Start a watcher for RUN unless one runs (it ends with the run)."""
    path = Path(record["directory"]) / "device-watch.lock"
    try:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False  # one runs
    finally:
        os.close(fd)
    subprocess.Popen([sys.executable, "-I", str(Path(__file__)), "--internal-watch", str(record["directory"])],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return True


def start_grants(record, grants):
    """The launcher's part: the grants of the start in devices.json, logged ("grant", "held" for a question)."""
    with locked(record):
        existing = load(record)
        for grant in grants:
            grant["id"] = next_id(existing)
            existing.append(grant)
            log(record, "grant", grant, nodes=list(grant.get("nodes") or grant.get("pending") or []),
                state=grant.get("state"))
        save(record, existing)
    return existing


# --- devices add / remove / list ----------------------------------------------------------------------------------


def checked_device(value, launcher=None, fixes=None):
    """(entries, notes, device) of VALUE for a running sandbox: --device's checks, the administrator's policy. FIXES
    (a list): the udev fixes of the nodes your user cannot open are put into it too (devices add --json)."""
    launcher = launcher or module("agent_sandbox")
    policy = launcher.load_policy()
    if any(entry.split("=", 1)[0] == "--device" for entry in policy.get("forbid", [])):
        raise ValueError(f"--device is not allowed by the administrator's policy ({launcher.POLICY_FILE})")
    entries, notes, device = plan(value, launcher)
    if parse_selector(value) is None:
        a = argparse.Namespace(device=[value], gpu=None, backend="podman", podman_url=None, rulesets=[])
        notes = notes + launcher.device_notes(a)
    for entry in entries:
        # A node your user cannot open: the udev rule that gives it, with its commands to copy (root's: shown, never
        # run - fixes.py), as a start lists it.
        try:
            item = None if launcher.device_access(entry["path"]) else launcher.udev_fix(entry["path"])
        except (OSError, AttributeError, KeyError):
            item = None
        if item is not None:
            if fixes is not None:  # (a program, or a terminal that is asked: not as lines to copy - round R03)
                fixes.append(item)
                continue
            notes.append(f"{item['title']} (copy these lines; they need root): "
                         + " && ".join(launcher.FIXES.command_text(command) for command in item["commands"]))
    return entries, notes, device


def active(grants):
    return [g for g in grants if g.get("state") in ("attached", "held", "gone")]


def add(record, value, out=print, runner=run_helper, finder=sandbox_processes, rules=None, wait=APPROVAL_SECONDS,
        launcher=None, watcher=ensure_watcher, fixes=None, ask=None):
    """ASK(question) -> bool: a rule's question asked where the command runs (a terminal), else it waits WAIT seconds
    for its answer in the app, the notification or `sandbox-ai approvals`."""
    entries, notes, device = checked_device(value, launcher) if fixes is None else checked_device(value, launcher,
                                                                                                  fixes)
    paths = [entry["path"] for entry in entries]

    def taken(grants):
        for grant in active(grants):
            if grant.get("value") == value or set(paths) & set(grant.get("nodes") or {}) or \
                    set(paths) & set(grant.get("pending") or []):
                raise ValueError(f"{shown(value)} was added already (grant {grant.get('id')}, {grant.get('state')})")
    taken(load(record))
    rules = rules or run_rules(record)
    verdicts = judge(rules, entries)
    refused = [(e, v) for e, v in verdicts if v["decision"] == "deny"]
    allowed = [(e, v) for e, v in verdicts if v["decision"] != "deny"]
    for entry, verdict in refused:
        notes.append(f"{entry['path']} refused: {verdict['reason']}")
    if not allowed:
        grant = {**grant_from(value, entries, [v for _, v in verdicts], device, "added"), "id": "-"}
        log(record, "refuse", grant, nodes=paths, reason=shown(refused[0][1]["reason"], 500))
        raise ValueError(f"{shown(value)}: {shown(refused[0][1]['reason'], 500)}")
    entries = [e for e, _ in allowed]
    grant = grant_from(value, entries, [v for _, v in allowed], device, "added")
    asking = [v for _, v in allowed if v["decision"] == "ask"]
    if asking:
        ident = file_question(record, {**grant, "id": "-"}, entries, asking[0])
        about = f"a rule asks about {shown(value)} ({asking[0]['rule']} of {asking[0]['ruleset']})"
        if ask is not None:
            # (on a terminal: asked right here, No first - it said "answer within 120 s with sandbox-ai approvals
            # allow ID" and waited for a second terminal; an answer the app gave meanwhile counts - dead-end R29)
            said = ask(f"{about}{': ' + shown(asking[0]['reason'], 300) if asking[0].get('reason') else ''}: "
                       "allow it for this run")
            answer = read_answer(record, ident) or {"decision": "allow" if said else "deny", "scope": "run",
                                                    "reason": "answered on the terminal"}
        else:
            out(f"{about}: answer within {wait} s with sandbox-ai approvals allow {ident} (or deny), in the app or "
                "the notification")
            answer = wait_answer(record, ident, wait)
        close_question(record, ident, answer)
        log(record, "answer", {**grant, "id": "-"}, question=ident, answer=answer["decision"], scope=answer["scope"],
            reason=answer["reason"])
        if answer["decision"] != "allow":
            raise ValueError(f"{shown(value)} was not approved ({answer['reason']})")
        grant["approved"] = answer["scope"]
    found = finder(record)
    if not found:
        raise ValueError("the sandbox's processes were not found (has it ended?)")
    with locked(record):
        grants = load(record)
        taken(grants)
        done, errors = attach_nodes(record, [e["path"] for e in entries], found, runner)
        if not done:
            raise ValueError(f"could not add {shown(value)}: {'; '.join(errors)}")
        if errors:
            notes += [f"not attached: {error}" for error in errors]
        grant.update(id=next_id(grants), state="attached", nodes={path: grant["nodes"].get(path) for path in done})
        grants.append(grant)
        save(record, grants)
    log(record, "grant", grant, nodes=done)
    log(record, "attach", grant, nodes=done)
    for note in notes:
        out(f"  {shown(note, 1000)}")
    out(f"added {', '.join(done)} to {record.get('run')}")
    noted(out)(f"  until it ends, or: sandbox-ai devices remove {record.get('run')} {shown(value)}")
    if grant["track"]:
        watcher(record)
    module("intro").refreshed(record, out)  # /sandbox/session/INTRO.md names it (a run with an intro)
    return done[0] if len(done) == 1 else done


def remove(record, value, out=print, runner=run_helper, finder=sandbox_processes):
    with locked(record):
        grants = load(record)
        resolved = str(Path(value).resolve()) if value.startswith("/") else value
        matches = [g for g in active(grants) if g.get("source") == "added" and (
            g.get("value") == value or g.get("id") == value or resolved in (g.get("nodes") or {}))]
        if not matches:
            raise ValueError(f"{shown(value)} was not added during this run (devices given at the start stay)")
        grant = matches[0]
        if grant.get("state") == "attached":
            found = finder(record)
            if not found:
                raise ValueError("the sandbox's processes were not found (has it ended?)")
            errors = detach_nodes(record, list(grant["nodes"]), found, runner)
            if errors:
                raise ValueError(f"could not remove {shown(value)}: {'; '.join(errors)}")
        grant.update(state="removed", since=time.time())
        save(record, grants)
    log(record, "remove", grant, nodes=list(grant.get("nodes") or {}))
    out(f"removed {', '.join(grant.get('nodes') or {}) or shown(value)} from {record.get('run')}")
    module("intro").refreshed(record, out)


def listing(record):
    """The grants as `devices list --json` shows them (serials hashed unless the run logs with --log-debug)."""
    result = []
    for grant in load(record):
        result.append({"id": grant.get("id"), "value": value_shown(grant.get("value"), debug(record)),
                       "by": grant.get("by"), "source": grant.get("source"), "state": grant.get("state"),
                       "nodes": list(grant.get("nodes") or {}), "device": device_shown(grant.get("device"),
                                                                                       debug(record)),
                       "decision": grant.get("decision"), "rule": grant.get("rule"), "ruleset": grant.get("ruleset"),
                       "approved": grant.get("approved"), "replugs": grant.get("replugs", 0),
                       "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(grant.get("since") or 0))})
    return result


def list_lines(record, entries):
    if not entries:
        return [f"no devices given to {record.get('run')}"]
    t, rows, lines = module("textout"), [], []
    for entry in entries:
        device = entry["device"]
        what = " ".join(filter(None, [device.get("usb"), device.get("product") and f"'{device['product']}'",
                                      device.get("serial") and f"serial {device['serial']}",
                                      device.get("port") and f"port {device['port']}"])) or "-"
        rule = f"{entry['rule']} ({entry['ruleset']})" if entry.get("rule") else "-"
        # (the device last: it is the longest, and wraps at the terminal's width with the nodes it has)
        rows.append([str(entry["id"]), t.state(entry["state"]) + (f", {entry['replugs']} replugs" if entry["replugs"]
                                                                  else ""),
                     f"{entry['value']} ({entry['source']})", shown(rule, 120),
                     shown(what, 200) + (f" at {', '.join(entry['nodes'])}" if entry["nodes"] else "")])
    t.grid(["ID", "STATE", "GIVEN", "RULE", "DEVICE"], rows, out=lines.append, indent=0)
    return lines


# --- limits ---------------------------------------------------------------------------------------------


def limit_properties(memory=None, cpus=None, pids=None, swap=None, kept_swap=None):
    """systemd properties and cgroup files of the new limits (validated as --memory/--swap/--cpus/--pids at the
    start). SWAP is the swap alone (cgroup v2 memory.swap.max, MemorySwapMax): given, it is set; else a new MEMORY
    gives as much swap again - the start's rule (swap_limit) - unless the run has a swap of its own (KEPT_SWAP: its
    start's --swap or an earlier `limits --swap`), which stays."""
    l = module("agent_sandbox")
    a = argparse.Namespace(memory=memory or "none", cpus=cpus or "none", pids=pids or "none", swap=swap)
    values = l.resource_limits(a)  # validated as at the start
    properties, files = [], {}
    if memory:
        size = values.get("memory", memory).upper() if memory != "none" else "infinity"
        properties.append(f"MemoryMax={size}")
        files["memory.max"] = bytes_of(size) if size != "infinity" else "max"
        if swap is None and kept_swap is None:
            properties.append(f"MemorySwapMax={size}")
            files["memory.swap.max"] = files["memory.max"]
    if swap is not None:
        size = values["swap"]
        properties.append(f"MemorySwapMax={'infinity' if size == 'none' else size.upper()}")
        files["memory.swap.max"] = "max" if size == "none" else bytes_of(size)
    if cpus:
        if cpus == "none":
            properties.append("CPUQuota=")
            files["cpu.max"] = "max 100000"
        else:
            properties.append(f"CPUQuota={int(round(float(values.get('cpus', cpus)) * 100))}%")
            files["cpu.max"] = f"{int(round(float(values.get('cpus', cpus)) * 100000))} 100000"
    if pids:
        properties.append(f"TasksMax={'infinity' if pids == 'none' else values.get('pids', pids)}")
        files["pids.max"] = "max" if pids == "none" else str(values.get("pids", pids))
    return properties, files


def bytes_of(size):
    units = {"K": 1 << 10, "M": 1 << 20, "G": 1 << 30, "T": 1 << 40}
    size = size.upper()
    return str(int(float(size[:-1]) * units[size[-1]])) if size[-1] in units else str(int(size))


LIMITS_LIVE = "limits-live.json"  # in the run's directory: the limits set while it runs (sandbox-ai keep offers them)
LIMIT_KEYS = ("memory", "swap", "cpus", "pids")


def limits_live(record):
    """{"memory", "swap", "cpus", "pids": the value given} of what `sandbox-ai limits` set during the run RECORD."""
    try:
        data = json.loads((Path(record["directory"]) / LIMITS_LIVE).read_text()[:4096])
    except (OSError, ValueError, RecursionError, KeyError, TypeError):
        return {}
    return {key: value for key, value in data.items() if key in LIMIT_KEYS and isinstance(value, str)
            and re.fullmatch(r"[0-9A-Za-z.]{1,20}", value)} if isinstance(data, dict) else {}


def kept_swap(record):
    """The swap of the run RECORD's own - an earlier `limits --swap`, else its start's --swap - or None: as much as
    its memory limit (the rule a new --memory keeps then)."""
    value = limits_live(record).get("swap") if record.get("directory") else None
    value = value if value is not None else record.get("swap")
    return str(value).lower() if isinstance(value, str) and re.fullmatch(r"none|0|[1-9][0-9]{0,6}[kmgKMG]?", value) \
        else None


def note_limits(record, memory=None, cpus=None, pids=None, swap=None):
    """Keep what was set (best effort: the limits hold either way), written whole and renamed into place."""
    known = {**limits_live(record), **{k: str(v) for k, v in (("memory", memory), ("swap", swap), ("cpus", cpus),
                                                               ("pids", pids)) if v}}
    target = Path(record["directory"]) / LIMITS_LIVE
    try:
        temporary = target.with_name(f".{LIMITS_LIVE}.{os.getpid()}")
        temporary.write_text(json.dumps(known))
        os.replace(temporary, target)
    except OSError:
        pass


def set_limits(record, memory=None, cpus=None, pids=None, out=print, finder=sandbox_processes, runner=None,
               cgroup_root=CGROUP_ROOT, swap=None, room=None):
    how = apply_limits(record, memory, cpus, pids, out, finder, runner, cgroup_root, swap=swap, room=room)
    if record.get("directory"):
        note_limits(record, memory, cpus, pids, swap=swap)
    share_cpus(record, cpus, out)
    return how


def share_cpus(record, cpus, out=print):
    """A new CPU limit as a count for the tools of the shells started from now on (cpu_count.write_live: the
    session directory's cpus.sh, read by /opt/toolchains/env.sh); said in one line - a process that runs keeps its
    count. Nothing without --cpus or a session directory."""
    session = record.get("session_dir")
    if not cpus or not isinstance(session, str) or not session:
        return
    counts = module("cpu_count")
    try:
        written = counts.write_live(session, cpus)
    except OSError as exc:
        print(f"sandbox-ai limits: new shells keep the old CPU count: {exc.strerror or exc}", file=sys.stderr)
        return
    if written:
        n = counts.count(cpus)
        out(f"new shells: {f'{n} CPU' + ('s' if n != 1 else '') if n else 'no CPU count'}; running processes keep "
            "their count")


def apply_limits(record, memory=None, cpus=None, pids=None, out=print, finder=sandbox_processes, runner=None,
                 cgroup_root=CGROUP_ROOT, swap=None, room=None):
    if not (memory or cpus or pids or swap):
        raise ValueError("give --memory, --swap, --cpus or --pids")
    # A strict security mode caps the limits at the start; a change during the run keeps to the same cap.
    mode = record.get("mode") if isinstance(record.get("mode"), dict) else {}
    modes = module("modes")
    if mode.get("name") in modes.MODES:
        wider = modes.limit_widening(argparse.Namespace(memory=memory, cpus=cpus, pids=pids, swap=swap), mode["name"])
        if wider:
            error = ValueError("; ".join(f"{given}: {why} (security mode {mode['name']})" for given, why in wider))
            error.laxer = limits_laxer(mode, memory, cpus, pids, swap)  # (the human's choice: offered, never taken)
            raise error
    properties, files = limit_properties(memory, cpus, pids, swap=swap, kept_swap=kept_swap(record))
    if sys.platform == "darwin" and module("agent_sandbox").machine_record(record):
        return machine_set_limits(record, memory, cpus, pids, out=out, runner=runner, swap=swap, room=room)
    group, below = limits_cgroups(record, finder)
    unit = group.rsplit("/", 1)[-1]
    runner = runner or subprocess.run
    directory = cgroup_root / group.lstrip("/")
    leaves = [cgroup_root / path.lstrip("/") for path in below]
    how = None
    if unit.endswith((".scope", ".slice", ".service")) and shutil.which("systemctl"):
        result = runner(["systemctl", "--user", "set-property", "--runtime", unit, *properties],
                        capture_output=True, text=True, timeout=30)
        how = "systemd" if result.returncode == 0 else None
    try:
        if how is None:
            for name, value in files.items():
                if (directory / name).exists():
                    (directory / name).write_text(value)
        # (after the scope's: a leaf below it with limits of its own - crun's - gets the new ones too; cgroup v2
        # takes a child's above its parent's, so the order never refuses a raise)
        below_written = write_below(leaves, files)
    except OSError as exc:
        where = directory if how is None else next((leaf for leaf in leaves if str(exc.filename or "").startswith(
            str(leaf))), leaves[0] if leaves else directory)
        error = ValueError(f"could not change the limits in {where}: {exc.strerror} (the cgroup is not delegated "
                           "to your user)")
        # (root writes them: asked on a terminal and run with sudo there; the block for the app and the web UI -
        # dead-end round R10: "is the cgroup delegated to you? a systemd user session does that" ended it)
        error.fixes = [cgroup_root_fix(record, [directory, *leaves], files)] \
            if exc.errno in (errno.EACCES, errno.EPERM) else []
        raise error from None
    also = f"; {len(below_written)} files below it" if below_written else ""
    if how == "systemd":
        out(f"limits of {record.get('run')}: {' '.join(properties)} (systemd unit {unit}{also}, until it ends)")
        return "systemd"
    out(f"limits of {record.get('run')}: {', '.join(f'{k}={v}' for k, v in files.items())} (cgroup {directory}{also})")
    return "cgroup"


def limits_laxer(mode, memory=None, cpus=None, pids=None, swap=None):
    """The strictest security mode laxer than the run's MODE ({"name", "floor"}: run.json's) - never below its floor -
    whose caps take the limits given, or None."""
    modes = module("modes")
    floor = mode.get("floor") if isinstance(mode.get("floor"), dict) else {}
    lowest = floor.get("mode") if floor.get("mode") in modes.NAMES else modes.NAMES[0]
    given = argparse.Namespace(memory=memory, cpus=cpus, pids=pids, swap=swap)
    for candidate in reversed(modes.NAMES[modes.rank(lowest):modes.rank(mode["name"])]):
        if not modes.limit_widening(given, candidate):
            return candidate
    return None


def cgroup_root_fix(record, directory, files):
    """The fix that writes the limits FILES ({name: value}) into the cgroup DIRECTORY of the run RECORD as root - for a
    cgroup that is not delegated to your user: one `sudo sh -c` line (its values are numbers or "max", its path the
    run's cgroup), asked about on a terminal (fixes.with_root) and run there, where sudo asks for the password.
    DIRECTORY may be a list: the scope and the cgroups below it down to the sandbox's leaf (limits_cgroups), each
    written where it has the file."""
    fixes = module("fixes")
    import shlex
    directories = directory if isinstance(directory, list) else [directory]
    script = " && ".join(
        (f"printf %s {shlex.quote(str(value))} > {shlex.quote(str(Path(where) / name))}" if index == 0 else
         f"{{ [ ! -e {shlex.quote(str(Path(where) / name))} ] || printf %s {shlex.quote(str(value))} > "
         f"{shlex.quote(str(Path(where) / name))}; }}")
        for index, where in enumerate(directories) for name, value in files.items())
    return fixes.fix("host", "cgroup-limits", f"the cgroup of {record.get('run')} is not delegated to your user",
                     "write the limits into it as root", [["sudo", "sh", "-c", script]], duration="seconds",
                     manual=fixes.ROOT_WHY)


def limits_start(record):
    """(key, data, sessions) of the kept start the run RECORD belongs to - its saved options are what its next start,
    restart and resume use -, or (None, why, None) without one: a task without a kept start, an MCP server's sandbox,
    a --no-keep start (never started again)."""
    starts, run = module("starts"), record.get("run")
    try:  # (by its run id only: a start that does not run has none, and is never this run)
        entry = starts.find(run) if isinstance(run, str) and run else None
    except ValueError:
        entry = None
    if entry is not None and entry.get("run") != run:
        entry = None
    if not entry or not entry.get("directory") or entry.get("kind") == "mcp":
        return None, "it is no kept start (a task or an MCP server's sandbox): its limits hold until it ends", None
    sessions = starts.module("sessions")
    try:
        data = sessions.load(entry["id"])
    except (OSError, ValueError):
        return None, "its kept start could not be read", None
    if not sessions.keeps_home(data):
        return None, "it was started with --no-keep: nothing starts it again", None
    return entry["id"], data, sessions


def kept_limits(found):
    """{"memory": "12g", "swap", "cpus", "pids"}: the limits among the saved options of the kept start FOUND
    (limits_start's), the ones its next start uses; {} without one."""
    key, data, sessions = found
    if key is None:
        return {}
    l = sessions.launcher()
    kept = {}
    for _action, option, value, _tokens in sessions.option_groups(l.canonical_options(list(data.get("options") or [])),
                                                                   l.option_actions()):
        if option in tuple(f"--{limit}" for limit in LIMIT_KEYS) and isinstance(value, str):
            kept[option[2:]] = value
    return kept


def keep_limits(found, values, out=print):
    """VALUES ({"memory": "12g", ...}, None: not given) into the saved options of the kept start FOUND (limits_start's)
    as resume NAME --memory 12g keeps them: each replaces the one saved (none: no limit at its later starts too).
    ValueError: not kept (the options do not go together, the session could not be read)."""
    key, _data, sessions = found
    given = [word for limit in LIMIT_KEYS if values.get(limit) is not None
             for word in (f"--{limit}", str(values[limit]))]
    with sessions.session_lock(key):
        data = sessions.load(key)
        options, _ = sessions.changed_options({**data, "name": sessions.display(key, data)}, given)
        sessions.save(key, {**data, "options": options})
    out(f"kept for its later starts: {' '.join(given)}")


def kept_mark(key, saved, limits):
    """What --show says of the limit KEY beside its value (LIMITS: current_limits'): "kept" when SAVED, the value
    its later starts use, is the one it has now, else "later starts: SAVED"."""
    live = limits.get(key)
    try:
        if saved == "none":
            same = live is None
        elif key in ("memory", "swap"):
            same = isinstance(live, int) and int(bytes_of(saved)) == live
        elif key == "cpus":
            same = live is not None and abs(float(saved) - float(live)) < 0.001
        else:
            same = live is not None and int(saved) == int(live)
    except (ValueError, TypeError, OverflowError):
        same = False
    return "kept" if same else f"later starts: {saved}"


def limits_show(record, as_json=False, out=print):
    """`limits RUN --show [--json]`: what it runs with now, and which of it its later starts keep (its kept start's
    saved options). JSON: current_limits' with "keep" (it has a kept start: --keep can keep them) and "kept"."""
    limits = current_limits(record)
    found = limits_start(record)
    kept = kept_limits(found)
    if as_json:
        out(json.dumps({**limits, "keep": found[0] is not None, "kept": kept}))
        return 0
    t = module("textout")  # (one field a line, the keys aligned - before: one line "memory 8g, swap none, ...")
    t.section(f"limits of {shown(str(record.get('run')))}", out)
    t.pairs([(label, (t.style(value, "muted") if value == "none" else value)
              + (f" ({kept_mark(label, kept[label], limits)})" if label in kept else ""))
             for label, value in limits_fields(limits)], out)
    return 0


def limits_set(record, args, out=print, read=None, terminal=None, run_command=None, running=None):
    """`sandbox-ai limits RUN --memory ... [--keep]`: limits_change, and with --keep the values in the saved options
    of its kept start too (keep_limits) - checked first: a run without one says so and changes nothing. The exit
    status."""
    values = {"memory": args.memory, "cpus": args.cpus, "pids": args.pids, "swap": args.swap}
    found = limits_start(record) if getattr(args, "keep", False) else None
    if found is not None and found[0] is None:
        print(f"sandbox-ai limits: --keep: nothing to keep them in: {found[1]}", file=sys.stderr)
        return 1
    status = limits_change(record, values, out, read, terminal, run_command, running)
    if status != 0 or found is None:
        return status
    try:
        keep_limits(found, values, out)
    except (ValueError, OSError) as exc:
        print(f"sandbox-ai limits: set until it ends, not kept for its later starts: {exc}", file=sys.stderr)
        return 1
    return 0


def limits_change(record, values, out=print, read=None, terminal=None, run_command=None, running=None):
    """`sandbox-ai limits RUN --memory ...` with what stands in its way offered and done right here (dead-end round
    R10): a security mode whose cap the limits pass - its laxer mode, through `sandbox-ai mode RUN MODE` (which asks
    its own question), then the limits again; a cgroup not delegated to your user - written as root (sudo asks for
    the password); on a Mac a podman machine smaller than the limits - enlarged after a yes that names every sandbox
    its stop ends (No first, never by --fix), the start resumed and its limits set again. Without a terminal each
    refusal says its commands as fixes.refusal's block (the app and the web UI run it). RUNNING: net.running (tests).
    VALUES ({"memory", "cpus", "pids", "swap"}): what is set - a memory asked for is put in. The exit status."""
    net, fixes = module("net"), module("fixes")
    asked = fixes.on_terminal() if terminal is None else terminal
    room, name = [], str(record.get("start") or record.get("run") or "")
    given = [word for key in ("memory", "swap", "cpus", "pids") if values[key] is not None
             for word in (f"--{key}", str(values[key]))]
    try:
        try:
            set_limits(record, values["memory"], values["cpus"], values["pids"], out=out, swap=values["swap"],
                       room=room)
        except ValueError as exc:
            memory = memory_asked(exc, read, asked)
            if memory is None:
                raise
            values["memory"] = memory
            given = ["--memory", memory, *given]
            set_limits(record, values["memory"], values["cpus"], values["pids"], out=out, swap=values["swap"],
                       room=room)
        failed = None
    except ValueError as exc:
        found = [item for item in getattr(exc, "fixes", None) or [] if item.get("id") == "engine:machine-size"]
        if not found:
            return limits_refused(record, exc, given, out, asked, read, run_command)
        room, failed = found, exc
    if not room:
        return 0
    item, what = room[0], str(failed).split(": this sandbox asks")[0] if failed else ""
    l = module("agent_sandbox")
    block = l.machine_room_block(item, "start the sandbox again")
    if item.get("verdict") != "offered" or not asked or not fixes.choice_asked(
            f"{item['missing']}: {item['title']} ({item['security']})", read, True):
        print(f"sandbox-ai limits: {what}\n{block}" if failed else f"sandbox-ai limits: warning: {block}",
              file=sys.stderr)
        return 1 if failed else 0
    for command in item["commands"]:
        status = (run_command or fixes.run_one)(command, True)[0]
        if status != 0:
            print(f"sandbox-ai limits: {fixes.command_text(command)} ended with status {status}", file=sys.stderr)
            return 1
    if not name or not fixes.resume_offered(name, "stopped", "set its limits", read=read, terminal=True,
                                            run_command=run_command):
        return 1 if failed else 0
    again = net.appearing(name, net.RESUME_SECONDS, running)
    if again is None:
        print(f"sandbox-ai limits: {shown(name)} does not run again yet: set its limits once it runs",
              file=sys.stderr)
        return 1
    set_limits(again, values["memory"], values["cpus"], values["pids"], out=out, swap=values["swap"])
    return 0


def memory_asked(error, read=None, terminal=False):
    """The memory limit a --swap ERROR needs (a sandbox in podman machine without one: error.memory_needed), asked
    on a terminal - the size is the human's to say - and checked as --memory is at a start: the size, or None
    without a terminal, for another refusal or nothing typed. Before, "give --memory too" ended it: the command to
    type again (dead-end round R19)."""
    if not getattr(error, "memory_needed", False) or not terminal:
        return None
    fixes = module("fixes")
    for _ in range(3):
        said = fixes.answer(f"{error}\nthe memory limit to set with it (e.g. 8g; empty: none, nothing changed): ",
                            read) or ""
        if not said:
            return None
        try:
            module("agent_sandbox").resource_limits(argparse.Namespace(memory=said, cpus="none", pids="none",
                                                                       swap=None))
        except ValueError as exc:
            print(f"sandbox-ai limits: {exc}", file=sys.stderr)
            continue
        if said != "none":
            return said
    return None


def limits_refused(record, error, given, out, asked, read=None, run_command=None):
    """limits_set's refusal ERROR of the limits GIVEN (their words): a laxer mode (error.laxer) or root's write
    (error.fixes) offered on a terminal and the limits set after it, else said with the commands as the block. The
    exit status; ValueError for any other refusal (said by the caller)."""
    fixes, net = module("fixes"), module("net")
    name = str(record.get("start") or record.get("run") or "")
    laxer = getattr(error, "laxer", None)
    if laxer and name:
        command = ["sandbox-ai", "mode", name, laxer]
        # (`mode` asks its own question for a laxer mode: never --fix's yes; the limits follow in its mode)
        if asked and fixes.next_offered(f"make the security mode of {shown(name)} {laxer} (laxer)", command,
                                        read, True, run_command) == 0:
            memory, cpus, pids, swap = limit_args(given)
            set_limits(net.choose(net.running(), name, command="limits"), memory, cpus, pids, out=out, swap=swap)
            return 0
        item = fixes.fix("mode", name, str(error), f"make its security mode {laxer}", [command])
        print(f"sandbox-ai limits: {fixes.refusal(error, [item], flag=None, again='run it again')}", file=sys.stderr)
        return 1
    items = getattr(error, "fixes", None) or []
    if not items:
        raise error
    try:
        fixes.resolve(str(error), items, terminal=asked, read=read, about="these limits", again="run it again",
                      flag=None, **({"run_command": run_command} if run_command else {}))
    except ValueError as exc:
        print(f"sandbox-ai limits: {exc}", file=sys.stderr)
        return 1
    out(f"limits of {record.get('run')}: {' '.join(given)} (written as root)")
    if record.get("directory"):
        note_limits(record, *limit_args(given))
    share_cpus(record, limit_args(given)[1], out)
    return 0


def restart_limits(record, words, read=None, terminal=None, run_command=None):
    """WORDS (["--tmp-size", "6g"]): a limit a running sandbox keeps until its restart - the size of its /tmp and
    /var/tmp tmpfs is set when they are mounted -, never ignored: checked as at a start, then its restart with it
    (`resume NAME --restart --tmp-size SIZE`, kept for its later starts) offered on a terminal, else said in one line
    with that command as the block the app and the web UI run. The exit status (1: not restarted)."""
    fixes = module("fixes")
    option, value = words
    if not re.fullmatch(r"[1-9][0-9]{0,6}[kmgKMG]?", str(value)):
        print(f"sandbox-ai limits: {option} expects a size such as 6g or 512m: {shown(str(value))}", file=sys.stderr)
        return 1
    found = limits_start(record)
    if found[0] is None:
        print(f"sandbox-ai limits: {option} {value}: a running sandbox keeps its /tmp size until it ends ("
              f"{found[1].split(':')[0]}): start it anew with {option} {value}", file=sys.stderr)
        return 1
    name = found[2].display(found[0], found[1])
    command = ["sandbox-ai", "resume", name, "--restart", option, str(value)]
    what = f"{option} {value}: a running sandbox keeps its /tmp size until its restart"
    asked = fixes.on_terminal() if terminal is None else terminal
    if asked:
        status = fixes.next_offered(f"restart {shown(name)} with {option} {value}", command, read, True, run_command)
        if status is not None:
            return status
    item = fixes.fix("restart", name, what, f"restart it with {option} {value}", [command])
    print(f"sandbox-ai limits: {fixes.refusal(what, [item], flag=None, again='run it', asked=asked)}", file=sys.stderr)
    return 1


def limit_args(given):
    """(memory, cpus, pids, swap) of GIVEN, the words --memory 8g --cpus 2 ... of limits_set."""
    found = dict(zip(given[::2], given[1::2]))
    return found.get("--memory"), found.get("--cpus"), found.get("--pids"), found.get("--swap")


def machine_inspect(record, runner=None):
    """macOS: `podman inspect`'s HostConfig of the run's container, or ValueError."""
    l = module("agent_sandbox")
    container = l.run_container(record)
    command = ["podman", *(["--remote", "--url", record["podman_url"]] if record.get("podman_url") else []),
               "inspect", "--format", "json", container]
    try:
        result = (runner or subprocess.run)(command, capture_output=True, text=True, timeout=60)
        data = json.loads(result.stdout or "null") if result.returncode == 0 else None
        host = data[0]["HostConfig"]
        if not isinstance(host, dict):
            raise TypeError
        return host
    except (OSError, subprocess.SubprocessError, ValueError, LookupError, TypeError, RecursionError):
        raise ValueError(f"the sandbox's container {container} was not found (has it ended?)") from None


# What "none" is for `podman update` in podman machine's VM: it refuses --memory -1 ("invalid size") and leaves the
# swap limit as it was for --memory-swap -1 (Podman 6.1, live on the Mac 2026-12-28) - so a limit of an EiB, which
# nothing reaches; one from MACHINE_NO_LIMIT_FROM on is read back as none.
MACHINE_NO_LIMIT = 1 << 60
MACHINE_NO_LIMIT_FROM = 1 << 59


def machine_swap(host):
    """The swap alone of a container's HostConfig HOST: MemorySwap (memory and swap together) less Memory; None for
    no swap limit (-1, MACHINE_NO_LIMIT, or no memory limit); MemorySwap 0 (not set): Podman's default, as much as
    the memory."""
    memory, total = host.get("Memory"), host.get("MemorySwap", 0)  # (no MemorySwap: not set, as 0)
    if not isinstance(memory, int) or isinstance(memory, bool) or not 0 < memory < MACHINE_NO_LIMIT_FROM or \
            not isinstance(total, int) or isinstance(total, bool) or total < 0:
        return None
    swap = memory if total == 0 else max(0, total - memory)
    return None if swap >= MACHINE_NO_LIMIT_FROM else swap


def machine_set_limits(record, memory=None, cpus=None, pids=None, out=print, runner=None, swap=None, room=None):
    """macOS: the limits of the run's container in podman machine's VM, through `podman update` (its cgroups are the
    VM's, not this host's). NONE: no limit (-1; --cpus 0). Its swap keeps the start's rule: Podman's --memory-swap is
    memory and swap together, the swap alone is --swap, else the run's own (kept_swap), else as much as the memory."""
    l = module("agent_sandbox")
    values = l.resource_limits(argparse.Namespace(memory=memory or "none", cpus=cpus or "none", pids=pids or "none",
                                                  swap=swap))
    args = []
    if memory or swap:
        if memory == "none":
            if swap not in (None, "none"):
                raise ValueError(f"--swap {swap} needs a memory limit (Podman's swap limit counts memory and swap "
                                 "together): give --memory too")
            args += ["--memory", str(MACHINE_NO_LIMIT), "--memory-swap", str(2 * MACHINE_NO_LIMIT)]
        else:
            if memory:
                size = int(bytes_of(values["memory"]))
            else:
                size = machine_inspect(record, runner).get("Memory")
                if not isinstance(size, int) or isinstance(size, bool) or not 0 < size < MACHINE_NO_LIMIT_FROM:
                    error = ValueError(f"--swap {swap} needs a memory limit (Podman's swap limit counts memory and "
                                       "swap together), and the sandbox has none: give --memory too")
                    error.memory_needed = True  # (limits_set asks for one on a terminal: memory_asked)
                    raise error
            alone = swap if swap is not None else kept_swap(record)
            alone = values.get("swap", alone) if swap is not None else alone
            alone = MACHINE_NO_LIMIT if alone == "none" else size if alone is None else int(bytes_of(alone))
            args += [*(["--memory", str(size)] if memory else []), "--memory-swap", str(size + alone)]
    if cpus:
        # (none: all the CPUs of the VM - podman update keeps the limit for --cpus 0 and --cpu-quota -1)
        args += ["--cpus", str(l.engine_cpus(argparse.Namespace(podman_url=record.get("podman_url"))))
                 if cpus == "none" else str(values.get("cpus", cpus))]
    if pids:
        args += ["--pids-limit", "-1" if pids == "none" else str(values.get("pids", pids))]
    # More memory than podman machine's VM has: its limit does not hold - said, with the VM's enlargement to run.
    short = l.machine_room(memory=int(bytes_of(values["memory"]))) \
        if memory and memory != "none" and not record.get("podman_url") else None
    container = l.run_container(record)
    command = ["podman", *(["--remote", "--url", record["podman_url"]] if record.get("podman_url") else []),
               "update", *args, container]
    try:
        result = (runner or subprocess.run)(command, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"podman update did not run: {exc}") from None
    if result.returncode != 0:
        why = (result.stderr or "").strip().splitlines()[-1:] or [f"status {result.returncode}"]
        raise ValueError(f"podman update refused the limits of {container}: {l.printable(why[0][:300])}")
    out(f"limits of {record.get('run')}: {' '.join(args)} (podman update {container}, in podman machine)")
    if short is not None and room is not None:
        room.append(short)  # (the caller offers the enlargement: limits_set)
    elif short is not None:
        print("sandbox-ai limits: warning: " + l.machine_room_block(short, "start the sandbox again"), file=sys.stderr)
    return "podman"


def machine_swap_used(record, runner=None):
    """macOS: the swap the run's container uses now (its memory.swap.current, read in it), or None."""
    l = module("agent_sandbox")
    command = ["podman", *(["--remote", "--url", record["podman_url"]] if record.get("podman_url") else []),
               "exec", l.run_container(record), "cat", "/sys/fs/cgroup/memory.swap.current"]
    try:
        result = (runner or subprocess.run)(command, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (result.stdout or "").strip()
    return int(text) if result.returncode == 0 and text.isdigit() else None


def machine_current_limits(record, runner=None):
    """macOS: the limits of the run's container as `podman inspect` reports them (None: no limit)."""
    host = machine_inspect(record, runner)

    def positive(value):
        return value if isinstance(value, int) and not isinstance(value, bool) and 0 < value < MACHINE_NO_LIMIT_FROM \
            else None
    nano, quota, period = positive(host.get("NanoCpus")), positive(host.get("CpuQuota")), positive(host.get("CpuPeriod"))
    cpus = nano / 1e9 if nano else (quota / period if quota and period else None)
    return {"memory": positive(host.get("Memory")), "memory_high": None,
            "cpus": round(cpus, 3) if cpus is not None else None, "pids": positive(host.get("PidsLimit")),
            "swap": machine_swap(host), "swap_used": machine_swap_used(record, runner)}


def limits_cgroup(record, finder=sandbox_processes):
    """The cgroup path ("/user.slice/...") the run's limits are on (sandbox_processes "limits"), or ValueError."""
    return limits_cgroups(record, finder)[0]


def limits_cgroups(record, finder=sandbox_processes):
    """(the cgroup path the run's limits are on - sandbox_processes "limits" -, [the cgroups below it down to the
    sandbox's own leaf]) or ValueError. crun (Podman with systemd) puts the container's processes into a cgroup below
    its scope, .../libpod-<id>.scope/container, and the start's --memory, --cpus and --pids-limit on that leaf too:
    a change of the scope alone left the leaf's - what binds and what the agent sees - as they were (user 2026-12-31:
    32g set, 8g in the statistics and inside; crun 1.30, live in podman machine). Only the path to the sandbox's
    oldest process: never a cgroup the agent made below it for containers of its own."""
    found = finder(record) or {}
    group = found.get("limits") or found.get("cgroup")
    if not group:
        raise ValueError("the sandbox's cgroup was not found (has it ended?)")
    leaf, below = str(found.get("leaf") or group), []
    if leaf.startswith(group.rstrip("/") + "/"):
        parts = leaf[len(group.rstrip("/")) + 1:].split("/")
        below = [group.rstrip("/") + "/" + "/".join(parts[:index + 1]) for index in range(len(parts))]
    return group, below


def write_below(directories, files):
    """FILES ({name: value}) into each cgroup of DIRECTORIES (limits_cgroups' below, as paths) that has a limit of
    its own in that file: there it would bind as it was. One without (max) is left so: the limit above binds it. The
    paths written; OSError as a write raises it."""
    written = []
    for directory in directories:
        for name, value in files.items():
            path = Path(directory) / name
            try:
                now = path.read_text().strip()
            except OSError:
                continue  # (that controller is not enabled there)
            if not now.startswith("max"):
                path.write_text(value)
                written.append(str(path))
    return written


def cgroup_value(directory, name, cgroup_root=CGROUP_ROOT):
    """The smallest value of the cgroup file NAME on the path from DIRECTORY up to CGROUP_ROOT (what binds: a limit
    on a parent holds the run's cgroup too), as a number (cpu.max: CPUs), or None for no limit anywhere."""
    found = None
    directory, root = Path(directory), Path(cgroup_root)
    while directory == root or root in directory.parents:
        text = (read(directory / name, 256) or b"").decode("ascii", "replace").split()
        value = None
        if name == "cpu.max":
            if len(text) == 2 and text[0].isdigit() and text[1].isdigit() and int(text[1]):
                value = int(text[0]) / int(text[1])
        elif text and text[0].isdigit():
            value = int(text[0])
        if value is not None and (found is None or value < found):
            found = value
        if directory == root:
            break
        directory = directory.parent
    return found


def current_limits(record, finder=sandbox_processes, cgroup_root=CGROUP_ROOT):
    """{"memory": bytes, "memory_high": bytes, "cpus": float, "pids": int} the run has now (None: no limit), read
    from the sandbox's own cgroup (its leaf below the one `limits` writes, where crun makes one) up: the smallest on
    the way binds; nothing is changed. macOS: from podman inspect."""
    if sys.platform == "darwin" and module("agent_sandbox").machine_record(record):
        return machine_current_limits(record)
    group, below = limits_cgroups(record, finder)
    directory = Path(cgroup_root) / group.lstrip("/")
    if not directory.is_dir():
        raise ValueError(f"the sandbox's cgroup {directory} was not found (has it ended?)")
    # From the sandbox's own leaf up (crun's .../libpod-<id>.scope/container has limits of its own): what binds its
    # processes - as the memory watch and the monitor read it -, never the scope's alone (32g shown, 8g binding).
    leaf = Path(cgroup_root) / below[-1].lstrip("/") if below else directory
    directory = leaf if leaf.is_dir() else directory
    cpus = cgroup_value(directory, "cpu.max", cgroup_root)
    used = (read(directory / "memory.swap.current", 64) or b"").decode("ascii", "replace").strip()
    return {"memory": cgroup_value(directory, "memory.max", cgroup_root),
            "memory_high": cgroup_value(directory, "memory.high", cgroup_root),
            "cpus": round(cpus, 3) if cpus is not None else None,
            "pids": cgroup_value(directory, "pids.max", cgroup_root),
            # the swap alone (memory.swap.max; 0: none allowed) and what it holds now (memory.swap.current)
            "swap": cgroup_value(directory, "memory.swap.max", cgroup_root),
            "swap_used": int(used) if used.isdigit() else None}


def size_shown(value):
    """8g, 7.4g, 512m: bytes as --memory takes them (one decimal at most)."""
    for unit, letter in ((1 << 40, "t"), (1 << 30, "g"), (1 << 20, "m"), (1 << 10, "k")):
        if value >= unit:
            return f"{value / unit:.1f}".removesuffix(".0") + letter
    return str(value)


def limits_line(limits):
    """memory 8g, swap 8g (12m used), memory.high 7.4g, cpus 4, pids 4096 (none: no limit)."""
    return ", ".join(f"{label} {value}" for label, value in limits_fields(limits))


def limits_fields(limits):
    """[(label, value)] of LIMITS: ("memory", "8g"), ("swap", "8g (12m used)") ... ("none": no limit)."""
    def number(value):
        return f"{value:g}" if isinstance(value, float) else str(value)

    def swap_shown(value):
        used = limits.get("swap_used")
        return "0 (none allowed)" if value == 0 else size_shown(value) + (
            f" ({size_shown(used) if used else '0'} used)" if isinstance(used, int) else "")
    rows = [("memory", limits["memory"], size_shown)]
    if "swap" in limits:
        rows.append(("swap", limits["swap"], swap_shown))
    rows += [("memory.high", limits["memory_high"], size_shown), ("cpus", limits["cpus"], number),
             ("pids", limits["pids"], number)]
    return [(label, "none" if value is None else shown_as(value)) for label, value, shown_as in rows]


# --- command line -------------------------------------------------------------------------------------------


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def main(argv, out=print, prog="devices", launcher=None):
    net = module("net")
    if prog == "limits":
        parser = argparse.ArgumentParser(prog="sandbox-ai limits", description="Change a running sandbox's limits.")
        parser.add_argument("run", nargs="?")
        parser.add_argument("-me", "--memory", metavar="SIZE", help="e.g. 8g, 512m; none: no limit")
        parser.add_argument("-sp", "--swap", metavar="SIZE",
                            help="the swap beside the memory, e.g. 2g; 0: no swap; none: no limit (without it a "
                                 "new --memory brings as much swap, unless the run has a swap of its own)")
        parser.add_argument("-cu", "--cpus", metavar="N", help="e.g. 2 or 1.5; none: no limit")
        parser.add_argument("-pi", "--pids", metavar="N", help="processes and threads; none: no limit")
        parser.add_argument("-ts", "--tmp-size", metavar="SIZE",
                            help="the size of /tmp and /var/tmp: a running sandbox keeps it, its restart takes it "
                                 "(resume NAME --restart --tmp-size SIZE, offered)")
        parser.add_argument("--keep", action="store_true",
                            help="also for its later starts: its next start, restart and resume use them (the saved "
                                 "options of its kept start, as resume NAME --memory SIZE keeps them)")
        parser.add_argument("--show", action="store_true", help="show the limits the sandbox runs with now (and which "
                                                                "of them its later starts keep)")
        parser.add_argument("--json", action="store_true", help="with --show: as JSON")
    else:
        parser = argparse.ArgumentParser(prog="sandbox-ai devices", description=__doc__.split("\n\n")[0],
                                         formatter_class=help_style,
                                         epilog="\n\n".join(__doc__.split("\n\n")[1:3]))
        commands = parser.add_subparsers(dest="command", required=True)
        lister = commands.add_parser("list", help="the run's devices: identity, rule, state")
        lister.add_argument("run", nargs="?")
        lister.add_argument("--json", action="store_true", help="as JSON")
        scanner = commands.add_parser("scan", help="the devices of this machine a sandbox could be given (read-only)")
        scanner.add_argument("--json", action="store_true", help="as JSON")
        for name, text in (("add", "hand a host device to the running sandbox (as --device)"),
                           ("remove", "take a device away again")):
            command = commands.add_parser(name, help=text)
            command.add_argument("args", nargs="+", metavar="[RUN] DEVICE")
            if name == "add":
                command.add_argument("--json", action="store_true",
                                     help="the result as one JSON object on standard output, with what fixes a node "
                                          "your user cannot open, or the refusal (for programs)")
    args = parser.parse_args(argv)
    if prog == "limits" and args.show and (args.memory or args.cpus or args.pids or args.swap or args.tmp_size):
        parser.error("--show changes nothing: give it without --memory, --swap, --cpus, --pids and --tmp-size")
    if prog == "limits" and args.json and not args.show:
        parser.error("--json goes with --show")
    if prog == "limits" and args.keep and not (args.memory or args.cpus or args.pids or args.swap or args.tmp_size):
        parser.error("--keep goes with --memory, --swap, --cpus, --pids or --tmp-size")
    try:
        if prog == "limits":
            record = net.choose(net.running(), args.run, command="limits")
            if args.show:
                return limits_show(record, args.json, out)
            if args.tmp_size is None:
                return limits_set(record, args, out=out)
            status = limits_set(record, args, out=out) if args.memory or args.cpus or args.pids or args.swap else 0
            return status or restart_limits(record, ["--tmp-size", args.tmp_size])
        if args.command == "scan":
            found = scan(launcher=launcher)
            out(json.dumps(found, indent=2) if args.json else "\n".join(scan_lines(found)))
            return 0
        if args.command == "list":
            runs = net.running()
            if args.json and not args.run and not runs:
                out("[]")  # nothing runs: nothing to list (as net list --json), for the front ends to read
                return 0
            record = net.choose(runs, args.run, command="devices list")
            entries = listing(record)
            out(json.dumps(entries, indent=2) if args.json else "\n".join(list_lines(record, entries)))
            return 0
        if len(args.args) > 2:
            raise ValueError("give [RUN] DEVICE")
        run, value = args.args if len(args.args) == 2 else (None, args.args[0])
        record = net.choose(net.running(), run, command=f"devices {args.command}")
        if args.command == "add" and args.json:
            # (what it says goes to the error output; the root fixes of a node your user cannot open as the plan's
            # items, which the app runs in a terminal on that host - audit G1 C3)
            fixes = []
            add(record, value, out=lambda text: print(text, file=sys.stderr), launcher=launcher, fixes=fixes)
            plan = (launcher or module("agent_sandbox")).FIXES.plan_json(fixes, "medium", "all")["fixes"]
            out(json.dumps({"ok": True, "device": value, "fixes": plan}))
            return 0
        if args.command == "add":
            fixes_ = (launcher or module("agent_sandbox")).FIXES
            # On a terminal the udev rule of a node your user cannot open is asked about once and its sudo lines run
            # right here (fixes.with_root), not said as lines to copy (dead-end round R03)
            offered = [] if fixes_.on_terminal() else None
            add(record, value, out=out, launcher=launcher, **({} if offered is None else {
                "fixes": offered, "ask": fixes_.choice_asked}))  # (a rule's question asked here too: R29)
            if offered:
                try:
                    fixes_.resolve(f"{shown(value)} was added, but the agent cannot open it yet",
                                   [{**item, "needed": True} for item in offered], about="this device",
                                   again="replug it")
                except ValueError as exc:  # (declined: added all the same; the lines said once)
                    print(f"sandbox-ai {prog}: {exc}", file=sys.stderr)
            return 0
        remove(record, value, out=out)
        return 0
    except (ValueError, OSError) as exc:
        room = [item for item in getattr(exc, "fixes", None) or [] if item.get("id") == "engine:machine-size"]
        if prog == "limits" and room:
            # (macOS: more CPUs than podman machine's VM has - its enlargement as the block to run, else fewer)
            print(f"sandbox-ai {prog}: {str(exc).split(': this sandbox asks')[0]}\n"
                  + module("agent_sandbox").machine_room_block(room[0], "start the sandbox again"), file=sys.stderr)
            return 1
        print(f"sandbox-ai {prog}: {exc}", file=sys.stderr)
        if prog != "limits" and args.command == "add" and args.json:
            return (launcher or module("agent_sandbox")).live_refused(exc, out=out)
        return 1


if __name__ == "__main__":
    if len(sys.argv) >= 5 and sys.argv[1] == "--internal-helper":
        try:
            sys.exit(helper(sys.argv[2], int(sys.argv[3]), sys.argv[4], [int(p) for p in sys.argv[5:]]))
        except OSError as exc:
            print(exc.strerror or str(exc), file=sys.stderr)
            sys.exit(1)
    if len(sys.argv) == 3 and sys.argv[1] == "--internal-watch":
        directory = Path(sys.argv[2])
        try:
            run = {**json.loads((directory / "run.json").read_text()), "directory": str(directory)}
        except (OSError, ValueError, RecursionError):
            sys.exit(1)
        import threading
        watch_devices(run, threading.Event())
        sys.exit(0)
    if len(sys.argv) >= 2 and sys.argv[1] == "--limits":
        sys.exit(main(sys.argv[2:], prog="limits"))
    sys.exit(main(sys.argv[1:]))
