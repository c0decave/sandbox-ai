#!/usr/bin/env python3
"""sandbox-ai install: build or add what starts need, all of it, nothing, or a part - with the size shown first.

  sandbox-ai install --list [--kind KIND] [--json]   what there is, what is installed, what each costs
  sandbox-ai install ITEM... [--dry-run]             these (a preset: what it needs)
  sandbox-ai install --all [--groups G] [--only N] [--skip N] [--dry-run]    everything signed that is not installed yet
  sandbox-ai install --plan [--all | ITEM...] [--json]    what it would download and take on disk, and the free room

ITEM is KIND:NAME - image:AGENT (claude, codex ...), image:team, image:cairn, image:artex, image:browser, image:vpn,
image:tor; mcp:NAME or mcp:CATALOG:NAME (mcp:duckduckgo, mcp:hub:binwalk); toolchain:NAME[@VERSION] (toolchain:go,
toolchain:jdk@17); preset:ID (its agent's image, its MCP servers and toolchains); data:malicious-packages (the
package guard's copy of the known malicious packages: the signed copy when the release source publishes one, else
built from OSV's dumps - sandbox-ai packages update; first, as it is the quickest and what a start's guard needs).
KIND for --list and --all: images, mcp, toolchains, presets, data.

--all takes the groups images, mcp, toolchains and data (--groups images,mcp: only those; --only and --skip name
items by id or name: --only claude,codex, --skip team,android-sdk). Of the toolchains it takes the newest of each name
(--all-versions: every line of the catalog). It leaves out what needs a decision of yours: Tor Browser's image (build it
when you use it), an MCP server that has no signed image yet (built from its reviewed source, after a question) or
needs a secret (set it first), and anything under a license you did not accept - CodeQL, the Android SDK: they are
listed with the license, and --accept-license NAME says that YOU accept it (the command's own flag, asked nowhere
else). Nothing is accepted for you.

The size comes first: --plan (and the start of --all) say what the steps download and take on disk - the catalogs'
sizes for toolchains, an MCP server's rootfs archive times three, the images' estimates (install_plan.py; a built image
shows its real size) - and the free room where each goes: Podman's image store (for images and MCP servers; on a Mac
inside its machine) and the toolchain store; places on one disk are counted together. Where it does not fit there is a
warning, never a refusal: the human decides.

Each item runs the command that does it, one after the other: sandbox-ai build TARGET, sandbox-ai mcp add ENTRY,
sandbox-ai toolchain add NAME[@VERSION], sandbox-ai packages update. Their checks stay as they are: only entries of the
signed catalogs (an MCP server's image pulled by its digest, a toolchain's archive checked against its SHA-256). What is
installed already is skipped; one that fails stops none of the others; the end says what was installed, skipped,
failed (and why) and, after a cancel, what was not run - a second run does what is left.

--progress json says it as lines of standard error ({"event": "phase", ...} per step with its sizes, {"event":
"progress", "text": ...} for what the step prints, {"event": "done", ...} at the end; transfer_progress.parse reads them),
for the app and scripts; a child's output is read then, not shown, and it asks nothing. SIGTERM, SIGINT, SIGHUP (and a
closed standard error in that mode) end the step running with its process group: exit status 128 + the signal.

On another host: sandbox-ai hosts run HOST -- install ... (the app's Install window chooses the host).
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import threading

HERE = Path(__file__).resolve().parent
KINDS = ("images", "mcp", "toolchains", "presets", "data")
KIND_OF_PREFIX = {"image": "images", "mcp": "mcp", "toolchain": "toolchains", "preset": "presets", "data": "data"}
# The images of `sandbox-ai build` besides the agents', with what each is for; their names as the launcher, vpn.py,
# cairn.py, artex.py, browser.py and ssh_keys.py name them (tests/test_install_cmd.py keeps both the same).
OTHER_IMAGES = {"team": ("localhost/team-sandbox:latest", "Claude Code, Codex and OpenCode in one image (--with)"),
                "cairn": ("localhost/sandbox-ai-cairn:latest", "Cairn's board (--cairn)"),
                "artex": ("localhost/sandbox-ai-artex:latest", "ARTEX (--artex)"),
                "browser": ("localhost/sandbox-ai-browser:latest", "the sandbox's own browser (--browser)"),
                "torbrowser": ("localhost/sandbox-ai-torbrowser:latest",
                               "Tor Browser as the sandbox's browser (--browser torbrowser, with Tor)"),
                "vpn": ("localhost/sandbox-ai-vpn:latest", "WireGuard, OpenVPN, Mullvad, Tailscale (--vpn)"),
                "tor": ("localhost/sandbox-ai-tor:latest", "Tor (--vpn with a Tor profile)"),
                "ssh": ("localhost/sandbox-ai-ssh:latest", "the SSH keys' server (--ssh-key)")}
# What a preset's options need beside its agent: an image of its own.
OPTION_IMAGES = {"--cairn": "cairn", "--artex": "artex", "--browser": "browser"}
ITEM = re.compile(r"(image|mcp|toolchain|preset|data):[A-Za-z0-9][A-Za-z0-9_.@+:-]{0,127}")
READ_SECONDS = 180  # one listing (the catalogs are read over the network)

_launcher = None


def launcher():
    global _launcher
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_install", HERE / "agent_sandbox.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _launcher = loaded
    return _launcher


_plan = None


def plan_module():
    """install_plan.py: the size tables, the free space, the report of a plan."""
    global _plan
    if _plan is None:
        spec = importlib.util.spec_from_file_location("sandbox_install_plan", HERE / "install_plan.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _plan = loaded
    return _plan


def printable(text):
    return launcher().printable(str(text))


def own_command(*args):
    """argv of this sandbox-ai's ARGS (its own main.py, the same interpreter)."""
    # (launcher/main.py runs main.py from its cached bytecode: 6 ms of every command; a copy without it runs main.py)
    stub = HERE / "launcher" / "main.py"
    return [sys.executable, "-I", str(stub if stub.is_file() else HERE / "main.py"), *args]


def read_json(args, run=subprocess.run):
    """The JSON `sandbox-ai ARGS` prints, or (None, why) when it cannot be read."""
    try:
        result = run(own_command(*args), capture_output=True, text=True, timeout=READ_SECONDS,
                     stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, str(exc)
    if result.returncode != 0:
        said = (result.stderr or result.stdout or "").strip().splitlines()
        return None, said[-1] if said else f"exit status {result.returncode}"
    try:
        return json.loads(result.stdout), None
    except (ValueError, RecursionError):
        return None, "not JSON"


def present_images(run=subprocess.run):
    """{image name: size in bytes} of the images Podman has, or None (no Podman, no answer)."""
    if not shutil.which("podman"):
        return None
    try:
        result = run(["podman", "images", "--format", "json"], capture_output=True, text=True, timeout=60,
                     stdin=subprocess.DEVNULL)
        listed = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError):
        return None
    found = {}
    for entry in listed if isinstance(listed, list) else []:
        if isinstance(entry, dict):
            for name in entry.get("Names") or entry.get("names") or []:
                if isinstance(name, str):
                    found[name] = entry.get("Size") if isinstance(entry.get("Size"), int) else None
    return found


def item(kind, name, title, installed, size=None, note="", pending=False, every=True, command=None, needs=None,
         download=None, disk=None, where=None, estimate=False, license=None, latest=True, secret=False):
    """One thing that can be installed: KIND (image, mcp, toolchain, preset) and NAME make its id; INSTALLED True,
    False or None (not known); SIZE in bytes where known; EVERY: part of --all; COMMAND: the argv after sandbox-ai.
    What it costs where it is not installed yet: DOWNLOAD and DISK in bytes (None: not known; ESTIMATE: about), WHERE
    it goes (podman, toolchains, state); LICENSE {"name", "url", "accepted", "option"} of terms you accept before it is
    added; LATEST False: an older line of a toolchain (--all takes the newest of each name only); SECRET: it needs a
    secret of yours first."""
    return {"id": f"{kind}:{name}", "kind": KIND_OF_PREFIX[kind], "name": name, "title": title, "installed": installed,
            "size": size, "note": note, "pending": pending, "all": every and not pending, "command": command or [],
            "download": download, "disk": disk, "where": where, "estimate": bool(estimate),
            "license": license, "latest": bool(latest), "secret": bool(secret),
            **({"needs": list(needs)} if needs is not None else {})}


def image_row(target, title, name, present, note, command=None):
    """The row of one image: built (its real size) or not (the estimate of install_plan.IMAGE_SIZES); Tor Browser's
    only when asked."""
    have = None if present is None else name in present
    download, disk = plan_module().image_sizes(target)
    only_asked = target == "torbrowser"
    return item("image", target, title, have, present.get(name) if have else None,
                ("only when named: it downloads Tor Browser from archive.torproject.org (sandbox-ai build torbrowser)"
                 if only_asked else "") or note or "a build of several minutes",
                every=not only_asked, command=command or ["build", target],
                download=0 if have else download, disk=(present.get(name) if have else disk), where="podman",
                estimate=not have)


def image_items(present):
    l = launcher()
    rows = []
    note = "" if present is not None else "Podman is not installed or does not answer: not known whether it is built"
    for agent, title in l.AGENT_TITLES.items():
        rows.append(image_row(agent, f"{title}'s image", f"localhost/{agent}-sandbox:latest", present, note))
    for target, (name, what) in OTHER_IMAGES.items():
        rows.append(image_row(target, what, name, present, note))
    return rows


def license_of(terms, option=None):
    """{"name", "url", "accepted", "option"} of the terms a catalog entry says (mcp's terms or a toolchain's), or None
    (no terms, or terms that are malformed: those are shown as a refusal by the command that adds it)."""
    if not isinstance(terms, dict) or terms.get("error"):
        return None
    name = terms.get("name") or terms.get("title")
    if not isinstance(name, str) or not name:
        return None
    return {"name": printable(name)[:120], "url": printable(terms.get("url") or "")[:300],
            "accepted": bool(terms.get("accepted")), "option": option or terms.get("option")}


def mcp_items(catalog, defined):
    """The servers of the signed catalogs (CATALOG: `mcp catalog --json`), each name once (sandbox-ai's own catalog
    first); DEFINED: the names of the servers there are (`mcp list --json`)."""
    entries = [e for e in (catalog or {}).get("entries") or [] if isinstance(e, dict)]
    entries.sort(key=lambda e: (e.get("prefix") != "mcp", str(e.get("name"))))
    rows, seen = [], set()
    for entry in entries:
        name = entry.get("name")
        if not isinstance(name, str) or name in seen or entry.get("signature") != "good":
            continue  # signed things only: an unsigned or bad catalog's entries are not offered
        seen.add(name)
        prefix = entry.get("prefix") or "mcp"
        ref = name if prefix == "mcp" else f"{prefix}:{name}"
        pending = not entry.get("published")
        secrets = [str(v.get("name")) for v in entry.get("env") or [] if isinstance(v, dict) and v.get("required")]
        notes = []
        if pending:
            notes.append("pending: no signed image yet; built here from its reviewed source after a question "
                         "(sandbox-ai mcp add NAME --build), unsigned")
        if secrets:
            notes.append(f"needs {', '.join(secrets)}: set it first (sandbox-ai secrets set NAME)")
        have = name in defined
        download, disk = plan_module().mcp_sizes(entry.get("rootfs_size"))
        rows.append(item("mcp", ref, str(entry.get("title") or name), have, None,
                         "; ".join(notes) or "an image pulled by its digest", pending=pending,
                         every=not secrets, command=["mcp", "add", ref, *(["--build"] if pending else [])],
                         download=0 if have else download, disk=None if have else disk, where="podman",
                         estimate=not have, license=license_of(entry.get("terms")), secret=bool(secrets)))
    return rows


def unoffered_problems(label, catalog):
    """The problem lines of a toolchain CATALOG (`toolchain catalog --json`) whose toolchains are not offered: its
    signature cannot be verified (why, and that nothing of it is offered - audit 5 F2: 0 items and no word), and
    those it has only for other machines (audit 5 F3)."""
    catalog = catalog if isinstance(catalog, dict) else {}
    found = []
    rows = [e for e in catalog.get("toolchains") or [] if isinstance(e, dict)]
    if rows and not any(e.get("signed") for e in rows):
        said = catalog.get("signature_problem") or (
            f"its signature cannot be verified ({(catalog.get('signature') or {}).get('reason') or 'not signed'}): "
            "its toolchains are not offered")
        found.append(f"{label}: {said}")
    other = [e for e in catalog.get("elsewhere") or [] if isinstance(e, dict) and isinstance(e.get("name"), str)]
    if other:
        found.append(f"{label}: only for other machines than this one ({catalog.get('arch') or '?'}): "
                     + ", ".join(f"{e['name']} ({', '.join(map(str, e.get('arch') or []))})" for e in other))
    return [printable(text)[:600] for text in found]


def toolchain_items(catalog):
    """The toolchains of the signed catalog (CATALOG: `toolchain catalog --json`, the newest line of a name first):
    the download is the archive, the disk its archive and its files; a toolchain built here from its publisher's
    downloads (a recipe: the Android SDK) has no archive of ours, its files are the estimate."""
    rows, first = [], set()
    for entry in (catalog or {}).get("toolchains") or []:
        if not isinstance(entry, dict) or not entry.get("signed") or not isinstance(entry.get("toolchain"), str):
            continue
        spec = entry["toolchain"]
        requires = [str(r) for r in entry.get("requires") or []]
        size = entry.get("size") if isinstance(entry.get("size"), int) else None
        unpacked = entry.get("unpacked") if isinstance(entry.get("unpacked"), int) else None
        have = bool(entry.get("installed"))
        recipe = bool(entry.get("recipe"))
        latest = entry.get("name") not in first
        first.add(entry.get("name"))
        terms = entry.get("terms")
        if have:
            download, disk = 0, unpacked
        else:
            download = size or (unpacked if recipe else None)
            disk = (unpacked or 0) + (size or 0) if unpacked is not None or size else None
        rows.append(item("toolchain", spec, f"{entry.get('title') or entry.get('name')} {entry.get('version') or ''}"
                         .strip(), have, size,
                         "a download" + (f"; needs {', '.join(requires)} (added with it)" if requires else ""),
                         command=["toolchain", "add", spec], download=download, disk=disk, where="toolchains",
                         estimate=recipe and not have, latest=latest,
                         license=license_of(terms, terms.get("option") if isinstance(terms, dict) else None)))
    return rows


def option_values(options, name):
    """The values of the option NAME in a preset's OPTIONS ("--x v" or "--x=v"), placeholders ({...}) left out."""
    found = []
    for index, token in enumerate(options):
        if not isinstance(token, str):
            continue
        if token == name and index + 1 < len(options) and isinstance(options[index + 1], str):
            found.append(options[index + 1])
        elif token.startswith(name + "="):
            found.append(token.split("=", 1)[1])
    return [v for v in found if v and "{" not in v and not v.startswith("-")]


def preset_items(presets, by_id):
    """What each preset needs (BY_ID: the items above by id): its agent's image (one of its agents' is enough), the
    images of --cairn, --artex, --browser and of the agents --with or --helper, its MCP servers and its toolchains."""
    rows = []
    for preset in presets or []:
        if not isinstance(preset, dict) or not isinstance(preset.get("id"), str):
            continue
        options = [o for o in preset.get("options") or [] if isinstance(o, str)]
        agents = [a for a in preset.get("agents") or [] if isinstance(a, str)]
        needs = []
        images = [f"image:{a}" for a in agents if f"image:{a}" in by_id]
        if images:
            built = [i for i in images if by_id[i]["installed"]]
            needs.append(built[0] if built else images[0])
        for value in option_values(options, "--with") + option_values(options, "--helper"):
            needs += [f"image:{a}" for a in value.split(",") if f"image:{a}" in by_id]
        needs += [f"image:{OPTION_IMAGES[o]}" for o in OPTION_IMAGES if any(t == o or t.startswith(o + "=")
                                                                           for t in options)]
        if "torbrowser" in option_values(options, "--browser"):  # Tor Browser's image, not the other browsers'
            needs = [need for need in needs if need != "image:browser"] + ["image:torbrowser"]
        for ref in preset.get("mcp") or []:
            if isinstance(ref, str):
                prefix, _, name = ref.rpartition(":")
                for candidate in (f"mcp:{name}" if prefix in ("", "mcp") else f"mcp:{ref}", f"mcp:{name}"):
                    if candidate in by_id:
                        needs.append(candidate)
                        break
        needs += [f"toolchain:{v}" for v in option_values(options, "--toolchain") if f"toolchain:{v}" in by_id]
        needs = list(dict.fromkeys(needs))
        if not needs:
            continue
        missing = [by_id[n] for n in needs if not by_id[n]["installed"]]
        sizes = [m["size"] for m in missing if isinstance(m.get("size"), int)]
        rows.append(item("preset", preset["id"], str(preset.get("title") or preset["id"]),
                         None if any(by_id[n]["installed"] is None for n in needs) else not missing,
                         sum(sizes) if sizes else None, "", needs=needs,
                         every=not any(by_id[n]["pending"] or not by_id[n]["all"] for n in needs)))
    return rows


def packages_item(info):
    """The package guard's copy of the known malicious packages as an item (data:malicious-packages): built from
    the signed copy of the release source, else from OSV's dumps (sandbox-ai packages update); INFO: packages.status()."""
    return item("data", "malicious-packages", "the package guard's copy of the known malicious packages",
                bool(info.get("present")) and not info.get("problem"), None,
                "a download of OSV's dumps (some hundred MB, deleted after the build) unless the release source "
                "publishes the signed copy", command=["packages", "update"], where="state")


def toolchain_store():
    """The toolchain store's folder (toolchains.store()), or None where that module cannot be read."""
    try:
        spec = importlib.util.spec_from_file_location("sandbox_toolchains_for_install", HERE / "toolchains.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        return str(loaded.store())
    except Exception:  # noqa: BLE001 - only the place the free space is read at: install_plan's own default then
        return None


def free_space(run=subprocess.run):
    """The free bytes where Podman's store and the toolchain store are (install_plan.free_space); what cannot be read is
    not known (None), never an error: the numbers only advise."""
    try:
        return plan_module().free_space(run, toolchain_store())
    except Exception:  # noqa: BLE001 - advice only: the installation does not depend on it
        unknown = {"path": None, "free": None, "device": None}
        return {"podman": dict(unknown), "toolchains": dict(unknown)}


def listing(kinds=KINDS, run=subprocess.run, space=False):
    """{"items": [...], "problems": [...]}: what can be installed here, each with its state (item()); SPACE: and
    "space", the free room where it goes (free_space())."""
    problems, rows = [], []
    if "images" in kinds or "presets" in kinds:
        rows += image_items(present_images(run))
    if "mcp" in kinds or "presets" in kinds:
        catalog, why = read_json(["mcp", "catalog", "--json"], run)
        if why:
            problems.append(f"MCP catalogs: {why}")
        defined, why = read_json(["mcp", "list", "--json"], run)
        names = {d.get("name") for d in defined or [] if isinstance(d, dict)}
        rows += mcp_items(catalog, names)
        problems += [f"MCP catalogs: {p}" for p in (catalog or {}).get("problems") or [] if isinstance(p, str)]
        # (the published catalogs - sandbox-ai's own and the hub - when theirs cannot be verified; a catalog of your
        # own is unsigned by its nature: not said. Never silently left out: audit 5 F2)
        unsigned = sorted({str(e.get("prefix") or "mcp") for e in (catalog or {}).get("entries") or []
                           if isinstance(e, dict) and e.get("signature") != "good"
                           and (e.get("prefix") or "mcp") in ("mcp", "hub")})
        if unsigned:
            problems.append(f"MCP catalogs: {', '.join(unsigned)}: not verified as signed - their servers are not "
                            "offered here (sandbox-ai mcp catalog says why)")
    if "toolchains" in kinds or "presets" in kinds:
        catalog, why = read_json(["toolchain", "catalog", "--json"], run)
        if why:
            problems.append(f"toolchain catalog: {why}")
        rows += toolchain_items(catalog)
        problems += unoffered_problems("toolchain catalog", catalog)
    if "data" in kinds:
        try:
            rows.append(packages_item(read_json(["packages", "status", "--json"], run)[0] or {}))
        except Exception as exc:  # noqa: BLE001 - the other items are still listed
            problems.append(f"packages: {exc}")
    if "presets" in kinds:
        presets, why = read_json(["presets", "list", "--json"], run)
        if why:
            problems.append(f"presets: {why}")
        rows += preset_items(presets, {r["id"]: r for r in rows})
    return {"items": [r for r in rows if r["kind"] in kinds], "problems": [str(p) for p in problems],
            **({"space": free_space(run)} if space else {})}


def size_text(size):
    if not isinstance(size, int):
        return "-"
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1000 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1000
    return "-"


def state_text(row):
    return "pending" if row["pending"] and not row["installed"] else \
        {True: "installed", False: "-", None: "?"}[row["installed"]]


def show_listing(found, out=print):
    """install --list: each kind a section, its items a table (the state in its colour, the size right-aligned)."""
    t = launcher_textout()
    for kind in KINDS:
        rows = [r for r in found["items"] if r["kind"] == kind]
        if not rows:
            continue
        said = [r["note"] if r["kind"] != "presets" else "needs " + ", ".join(r.get("needs") or []) for r in rows]
        common, notes = common_notes(said) if kind != "presets" else ([], said)  # (a preset's needs are its own)
        t.section(kind, out)
        for part in common:  # (said once, not on every row; cli review R5)
            for line in t.fit("  " + printable(part)):
                out(t.style(line, "muted"))
        table = []
        for r, note in zip(rows, notes):
            size = size_text(r["size"]) if r["size"] is not None or not r.get("disk") or r["installed"] else \
                "~" + size_text(r["disk"])
            table.append([printable(r["id"]), t.state(state_text(r)), size,
                          printable(r["title"]) + (f" - {printable(note)}" if note else "")])
        t.grid(["ID", "STATE", "SIZE", "WHAT"], table, right=(2,), out=out)
        if any(SECRET_FIRST in str(note) for note in said):
            out("  " + t.style("set a secret first: sandbox-ai secrets set NAME", "muted"))
        out("")
    for problem in found["problems"]:
        out(t.style(f"note: {printable(problem)}", "muted"))


SECRET_FIRST = ": set it first (sandbox-ai secrets set NAME)"


def common_notes(notes):
    """(the parts of NOTES - "a; b" - that most of them share, NOTES without those parts): install --list says a
    part every row has ("Podman ... not known whether it is built", "an image pulled by its digest", "a download")
    once under its heading, and the secrets' hint once below the table (cli review R5: on 70 rows each)."""
    split = [[part for part in str(note or "").split("; ") if part] for note in notes]
    counts = {}
    for parts in split:
        for part in dict.fromkeys(parts):
            counts[part] = counts.get(part, 0) + 1
    common = [part for part, count in counts.items() if count >= 3 and count * 2 > len(notes)]
    return common, ["; ".join(part.replace(SECRET_FIRST, "") for part in parts if part not in common)
                    for parts in split]


def launcher_textout():
    """textout.py (the tables), loaded once."""
    return plan_module().textout()


def bare_name(row):
    """The name of a row without its catalog or line: binwalk of hub:binwalk, go of go@1.26."""
    bare = row["name"].rsplit(":", 1)[-1]
    return bare.split("@", 1)[0] if row["kind"] == "toolchains" else bare


def names_of(row):
    """The names a row answers to in --only, --skip and --accept-license: its id, its name, and the bare name (an MCP
    server of any catalog, a toolchain of any line)."""
    return {row["id"], row["name"], bare_name(row)}


def license_why(row):
    """What stands in the way of an item whose license is not accepted yet (a sentence), else None."""
    terms = row.get("license")
    if not terms or terms.get("accepted"):
        return None
    return (f"under {terms['name']} ({terms['url']}), which you accept yourself: sandbox-ai install --accept-license "
            f"{bare_name(row)}")


def accepted_command(row):
    """The row's command with the flag that says the human accepted its license."""
    option = "--accept-terms" if row["kind"] == "mcp" else (row["license"].get("option") or "")
    return [*row["command"], *([option] if option else [])]


def plan(found, wanted, every=False, kinds=KINDS, only=(), skip=(), all_versions=False, accept=()):
    """(steps, skipped, unknown): STEPS [(id, argv after sandbox-ai)] for WANTED (ids; a preset: what it needs) or,
    EVERY, each item of KINDS that --all takes (ONLY: of these only the named; SKIP: not the named; names by id or
    name), in the order images, toolchains, MCP servers; SKIPPED [(id, why)]. Of the toolchains --all takes the newest
    of each name (ALL_VERSIONS: every line). An item under a license is a step only when ACCEPT names it (or the
    license was accepted before): the command then gets its own flag. UNKNOWN: the names no item answers to."""
    rows = found["items"]
    by_id = {r["id"]: r for r in rows}
    only, skip, accept = ([str(n) for n in names] for names in (only, skip, accept))
    unknown = [w for w in wanted if w not in by_id]
    for names, licensed in ((only, False), (skip, False), (accept, True)):
        unknown += [n for n in names if n not in unknown and not any(n in names_of(r) and (r.get("license") or not
                                                                                           licensed) for r in rows)]
    if every:
        chosen = [r["id"] for r in rows if r["kind"] in kinds and r["kind"] != "presets"
                  and (not only or names_of(r) & set(only))]
    else:
        chosen = [w for w in wanted if w in by_id]
    expanded = []
    for name in chosen:
        expanded += by_id[name].get("needs") or [] if by_id[name]["kind"] == "presets" else [name]
    order = {"images": 0, "toolchains": 1, "mcp": 2, "data": -1}
    steps, skipped = [], {}
    for name in sorted(dict.fromkeys(expanded), key=lambda n: order.get(by_id[n]["kind"], 3)):
        row = by_id[name]
        said = names_of(row)
        taken = bool(said & set(accept))
        if every and said & set(skip):
            skipped[name] = "skipped by --skip"
        elif row["installed"]:
            if row["all"] or not every:
                skipped[name] = "installed already"
        elif every and row["kind"] == "toolchains" and not row["latest"] and not all_versions and name not in only:
            skipped[name] = "an older line: only with --all-versions"
        elif license_why(row) and not taken:
            skipped[name] = license_why(row)
        elif every and not row["all"] and not (taken and row.get("license") and not row.get("secret")):
            skipped[name] = row["note"]
        else:
            steps.append((name, accepted_command(row) if taken and license_why(row) else row["command"]))
    return steps, list(skipped.items()), unknown


def report(found, steps, skipped, space):
    """The plan as the JSON of --plan: the steps with their sizes, the totals, the free room, the warnings."""
    return plan_module().report(found["items"], steps, skipped, space)


class Cancelled(Exception):
    """A signal (or a closed progress stream) ended the installation: args[0] is the signal's number."""


CHILDREN = []  # the processes of the steps running now (on_signal ends them with their group)


def end_group(child):
    """End CHILD's process group: politely, then for good."""
    for number in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(child.pid, number)
        except OSError:
            break
        try:
            child.wait(5)
            return
        except subprocess.TimeoutExpired:
            continue


def on_signal(number, frame):
    """The handler of SIGTERM, SIGINT and SIGHUP while steps run: the steps' processes end, Cancelled is raised."""
    for child in list(CHILDREN):
        end_group(child)
    raise Cancelled(number)


def run_captured(argv, on_line):
    """(exit status, last line) of ARGV run in a process group of its own, standard input closed, its output (both
    streams) handed to ON_LINE(line) as it comes. Whatever raises (a cancel) ends it with its group."""
    child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             start_new_session=True, text=True, errors="replace")
    CHILDREN.append(child)
    last = ""
    try:
        for line in child.stdout:
            line = line.rstrip("\n")
            if line.strip():
                last = line
            on_line(line)
        return child.wait(), last
    except BaseException:
        end_group(child)
        raise
    finally:
        CHILDREN.remove(child)
        child.stdout.close()


def say_event(event, **fields):
    """One line of --progress json on standard error: {"event": ..., "phase": ...} (transfer_progress.parse reads it).
    A stream nobody reads any more is a cancel."""
    try:
        sys.stderr.write(json.dumps({"event": event, **fields}) + "\n")
        sys.stderr.flush()
    except (OSError, ValueError) as exc:
        raise Cancelled(signal.SIGPIPE) from exc


def short(text, limit=300):
    return printable(text)[:limit]


def install(steps, out=print, call=subprocess.call, rows=None, json_progress=False, capture=None, outcome=None,
            quiet=False):
    """Run each step's command, one after the other; one that fails stops none of the others. (installed, failed) ids.
    In a terminal (default) the command is run there, its questions asked there; JSON_PROGRESS: standard error gets
    the events of say_event, CAPTURE(argv, on_line) -> (status, last line) runs the command with its output read and
    no question asked. ROWS: the items by id (their sizes go into the events). OUTCOME, a dict, is filled with "why"
    {failed id: why}, "cancelled" (signal number or None) and "not_run" (ids). QUIET: no line per step."""
    done, failed = [], []
    outcome = outcome if outcome is not None else {}
    outcome.update(why={}, cancelled=None, not_run=[])
    capture = capture or run_captured
    total = len(steps)
    try:  # (around the whole loop: a signal's handler raises wherever the program is, between two steps too)
        for number, (name, argv) in enumerate(steps, 1):
            row = (rows or {}).get(name) or {}
            shown = {"step": number, "steps": total, "id": name}
            if json_progress:
                say_event("phase", phase="installing", group=row.get("kind"), text=short(row.get("title") or name),
                          download=row.get("download"), disk=row.get("disk"), estimate=bool(row.get("estimate")),
                          **shown)
            elif not quiet:
                out(f"sandbox-ai install: [{number}/{total}] {name}: sandbox-ai {' '.join(argv)}")
            sys.stdout.flush()
            why = ""
            try:
                if json_progress:
                    status, last = capture(own_command(*argv), lambda line: say_event(
                        "progress", phase="installing", text=short(line), **shown))
                    why = short(last)
                else:
                    status = call(own_command(*argv))
            except OSError as exc:
                status, why = 1, short(exc)
                if not json_progress:
                    out(f"sandbox-ai install: {name}: {printable(exc)}")
            if status != 0:
                outcome["why"][name] = why or f"exit status {status}"
            (done if status == 0 else failed).append(name)
            if json_progress:
                say_event("progress", phase="installing", state="done" if status == 0 else "failed",
                          ok=status == 0, text="done" if status == 0 else outcome["why"][name], **shown)
            elif not quiet:
                out(f"sandbox-ai install: [{number}/{total}] {name}: " + ("done" if status == 0 else
                                                                          f"failed (exit status {status})"))
    except Cancelled as exc:
        outcome.update(cancelled=exc.args[0] if exc.args else signal.SIGTERM,
                       not_run=[n for n, _ in steps if n not in done and n not in failed])
    return done, failed


def signalled(function):
    """FUNCTION() with SIGTERM, SIGINT and SIGHUP ending the steps (on_signal) - only in the main thread, which is
    where Python delivers them."""
    if threading.current_thread() is not threading.main_thread():
        return function()
    numbers = [getattr(signal, name) for name in ("SIGTERM", "SIGINT", "SIGHUP") if hasattr(signal, name)]
    saved = {number: signal.signal(number, on_signal) for number in numbers}
    try:
        return function()
    finally:
        for number, handler in saved.items():
            signal.signal(number, handler)


def signal_name(number):
    try:
        return signal.Signals(number).name
    except ValueError:
        return f"signal {number}"


def help_style(prog):
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai install", formatter_class=help_style, allow_abbrev=False,
                                description="Build or add what starts need - agent images, MCP servers of the "
                                            "signed catalogs, toolchains, what a preset needs: all of it, nothing, "
                                            "or a part, through sandbox-ai build, mcp add and toolchain add - with "
                                            "the download and disk size shown first.",
                                epilog="\n\n".join(__doc__.split("\n\n")[1:5]))
    p.add_argument("items", nargs="*", metavar="ITEM",
                   help="KIND:NAME - image:claude, mcp:duckduckgo, mcp:hub:binwalk, toolchain:go, toolchain:jdk@17, "
                        "preset:python, data:malicious-packages")
    p.add_argument("-l", "--list", action="store_true", help="what there is, whether it is installed, its size")
    p.add_argument("-a", "--all", action="store_true",
                   help="everything signed not installed yet (not: Tor Browser's image, pending MCP servers, those "
                        "that need a secret, anything under a license you did not accept)")
    p.add_argument("-p", "--plan", action="store_true",
                   help="what it would download and take on disk, and the free room where it goes; nothing is run "
                        "(of ITEM... or, without, of --all)")
    p.add_argument("-g", "--groups", action="append", default=[], metavar="LIST",
                   help="with --all or --plan: only these groups of " + ", ".join(plan_module().GROUPS)
                        + " (comma-separated)")
    p.add_argument("-k", "--kind", action="append", choices=KINDS, default=[],
                   help="only this kind with --list or --all; repeatable")
    p.add_argument("--only", action="append", default=[], metavar="NAMES",
                   help="with --all or --plan: only these items, by id or name (claude,codex,go; comma-separated)")
    p.add_argument("--skip", action="append", default=[], metavar="NAMES",
                   help="with --all or --plan: not these items, by id or name (comma-separated)")
    p.add_argument("--all-versions", action="store_true",
                   help="with --all or --plan: every line of each toolchain, not only the newest")
    p.add_argument("--accept-license", action="append", default=[], metavar="NAMES",
                   help="YOU accept the license of these items (CodeQL, the Android SDK; comma-separated): they are "
                        "installed with the command's own flag; without it they are only listed")
    p.add_argument("--progress", choices=("text", "none", "json"), default="text", metavar="MODE",
                   help="text (default: a line per step, the commands' own output), none (only the summary) or "
                        "json (events on standard error for programs; the commands' output is read, they ask "
                        "nothing)")
    p.add_argument("-n", "--dry-run", action="store_true", help="say the commands, run none")
    p.add_argument("-j", "--json", action="store_true", help="with --list, --plan or --dry-run: as JSON, for programs")
    return p


def names_list(values):
    return [name for value in values for name in value.split(",") if name]


def licenses_asked(found, skipped, read=None):
    """The names of the items in SKIPPED that wait for a license you accept yourself (license_why), each asked here -
    its license named, No first (dead-end round 9: the line was `sandbox-ai install --accept-license NAME`). Only
    what was said yes to; READ: the answers (tests)."""
    rows, accepted = {row["id"]: row for row in found["items"]}, []
    for name, _ in skipped:
        row = rows.get(name) or {}
        terms = row.get("license")
        if not terms or terms.get("accepted"):
            continue
        question = (f"{name} is under {terms['name']} ({terms['url']}), which you accept yourself. Accept it and "
                    "install it? [y/N] ")
        try:
            typed = read(question) if read else input(f"sandbox-ai install: {question}")
        except EOFError:
            typed = ""
        if str(typed).strip().lower() in ("y", "yes", "j", "ja"):
            accepted.append(bare_name(row))
    return accepted


def main(argv, out=print, run=subprocess.run, call=subprocess.call, capture=None, read=None, terminal=None):
    args = parser().parse_args(argv)
    groups = names_list(args.groups)
    every = args.all or (args.plan and not args.items)
    if sum((bool(args.list), bool(every), bool(args.items))) != 1:
        print("sandbox-ai install: give one of --list, --all, --plan or the items (KIND:NAME)", file=sys.stderr)
        return 2
    wrong = [g for g in groups if g not in plan_module().GROUPS]
    if wrong:
        print(f"sandbox-ai install: not a group: {printable(wrong[0])} (one of {', '.join(plan_module().GROUPS)})",
              file=sys.stderr)
        return 2
    narrowing = [word for word, given in (("--groups", groups), ("--only", args.only), ("--skip", args.skip),
                                          ("--all-versions", args.all_versions)) if given]
    if narrowing and not every:
        print(f"sandbox-ai install: {narrowing[0]} goes with --all or --plan (without items)", file=sys.stderr)
        return 2
    kinds = tuple(dict.fromkeys([*groups, *args.kind])) or KINDS
    bad = [i for i in args.items if not ITEM.fullmatch(i)]
    if bad:
        print(f"sandbox-ai install: {printable(bad[0])} is no KIND:NAME (image:claude, mcp:duckduckgo, "
              "toolchain:go, preset:python)", file=sys.stderr)
        return 2
    wanted_kinds = kinds if not args.items else tuple(dict.fromkeys(
        KIND_OF_PREFIX[i.split(":", 1)[0]] for i in args.items)) + (("images", "mcp", "toolchains")
                                                                     if any(i.startswith("preset:") for i in args.items)
                                                                     else ())
    found = listing(wanted_kinds if not args.list else kinds, run, space=args.list and args.json)
    if args.list:
        if args.json:
            out(json.dumps(found, indent=1))
        else:
            show_listing(found, out)
        return 0
    steps, skipped, unknown = plan(found, args.items, every=every, kinds=kinds, only=names_list(args.only),
                                   skip=names_list(args.skip), all_versions=args.all_versions,
                                   accept=names_list(args.accept_license))
    if unknown:
        print(f"sandbox-ai install: not known here: {printable(', '.join(unknown))} (sandbox-ai install --list)",
              file=sys.stderr)
        return 2
    json_progress = args.progress == "json" and not args.dry_run and not args.plan
    asking = (sys.stdin.isatty() and sys.stdout.isatty()) if terminal is None else terminal
    if skipped and asking and not (json_progress or args.dry_run or args.plan or args.json):
        more = licenses_asked(found, skipped, read)
        if more:
            steps, skipped, unknown = plan(found, args.items, every=every, kinds=kinds, only=names_list(args.only),
                                           skip=names_list(args.skip), all_versions=args.all_versions,
                                           accept=[*names_list(args.accept_license), *more])
    wanted_space = args.plan or args.dry_run and args.json or not args.dry_run and not json_progress
    shown = report(found, steps, skipped, free_space(run) if wanted_space else {})
    if args.plan or args.dry_run and args.json:
        if args.json:
            out(json.dumps({**shown, "problems": found["problems"]}, indent=1))
            return 0
        if args.plan:
            for problem in found["problems"]:
                out(f"sandbox-ai install: note: {printable(problem)}")
            for line in plan_module().lines(shown):
                out(line)
            return 0
    if args.dry_run:
        for name, argv_ in steps:
            out(f"{name}: sandbox-ai {' '.join(argv_)}")
        for name, why in skipped:
            out(f"{name}: skipped ({printable(why)})")
        return 0
    if not json_progress:
        for problem in found["problems"]:
            out(f"sandbox-ai install: note: {printable(problem)}")
        for line in plan_module().lines(shown, items=False, skipped=False):  # (the size first, then the steps)
            out(line)
    outcome = {}
    rows = {r["id"]: r for r in found["items"]}
    done, failed = signalled(lambda: install(steps, out, call, rows, json_progress, capture, outcome,
                                             quiet=args.progress == "none"))
    cancelled, why = outcome.get("cancelled"), outcome.get("why") or {}
    if cancelled:
        out(f"sandbox-ai install: cancelled ({signal_name(cancelled)}): what ran stays, the rest was not started")
    out(f"sandbox-ai install: {len(done)} installed, {len(skipped)} skipped, {len(failed)} failed"
        + (f": {', '.join(failed)}" if failed else ""))
    for name in failed:
        out(f"  failed {name}: {printable(why.get(name) or 'failed')}")
    for name in outcome.get("not_run") or []:
        out(f"  not run {name}: cancelled")
    for name, reason in skipped:
        out(f"  skipped {name}: {printable(reason)}")
    if failed or cancelled:
        out("sandbox-ai install: run it again to do what is left (what is installed is skipped)")
    if json_progress:
        try:
            say_event("done", phase="done", ok=not failed and not cancelled, done=done, cancelled=bool(cancelled),
                      failed=[{"id": n, "why": short(why.get(n) or "failed")} for n in failed],
                      skipped=[{"id": n, "why": short(w)} for n, w in skipped], not_run=outcome.get("not_run") or [])
        except Cancelled:
            pass
    return 128 + cancelled if cancelled else 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
