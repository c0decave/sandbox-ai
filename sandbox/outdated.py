#!/usr/bin/env python3
"""sandbox-ai outdated: what runs here and has an update - MCP servers, toolchains, agent images, the Burp extension.

  sandbox-ai outdated [--json]           what the catalogs offered when they were last read (no network)
  sandbox-ai outdated --refresh [--json] the catalogs read now (each signature checked), then the same
  sandbox-ai outdated --check [--json]   the background run (cron, a systemd timer; the app while it runs; the update
                                         timer of `sandbox-ai update mode`): the catalogs read at most every 6 hours,
                                         then what each mode says - a notice, a question, an update in the window
  sandbox-ai outdated --update [--yes] [--restart] [--json]
                                         take now what can be taken: mcp update, toolchain update, the Burp jar

What counts:
  MCP server      its signed catalog pins a newer image (or rootfs) than your definition runs: sandbox-ai mcp update
  older instance  an instance still runs the image from before its update: sandbox-ai mcp restart NAME
  toolchain       the catalog has a newer version of a line you installed (jdk 17.0.20 -> 17.0.21), or rebuilt
                  the one you have (a recipe changed): sandbox-ai toolchain update
  image           an agent image built from another Containerfile of sandbox-ai than this version's (its base, its
                  pinned tools or its guards changed), or whose extension or base changed: sandbox-ai build AGENT;
                  ARTEX's image built from other files (its patches) than this version's: sandbox-ai build artex
  Burp extension  the jar your Burp loaded is of the image before the server's update: sandbox-ai mcp burp extension

The modes (defaults.json, also in the app's and the web's settings): mcp_update_mode and toolchain_update_mode
  off     nothing is read or said for it unless asked (sandbox-ai outdated, mcp update, toolchain update)
  notify  the default: a desktop notification once per new version, the app's status line, doctor
  ask     the same, and the question "update now?" - on a terminal (outdated --check) and in the app
  auto    the update is taken in the update window (update_window, default 03:00-05:00) when nothing uses it: an MCP
          server once none of its instances runs, a toolchain beside the old version (the old one is removed once no
          sandbox mounts it). Never in the security modes high and paranoid, never unsigned, never a bad signature;
          an image is never rebuilt by itself (it is told while either mode is not off).

Only signed catalogs' pins count as they always do: an entry whose signature does not verify is never offered, one of
an unsigned catalog only for what was added unsigned (with --unsigned, never in high and paranoid).

Standard library only.
"""
import argparse
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
LOADING = threading.RLock()
MODES = ("off", "notify", "ask", "auto")
DEFAULT_MODE = "notify"
KEYS = {"mcp": "mcp_update_mode", "toolchain": "toolchain_update_mode"}  # in defaults.json
READ_EVERY = 6 * 3600              # seconds between two reads of the catalogs by --check
STRICT = ("high", "paranoid")      # the security modes that never update by themselves
KINDS = ("mcp", "mcp-instance", "toolchain", "image", "burp")
CATEGORY = {"mcp": "mcp", "mcp-instance": "mcp", "burp": "mcp", "toolchain": "toolchain", "image": "image"}
KIND_TITLES = {"mcp": "MCP server", "mcp-instance": "older instance", "toolchain": "toolchain", "image": "image",
               "burp": "Burp extension"}


def load_module(name):
    alias = f"sandbox_ai_{name}_for_outdated"
    loaded = sys.modules.get(alias)
    if loaded is None:
        with LOADING:
            loaded = sys.modules.get(alias)
            if loaded is None:
                spec = importlib.util.spec_from_file_location(alias, HERE / f"{name}.py")
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                sys.modules[alias] = loaded
    return loaded


def printable(text, limit=300):
    text = "".join(c if c.isprintable() else "?" for c in str(text))
    return text if len(text) <= limit else text[:limit] + "…"


# -- settings and state -------------------------------------------------------------------------------------------------

def check_mode(value, where):
    if value not in MODES:
        raise ValueError(f"{where} is one of {', '.join(MODES)} (off: nothing by itself; notify, the default: a "
                         "notice; ask: also the question; auto: taken in the update window when nothing uses it)")
    return value


def check_setting(key, value, where):
    """The launcher's check of mcp_update_mode and toolchain_update_mode in defaults.json."""
    if key in KEYS.values():
        check_mode(value, f"{where}: {key}")


def settings():
    """{"mcp", "toolchain" (each a mode), "set": {category: chosen}, "window" (update_window), "security_mode"}."""
    updates = load_module("updates")
    try:
        document = json.loads(updates.defaults_path().read_text())
    except (OSError, ValueError, RecursionError):
        document = {}
    document = document if isinstance(document, dict) else {}
    found = {category: document.get(key) if document.get(key) in MODES else DEFAULT_MODE
             for category, key in KEYS.items()}
    try:
        security = load_module("toolchains").default_mode()
    except Exception:  # noqa: BLE001 - a broken defaults file: the default mode, as a start would refuse it
        security = "medium"
    return {**found, "set": {category: document.get(key) in MODES for category, key in KEYS.items()},
            "window": updates.settings()["window"], "security_mode": security}


def state_path():
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "sandbox-ai" / "outdated.json"


def load_state():
    try:
        document = json.loads(state_path().read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return document if isinstance(document, dict) else {}


def save_state(state):
    path = state_path()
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


def now():
    return load_module("updates").now()


# -- reading the catalogs -----------------------------------------------------------------------------------------------

def mcp_catalogs():
    """The catalogs your MCP servers were added from (their definitions' "catalog"), each once."""
    m = load_module("mcp")
    try:
        own = m.read_config()[1]
    except (OSError, ValueError):
        return []
    return sorted({definition["catalog"] for definition in own.values()
                   if isinstance(definition, dict) and isinstance(definition.get("catalog"), str)
                   and ("image" in definition or "rootfs" in definition)})


def refresh(categories=("mcp", "toolchain"), mcp_fetch=None, toolchain_fetch=None, toolchain_keys=None, clock=None):
    """The catalogs read now - those your MCP servers came from (mcp.catalog_entries keeps what each pins) and the
    toolchain catalog (toolchains.read_catalog keeps what it offers) - each signature checked; [problem] of those that
    could not be read. The time is kept (--check reads again after READ_EVERY)."""
    problems = []
    if "mcp" in categories:
        sources = mcp_catalogs()
        if sources:
            _found, said = load_module("mcp").catalog_entries([(f"c{index}", source)
                                                                for index, source in enumerate(sources)], mcp_fetch)
            problems += [f"MCP catalog: {problem}" for problem in said]
    if "toolchain" in categories and load_module("toolchains").installed():
        try:
            load_module("toolchains").read_catalog(None, toolchain_fetch, toolchain_keys)
        except (OSError, ValueError) as exc:
            problems.append(f"toolchain catalog: {exc}")
    state = load_state()
    state["read"] = int((clock or now)())
    state["read_problems"] = [printable(problem, 500) for problem in problems][:20]
    save_state(state)
    return problems


def read_due(state, at):
    read = state.get("read")
    return not isinstance(read, (int, float)) or isinstance(read, bool) or not 0 <= at - read < READ_EVERY


# -- what is outdated (no network) ------------------------------------------------------------------------------------

def item(kind, name, what, command, key, signed=True, auto=None, **more):
    return {"kind": kind, "category": CATEGORY[kind], "name": name, "what": what, "command": command, "key": key,
            "signed": signed, "auto": auto, **more}


def mcp_items():
    """The MCP servers of yours whose catalog (as last read) pins a newer image, those that still run an older one, and
    Burp's extension jar of an image before the server's."""
    m = load_module("mcp")
    found = []
    try:
        own = m.read_config()[1]
        defined = m.definitions()
    except (OSError, ValueError):
        return found
    for name in sorted(own):
        definition = defined.get(name)
        if not isinstance(definition, dict) or not ("image" in definition or "rootfs" in definition):
            continue
        newer = m.newer_pin(definition)
        if newer:
            pair = newer.get("image") or newer.get("rootfs")
            parts = [f"{key} {m.short_pin(newer[key][0])} -> {m.short_pin(newer[key][1])}"
                     for key in ("image", "rootfs") if key in newer]
            running = m.instances(name)
            found.append(item("mcp", name, "; ".join(parts) + ("" if newer["signed"] else " (UNSIGNED catalog)"),
                              f"sandbox-ai mcp update {name}" + ("" if newer["signed"] else " --unsigned"),
                              f"mcp:{name}:{pair[1]}", signed=newer["signed"], running=running,
                              to=pair[1]))
        older = m.older_instances(name, definition)
        if older:
            found.append(item("mcp-instance", name, ", ".join(i["instance"] for i in older) + " run "
                              + m.short_pin(older[0]["runs"]) + f", the definition names {m.short_pin(older[0]['defined'])}",
                              f"sandbox-ai mcp restart {name}", f"mcp-instance:{name}:{older[0]['defined']}",
                              instances=[i["instance"] for i in older], to=older[0]["defined"]))
        burp = m.burp_module()
        if burp.is_burp(definition) and definition["burp"].get("mode") == "host":
            written, source = burp.written_from(), burp.source_of(definition)
            if written and source and written["image"] != source:
                found.append(item("burp", name, f"the jar written for your Burp is of {m.short_pin(written['image'])}, "
                                  f"the server's image now {m.short_pin(source)}",
                                  f"sandbox-ai mcp burp extension --as {name}", f"burp:{name}:{source}", to=source))
    return found


def toolchain_items(mode=None):
    """The installed lines whose catalog (as last read) has a newer version, or rebuilt the one installed."""
    t = load_module("toolchains")
    try:
        rows = t.update_plan(unsigned=True, mode=mode)
    except (OSError, ValueError):
        return []
    found = []
    for row in rows:
        if row["state"] not in ("newer", "rebuilt"):
            continue
        signed = ((row.get("entry") or {}).get("_signature") or {}).get("state") == "good"
        what = (f"{row['version']} -> {row['to']}" if row["state"] == "newer" else
                f"{row['version']} rebuilt in the catalog") + ("" if signed else " (UNSIGNED catalog)")
        found.append(item("toolchain", row["name"], what,
                          f"sandbox-ai toolchain update {row['line']}" + ("" if signed else " --unsigned"),
                          f"toolchain:{row['name']}:{row['to']}:{(row.get('entry') or {}).get('sha256', '')[:12]}",
                          signed=signed, version=row["version"], to=row["to"], line=row["line"],
                          used_by=row.get("used_by") or []))
    return found


IMAGE_WHY = {"rebuild": "built from another Containerfile of sandbox-ai than this version's (its base, pinned tools or "
                        "guards changed)",
             "base-changed": "its base image was rebuilt since",
             "outdated": "its extension changed since it was built"}


def image_items(run=subprocess.run):
    """The agent images (and variants) a rebuild is advised for (images.images: status rebuild, base-changed, outdated);
    [] without Podman."""
    images = load_module("images")
    try:
        rows = images.images(run=run)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    found = []
    for row in rows:
        if not row.get("present") or row.get("status") not in IMAGE_WHY:
            continue
        target = row["target"]
        command = images.build_command(target) if row.get("variant") else f"sandbox-ai build {target}"
        found.append(item("image", target, IMAGE_WHY[row["status"]], command,
                          f"image:{target}:{row['status']}:{row.get('id', '')}", status=row["status"]))
    return found


def artex_items(run=subprocess.run):
    """ARTEX's image (--artex) when it was built from other files than this version's (its patches): a start with
    --artex refuses it until it is built again. [] when it is current or not built."""
    try:
        artex = load_module("artex")
        stale = artex.image_outdated(run=run)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    if not stale:
        return []
    return [item("image", "artex", "built from other files than this version's (ARTEX's security patches or its "
                 "pinned build changed): --artex refuses it until it is built again", artex.BUILD,
                 f"image:artex:rebuild:{stale}", status="rebuild")]


def podman_there():
    import shutil
    return shutil.which("podman") is not None


def collect(with_images=True, run=subprocess.run, chosen=None, quiet_off=False):
    """{"items": [...], "count", "read" (when the catalogs were read last, or None), "read_problems", "modes",
    "window", "security_mode", "set"}: what is outdated here, from what the catalogs were last read to pin (no network).
    Each item {"kind", "category", "name", "what", "command", "key", "signed", "auto" (True: mode auto takes it in the
    window when nothing uses it; else why not)}. QUIET_OFF (the background run): a category whose mode is off is left
    out; a listing asked for shows everything."""
    chosen = chosen or settings()
    state = load_state()
    items = []
    if chosen["mcp"] != "off" or not quiet_off:
        items += mcp_items()
    if chosen["toolchain"] != "off" or not quiet_off:
        items += toolchain_items(chosen["security_mode"])
    if with_images and podman_there():
        items += image_items(run) + artex_items(run)
    for entry in items:
        if entry["auto"] is None:
            entry["auto"] = auto_verdict(entry, chosen)
    return {"items": items, "count": len(items), "read": state.get("read"),
            "read_problems": state.get("read_problems") or [], "modes": {k: chosen[k] for k in KEYS},
            "set": chosen["set"], "window": chosen["window"], "security_mode": chosen["security_mode"]}


def auto_verdict(entry, chosen):
    """Why mode auto does not take ENTRY by itself (a text), or True: it may (in the window, when nothing uses it)."""
    if entry["kind"] == "image":
        return "an image is never rebuilt by itself: sandbox-ai build"
    if chosen.get(entry["category"]) != "auto":
        return f"{KEYS[entry['category']]} is {chosen.get(entry['category'])}"
    if chosen["security_mode"] in STRICT:
        return f"the security mode {chosen['security_mode']} takes no update by itself"
    if not entry.get("signed"):
        return "its catalog is not signed by a trusted key: only by hand (--unsigned)"
    return True


def summary(items):
    """One line naming ITEMS by kind: "MCP servers radare2, binwalk; toolchain jdk 17.0.21+9"."""
    parts = []
    for kind in KINDS:
        names = [f"{entry['name']} {entry['to']}" if kind == "toolchain" else entry["name"]
                 for entry in items if entry["kind"] == kind]
        if names:
            title = KIND_TITLES[kind] + ("s" if len(names) > 1 and kind != "mcp-instance" else "")
            parts.append(f"{title} {', '.join(names[:6])}" + (" ..." if len(names) > 6 else ""))
    return "; ".join(parts)


# -- taking it ---------------------------------------------------------------------------------------------------------

def apply(items, yes=False, restart=False, ask=None, out=print, mcp_fetch=None, toolchain_fetch=None,
          toolchain_keys=None, mode=None, runs=None):
    """What ITEMS name taken now, each by its own command's function (the catalogs read again there, every signature
    checked again): mcp update (and restart with RESTART, or for an older instance), toolchain update, the Burp jar.
    Images are only named (a build takes long: sandbox-ai build). {"mcp": result, "toolchains": result, "restarted",
    "burp": [paths], "images": [commands], "errors": [text]}."""
    m = load_module("mcp")
    mode = mode or settings()["security_mode"]
    result = {"mcp": None, "toolchains": None, "restarted": [], "burp": [], "images": [], "errors": []}
    servers = [entry["name"] for entry in items if entry["kind"] == "mcp"]
    unsigned = any(not entry["signed"] for entry in items if entry["kind"] in ("mcp", "toolchain"))
    if servers:
        try:
            result["mcp"] = m.update_servers(servers, yes=yes, unsigned=unsigned, mode=mode, out=out, ask=ask,
                                             fetch=mcp_fetch, restart=restart)
        except subprocess.CalledProcessError as exc:
            result["errors"].append(f"MCP servers: pulling an image failed (exit status {exc.returncode}; said above)")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            result["errors"].append(f"MCP servers: {exc}")
    for entry in items:
        if entry["kind"] == "mcp-instance" and entry["name"] not in servers:
            try:
                done = m.restart_instances(entry["name"], out=out, only_older=True)
                result["restarted"] += done["restarted"]
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                result["errors"].append(f"{entry['name']}: {exc}")
        elif entry["kind"] == "burp" and entry["name"] not in servers:
            try:
                written = m.burp_module().extension(m.definitions()[entry["name"]])
                result["burp"].append(written["path"])
                out(f"sandbox-ai outdated: the extension jar for your Burp: {written['path']}: in Burp, Extensions, "
                    "remove the old one and Add this file again")
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                result["errors"].append(f"{entry['name']}: the Burp jar: {exc}")
        elif entry["kind"] == "image":
            result["images"].append(entry["command"])
    lines = sorted({entry["line"] for entry in items if entry["kind"] == "toolchain"})
    if lines:
        try:
            result["toolchains"] = load_module("toolchains").update(
                lines, yes=yes, unsigned=unsigned, out=out, ask=ask, fetch=toolchain_fetch, keys=toolchain_keys,
                mode=mode, runs=runs)
        except (OSError, ValueError) as exc:
            result["errors"].append(f"toolchains: {exc}")
    if result["images"]:
        out("sandbox-ai outdated: a rebuild is yours to start (it takes a while): " + "; ".join(result["images"]))
    return result


# -- the background run (--check) -------------------------------------------------------------------------------------

def announce(title, text):
    return load_module("updates").announce(title, text)


def scheduled(interactive=None, ask=None, out=print, tell=announce, clock=None, run=subprocess.run, mcp_fetch=None,
              toolchain_fetch=None, toolchain_keys=None, runs=None):
    """One background run: the catalogs read when due (READ_EVERY; not for a category whose mode is off), what is new
    told once (a desktop notification and the notify channels' event "update"; the app shows its own), in mode ask on
    a terminal (INTERACTIVE) the question, in mode auto inside the update window what may be taken (auto_verdict) -
    an MCP server only once none of its instances runs. One run at a time. The collect() result with "told",
    "asked", "taken" and "waiting"."""
    clock = clock or now
    chosen = settings()
    wanted = [category for category in KEYS if chosen[category] != "off"]
    if not wanted:
        out("sandbox-ai outdated: mcp_update_mode and toolchain_update_mode are off: nothing read")
        return {**collect(with_images=False, chosen=chosen, quiet_off=True), "told": [], "asked": False, "taken": [],
                "waiting": []}
    with load_module("schedule").Lock(state_path().with_name("outdated.lock")) as lock:
        if not lock.got:
            out("sandbox-ai outdated: another check is under way: nothing done")
            return {**collect(with_images=False, chosen=chosen, quiet_off=True), "told": [], "asked": False,
                    "taken": [], "waiting": []}
        at = clock()
        if read_due(load_state(), at):
            for problem in refresh(wanted, mcp_fetch, toolchain_fetch, toolchain_keys, clock=lambda: at):
                out(f"sandbox-ai outdated: {printable(problem, 500)}")
        found = collect(with_images=podman_there(), run=run, chosen=chosen, quiet_off=True)
        state = load_state()
        told = set(state.get("told") or [])
        new = [entry for entry in found["items"] if entry["key"] not in told and
               chosen.get(entry["category"], "notify") != "off"]
        if new:
            tell(f"sandbox-ai: {len(new)} update{'s' if len(new) > 1 else ''} for what runs here",
                 summary(new) + " (sandbox-ai outdated)")
        state["told"] = sorted(told | {entry["key"] for entry in new})[-500:]
        found["told"] = new
        found["asked"], found["taken"], found["waiting"] = False, [], []
        interactive = sys.stdin.isatty() and sys.stdout.isatty() if interactive is None else interactive
        askable = [entry for entry in found["items"] if chosen.get(entry["category"]) == "ask"
                   and entry["kind"] != "image"]
        if askable and interactive:
            found["asked"] = True
            question = f"Update now: {summary(askable)}?"
            yes = (ask or (lambda text: input(f"{text} [y/N] ").strip().lower() in ("y", "yes", "j", "ja")))(question)
            if yes:
                done = apply(askable, yes=True, out=out, mcp_fetch=mcp_fetch, toolchain_fetch=toolchain_fetch,
                             toolchain_keys=toolchain_keys, mode=chosen["security_mode"], runs=runs)
                found["taken"] += taken_names(done)
        if any(entry["auto"] is True for entry in found["items"]):
            updates = load_module("updates")
            if updates.in_window(at, chosen["window"]):
                taken, waiting = auto_run(found["items"], out, mcp_fetch, toolchain_fetch, toolchain_keys,
                                          chosen["security_mode"], runs)
                found["taken"] += taken
                found["waiting"] = waiting
                if taken:
                    tell("sandbox-ai updated what runs here", ", ".join(taken) + (
                         "; waiting: " + "; ".join(waiting) if waiting else ""))
            else:
                found["waiting"] = [f"{entry['name']}: in the update window {chosen['window']}"
                                    for entry in found["items"] if entry["auto"] is True]
        if chosen["toolchain"] == "auto" and chosen["security_mode"] not in STRICT:
            # Versions an update replaced while a sandbox mounted them: gone once none does.
            with contextlib.suppress(OSError, ValueError):
                found["taken"] += [f"removed {name}" for name in
                                   load_module("toolchains").remove_superseded(out=out, runs=runs)]
        state["last"] = {"time": int(at), "count": found["count"], "summary": summary(found["items"]),
                         "taken": found["taken"], "waiting": found["waiting"]}
        save_state(state)
        return found


def auto_run(items, out, mcp_fetch, toolchain_fetch, toolchain_keys, mode, runs):
    """What mode auto takes of ITEMS now (in the window): ([taken], [waiting: why])."""
    taken, waiting = [], []
    m = load_module("mcp")
    chosen = []
    for entry in items:
        if entry["auto"] is not True:
            continue
        if entry["kind"] in ("mcp", "mcp-instance", "burp"):
            running = m.instances(entry["name"])
            if running and entry["kind"] != "burp":
                waiting.append(f"{entry['name']}: runs ({', '.join(running)}); taken once it no longer does")
                continue
            if entry["kind"] == "mcp-instance":
                continue  # (it stopped meanwhile: nothing runs the older image any more)
        chosen.append(entry)
    if chosen:
        done = apply(chosen, yes=True, out=out, mcp_fetch=mcp_fetch, toolchain_fetch=toolchain_fetch,
                     toolchain_keys=toolchain_keys, mode=mode, runs=runs)
        taken += taken_names(done)
        waiting += [str(error) for error in done["errors"]]
        waiting += [f"{name}: mounted in a running sandbox" for name in
                    ((done.get("toolchains") or {}).get("kept") or [])]
    return taken, waiting


def taken_names(done):
    names = list((done.get("mcp") or {}).get("updated") or [])
    names += list((done.get("toolchains") or {}).get("updated") or [])
    names += [f"removed {name}" for name in (done.get("toolchains") or {}).get("removed") or []]
    names += [f"restarted {name}" for name in done.get("restarted") or []]
    names += ["the Burp extension jar" for _ in done.get("burp") or []]
    return names


def last_count():
    """(count, time) of the last background run or listing (state "last"), or (None, None): what `version --verbose`
    says (hosts list reads it) without reading anything else."""
    last = load_state().get("last")
    if not isinstance(last, dict) or not isinstance(last.get("count"), int):
        return None, None
    return last["count"], last.get("time")


def remember_listing(found, at=None):
    """A listing's result kept as the last one (last_count)."""
    state = load_state()
    state["last"] = {**(state.get("last") if isinstance(state.get("last"), dict) else {}),
                     "time": int(at if at is not None else now()), "count": found["count"],
                     "summary": summary(found["items"])}
    with contextlib.suppress(OSError):
        save_state(state)


# -- the command ------------------------------------------------------------------------------------------------------

def shown_time(seconds):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(seconds)) if isinstance(seconds, (int, float)) else "never"


def table(rows):
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return ["  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip() for row in rows]


def text_lines(found):
    lines = []
    read = f"as the catalogs were read {shown_time(found.get('read'))}" if found.get("read") else \
        "the catalogs were not read yet - sandbox-ai outdated --refresh reads them"
    if not found["items"]:
        lines.append(f"Nothing outdated; {read}.")
    else:
        lines.append(f"{found['count']} outdated; {read}:")
        lines += ["  " + line for line in table([["KIND", "NAME", "WHAT", "TAKE IT WITH"]] + [
            [KIND_TITLES[entry["kind"]], printable(entry["name"], 40), printable(entry["what"], 90),
             printable(entry["command"], 80)] for entry in found["items"]])]
    for problem in found.get("read_problems") or []:
        lines.append(f"not read: {printable(problem, 300)}")
    modes = found["modes"]
    lines.append(f"Modes: MCP servers {modes['mcp']}, toolchains {modes['toolchain']}"
                 + (f" (window {found['window']})" if "auto" in modes.values() else "")
                 + (f"; the security mode {found['security_mode']} takes nothing by itself"
                    if found["security_mode"] in STRICT and "auto" in modes.values() else "")
                 + " - sandbox-ai defaults set mcp_update_mode|toolchain_update_mode off|notify|ask|auto")
    return lines


def help_style(prog):
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


EPILOG = """Examples:
  sandbox-ai outdated                  what has an update (no network)
  sandbox-ai outdated --refresh        the catalogs read now first
  sandbox-ai outdated --update         take it all (asked first; images are only named)
  sandbox-ai defaults set mcp_update_mode auto
                                       MCP servers updated in the update window when none of their instances runs
  hosts: sandbox-ai hosts run HOST -- outdated

The background check without the app or the update timer (cron, every 6 hours is plenty):
  0 */6 * * *  sandbox-ai outdated --check >/dev/null 2>&1"""


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai outdated", formatter_class=help_style,
                                description="What runs here and has an update: MCP servers (their catalog pins a "
                                            "newer image; an instance still runs the old one), toolchains (a newer "
                                            "version of your line), agent images (a rebuild advised), the Burp "
                                            "extension jar. Only signed catalogs' pins count.", epilog=EPILOG)
    what = p.add_mutually_exclusive_group()
    what.add_argument("-r", "--refresh", action="store_true", help="read the catalogs now (their signatures checked)")
    what.add_argument("-c", "--check", action="store_true",
                      help="the background run: the catalogs read at most every 6 hours, then each mode's notice, "
                           "question or update (cron, a systemd timer)")
    what.add_argument("-u", "--update", action="store_true",
                      help="take now what can be taken (mcp update, toolchain update, the Burp jar); asked first")
    p.add_argument("-y", "--yes", action="store_true", help="with --update: without the question (scripts)")
    p.add_argument("--restart", action="store_true",
                   help="with --update: restart the updated MCP servers' running instances (their open connections "
                        "end; the starts reach the new image at their next connection)")
    p.add_argument("--no-images", action="store_true", help="leave the agent images out (no Podman asked)")
    p.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    return p


def main(argv, out=print):
    a = parser().parse_args(argv)
    say = (lambda text: print(text, file=sys.stderr)) if a.json else out
    try:
        if (a.yes or a.restart) and not a.update:
            raise ValueError("--yes and --restart go with --update")
        if a.check:
            found = scheduled(interactive=None if not a.json else False, out=say)
        else:
            if a.refresh:
                for problem in refresh(list(KEYS)):
                    say(f"sandbox-ai outdated: {printable(problem, 500)}")
            found = collect(with_images=not a.no_images)
            remember_listing(found)
            if a.update:
                takeable = [entry for entry in found["items"]]
                if not takeable:
                    say("sandbox-ai outdated: nothing to take")
                    found["done"] = None
                else:
                    if not a.yes and not sys.stdin.isatty():
                        raise ValueError("nothing updated: asked first on a terminal; give --yes to update without "
                                         "the question")
                    found["done"] = apply(takeable, yes=a.yes, restart=a.restart, out=say)
        if a.json:
            out(json.dumps(found, indent=2, default=str))
        elif not a.update:
            for line in text_lines(found):
                out(line)
        if a.update and (found.get("done") or {}).get("errors"):
            for error in found["done"]["errors"]:
                print(f"sandbox-ai outdated: {printable(error, 600)}", file=sys.stderr)
            return 1
        return 0
    except (ValueError, OSError) as exc:
        print(f"sandbox-ai outdated: {printable(exc, 600)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
