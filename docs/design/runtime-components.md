# Adding to a running sandbox: every start option

Status 2026-11-27 (feature/runtime-components). The user's request: "a browser could not be started in the Operator
because the sandbox was started without --browser - can components be added at run time?" and the decision of the
same day: **everything that is neither security-critical nor problem-prone is allowed while the sandbox runs; the rest
keeps a restart, offered in one click ("Restart with it": `sandbox-ai resume START --restart OPTION`, the start's state
kept, its new start checked before the old one is stopped).**

Every start option of the parser's groups (`agent_sandbox.HELP_GROUPS`) that adds a component or opens something is
rated twice:

- **Security**: would adding it while the agent runs weaken a guarantee a start with it keeps? (Traffic that left
  before a VPN came up; a boundary set before the agent's first process.)
- **Problems**: would the result differ from a start with it, or break work that runs? (The agent's environment is
  fixed at its start; a mount namespace that cannot grow; another image.)

Verdict: **live** (a command gives exactly what the start gives), **live, limit** (a command, with one stated
difference), **restart** (only a new start gives it; why), **n/a** (decided at a start only: nothing to add later).
"Built" says what exists; "rated" what the code was read for but no command is built yet.

| Option | While it runs today | Security | Problems | Verdict |
|---|---|---|---|---|
| `--browser`, `--browser-control`, `--browser-profile`, `--browser-tor-security` | **`sandbox-ai browser start START [KIND] [--control C] [--profile P] [--tor-security L] [--keep]`**, `browser stop`, `browser size`, `browser open START URL|PATH` (a file of the start's workspace, mounted read-only into the browser, or an http(s) address, in its browser; built; Tor Browser too: every Tor start has its SocksPort ready, guarded) | none: the same container in the same pod, on the agent's network (firewall, proxy with the run's CA, approvals, kill switch, VPN/Tor checked before its start); the policy and both security modes (the start's, the run's now) checked | the agent's environment does not name it (it was started without): with agent control its intro is rewritten, else the human tells it; the DevTools port refused when a program of the agent listens on it already | **live, limit** |
| `--service NAME[:...]` | **`sandbox-ai service add START SPEC [--keep]`**, `service remove START NAME` (built, this branch; the app: Sessions › Add… › Add a service…, the Operator's Services; the web: the running start's card) | the same as the browser's (a container of the pod behind the run's VPN; the start's checks: not with Bubblewrap, Tor, another Podman; its port refused when a program of the agent listens on it) | the agent's `$SANDBOX_AI_SERVICES` is fixed at its start; the intro names it; `localhost:PORT` and `NAME:PORT` (its name in the sandbox's hosts file, changed in place) reach it at once | **live, limit** |
| `--cairn` and its options | none | none beyond the browser's | its workers are the session's agents, given their Cairn configuration at their start: a running agent is no worker until it restarts | **restart** for the workers; the board alone would be live (rated) |
| `--artex`, `--artex-data`, `--artex-port` | none: `sandbox-ai resume START --restart --artex` | its own agents and scanners beside the sandbox's (refused in high/paranoid as at a start) | its console is forwarded by a thread of the start's launcher (`artex.forward`: this computer's 127.0.0.1:PORT, each connection a `podman exec` into ARTEX's container) - on the host, not in the sandbox, so the supervisor (which the browser's display relay runs beside) cannot hold it; a later command ends before the run does | **restart** (decided 2026-11-27, see "ARTEX" below) |
| `--mcp NAME` | `mcp attach NAME START --live` | as at a start (the relay, its rules, the taint) | per harness: some read their MCP list only at their start (`mcp.LIVE_AGENTS`) | **live, limit** (built) |
| `--mcp-limits`, `--mcp-mount` | `mcp attach --live` (a new server: the start's own instance); **`sandbox-ai mcp change NAME START [--limits ...] [--mount ...] [--keep]`** for an attached one (built, this branch; the Board's MCP part: "Apply this board's limits to RUN now") | the start's checks (policy, both modes, the definition's targets and modes) | only this start's instance restarts: the relay is switched to the new one (control op `mcp-switch`), a call open on the old one ends with an error that says so; the agent's MCP client connects again (per harness: Claude Code's `/mcp`); a shared instance is never stopped under other starts | **live, limit** (built) |
| `--mcp-env` | taken into account by `mcp attach --live` (the start's own instance) | a variable may be a secret's | as `--mcp-limits` | **live, limit** for a new server (built); a change of an attached one: rated (the same switch would do; not built - values of secrets) |
| `--mcp-service` | none (`mcp attach --live` refuses a linked server) | none | the link is made when the run starts (its instance goes with it) | **restart** (built refusal) |
| `--helper AGENT` | `mcp attach --helper AGENT START --live` | as at a start | as `--mcp` | **live** (built) |
| `--ssh-key NAME` | `ssh-keys attach START NAME` (`mcp attach --live` of the key's own server: the container with the key and the key's rules, its secret read at that moment) | as at a start (the key's rules, the gateway, the security mode paranoid refuses it) | as `--mcp`; the key never enters the sandbox | **live** (built; a key of mode agent: a new start, its socket is a mount) |
| `--with AGENT` | `agents add START AGENT` | the same sandbox, compared with the lead's confinement | only where the image holds the agent and no read-only configuration of its own is needed; else `--restart` | **live, limit** (built) |
| `--kit`, `--kit-dir`, `--no-plugins` (a plugin) | `kits attach`, `plugins attach` | as at a start (the hidden-text checker) | what the agent loads only at its start: said (`reload`) | **live, limit** (built) |
| `--no-default-kit`, `--no-memory` | none | - | they take away what the agent read at its start | **restart** |
| `--toolchain NAME`, `--toolchain-offline` | `toolchain attach START NAME [--offline]` | as at a start (signed, read-only) | a shell opened before reads `/opt/toolchains/env.sh` | **live, limit** (built) |
| `--workspace DIR`, `--workspace-ro` | `workspace add START DIR [--ro] [--name N]` | every check of `--workspace` | none | **live** (built) |
| `--mount SRC:DEST[:MODE]` | `workspace add` (at `/workspaces/NAME` only) | the checks of a mount | a free DEST would need the agent's mount namespace to take a mount at any path: `workspace add` mounts below `/workspaces` only | **live, limit** (rated: at another place than DEST; not built) |
| `--hide GLOB` | applied to directories `workspace add` adds | a hidden file the agent read already stays read | the start's workspaces are mounted already | **restart** for the start's workspaces |
| `--copy` | none | - | a copy at the start; later: `sandbox-ai session files` | **restart** |
| `--state-dir`, `--config`, `--no-config` | none | - | the HOME and the project file are the start | **n/a** |
| `--no-checkpoint`, `--checkpoint-every`, `--checkpoint-mounts` | `sandbox-ai checkpoint` (host side) | - | - | **live** (built, host side) |
| `--allow-host`, `--allow-domain`, `--allow`, `--allow-tcp`, `--allow-udp`, `--allow-SET`, `--allow-host-port`, `--dns`, `--nameserver`, `--egress-all-allow`, `--allow-shared-wildcard` | `net allow` (and the approvals) | the policy and the mode, as at a start | none | **live** (built) |
| `--offline` | `net cut START all` (the kill switch: takes away) | taking away is never a widening | - | **live** (built) |
| `--profile egress-all` | none | widens everything at once | - | **restart, security** |
| `--subnet`, `--subnet6`, `--network`, `--ip`, `--ip6` | none | - | the pod's network is made before the agent | **restart, technical** |
| `--vpn`, `--vpn-check` | none | connections made before the tunnel were outside it; the kill switch is set before the agent's first process | - | **restart, security** |
| `--vpn-bypass-host-ports`, `--vpn-bypass-tcp` | none | a way past the tunnel | - | **restart, security** |
| `--rules` | `rules reload START` | as at a start (the policy's and the mode's stay) | - | **live** (built) |
| `--ask`, `--ask-timeout`, `--allow-http`, `--privacy-check`, `--privacy-rules`, `--allow-send`, `--telemetry` | none | the proxy's and the agents' settings are made at the start | - | **restart** |
| `--no-inspect HOST`, `--no-proxy` | none | take a host (or everything) out of the proxy's rules, log and privacy check | - | **restart, security** |
| `--canaries`, `--no-canaries` | none | decoys placed before the agent looks are the point | - | **restart** |
| `--allow-package`, `--no-package-guard` | `packages allow` (the project's list) | as at a start | - | **live** (built) for `--allow-package` |
| `--budget` | `spend raise` | - | - | **live** (built) |
| `--identity`, `--git-identity` | none | - | commits before and after carry different names; its Git logins go live already | **restart, technical** |
| `--git-token-env`, `--git-token-file`, `--git-token-secret`, `--git-logins`, `--token-proxy` | `git-logins give START URL ...` | as at a start (no token in the sandbox) | - | **live** (built) |
| `--api-key HOST=NAME` | `secrets give START NAME --api-key HOST` | as at a start | - | **live** (built) |
| `--secret-env` | **`sandbox-ai secrets give START SECRET --env [--as VARIABLE] [--keep]`**, `secrets revoke START VARIABLE` (built, feature/runtime-components-4; the app: Credentials › Give to a running sandbox… › As a variable, the Board's Agent part) | the start's checks (the name, the sandbox's own variables, one the run has, the policy, both modes, the store); the value reaches every redaction list and the secret guard before the shells' file (see below) | the agent's environment is fixed at its start: new shells read it (`bash -c` through BASH_ENV, login shells through profile.d: `/opt/toolchains/env.sh`); a shell opened before: `. /opt/toolchains/env.sh` | **live, limit** (built) |
| `--env` | none | - | the agent's environment is fixed at its start; the value is the host's variable at the start | **restart** (rated: `--secret-env` is the live way) |
| `--publish` | `publish-logins give` says why not (with the exact `resume --restart --publish KIND`); the app's Credentials › Publish logins › Give to a running sandbox… asks the one restart question | each upload is asked | the proxy reads its publish logins and their upload questions only from its start's proxy.json | **restart** (re-rated 2026-11-27, see "--publish" below) |
| `--copy-auth`, `--no-auth`, `--auth-file`, `--auth-from-session`, `--import-codex-auth` | `login` (into the login store) | - | the agent read its login at its start | **restart** |
| `--model`, `--effort`, `--show-thinking`, `--dangerously-skip-permissions`, `--local-config`, `--AGENT-enable` | `kits restart-agent` restarts the agent inside the sandbox | - | the agent's own command line | **restart** (of the agent, in place) |
| `--intro`, `--no-intro` | the intro is rewritten by every live command | - | - | **n/a** |
| `--llm`, `--use-case`, `--llm-*` | none | - | each harness reads its model server at its start | **restart** (rated per harness: none takes another server while it runs) |
| `--gui`, `--gui-screen`, `--gui-vnc` | none | - | the agent's display (`DISPLAY`) is fixed at its start; a display started later reaches only new commands | **restart** (rated: live only for new shells; not offered as the same thing) |
| `--gui-wayland` | none | the host's compositor socket | - | **restart, security** |
| `--audio` | none | - | another image | **restart, technical** |
| `--device`, `--gpu dri` | `devices add START PATH` | as at a start (the device rules) | - | **live** (built) |
| `--gpu nvidia`, `--gpu rocm` | none | - | driver libraries and hooks at the container's creation | **restart, technical** |
| `--memory`, `--swap`, `--cpus`, `--pids` | `limits START --memory ...` (`--swap`: 0.2.91) | - | - | **live** (built) |
| `--tmp-size` | none: `sandbox-ai resume START --restart --tmp-size SIZE` | - | a remount of the tmpfs in every mount namespace the agent sees; not certain by construction (see "--tmp-size" below) | **restart** (decided 2026-11-27) |
| `--backend`, `--image`, `--image-variant`, `--binary`, `--runtime`, `--podman-url` | none | - | another sandbox | **restart, technical** |
| `--nested-containers` | none | user namespaces and a seccomp filter set before the agent | - | **restart, security** |
| `--mode` | `sandbox-ai mode START MODE` (stricter at once; what needs a restart said) | a laxer mode within the floor | - | **live** (built) |
| `--preset` | none | - | a bundle of options: each as its own row | **restart** |
| `--name` | `sandbox-ai rename` | - | - | **live** (built) |
| `--session`, `--tmux`, `--keep`, `--log-dir`, `--log-debug` | none | - | how the start runs | **n/a** |

## Rated and kept a restart (2026-11-27)

**`--tmp-size`.** Live would need: (1) the supervisor to remount the sandbox's `/tmp` larger (`mount -o
remount,size=`) - it has CAP_SYS_ADMIN in the container's user namespace, which owns the container's mount
namespace; (2) every mount namespace the agent sees to show that same tmpfs: Podman's `--tmpfs /tmp` in the agent's
container, and Firejail's namespace inside it, which keeps `/tmp` only while no profile option gives it a `/tmp` of
its own (`--private-tmp`, a whitelist below `/tmp`) - a size is a property of the tmpfs's superblock, so one remount
reaches every bind of it, but a namespace with its own tmpfs keeps its own size; (3) the new size counted against the
memory limit as a start counts it (the start subtracts `/tmp` from what the agent may use: a larger one would have to
lower that, or raise `--memory` with it, while pages are in use); (4) never smaller than what is used. (2) depends
on Firejail's options of the agent's harness and (3) changes a limit the human set: neither can be proven here
without a real sandbox, so it stays a restart, named exactly by the one restart path below. What would make it live:
the supervisor finding the tmpfs of `/tmp` in its own and in Firejail's namespace (`/proc/PID/mountinfo` of the
agent's process: one superblock), refusing a run where they differ, and `sandbox-ai limits` raising `--memory` by the
difference in the same request.

**ARTEX.** Its container could be started later as a service is (`services.start_member`), but its console is
reached through a forwarder on the host (`artex.forward`: 127.0.0.1:PORT of this computer, each connection a
`podman exec` into the container), a thread of the start's launcher that lives as long as the run. The browser's
display relay is a socket in the run's directory the launcher's end removes; ARTEX's forwarder would need a process
of its own on the host that ends with the run (a detached `sandbox-ai artex forward RUN`, recorded in run.json so the
run's end and `liveness.discard` stop it), its password written as `console.json` is today, and the security mode's
refusal (high, paranoid) checked by the supervisor as for `--browser`. Until then: the restart. `--cairn` stays a
restart: its workers are the session's agents, given their setup at their start.

## The one restart path

Everything that stays a restart - the display and GUI, sound, GPU nvidia/rocm, VPN, Cairn, ARTEX, `--tmp-size`,
nested containers, identity, image changes, and the security-critical options (`--vpn`, `--no-inspect`, `--profile
egress-all`, ...) - goes the same way: `sandbox-ai resume START --restart OPTION...`. resume takes every launcher
option after the name (tests/test_starts.py: each option a refusal names reaches the new start), checks the new start
first (a start that would fail leaves the session running), then stops and starts it with the option kept in its
options; the HOME and the agent's conversation are kept. A live command's refusal names exactly this command
(`--json`: `"code": "restart", "restart": [...]`). The app asks one question for it, wherever it refuses a component
for a running session (restart_question.py): "NAME needs a restart for X: restart it now with X? Its state is kept;
the agent continues." - with sandbox-ai's reason below it, and the restart run in a terminal tab on yes. Built for the
browser, services and `mcp change`; security-critical options get the same question, never a live shortcut.

Since feature/runtime-components-4 the question is everywhere a running session can get something only with a
restart: the Board's parts that wait for one (one question for all of them), the Sessions page's Add… › Restart with…
(its right click, a terminal tab's menu, the Operator's Resources: a display, sound, a GPU, a VPN or Tor profile,
Cairn, ARTEX, a larger /tmp, nested containers, an identity, publish logins), and the Credentials page's Give to a
running sandbox… of a publish login, an identity and a VPN profile (which session, then the question). Each names why
in one clause: `restart_question.WHY` in the app, `session_parts.RESTART` in sandbox-ai - the same words (a test
compares them).

## The Board and a running start (built, feature/runtime-components-4)

`sandbox-ai session parts NAME [--json]` (session_parts.py) says what a running start's sandbox has now, each part as
the start option it is: its start's options (run.json `start_options`, recorded at the start - the command line with
the project file's, `--env`/`--mcp-env` without a value; an older run: its session's saved options, said in "notes"),
corrected by what the run's own records say it has now (`mcp_servers`, `browser`, `services`, the toolchains', the
workspaces' and the devices' registries: what was taken out again is not listed), and what was given while it runs
(keep.py's items: net allow and the approvals, devices add, workspace add, mcp attach, agents add, browser start,
service add, kits attach, toolchain attach, limits). Beside them each option's verdict of this inventory
(`session_parts.LIVE`, `RESTART`: the command, or why only a restart).

The app's Board (board_live_parts.py, live_parts.py) reads it for the start that runs the board's project (on the
board's host) and shows, per value of a part: **in the sandbox now**, **only in the options** (Add now: the Sessions
page's own call and question - `workspace add`, `toolchain attach`, `devices add`, `mcp attach --live`, `service add`,
`browser start`, `net allow`; the agents through `agents add`; a kit through `kits attach`; an API key and a Git login
through the Credentials page's `secrets give` / `git-logins give`), or **waits for a restart** (with why); one button
asks the one restart question for every value that waits. What the sandbox got while it runs and no part holds:
Remove now (`workspace remove`, `toolchain detach`, `devices remove`, `mcp detach --live`, `service remove`, `kits
detach`, `agents remove`, `net revoke`). The Limits and MCP parts keep their own "Apply ... now". Nothing changes the
board. Not built: Remove now of the browser (`sandbox-ai browser stop` on a terminal).

## A secret as a variable while it runs (built, feature/runtime-components-4)

`sandbox-ai secrets give START SECRET --env [--as VARIABLE] [--keep]` (secret_env_live.py) gives the secret's real
value as `--secret-env VARIABLE=SECRET` does at a start. The value's path, each step before the next, none of them a
command line, an output or a log line:

1. the secret store, read in the command's process by the start's own `secret_environment` (launcher.log's redaction
   list takes it at once);
2. the run's control socket (the host's only) to its supervisor, control op `secret-env` (policy and mode checked
   again there): `runtime.LIVE_SECRETS` adds it to every redaction list the supervisor fills from a start's
   `--env`/`--secret-env` - the process log, Attribution (connections, canaries), the MCP relays and gateways, the
   hooks' server; a list made later takes it too;
3. the proxy's secret guard (control op `secret-values`, the whole list with the Git logins given into the sandbox),
   for `secret_guard.env_hosts(VARIABLE)`; the proxy's logs never hold it (`logged_secrets`). A run whose guard cannot
   be told gets nothing;
4. the run's directory (`secret-env.json`, 0600, hidden from the agent): `revoke`, `secrets list --run`, and the
   activity log, whose Redactor reads it before each batch it writes (after reading the batch: a value the agent could
   have had in it is known by then);
5. the session directory, beside `config.json` where a start puts `--secret-env`: `secret-env.sh` (0600; sourced by
   `/opt/toolchains/env.sh`, which every start writes with that line) and `secret-env-names.json` (the names alone:
   `sandbox-ai untrusted` leaves them out of its environment; Landlock keeps it out of `/sandbox`).

`revoke` rewrites `secret-env.sh` without it (new shells go without it); the redaction lists and the guard keep the
value until the run ends. History, activity, report (run.json `components_added`) and `secrets list --run` name the
variable only; `--keep` writes the reference `--secret-env VARIABLE=SECRET` into the project file (as `--api-key
--keep`). `sandbox-ai session parts` lists it as an added part. An older run (no op `secret-env`): the restart
`sandbox-ai resume START --restart --secret-env VARIABLE=SECRET`. What only the live check `secret-env-runtime-live`
proves: the file reaching a real agent's `bash -c` through Firejail, the real supervisor's lists.

## `--publish` stays a restart (re-rated 2026-11-27, feature/runtime-components-4)

Read again after `secrets give --env` was built: of the two reasons `publish-logins give` refuses, one is solved - the
placeholder variables (NPM_TOKEN, TWINE_PASSWORD ...) and npm's `.npmrc` could reach new shells as the variables of
`--env` do (the session folder's file that `/opt/toolchains/env.sh` reads). The other is not: the connection proxy
takes its publish logins - the token it puts in on the wire, the upload endpoints of each kind, the question before
every upload and the privacy check of what is published (0.2.24) - only from its start's proxy.json; it has no file
it reads again for publish logins as it has for API keys (`added_api_keys`) and Git logins (`added_git_logins`).
Giving the placeholder alone would let an upload pass without its question, which the start never allows. So it stays
a restart, offered by the one restart question. What would make it live: a `publish-logins-added.json` in the proxy's
directory read again when it changes, merged into the same upload rules and questions as a start's (each kind's
endpoints, the privacy check), the control op that writes it (policy and mode as for `--publish`), then the
placeholders for new shells through the mechanism of `--env`.

## What the human does

- **live**: the command (the app: the button where the component lives - the Operator's "Its browser" pane, the
  Sessions page's Browser button, the terminal tab's menu: "Start its browser now").
- **restart**: "Restart with it" - `sandbox-ai resume START --restart OPTION...`: checked as a new start first (a start
  that would fail leaves the session running), then stopped and started again with the option kept in its options;
  the HOME and the agent's conversation are kept. The refusal of the live command names exactly this command
  (`--json`: `"code": "restart", "restart": [...]`).

## The browser while it runs (built)

`sandbox-ai browser start START [chromium|firefox] [--control human|agent|both] [--profile fresh|session|DIR] [--keep]`
(browser_live.py):

1. The start's saved options with `--browser ...` are prepared and checked as its next start checks them
   (`mcp.start_arguments`: preset, project file, the administrator's policy, the start's security mode), and against
   the mode the run has now (run.json `mode`: `sandbox-ai mode` may have made it stricter).
2. `browser.check` - the same function a start calls: Podman only, Chromium for agent control, no live view on macOS
   (podman machine), a profile folder of yours checked. The run itself: running (not paused, orphaned or stopped), a
   kept start, an agent's, this machine's engine, a sandbox-ai that marks it can take one (run.json
   `components_live`; older runs: the restart).
3. The image: sandbox-ai's own browser image, by its ID (`browser.prepare`); missing, the refusal is the start's own
   ("is not built on this host (nothing is pulled at a start): sandbox-ai build browser"), offered on a terminal and
   by the app's build offer.
4. The supervisor (control op `component`, `runtime.component_control`): its policy and mode refuse as for `net
   allow`; the DevTools port 9222 in use in the sandbox is refused (a start has no agent yet; now one may listen
   there); the run's CA is put into the run's directory for the browser's trust store.
5. The container: `services.start_member` - created, initialised, proven to be in the pod's user namespace and
   behind the VPN's kill switch (the run's VPN, from run.json), only then started - with `browser.create_command`
   (the test compares it with a start's). A kept profile is locked as at a start (`podman wait` on the container
   holds the lock until it ends).
6. Ready as at a start: the DevTools answer (the supervisor looks, once per request: the control socket keeps
   serving the kill switch) or the VNC socket is there; otherwise it is removed again (its output kept).
7. run.json `browser` (the start's record, `"live": true`): the app's Browser button, `vnc_view.browser_record`,
   `sandbox-ai list` find it; `components_added` for keep and the report; the history (`component-add`), the
   activity, the agent's intro. At the run's end the launcher keeps its output and removes its display folder
   (`liveness.discard` for a run whose launcher was killed).

What only the live check proves (`browser-runtime-live`, scripts/live_check.sh): a real pod takes the container
(user namespace, VPN), the VNC socket answers RFB, the CA is trusted by Chromium, a page outside the allow-list goes
to the proxy.

## An attached MCP server's limits and folders while it runs (built)

`sandbox-ai mcp change NAME START [--limits KEY=VALUE,...] [--mount TARGET=HOST[:ro|rw]]... [--keep]` (mcp_change.py):

1. The running start reaches NAME now (the supervisor's `mcp-list`); its run marks it can take a change (run.json
   `mcp_switch`; older runs: the restart `sandbox-ai resume START --restart --mcp-limits ...`).
2. The start's options with `--mcp NAME --mcp-limits NAME:... --mcp-mount NAME:...` (a change made before in this run
   and not kept comes first: what is not given stays) prepared and checked as its next start (`mcp.start_arguments`)
   and against the mode the run has now; `check_start_mounts` as at a start (a writable folder made); a helper's or a
   team's server and a linked one (`--mcp-service`) refused.
3. `mcp.ensure_running` starts the instance `start_instance` chooses (`NAME.HASH` of the limits and folders, as
   `start_definition` for a start's command line: the test compares both), behind the run's VPN where it reaches the
   network.
4. Under the run's MCP lock: the new instance's socket folder (a detached clone, `socket_dir_handle`) goes to the
   supervisor (op `mcp-switch`, which checks the policy and the mode for `--mcp`, `--mcp-limits`, `--mcp-mount`);
   `McpRelay.switch` puts it in place of the old descriptor (or of a start's mounted socket path), ends each server
   connection made before - its open requests answered with `MCP_SWITCHED` - and keeps the relay's socket in the
   sandbox. run.json `mcp_instances` and `components_added`; the kill switch propagated; the old instance stopped when
   it is a `NAME.HASH` no other running start reaches.
5. History (`component-change`), activity, keep's list (`--mcp-limits`, `--mcp-mount` for the project file); `--keep`:
   the start's options at once (its earlier values for NAME replaced by one of each).

What only a live check proves: a real server container restarted with the new limits (Podman's cgroup) while a real
agent's MCP client reconnects through Firejail.

## A service while it runs (built)

`sandbox-ai service add START SPEC [--keep]` (service_live.py) shares the browser's steps: the start's options with
`--service SPEC` (a value of that name in them is replaced; the name alone takes it), `services.check` and `prepare`
as at a start, the supervisor's op `component` (policy, mode, a port in use), `services.start_member`, the ready
port. Its name reaches the agent by construction: the launcher binds the run's `session/hosts` over `/etc/hosts` of
the agent's container (and the browser's and each service's), Firejail runs `--noprofile` without `--private-etc`
(its mount namespace keeps that bind), and the file is written in place under `net allow`'s lock - the way every
name `net allow` pins reaches the agent. What only the live check `service-runtime-live` proves: a real pod taking
the container later, its user namespace, and the name through Firejail's mount namespace in a real sandbox.
