#!/usr/bin/env python3
"""sandbox-ai update --all: everything this machine runs brought up to date, in one go.

  sandbox-ai update --all [--yes] [--dry-run] [--json] [--newest] [--no-restart] [--hosts [HOST,...|all]]

What it does, in this order (the plan is shown first, then asked once; --yes: not asked; --dry-run: the plan only):
  1. sandbox-ai   the newest signed release (what `sandbox-ai update` installs: updates.install_now, checked in
                  full). Once it is installed, the NEW version runs the steps that follow (this process is replaced
                  by the installation's own command): the images are built from the new version's Containerfiles,
                  the catalogs read by the new version's code - an old process that went on would build what the
                  new version calls outdated at once. A copy that does not replace itself (a git checkout, a system
                  installation of root's) is said and left; the other steps run all the same.
  2. catalogs     read now, each signature checked (outdated.refresh); the MCP servers and toolchains installed
                  here, and the Burp jar, taken (outdated.apply: mcp update, toolchain update)
  3. images       ONLY those in use on this machine: built here AND named by a start that runs or is kept - its
                  agent's image, its variant (--image-variant), the team image (--with), a helper's, the browser's
                  (--browser), ARTEX, Cairn, the SSH key's, the VPN's or Tor's. An agent's image or a variant only
                  when a rebuild is advised (sandbox-ai images: rebuild, base rebuilt, extension changed), at the
                  release sandbox-ai reviewed; --newest: Claude Code, Codex, OpenCode and team at the newest npm
                  release instead (then always). The browser images always, without the build cache: browsers are
                  always the newest. ARTEX when its patches changed. team, cairn, ssh, vpn and tor carry no mark of
                  what they were built from: built again (Podman reuses every layer that did not change).
                  Never `build all`; an image nobody uses, or one not built here, is left.
  4. hosts        --hosts: the same on those hosts - their own signed update (sandbox-ai hosts update), then their
                  own `sandbox-ai update --all` (sandbox-ai hosts run); their sessions join the one restart question
  5. restart      last, so that it is asked once for this machine and the hosts: the running sessions whose
                  containers still run an image that was built again since are listed and asked about (--yes:
                  restarted unasked; --no-restart: left): sandbox-ai resume NAME --restart. MCP server instances on
                  an older image are restarted with them (sandbox-ai mcp restart).

A step that fails is said, errors first, and the steps that do not depend on it still run; the end says what was
updated, what failed and what was left, and the exit status is 1 when anything failed. --json (with --yes or
--dry-run): the plan and the result as one JSON document on standard output, the progress on standard error.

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

HERE = Path(__file__).resolve().parent
AFTER = "SANDBOX_AI_UPDATE_ALL_AFTER"   # set for the new version this run was handed to: the version before
STALE = {"rebuild": "sandbox-ai builds it from other files now", "base-changed": "its base image was rebuilt",
         "outdated": "its extension changed"}
NEWEST = ("claude", "codex", "opencode")          # build --newest applies to these (and team)
PARTS = {"cairn": "localhost/sandbox-ai-cairn:latest", "artex": "localhost/sandbox-ai-artex:latest",
         "browser": "localhost/sandbox-ai-browser:latest", "torbrowser": "localhost/sandbox-ai-torbrowser:latest",
         "ssh": "localhost/sandbox-ai-ssh:latest", "vpn": "localhost/sandbox-ai-vpn:latest",
         "tor": "localhost/sandbox-ai-tor:latest"}
BROWSERS = ("browser", "torbrowser")
ORDER = ("agent", "variant", "team", "cairn", "artex", "browser", "torbrowser", "ssh", "vpn", "tor")
BUILD_TIMEOUT = 4 * 3600
HOST_TIMEOUT = 6 * 3600
HOSTS_AT_ONCE = 8  # --hosts: the hosts whose plans are asked side by side (as hosts list asks them)
YES = ("y", "yes", "j", "ja")


def load_module(name):
    alias = f"sandbox_ai_{name}_for_update_all"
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


# -- which images are in use ------------------------------------------------------------------------------------------

def option_values(words, name):
    """The values of the option NAME in WORDS (--name VALUE, --name=VALUE; "" when it stands alone)."""
    found = []
    for index, word in enumerate(words):
        head, equals, tail = word.partition("=")
        if head != name:
            continue
        if equals:
            found.append(tail)
        elif index + 1 < len(words) and not words[index + 1].startswith("-"):
            found.append(words[index + 1])
        else:
            found.append("")
    return found


def all_options(record, preset_options=None, canonical=None):
    """A start's saved options with those of its presets (--preset NAME), each option in its long form."""
    words = [word for word in record.get("options") or [] if isinstance(word, str)]
    if "--" in words:
        words = words[:words.index("--")]
    canonical = canonical or (lambda word: word)
    words = [canonical(word) for word in words]
    for name in [value for value in option_values(words, "--preset") if value]:
        try:
            more = preset_options(name) if preset_options else []
        except Exception:  # noqa: BLE001 - a preset that is gone or damaged names no image
            more = []
        words += [canonical(word) for word in more or [] if isinstance(word, str)]
    return words


def used_targets(records, preset_options=None, vpn_target=None, canonical=None, team_image=None, agents=None):
    """What the starts RECORDS ([{"name", "agent", "options", "state", "browser_chosen"}]: running or kept) use, as
    build targets: [{"kind" (agent, variant, team, or a part's name), "target", "image", "with" (team: its layer
    agents), "used_by": [names], "running": [names]}], each once, in the order they are built. An image given with
    --image that is none of sandbox-ai's own is not one a build of sandbox-ai makes: left out."""
    found = {}

    def use(kind, target, image, record, **more):
        entry = found.setdefault((kind, target), {"kind": kind, "target": target, "image": image, **more,
                                                  "used_by": [], "running": []})
        name = str(record.get("name") or "?")
        if name not in entry["used_by"]:
            entry["used_by"].append(name)
        if record.get("state") in ("running", "paused", "orphaned") and name not in entry["running"]:
            entry["running"].append(name)

    def team_name(members):
        try:
            return team_image(members) if team_image else None
        except (ValueError, TypeError):
            return None
    for record in records:
        agent = record.get("agent")
        if not isinstance(agent, str) or (agents is not None and agent not in agents):
            continue
        words = all_options(record, preset_options, canonical)
        withs = [name.strip() for value in option_values(words, "--with") for name in value.split(",")
                 if name.strip()]
        variants = [value for value in option_values(words, "--image-variant") if value]
        images = [value for value in option_values(words, "--image") if value]
        if images:
            named = images[-1] if "/" in images[-1] else f"localhost/{images[-1]}"
            named = named if ":" in named.rsplit("/", 1)[-1] else f"{named}:latest"
            if named == f"localhost/{agent}-sandbox:latest":
                use("agent", agent, named, record)
            elif named.startswith(f"localhost/{agent}-sandbox-") and named.endswith(":latest"):
                variant = named[len(f"localhost/{agent}-sandbox-"):-len(":latest")]
                use("variant", f"{variant}@{agent}", named, record, variant=variant, agent=agent)
            elif named.startswith("localhost/team-") and named.endswith("-sandbox:latest"):
                layers = [] if named == "localhost/team-sandbox:latest" else \
                    named[len("localhost/team-"):-len("-sandbox:latest")].split("-")
                use("team", "team", "localhost/team-sandbox:latest", record)
                found[("team", "team")].setdefault("with", [])
                if layers and layers not in found[("team", "team")]["with"]:
                    found[("team", "team")]["with"].append(layers)
        elif variants:
            variant = variants[-1]
            use("variant", f"{variant}@{agent}", f"localhost/{agent}-sandbox-{variant}:latest", record,
                variant=variant, agent=agent)
        elif withs:
            image = team_name([agent, *withs]) or "localhost/team-sandbox:latest"
            use("team", "team", "localhost/team-sandbox:latest", record)
            entry = found[("team", "team")]
            entry.setdefault("with", [])
            layers = [] if image == "localhost/team-sandbox:latest" else \
                image[len("localhost/team-"):-len("-sandbox:latest")].split("-")
            if layers and layers not in entry["with"]:
                entry["with"].append(layers)
        else:
            use("agent", agent, f"localhost/{agent}-sandbox:latest", record)
        for helper in [value for value in option_values(words, "--helper") if value]:
            if agents is None or helper in agents:
                use("agent", helper, f"localhost/{helper}-sandbox:latest", record)
        browsers = option_values(words, "--browser")
        chosen = record.get("browser_chosen")
        if not browsers and isinstance(chosen, dict) and isinstance(chosen.get("kind"), str):
            browsers = [chosen["kind"]]
        for kind in browsers:
            part = "torbrowser" if kind == "torbrowser" else "browser"
            use(part, part, PARTS[part], record)
        for option, part in (("--artex", "artex"), ("--cairn", "cairn")):
            if option in words:
                use(part, part, PARTS[part], record)
        if [value for value in option_values(words, "--ssh-key") if value]:
            use("ssh", "ssh", PARTS["ssh"], record)
        for profile in [value for value in option_values(words, "--vpn") if value]:
            try:
                parts = [vpn_target(profile)] if vpn_target else ["vpn", "tor"]
            except Exception:  # noqa: BLE001 - a profile that is gone: either image may be its
                parts = ["vpn", "tor"]
            for part in parts:
                if part in ("vpn", "tor"):
                    use(part, part, PARTS[part], record)

    def rank(entry):
        return (ORDER.index(entry["kind"]) if entry["kind"] in ORDER else len(ORDER), entry["target"])
    return sorted(found.values(), key=rank)


def image_plan(used, rows, present, newest=False, artex_stale=None, variant_name=None):
    """(build, left) for the targets USED: ROWS are images.images()' (the agents' images and the variants: present,
    status), PRESENT(image) says whether a part's image is built here. BUILD: [{"target", "kind", "label", "args"
    (of sandbox-ai build), "why", "used_by", "running", "image"}]; LEFT: [{"target", "why", "used_by"}]."""
    by_target = {}
    for row in rows or []:
        by_target[(row.get("target"), row.get("agent"))] = row
    build, left = [], []

    def take(entry, label, args, why):
        build.append({"target": entry["target"], "kind": entry["kind"], "label": label, "args": list(args),
                      "why": why, "used_by": entry["used_by"], "running": entry["running"],
                      "image": entry["image"]})

    def leave(entry, label, why):
        left.append({"target": entry["target"], "label": label, "why": why, "used_by": entry["used_by"]})
    for entry in used:
        kind, target = entry["kind"], entry["target"]
        if kind in ("agent", "variant"):
            agent = entry.get("agent", target)
            name = entry.get("variant", target)
            row = by_target.get((name, agent))
            if row is None or not row.get("present"):
                leave(entry, target, "not built here")
                continue
            shown = (variant_name(name, agent) if variant_name else target) if kind == "variant" else target
            args = ["--variant", shown] if kind == "variant" else [target]
            fresh = newest and kind == "agent" and target in NEWEST
            if row.get("status") in STALE:
                take(entry, shown, (["--newest"] if fresh else []) + args, STALE[row["status"]])
            elif fresh:
                take(entry, shown, ["--newest", *args], "the newest release (--newest)")
            elif row.get("status") == "invalid":
                leave(entry, shown, "its extension has errors (sandbox-ai images check)")
            else:
                leave(entry, shown, "current")
            continue
        if not present(entry["image"]):
            leave(entry, target, "not built here")
            continue
        if kind == "team":
            layers = ["+".join(group) for group in entry.get("with") or []]
            label = "team" + (f" (with {', '.join(layers)})" if layers else "")
            take(entry, label, (["--newest"] if newest else []) + ["team"],
                 "the newest releases (--newest)" if newest else "built again (unchanged layers are reused)")
        elif kind in BROWSERS:
            take(entry, target, [target, "--no-cache"], "always the newest browser")
        elif kind == "artex":
            if artex_stale is None or artex_stale():
                take(entry, target, [target], "its patches or pinned build changed")
            else:
                leave(entry, target, "current")
        else:
            take(entry, target, [target], "built again (unchanged layers are reused)")
    return build, left


def old_containers(containers, images):
    """{pod name: [image name]} of the running CONTAINERS (podman ps --format json) whose image name now belongs to
    another image than the one they run (IMAGES: podman images --format json)."""
    now = {}
    for image in images or []:
        if not isinstance(image, dict):
            continue
        ident = str(image.get("Id") or image.get("id") or "")
        for name in image.get("Names") or image.get("names") or []:
            now[str(name)] = ident
    found = {}
    for container in containers or []:
        if not isinstance(container, dict) or container.get("IsInfra"):
            continue
        pod, name = container.get("PodName") or container.get("Pod"), str(container.get("Image") or "")
        runs = str(container.get("ImageID") or "")
        current = now.get(name) or now.get(f"{name}:latest")
        if not pod or not current or not runs:
            continue
        if not (current.startswith(runs) or runs.startswith(current)):
            found.setdefault(str(pod), [])
            if name not in found[str(pod)]:
                found[str(pod)].append(name)
    return found


def old_sessions(entries, containers, images):
    """[{"name", "kind", "images", "restartable"}] of the running starts ENTRIES (starts.entries) with a container on
    an image built again since. RESTARTABLE: a session (sandbox-ai resume NAME --restart); a run in a terminal of its
    own is its human's to start again."""
    old = old_containers(containers, images)
    found = []
    for entry in entries or []:
        if entry.get("kind") == "mcp" or entry.get("state") not in ("running", "paused"):
            continue
        names = old.get(entry.get("pod") or "")
        if names:
            found.append({"name": entry["name"], "kind": entry.get("kind"), "images": names,
                          "restartable": entry.get("kind") == "session" and bool(entry.get("directory"))})
    return found


# -- this machine (what a test stands in for) -------------------------------------------------------------------------

class Machine:
    """What update --all asks of and does on this machine: each a call of the command that already does it."""

    def __init__(self, run=subprocess.run):
        self.run = run

    def tty(self):
        return sys.stdin.isatty() and sys.stdout.isatty()

    def ask(self, question):
        return input(f"{question} [y/N] ").strip().lower() in YES

    # sandbox-ai itself
    def version(self):
        return load_module("updates").own_version()

    def self_state(self):
        """{"can" (this copy replaces itself here), "installed", "available", "newer", "error", "way" (how it is
        updated when it cannot)}: asked of the release source, nothing changed."""
        updates = load_module("updates")
        info = updates.installation()
        state = {"can": bool(updates.installs_by_hand(info)), "installed": updates.own_version(), "available": None,
                 "newer": False, "error": None, "way": updates.manual_way(info), "kind": info["kind"]}
        if not state["can"]:
            return state
        try:
            found = updates.check(info, updates.settings()["source"])
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            return {**state, "error": printable(exc)}
        with contextlib.suppress(OSError):
            updates.save_state(updates.record_check(found))
        return {**state, "available": found.get("available"), "newer": bool(found.get("newer")),
                "error": found.get("error")}

    def self_update(self, say):
        """The newest signed release installed (updates.install_now; what runs goes on with the version it started
        with): (old, new), or None when nothing newer is there. The package guard's copy and the DNS lists you
        ticked go along as with `sandbox-ai update`."""
        updates = load_module("updates")
        done = updates.install_now(while_running=True, out=say)
        with contextlib.suppress(Exception):
            updates.sync_packages_along([], None, say)
        with contextlib.suppress(Exception):
            load_module("dns_lists").sync_with_update(say)
        return done

    def command(self):
        """This installation's own command (after an update: the new version's)."""
        updates = load_module("updates")
        info = updates.installation()
        if updates.flavour(info):
            return list(updates.packages().timer_command(info)[:-2])
        main = Path(info["data"]) / "current" / "sandbox" / "main.py" if info.get("data") else HERE / "main.py"
        return [sys.executable, "-I", str(main)]

    def hand_over(self, argv, old):
        """This process replaced by the new version's `update --all ARGV` (never returns when it works)."""
        command = [*self.command(), "update", *argv]
        sys.stdout.flush()
        sys.stderr.flush()
        os.execve(command[0], command, {**os.environ, AFTER: str(old)})

    # the catalogs, MCP servers, toolchains
    def refresh(self):
        outdated = load_module("outdated")
        return outdated.refresh(list(outdated.KEYS))

    def outdated_items(self):
        return [entry for entry in load_module("outdated").collect(with_images=False)["items"]]

    def take(self, items, say):
        return load_module("outdated").apply(items, yes=True, out=say)

    def restart_mcp(self, name, say):
        return load_module("mcp").restart_instances(name, out=say, only_older=True)

    # the starts and the images
    def records(self):
        """The starts kept or running: [{"name", "agent", "options", "state", "browser_chosen"}]."""
        starts = load_module("starts")
        found = []
        for entry in starts.entries(include_all=False, prune=False):
            if entry.get("kind") == "mcp" or not entry.get("directory"):
                continue
            try:
                data = json.loads((Path(entry["directory"]) / "session.json").read_text())
            except (OSError, ValueError, RecursionError):
                continue
            if isinstance(data, dict) and isinstance(data.get("options"), list):
                found.append({"name": entry["name"], "agent": data.get("agent"), "options": data["options"],
                              "state": entry.get("state"), "browser_chosen": data.get("browser_chosen")})
        return found

    def entries(self):
        return load_module("starts").entries(include_all=False, prune=False)

    def used(self):
        starts = load_module("starts")
        launcher = starts.launcher()
        actions = launcher.option_actions() if hasattr(launcher, "option_actions") else {}

        def canonical(word):
            head, equals, tail = word.partition("=")
            action = actions.get(head) if head.startswith("-") else None
            return max(action.option_strings, key=len) + equals + tail if action is not None else word

        def preset_options(name):
            return load_module("presets").load(name).get("options") or []

        def vpn_target(profile):
            vpn = load_module("vpn")
            return "tor" if vpn.image(vpn.load_profile(profile)) == PARTS["tor"] else "vpn"
        images = load_module("images")
        return used_targets(self.records(), preset_options, vpn_target, canonical,
                            load_module("team_image").image, images.AGENTS)

    def podman(self):
        import shutil
        return shutil.which("podman") is not None

    def image_rows(self):
        return load_module("images").images(run=self.run)

    def present(self, image):
        try:
            return self.run(["podman", "image", "exists", image], stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=60).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def artex_stale(self):
        return bool(load_module("artex").image_outdated(run=self.run))

    def variant_name(self, name, agent):
        return load_module("images").shown_target(name, agent)

    def build(self, args):
        """`sandbox-ai build ARGS` (what it says goes to standard error): its exit status."""
        return self.run([*self.command(), "build", *args], stdin=subprocess.DEVNULL, stdout=sys.stderr,
                        timeout=BUILD_TIMEOUT).returncode

    def podman_json(self, *args):
        try:
            done = self.run(["podman", *args, "--format", "json"], stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, timeout=60)
            found = json.loads(done.stdout) if done.returncode == 0 else []
        except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
            return []
        return found if isinstance(found, list) else []

    def old_sessions(self):
        if not self.podman():
            return []
        return old_sessions(self.entries(), self.podman_json("ps"), self.podman_json("images"))

    def restart(self, name):
        """`sandbox-ai resume NAME --restart` without a terminal (nothing is attached): (status, what it said)."""
        done = self.run([*self.command(), "resume", name, "--restart"], stdin=subprocess.DEVNULL,
                        capture_output=True, text=True, timeout=900)
        return done.returncode, ((done.stderr or "") + (done.stdout or "")).strip()

    # other hosts
    def hosts(self):
        return sorted(load_module("hosts").load())

    def host_update(self, name):
        return load_module("hosts").update(name)

    def host_run(self, name, args, timeout=HOST_TIMEOUT):
        return load_module("hosts").run(name, list(args), timeout=timeout)


# -- the plan ---------------------------------------------------------------------------------------------------------

def host_names(value, machine):
    """The hosts --hosts VALUE names ("all": every host of the list); a ValueError for one that is not there."""
    if value is None:
        return []
    known = machine.hosts()
    if value in ("all", ""):
        return known
    names = list(dict.fromkeys(name.strip() for name in value.split(",") if name.strip()))
    unknown = [name for name in names if name not in known]
    if unknown:
        raise ValueError(f"no host {printable(unknown[0], 60)}; see: sandbox-ai hosts list")
    return names


def passed_options(a):
    return [*(["--newest"] if a.newest else [])]


def make_plan(a, machine, after=None, say=lambda text: None):
    """What update --all would do now: {"version", "self", "catalogs", "images", "restart", "hosts"}. It reads (the
    release source, the catalogs with their signatures, Podman); it changes nothing here. AFTER: the version before,
    when this run is the new version's (step 1 is done)."""
    plan = {"version": machine.version(), "dry_run": bool(a.dry_run)}
    hosts_asked = host_plans(a, machine)  # (asked while this machine's plan is read: performance round 0.2.92, remote)
    try:
        return own_plan(a, machine, plan, after, hosts_asked)
    finally:
        if hosts_asked is not None:
            hosts_asked[0].shutdown(wait=False, cancel_futures=True)


def host_plans(a, machine):
    """(the pool, {name: Future of machine.host_run of its `update --all --dry-run --json`}) of the hosts A names,
    asked side by side and beside this machine's own plan - before, one after the other once it was read (3 hosts
    100 ms away: 3.6 s of a 4.9 s plan, now under one host's time) - or None without hosts."""
    if not a.host_names:
        return None
    import concurrent.futures
    pool = concurrent.futures.ThreadPoolExecutor(min(HOSTS_AT_ONCE, len(a.host_names)))
    return pool, {name: pool.submit(machine.host_run, name, ["update", "--all", "--dry-run", "--json",
                                                             *passed_options(a)], timeout=900)
                  for name in a.host_names}


def own_plan(a, machine, plan, after, hosts_asked):
    """make_plan's PLAN (its version read) made: this machine's part, then the hosts' (HOSTS_ASKED: host_plans)."""
    if after:
        plan["self"] = {"do": False, "done": True, "installed": plan["version"], "from": after,
                        "what": f"{after} -> {plan['version']} installed"}
    else:
        state = machine.self_state()
        if not state["can"]:
            what, do = f"not updated here: {state['way']}", False
        elif state.get("newer"):
            what, do = f"{state['installed']} -> {state['available']} (signed by a trusted key)", True
        elif state.get("error") and not state.get("available"):
            what, do = f"the release source did not answer: {printable(state['error'], 200)}", True
        else:
            what, do = f"{state['installed']} is up to date", False
        plan["self"] = {"do": do, "done": False, "installed": state["installed"], "available": state.get("available"),
                        "can": state["can"], "what": what}
    try:
        problems = [printable(problem, 300) for problem in machine.refresh()]
    except (OSError, ValueError) as exc:
        problems = [printable(exc)]
    try:
        items = machine.outdated_items()
    except (OSError, ValueError) as exc:
        items, problems = [], [*problems, printable(exc)]
    plan["catalogs"] = {"problems": problems,
                        "items": [entry for entry in items if entry["kind"] != "mcp-instance"],
                        "instances": [entry for entry in items if entry["kind"] == "mcp-instance"]}
    build, left, why = [], [], None
    if machine.podman():
        try:
            build, left = image_plan(machine.used(), machine.image_rows(), machine.present, a.newest,
                                     machine.artex_stale, machine.variant_name)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            why = f"the images could not be read: {printable(exc)}"
    else:
        why = "no Podman here: no images"
    plan["images"] = {"build": build, "left": left, "note": why,
                      "after_self": bool(plan["self"]["do"])}  # (the new version looks again: its own Containerfiles)
    try:
        old = machine.old_sessions()
    except (OSError, ValueError, subprocess.SubprocessError):
        old = []
    plan["restart"] = {"mode": "no" if a.no_restart else "yes" if a.yes else "ask", "old": old,
                       "running": sorted({name for entry in build for name in entry["running"]})}
    plan["hosts"] = []
    for name in a.host_names:
        row = {"name": name, "plan": None, "note": None}
        try:
            status, out, err = hosts_asked[1][name].result()
            row["plan"] = json.loads(out)["plan"] if status == 0 else None
            if row["plan"] is None:
                row["note"] = "its sandbox-ai is updated first; what it runs is looked at after that"
        except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError):
            row["note"] = "its sandbox-ai is updated first; what it runs is looked at after that"
        plan["hosts"].append(row)
    return plan


def item_text(entry):
    title = {"mcp": "MCP server", "toolchain": "toolchain", "burp": "Burp extension",
             "mcp-instance": "MCP server"}.get(entry["kind"], entry["kind"])
    return f"{title} {printable(entry['name'], 40)} ({printable(entry['what'], 120)})"


def plan_lines(plan, indent=""):
    """The plan in words, one step a line (more where a step has several items)."""
    lines = [f"{indent}1. sandbox-ai  {plan['self']['what']}"]
    catalogs = plan["catalogs"]
    texts = [item_text(entry) for entry in catalogs["items"]] or ["nothing to update"]
    lines.append(f"{indent}2. catalogs    {texts[0]}")
    lines += [f"{indent}               {text}" for text in texts[1:]]
    lines += [f"{indent}               not read: {problem}" for problem in catalogs["problems"]]
    images = plan["images"]
    texts = [f"{entry['label']}: {entry['why']} (used by {', '.join(entry['used_by'][:6])})"
             for entry in images["build"]]
    if images.get("note"):
        texts.append(images["note"])
    if not texts:
        texts = ["nothing to build"]
    lines.append(f"{indent}3. images      {texts[0]}")
    lines += [f"{indent}               {text}" for text in texts[1:]]
    left = [f"{entry['label']} ({entry['why']})" for entry in images["left"]]
    if left:
        lines.append(f"{indent}               left: {', '.join(left)}")
    if images.get("after_self"):
        lines.append(f"{indent}               the new version looks again once it is installed")
    restart = plan["restart"]
    names = sorted({*restart["running"], *(entry["name"] for entry in restart["old"])})
    names += [f"MCP server {entry['name']}" for entry in catalogs["instances"]]
    for host in plan["hosts"]:
        with contextlib.suppress(KeyError, TypeError, AttributeError):
            there = host["plan"]["restart"]
            names += [f"{printable(host['name'], 40)}: {printable(name, 60)}" for name in
                      sorted({*there["running"], *(entry["name"] for entry in there["old"])})]
    for number, host in enumerate(plan["hosts"]):
        lines.append(f"{indent}{'4. hosts       ' if not number else '               '}{printable(host['name'], 40)}: "
                     + (host["note"] or "its own update, then:"))
        if host["plan"]:
            with contextlib.suppress(KeyError, TypeError):
                lines += [line for line in plan_lines(host["plan"], indent + "                 ")[1:]
                          if ". restart " not in line]
    how = {"no": "none (--no-restart)", "yes": "without asking (--yes)", "ask": "asked after the builds"}
    lines.append(f"{indent}{5 if plan['hosts'] else 4}. restart     {how[restart['mode']]}"
                 + (f": {', '.join(names)}" if names else ": nothing runs on an image that changes"))
    return lines


# -- the run ----------------------------------------------------------------------------------------------------------

class Run:
    """One run of update --all: its steps' results ([{"step", "name", "status" (updated, failed, left - or current:
    nothing to do), "detail"}])."""

    def __init__(self, a, machine, say):
        self.a, self.machine, self.say, self.results = a, machine, say, []
        self.pending = []  # the restarts asked about once: {"host", "name", "kind", "images"}
        self.total = 5 if getattr(a, "host_names", None) else 4

    def note(self, step, name, status, detail=""):
        self.results.append({"step": step, "name": name, "status": status, "detail": printable(detail, 600)})
        return status

    def progress(self, number, text):
        self.say(f"sandbox-ai update: step {number} of {self.total}: {text}")

    def step_self(self, plan, argv):
        """Step 1. True when this process was handed to the new version (never, in fact: it does not return)."""
        info = plan["self"]
        if info.get("done"):
            self.progress(1, f"sandbox-ai: {info['what']}; this is the new version")
            self.note("self", "sandbox-ai", "updated", info["what"])
            return
        if not info["do"]:
            self.progress(1, f"sandbox-ai: {info['what']}")
            self.note("self", "sandbox-ai", "current" if info.get("can") else "left", info["what"])
            return
        self.progress(1, f"sandbox-ai: installing {info.get('available') or 'the newest signed release'}")
        try:
            done = self.machine.self_update(self.say)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.note("self", "sandbox-ai", "failed", exc)
            return
        if done is None:
            self.note("self", "sandbox-ai", "current", f"{info['installed']} is up to date")
            return
        self.progress(1, f"sandbox-ai: {done[0]} -> {done[1]} installed; the new version does the rest")
        try:
            self.machine.hand_over(argv, done[0])
        except OSError as exc:
            self.note("self", "sandbox-ai", "updated", f"{done[0]} -> {done[1]}")
            raise HandOverFailed(f"sandbox-ai {done[1]} is installed, but it could not be started for the steps "
                                 f"that follow ({printable(exc)}): run sandbox-ai update --all again") from None
        self.note("self", "sandbox-ai", "updated", f"{done[0]} -> {done[1]}")  # (a test's hand-over returns)
        raise HandedOver()

    def step_catalogs(self, plan):
        catalogs = plan["catalogs"]
        for problem in catalogs["problems"]:
            self.note("catalogs", "catalog", "failed", f"not read: {problem}")
        if not catalogs["items"]:
            self.progress(2, "catalogs: read; nothing to update")
            return
        self.progress(2, f"catalogs: updating {', '.join(printable(e['name'], 40) for e in catalogs['items'])}")
        try:
            done = self.machine.take(catalogs["items"], self.say)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            for entry in catalogs["items"]:
                self.note("catalogs", entry["name"], "failed", exc)
            return
        errors = [str(error) for error in done.get("errors") or []]
        updated = set((done.get("mcp") or {}).get("updated") or []) | \
            set((done.get("toolchains") or {}).get("updated") or [])
        for entry in catalogs["items"]:
            name = entry["name"]
            failed = [error for error in errors if error.startswith(f"{name}:")] or \
                ([error for error in errors if error.startswith("MCP servers:")] if entry["kind"] == "mcp" else
                 [error for error in errors if error.startswith("toolchains:")] if entry["kind"] == "toolchain"
                 else [])
            if failed:
                self.note("catalogs", name, "failed", failed[0])
            elif entry["kind"] == "burp" or name in updated or \
                    str(name).split("@")[0] in {str(u).split("@")[0] for u in updated}:
                self.note("catalogs", name, "updated", item_text(entry))
            else:
                self.note("catalogs", name, "left", "not taken (said above)")

    def step_images(self, plan):
        images = plan["images"]
        if images.get("note"):
            self.progress(3, f"images: {images['note']}")
        elif not images["build"]:
            self.progress(3, "images: nothing to build")
        for number, entry in enumerate(images["build"], 1):
            self.progress(3, f"images: building {entry['label']} ({number} of {len(images['build'])}): "
                          f"sandbox-ai build {' '.join(entry['args'])}")
            try:
                status = self.machine.build(entry["args"])
            except subprocess.TimeoutExpired:
                status = 124
            except (OSError, subprocess.SubprocessError) as exc:
                self.note("images", entry["label"], "failed", exc)
                continue
            if status == 0:
                self.note("images", entry["label"], "updated", entry["why"])
            else:
                self.note("images", entry["label"], "failed", f"sandbox-ai build {' '.join(entry['args'])} ended "
                                                              f"with {status} (said above)")
        for entry in images["left"]:
            if entry["why"] != "current":
                self.note("images", entry["label"], "left", entry["why"])

    def step_hosts(self, plan):
        for number, host in enumerate(plan["hosts"], 1):
            name = host["name"]
            self.progress(4, f"hosts: {printable(name, 40)} ({number} of {len(plan['hosts'])}): its sandbox-ai")
            try:
                done = self.machine.host_update(name)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                done = {"error": printable(exc), "after": None}
            if done.get("error") and not done.get("after"):
                # (a copy there that does not replace itself - a checkout, an old package - is left, as one here is)
                own = str(done["error"]).startswith(f"{name}: sandbox-ai there ")
                self.note("hosts", f"{name}: sandbox-ai", "left" if own else "failed",
                          str(done["error"]).removeprefix(f"{name}: "))
            elif done.get("changed"):
                self.note("hosts", f"{name}: sandbox-ai", "updated", f"{done.get('before')} -> {done.get('after')}")
            self.progress(4, f"hosts: {printable(name, 40)}: what it runs (its own update --all; this can take long)")
            out = err = None  # (this host's own words only: never the host's before it - review 0.2.92 hosts r1, F5)
            try:
                status, out, err = self.machine.host_run(
                    name, ["update", "--all", "--yes", "--no-restart", "--json", *passed_options(self.a)])
                there = json.loads(out)
                steps = there["results"]
            except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError) as exc:
                said = err or out or exc
                self.note("hosts", name, "failed", f"its update --all did not answer: "
                          f"{printable(str(said).strip()[-300:])}")
                continue
            for result in steps if isinstance(steps, list) else []:
                if isinstance(result, dict) and result.get("status") in ("updated", "failed", "left") and \
                        result.get("step") != "restart":
                    what = "image " if result.get("step") == "images" else ""
                    self.note("hosts", f"{name}: {what}{printable(result.get('name'), 60)}", result["status"],
                              result.get("detail") or "")
            for entry in (there.get("restart") or {}).get("pending") or []:
                if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                    self.pending.append({**entry, "host": name})

    def step_restart(self, plan, ask):
        """Step 4, after the hosts' builds: every start on an older image, this machine's and the hosts', asked about
        once."""
        try:
            old = self.machine.old_sessions()
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            old = []
            self.note("restart", "sessions", "failed", f"what runs could not be read: {exc}")
        try:
            instances = [entry["name"] for entry in self.machine.outdated_items()
                         if entry["kind"] == "mcp-instance"]
        except (OSError, ValueError):
            instances = []
        self.pending = [*({**entry, "host": None} for entry in old),
                        *({"name": name, "kind": "mcp", "images": [], "restartable": True, "host": None}
                          for name in instances), *self.pending]
        can = [entry for entry in self.pending if entry.get("restartable")]
        for entry in self.pending:
            if not entry.get("restartable"):
                self.note("restart", shown_start(entry), "left", "it runs in a terminal of its own: end it and "
                                                                  "start it again there")
        if not can:
            self.progress(self.total, "restart: nothing runs on an older image")
            return
        names = ", ".join(shown_start(entry) for entry in can)
        mode = plan["restart"]["mode"]
        if mode == "no":
            self.progress(self.total, f"restart: left on their older image (--no-restart): {names}")
            for entry in can:
                self.note("restart", shown_start(entry), "left", "--no-restart: sandbox-ai resume "
                                                                  f"{entry['name']} --restart")
            return
        if mode == "ask":
            self.progress(self.total, f"restart: on an older image: {names}")
            if not ask(f"Restart {'them' if len(can) > 1 else 'it'} now (the agent continues its conversation)?"):
                for entry in can:
                    self.note("restart", shown_start(entry), "left", "not restarted (your answer)")
                return
        self.pending = [entry for entry in self.pending if not entry.get("restartable")]
        for entry in can:
            self.progress(self.total, f"restart: {shown_start(entry)}")
            try:
                if entry.get("kind") == "mcp" and not entry.get("host"):
                    done = self.machine.restart_mcp(entry["name"], self.say)
                    status = 0 if not done.get("not_restarted") else 1
                    said = "; ".join(f"{i.get('instance')}: {i.get('why')}" for i in done.get("not_restarted") or [])
                elif entry.get("host"):
                    args = ["mcp", "restart", entry["name"]] if entry.get("kind") == "mcp" else \
                        ["resume", entry["name"], "--restart"]
                    status, out, err = self.machine.host_run(entry["host"], args, timeout=900)
                    said = (err or out or "").strip()
                else:
                    status, said = self.machine.restart(entry["name"])
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                status, said = 1, str(exc)
            if status == 0:
                self.note("restart", shown_start(entry), "updated", "restarted")
            else:
                self.note("restart", shown_start(entry), "failed", (said.splitlines() or ["?"])[-1])


class HandedOver(Exception):
    """The new version took over (only a test's hand-over returns)."""


class HandOverFailed(Exception):
    pass


def shown_start(entry):
    return (f"{printable(entry['host'], 40)}: " if entry.get("host") else "") + \
        ("MCP server " if entry.get("kind") == "mcp" else "") + printable(entry["name"], 60)


def summary_lines(results):
    """The end: what failed first, then what was updated and what was left."""
    lines = []
    for result in results:
        if result["status"] == "failed":
            lines.append(f"sandbox-ai update: error: {step_title(result)} failed: {result['detail']}")
    updated = [f"{step_title(result)} ({result['detail']})" if result["step"] == "self" else step_title(result)
               for result in results if result["status"] == "updated"]
    left = [f"{step_title(result)} ({result['detail']})" for result in results if result["status"] == "left"]
    lines.append("sandbox-ai update: updated: " + ("; ".join(updated) if updated else "nothing"))
    if left:
        lines.append("sandbox-ai update: left: " + "; ".join(left))
    return lines


def step_title(result):
    kind = {"self": "", "catalogs": "", "images": "image ", "restart": "restart of ", "hosts": "host "}[result["step"]]
    return f"{kind}{result['name']}"


def outcome(plan, run):
    results = run.results
    return {"plan": plan, "results": results,
            "restart": {"pending": [entry for entry in run.pending if entry.get("restartable")]},
            "updated": [step_title(r) for r in results if r["status"] == "updated"],
            "failed": [step_title(r) for r in results if r["status"] == "failed"],
            "left": [step_title(r) for r in results if r["status"] == "left"],
            "ok": not any(r["status"] == "failed" for r in results)}


# -- the command ------------------------------------------------------------------------------------------------------

USAGE = "sandbox-ai update --all [--yes] [--dry-run] [--json] [--newest] [--no-restart] [--hosts [HOST,...|all]]"


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai update", usage=USAGE, description="Everything this machine runs "
                                "brought up to date: sandbox-ai itself (signed), the MCP servers and toolchains "
                                "installed, the images the starts here use, then the running sessions restarted.")
    p.add_argument("--all", action="store_true", help="sandbox-ai, the catalogs' updates, the images in use, the "
                                                      "restart of what runs on an older image")
    p.add_argument("-y", "--yes", action="store_true", help="without the questions (the plan, the restart)")
    p.add_argument("--dry-run", action="store_true", help="show the plan; change nothing")
    p.add_argument("-j", "--json", action="store_true",
                   help="the plan and the result as JSON (with --yes or --dry-run)")
    p.add_argument("--newest", action="store_true",
                   help="Claude Code, Codex, OpenCode and team at the newest npm release instead of the reviewed one")
    p.add_argument("--no-restart", action="store_true", help="leave the running sessions on their older image")
    p.add_argument("--hosts", nargs="?", const="all", metavar="HOST,...|all",
                   help="also on these hosts of sandbox-ai hosts (all: every one)")
    return p


def main(argv, out=print, err=None, machine=None, environ=None):
    err = err or (lambda text: print(text, file=sys.stderr, flush=True))
    environ = os.environ if environ is None else environ
    machine = machine or Machine()
    try:
        a = parser().parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    after = environ.get(AFTER) or None
    try:
        if a.json and not (a.yes or a.dry_run or after):
            raise ValueError("--json asks nothing: give --yes (do it) or --dry-run (the plan only)")
        if a.yes and a.dry_run:
            raise ValueError("--yes does it, --dry-run only shows the plan: one of them")
        a.host_names = host_names(a.hosts, machine)
        if not (a.yes or a.dry_run or after) and not machine.tty():
            raise ValueError("nothing updated: asked first on a terminal; give --yes to update without the question "
                             "(--dry-run shows the plan)")
        say = err if a.json else out
        say("sandbox-ai update: looking at what is here (the release source, the catalogs, the images)")
        plan = make_plan(a, machine, after)
        if not a.json:
            out("The plan:" if not after else f"sandbox-ai {plan['version']} goes on:")
            for line in plan_lines(plan, "  "):
                out(line)
        if a.dry_run:
            if a.json:
                out(json.dumps({"plan": plan}, indent=2, default=str))
            return 0
        if not (a.yes or after) and not machine.ask("Do all of this now?"):
            out("sandbox-ai update: nothing changed")
            return 0
        run = Run(a, machine, say)
        status = None
        try:
            run.step_self(plan, argv)
            if any(r["step"] == "self" and r["status"] == "failed" for r in run.results):
                err("sandbox-ai update: error: sandbox-ai itself was not updated: "
                    f"{run.results[-1]['detail']} - the other steps go on with {plan['version']}")
            run.step_catalogs(plan)
            run.step_images(plan)
            if a.host_names:
                run.step_hosts(plan)
            run.step_restart(plan, machine.ask)
        except HandedOver:
            return 0
        except HandOverFailed as exc:
            err(f"sandbox-ai update: error: {exc}")
            status = 1
        found = outcome(plan, run)
        if a.json:
            for line in summary_lines(run.results):
                if ": error: " in line:
                    err(line)
            out(json.dumps(found, indent=2, default=str))
        else:
            for line in summary_lines(run.results):
                (err if ": error: " in line else out)(line)
        return status if status is not None else 0 if found["ok"] else 1
    except (ValueError, OSError) as exc:
        err(f"sandbox-ai update: {printable(exc, 600)}")
        return 1
    except (KeyboardInterrupt, EOFError):
        err("sandbox-ai update: interrupted; what was done so far stays")
        return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
