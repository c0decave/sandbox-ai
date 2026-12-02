# Several agents, check 2 of 2: every start made on behalf of another (2026-11-28)

Branch `review/multi-agent-2` (from `i18n/all` = 0.2.39). Method: the code of every derived start read, each finding
proved by running the real code - the launcher's own functions in-process, the real `./sandbox-ai` with Podman and
tmux faked (`tests/live_fakes.py`), a running session with its real control server and shell relay (as
`tests/test_agents_live_e2e.py`), the app offscreen. Tests: `tests/test_derived_starts.py` (40: 10 pass, 30 xfail
strict) and `projects/sandbox-ai-app/tests/test_derived_starts_app.py` (7: 3 pass, 4 xfail strict). A finding's test
is `xfail(strict=True, reason="finding N")`; the reported cases another branch fixes are marked "reported K1/K2/K3".
"Read only" marks what was not run.

## The answer

Can one start with several agents, and add one to a running sandbox? With provider logins, yes - every way works.
With what the user had (a model server in the LAN, Tor, the bypass for that server), only `team start` works; every
way that adds an agent to a running sandbox is refused or gives the new agent less than the lead had. And with a
lead that was narrowed (read-only workspace, hidden files, a budget, rules), two ways give the new agent MORE than
the lead: a team made of the session, and a helper.

| Way | plain (logins) | `--llm` LAN server | `--llm` + Tor + `--vpn-bypass-tcp` | lead narrowed (`-W`, `--hide`, `--rules`, `--budget`) | lead behind WireGuard | project file of the lead's agent |
|---|---|---|---|---|---|---|
| `--with` at the start | works | refused wrongly (reported K1) | refused wrongly (K1) | works (same sandbox) | works (read only) | works |
| `--helper` at the start | works | refused wrongly (K1) | refused wrongly (K1) | **broken**: `--hide`, `--budget` dropped (3, 4); `-W`, mode, rules carried | works, the tunnel is lent (read only) | project rules only; its options dropped (read only) |
| `team start` | works | works | works | `--workspace-ro` refused wrongly (5); the rest carried | refused rightly (one key twice), way out named | members of other agents refused wrongly (reported K2) |
| `agents add` (live companion) | works | refused wrongly (K1) | refused wrongly (K1) | works | works (read only) | **broken** once the agent wrote or changed the file (9) |
| `agents add --restart` | works (read only) | refused wrongly (K1) | refused wrongly (K1) | works (saved options) | works (read only) | as a resume (9) |
| `agents add --helper` | works | refused wrongly (K1) | refused wrongly (K1) | **broken** (3, 4) | works (read only) | as `--helper` |
| `team from-session` + `add-member` | works | **broken**: member without `--llm` (reported K3, 2) | member refused (reported K3) | **broken**: member wider than its lead (1) | member refused, wrong way out (16); not possible from the app (13) | members of other agents refused (K2) |
| Cairn's workers (`--with`) | works | refused wrongly: the way out leads into K1 (8) | same (8) | works | works | works |

## The derived starts and where their options come from

| Derived start | Code | Options from | Carried | Dropped |
|---|---|---|---|---|
| companion at a start (`--with`) | agent_sandbox `companions`, `companion_view` | the start itself | everything of the run (same sandbox); its own telemetry, `--AGENT-enable` | the lead's `--model`, `--effort`, thinking, agent arguments, kit/plugin hooks (on purpose: the lead's) |
| companion live (`agents add`) | agents_live `companion_plan`, `with_arguments`; launcher `live_companion_*` | session.json options + the project file as it is NOW (`mcp.start_arguments`) + `--with AGENT` | the sandbox's; env: telemetry, `--dangerously-skip-permissions`, OpenCode's config; the provider hosts via `net allow` | its login (not copied in; said), read-only configurations (restart) |
| companion by restart | `agents_live.restart_with` -> `resume --restart --with` | saved options + `--with` | all saved options; what was released for the run: asked again (`again_at_resume`) | - |
| helper | agent_sandbox `add_helpers`; mcp `helper_command`, `server_network`, `server_vpn` | the lead's parsed options, a fixed list | `--mode`, `--workspace-ro`, `--rules`, the project's rules, `--telemetry`, `--no-auth`, `--dangerously-skip-permissions`, `--backend`, `--podman-url`, the start's VPN, `--api-key` for agents without a login | **`--hide`** (3), **`--budget`** (4), `--privacy-check`, `--ask`, `--canaries`, the project file's options (`--no-config`), `--mount`, further workspaces, `--allow-*`, `--vpn-bypass-tcp`, `--kit`, limits, `--image`, git logins, `--env` (most on purpose: "on the main workspace, its own provider") |
| team member (`team start`) | team `prepare`, `launcher_argv`, `member_launcher_options` | the options after `--`, verbatim, to every member; per member `--model/--llm/--mode/--vpn` | everything typed | nothing - but also what is one agent's: agent arguments (15), `--image`; `--with` of a member (6); `--workspace-ro` refused (5); the project file read for each member (reported K2) |
| team member (`from-session` + `add-member`) | team `from_session`, `add_member` | `["--mode", run's mode]` + the run's VPN + `--role/--model/--llm/--mode/--vpn` | mode, VPN | **everything else** of the lead (1, 2): `-W`, `--hide`, `--offline`, `--rules`, `--budget`, `--telemetry strict`, `--privacy-check`, `--no-config`, `--allow-host`, `--llm`, `--vpn-bypass-tcp`, `--dangerously-skip-permissions`, limits ... |
| team's board server | team `definition`; mcp `ensure_running` in each member's start | the team's definition | - (an offline server) | - |
| Cairn's workers | cairn.py, cairn_relay `harness_argv` | the start; a worker must be `--with` | the sandbox's | - (read only) |
| MCP servers' sandboxes, start-own instances | mcp `start_instance`, `server_network`, `server_vpn` | the server's definition + `--mcp-limits/-mount/-env` + the start's VPN | the start's VPN (Tor: Tor), rules (gateway) | - (read only) |
| browser / service added live | browser_live, service_live | `start_arguments(saved + project file now + option)` | the pod's network, VPN, proxy | finding 9 applies (read only for these two) |
| `mcp attach --live`, `kits attach`, `mcp change`, `mcp restart` for a start, bridge sides | mcp, kits_live, mcp_change, bridge `relay_config` | `start_arguments` | as the start | finding 9 applies; for a bridge it drops the run's rules for tainted runs (proved) |
| session copy/move to a host | sessions `transfer_plan` | saved options + the project file merged, `--no-config` there | as saved | the project's MCP servers and rules (named as problems) - read only |
| schedules | schedule.py | the schedule's own options (a normal start) | - | - (read only) |
| the app's Board start, Restart with…, web start | the app/web call the same CLI | - | - | the app's Add member… offers the mode only (13) |

## Derived start x option group (HELP_GROUPS)

C carried, P dropped on purpose, **O dropped by oversight**, N never to be carried, R refused, - not applicable.

| Group | live companion | helper | team start member | from-session member |
|---|---|---|---|---|
| Presets | C (expanded) | P (expanded options, a fixed list) | C | **O** |
| Security mode | C (checked against the run's) | C | C | C |
| Workspace and files: `-W` | C | C | **R (5)** | **O (1)** |
| `--hide` | C | **O (3)** | C | **O (1)** |
| `--mount`, further workspaces, `--copy` | C | P (main workspace only) | C | **O (2)** |
| `--no-config` / project file | read anew (**9**) | P (`--no-config`, project rules carried) | read per member (reported K2) | **O (1)**; read per member (K2) |
| Network (`--allow-*`, `--profile`, `--dns`) | C (+ provider hosts live) | P (own provider) | C | **O (2)** |
| `--offline` | R (rightly) | R (rightly) | C | **O (1)** |
| VPN and Tor: `--vpn` | C | C (lent / own) | C | C |
| `--vpn-bypass-tcp` | C | P today; needed once K1 is fixed | C | **O** (reported K3) |
| Proxy, approvals, privacy: `--rules` | C | C | C | **O (1)** |
| `--budget` | C (one run) | **O (4)** | C (each member its own budget) | **O (1)** |
| `--telemetry strict`, `--privacy-check` | C | C / **O** (privacy-check) | C | **O (1)** |
| Git | C | P | C | **O (2)** |
| Agent: `--model`, `--effort` | N (the lead's) | N | C to every member (`--member-model` overrides) | **O** |
| `--dangerously-skip-permissions` | C | C | C | **O (2)** |
| Agent arguments after `--` | N | N | **carried to every member (15)** | N (prompt only) |
| Model server (`--llm`) | R (reported K1) | R (K1) | C | **O** (reported K3) |
| Login and secrets (`--api-key`, `--env`) | C (the sandbox's) | only keys for agents without a login; secrets N | C | **O** |
| MCP servers and helpers | C | P | C (+ board); `--with` a member: R (6) | board only |
| Kits | C | P (default kit) - read only | C | **O** |
| Sessions and terminal | - | own state dir | the team's names | the team's names |
| Display, browser, Cairn, ARTEX | C | P | C (each member its own) | **O** |
| Hardware and limits | C | P (defaults) | C | **O (2)** |
| Engine (`--backend`, `--podman-url`, `--image`) | C | C, C, P | C (`--image` of one agent to all: 15) | **O** |
| Toolchains | C | P | C | **O** |

The checks a plain start runs, for the derived starts: the administrator's policy, the modes, the VPN/Tor checks, the
LLM checks, the login checks and the image checks all run, since every derived start except the live companion is a
whole launcher start of its own. Two of them do not fit (K2): the project file's agent check for a member (reported),
and the project file's trust check for a live add (9). Three run too late: a member's own launcher checks only when
it starts, after the members before it (7); a helper's own launcher checks only when the helper starts
(`agents add --helper --dry-run` runs `live_arguments` alone - read only); a team's dry run keeps only the last line
of a refusal (14).

## Findings

Severity: high (a guarantee the human chose does not hold, or the user's case cannot work), medium (the way does not
work, or the human is misled), low (words, edge cases).

### 1. A team member made from a session is wider than its lead - K3 / new K7 (a derived start wider than its parent), high
`team from-session START` writes the team's options as `["--mode", MODE]` and its VPN (team.py `from_session`);
`add-member` starts each member with only those. A lead started with `--workspace-ro`, `--hide .env`, `--offline`,
`--rules FILE`, `--budget 5`, `--telemetry strict`, `--privacy-check always` or `--no-config` gets members on the SAME
workspace without any of them: they write where the lead may not, read what `--hide` keeps from it, reach the
network the lead is cut off from, spend without its budget, apply the project file its human skipped.
Proved: `test_a_member_of_a_team_made_of_a_session_keeps_what_narrows_its_lead[*]`, `..._keeps_its_leads_rules`
(the member's real launcher command line, captured). Should: carry every narrowing option of the run
(run.json `start_options`), and say what is not carried. Sure: certain (code and test). Live: `derived-starts-live`
(new, optional, Podman) proves it in real sandboxes; it fails until fixed.
Note for the reported K2's fix: if members are given `--no-config` to get past the agent check, the project file's
narrowing parts (mode, rules, `--hide` in its options) must be carried, or the fix widens them too.

### 2. A team member made from a session lacks what its lead works with - K3, medium
The same cause: `--allow-host`, `--mount`, `--dangerously-skip-permissions`, limits, `--llm`, `--vpn-bypass-tcp` (the
reported K3) are not the member's; `team add-member` has no way to give them (only `--role --model --llm --mode
--vpn`). Proved: `test_a_member_of_a_team_made_of_a_session_gets_what_its_lead_works_with[*]`.

### 3. A helper sees what its lead's `--hide` hides - K3 / K7, high
`helper_command` (mcp.py) passes `--no-config`, `--mode`, `--workspace-ro`, `--rules`, `--telemetry`, but not
`--hide` (nor the project file's options). The helper works on the same `/work`; the lead reads its answers, so the
lead can have the helper read `.env`. Proved: `test_a_helper_does_not_see_what_its_lead_hides` (the helper's command
line from the start's own functions). Should: pass the lead's `--hide` globs. Live: a helper's sandbox reading the
file - not written (a helper's sandbox is reached through its MCP tool only).

### 4. A helper spends outside its lead's budget - K3, medium
`--budget` is not passed (`test_a_helper_spends_within_its_leads_budget`). The helper's requests are its own run's,
uncapped.

### 5. A team cannot have a read-only workspace - K1 / K4, medium
`team start NAME --agents claude,codex -- --workspace-ro` -> `sandbox-ai team: the team chooses these itself:
--workspace-ro`. The team never chooses it (`launcher_argv` passes no `-W`). Proved:
`test_a_team_can_work_on_a_read_only_workspace`. Should: carry it to every member (the board needs no write).

### 6. `--with` of a member in the team's options - K2 / K4, low
`team start w1 --agents claude,codex --dry-run -- --with codex` -> `w1-claude would start (leads)`, then
`w1-codex: --with codex: that is the agent of this start`. Should: refused before any member, in the team's words
("--with codex is a member of this team"). `test_a_member_named_in_the_teams_with_is_refused_before_any_member_starts`.

### 7. team start checks no member before the first one starts - K6, medium
`team.start` runs `prepare` (team-level checks), then starts the members one after the other; a refusal only a later
member's launcher says (6, the reported K2, a policy or mode refusal for one agent) leaves the members before it
running ("the members that started keep running; stop them with: sandbox-ai team stop"). The dry run of each member
exists (`dry_run_members`) but is not run first. Proved with the launcher's real dry run per member:
`test_team_start_checks_every_member_before_the_first_starts` (w2-claude counted as started).

### 8. Cairn's way out for a worker leads into the next wall - K4, medium (follows the reported K1)
`opencode --llm macbook --cairn --cairn-workers codex` -> `--cairn-workers codex: no agent of this session (the lead
opencode); add --with codex, ...`; adding it -> `--with: each agent reaches its own provider, which --llm keeps out of
this run`. `test_cairns_way_out_for_a_worker_leads_somewhere` turns green with the K1 fix.

### 9. A project file the agent writes blocks every live add - and drops a bridge's rules - K2 / K4 / K7, high
Every live addition re-reads the project file as a new start would (`mcp.start_arguments`: `agents add`, `agents add
--helper`, `team from-session`, `mcp attach --live`, `browser start`, `service add`, `kits attach`, `mcp change`, a
bridge side's `relay_config`). A lead started without a project file whose agent then writes `.sandbox-ai.json` into
`/work` (= its start folder) makes all of them refuse: `Project configuration …/.sandbox-ai.json is not trusted.
Review it, then run: sandbox-ai wizard trust … (or start with --no-config)` - the running sandbox never had that file,
whose start failed is not said, and `--no-config` is no option of these commands (nor of a resume: REBIRTH_FIXED).
Worse, `bridge.relay_config` catches the refusal and goes on WITHOUT the run's rules for tainted runs ("the bridge's
own taint marking holds"): the agent switched its own run's rules off on the bridge by writing a file. Proved:
`test_a_project_file_the_agent_wrote_meanwhile_does_not_block_agents_add`, `..._names_a_way_out_agents_add_does_not_have`,
`test_a_project_file_the_agent_wrote_does_not_take_its_runs_rules_off_a_bridge`. Should: check a live addition
against what the run was started with (run.json `start_options` and `rules_sources`, the file's hash at the start),
never against a file that appeared or changed since; a changed file is said as "changed since START started (its
agent may have written it)".

### 10. Why a companion's hosts were not opened is lost - K4, medium
`agents add web codex --json` when `net allow` refuses (here its supervisor's socket is gone): `"error": "the hosts of
its provider (api.openai.com, chatgpt.com, auth.openai.com) were not opened: exit status 1"`; the reason
(`…control.sock is not there - it is still starting … or has ended`) went to standard error only, which the app does
not show. `agents_live.allow_hosts` hands `net.main` an OUT that its errors never reach.
`test_why_a_companions_hosts_were_not_opened_is_in_its_answer`.

### 11. The lead's words, and a launcher's output, in Qt's small details box - K5, medium (the reported K5)
`widgets._box` picks a MessageDialog only when the TEXT is long; long DETAILS of a short text go into QMessageBox's
details box (a few lines, not resizable): Make it a team… (the lead's prompt, 420 characters, the human must copy it),
images_page (six places), board_view, hosts_page, host_trust (up to 3000 characters of the launcher's output).
`test_the_leads_words_after_make_it_a_team_get_room`, `test_long_details_of_a_short_message_get_room`.

### 12. Qt's own message statics never get room - K5, medium
`QMessageBox.information/warning/critical` (made non-blocking in `widgets.nonblocking_dialogs`) always build a
QMessageBox: ui.py's Sessions message with a refusal (`shown_as_text(why)`), main.py's start error, the VPN page's
error, "Not started" with a whole command line. `test_qts_own_message_statics_give_a_long_text_room`.

### 13. The app's Add member… offers the mode only - K3, medium
`team add-member` takes `--model --llm --vpn` and `backend.team_add_member` passes them; `MemberDialog` asks for
agent, role and mode. A member that needs a model server, or another VPN than a WireGuard lead's (16), cannot be added
from the app at all. `test_add_member_offers_what_team_add_member_takes`.

### 14. A member's refusal is cut to its last line - K4, medium
`team.dry_run_members` keeps `lines[-1]` of the member's standard error. `team start m1 --agents opencode,codex
--dry-run -- --no-config --mcp nope --mcp-limits nope2=memory=1g` -> only `m1-opencode: - --mcp-limits NAME:memory=…,
not 'nope2=memory=1g'`: the heading ("2 problems with the MCP servers …") and the first problem are lost. The app's
and the web's team checks ask this dry run (`--json`). `test_a_members_refusal_is_said_whole`.

### 15. One agent's arguments reach every member - K2, medium
`team start a1 --agents opencode,codex -- --no-config -- --print-logs`: Codex is started with `-- --print-logs --
PROMPT`; the dry run says "would start" for both. The same for `--image` (one agent's image for all). Should: refuse
agent arguments (and an agent's `--image`) in a team's options, or take them per member.
`test_one_agents_arguments_are_not_given_to_another_member`.

### 16. A member refused the lead's WireGuard profile is told the wrong way out - K4, medium
A team made of a session behind WireGuard: each member gets the lead's profile, held by the lead -> `VPN profile wg
(wireguard) is in use by the session web; a WireGuard key works in one sandbox at a time … (give each sandbox a
profile of its own (… sandbox-ai vpn add NAME2 --mullvad), or use Tor …)`. Not said: that it is the lead's profile
the team took over, and that `team add-member … --vpn OTHER` is the way (or none, from the app: 13).
`test_a_member_refused_the_leads_wireguard_is_told_the_way_that_fits`.

### 17. agents add speaks of MCP servers - K4, low
`agents add` and `team from-session` reach the start through `mcp.live_target`, whose words are attach's: an older
run -> `web was started by a version of sandbox-ai that cannot take an MCP server while it runs: restart it with the
server (sandbox-ai mcp attach NAME web --restart)`; a stopped one -> `web does not run (stopped): --live is for a
running sandbox; without it the server is attached for its next start`. `test_agents_add_on_a_start_that_cannot_take_it_speaks_of_agents[*]`.

## K4: the worst twenty texts on these paths, with a better wording

| # | Where | Now | Better |
|---|---|---|---|
| 1 | check_companions | `--with: each agent reaches its own provider, which --llm keeps out of this run` (reported) | `Codex beside OpenCode on macbook: Codex would reach its own provider (OpenAI), which this start keeps out (--llm). Give it macbook too, or its own provider?` (a question) |
| 2 | add_helpers | `--helper: a helper reaches its own provider, which --llm keeps out of this run` (reported) | as 1, for the helper |
| 3 | load_project_config (member) | `PATH is for opencode: start it with sandbox-ai opencode, or start codex with --no-config` (reported) | `team t: the project file PATH is OpenCode's (the lead's); member codex starts without it, with its mode and rules` |
| 4 | check_llm Tor (member) | `--llm macbook: … lies in your local network … Reach exactly this server past Tor with --vpn-bypass-tcp …` (reported) | `member codex of t: the lead reaches macbook past Tor with --vpn-bypass-tcp 192.168.1.20:1234; the member gets it too?` |
| 5 | start_arguments (9) | `Project configuration P is not trusted. Review it, then run: sandbox-ai wizard trust P (or start with --no-config)` | `web: P appeared (or changed) after web started - its agent may have written it. Nothing was added; web runs on. Review and trust it, or remove it` |
| 6 | allow_hosts (10) | `the hosts of its provider (…) were not opened: exit status 1` | `… were not opened: <net allow's own words>` |
| 7 | dry_run_members (14) | the last line only | the member's whole refusal (its heading and every problem) |
| 8 | TEAM_CHOSEN (5) | `the team chooses these itself: --workspace-ro` | carry it; for the others: `--session x: each member's name is the team's (t-AGENT)` |
| 9 | check_companions in a member (6) | `t-codex: --with codex: that is the agent of this start` | `team t: --with codex in the team's options, and codex is a member: leave it out` |
| 10 | cairn (8) | `add --with codex` (which --llm refuses next) | name both walls at once, or ask (1) |
| 11 | check_new_vpn (16) | the profile's generic fixes | `the lead's VPN wg is WireGuard and in use by it: give codex its own: team add-member t codex --vpn PROFILE` |
| 12 | live_target (17) | `… cannot take an MCP server while it runs: restart it with the server (sandbox-ai mcp attach NAME web --restart)` | `web's sandbox-ai is too old to take an agent while it runs: sandbox-ai agents add web codex --restart` |
| 13 | live_target (17) | `--live is for a running sandbox; without it the server is attached for its next start` | `web is stopped: it gets codex with sandbox-ai resume web --with codex` |
| 14 | live_target | `… a run without a kept start … start anew with --mcp NAME` (for agents add) | `… start anew with --with codex` |
| 15 | live_target | `runs on another machine (--podman-url) … restart it with the server (--restart)` (for agents add) | `… add codex with a restart: sandbox-ai agents add web codex --restart` |
| 16 | add_member | `web-qwen did not start (1): <1500 characters of its stderr>` | the member's refusal (as 7), then `the team is as it was` first |
| 17 | from_session (app made()) | "Add members afterwards (Agents › Add member…)" with no word of what members get | name what the members get of the lead (mode, VPN) and what not |
| 18 | live_companion_refusal | `rules hold for the agent's own tools in this run: … which only a start mounts` | good: it names the restart; add the cost ("its conversation continues, its processes end") |
| 19 | check_companions OpenCode 2 | `one of them per sandbox; give the other a sandbox of its own (--helper, or a team member)` | good (cannot work); with --llm both suggestions are refused today (K1) |
| 20 | team start `--json` refusals | `--json goes with --dry-run` | fine |

## K1 across the launcher (read only unless said)

| Refusal | Guarantee it protects | A question would say | Verdict |
|---|---|---|---|
| `--with`/`--helper` + `--llm` (reported) | none of security: which provider the new agent reaches | "codex on the run's model server, or its own provider (opens api.openai.com …)?" | ask |
| `--with`/`--helper` + `--offline` | no network at all | - | stays |
| team `--workspace-ro` (5, proved) | none | - | carry it |
| `--device` hidraw/input/uhid (DEVICE_REFUSED) | no keystroke reading or faking, no security key in the sandbox | "the agent can read every key of DEVICE and type as you; a security key can sign as you" | ask for input/hidraw (as mounts are warned); stays for mem/kmem/port/kcore (the host itself) |
| `--nested-containers` behind Tor | Tor's anonymity against a kernel bug (the text says the kill switch holds) | "more of the kernel is reachable; one kernel bug shows your address" | ask |
| `--allow-domain` on a shared suffix | no server anyone rents | - | already decided by an option (`--allow-shared-wildcard`): the pattern to follow |
| OpenVPN in several members | the account's first connection | - | already `--allow-shared-openvpn` |
| WireGuard twice, OpenCode + OpenCode 2 in one sandbox | cannot work | - | stay |
| the administrator's policy, the security modes' widening, `CONFIG_FORBIDDEN` and `--llm-traffic all` in a project file | the administrator's and the human's own limits; the trust boundary of a file in the workspace | - | stay (they name the laxer mode or the file) |
| a helper without a login and without `--api-key` | cannot work | - | stays |
| `live_target`: paused | none | "web is paused: resume it and add codex?" | ask |
| `--cairn-workers X` without `--with X` | none | "add codex to the sandbox (--with codex) as Cairn's worker?" | ask |

## K5/K6 in the app

- Long details in a short message: 11; Qt's statics: 12 (proved). Every `inform/warn/confirm` with a long text gets a
  MessageDialog (selectable, copyable) - `test_a_long_message_gets_a_message_dialog`.
- Promises: the preparation's ("the start goes on in a tab of its own", fixed in 0.2.37/0.2.39) and the login's in
  prerequisites.py ("the start goes on when it ends with a login": `ended` -> `again(promised=True)`) keep them (read
  only). Not kept: "Make it a team … Add members afterwards" for a WireGuard lead (16 + 13: no member can be added from
  the app); team start's "would start" for a member that cannot (15); `agents add --dry-run`'s "every check" for a
  helper (its own launcher's checks are not run - read only).

## What only a live check proves

- 1: `derived-starts-live` (new, optional, Podman; `scripts/live_check.sh --only derived-starts-live`): the member's
  `/work` read-only and `SECRET.txt` empty in a real sandbox. Fails until 1 is fixed.
- 3: a helper reading a hidden file (needs a helper's sandbox reached through its MCP tool) - not written.
- 9: a bridge side without the run's rules for tainted runs, a tainted run's tool call then not asked - not written
  (the code path is proved in-process).
- The companion and team paths themselves: `companion-live`, `team-live` (existing).

## Tests

- `tests/test_derived_starts.py`: 10 passed, 30 xfailed (Python 3.13 and 3.9).
- `projects/sandbox-ai-app/tests/test_derived_starts_app.py`: 3 passed, 4 xfailed.
- `tests/test_live_gaps_script.py`: 50 passed (the new optional check); `tests/test_live_gaps.py -k held_as_its_lead`:
  skipped without `--agent-live`.
