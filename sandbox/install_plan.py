#!/usr/bin/env python3
"""The plan of `sandbox-ai install`: what a complete installation would download and put on disk, and where there is
room for it (user 2026-12-13: the sizes shown FIRST, then built; a warning when it does not fit, never a refusal).

  IMAGE_SIZES      the images sandbox-ai builds: about what each downloads while it is built and takes in Podman's
                   storage (bytes). Nobody can know these exactly before a build - the base images float on their
                   newest tags - so they are estimates, said as such ("about"); a built image shows its real size.
                   tests/test_install_plan.py keeps the table complete: a new image needs its line here.
  free_space()     the free bytes where each group goes: Podman's image store (podman info: GraphRoot; inside the
                   machine on macOS: podman machine ssh df) for images and MCP servers, the toolchain store for
                   toolchains - and which disk each is on, so two places on one disk are counted together.
  report()         the steps with their sizes, the totals per group, the space and its warnings, as the JSON of
                   `sandbox-ai install --plan --json`; lines() says it as text.

Standard library only (install.py loads it by path)."""
import os
import re
import shutil
import subprocess

MB = 10 ** 6
# NAME: (download, disk): what building the image fetches, and what it takes in the store. Rough (see above).
IMAGE_SIZES = {
    "claude": (450 * MB, 1300 * MB), "codex": (400 * MB, 1200 * MB), "opencode": (400 * MB, 1100 * MB),
    "opencode2": (450 * MB, 1200 * MB), "hermes": (900 * MB, 2600 * MB), "dsh": (400 * MB, 1100 * MB),
    "qwen": (450 * MB, 1300 * MB), "goose": (500 * MB, 1500 * MB), "openhands": (1500 * MB, 4000 * MB),
    "nanobot": (700 * MB, 1800 * MB), "letta": (600 * MB, 1700 * MB), "pi": (350 * MB, 1000 * MB),
    "omp": (400 * MB, 1200 * MB), "vibe": (600 * MB, 1700 * MB),
    "zcode": (1500 * MB, 3500 * MB),  # (the pnpm store, the built workspace and every platform's optional packages: a guess)
    "team": (900 * MB, 2800 * MB), "cairn": (800 * MB, 2200 * MB), "artex": (700 * MB, 1800 * MB),
    "browser": (900 * MB, 2400 * MB), "torbrowser": (500 * MB, 1400 * MB), "vpn": (150 * MB, 450 * MB),
    "tor": (120 * MB, 350 * MB), "ssh": (120 * MB, 330 * MB)}
IMAGE_UNKNOWN = (600 * MB, 1500 * MB)  # an image the table does not know (a variant of yours)
# An MCP server's image: its rootfs archive in the catalog is the download; unpacked it is about this many times that
# (mcp.PULL_FACTOR; tests keep them equal). Without a size in the catalog: this.
MCP_FACTOR = 3
MCP_UNKNOWN = (350 * MB, 1 << 30)  # (mcp.PULL_UNKNOWN: what an image is taken to need when its catalog names no size)
GROUPS = ("images", "mcp", "toolchains", "data")
WHERE_OF = {"images": "podman", "mcp": "podman", "toolchains": "toolchains", "data": "state"}
MACHINE_SECONDS = 60


def image_sizes(name):
    """(download, disk) in bytes of the image NAME not built yet: the table's, always an estimate."""
    return IMAGE_SIZES.get(name, IMAGE_UNKNOWN)


def mcp_sizes(rootfs_size):
    """(download, disk) of an MCP server's image from its rootfs archive's size in the catalog (None: not named)."""
    if isinstance(rootfs_size, int) and not isinstance(rootfs_size, bool) and rootfs_size > 0:
        return rootfs_size, rootfs_size * MCP_FACTOR
    return MCP_UNKNOWN


def size_text(size):
    """SIZE bytes as 1.2 GB (decimal units, as the list's)."""
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        return "-"
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1000 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" or value >= 100 and unit != "GB" else f"{value:.1f} {unit}"
        value /= 1000
    return "-"


def nearest(path):
    """The folder of PATH that exists (itself, else its nearest parent): where its bytes would go."""
    path = os.path.abspath(path)
    while not os.path.exists(path) and os.path.dirname(path) != path:
        path = os.path.dirname(path)
    return path


def local_space(path):
    """{"path", "free", "device"} of a folder on this machine (the store itself may not exist yet), or the same
    without numbers when the system does not say."""
    try:
        where = nearest(path)
        return {"path": str(path), "free": shutil.disk_usage(where).free, "device": os.stat(where).st_dev}
    except OSError:
        return {"path": str(path), "free": None, "device": None}


def podman_storage(run):
    """Podman's image store as it names it (podman info: GraphRoot), or None (no Podman, no answer)."""
    if not shutil.which("podman"):
        return None
    try:
        found = run(["podman", "info", "--format", "{{.Store.GraphRoot}}"], capture_output=True, text=True,
                    timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    lines = (found.stdout or "").strip().splitlines() if found.returncode == 0 else []
    return lines[-1].strip() if lines and lines[-1].strip().startswith("/") else None


def machine_space(store, run):
    """Free bytes of Podman's store inside its machine (macOS: `podman machine ssh df`), or None."""
    try:
        found = run(["podman", "machine", "ssh", "df", "-B1", "--output=avail", store], capture_output=True,
                    text=True, timeout=MACHINE_SECONDS, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    words = (found.stdout or "").split() if found.returncode == 0 else []
    return int(words[-1]) if words and re.fullmatch(r"[0-9]{1,18}", words[-1]) else None


def free_space(run=subprocess.run, toolchain_store=None):
    """{"podman": {"path", "free", "device"}, "toolchains": {...}}: where images and MCP servers go (Podman's store;
    free None when Podman does not say), and where toolchains go. A store that is not on this machine (the Podman
    machine of a Mac) is asked there; its disk is called "machine". TOOLCHAIN_STORE: its folder (tests)."""
    store = podman_storage(run)
    if store is None:
        podman = {"path": None, "free": None, "device": None}
    elif os.path.isdir(store):
        podman = local_space(store)
    else:
        podman = {"path": store, "free": machine_space(store, run), "device": "machine"}
    if toolchain_store is None:
        toolchain_store = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"),
                                       "sandbox-ai", "toolchains")
    return {"podman": podman, "toolchains": local_space(toolchain_store)}


def totals(rows):
    """{group: {"count", "download", "disk", "estimate"}} of the rows (dicts of install.item) about to be installed."""
    found = {}
    for row in rows:
        entry = found.setdefault(row["kind"], {"count": 0, "download": 0, "disk": 0, "estimate": False})
        entry["count"] += 1
        entry["download"] += row.get("download") or 0
        entry["disk"] += row.get("disk") or 0
        entry["estimate"] = entry["estimate"] or bool(row.get("estimate"))
    return found


def fit(space, rows):
    """SPACE with "need" (disk the rows take where it is), "fits" (True, False, None when the free space is not known)
    and "shared" (the other places on the same disk, whose needs are counted with it) for each place."""
    need = {}
    for row in rows:
        need[row.get("where")] = need.get(row.get("where"), 0) + (row.get("disk") or 0)
    result = {}
    for place, entry in space.items():
        mates = [other for other, found in space.items() if found.get("device") is not None
                 and found.get("device") == entry.get("device")] or [place]
        wanted = sum(need.get(other, 0) for other in mates)
        free = entry.get("free")
        result[place] = {**entry, "need": need.get(place, 0), "need_together": wanted,
                         "shared": [other for other in mates if other != place],
                         "fits": None if free is None else free >= wanted}
    return result


PLACE_NAMES = {"podman": "Podman's image store", "toolchains": "the toolchain store"}


def warnings(space):
    found = []
    for place, entry in space.items():
        if entry["fits"] is False:
            together = f" (with {', '.join(PLACE_NAMES.get(p, p) for p in entry['shared'])}, on the same disk)" \
                if entry["shared"] else ""
            found.append(f"{PLACE_NAMES.get(place, place)} ({entry['path']}) has {size_text(entry['free'])} free: "
                         f"about {size_text(entry['need_together'])} does not fit{together} - it goes on all the same, "
                         "and a step that runs out of room fails and is listed at the end (free room, run it again)")
        elif entry["fits"] is None and entry["need"]:
            found.append(f"{PLACE_NAMES.get(place, place)}: the free space is not known"
                         + (" (Podman does not say where its store is)" if place == "podman" else ""))
    return found


def report(rows, steps, skipped, space):
    """The plan as JSON: STEPS [(id, argv)] of the rows (BY id), SKIPPED [(id, why)], SPACE (free_space()). Keys:
    steps (id, group, command, download, disk, where, estimate, license), skipped (id, why), totals per group, total,
    space (with need and fits), warnings."""
    by_id = {row["id"]: row for row in rows}
    chosen = [by_id[name] for name, _ in steps if name in by_id]
    listed = []
    for name, argv in steps:
        row = by_id.get(name, {})
        listed.append({"id": name, "group": row.get("kind"), "title": row.get("title"), "command": ["sandbox-ai", *argv],
                       "download": row.get("download"), "disk": row.get("disk"), "where": row.get("where"),
                       "estimate": bool(row.get("estimate")), **({"license": row["license"]} if row.get("license")
                                                                  else {})})
    fitted = fit(space, chosen)
    return {"steps": listed, "skipped": [{"id": name, "why": why} for name, why in skipped],
            "totals": totals(chosen),
            "total": {"count": len(chosen), "download": sum(r.get("download") or 0 for r in chosen),
                      "disk": sum(r.get("disk") or 0 for r in chosen),
                      "estimate": any(r.get("estimate") for r in chosen)},
            "space": fitted, "warnings": warnings(fitted)}


_textout = None


def textout():
    """textout.py (the tables), loaded once."""
    global _textout
    if _textout is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout_for_install",
                                                      os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                   "textout.py"))
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _textout = loaded
    return _textout


def lines(plan, items=True, skipped=True):
    """The text of a report(): the totals and the space first, the warnings, then each step (ITEMS) and what is left
    out (SKIPPED)."""
    out = []
    total = plan["total"]

    def unknown(steps):  # (no step of them has a size: the package guard's copy, whose download no catalog names)
        return bool(steps) and all(step.get("download") is None and step.get("disk") is None for step in steps)
    if not plan["steps"]:
        out.append("sandbox-ai install: nothing to install")
    else:
        about = "about " if total["estimate"] else ""
        out.append(f"sandbox-ai install: {total['count']} to install (size not known)" if unknown(plan["steps"]) else
                   f"sandbox-ai install: {total['count']} to install: {about}{size_text(total['download'])} to "
                   f"download, {about}{size_text(total['disk'])} on disk")
        groups = []
        for group in GROUPS:
            entry = plan["totals"].get(group)
            if entry:
                about = "about " if entry["estimate"] else ""
                place = PLACE_NAMES.get(WHERE_OF[group])
                sizes = "size not known" if unknown([s for s in plan["steps"] if s.get("group") == group]) else \
                    f"{about}{size_text(entry['download'])} download, {about}{size_text(entry['disk'])} disk"
                groups.append([group, str(entry["count"]), sizes + (f"  ({place})" if place else "")])
        if groups:  # (a table, the counts right-aligned - before: "{group:<11}{count:>3}")
            textout().grid(["GROUP", "COUNT", "SIZE"], groups, right=(1,), out=out.append)
    for place in ("podman", "toolchains"):
        entry = plan["space"].get(place)
        if entry:
            where = textout().home_short(entry["path"]) if entry.get("path") else ""  # (~ for your HOME: review R4)
            out.append(f"  free in {PLACE_NAMES.get(place, place)}: "
                       + (f"{size_text(entry['free'])} ({where})" if entry.get("free") is not None
                          else "not known" + (f" ({where})" if where else "")))
    out += [f"sandbox-ai install: warning: {text}" for text in plan["warnings"]]
    if items and plan["steps"]:
        rows, licensed = [], any(step.get("license") for step in plan["steps"])
        for step in plan["steps"]:
            about = "about " if step["estimate"] else ""
            rows.append([step["id"], about + size_text(step["download"]), about + size_text(step["disk"]),
                         *([f"{step['license'].get('name')} ({step['license'].get('url')})" if step.get("license")
                            else ""] if licensed else [])])
        # (a table, the sizes right-aligned - before: "{id:<28}" that broke under a long id)
        textout().grid(["ID", "DOWNLOAD", "DISK", *(["LICENSE"] if licensed else [])], rows, right=(1, 2),
                       out=out.append)
    for entry in plan["skipped"] if skipped else ():
        out.append(f"  skipped {entry['id']}: {entry['why']}")
    return out
