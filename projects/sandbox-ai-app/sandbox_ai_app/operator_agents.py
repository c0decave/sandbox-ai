"""The agents of one sandbox for the operator window (operator_window.py): who works in it, how a task reaches each
of them, and the backend calls that add a companion or a helper, make the session a team and add or remove a member.
No Qt.

This module is the ONE adapter over sandbox-ai's live-agents API (docs/AGENTS_LIVE_API.md of the agents-live work:
an agent added to a running session), run on the start's host as every run command is (SandboxAI.host_run: here, or
`sandbox-ai hosts run HOST`):

  agents list START --json                the agents of the start: {"agents": [{"agent", "kind", "how", "state",
                                          "terminal"}], "team": {...} or null, "can": {...}}
  agents add START AGENT [--helper] --json    a companion added LIVE into the same sandbox (or a helper, a sandbox of
                                          its own); refused with "code": "restart" when only a restart gives it
  agents add START AGENT --restart        that restart (in a terminal, after the human's yes)
  agents remove START AGENT [--helper] --json
  team from-session START [--name TEAM] --json    the running session made a team's lead (the board attached)
  team add-member TEAM AGENT --json       a member in a sandbox of its own on the team's workspace
  team remove-member TEAM MEMBER --json   that member stopped, the others go on

A sandbox-ai without a command ("invalid choice", "unrecognized arguments") raises TooOld: the window greys the action
and says "update it". A command that refuses (exit status 1, its JSON "error" or its last words) raises Refused (its
"code"). Until `agents list` answers (an older sandbox-ai), the listing is made from what `sandbox-ai list --json` says
already (stand_in): the lead, its companions (--with), the helpers whose helper_of is its run, the members whose lead
it is - each on the start's own host, never another sandbox's agents.

Every function that runs a command or reads the run's record (run, read, add_*, remove_*, make_team, add_member,
image_agents, companion_refusal) is slow: the window calls it only in the background (widgets.background) and
updates itself in the done callback (tests/test_references.py: BLOCKING_HELPERS["OA"]).

TODO (agents-live merge): its backend methods (backend.agents_json, agents_list, agents_add, agents_check,
agents_remove, team_from_session, team_add_member, team_remove_member, agent_terminal_argv - which checks the terminal
words too) do what run(), the calls below and clean_attach() do; once they are on the base, call them here and drop
the copies (docs/AGENTS_LIVE_API.md, "The app's backend")."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
import shlex
import time

from .files import printable, printable_text
from . import said_fix
from .i18n import tr

LOCAL = "local"
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta",
          "pi", "omp", "vibe", "zcode")  # backend.AGENTS (a test keeps both the same)
KINDS = ("lead", "companion", "helper", "member")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")  # backend.valid_run: a start's name, a run
TEAM = re.compile(r"[a-z0-9][a-z0-9_-]{0,19}")  # team.py's TEAM_NAME
HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")  # a host of `sandbox-ai hosts` (hosts.NAME)
# How the lead gives an agent --with a task from the shell (agent_sandbox.COMPANION_COMMANDS: a test keeps both the
# same): its one-shot mode, the task after "--" or as the option's own value.
COMPANION_COMMANDS = {
    "claude": 'claude -p --output-format json -- "TASK"',
    "codex": 'codex exec --skip-git-repo-check -- "TASK"',
    "opencode": 'opencode run -- "TASK"',
    "opencode2": 'opencode2 run -- "TASK"',
    "hermes": 'hermes --oneshot="TASK"',
    "qwen": 'qwen --prompt="TASK"',
    "goose": 'goose run --quiet --text="TASK"',
    "openhands": 'openhands task --text="TASK"',
    "nanobot": 'nanobot agent --no-markdown --message="TASK"',
    "letta": 'letta -p --new -- "TASK"',
    "pi": 'pi -p -- "TASK"',
    "omp": 'omp -p -- "TASK"',
    "vibe": 'vibe --prompt="TASK"',
    "zcode": 'zcode --prompt="TASK"',
    "dsh": 'echo "TASK" | dsh headless -',
}
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-Z\\-_]")


class TooOld(ValueError):
    """The sandbox-ai there has no such command (yet): update it."""


TOO_OLD_AGAIN = 300  # s: a sandbox-ai without `agents list` is asked again after this long (its update), not before


class OldNote(str):
    """The note of a listing made without `agents list` because the sandbox-ai there does not have it (yet); AT: when
    that was found (time.monotonic)."""

    def __new__(cls, text, at=None):
        note = super().__new__(cls, text)
        note.at = time.monotonic() if at is None else at
        return note


class Refused(ValueError):
    """The command refused; CODE: its JSON "code" when it gave one (e.g. "image": the agent is not in the image)."""

    def __init__(self, text, code=None):
        super().__init__(text)
        self.code = code


@dataclass
class Agent:
    """One agent of the sandbox. KIND: lead, companion (--with, in the same sandbox), helper (a sandbox of its own,
    asked by the lead) or member (of the team the session leads). NAME: the start whose sandbox it runs in. KEY: its
    pane's name in the window. ATTACH: sandbox-ai words that attach its terminal (None: no terminal of its own).
    TASK: how a task reaches it - "terminal" (typed into its terminal), "oneshot" (its one-shot mode in the sandbox),
    "board" (the team's task board) or None, WHY then. CAN (the lead's, from the API): what `agents add` would do for
    each agent now ({"companion_live", "companion_restart", "helper", "team", "why"}), else None."""
    kind: str
    agent: str
    name: str
    host: str = LOCAL
    state: str = "running"
    team: str = None
    attach: list = None
    task: str = None
    why: str = None
    key: str = field(default="")
    can: dict = None

    def __post_init__(self):
        if not self.key:
            self.key = "lead" if self.kind == "lead" else \
                f"companion:{self.agent}" if self.kind == "companion" else f"{self.kind}:{self.name}"


def where(host):
    return tr("here") if host in (None, LOCAL) else tr("on {host}", host=printable(host))


def too_old_text(host):
    if host in (None, LOCAL):
        return tr("The sandbox-ai here does not have this yet: update it.")
    return tr("The sandbox-ai on {host} does not have this yet: update it (Hosts › Update sandbox-ai, or sandbox-ai "
              "hosts update {host}).", host=printable(host))


def too_old(status, out, err):
    words = f"{err or ''}\n{out or ''}"
    return status not in (0, 1) and any(mark in words for mark in ("invalid choice", "unrecognized arguments",
                                                                   "unknown command", "Unknown command"))


def run(sai, host, words, timeout=180, input=None):
    """`sandbox-ai WORDS` on HOST: its JSON answer (a dict; {} for none). TooOld / Refused as the module says."""
    status, out, err = sai.host_run(host, *words, timeout=timeout, input=input)
    if too_old(status, out, err):
        raise TooOld(too_old_text(host))
    try:
        answer = json.loads(out) if out and out.strip() else {}
    except (ValueError, RecursionError):
        answer = None
    if status != 0 or (isinstance(answer, dict) and answer.get("ok") is False):
        said = answer.get("error") if isinstance(answer, dict) and isinstance(answer.get("error"), str) else None
        code = answer.get("code") if isinstance(answer, dict) and isinstance(answer.get("code"), str) else None
        text = said or (err or out or "").strip()[-600:] or tr("exit status {status}", status=status)
        raise Refused(printable(text), code)
    return answer if isinstance(answer, dict) else {"output": out}


def checked(value, pattern, what):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(tr("Not a valid {what}: {value}", what=what, value=printable(str(value))[:80]))
    return value


def agent_of(value):
    if value not in AGENTS:
        raise ValueError(tr("Not an agent of sandbox-ai: {value}", value=printable(str(value))[:40]))
    return value


# -- the backend calls --

def add_companion(sai, host, start, agent, dry_run=False):
    """`agents add START AGENT --json`: AGENT live in START's sandbox (Refused, code "restart", when only a restart
    gives it). DRY_RUN: every check, nothing done - what it would do and open ("would", "opened"), said before the
    human's yes."""
    return run(sai, host, ["agents", "add", checked(start, NAME, tr("start")), agent_of(agent),
                           *(["--dry-run"] if dry_run else []), "--json"], timeout=600)


def remove_companion(sai, host, start, agent):
    return run(sai, host, ["agents", "remove", checked(start, NAME, tr("start")), agent_of(agent), "--json"])


def add_helper(sai, host, start, agent):
    """`agents add START AGENT --helper --json`: AGENT a helper of START's agent, in a sandbox of its own; a
    sandbox-ai without `agents` attaches it as it always could (`mcp attach --helper AGENT START --live --json`)."""
    start, agent = checked(start, NAME, tr("start")), agent_of(agent)
    try:
        return run(sai, host, ["agents", "add", start, agent, "--helper", "--json"], timeout=600)
    except TooOld:
        return run(sai, host, ["mcp", "attach", "--helper", agent, start, "--live", "--json"], timeout=600)


def remove_helper(sai, host, start, agent):
    return run(sai, host, ["agents", "remove", checked(start, NAME, tr("start")), agent_of(agent), "--helper",
                           "--json"])


def make_team(sai, host, start, name=None):
    words = ["team", "from-session", checked(start, NAME, tr("start"))]
    if name:
        words += ["--name", checked(name, TEAM, tr("team name"))]
    return run(sai, host, [*words, "--json"], timeout=300)


def add_member(sai, host, team, agent, dry_run=False):
    """`team add-member TEAM AGENT --json` (DRY_RUN: every check and the launcher's dry run, nothing started)."""
    return run(sai, host, ["team", "add-member", checked(team, TEAM, tr("team name")), agent_of(agent),
                           *(["--dry-run"] if dry_run else []), "--json"], timeout=600)


def remove_member(sai, host, team, member, no_keep=False):
    """NO_KEEP: the question decided what of its run is saved into the project file (stop_keep): nothing more is."""
    return run(sai, host, ["team", "remove-member", checked(team, TEAM, tr("team name")),
                           checked(member, NAME, tr("member")), *(["--no-keep"] if no_keep else []), "--json"],
               timeout=300)


# -- who works in the sandbox --

def record_of(instance):
    record = getattr(instance, "record", None)
    return record if isinstance(record, dict) else {}


def lead_entry(instance):
    return Agent("lead", str(getattr(instance, "agent", "") or "?"), instance.name, getattr(instance, "host", LOCAL),
                 getattr(instance, "state", "") or "", task="terminal")


def stand_in(instance, instances):
    """[Agent] of INSTANCE's sandbox from the listing alone (`sandbox-ai list --json`: companions, helper_of, lead,
    teams), INSTANCES: every start the Sessions page lists. Only those of INSTANCE's host."""
    host, record = getattr(instance, "host", LOCAL), record_of(instance)
    found = [lead_entry(instance)]
    for agent in record.get("companions") if isinstance(record.get("companions"), list) else []:
        if agent in AGENTS and agent != instance.agent:
            found.append(Agent("companion", agent, instance.name, host, instance.state, task="oneshot"))
    run_names = {instance.run, record.get("run")} - {None, ""}
    teams = [t for t in record.get("teams") or [] if isinstance(t, str) and TEAM.fullmatch(t)] \
        if isinstance(record.get("teams"), list) else []
    helpers, members = [], []
    for other in instances:
        if other is instance or getattr(other, "host", LOCAL) != host or other.kind not in ("run", "session"):
            continue
        theirs = record_of(other)
        if theirs.get("helper_of") and theirs.get("helper_of") in run_names:
            helpers.append(Agent("helper", str(other.agent or "?"), other.name, host, other.state, why=tr(
                "A helper answers its lead's questions (its MCP tool ask): give the task to the lead.")))
        elif theirs.get("lead") == instance.name:
            team = next((t for t in teams if other.name.startswith(f"{t}-")), teams[0] if teams else None)
            members.append(Agent("member", str(other.agent or "?"), other.name, host, other.state, team=team,
                                 task="board" if team else None,
                                 why=None if team else tr("Its team is not known here.")))
    return found + sorted(helpers, key=lambda a: a.name) + sorted(members, key=lambda a: a.name)


def clean_attach(words):
    """WORDS (an API entry's "terminal") when they are one of the fixed shapes of docs/AGENTS_LIVE_API.md (as
    backend.agent_terminal_argv takes them) - `attach START`, `attach START --agent AGENT`, a helper's `activity
    --session START --follow --kind mcp` -, else None: a host's answer is data, never a command of its choosing."""
    if not isinstance(words, list) or not words or not all(isinstance(w, str) for w in words):
        return None
    if words[0] == "attach" and len(words) in (2, 4) and NAME.fullmatch(words[1]) and \
            (len(words) == 2 or (words[2] == "--agent" and words[3] in AGENTS)):
        return list(words)
    if len(words) == 6 and words[:2] == ["activity", "--session"] and NAME.fullmatch(words[2]) and \
            words[3:] == ["--follow", "--kind", "mcp"]:
        return list(words)
    return None


def from_api(instance, answer):
    """[Agent] of `agents list --json`'s ANSWER (with its team's members); None when it is no such answer. Entries
    that are not well formed are left out (a remote host's words are data)."""
    entries = answer.get("agents") if isinstance(answer, dict) else None
    if not isinstance(entries, list):
        return None
    host, found = getattr(instance, "host", LOCAL), []
    helper_why = tr("A helper answers its lead's questions (its MCP tool ask): give the task to the lead.")
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("kind") not in KINDS or entry.get("agent") not in AGENTS:
            continue
        name = entry.get("name") if isinstance(entry.get("name"), str) and NAME.fullmatch(entry["name"]) \
            else instance.name
        state = entry.get("state") if isinstance(entry.get("state"), str) and len(entry["state"]) < 30 else \
            instance.state
        team = entry.get("team") if isinstance(entry.get("team"), str) and TEAM.fullmatch(entry["team"]) else None
        kind = entry["kind"]
        attach = clean_attach(entry.get("terminal", entry.get("attach")))
        why = None
        if kind == "lead":
            task = "terminal"
        elif kind == "companion":
            # one added live has a terminal of its own (typed into); one of the start's image is called in its shell
            task = "terminal" if attach and state == "running" else "oneshot" if state in ("in-image", "running") \
                else None
            why = None if task else tr("Its agent has ended: Remove agent takes it out.")
        elif kind == "member":
            task, why = ("board", None) if team else (None, tr("Its team is not known here."))
        else:
            task, why = None, helper_why
        found.append(Agent(kind, entry["agent"], name, host, state, team=team, attach=attach, task=task, why=why))
    if not any(a.kind == "lead" for a in found):
        found.insert(0, lead_entry(instance))
    team = answer.get("team") if isinstance(answer.get("team"), dict) else None
    if team and team.get("role") == "lead" and isinstance(team.get("name"), str) and TEAM.fullmatch(team["name"]):
        sessions = team.get("sessions") if isinstance(team.get("sessions"), dict) else {}
        lead = found[0].agent
        for agent in team.get("members") or [] if isinstance(team.get("members"), list) else []:
            session = sessions.get(agent)
            if agent in AGENTS and agent != lead and isinstance(session, str) and NAME.fullmatch(session) and \
                    not any(a.kind == "member" and a.name == session for a in found):
                found.append(Agent("member", agent, session, host, "running", team=team["name"],
                                   attach=["attach", session], task="board"))
    can = answer.get("can") if isinstance(answer.get("can"), dict) else None
    if can is not None:
        lead = next(a for a in found if a.kind == "lead")
        lead.can = {key: [a for a in can.get(key) or [] if a in AGENTS] if isinstance(can.get(key), list) else []
                    for key in ("companion_live", "companion_restart", "helper")}
        lead.can["team"] = can.get("team") is True
        lead.can["why"] = {a: printable(str(w))[:400] for a, w in (can.get("why") or {}).items() if a in AGENTS} \
            if isinstance(can.get("why"), dict) else {}
    return found


def read(sai, instance, instances):
    """([Agent], source, note) of INSTANCE's sandbox: the API's listing ("api") when sandbox-ai there has it, else
    the stand-in ("stand-in") with NOTE saying why. Runs a command: call it in the background."""
    host = getattr(instance, "host", LOCAL)
    try:
        answer = run(sai, host, ["agents", "list", instance.name, "--json"], timeout=90)
    except TooOld:
        return stand_in(instance, instances), "stand-in", OldNote(tr(
            "Adding agents while it runs needs a newer sandbox-ai {where}: update it. Shown until then: the agents "
            "sandbox-ai list names.",
            where=where(host)))
    except (Refused, OSError) as exc:
        return stand_in(instance, instances), "stand-in", tr("Its agents could not be read ({why}); shown: the "
                                                             "agents sandbox-ai list names.", why=said_fix.inside(exc, 200)) + \
            said_fix.block_after(exc)
    listed = from_api(instance, answer)
    if listed is None:
        return stand_in(instance, instances), "stand-in", None
    # Helpers and members are starts of their own: the listing knows them (the API may name only the sandbox's).
    known = {a.key for a in listed}
    listed += [a for a in stand_in(instance, instances) if a.kind in ("helper", "member") and a.key not in known]
    return listed, "api", None


# -- adding a companion: the image must hold the agent --

def image_agents(sai, instance):
    """The agents INSTANCE's image holds (its run's record: the team image's base and layers, an agent's own image
    its agent), or None when that is not known here (another host, no record, an image of your own)."""
    if getattr(instance, "host", LOCAL) != LOCAL:
        return None
    try:
        records = sai.live_runs()
    except Exception:  # noqa: BLE001 - not known: the core decides
        return None
    record = records.get(instance.run) if isinstance(records, dict) else None
    image = record.get("image") if isinstance(record, dict) else None
    if not isinstance(image, str) or not image:
        return None
    try:
        held = sai.module("team_image").agents_of(image)
    except Exception:  # noqa: BLE001 - an older sandbox-ai without it: not known
        return None
    return list(held) if held else None


def companion_refusal(sai, instance, agent, can=None):
    """(kind, text) why AGENT cannot be added to INSTANCE as a companion now, or None: "lead" (it is the lead), "there"
    (it is there already), "conflict" (OpenCode and OpenCode 2 never share a sandbox), "restart" (only a restart
    gives it: the API's CAN says so, with why), "image" (its image lacks it: a restart with the team image). What is
    not known here (another host's image, no CAN) the core decides when asked."""
    record = record_of(instance)
    there = [a for a in record.get("companions") or [] if isinstance(a, str)] \
        if isinstance(record.get("companions"), list) else []
    if agent == instance.agent:
        return "lead", tr("{agent} is this sandbox's lead already.", agent=agent)
    if agent in there:
        return "there", tr("{agent} works in this sandbox already.", agent=agent)
    if {"opencode", "opencode2"} <= {agent, instance.agent, *there}:
        return "conflict", tr("OpenCode and OpenCode 2 read the same folders of the HOME: one of them per sandbox. "
                              "Add the other as a helper (a sandbox of its own).")
    if can:
        if agent in can.get("companion_live", []):
            return None
        if agent in can.get("companion_restart", []):
            why = (can.get("why") or {}).get(agent) or ""
            return "restart", (why + "\n\n" if why else "") + tr(
                "Only a restart gives it: the session started again with {agent} (the agent continues its "
                "conversation).", agent=agent)
    held = image_agents(sai, instance)
    if held is not None and agent not in held:
        return "image", tr("{agent} is not in this sandbox's image. Started again with the team image (resume "
                           "--restart --with {agent}), the agent continues its conversation and {agent} is there.",
                           agent=agent)
    return None


def restart_words(instance, agent, api=False):
    """The restart that gives INSTANCE the agent AGENT: `agents add NAME AGENT --restart` (API: the core's own, with
    every check), else `resume NAME --restart --with AGENT` (the team image with the agent); None for a start that is
    no session (nothing kept to start again). Made here, never taken from an answer."""
    if instance.kind != "session" or not NAME.fullmatch(str(instance.name or "")):
        return None
    if api:
        return ["agents", "add", instance.name, agent_of(agent), "--restart"]
    return ["resume", instance.name, "--restart", "--with", agent_of(agent)]


# -- a task for an agent --

def oneshot(agent, task):
    """(argv, stdin) of AGENT's one-shot run of TASK (COMPANION_COMMANDS): TASK stays one argument (or the standard
    input of DeepSeek Harness), never parsed by a shell."""
    template = COMPANION_COMMANDS[agent_of(agent)]
    if "|" in template:  # (echo "TASK" | dsh headless -: the task is its standard input)
        return shlex.split(template.split("|", 1)[1]), task
    words = []
    for word in shlex.split(template):
        if word == "TASK":
            words.append(task)
        elif word.endswith("=TASK"):
            words.append(word[:-len("TASK")] + task)
        else:
            words.append(word)
    return words, None


def task_words(entry, text):
    """(sandbox-ai words, stdin) that give ENTRY the task TEXT: a companion's one-shot run in the sandbox (`shell -n
    NAME -- ...`, under exactly the agent's rules), a member's task on its team's board (`team post`). ValueError for
    an agent whose task is typed into its terminal (the lead) or that takes none here (a helper)."""
    text = str(text or "")
    if not text.strip() or "\0" in text:
        raise ValueError(tr("An empty task."))
    if entry.task == "oneshot":
        argv, stdin = oneshot(entry.agent, text)
        return ["shell", "-n", checked(entry.name, NAME, tr("start")), "--", *argv], stdin
    if entry.task == "board" and entry.team:
        return ["team", "post", "--", checked(entry.team, TEAM, tr("team name")), agent_of(entry.agent), text], None
    raise ValueError(entry.why or tr("This agent takes no task from here."))


def answer_text(agent, out):
    """What the agent answered: Claude Code's JSON "result", else its output without terminal colours."""
    out = str(out or "")
    if agent == "claude":
        try:
            document = json.loads(out)
        except (ValueError, RecursionError):
            document = None
        if isinstance(document, dict) and isinstance(document.get("result"), str):
            return document["result"].strip()
    return ANSI.sub("", out).strip()


# -- the command line: sandbox-ai-app --operator NAME[@HOST] --

def parse_target(text):
    """(name, host) of NAME[@HOST]; ValueError for anything else."""
    text = str(text or "").strip()
    name, _, host = text.partition("@")
    if not NAME.fullmatch(name) or (_ and not HOST.fullmatch(host)) or "@" in host:
        raise ValueError(tr("Not a sandbox: {target} (NAME or NAME@HOST)", target=printable(text)[:80]))
    return name, host or LOCAL


def find_start(instances, name, host):
    """The start of INSTANCES ({key: Instance}) named NAME (its name, session or run) on HOST, or None; a running one
    before one that ended."""
    found = [i for i in instances.values() if getattr(i, "host", LOCAL) == host and i.kind in ("session", "run")
             and name in (i.name, i.session, i.run, getattr(i, "ident", None))]
    found.sort(key=lambda i: (i.state not in ("running", "paused"), i.kind != "session"))
    return found[0] if found else None
