# Agents and teams added while a session runs: the backend API

For code that builds on it (the operator mode's agent panes, scripts, other pages). The user-facing description is
in the README, "More agents while a session runs". Written first, before the implementation was complete; the
command line below is the stable contract, the app's `backend.py` methods wrap it one to one.

## Rules every caller keeps

- **Nothing is widened silently.** A companion added live gets what a start with `--with AGENT` would give it
  (its login excepted: see `login`), checked by the same code (the administrator's policy, the run's security mode, `--offline`, `--llm`); where that
  opens something (its provider's hosts on the allow-list) the result says so in `"opened"`. A helper or a member is
  a sandbox of its own, started by the launcher with every check of a start.
- **What a companion cannot get live is refused**, never half given: the answer names the restart that gives it
  (`"code": "restart"`, `"restart"`: the words after `sandbox-ai`). A restart ends what runs in the sandbox: only
  on the human's word (the app asks first), never chosen by a program.
- **The two reviews of 2026-11-25 hold** for everything added live: a member never posts as `human`; a tainted
  lead's task to a helper is asked; members of different security modes get the note; every answer is data.
- **Remote hosts**: every command runs on another host of `sandbox-ai hosts` as the others do (`hosts run HOST --
  ...`, the app's `host_run`). A sandbox-ai there without these commands answers with its usage error: the app says
  "update it" (`HostTooOld`).

## 1. The command line

```
sandbox-ai agents list START [--json]
sandbox-ai agents add START AGENT [--helper] [--dry-run] [--restart [ANSWERS]] [--json]
sandbox-ai agents remove START AGENT [--helper] [--json]
sandbox-ai agents swap START AGENT [--yes] [--dry-run] [ANSWERS] [--json]  the kept start's own agent replaced (a restart)
sandbox-ai attach START --agent AGENT                       the terminal of a companion (each has its own, 0.2.53)

sandbox-ai team from-session START [--name TEAM] [--json]
sandbox-ai team add-member TEAM AGENT [--role TEXT] [--model MODEL] [--llm SERVER[:MODEL]] [--mode MODE]
                                      [--vpn PROFILE] [--no-login-question] [--dry-run] [--json]
sandbox-ai team remove-member TEAM MEMBER [--delete-home] [--json]
```

`START` is a start's name (or id) as `sandbox-ai list` shows it; `AGENT` one of claude, codex, opencode, hermes, dsh,
qwen, goose, openhands, nanobot, letta, opencode2, pi; `MEMBER` an agent of the team or its session name
(`TEAM-AGENT`).

Exit status 0: done (or shown); 1: refused, nothing done; 2: a usage error. With `--json` every answer is one JSON
object on standard output; a refusal is `{"ok": false, "error": "...", "code": CODE, ...}` with exit status 1 (and
the text on standard error without `--json`). Codes: `not-running` (stopped, ended, orphaned: the text names the
`resume` that gives the agent), `paused`, `canary-paused` (a canary paused it: only your answer, `sandbox-ai
canaries resume START`, lets it run on), `too-old` (the run was started by an older sandbox-ai; `"restart"` holds
the restart that gives it, which `--restart` does), `restart` (only a restart gives it: `"restart"` holds the words),
`refused` (policy, mode, a check of a start, a run without a kept start), `exists`, `unknown`, `taken` (a session
name in use), `failed` (the launcher did not start it). Every refusal speaks of the agent, names the start's real
state and says what works.

### `agents list START --json`

```json
{"ok": true, "start": "web", "run": "run-...", "state": "running", "host_agent": "claude",
 "agents": [
   {"agent": "claude", "kind": "lead", "how": "start", "state": "running", "terminal": ["attach", "web"]},
   {"agent": "codex", "kind": "companion", "how": "start", "state": "running",
    "terminal": ["attach", "web", "--agent", "codex"]},
   {"agent": "opencode", "kind": "companion", "how": "live", "state": "running",
    "terminal": ["attach", "web", "--agent", "opencode"]},
   {"agent": "qwen", "kind": "helper", "how": "attached", "server": "helper-qwen-1a2b3c4d", "state": "running",
    "terminal": ["activity", "--session", "web", "--follow", "--kind", "mcp"]}],
 "team": {"name": "web", "role": "lead", "members": ["claude", "codex"],
          "sessions": {"claude": "web", "codex": "web-codex"}},
 "can": {"companion_live": ["codex", "opencode"], "companion_restart": ["hermes", "qwen", "..."],
         "helper": ["claude", "codex", "..."], "helper_restart": [], "team": false, "why": {"hermes": "..."},
         "why_helper": {"goose": "..."}, "why_team": "..."}}
```

- `kind`: `lead` (the start's own agent), `companion` (in this sandbox), `helper` (its own sandbox, an MCP server of
  the lead), `member` (only in a team's listing).
- `how`: `start` (given at the start: `--with`), `live` (added while it runs) or, for a helper, `attached` (at the
  start or live: the run reaches its server).
- `state` of a companion: `running` (its tmux session is there), `ended` (its agent exited; `agents remove` takes
  it out), `in-image` (a `--with` companion of a start with `--no-companion-tabs` or of a sandbox-ai before 0.2.53:
  typed in its shell, no terminal of its own). Since 0.2.53 every `--with` companion of a session has its own tmux
  session `agent-AGENT` (run.json `companion_tabs`; `list --json` names every agent with a terminal of its own in
  `agent_tabs`).
- `terminal`: the words after `sandbox-ai` that open its terminal (null: none of its own).
- `team`: null, or the team this start leads or is a member of.
- `can`: what `agents add` would do for each agent now: live, only with a restart, as a helper; `team`: whether
  `team from-session` takes this start. Each is checked as its add checks it (the mode, the policy, a kept start,
  the backend, `--offline`, `--llm`, the helper's own start checks), so nothing is offered that the add refuses.
  `why`: {agent: the reason a live companion is not possible}; `why_helper`: {agent: why it cannot help now};
  `helper_restart`: the agents that help only with a restart (macOS, a start of an older version: its add refuses
  with code `restart` and the restart's words - the app and the web offer that restart, a terminal asks it);
  `why_team` (only where `team` is false for a running start): why `team from-session` refuses it;
  `team_restart` (a run of an older sandbox-ai): the restart's words after which it can lead a team. The checks'
  notes are not printed by a listing.
- `where` of each agent (null where its run does not say): where its model runs - `"local: NAME:MODEL"` (a model
  server of `sandbox-ai llm`) or `"its provider: HOSTS"`; a companion added while it runs is on the run's server
  with the lead's model, else on its provider.
- `can.llm` (a run with `--llm`, else null): what its model server offers another agent -
  `{"server", "kind", "model": the lead's, "models": the server's (the lead's first), "one_model": true where
  another model unloads the lead's (LM Studio), "helper": [the agents that can use it], "why": {agent: why it cannot},
  "vpn": the run's VPN or null}`. Every agent can still help with its own provider (`--provider`, your choice).

### `agents add START AGENT [--json]` - a companion in this sandbox

```json
{"ok": true, "start": "web", "run": "run-...", "agent": "codex", "kind": "companion", "added": "live",
 "session": "agent-codex", "terminal": ["attach", "web", "--agent", "codex"],
 "opened": ["api.openai.com", "auth.openai.com", "chatgpt.com"], "login": "missing",
 "verified": {"ok": true, "pid": 412, "checks": {"namespaces": "same as the agent", "no_new_privs": 1,
              "seccomp": 2, "seccomp_filters": "same as the agent", "capabilities": "none", "user": "same as the agent",
              "lsm": "same as the agent"}},
 "message": "..."}
```

- `added`: `live`, or `already` (it runs there).
- `opened`: the hosts added to the run's allow-list for it (its provider's, as `--with` opens them); [] when the
  run had them.
- `login`: `kept` (one of its own in the sandbox HOME), `missing` (it asks in its own terminal; Codex with its
  device sign-in), `none` (`--no-auth`, `--llm`, an agent without a login). A login of the login store or this host
  is never copied in live: only a start writes a refreshed one back at the run's end (a refresh token used up in
  the sandbox would leave the source's copy invalid); `--restart` (with `--with`) gives it with that write-back.
- `verified`: the new process checked from inside the sandbox against the lead's (section 3). Not ok: the
  companion is ended again and the add is refused (`code` `refused`).
- `notes`: present when the run's project file changed since its start and is not one you trusted (`"the project
  file … of web changed while it runs (by its agent?): what was added now uses the configuration web started with;
  review the file before its next start"`): the addition is checked against the file as its start read it, never
  against the file now (also recorded as a safeguard of the run).
- `error` of a refusal: the reason in the words of the command it called (`net allow`: "the hosts of its provider
  (…) were not opened: …control.sock is not there …"; `--restart`: resume's refusal), never only an exit status.
- `--dry-run`: every check, nothing done: `{"ok": true, "dry_run": true, "would": "live" | "restart", "opened", ...}`.
- `--restart`: where a live add is not possible, the start is started again with `--with AGENT`
  (`sandbox-ai resume START --restart --with AGENT`): `{"ok": true, "added": "restart", ...}`.
- ANSWERS (with `--restart`, and for `swap`): the new start's answers, as `sandbox-ai resume` takes them -
  `--again` / `--again-only ID` / `--no-again` (what the run released for the run), `--take-kept` / `--no-take-kept`
  (what you kept 'always' that the start does not read). A terminal is asked without them; nobody else is. The web
  interface asks first and sends `"again"` and `"take_kept"` with `"restart": true`; the app asks before it opens
  the restart's terminal.

Refused with a restart:

```json
{"ok": false, "code": "restart", "error": "hermes needs its read-only configuration (/etc/hermes), which a running sandbox cannot get: ...",
 "restart": ["resume", "web", "--restart", "--with", "hermes"]}
```

### `agents add START AGENT --helper [--model MODEL | --provider] [--yes] --json` - a helper in its own sandbox

The answer of `sandbox-ai mcp attach --helper AGENT START --live --json` (`mcp.attach_live`: `server`,
`attached`, `agent_restart`, `restart_in_place`, `message`, ...) with `"ok": true, "kind": "helper", "agent"` and
`"terminal": ["activity", "--session", START, "--follow", "--kind", "mcp"]` (a helper has no terminal: its tasks and
answers are the lead's MCP calls).

In a run with `--llm` the helper uses the run's model server (`--model MODEL`: another of its models), no provider
host and no login; `--provider`: its own provider instead - the human's choice, asked on a terminal (the app asks
first and passes `--yes`). Another model on a server that holds one (LM Studio) is asked first too (`--yes`).
Without a terminal and without those words such a start is refused with them named. The dry run (`--dry-run`) gives
`"where"`: where its model would run; it runs the helper's own start checks too (its image, folders, variables,
VPN), so what the add would refuse after a yes is said by the dry run. A refusal names every way out as a command
(`sandbox-ai agents add START OTHER --helper`, `... --provider`; in a mode that refuses it, the restart in a laxer
mode with it: `sandbox-ai resume START --restart --mode medium --helper AGENT`).

### `agents remove START AGENT [--helper] [--json]`

Companion: `{"ok": true, "start", "agent", "kind": "companion", "removed": "live" | "not running", "message"}` - its
tmux session ended (SIGHUP, then the session killed), its script taken out of the session folder. The hosts opened
for it stay for the run (said in `message`; `sandbox-ai net revoke` takes them back). A `--with` companion of the
start: refused, `code` `restart` with `["resume", START, "--restart", "--drop-option", "with=AGENT"]`.

Helper: the answer of `mcp detach --helper AGENT START --live --json` with `"ok": true, "kind": "helper"`.

### `team from-session START [--name TEAM] --json`

```json
{"ok": true, "team": "web", "lead": "claude", "lead_session": "web", "board": "team-web",
 "attach": {"...": "the answer of mcp attach team-web web --live"},
 "prompt": "You lead the team web of sandbox-ai: ...",
 "message": "..."}
```

The running start becomes the lead of a new team without a restart: the team is recorded (`team list`, `team show`),
its board's server `team-NAME` is attached live to the lead (`mcp attach --live`: the run's relay, rules, questions,
`mcp-calls.jsonl`). Then members are added with `team add-member`. `TEAM` default: the start's name made a team name
(a-z, 0-9, `_`, `-`, at most 20). `prompt` is what to tell the lead (the app shows it; nothing is typed into its
terminal). The board's server says the same in its MCP instructions. Refused: a start that is a member or lead of a
team already, a name in use, a start that does not run, or one that cannot take a server live (`code` `too-old`,
with `restart`: the words of the restart that gives it). A paused start: `code` `paused` with `resume` (its name:
resumed, then `team from-session` again); one a canary paused: `code` `canary-paused` with `resume` and `canary`.

### `team add-member TEAM AGENT [...] --json`

```json
{"ok": true, "team": "web", "agent": "codex", "session": "web-codex", "started": true,
 "terminal": ["attach", "web-codex"], "notes": ["note: the members' security modes differ (...)"],
 "logins": [{"agent": "codex", "problem": "missing", "where": "store"}]}
```

A sandbox of its own on the team's workspace, started like a member of `team start` (its first prompt, the board as
its `--mcp` server, the team's options and VPN, its own `--model`, `--llm`, `--mode`, `--vpn`, `--role`). It takes
from the running lead what narrows it and what its work needs (`"inherited"`: those options; `"inherited_text"` says
them), never less restricted than the lead; `"where"`: where its model runs. `--provider`: its own provider in a team
on a model server (your choice; said in `notes`). A member that cannot start is named as the new member, the lead
running on unchanged. The board
takes it at once (its members are read from the board's folder on every call). `--dry-run`: every check and the
launcher's dry run; nothing made. A team started before this version (its board knows a fixed list of members):
refused with `code` `too-old`.

### `team remove-member TEAM MEMBER [--delete-home] --json`

```json
{"ok": true, "team": "web", "agent": "codex", "session": "web-codex", "stopped": true, "deleted": false,
 "closed": [7, 9], "message": "..."}
```

Stops that member only; the others and the board run on. Its tasks not done yet are closed on the board with a word
from sandbox-ai (`closed`: their ids; `wait_for_answer` gives `"by": "sandbox-ai"`). The lead cannot be removed (stop
or delete the team). `--delete-home` deletes its session and HOME too; without it the session is kept (stopped) and
the same agent can be added again only after `sandbox-ai delete TEAM-AGENT --yes`.

### `team show NAME --json`

As before, and: `"sessions": {agent: session name}` (a team made from a session has its lead under the start's own
name), `"from_session": START or null`, `"live_members": true` (members can be added and removed while it runs).

### `agents swap START AGENT [--yes] [--dry-run] --json` - the start's own agent replaced

A kept start (running, paused or stopped) gets AGENT as its agent: its new start is checked first (as `resume
--restart` checks it: a refusal changes nothing), a running one is stopped, its HOME (with its manifest and review)
is parked in the session's folder as `homes/OLD/` with the old agent's agent arguments, whether its conversation
began, and its own saved options (`--model`, `--effort`, `--show-thinking`, `--binary`, `--image-variant`,
`--import-codex-auth`, its `--AGENT-enable`, an `--image` that does not hold AGENT); AGENT gets the HOME parked for it
(`homes/AGENT/`, its options and conversation back) or a fresh one, AGENT leaves `--with`, an `--llm-for AGENT=...`
goes, and the start is started (`resume`). Everything else of the start stays. Without `--yes` it asks on a terminal;
without a terminal it is refused (code `asks`). A team's start is refused (`refused`). Its dry run:

```json
{"ok": true, "dry_run": true, "start": "web", "from": "claude", "agent": "codex", "state": "running",
 "back": false, "parked_options": ["--model", "opus"], "message": "..."}
```

The swap itself answers `{"ok": true, "swapped": true, ...}`; a start that failed after the swap: code `failed`, its
text naming both ways on (`sandbox-ai resume START`, the swap back).

## 2. The app's backend (`projects/sandbox-ai-app/sandbox_ai_app/backend.py`)

Each runs the command above on HOST ("local" or a host of `sandbox-ai hosts`) and returns its JSON object; a
refusal raises `AgentsRefused` (a ValueError with `.code`, `.data`: the JSON object, `.restart`: the words or None);
an older sandbox-ai there raises `HostTooOld`.

| method | command |
|---|---|
| `agents_list(host, start)` | `agents list START --json` |
| `agents_add(host, start, agent, helper=False, dry_run=False)` | `agents add START AGENT [--helper] [--dry-run] --json` |
| `agents_remove(host, start, agent, helper=False)` | `agents remove START AGENT [--helper] --json` |
| `agents_restart_argv(host, start, agent)` | the terminal's argv of `agents add START AGENT --restart` |
| `agents_drop_restart_argv(host, start, agent)` | the terminal's argv of `resume START --restart --drop-option with=AGENT` |
| `agent_terminal_argv(host, words)` | the terminal's argv of an agent's `"terminal"` words |
| `agents_swap_check(host, start, agent)` | `agents swap START AGENT --dry-run --json` |
| `agents_swap_argv(host, start, agent)` | the terminal's argv of `agents swap START AGENT --yes` (asked in the app first) |
| `team_from_session(host, start, name=None)` | `team from-session START [--name TEAM] --json` |
| `team_add_member(host, team, agent, role=None, own=None, vpn=None, dry_run=False)` | `team add-member ... --json` (OWN: {"--model"/"--llm"/"--mode": value}) |
| `team_remove_member(host, team, member, delete_home=False)` | `team remove-member ... --json` |

## 3. The app's four places

The Sessions page (its buttons and right-click **Agents ▸**), a terminal tab's menu (While it runs › Agents), the
Operator window, and the **Board** (`board_agents_live.py`, through `agents_live_view.Agents`: the same calls and
questions). On the Board `--with AGENT` and `--helper AGENT` are parts (`companion`, `helper`: one per agent; the
round trip options -> parts -> options keeps them). While a start of the board's project runs (found as the Devices
and Limits parts find it: the board's first project folder on the board's host; `agents list --json` read in the
background):

| on the Board | on the running start |
|---|---|
| a companion part added | `agents add START AGENT` (its dry run said first); only with a restart: `agents add --restart` in a terminal, asked first |
| a companion part removed | `agents remove START AGENT`, asked first (`agents-remove`); one given at the start: `resume START --restart --drop-option with=AGENT`, asked first |
| a helper part added / removed | `agents add START AGENT --helper` / `agents remove START AGENT --helper` (asked first) |
| a member checked / unchecked on the Team part | `team add-member TEAM AGENT` with the part's role, model, LLM server and mode / `team remove-member` (asked first) |
| a Team part added to a plain session's board | `team from-session START [--name NAME]` (asked first) |

Each is offered first: Now and for the next start (the part stays), Only now (the part is taken off again: what Apply
writes stays as it was), Only for the next start (nothing is asked of the start). The listing's `state` and `can`
say what cannot be done (paused, not a kept start, `why`); `HostTooOld` says "update it". What runs is marked on its
part; an agent or member that runs without a part is offered as one, never added unasked.

## 4. How a companion added live is confined and checked

The companion is started by the sandbox's own tmux server, which runs inside Firejail in the sandbox (the guard
started it): `sandbox-ai` asks the sandbox's shell relay (the one `sandbox-ai shell` uses, itself inside the agent's
confinement) to run `tmux new-session -d -s agent-AGENT 'sh /sandbox/session/companion-AGENT.sh'`. Nothing of it
runs on the host; the host writes only the script (into the session folder, which the sandbox sees read-only) and,
as a start does, the agent's defaults into the sandbox HOME (through the launcher's own functions, which follow no
link; no login). So the new process has the lead's user, mount, PID, network, IPC, UTS and cgroup namespaces, its
seccomp filter, no capability, no_new_privs, its firewall, connection proxy (telemetry rules, approvals, privacy
check of pushes), MCP relays, rules and taint. Then it is verified: a check run through the same shell relay
compares `/proc/PID/status` and `/proc/PID/ns/*` of the companion's process with the lead agent's (namespaces,
`NoNewPrivs: 1`, `Seccomp: 2`, the number of seccomp filters, every capability set empty, the user, the LSM
label); one difference and the companion is ended and the add refused.

A live companion is possible only where the start already has everything else for it: the run's image holds the
agent (a team image: `--with` at the start, or `sandbox-ai build team`), the agent needs nothing mounted read-only
(Claude Code, Codex and OpenCode; the others have a managed configuration at a fixed path: a restart), the run holds
no enforcing rules for the agent's own tools (their hooks are read-only mounts: a restart), the backend is Podman.
Everything else is `code` `restart` - unless the restart would refuse it too (Codex, Letta Code and Pi `--with` in a
run with `--llm`: their model is an option of their own command): then `code` `refused`, with what works (`--helper`).
