# Option reference

[Deutsch](de/reference.md) · [Guide index](README.md) · [README](../../README.md)

Every launcher option, grouped by topic.

**Contents of this page**

- [Option reference](#option-reference)
  - [Most important options](#most-important-options)
  - [Backend and image](#backend-and-image)
  - [Workspaces and mounts](#workspaces-and-mounts)
  - [Authentication, state and environment](#authentication-state-and-environment)
  - [Kits, project memory and plugins](#kits-project-memory-and-plugins)
  - [Network](#network)
  - [Git](#git)
  - [Agent behaviour, MCP and LLM servers](#agent-behaviour-mcp-and-llm-servers)
  - [Sessions, tmux and GUI](#sessions-tmux-and-gui)
  - [Other agents, Cairn and ARTEX](#other-agents-cairn-and-artex)
  - [Hardware](#hardware)
  - [Configuration, logs and checks](#configuration-logs-and-checks)
  - [Helper commands](#helper-commands)

## Option reference

The twelve agent commands (`sandbox-ai claude`, `sandbox-ai codex`, `sandbox-ai opencode` and the others) share
all options below; `./sandbox-ai claude --help` prints them too. Arguments after `--` go to
the agent unchanged. Options marked *repeatable* may be given more than once.

Every option has a short form. One-letter forms can be bundled and take their
value directly: `sandbox-ai claude -Dn -w~/src/app` is
`--dangerously-skip-permissions --dry-run --workspace ~/src/app`. Two-letter
forms such as `-gl` (`--allow-gitlab`) are options of their own, not two
bundled letters. Project files and MCP definitions may use short forms too.
The other commands have short forms as well (`-V` version, `-j` JSON, `-y`
yes, `-b` backend; see their `--help`).

### Most important options

| Option | Purpose |
|---|---|
| `-w`, `--workspace DIR` | Project at `/work` (default: current directory); a folder of another machine too (`sshfs://`, `nfs://`, `smb://`) |
| `-mo`, `--mode MODE` | [Security mode](security.md#security-modes): `open` (everything allowed), `lax`, `low`, `medium`, `high` or `paranoid` (default: the project file's, else your defaults', else `medium`; never below the administrator's `min_mode`); options may only narrow it, in `high` and `paranoid` one that widens it is refused |
| `-ml`, `--mode-at-least MODE` | A floor: the mode MODE only when it is stricter than the one the project's or your defaults give (a preset's `--mode`, the app's sandbox-ai presets) |
| `-ps`, `--preset NAME`, `-pv`, `--preset-value KEY=VALUE` | Start from a [preset](start.md#presets) (`sandbox-ai presets list`): its options, MCP servers, ruleset and first task, the command line winning over it; a value it asks for (repeatable) |
| `-N`, `--name NAME`, `-nkp`, `--no-keep` | Name the start (default: a codename such as `brisk-otter-lantern`); discard its HOME at the end instead of keeping it |
| `-s`, `--session NAME` | A kept, named session (the older form of `--name`); manage with `sandbox-ai list\|attach\|pause\|resume\|stop\|delete` |
| `-D`, `--dangerously-skip-permissions` | Agent without approval prompts; the sandbox stays in force |
| `-g`, `--allow-github`, `-y`, `--allow-pypi`, `-A`, `--allow-host HOST` | Open HTTPS destinations (TCP/443): a host set (GitHub, PyPI) or single host names |
| `-P`, `--allow-host-port PORT` | Podman: reach a service on the host's loopback, e.g. a local Git server |
| `-ge`, `--git-token-env URL=NAME`, `-gf`, `--git-token-file URL=FILE`, `-I`, `--git-identity` | Push over HTTP(S) from the sandbox, also to github.com |
| `-p`, `--profile development` | Provider, PyPI, GitHub and the OpenAI and Anthropic APIs (the other profiles: `frontier`, `dns`, `egress-all`, `offline`) |
| `-S`, `--state-dir DIR` | A sandbox HOME of your own, kept between runs |
| `-o`, `--offline`, `-E`, `--egress-all-allow` | No network at all / every outbound destination |
| `-gu`, `--gui`, `-gv`, `--gui-vnc DIR` | Virtual display for GUI apps and browsers |
| `-l`, `--log-dir DIR` | Log denied egress and file access there (without it: the connection log goes to `~/.local/state/sandbox-ai/logs/PROJECT-HASH`, file access is not logged) |
| `-n`, `--dry-run`, `-pb`, `--probe` | Show the plan / verify the isolation without an agent |
| `-fx`, `--fix`, `-fo`, `--fix-only ID`, `-fp`, `--fix-plan` | What the start lacks: do it first without asking / only the named fixes / print the plan as JSON ([offered, not only refused](start.md#what-a-start-lacks-offered-not-only-refused)) |

### Backend and image

| Option | Meaning |
|---|---|
| `-b`, `--backend podman\|bwrap` | Sandbox backend (default: `podman`) |
| `-i`, `--image IMAGE` | Prebuilt Podman image (default: `localhost/<agent>-sandbox:latest`); never pulled implicitly |
| `-iv`, `--image-variant NAME` | Your image variant NAME of this agent (`sandbox-ai images new NAME --from AGENT`): `localhost/<agent>-sandbox-NAME:latest`; a variant only another agent has is made for this one too and built at the start; Podman only, not with `--image` |
| `-sv`, `--service NAME[:KEY=VALUE,...]` | One of your images (`sandbox-ai images pull\|build-image`) as a service beside the agent, in the sandbox's pod behind its firewall and proxy, reached at `localhost:PORT` (and by its name: `NAME:PORT`); unchecked; repeatable; `device=` gives it a device of the host that the agent does not get, `cap=CAP[+CAP...]` capabilities for it alone (what each allows is said at the start), `files=PATH` its files in a folder of the run, `cmd=`/`entrypoint=` its command; sandbox-ai's own: `android-emulator` (the Android emulator with `/dev/kvm` for itself), `adb` (an adb server for a USB device), `pcap` (tcpdump with `NET_RAW` alone: every packet of the sandbox in rotating pcap files, `filter=`, the setting `pcap_limit`), `bench` (a Debian workbench with root, reached with `ssh bench`: the agent installs anything there; its network the agent's); the name `artex` is ARTEX's (`--artex`) ([your own images](install.md#your-own-images-services-beside-the-agent-bases-of-variants)) |
| `-ct`, `--nested-containers` | The agent runs containers itself (Podman, Buildah, `unshare -rn`) as root of a user namespace of its own; their connections pass the sandbox's firewall and proxy; weakens isolation ([containers inside](security.md#containers-inside-the-sandbox)) |
| `-pu`, `--podman-url URL` | Podman service URL, e.g. `unix:///example/podman.sock` |
| `-B`, `--binary PATH` | Agent executable (host path with bwrap, image path with Podman) |
| `-rt`, `--runtime DIR` | bwrap: expose a runtime directory read-only at the same path; repeatable |
| `-tc`, `--toolchain NAME[@VERSION]` | Mount a build toolchain of your store (`sandbox-ai toolchain add NAME`) read-only at `/opt/toolchains/NAME`, its commands on the agent's PATH, its registries opened (not in the modes `high` and `paranoid`); repeatable. `NAME` is the newest in the store, `NAME@VERSION` that version or the newest it starts (`jdk@17`, `python@3.12`); one version of a toolchain per sandbox. See [Toolchains](environment.md#toolchains-build-tools-mounted-in) |
| `-to`, `--toolchain-offline` | Mount the toolchains but keep their package registries (crates.io, Maven Central ...) closed: a build uses only the packages the project already has |

See [Starting an agent](start.md#starting-an-agent) and [Requirements](install.md#requirements).

### Workspaces and mounts

| Option | Meaning |
|---|---|
| `-w`, `--workspace DIR[,DIR...]` | First directory at `/work`, further ones at `/workspaces/<name>`; a folder of another machine: `sshfs://[USER@]HOST[:PORT]/PATH`, `nfs://SERVER/EXPORT[/PATH]`, `smb://[USER@]SERVER/SHARE[/PATH][?secret=NAME]`, mounted on this host for the run; repeatable |
| `-W`, `--workspace-ro` | Mount every workspace read-only |
| `-hf`, `--hide GLOB` | An empty read-only file over each workspace file GLOB matches (`.env`, `*.pem`); repeatable |
| `-m`, `--mount SRC:DEST:ro\|rw` | Extra mount; `DEST` under `/work`, `/mnt` or `/opt`; `SRC` may be a folder of another machine (`sshfs://`, `nfs://`, `smb://`); repeatable |
| `-ncp`, `--no-checkpoint` | No checkpoint of the workspaces when this start begins |
| `-ce`, `--checkpoint-every MINUTES` | Also a checkpoint every MINUTES while it runs, when something changed |
| `-cm`, `--checkpoint-mounts` | The checkpoints hold the rw `--mount` folders too |

See [Workspaces and mounts](workspace.md#workspaces-and-mounts).

### Authentication, state and environment

| Option | Meaning |
|---|---|
| `-ca`, `--copy-auth` | Require copying this agent's credential files (login store, else host); default without it: copied when found and the sandbox HOME has no login yet |
| `-na`, `--no-auth` | Copy no host credentials |
| `-af`, `--auth-file FILE` | Copy this JSON file to the agent's standard auth path |
| `-as`, `--auth-from-session NAME` | Copy the login of the session NAME (the same agent, running or with its HOME kept) into this sandbox; warns about rotating refresh tokens; a refresh goes back into NAME's kept HOME only when NAME does not run ([logins of sessions](workspace.md#logins-of-sessions-from-a-session-into-the-login-store-or-a-new-start)) |
| `-ic`, `--import-codex-auth FILE` | OpenCode only: import a Codex ChatGPT `auth.json` as a private OAuth copy |
| `-cp`, `--copy SRC:HOME_RELATIVE_DEST` | Copy one config or credential file into the sandbox HOME; repeatable |
| `-S`, `--state-dir DIR` | Private persistent sandbox HOME of your own (mode 0700); without it a start keeps its HOME in its own directory (`--no-keep`: deleted after exit) |
| `-e`, `--env NAME` | Pass one host variable to the agent only; values never printed; repeatable |
| `-se`, `--secret-env NAME[=SECRET]` | The agent gets NAME with the value of a stored secret (default: the secret NAME); repeatable ([secrets](security.md#secrets)) |
| `-id`, `--identity NAME` | Work as an [identity](network.md#identities-sandbox-ai-identities---identity): its commit name and address, its Git and publish logins instead of default's |
| `-pl`, `--publish KIND[,KIND]` | Publish with your [publish logins](network.md#publishing-to-registries-and-forges-sandbox-ai-publish-logins---publish) (npm, pypi, testpypi, crates, gitlab, github): opens their hosts, placeholders for the tools, tokens added by the proxy, every publication asked; repeatable |
| `-mm`, `--model MODEL` | The agent's model: Claude Code's alias (`fable`, `opus`, `sonnet`, `haiku`) or full name, Codex's model, OpenCode's `provider/model`; each agent's known ones: `sandbox-ai models` (any other is passed on as it is); with `--llm` the model is `--llm NAME:MODEL` |
| `-ef`, `--effort LEVEL` | How hard the agent thinks: Claude Code `low`, `medium`, `high`, `xhigh`, `max` (`--effort`); Codex `none`, `minimal` … `xhigh`, `max`, `ultra` (`model_reasoning_effort`); Hermes `none` … `max`; Qwen Code `none`, `low` … `max`; Goose `off`, `low` … `max`; OpenHands `none`, `low` … `xhigh`; nanobot `none`, `low` … `max`; Pi and oh-my-pi `off`, `minimal` … `max` (their `--thinking`); Mistral Vibe `off`, `low` … `max` (its `--thinking`); a listed model takes only its own levels (`sandbox-ai models`); OpenCode, OpenCode 2, DSH and Letta Code set it per model in their own configuration (`--effort` is refused for them) |
| `-sk`, `--show-thinking on\|off` | Show the model's thinking in the agent's terminal, through the agent's own switch: Claude Code `showThinkingSummaries` (`--settings`, default off), Codex `hide_agent_reasoning` and `show_raw_agent_reasoning` (default: summaries shown), OpenCode `thinking_mode` in `~/.local/state/opencode/kv.json` (default hidden), Hermes `display.show_reasoning` (default shown), DSH sandbox-ai's chat (`/thinking` in it; default shown), Goose `GOOSE_CLI_SHOW_THINKING` (default hidden), OpenCode 2 `session.thinking` and `mini.thinking` in `~/.config/opencode/cli.json` (default hidden), Pi `hideThinkingBlock` in `~/.pi/agent/settings.json` (default shown), oh-my-pi `--hide-thinking` (default shown), Mistral Vibe `show_thinking_nodes` (default shown), nanobot `channels.showReasoning` (default shown); default: the agent's own. Refused for Qwen Code (Ctrl+O unfolds its thinking), OpenHands (a click on Thinking unfolds it) Letta Code (Ctrl+T unfolds it) and ZCode (its client shows or folds it itself), which have no such setting |
| `-ky`, `--api-key HOST=NAME[=SECRET]` | The agent gets NAME with a placeholder; the proxy puts the stored secret in on the wire, only in a credential header of HTTPS to HOST; opens HOST; repeatable ([secrets](security.md#secrets)) |

See [Authentication and state](workspace.md#authentication-and-state).

### Kits, project memory and plugins

| Option | Meaning |
|---|---|
| `-k`, `--kit NAME` | Also use the kit `~/.local/share/sandbox-ai/kits/NAME/AGENT`, else sandbox-ai's built-in kit NAME (`egm` and `hallmark-hook`, Claude only; the [third-party skills](workspace.md#third-party-skills-built-in-kits-for-every-agent) `hallmark`, `superpowers`, `playwright-skill`, `hyperframes`, `security-audit`, `design-system`, `ffuf`, `tdd`, `bughunter`, `cloudflare`, `trailofbits`, `specterops`, `osint`, `elevenlabs`); repeatable |
| `-K`, `--kit-dir DIR` | Also use the kit in `DIR/AGENT`; repeatable |
| `-ks`, `--skip-kit NAME` | Leave out one of the kits every start gets: `superpowers`, `security-audit` or `hallmark`; repeatable |
| `-nk`, `--no-default-kit` | Leave out the default kit `~/.local/share/sandbox-ai/home/AGENT`, the built-in skill `sandbox-ai` and the kits every start gets (`superpowers`, `security-audit`, `hallmark`) |
| `-nm`, `--no-memory` | No project memory (memory file and Claude's auto memory neither loaded nor kept) |
| `-np`, `--no-plugins` | No plugins from the plugin store (Claude) or the kits (OpenCode); a reused Claude HOME loses the plugin settings of earlier runs |

See [Kits, project memory and plugins](workspace.md#kits-project-memory-and-plugins).

### Network

| Option | Meaning |
|---|---|
| `-p`, `--profile NAME` | `development`, `frontier`, `dns`, `egress-all` or `offline`; repeatable |
| `-f`, `--frontier` | Also allow OpenAI and Anthropic API/auth hosts (TCP/443) |
| `-nd`, `--no-provider-defaults` | Drop the agent's default hosts |
| `-y`, `--allow-pypi`, `-g`, `--allow-github`, `-gl`, `--allow-gitlab`, `-ak`, `--allow-kernel-org`, `-dd`, `--allow-duckduckgo`, `-an`, `--allow-npm` | Host sets: a fixed set of names each (TCP/443); a preset (`--preset`) is a start template |
| `-A`, `--allow-host HOST` | Pin a host name and allow TCP/443; one or more, separated by commas or spaces; repeatable |
| `-ad`, `--allow-domain DOMAIN` | DOMAIN and every name below it: `--allow-host DOMAIN --allow-host '*.DOMAIN'` in one, same checks (no public suffix or hosting service); one or more, separated by commas or spaces; repeatable |
| `-sw`, `--allow-shared-wildcard '*.DOMAIN'` | A host wildcard below a shared service where anyone can rent a name (`*.blob.core.windows.net`), your confirmation of that risk; refused in high and paranoid and where the policy forbids it, `*.com` and `*.co.uk` always; one or more, separated by commas or spaces; repeatable |
| `-ys`, `--yes` | Answer the start's risk question (a wildcard below a shared service given with `--allow-host`) with yes, for scripts |
| `-a`, `--allow-net IP_OR_CIDR`, `--allow IP_OR_CIDR` | Every port and protocol of an address or network (`--allow`: its older name); one or more, separated by commas or spaces; repeatable |
| `-t`, `--allow-tcp IP:PORT` | One TCP port on one address (IPv6: `[ADDR]:PORT`); one or more, separated by commas or spaces; repeatable |
| `-u`, `--allow-udp IP:PORT` | One UDP port on one address (`[ADDR]:PORT`, `IP:FIRST-LAST` up to 64 ports) through the connection proxy's UDP relay, every datagram recorded ([UDP targets](network.md#udp-targets)); one or more; repeatable |
| `-P`, `--allow-host-port PORT` | Podman: `127.0.0.1:PORT` in the sandbox reaches the same port on the host's loopback; one or more, separated by commas or spaces; repeatable |
| `-R`, `--dns` | Real DNS via `1.1.1.1` and `8.8.8.8` (UDP/TCP 53 to them only) |
| `-ns`, `--nameserver IP` | Use this resolver instead; implies `--dns`; one or more, separated by commas or spaces; repeatable |
| `-E`, `--egress-all-allow` | Allow every outbound destination; implies `--dns`; inbound stays closed |
| `-o`, `--offline` | No outside network, including provider defaults |
| `-sn`, `--subnet CIDR` | The sandbox's own IPv4 network (pasta, slirp4netns): a private `/8` to `/25`; the sandbox `.100`, gateway `.2`, DNS forwarder `.3` (default: your defaults, the policy, else the host's address with Podman - `10.231.0.0/24` or another free one where the run allows an address of this computer, which the sandbox would else carry itself -, `10.0.2.0/24` with bwrap) |
| `-s6`, `--subnet6 CIDR` | Podman: the sandbox's own IPv6 `/64` in `fc00::/7`; the sandbox `::100`, gateway `::2` |
| `-nw`, `--network NAME`, `-ip`, `--ip IP`, `-i6`, `--ip6 IP` | Podman: existing private network and static addresses |
| `-vp`, `--vpn PROFILE` | Podman: put the VPN profile in front, with a kill switch and checks (see [VPN](network.md#vpn)) |
| `-vc`, `--vpn-check stop\|warn` | What a failed VPN check does (default: `stop`) |
| `-vb`, `--vpn-bypass-host-ports` | With a Tor profile: the host's loopback ports the start names (`--allow-host-port`, an `--llm` or Git server on this host) past Tor; refused without it ([nothing past Tor](network.md#nothing-past-tor)) |
| `-vt`, `--vpn-bypass-tcp ADDRESS:PORT` | With a Tor profile: exactly this IPv4 address and TCP port of your local network past Tor (a model server on another machine), through the connection proxy; one or more, separated by commas or spaces; repeatable |
| `-X`, `--no-proxy` | No connection proxy: no connection log, pushes checked only by the hooks |
| `-x`, `--no-inspect HOST` | Pass TLS to HOST (or `*.DOMAIN`) through unopened; one or more, separated by commas or spaces; repeatable |
| `-ah`, `--allow-http 'HOST METHODS PATH'` | Only matching requests reach HOST (or `*.DOMAIN`); repeatable |
| `-ru`, `--rules FILE` | A [ruleset](approvals.md#rulesets): allow, ask or deny per HTTP request and per MCP tool call; outside every workspace; repeatable |
| `-Q`, `--ask on\|off\|allow` | Ask before what the options do not allow; unanswered in time (`--ask-timeout`): that try fails, the question stays open and its answer counts for the next try (default: `on`); `off`: refuse without asking; `allow`: ask nothing, allow every question at once, each recorded ([approvals](approvals.md#approvals-and-browser-requests)) |
| `-at`, `--ask-timeout SECONDS` | How long a request waits for the answer to its question, 5-3600 (default: `ask_timeout` of your defaults, else 60); then that try fails and the question stays open ([approvals](approvals.md#approvals-and-browser-requests)) |
| `-cn`, `--canaries CATEGORIES` | [Canary files](security.md#canary-files): `credentials` and `home` (default), `workspace`, comma-separated, or `all` |
| `-nn`, `--no-canaries` | Start without canary files (decoy credentials that raise an alarm when the agent opens or sends one) |
| `-dl`, `--dns-lists ID[,ID]` | The run enforces these [DNS blocklists](network.md#dns-blocklists) instead of the ones you ticked (`sandbox-ai dns-lists catalog`): a name on one gets no address and no connection; repeatable |
| `-nz`, `--no-dns-lists` | Without DNS blocklists in this run, whatever you ticked |
| `-ap`, `--allow-package ECOSYSTEM:NAME[@VERSION]` | The [package guard](network.md#package-guard) passes this package in this run without asking about its age or a new name; never a known malicious version; repeatable |
| `-pg`, `--package-registry HOST[/PREFIX]=ECOSYSTEM` | A mirror or a registry of your own the [package guard](network.md#package-guard) reads as that ecosystem's (npm, pypi, crates, go, rubygems, nuget, maven, packagist); opens no host; repeatable; defaults: `package_registries` |
| `-ng`, `--no-package-guard` | Without the [package guard](network.md#package-guard); refused in the modes `high` and `paranoid` |
| `-dk`, `--decide CATEGORY=VALUE` | One decision for every question of a kind in this run ([package guard](network.md#package-guard)): CATEGORY `young-packages`, `new-packages` or `pushes` (`pushes@HOST`, such as `pushes@github.com`: only the pushes and publishing writes to that host and the names below it, winning over `pushes` for them), VALUE `ask` (the default), `allow` or `deny`; each one recorded; never a known malicious package; repeatable. The URL guard's kinds ([proxy requests, URLs in requests, relays, exfiltration services](network.md#proxy-requests-urls-in-requests-relays-and-exfiltration-services)) take `KIND` or `KIND@HOST` with their own values: `proxy-requests` `deny` (default), `ask`, `allow-inner` (only where the inner host is reachable anyway), `allow`; `embedded-urls` `report`, `ask`, `block`, `allow` (default by the mode: reported where the host is reachable, asked where not, blocked there in `high` and `paranoid`); `relays` `deny` (default), `ask`, `allow`; `exfil` `deny` (default), `ask`, `allow`, `allow-oob` (the callback services only); the [security test patterns](network.md#security-test-patterns-sql-injection-allowed-destructive-sql-not) `xss`, `sqli`, `path-traversal`, `command-injection`, `destructive-http`, `destructive-sql` (looked for in a request's content only where a decision names them; default `off`) take `allow` (not looked for), `report`, `ask`, `block`, then optionally `+except=SUBRULE[:ask]` (`sqli`: `destructive-sql`; `command-injection`: `destructive-commands` - the category passes, the sub-rule does not) and `+allow=LABEL,...` (labels that pass though the base asks or blocks), e.g. `--decide 'sqli@app.example.org=allow+except=destructive-sql'`; `test-actions` `all` (URLs in requests, proxy requests as `allow-inner`, relays, callback services, and `xss`, `sqli`, `path-traversal`, `command-injection` as `report` - not `exfil`, `destructive-http`, `destructive-sql`), `none`, or a list `ssrf,proxy-requests,relays,oob-callback,exfil,xss,sqli,...` (the kind's own decision is more specific and wins). In a running sandbox: `sandbox-ai approvals kinds RUN KIND[@HOST]=VALUE [--keep]` (`default`: the kind's default again) |
| `-pf`, `--pentest-profile NAME` | A [pentest profile](network.md#pentest-profiles) for the run: a named set of decisions per category, a scope, a rate limit per target host and an engagement window (built in: `recon-passive`, `web-app-standard`, `web-app-aggressive`, `lab-everything`, `pentest-everything`; yours: `approvals profiles list`). Under your own `--decide`; also in a project file, a preset and your defaults' `pentest_profile`. `-pz`, `--pentest-scope PATTERNS` (names, `*.names`, addresses, networks, ranges; given more than once they add up; `none`: every host), `-pq`, `--pentest-rate N` (requests a second per target host; `none`), `-pj`, `--pentest-window FROM,UNTIL` (date, time, timezone; `none`) replace the profile's own. In a running sandbox: `sandbox-ai approvals profile RUN [NAME] [--scope ...] [--rate ...] [--window ...] [--off] [--dry-run] [--keep]` |
| `-pa`, `--pentest-all` | No restriction of the connection proxy (`--pentest-profile pentest-everything`, the profile with `"all"`): no rule of what a request holds, no question about a request, the secret guard and canaries report only, what the proxy cannot read is relayed raw - each request still through the proxy and logged (`"pentest_all"`). Which targets the run reaches stays (allow-list, questions for new destinations, telemetry, privacy check, the administrator's policy: `forbid_decide: ["pentest-all"]`). Not with a fine-grained `--pentest-profile`. In a running sandbox: `sandbox-ai approvals all RUN on\|off [--scope PATTERNS\|all]` (scoped: the run's scope or own targets); in the pentest presets: `--preset-value mode=all` ([Fine-grained vs everything](network.md#pentest-profiles)) |
| `-sd`, `--allow-send WHAT@HOST` | The [secret guard](network.md#secret-guard) lets this kind of value (a token shape such as `github-token`, a value the run was given such as `env:NAME`, or `*`) go to this host (a name, `*.DOMAIN`, or `*`) in this run; repeatable; `high` and `paranoid` refuse a `*` |
| `-tm`, `--telemetry LEVEL` | [Telemetry of the agents](observe.md#telemetry-of-the-agents): always off - `off` (default), `strict` (also no other call that is not the model's: plugin downloads, model lists, language servers; the default of `paranoid`); the former `on` is ignored with a note |

See [Network policy](network.md#network-policy) and [Connection proxy](network.md#connection-proxy).

### Git

| Option | Meaning |
|---|---|
| `-ge`, `--git-token-env URL=NAME` | Token from host variable `NAME` for Git at `URL` (`http(s)://[USER@]HOST[:PORT]`); loopback URLs imply `--allow-host-port`, `github.com` `--allow-github` (and sets `GH_TOKEN`), others `--allow-host`; repeatable |
| `-gf`, `--git-token-file URL=FILE` | Like `--git-token-env`, token read from a private file (mode `0600`, outside workspaces); repeatable |
| `-gk`, `--git-token-secret URL=SECRET` | Like `--git-token-env`, the token is the secret SECRET of `sandbox-ai secrets`: the token alone (one that holds `USER:TOKEN` is refused; name the user in the URL, `https://USER@HOST`); repeatable |
| `-tp`, `--token-proxy` | Git tokens stay with the connection proxy, which adds them to Git requests to their HTTPS server; the agent never reads them |
| `-gn`, `--git-logins on\|off` | Your [Git logins](network.md#git-logins-in-the-proxy-sandbox-ai-git-logins) in the connection proxy (`on`, the default), or a start without them |
| `-gc`, `--git-credentials FILE` | Every login in `FILE` (Git's credential store format, e.g. `~/.git-credentials`; private, outside workspaces), each with the network rules of `--git-token-env` |
| `-I`, `--git-identity` | Commit as the host's global `user.name` and `user.email` |
| `-pc`, `--privacy-check public\|always\|off` | After the run, show what the next push would publish that should stay private: of workspaces with a public remote (default), of every Git workspace, or never; unless `off`, the agent's `pre-commit` hook warns, `pre-push` to a public remote refuses and the proxy checks what the agent publishes through an API |
| `-pr`, `--privacy-rules DIR` | Your own rules: `DIR/global.rules.toml` and `DIR/PROJECT.rules.toml` (or `.json`); outside workspaces, never shown to the agent; default `~/.config/sandbox-ai/privacy` if it exists |
| `-pw`, `--privacy-writes every\|publish` | Which writes ask you about a privacy warning: every write the proxy checks (`every`, the default; your default `privacy_writes`) or only those to publishing endpoints (`publish`); blocking findings are refused in both; high and paranoid hold `every` ([What the agent publishes through an API](observe.md#what-the-agent-publishes-through-an-api)) |

See [Network policy](network.md#network-policy) (pushing to GitHub and to your own Git server) and
[Privacy check before publishing](observe.md#privacy-check-before-publishing).

### Agent behaviour, MCP and LLM servers

| Option | Meaning |
|---|---|
| `-D`, `--dangerously-skip-permissions` | Start the agent without approval prompts |
| `-in`, `--intro` | Tell the agent what its sandbox has (the default): `/sandbox/session/INTRO.md` lists each folder, toolchain, MCP server, service and device with where it is and how to use it, and one line where the agent reads its instructions names the file; see [What the agent is told](workspace.md#what-the-agent-is-told-intromd) |
| `-ni`, `--no-intro` | Start without the intro: no `INTRO.md`, no line in the agent's instructions (your default: `sandbox-ai defaults set agent_intro false`) |
| `-ii`, `--instructions NAME\|FILE` | [Instructions](prompts.md) the agent is told for every turn: a prompt of your library (`sandbox-ai prompts list`) or a `.md`/`.txt` file. Appended to the agent's built-in prompt beside sandbox-ai's own note; a library prompt saved with `--replaces-builtin` replaces the built-in prompt where the agent has a way ([which](prompts.md#appended-or-replacing)), and is appended, said at the start, where it has none. Also in a project file, a preset and your defaults' `instructions` |
| `-pt`, `--prompt NAME\|TEXT` | The first [prompt](prompts.md) of the start, in the agent's own form: a task prompt of your library where `NAME` names one, else `TEXT` as it is. Agent arguments after `--` win; a resume does not give it again |
| `-lm`, `--llm NAME[:MODEL[,MODEL...]]` | Use the LLM server NAME of `sandbox-ai llm` (several models: the first is the agent's, only these are offered): opens exactly its address and port, configures the agent, its key added by the proxy (the agent sees a placeholder); no cloud login copied; a server added with `--vpn PROFILE` implies `--vpn PROFILE` |
| `-lo`, `--llm-models all\|MODEL[,MODEL...]` | The models of `--llm`'s server the agent offers besides its own: `all` (the default) every model the server lists at the start, or these; the proxy refuses requests for the others (on every path of the server, its native APIs too) |
| `-lv`, `--llm-via PORT` | `--llm`'s server is at `127.0.0.1:PORT` of this host instead of its own address: the end of a tunnel the machine that started this one made (`hosts run HOST --llm-tunnel yes`, the app; see [LLM servers](llm.md#an-llm-server-for-all-hosts)); `--allow-host-port PORT` is added, so the firewall and proxy see it; plain http servers only; the policy can forbid it |
| `-L`, `--local-config FILE` | OpenCode: local-only configuration, cloud access disabled |
| `-M`, `--mcp NAME` | Connect a local MCP server in its own sandbox; started if needed; repeatable |
| `-lp`, `--llm-param KEY=VALUE` | A sampling parameter of `--llm`'s model for this start (`sandbox-ai llm params`: `temperature=0.7`, `top_k=40`, `max_tokens=8192`, `num_ctx=32768` ...; `loop_guard=on\|off\|N`), set by the connection proxy in that server's requests only; repeatable |
| `-lw`, `--llm-tools all\|core\|TOOL[,TOOL...]` | Claude Code's own tools the connection proxy keeps in its requests to `--llm`'s server: `core` (the default) Bash, Read, Edit, Write, Glob, Grep, TodoWrite (the rest is what local models never used, ~10k tokens per request), `all` every tool, `core,TOOL` adds some, `TOOL,TOOL` names them exactly; every MCP tool stays; over a model profile's `tools`; a call of a tool left out gets a clear error |
| `-nl`, `--no-llm-profile` | Do not apply the model × harness profile of `--llm`'s model in this agent (`sandbox-ai llm profiles`; applied under your own values otherwise, said at the start) |
| `-uc`, `--use-case NAME` | The use case of this start (`sandbox-ai llm recommend` lists them): with `--llm SERVER` it picks the server's model found best for it in this agent (what is loaded, what fits), and its settings for that model go over the model profile, under yours; a model `--llm` names stays |
| `-sy`, `--ssh-key NAME` | An SSH key the agent never sees ([`sandbox-ai ssh-keys add`](ssh.md)): by default (mode `proxy`) an SSH proxy, a container beside the agent that holds the key - the agent's plain `ssh`, `scp`, `sftp` and `git` reach the key's targets through it, every session recorded (typed input and output, commands, files, forwards; not redacted) and open to your watching, typing and ending (`sandbox-ai ssh-keys sessions`); mode `mcp` ([MCP server](mcp.md#ssh-keys-the-agent-never-sees-sandbox-ai-ssh-keys)): the tools `ssh_exec`, `ssh_upload`, `ssh_download`, `ssh_list`, `ssh_targets` and `ssh_pin_host`; mode `agent`: an SSH agent socket; refused in the mode `paranoid`; build its image once: `sandbox-ai build ssh`; repeatable |
| `-mx`, `--mcp-limits NAME:memory=SIZE,cpus=N,pids=N,tmp=SIZE` | Other limits for the `--mcp` server NAME in this start (each key optional; the server's own are the default): an instance of its own with them, shared with the starts asking for the same; repeatable |
| `-ms`, `--mcp-service NAME:VAR=SERVICE:PORT` | Link the `--mcp` image server NAME to the port PORT of the `--service` SERVICE of this start and nothing else of it: `VAR=127.0.0.1:PORT` in its container (e.g. `frida:FRIDA_ADB_SERVER=android-emulator:5039`); one link per server, in an instance of this run alone, beside it only its released targets (in `high` the link alone); not in `paranoid`, not behind a VPN; a VAR you set wins |
| `-mv`, `--mcp-env NAME:VAR=VALUE\|NAME:VAR@SECRET` | A variable of the `--mcp` image server NAME for this start: `VAR=VALUE` a value that is no secret (e.g. `whatweb:ALLOW_PRIVATE_TARGETS=1`; nothing of a secret's shape or name), `VAR@SECRET` the secret SECRET of `sandbox-ai secrets`; in place of what its definition says of VAR; an instance of its own, shared with the starts giving the same; repeatable |
| `-mt`, `--mcp-mount NAME:TARGET=HOST[:ro\|rw]` | Another host folder for the `--mcp` image server NAME in this start, at a TARGET its definition mounts already (e.g. `engram:/data=~/brains/app:rw`, a memory per project): never a new target, never a read-only one writable; a writable folder that is not there is created, none inside a workspace; an instance of its own, shared with the starts giving the same folders; for `/work` HOST is also `exchange` (the default: a folder of the session, the agent's `/mcp/NAME`), `empty` or `workspace`; NAME `*`: every server of the start that has TARGET ([its `/work`](mcp.md)); repeatable |

See [Permission-free agents](security.md#permission-free-agents),
[LLM servers](llm.md#llm-servers-local-and-remote) and [Local MCP servers](mcp.md#local-mcp-servers).

### Sessions, tmux and GUI

| Option | Meaning |
|---|---|
| `-N`, `--name NAME` | Name of this start (default: a codename such as `brisk-otter-lantern`); `sandbox-ai list` shows it, the other commands take it; refused while another start runs or is kept under it |
| `-nv`, `--name-style STYLE` | How a start without `--name` is named: `codename` (the default) or `project`, `AGENT-PROJECT-xxxx` (default: `"name_style"` in your `defaults.json`) |
| `-pn`, `--project-name NAME` | The PROJECT part of the names of `--name-style project` (default: the main workspace's folder name; project file key `"name"`) |
| `-kp`, `--keep`, `-nkp`, `--no-keep` | Keep the HOME, options and logs when the start ends, so that `sandbox-ai resume NAME` brings it back (the default); `--no-keep` discards the HOME (suits scripts; project file key `"keep"`) |
| `-s`, `--session NAME` | A kept, named session (the older form of `--name`): a stopped one of that name comes back |
| `-T`, `--tmux`, `-nt`, `--no-tmux` | tmux inside the sandbox (window `agent` plus window `shell`) is the default in a terminal; `--tmux` insists, `--no-tmux` switches it off |
| `-gu`, `--gui` | Virtual X display `:99` (Xvfb) |
| `-gs`, `--gui-screen WxHxDEPTH` | Virtual screen size (default: `1920x1080x24`) |
| `-gv`, `--gui-vnc DIR` | Implies `--gui`; VNC on the Unix socket `DIR/vnc.sock` |
| `-gw`, `--gui-wayland` | Expose the host's Wayland socket (weakens isolation) |
| `-bw`, `--browser [chromium\|firefox\|torbrowser]` | Podman: a browser in its own container beside the agent, on its network (firewall, proxy, approvals, kill switch, VPN or Tor); its display only on a Unix socket for the app's Browser button; Chromium by default; image: `sandbox-ai build browser` ([the sandbox's own browser](environment.md#the-sandboxs-own-browser---browser)); `torbrowser`: Tor Browser, only with a Tor profile, past the connection proxy ([Tor Browser](environment.md#tor-browser---browser-torbrowser)) |
| `-bc`, `--browser-control human\|agent\|both` | Who drives `--browser`: you (the default), the agent (on `127.0.0.1:9222` in the pod: Chromium's DevTools; Firefox and Tor Browser: WebDriver BiDi and the MCP server `sandbox-browser`) or both |
| `-bp`, `--browser-profile fresh\|session\|DIR` | The browser's profile: new at every start (the default), kept with the session, or a folder of yours |
| `-bt`, `--browser-tor-security standard\|safer\|safest` | Tor Browser's security level (default `safer`) |
| `-au`, `--audio virtual` | PulseAudio with a null sink in the sandbox (record what is played); nothing reaches your sound card or microphones; needs PulseAudio in the image (`sandbox-ai images recipe media`) |

See [Every start](sessions.md#every-start-names-detach-keep-resume), [tmux](sessions.md#tmux-mode) and
[GUI](environment.md#gui-apps-and-browsers).

### Other agents, Cairn and ARTEX

| Option | Meaning |
|---|---|
| `-wa`, `--with AGENT[,AGENT...]` | Other agents in the same sandbox, called by this one from the shell in their one-shot mode; each brings its login, its provider's hosts, its managed configuration and its rules; each also in a terminal of its own (`sandbox-ai attach NAME --agent AGENT`; a tab in the app); needs the team image with it (`sandbox-ai build team --with AGENT`, built by the start when missing) ([other agents in the same sandbox](mcp.md#other-agents-in-the-same-sandbox)) |
| `-wt`, `--no-companion-tabs` | The agents `--with` get no terminal of their own: only the agent calls them, in their one-shot mode (as before 0.2.53) |
| `-hl`, `--helper AGENT` | Another agent as this one's helper: an MCP server in a sandbox of its own on this run's main workspace, given tasks with its tool `ask` ([another agent as a helper](mcp.md#another-agent-as-a-helper)) |
| `-he`, `--hermes-enable`, `-qe`, `--qwen-enable`, `-gx`, `--goose-enable`, `-ox`, `--openhands-enable`, `-nb`, `--nanobot-enable`, `-lx`, `--letta-enable`, `-oe`, `--opencode2-enable`, `-px`, `--pi-enable`, `-oh`, `--omp-enable`, `-vx`, `--vibe-enable`, `-zx`, `--zcode-enable` `FEATURE[,FEATURE...]` | That agent only (also one started beside it with `--with`): turn on again a part a sandbox turns off, each with only its own hosts opened (the features: that agent's section, e.g. [Hermes Agent](start.md#hermes-agent), [Pi](start.md#pi), [oh-my-pi](start.md#oh-my-pi), [Mistral Vibe](start.md#mistral-vibe), [ZCode](start.md#zcode)); telemetry is never one |
| `-cr`, `--cairn` | Podman: [Cairn's board](start.md#cairn-a-board-for-several-agents-experimental) in its own container beside the agent, on its network (`http://127.0.0.1:8000` in the pod); the session's agents are its workers; image: `sandbox-ai build cairn` |
| `-cw`, `--cairn-workers AGENT[=MODEL],...` | Which of the session's agents work for `--cairn` (default: each it has, the best supported first), each with a model of its own if given (`sandbox-ai cairn workers`) |
| `-co`, `--cairn-origin TEXT`, `-cg`, `--cairn-goal TEXT`, `-ch`, `--cairn-hint TEXT` | Cairn's project: what is given (target, scope), what counts as done, the first hint; with a goal the project is made at the start |
| `-cb`, `--cairn-board fresh\|session` | Cairn's database: new at every start (the default) or kept with the session |
| `-ax`, `--artex` | Podman: [ARTEX](start.md#artex-an-ai-pentest-platform-beside-the-agent) in its own container beside the agent, its targets only what the allow-list opens, its console forwarded to this computer's `127.0.0.1` (`sandbox-ai artex console`); image: `sandbox-ai build artex` |
| `-xd`, `--artex-data fresh\|session` | ARTEX's data: kept with the session in its Podman volume (the default; fresh in a start that keeps nothing) or new at every start |
| `-xp`, `--artex-port PORT` | The port of this computer's `127.0.0.1` its console is forwarded to (default: 8787, or the next free one) |

### Hardware

| Option | Meaning |
|---|---|
| `-d`, `--device PATH\|usb:VID:PID[:SERIAL]` | Hand a host device to the agent: a character device under `/dev`, `/dev/bus/usb`, `/dev/dri`, `/dev/snd` whole, or a USB device by its IDs (re-attached when replugged); repeatable (weakens isolation) |
| `-G`, `--gpu nvidia\|dri\|rocm` | The GPU devices (NVIDIA through CDI with Podman) |
| `-me`, `--memory SIZE`, `-sp`, `--swap SIZE`, `-cu`, `--cpus N`, `-pi`, `--pids N` | Resource limits (defaults `8g`, swap as much as the memory, half the CPUs, `4096`; `none` for none, `--swap 0` no swap; [limits](security.md#resource-limits)) |
| `-ts`, `--tmp-size SIZE` | Size of `/tmp` and of `/var/tmp` each (Podman; default and most: half the memory limit; with `--memory none` a quarter of the host's memory) |

See [Hardware](environment.md#hardware-devices-and-gpus); a service on the host reached with
`--allow-host-port` is safer.

### Configuration, logs and checks

| Option | Meaning |
|---|---|
| `-c`, `--config FILE` | Project configuration (default: trusted `.sandbox-ai.json` in the main workspace) |
| `-nc`, `--no-config` | Ignore `.sandbox-ai.json` |
| `-l`, `--log-dir DIR` | Write `egress-denied.jsonl`, `files.jsonl`, `connections-*.jsonl` and `activity.jsonl` there (hidden from the agent); default for the connection log and the activity: `~/.local/state/sandbox-ai/logs/PROJECT-HASH` |
| `-ld`, `--log-debug` | Log more of what is refused: request bodies, the TLS ClientHello, the process's whole ancestry and sockets; credentials redacted only with `redact_activity` |
| `-ra`, `--redact-activity` | Redact the records of this start (connection log, LLM traffic, MCP calls, processes, Activity): token shapes, values under key names such as `api_key` or `session_id`, login headers. Your default `redact_activity`; off without it. With it on the proxy's keys, the start's secrets and the canary tokens are masked too; off, they are as sent; [see](observe.md#redaction-of-the-records) |
| `-nr`, `--no-redact-activity` | Keep what the agent sent and received in the records of this start (the default; against a default `redact_activity true`) |
| `-lt`, `--llm-traffic llm\|all\|off` | What the LLM traffic log records: `llm` (the default) the requests to `--llm`'s server, `all` also the agent's cloud provider (the whole conversation), `off` nothing; `llm_traffic` in the defaults file; not `all` from a project file |
| `-ll`, `--llm-traffic-limit MIB` | The most one request's record holds, 1 to 64 MiB (default 4); a larger one is shortened and marked truncated |
| `-bu`, `--budget USD` | The most this run's model requests may cost (priced by the proxy); at 80 % you are told, at 100 % its next request to a provider is refused until `sandbox-ai spend raise`; `"budget"` in the defaults or the project file ([spend limits](approvals.md#spend-limits-sandbox-ai-spend---budget)) |
| `-n`, `--dry-run` | Print the plan; no DNS, auth reads, copies, pods or processes |
| `-fx`, `--fix` | What this start lacks and sandbox-ai can provide (its image, an MCP server, a toolchain, an identity, a kit) is done first, without asking, then it starts; never what the security mode refuses, never a command that needs root; not kept by a session, not allowed in a project configuration |
| `-fo`, `--fix-only ID` | As `--fix`, but exactly these fixes (their ids as `--fix-plan` names them: `image:...`, `mcp:jadx`); repeatable, or comma-separated; what else the start lacks is refused |
| `-fp`, `--fix-plan` | Print as JSON what this start lacks and what would fix each (commands, duration, unsigned or security-relevant, what the security mode does not take); nothing is made or started |
| `-pb`, `--probe` | Verify both sandbox layers and the firewall, then exit without agent |
| `-h`, `--help` | Full help |
| `-V`, `--version` | Version (every command has it) |

See [Project configuration](sessions.md#project-configuration-and-wizard) and
[Logs](observe.md#egress-and-file-access-logs).

### Helper commands

| Command | Arguments |
|---|---|
| `sandbox-ai COMMAND …` | one command for all of the below, plus `doctor`, `logs [DIR\|--project P] [--json]`, `update [--check]`, `version` |
| `sandbox-ai activity [RUN]` | `[-s NAME\|-p PATH\|-l DIR\|--home DIR] [-f] [--since TIME] [-k KIND[,KIND]] [-g TEXT] [-n N] [-v] [-j] [--runs]`: the agents' timeline (see [Agent activity](observe.md#agent-activity)) |
| `sandbox-ai privacy-check [PATH ...]` | `[--rules-dir DIR] [--project NAME] [--all] [--json]`: what the next push of each repository would publish that should stay private; `--text FILE\|-`: a text, checked as an issue or comment the agent publishes is; exit 1 for blocking findings, 2 when it cannot check |
| `sandbox-ai net list\|show\|allow\|revoke [RUN] [--allow-host H] [--allow-domain D] [--allow-shared-wildcard '*.D'] [--yes] [--allow-tcp IP:PORT] [--allow-udp IP:PORT] [--allow-net NET] [--allow-SET] [--dns] [--nameserver IP] [--allow-host-port PORT] [--git-token-env\|--git-token-file\|--git-token-secret URL=REF] [--api-key HOST=NAME[=SECRET]]`, `allow ... --keep` | Change what a running sandbox may reach; `--keep` also writes it into the project's `.sandbox-ai.json` (see [Network policy](network.md#changing-the-network-of-a-running-sandbox)) |
| `sandbox-ai net stop RUN [--wait SECONDS]` | The older form of `sandbox-ai stop NAME` for a run: SIGTERM to its checked launcher, which cleans up; a session or MCP server is stopped with `sandbox-ai stop` / `mcp stop` |
| `sandbox-ai net untaint [RUN]` | Take back the run's taint: the rules for tainted runs no longer hold, until untrusted content enters it again (see [Rulesets](approvals.md#rulesets)) |
| `sandbox-ai net peek [RUN] [--part agent\|artex on\|off]` | Whose HTTPS and HTTP at an address nobody allowed reach the proxy, which reads their name before it asks; off: held at the SYN and asked by address. Default: the agent on, ARTEX off (its port scans would see 443 and 80 open everywhere); without on/off: shown |
| `sandbox-ai net resume-writes [RUN]` | Lift the pause of the run's writes and pushes: after 3 writes or pushes refused by the privacy check within 5 minutes every one it covers is refused for 15 minutes; this lets them be checked again now |
| `sandbox-ai net cut [RUN] remote\|local\|api\|all\|off [--only] [--json]`, `net cut --all-runs MODE` | The kill switch: cut a running sandbox's network (with its MCP servers, helpers and team) at once, only ever taking away; `off` lifts it (see [the kill switch](network.md#the-kill-switch-cutting-a-running-sandboxs-network)) |
| `sandbox-ai devices list\|add\|remove [RUN] PATH\|usb:VID:PID[:SERIAL]`, `devices scan [--json]`, `sandbox-ai limits [RUN] [--memory SIZE] [--swap SIZE] [--cpus N] [--pids N] [--tmp-size SIZE] [--keep]`, `limits [RUN] --show [--json]` | Hand devices to a running sandbox, take them away; list the devices of this machine a sandbox could be given; change its limits (`--keep`: its later starts too), or show the ones it runs with now and which are kept |
| `sandbox-ai usage [RUN\|--all] [--json] [--follow] [--interval S] [--top N]` | What a running sandbox uses now: the CPUs (and how often `--cpus` held it back), memory (and its files in `/tmp` and HOME), processes and threads against `--pids`, its top processes |
| `sandbox-ai top [--host HOST] [--project DIR] [--sort cpu\|mem\|io\|net\|pids] [--json] [--watch [S]] [--no-measure]` | What the running sandboxes use now (the collectors' last look): CPUs, memory of the limit, disk IO, network, processes, warnings and suggestions, the host's totals |
| `sandbox-ai stats usage [--since 7d] [--by project\|run\|agent] [--project DIR] [--host HOST] [--json] [--series]` | What the runs used over a window: averages, peaks and totals per project, run or agent, the top consumers, idle runs that held memory, the warnings, the host's totals, the collector's own cost |
| `sandbox-ai toolchain catalog [--json] [--catalog FILE_OR_URL]`, `add NAME[@VERSION] [--unsigned] [--catalog FILE_OR_URL] [--accept-android-sdk-license]`, `list [--run [RUN]] [--json]`, `show NAME[@VERSION] [--json]`, `remove NAME[@VERSION]`, `attach [RUN] NAME[@VERSION] [--offline]`, `detach [RUN] NAME [--force]` | Build toolchains from the signed catalog: into your store, and from there read-only into a sandbox, at its start (`--toolchain`) or while it runs (see [Toolchains](environment.md#toolchains-build-tools-mounted-in)) |
| `sandbox-ai cairn workers [AGENT...] [--json]` | How each harness fares as Cairn's worker: its traffic light (verified, partly working, does not work, no data yet), one line each; for the AGENTs named the command line a task runs, the evidence, its limits (see [Cairn](start.md#cairn-a-board-for-several-agents-experimental)) |
| `sandbox-ai browser start NAME [chromium\|firefox\|torbrowser] [--control human\|agent\|both] [--profile fresh\|session\|DIR] [--tor-security standard\|safer\|safest] [--size WIDTHxHEIGHT] [--keep] [--yes] [--dry-run] [--json]`, `browser stop NAME [--json]`, `browser size NAME WIDTHxHEIGHT [--json]`, `browser open NAME URL\|PATH [--dry-run] [--json]`, `browser status NAME [--json]` | The sandbox's own browser for a running start, now: the same container a start with `--browser` gives (see [the sandbox's own browser](environment.md#the-sandboxs-own-browser---browser)) |
| `sandbox-ai tor status NAME [--circuits] [--json]`, `tor new-identity NAME [--json]`, `tor log NAME [--lines N] [--since END] [--json]` | Whether the Tor of a running start works, from tor itself (its control socket over `podman exec`; nothing is asked of a service on the internet): bootstrap phase, circuits with the relay and country of every hop, streams, version, tor's warnings; tor's `SIGNAL NEWNYM`; tor's own log lines ([Is Tor working right now?](network.md#tor-status)) |
| `sandbox-ai service list [START] [--json]` (alias `catalog`) | The ready services (`--service postgres`, `redis` ...): version, ports, the agent's variables, built here; START: that start's services (see [ready services](install.md#ready-services-a-database-with-one-word)) |
| `sandbox-ai service add NAME SPEC [--keep] [--json]`, `service remove NAME SERVICE [--json]` | A service (`--service SPEC`) beside a running start, now: the same container a start gives (see [your own images](install.md#your-own-images-services-beside-the-agent-bases-of-variants)); removing a service of the start itself offers its restart without it |
| `sandbox-ai service restart START NAME [--json]`, `service files START [--json]`, `service get START FILE [--to PATH\|-] [--json --offset N]`, `logs START --service NAME [--follow] [--lines N] [--json]` | A service of a start: its container started again (waited for until it is ready), the files it wrote (`files=`, the `pcap` service's captures) listed and copied, what it wrote to its output; its state (`starting`, `ready`, `exited` with its code, `restarting`) is in `sandbox-ai list --json` |
| `sandbox-ai workspace list [RUN] [--json]`, `add [RUN] DIR\|FILE [--ro] [--name NAME]`, `remove [RUN] DIR\|FILE\|NAME [--force]` | Mount a host directory (or a single file) into a running sandbox at `/workspaces/<name>` (or `/workspaces/NAME`; the checks of `--workspace`; a directory is kept for a session's next start, under its name), take it away again |
| `sandbox-ai approvals list [--state open\|timeout\|allowed\|refused\|all] [--no-ended]\|history [RUN]`, `allow ID [--scope once\|run\|always] [--no-open]`, `deny ID [--scope run\|once\|always]`, `remembered`, `forget PROJECT ENTRY` | Answer the questions of running sandboxes - open, timed out (still answerable) or answered already (changed for the run); what was allowed always, per project, and forget one |
| `sandbox-ai approvals relay ID --url URL [--host HOST]`, `callback ID` | A login's callback to the sandbox's loopback, relayed once: start the one-shot catcher here (the app, the web interface), and take its one request (JSON on stdin) into question ID's sandbox (the catcher's, over SSH) ([logins](workspace.md#logins-inside-a-sandbox-device-codes-and-the-one-relayed-callback)) |
| `sandbox-ai approvals blocked [RUN] [-n\|--limit N] [--json]`, `decided [RUN] [--json]`, `ask-again ID` | What a running sandbox refused (why, by which process, what to do); what it decided for the run; forget a decision so that the next try is asked again ([approvals](approvals.md#approvals-and-browser-requests)) |
| `sandbox-ai approvals kinds [RUN] [CATEGORY=VALUE...] [--keep] [--json]` | The decisions per kind of question of a running sandbox (`--decide`'s: packages, pushes, the URL guard's kinds, the security test patterns, `test-actions`), and change them for the rest of the run; `--keep` also writes them into the project file ([URL guard](network.md#proxy-requests-urls-in-requests-relays-and-exfiltration-services)) |
| `sandbox-ai mode [RUN]`, `mode [RUN] MODE [--dry-run] [--yes]`, `mode [RUN] MODE --restart [--drop-option OPTION[=VALUE]]` (each `--json`) | A running sandbox's security mode and what it can change to; change it while it runs (what holds at once, what needs a restart); keep it in the start's options and start again |
| `sandbox-ai rules check [FILE ...]`, `rules show [--agent A] [--project DIR] [-- OPTIONS]`, `rules show NAME`, `rules reload NAME`, `rules receive < RULESET` (each `--json`) | Check rulesets; the rulesets of a start with their source; what a running start holds; read its HTTP rules anew (the policy's and the mode's stay); keep a ruleset sent from another machine, for `--rules` |
| `sandbox-ai policy show [--json]` | The administrator's policy this host's launcher applies to a start, as it reads it (`--json`: `{version, path, policy, error}`, exit 1 with `error` set where the launcher refuses the file); read only; the app asks it of another host before it judges a board for it (see [Security](security.md)) |
| `sandbox-ai canaries list [RUN] [--tokens] [--json]`, `canaries log [RUN] [--json]`, `canaries resume RUN` | The [canary files](security.md#canary-files) of the runs and what happened to them; every event with its process, tool call and model requests; continue a sandbox a canary paused |
| `sandbox-ai dns-lists catalog [--json]`, `dns-lists enable ID... \| --recommended`, `dns-lists disable ID... \| --all`, `dns-lists sync [ID...] [--json]`, `dns-lists status [--json]`, `dns-lists check DOMAIN... [--in-list ID] [--json]`, `dns-lists allow\|forget DOMAIN... [--project DIR \| --everywhere]`, `dns-lists list [--project DIR \| --all] [--json]`, `dns-lists mute\|unmute ID...`, `dns-lists hits [RUN] [--json]` | The [DNS blocklists](network.md#dns-blocklists): the catalog with what you ticked, loading the ticked lists on this machine, a lookup here, your exceptions, muting a list's announcements, the names a run asked for that a list refused; what is ticked but not here is offered to sync (`--fix`: without asking) |
| `sandbox-ai packages [status] [--json]`, `packages update [--source URL] [--if-missing\|--if-due] [--json]`, `packages sync [--source URL\|--from DIR] [--sha256 HEX] [--osv] [--json]`, `packages check SPEC... [--json]`, `packages allow\|forget SPEC... [--project DIR\|--everywhere]`, `packages list [--project DIR\|--all] [--json]`, `packages build --from DIR --out DIR [--sign KEY]` | The [package guard](network.md#package-guard)'s offline copy of the known malicious packages (its age, the signed sync, built here from OSV's dumps with `--osv`), a lookup on this machine, the project's allow-list; `build`: maintainers make the copy to publish; a missing or old copy is offered to build (`--fix`: without asking) |
| `sandbox-ai supply-chain check [DIR] [--json] [--online] [--fail-on block\|warn\|never]` | Reads the dependency files of DIR (default: this folder; never runs them): npm, PyPI, `Cargo.lock`, Go and GitHub Actions workflows; findings by severity (`block`, `warn`, `note`) with file, line, reason and fix; offline unless `--online` (then package names and versions go to osv.dev and the registries, said first); exit status 1 for a finding at or above `--fail-on` (default `block`), 2 for a usage error ([supply chain check](network.md#supply-chain-check)) |
| `sandbox-ai secret-guard [status] [--project DIR] [--json]`, `secret-guard allow\|forget SPEC... [--project DIR]`, `secret-guard list [--project DIR\|--all] [--json]` | The [secret guard](network.md#secret-guard): what the proxy looks for in outgoing requests (the values a start hands out, the token shapes), and the project's allow-list (`WHAT@HOST`) |
| `sandbox-ai ssh-keys add NAME --secret SECRET --for TARGET[,TARGET...] [--mode proxy\|mcp\|agent] [--known-host "HOST KEYTYPE KEY"]... [--commands ask-all\|read-free\|allowlist FILE\|free] [--transfers off\|no-secrets\|free] [--max-transfer SIZE] [--confirm] [--replace] [--key-file FILE]`, `list [--json]`, `show NAME [--json]`, `remove NAME`, `log [RUN] [--refused] [--json] [--limit N]`, `attach RUN NAME`, `sessions [RUN] [--live-only] [--json]`, `watch RUN SESSION [--type] [--raw]`, `inject RUN SESSION [TEXT] [--enter] [--stdin]`, `kill RUN [SESSION] [--all]`, `replay RUN SESSION [--speed N] [--max-idle S] [--text] [--raw]` | [SSH keys the agent never sees](ssh.md): keep a key (a secret; its targets and rules; the default mode `proxy`), list or show them (never a key), forget one, every use and what was refused, give a running sandbox the key now (mode `mcp`), the sessions of an SSH proxy: list, watch live, type into, end, replay; a start uses `--ssh-key NAME` |
| `sandbox-ai safeguards [RUN\|--all] [--follow] [--json] [--kind K]`, `safeguards kinds` | What the [safeguards](approvals.md#safeguard-warnings) refused or ended, why, and the command that would allow it |
| `sandbox-ai scan PATH... [--json]` | The [hidden-text checker](approvals.md#hidden-text-in-what-agents-read) on files or folders: exit 0 without findings, 1 with findings, 2 for a path it cannot read |
| `sandbox-ai report [NAME ...\|--session NAME\|--all\|--project PATH\|--log-dir DIR] [-f md\|html\|pdf] [-o FILE] [--since TIME] [--until TIME] [--no-parts] [--json]` | One [report](observe.md#reports) of runs, running or stopped: statistics, every destination and why it was allowed or refused, and the security report |
| `sandbox-ai secrets list\|set NAME [--from-env VAR] [--plain]\|delete NAME\|backend\|status [--json]` | Secrets in the system keyring, else private files |
| `sandbox-ai secrets password set [--locked] [--for DURATION] [--idle DURATION]\|change\|remove`, `secrets unlock [--for DURATION] [--idle DURATION]`, `secrets lock` (each password: typed, `--password-stdin` or `--password-fd N`); `secrets set NAME [--plain] [--json]` (exit status 3: no primary password and nothing chosen); `secrets move NAME --to files\|keyring` | The primary password that encrypts the private files; unlocked once per session |
| `sandbox-ai secrets give RUN NAME --api-key HOST [--as VARIABLE] [--keep]`, `secrets revoke RUN NAME`, `secrets list --run RUN [--json]` | A running sandbox gets a secret as an API key now (the proxy puts it in for HOST); take it back; what a run was given (the older form: `net allow RUN --api-key`) |
| `sandbox-ai secrets rename OLD NEW`, `secrets send NAME HOST [--as NAME] [--replace] [--yes]` | Another name for a secret, in everything sandbox-ai keeps that names it (what still names the old one is said); this machine's secret kept on another host of `sandbox-ai hosts` as well (asked first; the value over SSH on standard input) |
| `sandbox-ai secrets send NAME HOST --from SOURCE [--yes]`, `secrets relay NAME` | A secret the host SOURCE keeps, kept on HOST (or `local`) as well: `secrets relay` there writes the value into a pipe of this machine, `secrets set` on HOST reads it (never a terminal, a file or a log here); a locked store on SOURCE is unlocked after one question, a missing primary password on HOST is set |
| `sandbox-ai kits pack NAME [--json]`, `kits receive [--json]` | A kit of yours as JSON on standard output; kept as a kit on the machine that reads it on standard input (checked as data; a kit of that name with other content stays) - what `session copy\|move` runs for `--kit NAME` |
| `sandbox-ai git-logins add URL --secret NAME [--user USER]`, `list [--json]`, `edit URL [--url NEW] [--user USER] [--secret NAME]`, `remove URL`, `check [URL]` | Your Git servers' logins, added by the connection proxy; one changed in place (see [Git logins](network.md#git-logins-in-the-proxy-sandbox-ai-git-logins)) |
| `sandbox-ai git-logins give RUN URL --secret NAME\|--env VAR\|--file PATH [--user USER] [--keep] [--in-sandbox]`, `git-logins revoke RUN URL`, `git-logins list --run RUN [--json]` | A running sandbox gets a Git login now, until it ends: its connection proxy logs in, no token in the sandbox (`--in-sandbox`: for a run whose proxy cannot, where the agent can read it); take it back; what a run was given (the older form: `net allow RUN --git-token-*`, `--git-token-in-sandbox`) |
| `sandbox-ai publish-logins add KIND --secret NAME [--url URL]`, `list [--json]`, `edit KIND [--secret NAME] [--url URL\|default]`, `remove KIND`, `check [KIND]`, `kinds`, `give RUN KIND` (says why a running sandbox cannot be given one, and what to do) | Logins for `--publish` (see [Publishing](network.md#publishing-to-registries-and-forges-sandbox-ai-publish-logins---publish)) |
| `sandbox-ai notify add NAME --ntfy [URL/]TOPIC\|--telegram\|--whatsapp\|--webhook URL\|--webhook-secret S …`, `list [--json]`, `remove NAME`, `test NAME`, `link [URL\|--none]`, `events` | Questions and alarms to your phone (see [Notifications on your phone](approvals.md#notifications-on-your-phone-sandbox-ai-notify)) |
| `sandbox-ai identities add\|set NAME [--name NAME] [--email ADDRESS]`, `login NAME URL --secret SECRET`, `publish NAME KIND --secret SECRET`, `list\|show\|check\|remove …` | Identities for `--identity` (see [Identities](network.md#identities-sandbox-ai-identities---identity)) |
| `sandbox-ai presets list\|categories\|show NAME\|check NAME [--value KEY=VALUE]... [--json]`, `presets list --host HOST\|--all-hosts`, `presets dirs [list\|add DIR\|remove DIR] [--json]` | Presets for `--preset`; another host's, or one list over all hosts; the folders your own presets are read from (see [Presets](start.md#presets)) |
| `sandbox-ai demo-device start\|serve\|status\|stop` | The emulated serial device for practice (see [Presets](start.md#presets)) |
| `sandbox-ai team start NAME --agents A,B[,...] [-w DIR] [--vpn PROFILE] [--member-vpn AGENT=PROFILE] [--fix] [-- options]`, `list\|show\|post\|stop\|delete …` | A team of agents (see [A team of agents](mcp.md#a-team-of-agents)) |
| `sandbox-ai hosts add NAME USER@HOST [--port PORT] [--identity FILE]`, `list\|remove NAME`, `test NAME [--fix] [--json]`, `trust-key NAME [--seen FINGERPRINT] [--json]`, `key NAME`, `run NAME [--fix] [--llm-tunnel yes\|no\|ask] [--artex-tunnel] [--send-file PATH] -- ARGS...`, `run NAME --web-tunnel [-- ADDRESS:PORT]` | Other machines managed over SSH (see [Other hosts](hosts.md#other-hosts)); `--artex-tunnel -- artex console RUN`: an SSH tunnel to ARTEX's console there, until Ctrl+C |
| `sandbox-ai hosts install NAME [--user\|--system [--prefix DIR]] [--sudo\|--no-sudo] [--from-here\|--download [--version X.Y.Z]] [--dry-run]`, `hosts update NAME...\|--all [--version X.Y.Z\|--from-here] [--sudo\|--no-sudo] [--jobs N] [--installation user\|system\|all]`, `hosts uninstall NAME [--installation user\|system] [--purge [--secrets] [--mcp-data]] [--stop-running] [--sudo\|--no-sudo] [--remove-from-list] [--dry-run] [--yes]` | Put sandbox-ai onto a host, update the hosts, remove it there (see [Updating the hosts](hosts.md#updating-the-hosts), [Uninstalling on a host](hosts.md#uninstalling-on-a-host)) |
| `sandbox-ai web user add\|reset NAME [--stdin]`, `web user list\|remove NAME`, `web vendor`, `web serve [--listen ADDRESS:PORT] [--hostname NAME]... [--cert FILE --key FILE]`, `web cert [--renew]`, `sandbox-ai defaults [show [--json]]`, `defaults set KEY VALUE`, `defaults unset KEY` | The web interface and your defaults (see [Web interface](interfaces.md#web-interface)) |
| `sandbox-ai completion bash\|zsh\|fish\|install` | Tab completion scripts, or set them up |
| `sandbox-ai vpn add NAME --wireguard FILE\|--openvpn FILE\|--mullvad\|--tailscale\|--tor [...]`, `vpn set NAME [--provider NAME] [--auth-secret SECRET] [--account-secret SECRET] [--auth-key-secret SECRET] [--exit-node HOST] [--login-server URL] [--hostname NAME] [--exit-country CC] [--bootstrap-*]` (a profile changed in place; `none` clears a value), `vpn list\|show NAME\|remove NAME\|check NAME [--json]`, `vpn rotate NAME` (Mullvad: a new key) | VPN profiles for `--vpn` (see [VPN](network.md#vpn)) |
| `sandbox-ai images [--json]`, `sandbox-ai images packages AGENT\|VARIANT [--json]` | Agent images and variants, current with their extensions or not, and their packages (read offline from the image) |
| `sandbox-ai images extend\|check\|recipe\|new\|remove\|history …` | Extensions, ready-made recipes (`media`, `gcc`, `dev`, `hyperframes`, `playwright`, `django`, `android`, `android-dev`) and variants (each agent's own; `NAME@AGENT` where several agents have one) (see [Extensions and variants](install.md#extensions-and-variants)) |
| `sandbox-ai images pull REFERENCE [--as NAME] [--replace]`, `images build-image NAME --file CONTAINERFILE [--context DIR] [--build-network] [--trust-agent-written]` (or `--builtin TEMPLATE [--accept-android-sdk-license]`: one of sandbox-ai's own - `showcase-web`, `android-emulator`, `adb`, `pcap`, `bench`), `images list [--json]`, `images templates [--json]`, `images remove IMAGE`, `images new NAME --from AGENT --base IMAGE`, `images os NAME`, `images search NAME [QUERY] [--refresh] [--limit N]`, `images derive NAME --from IMAGE --add-os PKG` | Your own images from registries and Containerfiles, pinned by digest and marked unchecked: services (`--service`) and bases of variants (see [Your own images](install.md#your-own-images-services-beside-the-agent-bases-of-variants)) |
| `sandbox-ai build` | `[--podman-url URL] [--pin VERSION] [--uv VERSION] [--node IMAGE] [--extension-only] AGENT\|all\|VARIANT\|NAME@AGENT [podman build options]`; newest releases unless pinned; then the extension layers. `sandbox-ai build [--podman-url URL] team [--with AGENT,...]\|cairn\|artex\|vpn\|tor\|browser` builds the team image (with the other agents as its layers), Cairn's, ARTEX's, the VPN or Tor container or the sandbox's browser; `all` every image with your variants, a failure stopping none of the others |
| `sandbox-ai list [--stopped] [--mcp] [--all] [--flat] [--no-color] [--json]`, `list --history NAME` | What runs (`--stopped`: the kept starts too, `--mcp`: the MCP servers, `--all`: everything; grouped below their start, `--flat` one row each); the history of a name |
| `sandbox-ai attach\|pause\|resume\|stop NAME` | Attach (detach with `Ctrl-b d` or by closing the terminal), freeze, thaw or bring a stopped kept start back, stop; `stop --all [--yes]` every start of yours on this host |
| `sandbox-ai shell NAME [-n] [-- COMMAND ...]` | A shell of yours in a running start, or one COMMAND (its exit status passed on), under the agent's rules; `-n`/`--no-tty` without a terminal |
| `sandbox-ai resume NAME [--restart] [OPTIONS] [--drop-option OPTION[=VALUE]]` | Bring a kept start back with other launcher options (one value replaces, a list adds; checked as a new start; kept) |
| `sandbox-ai resume NAME --review-home [--json]` | What changed in the kept HOME's start files since its last start; starts nothing |
| `sandbox-ai resume NAME --restore-home [--path PATH] [--yes] [--json]` | Put back the recorded text of those files (asked per file, or `--yes`); starts nothing |
| `sandbox-ai rename OLD [NEW]`, `sandbox-ai delete NAME [--yes] [--artex-data keep\|delete] [--damaged]` | Another name, without NEW (or with `--codename`) a fresh codename (the run id stays); remove a stopped start and its HOME (ARTEX's data: asked on a terminal, else kept); `--damaged`: a start whose `session.json` cannot be read, with its directory (refused while a process still runs for it) |
| `sandbox-ai artex data list [--json]`, `sandbox-ai artex data delete VOLUME... [--yes]` | The volumes of ARTEX's data of this installation, their sizes and sessions; remove those kept after their session was deleted |
| `sandbox-ai gc [--older-than DAYS] [--logs-older-than DAYS] [--caches] [--images[=unnamed\|old\|prune]] [--no-compact] [--dry-run] [--json]` | Remove leftovers and compress the logs of ended runs, kept starts unused for DAYS days (without keep_days: 90, announced first), and log folders not written for DAYS days |
| `sandbox-ai gc --usage [--no-color] [--json]` | What sandbox-ai keeps here, part by part, and what gc would free |
| `sandbox-ai gc --usage --detail [NAME] [--json]` | What in the kept HOMEs is big, by kind; NAME: one HOME in depth |
| `sandbox-ai gc --build-output \| --toolchains \| --transcripts DAYS [--home NAME] [--yes]` | Remove that of the stopped kept HOMEs, listed and asked first |
| `sandbox-ai gc --pack [--older-than DAYS] [--home NAME] [--yes]`, `gc --unpack NAME` | Pack stopped kept HOMEs into an archive each, unpacked again on resume |
| `sandbox-ai gc --compact-transcripts DAYS [--home NAME] [--yes]` | Compress the agents' old transcripts in place, read as before |
| `sandbox-ai gc --check [--home NAME] [--dry-run] [--json]` | The storage check: a plan of what could be freed, each start's growth |
| `sandbox-ai gc --only ...` | Only what the options name (what the check's plan runs) |
| `sandbox-ai session list\|attach\|pause\|resume\|stop\|delete` | The older form of the commands above |
| `sandbox-ai session options NAME [--drop-option OPTION[=VALUE]]... [--dry-run] [--json]` | The options a kept session starts with; `--drop-option` takes one out for its later starts without starting it (`resume --drop-option` starts it); the web interface: *Saved options…* of a session |
| `sandbox-ai mcp list` | Defined MCP servers, their status and limits, and the running instances of starts with limits of their own |
| `sandbox-ai mcp catalog [-c FILE\|URL]... [--json]`, `sandbox-ai mcp add NAME [-a AS] [-m TARGET=HOST[:ro\|rw]] [-e VAR] [-n none\|full] [-M SIZE] [-C N] [-p N] [-t SIZE] [-v VPN] [-b podman\|bwrap\|both] [-c FILE\|URL]... [-N] [--unsigned] [--build [--yes --commit SHA --source-sha256 HEX] \| --build-plan] [--accept-terms] [--burp-mode host\|container] [--burp-url URL] [--burp-jar PATH] [--burp-edition community\|professional] [--endpoint URL [--endpoint-token SECRET]]` | Servers of the MCP catalogs; add one as a container server (one without a signed image yet: built here from its source, unsigned) (see [Local MCP servers](mcp.md#servers-from-an-mcp-catalog)) |
| `sandbox-ai mcp burp extension\|check [--as NAME] [--json]` | Burp Suite (see [Burp Suite as an MCP server](mcp.md#burp-suite-as-an-mcp-server)): the extension jar for your Burp (its path and SHA-256); does the extension in your Burp answer, Community or Professional |
| `sandbox-ai mcp set NAME [-M SIZE] [-C N] [-p N] [-t SIZE] [--recommended] [-n none\|full] [-m TARGET=HOST[:ro\|rw]]... [--no-mounts] [-e VAR]... [--no-env] [-v VPN \| --no-vpn] [-T SECONDS\|default] [--stop] [--json]` | Change a server of yours: its limits for every start (`default`: back to the default), network, folders, variables, VPN, how long an agent waits for one of its calls (`--tool-timeout`, 10-3600 s), checked as `add` checks them |
| `sandbox-ai mcp check [NAME...\|--all] [--vpn PROFILE] [--backend podman\|bwrap] [--timeout SECONDS] [--json]` | Start each server as a start would, MCP initialize and tools/list, stop it again: ok, or the reason and the fix (exit status 1 when one failed) |
| `sandbox-ai mcp selftest [NAME...] [--backend podman\|bwrap] [--timeout SECONDS] [--json]` | The real test on this host: each server started as a start starts it (nft, nsenter, image by digest, rules, folders), MCP initialize, tools/list and the catalog's own smoke calls, stopped again; a running one is only asked for its tools; at most 90 s each, no network question: ok, or the reason and the fix - on a terminal what the failed ones lack is offered, then they are tested again (exit status 0 only if all passed; `--json`: `[{"name","ok","seconds","tools","reason","fix"}]`) |
| `sandbox-ai mcp update [NAME...] [--check] [--yes] [--no-pull] [--unsigned] [--mode MODE] [-c CATALOG]... [--stop\|--restart] [--json]` | Take the newer image a server's catalog pins (each catalog read again, its signature checked as `add` checks it, asked first); its folders, variables, limits and network stay |
| `sandbox-ai mcp restart NAME [--older] [--json]` | Restart a server's running instances in place (after `mcp update`): the starts reach the new image with their next connection |
| `sandbox-ai mcp start NAME [--backend podman\|bwrap] [--vpn PROFILE] [--for START [--restart]]`, `sandbox-ai mcp stop NAME` | Start or stop an MCP server sandbox (`--for`: for that start, attached to it; `stop NAME`: all of its instances, `NAME.HASH`: one) |
| `sandbox-ai mcp attach NAME START [--restart \| --live [--mount TARGET=HOST[:ro\|rw]]] [--json]`, `--helper AGENT START --live` | Connect an MCP server (or a helper) to a kept agent start (a running one: restarted with it, or `--live`: now, without a restart; `--mount`: a folder of its definition for this start, as `--mcp-mount` takes it) |
| `sandbox-ai mcp detach NAME START [--live] [--json]`, `--helper AGENT START [--live]` | Take it from the start's options (`--live`: and close its relay in the running sandbox now) |
| `sandbox-ai mcp exchange [START [NAME]] [--empty] [--json]` | The folders made for a session's MCP servers (`exchange`: the agent's `/mcp/NAME`, `empty`: only the server's) with their sizes and their disk's free space; `--empty` empties START's folder of NAME (the folder stays) |
| `sandbox-ai mcp copy NAME... --from HOST --to HOST [--as NEW] [--path OLD=NEW]... [--drop-path OLD]... [--replace [--yes]] [--secrets-later] [--pull-image \| --copy-image] [--no-vpn] [--current-pin] [--unsigned] [--attach RUN] [--dry-run] [--json]`, `mcp export NAME [--json \| --image]`, `mcp import FILE\|- [same options]` | Copy servers of yours to another host: a catalog server added from its catalog there, never raw; secrets by name only; folders, names, images and VPNs resolved, never carried silently (see [Copy MCP servers from another host](mcp.md#copy-mcp-servers-from-another-host)) |
| `sandbox-ai wizard [new]` | Interactive project setup; offers to edit an existing configuration |
| `sandbox-ai wizard edit [DIR\|FILE]` | Change the existing configuration of a project (menu, diff before writing) |
| `sandbox-ai login AGENT [launcher options] [-- login arguments]`, `--status`, `AGENT --logout`, `--status --sessions`, `AGENT --from-session NAME`, `give RUN [AGENT] [--from-session NAME] [--yes] [--restart]` | Login store for sandboxes; logins of sessions; a login for a sandbox that runs |
| `sandbox-ai plugins [claude\|codex\|opencode2\|all [--update] [--marketplaces-only] [--kit NAME] [launcher options] [-- claude plugin arguments]] [--status]` | Plugin store for Claude, Codex and OpenCode 2 sandboxes |
| `sandbox-ai plugins claude\|codex\|opencode2 trust-hooks PLUGIN [--yes\|--revoke]` | Approve a plugin's hooks (an OpenCode 2 plugin as a whole) |
| `sandbox-ai plugins marketplaces [MARKETPLACE] [--agent claude\|codex\|opencode] [--json]` | Every plugin marketplace (sandbox-ai's, the kits', the store's, Claude's, Codex's; OpenCode's npm plugins) with each plugin's state; read only |
| `sandbox-ai kits [list [--json] [--agent A]]`, `show NAME [--json]` | Every kit and what it brings per agent; one kit (see [Managing kits](workspace.md#managing-kits-sandbox-ai-kits)) |
| `sandbox-ai kits new NAME [--agent A]... [--from KIT]`, `delete NAME --yes` | Create (`--from`: a copy of a kit, a built-in one too) or delete a kit of yours |
| `sandbox-ai kits add-skill NAME PATH [--agent A]... [--as SKILL] [--replace]`, `new-skill NAME SKILL [--agent A]... [--description TEXT]`, `remove-skill NAME SKILL [--agent A]...` | Copy a skill folder into a kit (a snapshot, no symlinks followed; one of that name there: replaced after a question, or with `--replace`), write one from a template, remove one |
| `sandbox-ai kits add-plugin NAME PLUGIN [--agent claude\|opencode] [--source SOURCE]`, `remove-plugin NAME PLUGIN [--agent A]`, `add-marketplace NAME MARKETPLACE SOURCE` | Declare plugins and marketplaces in a kit's `marketplaces.json` (SOURCE: `OWNER/REPO`, `https://...`, `sandbox-ai`; NAME: a kit of yours or `default`) |
| `sandbox-ai kits enable-plugin NAME PLUGIN [--agent A]`, `disable-plugin NAME PLUGIN [--agent A]` | Turn a kit's plugin on or off (off: declared and installed, not enabled; also over an earlier kit's) |
| `sandbox-ai kits remove-marketplace NAME MARKETPLACE [--with-plugins]`, `import-marketplace NAME MARKETPLACE [--from claude\|codex] [--with-plugins]` | Take a marketplace out of a kit; declare one Claude or Codex already knows on this machine, with the source it has there |
| `sandbox-ai kits add-hook NAME FILE [--agent A]... [--event E] [--matcher M] [--timeout S] [--as FILE] [--replace]`, `remove-hook NAME FILE [--agent A]...` | Add a hook to a kit (a script, a `hooks.json`, an OpenCode plugin) or remove one ([hooks in kits](workspace.md#hooks-in-kits)) |
| `sandbox-ai kits trust-hooks KIT [--agent A]... [--yes\|--revoke]` | Review a kit's hooks (every hook and file shown) and approve exactly that content, or take the approval back |
| `sandbox-ai kits attach START (KIT\|--skill DIR\|--command FILE\|--agent-file FILE) [--agent A] [--keep] [--restart] [--json]`, `kits detach START NAME [--kind KIND] [--this-run \| --whole-kit] [--restart] [--json]` | Give a kit, a skill, a command or a subagent to a running sandbox now, read-only (or take it out); `--keep` also for its later starts ([While a sandbox runs](workspace.md#while-a-sandbox-runs-sandbox-ai-kits-attach-plugins-attach)) |
| `sandbox-ai kits restart-agent START [--accept-workspace-changes \| --accepted-changes DIGEST] [--json]` | Start the agent of a running sandbox again inside it (its conversation continues; the sandbox, network and MCP servers stay). Refused while hooks, MCP servers or agent settings in the workspace changed since the start, until you looked (`sandbox-ai workspace review`) and accept; `--accepted-changes` (the refusal's JSON `digest`) accepts only the files the refusal named |
| `sandbox-ai kits connectors START on\|off [--restart]` | Claude Code's claude.ai connectors on or off in a running sandbox (off by default: they bypass the MCP rules and approvals; at a start: `--claude-connectors`) |
| `sandbox-ai plugins attach START NAME@MARKETPLACE [--keep] [--restart] [--json]`, `plugins detach START NAME@MARKETPLACE [--restart] [--json]` | A plugin of the plugin store for a running sandbox: installed if needed, reviewed, enabled now (Claude Code); kept for the next start (Codex, OpenCode 2) |
| `sandbox-ai wizard trust FILE [--yes\|--show [--json]\|--digest SHA256]`, `wizard trust --list [--json]`, `sandbox-ai wizard forget FILE` | Trust a project configuration (review it first; `--digest`: only the content reviewed), list the trusted ones, or remove one from the list |
| `sandbox-ai wizard check [FILE\|-] [--remote] [--json]` | Check the text of a project file as a start reads it: JSON syntax, then the keys and each option, every problem with its line and column (exit status 1 on an error; nothing is written or trusted) - what the app's project file editor shows as you type |
| `sandbox-ai wizard options [PREFIX] [--json]`, `wizard options --values=OPTION` | The options and keys a project file may hold, each with its help and an example (`wizard options -- --a`: those from `--a`); the names this machine has for an option's value - what the editors complete |
| `sandbox-ai llm add NAME --kind KIND --url URL [...] [--replace [--no-ca]]` (or `--provider openrouter\|mistral\|melious`), `providers [--json]`, `list`, `show NAME`, `remove NAME`, `models NAME`, `check NAME [--agent AGENT]`, `status [NAME] [--watch SECONDS]`, `detect [--address IP]... [--json]` | LLM servers, local or remote, for `--llm`; `detect` looks for servers on this host's loopback and at the addresses named (read-only model lists) (see [LLM servers](llm.md#llm-servers-local-and-remote)) |
| `sandbox-ai llm set NAME [--model MODEL] [--param KEY=VALUE]... [--force-param KEY=VALUE]... [--unset KEY]... [--reset] [--loop-guard on\|off\|LAYER=VALUE]... [--evict never\|allow] [--memory GB]`, `llm params [NAME] [--kind KIND] [--json]` | A model's sampling parameters and the loop guard, set by the connection proxy in that server's requests; the parameters each kind of server takes; the server's memory for what fits it |
| `sandbox-ai llm tunnel NAME HOST [--check] [--yes] [--run RUN] [--json]`, `llm tunnels [--close ID\|--close-all] [--json]` | A server shared with `llm share` that HOST cannot reach but this machine can: say so (`--check`), or open an SSH tunnel to it (after a question, or `--yes`) until the run ends; the tunnels open now ([LLM servers](llm.md#an-llm-server-for-all-hosts)) |
| `sandbox-ai logs DIR --connections [--part all\|headers\|body] [--grep TEXT [--regex] [--case]] [--host H] [--method M] [--status S] [--outcome O] [--kind K] [--content-type T] [--size RANGE] [--time RANGE]`, `--as curl\|python\|ruby [--id ID]` | The requests and answers as they went over the wire (the default), searched and filtered; one request as a curl command, a Python or Ruby script that sends it again (the proxy's credentials stars) ([the wire view](observe.md#the-wire-view-search-and-copy-as)) |
| `sandbox-ai logs DIR --connections [--as-sent\|--upstream\|--response\|--proxy]`, `sandbox-ai llm traffic [RUN] [--as-sent\|--upstream]` | A request as the agent sent it (none of sandbox-ai's fields, none of the proxy's additions), or as it was forwarded with the proxy's changes named; `--response`: the server's answer, the body readable; `--proxy`: the TLS proxy's debug record (`tls_debug`); `--parsed`: as recorded ([observe](observe.md#a-request-as-the-agent-sent-it), [the answer](observe.md#the-servers-answer-and-the-tls-proxy)) |
| `sandbox-ai llm recommend [--use-case NAME] [--server NAME] [--agent AGENT] [--host HOST] [--json]` | The best measured model and harness per use case of the local-model research, from the models your servers have now (loaded, what fits), else the nearest, with why, evidence and settings ([LLM servers](llm.md#llm-servers-local-and-remote)) |
| `sandbox-ai llm loaded NAME [--json]`, `llm load NAME MODEL [--context TOKENS] [--ttl SECONDS] [--force] [--pull]`, `llm unload NAME MODEL\|INSTANCE [--force]` | What the server has loaded now (and which running sandboxes use it); load a model explicitly so that it stays; unload it (refused while a running sandbox uses it, unless `--force`) |
| `sandbox-ai wizard models --kind ollama\|lmstudio\|llamacpp\|vllm --host HOST [--port PORT] [--sort name\|size\|loaded]`, `sandbox-ai wizard models --llm NAME` | List the models of a local LLM server, or of a registered one |
| `sandbox-ai wizard models --kind KIND --url URL [--ca FILE\|--ca-of NAME] [--api-key-secret NAME] [--insecure-http] [--status]` | The models of a server not registered yet (the app's and the web's Test connection); a key goes over plain http only to local addresses, elsewhere only with `--insecure-http`, as `llm add` |
