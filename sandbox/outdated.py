#!/usr/bin/env python3
"""sandbox-ai outdated: what runs here and has an update - MCP servers, toolchains, agent images, the Burp extension.

  sandbox-ai outdated [--json]           what the catalogs offered when they were last read (no network); on a
                                         terminal it asks whether to take it now
  sandbox-ai outdated --refresh [--json] the catalogs read now (each signature checked), then the same
  sandbox-ai outdated --check [--json]   the background run (cron, a systemd timer; the app while it runs; the update
                                         timer of `sandbox-ai update mode`): the catalogs read at most every 6 hours,
                                         then what each mode says - a notice, a question, an update in the window
  sandbox-ai outdated --update [--yes] [--restart] [--json]
                                         take it now: mcp update, toolchain update, the Burp jar, and each image
                                         named built again (sandbox-ai build; --no-images: not those); then the
                                         list is read again; one at a time: a second --update follows
                                         the one that runs (its lines, its result), then takes what is left
  sandbox-ai outdated --update --background ...
                                         the same as a process of its own, followed here: a closed terminal,
                                         window or page ends the following, never the update
  sandbox-ai outdated --follow [--json]  the update that runs here now: what it says, then its result
  sandbox-ai outdated --stop             end the update that runs here now

What counts:
  MCP server      its signed catalog pins a newer image (or rootfs) than your definition runs: sandbox-ai mcp update
  older instance  an instance still runs the image from before its update: sandbox-ai mcp restart NAME
  toolchain       the catalog has a newer version of a line you installed (jdk 17.0.20 -> 17.0.21), or rebuilt
                  the one you have (a recipe changed): sandbox-ai toolchain update
  image           an agent image built from another Containerfile of sandbox-ai than this version's (its base, its
                  pinned tools or its guards changed), or whose extension or base changed: sandbox-ai build AGENT;
                  ARTEX's image built from other files (its patches) than this version's: sandbox-ai build artex.
                  --update builds each again; a session that runs keeps its image until it is restarted
  Burp extension  the jar your Burp loaded is of the image before the server's update: sandbox-ai mcp burp extension

The modes (defaults.json, also in the app's and the web's settings): mcp_update_mode and toolchain_update_mode
  off     nothing is read or said for it unless asked (sandbox-ai outdated, mcp update, toolchain update)
  notify  the default: a desktop notification once per new version, the app's status line, doctor
  ask     the same, and the question "update now?" - on a terminal (outdated --check) and in the app
  auto    the update is taken in the update window (update_window, default 03:00-05:00) when nothing uses it: an MCP
          server once none of its instances runs, a toolchain beside the old version (the old one is removed once no
          sandbox mounts it). Never in the security modes high and paranoid, never unsigned, never a bad signature;
          an image is rebuilt by the update timer only when a start uses it (the default images_refresh daily:
          sandbox-ai update mode), never by these modes.

Only signed catalogs' pins count as they always do: an entry whose signature does not verify is never offered, one of
an unsigned catalog only for what was added unsigned (with --unsigned, never in high and paranoid).

Standard library only.
"""
import argparse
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
MODES = ("off", "notify", "ask", "auto")
DEFAULT_MODE = "notify"
KEYS = {"mcp": "mcp_update_mode", "toolchain": "toolchain_update_mode"}  # in defaults.json
READ_EVERY = 6 * 3600              # seconds between two reads of the catalogs by --check
STRICT = ("high", "paranoid")      # the security modes that never update by themselves
KINDS = ("mcp", "mcp-instance", "toolchain", "image", "burp")
CATEGORY = {"mcp": "mcp", "mcp-instance": "mcp", "burp": "mcp", "toolchain": "toolchain", "image": "image"}
ONLY = ("mcp", "toolchain", "image")  # --only: the categories (CATEGORY's values)
HOST_SECONDS = 24 * 3600           # outdated on a host by hosts run: a dozen image builds there take hours
HOSTS_AT_ONCE = 8                  # --hosts: the hosts whose lists are asked side by side (as hosts list asks them)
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
    write_private(state_path(), state)


def write_private(path, state):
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

def item(kind, name, what, command, key, signed=True, auto=None, code=None, params=None, **more):
    """One outdated thing. WHAT is the English sentence of the command line; CODE (one of WHAT_CODES) and PARAMS
    (strings, lists of strings) say the same for the app and the web, which word it in their language."""
    return {"kind": kind, "category": CATEGORY[kind], "name": name, "what": what, "code": code,
            "params": params or {}, "command": command, "key": key, "signed": signed, "auto": auto, **more}


# What an item's "code" can be, each with the parameters its sentence takes (the app's and the web's texts: a test
# keeps the three alike).
WHAT_CODES = {"mcp-newer": ("parts",), "mcp-older-instance": ("instances", "runs", "defined"),
              "burp-jar": ("written", "source"), "toolchain-newer": ("version", "to"),
              "toolchain-rebuilt": ("version",), "image-rebuild": (), "image-base-changed": (),
              "image-outdated": (), "artex-rebuild": ()}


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
                              to=pair[1], code="mcp-newer",
                              params={"parts": [f"{key} {m.short_pin(newer[key][0])} -> {m.short_pin(newer[key][1])}"
                                                for key in ("image", "rootfs") if key in newer]}))
        older = m.older_instances(name, definition)
        if older:
            found.append(item("mcp-instance", name, ", ".join(i["instance"] for i in older) + " run "
                              + m.short_pin(older[0]["runs"]) + f", the definition names {m.short_pin(older[0]['defined'])}",
                              f"sandbox-ai mcp restart {name}", f"mcp-instance:{name}:{older[0]['defined']}",
                              instances=[i["instance"] for i in older], to=older[0]["defined"],
                              code="mcp-older-instance",
                              params={"instances": [i["instance"] for i in older],
                                      "runs": m.short_pin(older[0]["runs"]),
                                      "defined": m.short_pin(older[0]["defined"])}))
        burp = m.burp_module()
        if burp.is_burp(definition) and definition["burp"].get("mode") == "host":
            written, source = burp.written_from(), burp.source_of(definition)
            if written and source and written["image"] != source:
                found.append(item("burp", name, f"the jar written for your Burp is of {m.short_pin(written['image'])}, "
                                  f"the server's image now {m.short_pin(source)}",
                                  f"sandbox-ai mcp burp extension --as {name}", f"burp:{name}:{source}", to=source,
                                  code="burp-jar", params={"written": m.short_pin(written["image"]),
                                                           "source": m.short_pin(source)}))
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
                          used_by=row.get("used_by") or [],
                          code="toolchain-newer" if row["state"] == "newer" else "toolchain-rebuilt",
                          params={"version": str(row["version"]), "to": str(row["to"])}
                          if row["state"] == "newer" else {"version": str(row["version"])}))
    return found


IMAGE_WHY = {"rebuild": "built from another Containerfile of sandbox-ai than this version's (its base, pinned tools or "
                        "guards changed)",
             "base-changed": "its base image was rebuilt since",
             "outdated": "its extension changed since it was built"}
IMAGE_CODE = {"rebuild": "image-rebuild", "base-changed": "image-base-changed", "outdated": "image-outdated"}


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
        failed = refresh_failure(row.get("image"))
        found.append(item("image", target, IMAGE_WHY[row["status"]] + (failed[0] if failed else ""), command,
                          f"image:{target}:{row['status']}:{row.get('id', '')}", status=row["status"],
                          code=IMAGE_CODE[row["status"]], build=command.split()[2:],
                          **({"build_failed": failed[1]} if failed else {})))
    return found


def refresh_failure(image):
    """(clause, error) of IMAGE's last background build when it failed (image_refresh.py: the update timer's, a
    start's), else None."""
    try:
        refresh = load_module("image_refresh")
        text = refresh.failure_text(image)
        return (text, refresh.failures()[image]["error"]) if text else None
    except Exception:  # noqa: BLE001 - the list never fails for it
        return None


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
                 f"image:artex:rebuild:{stale}", status="rebuild", code="artex-rebuild",
                 build=artex.BUILD.split()[2:])]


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
    try:
        running = running_update()  # (the update that runs here now: the app and the web page show and follow it)
    except OSError:
        running = None
    return {"items": items, "count": len(items), "read": state.get("read"), "running": running,
            "read_problems": state.get("read_problems") or [], "modes": {k: chosen[k] for k in KEYS},
            "set": chosen["set"], "window": chosen["window"], "security_mode": chosen["security_mode"]}


def auto_verdict(entry, chosen):
    """Why mode auto does not take ENTRY by itself (a text), or True: it may (in the window, when nothing uses it)."""
    if entry["kind"] == "image":
        return "an image is built again when you say so, never by itself: sandbox-ai outdated --update"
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
          toolchain_keys=None, mode=None, runs=None, machine=None, interactive=None):
    """What ITEMS name taken now, each by its own command's function (the catalogs read again there, every signature
    checked again): mcp update (and restart with RESTART, or for an older instance), toolchain update, the Burp jar,
    and each image built again (build_images: `sandbox-ai build`, one after the other, asked once without YES).
    {"mcp": result, "toolchains": result, "restarted", "burp": [paths], "images": [{"name", "status" (updated,
    failed, left), "detail"}], "running": [{"name", "kind", "restartable"}: the starts that still run an older image],
    "errors": [text]}."""
    m = load_module("mcp")
    mode = mode or settings()["security_mode"]
    result = {"mcp": None, "toolchains": None, "restarted": [], "burp": [], "images": [], "running": [],
              "errors": []}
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
    lines = sorted({entry["line"] for entry in items if entry["kind"] == "toolchain"})
    if lines:
        try:
            result["toolchains"] = load_module("toolchains").update(
                lines, yes=yes, unsigned=unsigned, out=out, ask=ask, fetch=toolchain_fetch, keys=toolchain_keys,
                mode=mode, runs=runs)
        except (OSError, ValueError) as exc:
            result["errors"].append(f"toolchains: {exc}")
    images = [entry for entry in items if entry["kind"] == "image"]
    if images:
        built = build_images(images, yes=yes, ask=ask, out=out, machine=machine, restart=restart,
                             interactive=interactive)
        result["images"], result["running"] = built["images"], built["running"]
        result["restarted"] += built["restarted"]
        result["errors"] += built["errors"]
    return result


def build_args(entry):
    """The arguments of `sandbox-ai build` for the image item ENTRY: its "build", else those of its command (an item
    of a sandbox-ai from before 0.2.87)."""
    args = entry.get("build")
    if not (isinstance(args, list) and args and all(isinstance(arg, str) for arg in args)):
        args = str(entry.get("command") or "").split()[2:]
    return list(args)


WORDS = {"update": "--update", "check": "--check", "refresh": "--refresh"}


def words_as_options(argv):
    """`outdated update` as `outdated --update` (and check, refresh): the first word without its dashes."""
    argv = list(argv)
    return [WORDS[argv[0]], *argv[1:]] if argv[:1] and argv[0] in WORDS else argv


def build_images(entries, yes=False, ask=None, out=print, machine=None, restart=False, interactive=None):
    """Each image of ENTRIES built again, one after the other, by `sandbox-ai build` (update --all's own build:
    update_all.Machine.build - what the build says goes to standard error); without YES asked once for all of them.
    A build that fails is said and the others still run. Then the starts whose containers still run the image from
    before: a session among them restarted - with RESTART without asking, else asked once (ASK, or on a terminal) as
    update --all asks; one that runs in a terminal of its own, or declined: named, it keeps the image until it is
    restarted. {"images": [{"name", "status", "detail"}], "running": [{"name", "kind", "restartable"}],
    "restarted": [names], "errors": [text]}."""
    done = {"images": [], "running": [], "restarted": [], "errors": []}
    names = ", ".join(printable(entry["name"], 40) for entry in entries)
    if not yes:
        ask = ask or (lambda text: input(f"{text} [y/N] ").strip().lower() in ("y", "yes", "j", "ja"))
        if not ask(f"Build {'these images' if len(entries) > 1 else 'this image'} again now ({names})? It takes a "
                   "while; a session that runs keeps its image until it is restarted."):
            done["images"] = [{"name": entry["name"], "status": "left", "detail": "not built (your answer)"}
                              for entry in entries]
            return done
    machine = machine or load_module("update_all").Machine()
    for number, entry in enumerate(entries, 1):
        name, args = entry["name"], build_args(entry)
        if not args:
            done["images"].append({"name": name, "status": "failed", "detail": "no build is known for it"})
            done["errors"].append(f"image {name}: no build is known for it")
            continue
        out(f"sandbox-ai outdated: image {number} of {len(entries)}: building {printable(name, 40)} "
            f"(sandbox-ai build {' '.join(args)})")
        try:
            status = machine.build(args)
        except subprocess.TimeoutExpired:
            status = 124
        except (OSError, subprocess.SubprocessError) as exc:
            status = printable(exc)
        if status == 0:
            out(f"sandbox-ai outdated: image {number} of {len(entries)}: {printable(name, 40)} built")
            done["images"].append({"name": name, "status": "updated", "detail": printable(entry.get("what") or "")})
        else:
            why = f"sandbox-ai build {' '.join(args)} " + (f"ended with {status}" if isinstance(status, int)
                                                           else f"did not start: {status}") + " (said above)"
            done["images"].append({"name": name, "status": "failed", "detail": why})
            done["errors"].append(f"image {name}: {why}")
    if any(row["status"] == "updated" for row in done["images"]):
        try:
            old = machine.old_sessions()
        except (OSError, ValueError, subprocess.SubprocessError):
            old = []
        can = [entry for entry in old if entry.get("restartable")]
        names = ", ".join(printable(entry["name"], 60) for entry in can)
        terminal = ask is not None or (sys.stdin.isatty() and sys.stdout.isatty() if interactive is None
                                       else interactive)
        asking = ask or (lambda text: print(f"{text} [y/N] ", end="", file=sys.stderr, flush=True) or
                         input().strip().lower() in ("y", "yes", "j", "ja"))
        if can and (restart or terminal and asking(f"Still on the image from before: {names}. Restart "
                                                   f"{'them' if len(can) > 1 else 'it'} now (the agent continues "
                                                   "its conversation)?")):
            for entry in can:
                status, said = machine.restart(entry["name"])
                if status == 0:
                    out(f"sandbox-ai outdated: restarted {printable(entry['name'], 60)}")
                    done["restarted"].append(entry["name"])
                else:
                    done["errors"].append(f"{entry['name']}: not restarted: {printable(said, 300) or status}")
            old = [entry for entry in old if entry["name"] not in done["restarted"]]
        done["running"] = [{"name": entry["name"], "kind": entry.get("kind"),
                            "restartable": bool(entry.get("restartable"))} for entry in old]
        if old:
            out("sandbox-ai outdated: still on the image from before until restarted: "
                + ", ".join(printable(entry["name"], 60) for entry in old)
                + " (sandbox-ai resume NAME --restart)")
    return done


# -- one update at a time ---------------------------------------------------------------------------------------------
# --update holds outdated-update.lock while it takes what is listed, and keeps what it says in outdated-run.json: a
# second --update follows that run instead of starting one beside it (the app's window closed and opened again, the
# web page's terminal, another terminal, the app before a restart), --follow shows it, a listing names it
# ("running"); --background runs it as a process of its own (its own session) that a closed terminal, window or page
# does not end - only the following ends then (live bug 2026-12-29: closing Update what runs there… ended it).

RUN_LINES = 400       # the last lines of a run kept for the ones that follow it
FOLLOW_EVERY = 0.5    # seconds between two looks of one that follows


def run_path():
    return state_path().with_name("outdated-run.json")


def run_lock():
    return load_module("schedule").Lock(state_path().with_name("outdated-update.lock"))


def read_run():
    try:
        document = json.loads(run_path().read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return document if isinstance(document, dict) else {}


def running_update():
    """The update that runs here now (its lock held): {"pid", "started", "only", "line" (the last it said), "text"
    (running_text)}, or None."""
    lock = run_lock()
    try:
        if lock.got:
            return None
    finally:
        lock.release()
    run = read_run()
    if run.get("ended"):  # (its end is written before its lock goes: the lock is another process's look at it, as
        return None       # this one takes it - an ended update is never named running: CI #261)
    lines = [line for line in run.get("lines") or [] if isinstance(line, str)]
    progress = [line for line in lines if " of " in line and line.startswith("sandbox-ai outdated: image ")]
    found = {"pid": run.get("pid") if isinstance(run.get("pid"), int) else None,
             "started": run.get("started") if isinstance(run.get("started"), (int, float)) else None,
             "only": run.get("only") if isinstance(run.get("only"), list) else None,
             "line": printable((progress or lines or [""])[-1], 300)}
    found["text"] = running_text(found)
    return found


def running_text(running):
    """What RUNNING (running_update) does now, short: "image 3 of 14: building codex" (no prefix, no command)."""
    line = str((running or {}).get("line") or "")
    line = line[len("sandbox-ai outdated: "):] if line.startswith("sandbox-ai outdated: ") else line
    return printable(re.sub(r" \(sandbox-ai build [^()]*\)$", "", line), 200)


class UpdateRun:
    """This process's update, if no other runs (GOT): what it says (SAY) goes to OUT and into the run file, END
    keeps its result there and lets the next one go."""

    def __init__(self, only=None, out=print, log=None):
        self.out, self.lock = out, run_lock()
        self.got = self.lock.got
        if self.got:
            self.run = {"pid": os.getpid(), "started": int(time.time()), "only": sorted(only) if only else None,
                        "lines": [], "said": 0, **({"log": str(log)} if log else {})}
            self.keep()

    def keep(self):
        with contextlib.suppress(OSError):
            write_private(run_path(), self.run)

    def say(self, text):
        self.out(text)
        flushed()
        if self.got:
            self.run["lines"] = [*self.run["lines"], printable(text, 600)][-RUN_LINES:]
            self.run["said"] += 1
            self.keep()

    def end(self, done):
        if self.got:
            flushed()  # (all it said is in its log before the ones that follow it read the last of it)
            self.run.update(ended=int(time.time()), done=done)
            self.keep()
            self.lock.release()
            self.got = False


def flushed():
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(OSError, ValueError, AttributeError):
            stream.flush()


def follow(say, sleep=time.sleep, told=True, log=None, process=None, since=None):
    """The update that runs here followed until it ends: what it says to SAY as it comes (the lines of its log when
    it has one - LOG, or the run's own: a build's output too), then its result ("done", or None when it ended
    without one). TOLD: say first that it is followed. PROCESS: the one --background started (followed until it
    ended too; its result only of a run that began at SINCE or later)."""
    run, said, offset, rest = read_run(), 0, 0, b""
    if told:
        started = run.get("started")
        say("sandbox-ai outdated: an update runs here already" + (f" (since {shown_time(started)})" if started
                                                                  else "") + ": following it, no second one")
    pid = run.get("pid")
    while True:
        ended = running_update() is None and (process is None or process.poll() is not None)
        run = read_run()
        path = log or run.get("log")
        if path:
            with contextlib.suppress(OSError):
                with open(path, "rb") as stream:
                    stream.seek(offset)
                    chunk = stream.read()
                offset += len(chunk)
                *lines, rest = (rest + chunk).split(b"\n")
                for line in lines + ([rest] if ended and rest else []):
                    say(printable(line.decode("utf-8", "replace").rstrip("\r").rsplit("\r", 1)[-1], 2000))
        else:
            if run.get("pid") != pid:  # (another one took over meanwhile: its lines from the start)
                pid, said = run.get("pid"), 0
            lines, total = run.get("lines") or [], run.get("said") or 0
            for line in lines[max(0, len(lines) - (total - said)):]:
                say(printable(line, 600))
            said = total
        if ended:
            ours = run.get("pid") == pid if since is None else (run.get("started") or 0) >= since
            return run.get("done") if isinstance(run.get("done"), dict) and ours else None
        sleep(FOLLOW_EVERY)


def background(argv, spawn=subprocess.Popen, sleep=time.sleep):
    """`sandbox-ai outdated ARGV` (the update without --background) started as a process of its own session, its
    output into outdated-run.log: (process, log path). Waited for until it holds the lock or ended."""
    log = state_path().with_name("outdated-run.log")
    log.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        process = spawn([*load_module("update_all").Machine().command(), "outdated", *argv], stdin=subprocess.DEVNULL,
                        stdout=fd, stderr=fd, start_new_session=True,
                        env={**os.environ, "SANDBOX_AI_OUTDATED_LOG": str(log)})
    finally:
        os.close(fd)
    for _ in range(200):
        if process.poll() is not None or running_update() is not None:
            break
        sleep(0.05)
    return process, log


def restart_asked(done, ask=None, machine=None, out=print):
    """After a followed update, on a terminal: the starts still on the image from before restarted, asked once (the
    run itself had no terminal to ask in)."""
    can = [entry for entry in (done or {}).get("running") or [] if entry.get("restartable")]
    if not can:
        return []
    names = ", ".join(printable(entry["name"], 60) for entry in can)
    ask = ask or (lambda text: input(f"{text} [y/N] ").strip().lower() in ("y", "yes", "j", "ja"))
    if not ask(f"Still on the image from before: {names}. Restart {'them' if len(can) > 1 else 'it'} now (the agent "
               "continues its conversation)?"):
        return []
    machine, restarted = machine or load_module("update_all").Machine(), []
    for entry in can:
        status, said = machine.restart(entry["name"])
        if status == 0:
            out(f"sandbox-ai outdated: restarted {printable(entry['name'], 60)}")
            restarted.append(entry["name"])
        else:
            out(f"sandbox-ai outdated: {entry['name']}: not restarted: {printable(said, 300) or status}")
    return restarted


def stopped(say, out, as_json, kill=os.kill, killpg=os.killpg, sleep=time.sleep):
    """outdated --stop: the update that runs here ended (its own session's processes - its builds too - when it runs
    in the background), waited for until its lock is free; none runs: said, nothing done."""
    import signal
    run = running_update()
    pid = (run or {}).get("pid")
    if not isinstance(pid, int) or pid <= 1:
        say("sandbox-ai outdated: no update runs here now")
        stopped_now = False
    else:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            if os.getpgid(pid) == pid:
                killpg(pid, signal.SIGTERM)
            else:
                kill(pid, signal.SIGTERM)
        for _ in range(100):
            if running_update() is None:
                break
            sleep(0.1)
        stopped_now = running_update() is None
        say("sandbox-ai outdated: the update was ended" if stopped_now else
            f"sandbox-ai outdated: the update (process {pid}) did not end yet")
    if as_json:
        out(json.dumps({"stopped": stopped_now}))
    return 0 if stopped_now or run is None else 1


def followed(a, say, out, with_images):
    """outdated --follow: the update that runs here followed to its end, then what it did and the list read again;
    none runs: said, and the list."""
    terminal = sys.stdin.isatty() and sys.stdout.isatty()
    done = None
    if running_update() is None:
        say("sandbox-ai outdated: no update runs here now")
    else:
        done = follow(say, told=False)
    found = only(collect(with_images=with_images), a.only)
    found["done"] = done
    if done is not None and terminal and not a.json:
        done["restarted"] = [*(done.get("restarted") or []), *restart_asked(done, out=say)]
    if a.json:
        out(json.dumps(found, indent=2, default=str))
    else:
        for line in done_lines(found) if done is not None else text_lines(found):
            out(line)
    if (done or {}).get("errors"):
        for error in done["errors"]:
            print(f"sandbox-ai outdated: {printable(error, 600)}", file=sys.stderr)
        return 1
    return 0


# -- other hosts (--hosts) ---------------------------------------------------------------------------------------------

def host_names(value):
    """The hosts --hosts VALUE names ("all" or empty: every host of `sandbox-ai hosts`); ValueError for one that is
    not there - before anything is asked or done."""
    if value is None:
        return []
    known = sorted(load_module("hosts").load())
    if value in ("all", ""):
        return known
    names = list(dict.fromkeys(name.strip() for name in value.split(",") if name.strip()))
    unknown = [name for name in names if name not in known]
    if unknown:
        raise ValueError(f"no host {printable(unknown[0], 60)}; see: sandbox-ai hosts list")
    return names


def host_words(a, update):
    """The words of `sandbox-ai outdated` run on a host for this one's options A (--json always: its result is read
    here); UPDATE: with --update --yes (asked once here)."""
    return ["outdated", "--json", *(["--refresh"] if a.refresh else []), *(["--update", "--yes"] if update else []),
            *(["--restart"] if a.restart and update else []), *(["--no-images"] if a.no_images else []),
            *([f"--only={','.join(a.only)}"] if a.only else [])]


def on_host(name, args, say, timeout=HOST_SECONDS, first=None):
    """`sandbox-ai ARGS` (an outdated with --json) on host NAME by hosts run, each line it says passed to SAY as it
    comes ("NAME: ..."): {"name", "result" (its JSON, or None), "error" (None, or why)}. A sandbox-ai there too old
    for the options gets its own signed update offered first (hosts.update_offered), then ARGS run again. FIRST: the
    (status, out, err) of its first run, asked already (on_hosts)."""
    hosts = load_module("hosts")
    for attempt in (0, 1):
        status, out, err = first if first is not None and not attempt else \
            hosts.run_lines(name, list(args), lambda line: say(f"{name}: {line}"), timeout=timeout)
        last = next((line.strip() for line in reversed((err or "").splitlines()) if line.strip()), "")
        if not attempt and hosts.too_old_there(name, status, out, err) and \
                hosts.update_offered(name, f"{name}: {last}", again="outdated again"):
            continue
        break
    try:
        result = json.loads(out) if out.strip() else None
    except (ValueError, RecursionError):
        result = None
    result = result if isinstance(result, dict) and isinstance(result.get("items"), list) else None
    error = None if status == 0 and result is not None else \
        printable(last or f"exit status {status}", 600) if result is None or status != 0 else None
    if result is not None and status != 0 and (result.get("done") or {}).get("errors"):
        error = printable("; ".join(map(str, result["done"]["errors"])), 600)
    return {"name": name, "result": result, "error": error}


def on_hosts(names, args, say, timeout=HOST_SECONDS):
    """[on_host of each of NAMES], the hosts asked side by side (performance round 0.2.92, remote: 3 hosts 100 ms away,
    3.3 -> 1.1 s; each waited for the one before) and said as one after the other: the first one's lines as they come,
    each other's once the ones before it are said - the same lines in the same order. Only this thread asks (a too old
    sandbox-ai's update: on_host); an end from outside (Ctrl+C) ends every host's command."""
    if len(names) < 2:
        return [on_host(name, args, say, timeout) for name in names]
    import concurrent.futures
    hosts, started, lock, ending = load_module("hosts"), [], threading.Lock(), threading.Event()

    def popen(*command, **kwargs):
        with lock:
            if ending.is_set():
                raise OSError(errno.ECANCELED, "ended")
            process = subprocess.Popen(*command, **kwargs)
            started.append(process)
        return process

    def ask(name):
        lines = []
        return lines, hosts.run_lines(name, list(args), lambda line: lines.append(f"{name}: {line}"), timeout=timeout,
                                      popen=popen)
    pool = concurrent.futures.ThreadPoolExecutor(min(HOSTS_AT_ONCE, len(names) - 1))
    try:
        asked = [pool.submit(ask, name) for name in names[1:]]
        rows = [on_host(names[0], args, say, timeout)]
        for name, future in zip(names[1:], asked):
            lines, first = future.result()
            for line in lines:
                say(line)
            rows.append(on_host(name, args, say, timeout, first=first))
        return rows
    except BaseException:
        with lock:
            ending.set()
            for process in started:
                if process.poll() is None:
                    hosts.end_group(process)
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def host_lines(rows, update):
    """What each host's outdated said, below this machine's: its list (after --update: what was taken, then the list
    read again), or its error first."""
    lines = []
    via = load_module("via_host")
    for row in rows:
        lines.append(f"on {printable(row['name'], 60)}:")
        if row["result"] is None:
            lines.append(f"  error: {row['error']}")
            continue
        if row["error"]:
            lines.append(f"  error: {row['error']}")
        # (its commands as this machine types them - `sandbox-ai hosts run NAME -- mcp update X` -: typed here as the
        # host says them they act on this machine; review 0.2.92 hosts r1, F2)
        shown = dict(row["result"])
        if isinstance(shown.get("items"), list):
            shown["items"] = [{**entry, "command": via.rewritten(str(entry["command"]), row["name"])}
                              if isinstance(entry, dict) and isinstance(entry.get("command"), str) else entry
                              for entry in shown["items"]]
        lines += ["  " + via.rewritten(line, row["name"]) for line in (done_lines if update else text_lines)(shown)]
    return lines


def only_value(text):
    """--only KIND[,KIND]: some of ONLY."""
    kinds = [kind.strip() for kind in str(text).split(",") if kind.strip()]
    if not kinds or any(kind not in ONLY for kind in kinds):
        raise argparse.ArgumentTypeError(f"--only takes {', '.join(ONLY)} (comma-separated), not {printable(text, 60)}")
    return list(dict.fromkeys(kinds))


def only(found, kinds):
    """FOUND (collect) with only the items of the categories KINDS (all without)."""
    if kinds:
        found["items"] = [entry for entry in found["items"] if entry["category"] in kinds]
        found["count"] = len(found["items"])
    return found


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
    run = UpdateRun(out=out) if chosen else None
    if chosen and not run.got:  # (an update runs already: taken at the next run, never beside it)
        waiting += [f"{entry['name']}: an update runs now; taken at the next run" for entry in chosen]
    elif chosen:
        done = None
        try:
            done = apply(chosen, yes=True, out=run.say, mcp_fetch=mcp_fetch, toolchain_fetch=toolchain_fetch,
                         toolchain_keys=toolchain_keys, mode=mode, runs=runs)
        finally:
            run.end(done)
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
    names += [f"image {row['name']}" for row in done.get("images") or [] if row.get("status") == "updated"]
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


def text_lines(found):
    lines = []
    read = f"as the catalogs were read {shown_time(found.get('read'))}" if found.get("read") else \
        "the catalogs were not read yet - sandbox-ai outdated --refresh reads them"
    if not found["items"]:
        lines.append(f"Nothing outdated; {read}.")
    else:
        lines.append(f"{found['count']} outdated; {read}:")
        # (textout's table: a bold header, WHAT last - wrapped at the terminal's width, the command whole to copy;
        # before: hand-padded, as wide as the longest of each)
        textout().table(["KIND", "NAME", "TAKE IT WITH", "WHAT"], [
            [KIND_TITLES[entry["kind"]], printable(entry["name"], 40), printable(entry["command"], 80),
             printable(entry["what"], 90)] for entry in found["items"]], lines.append)
    for problem in found.get("read_problems") or []:
        lines.append(textout().style(f"not read: {printable(problem, 300)}", "warn"))
    if found.get("running"):
        lines.append("Updating now" + (f" (since {shown_time(found['running']['started'])})"
                                       if found["running"].get("started") else "")
                     + (f": {running_text(found['running'])}" if found["running"].get("line") else ""))
    modes = found["modes"]
    lines.append(f"Modes: MCP servers {modes['mcp']}, toolchains {modes['toolchain']} (off, notify, ask or auto)"
                 + (f" (window {found['window']})" if "auto" in modes.values() else "")
                 + (f"; the security mode {found['security_mode']} takes nothing by itself"
                    if found["security_mode"] in STRICT and "auto" in modes.values() else ""))
    lines.append(textout().style("  change: sandbox-ai defaults set mcp_update_mode|toolchain_update_mode MODE",
                                 "muted"))
    return lines


_textout = []


def textout():
    """textout.py (the tables), loaded once."""
    if not _textout:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout_for_outdated",
                                                      Path(__file__).resolve().parent / "textout.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _textout.append(loaded)
    return _textout[0]


def done_lines(found):
    """After --update: what was taken, then the list as it is now (read again)."""
    done = found.get("done") or {}
    taken = taken_names(done)
    left = [f"image {row['name']} ({row['detail']})" for row in done.get("images") or []
            if row.get("status") == "left"]
    lines = ["Updated: " + (", ".join(printable(name, 80) for name in taken) if taken else "nothing")]
    if left:
        lines.append("Left: " + "; ".join(printable(text, 200) for text in left))
    return lines + text_lines(found)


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
  sandbox-ai outdated --update         take it all, the images built again (asked first; --yes: unasked)
  sandbox-ai defaults set mcp_update_mode auto
                                       MCP servers updated in the update window when none of their instances runs
  sandbox-ai outdated --update --hosts ct1,mac
                                       here and on those hosts (each by hosts run), asked once
  sandbox-ai outdated --update --only image
                                       only the images built again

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
                      help="take it now (mcp update, toolchain update, the Burp jar, each image named built again); "
                           "asked first; then the list is read again")
    what.add_argument("--follow", action="store_true",
                      help="the update that runs here now (another terminal's, the app's, the web page's): what it "
                           "says, then its result")
    what.add_argument("--stop", action="store_true",
                      help="end the update that runs here now (the app's Cancel of one in the background)")
    p.add_argument("-y", "--yes", action="store_true", help="with --update: without the question (scripts)")
    p.add_argument("--background", action="store_true",
                   help="with --update: run it as a process of its own and follow it here - a closed terminal, "
                        "window or page ends the following, never the update (--follow finds it again)")
    p.add_argument("--restart", action="store_true",
                   help="with --update: restart the updated MCP servers' running instances (their open connections "
                        "end; the starts reach the new image at their next connection) and the sessions on an image "
                        "built again, without asking")
    p.add_argument("--no-images", action="store_true",
                   help="leave the agent images out (no Podman asked; with --update: none is built)")
    p.add_argument("--only", type=only_value, metavar="mcp,toolchain,image",
                   help="only these: MCP servers, toolchains or the images (the app's Rebuild outdated: --only image)")
    p.add_argument("--hosts", nargs="?", const="all", metavar="HOST,...|all",
                   help="also on these hosts (all, or no value: every host of sandbox-ai hosts), each by hosts run: "
                        "their lists below this machine's, --update asked once for all of them")
    p.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    return p


def main(argv, out=print):
    a = parser().parse_args(words_as_options(argv))
    say = (lambda text: print(text, file=sys.stderr)) if a.json else out
    try:
        if (a.yes or a.restart or a.background) and not a.update:
            raise ValueError("--yes, --restart and --background go with --update")
        if a.follow and a.hosts is not None:
            raise ValueError("--follow is this machine's update: on a host, sandbox-ai hosts run HOST -- outdated "
                             "--follow")
        if a.check and (a.hosts is not None or a.only):
            raise ValueError("--check is this machine's background run: it goes without --hosts and --only")
        names = host_names(a.hosts)
        with_images = not a.no_images and (not a.only or "image" in a.only)
        if a.follow:
            return followed(a, say, out, with_images)
        if a.stop:
            return stopped(say, out, a.json)
        if a.check:
            found = scheduled(interactive=None if not a.json else False, out=say)
            if not a.json:
                for line in text_lines(found):
                    out(line)
        else:
            found = None
            if not a.refresh and not a.json and sys.stdin.isatty() and sys.stdout.isatty():
                # (never read: asked once here and read - dead-end round 9, it named outdated --refresh to copy)
                found = only(collect(with_images=with_images), a.only)
                a.refresh = not found.get("read") and input(
                    "The catalogs were not read yet: read them now (the network)? [Y/n] ").strip().lower() in (
                    "", "y", "yes", "j", "ja")
            if a.refresh:
                for problem in refresh(list(KEYS)):
                    say(f"sandbox-ai outdated: {printable(problem, 500)}")
                found = None
            found = found or only(collect(with_images=with_images), a.only)
            if not a.only:
                remember_listing(found)
            terminal = sys.stdin.isatty() and sys.stdout.isatty()
            rows = on_hosts(names, host_words(a, False), say) if names and (not a.update or not a.yes) else []
            if (not a.update or not a.yes) and not a.json:
                for line in text_lines(found) + host_lines(rows, False):
                    out(line)
            anything = bool(found["items"]) or any(row["result"] and row["result"]["items"] for row in rows)
            if not a.update and not a.json and terminal and found.get("running") and not names:
                if input("Follow it now? [Y/n] ").strip().lower() in ("", "y", "yes", "j", "ja"):
                    return followed(a, say, out, with_images)
            elif not a.update and not a.json:
                if anything and terminal:  # asked right here, and done: never only a command to copy
                    answer = input("Take them now (the images are built again: it takes a while)? [y/N] ")
                    a.update = a.yes = answer.strip().lower() in ("y", "yes", "j", "ja")
                elif anything:
                    out("Take them: sandbox-ai outdated --update --yes" + (f" --hosts {a.hosts}" if names else ""))
            elif a.update and not a.yes and (names or a.background):
                # one question for this machine and the hosts, the plan above - and for a run in the background, which
                # takes them with --yes (final review 0.2.91: --update --background on a terminal took all unasked)
                if not terminal:
                    raise ValueError("nothing updated: asked first on a terminal; give --yes to update without the "
                                     "question")
                answer = input("Take them now" + (", here and on " + ", ".join(names) if names else "") +
                               " (the images are built again: it takes a while)? [y/N] ") if anything else "n"
                a.yes = answer.strip().lower() in ("y", "yes", "j", "ja")
                a.update = a.yes
            if not a.update:
                found["hosts"] = rows
            if a.update:
                # one update at a time: one that runs already is followed first (never a second beside it), then
                # what is still listed is taken
                run, done, told = None, None, True
                while not a.background:
                    run = UpdateRun(a.only, out=say, log=os.environ.get("SANDBOX_AI_OUTDATED_LOG"))
                    if run.got:
                        break
                    done, told = follow(say, told=told) or done, False
                    found = only(collect(with_images=with_images), a.only)
                if a.background and running_update() is not None:
                    done = follow(say)
                    found = only(collect(with_images=with_images), a.only)
                takeable = [entry for entry in found["items"]]
                if not takeable:
                    if run is not None:
                        run.lock.release()
                    if done is None:
                        say("sandbox-ai outdated: nothing to take" + (" here" if names else ""))
                    found["done"] = done
                    if done is not None and not a.json:
                        for line in done_lines(found):
                            out(line)
                else:
                    if not a.yes and not sys.stdin.isatty():
                        if run is not None:
                            run.lock.release()
                        raise ValueError("nothing updated: asked first on a terminal; give --yes to update without "
                                         "the question")
                    before = takeable
                    if a.background:
                        since = int(time.time())
                        process, log = background(["--update", "--yes", *([f"--only={','.join(a.only)}"] if a.only
                                                                          else []),
                                                   *(["--restart"] if a.restart else []),
                                                   *(["--no-images"] if a.no_images else [])])
                        done = follow(say, told=False, log=log, process=process, since=since)
                        if done is None:
                            done = {"images": [], "running": [], "restarted": [], "errors": [
                                f"the update in the background ended with {process.poll()} before it said what it "
                                "did (said above)"]}
                    else:
                        try:
                            done = apply(takeable, yes=a.yes, restart=a.restart, out=run.say,
                                         interactive=not a.json and None)
                        finally:
                            run.end(done)
                    # the list read again: what is left is what could not be taken (said as an error below)
                    found = only(collect(with_images=with_images), a.only)
                    if not a.only:
                        remember_listing(found)
                    found["done"], found["before"] = done, before
                    if a.background and terminal and not a.json:
                        done["restarted"] = [*(done.get("restarted") or []), *restart_asked(done, out=say)]
                    if not a.json:
                        for line in done_lines(found):
                            out(line)
                if names:
                    found["hosts"] = [on_host(name, host_words(a, True), say) for name in names]
                    if not a.json:
                        for line in host_lines(found["hosts"], True):
                            out(line)
        if a.json:
            out(json.dumps(found, indent=2, default=str))
        failed = [row for row in found.get("hosts") or [] if row["error"]]
        for row in failed:
            print(f"sandbox-ai outdated: on {printable(row['name'], 60)}: {row['error']}", file=sys.stderr)
        if a.update and (found.get("done") or {}).get("errors"):
            for error in found["done"]["errors"]:
                print(f"sandbox-ai outdated: {printable(error, 600)}", file=sys.stderr)
            return 1
        return 1 if failed else 0
    except (ValueError, OSError) as exc:
        print(f"sandbox-ai outdated: {printable(exc, 600)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
