#!/usr/bin/env python3
"""sandbox-ai browser: the sandbox's own browser (--browser) for a start while it runs.

  sandbox-ai browser start START [chromium|firefox|torbrowser] [--control human|agent|both]
                           [--profile fresh|session|DIR] [--tor-security standard|safer|safest]
                           [--size WIDTHxHEIGHT] [--keep] [--yes] [--dry-run] [--json]
  sandbox-ai browser stop START [--json]
  sandbox-ai browser size START WIDTHxHEIGHT [--json]
  sandbox-ai browser open START URL|PATH [--dry-run] [--json]
  sandbox-ai browser status START [--json]

`start` gives the running start START the same browser a start with --browser gives it: the same container of
sandbox-ai's browser image (browser.create_command), in the same pod, on the agent's network - its firewall, allow-list,
connection proxy with the run's CA, approvals, kill switch, VPN or Tor - with the same limits, labels, display socket
(RUN.browser-vnc/vnc.sock, where the desktop app's Browser button finds it) and run.json record; it goes with the run.
Its start is the start's own (services.start_member: created, initialised, proven to be in the pod's user namespace
and behind the VPN's kill switch, only then started). Everything a start with --browser checks is checked the same way
(browser.check: Podman only, Chromium for agent control; the administrator's policy, the
security mode of the start and of the run now; the image - missing, it is offered to be built: sandbox-ai build
browser). The run's supervisor, asked over its control socket (op "component", runtime.component_control), refuses
what its policy and mode refuse, says whether the DevTools port is in use in the sandbox already (a program of the
agent may listen there; at a start nothing does yet), hands over the run's CA and says when the DevTools answer.

Only you can do it: the control socket and the run's directory are the host's; nothing in the sandbox reaches them.
It is in the start's history, the run's activity and report, and in `sandbox-ai keep`'s list (the stop question
offers --browser for the project file); --keep puts it into the start's own options at once (its later starts).

The agent was started without it: its environment does not name the browser (SANDBOX_AI_BROWSER*, a start's). With
--control agent or both its intro (/sandbox/session/INTRO.md, when the run has one) is rewritten with the address of
the browser's control (Chromium's DevTools; Firefox's and Tor Browser's WebDriver BiDi, with browser_mcp.py put into
the session folder: its harness names no MCP server for it, so the agent runs it with --call from its shell); the
agent reads it when it looks again - tell it, or it does not know. With human (the default) the agent
reaches nothing of it.

Which kind: KIND, else the one the session predefines (browser.preset: its own --browser options, else the kind
chosen at its last `browser start`, session.json "browser_chosen"). None set: on a terminal it asks which browser opens
now (a numbered choice, each kind with the line that tells it apart: offers); without one, with --yes or --json it
takes Chromium and says so ("chosen_by": given, start, chosen, asked, default). `sandbox-ai list --json` names the
session's as "browser_preset" (None: the app and the web ask).

`size` changes its display's size now - the X screen and the browser's window, not only the scaling of the view
(browser.request_size through its VNC folder, which only you and the browser's container reach: the agent cannot
resize or forge it). Bounds: browser.MIN_SCREEN to MAX_SCREEN; a browser started by an older sandbox-ai keeps its
size (said, with the way out: stop and start it again).

`open` opens an http(s) URL, or a file of the start's workspace, in its browser now (browser.request_open: a new tab in
Chromium; Firefox and Tor Browser are started again on it). The browser has the start's workspaces mounted READ-ONLY at the
paths the agent sees (/work, /workspaces/NAME; the same files, the same network and firewall - nothing new reaches it; not
with --hide, of its options or of the run, which hide files from the agent that the browser would see; `workspace remove`
of a folder it has mounted makes it again without it, restart_without): PATH is a path of this machine inside one of
them (relative ones: to the current folder; links are followed and must not lead out), or the agent's path (/work/a.html),
or a file:/// URL of that - file:// of anything else is refused, here and again by the browser's runtime
(browser_runtime.file_url_path). A browser started by an older sandbox-ai has no workspace: refused, with `browser stop`
and `browser start` as the way out; so is a workspace added (workspace add) after the browser started, or one whose
folder is not the one the browser mounted at that path (record "workspace_mounts": host and sandbox path of each). A page of the
workspace runs scripts in the sandbox's browser, never in yours.

`stop` ends the browser of a running start (added now or at its start); its options keep what they have.

Exit status 0: done; 1: refused or failed (nothing left half-made). --json prints one object: {"ok": true, ...} or
{"ok": false, "error", "code", "restart", "build"} - code: refused, restart (only a new start gives it: "restart" names
`sandbox-ai resume START --restart --browser ...`), image-missing ("build": the words of the build), paused,
not-running, failed; no-browser (the start has none: browser start), restart-browser (an older browser has no workspace
mounted; or one added since), no-workspace (none mounted: --hide).

Standard library only.
"""
import argparse
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
COMPONENT = "browser"
VNC_WAIT = 60          # seconds: the display's socket appears (control human, both)
LOG_LIMIT = 4 << 20    # bytes of the container's output kept when it is removed
_modules = {}
LOADING = threading.Lock()


def module(name):
    with LOADING:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_browser_live", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


def mcp():
    return module("mcp")


def launcher():
    return mcp().launcher()


def browser():
    return launcher().load_browser_module()


def services():
    return module("services")


def printable(text):
    return launcher().printable(str(text))


class Refused(ValueError):
    """Nothing was done: CODE (see the module's text), RESTART: the words after sandbox-ai of the new start that gives
    it, BUILD: those of the build that makes the image; FIXES (fixes.py): what offer_fixes offers on a terminal."""

    def __init__(self, text, code="refused", restart=None, build=None, fixes=None):
        super().__init__(text)
        self.code, self.restart, self.build = code, restart, build
        if fixes:
            self.fixes = fixes


def words(kind=None, control=None, profile=None, security=None):
    """The start options of the browser: --browser KIND [--browser-control C] [--browser-profile P]
    [--browser-tor-security S] (Tor Browser's only)."""
    found = ["--browser", kind or browser().DEFAULT_KIND]
    if control and control != "human":
        found += ["--browser-control", control]
    if profile and profile != "fresh":
        found += ["--browser-profile", str(profile)]
    if security and kind == browser().TORBROWSER:
        found += ["--browser-tor-security", security]
    return found


def restart_words(name, option):
    """`sandbox-ai resume NAME --restart OPTION...`: the start stopped and started again with OPTION (its state kept,
    the agent continues its conversation; resume checks the new start first)."""
    return ["resume", name, "--restart", *option]


# --- the running start ---------------------------------------------------------------------------------------------

def target(start, option, need_live=True, component=COMPONENT, what="the browser"):
    """(entry, record, data): the running agent start START (sandbox-ai list), its run (run.json with "directory") and
    its kept start (session.json); Refused when it cannot take COMPONENT (WHAT, in words) while it runs. OPTION: its
    start options (said in the restart that gives it)."""
    starts = mcp().starts_module()
    entry = starts.find_awake(start, what)  # (paused: resumed here after a yes - audit r4, Q7)
    shown = printable(entry["name"])
    restart = restart_words(entry["name"], option)
    if entry.get("kind") == "mcp":
        raise Refused(f"{shown} is an MCP server's sandbox: {what} is for an agent's start")
    if entry.get("state") == "paused":  # (the human's pause or a canary's: fixes.paused_refusal)
        paused = launcher().FIXES.paused_refusal(entry.get("directory"), shown)
        raise Refused(str(paused), paused.code)
    if entry.get("state") == "orphaned":
        # (resume ends the orphaned pod first, then starts it with the option: offered as the restart - R10)
        raise Refused(f"{shown} is orphaned (its sandbox runs on without its launcher): it starts again with "
                      f"{what}: sandbox-ai resume {shown} {shlex.join(option)}", "restart",
                      ["resume", entry["name"], *option])
    if entry.get("state") != "running":
        raise Refused(f"{shown} does not run ({entry.get('state')}): its next start gets {what} with: sandbox-ai "
                      f"resume {shown} {shlex.join(option)}", "not-running", ["resume", entry["name"], *option])
    if not entry.get("directory"):
        raise Refused(f"{shown} is a run without a kept start, which keeps no options to check {what} against; "
                      f"end it (sandbox-ai stop {shown}) and start anew with {shlex.join(option)}")
    record, now = starts.registered_run(entry, waiting=starts.waiting_note(shown))  # (still starting: waited for)
    if record is None and now.get("state") == "running":
        raise Refused(starts.still_starting(shown), "starting")
    if record is None:
        raise Refused(f"{shown}: its run is not found (has it ended?)", "not-running")
    if record.get("orphaned"):
        raise Refused(f"{shown}: {printable(record.get('orphaned_why') or 'its launcher is gone')}; it starts again "
                      f"with {what}: sandbox-ai resume {shown} {shlex.join(option)}", "restart",
                      ["resume", entry["name"], *option])
    if record.get("kind") != "agent":
        raise Refused(f"{shown} is no agent's sandbox: {what} is for an agent's start")
    if record.get("backend") != "podman":
        podman = restart_words(entry["name"], ["--backend", "podman", *option])
        raise Refused(f"{shown} runs with Bubblewrap: {what} is a container of its own in the sandbox's Podman "
                      f"pod, and Bubblewrap has no pod and no container engine. Restart it with Podman and {what}: "
                      f"sandbox-ai {shlex.join(podman)}", "restart", podman)
    if record.get("podman_url"):
        raise Refused(f"{shown} runs on another machine's Podman (--podman-url), out of this machine's reach: start "
                      f"{what} there (sandbox-ai hosts run HOST -- ...)")
    if need_live and component not in (record.get("components_live") or []):
        raise Refused(f"{shown} was started by a sandbox-ai that cannot take {what} while it runs: restart it with "
                      f"{what} (its conversation continues): sandbox-ai {shlex.join(restart)}", "restart", restart)
    return entry, record, starts.module("sessions").load(entry["id"])


def run_vpn(a, record):
    """The VPN the run has (run.json), whatever the start's options say now: the browser's container is checked
    behind its kill switch (services.check_vpn), and behind Tor its settings are Tor's (browser.config "tor")."""
    name, kind = record.get("vpn_profile"), record.get("vpn_type")
    a.vpn, a.vpn_profile = None, None
    if not isinstance(name, str) or not name:
        return
    try:
        profile = launcher().load_vpn_module().load_profile(name)
    except (OSError, ValueError) as exc:
        raise Refused(f"the run's VPN profile {printable(name)} cannot be read ({printable(exc)}): the browser is not "
                      "started without its kill switch checked") from None
    if not isinstance(profile, dict) or (kind and profile.get("type") != kind):
        raise Refused(f"the run's VPN profile {printable(name)} is no longer the one it started with: the browser is "
                      "not started without its kill switch checked; restart the start")
    a.vpn, a.vpn_profile = name, profile


def arguments(entry, record, data, option):
    """The start's arguments with OPTION (the browser's), prepared and checked as its next start checks them
    (mcp.start_arguments: preset, project file, the administrator's policy, the start's security mode) and against
    the security mode the run has now (run.json: `sandbox-ai mode` may have made it stricter); the run's identity
    (its id, directory, VPN) set for the browser's container. Refused for what a start would refuse."""
    l = launcher()
    try:
        a = mcp().start_arguments(data, option, run=record)
    except ValueError as exc:
        raise Refused(str(exc)) from None
    mode = (record.get("mode") or {}).get("name") if isinstance(record.get("mode"), dict) else None
    if mode in l.MODES.NAMES and mode != a.mode:
        found = [item for item in l.MODES.widening(l.launcher_namespace(), a, mode)
                 if str(item[0]).startswith(option[0])]
        if found:
            raise Refused(f"{found[0][0]} widens the security mode {mode} of this run: {found[0][1]}")
    a.run_id, a.control_dir = record["run"], Path(record["directory"])
    a.dry_run, a.probe = False, False
    if not getattr(a, "state_dir", None):
        a.start_key = entry["id"]  # (a kept start: its browser/ folder keeps a session profile, as at its start)
    if record.get("proxy") is False:
        a.no_proxy = True
    run_vpn(a, record)
    # The workspaces the run has (its start's and those added since, as run.json and workspaces.json say: resolved, a
    # remote one at its mount point): what the browser's container mounts read-only (browser.workspace_mounts).
    a.run_hide = [g for g in record.get("hide") or [] if isinstance(g, str)]  # (--hide of the run: no workspace in it)
    try:
        a.browser_workspaces = [(item["host"], item["sandbox"]) for item in module("workspaces").listing(record)
                                if item.get("kind", "dir") == "dir" and isinstance(item.get("host"), str)
                                and isinstance(item.get("sandbox"), str)] if record.get("workspace_checks") else None
    except (OSError, ValueError, KeyError, TypeError):
        a.browser_workspaces = None
    return a


# --- the browser's start -------------------------------------------------------------------------------------------

def missing_image(a):
    """Refused naming the build of the browser's image, as a start's image check names it (the Board's and the app's
    "Build now" read it), with its fix for a terminal's question (fixes.py)."""
    l = launcher()
    image = browser().image_of(a)[0]
    fix = l.image_fix(a, "the browser", image)
    return Refused(f"The image of the browser ({image}) is not built on this host (nothing is pulled at a start): "
                   f"{fix}", "image-missing", build=fix.split()[1:] if fix.startswith("sandbox-ai ") else None,
                   fixes=[l.image_fix_item(a, "the browser", image)])


def check_image(a, run):
    """The browser's image is sandbox-ai's own and there (browser.prepare: its ID is what the container is made of)."""
    ns = launcher().launcher_namespace()
    if browser().image_id(a, ns, run) is None:
        try:
            exists = run(launcher().podman_command(a, "image", "exists", browser().image_of(a)[0]),
                         stdin=subprocess.DEVNULL, capture_output=True, timeout=60).returncode == 0
        except (OSError, subprocess.SubprocessError):
            exists = False
        if not exists:
            raise missing_image(a)
    try:
        return browser().prepare(a, ns, run)
    except ValueError as exc:
        raise Refused(str(exc)) from None


def keep_log(a, record, container, run, component=COMPONENT):
    """The container's output (before it is removed) into the run's log folder, as a start's end keeps a service's
    (services.collect_logs): service-COMPONENT-RUN.log (the browser's, or the service's name). The path, or None."""
    folder = record.get("log_dir")
    if not isinstance(folder, str) or not folder:
        return None
    try:
        done = run(launcher().podman_command(a, "logs", "--tail", "5000", container), stdin=subprocess.DEVNULL,
                   capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    data = b"".join(part if isinstance(part, bytes) else str(part).encode() for part in (done.stdout, done.stderr)
                    if part)
    target = Path(folder).expanduser() / f"service-{component}-{record['run']}.log"
    with contextlib.suppress(OSError):
        services().images_module().write_private(target, data[-LOG_LIMIT:])
        return target
    return None


def remove(a, record, container, run, component=COMPONENT, failed=None):
    """The browser's container (or the service COMPONENT's) removed, its output kept first; never raises. FAILED (a
    list): gets Podman's words when it did not remove it (one that is gone already is removed)."""
    kept = keep_log(a, record, container, run, component)
    try:
        done = run(launcher().podman_command(a, "rm", "--force", "--time", "5", container), stdin=subprocess.DEVNULL,
                   capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        if failed is not None:
            failed.append(str(exc) or type(exc).__name__)
        return kept
    said = done.stderr if isinstance(done.stderr, str) else (done.stderr or b"").decode(errors="replace")
    if failed is not None and done.returncode != 0 and "no such container" not in said:
        failed.append(said.strip()[-300:] or f"exit status {done.returncode}")
    return kept


def not_removed(shown, what, failed):
    """The refusal of a stop whose container Podman did not remove (FAILED: its words): a full disk said as one."""
    said = failed[0]
    if services().DISK_FULL.search(said):
        return Refused(f"{shown}: {what} was not stopped - the disk is full: Podman cannot write its state (sandbox-ai "
                       "gc --check shows what can be freed), then stop it again")
    return Refused(f"{shown}: {what} was not stopped - Podman did not remove its container: {printable(said)}")


def wait_ready(a, record, service, ask, sleep=time.sleep, clock=time.monotonic):
    """Until the browser is up as a start waits for it: with agent control its DevTools port answers in the sandbox
    (the supervisor looks, as await_services does at a start); with a display for you its VNC socket is there.
    None when it is, else what did not come up."""
    b = browser()
    if service["ready"] != "none":
        deadline = clock() + service["ready_timeout"]
        while True:
            answer = ask({"op": "component", "action": "ready", "component": COMPONENT, "port": service["ready"]})
            if answer.get("ready"):
                break
            if clock() > deadline:
                return f"its DevTools did not answer on port {service['ready']} within {service['ready_timeout']} s"
            sleep(0.5)
    if b.human_sees(a):
        folder = b.vnc_dir(a)
        socket = folder / b.VNC_SOCKET
        deadline = clock() + VNC_WAIT
        while not socket.exists():
            # The browser's runtime says in its display's state when it does not start the display: the name of its X
            # socket is another process's (the agent shares the pod's network namespace and can bind that abstract
            # name; runtime.hold_display_name). Its container ends at once, no socket ever appears, and the folder is
            # removed with the browser that did not come up - `browser status` could not say why afterwards. So the
            # reason is read here, while it stands in the folder, and given to the human as the refusal, at once
            # instead of after VNC_WAIT seconds of "did not appear" (live check browser-x-socket-live, 2026-12-02).
            state = b.display_state(folder)
            if state is not None and state["refused"]:
                return f"its display was refused: {state['why'] or 'no reason given'}"
            if clock() > deadline:
                return f"its display's socket {socket} did not appear within {VNC_WAIT} s"
            sleep(0.25)
        served = b.view_socket(a)
        while served != socket and not served.exists():  # (macOS: the host's own socket to it, served by its relay)
            if clock() > deadline:
                return f"the host's socket to its display, {served}, did not appear within {VNC_WAIT} s"
            sleep(0.25)
    return None


def keeper(a, container, fd, popen=subprocess.Popen):
    """A kept profile is one browser's at a time (the start holds its lock for the run): here `podman wait` on the
    browser's container holds the lock's descriptor until the container ends - with the run, or `browser stop`."""
    process = popen(launcher().podman_command(a, "wait", container), pass_fds=(fd,), stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    with contextlib.suppress(OSError):
        os.ftruncate(fd, 0)
        os.pwrite(fd, f"{process.pid}\n".encode(), 0)
    return process


def run_json(record):
    return Path(record["directory"]) / "run.json"


def added_entries(record, gone=None):
    """run.json "components_added" without the browser's (GONE: the entry to put in instead, or None)."""
    current = mcp().starts_module().read_json(run_json(record)) or {}
    found = [item for item in current.get("components_added") or [] if isinstance(item, dict)
             and item.get("component") != COMPONENT]
    return found + ([gone] if gone else [])


def note_event(entry, record, event, note, component=COMPONENT):
    """The change in the start's history and the run's activity (the human did it)."""
    starts = mcp().starts_module()
    with contextlib.suppress(Exception):
        starts.record(entry["name"], event, entry["id"], record.get("run"), component=component, note=note, by="human")
    with contextlib.suppress(Exception):
        module("activity").component_event(record, event, f"{component}: {note}")


def keep_options(entry, option):
    """OPTION (--browser ...) in the saved options of the start ENTRY, in place of the browser options there; True
    when they changed."""
    sessions = mcp().starts_module().module("sessions")
    names = {"--browser", "--browser-control", "--browser-profile", "--browser-tor-security", "-bw", "-bc", "-bp",
             "-bt"}
    with sessions.session_lock(entry["id"]):
        data = sessions.load(entry["id"])
        options, kept, index = list(data["options"]), [], 0
        while index < len(options):
            token = options[index]
            if token.split("=", 1)[0] in names:
                takes = "=" not in token and not (token in ("--browser", "-bw") and (
                    index + 1 >= len(options) or options[index + 1] not in browser().KINDS))
                index += 2 if takes else 1
                continue
            kept.append(token)
            index += 1
        if kept + option == options:
            return False
        data["options"] = kept + list(option)
        sessions.save(entry["id"], data)
    return True


def agent_told(a, record):
    """What the running agent learns of the browser: (True when its intro names it, the sentence said)."""
    b = browser()
    if not b.agent_drives(a):
        return False, "The agent reaches nothing of it (--browser-control human)."
    told = module("intro").refresh(record)
    where = f"its intro ({module('intro').PATH}) names it" if told else "its intro does not name it (none in this run)"
    if getattr(a, "browser", None) in b.BIDI_KINDS:
        return told, (f"The agent was started without it: its environment does not name the browser, {where}; tell "
                      f"it that the browser's WebDriver BiDi is at {b.BIDI_URL} and that python3 {b.MCP_PATH} --call "
                      "TOOL drives it from its shell (its MCP server sandbox-browser comes with its next start).")
    return told, (f"The agent was started without it: its environment does not name the browser, {where}; tell it "
                  f"that the browser's DevTools are at {b.CDP_URL}.")


def offers(record=None):
    """The kinds the question "which browser opens now?" offers, in its order: [{"kind", "name", "line", "available",
    "why"}] - each with the line that tells it apart (browser.KIND_LINES; behind Tor its Tor line)."""
    b = browser()
    tor = isinstance(record, dict) and record.get("vpn_type") == "tor"
    lines = b.KIND_LINES_TOR if tor else b.KIND_LINES
    found = [{"kind": kind, "name": b.NAMES[kind], "line": lines[kind], "available": True, "why": None}
             for kind in b.KINDS]
    for item in found:
        if item["kind"] == b.TORBROWSER and not tor:
            item.update(available=False, why="only in a Tor start (a Tor profile as --vpn): it starts no tor of its "
                                             "own")
    # In a Tor start Tor Browser first: the one that fits it.
    return sorted(found, key=lambda item: item["kind"] != b.TORBROWSER) if tor else found


def on_terminal():
    """Whether the command runs on a terminal that can answer a question (its standard input and error)."""
    try:
        return sys.stdin.isatty() and sys.stderr.isatty()
    except (AttributeError, ValueError, OSError):
        return False


def ask_kind(name, offered, ask=None, say=None):
    """The numbered question on a terminal: which browser opens now in NAME (OFFERED: offers()). The kind chosen; the
    first available one on a plain Enter."""
    say = say or (lambda line: print(line, file=sys.stderr))
    ask = ask or input
    usable = [item for item in offered if item["available"]]
    if not usable:
        raise Refused("no browser can be started here: " + "; ".join(
            f"{item['name']}: {item['why']}" for item in offered))
    say(f"Which browser opens now in {printable(name)}? (none is set for this session; it runs beside the agent and "
        "goes with the run)")
    for number, item in enumerate(offered, 1):
        say(f"  {number}) {item['name']} - {item['line']}" + ("" if item["available"] else
                                                              f" (not here: {item['why']})"))
    default = offered.index(usable[0]) + 1
    numbers = [str(offered.index(item) + 1) for item in usable]
    while True:
        try:
            answer = ask(f"Choose {' or '.join(numbers) if len(numbers) < 3 else ', '.join(numbers)} "
                         f"[{default}]: ").strip()
        except EOFError:
            raise Refused("no browser was chosen") from None
        if not answer:
            return offered[default - 1]["kind"]
        if answer in numbers:
            return offered[int(answer) - 1]["kind"]
        say(f"  {' or '.join(numbers)}, please (Ctrl+C: nothing is started)")


def remember_choice(entry, kind, control):
    """The kind started now, in the session's record (session.json "browser_chosen"): its next `browser start` - the
    app's, the web's, a terminal's - takes it without the question. Never raises."""
    sessions = mcp().starts_module().module("sessions")
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
        with sessions.session_lock(entry["id"]):
            data = sessions.load(entry["id"])
            if data.get("browser_chosen") != {"kind": kind, "control": control}:
                data["browser_chosen"] = {"kind": kind, "control": control}
                sessions.save(entry["id"], data)


def tor_browser_refusal(entry, record, option):
    """Why Tor Browser cannot start in this run now, with the way out (Refused), or None when it can: only in a Tor
    start (never one that starts its own tor), whose Tor has its SocksPort ready (run.json "tor_browser_socks", every
    Tor start of this sandbox-ai; an older one is restarted)."""
    shown = printable(entry["name"])
    if record.get("vpn_type") != "tor":
        vpn = launcher().load_vpn_module()
        tor = []
        for profile_name in vpn.list_profiles():
            with contextlib.suppress(OSError, ValueError):
                if (vpn.load_profile(profile_name) or {}).get("type") == "tor":
                    tor.append(profile_name)
        if not tor:
            # (no Tor profile yet: one made right here after a yes, then the restart behind it is offered - dead-end
            # round R19: "make a Tor profile (...), then sandbox-ai resume ..." to type)
            taken = set(vpn.list_profiles())
            free = next(name for name in ["anon", *(f"anon-{n}" for n in range(2, 100))] if name not in taken)
            if launcher().FIXES.next_offered(f"{shown} runs without Tor, and Tor Browser starts only behind a Tor "
                                             f"profile: make the Tor profile {free}",
                                             ["sandbox-ai", "vpn", "add", free, "--tor"]) == 0:
                tor.append(free)
        way = (f"restart it behind one of your Tor profiles: sandbox-ai resume {shown} --restart --vpn "
               f"{printable(tor[0])} {shlex.join(option)}" + (f" (yours: {', '.join(map(printable, tor))})"
                                                              if len(tor) > 1 else "")
               if tor else f"make a Tor profile (sandbox-ai vpn add anon --tor), then sandbox-ai resume {shown} "
                           f"--restart --vpn anon {shlex.join(option)}")
        return Refused(f"{shown} runs without Tor: Tor Browser starts only behind a Tor profile (--vpn), never with a "
                       f"tor of its own - its connections go to the Tor container's SocksPort alone; {way}",
                       "restart" if tor else "refused",
                       restart_words(entry["name"], ["--vpn", tor[0], *option]) if tor else None)
    if not record.get("tor_browser_socks") and launcher().machine_record(record):
        return Refused("Tor Browser does not run on macOS yet: no Tor start there opens its SocksPort (its view is a "
                       f"Linux host's only); Chromium or Firefox the agent drives: sandbox-ai browser start --control agent "
                       f"{shown}", "refused")
    if not record.get("tor_browser_socks"):
        restart = restart_words(entry["name"], option)
        return Refused(f"{shown}'s Tor has no SocksPort for Tor Browser - started by an older sandbox-ai, or in the "
                       "mode high or paranoid or under a policy that refuses Tor Browser (it opens only where Tor "
                       "Browser can run): restart it with Tor Browser (its conversation continues; the restart is "
                       f"checked as a start): sandbox-ai {shlex.join(restart)}", "restart", restart)
    return None


def start(name, kind=None, control=None, profile=None, keep=False, dry_run=False, out=print, run=None,
          popen=subprocess.Popen, sleep=time.sleep, choose=None, security=None):
    """`sandbox-ai browser start`: see the module's text. {"ok", "start", "run", "kind", "control", "profile",
    "container", "vnc", "cdp", "bidi", "kept", "agent_told", "notes", "message", "chosen_by"} (with DRY_RUN: "dry_run",
    "plan"). Without KIND: the session's own (browser.preset); when it predefines none, CHOOSE(name, offers()) gives
    it (a terminal's question), else Chromium (DEFAULT_KIND), said. "chosen_by": given, start, chosen, asked,
    default."""
    run = run or subprocess.run
    l, b = launcher(), browser()
    starts = mcp().starts_module()
    try:
        entry = starts.find(name)
        own = starts.module("sessions").load(entry["id"]) if entry.get("directory") else {}
    except (OSError, ValueError, KeyError, TypeError):
        own = {}
    saved = own.get("options") or [] if isinstance(own, dict) else []
    preset = b.preset(saved, own.get("browser_chosen") if isinstance(own, dict) else None)
    chosen_by = "given" if kind else preset["from"] if preset else None
    if not kind and preset:
        kind, control = preset["kind"], control or preset["control"]
    kind, control, profile, security = defaults(saved, kind, control, profile, security)
    option = words(kind, control, profile, security)
    entry, record, data = target(name, option)
    shown = printable(entry["name"])
    if chosen_by is None and not isinstance(record.get("browser"), dict):
        # Nothing predefines it: which browser opens now - asked on a terminal, else the default, said.
        if choose is not None:
            kind, chosen_by = choose(entry["name"], offers(record)), "asked"
            if kind not in b.KINDS:
                raise Refused(f"no such browser: {printable(kind)}")
        else:
            chosen_by = "default"
        option = words(kind, control, profile, security)
    chosen_by = chosen_by or "default"
    if kind == b.TORBROWSER and not isinstance(record.get("browser"), dict):
        refused = tor_browser_refusal(entry, record, option)
        if refused is not None:
            raise refused
    ended = browser_ended(record, run) if isinstance(record.get("browser"), dict) and not dry_run else None
    if ended:
        # Its container ended (its runtime killed, the container stopped or removed): what is left of it goes - its
        # output kept, as a stop keeps it - and it starts anew: `browser start` is the way on that `status` names.
        out(f"  {shown}: its browser did not run any more ({ended}): started anew")
        stop(name, out=lambda _line: None, run=run)
        entry, record, data = target(name, option)
    if isinstance(record.get("browser"), dict):
        have = record["browser"]
        if have.get("kind") == kind and have.get("control") == control:
            return {"ok": True, "start": entry["name"], "run": record.get("run"), "already": True, **shown_record(have),
                    "message": f"{shown} has its browser already ({b.NAMES.get(kind, kind)}, control {control})"}
        raise Refused(f"{shown} has a browser already ({printable(have.get('kind'))}, control "
                      f"{printable(have.get('control'))}): stop it first (sandbox-ai browser stop {shown})",
                      "browser-running")  # (its stop offered where it is said, then this start: r8 C8-8)
    # Checked with what was chosen said in full: OPTION leaves the defaults out (no --browser-control human, no
    # --browser-profile fresh), and the project file the start read comes before it (merge_config) - its
    # --browser-control agent would take the place of "you drive it" (review 2026-11-28).
    said = [("--browser-control", control), ("--browser-profile", profile)] + (
        [("--browser-tor-security", security or b.DEFAULT_SECURITY)] if kind == b.TORBROWSER else [])
    a = arguments(entry, record, data, option + [word for name, value in said if name not in option
                                                 for word in (name, str(value))])
    try:
        service = b.check(a, l.launcher_namespace())
    except ValueError as exc:
        raise Refused(str(exc)) from None
    for running in record.get("services") or []:  # the run's own services (its options may differ now)
        if isinstance(running, dict) and running.get("name") == b.NAME:
            raise Refused(f"the run has a service named {b.NAME}: that name is the sandbox's browser's")
    check_image(a, run)
    pod = record.get("pod") or l.pod_name(a, record["run"])
    container = services().container_name(pod, service)
    if dry_run:
        return mcp().project_note(a, {"ok": True, "dry_run": True, "start": entry["name"], "run": record.get("run"),
                                      "kind": kind, "control": control, "profile": service["profile"],
                                      "container": container, "plan": b.plan(a, l.launcher_namespace()),
                                      "notes": b.notes(a), "chosen_by": chosen_by,
                                      "message": f"{shown} would get its browser now: {shlex.join(option)}"})
    session = Path(record.get("session_dir") or "")
    if not record.get("session_dir") or not session.is_dir():
        raise Refused(f"{shown}: its session folder is not there; restart it with the browser: sandbox-ai "
                      f"{shlex.join(restart_words(entry['name'], option))}", "restart",
                      restart_words(entry["name"], option))

    def ask(request):
        try:
            return mcp().net_module().ask(record["directory"], request)
        except ValueError as exc:
            raise Refused(f"its supervisor: {printable(exc)}") from None
    with mcp().run_lock(record):
        current = starts.read_json(run_json(record)) or {}
        if isinstance(current.get("browser"), dict):
            raise Refused(f"{shown} got a browser meanwhile: sandbox-ai browser status {shown}")
        ask({"op": "component", "action": "add", "component": COMPONENT, "ports": list(service["ports"]),
             # (Tor Browser trusts no CA of the run: its connections pass the connection proxy by; the supervisor
             # writes the connection log's record of it, as a start's proxy does)
             "ca": bool(record.get("proxy", True)) and kind != b.TORBROWSER,
             **({"tor_browser": {"socks_port": b.TOR_BROWSER_SOCKS_PORT}} if kind == b.TORBROWSER else {})})
        b.write_config(a, session)
        for name, content in l.browser_session_files(a).items():  # browser_mcp.py: the agent's --call
            (session / name).write_text(content)
            (session / name).chmod(0o644)
        folder = b.prepare_folders(a, l.launcher_namespace(), pod)
        held = b.profile_dir(a, l.launcher_namespace())
        started = False
        try:
            with (l.state_dir_lock(held, "--browser-profile") if held is not None else contextlib.nullcontext()) as fd:
                try:
                    services().start_member(a, pod, service, session, l.launcher_namespace(), run,
                                            services().enforceable(a, l.launcher_namespace()))
                except ValueError as exc:
                    raise Refused(f"the browser did not start: {printable(exc)}", "failed") from None
                started = True
                if fd is not None:
                    keeper(a, container, fd, popen)
            why = wait_ready(a, record, service, ask, sleep)
            if why:
                started = False
                kept = remove(a, record, container, run)
                raise Refused(f"the browser did not come up ({why}); it was removed"
                              + (f" - its output: {kept}" if kept else ""), "failed")
        except BaseException:
            if started:  # (whatever failed after its start - its supervisor's answer -: never one without its record)
                remove(a, record, container, run)
            b.remove_vnc_dir(folder)
            raise
        shown_browser = {**b.record(a, pod), "added": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "live": True}
        starts.rewrite_json(run_json(record), {"browser": shown_browser, "components_added": added_entries(
            record, {"component": COMPONENT, "option": option, "time": shown_browser["added"]})})
    note = f"{b.NAMES[kind]}, control {control}, profile {service['profile']}" + (
        f", security {b.security_of(a)}, not inspected (its connections go straight to Tor's SocksPort, past the "
        "connection proxy)" if kind == b.TORBROWSER else "")
    note_event(entry, record, "component-add", note)
    told, telling = agent_told(a, record)
    if not told:
        module("intro").refresh(record)  # (its other sections stay as they were; never raises)
    kept = False
    if keep:
        try:
            kept = keep_options(entry, option) or True
        except (OSError, ValueError) as exc:
            out(f"  not kept for its later starts: {printable(exc)}")
    l.LOG.info("browser", f"browser start {entry['name']}: {shlex.join(option)}" + (" (kept)" if kept else ""))
    notes = b.notes(a)
    where = ("the app's Browser button shows it" if b.human_sees(a) else f"its WebDriver BiDi: {b.BIDI_URL}"
             if kind in b.BIDI_KINDS else f"its DevTools: {b.CDP_URL}")
    message = (f"{shown} has its browser now ({b.NAMES[kind]}, control {control}; {where})"
               + (", kept for its later starts" if kept else "") + f". {telling}")
    if chosen_by == "default":
        message = (f"no browser is set for {shown}: {b.NAMES[kind]}, the default (give KIND to choose another: "
                   f"{', '.join(b.KINDS)}). " + message)
    remember_choice(entry, kind, control)
    out(message)
    for line in notes:
        out(f"  {printable(line)}")
    if not keep:
        out(f"  its later starts get it with --keep or at its stop (sandbox-ai keep {shown})")
    return mcp().project_note(a, {"ok": True, "start": entry["name"], "run": record.get("run"), "already": False,
                                  **shown_record(shown_browser), "profile": service["profile"], "kept": bool(kept),
                                  "agent_told": told, "notes": notes, "message": message,
                                  "chosen_by": chosen_by}, out)


def shown_record(record):
    return {key: record.get(key) for key in ("kind", "control", "container", "vnc", "cdp", "bidi", "tor")}


def defaults(saved, kind=None, control=None, profile=None, security=None):
    """(kind, control, profile, security): those given, else the start's own options' (--browser KIND ... in SAVED: the
    Board added it after the run began), else chromium, human, fresh, None (Tor Browser's own default level)."""
    b = browser()

    def value(names):
        for index, token in enumerate(saved):
            head, _, tail = token.partition("=")
            if head in names:
                if tail:
                    return tail
                if index + 1 < len(saved) and not saved[index + 1].startswith("-"):
                    return saved[index + 1]
                return ""
        return None
    given = value(("--browser", "-bw"))
    kind = kind or (given if given in b.KINDS else None) or b.DEFAULT_KIND
    control = control or value(("--browser-control", "-bc")) or "human"
    profile = profile or value(("--browser-profile", "-bp")) or "fresh"
    security = security or value(("--browser-tor-security", "-bt")) or None
    return kind, control, profile, security if security in b.SECURITY_LEVELS else None


def stop(name, out=print, run=None):
    """`sandbox-ai browser stop START`: its browser's container ended now (its output kept in the run's log folder),
    its display's folder removed, run.json without it. {"ok", "start", "run", "stopped", "container", "message"}."""
    run = run or subprocess.run
    entry, record, _ = target(name, words(), need_live=False)
    shown = printable(entry["name"])
    have = record.get("browser") if isinstance(record.get("browser"), dict) else None
    if have is None:
        raise Refused(f"{shown} has no browser now")
    a = run_namespace(record)
    container = have.get("container") or f"{record.get('pod')}-service-{COMPONENT}"
    if not isinstance(container, str) or not container.endswith(f"-service-{COMPONENT}"):
        raise Refused(f"{shown}: its browser's container is not known")
    with mcp().run_lock(record):
        failed = []
        kept = remove(a, record, container, run, failed=failed)
        if failed:  # (still there: run.json keeps it, so the same stop removes it once Podman can)
            raise not_removed(shown, "its browser", failed)
        browser().remove_vnc_dir(browser().vnc_dir(a))
        mcp().starts_module().rewrite_json(run_json(record), {"browser": None, "components_added": added_entries(
            record)})
    with contextlib.suppress(ValueError):
        mcp().net_module().ask(record["directory"], {"op": "component", "action": "remove", "component": COMPONENT})
    note_event(entry, record, "component-remove", f"{have.get('kind')}, control {have.get('control')}")
    module("intro").refresh(record)
    message = (f"{shown}: its browser was stopped" + (f" (its output: {kept})" if kept else "")
               + ("; the agent's environment still names it (it was started with it)" if not have.get("live") else ""))
    out(message)
    return {"ok": True, "start": entry["name"], "run": record.get("run"), "stopped": True, "container": container,
            "message": message}


def restart_without(record, sandbox_path, out=print, run=None, popen=subprocess.Popen, sleep=time.sleep):
    """`sandbox-ai workspace remove`'s last step: the browser of the run RECORD that has SANDBOX_PATH mounted is made
    again without it. A mount is not taken from a running container (and an agent-driven Chromium could still read
    file:///workspaces/NAME), so: `browser stop`, then `browser start` with the settings it had (kind, control,
    profile, Tor Browser's security: from the options that started it) - its tabs are closed, said in one line. When it
    cannot be started again (the run cannot take one while it runs, the image is gone, ...) it stays stopped, said with
    the reason and the command. True: something was done (and said); False: the run has no browser, the browser does
    not have that folder, or the run still lists it (nothing was taken away)."""
    starts = mcp().starts_module()
    current = starts.read_json(run_json(record)) or {}
    have = current.get("browser") if isinstance(current.get("browser"), dict) else None
    if have is None:
        return False
    mounted = [path for path in have.get("workspaces") or [] if isinstance(path, str)]
    mounted += [item.get("sandbox") for item in have.get("workspace_mounts") or [] if isinstance(item, dict)]
    if sandbox_path not in mounted:
        return False
    if any(item.get("sandbox") == sandbox_path for item in module("workspaces").listing({**record, **current})):
        return False
    name = record.get("run") or record.get("start") or record.get("name")  # (find: a name, an id or the run's id)
    shown = printable(record.get("name") or record.get("start") or name)
    try:
        entry, _, data = target(name, words(), need_live=False)
        added = [item for item in current.get("components_added") or []
                 if isinstance(item, dict) and item.get("component") == COMPONENT and isinstance(item.get("option"), list)]
        saved = [str(word) for word in (added[-1]["option"] if added else (data or {}).get("options") or [])]
        kind, control, profile, security = defaults(saved, have.get("kind"), have.get("control"), None,
                                                    have.get("security"))
        stop(entry["name"], out=lambda text: None, run=run)
    except (Refused, ValueError, OSError) as exc:
        out(f"  warning: the session's browser still has {printable(sandbox_path)} mounted (it could not be stopped: "
            f"{printable(exc)}): sandbox-ai browser stop {shown}")
        return True
    try:
        start(entry["name"], kind, control, profile, out=lambda text: None, run=run, popen=popen, sleep=sleep,
              security=security)
    except (Refused, ValueError, OSError) as exc:
        out(f"  the session's browser was stopped (it had {printable(sandbox_path)} mounted, which only a new container "
            f"takes away) and was not started again: {printable(exc)}; sandbox-ai browser start {shown}")
        return True
    out(f"  the session's browser was restarted without {printable(sandbox_path)} (its open tabs are closed)")
    return True


ENDED_STATES = ("exited", "stopped", "dead", "removed")  # a container in one of them runs no browser any more


def run_namespace(record):
    """What podman_command and vnc_dir take of the run RECORD (run.json)."""
    from types import SimpleNamespace
    return SimpleNamespace(podman_url=None, backend="podman", control_dir=Path(record["directory"]),
                           run_id=record["run"])


def container_state(a, container, run=None):
    """The browser's container CONTAINER as Podman has it now: {"status", "running", "ended", "exit_code",
    "oom_killed", "finished"} ("removed" when Podman knows none of that name); None when Podman gave no answer."""
    run = run or subprocess.run
    try:
        done = run(launcher().podman_command(a, "container", "inspect", container), stdin=subprocess.DEVNULL,
                   capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        if "no such container" in (done.stderr or "").lower():
            return {"status": "removed", "running": False, "ended": True, "exit_code": None, "oom_killed": False,
                    "finished": None}
        return None
    try:
        state = json.loads(done.stdout)[0]["State"]
        status = str(state.get("Status") or "").lower()
    except (ValueError, LookupError, TypeError, AttributeError, RecursionError):
        return None
    code = state.get("ExitCode")
    return {"status": status, "running": status == "running", "ended": status in ENDED_STATES,
            "exit_code": code if isinstance(code, int) and not isinstance(code, bool) else None,
            "oom_killed": state.get("OOMKilled") is True,
            "finished": state.get("FinishedAt") if isinstance(state.get("FinishedAt"), str) else None}


def ended_words(found):
    """How the browser's container ended (container_state), short: the display's "gone" when nothing in it said."""
    if found["status"] == "removed":
        return "its container is gone (removed)"
    how = [f"exit status {found['exit_code']}"] if found.get("exit_code") is not None else []
    if found.get("oom_killed"):
        how.append("killed by the out-of-memory killer: its memory limit was reached")
    elif found.get("exit_code") == 137:
        how.append("killed (SIGKILL)")
    return f"its container ended ({'; '.join(how) or found['status']})"


def browser_ended(record, run=None):
    """The words of why the browser RECORD names (run.json "browser") does not run any more - its runtime gave up
    (its display's "gone"), its container ended or was removed -, else None (it runs, or Podman did not answer)."""
    have = record.get("browser") if isinstance(record.get("browser"), dict) else None
    container = (have or {}).get("container")
    if not isinstance(container, str) or not container.endswith(f"-service-{COMPONENT}") or \
            not record.get("directory") or not record.get("run"):
        return None
    a = run_namespace(record)
    shown = browser().display_state(browser().vnc_dir(a))
    if (shown or {}).get("gone"):
        return shown["gone"]
    found = container_state(a, container, run)
    return ended_words(found) if ended_for_certain(found, shown) else None


def ended_for_certain(found, shown):
    """The browser's container (FOUND: container_state) ended - not one still to come: run.json names the browser from
    the start's first moment, its container is made later (with its pod, the image checked); Podman's "no such
    container" with no display state (SHOWN: its runtime never ran) is that one. Taken for removed, the app's view
    said "its container is gone" and stopped trying while the browser came up (check 5, 2027-01-01)."""
    return found is not None and found["ended"] and not (found["status"] == "removed" and shown is None)


def serve_view_again(record, have, found):
    """macOS (podman machine): the host's relay to the display of the browser HAVE (browser.start_view_relay, started
    with the browser only) started again when nothing serves its socket while the browser's container runs (FOUND:
    container_state) - it ended (killed, crashed) and the app's view said "Remote closed - connecting again…" for two
    minutes, then only that, the browser running on (check 5, 2027-01-01). True when it was started."""
    l = launcher()
    a = run_namespace(record)
    a.browser_control = have.get("control")
    b = browser()
    if found is None or not found.get("running") or not b.human_sees(a) or not l.on_machine(a):
        return False
    namespace = l.launcher_namespace()
    folder = b.vnc_dir(a, namespace)
    if not folder.is_dir():
        return False
    try:
        return b.start_view_relay(b.view_dir(a, namespace), [folder, Path(record["directory"])],
                                  b.view_command(a, namespace, record.get("pod"))) is not None
    except (OSError, ValueError) as exc:  # (said where it is asked; the view goes on trying)
        print(f"sandbox-ai browser: {printable(str(record.get('run')))}: its view's relay was not started again: "
              f"{printable(exc)}", file=sys.stderr)
        return False


def status(name, run=None):
    """`sandbox-ai browser status START`: the browser the running start has, or none; whether one can be added now.
    A browser whose container ended (nothing in it could say so: its runtime killed, the container stopped or
    removed) is said so in "display" "gone", as its runtime's own end is; "container": what Podman says of it."""
    entry, record, data = target(name, words(), need_live=False)
    have = record.get("browser") if isinstance(record.get("browser"), dict) else None
    data = data if isinstance(data, dict) else {}
    state, found = None, None
    if have and record.get("directory") and record.get("run"):
        a = run_namespace(record)
        state = browser().display_state(browser().vnc_dir(a))
        container = have.get("container")
        if isinstance(container, str) and container.endswith(f"-service-{COMPONENT}"):
            found = container_state(a, container, run)
        if ended_for_certain(found, state) and not (state or {}).get("gone"):
            state = {"size": None, "max": None, "min": None, "resizable": False, "why": None, "refused": False,
                     "root": None, "ended": None, **(state or {}), "gone": ended_words(found)}
    view = "served again" if have and record.get("directory") and record.get("run") and \
        serve_view_again(record, have, found) else None
    return {"ok": True, "start": entry["name"], "run": record.get("run"),
            **({"view": view} if view else {}),
            "browser": shown_record(have) if have else None,
            # its display's word (display.json): "refused" with why - the name of its X socket was another process's -
            # and "root": why its browser runs as the pod's root (without capabilities), not as its own user
            "display": state, "container": found,
            "added_live": bool(have and have.get("live")),
            "can_start": have is None and COMPONENT in (record.get("components_live") or []),
            # what a start without KIND takes (None: it asks which browser opens now) and what it offers
            "predefined": browser().preset(data.get("options"), data.get("browser_chosen")),
            "offers": offers(record)}


def open_target(name, text, dry_run=False, out=print, cwd=None):
    """`sandbox-ai browser open START URL|PATH`: TEXT opened in the browser of the running start now - a new tab in
    Chromium, Firefox and Tor Browser started again on it (browser.request_open through its VNC folder, which only
    you and the browser's container reach). TEXT: an http(s) address, or a file of one of the start's workspaces (the
    browser has them mounted read-only, at the paths the agent sees): its path on this machine (CWD: what a relative
    one is relative to), the agent's path (/work/...) or a file:/// URL of that - and nothing else (browser.open_file_url,
    then the runtime's own gate in the container, browser_runtime.file_url_path). A browser of an older sandbox-ai has no
    workspace mounted: refused with the way out (stop it and start it again, code restart-browser); none without a browser
    (no-browser); a workspace added after it started is not in it (said). {"ok", "start", "run", "kind", "control",
    "url", "path" (in the sandbox; None for an address), "notes", "message"} (with DRY_RUN: "dry_run", nothing written)."""
    b = browser()
    entry, record, _ = target(name, words(), need_live=False)
    shown = printable(entry["name"])
    have = record.get("browser") if isinstance(record.get("browser"), dict) else None
    if have is None:
        raise Refused(f"{shown} has no browser now: sandbox-ai browser start {shown} gives it one", "no-browser")
    kind = have.get("kind")
    if not isinstance(text, str) or not text.strip():
        raise Refused("nothing to open: give an http(s) address or the path of a file in a workspace")
    from types import SimpleNamespace
    folder = b.vnc_dir(SimpleNamespace(control_dir=Path(record["directory"]), run_id=record["run"]))
    if not folder.is_dir():
        raise Refused(f"{shown}: its browser's display folder is not there (is the browser running?): sandbox-ai "
                      f"browser stop {shown}, then browser start {shown}", "restart-browser")
    roots, path, notes = None, None, []
    if text[:5].lower() == "http:" or text[:6].lower() == "https:":
        if not b.OPEN_URL.fullmatch(text):
            raise Refused("only an http(s) address of printable ASCII (no space or control character) is opened")
        url = text
    else:
        mounted = have.get("workspace_mounts")
        if not isinstance(have.get("workspaces"), list) or not isinstance(mounted, list):
            raise Refused(f"{shown}: its browser was started by an older sandbox-ai, which mounts no workspace into it "
                          "(or none whose host folder its record names) - so no file opens there. Stop it and start it "
                          f"again: sandbox-ai browser stop {shown}, then sandbox-ai browser start {shown}",
                          "restart-browser")
        if not mounted:
            raise Refused(f"{shown}: its browser has no workspace mounted ({printable(have.get('workspaces_why') or 'none')})",
                          "no-workspace")
        listed = [item for item in module("workspaces").listing(record) if item.get("kind", "dir") == "dir"
                  and isinstance(item.get("host"), str) and isinstance(item.get("sandbox"), str)]

        def same(item, other):  # (the same folder at the same path: the browser's mount is the run's workspace)
            return (item["sandbox"] == other.get("sandbox") and isinstance(other.get("host"), str)
                    and os.path.realpath(item["host"]) == os.path.realpath(other["host"]))
        pairs = [(item["host"], item["sandbox"]) for item in listed if any(same(item, m) for m in mounted
                                                                           if isinstance(m, dict))]
        left = [(item["host"], item["sandbox"]) for item in listed if (item["host"], item["sandbox"]) not in pairs]
        roots = [inside for _, inside in pairs]
        try:
            url, path = b.open_file_url(text, pairs, cwd)
        except ValueError as exc:
            try:  # (a folder of the run its browser does not have as it is now: added, or replaced, after it started)
                found = bool(left) and b.open_file_url(text, left, cwd)
            except ValueError:
                found = False
            if found:
                raise Refused(f"{shown}: {printable(text)} is in a workspace the browser does not have as the run has "
                              "it now (added while the session runs, or removed and added again after the browser "
                              "started): the browser has only the folders it started with. Stop it and start it again "
                              f"to get this one: sandbox-ai browser stop {shown}, then sandbox-ai browser start "
                              f"{shown}", "restart-browser") from None
            raise Refused(printable(exc)) from None
        if kind in b.BIDI_KINDS:
            notes.append(f"{b.NAMES.get(kind, kind)} is started again on it: its open tabs are closed")
        if kind == b.TORBROWSER:
            notes.append("Tor Browser: the file is local, but whatever the page loads from the network comes through Tor "
                         "(and is not inspected by the connection proxy)")
    where = "you do not see it: its control is the agent's" if not have.get("vnc") else "the app's Browser button shows it"
    shown_what = printable(path or url)
    if dry_run:
        message = f"{shown} would open {shown_what} in its {b.NAMES.get(kind, kind)}"
        out(message)
        return {"ok": True, "dry_run": True, "start": entry["name"], "run": record.get("run"), "kind": kind,
                "control": have.get("control"), "url": url, "path": path, "notes": notes, "message": message}
    try:
        b.request_open(folder, url, roots)
    except (OSError, ValueError) as exc:
        raise Refused(printable(exc), "failed") from None
    message = f"{shown}: opening {shown_what} in its {b.NAMES.get(kind, kind)} ({where})"
    out(message)
    for line in notes:
        out(f"  {printable(line)}")
    return {"ok": True, "start": entry["name"], "run": record.get("run"), "kind": kind, "control": have.get("control"),
            "url": url, "path": path, "notes": notes, "message": message}


SIZE_WAIT = 8  # seconds: the runtime takes a size within a second, x11vnc follows


def size(name, value, out=print, sleep=time.sleep, clock=time.monotonic):
    """`sandbox-ai browser size START WIDTHxHEIGHT`: its browser's display at that size now - not only scaled: the X
    screen and the browser's window are resized (browser.request_size; its runtime does it and says so in the VNC
    folder's DISPLAY_STATE). "fit" (the view's size) is the app's own: it knows the view. {"ok", "start", "size",
    "message"}."""
    b = browser()
    try:
        wanted = b.parse_size(value)
    except ValueError as exc:
        raise Refused(str(exc)) from None
    entry, record, _ = target(name, words(), need_live=False)
    shown = printable(entry["name"])
    have = record.get("browser") if isinstance(record.get("browser"), dict) else None
    if have is None:
        raise Refused(f"{shown} has no browser now: sandbox-ai browser start {shown}", "no-browser")
    from types import SimpleNamespace
    folder = b.vnc_dir(SimpleNamespace(control_dir=Path(record["directory"]), run_id=record["run"]))
    state = b.display_state(folder)
    if state is None or not state["resizable"]:
        why = (state or {}).get("why") or "its runtime says nothing of its display's size"
        raise Refused(f"{shown}: its browser's display keeps its size ({why}); a browser started by this sandbox-ai "
                      f"can change it: sandbox-ai browser stop {shown}, then browser start {shown}", "restart-browser")
    if not (state["min"][0] <= wanted[0] <= state["max"][0] and state["min"][1] <= wanted[1] <= state["max"][1]):
        raise Refused(f"{shown}: its display is {state['min'][0]}x{state['min'][1]} at the least and "
                      f"{state['max'][0]}x{state['max'][1]} at the most")
    if state["size"] == list(wanted):
        message = f"{shown}: its browser's display is {wanted[0]}x{wanted[1]} already"
        out(message)
        return {"ok": True, "start": entry["name"], "size": list(wanted), "message": message}
    b.request_size(folder, *wanted)
    deadline = clock() + SIZE_WAIT
    while True:
        sleep(0.25)
        state = b.display_state(folder) or state
        if state["size"] == list(wanted) or clock() > deadline:
            break
    if state["size"] != list(wanted):
        raise Refused(f"{shown}: its browser's display did not take {wanted[0]}x{wanted[1]}"
                      + (f" ({state['why']})" if state.get("why") else " (its runtime did not answer)"), "failed")
    note_event(entry, record, "component-change", f"display {wanted[0]}x{wanted[1]}")
    message = f"{shown}: its browser's display is {wanted[0]}x{wanted[1]} now (the app's view shows it so)"
    out(message)
    return {"ok": True, "start": entry["name"], "size": list(wanted), "message": message}


# --- the command ------------------------------------------------------------------------------------------------------

def parser():
    b = browser()
    p = argparse.ArgumentParser(prog="sandbox-ai browser", formatter_class=module("agents_live").help_style,
                                description="The sandbox's own browser (--browser) for a start while it runs: the "
                                            "same container beside the agent, on its network, as a start gives it.")
    commands = p.add_subparsers(dest="command", required=True)
    starting = commands.add_parser("start", help="start the browser of a running start now")
    starting.add_argument("start", metavar="START", help="the running start (sandbox-ai list)")
    starting.add_argument("kind", metavar="KIND", nargs="?", choices=b.KINDS,
                          help="chromium, firefox or torbrowser (Tor Browser: only in a Tor start); without it the "
                               "session's own (its --browser, the kind chosen before), else asked on a terminal (which "
                               "browser opens now), else chromium")
    starting.add_argument("--control", choices=b.CONTROLS,
                          help="who drives it: human (the default: you, in the app), agent or both (on "
                               f"127.0.0.1:{b.CDP_PORT} in the sandbox: Chromium's DevTools, Firefox's and Tor "
                               "Browser's WebDriver BiDi)")
    starting.add_argument("--profile", metavar="fresh|session|DIR",
                          help="its profile: fresh (the default: gone with the run), session (kept with the session) "
                               "or a folder of yours")
    starting.add_argument("--tor-security", choices=b.SECURITY_LEVELS,
                          help="Tor Browser's security level (as --browser-tor-security; default safer)")
    starting.add_argument("--size", metavar="WIDTHxHEIGHT",
                          help=f"its display's size once it runs ({b.MIN_SCREEN[0]}x{b.MIN_SCREEN[1]} to "
                               f"{b.MAX_SCREEN[0]}x{b.MAX_SCREEN[1]}, e.g. 1600x1000; the default is "
                               f"{b.SCREEN.rsplit('x', 1)[0]}); the same as sandbox-ai browser size START WIDTHxHEIGHT "
                               "after it started")
    starting.add_argument("--keep", action="store_true", help="also put --browser into the start's options (its "
                                                              "later starts)")
    starting.add_argument("--yes", action="store_true", help="no question: without KIND the session's own, else "
                                                             "chromium")
    starting.add_argument("--dry-run", action="store_true", help="every check and the plan; nothing is started")
    starting.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    stopping = commands.add_parser("stop", help="end the browser of a running start")
    stopping.add_argument("start", metavar="START")
    stopping.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    sizing = commands.add_parser("size", help="its browser's display at another size now (not only scaled)")
    sizing.add_argument("start", metavar="START")
    sizing.add_argument("size", metavar="WIDTHxHEIGHT",
                        help=f"{b.MIN_SCREEN[0]}x{b.MIN_SCREEN[1]} to {b.MAX_SCREEN[0]}x{b.MAX_SCREEN[1]}, e.g. "
                             "1600x1000 (the app's Display size also fits it to its view)")
    sizing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    opening = commands.add_parser("open", help="open an http(s) address or a file of the start's workspace in its browser")
    opening.add_argument("start", metavar="START")
    opening.add_argument("target", metavar="URL|PATH",
                         help="an http(s) address, or a file or folder of one of the start's workspaces: its path on "
                              "this machine, the agent's path (/work/a.html) or a file:/// URL of that (read-only "
                              "there; nothing outside the workspaces opens)")
    opening.add_argument("--dry-run", action="store_true", help="every check; nothing is opened")
    opening.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    showing = commands.add_parser("status", help="the browser a running start has, and whether one can be added")
    showing.add_argument("start", metavar="START")
    showing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    return p


def restart_browser_offered(name, error, command, out=print, read=None, terminal=None):
    """The browser of the start NAME stands in the way of COMMAND (ERROR: browser-running - another one runs -, or
    restart-browser - it must start anew for open or size): asked once on a terminal (--fix: done unasked), then
    stopped - for open and size started again as it was (its kind, control and profile) - and True: the caller does
    COMMAND again. False: nobody to ask, declined, or it failed (said) - the refusal stands (r8 C8-8: "stop it first
    (sandbox-ai browser stop NAME)" was a line to type)."""
    fixes = launcher().FIXES
    if not (fixes.on_terminal() if terminal is None else terminal) and not fixes.assumed():
        return False
    print(f"sandbox-ai browser: {printable(error)}", file=sys.stderr)
    question = ("stop its browser now and start this one? [Y/n]" if error.code == "browser-running"
                else "stop its browser and start it again now? [Y/n]")
    if not fixes.assumed() and fixes.answer(question, read) not in fixes.YES[:5]:
        return False
    try:
        _, record, _ = target(name, words(), need_live=False)
        have = dict(record.get("browser")) if isinstance(record.get("browser"), dict) else {}
        stop(name, out=out)
        if error.code == "restart-browser" and command != "start" and have.get("kind"):
            start(name, have.get("kind"), have.get("control"), have.get("profile"), out=out,
                  security=have.get("tor_security"))
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"sandbox-ai browser: {printable(exc)}", file=sys.stderr)
        return False
    return True


def browser_start_offered(name, error, out=print):
    """The start NAME has no browser for open or size (ERROR): asked once on a terminal (--fix: done unasked), its
    browser started - the session's own kind, else the default - and True: the caller goes on. False: nobody to ask,
    declined, or the start failed (said) - the refusal stands (dead-end r9 s5a: "sandbox-ai browser start NAME gives
    it one" was a line to type)."""
    if not launcher().FIXES.step_asked(f"{printable(name)} has no browser now: start one",
                                       ["sandbox-ai", "browser", "start", name]):
        return False
    try:
        start(name, None, out=out)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"sandbox-ai browser: {printable(error)}", file=sys.stderr)
        print(f"sandbox-ai browser: {printable(exc)}", file=sys.stderr)
        return False
    return True


def main(argv, out=print):
    args = parser().parse_args(argv)
    as_json = getattr(args, "json", False)
    talk = (lambda line: print(line, file=sys.stderr)) if as_json else out

    asking = args.command == "start" and not as_json and not args.yes and not args.kind and on_terminal()

    def chosen(name, offered):
        args.kind = ask_kind(name, offered)  # (asked once: a second try after a fix takes the answer)
        return args.kind

    def work():
        if args.command == "start":
            wanted = args.size and browser().parse_size(args.size)  # (out of bounds: refused before anything starts)
            result = start(args.start, args.kind, args.control, args.profile, args.keep, args.dry_run, out=talk,
                           choose=chosen if asking and not args.kind else None, security=args.tor_security)
            if wanted and not args.dry_run and isinstance(result, dict) and result.get("ok"):
                try:
                    result["size"] = size(args.start, f"{wanted[0]}x{wanted[1]}", out=talk)["size"]
                except (OSError, ValueError, RuntimeError) as exc:  # (it runs: its display stays as it is, said)
                    talk(f"sandbox-ai browser: started, but {printable(exc)}")
            return result
        if args.command == "stop":
            return stop(args.start, out=talk)
        if args.command == "size":
            return size(args.start, args.size, out=talk)
        if args.command == "open":
            return open_target(args.start, args.target, args.dry_run, out=talk)
        return status(args.start)
    try:
        try:
            result = work()
        except Refused as exc:
            if exc.code in ("browser-running", "restart-browser") and not as_json and \
                    restart_browser_offered(args.start, exc, args.command, out=talk):
                result = work()  # (its browser stopped - and started again for open and size -: the same again)
            elif exc.code == "no-browser" and not as_json and browser_start_offered(args.start, exc, out=talk):
                result = work()  # (it has its browser now: the open or the size again - dead-end r9 s5a)
            elif not getattr(exc, "fixes", None) or as_json:
                raise
            else:
                # The image is missing: offered on a terminal, as a start offers it (fixes.py); built, tried again once.
                launcher().offer_fixes(exc, about="this command", again="run it again")
                result = work()
    except (OSError, ValueError, RuntimeError) as exc:
        if as_json:
            out(json.dumps({"ok": False, "error": printable(exc), "code": getattr(exc, "code", "refused"),
                            "restart": getattr(exc, "restart", None), "build": getattr(exc, "build", None)}, indent=2))
        else:
            print(f"sandbox-ai browser: {printable(exc)}", file=sys.stderr)
            offered = launcher().FIXES.restart_offered(exc)  # (asked on a terminal, done here - audit r2, C14)
            if offered is not None:
                return offered
        return 1
    if as_json:
        out(json.dumps(result, indent=2))
    elif args.command == "status":
        have = result["browser"]
        out(f"{printable(result['start'])}: " + (f"{have['kind']}, control {have['control']}"
                                                 + (" (added while it runs)" if result["added_live"] else "")
                                                 if have else "no browser" + (
                                                     f"; sandbox-ai browser start {printable(result['start'])} gives "
                                                     "it one now" if result["can_start"] else "")))
        shown = result.get("display") or {}
        name = printable(result["start"])
        if shown.get("gone"):  # (its runtime gave up, its container ended: said first, with what starts it anew)
            out(f"  error: its browser does not run: {printable(shown['gone'])} - sandbox-ai browser start {name} "
                "starts it anew")
            # (started anew right here when asked - dead-end r9 s5a)
            restart_browser_offered(result["start"], Refused(f"{name}: its browser does not run", "restart-browser"),
                                    "status", out=out)
        elif shown.get("ended"):
            count = shown["ended"]["count"]
            out(f"  its browser ended {'once' if count == 1 else f'{count} times'} (last: "
                f"{printable(shown['ended']['why'])}); started again")
        if shown.get("refused"):
            out(f"  its display was refused: {printable(shown.get('why') or '?')}")
        if shown.get("root"):  # (its own user could not be had: said by its runtime, browser_runtime.main)
            out(f"  its browser runs as the pod's root (without capabilities), not as its own user: "
                f"{printable(shown['root'])}")
        if not have and result["can_start"]:  # (one started right here when asked - dead-end r9 s5a)
            browser_start_offered(result["start"], Refused(f"{name} has no browser now", "no-browser"), out=out)
    elif args.command == "start" and result.get("dry_run"):
        out(result["message"])
        for line in result["notes"]:
            out(f"  {printable(line)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
