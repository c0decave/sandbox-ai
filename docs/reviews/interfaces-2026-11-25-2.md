# Interfaces review 2 of 3 (2026-11-25): agents working together

Reviewer 2's focus of the three interface reviews of 2026-11-25: agents that work together, in one sandbox or in
linked sandboxes - companions (`--with`), helpers (`--helper`, `sandbox/agent_mcp.py`, `mcp attach --helper --live`,
`--helper-of`), session bridges (`sandbox/bridge.py`, `sandbox/bridge_remote.py`: pairing, relayed bridges, rejoin,
presets with a bridge, observers), Cairn's workers (`sandbox/cairn.py`, `cairn_relay.py`, `cairn_runtime.py`), the
MCP relays and gateway rules between agents, taint across agents, attribution, shared HOME and workspace, and what one
agent can do to another.

Branch `review/interfaces-2`, from `main` at 20c15b4c (0.2.3). Worked independently of reviewers 1 and 3 (their
reports and branches were not read). Night mode: the human was away; the decisions taken without asking are logged
in section 4.

How: the modules were read function by function with their callers (`agent_mcp.py` whole; `bridge.py` whole;
`bridge_remote.py`'s rejoin, exposure and relay parts; `cairn_relay.py` whole, `cairn.py`'s checks and notes; the
launcher's companion, helper, telemetry and relay-config code; `mcp.py`'s helper command, instance logic and live
attach/detach; the runtime's `mcp_serve`, `stop_process`, `HookServer.decide`, `Ruleset.mcp`, `Taint`), and run
through their real entry points with stand-ins where this sandbox has no Podman or Bubblewrap: `agent_mcp.py` as a
process with fake agents on `$PATH`, the relay's stop sequence (stdin closed, then SIGTERM) replayed against it;
the lead's relay rules compiled by the runtime's own `Ruleset` and decided for a tainted and an untainted run;
relayed bridges between two "other hosts" through the fake-SSH harness of `tests/test_bridge_relay.py` with a canary
event in the gap; the telemetry ruleset of a team-image start compiled and asked. The README sections (EN and DE),
the sandbox-ai skill source, the design docs (`docs/BRIDGE_DESIGN.md`, `docs/CAIRN_REVIEW.md` where cited) and the
live-check list were compared with what the code does.

## 1. Findings

| # | Severity | Area | Finding | State |
|---|---|---|---|---|
| 1 | medium | helper | A helper's task ran on after its server was stopped: no time limit any more, the "one task at a time" lock gone with it, so the next connection's task ran beside it on the same HOME and `/work` | fixed |
| 2 | medium | helper, taint | Taint laundering through a helper: a lead that untrusted content tainted could hand its helper - whose run has a taint of its own, clean - what the rules for tainted runs hold for the lead (`tainted-bash: ask`), and the helper did it unasked | fixed (a tainted lead's task is asked) |
| 3 | medium | helper, docs | README and `agent_mcp.py` said the helper "reads no project settings or project MCP servers" from the shared `/work`: true for Claude Code, Codex, OpenCode and OpenCode 2 only; Qwen Code, Letta Code, Goose and Pi (after its trust question) read their project files there (Hermes, DSH, OpenHands and nanobot not verified), so a lead can plant settings, hooks or MCP servers that run in the helper's sandbox with its login | docs fixed; code: proposal P1 |
| 4 | low | companions, telemetry | The proxy's telemetry-path rules (Claude Code's `/api/event_logging/**`, Codex's analytics) were made only for the run's own agents, not for the others of the team image, which can be typed in its shell - README promises them "for every agent of the team image" | fixed |
| 5 | low | bridge, relayed | A relayed bridge rejoined after its link was lost took the canary count of the rejoin as its baseline: a canary that went off in the gap (the relaying machine asleep) was never alarmed, and the bridge came back active | fixed |
| 6 | low | bridge | `answer` moves the peer's content across but is never asked, also under `--ask each` (whose help says "every call"); the design (section 5.4) lists the asked tools without it, deliberately | open: proposal P3 |
| 7 | low | bridge | `pause_peer` pauses the peer by its start's *name*: within the broker's one-second look a new run of the same start could be paused instead | open (low; P5) |
| 8 | low | helper | Two leads on one workspace share the helper (documented); its `continue` goes on in the helper's last conversation, which may be the other lead's - context of one lead reaches the other | open: documented in the report only (P4) |
| 9 | info | helper, taint | The other direction: a helper that untrusted content tainted (WebSearch, a kit's host marked untrusted) answers the lead, and the answer does not taint the lead | open: proposal P2 |
| 10 | info | live check | No live check gives a real helper a task through a real lead's relay, and none runs a companion's one-shot command in the team image | open: proposal P6 |

Checked and found sound (no finding): the helper's definition digest (a second lead with other rules, mode, skip
flag or keys is refused instead of sharing a laxer helper); `--helper`/`--with` refused with `--offline`, `--llm`,
in `high`/`paranoid` and under a policy forbidding `--mcp`, also for `mcp attach --helper --live` (live_arguments
runs the start's checks and the run's mode's widening check); the helper's prompt after `--` or as an option's own
value for every harness; the bridge's grant (only the human, never from a sandbox), its path walk (`O_NOFOLLOW` from
`/`, `.git`, `..`, control characters, private folders, canaries, non-regular files), writes (diff shown whole,
re-checked digest, `O_TMPFILE`/rename), exposure hops and the loop guard, the untrusted marking of every
content-carrying tool in the receiving run's relay, framing with a per-result marker, limits and rates; rejoin's
checks of grant, peer run, limits and time; the Claude login write-back of companions (only the source's own
account, checked with Anthropic, never a login created); Cairn's relay (exactly the two drivers' command lines, the
project folder under `/work/cairn/runs`, snapshots bounded, the worker gone ends the group, the pause after failures);
attribution of rule hooks (the agent's name and the kernel's peer process in every question); the live attach of
Claude's `~/.claude.json` (its own lock, never through a link, taken out at the run's end).

### 1.1 Details

**1. A helper's task outlived its server (medium).** `agent_mcp.py` starts the agent in a session of its own
(`start_new_session=True`, so that its timeout can end the whole group) and holds the lock file in HOME while the
task runs. When the lead's connection ends during a task, the helper sandbox's relay (`runtime.mcp_serve`) closes the
server's input and, after `MCP_EOF_GRACE` (10 s), terminates it (`stop_process`). Python's default SIGTERM ended
`agent_mcp.py` at once, but not the agent's group: the task ran on, with no limit (the 30 minutes were the server's
`communicate(timeout=...)`), and the lock's descriptor closed with the server (Python opens it close-on-exec), so the
next lead's connection got a new server whose task ran beside the orphan in the same HOME and `/work`.
Reproduce: `tests/test_agent_mcp.py::test_a_task_ends_with_its_server` (the real script, a fake `opencode` that
records its PID and sleeps; stdin closed, SIGTERM - the relay's sequence; the fake agent must be gone). Fixed:
`Helper.process` is the running task, `Helper.end_task()` stops its group (`stop`: SIGTERM, then SIGKILL), and
`main` installs a handler for SIGTERM, SIGHUP and SIGINT that ends the task and exits (the lock is given back by
`ask`'s `finally`).

**2. Taint laundering through a helper (medium).** A run's taint lives in its supervisor. The lead's relay marks
nothing of a helper untrusted and the helper's own run starts clean, so a lead tainted by a web page (rules: `"when":
{"tainted": true}` - `tainted-bash: ask`, `tainted-writes: ask`) could give `ask("run: git push ...")` and the
helper's Bash ran without the question the lead's own Bash would get. With companions (`--with`) this does not happen:
they share the lead's supervisor and its taint. Fixed conservatively within the existing rule machinery: for every
helper, `mcp_relay_config` adds a ruleset `helper` with one rule, `helper-task-of-a-tainted-run` (`tool: ask`,
`when: {tainted: true}`, `decision: ask`), to the lead's relay of that helper - at a start and for `mcp attach --helper
--live`. An untainted lead is unchanged; a tainted one's every task is put to the human, with why ("asked because
untrusted content from news.example entered this run ..."). Test:
`tests/test_agent_helpers.py::test_a_tainted_leads_task_to_its_helper_is_asked` (the runtime's own `Ruleset` decides).
Only a live check can prove the question reaches `sandbox-ai approvals` from a real relay (section 5).

**3. Helpers and project files of the shared workspace (medium, docs).** Only Claude Code (`--setting-sources user
--strict-mcp-config`), Codex (the folder not trusted) and OpenCode/OpenCode 2 (`OPENCODE_DISABLE_PROJECT_CONFIG=1`)
are kept from `/work`'s project settings. The repository's own notes say the others read theirs: Qwen Code's
settings "the user's and the project's" (`qwen.py`; with `-D` folder trust is off, so `/work` counts as trusted),
Letta Code's project hooks (`letta.py`: refused only while rules hold), Goose's project plugins `.agents/plugins`
(`goose.py`), Pi's `.pi/` after its trust question (`pi.py`). The README's general sentence was wrong for those;
corrected (EN and DE) to name the four that are kept from it and to say what the others read and what that means (a
lead can plant settings, hooks or MCP servers that run in the helper's sandbox, with its login). Already in the
limits: "Give a helper what you would give the lead, its login included". Code: proposal P1.

**4. Telemetry rules of the team image's other agents (low).** `telemetry_rules` made the switchable agents' path
rules for `team(a)` only. In `opencode --with hermes` the team image also holds Claude Code and Codex; a `claude`
typed in its shell had its command guard's opt-outs, but not the proxy's refusal of `/api/event_logging/**` should
`api.anthropic.com` be open for another agent of the run (an Anthropic `--api-key`). Fixed: the rules are made for
`image_agents(a)` (the run's agents and the image's others); a plain start's image holds only its agent, so nothing
changes there. Test: `tests/test_telemetry.py::test_the_team_images_other_agents_get_the_proxys_rules_too`.

**5. A canary in a relayed bridge's gap (low).** `bridge_remote.rejoin_half` set `canary_baseline` to the count at
the rejoin. The broker suspends a bridge (with an alarm) when a side's canary count passes its baseline; `bridge
resume` moves the baseline because the human has looked. A canary event while the link was lost had been seen by
nobody, yet the rejoined bridge came back active. Fixed: the half keeps the baseline it had (`min` of it and the
count now, for a log that shrank), so the first check after the rejoin suspends it with the alarm. Test:
`tests/test_bridge_relay.py::test_a_canary_alarm_while_the_link_was_lost_suspends_the_rejoined_bridge` (two other
hosts through the fake SSH, the canary event written while the relay is away).

**6.-8.** See the proposals. **9.** See P2.

## 2. What was fixed (commits on `review/interfaces-2`)

Each with its failing test first, then the fix:

- `ae5b4cd3` agent_mcp: a helper's task ends with its server - finding 1 (`sandbox/agent_mcp.py`, its docstring
  also for finding 3; `tests/test_agent_mcp.py`).
- `3f4dbe17` docs: the helper sections of README and README_DE - findings 1, 2 and 3.
- `9f0cb3cd` helper: a tainted lead's task is asked first; telemetry rules for every agent of the team image -
  findings 2 and 4 (`sandbox/agent_sandbox.py`: `HELPER_TAINT_RULE`, `mcp_relay_config`, `telemetry_rules`; the
  skill source and its generated copies; `tests/test_agent_helpers.py`, `tests/test_telemetry.py`).
- `7739d5eb` bridge rejoin: the canary baseline is kept - finding 5 (`sandbox/bridge_remote.py`,
  `tests/test_bridge_relay.py`).
- this report.

Tests run (one process at a time, `TMPDIR=/root/tt-reviewif-2`): `tests/test_agent_mcp.py`,
`tests/test_agent_helpers.py`, `tests/test_agent_companions.py`, `tests/test_telemetry.py`, `tests/test_skill_sync.py`,
`tests/test_modes.py`, `tests/test_taint.py`, `tests/test_killswitch.py`, `tests/test_agent_sandbox_contracts.py`,
`tests/test_bridge.py`, `tests/test_bridge_relay.py`, `tests/test_bridge_remote.py`,
`tests/test_bridge_e2e_processes.py`, `tests/test_presets_bridge.py`, `tests/test_cairn_relay.py` and the docs tests
(`test_docs_every_option.py`, `test_main_help.py`, `test_completion.py`) - all green; the new tests also under Python
3.9 (`/root/venv39`).

## 3. What is open

- P1-P6 below (product decisions or work beyond a review).
- Findings 6-10.

## 4. Decided without asking (night mode)

- Finding 2: the conservative default - ask the human about a tainted lead's every task to a helper - rather than
  tainting the helper's run from the lead's (which needs a new supervisor-to-supervisor path, P2) or refusing the
  task. It only fires in runs that have untrusted sources marked and became tainted.
- Finding 3: corrected the claim in the docs instead of switching off project files for eight harnesses whose real
  behaviour this sandbox cannot run (P1 says how).
- Finding 6: left as designed (the design doc names the asked tools); proposal only.

## 5. What only a live check can prove

- Finding 1 in a real helper sandbox: a lead disconnecting mid-task (Claude Code's `/mcp` reconnect, a lead's
  restart) - the helper's agent process gone within the relay's grace, the next task not refused as busy for long.
- Finding 2 end to end: a lead tainted by a marked host, its `ask` to the helper appearing in `sandbox-ai approvals`
  with the taint's reason, and the helper's task running only after "allow".
- Finding 5 on two real hosts with the relaying laptop asleep.
- Finding 3's premise for each harness (which project files Qwen Code, Letta Code, Goose, Pi, Hermes, DSH, OpenHands
  and nanobot read in a non-interactive one-shot run in `/work`).

## 6. Proposals

- **P1 - keep every helper from `/work`'s project files** (finding 3), per harness, each with a test against its
  reviewed release: Qwen Code - folder trust on for a helper (its system settings) and `/work` not trusted, or a
  `--helper-of` system setting that drops project `mcpServers` and hooks; Letta Code - refuse a helper start when
  `/work/.letta` has hooks, as it is refused while rules hold; Goose - the plugin guard refusing project plugins for a
  helper; Pi - its trust question answered "no" for a helper. Options: (a) per harness as above (most work, keeps
  each helper's own features), (b) a helper gets a read-only snapshot of `/work`'s agent folders hidden (`.qwen`,
  `.letta`, `.agents`, `.pi` masked by empty read-only mounts) - simple, one place, (c) docs only (done).
  Recommended: (b), then (a) where a harness needs its project folder.
- **P2 - taint in both directions between a lead and its helper.** Options: (a) the lead's relay marks the helper's
  `ask` results untrusted (as a bridge's peer content is) - simple, coarse: every helper answer taints the lead;
  (b) the helper's supervisor reports its taint with each result (a field the lead's relay reads, from the helper's
  `--internal-mcp-serve` gateway, which would need the helper run's taint), and the lead's relay taints the lead only
  when the helper's run was tainted - precise, a new path between two supervisors; (c) the tainted lead's task
  taints the helper's run (instead of finding 2's question). Recommended: (b) together with (c).
- **P3 - `answer` under `--ask each`** (finding 6): ask the human about each answer too when the bridge is `--ask
  each` (the answer is shown whole, as other content is), or reword the help ("each call that sends content; a
  peer's answer to an allowed question is not asked").
- **P4 - a helper's `continue` per lead** (finding 8): name the conversation per lead run (Claude `--resume` with
  the session id the helper's first answer of that connection had; Codex `resume ID`), or say in the README that
  `continue` may go on in another lead's conversation of the same workspace.
- **P5 - `pause_peer` by the run** (finding 7): `starts.act("pause", peer["run"])` with the run id the bridge holds,
  so that only the bridged run is ever paused.
- **P6 - live checks for agents together**: `helpers-live` (a lead with `--helper` of each harness that has a login
  or `--llm`, one `ask`, the answer and the call in `mcp-calls.jsonl`; the lead disconnected mid-task: the task
  gone) and `companions-live` (the team image with one `--with` agent, its one-shot command from the shell, its
  telemetry hosts refused). A bridge write-question hint is a cheap addition to `bridge-live`: flag writes to agent
  configuration (`CLAUDE.md`, `AGENTS.md`, `.claude/`, `.codex/`, `.mcp.json`, `.qwen/`, `.letta/`, `.pi/`,
  `.github/workflows/`) in the question's text, so that an injected peer's write of instructions stands out.
