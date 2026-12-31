#!/usr/bin/env python3
"""More agents for a session while it runs (`sandbox-ai agents`).

  sandbox-ai agents list START [--json]                          the agents of a start: its own, companions, helpers
  sandbox-ai agents add START AGENT [--helper] [--dry-run] [--restart [ANSWERS]] [--json]
  sandbox-ai agents remove START AGENT [--helper] [--json]
  sandbox-ai agents swap START AGENT [--yes] [--dry-run] [ANSWERS] [--json]   the start's own agent replaced (a restart)
  ANSWERS (as sandbox-ai resume's, for the start a restart makes; a terminal is asked without them, nobody else is):
  --again | --again-only ID | --no-again (what its run released for the run), --take-kept | --no-take-kept (what you
  kept 'always' for the project that it does not read)
  sandbox-ai attach START --agent AGENT                          the terminal of a companion (each has its own)

Every companion has a terminal of its own (0.2.53): one --with at the start (the guard starts it with the agent:
agent_sandbox.companion_tabs) and one added while it runs alike - a tmux session agent-AGENT in the sandbox.

Two ways, chosen with --helper:

- A companion (the default): AGENT in this same sandbox - its container, namespaces, workspace, rules, connection
  proxy, approvals and taint - as `--with AGENT` gives it at a start, added while the sandbox runs. It gets what such
  a start gives it (its login, its defaults in the HOME, its telemetry switched off, its provider's hosts) and runs in
  a tmux session of its own in the sandbox (agent-AGENT), started by the sandbox's own tmux server, inside the
  agent's confinement; then its process is compared with the lead's from inside (namespaces, no_new_privs, seccomp,
  capabilities, user, LSM label) - one difference and it is ended again. Only where the start has everything else for
  it: its image holds the agent (a team image), the agent needs no read-only configuration of its own (Claude Code,
  Codex, OpenCode), no rules hold for the agent's own tools (their hooks are read-only mounts), Podman. Otherwise
  the refusal names the restart that gives it (sandbox-ai resume START --restart --with AGENT; --restart does it).
- A helper (--helper): AGENT in a sandbox of its own on the same /work, an MCP server `ask` of the lead -
  `sandbox-ai mcp attach --helper AGENT START --live` (a tainted lead's tasks to it are asked).

Not kept for the start's later starts: a companion added live goes with the run (resume --restart --with AGENT keeps
one); a helper attached live is kept, as `mcp attach` keeps it.

Also a team made of a running start: `sandbox-ai team from-session START` (team.py), its members added and removed
while it runs (team add-member, team remove-member). The API for programs: docs/AGENTS_LIVE_API.md.
"""
import argparse
import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import threading

HERE = Path(__file__).resolve().parent
AGENTS = ("claude", "codex", "opencode", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "opencode2",
          "pi", "omp", "vibe", "zcode")
SCRIPT = "companion-{agent}.sh"                 # in the run's session folder (the sandbox sees it read-only)
SCRIPT_TARGET = "/sandbox/session/companion-{agent}.sh"
TMUX_SESSION = "agent-{agent}"                  # the companion's tmux session in the sandbox
INSIDE_LIMIT = 64 << 10                         # bytes of what the check inside the sandbox may answer
INSIDE_SECONDS = 60
HELPER_TERMINAL = ["activity", "--session", "{start}", "--follow", "--kind", "mcp"]
# What a companion is started with, per agent: its interactive program (what --with's agent is typed as in the shell).
COMMANDS = {"claude": ["claude"], "codex": ["codex"], "opencode": ["opencode"]}

_modules = {}
LOADING = threading.Lock()


def module(name):
    with LOADING:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_agents_live", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


def mcp():
    return module("mcp")


def launcher():
    return mcp().launcher()


def sessions():
    return mcp().starts_module().module("sessions")


def printable(text):
    return launcher().printable(str(text))


def title(agent):
    return launcher().AGENT_TITLES.get(agent, agent)


class Refused(ValueError):
    """Nothing was done: CODE (docs/AGENTS_LIVE_API.md), RESTART: the words after sandbox-ai that give it with a new
    start, or None; DATA: more of the answer."""

    def __init__(self, text, code="refused", restart=None, **data):
        super().__init__(text)
        self.code, self.restart, self.data = code, restart, data


def check_agent(agent):
    if agent not in AGENTS:
        raise Refused(f"no agent {printable(agent)}; one of {', '.join(AGENTS)}", "unknown")
    return agent


# --- the running start ---------------------------------------------------------------------------------------------

def run_mode(entry):
    """The security mode of the running start ENTRY (its run.json), or None."""
    with contextlib.suppress(Exception):
        record = mcp().net_module().running().get(entry.get("run") or "") or {}
        mode = record.get("mode") if isinstance(record.get("mode"), dict) else {}
        return mode.get("name")
    return None


def agent_words(exc, entry, agent=None, way="companion"):
    """(text, code, restart) of mcp.live_target's refusal EXC (NotLive: an attach's words, of MCP servers and --live)
    for adding AGENT to the start ENTRY - WAY "companion" (in its sandbox), "helper" (a sandbox of its own) or
    "remove" - in the words of agents: the start's real state, and what works."""
    shown = printable(entry["name"])
    reason, state = getattr(exc, "reason", None), getattr(exc, "state", None) or entry.get("state")
    named, option = (title(agent), agent) if agent else ("the agent", "AGENT")
    words = ["--helper", option] if way == "helper" else ["--with", option]
    add = shlex.join(["sandbox-ai", "agents", "add", entry["name"], option, *(["--helper"] if way == "helper" else [])])
    restart = ["resume", entry["name"], "--restart", *words]
    if reason == "server":
        return f"{shown} is an MCP server's sandbox: agents are added to an agent's start", "refused", None
    if reason == "paused" and module("fixes").paused_by_canary(entry.get("directory") or ""):
        # (a canary's pause is the human's alone to lift - its words and code: weekly review 2026-12-27, B22)
        paused = module("fixes").canary_refusal(entry["directory"], shown, "resume it" + (
            "" if way == "remove" else f" and add {named}"))
        return str(paused), paused.code, None
    if way == "remove" and reason in ("not-running", "no-run", "paused"):
        return (f"{shown} is {state}: an agent added while it ran went with its run" if reason != "paused" else
                f"{shown} is paused: resume it first (sandbox-ai resume {shown})"), \
            "paused" if reason == "paused" else "not-running", None
    if reason == "paused":
        return (f"{shown} is paused: {named} joins a running start - resume it (sandbox-ai resume {shown}), then: "
                f"{add}"), "paused", None
    if reason == "not-running" and state in ("stopped", "ended"):
        # (its start with the agent is the way on: asked on a terminal and done there - audit r4, Q6)
        return (f"{shown} is {state}: start it with {named} (its conversation continues): sandbox-ai resume "
                f"{shlex.join([entry['name'], *words])}"), "not-running", ["resume", entry["name"], *words]
    if reason == "not-running" and state == "orphaned":
        return (f"{shown} is orphaned (its sandbox runs on without its launcher): stop it (sandbox-ai stop {shown}), "
                f"then start it with {named}: sandbox-ai resume {shlex.join([entry['name'], *words])}"), \
            "not-running", None
    if reason == "not-running":
        return f"{shown} does not run ({state}): {named} is added to a running start", "not-running", None
    if reason == "no-kept-start":
        mode = run_mode(entry)
        why = "the security mode paranoid keeps none" if mode == "paranoid" else "--no-keep"
        anew = f"start anew with --with {option} (in its sandbox) or --helper {option} (in a sandbox of its own)"
        if mode in ("high", "paranoid"):  # (whose modes take no other agent: a team does)
            lead = entry.get("agent") if entry.get("agent") in AGENTS else "LEAD"
            anew = (f"the mode {mode} takes no other agent in a start, a team in high does: sandbox-ai team start "
                    f"NAME --agents {lead},{option} -- --mode high (or {anew} in the mode medium)")
        return (f"{shown} runs without a kept start ({why}), so nothing of it is kept to start {named} with: "
                f"{named} comes only with a new start - end it (sandbox-ai stop {shown}); {anew}"), "refused", None
    if reason == "starting":  # (its run not registered yet: try again once it runs)
        return str(exc), "starting", None
    if reason == "no-run":
        return f"{shown}: its run is not found (has it ended?)", "not-running", None
    if reason == "too-old":
        how = f"{add} --restart" if way != "helper" else f"sandbox-ai {shlex.join(restart)}"
        return (f"{shown} was started by an older sandbox-ai, which takes no agent while it runs: {named} comes with "
                f"a restart (its conversation continues): {how}"), "too-old", restart
    if reason == "remote":
        how = f"{add} --restart" if way != "helper" else f"sandbox-ai {shlex.join(restart)}"
        return (f"{shown} runs on another machine (--podman-url): {named} joins it only with a restart (its "
                f"conversation continues): {how}"), "restart", restart
    return str(exc), "refused", None


def target(start, agent=None, way="companion"):
    """(entry, record, data): the running agent start START, its run (run.json, "directory") and its kept start
    (session.json) - mcp.live_target's checks (running, a kept start, not paused, of a sandbox-ai that takes parts
    while it runs, on this host); Refused otherwise, in the words of adding AGENT so (agent_words: WAY)."""
    try:
        return mcp().live_target(start)
    except ValueError as exc:
        if getattr(exc, "reason", None) is None:  # (a canary's refusal keeps its code: the app's own question)
            raise Refused(str(exc), "canary-paused" if getattr(exc, "code", None) == "canary-paused" else
                          "refused") from None
        entry = mcp().starts_module().find(start)
        text, code, restart = agent_words(exc, entry, agent, way)
        raise Refused(text, code, restart) from None


def inside(entry, record, argv, timeout=INSIDE_SECONDS):
    """(exit status, standard output) of ARGV run in the sandbox of ENTRY through its shell relay - inside the agent's
    confinement (sessions.shell), nothing of it on the host. The output is the sandbox's: bounded, never executed."""
    data = sessions().load(entry["id"])
    l = launcher()
    shown = printable(entry["name"])
    if l.machine_record(data):  # macOS: the relay's client in the container (sessions.shell_machine)
        found = {}

        def runner(command, check=False):
            done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                                  check=False)
            found["out"] = done.stdout[:INSIDE_LIMIT]
            return done
        status = sessions().shell_machine(data, list(argv), False, runner=runner)
        return status, found.get("out", b"").decode("utf-8", "replace")
    socket_path = sessions().relay_socket(sessions().session_dir(entry["id"]), data, "shell")
    if not os.path.lexists(socket_path):
        raise Refused(f"{shown} has no shell relay (started by an older sandbox-ai, or without tmux): restart it "
                      f"(sandbox-ai resume {shown} --restart)", "too-old", ["resume", entry["name"], "--restart"])
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err, open(os.devnull, "rb") as nothing:
        try:
            status = l.shell_client(str(socket_path), list(argv), tty=False, stdin=nothing.fileno(),
                                    stdout=out.fileno(), stderr=err.fileno())
        except RuntimeError as exc:
            raise Refused(f"{shown}: {exc}", "not-running") from None
        out.seek(0)
        return status, out.read(INSIDE_LIMIT).decode("utf-8", "replace")


# What runs inside the sandbox (through its shell relay, with the sandbox's own Python): it starts, ends or lists the
# companions' tmux sessions and compares the new process with the lead's. Standard library only, one JSON line out.
INSIDE = r'''
import json, os, subprocess, sys
proc, action, agent, script = sys.argv[1:5]
session = "agent-" + agent
NAMESPACES = ("mnt", "pid", "net", "ipc", "uts", "user", "cgroup")
CAPS = ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
def tmux(*words):
    try:
        done = subprocess.run(["tmux", *words], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=20)
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, "", str(exc)
    return done.returncode, done.stdout.decode("utf-8", "replace").strip(), done.stderr.decode("utf-8", "replace").strip()[-300:]
def account(pid):
    found = {}
    base = os.path.join(proc, str(pid))
    with open(os.path.join(base, "status")) as stream:
        for line in stream:
            key, _, value = line.partition(":")
            if key in (*CAPS, "NoNewPrivs", "Seccomp", "Seccomp_filters", "Uid", "Gid"):
                found[key] = " ".join(value.split())
    for name in NAMESPACES:
        try:
            found["ns:" + name] = os.readlink(os.path.join(base, "ns", name))
        except OSError:
            found["ns:" + name] = None
    try:
        with open(os.path.join(base, "attr", "current")) as stream:
            found["label"] = stream.read().strip("\x00\n ") or None
    except OSError:
        found["label"] = None
    return found
def pane(target):
    status, out, _ = tmux("display-message", "-p", "-t", target, "#{pane_pid}")
    return int(out) if status == 0 and out.isdigit() else None
def verdict(pid):
    lead = pane("sandbox:agent")
    reference = account(lead if lead else "self")
    mine = account(pid)
    problems = []
    if mine.get("NoNewPrivs") != "1":
        problems.append("no_new_privs is off")
    if mine.get("Seccomp") != "2":
        problems.append("no seccomp filter")
    held = [key for key in CAPS if int(mine.get(key) or "0", 16)]
    if held:
        problems.append("capabilities: " + ", ".join(held))
    for key in ("Seccomp_filters", "Uid", "Gid", "label", *("ns:" + n for n in NAMESPACES)):
        if mine.get(key) != reference.get(key):
            problems.append(key + " differs from the agent's")
    checks = {"reference": "the agent" if lead else "the sandbox's shell", "no_new_privs": mine.get("NoNewPrivs"),
              "seccomp": mine.get("Seccomp"), "seccomp_filters": mine.get("Seccomp_filters"),
              "capabilities": "none" if not held else ", ".join(held),
              "namespaces": "same" if all(mine.get("ns:" + n) == reference.get("ns:" + n) for n in NAMESPACES) else "differ",
              "user": mine.get("Uid"), "lsm": mine.get("label")}
    return {"ok": not problems, "pid": pid, "problems": problems, "checks": checks}
answer = {}
if action == "start":
    if tmux("has-session", "-t", "=" + session)[0] == 0:
        answer = {"started": False, "already": True}
    else:
        status, _, said = tmux("new-session", "-d", "-s", session, "-n", agent, "-c", "/work", "sh " + script)
        pid = pane("=" + session + ":") if status == 0 else None
        if status != 0 or pid is None:
            answer = {"started": False, "error": "tmux did not start it: " + (said or "its window ended at once")}
        else:
            try:
                answer = {"started": True, "verified": verdict(pid)}
            except OSError as exc:
                answer = {"started": True, "verified": {"ok": False, "pid": pid, "problems": ["it ended before it was checked: " + str(exc)]}}
            if not answer["verified"]["ok"]:
                tmux("kill-session", "-t", "=" + session)
                answer["ended"] = True
elif action == "stop":
    there = tmux("has-session", "-t", "=" + session)[0] == 0
    if there:
        tmux("kill-session", "-t", "=" + session)
    answer = {"stopped": there}
elif action == "list":
    status, out, _ = tmux("list-sessions", "-F", "#{session_name}")
    answer = {"sessions": [line for line in out.splitlines() if line.startswith("agent-")] if status == 0 else []}
print(json.dumps(answer))
'''


def run_inside(entry, record, action, agent):
    """INSIDE's ACTION (start, stop, list) for AGENT in the sandbox of ENTRY: its JSON answer; Refused when it gives
    none (the relay, or the sandbox's Python, not there)."""
    status, out = inside(entry, record, ["/usr/bin/python3", "-I", "-S", "-c", INSIDE, "/proc", action, agent,
                                         SCRIPT_TARGET.format(agent=agent)])
    line = next((line for line in reversed(out.splitlines()) if line.strip()), "")
    try:
        answer = json.loads(line)
    except (ValueError, RecursionError):
        answer = None
    if status != 0 or not isinstance(answer, dict):
        raise Refused(f"{printable(entry['name'])}: the sandbox did not answer (exit status {status}): "
                      f"{printable(line[-300:]) or 'nothing'}", "failed")
    return answer


# --- what a start with --with AGENT would give, checked now -----------------------------------------------------------

def with_arguments(data, record, agent, start=None):
    """The start's arguments with --with AGENT, checked as its start checks them (mcp.start_arguments: the policy,
    the security mode, the project file; check_companions: --offline, --llm, OpenCode beside OpenCode 2) and against
    the security mode the run has now if that is another one; Refused with the start's own words."""
    l = launcher()
    try:
        with ways_out(start or record.get("name") or data.get("name") or "START", helper=False, agent=agent):
            a = mcp().start_arguments(data, ["--with", agent], run=record)
            # (its own terminal's command carries what its model needs: Codex's --profile in a run with --llm)
            a.live_companion = agent
            l.check_companions(a)
    except ValueError as exc:
        raise Refused(str(exc)) from None
    mode = (record.get("mode") or {}).get("name") if isinstance(record.get("mode"), dict) else None
    if mode in l.MODES.NAMES and mode != a.mode:
        found = l.MODES.widening(l.launcher_namespace(), a, mode)
        if found:
            raise Refused(f"{found[0][0]} widens the security mode {mode} of this run: {found[0][1]}")
    return a


def live_companions(record):
    """The agents added to the run RECORD while it runs (run.json companions_live)."""
    value = record.get("companions_live")
    return [agent for agent in value if agent in AGENTS] if isinstance(value, list) else []


def tab_companions(record):
    """The agents --with of the run RECORD's start that have a terminal of their own (run.json companion_tabs: a
    tmux session agent-AGENT the guard started with the agent's; 0.2.53)."""
    value = record.get("companion_tabs")
    started = record.get("companions") if isinstance(record.get("companions"), list) else []
    return [agent for agent in value if agent in AGENTS and agent in started] if isinstance(value, list) else []


def terminal_companions(record):
    """Every agent beside the lead of RECORD with a terminal of its own: those of its start (tab_companions), then
    those added while it runs."""
    return list(dict.fromkeys([*tab_companions(record), *live_companions(record)]))


def tab_session_there(entry, record, agent):
    """Whether AGENT's tmux session (its terminal) is still in the sandbox of ENTRY: True or False; None when that
    cannot be said (the start does not run, its shell relay gives no answer). Review 2026-12-02 r3-9: a companion of
    the start whose program exited has its session gone - its terminal is no more, whatever the run's record says."""
    if entry.get("state") != "running":
        return None
    try:
        found = run_inside(entry, record, "list", agent).get("sessions", [])
    except Refused:
        return None
    return TMUX_SESSION.format(agent=agent) in found


def opened_hosts(data, record, a, agent):
    """The hosts a start with --with AGENT (A) opens for AGENT that the running start without it (DATA's own, its
    run RECORD's project file) does not: its provider's (none with --no-provider-defaults or --local-config, as at a
    start)."""
    l = launcher()
    if a.offline or a.no_provider_defaults or a.local_config or getattr(a, "llm", None):
        return []  # (in a run with --llm the agent uses the run's LLM server: no provider's host of its own)
    try:
        own = set(l.allowed_hosts(mcp().start_arguments(data, run=record)))
    except ValueError:
        own = set()
    return [host for host in l.PROVIDERS.get(agent, []) if host not in own]


def companion_plan(start, agent):
    """What `agents add START AGENT` would do: {"entry", "record", "data", "a", "would": "live" | "already",
    "opened", "why": None} - or Refused, with "restart" where only a new start gives it."""
    check_agent(agent)
    entry, record, data = target(start, agent)
    shown = printable(entry["name"])
    lead = record.get("agent") or data.get("agent")
    if agent == lead:
        raise Refused(f"{title(agent)} is the agent of {shown} already")
    # (the companions added while it runs come along: a restart for this one ended their terminals without a word)
    restart = ["resume", entry["name"], "--restart", "--with", agent,
               *[word for other in live_companions(record) if other != agent for word in ("--with", other)]]
    revive = False
    if agent in tab_companions(record):
        if tab_session_there(entry, record, agent) is not False:
            raise Refused(f"{title(agent)} is in {shown} already (--with at its start): its terminal is sandbox-ai "
                          f"attach {shown} --agent {agent}", "exists", terminal=["attach", entry["name"], "--agent",
                                                                                 agent])
        revive = True  # (its program ended and its tmux session with it: started again below, as a live add does)
    elif agent in (record.get("companions") or []):
        raise Refused(f"{title(agent)} is in {shown} already (--with at its start): type {agent} in its shell", "exists")
    a = with_arguments(data, record, agent, entry["name"])
    plan = {"entry": entry, "record": record, "data": data, "a": a, "would": "live", "why": None,
            "opened": opened_hosts(data, record, a, agent), "revive": revive}
    if agent in live_companions(record):
        plan["would"] = "already"
        return plan
    why = launcher().live_companion_refusal(a, agent, record)
    if why:
        refused = restart_refusal(entry["name"], a, agent)
        if refused:
            # (the restart would refuse it too: no restart offered - its own words name what works)
            raise Refused(f"{title(agent)} cannot join {shown} while it runs ({why}), and a new start with it is "
                          f"refused too: {refused}")
        raise Refused(f"{title(agent)} cannot join {shown} while it runs: {why}. A new start gives it (the sandbox is "
                      f"started again, its conversation continues): sandbox-ai {shlex.join(restart)}", "restart",
                      restart)
    if not isinstance(record.get("session_dir"), str) or not record.get("agent_home"):
        raise Refused(f"{shown} has no session folder or HOME on this host to give {title(agent)} what it needs",
                      "too-old", restart)
    return plan


def restart_refusal(start, a, agent):
    """Why the new start that would give AGENT --with to START (A: its arguments with --with AGENT, checked as a
    companion added while it runs) is refused, or None: a start's own check of its companions, which a companion
    added while it runs is spared in part (its own command carries what its model on the run's --llm server needs:
    COMPANION_NEEDS_ARGUMENTS)."""
    view = copy.copy(a)
    view.live_companion, view.other_agents_llm = None, {}
    try:
        with ways_out(start, helper=False, agent=agent), contextlib.redirect_stderr(io.StringIO()):
            launcher().check_companions(view)
    except ValueError as exc:
        return str(exc)
    return None


def script_text(agent, env, start, prelude=(), arguments=()):
    """The companion's script in the session folder: its variables, PRELUDE (its device sign-in), then its program
    in /work (with ARGUMENTS: what its model on the run's LLM server needs, Codex's --profile)."""
    lines = [f"# sandbox-ai: {title(agent)} added to {start} while it runs (sandbox-ai agents add); it ends with "
             "this sandbox, or with sandbox-ai agents remove"]
    for name in sorted(env):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or re.search(r"[\0\n\r]", str(env[name])):
            raise ValueError(f"the variable {name!r} of {agent} cannot be written into its script")
        lines.append(f"export {name}={shlex.quote(str(env[name]))}")
    lines += ["cd /work || exit 1", *prelude, f"exec {shlex.join([*COMMANDS[agent], *arguments])}"]
    return "\n".join(lines) + "\n"


def write_script(record, agent, text):
    """TEXT as the companion's script in the run's session folder, replaced in one step, never through a link (the
    sandbox reads the folder read-only; only the host writes it)."""
    folder = Path(record["session_dir"])
    path = folder / SCRIPT.format(agent=agent)
    temporary = folder / f".{path.name}.{os.getpid()}"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise
    return path


def record_companion(record, agent, add=True):
    path = Path(record["directory"]) / "run.json"
    starts = mcp().starts_module()
    current = starts.read_json(path) or {}
    kept = [name for name in live_companions(current) if name != agent]
    starts.rewrite_json(path, {"companions_live": kept + ([agent] if add else [])})


def allow_hosts(entry, hosts, out):
    """HOSTS opened for the run of ENTRY now, through `sandbox-ai net allow` and its checks (the security mode, the
    administrator's policy, the run's VPN)."""
    if not hosts:
        return
    said, why = [], []
    argv = ["allow", entry["name"], *[word for host in hosts for word in ("--allow-host", host)]]
    try:
        status = mcp().net_module().main(argv, out=said.append, brief=True, prog="agents", err=why.append)
    except (OSError, ValueError) as exc:
        raise Refused(f"the hosts of its provider ({', '.join(hosts)}) were not opened: {exc}") from None
    if status not in (0, None):
        # net allow's own words (its refusal: the run's supervisor gone, the mode, the policy) are the reason
        reason = " ".join(line.removeprefix("sandbox-ai agents: ") for line in why) or " ".join(said)
        raise Refused(f"the hosts of its provider ({', '.join(hosts)}) were not opened: "
                      f"{printable(reason)[-600:] or f'it gave no reason (exit status {status})'}")


def add_companion(start, agent, dry_run=False, restart=False, out=print, answers=()):
    """`agents add START AGENT`: AGENT as a companion in the running sandbox of START (module docstring)."""
    try:
        plan = companion_plan(start, agent)
    except Refused as exc:
        # (a run of an older sandbox-ai, too: its refusal names this restart)
        if exc.code not in ("restart", "too-old") or not exc.restart or not restart or dry_run:
            if dry_run and exc.code == "restart":
                return {"ok": True, "dry_run": True, "would": "restart", "start": start, "agent": agent,
                        "restart": exc.restart, "why": str(exc)}
            raise
        return restart_with(start, agent, exc.restart, out, answers)
    entry, record, data, a = plan["entry"], plan["record"], plan["data"], plan["a"]
    shown = printable(entry["name"])
    result = {"ok": True, "start": entry["name"], "run": record.get("run"), "agent": agent, "kind": "companion",
              "session": TMUX_SESSION.format(agent=agent), "terminal": ["attach", entry["name"], "--agent", agent],
              "opened": plan["opened"]}
    mcp().project_note(a, result)  # (a project file changed under it: said, never obeyed)
    if dry_run:
        return {**result, "dry_run": True, "would": plan["would"],
                "revive": plan["revive"],
                "message": (f"{title(agent)}'s program in {shown} had ended: it would run again in its tmux session"
                            if plan["revive"] else f"{title(agent)} would join {shown} in its sandbox") + (
                    f"; this opens {', '.join(plan['opened'])} for the run" if plan["opened"] else "")}
    if plan["would"] == "already":
        found = run_inside(entry, record, "list", agent)
        if TMUX_SESSION.format(agent=agent) in found.get("sessions", []):
            return {**result, "added": "already", "opened": [], "message": f"{title(agent)} runs in {shown} already "
                    f"(its terminal: sandbox-ai attach {shown} --agent {agent})"}
    login = launcher().prepare_live_companion_home(a, agent, record["agent_home"])
    skill = companion_skill_live(record, agent)
    allow_hosts(entry, plan["opened"], out)
    write_script(record, agent, script_text(agent, launcher().live_companion_environment(a, agent), entry["name"],
                                            launcher().live_companion_prelude(a, agent),
                                            launcher().live_companion_arguments(a, agent)))
    answer = run_inside(entry, record, "start", agent)
    verified = answer.get("verified") if isinstance(answer.get("verified"), dict) else None
    if answer.get("error") or (verified is not None and not verified.get("ok")):
        with contextlib.suppress(OSError):
            (Path(record["session_dir"]) / SCRIPT.format(agent=agent)).unlink()
        why = answer.get("error") or "; ".join(str(p) for p in verified.get("problems") or [])[:500]
        mcp().LOG.warning("agents", f"add {agent} to {entry['name']}: refused: {why}")
        raise Refused(f"{title(agent)} was not added to {shown}: {printable(why)}" + (
            " - it was ended again" if verified is not None else ""), "refused" if verified is not None else "failed",
            verified=verified)
    if not plan["revive"]:  # (one of the start's own companions stays that: no second row in the list)
        record_companion(record, agent)
    result.update(added="already" if answer.get("already") else "live", login=login, verified=verified, skill=skill)
    words = {"kept": "its login in the sandbox HOME", "none": "no login of its own",
             "missing": "no login of it in this sandbox: it asks in its terminal - a login of the login store or this "
                        "host is copied in only by a start, which also writes a refreshed one back (sandbox-ai resume "
                        f"{shown} --restart --with {agent})"}
    result["message"] = (f"{title(agent)} runs again in {shown} (its program had ended; {words[login]}). Its terminal: "
                         f"sandbox-ai attach {shown} --agent {agent}") if plan["revive"] else (
                         f"{title(agent)} joined {shown} in its sandbox ({words[login]}"
                         + (f"; {', '.join(plan['opened'])} opened for this run" if plan["opened"] else "")
                         + f"). Its terminal: sandbox-ai attach {shown} --agent {agent}. It goes with this run; its "
                         f"later starts get it with: sandbox-ai resume {shown} --restart --with {agent}"
                         + (" (and its sandbox-ai skill, which its folder there gets only at a start)"
                            if skill == "restart" else ""))
    mcp().LOG.info("agents", f"add {agent} to {entry['name']}: live, checked: {verified and verified.get('checks')}")
    sessions_event(entry, "companion-add", agent=agent)
    out(result["message"])
    for note in result.get("notes") or []:
        out(f"  note: {note}")
    return result


def companion_skill_live(record, agent):
    """AGENT's own sandbox-ai skill for a companion added to the running sandbox of RECORD (its run.json), as a start
    with --with AGENT gives it (kits.stage_companion_skills): "live" - put into a skills folder the run mounts from its
    kit staging (`kits attach`'s, read-only in the sandbox; the agent sees it at once); "restart" - the folder AGENT
    reads is not one of them (a new mount needs a new start: `resume --restart --with AGENT` gives it); None - the run
    has no kit folders (--no-default-kit, a run of an older sandbox-ai)."""
    kits = launcher().load_kits_module()
    live = record.get("kits_live")
    session = record.get("session_dir")
    if not isinstance(live, dict) or not isinstance(live.get("staging"), str) or not isinstance(live.get("kinds"), dict) \
            or not isinstance(session, str) or "skills" not in kits.LAYOUT.get(agent, {}):
        return None
    staging = Path(live["staging"])
    if staging != Path(session) / "kits" or staging.is_symlink() or not staging.is_dir() or \
            staging.stat().st_uid != os.getuid():
        return None
    staged = [(staging / kind, dest) for kind, dest in live["kinds"].items()
              if isinstance(kind, str) and kind == "skills" and isinstance(dest, str)]
    if f"/root/{kits.LAYOUT[agent]['skills']}" not in {dest for _, dest in staged}:
        return "restart"
    folder = staging / "skills"
    if folder.is_symlink() or not folder.is_dir():
        return None
    kits.stage_companion_skills(record.get("agent"), [agent], staging, staged)
    return "live"


def restart_with(start, agent, restart, out, answers=()):
    """`agents add START AGENT --restart`: the start started again with --with AGENT (sandbox-ai resume --restart:
    its checks first; a start that would fail leaves it running as it was). ANSWERS: the resume's answers to its
    questions - release again what the run released for the run (--again, --again-only ID, --no-again), take in what
    you kept 'always' (--take-kept, --no-take-kept): without a terminal nobody is asked (review 2026-12-21 R2-2)."""
    starts = mcp().starts_module()
    out(f"sandbox-ai agents: {printable(start)} is started again with --with {agent}")
    why = []
    restart = [*restart, *answers]
    status = starts.main(restart, out=out, err=why.append)
    if status not in (0, None):
        reason = "\n".join(line.removeprefix("sandbox-ai resume: ") for line in why)
        raise Refused(f"{printable(start)} was not started again with {title(agent)}: "
                      f"{printable(reason)[-1500:] or f'it gave no reason (exit status {status})'}", "failed")
    return {"ok": True, "start": start, "agent": agent, "kind": "companion", "added": "restart",
            "restart": restart, "terminal": ["attach", start],
            "message": f"{printable(start)} runs again with {title(agent)} beside its agent (type {agent} in its shell)"}


def sessions_event(entry, event, **details):
    with contextlib.suppress(Exception):
        sessions().activity_event(entry["id"], event, **details)


def remove_companion(start, agent, out=print):
    """`agents remove START AGENT`: a companion added live ended (its tmux session) and taken out of the run."""
    check_agent(agent)
    entry, record, data = target(start, agent, "remove")
    shown = printable(entry["name"])
    if agent in (record.get("companions") or []):
        raise Refused(f"{title(agent)} is in {shown} from its start (--with): only a new start goes without it: "
                      f"sandbox-ai resume {shown} --restart --drop-option with={agent}", "restart",
                      ["resume", entry["name"], "--restart", "--drop-option", f"with={agent}"])
    if agent not in live_companions(record):
        raise Refused(f"{title(agent)} was not added to {shown} while it runs", "unknown")
    answer = run_inside(entry, record, "stop", agent)
    with contextlib.suppress(OSError):
        (Path(record["session_dir"]) / SCRIPT.format(agent=agent)).unlink()
    record_companion(record, agent, add=False)
    sessions_event(entry, "companion-remove", agent=agent)
    message = (f"{title(agent)} " + ("was ended and " if answer.get("stopped") else "had ended; it is ")
               + f"taken out of {shown}. What was opened for it stays open for this run (sandbox-ai net revoke "
                 f"{shown} --allow-host HOST takes a host back)")
    mcp().LOG.info("agents", f"remove {agent} from {entry['name']}")
    out(message)
    return {"ok": True, "start": entry["name"], "agent": agent, "kind": "companion",
            "removed": "live" if answer.get("stopped") else "not running", "message": message}


# --- helpers: mcp attach --helper AGENT START --live --------------------------------------------------------------------

def helper_extra(agent, model=None, provider=False, yes=False):
    """The launcher options that say where a helper's model runs in a run with --llm: --llm-for AGENT=MODEL (on the
    run's server) or AGENT=provider (its own provider: the human's choice), and --yes (a question answered)."""
    if model and provider:
        raise Refused("--model names a model of the run's LLM server; --provider is the helper's own provider: give "
                      "one")
    return [*(["--llm-for", f"{agent}={'provider' if provider else model}"] if model or provider else []),
            *(["--yes"] if yes else [])]


def live_commands(start, helper=True):
    """COMMANDS for the launcher's other_agent_llm: the `agents add` that adds an agent so to START (HELPER: as a
    helper where the refusal does not say)."""
    def commands(other, provider=False, model=None, helper=None, default=helper):
        as_helper = default if helper is None else helper
        return shlex.join(["sandbox-ai", "agents", "add", str(start), other, *(["--helper"] if as_helper else []),
                           *(["--provider"] if provider else []), *(["--model", model] if model else [])])
    return commands


def mode_way_out(start, agent, helper):
    """MODE_WAY_OUT for the launcher's security modes: the way out of a widening for AGENT added to the running START -
    its restart in the laxer mode with it (a running start's mode is its run's; `sandbox-ai mode` alone keeps the
    mode of its saved options, which an addition is checked against)."""
    def way(given, mode):
        words = ["resume", str(start), "--restart", "--mode", mode, "--helper" if helper else "--with", agent]
        return (f"leave it out, or start {printable(start)} again in the mode {mode} with it (its conversation "
                f"continues): sandbox-ai {shlex.join(words)}")
    return way


@contextlib.contextmanager
def ways_out(start, helper=True, agent=None):
    """While it lasts, the launcher's refusals for another agent (AGENT) name `agents add` on START as their ways out,
    and a security mode's refusal the restart of START in a laxer mode."""
    l = launcher()
    asked, way = l.OTHER_AGENT_COMMANDS, getattr(l, "MODE_WAY_OUT", None)
    l.OTHER_AGENT_COMMANDS = live_commands(start, helper)
    if agent:
        l.MODE_WAY_OUT = mode_way_out(start, agent, helper)
    try:
        yield
    finally:
        l.OTHER_AGENT_COMMANDS = asked
        if agent:
            l.MODE_WAY_OUT = way


def where_of(a, agent):
    """Where AGENT's model runs as a helper of the start A (other_agent_where), or None."""
    with contextlib.suppress(Exception):
        return launcher().other_agent_where(a, agent)
    return None


def helper_refused(exc):
    """EXC (mcp's refusal of a helper's attach) as a Refused that keeps what gives it: only a restart (macOS, a server
    linked to a service: code "restart" with its words - asked on a terminal, offered by the app and the web), else
    its words (dead-end round R07: the restart was lost, its command left as text to type)."""
    if isinstance(exc, Refused):
        return exc
    words = getattr(exc, "restart", None)
    if getattr(exc, "code", None) == "restart" and isinstance(words, list) and words:
        return Refused(str(exc), "restart", [str(word) for word in words])
    return Refused(str(exc))


def add_helper(start, agent, dry_run=False, out=print, model=None, provider=False, yes=False):
    check_agent(agent)
    extra = helper_extra(agent, model, provider, yes)
    entry, record, data = target(start, agent, "helper")
    with ways_out(entry["name"], agent=agent):  # (a refusal's ways out: this command's words)
        if dry_run:
            try:
                # (as a dry run: it asks nothing - the launcher says the question and the option that answers it)
                a, name = mcp().live_arguments(data, record, helper=agent, extra=[*extra, "--dry-run"])
                if launcher().machine_record(record):  # (macOS: only a restart gives it - as the add says it)
                    raise mcp().machine_refusal(entry, name, agent, extra)
                # The helper's own start checks too, as its start runs them (its image, folders, variables, VPN):
                # what the add would refuse after the yes, said by its dry run.
                servers = {**mcp().definitions(a.project_document), **(getattr(a, "helper_definitions", None) or {})}
                problems = mcp().start_problems(a, [name], servers)[0]
            except ValueError as exc:
                raise helper_refused(exc) from None
            if problems:
                raise Refused(f"{title(agent)} cannot help {printable(entry['name'])} now: "
                              + mcp().problems_text(problems, about="its helper"))
            where = where_of(a, agent)
            return mcp().project_note(a, {
                "ok": True, "dry_run": True, "would": "live", "start": entry["name"], "agent": agent,
                "kind": "helper", "server": name, "where": where,
                "message": f"{title(agent)} would help {printable(entry['name'])} in a sandbox of its own on the "
                           "same /work" + (f" (its model: {where})" if where else "")})
        try:
            result = mcp().attach_live(None, start, helper=agent, out=out, extra=extra)
        except (ValueError, RuntimeError) as exc:  # (RuntimeError: the helper's sandbox did not start)
            raise helper_refused(exc) from None
    return {"ok": True, "kind": "helper", **result, "agent": agent,
            "terminal": [word.format(start=result["start"]) for word in HELPER_TERMINAL]}


def remove_helper(start, agent, out=print):
    check_agent(agent)
    try:
        result = mcp().detach(None, start, helper=agent, live=True, out=out)
    except ValueError as exc:
        raise Refused(str(exc)) from None
    return {"ok": True, "kind": "helper", **result, "agent": agent}


# --- the listing ------------------------------------------------------------------------------------------------------

HELPER_NAME = re.compile(rf"helper-({'|'.join(AGENTS)})-[0-9a-f]{{8}}")


def team_of(name):
    """{"name", "role", "members", "sessions"} of the team the start NAME leads or is a member of, or None."""
    team = module("team")
    for found in team.names():
        try:
            data = team.load(found)
        except ValueError:
            continue
        sessions_ = {agent: team.session_of(data, agent) for agent in data["members"]}
        for agent, session in sessions_.items():
            if session == name:
                return {"name": found, "role": "lead" if agent == data["lead"] else "member",
                        "members": list(data["members"]), "sessions": sessions_,
                        "live_members": bool(data.get("live_members"))}
    return None


def llm_offer(record):
    """What a run with --llm (run.json "llm": NAME[:MODEL]) offers another agent: {"server", "kind", "model" (the
    lead's), "models" (the server's that fit, the lead's first), "one_model" (a server that holds one model at a time:
    another unloads the lead's - asked first), "helper" (the agents that can use it), "why" ({agent: why not})}; None
    for a run without --llm, or a server this host no longer knows."""
    value = record.get("llm")
    if not isinstance(value, str) or not value:
        return None
    llm = module("llm")
    name, _, rest = value.partition(":")
    try:
        found = llm.endpoint(name)
    except (ValueError, OSError):
        return None
    model = rest.split(",")[0] if rest else found.get("model")
    models = list(dict.fromkeys(m for m in [model, *(found.get("models") or [])] if isinstance(m, str) and m))
    can, why = [], {}
    for agent in AGENTS:
        problem = llm.agent_problem(found, agent)
        if problem:
            why[agent] = f"{title(agent)} cannot use {name}: {problem}"
        else:
            can.append(agent)
    return {"server": name, "kind": found["kind"], "model": model, "models": models,
            "one_model": found["kind"] == "lmstudio", "helper": can, "why": why,
            # the run's VPN (behind it, a helper with its own provider logs in to it through the tunnel)
            "vpn": record.get("vpn_profile") if isinstance(record.get("vpn_profile"), str) else None}


def helper_refusal(start, agent, llm=False, codes=None):
    """Why AGENT cannot be added to the running START as a helper now (its add's dry run: the same checks), or None. In
    a run with --llm (LLM) one that cannot use the run's server may still help with its own provider - your choice,
    asked first (can.llm says which): it counts as one that can. CODES: {agent: the refusal's code} is filled in (a
    "restart": it helps with a restart - can.helper_restart)."""
    try:
        add_helper(start, agent, dry_run=True, out=lambda line: None)
        return None
    except (Refused, ValueError, OSError, RuntimeError) as exc:
        why = str(exc)
        if codes is not None:
            codes[agent] = getattr(exc, "code", None) or "refused"
    if llm:
        with contextlib.suppress(Refused, ValueError, OSError, RuntimeError):
            add_helper(start, agent, dry_run=True, out=lambda line: None, provider=True, yes=True)
            return None
    return why


def list_agents(start):
    """`agents list START`: docs/AGENTS_LIVE_API.md."""
    entry = mcp().starts_module().find(start)
    shown = printable(entry["name"])
    if entry["kind"] == "mcp":
        raise Refused(f"{shown} is an MCP server's sandbox: agents are added to an agent's start")
    record = mcp().net_module().running().get(entry.get("run") or "") if entry["state"] in ("running", "paused") \
        else None
    record = record or {}
    lead = record.get("agent") or entry.get("agent")
    # Where each agent's model runs (run.json agents_models; a helper attached live: its mcp_added entry): "local:
    # NAME:MODEL" or "its provider: HOSTS" - a run mixed with a provider is never taken for a local one.
    models = {(item.get("agent"), item.get("kind")): item.get("where") for item in record.get("agents_models") or []
              if isinstance(item, dict)}
    added = {item.get("name"): item.get("where") for item in record.get("mcp_added") or [] if isinstance(item, dict)}
    agents = [{"agent": lead, "kind": "lead", "how": "start", "state": entry["state"],
               "terminal": ["attach", entry["name"]] if entry.get("directory") else None,
               "where": models.get((lead, "lead"))}]
    live, tabs = live_companions(record), tab_companions(record)
    running = None
    if (live or tabs) and entry["state"] == "running":
        try:
            running = run_inside(entry, record, "list", (live or tabs)[0]).get("sessions", [])
        except Refused:
            running = None
    for agent in record.get("companions") or entry.get("companions") or []:
        # (one with a terminal of its own: "running" while its tmux session is there; without it - its terminal
        # closed - it is still in the image, for the lead's one-shot calls and its shell, as one without a terminal)
        there = agent in tabs and (running is None or TMUX_SESSION.format(agent=agent) in running)
        state = "running" if there and running is not None else "unknown" if there else "in-image"
        agents.append({"agent": agent, "kind": "companion", "how": "start", "state": state,
                       "terminal": ["attach", entry["name"], "--agent", agent] if there else None,
                       "where": models.get((agent, "companion"))})
    # (one added while it runs uses the run's server and the lead's model there - agents add gives it no other -, else
    # its own provider: as with_arguments checked it)
    offer = llm_offer(record) if live and record.get("llm") else None
    live_where = (f"local: {offer['server']}:{offer['model']}" if offer and offer.get("model") else
                  f"local: {record['llm']}" if record.get("llm") else None)
    for agent in live:
        state = "unknown" if running is None else "running" if TMUX_SESSION.format(agent=agent) in running else "ended"
        agents.append({"agent": agent, "kind": "companion", "how": "live", "state": state,
                       "terminal": ["attach", entry["name"], "--agent", agent] if state == "running" else None,
                       "where": live_where or f"its provider: {launcher().provider_hosts_of(agent)}"})
    for server in record.get("mcp_servers") or []:
        match = HELPER_NAME.fullmatch(str(server))
        if match:
            agents.append({"agent": match[1], "kind": "helper", "how": "attached", "server": server,
                           "state": "running", "terminal": [w.format(start=entry["name"]) for w in HELPER_TERMINAL],
                           "where": added.get(server) or models.get((match[1], "helper"))})
    # What each agent can be now - each checked as its add checks it (the same refusals: the mode, the policy, a kept
    # start, the backend, --offline, --llm), so nothing is offered that the add refuses; "why" (a companion),
    # "why_helper" and "why_team" say why not. The checks' notes are an add's, not a listing's: not printed.
    can = {"companion_live": [], "companion_restart": [], "helper": [], "helper_restart": [], "team": False, "why": {},
           "why_helper": {}}
    if entry["state"] == "running" and record:
        taken = {item["agent"] for item in agents if item["kind"] in ("lead", "companion")}
        helping = {item["agent"] for item in agents if item["kind"] == "helper"}
        with contextlib.redirect_stderr(io.StringIO()):
            for agent in AGENTS:
                if agent in taken:
                    continue
                why = None
                try:
                    companion_plan(entry["name"], agent)
                    can["companion_live"].append(agent)
                except Refused as exc:
                    why = str(exc)
                    if exc.code == "restart":
                        can["companion_restart"].append(agent)
                if why:
                    can["why"][agent] = why
            for agent in AGENTS:
                if agent in helping:
                    can["why_helper"][agent] = f"{title(agent)} helps {shown} already"
                    continue
                codes = {}
                why = helper_refusal(entry["name"], agent, bool(record.get("llm")), codes)
                if why is None:
                    can["helper"].append(agent)
                else:
                    can["why_helper"][agent] = why
                    if codes.get(agent) == "restart":  # (it helps with a restart: offered as one - macOS)
                        can["helper_restart"].append(agent)
    # A run with --llm: which agents can join on its server, with which models, and why the others cannot (each can
    # still help with its own provider: your choice, asked first - agents add ... --helper --provider).
    can["llm"] = llm_offer(record) if entry["state"] == "running" and record else None
    team = team_of(entry["name"])
    team_why, team_restart = None, None
    if entry["state"] == "running" and team is None:
        try:
            mcp().live_target(entry["name"])
        except ValueError as exc:  # (team from-session's own refusal, in its words)
            words = module("team").team_words(exc, entry["name"])
            team_why, team_restart = str(words), getattr(words, "restart", None)
    can["team"] = entry["state"] == "running" and team is None and lead in AGENTS and bool(record.get("mcp_live")) \
        and team_why is None
    if team_why:
        can["why_team"] = team_why
    if team_restart:  # (a run of an older sandbox-ai: the restart that lets it lead a team - offered in place, R26)
        can["team_restart"] = [str(word) for word in team_restart]
    return {"ok": True, "start": entry["name"], "run": record.get("run") or entry.get("run"), "state": entry["state"],
            "host_agent": lead, "agents": agents, "team": team, "can": can}


# --- the command ------------------------------------------------------------------------------------------------------

def help_style(prog):
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai agents", formatter_class=help_style,
                                description="More agents for a running start: a companion in the same sandbox "
                                            "(the default; each in a terminal of its own: sandbox-ai attach START "
                                            "--agent AGENT), or a helper in a sandbox of its own (--helper). And a "
                                            "kept start's own agent replaced by another one (swap).")
    commands = p.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="the agents of a start: its own, companions, helpers, its team")
    listing.add_argument("start", metavar="START")
    listing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    adding = commands.add_parser("add", help="add an agent to a running start: in its sandbox, or --helper")
    adding.add_argument("start", metavar="START")
    adding.add_argument("agent", metavar="AGENT", choices=AGENTS)
    adding.add_argument("--helper", action="store_true",
                        help="in a sandbox of its own on the same /work, as an MCP server of the agent "
                             "(sandbox-ai mcp attach --helper AGENT START --live)")
    adding.add_argument("--model", metavar="MODEL",
                        help="with --helper, in a run with --llm: the model of the run's LLM server it uses "
                             "(default: the run's own)")
    adding.add_argument("--provider", action="store_true",
                        help="with --helper, in a run with --llm: the helper uses its own provider instead, with its "
                             "login - your choice, asked first on a terminal")
    adding.add_argument("--yes", action="store_true",
                        help="answer the start's question with yes (its own provider; a model that unloads the "
                             "lead's on a server that holds one); with --restart also release again what its run "
                             "released for the run (--again; --again-only, --no-again choose otherwise)")
    adding.add_argument("--dry-run", action="store_true", help="every check; nothing is done")
    adding.add_argument("--restart", action="store_true",
                        help="where it cannot join while the sandbox runs: start it again with --with AGENT "
                             "(its conversation continues)")
    answer_options(adding, "with --restart: ")
    adding.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    removing = commands.add_parser("remove", help="end an agent added while the start runs")
    removing.add_argument("start", metavar="START")
    removing.add_argument("agent", metavar="AGENT", choices=AGENTS)
    removing.add_argument("--helper", action="store_true", help="the helper of that agent (mcp detach --live)")
    removing.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    swapping = commands.add_parser(
        "swap", help="replace a kept start's own agent by AGENT (it restarts; everything else of it is kept)",
        description="Replace the agent of the kept start START by AGENT: START is stopped (if it runs) and started "
                    "again with AGENT. Everything else of it stays - its name, workspaces, mounts, network rules, MCP "
                    "servers, services, approvals and other saved options. AGENT gets a HOME of its own (its login "
                    "copied in as at any start), or the one it had when it was START's agent before, with its "
                    "conversation; the old agent's HOME, conversation and own options (--model, --effort ...) are kept "
                    "in the session's folder and come back when it is swapped back. An agent --with that becomes the "
                    "agent leaves --with. Asked first on a terminal (--yes answers it); a team's start is not swapped "
                    "(its members are named by their agents).")
    swapping.add_argument("start", metavar="START")
    swapping.add_argument("agent", metavar="AGENT", choices=AGENTS)
    swapping.add_argument("--yes", action="store_true", help="swap without asking (the restart is said all the same)")
    swapping.add_argument("--dry-run", action="store_true", help="say what it would do; nothing is done")
    answer_options(swapping, "its start: ")
    swapping.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    return p


def answer_options(sub, before):
    """The answers of the start a restart makes (sandbox-ai resume's): --again, --again-only ID, --no-again, --take-kept,
    --no-take-kept - a restart with no terminal asks nobody (review 2026-12-21 R2-2)."""
    sub.add_argument("--again", action="store_true",
                     help=before + "release again what its run released for the run (hosts, names, addresses, ports)")
    sub.add_argument("--again-only", action="append", default=[], metavar="ID",
                     help=before + "release again only this item (sandbox-ai keep START --last-run); repeatable")
    sub.add_argument("--no-again", action="store_true", help=before + "release none of them again, and forget them")
    sub.add_argument("--take-kept", action="store_true",
                     help=before + "take in what you kept 'always' for the project that it does not read")
    sub.add_argument("--no-take-kept", action="store_true", help=before + "without it, and without asking")


def answers_of(args):
    """(again, take_kept) as sessions.resume takes them, and the same as resume's words: ValueError for two of one."""
    again = sessions().again_choice(args)
    kept = sessions().kept_choice(args)
    words = ["--again"] if again is True else ["--no-again"] if again is False else \
        [word for ident in again or [] for word in ("--again-only", ident)]
    words += ["--take-kept"] if kept is True else ["--no-take-kept"] if kept is False else []
    return again, kept, words


def swap_agent(start, agent, yes=False, dry_run=False, out=print, ask=None, again=None, take_kept=None):
    """`agents swap START AGENT`: the kept start's agent replaced by AGENT (sessions.swap), asked first: ASK(text) ->
    bool (default: on a terminal; without one only --yes swaps). AGAIN, TAKE_KEPT: its start's answers to what its
    last run released for the run and to what you kept 'always' (sessions.resume's; None: asked on a terminal)."""
    check_agent(agent)
    starts = mcp().starts_module()
    entry = starts.find(start)
    shown = printable(entry["name"])
    if entry["kind"] == "mcp":
        raise Refused(f"{shown} is an MCP server's sandbox: an agent's start has an agent to swap")
    if not entry.get("directory"):
        raise Refused(f"{shown} is no kept start (a run without --keep): nothing of it is kept to start {title(agent)} "
                      "with; start anew with it", "refused")
    team = team_of(entry["name"])
    if team is not None:
        raise Refused(f"{shown} is the {team['role']} of the team {printable(team['name'])}, whose members are named by "
                      f"their agents: a team's agent is not swapped - add {title(agent)} as a member instead "
                      f"(sandbox-ai team add-member {printable(team['name'])} {agent})", "refused")
    try:
        plan = sessions().swap_plan(entry["id"], agent)
        if dry_run:
            # Review 2026-12-02 r3-2: the dry run makes the checks of the real swap (nothing is stopped or moved), so it
            # never promises what --yes then refuses (the app asks its question from this answer).
            sessions().swap_checks(entry["id"], agent, plan)
    except ValueError as exc:
        raise Refused(str(exc)) from None
    text = sessions().swap_text(plan)
    result = {"ok": True, "start": entry["name"], "from": plan["from"], "agent": agent, "state": plan["state"],
              "back": plan["back"], "parked_options": plan["own"], "message": text}
    if dry_run:
        return {**result, "dry_run": True}
    if not yes:
        if ask is None:
            if not (sys.stdin.isatty() and sys.stderr.isatty()):
                raise Refused(f"{text}. Not swapped without your word: add --yes", "asks")

            def ask(question):
                print(question, file=sys.stderr)
                try:
                    return input("Swap the agent? [y/N] ").strip().lower() in ("y", "yes", "j", "ja")
                except EOFError:
                    return False
        if not ask(text):
            raise Refused(f"{shown} keeps {title(plan['from'])} (not swapped)", "cancelled")
    try:
        sessions().swap(entry["id"], agent, out=lambda line: out(f"sandbox-ai agents: {line}"), again=again,
                        take_kept=take_kept)
    except ValueError as exc:
        raise Refused(str(exc), "failed") from None
    result["message"] = (f"{shown} runs with {title(agent)} now ({title(plan['from'])}'s HOME is kept: sandbox-ai "
                         f"agents swap {shown} {plan['from']} brings it back)")
    out(result["message"])
    return {**result, "swapped": True}


def attach(start, agent):
    """`sandbox-ai attach START --agent AGENT`: this terminal in the companion's tmux session, through the
    sandbox's shell relay (the tmux client runs inside the sandbox; only bytes cross)."""
    check_agent(agent)
    entry = mcp().starts_module().find(start)
    record = mcp().net_module().running().get(entry.get("run") or "") or {}
    if agent == (record.get("agent") or entry.get("agent")):
        return mcp().starts_module().act("attach", start)
    if agent not in terminal_companions(record):
        if agent in (record.get("companions") or []):
            raise Refused(f"{title(agent)} is in {printable(entry['name'])} from its start without a terminal of its "
                          f"own (started with --no-companion-tabs, or by a sandbox-ai before 0.2.53): type {agent} in "
                          f"its shell (sandbox-ai shell {printable(entry['name'])}), or give it one with a restart: "
                          f"sandbox-ai resume {printable(entry['name'])} --restart (with --drop-option "
                          "no-companion-tabs where it was started with that)", "unknown")
        raise Refused(f"{title(agent)} has no terminal in {printable(entry['name'])} (sandbox-ai agents "
                      f"list {printable(entry['name'])})", "unknown")
    if tab_session_there(entry, record, agent) is False:
        # Review 2026-12-02 r3-9: its program exited and its tmux session with it: attach said "can't find session"
        # (its start again offered - asked once, then this attach goes on; dead-end r9 s5a)
        if not module("fixes").step_asked(f"{title(agent)}'s program in {printable(entry['name'])} ended: start it "
                                          "again", ["sandbox-ai", "agents", "add", entry["name"], agent]):
            raise Refused(f"{title(agent)}'s program in {printable(entry['name'])} ended, and its terminal with it "
                          f"(its tmux session is gone): start it again: sandbox-ai agents add "
                          f"{printable(entry['name'])} {agent}", "ended")
        add_companion(entry["name"], agent, out=print)
    # (the runtime's options first, as every attach gives them: a server of a start before they were known gets them,
    # runtime.TMUX_ATTACH_OPTIONS - in a call of their own, as the session's attach gives them: an option an older tmux
    # refuses ended the command list before its attach-session; one that cannot be given at all keeps no attach away)
    with contextlib.suppress(OSError, ValueError, RuntimeError):
        sessions().tmux_options_now(entry["id"], sessions().load(entry["id"]))
    return sessions().shell(entry["id"], ["tmux", "-u", "attach-session", "-t", "=" + TMUX_SESSION.format(agent=agent)],
                            tty=True)


def main(argv, out=print):
    args = parser().parse_args(argv)
    as_json = getattr(args, "json", False)
    talk = (lambda line: print(line, file=sys.stderr)) if as_json else out
    try:
        if args.command == "list":
            result = list_agents(args.start)
        elif args.command == "swap":
            again, kept, _ = answers_of(args)
            result = swap_agent(args.start, args.agent, args.yes, args.dry_run, out=talk, again=again, take_kept=kept)
        elif args.command == "add" and args.helper:
            if args.restart or answers_of(args)[2]:
                raise Refused("--restart is for a companion: a helper is attached while the start runs")
            result = add_helper(args.start, args.agent, args.dry_run, out=talk, model=args.model,
                                provider=args.provider, yes=args.yes)
        elif args.command == "add" and (args.model or args.provider):
            raise Refused("--model and --provider choose where a helper's model runs: add --helper (an agent in this "
                          "sandbox uses the run's own model)")
        elif args.command == "add":
            again, _, words = answers_of(args)
            if words and not args.restart:
                raise Refused(f"{' '.join(w for w in words if w.startswith('--'))}: answers of a restart: add --restart")
            if args.restart and args.yes and again is None:
                # (--yes answers the restart's "Release these again for this run?" too: yes; --again-only and
                # --no-again choose otherwise - user 2026-12-21/24)
                words = ["--again", *words]
            result = add_companion(args.start, args.agent, args.dry_run, args.restart, out=talk, answers=words)
        elif args.helper:
            result = remove_helper(args.start, args.agent, out=talk)
        else:
            result = remove_companion(args.start, args.agent, out=talk)
    except (OSError, ValueError, RuntimeError) as exc:
        code = getattr(exc, "code", "refused")
        if as_json:
            out(json.dumps({"ok": False, "error": printable(exc), "code": code,
                            "restart": getattr(exc, "restart", None), **getattr(exc, "data", {})}, indent=2))
        else:
            print(f"sandbox-ai agents: {printable(exc)}", file=sys.stderr)
            status = module("fixes").restart_offered(exc)  # (asked on a terminal, done here - audit r2, C14)
            if status is None and (getattr(exc, "data", None) or {}).get("terminal"):
                # (it is there already: its terminal opened when asked - dead-end r9 s5a)
                status = module("fixes").next_offered("open its terminal", ["sandbox-ai", *exc.data["terminal"]])
            if status is not None:
                return status
        return 1
    if as_json:
        out(json.dumps(result, indent=2))
    elif args.command == "list":
        show(result, out)
    elif args.command == "add" and result.get("dry_run"):
        out(result.get("message") or result.get("why") or "")
        for note in result.get("notes") or []:
            out(f"  note: {note}")
    elif args.command == "swap" and result.get("dry_run"):
        out(result["message"])
    elif args.command == "add" and result.get("added") in ("live", "already") and result.get("terminal"):
        if result["added"] == "already":
            out(result["message"])
        # (the companion's terminal: opened right here when asked - dead-end r9 s5a; it was a line to type)
        status = module("fixes").next_offered("open its terminal", ["sandbox-ai", *result["terminal"]])
        return 0 if status is None else status
    return 0


def show(result, out=print):
    """`agents list START` as text: the start and its state, its agents as a table, its team, who can join."""
    t = module("textout")
    out(f"{printable(result['start'])} ({t.state(result['state'])})")
    t.grid(["AGENT", "KIND", "HOW", "STATE", "TERMINAL"],
            [[printable(item["agent"]), item["kind"], item["how"], t.state(item["state"]),
              (f"sandbox-ai {shlex.join(item['terminal'])}" if item.get("terminal") else "-")
              + (f"  ({printable(item['where'])})" if item.get("where") else "")] for item in result["agents"]], out=out)
    team, can, notes = result.get("team"), result["can"], []
    if team:
        notes.append(("team", f"{printable(team['name'])}: {team['role']} ({', '.join(team['members'])})"))
    if can["companion_live"]:
        notes.append(("can join while it runs", ", ".join(can["companion_live"])))
    if can["companion_restart"]:
        notes.append(("only with a restart (--restart)", ", ".join(can["companion_restart"])))
    t.pairs(notes, out)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
