# Several agents: check 1 of 2, the matrix (2026-11-28)

Branch `review/multi-agent-1` from `i18n/all` (0.2.39, 0b20f120). Nothing is fixed here: every finding has a
test that is `xfail(strict=True)` with its number, and every cell that works has a passing one.

- `tests/test_multi_agent_matrix.py`: the start, the ways by configuration, presets, what the added agent gets
  of the lead's options, adding to a running start, logins, the fix plan, `agents list`.
- `tests/test_web_multi_agent.py`: the web's start form and Add agent, with the host's sandbox-ai being the real
  `./sandbox-ai` of a fake host.
- `projects/sandbox-ai-app/tests/test_multi_agent_matrix_app.py`: the app's dialogs and questions, offscreen, in
  English and German.
- `tests/test_live_gaps.py::test_live_several_agents` with the optional live check `several-agents-live`
  (`scripts/live_check.sh --only several-agents-live`). It covers what only rootless Podman proves.

R1 to R3 are the three reported cases that `feature/agents-with-llm` is fixing: R1 a member and the lead's
project file, R2 a member without the lead's model server and bypass, R3 a helper or companion refused on a run
with `--llm`. They have tests here too, marked `R1` to `R3`, so they turn red once that branch is merged.

## How it was run

- **Starts:** the real entry point `./sandbox-ai` on a fake host (`tests/live_fakes.Host`, Podman faked). Each
  start was checked with `--dry-run`, `--fix-plan` or a fake Podman run. The host had LLM servers of every kind
  that `llm.py` knows:
  - `macbook`: LM Studio in the LAN, the user's `192.168.50.20:1234`
  - `loc`: Ollama on loopback
  - `lcpp`: llama.cpp
  - `vl`: vLLM
  - `remote`: an OpenAI-compatible server over HTTPS

  It also had a WireGuard profile `wg1`, a Tor profile `tor1`, a trusted project file for every agent, the
  user's own project file (OpenCode with `--llm macbook --vpn tor1 --vpn-bypass-tcp`) and the identity `work`.
- **Running starts:** a fake Podman run that lasts (`FAKE_PODMAN_RUN=0:240`, with a fake Tor for Tor). Against
  these, `agents list/add/remove`, `team from-session` and `team add-member --dry-run` ran through
  `./sandbox-ai`.
- **What the fake cannot run:** a team made of a running start needs its board's sandbox. Those cells ran the
  real `team.from_session` and `team.add_member` in-process, with the board's attach stood in for
  (`tests/test_agents_live.py`'s `running` fixture). That is marked "in-process" below.
- **Size of the matrix:**
  - All pairs of the 12 harnesses for `--with` and `--helper`, plain: 288 cells. These ran in-process, with the
    launcher's own checks, and the plain configuration also through the entry point (288 dry runs: same result).
  - For every other configuration: Claude Code, Codex and OpenCode as lead and added agent, plus each other agent
    once as lead and once as added. That was about 560 dry runs; 60 representative cells are kept as tests.

### What was not run, and where I am unsure

- **Real Podman and Bubblewrap.** These are in the live check below: a helper's `/work`, a companion live and
  with a restart, a member's `/work`. A restart with a companion (`agents add --restart`) was started through the
  fake, but the resumed session never became ready there (the fake has no runtime that says it is ready), so
  "restarted with it" is unproven.
- **Remote hosts (`hosts run`, the app's remote path).** Read only, not run: they forward the same commands.
- **The administrator's policy.** Not run through the entry point: `/etc/sandbox-ai/policy.json` must belong to
  root. The existing in-process tests (`test_strict_modes_and_the_policy_refuse_helpers`) cover `forbid: --mcp`
  against helpers.
- **The Board's Agent and Team parts.** Read only. `board_agents_live.py` uses the same `agents list` answer as
  the Sessions page, so finding 14 holds there too.
- **The Operator's panes and task field per agent, `stop` with keep, the report.** Not checked beyond the
  existing tests.
- **Finding 2.** I am sure what the helper lacks (its command line). Whether each lack is wrong is a judgement,
  given per option below.

## The answer: can one start with several agents, and add one to a running sandbox?

Starting with several agents works in the plain configuration for every way and every pair (except the two pairs
that are rightly refused). Adding to a running start works for a helper at once and for a companion with a
restart.

Both break in the user's kind of configuration (`--llm`, R3), in the strict modes and in runs without a kept
start. Several of the ways an agent is added lose what the lead was given. Two of those losses are
security-relevant (findings 1 and 3).

How to read the table:

- **works:** it starts. For a running start, it is added or the restart that adds it is offered.
- **refused rightly:** the refusal fits and names the way out.
- **refused wrongly:** the human should decide, or the text names the wrong problem or the wrong way out.
- **broken:** it starts, but something is lost or a promise is not kept.

| way \ configuration | plain | project file | `--llm` (any kind) | user's (Tor + LAN `--llm` + bypass + project file) | WireGuard | Tor | high / paranoid | `--offline` | no-proxy, ask off/allow, identity, Bubblewrap | run without a kept start |
|---|---|---|---|---|---|---|---|---|---|---|
| `--with` at a start | works: all 130 pairs (itself and OpenCode beside OpenCode 2 refused rightly) | works for the lead's file; the added agent's file refused rightly (plain start) | refused wrongly (R3) | refused wrongly (R3) | works | works | refused rightly; the floor's text is wrong (F7) | refused rightly | works | n/a |
| `--helper` at a start | works: all 144, the same agent too (five without a login refused rightly, with `--api-key` as the way out) | works | refused wrongly (R3) | refused wrongly (R3) | works (borrows the lead's tunnel) | works | refused rightly | refused rightly | works, but the helper gets neither `--hide` (F1) nor `--ask`, `--budget`, `--identity`, `--privacy-check`, `--toolchain` (F2) | n/a |
| `--cairn --with --cairn-workers` | works | works | refused wrongly (R3: only the lead can work) | refused wrongly (R3) | works | works | refused rightly | refused rightly | Bubblewrap refused rightly | n/a |
| `team start` | works (also all 11 agents, also OpenCode with OpenCode 2) | lead's file: refused wrongly (R1); a member's file: the lead refused wrongly (F9); `-- --no-config` works | works for every kind (Claude Code on a server without `/v1/messages` refused rightly) | works (`team start ... -- --llm ... --vpn-bypass-tcp ...`) | refused rightly (`--member-vpn`) | works | high works; paranoid refused wrongly (F4) | works (each member offline) | works | n/a |
| presets (sand-chess, hermes-claude, showcase-second-opinion, cairn-pentest-board, cairn-local-llm) | works | - | second-opinion and cairn-local-llm with `--with`: refused wrongly (R3) | - | works (cairn-pentest) | works (cairn-pentest) | - | - | - | n/a |
| the web's start form and its fix plan | as `--with` / `--helper` | as above | the fix plan offers the team image's build for a start that is then refused (F13) | the same (F13) | as above | as above | as above | as above | logins of the added agents never asked about (F8) | n/a |
| `agents add` (companion) | own image: the restart offered (works); team image: live (works, dry run) | works | refused wrongly, no way out (R3) | refused wrongly, no way out (R3) | as plain | as plain | refused rightly; the way out is a start's (F7) | refused rightly | older sandbox-ai, Bubblewrap, rule hooks: the restart offered (works) | refused with mcp attach's words (F5) |
| `agents add --restart` | offered; the real restart is unproven (live check) | - | refused wrongly (R3) | refused wrongly (R3) | - | - | refused rightly (F7 text) | refused rightly | - | F5; a stopped session gets mcp attach's `--live` text (F6) |
| `agents add --helper` (live) | works (dry run) | works | refused wrongly (R3) | refused wrongly (R3) | works | works | refused rightly (F7 text) | refused rightly | works; same gaps as at a start (F1, F2) | F5 |
| `agents list` (what the app, Board and web offer) | right for companions | - | offers every helper and the team although they are refused (F14) | F14 | - | - | F14 | F14 | - | F14 (team offered, refused with F5's text) |
| `team from-session` | works (in-process) | - | works (in-process) | works (in-process) | - | - | - | - | - | refused with mcp attach's words (F5) |
| `team add-member` | the member gets the lead's mode and VPN (works, in-process) | R1 | the member lacks `--llm` and the bypass (R2) | R2 | WireGuard shared: refused rightly | works | paranoid member: F4 (`--member-mode`) | the member is online while the lead is offline (F3) | the member lacks `--hide`, `--ask`, `--identity` (F3) | - |
| `agents remove` / `remove-member` | a companion given at the start: the restart offered (works) | - | - | - | - | - | - | - | - | - |
| the app (Sessions page, Operator, Board) | dialogs fit when opened (works, en and de) | - | the helper is promised, then refused after the yes (F14) | F14 | - | - | - | - | the reason is cut to one line once another agent is chosen (F16); the restart offer always names the team image (F10); a member's notes only under "Show details…" (F12); the lead's words in the details box (F15, the reported K5) | - |

## Findings

Severity is the harm to the human: high is a security gap or a whole way that fails, medium is a wrong refusal or
a broken promise in a common case, low is a wrong text or a rare case.

### F1 (K3, high, security): a helper sees the files its lead hides

**Commands.**

```
claude --hide .env --helper claude
sandbox-ai agents add RUN codex --helper
```

The second is a live add to a start that has `--hide`.

**What happened.** In the fake Podman's log, the lead's container gets
`type=bind,src=/tmp/agent-sandbox-…/hidden/file,dst=/work/.env,ro,…`. The helper's container
`agent-mcp-helper-claude-…-agent` on the same `/work` gets only
`type=bind,src=…/ws,dst=/work,rw,nodev,nosuid`: no overlay for the hidden file.

**Cause.** `mcp.helper_command` passes `--mode`, `--telemetry`, `--workspace-ro`, `--no-auth`, `--rules`,
`--dangerously-skip-permissions` and the VPN, and nothing of `--hide`. The helper is started with `--no-config`,
so a `--hide` in the project file's options is lost as well.

**What should happen.** What the human hid from "the agent" is hidden from every agent on that `/work`.

**Certainty and tests.** Sure. `test_e2e_a_helper_sees_the_file_its_lead_hides` (the entry point with the fake
Podman), `test_what_a_helper_gets_of_the_leads_options[--hide]`. The live part is in `several-agents-live`.

### F2 (K3, medium): a helper lacks the lead's other choices

**What happened.** The helper's launcher command (`mcp.helper_command`, in-process) has none of these:

- `--ask off` and `--ask allow`: the helper asks where the human said not to, or holds where the human allowed.
- `--budget USD`: the helper's model requests are outside the budget.
- `--identity NAME` and `--git-identity`: the helper commits as the default identity.
- `--privacy-check always`: the helper's pushes to private remotes go unchecked.
- `--toolchain NAME`: the helper cannot build what it is asked to review.

These lacks are right: `--allow-host` (the helper's own request is asked), `--no-proxy` (the helper keeps its
proxy, which is stricter) and `--kit` (the helper has its own kits).

**What should happen.** The options that narrow what the lead may do, and the ones that say who works and at
what cost, hold for its helper. A widening option is asked about instead.

**Certainty and tests.** Sure about the command line. For `--toolchain` and `--privacy-check`, the judgement is
open to discussion. `test_what_a_helper_gets_of_the_leads_options`.

### F3 (K3, high, security): a member added to a team made of a running start gets only the lead's mode and VPN

**Commands.** `team from-session RUN`, then `team add-member RUN codex`. The lead is Claude Code with
`--offline`, `--hide .env`, `--ask off` or `--identity work`.

**What happened.** `team.from_session` records `options: ["--mode", MODE]` and the VPN, nothing else. The
member's start (`team.add_member`, its argv in-process) has none of the lead's options. So a member of an offline
lead reaches the internet, and a member of a lead that hides `.env` reads it. R2 is the `--llm` and bypass part
of the same gap.

**What should happen.** The member gets what the lead narrows, as `team start ... -- OPTIONS` gives every member.

**Certainty and tests.** Sure. `test_what_a_member_added_to_a_team_made_of_a_running_start_gets`. The live part
is in `several-agents-live`.

### F4 (K2 and K4, medium): a team in paranoid is refused for an option the human never gave

**Commands.**

```
sandbox-ai team start t --agents claude,codex -- --mode paranoid
sandbox-ai team start t --agents claude,codex --member-mode codex=paranoid
```

**What happened.**

> t-claude: --session t-claude widens the security mode paranoid (--mode): a session keeps its HOME beyond the
> run; leave it out, or choose a laxer mode: --mode high

**Why it is wrong.** Every member of a team is a session, so "leave it out" is impossible. The refusal is right,
but it should say so: "a team keeps each member's session (its HOME) beyond the run, which paranoid does not
allow: start the team in high or lower". `team add-member --mode paranoid` takes the same path (read only).

**Certainty and test.** Sure. `test_ways_by_configuration[mode-paranoid-team|team|claude+codex]`.

### F5 (K2 and K4, medium): a run without a kept start answers with the MCP server's refusal

**Commands.** On `claude --no-keep` (a paranoid run has no kept start either):

```
sandbox-ai agents add RUN codex
sandbox-ai agents add RUN codex --helper
sandbox-ai team from-session RUN
```

The web's Add agent does the same.

**What happened.**

> RUN is a run without a kept start, which keeps nothing to check the server against; end it (sandbox-ai stop RUN)
> and start anew with --mcp NAME

The code is `not-running` while the run is running.

**What should happen.** Say why an agent cannot join this run and give the way that fits: "start it again with
`--with codex` or `--helper codex`" (or a team).

**Certainty and tests.** Sure. `test_e2e_a_run_without_a_kept_start_says_what_an_agent_needs` and the web's
`test_add_agent_on_a_run_without_a_kept_start_says_what_the_agent_needs`.

### F6 (K2 and K4, low): `agents add STOPPED codex --restart` answers with `mcp attach --live`'s words

**What happened.**

> p6 does not run (stopped): --live is for a running sandbox; without it the server is attached for its next start

**What should happen.** "p6 is stopped: start it with it: `sandbox-ai resume p6 --with codex`".

**Certainty and test.** Sure. `test_e2e_add_restart_to_a_stopped_session_says_how_to_start_it_with_the_agent`.

### F7 (K4, low): in the strict modes, a live add names a start's way out and the wrong origin

**What happened.** On a running `claude --mode high`, `agents add RUN codex` gives:

> --with codex widens the security mode high (--mode): … leave it out, or choose a laxer mode: --mode medium (or
> set "mode" in the project file or in …/defaults.json)

**Why it is wrong.**

- For a running start the way out is `sandbox-ai mode RUN medium` (then add), or
  `agents add --restart` after `mode --restart`.
- With `--mode-at-least high`, the same text says "(--mode)", which the human never typed. The app passes
  `--mode-at-least` for a preset's mode.

**Certainty and tests.** Sure. `test_e2e_a_live_add_in_mode_high_names_the_way_for_a_running_start` and
`test_ways_by_configuration[mode-at-least|with|claude+codex]`.

### F8 (K6, medium): a companion's or helper's missing login is neither said nor offered

**Commands.** `claude --with codex` or `claude --helper codex` on a host without a codex login.

**What happened.**

- `--fix-plan`, which the app and the web ask about before a start, lists only `login:claude`.
- A real start (fake Podman) says only "the host has no claude login".
- `team start` does name every member's missing login, with a question on a terminal.

**What should happen.** Every agent of the start is checked as a member is.

**Certainty and tests.** Sure. `test_a_start_names_the_missing_login_of_each_of_its_agents` and the web's
`test_the_start_form_names_the_logins_of_the_added_agents`. Passing: `test_a_team_names_every_members_missing_login`.

### F9 (K2 and K4, medium): `team start` where the project file belongs to a member refuses the lead

**Command.** `team start t --agents claude,codex -w DIR`, where `DIR/.sandbox-ai.json` is for codex.

**What happened.**

> t-claude: DIR/.sandbox-ai.json is for codex: start it with sandbox-ai codex, or start claude with --no-config

That way out is a plain start's. For a team it is `-- --no-config` (which works) or "let codex lead". This is the
sibling of R1, with the lead and the member reversed; it may be fixed by R1's fix if that exempts every member.

**Certainty and test.** Sure. `test_ways_by_configuration[pf-member|team|claude+codex]`.

### F10 (K4 and K6, low): the Operator's restart offer always names the team image

**What happened.** `OperatorWindow.offer_restart` ends every reason with "Restart it now with the team image?"
and the button "Restart with the team image". That includes Bubblewrap ("is added while a sandbox runs only with
Podman") and rule hooks, where no team image is involved.

**Certainty and test.** Sure. `test_the_operators_restart_offer_for_bubblewrap_does_not_promise_a_team_image`.

### F11 (new kind: noise, low): `agents list RUN` prints notes about agents nobody adds

**What happened.** `agents list RUN` checks every agent and prints, on stderr, one line per agent without a login:

> agent-sandbox: note: --with goose: Goose has no login; it reaches a model with this start's --api-key …

There are five such lines, though the human only listed.

**Certainty and test.** Sure. `test_e2e_agents_list_says_nothing_of_agents_nobody_adds`.

### F12 (K5, low to medium): Add member… puts the dry run's notes behind "Show details…"

**What happened.** On the Sessions page and in the Operator, `confirm_member` asks
"Codex joins team crew … as crew-codex." and puts the notes into `details`. One of those notes is the security
note "the members' security modes differ on one workspace … the laxest one's agent can change what the others
run".

**Certainty and test.** Sure. `test_add_member_says_its_notes_in_the_question`.

### F13 (K6, medium): the fix plan offers minutes of building for a start that is then refused

**What happened.** On a host where the team image is not built yet, `--fix-plan` answers exit 0 with
`image:localhost/team-…` to build, and the app and the web ask about that build. This happens for:

- `opencode --with opencode2`
- `opencode --llm loc --with codex` (the user's kind, R3)
- `claude --cairn --with codex --offline`

The dry run of the same start refuses it, and so does the start once the image is built. The image check runs
before `check_companions`.

**Certainty and tests.** Sure. `test_the_fix_plan_refuses_what_the_dry_run_refuses` (CLI) and
`test_the_start_forms_fix_plan_says_what_the_start_says` (web).

### F14 (K6, medium): `agents list` offers helpers and a team that the add then refuses

**What happened.** `can.helper` is every agent not yet a helper, in every run: `--llm`, `--offline`, high,
paranoid, `--no-keep`, and the five agents without a login. `can.team` is true for runs without a kept start too.

The Sessions page's Add agent… then says "Codex works in a sandbox of its own on the same /work …", asks "…
starts in a sandbox of its own … as a helper", and only after the human's yes shows "--helper: a helper reaches
its own provider, which --llm keeps out of this run". The Board's Agent part and the web build on the same
answer.

**Certainty and tests.** Sure. `test_e2e_agents_list_offers_only_what_an_add_takes` and the app's
`test_add_agent_as_a_helper_is_not_promised_where_it_is_refused`.

### F15 (K5, low to medium, the reported case): the words for the new lead are in the details box

**What happened.** The Sessions page's Make it a team… shows "Tell it about its team …:" with the prompt only in
`details`. The Operator does it right: it puts the prompt into the lead's task field.

This case was reported, but it is not one of the three that `feature/agents-with-llm` fixes, so it is numbered
here.

**Certainty and test.** Sure. `test_make_it_a_team_says_what_to_tell_the_lead_where_it_can_be_read`.

### F16 (K5, low): Add agent…'s reason is cut to one line once another agent is chosen

**What happened.** The dialog opens on the first agent, whose note is one line ("OpenCode joins this sandbox
now…"). The human then chooses Codex, whose reason sandbox-ai gives in up to 600 characters. The label keeps the
20 px the dialog had and the reason is cut. Measured with `test_layout.clipped`: it needs 42 to 84 px, in English
and in German.

Opened directly on that agent, the dialog fits (passing).

**Certainty and test.** Sure. `test_add_agent_dialog_reads_whole_once_another_agent_is_chosen`.

### The reported cases, confirmed here

- **R1:** confirmed in `team start` (`test_ways_by_configuration[pf-lead|team|claude+codex]`). By code, `team add-member` uses the same `launcher_argv`.
- **R2:** by code, `team.from_session` keeps only `--mode` and the VPN, and `add-member --llm` has no option for
  the bypass. See F3 for everything else the member loses.
- **R3:**
  - At a start: `--with` and `--helper` with `--llm` of every kind, Cairn with two workers, the presets
    showcase-second-opinion and cairn-local-llm with `--with`.
  - Live: companion, helper and `--restart`, each with `restart: null`, so the human gets no way out.
  - In the user's own run (`opencode --llm macbook --vpn tor1 --vpn-bypass-tcp …` with their project file):
    `test_e2e_the_users_running_start_takes_another_agent`.

## The same kinds elsewhere

- **K2, a check written for one kind of start applied to another:** F4 (paranoid's `--session` check on team
  members), F5 and F6 (mcp attach's texts for agents and teams), F9 (the project file's agent check on a team's
  lead).
- **K3, a start made on behalf of another lacks what that other has:** F1 and F2 (helpers), F3 (members of a
  team made of a running start).
- **K4, the way out does not fit or names the wrong origin:** F7, F10, and the "Restart with the team image"
  wording.
- **K5, what must be read is in a box too small for it:** F12, F15, F16.
- **K6, a promise not kept:** F8 (logins), F13 (the fix plan), F14 (helpers and a team offered, then refused).
- **New kind, noise:** F11 (notes about agents nobody adds).

## What works (the passing tests)

- `--with` and `--helper` for every pair, plain: each pair joins, with the team image that holds both. The lead
  itself and OpenCode beside OpenCode 2 are refused with the way out ("--helper, or a team member"). The five
  agents without a login are refused as helpers, with `--api-key` named as the way out.
- WireGuard and Tor with `--with` and `--helper`:
  - A helper borrows the lead's WireGuard tunnel.
  - A WireGuard team is refused with `--member-vpn`.
  - The user's configuration works through `team start ... -- --llm macbook --vpn tor1 --vpn-bypass-tcp …`.
  - A Tor team with a LAN server and no bypass is refused, naming the member and `--vpn-bypass-tcp` exactly.
- Teams with every kind of `--llm`. Claude Code on an OpenAI-compatible server without `/v1/messages` is refused
  rightly.
- Presets: sand-chess (claude and opencode), hermes-claude, showcase-second-opinion (also with codex as its own
  helper), cairn-pentest-board (Tor and WireGuard), cairn-local-llm.
- Running starts:
  - A helper joins at once, and a companion is offered with a restart.
  - In a team image, a companion joins at once.
  - A companion given at the start is removed only with a restart, which is offered.
  - Runs of an older sandbox-ai, Bubblewrap runs and runs with rule hooks offer the restart with their reason.
- A member added to a team made of a running start gets the lead's security mode.
- The app's dialogs fit when opened on the agent, in English and German. The Operator's restart offer for a
  missing image names the team image.

## What only a live check proves

`scripts/live_check.sh --only several-agents-live` runs `tests/test_live_gaps.py::test_live_several_agents`
(optional, Podman). It checks:

1. The helper's `/work/.env` under the lead's `--hide` (F1).
2. A companion added live runs in its own window and is listed.
3. A companion added with `agents add --restart` is in the session afterwards. This is the "restarted with it"
   that the fake could not prove.
4. A member added to a team made of the running start sees `/work/.env` hidden (F3).

It is written, but not run here: there is no Podman in this sandbox.
